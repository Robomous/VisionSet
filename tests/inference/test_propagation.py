"""Propagating one object from keyframes: directions, overlap, bounds, refusals, review."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator, Sequence
from io import BytesIO
from pathlib import Path
from types import TracebackType
from uuid import UUID, uuid4, uuid5

import pytest
from tests.fixtures.tracks import SIZE, _import_clip

from visionset.inference import propose_propagation, refresh_propagation
from visionset.kernel import (
    AnnotationNotFound,
    AssetNotJudged,
    BatchNotInAnnotation,
    InferenceSecurityRestricted,
    InvalidSequenceRange,
    InvalidSequenceRequest,
    JobFinished,
    KeyframeClassMismatch,
    KeyframeSourceMismatch,
    PromptPointOutOfBounds,
    ProposalMismatch,
    ProposalStale,
    SequenceLimitExceeded,
    SequenceSessionUnsupported,
)
from visionset.kernel.domain import (
    PROPAGATION_NAMESPACE,
    Annotation,
    AnnotationJob,
    AssetPrediction,
    AssetProgress,
    BboxGeometry,
    ConnectionType,
    DerivationKind,
    FrameOccurrence,
    Geometry,
    GeometryType,
    InferenceConnection,
    Keyframe,
    LabelClass,
    OccurrencePrediction,
    PolygonGeometry,
    PredictedRegion,
    PredictionRequest,
    PropagatedRegion,
    PropagationDirection,
    PropagationOrigin,
    PropagationProposal,
    PropagationProposalSet,
    PropagationRefresh,
    ProposalStaleReason,
    ProposalStatus,
    SequenceRange,
    SequenceRequest,
    annotation_revision,
    keyframe_seed,
    propagation_proposal_id,
    seed_object_id,
)
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    InferenceConnectionService,
    JobService,
    ProjectService,
    SchemaService,
    SourceService,
    WorkspaceService,
)
from visionset.kernel.services.keyframe_service import KeyframeService
from visionset.kernel.services.propagation_service import PropagationService

FORWARD = PropagationDirection.FORWARD
BACKWARD = PropagationDirection.BACKWARD
BOTH = PropagationDirection.BIDIRECTIONAL
SEED_BOX = BboxGeometry(x=2.0, y=2.0, width=4.0, height=4.0)


class Session:
    """Answers every frame about every seed: the seed's box moved half a pixel per position."""

    def __init__(self, request: SequenceRequest, pool: Pool) -> None:
        self.request = request
        self.pool = pool
        self._cancel = threading.Event()

    def __enter__(self) -> Session:
        self.pool.open += 1
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.pool.open -= 1

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def propagate(self) -> Iterator[OccurrencePrediction]:
        positions = {f.occurrence.id: f.occurrence.position for f in self.request.frames}
        for frame in self.request.frames:
            if self._cancel.is_set():
                return
            regions = []
            for seed in self.request.seeds:
                assert isinstance(seed.geometry, BboxGeometry)
                distance = frame.occurrence.position - positions[seed.occurrence_id]
                if distance == 0 or seed.object_id in self.pool.lost:
                    continue
                regions.append(
                    PropagatedRegion(
                        object_id=seed.object_id,
                        region=PredictedRegion(
                            label=seed.label,
                            confidence=0.75,
                            geometry=seed.geometry.model_copy(
                                update={"x": seed.geometry.x + 0.5 * distance}
                            ),
                        ),
                    )
                )
            yield OccurrencePrediction(
                occurrence_id=frame.occurrence.id,
                asset_id=frame.occurrence.asset_id,
                model_ref=self.pool.model_ref,
                regions=tuple(regions),
            )

    def reset(self) -> None:
        self._cancel.clear()

    def cancel(self) -> None:
        self._cancel.set()


class Segmenter:
    def __init__(self, pool: Pool) -> None:
        self.pool = pool

    def open_session(self, request: SequenceRequest) -> Session:
        self.pool.requests.append(request)
        return Session(request, self.pool)


class ImageOnly:
    def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:
        yield from ()


class Pool:
    def __init__(self) -> None:
        self.requests: list[SequenceRequest] = []
        self.built = 0
        self.open = 0
        self.lost: set[UUID] = set()
        self.refusal: Exception | None = None
        self.runner: object | None = None
        self.model_ref = "acme/video@1"

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> object:
        self.built += 1
        if self.refusal is not None:
            raise self.refusal
        return self.runner if self.runner is not None else Segmenter(self)


class World:
    def __init__(
        self,
        tmp_path: Path,
        frames: Sequence[int] = range(6),
        car: tuple[GeometryType, ...] = (GeometryType.BBOX,),
    ) -> None:
        self.workspace = WorkspaceService.init(tmp_path / "ws")
        self.project = ProjectService(self.workspace).create("clips")
        SchemaService(self.workspace).create_version(
            self.project.id,
            [
                LabelClass(name="car", geometries=car),
                LabelClass(name="van", geometries=(GeometryType.BBOX,)),
                LabelClass(name="blob", geometries=(GeometryType.POLYGON,)),
            ],
        )
        self.batches = BatchService(self.workspace)
        self.jobs = JobService(self.workspace)
        self.annotations = AnnotationService(self.workspace)
        self.keyframes = KeyframeService(self.workspace)
        self.service = PropagationService(self.workspace)
        self.connection = InferenceConnectionService(self.workspace).create(
            "video",
            connection_type=ConnectionType.HTTP,
            model_id="acme/video",
            model_revision="r1",
            endpoint_url="http://localhost:9",
        )
        self.pool = Pool()
        self.last: PropagationProposalSet | None = None
        batch, self.source_id = _import_clip(self.workspace, self.project.id, "clip", frames)
        self.occurrences = SourceService(self.workspace).occurrences(self.source_id)
        self.batches.approve(batch.id)
        self.batches.start(batch.id)
        (job,) = self.batches.jobs(batch.id)
        self.jobs.start(job.id)
        self.job: AnnotationJob = self.jobs.get(job.id)

    def at(self, position: int) -> FrameOccurrence:
        return next(o for o in self.occurrences if o.position == position)

    def at_occurrence(self, occurrence_id: UUID) -> FrameOccurrence:
        return next(o for o in self.occurrences if o.id == occurrence_id)

    def label(self, position: int, geometry: Geometry = SEED_BOX, cls: str = "car") -> Annotation:
        return self.annotations.add(
            self.job.id,
            [
                Annotation(
                    asset_id=self.at(position).asset_id,
                    label_class=cls,
                    schema_version=1,
                    geometry=geometry,
                    provenance="human",
                )
            ],
        )[0]

    def seed(self, position: int, geometry: Geometry = SEED_BOX, cls: str = "car") -> Keyframe:
        label = self.label(position, geometry, cls)
        return self.keyframes.resolve(self.job.id, self.at(position).id, label.id)

    def propose(
        self,
        seeds: Sequence[Keyframe],
        direction: PropagationDirection,
        start: int = 0,
        end: int = 5,
        **extra: object,
    ) -> PropagationProposalSet:
        proposed = propose_propagation(
            self.workspace,
            job_id=self.job.id,
            connection_id=self.connection.id,
            seeds=seeds,
            sequence=SequenceRange(source_id=self.source_id, start=start, end=end),
            direction=direction,
            pool=self.pool,  # type: ignore[arg-type]
            **extra,  # type: ignore[arg-type]
        )
        assert proposed is not None
        return proposed

    def stored(self, position: int) -> list[Annotation]:
        with self.workspace.unit_of_work() as uow:
            return uow.annotations.list(self.at(position).asset_id)

    def everything(self) -> list[list[Annotation]]:
        return [self.stored(p) for p in range(6)]

    def asked(self) -> list[int]:
        (request,) = self.pool.requests
        return [frame.occurrence.position for frame in request.frames]


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    made = World(tmp_path)
    yield made
    made.workspace.close()


@pytest.fixture
def shared(tmp_path: Path) -> Iterator[World]:
    """Positions 1 and 4 decode to one asset."""
    made = World(tmp_path, frames=(0, 1, 2, 3, 1, 5))
    yield made
    made.workspace.close()


def placed(proposed: PropagationProposalSet) -> list[tuple[int, int, int]]:
    """(position, rank, seed position) of each proposal, in the set's order."""
    seeds = {seed.annotation_id: seed.position for seed in proposed.origin.seeds}
    return [(p.position, p.rank, seeds[p.seed_annotation_id]) for p in proposed.proposals]


def test_forward_proposes_later_frames_only_and_writes_nothing(world: World) -> None:
    seed = world.seed(1)
    before = world.everything()

    proposed = world.propose([seed], FORWARD)

    assert placed(proposed) == [(2, 0, 1), (3, 0, 1), (4, 0, 1), (5, 0, 1)]
    assert world.asked() == [1, 2, 3, 4, 5]
    (request,) = world.pool.requests
    assert request.seeds[0].geometry == SEED_BOX
    assert proposed.proposals[0].geometry == SEED_BOX.model_copy(update={"x": 2.5})
    assert proposed.origin.model_ref == "acme/video@1" and proposed.frames_run == 5
    assert world.everything() == before
    assert world.pool.open == 0


def test_backward_proposes_earlier_frames_only(world: World) -> None:
    proposed = world.propose([world.seed(4)], BACKWARD)

    assert placed(proposed) == [(0, 0, 4), (1, 0, 4), (2, 0, 4), (3, 0, 4)]
    assert world.asked() == [0, 1, 2, 3, 4]
    assert proposed.proposals[0].geometry == SEED_BOX.model_copy(update={"x": 0.0})


def test_bidirectional_proposes_both_sides_and_never_the_seed(world: World) -> None:
    proposed = world.propose([world.seed(2)], BOTH)

    assert [p.position for p in proposed.proposals] == [0, 1, 3, 4, 5]


def test_overlapping_seeds_rank_the_nearest_first_and_keep_the_other_as_a_suggestion(
    world: World,
) -> None:
    early, late = world.seed(1), world.seed(4)

    proposed = world.propose([late, early], BOTH)

    assert placed(proposed) == [
        (0, 0, 1),
        (2, 0, 1),
        (2, 1, 4),
        (3, 0, 4),
        (3, 1, 1),
        (5, 0, 4),
    ]
    assert proposed.origin.seeds == (early, late)
    world.pool.requests.clear()
    assert world.propose([early, late], BOTH) == proposed


def test_an_equidistant_frame_ranks_the_earlier_seed_first(world: World) -> None:
    proposed = world.propose([world.seed(3), world.seed(1)], BOTH, start=1, end=3)

    assert placed(proposed) == [(2, 0, 1), (2, 1, 3)]


def test_a_seed_is_a_boundary_another_seed_does_not_cross(world: World) -> None:
    proposed = world.propose([world.seed(1), world.seed(3)], FORWARD)

    assert placed(proposed) == [(2, 0, 1), (4, 0, 3), (5, 0, 3)]


def test_the_range_bounds_what_is_asked_and_proposed(world: World) -> None:
    proposed = world.propose([world.seed(2)], BOTH, start=1, end=3)

    assert [p.position for p in proposed.proposals] == [1, 3]
    assert world.asked() == [1, 2, 3]


def test_frames_nobody_may_label_are_skipped_and_propagation_continues(world: World) -> None:
    seed = world.seed(0)
    world.jobs.mark(world.job.id, world.at(2).asset_id, AssetProgress.SKIPPED)

    proposed = world.propose([seed], FORWARD)

    assert [p.position for p in proposed.proposals] == [1, 3, 4, 5]
    assert [(s.position, s.progress) for s in proposed.skipped] == [(2, AssetProgress.SKIPPED)]


def test_an_object_the_model_lost_is_proposed_nowhere(world: World) -> None:
    seed = world.seed(2)
    world.pool.lost.add(seed_object_id(seed))

    proposed = world.propose([seed], FORWARD)

    assert proposed.proposals == () and proposed.frames_run == 4


@pytest.mark.parametrize(
    ("case", "refusal"),
    [
        ("none", InvalidSequenceRequest),
        ("twice", InvalidSequenceRequest),
        ("polygon", InvalidSequenceRequest),
        ("classes", KeyframeClassMismatch),
        ("outside", InvalidSequenceRange),
        ("end", InvalidSequenceRange),
        ("too_many", SequenceLimitExceeded),
        ("off_frame", PromptPointOutOfBounds),
    ],
)
def test_invalid_inputs_are_refused_before_a_runner_is_built(
    world: World, case: str, refusal: type[Exception]
) -> None:
    start, end = 1, 4
    if case == "none":
        seeds: list[Keyframe] = []
    elif case == "twice":
        one = world.seed(2)
        seeds = [one, one]
    elif case == "polygon":
        triangle = PolygonGeometry(points=[(1.0, 1.0), (6.0, 1.0), (3.0, 5.0)])
        seeds = [world.seed(2, triangle, "blob")]
    elif case == "classes":
        seeds = [world.seed(1), world.seed(3, cls="van")]
    elif case == "outside":
        seeds = [world.seed(0)]
    elif case == "end":
        seeds, end = [world.seed(2)], 9
    elif case == "off_frame":
        touching = BboxGeometry(x=SIZE[0], y=2.0, width=3.0, height=3.0)
        seeds = [world.seed(1), world.seed(2, touching)]
    else:
        one = world.seed(2)
        seeds = [one.model_copy(update={"annotation_id": uuid4()}) for _ in range(33)]

    with pytest.raises(refusal):
        world.propose(seeds, BOTH, start=start, end=end)
    assert world.pool.built == 0


CROSSING = [
    ((-0.4, 2.0, 5.0, 5.0), (0.0, 2.0, 4.6, 5.0)),
    ((2.0, -0.4, 5.0, 5.0), (2.0, 0.0, 5.0, 4.6)),
    ((SIZE[0] - 4.6, 2.0, 5.0, 5.0), (SIZE[0] - 4.6, 2.0, 4.6, 5.0)),
    ((2.0, SIZE[1] - 4.6, 5.0, 5.0), (2.0, SIZE[1] - 4.6, 5.0, 4.6)),
    ((-3.0, -3.0, 100.0, 100.0), (0.0, 0.0, *SIZE)),
]


def _box(values: tuple[float, ...]) -> BboxGeometry:
    x, y, width, height = values
    return BboxGeometry(x=x, y=y, width=width, height=height)


def _edges(geometry: object) -> tuple[float, ...]:
    assert isinstance(geometry, BboxGeometry)
    return geometry.x, geometry.y, geometry.width, geometry.height


@pytest.mark.parametrize(("drawn", "prompt"), CROSSING)
def test_a_seed_box_crossing_an_edge_is_clipped_for_the_session_only(
    world: World, drawn: tuple[float, ...], prompt: tuple[float, ...]
) -> None:
    seed = world.seed(1, _box(drawn))
    before = world.everything()

    world.propose([seed], FORWARD)

    (request,) = world.pool.requests
    assert _edges(request.seeds[0].geometry) == pytest.approx(prompt)
    assert world.everything() == before
    assert before[1][0].geometry == _box(drawn)


def test_a_seed_of_another_source_is_refused(world: World) -> None:
    _, other = _import_clip(world.workspace, world.project.id, "other", range(10, 13))
    elsewhere = next(iter(SourceService(world.workspace).occurrences(other)))
    seed = world.seed(2).model_copy(update={"occurrence_id": elsewhere.id})

    with pytest.raises(KeyframeSourceMismatch):
        world.propose([seed], BOTH)
    assert world.pool.built == 0


def test_a_runtime_the_gate_refuses_is_refused_and_nothing_runs(world: World) -> None:
    seed = world.seed(2)
    world.pool.refusal = InferenceSecurityRestricted("this revision publishes no safetensors")
    before = world.everything()

    with pytest.raises(InferenceSecurityRestricted):
        world.propose([seed], BOTH)
    assert world.pool.requests == [] and world.everything() == before


def test_a_model_without_a_sequence_session_is_refused(world: World) -> None:
    seed = world.seed(2)
    world.pool.runner = ImageOnly()

    with pytest.raises(SequenceSessionUnsupported):
        world.propose([seed], BOTH)


def test_nothing_to_propose_builds_no_runner(world: World) -> None:
    proposed = world.propose([world.seed(1), world.seed(2)], FORWARD, start=1, end=2)

    assert proposed.proposals == () and world.pool.built == 0


def test_a_stopped_run_answers_nothing_and_releases_its_session(world: World) -> None:
    seed = world.seed(0)
    proposed = propose_propagation(
        world.workspace,
        job_id=world.job.id,
        connection_id=world.connection.id,
        seeds=[seed],
        sequence=SequenceRange(source_id=world.source_id, start=0, end=5),
        direction=FORWARD,
        pool=world.pool,  # type: ignore[arg-type]
        should_stop=lambda: True,
    )

    assert proposed is None and world.pool.open == 0
    assert world.stored(1) == []


def test_a_seed_edited_before_proposing_is_stale(world: World) -> None:
    seed = world.seed(2)
    (stored,) = world.stored(2)
    world.annotations.update(
        world.job.id,
        [stored.model_copy(update={"geometry": BboxGeometry(x=1, y=1, width=2, height=2)})],
    )

    with pytest.raises(ProposalStale):
        world.propose([seed], BOTH)
    assert world.pool.built == 0


def test_accepting_writes_reviewed_model_labels_and_touches_no_reviewed_label(
    world: World,
) -> None:
    seed = world.seed(1)
    bystander = world.label(3, BboxGeometry(x=9.0, y=1.0, width=2.0, height=2.0), "van")
    proposed = world.propose([seed], FORWARD)
    before = {p: world.stored(p) for p in (1, 3)}
    chosen = [p for p in proposed.proposals if p.position in (2, 3)]

    accepted = world.service.accept(world.job.id, proposed.origin, chosen)

    assert [a.id for a in accepted.written] == [p.id for p in chosen]
    (label,) = world.stored(2)
    assert label.provenance == "model" and label.model_ref == "acme/video@1"
    assert label.inference is not None and label.inference.model_revision == "r1"
    assert label.derivation is not None
    assert label.derivation.kind is DerivationKind.PROPAGATION
    assert label.derivation.seeds == (keyframe_seed(seed),)
    assert label.derivation.parameters == {"direction": "forward", "rank": 0}
    assert world.jobs.get(world.job.id).progress[label.asset_id] is AssetProgress.ANNOTATED
    assert world.stored(1) == before[1]
    assert bystander in world.stored(3) and len(world.stored(3)) == 2
    assert world.keyframes.resolve(world.job.id, seed.occurrence_id, seed.annotation_id) == seed

    again = world.service.accept(world.job.id, proposed.origin, chosen)
    assert (again.written, again.already_accepted) == ((), 2)


def test_a_conflict_stays_a_suggestion_until_one_answer_is_accepted(world: World) -> None:
    proposed = world.propose([world.seed(1), world.seed(4)], BOTH)
    first, second = (p for p in proposed.proposals if p.position == 2)

    with pytest.raises(ProposalMismatch):
        world.service.accept(world.job.id, proposed.origin, [first, second])
    assert world.stored(2) == []

    world.service.accept(world.job.id, proposed.origin, [second])
    verdicts = world.service.review(world.job.id, proposed.origin, [first, second])
    assert [v.status for v in verdicts] == [ProposalStatus.STALE, ProposalStatus.ACCEPTED]
    with pytest.raises(ProposalStale):
        world.service.accept(world.job.id, proposed.origin, [first])
    assert [a.id for a in world.stored(2)] == [second.id]


def test_review_reads_pending_rejected_and_stale_after_a_seed_edit(world: World) -> None:
    seed = world.seed(2)
    proposed = world.propose([seed], BOTH)
    one, two = proposed.proposals[:2]

    verdicts = world.service.review(world.job.id, proposed.origin, [one, two], rejected={two.id})
    assert [v.status for v in verdicts] == [ProposalStatus.PENDING, ProposalStatus.REJECTED]

    (stored,) = world.stored(2)
    world.annotations.update(
        world.job.id,
        [stored.model_copy(update={"geometry": BboxGeometry(x=1, y=1, width=2, height=2)})],
    )
    verdicts = world.service.review(world.job.id, proposed.origin, proposed.proposals)
    assert {v.status for v in verdicts} == {ProposalStatus.STALE}
    with pytest.raises(ProposalStale):
        world.service.accept(world.job.id, proposed.origin, [one])
    assert world.stored(one.position) == []


def test_a_deleted_seed_reads_stale(world: World) -> None:
    seed = world.seed(2)
    proposed = world.propose([seed], BOTH)
    world.annotations.delete(world.job.id, [seed.annotation_id])

    verdicts = world.service.review(world.job.id, proposed.origin, proposed.proposals)
    assert {v.status for v in verdicts} == {ProposalStatus.STALE}


def test_an_edited_proposal_is_refused(world: World) -> None:
    proposed = world.propose([world.seed(2)], BOTH)
    edited = proposed.proposals[0].model_copy(update={"confidence": 0.99})

    with pytest.raises(ProposalMismatch):
        world.service.accept(world.job.id, proposed.origin, [edited])
    with pytest.raises(ProposalMismatch):
        world.service.review(world.job.id, proposed.origin, [edited])


def forged(
    world: World, real: PropagationProposal, position: int, **changes: object
) -> PropagationProposal:
    """``real`` moved to ``position`` with a self-consistent id, as a caller could build it."""
    occurrence = world.at(position)
    with world.workspace.unit_of_work() as uow:
        asset = uow.assets.get(occurrence.asset_id)
    assert asset is not None
    moved = real.model_copy(
        update={
            "occurrence_id": occurrence.id,
            "position": position,
            "asset_id": asset.id,
            "content_hash": asset.content_hash,
            **changes,
        }
    )
    fields = {name: getattr(moved, name) for name in type(moved).model_fields if name != "id"}
    return moved.model_copy(
        update={"id": propagation_proposal_id(proposal_origin(world), **fields)}
    )


def proposal_origin(world: World) -> PropagationOrigin:
    assert world.last is not None
    return world.last.origin


@pytest.mark.parametrize(
    ("position", "why"), [(2, "seed frame"), (5, "outside range"), (1, "wrong direction")]
)
def test_a_forged_proposal_off_the_seeds_reach_is_refused(
    world: World, position: int, why: str
) -> None:
    proposed = world.propose([world.seed(2)], FORWARD, start=1, end=4)
    world.last = proposed
    fake = forged(world, proposed.proposals[0], position)

    with pytest.raises(ProposalMismatch):
        world.service.accept(world.job.id, proposed.origin, [fake])
    with pytest.raises(ProposalMismatch):
        world.service.review(world.job.id, proposed.origin, [fake])
    assert world.stored(position) == [] or why == "seed frame"
    assert len(world.stored(2)) == 1


def test_a_forged_rank_below_the_seeds_place_is_refused(world: World) -> None:
    proposed = world.propose([world.seed(1), world.seed(4)], BOTH)
    world.last = proposed
    later = next(p for p in proposed.proposals if p.position == 2 and p.rank == 1)
    fake = forged(world, later, 2, rank=2)

    with pytest.raises(ProposalMismatch):
        world.service.accept(world.job.id, proposed.origin, [fake])
    assert world.stored(2) == []


def test_a_frame_sharing_a_seeds_asset_is_a_boundary(shared: World) -> None:
    proposed = shared.propose([shared.seed(1)], FORWARD)

    assert [p.position for p in proposed.proposals] == [2, 3]


def test_two_frames_sharing_an_asset_take_one_answer(shared: World) -> None:
    proposed = shared.propose([shared.seed(0)], FORWARD)
    one, four = (p for p in proposed.proposals if p.position in (1, 4))
    assert one.asset_id == four.asset_id

    with pytest.raises(ProposalMismatch):
        shared.service.accept(shared.job.id, proposed.origin, [one, four])
    assert shared.stored(1) == []

    shared.service.accept(shared.job.id, proposed.origin, [one])
    with pytest.raises(ProposalStale):
        shared.service.accept(shared.job.id, proposed.origin, [four])
    (verdict,) = shared.service.review(shared.job.id, proposed.origin, [four])
    assert verdict.status is ProposalStatus.STALE
    assert [a.id for a in shared.stored(1)] == [one.id]


def test_a_second_run_with_other_seeds_cannot_label_the_object_twice(world: World) -> None:
    early = world.seed(1)
    first = world.propose([early], FORWARD)
    at_two = next(p for p in first.proposals if p.position == 2)
    world.service.accept(world.job.id, first.origin, [at_two])

    world.pool.requests.clear()
    second = world.propose([early, world.seed(4)], BOTH)
    again = next(p for p in second.proposals if p.position == 2 and p.rank == 0)

    with pytest.raises(ProposalStale):
        world.service.accept(world.job.id, second.origin, [again])
    assert [a.id for a in world.stored(2)] == [at_two.id]


def test_a_stop_after_the_last_answer_keeps_the_complete_run(world: World) -> None:
    seed = world.seed(0)
    asked = 0

    def stop() -> bool:
        nonlocal asked
        asked += 1
        return asked >= 6

    proposed = propose_propagation(
        world.workspace,
        job_id=world.job.id,
        connection_id=world.connection.id,
        seeds=[seed],
        sequence=SequenceRange(source_id=world.source_id, start=0, end=5),
        direction=FORWARD,
        pool=world.pool,  # type: ignore[arg-type]
        should_stop=stop,
    )

    assert proposed is not None and asked == 6
    assert [p.position for p in proposed.proposals] == [1, 2, 3, 4, 5]


@pytest.fixture
def long(tmp_path: Path) -> Iterator[World]:
    made = World(tmp_path, frames=range(8))
    yield made
    made.workspace.close()


MOVED_BOX = BboxGeometry(x=3.0, y=3.0, width=4.0, height=4.0)


def corrected(world: World, seed: Keyframe, geometry: Geometry = MOVED_BOX) -> Keyframe:
    (label,) = [a for a in world.stored(seed.position) if a.id == seed.annotation_id]
    world.annotations.update(world.job.id, [label.model_copy(update={"geometry": geometry})])
    return world.keyframes.resolve(world.job.id, seed.occurrence_id, seed.annotation_id)


def refresh(
    world: World,
    proposed: PropagationProposalSet,
    seeds: Sequence[Keyframe],
    **extra: object,
) -> PropagationRefresh:
    world.pool.requests.clear()
    refreshed = refresh_propagation(
        world.workspace,
        job_id=world.job.id,
        origin=proposed.origin,
        proposals=proposed.proposals,
        seeds=seeds,
        pool=world.pool,  # type: ignore[arg-type]
        **extra,  # type: ignore[arg-type]
    )
    assert refreshed is not None
    return refreshed


def at_positions(world: World, ids: Sequence[UUID]) -> list[int]:
    return sorted(world.at_occurrence(i).position for i in ids)


def content(proposal: PropagationProposal) -> tuple[object, ...]:
    return (
        proposal.occurrence_id,
        proposal.seed_annotation_id,
        proposal.rank,
        proposal.confidence,
        proposal.geometry,
    )


def test_an_edited_seed_reruns_only_its_reach_and_carries_the_rest(long: World) -> None:
    early, late = long.seed(1), long.seed(4)
    proposed = long.propose([early, late], FORWARD, end=7)
    at_six = next(p for p in proposed.proposals if p.position == 6)
    long.service.accept(long.job.id, proposed.origin, [at_six])
    bystander = long.label(5, BboxGeometry(x=9.0, y=1.0, width=2.0, height=2.0), "van")
    edited = corrected(long, early)
    before = long.everything()

    refreshed = refresh(long, proposed, [edited, late])

    assert at_positions(long, refreshed.affected) == [2, 3]
    assert long.asked() == [1, 2, 3]
    fresh = [p for p in refreshed.proposals.proposals if p.position in (2, 3)]
    assert [p.geometry.x for p in fresh] == [3.5, 4.0]  # type: ignore[union-attr]
    old = {p.position: p for p in proposed.proposals}
    new = {p.position: p for p in refreshed.proposals.proposals}
    assert sorted(new) == [2, 3, 5, 7]
    assert [content(new[p]) for p in (5, 7)] == [content(old[p]) for p in (5, 7)]
    assert refreshed.carried == {old[5].id: new[5].id, old[7].id: new[7].id}
    assert set(refreshed.superseded) == {old[2].id, old[3].id}
    assert refreshed.proposals.origin.seeds == (edited, late)
    assert long.everything() == before and bystander in long.stored(5)
    assert long.pool.open == 0

    with pytest.raises(ProposalStale):
        long.service.accept(long.job.id, proposed.origin, [old[7]])
    long.service.accept(long.job.id, refreshed.proposals.origin, [new[3], new[7]])
    assert [a.id for a in long.stored(7)] == [new[7].id]
    assert [a.id for a in long.stored(6)] == [at_six.id]


def test_a_reviewed_keyframe_bounds_the_recomputed_window(long: World) -> None:
    first, middle, last = long.seed(1), long.seed(4), long.seed(7)
    proposed = long.propose([first, middle, last], BOTH, end=7)

    refreshed = refresh(long, proposed, [corrected(long, first), middle, last])

    assert at_positions(long, refreshed.affected) == [0, 2, 3]
    assert long.asked() == [0, 1, 2, 3, 4]
    old = {(p.position, p.rank): p for p in proposed.proposals}
    new = {(p.position, p.rank): p for p in refreshed.proposals.proposals}
    assert sorted(new) == sorted(old)
    for key in ((5, 0), (5, 1), (6, 0), (6, 1)):
        assert content(new[key]) == content(old[key])
        assert refreshed.carried[old[key].id] == new[key].id
    assert {old[k].id for k in old if k[0] in (0, 2, 3)} == set(refreshed.superseded)


def test_a_deleted_seed_hands_its_frames_to_the_neighbouring_keyframe(long: World) -> None:
    early, late = long.seed(1), long.seed(4)
    proposed = long.propose([early, late], FORWARD, end=7)
    long.annotations.delete(long.job.id, [late.annotation_id])

    refreshed = refresh(long, proposed, [early])

    assert at_positions(long, refreshed.affected) == [4, 5, 6, 7]
    assert long.asked() == [1, 2, 3, 4, 5, 6, 7]
    assert placed(refreshed.proposals) == [(p, 0, 1) for p in range(2, 8)]
    old = {p.position: p for p in proposed.proposals}
    assert set(refreshed.carried) == {old[2].id, old[3].id}
    assert set(refreshed.superseded) == {old[p].id for p in (5, 6, 7)}
    with pytest.raises(AnnotationNotFound):
        long.service.accept(long.job.id, proposed.origin, [old[5]])
    assert long.stored(5) == []


def test_an_added_keyframe_reruns_only_beyond_it(long: World) -> None:
    early = long.seed(1)
    proposed = long.propose([early], FORWARD, end=7)
    added = long.seed(4)

    refreshed = refresh(long, proposed, [early, added])

    assert at_positions(long, refreshed.affected) == [4, 5, 6, 7]
    assert long.asked() == [4, 5, 6, 7]
    assert placed(refreshed.proposals) == [(2, 0, 1), (3, 0, 1), (5, 0, 4), (6, 0, 4), (7, 0, 4)]
    old = {p.position: p for p in proposed.proposals}
    assert set(refreshed.carried) == {old[2].id, old[3].id}
    assert set(refreshed.superseded) == {old[p].id for p in range(4, 8)}


def test_a_keyframe_on_a_shared_asset_bounds_both_of_its_frames(shared: World) -> None:
    proposed = shared.propose([shared.seed(0)], FORWARD)
    added = shared.seed(1)

    refreshed = refresh(shared, proposed, [*proposed.origin.seeds, added])

    assert at_positions(shared, refreshed.affected) == [1, 2, 3, 4, 5]
    assert shared.asked() == [1, 2, 3]
    assert placed(refreshed.proposals) == [(2, 0, 1), (3, 0, 1)]
    assert refreshed.carried == {}
    assert set(refreshed.superseded) == {p.id for p in proposed.proposals}


def test_an_unchanged_refresh_builds_no_runner_and_keeps_every_proposal(world: World) -> None:
    proposed = world.propose([world.seed(1)], FORWARD)
    world.pool.built = 0

    refreshed = refresh(world, proposed, proposed.origin.seeds)

    assert refreshed.affected == () and refreshed.superseded == ()
    assert refreshed.proposals.proposals == proposed.proposals
    assert world.pool.built == 0


@pytest.mark.parametrize(
    ("case", "refusal"),
    [
        ("job", ProposalMismatch),
        ("forged", ProposalMismatch),
        ("none", InvalidSequenceRequest),
        ("class", KeyframeClassMismatch),
        ("unread", ProposalStale),
        ("model", ProposalStale),
    ],
)
def test_an_invalid_refresh_is_refused_before_a_runner_is_built(
    world: World, case: str, refusal: type[Exception]
) -> None:
    seed = world.seed(1)
    proposed = world.propose([seed], FORWARD)
    world.pool.built = 0
    seeds: list[Keyframe] = [seed]
    if case == "job":
        proposed = proposed.model_copy(
            update={"origin": proposed.origin.model_copy(update={"job_id": uuid4()})}
        )
    elif case == "forged":
        edited = proposed.proposals[0].model_copy(update={"confidence": 0.1})
        proposed = proposed.model_copy(update={"proposals": (edited,)})
    elif case == "none":
        seeds = []
    elif case == "class":
        seeds = [world.seed(3, cls="van")]
    elif case == "unread":
        corrected(world, seed)
    else:
        moved = proposed.origin.model_copy(update={"model_revision": "r0"})
        proposed = PropagationProposalSet(
            origin=moved,
            proposals=tuple(
                p.model_copy(
                    update={
                        "id": propagation_proposal_id(
                            moved,
                            **{n: getattr(p, n) for n in type(p).model_fields if n != "id"},
                        )
                    }
                )
                for p in proposed.proposals
            ),
        )
    before = world.everything()

    with pytest.raises(refusal):
        refresh(world, proposed, seeds)
    assert world.pool.built == 0 and world.everything() == before


def test_a_run_whose_seed_changes_midway_is_cancelled_and_cannot_hand_back_proposals(
    world: World,
) -> None:
    seed = world.seed(0)
    asked = 0

    def correct_midway() -> bool:
        nonlocal asked
        asked += 1
        if asked == 2:
            corrected(world, seed)
        return False

    with pytest.raises(ProposalStale):
        world.propose([seed], FORWARD, should_stop=correct_midway)
    assert asked == 2 and world.pool.open == 0
    assert all(world.stored(p) == [] for p in range(1, 6))


def test_an_added_keyframe_makes_what_it_overtakes_stale_in_the_old_run(long: World) -> None:
    proposed = long.propose([long.seed(1)], FORWARD, end=7)
    old = {p.position: p for p in proposed.proposals}
    added = long.label(4)

    verdicts = long.service.review(long.job.id, proposed.origin, list(old.values()))
    assert [v.status for v in verdicts] == [ProposalStatus.PENDING] * 2 + [ProposalStatus.STALE] * 4
    for position in (4, 6):
        with pytest.raises(ProposalStale):
            long.service.accept(long.job.id, proposed.origin, [old[position]])
    long.service.accept(long.job.id, proposed.origin, [old[2], old[3]])
    assert long.stored(4) == [added] and long.stored(6) == []


def test_a_label_accepted_from_the_run_overtakes_it_only_once_edited(long: World) -> None:
    proposed = long.propose([long.seed(1)], FORWARD, end=7)
    old = {p.position: p for p in proposed.proposals}
    long.service.accept(long.job.id, proposed.origin, [old[3]])
    long.service.accept(long.job.id, proposed.origin, [old[4]])

    (label,) = long.stored(4)
    long.annotations.update(long.job.id, [label.model_copy(update={"geometry": MOVED_BOX})])

    with pytest.raises(ProposalStale):
        long.service.accept(long.job.id, proposed.origin, [old[6]])
    long.service.accept(long.job.id, proposed.origin, [old[2]])


def test_a_label_of_the_class_present_when_proposing_is_not_a_correction(long: World) -> None:
    long.label(3, BboxGeometry(x=9.0, y=1.0, width=2.0, height=2.0))
    proposed = long.propose([long.seed(1)], FORWARD, end=7)
    old = {p.position: p for p in proposed.proposals}

    long.service.accept(long.job.id, proposed.origin, [old[5]])

    other = long.label(6, BboxGeometry(x=9.0, y=1.0, width=2.0, height=2.0))
    with pytest.raises(ProposalStale):
        long.service.accept(long.job.id, proposed.origin, [old[7]])
    refreshed = refresh(long, proposed, proposed.origin.seeds)
    assert long.pool.built == 1 and refreshed.affected == ()
    again = next(p for p in refreshed.proposals.proposals if p.position == 7)
    long.service.accept(long.job.id, refreshed.proposals.origin, [again])
    assert other in long.stored(6)


def accepted_then_edited(
    world: World,
    proposed: PropagationProposalSet,
    positions: Sequence[int],
    geometry: Geometry = MOVED_BOX,
) -> Annotation:
    """Accept the proposals at ``positions``, then edit the label on the last of them."""
    by_position = {p.position: p for p in proposed.proposals}
    world.service.accept(world.job.id, proposed.origin, [by_position[p] for p in positions])
    (label,) = [a for a in world.stored(positions[-1]) if a.id == by_position[positions[-1]].id]
    (edited,) = world.annotations.update(
        world.job.id, [label.model_copy(update={"geometry": geometry})]
    )
    return edited


@pytest.mark.parametrize("named", [False, True])
def test_an_accepted_label_edited_since_is_a_keyframe_of_the_refresh(
    long: World, named: bool
) -> None:
    proposed = long.propose([long.seed(1)], FORWARD, end=7)
    edited = accepted_then_edited(long, proposed, (2, 3, 4))
    correction = long.keyframes.resolve(long.job.id, long.at(4).id, edited.id)
    before = [long.stored(p) for p in (2, 3, 4)]
    seeds = [*proposed.origin.seeds, *([correction] if named else [])]

    refreshed = refresh(long, proposed, seeds)

    origin = refreshed.proposals.origin
    assert origin.seeds == (*proposed.origin.seeds, correction)
    assert edited.id not in origin.known
    assert at_positions(long, refreshed.affected) == [4, 5, 6, 7]
    assert placed(refreshed.proposals) == [(5, 0, 4), (6, 0, 4), (7, 0, 4)]
    assert refreshed.carried == {}
    verdicts = long.service.review(long.job.id, origin, refreshed.proposals.proposals)
    assert [v.status for v in verdicts] == [ProposalStatus.PENDING] * 3
    long.service.accept(long.job.id, origin, refreshed.proposals.proposals)
    assert [long.stored(p) for p in (2, 3, 4)] == before


def test_a_correction_crossing_the_edge_seeds_the_refresh(long: World) -> None:
    proposed = long.propose([long.seed(1)], FORWARD, end=7)
    drawn = BboxGeometry(x=-0.4, y=2.0, width=5.0, height=5.0)
    edited = accepted_then_edited(long, proposed, (2, 3), drawn)

    refresh(long, proposed, proposed.origin.seeds)

    ((sent,),) = [r.seeds for r in long.pool.requests]
    assert _edges(sent.geometry) == pytest.approx((0.0, 2.0, 4.6, 5.0))
    assert [a.geometry for a in long.stored(3) if a.id == edited.id] == [drawn]


def test_a_later_correction_of_a_refreshed_run_reruns_beyond_it(long: World) -> None:
    proposed = long.propose([long.seed(1)], FORWARD, end=7)
    first = accepted_then_edited(long, proposed, (2, 3, 4))
    once = refresh(long, proposed, proposed.origin.seeds).proposals
    second = accepted_then_edited(long, once, (5,))

    twice = refresh(long, once, proposed.origin.seeds)

    assert [s.annotation_id for s in twice.proposals.origin.seeds][1:] == [first.id, second.id]
    assert at_positions(long, twice.affected) == [5, 6, 7]
    assert placed(twice.proposals) == [(6, 0, 5), (7, 0, 5)]


def dropped_keyframe(
    world: World, replaced: bool
) -> tuple[Keyframe, PropagationProposalSet, list[PropagationProposal]]:
    """A run from frame 1 accepted at 2 to 4, then refreshed without that keyframe.

    Its keyframe is deleted and redrawn, or stays and is left out for one on frame 0.
    """
    first = world.seed(1)
    proposed = world.propose([first], FORWARD, end=7)
    accepted = [p for p in proposed.proposals if p.position in (2, 3, 4)]
    world.service.accept(world.job.id, proposed.origin, accepted)
    if replaced:
        world.annotations.delete(world.job.id, [first.annotation_id])
    seed = world.seed(1 if replaced else 0, MOVED_BOX)
    refreshed = refresh(world, proposed, [seed]).proposals
    assert refreshed.origin.seeds == (seed,)
    assert refreshed.origin.earlier_seeds == (first.annotation_id,)
    return first, refreshed, accepted


@pytest.mark.parametrize("replaced", [True, False])
def test_labels_of_a_dropped_keyframe_are_still_this_objects(long: World, replaced: bool) -> None:
    first, refreshed, accepted = dropped_keyframe(long, replaced)
    origin = refreshed.origin

    assert origin.known == (() if replaced else (first.annotation_id,))
    held = [p for p in refreshed.proposals if p.position in (2, 3, 4)]
    reasons = reasons_at(long, origin, refreshed.proposals)
    assert {p: r for p, r in reasons.items() if p > 1} == {
        **dict.fromkeys((2, 3, 4), ("already_propagated",)),
        **dict.fromkeys((5, 6, 7), ()),
    }
    for one in held:
        with pytest.raises(ProposalStale):
            long.service.accept(long.job.id, origin, [one])
    assert [[a.id for a in long.stored(p.position)] for p in accepted] == [[p.id] for p in accepted]


@pytest.mark.parametrize("replaced", [True, False])
def test_correcting_a_label_of_a_dropped_keyframe_reruns_beyond_it(
    long: World, replaced: bool
) -> None:
    first, refreshed, _ = dropped_keyframe(long, replaced)
    (label,) = long.stored(4)
    long.annotations.update(long.job.id, [label.model_copy(update={"geometry": SEED_BOX})])

    reasons = reasons_at(long, refreshed.origin, refreshed.proposals)
    assert [reasons[p] for p in (5, 6, 7)] == [("overtaken",)] * 3
    twice = refresh(long, refreshed, refreshed.origin.seeds)

    origin = twice.proposals.origin
    assert [s.annotation_id for s in origin.seeds][1:] == [label.id]
    assert origin.earlier_seeds == (first.annotation_id,)
    assert at_positions(long, twice.affected) == [4, 5, 6, 7]
    assert [p for p in placed(twice.proposals) if p[0] > 4] == [(5, 0, 4), (6, 0, 4), (7, 0, 4)]
    beyond = [p for p in twice.proposals.proposals if p.position > 4]
    long.service.accept(long.job.id, origin, beyond)


def test_a_keyframe_named_again_is_a_seed_and_no_longer_an_earlier_one(long: World) -> None:
    first, refreshed, _ = dropped_keyframe(long, replaced=False)

    again = refresh(long, refreshed, [first, *refreshed.origin.seeds]).proposals.origin

    assert again.earlier_seeds == ()
    assert first in again.seeds


def test_a_second_object_stays_apart_from_a_dropped_keyframes_labels(long: World) -> None:
    _, refreshed, _ = dropped_keyframe(long, replaced=True)
    other = long.label(6, BboxGeometry(x=9.0, y=1.0, width=2.0, height=2.0))

    reasons = reasons_at(long, refreshed.origin, refreshed.proposals)
    assert (reasons[5], reasons[6], reasons[7]) == ((), ("overtaken",), ("overtaken",))
    again = refresh(long, refreshed, refreshed.origin.seeds)

    assert again.affected == () and again.proposals.origin.known == (other.id,)
    seven = next(p for p in again.proposals.proposals if p.position == 7)
    long.service.accept(long.job.id, again.proposals.origin, [seven])


def test_an_origin_sent_back_without_its_earlier_seeds_is_refused(long: World) -> None:
    _, refreshed, _ = dropped_keyframe(long, replaced=True)
    forgetful = refreshed.origin.model_copy(update={"earlier_seeds": ()})

    with pytest.raises(ProposalMismatch):
        long.service.review(long.job.id, forgetful, refreshed.proposals)


def test_an_origin_without_earlier_seeds_keeps_the_ids_it_had(long: World) -> None:
    proposed = long.propose([long.seed(1)], FORWARD, end=3)
    one = proposed.proposals[0]
    fields = one.model_dump(mode="json", exclude={"id"})
    origin = proposed.origin.model_dump(mode="json")
    del origin["earlier_seeds"]
    canonical = json.dumps({"origin": origin, **fields}, sort_keys=True, separators=(",", ":"))

    assert one.id == uuid5(PROPAGATION_NAMESPACE, canonical)


def test_an_edited_correction_is_a_keyframe_and_a_second_object_is_not(long: World) -> None:
    proposed = long.propose([long.seed(1)], FORWARD, end=7)
    edited = accepted_then_edited(long, proposed, (2, 3, 4))
    other = long.label(6, BboxGeometry(x=9.0, y=1.0, width=2.0, height=2.0))

    refreshed = refresh(long, proposed, proposed.origin.seeds)

    origin = refreshed.proposals.origin
    assert [s.annotation_id for s in origin.seeds][1:] == [edited.id]
    assert origin.known == (other.id,)


def test_a_correction_that_cannot_seed_refuses_the_refresh(tmp_path: Path) -> None:
    world = World(tmp_path, car=(GeometryType.BBOX, GeometryType.POLYGON))
    proposed = world.propose([world.seed(1)], FORWARD)
    triangle = PolygonGeometry(points=((2.0, 2.0), (6.0, 2.0), (4.0, 6.0)))
    accepted_then_edited(world, proposed, (2, 3), triangle)
    world.pool.built = 0

    with pytest.raises(InvalidSequenceRequest):
        refresh(world, proposed, proposed.origin.seeds)

    assert world.pool.built == 0
    later = [p for p in proposed.proposals if p.position > 3]
    verdicts = world.service.review(world.job.id, proposed.origin, later)
    assert [v.status for v in verdicts] == [ProposalStatus.STALE] * len(later)
    with pytest.raises(KeyframeClassMismatch):
        refresh(world, proposed, [world.seed(0, cls="van")])
    repinned(world, car=(GeometryType.BBOX, GeometryType.POLYGON))
    with pytest.raises(ProposalStale):
        refresh(world, proposed, proposed.origin.seeds)
    world.workspace.close()


def test_a_run_overtaken_midway_by_an_added_keyframe_is_cancelled(world: World) -> None:
    seed = world.seed(0)
    asked = 0

    def add_midway() -> bool:
        nonlocal asked
        asked += 1
        if asked == 2:
            world.label(4)
        return False

    with pytest.raises(ProposalStale):
        world.propose([seed], FORWARD, should_stop=add_midway)
    assert asked == 2 and world.pool.open == 0


def test_carried_proposals_are_never_relabelled_with_another_model(long: World) -> None:
    early, late = long.seed(1), long.seed(4)
    proposed = long.propose([early, late], FORWARD, end=7)
    edited = corrected(long, early)
    long.pool.model_ref = "acme/video@2"
    before = long.everything()

    with pytest.raises(ProposalStale):
        refresh(long, proposed, [edited, late])
    assert long.everything() == before and long.pool.open == 0

    long.annotations.delete(long.job.id, [late.annotation_id])
    whole = refresh(long, proposed, [edited])
    assert whole.carried == {} and whole.proposals.origin.model_ref == "acme/video@2"


def reasons_at(
    world: World, origin: PropagationOrigin, proposals: Sequence[PropagationProposal]
) -> dict[int, tuple[str, ...]]:
    verdicts = world.service.review(world.job.id, origin, proposals)
    by_id = {p.id: p.position for p in proposals}
    return {by_id[v.proposal_id]: tuple(r.value for r in v.reasons) for v in verdicts}


def test_a_seed_restored_to_what_the_run_read_makes_its_proposals_current_again(
    world: World,
) -> None:
    seed = world.seed(1)
    proposed = world.propose([seed], FORWARD)
    corrected(world, seed)

    assert set(reasons_at(world, proposed.origin, proposed.proposals).values()) == {
        ("seed_edited",)
    }
    with pytest.raises(ProposalStale):
        world.service.accept(world.job.id, proposed.origin, proposed.proposals[:1])

    assert corrected(world, seed, SEED_BOX) == seed
    verdicts = world.service.review(world.job.id, proposed.origin, proposed.proposals)
    assert [(v.status, v.reasons) for v in verdicts] == [(ProposalStatus.PENDING, ())] * 4
    world.service.accept(world.job.id, proposed.origin, proposed.proposals[:1])
    assert [a.id for a in world.stored(2)] == [proposed.proposals[0].id]


def test_a_seed_restored_but_for_one_attribute_stays_stale(world: World) -> None:
    seed = world.seed(1)
    proposed = world.propose([seed], FORWARD)
    nudged = SEED_BOX.model_copy(update={"width": SEED_BOX.width + 1e-6})

    corrected(world, seed, nudged)

    assert set(reasons_at(world, proposed.origin, proposed.proposals).values()) == {
        ("seed_edited",)
    }


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ("seed_edited", {p: ("seed_edited",) for p in range(2, 8)}),
        ("seed_deleted", {p: ("seed_deleted",) for p in range(2, 8)}),
        ("seed_unjudged", {p: ("seed_unjudged",) for p in range(2, 8)}),
        ("model_changed", {p: ("model_changed",) for p in range(2, 8)}),
        ("frame_settled", {3: ("frame_settled",)}),
        ("overtaken", {p: ("overtaken",) for p in range(4, 8)}),
        ("two", {p: ("seed_edited", "model_changed") for p in range(2, 8)}),
        (
            "edited-and-overtaken",
            {p: ("seed_edited",) + (("overtaken",) if p >= 4 else ()) for p in range(2, 8)},
        ),
    ],
)
def test_a_stale_proposal_names_every_cause_and_a_current_one_none(
    long: World, change: str, expected: dict[int, tuple[str, ...]]
) -> None:
    seed = long.seed(1)
    proposed = long.propose([seed], FORWARD, end=7)
    if change in ("seed_edited", "two", "edited-and-overtaken"):
        corrected(long, seed)
    if change in ("model_changed", "two"):
        InferenceConnectionService(long.workspace).delete(long.connection.id)
    if change == "seed_deleted":
        long.annotations.delete(long.job.id, [seed.annotation_id])
    elif change == "seed_unjudged":
        long.jobs.mark(long.job.id, seed.asset_id, AssetProgress.SKIPPED)
    elif change == "frame_settled":
        long.jobs.mark(long.job.id, long.at(3).asset_id, AssetProgress.SKIPPED)
    elif change in ("overtaken", "edited-and-overtaken"):
        long.label(4)

    found = reasons_at(long, proposed.origin, proposed.proposals)

    assert {p: r for p, r in found.items() if r} == expected
    statuses = {
        v.status for v in long.service.review(long.job.id, proposed.origin, proposed.proposals)
    }
    assert statuses == (
        {ProposalStatus.STALE} | ({ProposalStatus.PENDING} if len(expected) < 6 else set())
    )


def test_a_frame_holding_this_objects_label_from_another_run_says_so(world: World) -> None:
    early = world.seed(1)
    first = world.propose([early], FORWARD)
    world.service.accept(world.job.id, first.origin, [first.proposals[0]])
    world.pool.requests.clear()
    second = world.propose([early, world.seed(4)], BOTH)
    again = next(p for p in second.proposals if p.position == 2 and p.rank == 0)

    assert reasons_at(world, second.origin, [again]) == {2: ("already_propagated",)}
    corrected(world, early)
    accepted, other = world.service.review(world.job.id, first.origin, first.proposals[:2])
    assert (accepted.status, accepted.reasons) == (ProposalStatus.ACCEPTED, ())
    assert (other.status, other.reasons) == (
        ProposalStatus.STALE,
        (ProposalStaleReason.SEED_EDITED,),
    )


def test_a_refresh_leaves_unrelated_proposals_current_and_reviewed_labels_untouched(
    long: World,
) -> None:
    early, late = long.seed(1), long.seed(4)
    proposed = long.propose([early, late], FORWARD, end=7)
    at_six = next(p for p in proposed.proposals if p.position == 6)
    long.service.accept(long.job.id, proposed.origin, [at_six])
    (reviewed,) = long.stored(6)

    refreshed = refresh(long, proposed, [corrected(long, early), late])

    new = refreshed.proposals
    assert sorted(p.position for p in new.proposals) == [2, 3, 5, 7]
    verdicts = long.service.review(long.job.id, new.origin, new.proposals)
    assert {v.status for v in verdicts} == {ProposalStatus.PENDING}
    assert long.stored(6) == [reviewed]
    (kept,) = long.service.review(long.job.id, proposed.origin, [at_six])
    assert kept.status is ProposalStatus.ACCEPTED
    assert at_six.id not in refreshed.carried and at_six.id not in refreshed.superseded


def test_a_refresh_overtaken_by_a_newer_correction_cannot_be_accepted(long: World) -> None:
    early, late = long.seed(1), long.seed(4)
    proposed = long.propose([early, late], FORWARD, end=7)
    first = corrected(long, early)
    refreshed = refresh(long, proposed, [first, late])
    corrected(long, first, BboxGeometry(x=1.0, y=1.0, width=4.0, height=4.0))
    before = long.everything()

    for position in (2, 5):
        chosen = [p for p in refreshed.proposals.proposals if p.position == position]
        with pytest.raises(ProposalStale):
            long.service.accept(long.job.id, refreshed.proposals.origin, chosen)
    assert set(
        reasons_at(long, refreshed.proposals.origin, refreshed.proposals.proposals).values()
    ) == {("seed_edited",)}
    assert long.everything() == before


def test_a_refresh_whose_seed_changes_while_it_runs_hands_back_nothing(long: World) -> None:
    early, late = long.seed(1), long.seed(4)
    proposed = long.propose([early, late], FORWARD, end=7)
    first = corrected(long, early)
    asked = 0

    def correct_midway() -> bool:
        nonlocal asked
        asked += 1
        if asked == 2:
            corrected(long, first, BboxGeometry(x=1.0, y=1.0, width=4.0, height=4.0))
        return False

    with pytest.raises(ProposalStale):
        refresh(long, proposed, [first, late], should_stop=correct_midway)
    assert asked == 2 and long.pool.open == 0
    assert all(long.stored(p) == [] for p in (2, 3, 5, 6, 7))


def test_a_refresh_in_a_finished_job_or_settled_batch_is_refused(world: World) -> None:
    seed = world.seed(1)
    proposed = world.propose([seed], FORWARD)
    edited = corrected(world, seed)
    for occurrence in world.occurrences:
        if (
            world.jobs.get(world.job.id).progress[occurrence.asset_id]
            is not AssetProgress.ANNOTATED
        ):
            world.jobs.mark(world.job.id, occurrence.asset_id, AssetProgress.ANNOTATED)
    world.jobs.complete(world.job.id)
    world.pool.built = 0

    with pytest.raises(JobFinished):
        refresh(world, proposed, [edited])
    world.batches.complete(world.jobs.batch(world.job.id).id)
    with pytest.raises(BatchNotInAnnotation):
        refresh(world, proposed, [edited])
    assert world.pool.built == 0


def test_a_pre_labeled_frame_cannot_seed_a_refresh(world: World) -> None:
    seed = world.seed(1)
    proposed = world.propose([seed], FORWARD)
    (guess,) = world.annotations.enter_unreviewed(
        world.job.id,
        [
            Annotation(
                asset_id=world.at(4).asset_id,
                label_class="car",
                schema_version=1,
                geometry=SEED_BOX,
                provenance="model",
                model_ref="acme/detector@1",
                confidence=0.6,
            )
        ],
    )
    unjudged = Keyframe(
        source_id=world.source_id,
        occurrence_id=world.at(4).id,
        position=4,
        asset_id=world.at(4).asset_id,
        annotation_id=guess.id,
        label_class="car",
        geometry_type=GeometryType.BBOX,
        revision=annotation_revision(guess),
    )
    world.pool.built = 0

    with pytest.raises(AssetNotJudged):
        refresh(world, proposed, [seed, unjudged])
    assert world.pool.built == 0 and [a.id for a in world.stored(4)] == [guess.id]


def changed_picture(world: World, position: int) -> None:
    with world.workspace.unit_of_work() as uow:
        asset = uow.assets.get(world.at(position).asset_id)
        assert asset is not None
        other = world.workspace.blob_store.put(BytesIO(b"another picture"))
        uow.assets.update(asset.model_copy(update={"content_hash": other}))


def dropped_occurrence(world: World, position: int) -> None:
    with world.workspace.unit_of_work() as uow:
        uow.frame_occurrences.delete(world.at(position).id)


def repinned(world: World, car: tuple[GeometryType, ...] = (GeometryType.BBOX,)) -> None:
    SchemaService(world.workspace).create_version(
        world.project.id,
        [
            LabelClass(name="car", geometries=car),
            LabelClass(name="van", geometries=(GeometryType.BBOX,)),
            LabelClass(name="blob", geometries=(GeometryType.POLYGON,)),
            LabelClass(name="bus", geometries=(GeometryType.BBOX,)),
        ],
    )
    world.batches.repin(world.jobs.batch(world.job.id).id)


def test_a_frame_whose_picture_changed_is_refused_all_or_none(long: World) -> None:
    proposed = long.propose([long.seed(1)], FORWARD, end=7)
    old = {p.position: p for p in proposed.proposals}
    changed_picture(long, 4)
    before = long.everything()

    with pytest.raises(ProposalStale, match="content changed"):
        long.service.accept(long.job.id, proposed.origin, [old[2], old[4]])
    assert long.everything() == before
    assert reasons_at(long, proposed.origin, [old[2], old[4]]) == {2: (), 4: ("frame_changed",)}
    long.service.accept(long.job.id, proposed.origin, [old[2]])


def test_a_frame_that_now_decodes_to_another_asset_is_refused(long: World) -> None:
    proposed = long.propose([long.seed(1)], FORWARD, end=7)
    old = {p.position: p for p in proposed.proposals}
    with long.workspace.unit_of_work() as uow:
        uow.frame_occurrences.update(
            long.at(4).model_copy(update={"asset_id": long.at(0).asset_id})
        )
    before = long.everything()

    with pytest.raises(ProposalStale, match="content changed"):
        long.service.accept(long.job.id, proposed.origin, [old[2], old[4]])
    assert long.everything() == before
    assert reasons_at(long, proposed.origin, [old[4]]) == {4: ("frame_changed",)}


def test_a_repinned_batch_makes_the_run_stale_and_refuses_its_refresh(long: World) -> None:
    seed = long.seed(1)
    proposed = long.propose([seed], FORWARD, end=7)
    repinned(long)
    long.pool.built = 0

    assert set(reasons_at(long, proposed.origin, proposed.proposals).values()) == {
        ("schema_changed",)
    }
    with pytest.raises(ProposalStale, match="schema version"):
        refresh(long, proposed, [seed])
    assert long.pool.built == 0


def test_a_range_that_lost_an_end_reads_range_changed(long: World) -> None:
    proposed = long.propose([long.seed(1)], FORWARD, end=7)
    dropped_occurrence(long, 7)

    found = reasons_at(long, proposed.origin, proposed.proposals)

    assert found == {
        **{p: ("range_changed",) for p in range(2, 7)},
        7: ("range_changed", "frame_changed"),
    }


def test_a_refresh_whose_range_lost_an_old_seed_is_refused(long: World) -> None:
    early, late = long.seed(1), long.seed(4)
    proposed = long.propose([early, late], FORWARD, end=7)
    dropped_occurrence(long, 4)
    long.pool.built = 0
    before = long.everything()

    with pytest.raises(ProposalStale, match="every seed"):
        refresh(long, proposed, [early])
    assert long.pool.built == 0 and long.everything() == before

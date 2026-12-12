"""Propagating one object from keyframes: directions, overlap, bounds, refusals, review."""

from __future__ import annotations

import threading
from collections.abc import Iterator, Sequence
from pathlib import Path
from types import TracebackType
from uuid import UUID, uuid4

import pytest
from tests.fixtures.tracks import _import_clip

from visionset.inference import propose_propagation
from visionset.kernel import (
    InferenceSecurityRestricted,
    InvalidSequenceRange,
    InvalidSequenceRequest,
    KeyframeClassMismatch,
    KeyframeSourceMismatch,
    ProposalMismatch,
    ProposalStale,
    SequenceLimitExceeded,
    SequenceSessionUnsupported,
)
from visionset.kernel.domain import (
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
    ProposalStatus,
    SequenceRange,
    SequenceRequest,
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
                model_ref="acme/video@1",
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

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> object:
        self.built += 1
        if self.refusal is not None:
            raise self.refusal
        return self.runner if self.runner is not None else Segmenter(self)


class World:
    def __init__(self, tmp_path: Path, frames: Sequence[int] = range(6)) -> None:
        self.workspace = WorkspaceService.init(tmp_path / "ws")
        self.project = ProjectService(self.workspace).create("clips")
        SchemaService(self.workspace).create_version(
            self.project.id,
            [
                LabelClass(name="car", geometries=(GeometryType.BBOX,)),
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
    else:
        one = world.seed(2)
        seeds = [one.model_copy(update={"annotation_id": uuid4()}) for _ in range(33)]

    with pytest.raises(refusal):
        world.propose(seeds, BOTH, start=start, end=end)
    assert world.pool.built == 0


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

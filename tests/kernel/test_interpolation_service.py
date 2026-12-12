"""InterpolationService: proposals between two keyframes, and the one door they are accepted by."""

from __future__ import annotations

from collections.abc import Collection, Iterator, Sequence
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from PIL import Image

from visionset.kernel import (
    AssetNotJudged,
    InvalidSequenceRange,
    KeyframeClassMismatch,
    KeyframesNotInterpolable,
    KeyframeSourceMismatch,
    ProposalMismatch,
    ProposalStale,
)
from visionset.kernel.domain import (
    Annotation,
    AnnotationJob,
    AssetProgress,
    Attribute,
    BboxGeometry,
    FrameOccurrence,
    Geometry,
    GeometryType,
    IncomingFrame,
    InterpolationProposalSet,
    InterpolationTiming,
    Keyframe,
    KeypointsGeometry,
    LabelClass,
    PolygonGeometry,
    ProposalStatus,
    TimeRange,
    VideoMetadata,
    annotation_revision,
    changed_seeds,
    keyframe_seed,
)
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    JobService,
    ProjectService,
    SchemaService,
    SourceService,
    VideoImportService,
    WorkspaceService,
)
from visionset.kernel.services.interpolation_service import InterpolationService
from visionset.kernel.services.keyframe_service import KeyframeService

SIZE = (16, 12)
CAR = LabelClass(
    name="car",
    geometries=(GeometryType.BBOX,),
    attributes=(Attribute(name="occluded", kind="boolean"),),
)
VAN = LabelClass(name="van", geometries=(GeometryType.BBOX,))
HAND = LabelClass(name="hand", geometries=(GeometryType.KEYPOINTS,))
BLOB = LabelClass(name="blob", geometries=(GeometryType.POLYGON,))
START_BOX = BboxGeometry(x=0.0, y=0.0, width=3.0, height=3.0)
END_BOX = BboxGeometry(x=6.0, y=3.0, width=6.0, height=6.0)


def _jpeg(seed: int) -> bytes:
    width, height = SIZE
    pixels = bytes(
        channel
        for y in range(height)
        for x in range(width)
        for channel in ((x * 7 + seed * 13) % 256, (y * 5 + seed * 29) % 256, (seed * 47) % 256)
    )
    buffer = BytesIO()
    Image.frombytes("RGB", SIZE, pixels).save(buffer, format="JPEG", quality=95)
    return buffer.getvalue()


class Clip:
    def __init__(self, source_id: UUID, batch_id: UUID, occurrences: list[FrameOccurrence]):
        self.source_id = source_id
        self.batch_id = batch_id
        self.occurrences = occurrences

    def at(self, position: int) -> FrameOccurrence:
        return next(o for o in self.occurrences if o.position == position)


class World:
    def __init__(self, tmp_path: Path) -> None:
        self.workspace = WorkspaceService.init(tmp_path / "ws")
        self.batches = BatchService(self.workspace)
        self.jobs = JobService(self.workspace)
        self.annotations = AnnotationService(self.workspace)
        self.keyframes = KeyframeService(self.workspace)
        self.interpolation = InterpolationService(self.workspace)
        self.imports = VideoImportService(self.workspace)
        self.project = ProjectService(self.workspace).create("clips")
        SchemaService(self.workspace).create_version(self.project.id, [CAR, VAN, HAND, BLOB])
        self._clips = 0

    def clip(
        self,
        seeds: Sequence[int],
        *,
        positions: Sequence[int] | None = None,
        drawn_at: Sequence[float | None] | None = None,
        duration: float | None = None,
        ranges: tuple[TimeRange, ...] | None = None,
    ) -> Clip:
        self._clips += 1
        extra = {} if ranges is None else {"ranges": ranges}
        session = self.imports.start(
            self.project.id,
            display_name=f"clip-{self._clips}.webm",
            metadata=VideoMetadata(
                width=SIZE[0],
                height=SIZE[1],
                fps=30.0,
                duration_seconds=float(len(seeds)) if duration is None else duration,
                codec="vp9",
            ),
            extraction_fps=1.0,
            materializer="mediabunny/1.56.1",
            batch_name=f"clip {self._clips}",
            **extra,  # type: ignore[arg-type]
        )
        ordinals = list(range(len(seeds))) if positions is None else list(positions)
        stamps = [None] * len(seeds) if drawn_at is None else list(drawn_at)
        self.imports.append_frames(
            session.id,
            [
                IncomingFrame(
                    ordinal=ordinal,
                    requested_timestamp=float(ordinal),
                    source_timestamp=stamp,
                    width=SIZE[0],
                    height=SIZE[1],
                    content=BytesIO(_jpeg(seed)),
                )
                for ordinal, seed, stamp in zip(ordinals, seeds, stamps, strict=True)
            ],
        )
        batch = self.imports.commit(session.id)
        source_id = self.imports.get(session.id).source_id
        return Clip(source_id, batch.id, SourceService(self.workspace).occurrences(source_id))

    def working(self, batch_id: UUID) -> AnnotationJob:
        self.batches.approve(batch_id, None)
        self.batches.start(batch_id)
        (job,) = self.batches.jobs(batch_id)
        self.jobs.start(job.id)
        return self.jobs.get(job.id)

    def label(
        self,
        job: AnnotationJob,
        asset_id: UUID,
        geometry: Geometry,
        label_class: str = "car",
        attributes: dict[str, bool] | None = None,
    ) -> Annotation:
        return self.annotations.add(
            job.id,
            [
                Annotation(
                    asset_id=asset_id,
                    label_class=label_class,
                    schema_version=1,
                    geometry=geometry,
                    attributes=dict(attributes or {}),
                    provenance="human",
                )
            ],
        )[0]

    def keyframe(
        self,
        job: AnnotationJob,
        occurrence: FrameOccurrence,
        geometry: Geometry,
        label_class: str = "car",
        attributes: dict[str, bool] | None = None,
    ) -> Keyframe:
        label = self.label(job, occurrence.asset_id, geometry, label_class, attributes)
        return self.keyframes.resolve(job.id, occurrence.id, label.id)

    def boxes(self, job: AnnotationJob, clip: Clip, first: int, last: int) -> tuple[Keyframe, ...]:
        return (
            self.keyframe(job, clip.at(first), START_BOX, attributes={"occluded": False}),
            self.keyframe(job, clip.at(last), END_BOX, attributes={"occluded": True}),
        )

    def stored(self, asset_id: UUID) -> list[Annotation]:
        with self.workspace.unit_of_work() as uow:
            return uow.annotations.list(asset_id)

    def progress(self, job: AnnotationJob, asset_id: UUID) -> AssetProgress:
        return self.jobs.get(job.id).progress[asset_id]


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    made = World(tmp_path)
    yield made
    made.workspace.close()


def test_boxes_between_two_keyframes_are_proposed_and_nothing_is_written(world: World) -> None:
    clip = world.clip((0, 1, 2, 3))
    job = world.working(clip.batch_id)
    start, end = world.boxes(job, clip, 0, 3)

    proposed = world.interpolation.propose(job.id, start, end)

    assert proposed.origin.start == start and proposed.origin.end == end
    assert proposed.origin.timing is InterpolationTiming.TIMESTAMP
    assert [p.position for p in proposed.proposals] == [1, 2]
    assert [p.fraction for p in proposed.proposals] == [pytest.approx(1 / 3), pytest.approx(2 / 3)]
    assert proposed.proposals[0].geometry == BboxGeometry(x=2.0, y=1.0, width=4.0, height=4.0)
    assert proposed.proposals[1].geometry == BboxGeometry(x=4.0, y=2.0, width=5.0, height=5.0)
    assert all(p.attributes == {"occluded": False} for p in proposed.proposals)
    assert proposed.skipped == ()
    for position in (1, 2):
        assert world.stored(clip.at(position).asset_id) == []
        assert world.progress(job, clip.at(position).asset_id) is AssetProgress.UNANNOTATED
    assert world.interpolation.propose(job.id, start, end) == proposed


def test_accepting_writes_a_persons_labels_and_leaves_the_keyframes_unchanged(
    world: World,
) -> None:
    clip = world.clip((0, 1, 2, 3))
    job = world.working(clip.batch_id)
    start, end = world.boxes(job, clip, 0, 3)
    endpoints_before = [world.stored(clip.at(p).asset_id) for p in (0, 3)]
    proposed = world.interpolation.propose(job.id, start, end)

    accepted = world.interpolation.accept(job.id, proposed.origin, proposed.proposals)

    assert accepted.already_accepted == 0
    assert [a.id for a in accepted.written] == [p.id for p in proposed.proposals]
    for proposal in proposed.proposals:
        (label,) = world.stored(proposal.asset_id)
        assert (label.id, label.geometry, label.provenance) == (
            proposal.id,
            proposal.geometry,
            "human",
        )
        assert label.inference is None and label.job_id == job.id
        assert world.progress(job, proposal.asset_id) is AssetProgress.ANNOTATED
    assert [world.stored(clip.at(p).asset_id) for p in (0, 3)] == endpoints_before
    assert world.keyframes.resolve(job.id, start.occurrence_id, start.annotation_id) == start
    assert world.keyframes.resolve(job.id, end.occurrence_id, end.annotation_id) == end

    again = world.interpolation.accept(job.id, proposed.origin, proposed.proposals)
    assert (again.written, again.already_accepted) == ((), 2)


def test_a_reviewer_may_accept_some_proposals_and_reject_the_rest(world: World) -> None:
    clip = world.clip((0, 1, 2, 3))
    job = world.working(clip.batch_id)
    proposed = world.interpolation.propose(job.id, *world.boxes(job, clip, 0, 3))
    kept, rejected = proposed.proposals

    world.interpolation.accept(job.id, proposed.origin, [kept])

    assert [a.id for a in world.stored(kept.asset_id)] == [kept.id]
    assert world.stored(rejected.asset_id) == []
    assert world.progress(job, rejected.asset_id) is AssetProgress.UNANNOTATED


def test_keypoints_are_interpolated_point_by_point(world: World) -> None:
    clip = world.clip((0, 1, 2))
    job = world.working(clip.batch_id)
    start = world.keyframe(
        job, clip.at(0), KeypointsGeometry(points=[(0.0, 0.0), (4.0, 4.0)]), "hand"
    )
    end = world.keyframe(
        job, clip.at(2), KeypointsGeometry(points=[(2.0, 6.0), (4.0, 0.0)]), "hand"
    )

    (proposal,) = world.interpolation.propose(job.id, start, end).proposals

    assert proposal.geometry == KeypointsGeometry(points=[(1.0, 3.0), (4.0, 2.0)])


def test_a_gap_gets_no_proposal_and_widens_the_distance(world: World) -> None:
    clip = world.clip(
        (0, 1, 5, 6),
        positions=(0, 1, 5, 6),
        duration=10.0,
        ranges=(
            TimeRange(start_seconds=0.0, end_seconds=2.0),
            TimeRange(start_seconds=5.0, end_seconds=7.0),
        ),
    )
    job = world.working(clip.batch_id)

    proposed = world.interpolation.propose(job.id, *world.boxes(job, clip, 0, 6))

    assert [p.position for p in proposed.proposals] == [1, 5]
    assert [p.fraction for p in proposed.proposals] == [pytest.approx(1 / 6), pytest.approx(5 / 6)]


def test_variable_frame_timing_is_interpolated_in_time(world: World) -> None:
    clip = world.clip((0, 1, 2, 3), drawn_at=(0.0, 0.3, 0.6, 3.0))
    job = world.working(clip.batch_id)

    proposed = world.interpolation.propose(job.id, *world.boxes(job, clip, 0, 3))

    assert proposed.origin.timing is InterpolationTiming.TIMESTAMP
    assert [p.fraction for p in proposed.proposals] == [pytest.approx(0.1), pytest.approx(0.2)]
    box = proposed.proposals[0].geometry
    assert isinstance(box, BboxGeometry)
    assert (box.x, box.y, box.width, box.height) == pytest.approx((0.6, 0.3, 3.3, 3.3))


def test_one_asset_at_two_occurrences_gets_a_proposal_at_each(world: World) -> None:
    clip = world.clip((0, 5, 5, 3))
    job = world.working(clip.batch_id)
    assert clip.at(1).asset_id == clip.at(2).asset_id

    proposed = world.interpolation.propose(job.id, *world.boxes(job, clip, 0, 3))
    first, second = proposed.proposals
    assert first.id != second.id and first.geometry != second.geometry

    world.interpolation.accept(job.id, proposed.origin, proposed.proposals)

    assert {a.id for a in world.stored(clip.at(1).asset_id)} == {first.id, second.id}


def test_a_frame_holding_the_start_keyframes_asset_gains_a_label_beside_it(
    world: World,
) -> None:
    clip = world.clip((0, 0, 3))
    job = world.working(clip.batch_id)
    assert clip.at(0).asset_id == clip.at(1).asset_id
    start, end = world.boxes(job, clip, 0, 2)
    (keyframe_label,) = world.stored(start.asset_id)

    proposed = world.interpolation.propose(job.id, start, end)
    world.interpolation.accept(job.id, proposed.origin, proposed.proposals)

    labels = {a.id: a for a in world.stored(start.asset_id)}
    assert set(labels) == {keyframe_label.id, proposed.proposals[0].id}
    assert labels[keyframe_label.id] == keyframe_label
    assert annotation_revision(labels[keyframe_label.id]) == start.revision


def test_frames_nobody_may_label_now_are_skipped_not_proposed(world: World) -> None:
    clip = world.clip((0, 1, 2, 3, 4))
    job = world.working(clip.batch_id)
    start, end = world.boxes(job, clip, 0, 4)
    world.annotations.enter_unreviewed(
        job.id,
        [
            Annotation(
                asset_id=clip.at(1).asset_id,
                label_class="car",
                schema_version=1,
                geometry=START_BOX,
                provenance="model",
                model_ref="acme/detector@abc123",
            )
        ],
    )
    world.jobs.mark(job.id, clip.at(2).asset_id, AssetProgress.SKIPPED)
    world.label(job, clip.at(3).asset_id, END_BOX, "van")

    proposed = world.interpolation.propose(job.id, start, end)

    assert [p.position for p in proposed.proposals] == [3]
    assert [(s.position, s.progress) for s in proposed.skipped] == [
        (1, AssetProgress.PRE_LABELED),
        (2, AssetProgress.SKIPPED),
    ]


def test_adjacent_keyframes_propose_nothing(world: World) -> None:
    clip = world.clip((0, 1))
    job = world.working(clip.batch_id)

    proposed = world.interpolation.propose(job.id, *world.boxes(job, clip, 0, 1))

    assert proposed.proposals == () and proposed.skipped == ()


def test_keyframes_out_of_order_or_at_one_position_are_refused(world: World) -> None:
    clip = world.clip((0, 1, 2))
    job = world.working(clip.batch_id)
    start, end = world.boxes(job, clip, 0, 2)
    other = world.keyframe(job, clip.at(0), END_BOX)

    with pytest.raises(InvalidSequenceRange):
        world.interpolation.propose(job.id, end, start)
    with pytest.raises(InvalidSequenceRange):
        world.interpolation.propose(job.id, start, other)


def test_keyframes_of_two_sources_are_refused(world: World) -> None:
    first, second = world.clip((0, 1, 2)), world.clip((7, 8, 9))
    first_job, second_job = world.working(first.batch_id), world.working(second.batch_id)
    start = world.keyframe(first_job, first.at(0), START_BOX)
    world.keyframe(second_job, second.at(2), END_BOX)
    (foreign,) = world.stored(second.at(2).asset_id)
    end = Keyframe(
        source_id=second.source_id,
        occurrence_id=second.at(2).id,
        position=2,
        asset_id=second.at(2).asset_id,
        annotation_id=foreign.id,
        label_class="car",
        geometry_type=GeometryType.BBOX,
        revision=annotation_revision(foreign),
    )

    with pytest.raises(KeyframeSourceMismatch):
        world.interpolation.propose(first_job.id, start, end)


def test_keyframes_of_two_classes_are_refused(world: World) -> None:
    clip = world.clip((0, 1, 2))
    job = world.working(clip.batch_id)
    start = world.keyframe(job, clip.at(0), START_BOX, "car")
    end = world.keyframe(job, clip.at(2), END_BOX, "van")

    with pytest.raises(KeyframeClassMismatch):
        world.interpolation.propose(job.id, start, end)


@pytest.mark.parametrize(
    ("label_class", "start_geometry", "end_geometry"),
    [
        (
            "blob",
            PolygonGeometry(points=[(0.0, 0.0), (4.0, 0.0), (4.0, 4.0)]),
            PolygonGeometry(points=[(1.0, 0.0), (5.0, 0.0), (5.0, 4.0)]),
        ),
        (
            "hand",
            KeypointsGeometry(points=[(0.0, 0.0)]),
            KeypointsGeometry(points=[(1.0, 1.0), (2.0, 2.0)]),
        ),
    ],
    ids=["polygon", "keypoint-count"],
)
def test_geometry_with_no_linear_correspondence_is_refused(
    world: World, label_class: str, start_geometry: Geometry, end_geometry: Geometry
) -> None:
    clip = world.clip((0, 1, 2))
    job = world.working(clip.batch_id)
    start = world.keyframe(job, clip.at(0), start_geometry, label_class)
    end = world.keyframe(job, clip.at(2), end_geometry, label_class)

    with pytest.raises(KeyframesNotInterpolable):
        world.interpolation.propose(job.id, start, end)
    assert world.stored(clip.at(1).asset_id) == []


def test_a_keyframe_nobody_judged_is_refused(world: World) -> None:
    clip = world.clip((0, 1, 2))
    job = world.working(clip.batch_id)
    start = world.keyframe(job, clip.at(0), START_BOX)
    (unjudged,) = world.annotations.enter_unreviewed(
        job.id,
        [
            Annotation(
                asset_id=clip.at(2).asset_id,
                label_class="car",
                schema_version=1,
                geometry=END_BOX,
                provenance="model",
                model_ref="acme/detector@abc123",
            )
        ],
    )
    end = start.model_copy(
        update={
            "occurrence_id": clip.at(2).id,
            "position": 2,
            "asset_id": clip.at(2).asset_id,
            "annotation_id": unjudged.id,
            "revision": annotation_revision(unjudged),
        }
    )

    with pytest.raises(AssetNotJudged):
        world.interpolation.propose(job.id, start, end)


def test_a_keyframe_edited_since_it_was_read_is_stale(world: World) -> None:
    clip = world.clip((0, 1, 2))
    job = world.working(clip.batch_id)
    start, end = world.boxes(job, clip, 0, 2)
    proposed = world.interpolation.propose(job.id, start, end)
    (stored,) = world.stored(end.asset_id)
    world.annotations.update(
        job.id, [stored.model_copy(update={"geometry": BboxGeometry(x=1, y=1, width=2, height=2)})]
    )

    with pytest.raises(ProposalStale):
        world.interpolation.propose(job.id, start, end)
    with pytest.raises(ProposalStale):
        world.interpolation.accept(job.id, proposed.origin, proposed.proposals)
    assert world.stored(clip.at(1).asset_id) == []


def test_a_frame_whose_progress_moved_is_stale_and_nothing_is_written(world: World) -> None:
    clip = world.clip((0, 1, 2, 3))
    job = world.working(clip.batch_id)
    proposed = world.interpolation.propose(job.id, *world.boxes(job, clip, 0, 3))
    world.jobs.mark(job.id, clip.at(2).asset_id, AssetProgress.SKIPPED)

    with pytest.raises(ProposalStale):
        world.interpolation.accept(job.id, proposed.origin, proposed.proposals)
    assert world.stored(clip.at(1).asset_id) == []


def test_an_edited_proposal_or_a_foreign_origin_is_a_mismatch(world: World) -> None:
    clip = world.clip((0, 1, 2))
    job = world.working(clip.batch_id)
    proposed = world.interpolation.propose(job.id, *world.boxes(job, clip, 0, 2))
    (proposal,) = proposed.proposals
    edited = proposal.model_copy(update={"geometry": START_BOX})

    with pytest.raises(ProposalMismatch):
        world.interpolation.accept(job.id, proposed.origin, [edited])
    with pytest.raises(ProposalMismatch):
        world.interpolation.accept(job.id, proposed.origin, [])
    foreign = proposed.origin.model_copy(update={"job_id": clip.batch_id})
    with pytest.raises(ProposalMismatch):
        world.interpolation.accept(job.id, foreign, [proposal])
    assert world.stored(proposal.asset_id) == []


def _statuses(
    world: World, job: AnnotationJob, proposed: InterpolationProposalSet, **kwargs: Collection[UUID]
) -> list[ProposalStatus]:
    verdicts = world.interpolation.review(job.id, proposed.origin, proposed.proposals, **kwargs)
    assert [v.proposal_id for v in verdicts] == [p.id for p in proposed.proposals]
    return [v.status for v in verdicts]


def test_review_reports_a_fresh_proposal_as_pending_and_writes_nothing(world: World) -> None:
    clip = world.clip((0, 1, 2, 3))
    job = world.working(clip.batch_id)
    proposed = world.interpolation.propose(job.id, *world.boxes(job, clip, 0, 3))

    assert _statuses(world, job, proposed) == [ProposalStatus.PENDING] * 2
    for position in (1, 2):
        assert world.stored(clip.at(position).asset_id) == []
        assert world.progress(job, clip.at(position).asset_id) is AssetProgress.UNANNOTATED


def test_a_partial_accept_leaves_the_rest_pending_and_repeating_it_is_idempotent(
    world: World,
) -> None:
    clip = world.clip((0, 1, 2, 3))
    job = world.working(clip.batch_id)
    start, end = world.boxes(job, clip, 0, 3)
    proposed = world.interpolation.propose(job.id, start, end)
    kept, left = proposed.proposals
    endpoints = [world.stored(clip.at(p).asset_id) for p in (0, 3)]

    world.interpolation.accept(job.id, proposed.origin, [kept])
    again = world.interpolation.accept(job.id, proposed.origin, [kept])

    assert (again.written, again.already_accepted) == ((), 1)
    assert _statuses(world, job, proposed) == [ProposalStatus.ACCEPTED, ProposalStatus.PENDING]
    assert world.stored(left.asset_id) == []
    assert [world.stored(clip.at(p).asset_id) for p in (0, 3)] == endpoints
    assert world.keyframes.resolve(job.id, start.occurrence_id, start.annotation_id) == start


def test_review_reports_proposals_stale_after_a_keyframe_is_edited(world: World) -> None:
    clip = world.clip((0, 1, 2, 3))
    job = world.working(clip.batch_id)
    start, end = world.boxes(job, clip, 0, 3)
    proposed = world.interpolation.propose(job.id, start, end)
    world.annotations.update(
        job.id,
        [
            Annotation(
                id=start.annotation_id,
                asset_id=start.asset_id,
                label_class="car",
                schema_version=1,
                geometry=END_BOX,
                attributes={"occluded": False},
                provenance="human",
            )
        ],
    )

    assert _statuses(world, job, proposed) == [ProposalStatus.STALE] * 2
    assert world.stored(clip.at(1).asset_id) == []


def test_review_reports_the_callers_rejections_and_stores_nothing(world: World) -> None:
    clip = world.clip((0, 1, 2, 3))
    job = world.working(clip.batch_id)
    proposed = world.interpolation.propose(job.id, *world.boxes(job, clip, 0, 3))
    first, _ = proposed.proposals

    assert _statuses(world, job, proposed, rejected={first.id}) == [
        ProposalStatus.REJECTED,
        ProposalStatus.PENDING,
    ]
    assert _statuses(world, job, proposed) == [ProposalStatus.PENDING] * 2
    assert world.stored(first.asset_id) == []


def test_a_stored_label_beats_a_rejection(world: World) -> None:
    clip = world.clip((0, 1, 2, 3))
    job = world.working(clip.batch_id)
    proposed = world.interpolation.propose(job.id, *world.boxes(job, clip, 0, 3))
    first, second = proposed.proposals
    world.interpolation.accept(job.id, proposed.origin, [first])

    assert _statuses(world, job, proposed, rejected={first.id, second.id}) == [
        ProposalStatus.ACCEPTED,
        ProposalStatus.REJECTED,
    ]


def test_review_refuses_an_edited_proposal_and_another_jobs_origin(world: World) -> None:
    clip = world.clip((0, 1, 2, 3))
    job = world.working(clip.batch_id)
    proposed = world.interpolation.propose(job.id, *world.boxes(job, clip, 0, 3))
    edited = proposed.proposals[0].model_copy(update={"geometry": END_BOX})

    with pytest.raises(ProposalMismatch):
        world.interpolation.review(job.id, proposed.origin, [edited])
    with pytest.raises(ProposalMismatch):
        world.interpolation.review(uuid4(), proposed.origin, proposed.proposals)


def test_review_lists_each_distinct_proposal_once_in_input_order(world: World) -> None:
    clip = world.clip((0, 1, 2, 3))
    job = world.working(clip.batch_id)
    proposed = world.interpolation.propose(job.id, *world.boxes(job, clip, 0, 3))
    first, second = proposed.proposals

    verdicts = world.interpolation.review(job.id, proposed.origin, [second, first, second])

    assert [v.proposal_id for v in verdicts] == [second.id, first.id]
    assert world.interpolation.review(job.id, proposed.origin, []) == ()


class Chain:
    """Three keyframes on one clip, at 0, 3 and 6, and the two spans between them."""

    def __init__(self, world: World) -> None:
        self.world = world
        self.clip = world.clip(tuple(range(7)))
        self.job = world.working(self.clip.batch_id)
        self.first, self.middle, self.last = (
            world.keyframe(self.job, self.clip.at(position), box)
            for position, box in ((0, START_BOX), (3, END_BOX), (6, START_BOX))
        )
        self.left = world.interpolation.propose(self.job.id, self.first, self.middle)
        self.right = world.interpolation.propose(self.job.id, self.middle, self.last)

    def statuses(self, proposed: InterpolationProposalSet) -> list[ProposalStatus]:
        return _statuses(self.world, self.job, proposed)

    def edit(self, keyframe: Keyframe) -> None:
        (label,) = self.world.stored(keyframe.asset_id)
        self.world.annotations.update(
            self.job.id,
            [label.model_copy(update={"geometry": BboxGeometry(x=1, y=1, width=2, height=2)})],
        )

    def between(self) -> list[list[Annotation]]:
        return [self.world.stored(self.clip.at(p).asset_id) for p in (1, 2, 4, 5)]

    def progress(self) -> list[AssetProgress]:
        return [self.world.progress(self.job, self.clip.at(p).asset_id) for p in (1, 2, 4, 5)]


@pytest.fixture
def chain(world: World) -> Chain:
    return Chain(world)


def test_editing_a_keyframe_makes_stale_only_the_proposals_that_depend_on_it(
    chain: Chain,
) -> None:
    chain.edit(chain.first)

    assert chain.statuses(chain.left) == [ProposalStatus.STALE] * 2
    assert chain.statuses(chain.right) == [ProposalStatus.PENDING] * 2
    accepted = chain.world.interpolation.accept(
        chain.job.id, chain.right.origin, chain.right.proposals
    )
    assert [a.id for a in accepted.written] == [p.id for p in chain.right.proposals]


def test_editing_a_keyframe_two_spans_share_makes_both_stale(chain: Chain) -> None:
    chain.edit(chain.middle)

    assert chain.statuses(chain.left) == [ProposalStatus.STALE] * 2
    assert chain.statuses(chain.right) == [ProposalStatus.STALE] * 2


def test_deleting_a_keyframe_makes_its_dependents_stale_not_missing(chain: Chain) -> None:
    chain.world.annotations.delete(chain.job.id, [chain.last.annotation_id])

    assert chain.statuses(chain.right) == [ProposalStatus.STALE] * 2
    assert chain.statuses(chain.left) == [ProposalStatus.PENDING] * 2
    with pytest.raises(ProposalStale, match=str(chain.last.annotation_id)):
        chain.world.interpolation.accept(chain.job.id, chain.right.origin, chain.right.proposals)


@pytest.mark.parametrize("change", ["edit", "delete"])
def test_a_stale_acceptance_fails_whole_and_writes_nothing(chain: Chain, change: str) -> None:
    if change == "edit":
        chain.edit(chain.middle)
    else:
        chain.world.annotations.delete(chain.job.id, [chain.middle.annotation_id])
    before = (chain.between(), chain.progress())

    for proposed in (chain.left, chain.right):
        with pytest.raises(ProposalStale):
            chain.world.interpolation.accept(chain.job.id, proposed.origin, proposed.proposals)

    assert (chain.between(), chain.progress()) == before
    assert chain.between() == [[], [], [], []]


def test_labels_accepted_before_a_seed_changes_are_left_as_they_were(chain: Chain) -> None:
    kept, left = chain.left.proposals
    chain.world.interpolation.accept(chain.job.id, chain.left.origin, [kept])
    (label,) = chain.world.stored(kept.asset_id)

    chain.edit(chain.first)

    assert chain.statuses(chain.left) == [ProposalStatus.ACCEPTED, ProposalStatus.STALE]
    assert chain.world.stored(kept.asset_id) == [label]
    assert chain.world.progress(chain.job, kept.asset_id) is AssetProgress.ANNOTATED
    assert chain.world.stored(left.asset_id) == []
    assert label.derivation is not None
    current = {a.id: a for a in chain.world.stored(chain.first.asset_id)}
    current |= {a.id: a for a in chain.world.stored(chain.middle.asset_id)}
    assert changed_seeds(label.derivation, current) == (keyframe_seed(chain.first),)

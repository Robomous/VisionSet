"""KeyframeService: judged annotations at frame occurrences, and the revision they carry."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator, Sequence
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from PIL import Image

from visionset.kernel import (
    AnnotationNotAtOccurrence,
    AssetNotInJob,
    AssetNotJudged,
    AssetNotWritable,
    BatchNotInAnnotation,
    FrameOccurrenceNotFound,
    JobFinished,
    JobNotFound,
    KeyframeClassMismatch,
    KeyframeSourceMismatch,
    SourceNotFound,
)
from visionset.kernel.domain import (
    Annotation,
    AnnotationJob,
    AssetProgress,
    BboxGeometry,
    BySize,
    FrameOccurrence,
    GeometryType,
    IncomingFrame,
    Keyframe,
    LabelClass,
    TimeRange,
    VideoMetadata,
    annotation_revision,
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
from visionset.kernel.services.keyframe_service import KeyframeService

SIZE = (16, 12)
CAR = LabelClass(name="car", geometries=(GeometryType.BBOX,))
VAN = LabelClass(name="van", geometries=(GeometryType.BBOX,))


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


def _frame(ordinal: int, seed: int, timestamp: float | None = None) -> IncomingFrame:
    return IncomingFrame(
        ordinal=ordinal,
        requested_timestamp=float(ordinal),
        source_timestamp=timestamp,
        width=SIZE[0],
        height=SIZE[1],
        content=BytesIO(_jpeg(seed)),
    )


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
        self.imports = VideoImportService(self.workspace)
        self.project = ProjectService(self.workspace).create("clips")
        SchemaService(self.workspace).create_version(self.project.id, [CAR, VAN])
        self._clips = 0

    def clip(
        self,
        seeds: Sequence[int] = (0, 1, 2),
        *,
        positions: Sequence[int] | None = None,
        duration: float | None = None,
        ranges: tuple[TimeRange, ...] | None = None,
    ) -> Clip:
        session = self.begin(len(seeds), duration=duration, ranges=ranges)
        return self.finish(session, seeds, positions=positions)

    def begin(
        self,
        frames: int,
        *,
        duration: float | None = None,
        ranges: tuple[TimeRange, ...] | None = None,
    ) -> UUID:
        """Start a clip's import, which registers its source, and commit nothing yet."""
        self._clips += 1
        extra = {} if ranges is None else {"ranges": ranges}
        session = self.imports.start(
            self.project.id,
            display_name=f"clip-{self._clips}.webm",
            metadata=VideoMetadata(
                width=SIZE[0],
                height=SIZE[1],
                fps=30.0,
                duration_seconds=float(frames) if duration is None else duration,
                codec="vp9",
            ),
            extraction_fps=1.0,
            materializer="mediabunny/1.56.1",
            batch_name=f"clip {self._clips}",
            **extra,  # type: ignore[arg-type]
        )
        return session.id

    def finish(
        self, session_id: UUID, seeds: Sequence[int], *, positions: Sequence[int] | None = None
    ) -> Clip:
        ordinals = list(range(len(seeds))) if positions is None else list(positions)
        self.imports.append_frames(
            session_id, [_frame(o, s) for o, s in zip(ordinals, seeds, strict=True)]
        )
        batch = self.imports.commit(session_id)
        source_id = self.imports.get(session_id).source_id
        return Clip(source_id, batch.id, SourceService(self.workspace).occurrences(source_id))

    def working(self, batch_id: UUID, *, size: int | None = None) -> list[AnnotationJob]:
        self.batches.approve(batch_id, None if size is None else BySize(size=size))
        self.batches.start(batch_id)
        jobs = self.batches.jobs(batch_id)
        for job in jobs:
            self.jobs.start(job.id)
        return [self.jobs.get(job.id) for job in jobs]

    def box(self, job: AnnotationJob, asset_id: UUID, label_class: str = "car") -> Annotation:
        return self.annotations.add(
            job.id,
            [
                Annotation(
                    asset_id=asset_id,
                    label_class=label_class,
                    schema_version=1,
                    geometry=BboxGeometry(x=1.0, y=1.0, width=5.0, height=5.0),
                    provenance="human",
                )
            ],
        )[0]

    def progress(self, job: AnnotationJob, asset_id: UUID) -> AssetProgress:
        return self.jobs.get(job.id).progress[asset_id]


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    made = World(tmp_path)
    yield made
    made.workspace.close()


def _pre_labeled(world: World, job: AnnotationJob, asset_id: UUID) -> Annotation:
    (stored,) = world.annotations.enter_unreviewed(
        job.id,
        [
            Annotation(
                asset_id=asset_id,
                label_class="car",
                schema_version=1,
                geometry=BboxGeometry(x=1.0, y=1.0, width=5.0, height=5.0),
                provenance="model",
                model_ref="acme/detector@abc123",
                confidence=0.6,
            )
        ],
    )
    assert world.progress(job, asset_id) is AssetProgress.PRE_LABELED
    return stored


def _label(**changes: object) -> Annotation:
    base = Annotation(
        asset_id=uuid4(),
        label_class="car",
        schema_version=1,
        geometry=BboxGeometry(x=1.0, y=1.0, width=5.0, height=5.0),
        attributes={"color": "red", "seats": 4},
        provenance="human",
    )
    return base.model_copy(update=changes)


# --- revision ----------------------------------------------------------------


def test_a_revision_is_a_stable_sha256_of_the_judged_content() -> None:
    label = _label()
    assert annotation_revision(label) == annotation_revision(label.model_copy())
    assert len(annotation_revision(label)) == 64
    canonical = (
        '{"attributes":{"color":"red","seats":4.0},'
        '"geometry":{"height":5.0,"type":"bbox","width":5.0,"x":1.0,"y":1.0},'
        '"label_class":"car","schema_version":1}'
    )
    assert annotation_revision(label) == hashlib.sha256(canonical.encode()).hexdigest()


def test_a_revision_ignores_attribute_order() -> None:
    assert annotation_revision(_label(attributes={"color": "red", "seats": 4})) == (
        annotation_revision(_label(attributes={"seats": 4, "color": "red"}))
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"label_class": "van"},
        {"schema_version": 2},
        {"geometry": BboxGeometry(x=2.0, y=1.0, width=5.0, height=5.0)},
        {"attributes": {"color": "blue", "seats": 4}},
        {"attributes": {"color": "red"}},
    ],
)
def test_a_revision_changes_when_judged_content_changes(changes: dict[str, object]) -> None:
    assert annotation_revision(_label(**changes)) != annotation_revision(_label())


def test_a_revision_ignores_identity_and_provenance() -> None:
    label = _label()
    other = label.model_copy(
        update={
            "id": uuid4(),
            "asset_id": uuid4(),
            "provenance": "model",
            "model_ref": "acme/detector@abc123",
            "confidence": 0.4,
            "job_id": uuid4(),
        }
    )
    assert annotation_revision(other) == annotation_revision(label)


# --- resolving ---------------------------------------------------------------


def test_a_judged_annotation_resolves_to_a_keyframe(world: World) -> None:
    clip = world.clip()
    (job,) = world.working(clip.batch_id)
    box = world.box(job, clip.at(1).asset_id)

    keyframe = world.keyframes.resolve(job.id, clip.at(1).id, box.id)

    assert keyframe == Keyframe(
        source_id=clip.source_id,
        occurrence_id=clip.at(1).id,
        position=1,
        asset_id=clip.at(1).asset_id,
        annotation_id=box.id,
        label_class="car",
        geometry_type=GeometryType.BBOX,
        revision=annotation_revision(box),
    )
    assert (
        world.keyframes.resolve(
            job.id, clip.at(1).id, box.id, source_id=clip.source_id, label_class="car"
        )
        == keyframe
    )


def test_resolving_changes_nothing(world: World) -> None:
    clip = world.clip()
    (job,) = world.working(clip.batch_id)
    box = world.box(job, clip.at(0).asset_id)
    before = world.annotations.for_asset(job.id, clip.at(0).asset_id)
    progress = world.jobs.get(job.id)

    world.keyframes.resolve(job.id, clip.at(0).id, box.id)
    world.keyframes.list(job.id, clip.source_id)

    assert world.annotations.for_asset(job.id, clip.at(0).asset_id) == before
    assert world.jobs.get(job.id) == progress


def test_a_model_label_nobody_judged_is_no_keyframe_until_confirmed(world: World) -> None:
    clip = world.clip()
    (job,) = world.working(clip.batch_id)
    model_box = _pre_labeled(world, job, clip.at(0).asset_id)

    with pytest.raises(AssetNotJudged):
        world.keyframes.resolve(job.id, clip.at(0).id, model_box.id)
    assert world.keyframes.list(job.id, clip.source_id) == []

    world.jobs.confirm_pre_labeled(job.id)
    keyframe = world.keyframes.resolve(job.id, clip.at(0).id, model_box.id)
    assert keyframe.annotation_id == model_box.id
    assert keyframe.revision == annotation_revision(model_box)
    assert [k.annotation_id for k in world.keyframes.list(job.id, clip.source_id)] == [model_box.id]


def test_an_annotation_on_another_asset_is_refused(world: World) -> None:
    clip = world.clip()
    (job,) = world.working(clip.batch_id)
    box = world.box(job, clip.at(0).asset_id)
    with pytest.raises(AnnotationNotAtOccurrence):
        world.keyframes.resolve(job.id, clip.at(1).id, box.id)


def test_an_occurrence_of_another_source_is_refused_when_a_source_is_named(
    world: World,
) -> None:
    first, second = world.clip(), world.clip(seeds=(7, 8, 9))
    jobs = world.working(first.batch_id) + world.working(second.batch_id)
    job = next(j for j in jobs if first.at(0).asset_id in j.progress)
    box = world.box(job, first.at(0).asset_id)
    with pytest.raises(KeyframeSourceMismatch):
        world.keyframes.resolve(job.id, first.at(0).id, box.id, source_id=second.source_id)
    with pytest.raises(FrameOccurrenceNotFound):
        world.keyframes.resolve(job.id, uuid4(), box.id)


def test_a_class_other_than_the_one_asked_is_refused(world: World) -> None:
    clip = world.clip()
    (job,) = world.working(clip.batch_id)
    box = world.box(job, clip.at(0).asset_id, "van")
    with pytest.raises(KeyframeClassMismatch):
        world.keyframes.resolve(job.id, clip.at(0).id, box.id, label_class="car")
    assert (
        world.keyframes.resolve(job.id, clip.at(0).id, box.id, label_class="van").label_class
        == "van"
    )


def test_an_asset_the_job_does_not_carry_is_refused(world: World) -> None:
    clip = world.clip(seeds=(0, 1, 2, 3))
    first, second = world.working(clip.batch_id, size=2)
    held = world.box(first, clip.at(0).asset_id)
    with pytest.raises(AssetNotInJob):
        world.keyframes.resolve(second.id, clip.at(0).id, held.id)
    assert world.keyframes.list(second.id, clip.source_id) == []


def test_an_asset_whose_labeling_is_over_is_refused(world: World) -> None:
    clip = world.clip()
    (job,) = world.working(clip.batch_id)
    box = world.box(job, clip.at(0).asset_id)
    world.jobs.mark(job.id, clip.at(0).asset_id, AssetProgress.REVIEW_PENDING)
    world.jobs.mark(job.id, clip.at(0).asset_id, AssetProgress.ACCEPTED)
    with pytest.raises(AssetNotWritable):
        world.keyframes.resolve(job.id, clip.at(0).id, box.id)
    assert world.keyframes.list(job.id, clip.source_id) == []


def test_a_finished_job_or_a_settled_batch_offers_no_keyframe(world: World) -> None:
    clip = world.clip()
    (job,) = world.working(clip.batch_id)
    box = world.box(job, clip.at(0).asset_id)
    for occurrence in clip.occurrences:
        if world.progress(job, occurrence.asset_id) is not AssetProgress.ANNOTATED:
            world.jobs.mark(job.id, occurrence.asset_id, AssetProgress.ANNOTATED)
    world.jobs.complete(job.id)
    with pytest.raises(JobFinished):
        world.keyframes.resolve(job.id, clip.at(0).id, box.id)
    with pytest.raises(JobFinished):
        world.keyframes.list(job.id, clip.source_id)

    world.batches.complete(clip.batch_id)
    with pytest.raises(BatchNotInAnnotation):
        world.keyframes.resolve(job.id, clip.at(0).id, box.id)


def test_an_unknown_job_or_source_is_not_found(world: World) -> None:
    clip = world.clip()
    (job,) = world.working(clip.batch_id)
    with pytest.raises(JobNotFound):
        world.keyframes.list(uuid4(), clip.source_id)
    with pytest.raises(SourceNotFound):
        world.keyframes.list(job.id, uuid4())


def test_a_source_of_another_project_is_not_found(world: World) -> None:
    clip = world.clip()
    (job,) = world.working(clip.batch_id)
    other = ProjectService(world.workspace).create("other")
    SchemaService(world.workspace).create_version(other.id, [CAR])
    foreign = world.imports.start(
        other.id,
        display_name="foreign.webm",
        metadata=VideoMetadata(
            width=SIZE[0], height=SIZE[1], fps=30.0, duration_seconds=1.0, codec="vp9"
        ),
        extraction_fps=1.0,
        materializer="mediabunny/1.56.1",
        batch_name="foreign",
    )
    with pytest.raises(SourceNotFound):
        world.keyframes.list(job.id, world.imports.get(foreign.id).source_id)


# --- identity ----------------------------------------------------------------


def test_identical_frames_are_distinct_keyframes(world: World) -> None:
    clip = world.clip(seeds=(9, 9, 4))
    first, second = clip.at(0), clip.at(1)
    assert first.asset_id == second.asset_id
    (job,) = world.working(clip.batch_id)
    box = world.box(job, first.asset_id)

    at_first = world.keyframes.resolve(job.id, first.id, box.id)
    at_second = world.keyframes.resolve(job.id, second.id, box.id)

    assert (at_first.occurrence_id, at_first.position) != (
        at_second.occurrence_id,
        at_second.position,
    )
    assert at_first.annotation_id == at_second.annotation_id
    assert at_first != at_second
    assert [
        (k.position, k.annotation_id) for k in world.keyframes.list(job.id, clip.source_id)
    ] == [
        (0, box.id),
        (1, box.id),
    ]


# --- listing -----------------------------------------------------------------


def test_the_keyframes_come_in_position_order_and_filter_by_class(world: World) -> None:
    clip = world.clip(seeds=(0, 1, 2, 3))
    (job,) = world.working(clip.batch_id)
    late = world.box(job, clip.at(3).asset_id)
    van = world.box(job, clip.at(1).asset_id, "van")
    early = world.box(job, clip.at(1).asset_id)

    everything = world.keyframes.list(job.id, clip.source_id)
    assert [k.position for k in everything] == [1, 1, 3]
    assert {k.annotation_id for k in everything} == {van.id, early.id, late.id}
    cars = world.keyframes.list(job.id, clip.source_id, label_class="car")
    assert {k.annotation_id for k in cars} == {early.id, late.id}
    assert world.keyframes.list(job.id, clip.source_id, label_class="lane") == []


def test_a_job_lists_only_the_assets_it_carries(world: World) -> None:
    clip = world.clip(seeds=(0, 1, 2, 3))
    first, second = world.working(clip.batch_id, size=2)
    for job in (first, second):
        for asset_id in job.progress:
            world.box(job, asset_id)

    for job in (first, second):
        listed = world.keyframes.list(job.id, clip.source_id)
        assert {k.asset_id for k in listed} == set(job.progress)
        assert [k.position for k in listed] == sorted(k.position for k in listed)

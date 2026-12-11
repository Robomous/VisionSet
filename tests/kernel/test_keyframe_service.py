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
    IMPLEMENTED_GEOMETRIES,
    KEYFRAME_WITHHOLDINGS,
    Annotation,
    AnnotationJob,
    AssetProgress,
    BboxGeometry,
    BySize,
    ClassificationGeometry,
    Cuboid3DGeometry,
    FrameOccurrence,
    GeometryType,
    IncomingFrame,
    InferenceProvenance,
    Keyframe,
    KeypointsGeometry,
    LabelClass,
    MaskGeometry,
    ObbGeometry,
    PolygonGeometry,
    Polyline3DGeometry,
    PolylineGeometry,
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
    keyframe_service,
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
            "inference": InferenceProvenance(model_id="acme/detector", model_revision="abc123"),
        }
    )
    assert other.inference is not None
    assert annotation_revision(other) == annotation_revision(label)


def test_a_revision_tells_zero_from_negative_zero() -> None:
    box = BboxGeometry(x=0.0, y=1.0, width=5.0, height=5.0)
    negative = BboxGeometry(x=-0.0, y=1.0, width=5.0, height=5.0)
    assert annotation_revision(_label(geometry=box)) != annotation_revision(
        _label(geometry=negative)
    )


GEOMETRIES = {
    "bbox": BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0),
    "obb": ObbGeometry(cx=5.0, cy=6.0, width=3.0, height=2.0, angle=0.5),
    "polygon": PolygonGeometry(points=[(1.0, 1.0), (5.0, 1.0), (5.0, 5.0)]),
    "polyline": PolylineGeometry(points=[(1.0, 1.0), (2.0, 3.0), (4.0, 3.5)]),
    "pose": KeypointsGeometry(points=[(1.0, 1.0), (2.0, 2.0)], visibility=(2, 1)),
    "pose_unseen": KeypointsGeometry(points=[(1.0, 1.0), (2.0, 2.0)]),
    "polyline_3d": Polyline3DGeometry(points=[(0.0, 0.0, 1.0), (1.0, 0.5, 2.0)], visibility=(2, 2)),
    "cuboid_3d": Cuboid3DGeometry(center=(1.0, 2.0, 3.0), size=(4.0, 1.5, 1.6), yaw=0.25),
    "mask": MaskGeometry(size=(2, 3), counts="131N"),
    "classification_tag": ClassificationGeometry(),
}

GOLDEN = {
    "bbox": "fb2b3c4d0b6ed651d11fe79382175b5680b059931ab1217462ebbea62d4837d5",
    "classification_tag": "7185e43b140c97f21bad5a893d95787a1890dcb89220c32c64c72672a3133f8b",
    "cuboid_3d": "5a1b9ab0c4a61e5a8a265c7354159d1f116680134d75d595971f30d3deaefc61",
    "pose": "ee0dade935c657237a557ebd2b11adb8c5e5f789754522f48e5d131fc9c3de33",
    "pose_unseen": "f523c09dbe7987d7b289053913628d6732ecd920895f037ec5322cc223e281a2",
    "mask": "1ee874be4be2ba3f8419093dbf3c048f7b8c52634cdee055ff29a2f44dc96ac7",
    "obb": "9e77954f7f817272c206354fb9952da02b4878c40bfe03e46478fa0cc613013e",
    "polygon": "698e1451fb10793f5e58b382243b85631592f129af60cbde8250be85ce1b0167",
    "polyline": "b6fed2cac0a3242710af6f8b1855d5cafaa1f8789ef47f27f0e5c3e22e530e6e",
    "polyline_3d": "f4d48004db37ce77af0587f0a1bc343d56450ddf9d9ba779d903f6078078c26d",
}


def test_every_geometry_type_is_pinned() -> None:
    pinned = {geometry.type for geometry in GEOMETRIES.values()}
    assert pinned == set(IMPLEMENTED_GEOMETRIES)
    assert set(GEOMETRIES) == set(GOLDEN)


@pytest.mark.parametrize("name", sorted(GEOMETRIES))
def test_a_revision_is_pinned_for_every_geometry(name: str) -> None:
    """A new defaulted geometry field would change these digests, and so every stored one."""
    assert annotation_revision(_label(geometry=GEOMETRIES[name], attributes={})) == GOLDEN[name]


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


def _settle(world: World, job: AnnotationJob, asset_id: UUID, state: AssetProgress) -> None:
    if state is AssetProgress.SKIPPED:
        world.jobs.mark(job.id, asset_id, AssetProgress.SKIPPED)
        return
    world.jobs.mark(job.id, asset_id, AssetProgress.REVIEW_PENDING)
    if state is AssetProgress.ACCEPTED:
        world.jobs.mark(job.id, asset_id, AssetProgress.ACCEPTED)


@pytest.mark.parametrize("state", [AssetProgress.REVIEW_PENDING, AssetProgress.ACCEPTED])
def test_an_asset_awaiting_or_past_review_still_seeds_a_keyframe(
    world: World, state: AssetProgress
) -> None:
    clip = world.clip()
    (job,) = world.working(clip.batch_id)
    box = world.box(job, clip.at(0).asset_id)
    _settle(world, job, clip.at(0).asset_id, state)

    keyframe = world.keyframes.resolve(job.id, clip.at(0).id, box.id)
    assert keyframe.annotation_id == box.id
    assert [k.annotation_id for k in world.keyframes.list(job.id, clip.source_id)] == [box.id]


def test_a_skipped_asset_is_no_keyframe(world: World) -> None:
    clip = world.clip()
    (job,) = world.working(clip.batch_id)
    box = world.box(job, clip.at(0).asset_id)
    _settle(world, job, clip.at(0).asset_id, AssetProgress.SKIPPED)
    with pytest.raises(AssetNotWritable):
        world.keyframes.resolve(job.id, clip.at(0).id, box.id)
    assert world.keyframes.list(job.id, clip.source_id) == []


def test_an_asset_unannotated_here_is_no_keyframe_whatever_another_batch_wrote(
    world: World,
) -> None:
    first = world.clip(seeds=(0, 1, 2))
    second = world.clip(seeds=(0, 1, 2))
    assert first.at(0).asset_id == second.at(0).asset_id
    (job_a,) = world.working(first.batch_id)
    (job_b,) = world.working(second.batch_id)
    model_box = _pre_labeled(world, job_b, second.at(0).asset_id)
    assert world.progress(job_a, first.at(0).asset_id) is AssetProgress.UNANNOTATED

    with pytest.raises(AssetNotJudged):
        world.keyframes.resolve(job_a.id, first.at(0).id, model_box.id)
    assert world.keyframes.list(job_a.id, first.source_id) == []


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


def _foreign_clip(world: World) -> Clip:
    other = ProjectService(world.workspace).create("other")
    SchemaService(world.workspace).create_version(other.id, [CAR])
    session = world.imports.start(
        other.id,
        display_name="foreign.webm",
        metadata=VideoMetadata(
            width=SIZE[0], height=SIZE[1], fps=30.0, duration_seconds=3.0, codec="vp9"
        ),
        extraction_fps=1.0,
        materializer="mediabunny/1.56.1",
        batch_name="foreign",
    )
    world.imports.append_frames(session.id, [_frame(i, 20 + i) for i in range(3)])
    batch = world.imports.commit(session.id)
    source_id = world.imports.get(session.id).source_id
    return Clip(source_id, batch.id, SourceService(world.workspace).occurrences(source_id))


def test_a_class_matching_nothing_lists_nothing_from_a_source_with_frames(world: World) -> None:
    clip = world.clip()
    (job,) = world.working(clip.batch_id)
    world.box(job, clip.at(0).asset_id)
    assert world.keyframes.list(job.id, clip.source_id, label_class="van") == []
    assert len(world.keyframes.list(job.id, clip.source_id, label_class="car")) == 1


def test_a_source_with_no_ordered_frames_lists_nothing_characterization(
    world: World, tmp_path: Path
) -> None:
    clip = world.clip()
    (job,) = world.working(clip.batch_id)
    (tmp_path / "stills").mkdir()
    stills = SourceService(world.workspace).register_images(world.project.id, tmp_path / "stills")
    assert world.keyframes.list(job.id, stills.id) == []


def test_a_source_of_another_project_is_not_found(world: World) -> None:
    clip = world.clip()
    (job,) = world.working(clip.batch_id)
    foreign = _foreign_clip(world)
    with pytest.raises(SourceNotFound):
        world.keyframes.list(job.id, foreign.source_id)


def test_an_occurrence_of_another_project_is_not_found(world: World) -> None:
    clip = world.clip()
    (job,) = world.working(clip.batch_id)
    box = world.box(job, clip.at(0).asset_id)
    foreign = _foreign_clip(world)
    with pytest.raises(FrameOccurrenceNotFound):
        world.keyframes.resolve(job.id, foreign.at(0).id, box.id)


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


# --- one snapshot ------------------------------------------------------------


def test_a_list_reads_progress_and_annotations_of_one_moment(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    clip = world.clip()
    (job,) = world.working(clip.batch_id)
    asset_id = clip.at(0).asset_id
    box = world.box(job, asset_id)
    real = keyframe_service.require_keyframe_asset
    raced: list[Annotation] = []

    def race(seen: AnnotationJob, asset: UUID) -> None:
        real(seen, asset)
        if not raced:
            world.annotations.delete(job.id, [box.id])
            raced.append(_pre_labeled(world, job, asset))

    monkeypatch.setattr(keyframe_service, "require_keyframe_asset", race)

    listed = world.keyframes.list(job.id, clip.source_id)

    assert raced
    assert [k.annotation_id for k in listed] == [box.id]
    monkeypatch.undo()
    assert world.keyframes.list(job.id, clip.source_id) == []


# --- the table and the snapshot ---------------------------------------------


def test_only_the_three_judged_states_are_admitted() -> None:
    """The table is fail-open, so a new progress state must be decided here."""
    assert set(AssetProgress) - set(KEYFRAME_WITHHOLDINGS) == {
        AssetProgress.ANNOTATED,
        AssetProgress.REVIEW_PENDING,
        AssetProgress.ACCEPTED,
    }
    assert all(isinstance(state, AssetProgress) for state in KEYFRAME_WITHHOLDINGS)


def test_a_second_snapshot_is_a_programming_error(world: World) -> None:
    with world.workspace.unit_of_work() as uow:
        uow.read_snapshot()
        with pytest.raises(RuntimeError, match="first call in the unit of work"):
            uow.read_snapshot()


def test_a_snapshot_after_a_write_is_a_programming_error(world: World) -> None:
    with world.workspace.unit_of_work() as uow:
        uow.hold_writes()
        with pytest.raises(RuntimeError, match="first call in the unit of work"):
            uow.read_snapshot()


def test_a_snapshot_after_a_plain_read_is_not_detected(world: World) -> None:
    """A SELECT opens no transaction, so a late snapshot cannot be told from a first one."""
    world.clip()
    with world.workspace.unit_of_work() as uow:
        uow.projects.list()
        uow.read_snapshot()


def test_a_replacement_label_from_another_batch_keeps_the_revision_and_changes_the_id(
    world: World,
) -> None:
    first = world.clip(seeds=(0, 1, 2))
    second = world.clip(seeds=(0, 1, 2))
    asset_id = first.at(0).asset_id
    assert second.at(0).asset_id == asset_id
    (job_a,) = world.working(first.batch_id)
    (job_b,) = world.working(second.batch_id)
    judged = world.box(job_a, asset_id)
    (before,) = world.keyframes.list(job_a.id, first.source_id)

    world.annotations.delete(job_b.id, [judged.id])
    replacement = _pre_labeled(world, job_b, asset_id)
    (after,) = world.keyframes.list(job_a.id, first.source_id)

    assert world.progress(job_a, asset_id) is AssetProgress.ANNOTATED
    assert after.annotation_id == replacement.id != before.annotation_id
    assert after.revision == before.revision

"""ExampleService: positive and explicit negative examples, and how a held set goes stale."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from PIL import Image
from pydantic import ValidationError

from visionset.kernel import (
    AnnotationGeometryOutOfBounds,
    AnnotationNotAtOccurrence,
    AssetNotInJob,
    AssetNotJudged,
    AssetNotWritable,
    DisallowedGeometry,
    FrameOccurrenceNotFound,
    InvalidAnnotation,
    JobFinished,
    KeyframeClassMismatch,
    KeyframeSourceMismatch,
    LabelClassNotInSchema,
    NegativeExampleContradicted,
    SourceNotFound,
)
from visionset.kernel.domain import (
    Annotation,
    AnnotationExample,
    AnnotationJob,
    AssetProgress,
    BboxGeometry,
    ClassificationGeometry,
    ExampleChangeKind,
    ExamplePolarity,
    FrameOccurrence,
    GeometryType,
    IncomingFrame,
    LabelClass,
    NegativeExample,
    PolygonGeometry,
    PositiveExampleRef,
    VideoMetadata,
    annotation_revision,
    negative_revision,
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
from visionset.kernel.services.example_service import ExampleService

SIZE = (16, 12)
CAR = LabelClass(name="car", geometries=(GeometryType.BBOX,))
VAN = LabelClass(name="van", geometries=(GeometryType.BBOX,))
BOX = BboxGeometry(x=1.0, y=1.0, width=5.0, height=5.0)
ROAD = BboxGeometry(x=8.0, y=6.0, width=4.0, height=4.0)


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
        self.examples = ExampleService(self.workspace)
        self.imports = VideoImportService(self.workspace)
        self.project = ProjectService(self.workspace).create("clips")
        SchemaService(self.workspace).create_version(self.project.id, [CAR, VAN])
        self._clips = 0

    def clip(self, seeds: Sequence[int] = (0, 1, 2)) -> Clip:
        self._clips += 1
        session = self.imports.start(
            self.project.id,
            display_name=f"clip-{self._clips}.webm",
            metadata=VideoMetadata(
                width=SIZE[0],
                height=SIZE[1],
                fps=30.0,
                duration_seconds=float(len(seeds)),
                codec="vp9",
            ),
            extraction_fps=1.0,
            materializer="mediabunny/1.56.1",
            batch_name=f"clip {self._clips}",
        )
        self.imports.append_frames(
            session.id,
            [
                IncomingFrame(
                    ordinal=ordinal,
                    requested_timestamp=float(ordinal),
                    source_timestamp=None,
                    width=SIZE[0],
                    height=SIZE[1],
                    content=BytesIO(_jpeg(seed)),
                )
                for ordinal, seed in enumerate(seeds)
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

    def box(
        self,
        job: AnnotationJob,
        asset_id: UUID,
        label_class: str = "car",
        geometry: BboxGeometry = BOX,
    ) -> Annotation:
        return self.annotations.add(
            job.id,
            [
                Annotation(
                    asset_id=asset_id,
                    label_class=label_class,
                    schema_version=1,
                    geometry=geometry,
                    provenance="human",
                )
            ],
        )[0]

    def reviewed_empty(self, job: AnnotationJob, asset_id: UUID) -> None:
        self.jobs.mark(job.id, asset_id, AssetProgress.ANNOTATED)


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
                geometry=BOX,
                provenance="model",
                model_ref="acme/detector@abc123",
                confidence=0.6,
            )
        ],
    )
    return stored


# --- domain ------------------------------------------------------------------


def test_a_negative_revision_never_equals_a_positive_one() -> None:
    label = Annotation(
        asset_id=uuid4(), label_class="car", schema_version=1, geometry=BOX, provenance="human"
    )
    assert negative_revision("car", 1, BOX) != annotation_revision(label)
    assert negative_revision("car", 1, BOX) != negative_revision("car", 1, None)
    assert negative_revision("car", 1, BOX) != negative_revision("car", 2, BOX)
    assert negative_revision("car", 1, BOX) == negative_revision("car", 1, BOX.model_copy())


def test_an_example_carries_the_shape_its_polarity_needs() -> None:
    common: dict[str, Any] = {
        "source_id": uuid4(),
        "occurrence_id": uuid4(),
        "position": 0,
        "asset_id": uuid4(),
        "label_class": "car",
        "schema_version": 1,
        "revision": "r",
    }
    with pytest.raises(ValidationError):
        AnnotationExample(
            polarity=ExamplePolarity.POSITIVE, annotation_id=None, geometry=BOX, **common
        )
    with pytest.raises(ValidationError):
        AnnotationExample(
            polarity=ExamplePolarity.POSITIVE, annotation_id=uuid4(), geometry=None, **common
        )
    with pytest.raises(ValidationError):
        AnnotationExample(
            polarity=ExamplePolarity.NEGATIVE, annotation_id=uuid4(), geometry=None, **common
        )


# --- select ------------------------------------------------------------------


def test_every_judged_label_of_the_class_is_a_positive_in_position_order(world: World) -> None:
    clip = world.clip()
    job = world.working(clip.batch_id)
    late = world.box(job, clip.at(2).asset_id)
    early = world.box(job, clip.at(0).asset_id)
    world.box(job, clip.at(1).asset_id, "van")

    examples = world.examples.select(job.id, clip.source_id, "car")

    assert examples.exhaustive
    assert [(p.position, p.annotation_id) for p in examples.positives] == [
        (0, early.id),
        (2, late.id),
    ]
    first = examples.positives[0]
    assert first.polarity is ExamplePolarity.POSITIVE
    assert first.source_id == clip.source_id
    assert first.geometry == BOX
    assert first.label_class == "car"
    assert first.revision == annotation_revision(early)
    assert examples.negatives == ()


def test_absent_labels_are_never_negatives(world: World) -> None:
    clip = world.clip()
    job = world.working(clip.batch_id)
    world.box(job, clip.at(0).asset_id, "van")
    world.reviewed_empty(job, clip.at(1).asset_id)

    examples = world.examples.select(job.id, clip.source_id, "car")

    assert examples.positives == ()
    assert examples.negatives == ()


def test_explicit_negatives_carry_class_geometry_source_and_revision(world: World) -> None:
    clip = world.clip()
    job = world.working(clip.batch_id)
    world.box(job, clip.at(0).asset_id)
    world.reviewed_empty(job, clip.at(1).asset_id)

    examples = world.examples.select(
        job.id,
        clip.source_id,
        "car",
        negatives=[
            NegativeExample(occurrence_id=clip.at(1).id),
            NegativeExample(occurrence_id=clip.at(0).id, geometry=ROAD),
        ],
    )

    region, background = examples.negatives
    assert (region.position, region.geometry) == (0, ROAD)
    assert (background.position, background.geometry) == (1, None)
    for negative in (region, background):
        assert negative.polarity is ExamplePolarity.NEGATIVE
        assert negative.annotation_id is None
        assert negative.label_class == "car"
        assert negative.source_id == clip.source_id
        assert negative.revision == negative_revision("car", 1, negative.geometry)


def test_selection_is_deterministic_whatever_the_order_or_repetition(world: World) -> None:
    clip = world.clip()
    job = world.working(clip.batch_id)
    a = world.box(job, clip.at(0).asset_id)
    b = world.box(job, clip.at(2).asset_id)
    world.reviewed_empty(job, clip.at(1).asset_id)
    refs = [
        PositiveExampleRef(occurrence_id=clip.at(0).id, annotation_id=a.id),
        PositiveExampleRef(occurrence_id=clip.at(2).id, annotation_id=b.id),
    ]
    negatives = [
        NegativeExample(occurrence_id=clip.at(1).id),
        NegativeExample(occurrence_id=clip.at(0).id, geometry=ROAD),
    ]

    once = world.examples.select(job.id, clip.source_id, "car", positives=refs, negatives=negatives)
    again = world.examples.select(
        job.id,
        clip.source_id,
        "car",
        positives=[*reversed(refs), refs[0]],
        negatives=[*reversed(negatives), negatives[1]],
    )

    assert once == again
    assert not once.exhaustive
    assert once.revision != world.examples.select(job.id, clip.source_id, "car").revision


def test_selecting_writes_nothing(world: World) -> None:
    clip = world.clip()
    job = world.working(clip.batch_id)
    world.box(job, clip.at(0).asset_id)
    world.reviewed_empty(job, clip.at(1).asset_id)
    labels = world.annotations.for_asset(job.id, clip.at(0).asset_id)
    before = world.jobs.get(job.id)

    examples = world.examples.select(
        job.id, clip.source_id, "car", negatives=[NegativeExample(occurrence_id=clip.at(1).id)]
    )
    world.examples.verify(examples)

    assert world.annotations.for_asset(job.id, clip.at(0).asset_id) == labels
    assert world.annotations.for_asset(job.id, clip.at(1).asset_id) == []
    assert world.jobs.get(job.id) == before


def test_a_model_label_nobody_judged_is_no_positive(world: World) -> None:
    clip = world.clip()
    job = world.working(clip.batch_id)
    model_box = _pre_labeled(world, job, clip.at(0).asset_id)

    assert world.examples.select(job.id, clip.source_id, "car").positives == ()
    with pytest.raises(AssetNotJudged):
        world.examples.select(
            job.id,
            clip.source_id,
            "car",
            positives=[PositiveExampleRef(occurrence_id=clip.at(0).id, annotation_id=model_box.id)],
        )
    with pytest.raises(AssetNotJudged):
        world.examples.select(
            job.id,
            clip.source_id,
            "car",
            negatives=[NegativeExample(occurrence_id=clip.at(0).id, geometry=ROAD)],
        )


@pytest.mark.parametrize("unjudged", ["unannotated", "skipped"])
def test_a_negative_needs_a_frame_a_person_judged(world: World, unjudged: str) -> None:
    clip = world.clip()
    job = world.working(clip.batch_id)
    if unjudged == "skipped":
        world.jobs.mark(job.id, clip.at(0).asset_id, AssetProgress.SKIPPED)
    error = AssetNotWritable if unjudged == "skipped" else AssetNotJudged
    with pytest.raises(error):
        world.examples.select(
            job.id, clip.source_id, "car", negatives=[NegativeExample(occurrence_id=clip.at(0).id)]
        )


def test_a_negative_that_contradicts_a_label_is_refused(world: World) -> None:
    clip = world.clip()
    job = world.working(clip.batch_id)
    world.box(job, clip.at(0).asset_id)

    with pytest.raises(NegativeExampleContradicted):
        world.examples.select(
            job.id, clip.source_id, "car", negatives=[NegativeExample(occurrence_id=clip.at(0).id)]
        )
    with pytest.raises(NegativeExampleContradicted):
        world.examples.select(
            job.id,
            clip.source_id,
            "car",
            negatives=[NegativeExample(occurrence_id=clip.at(0).id, geometry=BOX)],
        )
    whole_frame_van = world.examples.select(
        job.id, clip.source_id, "van", negatives=[NegativeExample(occurrence_id=clip.at(0).id)]
    )
    assert len(whole_frame_van.negatives) == 1


def test_invalid_input_is_refused(world: World) -> None:
    clip = world.clip()
    other = world.clip(seeds=(7, 8, 9))
    job = world.working(clip.batch_id)
    world.working(other.batch_id)
    car = world.box(job, clip.at(0).asset_id)
    van = world.box(job, clip.at(1).asset_id, "van")

    def select(**kwargs: object) -> object:
        return world.examples.select(job.id, clip.source_id, "car", **kwargs)  # type: ignore[arg-type]

    with pytest.raises(LabelClassNotInSchema):
        world.examples.select(job.id, clip.source_id, "truck")
    with pytest.raises(SourceNotFound):
        world.examples.select(job.id, uuid4(), "car")
    with pytest.raises(FrameOccurrenceNotFound):
        select(positives=[PositiveExampleRef(occurrence_id=uuid4(), annotation_id=car.id)])
    with pytest.raises(KeyframeSourceMismatch):
        select(negatives=[NegativeExample(occurrence_id=other.at(0).id)])
    with pytest.raises(AnnotationNotAtOccurrence):
        select(positives=[PositiveExampleRef(occurrence_id=clip.at(1).id, annotation_id=car.id)])
    with pytest.raises(KeyframeClassMismatch):
        select(positives=[PositiveExampleRef(occurrence_id=clip.at(1).id, annotation_id=van.id)])
    with pytest.raises(AssetNotInJob):
        world.examples.select(
            job.id,
            other.source_id,
            "car",
            negatives=[NegativeExample(occurrence_id=other.at(0).id)],
        )
    world.reviewed_empty(job, clip.at(2).asset_id)
    polygon = PolygonGeometry(points=[(1.0, 1.0), (4.0, 1.0), (4.0, 4.0)])
    with pytest.raises(DisallowedGeometry):
        select(negatives=[NegativeExample(occurrence_id=clip.at(2).id, geometry=polygon)])
    with pytest.raises(InvalidAnnotation):
        select(
            negatives=[
                NegativeExample(occurrence_id=clip.at(2).id, geometry=ClassificationGeometry())
            ]
        )
    outside = BboxGeometry(x=100.0, y=100.0, width=4.0, height=4.0)
    with pytest.raises(AnnotationGeometryOutOfBounds):
        select(negatives=[NegativeExample(occurrence_id=clip.at(2).id, geometry=outside)])


def test_a_finished_job_selects_nothing(world: World) -> None:
    clip = world.clip()
    job = world.working(clip.batch_id)
    world.box(job, clip.at(0).asset_id)
    examples = world.examples.select(job.id, clip.source_id, "car")
    for occurrence in clip.occurrences[1:]:
        world.reviewed_empty(job, occurrence.asset_id)
    world.jobs.complete(job.id)
    with pytest.raises(JobFinished):
        world.examples.select(job.id, clip.source_id, "car")
    with pytest.raises(JobFinished):
        world.examples.verify(examples)


# --- verify ------------------------------------------------------------------


def test_an_untouched_set_is_current(world: World) -> None:
    clip = world.clip()
    job = world.working(clip.batch_id)
    world.box(job, clip.at(0).asset_id)
    world.reviewed_empty(job, clip.at(1).asset_id)
    examples = world.examples.select(
        job.id, clip.source_id, "car", negatives=[NegativeExample(occurrence_id=clip.at(1).id)]
    )
    assert world.examples.verify(examples).current


def test_an_edited_positive_is_detected(world: World) -> None:
    clip = world.clip()
    job = world.working(clip.batch_id)
    box = world.box(job, clip.at(0).asset_id)
    examples = world.examples.select(job.id, clip.source_id, "car")

    (edited,) = world.annotations.update(job.id, [box.model_copy(update={"geometry": ROAD})])

    (change,) = world.examples.verify(examples).changes
    assert change.kind is ExampleChangeKind.EDITED
    assert change.annotation_id == box.id
    assert change.held == annotation_revision(box)
    assert change.current == annotation_revision(edited)


def test_a_positive_whose_class_changed_is_edited_not_silently_kept(world: World) -> None:
    clip = world.clip()
    job = world.working(clip.batch_id)
    box = world.box(job, clip.at(0).asset_id)
    named = world.examples.select(
        job.id,
        clip.source_id,
        "car",
        positives=[PositiveExampleRef(occurrence_id=clip.at(0).id, annotation_id=box.id)],
    )

    world.annotations.update(job.id, [box.model_copy(update={"label_class": "van"})])

    assert [c.kind for c in world.examples.verify(named).changes] == [ExampleChangeKind.EDITED]


def test_a_deleted_positive_and_a_replacement_are_detected(world: World) -> None:
    clip = world.clip()
    job = world.working(clip.batch_id)
    box = world.box(job, clip.at(0).asset_id)
    examples = world.examples.select(job.id, clip.source_id, "car")

    world.annotations.delete(job.id, [box.id])
    assert [c.kind for c in world.examples.verify(examples).changes] == [ExampleChangeKind.DELETED]

    replacement = world.box(job, clip.at(0).asset_id)
    changes = world.examples.verify(examples).changes
    assert {(c.kind, c.annotation_id) for c in changes} == {
        (ExampleChangeKind.DELETED, box.id),
        (ExampleChangeKind.ADDED, replacement.id),
    }


def test_a_new_judged_label_is_added_only_to_an_exhaustive_set(world: World) -> None:
    clip = world.clip()
    job = world.working(clip.batch_id)
    box = world.box(job, clip.at(0).asset_id)
    exhaustive = world.examples.select(job.id, clip.source_id, "car")
    named = world.examples.select(
        job.id,
        clip.source_id,
        "car",
        positives=[PositiveExampleRef(occurrence_id=clip.at(0).id, annotation_id=box.id)],
    )

    added = world.box(job, clip.at(2).asset_id)

    (change,) = world.examples.verify(exhaustive).changes
    assert (change.kind, change.annotation_id, change.position) == (
        ExampleChangeKind.ADDED,
        added.id,
        2,
    )
    assert world.examples.verify(named).current


def test_a_frame_no_longer_judged_withdraws_its_examples(world: World) -> None:
    clip = world.clip()
    job = world.working(clip.batch_id)
    world.box(job, clip.at(0).asset_id)
    world.reviewed_empty(job, clip.at(1).asset_id)
    examples = world.examples.select(
        job.id, clip.source_id, "car", negatives=[NegativeExample(occurrence_id=clip.at(1).id)]
    )

    world.jobs.mark(job.id, clip.at(0).asset_id, AssetProgress.SKIPPED)
    world.jobs.mark(job.id, clip.at(1).asset_id, AssetProgress.SKIPPED)

    changes = world.examples.verify(examples).changes
    assert [(c.kind, c.polarity, c.position) for c in changes] == [
        (ExampleChangeKind.WITHDRAWN, ExamplePolarity.POSITIVE, 0),
        (ExampleChangeKind.WITHDRAWN, ExamplePolarity.NEGATIVE, 1),
    ]


def test_a_label_drawn_into_a_background_frame_contradicts_it(world: World) -> None:
    clip = world.clip()
    job = world.working(clip.batch_id)
    world.reviewed_empty(job, clip.at(1).asset_id)
    examples = world.examples.select(
        job.id,
        clip.source_id,
        "car",
        positives=[],
        negatives=[NegativeExample(occurrence_id=clip.at(1).id)],
    )

    world.box(job, clip.at(1).asset_id)

    (change,) = world.examples.verify(examples).changes
    assert change.kind is ExampleChangeKind.CONTRADICTED
    assert change.polarity is ExamplePolarity.NEGATIVE
    assert change.annotation_id is None


def test_a_verdict_lists_changes_in_one_order(world: World) -> None:
    clip = world.clip()
    job = world.working(clip.batch_id)
    a = world.box(job, clip.at(0).asset_id)
    b = world.box(job, clip.at(2).asset_id)
    examples = world.examples.select(job.id, clip.source_id, "car")

    world.annotations.delete(job.id, [b.id])
    world.annotations.update(job.id, [a.model_copy(update={"geometry": ROAD})])

    first = world.examples.verify(examples)
    assert [(c.position, c.kind) for c in first.changes] == [
        (0, ExampleChangeKind.EDITED),
        (2, ExampleChangeKind.DELETED),
    ]
    assert world.examples.verify(examples) == first

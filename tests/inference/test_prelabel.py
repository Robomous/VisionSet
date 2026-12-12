"""Pre-labeling: what a run touches, what it writes, and what it refuses."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Final
from uuid import UUID, uuid4

import pytest

from visionset.inference.prelabel import (
    DEFAULT_MINIMUM_CONFIDENCE,
    OutputSelection,
    PreLabelExcludedClass,
    PreLabelExclusionReason,
    PreLabelOutcome,
    PreLabelPlan,
    detectable_classes,
    effective_produces,
    no_detectable_class_message,
    open_jobs_of,
    planned,
    pre_label,
    prompt_plan,
    require_detectable_schema,
    resolve_offers,
    select_pre_labelable,
    served_for,
)
from visionset.inference.prelabel_run import pre_label_recorded, pre_label_selection
from visionset.kernel import (
    AssetNotWritable,
    BatchNotFound,
    BatchNotInAnnotation,
    GeometryNotProduced,
    JobFinished,
    ProjectNotFound,
    SchemaHasNoDetectableClass,
    UnsupportedPrompt,
)
from visionset.kernel.domain import (
    Annotation,
    AnnotationJob,
    AnnotationSchema,
    Asset,
    AssetPrediction,
    AssetProgress,
    Attribute,
    BackgroundJob,
    BackgroundJobOutcome,
    BackgroundJobState,
    Batch,
    BboxGeometry,
    BySize,
    ClassificationGeometry,
    ConnectionType,
    GeometryType,
    InferenceConnection,
    LabelClass,
    LabelPolicy,
    ModelCapability,
    PointCloudBounds,
    PointCloudFormat,
    PointCloudMetadata,
    PolygonGeometry,
    PredictedRegion,
    PredictionRequest,
    Prompt,
    ServedCapability,
    ServedFamily,
    Task,
    TextPrompt,
)
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    DatasetService,
    InferenceConnectionService,
    JobService,
    ProjectService,
    SchemaService,
    WorkspaceService,
)
from visionset.kernel.services.annotation_service import confirmed_elsewhere
from visionset.kernel.services.dataset_service import member_asset_ids_of

#: The kernel suite's own ``SIGN`` shape: a bbox class carrying a required
#: attribute. A bare model prediction has no attribute values to give it, so
#: this is the class ``detectable_classes`` must exclude even though it admits
#: bbox — that it is the real suite's own shape is the point.
SIGN = LabelClass(
    name="sign",
    geometries=(GeometryType.BBOX,),
    attributes=(Attribute(name="occluded", kind="boolean", required=True),),
)
#: A bbox class with no required attribute — what a bare prediction can
#: actually satisfy, and the one name the phrase-derivation test expects back.
POST = LabelClass(name="post", geometries=(GeometryType.BBOX,))
#: A class no box could ever satisfy, so a schema built only from this refuses
#: pre-labeling before anything runs.
LANE = LabelClass(name="lane", geometries=(GeometryType.POLYGON,))

#: The real schema the bug report was filed against: five classes, each
#: declaring both ``bbox`` and ``polygon`` and no attributes. Multi-geometry on
#: purpose — ``detectable_classes`` intersects a class's geometries with what
#: the model produces rather than comparing them, and this is the shape that
#: actually reached the failing run.
CAR = LabelClass(name="car", geometries=(GeometryType.BBOX, GeometryType.POLYGON))
TRUCK = LabelClass(name="truck", geometries=(GeometryType.BBOX, GeometryType.POLYGON))
MOTORCYCLE = LabelClass(name="motorcycle", geometries=(GeometryType.BBOX, GeometryType.POLYGON))
PEDESTRIAN = LabelClass(name="pedestrian", geometries=(GeometryType.BBOX, GeometryType.POLYGON))
BUS = LabelClass(name="bus", geometries=(GeometryType.BBOX, GeometryType.POLYGON))
VEHICLE_CLASSES: Final = (CAR, TRUCK, MOTORCYCLE, PEDESTRIAN, BUS)

#: The shapes a model declares it answers in, which is what a plan is derived
#: against — a detector that draws boxes, one that traces polygons, one that does
#: both.
BOXES: Final = frozenset({GeometryType.BBOX})
POLYGONS: Final = frozenset({GeometryType.POLYGON})
EITHER: Final = BOXES | POLYGONS

DEFAULT_REGIONS: Final = (
    PredictedRegion(
        label="post", confidence=0.62, geometry=BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0)
    ),
)


def _region(label: str, confidence: float = 0.9) -> PredictedRegion:
    """A predicted box under ``label``, the shape a text-prompted detector answers with."""
    return PredictedRegion(
        label=label,
        confidence=confidence,
        geometry=BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0),
    )


class FakeModelProvider:
    """A ``ModelProvider`` that answers from a script, structurally conforming
    to the port ``pre_label`` narrows to."""

    def __init__(self, pool: FakeProviderPool) -> None:
        self._pool = pool

    @property
    def model_ref(self) -> str:
        return self._pool.model_ref

    def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:
        self._pool.calls += 1
        self._pool.last_prompt = request.prompt
        for target in request.targets:
            if self._pool.on_asset is not None:
                # Runs between the run reading this asset and it writing the
                # answer — exactly where a concurrent annotator's edit would
                # land in a real run, which is what makes this the seam a
                # mid-run race test hooks into.
                self._pool.on_asset(target.asset_id)
            yield AssetPrediction(
                asset_id=target.asset_id, model_ref=self._pool.model_ref, regions=self._pool.regions
            )


class FakeSegmenter:
    """Structurally a ``PointSegmenter`` and nothing a text prompt could reach.

    No ``predict`` method at all, which is what makes
    ``isinstance(runner, ModelProvider)`` false and lets ``pre_label`` refuse it
    before this is ever asked anything.
    """

    def segment(self, request: object) -> None:
        raise AssertionError("pre_label must never ask a point segmenter for anything")


class FakeProviderPool:
    """A ``ProviderPool`` stand-in: resolves to a scripted answer, never a real one."""

    def __init__(
        self,
        *,
        kind: str = "detector",
        model_ref: str = "acme/detector@abc123",
        regions: tuple[PredictedRegion, ...] = DEFAULT_REGIONS,
        on_asset: Callable[[UUID], None] | None = None,
        produces: frozenset[GeometryType] = BOXES,
    ) -> None:
        self.calls = 0
        self.produces = produces
        self.last_prompt: Prompt | None = None
        self.model_ref = model_ref
        self.regions = regions
        self._kind = kind
        #: Called with each asset's id right before its answer is yielded, so a
        #: test can move an asset underneath a run in flight the same moment a
        #: real concurrent annotator would.
        self.on_asset = on_asset

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> object:
        if self._kind == "segmenter":
            return FakeSegmenter()
        return FakeModelProvider(self)

    def served(self, connection: InferenceConnection, *, workspace_root: Path) -> ServedFamily:
        if self._kind == "segmenter":
            return ServedFamily(
                capability=ModelCapability.POINT_SUGGEST,
                produces=frozenset({GeometryType.POLYGON, GeometryType.BBOX}),
            )
        return ServedFamily(capability=ModelCapability.TEXT_DETECT, produces=self.produces)


def _box(asset_id: UUID, **overrides: object) -> Annotation:
    """A valid ``sign``, drawn by hand: a bbox carrying its required attribute.

    Human provenance, so filling the attribute in is exactly what a person
    does and a model does not — the fact this whole fix round is about.
    """
    fields: dict[str, object] = {
        "asset_id": asset_id,
        "label_class": "sign",
        "schema_version": 1,
        "geometry": BboxGeometry(x=1.0, y=2.0, width=30.0, height=40.0),
        "attributes": {"occluded": False},
        "provenance": "human",
    }
    return Annotation(**{**fields, **overrides})


class Fixture:
    """A workspace with a three-asset batch open for annotation, and a scripted
    connection ready to pre-label it. Modeled on ``Fixture`` in
    ``tests/kernel/test_annotation_service.py``."""

    def __init__(
        self,
        tmp_path: Path,
        name: str = "ws",
        *,
        classes: tuple[LabelClass, ...] = (SIGN, POST, LANE),
        pool_kind: str = "detector",
        regions: tuple[PredictedRegion, ...] = DEFAULT_REGIONS,
        asset_count: int = 3,
        asset_size: tuple[int, int] | None = None,
        produces: frozenset[GeometryType] = BOXES,
    ) -> None:
        self.workspace = WorkspaceService.init(tmp_path / name)
        self.batches = BatchService(self.workspace)
        self.jobs = JobService(self.workspace)
        self.schemas = SchemaService(self.workspace)
        self.annotations = AnnotationService(self.workspace)
        self.connections = InferenceConnectionService(self.workspace)
        self.project = ProjectService(self.workspace).create(f"{name}-project")
        self.schemas.create_version(self.project.id, list(classes))
        self.assets = [
            self._asset(
                f"{name}-{index}",
                width=None if asset_size is None else asset_size[0],
                height=None if asset_size is None else asset_size[1],
            )
            for index in range(asset_count)
        ]
        self.batch = self.batches.create(self.project.id, "first", self.assets)
        self.batches.approve(self.batch.id)
        self._job_id = self.batches.jobs(self.batch.id)[0].id
        self.batches.start(self.batch.id)
        self.jobs.start(self._job_id)
        self.connection = self.connections.create(
            f"{name}-connection",
            connection_type=ConnectionType.HTTP,
            model_id="acme/detector",
            model_revision="abc123",
            endpoint_url="http://localhost:9",
        )
        self.pool = FakeProviderPool(kind=pool_kind, regions=regions, produces=produces)

    def _asset(self, seed: str, *, width: int | None = None, height: int | None = None) -> UUID:
        content_hash = self.workspace.blob_store.put(BytesIO(seed.encode()))
        with self.workspace.unit_of_work() as uow:
            return uow.assets.add(
                Asset(
                    project_id=self.project.id,
                    content_hash=content_hash,
                    uri=f"/tmp/{seed}.png",
                    width=width,
                    height=height,
                )
            ).id

    @property
    def job_id(self) -> UUID:
        return self._job_id

    def job(self) -> AnnotationJob:
        return self.jobs.get(self._job_id)

    def label_by_hand(self, asset_id: UUID) -> None:
        self.annotations.add(self._job_id, [_box(asset_id)])

    def mark(self, asset_id: UUID, progress: AssetProgress) -> None:
        self.jobs.mark(self._job_id, asset_id, progress)

    def annotations_on(self, asset_id: UUID) -> list[Annotation]:
        return self.annotations.for_asset(self._job_id, asset_id)

    def close(self) -> None:
        self.workspace.close()


@pytest.fixture
def prelabel_fixture(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(tmp_path)
    yield fixture
    fixture.close()


@pytest.fixture
def polygon_only_fixture(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(tmp_path, "polygon-only", classes=(LANE,))
    yield fixture
    fixture.close()


@pytest.fixture
def required_attribute_fixture(tmp_path: Path) -> Iterator[Fixture]:
    """A batch whose only bbox class is exactly the excluded shape."""
    fixture = Fixture(tmp_path, "required-attribute", classes=(SIGN,))
    yield fixture
    fixture.close()


@pytest.fixture
def segmenter_fixture(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(tmp_path, "segmenter", pool_kind="segmenter")
    yield fixture
    fixture.close()


@pytest.fixture
def empty_answer_fixture(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(tmp_path, "empty-answer", regions=())
    yield fixture
    fixture.close()


@pytest.fixture
def merged_span_fixture(tmp_path: Path) -> Iterator[Fixture]:
    """The bug report, reproduced: a mappable region beside the exact merged
    span observed in the wild — two adjacent phrases the model answered as one."""
    fixture = Fixture(
        tmp_path,
        "merged-span",
        classes=VEHICLE_CLASSES,
        regions=(_region("car"), _region("truck bus")),
    )
    yield fixture
    fixture.close()


@pytest.fixture
def only_unmappable_fixture(tmp_path: Path) -> Iterator[Fixture]:
    """Every region the model answered with is unmappable — nothing to write."""
    fixture = Fixture(
        tmp_path, "only-unmappable", classes=VEHICLE_CLASSES, regions=(_region("truck bus"),)
    )
    yield fixture
    fixture.close()


@pytest.fixture
def partly_off_frame_fixture(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(
        tmp_path,
        "partly-off-frame",
        asset_count=1,
        asset_size=(100, 80),
        regions=(
            *DEFAULT_REGIONS,
            PredictedRegion(
                label="post",
                confidence=0.9,
                geometry=BboxGeometry(x=101.0, y=10.0, width=5.0, height=5.0),
            ),
        ),
    )
    yield fixture
    fixture.close()


@pytest.fixture
def only_off_frame_fixture(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(
        tmp_path,
        "only-off-frame",
        asset_count=1,
        asset_size=(100, 80),
        regions=(
            PredictedRegion(
                label="post",
                confidence=0.9,
                geometry=BboxGeometry(x=101.0, y=10.0, width=5.0, height=5.0),
            ),
        ),
    )
    yield fixture
    fixture.close()


@pytest.fixture
def early_stop_off_frame_fixture(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(
        tmp_path,
        "early-stop-off-frame",
        asset_count=2,
        asset_size=(100, 80),
        regions=(
            *DEFAULT_REGIONS,
            PredictedRegion(
                label="post",
                confidence=0.9,
                geometry=BboxGeometry(x=101.0, y=10.0, width=5.0, height=5.0),
            ),
        ),
    )
    yield fixture
    fixture.close()


@pytest.fixture
def capitalized_class_fixture(tmp_path: Path) -> Iterator[Fixture]:
    """A schema class spelled with a capital, against the casefolded answer a
    prompt built from it would actually receive back."""
    fixture = Fixture(
        tmp_path,
        "capitalized-class",
        classes=(LabelClass(name="Car", geometries=(GeometryType.BBOX, GeometryType.POLYGON)),),
        regions=(_region("car"),),
    )
    yield fixture
    fixture.close()


# --- the tests themselves -------------------------------------------------


def test_the_default_floor_sits_below_the_observed_detection_range() -> None:
    """Text detection scores prompt affinity, observed 37-78%."""
    assert DEFAULT_MINIMUM_CONFIDENCE == 0.35


def test_every_untouched_asset_is_labeled_and_enters_pre_labeled(prelabel_fixture: Fixture) -> None:
    """Unattended labels enter their own editable state, not the human-review
    queue: a model's guess never claims to be work a person has already judged."""
    outcome = pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )

    assert outcome.assets_considered == 3
    assert outcome.assets_labeled == 3
    job = prelabel_fixture.job()
    for asset_id in prelabel_fixture.assets:
        assert job.progress[asset_id] is AssetProgress.PRE_LABELED


def test_an_asset_somebody_worked_is_passed_over_silently(prelabel_fixture: Fixture) -> None:
    """Passing over is what the caller asked for, not an error anybody made."""
    prelabel_fixture.label_by_hand(prelabel_fixture.assets[0])

    outcome = pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )

    assert outcome.assets_considered == 2
    job = prelabel_fixture.job()
    assert job.progress[prelabel_fixture.assets[0]] is AssetProgress.ANNOTATED


def test_a_skipped_and_restored_asset_is_passed_over_silently(prelabel_fixture: Fixture) -> None:
    """``annotated -> skipped -> unannotated`` deletes no labels, so the asset
    reads ``unannotated`` again while a person's boxes still sit on it. The run
    must pass it over the same way it passes over any touched asset, rather
    than reaching the kernel's refusal for it."""
    asset_id = prelabel_fixture.assets[0]
    prelabel_fixture.label_by_hand(asset_id)
    prelabel_fixture.mark(asset_id, AssetProgress.SKIPPED)
    prelabel_fixture.mark(asset_id, AssetProgress.UNANNOTATED)

    outcome = pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )

    assert outcome.assets_considered == 2
    assert len(prelabel_fixture.annotations_on(asset_id)) == 1
    assert prelabel_fixture.job().progress[asset_id] is AssetProgress.UNANNOTATED


def test_an_asset_that_moves_mid_run_is_skipped_and_the_run_completes(
    prelabel_fixture: Fixture,
) -> None:
    """The batch is `in_annotation`, so somebody working in it while a run is
    mid-flight is the normal case, not a race to fail the whole run over. The
    asset that moved is skipped; the rest are entered; the outcome says so."""
    moved_asset = prelabel_fixture.assets[1]

    def move_it(asset_id: UUID) -> None:
        if asset_id == moved_asset:
            prelabel_fixture.mark(asset_id, AssetProgress.SKIPPED)

    prelabel_fixture.pool.on_asset = move_it

    outcome = pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )

    assert outcome.assets_considered == 3
    assert outcome.assets_labeled == 2
    assert outcome.assets_skipped == 1
    job = prelabel_fixture.job()
    assert job.progress[moved_asset] is AssetProgress.SKIPPED
    for asset_id in prelabel_fixture.assets:
        if asset_id != moved_asset:
            assert job.progress[asset_id] is AssetProgress.PRE_LABELED


def test_a_second_run_picks_up_only_what_is_still_untouched(prelabel_fixture: Fixture) -> None:
    pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )

    again = pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )

    assert again.assets_considered == 0
    assert again.annotations_written == 0


def test_every_written_label_carries_its_provenance(prelabel_fixture: Fixture) -> None:
    pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )

    written = prelabel_fixture.annotations_on(prelabel_fixture.assets[0])
    assert written
    for annotation in written:
        assert annotation.provenance == "model"
        assert annotation.model_ref
        assert annotation.confidence is not None


def test_the_phrases_are_the_schema_s_askable_classes(prelabel_fixture: Fixture) -> None:
    """The schema is the prompt, so nothing comes back that cannot be written."""
    pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )

    assert prelabel_fixture.pool.last_prompt.phrases == ("post",)


def test_a_schema_with_no_producible_class_is_refused_before_anything_loads(
    polygon_only_fixture: Fixture,
) -> None:
    with pytest.raises(SchemaHasNoDetectableClass):
        pre_label(
            polygon_only_fixture.workspace,
            job_id=polygon_only_fixture.job_id,
            connection_id=polygon_only_fixture.connection.id,
            pool=polygon_only_fixture.pool,
        )

    assert polygon_only_fixture.pool.calls == 0


def test_the_filter_excludes_a_class_a_prediction_cannot_satisfy() -> None:
    """A required attribute excludes a class exactly as missing bbox does.

    ``SIGN`` admits bbox and would pass a geometry-only filter; it is excluded
    because a bare prediction has no attribute values to give its required
    ``occluded``. ``POST`` admits bbox and declares nothing required, so it is
    the one name that survives. ``LANE`` never admitted bbox at all.
    """
    schema = AnnotationSchema(project_id=uuid4(), version=1, classes=(SIGN, POST, LANE))
    assert detectable_classes(schema, BOXES) == ("post",)


def test_the_plan_names_every_left_out_class_with_its_reason() -> None:
    """The two halves are one derivation, so a class lands in exactly one.

    ``SIGN`` is excluded for its required attribute alone — it admits bbox —
    and ``LANE`` for its geometry alone, which is what makes the two reasons
    distinguishable rather than a single "not askable" verdict.
    """
    schema = AnnotationSchema(project_id=uuid4(), version=1, classes=(SIGN, POST, LANE))

    plan = prompt_plan(schema, BOXES)

    assert plan.asked == ("post",)
    assert plan.excluded == (
        PreLabelExcludedClass(name="sign", reasons=(PreLabelExclusionReason.REQUIRED_ATTRIBUTE,)),
        PreLabelExcludedClass(
            name="lane", reasons=(PreLabelExclusionReason.NO_PRODUCIBLE_GEOMETRY,)
        ),
    )


def test_a_class_failing_both_tests_reports_both_reasons() -> None:
    """One reason would read as the whole answer.

    Told only that ``crossing`` admits no box, somebody adds bbox to it and
    watches it stay silently absent — which is the exact shape of the confusion
    the plan exists to end.
    """
    crossing = LabelClass(
        name="crossing",
        geometries=(GeometryType.POLYGON,),
        attributes=(Attribute(name="painted", kind="boolean", required=True),),
    )
    schema = AnnotationSchema(project_id=uuid4(), version=1, classes=(POST, crossing))

    plan = prompt_plan(schema, BOXES)

    assert plan.asked == ("post",)
    assert plan.excluded == (
        PreLabelExcludedClass(
            name="crossing",
            reasons=(
                PreLabelExclusionReason.NO_PRODUCIBLE_GEOMETRY,
                PreLabelExclusionReason.REQUIRED_ATTRIBUTE,
            ),
        ),
    )


def test_the_prompt_is_the_plan_and_not_a_second_derivation() -> None:
    """``detectable_classes`` reads the plan, so the two cannot disagree."""
    schema = AnnotationSchema(
        project_id=uuid4(), version=1, classes=(SIGN, POST, LANE, *VEHICLE_CLASSES)
    )

    assert detectable_classes(schema, BOXES) == prompt_plan(schema, BOXES).asked


def test_a_run_announces_the_plan_it_is_about_to_prompt_with(
    prelabel_fixture: Fixture,
) -> None:
    """What a terminal prints before the first forward pass.

    Announced once, after the refusals and before any model runs, and carrying
    the same phrases the provider is then asked for — a plan derived beside the
    run rather than inside it could differ from what the run does.
    """
    seen: list[object] = []

    pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        on_plan=seen.append,
        pool=prelabel_fixture.pool,
    )

    assert len(seen) == 1
    plan = seen[0]
    assert isinstance(plan, PreLabelPlan)
    assert plan.asked == prelabel_fixture.pool.last_prompt.phrases


def test_a_refused_run_announces_no_plan(polygon_only_fixture: Fixture) -> None:
    """The positive path above is what makes this absence mean anything.

    A schema with nothing askable never reaches the announcement, so a surface
    cannot print a prompt for a run that will not happen.
    """
    seen: list[object] = []

    with pytest.raises(SchemaHasNoDetectableClass):
        pre_label(
            polygon_only_fixture.workspace,
            job_id=polygon_only_fixture.job_id,
            connection_id=polygon_only_fixture.connection.id,
            on_plan=seen.append,
            pool=polygon_only_fixture.pool,
        )

    assert seen == []


def test_a_bbox_class_with_a_required_attribute_is_refused_before_anything_loads(
    required_attribute_fixture: Fixture,
) -> None:
    """The whole-run consequence of the filter above: a schema whose only bbox
    class demands an attribute a model cannot supply is refused up front,
    exactly like a schema with no bbox class at all — never accepted and then
    failed inside a run.
    """
    with pytest.raises(SchemaHasNoDetectableClass):
        pre_label(
            required_attribute_fixture.workspace,
            job_id=required_attribute_fixture.job_id,
            connection_id=required_attribute_fixture.connection.id,
            pool=required_attribute_fixture.pool,
        )

    assert required_attribute_fixture.pool.calls == 0


def test_a_point_prompt_connection_is_refused(segmenter_fixture: Fixture) -> None:
    """A segmenter has no predict to be asked, and guessing is not the alternative."""
    with pytest.raises(UnsupportedPrompt):
        pre_label(
            segmenter_fixture.workspace,
            job_id=segmenter_fixture.job_id,
            connection_id=segmenter_fixture.connection.id,
            pool=segmenter_fixture.pool,
        )


def test_a_batch_that_is_not_in_annotation_is_refused_before_anything_loads(
    tmp_path: Path,
) -> None:
    """The connection resolves first — its own docstring's order — but the
    model is never asked: the batch-state gate stops the run before the loop
    that would ask it anything, exactly like the two schema refusals above."""
    workspace = WorkspaceService.init(tmp_path / "draft-ws")
    try:
        batches = BatchService(workspace)
        connections = InferenceConnectionService(workspace)
        project = ProjectService(workspace).create("draft-project")
        SchemaService(workspace).create_version(project.id, [POST])
        content_hash = workspace.blob_store.put(BytesIO(b"draft"))
        with workspace.unit_of_work() as uow:
            asset_id = uow.assets.add(
                Asset(project_id=project.id, content_hash=content_hash, uri="/draft.png")
            ).id
        # Approved but never started: approval is what partitions the batch into
        # jobs, so this is the earliest state a job exists to ask about at all,
        # and `require_pre_labelable` admits only `in_annotation`.
        batch = batches.create(project.id, "first", [asset_id])
        batches.approve(batch.id)
        job = batches.jobs(batch.id)[0]
        connection = connections.create(
            "draft-connection",
            connection_type=ConnectionType.HTTP,
            model_id="acme/detector",
            model_revision="abc123",
            endpoint_url="http://localhost:9",
        )
        pool = FakeProviderPool()

        with pytest.raises(BatchNotInAnnotation):
            pre_label(workspace, job_id=job.id, connection_id=connection.id, pool=pool)

        assert pool.calls == 0
    finally:
        workspace.close()


def _two_job_batch(fixture: Fixture, name: str) -> tuple[UUID, AnnotationJob, AnnotationJob]:
    """A batch of ``fixture``'s project cut into two jobs, open and the first started."""
    assets = [fixture._asset(f"{name}-{index}") for index in range(3)]
    batch = fixture.batches.create(fixture.project.id, name, assets)
    fixture.batches.approve(batch.id, BySize(size=2))
    fixture.batches.start(batch.id)
    first, second = fixture.batches.jobs(batch.id)
    fixture.jobs.start(first.id)
    return batch.id, first, second


def test_a_run_reaches_only_the_job_it_was_asked_about(prelabel_fixture: Fixture) -> None:
    """Two jobs of one batch: the run over the first leaves the second untouched."""
    _, first, second = _two_job_batch(prelabel_fixture, "two-jobs")

    outcome = pre_label(
        prelabel_fixture.workspace,
        job_id=first.id,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )

    assert outcome.assets_considered == 2
    untouched = prelabel_fixture.jobs.get(second.id)
    assert all(p is AssetProgress.UNANNOTATED for p in untouched.progress.values())
    for asset_id in untouched.progress:
        assert prelabel_fixture.annotations.for_asset(second.id, asset_id) == []


def test_a_completed_job_is_refused_before_anything_loads(prelabel_fixture: Fixture) -> None:
    for asset_id in prelabel_fixture.assets:
        prelabel_fixture.mark(asset_id, AssetProgress.SKIPPED)
    prelabel_fixture.jobs.complete(prelabel_fixture.job_id)

    with pytest.raises(JobFinished):
        pre_label(
            prelabel_fixture.workspace,
            job_id=prelabel_fixture.job_id,
            connection_id=prelabel_fixture.connection.id,
            pool=prelabel_fixture.pool,
        )
    assert prelabel_fixture.pool.calls == 0


def test_open_jobs_of_lists_the_batchs_open_jobs_in_segment_order(
    prelabel_fixture: Fixture,
) -> None:
    batch_id, first, second = _two_job_batch(prelabel_fixture, "two-jobs")

    listed = open_jobs_of(prelabel_fixture.workspace, batch_id)
    assert [job.id for job in listed] == [first.id, second.id]

    for asset_id in first.progress:
        prelabel_fixture.jobs.mark(first.id, asset_id, AssetProgress.SKIPPED)
    prelabel_fixture.jobs.complete(first.id)

    still_open = open_jobs_of(prelabel_fixture.workspace, batch_id)
    assert [job.id for job in still_open] == [second.id]


def test_an_asset_the_model_found_nothing_on_stays_untouched(
    empty_answer_fixture: Fixture,
) -> None:
    """ "Found nothing" and "reviewed and found empty" are different facts."""
    outcome = pre_label(
        empty_answer_fixture.workspace,
        job_id=empty_answer_fixture.job_id,
        connection_id=empty_answer_fixture.connection.id,
        pool=empty_answer_fixture.pool,
    )

    assert outcome.assets_labeled == 0
    job = empty_answer_fixture.job()
    assert job.progress[empty_answer_fixture.assets[0]] is AssetProgress.UNANNOTATED


def test_stopping_leaves_what_was_entered_entered(prelabel_fixture: Fixture) -> None:
    """Cancellation is between assets, so nothing is half-written."""
    seen = iter([False, True, True, True])

    outcome = pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        should_stop=lambda: next(seen),
        pool=prelabel_fixture.pool,
    )

    assert outcome.stopped_early is True
    assert outcome.assets_labeled == 1
    job = prelabel_fixture.job()
    pre_labeled = [
        asset_id
        for asset_id in prelabel_fixture.assets
        if job.progress[asset_id] is AssetProgress.PRE_LABELED
    ]
    assert len(pre_labeled) == 1


def test_progress_is_reported_in_assets(prelabel_fixture: Fixture) -> None:
    reported: list[tuple[int, int]] = []

    pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        on_progress=lambda done, total: reported.append((done, total)),
        pool=prelabel_fixture.pool,
    )

    assert reported[-1] == (3, 3)


def test_a_merged_span_is_discarded_and_the_run_completes(
    merged_span_fixture: Fixture,
) -> None:
    """The bug: a text-prompted detector can answer with text that was never one
    of the phrases asked for. ``truck bus`` — the exact merged span observed
    against a real model — must not fail the run; it is discarded and counted,
    while the mappable region beside it is entered normally."""
    outcome = pre_label(
        merged_span_fixture.workspace,
        job_id=merged_span_fixture.job_id,
        connection_id=merged_span_fixture.connection.id,
        pool=merged_span_fixture.pool,
    )

    assert outcome.assets_considered == 3
    assert outcome.assets_labeled == 3
    assert outcome.annotations_written == 3
    assert outcome.regions_discarded == 3
    job = merged_span_fixture.job()
    for asset_id in merged_span_fixture.assets:
        assert job.progress[asset_id] is AssetProgress.PRE_LABELED
        written = merged_span_fixture.annotations_on(asset_id)
        assert [annotation.label_class for annotation in written] == ["car"]


def test_a_capitalized_class_receives_the_casefolded_answer(
    capitalized_class_fixture: Fixture,
) -> None:
    """The prompt casefolds every phrase (``transformers_provider.prompt_text``),
    so a class spelled ``Car`` sends ``car.`` and the model answers ``car``. The
    match must fold case, and the annotation must carry the schema's own
    spelling rather than the model's."""
    pre_label(
        capitalized_class_fixture.workspace,
        job_id=capitalized_class_fixture.job_id,
        connection_id=capitalized_class_fixture.connection.id,
        pool=capitalized_class_fixture.pool,
    )

    written = capitalized_class_fixture.annotations_on(capitalized_class_fixture.assets[0])
    assert [annotation.label_class for annotation in written] == ["Car"]


def test_an_asset_whose_only_regions_are_unmappable_stays_unannotated(
    only_unmappable_fixture: Fixture,
) -> None:
    """ "Found nothing writable" and "reviewed and found empty" are different
    facts: an asset whose only answer is a merged span nobody could attribute
    is left untouched, not entered with zero annotations."""
    outcome = pre_label(
        only_unmappable_fixture.workspace,
        job_id=only_unmappable_fixture.job_id,
        connection_id=only_unmappable_fixture.connection.id,
        pool=only_unmappable_fixture.pool,
    )

    assert outcome.assets_labeled == 0
    assert outcome.regions_discarded == 3
    job = only_unmappable_fixture.job()
    for asset_id in only_unmappable_fixture.assets:
        assert job.progress[asset_id] is AssetProgress.UNANNOTATED
        assert only_unmappable_fixture.annotations_on(asset_id) == []


def test_a_region_wholly_outside_a_measured_asset_is_discarded(
    partly_off_frame_fixture: Fixture,
) -> None:
    outcome = pre_label(
        partly_off_frame_fixture.workspace,
        job_id=partly_off_frame_fixture.job_id,
        connection_id=partly_off_frame_fixture.connection.id,
        pool=partly_off_frame_fixture.pool,
    )

    assert outcome.annotations_written == 1
    assert outcome.regions_discarded == 0
    assert outcome.regions_out_of_bounds == 1
    assert [
        annotation.geometry
        for annotation in partly_off_frame_fixture.annotations_on(
            partly_off_frame_fixture.assets[0]
        )
    ] == [BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0)]


def test_an_asset_whose_only_regions_are_off_frame_stays_unannotated(
    only_off_frame_fixture: Fixture,
) -> None:
    outcome = pre_label(
        only_off_frame_fixture.workspace,
        job_id=only_off_frame_fixture.job_id,
        connection_id=only_off_frame_fixture.connection.id,
        pool=only_off_frame_fixture.pool,
    )

    assert outcome.assets_labeled == 0
    assert outcome.regions_discarded == 0
    assert outcome.regions_out_of_bounds == 1
    job = only_off_frame_fixture.job()
    assert job.progress[only_off_frame_fixture.assets[0]] is AssetProgress.UNANNOTATED
    assert only_off_frame_fixture.annotations_on(only_off_frame_fixture.assets[0]) == []


def test_stopping_after_an_off_frame_region_keeps_its_count(
    early_stop_off_frame_fixture: Fixture,
) -> None:
    seen = iter([False, True])

    outcome = pre_label(
        early_stop_off_frame_fixture.workspace,
        job_id=early_stop_off_frame_fixture.job_id,
        connection_id=early_stop_off_frame_fixture.connection.id,
        should_stop=lambda: next(seen),
        pool=early_stop_off_frame_fixture.pool,
    )

    assert outcome.stopped_early is True
    assert outcome.annotations_written == 1
    assert outcome.regions_discarded == 0
    assert outcome.regions_out_of_bounds == 1
    job = early_stop_off_frame_fixture.job()
    assert job.progress[early_stop_off_frame_fixture.assets[0]] is AssetProgress.PRE_LABELED
    assert job.progress[early_stop_off_frame_fixture.assets[1]] is AssetProgress.UNANNOTATED


def test_a_polygon_class_is_asked_of_a_model_that_answers_polygons() -> None:
    """A schema is not a box schema; the model's declaration is what narrows it."""
    schema = AnnotationSchema(project_id=uuid4(), version=1, classes=(POST, LANE))
    assert detectable_classes(schema, POLYGONS) == ("lane",)
    assert prompt_plan(schema, POLYGONS).excluded == (
        PreLabelExcludedClass(
            name="post", reasons=(PreLabelExclusionReason.NO_PRODUCIBLE_GEOMETRY,)
        ),
    )


def test_a_class_admitting_either_shape_is_asked_whichever_the_model_produces() -> None:
    schema = AnnotationSchema(project_id=uuid4(), version=1, classes=(CAR,))
    assert detectable_classes(schema, BOXES) == ("car",)
    assert detectable_classes(schema, POLYGONS) == ("car",)


def test_the_plan_carries_the_shapes_it_was_derived_against() -> None:
    schema = AnnotationSchema(project_id=uuid4(), version=1, classes=(POST,))
    assert prompt_plan(schema, EITHER).produces == EITHER


def test_the_refusal_names_the_shapes_the_model_produces() -> None:
    assert "a box or a polygon can be written as" in no_detectable_class_message(3, EITHER)
    assert "a polygon can be written as" in no_detectable_class_message(3, POLYGONS)


def test_a_polygon_only_schema_runs_against_a_polygon_producing_model(tmp_path: Path) -> None:
    """The bug this round closes: the schema that used to be refused outright."""
    fixture = Fixture(
        tmp_path,
        "polygons",
        classes=(LANE,),
        produces=POLYGONS,
        regions=(
            PredictedRegion(
                label="lane",
                confidence=0.9,
                geometry=PolygonGeometry(points=[(1.0, 1.0), (5.0, 1.0), (5.0, 5.0)]),
            ),
        ),
    )
    try:
        outcome = pre_label(
            fixture.workspace,
            job_id=fixture.job_id,
            connection_id=fixture.connection.id,
            pool=fixture.pool,
        )

        assert outcome.annotations_written == 3
        assert fixture.pool.last_prompt.phrases == ("lane",)
    finally:
        fixture.close()


def test_a_region_in_a_shape_its_class_does_not_admit_is_discarded(tmp_path: Path) -> None:
    """The model declares both shapes, the class admits one; the other shape is
    dropped before the atomic write and counted, so one wrong region cannot
    refuse the whole asset."""
    fixture = Fixture(
        tmp_path,
        "mixed",
        classes=(POST,),
        produces=EITHER,
        regions=(
            _region("post"),
            PredictedRegion(
                label="post",
                confidence=0.8,
                geometry=PolygonGeometry(points=[(1.0, 1.0), (5.0, 1.0), (5.0, 5.0)]),
            ),
        ),
    )
    try:
        outcome = pre_label(
            fixture.workspace,
            job_id=fixture.job_id,
            connection_id=fixture.connection.id,
            pool=fixture.pool,
        )

        assert outcome.annotations_written == 3
        assert outcome.regions_discarded == 3
    finally:
        fixture.close()


def test_a_region_in_a_shape_the_model_never_declared_is_discarded(tmp_path: Path) -> None:
    """The class admits both shapes, the model declares only one; the shape it
    never declared is dropped before the atomic write and counted, exactly as
    a shape the class does not admit is."""
    fixture = Fixture(
        tmp_path,
        "undeclared",
        classes=(CAR,),
        produces=BOXES,
        regions=(
            _region("car"),
            PredictedRegion(
                label="car",
                confidence=0.8,
                geometry=PolygonGeometry(points=[(1.0, 1.0), (5.0, 1.0), (5.0, 5.0)]),
            ),
        ),
    )
    try:
        outcome = pre_label(
            fixture.workspace,
            job_id=fixture.job_id,
            connection_id=fixture.connection.id,
            pool=fixture.pool,
        )

        assert outcome.annotations_written == 3
        assert outcome.regions_discarded == 3
    finally:
        fixture.close()


# --- choosing which of the model's shapes a run writes ---------------------------


def _both_shapes_fixture(tmp_path: Path, name: str) -> Fixture:
    """A model that answers a box and a polygon for one class admitting both."""
    return Fixture(
        tmp_path,
        name,
        classes=(CAR,),
        produces=EITHER,
        regions=(
            _region("car"),
            PredictedRegion(
                label="car",
                confidence=0.8,
                geometry=PolygonGeometry(points=[(1.0, 1.0), (5.0, 1.0), (5.0, 5.0)]),
            ),
        ),
    )


def test_a_selection_narrows_what_a_two_shape_model_writes(tmp_path: Path) -> None:
    """Asked for boxes only, a run against a model answering both writes the
    boxes and counts the polygon among what could not be written — the same
    path a shape the model never declared takes."""
    fixture = _both_shapes_fixture(tmp_path, "selected-boxes")
    try:
        outcome = pre_label(
            fixture.workspace,
            job_id=fixture.job_id,
            connection_id=fixture.connection.id,
            geometries=BOXES,
            pool=fixture.pool,
        )

        assert outcome.annotations_written == 3
        assert outcome.regions_discarded == 3
        for asset_id in fixture.assets:
            assert [one.geometry.type for one in fixture.annotations_on(asset_id)] == [
                GeometryType.BBOX
            ]
    finally:
        fixture.close()


def test_no_selection_writes_every_shape_the_model_produces(tmp_path: Path) -> None:
    """``None`` is the whole declared set — today's behaviour, unchanged."""
    fixture = _both_shapes_fixture(tmp_path, "unselected")
    try:
        outcome = pre_label(
            fixture.workspace,
            job_id=fixture.job_id,
            connection_id=fixture.connection.id,
            geometries=None,
            pool=fixture.pool,
        )

        assert outcome.annotations_written == 6
        assert outcome.regions_discarded == 0
    finally:
        fixture.close()


def test_a_selection_outside_what_the_model_produces_is_refused_before_anything_runs(
    prelabel_fixture: Fixture,
) -> None:
    with pytest.raises(GeometryNotProduced) as refused:
        pre_label(
            prelabel_fixture.workspace,
            job_id=prelabel_fixture.job_id,
            connection_id=prelabel_fixture.connection.id,
            geometries=POLYGONS,
            pool=prelabel_fixture.pool,
        )

    assert "polygon" in str(refused.value)
    assert "a box" in str(refused.value)
    assert prelabel_fixture.pool.calls == 0


def test_an_empty_selection_is_refused_rather_than_run_as_a_no_op(
    prelabel_fixture: Fixture,
) -> None:
    with pytest.raises(GeometryNotProduced):
        pre_label(
            prelabel_fixture.workspace,
            job_id=prelabel_fixture.job_id,
            connection_id=prelabel_fixture.connection.id,
            geometries=frozenset(),
            pool=prelabel_fixture.pool,
        )

    assert prelabel_fixture.pool.calls == 0


def test_the_announced_plan_carries_the_effective_shapes(tmp_path: Path) -> None:
    """What a run announces is what it writes — the selection, not the declaration."""
    fixture = _both_shapes_fixture(tmp_path, "announced-selection")
    seen: list[PreLabelPlan] = []
    try:
        pre_label(
            fixture.workspace,
            job_id=fixture.job_id,
            connection_id=fixture.connection.id,
            geometries=POLYGONS,
            on_plan=seen.append,
            pool=fixture.pool,
        )

        assert seen[0].produces == POLYGONS
    finally:
        fixture.close()


def test_a_selection_that_leaves_the_schema_nothing_to_hold_is_refused(tmp_path: Path) -> None:
    """Boxes selected of a two-shape model over a polygon-only schema: the
    narrowing runs before the schema gate, so the schema refusal names the
    effective shapes."""
    fixture = Fixture(tmp_path, "narrowed-out", classes=(LANE,), produces=EITHER)
    try:
        with pytest.raises(SchemaHasNoDetectableClass) as refused:
            pre_label(
                fixture.workspace,
                job_id=fixture.job_id,
                connection_id=fixture.connection.id,
                geometries=BOXES,
                pool=fixture.pool,
            )

        assert "a box can be written as" in str(refused.value)
        assert fixture.pool.calls == 0
    finally:
        fixture.close()


def test_planned_reports_the_effective_shapes(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, "planned-selection", classes=(CAR, LANE), produces=EITHER)
    try:
        plan = planned(
            fixture.workspace,
            batch_id=fixture.batch.id,
            connection_id=fixture.connection.id,
            geometries=BOXES,
            pool=fixture.pool,
        )

        assert plan.produces == BOXES
        assert plan.asked == ("car",)
        assert [one.name for one in plan.excluded] == ["lane"]
        assert plan.excluded[0].reasons == (PreLabelExclusionReason.NO_PRODUCIBLE_GEOMETRY,)
    finally:
        fixture.close()


def test_planned_refuses_a_selection_outside_what_the_model_produces(
    prelabel_fixture: Fixture,
) -> None:
    with pytest.raises(GeometryNotProduced):
        planned(
            prelabel_fixture.workspace,
            batch_id=prelabel_fixture.batch.id,
            connection_id=prelabel_fixture.connection.id,
            geometries=POLYGONS,
            pool=prelabel_fixture.pool,
        )


def test_effective_produces_is_the_declaration_or_the_selection_inside_it() -> None:
    assert effective_produces(EITHER, None) == EITHER
    assert effective_produces(EITHER, BOXES) == BOXES
    assert effective_produces(EITHER, EITHER) == EITHER
    with pytest.raises(GeometryNotProduced):
        effective_produces(BOXES, POLYGONS)
    with pytest.raises(GeometryNotProduced):
        effective_produces(BOXES, EITHER)
    with pytest.raises(GeometryNotProduced):
        effective_produces(EITHER, frozenset())


POSE_ONLY = ServedFamily(
    offers=(
        ServedCapability(
            task=Task.POSE,
            prompt=ModelCapability.BOX_SUGGEST,
            produces=frozenset({GeometryType.KEYPOINTS}),
        ),
    )
)


@pytest.mark.parametrize("task", [None, Task.POSE], ids=["any-task", "pose"])
def test_a_pose_model_is_refused_pointing_at_the_detector_and_pose_pair(task: Task | None) -> None:
    """A pose model finds nobody, so a schema alone cannot prompt it."""
    with pytest.raises(UnsupportedPrompt) as refused:
        resolve_offers(POSE_ONLY, OutputSelection(task=task), connection_name="pose")

    message = str(refused.value)
    assert "runs a pose model" in message
    assert "detector and pose model pair" in message
    assert "pose_connection_id" in message
    assert "text_detect" not in message


def test_served_for_returns_the_connections_declared_family(prelabel_fixture: Fixture) -> None:
    declared = served_for(
        prelabel_fixture.workspace, prelabel_fixture.connection.id, pool=prelabel_fixture.pool
    )

    assert declared == ServedFamily(capability=ModelCapability.TEXT_DETECT, produces=BOXES)


def test_served_for_refuses_a_point_prompt_connection(segmenter_fixture: Fixture) -> None:
    with pytest.raises(UnsupportedPrompt):
        served_for(
            segmenter_fixture.workspace,
            segmenter_fixture.connection.id,
            pool=segmenter_fixture.pool,
        )


def test_planned_answers_the_plan_a_run_would_prompt_with(prelabel_fixture: Fixture) -> None:
    plan = planned(
        prelabel_fixture.workspace,
        batch_id=prelabel_fixture.batch.id,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )

    assert plan.asked == ("post",)
    assert plan.produces == BOXES
    assert prelabel_fixture.pool.calls == 0


def test_planned_refuses_a_point_prompt_connection(segmenter_fixture: Fixture) -> None:
    """The same refusal, in the same order, as a run of that connection."""
    with pytest.raises(UnsupportedPrompt):
        planned(
            segmenter_fixture.workspace,
            batch_id=segmenter_fixture.batch.id,
            connection_id=segmenter_fixture.connection.id,
            pool=segmenter_fixture.pool,
        )


# --- selecting a project's batches -------------------------------------------


def _second_open_batch(fixture: Fixture, name: str, *, seeds: range) -> UUID:
    """Another batch of ``fixture.project``, approved and started, over fresh assets."""
    assets = [fixture._asset(f"{name}-{seed}") for seed in seeds]
    batch = fixture.batches.create(fixture.project.id, name, assets)
    fixture.batches.approve(batch.id)
    fixture.batches.start(batch.id)
    return batch.id


def test_the_default_selection_is_every_open_batch_in_listing_order(
    prelabel_fixture: Fixture,
) -> None:
    second = _second_open_batch(prelabel_fixture, "second", seeds=range(10, 12))
    draft = prelabel_fixture.batches.create(prelabel_fixture.project.id, "draft", [])

    selected = select_pre_labelable(prelabel_fixture.workspace, prelabel_fixture.project.id, BOXES)

    assert [one.id for one in selected] == [prelabel_fixture.batch.id, second]
    assert draft.id not in {one.id for one in selected}


def test_a_named_selection_keeps_its_order_and_collapses_duplicates(
    prelabel_fixture: Fixture,
) -> None:
    second = _second_open_batch(prelabel_fixture, "second", seeds=range(10, 12))

    selected = select_pre_labelable(
        prelabel_fixture.workspace,
        prelabel_fixture.project.id,
        BOXES,
        [second, prelabel_fixture.batch.id, second],
    )

    assert [one.id for one in selected] == [second, prelabel_fixture.batch.id]


def _asset_for(fixture: Fixture, project_id: UUID, seed: str) -> UUID:
    """An asset seeded like ``Fixture._asset``, but owned by a different project."""
    content_hash = fixture.workspace.blob_store.put(BytesIO(seed.encode()))
    with fixture.workspace.unit_of_work() as uow:
        return uow.assets.add(
            Asset(project_id=project_id, content_hash=content_hash, uri=f"/tmp/{seed}.png")
        ).id


def test_a_named_batch_of_another_project_is_not_found(prelabel_fixture: Fixture) -> None:
    other = ProjectService(prelabel_fixture.workspace).create("other-project")
    asset = _asset_for(prelabel_fixture, other.id, "other-0")
    theirs = prelabel_fixture.batches.create(other.id, "theirs", [asset])

    with pytest.raises(BatchNotFound, match="in project"):
        select_pre_labelable(
            prelabel_fixture.workspace, prelabel_fixture.project.id, BOXES, [theirs.id]
        )


def test_a_named_batch_that_is_not_open_is_refused(prelabel_fixture: Fixture) -> None:
    draft = prelabel_fixture.batches.create(prelabel_fixture.project.id, "draft", [])

    with pytest.raises(BatchNotInAnnotation, match="draft"):
        select_pre_labelable(
            prelabel_fixture.workspace, prelabel_fixture.project.id, BOXES, [draft.id]
        )


def test_a_project_with_no_open_batch_is_refused_by_name(prelabel_fixture: Fixture) -> None:
    for job in prelabel_fixture.batches.jobs(prelabel_fixture.batch.id):
        for asset_id in job.progress:
            prelabel_fixture.jobs.mark(job.id, asset_id, AssetProgress.SKIPPED)
        prelabel_fixture.jobs.complete(job.id)
    prelabel_fixture.batches.complete(prelabel_fixture.batch.id)

    with pytest.raises(BatchNotInAnnotation, match="has no batch open for annotation"):
        select_pre_labelable(prelabel_fixture.workspace, prelabel_fixture.project.id, BOXES)


def test_an_explicitly_empty_selection_is_refused_by_its_own_sentence(
    prelabel_fixture: Fixture,
) -> None:
    with pytest.raises(BatchNotInAnnotation, match="no batch named"):
        select_pre_labelable(prelabel_fixture.workspace, prelabel_fixture.project.id, BOXES, [])


def test_an_unknown_project_is_not_found(prelabel_fixture: Fixture) -> None:
    with pytest.raises(ProjectNotFound):
        select_pre_labelable(prelabel_fixture.workspace, uuid4(), BOXES)


def test_a_selected_batch_with_no_detectable_class_is_refused_by_name(
    prelabel_fixture: Fixture,
) -> None:
    """The refusal names the batch, because a project-wide request cannot otherwise
    say which pin to exclude by name."""
    prelabel_fixture.schemas.create_version(
        prelabel_fixture.project.id, [LANE], allow_destructive=True
    )
    _second_open_batch(prelabel_fixture, "lanes", seeds=range(20, 22))

    with pytest.raises(SchemaHasNoDetectableClass, match="batch 'lanes'"):
        select_pre_labelable(prelabel_fixture.workspace, prelabel_fixture.project.id, BOXES)


def test_a_polygon_only_schema_is_selected_for_a_model_that_produces_polygons(
    polygon_only_fixture: Fixture,
) -> None:
    selected = select_pre_labelable(
        polygon_only_fixture.workspace, polygon_only_fixture.project.id, POLYGONS
    )

    assert [one.id for one in selected] == [polygon_only_fixture.batch.id]


def test_a_replacing_run_rewrites_every_pre_labeled_frame_and_counts_what_it_replaced(
    prelabel_fixture: Fixture,
) -> None:
    first = pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )
    before = {
        a: [x.id for x in prelabel_fixture.annotations_on(a)] for a in prelabel_fixture.assets
    }

    again = pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        replace_model_labels=True,
        pool=prelabel_fixture.pool,
    )

    assert again.assets_considered == 3
    assert again.assets_labeled == 3
    assert again.annotations_written == first.annotations_written == 3
    assert again.annotations_replaced == 3
    job = prelabel_fixture.job()
    for asset_id in prelabel_fixture.assets:
        now = [x.id for x in prelabel_fixture.annotations_on(asset_id)]
        assert len(now) == 1 and now != before[asset_id]
        assert job.progress[asset_id] is AssetProgress.PRE_LABELED


def test_a_replacing_run_leaves_a_persons_frame_alone(prelabel_fixture: Fixture) -> None:
    """Confirmed means judged: `pre_labeled -> annotated` by `mark`, labels untouched."""
    pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )
    confirmed = prelabel_fixture.assets[0]
    prelabel_fixture.mark(confirmed, AssetProgress.ANNOTATED)
    kept = [x.id for x in prelabel_fixture.annotations_on(confirmed)]

    again = pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        replace_model_labels=True,
        pool=prelabel_fixture.pool,
    )

    assert again.assets_considered == 2
    assert again.annotations_replaced == 2
    assert [x.id for x in prelabel_fixture.annotations_on(confirmed)] == kept
    assert prelabel_fixture.job().progress[confirmed] is AssetProgress.ANNOTATED


def test_a_replacing_run_also_enters_frames_still_untouched(prelabel_fixture: Fixture) -> None:
    pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )
    # Discard one frame's model labels by hand: back to untouched.
    discarded = prelabel_fixture.assets[1]
    ids = [x.id for x in prelabel_fixture.annotations_on(discarded)]
    prelabel_fixture.annotations.delete(prelabel_fixture.job().id, ids)
    assert prelabel_fixture.job().progress[discarded] is AssetProgress.UNANNOTATED

    again = pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        replace_model_labels=True,
        pool=prelabel_fixture.pool,
    )

    assert again.assets_considered == 3
    assert again.assets_labeled == 3
    assert again.annotations_replaced == 2
    assert prelabel_fixture.job().progress[discarded] is AssetProgress.PRE_LABELED


def test_a_replacing_run_that_finds_nothing_now_returns_the_frame_to_unannotated(
    prelabel_fixture: Fixture,
) -> None:
    pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )
    prelabel_fixture.pool.regions = ()

    again = pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        replace_model_labels=True,
        pool=prelabel_fixture.pool,
    )

    assert again.assets_considered == 3
    assert again.assets_labeled == 0
    assert again.annotations_written == 0
    assert again.annotations_replaced == 3
    for asset_id in prelabel_fixture.assets:
        assert prelabel_fixture.annotations_on(asset_id) == []
        assert prelabel_fixture.job().progress[asset_id] is AssetProgress.UNANNOTATED


def test_a_pre_labeled_frame_taken_over_mid_run_is_skipped_by_a_replacing_run(
    prelabel_fixture: Fixture,
) -> None:
    pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )
    moved = prelabel_fixture.assets[1]

    def confirm_it(asset_id: UUID) -> None:
        if asset_id == moved:
            prelabel_fixture.mark(asset_id, AssetProgress.ANNOTATED)

    prelabel_fixture.pool.on_asset = confirm_it

    again = pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        replace_model_labels=True,
        pool=prelabel_fixture.pool,
    )

    assert again.assets_skipped == 1
    assert again.annotations_replaced == 2
    assert prelabel_fixture.job().progress[moved] is AssetProgress.ANNOTATED


def test_an_unflagged_second_run_still_never_touches_a_pre_labeled_frame(
    prelabel_fixture: Fixture,
) -> None:
    pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )
    again = pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )
    assert again.assets_considered == 0
    assert again.annotations_replaced == 0


# --- running a selection -------------------------------------------------------


def _open_batch_of_jobs(fixture: Fixture, name: str, count: int, *, per_job: int) -> UUID:
    assets = [fixture._asset(f"{name}-{seed}") for seed in range(count)]
    batch = fixture.batches.create(fixture.project.id, name, assets)
    fixture.batches.approve(batch.id, BySize(size=per_job))
    fixture.batches.start(batch.id)
    return batch.id


def _selection_of(fixture: Fixture, *batch_ids: UUID) -> list[Batch]:
    return select_pre_labelable(fixture.workspace, fixture.project.id, BOXES, list(batch_ids))


def test_a_selection_runs_each_batch_and_each_job_in_order(prelabel_fixture: Fixture) -> None:
    second = _open_batch_of_jobs(prelabel_fixture, "second", 4, per_job=2)
    selected = _selection_of(prelabel_fixture, second, prelabel_fixture.batch.id)
    events: list[tuple[str, str, int]] = []

    ran = pre_label_selection(
        prelabel_fixture.workspace,
        selected,
        connection_id=prelabel_fixture.connection.id,
        on_batch=lambda one: events.append(("batch", one.name, 0)),
        on_plan=lambda one, index, _plan: events.append(("plan", one.name, index)),
        pool=prelabel_fixture.pool,
    )

    second_jobs = [job.id for job in open_jobs_of(prelabel_fixture.workspace, second)]
    assert [(job.batch.name, job.job_id) for job in ran] == [
        ("second", second_jobs[0]),
        ("second", second_jobs[1]),
        ("first", prelabel_fixture.job_id),
    ]
    assert [job.outcome.annotations_written for job in ran] == [2, 2, 3]
    assert events == [
        ("batch", "second", 0),
        ("plan", "second", 0),
        ("plan", "second", 1),
        ("batch", "first", 0),
        ("plan", "first", 0),
    ]


def test_progress_reports_the_batch_it_belongs_to(prelabel_fixture: Fixture) -> None:
    second = _open_batch_of_jobs(prelabel_fixture, "second", 2, per_job=2)
    reports: list[tuple[str, int, int]] = []

    pre_label_selection(
        prelabel_fixture.workspace,
        _selection_of(prelabel_fixture, prelabel_fixture.batch.id, second),
        connection_id=prelabel_fixture.connection.id,
        on_progress=lambda one, done, total: reports.append((one.name, done, total)),
        pool=prelabel_fixture.pool,
    )

    assert reports == [("first", n, 3) for n in (1, 2, 3)] + [("second", n, 2) for n in (1, 2)]


def test_every_job_keeps_its_plan_whether_or_not_anyone_listens(
    prelabel_fixture: Fixture,
) -> None:
    second = _open_batch_of_jobs(prelabel_fixture, "second", 4, per_job=2)

    ran = pre_label_selection(
        prelabel_fixture.workspace,
        _selection_of(prelabel_fixture, prelabel_fixture.batch.id, second),
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )

    assert len(ran) == 3
    assert all(job.plan.asked == ("post",) and job.plan.produces == BOXES for job in ran)


def test_a_failure_part_way_propagates_and_keeps_what_earlier_jobs_entered(
    prelabel_fixture: Fixture,
) -> None:
    second = _open_batch_of_jobs(prelabel_fixture, "second", 2, per_job=2)
    second_job = open_jobs_of(prelabel_fixture.workspace, second)[0]
    selected = _selection_of(prelabel_fixture, prelabel_fixture.batch.id, second)

    class Interrupted(Exception):
        pass

    def fail_in_the_second_batch(asset_id: UUID) -> None:
        if asset_id in prelabel_fixture.jobs.get(second_job.id).progress:
            raise Interrupted

    prelabel_fixture.pool.on_asset = fail_in_the_second_batch

    with pytest.raises(Interrupted):
        pre_label_selection(
            prelabel_fixture.workspace,
            selected,
            connection_id=prelabel_fixture.connection.id,
            pool=prelabel_fixture.pool,
        )

    entered = prelabel_fixture.job().progress
    assert set(entered.values()) == {AssetProgress.PRE_LABELED}
    assert set(prelabel_fixture.jobs.get(second_job.id).progress.values()) == {
        AssetProgress.UNANNOTATED
    }

    prelabel_fixture.pool.on_asset = None
    resumed = pre_label_selection(
        prelabel_fixture.workspace,
        selected,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )
    assert [job.outcome.annotations_written for job in resumed] == [0, 2]


# --- a run with no dispatcher is still a run on the job's record --------------


def test_an_inline_run_is_recorded_as_the_jobs_latest_run(prelabel_fixture: Fixture) -> None:
    """The CLI and MCP block on the run, so no queue row is ever enqueued for it.

    ``pre_label_recorded`` writes the row the queue would have, so the job reads
    back the run it just had rather than null.
    """
    jobs = JobService(prelabel_fixture.workspace)
    assert jobs.latest_pre_label_run(prelabel_fixture.job_id) is None

    pre_label_recorded(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )

    run = jobs.latest_pre_label_run(prelabel_fixture.job_id)
    assert run is not None
    assert run.state is BackgroundJobState.SUCCEEDED
    assert run.annotation_job_id == prelabel_fixture.job_id
    assert (run.assets_processed, run.assets_total, run.assets_labeled) == (3, 3, 3)
    assert run.stopped_early is False
    batch_runs = BatchService(prelabel_fixture.workspace).pre_label_runs()
    assert batch_runs[run.batch_id].job_id == run.job_id


def test_a_refused_inline_run_leaves_no_row(polygon_only_fixture: Fixture) -> None:
    with pytest.raises(SchemaHasNoDetectableClass):
        pre_label_recorded(
            polygon_only_fixture.workspace,
            job_id=polygon_only_fixture.job_id,
            connection_id=polygon_only_fixture.connection.id,
            pool=polygon_only_fixture.pool,
        )

    assert (
        JobService(polygon_only_fixture.workspace).latest_pre_label_run(polygon_only_fixture.job_id)
        is None
    )


def test_an_inline_run_stopped_by_its_cancel_flag_settles_cancelled(
    prelabel_fixture: Fixture,
) -> None:
    """A server on the same workspace can cancel it, as it can a queued run.

    Cancelled from ``on_plan``, the first moment the row exists: the reporter
    re-reads the flag at most once per interval, but never skips the first read.
    """
    workspace = prelabel_fixture.workspace

    def cancel(_: PreLabelPlan) -> None:
        row = JobService(workspace).latest_pre_label_run(prelabel_fixture.job_id)
        assert row is not None
        workspace.job_queue.request_cancel(row.job_id)

    outcome = pre_label_recorded(
        workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        on_plan=cancel,
        pool=prelabel_fixture.pool,
    )

    run = JobService(workspace).latest_pre_label_run(prelabel_fixture.job_id)
    assert run is not None
    assert outcome.stopped_early is True
    assert run.state is BackgroundJobState.CANCELLED
    assert run.stopped_early is True


def test_an_inline_run_that_fails_settles_failed_with_its_reason(
    prelabel_fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(done: int, total: int) -> None:
        raise RuntimeError("the model fell over")

    with pytest.raises(RuntimeError):
        pre_label_recorded(
            prelabel_fixture.workspace,
            job_id=prelabel_fixture.job_id,
            connection_id=prelabel_fixture.connection.id,
            on_progress=boom,
            pool=prelabel_fixture.pool,
        )

    run = JobService(prelabel_fixture.workspace).latest_pre_label_run(prelabel_fixture.job_id)
    assert run is not None
    assert run.state is BackgroundJobState.FAILED
    assert run.error == "the model fell over"


def test_an_inline_run_whose_receipt_fails_unexpectedly_still_tells_the_observer(
    prelabel_fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    settled: list[tuple[BackgroundJobState, BaseException | None]] = []

    class Observer:
        def recorded(self, row: BackgroundJob) -> None:
            pass

        def settled(
            self, row: BackgroundJob, outcome: BackgroundJobOutcome, error: BaseException | None
        ) -> None:
            settled.append((outcome.state, error))

    def broken_finish(job_id: UUID, outcome: BackgroundJobOutcome, **_: object) -> None:
        raise RuntimeError("the store went away")

    monkeypatch.setattr(prelabel_fixture.workspace.job_queue, "finish", broken_finish)

    with pytest.raises(RuntimeError, match="the store went away"):
        pre_label_recorded(
            prelabel_fixture.workspace,
            job_id=prelabel_fixture.job_id,
            connection_id=prelabel_fixture.connection.id,
            pool=prelabel_fixture.pool,
            observer=Observer(),
        )

    assert settled == [(BackgroundJobState.SUCCEEDED, None)]


# --- #951: a confirmed label in the trunk is not replaceable from another batch --


def _promoted_then_reopened(
    fixture: Fixture, *, promote: bool = True
) -> tuple[UUID, dict[UUID, list[UUID]]]:
    """Batch one pre-labeled, confirmed, completed and promoted; batch two cut over it.

    Every label on those assets is a model's, so the second batch opens them
    ``pre_labeled`` — and so within reach of a replacing run — although a person
    confirmed each one in the first.
    """
    pre_label(
        fixture.workspace,
        job_id=fixture.job_id,
        connection_id=fixture.connection.id,
        pool=fixture.pool,
    )
    for asset_id in fixture.assets:
        fixture.mark(asset_id, AssetProgress.ANNOTATED)
    fixture.jobs.complete(fixture.job_id)
    fixture.batches.complete(fixture.batch.id)
    if promote:
        DatasetService(fixture.workspace).promote(fixture.batch.id)
    confirmed = {a: [x.id for x in fixture.annotations_on(a)] for a in fixture.assets}

    second = fixture.batches.create(fixture.project.id, "second", fixture.assets)
    fixture.batches.approve(second.id)
    job_id = fixture.batches.jobs(second.id)[0].id
    fixture.batches.start(second.id)
    fixture.jobs.start(job_id)
    assert all(
        progress is AssetProgress.PRE_LABELED
        for progress in fixture.jobs.get(job_id).progress.values()
    )
    return job_id, confirmed


def test_a_replacing_run_on_another_batch_leaves_the_trunks_confirmed_labels(
    prelabel_fixture: Fixture,
) -> None:
    job_id, confirmed = _promoted_then_reopened(prelabel_fixture)

    outcome = pre_label(
        prelabel_fixture.workspace,
        job_id=job_id,
        connection_id=prelabel_fixture.connection.id,
        replace_model_labels=True,
        pool=prelabel_fixture.pool,
    )

    assert outcome.assets_protected == len(confirmed)
    assert outcome.annotations_replaced == 0
    assert outcome.annotations_written == 0
    for asset_id, ids in confirmed.items():
        assert [x.id for x in prelabel_fixture.annotations.for_asset(job_id, asset_id)] == ids


def test_the_door_refuses_to_replace_a_trunk_members_labels(prelabel_fixture: Fixture) -> None:
    """The run filters trunk members out; the door is the guard for any other caller."""
    job_id, _ = _promoted_then_reopened(prelabel_fixture)
    asset_id = prelabel_fixture.assets[0]

    with pytest.raises(AssetNotWritable, match="already in the dataset"):
        prelabel_fixture.annotations.enter_unreviewed(job_id, [], replacing={asset_id})

    assert prelabel_fixture.annotations.for_asset(job_id, asset_id)


def test_a_replacing_run_leaves_labels_confirmed_in_a_completed_batch_never_promoted(
    prelabel_fixture: Fixture,
) -> None:
    """#1211: completion, not promotion, is what makes a confirmation final."""
    job_id, confirmed = _promoted_then_reopened(prelabel_fixture, promote=False)

    outcome = pre_label(
        prelabel_fixture.workspace,
        job_id=job_id,
        connection_id=prelabel_fixture.connection.id,
        replace_model_labels=True,
        pool=prelabel_fixture.pool,
    )

    assert outcome.assets_considered == 0
    assert outcome.assets_skipped == 0
    assert outcome.assets_protected == len(confirmed)
    assert outcome.annotations_replaced == 0
    assert outcome.annotations_written == 0
    for asset_id, ids in confirmed.items():
        assert [x.id for x in prelabel_fixture.annotations.for_asset(job_id, asset_id)] == ids


def test_the_door_refuses_to_replace_labels_confirmed_in_a_completed_batch(
    prelabel_fixture: Fixture,
) -> None:
    job_id, confirmed = _promoted_then_reopened(prelabel_fixture, promote=False)
    asset_id = prelabel_fixture.assets[0]

    with pytest.raises(AssetNotWritable, match="confirmed in another batch"):
        prelabel_fixture.annotations.enter_unreviewed(job_id, [], replacing={asset_id})

    assert [x.id for x in prelabel_fixture.annotations.for_asset(job_id, asset_id)] == confirmed[
        asset_id
    ]


def test_a_replacing_run_still_replaces_a_frame_outside_the_trunk(
    prelabel_fixture: Fixture,
) -> None:
    """Only trunk members are protected; the ordinary replacing run is unchanged."""
    job_id, _ = _promoted_then_reopened(prelabel_fixture)
    fresh = prelabel_fixture._asset("fresh")
    batch = prelabel_fixture.batches.create(prelabel_fixture.project.id, "third", [fresh])
    prelabel_fixture.batches.approve(batch.id)
    third_job = prelabel_fixture.batches.jobs(batch.id)[0].id
    prelabel_fixture.batches.start(batch.id)
    prelabel_fixture.jobs.start(third_job)
    pre_label(
        prelabel_fixture.workspace,
        job_id=third_job,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )

    again = pre_label(
        prelabel_fixture.workspace,
        job_id=third_job,
        connection_id=prelabel_fixture.connection.id,
        replace_model_labels=True,
        pool=prelabel_fixture.pool,
    )

    assert again.annotations_replaced == 1


# --- #1211: completion, not promotion, makes a confirmation final ------------


_SETTLE_BY: dict[AssetProgress, tuple[AssetProgress, ...]] = {
    AssetProgress.ANNOTATED: (AssetProgress.ANNOTATED,),
    AssetProgress.ACCEPTED: (
        AssetProgress.ANNOTATED,
        AssetProgress.REVIEW_PENDING,
        AssetProgress.ACCEPTED,
    ),
    AssetProgress.REVIEW_PENDING: (AssetProgress.ANNOTATED, AssetProgress.REVIEW_PENDING),
    AssetProgress.SKIPPED: (AssetProgress.SKIPPED,),
}


def _open_over(fixture: Fixture, name: str, assets: list[UUID]) -> tuple[UUID, UUID]:
    batch = fixture.batches.create(fixture.project.id, name, assets)
    fixture.batches.approve(batch.id)
    job_id = fixture.batches.jobs(batch.id)[0].id
    fixture.batches.start(batch.id)
    fixture.jobs.start(job_id)
    return batch.id, job_id


def _settled_then_reopened(
    fixture: Fixture, settled: AssetProgress, *, complete: bool = True
) -> UUID:
    """Batch one pre-labeled and every frame settled at ``settled``; batch two cut over it."""
    pre_label(
        fixture.workspace,
        job_id=fixture.job_id,
        connection_id=fixture.connection.id,
        pool=fixture.pool,
    )
    for asset_id in fixture.assets:
        for step in _SETTLE_BY[settled]:
            fixture.mark(asset_id, step)
    if complete:
        fixture.jobs.complete(fixture.job_id)
        fixture.batches.complete(fixture.batch.id)
    _, job_id = _open_over(fixture, "second", fixture.assets)
    assert set(fixture.jobs.get(job_id).progress.values()) == {AssetProgress.PRE_LABELED}
    return job_id


def _replace(fixture: Fixture, job_id: UUID) -> PreLabelOutcome:
    return pre_label(
        fixture.workspace,
        job_id=job_id,
        connection_id=fixture.connection.id,
        replace_model_labels=True,
        pool=fixture.pool,
    )


@pytest.mark.parametrize(
    ("settled", "protected"),
    [
        (AssetProgress.ANNOTATED, True),
        (AssetProgress.ACCEPTED, True),
        (AssetProgress.SKIPPED, False),
    ],
)
def test_only_a_frame_a_completed_batch_settled_promotable_is_protected(
    prelabel_fixture: Fixture, settled: AssetProgress, protected: bool
) -> None:
    job_id = _settled_then_reopened(prelabel_fixture, settled)

    outcome = _replace(prelabel_fixture, job_id)

    count = len(prelabel_fixture.assets)
    assert outcome.assets_protected == (count if protected else 0)
    assert outcome.annotations_replaced == (0 if protected else count)


@pytest.mark.parametrize(
    ("settled", "protected"),
    [
        (AssetProgress.ANNOTATED, True),
        (AssetProgress.REVIEW_PENDING, True),
        (AssetProgress.ACCEPTED, True),
        (AssetProgress.SKIPPED, False),
    ],
)
def test_a_frame_confirmed_in_a_batch_still_open_is_protected(
    prelabel_fixture: Fixture, settled: AssetProgress, protected: bool
) -> None:
    """#1212: a confirmation counts from the moment it is made, not from completion."""
    job_id = _settled_then_reopened(prelabel_fixture, settled, complete=False)

    outcome = _replace(prelabel_fixture, job_id)

    count = len(prelabel_fixture.assets)
    assert outcome.assets_protected == (count if protected else 0)
    assert outcome.annotations_replaced == (0 if protected else count)


# --- #1212: a confirmation in another open batch is protected too -------------


def _pre_labeled_then_confirmed_elsewhere(
    fixture: Fixture,
) -> tuple[UUID, UUID, dict[UUID, list[UUID]]]:
    """B (the fixture's batch) pre-labels; A, open over the same frames, confirms B's labels."""
    pre_label(
        fixture.workspace,
        job_id=fixture.job_id,
        connection_id=fixture.connection.id,
        pool=fixture.pool,
    )
    batch_a, confirming = _open_over(fixture, "A", fixture.assets)
    for asset_id in fixture.assets:
        fixture.jobs.mark(confirming, asset_id, AssetProgress.ANNOTATED)
    confirmed = {a: [x.id for x in fixture.annotations_on(a)] for a in fixture.assets}
    assert all(
        x.job_id == fixture.job_id for a in fixture.assets for x in fixture.annotations_on(a)
    )
    return batch_a, confirming, confirmed


def test_a_replacing_run_leaves_its_own_labels_another_open_batch_confirmed(
    prelabel_fixture: Fixture,
) -> None:
    """#1212: the rows are B's own, but A judged them after B wrote them."""
    fixture = prelabel_fixture
    _, _, confirmed = _pre_labeled_then_confirmed_elsewhere(fixture)

    outcome = _replace(fixture, fixture.job_id)

    assert outcome.assets_protected == len(confirmed)
    assert outcome.annotations_replaced == 0
    for asset_id, ids in confirmed.items():
        assert [x.id for x in fixture.annotations_on(asset_id)] == ids


def test_the_door_refuses_to_replace_labels_another_open_batch_confirmed(
    prelabel_fixture: Fixture,
) -> None:
    fixture = prelabel_fixture
    _, _, confirmed = _pre_labeled_then_confirmed_elsewhere(fixture)
    asset_id = fixture.assets[0]

    with pytest.raises(AssetNotWritable, match="confirmed in another batch"):
        fixture.annotations.enter_unreviewed(fixture.job_id, [], replacing={asset_id})

    assert [x.id for x in fixture.annotations_on(asset_id)] == confirmed[asset_id]


def _confirmed_in_a_batch_opened_over(fixture: Fixture, settled: AssetProgress) -> UUID:
    _, other = _open_over(fixture, "A", fixture.assets)
    for asset_id in fixture.assets:
        for step in _SETTLE_BY[settled]:
            fixture.jobs.mark(other, asset_id, step)
    return other


@pytest.mark.parametrize(
    ("settled", "protected"),
    [
        (AssetProgress.ANNOTATED, True),
        (AssetProgress.REVIEW_PENDING, True),
        (AssetProgress.ACCEPTED, True),
        (AssetProgress.SKIPPED, False),
    ],
)
def test_a_first_run_leaves_a_frame_another_open_batch_judged_unlabeled(
    prelabel_fixture: Fixture, settled: AssetProgress, protected: bool
) -> None:
    """#1801: a bare frame another batch judged must not receive a model's labels."""
    fixture = prelabel_fixture
    _confirmed_in_a_batch_opened_over(fixture, settled)

    outcome = pre_label(
        fixture.workspace,
        job_id=fixture.job_id,
        connection_id=fixture.connection.id,
        pool=fixture.pool,
    )

    count = len(fixture.assets)
    assert outcome.assets_protected == (count if protected else 0)
    assert outcome.assets_considered == (0 if protected else count)
    assert outcome.assets_skipped == 0
    for asset_id in fixture.assets:
        assert bool(fixture.annotations_on(asset_id)) is not protected


def test_a_first_run_is_not_stopped_by_a_state_another_open_batch_only_seeded(
    prelabel_fixture: Fixture,
) -> None:
    """#1801: nobody in an open batch stood behind a state its approval seeded."""
    fixture = prelabel_fixture
    asset_id = fixture.assets[0]
    _seeded_annotated(fixture, asset_id, "seeded")
    fixture.annotations.delete(fixture.job_id, [a.id for a in fixture.annotations_on(asset_id)])

    outcome = pre_label(
        fixture.workspace,
        job_id=fixture.job_id,
        connection_id=fixture.connection.id,
        pool=fixture.pool,
    )

    assert outcome.assets_protected == 0
    assert fixture.annotations_on(asset_id)


def test_a_labeled_unannotated_frame_is_not_counted_as_protected(
    prelabel_fixture: Fixture,
) -> None:
    fixture = prelabel_fixture
    asset_id = fixture.assets[0]
    other = _confirmed_in_a_batch_opened_over(fixture, AssetProgress.ANNOTATED)
    fixture.annotations.add(other, [_box(asset_id)])
    assert fixture.jobs.get(fixture.job_id).progress[asset_id] is AssetProgress.UNANNOTATED

    outcome = pre_label(
        fixture.workspace,
        job_id=fixture.job_id,
        connection_id=fixture.connection.id,
        pool=fixture.pool,
    )

    assert outcome.assets_protected == len(fixture.assets) - 1


def test_the_door_refuses_a_first_write_on_a_frame_another_open_batch_judged(
    prelabel_fixture: Fixture,
) -> None:
    fixture = prelabel_fixture
    _confirmed_in_a_batch_opened_over(fixture, AssetProgress.ANNOTATED)
    asset_id = fixture.assets[0]
    template = _box(asset_id, provenance="model", model_ref="acme/detector@abc123")

    with pytest.raises(AssetNotWritable, match="no other batch has judged"):
        fixture.annotations.enter_unreviewed(fixture.job_id, [template])

    assert fixture.annotations_on(asset_id) == []


def test_a_later_write_of_this_job_does_not_excuse_a_first_run(
    prelabel_fixture: Fixture,
) -> None:
    """#1801: a delete here is stamped later than A's judgment, and says nothing about it."""
    fixture = prelabel_fixture
    asset_id = fixture.assets[0]
    other = _confirmed_in_a_batch_opened_over(fixture, AssetProgress.ANNOTATED)
    confirmed = _touched(fixture, other, asset_id)
    assert confirmed is not None
    with fixture.workspace.unit_of_work() as uow:
        assert (
            uow.set_asset_progress(
                fixture.job_id,
                asset_id,
                expected=AssetProgress.UNANNOTATED,
                progress=AssetProgress.UNANNOTATED,
                touched_at=confirmed + timedelta(seconds=1),
            )
            is None
        )

    with fixture.workspace.unit_of_work() as uow:
        excused = confirmed_elsewhere(uow, fixture.job(), fixture.batch.id, [asset_id])
        judged = confirmed_elsewhere(
            uow, fixture.job(), fixture.batch.id, [asset_id], first_write=True
        )

    assert asset_id not in excused
    assert asset_id in judged


def test_the_batch_that_confirmed_promotes_the_labels_it_judged(
    prelabel_fixture: Fixture,
) -> None:
    """#1212's report: A completes and promotes; the trunk holds what A's person saw."""
    fixture = prelabel_fixture
    batch_a, confirming, confirmed = _pre_labeled_then_confirmed_elsewhere(fixture)
    _replace(fixture, fixture.job_id)

    fixture.jobs.complete(confirming)
    fixture.batches.complete(batch_a)
    DatasetService(fixture.workspace).promote(batch_a)

    with fixture.workspace.unit_of_work() as uow:
        dataset = ProjectService(fixture.workspace).require_dataset(uow, fixture.project.id)
        assert member_asset_ids_of(uow, dataset) == frozenset(confirmed)
    for asset_id, ids in confirmed.items():
        assert [x.id for x in fixture.annotations_on(asset_id)] == ids


def test_a_completed_batch_that_confirmed_this_jobs_labels_protects_them(
    prelabel_fixture: Fixture,
) -> None:
    """The edge #1211 left: E confirmed rows D wrote, then completed while D stayed open."""
    fixture = prelabel_fixture
    batch_a, confirming, confirmed = _pre_labeled_then_confirmed_elsewhere(fixture)
    fixture.jobs.complete(confirming)
    fixture.batches.complete(batch_a)

    outcome = _replace(fixture, fixture.job_id)

    assert outcome.assets_protected == len(confirmed)
    assert outcome.annotations_replaced == 0


def _touched(fixture: Fixture, job_id: UUID, asset_id: UUID) -> datetime | None:
    with fixture.workspace.unit_of_work() as uow:
        return uow.asset_touched(job_id, asset_id)


def _seeded_annotated(fixture: Fixture, asset_id: UUID, name: str) -> tuple[UUID, UUID]:
    """A batch cut over a frame a person labeled elsewhere: it opens ``annotated``, unmoved."""
    _, labeling = _open_over(fixture, f"{name}-by-hand", [asset_id])
    fixture.annotations.add(labeling, [_box(asset_id)])
    fixture.jobs.mark(labeling, asset_id, AssetProgress.SKIPPED)
    batch_id, seeded = _open_over(fixture, name, [asset_id])
    assert fixture.jobs.get(seeded).progress[asset_id] is AssetProgress.ANNOTATED
    assert _touched(fixture, seeded, asset_id) is None
    return batch_id, seeded


@pytest.mark.parametrize("complete", [False, True])
def test_a_seeded_annotated_frame_protects_only_once_its_batch_completes(
    prelabel_fixture: Fixture, complete: bool
) -> None:
    """Nobody in an open batch stood behind a state its approval seeded (#1212)."""
    fixture = prelabel_fixture
    asset_id = fixture.assets[0]
    pre_label(
        fixture.workspace,
        job_id=fixture.job_id,
        connection_id=fixture.connection.id,
        pool=fixture.pool,
    )
    _, replacing = _open_over(fixture, "replacing", [asset_id])
    assert _touched(fixture, replacing, asset_id) is None
    seeded_batch, seeded = _seeded_annotated(fixture, asset_id, "seeded")
    if complete:
        fixture.jobs.complete(seeded)
        fixture.batches.complete(seeded_batch)

    outcome = _replace(fixture, replacing)

    assert outcome.assets_protected == (1 if complete else 0)
    assert outcome.annotations_replaced == (0 if complete else 1)
    assert [a.provenance for a in fixture.annotations.for_asset(replacing, asset_id)].count(
        "human"
    ) == 1


def test_a_seeded_annotated_frame_never_protects_this_jobs_own_later_labels(
    prelabel_fixture: Fixture,
) -> None:
    """Completed or not, an unstamped state was seeded at approval or predates the stamp."""
    fixture = prelabel_fixture
    asset_id = fixture.assets[0]
    seeded_batch, seeded = _seeded_annotated(fixture, asset_id, "seeded")
    fixture.jobs.complete(seeded)
    fixture.batches.complete(seeded_batch)
    fixture.annotations.delete(fixture.job_id, [a.id for a in fixture.annotations_on(asset_id)])
    pre_label(
        fixture.workspace,
        job_id=fixture.job_id,
        connection_id=fixture.connection.id,
        pool=fixture.pool,
    )
    assert _touched(fixture, fixture.job_id, asset_id) is not None

    outcome = _replace(fixture, fixture.job_id)

    assert outcome.assets_protected == 0
    assert outcome.annotations_replaced == len(fixture.assets)


@pytest.mark.parametrize(("offset", "protected"), [(-1, False), (0, True)])
def test_this_jobs_labels_are_replaceable_only_when_written_strictly_after_a_confirmation(
    prelabel_fixture: Fixture, offset: int, protected: bool
) -> None:
    """A tie cannot say which came first, so it protects."""
    fixture = prelabel_fixture
    asset_id = fixture.assets[0]
    _, confirming, _ = _pre_labeled_then_confirmed_elsewhere(fixture)
    written = _touched(fixture, fixture.job_id, asset_id)
    assert written is not None
    with fixture.workspace.unit_of_work() as uow:
        assert (
            uow.set_asset_progress(
                confirming,
                asset_id,
                expected=AssetProgress.ANNOTATED,
                progress=AssetProgress.ANNOTATED,
                touched_at=written + timedelta(microseconds=offset),
            )
            is None
        )

    with fixture.workspace.unit_of_work() as uow:
        confirmed = confirmed_elsewhere(uow, fixture.job(), fixture.batch.id, [asset_id])

    assert (asset_id in confirmed) is protected


def test_a_replacing_run_replaces_its_own_job_labels_on_a_frame_confirmed_earlier(
    prelabel_fixture: Fixture,
) -> None:
    """Confirmed in A, emptied in C, pre-labeled again in D: D's own output is not A's."""
    fixture = prelabel_fixture
    asset_id = fixture.assets[0]
    pre_label(
        fixture.workspace,
        job_id=fixture.job_id,
        connection_id=fixture.connection.id,
        pool=fixture.pool,
    )
    for each in fixture.assets:
        fixture.mark(each, AssetProgress.ANNOTATED)
    fixture.jobs.complete(fixture.job_id)
    fixture.batches.complete(fixture.batch.id)

    correction, emptying = _open_over(fixture, "correction", [asset_id])
    fixture.annotations.delete(
        emptying, [a.id for a in fixture.annotations.for_asset(emptying, asset_id)]
    )
    fixture.jobs.mark(emptying, asset_id, AssetProgress.SKIPPED)
    fixture.jobs.complete(emptying)
    fixture.batches.complete(correction)

    _, again = _open_over(fixture, "again", [asset_id])
    first = pre_label(
        fixture.workspace, job_id=again, connection_id=fixture.connection.id, pool=fixture.pool
    )
    assert first.annotations_written == 1

    outcome = _replace(fixture, again)

    assert outcome.assets_protected == 0
    assert outcome.annotations_replaced == 1
    assert [a.job_id for a in fixture.annotations.for_asset(again, asset_id)] == [again]


def test_a_point_cloud_asset_is_passed_over_and_counted(prelabel_fixture: Fixture) -> None:
    """A detector reads pixels; a scan in the batch is skipped, never sent to it."""
    scan = PointCloudMetadata(
        format=PointCloudFormat.PCD,
        point_count=1,
        bounds=PointCloudBounds(minimum=(0.0, 0.0, 0.0), maximum=(0.0, 0.0, 0.0)),
        fields=("x", "y", "z"),
    )
    with prelabel_fixture.workspace.unit_of_work() as uow:
        stored = uow.assets.get(prelabel_fixture.assets[0])
        assert stored is not None
        uow.assets.update(
            Asset.model_validate(
                stored.model_dump() | {"modality": "point_cloud", "point_cloud": scan}
            )
        )

    outcome = pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        pool=prelabel_fixture.pool,
    )

    assert (outcome.assets_considered, outcome.assets_skipped) == (2, 1)
    assert prelabel_fixture.annotations_on(prelabel_fixture.assets[0]) == []


TAGS: Final = frozenset({GeometryType.CLASSIFICATION_TAG})


def _tag_class(name: str) -> LabelClass:
    return LabelClass(name=name, geometries=(GeometryType.CLASSIFICATION_TAG,))


def _tag_region(label: str, confidence: float = 0.9) -> PredictedRegion:
    return PredictedRegion(label=label, confidence=confidence, geometry=ClassificationGeometry())


def _tag_schema(*names: str) -> AnnotationSchema:
    return AnnotationSchema(
        project_id=uuid4(), version=1, classes=tuple(_tag_class(name) for name in names)
    )


def test_a_classifier_leaves_out_every_class_whose_name_reads_the_same() -> None:
    schema = _tag_schema("traffic_light", "cat", "traffic light", "Traffic-Light")

    plan = prompt_plan(schema, TAGS, tasks=(Task.CLASSIFY,))

    assert plan.asked == ("cat",)
    assert plan.excluded == (
        PreLabelExcludedClass(
            name="traffic_light",
            reasons=(PreLabelExclusionReason.NAME_COLLISION,),
            conflicts_with=("traffic light", "Traffic-Light"),
        ),
        PreLabelExcludedClass(
            name="traffic light",
            reasons=(PreLabelExclusionReason.NAME_COLLISION,),
            conflicts_with=("traffic_light", "Traffic-Light"),
        ),
        PreLabelExcludedClass(
            name="Traffic-Light",
            reasons=(PreLabelExclusionReason.NAME_COLLISION,),
            conflicts_with=("traffic_light", "traffic light"),
        ),
    )
    assert [one.name for one in plan.class_geometries] == ["cat"]


def test_a_classifier_asks_every_class_when_no_two_names_read_the_same() -> None:
    schema = _tag_schema("traffic_light", "cat", "street light")

    plan = prompt_plan(schema, TAGS, tasks=(Task.CLASSIFY,))

    assert plan.asked == ("traffic_light", "cat", "street light")
    assert plan.excluded == ()


def test_a_class_that_cannot_be_asked_anyway_collides_with_nothing() -> None:
    needs_color = LabelClass(
        name="traffic light",
        geometries=(GeometryType.CLASSIFICATION_TAG,),
        attributes=(Attribute(name="color", kind="boolean", required=True),),
    )
    schema = AnnotationSchema(
        project_id=uuid4(), version=1, classes=(_tag_class("traffic_light"), needs_color)
    )

    plan = prompt_plan(schema, TAGS, tasks=(Task.CLASSIFY,))

    assert plan.asked == ("traffic_light",)
    assert plan.excluded == (
        PreLabelExcludedClass(
            name="traffic light", reasons=(PreLabelExclusionReason.REQUIRED_ATTRIBUTE,)
        ),
    )


def test_a_detector_still_asks_classes_whose_names_differ_only_in_separators() -> None:
    schema = AnnotationSchema(
        project_id=uuid4(),
        version=1,
        classes=(
            LabelClass(name="traffic_light", geometries=(GeometryType.BBOX,)),
            LabelClass(name="traffic light", geometries=(GeometryType.BBOX,)),
        ),
    )

    plan = prompt_plan(schema, BOXES, tasks=(Task.DETECT,))

    assert plan.asked == ("traffic_light", "traffic light")
    assert plan.excluded == ()


@pytest.fixture
def colliding_tags_fixture(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(
        tmp_path,
        "colliding-tags",
        classes=(_tag_class("traffic_light"), _tag_class("traffic light"), _tag_class("cat")),
        regions=(_tag_region("cat"),),
        produces=TAGS,
    )
    yield fixture
    fixture.close()


def test_the_plan_a_classifier_run_reports_names_the_collision(
    colliding_tags_fixture: Fixture,
) -> None:
    fixture = colliding_tags_fixture
    plan = planned(
        fixture.workspace,
        batch_id=fixture.batch.id,
        connection_id=fixture.connection.id,
        pool=fixture.pool,
    )

    assert plan.asked == ("cat",)
    assert {one.name: one.conflicts_with for one in plan.excluded} == {
        "traffic_light": ("traffic light",),
        "traffic light": ("traffic_light",),
    }


def test_a_classifier_run_asks_and_tags_only_the_classes_that_do_not_collide(
    colliding_tags_fixture: Fixture,
) -> None:
    fixture = colliding_tags_fixture
    announced: list[PreLabelPlan] = []

    outcome = pre_label(
        fixture.workspace,
        job_id=fixture.job_id,
        connection_id=fixture.connection.id,
        on_plan=announced.append,
        pool=fixture.pool,
    )

    assert announced[0].asked == ("cat",)
    assert isinstance(fixture.pool.last_prompt, TextPrompt)
    assert fixture.pool.last_prompt.phrases == ("cat",)
    assert outcome.assets_labeled == 3
    for asset_id in fixture.assets:
        assert [one.label_class for one in fixture.annotations_on(asset_id)] == ["cat"]


def test_a_classifier_run_refuses_a_schema_whose_every_class_collides(tmp_path: Path) -> None:
    fixture = Fixture(
        tmp_path,
        "all-colliding",
        classes=(_tag_class("traffic_light"), _tag_class("traffic light")),
        regions=(_tag_region("traffic light"),),
        produces=TAGS,
    )
    try:
        with pytest.raises(SchemaHasNoDetectableClass, match="read as the same prompt word"):
            pre_label(
                fixture.workspace,
                job_id=fixture.job_id,
                connection_id=fixture.connection.id,
                pool=fixture.pool,
            )
    finally:
        fixture.close()


def test_a_replacing_run_skips_a_frame_that_gains_a_classification_tag_mid_run(
    tmp_path: Path,
) -> None:
    fixture = Fixture(
        tmp_path,
        "tag-race",
        classes=(_tag_class("cat"), _tag_class("dog")),
        regions=(_tag_region("cat"),),
        produces=TAGS,
    )
    try:
        pre_label(
            fixture.workspace,
            job_id=fixture.job_id,
            connection_id=fixture.connection.id,
            pool=fixture.pool,
        )
        raced = fixture.assets[1]
        human_tag = Annotation(
            asset_id=raced,
            label_class="dog",
            schema_version=1,
            geometry=ClassificationGeometry(),
            provenance="human",
        )

        def tag_it(asset_id: UUID) -> None:
            if asset_id == raced:
                with fixture.workspace.unit_of_work() as uow:
                    uow.annotations.add_many([human_tag])

        fixture.pool.on_asset = tag_it
        fixture.pool.regions = (_tag_region("dog"),)

        again = pre_label(
            fixture.workspace,
            job_id=fixture.job_id,
            connection_id=fixture.connection.id,
            replace_model_labels=True,
            pool=fixture.pool,
        )

        assert again.assets_considered == 3
        assert again.assets_skipped == 1
        assert again.assets_labeled == 2
        assert again.annotations_replaced == 2
        tags = [(one.label_class, one.provenance) for one in fixture.annotations_on(raced)]
        assert sorted(tags) == [("cat", "model"), ("dog", "human")]
        for other in (fixture.assets[0], fixture.assets[2]):
            assert [one.label_class for one in fixture.annotations_on(other)] == ["dog"]
    finally:
        fixture.close()


def test_a_connection_offering_detect_and_classify_keeps_box_classes_whose_names_collide() -> None:
    schema = AnnotationSchema(
        project_id=uuid4(),
        version=1,
        classes=(
            LabelClass(name="traffic_light", geometries=(GeometryType.BBOX,)),
            LabelClass(name="traffic light", geometries=(GeometryType.BBOX,)),
            _tag_class("night"),
            _tag_class("night sky"),
        ),
    )

    plan = prompt_plan(schema, BOXES | TAGS, tasks=(Task.CLASSIFY, Task.DETECT), per_class=None)

    assert plan.asked == ("traffic_light", "traffic light", "night", "night sky")
    assert plan.excluded == ()


def test_a_class_taking_both_shapes_still_collides_for_a_classifier_that_tags_it() -> None:
    schema = AnnotationSchema(
        project_id=uuid4(),
        version=1,
        classes=(
            LabelClass(
                name="traffic_light",
                geometries=(GeometryType.BBOX, GeometryType.CLASSIFICATION_TAG),
            ),
            _tag_class("traffic light"),
        ),
    )

    plan = prompt_plan(schema, BOXES | TAGS, tasks=(Task.CLASSIFY, Task.DETECT))

    assert plan.asked == ()
    assert {one.name for one in plan.excluded} == {"traffic_light", "traffic light"}


def _colliding_fixture(tmp_path: Path, name: str, *classes: str) -> Fixture:
    return Fixture(
        tmp_path,
        name,
        classes=tuple(_tag_class(one) for one in classes),
        regions=(_tag_region(classes[-1]),),
        produces=TAGS,
    )


def test_the_launch_check_refuses_a_schema_whose_every_class_collides(tmp_path: Path) -> None:
    fixture = _colliding_fixture(tmp_path, "launch-all", "traffic_light", "traffic light")
    try:
        batch = fixture.batches.get(fixture.batch.id)

        with pytest.raises(SchemaHasNoDetectableClass, match="read as the same prompt word"):
            require_detectable_schema(fixture.workspace, batch, TAGS, (Task.CLASSIFY,))

        require_detectable_schema(fixture.workspace, batch, TAGS)
    finally:
        fixture.close()


def test_the_launch_check_accepts_a_schema_that_only_partly_collides(tmp_path: Path) -> None:
    fixture = _colliding_fixture(tmp_path, "launch-part", "traffic_light", "traffic light", "cat")
    try:
        batch = fixture.batches.get(fixture.batch.id)

        schema = require_detectable_schema(fixture.workspace, batch, TAGS, (Task.CLASSIFY,))

        assert schema.version == 1
    finally:
        fixture.close()


def test_the_project_fan_out_refuses_an_all_colliding_pin_naming_the_batch(
    tmp_path: Path,
) -> None:
    fixture = _colliding_fixture(tmp_path, "fan-all", "traffic_light", "traffic light")
    try:
        with pytest.raises(SchemaHasNoDetectableClass, match="batch 'first'"):
            select_pre_labelable(
                fixture.workspace, fixture.project.id, TAGS, None, (Task.CLASSIFY,)
            )

        assert [
            one.id for one in select_pre_labelable(fixture.workspace, fixture.project.id, TAGS)
        ] == [fixture.batch.id]
    finally:
        fixture.close()


def test_the_project_fan_out_accepts_a_partly_colliding_pin(tmp_path: Path) -> None:
    fixture = _colliding_fixture(tmp_path, "fan-part", "traffic_light", "traffic light", "cat")
    try:
        selected = select_pre_labelable(
            fixture.workspace, fixture.project.id, TAGS, None, (Task.CLASSIFY,)
        )

        assert [one.id for one in selected] == [fixture.batch.id]
    finally:
        fixture.close()


def _tagging_fixture(tmp_path: Path, name: str, *regions: PredictedRegion) -> Fixture:
    return Fixture(
        tmp_path,
        name,
        classes=(_tag_class("cat"), _tag_class("dog")),
        regions=regions,
        produces=TAGS,
    )


def _tag_by_hand_when_asked(fixture: Fixture, raced: UUID, label_class: str) -> None:
    human_tag = Annotation(
        asset_id=raced,
        label_class=label_class,
        schema_version=1,
        geometry=ClassificationGeometry(),
        provenance="human",
    )

    def tag_it(asset_id: UUID) -> None:
        if asset_id == raced:
            with fixture.workspace.unit_of_work() as uow:
                uow.annotations.add_many([human_tag])

    fixture.pool.on_asset = tag_it


def test_a_single_label_run_writes_no_tag_on_a_frame_already_tagged_elsewhere(
    tmp_path: Path,
) -> None:
    fixture = _tagging_fixture(tmp_path, "single-carried", _tag_region("cat"))
    try:
        raced = fixture.assets[1]
        _tag_by_hand_when_asked(fixture, raced, "dog")

        outcome = pre_label(
            fixture.workspace,
            job_id=fixture.job_id,
            connection_id=fixture.connection.id,
            label_policy=LabelPolicy.SINGLE_LABEL,
            pool=fixture.pool,
        )

        assert outcome.assets_labeled == 2
        assert outcome.annotations_written == 2
        assert outcome.regions_discarded == 1
        assert [(one.label_class, one.provenance) for one in fixture.annotations_on(raced)] == [
            ("dog", "human")
        ]
    finally:
        fixture.close()


def test_a_multi_label_run_drops_only_the_duplicate_tag_and_keeps_the_rest(
    tmp_path: Path,
) -> None:
    fixture = _tagging_fixture(
        tmp_path,
        "multi-duplicate",
        _tag_region("cat", 0.9),
        _tag_region("cat", 0.8),
        _tag_region("dog", 0.7),
    )
    try:
        outcome = pre_label(
            fixture.workspace,
            job_id=fixture.job_id,
            connection_id=fixture.connection.id,
            pool=fixture.pool,
        )

        assert outcome.assets_labeled == 3
        assert outcome.assets_skipped == 0
        assert outcome.annotations_written == 6
        assert outcome.regions_discarded == 3
        for asset_id in fixture.assets:
            assert sorted(one.label_class for one in fixture.annotations_on(asset_id)) == [
                "cat",
                "dog",
            ]
    finally:
        fixture.close()


def test_a_replacing_single_label_run_replaces_its_own_model_tags(tmp_path: Path) -> None:
    fixture = _tagging_fixture(tmp_path, "replace-own", _tag_region("cat"))
    try:
        pre_label(
            fixture.workspace,
            job_id=fixture.job_id,
            connection_id=fixture.connection.id,
            label_policy=LabelPolicy.SINGLE_LABEL,
            pool=fixture.pool,
        )
        fixture.pool.regions = (_tag_region("dog"),)

        again = pre_label(
            fixture.workspace,
            job_id=fixture.job_id,
            connection_id=fixture.connection.id,
            replace_model_labels=True,
            label_policy=LabelPolicy.SINGLE_LABEL,
            pool=fixture.pool,
        )

        assert again.annotations_replaced == 3
        assert again.annotations_written == 3
        assert again.regions_discarded == 0
        for asset_id in fixture.assets:
            assert [one.label_class for one in fixture.annotations_on(asset_id)] == ["dog"]
    finally:
        fixture.close()

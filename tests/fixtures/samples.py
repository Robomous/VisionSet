# usage: from tests.fixtures.samples import PROJECT, RELEASE
"""One fully-populated instance of every domain model a surface publishes.

The `tests/fixtures/media.py` precedent: a plain module of module-level values,
no pytest import and no fixtures, so anything may reach for it. It exists for
`tests/cli/test_json_contract.py`, which compares `visionset.wire`'s JSON
projections against the server's wire models field by field.

**Every optional field is populated.** A sample carrying `None` where a nested
model belongs would let the projection of that nested model go unchecked, which
is exactly the drift the parity gate is for.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from visionset.kernel.domain import (
    Annotation,
    AnnotationJob,
    AnnotationJobState,
    AnnotationSchema,
    Asset,
    AssetProgress,
    Attribute,
    AugmentationResolution,
    AugmentOp,
    AugmentStep,
    BalancedClass,
    BalancePolicy,
    BalanceReport,
    Batch,
    BatchState,
    BboxGeometry,
    BlockingAsset,
    ChangeKind,
    ClassCompatibility,
    ClassCount,
    ClassExportStatus,
    ClassificationGeometry,
    ClassSelectionAccounting,
    ConnectionSetupState,
    ConnectionType,
    Cuboid3DGeometry,
    Dataset,
    DatasetStats,
    DraftAttribute,
    DraftKeypointSpec,
    DraftLabelClass,
    DraftTextSpec,
    ExcludedClass,
    ExportCompatibility,
    ExportDriver,
    ExportFileMapping,
    ExportPlan,
    ExportPreprocessing,
    ExportResult,
    ExportSource,
    ExportStepOutcome,
    ExportStepSkip,
    GeometryType,
    ImageFormat,
    InferenceConnection,
    IngestFailure,
    IngestFailureKind,
    IngestJob,
    IngestState,
    KeypointsGeometry,
    KeypointSpec,
    LabelClass,
    ObbGeometry,
    OrphanGuard,
    PolygonGeometry,
    Polyline3DGeometry,
    PolylineGeometry,
    PreprocessingPreview,
    PreprocessingRecipe,
    PreviewLoss,
    Project,
    ProjectPreview,
    QualityIssue,
    QualityScope,
    QualitySeverity,
    ReasonCode,
    RecipeAssessment,
    RecipeCounts,
    RecipeRefusal,
    RecipeSpec,
    RecipeUsage,
    Release,
    ReleaseVerification,
    ResizeStep,
    ResizeStrategy,
    SchemaChange,
    SchemaChangePreview,
    SchemaDiff,
    SchemaDraft,
    SchemaProvenance,
    SchemaPublication,
    Source,
    SourceKind,
    SplitBalance,
    SplitClassBalance,
    SplitClassCell,
    SplitFoldPopulation,
    SplitFoldReport,
    SplitImbalance,
    SplitRecipe,
    SplitReport,
    SplitWarning,
    StepCompatibility,
    StepSkipReason,
    TextSpec,
    ThumbnailBackfill,
    TimeRange,
    TransformedAnnotation,
    Verdict,
    VertexVisibility,
    VideoMetadata,
    VideoProvenance,
    rasterize_rings,
    sample_plan,
)
from visionset.kernel.domain.embedding import EmbeddingModel
from visionset.kernel.domain.image_signals import (
    ImageSignalThresholds,
    UnmeasuredCounts,
    assemble_signals,
)
from visionset.kernel.domain.missing_annotations import (
    AssetReview,
    MissingKind,
    MissingSuggestion,
    MissingTally,
    MissingThresholds,
    UnitSuggestions,
    assemble_missing,
)
from visionset.kernel.domain.quality import assemble
from visionset.kernel.domain.review_queue import (
    PlacedCandidate,
    ReviewCandidate,
    ReviewEvidence,
    ReviewQueueParameters,
    ReviewSource,
    build_review_queue,
)
from visionset.kernel.domain.suspect_annotations import (
    SuspectFinding,
    SuspectKind,
    SuspicionThresholds,
    assemble_suspects,
)

_HASH = "0" * 64
_WHEN = datetime(2026, 7, 28, 12, 34, 56, 789012, tzinfo=UTC)

PROJECT = Project(
    id=uuid4(),
    workspace_id=uuid4(),
    name="road-signs",
    description="a sample project",
    created_at=datetime(2026, 7, 1, 8, 0, tzinfo=UTC),
)

PROJECT_PREVIEW = ProjectPreview(asset_id=uuid4(), thumbnail_hash=_HASH)

SCHEMA_VERSION = AnnotationSchema(
    project_id=PROJECT.id,
    version=3,
    classes=(
        LabelClass(
            name="sign",
            # Two, so the round-trip gate exercises a set rather than a list that
            # happens to hold one thing — a projection that dropped every element
            # after the first would pass against a singleton.
            geometries=(GeometryType.BBOX, GeometryType.POLYGON),
            color="#ff0000",
            attributes=(
                Attribute(
                    name="condition",
                    kind="select",
                    required=True,
                    options=("clean", "faded"),
                    default="clean",
                ),
            ),
        ),
    ),
    # Both populated on purpose: a sample carrying ``None`` where a real value
    # belongs lets that half of the projection go unchecked, and ``created_at``
    # is the one field in this model whose two spellings can disagree — the wire
    # writes it as text and the round-trip gate is what catches a drifting format.
    description="added the faded condition",
    created_at=_WHEN,
)

#: A keypoints class with a spec whose skeleton is not in index order, so a projection
#: that sorted or dropped edges has something to lose.
KEYPOINT_SPEC = KeypointSpec(
    names=("left_eye", "right_eye", "nose"),
    skeleton=((2, 0), (0, 1), (1, 2)),
)
KEYPOINT_CLASS = LabelClass(
    name="face", geometries=(GeometryType.KEYPOINTS,), keypoints=KEYPOINT_SPEC
)

#: A spec still being written: a blank name and a dangling edge, both legal in a draft.
DRAFT_KEYPOINT_CLASS = DraftLabelClass(
    name="face",
    geometries=(GeometryType.KEYPOINTS,),
    keypoints=DraftKeypointSpec(names=("left_eye", ""), skeleton=((0, 5),)),
)

TEXT_SPEC = TextSpec(transcription="text", legibility="legible", reading_order="order")
TEXT_CLASS = LabelClass(
    name="word",
    geometries=(GeometryType.OBB,),
    attributes=(
        Attribute(name="text", kind="string"),
        Attribute(name="legible", kind="boolean"),
        Attribute(name="order", kind="number"),
    ),
    text=TEXT_SPEC,
)
DRAFT_TEXT_CLASS = DraftLabelClass(
    name="word",
    geometries=(GeometryType.OBB,),
    text=DraftTextSpec(transcription="", legibility="legible"),
)

#: ``based_on`` and the attribute's ``options``/``default`` are non-null on purpose, for the
#: same reason ``SCHEMA_VERSION``'s fields are both populated: a sample carrying ``None`` in
#: any of those slots would leave that half of the projection unchecked.
SCHEMA_DRAFT = SchemaDraft(
    project_id=PROJECT.id,
    kind=SchemaProvenance.CURATED,
    classes=(
        DraftLabelClass(
            name="sign",
            geometries=(GeometryType.BBOX,),
            color="#ff0000",
            attributes=(
                DraftAttribute(
                    name="condition",
                    kind="select",
                    required=True,
                    options=("clean", "faded"),
                    default="clean",
                ),
            ),
        ),
    ),
    note="still deciding on classes",
    based_on=2,
    revision=4,
    updated_at=_WHEN,
)

DATASET = Dataset(
    id=uuid4(), project_id=PROJECT.id, name="road-signs", description="a sample project"
)

SCHEMA_DIFF = SchemaDiff(
    changes=(
        SchemaChange(
            kind=ChangeKind.ADDITIVE,
            label_class="pedestrian",
            attribute=None,
            detail="class added",
        ),
        SchemaChange(
            kind=ChangeKind.DESTRUCTIVE,
            label_class="sign",
            attribute="condition",
            orphans=OrphanGuard(label_class="sign", attribute="condition"),
            detail="attribute removed",
        ),
    ),
)

#: ``blockers`` is deliberately non-empty, per this module's rule: an empty tuple
#: here would leave the nested ``ClassCount`` projection unchecked, which is the
#: half of the payload a client actually renders.
SCHEMA_CHANGE_PREVIEW = SchemaChangePreview(
    diff=SCHEMA_DIFF,
    blockers=(ClassCount(label_class="sign", annotations=5, assets=2),),
)

SOURCE = Source(
    project_id=PROJECT.id,
    kind=SourceKind.VIDEO,
    locator=str(Path("/workspace/incoming/clip.mp4")),
    # Fully populated, per this module's rule: a ``None`` here would let the
    # display-name half of the wire projections go unchecked.
    display_name="dashcam morning run",
    registered_at=_WHEN,
    capture_params={"lens": "wide"},
    video=VideoProvenance(
        metadata=VideoMetadata(
            width=160, height=120, fps=10.0, duration_seconds=10.0, codec="h264"
        ),
        extraction_fps=5.0,
        # Non-empty, per this module's rule: an empty selection would leave the
        # ranges half of the wire projections unchecked.
        ranges=(
            TimeRange(start_seconds=1.0, end_seconds=3.5),
            TimeRange(start_seconds=6.0, end_seconds=9.0),
        ),
    ),
)

INGEST_FAILURE = IngestFailure(
    name="notes.txt", kind=IngestFailureKind.UNSUPPORTED, reason="not a recognizable image"
)

#: The other kind, so a projection cannot pass by hardcoding one of them.
CORRUPT_FAILURE = IngestFailure(
    name="half-written.png", kind=IngestFailureKind.CORRUPT, reason="the image data ends early"
)

BATCH = Batch(
    project_id=PROJECT.id,
    name="clip-5fps",
    state=BatchState.IN_ANNOTATION,
    schema_version=3,
    asset_ids=[uuid4(), uuid4()],
    # Populated, like every other optional field here: a sample carrying `None`
    # where a value belongs lets the projection of that field go unchecked, which
    # is the whole reason this module holds *fully* populated instances.
    parent_batch_id=uuid4(),
)

SCHEMA_PUBLICATION = SchemaPublication(
    published=SCHEMA_VERSION,
    # Non-empty on purpose, and it has to name a real batch: an empty tuple would
    # let a projection that dropped every element after the first — or dropped the
    # field altogether — pass the round-trip gate that reads this.
    advanced_batches=(BATCH.id,),
)

INGEST_JOB = IngestJob(
    source_id=SOURCE.id,
    state=IngestState.COMPLETED,
    error=None,
    batch_id=BATCH.id,
    batch_name=BATCH.name,
    processed=2,
    total=3,
    failures=(INGEST_FAILURE, CORRUPT_FAILURE),
    group_label="drive-01",
)

ASSET = Asset(
    project_id=PROJECT.id,
    content_hash=_HASH,
    uri=str(Path("/workspace/blobs") / _HASH),
    width=160,
    height=120,
    format=ImageFormat.PNG,
    source_id=SOURCE.id,
    frame_index=4,
    frame_timestamp=0.8,
    thumbnail_hash="1" * 64,
    # Populated, like every other optional field here: a null would let the
    # timestamp's encoding go unchecked, and the two spellings of a moment
    # (`_output.moment` is human, `wire._moment` is parity) are exactly the pair
    # a key-set comparison cannot tell apart.
    ingested_at=datetime(2026, 8, 3, 12, 30, 45, 123456, tzinfo=UTC),
    group_label="drive-01",
)

BLOCKING_ASSET = BlockingAsset(
    asset=ASSET,
    label_classes=("lane", "sign"),
    annotations=3,
    batches=(uuid4(), uuid4()),
)

COUNTS = {
    AssetProgress.UNANNOTATED: 1,
    AssetProgress.PRE_LABELED: 2,
    AssetProgress.ANNOTATED: 3,
    AssetProgress.SKIPPED: 4,
    AssetProgress.REVIEW_PENDING: 5,
    AssetProgress.ACCEPTED: 6,
}

# Settled progress, so ``allowed_actions`` comes out non-empty: an in-progress job
# whose assets are all unannotated declares nothing, and a projection checked only
# against an empty list is a projection nobody checked.
JOB = AnnotationJob(
    task_group_id=uuid4(),
    state=AnnotationJobState.IN_PROGRESS,
    assignee="Dana Reyes",
    progress=dict.fromkeys(BATCH.asset_ids, AssetProgress.ANNOTATED),
)

BBOX = BboxGeometry(x=1.5, y=2.5, width=30.0, height=40.0)
POLYGON = PolygonGeometry(points=[(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)])
# Y-ascending on purpose: it is the one sample a lane exporter can consume, and
# TuSimple refuses a lane whose points are not sorted by ascending Y.
POLYLINE = PolylineGeometry(points=[(2.0, 4.0), (12.0, 40.0), (30.0, 96.0)])
# The same path with per-vertex visibility, one of each state, so a projection
# that dropped the field or reordered it has something to lose.
POLYLINE_WITH_VISIBILITY = POLYLINE.model_copy(
    update={
        "visibility": (
            VertexVisibility.VISIBLE,
            VertexVisibility.OCCLUDED,
            VertexVisibility.UNLABELED,
        )
    }
)
CLASSIFICATION = ClassificationGeometry()
# Metres in the sensor frame, with a point behind the camera: a 3D label has no
# pixel-frame bounds, and a projection that read it as pixels would show it.
POLYLINE_3D = Polyline3DGeometry(
    points=[(-1.75, 1.5, 6.0), (-1.7, 1.5, 18.25), (-1.6, 1.4, -2.0)],
    visibility=(VertexVisibility.VISIBLE, VertexVisibility.VISIBLE, VertexVisibility.OCCLUDED),
)
# A car ahead and to the left, turned off the optical axis, its half-length
# reaching past the near plane so a projection has a corner to cut.
CUBOID_3D = Cuboid3DGeometry(center=(-2.5, 0.75, 2.0), size=(4.5, 1.9, 1.6), yaw=1.2)
# Turned off the axes, so a projection that dropped `angle` draws a different box.
OBB = ObbGeometry(cx=40.0, cy=30.0, width=24.0, height=10.0, angle=0.5)

# The sample asset's 120 by 160 frame: a ring with a hole beside a separate
# square, so a projection that dropped `counts` or swapped `size` loses pixels.
MASK = rasterize_rings(
    [
        [(20.0, 10.0), (60.0, 10.0), (60.0, 50.0), (20.0, 50.0)],
        [(30.0, 20.0), (50.0, 20.0), (50.0, 40.0), (30.0, 40.0)],
        [(100.0, 70.0), (130.0, 70.0), (130.0, 110.0), (100.0, 110.0)],
    ],
    height=120,
    width=160,
)

# Three points matching `KEYPOINT_CLASS`'s spec, two of them at the same pixel and one
# of each visibility state, so a projection that deduplicated, reordered or dropped
# the states has something to lose.
KEYPOINTS = KeypointsGeometry(
    points=[(40.0, 30.0), (40.0, 30.0), (52.5, 61.25)],
    visibility=(VertexVisibility.VISIBLE, VertexVisibility.OCCLUDED, VertexVisibility.UNLABELED),
)

# Every geometry variant gets its own sample rather than one standing for the
# union: they are nine components on the wire, and a projection that dropped
# `points` would still round-trip through the bbox model.
GEOMETRIES = (
    BBOX,
    POLYGON,
    POLYLINE,
    POLYLINE_3D,
    CUBOID_3D,
    CLASSIFICATION,
    OBB,
    MASK,
    KEYPOINTS,
)

ANNOTATION = Annotation(
    asset_id=ASSET.id,
    label_class="sign",
    schema_version=3,
    geometry=BBOX,
    attributes={"condition": "faded"},
    provenance="model",
    model_ref="yolo-v8n@1",
    confidence=0.87,
    job_id=JOB.id,
)

DATASET_STATS = DatasetStats(
    dataset_id=DATASET.id,
    asset_count=2,
    annotated_asset_count=1,
    annotation_count=5,
    sequenced_asset_count=2,
    group_labelled_asset_count=1,
    per_class=(ClassCount(label_class="sign", annotations=5, assets=1),),
)

SPLIT = SplitRecipe(train=0.7, val=0.15, test=0.15, seed=42)

RELEASE = Release(
    dataset_id=uuid4(),
    tag="v1.0",
    manifest_hash=_HASH,
    schema_version=3,
    asset_count=2,
    annotation_count=5,
    split=SPLIT,
    created_at=_WHEN,
    visionset_version="0.0.1.dev0",
)

VERIFICATION = ReleaseVerification(
    release_id=RELEASE.id,
    manifest_hash=_HASH,
    manifest_intact=True,
    checked=2,
    missing=("2" * 64,),
    corrupt=("3" * 64,),
    cache_mismatches=("asset_count",),
)

EXPORT_COMPATIBILITY = ExportCompatibility(
    release_id=RELEASE.id,
    format_name="dummy",
    compatible=False,
    format_is_lossy=True,
    consent_required=True,
    excluded_annotations=3,
    excluded_assets=1,
    degraded_annotations=4,
    degraded_assets=2,
    # One class per `ClassExportStatus`, deliberately: a sample carrying only two
    # of the three would leave the third's projection unchecked by every parity
    # gate that reads this module, which is the same argument the file's own
    # docstring makes about a `None` where a nested model belongs.
    classes=(
        ClassCompatibility(
            label_class="lane",
            geometry=GeometryType.POLYGON,
            status=ClassExportStatus.DEGRADED,
            annotations=4,
            assets=2,
            reason="dummy writes a polygon as its bounding box; the shape is lost",
        ),
        ClassCompatibility(
            label_class="sign",
            geometry=GeometryType.BBOX,
            status=ClassExportStatus.SUPPORTED,
            annotations=2,
            assets=2,
        ),
        ClassCompatibility(
            label_class="weather",
            geometry=GeometryType.CLASSIFICATION_TAG,
            status=ClassExportStatus.DROPPED,
            annotations=3,
            assets=1,
            reason="dummy cannot place a classification_tag and drops it",
        ),
    ),
    untagged_assets=2,
)

#: The same report narrowed by a class selection, so every parity gate sees the
#: optional ``class_selection`` key the unselected report leaves out.
EXPORT_COMPATIBILITY_SELECTED = EXPORT_COMPATIBILITY.model_copy(
    update={
        "class_selection": ClassSelectionAccounting(
            exclude=("person",),
            exported_classes=("lane", "sign", "weather"),
            excluded_classes=(ExcludedClass(name="person", annotations=5, assets=3),),
            removed_annotations=5,
            affected_assets=3,
            removed_tracks=1,
        )
    }
)

EXPORT_RESULT = ExportResult(
    release_id=RELEASE.id,
    format_name="dummy",
    compatibility=EXPORT_COMPATIBILITY,
    directory=Path("/workspace/exports/dummy"),
    file_count=7,
    total_bytes=4096,
)

THUMBNAIL_BACKFILL = ThumbnailBackfill(
    project_id=PROJECT.id,
    filled=(uuid4(),),
    missing=(uuid4(),),
    unreadable=(INGEST_FAILURE,),
)

#: An HTTP connection rather than a local one, deliberately: it is the kind whose
#: per-type parameter is populated *and* whose local parameters are null, so one
#: sample exercises both halves of the projection's nullable fields.
INFERENCE_CONNECTION = InferenceConnection(
    name="remote-detector",
    connection_type=ConnectionType.HTTP,
    model_id="some/model",
    model_revision="abc123",
    endpoint_url="https://example.invalid/predict",
    setup_state=ConnectionSetupState.READY,
)


PREPROCESSING_SPEC = RecipeSpec(
    target="yolo11",
    steps=(
        ResizeStep(strategy=ResizeStrategy.LETTERBOX, width=640, height=640, pad_value=114),
        AugmentStep(op=AugmentOp.HFLIP),
        AugmentStep(op=AugmentOp.BRIGHTNESS_CONTRAST, amount=0.3),
    ),
    variants_per_asset=2,
)

PREPROCESSING_RECIPE = PreprocessingRecipe(
    project_id=PROJECT.id,
    name="yolo-640",
    spec=PREPROCESSING_SPEC,
    created_at=_WHEN,
    updated_at=_WHEN,
)

_PREVIEW_PLAN = sample_plan(PREPROCESSING_SPEC, content_hash=ASSET.content_hash, variant=1)

PREPROCESSING_PREVIEW = PreprocessingPreview(
    asset_id=ASSET.id,
    variant=1,
    width=512,
    height=512,
    annotations=(
        TransformedAnnotation(
            id=f"{ANNOTATION.id}-aug1",
            label_class=ANNOTATION.label_class,
            schema_version=ANNOTATION.schema_version,
            geometry=BBOX,
            attributes=dict(ANNOTATION.attributes),
            provenance=ANNOTATION.provenance,
            model_ref=ANNOTATION.model_ref,
            confidence=ANNOTATION.confidence,
        ),
    ),
    image=b"\x89PNG\r\n\x1a\n" + b"\x00" * 8,
    media_type="image/png",
    original_width=1920,
    original_height=1080,
    frame_index=1188,
    source_name="clip.mp4",
    content_hash=ASSET.content_hash,
    recipe_hash=_PREVIEW_PLAN.recipe_hash,
    plan=_PREVIEW_PLAN,
    export_width=640,
    export_height=640,
    losses=(
        PreviewLoss(
            annotation_id=ANNOTATION.id,
            label_class=ANNOTATION.label_class,
            step="resize",
            dropped=False,
        ),
    ),
)

RECIPE_USAGE = RecipeUsage(
    export_count=2,
    release_id=RELEASE.id,
    release_tag=RELEASE.tag,
    target="ultralytics-yolo11",
    format="yolov8",
)

EXPORT_PREPROCESSING = ExportPreprocessing(
    recipe_name="yolo-640",
    spec=PREPROCESSING_SPEC,
    recipe_hash=_HASH,
    pillow_version="12.0.0",
    mapping=(
        ExportFileMapping(
            file="images/train/" + _HASH + ".jpg",
            source_content_hash=_HASH,
            exported_sha256="2" * 64,
            variant=0,
        ),
        ExportFileMapping(
            file="images/train/" + _HASH + "-aug1.jpg",
            source_content_hash=_HASH,
            exported_sha256="3" * 64,
            variant=1,
        ),
    ),
    plans=(
        ExportPlan(
            content_hash=_HASH,
            variant=1,
            draws=sample_plan(PREPROCESSING_SPEC, content_hash=_HASH, variant=1).draws,
        ),
    ),
    sources=(ExportSource(content_hash=_HASH, asset_ids=(ASSET.id,)),),
    drivers=(
        ExportDriver(
            step_kind="augment",
            name="visionset.preprocessing.pillow.PillowAugmentDriver",
            version="0.2.0",
        ),
        ExportDriver(step_kind="resize", name="third_party.Resize"),
    ),
    steps=(
        ExportStepOutcome(index=0, kind="resize", name="resize", applied=2),
        ExportStepOutcome(
            index=1,
            kind="augment",
            name="hflip",
            version=1,
            applied=1,
            skipped=(ExportStepSkip(reason=StepSkipReason.BASE_IMAGE, images=1),),
        ),
        ExportStepOutcome(
            index=2,
            kind="augment",
            name="brightness_contrast",
            version=1,
            applied=1,
            skipped=(ExportStepSkip(reason=StepSkipReason.BASE_IMAGE, images=1),),
        ),
    ),
)

EXPORT_RESULT_WITH_RECIPE = EXPORT_RESULT.model_copy(
    update={
        "source_file_count": 2,
        "augmented_file_count": 1,
        "source_annotation_count": 5,
        "augmented_annotation_count": 3,
        "preprocessing": EXPORT_PREPROCESSING,
    }
)

#: Every verdict, and an entry about the step as a whole beside a label's entry,
#: so both halves of each nullable leaf are projected.
RECIPE_RESOLUTION = AugmentationResolution(
    entries=(
        StepCompatibility(
            step="resize",
            version=None,
            label_class="sign",
            geometry=GeometryType.BBOX,
            modality="image",
            verdict=Verdict.CONDITIONAL,
            reasons=(ReasonCode.LOSS_REQUIRES_CONSENT,),
            message="resize over class 'sign' (bbox): a fill resize can cut a bbox down.",
            annotations=5,
        ),
        StepCompatibility(
            step="hflip",
            version=1,
            label_class="sign",
            geometry=GeometryType.BBOX,
            modality="image",
            verdict=Verdict.SUPPORTED,
            reasons=(),
            message="hflip over class 'sign' (bbox): supported.",
            annotations=3,
        ),
        StepCompatibility(
            step="hflip",
            version=1,
            label_class=None,
            geometry=None,
            modality=None,
            verdict=Verdict.REFUSED,
            reasons=(ReasonCode.REQUIRES_SPLIT,),
            message="hflip: variants are drawn for the train fold only.",
            annotations=0,
        ),
    )
)

RECIPE_ASSESSMENT = RecipeAssessment(
    release_id=RELEASE.id,
    format_name="dummy",
    target="yolo11",
    resolution=RECIPE_RESOLUTION,
    counts=RecipeCounts(
        source_files=5,
        augmented_files=6,
        train_images=9,
        val_images=1,
        test_images=1,
        dropped_labels=1,
        clipped_labels=2,
    ),
    balance=BalanceReport(
        policy=BalancePolicy.CLASS_TARGET,
        variants=6,
        images=3,
        classes=(
            BalancedClass(label_class="car", before=4, after=10, target=None),
            BalancedClass(label_class="sign", before=2, after=8, target=8),
        ),
    ),
)

RECIPE_ASSESSMENT_REFUSED = RecipeAssessment(
    release_id=RELEASE.id,
    format_name="dummy",
    resolution=RECIPE_RESOLUTION,
    refusal=RecipeRefusal(
        code="AUGMENTATION_REQUIRES_SPLIT", message="the release has no split recipe"
    ),
)


SPLIT_REPORT = SplitReport(
    recipe=SplitRecipe(train=0.7, val=0.15, test=0.15, seed=42, group_by="group_label"),
    assets=10,
    train=SplitFoldReport(
        assets=7, units=3, groups=2, annotations={"car": 4, "sign": 2}, requested=0.7, actual=0.7
    ),
    val=SplitFoldReport(
        assets=2, units=1, groups=1, annotations={"car": 0, "sign": 1}, requested=0.15, actual=0.2
    ),
    test=SplitFoldReport(
        assets=1, units=1, annotations={"car": 1, "sign": 0}, requested=0.15, actual=0.1
    ),
    merged_by_content=2,
    bridged_labels=2,
    unlabelled_assets=1,
    warnings=(
        SplitWarning(code="labels_bridged", message="identical bytes joined 2 group labels"),
        SplitWarning(code="a_code_a_later_build_adds", message="open vocabulary"),
    ),
    balance=SplitBalance(
        classes=(
            SplitClassBalance(
                name="car",
                declared=True,
                train=SplitClassCell(annotations=4, assets=3, prevalence=0.5),
                val=SplitClassCell(annotations=0, assets=0, prevalence=0.0),
                test=SplitClassCell(annotations=1, assets=1, prevalence=1.0),
            ),
            SplitClassBalance(
                name="sign",
                declared=False,
                train=SplitClassCell(annotations=2, assets=2, prevalence=1 / 3),
                val=SplitClassCell(annotations=1, assets=1, prevalence=0.5),
                test=SplitClassCell(annotations=0, assets=0, prevalence=0.0),
            ),
        ),
        train=SplitFoldPopulation(
            assets=7,
            labeled=5,
            negatives=1,
            unreviewed=1,
            eligible=6,
            annotation_imbalance=SplitImbalance(ratio=1.0, present_ratio=1.0),
            asset_imbalance=SplitImbalance(ratio=1.0, present_ratio=1.0),
        ),
        val=SplitFoldPopulation(
            assets=2,
            labeled=1,
            negatives=1,
            unreviewed=0,
            eligible=2,
            annotation_imbalance=SplitImbalance(
                absent=("car",), reason="no declared class has a label in the fold"
            ),
            asset_imbalance=SplitImbalance(
                absent=("car",), reason="no declared class has a label in the fold"
            ),
        ),
        test=SplitFoldPopulation(
            assets=1,
            labeled=1,
            negatives=0,
            unreviewed=0,
            eligible=1,
            annotation_imbalance=SplitImbalance(ratio=1.0, present_ratio=1.0),
            asset_imbalance=SplitImbalance(ratio=1.0, present_ratio=1.0),
        ),
    ),
)


QUALITY_REPORT = assemble(
    scope=QualityScope.TARGET,
    subject_id="4a0e4f9e-8b9b-4a39-bb6f-4d54c7bb1d11",
    format="coco",
    target=None,
    assets=3,
    issues=[
        QualityIssue(
            code="UNREVIEWED_WORK",
            severity=QualitySeverity.BLOCKING,
            scope=QualityScope.DRAFT,
            message="saved work in an open batch",
            remedy="finish the batch",
            count=2,
            evidence=("a", "b"),
            evidence_total=22,
            guard="RELEASE_HAS_UNREVIEWED_WORK",
            consent="allow_unreviewed",
        ),
        QualityIssue(
            code="A_CODE_A_LATER_BUILD_ADDS",
            severity=QualitySeverity.INFO,
            scope=QualityScope.TARGET,
            message="open vocabulary",
            remedy="",
            count=0,
        ),
    ],
    class_counts=(ClassCount(label_class="sign", annotations=2, assets=1),),
)

IMAGE_SIGNAL_REPORT = assemble_signals(
    subject_id="4a0e4f9e-8b9b-4a39-bb6f-4d54c7bb1d11",
    assets=4,
    measured=2,
    unmeasured=UnmeasuredCounts(undecodable=1),
    skipped=1,
    thresholds=ImageSignalThresholds(min_short_edge=100),
    findings=[
        ("a", "IMAGE_TOO_SMALL", 32.0, 100.0),
        ("a", "IMAGE_BLURRY", 2.5, 25.0),
        ("b", "IMAGE_UNMEASURABLE", None, None),
    ],
)

SUSPECT_ANNOTATION_REPORT = assemble_suspects(
    subject_id="4a0e4f9e-8b9b-4a39-bb6f-4d54c7bb1d11",
    annotations=3,
    unreviewed=1,
    unmeasured=0,
    models=["detector@1"],
    predictions=2,
    thresholds=SuspicionThresholds(),
    findings=[
        SuspectFinding(
            kind=SuspectKind.CLASS,
            score=0.9,
            annotation_id=UUID(int=1),
            asset_id=UUID(int=10),
            unit_id=UUID(int=10),
            label_class="car",
            related_id=UUID(int=20),
            related_class="van",
            model="detector@1",
            iou=1.0,
            confidence=0.9,
            reason="Model detector@1 predicts van. A suspicion, not a confirmed error.",
        ),
        SuspectFinding(
            kind=SuspectKind.DUPLICATE,
            score=0.85,
            annotation_id=UUID(int=2),
            asset_id=UUID(int=11),
            unit_id=UUID(int=11),
            label_class="car",
            related_id=UUID(int=3),
            related_class="car",
            model=None,
            iou=0.85,
            confidence=None,
            reason="Another car label overlaps. A suspicion, not a confirmed error.",
        ),
    ],
)

MISSING_ANNOTATION_REPORT = assemble_missing(
    subject_id="4a0e4f9e-8b9b-4a39-bb6f-4d54c7bb1d11",
    reviews=[AssetReview.LABELED, AssetReview.REVIEWED_EMPTY, AssetReview.UNREVIEWED],
    models=["detector@1"],
    predictions=4,
    negatives=1,
    ignored_regions=0,
    thresholds=MissingThresholds(class_confidence={"van": 0.8}),
    units=[
        UnitSuggestions(
            tally=MissingTally(matched=1, on_unreviewed=1),
            suggestions=(
                MissingSuggestion(
                    kind=MissingKind.MISSING,
                    score=0.9,
                    model="detector@1",
                    prediction_id=UUID(int=20),
                    asset_id=UUID(int=10),
                    unit_id=UUID(int=11),
                    label_class="car",
                    bbox=BboxGeometry(x=4.0, y=5.0, width=20.0, height=10.0),
                    confidence=0.9,
                    overlap=0.0,
                    reason="Model detector@1 found a car. A suggestion, not a confirmed omission.",
                ),
                MissingSuggestion(
                    kind=MissingKind.REVIEWED_NEGATIVE,
                    score=0.7,
                    model="detector@1",
                    prediction_id=UUID(int=21),
                    asset_id=UUID(int=12),
                    unit_id=UUID(int=12),
                    label_class="car",
                    bbox=BboxGeometry(x=1.0, y=1.0, width=8.0, height=8.0),
                    confidence=0.7,
                    overlap=0.0,
                    reason="On a frame confirmed empty. A suggestion, not a confirmed omission.",
                ),
            ),
        )
    ],
)

_QUEUED = (
    ReviewCandidate(
        key="suspect/class/detector@1/00000000-0000-0000-0000-00000000001e/x",
        kind="suspect_class",
        unit_id=UUID(int=11),
        annotation_id=UUID(int=30),
        label_class="car",
        model="detector@1",
        disagreement=0.8,
        reason="A suspicion, not a confirmed error.",
    ),
    ReviewCandidate(
        key="own/1",
        kind="custom",
        unit_id=UUID(int=12),
        label_class="van",
        probabilities={"van": 0.6, "car": 0.4},
    ),
    ReviewCandidate(key="own/2", kind="custom", unit_id=UUID(int=12), label_class="van"),
)

REVIEW_QUEUE = build_review_queue(
    subject_id="4a0e4f9e-8b9b-4a39-bb6f-4d54c7bb1d11",
    evidence=ReviewEvidence(
        candidates=_QUEUED,
        reviewed=("own/2",),
        sources=(
            ReviewSource(
                name="suspect_annotations",
                version=1,
                subject_id="4a0e4f9e-8b9b-4a39-bb6f-4d54c7bb1d11",
                count=1,
                listed=1,
                truncated=False,
            ),
        ),
    ),
    parameters=ReviewQueueParameters(size=5, max_per_class=2),
    placed=[
        PlacedCandidate(_QUEUED[0], UUID(int=10), UUID(int=40), "a" * 64),
        PlacedCandidate(_QUEUED[1], UUID(int=12), None, None),
        PlacedCandidate(_QUEUED[2], UUID(int=12), None, None),
    ],
    gone=["missing/detector@1/00000000-0000-0000-0000-000000000015"],
    vectors={},
    embedding_model=EmbeddingModel(model_id="vit-b", revision="b" * 40, preprocessing_hash="p1"),
    vector_reason="no candidate's asset holds a usable current vector",
)

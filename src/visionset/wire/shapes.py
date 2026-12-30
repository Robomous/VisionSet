"""The JSON shape each ``visionset.wire`` projection returns, one TypedDict apiece.

Kept apart from ``wire/__init__.py`` so the names do not collide with the kernel
domain classes it imports. Pydantic derives the JSON Schema an MCP tool publishes
from these, so they carry no docstrings and every one forbids extra keys.
"""

from typing import Any, Generic, Literal, NotRequired, TypeVar

from pydantic import ConfigDict, with_config
from typing_extensions import TypedDict

T = TypeVar("T")

closed = with_config(ConfigDict(extra="forbid"))

AttributeKind = Literal["string", "number", "boolean", "select"]
Provenance = Literal["human", "model", "import"]
AttributeValue = bool | float | str


@closed
class Page(TypedDict, Generic[T]):
    items: list[T]
    total: int


@closed
class Project(TypedDict):
    id: str
    name: str
    description: str | None
    thumbnail_asset_id: str | None
    thumbnail_hash: str | None
    created_at: str | None


@closed
class ReleaseDigest(TypedDict):
    tag: str
    asset_count: int
    published_at: str


@closed
class ProjectDigest(TypedDict):
    asset_count: int
    annotated_asset_count: int
    annotated_fraction: float
    class_count: int
    batch_count: int
    frames_left: int
    frames_in_review: int
    dataset_asset_count: int
    latest_release: ReleaseDigest | None
    last_activity_at: str | None
    stage: str


@closed
class ProjectListItem(TypedDict):
    id: str
    name: str
    description: str | None
    thumbnail_asset_id: str | None
    thumbnail_hash: str | None
    created_at: str | None
    digest: ProjectDigest


@closed
class Dataset(TypedDict):
    id: str
    project_id: str
    name: str
    description: str | None


@closed
class Attribute(TypedDict):
    name: str
    kind: AttributeKind
    required: bool
    options: list[str] | None
    default: AttributeValue | None


@closed
class KeypointSpec(TypedDict):
    names: list[str]
    skeleton: list[list[int]]


@closed
class TextSpec(TypedDict):
    transcription: str
    legibility: str | None
    reading_order: str | None


@closed
class LabelClass(TypedDict):
    name: str
    geometries: list[str]
    color: str | None
    attributes: list[Attribute]
    keypoints: KeypointSpec | None
    text: TextSpec | None


@closed
class SchemaVersion(TypedDict):
    project_id: str
    version: int
    classes: list[LabelClass]
    description: str | None
    created_at: str | None
    provenance: str | None


@closed
class DraftAttribute(TypedDict):
    name: str
    kind: AttributeKind | None
    required: bool
    options: list[str] | None
    default: AttributeValue | None


@closed
class DraftLabelClass(TypedDict):
    name: str
    geometries: list[str]
    color: str | None
    attributes: list[DraftAttribute]
    keypoints: KeypointSpec | None
    text: TextSpec | None


@closed
class SchemaDraft(TypedDict):
    project_id: str
    kind: str
    classes: list[DraftLabelClass]
    note: str | None
    based_on: int | None
    revision: int
    updated_at: str


@closed
class SchemaPublication(TypedDict):
    published: SchemaVersion
    advanced_batches: list[str]


@closed
class SchemaChange(TypedDict):
    kind: str
    label_class: str
    attribute: str | None
    detail: str


@closed
class SchemaDiff(TypedDict):
    is_destructive: bool
    destructive_classes: list[str]
    changes: list[SchemaChange]


@closed
class ClassCount(TypedDict):
    label_class: str
    annotations: int
    assets: int


@closed
class SchemaChangePreview(TypedDict):
    diff: SchemaDiff
    blockers: list[ClassCount]
    is_refused: bool


@closed
class PointCloudBounds(TypedDict):
    minimum: list[float]
    maximum: list[float]


@closed
class PointCloudMetadata(TypedDict):
    format: str
    point_count: int
    bounds: PointCloudBounds
    fields: list[str]


@closed
class Asset(TypedDict):
    id: str
    project_id: str
    modality: str
    content_hash: str
    width: int | None
    height: int | None
    format: str | None
    source_id: str | None
    frame_index: int | None
    frame_timestamp: float | None
    thumbnail_hash: str | None
    ingested_at: str | None
    point_cloud: PointCloudMetadata | None
    group_label: str | None
    has_depth: bool


@closed
class BlockingAsset(TypedDict):
    asset: Asset
    label_classes: list[str]
    annotations: int
    batch_ids: list[str]


@closed
class TimeRange(TypedDict):
    start_seconds: float
    end_seconds: float


@closed
class VideoProvenance(TypedDict):
    width: int
    height: int
    fps: float | None
    duration_seconds: float
    codec: str
    extraction_fps: float | None
    scale_percent: int
    policy_version: int | None
    materializer: str | None
    ranges: list[TimeRange]
    sample_counts: list[int]


@closed
class Source(TypedDict):
    id: str
    project_id: str
    kind: str
    name: str
    registered_at: str
    video: VideoProvenance | None
    frame: str | None


@closed
class CameraIntrinsics(TypedDict):
    fx: float
    fy: float
    cx: float
    cy: float
    skew: float
    width: int
    height: int


@closed
class SensorExtrinsics(TypedDict):
    rotation: list[list[float]]
    translation: list[float]


@closed
class Distortion(TypedDict):
    model: Literal["plumb_bob"]
    k1: float
    k2: float
    p1: float
    p2: float
    k3: float


@closed
class Calibration(TypedDict):
    intrinsics: CameraIntrinsics
    extrinsics: SensorExtrinsics
    distortion: Distortion | None


@closed
class SourceCalibration(TypedDict):
    source_id: str
    calibration: Calibration | None


@closed
class AssetCalibration(TypedDict):
    asset_id: str
    override: Calibration | None
    effective: Calibration | None


@closed
class AssetDepth(TypedDict):
    asset_id: str
    content_hash: str
    width: int
    height: int
    valid_pixel_count: int
    min_depth_m: float | None
    max_depth_m: float | None
    source: str | None
    origin: str
    created_at: str


@closed
class DepthLoss(TypedDict):
    kind: str
    reason: str


@closed
class DepthAttachment(TypedDict):
    depth: AssetDepth
    losses: list[DepthLoss]


@closed
class DepthRemoval(TypedDict):
    asset_id: str
    removed: bool


@closed
class IngestFailure(TypedDict):
    name: str
    kind: str
    reason: str


@closed
class IngestJob(TypedDict):
    id: str
    source_id: str
    state: str
    error: str | None
    batch_id: str | None
    batch_name: str | None
    processed: int
    total: int | None
    failures: list[IngestFailure]
    group_label: str | None


@closed
class IngestOutcome(TypedDict):
    source: Source
    ingest_job_id: str
    state: str
    batch_id: str | None
    batch_name: str | None
    processed: int
    total: int | None
    created: int
    deduplicated: int
    group_label: str | None
    kept_other_label: int
    failed: int
    failures: list[IngestFailure]


@closed
class ItemFailure(TypedDict):
    name: str
    reason: str


@closed
class BackgroundJob(TypedDict):
    id: str
    type: str
    state: str
    processed: int
    total: int | None
    failures: list[ItemFailure]
    error: str | None
    error_code: str | None
    result: dict[str, Any]
    cancel_requested: bool
    attempt: int
    created_at: str
    started_at: str | None
    finished_at: str | None


@closed
class OverlappingSource(TypedDict):
    source_id: str
    name: str
    shared_assets: int


@closed
class SourceOverlap(TypedDict):
    occurrences: int
    distinct_assets: int
    repeated_within_source: int
    already_in_project: int
    shared_assets: int
    shared_fraction: float
    source_count: int
    sources: list[OverlappingSource]
    omitted_sources: int


@closed
class VideoIngest(TypedDict):
    import_id: str
    source_id: str
    batch_id: str | None
    frame_count: int
    materializer: str
    cancelled: bool
    overlap: SourceOverlap | None


@closed
class ObservedLabel(TypedDict):
    annotation_id: str
    track_id: str
    label_class: str


@closed
class WithheldActions(TypedDict):
    code: str
    actions: list[str]


@closed
class BatchAsset(Asset):
    job_id: str | None
    progress: str | None
    allowed_actions: list[str]
    withheld_actions: list[WithheldActions]
    observed: list[ObservedLabel]
    annotation_count: int
    min_confidence: float | None
    model_count: int
    unscored_model_count: int
    classes: list[str]
    model_classes: list[str]
    bulk_confirmed: bool


@closed
class ThumbnailBackfill(TypedDict):
    project_id: str
    examined: int
    filled: list[str]
    missing: list[str]
    unreadable: list[IngestFailure]


@closed
class PreLabelConfirmation(TypedDict):
    job_id: str
    min_confidence: float | None
    confirmed: list[str]
    below_threshold: int
    unscored: int
    not_model_labeled: int


@closed
class ProgressCounts(TypedDict):
    unannotated: int
    pre_labeled: int
    annotated: int
    skipped: int
    review_pending: int
    accepted: int
    total: int


@closed
class ConfidenceSummary(TypedDict):
    known: int
    unknown: int
    minimum: float | None
    maximum: float | None
    mean: float | None


@closed
class ClassStatistics(TypedDict):
    label_class: str
    annotations: int
    geometries: dict[str, int]
    confidence: ConfidenceSummary


@closed
class PreLabelStatistics(TypedDict):
    classes: list[ClassStatistics]


@closed
class PreLabelProjectStatistics(PreLabelStatistics):
    project_id: str


@closed
class PreLabelRun(TypedDict):
    annotation_job_id: str
    job_id: str
    state: str
    assets_processed: int
    assets_total: int | None
    error: str | None
    error_code: str | None
    stopped_early: bool | None
    assets_labeled: int | None
    regions_discarded: int | None
    regions_out_of_bounds: int | None
    annotations_replaced: int | None
    assets_protected: int | None
    owner: str | None
    owner_liveness: str | None


@closed
class ExcludedClass(TypedDict):
    name: str
    reasons: list[str]
    conflicts_with: list[str]


@closed
class ClassGeometry(TypedDict):
    name: str
    geometries: list[str]


@closed
class PreLabelPlan(TypedDict):
    schema_version: int
    asked_classes: list[str]
    produces: list[str]
    excluded_classes: list[ExcludedClass]
    prompt: str
    tasks: list[str]
    class_geometries: list[ClassGeometry]
    schema_pinned: bool


@closed
class Batch(TypedDict):
    id: str
    project_id: str
    name: str
    state: str
    schema_version: int | None
    asset_count: int
    progress: ProgressCounts
    allowed_actions: list[str]
    promoted_asset_count: int
    parent_batch_id: str | None
    pre_label_run: PreLabelRun | None
    modalities: list[str]


@closed
class Job(TypedDict):
    id: str
    batch_id: str
    state: str
    assignee: str | None
    asset_count: int
    allowed_actions: list[str]
    pre_label_run: PreLabelRun | None


@closed
class AssetProgress(TypedDict):
    asset_id: str
    progress: str


@closed
class BboxGeometry(TypedDict):
    type: Literal["bbox"]
    x: float
    y: float
    width: float
    height: float


@closed
class ObbGeometry(TypedDict):
    type: Literal["obb"]
    cx: float
    cy: float
    width: float
    height: float
    angle: float


@closed
class PolygonGeometry(TypedDict):
    type: Literal["polygon"]
    points: list[list[float]]


@closed
class PolylineGeometry(TypedDict):
    type: Literal["polyline"]
    points: list[list[float]]
    visibility: NotRequired[list[Literal[0, 1, 2]]]


@closed
class KeypointsGeometry(TypedDict):
    type: Literal["keypoints"]
    points: list[list[float]]
    visibility: NotRequired[list[Literal[0, 1, 2]]]


@closed
class Polyline3DGeometry(TypedDict):
    type: Literal["polyline_3d"]
    points: list[list[float]]
    visibility: NotRequired[list[Literal[0, 1, 2]]]


@closed
class Cuboid3DGeometry(TypedDict):
    type: Literal["cuboid_3d"]
    center: list[float]
    size: list[float]
    yaw: float


@closed
class MaskGeometry(TypedDict):
    type: Literal["mask"]
    size: list[int]
    counts: str


@closed
class ClassificationGeometry(TypedDict):
    type: Literal["classification_tag"]


Geometry = (
    BboxGeometry
    | ObbGeometry
    | PolygonGeometry
    | PolylineGeometry
    | KeypointsGeometry
    | Polyline3DGeometry
    | Cuboid3DGeometry
    | MaskGeometry
    | ClassificationGeometry
)


@closed
class InferenceComponent(TypedDict):
    role: str
    model_id: str
    model_revision: str
    task: str | None
    prompt: str | None
    runtime: str | None
    parameters: dict[str, bool | int | float | str]


@closed
class OriginComponent(TypedDict):
    connection_id: str
    component: InferenceComponent


@closed
class InferenceProvenance(TypedDict):
    model_id: str
    model_revision: str
    task: str | None
    prompt: str | None
    runtime: str | None
    minimum_confidence: float | None
    components: list[InferenceComponent]


@closed
class Annotation(TypedDict):
    id: str
    asset_id: str
    label_class: str
    schema_version: int
    geometry: Geometry
    attributes: dict[str, Any]
    provenance: Provenance
    model_ref: str | None
    confidence: float | None
    job_id: str | None
    inference: InferenceProvenance | None


@closed
class ProposalOrigin(TypedDict):
    job_id: str
    asset_id: str
    content_hash: str
    schema_version: int
    connection_id: str
    model_id: str
    model_revision: str
    model_ref: str
    prompt: str
    task: str | None
    runtime: str | None
    components: list[OriginComponent]
    minimum_confidence: float | None
    class_minimum_confidence: dict[str, float] | None
    phrases: dict[str, str] | None


@closed
class Proposal(TypedDict):
    id: str
    label_class: str
    label: str | None
    confidence: float
    geometry: Geometry
    task: str | None
    mask_confidence: float | None


@closed
class ProposalSet(TypedDict):
    origin: ProposalOrigin
    proposals: list[Proposal]
    plan: PreLabelPlan
    regions_discarded: int
    regions_out_of_bounds: int
    regions_already_tagged: int
    instances_unsegmented: int
    already_labeled: list[str]


@closed
class PipelineStage(TypedDict):
    id: str
    role: str
    connection_id: str
    model_id: str
    model_revision: str


@closed
class PipelineValidation(TypedDict):
    pipeline_id: str
    prompt: str
    produces: list[str]
    stages: list[PipelineStage]


@closed
class ProposalAcceptance(TypedDict):
    written: list[Annotation]
    already_accepted: int


@closed
class AssociationParameters(TypedDict):
    iou_threshold: float
    max_gap: int
    minimum_track_length: int


@closed
class TrackProposalOrigin(TypedDict):
    job_id: str
    source_id: str
    start: int
    end: int
    schema_version: int
    connection_id: str
    model_id: str
    model_revision: str
    model_ref: str
    prompt: str
    runtime: str | None
    mode: str
    algorithm: str
    parameters: AssociationParameters
    minimum_confidence: float


@closed
class TrackProposalFrame(TypedDict):
    occurrence_id: str
    position: int
    asset_id: str
    content_hash: str
    annotation_id: str
    geometry: Geometry
    confidence: float
    label: str | None


@closed
class TrackProposal(TypedDict):
    id: str
    label_class: str
    frames: list[TrackProposalFrame]


@closed
class TrackProposalSet(TypedDict):
    origin: TrackProposalOrigin
    tracks: list[TrackProposal]
    frames_run: int
    stopped_at: int | None
    stopped_progress: str | None
    detections_discarded: int
    detections_out_of_bounds: int
    detections_unlinked: int


@closed
class TrackProposalRun(TrackProposalSet):
    run_id: str


@closed
class FrameOccurrence(TypedDict):
    id: str
    source_id: str
    position: int
    timestamp: float | None
    asset_id: str


@closed
class TrackObservation(TypedDict):
    occurrence_id: str
    position: int
    timestamp: float | None
    asset_id: str
    annotation_id: str


@closed
class Track(TypedDict):
    id: str
    source_id: str
    label_class: str
    external_id: str | None
    observations: list[TrackObservation]
    geometry_kind: str | None


@closed
class TrackProposalAcceptance(TypedDict):
    tracks: list[Track]
    annotations_written: int
    already_accepted: int


@closed
class TrackStatus(TypedDict):
    track_id: str
    batch_id: str
    progress: ProgressCounts
    outside: int
    settled: bool


@closed
class TrackSplit(TypedDict):
    kept: Track
    created: Track


@closed
class AnnotationsDeleted(TypedDict):
    deleted: int


@closed
class TrackDeletion(TypedDict):
    track_id: str
    annotations_deleted: int


@closed
class BackupSummary(TypedDict):
    path: str
    format_version: int
    visionset_version: str
    created_at: str
    files: int
    bytes: int
    missing: list[str]
    missing_previews: list[str]


@closed
class WorkspaceVerification(TypedDict):
    subject: Literal["backup", "workspace"]
    ok: bool
    format_version: int | None
    files_checked: int
    missing: list[str]
    mismatched: list[str]
    unexpected: list[str]
    database: str


@closed
class RestoreSummary(TypedDict):
    path: str
    format_version: int
    files: int
    bytes: int
    migrates_on_open: bool
    missing: list[str]
    mismatched: list[str]
    missing_previews: list[str]


@closed
class WorkspaceCheck(TypedDict):
    path: str
    outcome: Literal["current", "upgradable", "recoverable", "refused"]
    opens: bool
    format_version: int | None
    latest_format_version: int
    differences: list[str]
    repairs: list[str]
    blockers: list[str]
    refusal: str | None


@closed
class RecoverySummary(TypedDict):
    path: str
    source_format_version: int
    format_version: int
    repairs: list[str]
    files: int
    bytes: int


@closed
class DatasetStats(TypedDict):
    dataset_id: str
    asset_count: int
    annotated_asset_count: int
    annotation_count: int
    sequenced_asset_count: int
    group_labelled_asset_count: int
    classes: list[ClassCount]


@closed
class ProjectStats(TypedDict):
    project_id: str
    asset_count: int
    annotated_asset_count: int
    annotation_count: int
    class_count: int
    annotated_pct: float
    classes: list[ClassCount]
    last_ingest_at: str | None


@closed
class AssetClassCount(TypedDict):
    label_class: str
    annotations: int


@closed
class DatasetAsset(Asset):
    annotation_count: int
    label_classes: list[str]
    class_counts: list[AssetClassCount]
    promoted_at: str | None
    promoted_by_batch_id: str | None
    release_tags: list[str]


@closed
class SplitAssignment(TypedDict):
    train: list[str]
    val: list[str]
    test: list[str]


@closed
class DatasetChange(TypedDict):
    id: str
    dataset_id: str
    operation: str
    subject_ids: list[str]
    actor: str | None
    occurred_at: str


@closed
class DatasetAssetRemoval(TypedDict):
    dataset_id: str
    asset_id: str
    removed: bool


@closed
class SplitRecipe(TypedDict):
    train: float
    val: float
    test: float
    seed: int
    group_by: str | None
    block_size: int | None


@closed
class Release(TypedDict):
    id: str
    dataset_id: str
    tag: str
    manifest_hash: str
    schema_version: int
    asset_count: int
    annotation_count: int
    split: SplitRecipe | None
    unreviewed_asset_count: int
    excluded_estimated_depth_count: int
    created_at: str
    visionset_version: str | None


@closed
class SplitFoldReport(TypedDict):
    assets: int
    units: int
    groups: int
    annotations: dict[str, int]
    requested: float
    actual: float


@closed
class SplitWarning(TypedDict):
    code: str
    message: str


@closed
class SplitClassCell(TypedDict):
    annotations: int
    assets: int
    prevalence: float | None


@closed
class SplitClassBalance(TypedDict):
    name: str
    declared: bool
    train: SplitClassCell
    val: SplitClassCell
    test: SplitClassCell


@closed
class SplitImbalance(TypedDict):
    ratio: float | None
    present_ratio: float | None
    absent: list[str]
    reason: str | None


@closed
class SplitFoldPopulation(TypedDict):
    assets: int
    labeled: int
    negatives: int
    unreviewed: int
    eligible: int
    reason: str | None
    annotation_imbalance: SplitImbalance
    asset_imbalance: SplitImbalance


@closed
class SplitBalance(TypedDict):
    classes: list[SplitClassBalance]
    train: SplitFoldPopulation
    val: SplitFoldPopulation
    test: SplitFoldPopulation


@closed
class SplitReport(TypedDict):
    recipe: SplitRecipe
    assets: int
    train: SplitFoldReport
    val: SplitFoldReport
    test: SplitFoldReport
    merged_by_content: int
    bridged_labels: int
    unlabelled_assets: int
    warnings: list[SplitWarning]
    balance: SplitBalance


@closed
class SplitPreview(TypedDict):
    dataset_id: str
    project_id: str
    schema_version: int
    asset_count: int
    annotation_count: int
    unreviewed_asset_count: int
    report: SplitReport
    evidence_revision: str
    token: str | None
    token_reason: str | None


@closed
class SplitPreviewMember(TypedDict):
    asset_id: str
    fold: str | None
    annotation_id: str | None
    label_class: str | None
    occurrence_id: str | None
    source_id: str | None
    position: int | None


@closed
class SplitPreviewMemberPage(TypedDict):
    unit: str
    items: list[SplitPreviewMember]
    total: int


@closed
class Token(TypedDict):
    name: str
    created_at: str
    revoked_at: str | None


@closed
class ReleaseVerification(TypedDict):
    release_id: str
    manifest_hash: str
    manifest_intact: bool
    ok: bool
    checked: int
    missing: list[str]
    corrupt: list[str]
    cache_mismatches: list[str]


@closed
class QualityIssue(TypedDict):
    code: str
    severity: str
    scope: str
    message: str
    remedy: str
    count: int
    evidence: list[str]
    evidence_total: int
    truncated: bool
    enforced: bool
    guard: str | None
    consent: str | None


@closed
class QualityCounts(TypedDict):
    blocking: int
    warning: int
    info: int


@closed
class QualityLimits(TypedDict):
    evidence_per_issue: int


@closed
class QualityReport(TypedDict):
    version: int
    scope: str
    subject_id: str
    format: str | None
    target: str | None
    assets: int
    issues: list[QualityIssue]
    counts: QualityCounts
    class_counts: list[ClassCount]
    truncated: bool
    limits: QualityLimits


@closed
class ImageSignalEvidence(TypedDict):
    asset_id: str
    measured: float | None
    threshold: float | None


@closed
class ImageSignal(TypedDict):
    code: str
    severity: str
    message: str
    remedy: str
    count: int
    evidence: list[ImageSignalEvidence]
    truncated: bool


@closed
class ImageSignalThresholds(TypedDict):
    min_short_edge: int
    max_aspect_ratio: float
    min_sharpness: float
    min_brightness: float
    max_brightness: float
    max_clipped_fraction: float
    min_contrast: float


@closed
class UnmeasuredCounts(TypedDict):
    missing_media: int
    unsupported_bit_depth: int
    undecodable: int


@closed
class ImageMeasurementRun(TypedDict):
    dataset_id: str
    revision: str
    images: int
    reused: int
    measured: int
    unmeasured: UnmeasuredCounts
    remaining: int
    stopped_early: bool


@closed
class ImageMeasurementStatus(TypedDict):
    dataset_id: str
    revision: str
    version: int
    images: int
    measured: int
    missing_media: int
    unsupported_bit_depth: int
    unmeasured: int
    job: BackgroundJob | None


@closed
class ImageSignalReport(TypedDict):
    version: int
    subject_id: str
    assets: int
    measured: int
    unmeasured: UnmeasuredCounts
    skipped: int
    flagged: int
    thresholds: ImageSignalThresholds
    signals: list[ImageSignal]
    truncated: bool
    limits: QualityLimits


@closed
class SuspectFinding(TypedDict):
    kind: str
    score: float
    annotation_id: str
    asset_id: str
    unit_id: str
    label_class: str
    related_id: str
    related_class: str
    model: str | None
    iou: float
    confidence: float | None
    reason: str


@closed
class SuspicionThresholds(TypedDict):
    min_confidence: float
    match_iou: float
    geometry_iou: float
    duplicate_iou: float


@closed
class SuspectAnnotationReport(TypedDict):
    version: int
    subject_id: str
    annotations: int
    unreviewed: int
    unmeasured: int
    models: list[str]
    predictions: int
    thresholds: SuspicionThresholds
    count: int
    class_count: int
    geometry_count: int
    duplicate_count: int
    flagged: int
    findings: list[SuspectFinding]
    truncated: bool
    limits: QualityLimits


@closed
class MissingSuggestion(TypedDict):
    kind: str
    score: float
    model: str
    prediction_id: str
    asset_id: str
    unit_id: str
    label_class: str
    bbox: BboxGeometry
    confidence: float
    overlap: float
    reason: str


@closed
class MissingThresholds(TypedDict):
    min_confidence: float
    class_confidence: dict[str, float]
    match_iou: float
    duplicate_iou: float
    region_cover: float
    min_area: float


@closed
class MissingTally(TypedDict):
    below_confidence: int
    rejected_geometry: int
    suppressed: int
    on_unreviewed: int
    matched: int
    class_mismatch: int
    ignored: int


@closed
class MissingAnnotationReport(TypedDict):
    version: int
    subject_id: str
    labeled_assets: int
    reviewed_empty_assets: int
    unreviewed_assets: int
    models: list[str]
    predictions: int
    negatives: int
    ignored_regions: int
    thresholds: MissingThresholds
    tally: MissingTally
    count: int
    missing_count: int
    negative_count: int
    suggestions: list[MissingSuggestion]
    truncated: bool
    limits: QualityLimits


@closed
class ExportFormat(TypedDict):
    name: str
    lossy: bool
    geometries: list[str]
    degraded_geometries: list[str]
    modalities: list[str]
    targets: list[str]
    depth: str | None


@closed
class FormatEvidence(TypedDict):
    kind: str
    test: str
    gate: str
    reader: str | None
    external: bool | None
    requires: str | None


@closed
class FormatMatrixRow(TypedDict):
    format: str
    direction: str
    availability: str
    aliases: list[str]
    task: str | None
    dialects: list[str]
    geometries: list[str]
    degraded_geometries: list[str]
    unsupported_geometries: list[str]
    modalities: list[str]
    targets: list[str]
    lossy: bool | None
    status: str
    evidence: list[FormatEvidence]
    notes: str | None
    depth: str | None


@closed
class FormatMatrix(TypedDict):
    descriptor_version: int
    items: list[FormatMatrixRow]
    total: int


@closed
class RuntimeDecision(TypedDict):
    supported: bool
    code: str | None
    reason: str | None


@closed
class RuntimeReason(TypedDict):
    code: str
    message: str


@closed
class Device(TypedDict):
    id: str
    kind: str
    index: int | None
    name: str | None
    memory_bytes: int | None
    uuid: str | None


@closed
class DeviceProbe(TypedDict):
    status: str
    cuda_visible_devices: str | None
    devices: list[Device]


@closed
class RuntimeProfile(TypedDict):
    tier: str
    platform: str
    architecture: str
    platform_label: str
    python: str
    implementation: str
    versions: dict[str, str | None]
    devices: list[str] | None
    device_probe: DeviceProbe
    reasons: list[RuntimeReason]


@closed
class Admission(TypedDict):
    state: str
    reason: str | None


@closed
class WeightsCache(TypedDict):
    status: str
    files_expected: int | None
    files_missing: int
    files_damaged: int
    bytes_cached: int
    bytes_total: int | None


@closed
class CuratedModel(TypedDict):
    provider_id: str
    model_id: str
    model_revision: str
    family: str
    capability: str
    hint: str | None
    access_note: str | None
    access_url: str | None
    runtime: RuntimeDecision
    admission: Admission
    weights_cache: WeightsCache | None
    bytes_needed: int | None


@closed
class Offer(TypedDict):
    task: str
    prompt: str
    produces: list[str]
    modality: str


@closed
class Provider(TypedDict):
    provider_id: str
    families: dict[str, str]
    runtime: dict[str, RuntimeDecision]
    offers: dict[str, list[Offer]]
    curated: list[CuratedModel]


@closed
class ProviderListing(TypedDict):
    items: list[Provider]
    total: int
    runtime: RuntimeProfile


@closed
class PreprocessingHints(TypedDict):
    recommended_size: list[int] | None
    recommended_strategy: str | None
    trainer_resizes: bool
    augmentation_common: bool


@closed
class ExportTarget(TypedDict):
    name: str
    label: str
    family: str
    format: str
    tasks: list[str]
    geometries: list[str]
    hints: PreprocessingHints
    depth: bool


@closed
class ClassCompatibility(TypedDict):
    label_class: str
    geometry: str
    status: str
    annotations: int
    assets: int
    reason: str | None
    cropped_by: str | None
    augmented_by: str | None


@closed
class ModalityCompatibility(TypedDict):
    modality: str
    assets: int
    annotations: int
    reason: str


@closed
class DeselectedClass(TypedDict):
    name: str
    annotations: int
    assets: int


@closed
class ClassSelection(TypedDict):
    include: list[str]
    exclude: list[str]
    exported_classes: list[str]
    excluded_classes: list[DeselectedClass]
    removed_annotations: int
    affected_assets: int
    removed_tracks: int


@closed
class ExportCompatibility(TypedDict):
    release_id: str
    format: str
    target: str | None
    compatible: bool
    format_is_lossy: bool
    consent_required: bool
    refusal: str | None
    excluded_annotations: int
    excluded_assets: int
    degraded_annotations: int
    degraded_assets: int
    classes: list[ClassCompatibility]
    dropped_modalities: list[ModalityCompatibility]
    untagged_assets: int
    uncarried: list[str]
    format_notes: list[str]
    class_selection: NotRequired[ClassSelection]


@closed
class ResizeStep(TypedDict):
    kind: Literal["resize"]
    strategy: str
    width: int
    height: int
    pad_value: int


@closed
class AugmentStep(TypedDict):
    kind: Literal["augment"]
    op: str
    amount: float
    version: int
    params: dict[str, bool | int | float]


RecipeStep = ResizeStep | AugmentStep


@closed
class ClassBalance(TypedDict):
    policy: str
    targets: dict[str, int]
    max_variants: int | None


@closed
class RecipeSpec(TypedDict):
    target: str | None
    steps: list[RecipeStep]
    variants_per_asset: int
    balance: ClassBalance | None


@closed
class BalancedClass(TypedDict):
    label_class: str
    before: int
    after: int
    target: int | None


@closed
class BalanceReport(TypedDict):
    policy: str
    variants: int
    images: int
    classes: list[BalancedClass]


@closed
class RecipePreset(TypedDict):
    name: str
    title: str
    description: str
    tasks: list[str]
    kinds: list[str]
    spec: RecipeSpec


@closed
class AugmentParameter(TypedDict):
    name: str
    kind: str
    default: bool | int | float
    minimum: int | float | None
    maximum: int | float | None
    exclusive_minimum: bool
    inert: bool
    description: str


@closed
class AugmentOperation(TypedDict):
    op: str
    version: int
    family: str
    parameters: list[AugmentParameter]
    modalities: list[str]
    geometries: list[str]
    tasks: list[str]
    semantics: str
    loss: str
    depth: str
    drivers: list[str]
    preview: bool
    reads_labels: bool
    reads_donors: bool


@closed
class StepCompatibility(TypedDict):
    step: str
    version: int | None
    label_class: str | None
    geometry: str | None
    modality: str | None
    verdict: str
    reasons: list[str]
    message: str
    annotations: int


@closed
class RecipeCounts(TypedDict):
    source_files: int
    augmented_files: int
    train_images: int | None
    val_images: int | None
    test_images: int | None
    dropped_labels: int
    clipped_labels: int
    augment_dropped_labels: int
    augment_clipped_labels: int
    estimated_bytes: int | None


@closed
class RecipeRefusal(TypedDict):
    code: str
    message: str


@closed
class RecipeDepth(TypedDict):
    maps: int
    written: bool
    resampled_by: list[str]
    dropped_by: list[str]


@closed
class RecipeAssessment(TypedDict):
    release_id: str
    format: str
    target: str | None
    resolution: list[StepCompatibility]
    counts: RecipeCounts | None
    refusal: RecipeRefusal | None
    balance: BalanceReport | None
    depth: RecipeDepth | None


@closed
class RecipeUsage(TypedDict):
    export_count: int
    release_id: str
    release_tag: str
    target: str | None
    format: str


@closed
class PreprocessingRecipe(TypedDict):
    id: str
    project_id: str
    name: str
    spec: RecipeSpec
    created_at: str
    updated_at: str
    used_by: RecipeUsage | None


@closed
class TransformedAnnotation(TypedDict):
    id: str
    label_class: str
    schema_version: int
    geometry: Geometry
    attributes: dict[str, Any]
    provenance: Provenance
    model_ref: str | None
    confidence: float | None


@closed
class SampledDraw(TypedDict):
    op: str
    version: int
    values: dict[str, bool | int | float | str]


@closed
class PreviewLoss(TypedDict):
    annotation_id: str
    label_class: str
    step: str
    dropped: bool


@closed
class PreprocessingPreview(TypedDict):
    asset_id: str
    variant: int
    width: int | None
    height: int | None
    original_width: int | None
    original_height: int | None
    frame_index: int | None
    source_name: str | None
    annotations: list[TransformedAnnotation]
    image_base64: str
    media_type: str
    content_hash: str
    recipe_hash: str
    showcase: bool
    draws: list[SampledDraw]
    export_width: int | None
    export_height: int | None
    downsampled: bool
    losses: list[PreviewLoss]


@closed
class ExportFileMapping(TypedDict):
    file: str
    source_content_hash: str
    exported_sha256: str
    variant: int | None
    objects: str | None
    mosaic: str | None


@closed
class ExportSource(TypedDict):
    content_hash: str
    asset_ids: list[str]
    variants: int | None


@closed
class ExportDriver(TypedDict):
    step_kind: str
    name: str
    version: str | None


@closed
class ExportStepSkip(TypedDict):
    reason: str
    images: int


@closed
class ExportStepOutcome(TypedDict):
    index: int
    kind: str
    name: str
    version: int | None
    applied: int
    skipped: list[ExportStepSkip]


@closed
class ExportPreprocessing(TypedDict):
    recipe_name: str | None
    spec: RecipeSpec
    recipe_hash: str
    pillow_version: str
    mapping: list[ExportFileMapping]
    dropped_annotations: int
    clipped_annotations: int
    augment_dropped_annotations: int
    augment_clipped_annotations: int
    plan_count: int
    sources: list[ExportSource]
    drivers: list[ExportDriver]
    steps: list[ExportStepOutcome]
    balance: BalanceReport | None


@closed
class ReplayedPlan(TypedDict):
    content_hash: str
    variant: int
    objects: str | None
    mosaic: str | None
    draws: list[SampledDraw]


@closed
class PlanMismatch(TypedDict):
    content_hash: str
    variant: int
    recorded: ReplayedPlan
    replayed: ReplayedPlan | None


@closed
class PlanKey(TypedDict):
    content_hash: str
    variant: int
    objects: str | None
    mosaic: str | None


@closed
class EnvironmentDifference(TypedDict):
    subject: str
    recorded: str | None
    current: str | None


@closed
class ExportReplay(TypedDict):
    outcome: str
    recipe_hash_matches: bool
    plans_checked: int
    mismatches: list[PlanMismatch]
    missing_plans: list[PlanKey]
    unexpected_plans: list[PlanKey]
    duplicate_plans: list[PlanKey]
    environment: list[EnvironmentDifference]


@closed
class ExportResult(TypedDict):
    release_id: str
    format: str
    target: str | None
    directory: str
    file_count: int
    total_bytes: int
    source_file_count: int
    augmented_file_count: int
    source_annotation_count: int
    augmented_annotation_count: int
    compatibility: ExportCompatibility
    preprocessing: ExportPreprocessing | None


@closed
class ImportLoss(TypedDict):
    kind: str
    subject: str
    count: int
    reason: str


@closed
class ImportedClass(TypedDict):
    name: str
    geometries: list[str]
    attributes: list[Attribute]


@closed
class ImportPlan(TypedDict):
    project_id: str
    format: str
    classes: list[ImportedClass]
    source_images: int
    images: int
    source_scans: int
    scans: int
    frame: str | None
    labels: int
    missing_images: list[str]
    missing_scans: list[str]
    losses: list[ImportLoss]
    loss_kinds: list[str]
    conflicts: list[str]
    creates_schema: bool
    new_assets: int
    new_annotations: int
    annotations_already_present: int
    sequences: int
    tracks: int
    depth_maps: int
    depth_conversions: list[DepthLoss]


@closed
class ImportRun(TypedDict):
    project_id: str
    format: str
    batch_id: str | None
    schema_version: int | None
    asset_count: int
    created_asset_count: int
    annotations_written: int
    annotations_already_present: int
    losses: list[ImportLoss]
    source_ids: list[str]
    tracks_written: int
    depth_maps_attached: int
    depth_conversions: list[DepthLoss]


@closed
class WeightDownload(TypedDict):
    job_id: str
    state: str
    bytes_done: int
    bytes_total: int | None
    error: str | None
    error_code: str | None


@closed
class IntegrityCheck(TypedDict):
    job_id: str
    state: str
    files_read: int
    files_total: int | None
    error: str | None
    error_code: str | None


@closed
class Connection(TypedDict):
    id: str
    name: str
    connection_type: str
    model_id: str
    model_revision: str
    device: str | None
    precision: str | None
    endpoint_url: str | None
    setup_state: str
    provider_id: str | None
    credential_env: str | None
    origin: str
    allowed_actions: list[str]
    capabilities: list[str]
    produces: list[str]
    offers: list[Offer]
    download: WeightDownload | None
    integrity_check: IntegrityCheck | None
    weights_cache: WeightsCache | None
    created_at: str
    updated_at: str


@closed
class DownloadSize(TypedDict):
    model_id: str
    model_revision: str
    total_bytes: int | None
    file_count: int
    cached_bytes: int
    needed_bytes: int


@closed
class TrackingServer(TypedDict):
    scheme: str
    host: str | None
    port: int | None


@closed
class TrackingStatus(TypedDict):
    enabled: bool
    experiment: str | None
    server: TrackingServer | None
    auth: str | None
    ca_bundle_configured: bool
    client_certificate_configured: bool
    client_installed: bool
    problem: str | None


@closed
class ExecutorVariable(TypedDict):
    name: str
    value: int | float | None
    default: int | float


@closed
class ExecutorStatus(TypedDict):
    variables: list[ExecutorVariable]
    problem: str | None


@closed
class InitializedWorkspace(TypedDict):
    path: str
    name: str


@closed
class WorkspaceSettings(TypedDict):
    version: str
    tracking: TrackingStatus
    executor: ExecutorStatus


@closed
class EmbeddingModelIdentity(TypedDict):
    model_id: str
    revision: str
    preprocessing_hash: str


@closed
class ReviewWeights(TypedDict):
    uncertainty: float
    diversity: float
    coverage: float


@closed
class ReviewQueueParameters(TypedDict):
    size: int
    weights: ReviewWeights
    seed: int
    uncertainty: str
    max_per_class: int | None
    max_per_sequence: int | None


@closed
class ReviewSource(TypedDict):
    name: str
    version: int
    subject_id: str
    count: int
    listed: int
    truncated: bool


@closed
class ReviewComponents(TypedDict):
    uncertainty: float
    diversity: float
    coverage: float


@closed
class ReviewItem(TypedDict):
    rank: int
    key: str
    kind: str
    unit_id: str
    asset_id: str
    annotation_id: str | None
    annotation_revision: str | None
    sequence_id: str | None
    label_class: str
    model: str | None
    score: float
    components: ReviewComponents
    uncertainty: float
    uncertainty_source: str
    distance: float | None
    distance_basis: str | None
    adds_class: bool
    adds_group: bool
    tied: bool
    reopened: bool
    reason: str
    evidence: str | None


@closed
class ReviewQueue(TypedDict):
    version: int
    subject_id: str
    parameters: ReviewQueueParameters
    note: str
    workspace_revision: str
    evidence_revision: str
    sources: list[ReviewSource]
    embedding_model: EmbeddingModelIdentity | None
    vectors: int
    vector_reason: str | None
    candidates: int
    gone: int
    reviewed_excluded: int
    eligible: int
    reopened: int
    queued: int
    remaining: int
    held_by_quota: int
    ties: int
    uncertainty_sources: dict[str, int]
    items: list[ReviewItem]


@closed
class EmbeddingOutcomeRow(TypedDict):
    kind: str
    asset_id: str
    annotation_id: str | None
    occurrence_id: str | None
    key: str | None
    status: str
    reason: str | None


@closed
class EmbeddingRun(TypedDict):
    model: EmbeddingModelIdentity
    computed: int
    reused: int
    excluded: int
    outcomes: list[EmbeddingOutcomeRow]


@closed
class EmbeddingRow(TypedDict):
    key: str
    kind: str
    asset_id: str
    annotation_id: str | None
    occurrence_id: str | None
    model_id: str
    revision: str
    preprocessing_hash: str
    dimension: int
    content_hash: str
    created_at: str
    current: bool


@closed
class EmbeddingList(TypedDict):
    model: EmbeddingModelIdentity
    items: list[EmbeddingRow]


@closed
class RegionExtractionRule(TypedDict):
    context_margin: float
    min_side: int
    square: bool
    mask_outside: bool


@closed
class EmbeddingProvenanceRow(TypedDict):
    model_id: str
    revision: str
    preprocessing_hash: str
    vectors: int


@closed
class StaleEmbeddingRow(TypedDict):
    key: str
    asset_id: str
    annotation_id: str | None
    occurrence_id: str | None
    kind: str
    reason: str


@closed
class OutlierParameters(TypedDict):
    method: str
    k: int
    max_lof: float
    max_knn_distance: float


@closed
class EmbeddingOutlierRow(TypedDict):
    asset_id: str
    annotation_id: str | None
    occurrence_id: str | None
    key: str
    severity: str
    score: float
    knn_distance: float
    lof: float
    reason: str


@closed
class EmbeddingOutlierReport(TypedDict):
    version: int
    evidence_version: int
    subject_id: str
    model: EmbeddingModelIdentity
    kind: str
    extraction: RegionExtractionRule
    parameters: OutlierParameters
    status: str
    reason: str | None
    current: int
    stale: int
    unusable: int
    compared: int
    digest: str
    flagged: int
    outliers: list[EmbeddingOutlierRow]
    truncated: bool
    limits: QualityLimits


@closed
class RepresentativenessParameters(TypedDict):
    k: int
    clusters: int | None
    min_group_size: int
    coverage_radius: float
    seed: int
    group_by: str


@closed
class RepresentativenessSubject(TypedDict):
    asset_id: str
    annotation_id: str | None
    occurrence_id: str | None
    key: str
    severity: str
    uniqueness: float
    representativeness: float
    cluster: int
    reason: str


@closed
class RepresentativenessCluster(TypedDict):
    id: int
    size: int
    share: float
    medoid: RepresentativenessSubject
    mean_distance: float


@closed
class RepresentativenessGroup(TypedDict):
    label: str | None
    status: str
    reason: str | None
    compared: int
    missing: int
    coverage: float | None
    clusters: list[RepresentativenessCluster]
    most_unique: list[RepresentativenessSubject]
    least_represented: list[RepresentativenessSubject]
    truncated: bool


@closed
class EmbeddingRepresentativenessReport(TypedDict):
    version: int
    evidence_version: int
    subject_id: str
    model: EmbeddingModelIdentity
    kind: str
    extraction: RegionExtractionRule
    parameters: RepresentativenessParameters
    status: str
    reason: str | None
    current: int
    stale: int
    unusable: int
    compared: int
    missing: int
    digest: str
    groups_total: int
    groups: list[RepresentativenessGroup]
    truncated: bool
    limits: QualityLimits


@closed
class SubsetParameters(TypedDict):
    budget: int
    method: str
    seed: int
    min_per_class: int | None
    max_per_class: int | None


@closed
class SubsetPick(TypedDict):
    asset_id: str
    annotation_id: str | None
    occurrence_id: str | None
    key: str
    label_class: str | None
    rank: int
    distance: float | None
    reason: str


@closed
class SubsetClass(TypedDict):
    label: str
    members: int
    selected: int
    short: bool


@closed
class SubsetQuality(TypedDict):
    name: str
    coverage_radius: float
    mean_distance: float
    classes_present: int
    classes_selected: int
    redundancy: float


@closed
class EmbeddingSubsetReport(TypedDict):
    version: int
    evidence_version: int
    subject_id: str
    model: EmbeddingModelIdentity
    kind: str
    extraction: RegionExtractionRule
    parameters: SubsetParameters
    preview: bool
    note: str
    status: str
    reason: str | None
    current: int
    stale: int
    unusable: int
    compared: int
    missing: int
    digest: str
    selected: int
    picks: list[SubsetPick]
    classes: list[SubsetClass]
    quality: SubsetQuality | None
    baselines: list[SubsetQuality]


@closed
class SimilarityScope(TypedDict):
    kind: str
    id: str


@closed
class AnalyticsRefreshRun(TypedDict):
    dataset_id: str
    revision: str
    answers: int
    reused: int
    computed: int
    too_large: int
    stopped_early: bool


@closed
class AnalyticsRefreshStatus(TypedDict):
    dataset_id: str
    answers: int
    kept: int
    current: bool
    computed_at: str | None
    job: BackgroundJob | None


@closed
class VectorComparisonRun(TypedDict):
    scope: SimilarityScope
    revision: str
    vectors: int
    stale: int
    missing: int
    pairs: int
    reused: bool
    stopped_early: bool


@closed
class VectorComparisonStatus(TypedDict):
    scope: SimilarityScope
    model: EmbeddingModelIdentity
    revision: str
    vectors: int
    stale: int
    missing: int
    max_vectors: int
    compared: bool
    job: BackgroundJob | None


@closed
class SimilarityHitRow(TypedDict):
    key: str
    asset_id: str
    annotation_id: str | None
    occurrence_id: str | None
    score: float


@closed
class TextQueryEcho(TypedDict):
    text: str
    model: EmbeddingModelIdentity
    language: str
    limits: str


@closed
class SimilaritySearch(TypedDict):
    identity: str
    version: int
    metric: str
    score: str
    model: EmbeddingModelIdentity
    extraction: RegionExtractionRule | None
    subject_kind: str
    text: TextQueryEcho | None
    scope: SimilarityScope
    evidence_revision: str
    size: int
    considered: int
    hits: list[SimilarityHitRow]
    next_cursor: str | None


class ProjectionParameters(TypedDict):
    method: str
    limit: int
    k: int
    seed: int
    min_per_class: int | None


@closed
class ProjectionPoint(TypedDict):
    asset_id: str
    annotation_id: str | None
    occurrence_id: str | None
    key: str
    label_class: str | None
    x: float
    y: float


@closed
class ProjectionClass(TypedDict):
    label: str
    members: int
    projected: int


@closed
class ProjectionQuality(TypedDict):
    k: int
    trustworthiness: float
    explained_variance_ratio: list[float]
    converged: bool


@closed
class ProjectionRuntime(TypedDict):
    visionset: str
    python: str
    algorithm: str


@closed
class EmbeddingProjectionReport(TypedDict):
    version: int
    evidence_version: int
    subject_id: str
    model: EmbeddingModelIdentity
    kind: str
    extraction: RegionExtractionRule
    parameters: ProjectionParameters
    read_only: bool
    note: str
    status: str
    reason: str | None
    current: int
    sampled: int
    stale: int
    unusable: int
    compared: int
    missing: int
    digest: str
    guaranteed_classes: int | None
    runtime: ProjectionRuntime
    points: list[ProjectionPoint]
    classes: list[ProjectionClass]
    quality: ProjectionQuality | None


@closed
class NearDuplicateSubjectRow(TypedDict):
    key: str
    asset_id: str
    annotation_id: str | None
    occurrence_id: str | None


@closed
class NearDuplicatePairRow(TypedDict):
    left: NearDuplicateSubjectRow
    right: NearDuplicateSubjectRow
    score: float


@closed
class NearDuplicateGroupRow(TypedDict):
    members: list[NearDuplicateSubjectRow]
    pairs: list[NearDuplicatePairRow]
    min_score: float
    max_score: float
    chained: bool


@closed
class ExactDuplicateGroupRow(TypedDict):
    content_hash: str
    asset_ids: list[str]


@closed
class NearDuplicates(TypedDict):
    version: int
    identity: str
    index_version: int
    metric: str
    score: str
    model: EmbeddingModelIdentity
    extraction: RegionExtractionRule | None
    subject_kind: str
    scope: SimilarityScope
    evidence_revision: str
    threshold: float
    candidates: int
    vectors: int
    unembedded: int
    saturated: int
    exact: list[ExactDuplicateGroupRow]
    exact_total: int
    groups: list[NearDuplicateGroupRow]
    groups_total: int
    bridges: list[NearDuplicatePairRow]
    bridges_total: int
    truncated: bool


@closed
class SplitLeakageSubjectRow(TypedDict):
    asset_id: str
    fold: str
    content_hash: str


@closed
class SplitLeakageSequenceRow(TypedDict):
    source_id: str
    left_position: int
    right_position: int


@closed
class SplitLeakageFindingRow(TypedDict):
    split_pair: list[str]
    left: SplitLeakageSubjectRow
    right: SplitLeakageSubjectRow
    evidence: list[str]
    similarity: float | None
    sequence: SplitLeakageSequenceRow | None
    group_label: str | None


@closed
class SplitLeakage(TypedDict):
    version: int
    scope: SimilarityScope
    assets: int
    threshold: float
    candidates: int
    evidence: list[str]
    near_duplicate_status: str
    shared_sequence_status: str
    unplaced: int
    model: EmbeddingModelIdentity | None
    identity: str | None
    vectors: int
    unembedded: int
    saturated: int
    findings: list[SplitLeakageFindingRow]
    findings_total: int
    exact_identity_total: int
    shared_sequence_total: int
    near_duplicate_total: int
    truncated: bool


@closed
class EmbeddingEvidence(TypedDict):
    version: int
    subject_id: str
    model: EmbeddingModelIdentity
    extraction: RegionExtractionRule
    assets: int
    assets_current: int
    assets_stale_only: int
    assets_without: int
    regions_eligible: int
    regions_current: int
    vectors_stored: int
    vectors_stale: int
    provenance: list[EmbeddingProvenanceRow]
    stale: list[StaleEmbeddingRow]
    stale_total: int
    truncated: bool

"""``visionset.wire`` and the REST API publish the same shape for the same concept.

``visionset.wire`` is what ``--json`` prints and what an MCP tool returns; the
server publishes the same concepts as pydantic models, because ``openapi.json``
is generated from them and a dict cannot generate a schema. Two spellings, and
nothing inside ``src/`` can enforce the agreement — import-linter's independence
contract keeps the surfaces siblings. A test can: ``tests/`` is outside the
``visionset`` package, so this module imports both ``visionset.wire`` and
``visionset.server.models`` (with ``inference_models``) and asserts, per pair:

1. the projection's keys are exactly the wire model's fields;
2. the wire model *validates* the projection — which catches encoding drift a
   key-set comparison cannot see, chiefly a timestamp in the wrong format or a
   UUID handed over as an object;
3. the projection is JSON-serializable with no ``default=``, so a leaf somebody
   forgot to encode is a ``TypeError`` here rather than a silent ``str()``.

Some projections are deliberately ungated, and named at the bottom: a surface
defines those shapes first, because no route publishes them.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Any
from uuid import uuid4

import pytest
from pydantic import BaseModel, TypeAdapter
from tests.fixtures.calibration import calibration
from tests.fixtures.samples import (
    ANNOTATION,
    ASSET,
    BATCH,
    BBOX,
    BLOCKING_ASSET,
    CLASSIFICATION,
    CORRUPT_FAILURE,
    COUNTS,
    DATASET,
    DATASET_STATS,
    DRAFT_KEYPOINT_CLASS,
    DRAFT_TEXT_CLASS,
    EXPORT_COMPATIBILITY,
    EXPORT_COMPATIBILITY_SELECTED,
    EXPORT_PREPROCESSING,
    EXPORT_RESULT,
    EXPORT_RESULT_WITH_RECIPE,
    IMAGE_SIGNAL_REPORT,
    INFERENCE_CONNECTION,
    INGEST_FAILURE,
    INGEST_JOB,
    JOB,
    KEYPOINT_CLASS,
    KEYPOINT_SPEC,
    KEYPOINTS,
    MISSING_ANNOTATION_REPORT,
    POLYGON,
    POLYLINE,
    POLYLINE_WITH_VISIBILITY,
    PREPROCESSING_PREVIEW,
    PREPROCESSING_RECIPE,
    PREPROCESSING_SPEC,
    PROJECT,
    PROJECT_PREVIEW,
    QUALITY_REPORT,
    RECIPE_ASSESSMENT,
    RECIPE_ASSESSMENT_REFUSED,
    RECIPE_USAGE,
    RELEASE,
    REVIEW_QUEUE,
    SCHEMA_CHANGE_PREVIEW,
    SCHEMA_DIFF,
    SCHEMA_DRAFT,
    SCHEMA_PUBLICATION,
    SCHEMA_VERSION,
    SOURCE,
    SPLIT,
    SPLIT_REPORT,
    SUSPECT_ANNOTATION_REPORT,
    TEXT_CLASS,
    TEXT_SPEC,
    THUMBNAIL_BACKFILL,
    VERIFICATION,
)
from visionset_test_formats import DummyExporter

from visionset import wire
from visionset.formats.matrix import build as build_matrix
from visionset.formats.registry import exporters, importers
from visionset.formats.ultralytics import UltralyticsExporter
from visionset.inference import (
    PreLabelClassGeometry,
    PreLabelExcludedClass,
    PreLabelExclusionReason,
    PreLabelPlan,
    ProposalSet,
    ValidatedPipeline,
    registered,
)
from visionset.inference.prelabel import ResolvedOffers
from visionset.inference.runtime import decide, profile_of
from visionset.kernel import domain
from visionset.kernel.domain import (
    AUGMENT_OPERATIONS,
    AnalyticsBucket,
    AnalyticsComparison,
    AnalyticsCoverage,
    AnalyticsDelta,
    AnalyticsDenominator,
    AnalyticsHistogram,
    AnalyticsIncompatibility,
    AnalyticsMetric,
    AnalyticsOverlap,
    AnalyticsProvenance,
    AnalyticsQuantiles,
    AnalyticsResult,
    AnalyticsScope,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    AnalyticsStatus,
    AnnotationSummary,
    AssetCalibration,
    AssetProgress,
    AugmentOp,
    AugmentParameter,
    AugmentStep,
    BackgroundJob,
    BackgroundJobState,
    BackupSummary,
    CorrectionLeftOut,
    CorrectionLeftOutReason,
    CorrectionPlan,
    DatasetChange,
    DraftLabelClass,
    EmbeddingEvidence,
    EmbeddingModel,
    EmbeddingOutlier,
    EmbeddingOutlierReport,
    EmbeddingProjectionReport,
    EmbeddingProvenance,
    EmbeddingRepresentativenessReport,
    EmbeddingSubjectKind,
    EmbeddingSubsetReport,
    EnvironmentDifference,
    ExactDuplicateGroup,
    ExecutorStatus,
    ExecutorVariable,
    ExportCompatibility,
    FrameOccurrence,
    GeometryType,
    ImportedClass,
    ImportedDataset,
    ImportedImage,
    ImportedLabel,
    ImportLoss,
    ImportLossKind,
    ImportPlan,
    ImportRun,
    ItemFailure,
    LabelClass,
    Liveness,
    ModelCapability,
    NearDuplicateGroup,
    NearDuplicatePair,
    NearDuplicateReport,
    NearDuplicateStatus,
    NearDuplicateSubject,
    ObservedFrame,
    ObservedLabel,
    OccurrencePage,
    OccurrenceRef,
    OutlierMethod,
    OutlierParameters,
    OutlierStatus,
    ParameterKind,
    PipelineSpec,
    PlanKey,
    PlanMismatch,
    PlannedCorrection,
    PolylineGeometry,
    PreLabelConfirmation,
    PreLabelRun,
    ProjectDigest,
    ProjectionClass,
    ProjectionParameters,
    ProjectionPoint,
    ProjectionQuality,
    ProjectionRuntime,
    ProjectionStatus,
    ProjectStage,
    ProjectStats,
    Proposal,
    ProposalOrigin,
    RecoverySummary,
    RegionExtraction,
    ReleaseDigest,
    ReplayOutcome,
    ReplayResult,
    RepresentativenessCluster,
    RepresentativenessGroup,
    RepresentativenessGrouping,
    RepresentativenessParameters,
    RepresentativenessStatus,
    RepresentativenessSubject,
    RestoreSummary,
    SelectionRef,
    SharedSequenceStatus,
    SimilarityResult,
    SplitAssignment,
    SplitLeakageEvidence,
    SplitLeakageFinding,
    SplitLeakageReport,
    SplitLeakageSequence,
    SplitLeakageSubject,
    StaleEmbedding,
    StaleReason,
    SubsetClass,
    SubsetMethod,
    SubsetParameters,
    SubsetPick,
    SubsetQuality,
    SubsetStatus,
    Task,
    TextQueryEcho,
    Track,
    TrackDetail,
    TrackingAuth,
    TrackingServer,
    TrackingStatus,
    TrackStatus,
    VerificationSubject,
    WorkspaceCheck,
    WorkspaceOutcome,
    WorkspaceSettings,
    WorkspaceVerification,
    augment_operation,
    augment_operations,
    recipe_presets,
)
from visionset.kernel.domain.vector_index import VectorHit, VectorMetric
from visionset.kernel.services import ProposalAcceptance
from visionset.kernel.services.analytics_service import CATALOGUE
from visionset.server import (
    analytics_models,
    embedding_evidence_models,
    inference_models,
    ingest_profile_models,
    models,
    near_duplicate_models,
    proposal_models,
    review_queue_models,
    signal_models,
    similarity_models,
    split_models,
)
from visionset.wire import analytics as wire_analytics
from visionset.wire import ingest_profile as wire_profile
from visionset.wire import shapes

_SELECTION = SelectionRef(token="eyJ9.0f", assets=2)
#: Every optional block filled, so each nested leaf carries a value.
ANALYTICS_RESULT = AnalyticsResult(
    scope=AnalyticsScope(
        kind=AnalyticsScopeKind.DATASET,
        id=uuid4(),
        evidence_revision="e" * 64,
        computed_at=datetime(2026, 12, 14, 9, 30, 1, 123456, tzinfo=UTC),
    ),
    metric=AnalyticsMetric.CLASS_COUNTS,
    status=AnalyticsStatus.AVAILABLE,
    unit="annotations",
    group_by="class",
    denominator=AnalyticsDenominator(name="annotations", value=3),
    coverage=AnalyticsCoverage(total=4, measured=4, missing=0, stale=0),
    provenance=AnalyticsProvenance(
        algorithm="class_counts",
        version=1,
        params_hash="p" * 64,
        thresholds={"min_contrast": 10.0},
        embedding_model=EmbeddingModel(
            model_id="siglip", revision="a" * 40, preprocessing_hash="p"
        ),
    ),
    buckets=(
        AnalyticsBucket(key="lane", value=1, assets=1, selection=_SELECTION),
        AnalyticsBucket(key="sign", value=2.5, assets=2, selection=_SELECTION),
    ),
    histogram=AnalyticsHistogram(edges=(0.0, 0.5, 1.0), counts=(2, 1)),
    quantiles=(
        AnalyticsQuantiles(annotations=0, missing=2, assets=0),
        AnalyticsQuantiles(
            label_class="sign",
            split="val",
            annotations=4,
            missing=1,
            assets=2,
            p5=1.0,
            p25=2.0,
            p50=3.0,
            p75=4.0,
            p95=5.0,
        ),
    ),
    quantile_rows=7,
    next_cursor="eyJ9.1a",
    selection=_SELECTION,
)
ANALYTICS_UNAVAILABLE = AnalyticsResult(
    scope=ANALYTICS_RESULT.scope,
    metric=AnalyticsMetric.DISAGREEMENT,
    status=AnalyticsStatus.UNAVAILABLE,
    reason="not computed by this build yet",
    unit="annotations",
)
#: Both delta halves: a comparable key, and one the proposed side lacks.
ANALYTICS_COMPARISON = AnalyticsComparison(
    metric=AnalyticsMetric.CLASS_COUNTS,
    baseline=ANALYTICS_RESULT,
    proposed=ANALYTICS_UNAVAILABLE,
    compatible=False,
    incompatibilities=(
        AnalyticsIncompatibility(field="status", baseline="available", proposed="unavailable"),
        AnalyticsIncompatibility(field="schema_version", baseline="1", proposed=None),
    ),
    deltas=(
        AnalyticsDelta(key="0", baseline=2, proposed=3, delta=1),
        AnalyticsDelta(key="sign", facet="verified", baseline=0.5, proposed=None, delta=None),
    ),
    overlap=AnalyticsOverlap(shared=_SELECTION, only_baseline=_SELECTION, only_proposed=_SELECTION),
)
OCCURRENCES = OccurrencePage(
    items=(
        OccurrenceRef(asset_id=uuid4(), occurrence_id=uuid4(), source_id=uuid4(), position=3),
        OccurrenceRef(asset_id=uuid4()),
    ),
    total=5,
    assets=4,
)

CORRECTION_PLAN = CorrectionPlan(
    asset_count=3,
    batches=(
        PlannedCorrection(parent_batch_id=uuid4(), parent_name="first", name="fix", asset_count=2),
    ),
    left_out=(CorrectionLeftOut(reason=CorrectionLeftOutReason.IN_OPEN_BATCH, asset_count=1),),
)

#: A region search on a tracked occurrence with a next page, so every nested leaf carries a value;
#: the asset search beside it carries the null extraction.
SIMILARITY_REGIONS = SimilarityResult(
    identity="f" * 64,
    version=1,
    metric=VectorMetric.COSINE,
    model=EmbeddingModel(model_id="siglip", revision="a" * 40, preprocessing_hash="p"),
    extraction=RegionExtraction(context_margin=0.2, mask_outside=True),
    subject_kind=EmbeddingSubjectKind.REGION,
    scope=AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=uuid4()),
    evidence_revision="r",
    size=3,
    considered=2,
    hits=(
        VectorHit(
            key="k", asset_id=ASSET.id, annotation_id=uuid4(), occurrence_id=uuid4(), score=0.5
        ),
    ),
    next_cursor="c",
)
SIMILARITY_ASSETS = SIMILARITY_REGIONS.model_copy(
    update={
        "extraction": None,
        "subject_kind": EmbeddingSubjectKind.ASSET,
        "hits": (
            VectorHit(key="a", asset_id=ASSET.id, annotation_id=None, occurrence_id=None, score=-1),
        ),
        "next_cursor": None,
    }
)
SIMILARITY_TEXT = SIMILARITY_ASSETS.model_copy(
    update={
        "text": TextQueryEcho(
            text="a red car",
            model=EmbeddingModel(model_id="siglip", revision="a" * 40, preprocessing_hash="t"),
        )
    }
)

_NEAR_LEFT = NearDuplicateSubject(
    key="l", asset_id=ASSET.id, annotation_id=uuid4(), occurrence_id=uuid4()
)
_NEAR_RIGHT = NearDuplicateSubject(
    key="r", asset_id=uuid4(), annotation_id=None, occurrence_id=None
)
_NEAR_PAIR = NearDuplicatePair(left=_NEAR_LEFT, right=_NEAR_RIGHT, score=0.97)
#: Region subjects on an occurrence, an exact group, a chained group and a bridge, so every
#: nested leaf, nullable or not, carries a value; the image report beside it has no extraction.
NEAR_DUPLICATES = NearDuplicateReport(
    identity="e" * 64,
    index_version=1,
    metric=VectorMetric.COSINE,
    model=EmbeddingModel(model_id="siglip", revision="a" * 40, preprocessing_hash="p"),
    extraction=RegionExtraction(context_margin=0.2, mask_outside=True),
    subject_kind=EmbeddingSubjectKind.REGION,
    scope=AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=uuid4()),
    evidence_revision="r",
    threshold=0.95,
    candidates=10,
    vectors=4,
    unembedded=1,
    saturated=2,
    exact=(ExactDuplicateGroup(content_hash="c" * 64, asset_ids=(ASSET.id, uuid4())),),
    exact_total=2,
    groups=(
        NearDuplicateGroup(
            members=(_NEAR_LEFT, _NEAR_RIGHT),
            pairs=(_NEAR_PAIR,),
            min_score=0.97,
            max_score=0.97,
            chained=True,
        ),
    ),
    groups_total=1,
    bridges=(_NEAR_PAIR,),
    bridges_total=1,
    truncated=True,
)
NEAR_DUPLICATE_IMAGES = NEAR_DUPLICATES.model_copy(
    update={"extraction": None, "subject_kind": EmbeddingSubjectKind.ASSET, "truncated": False}
)

_LEAK_LEFT = SplitLeakageSubject(asset_id=ASSET.id, fold="train", content_hash="c" * 64)
_LEAK_RIGHT = SplitLeakageSubject(asset_id=uuid4(), fold="test", content_hash="d" * 64)
#: A finding on a sequence with a group label and a score, and one with neither, so every
#: nested leaf, nullable or not, carries a value.
SPLIT_LEAKAGE = SplitLeakageReport(
    scope=AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=uuid4()),
    assets=4,
    threshold=0.95,
    candidates=10,
    evidence=(SplitLeakageEvidence.SHARED_SEQUENCE, SplitLeakageEvidence.NEAR_DUPLICATE),
    near_duplicate_status=NearDuplicateStatus.COMPUTED,
    shared_sequence_status=SharedSequenceStatus.WORKSPACE,
    unplaced=0,
    model=EmbeddingModel(model_id="siglip", revision="a" * 40, preprocessing_hash="p"),
    identity="e" * 64,
    vectors=3,
    unembedded=1,
    saturated=0,
    findings=(
        SplitLeakageFinding(
            split_pair=("train", "test"),
            left=_LEAK_LEFT,
            right=_LEAK_RIGHT,
            evidence=(SplitLeakageEvidence.SHARED_SEQUENCE, SplitLeakageEvidence.NEAR_DUPLICATE),
            similarity=0.97,
            sequence=SplitLeakageSequence(source_id=uuid4(), left_position=3, right_position=4),
            group_label="scene",
        ),
        SplitLeakageFinding(
            split_pair=("train", "test"),
            left=_LEAK_LEFT,
            right=_LEAK_RIGHT,
            evidence=(SplitLeakageEvidence.EXACT_IDENTITY,),
            similarity=None,
            sequence=None,
            group_label=None,
        ),
    ),
    findings_total=3,
    exact_identity_total=1,
    shared_sequence_total=1,
    near_duplicate_total=1,
    truncated=True,
)

#: One stale region on a tracked occurrence and one provenance row, so every nested leaf,
#: nullable or not, carries a value.
EMBEDDING_EVIDENCE = EmbeddingEvidence(
    subject_id=str(ASSET.id),
    model=EmbeddingModel(model_id="siglip", revision="a" * 40, preprocessing_hash="p"),
    extraction=RegionExtraction(context_margin=0.2, mask_outside=True),
    assets=2,
    assets_current=0,
    assets_stale_only=1,
    assets_without=1,
    regions_eligible=1,
    regions_current=0,
    vectors_stored=1,
    vectors_stale=1,
    provenance=(
        EmbeddingProvenance(
            model_id="siglip", revision="a" * 40, preprocessing_hash="p", vectors=1
        ),
    ),
    stale=(
        StaleEmbedding(
            key="k",
            asset_id=ASSET.id,
            annotation_id=uuid4(),
            occurrence_id=uuid4(),
            kind=EmbeddingSubjectKind.REGION,
            reason=StaleReason.OCCURRENCE_CHANGED,
        ),
    ),
    stale_total=1,
    truncated=False,
)

EMBEDDING_OUTLIERS = EmbeddingOutlierReport(
    subject_id=str(ASSET.id),
    model=EmbeddingModel(model_id="siglip", revision="a" * 40, preprocessing_hash="p"),
    kind=EmbeddingSubjectKind.REGION,
    extraction=RegionExtraction(context_margin=0.2, mask_outside=True),
    parameters=OutlierParameters(method=OutlierMethod.KNN, k=3, max_knn_distance=0.25),
    status=OutlierStatus.JUDGED,
    current=5,
    stale=1,
    unusable=1,
    compared=4,
    digest="d" * 64,
    flagged=1,
    outliers=(
        EmbeddingOutlier(
            asset_id=ASSET.id,
            annotation_id=uuid4(),
            occurrence_id=uuid4(),
            key="k",
            score=0.5,
            knn_distance=0.5,
            lof=2.25,
            reason="far. A signal, not a confirmed defect.",
        ),
    ),
)

_REPRESENTED = RepresentativenessSubject(
    asset_id=ASSET.id,
    annotation_id=uuid4(),
    occurrence_id=uuid4(),
    key="k",
    uniqueness=0.75,
    representativeness=0.5,
    cluster=1,
    reason="rarer than most, which is not a defect",
)

EMBEDDING_REPRESENTATIVENESS = EmbeddingRepresentativenessReport(
    subject_id=str(ASSET.id),
    model=EmbeddingModel(model_id="siglip", revision="a" * 40, preprocessing_hash="p"),
    kind=EmbeddingSubjectKind.REGION,
    extraction=RegionExtraction(context_margin=0.2, mask_outside=True),
    parameters=RepresentativenessParameters(
        k=3,
        clusters=2,
        min_group_size=4,
        coverage_radius=0.25,
        seed=7,
        group_by=RepresentativenessGrouping.LABEL_CLASS,
    ),
    status=RepresentativenessStatus.JUDGED,
    current=6,
    stale=1,
    unusable=1,
    compared=5,
    missing=2,
    digest="d" * 64,
    groups_total=2,
    groups=(
        RepresentativenessGroup(
            label="sign",
            status=RepresentativenessStatus.JUDGED,
            compared=5,
            missing=1,
            coverage=0.8,
            clusters=(
                RepresentativenessCluster(
                    id=1, size=5, share=1.0, medoid=_REPRESENTED, mean_distance=0.125
                ),
            ),
            most_unique=(_REPRESENTED,),
            least_represented=(_REPRESENTED,),
            truncated=True,
        ),
        RepresentativenessGroup(
            label="car",
            status=RepresentativenessStatus.NOT_ENOUGH_VECTORS,
            reason="too few",
            compared=0,
            missing=1,
        ),
    ),
    truncated=True,
)

_PICKED = SubsetPick(
    asset_id=ASSET.id,
    annotation_id=uuid4(),
    occurrence_id=uuid4(),
    key="k",
    label_class="sign",
    rank=2,
    distance=0.5,
    reason="farthest from the chosen (0.5000)",
)

EMBEDDING_SUBSET = EmbeddingSubsetReport(
    subject_id=str(ASSET.id),
    model=EmbeddingModel(model_id="siglip", revision="a" * 40, preprocessing_hash="p"),
    kind=EmbeddingSubjectKind.REGION,
    extraction=RegionExtraction(context_margin=0.2, mask_outside=True),
    parameters=SubsetParameters(
        budget=2, method=SubsetMethod.FACILITY, seed=7, min_per_class=1, max_per_class=3
    ),
    status=SubsetStatus.JUDGED,
    current=6,
    stale=1,
    unusable=1,
    compared=5,
    missing=2,
    digest="d" * 64,
    selected=1,
    picks=(_PICKED,),
    classes=(SubsetClass(label="sign", members=5, selected=1, short=True),),
    quality=SubsetQuality(
        name="facility",
        coverage_radius=0.5,
        mean_distance=0.25,
        classes_present=1,
        classes_selected=1,
        redundancy=0.0,
    ),
    baselines=(
        SubsetQuality(
            name="random",
            coverage_radius=0.75,
            mean_distance=0.5,
            classes_present=1,
            classes_selected=1,
            redundancy=0.5,
        ),
    ),
)

EMBEDDING_PROJECTION = EmbeddingProjectionReport(
    subject_id=str(ASSET.id),
    model=EmbeddingModel(model_id="siglip", revision="a" * 40, preprocessing_hash="p"),
    kind=EmbeddingSubjectKind.REGION,
    extraction=RegionExtraction(context_margin=0.2, mask_outside=True),
    parameters=ProjectionParameters(limit=20, k=2, seed=7, min_per_class=1),
    status=ProjectionStatus.PROJECTED,
    current=30,
    sampled=20,
    stale=1,
    unusable=1,
    compared=19,
    missing=2,
    digest="d" * 64,
    guaranteed_classes=1,
    runtime=ProjectionRuntime(visionset="1.0.0", python="3.13.0", algorithm="pca/1"),
    points=(
        ProjectionPoint(
            asset_id=ASSET.id,
            annotation_id=uuid4(),
            occurrence_id=uuid4(),
            key="k",
            label_class="sign",
            x=0.5,
            y=-0.25,
        ),
    ),
    classes=(ProjectionClass(label="sign", members=9, projected=4),),
    quality=ProjectionQuality(
        k=2, trustworthiness=0.9, explained_variance_ratio=(0.5, 0.25), converged=True
    ),
)

#: A plan with both halves populated and one class carrying both reasons at
#: once, so neither list nor either reason goes unprojected. It is derived from
#: a schema rather than stored, which is why it is built here rather than in the
#: domain samples.
BACKGROUND_JOB = BackgroundJob(
    type="export.release",
    state=BackgroundJobState.FAILED,
    processed=2,
    total=5,
    failures=(ItemFailure(name="a.png", reason="unreadable"),),
    error="the disk went away",
    error_code="WORKSPACE_DISK_FULL",
    result={"archive": "exports/a.zip", "count": 2},
    cancel_requested=True,
    attempt=2,
    started_at=datetime(2026, 12, 1, 10, 0, 1, 250000, tzinfo=UTC),
    finished_at=datetime(2026, 12, 1, 10, 5, tzinfo=UTC),
)

PRE_LABEL_PLAN = PreLabelPlan(
    schema_version=SCHEMA_VERSION.version,
    asked=("sign",),
    produces=frozenset({GeometryType.BBOX}),
    excluded=(
        PreLabelExcludedClass(
            name="crossing",
            reasons=(
                PreLabelExclusionReason.NO_PRODUCIBLE_GEOMETRY,
                PreLabelExclusionReason.REQUIRED_ATTRIBUTE,
            ),
        ),
    ),
    prompt=ModelCapability.CLASS_LIST,
    tasks=(Task.DETECT,),
    class_geometries=(
        PreLabelClassGeometry(name="sign", geometries=frozenset({GeometryType.BBOX})),
    ),
)

#: A task named and a label the model was asked as a phrase for the class, so
#: every nullable leaf carries a value.
PROPOSAL_ORIGIN = ProposalOrigin(
    job_id=uuid4(),
    asset_id=ASSET.id,
    content_hash=ASSET.content_hash,
    schema_version=SCHEMA_VERSION.version,
    connection_id=INFERENCE_CONNECTION.id,
    model_id=INFERENCE_CONNECTION.model_id,
    model_revision=INFERENCE_CONNECTION.model_revision,
    model_ref="acme/detector@abc123",
    prompt=ModelCapability.TEXT_DETECT,
    task=Task.DETECT,
    phrases={"Sign": "sign"},
)
PROPOSAL_SET = ProposalSet(
    origin=PROPOSAL_ORIGIN,
    proposals=(
        Proposal(id=uuid4(), label_class="sign", confidence=0.8, geometry=BBOX, label="Sign"),
    ),
    plan=PRE_LABEL_PLAN,
    regions_discarded=1,
    regions_out_of_bounds=2,
    already_labeled=(uuid4(),),
)

SEGMENTER_CONNECTION = INFERENCE_CONNECTION.model_copy(
    update={"id": uuid4(), "name": "outliner", "model_revision": "s1"}
)
_OUTLINE = ResolvedOffers(
    prompt=ModelCapability.TEXT_DETECT,
    offers=(),
    produces=frozenset({GeometryType.POLYGON, GeometryType.MASK}),
)
VALIDATED_PIPELINE = ValidatedPipeline(
    spec=PipelineSpec.detector_and_segmenter(INFERENCE_CONNECTION.id, SEGMENTER_CONNECTION.id),
    connections=(INFERENCE_CONNECTION, SEGMENTER_CONNECTION),
    detecting=_OUTLINE,
    composite=_OUTLINE,
)

OCCURRENCE = FrameOccurrence(source_id=SOURCE.id, position=3, timestamp=1.5, asset_id=ASSET.id)
#: Two observations, so the position order and the per-frame encoding are both exercised.
TRACK = TrackDetail(
    track=Track(source_id=SOURCE.id, label_class="sign", external_id="instance-7"),
    observations=(
        ObservedFrame(
            occurrence_id=uuid4(),
            position=1,
            timestamp=0.5,
            asset_id=ASSET.id,
            annotation_id=uuid4(),
        ),
        ObservedFrame(
            occurrence_id=OCCURRENCE.id,
            position=3,
            timestamp=1.5,
            asset_id=ASSET.id,
            annotation_id=ANNOTATION.id,
        ),
    ),
)
UNNAMED_TRACK = TrackDetail(track=Track(source_id=SOURCE.id, label_class="sign"), observations=())
TRACK_STATUS = TrackStatus(
    track_id=TRACK.track.id,
    batch_id=BATCH.id,
    progress={**dict.fromkeys(AssetProgress, 0), AssetProgress.ANNOTATED: 2},
    outside=1,
)

_EXECUTOR = ExecutorStatus(
    variables=(
        ExecutorVariable(name="VISIONSET_JOB_WORKERS", value=2, default=1),
        ExecutorVariable(name="VISIONSET_JOB_POLL_INTERVAL_S", value=0.5, default=0.5),
    ),
    problem=None,
)
#: Every nullable leaf populated, so no half of the tracking projection goes unchecked.
SETTINGS_TRACKED = WorkspaceSettings(
    version="1.2.3",
    tracking=TrackingStatus(
        enabled=True,
        experiment="visionset",
        server=TrackingServer(scheme="https", host="tracking.example", port=8443),
        auth=TrackingAuth.TOKEN,
        ca_bundle_configured=True,
        client_certificate_configured=False,
        client_installed=False,
        problem="install the client",
    ),
    executor=_EXECUTOR,
)
SETTINGS_OFF = WorkspaceSettings(
    version="1.2.3",
    tracking=TrackingStatus(
        enabled=False,
        experiment=None,
        server=None,
        auth=None,
        ca_bundle_configured=False,
        client_certificate_configured=False,
        client_installed=True,
        problem=None,
    ),
    executor=ExecutorStatus(
        variables=(ExecutorVariable(name="VISIONSET_JOB_WORKERS", value=None, default=1),),
        problem="VISIONSET_JOB_WORKERS is not a valid value",
    ),
)

MATRIX = build_matrix(exporters(), importers())
COCO_EXPORT, COCO_IMPORT = (row for row in MATRIX.rows if row.format == "coco")

# One row per pair: a label, the projected payload, and the wire model it must
# agree with. Built eagerly — every projection runs at import, so a leaf that
# does not encode fails collection rather than one parametrized case.
LEGACY = profile_of(
    system="Darwin",
    machine="x86_64",
    python_version="3.12.4",
    implementation="CPython",
    versions={
        "torch": "2.2.2",
        "torchvision": "0.17.2",
        "transformers": "4.57.6",
        "accelerate": "1.10.1",
        "huggingface_hub": "0.35.3",
        "safetensors": "0.6.2",
        "numpy": "1.26.4",
    },
    devices=("cpu",),
)
ABSENT = profile_of(
    system="Darwin",
    machine="x86_64",
    python_version="3.13.1",
    implementation="CPython",
    versions={},
)


PROJECT_DIGEST = ProjectDigest(
    asset_count=4,
    annotated_asset_count=1,
    class_count=2,
    batch_count=1,
    frames_left=3,
    frames_in_review=0,
    dataset_asset_count=1,
    latest_release=ReleaseDigest(
        tag="v1", asset_count=1, published_at=datetime(2026, 12, 1, tzinfo=UTC)
    ),
    last_activity_at=datetime(2026, 12, 2, tzinfo=UTC),
    stage=ProjectStage.ANNOTATING,
)

DATASET_CHANGE = DatasetChange(
    dataset_id=DATASET.id,
    operation="promote",
    subject_ids=[BATCH.id, ASSET.id],
    actor="cli",
    occurred_at=datetime(2026, 12, 3, 4, 5, 6, 789012, tzinfo=UTC),
)

PROJECT_STATS = ProjectStats(
    project_id=PROJECT.id,
    asset_count=4,
    annotated_asset_count=2,
    annotation_count=5,
    class_count=3,
    per_class=DATASET_STATS.per_class,
    last_ingest_at=datetime(2026, 12, 3, 4, 5, 6, 789012, tzinfo=UTC),
)
EMPTY_PROJECT_STATS = ProjectStats(
    project_id=PROJECT.id, asset_count=0, annotated_asset_count=0, annotation_count=0, class_count=0
)
TRUNK_FIELDS: dict[str, Any] = {
    "annotation_count": 5,
    "label_classes": ("lane", "sign"),
    "class_counts": (("lane", 2), ("sign", 3)),
    "promoted_at": datetime(2026, 12, 3, 4, 5, 6, 789012, tzinfo=UTC),
    "promoted_by_batch_id": BATCH.id,
    "release_tags": ("v1.0",),
}
UNPROMOTED_TRUNK_FIELDS: dict[str, Any] = {
    "annotation_count": 0,
    "label_classes": (),
    "class_counts": (),
    "promoted_at": None,
    "promoted_by_batch_id": None,
    "release_tags": (),
}
SPLIT_ASSIGNMENT = SplitAssignment(train=(uuid4(), uuid4()), val=(uuid4(),), test=())

INGEST_ATTEMPT_PROFILE = domain.IngestAttemptProfile(
    attempt_id=uuid4(),
    kind=domain.IngestAttemptKind.VIDEO_IMPORT,
    project_id=PROJECT.id,
    source_id=uuid4(),
    source_name="clip",
    source_kind=domain.SourceKind.VIDEO,
    state=domain.VideoImportState.OPEN,
    entries=domain.IngestEntryCounts(
        offered=2, processed=None, read=None, failed=0, skipped=0, reason="r"
    ),
    items=domain.IngestItemCounts(
        recorded=False, not_recorded_reason=domain.NotRecordedReason.NOT_FINISHED
    ),
    occurrences=domain.IngestOccurrenceCount(reason="later"),
)
INGEST_INPUT_PAGE = domain.IngestInputPage(
    attempt_id=uuid4(),
    items=(
        domain.IngestInputEntry(
            outcome=domain.IngestEntryOutcome.NEW, name="a.png", position=0, asset_id=ASSET.id
        ),
        domain.IngestInputEntry(
            outcome=domain.IngestEntryOutcome.FAILED,
            name="b.txt",
            failure=domain.IngestFailureKind.UNSUPPORTED,
            reason="not an image",
        ),
    ),
    total=2,
    recorded=True,
)
INGEST_BATCH_PROFILE = domain.IngestBatchProfile(
    batch_id=BATCH.id,
    batch_name="first",
    batch_state=domain.BatchState.DRAFT,
    project_id=PROJECT.id,
    revision="r",
    batch=domain.BatchContents(
        assets=1,
        images=1,
        point_clouds=0,
        formats=(domain.FormatCount(format=None, count=1),),
        dimensions=domain.ImageDimensions(
            distinct=1,
            sizes=(domain.DimensionCount(width=2, height=3, count=1),),
            other=0,
            unrecorded=0,
        ),
        occurrences=0,
        occurrence_assets=0,
    ),
    arrival=domain.BatchArrival(new=0, reused=0, unknown=1),
    gaps=(domain.BatchGap(code=domain.BatchGapCode.NO_SOURCE, count=1, asset_ids=(ASSET.id,)),),
    sources=domain.BatchSources(
        items=(
            domain.BatchSource(
                id=uuid4(), name="s", kind=domain.SourceKind.VIDEO, first_seen=1, seen=1
            ),
        ),
        total=1,
    ),
    attempts=domain.BatchAttempts(
        items=(
            domain.BatchAttempt(
                id=uuid4(),
                kind=domain.IngestAttemptKind.INGEST_JOB,
                state=domain.IngestState.COMPLETED,
            ),
        ),
        total=1,
    ),
    labels=domain.BatchLabels(labeled=0, reviewed_empty=0, unreviewed=1, skipped=0),
    project=domain.BatchSurroundings(assets=1, batches=1, sources=1, also_in_other_batches=0),
    pixels=domain.PixelEvidence(
        status=domain.EvidenceStatus.PARTIAL,
        revision="p",
        total=1,
        measured=0,
        unmeasured=1,
        missing_media=0,
        unsupported_bit_depth=0,
        thresholds=domain.ImageSignalThresholds(),
        signals=(
            domain.ImageSignal(
                code="blurry",
                message="m",
                remedy="r",
                count=2,
                evidence=(domain.ImageSignalEvidence(asset_id="a", measured=1.0, threshold=2.0),),
            ),
        ),
    ),
    diversity=domain.VectorEvidence(
        status=domain.EvidenceStatus.AVAILABLE,
        model=domain.EmbeddingModel(model_id="m", revision="a" * 40, preprocessing_hash="p"),
        revision="v",
        total=2,
        current=2,
        stale=0,
        missing=0,
        unusable=0,
        min_cosine=0.9,
        group_count=1,
        grouped_assets=2,
        groups=(domain.BatchNearDuplicates(size=2, asset_ids=(ASSET.id,)),),
    ),
)

SPLIT_PREVIEW = domain.SplitPreview(
    dataset_id=DATASET.id,
    project_id=PROJECT.id,
    schema_version=3,
    asset_count=10,
    annotation_count=8,
    unreviewed_asset_count=1,
    report=SPLIT_REPORT,
    evidence_revision="ab" * 32,
    token="body.digest",
)
SPLIT_MEMBER_PAGES = tuple(
    domain.PreviewMemberPage(unit=member.unit, items=(member,), total=7)
    for member in (
        domain.AssetMember(asset_id=ASSET.id, fold="train"),
        domain.OccurrenceMember(
            occurrence_id=DATASET.id, asset_id=ASSET.id, source_id=PROJECT.id, position=0
        ),
        domain.AnnotationMember(
            annotation_id=DATASET.id, asset_id=ASSET.id, label_class="car", fold="test"
        ),
    )
)

PAIRS: list[tuple[str, Mapping[str, Any], type[BaseModel]]] = [
    (
        "ingest_attempt_profile",
        wire_profile.attempt_profile(INGEST_ATTEMPT_PROFILE),
        ingest_profile_models.IngestAttemptProfileOut,
    ),
    (
        "ingest_input_page",
        wire_profile.input_page(INGEST_INPUT_PAGE),
        ingest_profile_models.IngestInputPageOut,
    ),
    (
        "ingest_batch_profile",
        wire_profile.batch_profile(INGEST_BATCH_PROFILE),
        ingest_profile_models.IngestBatchProfileOut,
    ),
    ("project", wire.project(PROJECT, PROJECT_PREVIEW), models.ProjectOut),
    (
        "project_list_item",
        wire.project_list_item(PROJECT, PROJECT_PREVIEW, PROJECT_DIGEST),
        models.ProjectListItemOut,
    ),
    ("connection", wire.connection(INFERENCE_CONNECTION), inference_models.ConnectionOut),
    ("dataset", wire.dataset(DATASET), models.DatasetOut),
    ("schema_version", wire.schema_version(SCHEMA_VERSION), models.SchemaVersionOut),
    (
        "schema_publication",
        wire.schema_publication(SCHEMA_PUBLICATION),
        models.SchemaPublicationOut,
    ),
    ("schema_diff", wire.schema_diff(SCHEMA_DIFF), models.SchemaDiffOut),
    (
        "schema_change_preview",
        wire.schema_change_preview(SCHEMA_CHANGE_PREVIEW),
        models.SchemaChangePreviewOut,
    ),
    ("blocking_asset", wire.blocking_asset(BLOCKING_ASSET), models.BlockingAssetOut),
    # ``changes[1]`` rather than ``[0]``: it is the one carrying a non-null
    # ``attribute``, and a sample holding ``None`` there would leave that half of
    # the projection unchecked. The diff pair above covers both, since it
    # projects every change.
    ("schema_change", wire.schema_change(SCHEMA_DIFF.changes[1]), models.SchemaChangeOut),
    ("label_class", wire.label_class(SCHEMA_VERSION.classes[0]), models.LabelClassBody),
    # The sample class above carries no spec, so this one proves the populated half.
    ("label_class_keypoints", wire.label_class(KEYPOINT_CLASS), models.LabelClassBody),
    ("label_class_text", wire.label_class(TEXT_CLASS), models.LabelClassBody),
    ("text_spec", wire.text_spec(TEXT_SPEC), models.TextSpecBody),
    ("keypoint_spec", wire.keypoint_spec(KEYPOINT_SPEC), models.KeypointSpecBody),
    (
        "attribute",
        wire.attribute(SCHEMA_VERSION.classes[0].attributes[0]),
        models.AttributeBody,
    ),
    ("schema_draft", wire.schema_draft(SCHEMA_DRAFT), models.SchemaDraftOut),
    (
        "preprocessing_recipe",
        wire.preprocessing_recipe(PREPROCESSING_RECIPE, used_by=None),
        models.PreprocessingRecipeOut,
    ),
    (
        "preprocessing_recipe_used",
        wire.preprocessing_recipe(PREPROCESSING_RECIPE, used_by=RECIPE_USAGE),
        models.PreprocessingRecipeOut,
    ),
    ("recipe_usage", wire.recipe_usage(RECIPE_USAGE), models.RecipeUsageOut),
    (
        "preprocessing_preview",
        wire.preprocessing_preview(PREPROCESSING_PREVIEW),
        models.PreprocessingPreviewOut,
    ),
    (
        "draft_label_class",
        wire.draft_label_class(SCHEMA_DRAFT.classes[0]),
        models.DraftLabelClassBody,
    ),
    (
        "draft_label_class_text",
        wire.draft_label_class(DRAFT_TEXT_CLASS),
        models.DraftLabelClassBody,
    ),
    (
        "draft_label_class_keypoints",
        wire.draft_label_class(DRAFT_KEYPOINT_CLASS),
        models.DraftLabelClassBody,
    ),
    (
        "draft_attribute",
        wire.draft_attribute(SCHEMA_DRAFT.classes[0].attributes[0]),
        models.DraftAttributeBody,
    ),
    ("source", wire.source(SOURCE), models.SourceOut),
    ("video_provenance", wire.video_provenance(SOURCE.require_video()), models.VideoProvenanceOut),
    ("ingest_job", wire.ingest_job(INGEST_JOB), models.IngestJobOut),
    ("background_job", wire.background_job(BACKGROUND_JOB), models.BackgroundJobOut),
    ("ingest_failure", wire.ingest_failure(INGEST_FAILURE), models.IngestFailureOut),
    # Both kinds, so a projection cannot pass by hardcoding one of them.
    ("ingest_failure_corrupt", wire.ingest_failure(CORRUPT_FAILURE), models.IngestFailureOut),
    ("asset", wire.asset(ASSET), models.AssetOut),
    ("calibration", wire.calibration(calibration()), models.CalibrationOut),
    (
        "calibration_undistorted",
        wire.calibration(calibration(distortion=False)),
        models.CalibrationOut,
    ),
    (
        "source_calibration",
        wire.source_calibration(SOURCE.id, calibration()),
        models.SourceCalibrationOut,
    ),
    (
        "source_calibration_none",
        wire.source_calibration(SOURCE.id, None),
        models.SourceCalibrationOut,
    ),
    (
        "asset_calibration",
        wire.asset_calibration(
            AssetCalibration(asset_id=ASSET.id, override=None, effective=calibration())
        ),
        models.AssetCalibrationOut,
    ),
    (
        "batch_asset",
        wire.batch_asset(
            ASSET,
            job_id=JOB.id,
            job_state=JOB.state,
            progress=AssetProgress.ANNOTATED,
            batch_state=BATCH.state,
            summary=AnnotationSummary(count=2, min_model_confidence=0.4),
            observed=(),
            bulk_confirmed=True,
        ),
        models.BatchAssetOut,
    ),
    (
        "batch_asset_pre_labeled",
        wire.batch_asset(
            ASSET,
            job_id=JOB.id,
            job_state=JOB.state,
            progress=AssetProgress.PRE_LABELED,
            batch_state=BATCH.state,
            summary=AnnotationSummary(count=1, min_model_confidence=0.4),
            observed=(ObservedLabel(annotation_id=uuid4(), track_id=uuid4(), label_class="car"),),
            bulk_confirmed=False,
        ),
        models.BatchAssetOut,
    ),
    ("progress_counts", wire.progress_counts(COUNTS), models.ProgressCounts),
    # A promoted set that actually intersects: a count of zero would agree with
    # itself even if the intersection were wrong, and this pair exists to catch
    # exactly the projection that drifted from its model.
    (
        "batch",
        wire.batch(BATCH, COUNTS, promoted=frozenset(BATCH.asset_ids[:1]), modalities=("image",)),
        models.BatchOut,
    ),
    ("job", wire.job(JOB, batch_id=BATCH.id, batch_state=BATCH.state), models.JobOut),
    (
        "asset_progress",
        wire.asset_progress(ASSET.id, AssetProgress.SKIPPED),
        models.AssetProgressOut,
    ),
    (
        "pre_label_confirmation",
        wire.pre_label_confirmation(
            PreLabelConfirmation(
                job_id=JOB.id,
                min_confidence=0.5,
                confirmed=(ASSET.id,),
                below_threshold=2,
                unscored=1,
                not_model_labeled=3,
            )
        ),
        models.PreLabelConfirmationOut,
    ),
    ("annotation", wire.annotation(ANNOTATION), models.AnnotationOut),
    ("geometry_bbox", wire.geometry(BBOX), models.BboxBody),
    ("geometry_polygon", wire.geometry(POLYGON), models.PolygonBody),
    # With visibility, so the key-set parity below sees every field; the polyline
    # that omits it is pinned by its own test.
    ("geometry_polyline", wire.geometry(POLYLINE_WITH_VISIBILITY), models.PolylineBody),
    ("geometry_classification", wire.geometry(CLASSIFICATION), models.ClassificationBody),
    ("geometry_keypoints", wire.geometry(KEYPOINTS), models.KeypointsBody),
    ("dataset_stats", wire.dataset_stats(DATASET_STATS), models.DatasetStatsOut),
    ("dataset_change", wire.dataset_change(DATASET_CHANGE), models.DatasetChangeOut),
    ("project_stats", wire.project_stats(PROJECT_STATS), models.ProjectStatsOut),
    ("project_stats_unstamped", wire.project_stats(EMPTY_PROJECT_STATS), models.ProjectStatsOut),
    ("dataset_asset", wire.dataset_asset(ASSET, **TRUNK_FIELDS), models.DatasetAssetOut),
    (
        "dataset_asset_unpromoted",
        wire.dataset_asset(ASSET, **UNPROMOTED_TRUNK_FIELDS),
        models.DatasetAssetOut,
    ),
    ("split_assignment", wire.split_assignment(SPLIT_ASSIGNMENT), models.SplitAssignmentOut),
    ("class_count", wire.class_count(DATASET_STATS.per_class[0]), models.ClassCountOut),
    ("release", wire.release(RELEASE), models.ReleaseOut),
    ("split_recipe", wire.split_recipe(SPLIT), models.SplitRecipeBody),
    (
        "release_verification",
        wire.release_verification(VERIFICATION),
        models.ReleaseVerificationOut,
    ),
    ("split_report", wire.split_report(SPLIT_REPORT), split_models.SplitReportOut),
    ("split_preview", wire.split_preview(SPLIT_PREVIEW), split_models.SplitPreviewOut),
    *(
        (
            f"split_preview_members_{page.unit}",
            wire.split_preview_member_page(page),
            split_models.SplitPreviewMemberPage,
        )
        for page in SPLIT_MEMBER_PAGES
    ),
    ("quality_report", wire.quality_report(QUALITY_REPORT), models.QualityReportOut),
    (
        "image_signal_report",
        wire.image_signal_report(IMAGE_SIGNAL_REPORT),
        signal_models.ImageSignalReportOut,
    ),
    (
        "suspect_annotation_report",
        wire.suspect_annotation_report(SUSPECT_ANNOTATION_REPORT),
        signal_models.SuspectAnnotationReportOut,
    ),
    ("review_queue", wire.review_queue(REVIEW_QUEUE), review_queue_models.ReviewQueueOut),
    (
        "embedding_evidence",
        wire.embedding_evidence(EMBEDDING_EVIDENCE),
        embedding_evidence_models.EmbeddingEvidenceOut,
    ),
    (
        "embedding_representativeness_report",
        wire.embedding_representativeness_report(EMBEDDING_REPRESENTATIVENESS),
        embedding_evidence_models.EmbeddingRepresentativenessReportOut,
    ),
    (
        "embedding_subset_report",
        wire.embedding_subset_report(EMBEDDING_SUBSET),
        embedding_evidence_models.EmbeddingSubsetReportOut,
    ),
    (
        "embedding_outlier_report",
        wire.embedding_outlier_report(EMBEDDING_OUTLIERS),
        embedding_evidence_models.EmbeddingOutlierReportOut,
    ),
    (
        "embedding_projection_report",
        wire.embedding_projection_report(EMBEDDING_PROJECTION),
        embedding_evidence_models.EmbeddingProjectionReportOut,
    ),
    (
        "similarity_search",
        wire.similarity_search(SIMILARITY_REGIONS),
        similarity_models.SimilaritySearchOut,
    ),
    (
        "near_duplicates",
        wire.near_duplicates(NEAR_DUPLICATES),
        near_duplicate_models.NearDuplicatesOut,
    ),
    ("export_format", wire.export_format(DummyExporter()), models.FormatOut),
    # Every installed plugin, so both directions, an external and a test-local
    # reader, and the third-party `dummy` with no evidence at all are all present.
    ("format_matrix", wire.format_matrix(MATRIX), models.FormatMatrixOut),
    ("format_matrix_row_export", wire.format_matrix_row(COCO_EXPORT), models.FormatMatrixRowOut),
    ("format_matrix_row_import", wire.format_matrix_row(COCO_IMPORT), models.FormatMatrixRowOut),
    ("format_evidence", wire.format_evidence(COCO_EXPORT.evidence[-1]), models.FormatEvidenceOut),
    # On the legacy runtime, so both a supported and a refused decision are present.
    (
        "provider",
        wire.provider(registered().providers["sam"], LEGACY),
        inference_models.ProviderOut,
    ),
    (
        "provider_listing",
        wire.provider_listing(registered().providers, LEGACY),
        inference_models.ProviderPage,
    ),
    ("runtime_profile", wire.runtime_profile(LEGACY), inference_models.RuntimeProfileOut),
    ("runtime_profile_absent", wire.runtime_profile(ABSENT), inference_models.RuntimeProfileOut),
    (
        "runtime_decision_refused",
        wire.runtime_decision(decide(profile=LEGACY)),
        inference_models.RuntimeDecisionOut,
    ),
    (
        "export_target",
        wire.export_target(next(iter(DummyExporter().targets)), DummyExporter()),
        models.ExportTargetOut,
    ),
    # Both halves of the hints: the self-target's, where nothing is recommended,
    # and a trainer's, where a size and a strategy are.
    (
        "preprocessing_hints_empty",
        wire.preprocessing_hints(next(iter(DummyExporter().targets)).hints),
        models.PreprocessingHintsOut,
    ),
    (
        "preprocessing_hints_populated",
        wire.preprocessing_hints(next(iter(UltralyticsExporter().targets)).hints),
        models.PreprocessingHintsOut,
    ),
    # The compatibility report is published by all three surfaces, so it is gated like every
    # other shared shape — and the on-disk copy is checked against the wire
    # projection in `tests/kernel/test_release_service.py`, which closes the loop.
    # Selected, so the key-set parity sees the optional `class_selection`; the
    # unselected report that omits it is pinned by its own test.
    (
        "export_compatibility",
        wire.export_compatibility(EXPORT_COMPATIBILITY_SELECTED),
        models.ExportCompatibilityOut,
    ),
    (
        "class_compatibility",
        wire.class_compatibility(EXPORT_COMPATIBILITY.classes[0]),
        models.ClassCompatibilityOut,
    ),
    (
        "recipe_assessment",
        wire.recipe_assessment(RECIPE_ASSESSMENT),
        models.RecipeAssessmentOut,
    ),
    (
        "recipe_assessment_refused",
        wire.recipe_assessment(RECIPE_ASSESSMENT_REFUSED),
        models.RecipeAssessmentOut,
    ),
    (
        "step_compatibility",
        wire.step_compatibility(RECIPE_ASSESSMENT.resolution.entries[0]),
        models.StepCompatibilityOut,
    ),
    (
        "augment_operation",
        wire.augment_operation(augment_operations()[0]),
        models.AugmentOperationOut,
    ),
    (
        "recipe_preset",
        wire.recipe_preset(recipe_presets()[1]),
        models.RecipePresetOut,
    ),
    (
        "augment_parameter",
        wire.augment_parameter(augment_operations()[0].parameters[0]),
        models.AugmentParameterOut,
    ),
    ("pre_label_plan", wire.pre_label_plan(PRE_LABEL_PLAN), models.PreLabelPlanOut),
    ("proposal_set", wire.proposal_set(PROPOSAL_SET), proposal_models.ProposalSetOut),
    (
        "pipeline_validation",
        wire.pipeline_validation(VALIDATED_PIPELINE),
        inference_models.PipelineValidationOut,
    ),
    (
        "proposal_acceptance",
        wire.proposal_acceptance(ProposalAcceptance(written=(ANNOTATION,), already_accepted=1)),
        models.ProposalAcceptanceOut,
    ),
    ("frame_occurrence", wire.frame_occurrence(OCCURRENCE), models.FrameOccurrenceOut),
    (
        "track_observation",
        wire.track_observation(TRACK.observations[0]),
        models.TrackObservationOut,
    ),
    ("track", wire.track(TRACK), models.TrackOut),
    # A null external id and no observations: the other half of each nullable leaf.
    ("track_unnamed", wire.track(UNNAMED_TRACK), models.TrackOut),
    ("track_status", wire.track_status(TRACK_STATUS), models.TrackStatusOut),
    ("track_split", wire.track_split(TRACK, UNNAMED_TRACK), models.TrackSplitOut),
    (
        "workspace_settings_tracked",
        wire.workspace_settings(SETTINGS_TRACKED),
        models.WorkspaceSettingsOut,
    ),
    ("workspace_settings_off", wire.workspace_settings(SETTINGS_OFF), models.WorkspaceSettingsOut),
    (
        "analytics_metric_info",
        wire_analytics.metric_info(CATALOGUE[1]),
        analytics_models.AnalyticsMetricInfoOut,
    ),
    (
        "analytics_metric_page",
        wire_analytics.metric_page(CATALOGUE),
        analytics_models.AnalyticsMetricPage,
    ),
    (
        "analytics_result",
        wire_analytics.result(ANALYTICS_RESULT),
        analytics_models.AnalyticsResultOut,
    ),
    (
        "analytics_result_unavailable",
        wire_analytics.result(ANALYTICS_UNAVAILABLE),
        analytics_models.AnalyticsResultOut,
    ),
    (
        "analytics_bucket",
        wire_analytics.bucket(ANALYTICS_RESULT.buckets[0]),
        analytics_models.AnalyticsBucketOut,
    ),
    ("selection_ref", wire_analytics.selection_ref(_SELECTION), analytics_models.SelectionRefOut),
    (
        "analytics_comparison",
        wire_analytics.comparison(ANALYTICS_COMPARISON),
        analytics_models.AnalyticsComparisonOut,
    ),
    (
        "occurrence_ref",
        wire_analytics.occurrence_ref(OCCURRENCES.items[0]),
        analytics_models.OccurrenceRefOut,
    ),
    (
        "occurrence_page",
        wire_analytics.occurrence_page(OCCURRENCES),
        analytics_models.OccurrenceRefPage,
    ),
    (
        "correction_plan",
        wire_analytics.correction_plan(CORRECTION_PLAN),
        analytics_models.CorrectionPlanOut,
    ),
    (
        "created_corrections",
        wire_analytics.created_corrections(
            [wire.batch(BATCH, COUNTS, promoted=frozenset(), modalities=("image",))],
            CORRECTION_PLAN.left_out,
        ),
        analytics_models.CreatedCorrectionsOut,
    ),
]


@pytest.mark.parametrize(
    ("payload", "model"),
    [(payload, model) for _, payload, model in PAIRS],
    ids=[label for label, _, _ in PAIRS],
)
def test_the_projection_matches_the_rest_contract(
    payload: Mapping[str, Any], model: type[BaseModel]
) -> None:
    assert set(payload) == set(model.model_fields)
    model.model_validate(payload)
    json.dumps(payload)


@pytest.mark.parametrize("value", [ANALYTICS_RESULT, ANALYTICS_UNAVAILABLE])
def test_an_analytics_result_agrees_value_for_value_with_the_rest_model(
    value: AnalyticsResult,
) -> None:
    served = analytics_models.AnalyticsResultOut.of(value)

    assert wire_analytics.result(value) == served.model_dump(mode="json")


def test_a_pipeline_validation_agrees_value_for_value_with_the_rest_model() -> None:
    served = inference_models.PipelineValidationOut.of(VALIDATED_PIPELINE)

    assert wire.pipeline_validation(VALIDATED_PIPELINE) == served.model_dump(mode="json")


def test_a_comparison_agrees_value_for_value_with_the_rest_model() -> None:
    served = analytics_models.AnalyticsComparisonOut.of(ANALYTICS_COMPARISON)

    assert wire_analytics.comparison(ANALYTICS_COMPARISON) == served.model_dump(mode="json")


def test_pages_and_a_correction_plan_agree_value_for_value_with_the_rest_models() -> None:
    catalogue = analytics_models.AnalyticsMetricPage(
        items=[analytics_models.AnalyticsMetricInfoOut.of(one) for one in CATALOGUE],
        total=len(CATALOGUE),
    )

    assert wire_analytics.metric_page(CATALOGUE) == catalogue.model_dump(mode="json")
    assert wire_analytics.occurrence_page(OCCURRENCES) == (
        analytics_models.OccurrenceRefPage.of(OCCURRENCES).model_dump(mode="json")
    )
    assert wire_analytics.correction_plan(CORRECTION_PLAN) == (
        analytics_models.CorrectionPlanOut.of(CORRECTION_PLAN).model_dump(mode="json")
    )


@pytest.mark.parametrize("value", [SIMILARITY_REGIONS, SIMILARITY_ASSETS, SIMILARITY_TEXT])
def test_a_similarity_search_agrees_value_for_value_with_the_rest_model(
    value: SimilarityResult,
) -> None:
    served = similarity_models.SimilaritySearchOut.of(value)

    assert wire.similarity_search(value) == served.model_dump(mode="json")


@pytest.mark.parametrize("value", [NEAR_DUPLICATES, NEAR_DUPLICATE_IMAGES])
def test_near_duplicates_agree_value_for_value_with_the_rest_model(
    value: NearDuplicateReport,
) -> None:
    served = near_duplicate_models.NearDuplicatesOut.of(value)

    assert wire.near_duplicates(value) == served.model_dump(mode="json")


def test_embedding_evidence_agrees_value_for_value_with_the_rest_model() -> None:
    served = embedding_evidence_models.EmbeddingEvidenceOut.of(EMBEDDING_EVIDENCE)

    assert wire.embedding_evidence(EMBEDDING_EVIDENCE) == served.model_dump(mode="json")


def test_embedding_outliers_agree_value_for_value_with_the_rest_model() -> None:
    served = embedding_evidence_models.EmbeddingOutlierReportOut.of(EMBEDDING_OUTLIERS)

    assert wire.embedding_outlier_report(EMBEDDING_OUTLIERS) == served.model_dump(mode="json")


def test_embedding_representativeness_agrees_value_for_value_with_the_rest_model() -> None:
    served = embedding_evidence_models.EmbeddingRepresentativenessReportOut.of(
        EMBEDDING_REPRESENTATIVENESS
    )

    assert wire.embedding_representativeness_report(
        EMBEDDING_REPRESENTATIVENESS
    ) == served.model_dump(mode="json")


def test_embedding_subset_agrees_value_for_value_with_the_rest_model() -> None:
    served = embedding_evidence_models.EmbeddingSubsetReportOut.of(EMBEDDING_SUBSET)

    assert wire.embedding_subset_report(EMBEDDING_SUBSET) == served.model_dump(mode="json")


def test_embedding_projection_agrees_value_for_value_with_the_rest_model() -> None:
    served = embedding_evidence_models.EmbeddingProjectionReportOut.of(EMBEDDING_PROJECTION)

    assert wire.embedding_projection_report(EMBEDDING_PROJECTION) == served.model_dump(mode="json")


@pytest.mark.parametrize("has_depth", [False, True])
def test_an_asset_says_whether_it_carries_depth_as_the_wire_model_does(has_depth: bool) -> None:
    value = ASSET.model_copy(update={"has_depth": has_depth})
    projected = wire.asset(value)
    assert projected["has_depth"] is has_depth
    assert projected == models.AssetOut.of(value).model_dump(mode="json")


@pytest.mark.parametrize("geometry", [POLYLINE, POLYLINE_WITH_VISIBILITY])
def test_a_polyline_projects_exactly_as_the_wire_model_serializes_it(
    geometry: PolylineGeometry,
) -> None:
    assert wire.geometry(geometry) == models.PolylineBody.of(geometry).model_dump(mode="json")


@pytest.mark.parametrize("progress", list(AssetProgress), ids=str)
def test_a_batch_asset_projects_its_withheld_actions_as_the_wire_model_does(
    progress: AssetProgress,
) -> None:
    arguments: dict[str, Any] = {
        "job_id": JOB.id,
        "job_state": JOB.state,
        "progress": progress,
        "batch_state": BATCH.state,
        "summary": AnnotationSummary(count=1, min_model_confidence=0.4),
        "observed": (ObservedLabel(annotation_id=uuid4(), track_id=uuid4(), label_class="car"),),
        "bulk_confirmed": False,
    }
    projected = wire.batch_asset(ASSET, **arguments)
    assert projected == models.BatchAssetOut.in_batch(ASSET, **arguments).model_dump(mode="json")
    expected = (
        [{"code": "ASSET_NOT_JUDGED", "actions": ["observe"]}]
        if progress is AssetProgress.PRE_LABELED
        else []
    )
    assert projected["withheld_actions"] == expected
    (label,) = arguments["observed"]
    assert projected["observed"] == [
        {
            "annotation_id": str(label.annotation_id),
            "track_id": str(label.track_id),
            "label_class": "car",
        }
    ]


@pytest.mark.parametrize(
    "label_class",
    [SCHEMA_VERSION.classes[0], KEYPOINT_CLASS, TEXT_CLASS],
    ids=["no-spec", "spec", "text"],
)
def test_a_label_class_projects_exactly_as_the_wire_model_serializes_it(
    label_class: LabelClass,
) -> None:
    assert wire.label_class(label_class) == models.LabelClassBody.of(label_class).model_dump(
        mode="json"
    )


@pytest.mark.parametrize(
    "declared",
    [SCHEMA_DRAFT.classes[0], DRAFT_KEYPOINT_CLASS, DRAFT_TEXT_CLASS],
    ids=["no-spec", "spec", "text"],
)
def test_a_draft_label_class_projects_exactly_as_the_wire_model_serializes_it(
    declared: DraftLabelClass,
) -> None:
    assert wire.draft_label_class(declared) == models.DraftLabelClassBody.of(declared).model_dump(
        mode="json"
    )


def test_a_keypoints_geometry_projects_exactly_as_the_wire_model_serializes_it() -> None:
    assert wire.geometry(KEYPOINTS) == models.KeypointsBody.of(KEYPOINTS).model_dump(mode="json")


def test_unknown_visibility_is_absent_from_the_projection_not_null() -> None:
    assert "visibility" not in wire.geometry(POLYLINE)
    TypeAdapter(shapes.Geometry).validate_python(wire.geometry(POLYLINE))
    assert wire.geometry(POLYLINE_WITH_VISIBILITY)["visibility"] == [2, 1, 0]  # type: ignore[typeddict-item]


# --- the envelope ------------------------------------------------------------


def test_a_listing_is_an_object_with_items_and_a_total() -> None:
    assert wire.page([{"id": "a"}, {"id": "b"}]) == {
        "items": [{"id": "a"}, {"id": "b"}],
        "total": 2,
    }


def test_a_blocking_asset_page_validates_against_the_rest_page() -> None:
    page = {"items": [wire.blocking_asset(BLOCKING_ASSET)], "total": 7}
    assert models.BlockingAssetPage.model_validate(page).total == 7


def test_an_empty_listing_is_still_an_object() -> None:
    # Never a bare array, and never a 404's moral equivalent: an empty collection
    # is a collection.
    assert wire.page([]) == {"items": [], "total": 0}


def test_a_settled_pre_label_run_has_wire_parity_when_nested_in_a_batch() -> None:
    run = PreLabelRun(
        batch_id=BATCH.id,
        annotation_job_id=JOB.id,
        job_id=uuid4(),
        state=BackgroundJobState.SUCCEEDED,
        assets_processed=2,
        assets_total=2,
        stopped_early=False,
        assets_labeled=1,
        regions_discarded=2,
        regions_out_of_bounds=3,
        annotations_replaced=4,
        assets_protected=5,
    )

    projected = wire.batch(
        BATCH, COUNTS, promoted=frozenset(), pre_labeled=run, modalities=("image",)
    )

    assert set(projected["pre_label_run"] or {}) == set(models.PreLabelRunOut.model_fields)
    models.BatchOut.model_validate(projected)
    json.dumps(projected)


def test_a_running_pre_label_runs_owner_agrees_value_for_value_with_the_rest_model() -> None:
    run = PreLabelRun(
        batch_id=BATCH.id,
        annotation_job_id=JOB.id,
        job_id=uuid4(),
        state=BackgroundJobState.RUNNING,
        assets_processed=1,
        assets_total=3,
        owner="inline:elsewhere:4242:1:another-machine",
        owner_liveness=Liveness.UNKNOWN,
    )

    rest = models.PreLabelRunOut.of(run).model_dump(mode="json")

    assert rest == wire.pre_label_run(run)
    assert (rest["owner"], rest["owner_liveness"]) == (run.owner, "unknown")


def test_the_compatibility_report_agrees_value_for_value_with_the_rest_model() -> None:
    rest = models.ExportCompatibilityOut.of(EXPORT_COMPATIBILITY).model_dump(mode="json")

    assert rest == wire.export_compatibility(EXPORT_COMPATIBILITY)
    assert rest["untagged_assets"] == EXPORT_COMPATIBILITY.untagged_assets != 0


@pytest.mark.parametrize(
    "report", [EXPORT_COMPATIBILITY, EXPORT_COMPATIBILITY_SELECTED], ids=["every", "selected"]
)
def test_a_class_selection_is_absent_not_null_on_every_copy_of_the_report(
    report: ExportCompatibility,
) -> None:
    rest = models.ExportCompatibilityOut.of(report).model_dump(mode="json")
    on_disk = report.model_dump(mode="json", by_alias=True)

    assert rest == wire.export_compatibility(report)
    assert ("class_selection" in rest) is (report.class_selection is not None)
    assert ("class_selection" in on_disk) is (report.class_selection is not None)
    if report.class_selection is not None:
        assert rest["class_selection"] == on_disk["class_selection"]


# --- the timestamp format the parity gate depends on -------------------------


@pytest.mark.parametrize("settings", [SETTINGS_TRACKED, SETTINGS_OFF], ids=["tracked", "off"])
def test_the_settings_projection_agrees_value_for_value_with_the_rest_model(
    settings: WorkspaceSettings,
) -> None:
    rest = models.WorkspaceSettingsOut.of(settings).model_dump(mode="json")
    assert wire.workspace_settings(settings) == rest


@pytest.mark.parametrize("value", [RECIPE_ASSESSMENT, RECIPE_ASSESSMENT_REFUSED])
def test_the_recipe_assessment_agrees_value_for_value_with_the_rest_model(value: Any) -> None:
    rest = models.RecipeAssessmentOut.of(value).model_dump(mode="json")

    assert rest == wire.recipe_assessment(value)


@pytest.mark.parametrize("operation", augment_operations(), ids=lambda one: one.op.value)
def test_the_augmentation_catalog_agrees_value_for_value_with_the_rest_model(
    operation: Any,
) -> None:
    rest = models.AugmentOperationOut.of(operation).model_dump(mode="json")

    assert rest == wire.augment_operation(operation)


def test_a_recipe_spec_agrees_value_for_value_with_the_rest_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hflip = augment_operation(AugmentOp.HFLIP)
    count = AugmentParameter(name="count", kind=ParameterKind.INT, default=1, description="t")
    monkeypatch.setitem(  # type: ignore[index]
        AUGMENT_OPERATIONS,
        (AugmentOp.HFLIP, 2),
        hflip.model_copy(update={"version": 2, "parameters": (*hflip.parameters, count)}),
    )
    versioned = PREPROCESSING_SPEC.model_copy(
        update={"steps": (AugmentStep(op=AugmentOp.HFLIP, version=2, params={"count": 3}),)}
    )

    for spec in (PREPROCESSING_SPEC, versioned):
        assert wire.recipe_spec(spec) == models.RecipeSpecBody.of(spec).model_dump(mode="json")
    assert wire.recipe_spec(versioned)["steps"][0] == {
        "kind": "augment",
        "op": "hflip",
        "amount": 0.2,
        "version": 2,
        "params": {"count": 3},
    }


def test_a_timestamp_keeps_its_microseconds_and_ends_in_z() -> None:
    # Deliberately *not* ``_output.moment``'s format, which stops at seconds. A
    # single shared helper would pass every key-set assertion above and fail the
    # round-trip one.
    when = datetime(2026, 7, 28, 12, 34, 56, 789012, tzinfo=UTC)
    assert wire._moment(when) == "2026-07-28T12:34:56.789012Z"


# --- the shapes with no wire partner ------------------------------------------

_LOSS = ImportLoss(kind=ImportLossKind.LABEL, subject="car", count=2, reason="RLE masks")
_IMAGE = ImportedImage(
    path="images/a.png",
    labels=(ImportedLabel(class_name="car", geometry=BBOX),),
)
IMPORT_PLAN = ImportPlan(
    project_id=uuid4(),
    format_name="coco",
    dataset=ImportedDataset(
        classes=(ImportedClass(name="car", geometries=(GeometryType.BBOX,)),),
        images=(_IMAGE, ImportedImage(path="images/b.png")),
    ),
    images=(_IMAGE,),
    losses=(_LOSS,),
    missing_images=(PurePosixPath("images/b.png"),),
    conflicts=("a conflict",),
    creates_schema=True,
    new_assets=1,
    new_annotations=1,
    annotations_already_present=0,
)
IMPORT_RUN = ImportRun(
    project_id=uuid4(),
    format_name="coco",
    batch_id=uuid4(),
    schema_version=1,
    created_asset_ids=(uuid4(),),
    asset_ids=(uuid4(),),
    annotations_written=1,
    annotations_already_present=0,
    losses=(_LOSS,),
)


BACKUP_SUMMARY = BackupSummary(
    path="/backups/today",
    format_version=26,
    visionset_version="0.0.0",
    created_at=datetime(2026, 11, 29, 12, 0, 0, 123456, tzinfo=UTC),
    files=3,
    bytes=4096,
    missing=("blobs/aa/bb/" + "a" * 64,),
    missing_previews=("blobs/cc/dd/" + "c" * 64,),
)
WORKSPACE_VERIFICATION = WorkspaceVerification(
    subject=VerificationSubject.BACKUP,
    format_version=26,
    files_checked=3,
    missing=("blobs/aa/bb/" + "a" * 64,),
    mismatched=("visionset.db",),
    unexpected=("stray.txt",),
    database="ok",
)
RESTORE_SUMMARY = RestoreSummary(
    path="/restored",
    format_version=24,
    files=3,
    bytes=4096,
    migrates_on_open=True,
    missing=("blobs/aa/bb/" + "a" * 64,),
    mismatched=("blobs/ee/ff/" + "e" * 64,),
    missing_previews=("blobs/cc/dd/" + "c" * 64,),
)
WORKSPACE_CHECK = WorkspaceCheck(
    path="/drifted",
    outcome=WorkspaceOutcome.RECOVERABLE,
    format_version=37,
    latest_format_version=47,
    differences=("a difference",),
    repairs=("a repair",),
    refusal="a refusal",
)
RECOVERY_SUMMARY = RecoverySummary(
    path="/recovered",
    source_format_version=37,
    format_version=47,
    repairs=("a repair",),
    files=3,
    bytes=4096,
)


_TAMPERED = EXPORT_PREPROCESSING.plans[0]
EXPORT_REPLAY = ReplayResult(
    outcome=ReplayOutcome.MISMATCH,
    recipe_hash_matches=False,
    plans_checked=1,
    mismatches=(
        PlanMismatch(
            content_hash=_TAMPERED.content_hash,
            variant=_TAMPERED.variant,
            recorded=_TAMPERED,
            replayed=None,
        ),
    ),
    missing_plans=(PlanKey(content_hash=_TAMPERED.content_hash, variant=2),),
    environment=(EnvironmentDifference(subject="pillow", recorded="11.0.0", current=None),),
)


SURFACE_DEFINED: list[tuple[str, Mapping[str, Any]]] = [
    ("export_result", wire.export_result(EXPORT_RESULT)),
    ("export_result_with_recipe", wire.export_result(EXPORT_RESULT_WITH_RECIPE)),
    ("thumbnail_backfill", wire.thumbnail_backfill(THUMBNAIL_BACKFILL)),
    ("import_plan", wire.import_plan(IMPORT_PLAN)),
    ("import_run", wire.import_run(IMPORT_RUN)),
    ("track_deletion", wire.track_deletion(TRACK.track.id, 2)),
    ("annotations_deleted", wire.annotations_deleted(3)),
    ("dataset_asset_removal", wire.dataset_asset_removal(DATASET.id, ASSET.id, removed=True)),
    ("backup_summary", wire.backup_summary(BACKUP_SUMMARY)),
    ("workspace_verification", wire.workspace_verification(WORKSPACE_VERIFICATION)),
    ("restore_summary", wire.restore_summary(RESTORE_SUMMARY)),
    ("workspace_check", wire.workspace_check(WORKSPACE_CHECK)),
    ("recovery_summary", wire.recovery_summary(RECOVERY_SUMMARY)),
    ("export_replay", wire.export_replay(EXPORT_REPLAY)),
    ("missing_annotation_report", wire.missing_annotation_report(MISSING_ANNOTATION_REPORT)),
    ("embedding_projection_report", wire.embedding_projection_report(EMBEDDING_PROJECTION)),
    ("split_leakage", wire.split_leakage(SPLIT_LEAKAGE)),
    (
        "split_leakage_without_a_model",
        wire.split_leakage(
            SPLIT_LEAKAGE.model_copy(
                update={
                    "near_duplicate_status": NearDuplicateStatus.MODEL_ABSENT,
                    "model": None,
                    "identity": None,
                }
            )
        ),
    ),
]


def test_a_provider_projects_exactly_as_the_wire_model_serializes_it() -> None:
    for provider in registered().providers.values():
        assert wire.provider(provider, LEGACY) == inference_models.ProviderOut.of(
            provider, LEGACY
        ).model_dump(mode="json")
    assert wire.runtime_profile(LEGACY) == inference_models.RuntimeProfileOut.of(LEGACY).model_dump(
        mode="json"
    )


@pytest.mark.parametrize(
    "payload", [p for _, p in SURFACE_DEFINED], ids=[n for n, _ in SURFACE_DEFINED]
)
def test_a_surface_defined_shape_still_serializes(payload: Mapping[str, Any]) -> None:
    # No route publishes any of these, so there is nothing to be parity-gated
    # against. What still has to hold is that every leaf is encoded — which is the
    # failure they would otherwise be free to have.
    json.dumps(payload)


SHAPES: dict[str, Any] = {
    "ingest_attempt_profile": wire_profile.IngestAttemptProfile,
    "ingest_input_page": wire_profile.IngestInputPage,
    "ingest_batch_profile": wire_profile.IngestBatchProfile,
    "project": shapes.Project,
    "connection": shapes.Connection,
    "dataset": shapes.Dataset,
    "schema_version": shapes.SchemaVersion,
    "schema_publication": shapes.SchemaPublication,
    "schema_diff": shapes.SchemaDiff,
    "schema_change_preview": shapes.SchemaChangePreview,
    "blocking_asset": shapes.BlockingAsset,
    "schema_change": shapes.SchemaChange,
    "label_class": shapes.LabelClass,
    "label_class_keypoints": shapes.LabelClass,
    "keypoint_spec": shapes.KeypointSpec,
    "label_class_text": shapes.LabelClass,
    "text_spec": shapes.TextSpec,
    "attribute": shapes.Attribute,
    "schema_draft": shapes.SchemaDraft,
    "preprocessing_recipe": shapes.PreprocessingRecipe,
    "preprocessing_recipe_used": shapes.PreprocessingRecipe,
    "recipe_usage": shapes.RecipeUsage,
    "preprocessing_preview": shapes.PreprocessingPreview,
    "draft_label_class": shapes.DraftLabelClass,
    "draft_label_class_keypoints": shapes.DraftLabelClass,
    "draft_label_class_text": shapes.DraftLabelClass,
    "draft_attribute": shapes.DraftAttribute,
    "source": shapes.Source,
    "video_provenance": shapes.VideoProvenance,
    "ingest_job": shapes.IngestJob,
    "background_job": shapes.BackgroundJob,
    "ingest_failure": shapes.IngestFailure,
    "ingest_failure_corrupt": shapes.IngestFailure,
    "asset": shapes.Asset,
    "calibration": shapes.Calibration,
    "calibration_undistorted": shapes.Calibration,
    "source_calibration": shapes.SourceCalibration,
    "source_calibration_none": shapes.SourceCalibration,
    "asset_calibration": shapes.AssetCalibration,
    "batch_asset": shapes.BatchAsset,
    "batch_asset_pre_labeled": shapes.BatchAsset,
    "progress_counts": shapes.ProgressCounts,
    "batch": shapes.Batch,
    "job": shapes.Job,
    "asset_progress": shapes.AssetProgress,
    "pre_label_confirmation": shapes.PreLabelConfirmation,
    "annotation": shapes.Annotation,
    "geometry_bbox": shapes.Geometry,
    "geometry_polygon": shapes.Geometry,
    "geometry_polyline": shapes.Geometry,
    "geometry_classification": shapes.Geometry,
    "geometry_keypoints": shapes.Geometry,
    "dataset_stats": shapes.DatasetStats,
    "dataset_change": shapes.DatasetChange,
    "project_stats": shapes.ProjectStats,
    "project_stats_unstamped": shapes.ProjectStats,
    "dataset_asset": shapes.DatasetAsset,
    "dataset_asset_unpromoted": shapes.DatasetAsset,
    "split_assignment": shapes.SplitAssignment,
    "class_count": shapes.ClassCount,
    "release": shapes.Release,
    "split_recipe": shapes.SplitRecipe,
    "release_verification": shapes.ReleaseVerification,
    "split_report": shapes.SplitReport,
    "split_preview": shapes.SplitPreview,
    "split_preview_members_asset": shapes.SplitPreviewMemberPage,
    "split_preview_members_occurrence": shapes.SplitPreviewMemberPage,
    "split_preview_members_annotation": shapes.SplitPreviewMemberPage,
    "quality_report": shapes.QualityReport,
    "image_signal_report": shapes.ImageSignalReport,
    "suspect_annotation_report": shapes.SuspectAnnotationReport,
    "embedding_evidence": shapes.EmbeddingEvidence,
    "embedding_outlier_report": shapes.EmbeddingOutlierReport,
    "embedding_representativeness_report": shapes.EmbeddingRepresentativenessReport,
    "embedding_subset_report": shapes.EmbeddingSubsetReport,
    "similarity_search": shapes.SimilaritySearch,
    "near_duplicates": shapes.NearDuplicates,
    "embedding_projection_report": shapes.EmbeddingProjectionReport,
    "export_format": shapes.ExportFormat,
    "format_matrix": shapes.FormatMatrix,
    "format_matrix_row_export": shapes.FormatMatrixRow,
    "format_matrix_row_import": shapes.FormatMatrixRow,
    "format_evidence": shapes.FormatEvidence,
    "provider": shapes.Provider,
    "provider_listing": shapes.ProviderListing,
    "runtime_profile": shapes.RuntimeProfile,
    "runtime_profile_absent": shapes.RuntimeProfile,
    "runtime_decision_refused": shapes.RuntimeDecision,
    "export_target": shapes.ExportTarget,
    "preprocessing_hints_empty": shapes.PreprocessingHints,
    "preprocessing_hints_populated": shapes.PreprocessingHints,
    "export_compatibility": shapes.ExportCompatibility,
    "class_compatibility": shapes.ClassCompatibility,
    "recipe_assessment": shapes.RecipeAssessment,
    "recipe_assessment_refused": shapes.RecipeAssessment,
    "step_compatibility": shapes.StepCompatibility,
    "augment_operation": shapes.AugmentOperation,
    "recipe_preset": shapes.RecipePreset,
    "augment_parameter": shapes.AugmentParameter,
    "pre_label_plan": shapes.PreLabelPlan,
    "proposal_set": shapes.ProposalSet,
    "pipeline_validation": shapes.PipelineValidation,
    "proposal_acceptance": shapes.ProposalAcceptance,
    "frame_occurrence": shapes.FrameOccurrence,
    "track_observation": shapes.TrackObservation,
    "project_list_item": shapes.ProjectListItem,
    "track": shapes.Track,
    "track_unnamed": shapes.Track,
    "track_status": shapes.TrackStatus,
    "track_split": shapes.TrackSplit,
    "workspace_settings_tracked": shapes.WorkspaceSettings,
    "workspace_settings_off": shapes.WorkspaceSettings,
    "annotations_deleted": shapes.AnnotationsDeleted,
    "track_deletion": shapes.TrackDeletion,
    "dataset_asset_removal": shapes.DatasetAssetRemoval,
    "export_result": shapes.ExportResult,
    "export_result_with_recipe": shapes.ExportResult,
    "thumbnail_backfill": shapes.ThumbnailBackfill,
    "import_plan": shapes.ImportPlan,
    "import_run": shapes.ImportRun,
    "backup_summary": shapes.BackupSummary,
    "workspace_verification": shapes.WorkspaceVerification,
    "restore_summary": shapes.RestoreSummary,
    "workspace_check": shapes.WorkspaceCheck,
    "recovery_summary": shapes.RecoverySummary,
    "export_replay": shapes.ExportReplay,
    "missing_annotation_report": shapes.MissingAnnotationReport,
    "split_leakage": shapes.SplitLeakage,
    "split_leakage_without_a_model": shapes.SplitLeakage,
    "review_queue": shapes.ReviewQueue,
    "analytics_metric_info": wire_analytics.AnalyticsMetricInfo,
    "analytics_metric_page": wire_analytics.AnalyticsMetricPage,
    "analytics_result": wire_analytics.AnalyticsResult,
    "analytics_result_unavailable": wire_analytics.AnalyticsResult,
    "analytics_bucket": wire_analytics.AnalyticsBucket,
    "selection_ref": wire_analytics.SelectionRef,
    "analytics_comparison": wire_analytics.AnalyticsComparison,
    "occurrence_ref": wire_analytics.OccurrenceRef,
    "occurrence_page": wire_analytics.OccurrenceRefPage,
    "correction_plan": wire_analytics.CorrectionPlan,
    "created_corrections": wire_analytics.CreatedCorrections,
}

EVERY_PAYLOAD = [(label, payload) for label, payload, _ in PAIRS] + SURFACE_DEFINED


@pytest.mark.parametrize(
    ("label", "payload"), EVERY_PAYLOAD, ids=[label for label, _ in EVERY_PAYLOAD]
)
def test_the_projection_validates_against_its_typed_shape(
    label: str, payload: Mapping[str, Any]
) -> None:
    TypeAdapter(SHAPES[label]).validate_python(payload)


def test_a_batch_profile_agrees_value_for_value_with_the_rest_model() -> None:
    published = ingest_profile_models.IngestBatchProfileOut.of(INGEST_BATCH_PROFILE)

    assert published.model_dump(mode="json") == wire_profile.batch_profile(INGEST_BATCH_PROFILE)


def test_a_split_preview_and_its_members_agree_value_for_value_with_the_rest_models() -> None:
    published = split_models.SplitPreviewOut.of(SPLIT_PREVIEW)

    assert published.model_dump(mode="json") == wire.split_preview(SPLIT_PREVIEW)
    for page in SPLIT_MEMBER_PAGES:
        served = split_models.SplitPreviewMemberPage.of(page)
        assert served.model_dump(mode="json") == wire.split_preview_member_page(page)

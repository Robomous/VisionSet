# usage: from visionset import wire
"""What a surface publishes as JSON: one hand-written projection per resource.

**A field reaches a caller because somebody wrote it here.** That is
``tokens.py``'s rule — its listing names three columns one at a time rather than
dumping the model — promoted to the shape a program parses. The alternative,
``model_dump()`` on a domain model, would publish whatever the domain happens to
hold today and silently republish whatever it holds tomorrow. Three fields make
the point, and each is already absent from the wire model the server publishes:

- ``Asset.uri`` and ``Source.locator`` identify an origin to the process that
  registered it, and nothing else: an image directory's is an absolute path on
  this machine, so a caller reading it learns the layout of somebody's disk, and
  a clip's is an opaque ``video-import:<uuid>`` that names nothing a caller could
  open. Neither is anything a client can use. ``Source.name`` is the part it can.
- ``Batch.asset_ids`` is a batch's whole roll call, which for fifty thousand
  frames must not travel on every read of its name.

**This module is its own package rather than ``cli/_json.py`` because it has two
callers**, the CLI and MCP. A second hand-written spelling of the same twenty
shapes is exactly what "promoted, not copied" exists to prevent, and the two would
be free to drift with only prose holding them together. The import direction is
one-way and machine-enforced:
the surfaces import ``visionset.wire``, and the kernel-purity contract forbids
``visionset.kernel`` importing it, alongside the three delivery packages. The
server keeps its own pydantic models because ``openapi.json`` is generated from
them, which a dict cannot do.

**These shapes deliberately agree, key for key, with the REST API's wire models.**
Not by importing them — import-linter's independence contract keeps the surfaces
siblings — but by ``tests/cli/test_json_contract.py``, which imports both and
asserts each pair has the same keys *and* that the projection round-trips through
the wire model. A test may do what neither package may. What that buys is one
shape for one concept, so a caller moves between ``curl | jq``,
``visionset --json | jq`` and an MCP tool result without relearning the field
names — and there are still **two** spellings to keep in step, not three.

Some things here have no wire partner, because no route publishes them: an
export report (the API returns the archive itself, not a description of it), a
thumbnail backfill, a schema diff, an import's plan and run (an import reads
a directory on this machine, which REST has no way to name), and a track
deletion's count (REST answers 204). They are gated only
for encoding, at the bottom of the parity test.

Leaf encoding is explicit everywhere: UUIDs as strings, enums as ``.value``,
paths as strings, and timestamps in **pydantic's** format — microseconds, ``Z``
— which is why :func:`_moment` is not ``_output.moment``. That one is for a
column and stops at seconds; sharing it would break the parity gate in the one
way key-set comparison cannot see.
"""

from __future__ import annotations

import base64
from collections.abc import Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from datetime import datetime
from typing import Any, Literal, TypeVar, assert_never
from uuid import UUID

# The first import here that is not the kernel's, and it is the same direction as
# everything else in this package: `visionset.inference` is a sibling below the
# surfaces, it imports nothing from here, and what it owns is the fact this
# module has no way to know — which model families this build can serve. The
# alternative is spelling that mapping a second time, which is what every other
# rule in this file exists to prevent. ``PreLabelPlan`` arrives the same way:
# the narrowing of a pinned schema to the classes a served model's shapes can
# be written as is derived there, and every surface publishes it.
# ``FormatMatrix`` is the second, for the same reason: `visionset.formats` is the
# sibling that owns the verification descriptor, and imports nothing from here.
from visionset.formats.matrix import Evidence, FormatMatrix, MatrixRow
from visionset.inference import (
    ConnectionReading,
    PreLabelPlan,
    ProposalSet,
    ValidatedPipeline,
    curated_cache_of,
    legacy_capability,
    offers_for,
)
from visionset.inference.prelabel_statistics import PreLabelStatistics
from visionset.inference.runtime import RuntimeDecision, RuntimeProfile, catalog_decision
from visionset.kernel.domain import (
    AnalyticsRefreshRun,
    AnalyticsRefreshStatus,
    Annotation,
    AnnotationJob,
    AnnotationJobState,
    AnnotationMember,
    AnnotationSchema,
    AnnotationSummary,
    Asset,
    AssetCalibration,
    AssetDepth,
    AssetProgress,
    Attribute,
    AugmentOperation,
    AugmentParameter,
    BackgroundJob,
    BackupSummary,
    BalanceReport,
    Batch,
    BatchState,
    BboxGeometry,
    BlockingAsset,
    Calibration,
    ClassCompatibility,
    ClassCount,
    ClassificationGeometry,
    ClassSelectionAccounting,
    Cuboid3DGeometry,
    CuratedModel,
    Dataset,
    DatasetChange,
    DatasetStats,
    DepthAttachment,
    DepthLoss,
    DerivedSampleMember,
    DownloadSize,
    DraftAttribute,
    DraftKeypointSpec,
    DraftLabelClass,
    DraftTextSpec,
    EmbeddingEvidence,
    EmbeddingListing,
    EmbeddingModel,
    EmbeddingOutcome,
    EmbeddingOutlierReport,
    EmbeddingProjectionReport,
    EmbeddingReport,
    EmbeddingRepresentativenessReport,
    EmbeddingSubsetReport,
    ExportCompatibility,
    ExportFileMapping,
    ExportPlan,
    ExportPreprocessing,
    ExportResult,
    ExportTarget,
    FileEntryMember,
    FrameOccurrence,
    Geometry,
    ImageMeasurementRun,
    ImageMeasurementStatus,
    ImageSignal,
    ImageSignalReport,
    ImageSignalThresholds,
    ImportedClass,
    ImportLoss,
    ImportPlan,
    ImportRun,
    InferenceComponent,
    InferenceConnection,
    InferenceProvenance,
    IngestFailure,
    IngestJob,
    IngestResult,
    IntegrityCheck,
    KeypointsGeometry,
    KeypointSpec,
    LabelClass,
    MaskGeometry,
    MissingAnnotationReport,
    NearDuplicatePair,
    NearDuplicateReport,
    NearDuplicateSubject,
    ObbGeometry,
    ObservedFrame,
    ObservedLabel,
    OccurrenceMember,
    PlanKey,
    PointCloudMetadata,
    PolygonGeometry,
    Polyline3DGeometry,
    PolylineGeometry,
    PreLabelConfirmation,
    PreLabelRun,
    PreprocessingHints,
    PreprocessingPreview,
    PreprocessingRecipe,
    PreviewLoss,
    PreviewMember,
    PreviewMemberPage,
    Project,
    ProjectDigest,
    ProjectPreview,
    ProjectStats,
    ProposalOrigin,
    QualityIssue,
    QualityReport,
    RecipeAssessment,
    RecipeCounts,
    RecipeDepth,
    RecipePreset,
    RecipeSpec,
    RecipeUsage,
    RecoverySummary,
    Release,
    ReleaseVerification,
    ReplayResult,
    RepresentativenessSubject,
    ResizeStep,
    RestoreSummary,
    ReviewQueue,
    SchemaChange,
    SchemaChangePreview,
    SchemaDiff,
    SchemaDraft,
    SchemaPublication,
    ServedCapability,
    SimilarityResult,
    Source,
    SourceOverlap,
    SplitAssignment,
    SplitBalance,
    SplitClassCell,
    SplitFoldPopulation,
    SplitFoldReport,
    SplitImbalance,
    SplitLeakageFinding,
    SplitLeakageReport,
    SplitLeakageSubject,
    SplitPreview,
    SplitRecipe,
    SplitReport,
    SplitWarning,
    Step,
    StepCompatibility,
    StepDraw,
    SubsetQuality,
    SuspectAnnotationReport,
    TextSpec,
    ThumbnailBackfill,
    TrackDetail,
    TrackProposal,
    TrackProposalOrigin,
    TrackProposalSet,
    TrackStatus,
    TransformedAnnotation,
    UnmeasuredCounts,
    VectorComparisonRun,
    VectorComparisonStatus,
    VertexVisibility,
    VideoIngestResult,
    VideoProvenance,
    WeightDownload,
    WeightsCache,
    WorkspaceCheck,
    WorkspaceSettings,
    WorkspaceVerification,
    asset_actions,
    asset_withheld,
    batch_actions,
    connection_actions,
    draw_values,
    job_actions,
    loss_kinds,
    shapes_of,
)
from visionset.kernel.error_codes import ERROR_CODES
from visionset.kernel.ports import Exporter, Provider, depth_writing_of, supported_modalities_of
from visionset.kernel.services import ProposalAcceptance, TrackProposalAcceptance
from visionset.wire import shapes
from visionset.wire._moment import moment as _moment

T = TypeVar("T")


def page(items: Sequence[T]) -> shapes.Page[T]:
    """The collection envelope, identical to the REST API's.

    ``{"items": [...], "total": n}`` and never a bare array — an array cannot
    grow a field without breaking every client, which is the argument
    ``docs/content/api.md`` already makes. ``total`` is how many matched, which for a CLI
    that does not page is always ``len(items)``; it is here so that the day a
    listing grows ``--limit``, the shape does not move.
    """
    return {"items": list(items), "total": len(items)}


# --- projects and schemas ----------------------------------------------------


def project(value: Project, preview: ProjectPreview | None) -> shapes.Project:
    """A project. ``workspace_id`` is absent: a command speaks for one workspace."""
    return {
        "id": str(value.id),
        "name": value.name,
        "description": value.description,
        "thumbnail_asset_id": str(preview.asset_id) if preview else None,
        "thumbnail_hash": preview.thumbnail_hash if preview else None,
        "created_at": None if value.created_at is None else _moment(value.created_at),
    }


def project_digest(value: ProjectDigest) -> shapes.ProjectDigest:
    """A project's listing numbers; the same fields ``GET /projects`` carries per row."""
    release = value.latest_release
    return {
        "asset_count": value.asset_count,
        "annotated_asset_count": value.annotated_asset_count,
        "annotated_fraction": value.annotated_fraction,
        "class_count": value.class_count,
        "batch_count": value.batch_count,
        "frames_left": value.frames_left,
        "frames_in_review": value.frames_in_review,
        "dataset_asset_count": value.dataset_asset_count,
        "latest_release": None
        if release is None
        else {
            "tag": release.tag,
            "asset_count": release.asset_count,
            "published_at": _moment(release.published_at),
        },
        "last_activity_at": (
            None if value.last_activity_at is None else _moment(value.last_activity_at)
        ),
        "stage": value.stage.value,
    }


def project_list_item(
    value: Project, preview: ProjectPreview | None, digest: ProjectDigest
) -> shapes.ProjectListItem:
    """A project as a list carries it: :func:`project` plus its digest."""
    return {**project(value, preview), "digest": project_digest(digest)}


def dataset(value: Dataset) -> shapes.Dataset:
    """A project's one dataset."""
    return {
        "id": str(value.id),
        "project_id": str(value.project_id),
        "name": value.name,
        "description": value.description,
    }


def attribute(value: Attribute) -> shapes.Attribute:
    """One attribute of a label class. Also the *input* shape ``schema apply`` reads."""
    return {
        "name": value.name,
        "kind": value.kind,
        "required": value.required,
        "options": None if value.options is None else list(value.options),
        "default": value.default,
    }


def keypoint_spec(value: KeypointSpec | DraftKeypointSpec) -> shapes.KeypointSpec:
    """A keypoints class's point names in order, and its skeleton as index pairs."""
    return {
        "names": list(value.names),
        "skeleton": [list(edge) for edge in value.skeleton],
    }


def text_spec(value: TextSpec | DraftTextSpec) -> shapes.TextSpec:
    """The attributes a text class designates as transcription, legibility and reading order."""
    return {
        "transcription": value.transcription,
        "legibility": value.legibility,
        "reading_order": value.reading_order,
    }


def label_class(value: LabelClass) -> shapes.LabelClass:
    """One class of a schema version. Also the *input* shape ``schema apply`` reads."""
    return {
        "name": value.name,
        # Already sorted and deduplicated by the domain, so the list is one
        # value rather than one of several spellings of it.
        "geometries": [geometry.value for geometry in value.geometries],
        "color": value.color,
        "attributes": [attribute(a) for a in value.attributes],
        "keypoints": None if value.keypoints is None else keypoint_spec(value.keypoints),
        "text": None if value.text is None else text_spec(value.text),
    }


def schema_version(value: AnnotationSchema) -> shapes.SchemaVersion:
    """One version of a project's schema. Its own UUID is absent: nothing addresses it.

    ``description``, ``created_at`` and ``provenance`` are all null for a version
    published before they existed, and nothing backfills any of them.
    """
    return {
        "project_id": str(value.project_id),
        "version": value.version,
        "classes": [label_class(c) for c in value.classes],
        "description": value.description,
        "created_at": None if value.created_at is None else _moment(value.created_at),
        "provenance": None if value.provenance is None else value.provenance.value,
    }


def draft_attribute(value: DraftAttribute) -> shapes.DraftAttribute:
    """One attribute of a class still being written. Every field may be unset."""
    return {
        "name": value.name,
        "kind": value.kind,
        "required": value.required,
        "options": None if value.options is None else list(value.options),
        "default": value.default,
    }


def draft_label_class(value: DraftLabelClass) -> shapes.DraftLabelClass:
    """One class still being written: a name that may be blank, shapes that may be none."""
    return {
        "name": value.name,
        "geometries": [geometry.value for geometry in value.geometries],
        "color": value.color,
        "attributes": [draft_attribute(a) for a in value.attributes],
        "keypoints": None if value.keypoints is None else keypoint_spec(value.keypoints),
        "text": None if value.text is None else text_spec(value.text),
    }


def schema_draft(value: SchemaDraft) -> shapes.SchemaDraft:
    """The schema version a project is still writing, of one kind.

    ``revision`` is what the next write must name. ``based_on`` is the version the
    draft was seeded from, so one that is behind the active version was written
    against a contract that has since moved.
    """
    return {
        "project_id": str(value.project_id),
        "kind": value.kind.value,
        "classes": [draft_label_class(c) for c in value.classes],
        "note": value.note,
        "based_on": value.based_on,
        "revision": value.revision,
        "updated_at": _moment(value.updated_at),
    }


def schema_publication(value: SchemaPublication) -> shapes.SchemaPublication:
    """What one publish did: the version, and the open batches that moved onto it.

    A shape of its own rather than two more keys on ``schema_version``, because
    the reads answer a different question. ``GET`` a version and the batches that
    once followed it are neither known nor wanted; only the act of publishing has
    an answer here, and a permanently-empty list on every read would be a field
    that lies about what it is for.

    ``advanced_batches`` is empty whenever nothing followed — no open batch, or a
    narrowing change, which never advances. Empty is ordinary, not an error.
    """
    return {
        "published": schema_version(value.published),
        "advanced_batches": [str(batch_id) for batch_id in value.advanced_batches],
    }


def schema_change(value: SchemaChange) -> shapes.SchemaChange:
    """One difference between two schema versions, and which kind it is."""
    return {
        "kind": value.kind.value,
        "label_class": value.label_class,
        "attribute": value.attribute,
        "detail": value.detail,
    }


def schema_diff(value: SchemaDiff) -> shapes.SchemaDiff:
    """A proposed or actual schema change, classified.

    Not surface-defined: ``SchemaService.compare`` has a route, so
    ``SchemaDiffOut`` is the REST spelling of this and the two are held to each
    other by ``tests/cli/test_json_contract.py``.

    ``is_destructive`` and ``destructive_classes`` are domain ``@property``
    values materialized here, the way ``ReleaseVerification.ok`` is: a caller
    deciding whether it needs ``allow_destructive`` must not have to re-derive
    the answer from the ``changes`` list and get it subtly wrong.
    """
    return {
        "is_destructive": value.is_destructive,
        "destructive_classes": sorted(value.destructive_classes),
        "changes": [schema_change(c) for c in value.changes],
    }


def schema_change_preview(value: SchemaChangePreview) -> shapes.SchemaChangePreview:
    """What publishing these classes would do, and what would stop it.

    ``diff`` answers whether the change needs ``allow_destructive``; ``blockers``
    answers whether any flag would help, which is the question a caller could not
    ask before this existed and had to discover by being refused.

    ``is_refused`` is the domain ``@property`` materialized here, on
    ``schema_diff``'s terms and for the same reason: a caller deciding whether to
    offer a way forward must not re-derive the rule from ``blockers`` and get it
    subtly wrong.

    ``blockers`` reuses :func:`class_count` rather than a shape of its own — it is
    the same two numbers about the same classes, and a second spelling is how two
    reports of one thing start to disagree.
    """
    return {
        "diff": schema_diff(value.diff),
        "blockers": [class_count(c) for c in value.blockers],
        "is_refused": value.is_refused,
    }


def blocking_asset(value: BlockingAsset) -> shapes.BlockingAsset:
    """One frame a narrowing would orphan annotations on, and the batches holding it."""
    return {
        "asset": asset(value.asset),
        "label_classes": list(value.label_classes),
        "annotations": value.annotations,
        "batch_ids": [str(batch_id) for batch_id in value.batches],
    }


# --- sources, ingest and assets ----------------------------------------------


def video_provenance(value: VideoProvenance) -> shapes.VideoProvenance:
    """What a clip turned out to be, flattened the way the wire flattens it."""
    return {
        "width": value.metadata.width,
        "height": value.metadata.height,
        "fps": value.metadata.fps,
        "duration_seconds": value.metadata.duration_seconds,
        "codec": value.metadata.codec,
        "extraction_fps": value.extraction_fps,
        "scale_percent": value.scale_percent,
        "policy_version": value.policy_version,
        "materializer": value.materializer,
        "ranges": [
            {"start_seconds": r.start_seconds, "end_seconds": r.end_seconds} for r in value.ranges
        ],
        "sample_counts": list(value.sample_counts),
    }


def source(value: Source) -> shapes.Source:
    """A registered origin. ``locator`` is absent; ``name`` is the domain's resolution.

    ``Source.name`` is the stated display name when one exists, else the locator's
    last component — one spelling, shared with ``SourceOut``.
    """
    return {
        "id": str(value.id),
        "project_id": str(value.project_id),
        "kind": value.kind.value,
        "name": value.name,
        "registered_at": _moment(value.registered_at),
        "video": None if value.video is None else video_provenance(value.video),
        "frame": None if value.frame is None else value.frame.value,
    }


def calibration(value: Calibration) -> shapes.Calibration:
    """A camera calibration, in the shape ``Calibration.model_validate`` reads back."""
    distortion = value.distortion
    return {
        "intrinsics": {
            "fx": value.intrinsics.fx,
            "fy": value.intrinsics.fy,
            "cx": value.intrinsics.cx,
            "cy": value.intrinsics.cy,
            "skew": value.intrinsics.skew,
            "width": value.intrinsics.width,
            "height": value.intrinsics.height,
        },
        "extrinsics": {
            "rotation": [list(row) for row in value.extrinsics.rotation],
            "translation": list(value.extrinsics.translation),
        },
        "distortion": None
        if distortion is None
        else {
            "model": distortion.model,
            "k1": distortion.k1,
            "k2": distortion.k2,
            "p1": distortion.p1,
            "p2": distortion.p2,
            "k3": distortion.k3,
        },
    }


def source_calibration(source_id: UUID, value: Calibration | None) -> shapes.SourceCalibration:
    """A source's calibration, ``None`` when nobody stated one."""
    return {
        "source_id": str(source_id),
        "calibration": None if value is None else calibration(value),
    }


def asset_calibration(value: AssetCalibration) -> shapes.AssetCalibration:
    """An asset's own override and the calibration that applies to it."""
    return {
        "asset_id": str(value.asset_id),
        "override": None if value.override is None else calibration(value.override),
        "effective": None if value.effective is None else calibration(value.effective),
    }


def asset_depth(value: AssetDepth) -> shapes.AssetDepth:
    """The descriptor of an asset's depth map; the samples are read separately."""
    return {
        "asset_id": str(value.asset_id),
        "content_hash": value.content_hash,
        "width": value.width,
        "height": value.height,
        "valid_pixel_count": value.valid_pixel_count,
        "min_depth_m": value.min_depth_m,
        "max_depth_m": value.max_depth_m,
        "source": value.source,
        "origin": value.origin.value,
        "created_at": _moment(value.created_at),
    }


def depth_attachment(value: DepthAttachment) -> shapes.DepthAttachment:
    """What an attach stored, and every conversion it made on the way in."""
    return {
        "depth": asset_depth(value.depth),
        "losses": [depth_loss(loss) for loss in value.losses],
    }


def depth_loss(value: DepthLoss) -> shapes.DepthLoss:
    """One conversion reading a depth map took, so the stored map is not the supplied bytes."""
    return {"kind": value.kind.value, "reason": value.reason}


def depth_removal(asset_id: UUID, removed: bool) -> shapes.DepthRemoval:
    """Whether a depth map was removed; ``False`` when the asset carried none."""
    return {"asset_id": str(asset_id), "removed": removed}


def ingest_failure(value: IngestFailure) -> shapes.IngestFailure:
    """What became of one file the run could not read."""
    return {
        "name": value.name,
        "kind": value.kind.value,
        "reason": value.reason,
    }


def video_ingest(value: VideoIngestResult) -> shapes.VideoIngest:
    """One clip decoded on this machine: the import it filled and the batch it landed in.

    ``batch_id`` is null exactly when ``cancelled``. ``materializer`` is the decoder
    build recorded on the source, the identity its determinism is promised under.
    """
    return {
        "import_id": str(value.import_id),
        "source_id": str(value.source_id),
        "batch_id": None if value.batch_id is None else str(value.batch_id),
        "frame_count": value.frame_count,
        "materializer": value.materializer,
        "cancelled": value.cancelled,
        "overlap": None if value.overlap is None else source_overlap(value.overlap),
    }


def source_overlap(value: SourceOverlap) -> shapes.SourceOverlap:
    """Which other sequence sources share frames with one source, bounded.

    Counts are of distinct assets except ``occurrences``; ``sources`` names at
    most the first few and ``omitted_sources`` counts the rest. ``shared_fraction``
    is ``shared_assets`` over ``distinct_assets``.
    """
    return {
        "occurrences": value.occurrences,
        "distinct_assets": value.distinct_assets,
        "repeated_within_source": value.repeated_within_source,
        "already_in_project": value.already_in_project,
        "shared_assets": value.shared_assets,
        "shared_fraction": round(value.shared_fraction, 4),
        "source_count": value.source_count,
        "sources": [
            {"source_id": str(s.source_id), "name": s.name, "shared_assets": s.shared_assets}
            for s in value.sources
        ],
        "omitted_sources": value.omitted_sources,
    }


def ingest_job(value: IngestJob) -> shapes.IngestJob:
    """One run of one source, counters and per-item report included."""
    return {
        "id": str(value.id),
        "source_id": str(value.source_id),
        "state": value.state.value,
        "error": value.error,
        "batch_id": None if value.batch_id is None else str(value.batch_id),
        "batch_name": value.batch_name,
        "processed": value.processed,
        "total": value.total,
        "failures": [ingest_failure(f) for f in value.failures],
        "group_label": value.group_label,
    }


def ingest_outcome(
    result: IngestResult, job: IngestJob, registered: Source
) -> shapes.IngestOutcome:
    """A finished folder ingest: the run's row as polled, and what the run counted.

    The one document a synchronous surface answers with, so the CLI and MCP agree
    key for key. It carries ``IngestJob``'s fields under the same names — except the
    row's ``id``, which is ``ingest_job_id`` here because a bare ``id`` beside a
    ``source`` would not say whose it is, and ``error``, which an MCP answer reserves
    for a refusal and a finished run never has — and the counts only a caller that
    waited can have.
    """
    return {
        "source": source(registered),
        "ingest_job_id": str(job.id),
        "state": job.state.value,
        "batch_id": None if result.batch_id is None else str(result.batch_id),
        "batch_name": job.batch_name,
        "processed": job.processed,
        "total": job.total,
        "created": result.created,
        "deduplicated": result.deduplicated,
        "group_label": result.group_label,
        "kept_other_label": result.kept_other_label,
        "failed": result.failed,
        "failures": [ingest_failure(f) for f in result.failures],
    }


def background_job(value: BackgroundJob) -> shapes.BackgroundJob:
    """One unit of background work and how far it has got; ``payload`` stays internal."""
    return {
        "id": str(value.id),
        "type": value.type,
        "state": value.state.value,
        "processed": value.processed,
        "total": value.total,
        "failures": [{"name": f.name, "reason": f.reason} for f in value.failures],
        "error": value.error,
        "error_code": value.error_code,
        "result": dict(value.result),
        "cancel_requested": value.cancel_requested,
        "attempt": value.attempt,
        "created_at": _moment(value.created_at),
        "started_at": None if value.started_at is None else _moment(value.started_at),
        "finished_at": None if value.finished_at is None else _moment(value.finished_at),
    }


def point_cloud_metadata(value: PointCloudMetadata) -> shapes.PointCloudMetadata:
    """What one scan turned out to be."""
    return {
        "format": value.format.value,
        "point_count": value.point_count,
        "bounds": {"minimum": list(value.bounds.minimum), "maximum": list(value.bounds.maximum)},
        "fields": list(value.fields),
    }


def asset(value: Asset) -> shapes.Asset:
    """One image or point-cloud scan. ``uri`` is absent: it is a path on this machine."""
    return {
        "id": str(value.id),
        "project_id": str(value.project_id),
        "modality": value.modality,
        "content_hash": value.content_hash,
        "width": value.width,
        "height": value.height,
        "format": None if value.format is None else value.format.value,
        "source_id": None if value.source_id is None else str(value.source_id),
        "frame_index": value.frame_index,
        "frame_timestamp": value.frame_timestamp,
        "thumbnail_hash": value.thumbnail_hash,
        # Null means *unknown* rather than "never" — a row written before the
        # column existed is legitimately unstamped. ``_moment`` and not ``isoformat``,
        # because the parity gate compares this against pydantic's own encoding.
        "ingested_at": None if value.ingested_at is None else _moment(value.ingested_at),
        "point_cloud": (
            None if value.point_cloud is None else point_cloud_metadata(value.point_cloud)
        ),
        "group_label": value.group_label,
        "has_depth": value.has_depth,
    }


def batch_asset(
    value: Asset,
    *,
    job_id: UUID | None,
    job_state: AnnotationJobState | None,
    progress: AssetProgress | None,
    batch_state: BatchState,
    summary: AnnotationSummary,
    observed: Sequence[ObservedLabel],
    bulk_confirmed: bool,
) -> shapes.BatchAsset:
    """One asset seen from inside a batch: the asset, plus where the work stands.

    Widens :func:`asset` rather than replacing it, which is what the wire model
    does by inheriting ``AssetOut`` — they are the same asset from a different
    vantage point, and a field added to one belongs to both. ``job_id``,
    ``job_state`` and ``progress`` are null together and exactly while the batch
    is a draft, because a draft has no jobs.

    ``batch_state`` and ``job_state`` are arguments and not fields: each belongs
    to the resource that publishes it, but ``allowed_actions`` cannot be answered
    without both. Dropping either has already cost: without the batch dimension a
    client's own copy of these rules produced two blockers, and without the job
    dimension a finished job's frames declare that they can still be annotated.
    """
    return {
        **asset(value),
        "job_id": None if job_id is None else str(job_id),
        "progress": None if progress is None else progress.value,
        "allowed_actions": [
            a.value for a in asset_actions(progress, batch_state=batch_state, job_state=job_state)
        ],
        "withheld_actions": [
            {"code": ERROR_CODES[refusal], "actions": [a.value for a in actions]}
            for refusal, actions in asset_withheld(
                progress, batch_state=batch_state, job_state=job_state
            ).items()
        ],
        "observed": [
            {
                "annotation_id": str(one.annotation_id),
                "track_id": str(one.track_id),
                "label_class": one.label_class,
            }
            for one in observed
        ],
        "annotation_count": summary.count,
        "min_confidence": summary.min_model_confidence,
        "model_count": summary.model_count,
        "unscored_model_count": summary.unscored_model_count,
        "classes": list(summary.classes),
        "model_classes": list(summary.model_classes),
        "bulk_confirmed": bulk_confirmed,
    }


def thumbnail_backfill(value: ThumbnailBackfill) -> shapes.ThumbnailBackfill:
    """A preview pass over a project: the backfill job's result, and what the CLI and MCP print."""
    return {
        "project_id": str(value.project_id),
        "examined": value.examined,
        "filled": [str(i) for i in value.filled],
        "missing": [str(i) for i in value.missing],
        "unreadable": [ingest_failure(f) for f in value.unreadable],
    }


# --- batches and jobs --------------------------------------------------------


def progress_counts(counts: Mapping[AssetProgress, int]) -> shapes.ProgressCounts:
    """Six named fields and a total, not an open map — the wire model's own reason."""
    return {
        "unannotated": counts[AssetProgress.UNANNOTATED],
        "pre_labeled": counts[AssetProgress.PRE_LABELED],
        "annotated": counts[AssetProgress.ANNOTATED],
        "skipped": counts[AssetProgress.SKIPPED],
        "review_pending": counts[AssetProgress.REVIEW_PENDING],
        "accepted": counts[AssetProgress.ACCEPTED],
        "total": sum(counts.values()),
    }


def pre_label_run(value: PreLabelRun) -> shapes.PreLabelRun:
    """An annotation job's pre-labeling run: how far it got, and what it found.

    Assets, on ``weight_download``'s and ``integrity_check``'s terms: the
    handler's own unit, named where its job type is known. ``stopped_early``,
    ``assets_labeled``, ``regions_discarded``, ``regions_out_of_bounds``,
    ``annotations_replaced`` and ``assets_protected`` are null until the job
    settles with a result — a cancelled run still carries them, a failed one
    never does. ``owner`` and ``owner_liveness`` are set only while it runs.
    """
    return {
        "annotation_job_id": str(value.annotation_job_id),
        "job_id": str(value.job_id),
        "state": value.state.value,
        "assets_processed": value.assets_processed,
        "assets_total": value.assets_total,
        "error": value.error,
        "error_code": value.error_code,
        "stopped_early": value.stopped_early,
        "assets_labeled": value.assets_labeled,
        "regions_discarded": value.regions_discarded,
        "regions_out_of_bounds": value.regions_out_of_bounds,
        "annotations_replaced": value.annotations_replaced,
        "assets_protected": value.assets_protected,
        "owner": value.owner,
        "owner_liveness": None if value.owner_liveness is None else value.owner_liveness.value,
    }


def pre_label_statistics(value: PreLabelStatistics) -> shapes.PreLabelStatistics:
    """What a pre-label run committed, by class.

    Counts cover only annotations the run wrote. ``confidence`` is the model's own
    score where it reported one, never a calibrated probability: ``unknown`` counts
    the annotations without one, and ``minimum``, ``maximum`` and ``mean`` are null
    when none had one.
    """
    return {
        "classes": [
            {
                "label_class": entry.label_class,
                "annotations": entry.annotations,
                "geometries": dict(entry.geometries),
                "confidence": {
                    "known": entry.confidence.known,
                    "unknown": entry.confidence.unknown,
                    "minimum": entry.confidence.minimum,
                    "maximum": entry.confidence.maximum,
                    "mean": entry.confidence.mean,
                },
            }
            for entry in value.classes
        ]
    }


def pre_label_plan(value: PreLabelPlan) -> shapes.PreLabelPlan:
    """The prompt a pre-labeling run asks under, and every class left out of it.

    One spelling for the tool that answers the plan on its own and for the run
    that reports the plan it ran under; two would be how an agent comes to see
    ``excluded_classes`` under one and something else under the other.
    ``schema_version`` is the version both halves were derived from — the pin, or
    for a draft the active version; a re-pin changes both.
    ``produces`` is the shapes the model answers in, sorted.
    ``schema_pinned`` is false for a draft's provisional plan over the active version.
    """
    return {
        "schema_version": value.schema_version,
        "asked_classes": list(value.asked),
        "produces": sorted(shape.value for shape in value.produces),
        "excluded_classes": [
            {
                "name": one.name,
                "reasons": [reason.value for reason in one.reasons],
                "conflicts_with": list(one.conflicts_with),
            }
            for one in value.excluded
        ],
        "prompt": value.prompt.value,
        "tasks": [task.value for task in value.tasks],
        "class_geometries": [
            {"name": one.name, "geometries": sorted(shape.value for shape in one.geometries)}
            for one in value.class_geometries
        ],
        "schema_pinned": value.schema_pinned,
    }


def batch(
    value: Batch,
    counts: Mapping[AssetProgress, int],
    *,
    promoted: AbstractSet[UUID],
    pre_labeled: PreLabelRun | None = None,
    modalities: Sequence[str],
) -> shapes.Batch:
    """A batch and where its assets have got to. ``asset_ids`` is absent.

    ``promoted`` is the trunk's current membership, passed in rather than read
    here: a listing tests every batch against the same set, so one read covers
    the whole answer and ``value.asset_ids`` is already in hand. Keyword-only and
    with no default, because a default would report zero promoted for a batch
    nobody checked — a number that looks like an answer and is not one.

    ``pre_labeled`` is the pre-labeling run that batch shows, on the same
    terms ``connection`` reads ``download`` and ``check``: a caller with no view
    of the queue passes nothing and ``pre_label_run`` is null, which is also
    what a batch never pre-labeled publishes.

    ``modalities`` is what ``BatchService.modalities`` answers for this batch,
    passed in for ``promoted``'s reason: one read covers a whole listing.
    """
    return {
        "id": str(value.id),
        "project_id": str(value.project_id),
        "name": value.name,
        "state": value.state.value,
        "schema_version": value.schema_version,
        "asset_count": len(value.asset_ids),
        "progress": progress_counts(counts),
        "allowed_actions": [a.value for a in batch_actions(value.state, progress=counts)],
        "promoted_asset_count": sum(1 for one in value.asset_ids if one in promoted),
        "parent_batch_id": None if value.parent_batch_id is None else str(value.parent_batch_id),
        "pre_label_run": None if pre_labeled is None else pre_label_run(pre_labeled),
        "modalities": list(modalities),
    }


def job(
    value: AnnotationJob,
    *,
    batch_id: UUID,
    batch_state: BatchState,
    pre_labeled: PreLabelRun | None = None,
) -> shapes.Job:
    """One segment of a batch. ``task_group_id`` and the per-asset map are absent.

    ``batch_state`` is not published here — ``BatchOut`` owns it — but nothing can
    be said about what this job may do without it: both of its actions need the
    batch open. The per-asset map stays unpublished and is still *read*, because
    ``complete`` is refined by whether every asset has settled.

    ``pre_labeled`` is the pre-labeling run this job shows, on the same
    terms ``batch``'s own field reads the batch's: a caller with no view of the
    queue passes nothing and ``pre_label_run`` is null.
    """
    return {
        "id": str(value.id),
        "batch_id": str(batch_id),
        "state": value.state.value,
        "assignee": value.assignee,
        "asset_count": len(value.progress),
        "allowed_actions": [
            a.value
            for a in job_actions(
                value.state, batch_state=batch_state, progress=value.progress.values()
            )
        ],
        "pre_label_run": None if pre_labeled is None else pre_label_run(pre_labeled),
    }


def pre_label_confirmation(value: PreLabelConfirmation) -> shapes.PreLabelConfirmation:
    """What one bulk confirmation of a job's pre-labeled frames moved, and what it passed over."""
    return {
        "job_id": str(value.job_id),
        "min_confidence": value.min_confidence,
        "confirmed": [str(asset_id) for asset_id in value.confirmed],
        "below_threshold": value.below_threshold,
        "unscored": value.unscored,
        "not_model_labeled": value.not_model_labeled,
    }


def asset_progress(asset_id: UUID, progress: AssetProgress) -> shapes.AssetProgress:
    """Where one asset of a job has got to."""
    return {"asset_id": str(asset_id), "progress": progress.value}


# --- annotations -------------------------------------------------------------


def geometry(value: Geometry) -> shapes.Geometry:
    """One shape, tagged by ``type``. Coordinates are the asset's own pixels,
    or metres in its camera's sensor frame for a 3D shape.

    Never normalized, at any surface — the domain's rule, and the one thing a
    caller reading a scaled-down preview has to know. ``match`` on the concrete
    class rather than on ``value.type``, so a variant added to the union without
    a projection is a mypy error here instead of a ``KeyError`` at a caller.
    """
    match value:
        case BboxGeometry():
            return {
                "type": "bbox",
                "x": value.x,
                "y": value.y,
                "width": value.width,
                "height": value.height,
            }
        case ObbGeometry():
            return {
                "type": "obb",
                "cx": value.cx,
                "cy": value.cy,
                "width": value.width,
                "height": value.height,
                "angle": value.angle,
            }
        case PolygonGeometry():
            return {"type": "polygon", "points": [list(p) for p in value.points]}
        case PolylineGeometry():
            polyline: shapes.PolylineGeometry = {
                "type": "polyline",
                "points": [list(p) for p in value.points],
            }
            if value.visibility is not None:
                polyline["visibility"] = [_vertex_visibility(v) for v in value.visibility]
            return polyline
        case KeypointsGeometry():
            keypoints: shapes.KeypointsGeometry = {
                "type": "keypoints",
                "points": [list(p) for p in value.points],
            }
            if value.visibility is not None:
                keypoints["visibility"] = [_vertex_visibility(v) for v in value.visibility]
            return keypoints
        case Polyline3DGeometry():
            path: shapes.Polyline3DGeometry = {
                "type": "polyline_3d",
                "points": [list(p) for p in value.points],
            }
            if value.visibility is not None:
                path["visibility"] = [_vertex_visibility(v) for v in value.visibility]
            return path
        case Cuboid3DGeometry():
            return {
                "type": "cuboid_3d",
                "center": list(value.center),
                "size": list(value.size),
                "yaw": value.yaw,
            }
        case MaskGeometry():
            return {"type": "mask", "size": list(value.size), "counts": value.counts}
        case ClassificationGeometry():
            return {"type": "classification_tag"}
        case _:
            assert_never(value)


def _vertex_visibility(value: VertexVisibility) -> Literal[0, 1, 2]:
    match value:
        case VertexVisibility.UNLABELED:
            return 0
        case VertexVisibility.OCCLUDED:
            return 1
        case VertexVisibility.VISIBLE:
            return 2


def annotation(value: Annotation) -> shapes.Annotation:
    """One label on one asset. ``schema_version`` is published on the way out only.

    A caller never sets it — the service stamps the batch's pinned version over
    whatever it was handed — but reading it back is how a caller knows which
    contract the label was judged against.
    """
    return {
        "id": str(value.id),
        "asset_id": str(value.asset_id),
        "label_class": value.label_class,
        "schema_version": value.schema_version,
        "geometry": geometry(value.geometry),
        "attributes": dict(value.attributes),
        "provenance": value.provenance,
        "model_ref": value.model_ref,
        "confidence": value.confidence,
        "job_id": None if value.job_id is None else str(value.job_id),
        "inference": None if value.inference is None else inference_provenance(value.inference),
    }


def inference_provenance(value: InferenceProvenance) -> shapes.InferenceProvenance:
    """How a model produced a label. A null field was not recorded."""
    return {
        "model_id": value.model_id,
        "model_revision": value.model_revision,
        "task": None if value.task is None else value.task.value,
        "prompt": None if value.prompt is None else value.prompt.value,
        "runtime": value.runtime,
        "minimum_confidence": value.minimum_confidence,
        "components": [inference_component(one) for one in value.components],
    }


def inference_component(value: InferenceComponent) -> shapes.InferenceComponent:
    """One stage of a composite pipeline, in the order it ran."""
    return {
        "role": value.role.value,
        "model_id": value.model_id,
        "model_revision": value.model_revision,
        "task": None if value.task is None else value.task.value,
        "prompt": None if value.prompt is None else value.prompt.value,
        "runtime": value.runtime,
        "parameters": dict(value.parameters),
    }


def proposal_origin(value: ProposalOrigin) -> shapes.ProposalOrigin:
    """What a proposal set was made against: sent back unchanged to accept from it."""
    return {
        "job_id": str(value.job_id),
        "asset_id": str(value.asset_id),
        "content_hash": value.content_hash,
        "schema_version": value.schema_version,
        "connection_id": str(value.connection_id),
        "model_id": value.model_id,
        "model_revision": value.model_revision,
        "model_ref": value.model_ref,
        "prompt": value.prompt.value,
        "task": None if value.task is None else value.task.value,
        "runtime": value.runtime,
        "components": [
            {
                "connection_id": str(one.connection_id),
                "component": inference_component(one.component),
            }
            for one in value.components
        ],
        "minimum_confidence": value.minimum_confidence,
        "class_minimum_confidence": (
            None if value.class_minimum_confidence is None else dict(value.class_minimum_confidence)
        ),
        "phrases": None if value.phrases is None else dict(value.phrases),
    }


def proposal_set(value: ProposalSet) -> shapes.ProposalSet:
    """What a model proposed for one asset, nothing of it stored. Geometry is in native pixels."""
    return {
        "origin": proposal_origin(value.origin),
        "proposals": [
            {
                "id": str(one.id),
                "label_class": one.label_class,
                "label": one.label,
                "confidence": one.confidence,
                "geometry": geometry(one.geometry),
                "task": None if one.task is None else one.task.value,
                "mask_confidence": one.mask_confidence,
            }
            for one in value.proposals
        ],
        "plan": pre_label_plan(value.plan),
        "regions_discarded": value.regions_discarded,
        "regions_out_of_bounds": value.regions_out_of_bounds,
        "regions_already_tagged": value.regions_already_tagged,
        "instances_unsegmented": value.instances_unsegmented,
        "already_labeled": [str(one) for one in value.already_labeled],
    }


def pipeline_validation(value: ValidatedPipeline) -> shapes.PipelineValidation:
    """A pipeline every check passed: its content-derived id, and what each stage runs."""
    return {
        "pipeline_id": value.pipeline_id,
        "prompt": value.composite.prompt.value,
        "produces": sorted(shape.value for shape in value.composite.produces),
        "stages": [
            {
                "id": stage.id,
                "role": stage.role.value,
                "connection_id": str(connection.id),
                "model_id": connection.model_id,
                "model_revision": connection.model_revision,
            }
            for stage, connection in zip(value.spec.stages, value.connections, strict=True)
        ],
    }


def proposal_acceptance(value: ProposalAcceptance) -> shapes.ProposalAcceptance:
    """What an acceptance stored, and how many selected proposals were already stored."""
    return {
        "written": [annotation(one) for one in value.written],
        "already_accepted": value.already_accepted,
    }


def track_proposal_set(value: TrackProposalSet) -> shapes.TrackProposalSet:
    """The tracks a detector run proposed over a range, nothing of it stored."""
    origin = value.origin
    return {
        "origin": {
            "job_id": str(origin.job_id),
            "source_id": str(origin.sequence.source_id),
            "start": origin.sequence.start,
            "end": origin.sequence.end,
            "schema_version": origin.schema_version,
            "connection_id": str(origin.connection_id),
            "model_id": origin.model_id,
            "model_revision": origin.model_revision,
            "model_ref": origin.model_ref,
            "prompt": origin.prompt.value,
            "runtime": origin.runtime,
            "mode": origin.mode.value,
            "algorithm": origin.algorithm,
            "parameters": {
                "iou_threshold": origin.parameters.iou_threshold,
                "max_gap": origin.parameters.max_gap,
                "minimum_track_length": origin.parameters.minimum_track_length,
            },
            "minimum_confidence": origin.minimum_confidence,
        },
        "tracks": [
            {
                "id": str(one.id),
                "label_class": one.label_class,
                "frames": [
                    {
                        "occurrence_id": str(frame.occurrence_id),
                        "position": frame.position,
                        "asset_id": str(frame.asset_id),
                        "content_hash": frame.content_hash,
                        "annotation_id": str(frame.annotation_id),
                        "geometry": geometry(frame.geometry),
                        "confidence": frame.confidence,
                        "label": frame.label,
                    }
                    for frame in one.frames
                ],
            }
            for one in value.tracks
        ],
        "frames_run": value.frames_run,
        "stopped_at": value.stopped_at,
        "stopped_progress": (
            None if value.stopped_progress is None else value.stopped_progress.value
        ),
        "detections_discarded": value.detections_discarded,
        "detections_out_of_bounds": value.detections_out_of_bounds,
        "detections_unlinked": value.detections_unlinked,
    }


def track_proposal_run(run_id: UUID, value: TrackProposalSet) -> shapes.TrackProposalRun:
    """A tracking run's proposed tracks, with the run's id to read them again by."""
    return {"run_id": str(run_id), **track_proposal_set(value)}


def track_proposal_origin_from(raw: Mapping[str, Any]) -> TrackProposalOrigin:
    """A proposal set's `origin`, read back. Raises `ValueError` if it does not parse."""
    fields = dict(raw)
    try:
        sequence = {key: fields.pop(key) for key in ("source_id", "start", "end")}
    except KeyError as exc:
        raise ValueError(f"the origin has no {exc.args[0]}") from None
    return TrackProposalOrigin.model_validate({**fields, "sequence": sequence})


def track_proposals_from(raw: Sequence[Mapping[str, Any]]) -> list[TrackProposal]:
    """A proposal set's `tracks`, read back. Raises `ValueError` if one does not parse."""
    return [TrackProposal.model_validate(one) for one in raw]


def track_proposal_acceptance(value: TrackProposalAcceptance) -> shapes.TrackProposalAcceptance:
    """What accepting proposed tracks stored, and how many were already stored."""
    return {
        "tracks": [track(one) for one in value.tracks],
        "annotations_written": value.annotations_written,
        "already_accepted": value.already_accepted,
    }


def annotations_deleted(count: int) -> shapes.AnnotationsDeleted:
    """What deleting annotations removed. **Surface-defined**: REST answers 204."""
    return {"deleted": count}


# --- datasets ----------------------------------------------------------------


def frame_occurrence(value: FrameOccurrence) -> shapes.FrameOccurrence:
    """One position of a sequence source, and the asset that position decoded to."""
    return {
        "id": str(value.id),
        "source_id": str(value.source_id),
        "position": value.position,
        "timestamp": value.timestamp,
        "asset_id": str(value.asset_id),
    }


def track_observation(value: ObservedFrame) -> shapes.TrackObservation:
    """One occurrence a track observes, and the annotation drawn there."""
    return {
        "occurrence_id": str(value.occurrence_id),
        "position": value.position,
        "timestamp": value.timestamp,
        "asset_id": str(value.asset_id),
        "annotation_id": str(value.annotation_id),
    }


def track(value: TrackDetail) -> shapes.Track:
    """A track and its observations, in position order."""
    return {
        "id": str(value.track.id),
        "source_id": str(value.track.source_id),
        "label_class": value.track.label_class,
        "external_id": value.track.external_id,
        "observations": [track_observation(frame) for frame in value.observations],
        "geometry_kind": None if value.geometry_kind is None else value.geometry_kind.value,
    }


def track_status(value: TrackStatus) -> shapes.TrackStatus:
    """How far one batch's work on a track's observed assets has got. Derived per read."""
    return {
        "track_id": str(value.track_id),
        "batch_id": str(value.batch_id),
        "progress": progress_counts(value.progress),
        "outside": value.outside,
        "settled": value.settled,
    }


def track_split(kept: TrackDetail, created: TrackDetail) -> shapes.TrackSplit:
    """The shortened track, and the new one holding the cut-off observations."""
    return {"kept": track(kept), "created": track(created)}


def track_deletion(track_id: UUID, annotations_deleted: int) -> shapes.TrackDeletion:
    """What deleting a track removed. **Surface-defined**: REST answers 204."""
    return {"track_id": str(track_id), "annotations_deleted": annotations_deleted}


def class_count(value: ClassCount) -> shapes.ClassCount:
    """How much of one class a dataset holds — both totals, deliberately.

    A thousand labels over a thousand images and the same thousand over ten are
    the same ``annotations`` and a very different dataset.
    """
    return {
        "label_class": value.label_class,
        "annotations": value.annotations,
        "assets": value.assets,
    }


def dataset_stats(value: DatasetStats) -> shapes.DatasetStats:
    """What is in the trunk right now. Derived per call; a release freezes its own.

    ``classes`` rather than the domain's ``per_class``, matching the wire model:
    a class the schema declares but nobody used is **absent**, so this is what
    was counted and not what could be.
    """
    return {
        "dataset_id": str(value.dataset_id),
        "asset_count": value.asset_count,
        "annotated_asset_count": value.annotated_asset_count,
        "annotation_count": value.annotation_count,
        "sequenced_asset_count": value.sequenced_asset_count,
        "group_labelled_asset_count": value.group_labelled_asset_count,
        "classes": [class_count(c) for c in value.per_class],
    }


def project_stats(value: ProjectStats) -> shapes.ProjectStats:
    """Everything the project holds, ingested or not; ``dataset_stats`` counts the trunk."""
    return {
        "project_id": str(value.project_id),
        "asset_count": value.asset_count,
        "annotated_asset_count": value.annotated_asset_count,
        "annotation_count": value.annotation_count,
        "class_count": value.class_count,
        "annotated_pct": value.annotated_fraction * 100,
        "classes": [class_count(c) for c in value.per_class],
        "last_ingest_at": None if value.last_ingest_at is None else _moment(value.last_ingest_at),
    }


def dataset_asset(
    value: Asset,
    *,
    annotation_count: int,
    label_classes: Iterable[str],
    class_counts: Iterable[tuple[str, int]],
    promoted_at: datetime | None,
    promoted_by_batch_id: UUID | None,
    release_tags: Iterable[str],
) -> shapes.DatasetAsset:
    """One trunk member: the asset, its labels summarised, and where it came from."""
    return {
        **asset(value),
        "annotation_count": annotation_count,
        "label_classes": list(label_classes),
        "class_counts": [{"label_class": n, "annotations": c} for n, c in class_counts],
        "promoted_at": None if promoted_at is None else _moment(promoted_at),
        "promoted_by_batch_id": None if promoted_by_batch_id is None else str(promoted_by_batch_id),
        "release_tags": list(release_tags),
    }


def split_assignment(value: SplitAssignment) -> shapes.SplitAssignment:
    """The asset ids in each fold of a release's recipe."""
    return {
        "train": [str(i) for i in value.train],
        "val": [str(i) for i in value.val],
        "test": [str(i) for i in value.test],
    }


def dataset_change(value: DatasetChange) -> shapes.DatasetChange:
    """One entry in the trunk's append-only log.

    ``operation`` stays an open string, as on the domain model: an entry written
    by a later build must still be readable by this one.
    """
    return {
        "id": str(value.id),
        "dataset_id": str(value.dataset_id),
        "operation": value.operation,
        "subject_ids": [str(one) for one in value.subject_ids],
        "actor": value.actor,
        "occurred_at": _moment(value.occurred_at),
    }


def dataset_asset_removal(
    dataset_id: UUID, asset_id: UUID, *, removed: bool
) -> shapes.DatasetAssetRemoval:
    """Whether removing an asset changed the trunk. **Surface-defined**: REST answers 204."""
    return {"dataset_id": str(dataset_id), "asset_id": str(asset_id), "removed": removed}


# --- releases, exports and formats -------------------------------------------


def split_recipe(value: SplitRecipe) -> shapes.SplitRecipe:
    """How a release is cut for training."""
    return {
        "train": value.train,
        "val": value.val,
        "test": value.test,
        "seed": value.seed,
        "group_by": None if value.group_by is None else value.group_by.value,
        "block_size": value.block_size,
    }


def split_preview(value: SplitPreview) -> shapes.SplitPreview:
    """A split cut over the dataset as it stands: provisional, and not a release."""
    return {
        "dataset_id": str(value.dataset_id),
        "project_id": str(value.project_id),
        "schema_version": value.schema_version,
        "asset_count": value.asset_count,
        "annotation_count": value.annotation_count,
        "unreviewed_asset_count": value.unreviewed_asset_count,
        "report": split_report(value.report),
        "evidence_revision": value.evidence_revision,
        "token": value.token,
        "token_reason": value.token_reason,
    }


def split_preview_member(value: PreviewMember) -> shapes.SplitPreviewMember:
    """One member of a split preview; the ids its unit does not have are null."""
    if isinstance(value, FileEntryMember | DerivedSampleMember):
        raise TypeError(f"a split preview has no {value.unit} member")
    annotation = value if isinstance(value, AnnotationMember) else None
    occurrence = value if isinstance(value, OccurrenceMember) else None
    return {
        "asset_id": str(value.asset_id),
        "fold": value.fold,
        "annotation_id": None if annotation is None else str(annotation.annotation_id),
        "label_class": None if annotation is None else annotation.label_class,
        "occurrence_id": None if occurrence is None else str(occurrence.occurrence_id),
        "source_id": None if occurrence is None else str(occurrence.source_id),
        "position": None if occurrence is None else occurrence.position,
    }


def split_preview_member_page(value: PreviewMemberPage) -> shapes.SplitPreviewMemberPage:
    """One page of a split preview's members; ``total`` counts them all."""
    return {
        "unit": value.unit.value,
        "items": [split_preview_member(one) for one in value.items],
        "total": value.total,
    }


def split_balance(value: SplitBalance) -> shapes.SplitBalance:
    """The support of every declared or labelled class in each fold."""

    def cell(one: SplitClassCell) -> shapes.SplitClassCell:
        return {
            "annotations": one.annotations,
            "assets": one.assets,
            "prevalence": one.prevalence,
        }

    def imbalance(one: SplitImbalance) -> shapes.SplitImbalance:
        return {
            "ratio": one.ratio,
            "present_ratio": one.present_ratio,
            "absent": list(one.absent),
            "reason": one.reason,
        }

    def population(one: SplitFoldPopulation) -> shapes.SplitFoldPopulation:
        return {
            "assets": one.assets,
            "labeled": one.labeled,
            "negatives": one.negatives,
            "unreviewed": one.unreviewed,
            "eligible": one.eligible,
            "reason": one.reason,
            "annotation_imbalance": imbalance(one.annotation_imbalance),
            "asset_imbalance": imbalance(one.asset_imbalance),
        }

    return {
        "classes": [
            {
                "name": one.name,
                "declared": one.declared,
                "train": cell(one.train),
                "val": cell(one.val),
                "test": cell(one.test),
            }
            for one in value.classes
        ],
        "train": population(value.train),
        "val": population(value.val),
        "test": population(value.test),
    }


def split_report(value: SplitReport) -> shapes.SplitReport:
    """What a release's recipe cut: per fold, and the warnings that go with it."""

    def fold(one: SplitFoldReport) -> shapes.SplitFoldReport:
        return {
            "assets": one.assets,
            "units": one.units,
            "groups": one.groups,
            "annotations": dict(one.annotations),
            "requested": one.requested,
            "actual": one.actual,
        }

    def warning(one: SplitWarning) -> shapes.SplitWarning:
        return {"code": one.code, "message": one.message}

    return {
        "recipe": split_recipe(value.recipe),
        "assets": value.assets,
        "train": fold(value.train),
        "val": fold(value.val),
        "test": fold(value.test),
        "merged_by_content": value.merged_by_content,
        "bridged_labels": value.bridged_labels,
        "unlabelled_assets": value.unlabelled_assets,
        "warnings": [warning(one) for one in value.warnings],
        "balance": split_balance(value.balance),
    }


def release(value: Release) -> shapes.Release:
    """A published snapshot of a dataset."""
    return {
        "id": str(value.id),
        "dataset_id": str(value.dataset_id),
        "tag": value.tag,
        "manifest_hash": value.manifest_hash,
        "schema_version": value.schema_version,
        "asset_count": value.asset_count,
        "annotation_count": value.annotation_count,
        "split": None if value.split is None else split_recipe(value.split),
        "unreviewed_asset_count": value.unreviewed_asset_count,
        "excluded_estimated_depth_count": value.excluded_estimated_depth_count,
        "created_at": _moment(value.created_at),
        "visionset_version": value.visionset_version,
    }


def token(value: Any) -> shapes.Token:
    """A token as a program reads it: the name and its lifetime, never a secret or a digest."""
    return {
        "name": value.name,
        "created_at": _moment(value.created_at),
        "revoked_at": None if value.revoked_at is None else _moment(value.revoked_at),
    }


def release_verification(value: ReleaseVerification) -> shapes.ReleaseVerification:
    """The result of re-hashing everything a release names. ``ok`` is derived."""
    return {
        "release_id": str(value.release_id),
        "manifest_hash": value.manifest_hash,
        "manifest_intact": value.manifest_intact,
        "ok": value.ok,
        "checked": value.checked,
        "missing": list(value.missing),
        "corrupt": list(value.corrupt),
        "cache_mismatches": list(value.cache_mismatches),
    }


def quality_report(value: QualityReport) -> shapes.QualityReport:
    """The quality report for a dataset, a release or a release for one target."""

    def issue(one: QualityIssue) -> shapes.QualityIssue:
        return {
            "code": one.code,
            "severity": one.severity.value,
            "scope": one.scope.value,
            "message": one.message,
            "remedy": one.remedy,
            "count": one.count,
            "evidence": list(one.evidence),
            "evidence_total": one.evidence_total,
            "truncated": one.truncated,
            "enforced": one.enforced,
            "guard": one.guard,
            "consent": one.consent,
        }

    return {
        "version": value.version,
        "scope": value.scope.value,
        "subject_id": value.subject_id,
        "format": value.format,
        "target": value.target,
        "assets": value.assets,
        "issues": [issue(one) for one in value.issues],
        "counts": {
            "blocking": value.counts.blocking,
            "warning": value.counts.warning,
            "info": value.counts.info,
        },
        "class_counts": [class_count(one) for one in value.class_counts],
        "truncated": value.truncated,
        "limits": {"evidence_per_issue": value.limits.evidence_per_issue},
    }


def _unmeasured(value: UnmeasuredCounts) -> shapes.UnmeasuredCounts:
    return {
        "missing_media": value.missing_media,
        "unsupported_bit_depth": value.unsupported_bit_depth,
        "undecodable": value.undecodable,
    }


def image_measurement_run(value: ImageMeasurementRun) -> shapes.ImageMeasurementRun:
    """One measuring pass: the background job's result, and what the CLI and MCP print."""
    return {
        "dataset_id": str(value.dataset_id),
        "revision": value.revision,
        "images": value.images,
        "reused": value.reused,
        "measured": value.measured,
        "unmeasured": _unmeasured(value.unmeasured),
        "remaining": value.remaining,
        "stopped_early": value.stopped_early,
    }


def image_measurement_status(value: ImageMeasurementStatus) -> shapes.ImageMeasurementStatus:
    """How much of a dataset has kept measurements, and its latest background pass."""
    return {
        "dataset_id": str(value.dataset_id),
        "revision": value.revision,
        "version": value.version,
        "images": value.images,
        "measured": value.measured,
        "missing_media": value.missing_media,
        "unsupported_bit_depth": value.unsupported_bit_depth,
        "unmeasured": value.unmeasured,
        "job": None if value.job is None else background_job(value.job),
    }


def image_signal(one: ImageSignal) -> shapes.ImageSignal:
    return {
        "code": one.code,
        "severity": one.severity.value,
        "message": one.message,
        "remedy": one.remedy,
        "count": one.count,
        "evidence": [
            {"asset_id": row.asset_id, "measured": row.measured, "threshold": row.threshold}
            for row in one.evidence
        ],
        "truncated": one.truncated,
    }


def image_signal_thresholds(value: ImageSignalThresholds) -> shapes.ImageSignalThresholds:
    return {
        "min_short_edge": value.min_short_edge,
        "max_aspect_ratio": value.max_aspect_ratio,
        "min_sharpness": value.min_sharpness,
        "min_brightness": value.min_brightness,
        "max_brightness": value.max_brightness,
        "max_clipped_fraction": value.max_clipped_fraction,
        "min_contrast": value.min_contrast,
    }


def image_signal_report(value: ImageSignalReport) -> shapes.ImageSignalReport:
    """The image signals of a dataset's trunk: measured facts, never defects."""

    return {
        "version": value.version,
        "subject_id": value.subject_id,
        "assets": value.assets,
        "measured": value.measured,
        "unmeasured": _unmeasured(value.unmeasured),
        "skipped": value.skipped,
        "flagged": value.flagged,
        "thresholds": image_signal_thresholds(value.thresholds),
        "signals": [image_signal(one) for one in value.signals],
        "truncated": value.truncated,
        "limits": {"evidence_per_issue": value.limits.evidence_per_issue},
    }


def missing_annotation_report(value: MissingAnnotationReport) -> shapes.MissingAnnotationReport:
    """Objects a model found that no label covers, ranked: suggestions, never written.

    **Surface-defined**: no route publishes it.
    """
    limits = value.thresholds
    return {
        "version": value.version,
        "subject_id": value.subject_id,
        "labeled_assets": value.labeled_assets,
        "reviewed_empty_assets": value.reviewed_empty_assets,
        "unreviewed_assets": value.unreviewed_assets,
        "models": list(value.models),
        "predictions": value.predictions,
        "negatives": value.negatives,
        "ignored_regions": value.ignored_regions,
        "thresholds": {
            "min_confidence": limits.min_confidence,
            "class_confidence": dict(sorted(limits.class_confidence.items())),
            "match_iou": limits.match_iou,
            "duplicate_iou": limits.duplicate_iou,
            "region_cover": limits.region_cover,
            "min_area": limits.min_area,
        },
        "tally": {
            "below_confidence": value.tally.below_confidence,
            "rejected_geometry": value.tally.rejected_geometry,
            "suppressed": value.tally.suppressed,
            "on_unreviewed": value.tally.on_unreviewed,
            "matched": value.tally.matched,
            "class_mismatch": value.tally.class_mismatch,
            "ignored": value.tally.ignored,
        },
        "count": value.count,
        "missing_count": value.missing_count,
        "negative_count": value.negative_count,
        "suggestions": [
            {
                "kind": one.kind.value,
                "score": one.score,
                "model": one.model,
                "prediction_id": str(one.prediction_id),
                "asset_id": str(one.asset_id),
                "unit_id": str(one.unit_id),
                "label_class": one.label_class,
                "bbox": {
                    "type": "bbox",
                    "x": one.bbox.x,
                    "y": one.bbox.y,
                    "width": one.bbox.width,
                    "height": one.bbox.height,
                },
                "confidence": one.confidence,
                "overlap": one.overlap,
                "reason": one.reason,
            }
            for one in value.suggestions
        ],
        "truncated": value.truncated,
        "limits": {"evidence_per_issue": value.limits.evidence_per_issue},
    }


def review_queue(value: ReviewQueue) -> shapes.ReviewQueue:
    """Supplied review candidates ranked for a person: a ranking, never a change."""
    given = value.parameters
    return {
        "version": value.version,
        "subject_id": value.subject_id,
        "parameters": {
            "size": given.size,
            "weights": {
                "uncertainty": given.weights.uncertainty,
                "diversity": given.weights.diversity,
                "coverage": given.weights.coverage,
            },
            "seed": given.seed,
            "uncertainty": given.uncertainty.value,
            "max_per_class": given.max_per_class,
            "max_per_sequence": given.max_per_sequence,
        },
        "note": value.note,
        "workspace_revision": value.workspace_revision,
        "evidence_revision": value.evidence_revision,
        "sources": [
            {
                "name": one.name,
                "version": one.version,
                "subject_id": one.subject_id,
                "count": one.count,
                "listed": one.listed,
                "truncated": one.truncated,
            }
            for one in value.sources
        ],
        "embedding_model": None
        if value.embedding_model is None
        else embedding_model(value.embedding_model),
        "vectors": value.vectors,
        "vector_reason": value.vector_reason,
        "candidates": value.candidates,
        "gone": value.gone,
        "reviewed_excluded": value.reviewed_excluded,
        "eligible": value.eligible,
        "reopened": value.reopened,
        "queued": value.queued,
        "remaining": value.remaining,
        "held_by_quota": value.held_by_quota,
        "ties": value.ties,
        "uncertainty_sources": dict(value.uncertainty_sources),
        "items": [
            {
                "rank": one.rank,
                "key": one.key,
                "kind": one.kind,
                "unit_id": str(one.unit_id),
                "asset_id": str(one.asset_id),
                "annotation_id": None if one.annotation_id is None else str(one.annotation_id),
                "annotation_revision": one.annotation_revision,
                "sequence_id": None if one.sequence_id is None else str(one.sequence_id),
                "label_class": one.label_class,
                "model": one.model,
                "score": one.score,
                "components": {
                    "uncertainty": one.components.uncertainty,
                    "diversity": one.components.diversity,
                    "coverage": one.components.coverage,
                },
                "uncertainty": one.uncertainty,
                "uncertainty_source": one.uncertainty_source.value,
                "distance": one.distance,
                "distance_basis": None if one.distance_basis is None else one.distance_basis.value,
                "adds_class": one.adds_class,
                "adds_group": one.adds_group,
                "tied": one.tied,
                "reopened": one.reopened,
                "reason": one.reason,
                "evidence": one.evidence,
            }
            for one in value.items
        ],
    }


def suspect_annotation_report(value: SuspectAnnotationReport) -> shapes.SuspectAnnotationReport:
    """Reviewed labels evidence says may be wrong, ranked: suspicions, never confirmed errors."""
    limits = value.thresholds
    return {
        "version": value.version,
        "subject_id": value.subject_id,
        "annotations": value.annotations,
        "unreviewed": value.unreviewed,
        "unmeasured": value.unmeasured,
        "models": list(value.models),
        "predictions": value.predictions,
        "thresholds": {
            "min_confidence": limits.min_confidence,
            "match_iou": limits.match_iou,
            "geometry_iou": limits.geometry_iou,
            "duplicate_iou": limits.duplicate_iou,
        },
        "count": value.count,
        "class_count": value.class_count,
        "geometry_count": value.geometry_count,
        "duplicate_count": value.duplicate_count,
        "flagged": value.flagged,
        "findings": [
            {
                "kind": one.kind.value,
                "score": one.score,
                "annotation_id": str(one.annotation_id),
                "asset_id": str(one.asset_id),
                "unit_id": str(one.unit_id),
                "label_class": one.label_class,
                "related_id": str(one.related_id),
                "related_class": one.related_class,
                "model": one.model,
                "iou": one.iou,
                "confidence": one.confidence,
                "reason": one.reason,
            }
            for one in value.findings
        ],
        "truncated": value.truncated,
        "limits": {"evidence_per_issue": value.limits.evidence_per_issue},
    }


def backup_summary(value: BackupSummary) -> shapes.BackupSummary:
    """What one workspace backup wrote. **Surface-defined**: no route backs up."""
    return {
        "path": value.path,
        "format_version": value.format_version,
        "visionset_version": value.visionset_version,
        "created_at": _moment(value.created_at),
        "files": value.files,
        "bytes": value.bytes,
        "missing": list(value.missing),
        "missing_previews": list(value.missing_previews),
    }


def workspace_verification(value: WorkspaceVerification) -> shapes.WorkspaceVerification:
    """What verifying a backup or a workspace found. **Surface-defined**; ``ok`` is derived."""
    return {
        "subject": value.subject.value,
        "ok": value.ok,
        "format_version": value.format_version,
        "files_checked": value.files_checked,
        "missing": list(value.missing),
        "mismatched": list(value.mismatched),
        "unexpected": list(value.unexpected),
        "database": value.database,
    }


def initialized_workspace(path: str, name: str) -> shapes.InitializedWorkspace:
    """The workspace one `init_workspace` call made. **Surface-defined**: no route creates one."""
    return {"path": path, "name": name}


def restore_summary(value: RestoreSummary) -> shapes.RestoreSummary:
    """What one restore wrote. **Surface-defined**: no route restores."""
    return {
        "path": value.path,
        "format_version": value.format_version,
        "files": value.files,
        "bytes": value.bytes,
        "migrates_on_open": value.migrates_on_open,
        "missing": list(value.missing),
        "mismatched": list(value.mismatched),
        "missing_previews": list(value.missing_previews),
    }


def workspace_check(value: WorkspaceCheck) -> shapes.WorkspaceCheck:
    """What this build would do with a workspace. **Surface-defined**; ``opens`` is derived."""
    return {
        "path": value.path,
        "outcome": value.outcome.value,
        "opens": value.opens,
        "format_version": value.format_version,
        "latest_format_version": value.latest_format_version,
        "differences": list(value.differences),
        "repairs": list(value.repairs),
        "blockers": list(value.blockers),
        "refusal": value.refusal,
    }


def recovery_summary(value: RecoverySummary) -> shapes.RecoverySummary:
    """What one recovery wrote. **Surface-defined**: no route recovers."""
    return {
        "path": value.path,
        "source_format_version": value.source_format_version,
        "format_version": value.format_version,
        "repairs": list(value.repairs),
        "files": value.files,
        "bytes": value.bytes,
    }


def export_format(value: Exporter) -> shapes.ExportFormat:
    """One installed exporter, with the capabilities it declares."""
    return {
        "name": value.format_name,
        "lossy": value.lossy,
        # Sorted, because a set has no order and a wire shape must: two calls to
        # one build have to agree, and a client diffing them should see nothing.
        "geometries": sorted(one.value for one in value.supported_geometries),
        # Beside them rather than merged in: a caller reading `geometries:
        # ["bbox"]` off yolov5-yaml would conclude a polygon is not written, and a
        # polygon is written.
        "degraded_geometries": sorted(one.value for one in value.degraded_geometries),
        "modalities": sorted(supported_modalities_of(value)),
        "targets": sorted(one.name for one in value.targets),
        "depth": None if (writing := depth_writing_of(value)) is None else writing.value,
    }


def format_evidence(value: Evidence) -> shapes.FormatEvidence:
    """One recorded test behind a format's verification status."""
    return {
        "kind": value.kind,
        "test": value.test,
        "gate": value.gate,
        "reader": value.reader,
        "external": value.external,
        "requires": value.requires,
    }


def format_matrix_row(value: MatrixRow) -> shapes.FormatMatrixRow:
    """One installed plugin in one direction: what it carries and what proves it."""
    return {
        "format": value.format,
        "direction": value.direction,
        "availability": value.availability,
        "aliases": list(value.aliases),
        "task": value.task,
        "dialects": list(value.dialects),
        "geometries": list(value.geometries),
        "degraded_geometries": list(value.degraded_geometries),
        "unsupported_geometries": list(value.unsupported_geometries),
        "modalities": list(value.modalities),
        "targets": list(value.targets),
        "lossy": value.lossy,
        "status": value.status,
        "evidence": [format_evidence(one) for one in value.evidence],
        "notes": value.notes,
        "depth": value.depth,
    }


def format_matrix(value: FormatMatrix) -> shapes.FormatMatrix:
    """Every installed plugin, once per direction, with its verification status."""
    return {
        "descriptor_version": value.descriptor_version,
        "items": [format_matrix_row(row) for row in value.rows],
        "total": len(value.rows),
    }


def runtime_decision(value: RuntimeDecision) -> shapes.RuntimeDecision:
    """Whether a model may run on this machine's local runtime, and if not why."""
    return {"supported": value.supported, "code": value.code, "reason": value.reason}


def runtime_profile(value: RuntimeProfile) -> shapes.RuntimeProfile:
    """This machine's local inference runtime: platform, versions, tier and devices."""
    return {
        "tier": value.tier,
        "platform": value.system,
        "architecture": value.machine,
        "platform_label": value.label,
        "python": value.python_version,
        "implementation": value.implementation,
        "versions": dict(value.versions),
        "devices": None if value.enumerated is None else list(value.enumerated),
        "device_probe": {
            "status": value.probe,
            "cuda_visible_devices": value.cuda_visible_devices,
            "devices": [
                {
                    "id": one.id,
                    "kind": one.kind,
                    "index": one.index,
                    "name": one.name,
                    "memory_bytes": one.memory_bytes,
                    "uuid": one.uuid,
                }
                for one in value.device_details
            ],
        },
        "reasons": [{"code": one.code, "message": one.message} for one in value.reasons],
    }


def offers(values: tuple[ServedCapability, ...]) -> list[shapes.Offer]:
    """Each question a model answers, whole: the list every task filter reads."""
    return [
        {
            "task": one.task.value,
            "prompt": one.prompt.value,
            "produces": sorted(shape.value for shape in one.produces),
            "modality": one.modality,
        }
        for one in values
    ]


def curated_model(
    value: Provider, entry: CuratedModel, profile: RuntimeProfile
) -> shapes.CuratedModel:
    """One checkpoint a driver offers by name, with what the shared cache holds of it."""
    cache = curated_cache_of(value, entry)
    return {
        "provider_id": value.provider_id,
        "model_id": entry.model_id,
        "model_revision": entry.model_revision,
        "family": entry.family,
        "capability": legacy_capability(value.families[entry.family]).value,
        "hint": entry.hint,
        "access_note": entry.access_note,
        "access_url": entry.access_url,
        "runtime": runtime_decision(
            catalog_decision(
                value.provider_id,
                entry.family,
                profile=profile,
                capability=legacy_capability(value.families[entry.family]).value,
                model_id=entry.model_id,
                revision=entry.model_revision,
            )
        ),
        "admission": {
            "state": entry.admission.state.value,
            "reason": entry.admission.reason,
        },
        "weights_cache": None if cache is None else weights_cache(cache),
        "bytes_needed": None if cache is None else cache.bytes_needed,
    }


def provider(value: Provider, profile: RuntimeProfile) -> shapes.Provider:
    """One installed inference driver: its families, and the checkpoints it offers by name.

    Each family and each curated checkpoint carries the runtime's decision for it
    on this machine, so a client can say why a model cannot run before offering it.
    """
    return {
        "provider_id": value.provider_id,
        "families": {
            family: legacy_capability(declared).value
            for family, declared in sorted(value.families.items())
        },
        "runtime": {
            family: runtime_decision(
                catalog_decision(
                    value.provider_id,
                    family,
                    profile=profile,
                    capability=legacy_capability(declared).value,
                )
            )
            for family, declared in sorted(value.families.items())
        },
        "offers": {
            family: offers(declared.offers) for family, declared in sorted(value.families.items())
        },
        "curated": [
            curated_model(value, entry, profile)
            for entry in value.curated
            if entry.family in value.families
        ],
    }


def provider_listing(
    providers: Mapping[str, Provider], profile: RuntimeProfile
) -> shapes.ProviderListing:
    """Every installed driver, sorted by id, beside this machine's runtime profile."""
    items = [provider(providers[provider_id], profile) for provider_id in sorted(providers)]
    return {"items": items, "total": len(items), "runtime": runtime_profile(profile)}


def preprocessing_hints(value: PreprocessingHints) -> shapes.PreprocessingHints:
    """What a target's trainer expects of its images. Hints, never requirements."""
    return {
        "recommended_size": None
        if value.recommended_size is None
        else list(value.recommended_size),
        "recommended_strategy": (
            None if value.recommended_strategy is None else value.recommended_strategy.value
        ),
        "trainer_resizes": value.trainer_resizes,
        "augmentation_common": value.augmentation_common,
    }


def export_target(value: ExportTarget, exporter: Exporter) -> shapes.ExportTarget:
    """One model a person can train on, flattened with the format that writes for it.

    ``format`` is the exporter's own name rather than a nested format row, so
    the catalog answers "which format does this target resolve to" in one read
    and a surface never has to join two listings.
    """
    return {
        "name": value.name,
        "label": value.label,
        "family": value.family.value,
        "format": exporter.format_name,
        "tasks": sorted(one.value for one in value.tasks),
        "geometries": sorted(one.value for one in value.supported_geometries),
        "hints": preprocessing_hints(value.hints),
        "depth": value.carries_depth,
    }


def export_targets(installed: Mapping[str, Exporter]) -> list[shapes.ExportTarget]:
    """The whole catalog, in name order, derived from what is installed."""
    return sorted(
        (
            export_target(target, exporter)
            for exporter in installed.values()
            for target in exporter.targets
        ),
        key=lambda row: str(row["name"]),
    )


def class_compatibility(value: ClassCompatibility) -> shapes.ClassCompatibility:
    """One class of a release, judged against one format."""
    return {
        "label_class": value.label_class,
        "geometry": value.geometry.value,
        # `status`, not a `supported` boolean: that answers "written intact?" and
        # reads as "written at all?". Three values say which is which, and the two
        # derived booleans stay off the wire so a client cannot be handed a pair
        # that disagree.
        "status": value.status.value,
        "annotations": value.annotations,
        "assets": value.assets,
        "reason": value.reason,
        "cropped_by": None if value.cropped_by is None else value.cropped_by.value,
        "augmented_by": value.augmented_by,
    }


def class_selection(value: ClassSelectionAccounting) -> shapes.ClassSelection:
    """The classes an export was asked to keep or remove, and what that removed."""
    return {
        "include": list(value.include),
        "exclude": list(value.exclude),
        "exported_classes": list(value.exported_classes),
        "excluded_classes": [
            {"name": one.name, "annotations": one.annotations, "assets": one.assets}
            for one in value.excluded_classes
        ],
        "removed_annotations": value.removed_annotations,
        "affected_assets": value.affected_assets,
        "removed_tracks": value.removed_tracks,
    }


def export_compatibility(value: ExportCompatibility) -> shapes.ExportCompatibility:
    """What a format would drop from a release. The same document on all three
    surfaces — attached to a refusal, carried on a result, written into the
    output. ``class_selection`` is absent, not null, from an export of every
    class, as it is from the report the export writes."""
    document: shapes.ExportCompatibility = {
        "release_id": str(value.release_id),
        "format": value.format_name,
        "target": value.target,
        "compatible": value.compatible,
        "format_is_lossy": value.format_is_lossy,
        "consent_required": value.consent_required,
        "refusal": value.refusal,
        "excluded_annotations": value.excluded_annotations,
        "excluded_assets": value.excluded_assets,
        "degraded_annotations": value.degraded_annotations,
        "degraded_assets": value.degraded_assets,
        "classes": [class_compatibility(one) for one in value.classes],
        "dropped_modalities": [
            {
                "modality": one.modality,
                "assets": one.assets,
                "annotations": one.annotations,
                "reason": one.reason,
            }
            for one in value.dropped_modalities
        ],
        "untagged_assets": value.untagged_assets,
        "uncarried": [one.value for one in value.uncarried],
        "format_notes": list(value.format_notes),
    }
    if value.class_selection is not None:
        document["class_selection"] = class_selection(value.class_selection)
    return document


def recipe_step(value: Step) -> shapes.RecipeStep:
    """One step of a recipe, tagged by ``kind``. Also the *input* shape a recipe body reads."""
    if isinstance(value, ResizeStep):
        return {
            "kind": "resize",
            "strategy": value.strategy.value,
            "width": value.width,
            "height": value.height,
            "pad_value": value.pad_value,
        }
    return {
        "kind": "augment",
        "op": value.op.value,
        "amount": value.amount,
        "version": value.version,
        "params": dict(value.params),
    }


def recipe_spec(value: RecipeSpec) -> shapes.RecipeSpec:
    """What a recipe does to every exported image. Also the *input* shape a recipe body reads."""
    return {
        "target": value.target,
        "steps": [recipe_step(step) for step in value.steps],
        "variants_per_asset": value.variants_per_asset,
        "balance": None
        if value.balance is None
        else {
            "policy": value.balance.policy.value,
            "targets": dict(value.balance.targets),
            "max_variants": value.balance.max_variants,
        },
    }


def balance_report(value: BalanceReport) -> shapes.BalanceReport:
    """What a balance plans over the train fold: its variants and every class's counts."""
    return {
        "policy": value.policy.value,
        "variants": value.variants,
        "images": value.images,
        "classes": [
            {
                "label_class": one.label_class,
                "before": one.before,
                "after": one.after,
                "target": one.target,
            }
            for one in value.classes
        ],
    }


def recipe_preset(value: RecipePreset) -> shapes.RecipePreset:
    """A ready-made recipe to start a draft from, and the tasks and label kinds it serves."""
    return {
        "name": value.name,
        "title": value.title,
        "description": value.description,
        "tasks": [one.value for one in value.tasks],
        "kinds": [one.value for one in value.kinds],
        "spec": recipe_spec(value.spec),
    }


def augment_parameter(value: AugmentParameter) -> shapes.AugmentParameter:
    """One parameter an augmentation declares, with its type, default and range."""
    return {
        "name": value.name,
        "kind": value.kind.value,
        "default": value.default,
        "minimum": value.minimum,
        "maximum": value.maximum,
        "exclusive_minimum": value.exclusive_minimum,
        "inert": value.inert,
        "description": value.description,
    }


def augment_operation(value: AugmentOperation) -> shapes.AugmentOperation:
    """One registered version of one augmentation, as the registry declares it."""
    return {
        "op": value.op.value,
        "version": value.version,
        "family": value.family.value,
        "parameters": [augment_parameter(one) for one in value.parameters],
        "modalities": list(value.modalities),
        "geometries": [one.value for one in value.geometries],
        "tasks": [one.value for one in value.tasks],
        "semantics": value.semantics.value,
        "loss": value.loss.value,
        "depth": value.depth.value,
        "drivers": list(value.drivers),
        "preview": value.preview,
        "reads_labels": value.reads_labels,
        "reads_donors": value.reads_donors,
    }


def step_compatibility(value: StepCompatibility) -> shapes.StepCompatibility:
    """One step's verdict over one kind of label an export carries, or over the step itself."""
    return {
        "step": value.step,
        "version": value.version,
        "label_class": value.label_class,
        "geometry": None if value.geometry is None else value.geometry.value,
        "modality": value.modality,
        "verdict": value.verdict.value,
        "reasons": [reason.value for reason in value.reasons],
        "message": value.message,
        "annotations": value.annotations,
    }


def recipe_counts(value: RecipeCounts) -> shapes.RecipeCounts:
    """The files an export of a recipe writes, and the labels a cropping resize costs."""
    return {
        "source_files": value.source_files,
        "augmented_files": value.augmented_files,
        "train_images": value.train_images,
        "val_images": value.val_images,
        "test_images": value.test_images,
        "dropped_labels": value.dropped_labels,
        "clipped_labels": value.clipped_labels,
        "augment_dropped_labels": value.augment_dropped_labels,
        "augment_clipped_labels": value.augment_clipped_labels,
        "estimated_bytes": value.estimated_bytes,
    }


def recipe_assessment(value: RecipeAssessment) -> shapes.RecipeAssessment:
    """What a recipe would do to one release: its verdicts, and its counts or its refusal."""
    return {
        "release_id": str(value.release_id),
        "format": value.format_name,
        "target": value.target,
        "resolution": [step_compatibility(one) for one in value.resolution.entries],
        "counts": None if value.counts is None else recipe_counts(value.counts),
        "refusal": None
        if value.refusal is None
        else {"code": value.refusal.code, "message": value.refusal.message},
        "balance": None if value.balance is None else balance_report(value.balance),
        "depth": None if value.depth is None else recipe_depth(value.depth),
    }


def recipe_depth(value: RecipeDepth) -> shapes.RecipeDepth:
    """What an export of a recipe does to the depth maps it is handed."""
    return {
        "maps": value.maps,
        "written": value.written,
        "resampled_by": list(value.resampled_by),
        "dropped_by": list(value.dropped_by),
    }


def recipe_usage(value: RecipeUsage) -> shapes.RecipeUsage:
    """How many succeeded exports ran a recipe, and the newest one's release and target."""
    return {
        "export_count": value.export_count,
        "release_id": str(value.release_id),
        "release_tag": value.release_tag,
        "target": value.target,
        "format": value.format,
    }


def preprocessing_recipe(
    value: PreprocessingRecipe, *, used_by: RecipeUsage | None
) -> shapes.PreprocessingRecipe:
    """A named recipe of a project. Binds at export by ``name``; the export keeps the spec.

    ``used_by`` is required so no surface can forget it: a caller reads it from
    ``PreprocessingRecipeService.usage`` and passes ``None`` for a name no
    export ran.
    """
    return {
        "id": str(value.id),
        "project_id": str(value.project_id),
        "name": value.name,
        "spec": recipe_spec(value.spec),
        "created_at": _moment(value.created_at),
        "updated_at": _moment(value.updated_at),
        "used_by": None if used_by is None else recipe_usage(used_by),
    }


def transformed_annotation(value: TransformedAnnotation) -> shapes.TransformedAnnotation:
    """One label as an export writes it. ``id`` is a string: a variant's carries ``-aug{k}``."""
    return {
        "id": value.id,
        "label_class": value.label_class,
        "schema_version": value.schema_version,
        "geometry": geometry(value.geometry),
        "attributes": dict(value.attributes),
        "provenance": value.provenance,
        "model_ref": value.model_ref,
        "confidence": value.confidence,
    }


def preprocessing_preview(value: PreprocessingPreview) -> shapes.PreprocessingPreview:
    """One asset through a recipe, rendered. **Surface-defined**: only the API answers it."""
    return {
        "asset_id": str(value.asset_id),
        "variant": value.variant,
        "width": value.width,
        "height": value.height,
        "original_width": value.original_width,
        "original_height": value.original_height,
        "frame_index": value.frame_index,
        "source_name": value.source_name,
        "annotations": [transformed_annotation(one) for one in value.annotations],
        "image_base64": base64.b64encode(value.image).decode("ascii"),
        "media_type": value.media_type,
        "content_hash": value.content_hash,
        "recipe_hash": value.recipe_hash,
        "showcase": value.showcase,
        "draws": [] if value.plan is None else [sampled_draw(one) for one in value.plan.draws],
        "export_width": value.export_width,
        "export_height": value.export_height,
        "downsampled": value.downsampled,
        "losses": [preview_loss(one) for one in value.losses],
    }


def sampled_draw(value: StepDraw) -> shapes.SampledDraw:
    """What one augmentation step drew, its values flattened by ``draw_values``."""
    return {"op": value.op.value, "version": value.version, "values": draw_values(value)}


def preview_loss(value: PreviewLoss) -> shapes.PreviewLoss:
    """A label a step cut away or down on a previewed image."""
    return {
        "annotation_id": str(value.annotation_id),
        "label_class": value.label_class,
        "step": value.step,
        "dropped": value.dropped,
    }


def _replayed_plan(value: ExportPlan) -> shapes.ReplayedPlan:
    return {
        "content_hash": value.content_hash,
        "variant": value.variant,
        "objects": value.objects_digest,
        "mosaic": value.mosaic_digest,
        "draws": [sampled_draw(one) for one in value.draws],
    }


def _plan_key(value: PlanKey) -> shapes.PlanKey:
    return {
        "content_hash": value.content_hash,
        "variant": value.variant,
        "objects": value.objects,
        "mosaic": value.mosaic,
    }


def export_replay(value: ReplayResult) -> shapes.ExportReplay:
    """What replaying an export report found. **Surface-defined**: no route reads a report."""
    return {
        "outcome": value.outcome.value,
        "recipe_hash_matches": value.recipe_hash_matches,
        "plans_checked": value.plans_checked,
        "mismatches": [
            {
                "content_hash": one.content_hash,
                "variant": one.variant,
                "recorded": _replayed_plan(one.recorded),
                "replayed": None if one.replayed is None else _replayed_plan(one.replayed),
            }
            for one in value.mismatches
        ],
        "missing_plans": [_plan_key(one) for one in value.missing_plans],
        "unexpected_plans": [_plan_key(one) for one in value.unexpected_plans],
        "duplicate_plans": [_plan_key(one) for one in value.duplicate_plans],
        "environment": [
            {"subject": one.subject, "recorded": one.recorded, "current": one.current}
            for one in value.environment
        ],
    }


def export_file_mapping(value: ExportFileMapping) -> shapes.ExportFileMapping:
    """One written image traced to the manifest asset it came from."""
    return {
        "file": value.file,
        "source_content_hash": value.source_content_hash,
        "exported_sha256": value.exported_sha256,
        "variant": value.variant,
        "objects": value.objects,
        "mosaic": value.mosaic,
    }


def export_preprocessing(value: ExportPreprocessing) -> shapes.ExportPreprocessing:
    """The recipe an export applied, by value, and what it produced."""
    return {
        "recipe_name": value.recipe_name,
        "spec": recipe_spec(value.spec),
        "recipe_hash": value.recipe_hash,
        "pillow_version": value.pillow_version,
        "mapping": [export_file_mapping(row) for row in value.mapping],
        "dropped_annotations": value.dropped_annotations,
        "clipped_annotations": value.clipped_annotations,
        "augment_dropped_annotations": value.augment_dropped_annotations,
        "augment_clipped_annotations": value.augment_clipped_annotations,
        "plan_count": len(value.plans),
        "sources": [
            {
                "content_hash": one.content_hash,
                "asset_ids": [str(asset_id) for asset_id in one.asset_ids],
                "variants": one.variants,
            }
            for one in value.sources
        ],
        "drivers": [
            {"step_kind": one.step_kind, "name": one.name, "version": one.version}
            for one in value.drivers
        ],
        "steps": [
            {
                "index": one.index,
                "kind": one.kind,
                "name": one.name,
                "version": one.version,
                "applied": one.applied,
                "skipped": [
                    {"reason": skip.reason.value, "images": skip.images} for skip in one.skipped
                ],
            }
            for one in value.steps
        ],
        "balance": None if value.balance is None else balance_report(value.balance),
    }


def export_result(value: ExportResult) -> shapes.ExportResult:
    """What an export left on disk. **Surface-defined**: the API returns the archive.

    ``directory`` is here where ``Asset.uri`` is not, and the difference is who
    chose it: this is the path the caller typed on ``--out``, so echoing it tells
    them nothing they did not already say.
    """
    return {
        "release_id": str(value.release_id),
        "format": value.format_name,
        "target": value.target,
        "directory": str(value.directory),
        "file_count": value.file_count,
        "total_bytes": value.total_bytes,
        "source_file_count": value.source_file_count,
        "augmented_file_count": value.augmented_file_count,
        "source_annotation_count": value.source_annotation_count,
        "augmented_annotation_count": value.augmented_annotation_count,
        "compatibility": export_compatibility(value.compatibility),
        "preprocessing": None
        if value.preprocessing is None
        else export_preprocessing(value.preprocessing),
    }


# --- imports --------------------------------------------------------------------


def import_loss(value: ImportLoss) -> shapes.ImportLoss:
    """One kind of thing an import cannot carry, counted, with the reason."""
    return {
        "kind": value.kind.value,
        "subject": value.subject,
        "count": value.count,
        "reason": value.reason,
    }


def imported_class(value: ImportedClass) -> shapes.ImportedClass:
    return {
        "name": value.name,
        "geometries": [g.value for g in value.geometries],
        "attributes": [attribute(one) for one in value.attributes],
    }


def import_plan(value: ImportPlan) -> shapes.ImportPlan:
    """What committing the same source would do. **Surface-defined**: no route publishes it.

    Counts rather than the dataset itself, which for a real source is every
    label it holds. ``loss_kinds`` is what consent has to name for a commit to
    go ahead; ``conflicts`` refuse a commit whatever it consents to.
    """
    return {
        "project_id": str(value.project_id),
        "format": value.format_name,
        "classes": [imported_class(one) for one in value.dataset.classes],
        "source_images": len(value.dataset.images),
        "images": len(value.images),
        "source_scans": len(value.dataset.scans),
        "scans": len(value.scans),
        "frame": None if value.dataset.frame is None else value.dataset.frame.value,
        "labels": sum(len(image.labels) for image in (*value.images, *value.repeats))
        + sum(len(scan.labels) for scan in value.scans),
        "missing_images": [str(path) for path in value.missing_images],
        "missing_scans": [str(path) for path in value.missing_scans],
        "losses": [import_loss(one) for one in value.losses],
        "loss_kinds": sorted(kind.value for kind in loss_kinds(value.losses)),
        "conflicts": list(value.conflicts),
        "creates_schema": value.creates_schema,
        "new_assets": value.new_assets,
        "new_annotations": value.new_annotations,
        "annotations_already_present": value.annotations_already_present,
        "sequences": value.sequences,
        "tracks": value.tracks,
        "depth_maps": value.depth_maps,
        "depth_conversions": [depth_loss(one) for one in value.depth_conversions],
    }


def import_run(value: ImportRun) -> shapes.ImportRun:
    """What a committed import wrote. **Surface-defined**: no route publishes it."""
    return {
        "project_id": str(value.project_id),
        "format": value.format_name,
        "batch_id": None if value.batch_id is None else str(value.batch_id),
        "schema_version": value.schema_version,
        "asset_count": len(value.asset_ids),
        "created_asset_count": len(value.created_asset_ids),
        "annotations_written": value.annotations_written,
        "annotations_already_present": value.annotations_already_present,
        "losses": [import_loss(one) for one in value.losses],
        "source_ids": [str(one) for one in value.source_ids],
        "tracks_written": value.tracks_written,
        "depth_maps_attached": value.depth_maps_attached,
        "depth_conversions": [depth_loss(one) for one in value.depth_conversions],
    }


# --- inference connections ----------------------------------------------------


def weight_download(value: WeightDownload) -> shapes.WeightDownload:
    """A connection's weight transfer: which job, how far, and how it ended.

    Bytes rather than a percentage or a formatted size, on ``download_size``'s
    terms: how to say "312 MB of 1.4 GB" is a question about a locale and a
    screen width, and a machine reading this wants the integers either way.

    ``bytes_total`` is null where the published size could not be read, which is
    a real answer rather than a failure — the transfer runs regardless and the
    bar it feeds is indeterminate for that run.
    """
    return {
        "job_id": str(value.job_id),
        "state": value.state.value,
        "bytes_done": value.bytes_done,
        "bytes_total": value.bytes_total,
        "error": value.error,
        "error_code": value.error_code,
    }


def integrity_check(value: IntegrityCheck) -> shapes.IntegrityCheck:
    """A connection's snapshot re-read: which job, how far, and how it ended.

    Files rather than bytes, on ``weight_download``'s terms and for the opposite
    half of the same rule: each names the unit its handler actually counted, so a
    machine reading either knows what it has without looking up a job type.
    """
    return {
        "job_id": str(value.job_id),
        "state": value.state.value,
        "files_read": value.files_read,
        "files_total": value.files_total,
        "error": value.error,
        "error_code": value.error_code,
    }


def weights_cache(value: WeightsCache) -> shapes.WeightsCache:
    """What the shared Hugging Face cache holds of one pinned snapshot, read offline."""
    return {
        "status": value.status.value,
        "files_expected": value.files_expected,
        "files_missing": value.files_missing,
        "files_damaged": value.files_damaged,
        "bytes_cached": value.bytes_cached,
        "bytes_total": value.bytes_total,
    }


def connection(
    value: InferenceConnection,
    download: WeightDownload | None = None,
    check: IntegrityCheck | None = None,
    cache: WeightsCache | None = None,
) -> shapes.Connection:
    """One configured place a model can be asked to predict.

    ``credential_env`` is the name of an environment variable, never its value:
    the secret is read by the process that speaks to the endpoint and is not the
    entity's to publish.

    ``download`` and ``check`` are the runs this connection most recently asked
    for, and they are parameters rather than something read here for the reason
    nothing in this module reads anything: a projection takes what it publishes. A
    caller with no view of the queue passes nothing and the keys are null, which is
    also what a connection nobody has ever downloaded or checked publishes.
    """
    offered = offers_for(value)
    return {
        "id": str(value.id),
        "name": value.name,
        "connection_type": value.connection_type.value,
        "model_id": value.model_id,
        "model_revision": value.model_revision,
        "device": value.device,
        "precision": value.precision,
        "endpoint_url": value.endpoint_url,
        "setup_state": value.setup_state.value,
        # Which driver serves it, as the row records it. Null where none was
        # recorded, which resolves by the model's declared type instead — see
        # ``InferenceConnection.provider_id``.
        "provider_id": value.provider_id,
        "credential_env": value.credential_env,
        "origin": value.origin.value,
        "allowed_actions": [
            a.value
            for a in connection_actions(value.setup_state, connection_type=value.connection_type)
        ],
        # What its model answers, where its actions are what may be done *to* it.
        # Empty until something has read the model's own config — see
        # ``InferenceConnection.model_family``.
        "capabilities": [c.value for c in dict.fromkeys(offer.prompt for offer in offered)],
        "produces": sorted(shape.value for shape in shapes_of(offered)),
        "offers": offers(offered),
        "download": None if download is None else weight_download(download),
        "integrity_check": None if check is None else integrity_check(check),
        # Read from the shared cache by the caller, like the two runs: null where
        # it did not look, which is also what an ``http`` connection publishes.
        "weights_cache": None if cache is None else weights_cache(cache),
        "created_at": _moment(value.created_at),
        "updated_at": _moment(value.updated_at),
    }


def connection_reading(value: ConnectionReading) -> shapes.Connection:
    """:func:`connection` over what ``visionset.inference.read_connections`` gathered."""
    return connection(value.connection, value.download, value.integrity_check, value.weights_cache)


def download_size(value: DownloadSize) -> shapes.DownloadSize:
    """What fetching a model's weights would cost, before anybody fetches them.

    Bytes rather than a formatted string, on ``export_result``'s terms: how to
    say "2.3 GB" is a question about a locale and a screen width, and a machine
    reading this wants the integer either way.
    """
    return {
        "model_id": value.model_id,
        "model_revision": value.model_revision,
        "total_bytes": value.total_bytes,
        "file_count": value.file_count,
        "cached_bytes": value.cached_bytes,
        "needed_bytes": value.needed_bytes,
    }


def workspace_settings(value: WorkspaceSettings) -> shapes.WorkspaceSettings:
    """The read-only settings of this process: version, tracking status, executor values.

    Built once by ``visionset.jobs.settings.workspace_settings``; nothing here can
    add a secret, because the object holds none.
    """
    tracking = value.tracking
    server = tracking.server
    return {
        "version": value.version,
        "tracking": {
            "enabled": tracking.enabled,
            "experiment": tracking.experiment,
            "server": None
            if server is None
            else {"scheme": server.scheme, "host": server.host, "port": server.port},
            "auth": None if tracking.auth is None else tracking.auth.value,
            "ca_bundle_configured": tracking.ca_bundle_configured,
            "client_certificate_configured": tracking.client_certificate_configured,
            "client_installed": tracking.client_installed,
            "problem": tracking.problem,
        },
        "executor": {
            "variables": [
                {"name": variable.name, "value": variable.value, "default": variable.default}
                for variable in value.executor.variables
            ],
            "problem": value.executor.problem,
        },
    }


def embedding_model(value: EmbeddingModel) -> shapes.EmbeddingModelIdentity:
    """What produced a vector: the model, its pinned revision and its preprocessing."""
    return {
        "model_id": value.model_id,
        "revision": value.revision,
        "preprocessing_hash": value.preprocessing_hash,
    }


def analytics_refresh_run(value: AnalyticsRefreshRun) -> shapes.AnalyticsRefreshRun:
    """One refresh of a dataset's kept answers: the background job's result."""
    return {
        "dataset_id": str(value.dataset_id),
        "revision": value.revision,
        "answers": value.answers,
        "reused": value.reused,
        "computed": value.computed,
        "too_large": value.too_large,
        "stopped_early": value.stopped_early,
    }


def analytics_refresh_status(value: AnalyticsRefreshStatus) -> shapes.AnalyticsRefreshStatus:
    """How many of a dataset's answers are kept as it is now, and its latest background run."""
    return {
        "dataset_id": str(value.dataset_id),
        "answers": value.answers,
        "kept": value.kept,
        "current": value.current,
        "computed_at": None if value.computed_at is None else _moment(value.computed_at),
        "job": None if value.job is None else background_job(value.job),
    }


def vector_comparison_run(value: VectorComparisonRun) -> shapes.VectorComparisonRun:
    """One comparison of a scope's vectors: the background job's result."""
    return {
        "scope": {"kind": value.scope.kind.value, "id": str(value.scope.id)},
        "revision": value.revision,
        "vectors": value.vectors,
        "stale": value.stale,
        "missing": value.missing,
        "pairs": value.pairs,
        "reused": value.reused,
        "stopped_early": value.stopped_early,
    }


def vector_comparison_status(value: VectorComparisonStatus) -> shapes.VectorComparisonStatus:
    """The vectors a scope holds now, whether they are compared, and the latest background run."""
    return {
        "scope": {"kind": value.scope.kind.value, "id": str(value.scope.id)},
        "model": embedding_model(value.model),
        "revision": value.revision,
        "vectors": value.vectors,
        "stale": value.stale,
        "missing": value.missing,
        "max_vectors": value.max_vectors,
        "compared": value.compared,
        "job": None if value.job is None else background_job(value.job),
    }


def embedding_outcome(value: EmbeddingOutcome) -> shapes.EmbeddingOutcomeRow:
    """What became of one subject of an embedding request."""
    subject = value.subject
    return {
        "kind": subject.kind.value,
        "asset_id": str(value.asset_id),
        "annotation_id": None if subject.annotation_id is None else str(subject.annotation_id),
        "occurrence_id": None if subject.occurrence_id is None else str(subject.occurrence_id),
        "key": value.key,
        "status": value.status.value,
        "reason": None if value.reason is None else value.reason.value,
    }


def embedding_run(model: EmbeddingModel, report: EmbeddingReport) -> shapes.EmbeddingRun:
    """What an embedding request did, per subject in the order asked, with the counts."""
    return {
        "model": embedding_model(model),
        "computed": report.computed,
        "reused": report.reused,
        "excluded": report.excluded,
        "outcomes": [embedding_outcome(one) for one in report.outcomes],
    }


def embedding_row(value: EmbeddingListing) -> shapes.EmbeddingRow:
    """One stored vector's descriptor, and whether it is still the one its subject would get."""
    held = value.embedding
    return {
        "key": held.key,
        "kind": held.kind.value,
        "asset_id": str(held.asset_id),
        "annotation_id": None if held.annotation_id is None else str(held.annotation_id),
        "occurrence_id": None if held.occurrence_id is None else str(held.occurrence_id),
        "model_id": held.model_id,
        "revision": held.revision,
        "preprocessing_hash": held.preprocessing_hash,
        "dimension": held.dimension,
        "content_hash": held.content_hash,
        "created_at": _moment(held.created_at),
        "current": value.current,
    }


def embedding_list(
    model: EmbeddingModel, items: Iterable[EmbeddingListing]
) -> shapes.EmbeddingList:
    """The vectors assets carry, judged against ``model``."""
    return {"model": embedding_model(model), "items": [embedding_row(one) for one in items]}


def embedding_outlier_report(value: EmbeddingOutlierReport) -> shapes.EmbeddingOutlierReport:
    """The vectors of a dataset's trunk unlike their neighbours: signals, never defects."""
    rule = value.extraction
    given = value.parameters
    return {
        "version": value.version,
        "evidence_version": value.evidence_version,
        "subject_id": value.subject_id,
        "model": embedding_model(value.model),
        "kind": value.kind.value,
        "extraction": {
            "context_margin": rule.context_margin,
            "min_side": rule.min_side,
            "square": rule.square,
            "mask_outside": rule.mask_outside,
        },
        "parameters": {
            "method": given.method.value,
            "k": given.k,
            "max_lof": given.max_lof,
            "max_knn_distance": given.max_knn_distance,
        },
        "status": value.status.value,
        "reason": value.reason,
        "current": value.current,
        "stale": value.stale,
        "unusable": value.unusable,
        "compared": value.compared,
        "digest": value.digest,
        "flagged": value.flagged,
        "outliers": [
            {
                "asset_id": str(one.asset_id),
                "annotation_id": None if one.annotation_id is None else str(one.annotation_id),
                "occurrence_id": None if one.occurrence_id is None else str(one.occurrence_id),
                "key": one.key,
                "severity": one.severity.value,
                "score": one.score,
                "knn_distance": one.knn_distance,
                "lof": one.lof,
                "reason": one.reason,
            }
            for one in value.outliers
        ],
        "truncated": value.truncated,
        "limits": {"evidence_per_issue": value.limits.evidence_per_issue},
    }


def _representativeness_subject(
    value: RepresentativenessSubject,
) -> shapes.RepresentativenessSubject:
    return {
        "asset_id": str(value.asset_id),
        "annotation_id": None if value.annotation_id is None else str(value.annotation_id),
        "occurrence_id": None if value.occurrence_id is None else str(value.occurrence_id),
        "key": value.key,
        "severity": value.severity.value,
        "uniqueness": value.uniqueness,
        "representativeness": value.representativeness,
        "cluster": value.cluster,
        "reason": value.reason,
    }


def embedding_representativeness_report(
    value: EmbeddingRepresentativenessReport,
) -> shapes.EmbeddingRepresentativenessReport:
    """How unique and how representative a dataset's trunk vectors are: signals, never defects."""
    rule = value.extraction
    given = value.parameters
    return {
        "version": value.version,
        "evidence_version": value.evidence_version,
        "subject_id": value.subject_id,
        "model": embedding_model(value.model),
        "kind": value.kind.value,
        "extraction": {
            "context_margin": rule.context_margin,
            "min_side": rule.min_side,
            "square": rule.square,
            "mask_outside": rule.mask_outside,
        },
        "parameters": {
            "k": given.k,
            "clusters": given.clusters,
            "min_group_size": given.min_group_size,
            "coverage_radius": given.coverage_radius,
            "seed": given.seed,
            "group_by": given.group_by.value,
        },
        "status": value.status.value,
        "reason": value.reason,
        "current": value.current,
        "stale": value.stale,
        "unusable": value.unusable,
        "compared": value.compared,
        "missing": value.missing,
        "digest": value.digest,
        "groups_total": value.groups_total,
        "groups": [
            {
                "label": group.label,
                "status": group.status.value,
                "reason": group.reason,
                "compared": group.compared,
                "missing": group.missing,
                "coverage": group.coverage,
                "clusters": [
                    {
                        "id": one.id,
                        "size": one.size,
                        "share": one.share,
                        "medoid": _representativeness_subject(one.medoid),
                        "mean_distance": one.mean_distance,
                    }
                    for one in group.clusters
                ],
                "most_unique": [_representativeness_subject(one) for one in group.most_unique],
                "least_represented": [
                    _representativeness_subject(one) for one in group.least_represented
                ],
                "truncated": group.truncated,
            }
            for group in value.groups
        ],
        "truncated": value.truncated,
        "limits": {"evidence_per_issue": value.limits.evidence_per_issue},
    }


def embedding_projection_report(
    value: EmbeddingProjectionReport,
) -> shapes.EmbeddingProjectionReport:
    """A two-dimensional picture of a dataset's trunk vectors: read-only, never a similarity."""
    rule = value.extraction
    given = value.parameters
    quality = value.quality
    return {
        "version": value.version,
        "evidence_version": value.evidence_version,
        "subject_id": value.subject_id,
        "model": embedding_model(value.model),
        "kind": value.kind.value,
        "extraction": {
            "context_margin": rule.context_margin,
            "min_side": rule.min_side,
            "square": rule.square,
            "mask_outside": rule.mask_outside,
        },
        "parameters": {
            "method": given.method.value,
            "limit": given.limit,
            "k": given.k,
            "seed": given.seed,
            "min_per_class": given.min_per_class,
        },
        "read_only": value.read_only,
        "note": value.note,
        "status": value.status.value,
        "reason": value.reason,
        "current": value.current,
        "sampled": value.sampled,
        "stale": value.stale,
        "unusable": value.unusable,
        "compared": value.compared,
        "missing": value.missing,
        "digest": value.digest,
        "guaranteed_classes": value.guaranteed_classes,
        "runtime": {
            "visionset": value.runtime.visionset,
            "python": value.runtime.python,
            "algorithm": value.runtime.algorithm,
        },
        "points": [
            {
                "asset_id": str(one.asset_id),
                "annotation_id": None if one.annotation_id is None else str(one.annotation_id),
                "occurrence_id": None if one.occurrence_id is None else str(one.occurrence_id),
                "key": one.key,
                "label_class": one.label_class,
                "x": one.x,
                "y": one.y,
            }
            for one in value.points
        ],
        "classes": [
            {"label": one.label, "members": one.members, "projected": one.projected}
            for one in value.classes
        ],
        "quality": None
        if quality is None
        else {
            "k": quality.k,
            "trustworthiness": quality.trustworthiness,
            "explained_variance_ratio": list(quality.explained_variance_ratio),
            "converged": quality.converged,
        },
    }


def _subset_quality(value: SubsetQuality) -> shapes.SubsetQuality:
    return {
        "name": value.name,
        "coverage_radius": value.coverage_radius,
        "mean_distance": value.mean_distance,
        "classes_present": value.classes_present,
        "classes_selected": value.classes_selected,
        "redundancy": value.redundancy,
    }


def embedding_subset_report(value: EmbeddingSubsetReport) -> shapes.EmbeddingSubsetReport:
    """A recommended diverse subset of a dataset's trunk vectors: a preview, never a change."""
    rule = value.extraction
    given = value.parameters
    return {
        "version": value.version,
        "evidence_version": value.evidence_version,
        "subject_id": value.subject_id,
        "model": embedding_model(value.model),
        "kind": value.kind.value,
        "extraction": {
            "context_margin": rule.context_margin,
            "min_side": rule.min_side,
            "square": rule.square,
            "mask_outside": rule.mask_outside,
        },
        "parameters": {
            "budget": given.budget,
            "method": given.method.value,
            "seed": given.seed,
            "min_per_class": given.min_per_class,
            "max_per_class": given.max_per_class,
        },
        "preview": value.preview,
        "note": value.note,
        "status": value.status.value,
        "reason": value.reason,
        "current": value.current,
        "stale": value.stale,
        "unusable": value.unusable,
        "compared": value.compared,
        "missing": value.missing,
        "digest": value.digest,
        "selected": value.selected,
        "picks": [
            {
                "asset_id": str(one.asset_id),
                "annotation_id": None if one.annotation_id is None else str(one.annotation_id),
                "occurrence_id": None if one.occurrence_id is None else str(one.occurrence_id),
                "key": one.key,
                "label_class": one.label_class,
                "rank": one.rank,
                "distance": one.distance,
                "reason": one.reason,
            }
            for one in value.picks
        ],
        "classes": [
            {
                "label": one.label,
                "members": one.members,
                "selected": one.selected,
                "short": one.short,
            }
            for one in value.classes
        ],
        "quality": None if value.quality is None else _subset_quality(value.quality),
        "baselines": [_subset_quality(one) for one in value.baselines],
    }


def embedding_evidence(value: EmbeddingEvidence) -> shapes.EmbeddingEvidence:
    """What a dataset's stored vectors cover, and which are stale under the model asked."""
    rule = value.extraction
    return {
        "version": value.version,
        "subject_id": value.subject_id,
        "model": embedding_model(value.model),
        "extraction": {
            "context_margin": rule.context_margin,
            "min_side": rule.min_side,
            "square": rule.square,
            "mask_outside": rule.mask_outside,
        },
        "assets": value.assets,
        "assets_current": value.assets_current,
        "assets_stale_only": value.assets_stale_only,
        "assets_without": value.assets_without,
        "regions_eligible": value.regions_eligible,
        "regions_current": value.regions_current,
        "vectors_stored": value.vectors_stored,
        "vectors_stale": value.vectors_stale,
        "provenance": [
            {
                "model_id": one.model_id,
                "revision": one.revision,
                "preprocessing_hash": one.preprocessing_hash,
                "vectors": one.vectors,
            }
            for one in value.provenance
        ],
        "stale": [
            {
                "key": one.key,
                "asset_id": str(one.asset_id),
                "annotation_id": None if one.annotation_id is None else str(one.annotation_id),
                "occurrence_id": None if one.occurrence_id is None else str(one.occurrence_id),
                "kind": one.kind.value,
                "reason": one.reason.value,
            }
            for one in value.stale
        ],
        "stale_total": value.stale_total,
        "truncated": value.truncated,
    }


def similarity_search(value: SimilarityResult) -> shapes.SimilaritySearch:
    """One page of the dataset images or regions nearest a subject already embedded, or a text."""
    rule = value.extraction
    return {
        "identity": value.identity,
        "version": value.version,
        "metric": value.metric.value,
        "score": value.score,
        "model": embedding_model(value.model),
        "extraction": None
        if rule is None
        else {
            "context_margin": rule.context_margin,
            "min_side": rule.min_side,
            "square": rule.square,
            "mask_outside": rule.mask_outside,
        },
        "subject_kind": value.subject_kind.value,
        "text": None
        if value.text is None
        else {
            "text": value.text.text,
            "model": embedding_model(value.text.model),
            "language": value.text.language,
            "limits": value.text.limits,
        },
        "scope": {"kind": value.scope.kind.value, "id": str(value.scope.id)},
        "evidence_revision": value.evidence_revision,
        "size": value.size,
        "considered": value.considered,
        "hits": [
            {
                "key": hit.key,
                "asset_id": str(hit.asset_id),
                "annotation_id": None if hit.annotation_id is None else str(hit.annotation_id),
                "occurrence_id": None if hit.occurrence_id is None else str(hit.occurrence_id),
                "score": hit.score,
            }
            for hit in value.hits
        ],
        "next_cursor": value.next_cursor,
    }


def near_duplicates(value: NearDuplicateReport) -> shapes.NearDuplicates:
    """Exact duplicates by content digest and near duplicates by stored embedding in one scope."""
    rule = value.extraction
    return {
        "version": value.version,
        "identity": value.identity,
        "index_version": value.index_version,
        "metric": value.metric.value,
        "score": value.score,
        "model": embedding_model(value.model),
        "extraction": None
        if rule is None
        else {
            "context_margin": rule.context_margin,
            "min_side": rule.min_side,
            "square": rule.square,
            "mask_outside": rule.mask_outside,
        },
        "subject_kind": value.subject_kind.value,
        "scope": {"kind": value.scope.kind.value, "id": str(value.scope.id)},
        "evidence_revision": value.evidence_revision,
        "threshold": value.threshold,
        "candidates": value.candidates,
        "vectors": value.vectors,
        "unembedded": value.unembedded,
        "saturated": value.saturated,
        "exact": [
            {"content_hash": one.content_hash, "asset_ids": [str(i) for i in one.asset_ids]}
            for one in value.exact
        ],
        "exact_total": value.exact_total,
        "groups": [
            {
                "members": [_near_subject(one) for one in group.members],
                "pairs": [_near_pair(one) for one in group.pairs],
                "min_score": group.min_score,
                "max_score": group.max_score,
                "chained": group.chained,
            }
            for group in value.groups
        ],
        "groups_total": value.groups_total,
        "bridges": [_near_pair(one) for one in value.bridges],
        "bridges_total": value.bridges_total,
        "truncated": value.truncated,
    }


def _near_subject(value: NearDuplicateSubject) -> shapes.NearDuplicateSubjectRow:
    return {
        "key": value.key,
        "asset_id": str(value.asset_id),
        "annotation_id": None if value.annotation_id is None else str(value.annotation_id),
        "occurrence_id": None if value.occurrence_id is None else str(value.occurrence_id),
    }


def _near_pair(value: NearDuplicatePair) -> shapes.NearDuplicatePairRow:
    return {
        "left": _near_subject(value.left),
        "right": _near_subject(value.right),
        "score": value.score,
    }


def split_leakage(value: SplitLeakageReport) -> shapes.SplitLeakage:
    """Pairs of a release's assets in different folds that may be one sample, with evidence."""
    return {
        "version": value.version,
        "scope": {"kind": value.scope.kind.value, "id": str(value.scope.id)},
        "assets": value.assets,
        "threshold": value.threshold,
        "candidates": value.candidates,
        "evidence": [one.value for one in value.evidence],
        "near_duplicate_status": value.near_duplicate_status.value,
        "shared_sequence_status": value.shared_sequence_status.value,
        "unplaced": value.unplaced,
        "model": None if value.model is None else embedding_model(value.model),
        "identity": value.identity,
        "vectors": value.vectors,
        "unembedded": value.unembedded,
        "saturated": value.saturated,
        "findings": [_leakage_finding(one) for one in value.findings],
        "findings_total": value.findings_total,
        "exact_identity_total": value.exact_identity_total,
        "shared_sequence_total": value.shared_sequence_total,
        "near_duplicate_total": value.near_duplicate_total,
        "truncated": value.truncated,
    }


def _leakage_finding(value: SplitLeakageFinding) -> shapes.SplitLeakageFindingRow:
    sequence = value.sequence
    return {
        "split_pair": list(value.split_pair),
        "left": _leakage_subject(value.left),
        "right": _leakage_subject(value.right),
        "evidence": [one.value for one in value.evidence],
        "similarity": value.similarity,
        "sequence": None
        if sequence is None
        else {
            "source_id": str(sequence.source_id),
            "left_position": sequence.left_position,
            "right_position": sequence.right_position,
        },
        "group_label": value.group_label,
    }


def _leakage_subject(value: SplitLeakageSubject) -> shapes.SplitLeakageSubjectRow:
    return {
        "asset_id": str(value.asset_id),
        "fold": value.fold,
        "content_hash": value.content_hash,
    }

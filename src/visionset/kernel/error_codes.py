# usage: from visionset.kernel.error_codes import ERROR_CODES, error_code, error_detail
"""The machine-readable half of a refusal, owned once for every surface.

A refusal carries a stable ``code`` and, for a few errors, a ``detail`` document.
REST, the CLI and MCP all publish both, and they publish the same values, which
is why they are decided here and not in ``server/errors.py``: the three delivery
packages may not import each other, so a table living in one of them could not be
read by the other two. What stays in each surface is only what is specific to it
— the HTTP status, a ``Retry-After``, a terminal hint, an agent's retry flag.

Codes are written out rather than derived from the class name. A code is a
public contract keyed to a Python identifier, and a pure refactor rename would
otherwise break every client while passing every test.
``tests/server/test_errors.py`` asserts each literal still equals the
SCREAMING_SNAKE of its class, so the drift protection survives.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import PurePath
from typing import Any, Final

from pydantic import ValidationError

from visionset.kernel import errors
from visionset.kernel.domain import (
    ClassCount,
    ExportCompatibility,
    ImportLoss,
    SequenceSplitRefusal,
    StepCompatibility,
    UnreviewedBatch,
)

ERROR_CODES: Final[Mapping[type[errors.VisionSetError], str]] = {
    errors.AnnotationGeometryOutOfBounds: "ANNOTATION_GEOMETRY_OUT_OF_BOUNDS",
    errors.AnnotationNotFound: "ANNOTATION_NOT_FOUND",
    errors.AnnotationNotFromModel: "ANNOTATION_NOT_FROM_MODEL",
    errors.AssetNotFound: "ASSET_NOT_FOUND",
    errors.AssetNotInBatch: "ASSET_NOT_IN_BATCH",
    errors.AssetNotInDataset: "ASSET_NOT_IN_DATASET",
    errors.AssetNotInJob: "ASSET_NOT_IN_JOB",
    errors.AssetNotWritable: "ASSET_NOT_WRITABLE",
    errors.AugmentationIncompatible: "AUGMENTATION_INCOMPATIBLE",
    errors.AugmentationRequiresSplit: "AUGMENTATION_REQUIRES_SPLIT",
    errors.AugmentationDonorsInsufficient: "AUGMENTATION_DONORS_INSUFFICIENT",
    errors.AugmentationTracksUnsupported: "AUGMENTATION_TRACKS_UNSUPPORTED",
    errors.AugmentationPreviewUnsupported: "AUGMENTATION_PREVIEW_UNSUPPORTED",
    errors.BackgroundJobNotFound: "BACKGROUND_JOB_NOT_FOUND",
    errors.BatchImmutable: "BATCH_IMMUTABLE",
    errors.BatchNotComplete: "BATCH_NOT_COMPLETE",
    errors.BatchNotEditable: "BATCH_NOT_EDITABLE",
    errors.BatchNotFound: "BATCH_NOT_FOUND",
    errors.BatchNotInAnnotation: "BATCH_NOT_IN_ANNOTATION",
    errors.TrackNotFound: "TRACK_NOT_FOUND",
    errors.FrameOccurrenceNotFound: "FRAME_OCCURRENCE_NOT_FOUND",
    errors.ObservationNotFound: "OBSERVATION_NOT_FOUND",
    errors.TrackExternalIdTaken: "TRACK_EXTERNAL_ID_TAKEN",
    errors.SourceNotSequence: "SOURCE_NOT_SEQUENCE",
    errors.TrackSourceMismatch: "TRACK_SOURCE_MISMATCH",
    errors.AnnotationNotAtOccurrence: "ANNOTATION_NOT_AT_OCCURRENCE",
    errors.TrackClassMismatch: "TRACK_CLASS_MISMATCH",
    errors.KeyframeSourceMismatch: "KEYFRAME_SOURCE_MISMATCH",
    errors.KeyframeClassMismatch: "KEYFRAME_CLASS_MISMATCH",
    errors.NegativeExampleContradicted: "NEGATIVE_EXAMPLE_CONTRADICTED",
    errors.ClassExampleBankFull: "CLASS_EXAMPLE_BANK_FULL",
    errors.ExampleBankStale: "EXAMPLE_BANK_STALE",
    errors.ExampleNotEligible: "EXAMPLE_NOT_ELIGIBLE",
    errors.ExampleModelMismatch: "EXAMPLE_MODEL_MISMATCH",
    errors.ExampleBankNotEmbedded: "EXAMPLE_BANK_NOT_EMBEDDED",
    errors.SuggestionCandidatesExceeded: "SUGGESTION_CANDIDATES_EXCEEDED",
    errors.AnalyticsComparisonRefused: "ANALYTICS_COMPARISON_REFUSED",
    errors.AnalyticsRefreshSuperseded: "ANALYTICS_REFRESH_SUPERSEDED",
    errors.AnalyticsScopeUnsupported: "ANALYTICS_SCOPE_UNSUPPORTED",
    errors.AnalyticsSelectionStale: "ANALYTICS_SELECTION_STALE",
    errors.NothingToCorrect: "NOTHING_TO_CORRECT",
    errors.DiscoveryScopeNotReady: "DISCOVERY_SCOPE_NOT_READY",
    errors.DiscoveryScopeStale: "DISCOVERY_SCOPE_STALE",
    errors.EmptyDiscoveryScope: "EMPTY_DISCOVERY_SCOPE",
    errors.AnalyticsTokenInvalid: "ANALYTICS_TOKEN_INVALID",
    errors.TrackGeometryMismatch: "TRACK_GEOMETRY_MISMATCH",
    errors.OccurrenceAlreadyObserved: "OCCURRENCE_ALREADY_OBSERVED",
    errors.AnnotationAlreadyObserved: "ANNOTATION_ALREADY_OBSERVED",
    errors.AssetNotJudged: "ASSET_NOT_JUDGED",
    errors.TrackSplitEmpty: "TRACK_SPLIT_EMPTY",
    errors.TrackingUnavailable: "TRACKING_UNAVAILABLE",
    errors.TrackMergeWithItself: "TRACK_MERGE_WITH_ITSELF",
    errors.BackupDestinationRefused: "BACKUP_DESTINATION_REFUSED",
    errors.BackupVerificationFailed: "BACKUP_VERIFICATION_FAILED",
    errors.CalibrationInUse: "CALIBRATION_IN_USE",
    errors.CalibrationMissing: "CALIBRATION_MISSING",
    errors.CalibrationNotApplicable: "CALIBRATION_NOT_APPLICABLE",
    errors.CalibrationResolutionMismatch: "CALIBRATION_RESOLUTION_MISMATCH",
    errors.ConfirmationRequired: "CONFIRMATION_REQUIRED",
    errors.ConstraintViolated: "CONSTRAINT_VIOLATED",
    errors.CorruptMedia: "CORRUPT_MEDIA",
    errors.DatasetNotFound: "DATASET_NOT_FOUND",
    errors.DepthMapInvalid: "DEPTH_MAP_INVALID",
    errors.DepthNotApplicable: "DEPTH_NOT_APPLICABLE",
    errors.DepthNotFound: "DEPTH_NOT_FOUND",
    errors.DepthResolutionMismatch: "DEPTH_RESOLUTION_MISMATCH",
    errors.DepthWouldReplaceSupplied: "DEPTH_WOULD_REPLACE_SUPPLIED",
    errors.EmbeddingInvalid: "EMBEDDING_INVALID",
    errors.EmbeddingNotFound: "EMBEDDING_NOT_FOUND",
    errors.TextQueryInvalid: "TEXT_QUERY_INVALID",
    errors.TextEncoderUnsupported: "TEXT_ENCODER_UNSUPPORTED",
    errors.DestructiveSchemaChange: "DESTRUCTIVE_SCHEMA_CHANGE",
    errors.DisallowedGeometry: "DISALLOWED_GEOMETRY",
    errors.DuplicateClassificationTag: "DUPLICATE_CLASSIFICATION_TAG",
    errors.EmptyBatch: "EMPTY_BATCH",
    errors.EmptyRelease: "EMPTY_RELEASE",
    errors.EntityAlreadyExists: "ENTITY_ALREADY_EXISTS",
    errors.EntityNotFound: "ENTITY_NOT_FOUND",
    errors.ExportBudgetExceeded: "EXPORT_BUDGET_EXCEEDED",
    errors.ExportBudgetInvalid: "EXPORT_BUDGET_INVALID",
    errors.ExportDestinationNotEmpty: "EXPORT_DESTINATION_NOT_EMPTY",
    errors.ExportDestinationRefused: "EXPORT_DESTINATION_REFUSED",
    errors.ExportFormatNotFound: "EXPORT_FORMAT_NOT_FOUND",
    errors.ExportReportUnreadable: "EXPORT_REPORT_UNREADABLE",
    errors.ExportReportVersionUnsupported: "EXPORT_REPORT_VERSION_UNSUPPORTED",
    errors.ExportSourceUnreadable: "EXPORT_SOURCE_UNREADABLE",
    errors.ExportTargetConflict: "EXPORT_TARGET_CONFLICT",
    errors.ExportTargetNotFound: "EXPORT_TARGET_NOT_FOUND",
    errors.FrameContentConflict: "FRAME_CONTENT_CONFLICT",
    errors.FrameOrdinalOutOfRange: "FRAME_ORDINAL_OUT_OF_RANGE",
    errors.FrameTimestampOffGrid: "FRAME_TIMESTAMP_OFF_GRID",
    errors.GeometryNotProduced: "GEOMETRY_NOT_PRODUCED",
    errors.InvalidConfidenceFloor: "INVALID_CONFIDENCE_FLOOR",
    errors.InferenceConnectionInvalid: "INFERENCE_CONNECTION_INVALID",
    errors.InferenceConnectionModelFixed: "INFERENCE_CONNECTION_MODEL_FIXED",
    errors.InferenceConnectionNameTaken: "INFERENCE_CONNECTION_NAME_TAKEN",
    errors.InferenceConnectionNotCheckable: "INFERENCE_CONNECTION_NOT_CHECKABLE",
    errors.InferenceConnectionNotDownloadable: "INFERENCE_CONNECTION_NOT_DOWNLOADABLE",
    errors.InferenceConnectionNotFound: "INFERENCE_CONNECTION_NOT_FOUND",
    errors.InferenceConnectionNotRunnable: "INFERENCE_CONNECTION_NOT_RUNNABLE",
    errors.InferenceConnectionNotSetUp: "INFERENCE_CONNECTION_NOT_SET_UP",
    errors.InferenceConnectionNotTestable: "INFERENCE_CONNECTION_NOT_TESTABLE",
    errors.InferenceEndpointUnavailable: "INFERENCE_ENDPOINT_UNAVAILABLE",
    errors.InferenceOutOfMemory: "INFERENCE_OUT_OF_MEMORY",
    errors.ImportFormatNotFound: "IMPORT_FORMAT_NOT_FOUND",
    errors.ImportNotConsented: "IMPORT_NOT_CONSENTED",
    errors.ImportSourceUnreadable: "IMPORT_SOURCE_UNREADABLE",
    errors.IngestJobNotFound: "INGEST_JOB_NOT_FOUND",
    errors.InvalidAnnotation: "INVALID_ANNOTATION",
    errors.InvalidAttributeValue: "INVALID_ATTRIBUTE_VALUE",
    errors.InvalidClassSelection: "INVALID_CLASS_SELECTION",
    errors.ImageMeasurementSuperseded: "IMAGE_MEASUREMENT_SUPERSEDED",
    errors.InvalidImageSignalThresholds: "INVALID_IMAGE_SIGNAL_THRESHOLDS",
    errors.InvalidOutlierParameters: "INVALID_OUTLIER_PARAMETERS",
    errors.InvalidRepresentativenessParameters: "INVALID_REPRESENTATIVENESS_PARAMETERS",
    errors.InvalidProjectionParameters: "INVALID_PROJECTION_PARAMETERS",
    errors.InvalidSubsetParameters: "INVALID_SUBSET_PARAMETERS",
    errors.InvalidSuspicionThresholds: "INVALID_SUSPICION_THRESHOLDS",
    errors.InvalidMissingThresholds: "INVALID_MISSING_THRESHOLDS",
    errors.InvalidReviewQueueParameters: "INVALID_REVIEW_QUEUE_PARAMETERS",
    errors.InvalidExportTarget: "INVALID_EXPORT_TARGET",
    errors.InvalidName: "INVALID_NAME",
    errors.InvalidPartition: "INVALID_PARTITION",
    errors.InvalidSchema: "INVALID_SCHEMA",
    errors.InvalidTransition: "INVALID_TRANSITION",
    errors.JobFinished: "JOB_FINISHED",
    errors.PreLabelRunConflict: "PRE_LABEL_RUN_CONFLICT",
    errors.PreLabelRunFailed: "PRE_LABEL_RUN_FAILED",
    errors.PreLabelInputsStale: "PRE_LABEL_INPUTS_STALE",
    errors.InvalidPreLabelRange: "INVALID_PRE_LABEL_RANGE",
    errors.PreLabelRunOwnerAlive: "PRE_LABEL_RUN_OWNER_ALIVE",
    errors.PreLabelRunStale: "PRE_LABEL_RUN_STALE",
    errors.PreLabelRunSuperseded: "PRE_LABEL_RUN_SUPERSEDED",
    errors.JobNotComplete: "JOB_NOT_COMPLETE",
    errors.JobNotFound: "JOB_NOT_FOUND",
    errors.KeypointCountMismatch: "KEYPOINT_COUNT_MISMATCH",
    errors.LabelClassNotInSchema: "LABEL_CLASS_NOT_IN_SCHEMA",
    errors.LocalInferenceUnavailable: "LOCAL_INFERENCE_UNAVAILABLE",
    errors.BrokenRuntimeDependency: "BROKEN_RUNTIME_DEPENDENCY",
    errors.InferenceDeviceUnavailable: "INFERENCE_DEVICE_UNAVAILABLE",
    errors.InferenceSecurityRestricted: "INFERENCE_SECURITY_RESTRICTED",
    errors.UnsupportedPlatform: "UNSUPPORTED_PLATFORM",
    errors.UnsupportedRuntimeVersion: "UNSUPPORTED_RUNTIME_VERSION",
    errors.LossyExportNotConsented: "LOSSY_EXPORT_NOT_CONSENTED",
    errors.MediaError: "MEDIA_ERROR",
    errors.ModelNotFound: "MODEL_NOT_FOUND",
    errors.MissingRequiredAttribute: "MISSING_REQUIRED_ATTRIBUTE",
    errors.NoSplitRecipe: "NO_SPLIT_RECIPE",
    errors.SequenceSplitRefused: "SEQUENCE_SPLIT_REFUSED",
    errors.NotAWorkspace: "NOT_A_WORKSPACE",
    errors.CurationItemNotFound: "CURATION_ITEM_NOT_FOUND",
    errors.CurationViewFrozen: "CURATION_VIEW_FROZEN",
    errors.CurationViewNameTaken: "CURATION_VIEW_NAME_TAKEN",
    errors.CurationViewNotFound: "CURATION_VIEW_NOT_FOUND",
    errors.CurationViewSpecInvalid: "CURATION_VIEW_SPEC_INVALID",
    errors.PreprocessingDriverNotFound: "PREPROCESSING_DRIVER_NOT_FOUND",
    errors.PreprocessingRecipeNameTaken: "PREPROCESSING_RECIPE_NAME_TAKEN",
    errors.PreprocessingRecipeNotFound: "PREPROCESSING_RECIPE_NOT_FOUND",
    errors.PreprocessingStepUnsupportedGeometry: "PREPROCESSING_STEP_UNSUPPORTED_GEOMETRY",
    errors.ProjectNameTaken: "PROJECT_NAME_TAKEN",
    errors.ProjectNotFound: "PROJECT_NOT_FOUND",
    errors.PromptPointOutOfBounds: "PROMPT_POINT_OUT_OF_BOUNDS",
    errors.ProposalMismatch: "PROPOSAL_MISMATCH",
    errors.PipelineConnectionReused: "PIPELINE_CONNECTION_REUSED",
    errors.InvalidPipeline: "INVALID_PIPELINE",
    errors.PipelineStageUnsupported: "PIPELINE_STAGE_UNSUPPORTED",
    errors.PipelineRevisionMismatch: "PIPELINE_REVISION_MISMATCH",
    errors.SegmenterAnswerMisaligned: "SEGMENTER_ANSWER_MISALIGNED",
    errors.KeypointSkeletonMismatch: "KEYPOINT_SKELETON_MISMATCH",
    errors.PoseAnswerMisaligned: "POSE_ANSWER_MISALIGNED",
    errors.ProposalStale: "PROPOSAL_STALE",
    errors.TrackingModeUnsupported: "TRACKING_MODE_UNSUPPORTED",
    errors.InvalidSequenceRange: "INVALID_SEQUENCE_RANGE",
    errors.SequenceSessionUnsupported: "SEQUENCE_SESSION_UNSUPPORTED",
    errors.InvalidSequenceRequest: "INVALID_SEQUENCE_REQUEST",
    errors.SequenceLimitExceeded: "SEQUENCE_LIMIT_EXCEEDED",
    errors.SequenceAnswerMisaligned: "SEQUENCE_ANSWER_MISALIGNED",
    errors.KeyframesNotInterpolable: "KEYFRAMES_NOT_INTERPOLABLE",
    errors.TrackProposalsNotReady: "TRACK_PROPOSALS_NOT_READY",
    errors.ReleaseContentWouldViolateSchema: "RELEASE_CONTENT_WOULD_VIOLATE_SCHEMA",
    errors.ReleaseHasDeletedLabels: "RELEASE_HAS_DELETED_LABELS",
    errors.ReleaseHasUnreviewedWork: "RELEASE_HAS_UNREVIEWED_WORK",
    errors.ReleaseNotFound: "RELEASE_NOT_FOUND",
    errors.ReleaseTagTaken: "RELEASE_TAG_TAKEN",
    errors.RestoreDestinationRefused: "RESTORE_DESTINATION_REFUSED",
    errors.SchemaChangeWouldOrphan: "SCHEMA_CHANGE_WOULD_ORPHAN",
    errors.SchemaDraftNotFound: "SCHEMA_DRAFT_NOT_FOUND",
    errors.SchemaHasNoDetectableClass: "SCHEMA_HAS_NO_DETECTABLE_CLASS",
    errors.SchemaNotFound: "SCHEMA_NOT_FOUND",
    errors.SchemaVersionConflict: "SCHEMA_VERSION_CONFLICT",
    errors.SourceNotFound: "SOURCE_NOT_FOUND",
    errors.StaleWrite: "STALE_WRITE",
    errors.ThumbnailNotCached: "THUMBNAIL_NOT_CACHED",
    errors.TokenNameTaken: "TOKEN_NAME_TAKEN",
    errors.TokenNotFound: "TOKEN_NOT_FOUND",
    errors.TooManyOpenVideoImports: "TOO_MANY_OPEN_VIDEO_IMPORTS",
    errors.UnknownAttribute: "UNKNOWN_ATTRIBUTE",
    errors.UnknownJobType: "UNKNOWN_JOB_TYPE",
    errors.VectorComparisonSuperseded: "VECTOR_COMPARISON_SUPERSEDED",
    errors.UnserializableManifest: "UNSERIALIZABLE_MANIFEST",
    errors.UnsupportedGeometry: "UNSUPPORTED_GEOMETRY",
    errors.UnsupportedMedia: "UNSUPPORTED_MEDIA",
    errors.UnsupportedPrompt: "UNSUPPORTED_PROMPT",
    errors.UnsupportedTask: "UNSUPPORTED_TASK",
    errors.UploadTooLarge: "UPLOAD_TOO_LARGE",
    errors.VideoDecodeFailed: "VIDEO_DECODE_FAILED",
    errors.VideoDecoderUnavailable: "VIDEO_DECODER_UNAVAILABLE",
    errors.VideoNotDecodable: "VIDEO_NOT_DECODABLE",
    errors.VideoImportIncomplete: "VIDEO_IMPORT_INCOMPLETE",
    errors.VideoImportNotFound: "VIDEO_IMPORT_NOT_FOUND",
    errors.VideoImportNotOpen: "VIDEO_IMPORT_NOT_OPEN",
    errors.VideoImportTooLarge: "VIDEO_IMPORT_TOO_LARGE",
    errors.WeightsDamaged: "WEIGHTS_DAMAGED",
    errors.WeightsIncomplete: "WEIGHTS_INCOMPLETE",
    errors.WeightsUnverifiable: "WEIGHTS_UNVERIFIABLE",
    errors.WorkspaceAlreadyExists: "WORKSPACE_ALREADY_EXISTS",
    errors.WorkspaceBusy: "WORKSPACE_BUSY",
    errors.WorkspaceCorrupt: "WORKSPACE_CORRUPT",
    errors.WorkspaceDiskFull: "WORKSPACE_DISK_FULL",
    errors.WorkspaceFormatTooNew: "WORKSPACE_FORMAT_TOO_NEW",
    errors.WorkspaceNotEmpty: "WORKSPACE_NOT_EMPTY",
    errors.WorkspaceNotWritable: "WORKSPACE_NOT_WRITABLE",
    errors.WorkspaceRecoveryNotNeeded: "WORKSPACE_RECOVERY_NOT_NEEDED",
    errors.WorkspaceSchemaMismatch: "WORKSPACE_SCHEMA_MISMATCH",
}
"""One code per concrete error declared in ``kernel/errors.py``.

``VisionSetError`` itself is deliberately absent, so an unmapped error cannot
inherit an answer; ``tests/kernel/test_error_codes.py`` asserts the table is
total.
"""


INTERNAL_ERROR: Final = "INTERNAL_ERROR"
"""The code for an exception no rule covers — a bug, or the machine refusing."""

VALIDATION_ERROR: Final = "VALIDATION_ERROR"
"""The code for input a domain model refused, the REST surface's 422."""

PRE_LABEL_RUN_ABANDONED: Final = "PRE_LABEL_RUN_ABANDONED"
"""The code a pre-label row carries once an operator abandoned it deliberately.

Never raised: it names how a row was settled, not a refusal.
"""


def unexpected_error(exc: BaseException) -> tuple[str, str]:
    """The code and a publishable sentence for an exception outside ``VisionSetError``.

    Never ``str(exc)``: an arbitrary exception's text can carry a secret or a
    path describing this machine. An ``OSError`` contributes its reason and the
    last component of the path it names — the rule ``wire.source`` applies to a
    source's path. A pydantic ``ValidationError`` reaching here is a model the
    *system* built failing, so it is internal like any other bug; a surface that
    builds a model from its caller's input reports that refusal itself, with
    :func:`validation_message`.
    """
    if isinstance(exc, OSError) and exc.strerror:
        named = f": {PurePath(exc.filename).name}" if isinstance(exc.filename, str) else ""
        return INTERNAL_ERROR, f"{exc.strerror}{named}"
    return INTERNAL_ERROR, f"An unexpected {type(exc).__name__} stopped the operation."


def validation_message(exc: ValidationError) -> str:
    """A model's refusal of the caller's own input, as one line without the input."""
    problems = (
        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}".removeprefix(": ")
        for error in exc.errors(include_url=False, include_input=False, include_context=False)
    )
    return "; ".join(problems).replace("Value error, ", "")


def error_code(exc: BaseException) -> str | None:
    """The code ``exc`` is published under, or ``None`` if nothing covers it.

    Walks the MRO, so a subclass declared outside ``kernel/errors.py`` inherits
    its nearest mapped ancestor's code.
    """
    for cls in type(exc).__mro__:
        code = ERROR_CODES.get(cls)
        if code is not None:
            return code
    return None


def _class_counts(blockers: tuple[object, ...]) -> list[dict[str, Any]]:
    return [count.model_dump(mode="json") for count in blockers if isinstance(count, ClassCount)]


def error_detail(exc: BaseException) -> dict[str, Any] | None:
    """The structure a refusal carries beside its sentence, as JSON-ready primitives.

    ``None`` when there is none. Each ``isinstance`` on a payload is where its
    type comes back: ``kernel/errors.py`` may not import a domain model, so those
    fields are typed ``object | None`` there.
    """
    if isinstance(exc, errors.RuntimeRefusal) and exc.details is not None:
        return dict(exc.details)
    if isinstance(exc, errors.MediaError):
        # ``reason`` only. ``name`` is a path from a directory the operator
        # pointed at, and publishing it hands out server filesystem layout.
        return {"reason": exc.reason}
    if isinstance(exc, errors.ExportReportVersionUnsupported):
        return {
            "report_version": exc.report_version,
            "supported_version": exc.supported_version,
        }
    if isinstance(exc, errors.LossyExportNotConsented) and isinstance(
        exc.compatibility, ExportCompatibility
    ):
        # ``by_alias`` makes it key-for-key the document the export endpoint
        # returns and the export writes into its own output.
        return {"compatibility": exc.compatibility.model_dump(mode="json", by_alias=True)}
    if isinstance(exc, errors.AugmentationIncompatible) and isinstance(exc.offenders, tuple):
        return {
            "offenders": [
                one.model_dump(mode="json")
                for one in exc.offenders
                if isinstance(one, StepCompatibility)
            ]
        }
    if isinstance(exc, errors.ImportNotConsented) and isinstance(exc.losses, tuple):
        return {
            "losses": [
                loss.model_dump(mode="json") for loss in exc.losses if isinstance(loss, ImportLoss)
            ]
        }
    if isinstance(
        exc, errors.ReleaseHasUnreviewedWork | errors.ReleaseHasDeletedLabels
    ) and isinstance(exc.batches, tuple):
        return {
            "batches": [
                one.model_dump(mode="json")
                for one in exc.batches
                if isinstance(one, UnreviewedBatch)
            ],
            "batch_total": exc.batch_total,
            "asset_total": exc.asset_total,
        }
    if isinstance(exc, errors.SequenceSplitRefused) and isinstance(
        exc.refusal, SequenceSplitRefusal
    ):
        return exc.refusal.model_dump(mode="json", exclude={"message"})
    if isinstance(exc, errors.SchemaChangeWouldOrphan) and isinstance(exc.blockers, tuple):
        return {"blockers": _class_counts(exc.blockers)}
    if isinstance(exc, errors.ReleaseContentWouldViolateSchema) and isinstance(exc.blockers, tuple):
        return {"blockers": _class_counts(exc.blockers)}
    if isinstance(exc, errors.PreLabelRunConflict | errors.WorkspaceBusy) and isinstance(
        exc.launched, tuple
    ):
        return {"launched": [dict(one) for one in exc.launched if isinstance(one, dict)]}
    if isinstance(exc, errors.DestructiveSchemaChange) and isinstance(exc.classes, tuple):
        return {"classes": [name for name in exc.classes if isinstance(name, str)]}
    if isinstance(exc, errors.VisionSetError) and exc.index is not None:
        # Which item of a bulk request was refused. The reason is already the
        # message, so only the position is added.
        return {"index": exc.index}
    return None

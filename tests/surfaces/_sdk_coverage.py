"""Which public SDK member implements which semantic operation, and what the rest are.

The SDK service inventory is **read** from `scripts/export_public_surface.py` (the source of
the committed `sdk.json`). This module is the hand-kept classification of every public
method on it, keyed by the operation rows of `_coverage.py`, so it is a binding table and
not a second registry: a member either implements one or more existing rows, is a named kind
of helper that no adapter is expected to mirror, or is an SDK-only operation with a stated
reason. `_coverage_check.violations` fails on a member in none of those and on a binding
whose member or row has gone.

Properties are state accessors and are never operations. Generated models and value classes
are listed in `DATA_CLASSES` rather than member by member.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Literal

RoleKind = Literal["guard", "transaction", "lookup", "orchestration", "infrastructure"]


@dataclass(frozen=True)
class Implements:
    """The member is the SDK's implementation of these operation rows."""

    keys: tuple[str, ...]


@dataclass(frozen=True)
class Role:
    """A public member that is not an operation: no adapter is expected to mirror it."""

    kind: RoleKind


@dataclass(frozen=True)
class SdkOnly:
    """A semantic operation only in-process callers have, deliberately not an adapter's."""

    reason: str


Binding = Implements | Role | SdkOnly

DATA_CLASSES: Final = frozenset(
    {
        "FinishedBatch",
        "JobStart",
        "ProposalAcceptance",
        "TrackProposalAcceptance",
        "TrackProposalRun",
        "VideoIngestResult",
    }
)


FUNCTIONS: Final = "functions"
"""The pseudo-service that holds the module-level functions `services.__all__` exports."""


def _service(
    ops: dict[str, str] | None = None,
    only: dict[str, str] | None = None,
    **roles: str,
) -> dict[str, Binding]:
    out: dict[str, Binding] = {}
    for member, keys in (ops or {}).items():
        out[member] = Implements(tuple(keys.split()))
    for member, reason in (only or {}).items():
        out[member] = SdkOnly(reason)
    for kind, members in roles.items():
        for member in members.split():
            out[member] = Role(kind)  # type: ignore[arg-type]
    return out


_IDS = "returns bare ids for in-process callers; every adapter pages or projects them instead"

_EMBEDDING_READS_STAY_IN_PROCESS = (
    "reading a vector's values, and listing without judging currency, have no consumer on a wire "
    "that serves descriptors only"
)

_VECTOR_INDEX_STAYS_IN_PROCESS = (
    "an index is an in-process value with no wire form; the surfaces search, building one per call"
)

_EXAMPLE_BANK_NO_ADAPTER_YET = "no REST, CLI or MCP surface carries class example banks yet (#1748)"

_EXAMPLE_SUGGESTION_NO_ADAPTER_YET = (
    "no REST, CLI or MCP surface suggests objects from class examples yet (#1749)"
)

_SUGGESTION_REFINEMENT_NO_ADAPTER_YET = (
    "no REST, CLI or MCP surface carries class examples or suggestions yet (#1749, #1750)"
)

_SCOPED_DISCOVERY_NO_ADAPTER_YET = (
    "no REST, CLI or MCP surface discovers missing objects within a scope yet (#1901, #1902)"
)

_PREVIEWS_NO_ADAPTER_YET = (
    "only a proposed split's members are published (`split_members`); an ingest, batch or export "
    "preview has no REST, CLI or MCP surface yet (#2069)"
)

SDK_BINDINGS: Final[dict[str, dict[str, Binding]]] = {
    "AnalyticsService": _service(
        {
            "list_metrics": "list_analytics_metrics",
            "query": "query_dataset_analytics query_release_analytics",
            "resolve_selection": "list_selection_occurrences",
            "compare": "compare_analytics",
        },
        lookup="occurrences query_unpaged selected_assets",
    ),
    "AnalyticsRefreshService": _service(
        {
            "status": "dataset_analytics_refresh",
            "launch": "launch_analytics_refresh",
            "refresh": "launch_analytics_refresh",
        }
    ),
    "CorrectionService": _service(
        {
            "plan": "get_selection_correction_plan",
            "create": "create_selection_corrections",
        }
    ),
    "CurationViewService": _service(
        {
            "create": "create_curation_view",
            "delete": "delete_curation_view",
            "freeze": "freeze_curation_view",
            "list": "list_curation_views",
            "revise": "revise_curation_view",
            "run": "run_curation_view",
            "set_item_status": "set_curation_item_status",
            "show": "get_curation_view",
        }
    ),
    "AnnotationService": _service(
        {
            "add": "add_annotations",
            "delete": "delete_annotations",
            "for_asset": "list_asset_annotations",
            "update": "update_annotations",
        },
        guard="require_annotation",
        transaction=(
            "add_in add_accepted_in delete_in update_in add_imported_in"
            " enter_unreviewed_in enter_accepted_unreviewed_in"
        ),
        lookup="get pinned_schema",
        orchestration="add_imported enter_unreviewed",
        infrastructure="announce",
    ),
    "BackupService": _service(
        {
            "backup": "backup_workspace",
            "check": "check_workspace",
            "recover": "recover_workspace",
            "restore": "restore_workspace",
            "verify": "verify_workspace",
        },
        orchestration="back_up_before_migrating",
    ),
    "BatchService": _service(
        {
            "add_assets": "add_batch_assets",
            "approve": "approve_batch",
            "asset_page": "list_batch_assets",
            "complete": "complete_batch",
            "create": "create_batch",
            "create_correction": "create_correction_batch",
            "delete": "delete_batch",
            "deletion": "get_batch_deletion",
            "finish": "finish_batch",
            "get": "get_batch",
            "jobs": "list_batch_jobs",
            "list": "list_batches",
            "remove_assets": "remove_batch_assets",
            "rename": "rename_batch",
            "repin": "repin_batch",
            "start": "start_batch",
        },
        guard=(
            "require_batch require_batch_head require_draft require_plannable require_pre_labelable"
        ),
        transaction="approve_in",
        lookup="assets holding latest_pre_label_job modalities pre_label_runs",
        orchestration="hold_draft",
    ),
    "CalibrationService": _service(
        {
            "asset_calibration": "get_asset_calibration",
            "clear_asset_calibration": "clear_asset_calibration",
            "clear_source_calibration": "clear_source_calibration",
            "set_asset_calibration": "set_asset_calibration",
            "set_source_calibration": "set_source_calibration",
            "source_calibration": "get_source_calibration",
        }
    ),
    "DatasetService": _service(
        {
            "annotations_for": "list_dataset_asset_annotations",
            "asset_page": "list_dataset_assets",
            "changes": "list_dataset_changes",
            "get": "get_dataset",
            "promote": "promote_batch",
            "remove_asset": "remove_dataset_asset",
            "stats": "dataset_stats",
        },
        {"member_asset_ids": _IDS},
        guard="require_dataset",
        lookup="assets promoted_asset_ids",
    ),
    "DepthService": _service(
        {
            "attach": "set_asset_depth",
            "get": "get_asset_depth",
            "read": "get_asset_depth_data",
            "remove": "clear_asset_depth",
        },
        guard="require_estimate_may_replace",
        orchestration="attach_estimate",
    ),
    "EmbeddingService": _service(
        {
            "embed": "embed_assets",
            "embed_confirmed": "embed_confirmed_regions",
            "listing": "list_asset_embeddings",
        },
        only={
            "current": _EMBEDDING_READS_STAY_IN_PROCESS,
            "list": _EMBEDDING_READS_STAY_IN_PROCESS,
            "read": _EMBEDDING_READS_STAY_IN_PROCESS,
        },
    ),
    "ExampleBankService": _service(
        only={
            name: _EXAMPLE_BANK_NO_ADAPTER_YET
            for name in ("add", "bank", "check", "remove", "revise", "snapshot")
        }
    ),
    "ExampleSuggestionService": _service(only={"suggest": _EXAMPLE_SUGGESTION_NO_ADAPTER_YET}),
    "SuggestionRefinementService": _service(only={"refine": _SUGGESTION_REFINEMENT_NO_ADAPTER_YET}),
    "ImportService": _service({"commit": "import_dataset", "inspect": "inspect_import"}),
    "InferenceConnectionService": _service(
        {
            "create": "create_inference_connection",
            "delete": "delete_inference_connection",
            "get": "get_inference_connection",
            "list": "list_inference_connections",
            "update": "update_inference_connection",
        },
        guard=(
            "require_checkable require_connection require_connection_named "
            "require_downloadable require_endpoint_testable"
        ),
        lookup="connection_jobs get_by_name live_job resolve",
        orchestration="record_endpoint_answer record_weights_missing record_weights_ready",
    ),
    "ImageMeasurementService": _service(
        {
            "status": "dataset_image_measurements",
            "launch": "launch_image_measurement",
            "measure": "launch_image_measurement",
        },
        lookup="kept decode",
    ),
    "IngestProfileService": _service(
        {
            "attempt": "get_ingest_profile",
            "inputs": "list_ingest_inputs",
            "batch": "get_batch_profile",
        }
    ),
    "IngestService": _service(
        {
            "asset": "get_asset",
            "assets": "list_project_assets",
            "backfill_thumbnails": "launch_thumbnail_backfill",
            "enqueue": "start_ingest",
            "get": "get_ingest_job",
            "ingest": "start_ingest",
            "list": "list_ingest_jobs",
            "open_content": "get_asset_content",
            "open_thumbnail": "get_asset_thumbnail",
            "points": "get_asset_points",
            "resume": "resume_ingest",
        },
        guard="require_job",
        lookup="resumable",
    ),
    "JobService": _service(
        {
            "abandon_pre_label_run": "abandon_pre_label_run",
            "assign": "assign_job",
            "batches_holding": "list_asset_batches",
            "cancel_pre_label": "cancel_background_job",
            "complete": "complete_job",
            "confirm_pre_labeled": "confirm_pre_labeled",
            "get": "get_job",
            "job_progress": "get_job_progress",
            "mark": "set_asset_progress",
            "next_pending": "next_pending_assets",
            "project_progress": "get_project_progress",
            "start": "start_job",
        },
        guard=(
            "require_job require_open_batch require_open_job require_pre_labelable "
            "require_writable_job"
        ),
        lookup=(
            "batch batch_of batch_progress interrupted_pre_label_run latest_pre_label_run live_job "
            "pre_label_runs "
            "with_progress"
        ),
        orchestration="hold_open_job starting_on_write",
    ),
    "PreprocessingRecipeService": _service(
        {
            "create": "create_preprocessing_recipe",
            "delete": "delete_preprocessing_recipe",
            "get": "get_preprocessing_recipe",
            "list": "list_preprocessing_recipes",
            "preview": "preview_preprocessing",
            "update": "update_preprocessing_recipe",
        },
        lookup="for_release usage",
    ),
    "PreviewScopeService": _service(
        {"split_members": "list_split_preview_members"},
        only={"open": _PREVIEWS_NO_ADAPTER_YET, "members": _PREVIEWS_NO_ADAPTER_YET},
    ),
    "ProjectService": _service(
        {
            "create": "create_project",
            "delete": "delete_project",
            "get": "get_project",
            "get_dataset": "get_project_dataset",
            "list": "list_projects",
            "rename": "update_project",
            "stats": "get_project_stats",
            "update": "update_project",
        },
        guard="require_dataset require_project_named",
        lookup="digests get_by_name preview previews resolve",
    ),
    "ProposalService": _service({"accept": "accept_proposals"}),
    "QualityService": _service(
        {
            "assess_dataset": "dataset_quality",
            "assess_embedding_outliers": "dataset_outliers",
            "assess_embedding_representativeness": "dataset_representativeness",
            "assess_embeddings": "dataset_embedding_evidence",
            "preview_embedding_subset": "dataset_subset",
            "project_embeddings": "dataset_projection",
            "assess_image_signals": "dataset_image_signals",
            "assess_near_duplicates": "find_near_duplicates",
            "assess_split_leakage": "release_split_leakage",
            "assess_release": "get_release_quality",
            "assess_suspect_annotations": "dataset_suspect_annotations",
            "assess_missing_annotations": "dataset_missing_annotations",
            "rank_review_queue": "dataset_review_queue",
        },
        only={"assess_scoped_missing_annotations": _SCOPED_DISCOVERY_NO_ADAPTER_YET},
        lookup="kept_measurements measure_images measurements",
    ),
    "ReleaseService": _service(
        {
            "assess_recipe": "assess_recipe",
            "assignment": "get_release_assignment",
            "check_export": "check_export",
            "export": "export_release",
            "get": "get_release",
            "list": "list_releases",
            "manifest": "get_release_manifest",
            "preview_split": "preview_release_split",
            "publish": "publish_release",
            "split_report": "get_release_split_report",
            "tags_naming": "list_asset_releases",
            "verify": "verify_release",
        },
        {"member_asset_ids": _IDS},
        guard="require_export_consent",
        lookup="get_by_tag open_manifest recipe_compatibility resolve",
    ),
    "SchemaDraftService": _service(
        {
            "discard": "discard_schema_draft",
            "get": "get_schema_draft",
            "publish": "publish_schema_draft",
            "save": "save_schema_draft",
        },
        lookup="require",
    ),
    "SchemaService": _service(
        {
            "blocking_assets": "list_blocking_assets",
            "compare": "compare_schema_versions",
            "create_version": "create_schema_version",
            "get": "get_schema_version",
            "get_active": "get_active_schema",
            "list_versions": "list_schema_versions",
            "preview": "preview_schema_change",
        },
        guard="require_active require_coherent",
        transaction="publish_in",
        lookup="active allowed_geometries",
    ),
    "SourceService": _service(
        {
            "asset_occurrences": "list_asset_occurrences",
            "get": "get_source",
            "list": "list_sources",
            "occurrences": "list_frame_occurrences",
            "register_images": "register_image_source",
            "register_point_clouds": "register_point_cloud_source",
        },
        {
            "overlap": (
                "the shared-frame report of one source; every server-side video ingest surface"
                " returns it as the result's `overlap`, and no adapter reads it on its own yet"
            )
        },
        guard="require_source",
        transaction=(
            "add_image_sequence_in add_occurrences_in add_point_cloud_sequence_in "
            "register_point_clouds_in"
        ),
        lookup="point_cloud_source_of",
    ),
    "SummaryService": _service({"summary": "get_home"}),
    "TokenService": _service(
        {"create": "create_token", "list": "list_tokens", "revoke": "revoke_token"},
        guard="require_token require_token_named",
        lookup="get get_by_name",
    ),
    "TrackService": _service(
        {
            "accept_proposals": "accept_track_proposals",
            "change_class": "set_track_class",
            "create": "create_track",
            "delete": "delete_track",
            "get": "get_track",
            "list": "list_tracks",
            "merge": "merge_tracks",
            "observe": "observe_track",
            "proposals": "get_track_proposals",
            "split": "split_track",
            "start": "start_track",
            "status": "get_track_status",
            "unobserve": "unobserve_track",
            "unobserve_many": "unobserve_track_many",
        },
        transaction="add_imported_in",
        orchestration="delete_with_annotations",
        lookup="seeds",
    ),
    "VectorComparisonService": _service(
        {
            "status": "get_vector_comparison",
            "launch": "launch_vector_comparison",
            "compare": "launch_vector_comparison",
        },
        lookup="kept",
    ),
    "VectorIndexService": _service(
        {"search": "search_similar"},
        only={
            "build": _VECTOR_INDEX_STAYS_IN_PROCESS,
            "query": _VECTOR_INDEX_STAYS_IN_PROCESS,
            "rebuild": _VECTOR_INDEX_STAYS_IN_PROCESS,
        },
    ),
    "VideoImportService": _service(
        {
            "abort": "abort_video_import",
            "append_frames": "append_video_import_frames",
            "commit": "commit_video_import",
            "get": "get_video_import",
            "start": "start_video_import",
        },
        guard="require_import",
    ),
    "VideoIngestService": _service({"ingest": "start_video_ingest"}, lookup="check"),
    FUNCTIONS: _service(
        {"replay_report": "replay_export_report"},
        infrastructure="export_environment resolve_workspace_root",
    ),
    "WorkspaceService": _service(
        {"init": "init_workspace"},
        guard="require_project_name",
        infrastructure="backups close is_absent normalize_project_name open unit_of_work",
    ),
}

MCP_DESTRUCTIVE: Final = frozenset(
    {
        "delete_batch",
        "delete_project",
        "delete_inference_connection",
        "delete_preprocessing_recipe",
        "delete_curation_view",
    }
)
"""MCP tools registered only when the server is started with destructive tools allowed."""

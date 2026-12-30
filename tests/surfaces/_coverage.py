"""Which surface offers each public operation, and how far parity is verified.

The REST operation list is **read** from the generated OpenAPI document; the CLI command
and MCP tool lists are read from the Typer app and the MCP registry. This module is the
only hand-kept part: one row per operation saying, for each surface, whether it is
offered, deliberately absent (with the documented limit), tracked by an open issue, or not
comparable. `test_surface_coverage.py` fails when the rows and the live surfaces disagree.

A row's ``parity`` says whether the surfaces that offer the operation are *compared*:
``Verified`` names the scenario verbs of `test_cross_surface_parity.py` that run it on
every offering surface; ``Pending`` is an honest "offered, not compared" owned by an issue.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

I_PARITY: Final = 1627
I_BATCH_CLI: Final = 1619
I_MCP_GAPS: Final = 1622


@dataclass(frozen=True)
class Limit:
    """A stated limit: the sentence in the named docs page that must keep saying it."""

    doc: str
    sentence: str
    reason: str


@dataclass(frozen=True)
class Offered:
    """The surface offers it under ``name``; ``narrowed_by`` names a documented narrowing."""

    name: str
    narrowed_by: str | None = None


@dataclass(frozen=True)
class Intended:
    """Deliberately not offered; ``limit`` keys ``LIMITS``."""

    limit: str


@dataclass(frozen=True)
class Tracked:
    """Not offered yet; an open issue owns closing the gap."""

    issue: int


@dataclass(frozen=True)
class NotApplicable:
    """Transport-specific: the surface has no meaningful counterpart."""

    reason: str


@dataclass(frozen=True)
class Verified:
    verbs: tuple[str, ...]


@dataclass(frozen=True)
class Pending:
    issue: int


Stance = Offered | Intended | Tracked | NotApplicable


@dataclass(frozen=True)
class Operation:
    """``rest`` is ``None`` for an operation REST really offers (its key is the operationId).

    ``sdk`` is ``None`` when `_sdk_coverage.SDK_BINDINGS` binds a public SDK member to the row;
    a row with no such member states here why the SDK does not offer it, or, for a sequence
    row, names the ``SequenceLabeling`` member that does.
    """

    cli: Stance
    mcp: Stance
    parity: Verified | Pending | None = None
    rest: Stance | None = None
    sdk: Stance | None = None


LIMITS: Final[dict[str, Limit]] = {
    "cancel-pre-label-only": Limit(
        "surfaces.md",
        "The CLI cancels only pre-labeling and sequence propose runs, and MCP only "
        "pre-labeling runs.",
        "a pre-labeling run writes into an open job, so each surface stops it by the job id",
    ),
    "mcp-sequence-cancel": Limit(
        "mcp.md",
        "**A sequence propose run is not cancelled by a tool**",
        "`propose_sequence` blocks, so cancelling its request stops the run it recorded",
    ),
    "missing-annotations-not-rest": Limit(
        "surfaces.md",
        "No missing-annotation suggestions over REST or in the browser.",
        "the browser has no consumer for it, and a route would grow the published API for none",
    ),
    "split-leakage-not-rest": Limit(
        "surfaces.md",
        "No split-leakage report over REST or in the browser.",
        "the browser has no consumer for it, and a route would grow the published API for none",
    ),
    "release-catalogue-not-rest": Limit(
        "analytics.md",
        "REST has no catalogue route for a release.",
        "the catalogue is the same for every scope, so the dataset's route already answers it",
    ),
    "analytics-judged-by-the-sdk": Limit(
        "analytics.md",
        "Everything else is judged by the SDK",
        "one judge gives one refusal, so the CLI and MCP name these bounds only in their help",
    ),
    "analytics-refused-before-the-call": Limit(
        "analytics.md",
        "exit 2 (`USAGE_ERROR` under `--json`), and by the MCP argument schema (`isError` true)",
        "a closed vocabulary is each client library's own to refuse, as for any other argument",
    ),
    "analytics-sdk-names-a-model": Limit(
        "analytics.md",
        "The SDK takes the model's identity, not `curated`.",
        "which model is curated is the inference package's to say, and the kernel imports none",
    ),
    "analytics-compare-project-not-rest": Limit(
        "analytics.md",
        "REST takes no project; its sides need only share one.",
        "a REST side names its scope by id, and the CLI and MCP resolve a tag inside a project",
    ),
    "import-over-rest": Limit(
        "surfaces.md",
        "No dataset import over REST or in the browser.",
        "a server-side path route would give every token holder an arbitrary-directory read",
    ),
    "curation": Limit(
        "surfaces.md",
        "MCP does not remove an asset from a dataset.",
        "what a dataset should contain is a person's judgement, not a step in producing one",
    ),
    "workspace-cli-only": Limit(
        "surfaces.md",
        "API tokens are CLI-only, and workspace creation is the CLI's or MCP's "
        "`init_workspace` alone.",
        "they act on the machine's own files and credentials",
    ),
    "workspace-backup-not-rest": Limit(
        "surfaces.md",
        "No workspace backup, verify or restore over REST or in the browser.",
        "a backup reads and writes directories of the machine that holds the workspace",
    ),
    "workspace-recovery-sdk-and-cli": Limit(
        "surfaces.md",
        "No workspace check or recovery over REST or MCP, or in the browser.",
        "both read and write directories of the machine that holds the workspace, and which"
        " copy to keep is a person's decision",
    ),
    "cli-no-suggest": Limit(
        "surfaces.md",
        "The CLI offers no point-click suggestion and no class detection.",
        "both are the annotation editor's preview; `inference propose` is the terminal's route",
    ),
    "mcp-never-tokens": Limit(
        "mcp.md",
        "**Never offered**: anything to do with tokens.",
        "an agent never holds the credentials that authorize it",
    ),
    "replay-not-rest": Limit(
        "mcp.md",
        "`replay_export_report` has none either",
        "it reads an export report from a path on the machine",
    ),
    "cli-synchronous-ingest": Limit(
        "cli.md",
        "The run is **synchronous**, and there is no `--resume`",
        "an ingest finishes inside the command, so there is no job to poll or resume;"
        " recovery by id after an interruption is #1625",
    ),
    "mcp-folded-into-parent": Limit(
        "mcp.md",
        "**Folded into a parent**",
        "the parent tool already reads it and a second tool is a second round trip",
    ),
    "mcp-no-poll": Limit(
        "mcp.md",
        "**Dropped, no poll to make**",
        "ingest is synchronous on MCP, so there is no job to poll; recovery by id after an"
        " interruption is #1625",
    ),
    "mcp-no-agent-caller": Limit(
        "mcp.md",
        "**Dropped, no agent caller**",
        "a person's judgement, an audit record or a read too large for an agent",
    ),
    "mcp-assignee": Limit("mcp.md", "`PUT /jobs/{id}/assignee`", "informational, a person's call"),
    "mcp-project-stats": Limit(
        "mcp.md", "`GET /projects/{id}/stats`", "`dataset_stats` counts the trunk, a different set"
    ),
    "mcp-points-bounded": Limit(
        "mcp.md",
        "**Points are thinned to 20000**",
        "a scan is JSON in a model's context, so it is sampled deterministically, never whole",
    ),
    "mcp-release-membership": Limit(
        "mcp.md",
        "**Release membership is paged**",
        "the whole frozen manifest is a token bill, so `list_release_assets` pages it",
    ),
    "mcp-dataset-asset-annotations": Limit(
        "mcp.md",
        "`GET /datasets/{id}/assets/{asset_id}/annotations`",
        "`list_asset_annotations` reads them through a job",
    ),
    "preprocessing-preview": Limit(
        "mcp.md",
        "`POST /projects/{id}/preprocessing-preview`",
        "renders one asset for the recipe editor; the CLI has `recipe preview`",
    ),
    "mcp-no-suggest": Limit(
        "mcp.md", "`POST /inference/suggest`", "the annotator's point-click preview"
    ),
    "mcp-no-detect": Limit(
        "mcp.md", "`POST /inference/detect`", "the annotator's class-detection preview"
    ),
    "mcp-start-job": Limit(
        "mcp.md", "`POST /jobs/{job_id}/start`", "a job auto-starts on the first write"
    ),
    "mcp-background-jobs": Limit(
        "mcp.md",
        "`GET /background-jobs`, `/background-jobs/{id}`",
        "long-running work the browser follows",
    ),
    "mcp-video-import": Limit(
        "mcp.md",
        "Browser-side video import",
        "the browser decodes and streams frames; a clip on the machine is `ingest`",
    ),
    "mcp-depth-samples": Limit(
        "mcp.md",
        "`GET /projects/{id}/assets/{asset_id}/depth/data`",
        "a dense float raster is not something a model reads; `get_depth` describes it",
    ),
    "mcp-home": Limit("mcp.md", "`GET /home`", "the landing-page summary for the UI"),
    "mcp-operator-abandon": Limit(
        "mcp.md",
        "`POST /jobs/{job_id}/pre-label/abandon`",
        "abandoning a run is an operator's decision; an agent-supplied flag is not consent",
    ),
}


def _o(name: str, narrowed_by: str | None = None) -> Offered:
    return Offered(name, narrowed_by)


def _no(limit: str) -> Intended:
    return Intended(limit)


def _todo(issue: int) -> Tracked:
    return Tracked(issue)


def _na(reason: str) -> NotApplicable:
    return NotApplicable(reason)


def _v(*verbs: str) -> Verified:
    return Verified(verbs)


_FOLDED = _no("mcp-folded-into-parent")
_OUTSIDE = _na("implemented outside the governed SDK services; adapters call it directly")
_BROWSER_ONLY = _na("the browser's upload protocol; a clip on the machine is `ingest`")

OPERATIONS: Final[dict[str, Operation]] = {
    "health": Operation(
        _na("an HTTP liveness probe"),
        _na("an HTTP liveness probe"),
        sdk=_na("an HTTP liveness probe"),
    ),
    "get_home": Operation(_na("the browser's landing summary"), _no("mcp-home"), _v("home_get")),
    "get_workspace_settings": Operation(
        _o("settings"), _o("get_workspace_settings"), _v("settings_get"), sdk=_OUTSIDE
    ),
    "list_projects": Operation(_o("project list"), _o("list_projects"), _v("project_list")),
    "create_project": Operation(_o("project create"), _o("create_project"), _v("project_create")),
    "get_project": Operation(_o("project show"), _o("get_project"), _v("project_get")),
    "update_project": Operation(_o("project update"), _o("update_project"), _v("project_update")),
    "delete_project": Operation(_o("project delete"), _o("delete_project"), _v("project_delete")),
    "get_project_stats": Operation(
        _o("project stats"), _no("mcp-project-stats"), _v("project_stats")
    ),
    "get_project_progress": Operation(
        _o("project progress"), _o("get_project"), _v("project_progress")
    ),
    "pre_label_project_batches": Operation(
        _o("project pre-label"), _o("pre_label_project"), _v("prelabel_project"), sdk=_OUTSIDE
    ),
    "create_schema_version": Operation(
        _o("schema apply"), _o("create_schema_version"), _v("schema_create")
    ),
    "list_schema_versions": Operation(_o("schema list"), _FOLDED, _v("schema_list")),
    "get_schema_version": Operation(_o("schema show"), _o("get_schema"), _v("schema_get_version")),
    "get_active_schema": Operation(_o("schema show"), _o("get_schema"), _v("schema_get_active")),
    "compare_schema_versions": Operation(
        _o("schema compare"), _o("compare_schema_versions"), _v("schema_compare")
    ),
    "preview_schema_change": Operation(
        _o("schema preview"), _o("preview_schema_change"), _v("schema_preview")
    ),
    "list_blocking_assets": Operation(
        _o("schema blocking-assets"), _o("list_blocking_assets"), _v("schema_blocking")
    ),
    "get_schema_draft": Operation(_o("schema draft show"), _o("get_schema_draft"), _v("draft_get")),
    "save_schema_draft": Operation(
        _o("schema draft set"), _o("set_schema_draft"), _v("draft_save")
    ),
    "discard_schema_draft": Operation(
        _o("schema draft clear"), _o("clear_schema_draft"), _v("draft_discard")
    ),
    "publish_schema_draft": Operation(
        _o("schema draft publish"), _o("publish_schema_draft"), _v("draft_publish")
    ),
    "list_geometries": Operation(
        _o("geometry list"), _o("list_geometries"), _v("geometry_list"), sdk=_OUTSIDE
    ),
    "register_image_source": Operation(_o("ingest"), _o("ingest"), _v("ingest")),
    "register_point_cloud_source": Operation(
        _o("ingest"), _o("ingest"), _v("source_register_points")
    ),
    "list_sources": Operation(_o("source list"), _o("list_sources"), _v("source_list")),
    "get_ingest_profile": Operation(
        _o("source ingest-profile"), _o("get_ingest_profile"), _v("ingest_profile")
    ),
    "list_ingest_inputs": Operation(
        _o("source ingest-inputs"), _o("list_ingest_inputs"), _v("ingest_inputs")
    ),
    "get_source": Operation(_o("source show"), _FOLDED, _v("source_get")),
    "list_frame_occurrences": Operation(
        _o("track occurrences"), _o("list_frame_occurrences"), _v("track_occurrences")
    ),
    "get_source_calibration": Operation(
        _o("calibration show"), _o("get_calibration"), _v("calibration_source_get")
    ),
    "set_source_calibration": Operation(
        _o("calibration set"), _o("set_calibration"), _v("calibration_source_set")
    ),
    "clear_source_calibration": Operation(
        _o("calibration clear"), _o("clear_calibration"), _v("calibration_source_clear")
    ),
    "get_asset_calibration": Operation(
        _o("calibration show"), _o("get_calibration"), _v("calibration_asset_get")
    ),
    "set_asset_calibration": Operation(
        _o("calibration set"), _o("set_calibration"), _v("calibration_asset_set")
    ),
    "clear_asset_calibration": Operation(
        _o("calibration clear"), _o("clear_calibration"), _v("calibration_asset_clear")
    ),
    "start_ingest": Operation(_o("ingest"), _o("ingest"), _v("ingest")),
    "list_ingest_jobs": Operation(
        _no("cli-synchronous-ingest"), _no("mcp-no-poll"), _v("ingest_job_list")
    ),
    "get_ingest_job": Operation(
        _no("cli-synchronous-ingest"), _no("mcp-no-poll"), _v("ingest_job_get")
    ),
    "resume_ingest": Operation(
        _no("cli-synchronous-ingest"), _no("mcp-no-poll"), _v("ingest_job_resume")
    ),
    "start_video_import": Operation(
        _BROWSER_ONLY, _no("mcp-video-import"), _v("video_import_start")
    ),
    "get_video_import": Operation(_BROWSER_ONLY, _no("mcp-video-import"), _v("video_import_get")),
    "abort_video_import": Operation(
        _BROWSER_ONLY, _no("mcp-video-import"), _v("video_import_abort")
    ),
    "append_video_import_frames": Operation(
        _BROWSER_ONLY, _no("mcp-video-import"), _v("video_import_append")
    ),
    "commit_video_import": Operation(
        _BROWSER_ONLY, _no("mcp-video-import"), _v("video_import_commit")
    ),
    "start_video_ingest": Operation(_o("ingest"), _o("ingest"), _v("ingest_video")),
    "list_project_assets": Operation(_o("asset list"), _o("list_project_assets"), _v("asset_list")),
    "get_asset": Operation(_o("asset show"), _o("get_asset"), _v("asset_get")),
    "list_asset_batches": Operation(
        _o("asset batches"), _o("list_asset_batches"), _v("asset_batches")
    ),
    "list_asset_occurrences": Operation(
        _o("track occurrences"), _o("list_asset_occurrences"), _v("asset_occurrences")
    ),
    "get_asset_content": Operation(_o("asset content"), _o("get_asset_image"), _v("asset_content")),
    "get_asset_thumbnail": Operation(
        _o("asset thumbnail"), _o("get_asset_image"), _v("asset_thumbnail")
    ),
    "get_asset_points": Operation(
        _o("asset points"), _o("get_asset_points", "mcp-points-bounded"), _v("asset_points")
    ),
    "get_asset_depth": Operation(_o("depth show"), _o("get_depth"), _v("depth_get")),
    "set_asset_depth": Operation(_o("depth set"), _o("set_depth"), _v("depth_set")),
    "estimate_asset_depth": Operation(
        _o("depth estimate"), _o("estimate_depth"), _v("depth_estimate"), sdk=_OUTSIDE
    ),
    "clear_asset_depth": Operation(_o("depth clear"), _o("clear_depth"), _v("depth_clear")),
    "embed_assets": Operation(_o("embed run"), _o("embed_assets"), _v("embed_assets")),
    "embed_confirmed_regions": Operation(
        _o("embed run"), _o("embed_confirmed_regions"), _v("embed_confirmed_regions")
    ),
    "list_asset_embeddings": Operation(
        _o("embed list"), _o("list_asset_embeddings"), _v("embed_list")
    ),
    "dataset_embedding_evidence": Operation(
        _o("dataset embeddings"), _o("get_embedding_evidence"), _v("embed_evidence")
    ),
    "dataset_outliers": Operation(
        _o("dataset outliers"), _o("get_embedding_outliers"), _v("embed_outliers")
    ),
    "dataset_representativeness": Operation(
        _o("dataset representativeness"),
        _o("get_embedding_representativeness"),
        _v("embed_representativeness"),
    ),
    "dataset_projection": Operation(
        _o("dataset projection"),
        _o("get_embedding_projection"),
        _v("embed_projection"),
    ),
    "dataset_subset": Operation(
        _o("dataset subset"), _o("get_embedding_subset"), _v("embed_subset")
    ),
    "search_similar": Operation(_o("embed search"), _o("search_similar"), _v("embed_search")),
    "find_near_duplicates": Operation(
        _o("embed near-duplicates"), _o("find_near_duplicates"), _v("embed_near_duplicates")
    ),
    "get_asset_depth_data": Operation(
        _o("depth export"), _no("mcp-depth-samples"), _v("depth_data")
    ),
    "launch_thumbnail_backfill": Operation(
        _o("backfill-thumbnails"), _o("backfill_thumbnails"), _v("thumbnail_backfill")
    ),
    "create_batch": Operation(_o("batch create"), _o("create_batch"), _v("batch_create")),
    "list_batches": Operation(_o("batch list"), _o("list_batches"), _v("batch_list")),
    "get_batch": Operation(_o("batch show"), _o("get_batch"), _v("batch_show")),
    "get_batch_profile": Operation(
        _o("batch profile"), _o("get_batch_profile"), _v("batch_profile")
    ),
    "rename_batch": Operation(_o("batch rename"), _o("rename_batch"), _v("batch_rename")),
    "delete_batch": Operation(_o("batch delete"), _o("delete_batch"), _v("batch_delete")),
    "get_batch_deletion": Operation(_o("batch delete"), _o("delete_batch"), _v("batch_deletion")),
    "approve_batch": Operation(
        _o("batch approve"), _o("approve_batch"), _v("batch_approve", "batch_approval_start")
    ),
    "start_batch": Operation(_o("batch start"), _o("start_batch"), _v("batch_start")),
    "repin_batch": Operation(_o("batch repin"), _o("repin_batch"), _v("batch_repin")),
    "complete_batch": Operation(_o("batch complete"), _o("complete_batch"), _v("batch_complete")),
    "finish_batch": Operation(_o("batch finish"), _o("finish_batch"), _v("batch_finish")),
    "create_correction_batch": Operation(
        _o("batch correct"), _o("create_correction_batch"), _v("batch_correct")
    ),
    "pre_label_plan": Operation(
        _o("inference plan"), _o("get_pre_label_plan"), _v("prelabel_plan"), sdk=_OUTSIDE
    ),
    "pre_label_batch": Operation(
        _o("batch pre-label"), _o("pre_label_batch"), _v("prelabel_batch"), sdk=_OUTSIDE
    ),
    "list_batch_jobs": Operation(_o("job list"), _FOLDED, _v("batch_jobs")),
    "list_batch_assets": Operation(_o("batch assets"), _o("list_batch_assets"), _v("batch_assets")),
    "add_batch_assets": Operation(
        _o("batch add-assets"), _o("add_batch_assets"), _v("batch_add_assets")
    ),
    "remove_batch_assets": Operation(
        _o("batch remove-assets"), _o("remove_batch_assets"), _v("batch_remove_assets")
    ),
    "promote_batch": Operation(_o("batch promote"), _o("promote_batch"), _v("batch_promote")),
    "get_job": Operation(_o("job show"), _o("get_job"), _v("job_show")),
    "get_job_progress": Operation(_o("job progress"), _FOLDED, _v("job_progress")),
    "start_job": Operation(_o("job start"), _no("mcp-start-job"), _v("job_start")),
    "pre_label_job": Operation(
        _o("job pre-label"),
        _o("pre_label_job"),
        _v("prelabel_job", "prelabel_class_floors"),
        sdk=_OUTSIDE,
    ),
    "complete_job": Operation(_o("job complete"), _o("complete_job"), _v("job_complete")),
    "abandon_pre_label_run": Operation(
        _o("job abandon-pre-label"), _no("mcp-operator-abandon"), _v("abandon_pre_label")
    ),
    "assign_job": Operation(_o("job assign"), _no("mcp-assignee"), _v("job_assign")),
    "next_pending_assets": Operation(_o("job next"), _o("next_pending_assets"), _v("job_next")),
    "set_asset_progress": Operation(_o("job mark"), _o("set_asset_progress"), _v("job_mark")),
    "confirm_pre_labeled": Operation(
        _o("job confirm-pre-labeled"), _o("confirm_pre_labeled"), _v("confirm_pre_labeled")
    ),
    "propose_annotations": Operation(
        _o("inference propose"),
        _o("propose_annotations"),
        _v("proposal_propose"),
        sdk=_OUTSIDE,
    ),
    "validate_inference_pipeline": Operation(
        _o("inference pipeline validate"),
        _o("validate_pipeline"),
        _v("pipeline_validate"),
        sdk=_OUTSIDE,
    ),
    "accept_proposals": Operation(
        _o("inference accept"), _o("accept_proposals"), _v("proposal_accept")
    ),
    "propose_tracks_job": Operation(
        _o("track propose"), _o("propose_tracks"), _v("track_propose"), sdk=_OUTSIDE
    ),
    "get_track_proposals": Operation(
        _o("track proposals"), _o("get_track_proposals"), _v("track_proposals")
    ),
    "accept_track_proposals": Operation(
        _o("track accept-proposals"), _o("accept_track_proposals"), _v("track_accept")
    ),
    "propose_sequence_job": Operation(
        _o("sequence propose"),
        _o("propose_sequence"),
        _v("sequence_propose"),
        sdk=_o("SequenceLabeling.propose"),
    ),
    "get_sequence_run": Operation(
        _o("sequence show"),
        _o("get_sequence_run"),
        _v("sequence_run"),
        sdk=_o("SequenceLabeling.run"),
    ),
    "review_sequence_proposals": Operation(
        _o("sequence review"),
        _o("review_sequence_proposals"),
        _v("sequence_review"),
        sdk=_o("SequenceLabeling.review"),
    ),
    "accept_sequence_proposals": Operation(
        _o("sequence accept"),
        _o("accept_sequence_proposals"),
        _v("sequence_accept"),
        sdk=_o("SequenceLabeling.accept"),
    ),
    "refresh_sequence_proposals": Operation(
        _o("sequence refresh"),
        _o("refresh_sequence_proposals"),
        _v("sequence_refresh"),
        sdk=_o("SequenceLabeling.refresh"),
    ),
    "list_asset_annotations": Operation(
        _o("annotation list"), _o("list_asset_annotations"), _v("annotation_list")
    ),
    "add_annotations": Operation(_o("annotation add"), _o("add_annotations"), _v("annotation_add")),
    "update_annotations": Operation(
        _o("annotation update"), _o("update_annotations"), _v("annotation_update")
    ),
    "delete_annotations": Operation(
        _o("annotation delete"), _o("delete_annotations"), _v("annotation_delete")
    ),
    "list_tracks": Operation(_o("track list"), _o("list_tracks"), _v("track_list")),
    "create_track": Operation(_o("track create"), _o("create_track"), _v("track_create")),
    "get_track": Operation(_o("track show"), _o("get_track"), _v("track_get")),
    "get_track_status": Operation(_o("track status"), _o("get_track_status"), _v("track_status")),
    "start_track": Operation(_o("track start"), _o("start_track"), _v("track_start")),
    "observe_track": Operation(_o("track observe"), _o("observe_track"), _v("track_observe")),
    "unobserve_track": Operation(
        _o("track unobserve"), _o("unobserve_track"), _v("track_unobserve")
    ),
    "unobserve_track_many": Operation(
        _o("track unobserve"), _o("unobserve_tracks"), _v("track_unobserve_many")
    ),
    "set_track_class": Operation(
        _o("track set-class"), _o("set_track_class"), _v("track_set_class")
    ),
    "merge_tracks": Operation(_o("track merge"), _o("merge_tracks"), _v("track_merge")),
    "split_track": Operation(_o("track split"), _o("split_track"), _v("track_split")),
    "delete_track": Operation(_o("track delete"), _o("delete_track"), _v("track_delete")),
    "get_project_dataset": Operation(_o("project dataset"), _FOLDED, _v("project_dataset_read")),
    "get_dataset": Operation(_o("dataset show"), _FOLDED, _v("dataset_read")),
    "dataset_stats": Operation(_o("dataset stats"), _o("dataset_stats"), _v("dataset_stats_read")),
    "list_analytics_metrics": Operation(
        _o("analytics metrics"), _o("list_analytics_metrics"), _v("analytics_metrics")
    ),
    "list_release_analytics_metrics": Operation(
        _o("analytics metrics"),
        _o("list_analytics_metrics"),
        _v("analytics_metrics_release"),
        rest=_no("release-catalogue-not-rest"),
    ),
    "query_dataset_analytics": Operation(
        _o("analytics query"), _o("query_analytics"), _v("analytics_query")
    ),
    "query_release_analytics": Operation(
        _o("analytics query"), _o("query_analytics"), _v("analytics_query_release")
    ),
    "compare_analytics": Operation(
        _o("analytics compare"), _o("compare_analytics"), _v("analytics_compare")
    ),
    "get_vector_comparison": Operation(
        _o("dataset vector-comparison"),
        _o("get_vector_comparison"),
        _v("vector_comparison_read"),
    ),
    "launch_vector_comparison": Operation(
        _o("dataset compare-vectors"), _o("compare_vectors"), _v("vector_comparison_run")
    ),
    "list_selection_occurrences": Operation(
        _o("analytics occurrences"),
        _o("list_selection_occurrences"),
        _v("analytics_occurrences"),
    ),
    "get_selection_correction_plan": Operation(
        _o("analytics correct"),
        _o("get_selection_correction_plan"),
        _v("analytics_correction_plan"),
    ),
    "create_selection_corrections": Operation(
        _o("analytics correct"),
        _o("create_selection_corrections"),
        _v("analytics_correct"),
    ),
    "dataset_quality": Operation(
        _o("dataset quality"), _o("get_quality_report"), _v("quality_dataset")
    ),
    "dataset_image_signals": Operation(
        _o("dataset image-signals"), _o("get_image_signals"), _v("image_signals")
    ),
    "dataset_image_measurements": Operation(
        _o("dataset image-measurements"),
        _o("get_image_measurements"),
        _v("image_measurements_read"),
    ),
    "launch_image_measurement": Operation(
        _o("dataset measure-images"), _o("measure_images"), _v("image_measurement_run")
    ),
    "dataset_analytics_refresh": Operation(
        _o("dataset analytics-refresh"),
        _o("get_analytics_refresh"),
        _v("analytics_refresh_read"),
    ),
    "launch_analytics_refresh": Operation(
        _o("dataset refresh-analytics"), _o("refresh_analytics"), _v("analytics_refresh_run")
    ),
    "dataset_missing_annotations": Operation(
        _o("dataset missing-annotations"),
        _o("get_missing_annotations"),
        _v("missing_annotations"),
        rest=_no("missing-annotations-not-rest"),
    ),
    "dataset_review_queue": Operation(
        _o("dataset review-queue"),
        _o("get_review_queue"),
        _v("review_queue"),
    ),
    "dataset_suspect_annotations": Operation(
        _o("dataset suspect-annotations"),
        _o("get_suspect_annotations"),
        _v("suspect_annotations"),
    ),
    "list_dataset_assets": Operation(
        _o("dataset assets"), _no("mcp-no-agent-caller"), _v("dataset_assets_read")
    ),
    "list_dataset_asset_annotations": Operation(
        _o("dataset annotations"),
        _no("mcp-dataset-asset-annotations"),
        _v("dataset_annotations_read"),
    ),
    "remove_dataset_asset": Operation(
        _o("dataset remove-asset"), _no("curation"), _v("dataset_remove_asset")
    ),
    "list_dataset_changes": Operation(
        _o("dataset changes"), _o("list_dataset_changes"), _v("dataset_changes")
    ),
    "publish_release": Operation(
        _o("release publish"), _o("publish_release"), _v("release_publish")
    ),
    "list_releases": Operation(_o("release list"), _o("list_releases"), _v("releases_read")),
    "get_release": Operation(_o("release show"), _FOLDED, _v("release_read")),
    "get_release_manifest": Operation(
        _o("release manifest"), _no("mcp-release-membership"), _v("release_manifest_read")
    ),
    "get_release_assignment": Operation(
        _o("release assignment"),
        _o("list_release_assets", "mcp-release-membership"),
        _v("release_assignment_read"),
    ),
    "list_asset_releases": Operation(
        _o("asset releases"),
        _o("list_asset_releases"),
        _v("asset_releases_read"),
        rest=_na("no route; the browser reads release tags beside each dataset asset"),
    ),
    "verify_release": Operation(
        _o("release verify"), _o("verify_release"), _v("release_verify_read")
    ),
    "get_release_split_report": Operation(
        _o("release split-report"), _o("get_split_report"), _v("release_split_report_read")
    ),
    "preview_release_split": Operation(
        _o("release split-preview"),
        _o("preview_split"),
        _v("release_split_preview_read"),
    ),
    "list_split_preview_members": Operation(
        _o("release split-preview-members"),
        _o("list_split_preview_members"),
        _v("release_split_members_read"),
        sdk=_o("PreviewScopeService.split_members"),
    ),
    "release_split_leakage": Operation(
        _o("release split-leakage"),
        _o("find_split_leakage"),
        _v("release_split_leakage"),
        rest=_no("split-leakage-not-rest"),
    ),
    "get_release_quality": Operation(
        _o("release quality"), _o("get_quality_report"), _v("quality_release")
    ),
    "check_export": Operation(_o("export"), _o("check_export"), _v("export_check")),
    "export_release": Operation(_o("export"), _o("export_release"), _v("export")),
    "assess_recipe": Operation(_o("recipe assess"), _o("assess_recipe"), _v("recipe_assess_read")),
    "list_formats": Operation(
        _o("format list"), _o("list_formats"), _v("formats_read"), sdk=_OUTSIDE
    ),
    "format_matrix": Operation(
        _o("format matrix"), _o("format_matrix"), _v("format_matrix_read"), sdk=_OUTSIDE
    ),
    "list_export_targets": Operation(
        _o("target list"), _o("list_export_targets"), _v("targets_read"), sdk=_OUTSIDE
    ),
    "create_curation_view": Operation(
        _o("curation view create"), _o("create_curation_view"), _v("curation_create")
    ),
    "list_curation_views": Operation(
        _o("curation view list"), _o("list_curation_views"), _v("curation_list")
    ),
    "get_curation_view": Operation(
        _o("curation view show"), _o("get_curation_view"), _v("curation_show")
    ),
    "revise_curation_view": Operation(
        _o("curation view revise"), _o("revise_curation_view"), _v("curation_revise")
    ),
    "run_curation_view": Operation(
        _o("curation view run"), _o("run_curation_view"), _v("curation_run")
    ),
    "freeze_curation_view": Operation(
        _o("curation view freeze"), _o("freeze_curation_view"), _v("curation_freeze")
    ),
    "set_curation_item_status": Operation(
        _o("curation view status"), _o("set_curation_item_status"), _v("curation_status")
    ),
    "delete_curation_view": Operation(
        _o("curation view delete"), _o("delete_curation_view"), _v("curation_delete")
    ),
    "create_preprocessing_recipe": Operation(
        _o("recipe create"), _o("create_preprocessing_recipe"), _v("recipe_create")
    ),
    "list_preprocessing_recipes": Operation(
        _o("recipe list"), _o("list_preprocessing_recipes"), _v("recipe_list")
    ),
    "get_preprocessing_recipe": Operation(
        _o("recipe show"), _o("get_preprocessing_recipe"), _v("recipe_get")
    ),
    "update_preprocessing_recipe": Operation(
        _o("recipe update"), _o("update_preprocessing_recipe"), _v("recipe_update")
    ),
    "delete_preprocessing_recipe": Operation(
        _o("recipe delete"), _o("delete_preprocessing_recipe"), _v("recipe_delete")
    ),
    "preview_preprocessing": Operation(
        _o("recipe preview"), _no("preprocessing-preview"), _v("recipe_preview")
    ),
    "list_augmentation_operations": Operation(
        _o("recipe operations"),
        _o("list_augmentation_operations"),
        _v("recipe_operations"),
        sdk=_OUTSIDE,
    ),
    "list_recipe_presets": Operation(
        _o("recipe presets"), _o("list_recipe_presets"), _v("recipe_presets"), sdk=_OUTSIDE
    ),
    "list_inference_connections": Operation(
        _o("inference list"), _o("list_inference_connections"), _v("connection_list")
    ),
    "create_inference_connection": Operation(
        _o("inference create"), _o("create_inference_connection"), _v("connection_create")
    ),
    "get_inference_connection": Operation(
        _o("inference show"), _o("get_inference_connection"), _v("connection_get")
    ),
    "update_inference_connection": Operation(
        _o("inference update"), _o("update_inference_connection"), _v("connection_update")
    ),
    "delete_inference_connection": Operation(
        _o("inference delete"), _o("delete_inference_connection"), _v("connection_delete")
    ),
    "download_connection_weights": Operation(
        _o("inference download"),
        _o("download_connection_weights"),
        _v("connection_download"),
        sdk=_OUTSIDE,
    ),
    "check_connection_integrity": Operation(
        _o("inference check-integrity"),
        _o("check_connection_integrity"),
        _v("connection_check"),
        sdk=_OUTSIDE,
    ),
    "test_connection_endpoint": Operation(
        _o("inference test-endpoint"),
        _o("test_inference_connection"),
        _v("connection_test_endpoint"),
        sdk=_OUTSIDE,
    ),
    "inference_download_size": Operation(
        _o("inference size"), _o("model_download_size"), _v("inference_size"), sdk=_OUTSIDE
    ),
    "list_providers": Operation(
        _o("inference providers"), _o("list_providers"), _v("inference_providers"), sdk=_OUTSIDE
    ),
    "suggest_region": Operation(_no("cli-no-suggest"), _no("mcp-no-suggest"), sdk=_OUTSIDE),
    "detect_instances": Operation(_no("cli-no-suggest"), _no("mcp-no-detect"), sdk=_OUTSIDE),
    "get_background_job": Operation(
        _o("background-job show"),
        _no("mcp-background-jobs"),
        _v("background_job_get"),
        sdk=_OUTSIDE,
    ),
    "list_background_jobs": Operation(
        _o("background-job list"),
        _no("mcp-background-jobs"),
        _v("background_job_list"),
        sdk=_OUTSIDE,
    ),
    "get_background_job_artifact": Operation(
        _o("background-job artifact"),
        _no("mcp-background-jobs"),
        _v("background_job_artifact"),
        sdk=_OUTSIDE,
    ),
    "cancel_background_job": Operation(
        _o("job cancel-pre-label", "cancel-pre-label-only"),
        _o("cancel_pre_label", "cancel-pre-label-only"),
        _v("cancel_job", "cancel_pre_label"),
    ),
    # Not an operationId: REST stops a sequence run with `cancel_background_job` above.
    "cancel_sequence_run": Operation(
        _o("sequence cancel"),
        _no("mcp-sequence-cancel"),
        _v("sequence_cancel"),
        rest=_o("cancel_background_job"),
        sdk=_o("SequenceLabeling.cancel"),
    ),
    # Machine-local work with no REST route: the key is a name of ours, not an operationId.
    "import_dataset": Operation(
        _o("import"),
        _o("import_dataset"),
        _v("import_dataset"),
        rest=_no("import-over-rest"),
    ),
    "inspect_import": Operation(
        _o("import"), _o("inspect_import"), _v("import_inspect"), rest=_no("import-over-rest")
    ),
    "replay_export_report": Operation(
        _o("recipe replay"),
        _o("replay_export_report"),
        _v("report_replay"),
        rest=_no("replay-not-rest"),
    ),
    "backup_workspace": Operation(
        _o("workspace backup"),
        _o("backup_workspace"),
        _v("workspace_backup"),
        rest=_no("workspace-backup-not-rest"),
    ),
    "verify_workspace": Operation(
        _o("workspace verify"),
        _o("verify_workspace"),
        _v("workspace_verify"),
        rest=_no("workspace-backup-not-rest"),
    ),
    "restore_workspace": Operation(
        _o("workspace restore"),
        _o("restore_workspace"),
        _v("workspace_restore"),
        rest=_no("workspace-backup-not-rest"),
    ),
    "check_workspace": Operation(
        _o("workspace check"),
        _no("workspace-recovery-sdk-and-cli"),
        _v("workspace_check"),
        rest=_no("workspace-recovery-sdk-and-cli"),
    ),
    "recover_workspace": Operation(
        _o("workspace recover"),
        _no("workspace-recovery-sdk-and-cli"),
        _v("workspace_recover"),
        rest=_no("workspace-recovery-sdk-and-cli"),
    ),
    "init_workspace": Operation(
        _o("init"), _o("init_workspace"), _v("workspace_init"), rest=_no("workspace-cli-only")
    ),
    "create_token": Operation(
        _o("token create"),
        _no("mcp-never-tokens"),
        _v("token_create"),
        rest=_no("workspace-cli-only"),
    ),
    "list_tokens": Operation(
        _o("token list"),
        _no("mcp-never-tokens"),
        _v("token_list"),
        rest=_no("workspace-cli-only"),
    ),
    "revoke_token": Operation(
        _o("token revoke"),
        _no("mcp-never-tokens"),
        _v("token_revoke"),
        rest=_no("workspace-cli-only"),
    ),
    "serve_rest": Operation(
        _o("server"),
        _na("a stdio server cannot launch the HTTP server"),
        rest=_na("the server is the REST surface"),
        sdk=_na("the server is the REST surface"),
    ),
    "serve_mcp": Operation(
        _o("mcp"),
        _na("the server is the MCP surface"),
        rest=_na("a launcher, not an operation"),
        sdk=_na("a launcher, not an operation"),
    ),
}

SEQUENCE_OPERATIONS: Final = (
    "propose_sequence_job",
    "get_sequence_run",
    "review_sequence_proposals",
    "accept_sequence_proposals",
    "refresh_sequence_proposals",
    "cancel_sequence_run",
)
"""Held to a stricter rule: every offering surface runs a scenario, every other states why."""

SEQUENCE_SDK_ONLY: Final[dict[str, str]] = {
    "SequenceLabeling.check": "the validation `propose` and the REST route run before anything"
    " is queued or recorded; no surface offers it alone",
    "SequenceLabeling.check_refresh": "the validation `refresh` and the REST route run before"
    " anything is queued or recorded; no surface offers it alone",
}

EDITOR_SOURCES: Final = (
    "frontend/ui-core/src/annotator/propagationQueries.ts",
    "frontend/ui-core/src/annotator/trackProposalQueries.ts",
)
"""The editor modules whose hooks send sequence requests; each is read as text."""

EDITOR_SEQUENCE: Final[dict[str, Stance]] = {
    "propose_sequence_job": Offered("useProposeSequence"),
    "get_sequence_run": Offered("useSequenceRun"),
    "review_sequence_proposals": Offered("useSequenceReview"),
    "accept_sequence_proposals": Offered("useAcceptSequenceProposals"),
    "refresh_sequence_proposals": Offered("useRefreshSequence"),
    "cancel_sequence_run": Offered("useCancelBackgroundJob"),
}
"""The browser editor's column of each sequence row: the hook that sends the row's REST request,
replayed against `tests/fixtures/wire_sequences.json`, or a limit or a reason."""


_JUDGED_BY_SDK: Final[dict[str, tuple[str, ...]]] = {
    "group_by": ("choices",),
    "bins": ("minimum", "maximum"),
    "limit": ("minimum", "maximum"),
    "offset": ("minimum",),
    "min_relative_area": ("minimum", "maximum"),
    "max_aspect_ratio": ("minimum", "maximum"),
    "classes": ("max_items",),
    "geometry_kinds": ("max_items",),
    "splits": ("max_items",),
}

ANALYTICS_UNPUBLISHED: Final[dict[tuple[str, str, str], str]] = {
    ("embedding_model", "sdk", "choices"): "analytics-sdk-names-a-model",
    **{
        (name, surface, aspect): "analytics-judged-by-the-sdk"
        for name, aspects in _JUDGED_BY_SDK.items()
        for aspect in aspects
        for surface in ("cli", "mcp")
    },
}
"""(parameter, surface, constraint) -> the limit that says why the surface does not publish it."""

ANALYTICS_ABSENT: Final[dict[tuple[str, str, str, str], str]] = {
    ("compare_analytics", "project", "rest", "absent"): "analytics-compare-project-not-rest",
}
"""(operation, parameter, surface, "absent") -> the limit that says why it takes no such one."""

ANALYTICS_REFUSALS: Final[dict[str, tuple[str, dict[str, tuple[int | bool, str | None]]]]] = {
    "published": (
        "analytics-refused-before-the-call",
        {"rest": (422, "VALIDATION_ERROR"), "cli": (2, "USAGE_ERROR"), "mcp": (True, None)},
    ),
    "judged": (
        "analytics-judged-by-the-sdk",
        {"rest": (422, "VALIDATION_ERROR"), "cli": (1, "VALIDATION_ERROR")}
        | {"mcp": (False, "VALIDATION_ERROR")},
    ),
}
"""How a bad value is refused where the surface publishes the constraint, and where the SDK judges
it: the HTTP status, exit code or ``isError``, and the code, which an MCP argument error lacks."""

_BY_SCENARIO: Final = "it takes no metric or knob; its scenarios compare whole answers"
ANALYTICS_ELSEWHERE: Final[dict[str, str]] = {
    "list_analytics_metrics": "it takes only a scope; `ANSWERS` compares its fields",
    "get_vector_comparison": _BY_SCENARIO,
    "launch_vector_comparison": _BY_SCENARIO,
    "get_selection_correction_plan": _BY_SCENARIO,
    "create_selection_corrections": _BY_SCENARIO,
}
"""Analytics operations whose request the contract test does not read, and why."""

ANALYTICS_LIMITS: Final = frozenset(
    (
        *ANALYTICS_UNPUBLISHED.values(),
        *ANALYTICS_ABSENT.values(),
        *(limit for limit, _ in ANALYTICS_REFUSALS.values()),
    )
)

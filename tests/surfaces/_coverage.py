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
    a row with no such member states here why the SDK does not offer it.
    """

    cli: Stance
    mcp: Stance
    parity: Verified | Pending | None = None
    rest: Stance | None = None
    sdk: Stance | None = None


LIMITS: Final[dict[str, Limit]] = {
    "cancel-pre-label-only": Limit(
        "surfaces.md",
        "The CLI and MCP cancel only pre-labeling runs.",
        "a pre-labeling run writes into an open job, so each surface stops it by the job id",
    ),
    "split-preview-not-rest": Limit(
        "surfaces.md",
        "No split preview over REST or in the browser.",
        "the browser has no consumer for it, and a route would grow the published API for none",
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


_P = Pending(I_PARITY)
_FOLDED = _no("mcp-folded-into-parent")
_OUTSIDE = _na("implemented outside the governed SDK services; adapters call it directly")
_BROWSER_ONLY = _na("the browser's upload protocol; a clip on the machine is `ingest`")

OPERATIONS: Final[dict[str, Operation]] = {
    "health": Operation(
        _na("an HTTP liveness probe"),
        _na("an HTTP liveness probe"),
        sdk=_na("an HTTP liveness probe"),
    ),
    "get_home": Operation(_na("the browser's landing summary"), _no("mcp-home"), _P),
    "get_workspace_settings": Operation(
        _o("settings"), _o("get_workspace_settings"), _P, sdk=_OUTSIDE
    ),
    "list_projects": Operation(_o("project list"), _o("list_projects"), _P),
    "create_project": Operation(_o("project create"), _o("create_project"), _P),
    "get_project": Operation(_o("project show"), _o("get_project"), _P),
    "update_project": Operation(_o("project update"), _o("update_project"), _P),
    "delete_project": Operation(_o("project delete"), _o("delete_project"), _P),
    "get_project_stats": Operation(_o("project stats"), _no("mcp-project-stats"), _P),
    "get_project_progress": Operation(_o("project progress"), _o("get_project"), _P),
    "pre_label_project_batches": Operation(
        _o("project pre-label"), _o("pre_label_project"), _P, sdk=_OUTSIDE
    ),
    "create_schema_version": Operation(
        _o("schema apply"), _o("create_schema_version"), _v("schema_create")
    ),
    "list_schema_versions": Operation(_o("schema list"), _FOLDED, _P),
    "get_schema_version": Operation(_o("schema show"), _o("get_schema"), _P),
    "get_active_schema": Operation(_o("schema show"), _o("get_schema"), _P),
    "compare_schema_versions": Operation(_o("schema compare"), _o("compare_schema_versions"), _P),
    "preview_schema_change": Operation(_o("schema preview"), _o("preview_schema_change"), _P),
    "list_blocking_assets": Operation(_o("schema blocking-assets"), _o("list_blocking_assets"), _P),
    "get_schema_draft": Operation(_o("schema draft show"), _o("get_schema_draft"), _P),
    "save_schema_draft": Operation(_o("schema draft set"), _o("set_schema_draft"), _P),
    "discard_schema_draft": Operation(_o("schema draft clear"), _o("clear_schema_draft"), _P),
    "publish_schema_draft": Operation(_o("schema draft publish"), _o("publish_schema_draft"), _P),
    "list_geometries": Operation(_o("geometry list"), _o("list_geometries"), _P),
    "register_image_source": Operation(_o("ingest"), _o("ingest"), _v("ingest")),
    "register_point_cloud_source": Operation(_o("ingest"), _o("ingest"), _P),
    "list_sources": Operation(_o("source list"), _o("list_sources"), _P),
    "get_source": Operation(_o("source show"), _FOLDED, _P),
    "list_frame_occurrences": Operation(_o("track occurrences"), _o("list_frame_occurrences"), _P),
    "get_source_calibration": Operation(_o("calibration show"), _o("get_calibration"), _P),
    "set_source_calibration": Operation(_o("calibration set"), _o("set_calibration"), _P),
    "clear_source_calibration": Operation(_o("calibration clear"), _o("clear_calibration"), _P),
    "get_asset_calibration": Operation(_o("calibration show"), _o("get_calibration"), _P),
    "set_asset_calibration": Operation(_o("calibration set"), _o("set_calibration"), _P),
    "clear_asset_calibration": Operation(_o("calibration clear"), _o("clear_calibration"), _P),
    "start_ingest": Operation(_o("ingest"), _o("ingest"), _v("ingest")),
    "list_ingest_jobs": Operation(_no("cli-synchronous-ingest"), _no("mcp-no-poll"), _P),
    "get_ingest_job": Operation(_no("cli-synchronous-ingest"), _no("mcp-no-poll"), _P),
    "resume_ingest": Operation(_no("cli-synchronous-ingest"), _no("mcp-no-poll"), _P),
    "start_video_import": Operation(_BROWSER_ONLY, _no("mcp-video-import"), _P),
    "get_video_import": Operation(_BROWSER_ONLY, _no("mcp-video-import"), _P),
    "abort_video_import": Operation(_BROWSER_ONLY, _no("mcp-video-import"), _P),
    "append_video_import_frames": Operation(_BROWSER_ONLY, _no("mcp-video-import"), _P),
    "commit_video_import": Operation(_BROWSER_ONLY, _no("mcp-video-import"), _P),
    "start_video_ingest": Operation(_o("ingest"), _o("ingest"), _v("ingest_video")),
    "list_project_assets": Operation(_o("asset list"), _o("list_project_assets"), _P),
    "get_asset": Operation(_o("asset show"), _o("get_asset"), _P),
    "list_asset_batches": Operation(_o("asset batches"), _o("list_asset_batches"), _P),
    "list_asset_occurrences": Operation(_o("track occurrences"), _o("list_asset_occurrences"), _P),
    "get_asset_content": Operation(_o("asset content"), _o("get_asset_image"), _P),
    "get_asset_thumbnail": Operation(_o("asset thumbnail"), _o("get_asset_image"), _P),
    "get_asset_points": Operation(
        _o("asset points"), _o("get_asset_points", "mcp-points-bounded"), _P
    ),
    "launch_thumbnail_backfill": Operation(
        _o("backfill-thumbnails"), _o("backfill_thumbnails"), _P
    ),
    "create_batch": Operation(_o("batch create"), _o("create_batch"), _v("batch_create")),
    "list_batches": Operation(_o("batch list"), _o("list_batches"), _P),
    "get_batch": Operation(_o("batch show"), _o("get_batch"), _P),
    "delete_batch": Operation(_o("batch delete"), _o("delete_batch"), _v("batch_delete")),
    "approve_batch": Operation(_o("batch approve"), _o("approve_batch"), _P),
    "start_batch": Operation(_o("batch start"), _o("start_batch"), _P),
    "repin_batch": Operation(_o("batch repin"), _o("repin_batch"), _P),
    "complete_batch": Operation(_o("batch complete"), _o("complete_batch"), _P),
    "finish_batch": Operation(_o("batch finish"), _o("finish_batch"), _P),
    "create_correction_batch": Operation(_o("batch correct"), _o("create_correction_batch"), _P),
    "pre_label_plan": Operation(_o("inference plan"), _o("get_pre_label_plan"), _P, sdk=_OUTSIDE),
    "pre_label_batch": Operation(_o("batch pre-label"), _o("pre_label_batch"), _P, sdk=_OUTSIDE),
    "list_batch_jobs": Operation(_o("job list"), _FOLDED, _P),
    "list_batch_assets": Operation(_o("batch assets"), _o("list_batch_assets"), _P),
    "add_batch_assets": Operation(
        _o("batch add-assets"), _o("add_batch_assets"), _v("batch_add_assets")
    ),
    "remove_batch_assets": Operation(
        _o("batch remove-assets"), _o("remove_batch_assets"), _v("batch_remove_assets")
    ),
    "promote_batch": Operation(_o("batch promote"), _o("promote_batch"), _P),
    "get_job": Operation(_o("job show"), _o("get_job"), _P),
    "get_job_progress": Operation(_o("job progress"), _FOLDED, _P),
    "start_job": Operation(_o("job start"), _no("mcp-start-job"), _P),
    "pre_label_job": Operation(_o("job pre-label"), _o("pre_label_job"), _P, sdk=_OUTSIDE),
    "complete_job": Operation(_o("job complete"), _o("complete_job"), _P),
    "abandon_pre_label_run": Operation(
        _o("job abandon-pre-label"), _no("mcp-operator-abandon"), _v("abandon_pre_label")
    ),
    "assign_job": Operation(_o("job assign"), _no("mcp-assignee"), _v("job_assign")),
    "next_pending_assets": Operation(_o("job next"), _o("next_pending_assets"), _P),
    "set_asset_progress": Operation(_o("job mark"), _o("set_asset_progress"), _P),
    "confirm_pre_labeled": Operation(
        _o("job confirm-pre-labeled"), _o("confirm_pre_labeled"), _v("confirm_pre_labeled")
    ),
    "propose_annotations": Operation(
        _o("inference propose"), _o("propose_annotations"), _P, sdk=_OUTSIDE
    ),
    "accept_proposals": Operation(_o("inference accept"), _o("accept_proposals"), _P),
    "propose_tracks_job": Operation(_o("track propose"), _o("propose_tracks"), _P, sdk=_OUTSIDE),
    "get_track_proposals": Operation(_o("track proposals"), _o("get_track_proposals"), _P),
    "accept_track_proposals": Operation(
        _o("track accept-proposals"), _o("accept_track_proposals"), _P
    ),
    "list_asset_annotations": Operation(_o("annotation list"), _o("list_asset_annotations"), _P),
    "add_annotations": Operation(_o("annotation add"), _o("add_annotations"), _v("annotation_add")),
    "update_annotations": Operation(_o("annotation update"), _o("update_annotations"), _P),
    "delete_annotations": Operation(_o("annotation delete"), _o("delete_annotations"), _P),
    "list_tracks": Operation(_o("track list"), _o("list_tracks"), _P),
    "create_track": Operation(_o("track create"), _o("create_track"), _P),
    "get_track": Operation(_o("track show"), _o("get_track"), _P),
    "get_track_status": Operation(_o("track status"), _o("get_track_status"), _P),
    "start_track": Operation(_o("track start"), _o("start_track"), _P),
    "observe_track": Operation(_o("track observe"), _o("observe_track"), _P),
    "unobserve_track": Operation(_o("track unobserve"), _o("unobserve_track"), _P),
    "unobserve_track_many": Operation(_o("track unobserve"), _o("unobserve_tracks"), _P),
    "set_track_class": Operation(_o("track set-class"), _o("set_track_class"), _P),
    "merge_tracks": Operation(_o("track merge"), _o("merge_tracks"), _P),
    "split_track": Operation(_o("track split"), _o("split_track"), _P),
    "delete_track": Operation(_o("track delete"), _o("delete_track"), _P),
    "get_project_dataset": Operation(_o("project dataset"), _FOLDED, _P),
    "get_dataset": Operation(_o("dataset show"), _FOLDED, _P),
    "dataset_stats": Operation(_o("dataset stats"), _o("dataset_stats"), _P),
    "dataset_quality": Operation(
        _o("dataset quality"), _o("get_quality_report"), _v("quality_dataset")
    ),
    "list_dataset_assets": Operation(_o("dataset assets"), _no("mcp-no-agent-caller"), _P),
    "list_dataset_asset_annotations": Operation(
        _o("dataset annotations"), _no("mcp-dataset-asset-annotations"), _P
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
    "list_releases": Operation(_o("release list"), _o("list_releases"), _P),
    "get_release": Operation(_o("release show"), _FOLDED, _P),
    "get_release_manifest": Operation(_o("release manifest"), _no("mcp-release-membership"), _P),
    "get_release_assignment": Operation(
        _o("release assignment"), _o("list_release_assets", "mcp-release-membership"), _P
    ),
    "list_asset_releases": Operation(
        _o("asset releases"),
        _o("list_asset_releases"),
        _P,
        rest=_na("no route; the browser reads release tags beside each dataset asset"),
    ),
    "verify_release": Operation(_o("release verify"), _o("verify_release"), _P),
    "get_release_split_report": Operation(_o("release split-report"), _o("get_split_report"), _P),
    "preview_release_split": Operation(
        _o("release split-preview"),
        _o("preview_split"),
        _P,
        rest=_no("split-preview-not-rest"),
    ),
    "get_release_quality": Operation(
        _o("release quality"), _o("get_quality_report"), _v("quality_release")
    ),
    "check_export": Operation(_o("export"), _o("check_export"), _v("export_check")),
    "export_release": Operation(_o("export"), _o("export_release"), _v("export")),
    "assess_recipe": Operation(_o("recipe assess"), _o("assess_recipe"), _P),
    "list_formats": Operation(_o("format list"), _o("list_formats"), _P, sdk=_OUTSIDE),
    "format_matrix": Operation(_o("format matrix"), _o("format_matrix"), _P, sdk=_OUTSIDE),
    "list_export_targets": Operation(
        _o("target list"), _o("list_export_targets"), _P, sdk=_OUTSIDE
    ),
    "create_preprocessing_recipe": Operation(
        _o("recipe create"), _o("create_preprocessing_recipe"), _P
    ),
    "list_preprocessing_recipes": Operation(
        _o("recipe list"), _o("list_preprocessing_recipes"), _P
    ),
    "get_preprocessing_recipe": Operation(_o("recipe show"), _o("get_preprocessing_recipe"), _P),
    "update_preprocessing_recipe": Operation(
        _o("recipe update"), _o("update_preprocessing_recipe"), _P
    ),
    "delete_preprocessing_recipe": Operation(
        _o("recipe delete"), _o("delete_preprocessing_recipe"), _P
    ),
    "preview_preprocessing": Operation(_o("recipe preview"), _no("preprocessing-preview"), _P),
    "list_augmentation_operations": Operation(
        _o("recipe operations"), _o("list_augmentation_operations"), _P, sdk=_OUTSIDE
    ),
    "list_recipe_presets": Operation(
        _o("recipe presets"), _o("list_recipe_presets"), _P, sdk=_OUTSIDE
    ),
    "list_inference_connections": Operation(
        _o("inference list"), _o("list_inference_connections"), _P
    ),
    "create_inference_connection": Operation(
        _o("inference create"), _o("create_inference_connection"), _P
    ),
    "get_inference_connection": Operation(_o("inference show"), _o("get_inference_connection"), _P),
    "update_inference_connection": Operation(
        _o("inference update"), _o("update_inference_connection"), _P
    ),
    "delete_inference_connection": Operation(
        _o("inference delete"), _o("delete_inference_connection"), _P
    ),
    "download_connection_weights": Operation(
        _o("inference download"), _o("download_connection_weights"), _P, sdk=_OUTSIDE
    ),
    "check_connection_integrity": Operation(
        _o("inference check-integrity"), _o("check_connection_integrity"), _P, sdk=_OUTSIDE
    ),
    "test_connection_endpoint": Operation(
        _o("inference test-endpoint"), _o("test_inference_connection"), _P, sdk=_OUTSIDE
    ),
    "inference_download_size": Operation(
        _o("inference size"), _o("model_download_size"), _P, sdk=_OUTSIDE
    ),
    "list_providers": Operation(_o("inference providers"), _o("list_providers"), _P, sdk=_OUTSIDE),
    "suggest_region": Operation(_no("cli-no-suggest"), _no("mcp-no-suggest"), sdk=_OUTSIDE),
    "detect_instances": Operation(_no("cli-no-suggest"), _no("mcp-no-detect"), sdk=_OUTSIDE),
    "get_background_job": Operation(
        _o("background-job show"), _no("mcp-background-jobs"), _P, sdk=_OUTSIDE
    ),
    "list_background_jobs": Operation(
        _o("background-job list"), _no("mcp-background-jobs"), _P, sdk=_OUTSIDE
    ),
    "get_background_job_artifact": Operation(
        _o("background-job artifact"), _no("mcp-background-jobs"), _P, sdk=_OUTSIDE
    ),
    "cancel_background_job": Operation(
        _o("job cancel-pre-label", "cancel-pre-label-only"),
        _o("cancel_pre_label", "cancel-pre-label-only"),
        _v("cancel_job", "cancel_pre_label"),
    ),
    # Machine-local work with no REST route: the key is a name of ours, not an operationId.
    "import_dataset": Operation(
        _o("import"),
        _o("import_dataset"),
        _v("import_dataset"),
        rest=_no("import-over-rest"),
    ),
    "inspect_import": Operation(
        _o("import"), _o("inspect_import"), _P, rest=_no("import-over-rest")
    ),
    "replay_export_report": Operation(
        _o("recipe replay"), _o("replay_export_report"), _P, rest=_no("replay-not-rest")
    ),
    "backup_workspace": Operation(
        _o("workspace backup"),
        _o("backup_workspace"),
        _P,
        rest=_no("workspace-backup-not-rest"),
    ),
    "verify_workspace": Operation(
        _o("workspace verify"),
        _o("verify_workspace"),
        _P,
        rest=_no("workspace-backup-not-rest"),
    ),
    "restore_workspace": Operation(
        _o("workspace restore"),
        _o("restore_workspace"),
        _P,
        rest=_no("workspace-backup-not-rest"),
    ),
    "init_workspace": Operation(
        _o("init"), _o("init_workspace"), _P, rest=_no("workspace-cli-only")
    ),
    "create_token": Operation(
        _o("token create"), _no("mcp-never-tokens"), _P, rest=_no("workspace-cli-only")
    ),
    "list_tokens": Operation(
        _o("token list"), _no("mcp-never-tokens"), _P, rest=_no("workspace-cli-only")
    ),
    "revoke_token": Operation(
        _o("token revoke"), _no("mcp-never-tokens"), _P, rest=_no("workspace-cli-only")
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

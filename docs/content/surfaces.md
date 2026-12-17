# Surfaces

Use the browser to work visually, REST to connect a separate application, the CLI to script a
local workspace, or MCP to connect a local agent. Each surface uses the same SDK and enforces
the same workspace rules.

The browser extracts frames from video and uploads them through the REST video-import session.
A REST client can drive that session with its own decoded frames. Every surface can also ingest a
clip with the system FFmpeg: the CLI and MCP `ingest` take a video file path, and REST takes an
upload at `POST /projects/{project_id}/video-ingests`. Without FFmpeg 6.1 or newer those are
refused, and the browser import still works. Directory ingest reads still images or point-cloud
scans. A server ingest can also take several ranges or exact sample counts; the browser's timeline
offers ranges at one rate and no exact counts. See [Ingest](ingest.md#server-side-video-ingest).

## What each surface can do

| Step | Browser | REST | CLI | MCP |
| --- | --- | --- | --- | --- |
| Create a workspace | - | - | `init` | `init_workspace`, only the workspace this server resolved, with no path |
| Create a project | yes | yes | `project create` | `create_project` |
| Rename a project or edit its description | yes | `PATCH /projects/{id}` | `project update … --name`, `--description` | `update_project` with `name`, `description` |
| Read workspace settings | yes, read-only: Settings shows integrations and the job executor | `GET /settings` | `settings` | `get_workspace_settings` |
| Define a schema | yes | yes | `schema apply`, `schema draft ...` | `create_schema_version`, `*_schema_draft` |
| Read a project, its dataset identity, stats and progress | yes | `GET /projects/{id}`, `/stats`, `/progress`, `GET /projects/{id}/dataset` | `project show`, `project dataset`, `project stats`, `project progress` | `get_project` (project, dataset and progress together) |
| Read schema versions and compare or preview a change | yes | `GET .../schema`, `/versions`, `/versions/{n}`, `/compare`, `POST .../preview` | `schema show [--version N]`, `schema list`, `schema compare`, `schema preview` | `get_schema`, `compare_schema_versions`, `preview_schema_change` |
| Read a project's sources and assets | yes | `GET .../sources`, `GET .../assets`, `GET .../assets/{asset_id}` and its `/batches` | `source list`, `source show`, `asset list`, `asset show`, `asset batches` | `list_sources`, `list_project_assets` |
| Add still images | upload | multipart upload, then an ingest job | `ingest DIR` (a directory on this machine) | `ingest` (same) |
| Add point-cloud scans | upload, with a frame chosen on the screen | multipart upload with a `frame`, then an ingest job | `ingest DIR --point-clouds FRAME` | `ingest` with `frame` |
| Import a labeled dataset | - | - | `import FORMAT DIR` (a directory on this machine) | `inspect_import`, `import_dataset` (same) |
| Import a video clip | yes | the video-import session endpoints, which the browser drives, and `POST /projects/{id}/video-ingests` for an upload | `ingest FILE` (needs the system video decoder) | `ingest` with a video path (same) |
| Build and approve batches | yes | yes | `batch create`, `batch add-assets`, `batch remove-assets`, `batch approve` | `create_batch`, `add_batch_assets`, `remove_batch_assets`, `approve_batch` |
| Read a batch or a job; move a batch's schema pin | yes | yes | `batch show`, `job show`, `batch repin` | `get_batch`, `get_job`, `repin_batch` |
| Work a job: read assets, set progress, name an assignee | yes | yes | `job next`, `job mark`, `job assign` | `next_pending_assets`, `set_asset_progress` |
| Confirm a job's pre-labeled assets in bulk, unseen | no: **Confirm labels** one frame at a time | `POST /jobs/{id}/confirm-pre-labeled` | `job confirm-pre-labeled` | `confirm_pre_labeled` |
| Create and edit annotations | yes | yes | `annotation add`, `annotation update`, `annotation delete`, `annotation list` (a JSON payload from a file or stdin) | `add_annotations`, `update_annotations`, `delete_annotations` |
| See the image | yes | yes | `asset content`, `asset thumbnail` (a file written with `--output`) | `get_asset_image` |
| View a scan | a 3D view | `GET .../points` (thinned points) | `asset points` (the same buffer, written with `--output`) | `get_asset_image` (the top-down thumbnail only) |
| Tracks across frame occurrences in a sequence | The annotator's Tracks popover | `.../occurrences`, `.../tracks`, writes under `/jobs/{id}/tracks` | `track ...` | `list_frame_occurrences`, `list_asset_occurrences`, `get_track`, `*_track`, `*_tracks`, `get_track_status` |
| Camera calibration of a source or an asset | - | `GET/PUT/DELETE .../calibration` | `calibration show/set/clear` | `get_calibration`, `set_calibration`, `clear_calibration` |
| Depth map of an image asset | view and remove: the annotator's depth layer and the Images page; no attach or estimate | `GET/PUT/DELETE .../depth`, `POST .../depth/estimate`, `GET .../depth/data` | `depth show/set/estimate/clear/export` | `get_depth`, `set_depth`, `estimate_depth`, `clear_depth` (no samples) |
| Dataset embeddings of assets and confirmed regions | none | `POST .../embeddings/assets`, `POST .../embeddings/regions`, `GET .../assets/{asset_id}/embeddings` | `embed run`, `embed list` | `embed_assets`, `embed_confirmed_regions`, `list_asset_embeddings` (descriptors only, never the values) |
| Pre-label with a model | yes | yes | `batch pre-label`, `job pre-label` | `pre_label_batch`, `pre_label_job` |
| Cancel a pre-labeling run, wherever it was started | no | `POST /background-jobs/{id}/cancel`, with the id from `pre_label_run.job_id` | `job cancel-pre-label` | `cancel_pre_label`, or cancel the request |
| Choose the task and prompt kind a run asks with, and read its plan first | no | `task`, `prompt` on the pre-label routes and `GET /batches/{id}/pre-label` | `--task`, `--prompt`; `inference plan` | `task`, `prompt`; `get_pre_label_plan` |
| Propose labels for one asset without writing, then accept some | yes, from one model, a detector with a segmenter (detect and outline) or a detector with a pose model | `POST /jobs/{id}/assets/{asset_id}/proposals` (`segmenter_connection_id` or `pose_connection_id` for a pipeline), `.../proposals/accept` | `inference propose`, `inference accept` | `propose_annotations`, `accept_proposals` |
| Propagate one object from confirmed keyframes through a sequence, then review and accept | The annotator's *Propagate from keyframes* panel, under the sequence timeline | `POST /jobs/{id}/sequence-proposals`, `GET .../sequence-proposals/{run_id}`, `.../review`, `.../accept` ([contract](#sequence-auto-labeling-over-rest)) | `sequence propose`, `sequence show`, `sequence review`, `sequence accept` ([CLI and MCP](#sequence-auto-labeling-on-the-cli-and-mcp)) | `propose_sequence`, `get_sequence_run`, `review_sequence_proposals`, `accept_sequence_proposals` |
| Cancel a sequence propose run, wherever it was started | a run the panel started | `POST /background-jobs/{run_id}/cancel` | `sequence cancel` | cancel the `propose_sequence` request |
| Suggest a shape from a click | yes | `POST /inference/suggest` | **no** | **no** |
| Detect every instance of a class | yes | `POST /inference/detect` | **no** | **no** |
| Download a model's weights | yes | `POST /inference/connections/{id}/download` | `inference download` | `download_connection_weights` |
| Configure model connections | yes | yes | `inference ...` | `*_inference_connection`, `download_connection_weights` |
| Complete a batch and promote | yes | yes | `batch complete --promote`, `batch finish --promote` | `complete_batch`, `finish_batch`, `promote_batch` |
| Publish and verify a release | yes | yes | `release publish`, `release verify` | `publish_release`, `verify_release` |
| Read the dataset, its stats, members and a member's promoted annotations | yes | `GET /datasets/{id}`, `/stats`, `/assets`, `/assets/{asset_id}/annotations` | `dataset show`, `dataset stats`, `dataset assets`, `dataset annotations` | `dataset_stats` |
| Read a release, its frozen manifest and its fold assignment | yes | `GET /releases/{id}`, `/manifest`, `/assignment` | `release show`, `release manifest [--output PATH]`, `release assignment` | **no** |
| Remove an asset from the dataset | yes | `DELETE /datasets/{id}/assets/{asset_id}` | `dataset remove-asset` | **no** |
| Read the dataset's change log | the *Changes* panel | `GET /datasets/{id}/changes` | `dataset changes` | `list_dataset_changes` |
| Quality report of a dataset or a release | yes, the Dataset section's *Quality* panel (draft, release) | `GET /datasets/{id}/quality`, `GET /releases/{id}/quality` | `dataset quality`, `release quality` | `get_quality_report` |
| Embedding evidence of a dataset | **no** | `GET /datasets/{id}/embeddings` | `dataset embeddings` | `get_embedding_evidence` |
| Image-quality signals of a dataset | **no** | `GET /datasets/{id}/image-signals` | `dataset image-signals` | `get_image_signals` |
| Embedding outliers of a dataset | **no** | `GET /datasets/{id}/outliers` | `dataset outliers` | `get_embedding_outliers` |
| Analytics of a dataset or a release, a comparison of two, and the occurrences behind a count (the catalogue of a release: CLI and MCP only) | **no** | `GET /datasets/{id}/analytics/metrics`, `POST /datasets/{id}/analytics/query`, `POST /releases/{id}/analytics/query`, `POST /analytics/compare`, `GET /analytics/selections/{token}/occurrences` | `analytics metrics`, `analytics query`, `analytics compare`, `analytics occurrences` | `list_analytics_metrics`, `query_analytics`, `compare_analytics`, `list_selection_occurrences` |
| Suspect annotations of a dataset | **no** | `POST /datasets/{id}/suspect-annotations` | `dataset suspect-annotations` | `get_suspect_annotations` |
| Preview a split before publishing | **no** | **no** | `release split-preview` | `preview_split` |
| See what a release's split cut | **no** | `GET /releases/{id}/split-report` | `release split-report` | `get_split_report` |
| Export | yes | yes | `export` | `export_release`, `check_export` |
| Export only some of a release's classes | **no** | `include_class` / `exclude_class` on `POST /releases/{id}/export`, `GET /releases/{id}/export-compatibility` and `POST /releases/{id}/recipe-assessment` | `export --include-class` / `--exclude-class`, `recipe assess` | `include_classes` / `exclude_classes` on `export_release`, `check_export`, `assess_recipe` |
| Preprocessing recipes | yes | yes | `recipe ...` | `*_preprocessing_recipe` |
| Render one asset through a recipe spec | yes, the recipe editor | `POST /projects/{id}/preprocessing-preview` | `recipe preview` | **no** |
| Assess a draft recipe against a release | no | `POST /releases/{id}/recipe-assessment` | `recipe assess` | `assess_recipe` |
| List the registered augmentation operations | no | `GET /augmentation-operations` | `recipe operations` | `list_augmentation_operations` |
| List the recipe presets | yes | `GET /recipe-presets` | `recipe presets` | `list_recipe_presets` |
| Create or revoke API tokens | - | - | `token ...` | - |
| Back up, verify and restore a workspace | - | - | `workspace backup`, `workspace verify`, `workspace restore` | `backup_workspace`, `verify_workspace`, `restore_workspace` |
| Start the server | - | - | `server` | - |

The browser's export screen does not offer a class selection yet; the REST API does.

"yes" in the browser column means there is a screen for it; the REST column lists what REST
routes exist, and it lacks dataset import, backup and restore, workspace creation, tokens and
`replay_export_report`, each a deliberate limit below. A dash means the step does not exist on that
surface. The CLI and MCP columns name the command or tool. [cli.md](cli.md) and
[mcp-tools.md](mcp-tools.md) are the complete listings.

### Sequence auto-labeling over REST

The four routes are a thin client of `visionset.inference.SequenceLabeling`
([annotations.md](annotations.md#one-contract-for-every-operation)): every rule, refusal and
transaction boundary is the SDK's, and the routes add transport and status mapping only.

- **Propose.** `POST /jobs/{id}/sequence-proposals` takes `connection_id`, `source_id`, `start`,
  `end`, `seeds` (each an `occurrence_id` and `annotation_id` of a confirmed label of one object)
  and `direction` (`forward`, `backward` or `bidirectional`; required, no default), with an
  optional `runtime` the connection must record. The request is validated and planned before
  anything is queued, so a malformed or out-of-range request is refused with its code
  (`INVALID_SEQUENCE_REQUEST`, `INVALID_SEQUENCE_RANGE`, `PROPOSAL_STALE` for another `runtime`)
  and no row exists. A valid one answers 202 with an `annotation.sequence_proposal` background
  job; nothing is written to the dataset.
- **Progress and cancellation.** `GET /jobs/{id}/sequence-proposals/{run_id}` answers the run's
  `state`, `done` and `total` frames, and, once it completed or was cancelled, its `outcome`,
  `proposals` and `unanswered` count. `POST /background-jobs/{run_id}/cancel` stops it between
  answers: the proposals of the frames already answered stay readable, reviewable and
  acceptable; nothing is confirmed. A run cancelled before it starts proposes nothing.
  After a server crash, a run left running is settled `failed` and queued again under a new
  id, as a tracking run is, so polling the old `run_id` reads `failed`; the new row is listed
  under `GET /background-jobs`, or launch again.
- **Capability.** Whether a model opens a sequence session is known only once its runner is
  built, so a model that answers one image at a time fails the run with
  `error_code: SEQUENCE_SESSION_UNSUPPORTED` rather than refusing the request.
- **Review and accept.** `.../review` and `.../accept` take the run's `origin` and the selected
  `proposals` back unchanged. Review answers each proposal's `pending`, `accepted`, `rejected`
  or `stale` status and writes nothing; `rejected` ids are the caller's and never stored.
  Accept stores all or none and answers the same `written` / `already_accepted` shape as a
  single-asset acceptance; repeating it writes nothing and counts the repeats. A seed edited
  since the run makes accept 409 `PROPOSAL_STALE`.
- **Not over REST yet.** Refreshing a run after a keyframe correction stays SDK-only.

### Sequence auto-labeling on the CLI and MCP

The CLI's `sequence` commands and the four MCP tools are thin clients of the same
`SequenceLabeling` contract, and answer the REST documents key for key: a run is what
`GET .../sequence-proposals/{run_id}` answers, a review and an acceptance what their routes
answer. The differences are transport only.

- **Propose runs inline.** `sequence propose` and `propose_sequence` take a connection by name or
  id, the source, `start`, `end`, the seeds (`--seed OCCURRENCE_ID:ANNOTATION_ID`, repeated, on
  the CLI) and a required `direction`, and block until the run ends, reporting frames done on
  stderr or as MCP progress. The run is recorded as the same `annotation.sequence_proposal`
  background job REST queues, written `running` by the calling process, so its id reads back
  with `sequence show` or `get_sequence_run`, and over REST. A request refused before running,
  including one on a connection not set up to run here, records no run.
- **Cancellation keeps the answered frames.** `sequence cancel` asks any run to stop, queued
  over REST or running inline in another process, through the queue's own cancel. On the CLI,
  Ctrl-C during `sequence propose` does the same for its own run; on MCP, cancelling the
  `propose_sequence` request does. The run ends `cancelled` with the answered frames' proposals
  readable, reviewable and acceptable, and nothing written. A cancelled `sequence propose`
  prints that run and exits 1.
- **Review and accept take the run back.** `sequence review FILE` and `sequence accept FILE`
  read a `sequence propose` or `sequence show` `--json` document; `--only ID` narrows the
  selection, and `review --rejected ID` marks the caller's rejections. The MCP tools take the
  run's `proposals.origin` and `proposals.proposals` unchanged. Accept is never implied by
  propose and stores all or none.
- **Not on the CLI or MCP.** Refreshing a run after a keyframe correction stays SDK-only.

## Intended limits

The [support matrix](support-matrix.md#surfaces) names the asymmetries a release is judged on.
[Backwards compatibility](compatibility.md) says what each surface promises across releases.

Use the following routes when an operation is available through a different surface. Other limits are in [limitations](limitations.md).

| Gap | Why it is a limit | What to do instead |
| --- | --- | --- |
| **A server-side video ingest needs FFmpeg 6.1 or newer on the machine that runs VisionSet.** Without it the CLI, MCP and REST refuse a clip with `VIDEO_DECODER_UNAVAILABLE`. | VisionSet never bundles or installs a decoder; FFmpeg is an optional system program ([decision](architecture/decisions/a-server-decoder-is-an-optional-system-program.md)). Frames are identical only for the same decoder build and options, so the provenance records it as the `materializer`. | Install FFmpeg, or import the clip in the browser, which decodes locally and needs none. Frames extracted elsewhere and ingested as stills carry no video provenance. |
| **No media upload over MCP.** `ingest` reads a directory on the machine the server runs on, top level only. | A stdio tool call carries JSON, not a file; media is a bulk transfer that REST (`multipart` upload, then an ingest job) already does. | Put the media on the server's machine, or upload over REST or the browser. |
| **No dataset import over REST or in the browser.** `import` and `import_dataset` read a directory on the machine VisionSet runs on. | REST has no route that takes a server-side path, because it would hand every token holder an arbitrary-directory read, and there is no upload variant yet. | Run `visionset import` or the MCP tools on that machine. See [import.md](import.md). |
| **The browser's quality report is a summary.** The Dataset section shows the `draft` and `release` reports' counts and findings, but no `target` report and no evidence ids. | An asset has no address of its own in the app to link to, and what one model's format loses is already the Export panel's preflight. | Read the evidence or a `target` report over REST, the CLI or MCP. See [quality.md](quality.md). |
| **MCP does not remove an asset from a dataset.** There is no `remove_dataset_asset` tool, with or without `--allow-destructive`. | What a dataset should contain is a person's judgement, not a step in producing one, so editing the trunk's membership is not an agent workflow. Nothing is destroyed by a removal, which is why it is a limit rather than a gated tool. An agent can still read the change log with `list_dataset_changes`. | `visionset dataset remove-asset`, the browser or `DELETE /datasets/{id}/assets/{asset_id}`. To fix labels rather than drop a frame, open a correction batch (REST, the browser, `visionset batch correct` or MCP `create_correction_batch`). See [datasets](datasets.md#which-surface-reaches-curation). |
| **API tokens are CLI-only, and workspace creation is the CLI's or MCP's `init_workspace` alone.** | They act on the machine's own files and credentials, so REST and the browser have no route. MCP's `init_workspace` takes no path: it initializes only the workspace the server resolved at startup, and refuses a directory that holds anything. | `visionset init`, `visionset token ...`, or `init_workspace`. |
| **No split preview over REST or in the browser.** | A preview is read only and has no browser consumer, so a route would grow the published API for nothing; the browser reads a cut only after a publish. | `visionset release split-preview` or `preview_split`. See [releases.md](releases.md#previewing-a-split). |
| **No workspace backup, verify or restore over REST or in the browser.** | A backup is a host-level operation: it reads the workspace directory and writes another directory on the same machine, and a route that took a destination path would hand every token holder an arbitrary-directory write. | `visionset workspace backup` or the MCP tools on that machine. See [workspaces.md](workspaces.md#backup-verify-and-restore). |
| **The CLI cancels only pre-labeling and sequence propose runs, and MCP only pre-labeling runs.** Other background jobs the REST API queues (an export, a weight download, an integrity check, an upload ingest) are cancelled with `POST /background-jobs/{id}/cancel` alone. | A pre-labeling run writes labels into an open job, and any surface may be the one that started it, so each surface can stop it by the job id it holds ([batches.md](batches.md#pre-labeling)). A sequence propose run is stopped by its run id: CLI `sequence cancel` reaches one running anywhere, and an MCP `propose_sequence` call stops its own when the request is cancelled. The other rows are work a browser or a REST client launched and follows; the CLI and MCP run those operations inline and block on them instead of queuing a row (an inline export and a tracking run still leave their own settled row, so recipe usage and `track proposals` see them). | Cancel over REST; the browser offers no cancel. |
| **An integrity check is a background job over REST and a blocking call on the CLI and MCP.** `POST /inference/connections/{id}/check-integrity` answers `202` with a job; `inference check-integrity --json` and `check_connection_integrity` answer when the read is done. | The CLI and MCP have no worker to hand the job to. The document is the same either way: `{connection_id, files_checked, bytes_read}` is the REST job's `result` and the other two surfaces' answer, and a damaged snapshot is the same `WEIGHTS_DAMAGED` refusal. | Poll `GET /background-jobs/{id}` over REST, or read `integrity_check` on the connection. |
| **MCP does not offer** a job assignee (`job assign` on the CLI), removing an asset from a dataset, release manifest and assignment reads, point-click suggestions, class detection, background-job tracking and a cancel for anything but a pre-labeling run, or abandoning a pre-labeling run whose owner cannot be shown alive. | Each is either a person's judgement, a read too large to hand an agent, or work a browser follows. [mcp.md](mcp.md#what-is-not-here-and-why) gives the reasoning per tool. | The REST route named there; an abandon is also `visionset job abandon-pre-label`. |
| **The CLI offers no point-click suggestion and no class detection.** | Both are the annotation editor's preview (`POST /inference/suggest`, `POST /inference/detect`); `inference propose` and `inference accept` (and `pre-label`) are the terminal's way to ask a model for labels without a click or a class name. | Use the browser or REST, or propose and accept. See [inference](inference.md#suggesting-a-shape-from-a-click). |
| **The browser does not attach a depth map.** It shows an image's map as a layer in the annotator and its figures on the Images page, and removes it, but no screen takes a depth file. | A depth map is measured, by a sensor or a pipeline, and arrives as a file beside the pictures it measures; it is never drawn, so the editor has no depth tool ([decision](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md)). | `visionset depth set`, MCP `set_depth`, `PUT /projects/{id}/assets/{asset_id}/depth`, an estimate from a connection offered `depth` (`depth estimate`, `estimate_depth`, `POST .../depth/estimate`; its source is `<model_id>@<revision>` and its origin `estimated`, a model estimate and not ground truth), or an import of `depth-tiff` or `kitti-depth`. |
| **MCP asset listings carry no original filename.** | An asset is identified by its id and content hash; the name it arrived under is not part of its identity. | Identify an asset by `asset_id`. |

### Project and dataset curation

Each curation operation was decided per surface; none of them is left as an untracked gap.

| Operation | CLI | MCP |
| --- | --- | --- |
| Rename a project | offered: `project update PROJECT --name NAME`; the dataset is renamed with it and the id never changes | offered: `update_project` with `name`, listed by default because a rename destroys nothing and renaming back undoes it |
| Delete a project | offered: `project delete PROJECT` states the cascade and asks, unless `--yes`; an unanswered or declined prompt refuses with `CONFIRMATION_REQUIRED` | offered: `delete_project` with `confirm: true`, listed only with `--allow-destructive` |
| Remove an asset from the dataset | offered: `dataset remove-asset ASSET_ID --project P`, with no prompt, as REST has no `confirm` | a declared limit, above |
| Read the dataset's change log | offered: `dataset changes --project P`, paged with `--limit` and `--offset` | offered: `list_dataset_changes`, paged with `limit` and `offset` |

## How the gaps are enforced

The limits above are checked, not only written. `tests/surfaces/_coverage.py` holds one row per
operation, and `tests/surfaces/test_surface_coverage.py` compares the rows with the generated
OpenAPI document, the CLI command tree, the MCP tool registry and the public SDK service
inventory (the one behind `tests/fixtures/public_surface/sdk.json`). For the SDK, REST, the CLI
and MCP, a row says one of four things:

| Stance | Meaning |
| --- | --- |
| `Offered` | The surface has it, under the command, tool or SDK member named; the name must exist. |
| `Intended` | Deliberately absent. It names a limit whose sentence must still appear in `docs/content`. |
| `Tracked` | Absent for now, owned by an open issue. Not a permanent exemption. |
| `NotApplicable` | Transport-specific; it carries a reason. |

The SDK is read member by member rather than per route, because one method can serve several
operations and a service has methods no adapter should mirror. `tests/surfaces/_sdk_coverage.py`
binds every public service method to exactly one of three things: the operation rows it
implements (so a row is `Offered` on the SDK when a member implements it), a named kind of helper
(`guard`, `transaction`, `lookup`, `orchestration` or `infrastructure`) that is not an operation,
or an SDK-only operation with a reason (`ReleaseService.member_asset_ids`, `DatasetService.member_asset_ids`:
bare id lists that every adapter pages instead). Properties, generated models and value classes
are not operations. A row nothing in the SDK implements states why in its own `sdk` stance;
operations such as pre-labeling, proposals, the format catalogue and background jobs are
implemented in `visionset.inference`, `visionset.formats` and `visionset.jobs`, outside the
governed service inventory, and say so.

MCP tools are read in two profiles. `visionset.mcp.main` registers the destructive tier (deleting
a batch, project, connection or recipe) only when the server is started to allow it; the set that
is destructive-only is declared in `_sdk_coverage.MCP_DESTRUCTIVE` and compared with the
registry, so a tool that is absent by default is accounted for and a tool that silently becomes
default, or destructive-only, fails.

An operation offered on two or more surfaces is `Verified` (named scenario verbs in
`test_cross_surface_parity.py` run it on every offering surface, the SDK included) or `Pending`,
owned by an issue. Offering is not parity: a `Pending` operation is not compared, and most
operations are `Pending`. A new public SDK method, REST route, command or tool with no row or
binding, a row or binding whose target vanished, a limit whose sentence left the docs, and a
`Verified` operation that no scenario runs on one of its surfaces each fail a test, and
`tests/surfaces/test_surface_coverage_enforcement.py` proves each one does. A change that closes a
gap edits its row in the same change.

## Destructive operations

Every surface follows one policy, and the kernel decides it. Destroying a lifecycle entity, a
project or a batch, takes `confirm=True` and refuses without it (`CONFIRMATION_REQUIRED`); each
surface asks in its own idiom and passes the answer down. Removing configuration that no stored
work points at takes no kernel confirmation. MCP adds one gate of its own for an agent: every
tool that removes a whole entity is left out of the listing unless a person started the server
with `--allow-destructive`.

| Operation | What it destroys | REST | CLI | MCP |
| --- | --- | --- | --- | --- |
| Delete a project | the project, its schemas and drafts, sources, assets, annotations, batches, jobs, preprocessing recipes, video imports, tracks and frame occurrences, its dataset and every release, published ones included (stored image bytes are shared by content hash and are kept) | `?confirm=true` | `project delete` states the cascade and asks unless `--yes` | `delete_project` with `confirm: true`, listed only with `--allow-destructive` |
| Delete a batch | the batch, its jobs and their progress; its annotations are not deleted, but no job reaches them any more; a `completed` batch is refused whatever `confirm` says | `?confirm=true` | `batch delete`, asks unless `--yes` | `delete_batch` with `confirm: true`, listed only with `--allow-destructive` |
| Delete an inference connection | its configuration; annotations keep their model provenance | no gate | `inference delete` asks unless `--yes` | `delete_inference_connection`, listed only with `--allow-destructive` |
| Delete a preprocessing recipe | the recipe; every export kept its own copy | no gate | `recipe delete`, no prompt | `delete_preprocessing_recipe`, listed only with `--allow-destructive` |
| Delete annotations | the listed annotations, all or none | `DELETE /jobs/{id}/annotations?id=...` | `annotation delete JOB ID...` | `delete_annotations` |
| Delete a track | the track; its annotations only when the call asks for them | `?with_annotations=` | `track delete --with-annotations` | `delete_track` with `with_annotations` |
| Rewrite a model's unreviewed labels | the `pre_labeled` labels a new run supersedes | `replace_model_labels` | `--replace-model-labels` | `replace_model_labels` |
| Delete a published release | no surface deletes one on its own; a release goes only with its project | - | - | - |

**The two configuration deletes differ per surface on purpose.** A connection or a recipe is
configuration, not work: nothing stored points at it (annotations keep their model provenance and
every export kept its own copy of the recipe), so the kernel asks for no `confirm`. What each
surface adds is the consent that fits its caller. REST takes none: a bearer-token request is the
holder's own explicit act, and the browser puts its own confirmation dialog in front of the route
(adding a `confirm` parameter would break the one client that already asks). MCP is the caller
whose argument is not a person's consent, so these tools are absent from the listing without
`--allow-destructive` and refuse without `confirm: true`. The CLI asks before removing a
connection, whose endpoint and credentials cannot be rebuilt from anything stored, and does not ask
before removing a recipe, which `recipe show --json` and `recipe create` rebuild from the printed
spec. A decision to change any of these is a decision about this paragraph, not about a single
command.

**Deleting annotations is the annotator's edit loop, not the destruction of a lifecycle entity**,
and is the written exception to the `confirm` rule (`ConfirmationRequired` in
`kernel/errors.py`). The same contract holds on REST, the CLI and MCP, with nothing added by any
one of them:

- **Explicit ids only.** Every annotation to remove is named by id. No surface deletes "every
  annotation on an asset", "on a job" or "on a batch". The broadest deletion is the list a caller
  wrote out, or a track's own annotations when the call says `with_annotations`.
- **All or none.** One unknown id, or one asset outside the job, refuses the whole call and
  nothing is removed.
- **The write gates protect reviewed and released work.** The batch must be `in_annotation`
  (`BATCH_NOT_IN_ANNOTATION`) and the job not completed (`JOB_FINISHED`). The asset must still be
  `unannotated`, `annotated` or `pre_labeled` (`ASSET_NOT_WRITABLE`), so an `accepted`,
  `skipped` or `review_pending` asset refuses. A completed batch is never written again, and a
  published release is a frozen snapshot that no annotation deletion reaches.
- **Nothing undoes a deletion.** Re-adding a label creates a new annotation with a new id.

An agent is the one caller for whom a parameter is not a person's consent. MCP therefore leaves
the `confirm`-gated tools out of its listing unless a person starts the server with
`--allow-destructive` ([mcp.md](mcp.md#destructive-tools-are-not-offered-unless-you-ask)).
`delete_annotations` and `delete_track` stay listed because they are the edit loop, so the
consent for them is the person's instruction, not a flag. An agent should delete only labels it
wrote in the same task or labels the person asked it to remove, and should ask first, naming the
count and the assets, before removing labels anyone else wrote.

## An agent's quickstart

Pick the surface your client speaks. Both run the same cycle.

**CLI** (still images, progress only):

```bash
visionset init ./ws && export VISIONSET_WORKSPACE=$PWD/ws
visionset project create road-signs
echo '{"classes":[{"name":"sign","geometries":["bbox"]}]}' > schema.json
visionset schema apply schema.json --project road-signs
BATCH=$(visionset ingest ./incoming --project road-signs)
visionset batch approve "$BATCH" --jobs-of 100 --start
# label in the app, or pre-label with a model: visionset batch pre-label "$BATCH" CONNECTION
visionset batch complete "$BATCH" --promote
visionset release publish --tag v1.0 --project road-signs --split 0.7,0.15,0.15
visionset export --project road-signs --release v1.0 --target yolo11 --check
# exits 1 when consent is needed; only if the reported losses are acceptable:
visionset export --project road-signs --release v1.0 --target yolo11 --allow-lossy --out ./out
```

**MCP** (the same cycle with annotation tools): start the server with
`visionset mcp`, then call `create_project`, `create_schema_version`, `ingest`, `approve_batch`,
then loop `next_pending_assets`, `get_asset_image`, `add_annotations`, then `finish_batch`,
`promote_batch`, `publish_release`, `export_release`. [mcp-walkthrough.md](mcp-walkthrough.md)
runs it end to end.

## Identifiers

A project is addressed by its **name or its id**. Batches, jobs and assets are addressed by **UUID**
only; the commands that create or list them print the ids.

## When something is refused

REST, MCP, and CLI JSON output report domain refusals with a stable code. See the
[error code reference](error-codes.md) for meanings and recovery options.

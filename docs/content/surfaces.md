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
| Create a workspace | - | - | `init` | - |
| Create a project | yes | yes | `project create` | `create_project` |
| Edit a project description | yes | `PATCH /projects/{id}` | `project update … --description` | `update_project` |
| Read workspace settings | yes, read-only: Settings shows integrations and the job executor | `GET /settings` | `settings` | `get_workspace_settings` |
| Define a schema | yes | yes | `schema apply`, `schema draft ...` | `create_schema_version`, `*_schema_draft` |
| Add still images | upload | multipart upload, then an ingest job | `ingest DIR` (a directory on this machine) | `ingest` (same) |
| Add point-cloud scans | upload, with a frame chosen on the screen | multipart upload with a `frame`, then an ingest job | `ingest DIR --point-clouds FRAME` | `ingest` with `frame` |
| Import a labeled dataset | - | - | `import FORMAT DIR` (a directory on this machine) | `inspect_import`, `import_dataset` (same) |
| Import a video clip | yes | the video-import session endpoints, which the browser drives, and `POST /projects/{id}/video-ingests` for an upload | `ingest FILE` (needs the system video decoder) | `ingest` with a video path (same) |
| Build and approve batches | yes | yes | `batch approve` | `create_batch`, `approve_batch` |
| Work a job: read assets, set progress | yes | yes | `job next`, `job mark` | `next_pending_assets`, `set_asset_progress` |
| Confirm a job's pre-labeled assets in bulk, unseen | no: **Confirm labels** one frame at a time | `POST /jobs/{id}/confirm-pre-labeled` | `job confirm-pre-labeled` | `confirm_pre_labeled` |
| Create and edit annotations | yes | yes | **no** | `add_annotations`, `update_annotations`, `delete_annotations` |
| See the image | yes | yes | no | `get_asset_image` |
| View a scan | a 3D view | `GET .../points` (thinned points) | no | `get_asset_image` (the top-down thumbnail only) |
| Tracks across frame occurrences in a sequence | The annotator's Tracks popover | `.../occurrences`, `.../tracks`, writes under `/jobs/{id}/tracks` | `track ...` | `list_frame_occurrences`, `list_asset_occurrences`, `*_track`, `*_tracks`, `get_track_status` |
| Camera calibration of a source or an asset | - | `GET/PUT/DELETE .../calibration` | `calibration show/set/clear` | `get_calibration`, `set_calibration`, `clear_calibration` |
| Pre-label with a model | yes | yes | `batch pre-label`, `job pre-label` | `pre_label_batch`, `pre_label_job` |
| Choose the task and prompt kind a run asks with, and read its plan first | no | `task`, `prompt` on the pre-label routes and `GET /batches/{id}/pre-label` | `--task`, `--prompt`; `inference plan` | `task`, `prompt`; `get_pre_label_plan` |
| Propose labels for one asset without writing, then accept some | no | `POST /jobs/{id}/assets/{asset_id}/proposals`, `.../proposals/accept` | `inference propose`, `inference accept` | `propose_annotations`, `accept_proposals` |
| Suggest a shape from a click | yes | `POST /inference/suggest` | **no** | **no** |
| Detect every instance of a class | yes | `POST /inference/detect` | **no** | **no** |
| Download a model's weights | yes | `POST /inference/connections/{id}/download` | `inference download` | `download_connection_weights` |
| Configure model connections | yes | yes | `inference ...` | `*_inference_connection`, `download_connection_weights` |
| Complete a batch and promote | yes | yes | `batch complete --promote`, `batch finish --promote` | `complete_batch`, `finish_batch`, `promote_batch` |
| Publish and verify a release | yes | yes | `release publish`, `release verify` | `publish_release`, `verify_release` |
| Quality report of a dataset or a release | yes, the Dataset section's *Quality* panel (draft, release) | `GET /datasets/{id}/quality`, `GET /releases/{id}/quality` | `dataset quality`, `release quality` | `get_quality_report` |
| See what a release's split cut | **no** | `GET /releases/{id}/split-report` | `release split-report` | `get_split_report` |
| Export | yes | yes | `export` | `export_release`, `check_export` |
| Preprocessing recipes | yes | yes | `recipe ...` | `*_preprocessing_recipe` |
| Assess a draft recipe against a release | no | `POST /releases/{id}/recipe-assessment` | `recipe assess` | `assess_recipe` |
| List the registered augmentation operations | no | `GET /augmentation-operations` | `recipe operations` | `list_augmentation_operations` |
| List the recipe presets | yes | `GET /recipe-presets` | `recipe presets` | `list_recipe_presets` |
| Create or revoke API tokens | - | - | `token ...` | - |
| Back up, verify and restore a workspace | - | - | `workspace backup`, `workspace verify`, `workspace restore` | `backup_workspace`, `verify_workspace`, `restore_workspace` |
| Start the server | - | - | `server` | - |

"yes" in the browser column means there is a screen for it; the REST column is the complete
surface, and a dash means the step does not exist on that surface. The CLI and MCP columns name the command or tool. [cli.md](cli.md) and
[mcp-tools.md](mcp-tools.md) are the complete listings.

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
| **The CLI cannot create, edit or delete annotations.** | Drawing a label is an interactive judgement. `job mark` records progress only; annotation is a browser, REST or MCP step, or a model's with `pre-label`. | Use the browser, REST or MCP. |
| **Dataset curation is not on the CLI or MCP.** Removing an asset and reading the membership log are REST, browser (removal only) and SDK operations; there is no CLI command for either, and no CLI command to open a correction batch. | Removal and the log are left off MCP and the CLI on purpose: removal is a judgement about what a dataset should contain, and the log is an audit record a person reads. The CLI also has no command to open a correction batch. | Use the browser or REST; the log is `GET /datasets/{id}/changes`. A correction batch can be opened over REST, in the browser or with MCP `create_correction_batch`. See [datasets](datasets.md#which-surface-reaches-curation). |
| **Workspace creation and API tokens are CLI-only.** | They act on the machine's own files and credentials, so there is no remote tool to call. | `visionset init`, `visionset token ...`. |
| **No workspace backup, verify or restore over REST or in the browser.** | A backup is a host-level operation: it reads the workspace directory and writes another directory on the same machine, and a route that took a destination path would hand every token holder an arbitrary-directory write. | `visionset workspace backup` or the MCP tools on that machine. See [workspaces.md](workspaces.md#backup-verify-and-restore). |
| **MCP offers no job cancel, and the CLI offers none either.** Cancelling a queued or running background job is `POST /background-jobs/{id}/cancel` and the SDK's `job_queue.request_cancel`; no MCP tool and no CLI command reaches it. | Background jobs are long-running work a browser or a REST client follows; the MCP server offers no job tracking at all ([mcp.md](mcp.md#what-is-not-here-and-why)), and the CLI has no command for it. | Cancel over REST or the browser. |
| **MCP does not offer** a job assignee, project rename, dataset curation, release manifest and assignment reads, point-click suggestions, class detection, or background-job tracking and cancel. | Each is either a person's judgement, a read too large to hand an agent, or work a browser follows. [mcp.md](mcp.md#what-is-not-here-and-why) gives the reasoning per tool. | The REST route named there. |
| **The CLI offers no point-click suggestion and no class detection.** | Both are the annotation editor's preview (`POST /inference/suggest`, `POST /inference/detect`); `batch pre-label` and `job pre-label` are the terminal's way to ask a model for labels. | Use the browser or REST, or pre-label. See [inference](inference.md#suggesting-a-shape-from-a-click). |
| **MCP asset listings carry no original filename.** | An asset is identified by its id and content hash; the name it arrived under is not part of its identity. | Identify an asset by `asset_id`. |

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

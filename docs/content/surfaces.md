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
| Profile an [ingest attempt](ingest.md#profiling-an-attempt) or a [batch](batches.md#profiling-a-batch), read-only | no | `GET /ingest-attempts/{id}/profile` and `/inputs`, `GET /batches/{id}/profile` | `source ingest-profile`, `source ingest-inputs`, `batch profile` | `get_ingest_profile`, `list_ingest_inputs`, `get_batch_profile` |
| Build and approve batches | yes | yes | `batch create`, `batch add-assets`, `batch remove-assets`, `batch approve` | `create_batch`, `add_batch_assets`, `remove_batch_assets`, `approve_batch` |
| Rename a batch, in any state ([rules](batches.md#renaming-is-allowed-in-every-state)) | yes | `PATCH /batches/{id}` | `batch rename … --name` | `rename_batch` |
| Read a batch or a job; move a batch's schema pin | yes | yes | `batch show`, `job show`, `batch repin` | `get_batch`, `get_job`, `repin_batch` |
| Work a job: read assets, set progress, name an assignee | yes | yes | `job next`, `job mark`, `job assign` | `next_pending_assets`, `set_asset_progress` |
| Confirm a job's pre-labeled assets in bulk, unseen | no: **Confirm labels** one frame at a time | `POST /jobs/{id}/confirm-pre-labeled` | `job confirm-pre-labeled` | `confirm_pre_labeled` |
| Create and edit annotations | yes | yes | `annotation add`, `annotation update`, `annotation delete`, `annotation list` (a JSON payload from a file or stdin) | `add_annotations`, `update_annotations`, `delete_annotations` |
| See the image | yes | yes | `asset content`, `asset thumbnail` (a file written with `--output`) | `get_asset_image` |
| View a scan | a 3D view | `GET .../points` (thinned points) | `asset points` (the same buffer, written with `--output`) | `get_asset_image` (the top-down thumbnail only) |
| Tracks across frame occurrences in a sequence | The annotator's Tracks panel | `.../occurrences`, `.../tracks`, writes under `/jobs/{id}/tracks` | `track ...` | `list_frame_occurrences`, `list_asset_occurrences`, `get_track`, `*_track`, `*_tracks`, `get_track_status` |
| Camera calibration of a source or an asset | - | `GET/PUT/DELETE .../calibration` | `calibration show/set/clear` | `get_calibration`, `set_calibration`, `clear_calibration` |
| Depth map of an image asset | view and remove: the annotator's depth layer and the Images page; no attach or estimate | `GET/PUT/DELETE .../depth`, `POST .../depth/estimate`, `GET .../depth/data` | `depth show/set/estimate/clear/export` | `get_depth`, `set_depth`, `estimate_depth`, `clear_depth` (no samples) |
| Dataset embeddings of assets and confirmed regions | none | `POST .../embeddings/assets`, `POST .../embeddings/regions`, `GET .../assets/{asset_id}/embeddings` | `embed run`, `embed list` | `embed_assets`, `embed_confirmed_regions`, `list_asset_embeddings` (descriptors only, never the values) |
| Pre-label with a model | yes | yes | `batch pre-label`, `job pre-label` | `pre_label_batch`, `pre_label_job` |
| Give a class its own confidence floor on a pre-label run or a proposal | no | `class_minimum_confidence` in the pre-label and proposal request bodies | `--class-minimum-confidence CLASS=FLOOR` | `class_minimum_confidence` |
| Cancel a pre-labeling run, wherever it was started | no | `POST /background-jobs/{id}/cancel`, with the id from `pre_label_run.job_id` | `job cancel-pre-label` | `cancel_pre_label`, or cancel the request |
| Choose the task and prompt kind a run asks with, and read its plan first | no | `task`, `prompt` on the pre-label routes and `GET /batches/{id}/pre-label` | `--task`, `--prompt`; `inference plan` | `task`, `prompt`; `get_pre_label_plan` |
| Propose labels for one asset without writing, then accept some | yes, from one model, a detector with a segmenter (detect and outline) or a detector with a pose model | `POST /jobs/{id}/assets/{asset_id}/proposals` (`segmenter_connection_id` or `pose_connection_id` for a pipeline, or a written-out `pipeline`), `.../proposals/accept` | `inference propose`, `inference accept` | `propose_annotations`, `accept_proposals` |
| Ask a text-prompted proposal for a class under your own phrases | no | `phrases` on the proposal route | `inference propose --phrase` | `phrases` on `propose_annotations` |
| Check a pipeline specification without running a model | no | `POST /inference/pipelines/validate` | `inference pipeline validate` | `validate_pipeline` |
| Propagate one object from confirmed keyframes through a sequence, then review and accept | The annotator's *Propagate from keyframes* panel, under the sequence timeline | `POST /jobs/{id}/sequence-proposals`, `GET .../sequence-proposals/{run_id}`, `.../review`, `.../accept` ([contract](#sequence-auto-labeling-over-rest)) | `sequence propose`, `sequence show`, `sequence review`, `sequence accept` ([CLI and MCP](#sequence-auto-labeling-on-the-cli-and-mcp)) | `propose_sequence`, `get_sequence_run`, `review_sequence_proposals`, `accept_sequence_proposals` |
| Recompute a sequence run after a keyframe correction | yes, the panel's *Repropagate affected frames* | `POST /jobs/{id}/sequence-proposals/refresh` ([contract](#sequence-auto-labeling-over-rest)) | `sequence refresh` | `refresh_sequence_proposals` |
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
| Similarity search by an embedded asset or region | **no** | `POST /projects/{id}/embeddings/search` | `embed search` | `search_similar` |
| Semantic text search over embedded images or regions | **no** | `POST /projects/{id}/embeddings/search` with `text` | `embed search --text` | `search_similar` with `text` |
| Exact and near-duplicate evidence over stored vectors | **no** | `POST /projects/{id}/embeddings/near-duplicates` | `embed near-duplicates` | `find_near_duplicates` |
| Image-quality signals of a dataset | **no** | `GET /datasets/{id}/image-signals` | `dataset image-signals` | `get_image_signals` |
| Compute and keep a dataset's default analytics answers ([contract](analytics.md#stored-answers)) | **no**; the server queues one after a promotion | `POST /datasets/{id}/analytics-refresh-jobs` | `dataset refresh-analytics` | `refresh_analytics` |
| How many of a dataset's analytics answers are kept | **no** | `GET /datasets/{id}/analytics-refresh` | `dataset analytics-refresh` | `get_analytics_refresh` |
| Measure a dataset's images and keep the measurements | **no** | `POST /datasets/{id}/image-measurement-jobs` | `dataset measure-images` | `measure_images` |
| How many of a dataset's images are measured | **no** | `GET /datasets/{id}/image-measurements` | `dataset image-measurements` | `get_image_measurements` |
| Embedding outliers of a dataset | **no** | `GET /datasets/{id}/outliers` | `dataset outliers` | `get_embedding_outliers` |
| Embedding uniqueness and representativeness of a dataset | **no** | `GET /datasets/{id}/representativeness` | `dataset representativeness` | `get_embedding_representativeness` |
| Project a dataset's embeddings to a plane | yes, the *Embedding map* of the *Analytics* view | `GET /datasets/{id}/projection` | `dataset projection` | `get_embedding_projection` |
| Preview a diverse subset of a dataset's embeddings | **no** | `GET /datasets/{id}/subset` | `dataset subset` | `get_embedding_subset` |
| Analytics of a dataset or a release, and the occurrences behind a count (the catalogue of a release: CLI and MCP only) | yes, the Dataset section's *Analytics* view | `GET /datasets/{id}/analytics/metrics`, `POST /datasets/{id}/analytics/query`, `POST /releases/{id}/analytics/query`, `GET /analytics/selections/{token}/occurrences` | `analytics metrics`, `analytics query`, `analytics occurrences` | `list_analytics_metrics`, `query_analytics`, `list_selection_occurrences` |
| Send an analytics selection to correction, and preview it ([contract](batches.md#correcting-an-analytics-selection)) | yes, *Correct selection* in the *Analytics* view; not from the embedding map | `GET /analytics/selections/{token}/correction-plan`, `POST /analytics/selections/{token}/corrections` | `analytics correct` | `get_selection_correction_plan`, `create_selection_corrections` |
| Compare the analytics of two selections, trunks or releases | yes, *Compare* in the *Analytics* view; a selection is a bar kept from the open version | `POST /analytics/compare` | `analytics compare` | `compare_analytics` |
| Compare a dataset's or a release's vectors once and keep the comparison ([contract](analytics.md#comparing-a-large-scopes-vectors)) | **no** | `POST /analytics/vector-comparison-jobs` | `dataset compare-vectors` | `compare_vectors` |
| Whether a dataset's or a release's vectors are compared | **no** | `GET /analytics/vector-comparison` | `dataset vector-comparison` | `get_vector_comparison` |
| Saved curation views: create, list, show, revise, run, freeze, review status and delete ([contract](curation.md)) | yes, *Save view* and *Saved views* in the *Analytics* view; not revise, and it creates `analytics_selection` views only | `/projects/{id}/curation-views` and its `{name}`, `run`, `freeze`, `item-status` | `curation view create/list/show/revise/run/freeze/status/delete` | `create_curation_view`, `list_curation_views`, `get_curation_view`, `revise_curation_view`, `run_curation_view`, `freeze_curation_view`, `set_curation_item_status`, `delete_curation_view` |
| Suspect annotations of a dataset | **no** | `POST /datasets/{id}/suspect-annotations` | `dataset suspect-annotations` | `get_suspect_annotations` |
| Suggested missing annotations of a dataset | **no** | **no** | `dataset missing-annotations` | `get_missing_annotations` |
| A review queue ranked from supplied candidates | **no** | `POST /datasets/{id}/review-queue` | `dataset review-queue` | `get_review_queue` |
| Preview a split before publishing, and list a cell's members | **no** | `POST /datasets/{id}/split-preview`, `GET .../split-preview/{token}/members` | `release split-preview`, `release split-preview-members` | `preview_split`, `list_split_preview_members` |
| Pairs of a release's assets across folds that may be one sample | **no** | **no** | `release split-leakage` | `find_split_leakage` |
| See what a release's split cut | yes, each fold's share and asset count in the release history | `GET /releases/{id}/split-report` | `release split-report` | `get_split_report` |
| Export | yes | yes | `export` | `export_release`, `check_export` |
| Export only some of a release's classes | **no** | `include_class` / `exclude_class` on `POST /releases/{id}/export`, `GET /releases/{id}/export-compatibility` and `POST /releases/{id}/recipe-assessment` | `export --include-class` / `--exclude-class`, `recipe assess` | `include_classes` / `exclude_classes` on `export_release`, `check_export`, `assess_recipe` |
| Preprocessing recipes | yes | yes | `recipe ...` | `*_preprocessing_recipe` |
| Render one asset through a recipe spec | yes, the recipe editor | `POST /projects/{id}/preprocessing-preview` | `recipe preview` | **no** |
| Assess a draft recipe against a release | no | `POST /releases/{id}/recipe-assessment` | `recipe assess` | `assess_recipe` |
| List the registered augmentation operations | no | `GET /augmentation-operations` | `recipe operations` | `list_augmentation_operations` |
| List the recipe presets | yes | `GET /recipe-presets` | `recipe presets` | `list_recipe_presets` |
| Create or revoke API tokens | - | - | `token ...` | - |
| Back up, verify and restore a workspace | - | - | `workspace backup`, `workspace verify`, `workspace restore` | `backup_workspace`, `verify_workspace`, `restore_workspace` |
| Check whether a workspace opens, and recover a drifted one into a new directory | - | - | `workspace check`, `workspace recover` | - |
| Start the server | - | - | `server` | - |

The browser's export screen does not offer a class selection yet; the REST API does.

"yes" in the browser column means there is a screen for it; the REST column lists what REST
routes exist, and it lacks dataset import, workspace backup, restore, check and recovery,
workspace creation, tokens and `replay_export_report`, each a deliberate limit below. A dash means
the step does not exist on that surface. The CLI and MCP columns name the command or tool. [cli.md](cli.md) and
[mcp-tools.md](mcp-tools.md) are the complete listings.

### Sequence auto-labeling over REST

The five routes are a thin client of `visionset.inference.SequenceLabeling`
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
  since the run makes accept 409 `PROPOSAL_STALE`, and a seed deleted since makes it 404
  `ANNOTATION_NOT_FOUND`; either way every proposal not yet accepted reads `stale` in review, and
  an accepted one stays `accepted`. A `stale` proposal lists the causes found in `reasons` (an open
  vocabulary), and a seed restored exactly to what the run read makes its proposals `pending`
  again.
- **Refresh after a correction.** `POST /jobs/{id}/sequence-proposals/refresh` takes the run's
  `origin` and `proposals` unchanged and `seeds`, every keyframe of the object as it is now (a label
  accepted from the run and edited since is added even when `seeds` leaves it out). It is
  validated and planned before anything is queued, with the propose route's refusals plus
  `PROPOSAL_MISMATCH` and `PROPOSAL_STALE` (the pinned version or the connection's model moved),
  and answers 202 with an `annotation.sequence_refresh` job. Only the occurrences whose ranked
  seeds changed are rerun, a keyframe the correction did not touch bounds them, and when none is
  affected no model runs. The run reads back at `GET .../sequence-proposals/{run_id}` with its
  proposals and `refresh`: `affected` occurrences, `carried` (`old_id` and `new_id` of each
  proposal kept unchanged) and `superseded` old ids. It writes nothing, a correction made while it
  runs fails it with `PROPOSAL_STALE`, and one made after it makes its proposals `stale`.

The same workflow from a Python client: `client` is an HTTP client with `get` and `post`, such as an
`httpx.Client` (installed separately) whose `base_url` is the server and whose headers carry
`Authorization: Bearer <token>`. The ids are those of the [SDK example](annotations.md#example-propose-review-and-accept-on-the-sdk).
`tests/docs/test_executable_examples.py` runs this block against a synthetic clip with a
stand-in model.

<!-- runnable-example: sequence-rest -->
```python
import time

launched = client.post(
    f"/jobs/{job_id}/sequence-proposals",
    json={
        "connection_id": connection_id,
        "source_id": source_id,
        "start": start,
        "end": end,
        "seeds": [{"occurrence_id": seed_occurrence_id, "annotation_id": seed_annotation_id}],
        "direction": "forward",
    },
)
launched.raise_for_status()  # a refusal before anything queues carries its code
run_url = f"/jobs/{job_id}/sequence-proposals/{launched.json()['id']}"
run = client.get(run_url).json()
for _ in range(600):  # give up after about ten minutes rather than wait forever
    if run["state"] not in ("queued", "running"):
        break
    time.sleep(1)
    run = client.get(run_url).json()
else:
    raise TimeoutError(f"the run is still {run['state']}")

selection = {"origin": run["proposals"]["origin"], "proposals": run["proposals"]["proposals"]}
review = client.post(f"/jobs/{job_id}/sequence-proposals/review", json=selection).json()
statuses = [proposal["status"] for proposal in review["proposals"]]  # writes nothing
accepted = client.post(f"/jobs/{job_id}/sequence-proposals/accept", json=selection)
# 409 PROPOSAL_STALE (something moved since the run) or 404 ANNOTATION_NOT_FOUND (a seed was
# deleted) writes nothing, and every proposal not yet accepted then reviews as stale: propose again
accepted.raise_for_status()
```

### Sequence auto-labeling on the CLI and MCP

The CLI's `sequence` commands and the five MCP tools are thin clients of the same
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
- **Refresh runs inline too.** `sequence refresh FILE --seed …` and
  `refresh_sequence_proposals` take the run back as review does, with every keyframe of the
  object now, and record an `annotation.sequence_refresh` run read and cancelled like a propose
  run. They answer the REST run document, `refresh` included, and write nothing.

The same workflow from a terminal, with `VISIONSET_WORKSPACE` naming the workspace. `video` is a
connection whose model opens a sequence session, and the variables are the ids of the
[SDK example](annotations.md#example-propose-review-and-accept-on-the-sdk).
`tests/docs/test_executable_examples.py` runs this block, and the MCP one below, against a
synthetic clip with a stand-in model.

<!-- runnable-example: sequence-cli -->
```bash
visionset sequence propose "$JOB_ID" --connection video --source "$SOURCE_ID" \
  --start "$START" --end "$END" --seed "$OCCURRENCE_ID:$ANNOTATION_ID" \
  --direction forward --json > run.json
visionset sequence review "$JOB_ID" run.json  # writes nothing
visionset sequence accept "$JOB_ID" run.json --json > accepted.json  # all or none
```

`sequence show JOB_ID RUN_ID` reads the run again by the `id` in `run.json`, and
`sequence cancel JOB_ID RUN_ID` stops it from another terminal. A refusal exits 1, and with
`--json` prints `{"error": {"code", ...}}`; `PROPOSAL_STALE` from `accept` means propose again.

From an MCP client: `session` is a connected client session of the `mcp` Python SDK, for example
one talking to `visionset mcp` over stdio, and the other names are the same ids.

<!-- runnable-example: sequence-mcp -->
```python
arguments = {
    "job_id": job_id,
    "connection": "video",
    "source_id": source_id,
    "start": start,
    "end": end,
    "seeds": [{"occurrence_id": seed_occurrence_id, "annotation_id": seed_annotation_id}],
    "direction": "forward",
}
run = (await session.call_tool("propose_sequence", arguments)).structured_content
selection = {
    "job_id": job_id,
    "origin": run["proposals"]["origin"],
    "proposals": run["proposals"]["proposals"],
}
review = (await session.call_tool("review_sequence_proposals", selection)).structured_content
statuses = [proposal["status"] for proposal in review["proposals"]]  # writes nothing
accepted = (await session.call_tool("accept_sequence_proposals", selection)).structured_content
assert "error" not in accepted  # a refusal is {"error": {"code", ...}}, never isError
```

## Support tiers

Each sequence and curation capability below is in one of three tiers on each surface. These are the
only definitions; release notes and the [release runbook](releasing.md#acceptance-checklist) use
the words with exactly these meanings.

- **supported**: shipped on `main`, covered by tests, and part of the public contract in
  [backwards compatibility](compatibility.md#what-is-public).
- **experimental**: shipped on `main` and covered by tests, but its contract may change in any
  release, because it is outside the public SDK surface (the services in `visionset.kernel.services`
  `__all__`, see [what is public](compatibility.md#what-is-public)) or depends on a model whose
  behaviour is still being evaluated.
- **unavailable**: not on `main` for that surface. The cell names the open issue that will deliver
  it, says that no issue tracks it yet, or links the [intended limit](#intended-limits) behind it.

A **pending** cell is unavailable: its delivering issue is in progress and not on `main` yet. The
[support matrix](support-matrix.md#categories) grades whole labeling tasks for a release; these
tiers say which surface carries a capability. A CLI cell names its commands as the
[table above](#what-each-surface-can-do) does, which is how a test compares the two
([how the gaps are enforced](#how-the-gaps-are-enforced)).

| Capability | Browser | SDK | REST | CLI | MCP | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| Propagate one object from confirmed keyframes through a sequence, then review and accept | supported: the annotator's *Propagate from keyframes* panel, over the REST routes | experimental: `SequenceLabeling` is in `visionset.inference`, outside `visionset.kernel.services.__all__` | supported ([contract](#sequence-auto-labeling-over-rest)) | supported: `sequence propose`, `sequence show`, `sequence review`, `sequence accept`, `sequence cancel` ([contract](#sequence-auto-labeling-on-the-cli-and-mcp)) | supported ([contract](#sequence-auto-labeling-on-the-cli-and-mcp)) | Nothing is written before `accept`, which is all or none; once a seed is edited or deleted every proposal not yet accepted reads `stale`, and accept is 409 `PROPOSAL_STALE` or, for a deleted seed, 404 `ANNOTATION_NOT_FOUND` |
| Recompute a propagation after a keyframe correction | supported: the editor's *Repropagate affected frames*, over the REST route | experimental: `SequenceLabeling.refresh`, in `visionset.inference` like the rest of `SequenceLabeling` | supported ([contract](#sequence-auto-labeling-over-rest)) | supported: `sequence refresh` ([contract](#sequence-auto-labeling-on-the-cli-and-mcp)) | supported ([contract](#sequence-auto-labeling-on-the-cli-and-mcp)) | Reruns only the affected frames and writes nothing; never started for the person; a correction after it makes its proposals `stale` |
| SAM 2.1 carrying keyframes through sequence proposals | experimental | experimental | experimental | experimental: `sequence propose`, `sequence refresh` | experimental | The four checkpoints [admitted for propagation](architecture/backend/model-admission.md#sam-21-mask-propagation); other models fail the run with `SEQUENCE_SESSION_UNSUPPORTED`, except the [built-in stand-in](inference-model-reference.md#the-built-in-stand-in-and-what-it-is-for) at revision `sequence`, which tracks nothing |
| SAM 2.1 mask propagation as a tracking mode (`mask_propagation`) | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | Refused with `TRACKING_MODE_UNSUPPORTED` on every surface; the browser shows it withheld |
| Tracks, track proposals by detection association, and their acceptance | supported | supported: `TrackService` edits tracks and reads and accepts proposals; starting a run from Python is `visionset.inference.propose_tracks`, experimental | supported | supported: `track ...` | supported | The overlap rule's `iou_threshold`, `max_gap` and `minimum_track_length` on every surface |
| Gated association (motion, appearance, ambiguity) and occlusion `gaps` | unavailable, no tracking issue yet | experimental: `AssociationParameters.gating`, a kernel domain model run through `visionset.inference`, neither in the public SDK surface | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | None of the six gating fields is carried by REST, the CLI or MCP; the CLI's `track accept-proposals` reads `gaps` only from a hand-written proposals file, because `track propose` never emits them. See [gated association](annotations.md#gated-association-motion-appearance-and-ambiguity) |
| Re-identification after a long gap; new-object discovery and lost tracks | unavailable, no tracking issue yet | experimental: `reidentify` and `discover` are kernel domain functions, not part of the public SDK surface | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | Delivered as kernel code only; see [re-identifying](annotations.md#re-identifying-an-object-that-reappears) |
| Tracking identity metrics (identity switches, IDF1, HOTA) | unavailable, no tracking issue yet | experimental: `score_tracking` is a kernel domain function, not part of the public SDK surface | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | See [evaluating tracking identity](annotations.md#evaluating-tracking-identity) |
| Dataset embeddings of assets and confirmed regions, and their descriptors | unavailable, no tracking issue yet | supported | supported | supported: `embed run`, `embed list` | supported | Descriptors only on MCP, never the values |
| Embedding evidence of a dataset: current, stale and missing vectors | unavailable, no tracking issue yet | supported | supported | supported: `dataset embeddings` | supported | Read-only; nothing is recomputed or deleted. See [embedding evidence](quality.md#embedding-evidence) |
| An exact vector index over stored embeddings: build, rebuild and query | unavailable, no tracking issue yet | supported: `VectorIndexService` | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | Held in memory and never written to disk ([decision](architecture/decisions/a-vector-index-is-an-exact-scan-over-stored-embeddings.md)). The other surfaces reach one through similarity search, which builds it per call |
| Similarity search by image or region | unavailable, no tracking issue yet | supported | supported | supported: `embed search` | supported | Exact cosine over current stored vectors, and no model runs. See [similarity search](quality.md#similarity-search) |
| Semantic text search | unavailable, no tracking issue yet | supported | supported | supported: `embed search --text` | supported | English only, with the one admitted image/text pair (SigLIP 2); multilingual queries are unverified. See [text search](quality.md#text-search) |
| Embedding projections | supported: the Analytics view's embedding map, with the default parameters | supported | supported | supported: `dataset projection` | supported | Seeded PCA to two dimensions over at most 500 sampled vectors; a picture, never a similarity. See [embedding projection](quality.md#embedding-projection) |
| Quality report of a dataset, a release or an export target | supported: draft and release reports, as a summary | supported | supported | supported: `dataset quality`, `release quality` | supported | The browser's summary is an [intended limit](#intended-limits) |
| Image-quality signals (blur, exposure, resolution) | unavailable, no tracking issue yet | supported | supported | supported: `dataset image-signals` | supported | Per image; the Analytics view bins them (`image_quality_distribution`). See [image signals](quality.md#image-signals) |
| Stored analytics answers: refresh once, query without reading labels | unavailable, no tracking issue yet | supported | supported: a background job, also queued by a promotion | supported: `dataset refresh-analytics`, `dataset analytics-refresh` | supported | Only the server queues a job; the CLI and MCP refresh inline, and promoting there refreshes nothing. See [stored answers](analytics.md#stored-answers) |
| Kept image measurements: measure once, resume, reuse | unavailable, no tracking issue yet | supported | supported: a background job | supported: `dataset measure-images`, `dataset image-measurements` | supported | Only REST queues a job; the CLI and MCP measure inline. See [keeping measurements](quality.md#keeping-measurements) |
| Embedding outliers | unavailable, no tracking issue yet | supported | supported | supported: `dataset outliers` | supported | Per vector; the Analytics view bins the scores (`embedding_score_distribution`). Up to 500 stored vectors per call; every flag is a signal. See [embedding outliers](quality.md#embedding-outliers) |
| Suspect annotations from supplied predictions and duplicate labels | unavailable, no tracking issue yet | supported | supported | supported: `dataset suspect-annotations` | supported | See [suspect annotations](quality.md#suspect-annotations) |
| Embedding-based suspicion of incorrect annotations | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | Embeddings are stored, but no suspect-annotation finding reads them. See [what is weighed](quality.md#suspect-annotations) |
| Split report of a release | supported: each fold's share and asset count in the release history | supported | supported | supported: `release split-report` | supported |  |
| Analytics of composition and geometry: `class_counts`, `class_distribution`, `split_breakdown`, `image_dimensions`, `object_count_histogram`, `spatial_distribution`, `geometry_distribution` | supported: the Dataset section's Analytics view | supported | supported | supported: `analytics metrics`, `analytics query` | supported | Within the [analytics bounds](#analytics-bounds). The browser shows no [object geometry](analytics.md#object-geometry) percentile rows and no threshold controls |
| Analytics of curation quality: `quality_issue_counts`, `split_leakage`, `diversity`, `image_quality_distribution`, `embedding_score_distribution` | supported: the Analytics view, scores as histograms and split pairs as a matrix | supported | supported | supported: `analytics query` | supported | Within the [analytics bounds](#analytics-bounds). A finding is for a person to review: nothing is deleted, merged or moved to another fold |
| Kept vector comparisons: compare up to 10,000 vectors once, reuse | unavailable, no tracking issue yet | supported | supported: a background job | supported: `dataset compare-vectors`, `dataset vector-comparison` | supported | Only REST queues a job; the CLI and MCP compare inline. See [comparing a large scope's vectors](analytics.md#comparing-a-large-scopes-vectors) |
| Analytics of review: `label_verification`, `confidence_distribution`, `review_queue`, `review_status_breakdown`, `reviewed_negatives` | supported: the Analytics view | supported | supported | supported: `analytics query` | supported | From stored labels and job progress only. A reported confidence is not a calibrated probability, and the queue never accepts or edits a label |
| The occurrences behind an analytics count (selection tokens) | supported: the Analytics view's gallery | supported | supported | supported: `analytics occurrences` | supported | Refused as stale once the scope's evidence moves; query again |
| Sending a selection to correction | supported: the Analytics view, not from the embedding map | supported: `CorrectionService` | supported | supported: `analytics correct` | supported | One correction draft per original batch; what cannot be corrected is counted by reason. See [correcting an analytics selection](batches.md#correcting-an-analytics-selection) |
| Analytics that need predictions: `disagreement`, `class_confusion`, `precision_recall` | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | Catalogued, and always answered `unavailable`: no predictions are stored for a dataset or a release |
| Comparing two selections, or two releases | supported: *Compare* in the Analytics view | supported | supported | supported: `analytics compare` | supported | A selection token or a release tag is the baseline; see [analytics](analytics.md) |
| Members of a split preview, bound to a revision by a token | unavailable, an [intended limit](#intended-limits) | experimental: `PreviewScopeService.split_members`, not in `visionset.kernel.services.__all__` | supported | supported: `release split-preview-members` | supported | Read-only. See [the members behind a cell](releases.md#the-members-behind-a-cell) |
| Members of an ingest, a batch or an export before it is written, bound to a revision by a token | unavailable ([#2069](https://github.com/Robomous/VisionSet/issues/2069)) | experimental: `PreviewScopeService` is not in `visionset.kernel.services.__all__` | unavailable ([#2069](https://github.com/Robomous/VisionSet/issues/2069)) | unavailable ([#2069](https://github.com/Robomous/VisionSet/issues/2069)) | unavailable ([#2069](https://github.com/Robomous/VisionSet/issues/2069)) | Read-only. The issue covers the export. See [previewing other populations](analytics.md#previewing-other-populations) |
| Compare predictions with confirmed annotations | unavailable, no tracking issue yet | experimental: `PredictionComparisonService` is not in `visionset.kernel.services.__all__` | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | See [comparing predictions](quality.md#comparing-predictions-with-confirmed-annotations) |
| Near-duplicate detection | unavailable, no tracking issue yet | supported | supported | supported: `embed near-duplicates` | supported | Identical bytes, and groups of stored vectors over a threshold you choose, at most 1,000 vectors. The Analytics view shows the separate `diversity` metric instead. See [near-duplicate limits](quality.md#near-duplicate-limits) |
| Uniqueness and representativeness report | unavailable, no tracking issue yet | supported | supported | supported: `dataset representativeness` | supported | Per vector; the Analytics view bins the scores (`embedding_score_distribution`), which `diversity` does not compute. See [the report](quality.md#embedding-uniqueness-and-representativeness) |
| Diverse representative subsets | unavailable, no tracking issue yet | supported | supported | supported: `dataset subset` | supported | A preview: it recommends and never applies. See [embedding subsets](quality.md#embedding-subsets) |
| Similarity-based split and sequence leakage | unavailable: an [intended limit](#intended-limits) | supported | unavailable: an [intended limit](#intended-limits) | supported: `release split-leakage` | supported | Over a release with a split recipe. Every finding is for a person to review: nothing is reassigned. See [split leakage](quality.md#split-leakage) |
| Missing-annotation suggestions from supplied predictions | unavailable: an [intended limit](#intended-limits) | supported | unavailable: an [intended limit](#intended-limits) | supported: `dataset missing-annotations` | supported | Suggestions only; nothing is written. See [missing annotations](quality.md#missing-annotations) |
| Missing-object discovery within an asset, batch, selection or release | unavailable ([#1900](https://github.com/Robomous/VisionSet/issues/1900)) | supported | unavailable ([#1901](https://github.com/Robomous/VisionSet/issues/1901), [#1902](https://github.com/Robomous/VisionSet/issues/1902)) | unavailable ([#1901](https://github.com/Robomous/VisionSet/issues/1901), [#1902](https://github.com/Robomous/VisionSet/issues/1902)) | unavailable ([#1901](https://github.com/Robomous/VisionSet/issues/1901), [#1902](https://github.com/Robomous/VisionSet/issues/1902)) | Read-only and stateless; an open batch is `editable`, settled or frozen work `diagnostic`. See [discovery within a scope](quality.md#discovery-within-a-scope) |
| Active-learning review queues from supplied candidates | unavailable, no tracking issue yet | supported | supported | supported: `dataset review-queue` | supported | A ranking only; nothing is labeled or written, and no model runs. See [review queues](quality.md#review-queues). The analytics `review_queue` is a separate ranking of stored labels |
| Fuse and deduplicate candidate predictions | unavailable, no tracking issue yet | experimental: `fuse_candidates` is a kernel domain function, not in `visionset.kernel.services.__all__` | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | Box candidates only; every other shape is kept. Never removes existing labels |
| Text-prompted proposals under your own phrases | unavailable, no tracking issue yet | experimental: `visionset.inference.propose`, outside `visionset.kernel.services.__all__` | supported | supported: `inference propose --phrase` | supported | On a connection offering `text_detect`. See [phrases mapped onto classes](visual-prompts.md#phrases-mapped-onto-classes) |
| Proposals prompted by a class's reviewed examples (`visual_prompt`) | unavailable, no tracking issue yet | experimental: `visionset.inference.propose_from_examples`, outside `visionset.kernel.services.__all__` | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | No shipped model declares `visual_prompt` yet. See [asking with reviewed examples](visual-prompts.md#asking-with-reviewed-examples) |
| Point suggestions from a model running in this browser | experimental: *Browser* in the editor's choice of where a model runs | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | Never replaced by the server without asking. Its one model is [pending admission](inference-model-reference.md#browser-models-and-their-status). See [choosing where a model runs](architecture/frontend/ui-core.md#choosing-where-a-model-runs) |
| Tracking or propagation with a model running in this browser | unavailable, no tracking issue yet: *Browser* is shown disabled | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | No tracking model for the browser is published, so sequences run on the server |
| Browser sequence sessions with cancellation and resource limits | experimental: `createSam21SequenceRuntime` of the private `@visionset/browser-inference` package | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | The app does not use it, and no graphs ship. See [sequence sessions](architecture/frontend/browser-inference.md#sequence-sessions) and [their limits](architecture/frontend/browser-inference.md#limits) |
| Browser multi-frame embedding cache | experimental: an option of the private `@visionset/browser-inference` package | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | unavailable, no tracking issue yet | Browser-only work. The app sets no byte budget, so it keeps one embedding at a time ([the cache](architecture/frontend/browser-inference.md#a-bounded-embedding-cache)) |
| Saved curation views | supported, without revise and creating `analytics_selection` views only | supported | supported | supported: `curation view create/list/show/revise/run/freeze/status/delete` | supported | Showing a view reports stale evidence and recomputes nothing. See [curation views](curation.md) |

### Analytics bounds

The supported analytics rows hold within these bounds on every surface. The full contract is in
[analytics](analytics.md).

- **A call reads the whole scope.** A query, and the first page of a selection, reads every
  member of the dataset's trunk or the release's manifest. `limit` and `offset` bound the response,
  not the read. Over REST and in the SDK, later pages reuse the first one's members until something
  is written to the workspace. Each CLI command and MCP call reads the scope again.
- **Images decoded: at most 1,000.** `quality_issue_counts` and `image_quality_distribution` use
  [kept measurements](quality.md#keeping-measurements), and in `compute` mode decode the images
  without one. Over 1,000 of those after the filters, a query answers `unavailable` without decoding
  anything, and a drill-down is 422 `ANALYTICS_TOKEN_INVALID`. Run a measurement pass, or narrow it
  with class, geometry or split filters.
- **Vectors compared by a query: at most 500.** `diversity`, `embedding_score_distribution`, and
  `split_leakage` with an `embedding_model`, compare every pair of stored whole-asset vectors in pure Python, so the time grows with the
  square of their number: about 3 seconds for 500 vectors of 768 dimensions on a laptop, per query
  page and per drill-down page. Over 500, `diversity` and `embedding_score_distribution` are
  `unavailable`, and `split_leakage` counts identical content alone and says so. No vector is computed
  by a query, and region vectors are not compared.
- **Vectors compared beforehand: at most 10,000.** Once
  [a scope's vectors are compared](analytics.md#comparing-a-large-scopes-vectors), `diversity` and
  `split_leakage` answer over all of them. `embedding_score_distribution` stays at 500.
- **A zero is not a clean bill.** Exact-hash `split_leakage` over a release cut by a split recipe
  always reads zero, because the recipe keeps identical bytes in one fold, and
  `DUPLICATE_CONTENT` over a dataset's trunk is always zero, because a project holds one asset
  per content hash. Neither says that no two images look alike.
- **Releases do not record review.** `label_verification`, `review_queue`,
  `review_status_breakdown` and `reviewed_negatives` answer `unavailable` over a release.
- **Query limits.** `bins` 2 to 64, `limit` 1 to 200 buckets, at most 16 classes in a filter, and
  a selection token of at most 8,192 characters. A token is neither secret nor an authorization.

### Evaluation protocols

The contract and the evidence behind each tier:

- **The sequence contract** is `SequenceLabeling`
  ([one contract for every operation](annotations.md#one-contract-for-every-operation)); REST, the
  CLI and MCP add transport only ([over REST](#sequence-auto-labeling-over-rest),
  [on the CLI and MCP](#sequence-auto-labeling-on-the-cli-and-mcp)).
- **The workflow tests** run in CI's Python suite, over a synthetic clip with a stand-in model:
  `tests/examples/test_sequence_workflow.py` (SDK and REST) and
  `tests/examples/test_sequence_workflow_cli_mcp.py` walk propose, review, accept and a repeated
  accept, stale rejection after a moved pin or a deleted seed, and a cancelled run whose answered
  frames are accepted, checking the whole workspace after each step.
  `tests/surfaces/families/sequences.py` runs each operation and its refusals on the SDK, REST,
  the CLI and MCP (cancel not on MCP) and compares the answers.
  `frontend/ui-core/src/annotator/propagationWire.test.tsx` drives the editor's propagation hooks
  against the REST exchanges those scenarios record, `tests/fixtures/wire_sequences.json`: the
  requests the scenario's arguments produce, every answer accepted, and each refusal under the
  same code.
  `tests/examples/test_curation_reports_read_only.py` calls the quality, image-signal,
  suspect-annotation and split reports, a split preview and the analytics on all four surfaces and checks that
  no database row or stored file changed. `tests/docs/test_executable_examples.py` runs the
  examples on this page, in [curation](curation.md#examples) and in
  [annotations](annotations.md#example-propose-review-and-accept-on-the-sdk).
- **Model accuracy** is not claimed by those tests. It is measured by scripts, not surfaces:
  [sequence auto-labeling benchmarks](performance.md#benchmarking-sequence-auto-labeling),
  [human correction effort](performance.md#measuring-human-correction-effort) and
  [tracking identity](annotations.md#evaluating-tracking-identity).

## Intended limits

The [support matrix](support-matrix.md#surfaces) names the asymmetries a release is judged on.
[Backwards compatibility](compatibility.md) says what each surface promises across releases.

Use the following routes when an operation is available through a different surface. Other limits are in [limitations](limitations.md).

| Gap | Why it is a limit | What to do instead |
| --- | --- | --- |
| **A server-side video ingest needs FFmpeg 6.1 or newer on the machine that runs VisionSet.** Without it the CLI, MCP and REST refuse a clip with `VIDEO_DECODER_UNAVAILABLE`. | VisionSet never bundles or installs a decoder; FFmpeg is an optional system program ([decision](architecture/decisions/a-server-decoder-is-an-optional-system-program.md)). Frames are identical only for the same decoder build and options, so the provenance records it as the `materializer`. | Install FFmpeg, or import the clip in the browser, which decodes locally and needs none. Frames extracted elsewhere and ingested as stills carry no video provenance. |
| **No media upload over MCP.** `ingest` takes a path on the machine the server runs on: a directory, read at its top level only, or one video file. | A stdio tool call carries JSON, not a file; media is a bulk transfer that REST (`multipart` upload, then an ingest job) already does. | Put the media on the server's machine, or upload over REST or the browser. |
| **No dataset import over REST or in the browser.** `import` and `import_dataset` read a directory on the machine VisionSet runs on. | REST has no route that takes a server-side path, because it would hand every token holder an arbitrary-directory read, and there is no upload variant yet. | Run `visionset import` or the MCP tools on that machine. See [import.md](import.md). |
| **The browser's quality report is a summary.** The Dataset section shows the `draft` and `release` reports' counts and findings, but no `target` report and no evidence ids. | An asset has no address of its own in the app to link to, and what one model's format loses is already the Export panel's preflight. | Read the evidence or a `target` report over REST, the CLI or MCP. See [quality.md](quality.md). |
| **MCP does not remove an asset from a dataset.** There is no `remove_dataset_asset` tool, with or without `--allow-destructive`. | What a dataset should contain is a person's judgement, not a step in producing one, so editing the trunk's membership is not an agent workflow. Nothing is destroyed by a removal, which is why it is a limit rather than a gated tool. An agent can still read the change log with `list_dataset_changes`. | `visionset dataset remove-asset`, the browser or `DELETE /datasets/{id}/assets/{asset_id}`. To fix labels rather than drop a frame, open a correction batch (REST, the browser, `visionset batch correct` or MCP `create_correction_batch`). See [datasets](datasets.md#which-surface-reaches-curation). |
| **API tokens are CLI-only, and workspace creation is the CLI's or MCP's `init_workspace` alone.** | They act on the machine's own files and credentials, so REST and the browser have no route. MCP's `init_workspace` takes no path: it initializes only the workspace the server resolved at startup, and refuses a directory that holds anything. | `visionset init`, `visionset token ...`, or `init_workspace`. |
| **No missing-annotation suggestions over REST or in the browser.** | The report is read only and has no browser consumer, so a route would grow the published API for nothing. | `visionset dataset missing-annotations`, `get_missing_annotations` or `QualityService.assess_missing_annotations`. See [quality.md](quality.md#missing-annotations). |
| **No split-leakage report over REST or in the browser.** | The report is read only and has no browser consumer, so a route would grow the published API for nothing. | `visionset release split-leakage`, `find_split_leakage` or `QualityService.assess_split_leakage`. See [quality.md](quality.md#split-leakage). |
| **No split preview in the browser.** | The browser reads a cut only after a publish. | `visionset release split-preview`, `POST /datasets/{id}/split-preview` or `preview_split`. See [releases.md](releases.md#previewing-a-split). |
| **No workspace backup, verify or restore over REST or in the browser.** | A backup is a host-level operation: it reads the workspace directory and writes another directory on the same machine, and a route that took a destination path would hand every token holder an arbitrary-directory write. | `visionset workspace backup` or the MCP tools on that machine. See [workspaces.md](workspaces.md#backup-verify-and-restore). |
| **No workspace check or recovery over REST or MCP, or in the browser.** | Both read and write directories of the machine that holds the workspace, and which copy to keep is a person's decision. | `visionset workspace check` and `visionset workspace recover` on that machine. See [recovery.md](recovery.md#a-workspace-whose-schema-drifted). |
| **The CLI cancels only pre-labeling and sequence propose runs, and MCP only pre-labeling runs.** Other background jobs the REST API queues (an export, a weight download, an integrity check, an upload ingest) are cancelled with `POST /background-jobs/{id}/cancel` alone. | A pre-labeling run writes labels into an open job, and any surface may be the one that started it, so each surface can stop it by the job id it holds ([batches.md](batches.md#pre-labeling)). A sequence propose run is stopped by its run id: CLI `sequence cancel` reaches one running anywhere, and an MCP `propose_sequence` call stops its own when the request is cancelled. The other rows are work a browser or a REST client launched and follows; the CLI and MCP run those operations inline and block on them instead of queuing a row (an inline export and a tracking run still leave their own settled row, so recipe usage and `track proposals` see them). | Cancel over REST; the browser offers no cancel for these. |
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
owned by an issue. Offering is not parity: a `Pending` operation is not compared. No operation is
`Pending` today. A new public SDK method, REST route, command or tool with no row or
binding, a row or binding whose target vanished, a limit whose sentence left the docs, and a
`Verified` operation that no scenario runs on one of its surfaces each fail a test, and
`tests/surfaces/test_surface_coverage_enforcement.py` proves each one does. A change that closes a
gap edits its row in the same change.

Sequence auto-labeling is held to a stricter rule. Each of its operations runs a scenario on
every surface that offers it, the SDK's `SequenceLabeling` included, or the row names a limit or
a reason; a `Pending` parity or a tracked gap is not enough. A new `sequence` command, sequence
tool, `/sequence-proposals` route or public `SequenceLabeling` method fails until it joins a
sequence row or is declared SDK-only with a reason. The browser editor is a fifth column for these
rows, `_coverage.EDITOR_SEQUENCE`: each names the hook that sends the row's REST route, which the
editor test replays against exchanges the application recorded (`tests/fixtures/wire_sequences.json`,
held current by `tests/server/test_wire_fixtures.py`), or names a limit or a reason. The editor
cannot offer an operation REST does not, and a hook in the two modules the gate reads
(`_coverage.EDITOR_SOURCES`) that sends a sequence route no row names fails.

Analytics is held to two more checks. `tests/fixtures/analytics_golden.json` is a reviewed list of
questions and the answers the SDK must give, over small worlds with complete, empty, partial and
moved evidence. `test_analytics_golden.py` compares the SDK with it, then the other surfaces with
the SDK, down to what a selection token resolves to. Every metric and grouping the kernel's
catalogue names needs a case for a dataset and for a release. After a deliberate change, rewrite
the answers with `uv run python -m tests.surfaces._analytics_golden` and review the diff; the
command refuses to run in CI. `test_analytics_contract.py` compares the parameters, defaults,
bounds and answer fields each surface publishes for the query, comparison and occurrence
operations, and how each refuses a bad value. An intended difference is an `ANALYTICS_*` entry in
`_coverage.py` tied to a sentence of these pages, and no analytics scenario may skip a surface that
offers its operation.

The support tiers are checked too. `tests/surfaces/test_support_tiers.py` joins the two tables of
this page on the commands their CLI cells name and fails when they disagree about a surface, when
a tier contradicts the coverage rows, when a sequence or curation command is missing from either
table, and when an `unavailable` cell gives no issue or limit. Which commands must appear is
derived from the scenario families and the SDK bindings, not from a second list. It does not ask
GitHub whether a cited issue is still open.

## Destructive operations

Every surface follows one policy, and the kernel decides it. Destroying a lifecycle entity, a
project or a batch, takes `confirm=True` and refuses without it (`CONFIRMATION_REQUIRED`); each
surface asks in its own idiom and passes the answer down. Removing configuration that no stored
work points at takes no kernel confirmation. MCP adds one gate of its own for an agent: every
tool that removes a whole entity is left out of the listing unless a person started the server
with `--allow-destructive`.

| Operation | What it destroys | REST | CLI | MCP |
| --- | --- | --- | --- | --- |
| Delete a project | the project, its schemas and drafts, sources, assets, annotations, batches, jobs, preprocessing recipes, saved curation views, video imports, tracks and frame occurrences, its dataset and every release, published ones included (stored image bytes are shared by content hash and are kept) | `?confirm=true` | `project delete` states the cascade and asks unless `--yes` | `delete_project` with `confirm: true`, listed only with `--allow-destructive` |
| Delete a batch | the batch, its jobs and their progress, and its assets with their annotations, except an asset another batch or the dataset holds or a release names; a `completed` batch is refused whatever `confirm` says | `?confirm=true`; `GET /batches/{id}/deletion` states the numbers first | `batch delete` states the numbers and asks unless `--yes` | `delete_batch` with `confirm: true`, listed only with `--allow-destructive` |
| Delete an inference connection | its configuration; annotations keep their model provenance | no gate | `inference delete` asks unless `--yes` | `delete_inference_connection`, listed only with `--allow-destructive` |
| Delete a preprocessing recipe | the recipe; every export kept its own copy | no gate | `recipe delete`, no prompt | `delete_preprocessing_recipe`, listed only with `--allow-destructive` |
| Delete a saved curation view | the view, its revisions and their review statuses; nothing a view names | no gate | `curation view delete`, asks unless `--yes` | `delete_curation_view`, listed only with `--allow-destructive` |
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

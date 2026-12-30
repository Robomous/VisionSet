# The MCP server

VisionSet uses [Model Context Protocol](https://modelcontextprotocol.io) over stdio. An agent can
run the entire workflow - create a project, declare a schema, ingest and **inspect** images,
write annotations, promote, publish, verify, and export - without a browser, HTTP client, or
Python code.

The MCP server is the fourth client of the kernel used by the API, CLI, and SDK. It introduces
no domain decisions; the rules followed by the other surfaces apply unchanged.

```bash
visionset mcp --workspace ~/datasets/road-signs
```

## Configuring a client

The client starts the server and communicates over stdin and stdout. Pass `--workspace` in
the server arguments or set `VISIONSET_WORKSPACE` in the environment. For example:

```json
{
  "mcpServers": {
    "visionset": {
      "command": "visionset",
      "args": ["mcp"],
      "env": { "VISIONSET_WORKSPACE": "/home/you/datasets/road-signs" }
    }
  }
}
```

`python -m visionset.mcp.main` is the same server without the pre-flight check, for a client that
cannot run a console script.

### As an agent plugin

Claude Code, Codex and Gemini CLI can install VisionSet as a plugin instead: it starts `visionset mcp`
and adds eight workflow skills. Gemini installs from an archive attached to the GitHub Release. Claude Code and Codex install from `main`, which pins
the `VERSION` on `main`, so an install between a version bump and the PyPI upload cannot bootstrap.
Copilot CLI installs the Claude Code plugin, but that its server starts is unverified. The plugin
reuses a compatible `visionset` already installed for you and otherwise builds a private
environment of its own, without GPU extras and without touching any environment of yours. The
install steps, the versions checked and the limits are in
[`agent-plugins/README.md`](https://github.com/Robomous/VisionSet/blob/main/agent-plugins/README.md#install).
Cursor, OpenCode and every other client use the configuration above.

### Destructive tools are not offered unless you ask

`delete_project`, `delete_batch`, `delete_inference_connection`, `delete_preprocessing_recipe` and `delete_curation_view` are **absent from the listing** unless the server was started
with `--allow-destructive` (or, for the module form, `VISIONSET_MCP_ALLOW_DESTRUCTIVE=1`):

```json
{ "command": "visionset", "args": ["mcp", "--allow-destructive"] }
```

Startup configuration controls which delete tools an MCP client can call. Once registered,
each tool still applies its own confirmation rules. An agent can supply a confirmation
parameter itself, so enable these tools only for sessions where the client may perform the
corresponding deletions.

`visionset mcp` prints which posture it started with, on stderr beside the workspace.

`delete_annotations` and `delete_track` are always listed: removing labels by id is the
annotator's edit loop, guarded by the job's write gates. The whole policy, surface by surface, is
in [destructive operations](surfaces.md#destructive-operations).

`visionset mcp` sets `VISIONSET_MCP_ALLOW_DESTRUCTIVE` for its server from the flag alone, so a
`1` already in the client's environment does not offer these tools; the variable arms only the
module form.

**What CI checks against the installed wheel.** From a working directory outside the repository,
[`tests/packaging/test_installed_conformance.py`](../../tests/packaging/test_installed_conformance.py)
starts `visionset mcp` as a real stdio subprocess, sends `initialize` and `tools/list`, and
asserts that every stdout line is a JSON-RPC frame and the banner is on stderr; that the four
delete tools are absent by default, present with `--allow-destructive`, absent when only the
variable is set for `visionset mcp`, and present when it is set for `python -m visionset.mcp.main`;
and that a `mcp/` or `visionset/` package planted in the working directory is not imported
([#1308](https://github.com/Robomous/VisionSet/issues/1308)).

`visionset mcp` resolves the workspace with the full precedence documented in
[workspaces.md](workspaces.md) - `--workspace`, then `$VISIONSET_WORKSPACE`, then the nearest
workspace at or above the working directory - and then **states** the answer in the environment,
so the server it starts cannot disagree with it. It also opens a workspace that exists before
starting anything, which runs any pending migration and turns a corrupt, newer or non-directory
workspace into one sentence at a terminal instead of a refusal inside the agent's first tool call.

**A place with no workspace yet does not stop the server.** A client reports a server that exits as
failed, hides its stderr and caches the failure, so `visionset mcp` starts anyway. Its tools
answer `NOT_A_WORKSPACE`, whose hint names `init_workspace`, and once a workspace exists the next
call works with no restart ([decision](architecture/decisions/the-mcp-server-starts-without-a-workspace.md)).

**An agent is trusted as the user who started the server.** Its tools take paths on this machine and
act with that user's filesystem access, so run an untrusted agent in a sandbox. The
[threat model](security.md#cli-and-stdio-mcp-operator-trust) lists what is and is not gated.

**No token is involved.** A token authenticates an HTTP client; an agent reaching this server is
already inside the sandbox the workspace defines, and there is nothing further to prove. There
are no token-administration tools either, for the reason [auth.md](auth.md) gives: minting a
credential is a privilege-escalation primitive pointed at the agent's own sandbox, and an agent's
"shown exactly once" is a transcript.

For the same cycle as a session rather than a reference - every call in the order an agent meets
it, and what twelve real agent runs did with it - see
[mcp-walkthrough.md](mcp-walkthrough.md).

## The tools

The tools below are grouped by workflow. The [generated tool reference](mcp-tools.md) lists
the exact tool names, parameters, and descriptions served to clients.

### Projects and schema

| | |
| --- | --- |
| `create_project` | Make a project and the empty dataset that is its trunk. |
| `list_projects` | Everything in this workspace. |
| `get_project` | The project, its dataset id, and how far its work has got. |
| `update_project` | Rename the project (its dataset follows), change the description, or both. An empty description clears it. A rename is not gated: it destroys nothing and renaming back undoes it. |
| `get_schema` | The classes, the active version, and every version that exists. |
| `compare_schema_versions` | What one version did to another. Writes nothing. |
| `preview_schema_change` | What a proposed change would do. Writes nothing. |
| `list_geometries` | The geometry kinds this build can store, by name. |
| `list_blocking_assets` | The frames whose annotations a proposed change would orphan, paged. Writes nothing. |
| `create_schema_version` | Apply one. `allow_destructive` for a narrowing change. |
| `get_schema_draft` | The version a project is still writing, shared and revision-stamped; `SCHEMA_DRAFT_NOT_FOUND` when nobody has started one. |
| `set_schema_draft` | Write the whole draft, creating it when none exists. `revision` refuses a stale write. |
| `publish_schema_draft` | Turn the draft into the next version, and clear it. `allow_destructive` for a narrowing change. |
| `clear_schema_draft` | Throw the draft away without publishing it. Destroys shared work; nothing recovers it. |

### Sources and ingest

| | |
| --- | --- |
| `ingest` | A local directory of stills in, or of point-cloud scans with a `frame`, one batch out - none when nothing new was read and no `batch_name` was given. `batch_id` adds to an existing draft batch of the project instead (and excludes `batch_name`: giving both is `VALIDATION_ERROR`, as it is over REST), `source_name` names the source. Synchronous; the answer is `visionset.wire.ingest_outcome`, the document `visionset ingest --json` prints too. `~` is expanded. A video file path is decoded by the system video decoder, with optional `ranges` and `sample_count`; see [ingest.md](ingest.md#server-side-video-ingest). |
| `list_sources` | The folders a project was built from, and the clips a browser import declared for it - read-only, both kinds. |
| `get_ingest_profile` | What one ingest job or video import was offered, read and added. Reads only. See [ingest.md](ingest.md#profiling-an-attempt). |
| `list_ingest_inputs` | The items it read and the entries it could not, paged; `outcome` keeps one kind. |
| `backfill_thumbnails` | Render previews that are missing. |
| `inspect_import` | What importing a labeled dataset from a local directory would do and drop. Writes nothing. |
| `import_dataset` | A labeled dataset from a local directory in, one approved batch out, labels as `import` provenance. Refuses a loss until `consent_lossy` names its kind. Synchronous, with progress. See [import.md](import.md). |

### Batches

| | |
| --- | --- |
| `list_batches` | Outstanding work, with progress. |
| `get_batch` | One batch: state, schema pin, progress, jobs. |
| `get_batch_profile` | What a batch holds, how its assets arrived and what evidence exists about them. Reads only. See [batches.md](batches.md#profiling-a-batch). |
| `create_batch` | Start a draft over a chosen set of a project's assets. |
| `add_batch_assets` | Put assets into a draft. |
| `remove_batch_assets` | Take assets out of a draft. Deletes nothing. |
| `rename_batch` | Give it a new name, in any state. Nothing else changes, published releases included. |
| `approve_batch` | Freeze it, pin the schema, cut it into jobs. `start: true` opens it for annotation in the same call, and `started` in the answer says whether that happened. |
| `start_batch` | Open it for annotation. |
| `get_pre_label_plan` | Which classes a run of a connection would ask about, which it would leave out, and what shapes it writes. |
| `pre_label_batch` | Ask a model to label every untouched asset of a batch, one run per open job; one outcome per job. Blocks until it is done, sending progress notifications. |
| `pre_label_project` | The same, over every open batch of a project or the named ones; one outcome per open job. Blocks until done, sending progress notifications. |
| `repin_batch` | Move its schema pin onto the current active version. |
| `list_batch_assets` | What is in it, paged, with each asset's job and progress. `job` narrows it to one job's frames. |
| `complete_batch` | Close it, once every job is complete. `promote: true` moves the finished assets into the dataset in the same call, and `promoted` in the answer counts them. |
| `finish_batch` | Close every unfinished job and then the batch, in one step, once every asset is settled. All or nothing: a refusal leaves every job as it was. `promote` as on `complete_batch`; `jobs_completed` counts the jobs it closed. |
| `promote_batch` | Move the finished assets into the dataset. |
| `create_correction_batch` | Start a draft that corrects a completed one. |

A batch is born from an ingest in the ordinary case, and the three composition tools are for
the other one: picking a subset by hand, which is what a person curating in a gallery client does and what an
agent doing the same work needs. All three are `draft` only, because past approval the batch
is already cut into jobs — see [batches.md](batches.md).

`approve_batch`, `complete_batch` and `finish_batch` each take the next step of the walk as a parameter, on the
`job_started` principle below: a move an agent asked for is made and reported, never made behind
it. `start: true` on `approve_batch` is `start_batch` in the same call, and `promote: true` on
`complete_batch` or `finish_batch` is `promote_batch` in the same call; `started` and `promoted` in the answers say
what each did, so an agent reading only the answer knows which state the batch is in and how
many assets entered the dataset - `promoted` is zero when nothing was asked to move and zero
again when the trunk already held every asset, since promotion is a union. The first step
commits before the second is attempted: a refusal is the second step's own, and it leaves the
batch where the first step put it - `approved`, or `completed` - which `get_batch` confirms. The
one refusal the composed forms meet in practice is approval's own, a project with no schema,
which leaves the batch a draft. `start_batch` and `promote_batch` are unchanged for a caller that
wants the steps apart.

### Jobs and annotations

| | |
| --- | --- |
| `get_job` | State, counts, the batch and schema it answers to, and the pre-label run it shows ([which one](batches.md#pre-labeling)). |
| `next_pending_assets` | The loop primitive: what is left to annotate. |
| `pre_label_job` | Ask a model to label every untouched asset of the one job you hold. Blocks until it is done, sending progress notifications. |
| `cancel_pre_label` | Stop the pre-labeling run under way on a job, whichever surface started it; answers `get_job`'s shape. Cancelling a `pre_label_*` request stops its own run the same way, between whole frames. |
| `validate_pipeline` | Check a pipeline specification against the workspace's connections, pins and offers, and return its content-derived id. Runs no model. |
| `propose_annotations` | Ask a model what it would label on one asset of a job. Writes nothing; geometry in the asset's native pixels. |
| `accept_proposals` | Store selected proposals, all or none, as `pre_labeled` (default) or, when a person accepts them, `annotated`. Never replaces a stored label. |
| `list_project_assets` | Every asset in the project, paged - including one removed from every batch. `source_id` narrows it to one source. |
| `get_asset` | One asset's metadata, with no image bytes. |
| `list_asset_batches` | Every batch that carries an asset, oldest membership first. |
| `get_asset_points` | A point-cloud scan's points, thinned to at most 20000, in the scan's own frame. |
| `get_asset_image` | **Look at the pixels.** See below. |
| `get_calibration` | The camera calibration of a source, or of one asset (its override and the one that applies). Exactly one of `source_id` and `asset_id`. See [sources.md](sources.md#camera-calibration). |
| `set_calibration` | State a source's calibration, or override it for one asset; replaces whole. Refuses one measured at another size, and replacing one that 3D labels resolve to with a different one. |
| `clear_calibration` | Remove a source's calibration or an asset's override. Refused while 3D labels would be left without one or would fall back to a different one, or when an asset would fall back to a source calibration of another size. |
| `get_depth` | The descriptor of an image asset's depth map: size, valid pixel count, range in metres and source, never the samples. `DEPTH_NOT_FOUND` when it carries none. |
| `set_depth` | Attach an image asset's depth map from a file on this machine, replacing any it carried. A 16-bit image needs `scale` and `invalid_value`; `convention="ray"` needs a calibration. Each conversion comes back in `losses`. The map is recorded `imported`, or `measured` with `measured=true`. |
| `estimate_depth` | Attach the depth a model estimates for an image asset, recorded `estimated`. The connection must be offered `depth` (a local connection to a curated checkpoint admitted as metric), else `UNSUPPORTED_TASK`. The map's source is `<model_id>@<revision>`: the model's estimate, not a measurement. Over a measured or imported map it is refused with `DEPTH_WOULD_REPLACE_SUPPLIED` unless `replace_supplied=true`, which is the person's decision. |
| `clear_depth` | Remove an image asset's depth map; a release that froze it keeps its copy. None is not an error. |
| `list_asset_annotations` | What is already on an asset, with ids for editing. |
| `add_annotations` | Write labels. All or none. |
| `update_annotations` | Replace labels wholesale, by id. All or none. |
| `delete_annotations` | Remove labels, by id only. All or none. No confirmation; see [destructive operations](surfaces.md#destructive-operations). |
| `set_asset_progress` | Say an asset is `skipped`, or move it otherwise. |
| `confirm_pre_labeled` | Keep a model's labels on every `pre_labeled` asset of a job, unseen: each becomes `annotated` (never `accepted`) and reads `bulk_confirmed`. Skips human review; only when the person asks. |
| `complete_job` | Close it, once every asset is settled. |

#### There is no `start_job`: the first write starts it

A job moves `pending → in_progress → completed`, and over this surface **nothing asks you to make
the first move**. Every tool that labels or settles frames for a person - the three annotation
tools, `set_asset_progress`, `confirm_pre_labeled`, the acceptance tools `accept_proposals`,
`accept_track_proposals` and `accept_sequence_proposals`, and `complete_job` itself - starts a
`pending` job on the way in, and every one of them publishes **`job_started`** in its answer, so the
move is a fact you are told rather than one that happens behind you. `job_started` is `false` on every later call.

The start is **part of the write**: it happens inside the write's own transaction
(`JobService.starting_on_write`), so a write that is **refused** - an unknown annotation id, an
asset whose labeling is over, a closed batch, an unsettled `complete_job` - leaves a `pending` job
`pending`, and its error envelope has no start to report. `update_annotations` and
`delete_annotations` refuse an empty list, and `add_annotations` treats one as a no-op that starts
nothing (`job_started: false`, `total: 0`), as does a `set_asset_progress` to the state the asset
already holds. A confirmation with no frame to confirm and an acceptance of proposals already
stored do start a `pending` job, although they write no label.

Only `pending` moves. A job that is already `in_progress` - including one another caller started
while this write was deciding - reports no start; a `completed` one is
left alone here and then **refused by the write's own gate** - `JobFinished` (409
`JOB_FINISHED`), since #439 - so the auto-start neither re-opens finished work nor hides the
refusal behind an `InvalidTransition` of its own. A job whose batch is not `in_annotation`
refuses exactly as it always did: the batch gate is checked first, so a closed batch is not
quietly marked as being worked on.

**`pre_label_job` starts nothing**, and the two fan-outs built on it do not either. The tools that
edit tracks, such as `start_track`, `observe_track` and `delete_track`, do not start a job either.
Auto-start records that somebody is working the job, and a model's unattended pass is
nobody working it: the labels land `pre_labeled` for a person to take over, so a job pre-labeled
and not yet opened is still `pending`, and the first annotation write starts it as it always did.
`accept_proposals` does start one: an agent choosing proposals for an asset is working the job.

`complete_job` starts a job too, which is not redundant: a correction batch cut over
already-labeled assets opens fully settled (see [batches.md](batches.md)), so its job can be
finished with no edits at all and no other write would ever have reached it.

This is a **decision about this surface**, not about the model. `JOB_TRANSITIONS` is unchanged and
both hops still go through the same funnel; the REST API and the CLI keep their explicit start,
because the annotator page is what drives REST and it has always started a job when a human opens
one, while a CLI's explicitness is its contract. #109 has the measurements: two of #36's twelve
real agent runs labeled a whole job and then had `complete_job` refuse, having had no reason to
start it - writing was gated on the *batch* and not on the job, so nothing in the loop forced the
call until the end. #439 has since added a job gate, but it changes none of this: `pending` is an
*open* state, so the first write still starts the job it walks into.

### Tracks

A track follows one object through the frame occurrences of a video, image-sequence or point-cloud-sequence source, observing an
annotation already drawn at each (see
[annotations.md](annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks)).

| | |
| --- | --- |
| `list_frame_occurrences` | A sequence source's positions and the asset each decoded to, in position order. |
| `list_asset_occurrences` | An asset's occurrences in every sequence source it sits in, by source registration then position: which sources' tracks may observe it. |
| `list_tracks` | A source's tracks, each with its observations. Where a track id comes from. |
| `get_track` | One track by id, with its observations and class, without listing the source's tracks. |
| `get_track_status` | A track's observations counted by the progress their assets hold in one batch; `settled` only when the batch holds every observation of a non-empty track and each is settled. |
| `create_track` | An empty track of a class the active schema declares, on a video, image-sequence or point-cloud-sequence source. |
| `start_track` | Create a track of an annotation's class and observe the annotation with it, in one write: a refusal leaves no empty track. The class is judged against the batch's pinned version. |
| `observe_track` | Attach an annotation drawn at an occurrence's asset, through the job carrying it. A `pre_labeled` asset is refused: a person edits or confirms it first. |
| `unobserve_track` | Detach one observation; the annotation stays. |
| `unobserve_tracks` | Detach several observations in one transaction, all or none; the annotations stay. |
| `set_track_class` | Rename a track and every annotation it observes, in one transaction. |
| `merge_tracks` | Absorb one track into another of the same source, class and geometry type. |
| `split_track` | Cut a track at an occurrence; answers `{kept, created}`. |
| `delete_track` | Delete a track, and its annotations with `with_annotations`. No confirmation. |
| `propose_tracks` | Run a detector over a range of a sequence and link its boxes into tracks. Writes nothing to the dataset; the run is recorded as a job, as CLI `track propose` records its run. |
| `get_track_proposals` | Read the proposals of a finished tracking run of a job, for a `propose_tracks` call whose answer was lost. Writes nothing. |
| `accept_track_proposals` | Store proposed tracks as a person's acceptance, all or none. Only on a person's explicit say-so. |
| `propose_sequence` | Carry one object from its confirmed keyframes through a range of a sequence, in a required `direction`. Writes nothing to the dataset and accepts nothing; the run is recorded as a job, as CLI `sequence propose` records its run, and cancelling the request keeps the answered frames' proposals. |
| `refresh_sequence_proposals` | Recompute a run after a person corrected its keyframes, rerunning only the frames the correction affects and carrying the rest. Writes nothing to the dataset; the run is recorded as a job, as CLI `sequence refresh` records its run. |
| `get_sequence_run` | Read a propose or refresh run of a job: its state, `done` of `total` frames, and its proposals once it completed or was cancelled; a refresh run also its `refresh` changes. Writes nothing. |
| `review_sequence_proposals` | Read each proposal's `pending`, `accepted`, `rejected` or `stale` status, and the causes found for a `stale` one in `reasons`. Writes nothing; `rejected` is the caller's and never stored. |
| `accept_sequence_proposals` | Store proposals of a run as reviewed labels, all or none. Only on a person's explicit say-so. |

Every write but `create_track` names the job acting, and the job must carry every observed asset
the operation touches at a writable progress - a job holding some of a track's assets cannot
restructure the rest. None of them starts a job: an observation needs an annotation, and the
annotation write already did. There is no `get_track`; every write answers the whole track.

### Datasets, releases and export

| | |
| --- | --- |
| `dataset_stats` | Class balance in the trunk right now. |
| `list_dataset_changes` | The trunk's append-only log, oldest first: each promotion that added assets and each removal. Paged with `limit` (100 by default, at most 1000) and `offset`. Writes nothing. |
| `publish_release` | Freeze it under a tag, immutably. `split` takes `group_by: "group_label"` to keep each import group, such as a nuScenes scene, in one fold, or `group_by: "sequence"` with `block_size` to keep each block of a clip or imported sequence in one fold (`SEQUENCE_SPLIT_REFUSED` when no asset sits in a sequence or a fold would be empty). Refuses while an open batch holds unreviewed work, or an asset lost its labels in a batch that then skipped it or was deleted; `allow_unreviewed` is the human's consent. |
| `list_releases` | Everything published, with counts and hashes. |
| `list_release_assets` | The assets a release froze, paged, with each one's fold; `split` narrows to one fold. |
| `list_asset_releases` | The releases that froze one asset. |
| `verify_release` | Re-hash every blob a release names. |
| `preview_split` | What a split would cut if the dataset were published now, without publishing: the dataset counts, the unreviewed-asset count and the same report as `get_split_report` under `report`, with an `evidence_revision` and a `token` for its members. Stores nothing and is provisional; refused for what `publish_release` would refuse, and it does not check a tag. `split` takes the recipe, `allow_unreviewed` consents as `publish_release` does. |
| `list_split_preview_members` | The assets, occurrences or annotations (`unit`) behind a `preview_split` token, narrowed by `fold` and `label_class`. Each page reads the whole dataset again, so ask for `limit` 200. `ANALYTICS_SELECTION_STALE` once the dataset has changed: preview again. |
| `get_split_report` | What a release's split recipe cut: assets, units and annotations per class for each fold, the requested and actual share, `balance` (prevalence and imbalance per fold, null with a reason when unavailable) and `warnings` (stable `code` and `message`, an open set). No asset ids. A release with no recipe is refused with `NO_SPLIT_RECIPE`. |
| `get_quality_report` | What is wrong with a dataset (no `tag`), a release (`tag`) or a release for one export context (`tag` and `target` or `format`): issues by `severity`, each with a stable `code`, `remedy`, `count`, capped sorted `evidence` and `guard`, the error code that refuses on it today or null for a check only the report makes. It reads and never fixes, and it cannot judge whether a label is right. See [quality](quality.md). |
| `search_similar` | The dataset images nearest one asset, or the regions nearest one annotation's region, by its current stored vector under the curated model; `tag` searches a release's images. Filters and `exclude_self` narrow the candidates before ranking; each hit carries a cosine `score` in [-1, 1], higher is closer, and pages carry `next_cursor`. It changes nothing, and for an asset or region subject it runs no model. With `text` (and `kind`) it searches by an English description instead: a text query runs the curated SigLIP 2 text tower, once, and the text is never stored; see [text search](quality.md#text-search). |
| `find_near_duplicates` | The images sharing one content digest, and groups of images or regions whose current stored vectors under the curated model are at least `threshold` in cosine pair by pair, with the pairs across groups as `bridges`; `tag` compares a release's images. It runs no model and deletes or moves nothing. See [near duplicates](quality.md#near-duplicates). |
| `find_split_leakage` | Pairs of a release's assets in two different folds that may be one sample: identical bytes, one sequence, clip or group label, or current stored image vectors of the curated model at least `threshold` in cosine, each finding with all the evidence it holds. Same-fold pairs are never listed, `near_duplicate_status` says when vectors were not compared, and `shared_sequence_status` where the clip positions were read. `evidence` lists only findings holding the kinds it names, to reach near duplicates ranked below many sequence findings. It runs no model and reassigns nothing; a release with no recipe is refused with `NO_SPLIT_RECIPE`. See [split leakage](quality.md#split-leakage). |
| `get_embedding_evidence` | Which members of a project's dataset carry current, stale or no vectors under the curated model and a region rule, provenance per model revision, and at most 20 stale vectors each with a `reason`. A stale vector is evidence, not a defect; it reads no weights and changes nothing. See [embedding evidence](quality.md#embedding-evidence). |
| `get_embedding_outliers` | Stored vectors of a project's dataset unlike their neighbours, under the curated model: a Local Outlier Factor and a mean nearest-neighbour cosine distance for each, at most 20 flagged rows with `asset_id`, `annotation_id`, `occurrence_id` and a `reason`, and a `status` that says when too few or too many vectors were judged. Every flag is `info`, not a confirmed defect; it runs no model and changes nothing. See [embedding outliers](quality.md#embedding-outliers). |
| `get_embedding_representativeness` | How unique and how representative a project's stored vectors are under the curated model, per group (the whole dataset, or each class with `group_by=label_class` for region vectors): clusters with size, share and medoid, `coverage`, at most 20 `most_unique` and `least_represented` rows each with `asset_id`, `annotation_id`, `occurrence_id`, both scores and a `reason`, and `missing` members with no vector. Every score is `info`, not a defect, and a group too small or more than 500 vectors is not scored; it runs no model and changes nothing. See [embedding uniqueness and representativeness](quality.md#embedding-uniqueness-and-representativeness). |
| `get_embedding_projection` | A reproducible two-dimensional projection of a project's stored vectors under the curated model: `points` with `x`, `y`, `asset_id`, `annotation_id`, `occurrence_id` and `label_class` (for `kind=asset` the annotation and occurrence are null, so a selection maps to assets), a seeded `limit` sample that keeps `min_per_class` of each region class, `current`, `sampled`, `stale`, `unusable`, `compared` and `missing`, a `digest` with `parameters` and `runtime` that identify a stale projection, and `quality` with trustworthiness and explained variance. Distance in the plane is not similarity, and the `note` says so; it is read-only and runs no model. An unknown `method` or a bad parameter is refused with `INVALID_PROJECTION_PARAMETERS`. See [embedding projection](quality.md#embedding-projection). |
| `get_embedding_subset` | A preview of `budget` diverse stored vectors of a project's dataset under the curated model, chosen by `kcenter` or `facility`, with `min_per_class` and `max_per_class` for region vectors: `picks` in order with `asset_id`, `annotation_id`, `occurrence_id`, `rank`, `label_class`, `distance` and a `reason`, `classes` with `short` ones first, `quality` and the `random` and `stratified` `baselines` it is measured against, and `missing` members with no vector. Unsatisfiable constraints are refused with `INVALID_SUBSET_PARAMETERS` and the numbers. It only recommends: nothing is selected, moved, deleted or reassigned. See [embedding subsets](quality.md#embedding-subsets). |
| `get_image_signals` | Blur, exposure and resolution of every image in a project's dataset: per signal code, capped flagged asset ids with the measured value and the threshold. Every signal is `info`, a measured fact and not a confirmed defect; thresholds are optional arguments. It reads and never rejects anything. See [image signals](quality.md#image-signals). |
| `measure_images` | Measure the images of a project's dataset that have no kept measurement, at most `limit` (default 500) per call, and keep them, so `get_image_signals` and image-quality analytics answer without decoding. Call it until `remaining` is 0. Changes no image or label |
| `get_image_measurements` | How many images of a project's dataset have a kept measurement, how many lack one and how many have no media. Reads only |
| `refresh_analytics` | Compute and keep the default analytics answers of a project's dataset, so `query_analytics` answers them without reading labels. `promote_batch` refreshes nothing; call this afterwards. Returns when it is done. Changes no image or label. See [stored answers](analytics.md#stored-answers). |
| `get_analytics_refresh` | How many of those answers are kept, whether a refresh ran since the dataset last changed, and the latest background `job`. Reads only |
| `get_suspect_annotations` | Reviewed dataset labels that evidence says may be wrong, ranked by score: `class` and `geometry` suspicions from the predictions passed in, and `duplicate` same-class labels on one asset. Each finding carries a reason, the model (null for a duplicate) and a score in [0, 1]; every one is a suspicion, not a confirmed error. It runs no model and changes nothing. See [suspect annotations](quality.md#suspect-annotations). |
| `get_missing_annotations` | Objects a model found that no label in a project's dataset covers, from the predictions passed in: `missing` on an asset a person judged, `reviewed_negative` on a frame a person confirmed empty or inside a stated negative. Predictions on assets nobody judged are only counted, and `ignored` regions drop what they hold. Each suggestion carries the model, prediction and unit ids, the box, a reason and a score in [0, 1]; every one is a suggestion, not a confirmed omission. It runs no model and changes nothing. See [missing annotations](quality.md#missing-annotations). |
| `get_review_queue` | Review candidates in a project's dataset ranked for a person: `candidates` passed in, and the findings and suggestions of a `suspect_report` and a `missing_report`, by separately normalized `uncertainty`, `diversity` and `coverage` under weights and a seed, with `max_per_class` and `max_per_sequence` caps. `reviewed` keys are left out unless in `reopen` or `reopen_all`. Each item carries its rank, score, components, uncertainty source, distance, ids and a reason; the queue records its parameters, `workspace_revision` and `evidence_revision`. Every item is a candidate, not a confirmed error. It runs no model and changes nothing. See [review queues](quality.md#review-queues). |
| `list_analytics_metrics` | The analytics catalogue for a project's dataset (or a release with `tag`): each metric's unit, groupings and whether this build computes it. See [analytics](analytics.md). |
| `query_analytics` | One metric over a project's dataset trunk, or a release with `tag`: unit, denominator, coverage, provenance, the evidence revision and buckets in key order, at most `limit` (default 50, at most 200) with `next_cursor`, each with a `selection.token`. `min_relative_area` and `max_aspect_ratio` set what `geometry_distribution` flags as [unusual](analytics.md#object-geometry). An unserved metric is `status=unavailable` with a reason. Reads only. |
| `compare_analytics` | One metric over two sides of a project, each its trunk, a release (`*_tag`) or a selection token (`*_selection`): both full results, `compatible` with the `incompatibilities` that withhold every delta, per-key `deltas`, and `overlap` tokens for the shared and one-sided assets. Sides of two projects are `ANALYTICS_COMPARISON_REFUSED`. Reads only. See [analytics](analytics.md#comparing-two-sides). |
| `get_vector_comparison` | Whether the current vectors of a project's dataset, or a release with `tag`, are compared: `vectors`, `stale`, `missing`, `max_vectors`, `compared` and the latest background `job`. Reads only. See [comparing a large scope's vectors](analytics.md#comparing-a-large-scopes-vectors). |
| `compare_vectors` | Compare every two of those vectors, at most 10,000, and keep which are near-duplicates, so `query_analytics` answers `diversity` and `split_leakage` over all of them. Returns when it is done. Changes no image, label or vector. |
| `list_selection_occurrences` | The asset and frame-occurrence ids behind a selection token, paged with `limit` and `offset`. A token whose scope changed is `ANALYTICS_SELECTION_STALE`: query again. |
| `get_selection_correction_plan` | What sending a selection to correction would create: one draft per original batch with its final name, what is `left_out` by reason, and `can_create`. Reads only. See [correcting an analytics selection](batches.md#correcting-an-analytics-selection). |
| `create_selection_corrections` | Create those drafts, all or none, each with its `parent_batch_id`. `NOTHING_TO_CORRECT` when every asset is left out. No release changes. |
| `create_curation_view` | Save a [curation view](curation.md) on a project: what to compute (`kind`), over the dataset trunk or a release (`tag`), with every default written into the stored spec. `mode="frozen"` computes it now and keeps its ordered ids. |
| `list_curation_views` | A project's saved curation views, oldest first, each with its revision count. |
| `get_curation_view` | A view's revision, a page of its ordered items, and its evidence against the workspace now: `fresh`, `stale` or `missing`. Never recomputes. |
| `revise_curation_view` | Add a revision with a new spec; earlier revisions are kept. |
| `run_curation_view` | Compute a query view again as a new revision; review statuses carry over by item key. A frozen view is `CURATION_VIEW_FROZEN`. |
| `freeze_curation_view` | Compute a view's spec and keep the ordered result as a frozen revision. |
| `set_curation_item_status` | Mark one item `pending`, `reviewed` or `skipped`. Bookkeeping on the view only: no label, job, dataset or release changes. |
| `list_formats` | Installed exporters, which are lossy, what each can write, and the targets it writes for. |
| `list_export_targets` | The models a release can be exported for, each with the format it resolves to and its hints. |
| `format_matrix` | Every installed importer and exporter once per direction, with its geometries, lossiness and the tests recorded for it ([verification matrix](architecture/backend/formats.md#verification-matrix)). |
| `check_export` | What a target or a format would drop from a release, before writing anything. Exactly one of `target` and `format`; `recipe` also checks that the recipe can run, and counts what a cropping resize cuts away. `include_classes` or `exclude_classes` (never both) judge the export of only some classes; a class left out by request is not a loss. `compatible` is the release verdict; `consent_required` is what `export_release` needs `allow_lossy` for. |
| `assess_recipe` | What a draft pre-processing recipe would do to a release, before it is saved: every step's verdict per class and geometry, then the images the export would write or the refusal it would answer with given `allow_lossy` (and `include_classes` or `exclude_classes`, over the retained annotations only), and for a balancing spec each class's train labels before and after. Never refuses for the recipe itself; consent is `check_export`'s answer. |
| `export_release` | Write a release to a local directory, for a target or in a format. `dest` is absolute, outside the workspace, and empty unless `allow_non_empty`; every image is hash-checked first. `allow_lossy` where needed; `recipe` applies a pre-processing recipe by name; `include_classes` or `exclude_classes` (never both) write only some of the release's classes, numbered by the format's own rules, and need no `allow_lossy`. |
| `replay_export_report` | Whether an export's augmented variants are reproducible here, from its `visionset-export-report.json` alone (an absolute path to the file or its directory): every recorded plan derived again from the report's own recipe, and the codec and drivers compared with the installed ones. `outcome` is `match`, `environment_differs`, `mismatch` or `unrecorded`. Opens no workspace ([replaying a report](preprocessing.md#determinism-and-its-scope)). |
| `list_augmentation_operations` | Every augmentation a recipe step can name, once per registered `(op, version)`: its parameters with kind, default and range, and the modalities, geometries and tasks it serves ([the registry](preprocessing.md#the-augmentation-registry)). |
| `list_recipe_presets` | Ready-made recipe specs to start from, with the tasks and label kinds each serves ([presets](preprocessing.md#presets)). |
| `create_preprocessing_recipe` | Store a named [pre-processing recipe](preprocessing.md) on a project: a resize step, augmentation steps, how many variants each train image gets, and an optional `balance` that plans them per image toward class counts ([balancing](preprocessing.md#balancing-classes)). |
| `list_preprocessing_recipes` | A project's recipes, each with its whole spec. `name` is what `export_release` takes as `recipe`. |
| `get_preprocessing_recipe` | One recipe by name, with its whole spec. |
| `update_preprocessing_recipe` | Replace a recipe's spec whole, and rename it with `new_name`. An export that already ran kept its own copy of the spec, so only the next export with that name is affected. |

### Inference connections

| | |
| --- | --- |
| `get_inference_connection` | One connection by name or id: origin, revision, runtime compatibility, admission, capabilities and actions. |
| `list_inference_connections` | Every configured connection, with setup state and actions. |
| `list_providers` | The installed inference drivers and the checkpoints each offers by name, to pick a `provider_id` and a pinned model from, plus this machine's runtime profile and whether each model can run here, with the reason when it cannot, and what the shared cache already holds of each curated revision (`weights_cache`, `bytes_needed`), read offline. Devices are not probed here: `runtime.device_probe.status` is `not_probed`; `visionset inference providers --probe-devices` lists them. |
| `model_download_size` | What fetching a model would cost, before anything fetches it. |
| `create_inference_connection` | Configure one. Downloads nothing, contacts nothing. `origin` is optional and defaults by kind, as on REST. |
| `download_connection_weights` | Fetch a local connection's weights; `repair: true` re-fetches damaged files only. Synchronous, sending progress notifications in bytes. |
| `check_connection_integrity` | Re-read every byte against the hub's digests. Synchronous; answers `connection_id`, `files_checked` and `bytes_read`, the result the REST background job records. |
| `test_inference_connection` | Ask an http connection's endpoint what it answers, and record it. Synchronous. |
| `update_inference_connection` | Edit one. The type cannot change, and neither can the model once the connection is set up. Answers the connection as the listing would, its latest `download` and `integrity_check` included. |

The tools that make a workspace auto-label-ready without a browser — the SDK-first half of the
Models page (#421). Connections are workspace infrastructure, so nothing here takes a
project, and the group sits after the cycle rather than in it. There is no `get`: a workspace
holds a handful of connections and the listing carries the whole document.
`test_inference_connection` asks an http connection's endpoint what it answers and records what
came back — the capability the endpoint declared becomes the connection's `capabilities`, and the
driver that asked becomes its `provider_id`; see [Asking an endpoint what it
answers](inference.md#asking-an-endpoint-what-it-answers). A local connection has no endpoint to
ask and is refused with `INFERENCE_CONNECTION_NOT_TESTABLE`.

### Settings

| | |
| --- | --- |
| `get_workspace_settings` | The version, the MLflow tracking status and the job executor's values. Read-only, no secrets. |

The same document as `GET /settings` and `visionset settings --json`, describing the MCP server's
own process. See [experiment tracking](tracking.md#reading-the-status).

### Creating the workspace

| Tool | What it does |
| --- | --- |
| `init_workspace` | Create the workspace this server is pointed at, when it has none. Takes an optional `name`, no path. A directory that holds anything is refused with `WORKSPACE_NOT_EMPTY`, and a workspace that exists with `WORKSPACE_ALREADY_EXISTS`. The other tools work on the next call. |

### Workspace backups

| | |
| --- | --- |
| `backup_workspace` | Write a verifiable backup of this workspace to an absolute directory outside it that does not exist or is empty. Safe while a server runs on the workspace. |
| `verify_workspace` | Re-hash a backup against its manifest, or check a workspace's blobs and database. Read-only; reports damage rather than refusing. |
| `restore_workspace` | Restore a backup into a fresh directory. `WRITES`, not destructive: it never writes into a directory that holds anything, so it cannot overwrite the live workspace. |

None of the three opens the workspace, so none migrates it. Every path must be absolute, because
a relative one would resolve against wherever the client started this server. The format, and what
is left out of a backup, are in [workspaces.md](workspaces.md#backup-verify-and-restore).

### Offered only with `--allow-destructive`

| | |
| --- | --- |
| `delete_batch` | **Destructive.** Removes a batch, its jobs and the per-asset progress on them, and **permanently deletes its assets with their annotations**. An asset another batch or the dataset holds, or a release names, is kept. Called without `confirm: true`, the refusal states how many assets and annotations would go and how many assets stay; the answer carries the batch as it was in `deleted`, and `assets_deleted`, `assets_kept` and `annotations_deleted` as they turned out. A `completed` batch is refused whatever `confirm` says. |
| `delete_project` | **Destructive.** Removes the project, its dataset, its batches, its jobs and its annotations. Requires `confirm: true` as well - the parameter is unchanged; what changed is that the tool is not in the listing unless somebody started the server for it. |
| `delete_inference_connection` | **Destructive.** Removes a model connection's configuration and nothing else: annotations keep their model provenance (identity is copied at write time), and cached weights stay on disk. Requires `confirm: true`. |
| `delete_preprocessing_recipe` | **Destructive.** Removes a pre-processing recipe and nothing else: every export that used it kept its own copy of the spec. Requires `confirm: true`. |
| `delete_curation_view` | **Destructive.** Removes a saved curation view, its revisions and their review statuses, and nothing a view names. Requires `confirm: true`. |

## `get_asset_image`, and the coordinate frame

This is the tool that makes an agent an annotator rather than an operator. Everything else moves
rows around; without this one a model can drive the whole workflow and never see what it is
labelling, and `add_annotations` with `provenance: "model"` means nothing unless the model looked.

It returns the image **and four numbers**, because they are not the same frame:

```json
{ "asset_id": "…", "width": 4032, "height": 3024, "format": "jpeg",
  "image_width": 256, "image_height": 192, "resolution": "thumbnail", "scale": 15.75,
  "scale_x": 15.75, "scale_y": 15.75 }
```

- `width` / `height` are the **asset's own size**, and that is the coordinate system every
  annotation uses. Geometry is never normalized, at any surface.
- `image_width` / `image_height` are what was actually sent. The default is the cached preview,
  capped at 256 on its long edge, because the bytes travel base64-encoded inside a single
  JSON-RPC message and an original would cost an agent its context window.
  The same measurements also come back as a text block beside the image, so a client that forwards
  only `content` to the model still sees `scale`.
- `scale_x` / `scale_y` are the factors between them, each computed from the encoded size on its
  own axis. **Convert a coordinate measured on the returned image as `native_x = x * scale_x` and
  `native_y = y * scale_y` before writing it.** The two differ because the preview's width and
  height are rounded to whole pixels independently: a 1000x333 asset previewed at 256x85 has
  `scale_x` 3.90625 and `scale_y` 3.91765, and using the x factor for y puts the bottom edge at
  332.03 instead of 333. The same rule is sent as a sentence in the text block beside the image.
- `scale` is kept for compatibility and equals `scale_x`. It is not valid for y.

That last line is the whole reason four numbers travel instead of two. An agent that measures a
box on a 256-pixel preview and submits it unscaled produces annotations that are individually
plausible and uniformly wrong - wrong in a way nothing downstream can detect, because every
number is in range and every shape is well formed.

`full: true` returns the original bytes at the asset's own size, where both factors are 1.

An asset whose preview has never been rendered - or whose cached preview has gone from the blob
store - is refused, and the refusal names `backfill_thumbnails`, which renders it again from the
original. A relative `path` given to `ingest` is read against the server's working directory and
reported back as an absolute one. An asset with no recorded image format has no honest media type, so its
measurements come back with an explanation rather than pixels.

A point-cloud asset's preview is its scan seen from above (see
[media.md](media.md#point-cloud-scans)); `width`, `height`, `scale`, `scale_x` and `scale_y` are null, because a scan
has no pixel frame to write in. `full: true` is refused for one with `UNSUPPORTED_MEDIA`.

## How a tool refuses

There are **two** failure shapes, and telling them apart is deliberate.

A **malformed request** - an argument the schema refuses before the tool body runs - comes back
as an MCP error carrying the validating library's own message, which names the offending field
(`classes.0.name`, `annotations.2.geometry`). This is the API's 422, and it is a bug in the call.

A **domain refusal** is an ordinary successful call whose payload is the error envelope:

```json
{ "error": { "message": "…", "retry_with": "allow_destructive", "hint": null, "index": null,
             "code": "DESTRUCTIVE_SCHEMA_CHANGE", "detail": { "classes": ["car"] } } }
```

- `message` is the kernel's own sentence. It is written to be read, and an agent reads.
- `retry_with` names the parameter that turns this exact call into a successful one, or is
  `null` when nothing does. **This is what to branch on.** `DESTRUCTIVE_SCHEMA_CHANGE` is
  retryable with `allow_destructive` and `SCHEMA_CHANGE_WOULD_ORPHAN` is not; over HTTP those are
  both 409, and a client branching on the status would retry the second one forever.
- `hint` is a next step this surface can suggest where the kernel's sentence names a remedy an
  agent cannot reach.
- `index` names which item of a list you sent is at fault, for the three annotation writes. They
  are all-or-nothing, so nothing landed and there is no partial result to count from - the
  position is the only thing identifying it.
- `code` and `detail` are exactly what the REST API answers for the same refusal - the stable code
  and the structure it carries (`detail.blockers` on `SCHEMA_CHANGE_WOULD_ORPHAN`,
  `detail.compatibility` on `LOSSY_EXPORT_NOT_CONSENTED`, …). `detail` is `null` when there is
  none. Both come from one kernel table, so the two surfaces cannot disagree.
  A refusal this surface makes itself - a malformed id, a path that is not a directory, giving both
  or neither of `target` and `format` - carries `VALIDATION_ERROR`, the code REST uses for an
  argument the caller got wrong, so `code` is never `null`.

**A connection says how to start before any call.** `initialize` returns `instructions` - the order
of the workflow, the error envelope and the coordinate trap, in a few lines - and the server
advertises resources an agent reads on demand: `visionset://workflow`, the walk-through, and four
references that hold the long prose behind the largest tools so their descriptions stay under 1500
characters - `visionset://pre-labeling` (`get_pre_label_plan`, `pre_label_batch`, `pre_label_job`,
`pre_label_project`, `propose_annotations`, `accept_proposals`), `visionset://export` (`check_export`, `export_release`),
`visionset://schema-changes` (`preview_schema_change`, `compare_schema_versions`) and
`visionset://annotation-geometry` (`add_annotations`, `update_annotations`: the shapes, and a
polyline's per-vertex `visibility`, which an update clears unless it is resent). Each description
ends with a `Details:` pointer to the one it relies on, and a test asserts every `visionset://` URI a
description mentions is served.

**Reporting a problem.** `visionset://reporting` is the [reporting policy](reporting.md), and the
instructions point at it: when an agent meets a reproducible VisionSet defect or a material
workflow gap, it may offer the person a voluntary issue, drafted and sanitized, submitted with the
person's own GitHub CLI only after they approve the exact text, or handed over with the issue-form
link. The server only serves the text; it has no tool that reaches GitHub. With the agent plugin,
the `report` skill does the same through a helper that redacts the draft and refuses changed text,
as [a report is published by the person](architecture/decisions/a-report-is-published-by-the-person.md)
describes.
`serverInfo.version` is the installed version and every tool has a `title`. A refusal that has a
next step says so in `hint`: `JOB_NOT_COMPLETE`, `BATCH_NOT_COMPLETE`, `EMPTY_RELEASE`,
`SCHEMA_NOT_FOUND` and `MODEL_NOT_FOUND`. A kernel sentence that names a REST action names this
surface's tool instead: `INFERENCE_CONNECTION_NOT_SET_UP` says to call
`download_connection_weights` or `test_inference_connection` where REST and the CLI say
`download_weights` or `test_endpoint`.

**Every tool declares what it answers.** Each `outputSchema` is the tool's own result shape
**or** the envelope above, as two `anyOf` alternatives, so a client validating
`structuredContent` accepts a refusal and can still tell it from a result: a result never has a
top-level `error` key. Both shapes are closed at the top level (`additionalProperties: false`; free-form maps such as `attributes` and `detail` stay open), and the server
validates every answer against them before sending it. `get_asset_image` declares its
measurements the same way; its image travels as content beside them.

**An argument a tool does not declare is refused, not dropped.** Every tool's `inputSchema` says
`additionalProperties: false`, and a misspelled name (`job` for `job_id`) fails the call with the
SDK's own argument error - `isError: true`, naming the field, the same answer a missing or
mistyped argument gets - rather than answering a filter the caller believed was applied.

**Anything else a tool body raises arrives in the same envelope**, never as a bare protocol error.
An annotation the write tools build from your arguments and that the domain refuses is
`VALIDATION_ERROR`, with the model's own messages (`provenance='model' requires model_ref`) and
nothing written or started. Every other failure - including a model the server built itself
failing to validate - is `INTERNAL_ERROR`: a filesystem refusal says why and names only the last
component of the path (`Permission denied: out`), and anything else says only which kind of
exception stopped the call.
Neither repeats the exception's own text, which can carry a secret or describe this machine's
disk. An `INTERNAL_ERROR` carries `detail.incident_id`, and the server logs the traceback to its
stderr under that id.

### The three gate words

Never merged into one, because they guard different things:

| | guards | on |
| --- | --- | --- |
| `confirm` | destroying data | `delete_project`, `delete_batch`, `delete_inference_connection`, `delete_preprocessing_recipe`, `delete_curation_view` |
| `allow_destructive` | narrowing a contract | `create_schema_version`, `publish_schema_draft` |
| `allow_lossy` | emitting an incomplete copy of something that stays intact | `export_release` |

`allow_non_empty` on `export_release` has the same retry shape - `retry_with` names it on
`EXPORT_DESTINATION_NOT_EMPTY` - and guards something narrower: writing a second export into a
directory that already holds files.

`confirm` is the one of the three that an agent will clear by itself - see
[above](#destructive-tools-are-not-offered-unless-you-ask) - which is why the tool that takes it
is not advertised by default. The other two guard *narrowing a contract* and *emitting an
incomplete copy*, neither of which destroys anything: the release stays intact, the earlier schema
version stays readable, and both refusals are recoverable by resubmitting. They stay advertised.

`delete_annotations` takes **none** of them. Removing a label is the annotator edit loop, and the
guard is that a batch which is no longer `in_annotation` refuses every write. See
[destructive operations](surfaces.md#destructive-operations).

## Stated limits

**Ingest, export, weight downloads, integrity checks, image measurement, analytics refreshes and pre-labeling are synchronous.** A
stdio server has no background worker: something has to do the decode, and an agent driving a
"resume" loop would block for exactly as long as doing the work in the first place. A large
directory makes `ingest` a long call, a large model makes `download_connection_weights` one, and a
job of untouched assets makes `pre_label_job` one — minutes, with nothing to poll from here.
`pre_label_batch` runs that once per open job of a batch and `pre_label_project` once per open
job of every batch it selects, so the wait is that many jobs' worth of minutes. On a CPU a local model can take about a minute and a half per image — a 14-image batch measured ~22 minutes.

**The long calls report progress, and stay calls.** When the client's request carries a
`progressToken`, `pre_label_batch`, `pre_label_project` and `pre_label_job` send a
`notifications/progress` as assets are considered - one rising count across every job of the run,
with the total once it is exact - and `download_connection_weights` sends one in bytes, with the
total when it can be read - the bytes this call transfers, so a set-up the shared cache already
satisfies reports `0` of `0` rather than the model's size; at most about one a second, and always the last. A client that
resets its request timeout on progress (the TypeScript SDK's `resetTimeoutOnProgress`, for one)
keeps waiting for as long as the run advances. A client that sends no token, or ignores progress,
gets the same answer and no notifications, and must still raise its request timeout for the whole
run - or queue the run through the REST API (`POST` pre-label answers `202`) where a job can be
polled. A notification that cannot be delivered never fails the call.

A cut-off download changed nothing (the connection is only marked ready once every file is here) and the
retry resumes the cache rather than starting over; a cut-off pre-labeling call has written only
the assets it fully entered, one commit per asset, so calling it again resumes with whatever is
still untouched - plus, where `replace_model_labels` is set, the frames still `pre_labeled`.
A pre-labeling call cancelled by its client stops at its next asset boundary, starts no further
job, reports `stopped_early: true` on the item it stopped, and its run reads `cancelled` in
`get_job`; `cancel_pre_label` stops a run another call or
another surface started the same way ([batches.md](batches.md#pre-labeling)).

**`compare_vectors` is synchronous too.** It sends no progress and does not stop when the call is
cancelled, and it keeps its comparison only at the end. 10,000 vectors took
about 2.5 seconds with numpy [on one machine](performance.md#vector-comparison), and are estimated,
not measured, at 16 minutes without it. To poll or cancel a run, start it over REST
(`POST /analytics/vector-comparison-jobs`).

**Pre-labeling is one live run per job, and the fan-outs return a report.** The whole selection is
checked before any job runs. A job that already has a live run asked the same way is not run twice:
the call waits for that run and reports the item `joined`, with its `run_id`; one asked differently
is refused `PRE_LABEL_RUN_CONFLICT` and the run is left alone
([the rule](architecture/backend/jobs.md#one-live-pre-label-run-per-job)).
`pre_label_batch` and `pre_label_project` answer with a report even when a job fails part way:
`items` each carry `status` (`completed`, `joined`, `failed`, `cancelled`, `skipped`), `joined`,
`run_id` and, for a failure, `error` with `code` and `message`; `counts` tallies the statuses,
`stopped` is true when the call itself was cancelled, and `failed` names the first failure. A
failure stops the launch and the later jobs read `skipped`; earlier jobs keep their labels, so the
report is not atomic, and calling again resumes. `pre_label_job` has one job, so its failure is an
ordinary error. REST answers the same launch `202` with one row per job.

`pre_label_batch`, `pre_label_project`, `pre_label_job` and `propose_annotations` take `class_minimum_confidence`, a class-name-to-floor object that replaces `minimum_confidence` for those classes; a floor is a cut on an uncalibrated score, not a probability, and accepts nothing ([by class](batches.md#confidence-floors-by-class)).

`pre_label_job` reports unmappable model labels as `regions_discarded`, mapped regions
without overlap with a measured asset as `regions_out_of_bounds`, the model labels a replacing
run superseded as `annotations_replaced`, the frames it passed over (`pre_labeled` ones, and bare ones on any run) because
another batch confirmed their labels or they are in the dataset as `assets_protected`, and the prompt it ran under as `plan` —
`asked_classes` beside `excluded_classes` and `produces`, and `statistics.classes`, the annotations the run
committed per class with geometry counts and the model's own, uncalibrated confidence (`known`,
`unknown`, `minimum`, `maximum`, `mean`; absent for a run recorded before statistics), so a run that labeled nothing says
which classes it never asked about, and what shapes it was answering in, rather than leaving
that to a second call. **The job is the unit, so the fan-outs report per job**: `pre_label_batch`
answers `items`, one entry in exactly that shape per open job with its own `job_id` and `plan`,
and `pre_label_project` the same with `batch_id` and `batch_name` beside them; a finished job is
passed over, and `annotations_written` at the top level is the total across the items. Naming one
job with `pre_label_job` is instead a decision to run that job, so a `completed` one is refused
rather than passed over. `get_pre_label_plan` takes the same connection and answers the same
thing before the wait — it stays batch-scoped, since the prompt comes from the batch's pin and is
the same for every job of it. It also answers for a `draft` or `approved` batch, so an agent can
check a draft before `approve_batch`; a draft's plan has `schema_pinned` false and uses the active
schema version, so it is provisional (see [batches.md](batches.md#pre-labeling)). All four tools take an optional `geometries`: omitted, a run writes
every shape the model produces, which is what every call did before the parameter existed;
named, it writes only those, a region in any other shape counts as discarded, and `produces` in
the plan is the selection. A shape the model does not produce is refused before anything runs.
All four also take an optional `task` and `prompt`: `task` picks one of the model's offered tasks
and `prompt` how the schema is asked - `text_detect` as words, `class_list` from the model's
closed class list, `unprompted` not at all. The plan names both as `prompt` and `tasks`, with
`class_geometries` for the shapes each asked class is written in, and a task or prompt the model
does not offer is refused (`UNSUPPORTED_TASK`, `UNSUPPORTED_PROMPT`) before any model loads.

`propose_annotations` is the same plan over one asset, and stores nothing: it returns `origin`
and `proposals`, each with the class, the model's own `label`, `confidence` and a geometry in the
asset's native pixel frame. `accept_proposals` takes `origin` and the chosen proposals back
unchanged and writes them in one unit of work - `intent: unreviewed` (the default) enters an
untouched asset at `pre_labeled`, `reviewed` is a person's acceptance and lands `annotated`. A
stored label is never replaced, an edited proposal, or an `origin` that does not parse (an unknown prompt or task), is `PROPOSAL_MISMATCH` - on REST and the CLI too; `VALIDATION_ERROR` is only for an argument whose shape the tool's schema refuses, such as a missing field or a malformed id, before the domain sees it. One made against
pixels, a pin or a model revision that has since changed is `PROPOSAL_STALE`, and accepting twice
stores once (`already_accepted`) while the label is stored. Like the other writes it starts a
pending job and reports `job_started`. An agent sets `reviewed` only when the person explicitly
accepted the proposals. To change a proposal before keeping it, write it with `add_annotations`.
`already_labeled` lists the ids of proposals that restate a label already on the asset: leave them
out unless the person wants them, because an accepted one is stored as a second label.
The other edges are in [proposing before writing](batches.md#proposing-before-writing).

There is therefore no ingest polling, and no `resume_ingest`. If a call is cut off part way, call
`ingest` again - registration is idempotent on the directory, content addressing means the
re-run creates no asset it created before, and a run that finds nothing new creates no batch
(`batch_id` is null) unless `batch_name` asks for one. That is the same argument that gave the CLI no
`--resume`.

`group_label` declares the call one capture group - a clip, a scene, a session - and every asset
it creates carries it, so a release split with `group_by: "group_label"` keeps them in one fold.
An asset the project already held keeps the label it arrived with, and `kept_other_label` counts
those. Ingest each group in its own call; a label cannot be changed afterwards. See
[sources.md](sources.md#declaring-a-capture-group).

**Paths are local.** `ingest`, `inspect_import`, `import_dataset` and `export_release` take paths on the machine the server runs on.
The API's upload staging exists because HTTP has bytes where the kernel has paths; an agent runs
beside the workspace and has the filesystem.

**One workspace per server.** Select the workspace at startup. The server opens and closes it
for each tool call, so neither the workspace root nor API credentials belong in tool arguments.

**A discriminated union's `type` is required.** It is read out of the object to pick the variant
(`{"type": "bbox", …}`), and the published input schema marks it required on every variant, the
geometry and the pre-processing steps alike. The domain models give the tag a default, so the
server corrects the schema it derives from them rather than publishing it as optional.

**Only the geometries a class can use are offered.** Every input schema here lists
`bbox`, `obb`, `polygon`, `polyline`, `mask`, `keypoints`, `polyline_3d`, `cuboid_3d` and
`classification_tag`, and a
reserved value that is sent anyway is refused by the kernel exactly as before
(`UNSUPPORTED_GEOMETRY` when a version is published). The REST API keeps the full enum, because
the browser groups and disables the reserved members rather than hiding them.

## What is not here, and why

The tool listing covers the dataset workflow from creating a project through exporting a
release. Several API operations are grouped into one tool. Others remain available through
the surfaces listed below.

**Folded into a parent**, because the parent already reads it and a second tool is a second round
trip: `get_project_dataset`, `get_dataset`, `list_schema_versions`, `get_source`,
`list_batch_jobs`, `get_job_progress`, `get_release`.

**Folded into `ingest`**: `register_image_source`, `start_ingest`. Registering a directory of
point-cloud scans, `POST /projects/{id}/sources/point-clouds` over REST, is `ingest` with a
`frame`. `register_video_source` was never a separate tool: a clip is ingested by `ingest` given a video path, which the server decodes with the optional system video decoder ([ingest.md](ingest.md)).

**Dropped, no poll to make**: `get_ingest_job`, `list_ingest_jobs`, `resume_ingest` - see the
synchronous limit above.

**Points are thinned to 20000**: `get_asset_points` is `GET /projects/{id}/assets/{asset_id}/points`
as JSON rows rather than a binary buffer, so it returns at most 20000 points (1000 to 20000, default
5000), every Nth finite point in file order, with `total_points`, `returned_points` and `stride`
saying how much was left out. The points are in the scan's own frame, with no calibration applied.

**Release membership is paged**: the whole frozen manifest (with its annotations, sources and schema)
and the three unbounded fold lists are not offered. `list_release_assets` pages the same membership (100 a page, at most 1000), optionally
narrowed to one fold, and `list_asset_releases` names the releases that froze one asset.

**Dropped, no agent caller**: `list_dataset_assets` (the annotation loop iterates batches, not the
trunk), `remove_dataset_asset` (what a dataset should contain is a person's judgement, not a step
in producing one, so editing the trunk's membership is not an agent workflow; it is not offered
under `--allow-destructive` either, because it destroys nothing and so is not gated, only left out).
`get_release_manifest` and `get_release_assignment` are replaced by the paged
`list_release_assets` above; `verify_release` answers "is it intact" and `export_release`
writes the contents somewhere usable.

**Never offered**: anything to do with tokens. Workspace creation is offered only as
`init_workspace`, which takes no path and creates the workspace this server resolved when it is
missing or empty; every other tool assumes that workspace exists.

Four of the tools were not among the fifty candidates and are offered all the same: `ingest` (one tool
standing for three candidates), `preview_schema_change`, `list_blocking_assets` (the listing behind
the preview's `blockers`) and `backfill_thumbnails` - the last
because it is the remedy `get_asset_image` names, and a refusal naming an unreachable remedy is
worse than no refusal. `backfill_thumbnails` is `POST /projects/{id}/thumbnail-backfill-jobs` over REST, a background job.

### Reachable over REST, not here

| REST | What it does |
| --- | --- |
| `PUT /jobs/{id}/assignee` | Sets the informational assignee of a job. |
| `GET /projects/{id}/assets/{asset_id}/depth/data` | An asset's depth map as VSDEPTH1 bytes. `get_depth` returns its descriptor; the CLI writes the bytes with `depth export`. |
| `GET /projects/{id}/stats` | Project-wide counts, overall and per class. `dataset_stats` counts the trunk, which is not the same set. |
| `GET /datasets/{id}/assets/{asset_id}/annotations` | An asset's annotations on the dataset trunk. `list_asset_annotations` reads them through a job. |
| `POST /projects/{id}/preprocessing-preview` | Renders one asset through a recipe spec. The CLI renders it with `recipe preview`. |
| `POST /inference/suggest` | Model-suggested bounds for the annotator. Not offered. |
| `POST /inference/detect` | Every instance of one class, proposed for the annotator to choose from. Not offered. |
| `POST /jobs/{job_id}/start` | Takes a pending job; see [below](#actions-with-no-matching-tool). |
| `GET /background-jobs`, `/background-jobs/{id}`, `/background-jobs/{id}/artifact`, `POST /background-jobs/{id}/cancel` | Long-running work the browser follows. Not offered, except that `cancel_pre_label` cancels a job's pre-labeling run and `get_job` reads it, and `get_sequence_run` reads a sequence propose or refresh run. **A sequence propose run is not cancelled by a tool**: cancelling the `propose_sequence` or `refresh_sequence_proposals` request stops the run it recorded; one started elsewhere is cancelled with CLI `sequence cancel` or over REST. |
| `POST /projects/{id}/video-imports`, `/video-imports/{id}/frames`, `/video-imports/{id}/commit`, `GET` and `DELETE /video-imports/{id}` | Browser-side video import; see the dropped `register_video_source` above. |
| `POST /projects/{id}/video-ingests` | Uploads a clip for the server to decode. Not offered: MCP reaches the same decoder through `ingest` with a video path on this machine. |
| `GET /home` | The landing-page summary for the UI. Not offered. |
| `POST /jobs/{job_id}/pre-label/abandon` | Abandons a running pre-labeling run whose owner cannot be shown alive. Operator-only, never offered here: an agent-supplied flag is not a person's consent. When `get_job`'s `pre_label_run.owner_liveness` reads `unknown` or `gone`, ask the operator, who runs `visionset job abandon-pre-label`. |

### Reachable here, not over REST

`get_project`'s `progress`, the project's assets counted by state across every batch, is `GET /projects/{id}/progress` over REST, in the same shape.

Some operations are machine-local by design and have no REST route that takes a path, because REST
has no filesystem to point at: `ingest` and `import_dataset` read a directory on this machine and `export_release`
writes into one. REST reaches the same kernel work through uploaded sources
(`POST /projects/{id}/sources/images` or `/sources/point-clouds`, then an ingest job) and a release export job whose archive
is downloaded. `backfill_thumbnails` takes only a project, so REST has it as a
background job, `POST /projects/{id}/thumbnail-backfill-jobs`. `init` and `token` are CLI-only, as stated above.
`backup_workspace`, `verify_workspace` and `restore_workspace` have no REST route at all: a backup
is a host-level operation on directories of this machine.
`replay_export_report` has none either, and neither has the CLI's `recipe replay`: both read an
export report from a path on this machine. REST hands the report back inside the export's archive
and has no route that reads one.

### Per-surface names and shapes

The three surfaces share their JSON shapes except where listed. Parameter names are chosen per
surface and are not renamed to match.

| | REST | MCP | CLI |
| --- | --- | --- | --- |
| `create_project` result | the project | `{project, dataset}` | the project |
| Pending-asset count | `n` | `count` | `--count` / `-n` |
| Pending-asset count when omitted | 10 | 10 | 10 |
| Batch assets filtered by job | `job` | `job_id` | `batch assets --job` |
| Pre-label plan connection | `connection_id` | `connection` | `inference plan BATCH_ID CONNECTION` (positional) |

**`name` and `label_class` are one rule, not two spellings.** A class carries its own name as
`name`, like every other named thing; any other object that *refers* to a class by that name
calls the field `label_class` - an annotation, a class count, a schema change, a compatibility
row. All three surfaces follow it, and neither is renamed: both are spelled the same way in stored
schemas and annotations, so a rename would break every client and every stored document at once.

### Actions with no matching tool

`allowed_actions` is declared by the kernel, and REST, the CLI and the kernel return it whole. The
MCP layer trims what it has no tool for, so an agent is never told to do something it cannot call:

- A job never lists `start`: there is no `start_job`, though REST has `POST /jobs/{job_id}/start`. A
  job moves to `in_progress` on the first write that touches it; `pre_label` is offered as
  `pre_label_job`.
- A batch lists `delete` only when `delete_batch` is registered, which takes `--allow-destructive`
  (`VISIONSET_MCP_ALLOW_DESTRUCTIVE=1`) alone.

Every other `BatchAction` has a tool; `tests/architecture/test_capability_reachability.py` checks
that for REST, the CLI and MCP, and pins `start` as the one job action with no tool.

## For contributors

Tool modules live in `src/visionset/mcp/`, one per noun, beside three private ones: `_errors.py`
(the envelope and `guarded`), `_workspace.py` (`opened_workspace()`) and `_resolve.py` (the
project and connection parameter types, and `identifier`'s malformed-id refusal; name-or-id
resolution is the kernel's `resolve`).

A new tool is a plain function in the module for its noun plus one row in `main.py`'s `TOOLS`
table. Registration lives there rather than at the definition site - a decorator in `projects.py`
would make that module import `main.py`, which imports it - and it is also where `guarded`,
`inspect.cleandoc` and the read/write annotations are applied, so none of the three can be
forgotten.

**Take domain models as parameters.** `list[LabelClass]`, `Geometry`, `SplitRecipe` and
`AssetProgress` all go straight into signatures: their docstrings become `$defs` on the tool's
input schema, which is the best guidance an agent gets, and their own validators refuse malformed
input without anything being restated. The exception is a model with a field the service
overwrites - `Annotation.schema_version` - where a required input whose value is discarded would
be a lie, so `wire/inputs.py` defines the two input models that omit it, shared with the CLI.

**Publish through `visionset.wire`**, never `model_dump()`. The projections there are shared with
the CLI and gated key-for-key against the REST wire models by
`tests/cli/test_json_contract.py`, so one concept has one shape across all three surfaces.

**Mirror every domain bound in the parameter.** A kernel call that raises outside the
`VisionSetError` tree - a bare `ValueError` from a non-positive rate, a `FileNotFoundError` from a
missing path - still reaches `guarded`, but only as `INTERNAL_ERROR` with a generic sentence,
because MCPServer itself would ship nothing but `Error executing tool <name>`. Where the failure is
foreseeable, bound the parameter (`ge=1`) or refuse in the body with `_errors.refused`, so the
agent reads the real reason. A domain model a body builds from its arguments goes inside
`_errors.from_arguments()`, which is what makes its `ValidationError` the caller's
`VALIDATION_ERROR`; outside it, the same error is internal.

Tests are in `tests/mcp/`, and every one drives the **real protocol** through
`create_connected_server_and_client_session` rather than calling the Python function. `_flow.py`
bridges the async client with `anyio.run`, so every test is plain synchronous pytest with no
marker and no plugin, and it builds each rung by calling tools rather than by reaching past them
into the SDK.

Module basenames must be unique across the whole suite - there is no `__init__.py` anywhere, so
`tests/mcp/test_batches.py` beside `tests/server/test_batches.py` would be a collection error
rather than two modules. Hence `test_<noun>_tools.py`.

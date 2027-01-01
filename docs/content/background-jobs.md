# Background jobs

The server queues long-running operations in the workspace database and runs them in
worker processes. Use `/background-jobs` to list runs, check progress, cancel work, or
download an export artifact. [Annotation jobs](jobs.md) describe the workflow for labeling
a slice of a batch.

## The shape

```
FastAPI process                              worker process (spawn)
 ├─ routes ── enqueue ──> job table           ├─ imports the handler by name
 │                          ▲   │             ├─ opens the workspace (once)
 └─ dispatcher thread ──────┘   │             └─ runs it, reporting progress
      claim ──> submit ─────────┼───────────────────────> execute
      settle <── future ────────┘
```

One thread claims, one pool runs. Claiming is a SQLite statement measured in
microseconds; running is a decode pass over five thousand files or an exporter
walking a manifest. `server/runner.py` used to do the second in a thread, which
is why this exists: CPU-bound work in the API process competes with request
handling for one GIL.

## What is queued today

| Type | Handler | Launched by |
| --- | --- | --- |
| `ingest.resume` | `visionset/jobs/ingest.py` | `POST /sources/{id}/ingest-jobs`, `POST /ingest-jobs/{id}/resume` |
| `export.release` | `visionset/jobs/export.py` | `POST /releases/{id}/export`; CLI `export` and MCP `export_release` write the same row inline |
| `video.ingest` | `visionset/jobs/video_ingest.py` | `POST /projects/{id}/video-ingests` |
| `inference.download_weights` | `visionset/jobs/weights.py` | `POST /inference/connections/{id}/download` |
| `inference.check_integrity` | `visionset/jobs/integrity.py` | `POST /inference/connections/{id}/check-integrity` |
| `assets.backfill_thumbnails` | `visionset/jobs/thumbnails.py` | `POST /projects/{id}/thumbnail-backfill-jobs` |
| `analytics.measure_images` | `visionset/jobs/image_measurement.py` | `POST /datasets/{id}/image-measurement-jobs`; the CLI and MCP measure inline without a row; a cancelled or killed run keeps [what it measured](quality.md#keeping-measurements) |
| `annotation.pre_label` | `visionset/jobs/prelabel.py` | `POST /jobs/{id}/pre-label`, `POST /batches/{id}/pre-label`, `POST /projects/{id}/batches/pre-label` (one row per job) |
| `analytics.compare_vectors` | `visionset/jobs/vector_comparison.py` | `POST /analytics/vector-comparison-jobs`; the CLI and MCP compare inline without a row; a cancelled or killed run keeps nothing, and running again gives [the same comparison](analytics.md#comparing-a-large-scopes-vectors) |
| `analytics.refresh_answers` | `visionset/jobs/analytics_refresh.py` | `POST /datasets/{id}/analytics-refresh-jobs`, and `POST /batches/{id}/promote` queues one when it added assets; the CLI and MCP refresh inline without a row, and promoting there queues nothing; a queued one answers for later requests about the same dataset; a cancelled or killed run keeps nothing, and queries go on giving [the same answers](architecture/backend/analytics.md#stored-answers) |
| `annotation.track_proposal` | `visionset/jobs/track_proposal.py` | `POST /jobs/{id}/track-proposals`; MCP `propose_tracks` writes the same row inline |
| `annotation.sequence_proposal` | `visionset/jobs/sequence_proposal.py` | `POST /jobs/{id}/sequence-proposals`; CLI `sequence propose` and MCP `propose_sequence` write the same row inline; a cancelled run keeps the answered frames' proposals |
| `annotation.sequence_refresh` | `visionset/jobs/sequence_refresh.py` | `POST /jobs/{id}/sequence-proposals/refresh`; CLI `sequence refresh` and MCP `refresh_sequence_proposals` write the same row inline; it reruns only the frames a keyframe correction affects and writes nothing to the dataset |

Several operations can report progress for minutes. A weight download may be
gigabytes, an integrity check reads every byte of them, and pre-labeling is one
forward pass per untouched asset - or, where its payload carries
`replace_model_labels`, per pre-labeled one as well - so all three report for
minutes rather than seconds. `processed` and `total` are counted in **assets** for
pre-labeling, where the other two count bytes and files. None of the CLI
equivalents queues: `visionset inference download`, `visionset inference
check-integrity`, `visionset job pre-label`, `visionset batch pre-label`, and
`visionset project pre-label` run their shared bodies inline because a terminal has
no worker. The MCP pre-label tools run inline too. An inline pre-label run is still
a row: it is written `running` and its `worker` names its process as
`inline:<machine>:<pid>:<start ticks>`, so it takes part in the one-live-run rule below
and a crash leaves a row that says whose it was. MCP `propose_tracks` and CLI `track propose` record their tracking run the
same way, so `get_track_proposals`, `track proposals` and `GET /jobs/{id}/track-proposals/{run_id}` read its
proposals after the call; a row whose process ended without settling it is reported as never
going to propose anything.
CLI `sequence propose` and MCP `propose_sequence` record their sequence propose run the same
way, after every refusal made before the run; `sequence show`, `get_sequence_run` and
`GET /jobs/{id}/sequence-proposals/{run_id}` read it, and a cancel request on the row, from
`sequence cancel` or `POST /background-jobs/{id}/cancel`, stops it at its next frame.
CLI `sequence refresh` and MCP `refresh_sequence_proposals` record a refresh run the same way,
and the same reads and cancels reach it.

### Inline exports

CLI `export` and MCP `export_release` record each export as one `export.release` row, so a
[recipe's `used_by`](preprocessing.md#which-exports-ran-a-recipe) counts them as it counts a
queued one. The row is written `running`, naming the process in `worker` and not idempotent,
when the export first reads a file; every refusal made before that (an unknown release, format,
target or recipe, a destination that is refused or not empty, consent, the budget, an unreadable
image) leaves no row. It settles `succeeded` with the export's outcome, `failed` with the
error's code, or `cancelled` by an interrupt, and a process that dies leaves it `running` for
the same sweeps that settle any dead inline row. An inline row has no `archive` in its result,
because nothing was zipped into the workspace: `background-job download` and the artifact route
answer that it produced no downloadable artifact. A queued export is recorded by its handler
alone, so one execution is one row.

**A pre-labeling row is keyed by the annotation job it is over**, `annotation_job_id`
in its payload beside the `batch_id` that leads to the pinned schema. A batch is
partitioned into jobs and a run reaches one job's assets, so the batch launches are
a fan-out: `POST /batches/{id}/pre-label` queues one row per open job of the batch,
`POST /projects/{id}/batches/pre-label` one per open job of every selected batch,
and each row is polled and cancelled on its own.

**One live pre-label run per annotation job, whoever launched it.** Migration 35 adds a partial
unique index, `uq_job_live_pre_label`, over the job in the payload of every `queued` or `running`
`annotation.pre_label` row, so the insert itself is the test and the REST launch, the CLI and MCP
cannot both win it, even from separate processes sharing one workspace file. The loser reads the
live run: asked the same way (same connection, resolved floor, task, prompt, geometries, label
policy and `replace_model_labels`), it **joins** it; asked any other way it is refused
`PRE_LABEL_RUN_CONFLICT` (409) naming what differs, and nothing is written. The refusal comes
before any row of a fan-out, so a conflict on one job refuses the whole launch. The scope is one
workspace on one machine; nothing here claims more.

Joining differs by caller:

- **REST** answers the live row, `joined: true` on the item, still `202`, and the browser polls it.
- **CLI and MCP** (inline) wait for the live row to settle, honouring their own interrupt without
  cancelling the other caller's run, and report the job `joined`. A live row still `queued` is
  claimed and run by the inline caller, which may have no dispatcher to wait for.

```mermaid
flowchart TD
    Ask["a pre-label launch: REST, CLI or MCP"] --> Pre["shared preflight over the whole selection<br/>connection, offers, batches, jobs, pinned schemas,<br/>live runs asked differently"]
    Pre -->|"any refusal"| Refused["nothing written, no provider built"]
    Pre --> Per["per job: insert under uq_job_live_pre_label"]
    Per -->|"inserted"| Mine["a new row"]
    Per -->|"index refused it"| Live["read the live run"]
    Live -->|"asked the same way"| Join["join it"]
    Live -->|"asked differently"| Conflict["PRE_LABEL_RUN_CONFLICT 409"]
    Mine --> Who{"caller?"}
    Join --> Who
    Who -->|"REST"| Queue["202 + the row; the dispatcher runs it"]
    Who -->|"CLI, MCP"| Inline["run inline as worker inline:host:pid:ticks,<br/>or wait for the live row to settle"]
```

The weight download, the integrity check and the thumbnail backfill (one live pass per project)
also **join a run instead of starting a second one**, but by the route's own read of the queue
rather than by an index: nothing brackets the read and the enqueue, so these coalesce the
ordinary repetition rather than guaranteeing uniqueness. An image measurement has one live run per
dataset and set of images: its look and its insert share the workspace's write lock, and a run asked
to cancel is not joined. Every other launcher above queues a
fresh job each time it is asked. `docs/content/inference.md` and `docs/content/batches.md` say
what that buys and what it deliberately does not refuse.

A vector comparison has one live run per scope, model and set of vectors. Its look and its insert
share the workspace's write lock, so two launches cannot both insert; a run asked to cancel is not
joined.

Release verification, publication, and batch promotion complete within the request. A promotion
that added assets also queues an [analytics refresh](analytics.md#stored-answers), and does not wait
for it: whatever happens to that job, the promotion has succeeded.

## The decisions, and why

**`spawn`, pinned.** `fork` is disqualified rather than discouraged: the metadata
store keeps a live pooled SQLite connection, and a forked child that inherits an
open handle can corrupt the file. Pinning the context also makes Linux behave
like macOS and Windows - and like Python 3.14, where `spawn` becomes the default -
so CI exercises what a laptop runs.

**One worker by default.** SQLite has a single writer and a run writes progress
as it goes. `VISIONSET_JOB_WORKERS` takes a larger number and the contention
degrades to `WorkspaceBusy`, which is a 503 with `Retry-After` and defined
behaviour - but the shipped default is one, and that is a property of the store
rather than a conservative guess.

**Same database.** The queue is a table in `visionset.db`. A second file would
mean a second family of WAL sidecars to enumerate, a second thing to copy when
somebody backs a workspace up, and a second place for `format_version` to be
wrong. What it would buy is relief from contention between the dispatcher's poll
and the work - and the poll is a *read*, which WAL already makes free of the
writer.

**The claim is one guarded `UPDATE`.** `UPDATE job SET state='running' ... WHERE
id = ? AND state='queued'`, and `rowcount` is the answer. The same shape
`UnitOfWork.set_asset_progress` uses, for the same reason: a read followed by a
write has a window a second dispatcher fits into, and the symptom is one job run
twice with one row to report it. There is no version column, because the
contended datum *is* the state.

**No lease, no heartbeat.** A `running` row observed at startup - before this
process has started anything - belongs to a process that is gone, so
`sweep_orphans()` is exact rather than heuristic. That is licensed entirely by
how VisionSet is deployed: one server process owns every worker. A queue shared
by several servers needs both, and needs them in *its* adapter. Nothing enforces
the deployment: a second server started on the same workspace sweeps the first one's
live `running` rows as failed. See
[workspaces.md](workspaces.md#one-server-per-workspace) for what to do.

**A retry is a new row.** `BACKGROUND_JOB_TRANSITIONS` has no `failed → queued`
edge, which is the one deliberate difference from `INGEST_TRANSITIONS`. An ingest
job resumes on its own row because a run is the same unit of work continuing;
here `attempt` on one row would have to mean two different things, and a list of
jobs would hide a history behind a single line. So the orphan sweep re-enqueues
an idempotent job as a fresh one, and a list shows the crash *and* the recovery.

**`ingest.resume` is not idempotent, and is not re-queued.** A run left at `running` is
not resumable (`running → running` is absent from `INGEST_TRANSITIONS`, so the crash
evidence is never overwritten), and a re-queued job would only fail on that refusal. After a
crash there is one failed `job` row carrying the sweep's reason and the ingest run still at
`running`; the remedy is to ingest the source again.

**The `job` table has no `project_id`, and no foreign key at all.** Settled, not
outstanding - it is the thing about this schema most likely to read as an
oversight, so: do not add one.

A job is *workspace-scoped execution plumbing*. What a job is **about** lives in
its `payload`, keyed by id, and different types are about different things: an
export is about a release, an ingest about an ingest job, the next one about
something else again. A `project_id` would be null for some types and wrong for
others, and a column that is sometimes meaningless is one every reader learns to
distrust.

The keyless half is load-bearing. Under `PRAGMA foreign_keys = ON` a key means a
cascade, and a cascade here would delete the record of work that already
*happened*: "this export ran and here is where it put the archive" stays true
after the release is gone, and a job row outliving its subject is the behaviour
rather than a leak. It also leaves this the one table a later migration can widen
freely - a column carrying a foreign key cannot arrive by `ALTER TABLE` in
SQLite, so a table with no keys never needs the rebuild that `_tables.py`
documents for everything else.

What it costs, stated: there is no `GET /projects/{id}/background-jobs` and there
cannot be one without reading payloads. Nobody has asked. If somebody does, the
honest shape is a nullable, unindexed, **no-key** `scope` column written by
whoever enqueues - not a foreign key.

**Cancellation is cooperative.** A queued job is cancelled outright; a running
one is only *told*, and its handler decides where stopping is safe. Nothing is
killed mid-statement, because a handler halfway through writing rows would leave
a workspace no reader could interpret. A handler that never asks simply cannot be
cancelled once it starts, which is an honest thing for a short job to be.

**A pre-label run stops between frames.** `annotation.pre_label` checks for a cancel before it
starts and before every frame; a frame is one transaction, so a cancel (row `cancelled`) or a failure
inside a forward pass (row `failed`, the error on the row) leaves whole frames only: the ones already
written stay `pre_labeled` with their labels, and the rest stay `unannotated` with none. A frame
nobody can write any more, because a person started working on it, is skipped and counted, not fatal.

**A tracking run stops between occurrences and writes nothing.** `annotation.track_proposal`
checks for a cancel before it starts and before every occurrence. Its only output is the row's
result, the proposed tracks, so a cancelled, failed or crashed run leaves every frame as it was, and
the orphan sweep may run it again. Its tracks are stored only when a person accepts them
([tracking through a sequence](inference.md#tracking-through-a-sequence)).

**Restarting a pre-label run is a new row over the same frames.** The handler is idempotent, so the
orphan sweep after a crash settles the dead row `failed` and queues a fresh one; launching again
after a cancel or failure does the same. The new run selects only frames that are still
`unannotated` and carry no label, so it finishes the batch without duplicating or replacing what the
earlier run wrote. With `replace_model_labels` it also redoes `pre_labeled` frames, but never one a
person confirmed, in this batch or another (`tests/jobs/test_prelabel_interruptions.py`). The run
is tested against a fake provider pool; a killed real process is simulated by a claimed row and an
abandoned loop, not by killing a worker. See the
[sequence](architecture/backend/jobs.md#pre-label-cancellation-and-restart).

**Two runs over the same frames label each frame once.** Two *live* runs of one job can no longer
exist (see above), but runs of different jobs, or a run and a later one over frames the first left,
still meet the same frames. Each frame is written by one guarded transaction, so the first writes
it and the second finds it no longer `unannotated`, counts it skipped, and moves on: every frame
ends `pre_labeled` with exactly one set of labels. A run that dies on a model error, such as
`INFERENCE_OUT_OF_MEMORY`, leaves the frames before it written and the rest untouched, and a later
run finishes them (`tests/inference/test_prelabel_resource_and_concurrency.py`). Tested with a fake
provider; a failure in the middle of a frame's own write is not exercised, because the fake fails
before it.

**Progress is throttled.** At most one write per `VISIONSET_JOB_PROGRESS_MIN_INTERVAL_S`
(half a second by default). `IngestService._record_progress` writes after every
item and argues, correctly for its own case, that no cadence constant suits both
five files and fifty thousand - but that argument held while exactly one thread
ever wrote. The final numbers never depend on the throttle: they come off the
outcome, precisely because the last item's write is the one most likely to be
swallowed.

## After a crash

Nothing is repaired in place. A job that was running when its process died is settled `failed`,
and recovery is a new job: queued automatically for an idempotent handler, launched again by a
person otherwise.

```mermaid
flowchart TD
    Start["visionset server starts"] --> Open["WorkspaceService.open<br/>an older workspace is rehearsed, backed up, then migrated"]
    Open --> Temps["sweep stale temporaries<br/>blobs/.put-* and exports/*/.tmp-* untouched for 24 h<br/>a lone .tmp-*.old export directory is renamed back"]
    Temps --> Orphans["sweep_orphans, before the first claim<br/>one transaction over every row still running<br/>whose owner is provably gone, or that names none"]
    Orphans --> Failed["row settled failed<br/>the server stopped while this job was running"]
    Failed --> Idem{"idempotent?"}
    Idem -->|"export, weights, integrity,<br/>thumbnails, pre-label"| Requeue["a new queued row,<br/>same type and payload"]
    Idem -->|"ingest.resume"| Stuck["no new row; the ingest run stays running<br/>remedy: ingest the source again"]
    Requeue --> Claim["the dispatcher claims and runs it"]
    Claim --> Export["an export builds under .tmp-, swaps its directory in<br/>and renames the zip into place last"]

    Live["a worker dies while the server runs"] --> Broken["its job fails on its own row<br/>BackgroundJobFailed, no new row"]
    Broken --> Pool["the runner replaces the broken pool,<br/>so later claims run without a restart"]
```

- **A stale pre-label row.** A run killed mid-flight leaves its row `running`, its `worker`
  naming the process: `inline:…` for a CLI or MCP run, `dispatcher:…` for a server's claim, as
  `<kind>:<host>:<pid>:<start>:<machine>`. Whoever meets it next, an inline launch of the same job
  or a server's start-up sweep, settles it `failed` ("the process running this pre-label run ended
  without settling it") when that process is provably gone. The sweep also settles a
  `dispatcher:…` row whose owner is `unknown`: one server owns a workspace's dispatcher, so a
  claim naming another boot or container is that server's previous incarnation. Only a
  dispatcher row whose owner is provably alive here is left alone, and an inline row is left
  alone unless gone. A row with no owner tag, as earlier builds wrote, is still swept. `pre_label_run.owner_liveness` publishes
  the verdict. A row reading `unknown` (another host or pid namespace, or a probe the platform
  refused, or a tag recorded with no start time) on an inline run is settled only by an explicit
  abandon: `visionset job abandon-pre-label` or
  `POST /jobs/{job_id}/pre-label/abandon`, scoped to the run id and owner, confirmed by a person,
  and refused while the owner is provably alive here. An abandoned row reads `failed` with
  `PRE_LABEL_RUN_ABANDONED`, and the run it belonged to, should it still be going, writes nothing
  more: every frame's write first checks its row is still `running` under it. Limits: one
  workspace on one machine, with the fence in the shared SQLite file and no distributed
  guarantee; a run of a build older than the fence is not fenced; where the platform gives no
  start time (no `/proc`, as on macOS), a running pid reads `unknown`, never alive or gone, since
  it may have been reused; a dispatcher restarted inside one live server process does not sweep
  the rows that process claimed before; and the Windows probe
  (`OpenProcess`) is verified only with mocks, not on real Windows.
- **A re-queued pre-label row resumes, or is refused.** The idempotent replacement collects only
  the frames still untouched. It is held to the fingerprint the dead run recorded on its row
  before its first forward pass (schema version, model revision, floors, range and the content
  of the assets in it): changed inputs fail the new row `PRE_LABEL_INPUTS_STALE` before it writes
  anything, and the frames the dead run entered stay as they are. See
  [batches.md](batches.md#pre-labeling).
- **A server restart** is the upper path. The orphan sweep logs what it settled and publishes no
  `BackgroundJobFailed`; the failed row is the record.
- **A killed worker under a live server** fails its job through the pool's own error and
  announces it, but it is not re-queued, even for an idempotent handler: only the start-up sweep
  re-queues. A `ProcessPoolExecutor` cannot be used after one of its workers died, so any other
  job running in it fails the same way, and the dispatcher then replaces the pool: jobs still
  queued or launched afterwards run on the fresh one without a restart. A job claimed while the
  old pool was going down gets one submit to the fresh pool before it fails with "the worker
  pool would not accept the job".
- **A tracking run** (with `VISIONSET_MLFLOW_ENABLED=true`) can read `RUNNING` on the tracking
  server after either crash, unless a surviving worker or the server's sweep closes it.
  The job row stays authoritative; [runs left open](tracking.md#runs-left-open) says which are
  closed from elsewhere and which are not.
- **An ingest left at `running`** is the one run nothing resumes - see above, and
  [ingest.md](ingest.md#what-a-run-that-fails-partway-leaves) for what each interruption leaves.
  An ingest that *failed* (its row reads `failed`, for example after a full disk) is resumable on
  its own row: `POST /ingest-jobs/{id}/resume`, or **Resume** in the browser.

**A failure carries a code when the kernel classified it.** A handler's exception settles the job
`failed` with its message, and `error_code` is the code the surfaces would answer for that
exception - `WORKSPACE_DISK_FULL` when the disk filled, `WORKSPACE_NOT_WRITABLE` when a write was
refused, and so on. Neither leaves the workspace damaged: free space or restore write access,
then launch the job again. A crash has no code, because no exception reached the dispatcher.
[Recovering a workspace](recovery.md#interrupted-work) collects the remedies per operation.

## Handlers

```python
def run(
    workspace_root: Path, payload: dict[str, JsonValue], reporter: ProgressReporter
) -> dict[str, JsonValue]: ...
```

Three arguments, and each is what it is because of the process boundary:

- **A path, not a `WorkspaceService`.** Measured against a real workspace, the
  service, the store, the SQLAlchemy engine, the auth provider and every kernel
  service fail to pickle - each transitively holds an engine whose `connect` is a
  closure. `visionset.jobs.context.workspace_for(root)` is the one line that turns
  the path back into a handle, and it caches one **per worker**, because
  `WorkspaceService.open` runs the pragmas, the migration check *and* a full
  schema reflection.
- **Plain JSON data, not domain models.** The payload has crossed a database
  column by the time a handler sees it.
- **A reporter, not a queue.** A handler may say how far it has got and ask
  whether to stop, and must not be able to settle itself.

The return value is the job's `result`: small, JSON-shaped, and read by whoever
polls. Anything large belongs in the blob store with its hash in there.

Handlers are registered by **import string**, never by function object, and
resolved in the worker. A function object would have to pickle by reference into
an interpreter that imported nothing, and the failure mode is an `AttributeError`
inside a pool with no job id in the traceback.

### Adding one

1. Write `run` in a new module under `visionset/jobs/`.
2. `register(HandlerRef(type=…, func=f"{__name__}:run", idempotent=…))` at module
   scope, and a `payload_for(...)` beside it so one place names the payload's keys
   and the same place reads them.
3. Import the module from `visionset/jobs/__init__.py` - **the registry is
   populated by import**, so a type is known because something named it.
4. Launch it from the route that owns the resource. There is no generic launch
   route, deliberately.

`idempotent` is the whole retry policy, and it is one boolean because the only
decision is whether the orphan sweep may run the work again. Every handler but
`ingest.resume` is, and each had to argue it in its own module. The export handler's claim
rests on atomic publication: it builds into a `.tmp-` sibling, swaps the directory in and
renames the zip into place last, so a re-run after a crash replaces a complete zip with a complete zip.

## Why `visionset.jobs` is not in the kernel

The export handler resolves an `Exporter` through `visionset.formats.registry` (and
the pre-processing drivers a recipe needs through `visionset.preprocessing.registry`),
and import-linter forbids `visionset.kernel` from importing it - the same wall
that makes `ReleaseService.export` take an instance rather than a format name. So
handlers sit one package out, beside `visionset.formats` and `visionset.wire`.

A second contract keeps them out of the delivery packages, and that one is
load-bearing under `spawn`: a worker importing `visionset.server` would
re-execute its module-level `app = create_app()` and build a second application
inside a worker.

The kernel still owns the vocabulary - `JobQueue` and `ProgressReporter` are
ports, `BackgroundJob` is a domain model, `SqliteJobQueue` is a kernel adapter.
What lives in `visionset.jobs` is *what the work is* and *where it runs*.

## Settings

The repository's first `pydantic-settings` object, `jobs/settings.py`. The
executor takes these as plain constructor arguments, so nothing in the kernel
reads an environment variable. They live below the surfaces rather than in the
server so `GET /settings`, `visionset settings` and the `get_workspace_settings`
MCP tool can report each value beside its default.

| Variable | Default | What it is |
| --- | --- | --- |
| `VISIONSET_JOB_WORKERS` | `1` | Worker processes. See "one worker by default". |
| `VISIONSET_JOB_POLL_INTERVAL_S` | `0.5` | How long the dispatcher sleeps with nothing to claim. An enqueue wakes it immediately, so this only governs the case nobody is watching. |
| `VISIONSET_JOB_PROGRESS_MIN_INTERVAL_S` | `0.5` | How often a running job may touch its row. |

Two more variables bound a recipe export: `VISIONSET_EXPORT_MAX_FILES` (default 100,000) and
`VISIONSET_EXPORT_MAX_BYTES` (default 64 GiB), described in
[the export budget](preprocessing.md#the-export-budget). They are read by the route's pre-flight and by
the worker that runs `export.release`, so an export over the budget is refused with a 409 before a job
is queued, and a job that meets it anyway fails with `EXPORT_BUDGET_EXCEEDED` having written nothing.
They are not part of `GET /settings`.

An export job checks for cancellation before it starts and again before every image its format
reads, and reports how many it has read of how many the format was handed. The `Exporter` port has
no progress channel; the kernel's content reader, which every format reads images through, is the
checkpoint, so a plugin changes nothing. The count is of distinct images, and the total an upper bound because a format may leave one
out; the closing report counts every file written. A cancel is also honoured after the last image
and after zipping, before anything is swapped in. A cancelled export returns without a result and
leaves no directory or archive: it was only ever writing under `.tmp-`. Progress writes are throttled
like any job's, and cancellation is noticed at the next image, so a single very large image
finishes first.

With `VISIONSET_MLFLOW_ENABLED=true`, each execution attempt also opens a run on an
MLflow tracking server. The dispatcher hands a worker the tracking settings and an
attempt id, never a client, and the run is delivered from a thread beside the job
so it cannot delay or fail it. What a run carries, and how a run left open by a
dead worker is closed, is in [experiment tracking](tracking.md#background-jobs).

## Events

`BackgroundJobSucceeded` and `BackgroundJobFailed` are published by the
**dispatcher**, in the API process, when a future resolves. That placement is the
point: a handler runs in another process where the bus is a different object with
no subscribers, so an event it published would reach nobody. A cancellation
announces nothing - it is something a person just did through an API that already
answered them.

## Limits, stated

- **Measured, not budgeted.** Nothing bounds a job's time, memory or disk. What ingest, export and
  recovery after a killed worker actually cost at 5,000 images is in
  [performance.md](performance.md#crash-recovery), with how cancellation and progress behave
  per operation.
- **No priorities.** The queue is oldest-first. Nobody has asked, and adding a
  column now would mean every future caller choosing a number for no reason.
- **No scheduled or recurring jobs.** A job exists because a request made one.
- **No hard cancellation.** See above.
- **One server per workspace, documented and not enforced.** No lease or lock stops a second
  server, whose start-up sweep fails the first one's running jobs. See
  [workspaces.md](workspaces.md#one-server-per-workspace).
- **A killed worker fails every job on its pool.** The runner replaces the pool, so later jobs run. See [After a crash](#after-a-crash).
- **Events are process-local.** The API dispatcher publishes its own success and failure events.
- **No artifact retention policy.** What a job leaves in `<workspace>/exports/`
  stays there until somebody deletes it, one archive for each distinct export - no TTL, no size cap, no sweeper of published
  exports (the start-up sweep removes only a killed run's `.tmp-` entries), and no
  `DELETE` route. Deliberate: the disk is the user's, and it is the posture blobs
  and staged uploads already have. A job whose archive was deleted stays `succeeded`
  and its artifact answers 404, no longer on disk. `docs/content/releases.md` and `docs/content/workspaces.md`
  argue it; a deployment that wants a policy owns one, over plain files.
- **No `project_id` on the `job` table**, and no foreign key at all. See "The
  decisions, and why" above - scoping lives in the payload, and a key would
  cascade away the record of work that already happened.
- **`ingest_job` and `job` coexist.** An ingest has two rows for one run: the
  `ingest_job` is the domain record and the wire contract, the `job` is execution
  plumbing. Collapsing them is a migration with its own wire-contract discussion.
  Progress for every job type introduced from here on lives on the `job` row.

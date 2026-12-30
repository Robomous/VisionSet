# Ingest

Ingest brings raw media into a project as assets for annotation. Use directory ingest for
still images or point-cloud scans. To bring in media with existing labels, use
[labeled dataset import](import.md).

`IngestService` reads a registered [directory source](sources.md), stores each file by content
hash, and records metadata from the decoder. A run can create a draft [batch](batches.md)
or add assets to an existing draft.

A video comes in one of two ways, and both end in the same
[video import session](#a-video-import-is-a-session-not-a-run). In the browser, use **Add images**:
the browser decodes the clip locally and needs no other program. On every surface, a
[server-side video ingest](#server-side-video-ingest) decodes the clip with the FFmpeg installed
on the machine that runs VisionSet. The [surface guide](surfaces.md) lists the entry points.

To train on a clip with honest folds, ingest it either way - each frame keeps its source,
position and timestamp - then publish with
`visionset release publish --split 0.7,0.15,0.15 --group-by sequence --block-size N`, which keeps
each block of N neighbouring frames in one fold (see
[releases.md](releases.md#keeping-a-sequences-neighbours-together)). Frames extracted outside
VisionSet and ingested as stills carry no position: ingest each stretch of the clip under its own
`--group-label` and publish with `--group-by group_label` instead.

The [runnable ingest example](../../examples/ingest_end_to_end.py) demonstrates directory
registration, deduplication, and per-file reporting.

```python
source = sources.register_images(project.id, Path("~/dashcam/monday").expanduser())
result = ingest.ingest(source.id, batch_name="monday")

result.created  # assets new to this project
result.deduplicated  # items whose bytes the project already held
result.failures  # entries with a reported issue
result.failed  # entries that produced no asset
```

## `IngestService` does not know what a video is

It reads an origin *this process can open* - a directory of stills, and nothing else. A `VIDEO`
source is a receipt for frames a client already materialized, and pointed at one this service has
nothing to read; there is no `SourceKind` branch here at all, and no `register_video` beside
`register_images` for it to dispatch between - see [sources.md](sources.md) for why that second
registration method is gone rather than merely unused. A server-side clip is read by
`VideoIngestService`, a client of the video-import session; see
[Server-side video ingest](#server-side-video-ingest).

## Identity is content; origin is provenance

An asset **is** its bytes: `content_hash` is the SHA-256 of the file, and the same bytes ingested
twice are one asset over one blob. `uq_asset_project_content_hash` is the index under that rule.
Per project, not global - two projects ingesting one photograph are two assets sharing one blob,
which is exactly what makes `project_id` the asset's parent.

`source_id`, `frame_index`, `frame_timestamp` and `group_label` are a different kind of fact.
They record where the bytes were **first** seen, and a second sighting never rewrites them - the rule
`Source.registered_at` already follows. One image in two registered folders keeps the first
folder's path in its `uri` and the first source's id in its origin, because the alternative is an
asset whose recorded origin depends on which ingest happened to run last.

The deliberate consequence: an asset records **one** origin, and a duplicate across two sources
loses the second. A video import is the exception that keeps every position: each committed frame
writes a `FrameOccurrence` - `(source_id, position, timestamp, asset_id)`, unique on
`(source_id, position)` - so two grid positions that decode to the same bytes are two occurrences
of one asset, and a second import of one clip is a second source with occurrences of its own. Gaps
and unselected ranges are absent positions. Batch membership stays per asset.

An asset's `calibration` is neither identity nor provenance: it is an optional override of its
source's camera, stated after the fact and replaceable, or clearable, until a 3D label is drawn
against it. It is the only way a calibration reaches an imported asset, which has no `source_id` -
see [sources.md](sources.md#camera-calibration).

Re-running an ingest is therefore not an error and not a no-op worth avoiding: it creates nothing,
reports every item as deduplicated, and is how a folder that grew by three files is caught up. A
run whose every asset already sits in a batch creates **no batch** - a second draft over the same
assets is work nobody asked for - unless the caller named or targeted one; a run that read nothing
never creates one. Its job completes with `batch_id` null. An asset in no batch - new, or stored by
a run interrupted before it reached its batch - does get one, so re-running heals that run.

## What an image-directory ingest does

Every file at the **top level** is read, in filename order, decoded by `ImageProcessor.stills` -
anything Pillow reads, normalized to JPEG/PNG. `uri` is the file's absolute path, or
`/path/anim.gif#frame=3` for a decomposed animation frame, which is also the one case where
`frame_index`/`frame_timestamp` are set for a still ingest. Damage is one report line per file,
the whole file refused, and the run carries on. A report line's `kind` is `unsupported` (not an
image, or [greyscale deeper than 8 bits](media.md#greyscale-deeper-than-8-bits) in a format that
is converted; a video's reason points at the browser import or the single-file video ingest),
`corrupt` (an image that will not decode), `unreadable` (the operating system would not open it)
or `skipped` (not a regular file). A directory this process cannot list or search fails the run
instead. A file whose bytes repeat one already read in the run is one asset, counted as
deduplicated.

A symbolic link whose target lies outside the directory being read is `skipped` unread, so a link
cannot pull in a file from elsewhere on the machine; a directory made only of such links ingests
nothing. A link that stays inside the directory is read as before.

Subdirectories are stepped over and reported as `skipped`. Recursion is not a per-run option but a
question about what *the source is* - "the same source yields the same assets" - so it belongs to
a future `register_images(..., recursive=True)` rather than here, where it would silently change
what an already-registered source means. There is no suffix filter either: a `notes.txt` is
reported as unsupported rather than skipped, because guessing which files an operator meant to
offer is a policy the kernel would be inventing.

## What a point-cloud-directory ingest does

The same walk over the same top level, in filename order, with each file read by
`PointCloudProcessor` instead (see [media.md](media.md#point-cloud-scans)): one PCD or PLY scan is
one `point_cloud` asset, whose `uri` is its path and whose `point_cloud` carries what the probe
found. The scan is decoded whole before its bytes are stored, so a refused file leaves no blob and
no asset. A still in the directory is reported `unsupported`, like a `notes.txt`; a scan whose
data is truncated, or whose every point is non-finite, is `corrupt`. The preview is drawn from
above in the frame the source declares.

The browser registers such a source by upload: `.pcd` and `.ply` files dropped on the ingest
screen go to `POST /projects/{id}/sources/point-clouds` with the frame the person chose, and the
run that follows is this one - see [In the browser](#in-the-browser).

## Asking for a run and doing it are two calls

```python
job = ingest.enqueue(source.id, batch_name="monday")  # refuses now, reads nothing
result = ingest.resume(job.id)  # does the work
```

`ingest(...)` is those two composed, and that is all it is. The split exists because a caller
that cannot wait - the [REST API](api.md), and one day a queue - needs the **row before the
work**: the id it hands back has to name something the next request can find. Every refusal
`enqueue` can make it makes before the insert, so a launch that fails leaves no job at all and
a launch that succeeds leaves one that is already pollable.

`resume` is what picks a `pending` job up, which is why `pending → running` was in the
transition table from the start. `resumable(job_id)` is the same friendly pre-check without the
work, for a caller that runs the second half elsewhere and needs the refusal on its own thread -
a launch that answered "accepted" and only discovered in a worker that the job was already
`completed` would give nobody a way to tell a redo from a no-op.

Nothing here decides *when* the second half runs. That is deliberately not the kernel's
business: the API queues the work on the embedded executor (`docs/content/background-jobs.md`), the CLI
just calls `ingest`, and neither arrangement is visible in this module.

**An ingest therefore has two rows**: the `ingest_job` this document is about, which is the
domain record and what a client polls, and a generic `job` that records the *execution*. The
duplication is transitional and known - collapsing them is a migration with its own
wire-contract discussion, and until then progress for an ingest stays here.

## The run has a lifecycle, and it is a table

`INGEST_TRANSITIONS` in `domain/ingest.py` is the whole of what is legal. `IngestService`
consults it through `require_move`; nothing restates it.

```
pending ──▶ running ──▶ completed
   │           │
   └────────▶ failed ──▶ running        (resume)
```

A job is created `pending` and moved to `running` by whoever picks the work up. Through
`ingest(...)` those are the same call and the state is over in microseconds; through
`enqueue` + `resume` they are not, and a `pending` row is a run somebody asked for that has not
started. That is why the state was spelled out before anything left one behind - adding it later
would have meant changing what a stored row means.

**`failed → running` is the only backward edge in this kernel**, and the argument against
reopening a [batch](batches.md) does not carry over. A batch pins a schema version at approval
and its jobs are already cut against that pin, so un-freezing one would invalidate work already
done. Nothing is pinned against an ingest run. It is a record of work, not an artifact with
dependents - so resuming is the same unit of work continuing, on the same row. A second row per
attempt would fork `batch_id` and turn `IngestService.list` into a list of retries.

**`running → running` is deliberately missing**, so a run stuck at `running` cannot be resumed.
That state is a process that died without reporting anything (a kill, a power cut), not a failure
anybody can read. The remedy already exists - ingest the source again, which creates nothing - and
it leaves the stuck row as the only evidence the crash left.

An **interruption the process survives** is the other case: Ctrl-C (`KeyboardInterrupt`) or a
`SystemExit` unwinding through a run. The run records itself `failed` before the exception leaves,
counters where it stopped, so `resume` takes it. The CLI holds further Ctrl-Cs off until that write
is done, which is what keeps a repeated interrupt from leaving a row at `running`.

## Progress a caller can poll

`processed` and `total` are written to the row **as the run goes**, so
`IngestService.get(job_id)` answers "where is it now" rather than "where did it end". That is
what `GET /ingest-jobs/{id}` returns and what the [Add images dialog](#in-the-browser) polls; nothing
about it is specific to being in the same process.

| | what it means |
| --- | --- |
| `processed` | items dealt with - decoded and stored, or reported as unreadable |
| `total` | items the directory offered |

A directory can be listed, so `total` is stated before the first file - an empty one records
`0 of 0` rather than nothing. It is briefly `NULL` at the moment a run (or a resume) starts,
before the listing has happened; nothing outside this service observes that instant. A video
import's progress is a different pair on a different row - `expected_frame_count` and
`received_frame_count` on the `VideoImport` itself, since there is no listing to take a count
from - see ["A video import is a session, not a run"](#a-video-import-is-a-session-not-a-run).

The counter is written **once per item**, not on a cadence. An interval that suits five files
and one that suits fifty thousand are different numbers, and this service cannot know which it
is looking at; the cost of not choosing is one small commit beside a decode and a hash that
cost an order of magnitude more.

## Resuming a failed run

`IngestService.resume(job_id)` re-runs a failed job on its own row, into the batch the first
attempt was headed for. What qualifies is whatever the table says can reach `running` - `failed`,
and also `pending`, which a synchronous run never leaves behind but a queued one would. A
`completed` or `running` job is refused with an ordinary `InvalidTransition` rather than an error
of its own.

It is a **redo, not a skip**. There is no per-file record of what the previous attempt managed,
and there does not need to be: blobs are content-addressed and assets are deduplicated by
content, so re-reading the whole source creates nothing it created before. The cost is
re-hashing what is already stored; what it buys is that resume has no second code path to get
wrong.

The counters, the per-file report and the fatal `error` are reset when the attempt starts, so
they describe the run somebody is watching rather than the one that failed. A run that *failed*
keeps them exactly where they stopped, which is the first thing anyone reading a failure wants.

`batch_name` is a column for this reason alone: a run that died during the decode reached no
batch, so without it a resumed run would fall back to naming the batch after the source folder
and quietly lose the name the caller asked for.

## Four transactions, and the middle of the run is in none of them

1. Resolve the source, decide the target batch, and insert the `IngestJob` as `running`.
2. **No transaction.** Decode, hash and `BlobStore.put` every item.
3. Write the asset rows, reusing whatever content the project already holds.
4. Put them in the batch (through `BatchService`), then mark the job `completed`.

Then, and only after the last block has exited, `IngestCompleted` goes on the bus - the rule every
emitter in this kernel follows.

Step 2 is outside a transaction because decoding is a Pillow pass over thousands of files, and
holding a write transaction open across it is how a single-writer SQLite store starts making
every other writer wait out its `busy_timeout` and fail with `WorkspaceBusy`. The blob writes are
out there too, before any
row exists: `BlobStore.put` is not transactional and a rollback cannot unwrite it - but a blob
nothing points at is harmless (content-addressed, shared, never deleted), while a row naming bytes
that were never stored is not.

The progress writes that happen *between* items are not a contradiction. Each is one `UPDATE`
that opens and commits while nothing is being decoded; what the single-writer warning is about
is a transaction held **across** the decode, not the existence of writes during that phase.

The honest consequence, stated rather than hidden: a process killed between transactions can leave
assets in the project with no batch and a job stuck at `running` (an interrupt the process can
see, such as Ctrl-C, settles the row `failed` instead). Finding it is what the job
record is for, and ingesting the source again is what fixes it - see the lifecycle above for why
that is the remedy rather than a resume.

Within a run, each file is **probed before it is stored**, so a file that is going to be refused
never leaves a blob behind.

### What a run that fails partway leaves

A per-file refusal never fails the run: the job ends `completed`, its batch holds exactly the
files that decoded, and every refused file is one line in `failures` with its kind. Only a
failure that is not about one file - the machine, the store, the source directory - fails the
job, and what it leaves depends on the step it interrupts. The counters and the per-file report
stay where the run stopped in every case.

| Interrupted in | Left behind | What a resume or a re-run does |
| --- | --- | --- |
| step 2, the decode | blobs for the files read so far, which no row names; no asset row, no batch | reads the whole source again, writes every asset once and batches them; those blobs are then named |
| between steps 3 and 4 | asset rows in no batch | puts them in a batch, because an asset in no batch makes a run create one |
| step 4, after the batch is written | the assets in their batch, and a `failed` job whose `batch_id` is NULL | completes the job without pointing it at that batch; a run given a `batch_name` creates a second draft batch of that name over the same assets |

No row ever names bytes that were not stored, and no failed run leaves an asset that a resume
or a re-run of the same source does not put in a batch.

## Failure splits by remedy, not by severity

A file that is not an image, or one whose bytes will not decode, is *reported*: one `IngestFailure`
carrying the item's name, the reason, and which kind it was: `unsupported`, `corrupt`, `unreadable`
or `skipped`. The run carries on, because an operator with five thousand files needs the other four
thousand nine hundred. The name and the reason are kept apart so a report renders as a table rather
than as a list of sentences, and `IngestFailureKind` exists so it can be **grouped** - real data
loss must not be buried under ordinary operator noise.

A file whose name is not valid UTF-8 is `unsupported` even when its image is good, because no asset
can record that name. Rename it and ingest again.

The report is on the row as well as in the return value, written as the run goes rather than at
the end: a report that only appeared once the run finished would be invisible for exactly as
long as it is interesting.

There used to be a third failure - `partial`, for a clip whose tail ran out mid-extraction, kept
alongside `frames_produced` and `frames_expected_estimate` - and it is gone along with the
server-side decoder that produced it. Every kind left means that the one file it names became no
asset, because no video decode runs inside this service. A clip that stops *partway* is a
video-import session that is aborted, not a failure of this table: see the next section.

## A video import that stops halfway leaves a session, not a partial batch

The `#452` problem this page used to describe - what to report when a clip is only half-decoded -
does not reach `IngestService` any more, because nothing here decodes a clip. It surfaces instead
as an incomplete `VideoImportService` session: a client that closes its tab, a browser that
crashes mid-materialization, a decode that a `VideoRefusal` stopped early. (A server-side ingest
aborts its own session on any failure, so it never leaves one.) None of it puts an
asset anywhere. `commit` refuses with `VIDEO_IMPORT_INCOMPLETE` until every expected ordinal has
arrived, so the honest state of an interrupted import is a session sitting at `open`, holding
however many frames it managed and exactly zero assets - not eight images in a batch and one
report line explaining the other twelve. See ["A video import is a session, not a
run"](#a-video-import-is-a-session-not-a-run).

## A preview per asset, and it is allowed to fail

Every item also gets a thumbnail, stored content-addressed beside its content and named by
`asset.thumbnail_hash`. The M5 gallery is the reason: drawing a grid of hundreds of tiles by
decoding full-resolution images at request time is the wrong shape, and the cost is naturally
amortized here, where the bytes are already open and already decoded once.

**A thumbnail hash is a cache key, not an identity.** It is absent from every release manifest,
`ReleaseService.verify` never recomputes it, and two machines may legitimately hold different
preview bytes for one image - [media.md](media.md) has the determinism argument. Losing every
thumbnail blob loses only the time to render them again.

Everything else follows from that sentence.

**A preview that will not render is not an `IngestFailure`.** That error means "this file did not
become an asset, so fix the file"; here the asset exists, its bytes are stored and nothing was
lost. So the hash stays NULL and the run carries on with no entry in the report. Putting it there
would tell an operator that data was lost when it was not, and would bury real loss under it. The
NULL *is* the record, which is why nothing is logged: it is exactly what the backfill looks for.

**Frames get previews too, just not from here.** `VideoImportService` renders its own thumbnail
for each frame as it stages it, through the same `ImageProcessor.thumbnail` and onto the same
`asset.thumbnail_hash` this section describes - see its own docstring. It is a second call site
for the identical rule rather than a branch inside this one: a gallery with tiles for stills and
blanks for frames would be the worse outcome, whichever service put the asset there.

**One edge, one cache.** `DEFAULT_THUMBNAIL_MAX_EDGE` is pinned at the port and is not a
parameter on ingest or on the backfill. A per-call edge would fork the cache into variants
nothing can tell apart from a hash, and the column holds one pointer.

**A deduplicated asset has its NULL filled, and a value is never replaced.** Origin fields record
the first sighting and are never rewritten; a preview is not provenance, so filling an empty one
from whoever first held the bytes is not a rewrite. That is what makes re-ingesting a source
enough to give assets written before the cache existed their previews.

### The backfill

`IngestService.backfill_thumbnails(project_id)` renders a preview for every asset in a project
that has none - the remedy for all three things a NULL can mean, and idempotent, so a second pass
over a healthy project examines nothing. It reads assets by project, not by source, so a frame a
video import committed is caught up on exactly the same pass as a still an ingest brought in.

It reads the **blob**, never `asset.uri`: that path may be gone, renamed, or on another machine,
while `blob_store.get(asset.content_hash)` is what the workspace actually holds.

Three phases, and the rendering is in none of them - the same rule as a run. The first
transaction collects ids and hashes, the rendering happens outside any transaction, and the last
re-reads each asset before writing so an ingest that filled a preview meanwhile is not clobbered.

It reports rather than raises, on `ReleaseService.verify`'s terms: someone repairing a damaged
workspace needs the list, and one asset nobody can render must not abandon the other five
thousand. `ThumbnailBackfill` keeps `missing` (the content blob is gone - damage a preview pass
cannot repair) apart from `unreadable` (the bytes are there and will not decode). The second
reuses `IngestFailure` because the `UNSUPPORTED`/`CORRUPT` split says exactly the right thing
about stored bytes; the first does not, because `IngestFailureKind` answers "what is wrong with
this file" and a blob that is not there is not a file.

A backfill has no `IngestJob` row. The SDK, CLI and MCP calls run the pass inline and return the
report when it ends. Over REST, `POST /projects/{id}/thumbnail-backfill-jobs` queues it as an
`assets.backfill_thumbnails` [background job](background-jobs.md) whose state can be polled and
whose result is the same report. The job counts nothing while it runs, so it shows no progress
through the assets.

At a terminal this is `visionset backfill-thumbnails --project P`; its report is the
`ThumbnailBackfill` above, printed as counts on stderr with the unreadable files in a table.

## The target batch

With no `batch_id`, the run creates a draft named `batch_name` or, failing that, after the
source's own folder. With one, that batch must still be a draft - checked **before** anything is
decoded, because finding out afterwards would mean finding out after the work.

Membership is everything the run ingested, deduplicated assets included: a duplicate is not new
data, but it is part of what the run was asked to gather. Order is ingest order, which for a
directory is filename order. A video import's batch is a separate story - built once, at
`commit`, in frame-ordinal order - and it is `VideoImportService.commit` that creates or reuses
it, never this service; see below. It takes the same pair, `batch_id` or `batch_name`, under the
same rule, and checks them at `start` for the same reason this service checks them at `enqueue`.

`group_label` declares the run one capture group and is written on every asset the run creates;
an asset the project already held keeps its own. It is refused at `enqueue` when it is not a valid
name, and stored on the job beside `batch_name`, so a resumed run writes the same label. See
[sources.md](sources.md#declaring-a-capture-group).

## At a terminal

```bash
BATCH=$(visionset ingest ./incoming --project road-signs --batch-name day-one)
```

`visionset ingest` takes a directory of stills, or of point-cloud scans with `--point-clouds`, or
one regular video file, which it decodes with FFmpeg; see
[Server-side video ingest](#server-side-video-ingest). Pointed at anything else - a missing path,
a URL, a FIFO - it refuses rather than guessing. A video found *inside* a directory is not
decoded there; it is reported as `unsupported`, and the reason says to ingest the clip by itself.

Those refusals are usage errors (exit 2) and fire before anything is registered.

`--point-clouds FRAME` reads the directory as point-cloud scans instead, registering it with
`register_point_clouds` and declaring the frame - `lidar_flu`, `camera_rdf` or `lidar_rfu`:

```bash
BATCH=$(visionset ingest ./sweeps --project road-signs --point-clouds lidar_flu)
```

It is the only command in the CLI that is two SDK calls (`register_images` then `ingest`), and its
module says so. Both are safe to repeat: `register_images` is idempotent on the directory, and
content addressing means a second run creates nothing the first already did.

The batch id goes to stdout alone, so `BATCH=$(visionset ingest …)` is the whole idiom. The per-file
report goes to stderr, one line per refused file, so a redirected stdout stays a single id.

**The run is synchronous, and the CLI never calls `enqueue`.** A queued job needs a worker to pick
it up, and a CLI process has none - a detached job would simply never run. Polling is what the
server is for: `visionset server`, then `GET /ingest-jobs/{id}`.

**Interrupting a folder run with Ctrl-C records the job `failed`, and there is no `--resume`.** The
first Ctrl-C unwinds the read and the kernel settles the row; further ones are held off until it
has, and the command exits 1. The remedy needs no new vocabulary: run the same line again.
Registration finds the same source, `enqueue` does not consult other jobs, and content addressing
means the new run creates nothing the old one already created. The `failed` row stays, and
`POST /ingest-jobs/{id}/resume` on a server takes it too. Only a killed process leaves a row at
`running`, which nothing resumes.

## Over HTTP

The directory half of the [API](api.md) is `enqueue` and `resume` with a worker between
them:

```
POST /projects/{id}/sources/images        multipart: the files + an optional name → 201 SourceOut
POST /projects/{id}/sources/point-clouds  the same + a required frame             → 201 SourceOut
POST /sources/{id}/ingest-jobs                                                    → 202 IngestJobOut
GET  /ingest-jobs/{id}                                                            → 200 IngestJobOut
GET  /ingest-attempts/{id}/profile                                                → 200 the attempt's profile
GET  /ingest-attempts/{id}/inputs                                                 → 200 one page of its inputs
GET  /batches/{id}/assets                                                         → 200 the assets
```

The launch calls `enqueue` on the request thread and hands the `pending` job to a **single
background worker** - one, so that runs serialize against a single-writer store rather than
racing each other. What that buys the *reader* is what [#80's concurrency posture](workspaces.md)
was for: a client polling while the worker holds a write transaction reads through WAL instead
of waiting on it.

**Where a refusal appears depends on when it can be known.** An unknown source or a blank batch
name is refused synchronously, with a 404 or a 422 - the launch never returns 202 pointing at a
job row nobody wrote. Everything after that is on the job: `state` becomes `failed` and `error`
carries the cause, while individual unreadable items sit in `failures` and do not fail the run
at all. That split is the same one this service already makes; HTTP just changes where you read
it.

Registration over HTTP is **upload-only**, and the bytes are staged content-addressed - see
[sources.md](sources.md). There is no video route here - `POST
/projects/{id}/sources/video` is gone, and a `VIDEO` source is opened by an entirely different
router, `video-imports`, or by `POST /projects/{id}/video-ingests` for a clip the server decodes -
see [Server-side video ingest](#server-side-video-ingest), the next section and [api.md](api.md).

`batch_id` on the launch body is how a second source joins the first one's batch, and it waited
for batches to have endpoints. The objection was never the feature: it was that a refusal must
not leave a caller holding a 202 pointing at a job row nobody wrote. It does not - `enqueue`
resolves the batch in the same transaction that inserts the job, so an unknown batch is a **404**
and one past `draft` is a **409 `BATCH_NOT_EDITABLE`**, both answered on the request that asked
for them. See [batches.md](batches.md).

## What is deliberately not here yet

- **No scheduler.** `enqueue` and `resume` are two calls; nothing in the kernel decides when the
  second one runs. The API supplies one background worker, the CLI supplies the calling thread,
  and a queue would be a third arrangement neither of them would notice.
- **No cross-attempt history.** The report and the counters describe the current attempt. A
  resumed run overwrites them, and a log of every attempt would be its own table.

## Server-side video ingest

A clip can be decoded on the machine that runs VisionSet, from the CLI, MCP, REST or the SDK. The
decoder is the system's own FFmpeg, run as a separate program; the rule and its reasons are in
[a server decoder is an optional system program](architecture/decisions/a-server-decoder-is-an-optional-system-program.md).

**Browser or server.** The browser import above stays a complete, supported workflow and needs no
FFmpeg: the clip never leaves the person's machine. Use the server ingest when no browser is in
the loop (a script, an agent, a headless machine) or when the clip already sits on the server.

**FFmpeg 6.1 or newer is required, and optional.** VisionSet never bundles or installs it. It is
found on `PATH`, or at the paths in `VISIONSET_FFMPEG` and `VISIONSET_FFPROBE`. When it is missing
or too old the ingest is refused with `VIDEO_DECODER_UNAVAILABLE` (HTTP 500) before anything is
written, and the message names what is missing, how to install it and the two variables. A file FFmpeg
cannot read as a clip is `VIDEO_NOT_DECODABLE` (422). A decode that fails partway, or runs past
its time bound, is `VIDEO_DECODE_FAILED` (422) and the import is aborted.

**The same session as the browser.** Every surface starts a [video-import
session](#a-video-import-is-a-session-not-a-run), appends the frames and commits, under the same
limits and the same grid: frame `k` is the last frame presented at or before `k / fps` seconds
after the first frame. Any failure or cancellation aborts the session, so nothing reaches the
project. The decoder's build string is recorded as the source's `materializer`, for example
`ffmpeg/<version>;select=fps-up;scale=bicubic;qscale=2;threads=1;pix=yuvj420p;bitexact`.

### Shared frames with earlier sources

Importing a clip again, or at another rate, creates a new source every time; identical frame bytes
are still stored once per project, so the new source's frame occurrences point at some assets an
earlier source already holds. After a successful commit the result says so in `overlap`:

| Field | Meaning |
| --- | --- |
| `occurrences` | Positions this source holds. |
| `distinct_assets` | The distinct images those positions decoded to. A static shot that decodes to one image ten times is one asset, so `occurrences - distinct_assets` (`repeated_within_source`) is repetition inside the source, not overlap. |
| `already_in_project` | Distinct assets an earlier source of any kind stored first, still images included. |
| `shared_assets` | Distinct assets that at least one **other sequence source** of the same project also holds a position of. |
| `shared_fraction` | `shared_assets / distinct_assets`. |
| `source_count`, `sources`, `omitted_sources` | The overlapping sources: at most five are named (`source_id`, `name`, `shared_assets`), most shared first, and the rest are only counted. |

This is a read of the occurrences the commit just wrote, so the clip is decoded once and a repeated
commit answers the same report. It is symmetric: when a later import overlaps an earlier source,
the earlier one reports the same sharing from then on. It looks only inside the project, so another
project's identical bytes are different assets and no name from another project appears.

A shared frame is not a claim that two clips are the same video. Two extractions of one clip can
share a few frames or none, and two different clips can share a few. Nothing is merged, reused,
renumbered or removed, and the earlier batches stay as they are; different extractions from one
video are a legitimate workflow, so the report is information, not a refusal. The reason it is worth
reading is the release split: identical bytes spanning two sequence blocks put those blocks in one
fold, which can move the folds away from the requested fractions. See [Keeping a sequence's
neighbours together](releases.md#keeping-a-sequences-neighbours-together) and preview the result with
[`release split-preview`](releases.md#previewing-a-split) before publishing.

A cancelled or failed import commits nothing and carries no report (`overlap` is `null` when
`cancelled`). The browser's video-import screen commits through `POST
/video-imports/{import_id}/commit`, which answers the batch as before and has no `overlap` field;
the report for its source is available through the SDK as `SourceService.overlap(source_id)`.

### Options

The meaning is the same everywhere; the spelling is not.

| | CLI | MCP `ingest` | REST | SDK |
| --- | --- | --- | --- | --- |
| Clip | a regular file path | one video file path | `file` part of a multipart upload | a path |
| Frames per second (default 1.0) | `--fps` | `fps` | `fps` | `extraction_fps` |
| Window start, seconds | `--start-seconds` | `start_seconds` | `start_seconds` | `start_seconds` |
| Window end, seconds (default: the clip's end) | `--end-seconds` | `end_seconds` | `end_seconds` | `end_seconds` |
| Ranges, seconds (several; instead of a window) | `--range START:END`, repeatable | `ranges` | `ranges` | `ranges` |
| Exact count in a range | `--range START:END@N` | `ranges[].count` | `ranges[].count` | `CountedRange` |
| Exact count over the whole clip | `--count N` | `sample_count` | `sample_count` | `sample_count` |
| Scale, percent 1-100 (default 100) | `--scale` | `scale` | `scale` | `scale_percent` |
| Batch name and group label | `--batch-name`, `--group-label` | `batch_name`, `group_label` | `batch_name`, `group_label` | `batch_name`, `group_label` |

`--start` on the CLI is the older flag that approves and starts the batch, which is why the window
is `--start-seconds` and `--end-seconds`. Every surface answers with `import_id`, `source_id`,
`batch_id`, `frame_count`, `materializer`, `cancelled` and `overlap`.

```bash
visionset ingest ./drive.mp4 -p road-signs --fps 2 --start-seconds 10 --end-seconds 70 --scale 50
```

### Several ranges, or exact counts

Both selections live in one import session and one batch.

**Ranges at a rate.** `--fps 1 --range 0:20 --range 30:40` samples 0-19 s and 30-39 s on the one
`k / fps` grid, and nothing between. Ranges are in seconds and half-open (the start is sampled, the
end is not). A missing end (`30:`) runs to the clip's end and a missing start (`:20`) begins at 0.
They are canonicalized as the browser's are: clamped to the clip, sorted, and overlapping or
adjacent ranges merged, so a grid point is never drawn twice. A range that is empty, reversed,
not finite or entirely outside the clip is refused. A window (`--start-seconds`, `--end-seconds`)
and `--range` cannot be combined. One ingest names at most 1000 ranges, in either mode.

**Exact counts.** `--range 0:20@20 --range 30:40@5` draws 20 samples from `[0, 20)` and 5 from
`[30, 40)`: 25 frame occurrences. `--count N` does the same over the whole clip. Sample `i` of `n` in
`[a, b)` is requested at `a + i * (b - a) / n`, computed exactly, and `b` is never requested. The
rules, each refused with a validation error rather than adjusted:

- every range carries `@N` or none does, and `--fps` is not given with counts;
- `--count` is not combined with `--range` or `--fps`;
- counted ranges are disjoint (adjacent is allowed), lie inside the clip, and are not clamped or
  merged, because that would change the count asked for;
- a count is a whole number of at least 1, and the totals respect the same frame limits as any
  session, checked before decoding.

As on the fps grid, the decoder draws the last frame presented at or before each requested time.
Each frame keeps both times: `requested_timestamp` is the asked-for time and `source_timestamp` the
presentation time of the frame drawn, which differ on a variable-frame-rate clip. Two requests that
land on the same frame, or a count the clip cannot supply with distinct frames, fail the ingest with
`VIDEO_DECODE_FAILED` and abort the session; no frame is repeated to reach a count. Identical
pixels in different frames are one asset with one occurrence per request, so counts are frame
occurrences, not unique assets. Positions are never compacted: a gap between ranges leaves
positions unused, and position order is time order. A count source has `extraction_fps` of `null`
and `sample_counts` in its provenance; the sampling policy version is unchanged. The same decoder
identity and request give the same frames; nothing is promised across decoders or versions.

With `group_by: "sequence"`, `block_size` on a count source is a number of positions at that
range's own spacing, not of seconds. Blocks keep each block in one fold but do not remove temporal
leakage: adjacent frames can still fall either side of a block boundary. See
[releases](releases.md#keeping-a-sequences-neighbours-together).

The browser's timeline offers several ranges at a common rate and no exact counts; exact counts are
a server-ingest capability and the browser UI for them is not provided.

The CLI prints the frame count, the batch and the decoder build on stderr and the batch id alone on
stdout. The SDK call is
`VideoIngestService(workspace, decoder).ingest(project_id, path, extraction_fps=..., ...)` (ranges and counts through `ranges=` and `counts=`) with
`decoder = visionset.video.default_decoder()`; `check(path, ...)` runs the pre-checks without
writing anything.

REST is `POST /projects/{project_id}/video-ingests`, upload only: there is no server path and no URL
parameter. Refusals made before a job exists are 404 `PROJECT_NOT_FOUND`, 500
`VIDEO_DECODER_UNAVAILABLE`, 422 `VIDEO_NOT_DECODABLE`, 422 `VALIDATION_ERROR` (a bad window, range, count, rate
or scale) and 413 `UPLOAD_TOO_LARGE` (a part over 4 GiB or a body over 16 GiB). Otherwise the
answer is 202 with a background job of type `video.ingest` and `Location: /background-jobs/{id}`;
poll it until `succeeded`, and `result` holds the six fields. `processed` and `total` count frames.
A blank batch name, a cut over the import limits or too many open imports fails the job with the
matching `error_code`. The uploaded clip is staged under the workspace's `uploads/.video-<id>/` and
deleted however the request or job ends. One whose job never ran - cancelled while queued, or
failed after a crash - is removed at the next video-ingest upload or server start, once no queued
or running job names it and it has been idle for ten minutes. Only the frames are kept.

### Authorization

- **CLI:** the path the person typed. A URL or protocol spelling (`http:`, `pipe:`, `concat:`,
  `file:`) or a FIFO or device is a usage error (exit 2).
- **MCP:** an explicit path argument that resolves, symlinks included, to a readable regular file.
  URLs, protocol spellings, FIFOs and devices are refused with `VALIDATION_ERROR` before anything
  runs; a directory is the folder ingest, as before.
- **REST:** upload only, so a token holder cannot make the server read an arbitrary file.

### Limits

The session's own limits (frames per import, pixels per frame, open imports per project) are
checked before decoding. Frames are streamed in chunks of 16. Decoding is bounded to 2 minutes plus
10 seconds per second of clip decoded; past that FFmpeg is killed and the ingest fails with
`VIDEO_DECODE_FAILED`.

### Cancelling

- **CLI:** Ctrl-C stops the decode at the next frame, aborts the import and exits 1 with
  `Cancelled: ...`. A second Ctrl-C interrupts at once; the import is still aborted.
- **MCP:** cancelling the call from the client does the same, and a `progressToken` receives frame
  progress. The adapter's time bound covers clients that cannot cancel.
- **REST:** `POST /background-jobs/{id}/cancel` stops at the next frame and aborts the import. A
  cancel that arrives after the last frame, while the import commits, can find the batch already
  made: the job reads `cancelled`, but its `result` has `cancelled: false` and the `batch_id`.

### Determinism

The same decoder identity (build and fixed settings) and the same options give the same frames and
hashes. Bytes are **not** promised identical across FFmpeg builds or versions, nor against the
browser's decoder; the `materializer` in the provenance says which one produced them.

### If FFmpeg is missing

Install it from the operating system's package manager (`sudo apt install ffmpeg`,
`brew install ffmpeg`, `winget install ffmpeg`) and check that `ffmpeg -version` reports 6.1 or
newer. For a copy outside `PATH`, set `VISIONSET_FFMPEG` and `VISIONSET_FFPROBE` to the full paths
of the two programs. Or import the clip in the browser, which needs none of this.

## A video import is a session, not a run

`IngestService.ingest` is one call because a directory can be listed and read to completion in
one process, one blocking pass. A video cannot be, for a reason that has nothing to do with
performance: **in a browser import the server never receives the clip.** The browser demuxes and
decodes it locally, one JPEG frame at a time, and posts each frame across however many requests that takes - which
means the work now has a *middle*, an arbitrary stretch of time between "here is what I am about
to send" and "that was all of it", and a single synchronous call has nowhere to put that. So
`VideoImportService` is a service of its own rather than a second branch in `IngestService`, with
its own lifecycle:

```
POST   /projects/{project_id}/video-imports    declare the clip, open the session   → VideoImportOut
POST   /video-imports/{import_id}/frames       stage a bounded chunk of frames      → VideoImportOut
POST   /video-imports/{import_id}/commit       every expected frame has arrived     → BatchOut
DELETE /video-imports/{import_id}              throw the session away               → 204
```

`start` is a **declaration**: `metadata` is what the client's own decoder read off the container,
taken as provenance rather than probed, because there is nothing here to probe it against. Its
`fps` is the rate the clip was *shot* at and is `null` for a variable-rate one, which has no
single rate; the rate it is being cut at is `extraction_fps`, and it is never put in the other's
place. What is
**not** taken on trust is `expected_frame_count` - the ranges and rate the caller declared are
canonicalized and counted server-side, the same `expected_frames` arithmetic
[sources.md](sources.md) describes, so "every frame arrived" at commit is a fact this process
computed rather than a client's claim.

`append_frames` decodes what it is handed, through the same `ImageProcessor` an image-directory
ingest uses - see [media.md](media.md) - so a frame that is not a JPEG is refused on the spot
rather than stored and discovered later. What it is checked *against* is the session's own
declaration: a frame must decode to the clip's width and height after `scale_percent`, the same
`scaled_dimension` arithmetic the materializer runs. Comparing a frame only with its own
descriptor would be circular, both halves being the client's, and would let a session declare one
geometry and hold assets of another. Those are display dimensions, so a clip the container rotates
needs nothing special, and a part is refused off its **weight** before any of that: the ceiling is
that geometry's own raster, which no honest encoding of it exceeds, and it is read off the handle
rather than after a decode. Parts are streamed, never read whole - `FRAMES_PER_REQUEST` bounds how
many arrive and never how big one is, and the multipart parser enforces it, so the part past the
cap is refused before it is spooled. It is also **idempotent by content**: the same ordinal carrying the same
bytes is an ordinary retry and writes nothing; the same ordinal carrying different bytes is
`FRAME_CONTENT_CONFLICT`, which a session cannot resolve on its own and has to be aborted and
restarted - and that adjudication holds under two genuinely concurrent appends at one ordinal,
where the unique index refuses the loser's insert and the re-read settles it.

**A frame's timestamps are derived from its ordinal, not read off its descriptor.** An ordinal is
a grid index, so the moment it names is `ordinal / extraction_fps` - a division the server does
out of the session's own provenance - and a `requested_timestamp` that is not that number
contradicts the ordinal it arrived beside. `source_timestamp`, when the client reports one, is the
presentation time of the sample actually drawn for that grid point, which is the last sample at or
before it, so one *after* the grid point could not have come from that sampling at all. Either
contradiction is `FRAME_TIMESTAMP_OFF_GRID` - refused rather than silently corrected, because
writing the derived number over the sent one would record a provenance nobody produced.

**The invariant the whole session exists to protect: nothing staged is a project `Asset` before
`commit`.** Between `start` and `commit`, frames sit in the blob store and in `video_import_frame`
rows that no listing, batch or dataset membership check can see. A closed tab, a crashed decoder,
an aborted session - every one of them adds no asset and no batch to the project, which is the
property an `IngestJob` never had to promise, because an ordinary ingest run is one
process's one pass and either completes or leaves a job stuck at `running` with whatever it had
already written. `commit` is the single moment that changes: it refuses with
`VIDEO_IMPORT_INCOMPLETE` while any expected ordinal is still missing, and otherwise turns every
staged frame into an asset, writes one frame occurrence per staged frame (including a frame whose
bytes deduplicated onto an existing asset), attaches the assets to a batch, and marks the session
`committed` - all in one transaction, and idempotent, so a retried commit answers the batch the first one made rather
than making a second. The batch is the draft `start` was given as `batch_id`, or one created here
named by `batch_name` and failing that after the clip; a target that was approved or deleted while
the clip decoded is refused - `BATCH_NOT_EDITABLE`, `BATCH_NOT_FOUND` - rather than replaced with
a batch nobody chose. The staged rows go at commit, exactly as they go at abort: they are assets
now, and a terminal session's frames are rows nothing will read again.

`abort` throws a session away: its frame rows go with it, its blobs do not (content-addressed, and
an orphan one is unreachable rather than wrong, the same policy an ingest that refuses a file after
storing part of it already lives with), and the `VIDEO` source it declared stays for the moment,
because aborting does not un-declare that somebody offered this clip. An `abort` that arrives while
a `commit` is running has one winner: if the commit finishes first, the abort is refused with
`VIDEO_IMPORT_NOT_OPEN` and the batch stands.

**A session is a row somebody can ask for, so two bounds sit on `start`.** A project may hold only
so many sessions `open` at once - `TOO_MANY_OPEN_VIDEO_IMPORTS` past that, resolved by committing
or aborting one - and a declaration whose *selected cut* holds more frames than a session may
stage is `VIDEO_IMPORT_TOO_LARGE`, which is how a duration and a rate that are each individually
in bounds are caught. It is the count over the canonical ranges and never the clip's own grid, so
a long recording with a short selection is an ordinary import and narrowing one genuinely lifts
the refusal. A declared frame geometry no decoder here could open is refused too, which is also
what keeps the per-part weight ceiling a number rather than whatever a caller declared. The same call sweeps what was genuinely abandoned: a session neither
committed nor touched for a day is deleted *through its source*, which cascades the session and
every frame staged under it away together. Deleting the session alone would leave one `VIDEO`
source per abandoned attempt behind forever, which is the same unbounded growth one table over. A
committed session is never swept - its source is the provenance of assets somebody is annotating.

## Profiling an attempt

`IngestProfileService` tells what one attempt was offered, read and added. An attempt is an ingest
job or a video import, and `attempt(id)` takes either id. Its `kind` says which. It only reads: it
writes nothing, queues nothing and decodes nothing.

Over REST it is `GET /ingest-attempts/{id}/profile` and `GET /ingest-attempts/{id}/inputs`, on the
CLI `source ingest-profile` and `source ingest-inputs`, and on MCP `get_ingest_profile` and
`list_ingest_inputs`. The profile of the batch an attempt filled is
[separate](batches.md#profiling-a-batch).

An **entry** is what the source offered: a file of a folder, or a frame of a clip. An **item** is
one image or scan that an entry decoded to. One animated file is one entry and many items. A
**unique asset** is one content.

| `entries` | What it counts |
| --- | --- |
| `offered` | the entries the source offered; for a video, the frames the import expected |
| `processed` | the entries dealt with; for a video, the frames received |
| `read` | the entries that could be read; for a video, the frames received |
| `failed` | entries that could not be read, also split into `unsupported`, `corrupt` and `unreadable` |
| `skipped` | entries that are not a regular file, such as a subdirectory |

For a completed folder run, `offered` is `read + failed + skipped`. A video import has no failed
or skipped entries.

| `items` | What it counts |
| --- | --- |
| `total` | the items read: `new + reused + repeated` |
| `new` | first item of content that the attempt created an asset for |
| `reused` | first item of content that the project already held |
| `repeated` | an item whose content the same attempt had already read |
| `unique_assets` | `new + reused` |
| `assets_deleted_since` | how many of those assets have been deleted since |

Entries and items do not have to match, because one entry can hold many items. `occurrences` counts
the frame positions the video source keeps now. A folder has none, and the profile says so with a
reason.

**The inputs are listed exactly.** The items read come first, in the order read, with their name,
position, outcome and asset id. The entries that were not read follow, with their name, failure
kind and reason. A name is never a path on the server. An item whose asset was deleted has no asset
id. `outcome` keeps one of `new`, `reused`, `repeated`, `failed` or `skipped`. A page holds 50
lines by default and at most 200, from `offset`.

**What was not recorded is null, never zero.** Items are recorded when an attempt completes, or
when a video import is committed. Until then, and after a failed run or an aborted import,
`items.recorded` is false with `not_recorded_reason: not_finished`. An attempt that finished before
items were recorded says `older_run`. Every item count is then null, and the inputs list only the
entries that were not read. A completed run that read nothing is recorded with zeros. An aborted
import keeps no count of the frames it received, so `processed` and `read` are null with a reason.

**A resumed run is profiled as its last attempt.** An asset that the failed attempt had already
stored counts as `reused`. An [imported labeled dataset](import.md) leaves no attempt, so only its
[batch](batches.md#profiling-a-batch) can be profiled.

## In the browser

Open **Add images** from the project to upload stills, point-cloud scans, or a video clip.
Directory uploads use `useIngestRun`. Video imports use `useClipImport` to inspect the clip,
set its ranges, rate, and scale, then decode and upload its frames. The browser uses
`@visionset/media` to inspect the clip before sending any frames.

Point-cloud scans take the directory path too. The dialog routes a drop by file extension,
case-insensitively: when every file is `.pcd` or `.ply` it is a scan upload, and a drop that mixes
scans with other files is refused in the dialog, asking for the scans to be added separately,
because one source holds one kind. A scan upload needs a **frame** - `lidar_flu`, `camera_rdf` or
`lidar_rfu` - and none is preselected: it cannot be read from the files, so **Upload N scans**
stays disabled until one is chosen. Whether each file really is a scan is not
judged here; its header is read at ingest, and a file that is not one is reported in the run as
any other unreadable item is. Registering and launching are the same two calls images make, and
the run is shown the same way. A registration the server refuses still leaves
the uploaded files staged under `<workspace>/uploads/` - that is the staging posture every upload
has, not a leak; see [api.md](api.md#conventions) and [sources.md](sources.md#over-http-a-directory-is-an-upload-a-clip-is-never-one).

A clip `@visionset/media` can open gets a preview player and a timeline: dragging on it selects
one or more **clip ranges**, half-open stretches the import will read. The selection is stored
canonically — clamped to the clip, sorted, overlapping and touching ranges merged, a full cover
collapsing to the empty selection — on exactly the arithmetic `sources.md` describes, ported so a
frame count computed here matches what the server would derive from the same ranges. A clip the
browser's decoder refuses - no video track, a container it cannot parse, a codec `VideoDecoder`
will not touch, or a browser missing WebCodecs entirely - surfaces one of `VideoRefusal`'s
closed set of reasons rather than a generic failure, and starts no import at all.

Directory ingest shows the progress count and groups issues by `IngestFailureKind`. It offers
**Resume** when a run has failed. See [the Add images dialog](browser-workflows.md#the-add-images-dialog-and-the-order-the-domain-forces).

Video import shows how many frames the session has received and commits automatically after the
last frame is uploaded. Use **Cancel import** to stop an in-progress import before the commit.
To retry a stalled import, cancel it and start a new session. After a successful import, the
dialog can take you to batch approval or open the resulting batch.

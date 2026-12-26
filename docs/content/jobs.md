# Jobs

A job covers a subset of the assets in an approved batch and tracks each asset's progress.
`BatchService.approve` creates the jobs. Use `JobService` to start a job, record progress, or
complete it. The same labels can appear on an asset in multiple jobs. Each job keeps its own
progress for that asset.

```python
from visionset.kernel.domain import AssetProgress
from visionset.kernel.services import BatchService, JobService, WorkspaceService

with WorkspaceService.open("./road-signs") as workspace:
    batches, jobs = BatchService(workspace), JobService(workspace)
    batch = batches.list(project.id)[0]  # approved and started

    for job in batches.jobs(batch.id):
        jobs.start(job.id)
        for asset in jobs.next_pending(job.id, 20):
            jobs.mark(job.id, asset.id, AssetProgress.ANNOTATED)
        jobs.complete(job.id)

    batches.complete(batch.id)  # derived from the jobs above
```

## Two machines, both tables

Both live in `kernel/domain/task.py`; the service consults them and never restates them.

```
pending ──start──> in_progress ──complete──> completed
```

The job's own lifecycle is one-way, like its batch. A completed job asserts that every asset
in it was dealt with, and reopening one would leave the batch's completion - which is derived
from these - quietly out of date.

Underneath it, each asset moves through `ASSET_PROGRESS_TRANSITIONS`:

| From | Can become | Why |
| --- | --- | --- |
| `unannotated` | `annotated`, `skipped`, `pre_labeled` | It was labeled, marked reviewed with nothing to label (a negative sample - see [annotations.md](annotations.md#a-frame-can-be-reviewed-and-hold-nothing)), decided against, or a model wrote unjudged labels onto it. |
| `pre_labeled` | `annotated`, `unannotated`, `skipped` | A person's edit took it over; its last label was deleted; it was decided against. |
| `annotated` | `unannotated`, `skipped`, `review_pending`, `pre_labeled` | Its last annotation was deleted; it was decided against after all; it was submitted; the acceptance that took it over from `pre_labeled` was undone. |
| `skipped` | `unannotated` | The decision was reversed while the job is open. |
| `review_pending` | `annotated`, `accepted` | A reviewer sent it back, or took it. |
| `accepted` | *nothing* | Acceptance ends the asset’s workflow in this job. |

Anything outside the table raises `InvalidTransition`, naming what the asset *can* become.

`mark` rides every edge of that table but one: it cannot move an asset **into** `pre_labeled`.
That state says a model wrote labels nobody has judged, and only the labels can make it true -
an unjudged write (a pre-label run), an acceptance undone down to the labels it found, or a batch cut over an asset whose labels are all
model-made ([batches.md](batches.md)) - so `mark` reads `MARK_TRANSITIONS` - the same table without that entry
edge - and refuses it with `InvalidTransition` on every surface (#953).

### Six of those edges are derived from the annotations

Progress is still deliberately not the annotations - the paragraph at the top of this page
holds. Six edges above are still consequences of a write, not of `mark`: writing the first
annotation on an untouched asset moves it `unannotated → annotated`, and deleting its last one
moves it back - the ordinary pair, made by `AnnotationService.add`, `update` and `delete`. A
third, made by `AnnotationService.enter_unreviewed`, moves an `unannotated` asset straight to
`pre_labeled` when a model's labels land on it unattended. A replacing pre-label run writes onto
a `pre_labeled` frame and leaves it `pre_labeled` — staying is not an edge — or, finding nothing,
returns it to `unannotated` by the same deleting edge. Two more are the same shape one
state over: a person's first edit on a `pre_labeled` frame takes it over, moving it to
`annotated`, and deleting its last label returns it to `unannotated` - both made by the same
`add`, `update` and `delete`, not a new door. The sixth,
`annotated → pre_labeled`, is an acceptance undone; an undo that empties the frame before putting a
label back rides `unannotated → pre_labeled` instead. See
[annotations.md](annotations.md#undoing-an-acceptance-returns-the-frame-to-review). All six commit in the same transaction as the
write that causes them, so no caller has to remember to `mark` after labeling.

The other three states are the ones no annotation write can justify by itself. `skipped` means
somebody chose not to label this; `accepted` means a reviewer took it; `review_pending` means a
person submitted this for review. A box being drawn or erased contradicts none of them, so `mark`
stays their only door. The rule underneath every write-derived edge is `progress_after_annotating`
in `kernel/domain/task.py`; see [annotations.md](annotations.md).

### ...and the other three refuse the write outright

```python
WRITABLE_PROGRESS  # {unannotated, annotated, pre_labeled}
```

`AnnotationService.add`, `update` and `delete` all consult this, beside the batch gate. An asset
in any of the other three answers `AssetNotWritable` (409 `ASSET_NOT_WRITABLE`), naming the state
it is in.

Storing the label and leaving the progress alone was the older answer, and it was worse than it
looked. Nothing told the writer their work had gone nowhere - and for `skipped` it went further
than nowhere: `PROMOTABLE_PROGRESS` leaves that state out, so the labels were accepted, kept, and
then **silently dropped at promotion**. The refusal is what makes that unreachable.

The remedy is the transition table. `skipped → unannotated` is the take-it-back edge, so a skip
reversed while the job is open makes the asset writable again. `accepted` has no exit at all, by
design, which is why correcting accepted work means a new batch rather than a progress move.

### ...and so does a job that has already finished

```python
OPEN_JOB_STATES  # {pending, in_progress}
```

The third gate, and the one that arrived last (#439). `JobService.complete` does **not** complete
the batch - `BatchService` derives that separately when asked - so the ordinary state of a
finished job is *inside a batch that is still open*. The batch gate therefore had nothing to say
about it, and until this existed a completed job went on accepting labels and progress moves: the
word "finished" describing nothing, and work landing where nobody would look for it.

`AnnotationService.add`, `enter_unreviewed`, `update` and `delete` consult it, and so does
`JobService.mark`; all five answer `JobFinished` (409 `JOB_FINISHED`). Reads are untouched -
`AnnotationService.for_asset` passes no gate but membership, because a viewer over finished work
has to be able to show it.

The remedy is not a move. `JOB_TRANSITIONS` gives `completed` no way back, by the same
forward-only argument a completed batch is immutable by, so correcting finished work means a
correction batch.

Three gates, three questions: `BatchNotInAnnotation` says nobody opened this batch, and its
remedy is to start it. `JobFinished` says this job inside an open batch is over, and it has no
remedy - a batch is partitioned into jobs that finish at different times, and the first to finish
freezes its own frames while its neighbours carry on. `AssetNotWritable` says this asset inside an
open job is done being labeled.

### Marking a state it is already in is a no-op

```python
jobs.mark(job.id, asset.id, AssetProgress.ANNOTATED)
jobs.mark(job.id, asset.id, AssetProgress.ANNOTATED)  # fine, changes nothing
```

One exception writes: marking `annotated` a frame that an acceptance settled is a person standing
behind all its labels, so [undoing the acceptance](annotations.md#undoing-an-acceptance-returns-the-frame-to-review)
no longer returns it to `pre_labeled`.

Progress is a marker driven by what annotators do, and re-stating it is not a move. This is
deliberately unlike `BatchService.approve`, where a second call would re-partition the batch.

`mark` is one method rather than five intent-named ones because `MARK_TRANSITIONS`, derived from
the table, is the whole of what is legal, and a second spelling of it would only drift. Friendlier wrappers belong on the
surfaces - a CLI `visionset job skip` would map onto this.

## Two writers on one job, and what a success means (#302)

A person annotating while an MCP agent works the same job is the ordinary case here, not an
edge one - so it is worth saying exactly what the kernel promises about it.

**A write that returns has happened.** It is not "was attempted", and it is not "was legal when
it was decided". That was not true before: `mark` read the whole `AnnotationJob`, changed one
entry of `progress`, and wrote the entity back - and `Repository.update` replaces a whole row.
Three overlapping moves over *different* assets of one job each read the same map, each wrote
back its own copy of it, and the last one won. Three successes, one asset moved, nothing
refused anywhere. SQLite's single writer does not prevent it: serializing the *writes* is not
serializing read-modify-write, and pysqlite defers `BEGIN` to the first write, so none of those
reads is inside a transaction at all.

Two things close it, and they are different halves:

- **Progress is written one asset at a time**, through `UnitOfWork.set_asset_progress` - the
  port's one write that is not a repository, for the reason `batches_holding` is a read
  that is not. Two moves over different assets are two rows and cannot conflict at all.
- **The write is guarded on the value the move was decided against**, in the same statement that
  writes it. There is no version column: the contended datum *is* the progress, so a version
  would only be a second name for it. A guard that fails raises `StaleWrite`, naming both the
  state the caller read and the state that is actually there, so a re-read and a resubmit is the
  entire remedy.

`StaleWrite` is not `InvalidTransition`, and the difference is worth keeping: that one means the
move is not in the table at all, this one means it was in the table from where the caller read
and the state has moved since. A losing writer whose target is *already stored* is not refused -
the no-op rule above does not stop meaning what it means because somebody else got there first.

Writing labels takes the same guard, for the same reason: `AnnotationService` moves progress
through `progress_after_annotating`, and two annotators labeling two assets of one job used to
put back each other's progress. That service is all-or-nothing, so a guard that fails there rolls
the labels back with it - which is the honest outcome, since the move they implied was derived
from a state nobody is in.

The job's own `state` takes the same guard: `start` and `complete` write through
`UnitOfWork.set_job_state`, which updates only the `state` column and only if it is still what
the call read. A job that was completed while one of them was deciding is not reopened; the call
raises `StaleWrite`.

A guard on the row a call writes cannot see a row it only read, so the two decisions that span
rows are held explicitly. Once its own checks pass, a write into a job - `mark` and every label
write - rewrites the job's state onto itself, guarded, which takes the write lock on a job
confirmed open; a `complete` that committed in between makes it raise `JobFinished`. A `mark` that
changes nothing returns before that and takes no lock, and so does an `add` of no labels.

**Starting a job inside the write.** `JobService.starting_on_write(job_id)` is a context manager
for a surface that starts a job on its caller's behalf (MCP does; REST and the CLI keep an explicit
`start`). Inside it, the guarded write above moves the named job from `pending` to `in_progress`
instead of onto itself, through the same `JOB_TRANSITIONS` edge, and `complete` makes both hops in
its one transaction. The start therefore commits or rolls back with the write: a refused write -
an unknown annotation id, an asset whose labeling is over, a closed batch, an unsettled
`complete` - leaves the job `pending`. The handle's `started` turns `True` only once a transaction
that made the move has committed; a job another caller started first reads `False`, and a
`completed` one is refused by `JobFinished` as above. The seam is scoped to the calling thread or
task and ends with its block. `complete` re-reads the progress after
its own guarded write, under that lock, and raises `JobNotComplete` if an asset was moved back
in the meantime. Either way a completed job never holds an unsettled asset.

A consequence worth stating: **no write of a job touches its assets' progress.** The state write
changes one column and never rebuilds the per-asset rows from the map it read.

## What a job and an asset say they allow

`JobOut` and `BatchAssetOut` carry `allowed_actions`, derived in
`kernel/domain/capabilities.py` from the tables on this page.

**Every job action needs the batch open.** `JobService` runs `require_open_batch` before it
consults `JOB_TRANSITIONS`, so a `pending` job inside an `approved` batch declares *nothing* even
though the table alone would call it startable. That dimension is exactly what a client
re-deriving the rules from `JOB_TRANSITIONS` would drop. `complete` is refined by
`SETTLED_PROGRESS` as well, which costs nothing: a job carries its own per-asset map.

`start` and `complete` are the two that move the job. **`pre_label` is the third, and it moves no
state at all**: a job that is `pending` or `in_progress`
(`OPEN_JOB_STATES`) inside an `in_annotation` batch declares it, and a `completed` job declares
nothing whatever its batch is. It is the declaration behind
[pre-labeling](batches.md#pre-labeling) — a run is over one job's assets, so the job is what
offers it — and it is declared from those two states alone, on `BatchAction.PRE_LABEL`'s
precedent: whether
the local runtime is installed and whether the pinned schema has a class a detection can land on
are not facts about the job, and hiding the control on either ground would leave those refusals
nowhere to be shown. A job also holds **at most one live run** (`queued` or `running`): an
equivalent request joins it and a different one is refused `PRE_LABEL_RUN_CONFLICT`, so the
declaration says the job *may* be asked, not that nothing is already running
([the rule](architecture/backend/jobs.md#one-live-pre-label-run-per-job)).

A settled run's recorded result also carries its `statistics`, the annotations it committed per
class with the model's own confidence, and a result recorded before they existed carries none, which
reads as unavailable rather than zero ([what a run reports](batches.md#pre-labeling)).
`JobOut.pre_label_run` does not publish them.

While a run is `running`, `JobOut.pre_label_run` also names its **`owner`**, the process holding
it, and **`owner_liveness`**, what could be proven about that process here: `alive`, `gone` or
`unknown`. A run whose owner is gone is settled by the next launch or server start, and so is a
server's dispatched run reading `unknown`. An inline run reading `unknown`, on another machine,
behind a refused probe or tagged with no start time, is settled only by an **explicit
abandon** scoped to that run id and owner and confirmed by a person. It leaves the row `failed`
with `PRE_LABEL_RUN_ABANDONED`, kills nothing, keeps every frame the run entered, and fences the
old run so that it writes nothing more
([ownership and recovery](architecture/backend/jobs.md#run-ownership-recovery-and-the-fence)).

**Per asset, inside an open job in an `in_annotation` batch:**

| Progress | Declares |
| --- | --- |
| `unannotated` | `annotate`, `observe`, `skip` |
| `pre_labeled` | `annotate`, `skip`, `confirm` |
| `annotated` | `annotate`, `observe`, `skip`, `submit_for_review` |
| `skipped` | `restore` |
| `review_pending` | `accept`, `return_to_annotator` |
| `accepted` | *nothing* |

Anywhere else - a draft, an approved batch, a completed one - every asset declares nothing,
because nothing may be written into a batch nobody opened or one that has closed. **A finished
job empties the column the same way**, inside a batch that is still open: `asset_actions` reads
`OPEN_JOB_STATES`, so the table above is what an asset says while its job is `pending` or
`in_progress`, and `completed` is *nothing*, whatever the progress column would otherwise allow.

`annotate` is not a progress move: it is the right to add, change or remove labels, which is
`WRITABLE_PROGRESS` and the two lifecycle gates together. The six others each name one edge of
`ASSET_PROGRESS_TRANSITIONS`. Six legal edges are derived rather than listed beside a name. The
first two are `unannotated ↔ annotated`, the pair an annotation appearing or disappearing makes on
its own. Three more are the same shape one state over: `unannotated → pre_labeled` is what a
model's unattended write makes in the same transaction as its labels, `pre_labeled → annotated` is
a person's edit taking the frame over, and `pre_labeled → unannotated` is that edit deleting the
model's last label. The sixth, `annotated → pre_labeled`, is an acceptance undone. Five of the six have no name at all, and nobody clicks them: they are the
consequence of `annotate`, which is declared on both `unannotated` and `pre_labeled`, and the entry
edge into `pre_labeled` is the consequence of a job-level pre-label action rather than a
per-asset one. `pre_labeled → annotated` is the one edge with two ways to ride it:
an edit, which is derived like the other five, and `confirm`, which a person clicks to keep a
model's labels as the frame's own without editing them - labels exist either way, the marker
records judgment. Offering any of the other five as a control would mean changing a marker while
the labels stay put.

`observe` is not a progress move either: it is the right to add one of the asset's labels to a
[track](annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks), which is
`annotate` less the progress states `ASSET_WITHHOLDINGS` names for it. Today that is `pre_labeled`,
whose model output a replacing pre-label run deletes without asking. **A writable asset says why it
withholds an action**: `BatchAssetOut.withheld_actions` lists each refusal code with the actions it
withholds, so a `pre_labeled` asset carries
`[{"code": "ASSET_NOT_JUDGED", "actions": ["observe"]}]` and an observe sent anyway is refused with
that code, read from the same table. The list is empty wherever `annotate` is not declared: there
the asset is read-only, and the batch, the job and the progress already say why.

A **keyframe** is not an action: it is a read of an annotation on an asset whose progress in this
job records that a person judged its labels, so it is never declared on an asset. `KEYFRAME_WITHHOLDINGS`
names the progress states that refuse it and the refusal: `unannotated` and `pre_labeled` are
`ASSET_NOT_JUDGED`, `skipped` is `ASSET_NOT_WRITABLE`, and `annotated`, `review_pending` and
`accepted` qualify. The rule is about this job's progress at the time of the read: another open
batch holding the same asset can still change its labels afterwards, and a fresh read through
this job can then return a label nobody judged. A consumer detects that by comparing the
annotation id and the `revision` it stored, since the revision alone does not cover a
replacement with the same content; the comparison is a read, so it narrows the window and does
not remove it. See
[Keyframes](annotations.md#keyframes-a-judged-annotation-at-an-occurrence).

`observe` is a right the batch, the job and the progress grant, **not a promise that the asset is a
position of a sequence**: a still of an image directory or a point-cloud scan declares it too, and an
observe there is refused for what the asset is, as the track rules say.

## Settled, not terminal

```python
SETTLED_PROGRESS  # {annotated, skipped, accepted}
```

`complete` refuses while any asset is outside that set, with `JobNotComplete` naming how many
are outstanding and in which states.

The set is named for what it means - *does not block completion* - rather than "terminal",
which would be a lie: an `annotated` asset still has three moves left. What it does not have is
outstanding work. `unannotated` blocks because the labeling has not happened; `review_pending`
blocks because the review has not.

Review is optional. An `annotated` asset counts toward job completion. If you submit it for
review, it must move back to `annotated` or forward to `accepted` before the job can complete.
In the browser, the job review's tile for a frame offers **Submit for review** or **Accept** when the
asset allows the action.

**A reviewer's "no" is `return_to_annotator`**, the `review_pending → annotated` edge. It keeps
every label and makes the frame writable again; while the frame waits in `review_pending`, every
label write is refused with `ASSET_NOT_WRITABLE`. The browser offers it as **Return to annotator**
on the job review's tile for a frame that declares it.

**A pre-label has no reject verb.** `pre_labeled` declares `annotate`, `skip` and `confirm` and
nothing that discards: rejecting a model's labels means deleting them, and deleting the last one
returns the frame to `unannotated`. A frame in that state is not a reviewed negative; it still
blocks the job until a person marks it `annotated` (reviewed, nothing to label) or skips it.

### Confirming a job's pre-labeled frames in bulk

`JobService.confirm_pre_labeled(job_id, min_confidence=None)` keeps a model's labels on every
`pre_labeled` frame of one job, in one transaction. Each frame rides the `confirm` edge
(`pre_labeled → annotated`), the same move a person makes on one frame; nothing lands `accepted`,
which is a reviewer taking submitted work, so **this is not a review and records none**. The
labels are not touched and keep `provenance: "model"`, their `model_ref` and their confidence.

**It skips human review, and says so where the frame is listed.** Every row it moves is stamped
`bulk_confirmed` in the same guarded write as the move, and `BatchAssetOut.bulk_confirmed` reads
true until the frame's next move, which clears it. The mark says that this call moved the frame;
its absence does not prove that somebody looked, since a script looping `job mark` over the same
frames records nothing of the kind. The confirmation still counts as a
person's confirmation for the cross-batch rule in
[batches.md](batches.md#pre-labeling): somebody chose to stand behind those labels. Why the record
is a per-frame mark rather than a new progress state is in
[A bulk confirmation is recorded as one](architecture/decisions/a-bulk-confirmation-is-recorded-as-one.md).

`min_confidence` confirms only frames whose every model label scores at or above it. A frame
carrying a model label with no score is passed over, because no threshold vouches for it. A
`pre_labeled` frame with no label at all, or with a label a model did not write, is passed over
whatever the threshold: a person's edit in another open batch can leave one there, and confirming
it would record a reviewed negative, or a person's label, nobody judged in this job. The
answer, `PreLabelConfirmation`, names the frames it confirmed and counts the ones a threshold left
`pre_labeled` (`below_threshold`, `unscored`, `not_model_labeled`). A job with nothing `pre_labeled` confirms nothing and
is not refused. A completed job is `JobFinished`, a batch not `in_annotation` is
`BatchNotInAnnotation`, and a frame that moved under the call is `StaleWrite` with nothing
confirmed.

## Completing a job does not complete its batch

`BatchService.complete` derives that from its jobs when asked. Cascading upward from here would
put the batch's machine in two places, and the two would eventually disagree. The end of the
snippet above is the whole loop: finish the jobs, then ask the batch to close.

The other way round is the batch's call, not this service's: `BatchService.finish` closes every
unfinished job and then the batch in one transaction, once every asset is settled - starting a
`pending` job and completing it through `JOB_TRANSITIONS` as `start` then `complete` would. A
script that settles assets in bulk and never opens a job needs only that one call. See
[Finishing closes the jobs and the batch together](batches.md#finishing-closes-the-jobs-and-the-batch-together).

## Work only happens inside an open batch

Every write here requires the job's batch to be `in_annotation`, else `BatchNotInAnnotation`.
Before that the batch is still being curated or has only just been approved; after it, the work
is closed.

`AnnotationService` raises the same error for the same reason - writing an annotation into a
job whose batch is not open is the same refusal, and one error for it beats two. It does not
restate the check either: `JobService.require_job` and `JobService.require_open_batch` are
public and take a unit of work, so the caller runs them inside its own transaction and there is
one ladder from job to batch rather than two that can drift.

## `next_pending` is ordered, and the order is stored

```python
jobs.next_pending(job.id, 20)  # the next 20 assets waiting to be labeled
```

Only `unannotated` assets: this answers the annotator's question, and `review_pending` is
waiting on a reviewer, not on a labeler. It returns fewer than asked when fewer remain, nothing
at all once the job is done, and raises `ValueError` if asked for zero or fewer.

Order is the batch's own asset order, which is ingest order, and it is **stored** -
`annotation_job_asset.position`, the same shape `batch_asset` already used. Before that column
existed the round trip happened to work, because the whole child collection is rewritten on
every save; that was an accident, not a contract, and "stable across calls" needs a contract.
Marking one asset in the middle does not reshuffle what is left.

## Progress aggregation is derived

```python
jobs.job_progress(job.id)
jobs.batch_progress(batch_id)
jobs.project_progress(project_id)
```

All three return a `dict[AssetProgress, int]` with **every** state as a key, including the ones
nobody is in - a caller charting progress should never have to guard a lookup. Nothing is
stored; each call recounts.

The project-level walk goes batches → task groups → jobs, because the persistence port has no
cross-table query: `Repository.list` takes a single `parent_id`. That is N + 1 reads,
deliberately - see [persistence.md](persistence.md). When it starts to cost, the fix is a
method on the port, never a SQLAlchemy import in a service.

## At a terminal

```bash
visionset job list --batch "$BATCH"
visionset batch assets "$BATCH" --job "$JOB" --progress pre_labeled
visionset job start "$JOB"
visionset job next "$JOB" -n 50
visionset job mark "$JOB" "$ASSET" --progress annotated
visionset job confirm-pre-labeled "$JOB" --min-confidence 0.5
visionset job progress "$JOB"
visionset job pre-label "$JOB" "$CONNECTION"
visionset job abandon-pre-label "$JOB" --run "$RUN" --owner "$OWNER"
visionset job complete "$JOB"
```

Each is one `JobService` call, save `pre-label`, which calls shared inference inline because a
terminal has no dispatcher to claim a queued run - `visionset batch pre-label`'s pattern, one
level down, and the one command here that writes labels rather than recording that somebody
else did ([`visionset annotation`](cli.md#visionset-annotation) writes them from a payload). `next` and `mark` are what make the lifecycle drivable from a script
at all - a batch cannot be completed until every asset has settled, and nothing else settles one.
`job next` offers only untouched assets, so the ids of `pre_labeled`, `skipped` or
`review_pending` ones come from `batch assets --progress`. `job confirm-pre-labeled` settles every
`pre_labeled` asset of a job at once, unseen, as
[above](#confirming-a-jobs-pre-labeled-frames-in-bulk): it prints how many it confirmed, and with
`--json` the `PreLabelConfirmation` document.
`JobService.mark`'s own docstring invites the second by name. `job abandon-pre-label` settles a
running run whose owner cannot be shown alive. `--run` and `--owner` are `pre_label_run.job_id`
and `pre_label_run.owner` from `job list --json`, exactly as read. It prints both and asks first;
`--yes` skips the question, and declining refuses `CONFIRMATION_REQUIRED`.

**`--progress annotated` records that somebody labeled an asset and writes no label.** Labels come
from `pre-label`, `inference accept` or `visionset annotation`. A release published off a batch driven only with
`mark` carries `annotation_count: 0`, and its manifest honestly says so.

`--progress` offers only the states `mark` can land, read off `MARK_TRANSITIONS`, and its help
lists the legal moves from each state off the same table, so `accepted` is shown reachable only from
`review_pending`. A wrong value exits 2 listing every legal one, and `job progress`'s columns are read off the same enum - a sixth state cannot be silently
missing from the table. `-n` carries `min=1`, because `next_pending` refuses a non-positive count
with a bare `ValueError`.

Jobs and assets are addressed by **id only**: neither has a name, and both ids come off the previous
command's stdout.

## Over HTTP

The [API](api.md) is this service, one route per method.

```
GET  /jobs/{id}                                   → 200 JobOut
GET  /jobs/{id}/progress                          → 200 ProgressCounts
POST /jobs/{id}/start                             → 200 JobOut
POST /jobs/{id}/complete                          → 200 JobOut
GET  /jobs/{id}/next?n=                           → 200 AssetPage (`n` defaults to 10, as `count` and `-n` do)
PUT  /jobs/{id}/assets/{asset_id}/progress        → 200 AssetProgressOut
POST /jobs/{id}/confirm-pre-labeled               → 200 PreLabelConfirmationOut
POST /jobs/{id}/pre-label                         → 202 BackgroundJobOut, Location: the row
POST /jobs/{id}/pre-label/abandon?confirm=true    → 200 JobOut
```

`POST /jobs/{id}/pre-label` is the launch [pre-labeling](batches.md#pre-labeling) describes,
over this one job: 202 with the `annotation.pre_label` row to poll and a `Location` header naming
it, or that row's id again where a run for this job is already queued or running. A `completed`
job is refused with 409 `JOB_FINISHED` rather than passed over — naming one job is a decision to
run it — and a job whose batch is not `in_annotation` is 409 `BATCH_NOT_IN_ANNOTATION`. The batch
and project launches fan the same row out over open jobs; there is no `GET /jobs/{id}/pre-label`,
because the plan is a property of the batch's pin and the model, and
`GET /batches/{id}/pre-label` answers it for every job of the batch alike - and for a draft, which
has no jobs yet, provisionally against the active schema.

`POST /jobs/{id}/pre-label/abandon` takes `{"run_id", "owner"}`, the running run's `job_id` and
`owner` as `JobOut.pre_label_run` showed them, and answers the job with that run settled. It
refuses 409 `PRE_LABEL_RUN_STALE` when the run named is no longer the job's running run under that
owner, 409 `PRE_LABEL_RUN_OWNER_ALIVE` when the owner is provably running on this machine (cancel
it instead), and 409 `CONFIRMATION_REQUIRED` without `confirm=true`. Like every gate, `confirm` is
a query parameter, never a body field. MCP has no tool for it.

`JobOut` carries **`batch_id`**, which an `AnnotationJob` does not: the model records only its
task group, and a client holding a job id would otherwise have no route to the schema version
its work is judged against. `JobService.batch` is the read behind it. `task_group_id` is
deliberately absent - no route reaches a task group, so publishing the id would be contract
surface that could never be removed.

It also carries **`pre_label_run`**, this job's most recent pre-labeling run - live or settled,
`null` where none ever ran, and passing over a run that
[had nothing to do](batches.md#pre-labeling) - so a reload, a second tab or a run launched at a terminal is read
off the job rather than off an id some component happened to keep. `PreLabelRunOut` names both
ids: `annotation_job_id` is the job the run is over, `job_id` the queue row to poll.

`ProgressCounts` is five named integers plus a total rather than an open map, so a generated
client gets a real type instead of a `Record<string, number>`. Every state is a field, including
the ones nobody is in.

`n` carries **`ge=1` in the signature**, and that is load-bearing rather than tidy: this service
refuses a non-positive count with a bare `ValueError`, which is outside the `VisionSetError` tree
and would reach the API's catch-all handler as a **500**. The bound makes it unreachable, the
same job `gt=0` does for a source's `extraction_fps`.

One route sets progress rather than five intent-named ones, because
`ASSET_PROGRESS_TRANSITIONS` is the whole of what is legal and a second spelling of it would
drift. An asset the job does not carry is a **404** here, where the id is a path segment; the
same error is a **422** when it arrives inside an annotation body.

## Who is working a job

A job can carry an **assignee** — a plain name, set or cleared over
`PUT /jobs/{job_id}/assignee` with `{"assignee": "Dana Reyes"}` or
`{"assignee": null}`. It is coordination metadata, not access control:
VisionSet has no identity model, so nothing checks that the person writing
annotations is the person named, and the field is legal to set in any job or
batch state — naming who did a completed job is attribution, not a reopening.
The name is normalized like every other name (NFC, outer whitespace stripped,
blank refused with `INVALID_NAME`); an unassigned job reads `"assignee": null`,
never an absent key. `visionset job assign JOB --assignee NAME` and `--clear` do the same from a shell.

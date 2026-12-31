# Batches

A batch groups project assets into one round of annotation work. While the batch is a draft,
you can add and remove assets. Approval fixes membership, partitions the assets into jobs,
and pins the active annotation schema. Start the approved batch to open it for annotation.

```python
from visionset.kernel.domain import BySize
from visionset.kernel.services import BatchService, ProjectService, WorkspaceService

with WorkspaceService.open("./road-signs") as workspace:
    project = ProjectService(workspace).list()[0]
    batches = BatchService(workspace)

    batch = batches.create(project.id, "city centre", asset_ids)
    batches.add_assets(batch.id, more_asset_ids)  # draft only
    batches.approve(batch.id, BySize(size=25))  # pins the schema, cuts into jobs
    batches.start(batch.id)  # open for annotation
    batches.jobs(batch.id)  # what the annotators get
    batches.complete(batch.id)  # only once every job is done
```

## The lifecycle is a table, and it is one-way

```
draft ──approve──> approved ──start──> in_annotation ──complete──> completed
```

`BATCH_TRANSITIONS` in `kernel/domain/batch.py` is the whole of what is legal; the service
consults it rather than restating it in guards, and anything absent raises
`InvalidTransition` naming where the batch *can* go from here.

`start` is always somebody's explicit act - `batches.start`, the CLI's `batch start` or
`--start`, or a `Start annotating` control in the browser. Opening one of an `approved` batch's
frames or scans to look at it never starts the batch: the annotation page opens read-only until
that control is pressed.

There is no route back to `draft`. A batch's schema version is pinned at approval and its
jobs are already partitioned against that pin, so reopening membership would silently
invalidate work already done. Making another batch is cheap; un-freezing one is not.

## Membership is editable in `draft` and nowhere else

`add_assets` and `remove_assets` raise `BatchNotEditable` from `approved` onward. After
approval the batch has been cut into jobs: adding an asset would leave it in no job, and
removing one would leave a job describing work that no longer exists.

That holds against a concurrent approval too. A membership edit holds the batch's `draft` state
until it commits (`UnitOfWork.set_batch_state`, guarded on the state it read), and `approve`
moves the state first and only then reads the members it partitions. Whichever commits second
sees the other: an edit after approval raises `BatchNotEditable`, and an approval after an edit
partitions the asset it added.

Membership is a **set** - adding an asset the batch already holds changes nothing, and
removing one it does not hold is a no-op. Order is the order assets were first added. Every
asset must belong to the batch's project, else `AssetNotFound`.

Reading it back is `batches.assets(batch_id)`, which answers with the `Asset` rows in that
stored order - `DatasetService.assets` over the trunk, applied to a batch. It is how "what did
that ingest actually gather" is answered, and a member whose asset is not stored is
`WorkspaceCorrupt` rather than a silently shorter list: `batch_asset.asset_id` cascades from
`asset`, so that cannot happen while foreign keys are on, and a batch quietly holding less than
it says is worse than a refusal.

Excluding an asset after approval is a different act: it is marked **`skipped`**, a per-asset
progress decision the record keeps rather than a membership edit that erases it. Somebody
decided not to label that asset, and that decision is worth more than a tidy list. The
progress states themselves belong to the job service - see [jobs.md](jobs.md).

## Renaming is allowed in every state

```python
batches.rename(batch.id, "Morning drive")
```

A batch is referenced by id and its name is not part of the record of the work, so
`batches.rename` works in every state, `completed` included. The id, state, schema pin,
membership, jobs and progress stay as they are, and so does every published release: a release
does not hold batch names. Two batches may share a name. The new name follows the rules a batch
is created under: blank, over 255 characters or holding a control character is `InvalidName`.

Only the name is written, and approval, `repin` and schema publication write only the pin, so a
rename that lands at the same time as one of them, or as a state change, loses neither.

## Approval pins the schema version

`Batch.schema_version` is `None` while a draft, and set once at approval from the project's
**active** version. It never *follows* the active version:

```python
batches.approve(batch.id)  # pins version 2
schemas.create_version(project.id, wider)  # → version 3
batches.get(batch.id).schema_version  # still 2
```

A schema that evolved mid-batch would change the rules under work already in flight, which is
exactly what versioning exists to prevent. The pin is the validation contract for this batch's
in-progress work: every annotation written into its jobs is validated against the pinned version,
not against whatever is newest.

Approving a project that has no schema raises `SchemaNotFound`. Creating version 1 here would
be a second door to a schema, and [schemas.md](schemas.md) has only one.

## The pin follows a widening version on its own

**A version that only widens the contract moves every open batch onto it**, in the
same transaction that publishes it (#381). `create_version` answers with the
version *and* the batches it moved:

```python
published = schemas.create_version(project.id, [*current, LANE])
published.published.version  # 2
published.advanced_batches  # every batch that was `approved` or `in_annotation`
```

The safety argument is the whole rule, and it is a construction rather than a
policy: `diff_classes` answers *does an annotation valid under the old version
stay valid under the new one?*, and when it answers yes a wider contract cannot
invalidate anything already drawn. So there is nothing on this path for a manual
step to protect — and what the manual step cost was that a class published while
somebody was annotating stayed invisible to them until they found `repin`.

A **narrowing** version moves nothing, with `allow_destructive` or without it: it does not move
an open batch's validation contract. That flag says *publish this*, never *and drag every open
batch across it*.
Crossing a narrowing is `repin`, one batch at a time, judged against that batch's
own labels.

`REPINNABLE_STATES` is what both routes read. A draft has no pin — approval takes
the active version, which is the new one anyway — and a completed batch's pin is
the record of what its finished work was judged against.

## Moving the pin by hand: `repin`

The pin also moves when somebody asks, which is how a narrowing version is
crossed:

```python
batches.repin(batch.id)  # → pinned to 3, the current active version
```

This exists because the common case is *adding* a class, and without it a label class created
after approval is invisible in every batch already in flight - the annotator would have to
abandon a batch to use the label they just made. What the pin protects is a stable validation
target and jobs partitioned against it; neither is harmed by a wider contract. It does **not**
protect release reproducibility, which the system already treats as mixed: `publish` stamps the
manifest with the *active* version while annotations carry their batch-pinned ones.

The gate is the same classifier `create_version` uses, asked from the other end
([schemas.md](schemas.md)):

| The active version, against the pinned one | What `repin` does |
| --- | --- |
| Additive (a class added, an optional attribute, a wider `select`) | Goes through, no flag |
| Destructive, nothing in this batch labeled under it | `DestructiveSchemaChange`; retry with `allow_destructive=True` |
| Destructive, and this batch holds labels under an affected class | `SchemaChangeWouldOrphan`, and **no flag overrides it** |

The orphan check is scoped to **this batch**: only labels judged by this pin are at stake, so a
label written in some other batch does not block a re-pin here. That is the one place this
refusal differs from `SchemaService`'s project-wide one.

Legal only while the batch is `approved` or `in_annotation` - `REPINNABLE_STATES` in
`kernel/domain/batch.py`. A draft has no pin yet; a completed batch's pin is **history**, and
rewriting it would rewrite the record rather than the rules. Both refuse with
`InvalidTransition`, asked through `require_state` in `kernel/domain/transitions.py` - the
sibling of `require_move` for the operations that need the batch to *be* somewhere rather than
to *go* somewhere. Re-pinning is one: it moves the pin, not the batch, so it appears in no row
of `BATCH_TRANSITIONS` and would otherwise be the one legality question asked outside the
funnel.

Re-pinning onto the version already pinned is a no-op: the same batch comes back, nothing is
written and nothing is announced. Annotations already written keep the `schema_version` they
were stamped with - only new writes are judged against the new pin.

**This used to be the annotation page's third call, and is not any more.** #233's *add a class
without leaving the job* was save → `create_version` → `repin`, and on that path the change is
additive by construction — so the version now carries the batch along and there is no third
call to make. What is left for this method is the case the gate was always really for: somebody
else narrowed the schema past this batch's pin, and crossing that is a decision about *this*
batch's labels. See [ui.md](ui.md).

## The partition is exact

`approve` cuts the batch into segments, one `AnnotationJob` each. The partition is always
**exact**: the segments are pairwise disjoint and their union is the batch.

Both halves are load-bearing. An asset in two jobs is two annotators labeling it without
knowing about each other; an asset in no job is a batch that can never complete, because
completion is derived from its jobs. Both failures are silent, which is why
`partition_assets` in `kernel/domain/partition.py` establishes the invariant in one pure
function rather than trusting each caller.

| Strategy | What it does |
| --- | --- |
| `SingleJob()` | One job for the whole batch. The default. |
| `BySize(size=n)` | Jobs of `n` assets each; the last takes the remainder. |
| `BySegments(segments=...)` | Exactly these segments - checked against the batch. |

`BySegments` is checked, not trusted: a missing asset, a repeated one, an asset that is not
in the batch, or an empty segment each raise `InvalidPartition` naming the offending ids. A
caller who wrote the segments out by hand has a concrete list to fix.

An empty batch cannot be approved (`EmptyBatch`) - it would partition into no jobs at all,
and a batch completes when all its jobs complete, so it could never finish.

Approval is **one transaction**. A refusal anywhere leaves a `draft` batch with no task group
and no jobs, never a half-partitioned one.

### Task groups

Approval creates one `TaskGroup` holding one job per segment. The group is the *round of
work*; the jobs are its parts:

```
Batch "city centre" (60 assets)
└─ TaskGroup "round 1"
     ├─ AnnotationJob   assets 1–25
     ├─ AnnotationJob   assets 26–50
     └─ AnnotationJob   assets 51–60
```

An asset starts `unannotated` - unless it already carries labels, in which case it starts
`annotated`. See [Corrections open on the labels that are already there](#corrections-open-on-the-labels-that-are-already-there).
A later review round would be a second group beside the first, with no schema change.

## Completion is derived

```python
batches.complete(batch.id)  # BatchNotComplete: 2 of 5 jobs still unfinished
```

`complete` reads the jobs and refuses if any is outstanding. In the browser the batch's **Complete**
button is disabled, with the number of frames still to annotate or skip as its reason, rather than
offered and refused; the API refuses the same move with 409. Derived does not mean automatic:
it means the service recomputes rather than taking the caller's word, because a completed
batch is what lets its annotated assets be promoted into the Dataset. `complete` is declared
only while every asset is settled, so a declared `complete` means every job can be closed; the
service still refuses until each has been. Moving a job to
`completed` is the job service's business - see [jobs.md](jobs.md); `complete` only reads it.

### Finishing closes the jobs and the batch together

```python
batches.finish(batch.id)  # FinishedBatch(batch=…, jobs_completed=2)
```

`finish` is the call for a batch that declares `complete`. In **one transaction** it starts each
`pending` job and completes it, completes each `in_progress` one, leaves `completed` ones alone -
every move through `JOB_TRANSITIONS` - and then completes the batch. Every write lands or none
does. It refuses unless the batch declares `complete` (`batch_actions` over the batch's tally):
`InvalidTransition` when the batch is not `in_annotation`, `BatchNotComplete` while an asset is
unsettled.

The decision is made twice: once on the first read, and again under the write lock the call
then takes on the batch's state, over jobs read again under that lock. An asset reopened
anywhere between the two makes the whole call refuse and leaves every job as it was. A client
that closed the jobs one request at a time could not promise that: the jobs closed before the
refusal stayed closed, because completed work is forward-only. `BatchCompleted` follows the
commit, as it does for `complete`, and `jobs_completed` counts the jobs this call closed.

## Corrections open on the labels that are already there

A `completed` batch has no exit, so the answer to "this frame is wrong" is a **correction
batch** - a new batch over the same assets, carrying `parent_batch_id` back to the one it
corrects. What that batch *starts with* is the subject of this section, and it is settled
policy (audit G5): the correction opens on the labels the earlier round left.

Nothing is copied to make that happen. An `Annotation` hangs off its `asset_id` and nothing
else, so the labels are already on the asset:

```python
parent = batches.create_correction(finished.id, "fix the three bad frames", [frame])
batches.approve(parent.id)
(job,) = batches.jobs(parent.id)

annotations.for_asset(job.id, frame)  # the earlier round's boxes, drawn and editable
```

Each of those labels still records the round that wrote it (`Annotation.job_id`) and the
schema version it was judged against, and being seen by a later job rewrites neither. A label
the correction *edits* is re-stamped with the correcting job and the correction's own pinned
version; one it leaves alone keeps both.

**A seeded asset starts `annotated`, not `unannotated`.** An asset displaying three boxes
while a gallery filters it under "Unannotated" is a lie, and `annotated` is also the state
the progress machine can move *out of* when somebody deletes the last box. The rule reads the
asset, never the lineage - an ordinary batch cut by hand over already-labeled assets is
seeded exactly the same way, because a rule that asked "is this a correction?" would be wrong
about whichever case it had not been written for.

One asset reads differently, and the rule still reads the asset: an asset whose every label is
a model's — whatever an earlier batch made of them — opens `pre_labeled`, because a second batch
must not be the thing that turns unreviewed predictions promotable. Provenance is the whole
question here; what an earlier round's progress said about the frame is not read at all. A frame
confirmed in one batch therefore opens `pre_labeled` in a later one cut over it, and is
confirmed again there. An edit keeps a label's provenance — a box a person moved is still a
model's box — so an asset whose labels are all model-made, adjusted or not, opens `pre_labeled`
in a later batch. A replacing run there still leaves it alone once any other batch confirmed it,
open or completed, promoted or not: see [pre-labeling](#pre-labeling) for the rule and its one
exception.

The honest consequence: `annotated` is in `SETTLED_PROGRESS`, so **a correction whose every
asset seeded `annotated` can be completed with no edits at all**. That is the intended reading -
a correction is opt-in per asset, and the alternative is making somebody re-declare work
nobody disputed.

### Correcting an analytics selection

A [selection token](analytics.md#evidence-revisions-and-selection-tokens) names assets of a dataset or a release, which may
come from several batches. `CorrectionService` sends it to correction as **one draft per original
batch**: the batch whose promotion last put the asset in the dataset, the one
`promoted_by_batch_id` shows. Each draft carries that batch in `parent_batch_id` and is an ordinary
correction from there on.

```python
corrections = CorrectionService(workspace)
plan = corrections.plan(token, "fix small signs")  # writes nothing
if plan.can_create:
    created = corrections.create(token, "fix small signs")
```

| Surface | Plan | Create |
| --- | --- | --- |
| REST | `GET /analytics/selections/{token}/correction-plan?name=N` | `POST /analytics/selections/{token}/corrections` with `name`, 201 |
| CLI | `analytics correct TOKEN --name N --dry-run` | `analytics correct TOKEN --name N` |
| MCP | `get_selection_correction_plan` | `create_selection_corrections` |

The plan carries `can_create`, `asset_count` (the whole selection), `batches` (`parent_batch_id`,
`parent_name`, the final `name` and `asset_count` of each) and `left_out` (`reason` and
`asset_count`). Every selected asset is in one batch or under one reason, the first that applies:

| `reason` | The asset |
| --- | --- |
| `not_in_dataset` | is no longer in the dataset, which a selection over a release can hold |
| `no_original_batch` | has no recorded promotion by a batch |
| `in_open_batch` | is already in a batch of the project that is not `completed`; correct it there |

- An asset seen at several frame occurrences counts once.
- One resulting batch takes the name as given. Several get ` - ` and their parent's name appended,
  cut to the 255-character limit and numbered where two would still be equal.
- Creating judges all of this again under the store's write lock and writes every batch or none, so
  two overlapping sends cannot both take an asset. It answers the created `batches` and `left_out`.
- When every asset is left out, `can_create` is false and creating is refused with 409
  `NOTHING_TO_CORRECT`. Sending the same selection twice ends there.
- A stale or altered token is refused as it is [everywhere else](analytics.md#evidence-revisions-and-selection-tokens). No
  release is written.

In the browser this is *Correct selection* in the [Analytics view](analytics.md#the-browser-view).

The decision record is
[A selection is corrected per original batch](architecture/decisions/a-selection-is-corrected-per-original-batch.md).

### What the trunk projects: one set per asset, never one per round

Promotion moves **membership** and nothing else, and the replacement semantics fall out of
that rather than being implemented on top of it:

| What happens in a correction | What the trunk projects afterwards |
| --- | --- |
| A box is edited | the edited box, and not also the original |
| A box is deleted | nothing - deletion is expressible |
| A box is added | the addition, beside what was kept |
| An asset is left alone | exactly what the parent round left |
| An asset is `skipped` | exactly what the parent round left - skipping is *no statement*, not *delete*. A label deleted before the skip stays deleted, and the asset reads as [unreviewed](datasets.md#a-member-emptied-and-never-settled) |

Two completed batches over one asset therefore do not accumulate two rounds; there was only
ever one set for them to write into. What the trunk holds is whoever wrote last, in whichever
order the batches are promoted - defined behaviour rather than a race.

**That projection is live**, and it is the part that surprises: an edit inside an open batch
reaches the trunk when it is saved, not when the batch is promoted. Membership is what
promotion gates, and an asset already in the trunk needs no second admission for its labels
to move. Snapshotting instead would mean the trunk naming annotations as well as assets,
which is the second source of truth `DatasetMember` exists to refuse - see
[datasets.md](datasets.md).

A **Release** is unaffected either way. Its manifest is a frozen blob and its hash is the
contract, so correcting the trunk afterwards cannot reach back into one that was already
published - including through `verify`, which re-reads and re-hashes rather than trusting the
row. That is the immutability hierarchy doing its job: releases are content-immutable,
`completed` batches are workflow-immutable, the trunk is live.

Still open, deliberately: an asset sitting in several *ordinary* batches has one progress per
job and nothing reconciles them (F14). This policy governs what promotion writes, not how two
batches coordinate.

A promotion on the server that added assets also queues an
[analytics refresh](analytics.md#stored-answers) of the dataset. It does not wait for it, and it
succeeds whatever happens to it. Promoting with the CLI or MCP queues nothing.

## What a batch says it allows

Every `BatchOut` carries `allowed_actions`, derived in `kernel/domain/capabilities.py` from the
same table and named sets this service enforces with - never a second copy of them:

| State | Declares | From |
| --- | --- | --- |
| `draft` | `approve`, `edit_membership`, `rename`, `delete` | `BATCH_TRANSITIONS`, `EDITABLE_STATES`, `EVERY_BATCH_STATE`, `DELETABLE_STATES` |
| `approved` | `start`, `repin`, `rename`, `delete` | `BATCH_TRANSITIONS`, `REPINNABLE_STATES`, `EVERY_BATCH_STATE`, `DELETABLE_STATES` |
| `in_annotation` | `complete` (once every asset is settled), `repin`, `pre_label`, `rename`, `delete` | as above, plus `PRE_LABELABLE_STATES` and `SETTLED_PROGRESS` over the batch's tally |
| `completed` | `promote`, `create_correction`, `rename` | `PROMOTABLE_STATES`, `CORRECTABLE_STATES`, `EVERY_BATCH_STATE` |

Reading a [pre-label plan](#pre-labeling) is not an action and changes nothing, so no row declares
it; it is answered in every state of `PLANNABLE_STATES` - `draft`, `approved` and `in_annotation`.

Seven of the ten change no state at all and so appear in no row of `BATCH_TRANSITIONS` - which
is why those sets are named rather than written inline. Promotion is the clearest: it moves
assets into the trunk and leaves the batch exactly where it was. `pre_label` is declared from
the batch's state alone - whether the local runtime is installed and
whether the pinned schema has a class a detection can land on are not facts about the batch, and
hiding the control on either ground would leave their refusals nowhere to be shown. A `JobOut`
declares `pre_label` on the same precedent, from the job's own openness and the batch's - it is
the declaration a control that launches a run reads, since the run is over a job.

**`delete` is declared last, and it is the one action that ends the batch rather than moving it
along.** It was withdrawn in #331, when the rule and `BatchService.delete` were real but nothing
outside the SDK reached them: `allowed_actions` is a promise a client is entitled to keep, so
declaring an action nothing can perform obliges every conforming client to offer a control that
cannot work. #376 brought it back with `DELETE /batches/{id}`, the `delete_batch` MCP tool and
the two overflow controls, all in one change - which is what the withdrawal asked for. The gate
is `DELETABLE_STATES` itself, referenced from `BATCH_GATES` rather than restated, so the
declaration and the refusal can never disagree.

`completed` is therefore the one state that declares no `delete`, and no flag lifts it - see
`BatchService.delete` below.

`complete` is declared only while every asset in the batch's progress tally is in
`SETTLED_PROGRESS` - the condition each job's own `complete` applies - so every endpoint that
publishes the batch declares it the same way. `complete` itself can still be refused:
completion is *derived* from the jobs, and `BatchNotComplete` answers until each job has been
moved to `completed`, which the tally does not say. `finish` is the move a declared `complete`
always admits, short of a race: it closes the jobs too.

## Pre-labeling

A job of a batch that is `in_annotation` can ask a text-prompt model to label its **untouched**
assets - `unannotated`, and carrying no annotations at all. The job is the unit a run is over: a
batch's frames are partitioned into jobs, so the set of frames a run reaches is a question only a
job answers, and `JobAction.PRE_LABEL` is declared on an open job of an `in_annotation` batch.
The **Model** select lists the connections whose declared offers answer the schema as words, as
the model's own class list, or with no prompt, in a shape the batch's pinned schema holds - a
model that is only asked by a click is not one of them; the rest stay in the list, disabled, each with why - not set up,
refused by this machine's runtime, or what it answers instead - and a run still reads the plan from
the server before it launches.

An asset already `pre_labeled` - unless the run
is asked to replace, below - `annotated`, `skipped`, `review_pending` or `accepted` is passed over,
and so is an `unannotated` one that still carries a person's boxes from an earlier round that was
skipped and then restored - progress alone does not prove untouched, since that sequence deletes
nothing. Either way, a run never writes over what a person did in this job, and it supersedes an
earlier run's own labels only where it is asked to - the second-run paragraph below.

**An asset somebody starts working while a run is still going is passed over too, not fatal.** The
batch is `in_annotation`, so that is the ordinary case rather than a race: the run skips it and
keeps going, and the outcome's `assets_skipped` says how many.

**The batch's pinned schema is the prompt.** The model is asked for each class the schema declares
that the model's answer can be written as - a class admitting a shape the model produces - the same
class names an annotator would use. A text-prompted detector answers with text decoded from spans
over that prompt rather than a choice from the list, so an answer naming one of the classes,
matched case-insensitively, is written under the schema's own spelling, and an answer naming none
of them - a span that crossed the boundary between two phrases, most often - is discarded rather
than guessed onto either half; the outcome's `regions_discarded` says how many. A mapped region
whose geometry has no overlap with a measured asset is discarded separately, and
`regions_out_of_bounds` says how many; unmeasured assets remain eligible. A schema with no such
class is refused up front; see
[inference.md](inference.md#what-a-connection-can-be-asked-for).

**A class is left out of the prompt for any of three reasons, and all are published.** It admits
no shape the model produces (`no_producible_geometry`); it declares a required attribute, which
a bare prediction carries no value for (`required_attribute`); or, for a classifier, another class
name reads as the same prompt word (`name_collision`, with `conflicts_with` naming the rest).
None is visible in the counters a run reports - a schema whose `vehicle` requires a `color` completes a run, labels no vehicles, and
the counts say nothing about why - so `GET /batches/{id}/pre-label` answers both halves before a
run starts: `asked_classes` is the prompt, and `excluded_classes` names the rest with every reason
that holds against each. Every class the schema the plan read declares appears in exactly one of the two
lists. It takes the connection (`?connection_id=`), because the prompt is a property of the schema
**and** the model — a schema of polygon classes is askable of a segmenter and refused for a
detector — and answers `produces`, the shapes the run will write; the dialog re-reads it when the
model changes. A batch whose schema has no askable class at all is refused with the same
`SCHEMA_HAS_NO_DETECTABLE_CLASS` the launch answers, rather than reported as an empty prompt.
The plan is a property of the batch's schema (its pin, or for a draft the active version) and the model, so it is the same for every job of the
batch and the route stays batch-scoped. At a terminal `visionset batch pre-label` writes the same
two lines to stderr once, before the first job's first forward pass. The MCP tool
`get_pre_label_plan` answers the same two halves, and there alone the plan also travels *in* the
outcome: `pre_label_job` returns it under `plan`, and `pre_label_batch` returns one `items` entry
per job each carrying its own, so an agent that asked for nothing it expected never needs a second
call.

**A plan can be read before the batch is approved; a run cannot start until it is in annotation.**
The plan is a read - it writes no annotation, queues no job, pins no schema, changes no batch
state and loads no model - so it is answered for a `draft`, `approved` or `in_annotation` batch
(`PLANNABLE_STATES`), and refused for a `completed` one with 409 `BATCH_NOT_IN_ANNOTATION`. An
`approved` or `in_annotation` batch is planned against its pin. A `draft` has no pin yet, so its
plan uses the project's **active** schema version (`schema_version` names it) and says
`schema_pinned: false`; a draft whose project has no schema is 404 `SCHEMA_NOT_FOUND`. A draft's
plan is provisional: approval pins whatever version is active then, the draft's assets can still
change, and the plan is not cached - publish a schema version and the next plan reads it. Check
which classes a model would be asked for, then approve. A plan is not predictions: no model output
is previewed on a draft, and pre-labeling still needs the batch approved and started - a draft or
approved batch's launch is refused with 409 `BATCH_NOT_IN_ANNOTATION`, and nothing a model answers
is stored against a draft. The batch and its schema are checked before the connection, so a
refusal about the batch never waits on a model download. Planning still asks the connection what
it serves, which needs it set up - a local connection's weights downloaded, or 409
`INFERENCE_CONNECTION_NOT_SET_UP` - but loads nothing; a run loads the weights in the local runtime.
A plan does not prove a run will succeed. The REST route, `visionset inference plan` and
`get_pre_label_plan` are one implementation and answer the same plan.

**What a run writes is every shape the model answers words in, unless the request says which.** A
model declares its offers (`ConnectionOut.offers`), and a run reads the shapes of the offers asked
with words (`text_detect`) - for every model this build serves, the same list `ConnectionOut.produces`
shows; a model declaring both a box and a polygon answers one of each for every region it finds, and the run writes one annotation per
emitted region with no pairing between them, so such a run writes both shapes for every detection.
`geometries` - the request field on both launches, the `?geometries=` query on the plan, the MCP
parameter, and a repeatable `--geometry` at a terminal - narrows that to the shapes named: a region
in any other shape is discarded and counted in `regions_discarded`, and a class is asked for only
when it admits one of the named shapes, so a polygon-only class leaves the prompt the moment
polygons do. Omitted, every surface behaves as it did before the field existed. The selection is
per run rather than per class, it is checked right after the connection on every surface, and it
is kept on the queued row, so a run claimed later executes what was asked. A `keypoints` region whose
point count is not its class's keypoint spec's is discarded and counted the same way, in a run
and in a proposal set, never padded, truncated or reordered onto the skeleton. Naming a shape the
model does not produce is refused before anything runs - 422 `GEOMETRY_NOT_PRODUCED`, with the
shapes it does answer in - and an empty list is a validation error; neither becomes a run that
writes nothing and reports success. The plan reports the effective set: `produces` is the
selection when there is one, and `excluded_classes` moves every class only the left-out shapes
could hold under `no_producible_geometry`. In the browser a model writing several shapes gets one
ticked checkbox per shape in both pre-label dialogs, the plan re-read on every tick; a model
writing one shape gets no control, and the selector row says what each connection writes before
it is chosen.

**What lands enters at `pre_labeled`, never `annotated`.** Nobody judged it, so it arrives in its
own editable state rather than claiming to be somebody's work - see
[annotations.md](annotations.md#provenance-is-the-models-own-rule-not-the-services). It is not
`review_pending` either: that state is a person's submission, waiting on a reviewer who cannot
edit it in the meantime, and a detector's unreviewed guesses need correcting far more often than
a person's finished work needs a second opinion. One asset is one transaction: its labels and its
move to `pre_labeled` commit together, so a run that stops midway has either not touched an asset
or fully entered it.

**Rejecting a pre-label is deleting it.** There is no reject verb: deleting the model's labels
takes the frame back to `unannotated`, and nothing of the model's reaches a release from it. Such
a frame is not a reviewed negative until a person marks it `annotated`, and a label drawn by hand
afterwards is `human` provenance.

**A second run extends the first, and can be asked to redo it.** A plain run is a continuation
and nothing else: since without the flag it only writes onto `unannotated`, running it again
after a partial run, an interruption, or a person handling some assets in the meantime costs
nothing on what already landed. `replace_model_labels` - the request field, the MCP parameter,
and `--replace-model-labels` at a terminal - widens that reach to every frame still
`pre_labeled`: the model's earlier labels there are deleted and the new ones land in the same
transaction, one frame at a time, so no frame is ever briefly bare. A frame anybody edited,
confirmed or skipped in this job is passed over whatever the flag says, and so is a frame already
in the dataset or `annotated`, `review_pending` or `accepted` in **any other batch** - completed or
still open, promoted or not: its labels were confirmed there, which a run on another batch must
not delete - nor the track observations on them - so the run leaves it untouched and counts it in
`assets_protected` rather than `assets_considered`. `review_pending` counts because only
`annotated` reaches it; a frame `skipped` elsewhere was never confirmed, so its model labels stay
replaceable.

What counts is a **person's** confirmation. A batch cut over a frame that already carries a
person's label opens it `annotated` with nobody having looked (see
[corrections](#corrections-open-on-the-labels-that-are-already-there)); that seeded state counts
only once its batch completes, because completing the batch is somebody standing behind it, as in
#1211. While that batch is open the seeded state protects nothing; a person moving the frame
there (an edit, a confirm, a review step) does, and so does a
[bulk confirmation](jobs.md#confirming-a-jobs-pre-labeled-frames-in-bulk) of a job's pre-labeled
frames: somebody chose to stand behind those labels, unseen or not. The difference is read off the
job's record of when somebody last moved the frame (`touched_at`), which seeding never writes. A frame confirmed in an
open batch before that record existed (before 0.0.1b3) therefore reads as seeded until its batch
completes.

A model's **first** write, onto a bare frame, is refused as well when promoting another batch would
carry the model's label into the dataset as judged. A run passes the frame over without asking the
model and counts it in `assets_protected` when another batch holds it `annotated`,
`review_pending` or `accepted` and that batch is either **still open**, by a person's
confirmation, or **completed** while the frame is **not in the dataset yet**; there a seeded state
counts too. This job's own earlier writes excuse nothing here.

Two cases are accepted limits, not protected:

- **A frame already in the dataset.** Completed batches no longer refuse it, so once its labels are
  deleted a run may label it again, and those labels are in the dataset as soon as they are written.
  Publishing a release is refused while this batch is open, unless you consent; completing the
  batch lifts that, even if the frame was skipped rather than reviewed
  ([what a release sees](datasets.md#what-a-release-sees-of-the-trunk)). Review such frames before
  completing the batch.
- **A frame another open batch only seeded `annotated`.** Nobody there has confirmed it, so a run
  may label it once it is emptied, and that batch can then promote the label.

The reasons are in
[the decision](architecture/decisions/a-model-label-never-enters-a-frame-another-batch-judged.md).

A frame may sit in several open batches at once - `create` and `add_assets` do not refuse that,
and this stays so: cutting overlapping batches is ordinary, and refusing it would push the same
question onto membership instead. What the overlap must not do is let one batch delete the labels
another batch's person just confirmed, and then let that batch promote labels nobody judged
(#1212). The confirmation counts from the moment it is made, not from its batch's completion,
because the deletion happens while both batches are open; nothing else about the two batches'
progress is reconciled. Each batch's job keeps its own progress for the frame: labeling or skipping
it in one leaves it `unannotated` in the other, and completing the first does not complete or
settle the second.

One exception keeps a run able to redo its own work: model labels this job's own earlier run
wrote stay replaceable on such a frame (a frame a correction emptied and this job pre-labeled
again) - but only when this job wrote them **after** every other batch's confirmation of the
frame. A batch open beside this one can confirm exactly the labels this job wrote, so "this job's
own" alone is not enough. The order comes from when each job last moved the frame: this job's
record is its last write there, and every model label on the frame dates from that write or
later, since a run writes only onto a bare frame or replaces every model label on it. A frame this
job never wrote, or a tie, stays protected. A confirmation with no record - a seeded state its
completed batch settled, or one older than the record - is not a person's judgment of anything
this job wrote, so it does not stand in the way of this job's own later labels. A
`pre_labeled` frame the second run finds nothing on returns to `unannotated`. Both the outcome
and `pre_label_run` carry `annotations_replaced`, the count of earlier model labels the run
superseded, and `assets_protected`. The job's `progress.pre_labeled`, which the Pre-label dialog
and the MCP tool descriptions point at, counts protected frames too: it is an upper bound on what
a replacing run reaches, and the settled run's `assets_protected` says how many it passed over.

`visionset.inference.pre_label` is the one implementation an SDK caller, the API and MCP
all run - see [background-jobs.md](background-jobs.md) for the `annotation.pre_label` job type
this is queued as over HTTP, and [mcp.md](mcp.md) for the synchronous `pre_label_batch` tool.

Over HTTP, the server queues `annotation.pre_label` because it has a dispatcher. At a terminal,
and from an MCP tool, the same operation runs inline because there is no worker to claim a queued
job. Interruption leaves only whole assets entered: an asset's labels and progress state commit
together, and a later run considers only assets still untouched - plus, where it is asked to
replace, those still `pre_labeled`.

**Bounded, cancellable and resumable runs.** A run over one job may be narrowed to a window of
its assets in the job's stored membership order: `asset_range` `{start, count}` on
`POST /jobs/{id}/pre-label` and MCP's `pre_label_job`, `--range-start` and `--range-count` on
`visionset job pre-label`. A window covers 1 to 1000 positions (`MAX_PRE_LABEL_RANGE`) and ends at
the job's last asset; one starting past it, or wider, is refused `INVALID_PRE_LABEL_RANGE` (422)
before anything is written. Inside the window the entry rule is unchanged. Positions belong to
one job, so the batch and project launches take no range and refuse one. The range is part of
what a run is asked, so a live run over another range is a conflict.

Cancelling stops a run between frames: the frame in flight commits or rolls back whole, nothing
is written after the stop is observed, and the row settles `cancelled`, which frees the job's one
live-run slot at once. Resuming is not a separate operation: asking again over the same job runs
a new row that collects only what is still untouched, so a frame is never entered twice. Before
its first forward pass every run records what it is made against on its own row's `result`, as
`fingerprint`: the pinned schema version, the connection, its model and revision, the run-wide
and per-class floors, the resolved tasks, prompt kind and shapes, the label policy, whether it
replaces, the range, and a digest of the assets in the window with their content hashes. A
failure keeps it on the row and so does a crash. The first committed label change records that
fact on the row in the same transaction; a run known to have written nothing does not hold later
runs to its inputs. Older interrupted rows without that evidence still hold their inputs. A
whole-job success resolves earlier interruptions, and a windowed success resolves earlier
interruptions only with the same fingerprint. An unresolved whole-job run remains the reference;
otherwise the newest unresolved window is. A run whose fingerprint differs from that run's is
refused `PRE_LABEL_INPUTS_STALE` (409) naming what changed, at launch and again when a re-queued
row starts, before anything is written, so an interrupted run is never resumed with mixed inputs.
Ask as that run was asked to finish it, or ask with `replace_model_labels`, which supersedes its
unreviewed labels and is exempt. Nothing a person judged is touched either way.

**One live run per job, and the whole selection checked first.** All three surfaces go through
`visionset.inference.prelabel_run`. A launch over a job, a batch or a project resolves the
connection, the offers, every batch, job and pinned schema, and any live run asked differently
*before* a provider is built or a row written, so a refusal on one job refuses the launch and
changes nothing. A job holds at most one `queued` or `running` run, enforced by a unique index
(migration 35) rather than by a read, so it holds across the server, the CLI and MCP on one
workspace. A request asking the same thing (same connection, floor, per-class floors, task, prompt, shapes,
label policy and `replace_model_labels`) **joins** the live run; one asking anything else is refused
`PRE_LABEL_RUN_CONFLICT` (409) and the run is left alone: wait for it, or
[cancel it](#pre-labeling), then ask again. REST still answers `202` with one row per job
and `joined` per item. An inline surface reports every job in a fan-out report: `completed`,
`joined`, `failed`, `cancelled` or `skipped`. A job failing is a line in the report, not an
exception that hides the others; the jobs before it keep what they entered, so a launch over
several jobs is never atomic. See
[background-jobs.md](architecture/backend/jobs.md#one-live-pre-label-run-per-job).

**A run reports what it wrote, by class.** The outcome's `statistics` lists, per label class, the
annotations the run committed, how many of each geometry, and the model's confidence in them:
how many carried one (`known`) and how many did not (`unknown`), then `minimum`, `maximum` and
`mean` over those that did. Only annotations this run wrote count: a region discarded, off the
picture or refused, a frame passed over, protected or moved by somebody mid-run, an existing
label, and a label a replacing run superseded are not, so the class counts add up to
`annotations_written`. Confidence is the model's own score, not a calibrated probability; a model
may report none, in which case the bounds and mean are `null` rather than a made-up value, and it
is never derived from keypoint visibility. A run that wrote nothing has empty `classes`. A run
recorded before statistics existed has no `statistics` at all, which is "unavailable", not zero.
A launch over several jobs sums them per project, with means weighted by annotation rather than
averaged per job, and counts the jobs that have none as `statistics_unavailable`. Statistics are
part of the launch report and the recorded run result; `pre_label_run` on `JobOut` and `BatchOut`
does not carry them.

**The job remembers its own run.** `JobService.latest_pre_label_run` reads the queue for the
`annotation.pre_label` row to show for this job - live or settled - and projects it as
`PreLabelRun`, on `ConnectionJob`'s reasoning: a run outlives the request that launched it, so a
reload, a second tab or a run started at a terminal can only be shown by the job itself saying
so. Counted in assets, the unit this handler works in, and carrying the outcome
`prelabel.py`'s `run` returns once the job has settled - `stopped_early`, `assets_labeled`,
`annotations_replaced`, `assets_protected`, `regions_discarded`, `regions_out_of_bounds` - so a client can tell a
cancelled run from an untouched job. Derived, never stored, and published on `JobOut` as
`pre_label_run`, `null` where none ever ran; the row names both ids, `annotation_job_id` for the
job it is over and `job_id` for the queue row to poll. `BatchOut.pre_label_run` is chosen
the same way across the batch's jobs, read from the same queue in one pass by
`BatchService.pre_label_runs`, and it is what a batch listing shows a `pre-labeling…` mark from.

The run shown is the most recent one, with one exception: when that run succeeded without
processing a frame, because nothing was left to label, the newest run that did process at least
one frame is shown instead, whatever state it ended in. The labels then keep the summary of the
run that wrote them. If no run ever processed a frame, the empty one is shown. The row of a run
that was passed over is still in the queue, so polling it by its own id answers as before.

**Cancelling a run.** A pre-labeling run is the one model operation with something to cancel,
and every surface reaches the same queue row. `JobService.cancel_pre_label(job_id)` finds every
live `annotation.pre_label` row of the job and calls the queue's `request_cancel` on each: REST cancels
the row directly with `POST /background-jobs/{pre_label_run.job_id}/cancel`, the CLI with
`visionset job cancel-pre-label JOB`, MCP with `cancel_pre_label`. Each reaches a run any surface
started, whether the dispatcher claimed it or a terminal or an agent is running it inline. What
follows is the background-job state machine, not a new one:

| The run is | Cancelling it |
| --- | --- |
| `queued` | settles it `cancelled` at once; no asset is touched |
| `running` | sets `cancel_requested`; the run stops at an asset boundary and settles `cancelled`. The flag is read at most twice a second, so a fast model may enter a few more frames first, and a run already on its last asset settles `succeeded` |
| settled, or there is none | changes nothing and answers the job as it is; an unknown job is `JOB_NOT_FOUND` |

A cancelled run never leaves a partial frame. Each asset's labels and its move to `pre_labeled`
commit in one transaction, so the frame in flight lands or rolls back whole. Frames entered
earlier keep their `pre_labeled` labels, and nothing a person judged is touched. Cancelling
undoes nothing: remove or correct those labels as usual, or run again to resume. An inline run
also stops when its own caller cancels: an MCP client cancelling the `pre_label_*` request, which
also starts no further job of a batch or project run. Ctrl-C at the terminal interrupts the
command instead: the frame in flight rolls back and the row settles `failed`. Two other
operations take a model's answer and have nothing to cancel. A proposal
(`POST .../proposals`, `inference propose`, `propose_annotations`) writes nothing. An acceptance
(`.../proposals/accept`, `inference accept`, `accept_proposals`) is one transaction that lands
whole or not at all.

**Beyond one job, the job is still the unit.** `POST /batches/{id}/pre-label` fans a launch out
over the batch's jobs that are still open, and `POST /projects/{id}/batches/pre-label` fans out
over the project's batches that are `in_annotation` - every one of them, or exactly the
`batch_ids` it names - and within each over that batch's open jobs. Both queue, or join, per job
the same `annotation.pre_label` row `POST /jobs/{job_id}/pre-label` queues, and both answer
`PreLabelFanOutOut`: one item per open job, naming `batch_id`, `batch_name`, `annotation_job_id`,
the queue row under `job`, and `joined` where a run was already in flight for that job. A
finished job is passed over, so a batch whose every job is complete contributes no item. Each row
is polled, cancelled and remembered per job, and `JobOut.pre_label_run` reads it afterwards
exactly as if that job had been launched alone. There is no batch-level or project-level total,
because neither is one run. A batch launch is refused on the batch (409 `BATCH_NOT_IN_ANNOTATION`
for one that is not open); the project launch is refused whole, up front, and no refusal creates
a row: a named batch outside the project (404), a named batch that is not open or a project with
no open batch (409 `BATCH_NOT_IN_ANNOTATION`; an empty `batch_ids` names nothing and is refused
the same way), or any selected batch whose pin holds no class a shape the model produces can be
written as (409 `SCHEMA_HAS_NO_DETECTABLE_CLASS`, naming the batch, so it can be left out by
name). Assets that sit in no batch are not reached: a model's labels are written through an open
job, so the answer there is to cut a batch first. `visionset batch pre-label` and `visionset
project pre-label`, and the MCP tools `pre_label_batch` and `pre_label_project`, run the same
selection inline, one job after another.

### Choosing the task and the prompt kind

A model may answer more than one question. A run, its plan and a proposal take an optional
`task` - one of the tasks the model offers, such as `detect`, `segment` or `classify` - and an
optional `prompt` naming how the schema is asked: `text_detect` sends the class names as words,
`class_list` names them from the model's own closed class list, and `unprompted` asks nothing,
for a model that answers about the whole image. Omitted, a run asks exactly as it always has. The
plan reports what was chosen as `prompt` and `tasks`, and `class_geometries` lists each asked
class with the shapes it will be written in; the run uses that same plan. A task or prompt the
model does not offer is refused - `UNSUPPORTED_TASK`, `UNSUPPORTED_PROMPT` - before a model is
loaded, and nothing is queued. A `class_list` model whose own classes match none of the schema's
is refused later, with `UNSUPPORTED_PROMPT` on the run's first image once the model has loaded:
the run fails and writes nothing. `point_suggest` cannot be asked over a schema; it answers one click
at a time.

A run or a proposal that only classifies also takes `label_policy`: `multi_label`, the default,
writes every class whose tag scores at least the floor; `single_label` writes at most one tag per
image, the top-scoring class. `single_label` for a run that also finds regions is refused with
`UNSUPPORTED_TASK` before a model is loaded. When `minimum_confidence` is left out, a run that
only classifies applies `0.001` rather than `0.35`: a zero-shot tag score is a raw image-text
similarity, not a probability, and right answers sit far below a detector's floor (see
[inference.md](inference.md#what-a-connection-can-be-asked-for)). The run row records the floor
applied. A model that returns more than the policy or the floor allows is held to both.

### Confidence floors by class

A floor is a cut on a model score and nothing more. The score is uncalibrated: it is not a
probability, no calibration is available, and a floor of 0.6 does not mean "60% likely right". A
floor never accepts anything either: whatever clears it is written `pre_labeled` and waits for a
person, as every pre-label does.

A run takes one floor for every class (`minimum_confidence`) and may give named classes a floor
of their own (`class_minimum_confidence`: class name to a number in [0, 1]), which replaces the
run-wide one for that class alone. A class the map omits keeps the run-wide floor, so a request
without the map behaves exactly as it did. A score equal to its floor is kept, for the per-class
floor as for the run-wide one. The names are schema class names, matched exactly, whatever the
model calls them: the run maps the model's answer onto a class first and cuts it by that class's
floor. A floor never reaches a class the run would not write: a name the pinned schema version does
not declare is refused `LABEL_CLASS_NOT_IN_SCHEMA`, and a declared class the plan leaves out
(see the plan's excluded classes) or a value that is not a finite number in [0, 1] is refused
`INVALID_CONFIDENCE_FLOOR`, both before any model loads. A launch over several batches checks each
batch's pinned schema, so one batch lacking a named class refuses the whole launch. Lowering one
class below the run-wide floor works because the model is asked at the lowest floor in play; the
cuts above it are made afterwards.

A pre-labeled annotation records the floor it cleared in `inference.minimum_confidence`: its
class's floor if one was set, the run-wide floor otherwise. `null` means not recorded: a label
written before the field existed, or by something other than a pre-label run or an accepted
proposal. Without a map a run
writes the same labels as before; its provenance now also records the run-wide floor. Two runs differing
only in per-class floors are different requests: one is refused `PRE_LABEL_RUN_CONFLICT` while
the other is live, and two identical ones join. The run row's payload carries the map.

`visionset batch pre-label`, `project pre-label` and `job pre-label` take
`--class-minimum-confidence CLASS=FLOOR`, repeated; `pre_label_batch`, `pre_label_project` and
`pre_label_job` take `class_minimum_confidence` as an object. The REST bodies of `POST /batches/{id}/pre-label`,
`POST /jobs/{id}/pre-label` and `POST /projects/{id}/batches/pre-label` take the same object, checked and
refused as above and joined or refused `PRE_LABEL_RUN_CONFLICT` (409) like any other field.

How an out-of-range value is refused depends on the door. Over REST a per-class floor outside
[0, 1] is 422 `INVALID_CONFIDENCE_FLOOR` from the run itself, whereas an out-of-range run-wide
`minimum_confidence` is 422 `VALIDATION_ERROR` from request validation. The CLI refuses a per-class floor outside [0, 1] as
`INVALID_CONFIDENCE_FLOOR`. MCP rejects a per-class floor outside [0, 1]
at its argument schema, before the call, so no `INVALID_CONFIDENCE_FLOOR` envelope is returned.
A declared class the run does not write is `INVALID_CONFIDENCE_FLOOR` at every door.

**Proposals take the same floors.** A [proposal](#proposing-before-writing) request (`POST
/jobs/{job_id}/assets/{asset_id}/proposals`, `inference propose --class-minimum-confidence
CLASS=FLOOR`, `propose_annotations`) takes `class_minimum_confidence` with the same meaning,
boundary, checks and refusals, for one model and for a pipeline. On a pipeline the floors cut the
detector's boxes, replacing the detector's floor wherever it was set (the request's
`minimum_confidence` or the detector stage's parameter); a segmenter's floor is never per class.
The proposal's `origin` records what it was cut at: `class_minimum_confidence`, and
`minimum_confidence` for one model (`null` for a pipeline, whose detector stage records it). Both
are part of every proposal's id, so an origin sent back with another floor is
`PROPOSAL_MISMATCH`; an origin made before floors were recorded carries neither and is still
accepted, its labels recording no floor. Clearing a floor accepts nothing: a proposal is stored
only by an explicit acceptance, and the label then records its class's floor, else the run-wide
one, in `inference.minimum_confidence`. A request without floors still asks and keeps what it
did, but a single model's origin now carries its run-wide floor, so its proposal ids differ from
those an earlier version derived; a pipeline's are unchanged.

### Proposing before writing

A run writes what the model finds. A proposal does not: `POST
/jobs/{job_id}/assets/{asset_id}/proposals` (`inference propose`, `propose_annotations`) asks the
model about one asset of a job under the same plan and returns what it would write - the class,
the model's own label, the confidence and the geometry in the asset's native pixels - storing
nothing and moving no progress. A whole-image tag the asset already carries, whoever wrote it, is
not proposed again, because accepting it would be `DUPLICATE_CLASSIFICATION_TAG`; under
`single_label` an asset already carrying any tag gets no proposal, so a person's tag is never
met by a competing one. Both are counted in `regions_already_tagged`. A run applies the same
rule to a frame tagged since it began, and to a second tag of one class in one answer; it counts
what it drops in `regions_discarded`. A frame a replacing run finds tagged since it began is
skipped, keeping the model's labels it would have replaced.

A proposal that restates a stored label, as when the same model is asked again, is still returned
and its id is listed in the set's `already_labeled`. It restates one when the class and the shape
type are the same and the two overlap by at least 0.95 (IoU: of boxes, or of the pixels two
polygons or masks light); a rotated box, polyline, pose or other shape with no such measure must
be equal. The bar is high so that distinct objects crowded together are still offered as new.
Nothing is refused: acceptance stores what it is sent. What leaves the listed ones out is the
default at each surface: the browser's *Accept all shown* and `inference accept` without `--only`
skip them and say how many, *Detect all* and *Detect and outline* start with them left out, and an agent is told to. Selecting one by hand, or naming it with
`--only`, stores it. A shape clicked in the browser is marked by the same rule but stays chosen,
because a person pointed at that object.

A proposal asks for every class the run can write. `classes` (`--class`, repeated) asks only for
the ones it names: the rest are not in the prompt, the plan or the answer. A class the pinned
schema does not declare is refused with `LABEL_CLASS_NOT_IN_SCHEMA`; a shape choice, floor or phrase for a class left
out is refused too.

A `text_detect` proposal can ask a class under words of your own: `phrases` (`--phrase
PHRASE=CLASS`) maps each phrase to a class of the pinned schema, a class with none is asked
under its own name, and each proposal's `label` is the phrase it was found under. See
[phrases](visual-prompts.md#phrases-mapped-onto-classes).

A proposal can also ask two models in turn: a detector's boxes outlined by a segmenter, one polygon
per detection, with both stages recorded. See
[outlining what a detector finds](inference.md#outlining-what-a-detector-finds).

Accepting stores a selection in one write, or none of it: `.../proposals/accept` (`inference
accept`, `accept_proposals`) takes the proposal set's `origin` and the chosen proposals back
unchanged. With `intent: unreviewed`, the default, they enter an untouched asset at
`pre_labeled`, exactly as a run would; `reviewed` says a person looked and accepts them, and the
asset lands `annotated`. Either way they carry `provenance: model`, the model's `model_ref` and
its `confidence`, and a stored label is never replaced. Each also records how it was made, as
`inference`: the connection's model and exact revision, the task whose offer produced its shape,
the prompt kind and the driver - see [annotations](annotations.md#provenance-is-the-models-own-rule-not-the-services).
A pre-label run writes the same record. The prompt's contents are not stored.

A proposal is not kept anywhere between the two calls, so acceptance checks it instead. Its id is
derived from what it was made against and what it says, and becomes the annotation's id: an
edited proposal is refused with `PROPOSAL_MISMATCH`, one made against pixels, a schema pin, a
model revision or a driver that has since changed with `PROPOSAL_STALE`, and accepting the same proposal
twice stores it once and counts it in `already_accepted`. To keep a changed version, write it as
an ordinary annotation. Two identical regions share an id and are proposed once.

Three edges follow from those rules:

- Idempotency holds only while the label is stored. Accepting again after a person deleted the
  label writes it back.
- `unreviewed` needs an untouched asset that [no other batch protects](#pre-labeling). After proposal A was accepted, accepting `[A, B]` as
  `unreviewed` is `ASSET_NOT_WRITABLE` - the asset is already `pre_labeled` - and nothing is
  written; accept B as `reviewed`, or write it as an annotation.
- Accepting A as `reviewed` after it was accepted as `unreviewed` writes nothing
  (`already_accepted: 1`) and the asset stays `pre_labeled`. Confirming the frame is what moves
  it.

`reviewed` is a person's decision. A script or an agent passes it only when that person
explicitly accepted these proposals; it writes nothing an ordinary annotation write could not.

## What approval and completion announce

`approve` and `complete` each publish a [domain event](events.md) - `BatchApproved`, carrying
the pin and the job ids, and `BatchCompleted`, which is the announcement that this batch is now
promotable. `finish` publishes the same `BatchCompleted`. Both fire *after* the transaction commits, so a subscriber never sees a partition
that was rolled back and a subscriber that raises cannot roll one back. `start` announces
nothing: no work is frozen or finished by it.

## Deleting a batch

Guarded by a parameter, like every destructive operation in the kernel:

```python
batches.deletion(batch_id)  # BatchDeletion(assets_deleted, assets_kept, annotations_deleted)
batches.delete(batch_id)  # ConfirmationRequired, stating the same numbers
batches.delete(batch_id, confirm=True)  # gone
```

**The batch's assets go with it, permanently, and so do their annotations.** This is how a
mistaken ingest is undone. An asset is kept, with its annotations, when any of these is true:

- another batch holds it, in any state;
- the dataset holds it;
- a published release names it.

A deleted asset takes everything that belongs to it: annotations, depth map, embeddings, frame
occurrences and track observations. A track left with no observation by the deletion goes too; a
track that was already empty stays. The jobs, their per-asset progress and the membership rows go
with the batch. One record outlives them: when the batch was last worked on each asset that stays
and that it began with labels. If such an asset is left without labels, it is
[not taken for a reviewed negative](datasets.md#a-member-emptied-and-never-settled). No blob is
deleted - see [projects.md](projects.md) for why - so a published release still verifies and exports.

The source and the record of the ingest or video import stay, and the same files can be ingested
again: they arrive as new assets, in a new batch, with no labels. A saved curation view or a class
example bank that names a deleted asset reports that entry as stale.

**The kept rule is decided once, under the write lock.** `UnitOfWork.batch_deletion` and
`delete_batch` share one SQL predicate, so the preview and the deletion cannot disagree about the
rule, and the deletion evaluates it again after it takes the lock. An asset added to another batch
before that is kept; adding it afterwards is refused with `AssetNotFound`. A release's manifest is a
blob SQL cannot read, so the manifests are read only when the dataset's change log names an asset
that nothing else holds. That takes a batch deleted by a build that still allowed deleting
completed ones. A manifest that cannot be read refuses the deletion.

A deletion holds the workspace's write lock while it runs, so a very large one (about 50,000 images
took 5 s when measured) can make other writers wait or be refused as busy.

**A `completed` batch cannot be deleted, and no flag lifts it.**

```python
batches.delete(finished_batch_id, confirm=True)  # BatchImmutable
```

`DELETABLE_STATES` is everything else. `BATCH_TRANSITIONS` already says a completed batch has no
exit; a delete that emptied one anyway would be an exit through the back door, and it would take
the record with it - which assets were labeled, against which pinned schema version, and which
were deliberately skipped. Promotion, releases and any later correction are all read against
that.

The state check runs **before** the confirmation one, so the refusal never names `confirm=True`
as a remedy that would not work.

The state is checked again where the delete is written, under the write lock: a batch completed
after the delete read it raises `BatchImmutable` rather than disappearing, and a `complete` that
finds its batch deleted raises `BatchNotFound` and announces nothing.

`ConfirmationRequired` and `BatchImmutable` are two errors on purpose, and the second is not a
subclass of the first: a caller catching "you need a flag" and retrying with the flag would
otherwise loop, which is the shape `SchemaChangeWouldOrphan` already argues for.

## Profiling a batch

`IngestProfileService.batch(id)` tells what is known of one batch, so it can be checked before it
is annotated or [promoted](datasets.md). It is `GET /batches/{id}/profile`, `visionset batch
profile` and the MCP tool `get_batch_profile`. It works in every state. It only reads: it writes
nothing, queues nothing, and decodes and embeds nothing.

| Part | What it holds |
| --- | --- |
| `batch` | assets, images and point clouds, stored formats, image sizes, frame occurrences |
| `arrival` | assets the linked attempts recorded as `new` or `reused`, and `unknown` for the rest |
| `gaps` | assets with no preview, source, arrival time or capture group, and video frames with no timestamp |
| `sources` | per source, the assets first stored from it and the assets it showed |
| `attempts` | the completed ingest jobs and committed video imports that filled the batch: id, kind and state |
| `labels` | `labeled`, `reviewed_empty`, `unreviewed` and `skipped` |
| `project` | the whole project's assets, batches and sources, and how many of this batch's assets other batches hold |
| `pixels` | image signals from measurements already kept |
| `diversity` | stored vectors and near-duplicate groups, only when a model is named |
| `revision` | a digest to compare two reads |

`arrival` sums to the assets. An asset that one attempt created and a later one read again is
`new`. `unknown` covers assets added by hand or imported, and runs from before inputs were
recorded. If one of the linked attempts is such a run, an asset seen only as reused is `unknown`
too, because that run may have created it. Every list of ids holds 5 by default and at most 20
(`max_samples`); the counts stay exact. At most 50 sources, attempts or image sizes are named, and
the rest are counted.

**Unreviewed is not a negative.** It means nobody has judged the asset. The first three label
counts sum to the assets, and count judgement made in any batch. `skipped` is apart: it counts the
assets that a job of this batch skipped.

**A batch profile says nothing about what a run could not read.** Damaged and unsupported files
are reported by the [attempt's profile](ingest.md#profiling-an-attempt). `attempts` names the runs
to look at. A pending or failed run aimed at the batch has not filled it, so it is not listed and
does not move `revision`.

`project` counts the project, not the batch, and `revision` does not include it. The revision
moves with the batch's state, members, labels and review, the attempts that filled it, what they
recorded of the members, and the evidence read. An asset that left the batch no longer counts, so
deleting it later moves nothing.

### Pixel and vector evidence

`pixels` uses [kept measurements](quality.md#keeping-measurements) and the default
[image signal](quality.md) thresholds. A signal is not a confirmed defect. **A measurement pass
runs over a dataset only.** So before promotion, a batch normally has pixel evidence only for
images whose content was already measured through the dataset.

`diversity` needs a model, `curated`, and uses the vectors already stored for the batch's images.
`embed run --batch` or `embed_assets` stores them beforehand. It counts `current`, `stale` and
`missing` vectors, and lists groups of near-duplicates. Over 500 current vectors, the groups come
only from a [kept comparison](analytics.md#comparing-a-large-scopes-vectors) of exactly those
vectors.

| `status` | What it means |
| --- | --- |
| `available` | every image it applies to has the evidence |
| `partial` | some of them have it |
| `missing` | none of them has it |
| `unavailable` | `diversity` only: there are too many vectors to compare for one answer, with a `reason` |
| `not_applicable` | the batch holds no image it applies to |

For `pixels`, an image counted in `unsupported_bit_depth` cannot be measured, so the status leaves
it out. It stays in `total`. `diversity` applies to every image.

The profile does not report licence evidence.

## At a terminal

```bash
visionset batch list --project road-signs
visionset batch create --project road-signs --name curated --asset "$ASSET"
visionset batch show "$BATCH"
visionset batch profile "$BATCH"
visionset batch rename "$BATCH" --name "Morning drive"
visionset batch add-assets "$BATCH" --asset "$ASSET"
visionset batch remove-assets "$BATCH" --asset "$ASSET"
visionset batch repin "$BATCH" [--allow-destructive]
visionset batch delete "$BATCH" [--yes]
visionset batch approve "$BATCH" --jobs-of 100 [--start]
visionset batch start "$BATCH"
visionset batch pre-label "$BATCH" CONNECTION [--minimum-confidence FLOAT] [--class-minimum-confidence CLASS=FLOOR]... [--replace-model-labels] [--geometry SHAPE ...]
visionset batch complete "$BATCH" [--promote]
visionset batch finish "$BATCH" [--promote]
visionset batch promote "$BATCH"
```

Each is one service call, and the listing carries the progress counts because a batch's name and
state do not say whether anybody has started on it. Its table shows `PRE_LABELED` beside
`ANNOTATED` and `SETTLED`: a batch a model has labeled reads 0 in both of those until somebody
judges the labels, so without it a run that worked looked like one that did nothing. To keep the
model's labels without review, `visionset job confirm-pre-labeled` settles a job's `pre_labeled`
assets in one call (see
[jobs.md](jobs.md#confirming-a-jobs-pre-labeled-frames-in-bulk)). `--start` and `--promote` are the next
command made in the same run - `approve` then `start`, `complete` or `finish` then `promote` - and
`ingest --start` is `approve` (one job) then `start` on the batch it filled. No transition is
added for them: `start` needs only `approved` and `promote` only `completed`, so the second call
is legal whenever the first succeeded, and each commits on its own. A refused second step
leaves the first step's state in place and the output names it. The MCP tools carry the same
pair as `start` and `promote` parameters, reported back as `started` and `promoted`.

**`--jobs-of N` is `BySize`; with no flag the batch becomes one job.** There is no flag for
`BySegments`, and that is a decision rather than an omission: its own contract is that the caller
has already decided the split, and the only caller that ever holds an exact partition is a program -
which has the SDK and the API. It is also the one partition that can be *wrong*, with four distinct
refusals, and putting it behind a shell's quoting of tuples of UUIDs is a way to meet all of them.
If it is ever wanted it arrives as `--segments FILE.json`.

`--jobs-of` carries `min=1` at the Click layer, because `BySize.size` is `gt=0` and a pydantic error
is not a `VisionSetError` - it would print a traceback rather than a sentence.

**`create`, `rename`, `add-assets`, `remove-assets`, `repin`, `show` and `delete` are each one
`BatchService` call**, so a CLI-only user can assemble, rename, re-pin and discard a batch
without an ingest or a correction batch. `delete` asks unless `--yes`, and a `completed` batch is refused before any
question is asked, because no confirmation lifts `BATCH_IMMUTABLE`. Neither membership edit deletes
an asset.

`promote` is here rather than under a dataset group because `DatasetService.promote` takes a *batch*
id and derives the dataset from it - the same argument its route makes.

## Over HTTP

The [API](api.md) is this service with the curation half left off.

```
GET  /projects/{id}/batches                          → 200 BatchPage
GET  /batches/{id}                                   → 200 BatchOut, with per-state counts
                                                        and the pre_label_run to show
PATCH /batches/{id}          { "name": … }           → 200 BatchOut
POST /batches/{id}/approve   { "partition": … }      → 200 BatchOut
POST /batches/{id}/start                             → 200 BatchOut
POST /batches/{id}/repin?allow_destructive=          → 200 BatchOut
POST /batches/{id}/complete                          → 200 BatchOut
POST /batches/{id}/finish                            → 200 BatchFinishedOut, the batch and
                                                        jobs_completed
GET  /batches/{id}/pre-label?connection_id=&geometries=   → 200 PreLabelPlanOut, the prompt,
                                                        every class left out of it, and
                                                        `produces` (the selection, if one)
POST /batches/{id}/pre-label { "connection_id": …, "minimum_confidence": …,
                               "replace_model_labels": …, "geometries": …,
                               "label_policy": … }
                                                     → 202 PreLabelFanOutOut, one row per open
                                                        job; `POST /jobs/{id}/pre-label` is the
                                                        same launch over a single job
POST /batches/{id}/promote                           → 200 AssetPage, the assets that entered;
                                                        queues an analytics refresh if any did
GET  /batches/{id}/profile                           → 200, the [batch profile](#profiling-a-batch)
GET  /batches/{id}/jobs                              → 200 JobPage
GET  /batches/{id}/assets?limit=&offset=&progress=&sort=   → 200 BatchAssetPage

POST   /projects/{id}/batches  { "name": …, "asset_ids": […] }  → 201 BatchOut
POST   /batches/{id}/assets    { "asset_ids": […] }             → 200 BatchMembershipOut
DELETE /batches/{id}/assets?id=&id=                             → 200 BatchMembershipOut
GET    /batches/{id}/deletion                                   → 200 BatchDeletionOut
DELETE /batches/{id}?confirm=true                               → 204
```

`progress` repeats per state and narrows `total` with it; `sort=confidence` puts the frame whose
weakest model label scores lowest first, unscored last, ties in membership order. Each item
carries `annotation_count`, `min_confidence`, `model_count` (labels a model wrote, scored or not),
`unscored_model_count` (those of them with no score, which `min_confidence` cannot show, since it
reads only scored labels), `classes` and `model_classes` (the distinct classes on the asset, and among the model's labels, sorted), and beside `allowed_actions` the `withheld_actions` a
writable frame still refuses ([jobs](jobs.md#what-a-job-and-an-asset-say-they-allow)), and
`observed`: every annotation of the asset a track observes, from any source, with the class that
track keeps it to ([annotations](annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks)).

**A batch is born from an ingest in the ordinary case**, and that has not changed: an ingest run
puts what it gathered into a batch (`batch_name` for a new one, `batch_id` to join an existing
draft - see [ingest.md](ingest.md)). What a gallery client needed and the API did not have was curating
one by hand, so creation landed with #312 and membership editing with #281, and **deleting a
batch landed with #376** - the last of the three, and the one that had to wait for somebody to
ask for it.

`DELETE /batches/{id}` takes the same `?confirm=true` gate every other destructive route takes,
and answers 409 `BATCH_IMMUTABLE` for a `completed` batch whether or not the flag is there. The
state check runs first, deliberately: a refusal naming `confirm=true` as the remedy would be
naming a flag that does not work.

### Editing membership

Both routes are `draft` only, which is what `edit_membership` in a batch's `allowed_actions`
declares - read the declaration, do not re-derive it. Past `draft` they answer 409
`BATCH_NOT_EDITABLE`, and no flag lifts it: the batch is already cut into jobs against a pinned
schema, so an added asset would belong to no job and a removed one would leave a job describing
work that no longer exists. From then on the way to exclude an asset is to mark it `skipped`.

The ids go in a **body** to add and in **repeated query parameters** to remove - the shape
`DELETE /jobs/{id}/annotations` chose, because a request body on DELETE is legal in OpenAPI 3.1
and stripped by enough proxies to be a bad thing to require. Both refuse an empty list: an edit
naming no asset would be a 200 that did nothing, which a caller reads as success.

The response is the batch **and** `changed` - the ids this call actually wrote:

```json
{ "batch": { "asset_count": 47, "…": "…" }, "changed": ["…", "…"] }
```

Both directions are idempotent, and `changed` is what makes that legible rather than lossy:
adding an asset the batch already holds, or removing one it does not, is a `200` with
`"changed": []`. Reporting only the final state would leave "removed 3" and "3 were already
gone" indistinguishable.

**Removing membership is not deleting an asset.** The asset stays in its project, keeps its
annotations and its blob, and stays in every other batch that carries it. Deleting an asset from a
project is not an operation this API has at all.

The lifecycle *is* on the wire, because nothing downstream is reachable without it - an
annotation may only be written into a batch that is `in_annotation`. Each move keeps the
refusal this service already makes: a non-draft approve and an unapproved start are 409
`INVALID_TRANSITION`, an empty batch is 409 `EMPTY_BATCH`, a project with no schema to pin is
404 `SCHEMA_NOT_FOUND`, and a batch with an unfinished job is 409 `BATCH_NOT_COMPLETE` on
`complete`. `finish` answers 409 `BATCH_NOT_COMPLETE` for an unsettled asset and 409
`INVALID_TRANSITION` outside `in_annotation`.

The **asset listing was the API's first paged collection**, and a batch of fifty thousand frames is why; the trunk's
own listing is the other one. `limit` and `offset` bound the *response*, never the read: `total` is the size of the whole batch, so a
client pages until it has seen `total` items rather than until the total moves. Each item
carries the job that holds it and where it has got to, both null while the batch is a draft -
because a draft has no jobs. That pair is a projection over `assets` and `jobs`, not a new
query; the partition is exact, so every asset appears under exactly one job.


## In the browser

The Overview's Batches table lists a project's batches, and a batch's panel beside it offers the
actions the row of `BATCH_TRANSITIONS` a batch is on allows - never a revert, because there
is none. *Rename…* is in the row's menu and in the panel, in every state. A batch shows no
schema pin until approval, since that is when the pin happens. The approval
dialog offers `single` and `by_size`; `by_segments` is the SDK's and the API's. See
[ui.md](ui.md#batches-and-a-machine-that-only-goes-forwards).

# Datasets

A project's dataset, or *trunk*, is the curated collection of assets available for release.
Each project starts with one empty dataset. Promote completed batches to add eligible assets,
and remove assets individually as you curate the collection.

`DatasetService` records membership changes in an append-only log. Use
[releases](releases.md) to freeze a snapshot of the trunk and its labels.

```python
from visionset.kernel.services import DatasetService, ProjectService, WorkspaceService

with WorkspaceService.open("./road-signs") as workspace:
    datasets = DatasetService(workspace)
    dataset = ProjectService(workspace).get_dataset(project.id)

    datasets.promote(batch.id)  # the batch must be `completed`
    datasets.assets(dataset.id)  # what is in the trunk, in arrival order
    datasets.remove_asset(dataset.id, asset.id)  # curate it back out
    datasets.changes(dataset.id)  # everything that was done, oldest first
```

## Work gets in through one gate: a completed batch

```python
datasets.promote(batch_id)  # BatchNotComplete unless the batch is `completed`
```

Not an approved batch, not one that merely looks finished. `BatchService.complete` already
derives completion from the jobs rather than taking a caller's word - see
[batches.md](batches.md) - so this service leans on that derivation instead of re-deriving it.
Asking only whether the batch reached `completed` is enough, because reaching it *meant* every
job was done and every asset settled.

`BatchNotComplete` is the same error `BatchService.complete` raises, deliberately. Both say
"this batch's work is not done" and both are fixed by finishing it; a second error name would
only make a surface catch two words for one condition. It is the same choice
`BatchNotInAnnotation` represents for `JobService` and `AnnotationService`.

### Which assets: `PROMOTABLE_PROGRESS`

`{annotated, accepted}` - in `kernel/domain/task.py`, beside `SETTLED_PROGRESS`.

The two sets are equal today except for one state, and the difference is the whole point:

| Set | Means |
| --- | --- |
| `SETTLED_PROGRESS` | Does not block the **job** from completing. `{annotated, skipped, accepted}` |
| `PROMOTABLE_PROGRESS` | Belongs in the **trunk**. `{annotated, accepted}` |

`skipped` is the one settled state left out. It is a person's decision *against* labeling that
asset - recorded rather than erased from the batch, which is exactly why `remove_assets` refuses
after approval - and promoting it would put back what that person kept out.

`PROMOTABLE_PROGRESS` is written out rather than derived as `SETTLED_PROGRESS - {skipped}`. A
subtraction would quietly promote the next settled state somebody adds; whether a state belongs
in the trunk should have to be decided, not inherited. Every promotable state must still be a
settled one - promotion only happens from a completed batch - and a test asserts that direction.

### The trunk carries assets; annotations ride along

There is no membership row for a label, and there never will be. An `Annotation` hangs off its
`asset_id`, so admitting the asset admits everything drawn on it. `DatasetMember` is
`(dataset_id, asset_id)` and that is all it is - a second table would be a second thing to keep
in step with the first, with nothing gained.

Two consequences, both settled policy (audit G5) and both worked through in
[batches.md](batches.md#what-the-trunk-projects-one-set-per-asset-never-one-per-round):

- **The trunk projects one annotation set per asset, never one per round.** A correction batch
  over a promoted asset opens on the labels already there and edits them in place, so it
  *replaces* rather than accumulating - and deleting a box is therefore expressible. Two
  completed batches over one asset hold whatever the last **writer** left, in either promotion
  order.
- **The projection is live.** An edit inside an open batch reaches the trunk when it is saved,
  not when the batch is promoted; membership is the thing promotion gates. Snapshotting would
  mean the trunk naming annotations too, which is the second table this section refuses. A
  published `Release` is unaffected - its manifest is a frozen blob and its hash is the
  contract.

### Which assets join: reviewed, not merely labeled

| An asset in the batch | Joins the trunk | In a release and an export |
| --- | --- | --- |
| `annotated` with labels | yes | its labels |
| `annotated` with no labels - a person reviewed it and drew nothing | yes | a member with an empty label list; exporters write it as a negative where the format has a way to say so |
| `accepted` | yes | its labels |
| `skipped` | no | absent |
| `pre_labeled` - only a model's unreviewed labels | no; it also keeps the batch from completing | absent |
| `unannotated` | no; it keeps the batch from completing | absent |

The table describes promotion. An asset already in the trunk is not removed when a later
correction marks it `skipped` or `pre_labeled`: it stays a member and is released.

A label does not make an asset promotable, and the lack of one does not make it unpromotable:
the progress state does. A format's negative-sample handling is its own; whether an empty
asset is written, and how, is stated per format in [releases](releases.md#exporting).

### Order

Membership lands in the **batch's** asset order - which is ingest order - not in the order the
jobs happen to be walked. How a batch was partitioned into segments is an implementation detail
of how the work was cut up, and it has no business deciding how the dataset reads. A later
promotion appends; it never reshuffles what is already there.

### Idempotency

Promoting the same batch twice adds nothing the second time, returns `[]`, and **appends no
entry to the log** - an append-only record of mutations should not fill up with calls that
changed nothing. That also makes a re-run after a partial failure safe.

The idempotency is a union against what is *currently* in the trunk, and it has no memory of
removals: promoting a batch again does put an asset back that a curator took out of it. That is
the documented way back. The alternative - filtering promotions through the change log - would
make the audit record load-bearing for behaviour, so that reading it wrong and doing the wrong
thing become the same bug. Promotion answers only *what does this batch have that the trunk does
not*.

**The server then refreshes analytics.** A promotion over REST that added assets queues a
background [analytics refresh](analytics.md#stored-answers). The CLI and MCP do not; they have
`dataset refresh-analytics` and `refresh_analytics` for it.

At a terminal that gate is `visionset batch promote BATCH_ID`, which prints the ids of the assets it
admitted - none, when there were none to admit, because promotion is a union and a second call is a
no-op. `visionset dataset remove-asset ASSET_ID --project P` takes one asset out, and
`visionset dataset changes --project P` reads the log above, a page at a time.

### Which surface reaches curation

| Operation | SDK | REST | Browser | CLI | MCP |
| --- | --- | --- | --- | --- | --- |
| Promote a batch | `promote` | `POST /batches/{id}/promote` | yes | `batch promote` | `promote_batch` |
| Remove an asset | `remove_asset` | `DELETE /datasets/{id}/assets/{asset_id}` | yes | `dataset remove-asset ASSET_ID --project P` | no |
| Read the membership log | `changes` | `GET /datasets/{id}/changes` | the *Changes* panel | `dataset changes --project P [--limit N] [--offset N]` | `list_dataset_changes` |
| Open a correction batch | `create_correction` | `POST /batches/{id}/corrections` | yes | `batch correct BATCH --name N` | `create_correction_batch` |
| [Correct an analytics selection](batches.md#correcting-an-analytics-selection) | `CorrectionService.create` | `POST /analytics/selections/{token}/corrections` | yes | `analytics correct TOKEN --name N` | `create_selection_corrections` |

Removal is deliberately not an MCP tool: what a dataset should contain is a person's judgement,
not a step in producing one, so editing the trunk's membership is not an agent workflow
([mcp.md](mcp.md#what-is-not-here-and-why)). The CLI and REST remove with no prompt, because
removal destroys nothing. The CLI and MCP read the log oldest first, 100 entries a page by
default and at most 1000; `total` counts the whole log. The browser reads it, newest first, in
the working copy's *Changes* panel; it has no view of it beyond that.

### What a release sees of the trunk

Publishing freezes the live labels of every member, so a release taken while a batch is open
could contain labels nobody has reviewed: an edited box as edited, a deleted box as gone,
and a model's proposal as it stands. Publishing therefore **refuses** in that case, with 409
`RELEASE_HAS_UNREVIEWED_WORK` (CLI exit 1, MCP error envelope), unless the caller consents. A
member whose labels were all deleted in an open batch is refused outright, consent or not
([below](#a-member-emptied-under-open-work)).

The rule. Any batch in the dataset's project that is not `completed` - a correction or an
ordinary batch - blocks when one of its jobs holds a current member of the dataset with a
recorded move: `annotation_job_asset.touched_at` is set, which a label save, deletion, model
proposal, skip, progress change or track edit (observe, start, unobserve, merge, split,
delete) writes and approval seeding never does. A draft batch (no jobs
yet), an approved or started one nobody has worked, and no open batch at all
block nothing. A completed batch blocks only over a member it
[emptied and did not settle](#a-member-emptied-and-never-settled). A member
removed from the dataset does not count. A batch that has been worked and then put back
as it was still blocks, because the record of work is what is read, not the labels. A move
recorded before that column existed (before 0.0.1b3) reads as untouched.

The refusal's `detail` lists the blocking batches (`batch_id`, `batch_name`, `asset_count`, and up
to 20 `asset_ids`), at most 20 batches, with `batch_total`, the number of blocking batches, and
`asset_total`, the distinct assets across all of them; both totals are exact. Nothing is written:
no release row, no tag, no manifest blob. The check runs under the store's write lock, so an
edit saved while a publish is deciding waits for it instead of slipping in afterwards.

**Remedy:** finish the batch and promote it, then publish again; or leave it untouched. An emptied
member has [its own remedy](#a-member-emptied-and-never-settled).

**Finishing lifts the guard, by design.** The trunk is a live projection of the labels, and
completing a batch is what ends its claim on a release. Completing it stops it blocking even when
work in it was skipped or never reviewed: a model proposal moved to skipped before completing, or
an edit nobody looked at again, stays in the trunk as it stands, and a later release includes it
without consent. This is the settled policy, not a pending one: completion runs no extra check, and
skipping drops no labels. Review the work before completing the batch. The one exception is a member
the batch left with no label and skipped: there is no label to include, only a negative nobody
stated, so it [still needs consent](#a-member-emptied-and-never-settled).

To snapshot the saved work as it stands anyway, consent: `allow_unreviewed: true` on `POST
/datasets/{id}/releases`, `--allow-unreviewed` on `visionset release publish`, `allow_unreviewed`
on the MCP `publish_release` tool, or the *Publish anyway* tick in the browser's publish dialog, which
sends the same flag once and does not remember it. It is the responsible person's decision, not an agent's. The
labels frozen are the ones publishing would have frozen without the guard, and **the manifest
records the consent**: when consent lifted the guard, it carries `unreviewed_consent.asset_ids`,
every member the refusal would have counted, uncapped and sorted, and is written as manifest
version 14, so the release's hash differs from one of the same labels published without it. The
release row caches the count as `unreviewed_asset_count` (`ReleaseOut`, the CLI and MCP release
documents), and `verify` cross-checks it. Consent given when nothing blocked records nothing, and
the manifest is what it would have been without the flag. A release published later, after the
batch is completed and promoted, is a different release with a different manifest hash; the
earlier one does not change.

#### A member emptied under open work

A member that carried labels when an open batch began and carries none now would be frozen with an
empty label list, which reads as a reviewed negative although nobody has reviewed the deletion.
Consent cannot make that true, so publishing **refuses** it whatever `allow_unreviewed` says, with
409 `RELEASE_HAS_DELETED_LABELS` (CLI exit 1, MCP error envelope, no `retry_with`).

The rule. A batch that is not `completed` blocks when one of its jobs holds a current member with
a recorded move (`touched_at`, as above), the asset carried at least one annotation when that job
was cut over it at approval (`annotation_job_asset.began_labeled`), and it carries none now. How
the labels went does not matter - an annotation delete, or deleting a track with its annotations -
because the rule compares what the job began with against what the
asset holds at publish. A genuine negative that somebody labeled and cleared again in the open
batch began with nothing, so it is not refused, and with consent it is released as a negative
again. This guard is checked before the consent guard, and its `detail` has the same shape.

**Remedy:** mark the asset `annotated` and finish the batch, which confirms the deletion; label the
asset again; or remove it from the dataset. Job rows written before workspace format 30 carry no
`began_labeled` and never block here.

#### A member emptied and never settled

Skipping the emptied asset and completing the batch, or deleting the batch, ends the open work but
says nothing about the image. Its labels stay deleted, and it reads as **unreviewed**, not as a
negative: publishing refuses with `RELEASE_HAS_UNREVIEWED_WORK` until somebody consents, and the
manifest names it in `unreviewed_consent` when they do. Analytics, the quality report and the batch
profile read the same rule.

The rule. It looks only at an asset that carries no label now.

- **It was emptied** when a job began with labels on it (`began_labeled`), was worked on it
  (`touched_at`), and its batch is completed with the asset not `annotated` or `accepted`, or is
  not completed. Deleting a batch deletes its jobs, so the deletion keeps this record for each
  asset that stays, with the batch's id and name, whether or not it holds a label at that moment.
- **It was settled** when any other job was worked on it and holds it as `annotated` or `accepted`.
  A state seeded at approval that nobody touched settles nothing.
- The asset is unreviewed when nothing settled it later than it was last emptied.

An asset that began with no labels is not affected, and neither is a skipped one that kept its
labels. Removing an asset from the dataset and promoting it again keeps the record.

**Remedy:** open a new correction over the asset, mark it `annotated` to confirm it is empty, or
label it again, and complete it; or remove it from the dataset; or consent.

Limits:

- When two open batches hold one asset, the record cannot say which of them deleted the label. Work
  in either that is later than the other's judgment can ask for consent although the asset was
  settled. A batch that began before the asset had any label is no evidence, even if it is the one
  that deleted a label another batch wrote in the meantime.
- A correction approved while the asset still had its label opens with it already `annotated`. If
  another correction empties it, marking it `annotated` in the first changes nothing and does not
  settle it. Open a new correction for that.
- Nothing is recorded for a batch deleted before workspace format 50, nor for a job row from before
  format 30.
- A release already published is not reinterpreted. One published before this rule may hold such an
  asset as a negative with no consent recorded, and its manifest cannot tell it apart.

## Curating: `remove_asset`

```python
datasets.remove_asset(dataset.id, asset.id)  # True if it was in there, False if not
```

Removing an asset the dataset does not hold is a no-op returning `False`, and writes no entry -
the same reading `BatchService.remove_assets` gives a membership edit that changes nothing.

**Membership is all that goes.** The asset stays, its annotations stay, and its blob stays:
content is hash-addressed and shared, so no dataset can know whether it is the last owner, and
`BlobStore` has no `delete` at all. A Release that already named the asset is untouched - a
release is a snapshot, and curating the trunk afterwards does not reach back into it.

### There is no `confirm=` here

`remove_asset` is the second documented exception to the rule in `ConfirmationRequired`'s
docstring, alongside `AnnotationService.delete`. Curation is a curator's edit loop, not the
destruction of a lifecycle entity: nothing is destroyed, and the log entry it appends is what
makes the state before the removal still a thing on the record - so re-promoting is an informed
decision rather than an undo nobody kept.

An exemption is a decision written down in `errors.py`. There is no third one.

## Quality of the trunk

`QualityService.assess_dataset(dataset.id)` reports what a publish of the trunk, as it stands, would
freeze and refuse: an empty trunk, labels the active schema rejects, unreviewed work,
missing media, classes with no examples and assets nobody labeled or settled as empty. It
reads metadata only and changes nothing. A reviewed-empty asset is a valid negative sample and is
not flagged. See the [quality report](quality.md).

## The change log

```python
datasets.changes(dataset.id)  # oldest first
```

Every mutation appends one `DatasetChange`; nothing ever updates or deletes one. Entries carry
a timezone-aware UTC `occurred_at`, an `actor`, and the ids the operation was about:

| `operation` | Written when | `subject_ids` |
| --- | --- | --- |
| `promote` | assets entered the trunk | the batch, then the assets it contributed |
| `remove_asset` | one asset left it | the one asset |

Keeping the batch in the promote entry is what makes the log answer *where this came from* and
not only *what changed* - without a column that only one of the two operations could ever fill.

`DatasetOperation` (in `kernel/domain/dataset.py`) is the enum a **writer** picks from.
`DatasetChange.operation` is deliberately a plain `str`, not that enum: a log outlives the build
that wrote it, and narrowing the field would make an entry naming an operation this build has
never heard of fail to load - turning a forward-compatible record into an unreadable one.

`actor` is whatever the caller passes. REST, the CLI and MCP pass their surface name - `rest`,
`cli` or `mcp`, the values of `DatasetActor` - not a person: `AuthProvider` verifies tokens and
does not yet resolve anyone, and a credential is never recorded. A direct SDK call that passes
none writes `null`.

## What the trunk does not depend on

Deleting the **batch** that fed it leaves membership and the log alone: members hang off the
dataset and the asset, never off the unit of work that produced them. Deleting the **project**
takes everything, dataset included - see [projects.md](projects.md).

## Naming

`DatasetService` never names a dataset. `Dataset.name` mirrors its project's and moves with it
under `ProjectService.rename`, in one transaction. One door per entity.

## Over HTTP

The [API](api.md) is this service, plus one route that lives elsewhere.

```
GET    /projects/{id}/dataset                        → 200 DatasetOut
GET    /datasets/{id}                                → 200 DatasetOut
GET    /datasets/{id}/stats                          → 200 DatasetStatsOut
GET    /datasets/{id}/assets?limit=&offset=          → 200 AssetPage
DELETE /datasets/{id}/assets/{asset_id}              → 204
GET    /datasets/{id}/changes                        → 200 DatasetChangePage
GET    /datasets/{id}/quality                        → 200 QualityReportOut
GET    /datasets/{id}/image-signals                  → 200 ImageSignalReportOut
GET    /datasets/{id}/image-measurements             → 200 ImageMeasurementStatusOut
POST   /datasets/{id}/image-measurement-jobs         → 202 BackgroundJobOut
GET    /datasets/{id}/analytics-refresh              → 200 AnalyticsRefreshStatusOut
POST   /datasets/{id}/analytics-refresh-jobs         → 202 BackgroundJobOut
GET    /datasets/{id}/outliers                       → 200 EmbeddingOutlierReportOut
GET    /datasets/{id}/representativeness             → 200 EmbeddingRepresentativenessReportOut
GET    /datasets/{id}/subset                         → 200 EmbeddingSubsetReportOut
POST   /datasets/{id}/suspect-annotations            → 200 SuspectAnnotationReportOut
POST   /datasets/{id}/review-queue                   → 200 ReviewQueueOut
POST   /batches/{id}/promote                         → 200 AssetPage
```

**The collection route is singular**, because the relation is. A project has exactly one
dataset, created in the same transaction as the project, and `GET /projects/{id}/dataset` is a
*discovery* route rather than a listing - the way a client holding a project id gets the dataset
id every other route wants.

**Promotion hangs off the batch, not off the dataset.** `promote` takes a batch id and derives
the dataset from it, so a `dataset_id` in the path would be a segment no service ever checks -
and a path parameter nobody validates is a lie a client will eventually rely on. It is also
where the refusal lives: promoting is what a completed batch is *for*.

**The asset listing is the API's second paged collection**, after the batch one. The trunk
accumulates every batch a project ever completed, so it is the other collection that can hold
fifty thousand items. The same caveat applies: `limit`/`offset` bound the **response, not the
read** - `total` is the size of the whole trunk, so a client pages until it has seen `total`
items rather than until `total` moves, and an offset past the end is `200` with an empty list.

**Each listed member says where it came from.** `class_counts` is the per-class label count on
that asset (`label_classes` stays as the bare names). `promoted_by_batch_id` and `promoted_at` are
read off the `promote` entry in the change log that brought the asset in - the latest one, for an
asset removed and promoted again - and are `null` when no entry names it, since a member row
carries no timestamp of its own. `release_tags` lists, oldest first, the releases whose manifest
names the asset; the cost is one manifest read per release of the dataset, not one per member.

**`DELETE` answers 204 whether or not the asset was a member.** An id that was never in the
trunk leaves it in exactly the state the caller asked for, and reporting that as a 404 would
make a retry of a successful request look like a failure. It is also the one delete in the API
with **no `confirm` gate**, for the reason above: curation destroys nothing.

`DatasetStatsOut.classes` is a list of rows rather than an open object, so a generated client
gets a real type instead of a `Record<string, number>` - the `ProgressCounts` reason, except
that the fixed-field trick is unavailable here because the classes come from a schema somebody
authored. A class the schema declares but nobody used is **absent**: which classes exist is a
fact about the schema, and `GET /projects/{id}/schema` is where to read it.

`DatasetChangeOut.operation` stays an open `str` on the wire as well as in the domain. An entry
written by a later VisionSet, naming an operation this build has never heard of, must still be
readable; typing it as an enum here would put the narrowing back one layer up.

## Errors

| Error | When |
| --- | --- |
| `BatchNotFound` | No batch with that id in this workspace - including one in a *different* workspace, which reads as missing rather than as forbidden. |
| `BatchNotComplete` | `promote` was given a batch that has not reached `completed`. |
| `DatasetNotFound` | No dataset with that id in this workspace. Distinct from the `WorkspaceCorrupt` a project with no dataset raises: that one is the 1:1 invariant breaking on disk. |
| `WorkspaceCorrupt` | A member names an asset that is not stored, or a dataset names a project that is not. Both are `ON DELETE CASCADE` guarantees failing - a dataset that quietly held less than it says would build a Release that is short, with nothing saying why. |

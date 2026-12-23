# A selection is corrected per original batch

Status: **accepted** ([#2027](https://github.com/Robomous/VisionSet/issues/2027)). In force in
`kernel/domain/correction.py`, `CorrectionService` and the
[correction of a selection](../../batches.md#correcting-an-analytics-selection) on REST, the CLI,
MCP and the browser.

An analytics selection is made over a dataset or a release, so its assets can come from several
batches. A correction batch corrects exactly one completed batch and records it in
`parent_batch_id`.

## The rule

- **One correction batch per original batch.** An asset's original batch is the one whose
  promotion last put it in the dataset, which the dataset's change log records and
  `promoted_by_batch_id` shows. Each correction names that batch as its parent.
- **An asset that cannot be corrected is left out, and counted.** The first of these that applies
  is the reason: it is no longer in the dataset (`not_in_dataset`), no promotion is recorded for it
  (`no_original_batch`), or a batch of the project that is not `completed` already holds it
  (`in_open_batch`). Nothing is dropped without a reason.
- **A selection names assets.** One reached at several frame occurrences is corrected once.
- **The plan and the creation are one derivation.** The plan says what would be created, under
  which names, what is left out and whether creating is accepted. Creating derives it again under
  the store's write lock and writes every batch or none.
- **No release is written.** Selecting from a release corrects the dataset's current labels.

## What it forbids

- A correction batch without a parent, or with one parent standing for several.
- A client that works out for itself which selected assets are correctable.
- Creating a second open batch over the same assets by sending a selection twice.

## Why not one batch for the whole selection

It would need no parent or several. With none, the record of what was corrected is lost exactly
where a correction exists to keep it. With several, every reader of lineage would have to handle a
set, and which parent an asset came from would still have to be looked up.

## Why an asset in an open batch is left out

Labels belong to the asset, so two open batches over one frame edit the same labels while each
keeps its own progress, and nothing reconciles the two. The open batch is already the place to
correct that frame. The same rule makes a repeated send harmless: the first one's batches are open.

An ordinary correction of one batch, `BatchService.create_correction`, does not apply this rule. A
person who names a batch and its frames has decided; a selection is found by a measurement.

## Why eligibility is judged again

Another client can remove an asset, or open a batch over it, between the plan and the creation. The
result therefore repeats what was left out, and may differ from the plan shown before it.

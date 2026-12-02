# A bulk confirmation is recorded as one

Status: **accepted** ([#1455](https://github.com/Robomous/VisionSet/issues/1455)). Implemented and in force.

Keeping a model's labels on many frames at once without looking at them rides the same edge a
person rides on one frame, `pre_labeled → annotated`, and nothing else. It is never recorded as a
review, the labels stay the model's, and each frame it moves is marked as moved by it.

## The rule

`JobService.confirm_pre_labeled` is the one implementation, and REST, the CLI and MCP each call it
once per job. It:

- moves each `pre_labeled` frame of the job by `AssetAction.CONFIRM`'s edge, through the same
  transition table `mark` consults, in one transaction;
- never writes a label, so `provenance: "model"`, `model_ref` and `confidence` survive unchanged
  into the trunk when the batch completes;
- stamps `annotation_job_asset.bulk_confirmed` in the same guarded write as each move, and every
  later move on the frame clears it. `BatchAssetOut.bulk_confirmed` publishes it.

`min_confidence` narrows which frames move; it does not change what a moved frame says. A frame
with no label, or with one a model did not write, never moves: confirming it would record a
judgment of something the model did not produce.

## What it rules out

- **Landing `accepted`.** `review_pending → accepted` is a reviewer taking submitted work. A bulk
  call that wrote `accepted` would claim a review nobody performed, and `job mark --help` once
  offered exactly that choice with no sign it was unreachable from `pre_labeled`.
- **Rewriting provenance.** Turning the labels into `human` ones, or giving them a new
  `model_ref`, would erase the one record that says a model drew them.
- **A new progress state.** `bulk_confirmed` is a mark on the row, not a seventh `AssetProgress`.
  A new state would change `SETTLED_PROGRESS`, `PROMOTABLE_PROGRESS`, every transition table, the
  capability matrix and every client's copy of them, to say something a mark already says; and the
  frame's lifecycle after a bulk confirmation is exactly an `annotated` frame's.
- **A second spelling of the edge.** The browser's per-frame **Confirm labels** and the bulk call
  are one edge in one table. A bulk path that decided legality for itself would drift from it.

## What would go wrong without it

The CLI could only settle a pre-labeled batch one `job mark` at a time, so the workaround was a
shell loop that recorded nothing about having been one: a frame settled by a loop over 95 ids read
exactly like a frame a person opened, looked at and confirmed. Giving that workflow a named door
makes its use recorded, at the frame, for as long as the frame stays where the bulk call put it.
The mark is one-sided: it says the bulk call moved the frame, and its absence proves nothing,
since a per-frame loop is still possible.

## What it does not decide

A bulk confirmation still counts as a person's confirmation for the cross-batch rule (#1211,
#1212): somebody chose to stand behind those labels, and a replacing pre-label run in another
batch leaves them alone. The release manifest does not yet record which members were confirmed
in bulk; the mark lives on the job row, so it is visible while the batch is listed, not in a
published artifact.

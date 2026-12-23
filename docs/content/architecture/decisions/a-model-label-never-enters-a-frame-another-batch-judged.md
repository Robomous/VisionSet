# A model's pre-label never enters a frame another batch judged

Status: **accepted** ([#1801](https://github.com/Robomous/VisionSet/issues/1801)). Implemented and in force.

A frame may sit in several open batches, and each batch's job keeps its own progress for it. A model
pre-label write is admitted on one job's progress alone, so it could land on a frame that another
batch's person had already judged, after a label there was deleted from this batch. Completing a
batch does not promote it, so the same could happen between the two: the batch is completed, the
frame is emptied and pre-labeled elsewhere, and promoting the batch carries the model's label into
the dataset as judged.

## The rule

A model's first write onto a frame is refused (`confirmed_elsewhere`, asked with
`first_write_into`) when another batch holds that frame at `annotated`, `review_pending` or
`accepted` and either:

- that batch is **still open** and a person's stamped move put the frame there. A state seeded at
  approval that nobody moved is nobody's confirmation; or
- that batch is **completed** and the frame is **not in the project's dataset**. A seeded state
  counts here, because completing the batch is somebody standing behind it, as on the replacing
  path.

A frame the other batch `skipped` is never refused: promotion leaves it behind.

- The door, `AnnotationService.enter_unreviewed`, refuses it with `AssetNotWritable`.
- A pre-label run passes such a bare frame over before it asks the model, and counts it in
  `assets_protected`. A frame that already carries labels was never a target and is not counted.
- This job's own earlier writes do **not** excuse it. The replacing path lets a job redo its own
  labels written after a confirmation; a first write has none, and a person's delete here is a
  stamped write that says nothing about what the other batch judged.

## Why dataset membership is the line

What the rule prevents is a promotion admitting a label nobody judged. Promotion adds the frames
the dataset does not hold yet, so a completed batch can still do that exactly while the frame is
outside it. Once the frame is in, the batch has nothing left to admit, and refusing further would
turn every completed batch's frames into permanent no-go ground, including one a later correction
emptied so that it could be labeled again. Membership is read in the same transaction as the
write, and only when a completed batch holds one of the frames.

## What it rules out

- **Refusing the delete instead.** It would protect the person's judgment at its source, but it
  reaches every surface that deletes labels and changes behaviour for people, not for a model.
- **Invalidating the other batch's judgment.** It would need a new progress state or a new
  invalidation edge, and every client's copy of them.
- **Reconciling the two jobs' progress.** Nothing else about overlapping batches changes.

## Accepted limits

- **A frame already in the dataset.** A completed batch no longer refuses it. The dataset is a
  live projection of the labels, so a pre-label on such a frame, once emptied, is in the dataset
  as soon as it is written, before anybody judges it. Publishing is refused with
  `RELEASE_HAS_UNREVIEWED_WORK` while the batch that wrote it is open, unless the caller passes
  `allow_unreviewed`. Completing that batch lifts the refusal: a `pre_labeled` frame must be
  settled first, but moving it to `skipped` keeps the label, and a later release then includes it
  without consent
  ([what a release sees of the trunk](../../datasets.md#what-a-release-sees-of-the-trunk)).
  Taking the frame out of the dataset and promoting the completed batch again puts it back with
  whatever labels it then holds.
- **A frame another open batch only seeded `annotated`.** A batch cut over a frame that carries a
  person's label, then a delete and a pre-label in another batch, still lands the model's label
  there, and the first batch can complete and promote it without anybody having looked.

## What it does not decide

A **person** deleting or editing, in one batch, labels another batch confirmed is still not
reconciled; neither is the confirm-versus-view race. Both are listed in the
`dataset-lifecycle-safety` guidance. This rule only stops a model from writing where a person
elsewhere has already decided.

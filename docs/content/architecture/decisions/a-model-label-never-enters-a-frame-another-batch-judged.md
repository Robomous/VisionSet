# A model label never enters a frame another open batch judged

Status: **accepted** ([#1801](https://github.com/Robomous/VisionSet/issues/1801)). Implemented and in force.

A frame may sit in several open batches, and each batch's job keeps its own progress for it. A model
pre-label write is admitted on one job's progress alone, so it could land on a frame that another
batch's person had already judged, after a label there was deleted from this batch.

## The rule

A model's first write onto a frame is refused when another batch **still open** holds that frame
at `annotated`, `review_pending` or `accepted` by a person's stamped move (`confirmed_elsewhere`,
with `first_write=True`). A seeded state nobody moved is nobody's confirmation.

A completed batch does not count here, unlike on the replacing path: it has already promoted what it
judged, and a later correction batch may legitimately have emptied the frame, so a model may label
it again.

- The door, `AnnotationService.enter_unreviewed`, refuses it with `AssetNotWritable`.
- A pre-label run passes such a frame over before it asks the model, and counts it in
  `assets_protected`.
- This job's own earlier writes do **not** excuse it. The replacing path lets a job redo its own
  labels written after a confirmation; a first write has none, and a person's delete here is a
  stamped write that says nothing about what the other batch judged.

## What it rules out

- **Refusing the delete instead.** It would protect the person's judgment at its source, but it
  reaches every surface that deletes labels and changes behaviour for people, not for a model.
- **Invalidating the other batch's judgment.** It would need a new progress state or a new
  invalidation edge, and every client's copy of them.
- **Reconciling the two jobs' progress.** Nothing else about overlapping batches changes.

## What it does not decide

A **person** deleting or editing, in one batch, labels another batch confirmed is still not
reconciled; neither is the confirm-versus-view race. Both are listed in the
`dataset-lifecycle-safety` guidance. This rule only stops a model from writing where a person
elsewhere has already decided.

# A saved view records its evidence and never recomputes

Status: **accepted** ([#1783](https://github.com/Robomous/VisionSet/issues/1783)). In force in
`kernel/domain/curation_view.py`, `CurationViewService` and the
[curation views](../../curation.md) on REST, the CLI and MCP.

A **curation view** is a project's named question over curation evidence: one of the
computations the kernel already has, its scope, and every knob it takes. It keeps immutable
revisions, and a revision that holds a result records what that result was computed from.

## The rule

- **A view wraps, never reimplements.** Each kind calls an existing computation (analytics
  selections, the analytics review queue, the subset preview, near duplicates, split leakage)
  and validates its parameters with that computation's own query model. A view can ask for
  nothing the computation would refuse, and adds no scoring of its own beyond the review queue's
  stated weights.
- **The stored spec is normalized.** Every default is written into it before it is stored, so a
  spec saved today means the same thing under a build with other defaults, and equal specs have
  equal canonical bytes.
- **A revision is immutable.** Revising, running and freezing each add a revision; none edits one.
  `query` revisions are rerunnable; `frozen` ones keep an ordered result, and running a view whose
  newest revision is frozen is refused rather than silently replacing it.
- **Evidence is recorded, then compared, never refreshed on read.** A computed revision stores
  the scope's evidence revision, the algorithm's identity and, for a kind that reads vectors, the
  identity of the vectors it read, each read before and after the computation; a run whose
  evidence moved in between is refused rather than stored. Reading compares each with its current value and reports
  `fresh`, `stale` or `missing`. Nothing recomputes until someone asks for a run or a freeze.
- **Review status is the view's own.** An item's `pending`, `reviewed` or `skipped` lives on the
  view and writes through to nothing: not a label, an asset's progress, a job, a dataset or a
  release.
- **A view is project-scoped.** Another project's view reads as not found, a spec naming another
  project's dataset or release is refused, and deleting a view deletes only the view.

## Why not recompute on read

A view that refreshed itself whenever it was opened would show a different list to the person
who saved it and the person who reads it tomorrow, with nothing saying it moved. Reviewing a list
that reorders under you loses work. Reporting staleness keeps the result the reviewer saw and
says why it may no longer hold; the person decides when to run it again.

## Why not write review decisions through

A curation list names labels and assets, so marking an item reviewed could plausibly confirm a
label, skip a frame or adjust a job. Every one of those has its own lifecycle, gate and audit
trail, and a second path into them from a saved list would bypass all three. A view records that
a person looked; acting on what they saw stays with the operations that own it.

## Why the spec is stored and not just the result

A frozen list alone cannot say whether it is current, and a stored query alone cannot say what
someone reviewed. Keeping the normalized spec beside the result, with the evidence digests, is
what lets the same row answer both: it reruns to the same result while the evidence holds, and it
shows which part moved when it does not.

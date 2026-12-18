# A pipeline is a specification with a content-derived id

Status: **accepted** ([#1754](https://github.com/Robomous/VisionSet/issues/1754)). Implemented and in force.

A composite inference pipeline is a value a caller sends with a request, never a row the
workspace stores. Its identity is derived from what it says.

## Decision

- A pipeline is `PipelineSpec`: ordered typed stages, each an id, a role from the closed set a
  [composite record](a-composite-label-records-every-stage.md) names, a connection, an optional
  pinned model revision and replayable parameters. Stages are listed in the order they run, and
  the last is the model whose output is the label.
- `pipeline_id` is the SHA-256 of the canonical specification. Equal content is one pipeline
  wherever it is written down; any change to a stage is another one.
- Every pipeline passes one gate, `validate_pipeline`, before any runner is built: the graph,
  then the request, then each stage's connection, pinned revision and offers through the same
  negotiation a single model's request uses.
- The detector-and-segmenter and detector-and-pose requests are shorthand for two built-in
  specifications and run through the same gate and the same stage runners.
- A pinned revision is compared with what the connection runs now and refused when they differ;
  it never selects a revision.

## What it rules out

- No pipeline table, registry or migration. A stored pipeline would be a second place a label's
  authorship is decided, with a lifecycle of its own to keep in step with the connections it names.
- No new role, port or wire enum for a stage. A stage the composite record cannot name cannot run.
- No `pipeline_id` on a proposal origin or a label. The stages already carry every connection,
  model, revision, driver and parameter, and an origin field would change the id of every existing
  composite proposal.
- No prompt contents, free text or credential in a stage's parameters, on the composite record's
  own rules.
- No change to what the shorthand proposes: its origins, components and proposal ids are pinned
  by tests.

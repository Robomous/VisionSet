# A composite label records every stage

Status: **accepted** ([#1583](https://github.com/Robomous/VisionSet/issues/1583)). Implemented and in force.

A label made by a pipeline - a detector's box prompting a segmenter - names every model that
shaped it, not only the last.

## Decision

- The existing inference record, `InferenceProvenance`, gains `components`: an ordered list of
  stages, each with its role, model id and revision, task, prompt kind, driver and parameters.
- The last stage is the one that produced the label. It matches the record's own `model_id` and
  `model_revision`, so every reader that knows the single-model record still reads the right
  author.
- A composite record has at least two stages and each role appears once. An empty list is a
  single model.
- `parameters` hold only replayable values such as a threshold or a limit. Names that suggest a
  prompt, free text or a credential are refused, and string values are short tokens, so a prompt's
  contents and a secret cannot reach the record.
- A proposal's origin carries the same stages with the connection that ran each, and goes stale
  when any one of them changes.

## What does not change

- No schema change to release manifests. The record is not a manifest field, so no release hash
  and no verification moves.
- A single-model row keeps its id. A record's id is derived from its content, and an empty
  `components` is left out of what is hashed.
- Migration 34 is additive: one column, no backfill, no rewrite. An older label has no stages
  because none were recorded, not because it had none.
- Removing a connection still destroys a configuration, not work: each stage is copied onto the
  record, never referenced.

## Why not a second record

A separate pipeline entity would give every reader two places to look for who made a label and
two lifecycles to keep in step. The stages are facts about one label, stored once per distinct
value like the rest of the record, so they belong on it.

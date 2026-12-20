# A visual prompt shows reviewed examples

Status: **accepted** ([#1755](https://github.com/Robomous/VisionSet/issues/1755)). The SDK half is
in force: `propose_from_examples`. No REST, CLI or MCP surface carries it yet.

A person's reviewed examples of a class can ask a model directly: "find more of these". That is a
different question from words, from a click and from the classes a model was trained on, so it is
a prompt kind and a capability of its own.

## The rule

- **The prompt is reviewed regions, by reference.** A `RegionPrompt` carries one `RegionExemplar`
  per example region: the class it shows, the image bytes it was drawn on, its box, and the
  `PositiveExampleRef` naming the confirmed annotation at its occurrence. The exemplars come from
  the class's example bank ([references, never copies](a-class-example-bank-holds-references-never-copies.md)),
  snapshotted so every entry's evidence still stands. Nothing a model drew and nobody confirmed
  is ever a prompt.
- **Held out.** An asset is never prompted with its own examples. A class left with no example on
  another image is refused, not asked with nothing.
- **A capability of its own, admitted per driver.** `visual_prompt` is a `ModelCapability`. A
  driver declares it for a family only when that family answers it; nothing infers it from a
  model's architecture.
- **Checked before any model is asked.** `PROMPT_CAPABILITIES` in `kernel/domain/prediction.py`
  says which declared capabilities answer each prompt kind, and `offers_answering` refuses a kind
  the connection does not declare with `UNSUPPORTED_PROMPT`, before the job, the bank or a runner
  is read. A schema-prompted run or proposal naming `visual_prompt` is refused the same way.
- **Proposals, never writes.** The answer is `Proposal` values under an origin whose `prompt` is
  `visual_prompt`. Accepting is the existing `ProposalService.accept`, so an accepted region is an
  ordinary model label with its provenance, and no new state exists.
- **Bounded.** At most `MAXIMUM_REGION_EXEMPLARS` (16) exemplars per call, shared evenly across
  the classes asked; the rest are counted.

## No shipped model is admitted yet

Only the build's own stand-in (`visionset/stub-segmenter` at revision `visual-prompt`) declares
`visual_prompt`. OWL's image-guided detection runs on the curated checkpoints, but in a check
against real images it did not reliably find the exemplar's object, so OWL declares
`text_detect` only. A family is admitted for `visual_prompt` once one of its checkpoints has been
run against real images and its answers checked.

## What it rules out

A prompt built from unreviewed labels, an asset prompted with its own examples, a visual prompt
sent to a model that never declared it, a capability inferred from an architecture, and a
visual-prompt answer that writes to the dataset without a person's acceptance.

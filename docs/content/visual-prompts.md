# Visual prompts and phrases

Two ways of telling a model what to look for beyond a class's name: show it reviewed examples of
the class, or ask the class under words of your own. Both answer with proposals, and neither
writes anything until a person accepts what it proposed. The decision is
[a visual prompt shows reviewed examples](architecture/decisions/a-visual-prompt-shows-reviewed-examples.md).

## Asking with reviewed examples

`propose_from_examples` (SDK only; no REST, CLI or MCP surface carries it yet) asks a connection
about one asset of an open job, prompted by the positive entries of each named class's
[example bank](annotations.md#class-example-banks) in the batch's pinned schema version:

```python
from visionset.inference import propose_from_examples

proposed = propose_from_examples(
    workspace,
    job_id=job_id,
    asset_id=asset_id,
    connection_id=connection_id,
    label_classes=("car",),
    minimum_confidence=0.3,
)
```

Each positive becomes one exemplar: the image it was drawn on, its bounding box, and the
reference to the confirmed annotation it came from. Exemplars are taken in bank order, at most 16
in all, each class taking an even share. The answer carries:

| Field | Means |
| --- | --- |
| `proposals` | Regions under an asked class, in a shape the class admits. `confidence` is the model's own score, not calibrated |
| `origin` | What they were made against; `prompt` is `visual_prompt`. Pass it to accept |
| `exemplars` | The bank entries the model was shown |
| `bank_revisions` | Each class's bank revision, as read |
| `entries_held_out` | Positives on the asset itself, never shown |
| `entries_without_region` | Positives with no pixels to show, such as a tag or a 3D shape |
| `entries_unused` | Positives past their class's share of the 16 exemplars |
| `already_labeled` | Ids of the proposals that [restate a label already on the asset](batches.md#proposing-before-writing) |
| `regions_discarded`, `regions_out_of_bounds` | Answers dropped: an unasked label or shape, or off the image |

Accept a selection with `ProposalService.accept`, exactly as any proposal: an accepted region is
an ordinary model label that records `visual_prompt` as its prompt kind.

### Which models take a visual prompt

A connection takes one when its model declares the `visual_prompt` capability. No model this
distribution ships declares it yet: only the stand-in (`visionset/stub-segmenter` at revision
`visual-prompt`) does, answering each exemplar with its own box so the path can be exercised. A
model family is admitted once a checkpoint of it has been run against real images and its answers
checked; OWL's image-guided detection has not met that bar, so OWL takes `text_detect` only.

A driver serving a visual-prompt model receives a `RegionPrompt`: `exemplars`, each with
`label`, `reference`, `content`, `media_type` and `box` as `(x, y, width, height)` in that image's
pixels. It answers regions under an exemplar's `label`.

### When it refuses

Every refusal below comes before a model is loaded.

| Code | When |
| --- | --- |
| `UNSUPPORTED_PROMPT` | The connection's model does not declare `visual_prompt`; no class or more than 16 are named; or a named class's bank holds no positive with a region on another image |
| `LABEL_CLASS_NOT_IN_SCHEMA` | A named class is not in the pinned schema version |
| `GEOMETRY_NOT_PRODUCED` | A named class admits no shape the model answers in |
| `EXAMPLE_BANK_STALE` | A bank entry was edited, deleted, withdrawn or contradicted since it was banked |
| `ASSET_NOT_IN_JOB`, `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED` | The asset or job cannot take model labels |

## Phrases mapped onto classes

A `text_detect` proposal asks each class under its own name unless you give it a phrase:

```bash
visionset inference propose JOB ASSET words --phrase automobile=car --phrase "pickup truck=car"
```

`phrases` on `POST /jobs/{job_id}/assets/{asset_id}/proposals` and on `propose_annotations` take
the same mapping as `{"automobile": "car"}`. Several phrases may ask for one class; a class with
none is asked under its own name. Each proposal's `label` is the phrase it was found under, and
its `label_class` the class the phrase names.

The mapping is checked against the pinned schema before a model loads:

| Code | When |
| --- | --- |
| `LABEL_CLASS_NOT_IN_SCHEMA` | A phrase names a class the pinned schema does not declare |
| `GEOMETRY_NOT_PRODUCED` | A phrase names a class the run does not ask, because it admits none of the model's shapes |
| `UNSUPPORTED_PROMPT` | A phrase is blank; two phrases, or a phrase and a class's name, read the same and name different classes; the run is not asked with `text_detect`; or phrases are given with `segmenter`, `pose` or a pipeline |

Phrases are compared stripped and case-insensitively, as answers are matched. A pre-label run asks
every class under its own name; phrases are for proposals only.

### The origin records the phrases

The proposal's `origin` carries `phrases`: every phrase the model was asked, stripped, to the
class it asks for, with each class given no phrase under its own name. `--phrase automobile=car`
over the classes `car` and `person` records `{"automobile": "car", "person": "person"}`. A request
with no phrases records `null`, and its proposal ids are the ones it always had.

The phrases are part of every proposal's id: the same mapping, in any order or spelled with
different surrounding spaces, gives the same ids, and another mapping gives other ids. Accepting
over REST, the CLI or MCP sends the origin back with its `phrases`; an origin whose `phrases` were
changed, dropped or emptied is `PROPOSAL_MISMATCH`, as is one recording phrases under a prompt
other than `text_detect` or with pipeline stages. An accepted label records the prompt kind, not
the phrases, as [any model label](annotations.md#provenance-is-the-models-own-rule-not-the-services)
does; its id is the proposal's, derived from them.

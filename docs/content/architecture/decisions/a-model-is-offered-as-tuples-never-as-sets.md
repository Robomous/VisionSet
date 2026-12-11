# A model is offered as tuples, never as sets

A checkpoint answers a *list of questions*, and each question is one indivisible tuple. Whether a
request is compatible is decided by one kernel relation over those tuples, and every list a
person or an agent sees is a projection of it.

## The problem this settles

`ServedFamily(capability, produces)` declares one prompt kind and one set of shapes. That is
correct while a family answers one question. It stops being correct the day a checkpoint answers
two with disjoint outputs - boxes for a closed class list, masks for a point - because the only
way to say so with two independent fields is `capability ∈ {a, b}` and `produces ⊇ {bbox, mask}`,
which also *permits* "point prompt, boxes" and "class list, masks". A consumer filtering on the
two sets then offers a model for a task it cannot do, and the refusal arrives one click late.

The same shape of mistake is already recorded once, in
[where a model runs is not where it came from](where-a-model-runs-is-not-where-it-came-from.md):
two fields, one question, an inference nobody declared.

## The rule

**The unit of declaration is the `ServedCapability` tuple. Sets never cross tuple boundaries.**

```text
ServedCapability = (task, prompt, produces, modality)
```

| Axis | Vocabulary | Meaning |
| --- | --- | --- |
| `task` | `Task` (existing, open) | What the answer is for: `detect`, `segment`, `classify`, `pose`, `obb`, `semantic`. `depth` is declared only as a raster offer with no shape, and offered only for a checkpoint admitted as metric ([#1714](a-depth-map-is-a-per-asset-raster-not-an-annotation.md#inference-admission-decided-in-1714)). |
| `prompt` | `ModelCapability` (existing, open) widened by the prompt kinds the request contract gains | What the request carries: `point_suggest` (points), `text_detect` (phrases), and as consumers land, a closed class list or nothing. |
| `produces` | `GeometryType` | The shapes this tuple answers in. Belongs to the tuple, never to the family. |
| `modality` | `image` today | Input kind. `sequence` and calibrated inputs are named gaps (below), not declared values. |

A family carries `offers: tuple[ServedCapability, ...]`. Two tuples of one family may share a
prompt and differ in `produces`, or share `produces` and differ in prompt; nothing else is ever
combined. Validity of one tuple is a kernel table - a `detect` tuple produces `bbox` only,
`segment` produces `polygon`/`mask`, `obb` produces `obb`, `pose` produces `keypoints`,
`classify` produces `classification_tag` - so a tuple that names a task and a geometry that do not
belong together cannot be constructed.

### Two further layers, never merged into the tuple

1. **Checkpoint narrowing - deferred.** A family declares what an *architecture* can answer. An
   exact `(model_id, revision)` may answer fewer questions - a detection head fine-tuned without
   its mask decoder - and a checkpoint would narrow by naming a subset of its family's tuples,
   never adding one. Nothing narrows today, because no server-side source exists: the only
   manifest that lists verified tuples is the browser's, and the browser derives its offers from
   it directly. Narrowing is added when a server-side manifest exists to be its source; until
   then every connection is offered its family's tuples. Open, not resolved here: 27 per-revision
   backend manifests (`src/visionset/inference/checkpoint_manifests/*.json`) now carry `offers`,
   `runtimes` and `constraints` that the compatibility path does not read, and the `sam` and
   `sam2.1` manifests verify only `(segment, point_suggest)` while their families declare more.
   Whether narrowing should now read them is a maintainer decision.
2. **Everything else is a separate verdict composed beside the relation, not inside it:**

| Question | Owner | Stays where |
| --- | --- | --- |
| Is this tuple a valid question for this checkpoint? | `compatibility` (kernel) | `kernel/domain/compatibility.py` |
| May this checkpoint be offered / run (license, provenance)? | `admission` (kernel) | `kernel/domain/admission.py` |
| Does this machine have the runtime and device? | `RuntimeDecision` (exists) | `inference/runtime.py`, untouched |
| Are the weights here and intact? | `WeightsAvailability` (exists) | `inference/availability.py`, untouched |

The relation is `compatible_offers(family, question)` over a family's offers. Runtime, weights and
admission are answered by the owners above, and each surface composes them beside the matching
tuples; none of the four is derived from another. A single report bundling all four was proposed
here earlier and is withdrawn: nothing consumed it, and it is introduced the first time a consumer
needs the four answers as one value.

## The relation, drawn

```mermaid
flowchart LR
    F["Provider family<br/>offers: (task, prompt, produces, modality)*"] --> R["compatible_offers(family, question)"]
    R --> P["Plan / run (kernel refuses first)"]
    R --> L["Task-filtered lists: Models page, batch, annotator"]
    R --> X["SDK, REST, CLI, MCP, plugin skills"]
    A["Admission"] -.->|read beside| X
    RT["RuntimeDecision"] -.->|read beside| X
    W["WeightsAvailability"] -.->|read beside| X
```

## What the code declares today

Audit of `main` at the time of writing. Every row is one declaration; none is a tuple yet.

| Provider | Family (`model_type`) | Prompt (`ModelCapability`) | `produces` | Notes |
| --- | --- | --- | --- | --- |
| `sam` | `sam`, `sam2`, `sam2_video`, `sam3_video` | `point_suggest` | segmentation shapes | capability inferred from the family name |
| `grounding-dino` | `grounding-dino`, `mm-grounding-dino` | `text_detect` | `bbox` | `mm-grounding-dino` resolves, nothing curated |
| `http` | `point_suggest`, `text_detect` | negotiated per endpoint | negotiated | single capability per endpoint today |
| `stub` | `visionset_stub` | `point_suggest` | `polygon`, `bbox` | the one declaration that mixes two tasks, and the case the adapter partitions |
| browser | EfficientSAM-Ti | `point_suggest` | mask | one entry, pending admission (weights licence, training data and redistribution unknown); declared in the same vocabulary |

Every existing row adapts to exactly one prompt and a task partition of its `produces`; none gains
or loses a question. One consequence is worth reading twice: `sam`, the stub and both `http`
single-capability families answer a point with `{polygon, bbox}`, so each carries a point-prompted
`detect` offer - the box around the clicked mask - beside its `segment` offer, and appears in a
`detect` task list for a point prompt.

## Identity

One checkpoint keeps **one identity**: `(model_id, model_revision)`, the pair a connection and a
manifest already carry. A multi-task checkpoint is *one* connection and *one* download, and
appears in every task list its tuples match. A task-specific catalog is
`{c for c in checkpoints if compatible_offers(c.family, CompatibilityQuestion(task=task))}`, computed, never
stored, so a model cannot be listed in a task it was never declared for.

## Legacy declarations and the contract version

`ServedFamily(capability=..., produces=...)` stays valid indefinitely and is adapted, not
migrated: construction normalises it to `offers`, partitioning `produces` by the task table, so
`{polygon, mask}` becomes one `segment` tuple and a mixed `{bbox, polygon}` becomes one `detect`
and one `segment` tuple under the same prompt. Partitioning is lossless for every shape some task
answers in - every shape the legacy declaration allowed is allowed, none is added. `polyline`,
`cuboid_3d` and `polyline_3d` have no task, and a legacy declaration naming one is refused rather
than partitioned; discovery skips a plugin whose declaration is refused, with the reason.

There is **no provider contract version bump and no new required attribute.** The change is
additive to `Provider.families`, the entry-point group is unchanged, and the existing `visionset`
requirement pin remains the compatibility mechanism for plugins. A version constant with no
consumer is speculation; one is introduced the first time a provider needs to be refused for
being too old, with that refusal as its consumer.

A plugin built for HTTP negotiation that answers with the legacy single-capability payload keeps
working: the negotiation response is parsed into the same `offers` by the same adapter. A payload
naming an unknown task, prompt, or a task/geometry pairing outside the table **fails closed** -
the family is not offered, with a typed reason, and nothing is guessed.

An endpoint that declares several offers is recorded the way a single capability always was - in
the connection's `model_family`, as what the endpoint declared - using one canonical spelling of
its offers that the `http` driver reads back. No column is added and no row migrates; offers are
still derived from that declaration on every read and never stored as a second fact. Clients
read `offers` now and match a question against one offer at a time. The `http` driver still
shares one prompt across an endpoint's offers, until a client handles an endpoint that answers
several prompts correctly; the `capabilities` and `produces` lists published beside the offers
are unions, exact for one prompt and a false pairing across two, so no client reads them to
decide anything. A driver's own families are not limited this way.

## Admission and artifacts

`admission` and the manifest are kernel values; the artifact manifest is read through the existing
Hugging Face cache and the browser `admissionCatalog`. There is no second registry and no second
cache.

- `AdmissionState`: `admitted`, `pending`, `denied`, `unreviewed`. Only `admitted` may appear in
  a **curated offering**. `unreviewed` is what an existing connection or a typed-in model id
  has: it keeps running (connections are never destroyed or silently disabled) and is flagged,
  which is the difference between *curating* a model and *permitting* one.
- Verdicts are recorded per checkpoint, per revision, never per family, with separate evidence for
  implementation licence, weight licence, base-model terms, training-data terms, runtime
  dependency licences, redistribution, provenance and integrity. Unknown is `pending`; it is
  never read as admitted.
- A manifest pins a full commit SHA, lists every file with its digest, and lists the tuples and
  runtimes it has been *verified* for. Once a server-side manifest exists, a tuple it does not
  list is not offered for that checkpoint (the deferred narrowing above). An `.onnx` artifact additionally carries graph
  input/output descriptions, opset, dtype, execution providers and conversion provenance.
- A stale, mismatched or restricted manifest cannot be curated; this is checked by a test over
  every entry, so a new entry cannot land without a verdict.
- *Amended 2026-12-03.* A curated server-side checkpoint's manifest is what its download plan,
  size, offline readiness, integrity check and load read, and an admitted entry must have one.
  The runtime-dependency axis covers the libraries that execute a checkpoint; permissive licences
  (Apache-2.0, MIT, MIT-CMU, BSD variants, CC0-1.0 and equivalents) need no per-dependency
  decision, and NVIDIA's CUDA wheels are admitted under one category exception that grants no
  redistribution. Details: [model admission](../backend/model-admission.md).
- *Amended 2026-12-03.* Admission is judged on the licence of the weights as their publisher
  releases them in the official repository. A permissive licence the publisher states there for the
  weights settles third-party pre-training and training-data terms that say nothing about trained
  models (ImageNet, Objects365, Flickr30k, SA-1B and the like): those items are permitted, each
  note names the lineage as a non-blocking caveat, and the admission page lists every one. Data
  terms that do speak of trained models still block. On this rule SAM 2.1, SlimSAM and both
  Grounding DINO checkpoints are admitted.

## Orchestration and surfaces

- A **plan describes execution exactly.** `PreLabelPlan` and a new single-asset proposal plan are
  built from the same resolved offers the run uses, so the plan cannot promise what the run
  refuses. An unsupported task, prompt or geometry fails **before a model is loaded and before
  any write**, and runtime and device refusals are raised before any build. Admission is not a
  refusal for a connection that already exists.
- A **proposal is not an annotation.** Predictions are ephemeral values until a person or an agent
  accepts selected ones; acceptance is one atomic write at the schema version the batch is pinned
  to, `provenance=model`, with model reference, confidence and the prompt recorded. A reviewed
  label is never replaced; that rule stays where it is
  (`dataset-lifecycle-safety`), and the new path enters the same `enter_unreviewed` gate.
- The existing `point_suggest` and `text_detect` endpoints and the pre-label flows keep their
  request and response shapes. New task-aware fields are optional and default to the behaviour
  that already exists.
- SDK, REST, CLI and MCP call the same application services and the same relation. HTTP status,
  exit code and tool-result shape are the only legitimate per-surface differences. Browser
  inference reaches the relation through the host-injected port; it declares tuples for its
  admitted models in the same vocabulary and is projected by the same function.

### Amended (#1491): what shipped, and where it differs

- **One resolution, not one report.** Plan and run both call `resolve_offers` over the family
  `ProviderPool.served` resolves - never built - and `plan_for` derives the plan from it. The
  plan route, the job handler, `propose` and every CLI and MCP launch reach that pair, so a plan
  and the run with the same selection ask under the same prompt kind, tasks and per-class shapes.
  Runtime and device refusals are raised there too, before any build: `ProviderPool.served`
  resolves the connection through the driver's own `require()` and `admit()`. What a run does
  not consult is the admission verdict, by design: admission decides what may be curated
  and offered, and is not a refusal for a connection a person has already set up. Task, prompt,
  geometry, job, asset, schema and per-class selection are all refused before a runner is built.
- **Two more prompt kinds.** `class_list` (names from the model's own closed class list) and
  `unprompted` (nothing asked; the model answers about the whole image) join `text_detect` as the
  kinds a schema can be turned into. `point_suggest` stays a one-click prompt and is refused for
  a schema-prompted run.
- **A label records how it was made** (superseding the first cut, which stored only
  `provenance=model`, `model_ref` and `confidence`). A pre-label run and an accepted proposal also
  write an inference record: the connection's model id and exact revision, the task, the prompt
  kind and the driver (`runtime`) - never the prompt's contents. The task is the one whose offer
  produces the region's shape; a shape two offered tasks both produce is attributed to neither
  (`null`), never guessed, and so is a driver the connection never recorded. A proposal carries its
  task and its origin the runtime, both inside its id, so acceptance writes exactly what was
  proposed. Labels a client writes through the annotation endpoints, and every label older than
  migration 33, read `inference: null`. An edit keeps the stored record, as it keeps `model_ref`.
  *Amended (#1552):* a client may name the connection that suggested a label (`suggested_by`:
  connection, prompt kind, optional task); the record is then resolved from the stored connection
  inside the write, checked against its offers and its current model as a proposal's origin is,
  and never taken from the client. A label that names none still reads `inference: null`.
- **Stored once, not per label.** The record is a row of `inference_provenance` whose id is a
  UUIDv5 of its content, and `annotation.inference_id` names it; a run that writes ten thousand
  labels the same way writes one row. The alternatives were worse: columns on `annotation` copy
  the same four strings onto every label; a reference to the connection or to the job breaks
  provenance the day a connection is re-pointed or deleted, which is why `model_ref` was
  denormalised in the first place. The record is not a field of a release manifest, so no manifest
  hash, and no release verification, changes.
- **A proposal is stateless.** Nothing about a proposal is stored between `propose` and
  `accept`. Its id is a UUIDv5 of its origin (job, asset, content hash, pinned schema version,
  connection, model id and revision, `model_ref`, prompt kind, task, runtime) and its class,
  confidence, task and geometry, and that id becomes the annotation's id. Acceptance recomputes it, so an edited
  proposal is refused (`PROPOSAL_MISMATCH`); compares the origin with the asset's pixels, the
  batch's pin and the connection's model as they are now, so a proposal made against any of
  them before it changed is refused (`PROPOSAL_STALE`); and skips an id already stored, so
  accepting twice writes once. That holds only while the label is stored: accepting again
  after a person deleted it writes it again. Two identical regions are one id, so they are
  proposed once. A stored proposal table would buy authorship - proof the server
  made it - and nothing else: any client can already write a model-provenance label through
  `add`, so the digest is integrity and freshness, not authority.
- **Acceptance never replaces.** `unreviewed` enters through `enter_unreviewed` and lands
  `pre_labeled` on untouched assets only; `reviewed` is a person's explicit acceptance through
  `add` and lands `annotated`. Neither path supersedes a stored label, and the whole selection
  is written in one unit of work or not at all.

```mermaid
sequenceDiagram
    participant C as client (REST, CLI, MCP)
    participant P as propose
    participant M as model runner
    participant A as ProposalService.accept
    participant S as store

    C->>P: job, asset, connection, task?, prompt?, geometries?
    P->>P: resolve_offers (refuse before any runner is built)
    P->>M: one image, the plan's prompt
    M-->>P: regions
    P-->>C: origin + proposals (ids derived), nothing stored
    Note over C: a person or agent selects some
    C->>A: origin + selected proposals + intent
    A->>A: ids recomputed (else PROPOSAL_MISMATCH)
    A->>S: pixels, pin, model compared (else PROPOSAL_STALE)
    A->>S: one unit of work: add (reviewed) or enter_unreviewed, ids already stored skipped
```

```mermaid
flowchart LR
    Q[task, prompt, geometries] --> R[resolve_offers over the served family]
    R --> F[plan_for over the pinned schema]
    F --> PL[plan route, MCP get_pre_label_plan, inference plan]
    F --> RUN[pre_label run, job handler]
    F --> PR[propose]
```

## Gaps named, not filled

- **Sequences and tracks.** `modality` is `image`. A tracking model is an offer over a
  sequence, whose prompt is a track, not points or words; no consumer exists, so none is declared.
- **Calibrated 3D inputs** (point cloud + calibration) likewise. Current 3D behaviour is
  preserved untouched and the `modality` axis is where it would attach.
- **Depth and text recognition** are design gates for inference. `Task.DEPTH` is offered only for a curated
  checkpoint admitted as metric, and one is, TIPSv2 B/14 DPT
  ([#1714](a-depth-map-is-a-per-asset-raster-not-an-annotation.md#inference-admission-decided-in-1714)).
  Text recognition is a defined task and prompt kind with no admitted checkpoint, so it has no
  inference offer.

## What this forbids

- a provider, connection or catalog field holding a set of tasks next to a set of geometries or
  prompts, from which a pair is *inferred*;
- a surface deciding compatibility itself: the web client, the CLI and the MCP server project
  `compatible_offers` over the family's offers, they do not pair independent sets;
- once a server-side manifest narrows a checkpoint, a model listed under a task because the family
  supports it when the checkpoint's manifest does not;
- a curated offering without an `admitted` verdict, or an inferred verdict (a repository's code
  licence is not its weights' licence);
- a second model registry, a second cache, or a new error code with no raising site;
- reading runtime availability, weight availability or admission as part of "is this model
  compatible", or the reverse - they have four owners and four reasons.

## What to read instead

The relation is `kernel/domain/compatibility.py`; admission is `kernel/domain/admission.py`;
runtime is [local inference ships by default](local-inference-ships-by-default-and-is-assessed-before-it-runs.md);
weights are [weights belong to the user](weights-belong-to-the-user-not-the-workspace.md); and
where a browser model runs is [browser inference is host-injected](browser-inference-is-host-injected.md).

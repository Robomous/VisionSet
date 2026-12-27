# Decisions

Most of this section describes the system's shape as it stands. These pages describe
*constraints* - rules that hold across more than one layer, that cost something to keep, and
that a reasonable contributor could undo by accident because the code alone does not explain
why they are there.

A page belongs here when all three are true:

- **it binds code that exists.** A decision about work nobody has started is a plan, and plans
  are not documentation.
- **it rules something out.** If nothing is forbidden, there is no decision to record - there
  is a description, and descriptions belong on the layer's own page.
- **the code cannot say it.** A rule a test, an import contract or a type can enforce is
  enforced there instead. This tree is the residue: the rules only prose can hold.

Each page states the rule, what it forbids, and what would go wrong without it. None of them
restate behavior, and where a topic has an authoritative page elsewhere they link to it.

## Interactive suggestions

Four constraints hold the boundary between a model the VisionSet server runs and a model a
browser runs. They were written together, and they are easiest to read in this order.

| Page | The rule |
| --- | --- |
| [A connection is not a browser](a-connection-is-not-a-browser.md) | `ConnectionType.LOCAL` means *on the server machine*, and never *in this browser*. |
| [Browser inference is host-injected](browser-inference-is-host-injected.md) | The reusable UI declares a port for running a model here; it never chooses an implementation. |
| [Asking is not sending](asking-is-not-sending.md) | Requesting a suggestion and posting it to a route are separate concerns, and the answer has one shape either way. |
| [Where a model runs is not where it came from](where-a-model-runs-is-not-where-it-came-from.md) | `ModelOrigin` describes provenance. It never implies an execution location. |
| [A composite label records every stage](a-composite-label-records-every-stage.md) | A label made by a pipeline carries the ordered stages on the existing inference record; the last stage produced it. |
| [A pipeline is a specification with a content-derived id](a-pipeline-is-a-specification-with-a-content-derived-id.md) | A pipeline is ordered typed stages a request carries, never a stored entity; its id is the SHA-256 of its content, every pipeline passes one gate before any runner is built, and the two-model requests are shorthand for built-in specifications. |

## Running a model in the browser

| Page | The rule |
| --- | --- |
| [The inference worker is persistent](the-inference-worker-is-persistent.md) | One worker outlives every operation, so routing, cancellation and disposal become the runtime's own obligations - and its operation ids are not the editor's suggestion serial. |
| [The image embedding stays in the worker](the-image-embedding-stays-in-the-worker.md) | An encoded image never crosses the worker boundary, in either direction, and the worker holds exactly one at a time. |
| [The sequence memory stays in the worker](the-sequence-memory-stays-in-the-worker.md) | What a browser sequence session remembers of each object never crosses to the page; a runtime holds one session, keeps only what a remaining step can use, and a superseded run hands nothing on. |

## Running a model on this machine

| Page | The rule |
| --- | --- |
| [Local inference ships by default and is assessed before it runs](local-inference-ships-by-default-and-is-assessed-before-it-runs.md) | One distribution carries the runtime wherever a supported stack exists, by marker allowlist. Compatibility is assessed in `visionset.inference` before any download, load or enqueue, a missing device is refused rather than replaced, and a torch below the security floor (2.10, 2.14.x excluded) or a model without safetensors weights is refused for good. Supersedes the opt-in extra. |

## Offering a model for a task

| Page | The rule |
| --- | --- |
| [A model is offered as tuples, never as sets](a-model-is-offered-as-tuples-never-as-sets.md) | A checkpoint declares `(task, prompt, produces, modality)` tuples and never independent sets, so no cross-product is ever offered. One kernel relation yields compatibility, admission, runtime and weight verdicts as four separate answers, and every task list, plan and surface is a projection of it. Legacy single-capability declarations are adapted, not broken; unknown tuples fail closed. Amended (#1491): plan and run share one offer resolution, a proposal is stateless and checked on acceptance, and a model-made label records its checkpoint, revision, task, prompt kind and driver in one shared, content-addressed row. |

## Text regions

| Page | The rule |
| --- | --- |
| [A transcription is an attribute of a text region](a-transcription-is-an-attribute-of-a-text-region.md) | A text region is a `bbox`, `obb` or `polygon`, and its transcription is a per-annotation string attribute that the schema designates; text is never a geometry kind of its own. Labeling text regions is supported, and an export that cannot carry a transcription is lossy for it. |

## Importing a dataset

| Page | The rule |
| --- | --- |
| [An import is a labeled batch](an-import-is-a-labeled-batch.md) | Labels are written before the batch is approved, as `provenance="import"` with no job. There is no import-only path into the trunk, and fidelity is computed per dataset and consent-gated. |

## Reviewing a model's labels

| Page | The rule |
| --- | --- |
| [A bulk confirmation is recorded as one](a-bulk-confirmation-is-recorded-as-one.md) | Confirming many pre-labeled frames unseen rides the per-frame `confirm` edge, never lands `accepted`, keeps the labels' model provenance, and marks each frame `bulk_confirmed` until its next move. |
| [A model's pre-label never enters a frame another batch judged](a-model-label-never-enters-a-frame-another-batch-judged.md) | A model's first write onto a frame is refused while another open batch holds it confirmed, or a completed one does and the frame is not in the dataset yet; this job's own earlier writes do not excuse it. |

## Three-dimensional labels

| Page | The rule |
| --- | --- |
| [Three-dimensional labels are calibrated image labels](three-dimensional-labels-are-calibrated-image-labels.md) | A 3D label belongs to an image asset, in its sensor frame, with calibration stored per source. Point clouds are a separate modality, not admitted by adding a geometry, and their labels are read in the frame their source declares. |

## Depth maps

| Page | The rule |
| --- | --- |
| [A depth map is a per-asset raster, not an annotation](a-depth-map-is-a-per-asset-raster-not-an-annotation.md) | Depth is one dense metric raster per image asset, in metres along the sensor's forward axis, with non-finite pixels as the invalid value; it is never an annotation, a geometry kind or a modality. It is stored, shown, imported, exported and augmented nearest-neighbour; a quantising export asks consent, and only a checkpoint shown to be metric may estimate one. |

## Dataset embeddings

| Page | The rule |
| --- | --- |
| [Dataset embeddings are server-side vectors keyed by content](dataset-embeddings-are-server-side-vectors-keyed-by-content.md) | The server may persist a vector per asset or region, keyed by content hash, region identity and model identity, so only changed subjects are recomputed; it is additive, never a label, and separate from the browser worker's tensor. |
| [A class example bank holds references, never copies](a-class-example-bank-holds-references-never-copies.md) | A per-class, per-schema-version bank of at most 50 positive and 50 negative examples kept by reference to confirmed labels; stale evidence is reported, never followed, and a snapshot refuses it. |
| [Examples re-rank and gate a detector's candidates](examples-re-rank-and-gate-a-detectors-candidates.md) | A detector localizes and a class bank's reviewed examples score each candidate by embedding similarity, with the bank's own model and region rule or a refusal; the score is an uncalibrated similarity, the caller names the threshold, and nothing is written. |
| [A visual prompt shows reviewed examples](a-visual-prompt-shows-reviewed-examples.md) | A region prompt carries a class bank's positive regions by reference; `visual_prompt` is declared per driver and checked before any model is asked; output is proposals only, and no shipped model is admitted until one is verified. |
| [Few-shot adaptation stays frozen, and training is not offered](few-shot-adaptation-stays-frozen-and-opt-in.md) | An offline study on leakage-safe group splits found no gain from a light adapter over the frozen class-example comparison; fine-tuning was not measured and is not offered, and nothing trains or deploys automatically. |
| [A vector index is an exact cosine scan over stored embeddings](a-vector-index-is-an-exact-scan-over-stored-embeddings.md) | Nearest vectors are found by scoring every current vector of one model and subject kind with a reproducible `fsum` cosine, ties broken by subject; the index is derived and stores nothing, a rebuild equals a fresh build, and no ANN is shipped. |
| [A near-duplicate group is an anchored clique](a-near-duplicate-group-is-an-anchored-clique.md) | Exact duplicates are a content digest; near duplicates are stored vectors at least a threshold apart in cosine, retrieved from the exact index and scored again, grouped so that every pair in a group clears the threshold, with chains reported as bridges, never merged. |

## Dataset analytics

| Page | The rule |
| --- | --- |
| [An analytics result names its evidence, and a read never writes](an-analytics-result-names-its-evidence-and-a-read-never-writes.md) | A result is identified by the content it read, never by a counter or a clock; moved evidence is refused, what could not be measured is never a zero, anything kept only to answer sooner is disposable, and no query, drill-down, comparison or preview stores anything durable. |
| [A stored analytics answer is disposable](a-stored-analytics-answer-is-disposable.md) | An answer kept to answer sooner lives in `derived/`, outside the database and backups, under a key that names all its evidence; only an explicit operation publishes one, after reading the evidence again, a read never writes, damage is a miss, and the oldest published go first when the budget is full. |

## Saved curation views

| Page | The rule |
| --- | --- |
| [A saved view records its evidence and never recomputes](a-saved-view-records-its-evidence-and-never-recomputes.md) | A curation view wraps an existing computation with a normalized spec and immutable revisions; a computed revision records its scope, algorithm and vector evidence, a read reports `fresh`, `stale` or `missing` without recomputing, and review status writes through to nothing. |

## Correcting a selection

| Page | The rule |
| --- | --- |
| [A selection is corrected per original batch](a-selection-is-corrected-per-original-batch.md) | An analytics selection sent to correction becomes one correction batch per batch whose promotion put its assets in the dataset. An asset no longer in the dataset, without a recorded original batch or already in an open batch is left out and counted by reason; every batch is created or none, and no release changes. |

## Tracking across frames

| Page | The rule |
| --- | --- |
| [A track observes frame occurrences](a-track-observes-frame-occurrences.md) | An asset is bytes, an occurrence is a position in a source, and a track is a set of observations over existing annotations. |

## Splitting a release

| Page | The rule |
| --- | --- |
| [A sequence split cuts contiguous blocks](a-sequence-split-cuts-contiguous-blocks.md) | Under `group_by="sequence"`, each ordered source is cut into blocks of `block_size` positions on its own grid, a block never straddles a fold, and a cut with no sequence or an empty requested fold is refused at publication. |

## Ingesting video

| Page | The rule |
| --- | --- |
| [A server decoder is an optional system program](a-server-decoder-is-an-optional-system-program.md) | Server-side video ingest runs the system's FFmpeg as a subprocess behind the `VideoDecoder` port, found on `PATH` and never bundled; it fills the browser's video-import session, records the decoder's identity as provenance, and is started only when a person asks. |

## Augmenting an export

| Page | The rule |
| --- | --- |
| [An augmentation is a registered version](an-augmentation-is-a-registered-version.md) | A recipe step names one registered `(op, version)`, which never changes once registered; fields added later are invisible at their legacy values, so stored hashes hold; a variant's draws are one plan both the geometry and the pixels read. Amended (#1242): an operation declared `reads_labels` samples that plan from an immutable label snapshot too, whose digest joins the variant's seed and key. Amended (#1250): an operation declared `reads_donors` composes other train images, a snapshot chosen upstream from the train fold that is carried on the plan and keyed, never part of the seed. Amended (#1251): every label a variant writes is one class at full weight over pixels it shows, so MixUp, Copy-Paste and CutMix beyond boxes are deferred; box CutMix and box-local photometric transforms are approved designs awaiting their own issues. |

## Agent integration

| Page | The rule |
| --- | --- |
| [An agent plugin wraps the installed CLI](an-agent-plugin-wraps-the-installed-cli.md) | A plugin is a generated adapter around one bundle that finds or provisions a compatible `visionset` and runs `visionset mcp`; it adds no logic, never mutates an environment it did not create, and claims a client only with evidence. |
| [The MCP server starts without a workspace](the-mcp-server-starts-without-a-workspace.md) | `visionset mcp` starts when no workspace exists yet, because a client caches an exit as a failure and hides its stderr; every tool answers `NOT_A_WORKSPACE` and `init_workspace` creates one where the server resolved, with no path argument. |
| [A report is published by the person](a-report-is-published-by-the-person.md) | An agent may draft an issue, but only the person's own `gh` publishes it, only with the exact text they approved; the server and the distribution never reach GitHub. |

## Workspaces on disk

| Page | The rule |
| --- | --- |
| [A workspace backup is a verified directory](a-workspace-backup-is-a-verified-directory.md) | A backup is a plain directory with a manifest of every file's SHA-256, written only into a fresh directory and verified before a restore; `open` takes one before it migrates, and refuses to migrate without it. |
| [A workspace database has one revision and one format](a-workspace-database-has-one-revision-and-one-format.md) | Every Alembic revision maps to exactly one `format_version`, above the final legacy generation and rising by one per revision, and both markers move in one kernel-owned transaction. A database is classified empty, legacy, managed, inconsistent or future from read-only evidence, refused before any write, and rolled back only by restoring its verified backup. |
| [Weights belong to the user, not the workspace](weights-belong-to-the-user-not-the-workspace.md) | Model weights live in the runtime user's standard Hugging Face cache, with `visionset-meta/` beside it; a workspace records pinned references only, never weights or links, and a moved workspace sets its connections up again. |

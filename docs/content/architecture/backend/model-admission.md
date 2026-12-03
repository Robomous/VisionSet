# model admission

Whether a checkpoint may be offered in a curated list is decided per exact revision, from
evidence recorded axis by axis, by one kernel function. What a checkpoint is - its files, its
digests, the questions it was verified to answer - is one immutable manifest. Both are kernel
values: [`kernel/domain/admission.py`](../../../../src/visionset/kernel/domain/admission.py) and
[`kernel/domain/artifact.py`](../../../../src/visionset/kernel/domain/artifact.py).

Admission answers one of the four questions
[a model is offered as tuples, never as sets](../decisions/a-model-is-offered-as-tuples-never-as-sets.md)
keeps apart. It is never derived from compatibility, from the runtime or from the weights being
present, and none of those is derived from it.

## The policy

A checkpoint is **admitted** only when every axis below is permitted. One restricted axis
**denies** it. Any axis that is unknown, or that has nothing recorded, leaves it **pending**:
uncertainty is never approval. A checkpoint nobody recorded evidence for - a typed-in model id,
an existing connection, an entry a driver installed from elsewhere declares without evidence -
is **unreviewed**.

| Axis | What is read |
| --- | --- |
| `implementation_license` | The code that runs the checkpoint |
| `weights_license` | The checkpoint's own weights, read at the checkpoint's revision |
| `base_model` | Terms a base model or a distillation teacher passes down |
| `training_data` | The data the weights were trained on: its terms and lineage |
| `runtime_dependencies` | The libraries the checkpoint runs on, at the versions pinned |
| `redistribution` | Whether the artifact may be redistributed in the form it is served |
| `provenance` | Who published the artifact, and that the pinned revision is theirs |
| `integrity` | How the artifact's bytes are checked |

Each piece of evidence states its source, the revision of that source that was read, the date
it was read, a verdict (`permitted`, `restricted` or `unknown`) and, where the source states
one, the licence. Every axis is a required field and none is filled in from another, so **a
repository's code licence is never read as its weights' licence**: a permissive implementation
beside a weights axis with nothing on it is pending.

The recorded verdict is not trusted over the licence it was recorded for. On the three licence
axes, and on any axis where a licence is recorded, the licence is classified as well and the
stricter answer wins:

- **Permitted**: Apache-2.0, MIT, BSD-2-Clause, BSD-3-Clause, ISC, 0BSD, BSL-1.0, Zlib, and
  Apache-2.0 WITH LLVM-exception. Before matching, parentheses are dropped, runs of whitespace
  become one space and the result is case-folded; nothing else is normalised, so `Apache 2.0`
  or a full-width spelling stays unknown.
- **Restricted**: strong and weak copyleft (GPL, AGPL, LGPL, EUPL, OSL), business-source and
  SSPL, non-commercial, share-alike and no-derivatives Creative Commons licences, and
  use-restricted model licences (OpenRAIL, Llama, Gemma). A custom licence that restricts use,
  such as the SAM License, is recorded as restricted by the person who read it.
- **Unknown**: everything else, including the Hub's `other`, a name that is not an SPDX
  identifier (`Apache 2.0`), and a missing licence. MIT-CMU (Pillow) and CC0-1.0 (part of
  numpy's expression) are deliberately left unknown: widening the permitted list is a
  maintainer's licence decision, and neither is recorded as evidence today.

An SPDX expression is permitted only when every term is, whichever operator joins them.
Weights-licence evidence read at a revision other than the checkpoint's is stale and counts as
unknown, and evidence dated in the future is refused. Dataset terms are not assumed to attach to weights, and are not assumed not to: the
training-data axis records what was actually read.

```mermaid
flowchart TD
    E["Evidence per axis<br/>source, revision, date, verdict, licence"] --> C{"Licence axis, or a<br/>licence recorded?"}
    C -->|yes| L["Classify the licence;<br/>the stricter answer wins"]
    C -->|no| V["Recorded verdict"]
    L --> A["Axis verdict:<br/>strictest item, unknown if none"]
    V --> A
    A --> R{"Any axis restricted?"}
    R -->|yes| D["denied"]
    R -->|no| U{"Any axis unknown?"}
    U -->|yes| P["pending"]
    U -->|no| AD["admitted"]
    AD --> CU["May appear in a curated offering,<br/>and may be the form's default"]
    P --> RUN["Still runs as a connection<br/>somebody configures"]
    D --> RUN
```

### A base model relicensed by its licensor

A base model's licence is recorded as it is, even when it is restrictive. Where the base model's
licensor has released the derived checkpoint under other terms, the evidence carries a separate,
cited `relicensed_by` marker naming that licence, and the verdict turns on the marker rather than
on the base model's licence having been left out. The marker is honoured on the `base_model`
axis only, and only when its own licence is permissive.

SAM 2.1 is the one case today. Its image encoder is initialised from Hiera, whose model-zoo
weights are CC BY-NC 4.0 (`LICENSE.models` in `facebookresearch/hiera`); Meta, the licensor of
both, states that the SAM 2 checkpoints are Apache-2.0. Whether that relicensing clears the
non-commercial term for SAM 2 is a legal judgement the evidence records as **maintainer to
confirm**; without the marker the four SAM 2.1 checkpoints are denied.

### Runtime dependencies: direct libraries only

The `runtime_dependencies` axis covers the libraries a checkpoint is run with directly -
`transformers`, `torch`, `safetensors`, `huggingface-hub`, `tokenizers` for the server, and
`onnxruntime-web` for the browser - at the versions the lockfiles pin. Where PyPI states a
licence as prose or a classifier (`Apache 2.0 License`, `Apache Software License`), the
recorded SPDX id is a normalisation of it and the note says so.

**The transitive set is not evaluated**, and this is an open limitation awaiting a maintainer
decision: the accelerator wheels `torch` pulls in on Linux (NVIDIA's CUDA libraries, under
proprietary NVIDIA licence terms), Pillow (MIT-CMU) and numpy (an expression that includes
CC0-1.0). An admitted verdict today means permissive on every axis *as recorded*, with the
runtime axis limited to direct dependencies. No exception for proprietary accelerator runtimes
is made or implied.

## Curating, offering and running are three things

Curated entries are still declared by the driver that runs them, as `CuratedModel` on its
`curated` member; there is no second registry. Each entry now carries its `evidence`, and its
`admission` is derived from it at the entry's own revision.

- **Running is never gated by admission.** A connection somebody configured keeps working
  whatever the verdict on its checkpoint, and a typed-in model id is unreviewed, not refused.
  Admission decides what VisionSet *offers*, not what a person may run.
- **A new entry is admitted or not curated.** The four entries that shipped before this policy
  and are not admitted are named, with their verdicts, in an exception list in
  `tests/inference/test_curated_admission.py`; every other curated entry must be admitted, and
  nothing is added to that list.
- **The default must be admitted and ungated.** The model the connection form opens on is
  checked by a test against these verdicts.
- **A gated model may be curated and may never be the default**, as
  [the curating rules](inference.md#four-rules-for-curating-one) state. Being gated says how
  weights are fetched, not whether their terms are permissive: the gated SAM 3 entry is listed,
  and its admission is recorded as denied.
- **An entry that is not admitted is listed today and flagged nowhere yet.** The catalog's wire
  shape does not carry the verdict; until it does, this page is where the verdict is published.

### Verdicts recorded today

Read on 2026-12-03. The evidence itself is in
[`inference/evidence.py`](../../../../src/visionset/inference/evidence.py) for the server-side
drivers and in the browser manifest for EfficientSAM-Ti; a test holds this table to it.

| Checkpoint | Revision | Runs in | Admission | What decides it |
| --- | --- | --- | --- | --- |
| `facebook/sam2.1-hiera-tiny` | `de431c4043854a71d8101e17995dfe596bf101a5` | server | admitted | Apache-2.0 weights; the publisher's own data; base model Hiera (CC BY-NC 4.0) relicensed by its licensor, maintainer to confirm; runtime axis covers direct libraries only |
| `facebook/sam2.1-hiera-small` | `ee5bba1d82bb8749febdf90f45e84b687142ba03` | server | admitted | as above |
| `facebook/sam2.1-hiera-base-plus` | `b7320756a13354e7530a63935656d35b2f91a290` | server | admitted | as above; the form's default |
| `facebook/sam2.1-hiera-large` | `665f8e2ad61cf5f53d65644ff27c8ee525124610` | server | admitted | as above |
| `Zigeng/SlimSAM-uniform-77` | `79c09c1ce6b4ae51f00634ed171d9b8e888f6911` | server | pending | training data: trained on SA-1B by authors other than its licensor |
| `facebook/sam3` | `3c879f39826c281e95690f02c7821c4de09afae7` | server | denied | weights under the SAM License, which restricts fields of use |
| `IDEA-Research/grounding-dino-tiny` | `a2bb814dd30d776dcf7e30523b00659f4f141c71` | server | pending | base model and training data not resolved |
| `IDEA-Research/grounding-dino-base` | `12bdfa3120f3e7ec7b434d90674b3396eccf88eb` | server | pending | base model and training data not resolved |
| `robomous/efficient-sam-ti` | `b19782d049c0-843761ca46f4` | browser | pending | no separate weights licence upstream; redistribution rests on it |

What would move a pending verdict is new evidence on the named axis - for example a weights
licence the publisher states separately from the code - recorded with its source and revision.

## The artifact manifest

`ArtifactManifest` is one shape for a Hugging Face checkpoint and for an ONNX conversion of
one. It is the narrowing source the tuples decision names: the offers it lists are the only
ones verified for that exact artifact.

| Field | What it holds | Refused when |
| --- | --- | --- |
| `model_id`, `revision` | The identity. A checkpoint's revision is its whole commit; an ONNX artifact's is the first twelve hex digits of each file's SHA-256, joined by `-` - a name, while integrity rests on the full digests in `files` | a branch, a tag, an abbreviated or upper-case hash, a trailing newline; an ONNX revision that does not match its files |
| `kind` | `checkpoint` or `onnx` | - |
| `source` | Repository and commit the weights were published at | not a whole commit; for a checkpoint, a commit other than its own |
| `files` | Every file: relative path (kept in NFC), size, SHA-256 | none listed, a digest missing or malformed, a path that is not its own normal form (`./a`, `a//b`, a trailing `/`), absolute, escaping the root, or carrying `\`, `:` or a control character, or a file whose suffix, in any case, is not `.safetensors`, `.onnx`, `.json`, `.txt` or `.model` |
| `adapter` | Adapter name and contract version | - |
| `offers` | The verified `(task, prompt)` pairs, from the kernel's `Task` and `ModelCapability` vocabularies | empty, repeated, outside the vocabularies, or `depth` |
| `runtimes` | Where the offers were verified | empty or repeated |
| `constraints` | Named limits, such as `max_points` | - |
| `onnx` | Opset, dtype, the execution providers verified, each graph's inputs and outputs (name, dtype, shape), and the conversion: source checkpoint file, tool, tool version and exporter. For EfficientSAM-Ti the tool version comes from the exporter's local build report, which is not committed, so it is recorded but not verifiable from the repository | missing on an ONNX artifact, present on a checkpoint, or a graph for a file that is not listed |
| `evidence` | The admission evidence above | - |
| `curated` | A claim that the artifact may appear in a curated offering. Required, no default | `true` while the derived admission is anything but admitted |

A checkpoint manifest lists safetensors weights; nothing that loads code is ever listed, which
is the same line [the downloader](inference.md#shared-weights-checks-repair-and-coordination)
draws. The file digests are plain SHA-256 over the file's bytes - what
`inference/integrity.py` computes for a Hub snapshot - so a manifest adds no cache and no
second digest scheme. A catalog lists each model identity once, compared without case
(`require_distinct_identities`): a checkpoint answering several questions is one entry with
several offers, never one entry per task list.

The browser's manifests live in
[`frontend/app/src/data/browserInference/manifests/`](../../../../frontend/app/src/data/browserInference/manifests/)
in this shape and these field names. `admissionCatalog.ts` reads each model's identity, digests,
sizes, source and opset from its manifest rather than restating them, and the Python suite
validates every manifest file against the kernel model, refuses one whose derived admission is
denied, and checks that the TypeScript `ArtifactManifest` interface declares exactly the kernel's
field names. The app also refuses to offer a model whose manifest records a restricted axis; a
pending model stays offered for an explicit download.

## Related

- [inference](inference.md) - the curating rules and the shared weights checks.
- [Browser model licences](../../inference.md#licence-and-integrity-of-the-browser-models).
- [A model is offered as tuples, never as sets](../decisions/a-model-is-offered-as-tuples-never-as-sets.md).

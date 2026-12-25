# inference

[`src/visionset/inference/`](../../../../src/visionset/inference/) is the composition
root for models: a configuration row in, a running `ModelProvider` out.

## Why it is its own package

Running a model means torch and transformers, and the kernel may import neither -
the port describes a protocol, and the kernel has to stay implementable on a
machine that could not run anything. So the code that turns a row into a running
model cannot live in the kernel. It must not live in a delivery package either:
the CLI, the API and a background worker all need it, and shared logic moves
*down*, never sideways. One package above the kernel and beside `formats`, `wire`
and `jobs` is the only place left.

## Resolution is two steps

```mermaid
flowchart LR
    Conn["InferenceConnection\na row somebody wrote"]
    Kind{"connection kind"}
    Cfg["the downloaded config\nmodel_type"]
    Rec["the endpoint's recorded family"]
    Prov{"provider_id recorded?"}
    Fam["driver that serves the family"]
    Named["the recorded driver\nrefused if it does not serve the family"]
    Refuse["refused: no adapter"]
    Drivers["sam, grounding-dino, owl, rf-detr, dfine\nupernet, siglip, rtmpose, stub, http"]

    Conn --> Kind
    Kind -->|local| Cfg
    Kind -->|http| Rec
    Cfg --> Prov
    Rec --> Prov
    Prov -->|yes| Named
    Prov -->|no| Fam
    Fam -->|none serves it| Refuse
    Fam --> Drivers
    Named --> Drivers
```

The family comes from the config on disk for a local connection and from what the endpoint was
last asked for an `http` one. A driver recorded on the connection beats a derived one; the family
is derived only when none was recorded. What the driver then answers is its declared offers:
a text or class-list detector, a point or box segmenter, a classifier, a semantic segmenter or a
box-prompted pose estimator.

**Drivers are discovered through the `visionset.providers` entry-point group**,
as importers and exporters are through `visionset.formats`. What the group yields
is a `Provider` descriptor - it declares the families it serves and builds a
runner when asked - rather than something holding weights, which is what makes it
registrable at all: an adapter carrying a model, a device and a precision has
nothing to be instantiated *from* before a connection exists.

The connection stays the registry of what may be run - a row naming a kind, a
model and where it runs - and discovery only supplies the driver table resolution
consults. Installing a driver fetches nothing and loads nothing, so a workspace
cannot acquire the ability to predict through an unrelated `pip install`, which is
what "VisionSet never downloads a model on its own" exists to prevent.

The connection's kind says *where*; the model's own config says *which family*.
A family this build does not serve is refused rather than guessed at - a fallback
answers in the wrong adapter's vocabulary, which is a confident sentence about a
model the user does not have.

## One fact, two readings, one module

Each driver declares the families it serves **and** what each one may be asked
for **and what it answers in**, in one mapping, because they are the same fact
read several times: which driver can run this model, which prompts a caller may
send it, and which shapes an answer can arrive as. They are one declaration rather
than a set and a map beside it, so an adapter and its capability are one edit - a
family a driver served without declaring what it takes would run fine and declare
nothing, and every client that filters on the declaration would stop offering it.

The vocabulary itself is the kernel's (`ModelCapability`) and the mapping is not:
what a tool can ask for is a domain word, while which `model_type` values this
installation serves is a fact about the drivers it has installed, which the kernel
has no view of.

## Compatibility is one relation over offers

What a family answers is a tuple of **offers** - `(task, prompt, produces, modality)`,
each indivisible ([the decision](../decisions/a-model-is-offered-as-tuples-never-as-sets.md)).
The kernel owns the relation, `compatible_offers(family, question)`, and every task,
prompt or shape list is a projection of its answer:

```mermaid
flowchart LR
    D["Driver declaration<br/>families: ServedFamily(offers)"] --> R
    H["http endpoint<br/>capability or offers, negotiated"] -->|recorded as the family| D
    R["kernel: compatible_offers"] --> P["Projections<br/>tasks, prompts, shapes"]
```

| Layer | Where | What it owns |
| --- | --- | --- |
| Offer and task table | `kernel/domain/offers.py` | `ServedCapability`, `TASK_GEOMETRIES`, the single-prompt adapter |
| Relation | `kernel/domain/compatibility.py` | `CompatibilityQuestion`, `compatible_offers`, `shapes_of` |
| Projections | `inference/families.py` | `offers_of`, `capabilities_of`, `produces_of(..., prompt=)` - read one axis of the relation, never paired back |

Runtime, weights and admission are not part of the relation. Each is answered by
the owner it already had - `inference.runtime` for whether this machine can run
the model, the weights cache for whether it is held, admission evidence for
whether a checkpoint is admitted - and a surface that shows them reads them beside
the offers, never into them.

**Nothing is stored and nothing migrates.** Offers are derived from the driver's
declaration at read time. The one recorded fact they depend on is the column that
already existed: `model_family`, which for a local connection is the config's
`model_type` (qualified by its architecture where a driver serves one head of the type, see
[`providers.md`](providers.md)) and for an `http` connection is what the endpoint declared - a
capability name as before, or the canonical spelling of a negotiated offer set,
which the `http` driver reads back. Every row written before offers existed reads
as it did.

## The family is recorded, not only resolved

Resolution used to happen on every provider build and be thrown away. A connection
now stores what its config declared, written when the download finishes - the
first moment the answer exists without reaching a network, and the reason nothing
is read at connection *creation*.

**The backfill for older rows is on the read path, and that is a layering fact.**
A migration would be the natural home and cannot be one: migrations run inside the
kernel, and the kernel may not import this package or address the model cache the
answer lives in. So `with_families` fills a row in on the first read of it, from
files already on the disk, once - a row that has an answer is never asked again,
including when the answer is "the config declared nothing". A build without the
runtime records nothing rather than recording that it found nothing,
because a build that cannot look has not looked. Every surface reads a connection through
`read_connections`, which applies this backfill and gathers the latest runs and the cache status,
so REST, the CLI and MCP publish the same document.

## Importing this package imports nothing heavy

Every reference to torch, transformers, accelerate and huggingface_hub is inside a
function. The runtime is a default dependency of the distribution
([the decision](../decisions/local-inference-ships-by-default-and-is-assessed-before-it-runs.md)),
but it is still never loaded until a local model is asked for: a server starts, a worker spawns and this module
imports without it, and
[`tests/architecture/test_optional_runtime.py`](../../../../tests/architecture/test_optional_runtime.py)
proves it in a fresh interpreter.

**That proof needs an environment where the libraries are actually installed.**
On a machine without them, "importing the product left torch out of `sys.modules`"
is true whatever the code does, so the assertion passes and says nothing. Only
`inference-smoke` runs it with the runtime installed; CI's `python` job syncs without it (the
`sync-without-runtime` action) to prove the product works on a machine that lacks it. The two halves of that matrix, and the
environment variable that keeps the with-runtime half honest, are described in
[CONTRIBUTING](../../../../CONTRIBUTING.md#the-two-halves-of-the-inference-matrix).

The `local-inference` extra still exists, as an empty alias so the command older
releases printed keeps working. Nothing requires it and nothing reads it back.
`_extra.py` turns a missing runtime into a sentence carrying the reinstall command.

ONNX Runtime is the one runtime that is not a default dependency. It runs RTMPose and comes
from the opt-in `onnx` extra (`onnxruntime==1.29.0`), or as `onnxruntime-gpu==1.29.0` for CUDA.
The two builds install the same `onnxruntime` module, so `_extra.onnx_runtime()` refuses with
`BROKEN_RUNTIME_DEPENDENCY` when both are present, and with `LOCAL_INFERENCE_UNAVAILABLE` when
neither is. The same fresh-interpreter test proves that importing the RTMPose driver and the pose
pipeline leaves `onnxruntime` out of `sys.modules`. The torch gate below still runs first for every
`local` connection, RTMPose's included.

## The runtime compatibility gate

A default install reaches machines the runtime was never measured on, so "is it
installed" is not the question. `runtime.py` answers the question that matters -
*may this model, for this task, on this device, run on this machine?* - in one place,
and every caller asks it before it does anything that costs.

```mermaid
flowchart TD
    Req["a local request
suggest, pre-label, download, size"]
    Tier{"require(): tier is modern?
platform, importable, torch 2.10+
not 2.14.x, transformers 5.17+"}
    Dev{"admit(): requested
device present?"}
    Safe{"revision publishes
safetensors weights?"}
    Go["download, load or enqueue"]
    Refuse["typed refusal with details
nothing downloaded, loaded or enqueued"]

    Req --> Tier
    Tier -->|no| Refuse
    Tier -->|yes| Dev
    Dev -->|no| Refuse
    Dev -->|yes| Safe
    Safe -->|no| Refuse
    Safe -->|yes| Go
```

- **The profile reads metadata, not modules.** Versions come from `importlib.metadata`, so
  building one imports nothing heavy; the array library is imported only to ask which devices
  exist. The platform is the interpreter's, so an x86_64 Python under Rosetta is profiled as an
  Intel Mac and the message says so.
- **Four tiers, one runnable.** `modern` (torch 2.10 or newer, not 2.14.x, with transformers 5.17 or newer) runs
  models. `legacy` is the torch 2.2 / transformers 4.57 stack: recognized so the refusal can name it,
  and refused. `absent` is no torch; `unsupported` is anything else, with the reason.
- **Device discovery is opt-in.** The default profile does not import torch and reports devices
  as `not_probed`. `probe_devices()` imports it and enumerates devices without loading a model,
  downloading anything or opening a workspace; only `visionset inference providers
  --probe-devices` calls it. REST and MCP never probe themselves and carry `not_probed` unless the
  process already probed. The result is the additive `runtime.device_probe` (`status`: `not_probed`,
  `probed`, `no_accelerator`, `runtime_not_installed`, `unsupported_platform`, `probe_failed`;
  `runtime.devices` is null on `probe_failed`). Discovery is not readiness: `admit()` and the
  no-fallback rule below are unchanged.
- **Each refusal is a kernel error with a code.** `LOCAL_INFERENCE_UNAVAILABLE` (a supported
  platform whose runtime is missing) was already there; five are new: `UNSUPPORTED_PLATFORM`, `UNSUPPORTED_RUNTIME_VERSION`, `BROKEN_RUNTIME_DEPENDENCY`,
  `INFERENCE_SECURITY_RESTRICTED` (by tier, and for a revision with no safetensors weights) and
  `INFERENCE_DEVICE_UNAVAILABLE` (device). A prompt a model cannot take stays `UNSUPPORTED_PROMPT`; a
  refusal for a family that does not answer a task waits for the multi-task adapter work. All carry the same structured details: platform,
  architecture, Python, runtime versions, available devices, model, revision, task, device,
  reason, alternatives. Their messages are published because the message is the remedy; see
  [error codes](../../error-codes.md).
- **The same answer, listed.** REST `GET /inference/providers`, `visionset inference providers`
  and MCP `list_providers` return the profile and, per family and per curated model, the decision
  a local run would get, so a client sees a refusal before it asks. Devices are included only
  after a probe.
- **No fallback.** A requested `cuda` or `mps` that is absent is refused; the CPU is chosen only
  when the connection says `cpu`.
- **Why not the kernel.** The kernel keeps only the error types. Compatibility needs package
  metadata and a registry of installed drivers, and it must not import a framework.

## Where it sits

`visionset.inference` may not import `visionset.server`, `visionset.cli`,
`visionset.mcp` or `visionset.jobs`. The last is not tidiness: the download
handler imports *this*, so the reverse would close a cycle - and would put the
heavy runtime back on the path a worker takes at spawn.

The port itself is held to a narrower rule by
[`tests/architecture/test_model_provider_port.py`](../../../../tests/architecture/test_model_provider_port.py):
`kernel/ports/model_provider.py` may import the kernel's own domain and the
standard library, and nothing else. A signature naming a `Path` says there is a
filesystem in common; one naming a tensor says there is an array library in
common. Neither survives a network, and the port has to be implementable across
one.

## Shared weights: checks, repair and coordination

Weights live in the runtime user's Hugging Face cache (`hub_cache.py`), shared with
every workspace and with other applications. VisionSet writes nothing inside it
except through `huggingface_hub` itself, and keeps its own records in
`visionset-meta/<cache key>/` beside it: the published digests (`digests.py`), a
lock per snapshot and the damage verdict (`snapshot_guard.py`), each keyed by the
effective cache, the repository and the pinned revision. Why weights are not
workspace content is the decision
[weights belong to the user, not the workspace](../decisions/weights-belong-to-the-user-not-the-workspace.md).

```mermaid
flowchart LR
    Check["check_integrity\nread-only"]
    Verdict[("visionset-meta\ndamage verdict")]
    Plain["download_weights"]
    Repair["download_weights\nrepair=true"]
    Hub["hf_hub_download\nforce_download, damaged files only"]
    Load["provider resolution\nany workspace"]

    Check -->|damaged| Verdict
    Check -->|intact| Verdict
    Plain -->|re-reads recorded files| Verdict
    Repair --> Hub
    Hub -->|re-read, then clear| Verdict
    Verdict -->|refuses while damage stands| Load
```

- **A check is read-only.** `integrity.verify_snapshot` reads and reports; it is
  `check_integrity` that records a damage verdict, drops loaded copies and stands
  the connection down. Damaged, incomplete and unverifiable are distinct errors.
- **Repair is explicit** and sits on `fetch_weights(repair=True)`, the body every
  surface's download already shares, so it needed no new action, gate or job type:
  `integrity.repair_snapshot` re-fetches exactly the failing files of that
  repository and revision through the library's `force_download` and verifies them
  before the verdict is cleared.
- **Coordination.** `fetch_weights` and `check_integrity` hold the snapshot's lock
  (`flock`, or `msvcrt` on Windows) for their whole read or write, so VisionSet
  processes serialise per snapshot; the library's own locks cover each transfer.
  Other applications on the cache are not coordinated with, and the docs say so.
- **Residency follows the verdict.** `ProviderPool` keys a loaded provider on the
  verdict record's identity as well as the connection's, so a verdict or repair
  written by any process makes the next request re-resolve; the process that wrote
  it also calls `ProviderPool.evict`. Resolution refuses with `WeightsDamaged`
  while damage stands.
- **No lifecycle reaches it.** Deleting a connection, a project or a workspace
  touches workspace metadata only.

## Availability: what the shared cache holds now

`setup_state` is a workspace's record that it set a connection up; it cannot
also be the answer to *is this usable now*, because the cache under it changes
without the workspace. That answer is computed in `availability.py`, below every
surface, from local evidence only: a curated revision's artifact manifest
([backend checkpoint manifests](model-admission.md#backend-checkpoint-manifests)),
else the library's cached listing of the commit (`get_cached_repo_tree`, the
`trees/<commit>.json` a snapshot download writes), else the digests VisionSet
recorded, then the presence of each listed file, with
a standing damage verdict outranking both. No network, no write, no lock.

```mermaid
flowchart LR
    Manifest[("inference/checkpoint_manifests
curated artifact manifest")]
    Tree[("trees/&lt;commit&gt;.json
library listing")]
    Digests[("visionset-meta
digest record")]
    Verdict[("visionset-meta
damage verdict")]
    Inventory["availability.snapshot_inventory"]
    Status["WeightsCache
available · unverified · incomplete · missing · damaged"]
    Wire["ConnectionOut.weights_cache
CuratedModelOut.weights_cache
REST · CLI · MCP · browser"]
    Setup["fetch_weights
pre- and post-condition"]

    Manifest --> Inventory
    Tree --> Inventory
    Digests --> Inventory
    Verdict --> Inventory
    Inventory --> Status
    Status --> Wire
    Status --> Setup
```

- **The kernel holds the vocabulary, not the reading.** `WeightsAvailability`
  and `WeightsCache` are kernel domain values so `visionset.wire` and the server
  can project them; the reading needs the Hub library and stays here.
  `weights.weights_cache_of` is the one entry point every surface calls, and it
  answers `None` for an `http` connection, a base install, or a driver whose
  weights source does not report its cache (an optional `inventory` method,
  which the in-tree drivers delegate to `HuggingFaceWeights`). It changes no
  `allowed_actions`: a client labels the status, it does not derive legality
  from it.
- **The catalog reads through the same entry point.** `weights.curated_cache_of`
  asks the driver that declares a curated entry for the `inventory` a
  connection on that pair would get, so `CuratedModelOut.weights_cache` (REST)
  and `visionset.wire`'s curated entry (MCP, CLI) cannot disagree with the
  connection created from it. `WeightsCache.bytes_needed` derives what a set-up
  would still fetch. The work per entry is bounded by its revision's listed
  files; nothing walks the rest of the cache, and nothing reaches the network.
- **Set-up is gated on the same reading.** Offline, `fetch_weights` refuses a
  snapshot the evidence shows partial (`WeightsIncomplete`) or cannot list
  (`WeightsUnverifiable`) before anything runs; after any transfer it refuses
  rather than records ready over the same two readings. A complete snapshot
  sets up offline with no transfer.
- **Creation sets up from an available snapshot.** `InferenceConnectionService.create`
  takes a `CachedSetUp` port; every surface passes `weights.CachedSnapshotSetUp`.
  The kernel asks only when the connection may download weights and `cached`
  reads `available`, then calls `set_up_offline`: `fetch_weights(offline_only=True)`,
  the same sequence under `hub_cache.local_only`, a context variable that makes
  `offline()` true for that call alone (so `snapshot_download` runs
  `local_files_only`, and sizing and digest recording ask no hub) without
  touching the process-wide `HF_HUB_OFFLINE` a concurrent download relies on.
  It refuses rather than waits on a held snapshot lock. Any refusal leaves the
  connection `not_set_up`; creation itself never fails over it, even on an
  unexpected error. Only a revision pinned to a whole commit is asked: a branch
  or tag the cache resolved earlier may have moved, so it keeps the explicit
  download. The stand-in driver and third-party weights sources are not asked,
  since only shipped sources are known to honour the scope.
- **Progress counts the transfer, not the revision.** The size is the published
  (or locally listed) total less what the cache held when the run began, and
  the byte sampler subtracts the repository's bytes at its start, so a cache hit
  reports `0 of 0`.

## Adding a family, and the candidates worth adding

A model whose family and output contract already match an installed driver can
be curated without changing the resolver. For a new family, add its
`model_type` to the driver's `families` mapping and verify how its prompts and
post-processing match the declared capability and output geometries. Adding a
capability also requires changing the kernel's capability vocabulary and the
callers that consume it.

The family a connection resolves on is read literally out of the snapshot's
`config.json`, not resolved through `transformers`, which can only name a type it
registers itself. That is what lets a driver installed from outside this
distribution serve a family nothing here has heard of.

The example checkpoints below illustrate different integration paths. Their
listed model types and licenses reflect a review on August 10, 2026. Verify the
checkpoint and revision before curating it.

### Four rules for curating one

**A license is verified per checkpoint, never per family.** Read the LICENSE of
the checkpoint being curated, and record the license, the revision and the date it
was verified beside it, as the entry's admission evidence: one record per axis -
code, weights, base model, training data, runtime libraries, redistribution,
provenance, integrity - under the policy in [model admission](model-admission.md).
An entry is added only once its evidence admits it. Checkpoints inside one family disagree -
`OpenGVLab/InternVL3-8B` declares `apache-2.0` while `OpenGVLab/InternVL3-78B`
declares `other`, so a family-level verdict would have been wrong for one of them
whichever way it was written. Second-hand summaries disagree with the repositories
as well: a survey in circulation classifies SAM 2 as custom-licensed, where the
repository ships plain Apache-2.0.

**Weights come from the original publishers, through `transformers`.**
Third-party inference and labeling-ecosystem frameworks are not taken as runtime
dependencies; external work in that space is design reference only. A candidate
that exists solely inside one is excluded on that ground alone.

**Copyleft and business-source licenses are never bundled and never curated.** At
most they are reachable through the **Custom model...** path a user types
themselves, at that user's own compliance risk.

**A gated model may be curated, and may never be the default** (2026-08-15,
superseding the narrower rule this replaces, which excluded gated licenses
alongside copyleft ones). Nothing is bundled either way: weights are fetched by
the user, from the publisher, after that user has accepted the publisher's terms
themselves, which is the same act whether the id came from a curated list or was
typed in. What curation adds is that the requirement is *stated* - the entry
carries the sentence and the page where access is requested, and the form shows
both before a download is offered. Leaving such a model out does not spare anybody
its terms; it means the people who want it find the id elsewhere and type it in,
having read nothing. The default entry must stay one that anybody can fetch, so
that opening the form is never itself a refusal. Gating and admission are separate
facts: gating is how the weights are fetched, admission whether their terms are
permissive. The default must be admitted as well as ungated, and a test holds it
to both; a gated entry keeps its own verdict, which for `facebook/sam3` is denied
(2026-12-03).

**`transformers`-native is strongly preferred**, because it is one integration
surface. A candidate published only as a raw `.pt` or `.onnx` checkpoint needs its
own loader and its own adapter, which is a different order of cost from a set
entry however small the model is.

**Curated entries are declared by the driver that runs them**, as a tuple of
`CuratedModel` on its `curated` member, and the server hands the whole installed
set to a form through `GET /inference/providers`. They are not a constant in this
repository's frontend, and could not be: the list a form shows has to include the
entries of a driver somebody installed from elsewhere.

An entry records a model id, a pinned revision, the family it declares, one line
of hint, and - as a pair or not at all - the access requirement and the page it is
requested on. It records **no size**: what a download costs is read live for the
exact pair while somebody is still deciding, and a number frozen into a list would
be a second answer to a question already answered accurately.

The license is recorded per entry, as data, because a family-level verdict is wrong
for any family whose checkpoints disagree: each entry carries its `evidence`, the
shared parts of which live in `inference/evidence.py`, and its admission is derived
from that evidence at the entry's own revision. The access requirement travels as
data too, in `access_note` and `access_url`, because that is the half an interface
has to render. Entries added before this policy were reviewed against it on
2026-12-03 and kept, whatever their verdict, so no configured connection changes;
the verdicts are published in [model admission](model-admission.md).

### What ships today

| Family (`model_type`) | Capability | Curated checkpoints | License | Admission |
| --- | --- | --- | --- | --- |
| `sam` | `point_suggest`, `box_suggest` | `Zigeng/SlimSAM-uniform-77` | Apache-2.0 | admitted |
| `sam2`, `sam2_video` | `point_suggest`, `box_suggest` | `facebook/sam2.1-hiera-{tiny,small,base-plus,large}` | Apache-2.0 | admitted |
| `sam3_video` | `point_suggest` | `facebook/sam3` | SAM License, access granted by request | denied |
| `grounding-dino` | `text_detect` | `IDEA-Research/grounding-dino-{tiny,base}` | Apache-2.0 | admitted |
| `mm-grounding-dino` | `text_detect` | none | - | - |
| `rf_detr` | `class_list` | `Roboflow/rf-detr-{nano,small,medium,large}` | Apache-2.0 | admitted |
| `rf_detr.RfDetrForInstanceSegmentation` | `class_list` | `Roboflow/rf-detr-seg-{nano,small,medium,large,xlarge,xxlarge}` | Apache-2.0 | admitted |
| `d_fine` | `class_list` | `ustc-community/dfine-{small,medium,large,xlarge}-coco` | Apache-2.0, COCO-only | admitted |
| `siglip` | `text_detect`, answered as `classification_tag` | `google/siglip2-base-patch16-224` | Apache-2.0 | admitted |
| `owlv2` | `text_detect` | `google/owlv2-base-patch16-ensemble` | Apache-2.0 | admitted |
| `owlvit` | `text_detect` | `google/owlvit-base-patch32` | Apache-2.0 | admitted |
| `upernet.UperNetForSemanticSegmentation` | `class_list`, answered as one `mask` per class | `openmmlab/upernet-convnext-{tiny,base}` | MIT, ADE20K data-lineage caveat | admitted |
| `rtmpose` | `box_suggest`, answered as `keypoints` for `pose` | `robomous/rtmpose-m-coco-256x192` (this project's pinned ONNX conversion of OpenMMLab's checkpoint) | Apache-2.0, AI Challenger data-lineage caveat | admitted |

The capability column is the prompt; the full offers each family declares are the
matrix in [`providers.md`](providers.md#declaring-offers).

`mm-grounding-dino` is declared by the shipped text-prompt driver and therefore
already resolves; what
it lacks is a curated entry. Resolvable versus curated is the first distinction to
check about any candidate below.

### `text_detect` - already resolvable, only uncurated

Both of these declare `model_type: mm-grounding-dino` and the
`MMGroundingDinoForObjectDetection` architecture, so they land in the shipped
family set with no resolver change at all. Both need their post-processing
signature confirmed against the locked `transformers` before curation, which is
the thing that driver's declaration is narrow about.

| Candidate | Publisher | License | Cost |
| --- | --- | --- | --- |
| `openmmlab-community/mm_grounding_dino_tiny_o365v1_goldg_v3det` | OpenMMLab | `apache-2.0` | catalog entry only |
| `iSEE-Laboratory/llmdet_base` | iSEE Laboratory | `apache-2.0` | catalog entry only |

LLMDet illustrates why the resolver reads the configuration. Its name differs
from MM-Grounding-DINO, but the checkpoint declares that family.

### `text_detect` - new family, real integration

| Candidate | `model_type` | Publisher | License | Cost |
| --- | --- | --- | --- | --- |
| `omlab/omdet-turbo-swin-tiny-hf` | `omdet-turbo` | OmLab | `apache-2.0` tag; read the LICENSE file before curating | family entry + post-processing check |

It takes a different post-processor from the Grounding DINO family - no
`input_ids`, no `text_threshold` - which is exactly the failure the narrow family
set exists to prevent, so it is not a one-line addition however similar the
interface looks.

OWLv2 and OWL-ViT are no longer candidates: they ship as the `owlv2` and `owlvit`
families, in their own driver (`owl`) with their own post-processing, because OWLv2
pads the picture to a square before resizing it and OWL-ViT does not, so the two
restore coordinates differently. Image-guided queries are not offered.
`google/owlvit-large-patch14` is not curated: it publishes only `pytorch_model.bin`
([model admission](model-admission.md#verdicts-recorded-today)).

### `point_suggest` - lightweight alternatives

Evaluated in #1501, measured against `sam2.1-hiera-tiny` and SlimSAM on one CPU and one GPU
([the numbers](model-admission.md#lightweight-promptable-alternatives-evaluated)). None is curated.

| Candidate | Publisher | Weights licence | Loads through | Outcome |
| --- | --- | --- | --- | --- |
| EfficientSAM-Ti, -S (`yunyangx/EfficientSAM`) | the first author's repository | `apache-2.0` on the Hub, permitted by the publisher rule | a pickled `.pt` and the author's package; no `transformers` class | not curated: slower than `sam2.1-hiera-tiny` (Ti) or much slower and larger (S); negative points unsupported; the pickle is refused by safetensors-only loading |
| MobileSAM (`ChaoningZhang/MobileSAM`) | the authors' repository | none stated; the Hub mirrors disagree (`mit`, `apache-2.0`) | a pickled `.pt`, the `mobile_sam` package and timm; no `transformers` class | not curated: weights licence unknown. 1.7x faster than `sam2.1-hiera-tiny` on a CPU and 2.3x on CUDA, so it is the one worth revisiting |

Curating either would add a driver with its own loader, a runtime dependency (`timm`, or the
authors' packages, or `onnxruntime` for an ONNX route) and a new weights format that the
safetensors-only rule refuses today. A future entry is a new driver beside `sam`, not a row in
`SAM_FAMILIES`, because neither is a `transformers` `Sam*Model`.

### A new capability: `embed`

Exemplar filtering for batch pre-labeling is the use that would justify it. No
capability is designed for either candidate today, so both cost a family and an
adapter on top of the vocabulary itself.

| Candidate | `model_type` | Publisher | License |
| --- | --- | --- | --- |
| `facebook/dinov2-base` | `dinov2` | Meta | `apache-2.0` |

SigLIP 2 base is no longer a candidate: it ships as the `siglip` family. Its
`model_type: siglip` is shared with SigLIP 1 and fine-tuned heads - the generation is in
the name and not in the config, which is the trap the per-checkpoint rule exists for, so
the driver refuses any other architecture at load.

### Multi-task VLM assist - exploratory

Nothing here maps onto a capability this build has. Listed so that the licenses
are on record if one is ever designed for them.

| Candidate | Publisher | License |
| --- | --- | --- |
| `microsoft/Florence-2-base` | Microsoft | `mit` |
| `Qwen/Qwen3-VL-8B-Instruct` | Alibaba | `apache-2.0` |
| `OpenGVLab/InternVL3-8B` | OpenGVLab | `apache-2.0`, where `InternVL3-78B` is `other` |

### Video

`sam2_video` is served twice by the point-prompt driver: one image at a time through
`Sam2Model`, and as a [sequence session](#a-sequence-session-carries-reviewed-seeds-through-frames)
through `Sam2VideoModel` for the pinned revisions admitted to that path. Tracker families such as
ByteTrack (MIT) pair with any detector rather than replacing one, so they are a pipeline
question and not a family entry. The shipped answer to that question is
[detection-based association](#a-sequence-is-tracked-by-linking-per-frame-detections), which
adds no family and no dependency.

**Keyframe propagation runs on SAM 2.1** ([#1729](https://github.com/Robomous/VisionSet/issues/1729)).
`SamProvider.build` returns `LocalSam2VideoProvider` for a `sam2` or `sam2_video` connection whose
model id and revision are in `SEQUENCE_ADMITTED` (`inference/sam_video.py`). Any other revision,
family or typed-in id is built as the single-image runner, which `require_sequence_segmenter`
refuses with `SEQUENCE_SESSION_UNSUPPORTED`. Admission is per runtime path, so the point-prompt
verdict does not carry over; the video path's own evidence and its limits are in
[model admission](model-admission.md#sam-21-mask-propagation).

- **Loading.** A runtime the checkpoint was not admitted on is refused before anything loads.
  Entering the session checks every frame decodes to its stated size, then loads
  `Sam2VideoProcessor` and `Sam2VideoModel` offline, at the connection's revision, device and
  precision. A frame is decoded and resized on the CPU only when the model reads it; the weights and
  the tracking state live on the device. Leaving the session releases both on every path, an
  exception or a cancellation included.
- **Running.** Each seeded object runs alone in one inference session, reset between objects, the
  earliest-seeded last. Its seeds are conditioned first, then it is carried forward from its
  earliest seed to the last frame and backward to the first. A box seed is answered as the box around the mask, a mask seed as a
  mask; a frame where the mask is empty answers no region for that object. The confidence is the
  model's object score.
- **Answers.** A frame is answered, in frame order, as soon as every object has tracked it. When the
  last object is seeded on the first frame, answers stream as it is tracked and a caller's stop
  between answers stops the model; otherwise the earlier objects run whole, and the frames before
  the last object's first seed wait for its backward pass. `cancel()` from another thread is
  honoured between model steps. Running out of memory in a step, a seed's placement or a mask's
  lift is `INFERENCE_OUT_OF_MEMORY`.

**The tracking mode `mask_propagation` is still refused** (`TRACKING_MODE_UNSUPPORTED`). It was
evaluated for [#1585](https://github.com/Robomous/VisionSet/issues/1585) and not built: the track
proposal path calls no sequence session, so admitting the driver for keyframe propagation does not
change what a track proposal run accepts.

### The gate a gated model hits

The curated `facebook/sam3` checkpoint requires gated access. Its download uses
the Hugging Face client, which can read `HF_TOKEN` from the environment of the
server or CLI after the user has requested and been granted access. The form
shows the access requirement before download. The download-size lookup uses
Hub metadata, which is available before access is granted.

The downloader uses the Hub client's exception type to identify an access
failure. The same HTTP status can also mean the model ID is unknown.

Point prompts run through the tracker half of the architecture, which agrees with
SAM 2 signature for signature; the concept segmentation the model is named for is
not integrated, and the entry declares `point_suggest` alone.

**Which name a connection resolves on is the trap here, and it cost a revision.**
The repository publishes one artifact carrying the whole architecture, and the
family is read from the top of its config:

```
Sam3VideoConfig            model_type = sam3_video          <- what resolves
|-- detector_config        model_type = sam3                <- concepts and words
+-- tracker_config         model_type = sam3_tracker_video  <- the promptable half
```

Only `sam3_video` belongs in the point-prompt driver's declaration. `sam3` is the concept detector,
and admitting it would route a text model to the point adapter. A register built
by reasoning from the `transformers` class names produces `sam3` and
`sam3_tracker`, neither of which any published checkpoint declares, and the
capability is then unreachable while every test agrees with the guess that built
it. The rule this restates: a family entry is a string read out of a config, and
the test that holds it names the configs it was read from.

## A point suggestion is a proposal; only an accepted one is written

```mermaid
sequenceDiagram
    participant E as editor
    participant S as POST /inference/suggest
    participant P as point-prompt runner
    participant B as browser runtime (worker)
    participant A as annotation write

    alt server connection
        E->>S: asset, positive and negative points, allowed_geometries
        S->>P: points in the asset's pixels
        P-->>S: masks (the image embedding is cached, not recorded)
        S-->>E: regions, model_ref, confidence, nothing stored
    else browser model
        E->>B: prepareImage once, then suggest with the accumulated points
        B-->>E: regions, model_ref, confidence, nothing stored
    end
    E->>A: accept: provenance model, the answer's model_ref and confidence
    Note over E,A: discarding a suggestion costs nothing
```

Both paths return the same three things a label needs to name its source, and neither writes: a
suggestion made and dropped leaves the workspace as it was. The browser path never calls the
server route; the editor sends the same accumulated points either way, not a diff. Batch proposals take the other road, below, and arrive `pre_labeled`.

## A schema proposal is checked, not stored

`visionset.inference.propose` runs the pre-label plan over one asset and returns
`Proposal` values with ids derived from their origin and content; nothing is written.
`ProposalService.accept` in the kernel recomputes those ids, compares the origin with the
asset, the batch's pin and the connection as they are now, and writes the selection through
`add` (reviewed) or `enter_unreviewed` (unreviewed) in one unit of work. Plan, run and propose
share `resolve_offers` and `plan_for`, so what a plan says is what a run asks. Why proposals are
stateless, and what that does and does not prove, is in
[the offers decision](../decisions/a-model-is-offered-as-tuples-never-as-sets.md#amended-1491-what-shipped-and-where-it-differs).

The editor's review of a proposal is local until the person accepts it. Rejected and discarded
proposals never reach the server.

Which proposals restate a stored label is a kernel rule,
[`already_labeled.py`](../../../../src/visionset/kernel/domain/already_labeled.py), and every
proposing function fills `already_labeled` through it after the model answers. It is on the set,
not on a proposal, because a proposal is sent back whole to be accepted and its id must not depend
on what the asset holds. `accept` does not read it: each surface's default leaves the listed ones
out, and a deliberate selection is stored.

```mermaid
sequenceDiagram
    participant E as Editor
    participant R as Routes
    participant S as ProposalService

    E->>R: save local edits (commit)
    E->>R: POST /jobs/{job}/assets/{asset}/proposals
    R-->>E: proposals with origin and already_labeled (nothing stored)
    Note over E: filter, select, reject locally
    E->>R: save local edits (commit)
    E->>R: POST .../proposals/accept (kept only, unchanged, intent reviewed)
    R->>S: accept
    S-->>R: stored rows, or a refusal
    R-->>E: rows
    Note over E: adopted as one undo step
```

## A detector's boxes prompt a segmenter, and both stages are named

`visionset.inference.propose_pipeline` is `propose` with two connections: a detector offering
`(detect, text_detect, bbox)` and a segmenter offering `(segment, box_suggest, polygon)`. Both
connections and their offers are resolved, and the job, asset, schema and selection checked,
before either runner is built. The plan is `plan_for` over one composite offer -
`(segment, text_detect, polygon)` - so the classes asked and their mapping are a single model's,
and only polygons are written. The segmenter is asked once per asset with every kept box as one
`BoxPrompt`, and answers one `SegmentedMask` per box in box order: position is identity, a box it
could not answer keeps its place with a mask of no rows, and an answer of another length is
`SegmenterAnswerMisaligned`. Each mask goes through `masks.shapes_from`, the click pipeline,
centred on its box.

```mermaid
sequenceDiagram
    participant C as caller (REST, CLI, MCP)
    participant P as propose_pipeline
    participant D as detector (text_detect)
    participant S as segmenter (box_suggest)
    participant M as masks.shapes_from

    C->>P: job, asset, detector, segmenter
    P->>P: resolve both offers, job, asset, schema, plan (no runner yet)
    P->>D: TextPrompt(schema classes)
    D-->>P: boxes with labels and scores
    P->>P: map to classes, drop unmapped and off-frame, clip to the frame
    alt no box kept
        P-->>C: empty ProposalSet (segmenter not asked)
    else boxes kept
        P->>S: BoxPrompt(boxes, native pixels)
        S-->>P: one mask per box, in box order
        P->>M: each mask, the class's shapes, the box centre
        M-->>P: one polygon, or none (counted unsegmented)
        P-->>C: ProposalSet, origin.components = [detector, segmenter]
    end
```

A proposal's `confidence` is the detector's and `mask_confidence` the segmenter's; the second is
outside the id, like `label`. The origin names the segmenter as the label's author and carries
both stages, so the existing acceptance writes the composite record and goes stale when either
stage moves. Nothing here is written. Pre-label runs still ask one model.

Once accepted, a label can only be written again through `add`, when an undone delete brings it
back in the editor. Its `suggested_by` claim then carries the origin's stages as
`SuggestionSource.components` (the same `OriginComponent` values), and `AnnotationService.add`
resolves every stage's connection in the write's transaction. `suggestion_inference` holds each
stage to the check `ProposalService` makes on an origin's stages - the connection exists and
still runs the stage's model, revision and recorded driver - and refuses with
`InvalidAnnotation`, not `ProposalStale`, because a claim is not a proposal. The record's
`components` are the claimed stages; its top-level model, revision and driver are still read from
the last stage's connection.

## A sequence is tracked by linking per-frame detections

`visionset.inference.propose_tracks` asks a detector's `(detect, *, bbox)` offer about each
occurrence of a sequence range and links the boxes with the kernel's pure `associate`
(`kernel/domain/tracking.py`). A tracking mode is not an offer: `TrackingMode` names
`detection_association`, which runs on offers already declared, and `mask_propagation`, which stays
refused. `ServedCapability.modality` stays `image`, so no list of models gains a temporal
claim.

```mermaid
sequenceDiagram
    participant C as caller (REST, CLI, MCP)
    participant Q as background job (REST only)
    participant P as propose_tracks
    participant D as detector (detect, bbox)
    participant A as associate (kernel, pure)
    participant T as TrackService.accept_proposals

    C->>P: job, connection, source, start..end, parameters
    P->>P: mode, offers, job, source kind, range, schema, plan (no runner yet)
    P->>P: stop before the first occurrence not unannotated in the job
    Note over C,Q: REST answers 202; the run is a row with processed/total
    loop each occurrence, ascending position
        P->>P: should_stop? (cancel: answer nothing, write nothing)
        P->>D: the occurrence's asset, once per distinct asset
        D-->>P: boxes, labels, scores
    end
    P->>A: (position, mapped boxes) per occurrence, parameters
    A-->>P: tracks as (frame, box) links
    P-->>C: TrackProposalSet: origin, tracks, stopped_at (nothing stored)
    C->>T: selected tracks + origin, unchanged
    T->>T: ids, pin, revision, occurrences, content, write gates
    T-->>C: boxes (model, reviewed), tracks, observations: one transaction
```

**Why proposals, not a run that writes.** A pre-label run enters unjudged labels at
`pre_labeled`, and [a track observes frame occurrences](../decisions/a-track-observes-frame-occurrences.md)
settles that `pre_labeled` model output carries no track: observing is withheld there. So a
tracking run writes nothing. Its tracks reach the store only through a person's acceptance,
which writes each box through `add` and the track and observations in the same transaction.
Cancellation, a crash or a failed run therefore leave review state exactly as it was. The run's
answer is the background row's result, bounded by `MAX_TRACKING_OCCURRENCES` (300).

**Determinism.** Candidates are canonically ordered within a frame. Pairs are taken by
descending IoU, then track creation order, then candidate order. No set iteration decides
anything. A box's id is derived from what answered (job, pin, connection, model, revision,
`model_ref`, driver, prompt kind), the occurrence, the asset content, the class, the box and its
score, and not from the range or the association parameters. The same detection proposed by two
overlapping runs is therefore one box, and accepting both cannot store it twice: the second
acceptance meets it already observed. A track's id is derived from the whole origin (adding the
range, mode, `greedy_iou_v1`, parameters and floor) and its box ids. Equal inputs give equal
ids, and an acceptance re-derives them. At most `MAX_DETECTIONS_PER_FRAME` (100) boxes of a
frame, the most confident, are linked. Optional gating (`greedy_gated_v1`) adds constant-velocity
motion, caller-supplied appearance embeddings and an ambiguity margin that leaves a close call
unlinked; it is recorded in the origin and absent by default - see
[annotations](../../annotations.md#gated-association-motion-appearance-and-ambiguity).

**Reviewed boundaries.** The run stops before the first occurrence whose asset the job does not
hold at `unannotated`, or which carries any label (a frame skipped and restored reads
`unannotated` with a person's labels still on it). Acceptance re-applies the write gates: `require_writable`, and the
`observe` withholding for `pre_labeled`. A frame settled or pre-labeled after the run refuses the
whole acceptance.

**The contract the track editor consumes ([#1515](https://github.com/Robomous/VisionSet/issues/1515)).**
Inputs: `connection_id`, `source_id`, `start`, `end`, optional `mode`, `prompt`, `association`
(`iou_threshold`, `max_gap`, `minimum_track_length`) and `minimum_confidence`. Outputs:
`TrackProposalSetOut` with `origin`, `tracks` (each with `id`, `label_class` and `frames` of
occurrence, position, asset, content hash, annotation id, box and confidence), `frames_run`,
`stopped_at`, `stopped_progress` and the discard counts. An acceptance also refuses a box outside
the origin's range or under its floor (`PROPOSAL_MISMATCH`), and a stored box edited since
(`PROPOSAL_STALE`). Progress is the background row's
`processed` / `total`, counted in occurrences. Cancellation is between occurrences and proposes
nothing. Refusals before running are `TRACKING_MODE_UNSUPPORTED`, `INVALID_SEQUENCE_RANGE`,
`SOURCE_NOT_SEQUENCE`, `UNSUPPORTED_MEDIA`, `UNSUPPORTED_TASK`, `UNSUPPORTED_PROMPT` and
`GEOMETRY_NOT_PRODUCED`, plus the job, batch and schema refusals a pre-label run has. Reading a
run early is `TRACK_PROPOSALS_NOT_READY`. Acceptance refusals are `PROPOSAL_MISMATCH`,
`PROPOSAL_STALE`, `ASSET_NOT_WRITABLE`, `ASSET_NOT_JUDGED` and the write gate's. Not supported:
mask propagation, seeding from an existing track or keyframe, extending an existing track,
interpolation, and suppressing a detector's duplicate boxes.

## A sequence session carries reviewed seeds through frames

A single-image port cannot say *carry this object forward*, so propagation is a separate port,
[`SequenceSegmenter`](../../../../src/visionset/kernel/ports/sequence_segmenter.py), beside
`ModelProvider` and `PointSegmenter` rather than a widening of either. The single-image ports
and every shipped runner are unchanged.

- **Request.** A `SequenceRequest` is one source's `FrameOccurrence` values in strictly
  increasing position, each with its bytes and pixel size, and one or more `SequenceSeed`
  values: an object id, the occurrence it is placed on, a label, and a box or a whole-frame mask
  in asset pixels. An object may be seeded on several frames, once on each. The request carries
  `SequenceLimits`, at most `MAX_SEQUENCE_FRAMES` (the tracking run's 300) frames and
  `MAX_SEQUENCE_SEEDS` (32) seeds. It refuses on construction, before anything loads:
  `INVALID_SEQUENCE_REQUEST` (empty, unordered, repeated, two sources, a seed off the run or
  repeated on a frame), `SEQUENCE_LIMIT_EXCEEDED`, and `PROMPT_POINT_OUT_OF_BOUNDS` for a seed
  box past its frame or a seed mask of another size.
- **Session.** `open_session(request)` returns a session that holds nothing until entered.
  Inside the `with` block, `propagate()` yields one `OccurrencePrediction` per frame in
  position order, each stamped with `model_ref`, about seeded objects only; `reset()` drops
  what propagation accumulated and lifts a cancellation; `cancel()` is cooperative,
  idempotent and the one method safe from another thread. Leaving the block releases
  everything on every path - normal end, cancellation, or an exception on either side.
- **Negotiation.** No offer and no `ModelCapability` implies a session. A caller narrows the
  built `Runner` with `require_sequence_segmenter`, which refuses a single-image runner with
  `SEQUENCE_SESSION_UNSUPPORTED`. `propagate_sequence` owns the session's lifetime, cancels it
  when its `should_stop` says so, and refuses an answer out of order, missing, repeated or
  about an unseeded object with `SEQUENCE_ANSWER_MISALIGNED`.
- **Proposals only.** Answers are values; nothing on this path writes or edits an annotation,
  and a seed is read, never changed. Admitting a driver to this path is a separate runtime
  admission; [SAM 2.1](#video) is the one admitted today. The weightless stand-in opens a session at
  revision `sequence` and runs no model, so there is nothing to admit.

**Propagation from keyframes is the first caller.** `propose_propagation` plans with
`PropagationService.plan` (seeds, range, direction, progress; no runner yet), builds the runner
through `ProviderPool.get`, so the runtime gate is never skipped, and narrows it with
`require_sequence_segmenter`. It asks one session about the contiguous occurrences the seeds reach,
each seed under its own `object_id` (`seed_object_id`), and ranks overlapping answers in the
kernel (`nearest_seed_v1`). Nothing on the path is model-specific: any driver satisfying the port
serves it. The contract, its refusals and acceptance are in
[Propagating from keyframes](../../annotations.md#propagating-from-keyframes). The tracking mode
`mask_propagation` stays refused: the track proposal path does not use this port.
`refresh_propagation` reruns only the occurrences a keyframe correction affects, on the same
connection through the same gate, and every run re-reads its seeds between answers so a superseded
one is cancelled. Queued, it is its own job type, `annotation.sequence_refresh`, whose payload is
the corrected run's origin and proposals and the keyframes read now, so the server keeps no run
state beyond the row; see
[Recomputing after a correction](../../annotations.md#recomputing-after-a-correction).

## A detector's boxes prompt a pose model, and both stages are named

`visionset.inference.propose_pose_pipeline` has the same two-stage shape, with a
`KeypointEstimator` in place of the segmenter. The detector offers `(detect, *, bbox)` under
any schema prompt (`text_detect`, `class_list` or `unprompted`). The estimator offers
`(pose, box_suggest, keypoints)`. The plan is `plan_for` over `(pose, <detector prompt>,
keypoints)`, so a schema without a `keypoints` class is refused there. Building the estimator
loads nothing, which is why its `joints` are read before the detector runs. `pose_plan` keeps
only the asked classes whose keypoint spec names exactly those joints, in that order (case, `_`,
`-` and spaces aside). Every other class goes to the plan's `excluded` as `incompatible_skeleton`,
and a plan left with none is `KeypointSkeletonMismatch` (409). Joints are never reordered onto a
spec.

```mermaid
sequenceDiagram
    participant C as caller (REST, CLI, MCP)
    participant P as propose_pose_pipeline
    participant D as detector (bbox)
    participant E as KeypointEstimator (box_suggest)

    C->>P: job, asset, detector, pose connection
    P->>P: resolve both offers, job, asset, schema, plan (no model loaded)
    P->>E: joints (build loads nothing)
    P->>P: pose_plan: keep classes whose spec names those joints, else refuse
    P->>D: the schema as the detector's prompt
    D-->>P: boxes with labels and scores
    P->>P: map to classes, clip to the frame, keep the 100 most confident
    alt no box kept
        P-->>C: empty ProposalSet (estimator not asked)
    else boxes kept
        P->>E: BoxPrompt(boxes, native pixels)
        E-->>P: one EstimatedPose per box, one point per joint, in box order
        P->>P: clamp points to the frame, marking a moved one unlabeled; a non-finite pose is counted unestimated
        P-->>C: ProposalSet, origin.components = [detector, pose estimator]
    end
```

An answer of another length, or a pose with another number of points, is
`PoseAnswerMisaligned` (500). `confidence` is the detector's; the per-joint scores the estimator
returns are not written and never decide visibility. A point past the frame is clamped onto its
edge and marked `UNLABELED`, the rest then `VISIBLE`; with every point inside, `visibility` is
left unset, which exporters read as visible. An asset
whose EXIF orientation turns or mirrors it is `UnsupportedMedia` before any runner is built: the
RF-DETR, D-FINE and Grounding DINO drivers read the stored pixels while RTMPose applies the
orientation, so their frames would differ. The origin names the estimator, so acceptance writes the composite record and goes stale when either
stage moves. A request naming both a segmenter and a pose connection is `UnsupportedTask`
(`require_one_second_stage`). Pre-label runs do not offer the pose pipeline: `resolve_offers`
refuses a pose-only model with `UnsupportedPrompt` naming the detector and pose model pair.

RTMPose's weights are not a Hugging Face snapshot. OpenMMLab publishes the checkpoint as a
PyTorch `.pth`, which this repository does not load, so the curated entry is an ONNX file this
project converted with `scripts/pose_models/rtmpose/export.py` and publishes on
`models.robomous.ai`. The checkpoint manifest pins its size and SHA-256, and records the
upstream checkpoint's digest and the mmpose commit. `pinned_artifacts.py` keeps a file already on
disk only when its size and SHA-256 match, fetches it otherwise under the same checks, reports a
transfer that ends early as `LocalInferenceUnavailable` rather than `WeightsDamaged`, refuses a
download when `HF_HUB_OFFLINE` is set, accepts only an https `VISIONSET_MODEL_HOST` and refuses a
redirect to anything else, and keeps the file beside the Hub cache rather than in it. This amends
[weights belong to the user](../decisions/weights-belong-to-the-user-not-the-workspace.md) as
stated there.

## A pipeline is a specification, checked before any model loads

Both two-model pipelines above are instances of one contract:
[`PipelineSpec`](../../../../src/visionset/kernel/domain/pipeline_spec.py), a value a caller sends
with a request and nothing stores ([decision](../decisions/a-pipeline-is-a-specification-with-a-content-derived-id.md)).

```json
{
  "stages": [
    {"id": "detector", "role": "detector", "connection_id": "<uuid>",
     "parameters": {"minimum_confidence": 0.3}},
    {"id": "segmenter", "role": "segmenter", "connection_id": "<uuid>", "input": "detector",
     "model_revision": "<revision>"}
  ]
}
```

| Field | Contract |
| --- | --- |
| `id` | A token, unique in the pipeline, never `image`. |
| `role` | `detector`, `segmenter` or `pose_estimator`, the closed set a composite record already names. Each appears once. |
| `input` | `image` (the default) or the id of the stage whose output this one reads. |
| `connection_id` | The connection that runs the stage; one connection runs one stage. |
| `model_revision` | Optional. When set, the connection must still run exactly this revision. |
| `parameters` | Replayable values only, on the composite record's rules: no prompt contents, free text or credentials. A detector and a segmenter take `minimum_confidence` (0 to 1); a pose estimator takes none. |

Each role has typed ports: a detector reads `image` and writes `boxes`; a segmenter reads `boxes`
and writes `masks`; a pose estimator reads `boxes` and writes `keypoints`. This build runs two
compositions, a detector then a segmenter and a detector then a pose estimator; `segmenter_connection_id`
and `pose_connection_id` beside a detector are shorthand for exactly these
(`PipelineSpec.detector_and_segmenter`, `PipelineSpec.detector_and_pose`), with no parameters, so
the floors stay request arguments.

`validate_pipeline` is the one gate, for a written-out pipeline and for the shorthand alike, and
builds no runner. In order:

1. **Graph** (`require_runnable_pipeline`, pure): unique ids, every `input` names `image` or a
   stage, one chain from the image in the listed order (no cycle, no fork, nothing unreachable),
   each role once, port types match, parameters replayable and in range - else
   `INVALID_PIPELINE`; a parameter the stage's runner does not read, or a composition this build
   does not run - `PIPELINE_STAGE_UNSUPPORTED`; one connection on two stages -
   `PIPELINE_CONNECTION_REUSED`.
2. **Request against the composition**: the task, prompt and shape rules the two pipelines have
   always applied (`UNSUPPORTED_TASK`, `UNSUPPORTED_PROMPT`, `GEOMETRY_NOT_PRODUCED`).
3. **Connections**, in run order, then each pin: a stage pinning a revision its connection no
   longer runs is `PIPELINE_REVISION_MISMATCH` (409).
4. **Offers**: the detector through `resolve_offers`, the second stage against the offer its role
   needs, then the synthetic composite offer the plan is made under - the same negotiation the
   shorthand ran before.

`propose_with_pipeline` then hands the validated stages to the same runner the shorthand uses.
A stage's `minimum_confidence` is the floor the shorthand takes as an argument; the request's
`minimum_confidence` is the detector's when its stage sets none, and is refused when both are set
and differ. A request's `connection_id` is looked up first and must be the first stage's, and a
pipeline beside a segmenter or pose connection is `INVALID_PIPELINE`, as is a `pipeline` that is
not an object. On the CLI a file that is not JSON is a usage error, before anything is read.

**Identity.** `pipeline_id` is the SHA-256 of the canonical JSON of the parsed specification:
defaults filled, keys sorted, whole-number floats written as integers. Equal content is an equal
id wherever it is written down; a changed connection, pin, parameter or stage id is another
pipeline, and so is a parameter left out beside the same parameter set to the value it would
take: the id names what was written, not what it resolves to. It is not recorded on a proposal or a label: `origin.components` already carries every
stage's connection, model, revision, driver and parameters, and adding a field to the origin would
change the id of every composite proposal. The stages a written-out pipeline records are
byte-identical to the shorthand's, so the same stages propose the same proposals, ids included.

**Evaluation protocol.** A pipeline is accepted when, for its stages:

- every refusal above is raised with no runner built (`pool.get` never called) and no model asked;
- the same specification proposes the same `ProposalSet` twice, ids included, and validates to the
  same `pipeline_id`;
- a written-out built-in pipeline proposes exactly what its shorthand does, and the shorthand's
  origin, components and proposal ids equal the ones it recorded before specifications existed;
- REST, the CLI and MCP agree on the result and on every refusal code.

`tests/kernel/test_pipeline_spec.py`, `tests/inference/test_pipeline_specs.py` and the
`pipeline-*` scenarios of `tests/surfaces/families/pipelines.py` are that protocol.

## Candidate fusion

One object can be answered more than once: by one model, by a pipeline, or by several runs over
the same image. `fuse_candidates` in `visionset.kernel.domain` decides which candidates stand for
the same object, keeps one for each, and records why
([`candidate_fusion.py`](../../../../src/visionset/kernel/domain/candidate_fusion.py)). It is an
SDK contract: no REST route, CLI command or MCP tool runs it yet, and a pre-label run or a
proposal set is not changed by it.

```python
from visionset.kernel.domain import FusionCandidate, FusionMode, FusionPolicy, fuse_candidates

outcome = fuse_candidates(
    candidates,  # FusionCandidate(key, label_class, confidence, geometry)
    annotations=existing,  # the labels already on the asset; only read
    policy=FusionPolicy(
        mode=FusionMode.SUPPRESS,
        iou_threshold=0.5,
        class_iou_threshold={"person": 0.7},
        class_aware=True,
    ),
)
outcome.kept  # FusedCandidate(key, label_class, confidence, geometry, members), in rank order
outcome.decisions  # one FusionDecision per candidate, in rank order
```

**When two candidates are one object.** Both are axis-aligned boxes of one class, and their
intersection over union is strictly greater than the threshold. Only boxes are compared, because
only a box is its own extent: two polygons whose bounding boxes overlap can share no area at all.
Every other shape - polygon, mask, keypoints, rotated box, path, tag, 3D label - is always kept,
and a box is never compared with one, which also keeps both shapes of a run that writes a box and
a polygon for each region. `class_iou_threshold` replaces `iou_threshold` for the classes it names;
both are in [0, 1]. Because the comparison is strict, `0.0` merges any pair that shares area -
boxes that only touch share none and are both kept - and `1.0` merges nothing. With
`class_aware=False`, classes are compared across and the threshold of the higher-ranked
candidate's class applies.

**What a cluster becomes.** `suppress`, the default, keeps the highest-ranked candidate
unchanged. `fuse` replaces the cluster with one box whose corners are the members'
confidence-weighted mean, keeping the highest-ranked candidate's key, class and confidence. A
cluster forms greedily around its highest-ranked candidate and is compared against that
candidate's own box, never a fused one.

**Labels already on the asset are never removed.** A candidate box that overlaps a box label in
`annotations` beyond its class threshold, under the same class rule, is dropped as `covered` by
the first such label in id order, and it absorbs nothing. The outcome has no way to name a label
for removal, so a reviewed annotation cannot be lost through this step.

**The ranking is total.** Confidence, highest first; then class name; then the top and then the
left of the extent; then the geometry's canonical JSON; then the candidate key. The result does
not depend on the order the candidates arrive in. Keys must be unique: a repeated key is refused
with `ValueError`, and a policy outside these bounds or with an unknown field does not construct.

**The evidence.** Each `FusionDecision` names the candidate and its `disposition`: `kept`,
`fused` (kept as the representative of a fused box), `suppressed` (by the kept candidate named
in `by`) or `covered` (by the annotation whose id is in `by`). A dropped candidate also carries
the `iou` that exceeded the `threshold`. Each `FusedCandidate` lists the keys it absorbed in
`members`, its own first. The outcome carries the policy it was made under.

## A recognizer's texts are written into a text class

`text_recognize` is the one task asked with the `text_recognize` prompt, and its offer is gated per
checkpoint on admission evidence by
[`recognition_admission_of`](../../../../src/visionset/inference/recognition.py), as `depth` is on
metric evidence: the pool's `served` and `offers_for` both drop the offer for a connection whose
exact checkpoint is not an admitted, curated, local entry. No driver ships one and no checkpoint is
admitted ([model admission](model-admission.md#text-recognition-candidates)).

A run asking for it (`task: text_recognize`) is the pre-label run, resolved by `resolve_offers`: a
run naming no task never asks it, so a family offering both `text_detect` and recognition keeps
answering words as before. The driver builds a `TextRecognizer`, whose
`recognize` returns `AssetRecognition`, each `RecognizedText` a bbox, obb or polygon with its string,
confidence and a `legible` flag. The plan asks only the classes that designate a transcription
(`prompt_plan`, with `not_a_text_class` for the rest), so a schema with none is refused before any
model runs. `recognized_annotations` writes each text as a region of the one asked class admitting
its shape, with the string in the designated transcription attribute and the legibility attribute
false for an unreadable text. A text no class, or more than one class, admits is discarded and
counted rather than assigned, and an unreadable text beside a class with no legibility attribute is
discarded too: it could not say so. The floor drops lower-confidence texts first, and every
annotation records the model, revision, task and prompt as any pre-label proposal does.

## One launch, whichever surface asks

```mermaid
sequenceDiagram
    participant S as REST route, CLI or MCP tool
    participant R as visionset.inference.prelabel_run
    participant P as provider pool (served, never built)
    participant Q as JobQueue + uq_job_live_pre_label
    participant L as pre_label

    S->>R: prepare_job / batch / project _launch
    R->>P: served: set-up, runtime, device, weights
    R->>R: offers, batches, jobs, pinned schemas, live runs asked differently
    R-->>S: PreLabelLaunch, or one refusal before any row
    alt REST
        S->>R: enqueue_or_join_launch
        R->>Q: add_live per job (join if equivalent, else conflict)
        R-->>S: rows, joined flags (202)
    else CLI or MCP
        S->>R: run_launch
        R->>Q: add_live per job, row running as inline:host:pid:ticks
        R->>L: execute_pre_label, one job after another
        R-->>S: PreLabelFanOutReport
    end
```

The three surfaces differ only in delivery. Every check runs over the **whole selection before
anything happens**, so a refused launch leaves the workspace as it found it. The inline report
lists every job as `completed`, `joined` (another caller's equivalent run covered it), `failed`,
`cancelled` or `skipped` (after a failure or cancel); a failure is reported in the report and does
not raise inside it, and jobs before it keep what they entered, so the report never claims
atomicity. See [one live pre-label run per job](jobs.md#one-live-pre-label-run-per-job).

Tests: `tests/inference/test_prelabel_run.py` (preflight, join, conflict, report),
`tests/kernel/test_pre_label_runs.py` and `tests/kernel/test_migrations.py` (the index and
migration 35), `tests/jobs/test_inline_tracking.py` (owner and recovery), and
`tests/surfaces/test_pre_label_run_parity.py` (one run observed, and one conflict, at every door).

## A model's label reaches a release only after a person judged it

```mermaid
sequenceDiagram
    participant M as model provider
    participant L as pre_label
    participant J as annotation job
    participant R as reviewer
    participant D as dataset
    participant X as release

    M->>L: regions with model_ref and confidence
    L->>J: enter_unreviewed (provenance model, frame pre_labeled)
    R->>J: confirm (annotated), edit geometry, or skip
    Note over J: an edit keeps provenance model and model_ref
    J->>J: complete refused while any frame is pre_labeled
    J->>D: promote the batch (judged frames only)
    D->>X: publish
    X-->>X: manifest copies labels with provenance, model_ref, confidence
```

A composite pipeline, a detector whose boxes prompt a segmenter, changes nothing in this
sequence. Its proposal origin and the stored `InferenceProvenance` carry `components`, the stages
in run order with the last being the label's author, and a proposal is stale when any stage's
connection, model or revision has changed, not only the last. See
[a composite label records every stage](../decisions/a-composite-label-records-every-stage.md).

Nothing a model proposed can complete a job, promote or publish while it is `pre_labeled`; a
skipped frame stays out of the release; a confirmed or edited one arrives still naming the model
and revision that proposed it, and the COCO export carries both in its `visionset` object.
`tests/inference/test_model_label_release_path.py` runs this path with a fake provider pool and
an `http`-typed connection, so it proves the lifecycle and the provenance fields, not any model.

## Related

[`model-admission.md`](model-admission.md) is what may be offered: the admission
policy, the verdict on every curated checkpoint, and the artifact manifest.

[`providers.md`](providers.md) is what a driver declares, how it registers, the
version pin it must carry, and the conformance suite it has to pass.

[`docs/content/inference.md`](../../inference.md) is the surface: the connections, why
nothing is downloaded on your behalf, the two kinds, why the revision is pinned,
and where weights land.

The `http` driver refuses endpoint hosts under the policy described in
[`docs/content/security.md`](../../security.md) and
[Which hosts an endpoint may be](../../inference.md#which-hosts-an-endpoint-may-be).

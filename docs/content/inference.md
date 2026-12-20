# Inference connections

Create a workspace **connection** to run model-assisted labeling with a local model or an HTTP
endpoint. The connection identifies a model and its revision. Fetch local weights explicitly
when you are ready to use them.

The annotation editor can also offer [browser inference](architecture/frontend/browser-inference.md)
when its host supplies a browser runtime.

Two kinds exist today:

- **`local`** - weights this machine runs. It carries a `device` and a `precision`, and it is
  born **not set up**, because the weights are not here yet - or **ready**, set up offline, when
  the shared cache already holds its pinned snapshot complete. Fetching is an explicit action,
  with the size shown before you agree to it.
- **`http`** - an endpoint that answers this project's own inference contract (below). It carries
  an `endpoint_url` and, when the endpoint wants a credential, the **name** of the environment
  variable holding it - see [Authenticating to an endpoint](#authenticating-to-an-endpoint). It
  is born **ready** because there is nothing to set up on this machine, and it declares what it
  answers once its endpoint has been asked - see [Asking an endpoint what it
  answers](#asking-an-endpoint-what-it-answers).

The model reference is a pair - an id and a **pinned revision**, both required. A moving pointer
is not a provenance: "which model produced this label" is unanswerable if the answer names
something that means something different next month. The well-known moving pointers - `main`,
`master`, `HEAD` and `latest`, in any case - are refused as `INFERENCE_CONNECTION_INVALID` when a
revision is written. Any other branch name cannot be told apart from a tag without asking the
model's source, so it is not refused. A row stored before the check still loads.

A `local` connection requires `device` and `precision`, and an `http` one requires `endpoint_url`.
Each kind refuses the other kind's fields. Whether a valid device such as `cuda` is present on this machine is not checked when the
connection is written: that is a fact about the machine when the model runs. At that moment a
device the connection names and the machine lacks is **refused** as `INFERENCE_DEVICE_UNAVAILABLE`,
before anything downloads or loads; nothing falls back to the CPU on your behalf.

```python
from visionset.kernel.domain import ConnectionType
from visionset.kernel.services import InferenceConnectionService, WorkspaceService

with WorkspaceService.open("./road-signs") as workspace:
    connections = InferenceConnectionService(workspace)

    connections.create(
        "local-detector",
        connection_type=ConnectionType.LOCAL,
        model_id="some/model",
        model_revision="abc123",
        device="cuda",
        precision="fp16",  # fp16 needs a cuda device; cpu and mps connections are fp32
    )
    for one in connections.list():
        print(one.name, one.connection_type.value, one.setup_state.value)
```

**In the browser:** the **Models** entry in the rail. See *The Models page* below.

**Over HTTP:** `GET`/`POST /inference/connections`,
`GET`/`PATCH`/`DELETE /inference/connections/{connection_id}`, and
`POST /inference/connections/{connection_id}/download`. `PATCH` edits in place and leaves out what
you omit; `DELETE` needs no confirmation, for the reason below; `download` answers `202` and points
at a background job.

## Each kind carries its own parameters, and only its own

A local connection needs a device and a precision; an HTTP one needs an endpoint and may name a
`credential_env`. Both halves of that rule are enforced: a local connection may not carry an
`endpoint_url` or a `credential_env` either. A row holding both would leave a later reader - and
a later adapter - with no way to tell which field to believe.

The kind itself cannot be changed after creation. Switching `local` to `http` would empty every
parameter the row carries and keep only its name, which is a new connection wearing an old id.

## Where the weights come from

A connection also records its `origin` - who published the weights, which is a different
question from where the model runs (the kind) and from which driver runs it (`provider_id`).
Three values exist today: `huggingface` for a hub checkpoint, curated or typed by hand;
`custom` for the user's own, an endpoint they stood up included; `robomous` for a model from
the Robomous registry. Omitted on creation, it is what the kind implies - `huggingface` for
`local`, `custom` for `http` - and a caller that knows better states it, on any surface. The vocabulary is
closed, like the kind's: a caller states it, so a client must be able to enumerate what it may
send, and a new origin arrives with a release. Like the kind, it is not editable afterwards,
because it is a fact about the weights and the weights are what a connection is. It is a label
the caller states, not verified provenance: nothing that admits, resolves or runs a model reads it. The Models page
marks each row by it (see [The Models page](#the-models-page)).

## Running a model here

Both auto-labeling modes - suggesting a shape from a click, and pre-labeling a job from its
batch's pinned schema (text-detect models only) - are always present. The runtime that executes a
model *on this machine* is part of the one `visionset` distribution:

```bash
pip install visionset          # or: uv tool install visionset
```

On a machine with a supported stack that brings torch, torchvision, transformers, accelerate and
huggingface_hub. Nothing installs at startup, no weights arrive with it, and nothing imports the
runtime until a local model is asked for. The `local-inference` extra older releases printed still
resolves (`pip install "visionset[local-inference]"`), as an empty alias that adds nothing.
MLflow is the one optional extra left. The decision is recorded in
[Local inference ships by default and is assessed before it runs](architecture/decisions/local-inference-ships-by-default-and-is-assessed-before-it-runs.md).

**Size.** On Linux x86_64 the PyPI torch wheel bundles CUDA: about a 3 GB download and 5.5 GB
installed, measured. A Windows install gets PyPI's CPU-only torch (about 127 MB); a CUDA build
there needs the PyTorch package index, which a plain `pip install visionset` does not select, so
install torch and torchvision from that index first
([install](install.md#cuda-on-windows)). macOS on Apple Silicon runs on Metal (`mps`) with the
ordinary wheel, and the resolver may pick an older torch there than on Linux because of the macOS
wheel target. The Linux CUDA libraries are NVIDIA's own proprietary packages, installed by your
own `pip`; see [Licences of the CUDA libraries](install.md#licences-of-the-cuda-libraries).

**Which machines get it.** The runtime is published and installed on CPython on Linux (x86_64 and
aarch64), Windows (AMD64) and macOS on Apple Silicon (arm64). On macOS Intel (x86_64), Windows on
ARM and PyPy the install is the base product, and a local model is refused with a typed error
rather than failing mid-run. On musl-based Linux (Alpine), aarch64 Linux with glibc older than
2.28 and 32-bit Python on a 64-bit Windows the markers match but no torch wheel exists, so
`pip install visionset` itself fails; a marker cannot name those platforms. With uv, an override
that removes the runtime packages installs the base product
([install](install.md#running-a-model-on-this-machine)).
[The support matrix](support-matrix.md#local-inference-by-platform) lists each platform with
what was and was not verified.

### Checked before anything costs

Every local action - a suggestion, a pre-label launch, a weights download, a size query - asks
this machine's runtime first and refuses *before* a download, a model load or a job is enqueued.
A modern runtime is torch 2.10 or newer (2.14.x excluded) with transformers 5.17 or newer. The
checks run in two steps: the runtime tier first (`require()`), then the requested device
(`admit()`). A third, on the weights, refuses a revision that publishes no safetensors file. The
refusals, each with
structured details (platform, Python, package versions, available devices, model, task, reason
and alternatives), are:

| Code | What is wrong | What to do |
| --- | --- | --- |
| `LOCAL_INFERENCE_UNAVAILABLE` | A supported platform with no runtime installed | `pip install --upgrade visionset` |
| `UNSUPPORTED_PLATFORM` | No runtime is published for this OS, architecture or Python | Use a supported machine, an http connection, the in-browser model or label by hand |
| `UNSUPPORTED_RUNTIME_VERSION` | torch and transformers are not a supported pair | Reinstall VisionSet |
| `BROKEN_RUNTIME_DEPENDENCY` | A runtime package is missing, will not import or has an incompatible version | Reinstall VisionSet |
| `INFERENCE_SECURITY_RESTRICTED` | torch or transformers older than the security floor, or a model revision with no safetensors weights (`details.reason` is `safetensors_required`) | No local model runs on an old runtime: use another machine, an http connection or the browser model. For a revision without safetensors, choose another model or revision |
| `INFERENCE_DEVICE_UNAVAILABLE` | The connection names a device this machine lacks | Choose a device from `available_devices`, or run elsewhere |

**An older runtime is refused, on purpose.** macOS Intel can only reach torch 2.2.2. A stack of
torch 2.2.2 and transformers 4.57.6 was investigated: it resolves on Python 3.11 and 3.12 and runs
SAM 1 on the CPU, but `pip-audit` lists 24 torch and 9 transformers advisory entries against it,
including CVE-2025-32434 (`torch.load` runs code even with `weights_only=True`, fixed in torch 2.6)
and CVE-2026-24747 (a `weights_only` bypass, fixed in 2.10), safetensors-only loading does not make
the installed runtime safe, and it was never validated on Intel hardware. It is not shipped, and
any torch below 2.10 is refused as `INFERENCE_SECURITY_RESTRICTED`.

**The floors.** The runtime requires torch 2.10 or newer, excluding 2.14.x, and transformers 5.17
or newer (`pyproject.toml` also floors torchvision 0.25, huggingface-hub 1.5 and accelerate 1.1).
Each bound answers a published advisory:

| Bound | Advisory |
| --- | --- |
| torch 2.10 | CVE-2026-24747, a heap corruption in the `weights_only` unpickler; the same floor covers CVE-2025-32434 (fixed in 2.6) |
| torch not 2.14.x | GHSA-v32g-mr63-3j83, the same unpickler reads arbitrary text files; fixed in 2.15.0 |
| transformers 5.3 and 5.5 | CVE-2026-4372 (below 5.3) and CVE-2026-5241 (below 5.5), code execution through a model config |
| transformers 5.10 | CVE-2026-9856 (below 5.10), arbitrary file write through `save_pretrained` |
| transformers 5.17 | CVE-2026-80047, the first release carrying its fix |

accelerate has CVE-2026-69112, which has no fixed release; it is not reachable, because VisionSet
never calls `load_checkpoint_in_model`.

**Safetensors weights only.** transformers falls back to `torch.load` for a repository that
publishes only pickle-based weights, and the model id is whatever the connection names, so
VisionSet closes that path: a download excludes `*.bin`, `*.pt`, `*.pth`, `*.pkl`, `*.ckpt`,
`*.onnx` and the other non-safetensors formats listed in `src/visionset/inference/checkpoints.py`,
every load passes `use_safetensors=True`, and a revision whose listing has no `model.safetensors`
or `model.safetensors.index.json` is refused with `INFERENCE_SECURITY_RESTRICTED`
(`details.reason` `safetensors_required`) before anything is downloaded. No `torch.load` path
remains on a model load.

**Apple Silicon.** VisionSet sets `PYTORCH_ENABLE_MPS_FALLBACK=1` when it is imported, only if it
is unset. torch reads it once, at `import torch`. With it, an operator Metal has not implemented
runs on the CPU inside a run that stays on `mps`, and torch warns once per operator. Export
`PYTORCH_ENABLE_MPS_FALLBACK=0` before starting to make such an operator raise instead. Naming a
device the machine lacks is never answered with the CPU: it is refused as
`INFERENCE_DEVICE_UNAVAILABLE`. None of this is verified on Apple Silicon hardware.

**What the list tells you first.** `GET /inference/providers`, `visionset inference providers`
and the MCP tool `list_providers` report this machine's runtime profile - platform, Python,
package versions, tier and devices - and, per family and per curated model, whether a local run
is supported here and the reason when it is not, so a client can show a refusal before it asks. `--probe-devices` lists devices: [how](cli.md#device-discovery).

Everything else works whatever the runtime says: importing, labeling by hand, review, promotion,
release, export, http connections and the in-browser model. The server, CLI and MCP start and
import without loading the runtime (`tests/architecture/test_optional_runtime.py`).

The action stays **offered** on a machine that cannot run it, deliberately. Whether this
installation has a runtime is not a fact about your connection, and a control that quietly
vanished would leave the reason with nowhere to be shown.

Working inside the Docker dev stack instead? Its default api image carries the CPU runtime. Two
override files select the flavor explicitly:

```bash
docker compose -f docker/compose.yaml -f docker/compose.gpu.yaml up --build            # the host's NVIDIA GPU
docker compose -f docker/compose.yaml -f docker/compose.cpu-inference.yaml up --build  # the CPU, named explicitly
```

The first needs the NVIDIA Container Toolkit on the host; the second needs nothing beyond Docker.
No speed difference between them is measured here. Each file's header says the rest, including
what its host needs. Both share the stack's `workspace-data/` and its `hf-cache` volume, so switching
between them - or back to the plain file - keeps projects, connections and downloaded weights; only
the api image changes, and `--build` is not optional on any of those switches. That stack is for
development and changes nothing about the wheel above.

Weights downloaded in the stack land in the api's standard Hugging Face cache, `HF_HOME` at
`/home/visionset/.cache/huggingface`, which is the `hf-cache` volume rather than `workspace-data/`.
`hub/` and VisionSet's `visionset-meta/` share that one volume, the background-job workers the api
starts inherit it, and it outlives `down`, restarts and rebuilds; `down -v` deletes it, and the
weights are fetched again at the next set-up. To use a host directory instead - your own Hugging
Face cache, say, so the stack and a native install share one copy - name it before `up`:

```bash
printf 'VISIONSET_HF_CACHE=%s\n' "$HOME/.cache/huggingface" >> docker/.env
```

That directory must be writable by the stack's `VISIONSET_UID`; the api warns at start when it is
not. Neither the images nor the workspace ever contain weights or a token.

Every service in that stack runs as the account that started it rather than as root, so what it
writes is owned by you. Device access is unaffected by that on an ordinary single-GPU host, because the
container toolkit exposes the NVIDIA devices to any user in the container. Where a host restricts
them further - MIG, or a distribution that tightens `/dev/nvidia-caps` - `nvidia-smi` inside the
container is what says so, and a `group_add:` for the owning group on the `api` service in
`docker/compose.gpu.yaml` is the answer.

`HF_TOKEN` is forwarded from whoever runs `docker compose`, so fetching weights that have to be
asked for (below) works the same way inside the stack as outside it - export it in the shell you
bring the stack up in. It is empty when you have none, which is what every ungated model already
expects.

## Knowing what a download costs, before agreeing to it

A decision you cannot see the price of is not a decision, so the size is readable on its own,
ahead of anything being fetched:

```bash
visionset inference size facebook/sam2.1-hiera-base-plus --revision b7320756a133
```

It prints the byte count on stdout and the file count on stderr, and `--json` gives the document
the API answers with. Over HTTP it is
`GET /inference/download-size?model_id=…&model_revision=…`.

This reads the publishing hub's **file listing** - names and byte counts - and downloads nothing.
It takes a model and a revision rather than a connection, because the moment the number is wanted
is usually the moment before a connection exists; the same call answers for a connection that
already has one.

**Only the files that are fetched are counted.** A download takes the safetensors weights and the
configuration, and skips every other weight format (`*.bin`, `*.pt`, `*.onnx` and the rest of
`NOT_FETCHED` in `src/visionset/inference/checkpoints.py`). A repository that publishes the same
tensors as both a pickle checkpoint and safetensors costs the safetensors file only, and the size
shown is what lands on your disk. A revision the listing cannot fully size is refused rather than
estimated, and a revision with no safetensors weights is refused before any size is quoted.

**What is already here is not a download.** The answer also says how much of that revision the
shared Hugging Face cache on this machine already holds (`cached_bytes`, read from the disk on
every call) and what a download would actually transfer (`needed_bytes`, the total less the cached
bytes). A revision another workspace or application already fetched answers `needed_bytes: 0`, and
the browser then says setting it up downloads nothing rather than showing the model's full size.
Where the library's own cached listing of that commit (`trees/<commit>.json`, written by every
snapshot download) sizes every file, the size is read from it with no network at all.

It needs the inference runtime, because the size is read with the same client that would do
the fetching. On a machine that cannot have one you get the runtime's typed refusal, before any request
reaches the hub.

## Fetching weights

Nothing arrives on your behalf: not at install, not at startup, not on the way to anything else.
Weights arrive when you ask for them, and asking is one action.

```bash
visionset inference download local-detector
```

Over HTTP it is `POST /inference/connections/{id}/download`, which answers `202` with a background
job and a `Location` header naming it - the same launch-and-poll contract an export uses. Poll
`GET /background-jobs/{id}` until `state` is `succeeded`, then re-read the connection: its
`setup_state` is now `ready`.

At a terminal there is no queue to hand the work to, so the command **blocks** and reports each
phase on stderr. Interrupting it is safe.

**Where they land.** In the standard Hugging Face Hub cache of the user running the server or the
CLI, resolved by the installed `huggingface_hub`: `HF_HUB_CACHE` if set, otherwise `$HF_HOME/hub`,
otherwise `$XDG_CACHE_HOME/huggingface/hub`, otherwise `~/.cache/huggingface/hub`. Nothing is
written inside a workspace. Workspaces, connections and other applications using that cache share
one copy of a pinned revision, so a second workspace pinned to it transfers nothing. A workspace
records the model and revision a connection pins, not the weights: on another machine, set the
connection up again there.

**What is fetched.** The model id and the **pinned revision** the connection carries, from the
original source. Never a branch name, and never a substitute: a pin that does not resolve is an
error, because quietly fetching something else would produce weights whose identity the row now
misdescribes.

**Which checkpoints the curated lists offer.** Repository ids and pinned revisions are the curated
lists in the drivers' `*_provider.py` modules under `src/visionset/inference/`. Licence and
access are what each Hugging Face model page declared when this was written; the licence field is
the publisher's declaration, not a legal review, and each model's own page is the authority.
**Admission** is VisionSet's own verdict on whether a checkpoint may be offered, derived from
evidence recorded separately for the code, the weights, the base model, the training data, the
runtime libraries, redistribution, provenance and integrity; see
[model admission](architecture/backend/model-admission.md). It decides what is offered, never
what may run: a connection to any of these keeps working whatever its verdict.

| Checkpoint | Hub repository | Pinned revision | Publisher | Licence declared | Access | Admission |
| --- | --- | --- | --- | --- | --- | --- |
| SlimSAM | `Zigeng/SlimSAM-uniform-77` | `79c09c1c` | A SAM derivative by other authors, under the first author's account; not Meta | apache-2.0 | Open | Admitted |
| SAM 2.1 tiny | `facebook/sam2.1-hiera-tiny` | `de431c40` | Meta | apache-2.0 | Open | Admitted |
| SAM 2.1 small | `facebook/sam2.1-hiera-small` | `ee5bba1d` | Meta | apache-2.0 | Open | Admitted |
| SAM 2.1 base-plus | `facebook/sam2.1-hiera-base-plus` | `b7320756` | Meta | apache-2.0 | Open | Admitted |
| SAM 2.1 large | `facebook/sam2.1-hiera-large` | `665f8e2a` | Meta | apache-2.0 | Open | Admitted |
| Grounding DINO tiny | `IDEA-Research/grounding-dino-tiny` | `a2bb814d` | IDEA-Research | apache-2.0 | Open | Admitted |
| Grounding DINO base | `IDEA-Research/grounding-dino-base` | `12bdfa31` | IDEA-Research | apache-2.0 | Open | Admitted |
| RF-DETR nano | `Roboflow/rf-detr-nano` | `9f201577` | Roboflow | apache-2.0 | Open | Admitted |
| RF-DETR small | `Roboflow/rf-detr-small` | `3bdc4650` | Roboflow | apache-2.0 | Open | Admitted |
| RF-DETR medium | `Roboflow/rf-detr-medium` | `1b5b6724` | Roboflow | apache-2.0 | Open | Admitted |
| RF-DETR large | `Roboflow/rf-detr-large` | `f62f7dd5` | Roboflow | apache-2.0 | Open | Admitted |
| RF-DETR-Seg nano | `Roboflow/rf-detr-seg-nano` | `472badbc` | Roboflow | apache-2.0 | Open | Admitted |
| RF-DETR-Seg small | `Roboflow/rf-detr-seg-small` | `f4dbd7b1` | Roboflow | apache-2.0 | Open | Admitted |
| RF-DETR-Seg medium | `Roboflow/rf-detr-seg-medium` | `f9bac6ed` | Roboflow | apache-2.0 | Open | Admitted |
| RF-DETR-Seg large | `Roboflow/rf-detr-seg-large` | `ae012d51` | Roboflow | apache-2.0 | Open | Admitted |
| RF-DETR-Seg xlarge | `Roboflow/rf-detr-seg-xlarge` | `f8279a8b` | Roboflow | apache-2.0 | Open | Admitted |
| RF-DETR-Seg 2xlarge | `Roboflow/rf-detr-seg-xxlarge` | `4a183fe0` | Roboflow | apache-2.0 | Open | Admitted |
| D-FINE small (COCO) | `ustc-community/dfine-small-coco` | `f79e65b5` | University of Science and Technology of China (`ustc-community`) | apache-2.0 | Open | Admitted |
| D-FINE medium (COCO) | `ustc-community/dfine-medium-coco` | `4ab9f5e4` | University of Science and Technology of China (`ustc-community`) | apache-2.0 | Open | Admitted |
| D-FINE large (COCO) | `ustc-community/dfine-large-coco` | `aa8f8211` | University of Science and Technology of China (`ustc-community`) | apache-2.0 | Open | Admitted |
| D-FINE xlarge (COCO) | `ustc-community/dfine-xlarge-coco` | `ea4f6be7` | University of Science and Technology of China (`ustc-community`) | apache-2.0 | Open | Admitted |
| SigLIP 2 base | `google/siglip2-base-patch16-224` | `75de2d55` | Google | apache-2.0 | Open | Admitted |
| OWLv2 base | `google/owlv2-base-patch16-ensemble` | `cfd3195b` | Google | apache-2.0 | Open | Admitted |
| OWL-ViT base | `google/owlvit-base-patch32` | `cbc355fb` | Google | apache-2.0 | Open | Admitted |
| UperNet ConvNeXt tiny | `openmmlab/upernet-convnext-tiny` | `876ffc56` | OpenMMLab's Hub organisation; card and conversion by the Hugging Face team | mit | Open | Admitted |
| UperNet ConvNeXt base | `openmmlab/upernet-convnext-base` | `13a9c410` | OpenMMLab's Hub organisation; card and conversion by the Hugging Face team | mit | Open | Admitted |
| RTMPose-m (COCO, 256 x 192) | `robomous/rtmpose-m-coco-256x192`, not on the Hub: an ONNX file fetched from `models.robomous.ai` | `1a921cb4` | OpenMMLab (`mmpose`); ONNX conversion by this project | apache-2.0 | Open | Admitted |
| TIPSv2 B/14 DPT (depth) | `google/tipsv2-b14-dpt` | `da81b552` | Google | apache-2.0 | Open | Admitted |
| SAM 3 | `facebook/sam3` | `3c879f39` | Meta | `other` (the SAM License, per the access note) | Gated: request access, then set `HF_TOKEN` | Denied: weights licence |

Revisions are shortened to eight characters; the connection carries the full commit hash. A
licence on the hub covers the weights; the adapter that runs them is VisionSet's own. The
admission column is not yet shown in the connection form, which lists every entry above. A
connection states the verdict for its exact weights in words - **Admitted**, **Pending review**,
**Not admitted** or **Unreviewed**, with the reason - on the Models page (a quiet badge on the row
for anything short of admitted, the sentence in the model's sheet) and on the model card of the
editor's model list. Weights the catalog does not offer at that revision are unreviewed. The
verdict is stated, never enforced: a connection that exists keeps running.
Each is admitted on the licence its publisher declares for the weights: Meta for SAM 2.1,
IDEA-Research for Grounding DINO (its Hub organisation and the Apache-2.0 GitHub repository whose
release assets the checkpoints were converted from), Roboflow for RF-DETR (its Hub organisation,
and the README of its Apache-2.0 repository naming Nano, Small, Medium and Large as the
Apache-2.0 detection sizes and every RF-DETR-Seg size, Nano through 2XLarge, as Apache-2.0),
the D-FINE authors for D-FINE (the `ustc-community` model cards, and the upstream maintainers'
statement that the COCO-only `*_coco.pth` checkpoints are Apache-2.0 and the Objects365-derived
ones are not cleared), Google for SigLIP 2 (its Hub organisation, linked from the SigLIP 2 README of its Apache-2.0
`big_vision` repository), Google for OWLv2 and OWL-ViT (its Hub organisation, and the OWL-ViT
README of its Apache-2.0 `scenic` repository, which licenses the checkpoints Apache 2.0), the
`openmmlab` Hub organisation for UperNet ConvNeXt (MIT, converted from the model zoo of the
Apache-2.0 `mmsegmentation` repository), OpenMMLab for RTMPose (the Apache-2.0 `mmpose`
repository, whose model zoo publishes the checkpoint this project converted), and SlimSAM's first author for SlimSAM. The
CC BY-NC 4.0 of Hiera's model-zoo weights is the licence of those other checkpoints, not of these.
Their lineage includes data published for research or academic use only - ImageNet, Objects365,
Flickr30k, SA-1B and the ADE20K images, whose terms say nothing about trained models, and AI
Challenger, whose terms could not be read at all; that is recorded as a caveat beside each
verdict, not as a block. The rule, the caveats and the sources are in
[model admission](architecture/backend/model-admission.md).

**A failure changes nothing.** The connection is marked ready as the last step, after every file is
present - so a download that dies partway leaves it exactly as it was, at `not_set_up`, with the
error on the job. There is no half-ready state to recover from because there is no moment at which
one could be written. Ask again: the next attempt resumes or restarts the transfer, and each file that
arrives is checked against the size the hub published for it before it is put in place. A transfer
that died leaves only an `.incomplete` blob and no digest record, so nothing reads it as a model;
a snapshot cut short after the fact is reported by **Check files are undamaged** and repaired by an
explicit download with repair (see [Repairing damaged files](#repairing-damaged-files)). Whichever the
library does with the partial file, the retry ends in a snapshot that passes the integrity check. Both paths are tested against a fake hub (`tests/inference/test_interrupted_weights_download.py`);
no test interrupts a transfer from the real hub.

**Cancelling a download.** Cancellation is observed once, before the first byte is fetched: a job
cancelled while still queued fetches nothing and leaves the connection `not_set_up`. Once the
transfer has started it is a single library call this process cannot subdivide, so a cancel request is not
observed during the transfer (`tests/jobs/test_weights_job.py`). A known limitation.

**Fetching needs the network; setting up from a complete cache does not.** **Download weights**
is the only step that reaches the Hugging Face Hub, with no mirror, and it reaches it only for what
the shared cache lacks. A snapshot the cache already holds completely sets a connection up with no
transfer, and with `HF_HUB_OFFLINE=1` in the server's environment as well, provided the evidence on
this disk shows it is complete: the library's cached listing of that commit, or the digests
VisionSet recorded when it was downloaded. The job's progress then reads *nothing to transfer*.

Offline, or when the hub cannot be reached, a set-up the local evidence cannot complete is refused
before anything runs and the connection stays as it was:

| What the cache holds | Code | What to do |
| --- | --- | --- |
| Part of the snapshot, or none of it | `WEIGHTS_INCOMPLETE` (409), naming the missing files | Run the download where the hub can be reached, or fill the cache with `hf download <model> --revision <commit>` |
| Files that nothing on this machine lists | `WEIGHTS_UNVERIFIABLE` (409) | The same: a download with the hub reachable writes the listing |

A connection is never recorded ready over a snapshot that evidence shows partial, online or off.
Detecting, suggesting and pre-labelling load from the Hub cache only, as described below
(`tests/inference/test_availability.py`).

**Some models have to be asked for first.** A publisher can put its weights behind an access gate,
where the files are served only to accounts that have been granted them. `facebook/sam3` is one:
its weights are under Meta's SAM License and access is granted by request. Two steps, once per
machine rather than once per connection - ask for access on the model's own page, then put a token
from that account in the environment the server or the CLI runs in:

```bash
export HF_TOKEN=hf_…
```

The token is read by the hub client itself, so there is nothing to configure in a workspace and
nothing stored in one. A download attempted without it fails with a sentence naming both halves of
the remedy rather than an HTTP status. Reading a model's **size** needs no token and no access:
that is what lets the connection form tell you what a download costs before you decide whether to
go and ask for it.

The gate is on fetching, never on running. Once the files are in the Hub cache, the model loads
and answers clicks with no token present at all.

**Asking again checks rather than repeats.** `download_weights` stays available once a connection
is `ready`, where the same call re-checks that the snapshot is still complete and fetches only what
is missing - the browser labels it **Check for missing files** in the model's sheet. That is worth
doing on a machine where a disk filled or a cache was pruned. An `http` connection is refused with
`INFERENCE_CONNECTION_NOT_DOWNLOADABLE` in any state, for the other reason: its model runs
elsewhere, so it has no weights of its own.

### Is it usable now: the shared cache status

`setup_state` records that a workspace set a connection up. Whether its weights are usable *now*
is a different question, because the cache belongs to the user and other workspaces and
applications fill, prune and damage it. Every read of a local connection (REST, `visionset
inference show|list --json`, MCP, the browser) and of a curated entry in `GET /inference/providers`
carries `weights_cache`, read offline and never stored:

| `status` | Means | Remedy |
| --- | --- | --- |
| `available` | Every file the revision lists is present and no damage verdict stands | None; a new connection is born ready from it |
| `unverified` | Files are present, but nothing on this machine lists every file of the revision | Set up where the hub can be reached |
| `incomplete` | Some listed files are missing (`files_missing` of `files_expected`) | Set up again: fetches only what is missing |
| `missing` | Nothing of this revision is in the cache | Set up again |
| `damaged` | An integrity check found files that do not match (`files_damaged`) | Download with repair |

It also says how many bytes of the revision are present (`bytes_cached`) and, where the local
listing states it, the revision's size (`bytes_total`); a curated entry adds `bytes_needed`, still
to fetch (`null` if unknown). It is `null` for an `http` connection, and where the
server cannot look: no local runtime, or a driver that does not report its cache.
The CLI shows it in `SETUP`, and in `inference providers`' `CACHE` column.

**Creating a local connection reads it first:** at `available`, pinned to a commit, it is set up
offline and returned `ready`; otherwise it stays `not_set_up`.

**A ready connection whose cache was evicted, emptied or changed says so, and recovers through
explicit set-up.** Its `setup_state` stays `ready` - a connection is not edited behind its owner's
back, and its model id and revision never change - while `weights_cache` says what is wrong. The
browser shows **Needs setup** instead of **Ready**, does not offer it to the suggest tool or Detect
all, and puts **Set up again** (or **Repair damaged files**) in its sheet. Nothing is downloaded until
somebody presses it. A load attempted anyway cannot trigger a network fetch either: SAM and
Grounding DINO load from the Hub cache only (`local_files_only`), so it fails as
`INFERENCE_CONNECTION_NOT_SET_UP`, naming the connection and its `download_weights` action, instead
of the library's own "check your internet connection" text
(`tests/inference/test_offline_weights_cache.py`). Annotation provenance is untouched throughout:
labels already carry the model id and revision they were made with.

### Populating the cache, and the old per-workspace cache

The cache is the library's own, so anything that fills it for the same repository and commit
counts. Pre-fetching on a machine with network access is the ordinary `huggingface_hub` command
run as the same user, with the same cache variables, at the connection's pinned revision:

```bash
hf download facebook/sam2.1-hiera-tiny --revision de431c4043854a71d8101e17995dfe596bf101a5
```

A connection created afterwards at that revision, in any workspace, is born ready from that copy.
**Download weights** fetches nothing already there, and with `HF_HUB_OFFLINE=1` it sets up from a
complete, listed snapshot alone.

Earlier pre-release builds kept weights in each workspace under `models/`. VisionSet no longer
reads, migrates or deletes that directory. It holds nothing a workspace needs - backups already
leave it out - so once the connections that used it are set up again, you can remove it yourself.
Remove only that directory, never the workspace's other contents:

```bash
rm -rf /path/to/workspace/models
```

The shared Hugging Face cache is yours and other
workspaces and applications read it; VisionSet never prunes it, and it needs no cleanup for
VisionSet's sake.

## Two checks, and what each one proves

They are different questions about the same files, and the labels are written so that neither
claims the other's answer.

| | What it proves | How it works | What it costs |
| --- | --- | --- | --- |
| **Check for missing files** (`download_weights` at `ready`) | Nothing is **missing** | Consults the download index and fetches anything absent | Seconds; it opens no file |
| **Check files are undamaged** (`check_integrity`) | Nothing is **damaged** | Reads every file in full and compares its digest against the one the hub published, as recorded at download | Minutes for a large model; it reads every byte |

The first cannot see the second's failure, and that is a property of the cache rather than an
oversight: a file already there under this revision is *returned without being read*, so a copy that
was truncated by a filesystem error, rotted on a failing disk, or edited in place passes the
completeness check for ever. It surfaces much later, inside a model load, in a sentence about
tensors, on a connection the row still calls **Ready**.

```bash
visionset inference check-integrity local-detector
```

Over HTTP it is `POST /inference/connections/{id}/check-integrity`, which answers `202` with a
background job whose `processed` and `total` count files. Legal only for a **local** connection that
is already `ready`: an `http` connection has no files here and one whose weights never arrived has
none to read, and both are `INFERENCE_CONNECTION_NOT_CHECKABLE`.

**A check is read-only.** The cache is the user's and is shared with other workspaces and other
applications, so a check never deletes, moves or rewrites anything in it. It ends in one of four
distinct answers:

| Outcome | Code | What changes | Remedy |
| --- | --- | --- | --- |
| Intact | - (the job succeeds) | Nothing; a standing damage verdict for that snapshot is cleared | - |
| Damaged: a present file does not match, or will not read | `WEIGHTS_DAMAGED` | The verdict is recorded beside the cache, the connection goes back to `not_set_up`, and no workspace loads that snapshot while the verdict stands | Download with repair |
| Incomplete: files are missing, nothing present is damaged | `WEIGHTS_INCOMPLETE` | The connection goes back to `not_set_up` | A plain **Download weights** |
| Unverifiable: no digests were recorded and the hub cannot be read | `WEIGHTS_UNVERIFIABLE` | Nothing | Check again where the hub can be reached, or download again so the digests are recorded |

**Why damage is recorded rather than left to the next download.** A cache hit is returned unread,
so a plain download over the damaged bytes would hand them straight back and call the connection
ready. While a damage verdict stands, a plain download re-reads the recorded files after the
transfer and refuses with `WEIGHTS_DAMAGED` unless they now match - so a snapshot repaired elsewhere,
by another workspace or another application, is accepted and the verdict cleared. The verdict is
written before the connection is stood down, so a crash between the two leaves a `ready` row over a
snapshot every load already refuses.

**Every workspace sees the verdict.** It lives in `visionset-meta/` beside the cache, keyed by the
cache, the repository and the pinned revision, so a `ready` connection in another workspace pinned
to the same snapshot is refused with `WEIGHTS_DAMAGED` when it next loads, rather than served from
damaged files. A process that already holds the model loaded drops it: the one that ran the check at
once, any other on its next request.

### Repairing damaged files

Repair is a separate, explicit request, because it is the only operation that replaces files already
in the shared cache:

```bash
visionset inference download local-detector --repair
```

Over HTTP it is `POST /inference/connections/{id}/download?repair=true`; the MCP tool
`download_connection_weights` takes `repair: true`. It is off by default everywhere. A repair:

1. fetches anything missing, as a plain download does;
2. reads every file against its published digest - the recorded one, or the hub's listing when none
   was recorded;
3. re-fetches exactly the files that fail, for that repository and revision only, through
   `huggingface_hub.hf_hub_download(..., force_download=True)`. The library writes each one to a
   temporary file under its own lock and moves it over the cached blob; nothing is deleted by hand,
   and no other repository, revision or valid file is touched;
4. reads the re-fetched files again, and only then clears the verdict and records the connection
   ready.

It costs a check plus the re-fetched bytes, and it needs the network. If a re-fetched file still does
not match, the job fails with `WEIGHTS_DAMAGED`, the verdict stands and the connection stays
`not_set_up`. With no digests to verify against it fails with `WEIGHTS_UNVERIFIABLE` and fetches
nothing. A repair request never joins a plain download already queued, which would not repair. Once
it succeeds the connection loads again; nothing else needs to be set.

A cache that copies files instead of linking them (a file system without symlinks) can keep a stale
copy in the snapshot after the blob is replaced. The post-repair read catches that and the repair
fails rather than reporting success.

Deleting a connection, a project or a whole workspace never removes shared weights or the
`visionset-meta/` records (`tests/inference/test_snapshot_guard.py`). Removing cached models is
done with the Hugging Face tools, for example `hf cache delete`.

**A curated model's digests ship with VisionSet.** Each curated checkpoint has an artifact manifest
that pins every file it is loaded from by size and SHA-256. A download fetches exactly those files,
after checking that the hub lists them as the manifest does, and a check compares against the
manifest without the network or a record. The paragraphs below are about every other model.

**The expected digests are local.** A completed download records the per-file digests the hub
publishes for that commit in a `visionset-meta/` directory beside the Hub cache (outside every
workspace and every `models--*` folder), keyed by the cache, the repository and the commit, once,
and a check compares against
that record without the network. The record is a courtesy written after the files are in place: if
the hub's listing cannot be read at that moment, the download still ends ready and only a warning
is logged. A snapshot with no usable record - downloaded before records existed, left without one
that way, pinned to a revision that is not a whole commit hash, or whose record does not parse - is
checked against the hub's live listing instead; **Download weights** on a ready connection writes
the missing record.

The two states stay the only two throughout. A check that falls back to the hub and cannot reach
it - no network, a repository that moved - fails with `WEIGHTS_UNVERIFIABLE` and changes nothing:
there are no published digests to compare against, and that is an absence of evidence rather than a
verdict in either direction. A check with a usable record needs no network at all.

## Asking twice while one is running

**A second request joins the run already in flight.** Ask for a download while this connection has
one queued or running and the answer is that job - the same `202`, the same `Location`, the id of
the transfer already going - rather than a second transfer of the same gigabytes. A check behaves
the same way. So a double-click, a second tab and a retried request all end up watching one run,
which is what they wanted in the first place.

It removes the ordinary repetition rather than winning a race: two requests arriving at the same
instant can still both find nothing running and both queue. Closing that would mean the queue
claiming work at the moment it is asked for, which is a cost every kind of background job would
pay for this one screen's benefit.

**The browser withdraws the offer while either run is live.** All three controls over a
connection's files grey out and say what is happening - *Downloading…*, *Checking…*, *Reading every
file…* - because they act on one cache. The flag is read off the connection rather than remembered
by the tab that pressed the button, so a second tab and a colleague's browser withdraw it too.

**Nothing is refused, though.** What a connection declares in `allowed_actions` is a function of
its setup state and its kind, and no run of either sort changes either one: a download requested
while a check reads the same files is accepted and queued. That is deliberate. A refusal would have
to be built on a job row being live, and **only the HTTP surface makes one** - the CLI and the MCP
tools run the same two operations inline, because neither has a dispatcher to hand the work to. So
the rule would bind one caller in three while claiming an exclusivity none of them could rely on.
It would also strand a connection behind actions it refuses whenever a worker died holding a job -
the failure `sweep_orphans` exists to clear up rather than one to design around.

At a terminal, and through an MCP tool, each call blocks until it is done, so one shell or one
agent serialises itself.

**Over one snapshot, VisionSet's own operations serialise.** A download, a check and a repair take
a file lock in `visionset-meta/`, keyed by the cache, the repository and the pinned revision, from
any process - the server, a worker, a terminal, an agent, another workspace. The second one waits,
and says so in its progress, rather than reading files the first is replacing. Different snapshots
never wait for each other, and `huggingface_hub` still takes its own per-file locks for every
transfer. Other applications sharing the cache take only the library's locks: VisionSet does not
control them, and a check that races one of their downloads can report damage that was a write in
flight. Checking again settles it. On a file system that cannot lock, the operation runs unlocked and
logs a warning. Windows uses `msvcrt` byte-range locks and is untested.

## Which model a connection names is fixed once it is set up

A connection's model - `model_id` and `model_revision` together - can be changed only while
the connection has nothing committed to it: a `local` connection that is still `not_set_up`.
Until the weights arrive the reference is a plan, and a plan may change; the edit forgets what
kind of model the row thought it held and the driver recorded for it, because both were
answers about the previous reference. Once the weights are here the connection *is* those
weights - labels carry its id as provenance, the family and the driver were read out of that
model's config - and a different model is a new connection, not an edit to this one. An `http`
connection is born `ready`, so its model is fixed at creation.

The rule reaches you the way every gate on this page does. `update_model` appears in
`allowed_actions` exactly where the model may still change, the edit form offers the model
fields only while it does and otherwise shows the reference as a fact beside the fields you can
edit, and an edit that would move the reference anywhere else is refused with
`INFERENCE_CONNECTION_MODEL_FIXED` (409), naming the remedy. What you can always edit is the name,
the device and the precision - and, for an `http` connection, the endpoint and the credential
variable. Sending the same model reference back unchanged is not a move: the only client there
is sends the whole form on every edit, and a rename must not read as a retarget.

## Which device runs the model

A local connection names the device it runs on, and there are three to name.

| Device | What it is | Precision |
| --- | --- | --- |
| `cpu` | The processor. Every machine has one, and it is the default a new connection opens on | `fp32` |
| `cuda` | An NVIDIA GPU. A machine with more than one addresses the rest as `cuda:1`, `cuda:2` and so on | `fp16` or `fp32` |
| `mps` | Apple Silicon's GPU, on an M-series Mac. There is only ever one of it | `fp32` |

**On Apple Silicon nothing needs configuring beyond choosing the device.** The runtime is the one
everybody installs, the macOS (Apple Silicon) wheels it brings carry Metal support already,
and there is no second package index, no environment variable and no build flag. Create the
connection with `mps` and it runs on the GPU.

**A device this machine does not offer is refused**, as `INFERENCE_DEVICE_UNAVAILABLE`, before
anything downloads or loads. The same rule covers all three, so `mps` on a machine with no Metal
behaves exactly as `cuda` on a machine with no NVIDIA GPU. The refusal lists the devices the
machine does have (`available_devices`), and the remedy is to edit the connection to one of them.
Earlier releases ran on the CPU in full precision and logged a warning; that fallback is gone,
because a connection that quietly ran many times slower, at a different precision, produced
results that looked right and were not the configuration anyone chose. A workspace configured on a
workstation will therefore refuse on a laptop until its connection names a device the laptop has.

**A device that is there and full is a different answer.** The refusal above covers a device this
machine does not have; it cannot cover one that exists and does not have the memory for the model
you chose, which is what a large checkpoint on a small GPU runs into. That surfaces as
`INFERENCE_OUT_OF_MEMORY` at the moment of the run - the load is lazy, so the first prediction is
where you meet it - and the message names the device that filled up and the ways off it: a smaller
model from the curated list, the same connection moved to `cpu`, or whatever else is holding the
device released. On the CPU the middle remedy is left out, because there is nowhere further to go.

**A run on a GPU can also exhaust the machine's own memory rather than the card's**, because the
images are decoded and the tensors built on the host before anything moves to the device, and the
result is copied back the same way. The message says which of the two ran out, and the remedies
differ: a host shortage is answered by a smaller model or by freeing memory on the machine, and
moving that connection to `cpu` is named as the thing *not* to do, because it puts the weights in
the memory that just ran out. Exhausting the machine's memory outside the model - decoding a very
large image, say - is not this error at all, and arrives as an internal one.

**Half precision applies on CUDA only**, and the kernel says so rather than absorbing it: a `cpu`
or `mps` connection asking for `fp16` is refused at creation. On a CPU it was never the
conservative choice it looks like - `float16` arithmetic outside CUDA's autocast is slower than the
`float32` it was avoiding - and Metal has no float64 at all with a bfloat16 that varies between
releases, so full precision is the only format that behaves the same on every Mac. A setting the
adapters would drop is one the row would otherwise go on displaying as though it had an effect.

Where Metal has no implementation for an operator a model reaches for, that one operator runs on
the CPU and the rest of the forward pass stays on the GPU. Nothing has to be turned on for this;
the adapters ask for it themselves.

**Both fields are closed vocabularies.** `device` is `cpu`, `mps`, `cuda`, or `cuda:N` for the
second GPU on a machine that has one; `precision` is `fp16` or `fp32`, and `float16`, `half`,
`float32` and `full` are accepted as spellings of those two. Anything else is refused with a
sentence naming the members. What this closes is a gap rather than a freedom: `gpu` used to be
accepted and then resolved onto the CPU, so the connection described a run that never happened.
A device is in the vocabulary when the adapters can honour it, which is why `mps` is in it and
`gpu` and `auto` are not.

**There is no fallback.** Asking for a device the machine does not offer is refused as
`INFERENCE_DEVICE_UNAVAILABLE`, so a connection that runs and says `cuda` means a GPU ran. An
ordinal past the last GPU (`cuda:3` on a two-GPU machine) is a device the machine does not offer,
and is refused the same way, naming the devices it does have. Running out of memory is the
documented resource error, above. The refusal is tested against a stub torch; see
[Tested and not tested](#tested-and-not-tested).

## Which driver serves the model

Running a model is a **driver's** job - an adapter that declares the model families it serves,
found through an entry-point group so that one somebody `pip`-installed counts. A connection
records which driver serves it, in `provider_id`, and the record is an answer somebody gave
rather than one worked out: a connection created from an offered catalog entry records the
driver that offered it, and a download that had to resolve one records the driver it actually
used - an observation, not a guess.

**The family stays read from the downloaded config, and both facts are kept because they answer
different questions.** The family says what kind of model this is: it is what catches a
connection pointed at the wrong kind of model, and what tells a driver serving several families
which one it is running. The provider says *who runs it*, which is knowable before anything is
downloaded - and working the driver out from the family cannot be, for a connection whose
weights are not here: choosing a driver needs the family, the family needs the config, and the
config only arrives with the weights the unchosen driver was supposed to fetch. Recording the
driver breaks that circle, and it is what lets the download ask the recorded driver's own
weights source to price and fetch - so a driver whose weights come from somewhere other than
the hub is actually asked.

**A recorded driver that is not installed here is refused by name**, never quietly replaced by
whoever else serves the same family - that would run the connection through a driver nobody
chose. The row says who should run it and this installation does not have them; the refusal
lists what is installed, and the remedy is to install the distribution that provides the named
driver or to point the connection at a model one of these serves. In a listing, one row naming
a driver nobody has costs that row its late family read and nothing else - the page it is on
still renders.

**A recorded driver that does not serve what the config declares is refused too**, which is why
recording one does not make reading the config unnecessary: the declaration on disk is still
the check that catches a connection pointed at the wrong kind of model.

**A connection recording none resolves by family**, exactly as every connection did before
there was anywhere to record one, and its download comes from the hub as it always has. The
first download that succeeds writes onto such a row the driver it used, so a connection created
before this existed acquires its answer the first time its weights arrive. `None` is
legitimate and stays legitimate: a hand-typed model nothing in the catalog offers records
nothing, and is served by whichever installed driver declares its family.

**An `http` connection records the driver that asked its endpoint** - `http`, the built-in
driver that speaks the contract below - and resolves by that and by the capability the endpoint
declared; there is no config on this machine to read.

## What a connection can be asked for

A connection row says where a model runs and whether its weights are here. Neither answers the
question a caller has to settle *before* asking: does this model take the kind of prompt I am
about to send? So a connection also declares what it can be asked for.

```json
{ "setup_state": "ready", "capabilities": ["point_suggest"], "produces": ["bbox", "polygon"], … }
```

`produces` beside it names the shapes the model answers in — the geometries a pre-label run
against this connection can write — sorted, and empty exactly when `capabilities` is: a
connection nobody has read promises no shape. It is the same declaration the batch-scoped
pre-label plan reports, before any batch narrows it to what one schema can take.

Every surface reads a connection through one projection, so an older `ready` connection shows the
same capabilities on REST, the CLI and MCP
([the backfill](architecture/backend/inference.md#the-family-is-recorded-not-only-resolved)).

| Capability | Means | Consumed by |
| --- | --- | --- |
| `point_suggest` | Give me the thing under these points | [suggesting a shape from a click](#suggesting-a-shape-from-a-click), below |
| `text_detect` | Find everything these words name | [pre-labeling a job](batches.md#pre-labeling) |
| `class_list` | Find these, out of the classes the model was trained on | [pre-labeling a job](batches.md#pre-labeling), [proposals](batches.md#proposing-before-writing) |
| `unprompted` | Answer about the whole image, asked nothing | [pre-labeling a job](batches.md#pre-labeling), [proposals](batches.md#proposing-before-writing) |
| `box_suggest` | Give me the thing inside each of these boxes | [outlining what a detector finds](#outlining-what-a-detector-finds), below |
| `text_recognize` | Read the text, each piece as a region and its string | [model admission](architecture/backend/model-admission.md#text-recognition-candidates) |
| `visual_prompt` | Find more like these examples | [visual prompts](visual-prompts.md) |

**The vocabulary is closed and the set of models answering to it is not.** These seven are the
whole of what a connection can declare, and each exists because a surface consumes it. Which
*model families* answer to them belongs to this installation rather than to this release: a
driver declares the families it serves, what each may be asked for and the shapes it answers in,
and drivers are found
through an entry-point group, so one installed may add families. What this distribution ships serves the SAM (SlimSAM), SAM 2 and SAM 3 families for
`point_suggest` (SAM and SAM 2 also for `box_suggest`, answered only as a polygon), the Grounding
DINO families for `text_detect`, and RF-DETR (`rf_detr` for
boxes, `rf_detr.RfDetrForInstanceSegmentation` for masks) and D-FINE (`d_fine`, boxes) for
`class_list`, SigLIP 2
(`siglip`) for `text_detect` answered as whole-image tags, and OWLv2 and OWL-ViT (`owlv2`,
`owlvit`) for `text_detect` answered in boxes, and UperNet
(`upernet.UperNetForSemanticSegmentation`) for `class_list` answered as `semantic` masks, and
RTMPose (`rtmpose`) for `box_suggest` answered as `keypoints` for `pose`, which only the
[detector-and-pose pipeline](#estimating-joints-for-what-a-detector-finds) asks.

The task each admitted checkpoint answers, and what no model answers in 0.2.0, are listed in the
[support matrix](support-matrix.md#not-supported-in-020).

**A declared family is not a verified model.** A family name says which adapter reads a model's
config and which prompts it may be asked. It does not say that a particular checkpoint produces
good labels, or that any checkpoint of these families has been run end to end in CI: the inference suites drive the
adapters with stand-in models and library-built tensors, download no weights and run no real
forward pass, and `facebook/sam3` also needs access requested from its
publisher. One released checkpoint of each family is run on demand, with the results in
[Real inference, on demand](#real-inference-on-demand). For verified devices see [Platforms and
runtimes](support-matrix.md#platforms-and-runtimes).

**RF-DETR detects a fixed list of classes and answers only in boxes.** The `rf-detr` driver runs
`RfDetrForObjectDetection` checkpoints. Their head knows the 80 COCO categories and nothing else,
so it is asked with the schema's class names (`class_list`), never with words or points. A
schema class matches a COCO category when the names are equal ignoring case, with `_` and `-`
read as spaces: `traffic_light` and `Traffic light` both ask for `traffic light`. There are no
synonyms and no plurals (`motorbike` and `cats` match nothing). Matching reads the name alone,
never what the class means: COCO's `mouse` is a computer mouse, `keyboard` a computer keyboard
and `orange` the fruit, so a schema class named for an animal or a colour gets those boxes. If two
schema classes normalise to the same category, every box of it goes to the one listed first. A
label lands under the class name as the schema spells it. Classes that match nothing are still listed in the plan's asked
classes, since the plan does not read the model's vocabulary, but never get a label. A
run where no class matches is refused with `UNSUPPORTED_PROMPT` on its first image; nothing
is written. Detections are not de-duplicated: the model is trained to give one box per object
and upstream applies no suppression. Two overlapping boxes of one class can
both arrive; a reviewer may drop one. The segmentation checkpoints are a family of their own,
below, and answer no boxes. Only the four Apache-2.0 detection sizes above are offered and
admitted. Atto, Femto, Pico, XL and 2XL are under the Roboflow Platform Model License and ship in
the `rfdetr[plus]` package, not as open Hub repositories. Another open RF-DETR detection repository,
such as `Roboflow/rf-detr-base` (an `RfDetrForObjectDetection` checkpoint whose card
declares Apache-2.0), can still be typed in as a connection under the rules for any model the
catalog does not list: it is shown as **Unreviewed**, nobody has read its licence, the
repository is fetched whole except pickle-format weights, with no pinned file list or published
digests to check it against, a
revision without safetensors weights is refused, and its config must declare a detection
checkpoint for the driver to run it.

**RF-DETR-Seg answers the same class list with one mask per instance.** The six
`RfDetrForInstanceSegmentation` checkpoints above declare the same `model_type`, `rf_detr`, as the
detectors; their family is `rf_detr.RfDetrForInstanceSegmentation`, read from the
`architectures` their config lists, so a connection to one is a segmenter before it is ever
loaded. It answers `segment` from a `class_list`, in `mask` only. Asking it for `detect`, for a
`polygon` or for a `bbox` is refused with `UNSUPPORTED_TASK` or `GEOMETRY_NOT_PRODUCED` before a
model is loaded, and a detection connection asked for `segment` or `mask` is refused the same way.
No polygon is traced from a mask, because tracing loses holes and pixels; a box, where one is
wanted, is the mask's enclosing box, which COCO export already writes as each mask's `bbox`.
Class matching is the detectors': the same 80 COCO categories, the same spelling rule, the same
`UNSUPPORTED_PROMPT` when nothing matches. Each mask is one instance, at the picture's own size in
the orientation the picture was measured in, run-length encoded as a VisionSet mask
annotation. Holes and separate pieces of one instance stay as the model drew them, and two
instances that overlap both keep the pixels they share: nothing is merged, flattened into a
class map or suppressed. Masks are cut where the upsampled mask logit is above 0, as the upstream
predictor does; one with no pixel is dropped. Candidates are the top query-and-category pairs, as
many as the model has queries, with unasked categories excluded before they are taken, so one
query can come back under two asked classes as two labels with one mask. They arrive highest
score first, and the score floor is inclusive. A proposed or pre-labeled mask is stored, released
and exported like any other mask - COCO writes it as RLE - and opens in the editor's mask tools.
This is instance segmentation only; no semantic or panoptic output is claimed. Not offered:
`Roboflow/rf-detr-seg-preview`, which the upstream package marks deprecated, and
`Roboflow/rf-detr-segmentation`, an unversioned repository whose files are the preview's,
byte for byte.

**D-FINE detects the same way, from the COCO-only checkpoints alone.** The `dfine` driver runs
`DFineForObjectDetection` checkpoints, family `d_fine`, and answers `detect` from a `class_list`
in `bbox` only; words, points, no prompt, another task or another shape are refused before a
model is loaded, exactly as for RF-DETR. Class matching, the masking of unasked classes before the
top candidates are taken, the per-axis scaling and the absence of suppression are RF-DETR's: the
processor (`RTDetrImageProcessor`) squashes every picture to 640 by 640 without keeping its
aspect, the model scores every query and class with a sigmoid, the top 300 pairs are kept and
each box is scaled back by the picture's own width and height. On real photographs the boxes
equal transformers' own `post_process_object_detection` to within 3.1e-5 px. One difference
matters to a schema: the published heads are the 80 COCO classes in 80 contiguous slots, with
no `N/A` slot, but six of them are spelled the older way - `motorbike`, `aeroplane`, `sofa`,
`pottedplant`, `diningtable` and `tvmonitor` where RF-DETR says `motorcycle`, `airplane`,
`couch`, `potted plant`, `dining table` and `tv`. Matching is by name, with no synonyms, so a
schema class `couch` gets no D-FINE box and `motorbike` does; `DiningTable` matches
`diningtable`, but `dining_table` does not. Offered and admitted: the four COCO-only checkpoints
in the table above. Not offered: every `ustc-community/dfine-*-obj365` and `*-obj2coco`
repository, whose Objects365 lineage the upstream maintainers say is not commercially cleared,
and `ustc-community/dfine-nano-coco`, which was published later with a different processor file
and has not been reviewed. Segmentation, pose and oriented boxes are not offered.

D-FINE does not run in the browser. An ONNX export of the small checkpoint was tried on
2026-12-06 with torch 2.15.0, transformers 5.26.0 and onnxruntime 1.29.0 (the browser pin):
the default `torch.onnx.export` (`dynamo=True`) fails, because the exported program holds an
`aten._is_all_true` node with no ONNX translation; the TorchScript exporter (`dynamo=False`,
opset 18) writes a 41.5 MB graph that onnxruntime on CPU runs within 2.4e-4 of PyTorch in the
logits and 1.4e-5 in the boxes, with the same top ten query-and-class pairs, at a fixed 640 by
640 input. `onnx-community/dfine_s_coco-ONNX` (`a3cf0314`) exists, converted for Transformers.js
from an earlier name of the small repository, with no licence in its card; it is not admitted.
Neither graph is wired to the browser runtime, has a browser manifest or has run in a browser:
browser execution of D-FINE is not implemented.

**SigLIP 2 tags whole images from the class names, zero shot.** The `siglip` driver runs
SigLIP 2 image-text dual encoders. It is asked with words (`text_detect`) for the `classify` task
and answers only in `classification_tag`: one tag per class it judges present, never a region.
Asking it for `detect` or `segment`, or for any other shape, is refused with `UNSUPPORTED_TASK`
or `GEOMETRY_NOT_PRODUCED`, and a class list, points or no prompt with `UNSUPPORTED_PROMPT`,
before a model is loaded. Each class name is read as the sentence `this is a photo of
{class}.`, lower-cased, with `_` and `-` read as spaces, and tokenized to exactly 64 tokens, as
SigLIP 2 was trained. Class names that read the same, differing only in case, `_`, `-` or
spacing (`traffic_light` and `traffic light`), would be one prompt, and no answer could say which
class it meant, so a pre-label run asks for none of them: each is left out of the plan as
`name_collision`, with `conflicts_with` naming the others, and a schema in which every
askable class collides is refused with `SCHEMA_HAS_NO_DETECTABLE_CLASS`. Rename them apart to tag
them. The template is the one Google's examples and the
`transformers` pipeline use, and it is the only one: on six COCO photographs it raised the right
class's score over the bare name on five (a bear 0.19 to 0.41, a stop sign 0.89 to 0.96, a bed
0.007 to 0.019) and left every wrong class below 0.002. **The score is not a probability.** Each
class is scored on its own, `sigmoid(exp(t) * cos(image, text) + b)` with the checkpoint's own `t`
and `b`, and that raw sigmoid is the tag's `confidence`. Nothing calibrates it for an arbitrary
class list, and the checkpoint's bias is conservative: right answers on real photographs scored
anywhere from 0.002 to 0.96, so a floor that suits a detector drops most of them. A request may
be multi-label - every class at or above the floor, the default - or single-label - at most one
tag, the top-scoring class, only if it reaches the floor, ties to the class listed first; every
pre-label launch and proposal takes it as `label_policy` (`--label-policy` on the command line).
The policy is a run argument and is not stored with the labels. Reviewing them in the editor
therefore has its own *Labels per image* choice, made at review time, starting at multi-label on
every job, and independent of the run's;
the review shows the same raw score, labelled as not a probability, and its low-score threshold
(0.50 by default) is a reading aid, not a calibrated cut — see
[the annotator](ui/annotator.md#reviewing-model-labels).
A run that only classifies and names no `minimum_confidence` applies `0.001` instead of the
detector default of `0.35`: on the same six photographs every right class scored between 0.0024
and 0.96 and no class that none of them shows above 3.9e-5; `0.001` sits below the lowest right answer
and above every absent class. It is a starting point for this checkpoint, not a calibration, and
recall is not measured. Only `google/siglip2-base-patch16-224` at 224 px is curated. Its `model_type`, `siglip`, is also SigLIP 1's and that of fine-tuned
`SiglipForImageClassification` heads, and SigLIP 2 declares no `architectures` to tell them
apart, so a connection to any of them reads as `siglip`; the load refuses one whose config names
an architecture other than `SiglipModel`, or whose tokenizer is not SigLIP 2's Gemma tokenizer,
with `INFERENCE_CONNECTION_NOT_RUNNABLE`.

**OWLv2 and OWL-ViT find what words name, in boxes.** The `owl` driver runs OWLv2
(`owlv2`) and OWL-ViT (`owlvit`) detectors, two families with their own post-processing. Each is
asked with words (`text_detect`) for `detect` and answers only in `bbox`; asking for `segment`,
`classify` or any other task, for another shape, or with a class list, points or no prompt is
refused before a model is loaded. Each class name is its own text query, read lower-cased with
`_` and `-` as spaces and no prompt template, and every box answers under the one query it
scores highest, so a label is always exactly one class asked for, never two run together. Names
that differ only in case are asked once, under the first spelling; two different names that
would read as the same text (`traffic_light` and `traffic light`) are refused with
`UNSUPPORTED_PROMPT` rather than merged, and so is a name longer than the 16 tokens OWL's text
encoder reads, start and end included, which is refused once the tokenizer is loaded and before
the weights are, never cut short. The score is the query's sigmoid, the floor is inclusive, and
overlapping boxes are suppressed across classes as for Grounding DINO. A name the picture does
not show scores low and gets no box. **Scores run lower than Grounding DINO's**: on COCO
photographs OWLv2's right answers scored 0.37 to 0.73 and OWL-ViT's 0.16 to 0.64, with a cup below
0.1, so the default floor of `0.35` drops many OWL-ViT boxes; lower it, as the runs below did with `0.2`. OWLv2 pads
the picture to a square at the bottom and right before resizing, so its boxes are scaled by the
longer side and clipped to the picture; OWL-ViT resizes without padding, so each axis scales by
its own side. Image-guided (one-shot) detection is not offered. `google/owlvit-large-patch14` is
Apache-2.0 but publishes only `pytorch_model.bin`, which safetensors-only loading refuses, so it
is not offered; typed in as a connection, its download is refused with
`INFERENCE_SECURITY_RESTRICTED`.

**UperNet ConvNeXt labels every pixel with one class: semantic segmentation.** The `upernet`
driver runs `UperNetForSemanticSegmentation` checkpoints, family
`upernet.UperNetForSemanticSegmentation`. The two curated ones were trained on ADE20K's 150 scene
categories (`wall`, `floor`, `person`, `television receiver`, ...). It is asked with the schema's
class names (`class_list`) for `semantic` and answers only in `mask`. Asking it for `segment`,
`detect` or `classify`, for a `polygon` or a `bbox`, or with words, points or no prompt is refused
with `UNSUPPORTED_TASK`, `GEOMETRY_NOT_PRODUCED` or `UNSUPPORTED_PROMPT` before a model is loaded.

- **Class mapping.** A category's names are its label and, where the label holds commas
  (`building, edifice`), each part. A schema class claims every category one of whose names equals
  it ignoring case, with `_` and `-` read as spaces: `television_receiver` asks for `television
  receiver`. There are no other synonyms and no plurals. One schema class can claim several
  categories, and their pixels become one mask. A category two schema classes would claim goes to
  the one listed first. A label lands under the class name as the schema spells it. A run where no
  class matches is refused with `UNSUPPORTED_PROMPT` once the model's labels are read. The curated
  checkpoints' labels are single names; none holds a comma.
- **Pixel ownership.** The argmax runs over all 150 categories, never only the asked ones. A pixel
  whose top category no schema class claims stays unlabeled. It is never handed to the next-best
  asked class, and no class is invented for it. ADE20K's head has no background category, so
  "unlabeled" here always means "a category the schema did not ask for". Masks never overlap, and
  each class gets at most one mask per picture. No instance is told apart, and no polygon or box is
  derived.
- **Resolution.** The model's logits are resized bilinearly to the picture's own height and width,
  in the orientation the picture was measured in, and the argmax is taken there. Labels are never
  upsampled. This is the `transformers` semantic post-processing, done in bands of rows. A
  4032 x 3024 picture took 0.5 s warm on a GPU at a peak of 882 MiB. The library's own
  post-processing asked for a 6.8 GiB allocation for the same picture and failed.
- **Confidence.** A mask's confidence is the mean, over its pixels, of the softmax probability of
  each pixel's top category. A mask under the floor is dropped, and its pixels stay unlabeled.
  Masks arrive in schema order.
- **Review and export.** A proposed or pre-labeled mask is stored, corrected, released and exported
  like any other mask. The provenance records task `semantic` and prompt `class_list`. `segmentation-png`
  writes the class map with ids 1 upward in schema order and 0 for background. An unlabeled pixel
  is written as 0, so it is indistinguishable from background, and the descriptor's `ignore` list
  is always empty: VisionSet has no ignore label to write. The editor and annotation update path do
  not enforce exclusive ownership. A corrected mask that overlaps another class's is kept as drawn.
  On export the lower id takes the contested pixels, and the descriptor counts them under
  `visionset.overlaps`.

Only the tiny and base sizes publish `model.safetensors`; `upernet-convnext-small` and `-large`
publish only `pytorch_model.bin` and are not offered. SegFormer and Mask2Former checkpoints are not
offered either; [model admission](architecture/backend/model-admission.md#semantic-segmentation-candidates)
says why, and its [Mask2Former review](architecture/backend/model-admission.md#mask2former-candidates)
covers the instance and panoptic variants too: no panoptic task is offered.
The [RF-DETR Keypoint Preview review](architecture/backend/model-admission.md#rf-detr-keypoint-preview-candidate)
records why that checkpoint offers no pose or person-box task either.

**Read from the model, never from its name.** The value comes from the `model_type` the
downloaded config declares - qualified by one of its declared `architectures` where an installed
driver serves a single head of that type, as RF-DETR-Seg and UperNet are - the same fact that decides which
adapter runs it, so a model that
runs and a model that declares are the same list. Matching on a model id would answer confidently
for every model this build has never heard of, and the wrongness would only surface as a refusal
deep in a request.

**Empty means nothing is known yet**, which happens four ways: the weights were never fetched, so
nothing has read a config; the config declared no model type; it declared one no installed driver
serves; or it is an `http` connection nobody has asked yet - see [Asking an endpoint what it
answers](#asking-an-endpoint-what-it-answers). Empty is not a refusal - the server still judges
every request on its own. It says only that no tool can rely on this connection.

**It is recorded when the weights arrive** - or, for an `http` connection, when its endpoint is
asked - because that is the first moment it is knowable without reaching a network. Editing a
connection to point at another model or revision, where that is still allowed, clears it again -
nothing has read the new one, and a stale answer reads exactly like a fresh one: see [Which
model a connection names is fixed once it is set
up](#which-model-a-connection-names-is-fixed-once-it-is-set-up). A connection created before this shipped acquires
its answer the first time something reads it, from files already on your disk.

## Asking an endpoint what it answers

A local connection's abilities are read out of its downloaded config. An `http` connection's
have to be **asked**: its model runs elsewhere, and this workspace never loads it. The
`test_endpoint` action does the asking - one request to the connection's `endpoint_url` - and
records what came back: what the endpoint declared becomes the row's `offers`, `capabilities`
and `produces`, and `provider_id` records the driver that asked (`http`, unless the row already named another).
Until then an `http` connection declares nothing - its row on the Models page carries no
ability badge and answers only the **All** chip - and is refused with
`INFERENCE_CONNECTION_NOT_SET_UP` naming `test_endpoint`.

Asking again re-asks and overwrites. Pointing the connection at a different endpoint forgets the
previous answer, on the same reasoning a moved model forgets its family: what the old endpoint
declared says nothing about the new one.

It is also the reachability test. An endpoint that cannot be reached, does not answer in time,
answers a status outside 2xx, or answers outside the contract is `INFERENCE_ENDPOINT_UNAVAILABLE` -
a 502, because the request was fine and this program is fine and the other end did not answer -
and the message names the endpoint and what happened. Nothing is recorded then.

Over HTTP it is `POST /inference/connections/{id}/test-endpoint`, answering `200` with the
connection. At a terminal, `visionset inference test-endpoint NAME_OR_ID`. Over MCP,
`test_inference_connection`. A local connection is refused by all three with
`INFERENCE_CONNECTION_NOT_TESTABLE`: there is no endpoint to ask.

## Serving a model over HTTP: the endpoint contract

`endpoint_url` is **one URL**, and the endpoint behind it answers two requests. Nothing is
appended to it; no trailing slash matters.

**`GET endpoint_url`** describes the endpoint:

```json
{ "model_ref": "acme/segmenter@3f2a9c…", "capability": "point_suggest" }
```

`capability` is one of `point_suggest`, `text_detect` - exactly one. An endpoint that answers more
than one question declares **offers** instead, each one task, the prompt it is asked with and the
shapes it answers in:

```json
{
  "model_ref": "acme/detector@3f2a9c…",
  "offers": [
    { "task": "detect", "prompt": "text_detect", "produces": ["bbox"] },
    { "task": "segment", "prompt": "text_detect", "produces": ["mask"] }
  ]
}
```

**Every offer of one endpoint shares one prompt, until clients read offers.** A connection still
publishes `capabilities` and `produces` beside its offers, and for one prompt those mean what they
always did; serve a second prompt from a second endpoint. Each `(task, prompt)` pair appears once,
and an offer names only what an answer can become here:

| Prompt | Offers an endpoint may declare |
| --- | --- |
| `point_suggest` | `detect` in `bbox`, `segment` in `polygon` |
| `text_detect` | `detect` in `bbox`, `segment` in `polygon` or `mask`, `obb` in `obb` |

An endpoint may send `capability` beside `offers` for older builds, as long as it is the offers'
prompt. Anything else - an unknown task, prompt or shape, `depth`, a pairing outside the table,
offers under two prompts, a duplicate pair, a `capability` the offers contradict - is refused as
`INFERENCE_ENDPOINT_UNAVAILABLE` naming what was wrong, and nothing is recorded. A single
`capability` is read as the offers it always meant: a `detect` offer in `bbox` and a `segment`
offer in `polygon`, under that prompt. `model_ref` says what the
endpoint is here, and it is checked non-blank and nothing more - it is the `model_ref` each POST
answer carries below, not this one, that stamps an annotation's provenance when a suggestion is
accepted.

**`POST endpoint_url`** predicts. The body is a JSON request and the answer is JSON:

```json
{
  "prompt": { "kind": "points", "positive": [[412.0, 230.5]], "negative": [] },
  "minimum_confidence": 0.0,
  "targets": [ { "asset_id": "…", "media_type": "image/png", "content": "<base64 image bytes>" } ]
}
```

A text prompt is `{ "kind": "text", "phrases": ["cat", "dog"] }`. The answer is
`{ "answers": [ … ] }` with **exactly one answer per target, matched by `asset_id`**:

- for `text_detect`, `{ "asset_id", "model_ref", "regions": [ { "label", "confidence", "geometry" } ] }`,
  where `geometry` is this project's own geometry JSON - `{"type": "bbox", "x", "y", "width", "height"}`
  for a box, or `{"type": "polygon", "points": [[x, y], …]}` for an outline; the built-in `http`
  driver declares both for `text_detect`. A region in another shape is dropped by a pre-label run
  and counted as `incompatible_geometry`; an endpoint that declared **offers** is held to them, and
  an answer in a shape its `text_detect` offers did not name is refused as
  `INFERENCE_ENDPOINT_UNAVAILABLE`;
- for `point_suggest`, `{ "asset_id", "model_ref", "segments": [ { "score", "mask" } ] }`, where
  `mask` is a **base64 PNG at the asset's own size** and any non-zero pixel is inside the mask.

An image nobody found anything on still answers, with an empty `regions` or `segments` - "found
nothing" and "was not looked at" are different facts. Anything outside this shape - a missing or
extra answer, a mask of the wrong size, a blank `model_ref` - is refused as
`INFERENCE_ENDPOINT_UNAVAILABLE` with the reason. A prompt kind the endpoint's declared capability
does not take is refused **before** any request is made, as `UNSUPPORTED_PROMPT`.

**`minimum_confidence` is enforced on this side too.** The endpoint may return whatever it likes;
a region or segment below the threshold is dropped from what this workspace records, whatever
the endpoint itself judged worth reporting.

**A redirect that leaves `http` or `https` is refused**, never followed - a scheme this driver
never promised to open is not one it will silently trust because the endpoint pointed at it.

**A redirect to another origin is refused when the request carries a credential**: the bearer is
never forwarded to a different scheme, host or port. **A redirect to a host the
[host policy](#which-hosts-an-endpoint-may-be) refuses is not followed either**, credential or
not; see the [threat model](security.md).

**Both requests carry `Authorization: Bearer <value>`** when the connection names a
`credential_env`, and no `Authorization` header at all when it does not - the next section says
where the value comes from.

## Authenticating to an endpoint

An endpoint that wants a credential gets one by **indirection**: the connection stores the
**name of an environment variable**, never the secret, and the process that speaks to the
endpoint reads the variable from its own environment each time it does. The value is sent as a
bearer token and is written nowhere - not to the workspace, not to the wire, not to a log.

This was a decision among three, and it is worth knowing what was not chosen. A **plain column**
would put the secret in `visionset.db`, which is a file that travels in every backup and copy of
the workspace, and would need a write-only field, a masked display and redaction in every
listing to keep it from coming back out. The **OS keyring** is a dependency this package does not
otherwise carry, and is absent exactly where a hosted endpoint is most likely to be spoken to
from - a container, a headless machine, a CI runner. A variable's name costs nothing, round-trips
freely because it is not a secret, and works the same way for the server, the worker process it
spawns for a pre-label run, the CLI and the MCP server, which all read the environment they were
started in.

**Setting it.** Export the variable where VisionSet runs, before starting it:

```bash
export ACME_TOKEN=…            # the secret, in the shell that starts the server
visionset server               # keep it running; use another terminal for the next command
visionset inference create remote --type http --model acme/detector --revision v3 \
    --endpoint https://models.example/predict --credential-env ACME_TOKEN
```

In the browser, the same field is **Credential variable** on an HTTP connection's form, and the
hint beside it says what it is: a variable's name, not the secret. Over MCP it is
`credential_env` on `create_inference_connection` and `update_inference_connection`. Under Docker
it is an `environment:` entry on the service that runs the server. Restart the process after
changing the variable's value; it is read at call time, so a new value is used on the next
request, but a process never sees a variable exported after it started.

**What is refused, and when.** The name is checked when it is stored - letters, digits and
underscores, not starting with a digit, the spelling every shell accepts - and a `local`
connection may not carry one at all. Whether the variable is **set** is checked when it is about
to be needed: a connection naming a variable the process cannot find is refused **before any
request is made**, as `INFERENCE_ENDPOINT_UNAVAILABLE` naming the variable, from **Test endpoint**
and from every prediction alike. The remedy is in the environment, not at the endpoint, and the
message says so; a request sent without the credential would have been refused by the other end
with a status that names nothing.

**A credential inside the URL is refused.** `https://user:secret@host/` is the one form this
indirection exists to replace, so `create` and `update` refuse an `endpoint_url` with a user or
password in it, as `INFERENCE_CONNECTION_INVALID` pointing to `credential_env`. The refusal never
quotes the URL. The same write-time check refuses an endpoint that is not an `http` or `https` URL
with a host - `file://`, `javascript:` and free text included - so such a URL is no longer stored and
found out only when the endpoint is tested. A row stored before these checks still loads and can
still be edited. Asking it or predicting with it is refused, as `INFERENCE_ENDPOINT_UNAVAILABLE`,
naming the connection and not the URL.

A secret belongs in `credential_env`, **not in the URL's query string** either. A query string is
accepted, because many ordinary endpoints carry harmless parameters there. However, every message
about an endpoint prints only its host and port, never its path or query.

**An error that quotes the endpoint never quotes the credential.** When an endpoint refuses a
request, its reply is quoted in the stored failure sentence, cut to 200 characters. An endpoint
that echoes the bearer token it refused would put the secret in a sentence that is stored and
shown, so the exact value is replaced with `[redacted]` before the cut. The guarantee is exact-value
replacement of the token sent; an endpoint that returns a transformed copy of it is not covered.
`tests/security/test_inference_credentials_never_logged.py` checks logs, stdout, stderr and error
text on successful calls, on failed ones and on a refused run.

**Clearing it.** On an edit, `null` leaves the field alone as it does every other; the **empty
string** clears it, so an endpoint that stops wanting a credential can be told so. An emptied
field in the form sends exactly that.

**Which variables may be named.** Some names are reserved, refused when they are stored and again
before they are read, as `INFERENCE_CONNECTION_INVALID` and `INFERENCE_ENDPOINT_UNAVAILABLE`
respectively, compared without regard to case:

- process settings that are never a credential: `PATH`, `HOME`, `USER`, `USERNAME`, `LOGNAME`,
  `SHELL`, `PWD`, `OLDPWD`, `LANG`, `LANGUAGE`, `LC_ALL`, `TERM`, `TMPDIR`, `TMP`, `TEMP`,
  `HOSTNAME`, `DISPLAY`, `SSH_AUTH_SOCK`, `SSH_AGENT_PID`, `XDG_RUNTIME_DIR`, `LD_PRELOAD`,
  `LD_LIBRARY_PATH`, `PYTHONPATH` and `VIRTUAL_ENV` (`NON_CREDENTIAL_ENV_NAMES`);
- every name starting `VISIONSET_`, `MLFLOW_` or `AWS_` - VisionSet's own settings, the tracking
  server's credentials and the cloud account's (`NON_CREDENTIAL_ENV_PREFIXES`, both in
  `src/visionset/kernel/domain/inference.py`).

**Any other variable in the process can still be named**, and its value is sent to the endpoint
as a bearer: `HF_TOKEN` is deliberately not reserved, because a Hugging Face endpoint wants it,
and the same is true of every other secret the process happens to hold. A caller who can create a
connection can therefore hand such a value to an `https` host of their choosing. **On a server
others can reach, set `VISIONSET_INFERENCE_CREDENTIAL_ENVS`** (below): when it is set, **only**
the names it lists are accepted.

## Which hosts an endpoint may be

The endpoint is the one place VisionSet sends a request to an address a caller chose, and the
credential goes with it, so the host is checked **when the endpoint or the credential variable is
stored, and again before every request**. The default is local-first and needs no setup:

- **Allowed:** loopback (`127.0.0.0/8`, `::1`, `localhost`), the private ranges (`10.0.0.0/8`,
  `172.16.0.0/12`, `192.168.0.0/16`, `fc00::/7`) and any DNS name - a model on this machine or on
  the LAN is the ordinary case.
- **Refused:** unspecified addresses (`0.0.0.0/8`, `::`), which Linux connects to this machine;
  link-local ones (`169.254.0.0/16`, `fe80::/10`), where most clouds' metadata services answer;
  and the well-known cloud metadata addresses outside those ranges, AWS's `fd00:ec2::254` and
  Alibaba Cloud's `100.100.100.200`. A metadata service at any other address is not known to
  this rule. Every numeric spelling the system resolver accepts is read as the address it
  names: an IPv4 address embedded in IPv6 (`::ffff:169.254.169.254`, `::169.254.169.254`, NAT64
  `64:ff9b::a9fe:a9fe`, 6to4 `2002:a9fe:a9fe::`), the decimal, hexadecimal and octal forms
  (`2852039166`, `0xA9FEA9FE`, `0251.0376.0251.0376`) and a trailing dot. Only the IPv4-mapped
  form counts as loopback for the rule below; `::127.0.0.1` does not.
- **Refused in any form:** a host that is percent-encoded or carries an IPv6 zone id, and one
  that is neither an IP address nor an ASCII name of letters, digits, hyphens, underscores and
  dots. The HTTP client decodes such a host before connecting, so the policy would judge one host
  and reach another. An international name is written in its `xn--` form.
- **Refused when a credential is set:** a plain `http://` URL to any host other than loopback,
  because the bearer would cross the network in the clear. `https://` is accepted anywhere the
  rule above does not refuse.

**Before a request, the name is resolved too.** A DNS name that resolves to an address the rule
above refuses is refused as `INFERENCE_ENDPOINT_UNAVAILABLE`, so a name pointed at a metadata
service is caught as well as the literal. Only a plain name reaches this step - every other form
was refused above - so a name that does not resolve is not a refusal: the connection that follows
fails on its own, naming the host. The answer is checked and the request then resolves again, so
a resolver that answers differently a moment later (DNS rebinding) is narrowed, not closed.

**Every redirect is judged the same way**, before it is followed, and **proxies from the
environment are ignored**: `HTTP_PROXY`, `HTTPS_PROXY` and `ALL_PROXY` do not apply to an
inference endpoint, so the host the policy judged is the host that is contacted.

**A refused row stays editable.** A connection stored before this rule, or while an operator
allowed its host, still loads, can still be renamed, and is refused - naming the connection, not
the URL - when it is asked or predicts. An edit that moves its endpoint or its credential variable
is held to the rule.

| Variable | Default | Effect |
| --- | --- | --- |
| `VISIONSET_INFERENCE_ALLOWED_HOSTS` | unset | Comma-separated hostnames or IP addresses that are exempt from both host rules - an endpoint that really is link-local, or a LAN endpoint spoken to with a credential over `http`. Matched exactly and without regard to case; an IPv6 address may be bracketed, and any spelling of a listed address matches it. No wildcards, ports, schemes or paths: an entry that is not a bare host refuses every `http` connection's writes and requests, naming the entry, rather than being ignored. |
| `VISIONSET_INFERENCE_CREDENTIAL_ENVS` | unset | Comma-separated variable names. When set, a connection may name only these as its `credential_env`; an entry that is not a variable name, or a value that names none (such as `,`), is refused the same way. Unset or blank, any name that is not reserved is accepted. |

Both are read from the environment of the process doing the work, each time it is needed - the
server, the worker a pre-label run spawns, the CLI and the MCP server - so set them where
VisionSet starts, as with the credential itself.

## Suggesting a shape from a click

A connection whose model answers *places* rather than *words* - one declaring `point_suggest` -
can propose a shape for whatever sits under a point. One call, one asset, one set of points:

```http
POST /inference/suggest
{
  "project_id": "…", "asset_id": "…", "connection_id": "…",
  "positive": [{"x": 412.0, "y": 233.0}],
  "negative": [],
  "allowed_geometries": ["polygon"]
}
```

```json
{
  "model_ref": "some/segmenter@abc123",
  "confidence": 0.87,
  "regions": [
    {
      "geometry": {"type": "polygon", "points": [[404.0, 221.0], …]},
      "contour": [[404.0, 221.0], …]
    }
  ],
  "applied": {"tolerance": 1.0},
  "parameters": ["tolerance"]
}
```

**Points are in the asset's own pixels**, the same frame every geometry in a project uses.
`positive` says *this*; `negative` says *not that*, which is how an over-eager first answer gets
carved back without starting over. Refining means sending the accumulated points again, not a
diff - the call keeps no state about your gesture, so the same points always answer the same way.

**Every point has to be on the asset**, positive and negative alike: `x` in `[0, width]` and `y`
in `[0, height]`, both ends included. One point outside refuses the whole request with 422
`PROMPT_POINT_OUT_OF_BOUNDS`, naming the coordinate you sent and the size of the asset. Nothing is
clamped and nothing is dropped, because both would answer a question you did not ask - a
segmenter handed a coordinate off the picture still returns a mask, with a confidence attached,
and that confidence is about nowhere.

**`allowed_geometries` is bounded by your schema, and chosen within it.** The answer comes back
in one of the kinds you named or not at all: name `polygon` and you get the outline; name only
`bbox` and you get that outline's extent; name a kind that holds no shape and `regions` is empty.
Every kind you send must be one a class of your schema admits — answering in a kind your schema
would refuse would hand you a suggestion that cannot be accepted. The server checks this against
the project's schema (the active version and the version pinned by any batch holding the asset),
not against what the request claims: a kind no class admits is refused with 422
`GEOMETRY_NOT_PRODUCED`, and a project with no schema is 404 `SCHEMA_NOT_FOUND`.

**Which of them to send is yours to decide, and it matters**, because this route prefers the
polygon whenever both are named. A class accepting a box *and* a polygon, asked for both, always
comes back as a polygon. If your user is holding a box tool, send `["bbox"]` alone — sending both
answers past the tool they are holding, with nothing on their screen to say so. The annotator's
own client does exactly this (`suggestGeometriesFor`, narrowed through the same resolution the
tool strip reads).

**An empty `regions` is a successful answer with nothing to propose** - a click on empty
background, a model less sure than you asked for, or a shape too thin to be a polygon. `model_ref` is still there, because it is what an accepted suggestion has to
carry, and so is `parameters`, because a caller that adjusted its way into an empty answer needs
the controls to adjust its way back out.

`confidence` is one number for the whole answer rather than one per shape. The model scored one
mask; the pieces cut out of it are that same claim seen in parts, and a separate number for each
would be precision nobody expressed.

## What happens to the mask, and the one thing you can move

A segmenter answers with a grid of booleans. Turning that into a polygon or a box is a fixed
chain, and the whole of it happens here rather than inside whatever ran the model - so a second
segmenter inherits it instead of reimplementing it, and none of these settings ever reaches the
model.

1. **Which pieces** of the mask become shapes.
2. **Closing the gaps** in them that are narrower than a reach.
3. **Tracing** the boundary of what is left along the pixels' edges, and smoothing it once.
4. **Simplifying** that boundary to within a tolerance you choose.

The geometry branch happens after the second step: a polygon class takes steps 3 and 4 on the
piece you pointed at, a box class takes one extent over every piece that survived. A box
therefore does not move when `tolerance` does.

| Setting | What it moves | Applies to |
| --- | --- | --- |
| `tolerance` | a distance in the asset's pixels; every point of the traced outline lies within it of the polygon | polygon |

It is optional and defaults to `1.0`. It is refused outside `0.25` to `16`, never clamped: a
clamped value would report a tolerance the server did not apply.

**Two settings used to be here and are not** (#557). How wide a gap gets closed and how many
pieces become shapes are still decided, at fixed defaults nobody asks for. As controls they
did nothing at all to the ordinary single clean mask - every position gave an identical
shape - so they read as knobs wired to nothing, and could only be got wrong on the unusual
one. Their value is in the default rather than in the choice. They come back as settings if
a real need for the choice appears.

**The tolerance is a distance, and that is the whole promise.** Every point of the traced
outline lies within `tolerance` pixels of the polygon you get back, so the number means the
same thing on a thing eight pixels across and a thing eight hundred across, and you know what
you will get before you move it. One pixel follows the mask closely on any object; sixteen
gives a rough shape to nudge into place. In the editor, `[` doubles it and `]` halves it, and
the slider runs on a doubling track between the two ends.

**The outline is the mask's edge, smoothed.** The trace runs along the boundary between lit
and unlit pixels — so a single pixel is its unit square rather than a point — and one pass of
corner cutting over those unit edges turns the staircase a pixel grid imposes into a smooth
line while moving no real corner by more than half a pixel. That smoothed ring, reduced once at
a quarter pixel, is the `contour` every answer carries.

**Specks are dropped first, and a click never becomes a cleanup job.** A mask routinely carries
more than one separate piece - a scrap of antialiasing along an edge, a reflection, a patch of
the same colour elsewhere - and anything under a twentieth of the largest piece is discarded
before anything else looks at the mask.

**A polygon is the piece you pointed at, not the biggest one on the frame.** Which of the
survivors you meant is a question only the points can answer, so the choice is made from the
prompt: a point inside a piece picks that piece; several points inside several pieces pick the
largest of *those*, because two positives describe one object rather than propose two, and two
pieces of exactly the same size answer with the one whose earliest run comes first; and a
point inside none of them picks the piece nearest to it, since a mask need not cover the exact
pixel you clicked. Negative points never select - they say what the shape is not, and a piece is
chosen before its shape is known.

Picking whichever piece happened to own the topmost-leftmost lit pixel would be a different rule
and a worse one: that is a fact about where the speckle fell, not about what you asked for.

**A box is one box over every surviving piece.** A point prompt means *this object*, and a mask
that arrives in several pieces is nearly always one object seen around an occlusion - a railing
across an animal, a post in front of a car. Both alternatives are wrong in exactly that case:
the largest piece alone cuts the object off at the occlusion, and a box per piece annotates one
thing twice.

**`parameters` says which settings apply here**, for the kind of shape your `allowed_geometries`
will produce. A box has no outline, so the tolerance has nothing to do to one and the list comes back
**empty** - which is how a client is told to offer no adjustments at all. A client renders what
this lists and works none of it out for itself.

**Closing gaps is not filling enclosed holes**, and the distinction is worth stating because the
obvious reading is the other one. Boundary tracing walks a shape's *outer* ring and a polygon is
one ring with no interior, so an enclosed hole is invisible to the answer - filling an 8x8 hole
in a 20x20 square moves the mask and leaves the traced outline byte-identical. What the close
does reach is the notches and bays a segmenter bites out of an edge, which are exactly what
makes an outline ragged. Its reach grows with the piece and stops at a few pixels: past that, a
gap is a feature of the shape rather than an artefact of tracing it.

**`contour` is the outline the shape was reduced from**, in the asset's own pixels, and it is
there so a client can re-run the tolerance without asking again. It is the same points the server
reduced, which matters:
simplification is not nested, so a client starting from anything else could not be held to the
server's answer. A box carries none, because it is an extent rather than something reduced from
anything.

**`regions` is a list that holds at most one shape.** One click asks about one object, and
both geometries answer with one; a mask in several pieces is not split into several proposals.
Several independent objects are asked for deliberately, in words - see
[Detecting every instance of a class](#detecting-every-instance-of-a-class).

### Nothing is written, and the first click is the slow one

Asking is not annotating. The response is a proposal: turning it into an annotation is an ordinary
annotation write that carries `provenance: model`, this response's `model_ref` and its
`confidence`. Discarding it costs nothing, because nothing was recorded.

A segmenter reads the whole image once and then answers any number of clicks from that reading, so
the **first** call for an asset pays for the encode and the ones after it do not. That cached
reading is the only thing the call leaves behind - an optimisation, not a record. It lives in the
server process, is bounded, and a restart costs you nothing but the latency of the next first
click.

### When it refuses

The connection is resolved before the asset, deliberately: if you are part-way through setting a
connection up, you should hear about the connection rather than about an asset that was never the
problem. A connection whose weights are not here yet is `INFERENCE_CONNECTION_NOT_SET_UP` and
names `download` as the remedy - an `http` connection nobody has asked yet gets the same code,
naming `test-endpoint`; one whose model answers words rather than places is `UNSUPPORTED_PROMPT`.
An `http` connection whose endpoint does not answer the contract - unreachable, slow, or a body
outside it - is `INFERENCE_ENDPOINT_UNAVAILABLE`, a 502.

That last one is still the law and is still enforced on every call. It is simply no longer how a
person finds out: a client with `capabilities` in hand can decline to ask, which is why the
editor now says so once on the panel instead of collecting one refusal per click.

## Detecting every instance of a class

A connection whose model answers *words* - one declaring `text_detect` - can propose every
instance of one class on one image. It is the deliberate way to ask for several objects at once,
beside the point suggestion that asks about one:

```http
POST /inference/detect
{
  "project_id": "…", "asset_id": "…", "connection_id": "…",
  "label_class": "car",
  "allowed_geometries": ["bbox", "polygon"]
}
```

```json
{
  "model_ref": "IDEA-Research/grounding-dino-tiny@main",
  "phrase": "car",
  "candidates": [
    {"id": "c0", "label_class": "car", "label": "car",
     "geometry": {"type": "bbox", "x": 40.0, "y": 80.0, "width": 90.0, "height": 70.0},
     "confidence": 0.91},
    {"id": "c1", "label_class": "car", "label": "car",
     "geometry": {"type": "bbox", "x": 160.0, "y": 82.0, "width": 88.0, "height": 69.0},
     "confidence": 0.82}
  ],
  "discarded": {"unmapped_label": 0, "incompatible_geometry": 0, "out_of_bounds": 0,
                "below_minimum_confidence": 1, "over_limit": 0},
  "limit": 100
}
```

**One class, one phrase.** The model is asked for `phrase`, which defaults to the class's own name -
the phrase a [pre-label run](batches.md#pre-labeling) asks that class under. `minimum_confidence` defaults
to the pre-label default, `0.35`, because both read the same detector score. A connection whose
model only classifies, such as SigLIP 2, finds no instances and is refused with `UNSUPPORTED_TASK`.

**A candidate is a region the class can hold.** Its label must name the phrase asked for,
case-insensitively; its shape must be one of `allowed_geometries` that the model declares; it must
overlap the asset; and it must score at least `minimum_confidence`. Every other region is dropped
and counted in `discarded` by reason - never relabeled, and never redrawn in a shape it was not
answered in. A model that draws boxes answers boxes, whatever else the class admits; a request
where none of `allowed_geometries` is a shape the model draws is refused with
`GEOMETRY_NOT_PRODUCED` rather than answered empty. So is a `label_class` the schema does not
declare, and an `allowed_geometries` naming a shape that class does not admit.

**Each candidate carries its own score.** `confidence` is the model's own number for that
candidate, and an accepted candidate is written with it. A detection is not reduced from an
outline, so a candidate has no `contour` and there is no tolerance to apply to it.

**Order and limit.** Candidates come highest confidence first, then by the top and then the left of
their geometry. At most `limit` - 100 - come back; the least confident past it are counted as
`over_limit`. `id` is the candidate's position in that order, `c0` first, and means nothing outside
this answer. An empty `candidates` is a successful answer.

**Overlapping candidates are not merged.** Overlap alone does not make two answers one object,
and the model already applied its own suppression; SDK
[fusion](architecture/backend/inference.md#candidate-fusion) is not run here.

**Nothing is written.** As with a suggestion, accepting a candidate is an ordinary annotation write
carrying `provenance: model`, `model_ref` and that candidate's `confidence`. No job, no progress
move, no pre-label state: the batch pre-label write path is not reached.

**It runs on the server.** The connection is checked the way a pre-label launch checks it: it
must be set up (`INFERENCE_CONNECTION_NOT_SET_UP`), declare `text_detect`
(`UNSUPPORTED_PROMPT` otherwise), and, for a local model, pass the runtime assessment
(one of the runtime refusals above). An unknown project, asset or connection is 404, a point-cloud asset
is `UNSUPPORTED_MEDIA`, and an `http` endpoint outside the contract is
`INFERENCE_ENDPOINT_UNAVAILABLE`. No browser-side detector exists, and a request made on the
editor's Local target is never sent here in its place.

The route is not offered as an MCP tool, for the reason the suggest route is not: it is the
editor's preview, and an agent labels through pre-labeling and the annotation tools.

## Outlining what a detector finds

A text-prompted detector draws boxes; a segmenter outlines what is inside a box. Asked together,
they turn a schema's class names into one polygon per object found. Set up two connections - a
detector such as Grounding DINO or OWLv2 (`detect` from `text_detect`, in `bbox`) and a
segmenter such as SAM 2.1 (`segment` from `box_suggest`, in `polygon`) - and name the second
beside the first on a proposal:

```http
POST /jobs/{job_id}/assets/{asset_id}/proposals
{ "connection_id": "<detector>", "segmenter_connection_id": "<segmenter>" }
```

On the command line it is `inference propose JOB ASSET DETECTOR --segmenter SEGMENTER`, and over
MCP `propose_annotations` with `segmenter`. A connection's `offers` say which role it can play, so a client offers
only the pairs that can run.

**One proposal per detection, in the detector's order.** The pinned schema is the detector's
prompt and each box is mapped onto a class exactly as a single detector's is; a box with no
asked class is counted in `regions_discarded`, one off the picture in `regions_out_of_bounds`, and
a box partly off the picture is cut to the picture before it is sent. The boxes are sent to the
segmenter together, as one box prompt in the asset's native pixels, and each mask it answers
becomes one polygon through [the mask pipeline](#what-happens-to-the-mask-and-the-one-thing-you-can-move);
a mask in several pieces yields one polygon, as a click's does. A detection the segmenter gave no
usable outline for - a mask that is empty, the wrong size, or below its floor - is dropped and
counted in `instances_unsegmented`. When the detector finds nothing the segmenter is not asked.
At most 100 detections are sent to the segmenter, because the provider holds a full-frame mask
for each: the most confident are kept (ties keep the detector's order), and the rest are counted
in `instances_unsegmented`. Detections with the same class, confidence and outline are folded
into one proposal, as a single model's are, and are not counted.

**Two numbers, never one.** `confidence` is the detector's score: the claim that the thing is of
that class, and what an accepted label carries. `mask_confidence` is the segmenter's own score
for the outline, shown beside it, never combined with it.

**Both stages are recorded.** The proposal's `origin` names the segmenter, whose outline is the
label, and its `components` list the detector then the segmenter, each with its connection,
model, revision, prompt kind, driver and floor; `origin.class_minimum_confidence` holds any
[per-class floors](batches.md#confidence-floors-by-class), which replace the detector's, as on a
pose pipeline. Accepting stores the stages on each label as
[a composite record](annotations.md#provenance-is-the-models-own-rule-not-the-services). Each proposal is accepted on its own, through the same
acceptance as any other, and a change to *either* connection's model, revision or driver, or the
removal of either, makes the outstanding proposals `PROPOSAL_STALE`. The editor keeps the stages with each
accepted label, so a label an undo brings back is written again with both, checked against the
connections the same way.

**What is refused, before either model loads.** The same connection named twice is
`PIPELINE_CONNECTION_REUSED`. A detector without a text-prompted box offer, or a segmenter
without a box offer, is `UNSUPPORTED_PROMPT` or `UNSUPPORTED_TASK`. The pipeline writes polygons
only: asking it for `bbox`, which is the detector's own answer, is `GEOMETRY_NOT_PRODUCED` rather
than a quiet downgrade, and a schema with no polygon class is `SCHEMA_HAS_NO_DETECTABLE_CLASS`.
`task` may be `segment` or omitted, `prompt` `text_detect` or omitted, and `label_policy`
`multi_label`. A segmenter that answers out of step with its boxes is
`SEGMENTER_ANSWER_MISALIGNED`, and nothing is proposed.

**Limits.** This is instance segmentation of what the detector finds: no semantic or panoptic
output is claimed, and the segmenter cannot recover an object the detector missed. A pre-label
run still asks one model; the pipeline is a proposal, one asset at a time. Box prompts are
offered for the SAM (SlimSAM) and SAM 2 families; SAM 3 and `http` segmenters take points only.

## Tracking through a sequence

A detector answers one picture at a time. Tracking links its answers through the frames of a
video or image-sequence source into [tracks](annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks),
and proposes them for a person to accept. A tracking mode is a workflow over a model's offers,
never an offer itself, so no connection's `offers` change and a model listed for `detect` is not
thereby claimed to track.

| Mode | What runs | Status |
| --- | --- | --- |
| `detection_association` | The connection's `detect` offer that answers in `bbox`, asked once per distinct asset in the range, then a deterministic association that links boxes frame to frame | Supported, for any connection with that offer, including the admitted D-FINE, RF-DETR, Grounding DINO and OWL checkpoints |
| `mask_propagation` | A prompted mask carried forward by a video model's own memory | Refused with `TRACKING_MODE_UNSUPPORTED`; see [the blocker](architecture/backend/inference.md#video) |

```http
POST /jobs/{job_id}/track-proposals
{ "connection_id": "<detector>", "source_id": "<video>", "start": 0, "end": 119,
  "association": { "iou_threshold": 0.5, "max_gap": 2, "minimum_track_length": 1 } }
```

The answer is `202` and a background run: poll `GET /background-jobs/{id}` (its `processed` and
`total` count occurrences), cancel it with `POST /background-jobs/{id}/cancel`, and read the
proposed tracks from `GET /jobs/{job_id}/track-proposals/{run_id}` once it has succeeded. Accept
the ones a person keeps with `POST /jobs/{job_id}/track-proposals/accept`, sending each track and
the `origin` back unchanged. On the command line the same run is `track propose` (inline) and
`track accept-proposals`; over MCP, `propose_tracks` (inline, but recorded as the same row:
`get_track_proposals` reads its `run_id` again) and `accept_track_proposals`. In the browser
the same run is *Track with a detector* in the annotator's Tracks popover: a progress line, a
cancel, and a review that draws each proposal as a dashed ghost on the sequence timeline and sends
nothing until *Accept selected*; mask propagation is shown there and withheld. See [the Tracks
region](ui/annotator.md).

**The range.** `start` and `end` are positions the source holds, at most 300 occurrences apart.
Frames are taken in ascending position, the source's own order. A position the source does not
hold is a gap. A point-cloud sequence is refused with `UNSUPPORTED_MEDIA`, any source that is not
a sequence with `SOURCE_NOT_SEQUENCE`, and an end that is not a held position, or a range that is
too long, with `INVALID_SEQUENCE_RANGE`.

**Occurrences, not bytes.** Two positions that decoded to identical bytes are one asset. The
detector is asked about that asset once, but each position is its own frame: a track through both
gets two boxes with two ids, and accepting it writes one annotation per occurrence.

**Association.** Within a frame, boxes are taken in a fixed order: class, then descending
confidence, then the box. A track is continued by a box of its class whose overlap (IoU) with
its last box is at least `iou_threshold`, if no more than `max_gap` positions lie between them.
Pairs are taken greedily by descending overlap, then the older track, then that fixed order. A
box left over starts a new track. Tracks with fewer than `minimum_track_length` frames are
dropped and counted in `detections_unlinked`. Nothing is interpolated: a frame where the detector
found nothing stays a gap, and a track never observes a box the detector did not answer. The same
range, connection revision and parameters always propose the same tracks with the same ids.
A box's id does not depend on the range or the parameters, so the same detection proposed by two
runs is one box: once it is accepted in one track, accepting it again in another is
`ANNOTATION_ALREADY_OBSERVED`. At most 100 boxes per frame, the most confident, are linked.
Duplicate boxes the detector answers for one object are not suppressed, so they can become a
second, overlapping track.

**Reviewed work stops the run.** It covers occurrences from `start` up to the first one whose
asset the job does not hold at `unannotated`, or that carries any label: work somebody did, a frame a person settled, or a
model's unjudged `pre_labeled` labels. `stopped_at` and `stopped_progress` name that frame. The
boundary is checked at the run's start and again at acceptance, which only adds labels and never
replaces or deletes one. An acceptance is refused as a whole with `ASSET_NOT_WRITABLE` when a
frame was settled after the run, with `ASSET_NOT_JUDGED` when a frame was pre-labeled after the
run, and with `PROPOSAL_STALE` when a frame that would gain a box now carries a label no accepted
track from the same detector wrote, such as a box a person drew after the run. A second track
from the same run is still accepted over frames the first one labeled.

**Nothing is written before acceptance.** The run's answer lives only in its background job row.
A cancelled run, a failed run or a crash leaves every frame as it was. An acceptance is one
transaction: each box is stored as a model label with the detector's exact model, revision,
prompt kind and driver, its frame lands `annotated`, and the track and its observations are
written with it. Accepting the same track again writes nothing (`already_accepted`). A change to
the batch's pinned schema, the connection's model, revision or driver, an occurrence or an asset's
content makes the proposals `PROPOSAL_STALE`. An edited track is `PROPOSAL_MISMATCH`. Accepted
tracks are ordinary tracks: split, merge, class changes and unobserving apply as before.

**What the origin records.** The `origin` names the job, the range, the pinned schema version,
the connection, its model, revision, `model_ref` and driver, the prompt kind, the mode, the
association rule (`greedy_iou_v1`), the association parameters and the confidence floor. Each id
is derived from all of them. The stored label carries the detector's single-model record. The
association parameters stay in the origin and in the run's row, because a track stores no
provenance of its own.

## Estimating joints for what a detector finds

A pose model places a skeleton's joints inside a box it is given; it does not find people.
Asked after a detector, it turns each detection into one `keypoints` proposal. Set up two
connections - a detector that answers a schema in boxes (Grounding DINO, OWLv2, RF-DETR or
D-FINE, asking for `person`) and RTMPose (`pose` from `box_suggest`, in `keypoints`) - and name
the second beside the first:

```http
POST /jobs/{job_id}/assets/{asset_id}/proposals
{ "connection_id": "<detector>", "pose_connection_id": "<rtmpose>" }
```

On the command line it is `inference propose JOB ASSET DETECTOR --pose POSE`, over MCP
`propose_annotations` with `pose`, and in the editor **Find each person's joints with** under
Model proposals ([the editor](ui/annotator.md#reviewing-model-proposals)). A proposal names a
segmenter or a pose model, never both: naming both is `UNSUPPORTED_TASK`.

**The schema must name RTMPose's joints.** The curated model answers COCO's 17 body joints in
COCO's order: `nose`, `left_eye`, `right_eye`, `left_ear`, `right_ear`, `left_shoulder`,
`right_shoulder`, `left_elbow`, `right_elbow`, `left_wrist`, `right_wrist`, `left_hip`,
`right_hip`, `left_knee`, `right_knee`, `left_ankle`, `right_ankle`. A `keypoints` class is asked
only when its keypoint spec names exactly these joints in this order. Case is ignored, and spaces,
`_` and `-` are read alike, so `Left Eye` matches `left_eye`. Joints are never reordered or
renamed onto a spec. A class with another skeleton is left out with the reason
`incompatible_skeleton`. When no class matches, the request is refused with
`KEYPOINT_SKELETON_MISMATCH` before the detector runs.

**One proposal per detection, in the detector's order.** Boxes are mapped onto classes as a
single detector's are, and cut to the picture. A box with no asked class is counted in
`regions_discarded`, and one off the picture in `regions_out_of_bounds`. At most 100 boxes are
sent to the pose model: the most confident, with ties keeping the detector's order. The rest are
counted in `instances_unsegmented`, as is a pose whose points are not finite numbers. When the
detector finds nothing, the pose model is not asked.

**A photograph whose EXIF orientation turns or mirrors it is refused** with `UNSUPPORTED_MEDIA`
before any model runs. VisionSet measures a picture after applying that orientation, and so does
RTMPose, but the RF-DETR, D-FINE and Grounding DINO detectors read the stored pixels as they are,
so their boxes and RTMPose's joints would be in
different frames. Save the picture with the turn applied to its pixels and the tag removed, and
ingest that file.

**What a proposal carries.** `confidence` is the detector's score. RTMPose's per-joint scores
are not stored and never become a visibility: a low score drops no joint and marks none. A joint
RTMPose places outside the picture is moved onto the nearest edge and marked `0` (unlabelled), so
`coco` and `ultralytics` pose write it as `0 0 0` and leave it out of the box they derive; the
pose's other joints are then marked `2` (visible). A point on the edge itself is in the picture.
When every joint is inside the picture, `visibility` is left unset, which every exporter reads as
labelled and visible. RTMPose always places all 17 joints, including ones it cannot see, and the
model does not say whether a joint is hidden, so an occluded joint inside the picture is exported
as a visible point unless a reviewer marks it occluded or unlabelled. Review every joint before
accepting.

**Pre-labeling does not run a pose model.** A pose model finds nobody by itself, so a pre-label
run, its plan or a single-model proposal naming one is refused with `UNSUPPORTED_PROMPT`, and the
message points at the detector and pose model pair above. The
origin names RTMPose and its components list the
detector then RTMPose. Accepting writes the composite record, and the proposal goes stale like a
segmentation pipeline's. An accepted or corrected pose is exported through `coco` keypoints and
`ultralytics` pose like any drawn one.

**How RTMPose runs.** Each box is padded by 25%, widened to 3:4 and resampled to 192 x 256, as
mmpose's top-down pipeline does. The joints are decoded from the model's SimCC output and mapped
back to the picture's own pixels. Flip-test averaging is not applied. Boxes are run 16 at a time.

**It needs ONNX Runtime.** RTMPose is an ONNX model. Its runtime is the opt-in `onnx` extra, not
part of a default install:

```bash
pip install "visionset[onnx]"            # CPU
pip uninstall -y onnxruntime && pip install "onnxruntime-gpu[cuda,cudnn]==1.29.0"   # CUDA
```

The two builds install the same module and break each other, so having both installed is
refused with `BROKEN_RUNTIME_DEPENDENCY`; uninstall one. A connection whose device is `cuda`
is refused with `INFERENCE_DEVICE_UNAVAILABLE` when the installed build cannot run on CUDA. It
never falls back to the CPU quietly. `local` connections also check the torch runtime before they run,
so RTMPose needs it too, even though it does not use it.

**Where the file comes from.** OpenMMLab publishes RTMPose as a PyTorch checkpoint, which
VisionSet does not load. The curated entry is this project's ONNX conversion of the RTMPose-m
COCO 256 x 192 checkpoint at mmpose commit `759b39c1`. It is pinned by size and SHA-256, and the
download fetches it from `https://models.robomous.ai/models/rtmpose-m-coco-256x192/1a921cb472a6/`
into the per-user directory beside the Hugging Face cache
([the amendment](architecture/decisions/weights-belong-to-the-user-not-the-workspace.md#amendment-1506-a-pinned-conversion-that-is-not-a-hub-snapshot)).
`VISIONSET_MODEL_HOST` names another https host that serves the same layout, and
`HF_HUB_OFFLINE=1` refuses the download. A redirect to anything but https is refused. A file
already in that directory is kept only when its size and SHA-256 are the pinned ones; otherwise
it is fetched again. A fetched file is kept only when its size and SHA-256 match, and a transfer
that ends early is reported as a failed transfer (`LOCAL_INFERENCE_UNAVAILABLE`), not as damaged
weights. `scripts/pose_models/rtmpose/export.py` rebuilds the file from the upstream checkpoint.
On 2026-12-07 it reproduced the pinned file byte for byte (same size and SHA-256) on Linux x86_64
with Python 3.11, torch 2.15.0+cpu, onnx 1.23.2 and onnxruntime 1.32.0. Other versions or
platforms may produce different bytes; they were not checked.

**Limits.** RTMPose finds no one by itself and cannot recover a person the detector missed.
Pre-labeling does not offer the pose pipeline. The browser asks the pair from the editor's model
proposals, on the server; no pose model runs in the browser and the suggest tool offers none.
[Limitations](limitations.md) lists the rest.

## The built-in stand-in, and what it is for

One model id is served without downloading anything: `visionset/stub-segmenter`, at any revision.
It answers a point prompt with a square centred on the click. At revision `multitask` it is a
multi-task stand-in instead: boxes for `car`, `person` and `sign` when asked with a class list,
one whole-image `car` tag when asked nothing, and the same square for a click - so the task and
prompt choices of a pre-label run and of proposals can be exercised without a real model. At
revision `text-detector` it answers words with one box per phrase, and the default stand-in
answers a box prompt with the box itself, so the two run a detector-and-segmenter proposal end to
end. It is not a model, it predicts
nothing, and no dataset should contain its output.

It exists so the path between a click and a shape can be exercised without weights. Set one up as
a custom-model local connection and the suggest tool works end to end - the form, the download
action, the connection's lifecycle, the request, the mask pipeline and the editor - which is what
you want when you are asking *is my setup working, or is it the model?*. It also needs neither a network nor the heavy runtime, so it answers on a base install where
nothing else can.

It is deliberately absent from the model list. Nobody choosing a model should be offered a
segmenter that cannot segment; typing the id is the whole of how you reach it.

## Browser models and their status

The browser registry (`frontend/app/src/data/browserInference/fixtures/registry-v1.json`) lists five
models. Only a model with a definition in `frontend/browser-inference/src/models/` is **supported**:
the worker knows its graph names, input shapes and point limit, and the package carries tests for
that definition. The rest are **experimental**: they are in the registry, but nothing in
`browser-inference` can run them yet and no test covers them. Whichever way a model is listed, the
browser runtime does one task, point suggest.

| Registry id | Model | Status | What that means |
| --- | --- | --- | --- |
| `efficient-sam-ti` | EfficientSAM-Ti | supported | Has a definition and tests; the real graphs are exercised only locally (see *Tested and not tested*) |
| `mobile-sam` | MobileSAM | supported | Has a definition (`mobilesam`) and tests; the real graphs are exercised only locally |
| `efficientvit-sam-l0` | EfficientViT-SAM-L0 | supported | Has a definition and tests; the real graphs are exercised only locally |
| `slimsam-77-uniform` | SlimSAM-77-uniform | experimental | Registry entry only: no browser definition, no tests; the same checkpoint family is served by a backend provider |
| `sam2.1-hiera-tiny` | SAM2.1-Hiera-Tiny | experimental | Registry entry only: no browser definition, no tests; served by a backend provider |

Adding a registry model means adding its row here, with the status the table above defines.

### Licence and integrity of the browser models

What the repository records about each browser model's licence and about how its bytes are checked.
A blank is a blank: nothing below is inferred from the model's name or its publisher.

| Registry id | Licence recorded in the repository | Integrity pinned in the repository |
| --- | --- | --- |
| `efficient-sam-ti` | Code: Apache-2.0. Weights: no separate licence exists upstream, so none is recorded, and admission is **pending** (`manifests/efficient-sam-ti.json`) | Yes: size and SHA-256 of the encoder and the decoder, checked after download and against the registry's manifest |
| `mobile-sam` | None | No: a registry entry and a definition, but no admission, so the app has no checksums to verify against |
| `efficientvit-sam-l0` | None | No: a registry entry and a definition, but no admission |
| `slimsam-77-uniform`, `sam2.1-hiera-tiny` | None | No: registry entry only |

Only a model with an entry in `frontend/app/src/data/browserInference/admissionCatalog.ts` is
offered for download in the app, and today that is EfficientSAM-Ti alone. Its identity, sizes and
digests are read from its artifact manifest in `manifests/`, the same shape the Python kernel
validates, which also records the licence evidence its admission verdict is derived from. That
verdict is pending, because a repository's code licence is not read as its weights' licence; the
app's label reads `weights: not established; code: Apache-2.0`. The package itself ships no
weights (`frontend/browser-inference/THIRD-PARTY-NOTICES.md`), so a model's licence is a question for
the artifact that carries it. Recording a licence and checksums for another model is part of
admitting it, not of defining it.

### Browser execution evidence

Each artifact/runtime pair is its own claim. `execution_providers` in a browser manifest lists the
providers the artifact was **run on**, never every provider that could load it, and the app derives
its execution policy from that list (`executionPolicyFor`): `wasm-only` when only WebAssembly is
recorded, `require-webgpu` when only WebGPU is, `prefer-webgpu` when both are. A host that asks for a
policy the manifest does not cover is refused with `unverified-execution-provider` before any graph
loads. Nothing falls back to the server, to a remote endpoint or to a provider the manifest omits.

**Recorded run, 2026-12-07**, on `main` at `929e8a95` plus this change. Linux x86_64, bundled Chromium
(Playwright 1.x build 1255), `onnxruntime-web` 1.29.0, NVIDIA GeForce RTX 5070 Ti (Blackwell, Vulkan
through ANGLE). Artifact `robomous/efficient-sam-ti` revision `b19782d049c0-843761ca46f4`, downloaded
from `models.robomous.ai` and checked against the manifest: `encoder.onnx` 24,799,777 bytes SHA-256
`b19782d0…e7f2`, `decoder.onnx` 16,501,901 bytes SHA-256 `843761ca…2172`. Reference: `parity.py` on
those same graphs against the eager PyTorch model at upstream `d525f622` (export fidelity: confidence
error at most 5.4e-7, mask IoU 1.0 on all three cases).

| Provider | How it was forced | Result |
| --- | --- | --- |
| `wasm` | `wasm-only` | Pass. Masks match the reference digest on all three cases; confidence error at most 1.8e-7. Encode 6.1 to 6.5 s, decode 0.12 s |
| `webgpu` | `require-webgpu`, so a pass means WebGPU executed | Pass. Providers reported `["webgpu"]`; masks match the reference digest on all three cases, IoU 1.0 against the WebAssembly masks; confidence error at most 4.8e-7. Encode 1.45 s, decode 14 ms after the first (0.5 s) |

```bash
VISIONSET_WEBGPU=1 VISIONSET_REQUIRE_WEBGPU=1 VISIONSET_REQUIRE_BROWSER_MODELS=1 \
    pnpm --filter @visionset/browser-inference test:browser
```

19 tests passed. `efficientSamWebgpu.spec.ts` also cancels a `prepareImage`, shows the next one is
unpoisoned, shows a superseded handle refused with `image-superseded`, and shows an outstanding call
settled with `disposed` when the runtime is disposed, all on WebGPU. Without `VISIONSET_WEBGPU=1`
headless Chromium has no adapter, the WebGPU specs skip, and the older spec records the refusal
(`graph-load-failed`); `VISIONSET_REQUIRE_WEBGPU=1` makes the skip a failure.

**Not verified:** any other GPU or driver, other operating systems, Firefox and Safari, fp16, and
MobileSAM and EfficientViT-SAM-L0 on either provider (no admission, so no artifact to run). The
EfficientSAM-Ti weights licence is still pending, so the model remains an explicit download and is
not curated. The other browser tasks have no browser graph: D-FINE, SigLIP 2 and UperNet are
exportable but were never run in a browser, and are refused as unavailable, not offered.

## Tested and not tested

What CI exercises, by what a reader might assume it proves. "Stand-in" means a fake processor, model
or hub; "real library" means the installed `transformers` and `torch` on CPU, driving tensors made in
the test. **No CI job downloads or runs real model weights**, and the `inference-smoke` job sets
`HF_HUB_OFFLINE=1` to keep it so. Real weights are run on demand instead, and the last column says
what that run did not cover; see [Real inference, on demand](#real-inference-on-demand).

| Family | Task | Runtime | What CI exercises | Unverified |
| --- | --- | --- | --- | --- |
| SlimSAM (`sam`) | point suggest | cpu | Adapter against a stand-in; the real processor and a randomly initialised checkpoint written and read back by the real loader (`test_real_tensors.py`) | In CI, any forward pass. On demand: verified on one synthetic image and its transpose; output quality on photographs is not measured |
| SAM 2.1, SAM 3 | point suggest | cpu | Each family loads through its own class table against a stand-in (`test_sam_provider.py`, `test_families.py`) | In CI, any forward pass and SAM 3's gated download. On demand: SAM 2.1 verified as SlimSAM is; SAM 3 as recorded below |
| Grounding DINO | text detect | cpu | Adapter against a stub processor and model (`test_provider.py`, `test_nms.py`); the detect orchestration against a stand-in provider (`test_detections.py`) | In CI, any forward pass. On demand: the pipeline and coordinate mapping on the synthetic fixture, and one CC0 photograph and its transpose; detection quality is not measured |
| RF-DETR (`rf-detr`) | class list detect | cpu | Class mapping, `N/A`-slot suppression, per-axis scaling, clamping, the score floor, no suppression and every refusal on literals; the real `RfDetrImageProcessor` and post-processor over hand-written logits (`test_rfdetr_provider.py`) | In CI, any forward pass. On demand: all four checkpoints on five photographs, recorded below; detection quality is not measured |
| D-FINE (`dfine`) | class list detect | cpu | Admission, manifests, the Objects365 refusal in the evidence builder and every refusal; a randomly initialised `DFineForObjectDetection` written to disk, read back by the real loader and compared with transformers' own post-processing on a non-square picture; the checkpoints' own class spellings (`test_dfine_provider.py`); class mapping and scaling as RF-DETR | In CI, any forward pass. On demand: all four checkpoints on three photographs and on `coffee.png` and its transpose, recorded below; detection quality is not measured |
| SigLIP 2 (`siglip`) | text classify | cpu | Admission, manifest, every refusal and the load gates; the score, the floor, single- and multi-label and de-duplication on literals; a randomly initialised `SiglipModel` with the real `SiglipImageProcessor`, compared with the model's own forward pass (`test_siglip_provider.py`) | In CI, any forward pass. On demand: the curated checkpoint on cpu and two CUDA GPUs on six COCO photographs, recorded below; classification quality and recall are not measured |
| OWLv2, OWL-ViT (`owl`) | text detect | cpu | Admission, manifests, the safetensors refusal of OWL-ViT large, family resolution and every refusal; the query rules, padded and unpadded coordinate restoration, clipping, the floor and suppression on literals; the real OWL image processors over hand-written outputs, EXIF orientation, a phrase that matches nothing (`test_owl_provider.py`) | In CI, any forward pass. On demand: both checkpoints on cpu and two CUDA GPUs on a COCO photograph and its transpose, and a CLI flow through export, recorded below; detection quality is not measured |
| SlimSAM, SAM 2.1, SAM 3, Grounding DINO | either | cuda, mps | Device refusal (no CPU fallback), device vocabulary and fp16 gating against a stub torch (`test_device.py`) | On demand, each ran in fp32 on two CUDA GPUs, as `cuda` and `cuda:1`. Still unverified: fp16, `mps`, out-of-memory text from a real device |
| Remote HTTP | point suggest, text detect | remote | Contract, host policy, credential handling and error text against a loopback server (`test_http_provider.py`, `tests/security/test_inference_credentials_never_logged.py`) | Any real hosted endpoint |
| Browser EfficientSAM-Ti | point suggest | browser | Worker protocol against a fake channel; the built worker running a generated single-node graph in Chromium (`browser-inference-e2e`) | In CI, the real graphs: their specs skip when `model-artifacts/` is absent, and CI does not build it; the editor scenarios in `browserSuggestion.spec.ts` skip likewise. On demand: both specs ran against the real graphs, on WebAssembly and, with `VISIONSET_WEBGPU=1`, on one WebGPU adapter (see [Browser execution evidence](#browser-execution-evidence)); other GPUs, drivers and browsers are untested |
| Browser MobileSAM, EfficientViT-SAM-L0 | point suggest | browser | Each model's definition and arithmetic against its own unit tests (`mobileSam.test.ts`, `efficientVitSam.test.ts`) | The real graphs: no admission, so the app cannot download them, and no CI job builds or runs them |
| Grounding DINO (text detect) | batch pre-label | cpu | The pre-label engine and job handler against a fake provider pool, including cancel, failure and restart (`test_prelabel.py`, `tests/jobs/test_prelabel_interruptions.py`) | In CI, a real model. On demand: a two-image batch on CPU and two CUDA GPUs on the synthetic fixture, and on CPU and one GPU on a photograph and its transpose. Still unverified: long batches |
| RF-DETR-Seg (`rf-detr`) | class list segment | cpu | Admission, manifests, family resolution and every refusal; unasked categories masked before the top-K, exact holes, separate pieces and overlaps through the RLE, per-axis inversion on a non-square picture, EXIF orientation, the floor; the real `RfDetrImageProcessor` over hand-written outputs; a randomly initialised checkpoint read back by the real loader and compared with the library's own post-processing; propose, accept, release and COCO export decoded independently (`test_rfdetr_segmentation.py`) | In CI, any forward pass. On demand: all six checkpoints on five photographs and on `coffee.png` and its transpose, recorded below; mask quality against an answer key is not measured |
| D-FINE (class list) | batch pre-label | cpu | The same pre-label engine as RF-DETR | In CI, a real model. On demand: a two-image batch on cpu and two GPUs, recorded below. Still unverified: long batches |
| UperNet ConvNeXt (`upernet`) | class list semantic | cpu | Admission, manifests, family resolution and every refusal; the class mapping on literals; logits upsampled to non-square native sizes before the argmax, compared with `interpolate` and argmax, and unchanged by banding; exclusive masks equal to the domain's own class-map split; unclaimed pixels unlabeled; the floor; the real `SegformerImageProcessor` over hand-written logits, EXIF orientation; a randomly initialised checkpoint read back by the real loader and compared with the library's own post-processing; propose, accept, correct, pre-label, cancel, a protected reviewed frame, release, and a `segmentation-png` export decoded independently and read back (`test_upernet_semantic.py`) | In CI, any forward pass. On demand: both checkpoints on cpu and two CUDA GPUs, recorded below; mask quality against an answer key is not measured |
| RTMPose (`rtmpose`) behind a detector | pose pipeline | cpu | Admission, the pinned manifest, download size and SHA-256 checks on a fetched file and on one already on disk, offline and https-only refusals, a redirect away from https, a transfer cut short with and without a declared length against a local HTTP server; the crop window and its inverse over many box shapes, the Pillow sampling grid on a bilinear ramp, SimCC decoding with ties; batching, box order and execution providers against a fake ONNX Runtime; both-builds, absent and broken runtime refusals (`test_rtmpose_provider.py`); skeleton matching, exclusion and refusal, clamping, the refusal of a real JPEG whose EXIF orientation turns it, the 100-box cap, confidence source, provenance and every pipeline refusal against fake runners (`test_pose_pipeline.py`); an accepted and a corrected pipeline pose through `coco` keypoints and `ultralytics` pose export (`test_coco_keypoints.py`, `test_yolo_pose.py`) | In CI, ONNX Runtime and any forward pass. On demand: `verify_real_inference.py --models rtmpose-m`, which runs D-FINE small then RTMPose; pose quality against an answer key is not measured |
| RF-DETR (class list) | batch pre-label | cpu | The same pre-label engine; the closed-set refusal on literals (`test_rfdetr_provider.py`) | In CI, a real model. On demand: a two-image batch on cpu and two GPUs, recorded below. Still unverified: long batches |
| SlimSAM, SAM 2.1, SAM 3 | batch pre-label | any | Refused with `UnsupportedPrompt`: they answer points, not words (`test_prelabel.py`) | - |
| Any family | batch pre-label | browser | Not offered: pre-label is server-side only | - |
| Stand-in `visionset/stub-segmenter` | point suggest | cpu | End to end through the server routes and editor | It is not a model |

The remote row's loopback server is a stand-in for the contract, not for any particular provider.
Timings and sizes quoted on this page are one-time measurements unless a test or script is named.

### Real inference, on demand

`scripts/verify_real_inference.py` runs one released checkpoint of each model implementation
through an installed wheel. It is not part of CI, and it refuses to start when `HF_HUB_OFFLINE` is
set. For each model it makes a new workspace, and then:

1. creates connections at the pinned revision that `visionset inference providers` offers, then
   downloads them and checks their integrity with the installed `visionset` command;
2. ingests the fixture and runs the model through the public SDK (`suggest` or `detect`). Grounding
   DINO also pre-labels a two-image batch with `visionset batch pre-label`;
3. accepts each proposal as a `provenance="model"` label, takes every asset through review to
   `accepted`, publishes a release and verifies it;
4. reads the manifest back and checks that every label is `model` with the expected `model_ref`
   (`model_id@revision`) and a confidence in `[0, 1]`.

The fixture is the EfficientSAM parity image (`scripts/browser_models/efficientsam/fixture.py`),
512 x 384, together with its transpose at 384 x 512. Each image has a rectangle and a circle with
hard edges. A swapped width and height lands a proposal on the wrong pixels, so it cannot pass the
IoU floor. Each point model gets one click inside each region. It passes when it proposes a polygon,
the polygon has IoU at least 0.8 with the region, and `model_ref` names the pinned revision.
Grounding DINO is asked for each region by its class name. Its best box must reach IoU 0.5 with
the region's extent. The script writes no media into the repository. It saves one JSON record per
model with the versions, device, revision, commands, timings and metrics. Secrets are not recorded.

```bash
bash scripts/build_dist.sh
wheel="dist/visionset-$(cat VERSION)-py3-none-any.whl"
uv venv --python 3.12 /path/to/venv
uv export --locked --no-emit-project --no-dev --no-hashes -o constraints.txt
bash scripts/cooldown.sh uv pip install --python /path/to/venv -c constraints.txt "$wheel"
TMPDIR=/a/disk/with/4GB python scripts/verify_real_inference.py \
    --out evidence --devices cpu,cuda,cuda:1 --wheel "$wheel" \
    --detection-image fixture
```

`python` in the last command is the new environment's interpreter, so activate it first. SAM 3
needs `HF_TOKEN` set to a token whose account has been granted access to `facebook/sam3`. The
script reads it from the environment and never records it. Each device in `--devices` gets its own
connection, project and release in the same workspace.

**Recorded run, 2026-12-01.** Wheel `visionset-0.0.1b6`, SHA-256 `18f64af5…ce931cfc`, built from
`aa45e1be`. Python 3.12.12, torch 2.15.0+cu132, transformers 5.24.1, huggingface_hub 2.5.0, on Linux
x86_64 with two GPUs: torch numbered an NVIDIA GeForce RTX 4070 (12 GB) as `cuda` and an NVIDIA
GeForce RTX 5070 Ti (16 GB) as `cuda:1`. Every connection ran in fp32. The IoU values are for these
clicks: rectangle on the landscape image, circle on the landscape image, rectangle on the portrait
image. The seconds are for the first click, which includes loading the model, and then for the
second click on the same image. Peak GPU memory is what torch allocated in the process.

| Model, revision | Licence and access | Device | Result |
| --- | --- | --- | --- |
| `Zigeng/SlimSAM-uniform-77` @ `79c09c1c` | Apache-2.0, open | cpu, cuda, cuda:1 | Pass on all three. IoU 0.989, 0.991, 0.995; confidence 0.997 to 1.0. cpu 3.4 s, then 0.04 s; cuda 0.9 s, then 0.01 s; cuda:1 0.7 s, then 0.01 s. Peak 2,566 MiB |
| `facebook/sam2.1-hiera-tiny` @ `de431c40` | Apache-2.0, open | cpu, cuda, cuda:1 | Pass on all three. IoU 0.994, 0.988, 0.989; confidence 0.988 to 0.989. cpu 2.1 s, then 0.22 s; cuda 0.27 s, then 0.01 s; cuda:1 0.14 s, then 0.01 s. Peak 502 MiB |
| `facebook/sam3` @ `3c879f39` | SAM License (`other` on the model card), gated with manual approval; `HF_TOKEN` | cpu, cuda, cuda:1 | Pass on all three. Access was granted to the token's account, and the download took 498 s. IoU 0.986, 0.989, 0.987; confidence 0.985 to 0.990. cpu 11.9 s, then 0.07 s; cuda 0.85 s, then 0.02 s; cuda:1 0.72 s, then 0.01 s. Peak 2,158 to 2,222 MiB |
| `IDEA-Research/grounding-dino-tiny` @ `a2bb814d` | Apache-2.0, open | cpu, cuda, cuda:1 | Pass on all three on the synthetic fixture. Detection: best box IoU 0.984 (rectangle), 0.984 (circle) and 0.983 (portrait rectangle); top confidence 0.72 to 0.93; the first ask took 3.6 s on cpu and 0.6 s on cuda. Pre-labeling the two-image batch wrote 4 labels with the same IoU, in 9.7 s on cpu, 4.5 s on cuda and 4.4 s on cuda:1. Peak 1,743 to 1,916 MiB. The labels were reviewed, accepted and released |
| EfficientSAM-Ti browser graphs (`b19782d0…`, `843761ca…`) | Code Apache-2.0; no separate weights licence (see above) | Chromium, WebAssembly | Pass. `pnpm --filter @visionset/browser-inference test:browser` with `VISIONSET_REQUIRE_BROWSER_MODELS=1`: 17 tests, 11 of them in `efficientSam.spec.ts`. The browser matched the Python reference mask for every case (SHA-256), and confidence differed by at most 1.8e-7. Encoding took 5.9 s and a decode 0.11 to 0.13 s. `browserSuggestion.spec.ts`: 12 tests in the editor with `VISIONSET_LIVE_MODEL_SMOKE=1`, including the live download of the 41.3 MB from `models.robomous.ai`. The first activation took 5.0 s, and reactivating after a reload took 0.7 s with no second download |

Every release in the run verified, and its manifest carried `provenance` `model`, the expected
`model_ref` and a confidence on every label. The download time on `cuda` and `cuda:1` was a cache
hit, because those connections shared the workspace cache with the `cpu` one.

**Grounding DINO on a photograph.** The same script ran it on `coffee.png` from scikit-image
v0.24.0 (`skimage/data/coffee.png`, SHA-256 `cc02f8ca…`, CC0 by Rachel Michetti, 600 x 400) and its
transpose, asking for `cup`, on cpu and cuda, from a wheel built at `2ea6ee7a` (SHA-256
`2b8503c8…`):

```bash
python scripts/verify_real_inference.py --out evidence --models grounding-dino --devices cpu,cuda \
    --wheel dist/visionset-0.0.1b6-py3-none-any.whl --detection-image coffee.png \
    --detection-licence "CC0, Rachel Michetti, scikit-image v0.24.0" --detection-phrase cup
```

Both devices passed. Each image got one candidate: confidence 0.90 on the photograph, with the box
x 171.2, y 16.6, 238.4 x 291.3, and 0.69 on the transpose, with the box x 17.4, y 170.2, 291.1 x
242.5. That is the same box with its axes swapped, within 4 pixels. Drawn on the photograph, the box
encloses the cup. The pre-label wrote one label per image, in 10.7 s on cpu and 4.6 s on cuda, and
the release verified. The script has no answer key for a photograph, so it checks that a box exists
and lies inside the image. The script does not measure detection quality.

**RF-DETR on photographs, 2026-12-04.** The script ran each RF-DETR checkpoint on `coffee.png`
(as above, from scikit-image v0.25.2) and its transpose, asking for the class `cup`, from a wheel
built at this change with `uv build --wheel` (no UI bundle, which inference does not read) and
installed with the locked constraints: Python 3.12.12, torch 2.15.0+cu132, transformers 5.24.1, the
same two GPUs. Every connection ran in fp32 and every run passed: three files downloaded and
integrity-checked, one proposal accepted with `inference accept --only`, one label pre-labeled on
the transpose, reviewed, released and verified with the pinned `model_ref` on both labels. The
box is x, y, width, height on the photograph; the seconds are `inference propose`, a fresh process
that loads the model.

| Model, revision | Device | Photograph | Transpose | Propose |
| --- | --- | --- | --- | --- |
| `Roboflow/rf-detr-nano` @ `9f201577` | cpu, cuda, cuda:1 | 0.942, 170.9, 16.2, 239.1 x 294.3 | 0.960, 15.9, 172.6, 293.1 x 240.7 | 4.1 s, 5.4 s, 6.3 s |
| `Roboflow/rf-detr-small` @ `3bdc4650` | cuda | 0.946, 170.7, 17.2, 238.0 x 293.1 | 0.945, 16.2, 172.1, 292.4 x 240.9 | 4.1 s |
| `Roboflow/rf-detr-medium` @ `1b5b6724` | cuda | 0.950, 171.4, 17.1, 236.1 x 294.2 | 0.911, 17.3, 170.7, 292.5 x 239.0 | 4.0 s |
| `Roboflow/rf-detr-large` @ `f62f7dd5` | cpu, cuda, cuda:1 | 0.943, 170.7, 16.5, 237.0 x 292.6 | 0.960, 17.5, 171.6, 292.2 x 243.8 | 4.6 s, 4.2 s, 4.2 s |

The transpose's box is the photograph's with its axes swapped, within 4 pixels, which a swapped
width and height in the per-axis scaling could not produce. The same day, from the source tree,
every checkpoint ran on five photographs - `astronaut.png` (NASA, public domain), `chelsea.png`
(CC0) and `coffee.png` from scikit-image, Matplotlib's `grace_hopper.jpg` (public domain), and the
model card's own example, COCO val2017 `000000039769` - on `cuda` and `cuda:1` in fp32, `cuda:1`
in fp16, and nano and large on cpu. Each found the person, cat, cup, tie, both cats and both
remotes, and drawn on the pictures every box lands on its object. A warm forward and
post-process took 9.5 to 13.5 ms (nano) and 15.4 to 24.7 ms (large) on the GPUs, 96 to 103 ms and
311 to 317 ms on the cpu; peak GPU memory 141 MiB (nano) to 211 MiB (large) in fp32, 73 to 113 MiB
in fp16. fp16 answered within 0.01 in confidence and 1 pixel of fp32 for nano. A full
CLI flow ran with nano on `cuda`: a project with eight classes (one `Tie`, one `traffic_light`,
one `rectangle`), the five photographs ingested, four of five proposals on the COCO image accepted
with `inference accept --only` (the couch, at 0.38, was not), `batch pre-label` on the other four
(5 labels in 4.0 s), review to `accepted`, `batch finish --promote`, a release of 9 labels that
verified, and `coco` and `yolo` exports whose boxes matched the stored labels. A schema naming no
COCO category, `--prompt text_detect`, `--task segment` and `--geometry polygon` were each refused
with a code and wrote nothing, and a typed-in `Roboflow/rf-detr-seg-nano` was refused with
`INFERENCE_CONNECTION_NOT_RUNNABLE` before it loaded; that build had no segmentation
family. Peak GPU memory is not in the script's
records for RF-DETR, because its model runs in the `visionset` subprocesses. Not compared: parity
with the upstream `rfdetr` package's own checkpoints and predictor.

**RF-DETR-Seg on photographs, 2026-12-04.** The script ran each RF-DETR-Seg checkpoint on
`coffee.png` (SHA-256 `cc02f8ca…`, as above) and its transpose, asking for the class `cup`, on
`cpu`, `cuda` (RTX 4070) and `cuda:1` (RTX 5070 Ti), from a wheel built at this change with
`uv build --wheel` and installed with the locked constraints: Python 3.12.12, torch 2.15.0+cu132,
transformers 5.24.1, huggingface_hub 2.5.0. Every connection ran in fp32 and all 18 runs passed:
three files downloaded and integrity-checked, one mask proposal accepted with
`inference accept --only`, one mask pre-labeled on the transpose, reviewed, released and verified
with the pinned `model_ref` on every label. The mask's area and enclosing box (x, y, width,
height) are on the photograph, from the `cuda` run; the transpose IoU is the transpose's best
mask, transposed back, against the photograph's; the seconds are `inference propose`, a fresh
process that loads the model, on cpu, cuda and cuda:1.

| Model, revision | Download | Photograph | Transpose IoU | Propose |
| --- | --- | --- | --- | --- |
| `Roboflow/rf-detr-seg-nano` @ `472badbc` | 134.4 MB | 0.959, 51,118 px, 173, 18, 239 x 291 | 0.943 | 5.4 s, 4.2 s, 4.3 s |
| `Roboflow/rf-detr-seg-small` @ `f4dbd7b1` | 134.9 MB | 0.959, 51,055 px, 173, 18, 239 x 291 | 0.973 | 3.4 s, 4.2 s, 4.2 s |
| `Roboflow/rf-detr-seg-medium` @ `f9bac6ed` | 142.9 MB | 0.968, 51,013 px, 174, 18, 234 x 290 | 0.943 | 3.7 s, 4.1 s, 4.2 s |
| `Roboflow/rf-detr-seg-large` @ `ae012d51` | 144.9 MB | 0.966, 50,876 px, 173, 18, 235 x 290 | 0.958 | 3.6 s, 4.1 s, 4.2 s |
| `Roboflow/rf-detr-seg-xlarge` @ `f8279a8b` | 152.5 MB | 0.959, 50,898 px, 173, 18, 235 x 289 | 0.976 | 3.9 s, 4.1 s, 4.4 s |
| `Roboflow/rf-detr-seg-xxlarge` @ `4a183fe0` | 154.7 MB | 0.957, 50,866 px, 173, 18, 235 x 289 | 0.949 | 4.3 s, 4.2 s, 4.7 s |

The same day, from the source tree, every checkpoint ran through `inference propose` on four COCO
val2017 photographs - `000000039769` (two cats, two remotes), `000000000785` (a skier),
`000000000139` (a living room) and `000000001000` (a group of fourteen children) - and on a copy
of `000000039769` stored rotated with EXIF orientation 6; nano, small and large on `cuda`, medium,
xlarge and xxlarge on `cuda:1`, all fp32, at the default floor of 0.35. Every mask of every
proposal was decoded independently with pycocotools and compared with transformers' own
`post_process_instance_segmentation(..., return_binary_maps=True)` on the same picture, filtered
to the asked classes: IoU 1.0 for every one of 207 proposals, and no reference instance unmatched.
Proposals per picture were 4 to 5, 2, 8 to 9 and 14 to 15; each child is its own instance,
overlapping instances (a child and the racket held in front of them) both keep the shared pixels,
and drawn on the pictures every mask lands on its object. The EXIF copy was measured as 640 x 480
and its masks matched the upright picture's at IoU 0.989 to 0.997 (the copy was re-encoded).
fp16 nano on `cuda:1` matched fp32 at mask IoU 0.982 or more and within 0.009 in confidence, and
dropped one instance that fp32 scored 0.354. A warm forward pass took 10.5 ms (nano) to 28 ms
(2xlarge) on the GPUs.

A full CLI flow ran with nano on `cuda`: a project with ten mask classes, the five pictures
ingested, three of four proposals on `000000039769` accepted with `inference accept --only` and
read back byte for byte, `batch pre-label` on the rest (29 masks in 4.2 s), one pre-labeled mask
corrected through `annotation update` with a hole cut and a separate piece added, which read back
pixel for pixel and decoded identically in the editor's `decodeMask` (which re-encoded it to the
same counts), review to `accepted`, `batch finish --promote`, a release of 32 masks that verified,
and a `coco` export. pycocotools decoded all 32 exported segmentations pixel for pixel equal to
the stored masks, with `area` the pixel count, `bbox` the enclosing box, `iscrowd` 0, image sizes
and category ids matching the schema, 2 masks with holes and 9 in more than one piece preserved.
Two assets marked as touched, one with accepted proposals moved to `annotated` and one with the
corrected mask, were left byte for byte unchanged by a `batch pre-label --replace-model-labels`. Refused before
any weights loaded, writing nothing: `--task detect`, `--geometry polygon`, `--geometry bbox`,
`--prompt text_detect` and `--prompt point_suggest` on `propose` and `batch pre-label`, and a
schema whose classes admit only `bbox` or only `polygon` (`SCHEMA_HAS_NO_DETECTABLE_CLASS`). A
schema naming no COCO category was refused with `UNSUPPORTED_PROMPT` once the vocabulary was read.
With one byte of `model.safetensors` flipped in a separate cache, `check-integrity` answered
`WEIGHTS_DAMAGED` and set the connection back to not set up, and `download --repair` restored it.
Not compared: parity with the upstream `rfdetr` package's own checkpoints and predictor; mask
quality against an answer key.

**D-FINE on photographs, 2026-12-06.** The script ran each D-FINE checkpoint on `coffee.png`
(SHA-256 `cc02f8ca…`, as above) and its transpose, asking for the class `cup`, on `cpu`, `cuda`
(RTX 4070) and `cuda:1` (RTX 5070 Ti), from a wheel built at this change with `uv build --wheel`
(SHA-256 `06c16a26…`) and installed with the locked constraints: Python 3.12.12, torch
2.15.0+cu132, transformers 5.26.0, huggingface_hub 2.5.0. Every connection ran in fp32 and all
12 runs passed: three files downloaded into an empty cache and integrity-checked, one proposal
accepted with `inference accept --only`, the transpose pre-labeled, reviewed, released and
verified with the pinned `model_ref` on every label. The box is x, y, width, height on the
photograph, from the `cuda` run; the seconds are `inference propose`, a fresh process that loads
the model, on cpu, cuda and cuda:1, while the other device's runs shared the machine.

| Model, revision | Download | Photograph | Transpose, best `cup` | Propose |
| --- | --- | --- | --- | --- |
| `ustc-community/dfine-small-coco` @ `f79e65b5` | 41.5 MB | 0.913, 170.7, 16.5, 252.1 x 296.6 | 0.809, 16.9, 171.4, 296.1 x 249.7 | 23.7 s, 14.1 s, 9.5 s |
| `ustc-community/dfine-medium-coco` @ `4ab9f5e4` | 78.7 MB | 0.957, 171.1, 16.9, 246.3 x 293.5 | 0.704, 16.7, 171.6, 220.7 x 238.6 | 20.9 s, 8.7 s, 7.5 s |
| `ustc-community/dfine-large-coco` @ `aa8f8211` | 125.6 MB | 0.969, 171.2, 16.9, 237.7 x 294.5 | 0.829, 16.9, 172.4, 195.9 x 239.0 | 6.6 s, 4.7 s, 9.3 s |
| `ustc-community/dfine-xlarge-coco` @ `ea4f6be7` | 251.6 MB | 0.969, 171.1, 16.7, 238.3 x 292.8 | 0.964, 16.8, 170.9, 292.1 x 241.4 | 20.7 s, 10.3 s, 9.2 s |

Small's and xlarge's transpose box is the photograph's with its axes swapped, within 3.1 pixels.
Medium and large drew a shorter box on the transpose; transformers' own post-processing of the
same forward pass draws the same box, to 2.2e-5 px, so that is what those models answer for the
turned picture, not a coordinate mapping. The same day, from the source tree, every checkpoint ran
on three photographs - COCO val2017 `000000039769` (the model card's example), `coffee.png` and
Matplotlib's `grace_hopper.jpg` (public domain) - on both GPUs in fp32, asked for all 80 classes
at a floor of 0.3, and was compared with `AutoImageProcessor` plus `DFineForObjectDetection` and
`post_process_object_detection(..., target_sizes=...)` on the same picture: the same detections in
the same order, scores equal, boxes within 3.1e-5 px. Each found the two cats and two remotes, the
cup, and the person and tie; the processor turned every picture, 640 x 480, 600 x 400 and 512 x
600, into a 640 x 640 input. On the CPU the small checkpoint's logits for the model card's image
matched the expected values the transformers conversion script checks within 3.3e-5; on the GPUs
they differed by up to 0.037 while every detection stayed the same.

A full CLI flow ran with small on `cuda:1` in a throwaway workspace: `inference providers` listed
the four curated checkpoints as admitted with the one offer `(detect, class_list, {bbox})`; a
project with eight box classes (`cat`, `remote`, `sofa`, `couch`, `Person`, `tie`, `cup`,
`rectangle`) and the three photographs ingested; `inference plan` named all eight as asked, in
`bbox`; `inference propose` on the COCO image proposed two cats, two remotes and the sofa and
wrote nothing; the cats and remotes were accepted with `inference accept --only` (the sofa was
not); and `batch pre-label` labeled the other two pictures (the cup; the person and tie) in 5.0 s.
No `couch` was ever proposed, because the head spells it `sofa`. Refused with a code and writing
nothing: `--task segment` (`UNSUPPORTED_TASK`), `--geometry polygon` (`GEOMETRY_NOT_PRODUCED`) and
`--prompt text_detect` (`UNSUPPORTED_PROMPT`) on both `propose` and `batch pre-label`, before any
weights loaded, and a schema whose only class admits `polygon` (`SCHEMA_HAS_NO_DETECTABLE_CLASS`).
A schema naming no COCO class was refused with `UNSUPPORTED_PROMPT` once the vocabulary was read.
Not compared: parity with the upstream `Peterande/D-FINE` code and its `.pth` checkpoints; fp16.

**SigLIP 2 on photographs, 2026-12-05.** The script ran `google/siglip2-base-patch16-224` @
`75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2` with `--classification-key` on six COCO val2017
photographs (139, 285, 632, 724, 1000 and 39769), over a schema of 14 classes of which each
photograph shows some and `dog`, `bicycle`, `airplane`, `violin` and `giraffe` none (9 are shown).
It ran on `cpu`, an RTX 4070 and an RTX 5070 Ti, in fp32, on Python 3.13.12, torch 2.15.0+cu132 and
transformers 5.24.1, and every run passed. On every device:

- `detect`, `segment` and `bbox`-only requests were refused with `UNSUPPORTED_TASK` or
  `GEOMETRY_NOT_PRODUCED` before any weights loaded.
- Every photograph's top label was one it shows: a television 0.0080, a bear 0.405, a bed 0.0186, a
  stop sign 0.961, a tennis racket 0.0024 and a cat 0.0063. No absent class scored above 3.9e-5.
- At a floor of 0.001, 8 tags were written; at 0.3 only the bear and the stop sign. `single_label`
  answered the top class or nothing.
- Four spellings of each label were tagged once.
- A second runner reproduced the scores exactly. CUDA differed from the CPU by at most 1e-6 on one
  GPU and 1.6e-4 on the other; fp16 differed from fp32 by at most 0.0074, with the same top labels.
- `batch pre-label --task classify` wrote exactly the tags the runner returned, and the release
  verified with the pinned `model_ref`.

Not measured: recall. A person in photograph 1000 scored 0.0001, and the refrigerator in photograph
139 stayed untagged at 0.001. The answer key was written by the engineer who ran the check, and each
photograph's COCO licence was not recorded individually.

**SigLIP 2 as ONNX graphs: a feasibility check, 2026-12-05.** Nothing ONNX ships in the product, and
no browser runtime was built; that work belongs to
[#1486](https://github.com/Robomous/VisionSet/issues/1486). The same checkpoint and photographs
were exported to ONNX in a throwaway environment and compared with PyTorch fp32 on the CPU, with
tokenization and image preprocessing left in Python. Observations only:

- Both exporters worked: `torch.onnx.export` with `dynamo=True` (opset 20) and the legacy
  TorchScript one (opset 18, deprecated in this torch). The image graph is 372.9 MB and the text
  graph 1130.6 MB, each a single file under the 2 GB protobuf limit, with a dynamic batch axis and a
  fixed 64-token sequence. Attention exports as plain `MatMul` and `Softmax`.
- The text encoder is 75% of the total, and about 786 MB of its 1.13 GB is the 256k-token
  embedding table.

| Variant | Execution provider | Largest score difference | Top class agrees |
| --- | --- | --- | --- |
| fp32, dynamo | CPU | 9.5e-7 | 6 of 6 |
| fp32, dynamo | CUDA | 4.1e-4 | 6 of 6 |
| fp32, legacy | CPU | 1.4e-6 | 6 of 6 |
| fp32, legacy | CUDA | 4.8e-5 | 6 of 6 |
| fp16 | CPU | 5.9e-4 | 6 of 6 |
| fp16 | CUDA | 2.2e-4 | 6 of 6 |
| int8, `quantize_dynamic` | CPU | 0.81 | 5 of 6 |

fp16 halves the sizes (187.1 MB and 566.0 MB). Naive dynamic int8 is not usable: image embeddings
fall to a cosine of 0.60 against the reference, and one top class changes; static or calibrated
quantization was not tried. What this does not settle: the tokenizer is the 34 MB Gemma
SentencePiece one and stayed in Python, with no JavaScript tokenizer checked for token-for-token
parity; the image preprocessing (bilinear resize to 224 x 224 without keeping the aspect ratio,
mean and standard deviation 0.5) was not ported, so a browser resize's effect on the scores is
unmeasured; the score head `sigmoid(exp(logit_scale) * cos + logit_bias)` lies outside the graphs,
so both constants must ship with the model; and `onnxruntime-web` (WebAssembly or WebGPU), a browser
memory ceiling and graph fusion passes were not run.

**A GPU number past the last one.** On the same machine, a SlimSAM connection on `cuda:2` with the
`aa45e1be` wheel failed on its first suggestion with torch's `AcceleratorError: CUDA error: invalid
device ordinal`. That is fixed: device resolution now counts the GPUs, so with the `2ea6ee7a` wheel
the same connection logged the fallback warning, ran on the CPU and passed. `cuda:1` still ran on
its GPU. That CPU fallback has since been removed: the same connection is now refused as
`INFERENCE_DEVICE_UNAVAILABLE`.

**The browser graphs are pinned by hash, not rebuilt identically.** A fresh `export.py` with the
locked `browser-models` group (torch 2.15.0, onnx 1.23.2) wrote graphs of the same sizes as the
published ones but with different SHA-256s; the published graphs were built with torch 2.14.0 and onnx
1.22.0. `parity.py` passed on the fresh graphs and wrote a `reference.json` with the same masks and
confidences. The browser runs above used the published graphs, which match the registry.

**OWLv2 and OWL-ViT on photographs, 2026-12-05.** The script ran
`google/owlv2-base-patch16-ensemble` @ `cfd3195ba4ea9592eec887ded089f4c08eff231d` and
`google/owlvit-base-patch32` @ `cbc355fb364588351c5d51c7f74465e8e7ec6f72` on COCO val2017
`000000039769` (640 x 480, two cats and two remotes) and its transpose, asking for `cat`, with
`--detection-absent giraffe` and `--detection-floor 0.2`, on `cpu`, `cuda` (RTX 4070) and `cuda:1`
(RTX 5070 Ti), from a wheel built at this change with `uv build --wheel` and installed with the
locked constraints: Python 3.13.12, torch 2.15.0+cu132, transformers 5.24.1. Every connection ran
in fp32 and all six runs passed: 8 and 7 files downloaded and integrity-checked, both cats found
on both images, `giraffe` answered with no candidate on every image, two labels pre-labeled per
image, reviewed, released and verified with the pinned `model_ref`. The box is x, y, width,
height; the seconds are a warm interactive detection on `cuda:1`; memory is peak allocated.

| Model | Photograph, top cat | Transpose, top cat | Warm detect | Peak memory |
| --- | --- | --- | --- | --- |
| OWLv2 base | 0.68, 6.6, 51.3, 322.8 x 425.7 | 0.65, 55.3, 6.7, 422.2 x 311.8 | 0.09 s (cpu 2.2 s) | 771 MiB |
| OWL-ViT base | 0.29, 325.0, 20.4, 315.0 x 352.8 | 0.64, 53.8, 3.5, 421.8 x 296.1 | 0.03 s (cpu 0.28 s) | 620 MiB |

OWLv2's transpose box is the photograph's with its axes swapped, within 11 pixels, on a picture
padded at the bottom in one orientation and at the right in the other; scaling by the picture's
own sides instead of the padded square would have shrunk it by a quarter on one axis. The second
cat scored 0.62 (OWLv2) and 0.25 (OWL-ViT). The same day, from the source tree, both ran on
`coffee.png` and COCO `000000000785` (a skier): OWLv2 found the cup at 0.45 and the person at
0.37, OWL-ViT the person at 0.33 and the cup below 0.1; boxes matched transformers' own
`post_process_object_detection` to the decimal before clipping. fp16 on `cuda:1` answered within
0.01 in confidence of fp32, and within 1 pixel except one OWLv2 cat box whose width changed by
10.5 pixels. A
full CLI flow ran with each on a throwaway workspace (OWLv2 on `cuda:1`, OWL-ViT on `cuda`) at a
floor of 0.2: a schema of `cat`, `remote_control`, `Person`, `cup` and `giraffe`, three
photographs ingested, `inference propose` on the cats with the proposals accepted through
`inference accept --only`, `batch pre-label` on the rest, `annotation list` reading every label
back from a fresh process, review to `accepted`, `batch finish --promote`, `release publish` and
`release verify`, and `coco` and `ultralytics` exports. OWLv2 wrote 6 labels and OWL-ViT 4;
neither wrote a `giraffe`. Every COCO `bbox` equalled its stored label to the four decimals COCO
writes (largest difference 4.9e-5 px), and every YOLO line, scaled back to pixels, to within
6.4e-4 px. `--task segment` was refused before a model loaded. Not compared: parity with Google's
own scenic implementation; image-guided detection.

**UperNet ConvNeXt on photographs, 2026-12-06.** The script ran
`openmmlab/upernet-convnext-tiny` @ `876ffc56b819a829448f7e81e9f8606deef6fb65` and
`openmmlab/upernet-convnext-base` @ `13a9c410ff779f25236a8d24802d2742e4694e9c` on COCO val2017
`000000000139` (640 x 426, a living room) and its transpose, with the phrase `wall` and the
classes `floor`, `ceiling`, `windowpane`, `person`, `television_receiver` and `unicorn`, on
`cpu`, `cuda` (RTX 4070) and `cuda:1` (RTX 5070 Ti). It used a wheel built at this change with
`uv build --wheel` and installed with the locked constraints: Python 3.13.12, torch
2.15.0+cu132, transformers 5.26.0. Every connection ran in fp32 and all six runs passed. Exactly
the manifest's three files were checked. Five masks were proposed on the photograph and the wall
was accepted. The transpose was pre-labeled with 5 masks (tiny) or 4 (base), reviewed, released
and verified with the pinned `model_ref`. On every picture each class had at most one mask, at the
picture's size, and no pixel was in two masks.

| Model | Proposed on the photograph: confidence, pixels | Propose (cpu, cuda, cuda:1) |
| --- | --- | --- |
| tiny | wall 0.85, 93,143; floor 0.93, 48,043; ceiling 0.92, 23,533; windowpane 0.77, 19,653; television receiver 0.98, 13,110 | 13.6 s, 9.1 s, 8.5 s |
| base | wall 0.88, 88,374; floor 0.94, 48,724; ceiling 0.93, 21,300; windowpane 0.81, 22,021; television receiver 0.94, 14,046 | 14.2 s, 12.5 s, 7.9 s |

Neither model's top category for any pixel was `person`, so the woman in the picture got no mask.
`unicorn`, which ADE20K does not name, got nothing. The wall's agreement with the transpose's wall, transposed back, was IoU 0.31 (tiny) and
0.32 (base). That is recorded but not held to a floor: a scene parser labels a room turned on its
side differently. The coordinate mapping was checked in a different way. The same day, from the
source tree, each checkpoint ran on `000000000139`, `000000000632` (a bedroom, 640 x 483) and
`000000000724` (a street, 375 x 500) with all 150 labels asked. Every pixel was owned exactly once,
and the label map equalled `transformers`' `post_process_semantic_segmentation` at the picture's
size on every pixel. Tiny ran on the RTX 4070, base on the RTX 5070 Ti, and tiny on cpu for the
street. A warm call took 41 to 58 ms on the GPUs and about 1 s on cpu, at a peak of 931 MiB (tiny)
and 1,163 MiB (base). Drawn over the
pictures, the masks land on the walls, floors, windows, beds, road, sky and trees. The pictures are
COCO images under the COCO terms of use, and none is committed. Not compared: parity with
mmsegmentation's own inference; mask quality against an ADE20K answer key; fp16.

**UperNet ConvNeXt tiny as an ONNX graph: a feasibility check, 2026-12-06.** Nothing ONNX ships,
and no browser runtime was built; browser execution is
[#1587](https://github.com/Robomous/VisionSet/issues/1587)'s. The checkpoint was exported on CPU in
a throwaway environment (onnx 1.23.2, onnxruntime 1.29.0, onnxscript 0.7.2, the versions
`uv.lock` pins). Observations only:

- `torch.onnx.export` with `dynamo=True` worked: opset 20, a 238 MB fp32 graph with external data,
  a fixed 1 x 3 x 512 x 512 input and plain operators (`Conv`, `LayerNormalization`, `Gelu`,
  `Resize`, `AveragePool`, `MatMul`). The legacy TorchScript exporter failed on the pyramid
  pooling module's `adaptive_avg_pool2d`, whose 3- and 6-cell outputs do not divide the 16-cell
  feature map.
- On the CPU execution provider, against PyTorch fp32 on the three photographs above, the largest
  logit difference was 5.3e-5, and the label map at the picture's size agreed on every pixel. A
  forward pass took 1.1 s.
- The graph's output is the full 150 x 512 x 512 logit tensor, 157 MB of float32 per picture.
  A browser port would want the argmax, or a smaller logit map, in the graph. fp16, quantization,
  WebGPU and `onnxruntime-web` were not tried.

**Detection-based tracking with D-FINE, 2026-12-07.** `scripts/verify_real_tracking.py` ran
`ustc-community/dfine-small-coco` at `f79e65b5` (Apache-2.0, COCO-only) over an eight-frame
440 x 300 clip panned across `coffee.png` (scikit-image, CC0, SHA-256 `cc02f8ca…`), the window
moving 20 pixels a frame, with position 6 repeating position 3's bytes. It ran on cpu and cuda
(an RTX 4070), Python 3.13.12, torch 2.15.0+cu132, transformers 5.26.0, from a source checkout,
with `iou_threshold` 0.3, `max_gap` 1 and a floor of 0.5:

```bash
python scripts/verify_real_tracking.py --photo coffee.png \
    --photo-licence "CC0, Rachel Michetti, scikit-image" --phrase cup --out evidence --devices cpu,cuda
```

Both devices passed every check. The three files downloaded and verified. One `cup` track
covered all eight positions, its box moving from x 170.4 to x 30.6 with the pan, at confidence
0.54 to 0.89. Positions 3 and 6 were one asset with two occurrences, two box ids and the same box.
Two proposals over the same range were equal, ids included. Accepting wrote eight labels and one
track with eight observations, and accepting again wrote nothing. A proposal took 2.9 s and then
0.8 s on cpu, and 1.3 s and then 0.1 s on cuda. The detector also answered a second, shorter box
on the same cup in six frames, which became a second track: association does not suppress
duplicates. No answer key was used, so this proves the workflow, the occurrence identity and
the determinism. It does not prove tracking quality.

**RTMPose behind D-FINE on photographs, 2026-12-07.** `verify_real_inference.py --models rtmpose-m
--devices cpu,cuda` ran from a wheel built from this change, in a fresh environment with an empty
Hugging Face cache and no pose weights on disk, on two photographs of people (Ultralytics sample
assets: `zidane.jpg`, 1280 x 720, and `bus.jpg`) and their transposes. D-FINE small asked for
`person`, and RTMPose-m @ `1a921cb472a6` estimated each box. The ONNX file was downloaded from
`https://models.robomous.ai/models/rtmpose-m-coco-256x192/1a921cb472a6/` and its SHA-256, read
with `sha256sum`, matched the manifest. ONNX Runtime 1.29.0 ran it from `onnxruntime-gpu[cuda,cudnn]`,
on the CPU provider for `cpu` and on an RTX 5070 Ti and an RTX 4070 for `cuda`. On `zidane.jpg`
every device proposed three people on the photograph and one on the transpose, and on `bus.jpg`
five and two. All four poses of the first and all seven of the second were accepted, released and
verified. The script does not export; the exports are tested in `test_coco_keypoints.py` and
`test_yolo_pose.py`. The CUDA runs were not compared against an answer key, and a CPU build
installed alone was refused on `cuda` with `INFERENCE_DEVICE_UNAVAILABLE` in an earlier run of the
same script. The detector found fewer people on a transpose, so the two orientations' joints were
not compared one to one.

**What this does not verify.** Detection quality: Grounding DINO ran on one photograph and one
phrase, RF-DETR on five photographs, D-FINE on three, OWLv2 and OWL-ViT on three; RF-DETR-Seg's and UperNet's masks were checked against the library's
own post-processing, not against an answer key, and SigLIP 2's tags were checked for consistency, not for recall. Tracking ran on one panned photograph with no answer key, so no tracking metric was measured. Also unverified: fp16 (except RF-DETR's and
RF-DETR-Seg nano's), `mps`, the larger checkpoint of each family, a real hosted HTTP
endpoint, WebGPU beyond one NVIDIA adapter, and MobileSAM and
EfficientViT-SAM-L0 in the browser. An earlier run found a fault in a test. In
`browserSuggestion.spec.ts`, the storage-refusal scenario waited for an exact "Ready", but a model
kept only for the session shows "Ready, not saved". CI skips that file, so the failure had gone
unnoticed. The spec is fixed (#1427).

### Lightweight promptable alternatives, evaluated

[#1501](https://github.com/Robomous/VisionSet/issues/1501) asked whether EfficientSAM-Ti, EfficientSAM-S or
MobileSAM should join SlimSAM and SAM 2.1 tiny as backend point-prompt providers. **None was added.** This is
an evaluation outcome, not new inference support: no provider, manifest or catalog entry changed. The
verdicts are in [model admission](architecture/backend/model-admission.md#verdicts-recorded-today).

Measured on 2026-12-07 with `scripts/benchmark_promptable_candidates.py` (the script sets itself up with
pinned clones and SHA-256-checked weights, and reads SlimSAM and SAM 2.1 from the local cache). Python 3.13.12,
torch 2.15.0+cu132, torchvision 0.29.2, timm 1.0.31, an i7-12700K with 12 torch threads, and an RTX 4070 as
`cuda`, all in fp32. One positive point on a 640 x 480 image, 1024 long side for every model, medians of 15
(encode) and 30 (decode) runs after two warm-ups; the host was shared (load average 7 to 11), and CPU encode
medians repeated within about 5%. The candidates were run from the pinned upstream code
(`yformer/EfficientSAM@d525f622`, `ChaoningZhang/MobileSAM@f706ad9c`), the served models through the same
selection rule as `sam_provider` (highest predicted IoU of three).

| | EfficientSAM-Ti | EfficientSAM-S | MobileSAM | SlimSAM-77 | SAM 2.1 tiny |
| --- | --- | --- | --- | --- | --- |
| Weights on disk | 41.0 MB | 105.7 MB | 40.7 MB | 38.9 MB | 155.9 MB |
| Parameters, total / encoder | 10.2 M / 6.2 M | 26.4 M / 22.4 M | 10.1 M / 6.1 M | 9.7 M / 5.7 M | 31.4 M / 27.2 M |
| Cold load, weights to ready | 0.08 s | 0.15 s | 0.13 s | 0.92 s | 0.93 s |
| CPU encode, median | 1141 ms | 2440 ms | **429 ms** | 915 ms | 749 ms |
| CPU decode, median | 20.5 ms | 19.4 ms | 19.7 ms | 20.8 ms | 19.9 ms |
| CPU peak RSS | 1174 MB | 1583 MB | 1195 MB | 2537 MB | 1640 MB |
| CUDA encode, median | 43.7 ms | 86.4 ms | **16.3 ms** | 118.8 ms | 38.2 ms |
| CUDA decode, median | 2.15 ms | 2.16 ms | 2.28 ms | 2.92 ms | 3.17 ms |
| CUDA peak allocated | 469 MB | 931 MB | **297 MB** | 2594 MB | 543 MB |
| Easy set, mean IoU (20 synthetic images) | 0.991 | 0.992 | 0.991 | 0.991 | 0.998 |
| Agreement with SAM 2.1 on the fixture, mean IoU | 0.996 | 0.997 | 0.996 | 0.997 | n/a |

CPU and CUDA masks agreed to within 1e-4 for every model, and masks came back at the native height and width
for 517 x 333, 333 x 517, 512 x 384 and 384 x 512 inputs. A harder synthetic set (clutter, low contrast, a
two-tone object clicked on an inner patch) separates nothing useful: the top-predicted mask is the inner patch
for every model but MobileSAM, while the best of the three masks scores 0.97 to 0.99 for all five, so it
measures each model's IoU ranking rather than its masks. Peak CUDA memory for SlimSAM and SAM 2.1 matches the
[recorded run](#real-inference-on-demand) within 9%.

**Prompt constraints, from each model's code.** EfficientSAM takes at most six points and silently drops the
rest. Its label 0 has no learned embedding, so a negative point acts as a positive: in a probe it moved the
mask from the clicked object (IoU 0.99) onto a second one (IoU 0.49 against the clicked object). EfficientSAM
therefore never declares negative prompts, as the browser entry does not, and it accepts no mask prompt.
MobileSAM follows SAM: any number of points, labels 0 and 1, boxes and a mask input. Its predicted IoU can exceed
1 (about 1.02), which the drivers' existing clamp already handles.

**Value over what ships.**
- EfficientSAM-Ti: no. It is slower than SAM 2.1 tiny on both devices (1141 against 749 ms on a CPU, 43.7
  against 38.2 ms on CUDA), no more accurate, and cannot take negative points. Its advantages, a 3.8x smaller file and a lower memory footprint than SAM 2.1 tiny, are small
  next to SlimSAM, which is the same size and already ships.
- EfficientSAM-S: no. 2.7x the size of SlimSAM and 2.3 to 3.3x slower than SAM 2.1 tiny.
- MobileSAM: yes on speed and memory (1.7x faster than SAM 2.1 tiny on a CPU, 2.3x on CUDA, about half the
  GPU memory), but it is not eligible, so it is not offered.

**Why nothing was integrated.** The weights axis decides MobileSAM: its repository states a code licence only,
and the Hub copies of the same bytes carry contradicting tags. EfficientSAM's weights are permitted by the same
publisher rule as SlimSAM's, but both candidates are pickles loaded by their authors' packages, which the
safetensors-only loader refuses, and neither has a `transformers` class (the upstream pull requests were closed
unmerged). Serving them would need a new driver, a new runtime dependency and an exception to the loading
rule, for no gain (EfficientSAM) or for an unlicensed model (MobileSAM). Nothing was weakened to make either pass,
and no CPU or CUDA path was added, so there is no new execution path to evidence beyond the measurements above.

**Not verified.** fp16, `mps`, boxes and mask prompts on the candidates, quality on real photographs beyond the
repository fixture (three prompts), and the SA-1B and SAM-teacher terms themselves (recorded as a caveat, not read
as a grant). The browser EfficientSAM-Ti verdict is unchanged: pending until its manifest source and the hosted
registry manifest are re-pointed together.

## What a connection is not

It is **not a credential store**. An HTTP connection names the environment variable holding its
credential and never the credential itself - see [Authenticating to an
endpoint](#authenticating-to-an-endpoint).

It is **not a model runner**. This layer knows the configuration; running a model is an adapter's
job, and the kernel imports no inference stack at all. A connection can be configured on a
machine that could not possibly run it - which is exactly what you want when the thing that runs
it is somewhere else.

## Deleting one destroys a configuration, not work

Annotations record the model that produced them by **copying** its identity onto the label when
it is written. Nothing anywhere holds a key back to a connection row. So deleting one is an
ordinary delete with no cascade and no confirmation gate: annotations keep their model
provenance, and only this configuration is removed. That holds for every stage of a composite
label: each stage's identity is copied onto the record, so removing a detector's or a
segmenter's connection leaves the label's account of it intact.

That is also why a connection has no lifecycle to speak of - it is a form somebody filled in, and
the remedy for a wrong one is to edit it or make another.

## The Models page

Connections live behind **Models** in the rail, beside Projects, at `/models`; the
address the page had before it was named for what it lists, `/inference`, redirects there. It is
a top-level destination rather than something inside a project because a connection belongs to
the *workspace*: it carries no project id, and every project uses the same ones. The entry is
named for the noun the page catalogues - the models a workspace can run - rather than for one
use of them, because the same list serves the editor's suggest tool, pre-labeling, and whatever
asks next.

A workspace with none says so (a cached model is listed once connected) and offers one thing -
the toolbar's **New** (named *New model*), which opens the dialog. It opens on the models this
installation can run, because the model is the decision. The browser creates **local** connections only - weights this
machine downloads and runs - so there is no switch to where it runs. A **remote** connection (the
`http` kind, an endpoint that answers VisionSet's inference contract) is still made through the
API and the CLI, and one that exists is still edited in this dialog, on its endpoint form. The kind
is not editable, so no form offers to change it. What a field means beyond its label is in an info card
beside the label rather than in a line under the field, and where the meaning depends on the
value - the model, the device, the precision - the card says the current one.

- **Local** opens on an offered model, a `cpu` device and `fp32` precision. The models are a
  list of choices, one row each: the hub's mark, the model id, a quiet **Pending review** or
  **Unreviewed** badge on an entry the project has not admitted (its reason on hover), a **Gated** badge on an entry
  whose weights have to be asked for, and one line on what it is for. What the list holds
  belongs to *this installation* rather than to this release: every installed driver declares
  the checkpoints it offers by name, the form asks the server for them, and a driver somebody
  `pip`-installed is offered here without this repository knowing it exists. Each entry carries
  its [admission](architecture/backend/model-admission.md) verdict on the wire (`admission`:
  `state` and `reason`). A **denied** entry stays in the list, disabled, with its reason; the form
  never opens on an entry that is not admitted; and a connection that already exists is never
  touched by a verdict. Admission is its own reason, beside the runtime decision, and is never
  read as whether the model answers a question. The headings are
  the abilities - *Segment — click to mask*, *Detect — describe in text* - because a driver says
  which question its model answers and never how that question is named on screen. Each entry
  carries its id, its line, the tasks it answers as quiet labels, the commit the driver that offers
  it pinned, and the id of that driver - a checkpoint serving two tasks is one choice under each task's heading; and what the cache holds and set-up would fetch (`weights_cache`, `bytes_needed`):
  *In the shared cache · 0 B to download* as a quiet badge, partial, unconfirmed, damaged or absent as
  muted words, nothing if the server cannot look, from one listing. Picking an entry records its
  driver on the connection, with no control of its own. The list is one stop for the keyboard and the arrow keys move
  the choice, as radio buttons do. Past six models a search narrows it by model id, and with
  two tasks or more a **Task** dropdown narrows it to one task's headings; an entry
  declaring no task is under *All tasks* only. Filters never move the choice: a hidden choice, or a
  list left empty, is said with **Clear filters**. Escape empties the search before closing the
  dialog; each opening starts unfiltered. **Custom model...** is the last row and reveals the free model
  id and revision fields: the list guides, it does not restrict, and any model this build has an
  adapter for remains typeable. A custom model records no driver - nobody offered it - and is
  served by whichever installed driver declares the family its downloaded config names. Under the
  list, on one line, the **Name** beside the **Device** (CPU, CUDA, Apple GPU) and **Precision**
  selects; the precision follows the device, because half precision applies on CUDA only - so
  picking Apple GPU leaves `fp32` as the only precision offered. One line above the buttons says
  what creating it commits to: that it downloads nothing, what fetching the chosen pair would
  cost, and - for a gated entry - that access has to be
  requested first, with a link to the page where it is, read while choosing. If this machine's runtime cannot read it the size is not shown, and the form says why, in the server's own
  words. **It stays usable**: creating a connection downloads nothing.
- **Remote**, when an existing one is edited, asks for the endpoint URL, the model id and revision the endpoint runs and,
  optionally, the **Credential variable** - the name of an environment variable holding the
  endpoint's credential, never the secret itself, which the field's info card says. The model id
  is typed rather than chosen: the list is what this machine can load, and an endpoint runs
  whatever somebody else's server runs. **Test endpoint** in the row's menu asks
  the endpoint what it answers, and the row's labels say what came back.

**The name follows the model.** A new connection is named after the chosen model id's last
segment, lower case - `facebook/sam2.1-hiera-base-plus` becomes `sam2.1-hiera-base-plus` - until
somebody types a name of their own, after which it stays theirs. Names are unique in the workspace
ignoring case; a name another connection already has is said under the field and holds **Create**
back, and the server's own refusal of a clash still renders as prose.

Because that list is a request rather than a constant, the model field has four states and says
which one it is in. While the answer is in flight it says it is reading and shows nothing else
there. A refusal is
rendered as prose, in the server's own words, with another attempt beside it. An installation that
offers nothing by name is invited to install a driver rather than shown an empty list. Those last
two leave the free model id and revision fields on screen, because a model id typed by hand needs
no list at all - a catalog that could not be read is no reason to stop a connection being
configured.

The page is a full-bleed table, like the Projects list: a header band with the page's name, a toolbar band with the filters
and, at its end, **New** with a plus (named *New model*), and a grid running edge to edge with one row per
connection - a connection serving two abilities is one row, not two. Its columns, each named
with an icon and a word: **Model**, the connection's name; **Weights**, `model @ revision` on one
line behind the logo of where the weights come from, the revision being the part a short column
gives up - Hugging Face's own mark for a hub checkpoint, a blue wrench for the user's own, the
Robomous robot head for the registry, each named for a screen reader by
its plain word (**Hugging Face**, **Customized**, **Robomous**), which the sheet's **Origin** row and the
Origin filter say in full; **What it does**, one quiet label per *offer* the connection declares, in a
person's words - **Detect from words**, **Segment from a click** - a task and the prompt it is asked
with, read whole from the server's `offers`, never a task paired with another offer's prompt, and a
value this build has no words for printed as it arrived; on one line that fades out at its
edge when there are more than fit, all of them in the cell's tooltip. A connection whose offers
the server has not declared yet falls back to its capabilities and what it writes
(*Suggests from clicks*, *writes boxes or polygons*); **Runs on**, in one line -
`Local · cuda · fp16`, or `HTTP · models.example` with the endpoint's host; **State**, as a word -
**Ready** or **Not set up** - beside a colour, never as a colour alone; and a chevron that says
the row opens. A cell with nothing to say shows a dash: a connection whose weights have not been
downloaded declares no ability yet, because what a model answers is read out of its own config.
The status bar says how many connections there are - *2 of 4 models* while a filter narrows them
- how many of those are ready, and how many are not set up.

At the end of the toolbar, before a hairline and **New**, sit the band's tools as quiet icons
(`DESIGN.md`, *Band tools*). **Filter** opens a searchable menu of the dimensions the workspace
varies on - **Origin**, **Task**, **Prompt**, **Runs** (local or HTTP), **State** (ready or not set up) -
each with its column's icon and, once chosen, its value; choosing one lists its values in the same
menu, at **All** until somebody chooses, and a choice returns to the dimensions so they combine: a
row is shown only while it answers every chosen value, and the icon counts how many are chosen. A filter offers only the values on the page, named in a person's
words where this build knows them and printed raw where it does not; and a dimension on which
every connection agrees is not offered at all, because a choice that shows the
same rows is a control in a useless state. A connection that has declared no
ability answers **All** only. While anything is chosen the menu ends with **Clear**, which puts every filter back,
and the status bar says how many rows the choice left of how many there are; an empty result says
*nothing here matches the filter* in the grid's place - where *Connect a model* stands - with **Clear filters** under it, and invites nothing else,
because every choice on offer is one some row answers, so what left nothing is the combination.
Above twenty connections the toolbar also grows a search, an icon that unfolds into a field, which
matches a name substring.

**A row is read; its sheet is where a model is managed.** The row's State cell is the state's
word or, while a download or a check runs, the run itself - its name, its amounts and a bar - at
the cell's width, so a run starting or ending moves nothing else in the grid; a run that failed
adds a short note beside the word (*Download failed*), one not set up says what the shared cache
holds and set-up would fetch, and the row never grows a line. Pressing a
row opens the model's **sheet**, over the page from the right and as wide as you drag its left
edge. A slim bar along its top closes it, walks to the previous or next model (**K** / **J**) and
says where this one sits among the rows shown, and carries every action the connection declares as
an icon button named by its tooltip, which also says what the action does. Under the bar the model
reads as a page: its name, its weights behind the origin's logo, then its properties one per row -
state, weights, revision, origin, where it runs, the endpoint, the credential's variable, every
ability. What a press says - a run, a failure and its remedy, the endpoint's answer - is a line in
a strip between the bar and the page.

A local connection that is not set up says in its **Weights** row what fetching them would cost -
*N GB to download across M files*, less whatever the shared cache already holds - the same size
read the form shows before a confirm, asked only while there is something to fetch, and offers
**Download weights**, which launches the background job described above. Where the cache already
holds the whole snapshot the row says so and the button is **Set up from the shared cache**, which
transfers nothing; where an integrity check found damage it is **Repair damaged files**, which sends
the download with `repair=true`; a ready connection whose cache is no longer `available` reads
**Needs setup** and offers **Set up again**. See [the shared cache status](#is-it-usable-now-the-shared-cache-status). The run shows in the sheet and in the row at once, and the sheet says it runs on
the server, so closing the sheet or leaving the page does not stop it; the state turns **Ready**
when the job finishes, without a reload. A connection that is already ready offers two checks
instead - **Check for missing files**, which is the same request re-run, and **Check files are
undamaged**, which reads every byte - each tooltip saying what its check proves; the table above
is what separates them. A machine that cannot run a model still shows the controls, and the size line or
the press answers with the runtime's refusal - a control that vanished would take the remedy with
it. While either run is under way every other control over the files is withheld - still
focusable, its tooltip saying why - and the running one names what is happening, for the reason above: they act on one cache, and the run is read off the
connection, so a tab that started nothing shows it too. An HTTP connection offers **Test
endpoint**, and its answer is said in the strip - fresh every time, never stored.

A failed download leaves the connection at **Not set up**, because weights arrive or they do not,
and the sheet says what happened in the job's own words with what to do about it; the button
becomes **Retry download**, the same action. A failed *integrity* check leaves it at **Not set
up** for a different reason - the connection was stood down before the job said so, and nothing
was removed from the shared cache. Missing files are fetched by the same download; damaged files
need a [repair](#repairing-damaged-files), which the page does not offer yet - the download it
shows refuses with the damage verdict until one has run from the terminal, an MCP tool or the
HTTP API. **Edit** and **Delete** sit at the start of the bar, apart from the actions that set a
model up.

Editing does not offer to change the kind, because the kind is not editable. Saving an edit that
moves a local connection to another model or revision returns it to **Not set up** in place, with
**Download weights** as the next step - the files on the disk belong to the model it was pointing
at before. Deleting asks once and says exactly what it destroys: *annotations keep their model
provenance; only this configuration is removed.*

**Reached from the editor, too.** Arming the editor's suggest tool with no usable connection shows
a panel naming what is missing and offering **Set up a connection**, which lands here. Nothing
about that flow forces you out of the editor or loses work: the panel is an explanation with a
door, and the door is optional - a host that wires no destination gets the explanation and no
control.

*No usable connection* covers one case more than it reads: a workspace can hold a connection that
is configured, downloaded and running, and still have nothing that can answer a click, because
the model it holds answers words. The panel says which of the two it is - nothing set up, nothing
downloaded, or nothing of the right kind - and each names a different thing to do.

## At a terminal

```bash
visionset inference providers
visionset inference size some/model --revision abc123
visionset inference create local-detector \
    --type local --model some/model --revision abc123 --device cuda --precision fp16
# --device takes cpu, mps, cuda or cuda:N; --precision takes fp16 or fp32, and fp16 needs a cuda device
# providers lists the installed drivers and the models each offers by name; it opens no workspace
# --provider names the installed driver that serves it; omitted, the model's declared type decides
# --credential-env names the environment variable holding an http endpoint's credential; "" clears it
visionset inference list
visionset inference show local-detector --json
visionset inference update local-detector --revision def456
visionset inference download local-detector
visionset inference test-endpoint remote-detector
visionset inference delete local-detector --yes
```

`size` is the one command here that opens no workspace: it asks about a published model rather
than about a configured row, so it takes no `--workspace`.

`create` prints the new id on stdout alone. `list` leads with the id, so `awk '{print $1}'` is
stable even for a name holding internal whitespace. Every command takes `--json`, and the
document it prints is the same shape the REST API answers with.

A connection is addressed by **name or id** wherever one is taken - names are unique in a
workspace, compared without regard to case, so `local` and `Local` cannot name two of them.

## Errors

| Code | Status | Means |
| --- | --- | --- |
| `INFERENCE_CONNECTION_NOT_FOUND` | 404 | No connection with that id or name in this workspace |
| `INFERENCE_CONNECTION_NAME_TAKEN` | 409 | Another connection already holds that name |
| `INFERENCE_CONNECTION_NOT_DOWNLOADABLE` | 409 | Already set up, a kind with no weights of its own, or a recorded driver that declares none - it answers from somewhere this machine keeps no files for |
| `INFERENCE_CONNECTION_NOT_CHECKABLE` | 409 | A kind with no weights of its own, or weights that are not here yet - run `download` |
| `INFERENCE_CONNECTION_NOT_TESTABLE` | 409 | A local connection has no endpoint to ask |
| `WEIGHTS_DAMAGED` | 409 | Cached files do not match what the hub published. Nothing was removed; the verdict is recorded and the connection stood down. The remedy is a download with repair |
| `WEIGHTS_INCOMPLETE` | 409 | An integrity check found files missing and none damaged; the connection is stood down and a plain download fetches them. Also a set-up without the hub over a snapshot the cache holds only part of, or none of; nothing changed |
| `WEIGHTS_UNVERIFIABLE` | 409 | No digests were recorded and the hub could not be read; nothing changed. Also a set-up without the hub over cached files nothing on this machine lists |
| `INFERENCE_CONNECTION_NOT_SET_UP` | 409 | Asked to predict before it was set up - a local one before `download`, an `http` one before `test-endpoint` - or a local one whose cached files are missing or unreadable, which names `download_weights` |
| `INFERENCE_CONNECTION_INVALID` | 422 | The parameters do not describe a usable connection of that kind - including an endpoint host or credential variable the [host policy](#which-hosts-an-endpoint-may-be) refuses, or a malformed operator policy variable |
| `INVALID_NAME` | 422 | The name is blank once stripped |
| `UNSUPPORTED_PROMPT` | 422 | The model does not answer that way of asking |
| `PROMPT_POINT_OUT_OF_BOUNDS` | 422 | A suggest point falls outside the asset; the message names the coordinate and the size |
| `LOCAL_INFERENCE_UNAVAILABLE` | 500 | A supported platform whose inference runtime is not installed; the message carries the reinstall command |
| `UNSUPPORTED_PLATFORM` · `UNSUPPORTED_RUNTIME_VERSION` · `BROKEN_RUNTIME_DEPENDENCY` · `INFERENCE_SECURITY_RESTRICTED` · `INFERENCE_DEVICE_UNAVAILABLE` | 500 | The runtime assessment refused before any download, load or job; see [Running a model here](#checked-before-anything-costs). Each carries structured details |
| `INFERENCE_CONNECTION_NOT_RUNNABLE` | 500 | Nothing installed here runs that connection - a model family no installed driver serves; a recorded provider that is not installed here; or one that does not serve the family the downloaded config declares. The message names what is served or installed instead |
| `INFERENCE_OUT_OF_MEMORY` | 500 | The device ran out of memory loading or running the model; the message names the device and what to do about it |
| `INFERENCE_ENDPOINT_UNAVAILABLE` | 502 | The endpoint named by an `http` connection could not be reached, did not answer in time, or answered outside the contract - or the environment variable the connection names for its credential is not set where VisionSet runs, or the [host policy](#which-hosts-an-endpoint-may-be) refuses the endpoint or the variable, each refused before anything is sent; the message names it and what happened |

The 5xx rows are conditions of the *machine* or of the *other end* rather than of the request.
The runtime refusals and `INFERENCE_CONNECTION_NOT_RUNNABLE` never succeed until
somebody changes the machine, the connection or the install; `INFERENCE_OUT_OF_MEMORY` can succeed on a retry, but only after you
free the device or choose a smaller model; `INFERENCE_ENDPOINT_UNAVAILABLE` is a 502 because this
program and the request were fine and the upstream did not answer. Every one of them exposes its own
message, because the message is the remedy.

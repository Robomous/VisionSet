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
marks each row by it (see [The Models page](inference-model-reference.md#the-models-page)).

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

### A cached model the lists do not offer

**VisionSet does not search the cache for models to offer**
([#1834](https://github.com/Robomous/VisionSet/issues/1834)). The Models page, `inference providers` and `list_providers`
list only what an installed driver offers by name. Each listed model has a pinned revision, a driver and an
[admission](architecture/backend/model-admission.md) verdict. A repository another application cached
has none of these, may not be a model VisionSet can run, and may be cached at several commits, with nothing to say which one you mean.

To use one, name it yourself. Find its id and full commit, then create the connection:

```bash
hf cache ls --revisions --no-truncate
visionset inference create my-model --type local --model some/model \
    --revision <full commit> --device cpu --precision fp32
```

In the browser, pick **Custom model...** in the new connection form. From a full commit whose snapshot
[reads `available`](#is-it-usable-now-the-shared-cache-status), the connection is born ready and nothing
is downloaded; otherwise it waits for an explicit set-up. The list restricts what is offered, not what
may run, but an installed driver must still serve the model's type, and its weights must be
[safetensors](#checked-before-anything-costs).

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
[Tested and not tested](inference-model-reference.md#tested-and-not-tested).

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
| `visual_prompt` | Find more like these examples | [visual prompts](visual-prompts.md), SDK only |

**The vocabulary is closed and the set of models answering to it is not.** These seven are the
whole of what a connection can declare, and each is consumed where the table says. Which
*model families* answer to them belongs to this installation rather than to this release: a
driver declares the families it serves, what each may be asked for and the shapes it answers in,
and drivers are found
through an entry-point group, so one somebody `pip`-installed serves families this repository
has never heard of. What this distribution ships serves the SAM (SlimSAM), SAM 2 and SAM 3 families for
`point_suggest` (SAM and SAM 2 also for `box_suggest`, answered only as a polygon), the Grounding
DINO families for `text_detect`, and RF-DETR (`rf_detr` for
boxes, `rf_detr.RfDetrForInstanceSegmentation` for masks) and D-FINE (`d_fine`, boxes) for
`class_list`, SigLIP 2
(`siglip`) for `text_detect` answered as whole-image tags, and OWLv2 and OWL-ViT (`owlv2`,
`owlvit`) for `text_detect` answered in boxes, and UperNet
(`upernet.UperNetForSemanticSegmentation`) for `class_list` answered as `semantic` masks, and
RTMPose (`rtmpose`) for `box_suggest` answered as `keypoints` for `pose`, which only the
[detector-and-pose pipeline](#estimating-joints-for-what-a-detector-finds) asks.

The task each admitted checkpoint answers, and what no model answers in 0.4.0, are listed in the
[support matrix](support-matrix.md#not-supported-in-040).

**A declared family is not a verified model.** A family name says which adapter reads a model's
config and which prompts it may be asked. It does not say that a particular checkpoint produces
good labels, or that any checkpoint of these families has been run end to end in CI: the inference suites drive the
adapters with stand-in models and library-built tensors, download no weights and run no real
forward pass, and `facebook/sam3` also needs access requested from its
publisher. One released checkpoint of each family is run on demand, with the results in
[Real inference, on demand](inference-model-reference.md#real-inference-on-demand). For verified devices see [Platforms and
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

`content` is the asset's stored file, so a photograph keeps its EXIF orientation tag. **Apply that
orientation before predicting**, as every local model does: the asset's size, the points sent and
every box, polygon and mask answered are in the picture as displayed. This side can refuse a mask of
the wrong size, but cannot tell that a box or polygon was measured on the unturned pixels.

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

**`label_class` asks whether the answer is already labeled.** It is optional: the class an accepted
shape would be stored as. Each region then carries `already_labeled`, `true` when it
[restates a label](batches.md#proposing-before-writing) of that class already stored on the asset
and `false` when it does not. Without `label_class` nothing is compared and `already_labeled` is
`null`, because the rule is per class. A match refuses nothing: the shape can still be stored. The
class is never sent to the model. One the schema does not declare, or one that does not admit every
kind in `allowed_geometries`, is 422 `GEOMETRY_NOT_PRODUCED`. Only labels stored when you ask are
compared, and `already_labeled` describes the shape as returned: simplify it again from `contour`,
or store it as another class, and it no longer applies.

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
prompt: a point inside a piece picks that piece; points inside several pieces join *those* into
one, because two positives describe one object rather than propose two; and a
point inside none of them picks the piece nearest to it, since a mask need not cover the exact
pixel you clicked. Negative points never select - they say what the shape is not, and a piece is
chosen before its shape is known.

Picking whichever piece happened to own the topmost-leftmost lit pixel would be a different rule
and a worse one: that is a fact about where the speckle fell, not about what you asked for.

**Joining fills what crossed the object, not the space beside it.** The straight gaps between two
clicked pieces, along rows and columns, are filled up to twice their typical length, and the
outline is traced round the result. Pieces that share no row and no column get a narrow band
between their nearest corners. Two pieces stay apart when the gap is longer than the larger of them,
or when a piece nobody clicked is in the way; the outline then covers the largest part that did
join. The server and the in-browser model join the same way.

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
  "limit": 100,
  "already_labeled": ["c1"]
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

**`already_labeled` lists the candidates that match a stored label.** It holds the `id` of each one
that [restates a label](batches.md#proposing-before-writing) of `label_class` already on the asset.
They stay in `candidates`, and storing one adds a second label, so leave them out unless that is
what you want.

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
the same run is *Track with a detector* in the annotator's Tracks panel: a progress line, a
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

Continue with [Inference model reference](inference-model-reference.md).

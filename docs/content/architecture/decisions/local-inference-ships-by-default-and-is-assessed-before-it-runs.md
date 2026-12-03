# Local inference ships by default and is assessed before it runs

Status: **accepted** ([#1519](https://github.com/Robomous/VisionSet/issues/1519)). Implemented and
in force from 0.2.0. Behavior is documented in [install](../../install.md) and
[inference](../../inference.md#running-a-model-here), the platform table in the
[support matrix](../../support-matrix.md#local-inference-by-platform), and the mechanism in
[the inference backend](../backend/inference.md#the-runtime-compatibility-gate).

This supersedes the earlier decision that the runtime for a `local` connection is an opt-in
extra, `pip install "visionset[local-inference]"`, kept out of the base install because of its
size. That decision is recorded in the inference backend page's section on the optional runtime
(now rewritten) and in the `pyproject.toml` comments that preceded this change. The `local-inference` extra
survives only as an empty alias.

## The rule

There is **one distribution**, `visionset`. `pip install visionset` and `uv tool install
visionset` bring the local inference runtime (torch, torchvision, transformers, accelerate and
huggingface_hub) wherever a supported stack exists, and a machine without one gets the base
product and a typed refusal. The product never installs anything at startup, never fetches
weights implicitly, and never imports the runtime until a local model is asked for.

## What it decides

- **Default, by marker allowlist.** The runtime requirements are declared in `dependencies`
  with environment markers that *name* the platforms they were measured on: CPython on Linux
  x86_64 and aarch64, Windows AMD64 and macOS arm64. Every other machine a marker can name - macOS Intel,
  Windows ARM64, PyPy, other CPU architectures - installs the base product, because a marker that
  excluded only what is known to fail would hand an untested platform an install that fails.
  The allowlist cannot name everything: a marker sees neither libc nor pointer width nor
  free-threading. Platforms that match it but have no torch wheel at or above the floor - musl
  Linux, glibc older than 2.28, 32-bit Python on 64-bit Windows - fail `pip install visionset`
  outright (free-threaded CPython does not: the resolver finds a wheel for it) instead of getting the base product. This is a recorded consequence of keeping the
  runtime in `dependencies`, not an oversight: the only workaround is a uv override that removes
  the runtime packages (see the install guide), and `pip` has none.
- **`local-inference` stays as an empty alias.** Older docs, scripts and refusal messages print
  `visionset[local-inference]`; it keeps resolving. Nothing requires it and nothing reads it
  back. MLflow remains a real optional extra: it is something most users never want.
- **Compatibility is `visionset.inference`'s job, not the kernel's.** One module,
  `visionset/inference/runtime.py`, reads versions from package metadata (never by importing),
  builds a runtime profile, and answers whether one model, task and device may run. The kernel
  owns only the five new refusal types and their codes (beside the existing `LOCAL_INFERENCE_UNAVAILABLE`), so kernel purity is untouched and every
  surface reports the same answer.
- **Assessment comes first.** A suggestion, a pre-labeling job, a weights download and a size
  query all check the runtime tier (`require()`), then the requested device (`admit()`), and
  refuse a revision with no safetensors weights, before any download, load or enqueue. Each
  refusal is a typed error carrying structured details (platform, Python, versions, devices, model, reason,
  alternatives). A refusal never arrives from inside a worker or a forward pass.
- **No silent fallback.** A connection that names `cuda` or `mps` on a machine without it is
  refused as `INFERENCE_DEVICE_UNAVAILABLE`. The earlier behavior - running on the CPU and
  reporting success - hid a slow, different configuration behind a result that looked right.
- **A runtime below the security floor is refused, not accommodated.** The floor is torch 2.10
  (2.14.x excluded, GHSA-v32g-mr63-3j83, fixed in 2.15.0) and transformers 5.17. It supersedes the
  first draft's torch 2.6 floor, which still left CVE-2026-24747 reachable. See below.
- **Only safetensors weights are loaded.** Downloads exclude pickle-based and other formats, every
  load passes `use_safetensors=True`, and a revision with no `model.safetensors` (or index) is
  refused before download as `INFERENCE_SECURITY_RESTRICTED` with `details.reason`
  `safetensors_required`. The first draft of this change did not enforce this, so the claim of "no
  `torch.load` path" holds from this version only.

## The legacy runtime was investigated and is not shipped

An Intel Mac can only get torch 2.2.2, the last build PyTorch published for it. A stack of
torch 2.2.2, torchvision 0.17.2, transformers 4.57.6 and numpy 1.26.4 was resolved and
measured:

- it resolves on Python 3.11 and 3.12 for macOS x86_64 and runs SAM 1 forward passes on the CPU;
  Python 3.13 and newer have no torch 2.2.2 wheel, and SAM 3 needs transformers 5;
- transformers 4.57.6 itself refuses `torch.load` on torch older than 2.6;
- `pip-audit` lists 24 torch and 9 transformers advisory entries against those pins, among them
  CVE-2025-32434 (`torch.load` executes code even with `weights_only=True`, fixed in torch 2.6.0)
  and CVE-2026-24747 (a `weights_only` unpickler bypass, fixed in 2.10.0);
- restricting loads to safetensors does not repair the runtime: the vulnerable code stays
  installed and reachable;
- no real Intel hardware was available to validate it.

A runtime with a known remote-code-execution path in model loading, unvalidated on its own
hardware, is not a thing a default install should hand a user. It is recognized so a refusal can
name it, and refused as `INFERENCE_SECURITY_RESTRICTED`. Intel Mac users keep manual labeling,
HTTP connections to a model served elsewhere, and the in-browser model.

## What this forbids

- re-adding the runtime as an opt-in extra, or reading the `local-inference` alias for anything;
- a negative marker (`!= 'darwin'`) in place of the allowlist;
- importing torch, transformers or their siblings at module level anywhere, so the base import
  path stays light on a machine that has them and valid on one that does not;
- discovering incompatibility after a download, a model load or an enqueue, rather than before;
- falling back to another device, or to a lower precision, without the caller asking;
  visionset sets `PYTORCH_ENABLE_MPS_FALLBACK=1` at import only when the variable is unset
  (`os.environ.setdefault`). torch reads it once, at `import torch`. With it, an operator Metal
  has not implemented runs on the CPU inside a run that stays on `mps`, and torch warns once per
  operator; that is torch-internal operator fallback, not a switch of the device. Export
  `PYTORCH_ENABLE_MPS_FALLBACK=0` before starting to make such an operator raise. Selecting an
  absent device is never replaced by the CPU. This behavior is unverified on Apple Silicon
  hardware;
- pulling a torch below the floor back in to widen a platform, or weakening the refusal to make a
  platform pass; reopening it means reopening this page;
- putting the compatibility rules in the kernel, or in one delivery surface.

## What would go wrong without it

An opt-in extra made the first failure a user's own: they installed the product, clicked
Suggest, and learned from a refusal that the feature they were offered needed a further 3 GB
install. A default install with no assessment would instead fail inside a worker, on a platform
nobody measured, after the weights had already downloaded. And a quiet CPU fallback made a
mistyped device look like a working one. Assessing first, by allowlist, with one answer for
every surface, moves each of those failures to the front and gives it a name.

## The cost, stated

The default install is large where the wheels bundle CUDA: about a 3 GB download and 5.5 GB
installed on Linux x86_64. Windows gets a CPU-only torch from PyPI, and CUDA there takes the
PyTorch index, which a plain `pip install visionset` does not select. A macOS arm64 resolver may
pick an older torch than Linux because of the macOS wheel target. A change that never loads a
model can skip the runtime with `uv sync --locked` plus `--no-install-package` for what the
repository's `sync-without-runtime` action lists.

Windows CUDA is a documented two-step install, torch and torchvision from a PyTorch index and
then VisionSet ([install](../../install.md#cuda-on-windows)), resolution-checked and unverified on
hardware. On Linux the CUDA libraries are NVIDIA's proprietary packages, installed by the user's
own pip and never bundled by VisionSet; a maintainer should re-read their licences when the
exception recorded in `security/exceptions.toml` is renewed
([licences](../../install.md#licences-of-the-cuda-libraries)).

The wire models for inference now live in `server/inference_models.py` (and the page envelope in
`server/page.py`), taking `server/models.py` from its size ceiling. The next step in that
decomposition is moving the pre-label wire models into `inference_models.py` when #1490 to #1492
land, and converting `models.py` to a package later.

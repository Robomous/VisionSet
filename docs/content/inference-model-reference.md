# Inference model reference

Continued from the [main guide](inference.md).

## The built-in stand-in, and what it is for

One model id is served without downloading anything: `visionset/stub-segmenter`, at any revision.
It answers a point prompt with a square centred on the click. At revision `multitask` it is a
multi-task stand-in instead: boxes for `car`, `person` and `sign` when asked with a class list,
one whole-image `car` tag when asked nothing, and the same square for a click - so the task and
prompt choices of a pre-label run and of proposals can be exercised without a real model. At
revision `text-detector` it answers words with one box per phrase, and the default stand-in
answers a box prompt with the box itself, so the two run a detector-and-segmenter proposal end to
end. At revision `sequence` it answers as the default does and also carries keyframes through a
clip: each object's nearest keyframe, unchanged, on every frame, at half a second a frame so that a
run can be cancelled part way. It is not a model, it predicts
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
that definition. The rest are **experimental**: they are in the registry, but the app cannot run
them in the browser. Whichever way a model is listed, the app's browser runtime does one task, point
suggest.

| Registry id | Model | Status | What that means |
| --- | --- | --- | --- |
| `efficient-sam-ti` | EfficientSAM-Ti | supported | Has a definition and tests; the real graphs are exercised only locally (see *Tested and not tested*) |
| `mobile-sam` | MobileSAM | supported | Has a definition (`mobilesam`) and tests; the real graphs are exercised only locally |
| `efficientvit-sam-l0` | EfficientViT-SAM-L0 | supported | Has a definition and tests; the real graphs are exercised only locally |
| `slimsam-77-uniform` | SlimSAM-77-uniform | experimental | Registry entry only: no browser definition, no tests; the same checkpoint family is served by a backend provider |
| `sam2.1-hiera-tiny` | SAM2.1-Hiera-Tiny | experimental | No point-suggest definition. The package has a [sequence runtime](architecture/frontend/browser-inference.md#sequence-sessions) for its graphs, tested over fake graphs, which the app does not use; served by a backend provider |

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
(`webgpu-unavailable`); `VISIONSET_REQUIRE_WEBGPU=1` makes the skip a failure.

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
| Stand-in `visionset/stub-segmenter` at `sequence` | keyframe propagation | cpu | Propagate, cancel, a stale accept refused and an accepted run, in a browser against a real server (`cycle/propagation.spec.ts`) | It is not a model |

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

## What a connection is not

It is **not a credential store**. An HTTP connection names the environment variable holding its
credential and never the credential itself - see [Authenticating to an
endpoint](inference.md#authenticating-to-an-endpoint).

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
**Needs setup** and offers **Set up again**. See [the shared cache status](inference.md#is-it-usable-now-the-shared-cache-status). The run shows in the sheet and in the row at once, and the sheet says it runs on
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
need a [repair](inference.md#repairing-damaged-files), which the page does not offer yet - the download it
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
| `INFERENCE_CONNECTION_INVALID` | 422 | The parameters do not describe a usable connection of that kind - including an endpoint host or credential variable the [host policy](inference.md#which-hosts-an-endpoint-may-be) refuses, or a malformed operator policy variable |
| `INVALID_NAME` | 422 | The name is blank once stripped |
| `UNSUPPORTED_PROMPT` | 422 | The model does not answer that way of asking |
| `PROMPT_POINT_OUT_OF_BOUNDS` | 422 | A suggest point falls outside the asset, or a propagation keyframe box has no area on its frame; the message names the coordinate and the size |
| `LOCAL_INFERENCE_UNAVAILABLE` | 500 | A supported platform whose inference runtime is not installed; the message carries the reinstall command |
| `UNSUPPORTED_PLATFORM` · `UNSUPPORTED_RUNTIME_VERSION` · `BROKEN_RUNTIME_DEPENDENCY` · `INFERENCE_SECURITY_RESTRICTED` · `INFERENCE_DEVICE_UNAVAILABLE` | 500 | The runtime assessment refused before any download, load or job; see [Running a model here](inference.md#checked-before-anything-costs). Each carries structured details |
| `INFERENCE_CONNECTION_NOT_RUNNABLE` | 500 | Nothing installed here runs that connection - a model family no installed driver serves; a recorded provider that is not installed here; or one that does not serve the family the downloaded config declares. The message names what is served or installed instead |
| `INFERENCE_OUT_OF_MEMORY` | 500 | The device ran out of memory loading or running the model; the message names the device and what to do about it |
| `INFERENCE_ENDPOINT_UNAVAILABLE` | 502 | The endpoint named by an `http` connection could not be reached, did not answer in time, or answered outside the contract - or the environment variable the connection names for its credential is not set where VisionSet runs, or the [host policy](inference.md#which-hosts-an-endpoint-may-be) refuses the endpoint or the variable, each refused before anything is sent; the message names it and what happened |

The 5xx rows are conditions of the *machine* or of the *other end* rather than of the request.
The runtime refusals and `INFERENCE_CONNECTION_NOT_RUNNABLE` never succeed until
somebody changes the machine, the connection or the install; `INFERENCE_OUT_OF_MEMORY` can succeed on a retry, but only after you
free the device or choose a smaller model; `INFERENCE_ENDPOINT_UNAVAILABLE` is a 502 because this
program and the request were fine and the upstream did not answer. Every one of them exposes its own
message, because the message is the remedy.

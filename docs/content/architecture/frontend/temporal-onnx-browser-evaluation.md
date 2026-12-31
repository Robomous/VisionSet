# Temporal ONNX graphs in the browser: an evaluation

This page records an evaluation, not a feature. [#1742](https://github.com/Robomous/VisionSet/issues/1742)
asked whether published sequence-capable ONNX graphs - models that carry memory from one video
frame to the next - can run on the ONNX Runtime Web build
[`@visionset/browser-inference`](browser-inference.md) pins, and what a browser sequence target would
have to settle first. [#1978](https://github.com/Robomous/VisionSet/issues/1978) then asked
whether the repository's own SAM 2.1 export tracks as well in a browser as the server does.
Nothing here is shipped: only the evaluation scripts load these graphs, no model is added to a
catalog, and no weights are bundled or committed. The evidence comes from two machines, a Linux one with two
NVIDIA GPUs and [an Apple Silicon Mac](#chrome-on-apple-silicon), and the sections below say what it
does and does not cover.

The server-side counterpart is [SAM 2.1 mask propagation](../backend/model-admission.md#sam-21-mask-propagation),
which is admitted on `cuda` and `cpu` through `Sam2VideoModel`. The browser target today answers
point prompts for single images only ([browser execution evidence](../../inference-model-reference.md#browser-execution-evidence)).

## Summary

| Candidate | Verdict | Why |
| --- | --- | --- |
| SAM 2.1 Hiera-Tiny, fp32, [the repository's own export](#open-steps) | **Go on mask quality,** on WebGPU (one NVIDIA adapter) and on WebAssembly | [Agrees with the server driver](#mask-quality-against-the-server-driver) to a mean IoU of 0.9997 or better per object on the generated clip, and meets the IoU thresholds the driver was admitted with. About 0.3 s per frame on WebGPU once the memory bank is full and 16 s on WebAssembly, [on a busy machine](#latency-with-a-growing-memory-bank). 191 MB |
| SAM 2.1 Hiera-Tiny, fp32 video export (`square-zero-labs/sam2.1-tiny-video-onnx`) | **Go for an integration spike.** WebGPU verified on two NVIDIA adapters in Chrome, one of them also in Firefox, and on one Apple GPU in Chrome | All five graphs load and run on WebAssembly and on WebGPU; outputs agree with ONNX Runtime Python on CPU to 2.4e-4 or better on every output. About 0.21 s per frame on WebGPU as the sum of the four per-frame graphs, about 6 to 7 s on WebAssembly; [0.40 s and 5.0 s on Apple Silicon](#chrome-on-apple-silicon). 190 MB |
| EdgeTAM video export (`jax-image-tools/edgetam-video-onnx`) | **Go for an integration spike.** WebGPU verified on two NVIDIA adapters in Chrome, one of them also in Firefox, and on one Apple GPU in Chrome | Same result with smaller graphs: agreement 8.9e-5 or better, about 0.13 s per frame on WebGPU, 1.0 s on WebAssembly. 65 MB. Dynamic memory-bank shapes |
| SAM 2.1 Hiera-Tiny, fp16 video export (`diffusionstudio/sam2.1-tiny-video-onnx-fp16`) | **No-go in Chrome on both NVIDIA adapters tested; runs in Chrome 159 on Apple Silicon and in Firefox 162** | On Linux, Chrome offers `shader-f16` on neither adapter, so WebGPU refuses the graphs explicitly, at session creation or at the first run. [Firefox offers it](#other-devices-and-browsers) on one of the same adapters and runs all five, but its WebGPU is off by default on Linux. [On Apple Silicon](#chrome-on-apple-silicon) Chrome offers it with no flag and runs all five, at about 0.06 s per frame. WebAssembly runs them, at 153 s for one encoder pass on Linux and 69 s on the Mac |
| Cutie and XMem (`hkchengrex/Cutie-onnx`, `hkchengrex/XMem-onnx`) | **Not evaluated; deferred** | The graphs ship without their weights and need an application-side rebuild and frame loop. One weightless Cutie graph ran. The Cutie README asks for ONNX Runtime Web 1.30 or later; this repository pins 1.29.0 |
| `onnx-community/sam2.1-hiera-tiny-ONNX` and `sam2-hiera-tiny-ONNX` | **Not a candidate** | Only these two repositories were inspected; the larger `onnx-community` SAM 2 repositories were not. Two graphs, `vision_encoder` and `prompt_encoder_mask_decoder`. No memory encoder, no memory attention: single-image only |

For the third-party exports, a go means the graphs execute and agree numerically with a reference on
one setup, from random inputs. It is not a statement about tracking quality, about the exports'
provenance, or about any other GPU, driver or browser. The own-export row is the only one that
tracked a clip, a generated one. [What was not verified](#what-was-not-verified) is part of every
verdict.

## Candidates

Searched on the Hugging Face Hub for SAM 2 / SAM 2.1 video exports, memory-attention exports,
EdgeTAM, EfficientTAM, XMem, Cutie and SAM 3 trackers. Every repository below is a third-party
export. Licence is the repository's own `license` tag, not a reading of the weights' terms, which is
the question [admission](../backend/model-admission.md) answers for a model it takes on.

| Repository | Pinned revision | Licence tag | Graphs and sizes | Used here |
| --- | --- | --- | --- | --- |
| `square-zero-labs/sam2.1-tiny-video-onnx` | `3b2984dd865f6e9d2cc6aed0be6a5a5c2eb352ce` | Apache-2.0 | `vision_encoder` 134.3 MB, `mask_decoder` 17.8 MB, `memory_encoder` 5.6 MB, `memory_attention` 32.3 MB, `pointer_tpos` 67 KB; 190.1 MB in all | yes |
| `diffusionstudio/sam2.1-tiny-video-onnx-fp16` | `66673b5db39371b7dd7847f4d3bc0d4f4179b79e` | Apache-2.0 | the same five graphs at 512 by 512 input, 58.4 + 8.9 + 2.8 + 13.0 MB + 34 KB; 83.2 MB | yes |
| `jax-image-tools/edgetam-video-onnx` | `8ca3d3e4169938e65b552cdf14542fde25e8badb` | Apache-2.0 | `vision_encoder` 19.8 MB, `mask_decoder` 17.8 MB, `memory_encoder` 6.7 MB, `memory_attention` 20.9 MB; 65.2 MB | yes |
| `hkchengrex/Cutie-onnx` | `17415ff162bc734ac6e24d09b6923a1efde03ee1` | MIT | five graphs of 8 to 91 KB (the repository also ships an `object_transformer.f16.onnx`, not tested) and `weights.bin` 29.0 MB; 29.4 MB for the whole repository including the half-precision graphs, manifest and export scripts | one graph |
| `hkchengrex/XMem-onnx` | `fd48cca1faa2dd9faedf57a5785db2afbe37c7f6` | MIT | four graphs of 27 to 98 KB and `weights.bin` 62.4 MB; 62.9 MB | op analysis only |
| `onnx-community/sam2.1-hiera-tiny-ONNX` | `b9034919d2d898944252ac8984061e0efa48ed21` | Apache-2.0 | `vision_encoder` 134 MB and `prompt_encoder_mask_decoder` 21 MB (fp32, external data) plus quantized variants | no: not temporal |

Seen in the search and not downloaded: `PRVSM01/sam2.1-memory-attention-dynamic-ONNX` (a memory
attention graph and a decoder only, no memory encoder), `auiphc/sam2.1-tiny-video-onnx` (the
`square-zero-labs` graphs again plus int8 variants), `diarizeapp/`, `obraia/` and `jax-image-tools/`
SAM 2.1 Tiny repositories, the `diffusionstudio` small, base-plus and large fp16 exports, and
`onnx-community/sam3-tracker-ONNX` (a 1.9 GB fp32 encoder, over the size this evaluation downloads).
Larger SAM 2.1 variants were not evaluated. Every graph measured on this page is a third party's, except in
[Mask quality against the server driver](#mask-quality-against-the-server-driver), which measures the
repository's own SAM 2.1 Tiny export and none of the graphs in this table.

The `square-zero-labs` repository's README describes the tracking loop an application must write
around its graphs: a memory bank of fixed shape (up to 7 frame memories, the conditioning memory,
16 object pointers, padded by duplication), a temporal positional encoding table in
`constants.json`, and occlusion handled in-graph by `object_score_logits`. The bank assembly is
host code, in JavaScript here. That loop was **not** written or run for this evaluation.

## Protocol

Tools: Chrome 145 (stable channel) headed, Linux x86_64, NVIDIA Blackwell-class GPU through Vulkan
and ANGLE (`--enable-unsafe-webgpu --enable-features=Vulkan,WebGPU --use-angle=vulkan
--ignore-gpu-blocklist`); `onnxruntime-web` 1.29.0, the version
`frontend/browser-inference/package.json` pins, loaded as the `ort.webgpu.bundle.min.mjs` build with
the `asyncify` WebAssembly artifacts, the same pair the package copies; Python `onnx` 1.23 and
`onnxruntime` 1.32.0 (CPU) for the static analysis and the reference. Headless Chromium has no
WebGPU adapter when this run was made, so its WebGPU results are from a headed browser. The page was served
with `Cross-Origin-Opener-Policy: same-origin` and `Cross-Origin-Embedder-Policy: require-corp`, so
the threaded WebAssembly build was available. It ran on the page's main thread, not in the package's worker. The thread count and the random-input seed of the original run were not recorded; the [committed harness](#reproducing) prints both, so a re-run fills them in.

1. **Pin and fetch.** Resolve each repository's `sha` from `https://huggingface.co/api/models/<repo>`,
   list files and sizes from `.../tree/<sha>?recursive=1`, download each file from
   `https://huggingface.co/<repo>/resolve/<sha>/<path>` into a scratch directory outside any
   repository, record SHA-256.
2. **Static analysis.** For each graph, load with `onnx.load(path, load_external_data=False)` and
   record the opset, input and output shapes (symbolic dimensions by name), the number of
   initializers held in external data, and a histogram of `(domain, op_type)` that also walks
   subgraphs:

   ```python
   import collections, onnx


   def histogram(graph, counts=None):
       counts = counts if counts is not None else collections.Counter()
       for node in graph.node:
           counts[(node.domain or "ai.onnx", node.op_type)] += 1
           for attr in node.attribute:
               if attr.type == onnx.AttributeProto.GRAPH:
                   histogram(attr.g, counts)
               elif attr.type == onnx.AttributeProto.GRAPHS:
                   for sub in attr.graphs:
                       histogram(sub, counts)
       return counts


   histogram(onnx.load("<graph>.onnx", load_external_data=False).graph)
   ```

3. **Operator coverage.** Fetch, at ONNX Runtime tag `v1.29.0`,
   `js/web/docs/webgpu-operators.md` and the `CPUExecutionProvider` section of
   `docs/OperatorKernels.md`, and check each `ai.onnx` operator against the opset every graph
   declares (17). These documents say what is registered, not what a particular graph's shapes and
   types will take, so step 4 is the test.
4. **Reference and inputs.** For each graph, generate inputs from a fixed seed with the declared
   shapes (symbolic dimensions fixed to a stated value: one point, 16 pointers, 1,024 spatial
   memory tokens, 64 pointer tokens), run ONNX Runtime Python on CPU, and write inputs and outputs
   as raw little-endian files. The inputs are random, not frames of a video.
5. **Browser run.** For each graph and each of `wasm` and `webgpu`, in a fresh session: create it
   with `executionProviders: [<ep>]` and `graphOptimizationLevel: "all"`, time the creation, run
   once as warm-up, run five more times and take the median (`RUNS=1` after the warm-up where a run
   was minutes long, which is stated in the table), compare every output with the Python reference
   as the maximum absolute difference, count non-finite values, then compare the `wasm` and `webgpu`
   outputs with each other. Latency includes tensor upload and the read-back of every output to the
   CPU. Memory is `performance.memory.usedJSHeapSize` on the page, which excludes the WebAssembly
   linear memory and GPU buffers and is only a rough signal.
6. A `webgpu`-only provider list still lets ONNX Runtime place operators the WebGPU provider lacks
   on the CPU; the run does not record where each node was placed.

## Device and runtime matrix

| Browser | OS family | GPU | Provider | Result |
| --- | --- | --- | --- | --- |
| Chrome 145, headed | Linux x86_64 | NVIDIA, Blackwell, no `shader-f16` | `wasm` (threaded build available) | All fp32 graphs load and run. The fp16 graphs run, slowly |
| Chrome 145, headed | Linux x86_64 | NVIDIA, Blackwell, no `shader-f16` | `webgpu` | All fp32 graphs load and run. Every fp16 graph that contains an f16 kernel is refused, see below |
| Chrome 145, headless | Linux x86_64 | NVIDIA, Lovelace, no `shader-f16` | `webgpu` | [All fp32 graphs load and run](#other-devices-and-browsers). Every fp16 graph is refused, with the same errors as on Blackwell |
| Firefox 162, WebGPU turned on | Linux x86_64 | NVIDIA, Blackwell, **`shader-f16` offered** | `webgpu` | [All fp32 graphs and all five fp16 graphs load and run](#the-fp16-graphs-in-firefox) |
| Firefox 162 | Linux x86_64 | not used | `wasm` (4 threads) | All fp32 graphs load and run. The fp16 graphs were not run |
| Firefox 162, default settings | Linux x86_64 | NVIDIA, Blackwell | `webgpu` | Refused: the page has no `navigator.gpu` |
| Chrome 159, headed, no flags | macOS 27.2.1 on Apple Silicon | Apple M5 Pro, 16 GPU cores, integrated, **`shader-f16` offered** | `webgpu` | [All fp32 graphs and all five fp16 graphs load and run](#chrome-on-apple-silicon). Nothing refused. Seeds 1742 and 3 |
| Chrome 159, headed, no flags | macOS 27.2.1 on Apple Silicon | not used | `wasm` (4 threads) | [All fp32 graphs load and run. The fp16 graphs run, slowly](#chrome-on-apple-silicon). Nothing refused. Seeds 1742 and 3, fp16 with 1742 only |
| Safari, other integrated GPUs, GPUs of other makers, other drivers, other operating systems | | | | Not run |

The two Chrome 145 headed rows are the original run. The Lovelace, Firefox and Apple Silicon rows were
[measured later](#other-devices-and-browsers) with the committed harness.

Neither NVIDIA adapter reports `shader-f16` in Chrome, and the Blackwell one does in Firefox. The Apple
GPU reports it in Chrome. So the feature
depends on the browser as well as on the device and driver, and it is what decides the fp16 rows.

## SAM 2.1 Hiera-Tiny, fp32 (`square-zero-labs`)

Opset 17, IR 8, no external data, no operator outside `ai.onnx`. Static input shapes except
`input_points` and `input_labels` of `mask_decoder` (`num_points`) and `pointer_tpos`
(`num_pointers`). The memory bank input is fixed at `[28736, 1, 64]`, so memory attention has the same input shape on every frame.

| Graph | Nodes | Distinct ops | Outside the WebGPU table | WASM create, run (median of 5) | WebGPU create, run (median of 5) | Max abs diff vs Python CPU (WASM, WebGPU) | WASM vs WebGPU |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `vision_encoder` | 636 | 26 | `ConstantOfShape` | 0.87 s, 2,192 ms | 0.54 s, 84.2 ms | 6.6e-6, 1.4e-5 | 1.6e-5 |
| `mask_decoder` | 1,061 | 39 | `ConstantOfShape`, `Identity`, `OneHot` | 0.19 s, 43.3 ms | 0.22 s, 36.0 ms | 2.2e-4, 2.4e-4 (outputs of magnitude 96 to 112) | 9.9e-5 |
| `memory_encoder` | 222 | 25 | `ConstantOfShape` | 0.03 s, 125.9 ms | 0.10 s, 11.4 ms | 1.2e-6, 2.4e-6 | 2.6e-6 |
| `memory_attention` | 834 | 20 | `ConstantOfShape` | 0.16 s, 3,823 ms | 0.25 s, 79.0 ms | 2.4e-6, 3.1e-6 | 3.3e-6 |
| `pointer_tpos` | 8 | 7 | none | 6 ms, 0.1 ms | 52 ms, 1.7 ms | 4.8e-7, 3.1e-6 | 3.1e-6 |

No output held a non-finite value in any run. A frame of tracking runs `vision_encoder`,
`memory_attention`, `mask_decoder` and `memory_encoder` once each: the sum of the four medians is
about 0.21 s on WebGPU and about 6.2 s on WebAssembly. That is a sum of separately measured graphs
on random inputs, not a measured loop, and it leaves out the host-side bank assembly. An earlier identical run measured 3.2 s for the WebAssembly encoder (frame sum about 7.0 s, WebGPU about 0.20 s); WebAssembly timings varied by up to 47% between runs. JS heap after
creating a session was 100 to 160 MB, and 240 to 265 MB after the encoder ran; treat that as a rough signal only.

## EdgeTAM (`jax-image-tools`)

Opset 17, IR 8, no external data. `memory_attention` takes `spatial_memory` and `pointer_memory`
whose lengths are symbolic (`spatial_len`, `pointer_len`; 1,024 and 64 here), so its cost and its
shape-specialised WebGPU programs vary with how much memory the host passes. The decoder contains
an `If` node.

| Graph | Nodes | Distinct ops | Outside the WebGPU table | WASM create, run (median of 5) | WebGPU create, run (median of 5) | Max abs diff vs Python CPU (WASM, WebGPU) |
| --- | --- | --- | --- | --- | --- | --- |
| `vision_encoder` | 827 | 23 | `ConstantOfShape` | 1.06 s, 396 ms | 0.57 s, 67.6 ms | 7.9e-6, 2.7e-5 |
| `mask_decoder` | 1,126 | 41 | `ConstantOfShape`, `Identity`, `OneHot` | 0.20 s, 48.2 ms | 0.24 s, 31.7 ms | 4.6e-5, 8.9e-5 (outputs of magnitude 42 to 48) |
| `memory_encoder` | 803 | 29 | `ConstantOfShape`, `Identity`, `Mod` | 0.09 s, 128 ms | 0.15 s, 11.2 ms | 5.6e-5, 4.3e-5 |
| `memory_attention` | 760 | 23 | `ConstantOfShape` | 0.11 s, 433 ms | 0.16 s, 17.3 ms | 1.2e-6, 1.2e-6 |

No non-finite values. The sum of the four medians is about 0.13 s on WebGPU and 1.0 s on
WebAssembly, with the same caveats as above.

## SAM 2.1 Hiera-Tiny, fp16 (`diffusionstudio`)

Same five graphs at 512 by 512 input. Inputs and outputs are `float32`; the half precision is
inside, behind `Cast` nodes. Opset 17, no external data.

| Graph | WASM (create; run) | WebGPU |
| --- | --- | --- |
| `vision_encoder` | 0.24 s; **152,682 ms** median of 5, max abs diff vs Python CPU 4.0e-2 on outputs of magnitude 1.4 | session creation fails (below) |
| `mask_decoder` | 0.67 s; 1,973 ms (one run after warm-up), 3.9e-2 on outputs of magnitude 41 | session created; the run fails (below) |
| `memory_encoder` | 0.04 s; 6,526 ms (one run after warm-up), 2.0e-3 | session creation fails (below) |
| `memory_attention` | 0.17 s; 40,809 ms (one run after warm-up), 4.2e-3 | session created; the run fails (below) |
| `pointer_tpos` | 9 ms; 2.1 ms median of 5, 1.0e-2 on outputs of magnitude 3.5 | session created; the run fails on a `Cast` to f16 |

The WebGPU failures are explicit and carry ONNX Runtime's own text; this is what was returned:

- session creation, `vision_encoder` and `memory_encoder`: `Can't create a session. ERROR_CODE: 1,
  ERROR_MESSAGE: shader_helper.cc:401 GenerateSourceCode Program Transpose requires f16 but the
  device does not support it.`
- the first run, `mask_decoder`: `failed to call OrtRun(). ERROR_CODE: 1, ERROR_MESSAGE: Non-zero
  status code returned while running Mul node. Name:'/shared_image_embedding/Mul' Status Message:
  shader_helper.cc:401 GenerateSourceCode Program Mul requires f16 but the device does not support
  it.`
- the first run, `memory_attention`: the same message, for a `Cast` node named
  `current_vision_position_embeddings__to_fp16`; `pointer_tpos` fails the same way on its own
  `Cast`.

Two consequences matter more than the verdict. First, **creating a session is not a probe**: three of
these graphs created successfully and failed on the first run, so a capability check that stops at
`InferenceSession.create` would offer a graph that cannot answer. Second, on WebAssembly the same
graphs run correctly but cost 150 s per encoder pass, so a fallback to `wasm` is technically a pass
and practically a hang. They run where `shader-f16` is offered,
[as Firefox](#the-fp16-graphs-in-firefox) and [Chrome on Apple Silicon](#chrome-on-apple-silicon) show.

## Other devices and browsers

Measured on 2026-12-23 for [#1979](https://github.com/Robomous/VisionSet/issues/1979) with
[the committed harness](#reproducing): the same graphs (their SHA-256 matched the original run's), the
same ONNX Runtime versions, seed 1742, 4 WebAssembly threads, five runs after one warm-up. NVIDIA driver
620.73. Other work was running on the machine (load average 3 to 5 on 20 threads).

- **Chrome 145 on an NVIDIA Lovelace GPU**, headless. The Vulkan loader was told to offer only that GPU
  (`--gpu-device-id`), and the adapter ONNX Runtime used reported `lovelace`. Chrome crashed when
  opened with a window on this GPU.
- **Firefox 162.0.1**, the stable snap package, with a window. WebGPU is off by default on Linux and was
  turned on with `dom.webgpu.enabled` and `gfx.webgpu.ignore-blocklist`. Firefox does not name its
  adapter; `nvidia-smi` showed its process on the Blackwell GPU, and it stayed there when
  the loader was told to offer only the other one.

Each cell is the median run, then the largest absolute difference from ONNX Runtime Python on the CPU
over all outputs.

| Graph | Chrome, Lovelace, WebGPU | Firefox, WebGPU | Firefox, WebAssembly |
| --- | --- | --- | --- |
| SAM 2.1 fp32 `vision_encoder` | 101 ms, 9.8e-6 | 420 ms, 1.3e-5 | 2,142 ms, 8.4e-6 |
| SAM 2.1 fp32 `mask_decoder` | 44 ms, 8.8e-5 | 801 ms, 9.2e-5 | 47 ms, 1.1e-4 |
| SAM 2.1 fp32 `memory_encoder` | 13 ms, 2.9e-6 | 100 ms, 2.6e-6 | 111 ms, 1.2e-6 |
| SAM 2.1 fp32 `memory_attention` | 114 ms, 2.3e-6 | 200 ms, 2.1e-6 | 3,825 ms, 1.8e-6 |
| SAM 2.1 fp32 `pointer_tpos` | 0.9 ms, 3.6e-6 | 100 ms, 3.8e-6 | 0.1 ms, 7.2e-7 |
| EdgeTAM `vision_encoder` | 67 ms, 2.4e-5 | 301 ms, 2.4e-5 | 322 ms, 8.8e-6 |
| EdgeTAM `mask_decoder` | 45 ms, 3.4e-5 | 801 ms, 3.1e-5 | 57 ms, 1.5e-5 |
| EdgeTAM `memory_encoder` | 13 ms, 4.9e-5 | 100 ms, 4.2e-5 | 119 ms, 3.8e-5 |
| EdgeTAM `memory_attention` | 22 ms, 1.2e-6 | 100 ms, 1.1e-6 | 421 ms, 1.2e-6 |

No output held a non-finite value. The sum of the four per-frame graphs is about 0.27 s for SAM 2.1 and
0.15 s for EdgeTAM in Chrome on Lovelace, 1.5 s and 1.3 s in Firefox on WebGPU, and 6.1 s and 0.9 s in
Firefox on WebAssembly.

- **The decoders' differences come from seed 3.** With seed 1742 both answer that no object is present and
  fill the mask with a constant, so agreeing there says little. Their times are from seed 1742.
- **Firefox's WebGPU times are not the GPU's speed.** Every median is close to a multiple of 100 ms, even for
  `pointer_tpos`, which takes 1 ms in Chrome. That suggests reading results back waits for a 100 ms
  tick; the cause was not confirmed. As measured, EdgeTAM is faster in Firefox on
  WebAssembly than on WebGPU.

### The fp16 graphs in Firefox

All five create a session and run, with no non-finite value. In Chrome on Lovelace all five fail as they
did on Blackwell.

| Graph | Create, run | Largest difference from Python on the CPU | Largest output value |
| --- | --- | --- | --- |
| `vision_encoder` | 0.23 s, 401 ms | 6.3e-2 | 1.4 |
| `mask_decoder` | 0.44 s, 1,202 ms | 0.87 | 107 |
| `memory_encoder` | 0.07 s, 200 ms | 2.1e-2 | 3.7 |
| `memory_attention` | 0.17 s, 100 ms | 9.0e-2 | 3.2 |
| `pointer_tpos` | 0.05 s, 100 ms | 1.1e-2 | 3.6 |

These differences are three to five orders of magnitude larger than the fp32 graphs', in the range
the WebAssembly run of the same graphs showed or up to about 20 times above it. Half precision
accounts for some of that; how much was not separated. Whether the masks are still good enough to track with was not measured.

### Chrome on Apple Silicon

Measured on 2026-12-30 for [#2110](https://github.com/Robomous/VisionSet/issues/2110) with
[the committed harness](#reproducing) on an Apple M5 Pro with 16 GPU cores, macOS 27.2.1 and Chrome
159.0.8154.113 with a window. The harness passes Chrome no flags on macOS. The graphs' SHA-256 and the
generated inputs matched the Linux runs'; the reference is ONNX Runtime Python 1.32.0 on the Mac's own
CPU. The harness reported 4 WebAssembly threads (`hardwareConcurrency` 15) and cross-origin isolation.
ONNX Runtime used the adapter `apple`, `metal-3`, and **`shader-f16` was offered**.

Each cell is the median of five runs after one warm-up, then the largest absolute difference from the
reference over all outputs. Times are from seed 1742. Decoder differences are from seed 3 for the fp32
graphs, and the larger of the two seeds for fp16 on WebGPU. The fp16 WebAssembly column is one run after
the warm-up, with seed 1742 only.

| Graph | WebGPU | WebAssembly |
| --- | --- | --- |
| SAM 2.1 fp32 `vision_encoder` | 146 ms, 1.7e-5 | 1,702 ms, 1.4e-5 |
| SAM 2.1 fp32 `mask_decoder` | 12 ms, 1.2e-4 | 37 ms, 1.5e-4 |
| SAM 2.1 fp32 `memory_encoder` | 11 ms, 1.8e-6 | 84 ms, 2.4e-6 |
| SAM 2.1 fp32 `memory_attention` | 236 ms, 1.9e-6 | 3,175 ms, 2.4e-6 |
| SAM 2.1 fp32 `pointer_tpos` | 0.8 ms, 2.6e-6 | under 0.1 ms, 4.8e-7 |
| EdgeTAM `vision_encoder` | 45 ms, 2.5e-5 | 258 ms, 1.3e-5 |
| EdgeTAM `mask_decoder` | 15 ms, 3.4e-5 | 34 ms, 1.3e-5 |
| EdgeTAM `memory_encoder` | 12 ms, 5.0e-5 | 93 ms, 4.6e-5 |
| EdgeTAM `memory_attention` | 26 ms, 1.2e-6 | 367 ms, 1.3e-6 |
| SAM 2.1 fp16 `vision_encoder` | 25 ms, 6.0e-2 | 68,885 ms, 3.1e-2 |
| SAM 2.1 fp16 `mask_decoder` | 9.5 ms, 0.76 | 821 ms, 0.11 |
| SAM 2.1 fp16 `memory_encoder` | 3.7 ms, 2.1e-2 | 3,474 ms, 2.0e-3 |
| SAM 2.1 fp16 `memory_attention` | 17 ms, 9.4e-2 | 19,169 ms, 4.9e-3 |
| SAM 2.1 fp16 `pointer_tpos` | 0.5 ms, 1.2e-2 | 0.8 ms, 1.2e-2 |

No graph was refused on either provider, and no output held a non-finite value. The sum of the four
per-frame graphs is about 0.40 s for SAM 2.1 fp32, 0.10 s for EdgeTAM and 0.06 s for fp16 on WebGPU, and
5.0 s, 0.75 s and 92 s on WebAssembly. The fp16 export takes a 512 by 512 image and the others 1024 by
1024, so its times are not a like-for-like comparison. Other applications were open (load average 2 to
5). A second WebGPU run gave the encoders and the memory attention within 3% of these times, except
the fp16 `memory_encoder` at 4.6 ms, and every decoder within 2 ms.

The fp16 differences are of the same size as [Firefox's](#the-fp16-graphs-in-firefox), and say as little
about whether the masks are good enough to track with.

## Cutie and XMem

`image_encoder`, `mask_encoder`, `object_transformer`, `decoder`, `pixel_readout` (Cutie) and
`key`, `value`, `hidden`, `decoder` (XMem) are opset 17 with every operator in the
`CPUExecutionProvider` table except `Constant`, which neither table lists and which did not prevent any session from being created, and, apart from `TopK`, `ConstantOfShape` and `Constant`, in the
WebGPU table. They ship with every initializer in external data that the `.onnx` files point at but
the repository does not contain: the page is expected to rebuild it from `weights.bin` (int8
per-output-channel for the large tensors) using `manifest.json`, then pass it to
`InferenceSession.create` as external data. The pixel and object memory and the frame loop are JavaScript the
publisher distributes separately. That is a port, not an evaluation, and was not started.

The one exception is `pixel_readout`, which has no weights. It contains `TopK`, which is absent
from the WebGPU operator table at `v1.29.0`. It created and ran on both `wasm` and `webgpu` at
1.29.0 on a synthetic size (1,024 memory entries, a 16 by 16 feature map), agreeing with Python to
1.5e-7. Which provider executed the `TopK` was not recorded, and the publisher's note that
1.22 lacked WebGPU `TopK`, and that a `ReduceMax` substitute is wrong for long rows, was not
tested at a real size. The Cutie README asks for 1.30 or later, which would mean changing the pinned
version; that is a decision for the task that adopts a graph, not this one.

## Mask quality against the server driver

Measured on 2026-12-22 for [#1978](https://github.com/Robomous/VisionSet/issues/1978), on the
repository's own SAM 2.1 Hiera-Tiny export, not on any third-party graph above. The browser side is
[`host_loop.mjs`](../../../../scripts/browser_models/sam21/host_loop.mjs), a JavaScript port of the
memory-bank assembly and of the pixel work around the graphs. The reference is the shipped server
driver on `facebook/sam2.1-hiera-tiny` at its admitted revision, fp32 on CUDA (`torch` 2.16.0,
`transformers` 5.27.1). **Both providers are a go: every gate passed.** That is a result about mask
quality in an evaluation script. It admits no model and ships no browser sequence target.

### Clip and gates

The clip, the seeds and the thresholds are the ones
[the server path was admitted with](../backend/model-admission.md#sam-21-mask-propagation), imported
from `scripts/verify_real_propagation.py` rather than restated: 16 generated frames of 384 by 288, in
a *motion* and an *occluder* scenario, with an ellipse seeded by its box on frame 8, a square by its
mask on frame 8 and the ellipse by its mask on frame 0. A seed on frame 8 is carried forward to the
end and then backward to the start. Each provider runs everything twice, with new sessions, new image
embeddings and a new memory bank; both runs share one page and one ONNX Runtime instance. A provider is a go when:

- every frame of every object is answered in both runs, with identical masks and no non-finite output;
- in *motion*, each object's IoU against ground truth averages at least 0.85, with no frame below 0.70;
- in both scenarios, each object agrees with the server driver to a mean IoU of at least 0.95;
- in both scenarios, each object's seeded frame agrees with the server driver's to at least 0.95.

As in the admission, the box seed is judged as boxes and *occluder* quality is recorded, not gated.
Two empty answers agree fully, and one empty answer scores 0. These are the admission's IoU
thresholds, not its whole gate. Three of its checks were not run: agreement with Meta's own predictor,
stopping early, and memory released after a session, the last two of which needed a sequence runtime
that did not exist then. The seeded frame is compared with the server driver's, where the admission
compares it with the single-image model's.

### Result

WebGPU and WebAssembly gave the same scores to four decimals, in both runs, so one column serves both.
Each cell is the mean over 16 frames, then the lowest frame.

| Object | IoU with ground truth, server | IoU with ground truth, browser | Agreement with the server |
| --- | --- | --- | --- |
| *motion*, ellipse, box at 8 | 0.968, 0.933 | 0.968, 0.933 | 1.0, 1.0 |
| *motion*, square, mask at 8 | 0.999, 0.999 | 0.999, 0.999 | 1.0, 0.9996 |
| *motion*, ellipse, mask at 0 | 0.997, 0.995 | 0.997, 0.995 | 0.9998, 0.9989 |
| *occluder*, ellipse, box at 8 | 0.955, 0.718 | 0.955, 0.718 | 1.0, 1.0 |
| *occluder*, square, mask at 8 | 0.877, 0.088 | 0.877, 0.088 | 0.9999, 0.9994 |
| *occluder*, ellipse, mask at 0 | 0.572, 0 | 0.572, 0 | 0.9997, 0.9984 |

The masks behind the two box rows also agreed with the server's to an IoU of 1.0 on every frame. In
the last row, both sides answered nothing on 5 of the 16 frames, 11 to 15, where the object is lost;
those count as full agreement, and the mean over the other 11 frames is 0.9995. No other row has such
a frame.

The two runs of each provider differed in no pixel. The browser loses the occluded objects on the
same frames as the server: [that limit](../backend/model-admission.md#sam-21-mask-propagation) is the
model's.

IoU is a loose test of a port, so stricter numbers were recorded beside the gates. The
preprocessed first frame matched the server processor's to 2.4e-7. For the ellipse seeded on frame 0
in *motion*, the mask logits of all 16 frames were within 2.8e-3 (WebGPU) and 1.0e-3 (WebAssembly) of
`host_loop.py` on ONNX Runtime Python, with no pixel of the 256 px mask different. Every browser mask
equals its own logits resized to the frame by PyTorch the way the server does it, pixel for pixel.

### Latency with a growing memory bank

The bank holds only the memories that exist, so the input of `memory_attention` grows until it has 7
memories. Medians in milliseconds, first run then second, upload and read-back included:

| Provider | `vision_encoder` | `mask_decoder` | `memory_encoder` | `memory_attention`, 1 memory | 4 memories | 7 memories |
| --- | --- | --- | --- | --- | --- | --- |
| WebGPU | 108, 94 | 69, 61 | 18, 15 | 45, 35 | 87, 85 | 156, 146 |
| WebAssembly, 4 threads | 8,418, 7,184 | 119, 118 | 330, 310 | 3,621, 3,037 | 6,106, 5,886 | 7,553, 8,463 |

With 7 memories, `memory_attention` took 133 to 253 ms in the first WebGPU run and 128 to 435 ms in
the second, where the 435 ms was one step on its own; the next slowest took 189 ms. On WebAssembly it
took 4.8 to 11.5 s and then 4.9 to 12.7 s. The very first WebGPU call took 100 ms, against 42 ms for
later ones of that shape.

**These timings are not a benchmark.** The machine was running unrelated work throughout. An earlier
measurement under a lighter load gave 0.24 s for a full-bank frame on WebGPU and 7.5 s on WebAssembly,
where these runs gave 0.31 to 0.35 s and 16 to 17 s, and one WebGPU measurement under a heavier load
gave 0.48 to 0.73 s. What holds across them is the
order of magnitude: WebAssembly gives the right masks at a speed that does not suit interactive use.

### What the comparison does not cover

- One machine, one browser version (Chrome 145), one WebGPU adapter (NVIDIA Blackwell, headed) and
  Linux. WebAssembly ran headless.
- A generated clip of 16 frames. No real footage was run, and more than 15 object pointers never
  occurred, so the cap of 16 was not reached.
- Point seeds, several seeded frames for one object, and corrections on a tracked frame.
- Where operators ran. ONNX Runtime may place some of a WebGPU session's operators on the CPU, and
  placement was not recorded.
- Cancelling and the download of 191 MB. The package's worker and the memory it holds were
  [measured separately](#a-long-sequence-in-the-package-worker).
- Hiera-Tiny only, in fp32.

## A long sequence in the package worker

Measured on 2026-12-22 for [#1745](https://github.com/Robomous/VisionSet/issues/1745) with
[`bench.mjs`](../../../../scripts/browser_models/sam21/README.md#a-long-sequence-in-the-worker): the
repository's own SAM 2.1 Hiera-Tiny export through the package's built worker, one run per provider, on a
generated 1280 by 720 clip with one object seeded by a box in the middle. Chrome 145 on Linux, an NVIDIA
Blackwell adapter for WebGPU, 4 threads for WebAssembly.

| | WebGPU, 120 frames | WebAssembly, 5 frames |
| --- | --- | --- |
| Load and probe, graphs already fetched | 2.2 s | 5.1 s |
| Step, median | 370 ms | 4.1 s |
| Step, 95th percentile | 408 ms | too few steps |
| Step, slowest | 674 ms | 5.0 s |
| Held by the session, peak | 12.0 MiB | 4.0 MiB |
| Renderer process, before load and peak resident | 101 MiB, 1,161 MiB | 102 MiB, 1,411 MiB |
| GPU process, before load and peak resident | 158 MiB, 511 MiB | 135 MiB, 244 MiB |
| GPU memory of the GPU process, before load and peak | 7 MiB, 7,540 MiB | 1 MiB, 17 MiB |

On WebGPU a step did not slow down along the clip: the median of each 20 steps stayed between 351 and
384 ms. The session held 12 MiB going forward and 7 MiB going backward.

- **GPU memory is the real cost, and no limit here bounds it.** 7.4 GiB is what `nvidia-smi` listed for
  Chrome's GPU process at its highest, which includes whatever ONNX Runtime keeps for reuse. When in the
  run it was reached was not recorded, so this does not say whether a longer clip would take more. A device
  with less memory was not tried.
- Five frames do not fill the memory bank, so the WebAssembly steps were still getting slower when the
  run ended.
- The machine was running other work, and each provider ran once. The page was cross-origin isolated; an
  app that is not gets one WebAssembly thread and is slower.

## Unsupported operators and explicit failure

Against the `v1.29.0` WebGPU operator table, across all graphs analysed, the operators outside it
are `ConstantOfShape`, `Identity`, `Mod`, `OneHot` and `TopK` (`Constant` is listed in neither table and did not prevent any session from being created).
Every one is in the `CPUExecutionProvider` table. Sessions containing `ConstantOfShape`,
`Identity`, `Mod` and `OneHot` were created and run with `executionProviders: ["webgpu"]`, so
ONNX Runtime accepted them; this evaluation did not record where each node was placed, so it does
not say how much of each graph ran on the GPU. [The execution policy](browser-inference.md#execution-policy)
already says the same about `prefer-webgpu`: a pass means it ran, not where.

No graph contained an operator that either provider rejected outright, so **"an unsupported
operator fails the session explicitly" was not observed for an operator.** What was observed is
the f16 case above: the device lacked a capability the graph needs, and ONNX Runtime refused with
`ERROR_CODE: 1` and a message naming the node and the missing feature, in two graphs at creation and
in three at the first run. No wrong numbers were returned in any failing case.

## What was not verified

- **Tracking quality of the third-party exports.** No real frame, no mask, no IoU. Every input was
  random. A graph agreeing with ONNX Runtime Python says the export is executed faithfully, not that the export is faithful
  to the model. The `square-zero-labs` README claims a worst per-frame IoU of 0.9967 against the
  PyTorch reference on a synthetic clip; that claim was not reproduced.
- **A multi-frame loop around the third-party exports.** Their memory bank, object-pointer handling,
  padding rules and temporal positional encoding table were not implemented, and nothing was chained
  from one graph's output to the next graph's input.
- **Tracking quality on real footage.** The repository's own export was compared with the server on a
  generated clip only, [with the limits listed there](#what-the-comparison-does-not-cover).
- **Other devices.** Two NVIDIA adapters with one driver on Linux, in two browsers, and one Apple GPU on
  macOS, in Chrome. No AMD, Intel or mobile GPU, no other Apple chip, and no Safari.
- **Mask quality of the fp16 graphs.** They run in Firefox and in Chrome on Apple Silicon; no clip was tracked with them.
- **Where nodes ran.** Operator placement was not profiled.
- **Memory.** For the third-party exports, JS heap only. For the repository's own export,
  [peaks were measured](#a-long-sequence-in-the-package-worker), but not when GPU memory peaked, what
  stays after a session closes, or a clip over 120 frames.
- **Latency under the app.** Timings are on the page's main thread with five repeats on random
  inputs, not through the package's worker, not under load, and not including download time. A 190 MB
  download was not timed.
- **Quantised variants.** The int8 and q4 exports (`onnx-community` image models, `auiphc` video
  models) were not run; their quantised operators are a separate coverage question.
- **ONNX Runtime Web other than 1.29.0.** Including 1.30 or later.
- **Provenance and licence of the weights.** Repository tags say Apache-2.0 or MIT. No export was
  rebuilt from its upstream checkpoint or compared against it by this evaluation, and none was
  admitted. The [repository's own export](#open-steps) is compared with its upstream, and is not
  admitted either.
- **Larger models.** Small, base-plus and large SAM 2.1, and SAM 3 trackers.

## Open steps

1. **Own the export.** Done for SAM 2.1 Hiera-Tiny:
   [`scripts/browser_models/sam21/`](../../../../scripts/browser_models/sam21/) exports it from the
   pinned upstream checkpoint, and its parity check fails unless the graphs match upstream over a
   12-frame synthetic clip, on ONNX Runtime Python on the CPU. The README there is the graph contract. It differs from the
   graphs measured above: the memory bank has a variable length and holds only the memories that
   exist, as upstream's does, where the third-party export takes a fixed one padded by
   duplication; a seed can be a mask as well as points; and the pointer encoding is inside
   `memory_attention`. [A browser has since run them](#mask-quality-against-the-server-driver),
   the growing attention input included.
   [The package's sequence runtime](browser-inference.md#sequence-sessions) can load them, but the app
   does not use it and nothing publishes them: where
   191 MB of graphs would be hosted, and what download is acceptable, is still open.
2. **Quality against the server path.** Done for the repository's own SAM 2.1 Hiera-Tiny export, on
   the generated clip: [Mask quality against the server driver](#mask-quality-against-the-server-driver).
3. **A second device class.** Done: [a second NVIDIA GPU, Firefox, and the fp16 graphs with
   `shader-f16`](#other-devices-and-browsers), then [an integrated GPU, in a Chrome that offers
   `shader-f16`](#chrome-on-apple-silicon).
4. **A probe, not a create.** Done: creation succeeded for graphs that then failed, so the sequence
   runtime [runs each graph once at load](browser-inference.md#the-load-probe) and refuses a model that
   does not answer.
5. **Decide the model surface.** Done:
   [sequence sessions](browser-inference.md#sequence-sessions) carry seeds in order, can be cancelled
   and are always released, and
   [the sequence memory stays in the worker](../decisions/the-sequence-memory-stays-in-the-worker.md).
   The real graphs [have been through that worker](#a-long-sequence-in-the-package-worker) in a benchmark.
6. **Cutie and XMem**, if a non-promptable mask-seeded tracker is wanted: the external-data rebuild,
   the frame loop port, and a decision about the ONNX Runtime Web version.

## Reproducing

Everything runs from a scratch directory outside the repository. Placeholders:

```bash
# Pinned graphs, one directory per repository, never inside the repository
curl -sL -o "<scratch>/<repo>/<path>" "https://huggingface.co/<repo>/resolve/<revision>/<path>"

# ONNX Runtime Web, scratch install only (this does not touch the repository's lockfiles)
npm install onnxruntime-web@1.29.0

# Operator tables at the matching tag
curl -s https://raw.githubusercontent.com/microsoft/onnxruntime/v1.29.0/js/web/docs/webgpu-operators.md
curl -s https://raw.githubusercontent.com/microsoft/onnxruntime/v1.29.0/docs/OperatorKernels.md
```

The harness is committed at
[`scripts/browser_models/temporal_eval/`](../../../../scripts/browser_models/temporal_eval/): a static
server that adds the two cross-origin isolation headers, Chrome launched through Playwright, on Linux with the
flags above and elsewhere with none, or the installed Firefox, a page that imports `ort.webgpu.bundle.min.mjs` and points `env.wasm.wasmPaths`
at the `asyncify` artifacts, and the loop described in [Protocol](#protocol). Its README gives the
commands. The weights, the inputs and the references are not committed.

Two things differ from the original run, and a re-run is a re-measurement, not a replay:

- The harness generates the inputs in the page from a fixed, documented seed (default 1742) with a
  mulberry32 generator and can write them out with `--dump-inputs`, so the Python reference in
  step 4 is computed from the bytes the browser used. The original run's seed was not recorded, so
  its inputs cannot be regenerated.
- It prints the WebAssembly thread count, `min(4, ceil(hardwareConcurrency / 2))` unless `--threads`
  overrides it, and refuses, with a non-zero exit and the error text, a graph that cannot be parsed,
  an operator outside the CPU kernel table, or a session that fails to create or run. The original
  run's thread count was not recorded.

The two Chrome 145 headed rows of the matrix hold the original run's numbers and were not re-measured.
On Linux the harness now also passes `--ozone-platform=x11`: on 2026-12-23 Chrome 145 did not finish starting on
this machine's Wayland session without it.

The [comparison with the server driver](#mask-quality-against-the-server-driver) has a script of its
own, [`quality.py`](../../../../scripts/browser_models/sam21/quality.py). It uses the same scratch
install, the graphs `export.py` and `parity.py` left, and the server checkpoint from the Hugging Face
cache; [the exporter's README](../../../../scripts/browser_models/sam21/README.md#quality-in-a-browser)
gives the commands.

## Scope

This page is an evaluation. It changes no runtime code and adds no model, so it adds no runtime
tests: the committed harness is the repeatable evidence. An operator-level explicit failure was not
observed (see [Unsupported operators and explicit failure](#unsupported-operators-and-explicit-failure)),
so enforcing it is for the runtime that adopts a graph, not for this evaluation.

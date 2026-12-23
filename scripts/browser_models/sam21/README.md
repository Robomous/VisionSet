# SAM 2.1 Hiera-Tiny exporter

Exports `facebookresearch/sam2`'s Hiera-Tiny checkpoint to five ONNX graphs that together track
one object through a clip, and checks them against upstream. It is a build-time tool: no
weights are committed and nothing is published.
[A sequence session](../../../docs/content/architecture/frontend/browser-inference.md#sequence-sessions)
can load these graphs, and the app does not use one.

```bash
uv sync --locked --group browser-models
uv run python scripts/browser_models/sam21/export.py
uv run python scripts/browser_models/sam21/parity.py
```

Output goes to `frontend/browser-inference/model-artifacts/sam2.1-hiera-tiny/`, which is
git-ignored. `--artifacts-dir` moves it, to another ignored location only. The upstream checkout
and the checkpoint are cached beside it and verified again on every run. Everything runs on the
CPU; the parity check, and the test that repeats it, take about seven minutes on a desktop one.

| File | Holds |
| --- | --- |
| `<graph>.onnx` | the five graphs below, opset 17, float32 |
| `LICENSE`, `PROVENANCE.md` | upstream's licence, and what was built from what |
| `build-report.json` | versions, hashes, the graph contract, and the parity verdict |
| `reference.json` | per-frame masks and scores from ONNX Runtime; present only after parity passed |

## Pin

| | |
| --- | --- |
| Source | `facebookresearch/sam2` at `2b90b9f5ceec907a1c18123530e92e794ad901a4` |
| Checkpoint | `sam2.1_hiera_tiny.pt`, 156,008,466 bytes |
| SHA-256 | `7402e0d864fa82708a20fbd15bc84245c2f26dff0eb43a4b5b93452deb34be69` |
| Licence | Apache-2.0, code and checkpoint |

The checkpoint URL names no revision, so the hash is the pin. Size and hash are checked before
`torch.load`, which runs with `weights_only=True`.

## Graphs

Batch is 1. Everything is `float32` except `memory_slots`, which is `int64`. The named axes are
dynamic and at least 1; every other axis is fixed. `export.py` asserts all of it, runs every graph
once and the two with dynamic axes at two or more sizes, and refuses a graph over its size ceiling.

| Graph | Inputs | Outputs |
| --- | --- | --- |
| `vision_encoder` (134.5 MB) | `pixel_values [1,3,1024,1024]` | `image_embeddings [1,256,64,64]`, `image_embeddings_no_memory [1,256,64,64]`, `high_res_features_0 [1,32,256,256]`, `high_res_features_1 [1,64,128,128]` |
| `mask_prompt` (3 KB) | `mask [1,1,1024,1024]`, 0 or 1 | `mask_prompt [1,1,256,256]`, `low_res_mask [1,1,256,256]` |
| `mask_decoder` (17.8 MB) | `image_embeddings`, `high_res_features_0`, `high_res_features_1`, `point_coords [1,num_points,2]`, `point_labels [1,num_points]`, `mask_prompt`, `has_mask_prompt [1]`, `multimask_output [1]` | `low_res_mask [1,1,256,256]`, `iou_prediction [1,1]`, `object_pointer [1,256]`, `object_score_logits [1,1]` |
| `memory_encoder` (5.6 MB) | `image_embeddings`, `low_res_mask`, `object_score_logits`, `is_prompted_frame [1]` | `memory_features [1,64,64,64]` |
| `memory_attention` (33.3 MB) | `image_embeddings`, `memory_features [num_memories,64,64,64]`, `memory_slots [num_memories]`, `object_pointers [num_pointers,256]`, `object_pointer_offsets [num_pointers]` | `conditioned_embeddings [1,256,64,64]` |

`wrapper.py` says which upstream code each graph stands for and what was rewritten to export it.

## What the host does

`host_loop.py` is the reference for this part, and the loop the parity check measures.

- **Frame.** Resize to 1024 x 1024 without keeping the aspect ratio, divide by 255, normalise by
  the ImageNet mean and standard deviation.
- **Seeded frame, points or box.** Run `mask_decoder` on `image_embeddings_no_memory`. Labels are 1
  positive, 0 negative; a box is its two corners labelled 2 and 3. `multimask_output` is 1 only for
  a single point. Coordinates are in the 1024 px frame.
- **Seeded frame, mask.** Run `mask_prompt`, whose `low_res_mask` is the frame's mask. Run
  `mask_decoder` on the plain `image_embeddings` with `has_mask_prompt` 1, `multimask_output` 0 and
  one point labelled -1, and keep only its `object_pointer`. The object score is 10. Refuse an
  empty mask.
- **Tracked frame.** Run `memory_attention`, then `mask_decoder` on its output with one point
  labelled -1 and `multimask_output` 1.
- **Every frame.** Run `memory_encoder` on the plain `image_embeddings`; `is_prompted_frame` is 1 on
  the seeded frame only. Keep `memory_features` (1 MiB) and `object_pointer` (1 KiB).
- **Memories.** The seeded frame in slot 0, and each of up to six previous frames at distance `d` in
  slot `7 - d`.
- **Pointers.** The seeded frame and up to 15 previous ones. The offset is the distance divided by
  `min(number of frames, 16) - 1`.
- **Mask.** Upsample `low_res_mask` bilinearly to the frame and cut at 0.

Two things must not be padded. The bank holds only the memories that exist: a repeated one takes
extra attention weight and changes the masks. An extra point labelled -1 changes the decoder's
attention.

## Parity

`parity.py` tracks a 12-frame synthetic clip (`fixture.py`) from five seeds: a mask, a box, one
point, a positive with a negative point, and a mask tracked backward. A sixth case, seeded by one
point, tracks an object that is gone from frames 4 to 7 and then returns, which takes the graphs
through a negative object score. A failed gate prints
`GATE FAILURE`, records `"status": "fail"`, removes `reference.json` and exits 1.

**Per graph**, ONNX Runtime against the eager module on the same inputs, largest absolute
difference:

| Output | Tolerance |
| --- | --- |
| `image_embeddings`, `image_embeddings_no_memory`, `high_res_features_0`, `high_res_features_1` | 1e-4 |
| `mask_prompt`, and that graph's `low_res_mask` | 1e-5 |
| `mask_decoder`: `low_res_mask`, `iou_prediction`, `object_pointer`, `object_score_logits` | 2e-3, 5e-5, 1e-4, 2e-4 |
| `memory_features` | 5e-4 |
| `conditioned_embeddings` | 1e-4 |

**Chained**, the whole loop on ONNX Runtime against upstream's own `track_step`, each side carrying
its own memory:

| Quantity, over every frame | Gate |
| --- | --- |
| `low_res_mask` logits | 0.05 |
| `object_pointer`, `object_score_logits`, `memory_features` | 5e-3, 1e-2, 1e-2 |
| Lowest frame IoU | at least 0.99 |
| Smallest mask where the object is present | 1,000 px of the 256 x 256 mask |
| Frames with a negative object score | the ones the clip hides the object in, on both sides |

The mask floor is there for the IoU gate: at 1,000 px, 0.99 allows about ten differing pixels, and a
click that caught only a small part of the object would leave one or two. The logit gate is still
the strict one: a bank with its spatial axes swapped can still score an IoU
above 0.99 on this clip while its logits move by more than 20.

### Not covered by parity

- A browser. Python ONNX Runtime on the CPU is the only runtime parity measures;
  [the next section](#quality-in-a-browser) is the one that runs Chrome.
- Tracking quality on real footage. The clip is synthetic, and its object is there or gone, never partly
  hidden.
- Several seeded frames, corrections on a tracked frame, or more than 11 pointers in the bank.
- `SAM2VideoPredictor`'s bfloat16 memories and its CUDA hole filling. The reference is float32.

## Quality in a browser

`host_loop.mjs` is the JavaScript port of `host_loop.py`, with the pixel work the server's processor
does around it: the frame and seed-mask resize, and the lift of `low_res_mask` to the frame.
`quality.py` runs it in Chrome on ONNX Runtime Web and compares its masks with the server's admitted
SAM 2.1 driver, on the clip, the seeds and the IoU thresholds that driver was admitted with. It does
not repeat the admission's other checks. The gates and the measured result are in
[the evaluation page](../../../docs/content/architecture/frontend/temporal-onnx-browser-evaluation.md#mask-quality-against-the-server-driver).

```bash
SCRATCH=/path/outside/the/repository
mkdir -p "$SCRATCH"
npm install --prefix "$SCRATCH" onnxruntime-web@1.29.0 playwright

uv run python scripts/browser_models/sam21/quality.py --scratch "$SCRATCH" --out "$SCRATCH/report.json"
```

It needs Chrome, a passing `parity.py`, and `facebook/sam2.1-hiera-tiny` in the Hugging Face cache at
the admitted revision with the server's own dependencies installed; it downloads nothing.
`--provider webgpu` or `--provider wasm` runs one of the two, `--device cpu` moves the server
reference off CUDA. WebGPU opens a Chrome window, and closing it ends the run; WebAssembly runs
headless. The exit status is 1 unless every provider asked for is a `go`.

The two passes over one clip are where `host_loop.mjs` goes further than `host_loop.py`: it carries
the object forward to the end and then backward to the start, and the backward pass attends to what
the forward one tracked, as the server's does.

## A long sequence in the worker

`bench.mjs` runs `@visionset/browser-inference`'s built sequence worker, not `host_loop.mjs`, on these
graphs. It generates a clip of moving discs in the page from a fixed seed, seeds it in the middle so that
both passes run, and reports how long each step takes and what is held in memory.

```bash
pnpm --filter @visionset/browser-inference build
node scripts/browser_models/sam21/bench.mjs --scratch "$SCRATCH" --provider webgpu --out "$SCRATCH/webgpu.json"
node scripts/browser_models/sam21/bench.mjs --scratch "$SCRATCH" --provider wasm --out "$SCRATCH/wasm.json"
```

`$SCRATCH` is the directory from [the previous section](#quality-in-a-browser); only its `playwright` is
used. WebGPU opens a Chrome window, WebAssembly runs headless. `--frames` (120 on WebGPU, 5 on
WebAssembly), `--objects` (1), `--width` and `--height` (1280 by 720) set the clip;
`--max-memory-bytes` sets the session's budget. The defaults aim at about a minute. Five frames do not fill the
memory bank, so a WebAssembly figure for a full one needs a larger `--frames`. A run that fails prints
the runtime's error code and exits with status 1.

| Figure | What it is |
| --- | --- |
| Load and probe | From creating the runtime to `loaded()`, without fetching the graphs. |
| Step | One result of `propagate`, seen from the page, without the time spent drawing the frame. |
| Session memory | `memoryBytes`, what the session itself holds. |
| Process memory | Resident memory of Chrome's renderer and GPU processes, on Linux only: before the graphs are fetched, and `VmHWM`, the most each has ever held. The renderer's includes the page, the clip and the graph bytes. |
| GPU memory | What `nvidia-smi` lists for Chrome's GPU process, sampled every half second or so, so a short spike can be missed. |

A figure that could not be measured is `null` in the report, with the reason. The page is served
cross-origin isolated, so WebAssembly gets up to four threads; an app served without those headers gets
one, and is slower.

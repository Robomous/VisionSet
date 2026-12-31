# Temporal ONNX browser evaluation harness

The measurement harness behind
[Temporal ONNX graphs in the browser: an evaluation](../../../docs/content/architecture/frontend/temporal-onnx-browser-evaluation.md).
It is an evaluation tool, not part of the Python distribution or the frontend workspace, and
nothing in the repository imports it. Weights, generated inputs and reference outputs live in a
scratch directory and are never committed.

## What it does

For every `<name>.onnx` in a directory:

1. Reads the graph's opsets and an `(domain, op_type)` histogram, walking subgraphs, and checks it
   against the ONNX Runtime operator tables when they are given.
2. Serves the graph and the scratch `onnxruntime-web` build from a local server that sends
   `Cross-Origin-Opener-Policy: same-origin` and `Cross-Origin-Embedder-Policy: require-corp`.
3. Opens the page in Chrome, or in the installed Firefox with `--browser firefox`. On Linux, Chrome
   gets `--enable-unsafe-webgpu --enable-features=Vulkan,WebGPU --use-angle=vulkan
   --ignore-gpu-blocklist --ozone-platform=x11`. On any other platform it gets no extra flags; macOS
   on Apple Silicon needs none. The page loads `ort.webgpu.bundle.min.mjs` and points
   `env.wasm.wasmPaths` at the `asyncify` artifacts.
4. For each provider, in a fresh session with `graphOptimizationLevel: "all"`: times session
   creation, runs once as warm-up, runs `--runs` more times and reports the median, counts
   non-finite output values, and compares outputs with the reference and with the first provider.
   Latency includes input upload and the read-back of every output.

Inputs come from a deterministic generator (mulberry32) seeded by `--seed` (default `1742`),
filled in declared input order: `float32` in [-1, 1), integer and boolean inputs in {0, 1}.
Symbolic input dimensions need a `--dim name=value`.

## Refusals

The harness never skips a graph silently. It exits non-zero when:

- a graph cannot be parsed, or has no nodes (exit 1);
- an operator, in any domain, is in no `CPUExecutionProvider` kernel table, when `--cpu-ops` is
  given (exit 3, before any browser starts);
- a session fails to create or to run on any provider, or a symbolic dimension has no `--dim`
  value; the report carries the error text and the process exits 1;
- an argument, the scratch install or a directory is missing, or the arguments contradict each other
  (exit 2);
- Firefox exits, or does not report within `--timeout` seconds (exit 1).

Operators outside the WebGPU table are reported under `outsideWebgpuTable`, not refused: ONNX
Runtime may place them on the CPU. The harness does not record where each node ran.

## Usage

```bash
SCRATCH=/path/outside/the/repository
mkdir -p "$SCRATCH" && cd "$SCRATCH"
npm install --prefix . onnxruntime-web@1.29.0 playwright
curl -s -o webgpu-operators.md https://raw.githubusercontent.com/microsoft/onnxruntime/v1.29.0/js/web/docs/webgpu-operators.md
curl -s -o OperatorKernels.md https://raw.githubusercontent.com/microsoft/onnxruntime/v1.29.0/docs/OperatorKernels.md

# Writes the generated inputs as <graph>/<input>.bin for the Python reference
node scripts/browser_models/temporal_eval/run.mjs \
  --scratch "$SCRATCH" --graphs "$SCRATCH/graphs/<repo>" \
  --webgpu-ops "$SCRATCH/webgpu-operators.md" --cpu-ops "$SCRATCH/OperatorKernels.md" \
  --dim num_points=1 --dump-inputs "$SCRATCH/inputs/<repo>" --runs 1

# After running ONNX Runtime Python on CPU over those inputs and writing
# <graph>/<output>.bin (little-endian, the output's dtype):
node scripts/browser_models/temporal_eval/run.mjs \
  --scratch "$SCRATCH" --graphs "$SCRATCH/graphs/<repo>" \
  --webgpu-ops "$SCRATCH/webgpu-operators.md" --cpu-ops "$SCRATCH/OperatorKernels.md" \
  --dim num_points=1 --reference "$SCRATCH/reference/<repo>" --out "$SCRATCH/report.json"
```

`--scratch` is the directory whose `node_modules` holds `playwright` and `onnxruntime-web`;
neither is a dependency of this repository.

### Other browsers and GPUs

```bash
# The installed Firefox, with a throwaway profile that turns WebGPU on; Playwright is not used
node scripts/browser_models/temporal_eval/run.mjs --browser firefox ...

# Chrome on one GPU of several, by its PCI device id (`lspci -nn`)
node scripts/browser_models/temporal_eval/run.mjs --headless --gpu-device-id 0x2786 ...
```

`--gpu-device-id` sets the Vulkan loader's `VK_LOADER_DEVICE_ID_FILTER`. It is refused outside
Linux, and with Firefox, which kept its own choice of GPU on the machine measured. There, Chrome needed
`--headless` with it: with a window it crashed on the second GPU. Always check `webgpuUsed` in the
report. Firefox leaves the names in it empty, so confirm its GPU from outside, for example with
`nvidia-smi`.

## Output

One JSON document on stdout (and `--out`): `environment` (seed, WebAssembly thread count,
`hardwareConcurrency`, `crossOriginIsolated`, onnxruntime-web version, user agent, WebGPU adapter
features, and `webgpuUsed`, the adapter ONNX Runtime ran on), `results` (one entry per graph and provider) and `coverage` (opsets, histogram and the
operators outside each table).

The WebAssembly thread count is `min(4, ceil(hardwareConcurrency / 2))` unless `--threads` is
given, and is always printed.

`server.mjs` and `chrome.mjs` are shared with
[the SAM 2.1 quality comparison](../sam21/README.md#quality-in-a-browser).

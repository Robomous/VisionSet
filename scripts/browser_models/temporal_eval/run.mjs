#!/usr/bin/env node
import { readdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { parseArgs } from "node:util";
import { launchChrome, loadChromium } from "./chrome.mjs";
import { launchFirefox } from "./firefox.mjs";
import { analyzeModel, parseCpuOperators, parseWebgpuOperators } from "./onnx_ops.mjs";
import { startServer } from "./server.mjs";

const USAGE = `usage: node run.mjs --scratch <dir> --graphs <dir> [options]

  --scratch <dir>        scratch directory holding node_modules with playwright and onnxruntime-web@1.29.0
  --graphs <dir>         directory of <name>.onnx files to evaluate
  --webgpu-ops <file>    js/web/docs/webgpu-operators.md at the matching ONNX Runtime tag
  --cpu-ops <file>       docs/OperatorKernels.md at the matching ONNX Runtime tag
  --dim <name=value>     value for a symbolic input dimension (repeatable)
  --reference <dir>      <graph>/<output>.bin files from ONNX Runtime Python (little-endian)
  --dump-inputs <dir>    write the generated inputs as <graph>/<input>.bin for the reference run
  --providers <list>     comma-separated, default wasm,webgpu
  --runs <n>             timed runs after one warm-up, default 5
  --seed <n>             seed of the input generator, default 1742
  --threads <n>          WebAssembly threads, default min(4, ceil(hardwareConcurrency / 2))
  --browser <name>       chrome (default) or firefox, the stable build installed on this machine
  --headless             open no window
  --gpu-device-id <hex>  chrome with --headless, on Linux: the only PCI device id the Vulkan loader offers, e.g. 0x2786
  --timeout <s>          give up on Firefox after this long, default 1800
  --out <file>           also write the JSON report here
`;

const fail = (code, message) => {
  console.error(`error: ${message}`);
  process.exit(code);
};

const { values } = parseArgs({
  options: {
    scratch: { type: "string" },
    graphs: { type: "string" },
    "webgpu-ops": { type: "string" },
    "cpu-ops": { type: "string" },
    dim: { type: "string", multiple: true, default: [] },
    reference: { type: "string" },
    "dump-inputs": { type: "string" },
    providers: { type: "string", default: "wasm,webgpu" },
    runs: { type: "string", default: "5" },
    seed: { type: "string", default: "1742" },
    threads: { type: "string" },
    browser: { type: "string", default: "chrome" },
    headless: { type: "boolean", default: false },
    "gpu-device-id": { type: "string" },
    timeout: { type: "string", default: "1800" },
    out: { type: "string" },
  },
});

if (!values.scratch || !values.graphs) {
  console.error(USAGE);
  process.exit(2);
}

if (!["chrome", "firefox"].includes(values.browser)) fail(2, `--browser is chrome or firefox, got "${values.browser}"`);
const gpu = values["gpu-device-id"];
if (gpu && !/^0x[0-9a-f]{4}$/i.test(gpu)) fail(2, `--gpu-device-id expects 0x and four hex digits, got "${gpu}"`);
if (gpu && values.browser === "firefox") fail(2, "--gpu-device-id works with chrome only: Firefox kept its own choice of GPU");
if (gpu && process.platform !== "linux") fail(2, "--gpu-device-id works on Linux only: it filters the Vulkan loader's devices");
const env = gpu ? { ...process.env, VK_LOADER_DEVICE_ID_FILTER: gpu } : process.env;

const scratch = path.resolve(values.scratch);
const ortDist = path.join(scratch, "node_modules", "onnxruntime-web", "dist");
const dims = {};
for (const pair of values.dim) {
  const [name, value] = pair.split("=");
  if (!name || !/^\d+$/.test(value ?? "")) fail(2, `--dim expects name=positive integer, got "${pair}"`);
  dims[name] = Number(value);
}

const graphNames = (await readdir(values.graphs).catch((e) => fail(2, `cannot read --graphs: ${e.message}`)))
  .filter((f) => f.endsWith(".onnx"))
  .map((f) => f.slice(0, -5))
  .sort();
if (graphNames.length === 0) fail(2, "no .onnx files in --graphs");

const webgpuOps = values["webgpu-ops"] ? parseWebgpuOperators(await readFile(values["webgpu-ops"], "utf8")) : null;
const cpuOps = values["cpu-ops"] ? parseCpuOperators(await readFile(values["cpu-ops"], "utf8")) : null;

const coverage = {};
for (const name of graphNames) {
  let analysis;
  try {
    analysis = analyzeModel(await readFile(path.join(values.graphs, `${name}.onnx`)));
  } catch (error) {
    fail(1, `${name}: graph cannot be parsed: ${error.message}`);
  }
  if (analysis.nodes === 0) fail(1, `${name}: graph has no nodes; refusing to evaluate it`);
  const outsideCpu = [];
  const outsideWebgpu = [];
  for (const key of Object.keys(analysis.histogram)) {
    const [domain, op] = key.split("::");
    if (cpuOps && !cpuOps.has(key) && key !== "ai.onnx::Constant") outsideCpu.push(key);
    if (webgpuOps && domain === "ai.onnx" && !webgpuOps.has(op)) outsideWebgpu.push(key);
  }
  coverage[name] = { ...analysis, outsideCpuTable: outsideCpu, outsideWebgpuTable: outsideWebgpu };
  if (outsideCpu.length > 0) {
    fail(3, `${name}: operators in no CPUExecutionProvider kernel table: ${outsideCpu.join(", ")}; refusing to run`);
  }
}

const config = {
  graphs: graphNames,
  providers: values.providers.split(","),
  runs: Number(values.runs),
  seed: Number(values.seed) >>> 0,
  threads: values.threads ? Number(values.threads) : undefined,
  dims,
  powerPreference: "high-performance",
  reference: Boolean(values.reference),
  dumpInputs: Boolean(values["dump-inputs"]),
};

const mounts = { ort: ortDist, graphs: values.graphs, ref: values.reference };
const serve = (extra) =>
  startServer({ mounts, dumpDir: values["dump-inputs"], manifest: { graphs: graphNames }, ...extra });
const { headless } = values;

const inChrome = async () => {
  const chromium = await loadChromium(scratch).catch((e) => fail(2, e.message));
  const server = await serve();
  const browser = await launchChrome(chromium, { headless, env });
  try {
    const page = await browser.newPage();
    page.on("pageerror", (error) => console.error(`page error: ${error.message}`));
    await page.goto(`http://127.0.0.1:${server.address().port}/`);
    await page.waitForFunction(() => window.harnessReady === true, null, { timeout: 60000 });
    return await page.evaluate((c) => window.runHarness(c), config);
  } finally {
    await browser.close();
    server.close();
  }
};

const inFirefox = async () => {
  let onReport;
  const reported = new Promise((resolve) => {
    onReport = resolve;
  });
  const server = await serve({ config, onReport });
  const browser = await launchFirefox(`http://127.0.0.1:${server.address().port}/?auto`, { headless, env });
  let timer;
  const expired = new Promise((resolve) => {
    timer = setTimeout(resolve, Number(values.timeout) * 1000, { fatal: `no report after ${values.timeout} s` });
  });
  const died = browser.exited.then(() => ({ fatal: "Firefox exited before it reported" }));
  try {
    return await Promise.race([reported, died, expired]);
  } finally {
    clearTimeout(timer);
    await browser.close();
    server.closeAllConnections();
    server.close();
  }
};

const report = await (values.browser === "firefox" ? inFirefox() : inChrome());
if (report.fatal) fail(1, report.fatal);

report.coverage = coverage;
const text = JSON.stringify(report, null, 2);
console.log(text);
if (values.out) await writeFile(values.out, `${text}\n`);

const failures = report.results.filter((r) => r.error);
for (const r of failures) console.error(`error: ${r.graph} on ${r.provider}: ${r.error}`);
process.exit(failures.length > 0 ? 1 : 0);

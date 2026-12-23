import * as ort from "/ort/ort.webgpu.bundle.min.mjs";

const mulberry32 = (seed) => {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
};

const ARRAYS = {
  float32: Float32Array,
  int32: Int32Array,
  int64: BigInt64Array,
  bool: Uint8Array,
  uint8: Uint8Array,
};

const fill = (type, size, next) => {
  const Array_ = ARRAYS[type];
  if (!Array_) throw new Error(`input type ${type} is not supported by the harness`);
  const data = new Array_(size);
  for (let i = 0; i < size; i += 1) {
    const u = next();
    if (type === "float32") data[i] = u * 2 - 1;
    else if (type === "int64") data[i] = BigInt(Math.floor(u * 2));
    else data[i] = Math.floor(u * 2);
  }
  return data;
};

const resolveShape = (meta, dims, graph) =>
  meta.shape.map((d) => {
    if (typeof d === "number" && d > 0) return d;
    if (typeof d === "string" && dims[d] !== undefined) return dims[d];
    throw new Error(`${graph}: input ${meta.name} has dimension ${JSON.stringify(d)} with no --dim value`);
  });

const median = (values) => {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.floor(sorted.length / 2)];
};

const heapMb = () => (performance.memory ? performance.memory.usedJSHeapSize / 1048576 : null);

const diff = (actual, expected) => {
  let max = 0;
  for (let i = 0; i < actual.length; i += 1) max = Math.max(max, Math.abs(Number(actual[i]) - Number(expected[i])));
  return max;
};

const nonFinite = (data) => {
  let count = 0;
  for (let i = 0; i < data.length; i += 1) if (typeof data[i] === "number" && !Number.isFinite(data[i])) count += 1;
  return count;
};

const post = async (url, bytes) => {
  const response = await fetch(url, { method: "POST", body: bytes });
  if (!response.ok) throw new Error(`POST ${url} failed: ${response.status}`);
};

const loadReference = async (graph, name, type) => {
  const response = await fetch(`/ref/${encodeURIComponent(graph)}/${encodeURIComponent(name)}.bin`);
  if (!response.ok) return null;
  return new ARRAYS[type](await response.arrayBuffer());
};

const runGraph = async (graph, provider, config, inputsFor) => {
  const record = { graph, provider };
  try {
    const bytes = new Uint8Array(await (await fetch(`/graphs/${encodeURIComponent(graph)}.onnx`)).arrayBuffer());
    const heapBefore = heapMb();
    const t0 = performance.now();
    const session = await ort.InferenceSession.create(bytes, {
      executionProviders: [provider],
      graphOptimizationLevel: "all",
    });
    record.createMs = performance.now() - t0;
    const feeds = inputsFor(session);
    const once = async () => {
      const start = performance.now();
      const outputs = await session.run(feeds);
      const data = {};
      for (const name of session.outputNames) data[name] = await outputs[name].getData();
      return { ms: performance.now() - start, data, outputs };
    };
    await once();
    const times = [];
    let last;
    for (let i = 0; i < config.runs; i += 1) {
      last = await once();
      times.push(last.ms);
    }
    record.runMs = median(times);
    record.runs = config.runs;
    record.heapMb = { beforeCreate: heapBefore, afterRun: heapMb() };
    record.outputs = {};
    for (const name of session.outputNames) {
      const tensor = last.outputs[name];
      const entry = { dims: tensor.dims, type: tensor.type, nonFinite: nonFinite(last.data[name]) };
      if (config.reference) {
        const expected = await loadReference(graph, name, tensor.type);
        entry.maxAbsDiffVsReference = expected ? diff(last.data[name], expected) : null;
      }
      record.outputs[name] = entry;
    }
    record.finalData = last.data;
    await session.release();
  } catch (error) {
    record.error = String(error?.message ?? error);
  }
  return record;
};

// Headless Chrome answers null to the first request on the machine measured, and an adapter after it.
const findAdapter = async (powerPreference) => {
  for (let attempt = 0; attempt < 5; attempt += 1) {
    const adapter = await navigator.gpu?.requestAdapter({ powerPreference });
    if (adapter) return adapter;
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  return null;
};

window.runHarness = async (config) => {
  ort.env.wasm.wasmPaths = "/ort/";
  const hardwareConcurrency = navigator.hardwareConcurrency;
  ort.env.wasm.numThreads = config.threads ?? Math.min(4, Math.ceil(hardwareConcurrency / 2));
  const { powerPreference } = config;
  ort.env.webgpu.powerPreference = powerPreference;
  const adapter = await findAdapter(powerPreference);
  const environment = {
    seed: config.seed,
    wasmThreads: ort.env.wasm.numThreads,
    hardwareConcurrency,
    crossOriginIsolated,
    ortVersion: ort.env.versions?.web,
    userAgent: navigator.userAgent,
    webgpu: adapter
      ? { features: [...adapter.features], info: adapter.info ? { vendor: adapter.info.vendor, architecture: adapter.info.architecture } : null }
      : null,
  };
  const results = [];
  for (const graph of config.graphs) {
    const inputsCache = {};
    const inputsFor = (session) => {
      if (inputsCache[graph]) return inputsCache[graph];
      const next = mulberry32(config.seed);
      const feeds = {};
      for (const name of session.inputNames) {
        const meta = session.inputMetadata.find((m) => m.name === name);
        const shape = resolveShape(meta, config.dims, graph);
        const size = shape.reduce((a, b) => a * b, 1);
        feeds[name] = new ort.Tensor(meta.type, fill(meta.type, size, next), shape);
      }
      inputsCache[graph] = feeds;
      return feeds;
    };
    const perProvider = [];
    for (const provider of config.providers) {
      const record = await runGraph(graph, provider, config, inputsFor);
      perProvider.push(record);
      if (config.dumpInputs && inputsCache[graph]) {
        for (const [name, tensor] of Object.entries(inputsCache[graph])) {
          await post(`/dump/${encodeURIComponent(graph)}/${encodeURIComponent(name)}.bin`, new Uint8Array(tensor.data.buffer.slice(0)));
        }
      }
    }
    if (perProvider.length === 2 && perProvider.every((r) => !r.error)) {
      let max = 0;
      for (const name of Object.keys(perProvider[0].finalData)) {
        max = Math.max(max, diff(perProvider[0].finalData[name], perProvider[1].finalData[name]));
      }
      perProvider[1].maxAbsDiffVsFirstProvider = max;
    }
    for (const r of perProvider) delete r.finalData;
    results.push(...perProvider);
  }
  if (config.providers.includes("webgpu")) {
    const used = await Promise.resolve(ort.env.webgpu.device).catch(() => null);
    environment.webgpuUsed = used?.adapterInfo
      ? { vendor: used.adapterInfo.vendor, architecture: used.adapterInfo.architecture, shaderF16: used.features.has("shader-f16") }
      : null;
  }
  return { environment, results };
};

window.harnessReady = true;

// A browser opened without an automation protocol fetches its configuration and posts the report.
if (new URLSearchParams(location.search).has("auto")) {
  let report;
  try {
    report = await window.runHarness(await (await fetch("/config.json")).json());
  } catch (error) {
    report = { fatal: String(error?.message ?? error) };
  }
  await post("/report", JSON.stringify(report));
}

import * as ort from "/ort/ort.webgpu.bundle.min.mjs";
import {
  boxSeed, carry, frameMask, maskSeed, preprocess,
} from "/host_loop.mjs";

const GRAPHS = ["vision_encoder", "mask_prompt", "mask_decoder", "memory_encoder", "memory_attention"];

const bytesOf = async (url) => {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`GET ${url} failed: ${response.status}`);
  return new Uint8Array(await response.arrayBuffer());
};

const save = async (name, array) => {
  const body = new Uint8Array(array.buffer, array.byteOffset, array.byteLength);
  const response = await fetch(`/dump/${name}`, { method: "POST", body });
  if (!response.ok) throw new Error(`POST ${name} failed: ${response.status}`);
};

const decode = async (scenario, frame, size) => {
  const blob = new Blob([await bytesOf(`/ref/${scenario}/${frame}.png`)], { type: "image/png" });
  const bitmap = await createImageBitmap(blob, {
    colorSpaceConversion: "none",
    premultiplyAlpha: "none",
  });
  if (bitmap.width !== size.width || bitmap.height !== size.height) {
    throw new Error(`frame ${frame} is ${bitmap.width} by ${bitmap.height}`);
  }
  const context = new OffscreenCanvas(size.width, size.height).getContext("2d", {
    willReadFrequently: true,
  });
  context.drawImage(bitmap, 0, 0);
  return context.getImageData(0, 0, size.width, size.height).data;
};

/** One set of sessions; `ms` collects what each graph took since it was last emptied. */
const openGraphs = async (provider) => {
  const sessions = {};
  const createMs = {};
  for (const name of GRAPHS) {
    const bytes = await bytesOf(`/graphs/${name}.onnx`);
    const start = performance.now();
    sessions[name] = await ort.InferenceSession.create(bytes, {
      executionProviders: [provider],
      graphOptimizationLevel: "all",
    });
    createMs[name] = performance.now() - start;
  }
  const opened = { createMs, ms: {}, nonFinite: 0 };
  opened.run = async (name, ...inputs) => {
    const session = sessions[name];
    if (inputs.length !== session.inputNames.length) throw new Error(`${name}: wrong input count`);
    const feeds = Object.fromEntries(
      inputs.map((t, i) => [session.inputNames[i], new ort.Tensor(t.type, t.data, t.dims)]),
    );
    const start = performance.now();
    const outputs = await session.run(feeds);
    const read = [];
    for (const output of session.outputNames) {
      const { type, dims } = outputs[output];
      read.push({ type, dims: [...dims], data: await outputs[output].getData() });
    }
    opened.ms[name] = (opened.ms[name] ?? 0) + performance.now() - start;
    for (const { data } of read) {
      for (let i = 0; i < data.length; i += 1) if (!Number.isFinite(data[i])) opened.nonFinite += 1;
    }
    return read;
  };
  opened.release = async () => {
    for (const session of Object.values(sessions)) await session.release();
  };
  return opened;
};

const seedOf = async (scenario, name, { kind, box }, size) =>
  kind === "box" ? boxSeed(box, size) : maskSeed(await bytesOf(`/ref/${scenario}/${name}.mask.bin`), size);

/** Every object of every scenario, on sessions and embeddings no other run has touched. */
const runOnce = async (provider, run, { scenarios, size, frames }) => {
  const graphs = await openGraphs(provider);
  const record = { createMs: graphs.createMs, steps: [] };
  try {
    for (const [scenario, seeds] of Object.entries(scenarios)) {
      const pixels = new Map();
      const encoded = new Map();
      const pixelsAt = async (frame) => {
        if (!pixels.has(frame)) {
          pixels.set(frame, preprocess(await decode(scenario, frame, size), size));
        }
        return pixels.get(frame);
      };
      const encodeOnce = async (name, ...inputs) => {
        if (name !== "vision_encoder") return graphs.run(name, ...inputs);
        if (!encoded.has(inputs[0])) encoded.set(inputs[0], await graphs.run(name, ...inputs));
        return encoded.get(inputs[0]);
      };
      if (run === 0) await save(`${run}/${scenario}/pixels.bin`, (await pixelsAt(0)).data);
      for (const [name, seed] of Object.entries(seeds)) {
        const prompt = await seedOf(scenario, name, seed, size);
        graphs.ms = {};
        for await (const step of carry(encodeOnce, frames, pixelsAt, prompt, seed.frame)) {
          const at = `${run}/${scenario}/${name}/${step.frame}`;
          await save(`${at}.logits.bin`, step.lowResMask);
          await save(`${at}.mask.bin`, frameMask(step.lowResMask, size));
          record.steps.push({
            scenario,
            object: name,
            frame: step.frame,
            objectScore: step.objectScore,
            ...step.bank,
            ms: graphs.ms,
          });
          graphs.ms = {};
        }
      }
    }
    record.nonFinite = graphs.nonFinite;
  } finally {
    await graphs.release();
  }
  return record;
};

window.runQuality = async (config) => {
  ort.env.wasm.wasmPaths = "/ort/";
  ort.env.wasm.numThreads =
    config.threads ?? Math.min(4, Math.ceil(navigator.hardwareConcurrency / 2));
  const adapter = await navigator.gpu?.requestAdapter();
  const environment = {
    wasmThreads: ort.env.wasm.numThreads,
    hardwareConcurrency: navigator.hardwareConcurrency,
    crossOriginIsolated,
    ortVersion: ort.env.versions?.web,
    userAgent: navigator.userAgent,
    webgpu: adapter
      ? {
          features: [...adapter.features],
          vendor: adapter.info?.vendor,
          architecture: adapter.info?.architecture,
        }
      : null,
  };
  const runs = [];
  let error = null;
  try {
    for (let run = 0; run < config.runs; run += 1) {
      runs.push(await runOnce(config.provider, run, config));
    }
  } catch (cause) {
    error = String(cause?.message ?? cause);
  }
  return { environment, runs, error };
};

window.harnessReady = true;

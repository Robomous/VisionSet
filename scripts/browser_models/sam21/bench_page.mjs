import {
  GRAPH_FILES, createClip, latencyOf, percentile, seedFrameOf, windowsOf,
} from "/bench_lib.mjs";

const bytesOf = async (url) => {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`GET ${url} failed: ${response.status}`);
  return new Uint8Array(await response.arrayBuffer());
};

const adapterOf = async () => {
  const adapter = await navigator.gpu?.requestAdapter();
  if (!adapter?.info) return null;
  const { vendor, architecture, device, description } = adapter.info;
  return { vendor, architecture, device, description };
};

window.runBench = async (config) => {
  const { capabilitiesOf } = await import("/ref/index.js");
  const { createSam21SequenceRuntime, readEnvironment } = await import("/ref/browser/index.js");
  const { policy, frames, objects, width, height, maxMemoryBytes } = config;
  const steps = [];
  const ious = [];
  let loadMs = null;
  let error = null;
  let runtime;
  try {
    const clip = createClip({ width, height, objects });
    const graphs = {};
    for (const [name, file] of Object.entries(GRAPH_FILES)) {
      graphs[name] = await bytesOf(`/graphs/${file}.onnx`);
    }
    const began = performance.now();
    runtime = createSam21SequenceRuntime({
      ...graphs,
      policy,
      limits: {
        maxFrames: frames,
        maxFramePixels: width * height,
        ...(maxMemoryBytes !== undefined && { maxMemoryBytes }),
      },
    });
    await runtime.loaded();
    loadMs = performance.now() - began;

    const seedFrame = seedFrameOf(frames);
    const session = await runtime.openSession({
      width,
      height,
      frameCount: frames,
      seeds: Array.from({ length: objects }, (_, i) => ({
        objectId: String(i),
        frame: seedFrame,
        prompt: { kind: "box", box: clip.box(i, seedFrame) },
      })),
    });
    let drawingMs = 0;
    const run = session.propagate((index) => {
      const start = performance.now();
      const image = clip.frame(index);
      drawingMs = performance.now() - start;
      return image;
    });
    for (;;) {
      const start = performance.now();
      const { value, done } = await run.next();
      const elapsed = performance.now() - start;
      if (done) break;
      steps.push({ frame: value.frame, ms: elapsed - drawingMs, memoryBytes: value.memoryBytes });
      for (const { objectId, mask } of value.objects) {
        ious.push(clip.iou(Number(objectId), value.frame, mask));
      }
    }
    await session.close();
  } catch (failure) {
    error = {
      code: failure?.code ?? null,
      message: String(failure?.message ?? failure),
      cause: failure?.cause === undefined ? null : String(failure.cause),
    };
  } finally {
    runtime?.dispose();
  }
  return {
    environment: {
      userAgent: navigator.userAgent,
      crossOriginIsolated,
      wasmThreads: capabilitiesOf(readEnvironment()).wasmThreads,
      adapter: config.provider === "webgpu" ? await adapterOf() : null,
    },
    error,
    loadMs,
    steps,
    latency: latencyOf(steps.map((step) => step.ms)),
    windows: windowsOf(steps),
    peakMemoryBytes: percentile(steps.map((step) => step.memoryBytes), 1),
    iou: {
      mean: ious.length === 0 ? null : ious.reduce((a, b) => a + b, 0) / ious.length,
      lowest: percentile(ious, 0),
    },
  };
};
window.harnessReady = true;

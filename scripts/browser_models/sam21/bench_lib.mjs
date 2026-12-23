/** The parts of the sequence benchmark that need neither a browser nor a graph. */

/** Enough steps for about a minute: some 0.3 s each on WebGPU, 7 to 17 s on WebAssembly. */
export const DEFAULT_FRAMES = { webgpu: 120, wasm: 5 };
export const POLICIES = { webgpu: "require-webgpu", wasm: "wasm-only" };
export const GRAPH_FILES = {
  visionEncoder: "vision_encoder",
  maskPrompt: "mask_prompt",
  maskDecoder: "mask_decoder",
  memoryEncoder: "memory_encoder",
  memoryAttention: "memory_attention",
};
export const SEED = 1745;
/** Below this many samples a 95th percentile is only the maximum under another name. */
export const P95_SAMPLES = 20;

const count = (name, text, { least = 1 } = {}) => {
  const value = Number(text);
  if (!/^\d+$/.test(text) || !Number.isSafeInteger(value) || value < least) {
    throw new Error(`--${name} must be a whole number of at least ${least}, not ${text}`);
  }
  return value;
};

export const configOf = (values) => {
  if (!values.scratch) throw new Error("--scratch is required: the directory playwright is installed in");
  if (!Object.hasOwn(DEFAULT_FRAMES, values.provider ?? "")) {
    throw new Error("--provider must be webgpu or wasm");
  }
  const config = {
    provider: values.provider,
    policy: POLICIES[values.provider],
    frames: count("frames", values.frames ?? String(DEFAULT_FRAMES[values.provider]), { least: 3 }),
    objects: count("objects", values.objects ?? "1"),
    width: count("width", values.width ?? "1280", { least: 64 }),
    height: count("height", values.height ?? "720", { least: 64 }),
  };
  if (values["max-memory-bytes"] !== undefined) {
    config.maxMemoryBytes = count("max-memory-bytes", values["max-memory-bytes"]);
  }
  return config;
};

/** Mid-clip, so the run goes forward to the end and then backward to the start. */
export const seedFrameOf = (frames) => Math.floor(frames / 2);

/** Nearest-rank, so the answer is always a value that was measured. */
export const percentile = (values, fraction) => {
  if (values.length === 0) return null;
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.max(0, Math.ceil(fraction * sorted.length) - 1)];
};

export const latencyOf = (values) => ({
  samples: values.length,
  median: percentile(values, 0.5),
  p95: values.length < P95_SAMPLES ? null : percentile(values, 0.95),
  ...(values.length < P95_SAMPLES && {
    p95Reason: `${values.length} steps are too few for a 95th percentile`,
  }),
  max: percentile(values, 1),
});

/** Steps in run order, cut into at most `most` consecutive windows of near-equal size. */
export const windowsOf = (steps, most = 6) => {
  const windows = Math.min(most, steps.length);
  return Array.from({ length: windows }, (_, i) => {
    const from = Math.floor((i * steps.length) / windows);
    const part = steps.slice(from, Math.floor(((i + 1) * steps.length) / windows));
    return {
      firstStep: from + 1,
      lastStep: from + part.length,
      medianMs: percentile(part.map((step) => step.ms), 0.5),
      maxMs: percentile(part.map((step) => step.ms), 1),
      maxMemoryBytes: percentile(part.map((step) => step.memoryBytes), 1),
    };
  });
};

/** `VmRSS` and `VmHWM` of a `/proc/<pid>/status` file in bytes; `null` for a line it lacks. */
export const parseStatus = (text) => {
  const field = (name) => {
    const found = new RegExp(`^${name}:\\s+(\\d+) kB$`, "m").exec(text);
    return found ? Number(found[1]) * 1024 : null;
  };
  return { rss: field("VmRSS"), peak: field("VmHWM") };
};

/** One process's memory in `nvidia-smi -q -x`, over every GPU; `null` when it is not listed. */
export const parseGpuMemory = (xml, pid) => {
  let total = null;
  for (const [, body] of xml.matchAll(/<process_info>([\s\S]*?)<\/process_info>/g)) {
    const used = /<used_memory>(\d+) MiB<\/used_memory>/.exec(body);
    if (Number(/<pid>(\d+)<\/pid>/.exec(body)?.[1]) !== pid || used === null) continue;
    total = (total ?? 0) + Number(used[1]) * 2 ** 20;
  }
  return total;
};

const random = (seed) => {
  let state = seed;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let mixed = Math.imul(state ^ (state >>> 15), 1 | state);
    mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 2 ** 32;
  };
};

/** Discs that swing sideways, each in its own lane, over a fixed mottled background. */
export const createClip = ({ width, height, objects }) => {
  const next = random(SEED);
  const cell = 16;
  const columns = Math.ceil(width / cell);
  const cells = Float64Array.from({ length: columns * Math.ceil(height / cell) }, next);
  const background = new Uint8Array(width * height * 3);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const shade = cells[Math.floor(y / cell) * columns + Math.floor(x / cell)];
      background.set([70 + 40 * shade, 90 + 40 * shade, 80 + 40 * shade], (y * width + x) * 3);
    }
  }
  const radius = Math.min(height / (2.6 * objects), width / 6);
  const discs = Array.from({ length: objects }, (_, i) => ({
    y: (height * (i + 0.5)) / objects,
    phase: 2 * Math.PI * next(),
    colour: [200 + 55 * next(), 60 + 80 * next(), 30 + 60 * next()],
  }));
  const centre = (object, frame) => [
    width / 2 + (width / 2 - radius) * 0.8 * Math.sin((2 * Math.PI * frame) / 97 + discs[object].phase),
    discs[object].y,
  ];

  const eachPixel = (object, frame, visit) => {
    const [cx, cy] = centre(object, frame);
    for (let y = Math.max(0, Math.floor(cy - radius)); y < Math.min(height, cy + radius); y += 1) {
      for (let x = Math.max(0, Math.floor(cx - radius)); x < Math.min(width, cx + radius); x += 1) {
        if ((x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2 <= radius ** 2) visit(y * width + x);
      }
    }
  };

  return {
    frame(index) {
      const rgb = background.slice();
      for (let i = 0; i < objects; i += 1) {
        eachPixel(i, index, (at) => rgb.set(discs[i].colour, at * 3));
      }
      return { width, height, rgb };
    },
    box(object, frame) {
      const [x, y] = centre(object, frame);
      return [x - radius, y - radius, x + radius, y + radius];
    },
    /** How well a mask covers the disc that was drawn. */
    iou(object, frame, mask) {
      let inside = 0;
      let drawn = 0;
      let answered = 0;
      for (const value of mask) answered += value;
      eachPixel(object, frame, (at) => {
        drawn += 1;
        inside += mask[at];
      });
      return inside / (drawn + answered - inside);
    },
  };
};

const MIB = 2 ** 20;
const ms = (value) => (value === null ? "-" : value.toFixed(0));
const mib = (value) => (value === null ? "-" : (value / MIB).toFixed(1));

export const tableOf = (report) => {
  const { config, result, processes, gpuMemory } = report;
  const lines = [
    `${config.provider}, ${config.frames} frames of ${config.width}x${config.height}, ${config.objects} object(s)`,
  ];
  if (result.loadMs !== null) lines.push(`load and probe   ${ms(result.loadMs)} ms`);
  if (result.steps.length > 0) {
    const { median, p95, max } = result.latency;
    lines.push(
      `step             median ${ms(median)} ms, p95 ${ms(p95)} ms, max ${ms(max)} ms`,
      `session memory   peak ${mib(result.peakMemoryBytes)} MiB`,
      `mask IoU         mean ${result.iou.mean.toFixed(3)}, lowest ${result.iou.lowest.toFixed(3)}`,
    );
  }
  for (const [name, { baseline, peak }] of Object.entries(processes)) {
    lines.push(`${`${name} process`.padEnd(17)}${mib(baseline)} MiB before load, peak ${mib(peak)} MiB resident`);
  }
  lines.push(`GPU memory       ${mib(gpuMemory.baseline)} MiB before load, peak ${mib(gpuMemory.peak)} MiB`);
  if (result.windows.length > 0) lines.push("steps        median ms    max ms   session MiB");
  for (const { firstStep, lastStep, medianMs, maxMs, maxMemoryBytes } of result.windows) {
    lines.push(
      `${`${firstStep}-${lastStep}`.padEnd(11)}${ms(medianMs).padStart(11)}${ms(maxMs).padStart(10)}${mib(maxMemoryBytes).padStart(14)}`,
    );
  }
  return lines.join("\n");
};

/**
 * The JavaScript port of `host_loop.py`: what the host keeps and passes per frame around the
 * exported SAM 2.1 graphs, plus the pixel work the server's processor does around them.
 *
 * No ONNX Runtime and no DOM here. A tensor is `{ type, data, dims }`, and `run(graph, ...inputs)`
 * is whatever executes a graph by name and resolves to its outputs in order.
 */

export const IMAGE_SIZE = 1024;
export const LOW_RES_SIZE = 256;
export const NUM_MEMORIES = 7; // the seeded frame and up to six tracked ones
export const MAX_POINTERS = 16; // the seeded frame and up to fifteen tracked ones
export const SEED_SCORE = 10; // upstream's object score for a frame whose mask was given

const IMAGE_MEAN = [0.485, 0.456, 0.406];
const IMAGE_STD = [0.229, 0.224, 0.225];

const float32 = (data, dims) => ({ type: "float32", data: Float32Array.from(data), dims });
const flag = (value) => float32([value ? 1 : 0], [1]);

/** For each output pixel, the source pixels it reads and their weights, at half-pixel centres. */
const taps = (size, target, antialias) => {
  const scale = size / target;
  const support = antialias ? Math.max(scale, 1) : 1;
  return Array.from({ length: target }, (_, at) => {
    const centre = (at + 0.5) * scale - 0.5;
    const found = new Map();
    let total = 0;
    for (let i = Math.ceil(centre - support); i <= Math.floor(centre + support); i += 1) {
      const weight = 1 - Math.abs(i - centre) / support;
      const source = Math.min(size - 1, Math.max(0, i));
      if (weight <= 0 || (support > 1 && source !== i)) continue;
      found.set(source, (found.get(source) ?? 0) + weight);
      total += weight;
    }
    return [...found].map(([source, weight]) => [source, weight / total]);
  });
};

/**
 * One plane, resized bilinearly. `round` rounds after each pass, columns before rows, which is
 * what the server's processor does to 8-bit pixels. Enlarging matched it exactly where measured;
 * shrinking can be one level off, because its weights are fixed-point and these are not.
 */
export const resizeBilinear = (plane, size, target, { antialias = true, round = false } = {}) => {
  const settle = round ? (value) => Math.floor(value + 0.5) : (value) => value;
  const across = taps(size.width, target.width, antialias);
  const down = taps(size.height, target.height, antialias);
  const wide = new Float64Array(target.width * size.height);
  for (let y = 0; y < size.height; y += 1) {
    for (let x = 0; x < target.width; x += 1) {
      let sum = 0;
      for (const [source, weight] of across[x]) sum += plane[y * size.width + source] * weight;
      wide[y * target.width + x] = settle(sum);
    }
  }
  const out = new Float32Array(target.width * target.height);
  for (let y = 0; y < target.height; y += 1) {
    for (let x = 0; x < target.width; x += 1) {
      let sum = 0;
      for (const [source, weight] of down[y]) sum += wide[source * target.width + x] * weight;
      out[y * target.width + x] = settle(sum);
    }
  }
  return out;
};

const SQUARE = { width: IMAGE_SIZE, height: IMAGE_SIZE };

/** An RGBA frame of any size as `pixel_values`. */
export const preprocess = (rgba, size) => {
  const area = IMAGE_SIZE * IMAGE_SIZE;
  const data = new Float32Array(3 * area);
  for (let channel = 0; channel < 3; channel += 1) {
    const plane = new Uint8Array(size.width * size.height);
    for (let i = 0; i < plane.length; i += 1) plane[i] = rgba[4 * i + channel];
    const resized = resizeBilinear(plane, size, SQUARE, { round: true });
    for (let i = 0; i < area; i += 1) {
      data[channel * area + i] = (resized[i] / 255 - IMAGE_MEAN[channel]) / IMAGE_STD[channel];
    }
  }
  return { type: "float32", data, dims: [1, 3, IMAGE_SIZE, IMAGE_SIZE] };
};

/** A seed from a binary mask of the frame's own size. */
export const maskSeed = (mask, size) => {
  if (!mask.some((value) => value > 0)) throw new Error("a seed mask must not be empty");
  const data = resizeBilinear(mask, size, SQUARE).map((value) => (value >= 0.5 ? 1 : 0));
  return { mask: { type: "float32", data, dims: [1, 1, IMAGE_SIZE, IMAGE_SIZE] } };
};

/** A seed from points in the frame's pixels: label 1 positive, 0 negative. */
export const pointSeed = (points, labels, size) => {
  if (points.length === 0) throw new Error("a seed needs at least one point");
  if (points.length !== labels.length) throw new Error("a seed needs one label per point");
  const scaled = points.flatMap(([x, y]) => [
    (x / size.width) * IMAGE_SIZE,
    (y / size.height) * IMAGE_SIZE,
  ]);
  return {
    points: float32(scaled, [1, points.length, 2]),
    labels: float32(labels, [1, points.length]),
  };
};

/** A box is its two corners, labelled 2 and 3. */
export const boxSeed = ([x0, y0, x1, y1], size) => pointSeed([[x0, y0], [x1, y1]], [2, 3], size);

/** Mask logits resized to the frame in one step, as the server's processor does. */
export const frameLogits = (lowRes, size) =>
  resizeBilinear(lowRes, { width: LOW_RES_SIZE, height: LOW_RES_SIZE }, size, { antialias: false });

export const frameMask = (lowRes, size) =>
  Uint8Array.from(frameLogits(lowRes, size), (value) => (value > 0 ? 1 : 0));

/**
 * The frames whose memory is attended to, and the slot of each: the seeded frame in slot 0, a
 * tracked frame at distance d in slot 7 - d. Only frames that exist are listed.
 */
export const selectMemories = (frame, seedFrame, tracked) => {
  const distance = (other) => Math.abs(frame - other);
  const near = [...tracked]
    .filter((other) => distance(other) >= 1 && distance(other) < NUM_MEMORIES)
    .sort((a, b) => distance(b) - distance(a));
  return {
    frames: [seedFrame, ...near],
    slots: [0, ...near.map((other) => NUM_MEMORIES - distance(other))],
  };
};

/** The frames whose object pointer is attended to, and the scaled distance of each. */
export const selectPointers = (frame, seedFrame, tracked, numFrames) => {
  const distance = (other) => Math.abs(frame - other);
  const furthest = Math.min(numFrames, MAX_POINTERS) - 1;
  const near = [...tracked]
    .filter((other) => distance(other) >= 1 && distance(other) <= furthest)
    .sort((a, b) => distance(a) - distance(b));
  const frames = [seedFrame, ...near];
  return { frames, offsets: frames.map((other) => distance(other) / furthest) };
};

/** The seeded frame, then forward to the last one, then backward from the seed to the first. */
export const carryOrder = (seedFrame, numFrames) => [
  ...Array.from({ length: numFrames - seedFrame }, (_, i) => seedFrame + i),
  ...Array.from({ length: seedFrame }, (_, i) => seedFrame - 1 - i),
];

const stack = (tensors) => {
  const [, ...rest] = tensors[0].dims;
  const width = tensors[0].data.length;
  const data = new Float32Array(width * tensors.length);
  tensors.forEach((tensor, i) => data.set(tensor.data, i * width));
  return { type: "float32", data, dims: [tensors.length, ...rest] };
};

/**
 * Seed one object and carry it over the whole clip, yielding each frame's answer as it is made.
 *
 * The backward pass keeps what the forward one tracked, as the server does. Every frame tracked
 * so far then lies on the side the pass comes from, so distance alone selects the same frames.
 */
export async function* carry(run, numFrames, pixelsAt, seed, seedFrame) {
  if (!(Number.isInteger(seedFrame) && seedFrame >= 0 && seedFrame < numFrames)) {
    throw new Error(`the seeded frame ${seedFrame} is not one of ${numFrames}`);
  }
  const noMask = float32(new Float32Array(LOW_RES_SIZE ** 2), [1, 1, LOW_RES_SIZE, LOW_RES_SIZE]);
  const noPoint = [float32([0, 0], [1, 1, 2]), float32([-1], [1, 1])];
  const kept = new Map();

  for (const frame of carryOrder(seedFrame, numFrames)) {
    const seeded = frame === seedFrame;
    const [embeddings, noMemory, ...highRes] = await run("vision_encoder", await pixelsAt(frame));
    let mask, pointer, score;
    let bank = { memories: 0, pointers: 0 };

    if (seeded && seed.mask) {
      const [prompt, lowRes] = await run("mask_prompt", seed.mask);
      const decoded = await run(
        "mask_decoder", embeddings, ...highRes, ...noPoint, prompt, flag(true), flag(false),
      );
      [mask, pointer, score] = [lowRes, decoded[2], float32([SEED_SCORE], [1, 1])];
    } else if (seeded) {
      [mask, , pointer, score] = await run(
        "mask_decoder", noMemory, ...highRes, seed.points, seed.labels, noMask, flag(false),
        flag(seed.labels.data.length === 1),
      );
    } else {
      const tracked = [...kept.keys()].filter((other) => other !== seedFrame);
      const memories = selectMemories(frame, seedFrame, tracked);
      const pointers = selectPointers(frame, seedFrame, tracked, numFrames);
      bank = { memories: memories.frames.length, pointers: pointers.frames.length };
      const [conditioned] = await run(
        "memory_attention",
        embeddings,
        stack(memories.frames.map((other) => kept.get(other).memory)),
        { type: "int64", data: BigInt64Array.from(memories.slots, BigInt), dims: [bank.memories] },
        stack(pointers.frames.map((other) => kept.get(other).pointer)),
        float32(pointers.offsets, [bank.pointers]),
      );
      [mask, , pointer, score] = await run(
        "mask_decoder", conditioned, ...highRes, ...noPoint, noMask, flag(false), flag(true),
      );
    }

    const [memory] = await run("memory_encoder", embeddings, mask, score, flag(seeded));
    kept.set(frame, { memory, pointer });
    yield { frame, lowResMask: mask.data, objectScore: score.data[0], bank };
  }
}

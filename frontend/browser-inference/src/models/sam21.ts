/**
 * The arithmetic around the exported SAM 2.1 graphs, ported from
 * `scripts/browser_models/sam21/host_loop.mjs`, which is what the mask-quality evaluation
 * measured. `sequenceHost.test.ts` holds the two to identical graph inputs.
 */
import { InferenceRuntimeError } from "../errors.js";
import type { PixelImage } from "./promptable.js";
import type { SequencePass, SequencePrompt } from "./sequence.js";
import type { ModelTensor } from "./session.js";

export const SAM21 = Object.freeze({
  imageSize: 1024,
  lowResSize: 256,
  /** The seeded frame and up to six tracked ones. */
  memories: 7,
  /** The seeded frame and up to fifteen tracked ones. */
  pointers: 16,
  /** Upstream's object score for a frame whose mask was given. */
  seedScore: 10,
} as const);

/** The five graphs `scripts/browser_models/sam21/` exports, as bytes. */
export interface Sam21Graphs {
  readonly visionEncoder: Uint8Array;
  readonly maskPrompt: Uint8Array;
  readonly maskDecoder: Uint8Array;
  readonly memoryEncoder: Uint8Array;
  readonly memoryAttention: Uint8Array;
}

export const SAM21_GRAPHS = [
  "visionEncoder",
  "maskPrompt",
  "maskDecoder",
  "memoryEncoder",
  "memoryAttention",
] as const satisfies ReadonlyArray<keyof Sam21Graphs>;

interface Size {
  readonly width: number;
  readonly height: number;
}

const IMAGE_MEAN = [0.485, 0.456, 0.406] as const;
const IMAGE_STD = [0.229, 0.224, 0.225] as const;
const SQUARE: Size = { width: SAM21.imageSize, height: SAM21.imageSize };
const LOW_RES: Size = { width: SAM21.lowResSize, height: SAM21.lowResSize };

export function float32(data: ArrayLike<number>, dims: readonly number[]): ModelTensor {
  return { type: "float32", data: Float32Array.from(data), dims };
}

export function flag(value: boolean): ModelTensor {
  return float32([value ? 1 : 0], [1]);
}

interface Taps {
  /** Output pixel `i` reads the entries from `starts[i]` up to `starts[i + 1]`. */
  readonly starts: Uint32Array;
  readonly sources: Uint32Array;
  readonly weights: Float64Array;
}

/** For each output pixel, the source pixels it reads and their weights, at half-pixel centres. */
function tapsOf(size: number, target: number, antialias: boolean): Taps {
  const scale = size / target;
  const support = antialias ? Math.max(scale, 1) : 1;
  const starts = new Uint32Array(target + 1);
  const sources: number[] = [];
  const weights: number[] = [];
  for (let at = 0; at < target; at += 1) {
    const centre = (at + 0.5) * scale - 0.5;
    const found = new Map<number, number>();
    let total = 0;
    for (let i = Math.ceil(centre - support); i <= Math.floor(centre + support); i += 1) {
      const weight = 1 - Math.abs(i - centre) / support;
      const source = Math.min(size - 1, Math.max(0, i));
      if (weight <= 0 || (support > 1 && source !== i)) continue;
      found.set(source, (found.get(source) ?? 0) + weight);
      total += weight;
    }
    for (const [source, weight] of found) {
      sources.push(source);
      weights.push(weight / total);
    }
    starts[at + 1] = sources.length;
  }
  return { starts, sources: Uint32Array.from(sources), weights: Float64Array.from(weights) };
}

/**
 * One plane, resized bilinearly. `round` rounds after each pass, columns before rows, which
 * is what the reference processor does to 8-bit pixels.
 */
export function resizeBilinear(
  plane: ArrayLike<number>,
  size: Size,
  target: Size,
  { antialias = true, round = false } = {},
): Float32Array {
  const across = tapsOf(size.width, target.width, antialias);
  const down = tapsOf(size.height, target.height, antialias);
  const wide = new Float64Array(target.width * size.height);
  for (let y = 0; y < size.height; y += 1) {
    for (let x = 0; x < target.width; x += 1) {
      let sum = 0;
      for (let tap = across.starts[x]!; tap < across.starts[x + 1]!; tap += 1) {
        sum += plane[y * size.width + across.sources[tap]!]! * across.weights[tap]!;
      }
      wide[y * target.width + x] = round ? Math.floor(sum + 0.5) : sum;
    }
  }
  const out = new Float32Array(target.width * target.height);
  for (let y = 0; y < target.height; y += 1) {
    for (let x = 0; x < target.width; x += 1) {
      let sum = 0;
      for (let tap = down.starts[y]!; tap < down.starts[y + 1]!; tap += 1) {
        sum += wide[down.sources[tap]! * target.width + x]! * down.weights[tap]!;
      }
      out[y * target.width + x] = round ? Math.floor(sum + 0.5) : sum;
    }
  }
  return out;
}

export function pixelValues(image: PixelImage): ModelTensor {
  const area = SAM21.imageSize ** 2;
  const data = new Float32Array(3 * area);
  const plane = new Uint8Array(image.width * image.height);
  for (let channel = 0; channel < 3; channel += 1) {
    for (let i = 0; i < plane.length; i += 1) plane[i] = image.rgb[3 * i + channel]!;
    const resized = resizeBilinear(plane, image, SQUARE, { round: true });
    const mean = IMAGE_MEAN[channel]!;
    const std = IMAGE_STD[channel]!;
    for (let i = 0; i < area; i += 1) data[channel * area + i] = (resized[i]! / 255 - mean) / std;
  }
  return { type: "float32", data, dims: [1, 3, SAM21.imageSize, SAM21.imageSize] };
}

export type EncodedSeed =
  | { readonly kind: "mask"; readonly mask: ModelTensor }
  | { readonly kind: "points"; readonly points: ModelTensor; readonly labels: ModelTensor };

function pointSeed(
  points: ReadonlyArray<readonly [number, number]>,
  labels: readonly number[],
  size: Size,
): EncodedSeed {
  const scaled = points.flatMap(([x, y]) => [
    (x / size.width) * SAM21.imageSize,
    (y / size.height) * SAM21.imageSize,
  ]);
  return {
    kind: "points",
    points: float32(scaled, [1, points.length, 2]),
    labels: float32(labels, [1, points.length]),
  };
}

export function encodeSeed(prompt: SequencePrompt, size: Size): EncodedSeed {
  switch (prompt.kind) {
    case "points":
      return pointSeed(
        [...prompt.positive, ...prompt.negative],
        [...prompt.positive.map(() => 1), ...prompt.negative.map(() => 0)],
        size,
      );
    case "box": {
      const [x0, y0, x1, y1] = prompt.box;
      return pointSeed([[x0, y0], [x1, y1]], [2, 3], size);
    }
    case "mask": {
      const inside = Uint8Array.from(prompt.mask, (value) => (value > 0 ? 1 : 0));
      const data = resizeBilinear(inside, size, SQUARE).map((value) => (value >= 0.5 ? 1 : 0));
      if (!data.includes(1)) {
        throw new InferenceRuntimeError(
          "prompt-rejected",
          "this mask seed is too small: nothing of it is left at the model's own resolution",
        );
      }
      return {
        kind: "mask",
        mask: { type: "float32", data, dims: [1, 1, SAM21.imageSize, SAM21.imageSize] },
      };
    }
  }
}

/** Mask logits lifted to the frame and cut at 0. */
export function frameMask(lowRes: ArrayLike<number>, size: Size): Uint8Array {
  const logits = resizeBilinear(lowRes, LOW_RES, size, { antialias: false });
  return Uint8Array.from(logits, (value) => (value > 0 ? 1 : 0));
}

/** The seeded frame in slot 0, and each tracked frame at distance d in slot 7 - d. */
export function selectMemories(
  frame: number,
  seedFrame: number,
  tracked: readonly number[],
): { readonly frames: readonly number[]; readonly slots: readonly number[] } {
  const distance = (other: number) => Math.abs(frame - other);
  const near = tracked
    .filter((other) => distance(other) >= 1 && distance(other) < SAM21.memories)
    .sort((a, b) => distance(b) - distance(a));
  return {
    frames: [seedFrame, ...near],
    slots: [0, ...near.map((other) => SAM21.memories - distance(other))],
  };
}

function furthestPointer(frameCount: number): number {
  return Math.min(frameCount, SAM21.pointers) - 1;
}

export function selectPointers(
  frame: number,
  seedFrame: number,
  tracked: readonly number[],
  frameCount: number,
): { readonly frames: readonly number[]; readonly offsets: readonly number[] } {
  const distance = (other: number) => Math.abs(frame - other);
  const furthest = furthestPointer(frameCount);
  const near = tracked
    .filter((other) => distance(other) >= 1 && distance(other) <= furthest)
    .sort((a, b) => distance(a) - distance(b));
  const frames = [seedFrame, ...near];
  return { frames, offsets: frames.map((other) => distance(other) / furthest) };
}

/**
 * Whether any step an object still has after `frame` can select what was kept for `kept`.
 * The backward pass attends to what the forward one tracked, so a frame just after the seed
 * stays needed until the object has turned round.
 */
export function stillNeeded(
  kept: number,
  frame: number,
  pass: SequencePass,
  seedFrame: number,
  frameCount: number,
): { readonly memory: boolean; readonly pointer: boolean } {
  let nearest = Infinity;
  if (pass === "forward") {
    if (frame + 1 < frameCount) nearest = Math.abs(frame + 1 - kept);
    if (seedFrame > 0) nearest = Math.min(nearest, Math.abs(kept - (seedFrame - 1)));
  } else if (frame > 0) {
    nearest = Math.abs(kept - (frame - 1));
  }
  if (kept === seedFrame) return { memory: nearest < Infinity, pointer: nearest < Infinity };
  return { memory: nearest < SAM21.memories, pointer: nearest <= furthestPointer(frameCount) };
}

/** Tensors of one shape joined along their first axis. */
export function stack(tensors: readonly ModelTensor[]): ModelTensor {
  const [first] = tensors as [ModelTensor];
  const width = first.data.length;
  const data = new Float32Array(width * tensors.length);
  tensors.forEach((tensor, i) => data.set(tensor.data as Float32Array, i * width));
  return { type: "float32", data, dims: [tensors.length, ...first.dims.slice(1)] };
}

export function memorySlots(slots: readonly number[]): ModelTensor {
  return { type: "int64", data: BigInt64Array.from(slots, BigInt), dims: [slots.length] };
}

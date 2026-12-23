import type { ExecutionPolicy, ExecutionProvider } from "../capabilities.js";
import { InferenceRuntimeError } from "../errors.js";
import type { PixelImage } from "./promptable.js";

/** An object id longer than this is refused. */
export const MAX_OBJECT_ID_LENGTH = 512;

/**
 * `prefer-webgpu` is not among them: ONNX Runtime answers a missing adapter by moving to
 * WebAssembly without saying so, and there one frame of these graphs takes many seconds.
 */
export type SequenceExecutionPolicy = Exclude<ExecutionPolicy, "prefer-webgpu">;

export function requireSequencePolicy(
  policy: ExecutionPolicy = "require-webgpu",
): SequenceExecutionPolicy {
  if (policy !== "require-webgpu" && policy !== "wasm-only") {
    throw new RangeError(
      `A sequence runtime runs under "require-webgpu" or "wasm-only", not ${JSON.stringify(policy)}.`,
    );
  }
  return policy;
}

/** What one sequence session may ask for. Anything over a limit fails with `budget-exceeded`. */
export interface SequenceLimits {
  /** Frames in one sequence. */
  readonly maxFrames: number;
  /** Pixels in one frame, width times height. */
  readonly maxFramePixels: number;
  /**
   * Bytes the worker may keep for a session between steps: its encoded seeds and the memories
   * and pointers of the frames it still looks back at. The loaded graphs, ONNX Runtime's own
   * heap, GPU buffers and what one step allocates and frees are not in it.
   */
  readonly maxMemoryBytes: number;
}

export const DEFAULT_SEQUENCE_LIMITS: SequenceLimits = Object.freeze({
  /** The server's `MAX_SEQUENCE_FRAMES`. */
  maxFrames: 300,
  maxFramePixels: 4096 * 4096,
  maxMemoryBytes: 512 * 1024 * 1024,
});

export function requireSequenceLimits(stated: Partial<SequenceLimits> = {}): SequenceLimits {
  const limit = (name: keyof SequenceLimits): number => {
    const value = stated[name] ?? DEFAULT_SEQUENCE_LIMITS[name];
    if (!isCount(value)) {
      throw new RangeError(`${name} must be a positive safe integer, not ${String(value)}.`);
    }
    return value;
  };
  return {
    maxFrames: limit("maxFrames"),
    maxFramePixels: limit("maxFramePixels"),
    maxMemoryBytes: limit("maxMemoryBytes"),
  };
}

/** The limits that need nothing but the request. Bytes are only known where the graphs are. */
export function requireWithinLimits(request: SequenceRequest, limits: SequenceLimits): void {
  const { width, height, frameCount } = request;
  if (frameCount > limits.maxFrames) {
    throw new InferenceRuntimeError(
      "budget-exceeded",
      `This sequence has ${frameCount} frames and maxFrames is ${limits.maxFrames}. ` +
        "Use a shorter clip, or raise maxFrames.",
    );
  }
  if (width * height > limits.maxFramePixels) {
    throw new InferenceRuntimeError(
      "budget-exceeded",
      `A ${width} by ${height} frame has ${width * height} pixels and maxFramePixels is ` +
        `${limits.maxFramePixels}. Use smaller frames, or raise maxFramePixels.`,
    );
  }
}

/** What to follow, in the frame's own pixels. A mask is one byte per pixel, non-zero inside. */
export type SequencePrompt =
  | {
      readonly kind: "points";
      readonly positive: ReadonlyArray<readonly [number, number]>;
      readonly negative: ReadonlyArray<readonly [number, number]>;
    }
  | { readonly kind: "box"; readonly box: readonly [number, number, number, number] }
  | { readonly kind: "mask"; readonly mask: Uint8Array };

/** One object, and the one frame that says what it is. */
export interface SequenceSeed {
  readonly objectId: string;
  readonly frame: number;
  readonly prompt: SequencePrompt;
}

/** An ordered run of `frameCount` frames of one size, and the objects to carry through it. */
export interface SequenceRequest {
  readonly width: number;
  readonly height: number;
  readonly frameCount: number;
  readonly seeds: readonly SequenceSeed[];
}

export interface SequenceObjectResult {
  readonly objectId: string;
  /** One byte per pixel, `0` or `1`, at the frame's size. All zero when the object is not found. */
  readonly mask: Uint8Array;
  /** The model's raw object logit, not a probability. */
  readonly objectScore: number;
}

/**
 * The answer to one step.
 *
 * Frames come in the order the model visits them: forward from the earliest seeded frame to
 * the last, then backward from the latest seeded frame to the first. Each object is answered
 * exactly once per frame, but a frame between two seeded ones is visited twice, with
 * different objects each time.
 */
export interface SequenceFrameResult {
  readonly sessionId: string;
  /** The seeds this answers: starts at 1 and rises by one with every `updateSeeds`. */
  readonly revision: number;
  readonly frame: number;
  /** Steps done so far, this one included, out of `total`. */
  readonly completed: number;
  readonly total: number;
  readonly objects: readonly SequenceObjectResult[];
  /** Bytes the worker keeps for this session after this step; what `maxMemoryBytes` bounds. */
  readonly memoryBytes: number;
}

export interface SequenceSession {
  readonly id: string;
  readonly revision: number;
  /**
   * Carry the seeds through the clip from the start, one result per step.
   *
   * `frameAt` is asked for one frame at a time and may be asked for the same one twice.
   * Starting another run, replacing the seeds, opening another session or closing this one
   * ends the run with `session-superseded`; aborting `signal` ends it with `cancelled`.
   * An ended run yields nothing more, whatever the worker still answers.
   */
  propagate(
    frameAt: (frame: number) => PixelImage | Promise<PixelImage>,
    options?: { readonly signal?: AbortSignal },
  ): AsyncGenerator<SequenceFrameResult, void, undefined>;
  /**
   * Replace every seed and forget what the old ones produced.
   *
   * Invalid seeds reject and change nothing. A mask too small to survive the model's own
   * resize, and seeds that need more than `maxMemoryBytes`, are only found by the worker:
   * those reject too, but leave the session without seeds until the next `updateSeeds`.
   */
  updateSeeds(seeds: readonly SequenceSeed[]): Promise<void>;
  /** End any run and release the session's memory. Idempotent. */
  close(): Promise<void>;
}

/** One worker, and at most one open session: opening another supersedes the last. */
export interface SequenceSegmentationRuntime {
  /** The initialization result, exactly as `BrowserInferenceRuntime.ready` gives it. */
  ready(): Promise<readonly ExecutionProvider[]>;
  /**
   * Settles once every graph has been loaded and has run once on this device. A rejection is
   * final for this runtime, and is what `openSession` rejects with.
   */
  loaded(): Promise<void>;
  openSession(
    request: SequenceRequest,
    options?: { readonly signal?: AbortSignal },
  ): Promise<SequenceSession>;
  dispose(): void;
}

function refuse(message: string): never {
  throw new InferenceRuntimeError("prompt-rejected", message);
}

function isCount(value: number): boolean {
  return Number.isSafeInteger(value) && value > 0;
}

function requireOnFrame(x: number, y: number, width: number, height: number, what: string): void {
  // Inclusive at both ends, as `requireAnswerablePrompt` in `efficientSam.ts` is.
  if (!(x >= 0 && x <= width && y >= 0 && y <= height)) {
    refuse(`${what} (${x}, ${y}) is not on this frame, which is ${width} by ${height} pixels`);
  }
}

function requirePrompt(prompt: SequencePrompt, width: number, height: number): void {
  switch (prompt.kind) {
    case "points":
      if (prompt.positive.length === 0) refuse("a points seed needs at least one positive point");
      for (const [x, y] of [...prompt.positive, ...prompt.negative]) {
        requireOnFrame(x, y, width, height, "the point");
      }
      return;
    case "box": {
      const [x0, y0, x1, y1] = prompt.box;
      requireOnFrame(x0, y0, width, height, "the box corner");
      requireOnFrame(x1, y1, width, height, "the box corner");
      if (x1 <= x0 || y1 <= y0) refuse("a box seed needs a positive width and height");
      return;
    }
    case "mask":
      if (prompt.mask.length !== width * height) {
        refuse(`a mask seed is one byte per pixel: ${width * height}, not ${prompt.mask.length}`);
      }
      if (!prompt.mask.some((value) => value > 0)) refuse("a mask seed must not be empty");
      return;
    default:
      refuse("a seed is points, a box or a mask");
  }
}

export function requireUsableSequence(request: SequenceRequest): void {
  const { width, height, frameCount, seeds } = request;
  if (!isCount(width) || !isCount(height)) refuse(`a frame cannot be ${width} by ${height} pixels`);
  if (!isCount(frameCount)) refuse(`a sequence cannot have ${frameCount} frames`);
  if (seeds.length === 0) refuse("a sequence needs at least one seed");
  const ids = new Set<string>();
  for (const { objectId, frame, prompt } of seeds) {
    if (
      typeof objectId !== "string" ||
      objectId.length === 0 ||
      objectId.length > MAX_OBJECT_ID_LENGTH
    ) {
      refuse(`an object id must be a string of 1 to ${MAX_OBJECT_ID_LENGTH} characters`);
    }
    if (ids.has(objectId)) refuse(`the object ${JSON.stringify(objectId)} is seeded twice`);
    ids.add(objectId);
    if (!Number.isInteger(frame) || frame < 0 || frame >= frameCount) {
      refuse(`the seeded frame ${frame} is not one of ${frameCount}`);
    }
    requirePrompt(prompt, width, height);
  }
}

export function requireSequenceFrame(
  image: PixelImage,
  size: { readonly width: number; readonly height: number },
): void {
  if (image.width !== size.width || image.height !== size.height) {
    refuse(
      `this sequence has ${size.width} by ${size.height} frames, not ${image.width} by ${image.height}`,
    );
  }
  if (image.rgb.length !== size.width * size.height * 3) {
    refuse(`a frame needs ${size.width * size.height * 3} RGB bytes, not ${image.rgb.length}`);
  }
}

export function copySeeds(seeds: readonly SequenceSeed[]): SequenceSeed[] {
  return seeds.map(({ objectId, frame, prompt }) => {
    if (prompt.kind === "mask") {
      return { objectId, frame, prompt: { kind: "mask", mask: prompt.mask.slice() } };
    }
    if (prompt.kind === "box") {
      const [x0, y0, x1, y1] = prompt.box;
      return { objectId, frame, prompt: { kind: "box", box: [x0, y0, x1, y1] } };
    }
    const copy = (points: ReadonlyArray<readonly [number, number]>) =>
      points.map(([x, y]): readonly [number, number] => [x, y]);
    return {
      objectId,
      frame,
      prompt: { kind: "points", positive: copy(prompt.positive), negative: copy(prompt.negative) },
    };
  });
}

export type SequencePass = "forward" | "backward";

type SeedFrames = ReadonlyArray<{ readonly frame: number }>;

/** How many steps a run takes: each pass covers the frames at least one object needs it for. */
export function sequenceStepCount(frameCount: number, seeds: SeedFrames): number {
  const frames = seeds.map((seed) => seed.frame);
  return frameCount - Math.min(...frames) + Math.max(...frames);
}

export function sequenceStepAt(
  step: number,
  frameCount: number,
  seeds: SeedFrames,
): { readonly frame: number; readonly pass: SequencePass } {
  const frames = seeds.map((seed) => seed.frame);
  const first = Math.min(...frames);
  const forward = frameCount - first;
  return step < forward
    ? { frame: first + step, pass: "forward" }
    : { frame: Math.max(...frames) - 1 - (step - forward), pass: "backward" };
}

/** Whether the object seeded on `seedFrame` is answered at this step. */
export function stepsObject(seedFrame: number, frame: number, pass: SequencePass): boolean {
  return pass === "forward" ? seedFrame <= frame : seedFrame > frame;
}

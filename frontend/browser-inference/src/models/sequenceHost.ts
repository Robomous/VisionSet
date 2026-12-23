import { InferenceRuntimeError, isInferenceRuntimeError } from "../errors.js";
import type { PixelImage } from "./promptable.js";
import {
  SAM21,
  SAM21_GRAPHS,
  encodeSeed,
  flag,
  float32,
  frameMask,
  memorySlots,
  pixelValues,
  selectMemories,
  selectPointers,
  stack,
  stillNeeded,
  type EncodedSeed,
  type Sam21Graphs,
} from "./sam21.js";
import {
  peakMemoryBytes,
  requireMemoryBudget,
  type FrameMemoryBytes,
} from "./sequenceBudget.js";
import {
  DEFAULT_SEQUENCE_LIMITS,
  requireSequenceFrame,
  requireUsableSequence,
  requireWithinLimits,
  sequenceStepAt,
  sequenceStepCount,
  stepsObject,
  type SequenceLimits,
  type SequenceObjectResult,
  type SequencePass,
  type SequenceRequest,
  type SequenceSeed,
} from "./sequence.js";
import type { ModelSession, ModelSessionFactory, ModelTensor } from "./session.js";

export interface SequenceStepAnswer {
  readonly frame: number;
  readonly completed: number;
  readonly total: number;
  readonly objects: readonly SequenceObjectResult[];
  readonly memoryBytes: number;
}

/**
 * The worker's half of a sequence session: five graphs, and the memory one session builds up.
 *
 * Holds at most one session. The memory never leaves it, and calls must not overlap, which
 * the worker's serial queue guarantees. Internal to `@visionset/browser-inference`.
 */
export interface SequenceHost {
  /**
   * Creates every session and runs each graph once on a blank frame, because a graph that
   * loads may still not run. That failure is `graph-not-runnable`; one to load is thrown as it is.
   */
  load(graphs: Sam21Graphs): Promise<void>;
  /**
   * Releases whatever session was open, whichever it was. Refuses a request over a limit before
   * anything of it is encoded.
   */
  open(sessionId: string, request: SequenceRequest): void;
  /** Leaves the session without seeds when these cannot be used. */
  setSeeds(sessionId: string, seeds: readonly SequenceSeed[]): void;
  /**
   * Step 0 starts over; any other must follow the last one that succeeded. `isCancelled` is
   * asked before each graph runs.
   */
  step(
    sessionId: string,
    step: number,
    image: PixelImage,
    isCancelled: () => Promise<boolean>,
  ): Promise<SequenceStepAnswer>;
  /** Does nothing for a session that is not the open one. */
  close(sessionId: string): void;
  release(): Promise<void>;
}

interface TrackedObject {
  readonly objectId: string;
  readonly frame: number;
  readonly seed: EncodedSeed;
  readonly memories: Map<number, ModelTensor>;
  readonly pointers: Map<number, ModelTensor>;
}

interface OpenSession {
  readonly id: string;
  readonly width: number;
  readonly height: number;
  readonly frameCount: number;
  objects: readonly TrackedObject[];
  /** The only step accepted besides 0, or `null` when only 0 is. */
  next: number | null;
}

const OUTPUTS = {
  visionEncoder: [
    "image_embeddings",
    "image_embeddings_no_memory",
    "high_res_features_0",
    "high_res_features_1",
  ],
  maskPrompt: ["mask_prompt", "low_res_mask"],
  maskDecoder: ["low_res_mask", "object_pointer", "object_score_logits"],
  memoryEncoder: ["memory_features"],
  memoryAttention: ["conditioned_embeddings"],
} as const satisfies Record<keyof Sam21Graphs, readonly string[]>;

const NO_POINT = {
  point_coords: float32([0, 0], [1, 1, 2]),
  point_labels: float32([-1], [1, 1]),
};

type Outputs = Readonly<Record<string, ModelTensor>>;
type Sessions = Record<keyof Sam21Graphs, ModelSession>;

/** Runs one graph, leaving everything it answers with in `scratch` for the caller to release. */
async function runGraph(
  graphs: Sessions,
  graph: keyof Sam21Graphs,
  feeds: Record<string, ModelTensor>,
  scratch: Set<ModelTensor>,
): Promise<Outputs> {
  const outputs = await graphs[graph].run(feeds);
  for (const tensor of Object.values(outputs)) scratch.add(tensor);
  for (const name of OUTPUTS[graph]) {
    if (outputs[name] === undefined) {
      throw new InferenceRuntimeError(
        "runtime-execution-failed",
        `The ${graph} graph answered without ${name}.`,
      );
    }
  }
  return outputs;
}

/** Runs every graph once, each on what the last answered, and measures what a frame leaves behind. */
async function probe(graphs: Sessions): Promise<FrameMemoryBytes> {
  const scratch = new Set<ModelTensor>();

  async function run(
    graph: keyof Sam21Graphs,
    feeds: Record<string, ModelTensor>,
  ): Promise<Outputs> {
    try {
      const outputs = await runGraph(graphs, graph, feeds, scratch);
      for (const name of OUTPUTS[graph]) {
        if (!(outputs[name]!.data as Float32Array).every(Number.isFinite)) {
          throw new Error(`${name} holds a value that is not a finite number.`);
        }
      }
      return outputs;
    } catch (error) {
      if (isInferenceRuntimeError(error) && error.code === "device-lost") throw error;
      throw new InferenceRuntimeError(
        "graph-not-runnable",
        `The ${graph} graph loaded, but it does not run on this device.`,
        { cause: error },
      );
    }
  }

  try {
    const { imageSize } = SAM21;
    const encoded = await run("visionEncoder", {
      pixel_values: {
        type: "float32",
        data: new Float32Array(3 * imageSize ** 2),
        dims: [1, 3, imageSize, imageSize],
      },
    });
    const image_embeddings = encoded.image_embeddings!;
    const prompt = await run("maskPrompt", {
      mask: {
        type: "float32",
        data: new Float32Array(imageSize ** 2).fill(1),
        dims: [1, 1, imageSize, imageSize],
      },
    });
    const decoded = await run("maskDecoder", {
      image_embeddings,
      high_res_features_0: encoded.high_res_features_0!,
      high_res_features_1: encoded.high_res_features_1!,
      ...NO_POINT,
      mask_prompt: prompt.mask_prompt!,
      has_mask_prompt: flag(true),
      multimask_output: flag(false),
    });
    const remembered = await run("memoryEncoder", {
      image_embeddings,
      low_res_mask: decoded.low_res_mask!,
      object_score_logits: decoded.object_score_logits!,
      is_prompted_frame: flag(true),
    });
    const memory = remembered.memory_features!;
    const pointer = decoded.object_pointer!;
    await run("memoryAttention", {
      image_embeddings,
      memory_features: stack([memory]),
      memory_slots: memorySlots([0]),
      object_pointers: stack([pointer]),
      object_pointer_offsets: float32([1], [1]),
    });
    return { memory: memory.data.byteLength, pointer: pointer.data.byteLength };
  } finally {
    for (const tensor of scratch) tensor.dispose?.();
  }
}

function heldBytes(objects: readonly TrackedObject[]): number {
  let bytes = 0;
  for (const { seed, memories, pointers } of objects) {
    const seeds = seed.kind === "mask" ? [seed.mask] : [seed.points, seed.labels];
    for (const tensor of [...seeds, ...memories.values(), ...pointers.values()]) {
      bytes += tensor.data.byteLength;
    }
  }
  return bytes;
}

function forget(objects: readonly TrackedObject[]): void {
  for (const object of objects) {
    for (const kept of [object.memories, object.pointers]) {
      for (const tensor of kept.values()) tensor.dispose?.();
      kept.clear();
    }
  }
}

function dropFrame(kept: Map<number, ModelTensor>, frame: number): void {
  kept.get(frame)?.dispose?.();
  kept.delete(frame);
}

function prune(object: TrackedObject, frame: number, pass: SequencePass, frameCount: number): void {
  for (const kept of [...object.pointers.keys()]) {
    const needed = stillNeeded(kept, frame, pass, object.frame, frameCount);
    if (!needed.memory) dropFrame(object.memories, kept);
    // `selectMemories` picks only frames within the pointers' own reach, so a memory never
    // outlives its pointer and iterating the pointers visits every kept frame.
    if (!needed.pointer) dropFrame(object.pointers, kept);
  }
}

export function createSequenceHost(
  factory: ModelSessionFactory,
  limits: SequenceLimits = DEFAULT_SEQUENCE_LIMITS,
): SequenceHost {
  let sessions: Sessions | null = null;
  let perFrame: FrameMemoryBytes = { memory: 0, pointer: 0 };
  let open: OpenSession | null = null;

  function encodeSeeds(request: SequenceRequest): readonly TrackedObject[] {
    requireUsableSequence(request);
    requireWithinLimits(request, limits);
    requireMemoryBudget(peakMemoryBytes(request, perFrame), request, limits);
    return request.seeds.map(({ objectId, frame, prompt }) => ({
      objectId,
      frame,
      seed: encodeSeed(prompt, request),
      memories: new Map(),
      pointers: new Map(),
    }));
  }

  function closeOpen(): void {
    if (open !== null) forget(open.objects);
    open = null;
  }

  function requireOpen(sessionId: string): OpenSession {
    if (open === null || open.id !== sessionId) throw new InferenceRuntimeError("session-superseded");
    return open;
  }

  async function releaseAll(created: Partial<Sessions>): Promise<void> {
    for (const session of Object.values(created)) {
      try {
        await session.release();
      } catch {
        /* the others must still get their chance */
      }
    }
  }

  async function answer(
    graphs: Sessions,
    session: OpenSession,
    frame: number,
    pass: SequencePass,
    image: PixelImage,
    isCancelled: () => Promise<boolean>,
  ): Promise<SequenceObjectResult[]> {
    const scratch = new Set<ModelTensor>();

    async function run(
      graph: keyof Sam21Graphs,
      feeds: Record<string, ModelTensor>,
    ): Promise<Outputs> {
      if (await isCancelled()) throw new InferenceRuntimeError("cancelled");
      return runGraph(graphs, graph, feeds, scratch);
    }

    try {
      const encoded = await run("visionEncoder", { pixel_values: pixelValues(image) });
      const highRes = {
        high_res_features_0: encoded.high_res_features_0!,
        high_res_features_1: encoded.high_res_features_1!,
      };
      const embeddings = encoded.image_embeddings!;
      const noMask = {
        mask_prompt: float32(new Float32Array(SAM21.lowResSize ** 2), [
          1,
          1,
          SAM21.lowResSize,
          SAM21.lowResSize,
        ]),
        has_mask_prompt: flag(false),
      };
      const results: SequenceObjectResult[] = [];

      for (const object of session.objects) {
        if (!stepsObject(object.frame, frame, pass)) continue;
        const seeded = frame === object.frame;
        let mask: ModelTensor;
        let pointer: ModelTensor;
        let score: ModelTensor;

        if (seeded && object.seed.kind === "mask") {
          const prompt = await run("maskPrompt", { mask: object.seed.mask });
          const answered = await run("maskDecoder", {
            image_embeddings: embeddings,
            ...highRes,
            ...NO_POINT,
            mask_prompt: prompt.mask_prompt!,
            has_mask_prompt: flag(true),
            multimask_output: flag(false),
          });
          mask = prompt.low_res_mask!;
          pointer = answered.object_pointer!;
          score = float32([SAM21.seedScore], [1, 1]);
        } else {
          let feeds: Record<string, ModelTensor>;
          if (seeded && object.seed.kind === "points") {
            feeds = {
              image_embeddings: encoded.image_embeddings_no_memory!,
              point_coords: object.seed.points,
              point_labels: object.seed.labels,
              multimask_output: flag(object.seed.labels.data.length === 1),
            };
          } else {
            const tracked = [...object.pointers.keys()].filter((other) => other !== object.frame);
            const memories = selectMemories(frame, object.frame, tracked);
            const pointers = selectPointers(frame, object.frame, tracked, session.frameCount);
            const conditioned = await run("memoryAttention", {
              image_embeddings: embeddings,
              memory_features: stack(memories.frames.map((other) => object.memories.get(other)!)),
              memory_slots: memorySlots(memories.slots),
              object_pointers: stack(pointers.frames.map((other) => object.pointers.get(other)!)),
              object_pointer_offsets: float32(pointers.offsets, [pointers.offsets.length]),
            });
            feeds = {
              image_embeddings: conditioned.conditioned_embeddings!,
              ...NO_POINT,
              multimask_output: flag(true),
            };
          }
          const answered = await run("maskDecoder", { ...highRes, ...noMask, ...feeds });
          mask = answered.low_res_mask!;
          pointer = answered.object_pointer!;
          score = answered.object_score_logits!;
        }

        const remembered = await run("memoryEncoder", {
          image_embeddings: embeddings,
          low_res_mask: mask,
          object_score_logits: score,
          is_prompted_frame: flag(seeded),
        });
        const memory = remembered.memory_features!;
        scratch.delete(memory);
        scratch.delete(pointer);
        object.memories.set(frame, memory);
        object.pointers.set(frame, pointer);
        prune(object, frame, pass, session.frameCount);

        results.push({
          objectId: object.objectId,
          mask: frameMask(mask.data as Float32Array, session),
          objectScore: score.data[0] as number,
        });
      }
      return results;
    } finally {
      for (const tensor of scratch) tensor.dispose?.();
    }
  }

  return {
    async load(graphs) {
      const created: Partial<Sessions> = {};
      try {
        for (const name of SAM21_GRAPHS) created[name] = await factory.create(graphs[name]);
        perFrame = await probe(created as Sessions);
      } catch (error) {
        await releaseAll(created);
        throw error;
      }
      sessions = created as Sessions;
    },

    open(sessionId, request) {
      closeOpen();
      const { width, height, frameCount } = request;
      open = { id: sessionId, width, height, frameCount, objects: encodeSeeds(request), next: null };
    },

    setSeeds(sessionId, seeds) {
      const session = requireOpen(sessionId);
      forget(session.objects);
      session.objects = [];
      session.next = null;
      session.objects = encodeSeeds({ ...session, seeds });
    },

    async step(sessionId, step, image, isCancelled) {
      if (sessions === null) {
        throw new InferenceRuntimeError("graph-load-failed", "No sequence model is loaded.");
      }
      const session = requireOpen(sessionId);
      if (session.objects.length === 0) {
        throw new InferenceRuntimeError("prompt-rejected", "This session has no usable seeds.");
      }
      const total = sequenceStepCount(session.frameCount, session.objects);
      if (step !== 0 && (step !== session.next || step >= total)) {
        throw new InferenceRuntimeError(
          "runtime-execution-failed",
          `Step ${step} does not follow the last one; a run starts at step 0.`,
        );
      }
      session.next = null;
      if (step === 0) forget(session.objects);
      requireSequenceFrame(image, session);
      const { frame, pass } = sequenceStepAt(step, session.frameCount, session.objects);
      try {
        const objects = await answer(sessions, session, frame, pass, image, isCancelled);
        if (await isCancelled()) throw new InferenceRuntimeError("cancelled");
        session.next = step + 1;
        return {
          frame,
          completed: step + 1,
          total,
          objects,
          memoryBytes: heldBytes(session.objects),
        };
      } catch (error) {
        forget(session.objects);
        throw error;
      }
    },

    close(sessionId) {
      if (open?.id === sessionId) closeOpen();
    },

    async release() {
      closeOpen();
      const held = sessions;
      sessions = null;
      if (held !== null) await releaseAll(held);
    },
  };
}

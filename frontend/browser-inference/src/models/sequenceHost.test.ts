import { createHash } from "node:crypto";

import { describe, expect, it } from "vitest";

import { InferenceRuntimeError, isInferenceRuntimeError } from "../errors.js";
import type { PixelImage } from "./promptable.js";
import { SAM21_GRAPHS, selectPointers, type Sam21Graphs } from "./sam21.js";
import {
  DEFAULT_SEQUENCE_LIMITS,
  sequenceStepAt,
  sequenceStepCount,
  type SequenceLimits,
  type SequenceRequest,
  type SequenceSeed,
} from "./sequence.js";
import { peakMemoryBytes } from "./sequenceBudget.js";
import { createSequenceHost, type SequenceHost, type SequenceStepAnswer } from "./sequenceHost.js";
import type { ModelSessionFactory, ModelTensor } from "./session.js";

type Graph = keyof Sam21Graphs;

/** Each graph's inputs and outputs, in the order the exporter gives them. */
const CONTRACT: Record<Graph, { inputs: string[]; outputs: Record<string, number[]> }> = {
  visionEncoder: {
    inputs: ["pixel_values"],
    outputs: {
      image_embeddings: [1, 2],
      image_embeddings_no_memory: [1, 2],
      high_res_features_0: [1, 2],
      high_res_features_1: [1, 2],
    },
  },
  maskPrompt: { inputs: ["mask"], outputs: { mask_prompt: [1, 2], low_res_mask: [1, 1, 256, 256] } },
  maskDecoder: {
    inputs: [
      "image_embeddings",
      "high_res_features_0",
      "high_res_features_1",
      "point_coords",
      "point_labels",
      "mask_prompt",
      "has_mask_prompt",
      "multimask_output",
    ],
    outputs: {
      low_res_mask: [1, 1, 256, 256],
      iou_prediction: [1, 1],
      object_pointer: [1, 3],
      object_score_logits: [1, 1],
    },
  },
  memoryEncoder: {
    inputs: ["image_embeddings", "low_res_mask", "object_score_logits", "is_prompted_frame"],
    outputs: { memory_features: [1, 2, 2] },
  },
  memoryAttention: {
    inputs: [
      "image_embeddings",
      "memory_features",
      "memory_slots",
      "object_pointers",
      "object_pointer_offsets",
    ],
    outputs: { conditioned_embeddings: [1, 2] },
  },
};

function digest(tensors: readonly ModelTensor[]): string {
  const hash = createHash("sha1");
  for (const { type, data, dims } of tensors) {
    hash.update(`${type}:${dims.join("x")};`);
    hash.update(new Uint8Array(data.buffer, data.byteOffset, data.byteLength));
  }
  return hash.digest("hex");
}

/** Outputs that depend on every bit of every input, so one wrong feed changes all that follows. */
function outputsOf(graph: Graph, inputs: string): ModelTensor[] {
  let state = parseInt(inputs.slice(0, 8), 16) | 1;
  return Object.values(CONTRACT[graph].outputs).map((dims) => {
    const data = new Float32Array(dims.reduce((a, b) => a * b, 1));
    for (let i = 0; i < data.length; i += 1) {
      state = (Math.imul(state, 1664525) + 1013904223) | 0;
      data[i] = state / 2 ** 31;
    }
    return { type: "float32", data, dims };
  });
}

interface Fake {
  readonly factory: ModelSessionFactory;
  readonly calls: { graph: Graph; inputs: string; memories: number; pointers: number }[];
  readonly live: Set<ModelTensor>;
  released: number;
  beforeRun: ((graph: Graph) => void) | null;
  refuseToCreate: Graph | null;
  /** Changes what a graph answers, or drops an output by answering `null`. */
  answerWith: ((graph: Graph, name: string, data: Float32Array) => Float32Array | null) | null;
}

function fake(): Fake {
  const live = new Set<ModelTensor>();
  const state: Fake = {
    calls: [],
    live,
    released: 0,
    beforeRun: null,
    refuseToCreate: null,
    answerWith: null,
    factory: {
      async create(bytes) {
        const graph = SAM21_GRAPHS[bytes[0]!]!;
        if (state.refuseToCreate === graph) throw new Error("not a graph");
        return {
          async run(feeds) {
            state.beforeRun?.(graph);
            const { inputs, outputs } = CONTRACT[graph];
            expect(Object.keys(feeds).sort()).toEqual([...inputs].sort());
            const given = digest(inputs.map((name) => feeds[name]!));
            state.calls.push({
              graph,
              inputs: given,
              memories: feeds.memory_slots?.data.length ?? 0,
              pointers: feeds.object_pointer_offsets?.data.length ?? 0,
            });
            const answer: Record<string, ModelTensor> = {};
            outputsOf(graph, given).forEach((made, i) => {
              const name = Object.keys(outputs)[i]!;
              const data = state.answerWith
                ? state.answerWith(graph, name, made.data as Float32Array)
                : made.data;
              if (data === null) return;
              const tensor = { ...made, data };
              const tracked: ModelTensor = {
                ...tensor,
                dispose: () => expect(live.delete(tracked)).toBe(true),
              };
              live.add(tracked);
              answer[name] = tracked;
            });
            return answer;
          },
          release: async () => {
            state.released += 1;
          },
        };
      },
    },
  };
  return state;
}

const GRAPHS = Object.fromEntries(
  SAM21_GRAPHS.map((name, i) => [name, Uint8Array.of(i)]),
) as unknown as Sam21Graphs;

const SIZE = { width: 6, height: 5 };
const never = async () => false;

function frameOf(index: number): PixelImage {
  const rgb = Uint8Array.from({ length: 90 }, (_, i) => (i * 37 + index * 53) % 256);
  return { ...SIZE, rgb };
}

const seedMask = Uint8Array.from({ length: 30 }, (_, i) => (i % 6 > 1 && i > 8 ? 1 : 0));

function pointAt(objectId: string, frame: number): SequenceSeed {
  return { objectId, frame, prompt: { kind: "points", positive: [[2, 2]], negative: [] } };
}

/** A host whose load probe has run and been forgotten, so `f` holds only what a test does. */
async function loadedHost(f: Fake, limits: Partial<SequenceLimits> = {}): Promise<SequenceHost> {
  const host = createSequenceHost(f.factory, { ...DEFAULT_SEQUENCE_LIMITS, ...limits });
  await host.load(GRAPHS);
  f.calls.length = 0;
  return host;
}

async function runAll(host: SequenceHost, request: SequenceRequest, id = "s"): Promise<SequenceStepAnswer[]> {
  const answers: SequenceStepAnswer[] = [];
  for (let step = 0; step < sequenceStepCount(request.frameCount, request.seeds); step += 1) {
    const { frame } = sequenceStepAt(step, request.frameCount, request.seeds);
    answers.push(await host.step(id, step, frameOf(frame), never));
  }
  return answers;
}

async function codeOf(work: () => unknown): Promise<string> {
  try {
    await work();
  } catch (error) {
    if (isInferenceRuntimeError(error)) return error.code;
    throw error;
  }
  throw new Error("expected a refusal");
}

interface Reference {
  preprocess(rgba: Uint8Array, size: typeof SIZE): ModelTensor;
  maskSeed(mask: Uint8Array, size: typeof SIZE): unknown;
  boxSeed(box: number[], size: typeof SIZE): unknown;
  pointSeed(points: number[][], labels: number[], size: typeof SIZE): unknown;
  frameMask(lowRes: Float32Array, size: typeof SIZE): Uint8Array;
  carry(
    run: (graph: string, ...inputs: ModelTensor[]) => Promise<ModelTensor[]>,
    numFrames: number,
    pixelsAt: (frame: number) => ModelTensor,
    seed: unknown,
    seedFrame: number,
  ): AsyncIterable<{ frame: number; lowResMask: Float32Array; objectScore: number }>;
}

describe("against the loop the mask-quality evaluation ran", () => {
  it("feeds every graph the same tensors and answers the same masks", { timeout: 60_000 }, async () => {
    const reference = (await import(
      new URL("../../../../scripts/browser_models/sam21/host_loop.mjs", import.meta.url).href
    )) as Reference;
    const frameCount = 20;
    const request: SequenceRequest = {
      ...SIZE,
      frameCount,
      seeds: [
        { objectId: "mask", frame: 0, prompt: { kind: "mask", mask: seedMask } },
        { objectId: "box", frame: 9, prompt: { kind: "box", box: [1, 1, 4, 3.5] } },
        {
          objectId: "points",
          frame: 19,
          prompt: { kind: "points", positive: [[2, 2], [3, 1]], negative: [[5, 4]] },
        },
        pointAt("point", 9),
      ],
    };
    const referenceSeeds = [
      reference.maskSeed(seedMask, SIZE),
      reference.boxSeed([1, 1, 4, 3.5], SIZE),
      reference.pointSeed([[2, 2], [3, 1], [5, 4]], [1, 1, 0], SIZE),
      reference.pointSeed([[2, 2]], [1], SIZE),
    ];

    const pixels = new Map<number, ModelTensor>();
    const pixelsAt = (frame: number): ModelTensor => {
      let found = pixels.get(frame);
      if (found === undefined) {
        const { rgb } = frameOf(frame);
        const rgba = Uint8Array.from({ length: 120 }, (_, i) =>
          i % 4 === 3 ? 9 : rgb[Math.floor(i / 4) * 3 + (i % 4)]!,
        );
        found = reference.preprocess(rgba, SIZE);
        pixels.set(frame, found);
      }
      return found;
    };
    const expectedCalls: string[] = [];
    const expected: string[] = [];
    for (const [at, seed] of request.seeds.entries()) {
      const run = async (graph: string, ...inputs: ModelTensor[]) => {
        const name = graph.replace(/_(.)/, (_, letter: string) => letter.toUpperCase()) as Graph;
        const given = digest(inputs);
        expectedCalls.push(`${name} ${given}`);
        return outputsOf(name, given);
      };
      for await (const { frame, lowResMask, objectScore } of reference.carry(
        run,
        frameCount,
        pixelsAt,
        referenceSeeds[at],
        seed.frame,
      )) {
        const mask = reference.frameMask(lowResMask, SIZE);
        expected.push(`${seed.objectId} ${frame} ${mask.join("")} ${objectScore}`);
      }
    }

    const f = fake();
    const host = await loadedHost(f);
    host.open("s", request);
    const answers = await runAll(host, request);

    const actual = answers.flatMap(({ frame, objects }) =>
      objects.map(({ objectId, mask, objectScore }) => `${objectId} ${frame} ${mask.join("")} ${objectScore}`),
    );
    expect(actual.sort()).toEqual(expected.sort());
    const calls = f.calls.map(({ graph, inputs }) => `${graph} ${inputs}`);
    const withoutEncoder = (all: string[]) => all.filter((call) => !call.startsWith("vision")).sort();
    expect(withoutEncoder(calls)).toEqual(withoutEncoder(expectedCalls));
    expect(new Set(calls)).toEqual(new Set(expectedCalls));
    expect(calls.filter((call) => call.startsWith("vision"))).toHaveLength(answers.length);
  });
});

describe("a run", () => {
  it("visits each object once per frame, forward from the first seed and then backward", async () => {
    const f = fake();
    const host = await loadedHost(f);
    const request = { ...SIZE, frameCount: 4, seeds: [pointAt("late", 2), pointAt("early", 1)] };
    host.open("s", request);
    const answers = await runAll(host, request);

    expect(answers.map(({ frame, objects }) => [frame, objects.map((object) => object.objectId)])).toEqual([
      [1, ["early"]],
      [2, ["late", "early"]],
      [3, ["late", "early"]],
      [1, ["late"]],
      [0, ["late", "early"]],
    ]);
    expect(answers.map(({ completed, total }) => [completed, total])).toEqual(
      [1, 2, 3, 4, 5].map((completed) => [completed, 5]),
    );
  });

  it("keeps a bounded memory however long the clip, and nothing after the last step", { timeout: 60_000 }, async () => {
    const f = fake();
    const host = await loadedHost(f);
    const request = { ...SIZE, frameCount: 45, seeds: [pointAt("a", 10)] };
    host.open("s", request);
    let most = 0;
    for (let step = 0; step < 45; step += 1) {
      const { frame } = sequenceStepAt(step, 45, request.seeds);
      await host.step("s", step, frameOf(frame), never);
      most = Math.max(most, f.live.size);
    }
    // The seed, what the next step reaches back to, and what the backward pass will.
    expect(most).toBe(1 + 6 + 5 + (1 + 15 + 14));
    expect(f.live.size).toBe(0);
    expect(Math.max(...f.calls.map((call) => call.memories))).toBe(7);
    expect(Math.max(...f.calls.map((call) => call.pointers))).toBe(16);
  });

  it("accepts only step 0 or the next one", async () => {
    const f = fake();
    const host = await loadedHost(f);
    host.open("s", { ...SIZE, frameCount: 3, seeds: [pointAt("a", 0)] });
    expect(await codeOf(() => host.step("s", 1, frameOf(1), never))).toBe("runtime-execution-failed");
    await host.step("s", 0, frameOf(0), never);
    expect(await codeOf(() => host.step("s", 2, frameOf(2), never))).toBe("runtime-execution-failed");
    await host.step("s", 1, frameOf(1), never);
    const first = f.calls[0];
    f.calls.length = 0;
    await host.step("s", 0, frameOf(0), never);
    expect(f.calls[0]).toEqual(first);
    expect(f.live.size).toBe(2);
  });

  it.each(["memoryAttention", "maskDecoder", "memoryEncoder"] as const)(
    "releases everything and must start over when %s fails or is cancelled before it",
    async (graph) => {
      for (const how of ["fails", "cancelled"] as const) {
        const f = fake();
        const host = await loadedHost(f);
        host.open("s", { ...SIZE, frameCount: 3, seeds: [pointAt("a", 0), pointAt("b", 0)] });
        await host.step("s", 0, frameOf(0), never);
        f.calls.length = 0;
        const order: Graph[] = ["visionEncoder", "memoryAttention", "maskDecoder", "memoryEncoder"];
        const stopAt = order.indexOf(graph);
        if (how === "fails") {
          f.beforeRun = (running) => {
            if (running === graph) throw new Error("device lost");
          };
          await expect(host.step("s", 1, frameOf(1), never)).rejects.toThrow("device lost");
        } else {
          const cancelled = async () => f.calls.length === stopAt;
          expect(await codeOf(() => host.step("s", 1, frameOf(1), cancelled))).toBe("cancelled");
        }
        expect(f.calls).toHaveLength(stopAt);
        expect(f.live.size).toBe(0);
        f.beforeRun = null;
        expect(await codeOf(() => host.step("s", 1, frameOf(1), never))).toBe("runtime-execution-failed");
        await host.step("s", 0, frameOf(0), never);
      }
    },
  );
});

describe("one session at a time", () => {
  const request = { ...SIZE, frameCount: 3, seeds: [pointAt("a", 0)] };

  it("releases a session's memory when another opens, and refuses the old one from then on", async () => {
    const f = fake();
    const host = await loadedHost(f);
    host.open("old", request);
    await host.step("old", 0, frameOf(0), never);
    expect(f.live.size).toBe(2);
    host.open("new", request);
    expect(f.live.size).toBe(0);
    expect(await codeOf(() => host.step("old", 1, frameOf(1), never))).toBe("session-superseded");
    expect(await codeOf(() => host.setSeeds("old", request.seeds))).toBe("session-superseded");

    await host.step("new", 0, frameOf(0), never);
    host.close("old");
    expect(f.live.size).toBe(2);
    host.close("new");
    expect(f.live.size).toBe(0);
  });

  it("forgets what the old seeds produced, and answers none when the new ones cannot be used", async () => {
    const f = fake();
    const host = await loadedHost(f);
    const wide = { width: 4000, height: 1, frameCount: 2, seeds: [pointAt("a", 0)] };
    wide.seeds = [{ objectId: "a", frame: 0, prompt: { kind: "box", box: [1, 0, 5, 1] } }];
    const image = { width: 4000, height: 1, rgb: new Uint8Array(12_000) };
    host.open("s", wide);
    await host.step("s", 0, image, never);

    const speck = new Uint8Array(4000);
    speck[2] = 1;
    const tooSmall: SequenceSeed[] = [{ objectId: "a", frame: 0, prompt: { kind: "mask", mask: speck } }];
    expect(await codeOf(() => host.setSeeds("s", tooSmall))).toBe("prompt-rejected");
    expect(f.live.size).toBe(0);
    expect(await codeOf(() => host.step("s", 0, image, never))).toBe("prompt-rejected");

    host.setSeeds("s", wide.seeds);
    expect(await codeOf(() => host.step("s", 1, image, never))).toBe("runtime-execution-failed");
    await host.step("s", 0, image, never);
  });

  it("releases the sessions it did create when one graph does not load", async () => {
    const f = fake();
    f.refuseToCreate = "memoryEncoder";
    const host = createSequenceHost(f.factory);
    await expect(host.load(GRAPHS)).rejects.toThrow("not a graph");
    expect(f.released).toBe(3);
    host.open("s", request);
    expect(await codeOf(() => host.step("s", 0, frameOf(0), never))).toBe("graph-load-failed");
  });
});

describe("the pointer bank", () => {
  it("scales offsets by the clip length, up to sixteen frames", () => {
    expect(selectPointers(3, 0, [1, 2], 4)).toEqual({ frames: [0, 2, 1], offsets: [1, 1 / 3, 2 / 3] });
  });
});

describe("the load probe", () => {
  it("runs every graph once before anything is asked of it, and keeps nothing", async () => {
    const f = fake();
    await createSequenceHost(f.factory).load(GRAPHS);
    expect(f.calls.map((call) => call.graph).sort()).toEqual([...SAM21_GRAPHS].sort());
    expect(f.live.size).toBe(0);
    expect(f.released).toBe(0);
  });

  const failures: Record<string, (f: Fake, graph: Graph) => void> = {
    "does not run": (f, graph) => {
      f.beforeRun = (running) => {
        if (running === graph) throw new Error("requires f16");
      };
    },
    "answers without an output": (f, graph) => {
      f.answerWith = (running, _, data) => (running === graph ? null : data);
    },
    "answers something that is not a number": (f, graph) => {
      f.answerWith = (running, _, data) =>
        running === graph ? data.map((value, at) => (at === data.length - 1 ? NaN : value)) : data;
    },
  };

  it.each(
    Object.keys(failures).flatMap((how) => SAM21_GRAPHS.map((graph) => [graph, how] as const)),
  )("refuses a model whose %s %s, and releases all of it", async (graph, how) => {
    const f = fake();
    failures[how]!(f, graph);
    const host = createSequenceHost(f.factory);
    const error = await host.load(GRAPHS).catch((caught: unknown) => caught);
    expect(error).toMatchObject({ code: "graph-not-runnable" });
    expect((error as Error).message).toContain(graph);
    if (how === "does not run") expect((error as Error).cause).toEqual(new Error("requires f16"));
    expect(f.live.size).toBe(0);
    expect(f.released).toBe(5);
  });

  it("does not blame a graph for a device that was lost under it", async () => {
    const f = fake();
    f.beforeRun = () => {
      throw new InferenceRuntimeError("device-lost");
    };
    expect(await codeOf(() => createSequenceHost(f.factory).load(GRAPHS))).toBe("device-lost");
  });
});

describe("the memory budget", () => {
  const PER_FRAME = { memory: 16, pointer: 12 };
  const maskAt = (objectId: string, frame: number): SequenceSeed => ({
    objectId,
    frame,
    prompt: { kind: "mask", mask: seedMask },
  });
  const boxAt = (objectId: string, frame: number): SequenceSeed => ({
    objectId,
    frame,
    prompt: { kind: "box", box: [1, 1, 4, 4] },
  });
  const clips: Record<string, SequenceRequest> = {
    "one frame": { ...SIZE, frameCount: 1, seeds: [pointAt("a", 0)] },
    "a short clip": { ...SIZE, frameCount: 4, seeds: [boxAt("a", 1)] },
    "a forward clip": { ...SIZE, frameCount: 24, seeds: [pointAt("a", 0)] },
    "a backward clip": { ...SIZE, frameCount: 24, seeds: [maskAt("a", 23)] },
    "a clip seeded in the middle": { ...SIZE, frameCount: 40, seeds: [boxAt("a", 20)] },
    "objects seeded apart": {
      ...SIZE,
      frameCount: 30,
      seeds: [pointAt("a", 25), maskAt("b", 3), boxAt("c", 14)],
    },
  };

  it.each(Object.entries(clips))(
    "is known before the first frame of %s, to the byte",
    { timeout: 60_000 },
    async (_, request) => {
      const f = fake();
      const host = await loadedHost(f);
      host.open("s", request);
      const answers = await runAll(host, request);
      const most = Math.max(...answers.map((answer) => answer.memoryBytes));
      expect(peakMemoryBytes(request, PER_FRAME)).toBe(most);

      const exact = await loadedHost(fake(), { maxMemoryBytes: most });
      exact.open("s", request);
      const short = await loadedHost(fake(), { maxMemoryBytes: most - 1 });
      expect(await codeOf(() => short.open("s", request))).toBe("budget-exceeded");
      expect(await codeOf(() => short.step("s", 0, frameOf(0), never))).toBe("session-superseded");
    },
  );

  it("counts a mask seed at the model's own resolution, and refuses it without encoding it", async () => {
    const host = await loadedHost(fake(), { maxMemoryBytes: 4 * 1024 * 1024 });
    const request = { ...SIZE, frameCount: 1, seeds: [maskAt("a", 0)] };
    host.open("s", request);
    const two = { ...request, frameCount: 2, seeds: [maskAt("a", 0), maskAt("b", 0)] };
    const error = await Promise.resolve()
      .then(() => host.open("s", two))
      .catch((caught: unknown) => caught);
    expect(error).toMatchObject({ code: "budget-exceeded" });
    const needed = 2 * (4 * 1024 * 1024 + PER_FRAME.memory + PER_FRAME.pointer);
    expect((error as Error).message).toContain(`${needed} bytes`);
    expect((error as Error).message).toContain("maxMemoryBytes is 4194304");
  });

  it("leaves a session without seeds when its new ones need too much", async () => {
    const f = fake();
    const host = await loadedHost(f, { maxMemoryBytes: 200 });
    const seeds = [pointAt("a", 0)];
    host.open("s", { ...SIZE, frameCount: 3, seeds });
    await host.step("s", 0, frameOf(0), never);
    const many = ["a", "b", "c"].map((id) => pointAt(id, 0));
    expect(await codeOf(() => host.setSeeds("s", many))).toBe("budget-exceeded");
    expect(f.live.size).toBe(0);
    expect(await codeOf(() => host.step("s", 0, frameOf(0), never))).toBe("prompt-rejected");
    host.setSeeds("s", seeds);
    await host.step("s", 0, frameOf(0), never);
  });

  it("holds the worker to the frame limits too, at the limit and past it", async () => {
    const host = await loadedHost(fake(), { maxFrames: 3, maxFramePixels: 30 });
    const request = { ...SIZE, frameCount: 3, seeds: [pointAt("a", 0)] };
    host.open("s", request);
    expect(await codeOf(() => host.open("s", { ...request, frameCount: 4 }))).toBe("budget-exceeded");
    expect(await codeOf(() => host.open("s", { ...request, width: 7 }))).toBe("budget-exceeded");
  });
});

import { afterEach, beforeEach, expect, it, vi } from "vitest";

import type { SequenceRequest } from "../models/sequence.js";
import type { FromWorker, ToWorker } from "../protocol.js";

const ort = vi.hoisted(() => ({
  duringRun: null as null | (() => void),
  runs: 0,
  live: 0,
  released: 0,
}));

vi.mock("onnxruntime-web/webgpu", () => {
  class FakeTensor {
    constructor(
      readonly type: string,
      readonly data: Float32Array | BigInt64Array,
      readonly dims: readonly number[],
    ) {}
    dispose(): void {
      ort.live -= 1;
    }
  }
  const DIMS: Record<string, number[]> = {
    image_embeddings: [1, 1],
    image_embeddings_no_memory: [1, 1],
    high_res_features_0: [1, 1],
    high_res_features_1: [1, 1],
    low_res_mask: [1, 1, 256, 256],
    object_pointer: [1, 1],
    object_score_logits: [1, 1],
    memory_features: [1, 1],
    conditioned_embeddings: [1, 1],
  };
  return {
    InferenceSession: {
      create: async () => ({
        outputNames: Object.keys(DIMS),
        async run() {
          ort.runs += 1;
          ort.duringRun?.();
          return Object.fromEntries(
            Object.entries(DIMS).map(([name, dims]) => {
              ort.live += 1;
              const size = dims.reduce((a, b) => a * b, 1);
              return [name, new FakeTensor("float32", new Float32Array(size).fill(1), dims)];
            }),
          );
        },
        release: async () => {
          ort.released += 1;
        },
      }),
    },
    Tensor: FakeTensor,
    env: { wasm: {} },
  };
});

const REQUEST: SequenceRequest = {
  width: 2,
  height: 2,
  frameCount: 3,
  seeds: [{ objectId: "a", frame: 0, prompt: { kind: "box", box: [0, 0, 1, 1] } }],
};

let messages: { message: FromWorker; transfer: unknown }[];
let dispatch: (message: ToWorker) => void;

const replyTo = (id: number) =>
  vi.waitFor(() => {
    const found = messages.find((entry) => entry.message.id === id);
    if (found === undefined) throw new Error(`no reply to ${id}`);
    return found;
  });

const step = (id: number, at: number, sessionId = "s"): ToWorker => ({
  kind: "sequence-step",
  id,
  sessionId,
  step: at,
  width: 2,
  height: 2,
  rgb: new Uint8Array(12),
});

beforeEach(async () => {
  Object.assign(ort, { duringRun: null, runs: 0, live: 0, released: 0 });
  messages = [];
  const listeners: ((event: { data: ToWorker }) => void)[] = [];
  vi.stubGlobal("self", {
    addEventListener: (_: string, handler: (event: { data: ToWorker }) => void) => listeners.push(handler),
    postMessage: (message: FromWorker, options?: { transfer: unknown }) =>
      messages.push({ message, transfer: options?.transfer }),
    close: vi.fn(),
  });
  vi.resetModules();
  await import("./worker.js");
  dispatch = (message) => listeners.forEach((listener) => listener({ data: message }));

  const bytes = Uint8Array.of(0);
  dispatch({ kind: "configure", id: 1, providers: ["wasm"], wasmThreads: 1 });
  dispatch({
    kind: "sequence-load",
    id: 2,
    graphs: {
      visionEncoder: bytes,
      maskPrompt: bytes,
      maskDecoder: bytes,
      memoryEncoder: bytes,
      memoryAttention: bytes,
    },
  });
  dispatch({ kind: "sequence-open", id: 3, sessionId: "s", request: REQUEST });
  expect((await replyTo(3)).message.kind).toBe("sequence-opened");
});

afterEach(() => {
  vi.unstubAllGlobals();
});

it("answers a step under its own id and transfers its masks", async () => {
  dispatch(step(4, 0));
  const { message, transfer } = await replyTo(4);
  expect(message).toMatchObject({ kind: "sequence-frame", frame: 0, completed: 1, total: 3 });
  const [object] = (message as Extract<FromWorker, { kind: "sequence-frame" }>).objects;
  expect(object!.mask).toEqual(Uint8Array.of(1, 1, 1, 1));
  expect(transfer).toEqual([object!.mask.buffer]);
});

it("never starts a queued step that was cancelled", async () => {
  dispatch(step(4, 0));
  dispatch(step(5, 1));
  dispatch({ kind: "cancel", id: 5 });
  dispatch({ kind: "sequence-close", id: 6, sessionId: "s" });
  await replyTo(6);
  expect(messages.map((entry) => entry.message.id)).toEqual([1, 2, 3, 4, 6]);
  expect(ort.runs).toBe(3);
});

it("stops between graphs when a cancel is only waiting to be delivered, and holds nothing", async () => {
  ort.duringRun = () => {
    ort.duringRun = null;
    setTimeout(() => dispatch({ kind: "cancel", id: 4 }), 0);
  };
  dispatch(step(4, 0));
  dispatch({ kind: "sequence-seeds", id: 5, sessionId: "s", seeds: REQUEST.seeds });
  expect((await replyTo(5)).message.kind).toBe("sequence-seeded");
  expect(ort.runs).toBe(1);
  expect(ort.live).toBe(0);
  expect(messages.some((entry) => entry.message.id === 4)).toBe(false);
});

it("holds nothing when the cancel arrives during a step's last graph", async () => {
  ort.duringRun = () => {
    if (ort.runs === 3) setTimeout(() => dispatch({ kind: "cancel", id: 4 }), 0);
  };
  dispatch(step(4, 0));
  dispatch(step(5, 1));
  expect((await replyTo(5)).message).toMatchObject({ kind: "error", code: "runtime-execution-failed" });
  expect(ort.live).toBe(0);
  expect(messages.some((entry) => entry.message.id === 4)).toBe(false);
});

it("keeps a refusal's own code, and releases a closed session's memory", async () => {
  dispatch(step(4, 0));
  await replyTo(4);
  expect(ort.live).toBe(2);
  dispatch({ kind: "sequence-close", id: 5, sessionId: "s" });
  dispatch(step(6, 1));
  expect((await replyTo(6)).message).toMatchObject({ kind: "error", code: "session-superseded" });
  expect(ort.live).toBe(0);
});

it("releases all five graphs and the open session on shutdown", async () => {
  dispatch(step(4, 0));
  dispatch({ kind: "shutdown", id: 5 });
  expect((await replyTo(5)).message.kind).toBe("disposed");
  expect(ort.released).toBe(5);
  expect(ort.live).toBe(0);
});

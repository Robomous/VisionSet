import { afterEach, describe, expect, it, vi } from "vitest";

import { isInferenceRuntimeError } from "../errors.js";
import { DEFAULT_SEQUENCE_LIMITS } from "../models/sequence.js";
import { createEfficientSamRuntime, createSam21SequenceRuntime } from "./index.js";

interface PostedMessage {
  readonly message: unknown;
  readonly transfer: unknown;
}

/**
 * The smallest thing that behaves like a browser `Worker` from `channelOver`'s point of
 * view: `postMessage`, `terminate`, and `addEventListener` for `"message"`/`"error"`.
 * There is no real worker script behind it — `startWorker` never reads one, it only
 * constructs a `Worker` and posts to it — so this is enough to drive
 * `createEfficientSamRuntime` end to end without a browser.
 */
class FakeWorker {
  static instances: FakeWorker[] = [];
  readonly posted: PostedMessage[] = [];
  readonly listeners = new Map<string, ((event: unknown) => void)[]>();
  terminated = 0;

  constructor(
    readonly url: string | URL,
    readonly options?: WorkerOptions,
  ) {
    FakeWorker.instances.push(this);
  }

  postMessage(message: unknown, transfer?: unknown): void {
    this.posted.push({ message, transfer });
  }

  addEventListener(type: string, handler: (event: unknown) => void): void {
    const handlers = this.listeners.get(type) ?? [];
    handlers.push(handler);
    this.listeners.set(type, handlers);
  }

  terminate(): void {
    this.terminated += 1;
  }
}

function modelLoadOf(worker: FakeWorker): { encoder: Uint8Array; decoder: Uint8Array } {
  const entry = worker.posted.find(
    (posted): posted is PostedMessage & { message: { kind: "model-load" } } =>
      typeof posted.message === "object" &&
      posted.message !== null &&
      (posted.message as { kind?: unknown }).kind === "model-load",
  );
  if (entry === undefined) throw new Error("no model-load message was posted");
  return entry.message as unknown as { encoder: Uint8Array; decoder: Uint8Array };
}

const sequenceGraphs = () => ({
  visionEncoder: Uint8Array.of(1),
  maskPrompt: Uint8Array.of(2),
  maskDecoder: Uint8Array.of(3),
  memoryEncoder: Uint8Array.of(4),
  memoryAttention: Uint8Array.of(5),
});

afterEach(() => {
  FakeWorker.instances.length = 0;
  vi.unstubAllGlobals();
});

describe("createEfficientSamRuntime", () => {
  it("loads the encoder and decoder into their own slots, transferred and not transposed", () => {
    vi.stubGlobal("Worker", FakeWorker);
    const encoder = Uint8Array.from([1, 2, 3]);
    const decoder = Uint8Array.from([9, 9]);

    createEfficientSamRuntime({ policy: "wasm-only", encoder, decoder });

    expect(FakeWorker.instances).toHaveLength(1);
    const [worker] = FakeWorker.instances as [FakeWorker];
    const loaded = modelLoadOf(worker);
    expect(loaded.encoder).toEqual(encoder);
    expect(loaded.decoder).toEqual(decoder);

    const transferEntry = worker.posted.find(
      (posted) =>
        typeof posted.message === "object" &&
        posted.message !== null &&
        (posted.message as { kind?: unknown }).kind === "model-load",
    );
    expect(transferEntry?.transfer).toEqual([encoder.buffer, decoder.buffer]);
  });

  it("refuses require-webgpu synchronously, before a worker is ever constructed", () => {
    vi.stubGlobal("Worker", FakeWorker);

    let error: unknown;
    try {
      createEfficientSamRuntime({
        policy: "require-webgpu",
        encoder: Uint8Array.from([1]),
        decoder: Uint8Array.from([2]),
      });
    } catch (caught) {
      error = caught;
    }

    expect(isInferenceRuntimeError(error) && error.code).toBe("webgpu-unavailable");
    expect(FakeWorker.instances).toHaveLength(0);
  });
});

describe("createSam21SequenceRuntime", () => {
  it("loads each graph into its own slot and transfers all five", () => {
    vi.stubGlobal("Worker", FakeWorker);
    const graphs = sequenceGraphs();

    createSam21SequenceRuntime({ policy: "wasm-only", ...graphs });

    const [worker] = FakeWorker.instances as [FakeWorker];
    const load = worker.posted.find(
      (posted) => (posted.message as { kind: string }).kind === "sequence-load",
    );
    expect(load?.message).toMatchObject({ graphs, limits: DEFAULT_SEQUENCE_LIMITS });
    expect(load?.transfer).toEqual(Object.values(graphs).map((bytes) => bytes.buffer));
  });

  it("keeps the default of every limit the host does not state", () => {
    vi.stubGlobal("Worker", FakeWorker);
    createSam21SequenceRuntime({ policy: "wasm-only", ...sequenceGraphs(), limits: { maxFrames: 7 } });
    const load = FakeWorker.instances[0]!.posted.find(
      (posted) => (posted.message as { kind: string }).kind === "sequence-load",
    );
    expect(load?.message).toMatchObject({ limits: { ...DEFAULT_SEQUENCE_LIMITS, maxFrames: 7 } });
  });

  it.each([0, -1, 1.5, NaN, Infinity, 2 ** 53])("refuses %s as any limit, before a worker starts", (value) => {
    vi.stubGlobal("Worker", FakeWorker);
    for (const name of ["maxFrames", "maxFramePixels", "maxMemoryBytes"]) {
      const start = () =>
        createSam21SequenceRuntime({ policy: "wasm-only", ...sequenceGraphs(), limits: { [name]: value } });
      expect(start).toThrow(RangeError);
      expect(start).toThrow(name);
    }
    expect(FakeWorker.instances).toHaveLength(0);
  });

  it("requires WebGPU unless WebAssembly is asked for, and never takes a policy that mixes them", () => {
    vi.stubGlobal("Worker", FakeWorker);
    const start = (policy?: string) => () =>
      createSam21SequenceRuntime({ policy: policy as "wasm-only", ...sequenceGraphs() });
    expect(start()).toThrow(expect.objectContaining({ code: "webgpu-unavailable" }));
    expect(start("prefer-webgpu")).toThrow(RangeError);
    expect(FakeWorker.instances).toHaveLength(0);

    vi.stubGlobal("navigator", { gpu: {}, hardwareConcurrency: 1 });
    start()();
    expect(FakeWorker.instances[0]!.posted[0]!.message).toMatchObject({
      kind: "configure",
      providers: ["webgpu"],
    });
  });
});

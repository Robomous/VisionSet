import { describe, expect, it } from "vitest";

import { isInferenceRuntimeError } from "../errors.js";
import type { FromWorker, ToWorker, WorkerChannel } from "../protocol.js";
import type { PixelImage } from "./promptable.js";
import type { Sam21Graphs } from "./sam21.js";
import {
  DEFAULT_SEQUENCE_LIMITS,
  type SequenceLimits,
  type SequencePrompt,
  type SequenceRequest,
  type SequenceSeed,
  type SequenceSession,
} from "./sequence.js";
import { createSequenceClient } from "./sequenceClient.js";

const tick = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

type Kind = ToWorker["kind"];
type Message<K extends Kind> = Extract<ToWorker, { kind: K }>;

function harness(limits: Partial<SequenceLimits> = {}) {
  const posted: { message: ToWorker; transfer: readonly unknown[] | undefined }[] = [];
  let deliver: (message: unknown) => void = () => {};
  let crash: (error: unknown) => void = () => {};
  const channel: WorkerChannel = {
    worker: {
      postMessage: (message, transfer) => posted.push({ message: message as ToWorker, transfer }),
      terminate() {},
    },
    onMessage: (handler) => (deliver = handler),
    onError: (handler) => (crash = handler),
  };
  const graphs: Sam21Graphs = {
    visionEncoder: Uint8Array.of(0),
    maskPrompt: Uint8Array.of(1),
    maskDecoder: Uint8Array.of(2),
    memoryEncoder: Uint8Array.of(3),
    memoryAttention: Uint8Array.of(4),
  };
  const runtime = createSequenceClient(channel, { providers: ["wasm"], wasmThreads: 1 }, graphs, {
    ...DEFAULT_SEQUENCE_LIMITS,
    ...limits,
  });
  const all = <K extends Kind>(kind: K) =>
    posted.map((entry) => entry.message).filter((message): message is Message<K> => message.kind === kind);
  const last = <K extends Kind>(kind: K): Message<K> => {
    const found = all(kind).at(-1);
    if (found === undefined) throw new Error(`nothing posted ${kind}`);
    return found;
  };
  return {
    runtime,
    graphs,
    posted,
    all,
    last,
    reply: (message: FromWorker) => deliver(message),
    crash: (error: unknown) => crash(error),
    /** The answer to a posted step, whether or not anyone still waits for it. */
    answer(step: Message<"sequence-step">, objectId = "a") {
      deliver({
        kind: "sequence-frame",
        id: step.id,
        frame: step.step,
        completed: step.step + 1,
        total: 3,
        objects: [{ objectId, mask: Uint8Array.of(1), objectScore: 2.5 }],
        memoryBytes: 77,
      });
    },
  };
}

type Harness = ReturnType<typeof harness>;

const SIZE = { width: 2, height: 2 };
const image: PixelImage = { ...SIZE, rgb: new Uint8Array(12) };
const seed = (objectId = "a", frame = 0): SequenceSeed => ({
  objectId,
  frame,
  prompt: { kind: "points", positive: [[1, 1]], negative: [] },
});
const REQUEST: SequenceRequest = { ...SIZE, frameCount: 3, seeds: [seed()] };

async function codeOf(work: Promise<unknown>): Promise<string> {
  try {
    await work;
  } catch (error) {
    if (isInferenceRuntimeError(error)) return error.code;
    throw error;
  }
  throw new Error("expected a rejection");
}

async function opened(h: Harness, request = REQUEST): Promise<SequenceSession> {
  if (h.all("sequence-open").length === 0) {
    h.reply({ kind: "sequence-loaded", id: h.last("sequence-load").id });
  }
  const opening = h.runtime.openSession(request);
  await tick();
  h.reply({ kind: "sequence-opened", id: h.last("sequence-open").id });
  return opening;
}

/** A run with its first step posted and unanswered. */
async function stepping(session: SequenceSession, signal?: AbortSignal) {
  const run = session.propagate(() => image, { signal });
  const pending = run.next();
  await tick();
  return { run, pending };
}

describe("a sequence session", () => {
  it("transfers the five graphs once, and answers every step in order under its id", async () => {
    const h = harness();
    expect(h.posted.find((entry) => entry.message.kind === "sequence-load")?.transfer).toEqual(
      Object.values(h.graphs).map((bytes: Uint8Array) => bytes.buffer),
    );
    const session = await opened(h, { ...REQUEST, seeds: [seed("a", 1)] });

    const asked: number[] = [];
    const run = session.propagate((frame) => {
      asked.push(frame);
      return image;
    });
    const results = [];
    for (let step = 0; step < 3; step += 1) {
      const next = run.next();
      await tick();
      expect(h.last("sequence-step")).toMatchObject({ sessionId: session.id, step });
      h.answer(h.last("sequence-step"));
      results.push((await next).value);
    }
    expect((await run.next()).done).toBe(true);
    expect(asked).toEqual([1, 2, 0]);
    expect(results[1]).toEqual({
      sessionId: session.id,
      revision: 1,
      frame: 1,
      completed: 2,
      total: 3,
      objects: [{ objectId: "a", mask: Uint8Array.of(1), objectScore: 2.5 }],
      memoryBytes: 77,
    });
  });

  it("posts only the frame's own pixels when they are a view into a clip, and leaves the clip usable", async () => {
    const h = harness();
    const session = await opened(h);
    const clip = Uint8Array.from({ length: 36 }, (_, at) => at);
    void session.propagate(() => ({ ...SIZE, rgb: clip.subarray(12, 24) })).next().catch(() => {});
    await tick();
    const { rgb } = h.last("sequence-step");
    expect(rgb).toEqual(clip.slice(12, 24));
    expect(rgb.buffer.byteLength).toBe(12);
    expect(h.posted.at(-1)?.transfer).toEqual([rgb.buffer]);
    expect(rgb.buffer).not.toBe(clip.buffer);
  });

  it("keeps the order of its new seeds, whatever the caller does to them afterwards", async () => {
    const h = harness();
    const session = await opened(h);
    const seeds = [seed("b", 1)];
    void session.updateSeeds(seeds).catch(() => {});
    seeds[0] = seed("b", 2);
    const asked: number[] = [];
    void session.propagate((frame) => (asked.push(frame), image)).next().catch(() => {});
    await tick();
    expect(asked).toEqual([1]);
    expect(h.last("sequence-seeds").seeds).toEqual([seed("b", 1)]);
  });

  it("is not changed by what the caller does to its request afterwards", async () => {
    const h = harness();
    const mask = Uint8Array.of(1, 0, 0, 0);
    const seeds = [{ objectId: "a", frame: 0, prompt: { kind: "mask", mask } as SequencePrompt }];
    const opening = h.runtime.openSession({ ...REQUEST, seeds });
    mask.fill(0);
    seeds.length = 0;
    h.reply({ kind: "sequence-loaded", id: h.last("sequence-load").id });
    await tick();
    const { prompt } = h.last("sequence-open").request.seeds[0]!;
    expect(prompt).toEqual({ kind: "mask", mask: Uint8Array.of(1, 0, 0, 0) });
    h.reply({ kind: "sequence-opened", id: h.last("sequence-open").id });
    await opening;
  });
});

describe("a superseded run", () => {
  const ways: Record<string, (h: Harness, session: SequenceSession) => unknown> = {
    "another session opens": (h) => h.runtime.openSession(REQUEST).catch(() => {}),
    "the seeds change": (_, session) => session.updateSeeds([seed("b")]).catch(() => {}),
    "another run starts": (_, session) => session.propagate(() => image),
    "the session closes": (_, session) => session.close(),
  };

  it.each(Object.entries(ways))("never yields once %s, whatever the worker answers", async (_, supersede) => {
    const h = harness();
    const session = await opened(h);
    const { run, pending } = await stepping(session);
    const step = h.last("sequence-step");

    supersede(h, session);
    h.answer(step);

    expect(await codeOf(pending)).toBe("session-superseded");
    expect(h.all("cancel").map((message) => message.id)).toContain(step.id);
    expect((await run.next()).done).toBe(true);
  });

  it.each(Object.entries(ways))("drops an answer that arrived just before %s", async (_, supersede) => {
    const h = harness();
    const session = await opened(h);
    const { pending } = await stepping(session);

    h.answer(h.last("sequence-step"));
    supersede(h, session);

    expect(await codeOf(pending)).toBe("session-superseded");
  });

  it("does not finish as though it were complete when it is replaced after its last step", async () => {
    const h = harness();
    const session = await opened(h, { ...REQUEST, frameCount: 1 });
    const { run, pending } = await stepping(session);
    h.answer(h.last("sequence-step"));
    await pending;
    void session.updateSeeds([seed("b")]);
    expect(await codeOf(run.next())).toBe("session-superseded");
  });

  it("names the revision it answers, so a caller can tell the next run's results apart", async () => {
    const h = harness();
    const session = await opened(h);
    const updating = session.updateSeeds([seed("b")]);
    h.reply({ kind: "sequence-seeded", id: h.last("sequence-seeds").id });
    await updating;
    const { pending } = await stepping(session);
    expect(h.last("sequence-step").step).toBe(0);
    h.answer(h.last("sequence-step"), "b");
    expect((await pending).value).toMatchObject({ revision: 2 });
  });
});

describe("cancelling", () => {
  it("settles at once, even while the caller's own frame never arrives", async () => {
    const h = harness();
    const session = await opened(h);
    const controller = new AbortController();
    const run = session.propagate(() => new Promise<PixelImage>(() => {}), { signal: controller.signal });
    const pending = run.next();
    await tick();
    controller.abort();
    expect(await codeOf(pending)).toBe("cancelled");
    expect(h.all("sequence-step")).toHaveLength(0);
  });

  it("starts again from the first step, and leaves the session open", async () => {
    const h = harness();
    const session = await opened(h);
    const controller = new AbortController();
    const { run, pending } = await stepping(session, controller.signal);
    h.answer(h.last("sequence-step"));
    await pending;
    const second = run.next();
    await tick();
    expect(h.last("sequence-step").step).toBe(1);
    controller.abort();
    h.answer(h.last("sequence-step"));
    expect(await codeOf(second)).toBe("cancelled");

    await stepping(session);
    expect(h.last("sequence-step").step).toBe(0);
  });

  it("closes a session the worker may have opened before it heard", async () => {
    const h = harness();
    h.reply({ kind: "sequence-loaded", id: h.last("sequence-load").id });
    const controller = new AbortController();
    const opening = h.runtime.openSession(REQUEST, { signal: controller.signal });
    await tick();
    controller.abort();
    expect(await codeOf(opening)).toBe("cancelled");
    expect(h.last("sequence-close").sessionId).toBe(h.last("sequence-open").sessionId);
  });

  it("still releases the session a cancelled open had replaced", async () => {
    const h = harness();
    const old = await opened(h);
    const controller = new AbortController();
    const opening = h.runtime.openSession(REQUEST, { signal: controller.signal });
    controller.abort();
    expect(await codeOf(opening)).toBe("cancelled");
    expect(h.all("sequence-open")).toHaveLength(1);
    expect(h.all("sequence-close").map((message) => message.sessionId)).toContain(old.id);
  });

  it("stops listening to the caller's signal when a run ends", async () => {
    const h = harness();
    const session = await opened(h, { ...REQUEST, frameCount: 1 });
    const { signal } = new AbortController();
    const listening = new Set<unknown>();
    const { addEventListener, removeEventListener } = signal;
    signal.addEventListener = (...args: Parameters<typeof addEventListener>) => {
      listening.add(args[1]);
      addEventListener.apply(signal, args);
    };
    signal.removeEventListener = (...args: Parameters<typeof removeEventListener>) => {
      listening.delete(args[1]);
      removeEventListener.apply(signal, args);
    };
    const { run, pending } = await stepping(session, signal);
    expect(listening.size).toBe(1);
    h.answer(h.last("sequence-step"));
    await pending;
    await run.next();
    expect(listening.size).toBe(0);
  });

  it("changes nothing when the signal was already aborted", async () => {
    const h = harness();
    const session = await opened(h);
    const { pending } = await stepping(session);
    expect(await codeOf(h.runtime.openSession(REQUEST, { signal: AbortSignal.abort() }))).toBe("cancelled");
    h.answer(h.last("sequence-step"));
    expect((await pending).done).toBe(false);
  });
});

describe("the end of a session", () => {
  it("refuses a replaced or closed session, and never lets it reach the new one", async () => {
    const h = harness();
    const old = await opened(h);
    const current = await opened(h);
    const seeded = h.all("sequence-seeds").length;
    expect(await codeOf(old.updateSeeds([seed()]))).toBe("session-superseded");
    expect(await codeOf(old.propagate(() => image).next())).toBe("session-superseded");
    expect(h.all("sequence-seeds")).toHaveLength(seeded);

    const { pending } = await stepping(current);
    void old.close();
    h.answer(h.last("sequence-step"));
    expect((await pending).value).toMatchObject({ sessionId: current.id });
  });

  it("abandons an open that another one overtakes before the model has loaded", async () => {
    const h = harness();
    const first = h.runtime.openSession(REQUEST);
    const second = h.runtime.openSession(REQUEST);
    expect(await codeOf(first)).toBe("session-superseded");
    h.reply({ kind: "sequence-loaded", id: h.last("sequence-load").id });
    await tick();
    expect(h.all("sequence-open")).toHaveLength(1);
    h.reply({ kind: "sequence-opened", id: h.last("sequence-open").id });
    expect((await second).id).toBe(h.last("sequence-open").sessionId);
  });

  it("closes once, when the worker confirms", async () => {
    const h = harness();
    const session = await opened(h);
    let closed = false;
    const closing = session.close().then(() => (closed = true));
    void session.close();
    await tick();
    expect(closed).toBe(false);
    expect(h.all("sequence-close")).toHaveLength(1);
    h.reply({ kind: "sequence-closed", id: h.last("sequence-close").id });
    await closing;
  });

  it("ends with the runtime, whether disposed or crashed, and can still be closed", async () => {
    for (const code of ["disposed", "worker-crashed"] as const) {
      const h = harness();
      const session = await opened(h);
      const { pending } = await stepping(session);
      if (code === "disposed") h.runtime.dispose();
      else h.crash(new Error("gone"));
      expect(await codeOf(pending)).toBe(code);
      expect(await codeOf(session.propagate(() => image).next())).toBe(code);
      expect(await codeOf(h.runtime.openSession(REQUEST))).toBe(code);
      await session.close();
    }
  });
});

describe("invalid input", () => {
  const withPrompt = (prompt: SequencePrompt): SequenceRequest => ({
    ...REQUEST,
    seeds: [{ objectId: "a", frame: 0, prompt }],
  });
  const refused: Record<string, SequenceRequest> = {
    "no width": { ...REQUEST, width: 0 },
    "a fractional height": { ...REQUEST, height: 1.5 },
    "no frames": { ...REQUEST, frameCount: 0 },
    "no seeds": { ...REQUEST, seeds: [] },
    "one object seeded twice": { ...REQUEST, seeds: [seed(), seed()] },
    "an empty object id": { ...REQUEST, seeds: [seed("")] },
    "an endless object id": { ...REQUEST, seeds: [seed("a".repeat(513))] },
    "a seed past the end": { ...REQUEST, seeds: [seed("a", 3)] },
    "a fractional seed frame": { ...REQUEST, seeds: [seed("a", 0.5)] },
    "only negative points": withPrompt({ kind: "points", positive: [], negative: [[1, 1]] }),
    "a point off the frame": withPrompt({ kind: "points", positive: [[1, 2.1]], negative: [] }),
    "a point that is no place": withPrompt({ kind: "points", positive: [[1, 1]], negative: [[NaN, 1]] }),
    "a flat box": withPrompt({ kind: "box", box: [0, 1, 2, 1] }),
    "a box off the frame": withPrompt({ kind: "box", box: [-1, 0, 2, 2] }),
    "a mask of another size": withPrompt({ kind: "mask", mask: Uint8Array.of(1) }),
    "an empty mask": withPrompt({ kind: "mask", mask: new Uint8Array(4) }),
  };

  it.each(Object.entries(refused))("refuses %s without touching the open session", async (_, request) => {
    const h = harness();
    const session = await opened(h);
    const { pending } = await stepping(session);
    const before = h.posted.length;
    expect(await codeOf(h.runtime.openSession(request))).toBe("prompt-rejected");
    if (request.width === 2 && request.height === 2 && request.frameCount === 3) {
      expect(await codeOf(session.updateSeeds(request.seeds))).toBe("prompt-rejected");
    }
    expect(session.revision).toBe(1);
    expect(h.posted).toHaveLength(before);
    h.answer(h.last("sequence-step"));
    expect((await pending).done).toBe(false);
  });

  it("refuses a frame of another size before posting it", async () => {
    const h = harness();
    const session = await opened(h);
    for (const wrong of [{ ...image, width: 1 }, { ...image, rgb: new Uint8Array(3) }]) {
      expect(await codeOf(session.propagate(() => wrong).next())).toBe("prompt-rejected");
    }
    expect(h.all("sequence-step")).toHaveLength(0);
  });
});

describe("a limit", () => {
  const over: Record<string, [Partial<SequenceLimits>, SequenceRequest]> = {
    maxFrames: [{ maxFrames: 3 }, { ...REQUEST, frameCount: 4 }],
    maxFramePixels: [{ maxFramePixels: 4 }, { ...REQUEST, width: 3 }],
  };

  it.each(Object.entries(over))("%s refuses on the page, and supersedes nothing", async (name, [limits, request]) => {
    const h = harness(limits);
    const session = await opened(h);
    const { pending } = await stepping(session);
    const before = h.posted.length;
    const error = await h.runtime.openSession(request).catch((caught: unknown) => caught);
    expect(error).toMatchObject({ code: "budget-exceeded" });
    expect((error as Error).message).toContain(`${name} is ${Object.values(limits)[0]}`);
    expect(h.posted).toHaveLength(before);
    h.answer(h.last("sequence-step"));
    expect((await pending).done).toBe(false);
  });

  it("is sent to the worker, which alone knows how many bytes a session needs", async () => {
    const h = harness({ maxMemoryBytes: 9 });
    expect(h.last("sequence-load").limits).toEqual({ ...DEFAULT_SEQUENCE_LIMITS, maxMemoryBytes: 9 });
    h.reply({ kind: "sequence-loaded", id: h.last("sequence-load").id });
    const opening = h.runtime.openSession(REQUEST);
    await tick();
    const { id } = h.last("sequence-open");
    h.reply({ kind: "error", id, code: "budget-exceeded", message: "too much" });
    expect(await codeOf(opening)).toBe("budget-exceeded");
    await opened(h);
  });
});

describe("loading", () => {
  it("is over once the worker says so", async () => {
    const h = harness();
    let loaded = false;
    const loading = h.runtime.loaded().then(() => (loaded = true));
    await tick();
    expect(loaded).toBe(false);
    h.reply({ kind: "sequence-loaded", id: h.last("sequence-load").id });
    await loading;
  });

  it("gives every open the reason a model cannot run here, and posts no session", async () => {
    const h = harness();
    const { id } = h.last("sequence-load");
    h.reply({ kind: "error", id, code: "graph-not-runnable", message: "no", detail: "requires f16" });
    const error = await h.runtime.loaded().catch((caught: unknown) => caught);
    expect(error).toMatchObject({ code: "graph-not-runnable", cause: "requires f16" });
    expect(await h.runtime.openSession(REQUEST).catch((caught: unknown) => caught)).toBe(error);
    expect(h.all("sequence-open")).toHaveLength(0);
  });
});

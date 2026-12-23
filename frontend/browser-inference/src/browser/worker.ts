/**
 * The persistent inference worker: the only file in this package that imports ONNX
 * Runtime, and the only place an `InferenceSession` or a `Tensor` exists.
 *
 * It lives from `createInferenceRuntime()` to `dispose()` and keeps every graph loaded
 * in that span, because an ORT session costs hundreds of milliseconds to create and the
 * interactions this exists for re-run one graph against state a previous run produced.
 * That is the opposite of `@visionset/media`'s worker-per-operation lifecycle, and the
 * reason is written down in `docs/content/architecture/decisions/`.
 *
 * `onnxruntime-web/webgpu` rather than the root specifier: that subpath is the build
 * carrying the WebGPU execution provider, and its WebAssembly binary carries the CPU
 * kernels too, so one artifact serves both paths.
 */
import * as ort from "onnxruntime-web/webgpu";

import type { ExecutionProvider } from "../capabilities.js";
import { InferenceRuntimeError, isInferenceRuntimeError } from "../errors.js";
import type { InferenceRuntimeErrorCode } from "../errors.js";
import type { PromptableModelDefinition } from "../models/definition.js";
import { EFFICIENTVIT_SAM_L0_DEFINITION } from "../models/efficientVitSam.js";
import { EFFICIENT_SAM_TI_DEFINITION } from "../models/efficientSam.js";
import { createModelHost } from "../models/host.js";
import { MOBILE_SAM_DEFINITION } from "../models/mobileSam.js";
import type { ModelHost } from "../models/host.js";
import type { EmbeddingKey, PixelImage, PointPrompt } from "../models/promptable.js";
import type { Sam21Graphs } from "../models/sam21.js";
import type { SequenceLimits } from "../models/sequence.js";
import { createSequenceHost, type SequenceHost } from "../models/sequenceHost.js";
import type {
  FromWorker,
  GraphId,
  OperationId,
  RunInputs,
  RunOutputs,
  TensorLike,
  ToWorker,
} from "../protocol.js";
import { createGuardedSession, deviceLoss, type GuardedSession } from "./guardedSession.js";
import { ortSessions } from "./ortSessions.js";

const sessions = new Map<GraphId, GuardedSession>();

/**
 * The one EfficientSAM-Ti model this worker holds, if `model-load` has succeeded.
 *
 * Separate from `sessions`: a model's two graphs are never addressed by `GraphId` or run
 * with the generic `run` message, because `createModelHost` owns their calling
 * convention (encode once, decode many) and the encoder/decoder feed names.
 */
let host: ModelHost | null = null;

/** The sequence model this worker holds, if `sequence-load` has succeeded. */
let sequence: SequenceHost | null = null;

/**
 * Every promptable-segmentation model this worker knows how to host, keyed by the
 * `modelId` a `model-load` message names. Adding a model to this package is: write its
 * `PromptableModelDefinition` (a `<model>.ts` beside `efficientSam.ts`), add it here, and
 * add a `create<Model>Runtime` factory in `browser/index.ts` -- nothing in this file's
 * message handling changes.
 */
const MODEL_DEFINITIONS: Readonly<Record<string, PromptableModelDefinition>> = {
  [EFFICIENT_SAM_TI_DEFINITION.id]: EFFICIENT_SAM_TI_DEFINITION,
  [MOBILE_SAM_DEFINITION.id]: MOBILE_SAM_DEFINITION,
  [EFFICIENTVIT_SAM_L0_DEFINITION.id]: EFFICIENTVIT_SAM_L0_DEFINITION,
};

/**
 * Ids the main thread has asked us to forget.
 *
 * ORT offers no way to interrupt a `session.run()` that has started, so cancelling is
 * this: never start a queued operation, and throw away the result of a running one. The
 * caller was settled on the main thread the instant it aborted, so nothing here is on
 * anyone's critical path.
 */
const cancelled = new Set<OperationId>();

/**
 * The ids of every operation this worker still owns, except `configure`, `cancel` and
 * `shutdown`: queued behind the serial `queue`, or running right now.
 *
 * Operation ids are minted once and never reused for the life of a persistent worker, so
 * any record kept past the operation it names is kept forever. Two rules bound both sets
 * together, and neither is optional:
 *
 * - a `cancel` is recorded only while its id is still in `known`, so the main thread's
 *   `cancel` racing a `result` the worker already sent is ignored rather than remembered;
 * - every path out of one of these handlers — success, failure, cancelled before the
 *   work started, cancelled after it started — drops that id from *both* sets in a
 *   `finally`.
 *
 * Together they are the invariant: `cancelled` holds markers only for operations this
 * worker still owns, and an operation that has left owns nothing here. A model operation
 * is not a special case of this: it is queued the same way, for the same reason —
 * `host.ts` inserts into its embedding cache after an `await`, so an unserialised `release`
 * racing an in-flight `prepare` could orphan the encoder's embedding.
 */
const known = new Set<OperationId>();

/** One session, one queue: operations are serialised rather than interleaved. */
let queue: Promise<void> = Promise.resolve();

let nextGraphId = 1;

function reply(message: FromWorker, transfer?: Transferable[]): void {
  if (transfer !== undefined && transfer.length > 0) self.postMessage(message, { transfer });
  else self.postMessage(message);
}

function fail(id: OperationId, code: InferenceRuntimeErrorCode, error: unknown): void {
  reply({
    kind: "error",
    id,
    code,
    message: `The inference worker could not complete this operation (${code}).`,
    // ORT's own text, carried for a developer to read. It is never the contract.
    detail: error instanceof Error ? error.message : String(error),
  });
}

/**
 * Preserves an `InferenceRuntimeError`'s own code — `prompt-rejected`, `image-superseded`,
 * `device-lost`, the `graph-load-failed` a missing model raises — rather than flattening every
 * failure to one code the way a raw ORT exception is. `otherwise` names what a raw one means here.
 */
function failWith(id: OperationId, otherwise: InferenceRuntimeErrorCode, error: unknown): void {
  if (!isInferenceRuntimeError(error)) {
    fail(id, otherwise, error);
    return;
  }
  const { code, message, cause } = error;
  const detail = cause === undefined ? undefined : cause instanceof Error ? cause.message : String(cause);
  reply({ kind: "error", id, code, message, detail });
}

function withTrailingSlash(base: string): string {
  return base.endsWith("/") ? base : `${base}/`;
}

/**
 * Where the ORT WebAssembly artifacts are fetched from.
 *
 * Resolved against this module's own URL by default, so the built worker finds the
 * `ort/` directory the build step put beside it and an installed package works with the
 * host serving nothing special. A host that would rather serve them from its own origin
 * — or whose bundler has moved this worker away from that directory — passes
 * `assetBaseUrl`; the main thread never guesses this location, because only the
 * worker knows where it was loaded from.
 *
 * The trailing slash is re-applied to the resolved string rather than trusted to the
 * literal: a bundler that rewrites `import.meta.url`-relative asset URLs can emit the
 * directory without it, and ORT then resolves its `.mjs` glue as a *sibling* of `ort`
 * instead of a file inside it — a 404 a dev server answers with an SPA fallback, so the
 * dynamic import receives HTML and every execution provider fails to initialize.
 */
function assetsAt(stated: string | undefined): string {
  if (stated !== undefined && stated !== "") return withTrailingSlash(stated);
  return withTrailingSlash(new URL("./ort/", import.meta.url).href);
}

function toTensor(input: TensorLike): ort.Tensor {
  return new ort.Tensor("float32", input.data, [...input.dims]);
}

function fromTensor(value: ort.Tensor): TensorLike {
  // ORT returns its own typed array; copying is what lets the result be transferred
  // without detaching a buffer the session may still own.
  return { data: Float32Array.from(value.data as Float32Array), dims: [...value.dims] };
}

function configure(id: OperationId, providers: readonly ExecutionProvider[], wasmThreads: number, assetBaseUrl: string | undefined): void {
  try {
    ort.env.wasm.wasmPaths = assetsAt(assetBaseUrl);
    // Threads beyond the first need SharedArrayBuffer, which needs cross-origin
    // isolation, which this project does not require of its hosts. The main thread has
    // already resolved that to a number; honouring it here is the whole accommodation.
    ort.env.wasm.numThreads = wasmThreads;
    reply({ kind: "ready", id, providers });
  } catch (error) {
    fail(id, "worker-initialization-failed", error);
  }
}

async function loadGraph(id: OperationId, bytes: Uint8Array, providers: readonly ExecutionProvider[]): Promise<void> {
  try {
    if (cancelled.delete(id)) return;
    try {
      const session = await createGuardedSession(bytes, providers);
      if (cancelled.delete(id)) {
        await session.release();
        return;
      }
      const graphId: GraphId = `graph-${nextGraphId++}`;
      sessions.set(graphId, session);
      reply({ kind: "loaded", id, graphId });
    } catch (error) {
      failWith(id, "graph-load-failed", error);
    }
  } finally {
    // Both sets, on every path. The cancellation checks above delete the marker only on
    // the paths that observe it; a run cancelled while ORT was working and then failing
    // reaches none of them, and that is precisely the leak this closes.
    cancelled.delete(id);
    known.delete(id);
  }
}

async function run(id: OperationId, graphId: GraphId, inputs: RunInputs): Promise<void> {
  try {
    if (cancelled.delete(id)) return;
    const session = sessions.get(graphId);
    if (session === undefined) {
      fail(id, "graph-load-failed", new Error(`No graph is loaded under ${graphId}.`));
      return;
    }
    try {
      const feeds: Record<string, ort.Tensor> = {};
      for (const [name, input] of Object.entries(inputs)) feeds[name] = toTensor(input);

      const answer = await session.run(feeds);

      // The caller has already been settled as cancelled on the main thread; sending the
      // result would only be a message the routing rule drops.
      if (cancelled.delete(id)) return;

      const outputs: Record<string, TensorLike> = {};
      for (const name of session.outputNames) {
        const value = answer[name];
        if (value !== undefined) outputs[name] = fromTensor(value);
      }
      reply(
        { kind: "result", id, outputs: outputs as RunOutputs },
        Object.values(outputs).map((tensor) => tensor.data.buffer as Transferable),
      );
    } catch (error) {
      failWith(id, "runtime-execution-failed", error);
    }
  } finally {
    // Both sets, on every path. The cancellation checks above delete the marker only on
    // the paths that observe it; a run cancelled while ORT was working and then failing
    // reaches none of them, and that is precisely the leak this closes.
    cancelled.delete(id);
    known.delete(id);
  }
}

function failFromModel(id: OperationId, error: unknown): void {
  failWith(id, "runtime-execution-failed", error);
}

function requireHost(): ModelHost {
  if (host === null) {
    throw new InferenceRuntimeError("graph-load-failed", "No model is loaded.");
  }
  return host;
}

async function modelLoad(
  id: OperationId,
  modelId: string,
  encoder: Uint8Array,
  decoder: Uint8Array,
  embeddingCacheBytes: number | undefined,
): Promise<void> {
  try {
    if (cancelled.delete(id)) return;
    const definition = MODEL_DEFINITIONS[modelId];
    if (definition === undefined) {
      fail(
        id,
        "graph-load-failed",
        new Error(`No model is registered under modelId ${JSON.stringify(modelId)}.`),
      );
      return;
    }
    // Tracked outside the inner try so a failure partway through `load()` — the
    // realistic one is the decoder create throwing after the encoder create already
    // succeeded — still has a reference to release, rather than leaking whatever `load()`
    // managed to create before it threw.
    let created: ModelHost | null = null;
    try {
      created = createModelHost(ortSessions(providers), definition, { embeddingCacheBytes });
      await created.load(encoder, decoder);
      if (cancelled.delete(id)) {
        await created.release();
        return;
      }
      // Swap first, release the replaced model best-effort second: a throwing release on
      // the way out must not leave `host` pointing at a half-released model while the
      // two brand-new sessions in `created` sit unreferenced. The replaced model is gone
      // either way, so its release failing changes nothing about what happens next.
      const previous = host;
      host = created;
      try {
        await previous?.release();
      } catch {
        /* the replaced model is gone either way */
      }
      reply({ kind: "model-loaded", id });
    } catch (error) {
      await created?.release().catch(() => {
        /* already failing; nothing left to report this against */
      });
      failWith(id, "graph-load-failed", error);
    }
  } finally {
    cancelled.delete(id);
    known.delete(id);
  }
}

async function modelPrepare(
  id: OperationId,
  width: number,
  height: number,
  rgb: Uint8Array,
  key: EmbeddingKey | undefined,
): Promise<void> {
  try {
    if (cancelled.delete(id)) return;
    try {
      const active = requireHost();
      const answer = await active.prepare({ width, height, rgb }, key);
      if (cancelled.delete(id)) {
        // A fresh embedding is already in the cache and its caller will never learn the
        // generation, so it is dropped. A reused one belongs to other handles and stays.
        if (!answer.reused) active.forget(answer.generation);
        return;
      }
      reply({
        kind: "prepared",
        id,
        generation: answer.generation,
        width: answer.width,
        height: answer.height,
      });
    } catch (error) {
      failFromModel(id, error);
    }
  } finally {
    cancelled.delete(id);
    known.delete(id);
  }
}

async function modelSuggest(
  id: OperationId,
  generation: number,
  prompt: PointPrompt,
): Promise<void> {
  try {
    if (cancelled.delete(id)) return;
    try {
      const segmentation = await requireHost().suggest(generation, prompt);
      if (cancelled.delete(id)) return;
      const mask = segmentation.mask;
      reply(
        {
          kind: "segmentation",
          id,
          width: segmentation.width,
          height: segmentation.height,
          mask,
          confidence: segmentation.confidence,
        },
        [mask.buffer as Transferable],
      );
    } catch (error) {
      failFromModel(id, error);
    }
  } finally {
    cancelled.delete(id);
    known.delete(id);
  }
}

async function sequenceLoad(
  id: OperationId,
  graphs: Sam21Graphs,
  limits: SequenceLimits,
): Promise<void> {
  try {
    if (cancelled.delete(id)) return;
    try {
      const created = createSequenceHost(ortSessions(providers), limits);
      await created.load(graphs);
      const previous = sequence;
      sequence = created;
      await previous?.release();
      reply({ kind: "sequence-loaded", id });
    } catch (error) {
      failWith(id, "graph-load-failed", error);
    }
  } finally {
    cancelled.delete(id);
    known.delete(id);
  }
}

/** The shape every operation on a loaded sequence model shares: skip, work, answer, let go. */
async function onSequence(
  id: OperationId,
  work: (host: SequenceHost) => FromWorker | Promise<FromWorker>,
): Promise<void> {
  try {
    if (cancelled.has(id)) return;
    try {
      if (sequence === null) {
        throw new InferenceRuntimeError("graph-load-failed", "No sequence model is loaded.");
      }
      const answer = await work(sequence);
      if (cancelled.has(id)) return;
      reply(
        answer,
        answer.kind === "sequence-frame"
          ? answer.objects.map((object) => object.mask.buffer as Transferable)
          : undefined,
      );
    } catch (error) {
      if (!cancelled.has(id)) failFromModel(id, error);
    }
  } finally {
    cancelled.delete(id);
    known.delete(id);
  }
}

/**
 * Lets a waiting `cancel` in before answering. ONNX Runtime's CPU path can finish a run
 * without the worker ever returning to its event loop, and a message is only delivered there.
 */
async function cancelledMeanwhile(id: OperationId): Promise<boolean> {
  await new Promise((resolve) => setTimeout(resolve, 0));
  return cancelled.has(id);
}

function sequenceStep(
  id: OperationId,
  sessionId: string,
  step: number,
  image: PixelImage,
): Promise<void> {
  return onSequence(id, async (active) => ({
    kind: "sequence-frame",
    id,
    ...(await active.step(sessionId, step, image, () => cancelledMeanwhile(id))),
  }));
}

async function shutdown(id: OperationId): Promise<void> {
  for (const session of sessions.values()) {
    // Best effort: `terminate()` on the main thread is what guarantees the stop, and it
    // may well arrive before this loop does. A release that throws must not prevent the
    // next one.
    try {
      await session.release();
    } catch {
      /* the worker is ending anyway */
    }
  }
  sessions.clear();
  try {
    await host?.release();
  } catch {
    /* the worker is ending anyway */
  }
  host = null;
  await sequence?.release();
  sequence = null;
  reply({ kind: "disposed", id });
  self.close();
}

/** Configured once, by the first message, and read by every later operation. */
let providers: readonly ExecutionProvider[] = ["wasm"];

/**
 * Puts an operation behind the others. Its id is recorded now rather than when it runs, so a
 * `cancel` that arrives while it waits is not mistaken for one about an id this worker never
 * heard of. Once the device is lost nothing runs any more, and each is answered with that.
 */
function enqueue(id: OperationId, work: () => Promise<void>): void {
  known.add(id);
  queue = queue.then(() => {
    const loss = deviceLoss();
    if (loss === null) return work();
    if (!cancelled.delete(id)) failFromModel(id, loss);
    known.delete(id);
  });
}

self.addEventListener("message", (event: MessageEvent<ToWorker>) => {
  const message = event.data;
  switch (message.kind) {
    case "configure":
      providers = message.providers;
      configure(message.id, message.providers, message.wasmThreads, message.assetBaseUrl);
      return;
    case "load-graph":
      enqueue(message.id, () => loadGraph(message.id, message.bytes, providers));
      return;
    case "run":
      enqueue(message.id, () => run(message.id, message.graphId, message.inputs));
      return;
    case "model-load":
      enqueue(message.id, () =>
        modelLoad(message.id, message.modelId, message.encoder, message.decoder, message.embeddingCacheBytes),
      );
      return;
    case "model-prepare":
      enqueue(message.id, () =>
        modelPrepare(message.id, message.width, message.height, message.rgb, message.key),
      );
      return;
    case "model-suggest":
      enqueue(message.id, () => modelSuggest(message.id, message.generation, message.prompt));
      return;
    case "sequence-load":
      enqueue(message.id, () => sequenceLoad(message.id, message.graphs, message.limits));
      return;
    case "sequence-open":
      enqueue(message.id, () =>
        onSequence(message.id, (active) => {
          active.open(message.sessionId, message.request);
          return { kind: "sequence-opened", id: message.id };
        }),
      );
      return;
    case "sequence-seeds":
      enqueue(message.id, () =>
        onSequence(message.id, (active) => {
          active.setSeeds(message.sessionId, message.seeds);
          return { kind: "sequence-seeded", id: message.id };
        }),
      );
      return;
    case "sequence-step": {
      const { id, sessionId, step, width, height, rgb } = message;
      enqueue(id, () => sequenceStep(id, sessionId, step, { width, height, rgb }));
      return;
    }
    case "sequence-close":
      enqueue(message.id, () =>
        onSequence(message.id, (active) => {
          active.close(message.sessionId);
          return { kind: "sequence-closed", id: message.id };
        }),
      );
      return;
    case "cancel":
      // Recorded only while the worker still owns this id — queued or running. An id
      // it has already finished with (or never had) is not remembered: there is
      // nothing left to cancel, and remembering it anyway would be a tombstone this
      // persistent worker keeps for the rest of its life.
      if (known.has(message.id)) cancelled.add(message.id);
      return;
    case "shutdown":
      queue = queue.then(() => shutdown(message.id));
      return;
  }
});

import { InferenceRuntimeError } from "../errors.js";
import { createOperationCore, type RuntimeConfiguration } from "../operations.js";
import type { WorkerChannel } from "../protocol.js";
import type { PixelImage } from "./promptable.js";
import { SAM21_GRAPHS, type Sam21Graphs } from "./sam21.js";
import {
  DEFAULT_SEQUENCE_LIMITS,
  copySeeds,
  requireSequenceFrame,
  requireUsableSequence,
  requireWithinLimits,
  sequenceStepAt,
  sequenceStepCount,
  type SequenceFrameResult,
  type SequenceLimits,
  type SequenceRequest,
  type SequenceSegmentationRuntime,
  type SequenceSession,
} from "./sequence.js";
import type { SequenceStepAnswer } from "./sequenceHost.js";

/** Work that can be ended from outside, and the one error whoever awaits it is then given. */
interface Scope {
  readonly signal: AbortSignal;
  end(error: InferenceRuntimeError): void;
  /** Ends this scope with `cancelled` when the caller's signal aborts. */
  follow(signal: AbortSignal | undefined): void;
  detach(): void;
  check(): void;
  /** `work`, or the scope's own error the moment it ends, even if `work` never settles. */
  race<T>(work: Promise<T>): Promise<T>;
}

function createScope(): Scope {
  const controller = new AbortController();
  const { signal } = controller;
  let detach = (): void => {};
  const end = (error: InferenceRuntimeError): void => {
    if (!signal.aborted) controller.abort(error);
  };
  return {
    signal,
    end,
    follow(caller) {
      if (caller === undefined) return;
      const abort = (): void => end(new InferenceRuntimeError("cancelled"));
      if (caller.aborted) {
        abort();
        return;
      }
      caller.addEventListener("abort", abort, { once: true });
      detach = () => caller.removeEventListener("abort", abort);
    },
    detach: () => detach(),
    check() {
      if (signal.aborted) throw signal.reason;
    },
    race<T>(work: Promise<T>) {
      return new Promise<T>((resolve, reject) => {
        const ended = (): void => reject(signal.reason as InferenceRuntimeError);
        if (signal.aborted) ended();
        else signal.addEventListener("abort", ended, { once: true });
        work
          .then(resolve, (error: unknown) => reject(signal.aborted ? signal.reason : error))
          .finally(() => signal.removeEventListener("abort", ended));
      });
    },
  };
}

interface SessionState {
  readonly id: string;
  request: SequenceRequest;
  revision: number;
  /** The open or the run in progress, if any. */
  scope: Scope | null;
  ended: InferenceRuntimeError | null;
  closing: Promise<void> | null;
}

function endSession(state: SessionState, error: InferenceRuntimeError): void {
  state.ended ??= error;
  state.scope?.end(state.ended);
  state.scope = null;
}

/**
 * The main-thread half of a sequence session, over `createOperationCore`.
 *
 * Operation ids already drop a reply nobody waits for. What they cannot see is an answer that
 * is delivered correctly to a run that has since been replaced, so every run has a scope, and
 * the scope is checked after each await and before each yield. Internal: a host obtains this
 * from `createSam21SequenceRuntime()`.
 */
export function createSequenceClient(
  channel: WorkerChannel,
  configuration: RuntimeConfiguration,
  graphs: Sam21Graphs,
  limits: SequenceLimits = DEFAULT_SEQUENCE_LIMITS,
): SequenceSegmentationRuntime {
  const core = createOperationCore(channel, configuration);
  let active: SessionState | null = null;
  let nextSession = 1;

  const loaded = core.request<void>((id) => ({ kind: "sequence-load", id, graphs, limits }), {
    transfer: SAM21_GRAPHS.map((name) => graphs[name].buffer),
  });
  void loaded.catch(() => {});

  /** Settles once the worker has let go, or has died and so holds nothing. */
  function closeInWorker(sessionId: string): Promise<void> {
    return core
      .request<undefined>((id) => ({ kind: "sequence-close", id, sessionId }))
      .catch(() => undefined);
  }

  async function* iterate(
    state: SessionState,
    run: Scope,
    frameAt: (frame: number) => PixelImage | Promise<PixelImage>,
    signal: AbortSignal | undefined,
  ): AsyncGenerator<SequenceFrameResult, void, undefined> {
    const { id: sessionId, request, revision } = state;
    const { frameCount, seeds } = request;
    try {
      run.follow(signal);
      const total = sequenceStepCount(frameCount, seeds);
      for (let step = 0; step < total; step += 1) {
        run.check();
        const { frame } = sequenceStepAt(step, frameCount, seeds);
        const image = await run.race((async () => frameAt(frame))());
        run.check();
        requireSequenceFrame(image, request);
        const { width, height } = image;
        // A clone would carry the whole buffer a view belongs to; this is one frame's pixels.
        const rgb = image.rgb.slice();
        const answer = await run.race(
          core.request<SequenceStepAnswer>(
            (id) => ({ kind: "sequence-step", id, sessionId, step, width, height, rgb }),
            { signal: run.signal, transfer: [rgb.buffer] },
          ),
        );
        run.check();
        yield { sessionId, revision, ...answer };
      }
      run.check();
    } finally {
      run.detach();
      if (state.scope === run) state.scope = null;
    }
  }

  function sessionOver(state: SessionState): SequenceSession {
    return {
      id: state.id,
      get revision() {
        return state.revision;
      },

      propagate(frameAt, options) {
        const run = createScope();
        if (state.ended !== null) {
          run.end(state.ended);
        } else {
          state.scope?.end(
            new InferenceRuntimeError("session-superseded", "Another run of this session started."),
          );
          state.scope = run;
        }
        return iterate(state, run, frameAt, options?.signal);
      },

      async updateSeeds(seeds) {
        if (state.ended !== null) throw state.ended;
        requireUsableSequence({ ...state.request, seeds });
        state.request = { ...state.request, seeds: copySeeds(seeds) };
        state.revision += 1;
        state.scope?.end(
          new InferenceRuntimeError("session-superseded", "This run's seeds were replaced."),
        );
        state.scope = null;
        const replacement = state.request.seeds;
        await core.request<undefined>((id) => ({
          kind: "sequence-seeds",
          id,
          sessionId: state.id,
          seeds: replacement,
        }));
      },

      close() {
        if (state.closing === null) {
          endSession(
            state,
            new InferenceRuntimeError("session-superseded", "This sequence session was closed."),
          );
          if (active === state) active = null;
          state.closing = closeInWorker(state.id);
        }
        return state.closing;
      },
    };
  }

  return {
    ready: () => core.ready,
    loaded: () => loaded,

    async openSession(request, options) {
      requireUsableSequence(request);
      requireWithinLimits(request, limits);
      if (options?.signal?.aborted === true) throw new InferenceRuntimeError("cancelled");
      const { width, height, frameCount } = request;
      const scope = createScope();
      const state: SessionState = {
        id: `sequence-${nextSession++}`,
        request: { width, height, frameCount, seeds: copySeeds(request.seeds) },
        revision: 1,
        scope,
        ended: null,
        closing: null,
      };
      // Before any await: from this line on, nothing the previous session does can answer.
      if (active !== null) {
        endSession(active, new InferenceRuntimeError("session-superseded"));
        // Not left to the open below, which a cancellation can stop from ever happening.
        void closeInWorker(active.id);
      }
      active = state;
      scope.follow(options?.signal);
      try {
        await scope.race(loaded);
        scope.check();
        await scope.race(
          core.request<undefined>(
            (id) => ({
              kind: "sequence-open",
              id,
              sessionId: state.id,
              request: state.request,
            }),
            { signal: scope.signal },
          ),
        );
        scope.check();
      } catch (error) {
        if (active === state) active = null;
        // The worker may have opened it before it heard the cancellation.
        void closeInWorker(state.id);
        throw error;
      } finally {
        scope.detach();
      }
      state.scope = null;
      return sessionOver(state);
    },

    dispose() {
      if (active !== null) endSession(active, new InferenceRuntimeError("disposed"));
      active = null;
      core.dispose();
    },
  };
}

/**
 * Every way this runtime can fail, and no more.
 *
 * The union is closed because a caller switches on it. There is deliberately no
 * `wasm-unavailable`: a browser without WebAssembly is `unsupported-runtime`, and
 * two codes for one state would be a contract lying about how many things can go
 * wrong. A code is added when a failure that callers must distinguish becomes
 * possible, not in anticipation of one.
 *
 * `worker-initialization-failed` names a `configure` operation that answered with an
 * ordinary error reply — the worker started, ran, and told us it could not set itself
 * up. `worker-crashed` names the other channel of failure: the browser `Worker` itself
 * emitted an `error` event, which carries no operation id and can happen at any point
 * in the worker's life, not only at startup. Both are terminal for the runtime that
 * received them; they differ in what actually failed, and a caller may reasonably
 * treat one as retryable-by-a-fresh-runtime and the other as a build/asset problem.
 *
 * `prompt-rejected` and `image-superseded` are the model layer's two, and both exist for the
 * same reason: a caller can fix them and the runtime is still good. `prompt-rejected` covers
 * both a prompt and an image the model layer refuses to run — an over-long prompt (the model
 * takes six points, and a seventh click that silently did nothing is worse than a refusal)
 * and an image with an unusable width, height or byte count, which is not a prompt but fails
 * for the same reason: it cannot be expressed to this model, so it is refused rather than
 * guessed at. `image-superseded` is the other half of holding a bounded set of embeddings: a
 * handle for an image the worker has replaced or evicted names nothing, and answering it with the current
 * image's mask would be a wrong answer rather than an error.
 *
 * `session-superseded` is the sequence layer's: the session, or the run of it, that this call
 * belonged to was replaced or closed. The runtime is still good and a new session can be opened.
 *
 * `budget-exceeded` is a limit the host set, refused before the work starts. `graph-not-runnable`
 * is a graph that loaded and then could not answer once on this device, which other bytes will not
 * fix. `device-lost` is the GPU going away; like `worker-crashed` it ends the runtime, and a host
 * that wants to go on starts another one.
 */
export type InferenceRuntimeErrorCode =
  | "unsupported-runtime"
  | "worker-initialization-failed"
  | "worker-crashed"
  | "webgpu-unavailable"
  | "graph-load-failed"
  | "runtime-execution-failed"
  | "prompt-rejected"
  | "image-superseded"
  | "session-superseded"
  | "budget-exceeded"
  | "graph-not-runnable"
  | "device-lost"
  | "cancelled"
  | "disposed";

/**
 * One sentence per code, so a caller that only logs `error.message` still gets
 * something true. A caller that wants to branch reads `code`.
 */
const DEFAULT_MESSAGE: Readonly<Record<InferenceRuntimeErrorCode, string>> = {
  "unsupported-runtime":
    "This environment provides no Worker or no WebAssembly, so no inference runtime can exist here.",
  "worker-initialization-failed": "The inference worker could not be started or configured.",
  "worker-crashed":
    "The inference worker terminated unexpectedly and this runtime can no longer be used.",
  "webgpu-unavailable": "WebGPU was required, but this environment declares none.",
  "graph-load-failed": "The graph could not be loaded.",
  "runtime-execution-failed": "The graph could not be run.",
  "prompt-rejected":
    "This prompt or image cannot be expressed to this model, so it was refused rather than trimmed to fit.",
  "image-superseded":
    "The prepared image this refers to is no longer the one the runtime holds; prepare it again.",
  "session-superseded":
    "The sequence session or run this belongs to was replaced or closed; open or start another.",
  "budget-exceeded": "This needs more than the limits this runtime was given.",
  "graph-not-runnable": "The model's graphs loaded, but they do not run on this device.",
  "device-lost": "The GPU device was lost and this runtime can no longer be used; start another.",
  cancelled: "The operation was cancelled by its caller.",
  disposed: "The runtime was disposed while this operation was outstanding.",
};

/**
 * The single error type this package raises.
 *
 * `code` is the contract and `cause` is the diagnostics. When the failure happened
 * inside ONNX Runtime, its own exception text travels as `cause` and is never
 * promoted to being the contract — a caller switches on `code`, a developer reads
 * `cause`. Codes cross the worker boundary as strings, because an `Error` does not
 * structured-clone usefully, and are rebuilt here on the main thread, so a caller
 * cannot tell which side of the boundary failed. That is the point.
 */
/**
 * The mark `isInferenceRuntimeError` looks for, taken from the global symbol registry
 * rather than created fresh.
 *
 * `instanceof` is wrong here, and it is wrong for a packaging reason rather than a
 * stylistic one. This package publishes two entry points and bundles each one whole, so
 * a consumer importing `createInferenceRuntime` from `./browser` and
 * `isInferenceRuntimeError` from `.` holds **two copies of this class**, and an error
 * thrown by one is not an instance of the other. Measured, not theorised: the browser
 * suite's cancellation test failed exactly this way. `Symbol.for` returns the same
 * symbol to every copy, so the check survives the split.
 */
const BRAND = Symbol.for("@visionset/browser-inference.InferenceRuntimeError");

export class InferenceRuntimeError extends Error {
  readonly code: InferenceRuntimeErrorCode;

  constructor(
    code: InferenceRuntimeErrorCode,
    message?: string,
    options?: { readonly cause?: unknown },
  ) {
    super(message ?? DEFAULT_MESSAGE[code], options);
    this.name = "InferenceRuntimeError";
    this.code = code;
    // Defined rather than assigned, so it is non-enumerable and stays out of anything
    // that walks the error's own keys.
    Object.defineProperty(this, BRAND, { value: true });
  }
}

export function isInferenceRuntimeError(value: unknown): value is InferenceRuntimeError {
  return (
    typeof value === "object" && value !== null && (value as Record<symbol, unknown>)[BRAND] === true
  );
}

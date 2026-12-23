/**
 * ONNX Runtime sessions that know whether the GPU under them is still there.
 *
 * A lost device is not reported by the call it breaks: that call may fail with a message about
 * a buffer, or never settle. Everything here therefore races the device's own `lost` promise.
 */
import * as ort from "onnxruntime-web/webgpu";

import type { ExecutionProvider } from "../capabilities.js";
import { InferenceRuntimeError } from "../errors.js";

type Feeds = Record<string, ort.Tensor>;
type Answer = Awaited<ReturnType<ort.InferenceSession["run"]>>;

export interface GuardedSession {
  readonly outputNames: readonly string[];
  run(feeds: Feeds): Promise<Answer>;
  release(): Promise<void>;
}

let device: GPUDevice | null = null;
let loss: InferenceRuntimeError | null = null;
let live = 0;
const waiting = new Set<(error: InferenceRuntimeError) => void>();

/** Why this worker can no longer answer, or `null` while it can. */
export function deviceLoss(): InferenceRuntimeError | null {
  return loss;
}

function watch(current: GPUDevice): void {
  device = current;
  void current.lost.then((info) => {
    if (device !== current) return;
    device = null;
    // Letting the last session go lets its device go too.
    if (live === 0 && info.reason === "destroyed") return;
    loss = new InferenceRuntimeError("device-lost", undefined, {
      cause: `${info.reason}: ${info.message}`,
    });
    for (const reject of waiting) reject(loss);
    waiting.clear();
  });
}

let observing = false;

/**
 * Watches the device from the moment ONNX Runtime asks for it. Its own `env.webgpu.device` is
 * set only once the first session exists, which leaves a loss during that creation unseen.
 */
function observeDevices(): void {
  if (observing || typeof GPUAdapter === "undefined") return;
  observing = true;
  const request = GPUAdapter.prototype.requestDevice;
  GPUAdapter.prototype.requestDevice = async function (...args) {
    const requested = await request.apply(this, args);
    watch(requested);
    return requested;
  };
}

async function untilLost<T>(start: () => Promise<T>): Promise<T> {
  if (loss !== null) throw loss;
  let reject: (error: InferenceRuntimeError) => void = () => {};
  const lost = new Promise<never>((_, refuse) => (reject = refuse));
  waiting.add(reject);
  try {
    return await Promise.race([start(), lost]);
  } catch (error) {
    // The broken call can reject a moment before the device says that it is gone.
    if (device !== null && loss === null) await new Promise((resolve) => setTimeout(resolve, 0));
    throw loss ?? error;
  } finally {
    waiting.delete(reject);
  }
}

/** `navigator.gpu` promises no adapter, and without one ONNX Runtime only reports a bad graph. */
async function requireAdapter(): Promise<void> {
  const gpu = typeof navigator === "undefined" ? undefined : navigator.gpu;
  const adapter = await gpu?.requestAdapter().catch(() => null);
  if (adapter === undefined || adapter === null) {
    throw new InferenceRuntimeError(
      "webgpu-unavailable",
      "WebGPU was required, but this browser offers no GPU adapter.",
    );
  }
}

export async function createGuardedSession(
  bytes: Uint8Array,
  providers: readonly ExecutionProvider[],
): Promise<GuardedSession> {
  if (providers.includes("webgpu")) observeDevices();
  if (device === null && !providers.includes("wasm")) await requireAdapter();
  const session = await untilLost(() =>
    ort.InferenceSession.create(bytes, { executionProviders: [...providers] }),
  );
  live += 1;
  let released = false;
  const release = async (): Promise<void> => {
    if (released) return;
    released = true;
    live -= 1;
    // A lost device ends the worker, which frees what a release here could only hang on.
    if (loss === null) await session.release();
  };
  return {
    outputNames: session.outputNames,
    run: (feeds) => untilLost(() => session.run(feeds)),
    release,
  };
}

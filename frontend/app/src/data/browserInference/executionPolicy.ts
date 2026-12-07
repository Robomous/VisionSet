import type { ExecutionPolicy } from "@visionset/browser-inference";

import type { BrowserExecutionProvider, BrowserModelAdmission } from "./admissionCatalog.js";

/**
 * A runtime was asked to execute an artifact on a provider its manifest does not record as
 * verified. Refused before any graph is loaded: WebAssembly passing says nothing about WebGPU,
 * and the reverse.
 */
export class UnverifiedExecutionProviderError extends Error {
  readonly code = "unverified-execution-provider";

  constructor(
    readonly modelId: string,
    readonly policy: ExecutionPolicy,
    readonly verified: readonly BrowserExecutionProvider[],
  ) {
    super(
      `${modelId} was verified on ${verified.join(" and ")} only, so execution policy "${policy}" is refused. ` +
        "No other provider is substituted.",
    );
    this.name = "UnverifiedExecutionProviderError";
  }
}

const NEEDS: Readonly<Record<ExecutionPolicy, readonly BrowserExecutionProvider[]>> = {
  "wasm-only": ["wasm"],
  "require-webgpu": ["webgpu"],
  "prefer-webgpu": ["webgpu", "wasm"],
};

/**
 * The execution policy a model may run under: the one its manifest's verified providers
 * cover. Without a request that is the widest policy the evidence supports; with one, the
 * request itself, or a refusal. `prefer-webgpu` lets ONNX Runtime place operators on either
 * provider, so it is allowed only when both were verified.
 */
export function executionPolicyFor(
  admission: Pick<BrowserModelAdmission, "id" | "runtime">,
  requested?: ExecutionPolicy,
): ExecutionPolicy {
  const verified = admission.runtime.executionProviders;
  const covered = new Set(verified);
  const policy = requested ?? defaultPolicy(covered);
  if (!NEEDS[policy].every((provider) => covered.has(provider))) {
    throw new UnverifiedExecutionProviderError(admission.id, policy, verified);
  }
  return policy;
}

function defaultPolicy(verified: ReadonlySet<BrowserExecutionProvider>): ExecutionPolicy {
  if (verified.has("webgpu") && verified.has("wasm")) return "prefer-webgpu";
  return verified.has("webgpu") ? "require-webgpu" : "wasm-only";
}

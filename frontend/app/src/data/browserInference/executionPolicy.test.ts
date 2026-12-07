import { describe, expect, it } from "vitest";

import type { BrowserExecutionProvider } from "./admissionCatalog.js";
import { EFFICIENT_SAM_TI_ADMISSION } from "./admissionCatalog.js";
import { executionPolicyFor, UnverifiedExecutionProviderError } from "./executionPolicy.js";

function verifiedOn(...providers: BrowserExecutionProvider[]) {
  return { id: "model", runtime: { ...EFFICIENT_SAM_TI_ADMISSION.runtime, executionProviders: providers } };
}

describe("executionPolicyFor", () => {
  it("defaults to the widest policy the verified providers cover", () => {
    expect(executionPolicyFor(verifiedOn("wasm", "webgpu"))).toBe("prefer-webgpu");
    expect(executionPolicyFor(verifiedOn("wasm"))).toBe("wasm-only");
    expect(executionPolicyFor(verifiedOn("webgpu"))).toBe("require-webgpu");
  });

  it("honours an explicit request the evidence covers", () => {
    expect(executionPolicyFor(verifiedOn("wasm", "webgpu"), "wasm-only")).toBe("wasm-only");
    expect(executionPolicyFor(verifiedOn("wasm", "webgpu"), "require-webgpu")).toBe("require-webgpu");
  });

  it("refuses a provider the artifact was not verified on instead of substituting another", () => {
    expect(() => executionPolicyFor(verifiedOn("wasm"), "require-webgpu")).toThrow(UnverifiedExecutionProviderError);
    expect(() => executionPolicyFor(verifiedOn("wasm"), "prefer-webgpu")).toThrow(/verified on wasm only/);
    expect(() => executionPolicyFor(verifiedOn("webgpu"), "wasm-only")).toThrow(UnverifiedExecutionProviderError);
  });

  it("is derived for the admitted EfficientSAM-Ti from its manifest, not restated", () => {
    expect(EFFICIENT_SAM_TI_ADMISSION.runtime.executionProviders).toEqual(["wasm", "webgpu"]);
  });
});

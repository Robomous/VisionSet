import { describe, expect, it } from "vitest";

import {
  ADMITTED_BROWSER_MODELS,
  EFFICIENT_SAM_TI_ADMISSION,
  EFFICIENT_SAM_TI_MANIFEST,
  offerable,
  type ArtifactManifest,
} from "./admissionCatalog.js";

function withVerdict(axis: string, verdict: "permitted" | "restricted" | "unknown"): ArtifactManifest {
  return {
    ...EFFICIENT_SAM_TI_MANIFEST,
    evidence: { ...EFFICIENT_SAM_TI_MANIFEST.evidence, [axis]: [{ verdict }] },
  };
}

describe("offerable", () => {
  it("offers the pending EfficientSAM-Ti for explicit download", () => {
    expect(ADMITTED_BROWSER_MODELS).toEqual([EFFICIENT_SAM_TI_ADMISSION]);
  });

  it("never offers a manifest whose evidence records a restriction", () => {
    const manifest = withVerdict("weights_license", "restricted");
    expect(offerable([{ admission: EFFICIENT_SAM_TI_ADMISSION, manifest }])).toEqual([]);
  });

  it("keeps offering one whose evidence is only unknown", () => {
    const manifest = withVerdict("weights_license", "unknown");
    expect(offerable([{ admission: EFFICIENT_SAM_TI_ADMISSION, manifest }])).toEqual([EFFICIENT_SAM_TI_ADMISSION]);
  });
});

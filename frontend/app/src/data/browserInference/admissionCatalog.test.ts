import { describe, expect, it } from "vitest";

import {
  OFFERED_BROWSER_MODELS,
  EFFICIENT_SAM_TI_ADMISSION,
  EFFICIENT_SAM_TI_MANIFEST,
  licenseLabelOf,
  offerable,
  verdictOf,
  type ArtifactManifest,
} from "./admissionCatalog.js";

function withVerdict(axis: string, verdict: "permitted" | "restricted" | "unknown"): ArtifactManifest {
  return {
    ...EFFICIENT_SAM_TI_MANIFEST,
    evidence: { ...EFFICIENT_SAM_TI_MANIFEST.evidence, [axis]: [{ verdict, revision: EFFICIENT_SAM_TI_MANIFEST.source.revision }] },
  };
}

describe("the admission's offers", () => {
  it("are the manifest's offers, answered in masks", () => {
    expect(EFFICIENT_SAM_TI_MANIFEST.offers).toEqual([{ task: "segment", prompt: "point_suggest" }]);
    expect(EFFICIENT_SAM_TI_ADMISSION.offers).toEqual([
      { task: "segment", prompt: "point_suggest", produces: ["mask"], modality: "image" },
    ]);
  });
});

describe("offerable", () => {
  it("offers the pending EfficientSAM-Ti for explicit download", () => {
    expect(OFFERED_BROWSER_MODELS).toEqual([EFFICIENT_SAM_TI_ADMISSION]);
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

describe("verdictOf", () => {
  it("leaves EfficientSAM-Ti pending on the axes nothing permits yet, in the kernel's words", () => {
    expect(EFFICIENT_SAM_TI_ADMISSION.verdict).toEqual({
      state: "pending",
      reason: "no permissive evidence for: weights_license, training_data, redistribution",
    });
  });

  it("denies on any restriction, reads an empty axis as unknown, and admits only all-permitted evidence", () => {
    expect(verdictOf(withVerdict("training_data", "restricted"))).toEqual({ state: "denied", reason: "restricted: training_data" });
    const permitted = Object.fromEntries(Object.keys(EFFICIENT_SAM_TI_MANIFEST.evidence).map((axis) => [axis, [{ verdict: "permitted" as const, revision: EFFICIENT_SAM_TI_MANIFEST.source.revision }]]));
    expect(verdictOf({ ...EFFICIENT_SAM_TI_MANIFEST, evidence: permitted })).toEqual({ state: "admitted", reason: null });
    expect(verdictOf({ ...EFFICIENT_SAM_TI_MANIFEST, evidence: { ...permitted, provenance: [] } })).toEqual({
      state: "pending",
      reason: "no permissive evidence for: provenance",
    });
  });
});

describe("licenseLabelOf", () => {
  function withWeights(items: ArtifactManifest["evidence"][string]): ArtifactManifest {
    return { ...EFFICIENT_SAM_TI_MANIFEST, evidence: { ...EFFICIENT_SAM_TI_MANIFEST.evidence, weights_license: items } };
  }

  it("never reads EfficientSAM-Ti's Apache-2.0 code licence as its weights' licence", () => {
    expect(EFFICIENT_SAM_TI_MANIFEST.evidence["weights_license"]).toEqual([expect.objectContaining({ verdict: "unknown" })]);
    expect(EFFICIENT_SAM_TI_ADMISSION.license).toBe("weights: not established; code: Apache-2.0");
  });

  it("names a weights licence only when every item permits it and states one", () => {
    const at = EFFICIENT_SAM_TI_MANIFEST.source.revision;
    expect(licenseLabelOf(withWeights([{ verdict: "permitted", revision: at, license: "MIT" }]))).toBe("weights: MIT; code: Apache-2.0");
    expect(licenseLabelOf(withWeights([]))).toBe("weights: not established; code: Apache-2.0");
    expect(licenseLabelOf(withWeights([{ verdict: "permitted", revision: at }]))).toBe("weights: not established; code: Apache-2.0");
    expect(
      licenseLabelOf(
        withWeights([
          { verdict: "permitted", revision: at, license: "MIT" },
          { verdict: "restricted", revision: at, license: "CC-BY-NC-4.0" },
        ]),
      ),
    ).toBe("weights: not established; code: Apache-2.0");
  });

  it("never names a weights licence read at another revision than the source's", () => {
    const stale = withWeights([{ verdict: "permitted", revision: "f".repeat(40), license: "Apache-2.0" }]);
    expect(licenseLabelOf(stale)).toBe("weights: not established; code: Apache-2.0");
  });
});

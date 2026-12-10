import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import { ICONS } from "./icons";
import { opWords } from "./words";
import type { AugmentOperation } from "../../queries";
import type { AugmentOp } from "../../recipeDraft";

const contract = JSON.parse(readFileSync(resolve(process.cwd(), "../../openapi.json"), "utf8")) as {
  components: { schemas: { AugmentOp: { enum: AugmentOp[] } } };
};
const REGISTERED = contract.components.schemas.AugmentOp.enum;

describe("every registered augmentation op has presentation", () => {
  it("lists the ops", () => {
    expect(REGISTERED.length).toBeGreaterThan(0);
  });

  it.each(REGISTERED)("%s has words and an icon", (op) => {
    const words = opWords(op, undefined);
    expect(words.known).toBe(true);
    expect(words.label).not.toBe(op);
    expect(ICONS[op]).toBeDefined();
  });
});

describe("an op's depth rule", () => {
  const perspective = (depth: AugmentOperation["depth"]): AugmentOperation => ({
    op: "perspective",
    version: 1,
    family: "spatial",
    parameters: [],
    modalities: ["image"],
    geometries: ["polygon"],
    tasks: ["segment"],
    semantics: "preserves",
    loss: "lossy",
    depth,
    drivers: ["pillow"],
    preview: true,
    reads_labels: false,
    reads_donors: false,
  });

  it("says an op drops the depth map from its variants", () => {
    expect(opWords("perspective", perspective("dropped")).body).toContain("without a depth map");
  });

  it("says nothing of a depth map the op carries", () => {
    expect(opWords("perspective", perspective("resampled")).body).not.toContain("depth");
  });
});

import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import { ICONS } from "./fields";
import { opWords } from "./words";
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

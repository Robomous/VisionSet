import { describe, expect, it } from "vitest";

import { maskOf } from "./runs";
import { maskOverlay, parseHexColor } from "./maskOverlay";

describe("maskOverlay", () => {
  it("colours lit pixels at the opacity and leaves the rest transparent", () => {
    const buffer = maskOverlay(maskOf(2, 1, [[0, 1, 1]]), [255, 128, 0], 0.5);
    expect([...buffer]).toEqual([0, 0, 0, 0, 255, 128, 0, 128]);
  });

  it("rewrites only the region into a reused buffer", () => {
    const into = new Uint8ClampedArray(2 * 1 * 4).fill(9);
    maskOverlay(maskOf(2, 1, [[0, 0, 1]]), [1, 2, 3], 1, { into, region: { x: 1, y: 0, width: 1, height: 1 } });
    expect([...into]).toEqual([9, 9, 9, 9, 1, 2, 3, 255]);
    expect(() => maskOverlay(maskOf(2, 1, []), [0, 0, 0], 1, { into: new Uint8ClampedArray(3) })).toThrow(RangeError);
  });

  it("parses a class colour", () => {
    expect(parseHexColor("#ff8000")).toEqual([255, 128, 0]);
    expect(parseHexColor("#0f0")).toEqual([0, 255, 0]);
    expect(parseHexColor("red")).toBeNull();
    expect(parseHexColor(null)).toBeNull();
  });
});

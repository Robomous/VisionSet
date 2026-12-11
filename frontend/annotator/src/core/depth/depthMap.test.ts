import { describe, expect, it } from "vitest";

import {
  DEPTH_LUT_SIZE,
  DEPTH_RAMP,
  NO_MEASUREMENT_RGBA,
  depthAt,
  depthLut,
  depthRange,
  hatchPeriod,
  normaliseDepth,
  onHatch,
  paintDepth,
  validShare,
  type DepthRaster,
} from "./depthMap";

function raster(width: number, height: number, values: number[]): DepthRaster {
  return { width, height, values: new Float32Array(values) };
}

function rgbaAt(out: Uint8ClampedArray, at: number): number[] {
  return [...out.slice(at * 4, at * 4 + 4)];
}

function lutColours(): Set<string> {
  const table = depthLut();
  const seen = new Set<string>();
  for (let at = 0; at < DEPTH_LUT_SIZE; at += 1) seen.add(`${table[at * 3]},${table[at * 3 + 1]},${table[at * 3 + 2]}`);
  return seen;
}

describe("depthLut", () => {
  it("runs from viridis's near end to its far end", () => {
    const table = depthLut();
    expect([...table.slice(0, 3)]).toEqual([...DEPTH_RAMP[0]!]);
    expect([...table.slice((DEPTH_LUT_SIZE - 1) * 3)]).toEqual([...DEPTH_RAMP[DEPTH_RAMP.length - 1]!]);
  });

  it("brightens monotonically, so a nearer pixel is never drawn lighter than a farther one", () => {
    const table = depthLut();
    let previous = -1;
    for (let at = 0; at < DEPTH_LUT_SIZE; at += 1) {
      const luma = 0.2126 * table[at * 3]! + 0.7152 * table[at * 3 + 1]! + 0.0722 * table[at * 3 + 2]!;
      expect(luma).toBeGreaterThanOrEqual(previous - 0.5);
      previous = luma;
    }
  });

  it("never holds the no-measurement grey", () => {
    const [r, g, b] = NO_MEASUREMENT_RGBA;
    expect(lutColours().has(`${r},${g},${b}`)).toBe(false);
  });
});

describe("depthRange", () => {
  it("is the descriptor's min and max", () => {
    expect(depthRange(0.5, 12)).toEqual({ low: 0.5, high: 12 });
  });

  it("is null when no pixel is valid or the bounds cannot make a ramp", () => {
    expect(depthRange(null, null)).toBeNull();
    expect(depthRange(2, null)).toBeNull();
    expect(depthRange(Number.NaN, 3)).toBeNull();
    expect(depthRange(1, Number.POSITIVE_INFINITY)).toBeNull();
    expect(depthRange(5, 1)).toBeNull();
  });
});

describe("normaliseDepth", () => {
  const range = { low: 2, high: 10 };

  it("places a value linearly between the ends", () => {
    expect(normaliseDepth(2, range)).toBe(0);
    expect(normaliseDepth(6, range)).toBe(0.5);
    expect(normaliseDepth(10, range)).toBe(1);
  });

  it("clamps a value past either end", () => {
    expect(normaliseDepth(1, range)).toBe(0);
    expect(normaliseDepth(11, range)).toBe(1);
  });

  it("is null for no measurement, never a place on the ramp", () => {
    expect(normaliseDepth(Number.NaN, range)).toBeNull();
    expect(normaliseDepth(Number.POSITIVE_INFINITY, range)).toBeNull();
    expect(normaliseDepth(Number.NEGATIVE_INFINITY, range)).toBeNull();
  });

  it("puts every value of a one-value map in the middle", () => {
    expect(normaliseDepth(3, { low: 3, high: 3 })).toBe(0.5);
  });
});

describe("depthAt", () => {
  const map = raster(3, 2, [1, 2, Number.NaN, 4, 5, 6]);

  it("reads the pixel that contains the point, at any sub-pixel position", () => {
    expect(depthAt(map, 1.99, 0.01)).toEqual({ kind: "depth", x: 1, y: 0, metres: 2 });
    expect(depthAt(map, 0, 1.5)).toEqual({ kind: "depth", x: 0, y: 1, metres: 4 });
    expect(depthAt(map, 2.5, 1.5)).toEqual({ kind: "depth", x: 2, y: 1, metres: 6 });
  });

  it("says no measurement for an invalid pixel", () => {
    expect(depthAt(map, 2.2, 0.7)).toEqual({ kind: "invalid", x: 2, y: 0 });
  });

  it("is outside past every edge", () => {
    expect(depthAt(map, -0.01, 0)).toEqual({ kind: "outside" });
    expect(depthAt(map, 0, -0.5)).toEqual({ kind: "outside" });
    expect(depthAt(map, 3, 0)).toEqual({ kind: "outside" });
    expect(depthAt(map, 0, 2)).toEqual({ kind: "outside" });
    expect(depthAt(map, Number.NaN, 0)).toEqual({ kind: "outside" });
  });
});

describe("paintDepth", () => {
  it("draws valid pixels opaque on the ramp, its ends at the range's ends", () => {
    const map = raster(3, 1, [2, 6, 10]);
    const out = new Uint8ClampedArray(12);
    paintDepth(map, { low: 2, high: 10 }, out);
    expect(rgbaAt(out, 0)).toEqual([...DEPTH_RAMP[0]!, 255]);
    expect(rgbaAt(out, 2)).toEqual([...DEPTH_RAMP[DEPTH_RAMP.length - 1]!, 255]);
    const middle = depthLut().slice(128 * 3, 128 * 3 + 3);
    expect(rgbaAt(out, 1)).toEqual([...middle, 255]);
  });

  it("never draws an invalid pixel in a ramp colour: hatch grey on a line, clear between", () => {
    const width = 12;
    const values = Array.from({ length: width * width }, () => Number.NaN);
    const map = raster(width, width, values);
    const out = new Uint8ClampedArray(width * width * 4);
    paintDepth(map, { low: 1, high: 2 }, out);
    const ramp = lutColours();
    const period = hatchPeriod(width, width);
    let hatched = 0;
    let clear = 0;
    for (let y = 0; y < width; y += 1) {
      for (let x = 0; x < width; x += 1) {
        const [r, g, b, a] = rgbaAt(out, y * width + x);
        expect(ramp.has(`${r},${g},${b}`) && a === 255).toBe(false);
        if (onHatch(x, y, period)) {
          expect([r, g, b, a]).toEqual([...NO_MEASUREMENT_RGBA]);
          hatched += 1;
        } else {
          expect(a).toBe(0);
          clear += 1;
        }
      }
    }
    expect(hatched).toBeGreaterThan(0);
    expect(clear).toBeGreaterThan(0);
  });

  it("draws a map with no range as all invalid, never NaN-driven colour", () => {
    const map = raster(2, 1, [Number.NaN, Number.NaN]);
    const out = new Uint8ClampedArray(8).fill(77);
    paintDepth(map, null, out);
    for (const at of [0, 1]) {
      const [, , , a] = rgbaAt(out, at);
      expect(a === 0 || a === NO_MEASUREMENT_RGBA[3]).toBe(true);
    }
    expect([...out].includes(77)).toBe(false);
  });

  it("mixes valid and invalid pixels without bleeding one into the other", () => {
    const map = raster(2, 1, [Number.NaN, 4]);
    const out = new Uint8ClampedArray(8);
    paintDepth(map, { low: 4, high: 4 }, out);
    expect(rgbaAt(out, 1)[3]).toBe(255);
    expect(rgbaAt(out, 0)[3]).not.toBe(255);
  });
});

describe("validShare", () => {
  it("is the valid count over the grid", () => {
    expect(validShare(30, 10, 4)).toBe(0.75);
    expect(validShare(0, 10, 4)).toBe(0);
    expect(validShare(40, 10, 4)).toBe(1);
  });

  it("is 0 for an empty grid rather than NaN", () => {
    expect(validShare(0, 0, 0)).toBe(0);
  });
});

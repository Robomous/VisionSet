import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { mulberry32 } from "../_random";
import type { BinaryMask } from "./binaryMask";
import {
  MAX_MASK_COUNTS_LENGTH,
  MAX_MASK_PIXELS,
  MAX_MASK_SIDE,
  MaskEncodingError,
  decodeMask,
  decodeMaskCounts,
  emptyMaskGeometry,
  encodeMask,
  encodeMaskRuns,
  isMaskEmpty,
} from "./rle";

interface Vectors {
  readonly limits: { max_side: number; max_pixels: number; max_counts_length: number };
  readonly masks: readonly { name: string; height: number; width: number; rows: string[]; runs: number[]; counts: string }[];
  readonly non_canonical: readonly { counts: string; height: number; width: number; runs: number[]; canonical: string }[];
  readonly refused: readonly { name: string; counts: string; height: number; width: number }[];
}

const vectors = JSON.parse(
  readFileSync(new URL("../../../../../tests/fixtures/wire_rle.json", import.meta.url), "utf8"),
) as Vectors;

function rasterOf(rows: readonly string[]): BinaryMask {
  const height = rows.length;
  const width = rows[0]!.length;
  const mask = new Uint8Array(width * height);
  rows.forEach((row, y) => [...row].forEach((c, x) => (mask[y * width + x] = c === "1" ? 1 : 0)));
  return { width, height, mask };
}

describe("the codec against the kernel's vectors", () => {
  it("shares the kernel's limits", () => {
    expect(vectors.limits).toEqual({
      max_side: MAX_MASK_SIDE,
      max_pixels: MAX_MASK_PIXELS,
      max_counts_length: MAX_MASK_COUNTS_LENGTH,
    });
  });

  it.each(vectors.masks.map((v) => [v.name, v] as const))("%s encodes and decodes byte for byte", (_, v) => {
    const raster = rasterOf(v.rows);
    expect(encodeMask(raster)).toEqual({ type: "mask", size: [v.height, v.width], counts: v.counts });
    expect(decodeMaskCounts(v.counts, v.height, v.width)).toEqual(v.runs);
    expect(decodeMask({ size: [v.height, v.width], counts: v.counts })).toEqual(raster);
  });

  it("canonicalises zero-length runs the way the kernel does", () => {
    for (const v of vectors.non_canonical) {
      const runs = decodeMaskCounts(v.counts, v.height, v.width);
      expect(runs).toEqual(v.runs);
      expect(encodeMaskRuns(runs)).toBe(v.canonical);
    }
  });

  it.each(vectors.refused.map((v) => [v.name, v] as const))("refuses %s with a typed error", (_, v) => {
    expect(() => decodeMaskCounts(v.counts, v.height, v.width)).toThrow(MaskEncodingError);
  });
});

describe("the codec on its own", () => {
  it("round-trips random rasters, and equal masks give equal counts", () => {
    const random = mulberry32(1505);
    for (let trial = 0; trial < 200; trial += 1) {
      const width = 1 + Math.floor(random() * 40);
      const height = 1 + Math.floor(random() * 40);
      const density = random();
      const mask = new Uint8Array(width * height).map(() => (random() < density ? 1 : 0));
      const geometry = encodeMask({ width, height, mask });
      const decoded = decodeMask(geometry);
      expect(decoded.mask).toEqual(mask);
      expect(encodeMask(decoded).counts).toBe(geometry.counts);
    }
  });

  it("refuses what is not a size or not a string, typed", () => {
    expect(() => decodeMaskCounts("<", Number.NaN, 4)).toThrow(MaskEncodingError);
    expect(() => decodeMaskCounts("<", 2.5, 4)).toThrow(MaskEncodingError);
    expect(() => decodeMaskCounts(42, 3, 4)).toThrow(MaskEncodingError);
    expect(() => decodeMaskCounts("0".repeat(MAX_MASK_COUNTS_LENGTH + 1), 3, 4)).toThrow(MaskEncodingError);
    expect(() => encodeMask({ width: 2, height: 2, mask: new Uint8Array(3) })).toThrow(MaskEncodingError);
  });

  it("names an empty mask of a size, and tells it from a lit one", () => {
    const empty = emptyMaskGeometry(480, 640);
    expect(empty.size).toEqual([480, 640]);
    expect(isMaskEmpty(empty)).toBe(true);
    const lit = new Uint8Array(4);
    lit[3] = 1;
    expect(isMaskEmpty(encodeMask({ width: 2, height: 2, mask: lit }))).toBe(false);
  });
});

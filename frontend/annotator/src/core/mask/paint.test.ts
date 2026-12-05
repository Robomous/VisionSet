import { describe, expect, it } from "vitest";

import type { BinaryMask } from "./binaryMask";
import {
  MAX_BRUSH_DIAMETER,
  MaskEditError,
  brushDiameter,
  paintDisc,
  paintMask,
  paintPolygon,
  paintRect,
  paintSegment,
} from "./paint";
import { components } from "./components";

function blank(width: number, height: number): BinaryMask {
  return { width, height, mask: new Uint8Array(width * height) };
}

function lit(mask: BinaryMask): number {
  return mask.mask.reduce((sum, v) => sum + v, 0);
}

function at(mask: BinaryMask, x: number, y: number): number {
  return mask.mask[y * mask.width + x]!;
}

describe("the round brush", () => {
  it("covers the pixels whose centres are inside the disc, and reports what changed", () => {
    const mask = blank(10, 10);
    expect(paintDisc(mask, [5, 5], 4, "add")).toEqual({ x: 3, y: 3, width: 4, height: 4 });
    expect(lit(mask)).toBe(12);
    expect(at(mask, 3, 3)).toBe(0);
    expect(at(mask, 4, 3)).toBe(1);
  });

  it("marks the pixel under the pointer even at the smallest size", () => {
    const mask = blank(4, 4);
    expect(paintDisc(mask, [2, 2], 0.1, "add")).toEqual({ x: 2, y: 2, width: 1, height: 1 });
    expect(lit(mask)).toBe(1);
  });

  it("clips at the image edges instead of wrapping or overflowing", () => {
    const mask = blank(6, 4);
    paintDisc(mask, [0, 0], 4, "add");
    paintDisc(mask, [6, 4], 4, "add");
    expect(at(mask, 0, 0)).toBe(1);
    expect(at(mask, 5, 3)).toBe(1);
    expect(at(mask, 0, 3)).toBe(0);
    expect(at(mask, 5, 0)).toBe(0);
    expect(paintDisc(blank(6, 4), [-50, -50], 4, "add")).toBeNull();
  });

  it("leaves no gap along a fast diagonal stroke", () => {
    const mask = blank(200, 120);
    paintSegment(mask, [3, 3], [190, 110], 1, "add");
    expect(components(mask)).toHaveLength(1);
    expect(at(mask, 3, 3)).toBe(1);
    expect(at(mask, 190, 110)).toBe(1);
  });

  it("erases only what it covers and reports null when nothing changed", () => {
    const mask = blank(10, 10);
    paintRect(mask, { x: 0, y: 0, width: 10, height: 10 }, "add");
    paintSegment(mask, [0, 5], [10, 5], 2, "erase");
    expect(lit(mask)).toBe(80);
    expect(paintSegment(mask, [0, 5], [10, 5], 2, "erase")).toBeNull();
  });

  it("ignores non-finite input and clamps the diameter", () => {
    const mask = blank(8, 8);
    expect(paintDisc(mask, [Number.NaN, 2], 3, "add")).toBeNull();
    expect(paintSegment(mask, [1, 1], [Infinity, 2], 3, "add")).toBeNull();
    expect(paintDisc(mask, [2, 2], Number.NaN, "add")).toBeNull();
    expect(lit(mask)).toBe(0);
    expect(brushDiameter(1e9)).toBe(MAX_BRUSH_DIAMETER);
    expect(brushDiameter(-3)).toBe(1);
  });
});

describe("regions", () => {
  it("fills a polygon by pixel centres, even-odd", () => {
    const mask = blank(10, 10);
    paintPolygon(mask, [[0, 0], [4, 0], [4, 4], [0, 4]], "add");
    expect(lit(mask)).toBe(16);
    expect(paintPolygon(mask, [[0, 0], [4, 0]], "add")).toBeNull();
  });

  it("adds and subtracts another mask of the same size, and refuses another size", () => {
    const target = blank(4, 4);
    const region = blank(4, 4);
    region.mask[5] = 1;
    region.mask[6] = 1;
    expect(paintMask(target, region, "add")).toEqual({ x: 1, y: 1, width: 2, height: 1 });
    expect(paintMask(target, region, "erase")).toEqual({ x: 1, y: 1, width: 2, height: 1 });
    expect(lit(target)).toBe(0);
    expect(() => paintMask(target, blank(3, 4), "add")).toThrow(MaskEditError);
  });
});

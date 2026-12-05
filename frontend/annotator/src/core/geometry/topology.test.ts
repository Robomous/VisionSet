import { describe, expect, it } from "vitest";

import type { Point, PolygonGeometry } from "../types";
import {
  isSimplePolygon,
  mergedPolygons,
  polygonArea,
  segmentsIntersect,
  simplifiedPolygon,
  splitPolygon,
} from "./topology";

function polygon(...points: Point[]): PolygonGeometry {
  return { type: "polygon", points };
}

const SQUARE = polygon([0, 0], [10, 0], [10, 10], [0, 10]);
const BOWTIE = polygon([0, 0], [10, 10], [10, 0], [0, 10]);

function seeded(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state * 1664525 + 1013904223) >>> 0;
    return state / 2 ** 32;
  };
}

/** A star-shaped ring around a centre: simple by construction. */
function star(random: () => number, count: number): PolygonGeometry {
  const points: Point[] = [];
  for (let at = 0; at < count; at += 1) {
    const angle = (at / count) * 2 * Math.PI;
    const radius = 20 + random() * 30;
    points.push([100 + radius * Math.cos(angle), 100 + radius * Math.sin(angle)]);
  }
  return { type: "polygon", points };
}

describe("simplicity", () => {
  it("accepts a square and refuses a bowtie, a spike and a duplicate vertex", () => {
    expect(isSimplePolygon(SQUARE.points)).toBe(true);
    expect(isSimplePolygon(BOWTIE.points)).toBe(false);
    expect(isSimplePolygon([[0, 0], [10, 0], [5, 0], [5, 5]])).toBe(false);
    expect(isSimplePolygon([[0, 0], [10, 0], [10, 0], [0, 10]])).toBe(false);
    expect(isSimplePolygon([[0, 0], [5, 0], [10, 0]])).toBe(false);
    expect(isSimplePolygon([[0, 0], [NaN, 0], [10, 10]])).toBe(false);
  });

  it("refuses a ring that touches itself at a vertex", () => {
    expect(isSimplePolygon([[0, 0], [10, 0], [5, 5], [10, 10], [0, 10], [5, 5]])).toBe(false);
  });

  it("counts a touching endpoint as an intersection", () => {
    expect(segmentsIntersect([0, 0], [10, 0], [10, 0], [10, 10])).toBe(true);
    expect(segmentsIntersect([0, 0], [10, 0], [11, 0], [20, 0])).toBe(false);
  });
});

describe("simplify", () => {
  const noisy = polygon([0, 0], [5, 0.2], [10, 0], [10.1, 5], [10, 10], [5, 9.9], [0, 10], [0.2, 5]);

  it("reduces within the tolerance and reports both counts", () => {
    const result = simplifiedPolygon(noisy, 1);
    expect(result).toEqual({
      ok: true,
      value: { geometry: polygon([0, 0], [10, 0], [10, 10], [0, 10]), before: 8, after: 4 },
    });
  });

  it("refuses a result under three vertices, a no-op, a bad tolerance and a self-crossing input", () => {
    expect(simplifiedPolygon(polygon([0, 0], [10, 0.1], [20, 0], [10, 0.5]), 5)).toEqual({ ok: false, reason: "too-few-vertices" });
    expect(simplifiedPolygon(SQUARE, 1)).toEqual({ ok: false, reason: "unchanged" });
    expect(simplifiedPolygon(noisy, 0)).toEqual({ ok: false, reason: "invalid-tolerance" });
    expect(simplifiedPolygon(noisy, NaN)).toEqual({ ok: false, reason: "invalid-tolerance" });
    expect(simplifiedPolygon(BOWTIE, 1)).toEqual({ ok: false, reason: "self-intersecting" });
  });

  it("never answers a self-crossing ring", () => {
    const random = seeded(5);
    for (let run = 0; run < 200; run += 1) {
      const result = simplifiedPolygon(star(random, 12 + (run % 20)), 1 + random() * 15);
      if (result.ok) {
        expect(isSimplePolygon(result.value.geometry.points)).toBe(true);
        expect(result.value.after).toBeLessThan(result.value.before);
      }
    }
  });
});

describe("split", () => {
  it("cuts a square along a diagonal into two triangles whose areas sum to the square's", () => {
    const result = splitPolygon(SQUARE, 2, 0);
    expect(result).toEqual({
      ok: true,
      value: [polygon([0, 0], [10, 0], [10, 10]), polygon([10, 10], [0, 10], [0, 0])],
    });
  });

  it("conserves area for every legal chord of random star polygons", () => {
    const random = seeded(3);
    for (let run = 0; run < 60; run += 1) {
      const shape = star(random, 5 + (run % 8));
      const n = shape.points.length;
      for (let i = 0; i < n; i += 1) {
        for (let j = i + 2; j < n; j += 1) {
          const result = splitPolygon(shape, i, j);
          if (!result.ok) {
            expect(["adjacent-vertices", "chord-outside"]).toContain(result.reason);
            continue;
          }
          const [one, other] = result.value;
          expect(isSimplePolygon(one.points) && isSimplePolygon(other.points)).toBe(true);
          expect(polygonArea(one.points) + polygonArea(other.points)).toBeCloseTo(polygonArea(shape.points), 6);
          expect(one.points.length + other.points.length).toBe(n + 2);
        }
      }
    }
  });

  it("refuses adjacent or invalid vertices and a self-crossing input", () => {
    expect(splitPolygon(SQUARE, 0, 1)).toEqual({ ok: false, reason: "adjacent-vertices" });
    expect(splitPolygon(SQUARE, 0, 3)).toEqual({ ok: false, reason: "adjacent-vertices" });
    expect(splitPolygon(SQUARE, 0, 0)).toEqual({ ok: false, reason: "invalid-vertex" });
    expect(splitPolygon(SQUARE, 0, 4)).toEqual({ ok: false, reason: "invalid-vertex" });
    expect(splitPolygon(SQUARE, 0.5, 2)).toEqual({ ok: false, reason: "invalid-vertex" });
    expect(splitPolygon(polygon([0, 0], [10, 10], [10, 0], [0, 10], [-5, 5]), 0, 2)).toEqual({ ok: false, reason: "self-intersecting" });
  });

  it("refuses a chord that leaves the polygon or runs along its boundary", () => {
    const notch = polygon([0, 0], [10, 0], [10, 10], [5, 2], [0, 10]);
    expect(splitPolygon(notch, 2, 4)).toEqual({ ok: false, reason: "chord-outside" });
    const crossing = polygon([0, 0], [20, 0], [20, 20], [10, 5], [0, 20]);
    expect(splitPolygon(crossing, 0, 2)).toEqual({ ok: false, reason: "chord-outside" });
    const collinear = polygon([0, 0], [5, 0], [10, 0], [10, 10], [0, 10]);
    expect(splitPolygon(collinear, 0, 2)).toEqual({ ok: false, reason: "chord-outside" });
  });
});

describe("merge", () => {
  const right = polygon([10, 0], [20, 0], [20, 10], [10, 10]);

  it("joins two squares sharing an edge, conserving area", () => {
    const result = mergedPolygons(SQUARE, right);
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(polygonArea(result.value.points)).toBe(200);
    expect(isSimplePolygon(result.value.points)).toBe(true);
    expect(result.value.points).toHaveLength(6);
  });

  it("joins across opposite ring directions and a partly shared edge", () => {
    const reversed = polygon(...[...right.points].reverse());
    expect(mergedPolygons(SQUARE, reversed).ok).toBe(true);
    const half = polygon([10, 2], [16, 2], [16, 8], [10, 8]);
    const result = mergedPolygons(SQUARE, half);
    expect(result.ok && polygonArea(result.value.points)).toBe(136);
  });

  it("joins within the tolerance and not beyond it", () => {
    const near = polygon([10.3, 0], [20, 0], [20, 10], [10.3, 10]);
    expect(mergedPolygons(SQUARE, near, 0.5).ok).toBe(true);
    expect(mergedPolygons(SQUARE, near, 0.1)).toEqual({ ok: false, reason: "disjoint" });
  });

  it("refuses disjoint, overlapping and hole-enclosing pairs", () => {
    expect(mergedPolygons(SQUARE, polygon([30, 0], [40, 0], [40, 10]))).toEqual({ ok: false, reason: "disjoint" });
    expect(mergedPolygons(SQUARE, polygon([10, 10], [20, 10], [20, 20], [10, 20]))).toEqual({ ok: false, reason: "disjoint" });
    expect(mergedPolygons(SQUARE, polygon([5, 5], [15, 5], [15, 15], [5, 15]))).toEqual({ ok: false, reason: "overlapping" });
    expect(mergedPolygons(SQUARE, polygon([2, 2], [4, 2], [4, 4]))).toEqual({ ok: false, reason: "overlapping" });
    expect(mergedPolygons(SQUARE, SQUARE)).toEqual({ ok: false, reason: "overlapping" });
    const shared = polygon([10, 0], [20, 0], [20, 10], [10, 10], [10, 5], [5, 5]);
    expect(mergedPolygons(SQUARE, shared)).toEqual({ ok: false, reason: "overlapping" });
    const u = polygon([0, 0], [30, 0], [30, 30], [20, 30], [20, 10], [10, 10], [10, 30], [0, 30]);
    const lid = polygon([0, 30], [30, 30], [30, 40], [0, 40]);
    expect(mergedPolygons(u, lid)).toEqual({ ok: false, reason: "would-have-hole" });
    const pinch = polygon([10, 0], [20, 0], [20, 20], [-10, 20], [-10, 10], [0, 10], [5, 15], [10, 10]);
    expect(mergedPolygons(SQUARE, pinch)).toEqual({ ok: false, reason: "would-have-hole" });
  });

  it("joins a polygon that shares three sides of the other as one run", () => {
    const cup = polygon([0, 10], [10, 10], [10, 0], [30, 0], [30, 30], [-20, 30], [-20, 0], [0, 0]);
    const result = mergedPolygons(SQUARE, cup);
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(polygonArea(result.value.points)).toBe(1500);
      expect(isSimplePolygon(result.value.points)).toBe(true);
    }
  });

  it("refuses a self-crossing input and a bad tolerance", () => {
    expect(mergedPolygons(BOWTIE, right)).toEqual({ ok: false, reason: "self-intersecting" });
    expect(mergedPolygons(SQUARE, right, NaN)).toEqual({ ok: false, reason: "invalid-tolerance" });
  });

  it("is the inverse of a split", () => {
    const random = seeded(9);
    for (let run = 0; run < 40; run += 1) {
      const shape = star(random, 6 + (run % 6));
      const split = splitPolygon(shape, 0, 3);
      if (!split.ok) continue;
      const merged = mergedPolygons(split.value[0], split.value[1], 0);
      expect(merged.ok).toBe(true);
      if (merged.ok) expect(polygonArea(merged.value.points)).toBeCloseTo(polygonArea(shape.points), 6);
    }
  });
});

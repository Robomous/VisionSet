import { describe, expect, it } from "vitest";

import type { ObbGeometry, PolygonGeometry } from "../types";
import { canonicalObb } from "./obb";
import {
  bboxFromFields,
  obbFields,
  obbFromFields,
  rigidDelta,
  rotatedByStep,
  snapPointToShapes,
  steppedRingVertex,
  translatedBy,
} from "./precision";

const BOUNDS = { width: 640, height: 480 };
const DEG = Math.PI / 180;

function obb(angleDegrees: number, width = 80, height = 40): ObbGeometry {
  return canonicalObb({ type: "obb", cx: 200, cy: 200, width, height, angle: angleDegrees * DEG });
}

function seeded(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state * 1664525 + 1013904223) >>> 0;
    return state / 2 ** 32;
  };
}

describe("typed box values", () => {
  it("accepts a box inside the frame and refuses one outside, never clamping", () => {
    expect(bboxFromFields({ x: 10, y: 20, width: 30, height: 40 }, BOUNDS)).toEqual({
      ok: true,
      value: { type: "bbox", x: 10, y: 20, width: 30, height: 40 },
    });
    expect(bboxFromFields({ x: 620, y: 0, width: 30, height: 40 }, BOUNDS)).toEqual({ ok: false, reason: "out-of-frame" });
    expect(bboxFromFields({ x: -1, y: 0, width: 30, height: 40 }, BOUNDS)).toEqual({ ok: false, reason: "out-of-frame" });
  });

  it("refuses non-finite values and sides under the minimum", () => {
    for (const bad of [NaN, Infinity, -Infinity]) {
      expect(bboxFromFields({ x: bad, y: 0, width: 30, height: 40 }, BOUNDS)).toEqual({ ok: false, reason: "non-finite" });
      expect(bboxFromFields({ x: 0, y: 0, width: bad, height: 40 }, BOUNDS)).toEqual({ ok: false, reason: "non-finite" });
    }
    expect(bboxFromFields({ x: 0, y: 0, width: 2.9, height: 40 }, BOUNDS)).toEqual({ ok: false, reason: "too-small" });
    expect(bboxFromFields({ x: 0, y: 0, width: 30, height: 0 }, BOUNDS)).toEqual({ ok: false, reason: "too-small" });
    expect(bboxFromFields({ x: 0, y: 0, width: 30, height: -10 }, BOUNDS)).toEqual({ ok: false, reason: "too-small" });
  });

  it("never writes -0", () => {
    const result = bboxFromFields({ x: -0, y: -0, width: 30, height: 40 }, BOUNDS);
    expect(result.ok && Object.is(result.value.x, 0) && Object.is(result.value.y, 0)).toBe(true);
  });
});

describe("typed rotated-box values", () => {
  it("round-trips the canonical angle through degrees", () => {
    const random = seeded(7);
    for (let run = 0; run < 300; run += 1) {
      const start = canonicalObb({
        type: "obb",
        cx: random() * 640,
        cy: random() * 480,
        width: 3 + random() * 200,
        height: 3 + random() * 200,
        angle: (random() - 0.5) * 20,
      });
      const back = obbFromFields(obbFields(start), BOUNDS);
      expect(back.ok).toBe(true);
      if (!back.ok) continue;
      expect(back.value.width).toBe(start.width);
      expect(back.value.height).toBe(start.height);
      expect(back.value.angle).toBeCloseTo(start.angle, 12);
      expect(canonicalObb(back.value)).toEqual(back.value);
    }
  });

  it("re-canonicalises a typed height above the width and stays a rotated box", () => {
    const result = obbFromFields({ cx: 100, cy: 100, width: 20, height: 60, angleDegrees: 0 }, BOUNDS);
    expect(result).toEqual({ ok: true, value: { type: "obb", cx: 100, cy: 100, width: 60, height: 20, angle: -Math.PI / 2 } });
  });

  it("refuses non-finite values, sides under the minimum, and a centre off the asset", () => {
    expect(obbFromFields({ cx: 1, cy: 1, width: 20, height: 10, angleDegrees: NaN }, BOUNDS)).toEqual({ ok: false, reason: "non-finite" });
    expect(obbFromFields({ cx: 1, cy: 1, width: 20, height: 2, angleDegrees: 0 }, BOUNDS)).toEqual({ ok: false, reason: "too-small" });
    expect(obbFromFields({ cx: 641, cy: 1, width: 20, height: 10, angleDegrees: 0 }, BOUNDS)).toEqual({ ok: false, reason: "out-of-frame" });
  });

  it("never writes a -0 angle", () => {
    const result = obbFromFields({ cx: 1, cy: 1, width: 20, height: 10, angleDegrees: -0 }, BOUNDS);
    expect(result.ok && Object.is(result.value.angle, 0)).toBe(true);
  });
});

describe("stepped rotation", () => {
  it("moves a whole step from a multiple and snaps to the next multiple from between two", () => {
    const step = (from: number, direction: -1 | 1, by: number) => {
      const result = rotatedByStep(obb(from), direction, by);
      if (!result.ok) throw new Error(result.reason);
      return Math.round((result.value.angle / DEG) * 1e6) / 1e6;
    };
    expect(step(0, 1, 1)).toBe(1);
    expect(step(15, 1, 15)).toBe(30);
    expect(step(15, -1, 15)).toBe(0);
    expect(step(7, 1, 15)).toBe(15);
    expect(step(7, -1, 15)).toBe(0);
    expect(step(89, 1, 1)).toBe(-90);
    expect(step(-90, -1, 1)).toBe(89);
    expect(step(0, 1, 90)).toBe(-90);
  });

  it("keeps the centre and the sides", () => {
    const start = obb(10);
    const result = rotatedByStep(start, 1, 15);
    expect(result.ok && [result.value.cx, result.value.cy, result.value.width, result.value.height]).toEqual([200, 200, 80, 40]);
  });

  it("answers unchanged for a quarter turn of a square, and refuses a bad step", () => {
    expect(rotatedByStep(obb(0, 40, 40), 1, 90)).toEqual({ ok: false, reason: "unchanged" });
    for (const bad of [0, -1, NaN, Infinity, 181]) {
      expect(rotatedByStep(obb(0), 1, bad)).toEqual({ ok: false, reason: "invalid-step" });
    }
  });

  it("always lands on a canonical multiple of the step", () => {
    const random = seeded(11);
    for (let run = 0; run < 300; run += 1) {
      const step = [1, 15, 90][run % 3];
      const start = obb((random() - 0.5) * 360);
      const result = rotatedByStep(start, random() < 0.5 ? -1 : 1, step);
      if (!result.ok) continue;
      expect(canonicalObb(result.value)).toEqual(result.value);
      const ratio = result.value.angle / DEG / step;
      expect(Math.abs(ratio - Math.round(ratio))).toBeLessThan(1e-6);
    }
  });
});

describe("rigid translation", () => {
  const square: PolygonGeometry = { type: "polygon", points: [[600, 10], [630, 10], [630, 40], [600, 40]] };

  it("cuts the delta so the whole group stays in frame, the same delta for every shape", () => {
    const box = { type: "bbox", x: 10, y: 10, width: 20, height: 20 } as const;
    expect(rigidDelta([box, square], 50, 5, BOUNDS)).toEqual([10, 5]);
    expect(rigidDelta([box, square], -50, -50, BOUNDS)).toEqual([-10, -10]);
  });

  it("keeps a rotated box's centre on the asset and lets its corners leave", () => {
    expect(rigidDelta([obb(30)], 1000, 0, BOUNDS)).toEqual([440, 0]);
  });

  it("never pushes a shape already past the edge further out", () => {
    const past = { type: "bbox", x: -5, y: 0, width: 20, height: 20 } as const;
    expect(rigidDelta([past], -3, 0, BOUNDS)).toEqual([0, 0]);
    expect(rigidDelta([past], 2, 0, BOUNDS)).toEqual([2, 0]);
  });

  it("refuses a non-finite delta", () => {
    expect(rigidDelta([square], NaN, 0, BOUNDS)).toBeNull();
  });

  it("moves geometry only and keeps a lane's visibility", () => {
    const lane = { type: "polyline", points: [[0, 0], [5, 5]], visibility: [2, 1] } as const;
    expect(translatedBy(lane, 1, 2)).toEqual({ type: "polyline", points: [[1, 2], [6, 7]], visibility: [2, 1] });
    expect(translatedBy(obb(0), 3, 4)).toMatchObject({ cx: 203, cy: 204, width: 80, height: 40 });
  });
});

describe("ring vertex navigation", () => {
  it("wraps in both directions", () => {
    expect(steppedRingVertex(0, 4, -1)).toBe(3);
    expect(steppedRingVertex(3, 4, 1)).toBe(0);
    expect(steppedRingVertex(1, 4, 1)).toBe(2);
  });
});

describe("snapping", () => {
  const shapes = [
    { type: "bbox", x: 100, y: 100, width: 50, height: 50 } as const,
    { type: "polygon", points: [[300, 300], [400, 300], [350, 380]] } as PolygonGeometry,
  ];

  it("prefers a vertex within tolerance over a nearer edge", () => {
    expect(snapPointToShapes([103, 101], shapes, 5)).toEqual({ point: [100, 100], target: "vertex" });
  });

  it("falls back to the nearest edge, then to nothing", () => {
    expect(snapPointToShapes([120, 98], shapes, 5)).toEqual({ point: [120, 100], target: "edge" });
    expect(snapPointToShapes([220, 220], shapes, 5)).toEqual({ point: [220, 220], target: null });
  });

  it("does nothing for a non-positive tolerance or a non-finite point", () => {
    expect(snapPointToShapes([101, 100], shapes, 0).target).toBeNull();
    expect(snapPointToShapes([NaN, 100], shapes, 5).target).toBeNull();
  });
});

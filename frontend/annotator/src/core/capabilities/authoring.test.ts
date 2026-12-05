import { describe, expect, it } from "vitest";

import { documentCommand } from "../state/commands";
import { CommandLog } from "../state/commandLog";
import { VERTEX_VISIBILITY, type KeypointsGeometry, type MaskGeometry } from "../types";
import {
  keypointsAuthoring,
  keypointsMatchSpec,
  maskAuthoring,
  moveKeypoint,
  nearestKeypoint,
} from "./authoring";

const FRAME = { width: 640, height: 480 };

const POSE: KeypointsGeometry = {
  type: "keypoints",
  points: [
    [10.5, 20.25],
    [100, 100],
    [300, 40],
  ],
  visibility: [VERTEX_VISIBILITY.VISIBLE, VERTEX_VISIBILITY.UNLABELED, VERTEX_VISIBILITY.OCCLUDED],
};

describe("nearestKeypoint", () => {
  it("returns the index of the nearest placed point within tolerance", () => {
    expect(nearestKeypoint(POSE, [12, 21], 5)).toBe(0);
    expect(nearestKeypoint(POSE, [298, 42], 5)).toBe(2);
    expect(nearestKeypoint(POSE, [200, 200], 5)).toBeNull();
  });

  it("never hits an UNLABELED slot, even right on top of it", () => {
    expect(nearestKeypoint(POSE, [100, 100], 50)).toBeNull();
  });

  it("treats absent visibility as placed", () => {
    expect(nearestKeypoint({ ...POSE, visibility: undefined }, [100, 100], 1)).toBe(1);
  });
});

describe("moveKeypoint", () => {
  it("moves one point in native pixels, with no scaling or rounding", () => {
    const moved = moveKeypoint(POSE, 0, [33.125, 44.0625], FRAME);
    expect(moved.points[0]).toEqual([33.125, 44.0625]);
  });

  it("keeps count, order, visibility and every other point by reference", () => {
    const moved = moveKeypoint(POSE, 2, [1, 2], FRAME);
    expect(moved.points).toHaveLength(3);
    expect(moved.points[0]).toBe(POSE.points[0]);
    expect(moved.points[1]).toBe(POSE.points[1]);
    expect(moved.visibility).toBe(POSE.visibility);
  });

  it("clamps into the frame like every other edit", () => {
    expect(moveKeypoint(POSE, 0, [-5, 9999], FRAME).points[0]).toEqual([0, 480]);
    expect(moveKeypoint(POSE, 0, [700, 10], FRAME).points[0]).toEqual([640, 10]);
  });

  it("returns the same object for an index out of range", () => {
    for (const index of [-1, 3, 1.5, Number.NaN]) {
      expect(moveKeypoint(POSE, index, [1, 1], FRAME)).toBe(POSE);
    }
  });

  it("is undoable through a pure document command", () => {
    const log = new CommandLog(POSE);
    log.execute(documentCommand("move point", (g) => moveKeypoint(g, 1, [7, 8], FRAME)));
    expect(log.document.points[1]).toEqual([7, 8]);
    log.execute(documentCommand("miss", (g) => moveKeypoint(g, 9, [7, 8], FRAME)));
    expect(log.undoDepth).toBe(1);
    log.undo();
    expect(log.document).toBe(POSE);
  });
});

describe("keypointsMatchSpec", () => {
  const spec = { names: ["a", "b", "c"], skeleton: [] };
  it("compares the point count with the declared names", () => {
    expect(keypointsMatchSpec(POSE, spec)).toBe(true);
    expect(keypointsMatchSpec(POSE, { ...spec, names: ["a"] })).toBe(false);
  });
});

describe("keypointsAuthoring", () => {
  it("bounds the placed points only", () => {
    expect(keypointsAuthoring.bounds(POSE)).toEqual({ x: 10.5, y: 20.25, width: 289.5, height: 19.75 });
  });

  it("has no bounds when nothing is placed", () => {
    const none = { ...POSE, visibility: [0, 0, 0] as KeypointsGeometry["visibility"] };
    expect(keypointsAuthoring.bounds(none)).toBeNull();
  });

  it("costs its points and visibilities", () => {
    expect(keypointsAuthoring.cost(POSE)).toBe(3 * 16 + 3);
    expect(keypointsAuthoring.cost({ ...POSE, visibility: undefined })).toBe(48);
  });
});

describe("maskAuthoring", () => {
  const mask: MaskGeometry = { type: "mask", size: [480, 640], counts: "abcdef" };
  it("bounds the whole [height, width] frame and costs the encoded string", () => {
    expect(maskAuthoring.bounds(mask)).toEqual({ x: 0, y: 0, width: 640, height: 480 });
    expect(maskAuthoring.cost(mask)).toBe(6);
    expect(maskAuthoring.hit).toBeUndefined();
    expect(maskAuthoring.translate).toBeUndefined();
  });
});

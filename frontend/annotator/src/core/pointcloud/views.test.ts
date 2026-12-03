import { describe, expect, it } from "vitest";

import type { Cuboid3DGeometry, Point3D } from "../types";
import { TOP_DOWN_PITCH, eyeOf, viewHalfHeight } from "./camera";
import { closeUpCamera, closeUpClip, framedOn, presetCamera, scanViewKindOf } from "./views";

const BOX: Cuboid3DGeometry = { type: "cuboid_3d", center: [10, 2, -0.9], size: [4.6, 1.9, 1.5], yaw: 0.3 };
const TARGET: Point3D = [5, 0, 0];

function close(a: Point3D, b: Point3D): void {
  a.forEach((value, at) => expect(value).toBeCloseTo(b[at]!, 6));
}

describe("presetCamera", () => {
  it("looks from behind in perspective, and straight down, along and across in orthographic", () => {
    expect(presetCamera("perspective", TARGET, 20).projection).toBeUndefined();
    const top = presetCamera("top", TARGET, 20);
    expect(top.projection).toBe("orthographic");
    expect(top.pitch).toBe(TOP_DOWN_PITCH);
    expect(presetCamera("front", TARGET, 20).pitch).toBe(0);
    expect(presetCamera("side", TARGET, 20).pitch).toBe(0);
  });

  it("puts the front view's eye behind the target and the side view's on its left", () => {
    close(eyeOf(presetCamera("front", TARGET, 20), "lidar_flu"), [-15, 0, 0]);
    close(eyeOf(presetCamera("side", TARGET, 20), "lidar_flu"), [5, 20, 0]);
  });

  it("turns with the heading it is given", () => {
    const eye = eyeOf(presetCamera("front", [0, 0, 0], 10, Math.PI / 2), "lidar_flu");
    close(eye, [0, -10, 0]);
  });
});

describe("scanViewKindOf", () => {
  it("reads only a straight-down orthographic camera as the top-down view", () => {
    expect(scanViewKindOf(presetCamera("top", TARGET, 20))).toBe("top-down");
    expect(scanViewKindOf(presetCamera("front", TARGET, 20))).toBe("perspective");
    expect(scanViewKindOf(presetCamera("perspective", TARGET, 20))).toBe("perspective");
    expect(scanViewKindOf({ ...presetCamera("top", TARGET, 20), projection: undefined })).toBe("perspective");
  });
});

describe("framedOn", () => {
  it("moves the target and the distance and keeps the turn", () => {
    const camera = presetCamera("perspective", TARGET, 80);
    const framed = framedOn(camera, BOX.center, 4.6);
    expect(framed.target).toEqual(BOX.center);
    expect(framed.yaw).toBe(camera.yaw);
    expect(framed.distance).toBeLessThan(camera.distance);
  });
});

describe("close-ups", () => {
  it("centre on the box and fit its extents with room round them", () => {
    for (const kind of ["top", "back", "side"] as const) {
      const camera = closeUpCamera(kind, BOX, 1.25);
      expect(camera.target).toEqual(BOX.center);
      expect(camera.projection).toBe("orthographic");
      const up = kind === "top" ? BOX.size[0] : BOX.size[2];
      expect(viewHalfHeight(camera)).toBeGreaterThan(up / 2);
    }
  });

  it("keep the box's neighbourhood, and from above leave out the road it stands on", () => {
    const top = closeUpClip("top", BOX, "lidar_flu");
    const side = closeUpClip("side", BOX, "lidar_flu");
    const bottom = BOX.center[2] - BOX.size[2] / 2;
    expect(top.center[2] - top.half[2]).toBeGreaterThan(bottom);
    expect(side.center[2] - side.half[2]).toBeLessThan(bottom);
    expect(top.half[0]).toBeGreaterThan(BOX.size[0] / 2);
    close(top.axes[2], [0, 0, 1]);
  });
});

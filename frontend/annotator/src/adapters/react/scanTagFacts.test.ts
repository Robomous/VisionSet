import { describe, expect, it } from "vitest";

import type { OrbitCamera } from "../../core/pointcloud/camera";
import { screenOf } from "../../core/pointcloud/ray";
import { scanTagRequest, scanTagRequests, type ScanTagLabel } from "./scanTagFacts";
import { TAG_PX } from "./tagFacts";
import { layoutTags } from "./tagLayout";

const LOOKING_DOWN: OrbitCamera = { yaw: Math.PI, pitch: 1.2, distance: 30, target: [0, 0, 0] };
const VIEW = { camera: LOOKING_DOWN, viewport: { width: 800, height: 600 } };

function box(id: string, center: [number, number, number], number: number): ScanTagLabel {
  return { id, labelClass: "car", color: "#f97316", number, geometry: { type: "cuboid_3d", center, size: [4, 2, 1.5], yaw: 0.4 } };
}

describe("scanTagRequest", () => {
  it("ties a box's chip to the top-left corner of its extent on screen, wide enough for the class and the number", () => {
    const request = scanTagRequest(box("a", [0, 0, 0], 3), "lidar_flu", VIEW);
    expect(request).not.toBeNull();
    expect(request?.anchor).toEqual([request?.box.x, request?.box.y]);
    expect(request?.full).toBeGreaterThan(request?.compact ?? Infinity);
    expect(request?.height).toBe(TAG_PX);
  });

  it("moves the anchor continuously as the camera orbits — no jump from corner to corner", () => {
    let last: readonly [number, number] | null = null;
    for (let step = 0; step <= 60; step += 1) {
      const camera = { ...LOOKING_DOWN, yaw: Math.PI + (step * Math.PI) / 120 };
      const anchor = scanTagRequest(box("a", [0, 0, 0], 1), "lidar_flu", { ...VIEW, camera })?.anchor ?? null;
      expect(anchor).not.toBeNull();
      if (last !== null && anchor !== null) expect(Math.hypot(anchor[0] - last[0], anchor[1] - last[1])).toBeLessThan(12);
      last = anchor;
    }
  });

  it("hangs a polyline's tag on its vertex nearest the top-left", () => {
    const line: ScanTagLabel = { id: "l", labelClass: "lane", color: "#38bdf8", number: 2, geometry: { type: "polyline_3d", points: [[4, -4, 0], [-4, 4, 0]], visibility: undefined } };
    const request = scanTagRequest(line, "lidar_flu", VIEW);
    const ends = [screenOf(LOOKING_DOWN, "lidar_flu", VIEW.viewport, [4, -4, 0])!, screenOf(LOOKING_DOWN, "lidar_flu", VIEW.viewport, [-4, 4, 0])!];
    const nearest = ends[0][0] + ends[0][1] < ends[1][0] + ends[1][1] ? ends[0] : ends[1];
    expect(request?.anchor).toEqual([nearest[0], nearest[1]]);
  });

  it("keeps the tag of a box partly off the view, its anchor brought inside the edge", () => {
    const camera = { ...LOOKING_DOWN, target: [0, -16.5, 0] as [number, number, number] };
    const request = scanTagRequest(box("edge", [0, 0, 0], 1), "lidar_flu", { ...VIEW, camera });
    expect(request).not.toBeNull();
    expect(request!.box.x).toBeLessThan(0);
    expect(request!.anchor[0]).toBe(0);
  });

  it("tags nothing behind the eye or off the view", () => {
    expect(scanTagRequest(box("behind", [60, 0, 40], 1), "lidar_flu", VIEW)).toBeNull();
    expect(scanTagRequest(box("far", [0, 200, 0], 1), "lidar_flu", VIEW)).toBeNull();
  });
});

describe("scanTagRequests", () => {
  it("puts the selected label first, so its tag keeps its spot, and compacts a crowded one to its number", () => {
    const labels = [box("a", [0, 0, 0], 1), box("b", [0.3, 0.2, 0], 2)];
    const requests = scanTagRequests(labels, "lidar_flu", VIEW, new Set(["b"]));
    expect(requests.map((one) => one.id)).toEqual(["b", "a"]);
    const placements = layoutTags(requests, VIEW.viewport.width);
    expect(placements.get("b")?.compact).toBe(false);
    expect(placements.get("a")?.compact === true || placements.get("a")?.side !== "above").toBe(true);
  });
});

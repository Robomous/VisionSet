/**
 * The scan view's named cameras, as plain `OrbitCamera`s: the four view presets
 * (a perspective chase view and three orthographic ones), the close-up panes on
 * one box, and the clip box that keeps a close-up to that box's neighbourhood.
 *
 * Pure, in the declared frame: a yaw here is the frame's own (forward and left,
 * as every yaw is), so the same preset reads the same in every frame.
 */

import type { Cuboid3DGeometry, Point3D } from "../types";
import { FIELD_OF_VIEW, HOME_PITCH, TOP_DOWN_PITCH, type OrbitCamera } from "./camera";
import { cuboidAxes } from "./cuboid";
import type { ScanViewKind } from "./edit/scene";
import type { ScanFrame } from "./frame";

export type ScanViewPreset = "perspective" | "top" | "front" | "side";

export const SCAN_VIEW_PRESETS: readonly ScanViewPreset[] = ["perspective", "top", "front", "side"];

/**
 * A preset looking at `target` from `distance`, turned with `heading` (a yaw):
 * perspective from behind and above, top straight down with the heading up the
 * screen, front from behind along the heading, side from the heading's left.
 * Front and side look along the ground, so nothing can be drawn on it there.
 */
export function presetCamera(preset: ScanViewPreset, target: Point3D, distance: number, heading = 0): OrbitCamera {
  switch (preset) {
    case "perspective":
      return { yaw: Math.PI + heading, pitch: HOME_PITCH, distance, target };
    case "top":
      return { yaw: Math.PI + heading, pitch: TOP_DOWN_PITCH, distance, target, projection: "orthographic" };
    case "front":
      return { yaw: Math.PI + heading, pitch: 0, distance, target, projection: "orthographic" };
    case "side":
      return { yaw: Math.PI / 2 + heading, pitch: 0, distance, target, projection: "orthographic" };
  }
}

/** How a press through this camera reads: a straight-down orthographic camera is the top-down view. */
export function scanViewKindOf(camera: OrbitCamera): ScanViewKind {
  return camera.projection === "orthographic" && camera.pitch >= TOP_DOWN_PITCH - 1e-6 ? "top-down" : "perspective";
}

/** The distance that frames something `extent` metres across, with room round it. */
export function framingDistance(extent: number): number {
  return Math.max(extent, 0.5) * 2.4 + 6;
}

/** `camera`, moved onto `target` and near enough to frame `extent`, without turning. */
export function framedOn(camera: OrbitCamera, target: Point3D, extent: number): OrbitCamera {
  return { ...camera, target, distance: framingDistance(extent) };
}

/** A close-up pane on one box: from above (heading up the pane), from behind it, or from its left. */
export type CloseUpKind = "top" | "back" | "side";

export const CLOSE_UP_KINDS: readonly CloseUpKind[] = ["top", "back", "side"];

/** The share of a pane the box fills, along its tighter direction. */
const CLOSE_UP_FILL = 0.6;

/** The orthographic camera of a close-up on `box`, in a pane `aspect` wide for its height. */
export function closeUpCamera(kind: CloseUpKind, box: Cuboid3DGeometry, aspect: number): OrbitCamera {
  const [length, width, height] = box.size;
  const across = kind === "side" ? length : width;
  const up = kind === "top" ? length : height;
  const half = Math.max(up / 2, across / 2 / Math.max(0.2, aspect)) / CLOSE_UP_FILL;
  const distance = half / Math.tan(FIELD_OF_VIEW / 2);
  const preset: ScanViewPreset = kind === "top" ? "top" : kind === "back" ? "front" : "side";
  return presetCamera(preset, box.center, distance, box.yaw);
}

/**
 * An oriented box points are kept inside: its centre, its three unit axes and its
 * half extents along each, in the frame's coordinates.
 */
export interface ClipBox {
  readonly center: Point3D;
  readonly axes: readonly [Point3D, Point3D, Point3D];
  readonly half: Point3D;
}

/**
 * The points a close-up keeps: the box and a margin round it. From above, nothing
 * over its roof and nothing of the road it stands on, so the footprint reads;
 * from behind and from the side, the road just under it and a little above, and
 * only a short depth, so what is behind it does not crowd it.
 */
export function closeUpClip(kind: CloseUpKind, box: Cuboid3DGeometry, frame: ScanFrame): ClipBox {
  const axes = cuboidAxes(box, frame);
  const [length, width, height] = box.size;
  const [low, high] = kind === "top" ? [-height / 2 + 0.12, height / 2 + 0.4] : [-height / 2 - 0.3, height / 2 + 0.5];
  const middle = (low + high) / 2;
  const center: Point3D = [
    box.center[0] + axes[2][0] * middle,
    box.center[1] + axes[2][1] * middle,
    box.center[2] + axes[2][2] * middle,
  ];
  const [along, across] =
    kind === "top" ? [length / 2 + 1.5, width / 2 + 1.5] : kind === "back" ? [length / 2 + 0.4, width / 2 + 1.5] : [length / 2 + 1.5, width / 2 + 0.4];
  return { center, axes, half: [along, across, (high - low) / 2] };
}

/**
 * Where a scan's labels wear their tags: the picture's chips (`tagFacts`, laid out
 * by the same `layoutTags`), for cuboids and 3D polylines seen through a camera.
 *
 * Pure, in screen pixels of the view, so the rule reads and tests without a GPU.
 *
 * ## Where a box's tag hangs
 *
 * The leader meets the top-left corner of the box's extent on screen — its
 * silhouette's bounding rectangle — the corner a picture's box chip is tied to. Not on one of the
 * box's own corners: which corner is topmost changes as the view orbits, and a
 * tag that jumped from corner to corner mid-orbit would read as a different tag.
 * The extent's corner moves continuously with the camera, never covers the box's
 * body, and leaves the space above the box for the object bar, which already
 * clears a chip there. A polyline's tag hangs on its vertex nearest the top-left,
 * as a picture's polyline's does.
 *
 * A label is untagged when any of its points is behind the eye, or none of it is
 * on the view; one partly off the view keeps its tag, its anchor brought inside
 * the view's edge.
 */

import { cuboidCorners3D } from "../../core/pointcloud/cuboid";
import { scanHandleLayout, scanVertexLayout } from "../../core/pointcloud/edit/overlay";
import type { ScanDocument } from "../../core/pointcloud/edit/scanDocument";
import type { ScanViewKind } from "../../core/pointcloud/edit/scene";
import type { ScanFrame } from "../../core/pointcloud/frame";
import { screenOf, type ScanViewport } from "../../core/pointcloud/ray";
import type { OrbitCamera } from "../../core/pointcloud/camera";
import type { Point, ScanAnnotation } from "../../core/types";
import { pointsExtent, tagAnchor } from "./paint";
import { DOT_PX, PAD_END_PX, PAD_PX, PART_GAP_PX, TAG_PX } from "./tagFacts";
import { textWidth, type ScreenRect, type TagRequest } from "./tagLayout";

export interface ScanTagLabel {
  readonly id: string;
  readonly labelClass: string;
  readonly color: string;
  /** The panel's number for the label. */
  readonly number: number;
  readonly geometry: ScanAnnotation["geometry"];
}

export interface ScanTagView {
  readonly camera: OrbitCamera;
  readonly viewport: ScanViewport;
  /** Absent means `perspective`. */
  readonly kind?: ScanViewKind;
}

/** The label's points on screen, or `null` when any is behind the eye. */
function onScreen(label: ScanTagLabel, frame: ScanFrame, view: ScanTagView): readonly Point[] | null {
  const geometry = label.geometry;
  const points = geometry.type === "cuboid_3d" ? cuboidCorners3D(geometry, frame) : geometry.points;
  const out: Point[] = [];
  for (const point of points) {
    const at = screenOf(view.camera, frame, view.viewport, point);
    if (at === null) return null;
    out.push(at);
  }
  return out.length === 0 ? null : out;
}

/** The tag request for one label, or `null` where it gets no tag. */
export function scanTagRequest(label: ScanTagLabel, frame: ScanFrame, view: ScanTagView): TagRequest | null {
  const points = onScreen(label, frame, view);
  if (points === null) return null;
  const extent = pointsExtent(points);
  const { width, height } = view.viewport;
  // Untagged once nothing of it is on the view; a label partly off it keeps its
  // tag, its anchor brought inside the view's edge.
  if (extent.x > width || extent.y > height || extent.x + extent.width < 0 || extent.y + extent.height < 0) return null;
  const corner: Point = label.geometry.type === "cuboid_3d" ? [extent.x, extent.y] : tagAnchor(points);
  const anchor: Point = [Math.min(Math.max(corner[0], 0), width), Math.min(Math.max(corner[1], 0), height)];
  const chrome = PAD_PX + DOT_PX + PAD_END_PX;
  const digits = textWidth(String(label.number)) + PART_GAP_PX;
  return {
    id: label.id,
    anchor: [anchor[0], anchor[1]],
    box: { x: extent.x, y: extent.y, w: extent.width, h: extent.height },
    full: chrome + textWidth(label.labelClass) + PART_GAP_PX + digits,
    compact: chrome + digits,
    height: TAG_PX,
  };
}

/**
 * Every tagged label's request, in priority order: the selected label first, so
 * the tag a person is looking at keeps its spot, then the rest by number.
 */
export function scanTagRequests(
  labels: readonly ScanTagLabel[],
  frame: ScanFrame,
  view: ScanTagView,
  selected: ReadonlySet<string>,
): readonly TagRequest[] {
  const first: TagRequest[] = [];
  const rest: TagRequest[] = [];
  for (const label of labels) {
    const request = scanTagRequest(label, frame, view);
    if (request === null) continue;
    (selected.has(label.id) ? first : rest).push(request);
  }
  return [...first, ...rest];
}

/** A grip's reach on screen, past its centre: the face handle's radius and a pixel. */
const GRIP_REACH_PX = 7;

/**
 * Where the selected label's grips are on screen — a box's face handles and its
 * heading grip, a polyline's vertices — so no chip is placed over them. A grip
 * under a chip would still answer a press (the stage asks the scan's hit test
 * first), but a grip nobody can see is a grip nobody presses.
 */
export function scanGripRects(
  document: ScanDocument,
  selection: ReadonlySet<string>,
  frame: ScanFrame,
  view: ScanTagView,
): readonly ScreenRect[] {
  const scene = { document, selection, frame, camera: view.camera, viewport: view.viewport, ...(view.kind === undefined ? {} : { view: view.kind }) };
  const around = ([x, y]: Point): ScreenRect => ({ x: x - GRIP_REACH_PX, y: y - GRIP_REACH_PX, w: 2 * GRIP_REACH_PX, h: 2 * GRIP_REACH_PX });
  const handles = scanHandleLayout(scene);
  const vertices = scanVertexLayout(scene);
  return [
    ...(handles?.handles.map((one) => around(one.point)) ?? []),
    ...(handles?.heading === null || handles?.heading === undefined ? [] : [around(handles.heading)]),
    ...(vertices?.vertices.map((one) => around(one.point)) ?? []),
  ];
}

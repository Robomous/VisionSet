/**
 * Precision edits for boxes, rotated boxes and polygons: typed values, rigid
 * translation, stepped rotation and point snapping.
 *
 * Pure, in the asset's own pixels. A refusal is a reason, never a silently
 * altered shape: a typed value outside the frame is refused rather than clamped,
 * because the person named that exact value. A translation is clamped, as a drag
 * is, and it is rigid — every shape of a group moves by the same delta, so a
 * group never changes its own arrangement against the frame edge.
 */

import type { BboxGeometry, Geometry, ObbGeometry, Point, PolygonGeometry, PolylineGeometry } from "../types";
import { MIN_BBOX_SIZE, bboxCorners } from "./bbox";
import { canonicalObb, obbCorners } from "./obb";
import { polygonBbox } from "./polygon";
import { closestPointOnSegment, distance, type Bounds } from "./primitives";

/** Degrees one rotate press turns a rotated box: fine, coarse, and a quarter turn. */
export const ROTATE_STEP_FINE = 1;
export const ROTATE_STEP_COARSE = 15;
export const ROTATE_STEP_QUARTER = 90;
export const ROTATE_STEPS = [ROTATE_STEP_FINE, ROTATE_STEP_COARSE, ROTATE_STEP_QUARTER] as const;

export type PrecisionRefusal =
  | "missing"
  | "not-editable"
  | "wrong-geometry"
  | "empty-selection"
  | "mixed-selection"
  | "non-finite"
  | "too-small"
  | "out-of-frame"
  | "invalid-step"
  | "unchanged"
  | "invalid-vertex"
  | "too-few-vertices"
  | "adjacent-vertices"
  | "self-intersecting"
  | "chord-outside"
  | "invalid-tolerance"
  | "not-two-polygons"
  | "class-differs"
  | "disjoint"
  | "overlapping"
  | "would-have-hole"
  | "too-few-selected";

export type Outcome<T> = { readonly ok: true; readonly value: T } | { readonly ok: false; readonly reason: PrecisionRefusal };

export function accepted<T>(value: T): Outcome<T> {
  return { ok: true, value };
}

export function refusedWith<T>(reason: PrecisionRefusal): Outcome<T> {
  return { ok: false, reason };
}

export interface BboxFields {
  readonly x: number;
  readonly y: number;
  readonly width: number;
  readonly height: number;
}

/** A rotated box as a person types it: the angle in degrees. */
export interface ObbFields {
  readonly cx: number;
  readonly cy: number;
  readonly width: number;
  readonly height: number;
  readonly angleDegrees: number;
}

const DEGREES = 180 / Math.PI;

/** The box a person typed, or why the kernel would not keep it. Never clamped. */
export function bboxFromFields(fields: BboxFields, bounds: Bounds): Outcome<BboxGeometry> {
  const { x, y, width, height } = fields;
  if (![x, y, width, height].every(Number.isFinite)) return refusedWith("non-finite");
  if (width < Math.min(MIN_BBOX_SIZE, bounds.width) || height < Math.min(MIN_BBOX_SIZE, bounds.height)) {
    return refusedWith("too-small");
  }
  if (x < 0 || y < 0 || x + width > bounds.width || y + height > bounds.height) return refusedWith("out-of-frame");
  return accepted({ type: "bbox", x: x + 0, y: y + 0, width, height });
}

/** The rotated box's typed form; the angle read off the canonical spelling. */
export function obbFields(geometry: ObbGeometry): ObbFields {
  return {
    cx: geometry.cx,
    cy: geometry.cy,
    width: geometry.width,
    height: geometry.height,
    angleDegrees: geometry.angle * DEGREES + 0,
  };
}

/**
 * The rotated box a person typed, canonical. Typing a height above the width
 * swaps them and turns the angle a quarter, which is the same rectangle. The
 * centre must lie on the asset, as `moveObb` keeps it; corners may leave it.
 */
export function obbFromFields(fields: ObbFields, bounds: Bounds): Outcome<ObbGeometry> {
  const { cx, cy, width, height, angleDegrees } = fields;
  if (![cx, cy, width, height, angleDegrees].every(Number.isFinite)) return refusedWith("non-finite");
  if (width < MIN_BBOX_SIZE || height < MIN_BBOX_SIZE) return refusedWith("too-small");
  if (cx < 0 || cy < 0 || cx > bounds.width || cy > bounds.height) return refusedWith("out-of-frame");
  return accepted(canonicalObb({ type: "obb", cx: cx + 0, cy: cy + 0, width, height, angle: angleDegrees / DEGREES }));
}

const STEP_EPSILON = 1e-7;

/**
 * The box turned by one `stepDegrees` press in `direction` about its centre,
 * landing on a multiple of the step: an angle already on one moves a whole step,
 * one between two moves to the next in that direction. Canonical.
 */
export function rotatedByStep(geometry: ObbGeometry, direction: -1 | 1, stepDegrees: number): Outcome<ObbGeometry> {
  if (!Number.isFinite(stepDegrees) || stepDegrees <= 0 || stepDegrees > 180) return refusedWith("invalid-step");
  const ratio = (geometry.angle * DEGREES) / stepDegrees;
  const landed = direction > 0 ? Math.floor(ratio + STEP_EPSILON) + 1 : Math.ceil(ratio - STEP_EPSILON) - 1;
  const next = canonicalObb({ ...geometry, angle: (landed * stepDegrees) / DEGREES });
  return sameObb(next, geometry) ? refusedWith("unchanged") : accepted(next);
}

function sameObb(a: ObbGeometry, b: ObbGeometry): boolean {
  return a.cx === b.cx && a.cy === b.cy && a.width === b.width && a.height === b.height && a.angle === b.angle;
}

/** Every geometry a rigid translation moves. A tag has no coordinates. */
export type TranslatableGeometry = BboxGeometry | ObbGeometry | PolygonGeometry | PolylineGeometry;

export function isTranslatable(geometry: Geometry): geometry is TranslatableGeometry {
  return geometry.type !== "classification_tag";
}

/**
 * The delta range that keeps a shape where the frame rules put it: a box or a
 * point list inside the asset, a rotated box's centre on it. Widened to hold
 * zero, so a shape already past the edge is never pushed further out but is not
 * pulled in either.
 */
function allowedRange(geometry: TranslatableGeometry, bounds: Bounds): readonly [number, number, number, number] {
  let left: number, top: number, right: number, bottom: number;
  if (geometry.type === "obb") {
    left = right = geometry.cx;
    top = bottom = geometry.cy;
  } else {
    const extent = geometry.type === "bbox" ? geometry : polygonBbox(geometry);
    left = Math.min(extent.x, extent.x + extent.width);
    right = Math.max(extent.x, extent.x + extent.width);
    top = Math.min(extent.y, extent.y + extent.height);
    bottom = Math.max(extent.y, extent.y + extent.height);
  }
  return [Math.min(-left, 0), Math.max(bounds.width - right, 0), Math.min(-top, 0), Math.max(bounds.height - bottom, 0)];
}

/** `(dx, dy)` cut down so every shape stays in frame, the same delta for all. `null` for a non-finite delta. */
export function rigidDelta(
  geometries: readonly TranslatableGeometry[],
  dx: number,
  dy: number,
  bounds: Bounds,
): Point | null {
  if (!Number.isFinite(dx) || !Number.isFinite(dy)) return null;
  let x = dx;
  let y = dy;
  for (const geometry of geometries) {
    const [minX, maxX, minY, maxY] = allowedRange(geometry, bounds);
    x = Math.min(Math.max(x, minX), maxX);
    y = Math.min(Math.max(y, minY), maxY);
  }
  return [x + 0, y + 0];
}

/** The shape moved by exactly `(dx, dy)`. Unclamped: `rigidDelta` decides the delta. */
export function translatedBy<G extends TranslatableGeometry>(geometry: G, dx: number, dy: number): G {
  switch (geometry.type) {
    case "bbox":
      return { ...geometry, x: geometry.x + dx, y: geometry.y + dy };
    case "obb":
      return { ...geometry, cx: geometry.cx + dx, cy: geometry.cy + dy };
    default:
      return { ...geometry, points: geometry.points.map(([x, y]): Point => [x + dx, y + dy]) };
  }
}

export type AlignEdge = "left" | "right" | "top" | "bottom" | "centre-x" | "centre-y";
export type DistributeAxis = "horizontal" | "vertical";

/** The axis-aligned extent a shape occupies: a rotated box by its corners. */
function extentOf(geometry: TranslatableGeometry): Bounds & { readonly x: number; readonly y: number } {
  if (geometry.type === "bbox") {
    return { x: Math.min(geometry.x, geometry.x + geometry.width), y: Math.min(geometry.y, geometry.y + geometry.height), width: Math.abs(geometry.width), height: Math.abs(geometry.height) };
  }
  if (geometry.type === "obb") {
    const corners = obbCorners(geometry);
    const xs = corners.map(([x]) => x);
    const ys = corners.map(([, y]) => y);
    return { x: Math.min(...xs), y: Math.min(...ys), width: Math.max(...xs) - Math.min(...xs), height: Math.max(...ys) - Math.min(...ys) };
  }
  return polygonBbox(geometry);
}

const EPSILON = 1e-9;

function cleaned(delta: number): number {
  return Math.abs(delta) < EPSILON ? 0 : delta;
}

/** Whether moving each shape by its own delta leaves it where the frame rules put it. */
function inFrame(geometries: readonly TranslatableGeometry[], deltas: readonly Point[], bounds: Bounds): boolean {
  return geometries.every((geometry, at) => {
    const [dx, dy] = deltas[at];
    const [minX, maxX, minY, maxY] = allowedRange(geometry, bounds);
    return dx >= minX - EPSILON && dx <= maxX + EPSILON && dy >= minY - EPSILON && dy <= maxY + EPSILON;
  });
}

function settled(geometries: readonly TranslatableGeometry[], deltas: readonly Point[], bounds: Bounds): Outcome<readonly Point[]> {
  const cut = deltas.map(([dx, dy]): Point => [cleaned(dx), cleaned(dy)]);
  if (cut.every(([dx, dy]) => dx === 0 && dy === 0)) return refusedWith("unchanged");
  return inFrame(geometries, cut, bounds) ? accepted(cut) : refusedWith("out-of-frame");
}

/**
 * Each shape's own translation to line its extent up on the selection's: the
 * leftmost edge, the rightmost, or the middle of the whole. Refused, never
 * clamped, when that would carry a shape out of frame.
 */
export function alignDeltas(
  geometries: readonly TranslatableGeometry[],
  edge: AlignEdge,
  bounds: Bounds,
): Outcome<readonly Point[]> {
  if (geometries.length < 2) return refusedWith("too-few-selected");
  const extents = geometries.map(extentOf);
  const left = Math.min(...extents.map((e) => e.x));
  const top = Math.min(...extents.map((e) => e.y));
  const right = Math.max(...extents.map((e) => e.x + e.width));
  const bottom = Math.max(...extents.map((e) => e.y + e.height));
  const deltas = extents.map((e): Point => {
    switch (edge) {
      case "left":
        return [left - e.x, 0];
      case "right":
        return [right - (e.x + e.width), 0];
      case "top":
        return [0, top - e.y];
      case "bottom":
        return [0, bottom - (e.y + e.height)];
      case "centre-x":
        return [(left + right) / 2 - (e.x + e.width / 2), 0];
      case "centre-y":
        return [0, (top + bottom) / 2 - (e.y + e.height / 2)];
    }
  });
  return settled(geometries, deltas, bounds);
}

/**
 * Each shape's own translation to space the selection evenly along an axis: the
 * outermost two stay, the rest move so every gap between neighbouring extents is
 * equal. Needs three shapes; refused, never clamped, out of frame.
 */
export function distributeDeltas(
  geometries: readonly TranslatableGeometry[],
  axis: DistributeAxis,
  bounds: Bounds,
): Outcome<readonly Point[]> {
  if (geometries.length < 3) return refusedWith("too-few-selected");
  const horizontal = axis === "horizontal";
  const spans = geometries.map((geometry, at) => {
    const e = extentOf(geometry);
    return { at, start: horizontal ? e.x : e.y, size: horizontal ? e.width : e.height };
  });
  const ordered = [...spans].sort((a, b) => a.start - b.start || a.at - b.at);
  const first = ordered[0];
  const last = ordered[ordered.length - 1];
  const gap = (last.start + last.size - first.start - ordered.reduce((sum, s) => sum + s.size, 0)) / (ordered.length - 1);
  const deltas: Point[] = geometries.map(() => [0, 0]);
  let cursor = first.start;
  for (const s of ordered) {
    const shift = cursor - s.start;
    deltas[s.at] = horizontal ? [shift, 0] : [0, shift];
    cursor += s.size + gap;
  }
  return settled(geometries, deltas, bounds);
}

/** The vertex a step of `delta` from `index` lands on, wrapping round a ring. */
export function steppedRingVertex(index: number, count: number, delta: number): number {
  if (count <= 0) return 0;
  return (((index + delta) % count) + count) % count;
}

export type SnapTarget = "vertex" | "edge";

export interface SnapResult {
  readonly point: Point;
  /** What it snapped to, or `null` when nothing was within the tolerance and `point` is the input. */
  readonly target: SnapTarget | null;
}

function cornersOf(geometry: Geometry): readonly Point[] {
  switch (geometry.type) {
    case "bbox":
      return bboxCorners(geometry);
    case "obb":
      return obbCorners(geometry);
    case "polygon":
    case "polyline":
      return geometry.points;
    default:
      return [];
  }
}

function edgesOf(geometry: Geometry): readonly (readonly [Point, Point])[] {
  const points = cornersOf(geometry);
  const open = geometry.type === "polyline";
  const edges: (readonly [Point, Point])[] = [];
  const count = open ? points.length - 1 : points.length;
  for (let at = 0; at < count && points.length > 1; at += 1) {
    edges.push([points[at], points[(at + 1) % points.length]]);
  }
  return edges;
}

/**
 * `point` pulled onto the nearest vertex of `shapes` within `tolerance`, else
 * onto the nearest edge within it, else left where it is. A vertex wins over a
 * nearer edge, so a corner is easy to hit exactly. Ties go to the earlier shape.
 */
export function snapPointToShapes(point: Point, shapes: readonly Geometry[], tolerance: number): SnapResult {
  if (!(tolerance > 0) || !Number.isFinite(point[0]) || !Number.isFinite(point[1])) return { point, target: null };
  let best: Point | null = null;
  let bestDistance = Infinity;
  for (const shape of shapes) {
    for (const corner of cornersOf(shape)) {
      const away = distance(point, corner);
      if (away <= tolerance && away < bestDistance) {
        best = corner;
        bestDistance = away;
      }
    }
  }
  if (best !== null) return { point: [best[0], best[1]], target: "vertex" };
  for (const shape of shapes) {
    for (const [a, b] of edgesOf(shape)) {
      const on = closestPointOnSegment(point, a, b);
      const away = distance(point, on);
      if (away <= tolerance && away < bestDistance) {
        best = on;
        bestDistance = away;
      }
    }
  }
  return best === null ? { point, target: null } : { point: [best[0], best[1]], target: "edge" };
}

/**
 * The contract a geometry implements to be authored in this editor.
 *
 * A geometry that wants a tool owes the editor four things: where it is
 * (`bounds`), what keeping its history costs (`cost`, which feeds
 * `CommandLog`'s `maxCost`), and optionally how to hit-test and move it. Nothing
 * here knows about gestures or React; coordinates are the asset's native pixels
 * throughout, never scaled or rounded.
 *
 * Keypoints implement it concretely below. A mask implements only `bounds` and
 * `cost`: decoding and painting belong to the raster tools, not to this contract.
 */

import { clamp } from "../geometry/clamp";
import { distance, type Bounds } from "../geometry/primitives";
import {
  VERTEX_VISIBILITY,
  type KeypointSpec,
  type KeypointsGeometry,
  type MaskGeometry,
  type Point,
} from "../types";

/** An axis-aligned rectangle in asset pixels. */
export interface Extent {
  readonly x: number;
  readonly y: number;
  readonly width: number;
  readonly height: number;
}

export interface GeometryAuthoring<G> {
  /** The smallest rectangle holding it, or `null` when it has no position yet. */
  bounds(geometry: G): Extent | null;
  /** The bytes one retained snapshot of it costs, an estimate for `Command.cost`. */
  cost(geometry: G): number;
  /** The handle under `at` within `tolerance`, as an index, or `null`. */
  hit?(geometry: G, at: Point, tolerance: number): number | null;
  /** The geometry moved by `delta`, kept inside `frame`. */
  translate?(geometry: G, delta: Point, frame: Bounds): G;
}

const POINT_BYTES = 16;
const VISIBILITY_BYTES = 1;

function isPlaced(geometry: KeypointsGeometry, index: number): boolean {
  return (geometry.visibility?.[index] ?? VERTEX_VISIBILITY.VISIBLE) !== VERTEX_VISIBILITY.UNLABELED;
}

/** The index of the placed keypoint nearest `at` within `tolerance`. An `UNLABELED` slot has no position and is never hit. */
export function nearestKeypoint(
  geometry: KeypointsGeometry,
  at: Point,
  tolerance: number,
): number | null {
  let best: number | null = null;
  let bestDistance = Infinity;
  geometry.points.forEach((point, index) => {
    if (!isPlaced(geometry, index)) return;
    const away = distance(at, point);
    if (away <= tolerance && away < bestDistance) {
      best = index;
      bestDistance = away;
    }
  });
  return best;
}

/**
 * Move one keypoint, leaving the point count, the order and every visibility as
 * they were. The target is clamped into `frame` the way every other edit is.
 * An index outside the points returns `geometry` itself, so a command built on
 * it is the identity and records nothing.
 */
export function moveKeypoint(
  geometry: KeypointsGeometry,
  index: number,
  to: Point,
  frame: Bounds,
): KeypointsGeometry {
  if (!Number.isInteger(index) || index < 0 || index >= geometry.points.length) return geometry;
  const moved: Point = [clamp(to[0], 0, frame.width), clamp(to[1], 0, frame.height)];
  const points = geometry.points.map((point, i) => (i === index ? moved : point));
  return { ...geometry, points };
}

/**
 * Whether the annotation has one point per name the class declares. An advisory
 * guard for a surface; the kernel remains the authority and refuses a mismatch.
 */
export function keypointsMatchSpec(geometry: KeypointsGeometry, spec: KeypointSpec): boolean {
  return geometry.points.length === spec.names.length;
}

export const keypointsAuthoring: GeometryAuthoring<KeypointsGeometry> = {
  bounds(geometry) {
    let minX = Infinity;
    let minY = Infinity;
    let maxX = -Infinity;
    let maxY = -Infinity;
    geometry.points.forEach(([x, y], index) => {
      if (!isPlaced(geometry, index)) return;
      minX = Math.min(minX, x);
      minY = Math.min(minY, y);
      maxX = Math.max(maxX, x);
      maxY = Math.max(maxY, y);
    });
    return minX === Infinity ? null : { x: minX, y: minY, width: maxX - minX, height: maxY - minY };
  },
  cost: (geometry) =>
    geometry.points.length * POINT_BYTES + (geometry.visibility?.length ?? 0) * VISIBILITY_BYTES,
  hit: nearestKeypoint,
};

/** A mask's frame is its whole `[height, width]` grid; its cost is its encoded size. */
export const maskAuthoring: GeometryAuthoring<MaskGeometry> = {
  bounds: ({ size: [height, width] }) => ({ x: 0, y: 0, width, height }),
  cost: ({ counts }) => counts.length,
};

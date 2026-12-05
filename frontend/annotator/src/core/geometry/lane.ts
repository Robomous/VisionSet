/**
 * Lane edits that rebuild a polyline: nudge, extend, split, join, smooth.
 *
 * Every function is pure and answers `null` when the edit cannot be made — a
 * refusal is a no-op for the caller, never a silently altered lane. Vertex order
 * is never changed, an open lane is never closed, and visibility is carried
 * vertex for vertex: nothing here writes `OCCLUDED` or `VISIBLE` on a vertex the
 * user did not place or mark. Where two lanes with different knowledge meet, the
 * side that said nothing becomes `UNLABELED`, the kernel's own "nobody judged".
 */

import { VERTEX_VISIBILITY, type Point, type PolylineGeometry, type VertexVisibility } from "../types";
import { clamp } from "./clamp";
import { MIN_POLYLINE_POINTS, movePolylineVertex } from "./polygon";
import { clampPoint, type Bounds } from "./primitives";

export type LaneEnd = "start" | "end";

/** Image pixels one arrow press moves a vertex, and one Shift+arrow press. */
export const NUDGE_STEP = 1;
export const NUDGE_STEP_FAR = 10;

export const MIN_SMOOTH_STRENGTH = 0.1;
export const MAX_SMOOTH_STRENGTH = 1;
export const DEFAULT_SMOOTH_STRENGTH = 0.5;
export const SMOOTH_PASSES = 3;

/** The kernel refuses a lane whose every point is the same point, so no edit may produce one. */
export function isDegenerateLane(lane: PolylineGeometry): boolean {
  const [first, ...rest] = lane.points;
  return first === undefined || rest.every((point) => point[0] === first[0] && point[1] === first[1]);
}

/** Vertex `index` moved by `(dx, dy)` image pixels, clamped into `bounds`. `null` when nothing moves. */
export function nudgedVertex(
  lane: PolylineGeometry,
  index: number,
  dx: number,
  dy: number,
  bounds: Bounds,
): PolylineGeometry | null {
  const from = lane.points[index];
  if (from === undefined) return null;
  const moved = movePolylineVertex(lane, index, [from[0] + dx, from[1] + dy], bounds);
  const to = moved.points[index];
  return to[0] === from[0] && to[1] === from[1] ? null : moved;
}

/** The vertex a step of `delta` from `index` lands on, stopping at either end. */
export function steppedVertex(index: number, count: number, delta: number): number {
  return clamp(index + delta, 0, Math.max(0, count - 1));
}

/**
 * The lane lengthened by one vertex at `end`, continuing the last segment's
 * direction and length and clamped into `bounds`. `null` when the lane has no
 * direction to continue or the clamp lands on the end vertex itself.
 */
export function extendedLane(
  lane: PolylineGeometry,
  end: LaneEnd,
  bounds: Bounds,
): PolylineGeometry | null {
  const points = lane.points;
  if (points.length < MIN_POLYLINE_POINTS) return null;
  const tip = end === "end" ? points[points.length - 1] : points[0];
  const prev = end === "end" ? points[points.length - 2] : points[1];
  return extendedLaneTo(lane, end, [tip[0] + (tip[0] - prev[0]), tip[1] + (tip[1] - prev[1])], bounds);
}

/**
 * The lane lengthened by one vertex at `end`, placed at `point` clamped into
 * `bounds`. `null` when the clamped point is the end vertex itself.
 *
 * The new vertex is placed by this edit, so it is `VISIBLE` in a lane that
 * records visibility, exactly as a drawn vertex is; a lane that records none stays so.
 */
export function extendedLaneTo(
  lane: PolylineGeometry,
  end: LaneEnd,
  point: Point,
  bounds: Bounds,
): PolylineGeometry | null {
  const points = lane.points;
  if (points.length < MIN_POLYLINE_POINTS) return null;
  const tip = end === "end" ? points[points.length - 1] : points[0];
  const next = clampPoint(point, bounds);
  if (next[0] === tip[0] && next[1] === tip[1]) return null;
  const mark = VERTEX_VISIBILITY.VISIBLE;
  if (end === "end") {
    return {
      type: "polyline",
      points: [...points, next],
      visibility: lane.visibility === undefined ? undefined : [...lane.visibility, mark],
    };
  }
  return {
    type: "polyline",
    points: [next, ...points],
    visibility: lane.visibility === undefined ? undefined : [mark, ...lane.visibility],
  };
}

/**
 * The end a press at `point` extends: the nearer end vertex, ties to `end`.
 * `null` when the press lies within `tolerance` of the lane anywhere but past
 * one of its two ends — a press on the lane itself is not beyond it.
 */
export function laneEndToward(lane: PolylineGeometry, point: Point, tolerance: number): LaneEnd | null {
  const points = lane.points;
  if (points.length < MIN_POLYLINE_POINTS) return null;
  const last = points.length - 2;
  let nearest = Infinity;
  let pastAnEnd = false;
  for (let index = 0; index <= last; index += 1) {
    const a = points[index];
    const b = points[index + 1];
    const dx = b[0] - a[0];
    const dy = b[1] - a[1];
    const lengthSquared = dx * dx + dy * dy;
    const raw = lengthSquared === 0 ? 0 : ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / lengthSquared;
    const t = clamp(raw, 0, 1);
    const away = Math.hypot(point[0] - (a[0] + t * dx), point[1] - (a[1] + t * dy));
    if (away < nearest) {
      nearest = away;
      pastAnEnd = (index === 0 && t === 0) || (index === last && t === 1);
    }
  }
  if (nearest <= tolerance && !pastAnEnd) return null;
  const first = points[0];
  const final = points[points.length - 1];
  const toStart = Math.hypot(point[0] - first[0], point[1] - first[1]);
  const toEnd = Math.hypot(point[0] - final[0], point[1] - final[1]);
  return toStart < toEnd ? "start" : "end";
}

/**
 * The lane cut at vertex `index` into two. Both halves keep the cut vertex, so
 * the two lanes still meet where the original passed and no point is lost. The
 * cut vertex must be interior: an end vertex would leave a one-point half.
 */
export function splitLane(
  lane: PolylineGeometry,
  index: number,
): readonly [PolylineGeometry, PolylineGeometry] | null {
  if (!Number.isInteger(index) || index < 1 || index > lane.points.length - 2) return null;
  const half = (from: number, to: number): PolylineGeometry => ({
    type: "polyline",
    points: lane.points.slice(from, to),
    visibility: lane.visibility?.slice(from, to),
  });
  const halves = [half(0, index + 1), half(index, lane.points.length)] as const;
  return halves.some(isDegenerateLane) ? null : halves;
}

/** The same lane walked from the other end, visibility turned with its points. */
export function reversed(lane: PolylineGeometry): PolylineGeometry {
  return {
    type: "polyline",
    points: [...lane.points].reverse(),
    visibility: lane.visibility === undefined ? undefined : [...lane.visibility].reverse(),
  };
}

function visibilityOf(lane: PolylineGeometry): readonly VertexVisibility[] {
  return lane.visibility ?? lane.points.map(() => VERTEX_VISIBILITY.UNLABELED);
}

/**
 * `first`'s `firstEnd` joined to `second`'s `secondEnd` as one open lane, ordered
 * from `first`'s far end to `second`'s far end. A vertex of `second` that lands
 * exactly on `first`'s joint is dropped, and `first`'s state for it wins; every
 * other vertex keeps its own point and state. When neither lane records
 * visibility the result records none; when only one does, the other's vertices
 * are `UNLABELED`.
 */
export function joinedLanes(
  first: PolylineGeometry,
  firstEnd: LaneEnd,
  second: PolylineGeometry,
  secondEnd: LaneEnd,
): PolylineGeometry {
  const head = firstEnd === "end" ? first : reversed(first);
  const tail = secondEnd === "start" ? second : reversed(second);
  const joint = head.points[head.points.length - 1];
  const start = tail.points[0];
  const drop = joint[0] === start[0] && joint[1] === start[1] ? 1 : 0;
  const points: Point[] = [...head.points, ...tail.points.slice(drop)];
  const unrecorded = head.visibility === undefined && tail.visibility === undefined;
  return {
    type: "polyline",
    points,
    visibility: unrecorded ? undefined : [...visibilityOf(head), ...visibilityOf(tail).slice(drop)],
  };
}

/**
 * The lane smoothed: each interior vertex is pulled toward the midpoint of its
 * neighbours by `strength`, `SMOOTH_PASSES` times. The two end vertices stay put,
 * and the vertex count, order and visibility are untouched, so smoothing only
 * bends a lane, occluded stretch included. `null` when the lane has no interior
 * vertex or nothing moved.
 */
export function smoothedLane(
  lane: PolylineGeometry,
  strength: number,
  bounds: Bounds,
): PolylineGeometry | null {
  if (lane.points.length < 3) return null;
  const amount = clamp(strength, MIN_SMOOTH_STRENGTH, MAX_SMOOTH_STRENGTH);
  let points: readonly Point[] = lane.points;
  for (let pass = 0; pass < SMOOTH_PASSES; pass += 1) {
    const before = points;
    points = before.map((point, at): Point => {
      if (at === 0 || at === before.length - 1) return point;
      const a = before[at - 1];
      const b = before[at + 1];
      return clampPoint(
        [point[0] + amount * ((a[0] + b[0]) / 2 - point[0]), point[1] + amount * ((a[1] + b[1]) / 2 - point[1])],
        bounds,
      );
    });
  }
  const moved = points.some((point, at) => point[0] !== lane.points[at][0] || point[1] !== lane.points[at][1]);
  return moved ? { type: "polyline", points, visibility: lane.visibility } : null;
}

/**
 * The pair of ends that lie closest, as `joinedLanes` takes them, so a join
 * connects the two ends that already face each other. Ties go to the earlier
 * of `start`/`end`, first lane before second.
 */
export function nearestEnds(first: PolylineGeometry, second: PolylineGeometry): readonly [LaneEnd, LaneEnd] {
  const tip = (lane: PolylineGeometry, end: LaneEnd): Point => (end === "start" ? lane.points[0] : lane.points[lane.points.length - 1]);
  const ends: readonly LaneEnd[] = ["start", "end"];
  let best: readonly [LaneEnd, LaneEnd] = ["end", "start"];
  let bestGap = Infinity;
  for (const a of ends) {
    for (const b of ends) {
      const [ax, ay] = tip(first, a);
      const [bx, by] = tip(second, b);
      const gap = Math.hypot(ax - bx, ay - by);
      if (gap < bestGap) {
        bestGap = gap;
        best = [a, b];
      }
    }
  }
  return best;
}

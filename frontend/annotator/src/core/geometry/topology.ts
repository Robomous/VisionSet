/**
 * Polygon topology: simplicity, area, simplification, splitting along a chord,
 * and merging two polygons that share an edge.
 *
 * Pure and dependency-free. Every answer is a single simple ring or a reason:
 * nothing here produces a multipart shape or a ring with a hole, which the
 * polygon wire cannot carry, and nothing drops geometry to make an answer fit.
 *
 * Merging is a shared-boundary join only. Two polygons that overlap are refused
 * as `overlapping` rather than unioned: an overlap union needs a full clipping
 * algorithm, and a half-right one would silently lose area.
 */

import type { Point, PolygonGeometry } from "../types";
import { MIN_POLYGON_POINTS, polygonContains } from "./polygon";
import { accepted, refusedWith, type Outcome } from "./precision";
import { closestPointOnSegment, distance } from "./primitives";
import { simplified } from "./simplify";

/** How far apart two vertices may be and still be one shared vertex in a merge. */
export const DEFAULT_MERGE_TOLERANCE = 0.5;

/** Pixels within which a point counts as on a boundary even at zero tolerance: float noise. */
const BOUNDARY_EPSILON = 1e-7;

/** Twice the signed area by the shoelace formula; positive is clockwise on screen (y down). */
function doubledArea(points: readonly Point[]): number {
  let sum = 0;
  for (let at = 0; at < points.length; at += 1) {
    const [x1, y1] = points[at];
    const [x2, y2] = points[(at + 1) % points.length];
    sum += x1 * y2 - x2 * y1;
  }
  return sum;
}

export function polygonArea(points: readonly Point[]): number {
  return Math.abs(doubledArea(points)) / 2;
}

function orientation(a: Point, b: Point, c: Point): number {
  return Math.sign((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]));
}

function onSegment(a: Point, b: Point, p: Point): boolean {
  return (
    Math.min(a[0], b[0]) <= p[0] &&
    p[0] <= Math.max(a[0], b[0]) &&
    Math.min(a[1], b[1]) <= p[1] &&
    p[1] <= Math.max(a[1], b[1])
  );
}

/** Whether two closed segments share any point, touching included. */
export function segmentsIntersect(p1: Point, p2: Point, q1: Point, q2: Point): boolean {
  const o1 = orientation(p1, p2, q1);
  const o2 = orientation(p1, p2, q2);
  const o3 = orientation(q1, q2, p1);
  const o4 = orientation(q1, q2, p2);
  if (o1 !== o2 && o3 !== o4) return true;
  if (o1 === 0 && onSegment(p1, p2, q1)) return true;
  if (o2 === 0 && onSegment(p1, p2, q2)) return true;
  if (o3 === 0 && onSegment(q1, q2, p1)) return true;
  if (o4 === 0 && onSegment(q1, q2, p2)) return true;
  return false;
}

/** Whether two segments cross at a single point interior to both. */
function properlyCross(p1: Point, p2: Point, q1: Point, q2: Point): boolean {
  const o1 = orientation(p1, p2, q1);
  const o2 = orientation(p1, p2, q2);
  const o3 = orientation(q1, q2, p1);
  const o4 = orientation(q1, q2, p2);
  return o1 * o2 < 0 && o3 * o4 < 0;
}

/**
 * Whether the ring is a simple polygon: at least three finite vertices, no
 * zero-length edge, no edge doubling back on its neighbour, no two other edges
 * touching, and a non-zero area.
 */
export function isSimplePolygon(points: readonly Point[]): boolean {
  const count = points.length;
  if (count < MIN_POLYGON_POINTS) return false;
  if (!points.every(([x, y]) => Number.isFinite(x) && Number.isFinite(y))) return false;
  for (let at = 0; at < count; at += 1) {
    const a = points[at];
    const b = points[(at + 1) % count];
    const c = points[(at + 2) % count];
    if (a[0] === b[0] && a[1] === b[1]) return false;
    const folds =
      orientation(a, b, c) === 0 && (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) < 0;
    if (folds) return false;
  }
  for (let i = 0; i < count; i += 1) {
    for (let j = i + 2; j < count; j += 1) {
      if (i === 0 && j === count - 1) continue;
      if (segmentsIntersect(points[i], points[(i + 1) % count], points[j], points[(j + 1) % count])) return false;
    }
  }
  return doubledArea(points) !== 0;
}

export interface SimplifyPreview {
  readonly geometry: PolygonGeometry;
  readonly before: number;
  readonly after: number;
}

/**
 * The polygon reduced by Douglas-Peucker at `tolerance` pixels, the ring closed
 * on its first vertex so only that one is pinned. Refused when the result would
 * have fewer than three vertices, would cross itself, or removes nothing.
 */
export function simplifiedPolygon(polygon: PolygonGeometry, tolerance: number): Outcome<SimplifyPreview> {
  if (!Number.isFinite(tolerance) || tolerance <= 0) return refusedWith("invalid-tolerance");
  const points = polygon.points;
  if (!isSimplePolygon(points)) return refusedWith("self-intersecting");
  const kept = simplified([...points, points[0]], tolerance).slice(0, -1);
  if (kept.length < MIN_POLYGON_POINTS) return refusedWith("too-few-vertices");
  if (kept.length === points.length) return refusedWith("unchanged");
  if (!isSimplePolygon(kept)) return refusedWith("self-intersecting");
  return accepted({ geometry: { type: "polygon", points: kept }, before: points.length, after: kept.length });
}

/**
 * The polygon cut along the chord between vertices `first` and `second` into two
 * simple polygons that both keep the chord's ends. The first answer runs from the
 * lower index to the higher, the second the rest of the way round, so the two
 * areas sum to the original's. Refused for adjacent vertices, a self-crossing
 * input, or a chord that touches the boundary anywhere but its ends or leaves
 * the polygon.
 */
export function splitPolygon(
  polygon: PolygonGeometry,
  first: number,
  second: number,
): Outcome<readonly [PolygonGeometry, PolygonGeometry]> {
  const points = polygon.points;
  const count = points.length;
  const valid = (index: number) => Number.isInteger(index) && index >= 0 && index < count;
  if (!valid(first) || !valid(second) || first === second) return refusedWith("invalid-vertex");
  const low = Math.min(first, second);
  const high = Math.max(first, second);
  if (high - low === 1 || (low === 0 && high === count - 1)) return refusedWith("adjacent-vertices");
  if (!isSimplePolygon(points)) return refusedWith("self-intersecting");
  const a = points[low];
  const b = points[high];
  for (let at = 0; at < count; at += 1) {
    const next = (at + 1) % count;
    if (at === low || at === high || next === low || next === high) continue;
    if (segmentsIntersect(a, b, points[at], points[next])) return refusedWith("chord-outside");
  }
  for (let at = 0; at < count; at += 1) {
    if (at !== low && at !== high && orientation(a, b, points[at]) === 0 && onSegment(a, b, points[at])) {
      return refusedWith("chord-outside");
    }
  }
  const middle: Point = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
  if (!polygonContains(polygon, middle)) return refusedWith("chord-outside");
  const one = points.slice(low, high + 1);
  const other = [...points.slice(high), ...points.slice(0, low + 1)];
  if (!isSimplePolygon(one) || !isSimplePolygon(other)) return refusedWith("chord-outside");
  return accepted([
    { type: "polygon", points: one },
    { type: "polygon", points: other },
  ]);
}

/**
 * `ring` with every vertex of `other` that lies on one of its edges, away from
 * its own vertices, inserted in order along that edge — so an edge `other`
 * shares only in part becomes a run of whole shared edges.
 */
function refined(ring: readonly Point[], other: readonly Point[], tolerance: number): Point[] {
  const out: Point[] = [];
  for (let at = 0; at < ring.length; at += 1) {
    const a = ring[at];
    const b = ring[(at + 1) % ring.length];
    out.push(a);
    const length = distance(a, b);
    const inserts = other
      .filter((p) => distance(p, a) > tolerance && distance(p, b) > tolerance && distance(p, closestPointOnSegment(p, a, b)) <= tolerance)
      .map((p) => ({ p, t: length === 0 ? 0 : distance(a, closestPointOnSegment(p, a, b)) / length }))
      .sort((x, y) => x.t - y.t);
    for (const { p } of inserts) out.push(p);
  }
  return out;
}

function matchOf(point: Point, ring: readonly Point[], tolerance: number): number {
  let best = -1;
  let bestDistance = Infinity;
  for (let at = 0; at < ring.length; at += 1) {
    const away = distance(point, ring[at]);
    if (away <= tolerance && away < bestDistance) {
      best = at;
      bestDistance = away;
    }
  }
  return best;
}

function strictlyInside(point: Point, ring: readonly Point[], tolerance: number): boolean {
  const margin = Math.max(tolerance, BOUNDARY_EPSILON);
  if (!polygonContains({ type: "polygon", points: ring }, point)) return false;
  for (let at = 0; at < ring.length; at += 1) {
    if (distance(point, closestPointOnSegment(point, ring[at], ring[(at + 1) % ring.length])) <= margin) return false;
  }
  return true;
}

/** Two boundaries crossing properly, or a vertex or edge midpoint of one strictly inside the other. */
function interiorsOverlap(a: readonly Point[], b: readonly Point[], tolerance: number): boolean {
  for (let i = 0; i < a.length; i += 1) {
    for (let j = 0; j < b.length; j += 1) {
      if (properlyCross(a[i], a[(i + 1) % a.length], b[j], b[(j + 1) % b.length])) return true;
    }
  }
  const probes = (ring: readonly Point[]): Point[] =>
    ring.flatMap((p, at) => {
      const q = ring[(at + 1) % ring.length];
      return [p, [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2] as Point];
    });
  return probes(a).some((p) => strictlyInside(p, b, tolerance)) || probes(b).some((p) => strictlyInside(p, a, tolerance));
}

/**
 * The two polygons as one, when they meet along one contiguous run of shared
 * edges (vertices within `tolerance` count as one, and an edge shared only in
 * part counts). The answer keeps `first`'s coordinates where the two meet and
 * walks `first`'s ring direction.
 *
 * Refused as `disjoint` when they share no edge and do not overlap (the union
 * would be two parts), `overlapping` when their interiors overlap, and
 * `would-have-hole` when they meet along two separate runs or also touch at a
 * point, which would enclose a hole.
 */
export function mergedPolygons(
  first: PolygonGeometry,
  second: PolygonGeometry,
  tolerance: number = DEFAULT_MERGE_TOLERANCE,
): Outcome<PolygonGeometry> {
  if (!Number.isFinite(tolerance) || tolerance < 0) return refusedWith("invalid-tolerance");
  if (!isSimplePolygon(first.points) || !isSimplePolygon(second.points)) return refusedWith("self-intersecting");
  const sign = Math.sign(doubledArea(first.points));
  const a0 = first.points;
  const b0 = Math.sign(doubledArea(second.points)) === sign ? second.points : [...second.points].reverse();
  const a = refined(a0, b0, tolerance);
  const b = refined(b0, a0, tolerance);
  const n = a.length;
  const m = b.length;
  const match = a.map((point) => matchOf(point, b, tolerance));
  const shared = a.map((_, at) => {
    const here = match[at];
    const next = match[(at + 1) % n];
    return here >= 0 && next >= 0 && next === (here - 1 + m) % m;
  });
  // Same ring direction, so an edge both walk the same way has both interiors on one side.
  const coincident = a.some((_, at) => {
    const here = match[at];
    const next = match[(at + 1) % n];
    return here >= 0 && next >= 0 && next === (here + 1) % m;
  });
  if (coincident || interiorsOverlap(a0, b0, tolerance)) return refusedWith("overlapping");
  const sharedCount = shared.filter(Boolean).length;
  if (sharedCount === 0) return refusedWith("disjoint");
  if (sharedCount === n) return refusedWith("overlapping");
  const starts = shared.filter((isShared, at) => isShared && !shared[(at - 1 + n) % n]);
  if (starts.length !== 1) return refusedWith("would-have-hole");
  const start = shared.findIndex((isShared, at) => isShared && !shared[(at - 1 + n) % n]);
  const end = (start + shared.slice(start).concat(shared.slice(0, start)).findIndex((isShared) => !isShared)) % n;
  const ring: Point[] = [];
  for (let at = end; ; at = (at + 1) % n) {
    ring.push(a[at]);
    if (at === start) break;
  }
  const from = match[start];
  const to = match[end];
  for (let at = (from + 1) % m; at !== to; at = (at + 1) % m) ring.push(b[at]);
  if (!isSimplePolygon(ring)) return refusedWith("would-have-hole");
  return accepted({ type: "polygon", points: ring });
}

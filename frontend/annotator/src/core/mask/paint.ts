/**
 * Raster edits on a {@link BinaryMask}, in the asset's native pixels.
 *
 * Every function writes `target.mask` **in place** and answers the extent of
 * the pixels it actually changed, or `null` when it changed none. A pixel is
 * covered when its centre `(x + 0.5, y + 0.5)` lies inside the shape, so a
 * brush means the same thing at every zoom. Shapes are clipped to the raster;
 * non-finite input changes nothing.
 */

import type { Extent } from "../capabilities/authoring";
import type { Point } from "../types";
import type { BinaryMask } from "./binaryMask";

export type PaintMode = "add" | "erase";

export const MIN_BRUSH_DIAMETER = 1;
export const MAX_BRUSH_DIAMETER = 1024;

export class MaskEditError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "MaskEditError";
  }
}

/** The brush diameter actually used: clamped into `[MIN, MAX]`, `null` when not a number. */
export function brushDiameter(diameter: number): number | null {
  if (!Number.isFinite(diameter)) return null;
  return Math.min(MAX_BRUSH_DIAMETER, Math.max(MIN_BRUSH_DIAMETER, diameter));
}

class Changes {
  x0 = Infinity;
  y0 = Infinity;
  x1 = -Infinity;
  y1 = -Infinity;

  constructor(
    private readonly target: BinaryMask,
    private readonly value: 0 | 1,
  ) {}

  fill(y: number, first: number, last: number): void {
    const { width } = this.target;
    const data = this.target.mask;
    const base = y * width;
    for (let x = first; x <= last; x += 1) {
      if (data[base + x] !== this.value) {
        data[base + x] = this.value;
        if (x < this.x0) this.x0 = x;
        if (x > this.x1) this.x1 = x;
        if (y < this.y0) this.y0 = y;
        if (y > this.y1) this.y1 = y;
      }
    }
  }

  span(y: number, lo: number, hi: number): void {
    const first = Math.max(0, Math.ceil(lo - 0.5));
    const last = Math.min(this.target.width - 1, Math.floor(hi - 0.5));
    if (first <= last) this.fill(y, first, last);
  }

  extent(): Extent | null {
    if (this.x0 === Infinity) return null;
    return { x: this.x0, y: this.y0, width: this.x1 - this.x0 + 1, height: this.y1 - this.y0 + 1 };
  }
}

function valueOf(mode: PaintMode): 0 | 1 {
  return mode === "add" ? 1 : 0;
}

function finitePoint(point: Point): boolean {
  return Number.isFinite(point[0]) && Number.isFinite(point[1]);
}

type Interval = readonly [number, number] | null;

function slab(coefficient: number, offset: number, lo: number, hi: number): Interval {
  if (coefficient === 0) return offset >= lo && offset <= hi ? [-Infinity, Infinity] : null;
  const a = (lo - offset) / coefficient;
  const b = (hi - offset) / coefficient;
  return a <= b ? [a, b] : [b, a];
}

function intersect(a: Interval, b: Interval): Interval {
  if (a === null || b === null) return null;
  const lo = Math.max(a[0], b[0]);
  const hi = Math.min(a[1], b[1]);
  return lo <= hi ? [lo, hi] : null;
}

function discRow(center: Point, radius: number, yc: number): Interval {
  const dy = yc - center[1];
  if (Math.abs(dy) > radius) return null;
  const half = Math.sqrt(radius * radius - dy * dy);
  return [center[0] - half, center[0] + half];
}

/**
 * A round brush swept from `from` to `to`: every pixel whose centre is within
 * half the diameter of the segment, so consecutive pointer samples leave no
 * gap. The pixels holding either end are always covered, so the smallest brush
 * still marks the pixel under the pointer.
 */
export function paintSegment(
  target: BinaryMask,
  from: Point,
  to: Point,
  diameter: number,
  mode: PaintMode,
): Extent | null {
  const size = brushDiameter(diameter);
  if (size === null || !finitePoint(from) || !finitePoint(to)) return null;
  const radius = size / 2;
  const changes = new Changes(target, valueOf(mode));
  const dx = to[0] - from[0];
  const dy = to[1] - from[1];
  const length = Math.hypot(dx, dy);
  const ux = length > 0 ? dx / length : 0;
  const uy = length > 0 ? dy / length : 0;
  const top = Math.max(0, Math.ceil(Math.min(from[1], to[1]) - radius - 0.5));
  const bottom = Math.min(target.height - 1, Math.floor(Math.max(from[1], to[1]) + radius - 0.5));
  for (let y = top; y <= bottom; y += 1) {
    const yc = y + 0.5;
    let lo = Infinity;
    let hi = -Infinity;
    const pieces: Interval[] = [discRow(from, radius, yc), discRow(to, radius, yc)];
    if (length > 0) {
      const ry = yc - from[1];
      const along = slab(ux, -from[0] * ux + ry * uy, 0, length);
      const across = slab(-uy, from[0] * uy + ry * ux, -radius, radius);
      pieces.push(intersect(along, across));
    }
    for (const piece of pieces) {
      if (piece === null) continue;
      lo = Math.min(lo, piece[0]);
      hi = Math.max(hi, piece[1]);
    }
    if (lo <= hi) changes.span(y, lo, hi);
  }
  for (const [px, py] of [from, to]) {
    const x = Math.floor(px);
    const y = Math.floor(py);
    if (x >= 0 && y >= 0 && x < target.width && y < target.height) changes.fill(y, x, x);
  }
  return changes.extent();
}

/** One dab of a round brush. */
export function paintDisc(target: BinaryMask, at: Point, diameter: number, mode: PaintMode): Extent | null {
  return paintSegment(target, at, at, diameter, mode);
}

/** A polygon region, even-odd, by pixel centres. Fewer than three finite vertices change nothing. */
export function paintPolygon(target: BinaryMask, points: readonly Point[], mode: PaintMode): Extent | null {
  if (points.length < 3 || !points.every(finitePoint)) return null;
  const changes = new Changes(target, valueOf(mode));
  let minY = Infinity;
  let maxY = -Infinity;
  for (const [, y] of points) {
    minY = Math.min(minY, y);
    maxY = Math.max(maxY, y);
  }
  const top = Math.max(0, Math.ceil(minY - 0.5));
  const bottom = Math.min(target.height - 1, Math.floor(maxY - 0.5));
  const crossings: number[] = [];
  for (let y = top; y <= bottom; y += 1) {
    const yc = y + 0.5;
    crossings.length = 0;
    for (let i = 0; i < points.length; i += 1) {
      const [ax, ay] = points[i]!;
      const [bx, by] = points[(i + 1) % points.length]!;
      if (ay <= yc !== by <= yc) crossings.push(ax + ((yc - ay) / (by - ay)) * (bx - ax));
    }
    crossings.sort((a, b) => a - b);
    for (let i = 0; i + 1 < crossings.length; i += 2) {
      const first = Math.max(0, Math.ceil(crossings[i]! - 0.5));
      const last = Math.min(target.width - 1, Math.ceil(crossings[i + 1]! - 0.5) - 1);
      if (first <= last) changes.fill(y, first, last);
    }
  }
  return changes.extent();
}

/** An axis-aligned rectangle region. */
export function paintRect(target: BinaryMask, rect: Extent, mode: PaintMode): Extent | null {
  const { x, y, width, height } = rect;
  return paintPolygon(
    target,
    [
      [x, y],
      [x + width, y],
      [x + width, y + height],
      [x, y + height],
    ],
    mode,
  );
}

/** Every lit pixel of `region`, added to or erased from `target`. Both must be the same size. */
export function paintMask(target: BinaryMask, region: BinaryMask, mode: PaintMode): Extent | null {
  if (region.width !== target.width || region.height !== target.height) {
    throw new MaskEditError(
      `a ${region.width} by ${region.height} region cannot be painted into a ${target.width} by ${target.height} mask`,
    );
  }
  const changes = new Changes(target, valueOf(mode));
  const { width, height } = target;
  for (let y = 0; y < height; y += 1) {
    const base = y * width;
    for (let x = 0; x < width; x += 1) {
      if (region.mask[base + x] === 1) changes.fill(y, x, x);
    }
  }
  return changes.extent();
}

/** The smallest extent holding both, either of which may be `null`. */
export function unionExtent(a: Extent | null, b: Extent | null): Extent | null {
  if (a === null) return b;
  if (b === null) return a;
  const x = Math.min(a.x, b.x);
  const y = Math.min(a.y, b.y);
  return {
    x,
    y,
    width: Math.max(a.x + a.width, b.x + b.width) - x,
    height: Math.max(a.y + a.height, b.y + b.height) - y,
  };
}

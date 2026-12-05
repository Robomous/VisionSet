/**
 * Pixel-accurate picking of masks, without decoding a raster.
 *
 * A mask is indexed once per counts string — its runs' cumulative ends and its
 * foreground extent — and a hit is an extent test then a binary search over the
 * runs. `MaskCache` keeps those indexes, and the rasters a renderer asks for,
 * keyed by size and counts and bounded, so a repaint or a pointer move never
 * decodes the same mask twice.
 */

import type { Extent } from "../capabilities/authoring";
import type { MaskGeometry, Point } from "../types";
import type { BinaryMask } from "./binaryMask";
import type { MaskAnnotation, MaskDocument } from "./maskDocument";
import { MaskEncodingError, decodeMaskCounts, rasterOfRuns } from "./rle";

export interface MaskIndex {
  readonly height: number;
  readonly width: number;
  /** `ends[i]` is the column-major index one past run `i`. */
  readonly ends: Float64Array;
  /** The foreground's extent, or `null` when the mask is empty. */
  readonly bounds: Extent | null;
  readonly area: number;
}

/** The index of a mask; throws `MaskEncodingError` when its counts do not decode. */
export function indexMask(geometry: MaskGeometry): MaskIndex {
  const [height, width] = geometry.size;
  const runs = decodeMaskCounts(geometry.counts, height, width);
  const ends = new Float64Array(runs.length);
  let x0 = Infinity;
  let y0 = Infinity;
  let x1 = -Infinity;
  let y1 = -Infinity;
  let area = 0;
  let start = 0;
  for (let i = 0; i < runs.length; i += 1) {
    const end = start + runs[i]!;
    ends[i] = end;
    if (i % 2 === 1 && end > start) {
      area += end - start;
      const firstColumn = Math.floor(start / height);
      const lastColumn = Math.floor((end - 1) / height);
      const firstRow = firstColumn === lastColumn ? start - firstColumn * height : 0;
      const lastRow = firstColumn === lastColumn ? end - 1 - lastColumn * height : height - 1;
      x0 = Math.min(x0, firstColumn);
      x1 = Math.max(x1, lastColumn);
      y0 = Math.min(y0, firstRow);
      y1 = Math.max(y1, lastRow);
    }
    start = end;
  }
  const bounds = x0 === Infinity ? null : { x: x0, y: y0, width: x1 - x0 + 1, height: y1 - y0 + 1 };
  return { height, width, ends, bounds, area };
}

/** Whether the pixel holding `at` is lit. Outside the mask, or non-finite, is a miss. */
export function indexContains(index: MaskIndex, at: Point): boolean {
  if (!Number.isFinite(at[0]) || !Number.isFinite(at[1]) || index.bounds === null) return false;
  const x = Math.floor(at[0]);
  const y = Math.floor(at[1]);
  const { bounds } = index;
  if (x < bounds.x || y < bounds.y || x >= bounds.x + bounds.width || y >= bounds.y + bounds.height) {
    return false;
  }
  const pixel = x * index.height + y;
  let lo = 0;
  let hi = index.ends.length - 1;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (index.ends[mid]! > pixel) hi = mid;
    else lo = mid + 1;
  }
  return lo % 2 === 1;
}

export interface MaskCacheOptions {
  /** Most indexes kept. */
  readonly maxIndexes?: number;
  /** Most raster bytes kept, one byte per pixel. */
  readonly maxRasterBytes?: number;
}

function keyOf(geometry: MaskGeometry): string {
  return `${geometry.size[0]}x${geometry.size[1]}:${geometry.counts}`;
}

/** Least-recently-used indexes and rasters of masks. Rasters handed out are shared: never write to them. */
export class MaskCache {
  private readonly indexes = new Map<string, MaskIndex>();
  private readonly rasters = new Map<string, BinaryMask>();
  private rasterBytes = 0;
  private readonly maxIndexes: number;
  private readonly maxRasterBytes: number;

  constructor(options: MaskCacheOptions = {}) {
    this.maxIndexes = Math.max(1, options.maxIndexes ?? 512);
    this.maxRasterBytes = Math.max(0, options.maxRasterBytes ?? 128 * 1024 * 1024);
  }

  index(geometry: MaskGeometry): MaskIndex {
    const key = keyOf(geometry);
    let found = this.indexes.get(key);
    if (found === undefined) found = indexMask(geometry);
    else this.indexes.delete(key);
    this.indexes.set(key, found);
    while (this.indexes.size > this.maxIndexes) this.indexes.delete(this.indexes.keys().next().value!);
    return found;
  }

  raster(geometry: MaskGeometry): BinaryMask {
    const key = keyOf(geometry);
    const cached = this.rasters.get(key);
    if (cached !== undefined) {
      this.rasters.delete(key);
      this.rasters.set(key, cached);
      return cached;
    }
    const [height, width] = geometry.size;
    const raster = rasterOfRuns(decodeMaskCounts(geometry.counts, height, width), height, width);
    this.rasters.set(key, raster);
    this.rasterBytes += raster.mask.length;
    for (const [oldest, value] of this.rasters) {
      if (this.rasterBytes <= this.maxRasterBytes || oldest === key) break;
      this.rasters.delete(oldest);
      this.rasterBytes -= value.mask.length;
    }
    return raster;
  }
}

/** Whether a mask covers the pixel holding `at`. A mask whose counts do not decode is never hit. */
export function maskContains(geometry: MaskGeometry, at: Point, cache: MaskCache = new MaskCache()): boolean {
  try {
    return indexContains(cache.index(geometry), at);
  } catch (error) {
    if (error instanceof MaskEncodingError) return false;
    throw error;
  }
}

/** The mask on top at `at`, the last in draw order whose pixel is lit, or `null`. */
export function topmostMaskAt(
  document: MaskDocument,
  at: Point,
  cache: MaskCache = new MaskCache(),
): MaskAnnotation | null {
  const masks = [...document.annotations.values()];
  for (let i = masks.length - 1; i >= 0; i -= 1) {
    if (maskContains(masks[i]!.geometry, at, cache)) return masks[i]!;
  }
  return null;
}

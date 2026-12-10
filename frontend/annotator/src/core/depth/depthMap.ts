/**
 * How a metric depth map is read and drawn: metres along the camera's forward (z)
 * axis on the asset's own pixel grid, `NaN` where a pixel has no measurement.
 *
 * Valid depth is coloured through viridis, which is perceptually uniform and
 * readable with the common colour-vision deficiencies. An invalid pixel never
 * enters the ramp: it is drawn as a neutral hatch, a colour viridis never takes,
 * and left clear between the hatch's lines.
 */

import { rampAt } from "../pointcloud/ramp";

type Rgb = readonly [number, number, number];

/** A depth map's samples: `width * height` metres, row-major, `NaN` for no measurement. */
export interface DepthRaster {
  readonly width: number;
  readonly height: number;
  readonly values: Float32Array;
}

/** The metres the ramp's two ends stand for. */
export interface DepthRange {
  readonly low: number;
  readonly high: number;
}

/** Viridis in ten even stops. */
export const DEPTH_RAMP: readonly Rgb[] = [
  [68, 1, 84],
  [72, 40, 120],
  [62, 74, 137],
  [49, 104, 142],
  [38, 130, 142],
  [31, 158, 137],
  [53, 183, 121],
  [109, 205, 89],
  [180, 222, 44],
  [253, 231, 37],
];

export const DEPTH_LUT_SIZE = 256;

/** The hatch an invalid pixel is drawn with: a mid grey no viridis stop comes near. */
export const NO_MEASUREMENT_RGBA: readonly [number, number, number, number] = [128, 128, 128, 230];

let lut: Uint8Array | null = null;

/** `DEPTH_LUT_SIZE` colours, `r, g, b` each, from the near end of the ramp to the far end. */
export function depthLut(): Uint8Array {
  if (lut !== null) return lut;
  const table = new Uint8Array(DEPTH_LUT_SIZE * 3);
  for (let at = 0; at < DEPTH_LUT_SIZE; at += 1) {
    const [r, g, b] = rampAt(DEPTH_RAMP, at / (DEPTH_LUT_SIZE - 1));
    table[at * 3] = r;
    table[at * 3 + 1] = g;
    table[at * 3 + 2] = b;
  }
  lut = table;
  return table;
}

/**
 * The range a descriptor's minimum and maximum over valid pixels describe, or
 * `null` when the map has no valid pixel or the two cannot bound a ramp.
 */
export function depthRange(min: number | null | undefined, max: number | null | undefined): DepthRange | null {
  if (min == null || max == null) return null;
  if (!Number.isFinite(min) || !Number.isFinite(max) || min > max) return null;
  return { low: min, high: max };
}

/** Where `metres` falls on the ramp, in `[0, 1]`; `null` for no measurement. A one-value range is its middle. */
export function normaliseDepth(metres: number, range: DepthRange): number | null {
  if (!Number.isFinite(metres)) return null;
  const span = range.high - range.low;
  if (!(span > 0)) return 0.5;
  return Math.min(1, Math.max(0, (metres - range.low) / span));
}

/** What the map says at one point of the asset. */
export type DepthProbe =
  | { readonly kind: "outside" }
  | { readonly kind: "invalid"; readonly x: number; readonly y: number }
  | { readonly kind: "depth"; readonly x: number; readonly y: number; readonly metres: number };

/** The sample under an asset-pixel point, whatever the zoom: the pixel that contains it, never a blend. */
export function depthAt(raster: DepthRaster, pointX: number, pointY: number): DepthProbe {
  if (!Number.isFinite(pointX) || !Number.isFinite(pointY)) return { kind: "outside" };
  const x = Math.floor(pointX);
  const y = Math.floor(pointY);
  if (x < 0 || y < 0 || x >= raster.width || y >= raster.height) return { kind: "outside" };
  const metres = raster.values[y * raster.width + x];
  if (metres === undefined || !Number.isFinite(metres)) return { kind: "invalid", x, y };
  return { kind: "depth", x, y, metres };
}

/** The hatch's period in asset pixels, so a line stays visible when the whole picture is fitted. */
export function hatchPeriod(width: number, height: number): number {
  return Math.max(6, Math.round(Math.max(width, height) / 96));
}

/** Whether an invalid pixel lies on one of the hatch's diagonal lines. */
export function onHatch(x: number, y: number, period: number): boolean {
  const lineWidth = Math.max(2, Math.round(period / 3));
  return (x + y) % period < lineWidth;
}

/**
 * Writes the map as RGBA into `out` (`width * height * 4` bytes): valid pixels
 * opaque on the ramp, invalid ones on the hatch, clear between its lines. With
 * no range, every pixel is drawn as invalid.
 */
export function paintDepth(raster: DepthRaster, range: DepthRange | null, out: Uint8ClampedArray): void {
  const { width, height, values } = raster;
  const table = depthLut();
  const period = hatchPeriod(width, height);
  const [nr, ng, nb, na] = NO_MEASUREMENT_RGBA;
  const last = DEPTH_LUT_SIZE - 1;
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const at = y * width + x;
      const o = at * 4;
      const t = range === null ? null : normaliseDepth(values[at] ?? Number.NaN, range);
      if (t === null) {
        if (onHatch(x, y, period)) {
          out[o] = nr;
          out[o + 1] = ng;
          out[o + 2] = nb;
          out[o + 3] = na;
        } else {
          out[o] = 0;
          out[o + 1] = 0;
          out[o + 2] = 0;
          out[o + 3] = 0;
        }
        continue;
      }
      const index = Math.round(t * last) * 3;
      out[o] = table[index] ?? 0;
      out[o + 1] = table[index + 1] ?? 0;
      out[o + 2] = table[index + 2] ?? 0;
      out[o + 3] = 255;
    }
  }
}

/** The share of the asset's pixels that carry a measurement, in `[0, 1]`; 0 for an empty grid. */
export function validShare(validCount: number, width: number, height: number): number {
  const total = width * height;
  if (!(total > 0) || !Number.isFinite(validCount)) return 0;
  return Math.min(1, Math.max(0, validCount / total));
}

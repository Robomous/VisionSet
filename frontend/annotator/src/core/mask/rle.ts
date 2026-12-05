/**
 * COCO compressed RLE, byte for byte the kernel's `visionset.kernel.domain.rle`.
 *
 * A mask is read column-major — pixel `(x, y)` is at index `x * height + y` —
 * as alternating runs, background first. The canonical runs have no zero after
 * the first, so equal masks have equal runs and, through {@link encodeMaskRuns},
 * equal counts strings. `rle.test.ts` holds both directions against vectors the
 * kernel wrote (`tests/fixtures/wire_rle.json`).
 *
 * Every refusal is a {@link MaskEncodingError}. Decoding is bounded by the size
 * the caller declares, never by the string, exactly as the kernel's is.
 */

import type { BinaryMask } from "./binaryMask";
import type { MaskGeometry } from "../types";

export const MAX_MASK_SIDE = 32_768;
export const MAX_MASK_PIXELS = 100_000_000;
export const MAX_MASK_COUNTS_LENGTH = 1024 * 1024;

const FIRST_CHAR = 48;
const LAST_CHAR = FIRST_CHAR + 63;

export class MaskEncodingError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "MaskEncodingError";
  }
}

/** The pixel count of a `height x width` mask, or a {@link MaskEncodingError} why not. */
export function checkMaskSize(height: unknown, width: unknown): number {
  for (const [name, value] of [
    ["height", height],
    ["width", width],
  ] as const) {
    if (typeof value !== "number" || !Number.isInteger(value)) {
      throw new MaskEncodingError(`a mask ${name} is an integer, not ${String(value)}`);
    }
    if (value < 1) throw new MaskEncodingError(`a mask ${name} must be at least 1 pixel, not ${value}`);
    if (value > MAX_MASK_SIDE) {
      throw new MaskEncodingError(`a mask ${name} of ${value} pixels exceeds the ${MAX_MASK_SIDE}-pixel limit`);
    }
  }
  const total = (height as number) * (width as number);
  if (total > MAX_MASK_PIXELS) {
    throw new MaskEncodingError(
      `a ${String(height)} by ${String(width)} mask is ${total} pixels, over the ${MAX_MASK_PIXELS}-pixel limit`,
    );
  }
  return total;
}

function bitLength(value: number): number {
  return value === 0 ? 0 : Math.floor(Math.log2(value)) + 1;
}

/** The canonical runs a counts string spells for a `height x width` mask. */
export function decodeMaskCounts(counts: unknown, height: number, width: number): number[] {
  const total = checkMaskSize(height, width);
  if (typeof counts !== "string") throw new MaskEncodingError("mask counts are a string");
  if (counts.length > MAX_MASK_COUNTS_LENGTH) {
    throw new MaskEncodingError(
      `mask counts of ${counts.length} characters exceed the ${MAX_MASK_COUNTS_LENGTH}-character limit`,
    );
  }
  const maxGroups = Math.floor((bitLength(total) + 1) / 5) + 1;
  const raw: number[] = [];
  let covered = 0;
  let position = 0;
  while (position < counts.length) {
    let value = 0;
    let groups = 0;
    let more = true;
    while (more) {
      if (position >= counts.length) throw new MaskEncodingError("mask counts end in the middle of a value");
      const code = counts.charCodeAt(position);
      if (code < FIRST_CHAR || code > LAST_CHAR) {
        throw new MaskEncodingError(
          `mask counts hold ${JSON.stringify(counts[position])} at ${position}; only '0' through 'o' are COCO RLE characters`,
        );
      }
      const group = code - FIRST_CHAR;
      value += (group & 0x1f) * 2 ** (5 * groups);
      more = (group & 0x20) !== 0;
      position += 1;
      groups += 1;
      if (groups > maxGroups) {
        throw new MaskEncodingError(
          `a mask counts value runs past ${maxGroups} groups, more than a ${height} by ${width} mask can need`,
        );
      }
      if (!more && (group & 0x10) !== 0) value -= 2 ** (5 * groups);
    }
    if (raw.length > 2) value += raw[raw.length - 2]!;
    if (value < 0) throw new MaskEncodingError(`mask run ${raw.length} is negative (${value})`);
    covered += value;
    if (covered > total) {
      throw new MaskEncodingError(`mask runs cover more than the ${total} pixels of a ${height} by ${width} mask`);
    }
    raw.push(value);
  }
  if (covered !== total) {
    throw new MaskEncodingError(`mask runs cover ${covered} pixels and a ${height} by ${width} mask has ${total}`);
  }
  return merged(raw);
}

/** The COCO counts string for canonical runs. */
export function encodeMaskRuns(runs: readonly number[]): string {
  let out = "";
  for (let index = 0; index < runs.length; index += 1) {
    let value = index > 2 ? runs[index]! - runs[index - 2]! : runs[index]!;
    let more = true;
    while (more) {
      let group = value & 0x1f;
      value >>= 5;
      more = (group & 0x10) !== 0 ? value !== -1 : value !== 0;
      if (more) group |= 0x20;
      out += String.fromCharCode(group + FIRST_CHAR);
    }
  }
  return out;
}

function merged(runs: readonly number[]): number[] {
  const out: number[] = [];
  let colour = 0;
  for (const run of runs) {
    if (run) {
      if (out.length > 0 && (out.length - 1) % 2 === colour) out[out.length - 1] += run;
      else {
        if (out.length === 0 && colour === 1) out.push(0);
        out.push(run);
      }
    }
    colour ^= 1;
  }
  return out;
}

/** The canonical runs of a row-major raster, read column-major. */
export function runsOfMask(mask: BinaryMask): number[] {
  const { width, height } = mask;
  const data = mask.mask;
  const runs: number[] = [];
  let colour = 0;
  let length = 0;
  for (let x = 0; x < width; x += 1) {
    for (let index = x; index < width * height; index += width) {
      const lit = data[index] !== 0 ? 1 : 0;
      if (lit === colour) length += 1;
      else {
        runs.push(length);
        colour = lit;
        length = 1;
      }
    }
  }
  runs.push(length);
  return runs;
}

function requireRaster(mask: BinaryMask): void {
  const total = checkMaskSize(mask.height, mask.width);
  if (!(mask.mask instanceof Uint8Array) || mask.mask.length !== total) {
    throw new MaskEncodingError(`a ${mask.height} by ${mask.width} raster needs ${total} bytes`);
  }
}

/** The mask geometry of a raster, with canonical counts the kernel stores unchanged. */
export function encodeMask(mask: BinaryMask): MaskGeometry {
  requireRaster(mask);
  const counts = encodeMaskRuns(runsOfMask(mask));
  if (counts.length > MAX_MASK_COUNTS_LENGTH) {
    throw new MaskEncodingError(
      `the counts of this mask are ${counts.length} characters, over the ${MAX_MASK_COUNTS_LENGTH}-character limit`,
    );
  }
  return { type: "mask", size: [mask.height, mask.width], counts };
}

/** A fresh row-major raster of `runs` for a `height x width` mask. */
export function rasterOfRuns(runs: readonly number[], height: number, width: number): BinaryMask {
  const data = new Uint8Array(height * width);
  let start = 0;
  for (let index = 0; index < runs.length; index += 1) {
    const end = start + runs[index]!;
    if (index % 2 === 1) {
      for (let at = start; at < end; at += 1) {
        const x = Math.floor(at / height);
        data[(at - x * height) * width + x] = 1;
      }
    }
    start = end;
  }
  return { width, height, mask: data };
}

/** A fresh, writable row-major raster of a mask geometry. */
export function decodeMask(geometry: Pick<MaskGeometry, "size" | "counts">): BinaryMask {
  const [height, width] = geometry.size;
  return rasterOfRuns(decodeMaskCounts(geometry.counts, height, width), height, width);
}

/** A mask of `height x width` holding nothing. */
export function emptyMaskGeometry(height: number, width: number): MaskGeometry {
  const total = checkMaskSize(height, width);
  return { type: "mask", size: [height, width], counts: encodeMaskRuns([total]) };
}

/** How many foreground pixels the runs hold. */
export function runsArea(runs: readonly number[]): number {
  let area = 0;
  for (let index = 1; index < runs.length; index += 2) area += runs[index]!;
  return area;
}

/** Whether a mask geometry holds no foreground pixel. */
export function isMaskEmpty(geometry: MaskGeometry): boolean {
  const [height, width] = geometry.size;
  return runsArea(decodeMaskCounts(geometry.counts, height, width)) === 0;
}

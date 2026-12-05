/**
 * A mask as RGBA bytes, ready for an adapter to blit.
 *
 * The buffer is `width * height * 4` bytes, row-major, straight (not
 * premultiplied) alpha — the layout an `ImageData` takes — and nothing here
 * names the DOM type. A lit pixel gets the colour at `opacity`, an unlit one is
 * fully transparent. Given a `region`, only that rectangle is rewritten, so a
 * stroke repaints what it touched rather than the whole frame.
 */

import type { Extent } from "../capabilities/authoring";
import type { BinaryMask } from "./binaryMask";

export type Rgb = readonly [red: number, green: number, blue: number];

/** `#rgb` or `#rrggbb`, case-insensitive, or `null` for anything else. */
export function parseHexColor(value: string | null | undefined): Rgb | null {
  if (typeof value !== "string") return null;
  const short = /^#([0-9a-f])([0-9a-f])([0-9a-f])$/i.exec(value);
  if (short) return [parseInt(short[1]! + short[1]!, 16), parseInt(short[2]! + short[2]!, 16), parseInt(short[3]! + short[3]!, 16)];
  const long = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(value);
  if (long) return [parseInt(long[1]!, 16), parseInt(long[2]!, 16), parseInt(long[3]!, 16)];
  return null;
}

/**
 * Write `mask` into `into` (allocated when absent) and return it. `opacity` is
 * clamped into `[0, 1]`; a non-finite one is treated as 0.
 */
export function maskOverlay(
  mask: BinaryMask,
  color: Rgb,
  opacity: number,
  options: { readonly into?: Uint8ClampedArray; readonly region?: Extent | null } = {},
): Uint8ClampedArray {
  const { width, height } = mask;
  const buffer = options.into ?? new Uint8ClampedArray(width * height * 4);
  if (buffer.length !== width * height * 4) {
    throw new RangeError(`an overlay of ${width} by ${height} needs ${width * height * 4} bytes, not ${buffer.length}`);
  }
  const alpha = Math.round((Number.isFinite(opacity) ? Math.min(1, Math.max(0, opacity)) : 0) * 255);
  const region = options.region ?? { x: 0, y: 0, width, height };
  const x0 = Math.max(0, Math.floor(region.x));
  const y0 = Math.max(0, Math.floor(region.y));
  const x1 = Math.min(width, Math.ceil(region.x + region.width));
  const y1 = Math.min(height, Math.ceil(region.y + region.height));
  const [red, green, blue] = color;
  for (let y = y0; y < y1; y += 1) {
    for (let x = x0; x < x1; x += 1) {
      const pixel = y * width + x;
      const at = pixel * 4;
      if (mask.mask[pixel] === 1) {
        buffer[at] = red;
        buffer[at + 1] = green;
        buffer[at + 2] = blue;
        buffer[at + 3] = alpha;
      } else {
        buffer[at] = 0;
        buffer[at + 1] = 0;
        buffer[at + 2] = 0;
        buffer[at + 3] = 0;
      }
    }
  }
  return buffer;
}

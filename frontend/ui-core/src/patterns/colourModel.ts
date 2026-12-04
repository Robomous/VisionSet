/**
 * The class colour picker's arithmetic, apart from how it is drawn: a colour
 * as hue, saturation and value (what the picker's square and strip move), and
 * as the three ways it is written — hex, RGB and HSL — read back leniently,
 * so whatever a person pastes (`#2c68f6`, `rgb(44 104 246)`, `216, 92%, 57%`)
 * lands. A class colour is always written `#RRGGBB`: the schema takes alpha,
 * but the canvas sets its own transparency, so the picker offers none.
 */

export type Hsv = { readonly h: number; readonly s: number; readonly v: number };

export type ColourFormat = "hex" | "rgb" | "hsl";

export const COLOUR_FORMATS: readonly ColourFormat[] = ["hex", "rgb", "hsl"];

export const FORMAT_LABEL: Record<ColourFormat, string> = { hex: "Hex", rgb: "RGB", hsl: "HSL" };

export const clamp = (value: number, low: number, high: number): number => Math.min(high, Math.max(low, value));

function channels(hex: string): readonly [number, number, number] {
  const value = Number.parseInt(hex.slice(1, 7), 16);
  return [(value >> 16) & 255, (value >> 8) & 255, value & 255];
}

function toHex(r: number, g: number, b: number): string {
  const part = (n: number): string => Math.round(clamp(n, 0, 255)).toString(16).padStart(2, "0");
  return `#${part(r)}${part(g)}${part(b)}`.toUpperCase();
}

export function hexToHsv(hex: string): Hsv {
  const [r, g, b] = channels(hex).map((n) => n / 255) as [number, number, number];
  const max = Math.max(r, g, b);
  const delta = max - Math.min(r, g, b);
  let h = 0;
  if (delta !== 0) {
    if (max === r) h = ((g - b) / delta) % 6;
    else if (max === g) h = (b - r) / delta + 2;
    else h = (r - g) / delta + 4;
  }
  return { h: (h * 60 + 360) % 360, s: max === 0 ? 0 : (delta / max) * 100, v: max * 100 };
}

export function hsvToHex({ h, s, v }: Hsv): string {
  const f = (n: number): number => {
    const k = (n + h / 60) % 6;
    return (v / 100) * (1 - (s / 100) * Math.max(0, Math.min(k, 4 - k, 1))) * 255;
  };
  return toHex(f(5), f(3), f(1));
}

/** HSL in degrees and percents, rounded as a person reads them. */
function hexToHsl(hex: string): readonly [number, number, number] {
  const [r, g, b] = channels(hex).map((n) => n / 255) as [number, number, number];
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const l = (max + min) / 2;
  const delta = max - min;
  const s = delta === 0 ? 0 : delta / (1 - Math.abs(2 * l - 1));
  const { h } = hexToHsv(hex);
  return [Math.round(h), Math.round(s * 100), Math.round(l * 100)];
}

function hslToHex(h: number, s: number, l: number): string {
  const sat = clamp(s, 0, 100) / 100;
  const light = clamp(l, 0, 100) / 100;
  const a = sat * Math.min(light, 1 - light);
  const f = (n: number): number => {
    const k = (n + ((h % 360) + 360) % 360 / 30) % 12;
    return (light - a * Math.max(-1, Math.min(k - 3, 9 - k, 1))) * 255;
  };
  return toHex(f(0), f(8), f(4));
}

/** The colour as the field shows it in `format`: `D0CE2A`, `208, 206, 42`, `59°, 66%, 49%`. */
export function formatColour(hex: string, format: ColourFormat): string {
  if (format === "hex") return hex.slice(1, 7).toUpperCase();
  if (format === "rgb") return channels(hex).join(", ");
  const [h, s, l] = hexToHsl(hex);
  return `${h}°, ${s}%, ${l}%`;
}

/**
 * What was typed or pasted, as `#RRGGBB` — or `null` while it is not a colour
 * yet. A written-out colour (`#…`, `rgb(…)`, `hsl(…)`) is read as itself
 * whatever the field's format; bare numbers are read in the field's format.
 */
export function parseColour(text: string, format: ColourFormat): string | null {
  const trimmed = text.trim().toLowerCase();
  const hex = /^#?([0-9a-f]{6})$/.exec(trimmed) ?? /^#([0-9a-f]{3})$/.exec(trimmed);
  if (hex !== null && (format === "hex" || trimmed.startsWith("#"))) {
    const digits = hex[1] ?? "";
    return `#${digits.length === 3 ? [...digits].map((d) => d + d).join("") : digits}`.toUpperCase();
  }
  const numbers = (trimmed.match(/-?\d+(\.\d+)?/g) ?? []).map(Number);
  if (numbers.length !== 3) return null;
  const [a = 0, b = 0, c = 0] = numbers;
  const as: ColourFormat = trimmed.startsWith("rgb") ? "rgb" : trimmed.startsWith("hsl") ? "hsl" : format;
  if (as === "rgb") return [a, b, c].every((n) => n >= 0 && n <= 255) ? toHex(a, b, c) : null;
  if (as === "hsl") return a >= 0 && a <= 360 && b >= 0 && b <= 100 && c >= 0 && c <= 100 ? hslToHex(a, b, c) : null;
  return null;
}

/** The sRGB relative luminance of `#RRGGBB`. */
function luminance(hex: string): number {
  const lin = (c: number): number => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  const [r, g, b] = channels(hex);
  return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
}

/** The ink a mark needs on a colour: white where white reads at 3:1 or better, near-black otherwise. */
export function inkOn(hex: string): "#FFFFFF" | "#171717" {
  return 1.05 / (luminance(hex) + 0.05) >= 3 ? "#FFFFFF" : "#171717";
}

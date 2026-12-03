/**
 * The ink a project's initial is drawn in, over the hue its name hashes to.
 *
 * `classColor` hashes a name to `hsl(h 72% 58%)`: one lightness, every hue. At
 * that lightness a blue is dark and a yellow is light, so no single ink reads on
 * all of them — white on yellow is about 1.4:1, near-black on blue about 3:1. The
 * initial takes whichever of the two theme-stable neutrals contrasts more with
 * its own ground, the WCAG relative-luminance way. Anything that is not an `hsl()`
 * the hash produced (a stored class colour, say) gets the dark ink, which is what
 * the glyph drew before it had a rule.
 */

/** Light ink (`neutral-50`) or dark ink (`neutral-950`), as the utility to apply. */
export type GlyphInk = "text-neutral-50" | "text-neutral-950";

const HSL = /^hsl\(\s*(-?[\d.]+)(?:deg)?[\s,]+([\d.]+)%[\s,]+([\d.]+)%\s*\)$/i;

export function glyphInk(color: string): GlyphInk {
  const match = HSL.exec(color.trim());
  if (match === null) return "text-neutral-950";
  const [h, s, l] = [Number(match[1]), Number(match[2]) / 100, Number(match[3]) / 100];
  const luminance = relativeLuminance(hslToRgb(h, s, l));
  // Against white (1.0) and against near-black (0.0): the larger ratio wins.
  const onLight = 1.05 / (luminance + 0.05);
  const onDark = (luminance + 0.05) / 0.05;
  return onLight >= onDark ? "text-neutral-50" : "text-neutral-950";
}

function hslToRgb(h: number, s: number, l: number): readonly [number, number, number] {
  const k = (n: number): number => (n + h / 30) % 12;
  const a = s * Math.min(l, 1 - l);
  const f = (n: number): number => l - a * Math.max(-1, Math.min(k(n) - 3, 9 - k(n), 1));
  return [f(0), f(8), f(4)];
}

function relativeLuminance([r, g, b]: readonly [number, number, number]): number {
  const linear = (c: number): number => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b);
}

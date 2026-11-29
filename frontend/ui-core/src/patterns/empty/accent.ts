/**
 * The empty states' one accent, as classes over the variables `EmptyArt` sets
 * on its root (mixed there from `--brand`): the colour itself, a tint to fill
 * and a line to draw. Nothing outside the drawings may use them — the brand is
 * identity, and an empty state's drawing is the one place it marks a space
 * (DESIGN.md, *Where the brand is*).
 */

export const ACCENT = "text-(--vs-empty-accent)";
export const ACCENT_FILL = "bg-(--vs-empty-accent)";
export const ACCENT_TINT = "bg-(--vs-empty-tint)";
export const ACCENT_LINE = "border-(--vs-empty-line)";
export const ACCENT_SOFT = "bg-(--vs-empty-soft)";
export const ACCENT_HALO = "ring-(--vs-empty-halo)";

/**
 * The one element of a motif the space is for: it lands first, and the rest of
 * the drawing settles in around it (`settle.ts` finds it by this class). One
 * per motif.
 */
export const MARK = "vs-empty-mark";

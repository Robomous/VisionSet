/**
 * The height rule for the class region's list. Plain arithmetic, kept apart from
 * the region's component so the component file exports components only.
 */

/**
 * One class row: 28px — a calm row, the Annotations region's own height, so the two
 * lists read as one rhythm.
 */
export const CLASS_ROW_PX = 28;

/**
 * The fewest rows' worth of height the region ever takes: one. It held three, so
 * a two-class schema sat over an empty row — a gap above Annotations that said
 * nothing. Filtering still never changes the height: the count is the schema's.
 */
export const MIN_CLASS_ROWS = 1;
/**
 * The most rows shown before the list scrolls inside a fixed region: six, 168px.
 * Eight rows of 32px took 256px, which on a 700px window left the drawn objects
 * about three rows; the classes are armed by their digit at least as often as by
 * a press, so the list gives the room back to what is drawn.
 */
export const MAX_CLASS_ROWS = 6;

/**
 * How tall the list viewport is, in pixels, for a schema of `classes` classes.
 *
 * Exported and pure so the rule is testable as arithmetic rather than only
 * through a rendered box — jsdom has no layout, so a component test can assert
 * the style this returns but never the pixels a browser would draw.
 */
export function classListHeight(classes: number): number {
  const rows = Math.min(Math.max(classes, MIN_CLASS_ROWS), MAX_CLASS_ROWS);
  return rows * CLASS_ROW_PX;
}

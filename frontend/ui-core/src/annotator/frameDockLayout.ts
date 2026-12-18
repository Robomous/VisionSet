/**
 * The frame dock's footprint on the stage (`FrameDock.tsx`): the band at the
 * stage's bottom the pill stands in — 12px under it and 36px of pill — which the
 * canvas keeps clear when it fits the picture (`AnnotatorCanvas`'s
 * `fitReserveBottom`), so at fit the pill covers none of it.
 */
export const DOCK_RESERVE_PX = 48;

/** The window edge a popover keeps clear when the dock is not beside it. */
export const POPOVER_EDGE_PX = 16;
const DOCK_GAP_PX = 8;

/**
 * How much of the window's bottom a popover spanning `left` to `left + width`
 * leaves free: the dock's height and a gap where the two overlap across, else
 * the plain edge.
 */
export function popoverBottomReserve(
  dock: { readonly top: number; readonly left: number; readonly right: number } | null,
  left: number,
  width: number,
  viewportHeight: number,
): number {
  if (dock === null || dock.right <= left || dock.left >= left + width) return POPOVER_EDGE_PX;
  return Math.max(POPOVER_EDGE_PX, viewportHeight - dock.top + DOCK_GAP_PX);
}

/** The least a popover is given, so its own scroller still reaches its last row on a short window. */
export const POPOVER_MIN_PX = 160;

/** A popover's height from `top` down to the room `bottom` keeps clear, never under {@link POPOVER_MIN_PX}. */
export function popoverMaxHeight(top: number, bottom: number, viewportHeight: number): number {
  return Math.max(POPOVER_MIN_PX, viewportHeight - top - bottom);
}

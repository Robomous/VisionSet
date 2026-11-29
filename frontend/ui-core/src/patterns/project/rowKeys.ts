/** The batch table's keys: J/K or the arrows between rows. (`/` to the filter is `BandSearch`'s.) */

import type { KeyboardEvent as ReactKeyboardEvent } from "react";

/**
 * The row a row-moving key lands on, or null when the key is not one. Only from
 * a row's own button: inside a menu or the actions the arrows are theirs. It
 * stays within the page — the next page is the pager's to go to.
 */
export function nextRowId(event: ReactKeyboardEvent<HTMLElement>, onPage: readonly { readonly id: string }[]): string | null {
  if (event.metaKey || event.ctrlKey || event.altKey) return null;
  const down = event.key === "j" || event.key === "ArrowDown";
  const up = event.key === "k" || event.key === "ArrowUp";
  const target = event.target;
  if ((!down && !up) || !(target instanceof HTMLElement) || target.dataset.rowOpen === undefined) return null;
  event.preventDefault();
  const at = onPage.findIndex((row) => row.id === target.dataset.rowOpen);
  return onPage[Math.min(onPage.length - 1, Math.max(0, at + (down ? 1 : -1)))]?.id ?? null;
}

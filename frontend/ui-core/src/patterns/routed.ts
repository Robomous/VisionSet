/**
 * A link a host routes: a real `href`, so a middle click, a modifier or a copy
 * reaches the address, and a plain left click handed to the host's router —
 * `ui-core` imports none.
 */

import type { MouseEvent } from "react";

/** Where a link goes, and how the host gets there without a page load. */
export interface RoutedLink {
  readonly href: string;
  readonly onNavigate: () => void;
}

/**
 * A plain left click is the host's to route; anything else — middle click, a
 * modifier, a right click — is the browser's, and the `href` answers it.
 */
export function routed(event: MouseEvent<HTMLAnchorElement>, onNavigate: (() => void) | undefined): void {
  if (onNavigate === undefined) return;
  if (event.defaultPrevented || event.button !== 0) return;
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  onNavigate();
}

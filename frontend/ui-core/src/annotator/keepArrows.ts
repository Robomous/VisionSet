import type { KeyboardEvent } from "react";

/**
 * Arrow keys belong to the control inside the panel that has them — the list,
 * a slider — and stop here, so the editor's frame shortcuts never hear them.
 */
export function keepArrows(event: KeyboardEvent<HTMLElement>): void {
  if (event.key.startsWith("Arrow")) event.stopPropagation();
}

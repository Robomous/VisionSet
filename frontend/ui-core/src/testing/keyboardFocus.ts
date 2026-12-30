import { act, fireEvent } from "@testing-library/react";

/**
 * Focus `element` as Tab does. The key matters: Radix opens a tooltip on focus only when
 * the last interaction was not a pointer, so a bare `focus()` after a click shows none.
 */
export function keyboardFocus(element: HTMLElement): void {
  fireEvent.keyDown(document.body, { key: "Tab" });
  act(() => element.focus());
}

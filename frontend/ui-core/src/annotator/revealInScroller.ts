/**
 * Brings `element` into view inside its nearest scrolling ancestor and no further.
 * `Element.scrollIntoView` scrolls every ancestor, including an `overflow: hidden`
 * one the person cannot scroll back, which is how the annotator shell once left
 * the window. `covered` is what a sticky heading hides of the scroller's top.
 */
export function revealInScroller(element: HTMLElement, covered = 0): void {
  let scroller: HTMLElement | null = element.parentElement;
  while (scroller !== null) {
    const { overflowY } = getComputedStyle(scroller);
    if (overflowY === "auto" || overflowY === "scroll") break;
    scroller = scroller.parentElement;
  }
  if (scroller === null) return;
  const box = scroller.getBoundingClientRect();
  const item = element.getBoundingClientRect();
  const top = box.top + covered;
  if (item.top < top) scroller.scrollTop -= top - item.top;
  else if (item.bottom > box.bottom) scroller.scrollTop += item.bottom - box.bottom;
}

/**
 * Which section of the one-page Settings is being read, kept in step with the
 * address the host holds.
 *
 * - The address names a section (`/settings/server`): on the first render the
 *   page is put there at once, and held there while the sections fill in as
 *   their reads answer, until the person scrolls, types or presses; a later
 *   change that did not come from here — Back, a link — scrolls there.
 * - The person scrolls: the section whose band has passed the top of the page
 *   (or the last one, once they scroll down to the very end) is the one read, and
 *   it is reported, so the address follows the reading without a second scroll.
 * - The index is pressed: the section is reported and scrolled to — smoothly,
 *   unless the person asked for less motion — and held as an address is: the
 *   sections passed on the way are not reported one by one, and a page too
 *   short to bring it to the top does not read another in its place.
 *
 * The document is what scrolls in this shell; the bands sit under the tab
 * strip, so "the top" is measured below it (`--page-inset-top`, via each
 * section's own `scroll-margin-top`).
 */

import { useEffect, useEffectEvent, useRef, useState } from "react";

/** Brings a section's band to the top — smoothly, unless the person asked for less motion. */
function scrollToNode(node: HTMLElement | undefined, smooth: boolean): void {
  const reduced = typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  // jsdom has no scrolling; a page that cannot scroll still reads the section.
  node?.scrollIntoView?.({ behavior: smooth && !reduced ? "smooth" : "auto", block: "start" });
}

export interface ReadingSection<Id extends string> {
  readonly reading: Id;
  readonly register: (id: Id) => (node: HTMLElement | null) => void;
  readonly go: (id: Id) => void;
}

export function useReadingSection<Id extends string>(
  order: readonly Id[],
  requested: Id,
  onRead: (id: Id) => void,
): ReadingSection<Id> {
  // The section read is the address's until a scroll or a press says otherwise;
  // a new address resets it (`base`), with no effect to copy it across.
  const [local, setLocal] = useState<{ readonly id: Id; readonly base: Id }>({ id: requested, base: requested });
  const reading = local.base === requested ? local.id : requested;
  const setReading = useEffectEvent((id: Id) => setLocal({ id, base: requested }));
  const nodes = useRef(new Map<Id, HTMLElement>());
  const reported = useRef<Id | null>(null);
  /** The section an address or a press asked for, held in place — through the page filling in — until the person takes over. */
  const pinned = useRef<Id | null>(null);
  const first = useRef(true);
  const report = useEffectEvent((id: Id) => onRead(id));

  // The address changed from outside: go there.
  useEffect(() => {
    if (requested === reported.current) return;
    reported.current = requested;
    // The first section is the page's top: arriving on it moves nothing. Any
    // other is scrolled to, and the reading held on it while that scroll lands
    // — a short page cannot bring a late section to the top, and the bottom
    // must not then be read as "the last one".
    if (!(first.current && requested === order[0])) {
      pinned.current = requested;
      scrollToNode(nodes.current.get(requested), !first.current);
    }
    first.current = false;
  }, [requested, order]);

  // The person scrolled: follow, and say so.
  useEffect(() => {
    let frame = 0;
    let lastY = window.scrollY;
    const read = (): void => {
      frame = 0;
      const down = window.scrollY > lastY;
      lastY = window.scrollY;
      if (pinned.current !== null) return;
      // Scrolled down to the very end: the last section is the one read, even
      // where the page is too short to bring its band to the top.
      const atEnd = down && window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4;
      let current: Id | undefined = order[0];
      for (const id of order) {
        const node = nodes.current.get(id);
        if (node === undefined) continue;
        const margin = Number.parseFloat(getComputedStyle(node).scrollMarginTop) || 0;
        if (node.getBoundingClientRect().top - margin <= 8) current = id;
      }
      if (atEnd) current = order.at(-1);
      if (current === undefined || current === reported.current) return;
      reported.current = current;
      setReading(current);
      report(current);
    };
    const onScroll = (): void => {
      if (frame === 0) frame = requestAnimationFrame(read);
    };
    // The sections fill in as their reads answer; while an address holds the
    // page, each growth puts its section back at the top.
    // (jsdom has no ResizeObserver, and nothing there scrolls.)
    const resized =
      typeof ResizeObserver === "undefined"
        ? null
        : new ResizeObserver(() => {
            if (pinned.current !== null) scrollToNode(nodes.current.get(pinned.current), false);
          });
    for (const node of nodes.current.values()) resized?.observe(node);
    // The person taking over — a wheel, a touch, a key, a press — lets go of it.
    const takeOver = (): void => {
      pinned.current = null;
    };
    const intents = ["wheel", "touchstart", "keydown", "pointerdown"] as const;
    for (const intent of intents) window.addEventListener(intent, takeOver, { capture: true, passive: true });
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      resized?.disconnect();
      for (const intent of intents) window.removeEventListener(intent, takeOver, { capture: true });
      window.removeEventListener("scroll", onScroll);
      if (frame !== 0) cancelAnimationFrame(frame);
    };
  }, [order]);

  return {
    reading,
    register: (id) => (node) => {
      if (node === null) nodes.current.delete(id);
      else nodes.current.set(id, node);
    },
    go: (id) => {
      reported.current = id;
      setLocal({ id, base: requested });
      // After the press's own pointerdown or keydown, which let go of any earlier hold.
      pinned.current = id;
      scrollToNode(nodes.current.get(id), true);
      onRead(id);
    },
  };
}

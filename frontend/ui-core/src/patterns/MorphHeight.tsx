/**
 * A box whose height follows its content's: the content is measured (a
 * `ResizeObserver`) and the box takes its height, so a transition on `height`
 * morphs it between views — a dialog between steps, a popover between views.
 *
 * **Only between views.** `view` names what is shown; the height morphs when it
 * changes, and follows the content at once otherwise. Content that grows inside
 * one view — a picked clip replacing the dropzone, a row added — is not a move
 * between places, and morphing it would clip the new content while the box
 * catches up. The first measurement lands without a transition, so opening does
 * not grow from nothing. Past its max height it scrolls. Without an observer the
 * box keeps its natural height, and only the morph is lost.
 */

import { useEffect, useLayoutEffect, useRef, useState, type JSX, type ReactNode } from "react";

import { cn } from "@robomous/ui-core";

/** The strong ease-out the morph rides. */
const EASE = "cubic-bezier(0.23, 1, 0.32, 1)";

export function MorphHeight({
  children,
  className,
  view,
  duration = 300,
}: {
  readonly children: ReactNode;
  readonly className?: string;
  /** What is shown; a change of it is what morphs. */
  readonly view: string;
  readonly duration?: number;
}): JSX.Element {
  const inner = useRef<HTMLDivElement>(null);
  const [height, setHeight] = useState<number | null>(null);
  // The view the box last settled on, and whether it is moving to a new one.
  const [settled, setSettled] = useState(view);
  const moving = settled !== view;

  useLayoutEffect(() => {
    const node = inner.current;
    if (node === null || typeof ResizeObserver === "undefined") return;
    // The height lands on the next frame: set inside the callback, a scrollbar it brings
    // would re-wrap the content in the same frame, and the browser reports a loop.
    let frame = 0;
    const observer = new ResizeObserver(() => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => setHeight(node.offsetHeight));
    });
    observer.observe(node);
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
    };
  }, []);

  // The move ends with its transition; a move that changed no height has nothing to wait for.
  useEffect(() => {
    if (!moving) return;
    const timer = window.setTimeout(() => setSettled(view), duration + 50);
    return () => window.clearTimeout(timer);
  }, [moving, view, duration]);

  return (
    <div
      className={cn("overflow-x-hidden overflow-y-auto", moving && "transition-[height] motion-reduce:transition-none", className)}
      // The curve and duration ride only with the move: left on at rest, they would turn the default `transition: all` on.
      style={{ height: height ?? undefined, ...(moving ? { transitionTimingFunction: EASE, transitionDuration: `${duration}ms` } : {}) }}
    >
      <div ref={inner}>{children}</div>
    </div>
  );
}

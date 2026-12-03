import { useEffect, useRef, useState } from "react";

/**
 * The stage's size, for keeping a chip or a bar inside it: read by a `ResizeObserver` on
 * an element filling the stage — once, and again only when the stage itself changes size, never per
 * frame. `null` until the first reading.
 */
export function useStageSize(): {
  readonly ref: (element: HTMLDivElement | null) => void;
  readonly size: { readonly width: number; readonly height: number } | null;
} {
  const [element, setElement] = useState<HTMLDivElement | null>(null);
  const [size, setSize] = useState<{ readonly width: number; readonly height: number } | null>(null);
  const observed = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (element === null || observed.current === element || typeof ResizeObserver === "undefined") return;
    observed.current = element;
    const observer = new ResizeObserver(([entry]) => {
      if (entry === undefined) return;
      setSize({ width: entry.contentRect.width, height: entry.contentRect.height });
    });
    observer.observe(element);
    return () => {
      observer.disconnect();
      observed.current = null;
    };
  }, [element]);
  return { ref: setElement, size };
}

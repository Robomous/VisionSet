import { useEffect, useEffectEvent, useState, type RefObject } from "react";

/** Reports each time `target` comes within `margin` of `root`'s visible part, or leaves it. */
export function useIntersection(
  target: RefObject<Element | null>,
  root: RefObject<Element | null>,
  margin: string,
  onChange: (within: boolean) => void,
): void {
  // The latest callback, read when the target is seen — not a reason to re-observe.
  const report = useEffectEvent(onChange);
  useEffect(() => {
    const el = target.current;
    if (el === null || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver((entries) => report(entries.at(-1)?.isIntersecting ?? false), {
      root: root.current,
      rootMargin: margin,
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, [target, root, margin]);
}

/** Whether `target` is within `margin` of `root`'s visible part; always, where the browser cannot say. */
export function useNear(target: RefObject<Element | null>, root: RefObject<Element | null>, margin: string): boolean {
  const [near, setNear] = useState(() => typeof IntersectionObserver === "undefined");
  useIntersection(target, root, margin, setNear);
  return near;
}

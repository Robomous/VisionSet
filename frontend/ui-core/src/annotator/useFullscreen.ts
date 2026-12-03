/**
 * The browser's fullscreen state for one element, or `null` where there is none.
 *
 * `null` rather than a disabled control: a control explaining that this browser
 * cannot do something is noise on every browser that can, and there is no state
 * a person could change to get it. The listener is on `document` because that is
 * where the event fires — including when the user leaves with Escape, which no
 * click of ours would tell us about.
 *
 * Shared by the frame dock and the stand-alone `ZoomWidget`.
 */
import { useEffect, useState } from "react";

export function useFullscreen(target: HTMLElement | null): { readonly active: boolean; readonly toggle: () => void } | null {
  const [active, setActive] = useState(false);

  useEffect(() => {
    const sync = (): void => setActive(document.fullscreenElement !== null);
    sync();
    document.addEventListener("fullscreenchange", sync);
    return () => document.removeEventListener("fullscreenchange", sync);
  }, []);

  if (target === null || typeof target.requestFullscreen !== "function") return null;

  return {
    active,
    toggle: () => {
      // Both directions reject rather than throw, and a refusal is nothing a
      // person can act on — the browser has already decided. Swallowed here
      // rather than left as an unhandled rejection.
      if (document.fullscreenElement === null) {
        void target.requestFullscreen().catch(() => {});
      } else {
        void document.exitFullscreen().catch(() => {});
      }
    },
  };
}

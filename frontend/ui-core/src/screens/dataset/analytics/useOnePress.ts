import { useCallback, useRef } from "react";

/**
 * Lets one press through until its request settles. A mutation's `isPending`
 * arrives a tick after the press, so a double press would send it twice.
 */
export function useOnePress(): (send: (settled: () => void) => void) => void {
  const held = useRef(false);
  return useCallback((send) => {
    if (held.current) return;
    held.current = true;
    send(() => {
      held.current = false;
    });
  }, []);
}

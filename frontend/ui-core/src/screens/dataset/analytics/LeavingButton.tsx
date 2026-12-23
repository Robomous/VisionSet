/** A button its own press takes away: leaving with the focus, it hands it to a neighbour instead of dropping it. */

import { useLayoutEffect, useRef, type ComponentProps, type JSX } from "react";

import { Button } from "@robomous/ui-core";

export interface LeavingButtonProps extends Omit<ComponentProps<typeof Button>, "ref"> {
  /** Where the focus goes; it runs while the button is still in the page. */
  readonly fallback: (leaving: HTMLButtonElement) => HTMLElement | null | undefined;
}

export function LeavingButton({ fallback, ...props }: LeavingButtonProps): JSX.Element {
  const button = useRef<HTMLButtonElement>(null);
  const next = useRef(fallback);
  useLayoutEffect(() => {
    next.current = fallback;
  });
  useLayoutEffect(() => {
    const leaving = button.current;
    return () => {
      if (leaving !== null && document.activeElement === leaving) next.current(leaving)?.focus();
    };
  }, []);
  return <Button ref={button} {...props} />;
}

const METRIC_TRIGGER = "analytics-metric";

/** The measure's own select: always there, whatever the answer is. */
export function metricTrigger(): HTMLElement | null {
  return document.getElementById(METRIC_TRIGGER);
}

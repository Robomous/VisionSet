import type { JSX, ReactElement, ReactNode } from "react";

import { Tooltip, TooltipContent, TooltipTrigger } from "@robomous/ui-core";

/**
 * Drawn as disabled, yet focusable: dimmed, the not-allowed cursor, and a
 * button's hover ground and press nudge held back, so it does not answer the
 * pointer as an action would.
 */
export const WITHHELD_LOOK =
  "cursor-not-allowed opacity-50 active:not-aria-[haspopup]:translate-y-0 data-[variant=default]:hover:bg-primary data-[variant=outline]:hover:bg-transparent data-[variant=outline]:hover:text-inherit dark:data-[variant=outline]:hover:bg-input/30 data-[variant=ghost]:hover:bg-transparent dark:data-[variant=ghost]:hover:bg-transparent data-[variant=ghost]:hover:text-inherit";

/**
 * Disabled-with-reason on the control itself: `aria-disabled`, never the native
 * attribute, so the control keeps its focus and the reason is read on hover and
 * on focus. No wrapper element, so it adds no tab stop inside a roving-focus
 * group. The press is the caller's to refuse.
 *
 * `pressed` is for a toggle: Radix's tooltip trigger writes its own `data-state`
 * onto the control, over the toggle's `on`/`off` that its styling reads.
 */
export function Withheld({
  reason,
  tip,
  side,
  pressed,
  contentTestId,
  children,
}: {
  readonly reason: string | null;
  readonly tip?: ReactNode;
  readonly side?: "top" | "right" | "bottom" | "left";
  readonly pressed?: boolean;
  readonly contentTestId?: string;
  readonly children: ReactElement;
}): JSX.Element {
  const withheld = reason !== null;
  const content = reason ?? tip;
  return (
    <Tooltip>
      <TooltipTrigger
        asChild
        aria-disabled={withheld || undefined}
        data-reason={reason ?? undefined}
        className={withheld ? WITHHELD_LOOK : undefined}
        {...(pressed === undefined ? {} : { "data-state": pressed ? "on" : "off" })}
      >
        {children}
      </TooltipTrigger>
      {content !== undefined && content !== null && (
        <TooltipContent side={side} data-testid={contentTestId}>
          {content}
        </TooltipContent>
      )}
    </Tooltip>
  );
}

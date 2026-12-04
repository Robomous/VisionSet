/**
 * The canvas's floating toolbars, and the parts they are made of: the object bar
 * over a selected shape, the review bar over a proposal, and the queue bar at
 * the stage's top while a detection's candidates are waiting.
 *
 * ## Icon buttons, compact, and named
 *
 * Every action is an icon button, 28px (`size-7`) in a 32px bar — two pixels of
 * padding, so the bar's radius is the button's plus that padding and the two
 * corners are concentric. The icon is 16px. What an icon means is said twice
 * over: in the button's accessible name, and in a tooltip that names the action
 * and its key, the foundation's own. The one piece of text a bar may carry is a
 * state — a confidence, a count — never a label.
 *
 * ## Elevation, which the shapes do not have
 *
 * A bar floats over the picture, so it lifts off it with `vs-float` — a hairline
 * and two soft shadows, pure black, and in dark a white hairline. That is the
 * bars' alone: nothing drawn *on* the picture carries a shadow or a dark edge.
 *
 * Where a bar goes is `canvasBarLayout.ts`'s arithmetic.
 *
 * ## The keyboard stays on the canvas
 *
 * A press on a bar cancels the press's default focus move (`keepCanvasFocus`),
 * so `Delete`, `↵` and `Esc` keep working after a click on a bar, exactly as
 * they do after a click on the tool strip.
 */

import { forwardRef, type ComponentPropsWithoutRef, type JSX, type ReactNode } from "react";

import { Button, Kbd, Tooltip, TooltipContent, TooltipTrigger, cn } from "@robomous/ui-core";
import { BAR_PX } from "./canvasBarLayout";
import { keepCanvasFocus } from "./keepCanvasFocus";

export interface BarShellProps {
  readonly label: string;
  readonly testId: string;
  readonly left: string;
  readonly top: string;
  readonly width: number;
  /** Whether it enters with the pop — the object bar does, the high-frequency review bar does not. */
  readonly pop?: boolean;
  /** Which side of its subject it hangs on: the side it enters from. */
  readonly side?: "above" | "below" | "right" | "left";
  readonly className?: string;
  readonly children: ReactNode;
}

/** Where a bar grows from: the edge that faces its subject. */
const ORIGIN = { above: "center bottom", below: "center top", right: "left center", left: "right center" } as const;

/** A floating toolbar on the stage. */
export function BarShell({ label, testId, left, top, width, pop = false, side = "above", className, children }: BarShellProps): JSX.Element {
  return (
    <div
      role="toolbar"
      aria-label={label}
      data-testid={testId}
      data-side={side}
      className={cn(
        "vs-float pointer-events-auto absolute z-20 flex items-center gap-0.5 rounded-[8px] bg-popover p-0.5 text-popover-foreground",
        pop && "vs-pop",
        className,
      )}
      style={{ left, top, width, height: BAR_PX, transformOrigin: ORIGIN[side] }}
    >
      {children}
    </div>
  );
}

export interface BarButtonProps extends Omit<ComponentPropsWithoutRef<"button">, "children"> {
  /** What the button does — its accessible name and its tooltip. */
  readonly label: string;
  /** The key that does the same, shown in the tooltip. */
  readonly shortcut?: string;
  /** Said instead of the label while the button refuses its press. */
  readonly reason?: string;
  readonly tone?: "plain" | "primary" | "danger";
  readonly children: ReactNode;
}

/**
 * One icon button. Refusal is `aria-disabled`, never `disabled`: a disabled
 * button takes no pointer, so its tooltip — the reason — could not be read.
 */
export const BarButton = forwardRef<HTMLButtonElement, BarButtonProps>(function BarButton(
  { label, shortcut, reason, tone = "plain", className, onClick, children, ...rest },
  ref,
) {
  const refused = reason !== undefined;
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button
          ref={ref}
          variant="ghost"
          size="icon"
          aria-label={refused ? `${label} — ${reason}` : label}
          aria-disabled={refused || undefined}
          onMouseDown={keepCanvasFocus}
          onClick={(event) => {
            if (refused) return;
            onClick?.(event);
          }}
          className={cn(
            // Press scale in place of the primitive's 1px shift, on transform alone.
            "size-7 shrink-0 rounded-[6px] transition-[transform,background-color,color] duration-100 ease-out active:scale-[0.96] active:not-aria-[haspopup]:translate-y-0 motion-reduce:active:scale-100 [&_svg:not([class*='size-'])]:size-4",
            tone === "primary" && "bg-primary text-primary-foreground hover:bg-primary/85 hover:text-primary-foreground",
            tone === "danger" && "text-muted-foreground hover:bg-destructive/10 hover:text-destructive",
            refused && "opacity-50 hover:bg-transparent",
            className,
          )}
          {...rest}
        >
          {children}
        </Button>
      </TooltipTrigger>
      <TooltipContent side="bottom" collisionPadding={8}>
        {refused ? reason : label}
        {shortcut !== undefined && !refused && <Kbd>{shortcut}</Kbd>}
      </TooltipContent>
    </Tooltip>
  );
});

export function BarDivider(): JSX.Element {
  return <span aria-hidden="true" className="mx-1 h-4 w-px shrink-0 bg-border" />;
}

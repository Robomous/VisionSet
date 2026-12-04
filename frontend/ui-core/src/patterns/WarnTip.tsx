/**
 * A warning about a field, as a glyph beside its label and the card it opens.
 *
 * What is true of a field and worth knowing before acting — a format that
 * cannot carry every shape, images exported without labels, a class nobody
 * labelled — but that does not stop anything. The row stays one line tall: the
 * warning's glyph says *look here*, its card says what and why.
 *
 * The same shape as `InfoTip` (`DESIGN.md` → *Info buttons*), in the warning
 * colour and the warning glyph, so a reader tells "here is something to know"
 * from "here is what this means" at a glance. The button's name is the
 * warning's title and its description is the rest, so a screen reader hears
 * both without opening anything — and a warning is never only a colour.
 *
 * A problem that holds an action back is not a warning: it is said as a
 * sentence where the form says problems.
 */

import { TriangleAlert } from "lucide-react";
import { useId, type JSX, type ReactNode } from "react";

import { Tooltip, TooltipContent, TooltipTrigger } from "@robomous/ui-core";

import { TipGlyph } from "./TipGlyph";


export interface WarnTipProps {
  /** The card's first line: the warning in a few words — "No labels for person". */
  readonly title: string;
  /** A line or two that says why it matters, or what to do. */
  readonly children?: ReactNode;
  /** `sm` beside a 12px label (a KPI's), `md` beside a field's. */
  readonly size?: "sm" | "md";
  readonly className?: string;
  readonly testId?: string;
}

export function WarnTip({ title, children, size = "md", className, testId }: WarnTipProps): JSX.Element {
  const said = useId();
  return (
    <>
      <Tooltip>
        <TooltipTrigger asChild>
          <TipGlyph label={`Warning: ${title}`} tone="warning" size={size === "sm" ? "sm" : "md"} aria-describedby={children === undefined ? undefined : said} data-testid={testId} className={className}>
            <TriangleAlert aria-hidden="true" strokeWidth={1.75} />
          </TipGlyph>
        </TooltipTrigger>
        <TooltipContent side="top" align="start" className="max-w-64 flex-col items-start gap-1 px-3 py-2.5 text-left">
          <span className="font-medium">{title}</span>
          {children !== undefined && <span className="text-pretty text-background/70">{children}</span>}
        </TooltipContent>
      </Tooltip>
      {/* The description, for the button alone: hidden, so browsing past it never reads it twice. */}
      {children !== undefined && (
        <span id={said} hidden>
          {children}
        </span>
      )}
    </>
  );
}

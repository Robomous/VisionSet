/**
 * A way to another page, drawn as what it is: a link.
 *
 * Every control here goes somewhere — the project list, a batch, the Classes
 * section, the Add images dialog's address — so each is an `<a>` with a real
 * `href`: it opens in a new tab like any other, and a plain left click is
 * routed by the host (`routed`). A filled button would claim the page's one
 * action; a way somewhere is not an action, it is a destination.
 *
 * Its arrow says which way it goes: a way on (`on`) points forward after its
 * words, a way back (`back`) points behind before them, and each nudges its own
 * way on a real hover. Where the host gives a handler but no address, the same
 * link is drawn as a button; where it gives neither, there is none — never a
 * dead one.
 */

import { ArrowLeft, ArrowRight } from "lucide-react";
import type { JSX, ReactNode } from "react";

import { cn } from "@robomous/ui-core";

import { routed } from "./routed.js";

/**
 * Medium weight, a 40px hit area from a pseudo-element so the text keeps its
 * own size, and the press every pressable shares. Hover changes colour at once;
 * only the arrow moves.
 */
const LINK = cn(
  "group/link relative inline-flex items-center gap-1 rounded-sm text-sm font-medium underline-offset-4 outline-none",
  "before:absolute before:-inset-x-2 before:-inset-y-2.5 before:content-['']",
  "hover:underline hover:decoration-foreground/30 focus-visible:ring-2 focus-visible:ring-ring",
  "transition-[scale] duration-100 ease-out active:scale-[0.97] motion-reduce:transition-none",
);
const ARROW = "size-3.5 shrink-0 transition-[translate] duration-150 ease-[cubic-bezier(0.23,1,0.32,1)] motion-reduce:transition-none";
const NUDGE = {
  on: "[@media(hover:hover)_and_(pointer:fine)]:group-hover/link:translate-x-0.5",
  back: "[@media(hover:hover)_and_(pointer:fine)]:group-hover/link:-translate-x-0.5",
} as const;

export interface WayLinkProps {
  readonly href?: string | undefined;
  readonly onNavigate?: (() => void) | undefined;
  /** Forward to somewhere new, or back up to where this came from. */
  readonly direction?: "on" | "back";
  /** The way the page means you to take, in the text's colour; or one of several, muted until hovered. */
  readonly tone?: "strong" | "quiet";
  readonly children: ReactNode;
  readonly "data-testid"?: string;
}

export function WayLink({ href, onNavigate, direction = "on", tone = "strong", children, "data-testid": testId }: WayLinkProps): JSX.Element | null {
  const className = cn(LINK, tone === "strong" ? "text-foreground" : "text-muted-foreground hover:text-foreground");
  const Arrow = direction === "back" ? ArrowLeft : ArrowRight;
  const arrow = <Arrow className={cn(ARROW, NUDGE[direction])} strokeWidth={1.75} aria-hidden="true" />;
  const body = (
    <>
      {direction === "back" && arrow}
      {children}
      {direction === "on" && arrow}
    </>
  );
  if (href !== undefined) {
    return (
      <a href={href} data-testid={testId} className={className} onClick={(event) => routed(event, onNavigate)}>
        {body}
      </a>
    );
  }
  if (onNavigate === undefined) return null;
  return (
    <button type="button" data-testid={testId} className={className} onClick={onNavigate}>
      {body}
    </button>
  );
}

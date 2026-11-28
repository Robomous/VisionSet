/**
 * The drawing an empty state carries: a quiet window — three dots, a rule and
 * skeleton lines — and in front of it, raised and wider than it, one card
 * holding the thing the space is for, with a single element picked out in the
 * accent (`patterns/empty/motifs.tsx`). A table row's empty state draws the
 * front card alone (`size="inline"`).
 *
 * Built from elements and tokens, not drawn as one SVG, so it is the same
 * surface, radius and greys as everything around it and follows the theme
 * without a second set of colours.
 *
 * ## The accent
 *
 * Robomous coral — `--brand` — and two washes mixed from it, set here as
 * variables on the drawing's root, so this file is the one place an empty
 * state reads the brand (DESIGN.md, *Where the brand is*, and the brand-sites
 * gate). Green only for success and red only for an error, as everywhere.
 *
 * ## Motion
 *
 * An empty state is met occasionally, so its drawing arrives piece by piece
 * and settles (`empty/settle.ts`): the window as the stage, the front card
 * rising onto it, the accented piece landing first, and every other piece
 * popping into place by its distance from the accent. `EmptyState` then
 * brings the words in, in reading order (`empty/steps.ts`). A table row's
 * drawing arrives with its sentence, in one step. Under the pointer (a real
 * hover only) the front card lifts 2px, a transition that takes over once the
 * card's spring is done. Under reduced motion the drawing only fades.
 *
 * Decorative throughout: the headline beside it names the space, so the whole
 * drawing is hidden from assistive technology.
 */

import { useLayoutEffect, useRef, type ComponentProps, type CSSProperties, type JSX, type ReactNode } from "react";
import { Inbox } from "lucide-react";

import { cn } from "@robomous/ui-core";

import { MOTIFS, plainMotif, type EmptyArtName, type Motif } from "./empty/motifs.js";
import { settleIn } from "./empty/settle.js";

export type { EmptyArtName } from "./empty/motifs.js";

/** The accent and its washes, read by `empty/accent.ts`'s classes. */
const ACCENT_VARS = {
  "--vs-empty-accent": "var(--brand)",
  "--vs-empty-tint": "color-mix(in oklab, var(--brand) 12%, var(--color-background))",
  "--vs-empty-line": "color-mix(in oklab, var(--brand) 55%, transparent)",
  "--vs-empty-soft": "color-mix(in oklab, var(--brand) 35%, transparent)",
  "--vs-empty-halo": "color-mix(in oklab, var(--brand) 18%, transparent)",
} as CSSProperties;

/**
 * A drawing of the same family that is not an empty state's — the error pages'
 * canvas (`error/ViewfinderArt.tsx`) — gets the accent through this, so the
 * brand is still read in this file alone.
 */
export function AccentScope({ style, ...props }: ComponentProps<"div">): JSX.Element {
  return <div {...props} style={{ ...ACCENT_VARS, ...style }} />;
}

/** The pointer's lift, with a real hover only. */
const LIFT = "transition-[translate] duration-150 ease-[cubic-bezier(0.23,1,0.32,1)] motion-reduce:transition-none [@media(hover:hover)_and_(pointer:fine)]:group-hover/empty:-translate-y-0.5";
const CARD = "rounded-xl bg-background p-3 shadow-md ring-1 ring-foreground/5";

export type EmptyArtSize = "default" | "compact" | "inline";

export interface EmptyArtProps {
  /** A space's own drawing. Without one the front card carries `icon`. */
  readonly name?: EmptyArtName;
  /** What the plain drawing's front card holds. */
  readonly icon?: ReactNode;
  /** `compact` for a pane or a sheet (four fifths); `inline` for a table row (the front card alone). */
  readonly size?: EmptyArtSize;
}

function Dots(): JSX.Element {
  return (
    <div className="flex gap-1">
      {[0, 1, 2].map((i) => (
        <span key={i} className="size-1 rounded-full bg-muted-foreground/30" />
      ))}
    </div>
  );
}

export function EmptyArt({ name, icon, size = "default" }: EmptyArtProps): JSX.Element {
  const motif: Motif = name === undefined ? plainMotif(icon ?? <Inbox className="size-3.5" strokeWidth={1.75} />) : MOTIFS[name];
  const front = <div className={cn(CARD, LIFT)}>{motif.hero}</div>;
  const root = useRef<HTMLDivElement>(null);
  // Before the first paint, so every piece holds its first frame from the start.
  useLayoutEffect(() => (size === "inline" || root.current === null ? undefined : settleIn(root.current)), [size, name]);
  if (size === "inline") {
    return (
      <div aria-hidden="true" data-art={name ?? "plain"} data-size={size} className="group/empty w-56 shrink-0" style={ACCENT_VARS}>
        {front}
      </div>
    );
  }
  return (
    <div
      ref={root}
      aria-hidden="true"
      data-art={name ?? "plain"}
      data-size={size}
      className="group/empty relative h-[148px] w-[220px] shrink-0"
      style={size === "compact" ? { ...ACCENT_VARS, zoom: 0.8 } : ACCENT_VARS}
    >
      <div className="absolute inset-0 overflow-hidden rounded-xl bg-background shadow-sm ring-1 ring-foreground/5">
        <div className="px-3 pt-2.5">
          <Dots />
        </div>
        <div className="mx-3 mt-2 border-t border-muted-foreground/10" />
        <div className="px-3 pt-[62px]">{motif.back}</div>
      </div>
      <div className="absolute -inset-x-[18px] top-[30px]">
        {front}
      </div>
    </div>
  );
}

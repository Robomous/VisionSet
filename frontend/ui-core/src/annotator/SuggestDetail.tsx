/**
 * Detail: how closely a proposed outline follows the model's edge, as a chip on
 * the bar that opens a small card.
 *
 * ## What renders is what the server declared
 *
 * The chip appears only where the answer named the tolerance in
 * `session.parameters` and the host can apply one (`onTolerance`); a box class
 * declares nothing and gets no chip, because that is what the kernel's table
 * says applies to a box, not because this file knows anything about boxes.
 *
 * ## The steps are the editor's own ladder
 *
 * The wire names the setting and nothing about its range, so the range is the
 * one the annotator package declares — `MINIMUM_TOLERANCE` to
 * `MAXIMUM_TOLERANCE` — walked in doublings, which is the ladder `[` and `]`
 * already step (`steppedTolerance`). The slider and the brackets are therefore
 * one control with two handles: each tick is a place a bracket lands, and a
 * bracket press moves the thumb by exactly one tick. Coarse is on the left, and
 * the slider's value is the stop's place on the ladder (0 the coarsest), so the
 * filled track grows with the detail kept.
 *
 * ## Arithmetic, never a request
 *
 * A change re-simplifies the outline already on screen (`onTolerance` →
 * `withTolerance`), so the count in the chip and the dots in the card's preview
 * follow the thumb live, and nothing is asked again.
 */

import {
  MAXIMUM_TOLERANCE,
  MINIMUM_TOLERANCE,
  vertexCount,
  type Point,
  type SuggestionState,
} from "@visionset/annotator";
import { ChevronDown } from "lucide-react";
import { useState, type JSX } from "react";

import { Kbd, Popover, PopoverContent, PopoverTrigger, Slider, cn } from "@robomous/ui-core";
import { keepArrows } from "./keepArrows";
import { useReturnFocusOnClose } from "./useReturnFocusOnClose";

/** The ladder's ends as exponents: 2^4 = 16 px at the coarse end, 2^-2 = 0.25 px at the fine one. */
const COARSEST = Math.log2(MAXIMUM_TOLERANCE);
const FINEST = Math.log2(MINIMUM_TOLERANCE);
/** One tick per stop, coarse to fine: the exponent at each place on the ladder. */
const STOPS = Array.from({ length: COARSEST - FINEST + 1 }, (_, index) => COARSEST - index);
const LAST_STOP = STOPS.length - 1;

export function SuggestDetail({
  session,
  color,
  onTolerance,
  onReturnFocus,
}: {
  readonly session: SuggestionState;
  /** The class colour the preview draws the outline in. */
  readonly color: string;
  readonly onTolerance: (tolerance: number) => void;
  readonly onReturnFocus: (() => void) | undefined;
}): JSX.Element {
  const [open, setOpen] = useState(false);
  const focus = useReturnFocusOnClose(onReturnFocus);
  const { tolerance } = session.adjustments;
  const count = vertexCount(session);
  const exponent = Math.min(COARSEST, Math.max(FINEST, Math.round(Math.log2(tolerance))));
  /** The stop's place on the ladder, coarse to fine — what the slider holds. */
  const at = COARSEST - exponent;

  return (
    <span className="flex shrink-0 items-center" data-testid="suggest-adjustments">
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <button
            type="button"
            aria-label={`Detail: ${count} points, ${px(tolerance)} px`}
            data-testid="suggest-detail-chip"
            className={cn(
              "inline-flex h-8 shrink-0 items-center gap-1.5 rounded-md border border-border bg-background px-2.5 text-xs font-medium whitespace-nowrap outline-none select-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring/40 data-[state=open]:bg-muted",
              "transition-[background-color,transform] duration-150 ease-out active:scale-[0.96] motion-reduce:active:scale-100",
            )}
            {...focus.trigger}
          >
            <span className="text-muted-foreground @max-[48rem]:sr-only">Detail</span>
            <span className="tabular-nums" data-testid="suggest-detail-count">
              {count} pts
            </span>
            <ChevronDown aria-hidden="true" className="size-3 shrink-0 text-muted-foreground" />
          </button>
        </PopoverTrigger>
        <PopoverContent
          align="start"
          sideOffset={6}
          aria-label="Detail"
          onKeyDown={keepArrows}
          onCloseAutoFocus={focus.onCloseAutoFocus}
          className="w-64 gap-3 rounded-xl p-3 [--tw-ease:cubic-bezier(0.23,1,0.32,1)]"
          data-testid="suggest-detail-card"
        >
          <div className="flex items-baseline justify-between gap-2">
            <span className="text-sm font-medium text-foreground">Detail</span>
            <span className="text-xs text-muted-foreground tabular-nums" data-testid="suggest-detail-label">
              <span className="font-medium text-foreground">{count}</span> points · {px(tolerance)} px
            </span>
          </div>
          <Preview session={session} color={color} />
          <div className="flex flex-col gap-1.5">
            <Slider
              // The thumb is what a screen reader lands on, so its name carries the value as words.
              aria-label={`Detail: ${px(tolerance)} px, ${count} points`}
              data-testid="suggest-detail"
              min={0}
              max={LAST_STOP}
              step={1}
              value={[at]}
              onValueChange={([next]) => {
                if (next !== undefined && next !== at) onTolerance(2 ** (COARSEST - next));
              }}
            />
            {/* The ticks sit where the thumb's centre can land: inset by half its width. */}
            <span className="flex justify-between px-1.5" aria-hidden="true">
              {STOPS.map((stop) => (
                <span key={stop} className={cn("h-1.5 w-px", stop === exponent ? "bg-foreground" : "bg-border")} />
              ))}
            </span>
            <span className="flex justify-between text-[11px] text-muted-foreground" aria-hidden="true">
              <span>Coarse</span>
              <span>Fine</span>
            </span>
          </div>
          <p className="text-xs leading-snug text-pretty text-muted-foreground">
            How far the outline may stray from the model&apos;s edge. Changing it re-simplifies this proposal; nothing
            is asked again. <Kbd>[</Kbd> <Kbd>]</Kbd> step it from the canvas.
          </p>
        </PopoverContent>
      </Popover>
    </span>
  );
}

/** `1.0`, `0.5`, `0.25` — one decimal for whole pixels, the exact fraction below. */
function px(tolerance: number): string {
  return Number.isInteger(tolerance) ? tolerance.toFixed(1) : String(tolerance);
}

const PREVIEW_W = 232;
const PREVIEW_H = 88;
const PREVIEW_PAD = 8;

/**
 * The outline at this Detail, fitted into a small box: its vertices are the
 * density being chosen. The first chosen polygon of the answer — a point answer
 * has one. Drawn in the class colour over white dots, as the canvas draws it.
 */
function Preview({ session, color }: { readonly session: SuggestionState; readonly color: string }): JSX.Element {
  const polygon = session.suggestions.find(
    (one, index) => session.chosen[index] !== false && one.geometry.type === "polygon",
  )?.geometry;
  const points: readonly Point[] = polygon?.type === "polygon" ? polygon.points : [];
  if (points.length < 3) {
    return (
      <div className="grid h-22 place-items-center rounded-md bg-muted/60 text-xs text-muted-foreground" aria-hidden="true">
        No outline at this setting
      </div>
    );
  }
  const xs = points.map(([x]) => x);
  const ys = points.map(([, y]) => y);
  const minX = Math.min(...xs);
  const minY = Math.min(...ys);
  const spanX = Math.max(...xs) - minX;
  const spanY = Math.max(...ys) - minY;
  const scale = Math.min((PREVIEW_W - 2 * PREVIEW_PAD) / Math.max(spanX, 1), (PREVIEW_H - 2 * PREVIEW_PAD) / Math.max(spanY, 1));
  const offsetX = (PREVIEW_W - spanX * scale) / 2;
  const offsetY = (PREVIEW_H - spanY * scale) / 2;
  const drawn = points.map(([x, y]) => [offsetX + (x - minX) * scale, offsetY + (y - minY) * scale] as const);
  return (
    <svg
      viewBox={`0 0 ${PREVIEW_W} ${PREVIEW_H}`}
      className="h-22 w-full rounded-md bg-muted/60"
      aria-hidden="true"
      data-testid="suggest-detail-preview"
    >
      <polygon
        points={drawn.map((point) => point.join(",")).join(" ")}
        fill={color}
        fillOpacity={0.12}
        stroke={color}
        strokeWidth={1.5}
        strokeLinejoin="round"
      />
      {drawn.map(([x, y], index) => (
        <circle key={index} cx={x} cy={y} r={2.25} fill="#ffffff" stroke={color} strokeWidth={1.25} />
      ))}
    </svg>
  );
}

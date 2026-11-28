/**
 * The class distribution as a donut, for the Overview's Classes KPI hover card.
 *
 * ## What it draws
 *
 * The five largest classes as arcs in their own colours, and every class past
 * them as one grey arc ("+35 more"), so the drawing stays readable from three
 * classes to forty: hues stop being told apart past a handful, and a donut of
 * forty slivers says nothing. A legend beside it names every part with its
 * share; the hole says how many classes there are, or the share and name of the
 * part under the pointer. The footer says how concentrated the work is — "3
 * classes of 40 make 80% of annotations" — or the pointed part's figures.
 *
 * Shares are of annotations only: an asset can show several classes, so
 * per-asset shares overlap and would not sum to a whole. A class with no
 * annotations draws no arc.
 *
 * ## Motion
 *
 * The card is opened tens of times a day, so its entrance is short: the arcs
 * draw from where each starts (a dash on a `pathLength` of 100), 260ms on the
 * strong ease-out, and fade in with it. Opened from the keyboard (`instant`)
 * nothing animates; under reduced motion only the fade does. Pointing at an arc
 * or a legend row is instant: it lifts that part and quiets the rest.
 */

import { cn } from "@robomous/ui-core";
import { Tags } from "lucide-react";
import { useState, type CSSProperties, type JSX } from "react";

import { formatCount } from "../../lib/format";
import type { ShareRow } from "./ClassShareBar";
import { classShare, classesCarrying, foldClasses, type Part } from "./classShares";

const R = 46;
/** The 2px surface gap between arcs, in `pathLength` units (of 100) at this radius. */
const GAP = 1.2;

function partName(part: Part): string {
  return part.classes > 1 ? `${part.name} classes` : part.name;
}

interface Pointing {
  readonly pointed: string | null;
  readonly point: (name: string | null) => void;
}

/** The ring: an arc a part, from twelve o'clock, and the count — or the pointed part — in its hole. */
function Ring({ parts, whole, classCount, instant, pointed, point }: Pointing & { readonly parts: readonly Part[]; readonly whole: number; readonly classCount: number; readonly instant: boolean }): JSX.Element {
  const focus = parts.find((part) => part.name === pointed);
  let start = 0;
  const arcs = parts.map((part) => {
    const len = whole === 0 ? 0 : (part.annotations / whole) * 100;
    const arc = { part, from: start, len: Math.max(len - GAP, 0.6) };
    start += len;
    return arc;
  });
  return (
    <div className="relative size-[7.5rem] shrink-0">
      <svg viewBox="0 0 120 120" className="size-full -rotate-90" role="img" aria-label={parts.map((part) => `${partName(part)} ${classShare(part.annotations, whole)}`).join(", ")}>
        <circle cx="60" cy="60" r={R} fill="none" stroke="var(--color-muted)" strokeWidth="14" />
        {arcs.map(({ part, from, len }) => (
          <circle
            key={part.name}
            cx="60"
            cy="60"
            r={R}
            fill="none"
            pathLength={100}
            strokeWidth="14"
            stroke={part.color}
            strokeDashoffset={-from}
            onMouseEnter={() => point(part.name)}
            data-testid="class-donut-arc"
            className={cn(
              // Through a variable, so the entrance's starting dash still wins over it.
              "[stroke-dasharray:var(--dash)]",
              pointed !== null && pointed !== part.name && "opacity-30",
              !instant &&
                "transition-[stroke-dasharray,opacity] duration-[260ms] ease-[cubic-bezier(0.23,1,0.32,1)] starting:opacity-0 motion-safe:starting:[stroke-dasharray:0_100]",
            )}
            style={{ "--dash": `${len} ${100 - len}` } as CSSProperties}
          />
        ))}
      </svg>
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center tabular-nums">
        <span className="text-lg leading-6 font-semibold tracking-tight">{focus === undefined ? formatCount(classCount) : classShare(focus.annotations, whole)}</span>
        <span className="max-w-16 truncate text-[11px] text-muted-foreground">{focus === undefined ? (classCount === 1 ? "class" : "classes") : focus.name}</span>
      </div>
    </div>
  );
}

/** Every part by name with its share; pointing or focusing a row lifts its arc. */
function Legend({ parts, whole, pointed, point }: Pointing & { readonly parts: readonly Part[]; readonly whole: number }): JSX.Element {
  return (
    <ul className="flex min-w-0 flex-1 flex-col gap-0.5" aria-label="Classes, largest first">
      {parts.map((part) => (
        <li
          key={part.name}
          tabIndex={0}
          onMouseEnter={() => point(part.name)}
          onFocus={() => point(part.name)}
          onBlur={() => point(null)}
          aria-label={`${partName(part)}: ${classShare(part.annotations, whole)} of annotations`}
          data-testid="class-donut-row"
          className={cn("flex h-5 items-center gap-2 rounded-sm px-1 text-xs outline-none focus-visible:ring-2 focus-visible:ring-ring/50", pointed === part.name && "bg-muted")}
        >
          <span aria-hidden="true" className="size-2 shrink-0 rounded-full" style={{ background: part.color }} />
          <span className={cn("min-w-0 flex-1 truncate", part.classes > 1 && "text-muted-foreground")}>{part.classes > 1 ? `+${part.name}` : part.name}</span>
          <span className="text-muted-foreground tabular-nums">{classShare(part.annotations, whole)}</span>
        </li>
      ))}
    </ul>
  );
}

/** The footer: the pointed part's figures, or how few classes make 80% of the annotations. */
function Said({ focus, whole, carrying, classCount }: { readonly focus: Part | undefined; readonly whole: number; readonly carrying: number | null; readonly classCount: number }): JSX.Element {
  return (
    <p className="flex h-5 min-w-0 items-center border-t pt-2 text-xs text-muted-foreground tabular-nums" aria-live="polite" data-testid="class-donut-said">
      {focus !== undefined ? (
        <span className="min-w-0 truncate">
          <span className="font-medium text-foreground">{classShare(focus.annotations, whole)}</span> <span className="text-foreground">{partName(focus)}</span> ·{" "}
          {formatCount(focus.annotations)} annotations
          {focus.classes === 1 && ` on ${formatCount(focus.images)} ${focus.images === 1 ? "asset" : "assets"}`}
        </span>
      ) : carrying !== null ? (
        <span className="min-w-0 truncate">
          <span className="font-medium text-foreground">{carrying === 1 ? "1 class" : `${formatCount(carrying)} classes`}</span> of {formatCount(classCount)}{" "}
          {carrying === 1 ? "makes" : "make"} 80% of annotations
        </span>
      ) : null}
    </p>
  );
}

export function ClassDonut({
  rows,
  totalAnnotations,
  classCount = rows.length,
  instant = false,
}: {
  /** Ranked, largest first. */
  readonly rows: readonly ShareRow[];
  readonly totalAnnotations: number;
  /** The classes the KPI counts — the same number its cell says. */
  readonly classCount?: number;
  /** Opened from the keyboard: arrive at once. */
  readonly instant?: boolean;
}): JSX.Element {
  const [pointed, setPointed] = useState<string | null>(null);
  const parts = foldClasses(rows);
  const whole = totalAnnotations;
  return (
    <div className="flex flex-col gap-3" data-testid="class-donut">
      <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
        <Tags aria-hidden="true" strokeWidth={1.75} className="size-3.5" />
        <span className="font-medium text-foreground">Classes</span>
        <span className="tabular-nums">{formatCount(classCount)}</span>
        <span className="ml-auto tabular-nums">
          {formatCount(whole)} {whole === 1 ? "annotation" : "annotations"}
        </span>
      </div>
      {parts.length === 0 ? (
        <p className="py-6 text-center text-xs text-muted-foreground">No annotations yet.</p>
      ) : (
        <div className="flex items-center gap-4" onMouseLeave={() => setPointed(null)}>
          <Ring parts={parts} whole={whole} classCount={classCount} instant={instant} pointed={pointed} point={setPointed} />
          <Legend parts={parts} whole={whole} pointed={pointed} point={setPointed} />
        </div>
      )}
      <Said focus={parts.find((part) => part.name === pointed)} whole={whole} carrying={parts.length === 0 ? null : classesCarrying(rows, whole)} classCount={classCount} />
    </div>
  );
}

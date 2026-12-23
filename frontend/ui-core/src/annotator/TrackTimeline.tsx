/**
 * One sequence's timeline: a cell per occurrence, never per asset, so a frame
 * whose bytes repeat at two positions is two cells. The followed track's
 * observations fill the main row, a previewed proposal draws a dashed row of its
 * own beneath it, and the frame's progress tints a thin strip above. A row of
 * marks says, by icon and in the cell's name, which frames are reviewed
 * keyframes and what a propagation proposed where.
 *
 * A press opens the cell's frame through the page's save-first path; a frame
 * another job holds cannot be opened from here and says so.
 */

import { cn } from "@robomous/ui-core";
import { Check, ChevronsDown, CircleDashed, Diamond, Minus, TriangleAlert, X, type LucideIcon } from "lucide-react";
import { useEffect, useRef, useState, type JSX, type KeyboardEvent } from "react";

import { progressCellClass } from "../screens/batchState";
import type { AssetProgress } from "../screens/queries";
import { cellWords, type CellSign, type SequenceMark, type TimelineCell } from "./trackTimelineModel";

const MARK_ICON: Readonly<Record<SequenceMark, { readonly Icon: LucideIcon; readonly tone: string }>> = {
  keyframe: { Icon: Diamond, tone: "text-foreground" },
  pending: { Icon: CircleDashed, tone: "text-info" },
  accepted: { Icon: Check, tone: "text-success" },
  stale: { Icon: TriangleAlert, tone: "text-warning" },
  rejected: { Icon: X, tone: "text-muted-foreground" },
  gap: { Icon: Minus, tone: "text-muted-foreground" },
};

/** A mark's icon: its shape says what it is, so the colour is never the only cue. */
export function SequenceMarkIcon({ mark, className }: { readonly mark: SequenceMark; readonly className?: string }): JSX.Element {
  const { Icon, tone } = MARK_ICON[mark];
  return <Icon aria-hidden="true" data-mark={mark} className={cn("size-4 shrink-0", tone, className)} strokeWidth={2.5} />;
}

/** A score low for its run: its own shape, apart from every mark, stale included. */
export function LowScoreIcon({ className }: { readonly className?: string }): JSX.Element {
  return <ChevronsDown aria-hidden="true" data-low="" className={cn("size-3 shrink-0 text-foreground", className)} strokeWidth={2.5} />;
}

const BOX: Readonly<Record<TimelineCell["state"] | "outsideObserved", string>> = {
  observed: "bg-primary",
  gap: "border border-muted-foreground/45 bg-muted",
  outside: "border border-dashed border-muted-foreground/60",
  outsideObserved: "border border-primary/60 bg-primary/20",
};
const GHOST = "border border-dashed border-info bg-info/30";
const STOP = "border-l-2 border-warning";
const CURRENT = "ring-2 ring-ring";
const LOCKED = "opacity-60";
const RANGE = "bg-foreground/40";
const MISSING = "relative before:absolute before:inset-y-0 before:w-px before:bg-muted-foreground before:content-['']";

/** A sign as the cell draws it, small, for the legend and the help. */
export function TimelineSign({ sign, progress = "annotated" }: { readonly sign: CellSign; readonly progress?: AssetProgress }): JSX.Element {
  const box = "size-3 shrink-0 rounded-[2px]";
  switch (sign) {
    case "progress":
      return <span aria-hidden="true" data-sign={sign} className={cn("h-1 w-3 shrink-0 rounded-[1px]", progressCellClass(progress))} />;
    case "observed":
    case "gap":
    case "outside":
    case "outsideObserved":
      return <span aria-hidden="true" data-sign={sign} className={cn(box, BOX[sign])} />;
    case "locked":
      return <span aria-hidden="true" data-sign={sign} className={cn(box, BOX.observed, LOCKED)} />;
    case "current":
      return <span aria-hidden="true" data-sign={sign} className={cn(box, BOX.gap, CURRENT)} />;
    case "missing":
      return <span aria-hidden="true" data-sign={sign} className={cn("h-3 w-px shrink-0 before:left-0", MISSING)} />;
    case "stop":
      return <span aria-hidden="true" data-sign={sign} className={cn(box, BOX.gap, STOP)} />;
    case "ghost":
      return <span aria-hidden="true" data-sign={sign} className={cn("h-2 w-3 shrink-0 rounded-[2px]", GHOST)} />;
    case "low":
      return <LowScoreIcon />;
    case "range":
      return <span aria-hidden="true" data-sign={sign} className={cn("h-0.5 w-3 shrink-0", RANGE)} />;
  }
}

export interface TrackTimelineProps {
  readonly cells: readonly TimelineCell[];
  /** Whether a proposal is previewed, so its row is drawn even where it has no box. */
  readonly ghosted: boolean;
  readonly label: string;
  readonly onOpen: (cell: TimelineCell) => void;
}

const OUTSIDE = "Another job holds this frame — it cannot be opened here.";

export function TrackTimeline({ cells, ghosted, label, onOpen }: TrackTimelineProps): JSX.Element {
  const currentIndex = Math.max(0, cells.findIndex((one) => one.current));
  // The roving cursor holds only while the current frame is the one it was moved under.
  const [moved, setMoved] = useState<{ readonly cursor: number; readonly under: number } | null>(null);
  const cursor = moved !== null && moved.under === currentIndex ? moved.cursor : currentIndex;
  const setCursor = (to: number): void => setMoved({ cursor: to, under: currentIndex });
  const strip = useRef<HTMLDivElement>(null);
  const at = Math.min(cursor, cells.length - 1);
  const marked = cells.some((one) => one.mark !== null || one.low);
  const anyLow = cells.some((one) => one.low);

  useEffect(() => {
    const held = document.activeElement;
    // A proposal row that kept the focus across the step stays in view instead.
    if (strip.current?.closest("dialog")?.contains(held) && !strip.current.contains(held)) return;
    const current = strip.current?.querySelector<HTMLElement>('[data-current="true"]');
    current?.scrollIntoView?.({ block: "nearest", inline: "center" });
  }, [currentIndex]);

  function move(to: number): void {
    const next = Math.max(0, Math.min(cells.length - 1, to));
    setCursor(next);
    strip.current?.querySelectorAll<HTMLElement>("[data-cell]")[next]?.focus();
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>): void {
    const moves: Readonly<Record<string, number>> = { ArrowLeft: at - 1, ArrowRight: at + 1, Home: 0, End: cells.length - 1 };
    const to = moves[event.key];
    if (to === undefined) return;
    event.preventDefault();
    event.stopPropagation();
    move(to);
  }

  if (cells.length === 0) {
    return (
      <p className="px-1 text-xs text-muted-foreground" data-testid="track-timeline-empty">
        This sequence has no frames to show.
      </p>
    );
  }

  return (
    <div
      ref={strip}
      role="toolbar"
      aria-label={label}
      aria-orientation="horizontal"
      data-testid="track-timeline"
      className="grid grid-cols-[repeat(auto-fill,minmax(1.25rem,1fr))] items-end gap-px pb-1 pointer-coarse:grid-cols-[repeat(auto-fill,minmax(1.5rem,1fr))]"
      onKeyDown={onKeyDown}
    >
      {cells.map((cell, index) => {
        const words = cellWords(cell);
        const outside = cell.jobIndex === null;
        return (
          <button
            key={cell.key}
            type="button"
            data-cell
            data-testid={`track-cell-${cell.occurrenceId}`}
            data-state={cell.state}
            data-current={cell.current || undefined}
            data-ghost={cell.ghost === null ? undefined : true}
            data-stop={cell.stop || undefined}
            data-mark={cell.mark ?? undefined}
            data-low={cell.low || undefined}
            tabIndex={index === at ? 0 : -1}
            aria-label={words}
            aria-current={cell.current ? "location" : undefined}
            aria-disabled={outside || undefined}
            title={outside ? `${words}. ${OUTSIDE}` : words}
            onFocus={() => setCursor(index)}
            onClick={() => {
              if (!outside) onOpen(cell);
            }}
            className={cn(
              "flex min-w-0 flex-col gap-px rounded-sm p-px outline-none focus-visible:ring-2 focus-visible:ring-foreground",
              cell.missingBefore > 0 && cn(MISSING, "before:-left-px"),
              cell.current && CURRENT,
              cell.stop && STOP,
              outside && "cursor-not-allowed",
            )}
          >
            <span
              aria-hidden="true"
              className={cn("h-1 w-full rounded-[1px]", outside ? "bg-transparent" : progressCellClass(cell.progress as AssetProgress | null))}
            />
            <span
              aria-hidden="true"
              className={cn(
                "h-4 w-full rounded-[2px] pointer-coarse:h-6",
                cell.state === "outside" && cell.observed ? BOX.outsideObserved : BOX[cell.state],
                cell.locked !== null && cell.state !== "outside" && LOCKED,
              )}
            />
            {ghosted && (
              <span
                aria-hidden="true"
                data-testid={cell.ghost === null ? undefined : `track-ghost-${cell.occurrenceId}`}
                className={cn("h-2 w-full rounded-[2px]", cell.ghost === null ? "bg-transparent" : GHOST)}
              />
            )}
            {marked && (
              <>
                <span aria-hidden="true" className="flex h-4 w-full items-center justify-center">
                  {cell.mark !== null && <SequenceMarkIcon mark={cell.mark} />}
                </span>
                {anyLow && (
                  <span aria-hidden="true" className="flex h-3.5 w-full items-center justify-center">
                    {cell.low && <LowScoreIcon className="size-3.5" />}
                  </span>
                )}
              </>
            )}
            <span aria-hidden="true" className={cn("h-0.5 w-full", cell.inRange ? RANGE : "bg-transparent")} />
          </button>
        );
      })}
    </div>
  );
}

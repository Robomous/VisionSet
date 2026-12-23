/**
 * `spatial_distribution` as the picture it was cut from: every cell of the grid
 * asked for, the empty ones included, since the server lists only those that hold
 * a label. One tab stop, the arrows walk in two dimensions, and a cell that holds
 * labels selects its bucket.
 */

import { CircleDot } from "lucide-react";
import { useRef, useState, type JSX, type KeyboardEvent } from "react";

import { cn } from "@robomous/ui-core";

import { formatCount } from "../../../lib/format";
import type { AnalyticsBucket } from "../../analyticsQueries";
import { BINS } from "./analyticsState";
import { bucketId, bucketLabel, metricLabel, valueText } from "./analyticsWords";
import { selectionOf, type BucketChartProps } from "./bucketListbox";

const AXIS = Array.from({ length: BINS }, (_, at) => at);
const LEGEND_STEPS = [0, 0.25, 0.5, 0.75, 1];
const FAINTEST = 0.18;
const DARKEST = 0.88;

function shade(value: number, max: number): number {
  return FAINTEST + (DARKEST - FAINTEST) * (max === 0 ? 0 : value / max);
}

interface At {
  readonly x: number;
  readonly y: number;
}

export function SpatialGrid({ result, state, dispatch, holding, cells }: BucketChartProps & { readonly cells: ReadonlyMap<string, AnalyticsBucket> }): JSX.Element {
  const ref = useRef<HTMLDivElement>(null);
  const selected = [...cells.values()].find((one) => bucketId(one) === state.bucket?.id);
  const [active, setActive] = useState<At>(() => {
    const [x = 0, y = 0] = selected?.key.split(",").map(Number) ?? [];
    return { x, y };
  });
  const values = [...cells.values()].map((one) => one.value);
  const max = Math.max(...values);
  const min = Math.min(...values);
  const title = metricLabel(result.metric);

  function choose(bucket: AnalyticsBucket | undefined): void {
    if (bucket !== undefined) dispatch({ type: "bucket", bucket: selectionOf(bucket, bucketLabel(result, bucket)) });
  }

  function onKey(event: KeyboardEvent<HTMLElement>, { x, y }: At): void {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    const moves: Record<string, At> = {
      ArrowLeft: { x: x - 1, y },
      ArrowRight: { x: x + 1, y },
      ArrowUp: { x, y: y - 1 },
      ArrowDown: { x, y: y + 1 },
      Home: { x: 0, y },
      End: { x: BINS - 1, y },
    };
    const to = moves[event.key];
    if (to !== undefined) {
      const inside = (at: number): number => Math.max(0, Math.min(BINS - 1, at));
      ref.current?.querySelectorAll<HTMLElement>('[role="gridcell"]')[inside(to.y) * BINS + inside(to.x)]?.focus();
    } else if (event.key === "Enter" || event.key === " ") choose(cells.get(`${x},${y}`));
    else if (event.key === "Escape" && state.bucket !== null) dispatch({ type: "bucket", bucket: null });
    else return;
    event.preventDefault();
  }

  return (
    <figure className="flex flex-col gap-2" data-testid="analytics-spatial">
      <figcaption className="text-xs text-pretty text-muted-foreground">
        {title}
        {result.unit === null ? "" : ` · in ${result.unit}`} · the picture cut into {BINS} by {BINS} cells, the image&rsquo;s top left at the top left
      </figcaption>
      <div ref={ref} role="grid" aria-label={title} className="flex w-full max-w-md flex-col gap-px p-1" data-testid="analytics-chart">
        {AXIS.map((y) => (
          <div key={y} role="row" className="flex gap-px">
            {AXIS.map((x) => {
              const bucket = cells.get(`${x},${y}`);
              const chosen = bucket !== undefined && bucket === selected;
              const holds = bucket !== undefined && holding.has(bucketId(bucket));
              const label =
                bucket === undefined
                  ? `Column ${x + 1}, row ${y + 1}: no labels`
                  : `${bucketLabel(result, bucket)}: ${valueText(bucket.value)}, ${formatCount(bucket.assets)} ${bucket.assets === 1 ? "asset" : "assets"}${holds ? ", holds the picked asset" : ""}`;
              return (
                <div
                  key={x}
                  role="gridcell"
                  aria-label={label}
                  title={label}
                  {...(bucket === undefined ? {} : { "aria-selected": chosen })}
                  tabIndex={x === active.x && y === active.y ? 0 : -1}
                  data-testid={`analytics-cell-${x}-${y}`}
                  data-holds={holds || undefined}
                  onFocus={() => setActive({ x, y })}
                  onClick={() => choose(bucket)}
                  onKeyDown={(event) => onKey(event, { x, y })}
                  className={cn(
                    "relative flex aspect-square min-w-0 flex-1 items-center justify-center rounded-[2px] outline-foreground focus-visible:z-20 focus-visible:ring-2 focus-visible:ring-background focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-dashed not-focus-visible:outline-none",
                    bucket === undefined ? "border border-border/60" : "cursor-pointer",
                    chosen && "z-10 ring-2 ring-foreground ring-offset-2 ring-offset-background focus-visible:ring-foreground focus-visible:outline-offset-5",
                  )}
                >
                  {bucket !== undefined && <span aria-hidden="true" className="absolute inset-0 rounded-[2px] bg-foreground" style={{ opacity: shade(bucket.value, max) }} />}
                  {holds && (
                    <span aria-hidden="true" className="relative rounded-full bg-background" data-testid={`analytics-holds-${x}-${y}`}>
                      <CircleDot className="size-3 text-foreground" strokeWidth={2} />
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground tabular-nums" data-testid="analytics-spatial-legend">
        <span className="flex items-center gap-1.5">
          <span aria-hidden="true" className="size-3 rounded-[2px] border border-border/60" />
          No labels
        </span>
        <span className="flex items-center gap-1.5">
          {min !== max && valueText(min)}
          <span aria-hidden="true" className="flex gap-px">
            {(min === max ? [1] : LEGEND_STEPS).map((step) => (
              <span key={step} className="size-3 rounded-[2px] bg-foreground" style={{ opacity: shade(min + (max - min) * step, max) }} />
            ))}
          </span>
          {valueText(max)} {max === 1 ? "label" : "labels"} in a cell
        </span>
      </div>
      <p className="text-xs text-muted-foreground tabular-nums" data-testid="analytics-spatial-readout">
        {selected === undefined
          ? "Select a cell to see its assets."
          : `Selected ${bucketLabel(result, selected)}: ${valueText(selected.value)} ${selected.value === 1 ? "label" : "labels"}, ${formatCount(selected.assets)} ${selected.assets === 1 ? "asset" : "assets"}.`}
      </p>
    </figure>
  );
}

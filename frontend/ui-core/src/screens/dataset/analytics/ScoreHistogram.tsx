/**
 * A numeric-bin answer as a histogram: one column per bin, its height the bin's
 * value, the bin edges on the axis, and the thresholds the provenance names
 * drawn where they fall. Every bin stays a bucket with its own selection token,
 * so a column selects exactly what the list rendering of the same answer would.
 */

import { CircleDot } from "lucide-react";
import type { JSX } from "react";

import { cn } from "@robomous/ui-core";

import { formatCount } from "../../../lib/format";
import type { AnalyticsBucket, AnalyticsResult } from "../../analyticsQueries";
import { bucketId, bucketLabel, edgeText, groupLabel, metricLabel, scoreMarks, valueText, type ScoreThreshold } from "./analyticsWords";
import { selectionOf, useBucketListbox, type BucketChartProps } from "./bucketListbox";

interface Bins {
  readonly bins: readonly AnalyticsBucket[];
  readonly low: number;
  readonly high: number;
}

/** The answer's bins in numeric order with their range, or null when its keys and edges do not form a histogram. */
export function histogramOf(result: AnalyticsResult): Bins | null {
  const edges = result.histogram?.edges;
  if (edges === undefined || edges.length !== result.buckets.length + 1 || result.buckets.length === 0) return null;
  const bins = [...result.buckets].sort((a, b) => Number(a.key) - Number(b.key));
  if (bins.some((one, at) => Number(one.key) !== at || one.facet !== null)) return null;
  const low = edges[0];
  const high = edges[edges.length - 1];
  return low === undefined || high === undefined ? null : { bins, low, high };
}

function assets(count: number): string {
  return `${formatCount(count)} ${count === 1 ? "asset" : "assets"}`;
}

export function ScoreHistogram({ result, state, dispatch, holding, bins: { bins, low, high } }: BucketChartProps & { readonly bins: Bins }): JSX.Element {
  const axis = result.group_by === null ? metricLabel(result.metric) : groupLabel(result.group_by);
  const title = result.group_by === null ? axis : `${metricLabel(result.metric)} · ${axis.toLowerCase()}`;
  const max = Math.max(...bins.map((one) => Math.abs(one.value)), 0);
  const selectedAt = bins.findIndex((one) => bucketId(one) === state.bucket?.id);
  const selected = bins[selectedAt];
  const name = (bucket: AnalyticsBucket): string => `${axis} ${bucketLabel(result, bucket)}`;
  const listbox = useBucketListbox<HTMLUListElement>(
    bins.length,
    selectedAt,
    (at) => {
      const bucket = bins[at];
      if (bucket !== undefined) dispatch({ type: "bucket", bucket: selectionOf(bucket, name(bucket)) });
    },
    dispatch,
    state.bucket !== null,
  );
  const span = high - low;
  const at = (value: number): number => (span === 0 ? 0 : ((value - low) / span) * 100);
  const marks = scoreMarks(result);
  const middle = bins.length >= 4 ? result.histogram?.edges[Math.floor(bins.length / 2)] : undefined;

  return (
    <figure className="flex flex-col gap-2" data-testid="analytics-histogram">
      <figcaption className="text-xs text-muted-foreground">
        {title}
        {result.unit === null ? "" : ` · in ${result.unit}`}
      </figcaption>
      <div className="relative">
        <ul
          ref={listbox.ref}
          role="listbox"
          aria-label={title}
          aria-orientation="horizontal"
          className="grid h-40 items-stretch gap-px border-b border-border"
          style={{ gridTemplateColumns: `repeat(${bins.length}, minmax(0, 1fr))` }}
          data-testid="analytics-chart"
        >
          {bins.map((bucket, index) => {
            const id = bucketId(bucket);
            const chosen = state.bucket?.id === id;
            const holds = holding.has(id);
            const share = max === 0 ? 0 : (Math.abs(bucket.value) / max) * 100;
            const label = `${name(bucket)}: ${valueText(bucket.value)}, ${assets(bucket.assets)}${holds ? ", holds the picked asset" : ""}`;
            return (
              <li
                key={id}
                role="option"
                aria-selected={chosen}
                aria-label={label}
                title={label}
                tabIndex={index === listbox.tabStop ? 0 : -1}
                data-testid={`analytics-bucket-${index}`}
                data-holds={holds || undefined}
                onClick={() => listbox.press(index)}
                onKeyDown={(event) => listbox.onKey(event, index)}
                className={cn(
                  "relative flex cursor-pointer flex-col justify-end rounded-t-sm outline-none hover:bg-muted/60 focus-visible:ring-2 focus-visible:ring-ring/50",
                  chosen && "bg-muted",
                )}
              >
                {holds && <CircleDot aria-hidden="true" className="absolute top-1 left-1/2 size-3 -translate-x-1/2 text-foreground" strokeWidth={2} data-testid={`analytics-holds-${index}`} />}
                <span
                  aria-hidden="true"
                  className={cn("block w-full rounded-t-[2px]", chosen ? "bg-primary" : holds ? "bg-foreground/70" : "bg-muted-foreground/70", bucket.value !== 0 && "min-h-0.5")}
                  style={{ height: `${share}%` }}
                />
              </li>
            );
          })}
        </ul>
        {marks
          .filter((one) => one.value >= low && one.value <= high)
          .map((one) => (
            <span
              key={one.name}
              aria-hidden="true"
              className="pointer-events-none absolute inset-y-0 border-l border-dashed border-foreground/60"
              style={{ left: `${at(one.value)}%` }}
              data-testid={`analytics-mark-${one.name}`}
            />
          ))}
      </div>
      <div aria-hidden="true" className="relative flex justify-between text-xs text-muted-foreground tabular-nums">
        <span>{edgeText(result, low)}</span>
        {middle !== undefined && (
          <span className="absolute -translate-x-1/2" style={{ left: `${at(middle)}%` }}>
            {edgeText(result, middle)}
          </span>
        )}
        <span>{edgeText(result, high)}</span>
      </div>
      <p className="text-xs text-pretty text-muted-foreground tabular-nums" data-testid="analytics-histogram-readout">
        {selected === undefined ? `${axis}, ${formatCount(bins.length)} equal bins, each holding its lower edge but not its upper one, the last holding both. Select one to see its assets.` : `Selected ${name(selected)}: ${assets(selected.assets)}.`}
      </p>
      {marks.length > 0 && <MarkLegend marks={marks} low={low} high={high} />}
    </figure>
  );
}

function MarkLegend({ marks, low, high }: { readonly marks: readonly ScoreThreshold[]; readonly low: number; readonly high: number }): JSX.Element {
  return (
    <ul className="flex flex-col gap-0.5 text-xs text-muted-foreground" data-testid="analytics-marks">
      {marks.map((one) => (
        <li key={one.name} className="flex items-center gap-1.5 tabular-nums">
          <span aria-hidden="true" className="h-3 border-l border-dashed border-foreground/60" />
          {one.label} {valueText(one.value)}
          {one.value < low || one.value > high ? ", outside the range measured" : ""}
        </li>
      ))}
    </ul>
  );
}

import type { AnalyticsBucket, AnalyticsResult } from "../../analyticsQueries";
import { BINS } from "./analyticsState";

const KEY = /^(0|[1-9]\d*),(0|[1-9]\d*)$/;

/** The answer's non-empty cells by `x,y` key, or null when a key does not name one cell of the grid asked for. */
export function spatialGridOf(result: AnalyticsResult): ReadonlyMap<string, AnalyticsBucket> | null {
  if (result.metric !== "spatial_distribution") return null;
  const cells = new Map<string, AnalyticsBucket>();
  for (const bucket of result.buckets) {
    const at = KEY.exec(bucket.key);
    if (at === null || Number(at[1]) >= BINS || Number(at[2]) >= BINS || bucket.facet !== null || cells.has(bucket.key)) return null;
    cells.set(bucket.key, bucket);
  }
  return cells;
}

/** A partial grid reads as an empty region of the image, so it is never drawn. */
export function awaitsWholeGrid(result: AnalyticsResult): boolean {
  return result.metric === "spatial_distribution" && result.next_cursor !== null;
}

export type ChartNoun = "bar" | "cell";

export function chartNoun(result: AnalyticsResult | undefined): ChartNoun {
  return result !== undefined && spatialGridOf(result) !== null ? "cell" : "bar";
}

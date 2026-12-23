import type { AnalyticsBucket, AnalyticsResult } from "../../analyticsQueries";
import { bucketLabel, groupLabel, metricLabel } from "./analyticsWords";

export interface Bins {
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

/** What a histogram's columns measure: "Width", "Model confidence". */
export function axisLabel(result: AnalyticsResult): string {
  return result.group_by === null ? metricLabel(result.metric) : groupLabel(result.group_by);
}

/** A selected bar's name: a histogram's column says what its range is of. */
export function barName(result: AnalyticsResult, bucket: AnalyticsBucket): string {
  const label = bucketLabel(result, bucket);
  return histogramOf(result) === null ? label : `${axisLabel(result)} ${label}`;
}

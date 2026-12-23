/**
 * What the Analytics view is showing: the metric, its grouping, the shared
 * filters, the bucket selected in the chart and the occurrence picked in the
 * gallery.
 *
 * Component state, held by `useAnalyticsViewState`: the view is a lens on the
 * version already open, not a place (`navigation.md`, *Not everything
 * selectable is a place*). The hook is the one seam where a host could later
 * keep the same state in its URL — the reducer stays as it is.
 *
 * A selection is the server's: a bucket is held by its selection token, and an
 * occurrence by `(asset_id, occurrence_id)`. Anything that changes what was
 * measured — the metric, the grouping, a filter — drops both, because the
 * tokens minted for the old answer name other occurrences.
 */

import { useReducer } from "react";

import type { GeometryType } from "../../queries";
import type { AnalyticsGroupBy, AnalyticsMetric, AnalyticsQueryBody, OccurrenceRef } from "../../analyticsQueries";

export type SplitFold = "train" | "val" | "test";

export interface AnalyticsFilters {
  readonly labelClass: string | null;
  readonly geometry: GeometryType | null;
  readonly split: SplitFold | null;
}

export interface SelectedBucket {
  /** The bucket's key and facet together: a bucket's identity within one answer. */
  readonly id: string;
  readonly label: string;
  readonly token: string;
  readonly assets: number;
}

export interface AnalyticsViewState {
  readonly metric: AnalyticsMetric;
  readonly groupBy: AnalyticsGroupBy | null;
  readonly filters: AnalyticsFilters;
  readonly bucket: SelectedBucket | null;
  readonly picked: OccurrenceRef | null;
}

export type AnalyticsAction =
  | { readonly type: "metric"; readonly metric: AnalyticsMetric }
  | { readonly type: "groupBy"; readonly groupBy: AnalyticsGroupBy | null }
  | { readonly type: "filter"; readonly filters: Partial<AnalyticsFilters> }
  | { readonly type: "clearFilters" }
  | { readonly type: "bucket"; readonly bucket: SelectedBucket | null }
  /** The selected bucket, re-read: the same key under a newly minted token. */
  | { readonly type: "rebucket"; readonly token: string; readonly assets: number }
  | { readonly type: "pick"; readonly occurrence: OccurrenceRef | null }
  | { readonly type: "reset" };

export const NO_FILTERS: AnalyticsFilters = { labelClass: null, geometry: null, split: null };

export const INITIAL_ANALYTICS: AnalyticsViewState = {
  metric: "class_counts",
  groupBy: null,
  filters: NO_FILTERS,
  bucket: null,
  picked: null,
};

/** The occurrence's identity, as a string a list can key by. */
export function occurrenceKey(occurrence: OccurrenceRef): string {
  return `${occurrence.asset_id}:${occurrence.occurrence_id ?? "-"}`;
}

export function sameOccurrence(a: OccurrenceRef | null, b: OccurrenceRef | null): boolean {
  return a !== null && b !== null && occurrenceKey(a) === occurrenceKey(b);
}

export function appliedFilters(filters: AnalyticsFilters): number {
  return [filters.labelClass, filters.geometry, filters.split].filter((one) => one !== null).length;
}

const UNSELECTED = { bucket: null, picked: null } as const;

export function analyticsReducer(state: AnalyticsViewState, action: AnalyticsAction): AnalyticsViewState {
  switch (action.type) {
    case "metric":
      return action.metric === state.metric ? state : { ...state, metric: action.metric, groupBy: null, ...UNSELECTED };
    case "groupBy":
      return action.groupBy === state.groupBy ? state : { ...state, groupBy: action.groupBy, ...UNSELECTED };
    case "filter":
      return { ...state, filters: { ...state.filters, ...action.filters }, ...UNSELECTED };
    case "clearFilters":
      return { ...state, filters: NO_FILTERS, ...UNSELECTED };
    case "bucket":
      // A second press on the selected bucket clears it.
      return { ...state, bucket: action.bucket !== null && action.bucket.id === state.bucket?.id ? null : action.bucket, picked: null };
    case "rebucket":
      return state.bucket === null ? state : { ...state, bucket: { ...state.bucket, token: action.token, assets: action.assets } };
    case "pick":
      return { ...state, picked: sameOccurrence(action.occurrence, state.picked) ? null : action.occurrence };
    case "reset":
      return { ...INITIAL_ANALYTICS, metric: state.metric, groupBy: state.groupBy };
  }
}

/** The seam: today component state; a host that wants the view in its URL replaces this hook alone. */
export function useAnalyticsViewState(initial: AnalyticsViewState = INITIAL_ANALYTICS): readonly [AnalyticsViewState, (action: AnalyticsAction) => void] {
  return useReducer(analyticsReducer, initial);
}

/**
 * Metric knobs the analytics page documents, not legality: `quality_issue_counts`
 * and `image_quality_distribution` decode images and so need `compute`, and
 * `diversity` and `embedding_score_distribution` compare the curated model's
 * stored vectors. Every other metric reads stored evidence.
 */
const KNOBS: Partial<Record<AnalyticsMetric, Partial<AnalyticsQueryBody>>> = {
  quality_issue_counts: { mode: "compute" },
  image_quality_distribution: { mode: "compute" },
  diversity: { embedding_model: "curated" },
  embedding_score_distribution: { embedding_model: "curated" },
};

/** Buckets per page: the most the API gives, because every page reads the whole scope. */
export const BUCKET_LIMIT = 200;

/** Bins a histogram is asked for, and the cells on each side of the spatial grid. */
export const BINS = 20;

export function queryBody(state: AnalyticsViewState): AnalyticsQueryBody {
  const { labelClass, geometry, split } = state.filters;
  return {
    metric: state.metric,
    filters: {
      classes: labelClass === null ? [] : [labelClass],
      geometry_kinds: geometry === null ? [] : [geometry],
      splits: split === null ? [] : [split],
    },
    group_by: state.groupBy,
    bins: BINS,
    limit: BUCKET_LIMIT,
    cursor: null,
    mode: "read",
    embedding_model: null,
    ...KNOBS[state.metric],
  };
}

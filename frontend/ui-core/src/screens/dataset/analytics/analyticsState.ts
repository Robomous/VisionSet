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
 * tokens minted for the old answer name other occurrences. The embedding map's
 * points are the exception in kind, not in rule: they name their own assets, and
 * a map drawn again drops them.
 */

import { useReducer } from "react";

import type { GeometryType } from "../../queries";
import type { AnalyticsGroupBy, AnalyticsMetric, AnalyticsQueryBody, OccurrenceRef, ProjectionKind } from "../../analyticsQueries";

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

/** The embedding map, open in place of a metric: it is no metric of the server's. */
export interface EmbeddingMapState {
  readonly kind: ProjectionKind;
  /** The drawing on screen, by `drawingOf`; null until the first one arrives. */
  readonly drawn: string | null;
  /** The drawing changed under the person, who has not selected on the new one yet. */
  readonly redrawn: boolean;
  /** The selected points, by `pointId`. */
  readonly points: readonly string[];
}

/** The saved view this one was opened from, while it still shows what that view holds. */
export interface OpenedView {
  readonly name: string;
  /** The saved bar's key, or null for everything counted. */
  readonly bucket: string | null;
  readonly step: "seeking" | "shown" | "gone";
  /** The model whose vectors the view was saved to compare. */
  readonly model: { readonly model_id: string; readonly revision: string; readonly preprocessing_hash: string } | null;
}

/** A bar of the open version kept to compare: its token still names its assets once the measure moves on. */
export interface KeptBar {
  readonly token: string;
  /** The bar and what was measured when it was kept. */
  readonly label: string;
  /** The version it was kept in. */
  readonly title: string;
}

/** One side of a comparison: a whole version by its id, or a kept bar by its token. */
export interface CompareSide {
  readonly kind: "version" | "kept";
  readonly id: string;
}

export type SideRole = "baseline" | "proposed";

export type Comparison = Readonly<Record<SideRole, CompareSide>>;

export function sameSide(a: CompareSide, b: CompareSide): boolean {
  return a.kind === b.kind && a.id === b.id;
}

export interface AnalyticsViewState {
  readonly metric: AnalyticsMetric;
  readonly map: EmbeddingMapState | null;
  readonly groupBy: AnalyticsGroupBy | null;
  readonly filters: AnalyticsFilters;
  readonly bucket: SelectedBucket | null;
  readonly picked: GalleryOccurrence | null;
  readonly saved: OpenedView | null;
  /** The two sides being compared, in place of the open version's own answer. */
  readonly compare: Comparison | null;
  readonly kept: readonly KeptBar[];
}

export type AnalyticsAction =
  | { readonly type: "metric"; readonly metric: AnalyticsMetric }
  | { readonly type: "map"; readonly kind: ProjectionKind }
  | { readonly type: "drawn"; readonly drawing: string }
  | { readonly type: "points"; readonly points: readonly string[] }
  | { readonly type: "groupBy"; readonly groupBy: AnalyticsGroupBy | null }
  | { readonly type: "filter"; readonly filters: Partial<AnalyticsFilters> }
  | { readonly type: "clearFilters" }
  | { readonly type: "bucket"; readonly bucket: SelectedBucket | null }
  /** The selected bucket, re-read: the same key under a newly minted token. */
  | { readonly type: "rebucket"; readonly token: string; readonly assets: number }
  /** The saved view's bar: found in the answer, or null once the whole answer lacks it. */
  | { readonly type: "sought"; readonly bucket: SelectedBucket | null }
  | { readonly type: "pick"; readonly occurrence: GalleryOccurrence | null }
  | { readonly type: "compare"; readonly sides: Comparison; readonly keep: KeptBar | null }
  | { readonly type: "side"; readonly role: SideRole; readonly side: CompareSide }
  | { readonly type: "swapSides" }
  /** Drops every kept bar, and compares `sides` instead or nothing. */
  | { readonly type: "forgetKept"; readonly sides: Comparison | null }
  | { readonly type: "endCompare" }
  | { readonly type: "reset" };

export const NO_FILTERS: AnalyticsFilters = { labelClass: null, geometry: null, split: null };

export const INITIAL_ANALYTICS: AnalyticsViewState = {
  metric: "class_counts",
  map: null,
  groupBy: null,
  filters: NO_FILTERS,
  bucket: null,
  picked: null,
  saved: null,
  compare: null,
  kept: [],
};

/** An occurrence as the gallery holds it. The map's report does not say where one sits, so its place can be missing. */
export type GalleryOccurrence = Pick<OccurrenceRef, "asset_id" | "occurrence_id"> & Partial<Pick<OccurrenceRef, "source_id" | "position">>;

/** The occurrence's identity, as a string a list can key by. */
export function occurrenceKey(occurrence: GalleryOccurrence): string {
  return `${occurrence.asset_id}:${occurrence.occurrence_id ?? "-"}`;
}

export function sameOccurrence(a: GalleryOccurrence | null, b: GalleryOccurrence | null): boolean {
  return a !== null && b !== null && occurrenceKey(a) === occurrenceKey(b);
}

export function appliedFilters(filters: AnalyticsFilters): number {
  return [filters.labelClass, filters.geometry, filters.split].filter((one) => one !== null).length;
}

const UNSELECTED = { bucket: null, picked: null, saved: null } as const;

/** A filter measures a metric again, which ends its selection; on the map it only dims. */
function unmeasured(state: AnalyticsViewState): Partial<typeof UNSELECTED> {
  return state.map === null ? UNSELECTED : {};
}

export function analyticsReducer(state: AnalyticsViewState, action: AnalyticsAction): AnalyticsViewState {
  switch (action.type) {
    case "metric":
      return action.metric === state.metric && state.map === null ? state : { ...state, metric: action.metric, map: null, groupBy: null, ...UNSELECTED };
    case "map":
      return action.kind === state.map?.kind ? state : { ...state, map: { kind: action.kind, drawn: null, redrawn: false, points: [] }, compare: null, ...UNSELECTED };
    case "drawn":
      if (state.map === null || state.map.drawn === action.drawing) return state;
      return state.map.drawn === null
        ? { ...state, map: { ...state.map, drawn: action.drawing } }
        : { ...state, map: { ...state.map, drawn: action.drawing, redrawn: true, points: [] }, ...UNSELECTED };
    case "points":
      return state.map === null ? state : { ...state, map: { ...state.map, points: action.points, redrawn: state.map.redrawn && action.points.length === 0 }, picked: null };
    case "groupBy":
      return action.groupBy === state.groupBy ? state : { ...state, groupBy: action.groupBy, ...UNSELECTED };
    case "filter":
      return { ...state, filters: { ...state.filters, ...action.filters }, ...unmeasured(state) };
    case "clearFilters":
      return { ...state, filters: NO_FILTERS, ...unmeasured(state) };
    case "bucket":
      // A second press on the selected bucket clears it.
      return { ...state, bucket: action.bucket !== null && action.bucket.id === state.bucket?.id ? null : action.bucket, picked: null, saved: null };
    case "rebucket":
      return state.bucket === null ? state : { ...state, bucket: { ...state.bucket, token: action.token, assets: action.assets } };
    case "sought":
      return state.saved?.step !== "seeking" ? state : { ...state, bucket: action.bucket, saved: { ...state.saved, step: action.bucket === null ? "gone" : "shown" } };
    case "pick":
      return { ...state, picked: sameOccurrence(action.occurrence, state.picked) ? null : action.occurrence };
    case "compare": {
      const { sides, keep } = action;
      const kept = keep === null || state.kept.some((one) => one.token === keep.token) ? state.kept : [...state.kept, keep];
      return { ...state, map: null, compare: sides, kept, ...UNSELECTED };
    }
    case "side": {
      if (state.compare === null) return state;
      const next = { ...state.compare, [action.role]: action.side };
      return sameSide(next.baseline, next.proposed) ? state : { ...state, compare: next, ...UNSELECTED };
    }
    case "swapSides":
      return state.compare === null ? state : { ...state, compare: { baseline: state.compare.proposed, proposed: state.compare.baseline }, ...UNSELECTED };
    case "forgetKept":
      return { ...state, compare: action.sides, kept: [], ...UNSELECTED };
    case "endCompare":
      return { ...state, compare: null, ...UNSELECTED };
    case "reset":
      return { ...INITIAL_ANALYTICS, compare: state.compare, kept: state.kept, metric: state.metric, groupBy: state.groupBy, map: state.map === null ? null : { ...state.map, points: [] } };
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

/** Tiles the gallery shows at a time. */
export const GALLERY_PAGE = 48;

/** Buckets per page: the most the API gives, because every page reads the whole scope. */
export const BUCKET_LIMIT = 200;

/** Bins a histogram is asked for, and the cells on each side of the spatial grid. */
export const BINS = 20;

/** What `geometry_anomaly` flags by: the view has no controls for other values. */
export const GEOMETRY_THRESHOLDS = { min_relative_area: 0.001, max_aspect_ratio: 10 } as const;

/** What is measured and how, whether over one scope or two sides. */
export function measureBody(state: AnalyticsViewState): Omit<AnalyticsQueryBody, "limit" | "cursor"> {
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
    mode: "read",
    embedding_model: null,
    ...KNOBS[state.metric],
    geometry_thresholds: GEOMETRY_THRESHOLDS,
  };
}

export function queryBody(state: AnalyticsViewState): AnalyticsQueryBody {
  return { ...measureBody(state), limit: BUCKET_LIMIT, cursor: null };
}

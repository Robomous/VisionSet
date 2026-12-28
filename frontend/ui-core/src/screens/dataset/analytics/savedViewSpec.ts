/**
 * The Analytics view and a saved curation view, each written as the other.
 *
 * A saved bar is held by its key alone, while a bar here is a key and a facet:
 * a key two bars share would name whichever the server lists first, so it is
 * never saved as one bar (`savedBucket`).
 */

import type { GeometryType } from "../../queries";
import type { AnalyticsGroupBy, AnalyticsMetric, AnalyticsQueryBody, AnalyticsResult, AnalyticsScope } from "../../analyticsQueries";
import type { CurationSpec, CurationSpecBody } from "../../curationViewQueries";
import { GEOMETRY_THRESHOLDS, INITIAL_ANALYTICS, queryBody, type AnalyticsFilters, type AnalyticsViewState, type SplitFold } from "./analyticsState";

const SPEC_VERSION = 1;

export type SavedBucket =
  | { readonly kind: "none" }
  | { readonly kind: "one"; readonly key: string }
  /** `shared`: two bars carry its key. `partial`: bars not read yet might. */
  | { readonly kind: "unclear"; readonly why: "shared" | "partial" };

/** How the selected bar can be saved, by what the answer on screen holds. */
export function savedBucket(state: AnalyticsViewState, result: AnalyticsResult | undefined): SavedBucket {
  if (state.bucket === null) return { kind: "none" };
  const key = state.bucket.id.split("\u0000")[0] ?? "";
  const holding = result?.buckets.filter((one) => one.key === key).length ?? 0;
  if (holding > 1) return { kind: "unclear", why: "shared" };
  if (holding === 0 || result?.next_cursor !== null) return { kind: "unclear", why: "partial" };
  return { kind: "one", key };
}

function parametersOf(body: AnalyticsQueryBody, bucket: string | null) {
  return { metric: body.metric, group_by: body.group_by ?? null, bucket, bins: body.bins, mode: body.mode };
}

export function specOf(scope: AnalyticsScope, state: AnalyticsViewState, bucket: string | null): CurationSpecBody {
  const body = queryBody(state);
  return {
    version: SPEC_VERSION,
    kind: "analytics_selection",
    scope,
    filters: body.filters,
    sort: "ranked",
    thresholds: {},
    weights: {},
    parameters: parametersOf(body, bucket),
    embedding_model: body.embedding_model ?? null,
  };
}

export type Restored = { readonly state: AnalyticsViewState; readonly blocked: null } | { readonly state: null; readonly blocked: string };

const blocked = (reason: string): Restored => ({ state: null, blocked: reason });

/** The view a stored spec describes, or why Analytics cannot show exactly that. */
export function restoredState(name: string, spec: CurationSpec): Restored {
  if (spec.kind !== "analytics_selection") return blocked("Analytics cannot draw this kind of view. Its items can still be reviewed here.");
  const { classes, geometry_kinds: geometries, splits } = spec.filters;
  if (classes.length > 1 || geometries.length > 1 || splits.length > 1) {
    return blocked("This view filters by several values at once, and Analytics filters by one class, one shape and one split.");
  }
  const filters: AnalyticsFilters = {
    labelClass: classes[0] ?? null,
    geometry: (geometries[0] ?? null) as GeometryType | null,
    split: (splits[0] ?? null) as SplitFold | null,
  };
  const { metric, group_by: groupBy, bucket } = spec.parameters;
  const state: AnalyticsViewState = {
    ...INITIAL_ANALYTICS,
    metric: metric as AnalyticsMetric,
    groupBy: (groupBy ?? null) as AnalyticsGroupBy | null,
    filters,
    saved: { name, bucket: typeof bucket === "string" ? bucket : null, step: typeof bucket === "string" ? "seeking" : "shown", model: spec.embedding_model },
  };
  const body = queryBody(state);
  const asked = parametersOf(body, null);
  const settings = spec.version === SPEC_VERSION && spec.parameters["bins"] === asked.bins && spec.parameters["mode"] === asked.mode;
  const thresholds = groupBy === "geometry_anomaly" ? Object.entries(spec.thresholds ?? {}) : [];
  if (!settings || thresholds.some(([name, value]) => (GEOMETRY_THRESHOLDS as Readonly<Record<string, number>>)[name] !== value) || (spec.embedding_model === null) !== (body.embedding_model === null)) {
    return blocked("This view was saved with settings Analytics does not use, so opening it here would show another answer.");
  }
  return { state, blocked: null };
}

/** What the saved views say: what one measures, how current it is, and what opening it found. */

import { GEOMETRY_LABELS } from "../../../data/geometryCategory";
import { formatCount } from "../../../lib/format";
import type { State } from "../../../patterns/StateChip";
import type { AnalyticsResult } from "../../analyticsQueries";
import type { CurationFreshness, CurationItemStatus, CurationSpec, CurationViewDetail, CurationViewState } from "../../curationViewQueries";
import type { DatasetVersion } from "../versions";
import type { AnalyticsFilters, AnalyticsViewState, OpenedView } from "./analyticsState";
import { FACET_LABELS, groupLabel, metricLabel, raised, savedBucketLabel, spelled, splitWord } from "./analyticsWords";
import { restoredState } from "./savedViewSpec";

const KINDS: Readonly<Record<string, string>> = {
  analytics_selection: "Analytics selection",
  review_queue: "Labels worth a look, by weight",
  subset_preview: "Diverse subset preview",
  near_duplicates: "Near-duplicate groups",
  split_leakage: "Content shared across splits",
};

export const ITEM_STATUS_LABELS = { pending: "Pending", reviewed: "Reviewed", skipped: "Skipped" } as const satisfies Record<CurationItemStatus, string>;
export const ITEM_STATUSES = Object.keys(ITEM_STATUS_LABELS) as readonly CurationItemStatus[];

/** The id of the control that opens the sheet, and takes the focus back. */
export const SAVED_VIEWS_TRIGGER = "saved-views-trigger";

const COMPONENTS: Readonly<Record<string, string>> = { scope: "What it measured", algorithm: "How it is computed", vectors: "Stored vectors" };
const COMPONENT_STATES: Readonly<Record<CurationFreshness, string>> = { fresh: "unchanged", stale: "changed since", missing: "cannot be read" };

function filterWords(classes: readonly string[], geometries: readonly string[], splits: readonly string[]): string | null {
  const words = [
    ...(classes.length === 0 ? [] : [`class ${classes.join(", ")}`]),
    ...(geometries.length === 0 ? [] : [`shape ${geometries.map((one) => raised((GEOMETRY_LABELS as Readonly<Record<string, string>>)[one] ?? spelled(one))).join(", ")}`]),
    ...(splits.length === 0 ? [] : [`split ${splits.map(splitWord).join(", ")}`]),
  ];
  return words.length === 0 ? null : words.join(" · ");
}

/** "Label counts by Shape · class vehicle": what is measured, before its selection. */
function measureWords(metric: string, groupBy: string | null, filters: string | null): string {
  const measure = groupBy === null ? metricLabel(metric) : `${metricLabel(metric)} by ${groupLabel(groupBy).toLowerCase()}`;
  return filters === null ? measure : `${measure} · ${filters}`;
}

export function specWords(spec: CurationSpec): string {
  const filters = filterWords(spec.filters.classes, spec.filters.geometry_kinds, spec.filters.splits);
  if (spec.kind !== "analytics_selection") {
    const kind = KINDS[spec.kind] ?? spelled(spec.kind);
    return filters === null ? kind : `${kind} · ${filters}`;
  }
  const metric = String(spec.parameters["metric"]);
  const given = spec.parameters["group_by"];
  const bucket = spec.parameters["bucket"];
  const groupBy = typeof given === "string" ? given : null;
  return `${measureWords(metric, groupBy, filters)} · ${typeof bucket === "string" ? `only ${savedBucketLabel(metric, groupBy, bucket)}` : "everything counted"}`;
}

export function stateWords({ metric, groupBy, filters }: { readonly metric: string; readonly groupBy: string | null; readonly filters: AnalyticsFilters }): string {
  const list = (one: string | null): readonly string[] => (one === null ? [] : [one]);
  return measureWords(metric, groupBy, filterWords(list(filters.labelClass), list(filters.geometry), list(filters.split)));
}

export function freshnessState({ revision, freshness }: CurationViewDetail): State {
  if (revision.evidence === null) return { tone: "draft", label: "Not run yet" };
  if (freshness === "fresh") return { tone: "done", label: "Current" };
  if (freshness === "stale") return { tone: "waiting", glyph: "review", label: "Out of date" };
  return { tone: "failed", label: "Evidence missing" };
}

export function freshnessWords({ revision, freshness }: CurationViewDetail): string {
  if (revision.evidence === null) return "Nothing is stored yet. Run it to list its items, or freeze it to keep them.";
  if (freshness === "fresh") return "Nothing it was computed from has changed.";
  if (freshness === "stale") return "Something it was computed from has changed. The items are the ones it found then; they change only when you run or freeze it.";
  return "Something it was computed from can no longer be read. The items are the ones it found then.";
}

export function evidenceWords(detail: CurationViewDetail): readonly { readonly component: string; readonly words: string }[] {
  if (detail.revision.evidence === null) return [];
  return detail.evidence.map((one) => ({ component: one.component, words: `${COMPONENTS[one.component] ?? spelled(one.component)}: ${COMPONENT_STATES[one.status]}` }));
}

export function coverageWords({ revision: { coverage } }: CurationViewDetail): string | null {
  if (coverage === null) return null;
  const vectors = (count: number): string => `${formatCount(count)} ${count === 1 ? "vector" : "vectors"}`;
  const unembedded = coverage.unembedded === 0 ? "" : ` ${formatCount(coverage.unembedded)} had none to compare, so this says nothing about them.`;
  const saturated = coverage.saturated === 0 ? "" : ` ${vectors(coverage.saturated)} may have more matches than were found.`;
  return `${vectors(coverage.vectors)} compared.${unembedded}${saturated}`;
}

export function itemWords(count: number): string {
  return `${formatCount(count)} ${count === 1 ? "item" : "items"}`;
}

export function groupWords(group: string): string {
  return FACET_LABELS[group] ?? group;
}

export function computedWords(how: "run" | "freeze", { view, revision }: CurationViewState): string {
  return `${how === "run" ? "Ran" : "Froze"} ${view.name}: ${itemWords(revision.items)}, kept as revision ${revision.number}.`;
}

function sameModel(saved: OpenedView["model"], result: AnalyticsResult): boolean {
  const used = result.provenance?.embedding_model;
  return saved === null || used == null || (used.model_id === saved.model_id && used.revision === saved.revision && used.preprocessing_hash === saved.preprocessing_hash);
}

export type Reach = { readonly title: string } & ({ readonly version: DatasetVersion; readonly blocked: null } | { readonly version: null; readonly blocked: string });

/** What the Dataset screen knows of its versions, and whether each part of that has been read. */
export interface KnownVersions {
  readonly versions: readonly DatasetVersion[];
  readonly datasetId: string | undefined;
  readonly counted: boolean;
  readonly releases: "read" | "reading" | "unread";
}

/** The version a view opens on, or why it cannot be opened now. */
export function reachOf(scope: CurationSpec["scope"], { versions, datasetId, counted, releases }: KnownVersions): Reach {
  const dataset = scope.kind === "dataset";
  const version = versions.find((one) => (dataset ? one.release === null && scope.id === datasetId : one.release?.id === scope.id));
  const title = version?.title ?? (dataset ? "Another dataset" : "A release not listed here");
  const blocked = (reason: string): Reach => ({ title, version: null, blocked: reason });
  if (version !== undefined) {
    if (dataset && !counted) return blocked("The dataset is still being read.");
    return version.images === 0 ? blocked("The version it was saved for holds no assets to measure.") : { title, version, blocked: null };
  }
  if (dataset) return blocked("The dataset this view was saved for is not here any more.");
  if (releases === "reading") return blocked("The releases are still being read.");
  return blocked(releases === "read" ? "The release this view was saved for is not here any more." : "The releases could not be read, so its version cannot be opened.");
}

export type Opening = { readonly version: string; readonly state: AnalyticsViewState; readonly blocked: null } | { readonly blocked: string };

/** Where a view opens and what it restores there, or why it cannot be opened exactly. */
export function openingOf({ view, revision }: CurationViewDetail, { version, blocked }: Reach): Opening {
  const restored = restoredState(view.name, revision.spec);
  if (restored.state === null) return { blocked: restored.blocked };
  if (version === null) return { blocked };
  if (restored.state.filters.split !== null && version.release?.split == null) return { blocked: "This view filters by split, and its version was published without one." };
  return { version: version.id, state: restored.state, blocked: null };
}

/** What opening a saved view found, for the selection's status line. */
export function openedWords({ saved, metric, groupBy }: AnalyticsViewState, result: AnalyticsResult | undefined, refused: boolean): string | null {
  if (saved === null) return null;
  const bar = saved.bucket === null ? "" : savedBucketLabel(metric, groupBy ?? result?.group_by ?? null, saved.bucket);
  const model = result !== undefined && !sameModel(saved.model, result) ? " It was saved with another embedding model, so this answer may differ." : "";
  if (saved.step === "gone") return `Opened ${saved.name}. Its saved selection, ${bar}, is not in this answer any more, so everything counted is shown.${model}`;
  if (saved.step === "seeking") return refused || (result !== undefined && result.status !== "available") ? `Opened ${saved.name}. Its saved selection, ${bar}, could not be looked up yet.` : `Opening ${saved.name}, looking for ${bar}…`;
  return `Opened ${saved.name}.${model}`;
}

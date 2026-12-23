/** What a comparison says: its rows, its changes, and every reason it gives none. */

import { formatCount } from "../../../lib/format";
import type { AnalyticsComparison, AnalyticsDelta, AnalyticsIncompatibility, AnalyticsResult, AnalyticsBucket } from "../../analyticsQueries";
import type { AnalyticsViewState, SelectedBucket, SideRole } from "./analyticsState";
import { bucketId, bucketLabel, coverageNoun, spelled } from "./analyticsWords";

export const ROLE_LABELS = { baseline: "Baseline", proposed: "Proposed" } as const satisfies Record<SideRole, string>;

export type OverlapPart = keyof AnalyticsComparison["overlap"];

export const OVERLAP_LABELS = { shared: "On both sides", only_baseline: "Only in the baseline", only_proposed: "Only in the proposed" } as const satisfies Record<OverlapPart, string>;
export const OVERLAP_PARTS = Object.keys(OVERLAP_LABELS) as readonly OverlapPart[];

export interface CompareRow {
  readonly id: string;
  readonly label: string;
  readonly delta: AnalyticsDelta;
  readonly buckets: Readonly<Record<SideRole, AnalyticsBucket | undefined>>;
}

function indexed(result: AnalyticsResult): ReadonlyMap<string, AnalyticsBucket> {
  return new Map(result.buckets.map((one) => [bucketId(one), one]));
}

/** One row per server delta, named by the side that holds its bucket, or by both where they name it apart. */
export function rowsOf({ baseline, proposed, deltas }: AnalyticsComparison): readonly CompareRow[] {
  const mine = indexed(baseline);
  const theirs = indexed(proposed);
  return deltas.map((delta) => {
    const id = `${delta.key}\u0000${delta.facet ?? ""}`;
    const buckets = { baseline: mine.get(id), proposed: theirs.get(id) };
    const left = buckets.baseline && bucketLabel(baseline, buckets.baseline);
    const right = buckets.proposed && bucketLabel(proposed, buckets.proposed);
    const label = left !== undefined && right !== undefined && left !== right ? `Baseline ${left} · Proposed ${right}` : (left ?? right ?? spelled(delta.key));
    return { id, label, delta, buckets };
  });
}

/** A bucket of one side as a selection: the two sides repeat a bucket's key, so the side is part of its id. */
export function sideSelection(result: AnalyticsResult, role: SideRole, bucket: AnalyticsBucket): SelectedBucket {
  const { token, assets } = bucket.selection;
  return { id: `${role}\u0001${bucketId(bucket)}`, label: `${bucketLabel(result, bucket)}, ${ROLE_LABELS[role].toLowerCase()}`, token, assets };
}

export function overlapSelection({ overlap }: AnalyticsComparison, part: OverlapPart): SelectedBucket {
  const { token, assets } = overlap[part];
  return { id: `overlap\u0001${part}`, label: OVERLAP_LABELS[part], token, assets };
}

/** The selection with this id as this answer mints it; undefined where the answer has none. */
export function heldSelection(data: AnalyticsComparison, id: string): SelectedBucket | undefined {
  for (const role of ["baseline", "proposed"] as const) {
    const bucket = data[role].buckets.find((one) => id === `${role}\u0001${bucketId(one)}`);
    if (bucket !== undefined) return sideSelection(data[role], role, bucket);
  }
  return OVERLAP_PARTS.map((part) => overlapSelection(data, part)).find((one) => one.id === id);
}

/** A change with its sign: "+3", "−0.25", "0". A small one keeps two digits rather than reading as none. */
export function changeText(delta: number): string {
  const size = Math.abs(delta);
  // Below any metric's precision: what subtracting two floats leaves behind.
  if (size < 1e-9) return "0";
  const text = Number.isInteger(size) ? formatCount(size) : size.toLocaleString(undefined, size < 0.01 ? { maximumSignificantDigits: 2 } : { maximumFractionDigits: 2 });
  return `${delta < 0 ? "−" : "+"}${text}`;
}

export function assetsText(count: number): string {
  return `${formatCount(count)} ${count === 1 ? "asset" : "assets"}`;
}

export function coverageText(result: AnalyticsResult): string | null {
  const { coverage } = result;
  if (coverage === null) return null;
  const noun = coverageNoun(result.metric, coverage.total, result.provenance?.embedding_model != null);
  const gaps = [...(coverage.missing > 0 ? [`${formatCount(coverage.missing)} missing`] : []), ...(coverage.stale > 0 ? [`${formatCount(coverage.stale)} stale`] : [])];
  return [`${formatCount(coverage.measured)} of ${formatCount(coverage.total)} ${noun} measured`, ...gaps].join(" · ");
}

export function denominatorText({ denominator, denominators }: AnalyticsResult): string | null {
  const named = denominators.length > 0 ? denominators : denominator === null ? [] : [denominator];
  return named.length === 0 ? null : named.map((one) => `${formatCount(one.value)} ${spelled(one.name).toLowerCase()}`).join(" · ");
}

export function provenanceText({ provenance }: AnalyticsResult): string | null {
  if (provenance === null) return null;
  return `${provenance.algorithm} v${provenance.version}${provenance.embedding_model === null ? "" : ` · vectors of ${provenance.embedding_model.model_id}`}`;
}

export function comparisonWords({ bucket }: AnalyticsViewState, names: Readonly<Record<SideRole, string | null>>): string {
  if (bucket !== null) return `${bucket.label}: ${assetsText(bucket.assets)} selected`;
  return `${names.proposed ?? "A side no longer here"} against ${names.baseline ?? "a side no longer here"} · nothing selected`;
}

/* Why no change is given ------------------------------------------------------------ */

const FIELDS: Readonly<Record<string, string>> = {
  metric: "This measure ranks labels for review rather than counting them, so a difference between two of its values means nothing.",
  status: "At least one side has no measured answer.",
  schema_version: "The sides follow different schema versions.",
  classes: "The sides have different classes.",
  folds: "Only one side has split folds.",
  "provenance.params_hash": "The sides were measured with different settings.",
  "provenance.version": "The sides were measured by different versions of the algorithm.",
  "provenance.thresholds": "The sides were judged by different thresholds.",
  "provenance.embedding_model": "The sides' vectors come from different embedding models.",
  denominators: "The sides are counted out of different things.",
  "histogram.edges": "The sides' values fall in bins with different edges.",
  coverage: "Not everything was measured, so a difference could come from what is missing.",
};

function parsed(value: string): unknown {
  if (!/^[[{]/.test(value)) return value;
  try {
    return JSON.parse(value);
  } catch {
    return value;
  }
}

/** One side's value of a field, as the server rendered it, in words where this build has them. */
function fieldValue(field: string, value: string | null): string {
  if (value === null) return "none";
  if (field === "folds") return value === "true" ? "split folds" : value === "false" ? "no split folds" : value;
  if (field === "status") return value === "available" ? "measured" : value === "stale" ? "out of date" : value === "unavailable" ? "not available" : spelled(value).toLowerCase();
  if (field === "coverage") return value.replace("/", " of ");
  const read = parsed(value);
  if (Array.isArray(read)) {
    if (read.length === 0) return "none";
    if (field === "histogram.edges") return `${read.length - 1} bins from ${String(read[0])} to ${String(read[read.length - 1])}`;
    return read.map(String).join(", ");
  }
  if (typeof read === "object" && read !== null) {
    return Object.entries(read)
      .map(([name, one]) => `${spelled(name).toLowerCase()} ${typeof one === "object" ? JSON.stringify(one) : String(one)}`)
      .join(", ");
  }
  return value;
}

export interface Reason {
  readonly field: string;
  readonly prose: string;
  readonly values: string | null;
}

/** An incompatibility as a sentence and both sides' values; a field this build does not know is spelled out. */
export function reasonOf({ field, baseline, proposed }: AnalyticsIncompatibility): Reason {
  return {
    field,
    prose: FIELDS[field] ?? `The sides differ in ${spelled(field.replace(/\./g, " ")).toLowerCase()}.`,
    values: field === "metric" ? null : `Baseline: ${fieldValue(field, baseline)} · Proposed: ${fieldValue(field, proposed)}`,
  };
}

/** Which two sides a comparison starts from, what each is called, and how each is asked for. */

import type { AnalyticsComparisonBody } from "../../analyticsQueries";
import type { DatasetVersion } from "../versions";
import { measureBody, type AnalyticsViewState, type CompareSide, type Comparison, type KeptBar } from "./analyticsState";
import { stateWords } from "./savedViewWords";

const versionSide = ({ id }: DatasetVersion): CompareSide => ({ kind: "version", id });

/** The open version against the release before it, else against any other; null with nothing else. */
export function versionSides(open: DatasetVersion, versions: readonly DatasetVersion[]): Comparison | null {
  const other = versions.find((one) => one.id === open.previous?.id) ?? versions.find((one) => one.id !== open.id);
  return other === undefined ? null : { baseline: versionSide(other), proposed: versionSide(open) };
}

export interface Start {
  readonly sides: Comparison;
  readonly keep: KeptBar | null;
}

/** A selected bar is compared with the version it is part of; otherwise two versions are. */
export function startOf(state: AnalyticsViewState, open: DatasetVersion, versions: readonly DatasetVersion[]): Start | null {
  if (state.bucket !== null) {
    const keep = { token: state.bucket.token, label: `${state.bucket.label} · ${stateWords(state)}`, title: open.title };
    return { sides: { baseline: versionSide(open), proposed: { kind: "kept", id: keep.token } }, keep };
  }
  const sides = versionSides(open, versions);
  return sides === null ? null : { sides, keep: null };
}

/** What a side is called; null once what it named is gone. */
export function sideName(side: CompareSide, versions: readonly DatasetVersion[], kept: readonly KeptBar[]): string | null {
  if (side.kind === "version") return versions.find((one) => one.id === side.id)?.title ?? null;
  const bar = kept.find((one) => one.token === side.id);
  return bar === undefined ? null : `${bar.label}, in ${bar.title}`;
}

function sideBody(side: CompareSide, versions: readonly DatasetVersion[], datasetId: string): AnalyticsComparisonBody["baseline"] | null {
  if (side.kind === "kept") return { selection: side.id };
  const version = versions.find((one) => one.id === side.id);
  if (version === undefined) return null;
  return { scope: version.release === null ? { kind: "dataset", id: datasetId } : { kind: "release", id: version.release.id } };
}

export function comparisonBody(state: AnalyticsViewState, versions: readonly DatasetVersion[], datasetId: string | undefined): AnalyticsComparisonBody | undefined {
  if (state.compare === null || datasetId === undefined) return undefined;
  const baseline = sideBody(state.compare.baseline, versions, datasetId);
  const proposed = sideBody(state.compare.proposed, versions, datasetId);
  return baseline === null || proposed === null ? undefined : { ...measureBody(state), baseline, proposed };
}

/** Whether anything on screen has split folds to filter by; a kept bar has its version's. */
export function anyFolds({ compare, filters }: AnalyticsViewState, open: DatasetVersion, versions: readonly DatasetVersion[]): boolean {
  const folded = (version: DatasetVersion | undefined): boolean => version?.release?.split != null;
  // A split filter already applied stays in sight, or nothing could take it off.
  if (filters.split !== null) return true;
  if (compare === null) return folded(open);
  return [compare.baseline, compare.proposed].some((side) => folded(side.kind === "kept" ? open : versions.find((one) => one.id === side.id)));
}

/** The sentences the embedding map says about its report. The wire's own `reason` is written for a terminal. */

import { formatCount, formatShare } from "../../../lib/format";
import type { EmbeddingProjection, ProjectionKind } from "../../analyticsQueries";
import type { AnalyticsFilters, AnalyticsViewState, EmbeddingMapState } from "./analyticsState";
import { reasonProse } from "./analyticsWords";
import { occurrencesOf } from "./mapPoints";

export const MAP_LABEL = "Embedding map";

export const DISTANCE_NOTE =
  "Distance on this map is not a similarity score. Points close together here may be far apart in the vectors, and the reverse. The directions have no meaning of their own.";

function counted(count: number, one: string): string {
  return `${formatCount(count)} ${count === 1 ? one : `${one}s`}`;
}

/** What one point stands for: a whole image's vector has no occurrence, so it is counted as an asset. */
export function pointNoun(kind: ProjectionKind): string {
  return kind === "asset" ? "asset" : "label";
}

export function galleryNoun(kind: ProjectionKind, count: number): string {
  return counted(count, kind === "asset" ? "asset" : "occurrence");
}

export function mapTitle(map: EmbeddingMapState): string {
  return map.points.length === 0 ? "Everything on the map" : `${formatCount(map.points.length)} selected ${pointNoun(map.kind)}${map.points.length === 1 ? "" : "s"}`;
}

export function mapSelectionWords(state: AnalyticsViewState, map: EmbeddingMapState, report: EmbeddingProjection | undefined): string {
  if (report === undefined || report.points.length === 0) return "No points selected";
  const noun = pointNoun(map.kind);
  const selected = map.points.length;
  const behind = map.kind === "asset" || selected === 0 ? "" : ` in ${galleryNoun(map.kind, occurrencesOf(report.points, map.points).length)}`;
  const head = selected === 0 ? `No points selected · ${counted(report.points.length, noun)} on the map` : `${counted(selected, noun)} selected${behind}`;
  const drawn = map.redrawn ? `The dataset changed and the map was drawn again · ${head}` : head;
  if (state.picked === null) return drawn;
  const marks = report.points.filter((one) => one.asset_id === state.picked?.asset_id).length;
  return `${drawn} · 1 picked, marked at ${counted(marks, "point")}`;
}

/** Which filters say nothing about the map, and what the class filter does to it. */
export function filterNotes(filters: AnalyticsFilters, report: EmbeddingProjection, kind: ProjectionKind): readonly string[] {
  const notes: string[] = [];
  if (filters.labelClass !== null) {
    const matching = report.points.filter((one) => one.label_class === filters.labelClass).length;
    notes.push(
      kind === "asset"
        ? "The class filter does not apply here: a whole image's vector has no single class. Every image is shown."
        : `${formatCount(matching)} of ${counted(report.points.length, "point")} ${matching === 1 ? "is" : "are"} labeled ${filters.labelClass}. The others are dimmed, not removed.`,
    );
  }
  if (filters.geometry !== null) notes.push("The shape filter does not apply to the map: its points are not filtered by shape.");
  if (filters.split !== null) notes.push("The split filter does not apply to the map: the dataset as it stands has no splits.");
  return notes;
}

export function sampleNotes(report: EmbeddingProjection): readonly string[] {
  const notes: string[] = [];
  if (report.current > report.sampled) {
    notes.push(
      `${formatCount(report.compared)} of ${counted(report.current, "current vector")} drawn: a seeded sample (seed ${report.parameters.seed}), the same one each time until the dataset changes.`,
    );
  }
  if (report.guaranteed_classes !== null && report.guaranteed_classes < report.classes.length) {
    notes.push(`Only ${formatCount(report.guaranteed_classes)} of ${counted(report.classes.length, "class").replace(/classs$/, "classes")} were sure of a place in the sample, so a class can be missing from the map.`);
  }
  return notes;
}

export function gapWords(report: EmbeddingProjection): string {
  return `${formatCount(report.stale)} out of date · ${formatCount(report.missing)} missing · ${formatCount(report.unusable)} could not be compared`;
}

export function trustWords(quality: NonNullable<EmbeddingProjection["quality"]>): string {
  return `${quality.trustworthiness.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}, where 1 means every point's ${formatCount(quality.k)} nearest on the map are also nearest in the vectors, and about 0.5 is a random layout`;
}

export function varianceWords([across, up]: readonly [number, number]): string {
  return `${formatShare(across + up)} of how the vectors differ: ${formatShare(across)} left to right, ${formatShare(up)} up and down`;
}

export const UNCONVERGED_NOTE = "The directions of this map are not settled: no single best view was found, so another seed could turn or reshape it.";

export interface EmptyMap {
  readonly title: string;
  readonly description: string;
}

/** How vectors come to exist. The browser cannot embed, so it names the call that does. */
function howToEmbed(kind: ProjectionKind): string {
  return kind === "asset"
    ? "Vectors are made on the command line with visionset embed run --assets, over the API or by an agent."
    : "Vectors are made from confirmed labels on the command line with visionset embed run, over the API or by an agent.";
}

export function emptyMap(report: EmbeddingProjection, kind: ProjectionKind): EmptyMap {
  const what = kind === "asset" ? "whole images" : "labels";
  const need = 2 * report.parameters.k + 1;
  if (report.current === 0) {
    return report.stale > 0
      ? { title: "No current vectors to draw.", description: `Every vector stored for ${what} is out of date. ${howToEmbed(kind)}` }
      : { title: "No vectors to draw yet.", description: `No vectors are stored for ${what}. ${howToEmbed(kind)}` };
  }
  if (report.compared < need) {
    return { title: "Too few vectors to draw.", description: `A map needs at least ${formatCount(need)} vectors that can be compared, and there ${report.compared === 1 ? "is" : "are"} ${formatCount(report.compared)}. ${howToEmbed(kind)}` };
  }
  if (report.status === "not_enough_vectors") {
    return { title: "The vectors do not differ.", description: `All ${formatCount(report.compared)} vectors point the same way, so there is nothing to spread out on a map.` };
  }
  return { title: "The map could not be drawn.", description: report.reason === null ? "This build does not know why." : reasonProse(report.reason) };
}

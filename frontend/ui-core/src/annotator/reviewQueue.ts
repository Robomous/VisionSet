/**
 * Which of a job's frames still need a person, and why — the classification
 * review queue.
 *
 * Pure and wire-shaped: every answer is read off `BatchAssetOut`'s summary
 * fields. Nothing here decides legality; confirm, submit and accept stay the
 * wire's `allowed_actions`. A model score is a raw similarity, never a
 * calibrated probability. A model label with no score makes its frame
 * "unscored" — never read as high because the labels beside it scored well —
 * and a frame can be both low and unscored.
 */

import { inSegment, segmentOf, type Segment } from "../screens/batchState";
import type { LabelPolicy } from "../screens/PreLabelDialog";
import type { BatchAsset } from "../screens/queries";

export type { LabelPolicy };

export type ReviewAsset = Pick<
  BatchAsset,
  "progress" | "annotation_count" | "model_count" | "unscored_model_count" | "min_confidence" | "bulk_confirmed" | "classes" | "model_classes"
>;

export type ProvenanceFilter = "any" | "model" | "person" | "mixed" | "none" | "bulk";
export type ScoreFilter = "any" | "low" | "unscored";

export interface ReviewFilter {
  readonly segment: Segment;
  readonly labelClass: string | null;
  readonly provenance: ProvenanceFilter;
  readonly score: ScoreFilter;
}

export const NO_FILTER: ReviewFilter = { segment: "all", labelClass: null, provenance: "any", score: "any" };

export const DEFAULT_THRESHOLD = 0.5;
export const THRESHOLD_STEP = 0.05;

export const PROVENANCE_WORD: Record<ProvenanceFilter, string> = {
  any: "Any source",
  model: "Model-written",
  person: "Person or imported",
  mixed: "Mixed",
  none: "No labels",
  bulk: "Bulk-confirmed — not individually reviewed",
};

export const SCORE_WORD: Record<ScoreFilter, string> = {
  any: "Any score",
  low: "Below threshold",
  unscored: "Unscored",
};

export const RAW_SCORE_NOTE = "Raw similarity score — not a calibrated probability";

export function formatScore(score: number): string {
  return score.toFixed(2);
}

/** Clamped to [0, 1] at two decimals, the precision every score is shown at. */
export function clampThreshold(value: number): number {
  if (!Number.isFinite(value)) return DEFAULT_THRESHOLD;
  return Number(Math.min(Math.max(value, 0), 1).toFixed(2));
}

export function unsettled(asset: ReviewAsset): boolean {
  return segmentOf(asset.progress) !== "done";
}

/** Unsettled, or settled in bulk without anybody judging this frame on its own. */
export function needsLook(asset: ReviewAsset): boolean {
  return unsettled(asset) || asset.bulk_confirmed;
}

export function assetProvenance(asset: ReviewAsset): Exclude<ProvenanceFilter, "any"> {
  const others = asset.annotation_count - asset.model_count;
  if (asset.model_count > 0) return others > 0 ? "mixed" : "model";
  return others > 0 ? "person" : "none";
}

export function isUnscored(asset: ReviewAsset): boolean {
  return needsLook(asset) && asset.unscored_model_count > 0;
}

export function isLowScore(asset: ReviewAsset, threshold: number): boolean {
  return needsLook(asset) && asset.min_confidence !== null && asset.min_confidence < threshold;
}

export interface ReviewContext {
  readonly threshold: number;
  /** Whether a pre-label run finished over this job — the only way an empty frame reads as the model's answer. */
  readonly preLabelRan: boolean;
}

export type ReviewReasonKind =
  | "model-unreviewed"
  | "review-pending"
  | "predicted-nothing"
  | "not-labeled"
  | "not-settled"
  | "bulk-confirmed"
  | "low-score"
  | "unscored";

export interface ReviewReason {
  readonly kind: ReviewReasonKind;
  readonly text: string;
}

/** Every reason this frame wants a look, most telling first; empty for a frame a person settled. */
export function reviewReasons(asset: ReviewAsset, context: ReviewContext): readonly ReviewReason[] {
  if (!needsLook(asset)) return [];
  const reasons: ReviewReason[] = [];
  const progress = asset.progress ?? "unannotated";
  if (progress === "pre_labeled") {
    reasons.push({ kind: "model-unreviewed", text: "Model-labeled, not yet reviewed" });
  } else if (progress === "review_pending") {
    reasons.push({ kind: "review-pending", text: "Submitted, waiting on a review" });
  } else if (progress === "unannotated") {
    if (asset.annotation_count > 0) reasons.push({ kind: "not-settled", text: "Labeled, not yet settled" });
    else if (context.preLabelRan) reasons.push({ kind: "predicted-nothing", text: "Model predicted nothing — not reviewed" });
    else reasons.push({ kind: "not-labeled", text: "Not yet labeled" });
  } else if (asset.bulk_confirmed) {
    reasons.push({ kind: "bulk-confirmed", text: "Bulk-confirmed — not individually reviewed" });
  }
  if (isLowScore(asset, context.threshold) && asset.min_confidence !== null) {
    reasons.push({
      kind: "low-score",
      text: `Score ${formatScore(asset.min_confidence)} below ${formatScore(context.threshold)}`,
    });
  }
  if (isUnscored(asset)) {
    reasons.push({ kind: "unscored", text: asset.min_confidence === null ? "No score" : "Some model labels have no score" });
  }
  return reasons;
}

export function matchesFilter(asset: ReviewAsset, filter: ReviewFilter, threshold: number): boolean {
  if (!inSegment(asset.progress, filter.segment)) return false;
  if (filter.labelClass !== null && !asset.classes.includes(filter.labelClass)) return false;
  if (filter.provenance === "bulk") {
    if (!asset.bulk_confirmed) return false;
  } else if (filter.provenance !== "any" && assetProvenance(asset) !== filter.provenance) return false;
  if (filter.score === "low" && !isLowScore(asset, threshold)) return false;
  if (filter.score === "unscored" && !isUnscored(asset)) return false;
  return true;
}

/** `unsettled` never reaches a bulk-confirmed frame — it is settled; `bulk-confirmed` is how one is reached. */
export type ReviewTarget = "unsettled" | "low-score" | "bulk-confirmed";

export function eligible(asset: ReviewAsset, target: ReviewTarget, filter: ReviewFilter, threshold: number): boolean {
  const wanted =
    target === "unsettled" ? unsettled(asset) : target === "low-score" ? isLowScore(asset, threshold) : asset.bulk_confirmed;
  return wanted && matchesFilter(asset, filter, threshold);
}

/**
 * The next position after `from` (or before it, for -1) whose asset passes,
 * wrapping at the ends; `null` when no other asset does.
 */
export function nextEligible<T>(
  assets: readonly T[],
  from: number,
  direction: 1 | -1,
  passes: (asset: T) => boolean,
): number | null {
  const count = assets.length;
  for (let step = 1; step < count; step += 1) {
    const at = (((from + direction * step) % count) + count) % count;
    const asset = assets[at];
    if (asset !== undefined && passes(asset)) return at;
  }
  return null;
}

export interface ReviewCounts {
  readonly total: number;
  readonly shown: number;
  readonly needReview: number;
  readonly lowScore: number;
  readonly unscored: number;
  readonly bulkConfirmed: number;
}

export function reviewCounts(assets: readonly ReviewAsset[], filter: ReviewFilter, threshold: number): ReviewCounts {
  let shown = 0;
  let needReview = 0;
  let lowScore = 0;
  let unscoredCount = 0;
  let bulkConfirmed = 0;
  for (const asset of assets) {
    if (matchesFilter(asset, filter, threshold)) shown += 1;
    if (unsettled(asset)) needReview += 1;
    if (isLowScore(asset, threshold)) lowScore += 1;
    if (isUnscored(asset)) unscoredCount += 1;
    if (asset.bulk_confirmed) bulkConfirmed += 1;
  }
  return { total: assets.length, shown, needReview, lowScore, unscored: unscoredCount, bulkConfirmed };
}

export interface ActiveFilterChip {
  readonly key: keyof ReviewFilter;
  readonly text: string;
}

/** One chip per narrowing in force, so each can be cleared on its own. */
export function activeFilterChips(filter: ReviewFilter, threshold: number, segmentWord: (segment: Segment) => string): readonly ActiveFilterChip[] {
  const chips: ActiveFilterChip[] = [];
  if (filter.segment !== "all") chips.push({ key: "segment", text: segmentWord(filter.segment) });
  if (filter.labelClass !== null) chips.push({ key: "labelClass", text: `Class: ${filter.labelClass}` });
  if (filter.provenance !== "any") chips.push({ key: "provenance", text: PROVENANCE_WORD[filter.provenance] });
  if (filter.score === "low") chips.push({ key: "score", text: `Score below ${formatScore(threshold)}` });
  if (filter.score === "unscored") chips.push({ key: "score", text: "Unscored" });
  return chips;
}

export function isFiltered(filter: ReviewFilter): boolean {
  return (Object.keys(NO_FILTER) as (keyof ReviewFilter)[]).some((key) => filter[key] !== NO_FILTER[key]);
}

export function clearFilterKey(filter: ReviewFilter, key: keyof ReviewFilter): ReviewFilter {
  return { ...filter, [key]: NO_FILTER[key] };
}

// --- per-tag review on one frame --------------------------------------------

export const LABEL_POLICY_WORD: Record<LabelPolicy, string> = {
  multi_label: "Several",
  single_label: "One",
};

export interface TagLike {
  readonly id: string;
  readonly label_class: string;
  readonly provenance: string;
  readonly confidence: number | null;
}

export interface TagReviewRow {
  readonly id: string;
  readonly labelClass: string;
  readonly fromModel: boolean;
  readonly confidence: number | null;
  readonly accepted: boolean;
}

export function tagReviewRows(tags: readonly TagLike[], isAccepted: (id: string) => boolean): readonly TagReviewRow[] {
  return tags.map((tag) => ({
    id: tag.id,
    labelClass: tag.label_class,
    fromModel: tag.provenance === "model",
    confidence: tag.confidence,
    accepted: tag.provenance === "model" && isAccepted(tag.id),
  }));
}

export function undecidedModelTags(rows: readonly TagReviewRow[]): number {
  return rows.filter((row) => row.fromModel && !row.accepted).length;
}

/** A tag that holds the frame's one label: a person's, or a model's somebody accepted. */
function holds(row: TagReviewRow): boolean {
  return !row.fromModel || row.accepted;
}

/**
 * Why accepting this model tag is withheld under the review policy, or `null`.
 * Single-label: another held tag must be rejected first — nothing is cleared for the person.
 */
export function acceptBlockedBy(policy: LabelPolicy, rows: readonly TagReviewRow[], id: string): string | null {
  if (policy !== "single_label") return null;
  const target = rows.find((row) => row.id === id);
  const other = rows.find((row) => row.id !== id && row.labelClass !== target?.labelClass && holds(row));
  return other === undefined ? null : `Single-label: reject ${other.labelClass} first`;
}

/** Why turning this class's tag on is withheld under the review policy, or `null`. Turning one off never is. */
/**
 * Why Confirm labels is withheld under the review policy, or `null`: single-label
 * keeps one tag, and confirming would keep every tag on the frame as its own.
 */
export function confirmBlockedBy(policy: LabelPolicy, rows: readonly TagReviewRow[]): string | null {
  if (policy !== "single_label") return null;
  const classes = [...new Set(rows.map((row) => row.labelClass))];
  if (classes.length <= 1) return null;
  return `Single-label: this frame has ${classes.length} tags (${classes.join(", ")}) — reject all but one before confirming`;
}

export function tagOnBlockedBy(policy: LabelPolicy, rows: readonly TagReviewRow[], labelClass: string): string | null {
  if (policy !== "single_label") return null;
  if (rows.some((row) => row.labelClass === labelClass)) return null;
  const other = rows.find(holds);
  return other === undefined ? null : `Single-label: reject ${other.labelClass} first`;
}

export function acceptKey(assetId: string, annotationId: string): string {
  return `${assetId}/${annotationId}`;
}

/**
 * The review session a job's editor holds above the per-frame remount: the
 * gallery's filter, the score threshold, the label policy and the accept marks.
 * Never persisted; an accept mark changes no provenance and moves no progress.
 */
export interface ReviewSession {
  readonly filter: ReviewFilter;
  readonly onFilter: (filter: ReviewFilter) => void;
  readonly threshold: number;
  readonly onThreshold: (threshold: number) => void;
  readonly policy: LabelPolicy;
  readonly onPolicy: (policy: LabelPolicy) => void;
  readonly preLabelRan: boolean;
  readonly isAccepted: (assetId: string, annotationId: string) => boolean;
  readonly accept: (assetId: string, annotationId: string) => void;
}

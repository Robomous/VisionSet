/**
 * The words the Analytics view says for the wire's vocabularies: metrics,
 * groupings, bucket keys and facets, statuses. A value this build has no words
 * for is spelled out of its identifier rather than shown raw — the metric,
 * grouping and status vocabularies only grow (`docs/content/analytics.md`,
 * *Compatibility*).
 */

import { GEOMETRY_LABELS } from "../../../data/geometryCategory";
import { formatCount } from "../../../lib/format";
import type { State } from "../../../patterns/StateChip";
import type { AnalyticsBucket, AnalyticsGroupBy, AnalyticsMetric, AnalyticsResult } from "../../analyticsQueries";

export const METRIC_LABELS = {
  class_counts: "Label counts",
  class_distribution: "Class balance",
  geometry_distribution: "Label size and shape",
  split_breakdown: "Labels per split",
  image_dimensions: "Image sizes",
  object_count_histogram: "Labels per image",
  spatial_distribution: "Where labels sit",
  quality_issue_counts: "Image quality signals",
  split_leakage: "Shared across splits",
  diversity: "Near-duplicates",
  label_verification: "Verified labels",
  confidence_distribution: "Model confidence",
  review_queue: "Labels worth a look",
  review_status_breakdown: "Review progress",
  reviewed_negatives: "Reviewed negatives",
  disagreement: "Model disagreement",
  comparison: "Comparison",
  class_confusion: "Class confusion",
  precision_recall: "Precision and recall",
  image_quality_distribution: "Image quality scores",
  embedding_score_distribution: "Embedding scores",
} as const satisfies Record<AnalyticsMetric, string>;

export const GROUP_LABELS = {
  class: "Class",
  geometry_kind: "Shape",
  split: "Split",
  width: "Width",
  height: "Height",
  aspect_ratio: "Aspect ratio",
  issue: "Signal",
  split_pair: "Split pair",
  similarity: "Similarity",
  provenance: "Origin",
  sharpness: "Sharpness",
  brightness: "Brightness",
  contrast: "Contrast",
  clipped_fraction: "Clipped pixels",
  short_edge: "Shorter edge",
  uniqueness: "Uniqueness",
  representativeness: "Representativeness",
  outlier_score: "Outlier score",
  relative_box_area: "Box share of image",
  mask_area: "Mask pixels",
  geometry_anomaly: "Unusual shape",
} as const satisfies Record<AnalyticsGroupBy, string>;

const SPLITS: Readonly<Record<string, string>> = { train: "Train", val: "Validation", test: "Test" };

const SIGNALS: Readonly<Record<string, string>> = {
  IMAGE_TOO_SMALL: "Too small",
  IMAGE_ASPECT_EXTREME: "Extreme aspect ratio",
  IMAGE_BLURRY: "Blurry",
  IMAGE_UNDEREXPOSED: "Underexposed",
  IMAGE_OVEREXPOSED: "Overexposed",
  IMAGE_CLIPPED: "Clipped highlights or shadows",
  IMAGE_LOW_CONTRAST: "Low contrast",
  IMAGE_UNMEASURABLE: "Could not be read",
  DUPLICATE_CONTENT: "Identical copies",
};

const ANOMALIES: Readonly<Record<string, string>> = {
  tiny: "Tiny",
  extreme_aspect_ratio: "Very long or thin",
  zero_side: "No width or height",
  outside_image: "Partly outside the image",
};

export const FACET_LABELS: Readonly<Record<string, string>> = {
  verified: "Verified",
  unreviewed: "Unreviewed",
  duplicate: "Duplicate",
  low_confidence: "Low confidence",
  unreviewed_model: "Unreviewed model label",
};

const REVIEW_STATES: Readonly<Record<string, string>> = {
  labeled: "Labeled",
  reviewed_empty: "Reviewed, empty",
  unreviewed: "Not reviewed",
  unreviewed_empty: "Empty, not reviewed",
};

const ORIGINS: Readonly<Record<string, string>> = { human: "By a person", model: "By a model", import: "Imported" };

const SIMILARITY: Readonly<Record<string, string>> = { near_duplicate: "Near-duplicate groups", singleton: "Unique images" };

/** "3D box" → "3D box", "box" → "Box": a label's first letter raised, the rest as written. */
export function raised(label: string): string {
  return label.charAt(0).toUpperCase() + label.slice(1);
}

/** `LOW_CONTRAST` or `low_contrast` → "Low contrast": for a value this build has no words for. */
export function spelled(identifier: string): string {
  const words = identifier.replace(/[_:]+/g, " ").trim().toLowerCase();
  return words.length === 0 ? identifier : words.charAt(0).toUpperCase() + words.slice(1);
}

export function metricLabel(metric: string): string {
  return (METRIC_LABELS as Readonly<Record<string, string>>)[metric] ?? spelled(metric);
}

export function groupLabel(groupBy: string): string {
  return (GROUP_LABELS as Readonly<Record<string, string>>)[groupBy] ?? spelled(groupBy);
}

export function splitWord(fold: string): string {
  return SPLITS[fold] ?? spelled(fold);
}

function number(value: number): string {
  if (Number.isInteger(value)) return formatCount(value);
  return value.toLocaleString(undefined, Math.abs(value) < 0.01 ? { maximumSignificantDigits: 2 } : { maximumFractionDigits: 2 });
}

/** Decimals enough to tell a histogram's neighbouring edges apart: the bin width's first significant digit, plus one. */
function edgeDecimals(result: AnalyticsResult): number {
  const [first, second] = result.histogram?.edges ?? [];
  const width = first === undefined || second === undefined ? 0 : Math.abs(second - first);
  if (!(width > 0) || !Number.isFinite(width)) return 2;
  return Math.min(12, Math.max(0, Math.ceil(-Math.log10(width))) + 1);
}

/** A histogram edge, or any value on its axis, at the precision that keeps its bins' labels distinct. */
export function edgeText(result: AnalyticsResult, value: number): string {
  return value.toLocaleString(undefined, { maximumFractionDigits: edgeDecimals(result) });
}

function binLabel(result: AnalyticsResult, key: string): string {
  const edges = result.histogram?.edges ?? [];
  const at = Number(key);
  const low = edges[at];
  const high = edges[at + 1];
  return low === undefined || high === undefined ? spelled(key) : `${edgeText(result, low)}–${edgeText(result, high)}`;
}

function keyLabel(result: AnalyticsResult, key: string): string {
  return result.histogram !== null ? binLabel(result, key) : wordOf(result.metric, result.group_by, key);
}

function wordOf(metric: string, groupBy: string | null, key: string): string {
  switch (metric) {
    case "object_count_histogram":
      return `${key} ${key === "1" ? "label" : "labels"}`;
    case "spatial_distribution": {
      const [x, y] = key.split(",").map(Number);
      return x === undefined || y === undefined || Number.isNaN(x) || Number.isNaN(y) ? spelled(key) : `Column ${x + 1}, row ${y + 1}`;
    }
    case "review_queue":
      return `Label ${key.slice(0, 8)}`;
    case "review_status_breakdown":
    case "reviewed_negatives":
      return REVIEW_STATES[key] ?? spelled(key);
  }
  switch (groupBy) {
    case "class":
      return key;
    case "geometry_kind": {
      const word = (GEOMETRY_LABELS as Readonly<Record<string, string>>)[key];
      return word === undefined ? spelled(key) : raised(word);
    }
    case "split":
      return splitWord(key);
    case "issue":
      return SIGNALS[key] ?? spelled(key);
    case "split_pair": {
      const parts = key.split(":");
      const similar = parts[0] === "similar";
      const folds = (similar ? parts.slice(1) : parts).map(splitWord).join(" and ");
      return similar ? `Similar in ${folds}` : `Identical in ${folds}`;
    }
    case "geometry_anomaly":
      return ANOMALIES[key] ?? spelled(key);
    case "similarity":
      return SIMILARITY[key] ?? spelled(key);
    case "provenance":
      return ORIGINS[key] ?? spelled(key);
    default:
      return key;
  }
}

/** What a bucket is called on screen, its facet after its key. */
export function bucketLabel(result: AnalyticsResult, bucket: AnalyticsBucket): string {
  const key = keyLabel(result, bucket.key);
  return bucket.facet === null ? key : `${key} · ${FACET_LABELS[bucket.facet] ?? spelled(bucket.facet)}`;
}

/** A bucket's identity within one answer: the review metrics repeat a key under two facets. */
export function bucketId(bucket: AnalyticsBucket): string {
  return `${bucket.key}\u0000${bucket.facet ?? ""}`;
}

export function valueText(value: number): string {
  return number(value);
}

/** A server sentence as a sentence: its first letter raised, a full stop at its end. */
export function reasonProse(reason: string): string {
  const trimmed = reason.trim();
  if (trimmed.length === 0) return trimmed;
  const raised = trimmed.charAt(0).toUpperCase() + trimmed.slice(1);
  return /[.!?]$/.test(raised) ? raised : `${raised}.`;
}

/** What `coverage` counts for this metric, whatever its unit says; `split_leakage` counts vectors once a model compares them. */
export function coverageNoun(metric: string, count: number, withModel = false): string {
  const one = count === 1;
  if (metric === "split_leakage" && withModel) return one ? "vector" : "vectors";
  switch (metric) {
    case "spatial_distribution":
    case "geometry_distribution":
      return one ? "label" : "labels";
    case "confidence_distribution":
      return one ? "model label" : "model labels";
    case "diversity":
    case "embedding_score_distribution":
      return one ? "vector" : "vectors";
    default:
      return one ? "asset" : "assets";
  }
}

/** What a measure means, keyed by metric or `metric:grouping`. UI copy: the wire carries no definition. */
const DEFINITIONS: Readonly<Record<string, string>> = {
  "image_quality_distribution:sharpness":
    "Variance of a Laplacian filter over a grey copy reduced to fit 512 pixels, offset to 128 and clipped to 0–255. A low value means blur.",
  "image_quality_distribution:brightness": "Mean grey value, 0 to 255, of a grey copy reduced to fit 512 pixels. Low reads as underexposed, high as overexposed.",
  "image_quality_distribution:contrast": "Standard deviation of the grey values of a copy reduced to fit 512 pixels. A low value means a flat image.",
  "image_quality_distribution:clipped_fraction":
    "Share of a reduced grey copy's pixels at 0–2 or 253–255: shadows or highlights with no detail left.",
  "image_quality_distribution:short_edge": "The image's shorter edge, in pixels.",
  "embedding_score_distribution:uniqueness":
    "Mean cosine distance from the image's vector to its nearest others, 0 to 2. Higher is rarer among the vectors measured here.",
  "embedding_score_distribution:representativeness": "How close the vector sits to its cluster's medoid, 0 to 1, where 1 is the medoid itself.",
  "embedding_score_distribution:outlier_score": "The vector's local outlier factor among its neighbours. Near 1 is typical; higher is more isolated.",
  diversity: "Groups of images whose vectors reach the cosine below, joined through any such pair. A singleton is in no group.",
  split_leakage: "Groups of content found in two folds: identical bytes, or near-duplicate vectors when a model compares them.",
  quality_issue_counts: "Images past each default image-signal threshold, and content hashes two or more assets share.",
  review_status_breakdown:
    "Assets by how far a person reviewed them: at least one judged label, no label and settled as annotated or accepted, or neither.",
  reviewed_negatives: "Assets with no label, split by whether a job settled them as annotated or accepted.",
  "geometry_distribution:relative_box_area":
    "For each label, the area of its enclosing box divided by the image's area. The box is not clipped, so the share can exceed 1.",
  "geometry_distribution:width": "For each label, the width of its enclosing box in image pixels, not clipped to the image.",
  "geometry_distribution:height": "For each label, the height of its enclosing box in image pixels, not clipped to the image.",
  "geometry_distribution:aspect_ratio": "For each label, its enclosing box's width divided by its height. A box of no height has none.",
  "geometry_distribution:mask_area": "For each mask, its foreground pixels. This is not a box area.",
  "geometry_distribution:geometry_anomaly": "Labels of an unusual size, shape or position. A label can be under more than one.",
};

/** The words for a provenance threshold this build knows; any other is spelled from its name. */
const THRESHOLDS: Readonly<Record<string, string>> = {
  min_short_edge: "Too small below",
  max_aspect_ratio: "Extreme aspect above",
  min_sharpness: "Blurry below",
  min_brightness: "Underexposed below",
  max_brightness: "Overexposed above",
  max_clipped_fraction: "Clipped above",
  min_contrast: "Low contrast below",
  k: "Neighbours compared",
  min_group_size: "Smallest cluster",
  coverage_radius: "Coverage radius",
  max_lof: "Outlier above",
  min_cosine: "Near-duplicate from",
};

/** Where a metric means something else by a threshold's name. */
const METRIC_THRESHOLDS: Readonly<Record<string, Readonly<Record<string, string>>>> = {
  geometry_distribution: {
    min_relative_area: "Tiny below",
    max_aspect_ratio: "Very long or thin above",
    frame_tolerance_px: "Edge tolerance (px)",
  },
};

/** The thresholds that sit on a score's own axis, so a histogram can mark where a signal starts. */
const MARKS: Partial<Readonly<Record<AnalyticsGroupBy, readonly string[]>>> = {
  sharpness: ["min_sharpness"],
  brightness: ["min_brightness", "max_brightness"],
  contrast: ["min_contrast"],
  clipped_fraction: ["max_clipped_fraction"],
  short_edge: ["min_short_edge"],
  outlier_score: ["max_lof"],
};

const REVIEW_NOTES: Readonly<Record<string, string>> = {
  embedding_score_distribution:
    "A score is a signal to review, never a verdict: a rare or isolated image may be exactly the case the dataset needs. Nothing is removed or moved on a score.",
  image_quality_distribution: "A value past a threshold is a signal to review, never a verdict. Nothing is removed on a measurement.",
  quality_issue_counts: "A signal is for a person to review, never a verdict. Nothing is removed on a signal.",
  diversity: "A near-duplicate is for a person to review: nothing is deleted, merged or moved to another fold.",
  split_leakage: "A shared group is for a person to review: nothing is reassigned or removed.",
  "geometry_distribution:geometry_anomaly":
    "Labels are counted, not images. A flag is for a person to review, never a verdict: a small or thin object may be exactly what is there.",
};

/** The thresholds each embedding score is judged by, of those the provenance carries. */
const EMBEDDING_THRESHOLDS: Partial<Readonly<Record<AnalyticsGroupBy, readonly string[]>>> = {
  uniqueness: ["k"],
  representativeness: ["min_group_size"],
  outlier_score: ["k", "max_lof"],
};

function compared(result: AnalyticsResult): boolean {
  return result.provenance?.embedding_model != null;
}

export interface ScoreThreshold {
  readonly name: string;
  readonly label: string;
  readonly value: number;
}

export function scoreDefinition(metric: string, groupBy: string | null): string | null {
  return DEFINITIONS[`${metric}:${groupBy ?? ""}`] ?? DEFINITIONS[metric] ?? null;
}

export function reviewNote(result: AnalyticsResult): string | null {
  const note = REVIEW_NOTES[`${result.metric}:${result.group_by ?? ""}`] ?? REVIEW_NOTES[result.metric] ?? null;
  if (note === null || result.metric !== "split_leakage" || compared(result)) return note;
  return `${note} Only identical bytes were compared: a zero is not a claim that the folds hold no similar images.`;
}

function threshold(metric: string, name: string, value: number): ScoreThreshold {
  return { name, label: METRIC_THRESHOLDS[metric]?.[name] ?? THRESHOLDS[name] ?? spelled(name), value };
}

/** The provenance thresholds that bear on this answer: an image score's own, every one otherwise. */
export function scoreThresholds(result: AnalyticsResult): readonly ScoreThreshold[] {
  const all = Object.entries(result.provenance?.thresholds ?? {});
  const scores = result.metric === "image_quality_distribution" ? MARKS : result.metric === "embedding_score_distribution" ? EMBEDDING_THRESHOLDS : undefined;
  const names = scores === undefined || result.group_by === null ? undefined : (scores[result.group_by] ?? []);
  const own = names === undefined ? undefined : new Set(names);
  return all.filter(([name]) => own === undefined || own.has(name)).map(([name, value]) => threshold(result.metric, name, value));
}

/** The thresholds a histogram of this answer can draw on its axis, in the provenance's own values. */
export function scoreMarks(result: AnalyticsResult): readonly ScoreThreshold[] {
  const names = result.group_by === null ? undefined : MARKS[result.group_by];
  const thresholds = result.provenance?.thresholds ?? {};
  return (names ?? []).flatMap((name) => {
    const value = thresholds[name];
    return value === undefined ? [] : [threshold(result.metric, name, value)];
  });
}

/** What an answer with nothing counted says, where a zero means something of its own. */
export function emptyProse(result: AnalyticsResult): string | null {
  if (result.metric !== "split_leakage") return null;
  return compared(result) ? "No identical or near-duplicate content is shared across splits." : "No identical content is shared across splits.";
}

/** The answer on screen is the last question's. */
export const UPDATING: State = { tone: "active", label: "Updating" };

export function statusState(result: AnalyticsResult): State {
  switch (result.status) {
    case "available":
      return { tone: "done", label: "Measured" };
    case "stale":
      return { tone: "waiting", glyph: "review", label: "Out of date" };
    default:
      return { tone: "draft", label: "Not available here" };
  }
}

/** The measures whose bars are a histogram's bins, keyed by their place in it. */
const BINNED: ReadonlySet<string> = new Set<AnalyticsMetric>(["image_dimensions", "geometry_distribution", "confidence_distribution", "image_quality_distribution", "embedding_score_distribution"]);

/** What a measure is grouped by when nobody said, where its keys need words. */
const DEFAULT_GROUPS: Readonly<Record<string, AnalyticsGroupBy>> = {
  geometry_distribution: "relative_box_area",
  split_breakdown: "split",
  quality_issue_counts: "issue",
  split_leakage: "split_pair",
  diversity: "similarity",
};

/** A saved bar's name from its key alone: a bin's edges belong to an answer, so a bin is numbered. */
export function savedBucketLabel(metric: string, groupBy: string | null, key: string): string {
  if (BINNED.has(metric) && /^\d+$/.test(key)) return `bar ${Number(key) + 1}`;
  return wordOf(metric, groupBy ?? DEFAULT_GROUPS[metric] ?? null, key);
}

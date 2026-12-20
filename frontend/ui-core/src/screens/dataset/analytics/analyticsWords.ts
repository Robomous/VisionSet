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
  geometry_distribution: "Shapes",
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

const FACETS: Readonly<Record<string, string>> = {
  verified: "Verified",
  unreviewed: "Unreviewed",
  duplicate: "Duplicate",
  low_confidence: "Low confidence",
  unreviewed_model: "Unreviewed model label",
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

function splitWord(fold: string): string {
  return SPLITS[fold] ?? spelled(fold);
}

function number(value: number): string {
  return Number.isInteger(value) ? formatCount(value) : value.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

function binLabel(result: AnalyticsResult, key: string): string {
  const edges = result.histogram?.edges ?? [];
  const at = Number(key);
  const low = edges[at];
  const high = edges[at + 1];
  return low === undefined || high === undefined ? spelled(key) : `${number(low)}–${number(high)}`;
}

function keyLabel(result: AnalyticsResult, key: string): string {
  if (result.histogram !== null) return binLabel(result, key);
  switch (result.metric) {
    case "object_count_histogram":
      return `${key} ${key === "1" ? "label" : "labels"}`;
    case "spatial_distribution": {
      const [x, y] = key.split(",").map(Number);
      return x === undefined || y === undefined || Number.isNaN(x) || Number.isNaN(y) ? spelled(key) : `Column ${x + 1}, row ${y + 1}`;
    }
    case "review_queue":
      return `Label ${key.slice(0, 8)}`;
  }
  switch (result.group_by) {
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
  return bucket.facet === null ? key : `${key} · ${FACETS[bucket.facet] ?? spelled(bucket.facet)}`;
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

/** What `coverage` counts for this metric, whatever its unit says. */
export function coverageNoun(metric: string, count: number): string {
  const one = count === 1;
  switch (metric) {
    case "spatial_distribution":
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

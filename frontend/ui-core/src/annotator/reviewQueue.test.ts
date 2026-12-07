import { describe, expect, it } from "vitest";

import { SEGMENT_LABEL } from "../screens/batchState";
import {
  NO_FILTER,
  acceptBlockedBy,
  activeFilterChips,
  assetProvenance,
  clampThreshold,
  clearFilterKey,
  confirmBlockedBy,
  eligible,
  isLowScore,
  isUnscored,
  matchesFilter,
  needsLook,
  nextEligible,
  reviewCounts,
  reviewReasons,
  tagOnBlockedBy,
  tagReviewRows,
  undecidedModelTags,
  unsettled,
  type ReviewAsset,
} from "./reviewQueue";

function asset(overrides: Partial<ReviewAsset> = {}): ReviewAsset {
  return {
    progress: "unannotated",
    annotation_count: 0,
    model_count: 0,
    unscored_model_count: 0,
    min_confidence: null,
    bulk_confirmed: false,
    classes: [],
    model_classes: [],
    ...overrides,
  };
}

const modelLabeled = (score: number | null, classes: string[] = ["cat"]): ReviewAsset =>
  asset({
    progress: "pre_labeled",
    annotation_count: classes.length,
    model_count: classes.length,
    unscored_model_count: score === null ? classes.length : 0,
    min_confidence: score,
    classes,
    model_classes: classes,
  });

const CONTEXT = { threshold: 0.5, preLabelRan: true };

describe("unsettled and needs a look", () => {
  it("reads unsettled off the segment grouping", () => {
    for (const progress of ["unannotated", "pre_labeled", "review_pending", null] as const) {
      expect(unsettled(asset({ progress }))).toBe(true);
    }
    for (const progress of ["annotated", "accepted", "skipped"] as const) {
      expect(unsettled(asset({ progress }))).toBe(false);
    }
  });

  it("keeps a bulk-confirmed frame in view though it is settled", () => {
    const bulk = asset({ progress: "annotated", bulk_confirmed: true, model_count: 1, annotation_count: 1 });
    expect(unsettled(bulk)).toBe(false);
    expect(needsLook(bulk)).toBe(true);
    expect(needsLook(asset({ progress: "annotated" }))).toBe(false);
  });
});

describe("scores", () => {
  it("is low only below the threshold, and only while the frame needs a look", () => {
    expect(isLowScore(modelLabeled(0.31), 0.5)).toBe(true);
    expect(isLowScore(modelLabeled(0.5), 0.5)).toBe(false);
    expect(isLowScore({ ...modelLabeled(0.31), progress: "annotated" }, 0.5)).toBe(false);
    expect(isLowScore({ ...modelLabeled(0.31), progress: "annotated", bulk_confirmed: true }, 0.5)).toBe(true);
  });

  it("never treats a missing score as low or high", () => {
    const unscored = modelLabeled(null);
    expect(isUnscored(unscored)).toBe(true);
    expect(isLowScore(unscored, 1)).toBe(false);
    expect(isUnscored(asset())).toBe(false);
  });

  it("reads a frame unscored when one model label lacks a score, however high the rest", () => {
    const high = { ...modelLabeled(0.9, ["cat", "dog"]), unscored_model_count: 1 };
    expect(isUnscored(high)).toBe(true);
    expect(isLowScore(high, 0.5)).toBe(false);
    expect(reviewReasons(high, CONTEXT).map((reason) => reason.text)).toEqual([
      "Model-labeled, not yet reviewed",
      "Some model labels have no score",
    ]);
    const both = { ...modelLabeled(0.2, ["cat", "dog"]), unscored_model_count: 1 };
    expect([isLowScore(both, 0.5), isUnscored(both)]).toEqual([true, true]);
    expect(reviewReasons(both, CONTEXT).map((reason) => reason.kind)).toEqual(["model-unreviewed", "low-score", "unscored"]);
  });

  it("clamps the threshold to two decimals", () => {
    expect(clampThreshold(0.334)).toBe(0.33);
    expect(clampThreshold(-1)).toBe(0);
    expect(clampThreshold(4)).toBe(1);
    expect(clampThreshold(Number.NaN)).toBe(0.5);
  });
});

describe("why a frame wants a look", () => {
  it("names an unreviewed model frame and its low score", () => {
    expect(reviewReasons(modelLabeled(0.31), CONTEXT).map((reason) => reason.text)).toEqual([
      "Model-labeled, not yet reviewed",
      "Score 0.31 below 0.50",
    ]);
  });

  it("says no score rather than a number", () => {
    expect(reviewReasons(modelLabeled(null), CONTEXT).map((reason) => reason.kind)).toEqual(["model-unreviewed", "unscored"]);
  });

  it("says the model predicted nothing only after a run, and never calls it reviewed", () => {
    expect(reviewReasons(asset(), CONTEXT).map((reason) => reason.kind)).toEqual(["predicted-nothing"]);
    expect(reviewReasons(asset(), { ...CONTEXT, preLabelRan: false }).map((reason) => reason.kind)).toEqual(["not-labeled"]);
    expect(unsettled(asset())).toBe(true);
  });

  it("keeps bulk confirmation distinct from a person's review", () => {
    const bulk = { ...modelLabeled(0.9), progress: "annotated" as const, bulk_confirmed: true };
    expect(reviewReasons(bulk, CONTEXT).map((reason) => reason.kind)).toEqual(["bulk-confirmed"]);
    expect(reviewReasons({ ...bulk, bulk_confirmed: false }, CONTEXT)).toEqual([]);
  });

  it("names a submitted frame and a labeled-but-unsettled one", () => {
    expect(reviewReasons(asset({ progress: "review_pending", annotation_count: 1 }), CONTEXT)[0]?.kind).toBe("review-pending");
    expect(reviewReasons(asset({ annotation_count: 2 }), CONTEXT)[0]?.kind).toBe("not-settled");
  });
});

describe("the filter", () => {
  it("reads provenance off the counts", () => {
    expect(assetProvenance(modelLabeled(0.4))).toBe("model");
    expect(assetProvenance(asset({ annotation_count: 2 }))).toBe("person");
    expect(assetProvenance(asset({ annotation_count: 3, model_count: 1 }))).toBe("mixed");
    expect(assetProvenance(asset())).toBe("none");
  });

  it("narrows by segment, class, provenance and score together", () => {
    const cat = modelLabeled(0.3, ["cat"]);
    const dog = modelLabeled(0.8, ["dog"]);
    const person = asset({ progress: "annotated", annotation_count: 1, classes: ["cat"] });
    const all = [cat, dog, person];
    const pass = (filter: typeof NO_FILTER): ReviewAsset[] => all.filter((one) => matchesFilter(one, filter, 0.5));

    expect(pass(NO_FILTER)).toEqual(all);
    expect(pass({ ...NO_FILTER, labelClass: "cat" })).toEqual([cat, person]);
    expect(pass({ ...NO_FILTER, labelClass: "cat", provenance: "model" })).toEqual([cat]);
    expect(pass({ ...NO_FILTER, segment: "done" })).toEqual([person]);
    expect(pass({ ...NO_FILTER, score: "low" })).toEqual([cat]);
    expect(pass({ ...NO_FILTER, score: "unscored" })).toEqual([]);
  });

  it("makes one clearable chip per narrowing", () => {
    const filter = { segment: "pre_labeled", labelClass: "cat", provenance: "model", score: "low" } as const;
    const chips = activeFilterChips(filter, 0.45, (segment) => SEGMENT_LABEL[segment]);
    expect(chips.map((chip) => chip.text)).toEqual(["Model-labeled", "Class: cat", "Model-written", "Score below 0.45"]);
    expect(clearFilterKey(filter, "labelClass")).toEqual({ ...filter, labelClass: null });
    expect(activeFilterChips(NO_FILTER, 0.5, () => "")).toEqual([]);
  });
});

describe("next eligible", () => {
  const job = [modelLabeled(0.9), asset({ progress: "annotated", annotation_count: 1 }), modelLabeled(0.2), asset({ progress: "skipped" })];
  const unsettledOnly = (one: ReviewAsset): boolean => eligible(one, "unsettled", NO_FILTER, 0.5);

  it("steps forward and back, wrapping at the ends", () => {
    expect(nextEligible(job, 0, 1, unsettledOnly)).toBe(2);
    expect(nextEligible(job, 2, 1, unsettledOnly)).toBe(0);
    expect(nextEligible(job, 0, -1, unsettledOnly)).toBe(2);
  });

  it("answers null when no other frame qualifies, never the frame on screen", () => {
    expect(nextEligible(job, 2, 1, (one) => eligible(one, "low-score", NO_FILTER, 0.5))).toBeNull();
    expect(nextEligible([], 0, 1, unsettledOnly)).toBeNull();
  });

  it("reaches bulk-confirmed frames by their own filter and target, never by `unsettled`", () => {
    const bulk = { ...modelLabeled(0.9), progress: "annotated" as const, bulk_confirmed: true };
    const frames = [modelLabeled(0.2), bulk, asset({ progress: "annotated", annotation_count: 1 })];
    const bulkOnly = { ...NO_FILTER, provenance: "bulk" as const };
    expect(frames.filter((one) => matchesFilter(one, bulkOnly, 0.5))).toEqual([bulk]);
    expect(nextEligible(frames, 0, 1, (one) => eligible(one, "bulk-confirmed", NO_FILTER, 0.5))).toBe(1);
    expect(nextEligible(frames, 0, 1, (one) => eligible(one, "unsettled", bulkOnly, 0.5))).toBeNull();
  });

  it("respects the active filter", () => {
    const dogs = { ...NO_FILTER, labelClass: "dog" };
    expect(nextEligible(job, 1, 1, (one) => eligible(one, "unsettled", dogs, 0.5))).toBeNull();
  });
});

describe("counts", () => {
  it("counts what needs review, what scores low, what has no score and what was bulk-confirmed", () => {
    const job = [
      modelLabeled(0.2),
      modelLabeled(null),
      { ...modelLabeled(0.9), progress: "annotated" as const, bulk_confirmed: true },
      asset({ progress: "accepted", annotation_count: 1 }),
    ];
    expect(reviewCounts(job, { ...NO_FILTER, segment: "pre_labeled" }, 0.5)).toEqual({
      total: 4,
      shown: 2,
      needReview: 2,
      lowScore: 1,
      unscored: 1,
      bulkConfirmed: 1,
    });
  });
});

describe("per-tag review", () => {
  const tags = [
    { id: "m1", label_class: "cat", provenance: "model", confidence: 0.3 },
    { id: "m2", label_class: "dog", provenance: "model", confidence: null },
    { id: "h1", label_class: "indoor", provenance: "human", confidence: null },
  ];

  it("marks only model tags as accepted, from the session's marks", () => {
    const rows = tagReviewRows(tags, (id) => id === "m1" || id === "h1");
    expect(rows.map((row) => [row.id, row.fromModel, row.accepted])).toEqual([
      ["m1", true, true],
      ["m2", true, false],
      ["h1", false, false],
    ]);
    expect(undecidedModelTags(rows)).toBe(1);
  });

  it("allows anything under multi-label", () => {
    const rows = tagReviewRows(tags, () => false);
    expect(acceptBlockedBy("multi_label", rows, "m1")).toBeNull();
    expect(tagOnBlockedBy("multi_label", rows, "car")).toBeNull();
  });

  it("withholds a second held label under single-label, naming what to reject", () => {
    const rows = tagReviewRows(tags, () => false);
    expect(acceptBlockedBy("single_label", rows, "m1")).toBe("Single-label: reject indoor first");
    expect(tagOnBlockedBy("single_label", rows, "car")).toBe("Single-label: reject indoor first");
    // Turning an existing tag off is never withheld.
    expect(tagOnBlockedBy("single_label", rows, "indoor")).toBeNull();
  });

  it("withholds Confirm under single-label while the frame holds more than one tag, naming them", () => {
    const rows = tagReviewRows(tags, () => false);
    expect(confirmBlockedBy("multi_label", rows)).toBeNull();
    expect(confirmBlockedBy("single_label", rows)).toBe(
      "Single-label: this frame has 3 tags (cat, dog, indoor) — reject all but one before confirming",
    );
    expect(confirmBlockedBy("single_label", rows.slice(0, 1))).toBeNull();
  });

  it("lets the first accept through on a frame of only model tags, then holds the rest", () => {
    const modelOnly = tags.slice(0, 2);
    expect(acceptBlockedBy("single_label", tagReviewRows(modelOnly, () => false), "m1")).toBeNull();
    const afterAccept = tagReviewRows(modelOnly, (id) => id === "m1");
    expect(acceptBlockedBy("single_label", afterAccept, "m2")).toBe("Single-label: reject cat first");
  });
});

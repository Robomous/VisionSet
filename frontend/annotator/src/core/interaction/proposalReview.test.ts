import { describe, expect, it } from "vitest";

import {
  IDLE_REVIEW,
  acceptRefused,
  acceptableIds,
  acceptedReview,
  answeredReview,
  askingReview,
  authorOf,
  candidateAt,
  clearProposalSelection,
  invertProposalSelection,
  proposalClasses,
  proposalContextKey,
  proposalFocusMoved,
  proposalKind,
  proposalRejected,
  proposalTasks,
  proposalToggled,
  refusedReview,
  reviewDiscarded,
  reviewInvalidated,
  selectVisibleProposals,
  visibleProposals,
  withReviewFilters,
  type ProposalContext,
  type ProposalReviewState,
  type ReviewAnswer,
  type ReviewCandidate,
  type ReviewProvenance,
} from "./proposalReview";

const CONTEXT: ProposalContext = {
  jobId: "job",
  assetId: "asset-1",
  schemaVersion: 3,
  connectionId: "detector",
  modelRevision: "main",
  task: "detect",
  segmenterConnectionId: null,
  segmenterRevision: null,
};
const KEY = proposalContextKey(CONTEXT);

const PROVENANCE: ReviewProvenance = {
  modelRef: "org/detector@main",
  modelId: "org/detector",
  modelRevision: "main",
  runtime: "transformers",
  task: "detect",
  prompt: "text_detect",
  stages: [],
};

function candidate(id: string, labelClass: string, confidence: number, task = "detect"): ReviewCandidate {
  const at = Number(id.replace(/\D/g, "")) * 100;
  return {
    id,
    labelClass,
    label: labelClass,
    confidence,
    maskConfidence: null,
    task,
    geometry: { type: "bbox", x: at, y: 0, width: 50, height: 50 },
    alreadyLabeled: false,
  };
}

const ANSWER: ReviewAnswer = {
  provenance: PROVENANCE,
  candidates: [
    candidate("p1", "car", 0.4),
    candidate("p2", "person", 0.9, "pose"),
    candidate("p3", "car", 0.7),
    candidate("p4", "truck", 0.2),
  ],
};

function shown(answer: ReviewAnswer = ANSWER): ProposalReviewState {
  const asked = askingReview(IDLE_REVIEW, KEY);
  return answeredReview(asked, asked.serial, KEY, answer);
}

const ids = (list: readonly ReviewCandidate[]): string[] => list.map((one) => one.id);

describe("asking and answering", () => {
  it("shows an answer sorted by confidence, nothing selected, the first focused", () => {
    const state = shown();
    expect(state.status).toBe("shown");
    expect(ids(state.candidates)).toEqual(["p2", "p3", "p1", "p4"]);
    expect(state.selected.size).toBe(0);
    expect(state.focused).toBe("p2");
  });

  it("an empty answer is none, not idle", () => {
    expect(shown({ provenance: PROVENANCE, candidates: [] }).status).toBe("none");
  });

  it("drops an answer to an older ask", () => {
    const first = askingReview(IDLE_REVIEW, KEY);
    const second = askingReview(first, KEY);
    expect(answeredReview(second, first.serial, KEY, ANSWER)).toBe(second);
    expect(refusedReview(second, first.serial, KEY, "no")).toBe(second);
  });

  it("drops a late answer after the asset changed", () => {
    const asked = askingReview(IDLE_REVIEW, KEY);
    const moved = reviewInvalidated(asked, proposalContextKey({ ...CONTEXT, assetId: "asset-2" }));
    expect(moved.status).toBe("idle");
    const late = answeredReview(moved, asked.serial, KEY, ANSWER);
    expect(late).toBe(moved);
    expect(visibleProposals(late)).toEqual([]);
  });

  it("clears what is shown when the model revision, task or schema moves", () => {
    for (const change of [{ modelRevision: "v2" }, { task: "segment" }, { schemaVersion: 4 }, { jobId: "other" }]) {
      const state = reviewInvalidated(shown(), proposalContextKey({ ...CONTEXT, ...change }));
      expect(state.status).toBe("idle");
      expect(state.candidates).toEqual([]);
    }
  });

  it("keeps the session by identity when the key is the same", () => {
    const state = shown();
    expect(reviewInvalidated(state, KEY)).toBe(state);
  });

  it("a refusal carries prose and nothing to accept", () => {
    const asked = askingReview(IDLE_REVIEW, KEY);
    const state = refusedReview(asked, asked.serial, KEY, "This model is not set up.");
    expect(state.status).toBe("refused");
    expect(state.refusal).toBe("This model is not set up.");
    expect(acceptableIds(state, "shown")).toEqual([]);
  });

  it("discarding drops an answer still in flight", () => {
    const asked = askingReview(IDLE_REVIEW, KEY);
    const gone = reviewDiscarded(asked);
    expect(answeredReview(gone, asked.serial, KEY, ANSWER)).toBe(gone);
  });
});

describe("filters and selection", () => {
  it("filters by class, task and minimum confidence", () => {
    const state = shown();
    expect(ids(visibleProposals(withReviewFilters(state, { classes: new Set(["car"]) })))).toEqual(["p3", "p1"]);
    expect(ids(visibleProposals(withReviewFilters(state, { tasks: new Set(["pose"]) })))).toEqual(["p2"]);
    expect(ids(visibleProposals(withReviewFilters(state, { minimumConfidence: 0.5 })))).toEqual(["p2", "p3"]);
    expect(proposalClasses(state)).toEqual(["person", "car", "truck"]);
    expect(proposalTasks(state)).toEqual(["pose", "detect"]);
  });

  it("accepting the selection sends only what is selected and still visible", () => {
    let state = selectVisibleProposals(shown());
    expect(acceptableIds(state, "selected")).toEqual(["p2", "p3", "p1", "p4"]);
    state = withReviewFilters(state, { minimumConfidence: 0.5 });
    expect(acceptableIds(state, "selected")).toEqual(["p2", "p3"]);
    expect(acceptableIds(state, "shown")).toEqual(["p2", "p3"]);
  });

  it("a hidden candidate cannot be toggled, and invert leaves a hidden selection alone", () => {
    let state = proposalToggled(shown(), "p4");
    state = withReviewFilters(state, { classes: new Set(["car"]) });
    expect(proposalToggled(state, "p4")).toBe(state);
    state = invertProposalSelection(state);
    expect([...state.selected].sort()).toEqual(["p1", "p3", "p4"]);
    expect(acceptableIds(state, "selected")).toEqual(["p3", "p1"]);
    expect(clearProposalSelection(state).selected.size).toBe(0);
  });

  it("focus moves through what is visible and stops at the ends", () => {
    let state = withReviewFilters(shown(), { classes: new Set(["car"]) });
    expect(state.focused).toBe("p3");
    state = proposalFocusMoved(state, 1);
    expect(state.focused).toBe("p1");
    expect(proposalFocusMoved(state, 1)).toBe(state);
    expect(proposalFocusMoved(state, -5).focused).toBe("p3");
  });
});

describe("already labeled", () => {
  const LABELED: ReviewAnswer = {
    ...ANSWER,
    candidates: ANSWER.candidates.map((one) => ({ ...one, alreadyLabeled: one.id === "p2" || one.id === "p4" })),
  };

  it("stays in view, and no bulk action selects or sends it", () => {
    const state = shown(LABELED);
    expect(ids(visibleProposals(state))).toEqual(["p2", "p3", "p1", "p4"]);
    expect(acceptableIds(state, "shown")).toEqual(["p3", "p1"]);
    expect(acceptableIds(selectVisibleProposals(state), "selected")).toEqual(["p3", "p1"]);
    expect(acceptableIds(invertProposalSelection(state), "selected")).toEqual(["p3", "p1"]);
  });

  it("is sent when selected by hand, which All keeps and Invert lets go of", () => {
    const state = proposalToggled(shown(LABELED), "p2");
    expect(acceptableIds(state, "selected")).toEqual(["p2"]);
    expect(acceptableIds(state, "shown")).toEqual(["p3", "p1"]);
    expect(acceptableIds(selectVisibleProposals(state), "selected")).toEqual(["p2", "p3", "p1"]);
    expect(acceptableIds(invertProposalSelection(state), "selected")).toEqual(["p3", "p1"]);
  });

  it("leaves nothing to accept in bulk when every candidate is", () => {
    const state = shown({ ...ANSWER, candidates: ANSWER.candidates.map((one) => ({ ...one, alreadyLabeled: true })) });
    expect(state.status).toBe("shown");
    expect(acceptableIds(state, "shown")).toEqual([]);
  });
});

describe("rejecting", () => {
  it("a rejected proposal is never accepted, in either scope", () => {
    let state = selectVisibleProposals(shown());
    state = proposalRejected(state, "p3");
    expect(state.rejectedCount).toBe(1);
    expect(acceptableIds(state, "selected")).not.toContain("p3");
    expect(acceptableIds(state, "shown")).not.toContain("p3");
    expect(proposalToggled(state, "p3")).toBe(state);
  });

  it("moves the focus to the next visible candidate", () => {
    const state = proposalRejected(shown(), "p2");
    expect(state.focused).toBe("p3");
  });

  it("rejecting the last one leaves nothing to accept", () => {
    const one = shown({ provenance: PROVENANCE, candidates: [candidate("p1", "car", 0.5)] });
    const state = proposalRejected(one, "p1");
    expect(state.status).toBe("none");
    expect(acceptableIds(state, "shown")).toEqual([]);
  });
});

describe("accepting", () => {
  it("accepted proposals leave the session and the rest stay to review", () => {
    const state = acceptedReview(proposalToggled(shown(), "p2"), shown().serial, ["p2"]);
    expect(ids(state.candidates)).toEqual(["p3", "p1", "p4"]);
    expect(state.selected.size).toBe(0);
  });

  it("an acceptance of an older answer changes nothing", () => {
    const state = shown();
    expect(acceptedReview(state, state.serial - 1, ["p2"])).toBe(state);
  });

  it("accepting everything ends the session", () => {
    const state = shown();
    expect(acceptedReview(state, state.serial, ["p1", "p2", "p3", "p4"]).status).toBe("idle");
  });

  it("a refused acceptance keeps the candidates and says why", () => {
    const state = acceptRefused(shown(), shown().serial, "Propose again.");
    expect(state.status).toBe("shown");
    expect(state.refusal).toBe("Propose again.");
    expect(state.candidates).toHaveLength(4);
  });
});

describe("hit testing", () => {
  it("finds a visible box, never a filtered one", () => {
    const state = shown();
    expect(candidateAt(state, [325, 25], 2)).toBe("p3");
    expect(candidateAt(withReviewFilters(state, { classes: new Set(["person"]) }), [325, 25], 2)).toBeNull();
  });

  it("reaches keypoints by their extent and never a tag", () => {
    const state = shown({
      provenance: PROVENANCE,
      candidates: [
        { ...candidate("p1", "person", 0.8), geometry: { type: "keypoints", points: [[10, 10], [40, 60]], visibility: [2, 2] } },
        { ...candidate("p2", "scene", 0.9), geometry: { type: "classification_tag" } },
      ],
    });
    expect(candidateAt(state, [20, 30], 2)).toBe("p1");
    expect(candidateAt(state, [200, 200], 2)).toBeNull();
  });
});

describe("provenance", () => {
  it("names a pipeline composite and its last stage the author", () => {
    const composite: ReviewProvenance = {
      ...PROVENANCE,
      stages: [
        { role: "detector", modelId: "org/detector", modelRevision: "main", runtime: "transformers", task: "detect", prompt: "text_detect" },
        { role: "segmenter", modelId: "org/sam", modelRevision: "r2", runtime: "sam", task: "segment", prompt: "box_suggest" },
      ],
    };
    expect(proposalKind(composite)).toBe("composite");
    expect(authorOf(composite)).toMatchObject({ modelId: "org/sam", modelRevision: "r2" });
    expect(proposalKind(PROVENANCE)).toBe("automatic");
    expect(authorOf(PROVENANCE)).toEqual({ modelId: "org/detector", modelRevision: "main" });
    expect(proposalKind({ ...PROVENANCE, prompt: "point_suggest" })).toBe("interactive");
  });
});

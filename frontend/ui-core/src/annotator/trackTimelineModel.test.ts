import { describe, expect, it } from "vitest";

import type { FrameOccurrence, Track } from "./trackQueries";
import {
  LOW_FOR_RUN,
  MARK_ORDER,
  MARK_WORDS,
  SCORE_RULES,
  SIGN_WORDS,
  TIMELINE_HELP,
  adjacentTrack,
  cellWords,
  frameName,
  frameNameIn,
  gapStep,
  resetPlan,
  scoreWords,
  timelineAssetsOf,
  timelineCells,
  trackMove,
  trackMoveReason,
  type TimelineAsset,
} from "./trackTimelineModel";

const SOURCE = "source-a";

/** Positions 1..6, 7 never extracted, 8; `a1` repeats at 1 and 4; `x` is another job's. */
const OCCURRENCES: FrameOccurrence[] = [
  { id: "o8", source_id: SOURCE, position: 8, timestamp: null, asset_id: "a8" },
  { id: "o1", source_id: SOURCE, position: 1, timestamp: null, asset_id: "a1" },
  { id: "o2", source_id: SOURCE, position: 2, timestamp: null, asset_id: "a2" },
  { id: "o3", source_id: SOURCE, position: 3, timestamp: null, asset_id: "x" },
  { id: "o4", source_id: SOURCE, position: 4, timestamp: null, asset_id: "a1" },
  { id: "o5", source_id: SOURCE, position: 5, timestamp: null, asset_id: "a5" },
  { id: "o6", source_id: SOURCE, position: 6, timestamp: null, asset_id: "a6" },
];

function observed(occurrenceId: string, annotationId = `ann-${occurrenceId}`) {
  const at = OCCURRENCES.find((one) => one.id === occurrenceId)!;
  return { occurrence_id: at.id, position: at.position, asset_id: at.asset_id, annotation_id: annotationId, timestamp: null };
}

function track(id: string, occurrences: string[]): Track {
  return { id, source_id: SOURCE, label_class: "car", external_id: null, observations: occurrences.map((one) => observed(one)) };
}

const JOB = new Map<string, TimelineAsset>([
  ["a1", { index: 0, locked: null, progress: "unannotated" }],
  ["a2", { index: 1, locked: null, progress: "annotated" }],
  ["a5", { index: 2, locked: "accepted, not writable here", progress: "accepted" }],
  ["a6", { index: 3, locked: null, progress: null }],
  ["a8", { index: 4, locked: null, progress: null }],
]);
const IN_JOB = new Set(JOB.keys());

describe("the timeline's cells", () => {
  it("is one cell per occurrence in position order, keyed by the occurrence — a repeated frame is two cells", () => {
    const cells = timelineCells({ occurrences: OCCURRENCES, track: null, jobAssets: JOB, currentPosition: 4 });
    expect(cells.map((one) => one.position)).toEqual([1, 2, 3, 4, 5, 6, 8]);
    const repeated = cells.filter((one) => one.assetId === "a1");
    expect(repeated.map((one) => one.key)).toEqual(["o1", "o4"]);
    expect(repeated.map((one) => one.current)).toEqual([false, true]);
    expect(new Set(cells.map((one) => one.key)).size).toBe(cells.length);
  });

  it("marks observed, gaps and frames another job holds, and observations outside the job stay observed", () => {
    const cells = timelineCells({ occurrences: OCCURRENCES, track: track("t", ["o1", "o3", "o5"]), jobAssets: JOB, currentPosition: null });
    const by = new Map(cells.map((one) => [one.position, one]));
    expect(by.get(1)?.state).toBe("observed");
    expect(by.get(2)?.state).toBe("gap");
    expect(by.get(3)?.state).toBe("outside");
    expect(by.get(3)?.observed).toBe(true);
    expect(by.get(3)?.jobIndex).toBeNull();
    expect(by.get(4)?.state).toBe("gap");
  });

  it("names each cell in the legend's words for on the track, not on it and outside this job", () => {
    const cells = timelineCells({ occurrences: OCCURRENCES, track: track("t", ["o1"]), jobAssets: JOB, currentPosition: null });
    const by = new Map(cells.map((one) => [one.position, one]));
    expect(cellWords(by.get(1)!)).toContain(`, ${SIGN_WORDS.observed}`);
    expect(cellWords(by.get(2)!)).toContain(`, ${SIGN_WORDS.gap}`);
    expect(cellWords(by.get(3)!)).toContain(`, ${SIGN_WORDS.outside}`);
    expect(cellWords({ ...by.get(3)!, observed: true })).toContain(`, ${SIGN_WORDS.outsideObserved}`);
    expect(cellWords({ ...by.get(2)!, stop: true })).toContain(SIGN_WORDS.stop);
  });

  it("names a cell's frame as the editor counts it and by its source position, and only the source where the job does not hold it", () => {
    const cells = timelineCells({ occurrences: OCCURRENCES, track: track("t", ["o1", "o3", "o5"]), jobAssets: JOB, currentPosition: null });
    const by = new Map(cells.map((one) => [one.position, one]));
    const index = by.get(2)!.jobIndex!;
    expect(cellWords(by.get(2)!)).toMatch(new RegExp(`^Frame ${index + 1} · source 2, `));
    expect(cellWords(by.get(3)!)).toMatch(/^Source frame 3, on the track, outside this job/);
  });

  it("writes a frame's two numbers one way everywhere", () => {
    expect(frameName(41, 1)).toBe("Frame 2 · source 41");
    expect(frameName(41, null)).toBe("Source frame 41");
    expect(frameNameIn(41, 1)).toBe("frame 2 · source 41");
    expect(frameNameIn(41, undefined)).toBe("source frame 41");
  });

  it("says a frame that is not writable, from the declaration it was given, and counts held-out positions", () => {
    const cells = timelineCells({ occurrences: OCCURRENCES, track: null, jobAssets: JOB, currentPosition: null });
    const by = new Map(cells.map((one) => [one.position, one]));
    expect(by.get(5)?.locked).toBe("accepted, not writable here");
    expect(cellWords(by.get(5)!)).toContain("accepted, not writable here");
    expect(by.get(8)?.missingBefore).toBe(1);
    expect(by.get(6)?.missingBefore).toBe(0);
  });

  it("draws a previewed proposal's frames with their score, and no score where none was given", () => {
    const cells = timelineCells({
      occurrences: OCCURRENCES,
      track: track("t", ["o1"]),
      jobAssets: JOB,
      currentPosition: null,
      ghost: [{ occurrenceId: "o4", confidence: 0.83 }],
      range: { start: 2, end: 5 },
      stoppedAt: 5,
    });
    const by = new Map(cells.map((one) => [one.position, one]));
    expect(by.get(4)?.ghost?.confidence).toBe(0.83);
    expect(by.get(1)?.ghost).toBeNull();
    expect(by.get(1)?.state).toBe("observed");
    expect(cellWords(by.get(4)!)).toContain("proposed, model score 0.83 of 1, not a probability");
    expect(cellWords(by.get(4)!)).not.toMatch(/%|confidence/);
    expect(cellWords(by.get(1)!)).not.toContain("score");
    expect(cells.filter((one) => one.inRange).map((one) => one.position)).toEqual([2, 3, 4, 5]);
    expect(cells.filter((one) => one.stop).map((one) => one.position)).toEqual([5]);
  });
});

describe("a proposal's score", () => {
  it("is said on a 0–1 scale as an uncalibrated model score, never a percent", () => {
    expect(scoreWords(0.873)).toBe("Model score 0.87 of 1 — a raw model score, not a probability; it is not calibrated.");
    expect(scoreWords(1)).not.toContain("%");
  });

  it("says a low score for its run on a propagated occurrence's cell only", () => {
    const cells = timelineCells({
      occurrences: OCCURRENCES,
      track: null,
      jobAssets: JOB,
      currentPosition: null,
      ghost: [{ occurrenceId: "o2", confidence: 0.1 }],
      low: new Set(["o6"]),
    });
    const by = new Map(cells.map((one) => [one.position, one]));
    expect(cells.filter((one) => one.low).map((one) => one.position)).toEqual([6]);
    expect(cellWords(by.get(6)!)).toContain(`score ${LOW_FOR_RUN}`);
    expect(cellWords(by.get(2)!)).not.toContain(LOW_FOR_RUN);
  });
});

describe("the timeline's help", () => {
  const entries = TIMELINE_HELP.flatMap((group) => group.entries);

  it("documents every mark and every sign once, in the words the legend and the cells use", () => {
    const marks = entries.flatMap((one) => (one.sign.kind === "mark" ? [one.sign.mark] : []));
    const signs = entries.flatMap((one) => (one.sign.kind === "sign" ? [one.sign.sign] : []));
    expect([...marks].sort()).toEqual(Object.keys(MARK_WORDS).sort());
    expect([...signs].sort()).toEqual(Object.keys(SIGN_WORDS).sort());
    expect([...MARK_ORDER].sort()).toEqual(Object.keys(MARK_WORDS).sort());
    for (const entry of entries) {
      expect(entry.words).toBe(entry.sign.kind === "mark" ? MARK_WORDS[entry.sign.mark] : SIGN_WORDS[entry.sign.sign]);
      expect(entry.meaning.length).toBeGreaterThan(0);
    }
  });

  it("never says a score as a percent", () => {
    const said = [...entries.flatMap((one) => [one.words, one.meaning]), ...SCORE_RULES].join(" ");
    expect(said).not.toContain("%");
  });
});

describe("the timeline's marks", () => {
  it("puts each occurrence's mark on its own cell — a repeated frame's two cells apart — and says it in the cell's words", () => {
    const marks = new Map([
      ["o1", "keyframe" as const],
      ["o4", "pending" as const],
      ["o6", "gap" as const],
    ]);
    const cells = timelineCells({ occurrences: OCCURRENCES, track: null, jobAssets: JOB, currentPosition: null, marks });
    const by = new Map(cells.map((one) => [one.key, one]));
    expect(by.get("o1")?.mark).toBe("keyframe");
    expect(by.get("o4")?.mark).toBe("pending");
    expect(by.get("o2")?.mark).toBeNull();
    expect(cellWords(by.get("o1")!)).toContain("reviewed keyframe");
    expect(cellWords(by.get("o4")!)).toContain("proposal pending");
    expect(cellWords(by.get("o6")!)).toContain("gap: reached, no proposal");
  });

  it("counts a frame's labels from the job's assets", () => {
    const assets = timelineAssetsOf([{ id: "a", progress: "annotated", annotation_count: 2 }, { id: "b" }], () => null);
    expect(assets.get("a")).toEqual({ index: 0, progress: "annotated", locked: null, annotations: 2 });
    expect(assets.get("b")?.annotations).toBe(0);
  });
});

describe("moving along a track", () => {
  const followed = track("t", ["o1", "o6"]);

  it("finds the next gap inside the track, passing over frames another job holds", () => {
    const step = gapStep(followed, OCCURRENCES, 1, 1, IN_JOB);
    expect(step.target?.id).toBe("o2");
    const after = gapStep(followed, OCCURRENCES, 2, 1, IN_JOB);
    expect(after.target?.id).toBe("o4");
    expect(after.skipped).toBe(1);
  });

  it("has no gap outside the track's span, and says why a move cannot be made", () => {
    expect(gapStep(followed, OCCURRENCES, 6, 1, IN_JOB).target).toBeNull();
    expect(trackMoveReason("next-gap", trackMove("next-gap", followed, OCCURRENCES, 6, IN_JOB))).toBe("No later gap in this track");
    const onlyOutside = gapStep(track("t", ["o2", "o4"]), OCCURRENCES, 2, 1, IN_JOB);
    expect(onlyOutside).toEqual({ target: null, skipped: 1 });
    expect(trackMoveReason("next-gap", trackMove("next-gap", track("t", ["o2", "o4"]), OCCURRENCES, 2, IN_JOB))).toBe(
      "Every later gap of this track is outside this job (1)",
    );
  });

  it("steps to observations by occurrence, so a repeated frame's second position is reached", () => {
    const repeated = track("t", ["o1", "o4"]);
    expect(trackMove("next-observation", repeated, OCCURRENCES, 1, IN_JOB).target).toEqual({ assetId: "a1", position: 4 });
    expect(trackMove("prev-observation", repeated, OCCURRENCES, 1, IN_JOB).target).toBeNull();
  });

  it("jumps between tracks, wrapping, and from none to the first or last", () => {
    const tracks = [track("a", []), track("b", []), track("c", [])];
    expect(adjacentTrack(tracks, null, 1)?.id).toBe("a");
    expect(adjacentTrack(tracks, null, -1)?.id).toBe("c");
    expect(adjacentTrack(tracks, "c", 1)?.id).toBe("a");
    expect(adjacentTrack(tracks, "a", -1)?.id).toBe("c");
    expect(adjacentTrack([tracks[0]!], "a", 1)).toBeNull();
    expect(adjacentTrack([], null, 1)).toBeNull();
  });
});

describe("resetting a track from a frame", () => {
  it("removes only writable frames from there on, and keeps the settled and the other job's with why", () => {
    const plan = resetPlan(track("t", ["o1", "o2", "o3", "o5", "o6"]), 2, JOB);
    expect(plan.remove.map((one) => one.occurrence_id)).toEqual(["o2", "o6"]);
    expect(plan.kept).toEqual([
      { observation: expect.objectContaining({ occurrence_id: "o3" }), reason: "outside this job" },
      { observation: expect.objectContaining({ occurrence_id: "o5" }), reason: "accepted, not writable here" },
    ]);
  });
});

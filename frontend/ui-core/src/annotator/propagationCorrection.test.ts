import { ACCEPT_REDO, ACCEPT_UNDO, defaultRegistry, resolve } from "@visionset/annotator";
import { describe, expect, it } from "vitest";

import type { KnownMembers } from "../generated/api";
import {
  EMPTY_ACCEPT_HISTORY,
  frameEdited,
  historyBegun,
  historySettled,
  invalidationOf,
  invalidationWords,
  keyRedo,
  keyUndo,
  recordedAccept,
  redoneAccept,
  refreshDoneWords,
  refreshedSession,
  refreshKeptWords,
  refreshSeeds,
  refreshSeedWords,
  refreshWithheld,
  REFRESH_HISTORY_PENDING,
  REFRESH_OVERTAKEN,
  REFRESH_PROPOSE_AGAIN,
  REFRESH_STALE,
  redoStepIn,
  sequenceJobRecords,
  sequenceJobs,
  undoGuard,
  undoneAccept,
  undoStepIn,
  watchedActive,
  type AcceptStep,
  type RefreshSeed,
  type StoredLabel,
} from "./propagationCorrection";
import { acceptHistoryBindings } from "./propagationHistory";
import {
  IDLE_PROPAGATION,
  STALE_CHANGED,
  STALE_REASON_WORDS,
  staleReason,
  staleReasonWords,
  staleSentence,
  UNKNOWN_STALE_REASON,
  type PropagationOrigin,
  type PropagationProposal,
  type ProposalStatus,
  type SequenceRun,
} from "./propagationModel";
import { frameNameIn } from "./trackTimelineModel";

const ORIGIN = {
  job_id: "job",
  source_id: "src",
  label_class: "car",
  start: 1,
  end: 5,
  seeds: [{ occurrence_id: "occ-1", annotation_id: "ann-1", position: 1 }],
} as unknown as PropagationOrigin;

const SCOPE = { jobId: "job", sourceIds: ["src"] };

function proposal(position: number, asset = `a${position}`): PropagationProposal {
  return {
    id: `p${position}`,
    occurrence_id: `occ-${position}`,
    position,
    asset_id: asset,
    content_hash: "0".repeat(64),
    seed_annotation_id: "ann-1",
    seed_occurrence_id: "occ-1",
    rank: 0,
    confidence: 0.9,
    geometry: { type: "bbox", x: 1, y: 1, width: 2, height: 2 },
    attributes: {},
  };
}

function label(id: string, asset: string, x = 1): StoredLabel {
  return {
    id,
    asset_id: asset,
    label_class: "car",
    schema_version: 1,
    geometry: { type: "bbox", x, y: 1, width: 2, height: 2 },
    attributes: {},
    provenance: "model",
    model_ref: "sam@rev",
    confidence: 0.9,
    job_id: "job",
    inference: null,
  };
}

const KNOWN: readonly KnownMembers["ProposalStaleReason"][] = [
  "seed_edited",
  "seed_deleted",
  "seed_unjudged",
  "schema_changed",
  "model_changed",
  "range_changed",
  "frame_changed",
  "frame_settled",
  "overtaken",
  "already_propagated",
];

describe("stale reasons in words", () => {
  it("says every reason the kernel names in its own words, and an unknown one safely", () => {
    const words = KNOWN.map(staleReasonWords);
    expect(new Set(words).size).toBe(KNOWN.length);
    expect(words).not.toContain(UNKNOWN_STALE_REASON);
    expect(Object.keys(STALE_REASON_WORDS).sort()).toEqual([...KNOWN].sort());
    expect(staleReasonWords("seed_edited")).toBe("a keyframe was edited since the run");
    expect(staleReasonWords("a_reason_from_a_newer_server")).toBe(UNKNOWN_STALE_REASON);
    expect(staleReasonWords("toString")).toBe(UNKNOWN_STALE_REASON);
  });

  it("joins a proposal's reasons once each, and falls back to the client's inference when the review names none", () => {
    expect(staleSentence(["seed_edited", "schema_changed", "seed_edited"])).toBe(
      "Stale: a keyframe was edited since the run; the batch now pins another schema version.",
    );
    const proposals = [proposal(2), proposal(3)];
    const statuses = new Map<string, ProposalStatus>([
      ["p2", "stale"],
      ["p3", "pending"],
    ]);
    expect(staleReason(proposals[0]!, proposals, statuses, ["frame_settled"])).toBe("Stale: this frame no longer takes a label.");
    expect(staleReason(proposals[0]!, proposals, statuses, [])).toBe(STALE_CHANGED);
    expect(staleReason(proposals[0]!, proposals, statuses)).toBe(STALE_CHANGED);
    expect(staleReason(proposals[1]!, proposals, statuses, ["seed_edited"])).toBeNull();
  });

  it("counts the invalidated suggestions with their frames and every distinct reason", () => {
    const proposals = [proposal(2), proposal(3), proposal(4), proposal(6)];
    const statuses = new Map<string, ProposalStatus>([
      ["p2", "stale"],
      ["p3", "stale"],
      ["p4", "accepted"],
      ["p6", "stale"],
    ]);
    const reasons = new Map([
      ["p2", ["seed_edited"]],
      ["p3", ["seed_edited", "brand_new"]],
      ["p6", []],
    ]);
    const invalidation = invalidationOf(proposals, statuses, reasons);
    expect(invalidation).toEqual({
      count: 3,
      positions: [2, 3, 6],
      reasons: ["a keyframe was edited since the run", UNKNOWN_STALE_REASON],
      proposeAgain: false,
    });
    expect(invalidationWords(invalidation!, String)).toBe("3 suggestions invalidated — source frames 2–3, 6.");
    expect(invalidationOf(proposals, new Map([["p2", "pending"]]), reasons)).toBeNull();
  });

  it("says only proposing again helps when the schema pin or the model moved, which a refresh cannot answer", () => {
    const proposals = [proposal(2), proposal(3)];
    const statuses = new Map<string, ProposalStatus>([
      ["p2", "stale"],
      ["p3", "stale"],
    ]);
    for (const reason of ["schema_changed", "model_changed"]) {
      expect(invalidationOf(proposals, statuses, new Map([["p2", ["seed_edited"]], ["p3", [reason]]]))?.proposeAgain).toBe(true);
    }
    expect(invalidationOf(proposals, statuses, new Map([["p2", ["seed_edited"]], ["p3", ["range_changed"]]]))?.proposeAgain).toBe(false);
    const withheld = { withheld: null, accepting: false, refreshing: false, runWorking: false, historyPending: false, proposeAgain: false, connections: "read" as const };
    expect(refreshWithheld(withheld)).toBeNull();
    expect(refreshWithheld({ ...withheld, proposeAgain: true })).toBe(REFRESH_PROPOSE_AGAIN);
    expect(refreshWithheld({ ...withheld, historyPending: true })).toBe(REFRESH_HISTORY_PENDING);
    expect(refreshWithheld({ ...withheld, connections: "reading" })).toBe("Reading the models set up here…");
    expect(refreshWithheld({ ...withheld, connections: "failed" })).toContain("could not be read");
  });
});

describe("a repropagation", () => {
  it("carries the selection, rejections and last rejection to the new ids and drops what was rerun or superseded", () => {
    const session = {
      ...IDLE_PROPAGATION,
      launch: { runId: "run-1", jobId: "job", sourceId: "src", range: { start: 1, end: 5 }, direction: "forward" as const, connectionName: "sam" },
      selected: new Set(["p2", "p3"]),
      rejected: new Set(["p4", "p5"]),
      lastRejected: new Set(["p4"]),
      pointed: "p3",
      focused: "p2",
      refresh: { runId: "run-2", fromRunId: "run-1", cancelAsked: false },
    };
    const next = refreshedSession(
      session,
      "run-2",
      { affected: ["occ-3", "occ-5"], carried: [{ old_id: "p2", new_id: "q2" }, { old_id: "p4", new_id: "q4" }], superseded: ["p3", "p5"] },
      "said",
    );
    expect(next.launch?.runId).toBe("run-2");
    expect([...next.selected]).toEqual(["q2"]);
    expect([...next.rejected]).toEqual(["q4"]);
    expect([...next.lastRejected]).toEqual(["q4"]);
    expect([next.pointed, next.focused]).toEqual([null, null]);
    expect(next.refresh).toBeNull();
    expect(next.outcome).toEqual({ tone: "done", text: "said" });
  });

  it("says by frame what it changed", () => {
    const set = { origin: ORIGIN, proposals: [proposal(2), proposal(3), proposal(4)], skipped: [], discarded: 0, frames_run: 1 };
    const changes = { affected: ["occ-3"], carried: [{ old_id: "x2", new_id: "p2" }, { old_id: "x4", new_id: "p4" }], superseded: ["x3"] };
    expect(refreshDoneWords(changes, set, (id) => Number(id.slice(4)), (at) => `frame 2 · source ${at}`)).toBe(
      "Repropagated frame 2 · source 3 — 1 new suggestion · 2 kept as they were · 1 replaced. Nothing is stored until you accept.",
    );
  });

  it("keeps the shown suggestions for a cancelled, failed or overtaken run, and says why", () => {
    const run = (extra: Partial<SequenceRun>): SequenceRun => ({
      id: "run-2",
      state: "failed",
      done: null,
      total: null,
      error_code: null,
      outcome: null,
      proposals: null,
      unanswered: 0,
      refresh: null,
      ...extra,
    });
    expect(refreshKeptWords(run({ state: "cancelled" }))).toContain("cancelled — the suggestions shown are kept");
    expect(refreshKeptWords(run({ error_code: "PROPOSAL_STALE" }))).toBe(REFRESH_STALE);
    expect(REFRESH_STALE).not.toMatch(/keyframe/i);
    expect(refreshKeptWords(run({ error_code: "INFERENCE_CONNECTION_NOT_FOUND" }))).toContain("The repropagation failed — the suggestions shown are kept.");
    expect(
      refreshKeptWords(run({ state: "succeeded", refresh: { affected: [], carried: [], superseded: [] }, proposals: { origin: ORIGIN, proposals: [], skipped: [], discarded: 0, frames_run: 0 } })),
    ).toBeNull();
    expect(REFRESH_OVERTAKEN).toContain("not shown");
  });

  it("sends the run's own keyframes whatever the form holds, plus chosen keyframes of the run's own track", () => {
    const listed = [
      { key: "k2", occurrenceId: "occ-2", annotationId: "ann-2", position: 2, labelClass: "car", unusable: "No longer on the followed track" },
      { key: "k3", occurrenceId: "occ-3", annotationId: "ann-3", position: 3, labelClass: "bus", unusable: null },
      { key: "k4", occurrenceId: "occ-4", annotationId: "ann-4", position: 4, labelClass: "car", unusable: null },
      { key: "other", occurrenceId: "occ-5", annotationId: "other-car", position: 5, labelClass: "car", unusable: null },
      { key: "k6", occurrenceId: "occ-6", annotationId: "ann-6", position: 6, labelClass: "car", unusable: null },
    ];
    const observation = (position: number, annotation: string) => ({ occurrence_id: `occ-${position}`, annotation_id: annotation });
    const runTrack = { observations: [observation(1, "ann-1"), observation(2, "ann-2"), observation(3, "ann-3"), observation(4, "ann-4"), observation(6, "ann-6")] };
    const own = { occurrenceId: "occ-1", annotationId: "ann-1", position: 1, from: "run" };
    const all = new Set(listed.map((one) => one.key));

    expect(refreshSeeds(ORIGIN, null, listed, all)).toEqual([own]);
    expect(refreshSeeds(ORIGIN, runTrack, listed, new Set())).toEqual([own]);
    expect(refreshSeeds(ORIGIN, runTrack, listed, all)).toEqual([
      own,
      { occurrenceId: "occ-4", annotationId: "ann-4", position: 4, from: "added" },
      { occurrenceId: "occ-6", annotationId: "ann-6", position: 6, from: "added" },
    ]);
    const anotherTrack = { observations: [observation(4, "ann-4"), observation(5, "other-car")] };
    expect(refreshSeeds(ORIGIN, anotherTrack, listed, all)).toEqual([own]);
    const nameOf = (seed: RefreshSeed): string => frameNameIn(seed.position, seed.position - 1);
    expect(refreshSeedWords(refreshSeeds(ORIGIN, runTrack, listed, all), nameOf)).toBe("From the run's keyframe on frame 1 · source 1 and keyframes on frame 4 · source 4, frame 6 · source 6 added from its track as they are now, plus any label accepted from it that you edited since.");
    expect(refreshSeedWords([own as never], () => "source frame 1")).toBe("From the run's keyframe on source frame 1 as they are now, plus any label accepted from it that you edited since.");
  });
});

describe("the sequence's jobs", () => {
  const job = (id: string, type: string, state: string, result: Record<string, unknown> = {}) =>
    ({ id, type, state, result, attempt: 1, cancel_requested: false, created_at: "", started_at: null, finished_at: null, error: null, error_code: null, failures: [], processed: 1, total: 4 }) as never;

  it("lists this page's runs of the source and settled runs whose answer names this job and source", () => {
    const origin = (jobId: string, sourceId: string) => ({ origin: { job_id: jobId, source_id: sourceId } });
    const rows = sequenceJobs(
      sequenceJobRecords([
        job("mine", "annotation.sequence_refresh", "running"),
        job("other-source", "annotation.sequence_proposal", "queued"),
        job("settled", "annotation.sequence_proposal", "succeeded", { sequence_proposals: { proposals: origin("job", "src") } }),
        job("settled-refresh", "annotation.sequence_refresh", "failed", { sequence_refresh: { refresh: { proposals: origin("job", "src") } } }),
        job("elsewhere", "annotation.sequence_proposal", "succeeded", { sequence_proposals: { proposals: origin("job-2", "src") } }),
        job("ingest", "ingest", "running"),
        job("garbled", "annotation.sequence_proposal", "succeeded", { sequence_proposals: "nonsense" }),
        job("other-sequence", "annotation.sequence_refresh", "succeeded", { sequence_refresh: { refresh: { proposals: origin("job", "src-2") } } }),
      ]),
      { jobId: "job", sourceId: "src", known: [{ id: "mine", sourceId: "src" }, { id: "other-source", sourceId: "src-2" }] },
    );
    expect(rows.map((one) => [one.id, one.words, one.active])).toEqual([
      ["mine", "Repropagation · running — 1 of 4 frames", true],
      ["settled", "Propagation · done", false],
      ["settled-refresh", "Repropagation · failed", false],
    ]);
  });

  it("keeps no run's result, and is worth reading again only while a run this page started is active", () => {
    const records = sequenceJobRecords([
      job("mine", "annotation.sequence_proposal", "succeeded", { sequence_proposals: { proposals: { origin: { job_id: "job", source_id: "src" }, proposals: [1, 2, 3] } } }),
      job("theirs", "annotation.sequence_proposal", "running"),
      job("ingest", "ingest", "running"),
    ]);
    expect(records.map((one) => one.id)).toEqual(["mine", "theirs"]);
    expect(JSON.stringify(records)).not.toContain("proposals");
    expect(records[0]!.origin).toEqual({ jobId: "job", sourceId: "src" });
    expect(watchedActive(records, new Set(["mine"]))).toBe(false);
    expect(watchedActive(records, new Set(["theirs"]))).toBe(true);
    expect(watchedActive(records, new Set())).toBe(false);
  });
});

describe("accept as an editor step", () => {
  const step = (key: string): Omit<AcceptStep, "covered"> => ({
    key,
    origin: ORIGIN,
    proposals: [proposal(2), proposal(3)],
    written: [label("p2", "a2"), label("p3", "a3")],
  });

  it("is the last step until a frame is edited, which also forgets an undone one", () => {
    const one = recordedAccept(EMPTY_ACCEPT_HISTORY, step("s1"));
    expect(keyUndo(one, SCOPE)?.key).toBe("s1");
    expect(recordedAccept(one, { ...step("s2"), written: [] })).toBe(one);
    const edited = frameEdited(one);
    expect(keyUndo(edited, SCOPE)).toBeNull();
    expect(edited.done).toHaveLength(1);
    expect(frameEdited(edited)).toBe(edited);
    const undone = undoneAccept(one, "s1");
    expect(keyUndo(undone, SCOPE)).toBeNull();
    expect(keyRedo(undone, SCOPE)?.key).toBe("s1");
    expect(keyRedo(frameEdited(undone), SCOPE)).toBeNull();
    const redone = redoneAccept(undone, "s1", [label("p2", "a2")]);
    expect(keyUndo(redone, SCOPE)?.written.map((one) => one.id)).toEqual(["p2"]);
    expect(redoneAccept(undone, "s1", []).done).toHaveLength(0);
    expect(keyUndo({ ...one, pending: "undo" }, SCOPE)).toBeNull();
  });

  it("acts on a step only from its own job and sequence", () => {
    const one = recordedAccept(EMPTY_ACCEPT_HISTORY, step("s1"));
    const elsewhere = { jobId: "job", sourceIds: ["src-2"] };
    expect(undoStepIn(one, SCOPE)?.key).toBe("s1");
    expect(undoStepIn(one, elsewhere)).toBeNull();
    expect(undoStepIn(one, { jobId: "job-2", sourceIds: ["src"] })).toBeNull();
    expect(keyUndo(one, elsewhere)).toBeNull();
    expect(acceptHistoryBindings(one, null, elsewhere)).toBeUndefined();
    const undone = undoneAccept(one, "s1");
    expect(redoStepIn(undone, SCOPE)?.key).toBe("s1");
    expect(redoStepIn(undone, elsewhere)).toBeNull();
    expect(keyRedo(undone, elsewhere)).toBeNull();
    expect(undoStepIn(one, { jobId: "job", sourceIds: ["src-2", "src"] })?.key).toBe("s1");
  });

  it("drops what could be redone when a new acceptance is recorded", () => {
    const undone = undoneAccept(recordedAccept(EMPTY_ACCEPT_HISTORY, step("s1")), "s1");
    expect(undone.undone).toHaveLength(1);
    const again = recordedAccept(undone, step("s2"));
    expect(again.undone).toEqual([]);
    expect(again.done.map((one) => one.key)).toEqual(["s2"]);
  });

  it("refuses an undo whole when any accepted label was edited or removed since", () => {
    const accepted = { ...step("s1"), covered: false };
    // The job holds only the picture at source 3, as its first frame.
    const jobAssets = new Map([["a3", { index: 0, locked: null, progress: null }]]);
    const intact = new Map([
      ["p2", label("p2", "a2")],
      ["p3", label("p3", "a3")],
      ["other", label("other", "a3", 99)],
    ]);
    expect(undoGuard(accepted, intact, jobAssets)).toBeNull();
    expect(undoGuard(accepted, new Map([...intact, ["p3", label("p3", "a3", 5)]]), jobAssets)).toBe(
      "The label on frame 1 · source 3 was edited since the accept — nothing was removed, so the correction stays.",
    );
    expect(undoGuard(accepted, new Map([...intact, ["p2", { ...label("p2", "a2"), attributes: { occluded: true } }]]), jobAssets)).toContain("The label on source frame 2 was edited");
    expect(undoGuard(accepted, new Map([...intact, ["p2", { ...label("p2", "a2"), label_class: "bus" }]]), jobAssets)).toContain("edited");
    const without = new Map(intact);
    without.delete("p2");
    expect(undoGuard(accepted, without, jobAssets)).toBe("The label on source frame 2 was removed since the accept — nothing was removed.");
  });

  it("binds the undo key only while the acceptance is the last step, and the redo key only while one is undone", () => {
    const schema = { classes: [], version: 1 } as never;
    const keyOf = (history: typeof EMPTY_ACCEPT_HISTORY, withheld: string | null = null, shift = false) =>
      resolve(defaultRegistry(schema, acceptHistoryBindings(history, withheld, SCOPE) ?? []), { key: "z", modifiers: { ctrl: true, meta: false, shift, alt: false } });
    const one = recordedAccept(EMPTY_ACCEPT_HISTORY, step("s1"));
    expect(keyOf(one)).toEqual({ kind: "host", name: ACCEPT_UNDO });
    expect(keyOf(frameEdited(one))).not.toEqual({ kind: "host", name: ACCEPT_UNDO });
    expect(keyOf(one, "The job is finished")).not.toEqual({ kind: "host", name: ACCEPT_UNDO });
    const undone = undoneAccept(one, "s1");
    expect(keyOf(undone, null, true)).toEqual({ kind: "host", name: ACCEPT_REDO });
    expect(keyOf(undone)).not.toEqual({ kind: "host", name: ACCEPT_UNDO });
    expect(keyOf(frameEdited(undone), null, true)).not.toEqual({ kind: "host", name: ACCEPT_REDO });
    expect(acceptHistoryBindings(EMPTY_ACCEPT_HISTORY, null, SCOPE)).toBeUndefined();
    const pending = historyBegun(one, "undo");
    expect(keyOf(pending, "The job is finished")).toEqual({ kind: "host", name: ACCEPT_UNDO });
    expect(keyOf(pending, null, true)).toEqual({ kind: "host", name: ACCEPT_REDO });
  });

  it("applies a frame edit made while an undo or redo was out once it lands, so the step in flight is never lost", () => {
    const one = recordedAccept(EMPTY_ACCEPT_HISTORY, step("s1"));
    const undoing = frameEdited(historyBegun(one, "undo"));
    expect(undoing.done).toEqual(one.done);
    const undone = undoneAccept(undoing, "s1");
    expect(undone).toEqual({ done: [], undone: [], pending: null, editedDuring: false });
    const refused = historySettled(undoing);
    expect(keyUndo(refused, SCOPE)).toBeNull();
    expect(refused.done).toHaveLength(1);
    expect(historySettled(historyBegun(one, "undo"))).toEqual(one);

    const back = undoneAccept(one, "s1");
    const redone = redoneAccept(frameEdited(historyBegun(back, "redo")), "s1", [label("p2", "a2")]);
    expect(redone.done.map((one) => one.key)).toEqual(["s1"]);
    expect(keyUndo(redone, SCOPE)).toBeNull();
    expect(redone.undone).toEqual([]);

    const two = undoneAccept(undoneAccept(recordedAccept(recordedAccept(EMPTY_ACCEPT_HISTORY, step("s1")), step("s2")), "s2"), "s1");
    expect(two.undone.map((one) => one.key)).toEqual(["s2", "s1"]);
    expect(redoneAccept(historyBegun(two, "redo"), "s1", [label("p2", "a2")]).undone.map((one) => one.key)).toEqual(["s2"]);
    expect(redoneAccept(frameEdited(historyBegun(two, "redo")), "s1", [label("p2", "a2")]).undone).toEqual([]);
  });
});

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
  REFRESH_OVERTAKEN,
  sequenceJobs,
  undoGuard,
  undoneAccept,
  type AcceptStep,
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

const ORIGIN = { job_id: "job", source_id: "src", label_class: "car", start: 1, end: 5, seeds: [] } as unknown as PropagationOrigin;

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
    });
    expect(invalidationWords(invalidation!)).toBe("3 suggestions invalidated — frames 2–3, 6.");
    expect(invalidationOf(proposals, new Map([["p2", "pending"]]), reasons)).toBeNull();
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
    expect(next.refresh).toBeNull();
    expect(next.outcome).toEqual({ tone: "done", text: "said" });
  });

  it("says by frame what it changed", () => {
    const set = { origin: ORIGIN, proposals: [proposal(2), proposal(3), proposal(4)], skipped: [], discarded: 0, frames_run: 1 };
    const changes = { affected: ["occ-3"], carried: [{ old_id: "x2", new_id: "p2" }, { old_id: "x4", new_id: "p4" }], superseded: ["x3"] };
    expect(refreshDoneWords(changes, set, (id) => Number(id.slice(4)))).toBe(
      "Repropagated frame 3 — 1 new suggestion · 2 kept as they were · 1 replaced. Nothing is stored until you accept.",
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
    expect(refreshKeptWords(run({ error_code: "PROPOSAL_STALE" }))).toContain("A keyframe changed again while the repropagation ran");
    expect(refreshKeptWords(run({ error_code: "INFERENCE_CONNECTION_NOT_FOUND" }))).toContain("The repropagation failed — the suggestions shown are kept.");
    expect(
      refreshKeptWords(run({ state: "succeeded", refresh: { affected: [], carried: [], superseded: [] }, proposals: { origin: ORIGIN, proposals: [], skipped: [], discarded: 0, frames_run: 0 } })),
    ).toBeNull();
    expect(REFRESH_OVERTAKEN).toContain("not shown");
  });

  it("sends the keyframes chosen now that are usable and of the run's class", () => {
    const listed = [
      { key: "k1", occurrenceId: "occ-1", annotationId: "ann-1", position: 1, labelClass: "car", unusable: null },
      { key: "k2", occurrenceId: "occ-2", annotationId: "ann-2", position: 2, labelClass: "car", unusable: "No longer on the followed track" },
      { key: "k3", occurrenceId: "occ-3", annotationId: "ann-3", position: 3, labelClass: "bus", unusable: null },
      { key: "k4", occurrenceId: "occ-4", annotationId: "ann-4", position: 4, labelClass: "car", unusable: null },
    ];
    expect(refreshSeeds(listed, new Set(["k1", "k2", "k3"]), ORIGIN)).toEqual([{ occurrenceId: "occ-1", annotationId: "ann-1", position: 1 }]);
  });
});

describe("the sequence's jobs", () => {
  const job = (id: string, type: string, state: string, result: Record<string, unknown> = {}) =>
    ({ id, type, state, result, attempt: 1, cancel_requested: false, created_at: "", started_at: null, finished_at: null, error: null, error_code: null, failures: [], processed: 1, total: 4 }) as never;

  it("lists this page's runs of the source and settled runs whose answer names this job and source", () => {
    const origin = (jobId: string, sourceId: string) => ({ origin: { job_id: jobId, source_id: sourceId } });
    const rows = sequenceJobs(
      [
        job("mine", "annotation.sequence_refresh", "running"),
        job("other-source", "annotation.sequence_proposal", "queued"),
        job("settled", "annotation.sequence_proposal", "succeeded", { sequence_proposals: { proposals: origin("job", "src") } }),
        job("settled-refresh", "annotation.sequence_refresh", "failed", { sequence_refresh: { refresh: { proposals: origin("job", "src") } } }),
        job("elsewhere", "annotation.sequence_proposal", "succeeded", { sequence_proposals: { proposals: origin("job-2", "src") } }),
        job("ingest", "ingest", "running"),
        job("garbled", "annotation.sequence_proposal", "succeeded", { sequence_proposals: "nonsense" }),
      ],
      { jobId: "job", sourceId: "src", known: [{ id: "mine", sourceId: "src" }, { id: "other-source", sourceId: "src-2" }] },
    );
    expect(rows.map((one) => [one.id, one.words, one.active])).toEqual([
      ["mine", "Repropagation · running — 1 of 4 frames", true],
      ["settled", "Propagation · done", false],
      ["settled-refresh", "Repropagation · failed", false],
    ]);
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
    expect(keyUndo(one)?.key).toBe("s1");
    expect(recordedAccept(one, { ...step("s2"), written: [] })).toBe(one);
    const edited = frameEdited(one);
    expect(keyUndo(edited)).toBeNull();
    expect(edited.done).toHaveLength(1);
    expect(frameEdited(edited)).toBe(edited);
    const undone = undoneAccept(one, "s1");
    expect(keyUndo(undone)).toBeNull();
    expect(keyRedo(undone)?.key).toBe("s1");
    expect(keyRedo(frameEdited(undone))).toBeNull();
    const redone = redoneAccept(undone, "s1", [label("p2", "a2")]);
    expect(keyUndo(redone)?.written.map((one) => one.id)).toEqual(["p2"]);
    expect(redoneAccept(undone, "s1", []).done).toHaveLength(0);
    expect(keyUndo({ ...one, pending: "undo" })).toBeNull();
  });

  it("refuses an undo whole when any accepted label was edited or removed since", () => {
    const accepted = { ...step("s1"), covered: false };
    const intact = new Map([
      ["p2", label("p2", "a2")],
      ["p3", label("p3", "a3")],
      ["other", label("other", "a3", 99)],
    ]);
    expect(undoGuard(accepted, intact)).toBeNull();
    expect(undoGuard(accepted, new Map([...intact, ["p3", label("p3", "a3", 5)]]))).toBe(
      "Frame 3's label was edited since the accept — nothing was removed, so the correction stays.",
    );
    expect(undoGuard(accepted, new Map([...intact, ["p2", { ...label("p2", "a2"), attributes: { occluded: true } }]]))).toContain("Frame 2's label was edited");
    expect(undoGuard(accepted, new Map([...intact, ["p2", { ...label("p2", "a2"), label_class: "bus" }]]))).toContain("edited");
    const without = new Map(intact);
    without.delete("p2");
    expect(undoGuard(accepted, without)).toBe("Frame 2's label was removed since the accept — nothing was removed.");
  });

  it("binds the undo key only while the acceptance is the last step, and the redo key only while one is undone", () => {
    const schema = { classes: [], version: 1 } as never;
    const keyOf = (history: typeof EMPTY_ACCEPT_HISTORY, withheld: string | null = null, shift = false) =>
      resolve(defaultRegistry(schema, acceptHistoryBindings(history, withheld) ?? []), { key: "z", modifiers: { ctrl: true, meta: false, shift, alt: false } });
    const one = recordedAccept(EMPTY_ACCEPT_HISTORY, step("s1"));
    expect(keyOf(one)).toEqual({ kind: "host", name: ACCEPT_UNDO });
    expect(keyOf(frameEdited(one))).not.toEqual({ kind: "host", name: ACCEPT_UNDO });
    expect(keyOf(one, "The job is finished")).not.toEqual({ kind: "host", name: ACCEPT_UNDO });
    const undone = undoneAccept(one, "s1");
    expect(keyOf(undone, null, true)).toEqual({ kind: "host", name: ACCEPT_REDO });
    expect(keyOf(undone)).not.toEqual({ kind: "host", name: ACCEPT_UNDO });
    expect(keyOf(frameEdited(undone), null, true)).not.toEqual({ kind: "host", name: ACCEPT_REDO });
    expect(acceptHistoryBindings(EMPTY_ACCEPT_HISTORY, null)).toBeUndefined();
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
    expect(keyUndo(refused)).toBeNull();
    expect(refused.done).toHaveLength(1);
    expect(historySettled(historyBegun(one, "undo"))).toEqual(one);

    const back = undoneAccept(one, "s1");
    const redone = redoneAccept(frameEdited(historyBegun(back, "redo")), "s1", [label("p2", "a2")]);
    expect(redone.done.map((one) => one.key)).toEqual(["s1"]);
    expect(keyUndo(redone)).toBeNull();
    expect(redone.undone).toEqual([]);
  });
});

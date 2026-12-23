import { describe, expect, it } from "vitest";

import type { Connection } from "../data/inferenceQueries";
import { ApiError } from "../data/errors";
import type { FrameOccurrence } from "./trackQueries";
import {
  DEFAULT_TRACK_RUN_FORM,
  IDLE_TRACK_RUN,
  MASK_PROPAGATION_UNAVAILABLE,
  acceptanceWords,
  acceptedSome,
  checkParameters,
  checkRange,
  discarded,
  proposalWords,
  launched,
  rangeFrom,
  refusalInvalidates,
  rejectedOne,
  runStanding,
  shownProposals,
  runInFlight,
  staleReason,
  stopWords,
  toggled,
  trackRunRefusal,
  trackingModels,
  trackingPrompts,
  type TrackProposalSet,
  type TrackRunLaunch,
} from "./trackRunModel";
import { frameNameIn } from "./trackTimelineModel";

const nameAt = (position: number): string => frameNameIn(position, 2);

function occurrences(count: number, from = 0): FrameOccurrence[] {
  return Array.from({ length: count }, (_, index) => ({
    id: `o${from + index}`,
    source_id: "s",
    position: from + index,
    timestamp: null,
    asset_id: `a${from + index}`,
  }));
}

describe("the range", () => {
  const held = occurrences(400);

  it("accepts held positions in order, at most 300 occurrences, and counts them", () => {
    expect(checkRange(held, "0", "299")).toEqual({ ok: true, range: { start: 0, end: 299 }, count: 300 });
    expect(checkRange(held, "5", "5")).toEqual({ ok: true, range: { start: 5, end: 5 }, count: 1 });
  });

  it("names a proposal's span in source positions, saying so", () => {
    const at = (position: number) => ({ occurrence_id: `occ-${position}`, position, asset_id: "a", confidence: 0.9, geometry: { type: "bbox", x: 0, y: 0, width: 1, height: 1 } });
    expect(proposalWords({ id: "p", label_class: "car", frames: [at(41), at(48)] } as Parameters<typeof proposalWords>[0], nameAt)).toBe("car · 2 frames · source frames 41–48");
    expect(proposalWords({ id: "p", label_class: "car", frames: [at(41)] } as Parameters<typeof proposalWords>[0], nameAt)).toBe("car · 1 frame · frame 3 · source 41");
  });

  it("refuses a range over 300 occurrences, one out of order, and a position the source does not hold", () => {
    const long = checkRange(held, "0", "300");
    expect(long.ok).toBe(false);
    expect(!long.ok && long.reason).toMatch(/^Source frames 0–300 hold 301 frames.*at most 300/);
    expect(checkRange(held, "9", "3")).toEqual({ ok: false, reason: "The range ends before it starts." });
    expect(checkRange(held, "0", "450")).toEqual({ ok: false, reason: "Source frame 450 is not a position of this sequence." });
    expect(checkRange(held, "", "3").ok).toBe(false);
    expect(checkRange(held, "1.5", "3").ok).toBe(false);
  });

  it("counts occurrences, not positions: a sparse source reaches further", () => {
    const sparse = occurrences(300).map((one) => ({ ...one, position: one.position * 2 }));
    expect(checkRange(sparse, "0", "598")).toEqual({ ok: true, range: { start: 0, end: 598 }, count: 300 });
  });

  it("re-runs from a keyframe to the earlier end when it fits, else as far as one run reaches", () => {
    expect(rangeFrom(held, 10, 50)).toEqual({ start: 10, end: 50 });
    expect(rangeFrom(held, 10, null)).toEqual({ start: 10, end: 309 });
    expect(rangeFrom(held, 10, 5)).toEqual({ start: 10, end: 309 });
    expect(rangeFrom(held, 390, null)).toEqual({ start: 390, end: 399 });
  });
});

describe("the link settings", () => {
  it("passes the defaults and sends them as the kernel's association", () => {
    expect(checkParameters(DEFAULT_TRACK_RUN_FORM)).toEqual({
      ok: true,
      association: { iou_threshold: 0.5, max_gap: 2, minimum_track_length: 1 },
      minimumConfidence: null,
    });
  });

  it("holds every field to the backend's bounds", () => {
    const bad = checkParameters({ ...DEFAULT_TRACK_RUN_FORM, iou: "0", maxGap: "31", minLength: "0", minConfidence: "1.2" });
    expect(bad.ok).toBe(false);
    expect(!bad.ok && Object.keys(bad.errors).sort()).toEqual(["iou", "maxGap", "minConfidence", "minLength"]);
    expect(checkParameters({ ...DEFAULT_TRACK_RUN_FORM, iou: "1", maxGap: "30", minLength: "300", minConfidence: "0" }).ok).toBe(true);
    expect(checkParameters({ ...DEFAULT_TRACK_RUN_FORM, minLength: "301" }).ok).toBe(false);
  });
});

function connection(id: string, offers: { task: string; prompt: string; produces: string[] }[], setup = "ready"): Connection {
  return {
    id,
    name: id,
    model_id: `org/${id}`,
    model_revision: "main",
    setup_state: setup,
    weights_cache: null,
    allowed_actions: [],
    offers: offers.map((one) => ({ ...one, modality: "image" })),
  } as unknown as Connection;
}

describe("which detectors can track", () => {
  const words = connection("words", [{ task: "detect", prompt: "text_detect", produces: ["bbox"] }]);
  const both = connection("both", [
    { task: "detect", prompt: "class_list", produces: ["bbox"] },
    { task: "detect", prompt: "text_detect", produces: ["bbox"] },
  ]);
  const segmenter = connection("segmenter", [{ task: "segment", prompt: "text_detect", produces: ["polygon"] }]);
  const clicker = connection("clicker", [{ task: "detect", prompt: "point_suggest", produces: ["bbox"] }]);
  const pending = connection("pending", [], "not_set_up");

  it("lists set-up detectors answering in boxes from the schema, and names one not set up", () => {
    const models = trackingModels([words, both, segmenter, clicker, pending], []);
    expect(models.candidates.map((one) => one.id)).toEqual(["words", "both"]);
    expect(models.unavailable.map((one) => one.connection.id)).toEqual(["pending"]);
  });

  it("offers the prompt kinds the detector answers, words first", () => {
    expect(trackingPrompts(both)).toEqual(["text_detect", "class_list"]);
    expect(trackingPrompts(words)).toEqual(["text_detect"]);
  });
});

const LAUNCH: TrackRunLaunch = {
  runId: "run-1",
  jobId: "job",
  sourceId: "s",
  range: { start: 0, end: 9 },
  connectionId: "c",
  connectionName: "detector",
  modelRevision: "r1",
  schemaVersion: 2,
};
const NOW = { jobId: "job", sourceId: "s", schemaVersion: 2, range: { start: 0, end: 9 }, connection: { modelRevision: "r1" } };

describe("when proposals go stale", () => {
  it("stands while nothing moved, and while the connections are unread", () => {
    expect(staleReason(LAUNCH, null, NOW)).toBeNull();
    expect(staleReason(LAUNCH, null, { ...NOW, connection: undefined })).toBeNull();
    expect(staleReason(LAUNCH, null, { ...NOW, range: null })).toBeNull();
  });

  it("stands while another sequence is on screen, whatever range its form names", () => {
    expect(staleReason(LAUNCH, null, { ...NOW, sourceId: "t" })).toBeNull();
    expect(staleReason(LAUNCH, null, { ...NOW, sourceId: "t", range: { start: 1, end: 9 } })).toBeNull();
    expect(staleReason(LAUNCH, null, { ...NOW, sourceId: "t", connection: { modelRevision: "r2" } })).toMatch(/revision r2/);
  });

  it("says which of the job, schema, detector or range moved", () => {
    expect(staleReason(LAUNCH, null, { ...NOW, jobId: "other" })).toMatch(/another job/);
    expect(staleReason(LAUNCH, null, { ...NOW, schemaVersion: 3 })).toMatch(/version 2 to 3/);
    expect(staleReason(LAUNCH, null, { ...NOW, connection: { modelRevision: "r2" } })).toMatch(/revision r2/);
    expect(staleReason(LAUNCH, null, { ...NOW, connection: null })).toMatch(/no longer set up/);
    expect(staleReason(LAUNCH, null, { ...NOW, range: { start: 1, end: 9 } })).toMatch(/source frames 0–9/);
  });

  it("counts a run in flight until it is read as finished", () => {
    expect(runInFlight(null, undefined, null)).toBe(false);
    expect(runInFlight(LAUNCH, undefined, null)).toBe(true);
    expect(runInFlight(LAUNCH, undefined, new Error("unread"))).toBe(false);
    expect(runInFlight(LAUNCH, { state: "queued" }, null)).toBe(true);
    expect(runInFlight(LAUNCH, { state: "running" }, null)).toBe(true);
    expect(runInFlight(LAUNCH, { state: "succeeded" }, null)).toBe(false);
    expect(runInFlight(LAUNCH, { state: "cancelled" }, null)).toBe(false);
  });

  it("judges against the run's own origin once read", () => {
    const origin = { job_id: "job", source_id: "s", start: 0, end: 9, model_revision: "r9", schema_version: 2 } as TrackProposalSet["origin"];
    expect(staleReason(LAUNCH, origin, NOW)).toMatch(/revision r1/);
  });

  it("drops the shown proposals on a stale or mismatched acceptance, and only then", () => {
    expect(refusalInvalidates(new ApiError({ code: "PROPOSAL_STALE", message: "moved" }, { status: 409 }))).toBe(true);
    expect(refusalInvalidates(new ApiError({ code: "PROPOSAL_MISMATCH", message: "edited" }, { status: 422 }))).toBe(true);
    expect(refusalInvalidates(new ApiError({ code: "ASSET_NOT_WRITABLE", message: "settled" }, { status: 409 }))).toBe(false);
    expect(trackRunRefusal(new ApiError({ code: "TRACKING_MODE_UNSUPPORTED", message: "no" }, { status: 422 }))).toBe(MASK_PROPAGATION_UNAVAILABLE);
  });
});

const SET = {
  frames_run: 10,
  stopped_at: 7,
  stopped_progress: "annotated",
  detections_discarded: 0,
  detections_out_of_bounds: 0,
  detections_unlinked: 1,
  origin: { start: 0, end: 9 },
  tracks: [
    { id: "p1", label_class: "car", frames: [] },
    { id: "p2", label_class: "car", frames: [] },
    { id: "p3", label_class: "person", frames: [] },
  ],
} as unknown as TrackProposalSet;

describe("the review session", () => {
  it("rejects without touching anything else, and a rejected one is no longer shown or selected", () => {
    let session = launched(IDLE_TRACK_RUN, LAUNCH);
    session = toggled(toggled(session, "p1"), "p2");
    session = rejectedOne({ ...session, preview: "p1" }, "p1");
    expect(shownProposals(SET, session).map((one) => one.id)).toEqual(["p2", "p3"]);
    expect([...session.selected]).toEqual(["p2"]);
    expect(session.preview).toBeNull();
    expect(session.launch).toBe(LAUNCH);
  });

  it("takes accepted ones out of the list with what was stored", () => {
    const session = acceptedSome(toggled(launched(IDLE_TRACK_RUN, LAUNCH), "p2"), ["p2"], {
      tone: "done",
      text: acceptanceWords({ tracks: [{}], annotations_written: 4, already_accepted: 0 }),
    });
    expect(shownProposals(SET, session).map((one) => one.id)).toEqual(["p1", "p3"]);
    expect(session.outcome?.text).toBe("Stored 1 track and 4 boxes.");
    expect(acceptanceWords({ tracks: [], annotations_written: 0, already_accepted: 2 })).toBe("Nothing new was stored · 2 already accepted.");
  });

  it("discarding forgets the run and keeps the form", () => {
    const form = { ...DEFAULT_TRACK_RUN_FORM, start: "3" };
    const session = discarded({ ...launched(IDLE_TRACK_RUN, LAUNCH), form });
    expect(session.launch).toBeNull();
    expect(session.form).toBe(form);
  });
});

describe("words for a run", () => {
  const job = { processed: 3, total: 10, cancel_requested: false, error: null, error_code: null };

  it("says where the run stands, including a cancel asked for and a cancelled run", () => {
    expect(runStanding({ ...job, state: "running" }).text).toBe("Tracking — 3 of 10 frames asked…");
    expect(runStanding({ ...job, state: "running", cancel_requested: true }).text).toMatch(/^Stopping/);
    expect(runStanding({ ...job, state: "cancelled" })).toEqual({ tone: "cancelled", text: "Cancelled — nothing was proposed and nothing was written." });
    expect(runStanding({ ...job, state: "succeeded" }).tone).toBe("done");
  });

  it("says a failed run's reason, from the vocabulary where it has one", () => {
    const failed = runStanding({ ...job, state: "failed", error: "out of memory", error_code: "TRACKING_MODE_UNSUPPORTED" });
    expect(failed.tone).toBe("error");
    expect(failed.text).toContain(MASK_PROPAGATION_UNAVAILABLE);
    expect(runStanding({ ...job, state: "failed", error: "the model crashed", error_code: null }).text).toContain("the model crashed");
  });

  it("explains a stop at a reviewed boundary, and says nothing when the run covered its range", () => {
    expect(stopWords(SET, nameAt)).toMatch(/^Stopped at frame 3 · source 7 of source frames 0–9: it is annotated\..*never proposes over work somebody did/);
    expect(stopWords({ ...SET, stopped_progress: "pre_labeled" }, nameAt)).toMatch(/a model's labels nobody has judged/);
    expect(stopWords({ ...SET, stopped_at: null }, nameAt)).toBeNull();
  });
});

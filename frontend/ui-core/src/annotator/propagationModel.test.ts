import { describe, expect, it } from "vitest";

import type { Connection } from "../data/inferenceQueries";
import {
  DEFAULT_PROPAGATION_FORM,
  NO_LONGER_OFFERED,
  NOT_LOADED,
  checkPropagation,
  checkWords,
  IDLE_PROPAGATION,
  acceptWithheld,
  acceptancePreview,
  previewSummary,
  defaultSeed,
  fitRange,
  resolvedForm,
  toggledPanel,
  toggledSeed,
  withDefaultSeed,
  frameRange,
  invertedSelection,
  pendingFromKeyframe,
  pendingInFrames,
  pendingPerPicture,
  positionsWords,
  previewLines,
  propagationPreviews,
  propagationAcceptanceWords,
  rejectedSelection,
  selectedToo,
  undoneRejection,
  opensSequence,
  propagationModels,
  propagationStanding,
  reachEach,
  reachOf,
  seedCandidates,
  seedList,
  seedKey,
  selectionProblem,
  sequenceMarks,
  STALE_BESIDE_ACCEPTED,
  STALE_CHANGED,
  staleReason,
  statusesOf,
  type PropagationForm,
  lowForRun,
  lowOccurrences,
  type PropagationProposal,
  type PropagationProposalSet,
  type SeedCandidate,
  type SequenceRun,
} from "./propagationModel";
import type { FrameOccurrence, Track } from "./trackQueries";
import { frameNamer, type TimelineAsset } from "./trackTimelineModel";

const SOURCE = "source-a";

/** Positions 0..7; `a1` repeats at 1 and 5; `x` is another job's. */
const OCCURRENCES: FrameOccurrence[] = [0, 1, 2, 3, 4, 5, 6, 7].map((position) => ({
  id: `o${position}`,
  source_id: SOURCE,
  position,
  timestamp: null,
  asset_id: position === 5 ? "a1" : position === 6 ? "x" : `a${position}`,
}));

function asset(index: number, progress: string, annotations = 1): TimelineAsset {
  return { index, locked: null, progress, annotations };
}

const JOB_ASSETS = new Map<string, TimelineAsset>([
  ["a0", asset(0, "unannotated", 0)],
  ["a1", asset(1, "annotated")],
  ["a2", asset(2, "unannotated", 0)],
  ["a3", asset(3, "accepted")],
  ["a4", asset(4, "pre_labeled")],
  ["a7", asset(5, "annotated", 0)],
]);

const nameAt = frameNamer(OCCURRENCES, JOB_ASSETS);

function observation(position: number) {
  const at = OCCURRENCES[position]!;
  return { occurrence_id: at.id, position, asset_id: at.asset_id, annotation_id: `ann-${position}`, timestamp: null };
}

const TRACK: Track = {
  id: "t1",
  source_id: SOURCE,
  label_class: "car",
  external_id: null,
  geometry_kind: "bbox",
  observations: [observation(3), observation(1), observation(4), observation(6)],
};

const SEEDS = seedCandidates(TRACK, null, JOB_ASSETS);

const chosen = (...seeds: SeedCandidate[]): ReadonlyMap<string, SeedCandidate> => new Map(seeds.map((one) => [one.key, one]));

function form(patch: Partial<PropagationForm>): PropagationForm {
  return { ...DEFAULT_PROPAGATION_FORM, ...patch };
}

const at = (position: number) => ({ occurrenceId: `o${position}`, assetId: OCCURRENCES[position]!.asset_id, position });

describe("seed candidates", () => {
  it("lists every observation of the followed track in position order, saying why an unjudged or foreign one cannot seed", () => {
    expect(SEEDS.map((one) => [one.position, one.unusable])).toEqual([
      [1, null],
      [3, null],
      [4, "A model's labels here have not been judged — confirm or edit them first."],
      [6, "Another job holds this frame."],
    ]);
  });

  it("lists the selected object once, and refuses a geometry no session takes", () => {
    const selected = { occurrence: OCCURRENCES[1]!, annotationId: "ann-1", labelClass: "car", geometry: "polygon" };
    const seeds = seedCandidates(TRACK, selected, JOB_ASSETS);
    expect(seeds[0]).toMatchObject({ from: "selection", unusable: "Only a box or a mask can seed propagation." });
    expect(seeds.filter((one) => one.key === seedKey("o1", "ann-1"))).toHaveLength(1);
  });

  it("keeps position order whatever is selected or chosen", () => {
    const selected = { occurrence: OCCURRENCES[5]!, annotationId: "sel", labelClass: "car", geometry: "bbox" };
    const seeds = seedCandidates(TRACK, selected, JOB_ASSETS);
    expect(seeds.map((one) => one.position)).toEqual([1, 3, 4, 5, 6]);
    const stepped = { ...DEFAULT_PROPAGATION_FORM, seeds: chosen(seeds[3]!) };
    expect(seedList(SEEDS, stepped, JOB_ASSETS).map((one) => one.position)).toEqual([1, 3, 4, 5, 6]);
  });

  it("offers nothing for an unsaved selection", () => {
    const selected = { occurrence: OCCURRENCES[2]!, annotationId: null, labelClass: "car", geometry: "bbox" };
    expect(seedCandidates(null, selected, JOB_ASSETS)).toEqual([]);
  });
});

describe("the reach of the seeds", () => {
  const range = { start: 0, end: 7 };

  it("walks forward and backward from a seed, never onto it", () => {
    expect(reachOf(OCCURRENCES, [at(3)], range, "forward").map((one) => one.position)).toEqual([4, 5, 6, 7]);
    expect(reachOf(OCCURRENCES, [at(3)], range, "backward").map((one) => one.position)).toEqual([0, 1, 2]);
    expect(reachOf(OCCURRENCES, [at(3)], { start: 2, end: 4 }, "bidirectional").map((one) => one.position)).toEqual([2, 4]);
  });

  it("stops before another seed and before any occurrence of a seed's picture", () => {
    expect(reachOf(OCCURRENCES, [at(0), at(3)], range, "forward").map((one) => one.position)).toEqual([1, 2, 4, 5, 6, 7]);
    expect(reachOf(OCCURRENCES, [at(1)], range, "forward").map((one) => one.position)).toEqual([2, 3, 4]);
  });
});

describe("fitting a range", () => {
  const long: FrameOccurrence[] = Array.from({ length: 400 }, (_, position) => ({
    id: `l${position}`,
    source_id: SOURCE,
    position,
    timestamp: null,
    asset_id: `l${position}`,
  }));

  it("covers at most 300 frames, on the side the direction names", () => {
    expect(fitRange(long, [100], "forward")).toEqual({ start: 100, end: 399 });
    expect(fitRange(long, [350], "backward")).toEqual({ start: 51, end: 350 });
    expect(fitRange(long, [200], "bidirectional")).toEqual({ start: 51, end: 350 });
    expect(fitRange(long, [10], "bidirectional")).toEqual({ start: 0, end: 299 });
  });

  it("gives nothing when the seeds alone span more than one run", () => {
    expect(fitRange(long, [0, 350], "forward")).toBeNull();
    expect(fitRange(long, [], "forward")).toBeNull();
  });
});

describe("the defaults of the form", () => {
  const FREE = new Map<string, TimelineAsset>(OCCURRENCES.map((one, index) => [one.asset_id, asset(index, "annotated")]));
  const seedsAt = (...positions: number[]) => seedCandidates({ ...TRACK, observations: positions.map(observation) }, null, FREE);
  const opened = { ...IDLE_PROPAGATION, open: true };
  const filled = (session: typeof opened, candidates: readonly SeedCandidate[], position: number | null, assets = FREE) =>
    withDefaultSeed(session, OCCURRENCES, candidates, assets, position);
  const positions = (session: typeof opened): number[] => [...session.form.seeds.values()].map((one) => one.position);
  const resolved = (patch: Partial<PropagationForm>, candidates: readonly SeedCandidate[]) => {
    const { direction, start, end } = resolvedForm(form(patch), OCCURRENCES, candidates);
    return [direction, start, end];
  };

  it("starts from the open frame when it is a usable keyframe, else from the only usable one, else from none", () => {
    expect(defaultSeed(SEEDS, 3)?.position).toBe(3);
    expect(defaultSeed(SEEDS, 4)).toBeNull();
    expect(defaultSeed(SEEDS.filter((one) => one.position !== 3), 4)?.position).toBe(1);
    const selected = { occurrence: OCCURRENCES[3]!, annotationId: "other", labelClass: "bus", geometry: "bbox" };
    expect(defaultSeed(seedCandidates(TRACK, selected, JOB_ASSETS), 3)?.annotationId).toBe("other");
  });

  it("fills in once the frames are read, keeps the default while stepping, and lets go of one no longer offered", () => {
    expect(filled(opened, [], 3)).toBe(opened);
    expect(filled(IDLE_PROPAGATION, seedsAt(3), 3)).toBe(IDLE_PROPAGATION);
    const late = filled(opened, seedsAt(1, 3), 3);
    expect(positions(late)).toEqual([3]);
    expect(filled(late, seedsAt(1, 3), 1)).toBe(late);
    expect(positions(filled(late, seedsAt(0), 1))).toEqual([0]);
    expect(positions(filled(late, [], 1))).toEqual([]);
  });

  it("follows another object selected on the same frame, and never a sequence's keyframe onto another sequence", () => {
    const pick = (annotationId: string) => seedCandidates(null, { occurrence: OCCURRENCES[2]!, annotationId, labelClass: "car", geometry: "bbox" }, FREE);
    const first = filled(opened, pick("one"), 2);
    expect(filled(first, [], 2)).toBe(first);
    expect([...filled(first, pick("two"), 2).form.seeds.values()].map((one) => one.annotationId)).toEqual(["two"]);
    expect(positions(withDefaultSeed(first, [], [], FREE, null))).toEqual([]);
  });

  it("never replaces a keyframe a person ticked or unticked, and picks the default afresh on opening again", () => {
    const candidates = seedsAt(1, 3);
    const late = filled(opened, candidates, 3);
    const none = toggledSeed(late, candidates[1]!);
    expect(filled(none, candidates, 3)).toBe(none);
    const again = (session: typeof opened, keep = false) => filled(toggledPanel(toggledPanel(session, keep), keep), candidates, 1);
    expect(positions(again(none))).toEqual([]);
    expect(positions(again(late))).toEqual([1]);
    expect(positions(again(late, true))).toEqual([3]);
  });

  it("covers forward up to the object's next keyframe or the end, and follows the keyframes and the direction", () => {
    const seeds = seedsAt(0, 3, 6);
    expect(resolved({}, seeds)).toEqual(["forward", "", ""]);
    expect(resolved({ seeds: chosen(seeds[1]!) }, seeds)).toEqual(["forward", "3", "5"]);
    expect(resolved({ seeds: chosen(seeds[1]!), direction: "backward" }, seeds)).toEqual(["backward", "1", "3"]);
    expect(resolved({ seeds: chosen(seeds[1]!), direction: "bidirectional" }, seeds)).toEqual(["bidirectional", "1", "5"]);
    expect(resolved({ seeds: chosen(seeds[1]!, seeds[2]!) }, seeds)).toEqual(["forward", "3", "7"]);
    expect(resolved({ seeds: chosen(seeds[1]!), start: "2", end: "4", touched: true }, seeds)).toEqual(["forward", "2", "4"]);
  });

  it("stops before a keyframe on a frame it never loaded, without offering it as the default", () => {
    const read = new Map([...FREE].filter(([id]) => id !== "a4"));
    const track = { ...TRACK, observations: [observation(2), observation(4)] };
    const partial = seedCandidates(track, null, read, false);
    expect(partial.map((one) => one.unusable)).toEqual([null, NOT_LOADED]);
    expect(defaultSeed(partial, 4)?.position).toBe(2);
    expect(resolved({ seeds: chosen(partial[0]!) }, partial)).toEqual(["forward", "2", "3"]);
    const whole = seedCandidates(track, null, read);
    expect(whole[1]!.unusable).toBe("Another job holds this frame.");
    expect(resolved({ seeds: chosen(whole[0]!) }, whole)).toEqual(["forward", "2", "7"]);
  });

  it("goes backward by default from the last frame of the sequence, and says why forward cannot run there", () => {
    const seeds = seedsAt(7);
    expect(resolved({ seeds: chosen(seeds[0]!) }, seeds)).toEqual(["backward", "0", "7"]);
    const forward = resolvedForm(form({ seeds: chosen(seeds[0]!), direction: "forward" }), OCCURRENCES, seeds);
    expect(checkPropagation(OCCURRENCES, forward, seeds, FREE)).toEqual({
      ok: false,
      reason: "No frame comes after frame 8 · source 7, the last of the sequence — change direction.",
    });
  });
});

describe("checking a run", () => {
  const ok = form({ seeds: chosen(SEEDS[0]!), direction: "forward", start: "0", end: "7" });

  it("says the first thing to fix, in order", () => {
    const reasons = [
      form({}),
      form({ seeds: chosen(SEEDS[2]!) }),
      { ...ok, direction: null },
      { ...ok, start: "" },
      { ...ok, start: "5", end: "4" },
      { ...ok, end: "9" },
      { ...ok, start: "2" },
      { ...ok, end: "1", start: "0", direction: "forward" as const },
    ].map((one) => {
      const check = checkPropagation(OCCURRENCES, one, SEEDS, JOB_ASSETS);
      return check.ok ? "ok" : check.reason;
    });
    expect(reasons).toEqual([
      "Choose a reviewed keyframe to start from.",
      "Frame 5 · source 4: A model's labels here have not been judged — confirm or edit them first.",
      "Choose a direction.",
      "Choose a first and a last source frame — positions of this sequence.",
      "The range ends before it starts.",
      "Source frame 9 is not a position of this sequence.",
      "The keyframe on frame 2 · source 1 is outside source frames 2–7.",
      "No frame of source frames 0–1 lies after the keyframes before another keyframe — widen the range or change direction.",
    ]);
  });

  it("refuses keyframes of two classes", () => {
    const selected = { occurrence: OCCURRENCES[3]!, annotationId: "other", labelClass: "bus", geometry: "bbox" };
    const seeds = seedCandidates(TRACK, selected, JOB_ASSETS);
    const bus = seeds.find((one) => one.labelClass === "bus")!;
    const check = checkPropagation(OCCURRENCES, { ...ok, seeds: chosen(seeds[0]!, bus) }, seeds, JOB_ASSETS);
    expect(check).toEqual({ ok: false, reason: "The keyframes chosen are of different classes — one run carries one object." });
  });

  it("counts the frames it would propagate into and those the server will skip", () => {
    const check = checkPropagation(OCCURRENCES, ok, SEEDS, JOB_ASSETS);
    expect(check).toMatchObject({ ok: true, range: { start: 0, end: 7 }, count: 8, targets: 1, proposals: 1, skipped: 2 });
    if (check.ok) expect(checkWords(check)).toBe("8 frames in range · 1 frame to propagate into · 2 frames skipped: submitted, accepted, unjudged or another job's.");
  });

  it("refuses a range no frame of which takes a proposal, naming each state that blocks it", () => {
    const seeds = [SEEDS[0]!];
    const reasonWith = (states: readonly (string | null)[]): string => {
      const assets = new Map<string, TimelineAsset>([["a1", asset(1, "annotated")]]);
      states.forEach((progress, index) => {
        if (progress !== null) assets.set(`a${index + 2}`, asset(index + 2, progress));
      });
      const check = checkPropagation(OCCURRENCES, { ...ok, seeds: chosen(...seeds), end: "4" }, seeds, assets);
      return check.ok ? "ok" : check.reason;
    };
    expect(reasonWith(["pre_labeled", "pre_labeled", "pre_labeled"])).toBe(
      "No frame reached can take a proposal: 3 frames still have unreviewed model labels. Confirm or clear those labels first.",
    );
    expect(reasonWith(["accepted", "accepted", "accepted"])).toBe("No frame reached can take a proposal: 3 frames are accepted. Choose another range or direction.");
    expect(reasonWith([null, "review_pending", "skipped"])).toBe(
      "No frame reached can take a proposal: 1 frame is in review, 1 is marked skipped and 1 is outside this job. Choose another range or direction.",
    );
    expect(reasonWith(["accepted", "pre_labeled", "accepted"])).toBe(
      "No frame reached can take a proposal: 1 frame still has unreviewed model labels and 2 are accepted. Confirm or clear those labels first.",
    );
    expect(reasonWith(["accepted", "unannotated", "pre_labeled"])).toBe("ok");
  });

  it("refuses only when every frame reached is known, and never says why an unloaded one would be skipped", () => {
    const run = { ...ok, end: "4" };
    const checked = (known: readonly (readonly [string, string])[], complete: boolean) => {
      const assets = new Map([["a1", asset(1, "annotated")], ...known.map(([id, progress], index) => [id, asset(index + 2, progress)] as const)]);
      const check = checkPropagation(OCCURRENCES, run, [SEEDS[0]!], assets, complete);
      return check.ok ? checkWords(check) : check.reason;
    };
    const blocked = [["a2", "accepted"], ["a3", "pre_labeled"]] as const;
    expect(checked(blocked, false)).toBe(
      "5 frames in range · 2 frames skipped: submitted, accepted, unjudged or another job's · 1 frame not loaded here, for the server to check.",
    );
    expect(checked([["a2", "unannotated"]], false)).toBe("5 frames in range · 1 frame to propagate into · 2 frames not loaded here, for the server to check.");
    expect(checked(blocked, true)).toBe(
      "No frame reached can take a proposal: 1 frame still has unreviewed model labels, 1 is accepted and 1 is outside this job. Confirm or clear those labels first.",
    );
    expect(checked([...blocked, ["a4", "skipped"]], false)).toContain("No frame reached can take a proposal");
  });

  it("says a frame between two keyframes walked both ways gets one proposal from each, so the counts agree with the run", () => {
    const open = new Map<string, TimelineAsset>(OCCURRENCES.map((one, index) => [one.asset_id, asset(index, "unannotated", 0)]));
    const seeds = [
      { key: "s0", occurrenceId: "o0", annotationId: "x0", position: 0, assetId: "a0", labelClass: "car", geometry: "bbox", from: "track", unusable: null },
      { key: "s3", occurrenceId: "o3", annotationId: "x3", position: 3, assetId: "a3", labelClass: "car", geometry: "bbox", from: "track", unusable: null },
    ] satisfies SeedCandidate[];
    expect([...reachEach(OCCURRENCES, seeds, { start: 0, end: 4 }, "bidirectional").values()].map((one) => [one.occurrence.position, one.seeds])).toEqual([
      [1, 2],
      [2, 2],
      [4, 1],
    ]);
    const check = checkPropagation(OCCURRENCES, form({ seeds: chosen(...seeds), direction: "bidirectional", start: "0", end: "4" }), seeds, open);
    expect(check).toMatchObject({ ok: true, targets: 3, proposals: 5 });
    if (check.ok) expect(checkWords(check)).toBe("5 frames in range · 3 frames to propagate into. Up to 5 proposals: a frame between two keyframes gets one from each.");
  });

  it("keeps a chosen selection after stepping away from its frame, and blocks on a chosen track keyframe no longer offered", () => {
    const selected = seedCandidates(null, { occurrence: OCCURRENCES[3]!, annotationId: "sel", labelClass: "car", geometry: "bbox" }, JOB_ASSETS)[0]!;
    const stepped = form({ seeds: chosen(selected), direction: "backward", start: "0", end: "3" });
    expect(seedList([], stepped, JOB_ASSETS).map((one) => [one.key, one.unusable])).toEqual([[selected.key, null]]);
    expect(checkPropagation(OCCURRENCES, stepped, [], JOB_ASSETS)).toMatchObject({ ok: true, seeds: [selected] });
    const gone = form({ seeds: chosen(SEEDS[1]!), direction: "forward", start: "0", end: "7" });
    expect(checkPropagation(OCCURRENCES, gone, [], JOB_ASSETS)).toEqual({ ok: false, reason: `Frame 4 · source 3: ${NO_LONGER_OFFERED}` });
  });
});

function connection(id: string, modelId: string, ready = true): Connection {
  return { id, name: id, model_id: modelId, setup_state: ready ? "ready" : "not_set_up", weights_cache: null } as unknown as Connection;
}

describe("the models offered", () => {
  it("puts SAM 2.1 first, keeps the rest offered, and lists a SAM 2.1 not set up as unavailable", () => {
    const models = propagationModels([
      connection("det", "org/detector"),
      connection("sam", "facebook/sam2.1-hiera-tiny"),
      connection("sam-off", "facebook/sam2.1-hiera-large", false),
    ]);
    expect(models.candidates.map((one) => one.id)).toEqual(["sam", "det"]);
    expect(models.unavailable.map((one) => one.id)).toEqual(["sam-off"]);
  });

  it("knows the built-in stand-in opens a session at one revision, and never puts it ahead of SAM 2.1", () => {
    const standIn = { ...connection("stand-in", "visionset/stub-segmenter"), model_revision: "sequence" };
    expect(opensSequence(standIn)).toBe(true);
    expect(opensSequence({ ...standIn, model_revision: "v1" })).toBe(false);
    const models = propagationModels([standIn, connection("sam", "facebook/sam2.1-hiera-tiny")]);
    expect(models.candidates.map((one) => one.id)).toEqual(["sam", "stand-in"]);
  });
});

function proposal(id: string, position: number, rank = 0, assetId = OCCURRENCES[position]!.asset_id): PropagationProposal {
  return {
    id,
    occurrence_id: `o${position}`,
    position,
    asset_id: assetId,
    content_hash: "h",
    seed_annotation_id: "ann-3",
    seed_occurrence_id: "o3",
    rank,
    confidence: 0.8,
    geometry: { type: "bbox", x: 0, y: 0, width: 1, height: 1 },
    attributes: {},
  };
}

const SET = {
  origin: {
    job_id: "j",
    source_id: SOURCE,
    start: 0,
    end: 7,
    direction: "forward",
    schema_version: 1,
    label_class: "car",
    seeds: [{ source_id: SOURCE, occurrence_id: "o3", position: 3, asset_id: "a3", annotation_id: "ann-3", label_class: "car", geometry_type: "bbox", revision: "r" }],
    connection_id: "c",
    model_id: "facebook/sam2.1-hiera-tiny",
    model_revision: "rev",
    model_ref: "ref",
    runtime: "transformers",
    algorithm: "nearest_seed_v1",
    known: [],
    earlier_seeds: [],
  },
  proposals: [proposal("p4", 4), proposal("p5", 5), proposal("p5b", 5, 1), proposal("p7", 7)],
  skipped: [],
  discarded: 0,
  frames_run: 4,
} satisfies PropagationProposalSet;

describe("what is drawn over the frame on screen", () => {
  const polygon = { ...proposal("p5p", 5, 2), geometry: { type: "polygon" as const, points: [[0, 0], [1, 0], [1, 1]] as [number, number][] } };
  const set = { ...SET, proposals: [...SET.proposals, polygon] } satisfies PropagationProposalSet;
  const pending = new Map(set.proposals.map((one) => [one.id, "pending" as const]));
  const drawn = (input: Partial<Parameters<typeof propagationPreviews>[0]>) =>
    propagationPreviews({ set, statuses: pending, selected: new Set(), previewed: null, assetId: "a1", ...input }).map(
      (one) => `${one.proposal.id}${one.focused ? "*" : ""}`,
    );

  it("draws the ticked and the pointed-at pending boxes of this picture only", () => {
    expect(drawn({})).toEqual([]);
    expect(drawn({ selected: new Set(["p4", "p5"]) })).toEqual(["p5"]);
    expect(drawn({ selected: new Set(["p5"]), previewed: "p5b" })).toEqual(["p5", "p5b*"]);
    expect(drawn({ previewed: "p5p", selected: new Set(["p5p"]) })).toEqual([]);
    expect(propagationPreviews({ set: null, statuses: pending, selected: new Set(["p5"]), previewed: null, assetId: "a5" })).toEqual([]);
  });

  it("lets go of a proposal once it is not pending", () => {
    const statuses = new Map([...pending, ["p5", "accepted" as const], ["p5b", "rejected" as const]]);
    expect(drawn({ statuses, selected: new Set(["p5", "p5b"]), previewed: "p5" })).toEqual([]);
  });
});

describe("a score low for its run", () => {
  const scored = (scores: readonly number[]): { id: string; confidence: number }[] => scores.map((confidence, index) => ({ id: `s${index}`, confidence }));
  const ids = (scores: readonly number[]): string[] => [...lowForRun(scored(scores))].sort();

  it("marks the lowest quarter of a run whose scores spread, whatever order they came in", () => {
    expect(ids([0.9, 0.2, 0.8, 0.85, 0.7, 0.3, 0.95, 0.88])).toEqual(["s1", "s5"]);
    expect(ids([0.95, 0.3, 0.88, 0.7, 0.2, 0.85, 0.9, 0.8])).toEqual(["s1", "s4"]);
    expect(ids([0.62, 0.91, 0.88, 0.85])).toEqual(["s0"]);
  });

  it("marks nothing in a run under four proposals, however far apart", () => {
    expect(ids([0.1, 0.9, 0.95])).toEqual([]);
    expect(ids([])).toEqual([]);
  });

  it("marks nothing when the scores are equal or nearly so, and counts a spread of exactly 0.05", () => {
    expect(ids([0.8, 0.8, 0.8, 0.8, 0.8])).toEqual([]);
    expect(ids([0.8, 0.81, 0.82, 0.84])).toEqual([]);
    expect(ids([0.9, 0.92, 0.93, 0.95])).toEqual(["s0"]);
  });

  it("treats tied scores alike: a tie that fits the quarter is marked whole, one that overfills it is left out", () => {
    expect(ids([0.3, 0.9, 0.3, 0.9, 0.9, 0.9, 0.9, 0.9])).toEqual(["s0", "s2"]);
    expect(ids([0.5, 0.5, 0.5, 0.9])).toEqual([]);
    expect(ids([0.1, 0.1, 0.5, 0.9])).toEqual([]);
    expect(ids([0.4, 0.5, 0.5, 0.9, 0.9, 0.9, 0.9, 0.9])).toEqual(["s0"]);
  });

  it("leaves a score that is not a finite number out of the run", () => {
    expect(ids([Number.NaN, 0.9, 0.92, 0.2, 0.95])).toEqual(["s3"]);
    expect(ids([Number.NaN, Number.POSITIVE_INFINITY, 0.1, 0.9, 0.95])).toEqual([]);
    expect(ids([Number.NEGATIVE_INFINITY, 0.5, 0.9, 0.92, 0.95])).toEqual(["s1"]);
  });

  it("flags an occurrence on the timeline only when every proposal there is low", () => {
    const at = (id: string, position: number, confidence: number, rank = 0) => ({ ...proposal(id, position, rank), confidence });
    const set = { ...SET, proposals: [
      at("p0", 0, 0.95), at("p1", 1, 0.93), at("p2", 2, 0.94), at("p4", 4, 0.3),
      at("p5", 5, 0.9), at("p5b", 5, 0.2, 1), at("p6", 6, 0.92), at("p7", 7, 0.91),
    ] };
    expect([...lowOccurrences(set)]).toEqual(["o4"]);
    expect(lowOccurrences(null).size).toBe(0);
  });
});

describe("the timeline's marks", () => {
  it("shows a proposal's status over a keyframe, a keyframe where nothing was proposed, and a gap where the run reached without one", () => {
    const statuses = new Map([
      ["p4", "stale" as const],
      ["p5", "accepted" as const],
      ["p5b", "pending" as const],
      ["p7", "rejected" as const],
    ]);
    const marks = sequenceMarks({ occurrences: OCCURRENCES, jobAssets: JOB_ASSETS, set: SET, statuses });
    expect(Object.fromEntries(marks)).toEqual({ o1: "keyframe", o3: "keyframe", o4: "stale", o5: "accepted", o6: "gap", o7: "rejected" });
  });

  it("marks reviewed keyframes alone when no run is shown, never a frame without labels", () => {
    const marks = sequenceMarks({ occurrences: OCCURRENCES, jobAssets: JOB_ASSETS, set: null, statuses: new Map() });
    expect(Object.fromEntries(marks)).toEqual({ o1: "keyframe", o3: "keyframe", o5: "keyframe" });
  });
});

describe("choosing proposals", () => {
  it("reads statuses from the review, else rejected where the reviewer said so, else pending", () => {
    const statuses = statusesOf({ proposals: [{ proposal: { id: "p4" }, status: "accepted" }] }, SET.proposals, new Set(["p7"]));
    expect(Object.fromEntries(statuses)).toEqual({ p4: "accepted", p5: "pending", p5b: "pending", p7: "rejected" });
  });

  it("lets the reviewer's rejects win over a review answered before them, but never over accepted or stale", () => {
    const earlier = {
      proposals: [
        { proposal: { id: "p4" }, status: "pending" as const },
        { proposal: { id: "p5" }, status: "rejected" as const },
        { proposal: { id: "p5b" }, status: "stale" as const },
        { proposal: { id: "p7" }, status: "accepted" as const },
      ],
    };
    const statuses = statusesOf(earlier, SET.proposals, new Set(["p4", "p5b", "p7"]));
    expect(Object.fromEntries(statuses)).toEqual({ p4: "rejected", p5: "pending", p5b: "stale", p7: "accepted" });
  });

  it("selects every pending proposal, one per picture, the nearest keyframe's where a picture has two", () => {
    const statuses = new Map(SET.proposals.map((one) => [one.id, "pending" as const]));
    expect(pendingPerPicture(SET.proposals, statuses)).toEqual(["p4", "p5", "p7"]);
    expect(pendingPerPicture([proposal("q1", 1), proposal("q5", 5)], new Map([["q1", "pending"], ["q5", "pending"]]))).toEqual(["q1"]);
    expect(pendingPerPicture(SET.proposals, new Map([...statuses, ["p5", "rejected" as const]]))).toEqual(["p4", "p5b", "p7"]);
  });

  it("says a stale proposal beside an accepted one on its picture stays a suggestion, and any other stale one changed", () => {
    const statuses = new Map([
      ["p4", "stale" as const],
      ["p5", "accepted" as const],
      ["p5b", "stale" as const],
      ["p7", "pending" as const],
    ]);
    expect(staleReason(SET.proposals[2]!, SET.proposals, statuses)).toBe(STALE_BESIDE_ACCEPTED);
    expect(staleReason(SET.proposals[0]!, SET.proposals, statuses)).toBe(STALE_CHANGED);
    expect(staleReason(SET.proposals[3]!, SET.proposals, statuses)).toBeNull();
  });

  it("refuses two proposals on one picture", () => {
    expect(selectionProblem([proposal("q1", 1), proposal("q5", 5)], JOB_ASSETS)).toBe("Source frames 1 and 5 show the same picture — keep one proposal there.");
    expect(selectionProblem([proposal("p4", 4), proposal("p7", 7)], JOB_ASSETS)).toBeNull();
  });
});

const PENDING = new Map(SET.proposals.map((one) => [one.id, "pending" as const]));
const reviewing = (selected: readonly string[], rejected: readonly string[] = []) => ({ ...IDLE_PROPAGATION, selected: new Set(selected), rejected: new Set(rejected) });

describe("reviewing in bulk", () => {
  it("selects the pending proposals of a range of frames or of one keyframe, one per picture", () => {
    expect(pendingInFrames(SET.proposals, PENDING, { start: 5, end: 7 })).toEqual(["p5", "p7"]);
    expect(pendingInFrames(SET.proposals, new Map([...PENDING, ["p7", "stale" as const]]), { start: 6, end: 7 })).toEqual([]);
    const other = { ...proposal("k7", 7, 1), seed_occurrence_id: "o1" };
    expect(pendingFromKeyframe([...SET.proposals, other], new Map([...PENDING, ["k7", "pending" as const]]), "o1")).toEqual(["k7"]);
    expect(frameRange("5", "2")).toBe("The range ends before it starts");
    expect(frameRange(" 2", "x")).toBe("Type a first and a last source frame");
    expect(frameRange("2", "5")).toEqual({ start: 2, end: 5 });
  });

  it("adds to the selection without a second proposal on a picture already chosen", () => {
    const next = selectedToo(reviewing(["p5b"]), SET.proposals, PENDING, ["p4", "p5", "p7"]);
    expect([...next.selected].sort()).toEqual(["p4", "p5b", "p7"]);
  });

  it("lets a selected proposal that went stale or was accepted hold no picture, so its picture can still be added", () => {
    for (const status of ["stale", "accepted"] as const) {
      const statuses = new Map([...PENDING, ["p5b", status]]);
      const next = selectedToo(reviewing(["p5b"]), SET.proposals, statuses, ["p5"]);
      expect([...next.selected].sort()).toEqual(["p5", "p5b"]);
    }
  });

  it("inverts within the pending proposals only, and leaves the rejects alone", () => {
    const statuses = new Map([...PENDING, ["p7", "rejected" as const], ["p4", "accepted" as const]]);
    const next = invertedSelection(reviewing(["p5"], ["p7"]), SET.proposals, statuses);
    expect([...next.selected]).toEqual([]);
    expect([...next.rejected]).toEqual(["p7"]);
  });

  it("inverts picture by picture, never choosing two proposals on one picture", () => {
    const fromNone = invertedSelection(reviewing([]), SET.proposals, PENDING);
    expect([...fromNone.selected]).toEqual(["p4", "p5", "p7"]);
    const fromOne = invertedSelection(reviewing(["p4"]), SET.proposals, PENDING);
    expect([...fromOne.selected]).toEqual(["p5", "p7"]);
    const fromAlternative = invertedSelection(reviewing(["p5b"]), SET.proposals, PENDING);
    expect([...fromAlternative.selected]).toEqual(["p4", "p7"]);
  });

  it("rejects the selected pending proposals together, and one undo takes exactly those back, selected again", () => {
    const statuses = new Map([...PENDING, ["p7", "accepted" as const]]);
    const rejected = rejectedSelection(reviewing(["p4", "p5", "p7"], ["p5b"]), statuses);
    expect([...rejected.rejected].sort()).toEqual(["p4", "p5", "p5b"]);
    expect([...rejected.selected]).toEqual(["p7"]);
    const after = new Map([...statuses, ["p4", "rejected" as const], ["p5", "rejected" as const], ["p5b", "rejected" as const]]);
    const undone = undoneRejection(rejected, SET.proposals, after);
    expect([...undone.rejected]).toEqual(["p5b"]);
    expect([...undone.selected].sort()).toEqual(["p4", "p5", "p7"]);
    expect(undone.lastRejected.size).toBe(0);
    expect(rejectedSelection(reviewing(["p7"]), statuses)).toEqual(reviewing(["p7"]));
  });

  it("undoes a rejection one proposal per picture, and selects nothing the kernel has since made stale", () => {
    const rejected = rejectedSelection(reviewing(["p5", "p7"]), PENDING);
    const meanwhile = { ...rejected, selected: new Set(["p5b"]) };
    const after = new Map([...PENDING, ["p5", "rejected" as const], ["p7", "stale" as const]]);
    const undone = undoneRejection(meanwhile, SET.proposals, after);
    expect([...undone.selected]).toEqual(["p5b"]);
    expect(undone.rejected.size).toBe(0);
  });

  it("previews what an acceptance stores from the review's statuses: frames, labels already there, conflicts, accepted and stale", () => {
    const statuses = new Map([...PENDING, ["p4", "accepted" as const], ["p7", "stale" as const]]);
    const jobAssets = new Map([...JOB_ASSETS, ["a1", asset(1, "annotated", 2)]]);
    const preview = acceptancePreview({ proposals: SET.proposals, selected: new Set(["p4", "p5", "p7"]), statuses, jobAssets, read: true });
    expect(preview.sending.map((one) => one.id)).toEqual(["p5"]);
    expect(preview).toMatchObject({ holding: [5], conflict: null, accepted: [4], stale: [7] });
    expect(acceptWithheld(preview)).toBeNull();
    expect(previewSummary(preview, nameAt)).toBe("Stores 1 label on frame 2 · source 5, all or none.");
    expect(Object.fromEntries(previewLines(preview, nameAt).map((one) => [one.key, one.text]))).toEqual({
      holding: "Frame 2 · source 5 already holds labels — each proposal is added beside them; nothing stored is changed.",
      accepted: "Frame 5 · source 4: already accepted — not sent again.",
      stale: "Frame 6 · source 7: stale — not sent; propagate again for it.",
    });
  });

  it("withholds an acceptance two proposals on one picture would have refused, and says an all-accepted selection is nothing to do", () => {
    const both = acceptancePreview({ proposals: SET.proposals, selected: new Set(["p5", "p5b"]), statuses: PENDING, jobAssets: JOB_ASSETS, read: true });
    expect(acceptWithheld(both)).toBe("Frame 2 · source 5 holds two proposals — keep one.");
    expect(previewSummary(both, nameAt)).toBe("Frame 2 · source 5 holds two proposals — keep one.");
    expect(previewLines(both, nameAt)).toEqual([]);
    const done = acceptancePreview({ proposals: SET.proposals, selected: new Set(["p4"]), statuses: new Map([["p4", "accepted" as const]]), jobAssets: JOB_ASSETS, read: true });
    expect(acceptWithheld(done)).toBe("Every selected proposal is already stored — nothing to accept");
    const gone = acceptancePreview({ proposals: SET.proposals, selected: new Set(["p4"]), statuses: new Map([["p4", "stale" as const]]), jobAssets: JOB_ASSETS, read: true });
    expect(acceptWithheld(gone)).toBe("The selected proposals went stale — propagate again for those frames");
    const unread = acceptancePreview({ proposals: SET.proposals, selected: new Set(["p7"]), statuses: PENDING, jobAssets: JOB_ASSETS, read: false });
    expect(previewLines(unread, nameAt).map((one) => one.key)).toEqual(["unread"]);
    expect(previewSummary(gone, nameAt)).toBe("Nothing to store.");
    const heldAndBoth = acceptancePreview({ proposals: SET.proposals, selected: new Set(["p4", "p5", "p5b"]), statuses: PENDING, jobAssets: JOB_ASSETS, read: false });
    expect(previewLines(heldAndBoth, nameAt)).toEqual([]);
  });

  it("says frame spans compactly, and an acceptance that found everything already stored as nothing new", () => {
    expect(positionsWords([7, 2, 3, 4, 9, 3], nameAt)).toBe("source frames 2–4, 7, 9");
    expect(positionsWords([5, 5], nameAt)).toBe("frame 2 · source 5");
    expect(positionsWords([8], nameAt)).toBe("source frame 8");
    expect(propagationAcceptanceWords({ written: [], already_accepted: 3 })).toBe("Nothing new was stored — all 3 were already accepted.");
    expect(propagationAcceptanceWords({ written: [], already_accepted: 0 })).toBe("Nothing new was stored.");
  });
});

function run(patch: Partial<SequenceRun>): SequenceRun {
  return { id: "r", state: "running", done: null, total: null, error_code: null, outcome: null, proposals: null, unanswered: 0, refresh: null, ...patch };
}

describe("where a run stands", () => {
  it("counts the frames answered, and says a stop was asked", () => {
    expect(propagationStanding(run({}), false).text).toBe("Counting the frames…");
    expect(propagationStanding(run({ done: 2, total: 5 }), false).text).toBe("Propagating — 2 of 5 frames answered…");
    expect(propagationStanding(run({ done: 2, total: 5 }), true).text).toBe("Stopping after the frame in hand — 2 of 5 frames answered…");
  });

  it("keeps a cancelled run's answered proposals and says what was never asked", () => {
    const cancelled = propagationStanding(run({ state: "cancelled", outcome: "cancelled", proposals: SET, unanswered: 3 }), true);
    expect(cancelled).toEqual({
      tone: "cancelled",
      text: "Cancelled — 4 proposals from the frames answered are kept for review; 3 frames were never asked. Nothing was written.",
    });
  });

  it("says a model that opens no sequence session as the refusal it is", () => {
    const failed = propagationStanding(run({ state: "failed", error_code: "SEQUENCE_SESSION_UNSUPPORTED" }), false);
    expect(failed.tone).toBe("error");
    expect(failed.text).toContain("only the SAM 2.1 checkpoints admitted for propagation can");
  });
});

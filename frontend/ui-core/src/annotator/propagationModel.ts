/**
 * Propagation from confirmed keyframes, as plain data: which keyframes may seed
 * a run, the range and direction it covers, the models offered, where a run
 * stands, and what each occurrence of the timeline shows once it answered.
 *
 * A confirmed keyframe is no new concept: it is a label at an occurrence whose
 * asset a person judged in this job (`docs/content/annotations.md`, *Keyframes*).
 *
 * The wire declares none of this, so these rules are copied from the kernel and
 * used only to label, mark and pre-check; the server judges every request again
 * and its refusal is what is shown. Each copy can drift from the kernel:
 * - `KEYFRAME_PROGRESS`: the progress at which a frame's labels count as judged
 *   (the complement of `KEYFRAME_WITHHOLDINGS`), and so a reviewed keyframe;
 * - `TARGET_PROGRESS`: the progress at which a frame takes a proposal;
 * - `SEED_GEOMETRIES`: a box or a mask seeds a run;
 * - `reachOf`: a walk stops before another seed's occurrence or a seed's asset;
 * - `MAX_SEQUENCE_OCCURRENCES` and `MAX_SEEDS`: the kernel's 300 and 32;
 * - `opensSequence`: SAM 2.1 by model id and the built-in stand-in by revision, since no capability declares a sequence session.
 */

import { asApiError } from "../data/errors";
import { isUsable, type Connection } from "../data/inferenceQueries";
import { REFUSAL_PROSE, refusalProse } from "../data/refusals";
import type { components, KnownMembers } from "../generated/api";
import type { AcceptHistory, KnownRun, PropagationRefreshLaunch } from "./propagationCorrection";
import type { FrameOccurrence, Track } from "./trackQueries";
import { PROGRESS_LABEL } from "../screens/batchState";
import { byPosition, frameName, frameNameIn, LOW_SCORE_MIN_PROPOSALS, LOW_SCORE_MIN_SPREAD, STALE_CAUSES, type SequenceMark, type TimelineAsset } from "./trackTimelineModel";

export type SequenceRun = components["schemas"]["SequenceRunOut"];
export type PropagationProposal = components["schemas"]["PropagationProposalBody"];
export type PropagationOrigin = components["schemas"]["PropagationOriginBody"];
export type PropagationProposalSet = components["schemas"]["PropagationProposalSetOut"];
export type PropagationDirection = components["schemas"]["PropagationDirection"];
export type ProposalStatus = components["schemas"]["ProposalStatus"];
export type SequenceAcceptance = components["schemas"]["ProposalAcceptanceOut"];

export const MAX_SEQUENCE_OCCURRENCES = 300;
export const MAX_SEEDS = 32;
/** `KEYFRAME_WITHHOLDINGS`' complement: the progress at which a person has judged a frame's labels. */
export const KEYFRAME_PROGRESS: ReadonlySet<string> = new Set(["annotated", "review_pending", "accepted"]);
/** The progress at which a frame still takes a proposal; the server skips every other. */
export const TARGET_PROGRESS: ReadonlySet<string> = new Set(["unannotated", "annotated"]);
/** The geometries a seed may carry. */
export const SEED_GEOMETRIES: ReadonlySet<string> = new Set(["bbox", "mask"]);

export const DIRECTIONS: readonly { readonly value: PropagationDirection; readonly label: string }[] = [
  { value: "backward", label: "Backward" },
  { value: "bidirectional", label: "Both ways" },
  { value: "forward", label: "Forward" },
];

/** A frame of this job whose labels a person judged and that carries at least one. */
export function isReviewedKeyframe(asset: TimelineAsset | undefined): boolean {
  return asset !== undefined && asset.progress !== null && KEYFRAME_PROGRESS.has(asset.progress) && (asset.annotations ?? 0) > 0;
}

/** A label that may seed a run, or says why it cannot. */
export interface SeedCandidate {
  readonly key: string;
  readonly occurrenceId: string;
  readonly annotationId: string;
  readonly position: number;
  readonly assetId: string;
  readonly labelClass: string;
  readonly geometry: string | null;
  /** Where the seed was offered from: the followed track, or the object selected on this frame. */
  readonly from: "track" | "selection";
  /** Why it cannot seed a run, or null. */
  readonly unusable: string | null;
}

export const seedKey = (occurrenceId: string, annotationId: string): string => `${occurrenceId}|${annotationId}`;

export const NOT_LOADED = "This frame is not loaded here, so it cannot start a run.";

export function seedProblem(asset: TimelineAsset | undefined, geometry: string | null, complete = true): string | null {
  if (geometry !== null && !SEED_GEOMETRIES.has(geometry)) return "Only a box or a mask can seed propagation.";
  if (asset === undefined) return complete ? "Another job holds this frame." : NOT_LOADED;
  if (asset.progress === null || !KEYFRAME_PROGRESS.has(asset.progress)) {
    return asset.progress === "pre_labeled"
      ? "A model's labels here have not been judged — confirm or edit them first."
      : "Not a reviewed keyframe — save or review this frame's labels first.";
  }
  return null;
}

export interface SelectedSeed {
  readonly occurrence: FrameOccurrence;
  /** The stored annotation, or null while the object is not saved. */
  readonly annotationId: string | null;
  readonly labelClass: string;
  readonly geometry: string;
}

/**
 * The keyframes a run may start from: every observation of the followed track
 * and the object selected on this frame, by position. One an unjudged or
 * foreign frame holds is listed with why, never dropped silently.
 */
export function seedCandidates(
  track: Track | null,
  selected: SelectedSeed | null,
  jobAssets: ReadonlyMap<string, TimelineAsset>,
  complete = true,
): readonly SeedCandidate[] {
  const seeds: SeedCandidate[] = [];
  const seen = new Set<string>();
  if (selected !== null && selected.annotationId !== null) {
    const key = seedKey(selected.occurrence.id, selected.annotationId);
    seen.add(key);
    seeds.push({
      key,
      occurrenceId: selected.occurrence.id,
      annotationId: selected.annotationId,
      position: selected.occurrence.position,
      assetId: selected.occurrence.asset_id,
      labelClass: selected.labelClass,
      geometry: selected.geometry,
      from: "selection",
      unusable: seedProblem(jobAssets.get(selected.occurrence.asset_id), selected.geometry, complete),
    });
  }
  for (const observation of track?.observations ?? []) {
    const key = seedKey(observation.occurrence_id, observation.annotation_id);
    if (track === null || seen.has(key)) continue;
    seeds.push({
      key,
      occurrenceId: observation.occurrence_id,
      annotationId: observation.annotation_id,
      position: observation.position,
      assetId: observation.asset_id,
      labelClass: track.label_class,
      geometry: track.geometry_kind ?? null,
      from: "track",
      unusable: seedProblem(jobAssets.get(observation.asset_id), track.geometry_kind ?? null, complete),
    });
  }
  return inSeedOrder(seeds);
}

/** Seeds by position, so neither choosing one nor selecting an object moves a row. */
export function inSeedOrder<T extends { readonly position: number; readonly key: string }>(seeds: readonly T[]): T[] {
  return [...seeds].sort((a, b) => a.position - b.position || (a.key < b.key ? -1 : a.key > b.key ? 1 : 0));
}

export interface PropagationForm {
  readonly start: string;
  readonly end: string;
  /** Null until a person chooses one; `resolvedForm` fills it in. */
  readonly direction: PropagationDirection | null;
  readonly connectionId: string | null;
  /** The chosen seeds as they were offered, so a selected object stays chosen after stepping away from its frame. */
  readonly seeds: ReadonlyMap<string, SeedCandidate>;
  /** A person ticked or unticked a keyframe, so no default replaces the choice. */
  readonly seedsChosen: boolean;
  /** The range was edited, so it no longer follows the keyframes and direction. */
  readonly touched: boolean;
}

const NONE: ReadonlySet<string> = new Set();

const NO_SEEDS: ReadonlyMap<string, SeedCandidate> = new Map();

export const DEFAULT_PROPAGATION_FORM: PropagationForm = {
  start: "",
  end: "",
  direction: null,
  connectionId: null,
  seeds: NO_SEEDS,
  seedsChosen: false,
  touched: false,
};

export const NO_LONGER_OFFERED = "No longer on the followed track — uncheck it, or follow its track again.";

/**
 * What the seed list shows: every seed offered now, then every chosen seed no
 * longer offered. A chosen selection keeps its snapshot, judged again against
 * the frames as they are now; a chosen track observation that is gone cannot be
 * resolved and says so, so it blocks the launch rather than dropping out.
 */
export function seedList(
  candidates: readonly SeedCandidate[],
  form: PropagationForm,
  jobAssets: ReadonlyMap<string, TimelineAsset>,
  complete = true,
): readonly SeedCandidate[] {
  const offered = new Set(candidates.map((one) => one.key));
  const kept = [...form.seeds.values()]
    .filter((one) => !offered.has(one.key))
    .map((one) => ({
      ...one,
      unusable: one.from === "selection" ? seedProblem(jobAssets.get(one.assetId), one.geometry, complete) : NO_LONGER_OFFERED,
    }));
  return inSeedOrder([...candidates, ...kept]);
}

export interface SequenceRange {
  readonly start: number;
  readonly end: number;
}

/**
 * The occurrences the seeds reach in `direction` within `range`: a walk from each
 * seed that stops before another seed's occurrence or any occurrence of a seed's
 * asset. A seed's own occurrence is never reached.
 */
export function reachOf(
  occurrences: readonly FrameOccurrence[],
  seeds: readonly { readonly occurrenceId: string; readonly assetId: string; readonly position: number }[],
  range: SequenceRange,
  direction: PropagationDirection,
): readonly FrameOccurrence[] {
  return byPosition([...reachEach(occurrences, seeds, range, direction).values()].map((one) => one.occurrence));
}

/**
 * Each reached occurrence and how many seeds reach it. Each seed answers for
 * itself, so a frame between two keyframes walked both ways is reached twice,
 * and gets one proposal from each.
 */
export function reachEach(
  occurrences: readonly FrameOccurrence[],
  seeds: readonly { readonly occurrenceId: string; readonly assetId: string; readonly position: number }[],
  range: SequenceRange,
  direction: PropagationDirection,
): ReadonlyMap<string, { readonly occurrence: FrameOccurrence; readonly seeds: number }> {
  const inRange = byPosition(occurrences).filter((one) => one.position >= range.start && one.position <= range.end);
  const seedOccurrences = new Set(seeds.map((one) => one.occurrenceId));
  const seedAssets = new Set(seeds.map((one) => one.assetId));
  const steps: readonly (1 | -1)[] = direction === "forward" ? [1] : direction === "backward" ? [-1] : [1, -1];
  const reached = new Map<string, { occurrence: FrameOccurrence; seeds: number }>();
  for (const seed of seeds) {
    const from = inRange.findIndex((one) => one.id === seed.occurrenceId);
    if (from === -1) continue;
    for (const step of steps) {
      for (let at = from + step; at >= 0 && at < inRange.length; at += step) {
        const one = inRange[at]!;
        if (seedOccurrences.has(one.id) || seedAssets.has(one.asset_id)) break;
        const known = reached.get(one.id);
        reached.set(one.id, { occurrence: one, seeds: (known?.seeds ?? 0) + 1 });
      }
    }
  }
  return reached;
}

/** A range for the chosen seeds and direction that one run can cover. */
export function fitRange(
  occurrences: readonly FrameOccurrence[],
  seedPositions: readonly number[],
  direction: PropagationDirection,
): SequenceRange | null {
  const ordered = byPosition(occurrences);
  if (ordered.length === 0 || seedPositions.length === 0) return null;
  const first = Math.min(...seedPositions);
  const last = Math.max(...seedPositions);
  const firstAt = ordered.findIndex((one) => one.position >= first);
  const fromEnd = [...ordered].reverse().findIndex((one) => one.position <= last);
  const lastAt = fromEnd === -1 ? -1 : ordered.length - 1 - fromEnd;
  if (firstAt === -1 || lastAt === -1 || lastAt - firstAt + 1 > MAX_SEQUENCE_OCCURRENCES) return null;
  const spare = MAX_SEQUENCE_OCCURRENCES - (lastAt - firstAt + 1);
  const before = direction === "forward" ? 0 : direction === "backward" ? spare : Math.floor(spare / 2);
  const startAt = Math.max(0, firstAt - before);
  const after = MAX_SEQUENCE_OCCURRENCES - (lastAt - startAt + 1);
  const endAt = direction === "backward" ? lastAt : Math.min(ordered.length - 1, lastAt + after);
  return { start: ordered[startAt]!.position, end: ordered[endAt]!.position };
}

/** The keyframe a run starts from by default: the open frame's, the selected object's first, else the only usable one. */
export function defaultSeed(candidates: readonly SeedCandidate[], currentPosition: number | null): SeedCandidate | null {
  const usable = candidates.filter((one) => one.unusable === null);
  const here = usable.filter((one) => one.position === currentPosition);
  return here.find((one) => one.from === "selection") ?? here[0] ?? (usable.length === 1 ? usable[0]! : null);
}

/**
 * The open form with a default keyframe until a person chooses one. A default
 * stays while it can still seed a run, so stepping to another frame keeps it,
 * and gives way to another object selected on its own frame.
 */
export function withDefaultSeed(
  session: PropagationSession,
  occurrences: readonly FrameOccurrence[],
  candidates: readonly SeedCandidate[],
  jobAssets: ReadonlyMap<string, TimelineAsset>,
  currentPosition: number | null,
): PropagationSession {
  const { form } = session;
  if (!session.open || form.seedsChosen) return session;
  const seed = defaultSeed(candidates, currentPosition);
  const held = seedList(candidates, form, jobAssets).find((one) => form.seeds.has(one.key));
  if (held === undefined && seed === null) return session;
  if (held !== undefined && held.unusable === null && occurrences.some((one) => one.id === held.occurrenceId)) {
    const reselected =
      seed?.from === "selection" && held.position === currentPosition && !candidates.some((one) => one.key === held.key);
    if (!reselected) return session;
  }
  return { ...session, form: { ...form, seeds: seed === null ? NO_SEEDS : new Map([[seed.key, seed]]) } };
}

/** Forward, or backward where no frame of the sequence follows the keyframes. */
function defaultDirection(occurrences: readonly FrameOccurrence[], seeds: readonly SeedCandidate[]): PropagationDirection {
  const last = Math.max(...seeds.map((one) => one.position));
  return seeds.length === 0 || occurrences.some((one) => one.position > last) ? "forward" : "backward";
}

/** From the keyframes up to the object's next keyframe, which it leaves out, or as far as one run covers. */
function defaultRange(
  occurrences: readonly FrameOccurrence[],
  seeds: readonly SeedCandidate[],
  candidates: readonly SeedCandidate[],
  direction: PropagationDirection,
): SequenceRange {
  const positions = seeds.map((one) => one.position);
  const first = Math.min(...positions);
  const last = Math.max(...positions);
  const others = candidates
    .filter((one) => (one.unusable === null || one.unusable === NOT_LOADED) && seeds.some((seed) => seed.labelClass === one.labelClass))
    .map((one) => one.position);
  const before = Math.max(-Infinity, ...others.filter((one) => one < first));
  const after = Math.min(Infinity, ...others.filter((one) => one > last));
  const between = occurrences.filter((one) => one.position > before && one.position < after);
  return fitRange(between, positions, direction) ?? { start: first, end: last };
}

/** The form as it is shown and run: what a person has not chosen follows the keyframes. */
export function resolvedForm(
  form: PropagationForm,
  occurrences: readonly FrameOccurrence[],
  candidates: readonly SeedCandidate[],
): PropagationForm {
  const seeds = [...form.seeds.values()];
  const direction = form.direction ?? defaultDirection(occurrences, seeds);
  if (form.touched || seeds.length === 0) return { ...form, direction };
  const range = defaultRange(occurrences, seeds, candidates, direction);
  return { ...form, direction, start: String(range.start), end: String(range.end) };
}

function wholeNumber(text: string): number | null {
  return /^\s*\d+\s*$/.test(text) ? Number(text) : null;
}

export type PropagationCheck =
  | {
      readonly ok: true;
      readonly range: SequenceRange;
      readonly count: number;
      readonly direction: PropagationDirection;
      readonly seeds: readonly SeedCandidate[];
      /** Reached occurrences that take a proposal. */
      readonly targets: number;
      /** At most this many proposals: one per keyframe reaching each frame that takes or may take one. */
      readonly proposals: number;
      /** Reached occurrences the server will skip: settled, unjudged or another job's. */
      readonly skipped: number;
      /** Reached occurrences missing from a job list not read whole, so only the server knows whether they take one. */
      readonly unread: number;
    }
  | { readonly ok: false; readonly reason: string };

const WAY: Readonly<Record<PropagationDirection, string>> = {
  forward: "after",
  backward: "before",
  bidirectional: "on either side of",
};

/** The seed at the end of the sequence `direction` walks towards, past which there is no frame. */
function seedAtEdge(
  occurrences: readonly FrameOccurrence[],
  seeds: readonly SeedCandidate[],
  direction: PropagationDirection,
): SeedCandidate | undefined {
  if (direction === "bidirectional") return undefined;
  const beyond = (seed: SeedCandidate) => (one: FrameOccurrence) =>
    direction === "forward" ? one.position > seed.position : one.position < seed.position;
  return seeds.find((seed) => !occurrences.some(beyond(seed)));
}

const BLOCKED_ORDER: readonly string[] = ["pre_labeled", "review_pending", "accepted", "skipped"];

function blockedState(progress: string, one: boolean): string {
  if (progress === "pre_labeled") return `still ${one ? "has" : "have"} unreviewed model labels`;
  return `${one ? "is" : "are"} ${progress === "skipped" ? "marked skipped" : (PROGRESS_LABEL[progress] ?? progress)}`;
}

/** Why none of the frames reached takes a proposal, counted by the state each one is in. */
function blockedReason(reached: readonly FrameOccurrence[], jobAssets: ReadonlyMap<string, TimelineAsset>): string {
  const counts = new Map<string, number>();
  for (const { asset_id } of reached) {
    const asset = jobAssets.get(asset_id);
    const state = asset === undefined ? "outside this job" : (asset.progress ?? "in an unknown state");
    counts.set(state, (counts.get(state) ?? 0) + 1);
  }
  const rank = (state: string): number => (BLOCKED_ORDER.includes(state) ? BLOCKED_ORDER.indexOf(state) : BLOCKED_ORDER.length);
  const parts = [...counts]
    .sort(([a], [b]) => rank(a) - rank(b))
    .map(([state, count], at) => `${at === 0 ? frames(count) : count} ${blockedState(state, count === 1)}`);
  const said = parts.length === 1 ? parts[0]! : `${parts.slice(0, -1).join(", ")} and ${parts.at(-1)!}`;
  const fix = counts.has("pre_labeled") ? "Confirm or clear those labels first." : "Choose another range or direction.";
  return `No frame reached can take a proposal: ${said}. ${fix}`;
}

/**
 * Whether the form names a run the kernel would plan, and if not, the one thing
 * to fix first. With `complete` false `jobAssets` is not the whole job, so a
 * frame missing from it is the server's to judge, never one that blocks a run.
 */
export function checkPropagation(
  occurrences: readonly FrameOccurrence[],
  form: PropagationForm,
  candidates: readonly SeedCandidate[],
  jobAssets: ReadonlyMap<string, TimelineAsset>,
  complete = true,
): PropagationCheck {
  const seeds = seedList(candidates, form, jobAssets, complete).filter((one) => form.seeds.has(one.key));
  if (seeds.length === 0) return { ok: false, reason: "Choose a reviewed keyframe to start from." };
  if (seeds.length > MAX_SEEDS) return { ok: false, reason: `At most ${MAX_SEEDS} keyframes seed one run.` };
  const unusable = seeds.find((one) => one.unusable !== null);
  if (unusable !== undefined) return { ok: false, reason: `${frameName(unusable.position, jobAssets.get(unusable.assetId)?.index)}: ${unusable.unusable}` };
  if (new Set(seeds.map((one) => one.labelClass)).size > 1) {
    return { ok: false, reason: "The keyframes chosen are of different classes — one run carries one object." };
  }
  if (form.direction === null) return { ok: false, reason: "Choose a direction." };
  const start = wholeNumber(form.start);
  const end = wholeNumber(form.end);
  if (start === null || end === null) return { ok: false, reason: "Choose a first and a last source frame — positions of this sequence." };
  if (start > end) return { ok: false, reason: "The range ends before it starts." };
  const held = new Set(occurrences.map((one) => one.position));
  for (const position of [start, end]) {
    if (!held.has(position)) return { ok: false, reason: `Source frame ${position} is not a position of this sequence.` };
  }
  const count = occurrences.filter((one) => one.position >= start && one.position <= end).length;
  if (count > MAX_SEQUENCE_OCCURRENCES) {
    return {
      ok: false,
      reason: `Source frames ${start}–${end} hold ${count} frames, and one run covers at most ${MAX_SEQUENCE_OCCURRENCES} — choose a shorter range.`,
    };
  }
  const outside = seeds.find((one) => one.position < start || one.position > end);
  if (outside !== undefined) return { ok: false, reason: `The keyframe on ${frameNameIn(outside.position, jobAssets.get(outside.assetId)?.index)} is outside source frames ${start}–${end}.` };
  const range = { start, end };
  const reach = [...reachEach(occurrences, seeds, range, form.direction).values()];
  if (reach.length === 0) {
    const edge = seedAtEdge(occurrences, seeds, form.direction);
    if (edge !== undefined) {
      return {
        ok: false,
        reason: `No frame comes ${WAY[form.direction]} ${frameNameIn(edge.position, jobAssets.get(edge.assetId)?.index)}, the ${form.direction === "forward" ? "last" : "first"} of the sequence — change direction.`,
      };
    }
    return {
      ok: false,
      reason: `No frame of source frames ${start}–${end} lies ${WAY[form.direction]} the keyframes before another keyframe — widen the range or change direction.`,
    };
  }
  const taking = reach.filter(({ occurrence }) => {
    const progress = jobAssets.get(occurrence.asset_id)?.progress ?? null;
    return progress !== null && TARGET_PROGRESS.has(progress);
  });
  const unread = complete ? [] : reach.filter(({ occurrence }) => !jobAssets.has(occurrence.asset_id));
  if (taking.length === 0 && unread.length === 0) return { ok: false, reason: blockedReason(reach.map((one) => one.occurrence), jobAssets) };
  const proposals = [...taking, ...unread].reduce((sum, one) => sum + one.seeds, 0);
  return { ok: true, range, count, direction: form.direction, seeds, targets: taking.length, proposals, skipped: reach.length - taking.length - unread.length, unread: unread.length };
}

const frames = (count: number): string => `${count} ${count === 1 ? "frame" : "frames"}`;

/** The range check in words: frames, and proposals where a frame gets one from each of two keyframes. */
export function checkWords(check: PropagationCheck & { readonly ok: true }): string {
  const parts = [`${frames(check.count)} in range`];
  if (check.targets > 0 || check.unread === 0) parts.push(`${frames(check.targets)} to propagate into`);
  if (check.skipped > 0) parts.push(`${frames(check.skipped)} skipped: submitted, accepted, unjudged or another job's`);
  if (check.unread > 0) parts.push(`${frames(check.unread)} not loaded here, for the server to check`);
  const words = parts.join(" · ");
  if (check.proposals <= check.targets + check.unread) return `${words}.`;
  return `${words}. Up to ${check.proposals} proposals: a frame between two keyframes gets one from each.`;
}

/** SAM 2.1 is the one family admitted to open a sequence session (`model-admission.md`). */
const SEQUENCE_FAMILY = /(^|\/)sam2(\.1)?-hiera/i;

const isSam = (connection: Connection): boolean => SEQUENCE_FAMILY.test(connection.model_id);

/** The built-in stand-in opens a session at this revision alone; it is never sorted ahead of a model that tracks. */
const isSequenceStandIn = (connection: Connection): boolean =>
  connection.model_id === "visionset/stub-segmenter" && connection.model_revision === "sequence";

export const opensSequence = (connection: Connection): boolean => isSam(connection) || isSequenceStandIn(connection);

export interface PropagationModels {
  /** Usable connections, SAM 2.1 first; any other is offered and refused at run time if it opens no session. */
  readonly candidates: readonly Connection[];
  /** SAM 2.1 connections that are not ready to run here. */
  readonly unavailable: readonly Connection[];
}

export function propagationModels(connections: readonly Connection[]): PropagationModels {
  const usable = connections.filter(isUsable);
  return {
    candidates: [...usable.filter(isSam), ...usable.filter((one) => !isSam(one))],
    unavailable: connections.filter((one) => isSam(one) && !isUsable(one)),
  };
}

export const OTHER_MODEL_NOTE =
  "Only the SAM 2.1 checkpoints admitted for propagation carry an object through a sequence; another model is refused when the run starts.";

/** What a run was launched against. */
export interface PropagationLaunch {
  readonly runId: string;
  readonly jobId: string;
  readonly sourceId: string;
  readonly range: SequenceRange;
  readonly direction: PropagationDirection;
  readonly connectionName: string;
}

export type PropagationOutcome = { readonly tone: "error" | "done"; readonly text: string };

/** Propagation's session, held above the frame inside the page's track session so stepping keeps it. */
export interface PropagationSession {
  readonly open: boolean;
  readonly form: PropagationForm;
  readonly launch: PropagationLaunch | null;
  readonly launchRefusal: string | null;
  /** A launch was pressed while withheld, so what is wrong with the form may be said. */
  readonly attempted: boolean;
  readonly cancelAsked: boolean;
  readonly selected: ReadonlySet<string>;
  /** The reviewer's, sent to review and never stored. */
  readonly rejected: ReadonlySet<string>;
  /** The proposals the last *Reject selected* rejected, so it can be undone at once. */
  readonly lastRejected: ReadonlySet<string>;
  /** The proposal row under the pointer, drawn on its frame; it wins over the focused one. */
  readonly pointed: string | null;
  /** The proposal row holding the focus, drawn on its frame while none is pointed at. */
  readonly focused: string | null;
  readonly outcome: PropagationOutcome | null;
  /** A repropagation asked for after a correction, until it settles. */
  readonly refresh: PropagationRefreshLaunch | null;
  /** Every run this page started, for the list of the sequence's jobs. */
  readonly runs: readonly KnownRun[];
  /** Accept as an editor step: what an undo removes and a redo stores again. */
  readonly history: AcceptHistory;
  /** What the last undo or redo of an accept did, said where the keys were pressed. */
  readonly historyNotice: PropagationOutcome | null;
  /** How many acceptances have landed, so what was typed for the last one can be let go. */
  readonly acceptances: number;
}

export const IDLE_PROPAGATION: PropagationSession = {
  open: false,
  form: DEFAULT_PROPAGATION_FORM,
  launch: null,
  launchRefusal: null,
  attempted: false,
  cancelAsked: false,
  selected: NONE,
  rejected: NONE,
  lastRejected: NONE,
  pointed: null,
  focused: null,
  outcome: null,
  refresh: null,
  runs: [],
  history: { done: [], undone: [], pending: null, editedDuring: false },
  historyNotice: null,
  acceptances: 0,
};

export function propagationLaunched(session: PropagationSession, launch: PropagationLaunch): PropagationSession {
  return {
    ...session,
    launch,
    launchRefusal: null,
    cancelAsked: false,
    selected: NONE,
    rejected: NONE,
    lastRejected: NONE,
    pointed: null,
    focused: null,
    outcome: null,
    refresh: null,
    runs: [...session.runs, { id: launch.runId, sourceId: launch.sourceId }],
  };
}

/** Forget the run. Nothing was written, so nothing is undone; an accept already stored keeps its undo. */
export function propagationDiscarded(session: PropagationSession): PropagationSession {
  return { ...session, launch: null, cancelAsked: false, selected: NONE, rejected: NONE, lastRejected: NONE, pointed: null, focused: null, outcome: null, refresh: null };
}

/** Open or close the form. Opening again picks the default keyframe afresh, unless `keep` or a person chose one. */
export function toggledPanel(session: PropagationSession, keep: boolean): PropagationSession {
  const open = !session.open;
  if (!open || keep || session.form.seedsChosen) return { ...session, open };
  return { ...session, open, form: { ...session.form, seeds: NO_SEEDS } };
}

export function toggledSeed(session: PropagationSession, seed: SeedCandidate): PropagationSession {
  const seeds = new Map(session.form.seeds);
  if (!seeds.delete(seed.key)) seeds.set(seed.key, seed);
  return { ...session, form: { ...session.form, seeds, seedsChosen: true } };
}

export function toggledProposal(session: PropagationSession, id: string): PropagationSession {
  const selected = new Set(session.selected);
  if (!selected.delete(id)) selected.add(id);
  return { ...session, selected };
}

export function rejectedProposal(session: PropagationSession, id: string): PropagationSession {
  const selected = new Set(session.selected);
  selected.delete(id);
  return { ...session, selected, rejected: new Set([...session.rejected, id]) };
}

export function restoredProposal(session: PropagationSession, id: string): PropagationSession {
  const rejected = new Set(session.rejected);
  rejected.delete(id);
  return { ...session, rejected };
}

export function selectedOnly(session: PropagationSession, ids: readonly string[]): PropagationSession {
  return { ...session, selected: new Set(ids) };
}

/**
 * Add to the selection, keeping one proposal per picture: a picture already
 * holding a selected pending proposal keeps it. A selected proposal that went
 * stale or was accepted holds no picture, since it is not sent.
 */
export function selectedToo(
  session: PropagationSession,
  proposals: readonly PropagationProposal[],
  statuses: ReadonlyMap<string, ProposalStatus>,
  ids: readonly string[],
): PropagationSession {
  const assetOf = new Map(proposals.map((one) => [one.id, one.asset_id]));
  const taken = new Set([...session.selected].filter((id) => statuses.get(id) === "pending").map((id) => assetOf.get(id)));
  const selected = new Set(session.selected);
  for (const id of ids) {
    const asset = assetOf.get(id);
    if (asset === undefined || taken.has(asset)) continue;
    taken.add(asset);
    selected.add(id);
  }
  return { ...session, selected };
}

/**
 * Invert picture by picture: a picture holding a selected pending proposal is
 * left with none, and every other picture takes its pending proposal — the
 * nearest keyframe's where it has two — so an inversion never chooses two on one picture.
 */
export function invertedSelection(
  session: PropagationSession,
  proposals: readonly PropagationProposal[],
  statuses: ReadonlyMap<string, ProposalStatus>,
): PropagationSession {
  const pending = proposals.filter((one) => statuses.get(one.id) === "pending");
  const chosenPictures = new Set(pending.filter((one) => session.selected.has(one.id)).map((one) => one.asset_id));
  return { ...session, selected: new Set(pendingPerPicture(pending.filter((one) => !chosenPictures.has(one.asset_id)), statuses)) };
}

/** Reject every selected pending proposal at once. Never stored; `undoneRejection` takes it back. */
export function rejectedSelection(session: PropagationSession, statuses: ReadonlyMap<string, ProposalStatus>): PropagationSession {
  const ids = [...session.selected].filter((id) => statuses.get(id) === "pending");
  if (ids.length === 0) return session;
  const selected = new Set(session.selected);
  for (const id of ids) selected.delete(id);
  return { ...session, selected, rejected: new Set([...session.rejected, ...ids]), lastRejected: new Set(ids) };
}

/**
 * Take back the last *Reject selected*: what it rejected and is still rejected
 * is pending again, and selected again one per picture where no other selected
 * pending proposal took the picture meanwhile.
 */
export function undoneRejection(
  session: PropagationSession,
  proposals: readonly PropagationProposal[],
  statuses: ReadonlyMap<string, ProposalStatus>,
): PropagationSession {
  const ids = [...session.lastRejected].filter((id) => session.rejected.has(id));
  const rejected = new Set(session.rejected);
  for (const id of ids) rejected.delete(id);
  const back = ids.filter((id) => statuses.get(id) === "rejected");
  return selectedToo({ ...session, rejected, lastRejected: NONE }, proposals, statuses, back);
}

/** Row `id` gained or lost the pointer or the focus; losing it leaves another row's alone. */
export function proposalAttention(session: PropagationSession, by: "pointed" | "focused", id: string, on: boolean): PropagationSession {
  if (on === (session[by] === id)) return session;
  return { ...session, [by]: on ? id : null };
}

/** No row is pointed at or focused any more. */
export function rowsLetGo(session: PropagationSession): PropagationSession {
  return session.pointed === null && session.focused === null ? session : { ...session, pointed: null, focused: null };
}

/** The proposals `ids` are stored: none is left to choose or to draw. */
export function proposalsStored(session: PropagationSession, ids: ReadonlySet<string>): PropagationSession {
  const kept = (id: string | null): string | null => (id !== null && ids.has(id) ? null : id);
  return {
    ...session,
    selected: new Set([...session.selected].filter((id) => !ids.has(id))),
    pointed: kept(session.pointed),
    focused: kept(session.focused),
  };
}

/** A pending proposal drawn over its frame while the reviewer weighs it. */
export interface PropagationPreview {
  readonly proposal: PropagationProposal;
  readonly labelClass: string;
  /** The row pointed at or focused, rather than only ticked. */
  readonly focused: boolean;
}

/**
 * The proposals to draw over the frame on screen: the pending ones ticked or
 * pointed at, on this picture, and only a box or a mask. Accepting, rejecting
 * or discarding takes a proposal off the list, because none of those is pending
 * and selected any more.
 */
export function propagationPreviews(input: {
  readonly set: PropagationProposalSet | null;
  readonly statuses: ReadonlyMap<string, ProposalStatus>;
  readonly selected: ReadonlySet<string>;
  readonly previewed: string | null;
  readonly assetId: string;
}): readonly PropagationPreview[] {
  const { set, selected, previewed } = input;
  if (set === null) return [];
  return set.proposals
    .filter((one) => one.asset_id === input.assetId && input.statuses.get(one.id) === "pending")
    .filter((one) => SEED_GEOMETRIES.has(one.geometry.type))
    .filter((one) => selected.has(one.id) || previewed === one.id)
    .map((proposal) => ({ proposal, labelClass: set.origin.label_class, focused: previewed === proposal.id }));
}

/** Why the chosen proposals cannot be sent together, or null. */
export function selectionProblem(chosen: readonly PropagationProposal[], jobAssets: ReadonlyMap<string, TimelineAsset>): string | null {
  const byAsset = new Map<string, number>();
  for (const one of chosen) {
    const other = byAsset.get(one.asset_id);
    if (other === one.position) return `${frameName(other, jobAssets.get(one.asset_id)?.index)} holds two proposals — keep one.`;
    if (other !== undefined) return `Source frames ${other} and ${one.position} show the same picture — keep one proposal there.`;
    byAsset.set(one.asset_id, one.position);
  }
  return null;
}

export function runInFlight(session: PropagationSession, run: SequenceRun | undefined, runError: Error | null): boolean {
  if (session.launch === null) return false;
  if (run === undefined) return runError === null;
  return run.state === "queued" || run.state === "running";
}

/**
 * Propagation's own sentence for a code whose product-wide one speaks of
 * tracking or a single picture, else the one vocabulary.
 */
export const PROPAGATION_PROSE: Readonly<Record<string, string>> = {
  SEQUENCE_SESSION_UNSUPPORTED:
    "This model cannot carry an object through a sequence — only the SAM 2.1 checkpoints admitted for propagation can. Choose one of those and run again.",
  PROPOSAL_STALE: "A keyframe, the schema or the model changed since this run — those proposals no longer stand. Propagate again.",
  PROPOSAL_MISMATCH: "These proposals no longer match what the run proposed. Propagate again.",
  STALE_WRITE: "A frame changed while the proposals were being stored. Accept again once the list has reread.",
  INVALID_SEQUENCE_RANGE: "The range must hold every keyframe, end on a frame of the sequence and span at most 300 frames.",
  INVALID_SEQUENCE_REQUEST: "Only a box or a mask, each named once, can seed propagation.",
  SEQUENCE_LIMIT_EXCEEDED: `At most ${MAX_SEEDS} keyframes seed one run.`,
  KEYFRAME_CLASS_MISMATCH: "The keyframes are of different classes — one run carries one object.",
  KEYFRAME_SOURCE_MISMATCH: "A keyframe belongs to another sequence than this one.",
  ASSET_NOT_JUDGED: "A keyframe's frame holds a model's labels nobody has judged — confirm or edit them first.",
  ANNOTATION_NOT_AT_OCCURRENCE: "A keyframe's object is no longer on its frame — choose the keyframes again.",
};

export function propagationRefusal(cause: unknown): string {
  return PROPAGATION_PROSE[asApiError(cause).code] ?? refusalProse(cause);
}

function codeProse(code: string | null): string {
  if (code === null) return "The server gave no reason.";
  return PROPAGATION_PROSE[code] ?? REFUSAL_PROSE[code] ?? `The server refused this (${code}).`;
}

export interface PropagationStanding {
  readonly tone: "working" | "done" | "error" | "cancelled";
  readonly text: string;
}

const plural = (count: number, one: string, many: string): string => `${count} ${count === 1 ? one : many}`;

/** What an undo did, truthfully: a proposal whose picture another selected proposal took is pending again, not selected. */
export function undoWords(again: number, left: number): string {
  const head = `Rejection undone — ${plural(again, "proposal", "proposals")} selected again`;
  if (left === 0) return `${head}.`;
  return `${head}; ${plural(left, "is", "are")} left pending because ${left === 1 ? "its picture already has" : "their pictures already have"} a chosen proposal.`;
}

/** Where a run stands, in words. */
export function propagationStanding(run: SequenceRun, cancelAsked: boolean): PropagationStanding {
  const of = run.done === null || run.total === null ? null : `${run.done} of ${run.total} frames answered`;
  switch (run.state) {
    case "queued":
      return { tone: "working", text: cancelAsked ? "Stopping before it starts…" : "Waiting to start…" };
    case "running":
      if (cancelAsked) return { tone: "working", text: `Stopping after the frame in hand${of === null ? "" : ` — ${of}`}…` };
      return { tone: "working", text: of === null ? "Counting the frames…" : `Propagating — ${of}…` };
    case "succeeded": {
      if ((run.proposals?.proposals.length ?? 0) === 0) return { tone: "done", text: "Done — the run proposed nothing. Nothing was written." };
      return { tone: "done", text: `Done — ${spreadWords(run.proposals?.proposals ?? [])}. Nothing is stored until you accept.` };
    }
    case "cancelled": {
      if (run.proposals === null) return { tone: "cancelled", text: "Cancelled before it started — nothing was proposed and nothing was written." };
      const count = run.proposals.proposals.length;
      if (count === 0) {
        return { tone: "cancelled", text: `Cancelled — nothing was proposed; ${plural(run.unanswered, "frame was", "frames were")} never asked. Nothing was written.` };
      }
      return {
        tone: "cancelled",
        text: `Cancelled — ${plural(count, "proposal", "proposals")} from the frames answered are kept for review; ${plural(run.unanswered, "frame was", "frames were")} never asked. Nothing was written.`,
      };
    }
    default:
      return { tone: "error", text: `The run failed — nothing was written. ${codeProse(run.error_code)}` };
  }
}

const STATUS_ORDER: readonly ProposalStatus[] = ["accepted", "stale", "pending", "rejected"];

/**
 * Each occurrence's mark: its proposals' status (accepted before stale before
 * pending before rejected), else a reviewed keyframe, else a gap where the run
 * reached and proposed nothing.
 */
export function sequenceMarks(input: {
  readonly occurrences: readonly FrameOccurrence[];
  readonly jobAssets: ReadonlyMap<string, TimelineAsset>;
  readonly set: PropagationProposalSet | null;
  readonly statuses: ReadonlyMap<string, ProposalStatus>;
}): ReadonlyMap<string, SequenceMark> {
  const marks = new Map<string, SequenceMark>();
  const atOccurrence = new Map<string, ProposalStatus[]>();
  for (const proposal of input.set?.proposals ?? []) {
    const status = input.statuses.get(proposal.id) ?? "pending";
    atOccurrence.set(proposal.occurrence_id, [...(atOccurrence.get(proposal.occurrence_id) ?? []), status]);
  }
  const reached = new Set<string>();
  if (input.set !== null) {
    const { origin } = input.set;
    const seeds = origin.seeds.map((one) => ({ occurrenceId: one.occurrence_id, assetId: one.asset_id, position: one.position }));
    for (const one of reachOf(input.occurrences, seeds, origin, origin.direction)) reached.add(one.id);
  }
  for (const occurrence of input.occurrences) {
    const statuses = atOccurrence.get(occurrence.id);
    const status = statuses === undefined ? undefined : STATUS_ORDER.find((one) => statuses.includes(one));
    if (status !== undefined) marks.set(occurrence.id, status);
    else if (isReviewedKeyframe(input.jobAssets.get(occurrence.asset_id))) marks.set(occurrence.id, "keyframe");
    else if (reached.has(occurrence.id)) marks.set(occurrence.id, "gap");
  }
  return marks;
}

/**
 * Where a proposal came from, beside its frame: its keyframe, named as
 * {@link frameNameIn} names it, and whether another keyframe answered nearer.
 */
export function proposalSource(proposal: PropagationProposal, seedName: string | null): string {
  const from = seedName === null ? "from a keyframe" : `from the keyframe on ${seedName}`;
  return proposal.rank === 0 ? from : `${from} · a nearer keyframe also answered`;
}

export function proposalWords(proposal: PropagationProposal, name: string, seedName: string | null): string {
  return `${name}, ${proposalSource(proposal, seedName)}`;
}

/** How many proposals on how many frames: a frame two keyframes reach holds two. */
export function spreadWords(proposals: readonly PropagationProposal[]): string {
  const frames = new Set(proposals.map((one) => one.occurrence_id)).size;
  return `${plural(proposals.length, "proposal", "proposals")} on ${plural(frames, "frame", "frames")}`;
}

export const ONE_PER_KEYFRAME = "A frame between two keyframes gets one proposal from each, so there are more proposals than frames.";

/**
 * The ids whose score is among the lowest quarter of this run's — relative to
 * the run, never a threshold, because the score is uncalibrated. Nothing is low
 * in a run under four proposals or one whose scores do not spread, and a score
 * that is not a finite number is left out of the run. Tied scores
 * are treated alike: a tie that would overfill the quarter is left out whole.
 */
export function lowForRun(all: readonly { readonly id: string; readonly confidence: number }[]): ReadonlySet<string> {
  const proposals = all.filter((one) => Number.isFinite(one.confidence));
  if (proposals.length < LOW_SCORE_MIN_PROPOSALS) return new Set();
  const scores = proposals.map((one) => one.confidence).sort((a, b) => a - b);
  // A spread of exactly 0.05 survives floating point: 0.95 - 0.9 is 0.04999….
  if (scores[scores.length - 1]! - scores[0]! < LOW_SCORE_MIN_SPREAD - 1e-9) return new Set();
  const quarter = Math.floor(scores.length / 4);
  const cutoff = scores[quarter - 1]!;
  const inclusive = scores.filter((one) => one <= cutoff).length <= quarter;
  return new Set(proposals.filter((one) => (inclusive ? one.confidence <= cutoff : one.confidence < cutoff)).map((one) => one.id));
}

/** The occurrences every proposal of which scores low for the run, for the timeline. */
export function lowOccurrences(set: PropagationProposalSet | null): ReadonlySet<string> {
  if (set === null) return new Set();
  const low = lowForRun(set.proposals);
  const high = new Set(set.proposals.filter((one) => !low.has(one.id)).map((one) => one.occurrence_id));
  return new Set(set.proposals.filter((one) => low.has(one.id) && !high.has(one.occurrence_id)).map((one) => one.occurrence_id));
}

/** What an acceptance stored, in words. */
export function propagationAcceptanceWords(result: SequenceAcceptance): string {
  const stored = result.written.length;
  if (stored === 0 && result.already_accepted > 0) {
    return `Nothing new was stored — ${result.already_accepted === 1 ? "it was" : `all ${result.already_accepted} were`} already accepted.`;
  }
  const parts = [stored === 0 ? "Nothing new was stored" : `Stored ${plural(stored, "label", "labels")}`];
  if (result.already_accepted > 0) parts.push(`${result.already_accepted} already accepted`);
  return `${parts.join(" · ")}.`;
}

export function originWords(origin: PropagationOrigin): string {
  const way = DIRECTIONS.find((one) => one.value === origin.direction)?.label ?? origin.direction;
  return `${origin.label_class} · source frames ${origin.start}–${origin.end} · ${way.toLowerCase()} · ${plural(origin.seeds.length, "keyframe", "keyframes")}`;
}

/** Each proposal's status: accepted or stale as the kernel reads it, else rejected where the reviewer said so, else pending. */
export function statusesOf(
  review: { readonly proposals: readonly { readonly proposal: { readonly id: string }; readonly status: ProposalStatus }[] } | undefined,
  proposals: readonly PropagationProposal[],
  rejected: ReadonlySet<string>,
): ReadonlyMap<string, ProposalStatus> {
  const read = new Map(review?.proposals.map((one) => [one.proposal.id, one.status]) ?? []);
  // The reviewer's own reject list wins over a review answered before it changed; only
  // the kernel's accepted and stale, which no reject can undo, stand over it.
  return new Map(
    proposals.map((one): [string, ProposalStatus] => {
      const status = read.get(one.id);
      if (status === "accepted" || status === "stale") return [one.id, status];
      return [one.id, rejected.has(one.id) ? "rejected" : "pending"];
    }),
  );
}

/**
 * The pending proposals among `pool`, one per picture: where a picture holds
 * several, the nearest keyframe's. In the list's order.
 */
export function pendingPerPicture(pool: readonly PropagationProposal[], statuses: ReadonlyMap<string, ProposalStatus>): readonly string[] {
  const best = new Map<string, PropagationProposal>();
  for (const proposal of pool) {
    if (statuses.get(proposal.id) !== "pending") continue;
    const held = best.get(proposal.asset_id);
    if (held === undefined || proposal.rank < held.rank) best.set(proposal.asset_id, proposal);
  }
  const chosen = new Set([...best.values()].map((one) => one.id));
  return pool.filter((one) => chosen.has(one.id)).map((one) => one.id);
}

/** The pending proposals at positions `start` to `end`, one per picture. */
export function pendingInFrames(
  proposals: readonly PropagationProposal[],
  statuses: ReadonlyMap<string, ProposalStatus>,
  range: SequenceRange,
): readonly string[] {
  return pendingPerPicture(
    proposals.filter((one) => one.position >= range.start && one.position <= range.end),
    statuses,
  );
}

/** The pending proposals one keyframe answered, one per picture. */
export function pendingFromKeyframe(
  proposals: readonly PropagationProposal[],
  statuses: ReadonlyMap<string, ProposalStatus>,
  seedOccurrenceId: string,
): readonly string[] {
  return pendingPerPicture(
    proposals.filter((one) => one.seed_occurrence_id === seedOccurrenceId),
    statuses,
  );
}

/** A range of frames typed to select by, or why it cannot be used yet. */
export function frameRange(start: string, end: string): SequenceRange | string {
  const first = wholeNumber(start);
  const last = wholeNumber(end);
  if (first === null || last === null) return "Type a first and a last source frame";
  if (first > last) return "The range ends before it starts";
  return { start: first, end: last };
}

/**
 * What accepting the selection would do, from the statuses the server's review
 * answered. Only pending proposals are sent; the selection keeps the rest so
 * the reviewer sees what became of them.
 */
export interface AcceptancePreview {
  /** The server's review has answered, so the statuses are its own. */
  readonly read: boolean;
  readonly sending: readonly PropagationProposal[];
  /** Positions of the sent proposals whose picture already holds labels in this job. */
  readonly holding: readonly number[];
  /** Why the sent proposals cannot go together, or null. */
  readonly conflict: string | null;
  /** Positions of selected proposals already stored: not sent again. */
  readonly accepted: readonly number[];
  /** Positions of selected proposals the review reads stale: not sent. */
  readonly stale: readonly number[];
}

export function acceptancePreview(input: {
  readonly proposals: readonly PropagationProposal[];
  readonly selected: ReadonlySet<string>;
  readonly statuses: ReadonlyMap<string, ProposalStatus>;
  readonly jobAssets: ReadonlyMap<string, TimelineAsset>;
  readonly read: boolean;
}): AcceptancePreview {
  const chosen = input.proposals.filter((one) => input.selected.has(one.id));
  const having = (status: ProposalStatus): PropagationProposal[] => chosen.filter((one) => input.statuses.get(one.id) === status);
  const sending = having("pending");
  return {
    read: input.read,
    sending,
    holding: sending.filter((one) => (input.jobAssets.get(one.asset_id)?.annotations ?? 0) > 0).map((one) => one.position),
    conflict: selectionProblem(sending, input.jobAssets),
    accepted: having("accepted").map((one) => one.position),
    stale: having("stale").map((one) => one.position),
  };
}

/** Why the selection cannot be accepted, or null. The conflict is the client applying the one-per-picture rule the server refuses by. */
export function acceptWithheld(preview: AcceptancePreview): string | null {
  if (preview.sending.length > 0) return preview.conflict;
  if (preview.stale.length > 0) return "The selected proposals went stale — propagate again for those frames";
  if (preview.accepted.length > 0) return "Every selected proposal is already stored — nothing to accept";
  return "Select the proposals to keep";
}

/** Source positions in words, consecutive ones as a span: `source frames 2–4, 7`. One alone is named by `nameAt`. */
export function positionsWords(positions: readonly number[], nameAt: (position: number) => string): string {
  const sorted = [...new Set(positions)].sort((a, b) => a - b);
  if (sorted.length === 1) return nameAt(sorted[0]!);
  const spans: string[] = [];
  for (let at = 0; at < sorted.length; ) {
    let to = at;
    while (to + 1 < sorted.length && sorted[to + 1] === sorted[to]! + 1) to += 1;
    spans.push(to === at ? `${sorted[at]}` : `${sorted[at]}–${sorted[to]}`);
    at = to + 1;
  }
  return `source frames ${spans.join(", ")}`;
}

export interface PreviewLine {
  readonly key: "holding" | "accepted" | "stale" | "unread";
  readonly tone: "plain" | "warning";
  readonly text: string;
}

/**
 * The preview's detail under its summary. While a conflict withholds the
 * acceptance nothing would be stored, so what storing would do is not said.
 */
export function previewLines(preview: AcceptancePreview, nameAt: (position: number) => string): readonly PreviewLine[] {
  const lines: PreviewLine[] = [];
  const storable = preview.conflict === null && preview.sending.length > 0;
  if (storable && preview.holding.length > 0) {
    lines.push({
      key: "holding",
      tone: "plain",
      text: `${capitalised(positionsWords(preview.holding, nameAt))} already ${preview.holding.length === 1 ? "holds" : "hold"} labels — each proposal is added beside them; nothing stored is changed.`,
    });
  }
  if (preview.accepted.length > 0) {
    lines.push({ key: "accepted", tone: "plain", text: `${capitalised(positionsWords(preview.accepted, nameAt))}: already accepted — not sent again.` });
  }
  if (preview.stale.length > 0) {
    lines.push({ key: "stale", tone: "warning", text: `${capitalised(positionsWords(preview.stale, nameAt))}: stale — not sent; propagate again for ${preview.stale.length === 1 ? "it" : "them"}.` });
  }
  if (storable && !preview.read) {
    lines.push({ key: "unread", tone: "warning", text: "Where each proposal stands is not read yet — the server judges each again when you accept." });
  }
  return lines;
}

/** The preview's one-line summary, the part read aloud when it changes: the conflict that withholds it, else what it stores. */
export function previewSummary(preview: AcceptancePreview, nameAt: (position: number) => string): string {
  if (preview.conflict !== null) return preview.conflict;
  if (preview.sending.length === 0) return "Nothing to store.";
  return `Stores ${plural(preview.sending.length, "label", "labels")} on ${positionsWords(preview.sending.map((one) => one.position), nameAt)}, all or none.`;
}

const capitalised = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);

/** Each stale reason the kernel names, in words; an unknown one falls back to `UNKNOWN_STALE_REASON`. */
export const STALE_REASON_WORDS: Readonly<Record<string, string>> = ({
  seed_edited: "a keyframe was edited since the run",
  seed_deleted: "a keyframe was deleted",
  seed_unjudged: "a keyframe's frame left the job, was skipped or is no longer judged",
  schema_changed: "the batch now pins another schema version",
  model_changed: "the run's connection is gone or runs another model or revision",
  range_changed: "the run's range lost an end or a keyframe",
  frame_changed: "this frame is gone or its picture changed",
  frame_settled: "this frame no longer takes a label",
  overtaken: "a label of the class confirmed since changes which keyframe reaches this frame",
  already_propagated: "this frame already holds a label propagated from these keyframes",
} satisfies Record<KnownMembers["ProposalStaleReason"], string>);

export const UNKNOWN_STALE_REASON = "something the run relied on changed";

export function staleReasonWords(reason: string): string {
  return Object.prototype.hasOwnProperty.call(STALE_REASON_WORDS, reason) ? STALE_REASON_WORDS[reason]! : UNKNOWN_STALE_REASON;
}

/** A stale proposal's reasons in one sentence, each said once in the order sent. */
export function staleSentence(reasons: readonly string[]): string {
  const words = [...new Set(reasons.map(staleReasonWords))];
  return `Stale: ${words.join("; ")}.`;
}

export const STALE_BESIDE_ACCEPTED = "Stale: another proposal for this picture was accepted, so this one stays a suggestion.";
export const STALE_CHANGED = `Stale: ${STALE_CAUSES} — propagate again for it.`;

/**
 * Why a proposal reads stale: the review's own reasons, in words. A review that
 * names none falls back to what the client can see — another proposal for the
 * picture accepted — and otherwise to every change the kernel checks.
 */
export function staleReason(
  proposal: PropagationProposal,
  proposals: readonly PropagationProposal[],
  statuses: ReadonlyMap<string, ProposalStatus>,
  reasons: readonly string[] = [],
): string | null {
  if (statuses.get(proposal.id) !== "stale") return null;
  if (reasons.length > 0) return staleSentence(reasons);
  const beside = proposals.some((one) => one.id !== proposal.id && one.asset_id === proposal.asset_id && statuses.get(one.id) === "accepted");
  return beside ? STALE_BESIDE_ACCEPTED : STALE_CHANGED;
}

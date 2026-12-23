/**
 * The track timeline, as plain data: one cell per occurrence of a sequence source.
 *
 * A cell is an occurrence, never an asset — identical bytes at two positions are
 * one asset at two occurrences and two cells, keyed by the occurrence. Whether a
 * frame may be written is read off the frame's own declaration, never derived
 * from its progress here.
 */

import { NEXT_TRACK_GAP, NEXT_TRACK_OBSERVATION, PREV_TRACK_GAP, PREV_TRACK_OBSERVATION } from "@visionset/annotator";
import { PROGRESS_LABEL } from "../screens/batchState";
import { formatScore } from "./reviewQueue";
import { trackStep, type FrameOccurrence, type Track, type TrackObservation } from "./trackQueries";

/** What the job says of one of its frames, as far as the timeline needs it. */
export interface TimelineAsset {
  /** Where the frame sits in the job's order. */
  readonly index: number;
  /** Why the frame cannot be written here, or null when it declares `annotate`. */
  readonly locked: string | null;
  readonly progress: string | null;
  /** How many labels the frame carries; a reviewed keyframe needs one. */
  readonly annotations?: number;
}

export function timelineAssetsOf(
  assets: readonly { readonly id: string; readonly progress?: string | null; readonly annotation_count?: number }[],
  lockedOf: (index: number) => string | null,
): Map<string, TimelineAsset> {
  return new Map(
    assets.map((one, index) => [one.id, { index, progress: one.progress ?? null, locked: lockedOf(index), annotations: one.annotation_count ?? 0 }]),
  );
}

/**
 * A frame named both ways a person meets it: as the editor counts the job's
 * frames, and by its position in the source. Where the job does not hold the
 * frame, only the source position is known, and it says so.
 */
export function frameName(position: number, jobIndex: number | null | undefined): string {
  return jobIndex == null ? `Source frame ${position}` : `Frame ${jobIndex + 1} · source ${position}`;
}

/** {@link frameName} inside a sentence. */
export function frameNameIn(position: number, jobIndex: number | null | undefined): string {
  const name = frameName(position, jobIndex);
  return name.charAt(0).toLowerCase() + name.slice(1);
}

/** {@link frameNameIn} by source position, for the frames of one source. */
export function frameNamer(
  frames: readonly { readonly position: number; readonly asset_id: string }[],
  jobAssets: ReadonlyMap<string, TimelineAsset>,
): (position: number) => string {
  return (position) => {
    const at = frames.find((one) => one.position === position);
    return frameNameIn(position, at === undefined ? undefined : jobAssets.get(at.asset_id)?.index);
  };
}

/** What one occurrence shows of keyframes and a propagation: icon and words, never a colour alone. */
export type SequenceMark = "keyframe" | "pending" | "accepted" | "stale" | "rejected" | "gap";

export const MARK_WORDS: Readonly<Record<SequenceMark, string>> = {
  keyframe: "reviewed keyframe",
  pending: "proposal pending",
  accepted: "proposal accepted",
  stale: "proposal stale",
  rejected: "proposal rejected",
  gap: "gap: reached, no proposal",
};

/**
 * A proposal's score in words, said the same on its row, its cell and in the
 * docs: a raw model score on a 0–1 scale, never a percent, because nothing on
 * the wire says it is calibrated.
 */
export function scoreWords(score: number): string {
  return `Model score ${formatScore(score)} of 1 — a raw model score, not a probability; it is not calibrated.`;
}

/** The short form, inside a cell's comma-separated words. */
export function scorePhrase(score: number): string {
  return `model score ${formatScore(score)} of 1, not a probability`;
}

export const LOW_FOR_RUN = "low for this run";

export const LOW_FOR_RUN_NOTE =
  "Among the lowest quarter of this run's scores — relative to this run only, not a fixed threshold.";

/** Fewer proposals than this carry no low marker: a quarter of three is no one. */
export const LOW_SCORE_MIN_PROPOSALS = 4;
/** Scores closer together than this read as one score, and nothing is low. */
export const LOW_SCORE_MIN_SPREAD = 0.05;

export const MARK_ORDER: readonly SequenceMark[] = ["keyframe", "pending", "accepted", "stale", "rejected", "gap"];

/** Everything a cell draws besides its mark. */
export type CellSign =
  | "progress"
  | "observed"
  | "gap"
  | "outside"
  | "outsideObserved"
  | "locked"
  | "current"
  | "missing"
  | "stop"
  | "ghost"
  | "low"
  | "range";

/**
 * Each sign's words in the legend and the help; a mark's are `MARK_WORDS`. A cell's
 * name says the same words, except that it names the frame's progress, the
 * proposal's score and the reason a frame is locked in place of the general ones.
 */
export const SIGN_WORDS: Readonly<Record<CellSign, string>> = {
  progress: "progress strip",
  observed: "on the track",
  gap: "not on the track",
  outside: "outside this job",
  outsideObserved: "on the track, outside this job",
  locked: "dimmed",
  current: "this frame",
  missing: "frames missing",
  stop: "run stopped: frame already has work",
  ghost: "proposed, not stored",
  low: `score ${LOW_FOR_RUN}`,
  range: "run range",
};

export type HelpSign = { readonly kind: "mark"; readonly mark: SequenceMark } | { readonly kind: "sign"; readonly sign: CellSign };

export interface HelpEntry {
  readonly sign: HelpSign;
  readonly words: string;
  readonly meaning: string;
}

export interface HelpGroup {
  readonly heading: string;
  readonly entries: readonly HelpEntry[];
}

/** What makes a proposal stale besides another accepted for its picture, as the kernel checks it. */
export const STALE_CAUSES =
  "a keyframe, this frame or a confirmed label changed since the run, the batch now pins another schema version, or the run's connection is gone or runs another model or revision";

const MARK_MEANING: Readonly<Record<SequenceMark, string>> = {
  keyframe:
    "Its labels are at a progress a person judged (annotated, in review or accepted); a box or mask label on it of the run's class can seed a propagation.",
  pending: "Propagation proposed a label here; it waits for you to accept or reject it.",
  accepted: "The proposal was accepted and is stored as a label.",
  stale: `The proposal can no longer be accepted: another proposal for this picture was accepted, or ${STALE_CAUSES}. Its row names each cause. After a keyframe correction, Repropagate affected frames asks those frames again; after a schema or model change, propose again.`,
  rejected: "You rejected the proposal, so it is never stored; its row can take the rejection back.",
  gap: "The propagation reached this frame but proposed nothing.",
};

const sign = (one: CellSign, meaning: string): HelpEntry => ({ sign: { kind: "sign", sign: one }, words: SIGN_WORDS[one], meaning });

/** What each sign of a timeline cell means, top to bottom. */
export const TIMELINE_HELP: readonly HelpGroup[] = [
  {
    heading: "Top strip",
    entries: [sign(
        "progress",
        "How far the frame has got in this job, in the tints of the progress dot but without its shape, so annotated and accepted share one; empty on another job's frame.",
      )],
  },
  {
    heading: "Cell",
    entries: [
      sign("observed", "The followed track has a label on this frame."),
      sign("gap", "The followed track has no label on this frame."),
      sign("outside", "Another job holds this frame, so it cannot be opened from here."),
      sign("outsideObserved", "Another job holds this frame, and the followed track has a label on it."),
      sign("locked", "This frame cannot be written here; the cell's name says why."),
      sign("current", "The frame on screen."),
      sign("missing", "The source holds no frames between this cell and the one before it."),
      sign(
        "stop",
        "The tracking run stopped at this frame because it already carries work, so neither it nor the rest of the range was asked.",
      ),
    ],
  },
  {
    heading: "Proposal bar",
    entries: [sign("ghost", "The previewed track proposal covers this frame; nothing is stored until it is accepted.")],
  },
  { heading: "Mark row", entries: MARK_ORDER.map((mark) => ({ sign: { kind: "mark", mark }, words: MARK_WORDS[mark], meaning: MARK_MEANING[mark] })) },
  {
    heading: "Score row",
    entries: [sign("low", "Every proposal on this frame is among the lowest quarter of this run's scores.")],
  },
  { heading: "Bottom line", entries: [sign("range", "The range in the tracking form, drawn once it holds a valid one, before any run as well as after.")] },
];

/** The rules the score signs rest on, said under the help's list. */
export const SCORE_RULES: readonly string[] = [
  "A score is the model's raw score from 0 to 1, not a probability; nothing says it is calibrated.",
  `“Low for this run” compares a score only with the other proposals of the same run; it is no fixed threshold. It needs at least ${LOW_SCORE_MIN_PROPOSALS} proposals whose highest and lowest scores are at least ${LOW_SCORE_MIN_SPREAD} apart, else nothing is marked.`,
  "Tied scores are never split: a tie at the lowest quarter's edge that would overfill it is left out whole, so 0.1, 0.1, 0.5 and 0.9 mark nothing.",
  "Low and stale are separate signs, so a stale proposal can also score low.",
];

/** A proposed box drawn over the timeline, distinct from anything stored. */
export interface GhostFrame {
  readonly occurrenceId: string;
  readonly confidence: number;
}

export type CellState = "observed" | "gap" | "outside";

export interface TimelineCell {
  readonly key: string;
  readonly occurrenceId: string;
  readonly position: number;
  readonly assetId: string;
  /** The frame's index in the job, or null when another job holds it. */
  readonly jobIndex: number | null;
  readonly state: CellState;
  /** The followed track observes this occurrence — said even where the frame is outside the job. */
  readonly observed: boolean;
  readonly locked: string | null;
  readonly progress: string | null;
  readonly current: boolean;
  /** Positions the source does not hold, between the previous cell and this one. */
  readonly missingBefore: number;
  /** The proposal previewed here, with its detector's confidence. */
  readonly ghost: GhostFrame | null;
  readonly inRange: boolean;
  /** The run stopped before this occurrence: its frame already carries work. */
  readonly stop: boolean;
  /** A reviewed keyframe, or what a propagation proposed here. */
  readonly mark: SequenceMark | null;
  /** What was proposed here scores low for its run. */
  readonly low: boolean;
}

export interface TimelineInput {
  readonly occurrences: readonly FrameOccurrence[];
  readonly track: Track | null;
  readonly jobAssets: ReadonlyMap<string, TimelineAsset>;
  readonly currentPosition: number | null;
  readonly ghost?: readonly GhostFrame[] | null;
  readonly range?: { readonly start: number; readonly end: number } | null;
  readonly stoppedAt?: number | null;
  readonly marks?: ReadonlyMap<string, SequenceMark> | null;
  /** Occurrences whose propagated proposals score low for their run. */
  readonly low?: ReadonlySet<string> | null;
}

export function byPosition<T extends { readonly position: number }>(items: readonly T[]): T[] {
  return [...items].sort((a, b) => a.position - b.position);
}

export function timelineCells(input: TimelineInput): readonly TimelineCell[] {
  const observed = new Set(input.track?.observations.map((one) => one.occurrence_id) ?? []);
  const ghosts = new Map((input.ghost ?? []).map((one) => [one.occurrenceId, one]));
  const range = input.range ?? null;
  let previous: number | null = null;
  return byPosition(input.occurrences).map((occurrence) => {
    const asset = input.jobAssets.get(occurrence.asset_id);
    const on = observed.has(occurrence.id);
    const missingBefore = previous === null ? 0 : Math.max(0, occurrence.position - previous - 1);
    previous = occurrence.position;
    return {
      key: occurrence.id,
      occurrenceId: occurrence.id,
      position: occurrence.position,
      assetId: occurrence.asset_id,
      jobIndex: asset?.index ?? null,
      state: asset === undefined ? "outside" : on ? "observed" : "gap",
      observed: on,
      locked: asset?.locked ?? null,
      progress: asset?.progress ?? null,
      current: occurrence.position === input.currentPosition,
      missingBefore,
      ghost: ghosts.get(occurrence.id) ?? null,
      inRange: range !== null && occurrence.position >= range.start && occurrence.position <= range.end,
      stop: input.stoppedAt != null && occurrence.position === input.stoppedAt,
      mark: input.marks?.get(occurrence.id) ?? null,
      low: input.low?.has(occurrence.id) === true,
    };
  });
}

/** What a cell says to a screen reader and in its tooltip. */
export function cellWords(cell: TimelineCell): string {
  const parts = [frameName(cell.position, cell.jobIndex)];
  if (cell.state === "outside") parts.push(cell.observed ? SIGN_WORDS.outsideObserved : SIGN_WORDS.outside);
  else parts.push(cell.observed ? SIGN_WORDS.observed : SIGN_WORDS.gap);
  if (cell.locked !== null) parts.push(cell.locked);
  else if (cell.progress !== null && cell.progress !== "unannotated" && cell.jobIndex !== null) parts.push(PROGRESS_LABEL[cell.progress] ?? cell.progress);
  if (cell.ghost !== null) parts.push(`proposed, ${scorePhrase(cell.ghost.confidence)}`);
  if (cell.mark !== null) parts.push(MARK_WORDS[cell.mark]);
  if (cell.low) parts.push(SIGN_WORDS.low);
  if (cell.stop) parts.push(SIGN_WORDS.stop);
  if (cell.current) parts.push(SIGN_WORDS.current);
  return parts.join(", ");
}

/**
 * A step to the nearest gap of the track in `direction` from `anchor`: an occurrence
 * the track does not observe, between its first and last observation, that this
 * job carries. Gaps outside the job are passed over and counted.
 */
export interface GapStep {
  readonly target: FrameOccurrence | null;
  readonly skipped: number;
}

export function gapStep(
  track: Track,
  occurrences: readonly FrameOccurrence[],
  anchor: number,
  direction: 1 | -1,
  inJob: ReadonlySet<string>,
): GapStep {
  const positions = track.observations.map((one) => one.position);
  if (positions.length < 2) return { target: null, skipped: 0 };
  const first = Math.min(...positions);
  const last = Math.max(...positions);
  const observed = new Set(track.observations.map((one) => one.occurrence_id));
  const ahead = occurrences
    .filter((one) => one.source_id === track.source_id && !observed.has(one.id))
    .filter((one) => one.position > first && one.position < last)
    .filter((one) => (direction === 1 ? one.position > anchor : one.position < anchor))
    .sort((a, b) => direction * (a.position - b.position));
  let skipped = 0;
  for (const one of ahead) {
    if (inJob.has(one.asset_id)) return { target: one, skipped };
    skipped += 1;
  }
  return { target: null, skipped };
}

export type TrackMoveKind = "prev-observation" | "next-observation" | "prev-gap" | "next-gap";

const MOVE_OF_ACTION: Readonly<Record<string, TrackMoveKind>> = {
  [PREV_TRACK_OBSERVATION]: "prev-observation",
  [NEXT_TRACK_OBSERVATION]: "next-observation",
  [PREV_TRACK_GAP]: "prev-gap",
  [NEXT_TRACK_GAP]: "next-gap",
};

export const trackMoveOfAction = (name: string): TrackMoveKind | undefined => MOVE_OF_ACTION[name];

/** Where a move along the followed track lands, and how many frames outside the job it passed. */
export interface TrackMove {
  readonly target: { readonly assetId: string; readonly position: number } | null;
  readonly skipped: number;
}

export function trackMove(
  kind: TrackMoveKind,
  track: Track,
  occurrences: readonly FrameOccurrence[],
  anchor: number | null,
  inJob: ReadonlySet<string>,
): TrackMove {
  const direction = kind === "prev-observation" || kind === "prev-gap" ? -1 : 1;
  const from = anchor ?? (direction === 1 ? Number.NEGATIVE_INFINITY : Number.POSITIVE_INFINITY);
  if (kind === "prev-observation" || kind === "next-observation") {
    const step = trackStep(track, from, direction, inJob);
    return { target: step.target === null ? null : { assetId: step.target.asset_id, position: step.target.position }, skipped: step.skipped };
  }
  const step = gapStep(track, occurrences, from, direction, inJob);
  return { target: step.target === null ? null : { assetId: step.target.asset_id, position: step.target.position }, skipped: step.skipped };
}

/** Why a move cannot be made, or null. */
export function trackMoveReason(kind: TrackMoveKind, move: TrackMove): string | null {
  if (move.target !== null) return null;
  const way = kind.startsWith("prev") ? "earlier" : "later";
  const what = kind.endsWith("gap") ? "gap" : "frame";
  if (move.skipped > 0) return `Every ${way} ${what} of this track is outside this job (${move.skipped})`;
  return kind.endsWith("gap") ? `No ${way} gap in this track` : `No ${way} frame on this track`;
}

/** The track before or after `currentId` in the list, wrapping; the first or last when none is followed. */
export function adjacentTrack(tracks: readonly Track[], currentId: string | null, direction: 1 | -1): Track | null {
  if (tracks.length === 0) return null;
  const at = currentId === null ? -1 : tracks.findIndex((one) => one.id === currentId);
  if (at === -1) return (direction === 1 ? tracks[0] : tracks[tracks.length - 1]) ?? null;
  if (tracks.length === 1) return null;
  return tracks[(at + direction + tracks.length) % tracks.length] ?? null;
}

/** What "reset from here" would remove, and what it leaves with why. */
export interface ResetPlan {
  readonly remove: readonly TrackObservation[];
  readonly kept: readonly { readonly observation: TrackObservation; readonly reason: string }[];
}

/**
 * The track's observations at `from` and after. One on a frame this job does not
 * carry, or that does not declare `annotate`, is kept and said — never removed
 * behind the reviewer's back.
 */
export function resetPlan(track: Track, from: number, jobAssets: ReadonlyMap<string, TimelineAsset>): ResetPlan {
  const remove: TrackObservation[] = [];
  const kept: { observation: TrackObservation; reason: string }[] = [];
  for (const observation of byPosition(track.observations)) {
    if (observation.position < from) continue;
    const asset = jobAssets.get(observation.asset_id);
    if (asset === undefined) kept.push({ observation, reason: "outside this job" });
    else if (asset.locked !== null) kept.push({ observation, reason: asset.locked });
    else remove.push(observation);
  }
  return { remove, kept };
}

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

/** A proposed box drawn over the timeline, distinct from anything stored. */
export interface GhostFrame {
  readonly occurrenceId: string;
  readonly confidence: number;
  /** Its score is among the lowest of the proposal it belongs to. */
  readonly low?: boolean;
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
    const ghost = ghosts.get(occurrence.id) ?? null;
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
      ghost,
      inRange: range !== null && occurrence.position >= range.start && occurrence.position <= range.end,
      stop: input.stoppedAt != null && occurrence.position === input.stoppedAt,
      mark: input.marks?.get(occurrence.id) ?? null,
      low: ghost?.low === true || input.low?.has(occurrence.id) === true,
    };
  });
}

/** What a cell says to a screen reader and in its tooltip. */
export function cellWords(cell: TimelineCell): string {
  const parts = [`Frame ${cell.position}`];
  if (cell.state === "outside") parts.push(cell.observed ? "on the track, outside this job" : "outside this job");
  else parts.push(cell.observed ? "on the track" : "not on the track");
  if (cell.locked !== null) parts.push(cell.locked);
  else if (cell.progress !== null && cell.progress !== "unannotated" && cell.jobIndex !== null) parts.push(PROGRESS_LABEL[cell.progress] ?? cell.progress);
  if (cell.ghost !== null) parts.push(`proposed, ${scorePhrase(cell.ghost.confidence)}`);
  if (cell.mark !== null) parts.push(MARK_WORDS[cell.mark]);
  if (cell.low) parts.push(`score ${LOW_FOR_RUN}`);
  if (cell.stop) parts.push("the run stopped here");
  if (cell.current) parts.push("this frame");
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

/**
 * A tracking run, as plain data: the form that asks for one, the range it covers,
 * the words for where it stands, and when what it proposed has gone stale.
 *
 * The bounds below are the kernel's (`kernel/domain/tracking.py`,
 * `server/models.py`), checked here only so a field can say what is wrong with
 * it; the server judges every request again and its refusal is what is shown.
 */

import { asApiError } from "../data/errors";
import { isUsable, type Connection } from "../data/inferenceQueries";
import { modelsFor, type OfferedEntry } from "../data/modelOffers";
import { jobFailureProse, refusalProse } from "../data/refusals";
import type { components } from "../generated/api";
import { PROGRESS_LABEL } from "../screens/batchState";
import { unavailableFor, type Unavailable } from "../screens/modelAvailability";
import { IDLE_PROPAGATION, type PropagationSession } from "./propagationModel";
import type { FrameOccurrence } from "./trackQueries";
import { byPosition } from "./trackTimelineModel";

export type TrackProposalSet = components["schemas"]["TrackProposalSetOut"];
export type TrackProposal = components["schemas"]["TrackProposalBody"];
export type TrackProposalOrigin = components["schemas"]["TrackProposalOriginBody"];
export type AssociationParameters = components["schemas"]["AssociationParametersBody"];

export const MAX_TRACKING_OCCURRENCES = 300;
export const MAX_ASSOCIATION_GAP = 30;
/** The prompt kinds a tracking run asks a detector with. */
export const TRACK_PROMPTS = ["text_detect", "class_list"] as const;
/** What a connection must offer to be tracked with: a `detect` offer answering in boxes. */
export const TRACKING_QUESTIONS = TRACK_PROMPTS.map((prompt) => ({ task: "detect", prompt, geometries: ["bbox"] }) as const);
export const MASK_PROPAGATION_UNAVAILABLE = "Prompted temporal mask propagation is not supported";

export const PROMPT_WORDS: Readonly<Record<string, string>> = {
  text_detect: "The schema's class names, as words",
  class_list: "The model's own class list",
};

export interface TrackingModels {
  readonly candidates: readonly Connection[];
  /** Detectors that would answer but cannot run now, with why. Models that never detect boxes are not listed. */
  readonly unavailable: readonly { readonly connection: Connection; readonly reason: Unavailable }[];
}

/** The connections a run can be launched with: a `detect` offer that answers in boxes, set up and usable. */
export function trackingModels(connections: readonly Connection[], catalog: readonly OfferedEntry[]): TrackingModels {
  const answering = new Set(TRACKING_QUESTIONS.flatMap((question) => modelsFor(connections, question)));
  const candidates = connections.filter((one) => answering.has(one) && isUsable(one));
  const chosen = new Set(candidates);
  const unavailable = connections.flatMap((connection) => {
    if (chosen.has(connection)) return [];
    const reason = unavailableFor(connection, TRACKING_QUESTIONS, catalog);
    return reason === null || reason.why === "wrong-offer" ? [] : [{ connection, reason }];
  });
  return { candidates, unavailable };
}

/** The prompt kinds this connection answers a tracking run with, in the server's order of preference. */
export function trackingPrompts(connection: Connection): readonly string[] {
  return TRACKING_QUESTIONS.filter((question) => modelsFor([connection], question).length > 0).map((question) => question.prompt);
}

export interface TrackRunForm {
  readonly start: string;
  readonly end: string;
  readonly connectionId: string | null;
  readonly prompt: string | null;
  readonly iou: string;
  readonly maxGap: string;
  readonly minLength: string;
  readonly minConfidence: string;
}

export const DEFAULT_TRACK_RUN_FORM: TrackRunForm = {
  start: "",
  end: "",
  connectionId: null,
  prompt: null,
  iou: "0.5",
  maxGap: "2",
  minLength: "1",
  minConfidence: "",
};

export interface TrackRange {
  readonly start: number;
  readonly end: number;
}

export type RangeCheck =
  | { readonly ok: true; readonly range: TrackRange; readonly count: number }
  | { readonly ok: false; readonly reason: string };

function wholeNumber(text: string): number | null {
  if (!/^\s*\d+\s*$/.test(text)) return null;
  return Number(text);
}

/** Whether `start`–`end` is a range one run may cover: both held positions, in order, at most 300 occurrences. */
export function checkRange(occurrences: readonly FrameOccurrence[], startText: string, endText: string): RangeCheck {
  const start = wholeNumber(startText);
  const end = wholeNumber(endText);
  if (start === null || end === null) return { ok: false, reason: "Choose a first and a last source frame — positions of this sequence." };
  if (start > end) return { ok: false, reason: "The range ends before it starts." };
  const held = new Set(occurrences.map((one) => one.position));
  for (const position of [start, end]) {
    if (!held.has(position)) return { ok: false, reason: `Source frame ${position} is not a position of this sequence.` };
  }
  const count = occurrences.filter((one) => one.position >= start && one.position <= end).length;
  if (count > MAX_TRACKING_OCCURRENCES) {
    return {
      ok: false,
      reason: `Source frames ${start}–${end} hold ${count} frames, and one run covers at most ${MAX_TRACKING_OCCURRENCES} — track a shorter range.`,
    };
  }
  return { ok: true, range: { start, end }, count };
}

/**
 * A range starting at `from`: to `end` when that still fits one run, else as far
 * as one run reaches. Re-running from a keyframe starts here.
 */
export function rangeFrom(occurrences: readonly FrameOccurrence[], from: number, end: number | null = null): TrackRange {
  const ahead = byPosition(occurrences).filter((one) => one.position >= from);
  const reach = ahead[Math.min(ahead.length, MAX_TRACKING_OCCURRENCES) - 1]?.position ?? from;
  return { start: from, end: end !== null && end >= from && end <= reach ? end : reach };
}

export type ParameterField = "iou" | "maxGap" | "minLength" | "minConfidence";

export type ParametersCheck =
  | { readonly ok: true; readonly association: AssociationParameters; readonly minimumConfidence: number | null }
  | { readonly ok: false; readonly errors: Partial<Record<ParameterField, string>> };

export function checkParameters(form: TrackRunForm): ParametersCheck {
  const errors: Partial<Record<ParameterField, string>> = {};
  const iou = Number(form.iou);
  if (form.iou.trim() === "" || !Number.isFinite(iou) || iou <= 0 || iou > 1) errors.iou = "More than 0, at most 1.";
  const maxGap = wholeNumber(form.maxGap);
  if (maxGap === null || maxGap > MAX_ASSOCIATION_GAP) errors.maxGap = `A whole number from 0 to ${MAX_ASSOCIATION_GAP}.`;
  const minLength = wholeNumber(form.minLength);
  if (minLength === null || minLength < 1 || minLength > MAX_TRACKING_OCCURRENCES) {
    errors.minLength = `A whole number from 1 to ${MAX_TRACKING_OCCURRENCES}.`;
  }
  let minimumConfidence: number | null = null;
  if (form.minConfidence.trim() !== "") {
    const value = Number(form.minConfidence);
    if (!Number.isFinite(value) || value < 0 || value > 1) errors.minConfidence = "A number from 0 to 1, or empty.";
    else minimumConfidence = value;
  }
  if (Object.keys(errors).length > 0) return { ok: false, errors };
  return {
    ok: true,
    association: { iou_threshold: iou, max_gap: maxGap ?? 0, minimum_track_length: minLength ?? 1 },
    minimumConfidence,
  };
}

/** What a run was launched against, kept to tell when its answer has gone stale. */
export interface TrackRunLaunch {
  readonly runId: string;
  readonly jobId: string;
  readonly sourceId: string;
  readonly range: TrackRange;
  readonly connectionId: string;
  readonly connectionName: string;
  readonly modelRevision: string;
  readonly schemaVersion: number | null;
}

/** What is on screen now, to hold a run's answer against. */
export interface TrackRunContext {
  readonly jobId: string;
  /** The sequence on screen. Another one only hides the run's answer; it does not make it stale. */
  readonly sourceId: string | null;
  readonly schemaVersion: number | null;
  /** The range the form names now, or null while it names none. */
  readonly range: TrackRange | null;
  /** The run's connection as the connections read has it now; undefined until read, null when gone. */
  readonly connection: { readonly modelRevision: string } | null | undefined;
}

/**
 * Why a run's proposals no longer stand, or null. The run's own `origin`, once
 * read, is what is compared; until then, what it was launched with.
 */
export function staleReason(launch: TrackRunLaunch, origin: TrackProposalOrigin | null, now: TrackRunContext): string | null {
  const ran = {
    jobId: origin?.job_id ?? launch.jobId,
    sourceId: origin?.source_id ?? launch.sourceId,
    start: origin?.start ?? launch.range.start,
    end: origin?.end ?? launch.range.end,
    revision: origin?.model_revision ?? launch.modelRevision,
    schemaVersion: origin?.schema_version ?? launch.schemaVersion,
  };
  if (ran.jobId !== now.jobId) return "This run belongs to another job.";
  if (now.schemaVersion !== null && ran.schemaVersion !== null && ran.schemaVersion !== now.schemaVersion) {
    return `The batch's schema moved from version ${ran.schemaVersion} to ${now.schemaVersion} since this run.`;
  }
  if (now.connection === null) return "The detector this run used is no longer set up here.";
  if (now.connection !== undefined && now.connection.modelRevision !== ran.revision) {
    return `The detector changed since this run — it is now at revision ${now.connection.modelRevision}.`;
  }
  const onRunSequence = now.sourceId === null || now.sourceId === ran.sourceId;
  if (onRunSequence && now.range !== null && (now.range.start !== ran.start || now.range.end !== ran.end)) {
    return `The range changed since this run, which tracked source frames ${ran.start}–${ran.end}.`;
  }
  return null;
}

/** Whether the run may still be working: launched and not yet read, or queued or running. */
export function runInFlight(launch: TrackRunLaunch | null, job: { readonly state: string } | undefined, jobError: Error | null): boolean {
  if (launch === null) return false;
  if (job === undefined) return jobError === null;
  return job.state === "queued" || job.state === "running";
}

export type TrackRunOutcome = { readonly tone: "error" | "done"; readonly text: string };

/**
 * The tracking session, held above the frame so a run, its answer and what the
 * reviewer chose survive stepping between frames.
 */
export interface TrackRunSession {
  readonly open: boolean;
  /** The position the timeline last opened, which tells a repeated frame's occurrences apart. */
  readonly at: number | null;
  readonly form: TrackRunForm;
  readonly launch: TrackRunLaunch | null;
  readonly launchRefusal: string | null;
  readonly selected: ReadonlySet<string>;
  readonly rejected: ReadonlySet<string>;
  /** Accepted, so stored: no longer offered. */
  readonly accepted: ReadonlySet<string>;
  readonly preview: string | null;
  /** Why the shown proposals were dropped; nothing is retried on its own. */
  readonly invalidated: string | null;
  readonly outcome: TrackRunOutcome | null;
  /** Propagation from keyframes, kept beside the tracking run so stepping keeps it too. */
  readonly propagation: PropagationSession;
}

const NONE: ReadonlySet<string> = new Set();

export const IDLE_TRACK_RUN: TrackRunSession = {
  open: false,
  at: null,
  form: DEFAULT_TRACK_RUN_FORM,
  launch: null,
  launchRefusal: null,
  selected: NONE,
  rejected: NONE,
  accepted: NONE,
  preview: null,
  invalidated: null,
  outcome: null,
  propagation: IDLE_PROPAGATION,
};

export function launched(session: TrackRunSession, launch: TrackRunLaunch): TrackRunSession {
  return { ...session, launch, launchRefusal: null, selected: NONE, rejected: NONE, accepted: NONE, preview: null, invalidated: null, outcome: null };
}

/** Forget the run and everything chosen of it. Nothing was written, so nothing is undone. */
export function discarded(session: TrackRunSession): TrackRunSession {
  return { ...session, launch: null, selected: NONE, rejected: NONE, accepted: NONE, preview: null, invalidated: null };
}

export function invalidated(session: TrackRunSession, reason: string): TrackRunSession {
  return { ...session, invalidated: reason, selected: NONE, preview: null };
}

export function toggled(session: TrackRunSession, id: string): TrackRunSession {
  const selected = new Set(session.selected);
  if (!selected.delete(id)) selected.add(id);
  return { ...session, selected };
}

/** Reject one proposal: it leaves the list and is never sent anywhere. */
export function rejectedOne(session: TrackRunSession, id: string): TrackRunSession {
  const selected = new Set(session.selected);
  selected.delete(id);
  return { ...session, rejected: new Set([...session.rejected, id]), selected, preview: session.preview === id ? null : session.preview };
}

export function acceptedSome(session: TrackRunSession, ids: readonly string[], outcome: TrackRunOutcome): TrackRunSession {
  const taken = new Set(ids);
  const selected = new Set([...session.selected].filter((id) => !taken.has(id)));
  return {
    ...session,
    accepted: new Set([...session.accepted, ...ids]),
    selected,
    preview: session.preview !== null && taken.has(session.preview) ? null : session.preview,
    outcome,
  };
}

export function shownProposals(set: TrackProposalSet, session: TrackRunSession): readonly TrackProposal[] {
  return set.tracks.filter((one) => !session.rejected.has(one.id) && !session.accepted.has(one.id));
}

/** What an acceptance stored, in words. */
export function acceptanceWords(result: { readonly tracks: readonly unknown[]; readonly annotations_written: number; readonly already_accepted: number }): string {
  const stored = result.tracks.length;
  const parts = [
    stored === 0 ? "Nothing new was stored" : `Stored ${stored} ${stored === 1 ? "track" : "tracks"} and ${result.annotations_written} ${result.annotations_written === 1 ? "box" : "boxes"}`,
  ];
  if (result.already_accepted > 0) parts.push(`${result.already_accepted} already accepted`);
  return `${parts.join(" · ")}.`;
}

/** The background job's state, in words. */
export interface RunStanding {
  readonly tone: "working" | "done" | "error" | "cancelled";
  readonly text: string;
}

export function runStanding(job: {
  readonly state: string;
  readonly processed: number;
  readonly total: number | null;
  readonly cancel_requested: boolean;
  readonly error: string | null;
  readonly error_code: string | null;
}): RunStanding {
  const of = job.total === null ? `${job.processed} frames` : `${job.processed} of ${job.total} frames`;
  switch (job.state) {
    case "queued":
      return { tone: "working", text: job.cancel_requested ? "Stopping before it starts…" : "Waiting to start…" };
    case "running":
      return { tone: "working", text: job.cancel_requested ? `Stopping after the frame in hand — ${of} asked so far…` : `Tracking — ${of} asked…` };
    case "succeeded":
      return { tone: "done", text: "Done." };
    case "cancelled":
      return { tone: "cancelled", text: "Cancelled — nothing was proposed and nothing was written." };
    default:
      return {
        tone: "error",
        text: `The run failed — nothing was written. ${trackRunJobFailure(job)}`,
      };
  }
}

/**
 * Tracking's own sentence for a code whose product-wide one speaks of a single
 * picture's proposals, else the one vocabulary.
 */
export const TRACK_RUN_PROSE: Readonly<Record<string, string>> = {
  PROPOSAL_STALE: "A frame, the schema or the detector changed since this run — these tracks are dropped. Run tracking again.",
  PROPOSAL_MISMATCH: "These tracks no longer match what the run proposed — they are dropped. Run tracking again.",
  TRACKING_MODE_UNSUPPORTED: MASK_PROPAGATION_UNAVAILABLE,
  TRACK_PROPOSALS_NOT_READY: "This run has no tracks to read — it is still running, or it failed or was cancelled.",
};

export function trackRunRefusal(cause: unknown): string {
  return TRACK_RUN_PROSE[asApiError(cause).code] ?? refusalProse(cause);
}

function trackRunJobFailure(job: { readonly error: string | null; readonly error_code: string | null }): string {
  const known = job.error_code === null ? undefined : TRACK_RUN_PROSE[job.error_code];
  return known ?? jobFailureProse(job, "The server gave no reason.");
}

/** An acceptance refusal that means the proposals themselves no longer stand. */
export function refusalInvalidates(cause: unknown): boolean {
  const code = asApiError(cause).code;
  return code === "PROPOSAL_STALE" || code === "PROPOSAL_MISMATCH";
}

/** Where the run stopped short of its range, and why, or null when it covered it. */
export function stopWords(set: Pick<TrackProposalSet, "stopped_at" | "stopped_progress" | "origin">, nameAt: (position: number) => string): string | null {
  if (set.stopped_at === null) return null;
  const progress = set.stopped_progress === null ? null : (PROGRESS_LABEL[set.stopped_progress] ?? set.stopped_progress);
  const why =
    progress === null || progress === "unannotated"
      ? "it already carries labels"
      : progress === "pre-labeled"
        ? "it holds a model's labels nobody has judged"
        : `it is ${progress}`;
  return `Stopped at ${nameAt(set.stopped_at)} of source frames ${set.origin.start}–${set.origin.end}: ${why}. A run never proposes over work somebody did or a model's unjudged labels — the frames from there on were not asked.`;
}

export function proposalWords(proposal: TrackProposal, nameAt: (position: number) => string): string {
  const positions = proposal.frames.map((one) => one.position);
  const count = proposal.frames.length;
  const span = count === 0 ? "" : count === 1 ? ` · ${nameAt(positions[0]!)}` : ` · source frames ${Math.min(...positions)}–${Math.max(...positions)}`;
  return `${proposal.label_class} · ${count} ${count === 1 ? "frame" : "frames"}${span}`;
}

/** The mean of the detector's confidences over a proposal's frames, as a whole percent. */
export function meanConfidence(proposal: TrackProposal): number | null {
  if (proposal.frames.length === 0) return null;
  const sum = proposal.frames.reduce((total, one) => total + one.confidence, 0);
  return Math.round((sum / proposal.frames.length) * 100);
}

export function parameterWords(origin: TrackProposalOrigin): string {
  const { parameters } = origin;
  return `${origin.algorithm} · overlap ≥ ${parameters.iou_threshold} · gap ≤ ${parameters.max_gap} · length ≥ ${parameters.minimum_track_length} · confidence ≥ ${origin.minimum_confidence}`;
}

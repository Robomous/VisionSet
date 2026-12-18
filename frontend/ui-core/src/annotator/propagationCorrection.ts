/**
 * What happens to a propagation after a person corrects it, as plain data: which
 * suggestions a correction invalidated and why, the explicit repropagation of
 * the frames it affected, the background jobs a sequence ran, and Accept as one
 * undoable editor step.
 *
 * Nothing here decides legality. The stale reasons are the review's, the
 * refresh's changes are the server's, and every undo or redo is judged again by
 * the server; the undo guard only refuses before a write could take a
 * correction back.
 */

import type { components } from "../generated/api";
import { REFUSAL_PROSE } from "../data/refusals";
import {
  PROPAGATION_PROSE,
  positionsWords,
  staleReasonWords,
  type PropagationOrigin,
  type PropagationProposal,
  type PropagationProposalSet,
  type PropagationSession,
  type ProposalStatus,
  type SequenceRun,
} from "./propagationModel";

export type StaleReason = components["schemas"]["ProposalStaleReason"];
export type StoredLabel = components["schemas"]["AnnotationOut"];
export type SequenceRefreshChanges = components["schemas"]["SequenceRefreshOut"];
type BackgroundJob = components["schemas"]["BackgroundJobOut"];

export function reasonsOf(
  review: { readonly proposals: readonly { readonly proposal: { readonly id: string }; readonly reasons?: readonly string[] }[] } | undefined,
): ReadonlyMap<string, readonly string[]> {
  return new Map((review?.proposals ?? []).map((one) => [one.proposal.id, one.reasons ?? []]));
}

export interface Invalidation {
  readonly count: number;
  /** Positions of the invalidated suggestions' frames. */
  readonly positions: readonly number[];
  /** Every distinct reason given, in words; empty when the review named none. */
  readonly reasons: readonly string[];
}

/** The suggestions the review reads stale, or null when none is. */
export function invalidationOf(
  proposals: readonly PropagationProposal[],
  statuses: ReadonlyMap<string, ProposalStatus>,
  reasons: ReadonlyMap<string, readonly string[]>,
): Invalidation | null {
  const stale = proposals.filter((one) => statuses.get(one.id) === "stale");
  if (stale.length === 0) return null;
  return {
    count: stale.length,
    positions: stale.map((one) => one.position),
    reasons: [...new Set(stale.flatMap((one) => (reasons.get(one.id) ?? []).map(staleReasonWords)))],
  };
}

export function invalidationWords(invalidation: Invalidation): string {
  const head = `${invalidation.count} ${invalidation.count === 1 ? "suggestion" : "suggestions"} invalidated`;
  return `${head} — ${positionsWords(invalidation.positions)}.`;
}

/** A refresh asked for: the run it corrects, and whether a cancel was asked. */
export interface PropagationRefreshLaunch {
  readonly runId: string;
  /** The run whose proposals were sent; the answer replaces only that run. */
  readonly fromRunId: string;
  readonly cancelAsked: boolean;
}

export const SEQUENCE_PROPOSAL_JOB = "annotation.sequence_proposal";
export const SEQUENCE_REFRESH_JOB = "annotation.sequence_refresh";

export interface KnownRun {
  readonly id: string;
  readonly sourceId: string;
}

/** The keyframes a refresh sends: those chosen in the form now, usable, of the run's class. */
export function refreshSeeds(
  listed: readonly { readonly key: string; readonly occurrenceId: string; readonly annotationId: string; readonly position: number; readonly labelClass: string; readonly unusable: string | null }[],
  chosen: { has(key: string): boolean },
  origin: PropagationOrigin,
): readonly { readonly occurrenceId: string; readonly annotationId: string; readonly position: number }[] {
  return listed
    .filter((one) => chosen.has(one.key) && one.unusable === null && one.labelClass === origin.label_class)
    .map((one) => ({ occurrenceId: one.occurrenceId, annotationId: one.annotationId, position: one.position }));
}

export const NO_REFRESH_SEEDS = "No keyframe of this object is chosen — choose one under Propagate from keyframes.";

/** Why Repropagate is withheld, or null. Never computes legality: the job's declaration is passed in. */
export function refreshWithheld(input: {
  readonly withheld: string | null;
  readonly accepting: boolean;
  readonly refreshing: boolean;
  readonly runWorking: boolean;
  readonly seeds: number;
}): string | null {
  if (input.withheld !== null) return input.withheld;
  if (input.refreshing) return "Repropagating — wait for it or cancel it";
  if (input.runWorking) return "A run is in progress";
  if (input.accepting) return "Accepting…";
  if (input.seeds === 0) return NO_REFRESH_SEEDS;
  return null;
}

const ACTIVE = new Set(["queued", "running"]);

export function refreshInFlight(refresh: PropagationRefreshLaunch | null, run: SequenceRun | undefined): boolean {
  if (refresh === null) return false;
  return run === undefined || ACTIVE.has(run.state);
}

const plural = (count: number, one: string, many: string): string => `${count} ${count === 1 ? one : many}`;

/** Where a refresh stands while it works. */
export function refreshStanding(run: SequenceRun | undefined, cancelAsked: boolean): string {
  if (run === undefined) return "Starting the repropagation…";
  const of = run.done === null || run.total === null ? null : `${run.done} of ${run.total} frames answered`;
  if (run.state === "queued") return cancelAsked ? "Stopping before it starts…" : "Repropagation waiting to start…";
  if (cancelAsked) return `Stopping after the frame in hand${of === null ? "" : ` — ${of}`}…`;
  return of === null ? "Repropagating the affected frames…" : `Repropagating the affected frames — ${of}…`;
}

function codeWords(code: string | null): string {
  if (code === null) return "The server gave no reason.";
  return PROPAGATION_PROSE[code] ?? REFUSAL_PROSE[code] ?? `The server refused this (${code}).`;
}

/** A refresh that settled without replacing the shown proposals, in words; null when it may replace them. */
export function refreshKeptWords(run: SequenceRun): string | null {
  if (run.state === "succeeded" && run.refresh !== null && run.proposals !== null) return null;
  if (run.state === "cancelled") return "Repropagation cancelled — the suggestions shown are kept as they were. Nothing was written.";
  if (run.error_code === "PROPOSAL_STALE") {
    return "A keyframe changed again while the repropagation ran — the suggestions shown are kept. Repropagate again once you are done correcting.";
  }
  return `The repropagation failed — the suggestions shown are kept. ${codeWords(run.error_code)}`;
}

export const REFRESH_OVERTAKEN = "Another run replaced the one this repropagation corrected — its answer is not shown.";

/**
 * Swap in a refresh's proposals: the reviewer's selection, rejections and last
 * bulk rejection follow each carried proposal to its new id, and anything
 * superseded or rerun is dropped.
 */
export function refreshedSession(session: PropagationSession, runId: string, changes: SequenceRefreshChanges, said: string): PropagationSession {
  const carried = new Map(changes.carried.map((one) => [one.old_id, one.new_id]));
  const follow = (ids: ReadonlySet<string>): ReadonlySet<string> =>
    new Set([...ids].flatMap((id) => {
      const next = carried.get(id);
      return next === undefined ? [] : [next];
    }));
  return {
    ...session,
    launch: session.launch === null ? null : { ...session.launch, runId },
    selected: follow(session.selected),
    rejected: follow(session.rejected),
    lastRejected: follow(session.lastRejected),
    refresh: null,
    cancelAsked: false,
    outcome: { tone: "done", text: said },
  };
}

/** What a refresh changed, in words, by frame. */
export function refreshDoneWords(changes: SequenceRefreshChanges, set: PropagationProposalSet, positionOf: (occurrenceId: string) => number | undefined): string {
  const affected = changes.affected.flatMap((id) => {
    const at = positionOf(id);
    return at === undefined ? [] : [at];
  });
  const fresh = set.proposals.filter((one) => changes.affected.includes(one.occurrence_id)).length;
  const head = affected.length === 0 ? "Repropagated — no frame was affected" : `Repropagated ${positionsWords(affected)}`;
  const parts = [`${plural(fresh, "new suggestion", "new suggestions")}`, `${plural(changes.carried.length, "kept as it was", "kept as they were")}`];
  if (changes.superseded.length > 0) parts.push(`${changes.superseded.length} replaced`);
  return `${head} — ${parts.join(" · ")}. Nothing is stored until you accept.`;
}

export type SequenceJobKind = "propagation" | "repropagation";

export interface SequenceJobRow {
  readonly id: string;
  readonly kind: SequenceJobKind;
  readonly state: BackgroundJob["state"];
  readonly words: string;
  readonly active: boolean;
  readonly cancelAsked: boolean;
}

export const JOB_STATE_WORDS: Readonly<Record<string, string>> = {
  queued: "queued",
  running: "running",
  succeeded: "done",
  failed: "failed",
  cancelled: "cancelled",
};

const KIND_OF: Readonly<Record<string, SequenceJobKind>> = {
  [SEQUENCE_PROPOSAL_JOB]: "propagation",
  [SEQUENCE_REFRESH_JOB]: "repropagation",
};

function record(value: unknown): Record<string, unknown> | null {
  return typeof value === "object" && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : null;
}

/** The job and source a settled run's result names, read defensively: a run still working carries none. */
function resultOrigin(job: BackgroundJob): { readonly jobId: unknown; readonly sourceId: unknown } | null {
  const result = record(job.result);
  const set = record(record(result?.["sequence_proposals"])?.["proposals"]) ?? record(record(record(result?.["sequence_refresh"])?.["refresh"])?.["proposals"]);
  const origin = record(set?.["origin"]);
  return origin === null ? null : { jobId: origin["job_id"], sourceId: origin["source_id"] };
}

/**
 * The propagation and repropagation jobs of this job's sequence, newest first:
 * every one this page started for the source, and every settled one whose
 * answer names this job and source.
 */
export function sequenceJobs(
  items: readonly BackgroundJob[],
  scope: { readonly jobId: string; readonly sourceId: string; readonly known: readonly KnownRun[] },
): readonly SequenceJobRow[] {
  const known = new Set(scope.known.filter((one) => one.sourceId === scope.sourceId).map((one) => one.id));
  return items.flatMap((job) => {
    const kind = KIND_OF[job.type];
    if (kind === undefined) return [];
    const origin = resultOrigin(job);
    const ours = known.has(job.id) || (origin !== null && origin.jobId === scope.jobId && origin.sourceId === scope.sourceId);
    if (!ours) return [];
    const active = ACTIVE.has(job.state);
    const progress = job.state === "running" && job.total !== null ? ` — ${job.processed} of ${job.total} frames` : "";
    const name = kind === "propagation" ? "Propagation" : "Repropagation";
    return [{ id: job.id, kind, state: job.state, active, cancelAsked: job.cancel_requested, words: `${name} · ${JOB_STATE_WORDS[job.state] ?? job.state}${progress}` }];
  });
}

/** One accepted propagation, as an editor step: what was sent and what the server stored. */
export interface AcceptStep {
  readonly key: string;
  readonly origin: PropagationOrigin;
  /** The proposals whose labels this acceptance wrote, sent again unchanged by a redo. */
  readonly proposals: readonly PropagationProposal[];
  /** The labels as the acceptance stored them; an undo removes exactly these, and only while each is unchanged. */
  readonly written: readonly StoredLabel[];
  /** A frame was edited after this step, so the keys step the frame's history instead. */
  readonly covered: boolean;
}

export interface AcceptHistory {
  readonly done: readonly AcceptStep[];
  readonly undone: readonly AcceptStep[];
  readonly pending: "undo" | "redo" | null;
  /** A frame was edited while the undo or redo was out, so it lands before that edit. */
  readonly editedDuring: boolean;
}

export const EMPTY_ACCEPT_HISTORY: AcceptHistory = { done: [], undone: [], pending: null, editedDuring: false };

/** A new acceptance: the last step, and the redo it replaces is gone. */
export function recordedAccept(history: AcceptHistory, step: Omit<AcceptStep, "covered">): AcceptHistory {
  if (step.written.length === 0) return history;
  return { ...history, done: [...history.done, { ...step, covered: false }], undone: [] };
}

function covered(done: readonly AcceptStep[]): readonly AcceptStep[] {
  const top = done.at(-1);
  return top === undefined || top.covered ? done : [...done.slice(0, -1), { ...top, covered: true }];
}

/**
 * A frame was edited: an acceptance before it is no longer the last step, and an
 * undone one cannot be redone. While an undo or redo is out the edit is noted
 * and applied when it lands, so the step in flight is never lost.
 */
export function frameEdited(history: AcceptHistory): AcceptHistory {
  if (history.pending !== null) return history.editedDuring ? history : { ...history, editedDuring: true };
  const done = covered(history.done);
  if (done === history.done && history.undone.length === 0) return history;
  return { ...history, done, undone: [] };
}

export function historyBegun(history: AcceptHistory, pending: "undo" | "redo"): AcceptHistory {
  return { ...history, pending, editedDuring: false };
}

export function historySettled(history: AcceptHistory): AcceptHistory {
  const settled = { ...history, pending: null, editedDuring: false };
  return history.editedDuring ? frameEdited(settled) : settled;
}

/** The acceptance `key` taken back: it moves to the redo side, unless a frame was edited after the undo began. */
export function undoneAccept(history: AcceptHistory, key: string): AcceptHistory {
  const step = history.done.find((one) => one.key === key);
  if (step === undefined) return historySettled(history);
  const done = history.done.filter((one) => one.key !== key);
  if (history.editedDuring) return { done: covered(done), undone: [], pending: null, editedDuring: false };
  return { done, undone: [...history.undone, { ...step, covered: false }], pending: null, editedDuring: false };
}

/** The undone acceptance `key` stored again, with what the server wrote this time; nothing written leaves no step. */
export function redoneAccept(history: AcceptHistory, key: string, written: readonly StoredLabel[]): AcceptHistory {
  const step = history.undone.find((one) => one.key === key);
  if (step === undefined) return historySettled(history);
  const undone = history.editedDuring ? [] : history.undone.filter((one) => one.key !== key);
  const done = written.length === 0 ? history.done : [...history.done, { ...step, written, covered: history.editedDuring }];
  return { done: history.editedDuring ? covered(done) : done, undone, pending: null, editedDuring: false };
}

/** The step the undo key takes back: the last acceptance, only while nothing was edited after it. */
export function keyUndo(history: AcceptHistory): AcceptStep | null {
  const top = history.done.at(-1);
  return top === undefined || top.covered || history.pending !== null ? null : top;
}

/** The step the redo key stores again: any edit after the undo clears it, so it is always the last step. */
export function keyRedo(history: AcceptHistory): AcceptStep | null {
  return history.pending !== null ? null : (history.undone.at(-1) ?? null);
}

/** The frames an acceptance wrote, in words. */
export function acceptStepWords(step: AcceptStep): string {
  const positions = new Map(step.proposals.map((one) => [one.id, one.position]));
  const at = step.written.flatMap((one) => {
    const position = positions.get(one.id);
    return position === undefined ? [] : [position];
  });
  return `${plural(step.written.length, "label", "labels")} on ${positionsWords(at)}`;
}

function projected(one: StoredLabel): string {
  return JSON.stringify([one.label_class, one.schema_version, one.geometry, one.attributes, one.provenance, one.model_ref, one.confidence]);
}

/**
 * Why an undo must not remove what the acceptance stored, or null when it may:
 * every label must still be there exactly as stored. A label edited or removed
 * since refuses the whole undo, so a correction is never deleted.
 */
export function undoGuard(step: AcceptStep, now: ReadonlyMap<string, StoredLabel>): string | null {
  const positions = new Map(step.proposals.map((one) => [one.id, one.position]));
  for (const stored of step.written) {
    const current = now.get(stored.id);
    const where = positions.get(stored.id);
    const frame = where === undefined ? "A label" : `Frame ${where}'s label`;
    if (current === undefined) return `${frame} was removed since the accept — nothing was removed.`;
    if (projected(current) !== projected(stored)) return `${frame} was edited since the accept — nothing was removed, so the correction stays.`;
  }
  return null;
}

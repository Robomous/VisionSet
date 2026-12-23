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
import { frameNameIn, frameNamer, type TimelineAsset } from "./trackTimelineModel";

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
  /** A reason a repropagation cannot answer — the kernel refuses a refresh for it — so only proposing again helps. */
  readonly proposeAgain: boolean;
}

/** Stale reasons that move the whole run, which the kernel refuses to refresh. */
const PROPOSE_AGAIN_REASONS: ReadonlySet<string> = new Set(["schema_changed", "model_changed"]);

/** The suggestions the review reads stale, or null when none is. */
export function invalidationOf(
  proposals: readonly PropagationProposal[],
  statuses: ReadonlyMap<string, ProposalStatus>,
  reasons: ReadonlyMap<string, readonly string[]>,
): Invalidation | null {
  const stale = proposals.filter((one) => statuses.get(one.id) === "stale");
  if (stale.length === 0) return null;
  const raw = stale.flatMap((one) => reasons.get(one.id) ?? []);
  return {
    count: stale.length,
    positions: stale.map((one) => one.position),
    reasons: [...new Set(raw.map(staleReasonWords))],
    proposeAgain: raw.some((one) => PROPOSE_AGAIN_REASONS.has(one)),
  };
}

export function invalidationWords(invalidation: Invalidation, nameAt: (position: number) => string): string {
  const head = `${invalidation.count} ${invalidation.count === 1 ? "suggestion" : "suggestions"} invalidated`;
  return `${head} — ${positionsWords(invalidation.positions, nameAt)}.`;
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

export interface RefreshSeed {
  readonly occurrenceId: string;
  readonly annotationId: string;
  readonly position: number;
  /** One of the run's own keyframes, or one added from the run's own track. */
  readonly from: "run" | "added";
}

/**
 * The keyframes a refresh sends: the run's own, by the annotation each named, so
 * the kernel reads each as it is now; then any keyframe chosen in the form that
 * is an observation of the run's own track — the followed track, when it holds
 * one of the run's seeds. The form never removes one of the run's, and a
 * keyframe of another object of the same class is never sent. A label accepted
 * from the run and edited since is added by the kernel, so it is not listed.
 */
export function refreshSeeds(
  origin: PropagationOrigin,
  track: { readonly observations: readonly { readonly occurrence_id: string; readonly annotation_id: string }[] } | null,
  listed: readonly { readonly key: string; readonly occurrenceId: string; readonly annotationId: string; readonly position: number; readonly labelClass: string; readonly unusable: string | null }[],
  chosen: { has(key: string): boolean },
): readonly RefreshSeed[] {
  const pair = (occurrenceId: string, annotationId: string): string => `${occurrenceId}|${annotationId}`;
  const own = origin.seeds.map((one): RefreshSeed => ({ occurrenceId: one.occurrence_id, annotationId: one.annotation_id, position: one.position, from: "run" }));
  const sent = new Set(own.map((one) => pair(one.occurrenceId, one.annotationId)));
  const runAnnotations = new Set(origin.seeds.map((one) => one.annotation_id));
  const onTrack = new Set(
    track !== null && track.observations.some((one) => runAnnotations.has(one.annotation_id))
      ? track.observations.map((one) => pair(one.occurrence_id, one.annotation_id))
      : [],
  );
  const added = listed.flatMap((one): RefreshSeed[] => {
    const key = pair(one.occurrenceId, one.annotationId);
    if (!chosen.has(one.key) || one.unusable !== null || one.labelClass !== origin.label_class || sent.has(key) || !onTrack.has(key)) return [];
    sent.add(key);
    return [{ occurrenceId: one.occurrenceId, annotationId: one.annotationId, position: one.position, from: "added" }];
  });
  return [...own, ...added].sort((a, b) => a.position - b.position);
}

/** The keyframes a refresh sends, in words, each frame named by `nameOf`. */
export function refreshSeedWords(seeds: readonly RefreshSeed[], nameOf: (seed: RefreshSeed) => string): string {
  const at = (from: RefreshSeed["from"]) => seeds.filter((one) => one.from === from).map(nameOf);
  const own = at("run");
  const added = at("added");
  const list = (names: readonly string[]) => `${names.length === 1 ? "keyframe" : "keyframes"} on ${names.join(", ")}`;
  const head = own.length === 0 ? "" : `the run's ${list(own)}`;
  const more = added.length === 0 ? "" : `${head === "" ? "" : " and "}${list(added)} added from its track`;
  return `From ${head}${more} as they are now, plus any label accepted from it that you edited since.`;
}

export const REFRESH_PROPOSE_AGAIN =
  "The batch's schema or the run's model changed, which repropagating cannot answer — propose again from Propagate from keyframes.";

export const REFRESH_HISTORY_PENDING = "An accept is being undone or redone — wait for it";

/** Why Repropagate is withheld, or null. Never computes legality: the job's declaration is passed in. */
export function refreshWithheld(input: {
  readonly withheld: string | null;
  readonly accepting: boolean;
  readonly refreshing: boolean;
  readonly runWorking: boolean;
  readonly historyPending: boolean;
  readonly proposeAgain: boolean;
  /** Where the read of the model connections stands: the run's own is needed to send through. */
  readonly connections: "reading" | "failed" | "read";
}): string | null {
  if (input.withheld !== null) return input.withheld;
  if (input.proposeAgain) return REFRESH_PROPOSE_AGAIN;
  if (input.refreshing) return "Repropagating — wait for it or cancel it";
  if (input.runWorking) return "A run is in progress";
  if (input.accepting) return "Accepting…";
  if (input.historyPending) return REFRESH_HISTORY_PENDING;
  if (input.connections === "reading") return "Reading the models set up here…";
  if (input.connections === "failed") return "The model connections could not be read. Reload the page to try again.";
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
  if (run.error_code === "PROPOSAL_STALE") return REFRESH_STALE;
  return `The repropagation failed — the suggestions shown are kept. ${codeWords(run.error_code)}`;
}

/** The run carries only the code, and the kernel raises it for a keyframe, the schema pin or the model alike. */
export const REFRESH_STALE =
  "Something the repropagation relied on changed while it ran — the suggestions shown are kept. Check why each is stale, then repropagate again or propose again.";

export const REFRESH_OVERTAKEN = "The run this repropagation corrected was replaced or discarded — its answer is not shown.";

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
    pointed: null,
    focused: null,
    refresh: null,
    cancelAsked: false,
    outcome: { tone: "done", text: said },
  };
}

/** What a refresh changed, in words, by frame. */
export function refreshDoneWords(
  changes: SequenceRefreshChanges,
  set: PropagationProposalSet,
  positionOf: (occurrenceId: string) => number | undefined,
  nameAt: (position: number) => string,
): string {
  const affected = changes.affected.flatMap((id) => {
    const at = positionOf(id);
    return at === undefined ? [] : [at];
  });
  const fresh = set.proposals.filter((one) => changes.affected.includes(one.occurrence_id)).length;
  const head = affected.length === 0 ? "Repropagated — no frame was affected" : `Repropagated ${positionsWords(affected, nameAt)}`;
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

/** A sequence run as the list keeps it: its result, which carries every proposal, is read for its origin and dropped. */
export interface SequenceJobRecord {
  readonly id: string;
  readonly type: string;
  readonly state: BackgroundJob["state"];
  readonly processed: number;
  readonly total: number | null;
  readonly cancel_requested: boolean;
  readonly origin: { readonly jobId: unknown; readonly sourceId: unknown } | null;
}

/** The workspace's background jobs cut to the sequence runs, without their results. */
export function sequenceJobRecords(items: readonly BackgroundJob[]): readonly SequenceJobRecord[] {
  return items.flatMap((job) =>
    KIND_OF[job.type] === undefined
      ? []
      : [{ id: job.id, type: job.type, state: job.state, processed: job.processed, total: job.total, cancel_requested: job.cancel_requested, origin: resultOrigin(job) }],
  );
}

/** Whether one of `watched` is still queued or running, so the list is worth reading again. */
export function watchedActive(records: readonly SequenceJobRecord[], watched: ReadonlySet<string>): boolean {
  return records.some((one) => watched.has(one.id) && ACTIVE.has(one.state));
}

/**
 * The propagation and repropagation jobs of this job's sequence, newest first:
 * every one this page started for the source, and every settled one whose
 * answer names this job and source.
 */
export function sequenceJobs(
  items: readonly SequenceJobRecord[],
  scope: { readonly jobId: string; readonly sourceId: string; readonly known: readonly KnownRun[] },
): readonly SequenceJobRow[] {
  const known = new Set(scope.known.filter((one) => one.sourceId === scope.sourceId).map((one) => one.id));
  return items.flatMap((job) => {
    const kind = KIND_OF[job.type];
    if (kind === undefined) return [];
    const origin = job.origin;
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

/** Where the page stands: its job and the sequences the open frame belongs to. */
export interface HistoryScope {
  readonly jobId: string;
  readonly sourceIds: readonly string[];
}

/** Whether `step` belongs to the job and one of the sequences open now; a step of another sequence is never acted on from here. */
export function inScope(step: AcceptStep | undefined, scope: HistoryScope): step is AcceptStep {
  return step !== undefined && step.origin.job_id === scope.jobId && scope.sourceIds.includes(step.origin.source_id);
}

/** The acceptance an undo takes back, whatever came after it: the last one, while it is of this scope. */
export function undoStepIn(history: AcceptHistory, scope: HistoryScope): AcceptStep | null {
  const top = history.done.at(-1);
  return inScope(top, scope) ? top : null;
}

/** The undone acceptance a redo stores again, while it is of this scope. */
export function redoStepIn(history: AcceptHistory, scope: HistoryScope): AcceptStep | null {
  const top = history.undone.at(-1);
  return inScope(top, scope) ? top : null;
}

/** The step the undo key takes back: the last acceptance of this scope, only while nothing was edited after it. */
export function keyUndo(history: AcceptHistory, scope: HistoryScope): AcceptStep | null {
  const top = undoStepIn(history, scope);
  return top === null || top.covered || history.pending !== null ? null : top;
}

/** The step the redo key stores again: any edit after the undo clears it, so it is always the last step. */
export function keyRedo(history: AcceptHistory, scope: HistoryScope): AcceptStep | null {
  return history.pending !== null ? null : redoStepIn(history, scope);
}

/** The frames an acceptance wrote, in words. */
export function acceptStepWords(step: AcceptStep, jobAssets: ReadonlyMap<string, TimelineAsset>): string {
  const positions = new Map(step.proposals.map((one) => [one.id, one.position]));
  const at = step.written.flatMap((one) => {
    const position = positions.get(one.id);
    return position === undefined ? [] : [position];
  });
  return `${plural(step.written.length, "label", "labels")} on ${positionsWords(at, frameNamer(step.proposals, jobAssets))}`;
}

function projected(one: StoredLabel): string {
  return JSON.stringify([one.label_class, one.schema_version, one.geometry, one.attributes, one.provenance, one.model_ref, one.confidence]);
}

/**
 * Why an undo must not remove what the acceptance stored, or null when it may:
 * every label must still be there exactly as stored. A label edited or removed
 * since refuses the whole undo, so a correction is never deleted.
 */
export function undoGuard(
  step: AcceptStep,
  now: ReadonlyMap<string, StoredLabel>,
  jobAssets: ReadonlyMap<string, TimelineAsset>,
): string | null {
  const positions = new Map(step.proposals.map((one) => [one.id, one.position]));
  for (const stored of step.written) {
    const current = now.get(stored.id);
    const where = positions.get(stored.id);
    const label = where === undefined ? "A label" : `The label on ${frameNameIn(where, jobAssets.get(stored.asset_id)?.index)}`;
    if (current === undefined) return `${label} was removed since the accept — nothing was removed.`;
    if (projected(current) !== projected(stored)) return `${label} was edited since the accept — nothing was removed, so the correction stays.`;
  }
  return null;
}

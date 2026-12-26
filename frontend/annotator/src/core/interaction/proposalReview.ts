/**
 * The automatic proposal review session: what a model proposed for one asset,
 * which of it a person has selected, rejected or filtered away — and none of it
 * in the document or in the command log.
 *
 * Beside `suggestion.ts` for the same reason: it is resolved by a server, not by
 * a pointer, and it produces no `Effect`. Accepting is the host's: it sends the
 * ids {@link acceptableIds} returns, and only those, to the accept route.
 *
 * Every answer is stamped with the serial of the ask that produced it and the
 * {@link ProposalContext} key it was asked under. An answer for an older serial
 * is dropped, and a context change ({@link reviewInvalidated}) clears what is shown, so
 * a slow answer can never paint proposals asked for another asset, model or task.
 */

import { geometryContains } from "../geometry/hitTest";
import { maskContains, type MaskCache } from "../mask/maskHit";
import type { Point, StoredGeometry } from "../types";

export type ProposalReviewStatus = "idle" | "asking" | "shown" | "none" | "refused";

/** Everything an answer depends on. A change to any member makes a shown answer stale. */
export interface ProposalContext {
  readonly jobId: string;
  readonly assetId: string;
  readonly schemaVersion: number;
  readonly connectionId: string;
  readonly modelRevision: string;
  readonly task: string | null;
  readonly segmenterConnectionId: string | null;
  readonly segmenterRevision: string | null;
}

export function proposalContextKey(context: ProposalContext): string {
  return JSON.stringify([
    context.jobId,
    context.assetId,
    context.schemaVersion,
    context.connectionId,
    context.modelRevision,
    context.task,
    context.segmenterConnectionId,
    context.segmenterRevision,
  ]);
}

export interface ReviewCandidate {
  /** The server's id for the proposal; the only identity it has. */
  readonly id: string;
  readonly labelClass: string;
  readonly label: string | null;
  readonly confidence: number;
  readonly maskConfidence: number | null;
  readonly task: string | null;
  readonly geometry: StoredGeometry;
  /** It restates a label the asset already holds, so only a selection by hand accepts it. */
  readonly alreadyLabeled: boolean;
}

/** One stage of the model run, in run order. */
export interface ReviewStage {
  readonly role: string;
  readonly modelId: string;
  readonly modelRevision: string;
  readonly runtime: string | null;
  readonly task: string | null;
  readonly prompt: string | null;
}

export interface ReviewProvenance {
  readonly modelRef: string;
  readonly modelId: string;
  readonly modelRevision: string;
  readonly runtime: string | null;
  readonly task: string | null;
  readonly prompt: string;
  /** Empty for a single model; the pipeline's stages otherwise, the last being the author. */
  readonly stages: readonly ReviewStage[];
}

export type ProposalKind = "automatic" | "composite" | "interactive";

/** The prompts a person gives by pointing; anything else was asked of the schema. */
const INTERACTIVE_PROMPTS: ReadonlySet<string> = new Set(["point_suggest", "box_suggest"]);

export function proposalKind(provenance: ReviewProvenance): ProposalKind {
  if (provenance.stages.length > 1) return "composite";
  return INTERACTIVE_PROMPTS.has(provenance.prompt) ? "interactive" : "automatic";
}

/** The stage that wrote the shapes: the last one of a pipeline, or the model itself. */
export function authorOf(provenance: ReviewProvenance): { readonly modelId: string; readonly modelRevision: string } {
  const last = provenance.stages.at(-1);
  return last ?? { modelId: provenance.modelId, modelRevision: provenance.modelRevision };
}

export interface ReviewFilters {
  /** `null` admits every class. */
  readonly classes: ReadonlySet<string> | null;
  /** `null` admits every task. */
  readonly tasks: ReadonlySet<string> | null;
  readonly minimumConfidence: number;
}

export const NO_FILTERS: ReviewFilters = { classes: null, tasks: null, minimumConfidence: 0 };

export interface ProposalReviewState {
  readonly key: string | null;
  readonly status: ProposalReviewStatus;
  readonly serial: number;
  /** Confidence-sorted, highest first. Rejected and accepted proposals are gone from here. */
  readonly candidates: readonly ReviewCandidate[];
  readonly selected: ReadonlySet<string>;
  readonly focused: string | null;
  readonly filters: ReviewFilters;
  readonly provenance: ReviewProvenance | null;
  /** How many were rejected in this answer. */
  readonly rejectedCount: number;
  /** Prose for the last refusal: the ask's when `refused`, an acceptance's while `shown`. */
  readonly refusal: string | null;
}

const NOTHING: ReadonlySet<string> = new Set();

export const IDLE_REVIEW: ProposalReviewState = {
  key: null,
  status: "idle",
  serial: 0,
  candidates: [],
  selected: NOTHING,
  focused: null,
  filters: NO_FILTERS,
  provenance: null,
  rejectedCount: 0,
  refusal: null,
};

function emptied(state: ProposalReviewState, status: ProposalReviewStatus): ProposalReviewState {
  return {
    ...state,
    status,
    candidates: [],
    selected: NOTHING,
    focused: null,
    filters: NO_FILTERS,
    provenance: null,
    rejectedCount: 0,
    refusal: null,
  };
}

/**
 * The context moved. Anything shown or in flight belonged to the old one, so it
 * is cleared and the serial moves on. Returns the state by identity when the key
 * is unchanged.
 */
export function reviewInvalidated(state: ProposalReviewState, key: string | null): ProposalReviewState {
  if (state.key === key) return state;
  return { ...emptied(state, "idle"), key, serial: state.serial + 1 };
}

/** A new ask under `key`. The answer must name the returned serial. */
export function askingReview(state: ProposalReviewState, key: string): ProposalReviewState {
  return { ...emptied(state, "asking"), key, serial: state.serial + 1 };
}

export interface ReviewAnswer {
  readonly provenance: ReviewProvenance;
  readonly candidates: readonly ReviewCandidate[];
}

function byConfidence(left: ReviewCandidate, right: ReviewCandidate): number {
  if (right.confidence !== left.confidence) return right.confidence - left.confidence;
  return left.id < right.id ? -1 : left.id > right.id ? 1 : 0;
}

/** The answer to the ask `serial`, under `key`. Anything else is late and dropped. */
export function answeredReview(
  state: ProposalReviewState,
  serial: number,
  key: string,
  answer: ReviewAnswer,
): ProposalReviewState {
  if (serial !== state.serial || key !== state.key || state.status !== "asking") return state;
  const unique = new Map<string, ReviewCandidate>();
  for (const candidate of answer.candidates) if (!unique.has(candidate.id)) unique.set(candidate.id, candidate);
  const candidates = [...unique.values()].sort(byConfidence);
  return {
    ...state,
    status: candidates.length === 0 ? "none" : "shown",
    candidates,
    selected: NOTHING,
    focused: candidates[0]?.id ?? null,
    provenance: answer.provenance,
    rejectedCount: 0,
    refusal: null,
  };
}

/** The ask `serial` was refused. A refusal for anything else is dropped. */
export function refusedReview(state: ProposalReviewState, serial: number, key: string, prose: string): ProposalReviewState {
  if (serial !== state.serial || key !== state.key || state.status !== "asking") return state;
  return { ...emptied(state, "refused"), refusal: prose };
}

/** An acceptance of the shown answer was refused: the candidates stay, with the reason. */
export function acceptRefused(state: ProposalReviewState, serial: number, prose: string): ProposalReviewState {
  if (serial !== state.serial || state.status !== "shown") return state;
  return { ...state, refusal: prose };
}

/** Escape: everything goes, nothing was written. The serial moves so an answer in flight is dropped. */
export function reviewDiscarded(state: ProposalReviewState): ProposalReviewState {
  return { ...emptied(state, "idle"), serial: state.serial + 1 };
}

function passes(filters: ReviewFilters, candidate: ReviewCandidate): boolean {
  if (filters.classes !== null && !filters.classes.has(candidate.labelClass)) return false;
  if (filters.tasks !== null && !filters.tasks.has(candidate.task ?? "")) return false;
  return candidate.confidence >= filters.minimumConfidence;
}

/** What the filters let through, highest confidence first. */
export function visibleProposals(state: ProposalReviewState): readonly ReviewCandidate[] {
  if (state.status !== "shown") return [];
  return state.candidates.filter((candidate) => passes(state.filters, candidate));
}

/** The visible candidates a bulk action reaches: a restated label is only ever chosen one at a time. */
function bulkProposals(state: ProposalReviewState): readonly ReviewCandidate[] {
  return visibleProposals(state).filter((candidate) => !candidate.alreadyLabeled);
}

export function isProposalVisible(state: ProposalReviewState, id: string): boolean {
  return visibleProposals(state).some((candidate) => candidate.id === id);
}

/** The classes, then the tasks, the answer holds, in candidate order — what the filter chips offer. */
export function proposalClasses(state: ProposalReviewState): readonly string[] {
  return [...new Set(state.candidates.map((candidate) => candidate.labelClass))];
}

export function proposalTasks(state: ProposalReviewState): readonly string[] {
  return [...new Set(state.candidates.flatMap((candidate) => (candidate.task === null ? [] : [candidate.task])))];
}

function keepFocus(state: ProposalReviewState): ProposalReviewState {
  const shown = visibleProposals(state);
  if (state.focused !== null && shown.some((candidate) => candidate.id === state.focused)) return state;
  return { ...state, focused: shown[0]?.id ?? null };
}

export function withReviewFilters(state: ProposalReviewState, filters: Partial<ReviewFilters>): ProposalReviewState {
  return keepFocus({ ...state, filters: { ...state.filters, ...filters } });
}

function withSelected(state: ProposalReviewState, selected: ReadonlySet<string>): ProposalReviewState {
  return { ...state, selected, refusal: null };
}

/** Select or let go of one visible candidate. */
export function proposalToggled(state: ProposalReviewState, id: string): ProposalReviewState {
  if (!isProposalVisible(state, id)) return state;
  const next = new Set(state.selected);
  if (next.has(id)) next.delete(id);
  else next.add(id);
  return { ...withSelected(state, next), focused: id };
}

/** Selects every visible candidate but those already labeled, and keeps what was selected. */
export function selectVisibleProposals(state: ProposalReviewState): ProposalReviewState {
  return withSelected(state, new Set([...state.selected, ...bulkProposals(state).map((candidate) => candidate.id)]));
}

export function clearProposalSelection(state: ProposalReviewState): ProposalReviewState {
  return withSelected(state, NOTHING);
}

/** Every visible candidate flips, but one already labeled is never selected; a hidden selection is left alone. */
export function invertProposalSelection(state: ProposalReviewState): ProposalReviewState {
  const next = new Set(state.selected);
  for (const candidate of visibleProposals(state)) {
    if (next.has(candidate.id)) next.delete(candidate.id);
    else if (!candidate.alreadyLabeled) next.add(candidate.id);
  }
  return withSelected(state, next);
}

/** Rejected: gone from the session, so no scope can ever send it. */
export function proposalRejected(state: ProposalReviewState, id: string): ProposalReviewState {
  const at = state.candidates.findIndex((candidate) => candidate.id === id);
  if (at < 0) return state;
  const shown = visibleProposals(state);
  const shownAt = shown.findIndex((candidate) => candidate.id === id);
  const neighbour = shown[shownAt + 1] ?? shown[shownAt - 1] ?? null;
  const selected = new Set(state.selected);
  selected.delete(id);
  const candidates = state.candidates.filter((candidate) => candidate.id !== id);
  return keepFocus({
    ...state,
    candidates,
    selected,
    focused: state.focused === id ? (neighbour?.id ?? null) : state.focused,
    rejectedCount: state.rejectedCount + 1,
    status: candidates.length === 0 ? "none" : state.status,
    refusal: null,
  });
}

/** Move the focus `delta` places through what is visible, stopping at either end. */
export function proposalFocusMoved(state: ProposalReviewState, delta: number): ProposalReviewState {
  const shown = visibleProposals(state);
  if (shown.length === 0) return state;
  const at = shown.findIndex((candidate) => candidate.id === state.focused);
  const next = at < 0 ? 0 : Math.min(Math.max(at + delta, 0), shown.length - 1);
  const focused = shown[next]!.id;
  return focused === state.focused ? state : { ...state, focused };
}

export function proposalFocusedOn(state: ProposalReviewState, id: string): ProposalReviewState {
  return isProposalVisible(state, id) ? { ...state, focused: id } : state;
}

export type AcceptScope = "selected" | "shown";

/**
 * The ids an acceptance in this scope sends: the visible selection, or every
 * visible candidate not already labeled. A selected candidate a filter hides is not sent, and a
 * rejected one cannot be, because it is no longer a candidate.
 */
export function acceptableIds(state: ProposalReviewState, scope: AcceptScope): readonly string[] {
  const reached =
    scope === "shown"
      ? bulkProposals(state)
      : visibleProposals(state).filter((candidate) => state.selected.has(candidate.id));
  return reached.map((candidate) => candidate.id);
}

/** These were stored: they leave the session, and an empty session is idle. */
export function acceptedReview(state: ProposalReviewState, serial: number, ids: readonly string[]): ProposalReviewState {
  if (serial !== state.serial) return state;
  const gone = new Set(ids);
  const candidates = state.candidates.filter((candidate) => !gone.has(candidate.id));
  if (candidates.length === 0) return { ...emptied(state, "idle"), serial: state.serial + 1 };
  const selected = new Set([...state.selected].filter((id) => !gone.has(id)));
  return keepFocus({ ...state, candidates, selected, refusal: null });
}

/** A keypoint set is reached anywhere inside the box its labelled joints span, grown by the tolerance. */
function keypointsContain(points: readonly Point[], at: Point, tolerance: number): boolean {
  if (points.length === 0) return false;
  const xs = points.map((point) => point[0]);
  const ys = points.map((point) => point[1]);
  return (
    at[0] >= Math.min(...xs) - tolerance &&
    at[0] <= Math.max(...xs) + tolerance &&
    at[1] >= Math.min(...ys) - tolerance &&
    at[1] <= Math.max(...ys) + tolerance
  );
}

export function candidateContains(
  geometry: StoredGeometry,
  at: Point,
  tolerance: number,
  masks?: MaskCache,
): boolean {
  switch (geometry.type) {
    case "mask":
      return maskContains(geometry, at, masks);
    case "keypoints":
      return keypointsContain(geometry.points, at, tolerance);
    case "polyline_3d":
    case "cuboid_3d":
      return false;
    default:
      return geometryContains(geometry, at, tolerance);
  }
}

/** The visible candidate under `at`, the least confident first since it is drawn on top. */
export function candidateAt(
  state: ProposalReviewState,
  at: Point,
  tolerance: number,
  masks?: MaskCache,
): string | null {
  const shown = visibleProposals(state);
  for (let index = shown.length - 1; index >= 0; index -= 1) {
    const candidate = shown[index]!;
    if (candidateContains(candidate.geometry, at, tolerance, masks)) return candidate.id;
  }
  return null;
}

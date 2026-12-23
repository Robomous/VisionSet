/**
 * Accept as one undoable editor step. The page holds it, beside the frame's
 * own history, so the keys, the tool strip and the review's *Undo accept* all
 * step the same record.
 *
 * An undo saves the frame first, reads the accepted labels back, and removes
 * them through the page's own delete path only when every one is still exactly
 * as the acceptance stored it; otherwise it is refused whole, so a correction
 * is never deleted. A redo sends the same proposals through the same atomic
 * acceptance, which the server may refuse as stale. While either is out the
 * page takes no edits (`historyHold`), so nothing can be written between the
 * read-back and the delete.
 *
 * Each step belongs to the job and sequence its run was made on; the keys and
 * the buttons act on it only while the open frame is in that sequence.
 */

import { ACCEPT_REDO_BINDINGS, ACCEPT_UNDO_BINDINGS, type Binding } from "@visionset/annotator";
import { createContext, useCallback, useEffect, useLayoutEffect, useRef, type Dispatch, type SetStateAction } from "react";

import { useApiClient } from "../data/VisionSetDataProvider";
import { unwrap } from "../data/errors";
import { refusalProse } from "../data/refusals";
import { checkListAssetAnnotations } from "../generated/checks";
import { useSaveAnnotations } from "./jobQueries";
import {
  type AcceptHistory,
  acceptStepWords,
  frameEdited,
  historyBegun,
  historySettled,
  keyRedo,
  keyUndo,
  redoneAccept,
  redoStepIn,
  undoGuard,
  undoneAccept,
  undoStepIn,
  type AcceptStep,
  type HistoryScope,
  type StoredLabel,
} from "./propagationCorrection";
import { propagationAcceptanceWords, propagationRefusal, proposalsStored, type PropagationOutcome, type PropagationSession } from "./propagationModel";
import { useAcceptSequenceProposals } from "./propagationQueries";
import type { TimelineAsset } from "./trackTimelineModel";

export type HistoryPlace = "keys" | "review";

export const EDITED_DURING = "the frame was left or edited before the labels could be removed — nothing was removed.";

/** Why the open frame takes no edits while an accept is undone or redone, or null when none is out. */
export function historyHold(history: AcceptHistory): string | null {
  if (history.pending === "undo") return "Undoing the accept — this frame takes no edits until it is done.";
  if (history.pending === "redo") return "Redoing the accept — this frame takes no edits until it is done.";
  return null;
}

/** How many frames an undo reads back at once. */
export const READ_BACK_CONCURRENCY = 4;

/** `run` over every item, at most `limit` at a time, answers in the items' order. */
export async function boundedAll<T, R>(items: readonly T[], limit: number, run: (item: T) => Promise<R>): Promise<R[]> {
  const answers: R[] = new Array<R>(items.length);
  let next = 0;
  async function worker(): Promise<void> {
    while (next < items.length) {
      const at = next;
      next += 1;
      answers[at] = await run(items[at]!);
    }
  }
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, worker));
  return answers;
}

/**
 * The key overrides for an accepted propagation: `mod+z` while it is the last
 * step taken, else `mod+shift+z` while an undone one can be stored again, else
 * none, so the keys keep the frame's own undo and redo.
 */
export function acceptHistoryBindings(history: AcceptHistory, withheld: string | null, scope: HistoryScope): readonly Binding[] | undefined {
  if (history.pending !== null) return PENDING_BINDINGS;
  if (withheld !== null) return undefined;
  if (keyUndo(history, scope) !== null) return ACCEPT_UNDO_BINDINGS;
  if (keyRedo(history, scope) !== null) return ACCEPT_REDO_BINDINGS;
  return undefined;
}

/** While an undo or redo is out the keys stay with it, so a second press never steps the frame's own history under it. */
export const PENDING_BINDINGS: readonly Binding[] = [...ACCEPT_UNDO_BINDINGS, ...ACCEPT_REDO_BINDINGS];

export interface PropagationHistoryHandle {
  /** The acceptance an undo takes back, whatever came after it. */
  readonly undoStep: AcceptStep | null;
  readonly redoStep: AcceptStep | null;
  /** The acceptance is the last step taken, so the undo key takes it back. */
  readonly keyUndo: boolean;
  readonly keyRedo: boolean;
  /** Why neither may run now, or null. */
  readonly withheld: string | null;
  readonly pending: "undo" | "redo" | null;
  /** The frames a step wrote, in words. */
  readonly words: (step: AcceptStep) => string;
  readonly undo: (place: HistoryPlace) => void;
  readonly redo: (place: HistoryPlace) => void;
}

export const PropagationHistoryContext = createContext<PropagationHistoryHandle | null>(null);

export interface PropagationHistoryInput {
  readonly jobId: string;
  readonly batchId: string;
  readonly session: PropagationSession;
  readonly onSession: Dispatch<SetStateAction<PropagationSession>>;
  /** Why the job takes no writes from propagation now, from its own declaration, or null. */
  readonly withheld: string | null;
  readonly saveThen: (then: () => void, failed?: () => void) => void;
  /** The undone labels left the server: drop them from the frame on screen. */
  readonly forget: (ids: readonly string[]) => void;
  /** The job and the open frame's sequences: a step of another is neither shown nor taken back. */
  readonly scope: HistoryScope;
  /** The job's frames, so a refusal names one as the editor counts it too. */
  readonly jobAssets: ReadonlyMap<string, TimelineAsset>;
}

export function usePropagationHistory({ jobId, batchId, session, onSession, withheld, saveThen, forget, scope, jobAssets }: PropagationHistoryInput): PropagationHistoryHandle {
  const client = useApiClient();
  const remove = useSaveAnnotations(jobId, undefined);
  const accept = useAcceptSequenceProposals(jobId, batchId);
  const inFlight = useRef(false);
  const latest = useRef(session.history);
  useLayoutEffect(() => {
    latest.current = session.history;
  });
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const { history } = session;
  const pending = history.pending ?? (inFlight.current ? "undo" : null);
  const reason = withheld ?? (pending === "undo" ? "Undoing the accept…" : pending === "redo" ? "Redoing the accept…" : null);

  function said(place: HistoryPlace, outcome: PropagationOutcome): (now: PropagationSession) => PropagationSession {
    return (now) => (place === "keys" ? { ...now, historyNotice: outcome } : { ...now, outcome, historyNotice: null });
  }

  function begin(place: HistoryPlace, which: "undo" | "redo"): boolean {
    if (inFlight.current || history.pending !== null) return false;
    if (withheld !== null) {
      const verb = which === "undo" ? "Undo refused — nothing was removed." : "Redo refused — nothing was stored.";
      onSession(said(place, { tone: "error", text: `${verb} ${withheld}` }));
      return false;
    }
    inFlight.current = true;
    latest.current = historyBegun(latest.current, which);
    onSession((now) => ({ ...now, history: historyBegun(now.history, which), outcome: place === "review" ? null : now.outcome, historyNotice: null }));
    return true;
  }

  function settle(update: (now: PropagationSession) => PropagationSession): void {
    inFlight.current = false;
    onSession(update);
  }

  async function readBack(step: AcceptStep): Promise<ReadonlyMap<string, StoredLabel>> {
    const assets = [...new Set(step.written.map((one) => one.asset_id))];
    const pages = await boundedAll(assets, READ_BACK_CONCURRENCY, async (assetId) =>
      unwrap(
        await client.GET("/jobs/{job_id}/assets/{asset_id}/annotations", { params: { path: { job_id: jobId, asset_id: assetId } } }),
        checkListAssetAnnotations,
      ).items,
    );
    return new Map(pages.flat().map((one) => [one.id, one]));
  }

  const undoStep = undoStepIn(history, scope);
  const redoStep = redoStepIn(history, scope);

  function undo(place: HistoryPlace): void {
    const step = undoStep;
    if (step === null || !begin(place, "undo")) return;
    const refused = (text: string) => settle((now) => said(place, { tone: "error", text: `Undo refused — ${text}` })({ ...now, history: historySettled(now.history) }));
    saveThen(
      () =>
        void readBack(step)
          .then(async (now) => {
            const guard = undoGuard(step, now, jobAssets);
            if (guard !== null) return refused(guard);
            if (!mounted.current || latest.current.editedDuring) return refused(EDITED_DURING);
            const ids = step.written.map((one) => one.id);
            await remove.mutateAsync({ created: [], updated: [], deleted: ids });
            if (mounted.current) forget(ids);
            settle((later) =>
              said(place, { tone: "done", text: `Accept undone — removed ${acceptStepWords(step, jobAssets)}. Redo stores them again.` })({
                ...later,
                history: undoneAccept(later.history, step.key),
              }),
            );
          })
          .catch((cause: unknown) => refused(`nothing was removed. ${refusalProse(cause)}`)),
      () => settle((now) => ({ ...now, history: historySettled(now.history) })),
    );
  }

  function redo(place: HistoryPlace): void {
    const step = redoStep;
    if (step === null || !begin(place, "redo")) return;
    saveThen(
      () =>
        void accept.mutateAsync({ origin: step.origin, proposals: step.proposals }).then(
          (result) =>
            settle((now) =>
              said(place, { tone: "done", text: `Accept redone — ${propagationAcceptanceWords(result)}` })({
                ...proposalsStored(now, new Set(step.proposals.map((one) => one.id))),
                history: redoneAccept(now.history, step.key, result.written),
              }),
            ),
          (cause: unknown) =>
            settle((now) =>
              said(place, { tone: "error", text: `Redo refused — nothing was stored. ${propagationRefusal(cause)}` })({
                ...now,
                history: historySettled(now.history),
              }),
            ),
        ),
      () => settle((now) => ({ ...now, history: historySettled(now.history) })),
    );
  }

  return {
    undoStep,
    redoStep,
    keyUndo: keyUndo(history, scope) !== null && reason === null,
    keyRedo: keyRedo(history, scope) !== null && reason === null,
    withheld: reason,
    pending,
    words: (step) => acceptStepWords(step, jobAssets),
    undo,
    redo,
  };
}

interface Edited {
  subscribe(listener: () => void): () => void;
  readonly document: unknown;
}

/**
 * Mark an acceptance as no longer the last step once a frame's document is
 * edited — a command, an undo or a redo of the frame's own history. A store
 * replaced by a fresh read is not an edit, so the acceptance's own labels
 * arriving on this frame leave it the last step.
 */
export function useFrameEdits(
  stores: { readonly store: Edited; readonly masks: Edited | null; readonly poses: Edited | null; readonly scan: Edited | null },
  session: PropagationSession,
  onSession: Dispatch<SetStateAction<PropagationSession>>,
): void {
  const latest = useRef(session.history);
  useLayoutEffect(() => {
    latest.current = session.history;
  });
  const mark = useCallback(() => {
    const now = latest.current;
    if (frameEdited(now) === now) return;
    onSession((later) => {
      const history = frameEdited(later.history);
      return history === later.history ? later : { ...later, history };
    });
  }, [onSession]);
  const { store, masks, poses, scan } = stores;
  useEffect(() => {
    const unsubscribes = [store, masks, poses, scan].flatMap((one) => {
      if (one === null) return [];
      let seen = one.document;
      return [
        one.subscribe(() => {
          if (one.document === seen) return;
          seen = one.document;
          mark();
        }),
      ];
    });
    return () => {
      for (const unsubscribe of unsubscribes) unsubscribe();
    };
  }, [mark, store, masks, poses, scan]);
}

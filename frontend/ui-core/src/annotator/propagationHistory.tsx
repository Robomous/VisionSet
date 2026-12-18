/**
 * Accept as one undoable editor step. The page holds it, beside the frame's
 * own history, so the keys, the tool strip and the review's *Undo accept* all
 * step the same record.
 *
 * An undo saves the frame first, reads the accepted labels back, and removes
 * them through the page's own delete path only when every one is still exactly
 * as the acceptance stored it; otherwise it is refused whole, so a correction
 * is never deleted. A redo sends the same proposals through the same atomic
 * acceptance, which the server may refuse as stale.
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
  undoGuard,
  undoneAccept,
  type AcceptStep,
  type StoredLabel,
} from "./propagationCorrection";
import { propagationAcceptanceWords, propagationRefusal, type PropagationOutcome, type PropagationSession } from "./propagationModel";
import { useAcceptSequenceProposals } from "./propagationQueries";

export type HistoryPlace = "keys" | "review";

export const EDITED_DURING = "a frame was edited or left while the undo ran — nothing was removed, so the edit stays.";

/**
 * The key overrides for an accepted propagation: `mod+z` while it is the last
 * step taken, else `mod+shift+z` while an undone one can be stored again, else
 * none, so the keys keep the frame's own undo and redo.
 */
export function acceptHistoryBindings(history: AcceptHistory, withheld: string | null): readonly Binding[] | undefined {
  if (history.pending !== null) return PENDING_BINDINGS;
  if (withheld !== null) return undefined;
  if (keyUndo(history) !== null) return ACCEPT_UNDO_BINDINGS;
  if (keyRedo(history) !== null) return ACCEPT_REDO_BINDINGS;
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
}

export function usePropagationHistory({ jobId, batchId, session, onSession, withheld, saveThen, forget }: PropagationHistoryInput): PropagationHistoryHandle {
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
    const pages = await Promise.all(
      assets.map(async (assetId) =>
        unwrap(
          await client.GET("/jobs/{job_id}/assets/{asset_id}/annotations", { params: { path: { job_id: jobId, asset_id: assetId } } }),
          checkListAssetAnnotations,
        ).items,
      ),
    );
    return new Map(pages.flat().map((one) => [one.id, one]));
  }

  function undo(place: HistoryPlace): void {
    const step = history.done.at(-1);
    if (step === undefined || !begin(place, "undo")) return;
    const refused = (text: string) => settle((now) => said(place, { tone: "error", text: `Undo refused — ${text}` })({ ...now, history: historySettled(now.history) }));
    saveThen(
      () =>
        void readBack(step)
          .then(async (now) => {
            const guard = undoGuard(step, now);
            if (guard !== null) return refused(guard);
            if (!mounted.current || latest.current.editedDuring) return refused(EDITED_DURING);
            const ids = step.written.map((one) => one.id);
            await remove.mutateAsync({ created: [], updated: [], deleted: ids });
            if (mounted.current) forget(ids);
            settle((later) =>
              said(place, { tone: "done", text: `Accept undone — removed ${acceptStepWords(step)}. Redo stores them again.` })({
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
    const step = history.undone.at(-1);
    if (step === undefined || !begin(place, "redo")) return;
    saveThen(
      () =>
        void accept.mutateAsync({ origin: step.origin, proposals: step.proposals }).then(
          (result) =>
            settle((now) =>
              said(place, { tone: "done", text: `Accept redone — ${propagationAcceptanceWords(result)}` })({
                ...now,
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

  const undoStep = history.done.at(-1) ?? null;
  const redoStep = history.undone.at(-1) ?? null;
  return {
    undoStep,
    redoStep,
    keyUndo: keyUndo(history) !== null && reason === null,
    keyRedo: keyRedo(history) !== null && reason === null,
    withheld: reason,
    pending,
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

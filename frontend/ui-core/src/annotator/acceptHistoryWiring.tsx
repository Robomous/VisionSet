/** The annotation page's wiring of an accepted propagation's undo and redo: keys, hold banner and notice. */

import { ACCEPT_REDO, ACCEPT_UNDO } from "@visionset/annotator";
import { Loader2, TriangleAlert, Undo2 } from "lucide-react";
import { useCallback, useEffect, useMemo, type Dispatch, type SetStateAction } from "react";

import { JOB_ACTION, declares, type JobAction } from "../data/capabilities";
import type { OpenMember } from "../generated/api.js";
import { EditorNotice } from "./EditorNotice";
import { acceptHistoryBindings, useFrameEdits, type PropagationHistoryHandle } from "./propagationHistory";
import type { PropagationOutcome, PropagationSession } from "./propagationModel";
import type { TrackRunSession } from "./trackRunModel";

type Edited = Parameters<typeof useFrameEdits>[0];

export interface AcceptHistoryKeysInput {
  readonly jobId: string;
  readonly jobActions: readonly OpenMember<JobAction>[];
  readonly frameOccurrences: readonly { readonly source_id: string }[] | undefined;
  readonly propagation: PropagationSession;
  readonly onTrackRun: Dispatch<SetStateAction<TrackRunSession>>;
  readonly stores: Edited;
}

export function useAcceptHistoryKeys({ jobId, jobActions, frameOccurrences, propagation, onTrackRun, stores }: AcceptHistoryKeysInput) {
  // An accepted propagation is undone or redone only from a frame of its own job and sequence.
  const scope = useMemo(
    () => ({ jobId, sourceIds: [...new Set((frameOccurrences ?? []).map((one) => one.source_id))] }),
    [jobId, frameOccurrences],
  );
  // No action declares propagation. `pre_label` is the job's declaration for an unattended
  // model run into it — open batch, unfinished job — the two job-wide gates propagation
  // has; whether each frame takes a proposal is the server's to judge.
  const withheld = declares({ allowed_actions: jobActions }, JOB_ACTION.preLabel)
    ? null
    : "This job is finished or its batch is not open for annotation.";
  const setPropagation: Dispatch<SetStateAction<PropagationSession>> = useCallback(
    (update) => onTrackRun((now) => ({ ...now, propagation: typeof update === "function" ? update(now.propagation) : update })),
    [onTrackRun],
  );
  useFrameEdits(stores, propagation, setPropagation);
  // An accepted propagation is a step of its own: the keys take it back only while it is the last one.
  const keys = acceptHistoryBindings(propagation.history, withheld, scope);
  // What the last undo or redo of an accept said belongs to the frame it was said on, as every editor notice does.
  useEffect(() => {
    setPropagation((now) => (now.historyNotice === null || now.history.pending !== null ? now : { ...now, historyNotice: null }));
  }, [setPropagation]);
  return { scope, withheld, setPropagation, keys };
}

export function acceptHostAction(name: string, history: PropagationHistoryHandle): boolean {
  if (name === ACCEPT_UNDO) history.undo("keys");
  else if (name === ACCEPT_REDO) history.redo("keys");
  else return false;
  return true;
}

export function AcceptHoldBanner({ hold }: { readonly hold: string }) {
  return (
    <p
      role="status"
      className="flex shrink-0 items-center gap-2 border-b border-border bg-muted px-3 py-1.5 text-xs text-muted-foreground"
      data-testid="accept-hold-banner"
    >
      <Loader2 className="size-3.5 shrink-0 animate-spin motion-reduce:animate-none" aria-hidden="true" />
      {hold}
    </p>
  );
}

export function AcceptHistoryNotice({ notice }: { readonly notice: PropagationOutcome }) {
  return (
    <EditorNotice
      testId="accept-history-notice"
      tone={notice.tone === "error" ? "warn" : "calm"}
      icon={notice.tone === "error" ? <TriangleAlert className="size-4" /> : <Undo2 className="size-4" />}
    >
      {notice.text}
    </EditorNotice>
  );
}

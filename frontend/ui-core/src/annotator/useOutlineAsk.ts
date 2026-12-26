/**
 * Detect and outline's ask, for the suggest session it was made from.
 *
 * Local edits are saved before the model is asked, as the Proposals section does:
 * the server marks the outlines that restate a stored label, so it has to hold
 * what the page shows. An ask still waiting on that save is dropped when its
 * session moves on or the page leaves the frame.
 */

import { answered, cleared, refused, type Answer, type SuggestionState } from "@visionset/annotator";
import { useEffect, useRef, useState, type Dispatch, type RefObject, type SetStateAction } from "react";

import { useProposeOutlines, type ProposalSet } from "../data/inferenceQueries";
import { refusalProse } from "../data/refusals";
import type { ClearedConnectionId } from "../data/remoteSend";

export interface OutlineAskOptions {
  readonly jobId: string;
  readonly assetId: string;
  readonly session: SuggestionState | null;
  readonly setSession: Dispatch<SetStateAction<SuggestionState | null>>;
  /** The page's save-first step, read when an ask starts. */
  readonly commit: RefObject<(() => Promise<void>) | null>;
  readonly read: (set: ProposalSet) => Answer;
}

export interface OutlineAsk {
  /** The session ask that Detect and outline made, and its answer once it lands. */
  readonly ask: { readonly serial: number; readonly set: ProposalSet | null } | null;
  readonly send: (
    next: SuggestionState,
    labelClass: string,
    detectorId: ClearedConnectionId,
    segmenterId: ClearedConnectionId,
  ) => void;
  /** Drops an ask still waiting on its save: leaving the frame waits on that same save. */
  readonly dropUnsent: () => void;
}

export function useOutlineAsk({ jobId, assetId, session, setSession, commit, read }: OutlineAskOptions): OutlineAsk {
  const proposeOutlines = useProposeOutlines();
  const [ask, setAsk] = useState<OutlineAsk["ask"]>(null);
  const unsent = useRef<number | null>(null);

  useEffect(() => {
    if (session?.serial !== unsent.current) unsent.current = null;
  }, [session]);

  function send(
    next: SuggestionState,
    labelClass: string,
    detectorId: ClearedConnectionId,
    segmenterId: ClearedConnectionId,
  ): void {
    const asked = next.serial;
    setSession(next);
    setAsk({ serial: asked, set: null });
    unsent.current = asked;
    const saveFirst = commit.current ?? (() => Promise.resolve());
    saveFirst()
      .then(() => {
        if (unsent.current !== asked) return null;
        unsent.current = null;
        return proposeOutlines.mutateAsync({ jobId, assetId, detectorId, segmenterId, labelClass });
      })
      .then(
        (set) => {
          if (set === null) return;
          setAsk((live) => (live?.serial === asked ? { serial: asked, set } : live));
          setSession((live) => (live === null ? live : answered(live, asked, read(set))));
        },
        (error: unknown) => {
          setSession((live) => (live === null ? live : refused(live, asked, refusalProse(error))));
        },
      );
  }

  function dropUnsent(): void {
    const asked = unsent.current;
    if (asked === null) return;
    unsent.current = null;
    setSession((live) => (live?.serial === asked ? cleared(live) : live));
  }

  return { ask, send, dropUnsent };
}

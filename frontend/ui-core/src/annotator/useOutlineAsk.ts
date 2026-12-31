/** Detect and outline's ask, and the answer Accept sends back to the server. */

import type { SuggestionState } from "@visionset/annotator";
import { useState } from "react";

import { useProposeOutlines, type ProposalSet } from "../data/inferenceQueries";
import type { ClearedConnectionId } from "../data/remoteSend";
import { readProposals } from "./suggestAnswers";
import type { SuggestAsk } from "./useSuggestAsk";

export interface OutlineAsk {
  /** The session ask that Detect and outline made, and its answer once it lands. */
  readonly ask: { readonly serial: number; readonly set: ProposalSet | null } | null;
  readonly send: (
    next: SuggestionState,
    labelClass: string,
    minimumConfidence: number,
    detectorId: ClearedConnectionId,
    segmenterId: ClearedConnectionId,
  ) => void;
}

export function useOutlineAsk(jobId: string, assetId: string, asks: SuggestAsk): OutlineAsk {
  const proposeOutlines = useProposeOutlines();
  const [ask, setAsk] = useState<OutlineAsk["ask"]>(null);

  function send(
    next: SuggestionState,
    labelClass: string,
    minimumConfidence: number,
    detectorId: ClearedConnectionId,
    segmenterId: ClearedConnectionId,
  ): void {
    const asked = next.serial;
    setAsk({ serial: asked, set: null });
    asks.send(next, {
      request: () => proposeOutlines.mutateAsync({ jobId, assetId, detectorId, segmenterId, labelClass, minimumConfidence }),
      read: (set) => {
        setAsk((live) => (live?.serial === asked ? { serial: asked, set } : live));
        return readProposals(set);
      },
      saveFirst: true,
    });
  }

  return { ask, send };
}

/**
 * What a tracking run proposed, for a person to keep or drop. A proposal is
 * previewed on the timeline as a dashed row of its own, never as a stored track;
 * rejecting or discarding sends nothing; only Accept writes, all or none.
 */

import { Alert, AlertDescription, Badge, Button, Checkbox, cn } from "@robomous/ui-core";
import { Eye, X } from "lucide-react";
import type { Dispatch, JSX, SetStateAction } from "react";

import { Withheld } from "./Withheld";
import {
  discarded,
  meanConfidence,
  parameterWords,
  proposalWords,
  rejectedOne,
  shownProposals,
  stopWords,
  toggled,
  type TrackProposal,
  type TrackProposalSet,
  type TrackRunSession,
} from "./trackRunModel";

export interface TrackProposalReviewProps {
  readonly set: TrackProposalSet;
  /** A frame of the sequence, named by its source position. */
  readonly nameAt: (position: number) => string;
  readonly session: TrackRunSession;
  readonly onSession: Dispatch<SetStateAction<TrackRunSession>>;
  /** Why accepting is withheld here, or null. */
  readonly withheld: string | null;
  readonly accepting: boolean;
  readonly onAccept: (proposals: readonly TrackProposal[]) => void;
}

export function TrackProposalReview({ set, nameAt, session, onSession, withheld, accepting, onAccept }: TrackProposalReviewProps): JSX.Element {
  const shown = shownProposals(set, session);
  const chosen = shown.filter((one) => session.selected.has(one.id));
  const stop = stopWords(set, nameAt);
  const { origin } = set;
  const acceptReason = withheld ?? (accepting ? "Accepting…" : chosen.length === 0 ? "Select the tracks to keep" : null);

  return (
    <section className="flex flex-col gap-2" aria-label="Proposed tracks" data-testid="track-proposals">
      <div className="flex flex-col gap-0.5 rounded-md border border-border px-2 py-1.5 text-xs" data-testid="track-proposal-provenance">
        <span className="break-words">
          {origin.model_id} @ {origin.model_revision}
          {origin.runtime === null ? "" : ` · ${origin.runtime}`} · {origin.prompt}
        </span>
        <span className="break-words text-muted-foreground" data-testid="track-proposal-parameters">
          {parameterWords(origin)}
        </span>
        <span className="text-muted-foreground">
          Source frames {origin.start}–{origin.end} · {set.frames_run} asked · {set.detections_unlinked} boxes left unlinked
          {set.detections_discarded > 0 ? ` · ${set.detections_discarded} discarded` : ""}
          {set.detections_out_of_bounds > 0 ? ` · ${set.detections_out_of_bounds} outside the picture` : ""}
        </span>
      </div>

      {stop !== null && (
        <Alert data-testid="track-proposal-stop">
          <AlertDescription className="text-xs">{stop}</AlertDescription>
        </Alert>
      )}

      {shown.length === 0 ? (
        <p className="text-xs text-muted-foreground" data-testid="track-proposals-none">
          {set.tracks.length === 0 ? "The run proposed no track over these frames." : "Nothing left to review."}
        </p>
      ) : (
        <ul className="flex flex-col gap-1" data-testid="track-proposal-list">
          {shown.map((proposal) => (
            <ProposalRow
              key={proposal.id}
              proposal={proposal}
              words={proposalWords(proposal, nameAt)}
              selected={session.selected.has(proposal.id)}
              previewed={session.preview === proposal.id}
              accepting={accepting}
              provenance={`${origin.model_id} @ ${origin.model_revision} · ${origin.algorithm}`}
              onToggle={() => onSession((now) => toggled(now, proposal.id))}
              onPreview={() => onSession((now) => ({ ...now, preview: now.preview === proposal.id ? null : proposal.id }))}
              onReject={() => onSession((now) => rejectedOne(now, proposal.id))}
            />
          ))}
        </ul>
      )}

      <div className="flex flex-wrap items-center gap-1">
        <Withheld reason={acceptReason}>
          <Button
            size="sm"
            className="h-8 text-xs pointer-coarse:h-10"
            data-testid="track-proposals-accept"
            onClick={() => {
              if (acceptReason === null) onAccept(chosen);
            }}
          >
            Accept {chosen.length === 0 ? "" : chosen.length} selected
          </Button>
        </Withheld>
        <Button
          variant="ghost"
          size="sm"
          className="h-8 text-xs pointer-coarse:h-10"
          data-testid="track-proposals-discard"
          disabled={accepting}
          onClick={() => onSession(discarded)}
        >
          Discard all
        </Button>
      </div>
      <p className="text-xs text-muted-foreground">
        Accepted tracks and their boxes are stored at once — undo does not take them back. To correct one, remove frames
        from its track, split it, or delete its boxes.
      </p>
    </section>
  );
}

function ProposalRow({
  proposal,
  words,
  selected,
  previewed,
  accepting,
  provenance,
  onToggle,
  onPreview,
  onReject,
}: {
  readonly proposal: TrackProposal;
  readonly words: string;
  readonly selected: boolean;
  readonly previewed: boolean;
  readonly accepting: boolean;
  readonly provenance: string;
  readonly onToggle: () => void;
  readonly onPreview: () => void;
  readonly onReject: () => void;
}): JSX.Element {
  const confidence = meanConfidence(proposal);
  const id = `track-proposal-${proposal.id}`;
  return (
    <li
      data-testid={id}
      className={cn("flex items-center gap-1.5 rounded-md border-l-2 px-1.5 py-1", previewed ? "border-info bg-info/10" : "border-transparent")}
    >
      <Checkbox
        id={`${id}-select`}
        checked={selected}
        disabled={accepting}
        onCheckedChange={onToggle}
        aria-label={`Keep ${words}`}
        data-testid={`${id}-select`}
      />
      <label htmlFor={`${id}-select`} className="flex min-w-0 flex-1 flex-col text-xs">
        <span className="truncate">{words}</span>
        <span className="truncate text-muted-foreground" title={provenance}>
          {provenance}
        </span>
      </label>
      {confidence !== null && (
        <Badge variant="outline" className="shrink-0 tabular-nums" title="Mean detector confidence over its frames">
          {confidence}%
        </Badge>
      )}
      <Button
        variant="ghost"
        size="icon-xs"
        className="pointer-coarse:size-10"
        aria-pressed={previewed}
        aria-label={`Preview ${words} on the timeline`}
        data-testid={`${id}-preview`}
        onClick={onPreview}
      >
        <Eye className="size-3.5" aria-hidden="true" />
      </Button>
      <Withheld reason={accepting ? "Accepting…" : null}>
        <Button
          variant="ghost"
          size="icon-xs"
          className="pointer-coarse:size-10"
          aria-label={`Reject ${words} — it is never written`}
          data-testid={`${id}-reject`}
          onClick={() => {
            if (!accepting) onReject();
          }}
        >
          <X className="size-3.5" aria-hidden="true" />
        </Button>
      </Withheld>
    </li>
  );
}

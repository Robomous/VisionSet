/**
 * What a propagation proposed, for a person to keep or leave. Each proposal
 * carries the kernel's status — pending, accepted, stale or rejected — by icon
 * and in words; rejecting or discarding sends nothing, and only Accept writes,
 * all or none.
 */

import { Alert, AlertDescription, Badge, Button, Checkbox, cn } from "@robomous/ui-core";
import { Undo2, X } from "lucide-react";
import type { Dispatch, JSX, SetStateAction } from "react";

import { SequenceMarkIcon } from "./TrackTimeline";
import { Withheld } from "./Withheld";
import {
  defaultSelection,
  originWords,
  propagationDiscarded,
  proposalSource,
  proposalWords,
  rejectedProposal,
  restoredProposal,
  selectedOnly,
  selectionProblem,
  spreadWords,
  staleReason,
  toggledProposal,
  type PropagationProposal,
  type PropagationProposalSet,
  type PropagationSession,
  type ProposalStatus,
} from "./propagationModel";

export interface PropagationReviewProps {
  readonly set: PropagationProposalSet;
  readonly statuses: ReadonlyMap<string, ProposalStatus>;
  /** The kernel's statuses could not be read; the list still shows, without them. */
  readonly reviewError: string | null;
  readonly session: PropagationSession;
  readonly onSession: Dispatch<SetStateAction<PropagationSession>>;
  /** Why accepting is withheld here, or null. */
  readonly withheld: string | null;
  readonly accepting: boolean;
  readonly onAccept: (proposals: readonly PropagationProposal[]) => void;
  /** Open the frame of an occurrence, or null when this job cannot open it. */
  readonly openOccurrence: ((occurrenceId: string) => void) | null;
}

export function PropagationReview(props: PropagationReviewProps): JSX.Element {
  const { set, statuses, session, onSession, accepting } = props;
  const { origin } = set;
  const seedPosition = new Map(origin.seeds.map((one) => [one.occurrence_id, one.position]));
  const chosen = set.proposals.filter((one) => session.selected.has(one.id) && statuses.get(one.id) === "pending");
  const pending = defaultSelection(set.proposals, statuses);
  const acceptReason =
    props.withheld ?? (accepting ? "Accepting…" : chosen.length === 0 ? "Select the proposals to keep" : selectionProblem(chosen));
  const counts = countOf(statuses);

  return (
    <section className="flex flex-col gap-2" aria-label="Proposed by propagation" data-testid="propagation-review">
      <div className="flex flex-col gap-0.5 rounded-md border border-border px-2 py-1.5 text-xs" data-testid="propagation-provenance">
        <span className="break-words">
          {origin.model_id} @ {origin.model_revision}
          {origin.runtime === null ? "" : ` · ${origin.runtime}`}
        </span>
        <span className="break-words text-muted-foreground">{originWords(origin)}</span>
        <span className="text-muted-foreground">
          {spreadWords(set)} · {set.frames_run} asked · {set.skipped.length} skipped
          {set.discarded > 0 ? ` · ${set.discarded} answers discarded` : ""}
        </span>
        <span className="text-muted-foreground" data-testid="propagation-counts">
          {(["pending", "accepted", "stale", "rejected"] as const).map((status) => `${counts[status]} ${status}`).join(" · ")}
        </span>
      </div>

      {props.reviewError !== null && (
        <Alert variant="destructive" data-testid="propagation-review-failed">
          <AlertDescription className="text-xs">{props.reviewError}</AlertDescription>
        </Alert>
      )}

      {set.proposals.length === 0 ? (
        <p className="text-xs text-muted-foreground" data-testid="propagation-none">
          The run proposed nothing over these frames.
        </p>
      ) : (
        <ul className="flex flex-col gap-0.5" data-testid="propagation-list">
          {set.proposals.map((proposal) => (
            <ProposalRow
              key={proposal.id}
              proposal={proposal}
              status={statuses.get(proposal.id) ?? "pending"}
              seedPosition={seedPosition.get(proposal.seed_occurrence_id) ?? null}
              stale={staleReason(proposal, set.proposals, statuses)}
              selected={session.selected.has(proposal.id)}
              accepting={accepting}
              onToggle={() => onSession((now) => toggledProposal(now, proposal.id))}
              onReject={() => onSession((now) => rejectedProposal(now, proposal.id))}
              onRestore={() => onSession((now) => restoredProposal(now, proposal.id))}
              onOpen={props.openOccurrence === null ? null : () => props.openOccurrence?.(proposal.occurrence_id)}
            />
          ))}
        </ul>
      )}

      <div className="flex flex-wrap items-center gap-1">
        <Withheld reason={acceptReason}>
          <Button
            size="sm"
            className="h-8 text-xs pointer-coarse:h-10"
            data-testid="propagation-accept"
            onClick={() => {
              if (acceptReason === null) props.onAccept(chosen);
            }}
          >
            Accept {chosen.length === 0 ? "" : chosen.length} selected
          </Button>
        </Withheld>
        <Button
          variant="ghost"
          size="sm"
          className="h-8 text-xs pointer-coarse:h-10"
          data-testid="propagation-select-pending"
          disabled={accepting || pending.length === 0}
          onClick={() => onSession((now) => selectedOnly(now, pending))}
        >
          Select nearest pending
        </Button>
        <Button
          variant="ghost"
          size="sm"
          className="h-8 text-xs pointer-coarse:h-10"
          data-testid="propagation-discard"
          disabled={accepting}
          onClick={() => onSession(propagationDiscarded)}
        >
          Discard all
        </Button>
      </div>
      <p className="text-xs text-muted-foreground">
        Accepted labels are stored at once — undo does not take them back. A stale proposal says why; propagate again for
        those frames.
      </p>
    </section>
  );
}

function countOf(statuses: ReadonlyMap<string, ProposalStatus>): Record<ProposalStatus, number> {
  const counts: Record<ProposalStatus, number> = { pending: 0, accepted: 0, stale: 0, rejected: 0 };
  for (const status of statuses.values()) counts[status] += 1;
  return counts;
}

function ProposalRow({
  proposal,
  status,
  seedPosition,
  stale,
  selected,
  accepting,
  onToggle,
  onReject,
  onRestore,
  onOpen,
}: {
  readonly proposal: PropagationProposal;
  readonly status: ProposalStatus;
  readonly seedPosition: number | null;
  /** Why it reads stale, or null. */
  readonly stale: string | null;
  readonly selected: boolean;
  readonly accepting: boolean;
  readonly onToggle: () => void;
  readonly onReject: () => void;
  readonly onRestore: () => void;
  readonly onOpen: (() => void) | null;
}): JSX.Element {
  const id = `propagation-proposal-${proposal.id}`;
  const words = proposalWords(proposal, seedPosition);
  const pending = status === "pending";
  return (
    <li data-testid={id} data-status={status} className={cn("flex items-start gap-1.5 rounded-md px-1.5 py-1", selected && pending && "bg-muted")}>
      <Checkbox
        id={`${id}-select`}
        checked={selected && pending}
        disabled={accepting || !pending}
        onCheckedChange={onToggle}
        aria-label={`Keep ${words}`}
        data-testid={`${id}-select`}
      />
      <span className="flex min-w-0 flex-1 flex-col text-xs">
        <span className="flex flex-wrap items-center gap-x-1.5">
          {onOpen === null ? (
            <span className="font-medium tabular-nums">Frame {proposal.position}</span>
          ) : (
            <button
              type="button"
              className="rounded-sm font-medium tabular-nums underline-offset-2 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring/50"
              title={`Open frame ${proposal.position}`}
              onClick={onOpen}
            >
              Frame {proposal.position}
            </button>
          )}
          <span className="flex items-center gap-1 text-muted-foreground" data-testid={`${id}-status`}>
            <SequenceMarkIcon mark={status} className="size-3" />
            {status}
          </span>
        </span>
        <span className="break-words text-muted-foreground" data-testid={`${id}-source`}>
          {proposalSource(proposal, seedPosition)}
        </span>
        {stale !== null && (
          <span className="break-words text-muted-foreground" data-testid={`${id}-stale`}>
            {stale}
          </span>
        )}
      </span>
      <Badge variant="outline" className="shrink-0 tabular-nums" title="The model's confidence">
        {Math.round(proposal.confidence * 100)}%
      </Badge>
      {status === "rejected" ? (
        <Button
          variant="ghost"
          size="icon-xs"
          className="pointer-coarse:size-10"
          aria-label={`Take back the rejection of ${words}`}
          data-testid={`${id}-restore`}
          disabled={accepting}
          onClick={onRestore}
        >
          <Undo2 className="size-3.5" aria-hidden="true" />
        </Button>
      ) : (
        <Withheld reason={accepting ? "Accepting…" : pending ? null : `Only a pending proposal can be rejected`}>
          <Button
            variant="ghost"
            size="icon-xs"
            className="pointer-coarse:size-10"
            aria-label={`Reject ${words} — it is never written`}
            data-testid={`${id}-reject`}
            onClick={() => {
              if (!accepting && pending) onReject();
            }}
          >
            <X className="size-3.5" aria-hidden="true" />
          </Button>
        </Withheld>
      )}
    </li>
  );
}

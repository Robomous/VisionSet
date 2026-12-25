/**
 * What a propagation proposed, for a person to keep or leave. Each proposal
 * carries the kernel's status — pending, accepted, stale or rejected — by icon
 * and in words. Proposals are chosen one at a time, by frames, by keyframe, all
 * pending, inverted or cleared; a preview says what accepting would store from
 * the review's own statuses. Rejecting or discarding sends nothing, and only
 * Accept writes, all or none.
 */

import { Alert, AlertDescription, Button, Checkbox, Collapsible, CollapsibleContent, CollapsibleTrigger, Input, Label, cn } from "@robomous/ui-core";
import { ChevronRight, TriangleAlert, Undo2, X } from "lucide-react";
import { useEffect, useId, useRef, useState, type Dispatch, type JSX, type ReactNode, type RefObject, type SetStateAction } from "react";

import { DescriptionRow } from "../patterns/DataDisplay";
import { formatScore } from "./reviewQueue";
import { LOW_FOR_RUN, LOW_FOR_RUN_NOTE, frameName, frameNameIn, frameNamer, scoreWords, type TimelineAsset } from "./trackTimelineModel";
import { LowScoreIcon, SequenceMarkIcon } from "./TrackTimeline";
import { Withheld } from "./Withheld";
import {
  acceptWithheld,
  acceptancePreview,
  DIRECTIONS,
  frameRange,
  inSeedOrder,
  invertedSelection,
  lowForRun,
  ONE_PER_KEYFRAME,
  originWords,
  pendingFromKeyframe,
  pendingInFrames,
  pendingPerPicture,
  previewLines,
  proposalAttention,
  previewSummary,
  propagationDiscarded,
  proposalSource,
  proposalWords,
  rejectedProposal,
  rejectedSelection,
  restoredProposal,
  selectedOnly,
  selectedToo,
  spreadWords,
  staleReason,
  toggledProposal,
  undoneRejection,
  undoWords,
  type AcceptancePreview,
  type PropagationProposal,
  type PropagationProposalSet,
  type PropagationSession,
  type ProposalStatus,
} from "./propagationModel";

export interface PropagationReviewProps {
  readonly set: PropagationProposalSet;
  readonly statuses: ReadonlyMap<string, ProposalStatus>;
  /** The review's reasons for each stale proposal; empty where it named none. */
  readonly reasons?: ReadonlyMap<string, readonly string[]>;
  /** What a correction invalidated, and its repropagation, under the provenance. */
  readonly correction?: ReactNode;
  /** The server's review has answered, so the statuses are its own. */
  readonly reviewRead: boolean;
  /** The kernel's statuses could not be read; the list still shows, without them. */
  readonly reviewError: string | null;
  readonly jobAssets: ReadonlyMap<string, TimelineAsset>;
  readonly session: PropagationSession;
  readonly onSession: Dispatch<SetStateAction<PropagationSession>>;
  /** Why accepting is withheld here, or null. */
  readonly withheld: string | null;
  readonly accepting: boolean;
  readonly onAccept: (proposals: readonly PropagationProposal[]) => void;
  /** Open the frame of an occurrence, or null when this job cannot open it. */
  readonly openOccurrence: ((occurrenceId: string) => void) | null;
}

const BUTTON = "h-8 text-xs pointer-coarse:h-10";

const plural = (count: number, one: string, many: string): string => `${count} ${count === 1 ? one : many}`;

const INVERT_TIP = "Swap which pending proposals are selected, one per picture. It rejects nothing.";
const NOTHING_TO_INVERT = "Invert selection needs a pending proposal — none is left.";

export function PropagationReview(props: PropagationReviewProps): JSX.Element {
  const { set, statuses, session, onSession, accepting } = props;
  const indexOf = (assetId: string): number | undefined => props.jobAssets.get(assetId)?.index;
  const preview = acceptancePreview({
    proposals: set.proposals,
    selected: session.selected,
    statuses,
    jobAssets: props.jobAssets,
    read: props.reviewRead,
  });
  const pending = pendingPerPicture(set.proposals, statuses);
  const low = lowForRun(set.proposals);
  const empty = set.proposals.length === 0;
  const [said, setSaid] = useState("");
  // Every review action replaces the last notice and outcome, so neither outlives the state it described.
  const act: Dispatch<SetStateAction<PropagationSession>> = (update) => {
    setSaid("");
    onSession((now) => ({ ...(typeof update === "function" ? update(now) : update), outcome: null }));
  };

  return (
    <section className="flex flex-col gap-2" aria-label="Proposed by propagation" data-testid="propagation-review">
      <Provenance set={set} statuses={statuses} indexOf={indexOf} />

      {props.correction}

      {props.reviewError !== null && (
        <Alert variant="destructive" data-testid="propagation-review-failed">
          <AlertDescription className="text-xs">{props.reviewError}</AlertDescription>
        </Alert>
      )}

      {empty ? (
        <p className="text-xs text-muted-foreground" data-testid="propagation-none">
          The run proposed nothing over these frames.
        </p>
      ) : (
        <>
          {/* Keyed by the acceptances that landed, so a range typed before one does not outlive it. */}
          <SelectionTools
            key={session.acceptances}
            set={set}
            statuses={statuses}
            session={session}
            onSession={act}
            accepting={accepting}
            pending={pending}
            indexOf={indexOf}
          />
          <ProposalList
            set={set}
            statuses={statuses}
            reasons={props.reasons}
            low={low}
            session={session}
            onSession={onSession}
            act={act}
            accepting={accepting}
            indexOf={indexOf}
            openOccurrence={props.openOccurrence}
          />
          <Preview preview={preview} nameAt={frameNamer(set.proposals, props.jobAssets)} />
        </>
      )}

      <div
        className="sticky bottom-0 z-10 flex flex-wrap items-center gap-1 border-t border-border bg-popover py-1.5"
        data-testid="propagation-actions"
      >
        {!empty && (
          <AcceptControls
            set={set}
            statuses={statuses}
            session={session}
            onSession={act}
            onSaid={setSaid}
            withheld={props.withheld}
            accepting={accepting}
            preview={preview}
            onAccept={props.onAccept}
          />
        )}
        <Button variant="ghost" size="sm" className={BUTTON} data-testid="propagation-discard" disabled={accepting} onClick={() => act(propagationDiscarded)}>
          {empty ? "Dismiss" : "Discard all"}
        </Button>
      </div>
      <p className={cn("text-xs text-foreground", said === "" && "sr-only")} role="status" aria-live="polite" data-testid="propagation-said">
        {said}
      </p>
      {!empty && (
        <p className="text-xs text-muted-foreground">
          A score is the model's raw score from 0 to 1, not a probability.{" "}
          {low.size > 0 && "“Low for this run” compares a score with the rest of this run only. "}
          Accepted labels are stored at once; Undo accept removes exactly those again, and refuses if one was edited since. A
          rejection stays on this screen and is never stored; discarding the run forgets it. A stale proposal says why;
          repropagate the affected frames for it.
        </p>
      )}
    </section>
  );
}

function Provenance({
  set,
  statuses,
  indexOf,
}: {
  readonly set: PropagationProposalSet;
  readonly statuses: ReadonlyMap<string, ProposalStatus>;
  readonly indexOf: (assetId: string) => number | undefined;
}): JSX.Element {
  const { origin } = set;
  const counts = countOf(statuses);
  return (
    <div className="flex flex-col gap-0.5 rounded-md border border-border px-2 py-1.5 text-xs" data-testid="propagation-provenance">
      <Origin origin={origin} indexOf={indexOf} />
      <span className="break-words text-muted-foreground">{originWords(origin)}</span>
      <span className="text-muted-foreground" data-testid="propagation-spread">
        {spreadWords(set.proposals)} · {plural(set.frames_run, "frame", "frames")} asked · {plural(set.skipped.length, "frame", "frames")} skipped
        {set.discarded > 0 ? ` · ${set.discarded} answers discarded` : ""}
      </span>
      {set.proposals.length > new Set(set.proposals.map((one) => one.occurrence_id)).size && (
        <span className="text-muted-foreground" data-testid="propagation-one-per-keyframe">
          {ONE_PER_KEYFRAME}
        </span>
      )}
      <span className="text-muted-foreground" data-testid="propagation-counts">
        Proposals: {(["pending", "accepted", "stale", "rejected"] as const).map((status) => `${counts[status]} ${status}`).join(" · ")}
      </span>
    </div>
  );
}

function ProposalList({
  set,
  statuses,
  reasons,
  low,
  session,
  onSession,
  act,
  accepting,
  indexOf,
  openOccurrence,
}: Pick<PropagationReviewProps, "set" | "statuses" | "reasons" | "session" | "onSession" | "accepting" | "openOccurrence"> & {
  readonly low: ReadonlySet<string>;
  /** `onSession`, letting go of the last notice and outcome. */
  readonly act: Dispatch<SetStateAction<PropagationSession>>;
  readonly indexOf: (assetId: string) => number | undefined;
}): JSX.Element {
  const seedName = new Map(set.origin.seeds.map((one) => [one.occurrence_id, frameNameIn(one.position, indexOf(one.asset_id))]));
  return (
    <ul className="flex flex-col gap-0.5" data-testid="propagation-list">
      {set.proposals.map((proposal) => (
        <ProposalRow
          key={proposal.id}
          proposal={proposal}
          status={statuses.get(proposal.id) ?? "pending"}
          name={frameName(proposal.position, indexOf(proposal.asset_id))}
          seedName={seedName.get(proposal.seed_occurrence_id) ?? null}
          stale={staleReason(proposal, set.proposals, statuses, reasons?.get(proposal.id))}
          low={low.has(proposal.id)}
          selected={session.selected.has(proposal.id)}
          accepting={accepting}
          onToggle={() => act((now) => toggledProposal(now, proposal.id))}
          onReject={() => act((now) => rejectedProposal(now, proposal.id))}
          onRestore={() => act((now) => restoredProposal(now, proposal.id))}
          onOpen={openOccurrence === null ? null : () => openOccurrence?.(proposal.occurrence_id)}
          pointed={session.pointed === proposal.id}
          focused={session.focused === proposal.id}
          onAttention={(by, on) => onSession((now) => proposalAttention(now, by, proposal.id, on))}
        />
      ))}
    </ul>
  );
}

/** Accept, reject and undo the reject, over the selection. */
function AcceptControls({
  set,
  statuses,
  session,
  onSession,
  onSaid,
  withheld,
  accepting,
  preview,
  onAccept,
}: Pick<PropagationReviewProps, "set" | "statuses" | "session" | "onSession" | "withheld" | "accepting" | "onAccept"> & {
  readonly onSaid: (said: string) => void;
  readonly preview: AcceptancePreview;
}): JSX.Element {
  const acceptReason = withheld ?? (accepting ? "Accepting…" : acceptWithheld(preview));
  const selectedPending = [...session.selected].filter((id) => statuses.get(id) === "pending").length;
  const lastRejected = [...session.lastRejected].filter((id) => session.rejected.has(id)).length;
  const rejectButton = useRef<HTMLButtonElement>(null);
  return (
    <>
      <Withheld reason={acceptReason}>
        <Button
          size="sm"
          className={BUTTON}
          data-testid="propagation-accept"
          onClick={() => {
            if (acceptReason !== null) return;
            onSaid("");
            onAccept(preview.sending);
          }}
        >
          Accept {preview.sending.length === 0 ? "" : preview.sending.length} selected
        </Button>
      </Withheld>
      <Withheld reason={accepting ? "Accepting…" : selectedPending === 0 ? "Select pending proposals to reject" : null}>
        <Button
          variant="outline"
          size="sm"
          className={BUTTON}
          ref={rejectButton}
          data-testid="propagation-reject-selected"
          onClick={() => {
            if (accepting || selectedPending === 0) return;
            onSession((now) => rejectedSelection(now, statuses));
            onSaid(`Rejected ${plural(selectedPending, "proposal", "proposals")} — never stored. Undo reject takes it back.`);
          }}
        >
          <X className="size-3.5" aria-hidden="true" />
          Reject {selectedPending === 0 ? "" : selectedPending} selected
        </Button>
      </Withheld>
      {lastRejected > 0 && (
        <Withheld reason={accepting ? "Accepting…" : null}>
          <Button
            variant="ghost"
            size="sm"
            className={BUTTON}
            data-testid="propagation-undo-reject"
            onClick={() => {
              if (accepting) return;
              const next = undoneRejection(session, set.proposals, statuses);
              const again = [...next.selected].filter((id) => !session.selected.has(id)).length;
              onSession(() => next);
              onSaid(undoWords(again, lastRejected - again));
              // The button unmounts with nothing left to undo; focus goes to the control beside it.
              rejectButton.current?.focus();
            }}
          >
            <Undo2 className="size-3.5" aria-hidden="true" />
            Undo reject ({lastRejected})
          </Button>
        </Withheld>
      )}
    </>
  );
}

function SelectionTools({
  set,
  statuses,
  session,
  onSession,
  accepting,
  pending,
  indexOf,
}: {
  readonly set: PropagationProposalSet;
  readonly statuses: ReadonlyMap<string, ProposalStatus>;
  readonly session: PropagationSession;
  readonly onSession: Dispatch<SetStateAction<PropagationSession>>;
  readonly accepting: boolean;
  readonly pending: readonly string[];
  readonly indexOf: (assetId: string) => number | undefined;
}): JSX.Element {
  const ids = useId();
  const anyPending = set.proposals.some((one) => statuses.get(one.id) === "pending");
  const invertReason = accepting ? "Accepting…" : anyPending ? null : NOTHING_TO_INVERT;

  return (
    <div className="flex flex-col gap-1.5" data-testid="propagation-selection">
      <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Select proposals">
        <span className="mr-1 text-xs font-medium text-muted-foreground">Select</span>
        <Button
          variant="outline"
          size="sm"
          className={BUTTON}
          data-testid="propagation-select-pending"
          title="Every pending proposal, one per picture — the nearest keyframe's where a picture has two"
          disabled={accepting || pending.length === 0}
          onClick={() => onSession((now) => selectedOnly(now, pending))}
        >
          All pending
        </Button>
        <Withheld reason={invertReason} tip={INVERT_TIP}>
          <Button
            variant="ghost"
            size="sm"
            className={BUTTON}
            data-testid="propagation-select-invert"
            {...(invertReason === NOTHING_TO_INVERT ? { "aria-describedby": `${ids}-invert-why` } : {})}
            onClick={() => {
              if (invertReason === null) onSession((now) => invertedSelection(now, set.proposals, statuses));
            }}
          >
            Invert selection
          </Button>
        </Withheld>
        <Withheld reason={accepting ? "Accepting…" : session.selected.size === 0 ? "Nothing is selected" : null}>
        <Button
          variant="ghost"
          size="sm"
          className={BUTTON}
          data-testid="propagation-select-clear"
          onClick={() => {
            if (!accepting && session.selected.size > 0) onSession((now) => selectedOnly(now, []));
          }}
        >
          Clear
        </Button>
        </Withheld>
      </div>
      {invertReason === NOTHING_TO_INVERT && (
        <p className="text-xs text-muted-foreground" id={`${ids}-invert-why`} data-testid="propagation-invert-why">
          {NOTHING_TO_INVERT}
        </p>
      )}
      <FrameRangeSelection set={set} statuses={statuses} onSession={onSession} accepting={accepting} />
      <KeyframeSelection set={set} statuses={statuses} onSession={onSession} accepting={accepting} indexOf={indexOf} />
      <p className="text-xs text-muted-foreground">
        Frames and keyframes add to the selection, one proposal per picture; a picture already chosen keeps its choice.
      </p>
    </div>
  );
}

/** A first and a last source frame, adding the pending proposals between them. */
function FrameRangeSelection({
  set,
  statuses,
  onSession,
  accepting,
}: {
  readonly set: PropagationProposalSet;
  readonly statuses: ReadonlyMap<string, ProposalStatus>;
  readonly onSession: Dispatch<SetStateAction<PropagationSession>>;
  readonly accepting: boolean;
}): JSX.Element {
  const ids = useId();
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const range = frameRange(start, end);
  const inRange = typeof range === "string" ? [] : pendingInFrames(set.proposals, statuses, range);
  const rangeReason = accepting
    ? "Accepting…"
    : typeof range === "string"
      ? range
      : inRange.length === 0
        ? `No pending proposal in source frames ${range.start}–${range.end}`
        : null;

  return (
    <div className="flex flex-wrap items-end gap-2">
      <fieldset className="flex min-w-0 flex-wrap items-end gap-1.5" disabled={accepting}>
        <legend className="sr-only">Select by frames</legend>
        <div className="flex flex-col gap-1">
          <Label htmlFor={`${ids}-from`} className="text-xs font-medium text-muted-foreground">
            Source frames from
          </Label>
          <Input
            id={`${ids}-from`}
            data-testid="propagation-select-from"
            inputMode="numeric"
            className="h-8 w-16 text-xs tabular-nums pointer-coarse:h-10"
            value={start}
            onChange={(event) => setStart(event.target.value)}
          />
        </div>
        <div className="flex flex-col gap-1">
          <Label htmlFor={`${ids}-to`} className="text-xs font-medium text-muted-foreground">
            to
          </Label>
          <Input
            id={`${ids}-to`}
            data-testid="propagation-select-to"
            inputMode="numeric"
            className="h-8 w-16 text-xs tabular-nums pointer-coarse:h-10"
            value={end}
            onChange={(event) => setEnd(event.target.value)}
          />
        </div>
      </fieldset>
      <Withheld reason={rangeReason}>
        <Button
          variant="outline"
          size="sm"
          className={BUTTON}
          data-testid="propagation-select-frames"
          onClick={() => {
            if (rangeReason === null) onSession((now) => selectedToo(now, set.proposals, statuses, inRange));
          }}
        >
          Add these frames
        </Button>
      </Withheld>
    </div>
  );
}

/** One button per keyframe of the run, adding the pending proposals it answered. */
function KeyframeSelection({
  set,
  statuses,
  onSession,
  accepting,
  indexOf,
}: {
  readonly set: PropagationProposalSet;
  readonly statuses: ReadonlyMap<string, ProposalStatus>;
  readonly onSession: Dispatch<SetStateAction<PropagationSession>>;
  readonly accepting: boolean;
  readonly indexOf: (assetId: string) => number | undefined;
}): JSX.Element | null {
  const seeds = inSeedOrder(set.origin.seeds.map((one) => ({ ...one, key: one.occurrence_id })));
  if (seeds.length <= 1) return null;
  return (
    <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Select by keyframe">
      <span className="mr-1 text-xs font-medium text-muted-foreground">Add from keyframe</span>
      {seeds.map((seed) => {
        const answered = pendingFromKeyframe(set.proposals, statuses, seed.occurrence_id);
        return (
          <Withheld key={seed.occurrence_id} reason={accepting ? "Accepting…" : answered.length === 0 ? "No pending proposal from this keyframe" : null}>
            <Button
              variant="ghost"
              size="sm"
              className={BUTTON}
              data-testid={`propagation-select-seed-${seed.occurrence_id}`}
              onClick={() => {
                if (!accepting && answered.length > 0) onSession((now) => selectedToo(now, set.proposals, statuses, answered));
              }}
            >
              <SequenceMarkIcon mark="keyframe" className="size-3" />
              {frameName(seed.position, indexOf(seed.asset_id))} ({answered.length})
            </Button>
          </Withheld>
        );
      })}
    </div>
  );
}

const LINE_TONE = { plain: "text-muted-foreground", warning: "text-foreground" } as const;

function Preview({ preview, nameAt }: { readonly preview: AcceptancePreview; readonly nameAt: (position: number) => string }): JSX.Element | null {
  const lines = previewLines(preview, nameAt);
  const blocked = preview.conflict !== null;
  if (preview.sending.length === 0 && lines.length === 0) return null;
  return (
    <div className="flex flex-col gap-0.5 rounded-md border border-border px-2 py-1.5 text-xs" data-testid="propagation-preview">
      <p className={cn("flex items-start gap-1 break-words", blocked && "text-destructive")}>
        {blocked && <TriangleAlert className="mt-px size-3 shrink-0" aria-hidden="true" />}
        <span className="min-w-0">
          <span className="font-medium">{blocked ? "Accept is withheld: " : "If you accept: "}</span>
          <span role="status" data-testid="propagation-preview-summary">
            {previewSummary(preview, nameAt)}
          </span>
        </span>
      </p>
      {lines.length > 0 && (
        <ul className="flex flex-col gap-0.5">
          {lines.map((line) => (
            <li key={line.key} className={cn("flex items-start gap-1 break-words", LINE_TONE[line.tone])} data-testid={`propagation-preview-${line.key}`}>
              {line.tone !== "plain" && <TriangleAlert className="mt-px size-3 shrink-0 text-warning" aria-hidden="true" />}
              <span className="min-w-0">{line.text}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function countOf(statuses: ReadonlyMap<string, ProposalStatus>): Record<ProposalStatus, number> {
  const counts: Record<ProposalStatus, number> = { pending: 0, accepted: 0, stale: 0, rejected: 0 };
  for (const status of statuses.values()) counts[status] += 1;
  return counts;
}

type RowAttention = (by: "pointed" | "focused", on: boolean) => void;

/**
 * A step to the row's frame mounts the list again, and a removed row fires
 * neither leave nor blur. So a row held as focused takes the focus back when it
 * mounts, and one no longer under the pointer or holding the focus is let go at
 * the next move of either.
 */
function useRowAttention(pointed: boolean, focused: boolean, onAttention: RowAttention): RefObject<HTMLLIElement | null> {
  const row = useRef<HTMLLIElement>(null);
  useEffect(() => {
    const node = row.current;
    if (focused && node !== null && !node.contains(document.activeElement)) node.querySelector<HTMLElement>("[data-row-link]")?.focus();
  }, [focused]);
  useEffect(() => {
    if (!pointed && !focused) return;
    const check = (event: Event): void => {
      const node = row.current;
      if (node === null) return;
      if (pointed && event.type === "pointermove" && !(event.target instanceof Node && node.contains(event.target))) onAttention("pointed", false);
      if (focused && !node.contains(document.activeElement)) onAttention("focused", false);
    };
    document.addEventListener("pointermove", check);
    document.addEventListener("focusin", check);
    return () => {
      document.removeEventListener("pointermove", check);
      document.removeEventListener("focusin", check);
    };
  }, [pointed, focused, onAttention]);
  return row;
}

function ProposalRow({
  proposal,
  status,
  name,
  seedName,
  stale,
  low,
  selected,
  accepting,
  onToggle,
  onReject,
  onRestore,
  onOpen,
  pointed,
  focused,
  onAttention,
}: {
  readonly proposal: PropagationProposal;
  readonly status: ProposalStatus;
  /** The frame, named as the editor counts it and by its source position. */
  readonly name: string;
  readonly seedName: string | null;
  /** Why it reads stale, or null. */
  readonly stale: string | null;
  /** Its score is among the lowest of this run's. */
  readonly low: boolean;
  readonly selected: boolean;
  readonly accepting: boolean;
  readonly onToggle: () => void;
  readonly onReject: () => void;
  readonly onRestore: () => void;
  readonly onOpen: (() => void) | null;
  readonly pointed: boolean;
  readonly focused: boolean;
  /** The row gained or lost the pointer or the focus. */
  readonly onAttention: RowAttention;
}): JSX.Element {
  const id = `propagation-proposal-${proposal.id}`;
  const row = useRowAttention(pointed, focused, onAttention);
  const words = proposalWords(proposal, name, seedName);
  const pending = status === "pending";
  const described = [`${id}-source`, `${id}-score-words`, low ? `${id}-low` : null, stale === null ? null : `${id}-stale`].filter((one) => one !== null).join(" ");
  return (
    <li
      ref={row}
      data-testid={id}
      data-status={status}
      className={cn("flex items-start gap-1.5 rounded-md px-1.5 py-1", selected && pending && "bg-muted")}
      onPointerEnter={() => onAttention("pointed", true)}
      onPointerLeave={() => onAttention("pointed", false)}
      onFocus={() => onAttention("focused", true)}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) onAttention("focused", false);
      }}
    >
      <Checkbox
        id={`${id}-select`}
        checked={selected && pending}
        disabled={accepting || !pending}
        className="focus-visible:*:data-[slot=checkbox-box]:border-foreground focus-visible:*:data-[slot=checkbox-box]:ring-2 focus-visible:*:data-[slot=checkbox-box]:ring-foreground focus-visible:*:data-[slot=checkbox-box]:ring-offset-1 focus-visible:*:data-[slot=checkbox-box]:ring-offset-background"
        onCheckedChange={onToggle}
        aria-label={`Keep ${words}`}
        aria-describedby={described}
        data-testid={`${id}-select`}
      />
      <span className="flex min-w-0 flex-1 flex-col text-xs">
        <span className="flex flex-wrap items-center gap-x-1.5">
          {onOpen === null ? (
            <span className="font-medium tabular-nums">{name}</span>
          ) : (
            <button
              type="button"
              data-row-link=""
              className="rounded-sm font-medium tabular-nums underline-offset-2 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-foreground"
              title={`Open ${name.charAt(0).toLowerCase()}${name.slice(1)}`}
              onClick={onOpen}
            >
              {name}
            </button>
          )}
          <span className="flex items-center gap-1 text-muted-foreground" data-testid={`${id}-status`}>
            <SequenceMarkIcon mark={status} className="size-3" />
            {status}
          </span>
          {low && (
            <span className="flex items-center gap-1 text-foreground" title={LOW_FOR_RUN_NOTE} id={`${id}-low`} data-testid={`${id}-low`}>
              <LowScoreIcon />
              {LOW_FOR_RUN}
              <span className="sr-only">{`. ${LOW_FOR_RUN_NOTE}`}</span>
            </span>
          )}
        </span>
        <span className="break-words text-muted-foreground" id={`${id}-source`} data-testid={`${id}-source`}>
          {proposalSource(proposal, seedName)}
        </span>
        {stale !== null && (
          <span className="break-words text-muted-foreground" id={`${id}-stale`} data-testid={`${id}-stale`}>
            {stale}
          </span>
        )}
      </span>
      <Score score={proposal.confidence} id={id} />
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
      ) : !pending ? (
        <span aria-hidden="true" className="size-5 shrink-0 pointer-coarse:size-10" data-testid={`${id}-no-reject`} />
      ) : (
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
      )}
    </li>
  );
}

/** The score as a number of 1 and a meter's length, so neither colour nor a percent carries it. */
function Score({ score, id }: { readonly score: number; readonly id: string }): JSX.Element {
  const words = scoreWords(score);
  const share = Number.isFinite(score) ? Math.max(0, Math.min(1, score)) : 0;
  return (
    <span className="flex shrink-0 items-center gap-1 pt-px text-xs tabular-nums">
      <span className="text-muted-foreground" aria-hidden="true">
        Score
      </span>
      <span aria-hidden="true">{formatScore(score)}</span>
      <meter
        min={0}
        max={1}
        value={share}
        aria-valuetext={`${formatScore(score)} of 1`}
        aria-label={words}
        title={words}
        data-testid={`${id}-score`}
        className="vs-meter h-1.5 w-6 rounded-full border border-foreground/40"
      />
      <span id={`${id}-score-words`} hidden>
        {words}
      </span>
    </span>
  );
}

/** Where the proposals came from, folded under one line until asked for. */
function Origin({
  origin,
  indexOf,
}: {
  readonly origin: PropagationProposalSet["origin"];
  readonly indexOf: (assetId: string) => number | undefined;
}): JSX.Element {
  const way = DIRECTIONS.find((one) => one.value === origin.direction)?.label ?? origin.direction;
  const keyframes = [...origin.seeds].sort((a, b) => a.position - b.position).map((one) => frameName(one.position, indexOf(one.asset_id)));
  return (
    <Collapsible data-testid="propagation-origin">
      <CollapsibleTrigger
        className="group flex max-w-full items-center gap-1 rounded-sm text-left outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1 focus-visible:ring-offset-background"
        data-testid="propagation-origin-toggle"
      >
        <ChevronRight aria-hidden="true" className="size-3 shrink-0 transition-transform group-data-[state=open]:rotate-90 motion-reduce:transition-none" />
        <span className="font-medium">Where these came from</span>
        <span className="min-w-0 truncate text-muted-foreground">· {origin.model_id}</span>
      </CollapsibleTrigger>
      <CollapsibleContent>
        <dl className="mt-1 grid grid-cols-[6.5rem_minmax(0,1fr)] gap-x-3 gap-y-0.5 text-xs" data-testid="propagation-origin-details">
          <DescriptionRow term="Model">{origin.model_id}</DescriptionRow>
          <DescriptionRow term="Revision">{origin.model_revision}</DescriptionRow>
          <DescriptionRow term="Model ref">{origin.model_ref}</DescriptionRow>
          <DescriptionRow term="Runtime">{origin.runtime ?? "not recorded"}</DescriptionRow>
          <DescriptionRow term="Algorithm">{origin.algorithm}</DescriptionRow>
          <DescriptionRow term="Direction">{way}</DescriptionRow>
          <DescriptionRow term="Source frames">
            {origin.start}–{origin.end}
          </DescriptionRow>
          <DescriptionRow term={keyframes.length === 1 ? "Keyframe" : "Keyframes"}>{keyframes.join("; ")}</DescriptionRow>
        </dl>
      </CollapsibleContent>
    </Collapsible>
  );
}

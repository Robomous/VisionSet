/**
 * Propagation from keyframes under the sequence timeline: the toggle, the form
 * and the run's progress, and the review of what it proposed. The session lives
 * in the page's track session, so stepping to another frame keeps the run and
 * the reviewer's choices.
 */

import { Button, cn } from "@robomous/ui-core";
import { Waypoints } from "lucide-react";
import { useLayoutEffect, useMemo, useRef, useState, type Dispatch, type JSX, type SetStateAction } from "react";

import { useConnections, type Connection } from "../data/inferenceQueries";
import { refusalProse } from "../data/refusals";
import { PropagationPanel } from "./PropagationPanel";
import { PropagationReview } from "./PropagationReview";
import { useCancelBackgroundJob } from "./trackProposalQueries";
import {
  checkPropagation,
  propagationAcceptanceWords,
  propagationLaunched,
  propagationModels,
  propagationRefusal,
  seedCandidates,
  seedList,
  statusesOf,
  type PropagationProposal,
  type PropagationSession,
  type SelectedSeed,
} from "./propagationModel";
import { useAcceptSequenceProposals, useCancelledRun, useProposeSequence, useSequenceReview, useSequenceRun } from "./propagationQueries";
import type { FrameOccurrence, Track } from "./trackQueries";
import type { TimelineAsset } from "./trackTimelineModel";

const NOTHING: readonly never[] = [];

export const ACCEPT_DROPPED = "Nothing was sent — the run or the selection changed while the frame was saving. Review the selection and accept again.";

/** The launched run, what it proposed once it settled, and where each proposal stands now. */
export function usePropagationAnswer(jobId: string, sourceId: string, session: PropagationSession) {
  const launch = session.launch;
  const run = useSequenceRun(jobId, launch?.runId ?? null);
  const set = launch?.sourceId === sourceId ? (run.data?.proposals ?? null) : null;
  const proposals = set?.proposals ?? NOTHING;
  const review = useSequenceReview(jobId, set === null ? null : (launch?.runId ?? null), set?.origin ?? null, proposals, session.rejected);
  const statuses = useMemo(() => statusesOf(review.data, proposals, session.rejected), [review.data, proposals, session.rejected]);
  return { run, set, review, statuses };
}

export type PropagationAnswer = ReturnType<typeof usePropagationAnswer>;

export interface SequencePropagationProps {
  readonly jobId: string;
  readonly batchId: string;
  readonly sourceId: string;
  readonly occurrences: readonly FrameOccurrence[];
  readonly track: Track | null;
  readonly selectedSeed: SelectedSeed | null;
  readonly jobAssets: ReadonlyMap<string, TimelineAsset>;
  readonly currentPosition: number | null;
  readonly session: PropagationSession;
  readonly onSession: Dispatch<SetStateAction<PropagationSession>>;
  readonly answer: PropagationAnswer;
  /** Why the job takes no propagation now, from its own declaration, or null. Each frame is the server's to judge. */
  readonly withheld: string | null;
  /** The page's save-first path; `failed` runs when the save is refused and `then` never will. */
  readonly saveThen: (then: () => void, failed?: () => void) => void;
  readonly openOccurrence: (occurrenceId: string) => void;
}

export function SequencePropagation(props: SequencePropagationProps): JSX.Element {
  const { session, onSession, answer } = props;
  const candidates = useMemo(
    () => seedCandidates(props.track, props.selectedSeed, props.jobAssets),
    [props.track, props.selectedSeed, props.jobAssets],
  );
  const listed = seedList(candidates, session.form, props.jobAssets);
  const check = checkPropagation(props.occurrences, session.form, candidates, props.jobAssets);
  const connections = useConnections(session.open || session.launch !== null);
  const items = connections.data?.items ?? NOTHING;
  const models = useMemo(() => propagationModels(items), [items]);
  const actions = usePropagationActions(props, check);

  return (
    <>
      <Button
        variant="ghost"
        size="xs"
        className="self-start pointer-coarse:h-10"
        aria-expanded={session.open}
        data-testid="propagation-toggle"
        onClick={() => onSession((now) => ({ ...now, open: !now.open }))}
      >
        <Waypoints className="size-3.5" aria-hidden="true" />
        Propagate from keyframes
      </Button>

      {session.open && (
        <PropagationPanel
          occurrences={props.occurrences}
          currentPosition={props.currentPosition}
          candidates={listed}
          check={check}
          session={session}
          onSession={onSession}
          models={models}
          modelsLoading={connections.isPending}
          withheld={props.withheld}
          run={session.launch === null ? undefined : answer.run.data}
          runError={answer.run.error}
          launching={actions.launching}
          accepting={actions.accepting}
          cancelling={actions.cancelling}
          onLaunch={actions.launch}
          onCancel={actions.cancel}
        />
      )}

      {answer.set !== null && (
        <PropagationReview
          set={answer.set}
          statuses={answer.statuses}
          reviewRead={answer.review.data !== undefined && !answer.review.isError && !answer.review.isPlaceholderData}
          jobAssets={props.jobAssets}
          reviewError={answer.review.isError ? propagationRefusal(answer.review.error) : null}
          session={session}
          onSession={onSession}
          withheld={props.withheld}
          accepting={actions.accepting}
          onAccept={actions.accept}
          openOccurrence={props.openOccurrence}
        />
      )}

      {session.outcome !== null && (
        <p
          role={session.outcome.tone === "error" ? "alert" : "status"}
          data-testid={session.outcome.tone === "error" ? "propagation-error" : "propagation-done"}
          className={cn("text-xs", session.outcome.tone === "error" ? "text-destructive" : "text-muted-foreground")}
        >
          {session.outcome.text}
        </p>
      )}
    </>
  );
}

/** Launching a run, cancelling it, and accepting what the reviewer kept. */
function usePropagationActions(
  { jobId, batchId, sourceId, session, onSession, answer, saveThen }: SequencePropagationProps,
  check: ReturnType<typeof checkPropagation>,
) {
  const propose = useProposeSequence(jobId);
  const cancelJob = useCancelBackgroundJob();
  const cancelled = useCancelledRun(jobId);
  const acceptMutation = useAcceptSequenceProposals(jobId, batchId);
  // Held from the press until the request settles or the save fails, so a second press is refused at once.
  const acceptInFlight = useRef(false);
  const [acceptAsked, setAcceptAsked] = useState(false);
  const latest = useRef(session);
  useLayoutEffect(() => {
    latest.current = session;
  });

  function acceptSettled(): void {
    acceptInFlight.current = false;
    setAcceptAsked(false);
  }

  function launch(connection: Connection): void {
    if (!check.ok) return;
    const asked = check;
    onSession((now) => ({ ...now, launchRefusal: null, attempted: false, outcome: null }));
    // Saved first, so a seed drawn or edited on this frame is read as stored.
    saveThen(() =>
      propose
      .mutateAsync({
        connectionId: connection.id,
        sourceId,
        start: asked.range.start,
        end: asked.range.end,
        direction: asked.direction,
        seeds: asked.seeds.map((one) => ({ occurrenceId: one.occurrenceId, annotationId: one.annotationId })),
      })
      .then(
        (job) =>
          onSession((now) =>
            propagationLaunched(now, {
              runId: job.id,
              jobId,
              sourceId,
              range: asked.range,
              direction: asked.direction,
              connectionName: connection.name,
            }),
          ),
        (cause: unknown) => onSession((now) => ({ ...now, launchRefusal: propagationRefusal(cause) })),
      ),
    );
  }

  function cancel(): void {
    const runId = session.launch?.runId;
    if (runId === undefined) return;
    onSession((now) => ({ ...now, cancelAsked: true }));
    cancelJob.mutateAsync(runId).then(
      () => cancelled(runId),
      (cause: unknown) => onSession((now) => ({ ...now, cancelAsked: false, outcome: { tone: "error", text: refusalProse(cause) } })),
    );
  }

  function accept(chosen: readonly PropagationProposal[]): void {
    const set = answer.set;
    const runId = session.launch?.runId;
    if (set === null || runId === undefined || chosen.length === 0 || acceptInFlight.current) return;
    const ids = new Set(chosen.map((one) => one.id));
    acceptInFlight.current = true;
    setAcceptAsked(true);
    onSession((now) => ({ ...now, outcome: null }));
    saveThen(
      () => {
        const now = latest.current;
        if (now.launch?.runId !== runId || chosen.some((one) => !now.selected.has(one.id) || now.rejected.has(one.id))) {
          acceptSettled();
          onSession((later) => ({ ...later, outcome: { tone: "error", text: ACCEPT_DROPPED } }));
          return;
        }
        acceptMutation
          .mutateAsync({ origin: set.origin, proposals: chosen })
          .then(
            (result) =>
              onSession((later) => ({
                ...later,
                selected: new Set([...later.selected].filter((id) => !ids.has(id))),
                outcome: { tone: "done", text: propagationAcceptanceWords(result) },
              })),
            (cause: unknown) => onSession((later) => ({ ...later, outcome: { tone: "error", text: `Nothing was stored. ${propagationRefusal(cause)}` } })),
          )
          .finally(acceptSettled);
      },
      acceptSettled,
    );
  }

  return {
    launching: propose.isPending,
    cancelling: cancelJob.isPending,
    accepting: acceptAsked || acceptMutation.isPending,
    launch,
    cancel,
    accept,
  };
}

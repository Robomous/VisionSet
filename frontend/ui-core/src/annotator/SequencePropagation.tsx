/**
 * Propagation from keyframes under the sequence timeline: the toggle, the form
 * and the run's progress, and the review of what it proposed. The session lives
 * in the page's track session, so stepping to another frame keeps the run and
 * the reviewer's choices.
 */

import { Button, cn } from "@robomous/ui-core";
import { Waypoints } from "lucide-react";
import { useContext, useEffect, useLayoutEffect, useMemo, useRef, useState, type Dispatch, type JSX, type SetStateAction } from "react";

import { WireFormatError, parseStoredGeometry, type StoredGeometry } from "@visionset/annotator";
import type { PreviewShape } from "@visionset/annotator/react";

import { useConnections, type Connection } from "../data/inferenceQueries";
import { refusalProse } from "../data/refusals";
import type { ClearedConnectionId } from "../data/remoteSend";
import { useRemoteConsent } from "../inference/useRemoteConsent";
import { PropagationPanel } from "./PropagationPanel";
import { AcceptHistoryControls, InvalidatedSuggestions, SequenceJobs } from "./PropagationRepair";
import { PropagationReview } from "./PropagationReview";
import { useCancelBackgroundJob } from "./trackProposalQueries";
import {
  invalidationOf,
  reasonsOf,
  recordedAccept,
  refreshDoneWords,
  refreshedSession,
  refreshInFlight,
  refreshKeptWords,
  refreshSeeds,
  refreshSeedWords,
  refreshStanding,
  refreshWithheld,
  REFRESH_OVERTAKEN,
  sequenceJobs,
  type SequenceJobRow,
} from "./propagationCorrection";
import { PropagationHistoryContext } from "./propagationHistory";
import {
  checkPropagation,
  propagationAcceptanceWords,
  propagationLaunched,
  propagationModels,
  propagationPreviews,
  propagationRefusal,
  resolvedForm,
  runInFlight,
  seedCandidates,
  seedList,
  statusesOf,
  toggledPanel,
  withDefaultSeed,
  type PropagationPreview,
  type PropagationProposal,
  type PropagationProposalSet,
  type PropagationSession,
  type SelectedSeed,
} from "./propagationModel";
import {
  useAcceptSequenceProposals,
  useCancelledRun,
  useProposeSequence,
  useRefreshSequence,
  useSequenceJobs,
  useSequenceJobsReread,
  useSequenceReview,
  useSequenceRun,
} from "./propagationQueries";
import type { FrameOccurrence, Track } from "./trackQueries";
import { frameNamer, type TimelineAsset } from "./trackTimelineModel";

const NOTHING: readonly never[] = [];
const NO_CHOICE: ReadonlySet<string> = new Set();

export const REFRESHING = "Repropagating — wait for it or cancel it";

export const REFRESH_NO_CONNECTION = "Nothing was repropagated. The model connection this run used is not set up here now.";

function refreshUnreadWords(cause: unknown): string {
  return `The repropagation could not be read — the suggestions shown are kept; it may still be running in Propagation jobs. ${propagationRefusal(cause)}`;
}

let acceptSteps = 0;

export const ACCEPT_DROPPED = "Nothing was sent — the run or the selection changed while the frame was saving. Review the selection and accept again.";

/**
 * The launched run, what it proposed once it settled, and where each proposal stands now.
 * `live: false` reads only what the cache holds: no request, no poll, no reread on a save.
 */
export function usePropagationAnswer(jobId: string, sourceId: string, session: PropagationSession, live = true) {
  const launch = session.launch;
  const run = useSequenceRun(jobId, launch?.runId ?? null, live);
  const set = launch?.sourceId === sourceId ? (run.data?.proposals ?? null) : null;
  const proposals = set?.proposals ?? NOTHING;
  const review = useSequenceReview(jobId, set === null ? null : (launch?.runId ?? null), set?.origin ?? null, proposals, session.rejected, live);
  const statuses = useMemo(() => statusesOf(review.data, proposals, session.rejected), [review.data, proposals, session.rejected]);
  const reasons = useMemo(() => reasonsOf(review.data), [review.data]);
  return { run, set, review, statuses, reasons };
}

export type PropagationAnswer = ReturnType<typeof usePropagationAnswer>;

/**
 * The propagated proposals ticked or pointed at in the Tracks panel, as shapes over this frame.
 * From the cache only: the open panel keeps the run and the review read, and a closed one must
 * not repost the review on every autosave.
 */
export function usePropagationPreviewShapes(jobId: string, assetId: string, session: PropagationSession): readonly PreviewShape[] {
  const answer = usePropagationAnswer(jobId, session.launch?.sourceId ?? "", session, false);
  const { set, statuses } = answer;
  const { selected } = session;
  const previewed = session.pointed ?? session.focused;
  return useMemo(
    () => previewShapes(propagationPreviews({ set, statuses, selected, previewed, assetId })),
    [set, statuses, selected, previewed, assetId],
  );
}

// Keyed on the cached proposal, so a hover re-renders with the same geometry object and a mask's outline is traced once.
const PARSED = new WeakMap<PropagationProposal, StoredGeometry | null>();

/** A shape this build cannot read is left undrawn rather than failing the frame — `readAnswer`'s reason. */
function parsedGeometry(proposal: PropagationProposal): StoredGeometry | null {
  if (PARSED.has(proposal)) return PARSED.get(proposal) ?? null;
  let geometry: StoredGeometry | null = null;
  try {
    geometry = parseStoredGeometry(proposal.geometry);
  } catch (error) {
    if (!(error instanceof WireFormatError)) throw error;
  }
  PARSED.set(proposal, geometry);
  return geometry;
}

function previewShapes(previews: readonly PropagationPreview[]): readonly PreviewShape[] {
  const shapes: PreviewShape[] = [];
  for (const { proposal, labelClass, focused } of previews) {
    const geometry = parsedGeometry(proposal);
    if (geometry !== null) shapes.push({ id: proposal.id, labelClass, geometry, confidence: proposal.confidence, focused });
  }
  return shapes;
}

export interface SequencePropagationProps {
  readonly jobId: string;
  readonly batchId: string;
  readonly sourceId: string;
  readonly occurrences: readonly FrameOccurrence[];
  readonly track: Track | null;
  readonly selectedSeed: SelectedSeed | null;
  readonly jobAssets: ReadonlyMap<string, TimelineAsset>;
  /** `jobAssets` holds every frame of the job; false when the job counts more than were read. */
  readonly jobAssetsComplete: boolean;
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
    () => seedCandidates(props.track, props.selectedSeed, props.jobAssets, props.jobAssetsComplete),
    [props.track, props.selectedSeed, props.jobAssets, props.jobAssetsComplete],
  );
  const { occurrences, jobAssets, currentPosition } = props;
  useEffect(() => {
    onSession((now) => withDefaultSeed(now, occurrences, candidates, jobAssets, currentPosition));
  }, [onSession, session, occurrences, candidates, jobAssets, currentPosition]);
  const form = resolvedForm(session.form, occurrences, candidates);
  const listed = seedList(candidates, form, jobAssets, props.jobAssetsComplete);
  const check = checkPropagation(occurrences, form, candidates, jobAssets, props.jobAssetsComplete);
  const connections = useConnections(session.open || session.launch !== null);
  const items = connections.data?.items ?? NOTHING;
  const models = useMemo(() => propagationModels(items), [items]);
  const actions = usePropagationActions(props, check, listed, connections.data?.items);
  const history = useContext(PropagationHistoryContext);
  const invalidation = answer.set === null ? null : invalidationOf(answer.set.proposals, answer.statuses, answer.reasons);
  const refreshing = refreshInFlight(session.refresh, actions.refreshRun.data) && !actions.refreshRun.isError;
  const refreshBusy = refreshing || actions.refreshAsked;
  const refreshReason = refreshWithheld({
    withheld: props.withheld,
    accepting: actions.accepting,
    refreshing: refreshBusy,
    runWorking: runInFlight(session, answer.run.data, answer.run.error),
    historyPending: history?.pending != null,
    proposeAgain: invalidation?.proposeAgain ?? false,
    connections: connections.data !== undefined ? "read" : connections.isError ? "failed" : "reading",
  });
  const nameAt = frameNamer(props.occurrences, props.jobAssets);

  return (
    <>
      <Button
        variant="ghost"
        size="xs"
        className="self-start pointer-coarse:h-10"
        aria-expanded={session.open}
        data-testid="propagation-toggle"
        onClick={() => {
          const running = runInFlight(session, answer.run.data, answer.run.error);
          onSession((now) => toggledPanel(now, running));
        }}
      >
        <Waypoints className="size-3.5" aria-hidden="true" />
        Propagate from keyframes
      </Button>

      {session.open && (
        <PropagationPanel
          occurrences={props.occurrences}
          currentPosition={props.currentPosition}
          jobAssets={props.jobAssets}
          candidates={listed}
          form={form}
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

      {actions.consent}

      {answer.set !== null && (
        <PropagationReview
          set={answer.set}
          statuses={answer.statuses}
          reasons={answer.reasons}
          correction={
            <InvalidatedSuggestions
              invalidation={invalidation}
              nameAt={nameAt}
              refreshing={refreshing}
              standing={refreshStanding(actions.refreshRun.data, session.refresh?.cancelAsked ?? false)}
              cancelAsked={session.refresh?.cancelAsked ?? false}
              withheld={refreshReason}
              seedsNote={actions.refreshSeeds.length === 0 ? "" : refreshSeedWords(actions.refreshSeeds, (seed) => nameAt(seed.position))}
              onRepropagate={actions.repropagate}
              onCancel={actions.cancelRefresh}
            />
          }
          reviewRead={answer.review.data !== undefined && !answer.review.isError && !answer.review.isPlaceholderData}
          jobAssets={props.jobAssets}
          reviewError={answer.review.isError ? propagationRefusal(answer.review.error) : null}
          session={session}
          onSession={onSession}
          withheld={props.withheld ?? (refreshBusy ? REFRESHING : history?.pending != null ? history.withheld : null)}
          accepting={actions.accepting}
          onAccept={actions.accept}
          openOccurrence={props.openOccurrence}
        />
      )}

      {session.outcome !== null && (
        <p
          ref={actions.outcomeRef}
          tabIndex={-1}
          role={session.outcome.tone === "error" ? "alert" : "status"}
          data-testid={session.outcome.tone === "error" ? "propagation-error" : "propagation-done"}
          className={cn("text-xs outline-none", session.outcome.tone === "error" ? "text-destructive" : "text-muted-foreground")}
        >
          {session.outcome.text}
        </p>
      )}

      <AcceptHistoryControls handle={history} sourceId={props.sourceId} />

      <SequenceJobs rows={actions.jobs} failed={actions.jobsFailed} onCancel={actions.cancelJob} />
    </>
  );
}

/** Launching a run, cancelling it, and accepting what the reviewer kept. */
function usePropagationActions(
  { jobId, batchId, sourceId, occurrences, jobAssets, track, session, onSession, answer, withheld, saveThen }: SequencePropagationProps,
  check: ReturnType<typeof checkPropagation>,
  listed: ReturnType<typeof seedList>,
  connectionItems: readonly Connection[] | undefined,
) {
  const propose = useProposeSequence(jobId);
  const refreshMutation = useRefreshSequence(jobId);
  const refreshRun = useSequenceRun(jobId, session.refresh?.runId ?? null);
  const watched = useMemo(() => new Set(session.runs.filter((one) => one.sourceId === sourceId).map((one) => one.id)), [session.runs, sourceId]);
  const jobsRead = useSequenceJobs(session.open || watched.size > 0, watched);
  const rereadJobs = useSequenceJobsReread();
  const outcomeRef = useRef<HTMLParagraphElement>(null);
  const cancelJob = useCancelBackgroundJob();
  const cancelled = useCancelledRun(jobId);
  const acceptMutation = useAcceptSequenceProposals(jobId, batchId);
  const set = answer.set;
  const refreshSeedList = set === null ? [] : refreshSeeds(set.origin, track, listed, session.form.seedsChosen ? session.form.seeds : NO_CHOICE);
  const jobs = useMemo(
    () => sequenceJobs(jobsRead.data ?? [], { jobId, sourceId, known: session.runs }),
    [jobsRead.data, jobId, sourceId, session.runs],
  );
  // Held from the press until the request settles or the save fails, so a second press is refused at once.
  const acceptInFlight = useRef(false);
  const [acceptAsked, setAcceptAsked] = useState(false);
  const [refreshAsked, setRefreshAsked] = useState(false);
  const latest = useRef(session);
  useLayoutEffect(() => {
    latest.current = session;
  });

  const consent = useRemoteConsent({
    connections: connectionItems,
    subject: [jobId, sourceId, session.form, session.launch?.runId, withheld],
  });

  function acceptSettled(): void {
    acceptInFlight.current = false;
    setAcceptAsked(false);
  }

  function launch(connection: Connection): void {
    if (!check.ok) return;
    const asked = check;
    consent.through([connection], "frames", ([cleared]) => sendLaunch(connection, cleared, asked));
  }

  function sendLaunch(connection: Connection, cleared: ClearedConnectionId, asked: ReturnType<typeof checkPropagation> & { readonly ok: true }): void {
    onSession((now) => ({ ...now, launchRefusal: null, attempted: false, outcome: null }));
    // Saved first, so a seed drawn or edited on this frame is read as stored.
    saveThen(() =>
      propose
      .mutateAsync({
        connectionId: cleared,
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
      () => {
        cancelled(runId);
        rereadJobs();
      },
      (cause: unknown) => onSession((now) => ({ ...now, cancelAsked: false, outcome: { tone: "error", text: refusalProse(cause) } })),
    );
  }

  function accept(chosen: readonly PropagationProposal[]): void {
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
            (result) => {
              const stored = new Set(result.written.map((one) => one.id));
              acceptSteps += 1;
              onSession((later) => ({
                ...later,
                selected: new Set([...later.selected].filter((id) => !ids.has(id))),
                outcome: { tone: "done", text: propagationAcceptanceWords(result) },
                acceptances: later.acceptances + 1,
                historyNotice: null,
                history: recordedAccept(later.history, {
                  key: `accept-${acceptSteps}`,
                  origin: set.origin,
                  proposals: chosen.filter((one) => stored.has(one.id)),
                  written: result.written,
                }),
              }));
            },
            (cause: unknown) => onSession((later) => ({ ...later, outcome: { tone: "error", text: `Nothing was stored. ${propagationRefusal(cause)}` } })),
          )
          .finally(acceptSettled);
      },
      acceptSettled,
    );
  }

  function repropagate(): void {
    const runId = session.launch?.runId;
    if (set === null || runId === undefined || refreshSeedList.length === 0 || refreshAsked || connectionItems === undefined) return;
    const connection = connectionItems.find((one) => one.id === set.origin.connection_id);
    if (connection === undefined) {
      onSession((now) => ({ ...now, outcome: { tone: "error", text: REFRESH_NO_CONNECTION } }));
      return;
    }
    consent.through([connection], "frames", ([cleared]) => sendRefresh(runId, cleared, set, refreshSeedList));
  }

  function sendRefresh(runId: string, connectionId: ClearedConnectionId, set: PropagationProposalSet, seeds: ReturnType<typeof refreshSeeds>): void {
    setRefreshAsked(true);
    const settled = () => setRefreshAsked(false);
    onSession((now) => ({ ...now, outcome: null }));
    saveThen(
      () =>
        void refreshMutation
          .mutateAsync({ connectionId, origin: set.origin, proposals: set.proposals, seeds })
          .then(
            (job) =>
              onSession((now) => ({
                ...now,
                refresh: { runId: job.id, fromRunId: runId, cancelAsked: false },
                runs: [...now.runs, { id: job.id, sourceId }],
              })),
            (cause: unknown) => onSession((now) => ({ ...now, outcome: { tone: "error", text: `Nothing was repropagated. ${propagationRefusal(cause)}` } })),
          )
          .finally(settled),
      settled,
    );
  }

  function cancelRefresh(): void {
    const runId = session.refresh?.runId;
    if (runId === undefined) return;
    onSession((now) => (now.refresh?.runId === runId ? { ...now, refresh: { ...now.refresh, cancelAsked: true } } : now));
    cancelJob.mutateAsync(runId).then(
      () => {
        cancelled(runId);
        rereadJobs();
      },
      (cause: unknown) =>
        onSession((now) => ({
          ...now,
          refresh: now.refresh?.runId === runId ? { ...now.refresh, cancelAsked: false } : now.refresh,
          outcome: { tone: "error", text: refusalProse(cause) },
        })),
    );
  }

  function cancelListed(row: SequenceJobRow): void {
    if (row.id === session.refresh?.runId) return cancelRefresh();
    if (row.id === session.launch?.runId) return cancel();
    cancelJob.mutateAsync(row.id).then(
      () => {
        cancelled(row.id);
        rereadJobs();
      },
      (cause: unknown) => onSession((now) => ({ ...now, outcome: { tone: "error", text: refusalProse(cause) } })),
    );
  }

  const lostRefresh = session.refresh !== null && refreshRun.data === undefined ? refreshRun.error : null;
  useEffect(() => {
    if (lostRefresh === null) return;
    const runId = session.refresh?.runId;
    onSession((now) =>
      now.refresh?.runId !== runId ? now : { ...now, refresh: null, outcome: { tone: "error", text: refreshUnreadWords(lostRefresh) } },
    );
  }, [lostRefresh, session.refresh, onSession]);

  const settledRefresh = refreshRun.data;
  useEffect(() => {
    if (settledRefresh === undefined || refreshInFlight(session.refresh, settledRefresh) || session.refresh?.runId !== settledRefresh.id) return;
    const run = settledRefresh;
    const focused = document.activeElement;
    const hadFocus = focused === document.body || focused?.closest("[data-testid='propagation-invalidated']") != null;
    onSession((now) => {
      if (now.refresh?.runId !== run.id) return now;
      if (now.launch?.runId !== now.refresh.fromRunId) return { ...now, refresh: null, outcome: { tone: "error", text: REFRESH_OVERTAKEN } };
      const kept = refreshKeptWords(run);
      if (kept !== null || run.refresh === null || run.proposals === null) {
        return { ...now, refresh: null, outcome: { tone: run.state === "cancelled" ? "done" : "error", text: kept ?? REFRESH_OVERTAKEN } };
      }
      const positionOf = (id: string): number | undefined => occurrences.find((one) => one.id === id)?.position;
      return refreshedSession(now, run.id, run.refresh, refreshDoneWords(run.refresh, run.proposals, positionOf, frameNamer(occurrences, jobAssets)));
    });
    rereadJobs();
    if (hadFocus) requestAnimationFrame(() => outcomeRef.current?.focus());
  }, [settledRefresh, session.refresh, onSession, occurrences, jobAssets, rereadJobs]);

  return {
    consent: consent.dialog,
    launching: propose.isPending,
    cancelling: cancelJob.isPending,
    accepting: acceptAsked || acceptMutation.isPending,
    refreshAsked,
    launch,
    cancel,
    accept,
    refreshRun,
    refreshSeeds: refreshSeedList,
    repropagate,
    cancelRefresh,
    jobs,
    jobsFailed: jobsRead.isError ? refusalProse(jobsRead.error) : null,
    cancelJob: cancelListed,
    outcomeRef,
  };
}

/**
 * The sequence under the Tracks region: its timeline, the moves along the
 * followed track, and a tracking run with the review of what it proposed.
 *
 * The run, its answer and the reviewer's choices live in the page's
 * `TrackRunSession`, above the frame, so stepping to another frame keeps them.
 * A run's answer that no longer matches what is on screen is dropped with the
 * reason, and nothing is asked again on its own.
 */

import { Alert, AlertDescription, Button, cn } from "@robomous/ui-core";
import { ChevronDown, ChevronLeft, ChevronRight, ChevronUp, ScanSearch } from "lucide-react";
import { useCallback, useEffect, useMemo, type Dispatch, type JSX, type SetStateAction } from "react";

import { useConnections, useProviders, type Connection } from "../data/inferenceQueries";
import { entriesOf } from "../screens/inferenceCatalog";
import { useBackgroundJob } from "../screens/queries";
import { SequencePropagation, usePropagationAnswer } from "./SequencePropagation";
import { TrackProposalReview } from "./TrackProposalReview";
import type { TrackFocus } from "./TrackRegion";
import { TrackRunPanel } from "./TrackRunPanel";
import { TimelineHelp } from "./TimelineHelp";
import { SequenceMarkIcon, TimelineSign, TrackTimeline } from "./TrackTimeline";
import { Withheld } from "./Withheld";
import {
  useAcceptTrackProposals,
  useCancelBackgroundJob,
  useProposeTracks,
  useSourceOccurrences,
  useTrackProposals,
} from "./trackProposalQueries";
import {
  acceptanceWords,
  acceptedSome,
  checkParameters,
  checkRange,
  invalidated,
  launched,
  refusalInvalidates,
  staleReason,
  trackRunRefusal,
  trackingModels,
  type TrackProposal,
  type TrackProposalSet,
  type TrackRunOutcome,
  type TrackRunSession,
} from "./trackRunModel";
import { lowOccurrences, sequenceMarks, type PropagationSession, type SelectedSeed } from "./propagationModel";
import {
  adjacentTrack,
  timelineCells,
  trackMove,
  trackMoveReason,
  LOW_FOR_RUN_NOTE,
  MARK_ORDER,
  MARK_WORDS,
  SIGN_WORDS,
  frameNamer,
  type CellSign,
  type SequenceMark,
  type TimelineAsset,
  type TimelineCell,
  type TrackMoveKind,
} from "./trackTimelineModel";
import type { FrameOccurrence, Track, TrackSequence } from "./trackQueries";
import { refusalProse } from "../data/refusals";
import type { ClearedConnectionId } from "../data/remoteSend";
import { useRemoteConsent } from "../inference/useRemoteConsent";

export interface TrackSequenceToolsProps {
  readonly jobId: string;
  readonly batchId: string;
  readonly schemaVersion: number | null;
  readonly sequence: TrackSequence;
  readonly track: Track | null;
  readonly label: (track: Track) => string;
  readonly currentPosition: number | null;
  readonly jobAssets: ReadonlyMap<string, TimelineAsset>;
  /** `jobAssets` holds every frame of the job; false when the job counts more than were read. */
  readonly jobAssetsComplete: boolean;
  /** Open the job's asset at that index, saving first, then run `then`. */
  readonly openAsset: (index: number, then: () => void) => void;
  readonly onFocus: (focus: TrackFocus | null) => void;
  readonly session: TrackRunSession;
  readonly onSession: Dispatch<SetStateAction<TrackRunSession>>;
  /** Why writing is withheld on this frame, or null. */
  readonly withheld: string | null;
  readonly saveThen: (then: () => void, failed?: () => void) => void;
  /** The object selected on this frame, to seed a propagation from. */
  readonly selectedSeed?: SelectedSeed | null;
  /** Why the job takes no propagation now, from the job's own declaration, or null. */
  readonly propagationWithheld?: string | null;
}

const NOTHING: readonly never[] = [];

export function TrackSequenceTools(props: TrackSequenceToolsProps): JSX.Element {
  const { sequence, track, session, onSession } = props;
  const occurrencesRead = useSourceOccurrences(sequence.sourceId);
  const occurrences = occurrencesRead.data ?? NOTHING;
  const launch = session.launch;
  const answer = useRunAnswer(props.jobId, launch);
  const { connections, models } = useRunModels(session);
  const formRange = checkRange(occurrences, session.form.start, session.form.end);
  const range = formRange.ok ? formRange.range : null;
  useDropStaleRun(props, answer, connections.data?.items, range);
  const shownSet = session.invalidated === null && launch?.sourceId === sequence.sourceId ? answer.proposals.data : undefined;
  const previewed = shownSet?.tracks.find((one) => one.id === session.preview);
  const propagation = usePropagationAnswer(props.jobId, sequence.sourceId, session.propagation);
  const marks = useMemo(
    () => sequenceMarks({ occurrences, jobAssets: props.jobAssets, set: propagation.set, statuses: propagation.statuses }),
    [occurrences, props.jobAssets, propagation.set, propagation.statuses],
  );
  const low = useMemo(() => lowOccurrences(propagation.set), [propagation.set]);
  const cells = useCells(props, occurrences, previewed, range, shownSet?.stopped_at ?? null, marks, low);
  const actions = useRunActions(props, formRange, shownSet, connections.data?.items);
  const onPropagation: Dispatch<SetStateAction<PropagationSession>> = useCallback(
    (update) =>
      onSession((now) => {
        const next = typeof update === "function" ? update(now.propagation) : update;
        return next === now.propagation ? now : { ...now, propagation: next };
      }),
    [onSession],
  );

  function openPosition(position: number, assetId: string): void {
    const index = props.jobAssets.get(assetId)?.index;
    if (index === undefined) return;
    props.openAsset(index, () => {
      onSession((now) => ({ ...now, at: position }));
      if (track !== null) props.onFocus({ trackId: track.id, position, passed: 0 });
    });
  }

  function openCell(cell: TimelineCell): void {
    if (cell.jobIndex === null) return;
    openPosition(cell.position, cell.assetId);
  }

  function openOccurrence(occurrenceId: string): void {
    const occurrence = occurrences.find((one) => one.id === occurrenceId);
    if (occurrence !== undefined) openPosition(occurrence.position, occurrence.asset_id);
  }

  return (
    <section className="flex flex-col gap-2 rounded-md px-2 py-1" aria-label="Sequence timeline" data-testid="track-sequence">
      <SequenceNav {...props} occurrences={occurrences} />

      {occurrencesRead.isError ? (
        <p className="text-xs text-destructive" role="alert" data-testid="track-timeline-failed">
          {refusalProse(occurrencesRead.error)}{" "}
          <button type="button" className="underline underline-offset-2" onClick={() => void occurrencesRead.refetch()}>
            Try again
          </button>
        </p>
      ) : occurrencesRead.data === undefined ? (
        <p className="text-xs text-muted-foreground">Reading the sequence…</p>
      ) : (
        <TrackTimeline cells={cells} ghosted={previewed !== undefined} label="Frames of the sequence" onOpen={openCell} />
      )}
      <div className="flex items-start gap-2">
        <Legend ghosted={previewed !== undefined} stopped={shownSet?.stopped_at != null} marks={marks} low={cells.some((one) => one.low)} />
        <TimelineHelp />
      </div>

      <Button
        variant="ghost"
        size="xs"
        className="self-start pointer-coarse:h-10"
        aria-expanded={session.open}
        data-testid="track-run-toggle"
        onClick={() => onSession((now) => ({ ...now, open: !now.open }))}
      >
        <ScanSearch className="size-3.5" aria-hidden="true" />
        Track with a detector
      </Button>

      {session.open && (
        <TrackRunPanel
          occurrences={occurrences}
          currentPosition={props.currentPosition}
          session={session}
          onSession={onSession}
          models={models}
          modelsLoading={connections.isPending}
          withheld={props.withheld}
          job={launch === null ? undefined : answer.run.data}
          jobError={answer.run.error}
          launching={actions.launching}
          cancelling={actions.cancelling}
          onLaunch={actions.launchRun}
          onCancel={actions.cancelRun}
        />
      )}

      {actions.consent}

      <RunAnswerNotes session={session} onSession={onSession} answer={answer} />

      {shownSet !== undefined && (
        <TrackProposalReview
          set={shownSet}
          nameAt={frameNamer(occurrences, props.jobAssets)}
          session={session}
          onSession={onSession}
          withheld={props.withheld}
          accepting={actions.accepting}
          onAccept={actions.acceptChosen}
        />
      )}

      {session.outcome !== null && <RunOutcome outcome={session.outcome} />}

      {occurrencesRead.data !== undefined && (
        <SequencePropagation
          jobId={props.jobId}
          batchId={props.batchId}
          sourceId={sequence.sourceId}
          occurrences={occurrences}
          track={track}
          selectedSeed={props.selectedSeed ?? null}
          jobAssets={props.jobAssets}
          jobAssetsComplete={props.jobAssetsComplete}
          currentPosition={props.currentPosition}
          session={session.propagation}
          onSession={onPropagation}
          answer={propagation}
          withheld={props.propagationWithheld ?? null}
          saveThen={props.saveThen}
          openOccurrence={openOccurrence}
        />
      )}
    </section>
  );
}

type FormRange = ReturnType<typeof checkRange>;
type ChosenRange = (FormRange & { readonly ok: true })["range"];

/** The launched run's background job, and what it proposed once it succeeded. */
function useRunAnswer(jobId: string, launch: TrackRunSession["launch"]) {
  const run = useBackgroundJob(launch?.runId ?? null);
  const succeeded = run.data?.state === "succeeded";
  const proposals = useTrackProposals(jobId, launch?.runId ?? null, succeeded);
  return { run, succeeded, proposals };
}

type RunAnswer = ReturnType<typeof useRunAnswer>;

/** The detectors a run may use, read only once the run form is open or a run exists. */
function useRunModels(session: TrackRunSession) {
  const wantModels = session.open || session.launch !== null;
  const connections = useConnections(wantModels);
  const providers = useProviders(wantModels);
  const catalog = useMemo(() => (providers.data === undefined ? [] : entriesOf(providers.data.items)), [providers.data]);
  const items = connections.data?.items ?? NOTHING;
  const models = useMemo(() => trackingModels(items, catalog), [items, catalog]);
  return { connections, models };
}

/** A succeeded run's answer that no longer matches what is on screen is dropped, with the reason. */
function useDropStaleRun(
  { jobId, sequence, schemaVersion, session, onSession }: TrackSequenceToolsProps,
  answer: RunAnswer,
  connectionItems: readonly Connection[] | undefined,
  range: ChosenRange | null,
): void {
  const launch = session.launch;
  const origin = answer.proposals.data?.origin ?? null;
  const found = launch === null ? undefined : connectionItems?.find((one) => one.id === launch.connectionId);
  const ranConnection = launch === null || connectionItems === undefined ? undefined : found === undefined ? null : { modelRevision: found.model_revision };
  // A run still working is never dropped: its answer is judged once it has one, so nothing is left running unseen.
  const stale =
    launch === null || !answer.succeeded
      ? null
      : staleReason(launch, origin, { jobId, sourceId: sequence.sourceId, schemaVersion, range, connection: ranConnection });
  useEffect(() => {
    if (stale !== null && session.invalidated === null) onSession((now) => (now.launch === null ? now : invalidated(now, stale)));
  }, [stale, session.invalidated, onSession]);
}

function useCells(
  { track, jobAssets, currentPosition }: TrackSequenceToolsProps,
  occurrences: readonly FrameOccurrence[],
  previewed: TrackProposal | undefined,
  range: ChosenRange | null,
  stoppedAt: number | null,
  marks: ReadonlyMap<string, SequenceMark>,
  low: ReadonlySet<string>,
): readonly TimelineCell[] {
  const rangeStart = range?.start ?? null;
  const rangeEnd = range?.end ?? null;
  return useMemo(
    () =>
      timelineCells({
        occurrences,
        track,
        jobAssets,
        currentPosition,
        ghost: previewed?.frames.map((one) => ({ occurrenceId: one.occurrence_id, confidence: one.confidence })) ?? null,
        range: rangeStart === null || rangeEnd === null ? null : { start: rangeStart, end: rangeEnd },
        stoppedAt,
        marks,
        low,
      }),
    [occurrences, track, jobAssets, currentPosition, previewed, rangeStart, rangeEnd, stoppedAt, marks, low],
  );
}

/** Launching a run, cancelling it, and accepting what the reviewer kept. */
function useRunActions(
  { jobId, batchId, sequence, schemaVersion, session, onSession, withheld, saveThen }: TrackSequenceToolsProps,
  formRange: FormRange,
  shownSet: TrackProposalSet | undefined,
  connectionItems: readonly Connection[] | undefined,
) {
  const propose = useProposeTracks(jobId);
  const cancel = useCancelBackgroundJob();
  const accept = useAcceptTrackProposals(jobId, batchId);
  const consent = useRemoteConsent({
    connections: connectionItems,
    subject: [jobId, sequence.sourceId, schemaVersion, session.form, withheld],
  });

  function launchRun(connection: Connection, prompt: string | null): void {
    const parameters = checkParameters(session.form);
    if (!formRange.ok || !parameters.ok) return;
    const { range } = formRange;
    consent.through([connection], "frames", ([cleared]) => sendRun(connection, cleared, range, parameters, prompt));
  }

  function sendRun(
    connection: Connection,
    cleared: ClearedConnectionId,
    chosen: ChosenRange,
    parameters: ReturnType<typeof checkParameters> & { readonly ok: true },
    prompt: string | null,
  ): void {
    onSession((now) => ({ ...now, launchRefusal: null, outcome: null }));
    propose
      .mutateAsync({
        connectionId: cleared,
        sourceId: sequence.sourceId,
        start: chosen.start,
        end: chosen.end,
        prompt,
        association: parameters.association,
        minimumConfidence: parameters.minimumConfidence,
      })
      .then(
        (job) =>
          onSession((now) =>
            launched(now, {
              runId: job.id,
              jobId,
              sourceId: sequence.sourceId,
              range: chosen,
              connectionId: connection.id,
              connectionName: connection.name,
              modelRevision: connection.model_revision,
              schemaVersion,
            }),
          ),
        (cause: unknown) => onSession((now) => ({ ...now, launchRefusal: trackRunRefusal(cause) })),
      );
  }

  function cancelRun(): void {
    const launch = session.launch;
    if (launch === null) return;
    cancel.mutateAsync(launch.runId).then(
      () => undefined,
      (cause: unknown) => onSession((now) => ({ ...now, outcome: { tone: "error", text: trackRunRefusal(cause) } })),
    );
  }

  function acceptChosen(chosen: readonly TrackProposal[]): void {
    const set = shownSet;
    if (set === undefined || chosen.length === 0) return;
    onSession((now) => ({ ...now, outcome: null }));
    saveThen(() =>
      accept.mutateAsync({ origin: set.origin, tracks: chosen }).then(
        (result) => onSession((now) => acceptedSome(now, chosen.map((one) => one.id), { tone: "done", text: acceptanceWords(result) })),
        (cause: unknown) =>
          onSession((now) =>
            refusalInvalidates(cause)
              ? invalidated(now, trackRunRefusal(cause))
              : { ...now, outcome: { tone: "error", text: `Nothing was stored. ${trackRunRefusal(cause)}` } },
          ),
      ),
    );
  }

  return {
    consent: consent.dialog,
    launching: propose.isPending,
    cancelling: cancel.isPending,
    accepting: accept.isPending,
    launchRun,
    cancelRun,
    acceptChosen,
  };
}

/** The sequence's heading and the moves along it: gap to gap on the followed track, and track to track. */
function SequenceNav({
  track,
  sequence,
  label,
  currentPosition,
  jobAssets,
  openAsset,
  onFocus,
  onSession,
  occurrences,
}: TrackSequenceToolsProps & { readonly occurrences: readonly FrameOccurrence[] }): JSX.Element {
  const inJob = useMemo(() => new Set(jobAssets.keys()), [jobAssets]);
  const tracks = sequence.tracks ?? [];
  const previousTrack = adjacentTrack(tracks, track?.id ?? null, -1);
  const nextTrack = adjacentTrack(tracks, track?.id ?? null, 1);
  const gapReason = (kind: TrackMoveKind): string | null =>
    track === null ? "Follow a track first" : trackMoveReason(kind, trackMove(kind, track, occurrences, currentPosition, inJob));

  function moveAlong(kind: TrackMoveKind): void {
    if (track === null) return;
    const move = trackMove(kind, track, occurrences, currentPosition, inJob);
    const target = move.target;
    const index = target === null ? undefined : jobAssets.get(target.assetId)?.index;
    if (target === null || index === undefined) return;
    openAsset(index, () => {
      onSession((now) => ({ ...now, at: target.position }));
      onFocus({ trackId: track.id, position: target.position, passed: move.skipped });
    });
  }

  return (
    <div className={cn("flex items-center gap-1", sequence.name !== null && "flex-wrap justify-end")}>
      <span className={cn("min-w-0 flex-1 break-words text-xs font-medium text-muted-foreground", sequence.name !== null && "basis-full")}>
        {track === null ? `Frames of ${sequence.name ?? "this sequence"}` : `${label(track)} through the sequence`}
      </span>
      <NavButton label="Previous gap" testId="track-gap-previous" reason={gapReason("prev-gap")} onPress={() => moveAlong("prev-gap")}>
        <ChevronLeft className="size-3.5" aria-hidden="true" />
      </NavButton>
      <span className="text-xs text-muted-foreground">gap</span>
      <NavButton label="Next gap" testId="track-gap-next" reason={gapReason("next-gap")} onPress={() => moveAlong("next-gap")}>
        <ChevronRight className="size-3.5" aria-hidden="true" />
      </NavButton>
      <TrackJump label="Previous track" testId="track-jump-previous" target={previousTrack} onFocus={onFocus}>
        <ChevronUp className="size-3.5" aria-hidden="true" />
      </TrackJump>
      <TrackJump label="Next track" testId="track-jump-next" target={nextTrack} onFocus={onFocus}>
        <ChevronDown className="size-3.5" aria-hidden="true" />
      </TrackJump>
    </div>
  );
}

function TrackJump({
  label,
  testId,
  target,
  onFocus,
  children,
}: {
  readonly label: string;
  readonly testId: string;
  readonly target: Track | null;
  readonly onFocus: (focus: TrackFocus | null) => void;
  readonly children: JSX.Element;
}): JSX.Element {
  return (
    <NavButton
      label={label}
      testId={testId}
      reason={target === null ? "No other track in this sequence" : null}
      onPress={() => target !== null && onFocus({ trackId: target.id, position: null, passed: 0 })}
    >
      {children}
    </NavButton>
  );
}

/** What became of the run's answer: dropped as stale, or unreadable. */
function RunAnswerNotes({
  session,
  onSession,
  answer,
}: {
  readonly session: TrackRunSession;
  readonly onSession: Dispatch<SetStateAction<TrackRunSession>>;
  readonly answer: RunAnswer;
}): JSX.Element {
  return (
    <>
      {session.invalidated !== null && session.launch !== null && (
        <Alert variant="destructive" data-testid="track-proposals-stale">
          <AlertDescription className="flex flex-col gap-1 text-xs">
            <span>{session.invalidated} The proposed tracks were dropped; nothing was written.</span>
            <button type="button" className="self-start underline underline-offset-2" onClick={() => onSession((now) => ({ ...now, launch: null, invalidated: null }))}>
              Dismiss
            </button>
          </AlertDescription>
        </Alert>
      )}

      {answer.succeeded && answer.proposals.isError && session.invalidated === null && (
        <p className="text-xs text-destructive" role="alert" data-testid="track-proposals-failed">
          {trackRunRefusal(answer.proposals.error)}
        </p>
      )}
    </>
  );
}

function RunOutcome({ outcome }: { readonly outcome: TrackRunOutcome }): JSX.Element {
  const error = outcome.tone === "error";
  return (
    <p
      role={error ? "alert" : "status"}
      data-testid={error ? "track-run-error" : "track-run-done"}
      className={cn("text-xs", error ? "text-destructive" : "text-muted-foreground")}
    >
      {outcome.text}
    </p>
  );
}

function NavButton({
  label,
  testId,
  reason,
  onPress,
  children,
}: {
  readonly label: string;
  readonly testId: string;
  readonly reason: string | null;
  readonly onPress: () => void;
  readonly children: JSX.Element;
}): JSX.Element {
  return (
    <Withheld reason={reason} tip={label}>
      <Button
        variant="ghost"
        size="icon-xs"
        className="pointer-coarse:size-10"
        aria-label={label}
        data-testid={testId}
        onClick={() => {
          if (reason === null) onPress();
        }}
      >
        {children}
      </Button>
    </Withheld>
  );
}

function Legend({
  ghosted,
  stopped,
  marks,
  low,
}: {
  readonly ghosted: boolean;
  readonly stopped: boolean;
  readonly marks: ReadonlyMap<string, SequenceMark>;
  readonly low: boolean;
}): JSX.Element {
  const shown = new Set(marks.values());
  const signs: readonly CellSign[] = ["observed", "gap", "outside", ...(ghosted ? (["ghost"] as const) : []), ...(stopped ? (["stop"] as const) : [])];
  return (
    <ul className="flex min-w-0 flex-1 flex-wrap gap-x-3 gap-y-0.5 self-center text-xs text-muted-foreground" aria-label="What the timeline shows">
      {signs.map((sign) => (
        <li key={sign} className="flex items-center gap-1" data-testid={`timeline-legend-${sign}`}>
          <TimelineSign sign={sign} /> {SIGN_WORDS[sign]}
        </li>
      ))}
      {MARK_ORDER.filter((mark) => shown.has(mark)).map((mark) => (
        <li key={mark} className="flex items-center gap-1" data-testid={`timeline-legend-${mark}`}>
          <SequenceMarkIcon mark={mark} className="size-3" /> {MARK_WORDS[mark]}
        </li>
      ))}
      {low && (
        <li className="flex items-center gap-1" data-testid="timeline-legend-low" title={LOW_FOR_RUN_NOTE}>
          <TimelineSign sign="low" /> {SIGN_WORDS.low}
        </li>
      )}
    </ul>
  );
}

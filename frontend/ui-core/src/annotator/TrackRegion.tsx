/**
 * The Tracks panel's region: the tracks of every sequence source the frame
 * sits in, a way along one of them, and the two writes this page makes to a
 * track — observing an object with it, and taking one off it.
 *
 * Rendered only for a frame with frame occurrences. Identical bytes imported
 * into two sequences are one asset in both, and each source keeps its own
 * tracks, so a write always names an occurrence of the track's own source.
 * Every write is the kernel's to judge (`docs/content/annotations.md`): the
 * region asks for `annotate` on the frame, the one declaration the wire makes
 * about writing here, and renders any refusal in the kernel's terms.
 * Under it, the sequence's timeline, a tracking run and its review
 * (`TrackSequenceTools`), and the followed track's corrections (`TrackRepair`):
 * splitting, merging, taking it off from a frame on. A class change and deleting
 * a track are not offered here.
 */

import { Button, DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger, cn } from "@robomous/ui-core";
import { ChevronLeft, ChevronRight, Plus } from "lucide-react";
import { useEffect, useId, useRef, type Dispatch, type JSX, type SetStateAction } from "react";

import { asApiError } from "../data/errors";
import { REFUSAL_PROSE, refusalProse } from "../data/refusals";
import { revealInScroller } from "./revealInScroller";
import { TrackRepair } from "./TrackRepair";
import { TrackSequenceTools } from "./TrackSequenceTools";
import { Withheld } from "./Withheld";
import { useBackgroundJob } from "../screens/queries";
import type { SelectedSeed } from "./propagationModel";
import { rangeFrom, runInFlight, type TrackRunSession } from "./trackRunModel";
import { frameNameIn, type TimelineAsset } from "./trackTimelineModel";
import { useSourceOccurrences } from "./trackProposalQueries";
import {
  observationOf,
  sequenceTrackLabel,
  trackAnchor,
  trackGeometryKind,
  trackName,
  trackStatusLine,
  trackStep,
  useObserveTrack,
  usePrefetchAssetOccurrences,
  useStartTrack,
  useTrackStatus,
  useUnobserveTrack,
  type FrameOccurrence,
  type ReadFailure,
  type Track,
  type TrackSequence,
} from "./trackQueries";

/** Which track the region is following, and where along it — held above the frame so it survives navigation. */
export interface TrackFocus {
  readonly trackId: string;
  /** The position last stepped to; null until a step. */
  readonly position: number | null;
  /** Observations outside the job the last step passed over. */
  readonly passed: number;
}

/** The one object a track write would name: selected alone, and drawn: a 2D shape on an image, a 3D label on a scan. */
export interface TrackCandidate {
  readonly localId: string;
  readonly labelClass: string;
  /** The object's geometry type, as the wire spells it. */
  readonly geometry: string;
  /** Why no track may follow this object, or null when one may. */
  readonly untrackable: string | null;
}

/** Why a scan's polyline cannot be on a track: the kernel follows a scan's cuboids only. */
export const SCAN_UNTRACKABLE_REASON = "A track follows a scan's cuboids only — a polyline cannot be on one.";

/**
 * A track write refused `INVALID_ANNOTATION`: the object is not one a track may follow. Said here
 * rather than in the product-wide vocabulary, where the same code also refuses edits no track names.
 */
export const TRACK_INVALID_ANNOTATION_PROSE =
  "That object cannot be on a track — a track follows an image's 2D shapes or a scan's cuboids only.";

export interface TrackRegionProps {
  readonly jobId: string;
  readonly batchId: string;
  readonly projectId: string;
  readonly assetId: string;
  readonly sequences: readonly TrackSequence[];
  /** The job's assets, in the job's order: a step lands only on one of these. */
  readonly jobAssetIds: readonly string[];
  /** The job's assets by id, with where each sits in the job and why it cannot be written, for the timeline. */
  readonly timelineAssets: ReadonlyMap<string, TimelineAsset>;
  /** `timelineAssets` holds every frame of the job; false when the job counts more than were read. */
  readonly jobAssetsComplete: boolean;
  readonly schemaVersion: number | null;
  /** A tracking run and its review, held above the frame. */
  readonly run: TrackRunSession;
  readonly onRun: Dispatch<SetStateAction<TrackRunSession>>;
  /** Why writing is withheld on this frame, or null when the wire declares `annotate`. */
  readonly withheld: string | null;
  /** Why the job takes no propagation now, from the job's declaration, or null. */
  readonly propagationWithheld?: string | null;
  /** Why adding an object to a track is withheld on this frame, or null when the wire declares `observe`. */
  readonly observeWithheld: string | null;
  /** How many objects are selected, and the one object when it is exactly one drawn shape. */
  readonly selectionCount: number;
  readonly candidate: TrackCandidate | null;
  /** The server's id for a shape on this frame, or null while it is not stored. */
  readonly serverIdOf: (localId: string) => string | null;
  /** Save first, then run `then` — only if the save stored everything. */
  readonly saveThen: (then: () => void, failed?: () => void) => void;
  /** Open the job's asset at that position, saving first, then run `then`. */
  readonly openAsset: (index: number, then: () => void) => void;
  readonly focus: TrackFocus | null;
  readonly onFocus: (focus: TrackFocus | null) => void;
  readonly colorOf: (labelClass: string) => string;
  readonly outcome: TrackOutcome | null;
  readonly onOutcome: (outcome: TrackOutcome | null) => void;
  /** A reread of the frame's occurrences or of its sources' names failed. */
  readonly readFailure: ReadFailure | null;
}

/** What the last track write came to, in words. Held above the frame, so a write that lands after a step is still said. */
export type TrackOutcome = { readonly tone: "error" | "done"; readonly text: string };

function frameWord(occurrence: FrameOccurrence, jobAssets: ReadonlyMap<string, TimelineAsset>, source: string | null = null): string {
  const name = frameNameIn(occurrence.position, jobAssets.get(occurrence.asset_id)?.index);
  return source === null ? name : `${name} in ${source}`;
}

const ROW_PX = 28;
/** A source's heading on two lines, stuck over the rows. */
const HEADING_PX = 36;
const LIST_FLOOR_PX = 13 * ROW_PX;

export function TrackRegion(props: TrackRegionProps): JSX.Element {
  const { jobId, sequences, candidate, onFocus } = props;
  const observe = useObserveTrack(jobId, props.batchId);
  const unobserve = useUnobserveTrack(jobId, props.batchId);
  const start = useStartTrack(jobId, props.batchId);
  const { outcome, onOutcome: setOutcome } = props;
  const busy = observe.isPending || unobserve.isPending || start.isPending;
  const view = regionView(props);
  const { tracks, here, focused, focusedSequence, activeSequence, candidateServerId, candidateOn } = view;
  const label = (track: Track): string => sequenceTrackLabel(track, sequences);
  const sourceName = (sourceId: string): string | null => sourceNameIn(sequences, sourceId);
  const regionId = useId();
  const list = useRef<HTMLDivElement>(null);
  const focusedId = focused?.id;
  useEffect(() => {
    const scroller = list.current;
    if (scroller === null || focusedId === undefined) return undefined;
    const reveal = (): void => {
      const row = scroller.querySelector<HTMLElement>(`[data-testid="track-row-${focusedId}"]`);
      if (row !== null) revealInScroller(row, sequences.length > 1 ? HEADING_PX : 0);
    };
    reveal();
    if (typeof ResizeObserver === "undefined") return undefined;
    // The tools under the list take height from it as their reads answer.
    const observer = new ResizeObserver(reveal);
    observer.observe(scroller);
    return () => observer.disconnect();
  }, [focusedId, sequences.length]);

  function failed(cause: unknown): void {
    setOutcome({ tone: "error", text: trackWriteRefusal(cause) });
  }

  /** Save, then hand over the object's stored id; a save that stored nothing stops here, with its own notice. */
  function withStored(then: (annotationId: string) => void): void {
    if (candidate === null) return;
    setOutcome(null);
    props.saveThen(() => {
      const stored = props.serverIdOf(candidate.localId);
      if (stored === null) setOutcome({ tone: "error", text: "That object is not saved yet — try again once it is." });
      else then(stored);
    });
  }

  const startReason = startWithheld({ withheld: props.observeWithheld, candidate, selectionCount: props.selectionCount, candidateOn, label, here, busy });
  // Said under the head only for a standing reason: a write in flight would make the line flicker.
  const startStanding = startWithheld({ withheld: props.observeWithheld, candidate, selectionCount: props.selectionCount, candidateOn, label, here, busy: false });

  function startAt(occurrence: FrameOccurrence): void {
    if (startReason !== null || candidate === null) return;
    withStored((annotationId) =>
      // `mutateAsync` and a handler pair rather than per-call callbacks: the
      // region remounts with the frame, and a per-call callback does not run
      // once its component is gone. Both setters are the page's.
      start.mutateAsync({ occurrenceId: occurrence.id, annotationId }).then((track) => {
        onFocus({ trackId: track.id, position: occurrence.position, passed: 0 });
        setOutcome({ tone: "done", text: `Started a track at ${frameWord(occurrence, props.timelineAssets, sourceName(occurrence.source_id))}` });
      }, failed),
    );
  }

  return (
    // One scroller for the tools; the list above them has its own, and gives up its height to them down to a dozen rows.
    <div className="flex min-h-0 flex-1 scroll-pb-16 flex-col gap-1 overflow-y-auto pb-2" data-testid="track-region">
      {/* The same section head as Classes and Objects: the word and its count, quiet, then the one tool. */}
      <div className="flex h-9 shrink-0 items-center gap-1.5 pr-2 pl-4">
        <span className="text-xs font-medium text-muted-foreground">Tracks</span>
        <span className="text-xs tabular-nums text-muted-foreground opacity-70" data-testid="track-count">
          {tracks.length}
        </span>
        <span className="flex-1" />
        <PositionPicker
          positions={here}
          sourceName={sourceName}
          jobAssets={props.timelineAssets}
          reason={startReason}
          testId="track-start"
          label="New track from the selected object"
          onPick={startAt}
          trigger={<Plus className="size-3.5" aria-hidden="true" />}
          iconOnly
          describedBy={startStanding === null ? undefined : `${regionId}-start-why`}
        />
      </div>
      {startStanding !== null && (
        <p className="-mt-1 pr-2 pl-4 text-xs text-muted-foreground" id={`${regionId}-start-why`} data-testid="track-start-why">
          New track: {startStanding}
        </p>
      )}

      <div
        ref={list}
        className="flex flex-col gap-1 overflow-y-auto"
        style={{ minHeight: `min(${String(LIST_FLOOR_PX)}px, ${String((tracks.length + sequences.length) * ROW_PX)}px)` }}
        data-testid="track-sources"
      >
        {sequences.map((sequence) => (
          <SequenceTracks key={sequence.sourceId} region={props} sequence={sequence} />
        ))}
      </div>

      {focused !== undefined && focusedSequence !== undefined && (
        <FocusedTrack
          {...props}
          track={focused}
          name={label(focused)}
          label={label}
          siblings={(focusedSequence.tracks ?? []).filter((one) => one.id !== focused.id)}
          here={focusedSequence.here}
          sourceName={focusedSequence.name}
          busy={busy}
          candidateServerId={candidateServerId}
          candidateOn={candidateOn}
          onObserve={(occurrence) =>
            withStored((annotationId) =>
              observe
                .mutateAsync({ trackId: focused.id, occurrenceId: occurrence.id, annotationId })
                .then(() => setOutcome({ tone: "done", text: `Added at ${frameWord(occurrence, props.timelineAssets, focusedSequence.name)}` }), failed),
            )
          }
          onUnobserve={(occurrence) => {
            setOutcome(null);
            unobserve
              .mutateAsync({ trackId: focused.id, occurrenceId: occurrence.id })
              .then(
                () =>
                  setOutcome({
                    tone: "done",
                    text: `Removed from the track at ${frameWord(occurrence, props.timelineAssets, focusedSequence.name)} — the object stays`,
                  }),
                failed,
              );
          }}
        />
      )}

      {activeSequence !== undefined && (
        <TrackSequenceTools
          jobId={jobId}
          batchId={props.batchId}
          schemaVersion={props.schemaVersion}
          sequence={activeSequence}
          track={focused ?? null}
          label={label}
          currentPosition={view.currentPosition}
          jobAssets={props.timelineAssets}
          jobAssetsComplete={props.jobAssetsComplete}
          openAsset={props.openAsset}
          onFocus={onFocus}
          session={props.run}
          onSession={props.onRun}
          withheld={props.withheld}
          saveThen={props.saveThen}
          propagationWithheld={props.propagationWithheld ?? null}
          selectedSeed={selectedSeedOf(activeSequence.here, view.currentPosition, candidate, candidateServerId)}
        />
      )}

      {props.readFailure !== null && <RetryAlert failure={props.readFailure} testId="track-read-stale" />}

      {outcome !== null && <OutcomeLine outcome={outcome} />}
    </div>
  );
}

/** The object selected on this frame, at the occurrence on screen, to seed a propagation from. */
function selectedSeedOf(
  here: readonly FrameOccurrence[],
  position: number | null,
  candidate: TrackCandidate | null,
  annotationId: string | null,
): SelectedSeed | null {
  const occurrence = here.find((one) => one.position === position) ?? here[0];
  if (candidate === null || occurrence === undefined) return null;
  return { occurrence, annotationId, labelClass: candidate.labelClass, geometry: candidate.geometry };
}

function trackWriteRefusal(cause: unknown): string {
  return asApiError(cause).code === "INVALID_ANNOTATION" ? TRACK_INVALID_ANNOTATION_PROSE : refusalProse(cause);
}

function sourceNameIn(sequences: readonly TrackSequence[], sourceId: string): string | null {
  return sequences.find((one) => one.sourceId === sourceId)?.name ?? null;
}

/** What the region shows: the tracks, the followed one and its sequence, and where the selection already sits. */
function regionView({ sequences, focus, candidate, serverIdOf, run }: TrackRegionProps) {
  const tracks = sequences.flatMap((one) => one.tracks ?? []);
  const here = sequences.flatMap((one) => one.here);
  const focused = focus === null ? undefined : tracks.find((one) => one.id === focus.trackId);
  const focusedSequence = focused === undefined ? undefined : sequences.find((one) => one.sourceId === focused.source_id);
  const activeSequence = focusedSequence ?? sequences.find((one) => one.tracks !== null) ?? sequences[0];
  const currentPosition = activeSequence === undefined ? null : positionOn(activeSequence.here, focused ?? null, focus, run.at);
  const candidateServerId = candidate === null ? null : serverIdOf(candidate.localId);
  const candidateOn = candidateServerId === null ? null : observationOf(tracks, candidateServerId);
  return { tracks, here, focused, focusedSequence, activeSequence, currentPosition, candidateServerId, candidateOn };
}

function SequenceTracks({ region, sequence }: { readonly region: TrackRegionProps; readonly sequence: TrackSequence }): JSX.Element {
  const body = (
    <>
      {sequence.tracks !== null && <TrackList {...region} tracks={sequence.tracks} />}
      {sequence.failure !== null && <RetryAlert failure={sequence.failure} testId={`track-source-failed-${sequence.sourceId}`} />}
    </>
  );
  if (sequence.heading === null) return <div className="contents">{body}</div>;
  return (
    <section className="flex flex-col gap-1" data-testid={`track-source-${sequence.sourceId}`}>
      <div className="sticky top-0 z-10 flex items-baseline gap-2 bg-popover px-2 py-0.5 text-xs text-muted-foreground">
        <span className="min-w-0 break-words font-medium" data-testid="track-source-name">
          {sequence.heading}
        </span>
        {sequence.tracks !== null && <span className="ml-auto shrink-0 tabular-nums">{sequence.tracks.length}</span>}
      </div>
      {body}
    </section>
  );
}

function RetryAlert({ failure, testId }: { readonly failure: ReadFailure; readonly testId: string }): JSX.Element {
  return (
    <p className="px-2 text-xs text-destructive" role="alert" data-testid={testId}>
      {refusalProse(failure.error)}{" "}
      <button type="button" className="underline underline-offset-2" onClick={failure.retry}>
        Try again
      </button>
    </p>
  );
}

function OutcomeLine({ outcome }: { readonly outcome: TrackOutcome }): JSX.Element {
  const error = outcome.tone === "error";
  return (
    <p
      role={error ? "alert" : "status"}
      data-testid={error ? "track-refusal" : "track-done"}
      className={cn("px-2 text-xs", error ? "text-destructive" : "text-muted-foreground")}
    >
      {outcome.text}
    </p>
  );
}

function TrackList({
  tracks,
  assetId,
  focus,
  onFocus,
  onOutcome,
  colorOf,
}: TrackRegionProps & { readonly tracks: readonly Track[] }): JSX.Element {
  if (tracks.length === 0) {
    return (
      <p className="px-2 text-xs text-muted-foreground" data-testid="tracks-empty">
        No tracks in this sequence yet.
      </p>
    );
  }
  return (
    <ul className="flex flex-col" data-testid="track-list">
      {tracks.map((track) => {
        const on = focus?.trackId === track.id;
        const observesHere = track.observations.some((one) => one.asset_id === assetId);
        return (
          <li key={track.id}>
            <button
              type="button"
              data-testid={`track-row-${track.id}`}
              aria-pressed={on}
              onClick={() => {
                onOutcome(null);
                onFocus(on ? null : { trackId: track.id, position: null, passed: 0 });
              }}
              className={cn(
                "flex h-7 w-full scroll-mt-9 items-center gap-1.5 rounded-md border-l-2 px-2 text-left text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring/30",
                on ? "border-primary bg-primary/10" : "border-transparent hover:bg-muted",
              )}
            >
              <span aria-hidden="true" className="size-2.5 shrink-0 rounded-sm" style={{ background: colorOf(track.label_class) }} />
              <span className="min-w-0 truncate">{trackName(track, tracks)}</span>
              {observesHere && (
                <span className="shrink-0 text-xs text-primary" data-testid={`track-here-${track.id}`}>
                  here
                </span>
              )}
              <span className="ml-auto shrink-0 text-xs text-muted-foreground tabular-nums">
                {track.observations.length} {track.observations.length === 1 ? "frame" : "frames"}
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function FocusedTrack({
  jobId,
  track,
  name,
  label,
  siblings,
  timelineAssets,
  run,
  onRun,
  onOutcome,
  sourceName,
  batchId,
  here,
  focus,
  onFocus,
  jobAssetIds,
  openAsset,
  projectId,
  withheld,
  observeWithheld,
  candidate,
  candidateServerId,
  candidateOn,
  busy,
  onObserve,
  onUnobserve,
}: TrackRegionProps & {
  readonly track: Track;
  readonly name: string;
  readonly label: (track: Track) => string;
  readonly siblings: readonly Track[];
  readonly sourceName: string | null;
  readonly here: readonly FrameOccurrence[];
  readonly busy: boolean;
  readonly candidateServerId: string | null;
  readonly candidateOn: ReturnType<typeof observationOf>;
  readonly onObserve: (occurrence: FrameOccurrence) => void;
  readonly onUnobserve: (occurrence: FrameOccurrence) => void;
}): JSX.Element {
  const steps = useTrackSteps({ track, here, focus, jobAssetIds, projectId });
  const rerun = useRerunFrom(track, here, run, onRun);
  const observedIds = new Set(track.observations.map((one) => one.occurrence_id));
  const observedHere = here.filter((one) => observedIds.has(one.id));
  const free = here.filter((one) => !observedIds.has(one.id));

  function go(step: TrackStep): void {
    const target = step.target;
    if (target === null) return;
    const index = jobAssetIds.indexOf(target.asset_id);
    openAsset(index, () => onFocus({ trackId: track.id, position: target.position, passed: step.skipped }));
  }

  const addReason = addWithheld({ withheld: observeWithheld, candidate, track, candidateOn: candidateServerId === null ? null : candidateOn, label, here, free, busy });

  return (
    <div className="flex flex-col gap-1.5 rounded-md bg-muted/50 px-2 py-2" data-testid="track-focus">
      <TrackStatus track={track} batchId={batchId} />

      <div className="flex items-center gap-1">
        <StepButton step={steps.previous} way="earlier" name={name} onGo={go} />
        <span className="min-w-0 flex-1 truncate text-center text-xs tabular-nums" data-testid="track-where">
          {observedHere.length > 0
            ? `On this frame at source ${observedHere.map((one) => one.position).join(", ")}`
            : "Not on this frame"}
        </span>
        <StepButton step={steps.next} way="later" name={name} onGo={go} />
      </div>

      <PassedNote track={track} focus={focus} here={here} />

      <div className="flex flex-wrap items-center gap-1">
        <PositionPicker
          positions={free}
          sourceName={() => sourceName}
          jobAssets={timelineAssets}
          reason={addReason}
          testId="track-observe"
          label="Add the selected object"
          onPick={onObserve}
          trigger="Add selected object"
        />
        {observedHere.map((occurrence) => (
          <UnobserveButton
            key={occurrence.id}
            occurrence={occurrence}
            reason={withheld ?? (busy ? "Working…" : null)}
            text={observedHere.length > 1 ? `Remove at ${frameWord(occurrence, timelineAssets, sourceName)}` : "Remove from track"}
            onUnobserve={onUnobserve}
          />
        ))}
      </div>

      <TrackRepair
        jobId={jobId}
        batchId={batchId}
        track={track}
        siblings={siblings}
        label={label}
        here={here.find((one) => one.position === steps.anchor) ?? here[0]}
        jobAssets={timelineAssets}
        withheld={withheld}
        onFocus={onFocus}
        onOutcome={onOutcome}
        rerunWithheld={rerun.withheld}
        onRerun={rerun.onRerun}
      />
    </div>
  );
}

type TrackStep = ReturnType<typeof trackStep>;

/** The followed track's anchor on this frame and its steps either way, with both targets' occurrences read ahead. */
function useTrackSteps({
  track,
  here,
  focus,
  jobAssetIds,
  projectId,
}: {
  readonly track: Track;
  readonly here: readonly FrameOccurrence[];
  readonly focus: TrackFocus | null;
  readonly jobAssetIds: readonly string[];
  readonly projectId: string;
}): { readonly anchor: number | null; readonly previous: TrackStep; readonly next: TrackStep } {
  const prefetch = usePrefetchAssetOccurrences(projectId);
  const inJob = new Set(jobAssetIds);
  const anchor = trackAnchor(track, here, focus?.trackId === track.id ? focus.position : null);
  const previous = trackStep(track, anchor ?? Number.POSITIVE_INFINITY, -1, inJob);
  const next = trackStep(track, anchor ?? Number.NEGATIVE_INFINITY, 1, inJob);
  const previousAsset = previous.target?.asset_id;
  const nextAsset = next.target?.asset_id;
  useEffect(() => {
    prefetch([previousAsset, nextAsset].filter((one) => one !== undefined));
  }, [prefetch, previousAsset, nextAsset]);
  return { anchor, previous, next };
}

/** Tracking again from a frame: withheld while a run works, and otherwise opens the run form over the range from there. */
function useRerunFrom(
  track: Track,
  here: readonly FrameOccurrence[],
  run: TrackRunSession,
  onRun: Dispatch<SetStateAction<TrackRunSession>>,
): { readonly withheld: string | null; readonly onRerun: (position: number) => void } {
  const sourceOccurrences = useSourceOccurrences(track.source_id);
  const runJob = useBackgroundJob(run.launch?.runId ?? null);
  const running = runInFlight(run.launch, run.launch === null ? undefined : runJob.data, runJob.error);
  return {
    withheld: running ? "A run is in progress — cancel it or wait for it first" : null,
    onRerun: (position) => {
      const end = Number.parseInt(run.form.end, 10);
      const range = rangeFrom(sourceOccurrences.data ?? here, position, Number.isNaN(end) ? null : end);
      onRun((now) => ({ ...now, open: true, form: { ...now.form, start: String(range.start), end: String(range.end) } }));
    },
  };
}

function TrackStatus({ track, batchId }: { readonly track: Track; readonly batchId: string }): JSX.Element {
  const status = useTrackStatus(track.id, batchId);
  const count = track.observations.length;
  let text = `${count} ${count === 1 ? "frame" : "frames"}`;
  if (status.data !== undefined) text = trackStatusLine(status.data);
  else if (status.isError) text = refusalProse(status.error);
  return (
    <p className="text-xs text-muted-foreground" data-testid="track-status" role={status.isError ? "alert" : undefined}>
      {text}
    </p>
  );
}

function StepButton({
  step,
  way,
  name,
  onGo,
}: {
  readonly step: TrackStep;
  readonly way: "earlier" | "later";
  readonly name: string;
  readonly onGo: (step: TrackStep) => void;
}): JSX.Element {
  const reason = stepReason(step, way);
  const earlier = way === "earlier";
  return (
    <Withheld reason={reason}>
      <Button
        variant="outline"
        size="icon-xs"
        aria-label={`${earlier ? "Previous" : "Next"} frame of ${name}`}
        data-testid={earlier ? "track-previous" : "track-next"}
        onClick={() => {
          if (reason === null) onGo(step);
        }}
      >
        {earlier ? <ChevronLeft className="size-3.5" aria-hidden="true" /> : <ChevronRight className="size-3.5" aria-hidden="true" />}
      </Button>
    </Withheld>
  );
}

function stepReason(step: TrackStep, way: "earlier" | "later"): string | null {
  if (step.target !== null) return null;
  return step.skipped > 0
    ? `Every ${way} frame of this track is outside this job (${step.skipped})`
    : `No ${way} frame on this track`;
}

/** Said only on the frame the last step landed on, when it passed over frames outside the job. */
function PassedNote({ track, focus, here }: { readonly track: Track; readonly focus: TrackFocus | null; readonly here: readonly FrameOccurrence[] }): JSX.Element | null {
  if (focus?.trackId !== track.id || focus.passed <= 0 || focus.position === null) return null;
  const position = focus.position;
  if (!here.some((one) => one.position === position)) return null;
  return (
    <p className="text-xs text-muted-foreground" data-testid="track-passed">
      Passed over {focus.passed} {focus.passed === 1 ? "frame" : "frames"} outside this job.
    </p>
  );
}

function UnobserveButton({
  occurrence,
  reason,
  text,
  onUnobserve,
}: {
  readonly occurrence: FrameOccurrence;
  readonly reason: string | null;
  readonly text: string;
  readonly onUnobserve: (occurrence: FrameOccurrence) => void;
}): JSX.Element {
  return (
    <Withheld reason={reason}>
      <Button
        variant="ghost"
        size="xs"
        data-testid={`track-unobserve-${occurrence.position}`}
        onClick={() => {
          if (reason === null) onUnobserve(occurrence);
        }}
      >
        {text}
      </Button>
    </Withheld>
  );
}

/**
 * Which occurrence of this frame the region stands on: the followed track's
 * anchor, else the position the timeline last opened while it is still one of
 * this frame's, else the frame's first.
 */
function positionOn(
  here: readonly FrameOccurrence[],
  track: Track | null,
  focus: TrackFocus | null,
  at: number | null,
): number | null {
  if (track !== null) return trackAnchor(track, here, focus?.trackId === track.id ? focus.position : null);
  if (at !== null && here.some((one) => one.position === at)) return at;
  return here[0]?.position ?? null;
}

interface WithheldInputs {
  readonly withheld: string | null;
  readonly candidate: TrackCandidate | null;
  readonly candidateOn: ReturnType<typeof observationOf>;
  readonly label: (track: Track) => string;
  readonly here: readonly FrameOccurrence[];
  readonly busy: boolean;
}

/** Why a new track cannot be started from the selection now, or null. */
function startWithheld(input: WithheldInputs & { readonly selectionCount: number }): string | null {
  if (input.withheld !== null) return input.withheld;
  if (input.candidate === null) {
    return input.selectionCount === 0 ? "Select an object to start a track from it" : "Select one drawn object to start a track from it";
  }
  if (input.candidate.untrackable !== null) return input.candidate.untrackable;
  if (input.candidateOn !== null) return `That object is already on ${input.label(input.candidateOn.track)}`;
  if (input.here.length === 0) return "This frame is not a position of its source";
  return input.busy ? "Working…" : null;
}

/**
 * Why the selection cannot be added to this track now, or null.
 *
 * The class is listed-and-refused, as the reassignment menu lists a class whose
 * geometry does not fit: the kernel judges it (`TRACK_CLASS_MISMATCH`), and the
 * reason says which class the track follows. A shape of another kind than the
 * track's is withheld with the kernel's own refusal (`TRACK_GEOMETRY_MISMATCH`).
 */
function addWithheld(
  input: WithheldInputs & { readonly track: Track; readonly free: readonly FrameOccurrence[] },
): string | null {
  if (input.withheld !== null) return input.withheld;
  if (input.candidate === null) return "Select one drawn object to add it";
  if (input.candidate.untrackable !== null) return input.candidate.untrackable;
  if (input.candidate.labelClass !== input.track.label_class) return `This track follows “${input.track.label_class}”`;
  const kind = input.track.geometry_kind;
  if (kind != null && trackGeometryKind(input.candidate.geometry) !== kind) return REFUSAL_PROSE.TRACK_GEOMETRY_MISMATCH ?? null;
  if (input.candidateOn !== null) return `That object is already on ${input.label(input.candidateOn.track)}`;
  if (input.here.length === 0) return "This frame is not a position of its source";
  if (input.free.length === 0) return "The track already follows an object on this frame";
  return input.busy ? "Working…" : null;
}

/**
 * A write that names a position of this frame. One position is the common case
 * and a plain button; a frame whose bytes repeat at several positions, or that
 * sits in several sources, asks which, naming the source when there is one to name.
 */
function PositionPicker({
  positions,
  sourceName,
  jobAssets,
  reason,
  testId,
  label,
  onPick,
  trigger,
  iconOnly = false,
  describedBy,
}: {
  readonly positions: readonly FrameOccurrence[];
  readonly sourceName: (sourceId: string) => string | null;
  readonly jobAssets: ReadonlyMap<string, TimelineAsset>;
  readonly reason: string | null;
  readonly testId: string;
  readonly label: string;
  readonly onPick: (occurrence: FrameOccurrence) => void;
  readonly trigger: JSX.Element | string;
  readonly iconOnly?: boolean;
  /** The visible reason the pick is withheld, for a screen reader on the control. */
  readonly describedBy?: string | undefined;
}): JSX.Element {
  const button = (
    <Button
      variant={iconOnly ? "ghost" : "outline"}
      size={iconOnly ? "icon-xs" : "xs"}
      aria-label={iconOnly ? label : undefined}
      {...(describedBy === undefined ? {} : { "aria-describedby": describedBy })}
      data-testid={testId}
      onClick={() => {
        const [only] = positions;
        if (reason === null && positions.length === 1 && only !== undefined) onPick(only);
      }}
    >
      {trigger}
    </Button>
  );
  if (reason !== null || positions.length <= 1) {
    return (
      <Withheld reason={reason} tip={iconOnly ? label : undefined}>
        {button}
      </Withheld>
    );
  }
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>{button}</DropdownMenuTrigger>
      <DropdownMenuContent align="end" data-testid={`${testId}-positions`}>
        {positions.map((occurrence) => (
          <DropdownMenuItem key={occurrence.id} data-testid={`${testId}-at-${occurrence.id}`} onSelect={() => onPick(occurrence)}>
            At {frameWord(occurrence, jobAssets, sourceName(occurrence.source_id))}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

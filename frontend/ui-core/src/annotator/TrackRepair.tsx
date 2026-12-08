/**
 * Correcting the followed track from the frame on screen: split it here, merge
 * another track of its source into it, take its observations off from here on,
 * or track again from here. Each write is the kernel's to judge and asks first;
 * none is on the undo stack, and the confirmation says so.
 */

import { Button, DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@robomous/ui-core";
import { useState, type JSX } from "react";

import { Withheld } from "./Withheld";
import { trackRunRefusal } from "./trackRunModel";
import { resetPlan, type TimelineAsset } from "./trackTimelineModel";
import { useMergeTracks, useSplitTrack, useUnobserveTrack, type FrameOccurrence, type Track } from "./trackQueries";
import type { TrackFocus, TrackOutcome } from "./TrackRegion";

export interface TrackRepairProps {
  readonly jobId: string;
  readonly batchId: string;
  readonly track: Track;
  /** The other tracks of the track's own source: a merge never spans two. */
  readonly siblings: readonly Track[];
  readonly label: (track: Track) => string;
  /** The track's source's occurrence on this frame the repair names, or undefined when the frame is not one. */
  readonly here: FrameOccurrence | undefined;
  readonly jobAssets: ReadonlyMap<string, TimelineAsset>;
  readonly withheld: string | null;
  readonly onFocus: (focus: TrackFocus | null) => void;
  readonly onOutcome: (outcome: TrackOutcome | null) => void;
  readonly onRerun: (position: number) => void;
  /** Why tracking again is withheld — a run is still working — or null. */
  readonly rerunWithheld: string | null;
}

type Pending =
  | { readonly kind: "split" }
  | { readonly kind: "merge"; readonly absorbed: Track }
  | { readonly kind: "reset" };

const OFF_THE_STACK = "Stored at once — undo does not take it back.";

export function TrackRepair(props: TrackRepairProps): JSX.Element {
  const { track, here, label } = props;
  const split = useSplitTrack(props.jobId, props.batchId);
  const merge = useMergeTracks(props.jobId, props.batchId);
  const unobserve = useUnobserveTrack(props.jobId, props.batchId);
  const [pending, setPending] = useState<Pending | null>(null);
  const [resetting, setResetting] = useState(false);
  const busy = split.isPending || merge.isPending || unobserve.isPending || resetting;
  const name = label(track);
  const plan = here === undefined ? null : resetPlan(track, here.position, props.jobAssets);
  const base = props.withheld ?? (here === undefined ? "This frame is not a position of the track's sequence" : busy ? "Working…" : null);
  const resetReason = base ?? (plan !== null && plan.remove.length === 0 ? (plan.kept.length > 0 ? "Every frame of this track from here on is settled or outside this job" : "The track has no frame from here on") : null);
  const mergeReason = base ?? (props.siblings.length === 0 ? "No other track of this sequence to merge" : null);
  const rerunReason = here === undefined ? "This frame is not a position of the track's sequence" : props.rerunWithheld;

  function failed(cause: unknown): void {
    props.onOutcome({ tone: "error", text: trackRunRefusal(cause) });
  }

  function confirm(): void {
    const now = pending;
    setPending(null);
    if (now === null || here === undefined) return;
    props.onOutcome(null);
    if (now.kind === "split") {
      split.mutateAsync({ trackId: track.id, occurrenceId: here.id }).then((answer) => {
        props.onFocus({ trackId: answer.created.id, position: here.position, passed: 0 });
        props.onOutcome({ tone: "done", text: `Split ${name} at frame ${here.position} — that frame and every later one are a new track now. ${OFF_THE_STACK}` });
      }, failed);
      return;
    }
    if (now.kind === "merge") {
      const absorbedName = label(now.absorbed);
      merge.mutateAsync({ trackId: track.id, absorbedId: now.absorbed.id }).then(() => {
        props.onOutcome({ tone: "done", text: `Merged ${absorbedName} into ${name}. ${OFF_THE_STACK}` });
      }, failed);
      return;
    }
    if (plan === null) return;
    void reset(plan.remove.map((one) => one.occurrence_id));
  }

  async function reset(occurrenceIds: readonly string[]): Promise<void> {
    setResetting(true);
    let removed = 0;
    try {
      for (const occurrenceId of occurrenceIds) {
        await unobserve.mutateAsync({ trackId: track.id, occurrenceId });
        removed += 1;
      }
      props.onOutcome({ tone: "done", text: `Removed ${removed} ${removed === 1 ? "frame" : "frames"} from ${name} — the objects stay. ${OFF_THE_STACK}` });
    } catch (cause) {
      props.onOutcome({
        tone: "error",
        text: `Removed ${removed} of ${occurrenceIds.length} frames from ${name}, then: ${trackRunRefusal(cause)}`,
      });
    } finally {
      setResetting(false);
    }
  }

  return (
    <div className="flex flex-col gap-1" data-testid="track-repair">
      <span className="text-xs font-medium text-muted-foreground">Correct from this frame</span>
      <div className="flex flex-wrap items-center gap-1">
        <Withheld reason={base}>
          <Button variant="outline" size="xs" className="pointer-coarse:h-10" data-testid="track-split" onClick={() => base === null && setPending({ kind: "split" })}>
            Split here
          </Button>
        </Withheld>
        {mergeReason === null ? (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="outline" size="xs" className="pointer-coarse:h-10" data-testid="track-merge">
                Merge…
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start" data-testid="track-merge-choices">
              {props.siblings.map((one) => (
                <DropdownMenuItem key={one.id} data-testid={`track-merge-${one.id}`} onSelect={() => setPending({ kind: "merge", absorbed: one })}>
                  {label(one)} · {one.observations.length} {one.observations.length === 1 ? "frame" : "frames"}
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
        ) : (
          <Withheld reason={mergeReason}>
            <Button variant="outline" size="xs" className="pointer-coarse:h-10" data-testid="track-merge">
              Merge…
            </Button>
          </Withheld>
        )}
        <Withheld reason={resetReason}>
          <Button variant="outline" size="xs" className="pointer-coarse:h-10" data-testid="track-reset" onClick={() => resetReason === null && setPending({ kind: "reset" })}>
            Reset from here
          </Button>
        </Withheld>
        <Withheld reason={rerunReason}>
          <Button
            variant="ghost"
            size="xs"
            className="pointer-coarse:h-10"
            data-testid="track-rerun"
            onClick={() => rerunReason === null && here !== undefined && props.onRerun(here.position)}
          >
            Track again from here
          </Button>
        </Withheld>
      </div>

      {pending !== null && here !== undefined && (
        <div role="alertdialog" aria-label="Confirm the track change" className="flex flex-col gap-1.5 rounded-md border border-border bg-background px-2 py-1.5 text-xs" data-testid="track-repair-confirm">
          <p>{question(pending, name, here.position, label, plan)}</p>
          {pending.kind === "reset" && plan !== null && plan.kept.length > 0 && (
            <ul className="text-muted-foreground" data-testid="track-reset-kept">
              {plan.kept.map(({ observation, reason }) => (
                <li key={observation.occurrence_id}>
                  Frame {observation.position} stays: {reason}
                </li>
              ))}
            </ul>
          )}
          <p className="text-muted-foreground">{OFF_THE_STACK}</p>
          <div className="flex gap-1">
            <Button size="xs" variant={pending.kind === "reset" ? "destructive" : "default"} className="pointer-coarse:h-10" data-testid="track-repair-yes" onClick={confirm}>
              {pending.kind === "split" ? "Split" : pending.kind === "merge" ? "Merge" : "Remove"}
            </Button>
            <Button size="xs" variant="ghost" className="pointer-coarse:h-10" data-testid="track-repair-no" onClick={() => setPending(null)}>
              Keep as is
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

function question(
  pending: Pending,
  name: string,
  position: number,
  label: (track: Track) => string,
  plan: ReturnType<typeof resetPlan> | null,
): string {
  if (pending.kind === "split") return `Split ${name} at frame ${position}? This frame and every later one move to a new track of the same class.`;
  if (pending.kind === "merge") {
    const count = pending.absorbed.observations.length;
    return `Merge ${label(pending.absorbed)} into ${name}? Its ${count} ${count === 1 ? "frame moves" : "frames move"} onto ${name}, and ${label(pending.absorbed)} is deleted.`;
  }
  const count = plan?.remove.length ?? 0;
  return `Remove ${count} ${count === 1 ? "frame" : "frames"} of ${name} from frame ${position} on? The objects stay on their frames.`;
}

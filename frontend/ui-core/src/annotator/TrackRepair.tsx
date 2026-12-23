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
import { frameName, frameNameIn, resetPlan, type TimelineAsset } from "./trackTimelineModel";
import { useMergeTracks, useSplitTrack, useUnobserveTrackMany, type FrameOccurrence, type Track } from "./trackQueries";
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
  const name = label(track);
  const writes = useRepairWrites(props, name);
  const [pending, setPending] = useState<Pending | null>(null);
  const plan = here === undefined ? null : resetPlan(track, here.position, props.jobAssets);
  const reasons = repairReasons(props, writes.busy, plan);

  function confirm(): void {
    const now = pending;
    setPending(null);
    if (now === null || here === undefined) return;
    writes.apply(now, here, plan);
  }

  return (
    <div className="flex flex-col gap-1" data-testid="track-repair">
      <span className="text-xs font-medium text-muted-foreground">Correct from this frame</span>
      <div className="flex flex-wrap items-center gap-1">
        <Withheld reason={reasons.base}>
          <Button variant="outline" size="xs" className="pointer-coarse:h-10" data-testid="track-split" onClick={() => reasons.base === null && setPending({ kind: "split" })}>
            Split here
          </Button>
        </Withheld>
        <MergeControl reason={reasons.merge} siblings={props.siblings} label={label} onChoose={(absorbed) => setPending({ kind: "merge", absorbed })} />
        <Withheld reason={reasons.reset}>
          <Button variant="outline" size="xs" className="pointer-coarse:h-10" data-testid="track-reset" onClick={() => reasons.reset === null && setPending({ kind: "reset" })}>
            Reset from here
          </Button>
        </Withheld>
        <Withheld reason={reasons.rerun}>
          <Button
            variant="ghost"
            size="xs"
            className="pointer-coarse:h-10"
            data-testid="track-rerun"
            onClick={() => reasons.rerun === null && here !== undefined && props.onRerun(here.position)}
          >
            Track again from here
          </Button>
        </Withheld>
      </div>

      {pending !== null && here !== undefined && (
        <RepairConfirm
          question={question(pending, name, frameNameIn(here.position, props.jobAssets.get(here.asset_id)?.index), label, plan)}
          pending={pending}
          plan={plan}
          jobAssets={props.jobAssets}
          onYes={confirm}
          onNo={() => setPending(null)}
        />
      )}
    </div>
  );
}

const NOT_A_POSITION = "This frame is not a position of the track's sequence";

function repairReasons(
  { withheld, here, siblings, rerunWithheld }: TrackRepairProps,
  busy: boolean,
  plan: ReturnType<typeof resetPlan> | null,
): { readonly base: string | null; readonly reset: string | null; readonly merge: string | null; readonly rerun: string | null } {
  const base = withheld ?? (here === undefined ? NOT_A_POSITION : busy ? "Working…" : null);
  const nothingToReset =
    plan !== null && plan.remove.length === 0
      ? plan.kept.length > 0
        ? "Every frame of this track from here on is settled or outside this job"
        : "The track has no frame from here on"
      : null;
  return {
    base,
    reset: base ?? nothingToReset,
    merge: base ?? (siblings.length === 0 ? "No other track of this sequence to merge" : null),
    rerun: here === undefined ? NOT_A_POSITION : rerunWithheld,
  };
}

/** The three writes a confirmation can make, and whether one is still working. */
function useRepairWrites(
  props: TrackRepairProps,
  name: string,
): { readonly busy: boolean; readonly apply: (now: Pending, here: FrameOccurrence, plan: ReturnType<typeof resetPlan> | null) => void } {
  const { track, label } = props;
  const split = useSplitTrack(props.jobId, props.batchId);
  const merge = useMergeTracks(props.jobId, props.batchId);
  const reset = useResetFromHere(props, name);

  function failed(cause: unknown): void {
    props.onOutcome({ tone: "error", text: trackRunRefusal(cause) });
  }

  function apply(now: Pending, here: FrameOccurrence, plan: ReturnType<typeof resetPlan> | null): void {
    props.onOutcome(null);
    if (now.kind === "split") {
      split.mutateAsync({ trackId: track.id, occurrenceId: here.id }).then((answer) => {
        props.onFocus({ trackId: answer.created.id, position: here.position, passed: 0 });
        props.onOutcome({ tone: "done", text: `Split ${name} at ${frameNameIn(here.position, props.jobAssets.get(here.asset_id)?.index)} — that frame and every later one are a new track now. ${OFF_THE_STACK}` });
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
    void reset.run(plan.remove.map((one) => one.occurrence_id));
  }

  return { busy: split.isPending || merge.isPending || reset.busy, apply };
}

/** Take the track off every planned frame in one request: all of them or, on a refusal, none. */
function useResetFromHere(
  { jobId, batchId, track, onOutcome }: TrackRepairProps,
  name: string,
): { readonly busy: boolean; readonly run: (occurrenceIds: readonly string[]) => Promise<void> } {
  const unobserve = useUnobserveTrackMany(jobId, batchId);

  async function run(occurrenceIds: readonly string[]): Promise<void> {
    try {
      await unobserve.mutateAsync({ trackId: track.id, occurrenceIds });
      onOutcome({ tone: "done", text: `Removed ${occurrenceIds.length} ${occurrenceIds.length === 1 ? "frame" : "frames"} from ${name} — the objects stay. ${OFF_THE_STACK}` });
    } catch (cause) {
      onOutcome({ tone: "error", text: `Nothing was removed from ${name}: ${trackRunRefusal(cause)}` });
    }
  }

  return { busy: unobserve.isPending, run };
}

function MergeControl({
  reason,
  siblings,
  label,
  onChoose,
}: {
  readonly reason: string | null;
  readonly siblings: readonly Track[];
  readonly label: (track: Track) => string;
  readonly onChoose: (absorbed: Track) => void;
}): JSX.Element {
  const trigger = (
    <Button variant="outline" size="xs" className="pointer-coarse:h-10" data-testid="track-merge">
      Merge…
    </Button>
  );
  if (reason !== null) return <Withheld reason={reason}>{trigger}</Withheld>;
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>{trigger}</DropdownMenuTrigger>
      <DropdownMenuContent align="start" data-testid="track-merge-choices">
        {siblings.map((one) => (
          <DropdownMenuItem key={one.id} data-testid={`track-merge-${one.id}`} onSelect={() => onChoose(one)}>
            {label(one)} · {one.observations.length} {one.observations.length === 1 ? "frame" : "frames"}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

const YES_WORD: Readonly<Record<Pending["kind"], string>> = { split: "Split", merge: "Merge", reset: "Remove" };

/** Inline and non-modal: the frame and the track stay in view while the change is weighed. */
function RepairConfirm({
  question: asked,
  pending,
  plan,
  jobAssets,
  onYes,
  onNo,
}: {
  readonly question: string;
  readonly pending: Pending;
  readonly plan: ReturnType<typeof resetPlan> | null;
  readonly jobAssets: ReadonlyMap<string, TimelineAsset>;
  readonly onYes: () => void;
  readonly onNo: () => void;
}): JSX.Element {
  const kept = pending.kind === "reset" && plan !== null ? plan.kept : [];
  return (
    <dialog
      open
      role="alertdialog"
      aria-label="Confirm the track change"
      className="static m-0 flex w-full max-w-none flex-col gap-1.5 rounded-md border border-border bg-background px-2 py-1.5 text-xs text-inherit"
      data-testid="track-repair-confirm"
    >
      <p>{asked}</p>
      {kept.length > 0 && (
        <ul className="text-muted-foreground" data-testid="track-reset-kept">
          {kept.map(({ observation, reason }) => (
            <li key={observation.occurrence_id}>
              {frameName(observation.position, jobAssets.get(observation.asset_id)?.index)} stays: {reason}
            </li>
          ))}
        </ul>
      )}
      <p className="text-muted-foreground">{OFF_THE_STACK}</p>
      <div className="flex gap-1">
        <Button size="xs" variant={pending.kind === "reset" ? "destructive" : "default"} className="pointer-coarse:h-10" data-testid="track-repair-yes" onClick={onYes}>
          {YES_WORD[pending.kind]}
        </Button>
        <Button size="xs" variant="ghost" className="pointer-coarse:h-10" data-testid="track-repair-no" onClick={onNo}>
          Keep as is
        </Button>
      </div>
    </dialog>
  );
}

function question(
  pending: Pending,
  name: string,
  at: string,
  label: (track: Track) => string,
  plan: ReturnType<typeof resetPlan> | null,
): string {
  if (pending.kind === "split") return `Split ${name} at ${at}? This frame and every later one move to a new track of the same class.`;
  if (pending.kind === "merge") {
    const count = pending.absorbed.observations.length;
    return `Merge ${label(pending.absorbed)} into ${name}? Its ${count} ${count === 1 ? "frame moves" : "frames move"} onto ${name}, and ${label(pending.absorbed)} is deleted.`;
  }
  const count = plan?.remove.length ?? 0;
  return `Remove ${count} ${count === 1 ? "frame" : "frames"} of ${name} from ${at} on? The objects stay on their frames.`;
}

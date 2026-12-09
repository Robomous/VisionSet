import type { JSX } from "react";
import { outstandingWork } from "../screens/batchState";
import { assetNoun, type Modality } from "../lib/assetNoun";
import type { AssetProgress } from "./jobQueries";

/** The counts the progress readout needs — the wire's six, and the total. */
export type JobCounts = Readonly<Record<AssetProgress, number>> & { readonly total: number };

/** A count that rolls in when it changes, so progress reads as movement. */
function RollingNumber({ value }: { readonly value: number }): JSX.Element {
  return (
    <span className="inline-flex overflow-hidden tabular-nums">
      {/* A new element per value: the keyframe runs once, on arrival. */}
      <span key={value} className="vs-roll">
        {value}
      </span>
    </span>
  );
}

/**
 * The settled share as a ring — Paper's counter. The arc eases to its length,
 * and closes in `success`.
 */
function SettledRing({ settled, total }: { readonly settled: number; readonly total: number }): JSX.Element {
  const length = 2 * Math.PI * 8.25;
  const share = total === 0 ? 0 : settled / total;
  return (
    <svg viewBox="0 0 20 20" className="size-4 shrink-0" aria-hidden="true">
      <circle cx="10" cy="10" r="8.25" fill="none" className="stroke-border" strokeWidth="2" />
      <circle
        cx="10"
        cy="10"
        r="8.25"
        transform="rotate(-90 10 10)"
        fill="none"
        className="stroke-success transition-[stroke-dasharray] duration-300 ease-[cubic-bezier(0.23,1,0.32,1)] motion-reduce:transition-none"
        strokeWidth="2"
        strokeLinecap="round"
        strokeDasharray={share === 0 ? `0 ${length}` : `${share * length} ${length}`}
      />
    </svg>
  );
}


/**
 * The job's progress — the one place it is shown, as a ring and a count.
 *
 * **Settled is the product's own word**: `SETTLED_PROGRESS` is `{annotated,
 * skipped, accepted}`, and `outstandingWork` is the other three — so settled is
 * the total less that, never a second definition. A readout of `annotated`
 * alone would go backwards when a frame is accepted, which is the one thing a
 * progress readout must never do. A readout and nothing more: the breakdown by
 * state is the job review's, one key (`R`) away.
 */
export function JobProgress({ counts, modality }: { readonly counts: JobCounts | null; readonly modality: Modality }): JSX.Element {
  if (counts === null) {
    return (
      <span className="px-2 text-sm text-muted-foreground" data-testid="job-progress">
        —
      </span>
    );
  }
  const settled = Math.max(0, counts.total - outstandingWork(counts));
  return (
    <span
      role="img"
      className="flex h-7 items-center gap-1.5 rounded-full bg-muted pr-2.5 pl-1.5 text-[13px]"
      aria-label={`${settled} of ${counts.total} ${assetNoun(modality, counts.total)} settled`}
      data-testid="job-progress"
      data-settled={settled}
    >
      <SettledRing settled={settled} total={counts.total} />
      {/* Read as `12 / 48 settled`; the spaces are margins, so the text is `12/48`. */}
      <span className="tabular-nums" aria-hidden="true">
        <span className="font-medium">
          <RollingNumber value={settled} />
        </span>
        <span className="text-muted-foreground">
          <span className="mx-1">/</span>
          {counts.total}
          <span className="@max-[56rem]:hidden"> settled</span>
        </span>
      </span>
    </span>
  );
}

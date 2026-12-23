/**
 * The keyboard and pointer contract every bucket chart shares: one tab stop (the
 * selected bucket, else the last one walked to), the arrows and Home/End walk,
 * Enter or Space selects, Escape clears.
 */

import { useRef, useState, type KeyboardEvent, type RefObject } from "react";

import type { AnalyticsBucket, AnalyticsResult } from "../../analyticsQueries";
import type { AnalyticsAction, AnalyticsViewState, SelectedBucket } from "./analyticsState";
import { bucketId } from "./analyticsWords";

/** What every rendering of one answer's buckets is handed. */
export interface BucketChartProps {
  readonly result: AnalyticsResult;
  readonly state: AnalyticsViewState;
  readonly dispatch: (action: AnalyticsAction) => void;
  /** The ids of the buckets whose tokens hold the picked occurrence's asset, read from the server. */
  readonly holding: ReadonlySet<string>;
}

export function selectionOf(bucket: AnalyticsBucket, label: string): SelectedBucket {
  return { id: bucketId(bucket), label, token: bucket.selection.token, assets: bucket.selection.assets };
}

export interface BucketListbox<E extends HTMLElement> {
  readonly ref: RefObject<E | null>;
  readonly tabStop: number;
  readonly press: (at: number) => void;
  /** Focus arrived at an option by another way than its keys. */
  readonly reach: (at: number) => void;
  readonly onKey: (event: KeyboardEvent<HTMLElement>, at: number) => void;
}

export function useBucketListbox<E extends HTMLElement>(
  count: number,
  selectedAt: number,
  choose: (at: number) => void,
  dispatch: (action: AnalyticsAction) => void,
  selected: boolean,
): BucketListbox<E> {
  const ref = useRef<E>(null);
  const [active, setActive] = useState(0);
  const tabStop = selectedAt >= 0 ? selectedAt : Math.min(active, count - 1);

  function move(to: number): void {
    const next = Math.max(0, Math.min(count - 1, to));
    setActive(next);
    ref.current?.querySelectorAll<HTMLElement>('[role="option"]')[next]?.focus();
  }

  function onKey(event: KeyboardEvent<HTMLElement>, at: number): void {
    const moves: Record<string, number> = { ArrowDown: at + 1, ArrowRight: at + 1, ArrowUp: at - 1, ArrowLeft: at - 1, Home: 0, End: count - 1 };
    const to = moves[event.key];
    if (to !== undefined) move(to);
    else if (event.key === "Enter" || event.key === " ") choose(at);
    else if (event.key === "Escape" && selected) dispatch({ type: "bucket", bucket: null });
    else return;
    event.preventDefault();
  }

  function press(at: number): void {
    setActive(at);
    choose(at);
  }

  return { ref, tabStop, press, reach: setActive, onKey };
}

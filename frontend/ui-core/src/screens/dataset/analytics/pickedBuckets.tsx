/**
 * Which of the answer's buckets hold the asset picked in the gallery. Each lookup
 * reads the whole scope on the server, so buckets are asked in batches, and what
 * was not asked, could not be read or is too large to walk is never counted as a no.
 */

import { useRef, useState, type JSX } from "react";

import { Button } from "@robomous/ui-core";

import { formatCount } from "../../../lib/format";
import { useBucketMembers, type AnalyticsBucket, type AnalyticsResult, type OccurrenceRef } from "../../analyticsQueries";
import { bucketId } from "./analyticsWords";
import type { ChartNoun } from "./spatialCells";

export const CHECK_BATCH = 50;

export interface PickedBuckets {
  /** False while there is no whole answer to look in. */
  readonly ready: boolean;
  readonly holding: ReadonlySet<string>;
  readonly checking: boolean;
  /** Buckets whose assets were read, of the loaded ones that hold any. */
  readonly checked: number;
  readonly checkable: number;
  /** Loaded buckets not asked about yet. */
  readonly remaining: number;
  readonly tooLarge: number;
  readonly unreadable: Error | undefined;
  readonly partial: boolean;
  readonly checkMore: () => void;
}

function checkOrder(buckets: readonly AnalyticsBucket[], selectedId: string | undefined): readonly AnalyticsBucket[] {
  const last = (one: AnalyticsBucket): number => (bucketId(one) === selectedId ? 0 : 1);
  return buckets.filter((one) => one.assets > 0).sort((a, b) => last(a) - last(b) || b.assets - a.assets);
}

interface Plan {
  readonly key: string;
  readonly count: number;
  readonly ids: ReadonlySet<string>;
}

/**
 * The buckets to ask about: the selected one, then the most assets first, up to
 * the count allowed. One already asked about keeps its place when a page loaded
 * later ranks above it, so its mark never goes away.
 */
export function usePickedBuckets(result: AnalyticsResult | undefined, picked: OccurrenceRef | null, selectedId: string | undefined, measuredKey: string): PickedBuckets {
  const key = `${measuredKey}\u0000${picked?.asset_id ?? ""}\u0000${picked?.occurrence_id ?? ""}`;
  const [held, setPlan] = useState<Plan>({ key, count: CHECK_BATCH, ids: new Set() });
  const plan: Plan = held.key === key ? held : { key, count: CHECK_BATCH, ids: new Set() };

  const ready = picked !== null && result !== undefined;
  const order = ready ? checkOrder(result.buckets, selectedId) : [];
  const asked = [...order.filter((one) => plan.ids.has(bucketId(one))), ...order.filter((one) => !plan.ids.has(bucketId(one)))].slice(0, plan.count);
  const ids = new Set(asked.map(bucketId));
  if (plan !== held || ids.size !== plan.ids.size || [...ids].some((one) => !plan.ids.has(one))) setPlan({ ...plan, ids });
  const members = useBucketMembers(asked.map((one) => one.selection.token), ready);

  const holding = new Set<string>();
  let checked = 0;
  let tooLarge = 0;
  asked.forEach((bucket, at) => {
    const answer = members[at]?.data;
    if (answer === undefined) return;
    if (answer.assets === null) {
      tooLarge++;
      return;
    }
    checked++;
    if (picked !== null && answer.assets.has(picked.asset_id)) holding.add(bucketId(bucket));
  });
  return {
    ready,
    holding,
    checking: members.some((one) => one.isPending),
    checked,
    checkable: order.length,
    remaining: order.length - asked.length,
    tooLarge,
    unreadable: members.find((one) => one.isError)?.error ?? undefined,
    partial: result !== undefined && result.next_cursor !== null,
    checkMore: () => setPlan({ ...plan, count: asked.length + CHECK_BATCH }),
  };
}

export function pickedWords(found: PickedBuckets, noun: ChartNoun): string {
  if (!found.ready) return "1 picked";
  if (found.checking) return `1 picked, finding its ${noun}s…`;
  const count = found.holding.size;
  const counted = `${formatCount(count)} ${count === 1 ? noun : `${noun}s`}`;
  const allLoaded = found.checked === found.checkable;
  if (allLoaded && !found.partial) return `1 picked, in ${counted}`;
  if (count > 0) return `1 picked, in at least ${counted}`;
  return `1 picked, not in the ${noun}s ${allLoaded ? "shown" : "checked"}`;
}

export function CheckMore({ found, noun }: { readonly found: PickedBuckets; readonly noun: ChartNoun }): JSX.Element | null {
  const note = useRef<HTMLParagraphElement>(null);
  if (!found.ready || found.checkable <= CHECK_BATCH) return null;
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-muted-foreground">
      <p ref={note} tabIndex={-1} className="tabular-nums outline-none" data-testid="analytics-checked">
        {formatCount(found.checked)} of {formatCount(found.checkable)} {noun}s checked for the picked asset.
      </p>
      {found.remaining > 0 && (
        <Button
          variant="outline"
          size="sm"
          aria-disabled={found.checking || undefined}
          className="aria-disabled:opacity-50"
          data-testid="analytics-check-more"
          onClick={() => {
            if (found.checking) return;
            // The last batch takes this button away with it.
            if (found.remaining <= CHECK_BATCH) note.current?.focus();
            found.checkMore();
          }}
        >
          Check {formatCount(Math.min(CHECK_BATCH, found.remaining))} more
        </Button>
      )}
    </div>
  );
}

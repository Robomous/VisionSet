/** The rest of an answer longer than one page: read in full for the spatial grid, on request for every other chart. */

import { useEffect, useRef, type JSX, type RefObject } from "react";

import { Button, Spinner } from "@robomous/ui-core";

import { asApiError } from "../../../data/errors";
import { refusalProse } from "../../../data/refusals";
import { formatCount } from "../../../lib/format";
import { ErrorState, LoadingState } from "../../../patterns/AsyncStates";
import type { AnalyticsResult, useAnalyticsQuery } from "../../analyticsQueries";
import { awaitsWholeGrid } from "./spatialCells";

type AnalyticsQuery = ReturnType<typeof useAnalyticsQuery>;

/** A cursor the evidence moved past cannot be read again: only a fresh first page can. */
function onward(query: AnalyticsQuery): { readonly restart: boolean; readonly label: string; readonly run: () => void } {
  const code = asApiError(query.error).code;
  const restart = !query.isFetchNextPageError || code === "ANALYTICS_SELECTION_STALE" || code === "ANALYTICS_TOKEN_INVALID";
  return restart ? { restart, label: "Measure again", run: () => void query.refetch() } : { restart, label: "Try again", run: () => void query.fetchNextPage({ cancelRefetch: false }) };
}

export function useWholeGrid({ data, isPlaceholderData, isFetching, isError, hasNextPage, fetchNextPage }: AnalyticsQuery): void {
  const wanted = data !== undefined && awaitsWholeGrid(data) && hasNextPage && !isPlaceholderData && !isFetching && !isError;
  useEffect(() => {
    if (wanted) void fetchNextPage({ cancelRefetch: false });
  }, [wanted, fetchNextPage]);
}

export function UnfinishedGrid({ query }: { readonly query: AnalyticsQuery }): JSX.Element {
  if (!query.isError || query.isFetching) return <LoadingState rows={6} label="Measuring" />;
  const next = onward(query);
  return <ErrorState message={refusalProse(query.error)} retryLabel={next.label} onRetry={next.run} />;
}

export function MoreBuckets({ query, result, chart }: { readonly query: AnalyticsQuery; readonly result: AnalyticsResult; readonly chart: RefObject<HTMLElement | null> }): JSX.Element | null {
  const shown = result.buckets.length;
  const focusFrom = useRef<number | null>(null);

  useEffect(() => {
    const from = focusFrom.current;
    if (from === null || shown <= from) return;
    focusFrom.current = null;
    chart.current?.querySelectorAll<HTMLElement>('[role="option"]')[from]?.focus();
  }, [shown, chart]);

  if (result.next_cursor === null) return null;
  const refused = query.isError && !query.isFetching ? onward(query) : null;
  const busy = query.isFetching && !query.isPlaceholderData;
  return (
    <div className="flex flex-col items-start gap-2 text-xs text-muted-foreground" data-testid="analytics-more">
      <p className="text-pretty">Only the first {formatCount(shown)} bars are shown; those not shown may be longer.</p>
      {refused !== null && (
        <p role="alert" className="text-pretty text-destructive" data-testid="analytics-more-refused">
          {refusalProse(query.error)}
        </p>
      )}
      <Button
        variant="outline"
        size="sm"
        disabled={query.isPlaceholderData}
        aria-disabled={busy || undefined}
        aria-busy={busy || undefined}
        className="aria-disabled:opacity-50"
        data-testid="analytics-show-more"
        onBlur={() => {
          focusFrom.current = null;
        }}
        onClick={(event) => {
          if (busy) return;
          focusFrom.current = refused?.restart !== true && document.activeElement === event.currentTarget ? shown : null;
          if (refused === null) void query.fetchNextPage({ cancelRefetch: false });
          else refused.run();
        }}
      >
        {query.isFetchingNextPage && <Spinner aria-hidden="true" className="size-3.5" />}
        {refused?.label ?? "Show more"}
      </Button>
    </div>
  );
}

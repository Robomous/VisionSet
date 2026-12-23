/**
 * Keeps the selected bar on the answer: by its key across a re-read, and, for a
 * saved view just opened, by reading pages until its bar is there or they end.
 */

import { useEffect } from "react";

import type { AnalyticsResult, useAnalyticsQuery } from "../../analyticsQueries";
import type { AnalyticsAction, AnalyticsViewState } from "./analyticsState";
import { bucketId } from "./analyticsWords";
import { selectionOf } from "./bucketListbox";
import { barName } from "./histogramBins";

export function useHeldBucket(
  { bucket, saved }: AnalyticsViewState,
  measured: AnalyticsResult | undefined,
  { isPlaceholderData, isFetching, isError, fetchNextPage }: ReturnType<typeof useAnalyticsQuery>,
  dispatch: (action: AnalyticsAction) => void,
): void {
  const sought = saved?.step === "seeking" ? saved.bucket : null;
  const idle = !isPlaceholderData && !isFetching && !isError;
  useEffect(() => {
    if (sought === null || measured === undefined || isPlaceholderData) return;
    const found = measured.buckets.find((one) => one.key === sought);
    if (found !== undefined) dispatch({ type: "sought", bucket: selectionOf(found, barName(measured, found)) });
    else if (measured.next_cursor === null) dispatch({ type: "sought", bucket: null });
    else if (idle) void fetchNextPage({ cancelRefetch: false });
  }, [sought, measured, isPlaceholderData, idle, fetchNextPage, dispatch]);

  // A re-read answer mints new tokens.
  useEffect(() => {
    if (measured === undefined || bucket === null) return;
    const same = measured.buckets.find((one) => bucketId(one) === bucket.id);
    if (same === undefined) dispatch({ type: "bucket", bucket: null });
    else if (same.selection.token !== bucket.token) dispatch({ type: "rebucket", token: same.selection.token, assets: same.selection.assets });
  }, [measured, bucket, dispatch]);
}

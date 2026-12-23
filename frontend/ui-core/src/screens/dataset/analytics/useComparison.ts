/** The comparison the view is asking for, and the selection held on it across a re-read. */

import { useEffect } from "react";

import { useAnalyticsComparison, type AnalyticsComparison } from "../../analyticsQueries";
import type { DatasetVersion } from "../versions";
import type { AnalyticsAction, AnalyticsViewState } from "./analyticsState";
import { comparisonBody } from "./compareSides";
import { heldSelection } from "./compareWords";

export interface ComparisonRead {
  readonly query: ReturnType<typeof useAnalyticsComparison>;
  /** The answer to show; undefined while there is none, or the last read was refused. */
  readonly data: AnalyticsComparison | undefined;
  /** Both sides still name something. */
  readonly asked: boolean;
}

export function useComparison(state: AnalyticsViewState, versions: readonly DatasetVersion[], datasetId: string | undefined, dispatch: (action: AnalyticsAction) => void): ComparisonRead {
  const body = comparisonBody(state, versions, datasetId);
  const query = useAnalyticsComparison(datasetId, body);
  const data = body === undefined || query.isError ? undefined : query.data;
  const { bucket } = state;
  const settled = query.isPlaceholderData ? undefined : data;

  // A re-read answer mints new tokens for the same buckets.
  useEffect(() => {
    if (settled === undefined || bucket === null) return;
    const same = heldSelection(settled, bucket.id);
    if (same === undefined) dispatch({ type: "bucket", bucket: null });
    else if (same.token !== bucket.token) dispatch({ type: "rebucket", token: same.token, assets: same.assets });
  }, [settled, bucket, dispatch]);

  return { query, data, asked: body !== undefined };
}

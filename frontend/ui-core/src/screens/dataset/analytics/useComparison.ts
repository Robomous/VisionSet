/** The comparison the view is asking for, and the selection held on it across a re-read. */

import { useAnalyticsComparison, type AnalyticsComparison } from "../../analyticsQueries";
import type { DatasetVersion } from "../versions";
import type { AnalyticsViewState } from "./analyticsState";
import { comparisonBody } from "./compareSides";
import { heldSelection } from "./compareWords";

export interface ComparisonRead {
  readonly query: ReturnType<typeof useAnalyticsComparison>;
  /** The answer to show; undefined while there is none, or the last read was refused. */
  readonly data: AnalyticsComparison | undefined;
  /** Both sides still name something. */
  readonly asked: boolean;
  /** The view's state, its selection as this answer mints it: a re-read answer names the same buckets by new tokens. */
  readonly state: AnalyticsViewState;
}

export function useComparison(state: AnalyticsViewState, versions: readonly DatasetVersion[], datasetId: string | undefined): ComparisonRead {
  const body = comparisonBody(state, versions, datasetId);
  const query = useAnalyticsComparison(datasetId, body);
  const data = body === undefined || query.isError ? undefined : query.data;
  const { bucket } = state;
  const settled = query.isPlaceholderData ? undefined : data;
  const held = settled === undefined || bucket === null ? bucket : (heldSelection(settled, bucket.id) ?? null);

  return { query, data, asked: body !== undefined, state: { ...state, bucket: held } };
}

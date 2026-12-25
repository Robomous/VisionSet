/**
 * Dataset analytics, read through the generated client (`docs/content/analytics.md`).
 *
 * Every route here only reads, a query's `POST` included: its filters are a
 * document. The keys sit under the scope they measure — `["datasets", id,
 * "analytics", …]` and `["releases", id, "analytics", …]` — so a change to the
 * trunk that invalidates `["datasets", id]` reaches them too.
 *
 * A query's body is part of its key, and the body is what the person changes
 * while the view is open; the last answer to the same metric stays on screen
 * while the next is read, and another metric's never does.
 */

import { keepPreviousData, useInfiniteQuery, useQueries, useQuery, type InfiniteData, type UseInfiniteQueryResult, type UseQueryResult } from "@tanstack/react-query";

import { useApiClient } from "../data/VisionSetDataProvider";
import { unwrap } from "../data/errors";
import type { components } from "../generated/api";
import {
  checkCompareAnalytics,
  checkDatasetProjection,
  checkGetAsset,
  checkListAnalyticsMetrics,
  checkListSelectionOccurrences,
  checkQueryDatasetAnalytics,
  checkQueryReleaseAnalytics,
} from "../generated/checks";

export type AnalyticsMetric = components["schemas"]["AnalyticsMetric"];
export type AnalyticsGroupBy = components["schemas"]["AnalyticsGroupBy"];
export type AnalyticsMetricInfo = components["schemas"]["AnalyticsMetricInfoOut"];
export type AnalyticsMetricPage = components["schemas"]["AnalyticsMetricPage"];
export type AnalyticsQueryBody = components["schemas"]["AnalyticsQueryBody"];
export type AnalyticsResult = components["schemas"]["AnalyticsResultOut"];
export type AnalyticsComparisonBody = components["schemas"]["AnalyticsComparisonBody"];
export type AnalyticsComparison = components["schemas"]["AnalyticsComparisonOut"];
export type AnalyticsDelta = components["schemas"]["AnalyticsDeltaOut"];
export type AnalyticsIncompatibility = components["schemas"]["AnalyticsIncompatibilityOut"];
export type AnalyticsBucket = components["schemas"]["AnalyticsBucketOut"];
export type OccurrenceRef = components["schemas"]["OccurrenceRefOut"];
export type OccurrenceRefPage = components["schemas"]["OccurrenceRefPage"];
export type ProjectAsset = components["schemas"]["AssetOut"];
export type EmbeddingProjection = components["schemas"]["EmbeddingProjectionReportOut"];
export type ProjectionPoint = components["schemas"]["ProjectionPointOut"];
/** What each projected vector stands for: a whole image, or one confirmed label. */
export type ProjectionKind = components["schemas"]["EmbeddingSubjectKind"];

/** What a query measures over: the trunk as it stands, or one release's frozen contents. */
export type AnalyticsScope = { readonly kind: "dataset"; readonly id: string } | { readonly kind: "release"; readonly id: string };

/** `ANALYTICS_MAX_LIMIT`: the most occurrences one selection page returns. */
export const SELECTION_MAX_LIMIT = 200;
/** A bucket larger than this many pages is not walked to say whether it holds an asset. */
const MEMBERSHIP_MAX_PAGES = 5;

export const analyticsKeys = {
  metrics: (datasetId: string) => ["datasets", datasetId, "analytics", "metrics"] as const,
  all: (scope: AnalyticsScope) => [scope.kind === "dataset" ? "datasets" : "releases", scope.id, "analytics"] as const,
  query: (scope: AnalyticsScope, body: AnalyticsQueryBody) => [...analyticsKeys.all(scope), "query", body] as const,
  /** Under the dataset both sides belong to, so a change to its trunk reaches a comparison too. */
  compare: (datasetId: string, body: AnalyticsComparisonBody) => ["datasets", datasetId, "analytics", "compare", body] as const,
  occurrences: (token: string, limit: number, offset: number) => ["analytics", "selections", token, limit, offset] as const,
  members: (token: string) => ["analytics", "selections", token, "members"] as const,
  projection: (datasetId: string, kind: ProjectionKind) => ["datasets", datasetId, "analytics", "projection", kind] as const,
  asset: (projectId: string, assetId: string) => ["projects", projectId, "asset", assetId] as const,
};

/** The catalogue: each metric's unit, groupings, and whether this build computes it. */
export function useAnalyticsMetrics(datasetId: string | undefined): UseQueryResult<AnalyticsMetricPage, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: analyticsKeys.metrics(datasetId ?? "none"),
    enabled: datasetId !== undefined,
    queryFn: async () =>
      unwrap(
        await client.GET("/datasets/{dataset_id}/analytics/metrics", { params: { path: { dataset_id: datasetId ?? "" } } }),
        checkListAnalyticsMetrics,
      ),
  });
}

/** The pages read so far as one answer; `next_cursor` is null once it is whole. */
function mergedPages({ pages }: InfiniteData<AnalyticsResult, string | null>): AnalyticsResult {
  const first = pages[0] as AnalyticsResult;
  return pages.length === 1 ? first : { ...first, buckets: pages.flatMap((page) => page.buckets), next_cursor: pages[pages.length - 1]?.next_cursor ?? null };
}

/**
 * One metric over one scope, a page of buckets at a time. An unserved metric is a
 * result with `status=unavailable`, never an error. A refetch starts over from the
 * first page, so its cursors belong to the evidence it reads.
 */
export function useAnalyticsQuery(scope: AnalyticsScope | undefined, body: AnalyticsQueryBody): UseInfiniteQueryResult<AnalyticsResult, Error> {
  const client = useApiClient();
  return useInfiniteQuery({
    queryKey: scope === undefined ? ["analytics", "none"] : analyticsKeys.query(scope, body),
    enabled: scope !== undefined,
    placeholderData: (last: InfiniteData<AnalyticsResult, string | null> | undefined, previous) =>
      (previous?.queryKey[4] as AnalyticsQueryBody | undefined)?.metric === body.metric ? last : undefined,
    initialPageParam: null as string | null,
    getNextPageParam: (last: AnalyticsResult) => last.next_cursor,
    select: mergedPages,
    queryFn: async ({ pageParam }): Promise<AnalyticsResult> => {
      if (scope === undefined) throw new Error("no scope");
      const page = { ...body, cursor: pageParam };
      if (scope.kind === "dataset") {
        return unwrap(
          await client.POST("/datasets/{dataset_id}/analytics/query", { params: { path: { dataset_id: scope.id } }, body: page }),
          checkQueryDatasetAnalytics,
        );
      }
      return unwrap(
        await client.POST("/releases/{release_id}/analytics/query", { params: { path: { release_id: scope.id } }, body: page }),
        checkQueryReleaseAnalytics,
      );
    },
  });
}

/**
 * One metric over two sides, whole on each. The last answer stays while a filter
 * or a grouping moves, but never past a change of metric or side: its numbers
 * would be headed by something they were not measured on.
 */
export function useAnalyticsComparison(datasetId: string | undefined, body: AnalyticsComparisonBody | undefined): UseQueryResult<AnalyticsComparison, Error> {
  const client = useApiClient();
  const asked = (one: AnalyticsComparisonBody | undefined): string => JSON.stringify([one?.metric, one?.baseline, one?.proposed]);
  return useQuery({
    queryKey: datasetId === undefined || body === undefined ? ["analytics", "none"] : analyticsKeys.compare(datasetId, body),
    enabled: datasetId !== undefined && body !== undefined,
    placeholderData: (last: AnalyticsComparison | undefined, query) => (asked(query?.queryKey[4] as AnalyticsComparisonBody | undefined) === asked(body) ? last : undefined),
    queryFn: async (): Promise<AnalyticsComparison> => {
      if (body === undefined) throw new Error("no sides");
      return unwrap(await client.POST("/analytics/compare", { body }), checkCompareAnalytics);
    },
  });
}

async function selectionPage(client: ReturnType<typeof useApiClient>, token: string, limit: number, offset: number): Promise<OccurrenceRefPage> {
  return unwrap(
    await client.GET("/analytics/selections/{token}/occurrences", { params: { path: { token }, query: { limit, offset } } }),
    checkListSelectionOccurrences,
  );
}

/** One page of the occurrences behind a selection token, by asset then occurrence id. */
export function useSelectionOccurrences(token: string | null, limit: number, offset: number): UseQueryResult<OccurrenceRefPage, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: analyticsKeys.occurrences(token ?? "none", limit, offset),
    enabled: token !== null,
    placeholderData: keepPreviousData,
    // A stale token is answered 409 every time; asking again cannot help.
    retry: false,
    queryFn: () => selectionPage(client, token ?? "", limit, offset),
  });
}

/** The assets a bucket's token resolves to, or `null` past the pages walked for it. */
export interface BucketMembers {
  readonly assets: ReadonlySet<string> | null;
}

/**
 * Which assets each token resolves to, read only while `enabled` — the gallery
 * asks once something is picked in it. A token is deterministic for its
 * evidence revision, so an answer is kept for as long as the token is.
 */
export function useBucketMembers(tokens: readonly string[], enabled: boolean): readonly UseQueryResult<BucketMembers, Error>[] {
  const client = useApiClient();
  return useQueries({
    queries: tokens.map((token) => ({
      queryKey: analyticsKeys.members(token),
      enabled,
      retry: false,
      staleTime: Number.POSITIVE_INFINITY,
      queryFn: async (): Promise<BucketMembers> => {
        const assets = new Set<string>();
        for (let page = 0; page < MEMBERSHIP_MAX_PAGES; page++) {
          const answer = await selectionPage(client, token, SELECTION_MAX_LIMIT, page * SELECTION_MAX_LIMIT);
          for (const one of answer.items) assets.add(one.asset_id);
          if ((page + 1) * SELECTION_MAX_LIMIT >= answer.total) return { assets };
        }
        return { assets: null };
      },
    })),
  });
}

/** One ingested asset, for a tile that knows only its id. */
export function useProjectAsset(projectId: string, assetId: string): UseQueryResult<ProjectAsset, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: analyticsKeys.asset(projectId, assetId),
    queryFn: async () =>
      unwrap(
        await client.GET("/projects/{project_id}/assets/{asset_id}", { params: { path: { project_id: projectId, asset_id: assetId } } }),
        checkGetAsset,
      ),
  });
}

/** The trunk's stored vectors on a plane, read only while a kind is asked for. A change to the trunk reaches it by its key. */
export function useEmbeddingProjection(datasetId: string | undefined, kind: ProjectionKind | null): UseQueryResult<EmbeddingProjection, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: analyticsKeys.projection(datasetId ?? "none", kind ?? "asset"),
    enabled: datasetId !== undefined && kind !== null,
    queryFn: async () =>
      unwrap(
        await client.GET("/datasets/{dataset_id}/projection", { params: { path: { dataset_id: datasetId ?? "" }, query: { kind: kind ?? "asset" } } }),
        checkDatasetProjection,
      ),
  });
}

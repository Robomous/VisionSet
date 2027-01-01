/**
 * The project and schema queries, and the key convention every screen after this
 * one follows.
 *
 * ## Keys are hierarchical, and that is what makes invalidation a one-liner
 *
 * `["projects"]` → `["projects", id]` → `["projects", id, "schema"]`. TanStack
 * Query matches a key **prefix**, so invalidating `["projects", id]` after a rename
 * refreshes the project *and* its schema and its version list, and invalidating
 * `["projects"]` after a delete refreshes the lot. A flat key space —
 * `["project-schema", id]` — would need every mutation to name every affected
 * query, and the one it forgot would be the one that goes stale.
 *
 * ## Every hook is a thin wrapper, on purpose
 *
 * A hook here does three things: build the key, call the generated client, and
 * `unwrap`. It does not transform, filter or default. That keeps the screens
 * reading the API's own shapes — `docs/content/api.md` promises `{items, total}` for every
 * collection, and a hook that unwrapped it to a bare array would take `total` away
 * from the screen that needs it.
 */

import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQueries,
  useQuery,
  useQueryClient,
  type UseQueryResult,
} from "@tanstack/react-query";

import { useApiClient } from "../data/VisionSetDataProvider";
import { pollingQueryOptions, usePollingQuery } from "../data/polling";
import { asApiError, unwrap } from "../data/errors";
import type { Refusal } from "../data/refusals";
import type { VisionSetDataClient } from "../data/port";
import {
  checkApproveBatch,
  checkAssignJob,
  checkCheckExport,
  checkCreateProject,
  checkCompleteBatch,
  checkCompareSchemaVersions,
  checkCreateSchemaVersion,
  checkDatasetStats,
  checkDeleteAnnotations,
  checkDeleteBatch,
  checkDeleteProject,
  checkDiscardSchemaDraft,
  checkExportRelease,
  checkFinishBatch,
  checkGetBackgroundJob,
  checkGetHome,
  checkGetBackgroundJobArtifact,
  checkGetActiveSchema,
  checkGetBatch,
  checkGetBatchDeletion,
  checkGetIngestJob,
  checkGetJobProgress,
  checkGetProject,
  checkGetProjectDataset,
  checkGetProjectStats,
  checkGetSchemaDraft,
  checkGetSource,
  checkGetReleaseManifest,
  checkListAssetAnnotations,
  checkListBatchAssets,
  checkListBatchJobs,
  checkListBatches,
  checkListBlockingAssets,
  checkListDatasetAssetAnnotations,
  checkListDatasetAssets,
  checkListAugmentationOperations,
  checkListRecipePresets,
  checkListExportTargets,
  checkListFormats,
  checkListGeometries,
  checkListProjectAssets,
  checkListProjects,
  checkListDatasetChanges,
  checkListReleases,
  checkListSchemaVersions,
  checkListSources,
  checkCreateCorrectionBatch,
  checkAssessRecipe,
  checkCreatePreprocessingRecipe,
  checkDeletePreprocessingRecipe,
  checkGetReleaseAssignment,
  checkGetReleaseSplitReport,
  checkListPreprocessingRecipes,
  checkPreviewPreprocessing,
  checkUpdatePreprocessingRecipe,
  checkPreLabelJob,
  checkPreLabelPlan,
  checkPreLabelProjectBatches,
  checkPreviewSchemaChange,
  checkPromoteBatch,
  checkPublishRelease,
  checkPublishSchemaDraft,
  checkRegisterImageSource,
  checkRegisterPointCloudSource,
  checkRemoveDatasetAsset,
  checkRenameBatch,
  checkUpdateProject,
  checkResumeIngest,
  checkRemoveBatchAssets,
  checkSaveSchemaDraft,
  checkSetAssetProgress,
  checkStartBatch,
  checkStartIngest,
  checkAbortVideoImport,
  checkCommitVideoImport,
  checkStartVideoImport,
  checkStartJob,
  checkVerifyRelease,
  checkDatasetQuality,
  checkGetReleaseQuality,
} from "../generated/checks";
import type { components } from "../generated/api";
import { jobKeys } from "../annotator/jobQueries";
import type { WireAnnotation } from "../annotator/jobQueries";

export type Project = components["schemas"]["ProjectOut"];
export type ProjectPage = components["schemas"]["ProjectPage"];
export type SchemaVersion = components["schemas"]["SchemaVersionOut"];
export type SchemaVersionPage = components["schemas"]["SchemaVersionPage"];
export type SchemaDiff = components["schemas"]["SchemaDiffOut"];
export type SchemaChange = components["schemas"]["SchemaChangeOut"];
export type SchemaChangePreview = components["schemas"]["SchemaChangePreviewOut"];
export type SchemaProvenance = components["schemas"]["SchemaProvenance"];
export type LabelClassBody = components["schemas"]["LabelClassBody"];
export type AttributeBody = components["schemas"]["AttributeBody"];
export type GeometryType = components["schemas"]["GeometryType"];
export type ProjectStats = components["schemas"]["ProjectStatsOut"];
export type { ClassCount } from "../data/refusals";
export type Asset = components["schemas"]["AssetOut"];
export type AssetPage = components["schemas"]["AssetPage"];
export type DatasetAsset = components["schemas"]["DatasetAssetOut"];
export type DatasetAssetPage = components["schemas"]["DatasetAssetPage"];
export type BlockingAsset = components["schemas"]["BlockingAssetOut"];
export type BlockingAssetPage = components["schemas"]["BlockingAssetPage"];

/** One place the key space is written down. Prefixes are the invalidation API. */
export const queryKeys = {
  // Its own root rather than a child of `projects`, because it is not a view of
  // the project collection: it reads batches, jobs, releases and background work
  // too, and a key under `projects` would be invalidated by exactly the wrong
  // set of mutations — and missed by the rest.
  home: () => ["home"] as const,
  projects: () => ["projects"] as const,
  project: (projectId: string) => ["projects", projectId] as const,
  activeSchema: (projectId: string) => ["projects", projectId, "schema"] as const,
  projectStats: (projectId: string) => ["projects", projectId, "stats"] as const,
  projectAssets: (projectId: string, limit?: number, offset = 0, sourceId?: string) =>
    ["projects", projectId, "assets", limit ?? "all", offset, sourceId ?? "any"] as const,
  schemaVersions: (projectId: string) => ["projects", projectId, "schema", "versions"] as const,
  schemaCompare: (projectId: string, from: number, to: number) =>
    ["projects", projectId, "schema", "compare", from, to] as const,
  schemaDraft: (projectId: string, kind: SchemaDraftKind) =>
    ["projects", projectId, "schema", "draft", kind] as const,
  // The proposal is part of the key: two class lists are two answers, and sharing
  // one key would make editing the draft a cache overwrite rather than a new read.
  schemaBlockingAssets: (projectId: string, classes: readonly LabelClassBody[], limit?: number) =>
    ["projects", projectId, "schema", "blocking-assets", classes, limit ?? "all"] as const,
  schemaPreview: (projectId: string, classes: readonly LabelClassBody[]) =>
    ["projects", projectId, "schema", "preview", classes] as const,
  geometries: () => ["geometries"] as const,
};

/**
 * The geometries a class can offer, as a picker reads them: the server's set,
 * or why there is none to offer yet. The server's list is the only one — the
 * client keeps no copy to fall back on — so a picker that is not `ready` has
 * nothing to offer and says so.
 */
export type OfferedGeometries =
  | { readonly state: "ready"; readonly geometries: readonly GeometryType[] }
  | { readonly state: "loading" }
  | { readonly state: "failed"; readonly error: unknown; readonly retry: () => void };

/**
 * `GET /geometries`, the kernel's `IMPLEMENTED_GEOMETRIES`. The set is a property
 * of the server's build, so it is read once and kept. `enabled` is for a surface
 * that only sometimes shows a picker, as `useSchemaDraft`'s is.
 */
export function useOfferedGeometries(enabled = true): OfferedGeometries {
  const client = useApiClient();
  const query = useQuery({
    enabled,
    queryKey: queryKeys.geometries(),
    queryFn: async () => unwrap(await client.GET("/geometries", {}), checkListGeometries),
    staleTime: Number.POSITIVE_INFINITY,
  });
  if (query.data !== undefined) return { state: "ready", geometries: query.data.items.map((one) => one.name) };
  if (query.isError) return { state: "failed", error: query.error, retry: () => void query.refetch() };
  return { state: "loading" };
}

/**
 * The workspace's front page, in one request.
 *
 * One query rather than six, because the server composes it: the page asks four
 * questions that each span every project, and answering them separately would be
 * a request per project per question with the browser doing the joining.
 *
 * Nothing here is a capability declaration. Every row is a *pointer* at a
 * resource that declares its own, so this hook's result is never what decides
 * whether an action is offered.
 */
export function useHome(): UseQueryResult<Home, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: queryKeys.home(),
    queryFn: async () => unwrap(await client.GET("/home", {}), checkGetHome),
  });
}

export function useProjects(): UseQueryResult<ProjectPage, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: queryKeys.projects(),
    queryFn: async () => unwrap(await client.GET("/projects", {}), checkListProjects),
  });
}

export function useProject(projectId: string): UseQueryResult<Project, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: queryKeys.project(projectId),
    queryFn: async () =>
      unwrap(
        await client.GET("/projects/{project_id}", {
          params: { path: { project_id: projectId } },
        }),
        checkGetProject,
      ),
  });
}

/**
 * What the project holds, counted — everything ingested, not only the trunk.
 *
 * The sibling of `useDatasetStats`, and the two disagree on purpose: a dataset is
 * the curated trunk, so a project that has ingested a thousand images and
 * promoted none reads zero through that one. `docs/content/api.md` says which question
 * each answers.
 */
export function useProjectStats(projectId: string): UseQueryResult<ProjectStats, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: queryKeys.projectStats(projectId),
    queryFn: async () =>
      unwrap(
        await client.GET("/projects/{project_id}/stats", {
          params: { path: { project_id: projectId } },
        }),
        checkGetProjectStats,
      ),
  });
}

/**
 * A window onto the project's own assets — the third asset listing, and what the
 * Images section pages through.
 *
 * `total` counts the project rather than the page, so a caller can say "1–60 of
 * 4,812" and compute an overflow without a second request. `enabled: false`
 * reads the window only once some other caller has asked for it.
 */
export function useProjectAssets(
  projectId: string,
  limit?: number,
  offset = 0,
  sourceId?: string,
  enabled = true,
): UseQueryResult<AssetPage, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: queryKeys.projectAssets(projectId, limit, offset, sourceId),
    queryFn: async () =>
      unwrap(
        await client.GET("/projects/{project_id}/assets", {
          params: {
            path: { project_id: projectId },
            query: {
              offset,
              ...(limit === undefined ? {} : { limit }),
              ...(sourceId === undefined ? {} : { source_id: sourceId }),
            },
          },
        }),
        checkListProjectAssets,
      ),
    // A page turn keeps the last window on screen until the next one answers,
    // so the grid never collapses to a loading state between pages.
    placeholderData: keepPreviousData,
    enabled,
  });
}

/**
 * How many assets each source produced, by id — one `limit=1` request per
 * source, whose `total` is the count. `undefined` for a source still answering.
 * Keys are the listing's own, so a source the Images page then opens is a page
 * the cache already started.
 */
/** One run of pages the Images section reads: a source's, or (`sourceId: null`) the whole project's. */
export interface AssetPagesRequest {
  readonly sourceId: string | null;
  /** How many pages, from the first, are wanted. */
  readonly pages: number;
}

/** What one run answered: the images so far, in the wire's order, and how many there are in all. */
export interface AssetPages {
  readonly items: readonly Asset[];
  /** The run's `total` once its first page has answered. */
  readonly total: number | undefined;
  readonly isPending: boolean;
  readonly isFetchingMore: boolean;
  readonly isError: boolean;
  readonly error: unknown;
}

/**
 * Several runs of pages at once — one per source on the Images section — as
 * plain queries, one per page, so a run grows by asking for one more page and
 * every page is a cache entry the old paged listing already keyed the same way
 * (`queryKeys.projectAssets`). `total` comes from the first page and does not
 * move as more are read, so "is there more" is `items < total`.
 */
export function useAssetPages(projectId: string, pageSize: number, requests: readonly AssetPagesRequest[]): readonly AssetPages[] {
  const client = useApiClient();
  const flat = requests.flatMap((request, run) => Array.from({ length: Math.max(1, request.pages) }, (_, page) => ({ run, page, sourceId: request.sourceId })));
  const results = useQueries({
    queries: flat.map(({ page, sourceId }) => ({
      queryKey: queryKeys.projectAssets(projectId, pageSize, page * pageSize, sourceId ?? undefined),
      queryFn: async () =>
        unwrap(
          await client.GET("/projects/{project_id}/assets", {
            params: {
              path: { project_id: projectId },
              query: { limit: pageSize, offset: page * pageSize, ...(sourceId === null ? {} : { source_id: sourceId }) },
            },
          }),
          checkListProjectAssets,
        ),
    })),
  });
  return requests.map((_, run) => {
    const mine = flat.flatMap((entry, i) => (entry.run === run ? [results[i]!] : []));
    const first = mine[0];
    // Pages are kept in order and stop at the first that has not answered, so a
    // later page never shows before the one in front of it.
    const items: Asset[] = [];
    for (const page of mine) {
      if (page.data === undefined) break;
      items.push(...page.data.items);
    }
    const failed = mine.find((page) => page.isError);
    return {
      items,
      total: first?.data?.total,
      isPending: first === undefined || first.isPending,
      isFetchingMore: mine.slice(1).some((page) => page.isPending),
      isError: failed !== undefined,
      error: failed?.error,
    };
  });
}

export function useSourceAssetTotals(projectId: string, sourceIds: readonly string[]): ReadonlyMap<string, number> {
  const client = useApiClient();
  const results = useQueries({
    queries: sourceIds.map((sourceId) => ({
      queryKey: queryKeys.projectAssets(projectId, 1, 0, sourceId),
      queryFn: async () =>
        unwrap(
          await client.GET("/projects/{project_id}/assets", {
            params: { path: { project_id: projectId }, query: { limit: 1, offset: 0, source_id: sourceId } },
          }),
          checkListProjectAssets,
        ),
    })),
  });
  const totals = new Map<string, number>();
  results.forEach((result, i) => {
    const id = sourceIds[i];
    if (id !== undefined && result.data !== undefined) totals.set(id, result.data.total);
  });
  return totals;
}

export function useCreateProject() {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (body: { name: string; description?: string | null }) =>
      unwrap(await client.POST("/projects", { body }), checkCreateProject),
    onSuccess: () => queries.invalidateQueries({ queryKey: queryKeys.projects() }),
  });
}

/** A project edit. A field left out is not sent, which the API reads as unchanged; a blank description clears it. */
export type ProjectChanges = components["schemas"]["ProjectUpdate"];

export function useUpdateProject(projectId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (changes: ProjectChanges) =>
      unwrap(
        await client.PATCH("/projects/{project_id}", {
          params: { path: { project_id: projectId } },
          body: changes,
        }),
        checkUpdateProject,
      ),
    onSuccess: (updated) => {
      queries.setQueryData(queryKeys.project(projectId), updated);
      return queries.invalidateQueries({ queryKey: queryKeys.projects() });
    },
  });
}

/**
 * Delete, with the gate the API insists on.
 *
 * `?confirm=true` is a **query parameter and not a pre-check** — `docs/content/api.md`'s
 * rule is that a gated retry is the identical request plus one parameter, and that
 * no route pre-checks a gate. The dialog in front of this is the *user's*
 * confirmation; the parameter is the API's, and the two are not the same thing.
 */
export function useDeleteProject() {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (projectId: string) =>
      unwrap(
        await client.DELETE("/projects/{project_id}", {
          params: { path: { project_id: projectId }, query: { confirm: true } },
        }),
        checkDeleteProject,
      ),
    onSuccess: (_, projectId) => {
      // Dropped rather than invalidated: a refetch would be a retried 404 that the
      // caller's navigation away waits on.
      queries.removeQueries({ queryKey: queryKeys.project(projectId) });
      return queries.invalidateQueries({ queryKey: queryKeys.projects() });
    },
  });
}

/**
 * The active schema — the highest version, derived and never stored.
 *
 * **404 is a real answer here, not a failure**: a project starts schema-less on
 * purpose, and `SchemaNotFound` is what says so. The screen has to tell that
 * apart from a genuine error, which is why this hook does not swallow it — the
 * editor reads `error.code` and shows an empty draft rather than an error surface.
 *
 * `enabled` exists for one caller and one rule. The annotation page is judged
 * against the batch's **pinned** version and must never ask for the active one —
 * `e2e/annotate.spec.ts` asserts that no request to `/schema` is made, because a
 * page that read the active version would offer classes the API then refuses. The
 * add-a-class dialog composes the next version on the active classes, so it
 * needs exactly this, and only while it is open. Off by default, so the rule holds
 * unless a caller says otherwise.
 */
export function useActiveSchema(
  projectId: string,
  enabled = true,
): UseQueryResult<SchemaVersion, Error> {
  const client = useApiClient();
  return useQuery({
    enabled,
    queryKey: queryKeys.activeSchema(projectId),
    queryFn: async () =>
      unwrap(
        await client.GET("/projects/{project_id}/schema", {
          params: { path: { project_id: projectId } },
        }),
        checkGetActiveSchema,
      ),
    // A schema-less project answers 404 on every attempt; retrying is three more
    // round trips to learn the same thing.
    retry: false,
    // And neither does a *second observer* mounting on the already-failed query,
    // which is what `retryOnMount` does by default. The project header holds a
    // second copy of this hook, and because it mounts after `Async`
    // resolves the project — later than the Schema tab underneath it — an
    // arriving observer would refetch an error that cannot change, re-render the
    // section into `isPending`, and the editor would never appear at all.
    //
    // The rule is the same one the line above states: this 404 is a stable
    // answer about the project, not a transient failure. Asking again is asking
    // the same question.
    retryOnMount: false,
  });
}

export function useSchemaVersions(projectId: string): UseQueryResult<SchemaVersionPage, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: queryKeys.schemaVersions(projectId),
    queryFn: async () =>
      unwrap(
        await client.GET("/projects/{project_id}/schema/versions", {
          params: { path: { project_id: projectId } },
        }),
        checkListSchemaVersions,
      ),
  });
}

/**
 * What one schema version did to another, classified by the kernel.
 *
 * A route rather than arithmetic here: the rule is `domain/schema_diff.py`
 * and it is not obvious — an *optional* attribute added is additive while a
 * *required* one is not, widening a `select` is additive and narrowing it is not,
 * and a rename reads as one removal plus one addition. A second implementation in
 * TypeScript would be free to drift from the one the API then enforces, and the
 * drift would show up as a screen that says "safe" about a change the API refuses.
 *
 * Disabled rather than called with a guessed argument when there is no
 * predecessor: version 1 has nothing to compare against, and `from=0` is a 422.
 */
export function useSchemaComparison(
  projectId: string,
  from: number | null,
  to: number | null,
): UseQueryResult<SchemaDiff, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: queryKeys.schemaCompare(projectId, from ?? 0, to ?? 0),
    enabled: from !== null && to !== null && from >= 1 && to >= 1,
    queryFn: async () =>
      unwrap(
        await client.GET("/projects/{project_id}/schema/compare", {
          params: {
            path: { project_id: projectId },
            query: { from: from ?? 1, to: to ?? 1 },
          },
        }),
        checkCompareSchemaVersions,
      ),
  });
}

export function usePreviewSchemaChange(projectId: string) {
  const client = useApiClient();
  return useMutation({
    mutationFn: async ({ classes }: { readonly classes: readonly LabelClassBody[] }) =>
      unwrap(
        await client.POST("/projects/{project_id}/schema/preview", {
          params: { path: { project_id: projectId } },
          body: { classes: [...classes] },
        }),
        checkPreviewSchemaChange,
      ),
  });
}

/**
 * What publishing `classes` would do, read as the draft changes rather than
 * asked once at Save.
 *
 * The same `POST .../schema/preview` the mutation above sends — a question, not a
 * write — so the draft rail can list the changes in the kernel's own words and
 * say before Save whether anything is in the way. Save still asks again through
 * the mutation, and the publish's own 409 still decides: nothing is locked
 * between this answer and a publish.
 *
 * Disabled while `classes` is null. A caller settles the list first, because
 * every keystroke in a class name is a different proposal and the server walks
 * every annotation to answer one.
 */
export function useSchemaChangePreview(
  projectId: string,
  classes: readonly LabelClassBody[] | null,
): UseQueryResult<SchemaChangePreview, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: queryKeys.schemaPreview(projectId, classes ?? []),
    enabled: classes !== null,
    // Keep the last answer on screen while the next proposal is asked about, so
    // the list does not blink empty between two edits.
    placeholderData: keepPreviousData,
    queryFn: async () =>
      unwrap(
        await client.POST("/projects/{project_id}/schema/preview", {
          params: { path: { project_id: projectId } },
          body: { classes: [...(classes ?? [])] },
        }),
        checkPreviewSchemaChange,
      ),
  });
}

/**
 * The frames behind a narrowing's blocker counts.
 *
 * `usePreviewSchemaChange` answers how many; this answers which, from the same
 * server-side walk over the whole proposed class list — the client sends no
 * filter of its own. Disabled while `classes` is null, because a panel with
 * nothing proposed has nothing to ask.
 *
 * `limit` windows the page, and a screen showing rows wants one: the route's
 * limit defaults to everything, so a narrowing that orphans five thousand frames
 * answers with five thousand items. `total` counts them all either way, which is
 * what lets a windowed caller still say how many there are.
 */
export function useSchemaBlockingAssets(
  projectId: string,
  classes: readonly LabelClassBody[] | null,
  limit?: number,
): UseQueryResult<BlockingAssetPage, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: queryKeys.schemaBlockingAssets(projectId, classes ?? [], limit),
    enabled: classes !== null,
    queryFn: async () =>
      unwrap(
        await client.POST("/projects/{project_id}/schema/blocking-assets", {
          params: {
            path: { project_id: projectId },
            ...(limit === undefined ? {} : { query: { limit } }),
          },
          body: { classes: [...(classes ?? [])] },
        }),
        checkListBlockingAssets,
      ),
  });
}

/**
 * Publish a new schema version.
 *
 * `allowDestructive` rides as `?allow_destructive=true`, and it is a **different
 * word from `confirm`** — the kernel is emphatic about that: `confirm=` guards
 * destroying data, `allow_destructive=` guards narrowing a contract, and they are
 * never caught together. The editor keeps them apart too: deleting a project asks
 * one question, narrowing a schema asks another.
 *
 * `POST .../schema/preview` answers both questions about a draft before it
 * publishes, and `GET .../schema/compare` answers what two published versions did
 * to each other. Neither removes the need for the refusal surface below: a
 * preview is advisory, nothing is locked, and the publish's own 409 is the
 * authoritative answer.
 */
export function useCreateSchemaVersion(projectId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: {
      classes: readonly LabelClassBody[];
      allowDestructive?: boolean;
      // The version's commit message. Written once at publish and never
      // editable afterwards, so there is no update mutation to pair with this.
      description?: string | null;
      // Which kind of work is publishing. Required rather than optional,
      // and deliberately: every caller in this repo *is* one surface or the other
      // and knows which, so leaving it defaultable would let a new screen record
      // "nobody said" by forgetting rather than by deciding. The wire keeps it
      // optional for clients outside this build.
      provenance: SchemaProvenance;
    }) =>
      unwrap(
        await client.POST("/projects/{project_id}/schema/versions", {
          params: {
            path: { project_id: projectId },
            ...(input.allowDestructive === true
              ? { query: { allow_destructive: true } }
              : {}),
          },
          // Omitted rather than sent as `""` when blank: the API tidies a blank to
          // null anyway, and sending the key would make an empty box look like a
          // decision in the request log.
          body: {
            classes: [...input.classes],
            ...(input.description !== undefined && input.description !== null
              ? { description: input.description }
              : {}),
            provenance: input.provenance,
          },
        }),
        checkCreateSchemaVersion,
      ),
    // **`["batches"]` as well as the project**, and it is not defensive. Since
    // #381 an additive version moves the pin of every open batch in the same
    // transaction, so a publish changes `schema_version` on resources this key
    // does not cover — and the whole change would be invisible in the browser
    // without this line. The response says which batches moved; the cache has to
    // agree with it.
    onSuccess: () => {
      void queries.invalidateQueries({ queryKey: queryKeys.project(projectId) });
      // The list shows each project's classes.
      void queries.invalidateQueries({ queryKey: queryKeys.projects(), exact: true });
      void queries.invalidateQueries({ queryKey: ["batches"] });
    },
  });
}

export type ServerSchemaDraft = components["schemas"]["SchemaDraftOut"];
export type DraftLabelClassBody = components["schemas"]["DraftLabelClassBody"];
/** Which of the two drafts a project can hold — the editor's, or the annotator's. */
export type SchemaDraftKind = "curated" | "annotation";

/**
 * The draft stored on the server, or `null` for a project with none.
 *
 * `null` rather than an error, because most projects have no draft most of the
 * time: a hook whose ordinary answer is `isError` would make every consumer
 * branch on a failure that is not one.
 *
 * `retry: false` and `retryOnMount: false` govern a genuine failure — a 500, a
 * dropped connection — rather than the 404: the 404 is intercepted above and
 * resolved to `null` before `unwrap` ever runs, so it never rejects and these
 * flags never see it. They stay set anyway, for the same reason
 * `useActiveSchema` sets them: a real failure asking again is asking a question
 * whose answer has not changed.
 *
 * `enabled` mirrors `useActiveSchema`'s own parameter, and for the same reason:
 * a surface that only sometimes needs this read must be able to say so, rather
 * than paying for it on every mount. Defaults to `true` because the Schema
 * tab's own draft is wanted the moment that tab is open — it is the annotator's
 * `annotation` read, gated on the add-a-class dialog being open, that needs the
 * `false` case.
 */
export function useSchemaDraft(
  projectId: string,
  kind: SchemaDraftKind,
  enabled = true,
): UseQueryResult<ServerSchemaDraft | null, Error> {
  const client = useApiClient();
  return useQuery({
    enabled,
    queryKey: queryKeys.schemaDraft(projectId, kind),
    queryFn: async () => {
      const result = await client.GET("/projects/{project_id}/schema/drafts/{kind}", {
        params: { path: { project_id: projectId, kind } },
      });
      // "Nobody has started one" is a coded answer, not a status:
      // `SCHEMA_DRAFT_NOT_FOUND` is what the route documents and what
      // `docs/content/api.md` requires a client to branch on.
      try {
        return unwrap(result, checkGetSchemaDraft);
      } catch (cause) {
        if (asApiError(cause).code === "SCHEMA_DRAFT_NOT_FOUND") return null;
        throw cause;
      }
    },
    retry: false,
    retryOnMount: false,
  });
}

/** What `useSaveSchemaDraft`'s mutation, and only that mutation, sends. */
export interface SaveSchemaDraftInput {
  readonly classes: readonly DraftLabelClassBody[];
  readonly note: string;
  readonly basedOn: number | null;
  readonly revision: number | null;
}

/**
 * The wire call `useSaveSchemaDraft` wraps, with `projectId` an ordinary
 * parameter rather than baked into a hook's closure.
 *
 * `useMutation` does not key its observer on its arguments: `useSaveSchemaDraft`
 * reconfigures the *same* observer's `mutationFn` on every render that calls it
 * with a different `projectId`, so a caller that needs to flush a draft for a
 * project the component has already re-rendered *away from* cannot reach it
 * through the hook — by the time such a caller runs, the hook targets wherever
 * the render landed, not wherever the draft came from. `ProjectScreen`'s flush
 * on a project switch is exactly that caller, and this is its door: a plain
 * function closing over nothing but its own arguments.
 *
 * `survivesUnload` is the same door for a second caller: a page unloading
 * mid-debounce — a reload pressed a keystroke after the last edit, which is the
 * ordinary case rather than a rare one — tears down an ordinary in-flight
 * request along with everything else, and the write is lost with no error to
 * show for it. What a host does to honour it is the host's business; unset by
 * default, so every other caller is unchanged.
 */
export async function saveSchemaDraftRequest(
  client: VisionSetDataClient,
  projectId: string,
  kind: SchemaDraftKind,
  input: SaveSchemaDraftInput,
  options?: { readonly survivesUnload?: boolean },
): Promise<ServerSchemaDraft> {
  return unwrap(
    await client.PUT("/projects/{project_id}/schema/drafts/{kind}", {
      params: { path: { project_id: projectId, kind } },
      body: {
        classes: [...input.classes],
        note: input.note,
        based_on: input.basedOn,
        ...(input.revision === null ? {} : { revision: input.revision }),
      },
      ...(options?.survivesUnload === undefined ? {} : { survivesUnload: options.survivesUnload }),
    }),
    checkSaveSchemaDraft,
  );
}

/**
 * Write the whole draft, and **do not invalidate the query this feeds**.
 *
 * The response is written straight into the cache instead. That is not an
 * optimisation: invalidating would refetch on every debounced keystroke, the
 * refetch would hand back a freshly parsed object, and the derivation that seeds
 * the editor from it would re-fire — overwriting what is being typed, on a timer,
 * with nothing unmounting to find it by. The `revision` the response carries is
 * the only thing that changes and the only thing the next write needs.
 *
 * `revision` omitted asks the server to create. Every caller passes the revision
 * it last saw, so a write decided against an expired read is refused with 409
 * `STALE_WRITE` rather than landing on top of somebody else's sitting.
 */
export function useSaveSchemaDraft(projectId: string, kind: SchemaDraftKind) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: SaveSchemaDraftInput) =>
      saveSchemaDraftRequest(client, projectId, kind, input),
    onSuccess: (saved) => {
      queries.setQueryData(queryKeys.schemaDraft(projectId, kind), saved);
    },
  });
}

/** Throw the draft away. Unconditional, so it names no revision. */
export function useDiscardSchemaDraft(projectId: string, kind: SchemaDraftKind) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async () =>
      unwrap(
        await client.DELETE("/projects/{project_id}/schema/drafts/{kind}", {
          params: { path: { project_id: projectId, kind } },
        }),
        checkDiscardSchemaDraft,
      ),
    onSuccess: () => {
      queries.setQueryData(queryKeys.schemaDraft(projectId, kind), null);
    },
  });
}

/**
 * Publish the draft, sending its revision and nothing else.
 *
 * No classes travel: the server publishes what the draft holds, which is what
 * makes it impossible to publish something other than what the editor is showing.
 *
 * `["batches"]` as well as the project, for `useCreateSchemaVersion`'s reason: an
 * additive version moves the pin of every open batch in the same transaction, and
 * the whole change would be invisible in the browser without it. The draft's own
 * cache entry is cleared rather than invalidated — the server deleted it, and a
 * refetch would be a request whose answer is already known.
 */
export function usePublishSchemaDraft(projectId: string, kind: SchemaDraftKind) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: { revision: number; allowDestructive?: boolean }) =>
      unwrap(
        await client.POST("/projects/{project_id}/schema/drafts/{kind}/publish", {
          params: {
            path: { project_id: projectId, kind },
            ...(input.allowDestructive === true ? { query: { allow_destructive: true } } : {}),
          },
          body: { revision: input.revision },
        }),
        checkPublishSchemaDraft,
      ),
    onSuccess: () => {
      queries.setQueryData(queryKeys.schemaDraft(projectId, kind), null);
      void queries.invalidateQueries({ queryKey: queryKeys.project(projectId) });
      void queries.invalidateQueries({ queryKey: ["batches"] });
    },
  });
}

// --- ingest -------------------------------------------------------------------

export type Source = components["schemas"]["SourceOut"];
export type SourcePage = components["schemas"]["SourcePage"];
export type IngestJob = components["schemas"]["IngestJobOut"];
export type BackgroundJob = components["schemas"]["BackgroundJobOut"];
export type Home = components["schemas"]["HomeOut"];
/** A row of the project list: the project, plus the digest the kernel computes for the listing. */
export type ProjectListItem = components["schemas"]["ProjectListItemOut"];
/** Where a project is, as the kernel describes it — a description, never a capability. */
export type ProjectStage = components["schemas"]["ProjectStage"];
export type ResumeTarget = components["schemas"]["ResumeTargetOut"];
export type AttentionItem = components["schemas"]["AttentionItemOut"];
export type ActivityEntry = components["schemas"]["ActivityEntryOut"];
export type ProjectSummary = components["schemas"]["ProjectSummaryOut"];
export type IngestFailure = components["schemas"]["IngestFailureOut"];
export type Batch = components["schemas"]["BatchOut"];
export type BatchPage = components["schemas"]["BatchPage"];
export type PreLabelRun = components["schemas"]["PreLabelRunOut"];
export type PreLabelPlan = components["schemas"]["PreLabelPlanOut"];
export type PreLabelExclusion = components["schemas"]["PreLabelExclusionOut"];

/**
 * Is this background job still going?
 *
 * Here rather than in a screen because both pre-labeling surfaces ask it — the
 * per-job dialog to pick its mode, the batch listing to decide whether to keep
 * polling — and a screen importing a screen is a cycle.
 */
export function isLiveJobState(state: BackgroundJob["state"]): boolean {
  return state === "queued" || state === "running";
}

export const ingestKeys = {
  sources: (projectId: string) => ["projects", projectId, "sources"] as const,
  source: (sourceId: string) => ["sources", sourceId] as const,
  batches: (projectId: string) => ["projects", projectId, "batches"] as const,
  ingestJob: (jobId: string) => ["ingest-jobs", jobId] as const,
};

export function useSources(projectId: string, enabled = true): UseQueryResult<SourcePage, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: ingestKeys.sources(projectId),
    enabled,
    queryFn: async () =>
      unwrap(
        await client.GET("/projects/{project_id}/sources", {
          params: { path: { project_id: projectId } },
        }),
        checkListSources,
      ),
  });
}

const BATCH_POLL_MS = 2000;

export function useBatches(projectId: string, enabled = true): UseQueryResult<BatchPage, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: ingestKeys.batches(projectId),
    enabled,
    queryFn: async () =>
      unwrap(
        await client.GET("/projects/{project_id}/batches", {
          params: { path: { project_id: projectId } },
        }),
        checkListBatches,
      ),
    // A run launched from this tab moves the rows it labels, and nothing else
    // here would ever ask again — `useConnections`' reasoning, over the one fact
    // a batch row carries that changes without anybody pressing anything.
    refetchInterval: (query) =>
      query.state.data?.items.some(
        (one) => one.pre_label_run !== null && isLiveJobState(one.pre_label_run.state),
      )
        ? BATCH_POLL_MS
        : false,
    // As `usePollingQuery` does: a run is started and left, often in a hidden tab.
    refetchIntervalInBackground: true,
  });
}

/**
 * Register images, and get the source back.
 *
 * **Images only.** A clip is never registered by upload: this server holds no
 * decoder, so the browser materializes frames locally and `useStartVideoImport`
 * opens the session that receives them. The video branch that used to live here
 * posted to `/projects/{project_id}/sources/video`, a route that no longer exists.
 *
 * Registration is idempotent and upload staging is content-addressed, so
 * re-registering the same bytes returns the source that already exists rather
 * than a duplicate.
 */
export function useRegisterSource(projectId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: { files: readonly File[]; name?: string }) =>
      unwrap(
        await client.POST("/projects/{project_id}/sources/images", {
          params: { path: { project_id: projectId } },
          // `name` is what the source will be *called* — without it
          // the server names the source by its staged directory, whose
          // basename is a content digest. The host's encoder skips `undefined`.
          body: { files: input.files as unknown as string[], name: input.name },
          encode: "multipart",
        }),
        checkRegisterImageSource,
      ),
    onSuccess: () => queries.invalidateQueries({ queryKey: ingestKeys.sources(projectId) }),
  });
}

export function useRegisterPointCloudSource(projectId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: {
      files: readonly File[];
      frame: components["schemas"]["ScanFrame"];
      name?: string;
    }) =>
      unwrap(
        await client.POST("/projects/{project_id}/sources/point-clouds", {
          params: { path: { project_id: projectId } },
          body: { files: input.files as unknown as string[], frame: input.frame, name: input.name },
          encode: "multipart",
        }),
        checkRegisterPointCloudSource,
      ),
    onSuccess: () => queries.invalidateQueries({ queryKey: ingestKeys.sources(projectId) }),
  });
}

/**
 * Launch a run. **202 with a `Location`** — the job row is the only view of what
 * happens after.
 *
 * The batch target rides on the launch and is refused *synchronously*: an unknown
 * batch is 404 and one past `draft` is 409, both before the job row exists. That
 * Anything the request can refuse is refused now, and everything
 * after the launch is reported on the job.
 */
export function useStartIngest(projectId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: {
      sourceId: string;
      batchId?: string;
      batchName?: string;
    }) =>
      unwrap(
        await client.POST("/sources/{source_id}/ingest-jobs", {
          params: { path: { source_id: input.sourceId } },
          body: {
            ...(input.batchId === undefined ? {} : { batch_id: input.batchId }),
            ...(input.batchName === undefined ? {} : { batch_name: input.batchName }),
          },
        }),
        checkStartIngest,
      ),
    onSuccess: () => queries.invalidateQueries({ queryKey: ["projects", projectId] }),
  });
}

/**
 * Watch a run to its end.
 *
 * `total` is **null for a clip** and a number for a directory: `VideoMetadata`
 * carries no frame count by design, so an extraction has no denominator until it
 * is over. A progress bar that assumed one would be a lie with a percentage on it.
 */
export function useIngestJob(jobId: string | null): UseQueryResult<IngestJob, Error> {
  const client = useApiClient();
  return usePollingQuery({
    queryKey: ingestKeys.ingestJob(jobId ?? "none"),
    queryFn: async () =>
      unwrap(
        await client.GET("/ingest-jobs/{job_id}", { params: { path: { job_id: jobId ?? "" } } }),
        checkGetIngestJob,
      ),
    isSettled: (job) => job.state === "completed" || job.state === "failed",
    enabled: jobId !== null,
  });
}

/**
 * Resume a run that died.
 *
 * `failed → running` is the kernel's **first backward transition edge**, and it
 * exists because nothing is pinned against an ingest run. `running → running` is
 * deliberately absent: a job stuck at `running` is a crashed process, and the
 * remedy is to ingest again — which creates nothing, because registration is
 * idempotent and content addressing does the rest.
 */
export function useResumeIngest() {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (jobId: string) =>
      unwrap(
        await client.POST("/ingest-jobs/{job_id}/resume", { params: { path: { job_id: jobId } } }),
        checkResumeIngest,
      ),
    onSuccess: (_data, jobId) =>
      queries.invalidateQueries({ queryKey: ingestKeys.ingestJob(jobId) }),
  });
}

// --- browser video import -----------------------------------------------------

export type VideoImport = components["schemas"]["VideoImportOut"];
export type VideoImportStart = components["schemas"]["VideoImportStart"];

/**
 * Declare a clip and open the session its frames will arrive in.
 *
 * **No video bytes travel here.** The body is what the host's decoder read off
 * the container plus the cut about to be materialized; the file stays on the
 * machine it is already on. A session registers a source of its own, which is why
 * this invalidates the source list even though no assets exist yet.
 *
 * There is deliberately **no `useAppendFrames` beside this**. Frames reach the
 * server through the host's `FrameSink`, because the materializer calls
 * `append` itself and treats the returned promise as its back-pressure ack — a
 * React mutation cannot sit in that loop, and a host whose frames go to object
 * storage rather than to this API must be able to replace that half alone.
 */
export function useStartVideoImport(projectId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: VideoImportStart) =>
      unwrap(
        await client.POST("/projects/{project_id}/video-imports", {
          params: { path: { project_id: projectId } },
          body: input,
        }),
        checkStartVideoImport,
      ),
    onSuccess: () => queries.invalidateQueries({ queryKey: ingestKeys.sources(projectId) }),
  });
}

/**
 * Turn every staged frame into an asset, in one transaction, and answer the batch.
 *
 * Refused with 409 `VIDEO_IMPORT_INCOMPLETE` while any expected frame is missing —
 * the gate the session exists for, since a batch silently short of a stretch of
 * its clip is undetectable downstream. Idempotent, so a retried commit answers the
 * batch the first one made rather than a second one.
 */
export function useCommitVideoImport(projectId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (importId: string) =>
      unwrap(
        await client.POST("/video-imports/{import_id}/commit", {
          params: { path: { import_id: importId } },
        }),
        checkCommitVideoImport,
      ),
    onSuccess: () =>
      Promise.all([
        queries.invalidateQueries({ queryKey: ["projects", projectId] }),
        queries.invalidateQueries({ queryKey: queryKeys.projects(), exact: true }),
      ]),
  });
}

/**
 * Throw the session away: no assets, no batch, nothing staged reaches the project.
 *
 * What a cancel calls, and what a materialization that died calls on its way out —
 * a half-import left open is staged bytes nobody will ever claim. Aborting twice
 * still answers 204, so a double cancel is not an error to handle.
 */
export function useAbortVideoImport() {
  const client = useApiClient();
  return useMutation({
    mutationFn: async (importId: string) =>
      unwrap(
        await client.DELETE("/video-imports/{import_id}", {
          params: { path: { import_id: importId } },
        }),
        checkAbortVideoImport,
      ),
  });
}

// --- batches and jobs -------------------------------------------------------

export type BatchAsset = components["schemas"]["BatchAssetOut"];
export type BatchAssetPage = components["schemas"]["BatchAssetPage"];
export type Job = components["schemas"]["JobOut"];
export type ProgressCounts = components["schemas"]["ProgressCounts"];
export type Partition = components["schemas"]["BatchApprove"]["partition"];
/** Re-exported from where the annotation page declares it, so this module has one name for it. */
export type AssetProgress = components["schemas"]["AssetProgress"];
export type AssetSort = components["schemas"]["AssetSort"];

export interface AssetView {
  readonly progress?: readonly AssetProgress[];
  readonly sort: AssetSort;
  readonly job?: string;
}

export const batchKeys = {
  batch: (batchId: string) => ["batches", batchId] as const,
  assets: (batchId: string) => ["batches", batchId, "assets"] as const,
  /** One job's frames, as the annotation page reads them: each frame's declarations ride on it. */
  jobAssets: (batchId: string, jobId: string) => ["batches", batchId, "assets", "job", jobId] as const,
  /** One window's identity: the segment, the job and the order are part of what was asked. */
  assetsView: (batchId: string, view: AssetView) =>
    ["batches", batchId, "assets", view.job ?? "any", view.progress ?? "all", view.sort] as const,
  jobs: (batchId: string) => ["batches", batchId, "jobs"] as const,
  deletion: (batchId: string) => ["batches", batchId, "deletion"] as const,
  // The pinned version, the model and the shape selection are all part of the
  // key because the plan is a function of all three: a re-pin must not leave a
  // dialog naming the classes of a schema this batch no longer carries, a change
  // of model must not leave it naming classes that model cannot answer, and an
  // unticked shape must move the classes only that shape could hold out of the
  // prompt, and the task decides which classes a classifier's name collisions
  // take out. The selection is sorted so two spellings of one choice share a read.
  preLabelPlan: (
    batchId: string,
    schemaVersion: number | null,
    connectionId: string | null,
    geometries: readonly GeometryType[] | null,
    task: string | null,
  ) =>
    [
      "batches",
      batchId,
      "pre-label-plan",
      schemaVersion,
      connectionId,
      geometries === null ? null : [...geometries].sort(),
      task,
    ] as const,
};

/** One request's worth. `docs/content/api.md`: paging bounds the response, not the read. */
export const GALLERY_PAGE_SIZE = 100;

export function useBatch(batchId: string, enabled = true): UseQueryResult<Batch, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: batchKeys.batch(batchId),
    enabled: enabled && batchId !== "",
    queryFn: async () =>
      unwrap(
        await client.GET("/batches/{batch_id}", { params: { path: { batch_id: batchId } } }),
        checkGetBatch,
      ),
  });
}

export function useBatchJobs(batchId: string, enabled = true) {
  const client = useApiClient();
  return useQuery({
    queryKey: batchKeys.jobs(batchId),
    enabled,
    queryFn: async () =>
      unwrap(
        await client.GET("/batches/{batch_id}/jobs", { params: { path: { batch_id: batchId } } }),
        checkListBatchJobs,
      ),
  });
}

/**
 * The batch's assets, a page at a time.
 *
 * The **only** paginated collection in this API, and it exists for exactly this
 * caller: a batch can hold fifty thousand frames. Two properties of that contract
 * decide the shape here — `total` is the size of what the view matched, the
 * whole batch only when nothing narrows it, and it does not move as you page
 * *within* that view, so "have I seen everything" is `seen < total` rather than
 * "was the last page short"; and an offset past the end is 200 with an empty
 * `items`, never a 404, so overrunning is harmless.
 */
export function useBatchAssets(batchId: string, view: AssetView = { sort: "membership" }, enabled = true) {
  const client = useApiClient();
  return useInfiniteQuery({
    queryKey: batchKeys.assetsView(batchId, view),
    enabled,
    initialPageParam: 0,
    // A segment or sort switch is a new query key, and without this the grid
    // would drop to the loading skeleton for the round trip rather than keep
    // showing the view it already has.
    placeholderData: keepPreviousData,
    queryFn: async ({ pageParam }) =>
      unwrap(
        await client.GET("/batches/{batch_id}/assets", {
          params: {
            path: { batch_id: batchId },
            query: {
              limit: GALLERY_PAGE_SIZE,
              offset: pageParam,
              ...(view.progress === undefined ? {} : { progress: [...view.progress] }),
              ...(view.job === undefined ? {} : { job: view.job }),
              sort: view.sort,
            },
          },
        }),
        checkListBatchAssets,
      ),
    getNextPageParam: (last, pages) => {
      const seen = pages.reduce((count, page) => count + page.items.length, 0);
      return seen < last.total ? seen : undefined;
    },
  });
}

/**
 * Approve a batch, which is also when the partition happens and the schema pins.
 *
 * The partition body carries **`kind` explicitly and never by default**, and that
 * is a trap rather than a style choice: a discriminated union's tag emitted
 * with a default reads as *optional* in the JSON schema while pydantic reads the
 * tag out of the input dict to pick a variant, so a payload omitting it fails with
 * `union_tag_not_found` however the field is declared.
 */
export function useApproveBatch(batchId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (partition: Partition) =>
      unwrap(
        await client.POST("/batches/{batch_id}/approve", {
          params: { path: { batch_id: batchId } },
          body: partition === undefined ? {} : { partition },
        }),
        checkApproveBatch,
      ),
    onSuccess: () => {
      void queries.invalidateQueries({ queryKey: batchKeys.batch(batchId) });
      void queries.invalidateQueries({ queryKey: ["projects"] });
    },
  });
}

/** Name who is working a job, or clear it with null. Informational only. */
export function useAssignJob(batchId: string, jobId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (assignee: string | null) =>
      unwrap(
        await client.PUT("/jobs/{job_id}/assignee", {
          params: { path: { job_id: jobId } },
          body: { assignee },
        }),
        checkAssignJob,
      ),
    onSuccess: () => {
      void queries.invalidateQueries({ queryKey: batchKeys.jobs(batchId) });
    },
  });
}

/** `pending → in_progress`: the job is taken. The editor takes a pending job itself when it opens one, so no screen calls this. */
export function useStartJob(batchId: string, jobId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async () =>
      unwrap(
        await client.POST("/jobs/{job_id}/start", { params: { path: { job_id: jobId } } }),
        checkStartJob,
      ),
    onSuccess: () => {
      void queries.invalidateQueries({ queryKey: batchKeys.jobs(batchId) });
      void queries.invalidateQueries({ queryKey: batchKeys.batch(batchId) });
      void queries.invalidateQueries({ queryKey: jobKeys.progress(jobId) });
    },
  });
}

/** The jobs of several batches at once — what the project CTA needs to apply the job rule. */
export function useJobsOfBatches(
  batchIds: readonly string[],
): ReadonlyMap<string, readonly Job[]> | undefined {
  const client = useApiClient();
  const results = useQueries({
    queries: batchIds.map((batchId) => ({
      queryKey: batchKeys.jobs(batchId),
      queryFn: async () =>
        unwrap(
          await client.GET("/batches/{batch_id}/jobs", { params: { path: { batch_id: batchId } } }),
          checkListBatchJobs,
        ),
    })),
  });
  if (results.some((one) => one.data === undefined)) return undefined;
  return new Map(batchIds.map((batchId, at) => [batchId, results[at]?.data?.items ?? []]));
}

/** One batch's jobs read, standing on its own. */
export type BatchJobsRead =
  | { readonly status: "pending" }
  | { readonly status: "ready"; readonly jobs: readonly Job[] }
  | { readonly status: "error"; readonly error: Error; readonly retry: () => void };

/**
 * The jobs of several batches, each read settling on its own — what a list of
 * batches needs, one row per batch.
 *
 * Unlike `useJobsOfBatches`, which answers only once every read has arrived (a
 * rule over all of them cannot be applied to half), a row here shows its jobs
 * as soon as its own read lands, and a read that fails is that row's to say —
 * it never holds the other rows blank. Shares cache keys with
 * `useJobsOfBatches` and `useBatchJobs`, so neither reads twice.
 */
export function useJobsByBatch(batchIds: readonly string[]): ReadonlyMap<string, BatchJobsRead> {
  const client = useApiClient();
  const results = useQueries({
    queries: batchIds.map((batchId) => ({
      queryKey: batchKeys.jobs(batchId),
      queryFn: async () =>
        unwrap(
          await client.GET("/batches/{batch_id}/jobs", { params: { path: { batch_id: batchId } } }),
          checkListBatchJobs,
        ),
    })),
  });
  return new Map(
    batchIds.map((batchId, at): [string, BatchJobsRead] => {
      const one = results[at];
      if (one?.data !== undefined) return [batchId, { status: "ready", jobs: one.data.items }];
      if (one?.error != null) return [batchId, { status: "error", error: one.error, retry: () => void one.refetch() }];
      return [batchId, { status: "pending" }];
    }),
  );
}

/**
 * Several jobs' progress at once — what a batch's accordion needs, one row per job.
 *
 * **`counts` waits for every read to *settle*, not to succeed.** The accordion
 * opens on the first job with work left, so opening off a half-read map opens the
 * wrong job and moves under the pointer when the rest arrive — but a job whose
 * progress *failed* is never going to arrive, and waiting on it left the whole
 * accordion closed with nothing on screen to say why. A failed job is simply
 * absent from the map: its header renders without counts and the default-open
 * rule skips it.
 *
 * The first refusal comes back beside the map, because a caller that cannot see
 * it has no way to tell "this job has no counts yet" from "this job's counts
 * cannot be read at all".
 */
export function useJobsProgress(
  jobIds: readonly string[],
): {
  readonly counts: ReadonlyMap<string, ProgressCounts> | undefined;
  readonly error: Error | null;
} {
  const client = useApiClient();
  const results = useQueries({
    queries: jobIds.map((jobId) => ({
      queryKey: jobKeys.progress(jobId),
      queryFn: async () =>
        unwrap(
          await client.GET("/jobs/{job_id}/progress", { params: { path: { job_id: jobId } } }),
          checkGetJobProgress,
        ),
    })),
  });
  const error = results.find((one) => one.error !== null)?.error ?? null;
  if (results.some((one) => one.isPending)) return { counts: undefined, error };
  return {
    counts: new Map(
      jobIds.flatMap((jobId, at) => {
        const data = results[at]?.data;
        return data === undefined ? [] : [[jobId, data] as const];
      }),
    ),
    error,
  };
}

/** `approved → in_annotation`, and `in_annotation → completed`. One-way. */
export function useBatchTransition(batchId: string, move: "start" | "complete") {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async () =>
      // One `unwrap` around a ternary would pair two operations with one check. They
      // answer the same schema today, so it would work and then quietly stop working
      // the day they diverge — `checks_wiring.test.mjs` refuses it for that reason.
      move === "start"
        ? unwrap(
            await client.POST("/batches/{batch_id}/start", {
              params: { path: { batch_id: batchId } },
            }),
            checkStartBatch,
          )
        : unwrap(
            await client.POST("/batches/{batch_id}/complete", {
              params: { path: { batch_id: batchId } },
            }),
            checkCompleteBatch,
          ),
    onSuccess: () => {
      void queries.invalidateQueries({ queryKey: batchKeys.batch(batchId) });
      void queries.invalidateQueries({ queryKey: ["projects"] });
      // Every job in this batch, by prefix — a job's own declaration carries the
      // batch's state (`job_actions` answers nothing at all outside
      // `in_annotation`), so moving the batch silently restates what each of its
      // jobs may be asked to do. Leaving them cached is the stale-declaration
      // bug in its cache-side form: the annotator opened an `approved` batch,
      // started it here, and then read a job that still declared nothing.
      // `useJobTransition` invalidates `["batches"]` for the mirror-image reason.
      void queries.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
}

/** What finishing a batch actually had to do, so the screen can say it. */
export interface FinishBatchResult {
  /** Jobs this press moved to `completed`. Zero when the annotator had done them. */
  readonly jobsFinished: number;
  readonly batch: Batch;
}

/**
 * Finish a batch: its outstanding jobs and the batch itself, in one request.
 *
 * `POST /batches/{id}/finish` is one kernel transaction. It is accepted exactly
 * when the batch declares `complete`, starts and completes every job that is not
 * yet `completed`, then completes the batch, and either all of that lands or
 * none of it does. A refusal therefore leaves every job as it was, and reaches
 * the caller as itself.
 *
 * Invalidation is on settled rather than on success: a refusal is the server
 * saying the declaration this screen rendered from is stale, and the re-read is
 * what replaces it.
 */
export function useFinishBatch(batchId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (): Promise<FinishBatchResult> => {
      const finished = unwrap(
        await client.POST("/batches/{batch_id}/finish", { params: { path: { batch_id: batchId } } }),
        checkFinishBatch,
      );
      return { jobsFinished: finished.jobs_completed, batch: finished.batch };
    },
    onSettled: () => {
      void queries.invalidateQueries({ queryKey: batchKeys.batch(batchId) });
      void queries.invalidateQueries({ queryKey: batchKeys.jobs(batchId) });
      void queries.invalidateQueries({ queryKey: ["batches"] });
      void queries.invalidateQueries({ queryKey: ["projects"] });
    },
  });
}

/**
 * What launching a run needs: which model, how sure it has to be, and whether it
 * may rewrite the model labels an earlier run left on untouched frames.
 */
export interface PreLabelInput {
  readonly connectionId: string;
  /** `null` leaves the field off the body, so the server applies its own floor for the task. */
  readonly minimumConfidence: number | null;
  readonly replaceModelLabels: boolean;
  /**
   * Which of the model's shapes the run writes — exactly the shapes the person
   * saw ticked, sent whenever there was something to tick. `null` when the
   * model writes one shape and there was no choice: the field is left off the
   * body, and the server writes every shape the model produces.
   */
  readonly geometries: readonly GeometryType[] | null;
  /** A whole-image run names its task and policy; every other run sends neither. */
  readonly classification?: ClassificationRun;
}

/** The two fields only a run that tags whole images sends. */
export interface ClassificationRun {
  readonly task: "classify";
  readonly labelPolicy: "single_label" | "multi_label";
}

function classificationBody(run: ClassificationRun | undefined): { task?: string; label_policy?: ClassificationRun["labelPolicy"] } {
  return run === undefined ? {} : { task: run.task, label_policy: run.labelPolicy };
}

/**
 * Ask a model to label this job's untouched assets — the job's `pre_label` action.
 * Answers 202 with the background job to poll; nothing has landed yet.
 */
export function usePreLabelJob(batchId: string, jobId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: PreLabelInput): Promise<BackgroundJob> =>
      unwrap(
        await client.POST("/jobs/{job_id}/pre-label", {
          params: { path: { job_id: jobId } },
          body: {
            connection_id: input.connectionId,
            ...(input.minimumConfidence === null ? {} : { minimum_confidence: input.minimumConfidence }),
            replace_model_labels: input.replaceModelLabels,
            ...(input.geometries === null ? {} : { geometries: [...input.geometries] }),
            ...classificationBody(input.classification),
          },
        }),
        checkPreLabelJob,
      ),
    onSuccess: () => {
      void queries.invalidateQueries({ queryKey: batchKeys.batch(batchId) });
      void queries.invalidateQueries({ queryKey: batchKeys.assets(batchId) });
      void queries.invalidateQueries({ queryKey: batchKeys.jobs(batchId) });
      void queries.invalidateQueries({ queryKey: jobKeys.progress(jobId) });
    },
  });
}

export type PreLabelFanOutOut = components["schemas"]["PreLabelFanOutOut"];

export interface ProjectPreLabelInput {
  readonly connectionId: string;
  readonly minimumConfidence: number | null;
  /** Exactly the batches the person saw checked — always sent, never left to the server's default. */
  readonly batchIds: readonly string[];
  /** The shapes the person saw ticked, on `PreLabelInput.geometries`'s terms. */
  readonly geometries: readonly GeometryType[] | null;
  readonly classification?: ClassificationRun;
}

/**
 * Fan a pre-labeling launch out over a project's open batches — one
 * `annotation.pre_label` row per batch, joined where one is already in flight.
 * The batches listing is invalidated because each row is a fact the table
 * shows (`pre_label_run`).
 *
 * `onLaunched` runs even when the dialog closed before the answer arrived, which
 * a callback given to `mutate` does not.
 */
export function usePreLabelProject(projectId: string, onLaunched: (runIds: readonly string[]) => void) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: ProjectPreLabelInput): Promise<PreLabelFanOutOut> =>
      unwrap(
        await client.POST("/projects/{project_id}/batches/pre-label", {
          params: { path: { project_id: projectId } },
          body: {
            connection_id: input.connectionId,
            ...(input.minimumConfidence === null ? {} : { minimum_confidence: input.minimumConfidence }),
            batch_ids: [...input.batchIds],
            ...(input.geometries === null ? {} : { geometries: [...input.geometries] }),
            ...classificationBody(input.classification),
          },
        }),
        checkPreLabelProjectBatches,
      ),
    onSuccess: (out) => {
      onLaunched(out.items.map((item) => item.job.id));
      void queries.invalidateQueries({ queryKey: ingestKeys.batches(projectId) });
      for (const item of out.items) {
        void queries.invalidateQueries({ queryKey: batchKeys.batch(item.batch_id) });
      }
    },
  });
}

async function readPreLabelPlan(
  client: VisionSetDataClient,
  batchId: string,
  connectionId: string,
  geometries: readonly GeometryType[] | null,
  task: string | null,
): Promise<PreLabelPlan> {
  return unwrap(
    await client.GET("/batches/{batch_id}/pre-label", {
      params: {
        path: { batch_id: batchId },
        query: {
          connection_id: connectionId,
          ...(geometries === null ? {} : { geometries: [...geometries] }),
          ...(task === null ? {} : { task }),
        },
      },
    }),
    checkPreLabelPlan,
  );
}

/**
 * The classes a pre-labeling run would ask this model for, the ones it would
 * not, and the shapes it would write.
 *
 * Served rather than derived here, though every input is on the wire: the same
 * narrowing decides what a run actually prompts with, and a browser-side copy of
 * it is how a dialog comes to name a class the run never asks about. `unwrap`
 * surfaces `SCHEMA_HAS_NO_DETECTABLE_CLASS` as a refusal like any other — the
 * dialog renders its prose and stops offering the launch.
 *
 * Read only while a dialog is open, and keyed by the pinned version, the
 * connection *and the shape selection*, because the prompt is a property of
 * all three — the same schema is a different prompt for a detector and a
 * segmenter, and a different prompt again once a shape is left out.
 * `geometries` is sent when it is a selection (`PreLabelInput.geometries`), so
 * what this names is what that launch writes.
 */
export function usePreLabelPlan(
  batchId: string | undefined,
  schemaVersion: number | null | undefined,
  connectionId: string | undefined,
  enabled: boolean,
  geometries: readonly GeometryType[] | null = null,
  task: string | null = null,
): UseQueryResult<PreLabelPlan, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: batchKeys.preLabelPlan(
      batchId ?? "none",
      schemaVersion ?? null,
      connectionId ?? null,
      geometries,
      task,
    ),
    enabled: enabled && batchId !== undefined && connectionId !== undefined,
    queryFn: () => readPreLabelPlan(client, batchId ?? "", connectionId ?? "", geometries, task),
  });
}

/**
 * `usePreLabelPlan` over several batches at once — one result per batch, in
 * the order given — for the project-wide launch, where every checked batch runs
 * under the same model and selection but against its own pin. One hook rather
 * than one per row, so the dialog can read every result in one place and keep
 * a launch off the table while any checked batch's plan is refused.
 */
export function usePreLabelPlans(
  batches: readonly Pick<Batch, "id" | "schema_version">[],
  connectionId: string | undefined,
  enabled: boolean,
  geometries: readonly GeometryType[] | null,
  task: string | null = null,
): UseQueryResult<PreLabelPlan, Error>[] {
  const client = useApiClient();
  return useQueries({
    queries: batches.map((batch) => ({
      queryKey: batchKeys.preLabelPlan(
        batch.id,
        batch.schema_version ?? null,
        connectionId ?? null,
        geometries,
        task,
      ),
      enabled: enabled && connectionId !== undefined,
      queryFn: () => readPreLabelPlan(client, batch.id, connectionId ?? "", geometries, task),
    })),
  });
}

/**
 * One source, by id — the batch header's provenance line.
 *
 * A batch records no source of its own; what it holds is assets, and an asset
 * records the source it first arrived from. So the header reads `source_id` off
 * the loaded assets and asks here. The dependency is real and worth stating: the
 * provenance line cannot render before the first page of assets has landed, which
 * is why it degrades to absent rather than to a spinner.
 *
 * `undefined` disables the query rather than sending an empty path — a draft
 * batch, an empty batch, and an asset with no recorded origin are all ordinary
 * states, not errors.
 */
export function useSource(sourceId: string | undefined): UseQueryResult<Source, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: ingestKeys.source(sourceId ?? "none"),
    enabled: sourceId !== undefined,
    queryFn: async () =>
      unwrap(
        await client.GET("/sources/{source_id}", {
          params: { path: { source_id: sourceId ?? "" } },
        }),
        checkGetSource,
      ),
  });
}

/**
 * What a bulk progress move did — and, more usefully, *why* it failed to do the
 * rest.
 *
 * `refusals` used to be a number. The `catch` that produced it was empty, so
 * every per-frame `ApiError` — code, message, status — was destroyed on the way
 * up and the bar rendered "0 moved, N refused": a count with no reason, no
 * remedy, and no way for the user to tell a closed batch from a bad frame. The
 * refusals are carried now, and grouped by code where they are shown, because a
 * bulk move over forty frames that hits one rule hits it forty times.
 */
export interface BulkProgressResult {
  readonly moved: number;
  readonly refusals: readonly Refusal[];
}

/**
 * Move several assets' progress at once.
 *
 * **There is no bulk endpoint, and this does not pretend there is one.** The wire
 * has `PUT /jobs/{job_id}/assets/{asset_id}/progress`, one asset at a time, so
 * this is N requests and the honest thing is to report N outcomes. Two
 * consequences the caller has to render rather than hide:
 *
 * - **It is not atomic.** Forty of fifty succeeding is a real state, and the one
 *   a caller has to be able to say out loud.
 * - **It needs the job id per asset**, which is null exactly while the batch is a
 *   draft. A draft has no jobs, so there is nothing to move progress on, and the
 *   caller does not offer the action at all rather than sending fifty 404s.
 *
 * The kernel's `ASSET_PROGRESS_TRANSITIONS` decides whether any individual move is
 * legal, and refusing is its job. What this owes is to not lose the refusal.
 *
 * ## The requests are sent one at a time, and it is not a workaround
 *
 * This used to be `Promise.allSettled` over N concurrent requests, and **measured
 * against a real server: three concurrent moves over one job answered `200`,
 * `200`, `200` and moved exactly one asset** — which is precisely the
 * "multi-selection does not work" a person reported, and it was literally true.
 * Sending them one at a time began as a stop-gap, because the cause was
 * a kernel-level lost update that any concurrent client hit.
 *
 * **That cause is closed.** Progress is now written one asset at a time, guarded
 * on the value the move was decided against, so two moves over different assets
 * of one job cannot conflict at all and two over the *same* asset are refused
 * with `STALE_WRITE` rather than silently overwritten. A `200` means the write is
 * stored — which is the assumption the counting below has always made.
 *
 * The loop stays sequential anyway, for a different and much smaller reason: a
 * workspace is one SQLite file with one writer, so N concurrent moves queue on
 * the write lock regardless and only add N connections and N busy-waits to get
 * there. A bulk move over a handful of frames loses nothing by taking its turn.
 * If that ever stops being true, this can go back to `allSettled` without the
 * kernel needing anything.
 *
 * A refusal still does not stop the rest: these are N independent moves rather
 * than one transaction like `useFinishBatch`, so a frame the kernel refuses says
 * nothing about the next one.
 */
export function useBulkSetProgress(batchId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: {
      readonly targets: readonly { readonly jobId: string; readonly assetId: string }[];
      readonly progress: AssetProgress;
    }): Promise<BulkProgressResult> => {
      let moved = 0;
      const refusals: Refusal[] = [];
      for (const target of input.targets) {
        try {
          unwrap(
            await client.PUT("/jobs/{job_id}/assets/{asset_id}/progress", {
              params: { path: { job_id: target.jobId, asset_id: target.assetId } },
              body: { progress: input.progress },
            }),
            checkSetAssetProgress,
          );
          moved += 1;
        } catch (cause) {
          // Kept, not counted. One frame the kernel refuses still says nothing
          // about the next — so the loop carries on — but the reason it gave is
          // the only thing that can tell the user what to do instead, and an
          // empty `catch` here is what turned every refusal into a bare number.
          const error = asApiError(cause);
          refusals.push({ code: error.code, message: error.message });
        }
      }
      return { moved, refusals };
    },
    onSettled: (_data, _error, input) => {
      // On settled rather than on success: a partial failure still moved some
      // assets, and a screen showing the old value for those is a counter that
      // did not move. Both keys, because the counts live on the batch and the per-asset
      // state lives in the listing.
      void queries.invalidateQueries({ queryKey: batchKeys.batch(batchId) });
      void queries.invalidateQueries({ queryKey: batchKeys.assets(batchId) });
      for (const jobId of new Set(input.targets.map((target) => target.jobId))) {
        void queries.invalidateQueries({ queryKey: jobKeys.progress(jobId) });
      }
    },
  });
}

export interface BulkDiscardResult {
  readonly discarded: number;
  readonly refusals: readonly Refusal[];
}

/**
 * h11's request-line cap (16 KiB) holds roughly this many `?id=` repeats before a
 * DELETE stops being one request — well inside "a few hundred frames", which is
 * why this is chunked rather than sent as a single line.
 */
const DISCARD_CHUNK_CEILING = 200;

/**
 * Group a job's per-frame id lists into DELETE-sized chunks.
 *
 * A frame's own ids never split across two chunks — the caller counts a refusal
 * or a success per *frame*, so a frame has to belong to exactly one request.
 */
function chunkByIds(perFrame: readonly (readonly string[])[]): (readonly string[])[][] {
  const chunks: (readonly string[])[][] = [];
  let current: (readonly string[])[] = [];
  let count = 0;
  for (const ids of perFrame) {
    if (current.length > 0 && count + ids.length > DISCARD_CHUNK_CEILING) {
      chunks.push(current);
      current = [];
      count = 0;
    }
    current.push(ids);
    count += ids.length;
  }
  if (current.length > 0) chunks.push(current);
  return chunks;
}

/**
 * Throw away the model's labels on the selected frames.
 *
 * Read-then-delete through routes that already exist: one `GET` per frame for the
 * ids, then one all-or-nothing `DELETE` per job, in chunks of whole frames under
 * the request-line ceiling (`DISCARD_CHUNK_CEILING`). Progress derives to
 * `unannotated` by the kernel's own rule when the last label goes; nothing here
 * decides state. A frame whose read or whose chunk's delete is refused is
 * counted as a refusal, one per frame, so the grouped report reads in frames.
 */
export function useBulkDiscardModelLabels(batchId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (
      targets: readonly { readonly jobId: string; readonly assetId: string }[],
    ): Promise<BulkDiscardResult> => {
      const refusals: Refusal[] = [];
      const perJob = new Map<string, string[][]>();
      for (const target of targets) {
        try {
          const page = unwrap(
            await client.GET("/jobs/{job_id}/assets/{asset_id}/annotations", {
              params: { path: { job_id: target.jobId, asset_id: target.assetId } },
            }),
            checkListAssetAnnotations,
          );
          const ids = page.items.filter((one) => one.provenance === "model").map((one) => one.id);
          const perFrame = perJob.get(target.jobId) ?? [];
          perFrame.push(ids);
          perJob.set(target.jobId, perFrame);
        } catch (cause) {
          const error = asApiError(cause);
          refusals.push({ code: error.code, message: error.message });
        }
      }
      let discarded = 0;
      for (const [jobId, perFrame] of perJob) {
        for (const chunk of chunkByIds(perFrame)) {
          const ids = chunk.flat();
          if (ids.length === 0) continue;
          try {
            unwrap(
              await client.DELETE("/jobs/{job_id}/annotations", {
                params: { path: { job_id: jobId }, query: { id: ids } },
              }),
              checkDeleteAnnotations,
            );
            discarded += chunk.length;
          } catch (cause) {
            const error = asApiError(cause);
            for (let at = 0; at < chunk.length; at += 1) {
              refusals.push({ code: error.code, message: error.message });
            }
          }
        }
      }
      return { discarded, refusals };
    },
    onSettled: (_data, _error, targets) => {
      void queries.invalidateQueries({ queryKey: batchKeys.batch(batchId) });
      void queries.invalidateQueries({ queryKey: batchKeys.assets(batchId) });
      // Discarding derives the frame back to `unannotated`, which is a per-job
      // count — the accordion's headers and segment chips read it and nothing
      // else re-fetches it.
      for (const jobId of new Set(targets.map((target) => target.jobId))) {
        void queries.invalidateQueries({ queryKey: jobKeys.progress(jobId) });
      }
    },
  });
}

/**
 * Take frames out of a draft batch's membership.
 *
 * **One request, not N**, which is the difference from `useBulkSetProgress` and
 * the reason this reports no partial outcome: `DELETE /batches/{id}/assets`
 * takes every id at once and the kernel writes them in one transaction. There is
 * no "forty of fifty succeeded" state to render, so there is none to invent.
 *
 * The answer carries `changed` — the ids the call actually removed — and the
 * caller renders that count rather than the count it sent. Removing is
 * idempotent, so an id the batch no longer holds is a `200` that removed
 * nothing, and reporting the request's own length would report work that did not
 * happen. This is `ui-capabilities`' third rule: an idempotent operation must
 * distinguish "did N" from "nothing to do".
 *
 * Adding is deliberately not here. `POST /batches/{id}/assets` exists and has no
 * caller in this client: a batch is filled by an ingest, and no screen of
 * this client shows frames beside a batch, so there is nowhere to pick the assets
 * to add *from*. The hook arrives with the screen that needs it.
 */
export function useRemoveBatchAssets(batchId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (assetIds: readonly string[]) =>
      unwrap(
        await client.DELETE("/batches/{batch_id}/assets", {
          params: { path: { batch_id: batchId }, query: { id: [...assetIds] } },
        }),
        checkRemoveBatchAssets,
      ),
    onSuccess: () => {
      // The batch itself, and not only its assets: `asset_count`, the segmented
      // filter counts and `allowed_actions` all live on `BatchOut`, and a
      // declaration is a cached answer like any number. The
      // project listing carries per-batch counts too.
      void queries.invalidateQueries({ queryKey: batchKeys.batch(batchId) });
      void queries.invalidateQueries({ queryKey: batchKeys.assets(batchId) });
      void queries.invalidateQueries({ queryKey: ["projects"] });
    },
  });
}

/**
 * Rename a batch. The answer is written into the batch and its project's listing
 * so the new name shows at once, and every other read that carries it is asked again.
 */
export function useRenameBatch(batchId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (name: string) =>
      unwrap(
        await client.PATCH("/batches/{batch_id}", {
          params: { path: { batch_id: batchId } },
          body: { name },
        }),
        checkRenameBatch,
      ),
    onSuccess: (renamed) => {
      const listing = ingestKeys.batches(renamed.project_id);
      queries.setQueryData(batchKeys.batch(batchId), renamed);
      queries.setQueryData<BatchPage>(
        listing,
        (page) => page && { ...page, items: page.items.map((one) => (one.id === batchId ? renamed : one)) },
      );
      void queries.invalidateQueries({ queryKey: batchKeys.batch(batchId), exact: true });
      void queries.invalidateQueries({ queryKey: listing });
      void queries.invalidateQueries({ queryKey: queryKeys.home() });
      void queries.invalidateQueries({ queryKey: ["ingest-jobs"] });
    },
  });
}

export type BatchDeletion = components["schemas"]["BatchDeletionOut"];

/** What deleting a batch would delete and keep. Never served from the cache: it is about to be acted on. */
export function useBatchDeletion(batchId: string | null): UseQueryResult<BatchDeletion, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: batchKeys.deletion(batchId ?? ""),
    enabled: batchId !== null,
    staleTime: 0,
    gcTime: 0,
    queryFn: async () =>
      unwrap(
        await client.GET("/batches/{batch_id}/deletion", { params: { path: { batch_id: batchId ?? "" } } }),
        checkGetBatchDeletion,
      ),
  });
}

/**
 * Delete a batch, and the images nothing else uses.
 *
 * `confirm: true` is sent unconditionally, exactly as `useDeleteProject` does,
 * because the dialog in front of this hook **is** the confirmation. The kernel's
 * `confirm=` guard exists for callers that have no person in front of them — an
 * SDK script, an agent — and a browser that omitted it would answer 409
 * `CONFIRMATION_REQUIRED` to somebody who had just pressed a button labelled
 * Delete. What the browser must never do is re-check the *state* gate: a
 * `completed` batch is refused by the kernel and no flag lifts it, and the
 * control is disabled from `allowed_actions` rather than from a rule written
 * here.
 *
 * `projectId` is a parameter rather than read off the batch because the batch is
 * what has just stopped existing — the listing to invalidate has to be named
 * before the subject is gone.
 */
export function useDeleteBatch(projectId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (batchId: string) =>
      unwrap(
        await client.DELETE("/batches/{batch_id}", {
          params: { path: { batch_id: batchId }, query: { confirm: true } },
        }),
        checkDeleteBatch,
      ),
    onSuccess: (_result, batchId) => {
      // The batch's own keys are removed rather than invalidated: invalidating
      // them would refetch a 404 for a resource that is gone on purpose, and any
      // screen still mounted over it would render an error where the honest
      // answer is that its subject was deleted. The listings are refetched.
      queries.removeQueries({ queryKey: batchKeys.batch(batchId) });
      queries.removeQueries({ queryKey: batchKeys.assets(batchId) });
      queries.removeQueries({ queryKey: batchKeys.jobs(batchId) });
      void queries.invalidateQueries({ queryKey: ingestKeys.batches(projectId) });
      void queries.invalidateQueries({ queryKey: queryKeys.projectStats(projectId) });
      void queries.invalidateQueries({ queryKey: ["projects"] });
      // Its images went too, and with them their frames and track observations.
      void queries.invalidateQueries({ queryKey: queryKeys.home() });
      void queries.invalidateQueries({ queryKey: ["sources"] });
      void queries.invalidateQueries({ queryKey: ["tracks"] });
      void queries.invalidateQueries({ queryKey: ["occurrences"] });
    },
  });
}

// --- datasets, releases and export --------------------------------------------

export type Dataset = components["schemas"]["DatasetOut"];
export type DatasetStats = components["schemas"]["DatasetStatsOut"];
export type Release = components["schemas"]["ReleaseOut"];
export type ReleaseVerification = components["schemas"]["ReleaseVerificationOut"];
export type QualityReport = components["schemas"]["QualityReportOut"];
export type QualityIssue = components["schemas"]["QualityIssueOut"];
export type Format = components["schemas"]["FormatOut"];
export type ExportTarget = components["schemas"]["ExportTargetOut"];
export type ExportCompatibility = components["schemas"]["ExportCompatibilityOut"];
export type SplitRecipe = components["schemas"]["SplitRecipeBody"];

export const datasetKeys = {
  dataset: (projectId: string) => ["projects", projectId, "dataset"] as const,
  stats: (datasetId: string) => ["datasets", datasetId, "stats"] as const,
  // The page is part of the key: two offsets are two answers, and sharing one
  // key would make paging a cache overwrite rather than a second read.
  assets: (datasetId: string, offset: number, releaseId?: string) =>
    ["datasets", datasetId, "assets", offset, releaseId ?? "all"] as const,
  allAssets: (datasetId: string) => ["datasets", datasetId, "assets"] as const,
  annotations: (datasetId: string, assetId: string) =>
    ["datasets", datasetId, "assets", assetId, "annotations"] as const,
  releases: (datasetId: string) => ["datasets", datasetId, "releases"] as const,
  changes: (datasetId: string) => ["datasets", datasetId, "changes"] as const,
  verification: (releaseId: string) => ["releases", releaseId, "verify"] as const,
  quality: (datasetId: string) => ["datasets", datasetId, "quality"] as const,
  releaseQuality: (releaseId: string) => ["releases", releaseId, "quality"] as const,
  // `recipeVersion` because an edited recipe keeps its name and changes the answer.
  exportCheck: (releaseId: string, target: string, recipe: string | null, recipeVersion: string | null) =>
    ["releases", releaseId, "export-compatibility", target, recipe, recipeVersion] as const,
  formats: () => ["formats"] as const,
  exportTargets: () => ["export-targets"] as const,
};

/**
 * One page of the trunk. `docs/content/api.md`: paging bounds the **response, not the
 * read**, so `total` is the whole trunk and a client pages until it has seen
 * that many rather than until the number moves.
 */
export const TRUNK_PAGE_SIZE = 48;

export function useProjectDataset(projectId: string): UseQueryResult<Dataset, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: datasetKeys.dataset(projectId),
    queryFn: async () =>
      unwrap(
        await client.GET("/projects/{project_id}/dataset", {
          params: { path: { project_id: projectId } },
        }),
        checkGetProjectDataset,
      ),
  });
}

/**
 * The trunk's counts, derived per call and never cached by the kernel.
 *
 * Per class it reports **both** `annotations` and `assets`, because a thousand
 * labels over a thousand images and the same thousand over ten are the same total
 * and a very different dataset. A class the schema declares but nobody used is
 * *absent* — which classes exist is the schema's answer, read from the schema.
 */
export function useDatasetStats(datasetId: string | undefined): UseQueryResult<DatasetStats, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: datasetKeys.stats(datasetId ?? "none"),
    enabled: datasetId !== undefined,
    queryFn: async () =>
      unwrap(
        await client.GET("/datasets/{dataset_id}/stats", {
          params: { path: { dataset_id: datasetId ?? "" } },
        }),
        checkDatasetStats,
      ),
  });
}

/**
 * The trunk's own membership, one page at a time.
 *
 * The order is the kernel's stored insertion order, so reading twice gives the
 * same sequence and promoting a new batch appends rather than reshuffles — which
 * is what makes an offset a stable thing to hold.
 */
export function useDatasetAssets(
  datasetId: string | undefined,
  offset: number,
  /** Keeps the members a release names. The release is part of the key: two filters are two answers. */
  releaseId?: string,
): UseQueryResult<DatasetAssetPage, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: datasetKeys.assets(datasetId ?? "none", offset, releaseId),
    enabled: datasetId !== undefined,
    queryFn: async () =>
      unwrap(
        await client.GET("/datasets/{dataset_id}/assets", {
          params: {
            path: { dataset_id: datasetId ?? "" },
            query: { limit: TRUNK_PAGE_SIZE, offset, ...(releaseId === undefined ? {} : { release_id: releaseId }) },
          },
        }),
        checkListDatasetAssets,
      ),
    // Another page of the same version: its total still holds while the next one loads.
    placeholderData: (last: DatasetAssetPage | undefined, query) => (query?.queryKey[1] === datasetId && query?.queryKey[4] === (releaseId ?? "all") ? last : undefined),
  });
}

/**
 * The first few trunk members, optionally only those carrying one class — the
 * Overview's window, as opposed to the Dataset section's pager above.
 *
 * Its key sits under `allAssets`, so every invalidation of the trunk's membership
 * reaches it too. The class is part of the key because two filters are two
 * answers; `keepPreviousData` holds the last window on screen while the next one
 * is read, so switching a filter changes the tiles rather than flashing a
 * skeleton — and the component holding the filter is never unmounted by a key it
 * moved (`ui-capabilities`, *One structural trap*).
 */
export function useDatasetAssetWindow(
  datasetId: string | undefined,
  limit: number,
  labelClass: string | null,
): UseQueryResult<DatasetAssetPage, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: [...datasetKeys.allAssets(datasetId ?? "none"), "window", limit, labelClass] as const,
    enabled: datasetId !== undefined,
    placeholderData: keepPreviousData,
    queryFn: async () =>
      unwrap(
        await client.GET("/datasets/{dataset_id}/assets", {
          params: {
            path: { dataset_id: datasetId ?? "" },
            query: { limit, offset: 0, ...(labelClass === null ? {} : { label_class: [labelClass] }) },
          },
        }),
        checkListDatasetAssets,
      ),
  });
}

/**
 * Every label on one trunk member, read through the dataset and not through a
 * job: a member carries no `job_id`, and a label outlives the work that produced
 * it. The envelope is unwrapped to its items, as the job-scoped read is — one
 * asset's annotations is not a collection that grows.
 */
export function useDatasetAssetAnnotations(
  datasetId: string,
  assetId: string | undefined,
): UseQueryResult<readonly WireAnnotation[], Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: datasetKeys.annotations(datasetId, assetId ?? "none"),
    enabled: assetId !== undefined,
    queryFn: async () =>
      unwrap(
        await client.GET("/datasets/{dataset_id}/assets/{asset_id}/annotations", {
          params: { path: { dataset_id: datasetId, asset_id: assetId ?? "" } },
        }),
        checkListDatasetAssetAnnotations,
      ).items,
  });
}

/**
 * Curate one asset out of the trunk.
 *
 * **Not a deletion, and the kernel is explicit about it**: the asset stays, its
 * annotations stay and its blob stays — content is hash-addressed and shared, so
 * no dataset can know it is the last owner, and `BlobStore` has no `delete` at
 * all. A release that already named the asset is untouched, because a release is
 * a snapshot and curating the trunk afterwards does not reach back into it. That
 * is why `DatasetService.remove_asset` is one of exactly two service methods
 * with no `confirm=` gate.
 *
 * Three invalidations, and the third is the one worth naming. The page it came
 * from and the trunk's counts are obvious. `["batches"]` is not:
 * `BatchOut.promoted_asset_count` reports how many of a batch's assets are in
 * the trunk **right now** — current membership, derived per read, deliberately
 * not a promotion log — so a removal moves a number on a screen this mutation
 * never touched.
 */
export function useRemoveDatasetAsset(datasetId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (assetId: string) =>
      unwrap(
        await client.DELETE("/datasets/{dataset_id}/assets/{asset_id}", {
          params: { path: { dataset_id: datasetId, asset_id: assetId } },
        }),
        checkRemoveDatasetAsset,
      ),
    onSuccess: () => {
      // Every page, not the current one: removing a row shifts every offset
      // after it, so a cached later page now describes a window that moved.
      void queries.invalidateQueries({ queryKey: datasetKeys.allAssets(datasetId) });
      void queries.invalidateQueries({ queryKey: datasetKeys.stats(datasetId) });
      void queries.invalidateQueries({ queryKey: datasetKeys.changes(datasetId) });
      void queries.invalidateQueries({ queryKey: datasetKeys.quality(datasetId) });
      void queries.invalidateQueries({ queryKey: ["datasets", datasetId, "analytics"] });
      void queries.invalidateQueries({ queryKey: ["batches"] });
    },
  });
}

export function useReleases(datasetId: string | undefined) {
  const client = useApiClient();
  return useQuery({
    queryKey: datasetKeys.releases(datasetId ?? "none"),
    enabled: datasetId !== undefined,
    queryFn: async () =>
      unwrap(
        await client.GET("/datasets/{dataset_id}/releases", {
          params: { path: { dataset_id: datasetId ?? "" } },
        }),
        checkListReleases,
      ),
  });
}

export type DatasetChange = components["schemas"]["DatasetChangeOut"];

/**
 * The trunk's append-only membership log, oldest entry first. The route is not
 * paged: `total` is the whole log.
 */
export function useDatasetChanges(datasetId: string | undefined) {
  const client = useApiClient();
  return useQuery({
    queryKey: datasetKeys.changes(datasetId ?? "none"),
    enabled: datasetId !== undefined,
    queryFn: async () =>
      unwrap(
        await client.GET("/datasets/{dataset_id}/changes", {
          params: { path: { dataset_id: datasetId ?? "" } },
        }),
        checkListDatasetChanges,
      ),
  });
}

/** The installed exporters, each declaring whether it is lossy. */
export function useFormats() {
  const client = useApiClient();
  return useQuery({
    queryKey: datasetKeys.formats(),
    queryFn: async () => unwrap(await client.GET("/formats", {}), checkListFormats),
    // A plugin set changes when somebody installs a package, not while a tab is
    // open. Long enough that a dialog does not refetch it on every open.
    staleTime: 5 * 60_000,
  });
}

/**
 * The models a release can be exported for, each naming the installed format
 * that writes for it. Derived from the same plugin set as `useFormats`, so it
 * goes stale on the same clock.
 */
export function useExportTargets() {
  const client = useApiClient();
  return useQuery({
    queryKey: datasetKeys.exportTargets(),
    queryFn: async () =>
      unwrap(await client.GET("/export-targets", {}), checkListExportTargets),
    staleTime: 5 * 60_000,
  });
}

/**
 * Cut a draft batch that corrects a completed one.
 *
 * **The forward-only model's one write.** A completed batch has no exit — the
 * kernel gives it none and none is coming — so changing settled work means a new
 * batch over the same assets, recording `parent_batch_id` back to the one it
 * corrects. Nothing about the parent moves.
 *
 * `assetIds` omitted means the parent's **whole membership**, which is the
 * server's default and the ordinary ask. A subset is the other one.
 */
export function useCreateCorrection(projectId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: {
      readonly batchId: string;
      readonly name: string;
      readonly assetIds?: readonly string[];
    }): Promise<Batch> =>
      unwrap(
        await client.POST("/batches/{batch_id}/corrections", {
          params: { path: { batch_id: input.batchId } },
          body: {
            name: input.name,
            // Omitted rather than sent empty when the caller wants everything:
            // `[]` and "all of them" are the same value on this route, and
            // relying on that coincidence would break the moment it stops being
            // one. `BatchCreate` already spells the opposite meaning.
            ...(input.assetIds === undefined ? {} : { asset_ids: [...input.assetIds] }),
          },
        }),
        checkCreateCorrectionBatch,
      ),
    onSuccess: () => {
      // A new batch in the project's listing, and the parent's own read moves
      // too — nothing on it changed, but a screen deriving "does this have
      // corrections" from the listing needs the new row.
      void queries.invalidateQueries({ queryKey: ["batches"] });
      void queries.invalidateQueries({ queryKey: ["projects", projectId] });
    },
  });
}

/**
 * Promote a completed batch into the trunk. Idempotent — a union, not an append.
 *
 * **The response is the whole point and was being thrown away** (audit F5). The
 * route answers an `AssetPage` of *the assets this press actually promoted*, and
 * the screen kept nothing but a button label. What a person could then observe
 * was: the word "Promoted", and nothing else — no count, no navigation, and
 * structurally nothing else on the row that could move, because promotion is not
 * a transition and the batch stays `completed`.
 *
 * That made three different outcomes identical: "promoted 3 of 48", "promoted
 * nothing because it was already done", and "the press did nothing at all". The
 * third is what a user concludes, and it is the only one that was never true.
 *
 * `promoted_asset_count` on `BatchOut` is the other half — the response says what
 * *this press* did, the field says what is in the trunk *now*, and only the
 * second survives a reload. Both are needed: the first cannot be recovered after
 * the fact, and the second cannot distinguish a fresh promotion from an old one.
 */
export function usePromoteBatch(projectId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (batchId: string) =>
      unwrap(
        await client.POST("/batches/{batch_id}/promote", {
          params: { path: { batch_id: batchId } },
        }),
        checkPromoteBatch,
      ),
    onSuccess: () => {
      void queries.invalidateQueries({ queryKey: ["projects", projectId] });
      void queries.invalidateQueries({ queryKey: ["datasets"] });
      // The batch's own read, because `promoted_asset_count` moved and nothing
      // else on it did. Without this the number a person just changed keeps its
      // old value until something unrelated refetches — the declaration-goes-
      // stale shape, one field over.
      void queries.invalidateQueries({ queryKey: ["batches"] });
    },
  });
}

/**
 * Publish a release: a tag, and optionally a split recipe.
 *
 * Tags are **case-sensitive** — the kernel's `ReleaseService.get_by_tag` says so,
 * unlike a project name, which is unique case-insensitively. Two opposite rules,
 * each beside its own index, and a surface that guessed would eventually pick the
 * wrong one.
 */
export function usePublishRelease(datasetId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: {
      tag: string;
      split?: SplitRecipe;
      allowUnreviewed?: boolean;
      excludeEstimatedDepth?: boolean;
    }) =>
      unwrap(
        await client.POST("/datasets/{dataset_id}/releases", {
          params: { path: { dataset_id: datasetId } },
          body: {
            tag: input.tag,
            allow_unreviewed: input.allowUnreviewed === true,
            exclude_estimated_depth: input.excludeEstimatedDepth === true,
            ...(input.split === undefined ? {} : { split: input.split }),
          },
        }),
        checkPublishRelease,
      ),
    onSuccess: () =>
      Promise.all([
        queries.invalidateQueries({ queryKey: datasetKeys.releases(datasetId) }),
        // Each asset's `release_tags` changes too, and is compared with the latest tag.
        queries.invalidateQueries({ queryKey: datasetKeys.allAssets(datasetId) }),
      ]),
  });
}

/**
 * Re-read and re-hash every blob the manifest names.
 *
 * Not `BlobStore.exists`, which is `is_file()` on a path *named by* the hash and
 * therefore proves nothing — it only tells `missing` from `corrupt`. A manifest
 * whose own bytes fail its hash answers `manifest_intact: false, checked: 0` and
 * stops, which is why the screen reports that case separately.
 */
export function useVerifyRelease(releaseId: string): UseQueryResult<ReleaseVerification, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: datasetKeys.verification(releaseId),
    // On demand: it re-reads every blob in the release, which is not something to
    // do because a list rendered.
    enabled: false,
    queryFn: async () =>
      unwrap(
        await client.GET("/releases/{release_id}/verify", {
          params: { path: { release_id: releaseId } },
        }),
        checkVerifyRelease,
      ),
  });
}

/**
 * What a publish of the dataset would freeze, judged now (`docs/content/quality.md`).
 * Metadata only, so it is read with the rest of the working copy; it never
 * changes data, and the publish guards re-check on their own.
 */
export function useDatasetQuality(datasetId: string | undefined): UseQueryResult<QualityReport, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: datasetKeys.quality(datasetId ?? "none"),
    enabled: datasetId !== undefined,
    staleTime: 5 * 60_000,
    refetchOnWindowFocus: false,
    queryFn: async () =>
      unwrap(
        await client.GET("/datasets/{dataset_id}/quality", {
          params: { path: { dataset_id: datasetId ?? "" } },
        }),
        checkDatasetQuality,
      ),
  });
}

/**
 * A release's quality report. On demand, as verify is: it re-reads every blob
 * the manifest names. Release scope only — what one model's format loses is
 * the Export panel's own preflight, from the same compatibility rows.
 */
export function useReleaseQuality(releaseId: string): UseQueryResult<QualityReport, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: datasetKeys.releaseQuality(releaseId),
    enabled: false,
    queryFn: async () =>
      unwrap(
        await client.GET("/releases/{release_id}/quality", {
          params: { path: { release_id: releaseId } },
        }),
        checkGetReleaseQuality,
      ),
  });
}

/**
 * The report an export of these inputs would carry, read for its `format_notes`.
 * A courtesy: one attempt, and no refetch while the inputs stand, because the
 * check reads the whole release and a release is immutable.
 */
export function useExportCheck(
  releaseId: string,
  input: { readonly target: string; readonly recipe: string | null; readonly recipeVersion: string | null; readonly enabled: boolean },
): UseQueryResult<ExportCompatibility, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: datasetKeys.exportCheck(releaseId, input.target, input.recipe, input.recipeVersion),
    enabled: input.enabled,
    staleTime: Infinity,
    retry: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    queryFn: async () =>
      unwrap(
        await client.GET("/releases/{release_id}/export-compatibility", {
          params: {
            path: { release_id: releaseId },
            query: { target: input.target, ...(input.recipe === null ? {} : { recipe: input.recipe }) },
          },
        }),
        checkCheckExport,
      ),
  });
}

/**
 * Export a release, and hand the archive to the browser.
 *
 * **`allow_lossy` is a third gate word**, beside `confirm=` and
 * `allow_destructive=`, and the kernel is emphatic that the three are never one
 * `except`: `confirm` guards destroying data, `allow_destructive` guards narrowing
 * a contract, and this one guards emitting an *incomplete copy* of something that
 * stays intact.
 *
 * The consent flow is attempt, read `LOSSY_EXPORT_NOT_CONSENTED` off the 409,
 * ask, and retry with the flag. `useExportCheck` reads the same report up front,
 * for its notes alone, and decides nothing here. `FormatOut.lossy` says
 * which formats can produce it — declared by the format, because a bbox-only
 * format loses a polygon whether or not today's dataset holds one.
 *
 * Addressed to a **target** — the model the release will train — never to a
 * format: the route takes exactly one of the two, and a target is what the
 * catalog offers a person.
 */
export function useExportRelease(releaseId: string) {
  const client = useApiClient();
  return useMutation({
    mutationFn: async (input: { target: string; recipe?: string; allowLossy?: boolean }) =>
      unwrap(
        await client.POST("/releases/{release_id}/export", {
          params: {
            path: { release_id: releaseId },
            query: {
              target: input.target,
              ...(input.recipe === undefined ? {} : { recipe: input.recipe }),
              ...(input.allowLossy === true ? { allow_lossy: true } : {}),
            },
          },
        }),
        checkExportRelease,
      ),
  });
}

// --- pre-processing recipes ----------------------------------------------------

export type PreprocessingRecipe = components["schemas"]["PreprocessingRecipeOut"];
export type PreprocessingRecipePage = components["schemas"]["PreprocessingRecipePage"];
export type PreprocessingPreview = components["schemas"]["PreprocessingPreviewOut"];
export type PreviewAnnotation = components["schemas"]["PreviewAnnotationOut"];
export type SplitAssignment = components["schemas"]["SplitAssignmentOut"];
export type SplitReport = components["schemas"]["SplitReportOut"];
export type AugmentOperation = components["schemas"]["AugmentOperationOut"];
export type AugmentParameter = components["schemas"]["AugmentParameterOut"];
export type RecipeAssessment = components["schemas"]["RecipeAssessmentOut"];
export type RecipePreset = components["schemas"]["RecipePresetOut"];
export type BalanceReport = components["schemas"]["BalanceReportOut"];
export type StepCompatibility = components["schemas"]["StepCompatibilityOut"];
type RecipeSpecBody = components["schemas"]["RecipeSpecBody"];

export const recipeKeys = {
  recipes: (projectId: string) => ["projects", projectId, "preprocessing-recipes"] as const,
  // The spec is part of the key: two specs are two renderings of the same
  // asset, and sharing one key would make editing the draft a cache overwrite.
  preview: (projectId: string, assetId: string, variant: number, spec: string, showcase: boolean, target: string | null) =>
    ["projects", projectId, "preprocessing-preview", assetId, variant, spec, showcase, target] as const,
  assignment: (releaseId: string) => ["releases", releaseId, "assignment"] as const,
  splitReport: (releaseId: string) => ["releases", releaseId, "split-report"] as const,
  operations: () => ["augmentation-operations"] as const,
  presets: () => ["recipe-presets"] as const,
  assessment: (releaseId: string, target: string, spec: string) => ["releases", releaseId, "recipe-assessment", target, spec] as const,
};

/**
 * A project's recipes. Named resources with no state and no `allowed_actions`:
 * every operation is always offered, and nothing here gates one.
 */
export function usePreprocessingRecipes(
  projectId: string,
): UseQueryResult<PreprocessingRecipePage, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: recipeKeys.recipes(projectId),
    queryFn: async () =>
      unwrap(
        await client.GET("/projects/{project_id}/preprocessing-recipes", {
          params: { path: { project_id: projectId } },
        }),
        checkListPreprocessingRecipes,
      ),
  });
}

export function useCreatePreprocessingRecipe(projectId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: { name: string; spec: RecipeSpecBody }) =>
      unwrap(
        await client.POST("/projects/{project_id}/preprocessing-recipes", {
          params: { path: { project_id: projectId } },
          body: { name: input.name, spec: input.spec },
        }),
        checkCreatePreprocessingRecipe,
      ),
    onSuccess: () => queries.invalidateQueries({ queryKey: recipeKeys.recipes(projectId) }),
  });
}

/** The whole recipe, replaced. `name` renames it when it differs from `current`. */
export function useUpdatePreprocessingRecipe(projectId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: { current: string; name: string; spec: RecipeSpecBody }) =>
      unwrap(
        await client.PUT("/projects/{project_id}/preprocessing-recipes/{name}", {
          params: { path: { project_id: projectId, name: input.current } },
          body: { name: input.name, spec: input.spec },
        }),
        checkUpdatePreprocessingRecipe,
      ),
    onSuccess: () => queries.invalidateQueries({ queryKey: recipeKeys.recipes(projectId) }),
  });
}

export function useDeletePreprocessingRecipe(projectId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (name: string) =>
      unwrap(
        await client.DELETE("/projects/{project_id}/preprocessing-recipes/{name}", {
          params: { path: { project_id: projectId, name } },
        }),
        checkDeletePreprocessingRecipe,
      ),
    onSuccess: () => queries.invalidateQueries({ queryKey: recipeKeys.recipes(projectId) }),
  });
}

/**
 * One asset through a spec, rendered for a screen — the export's own kernel
 * path over a one-asset manifest, capped to 512 pixels on the longer side.
 *
 * A `POST` read as a query: the request creates nothing, and the response is
 * a function of `(asset, variant, spec, showcase, target)`, which is what the key
 * spells; `showcase` asks for the step at its declared strength rather than
 * one seeded draw, and `target` narrows the labels as an export to it does. The
 * previous picture is kept while a new spec is rendering, so a keystroke in the
 * width field changes the cell rather than blanking it. A spec that cannot be
 * sent yet (`null`) leaves the query idle.
 */
export function usePreprocessingPreview(
  projectId: string,
  assetId: string | undefined,
  variant: number,
  spec: RecipeSpecBody | null,
  specKey: string,
  showcase = false,
  target: string | null = null,
): UseQueryResult<PreprocessingPreview, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: recipeKeys.preview(projectId, assetId ?? "none", variant, specKey, showcase, target),
    enabled: assetId !== undefined && spec !== null,
    placeholderData: keepPreviousData,
    // The server says `no-store`, and a rendering of a spec that is still
    // being edited is not worth refetching on focus either.
    staleTime: 60_000,
    queryFn: async () =>
      unwrap(
        await client.POST("/projects/{project_id}/preprocessing-preview", {
          params: { path: { project_id: projectId } },
          body: {
            asset_id: assetId ?? "",
            variant,
            spec: spec ?? { steps: [], variants_per_asset: 0 },
            showcase,
            target,
          },
        }),
        checkPreviewPreprocessing,
      ),
  });
}

/**
 * Every registered augmentation, once per version, with its parameters. The
 * registry is the installation's code, so it changes only when the server is
 * upgraded: read once per session.
 */
export function useAugmentationOperations(): UseQueryResult<AugmentOperation[], Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: recipeKeys.operations(),
    staleTime: Infinity,
    queryFn: async () => unwrap(await client.GET("/augmentation-operations", {}), checkListAugmentationOperations).items,
  });
}

/** The ready-made recipes to start a draft from. A property of the build, like the operations: read once. */
export function useRecipePresets(): UseQueryResult<RecipePreset[], Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: recipeKeys.presets(),
    staleTime: Infinity,
    queryFn: async () => unwrap(await client.GET("/recipe-presets", {}), checkListRecipePresets).items,
  });
}

/**
 * What a draft recipe would do to one release for one target: the resolver's
 * verdicts per step and the files an export writes, or the refusal it would
 * answer with. A `POST` read as a query, keyed by the spec as `specKey` spells
 * it; a spec that cannot be sent yet (`null`) leaves it idle.
 */
export function useRecipeAssessment(
  releaseId: string | undefined,
  target: string | undefined,
  spec: RecipeSpecBody | null,
  specKey: string,
): UseQueryResult<RecipeAssessment, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: recipeKeys.assessment(releaseId ?? "none", target ?? "none", specKey),
    enabled: releaseId !== undefined && target !== undefined && spec !== null,
    placeholderData: keepPreviousData,
    staleTime: 60_000,
    queryFn: async () =>
      unwrap(
        await client.POST("/releases/{release_id}/recipe-assessment", {
          params: { path: { release_id: releaseId ?? "" }, query: { target: target ?? "" } },
          body: spec ?? { steps: [], variants_per_asset: 0 },
        }),
        checkAssessRecipe,
      ),
  });
}

/**
 * The folds a release's split recipe cuts over its frozen asset set. Enabled
 * only for a release that has a split: one without answers `NO_SPLIT_RECIPE`,
 * which is an answer about the release and not a failure to render.
 */
export function useReleaseAssignment(
  releaseId: string | undefined,
): UseQueryResult<SplitAssignment, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: recipeKeys.assignment(releaseId ?? "none"),
    enabled: releaseId !== undefined,
    // A release is immutable, so its cut is too.
    staleTime: Infinity,
    queryFn: async () =>
      unwrap(
        await client.GET("/releases/{release_id}/assignment", {
          params: { path: { release_id: releaseId ?? "" } },
        }),
        checkGetReleaseAssignment,
      ),
  });
}

/**
 * What a release's split recipe came to, per fold. Enabled only for a release
 * that has a split — the history asks for the open one alone — and, a release
 * being immutable, read once.
 */
export function useReleaseSplitReport(releaseId: string | undefined): UseQueryResult<SplitReport, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: recipeKeys.splitReport(releaseId ?? "none"),
    enabled: releaseId !== undefined,
    staleTime: Infinity,
    queryFn: async () =>
      unwrap(
        await client.GET("/releases/{release_id}/split-report", {
          params: { path: { release_id: releaseId ?? "" } },
        }),
        checkGetReleaseSplitReport,
      ),
  });
}

/**
 * Watch a queued unit of work to its end.
 *
 * The generic twin of `useIngestJob`, over `/background-jobs`, and it takes the
 * same `usePollingQuery` unchanged — `processed`/`total` mean what they mean
 * there, and `total` is null when the work cannot know it up front.
 *
 * Three terminal states rather than two: a job can be `cancelled` as well as
 * `succeeded` or `failed`, and a poller that only stopped on the first two would
 * spin forever on the third. `isSettled` is named for the terminal condition
 * precisely so that adding a state is a change here rather than a silent leak.
 */
export function useBackgroundJob(jobId: string | null): UseQueryResult<BackgroundJob, Error> {
  const client = useApiClient();
  return useQuery(backgroundJobOptions(client, jobId));
}

/** Watch several at once, and answer the ids of those that have settled. */
export function useSettledBackgroundJobs(jobIds: readonly string[]): readonly string[] {
  const client = useApiClient();
  return useQueries({
    queries: jobIds.map((jobId) => backgroundJobOptions(client, jobId)),
    combine: settledIds,
  });
}

function settledIds(results: readonly UseQueryResult<BackgroundJob, Error>[]): readonly string[] {
  return results.flatMap(({ data }) => (data !== undefined && isSettledJob(data) ? [data.id] : []));
}

function isSettledJob(job: BackgroundJob): boolean {
  return job.state === "succeeded" || job.state === "failed" || job.state === "cancelled";
}

function backgroundJobOptions(client: VisionSetDataClient, jobId: string | null) {
  return pollingQueryOptions<BackgroundJob>({
    queryKey: ["background-jobs", jobId ?? "none"],
    queryFn: async () =>
      unwrap(
        await client.GET("/background-jobs/{job_id}", {
          params: { path: { job_id: jobId ?? "" } },
        }),
        checkGetBackgroundJob,
      ),
    isSettled: isSettledJob,
    enabled: jobId !== null,
  });
}

/**
 * Fetch what a finished job produced.
 *
 * A separate call from the poll for the reason the API keeps them separate: the
 * job is read every couple of seconds and wants JSON, and the archive is asked
 * for exactly once.
 *
 * `accept: "blob"` and `checkJobArtifact` is `checkBlob` — the contract declares
 * this response with an empty schema, OpenAPI for "bytes, and nothing more to
 * say". The check earns its place: an error page served as JSON and read as a blob
 * would otherwise be saved to disk as `release.zip`.
 */
export function useJobArtifact() {
  const client = useApiClient();
  return useMutation({
    mutationFn: async (jobId: string) =>
      unwrap(
        await client.GET("/background-jobs/{job_id}/artifact", {
          params: { path: { job_id: jobId } },
          accept: "blob",
        }),
        checkGetBackgroundJobArtifact,
      ),
  });
}

/** The manifest, byte for byte — never re-serialized, because its hash is *of* it. */
export function useDownloadManifest(releaseId: string) {
  const client = useApiClient();
  return useMutation({
    mutationFn: async () => {
      const result = await client.GET("/releases/{release_id}/manifest", {
        params: { path: { release_id: releaseId } },
        accept: "blob",
      });
      return unwrap(result, checkGetReleaseManifest);
    },
  });
}

// --- project readiness --------------------------------------------------------

/**
 * The two facts the first-run surfaces are built on.
 *
 * Two, and not the five a four-station onboarding checklist would need —
 * `currentStep`, and the `hasReleases` two-hop that closes it. The Overview reads the project's
 * real state and renders one invitation for it, which needs to know whether the
 * project has classes and whether it has images and nothing else. Fields kept
 * "in case" are how a hook ends up making four requests to answer two questions.
 */
export interface ProjectReadiness {
  readonly hasSchema: boolean;
  readonly hasAssets: boolean;
}

/**
 * The one answer to "what does this project have yet?".
 *
 * ## One spelling for "has a schema"
 *
 * The question used to be asked three different ways — `schema.data ===
 * undefined`, `code === "SCHEMA_NOT_FOUND"`, `active === null` — and three
 * spellings of one fact are free to drift. This hook is the single source of
 * truth from here on: new code asks this, and the older sites migrate as they
 * are touched. The rule itself is `ProjectScreen`'s: **`SCHEMA_NOT_FOUND` is an
 * answer, not a failure** — a project starts schema-less on purpose, so
 * that 404 means `hasSchema: false` while any other failure means this hook has
 * no answer at all.
 *
 * ## Zero new requests on the project screen
 *
 * Composed from `useActiveSchema` and `useProjectStats`, both of which the
 * project header already runs — TanStack Query keys them identically, so
 * mounting this beside the header costs nothing. It deliberately does **not**
 * read `useSchemaVersions`: the version list is fetched when the history tab
 * opens and never before, and a readiness probe that changed that would be a
 * probe with a price.
 *
 * ## `null` until both sources have answered
 *
 * An invitation drawn from half an answer says something false with confidence —
 * "define your first classes" to somebody who has fifty. While either source is
 * pending, or the schema failed for a reason that is not the schema-less 404,
 * there is no readiness and the caller decides what to draw without one.
 */
export function useProjectReadiness(projectId: string): ProjectReadiness | null {
  const schema = useActiveSchema(projectId);
  const stats = useProjectStats(projectId);

  const schemaless = schema.isError && asApiError(schema.error).code === "SCHEMA_NOT_FOUND";
  if (stats.data === undefined) return null;
  if (schema.data === undefined && !schemaless) return null;

  return { hasSchema: !schemaless, hasAssets: stats.data.asset_count > 0 };
}

/**
 * Saved curation views, read and written through the generated client
 * (`docs/content/curation.md`).
 *
 * Keyed under the project. Reading a view never recomputes it, so nothing here
 * runs or freezes one but the mutation a person pressed.
 */

import { keepPreviousData, useMutation, useQuery, useQueryClient, type UseMutationResult, type UseQueryResult } from "@tanstack/react-query";

import { useApiClient } from "../data/VisionSetDataProvider";
import { unwrap } from "../data/errors";
import type { components } from "../generated/api";
import {
  checkCreateCurationView,
  checkDeleteCurationView,
  checkFreezeCurationView,
  checkGetCurationView,
  checkListCurationViews,
  checkRunCurationView,
  checkSetCurationItemStatus,
} from "../generated/checks";

export type CurationView = components["schemas"]["CurationViewOut"];
export type CurationViewPage = components["schemas"]["CurationViewPage"];
export type CurationViewDetail = components["schemas"]["CurationViewDetailOut"];
export type CurationViewState = components["schemas"]["CurationViewStateOut"];
export type CurationSpec = components["schemas"]["CurationSpecOut"];
export type CurationSpecBody = components["schemas"]["CurationSpecBody"];
export type CurationItem = components["schemas"]["CurationItemOut"];
export type CurationItemStatus = components["schemas"]["CurationItemStatus"];
export type CurationFreshness = components["schemas"]["CurationFreshness"];

/** Items a page of a view holds. */
export const VIEW_ITEMS_PAGE = 24;

export const curationViewKeys = {
  all: (projectId: string) => ["projects", projectId, "curation-views"] as const,
  list: (projectId: string) => [...curationViewKeys.all(projectId), "list"] as const,
  view: (projectId: string, name: string) => [...curationViewKeys.all(projectId), "view", name] as const,
  page: (projectId: string, name: string, status: CurationItemStatus | null, offset: number) => [...curationViewKeys.view(projectId, name), status, offset] as const,
};

export function useCurationViews(projectId: string, enabled: boolean): UseQueryResult<CurationViewPage, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: curationViewKeys.list(projectId),
    enabled,
    queryFn: async () => unwrap(await client.GET("/projects/{project_id}/curation-views", { params: { path: { project_id: projectId } } }), checkListCurationViews),
  });
}

/** The newest revision, its evidence against the workspace now, and one page of its items. */
export function useCurationView(projectId: string, name: string, status: CurationItemStatus | null, offset: number): UseQueryResult<CurationViewDetail, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: curationViewKeys.page(projectId, name, status, offset),
    placeholderData: keepPreviousData,
    // Freshness is a claim about now: a detail reopened is read again.
    staleTime: 0,
    queryFn: async () =>
      unwrap(
        await client.GET("/projects/{project_id}/curation-views/{name}", {
          params: { path: { project_id: projectId, name }, query: { limit: VIEW_ITEMS_PAGE, offset, ...(status === null ? {} : { status }) } },
        }),
        checkGetCurationView,
      ),
  });
}

export function useCreateCurationView(projectId: string): UseMutationResult<CurationViewState, Error, { readonly name: string; readonly spec: CurationSpecBody }> {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async ({ name, spec }) =>
      unwrap(
        await client.POST("/projects/{project_id}/curation-views", { params: { path: { project_id: projectId } }, body: { name, mode: "query", spec } }),
        checkCreateCurationView,
      ),
    onSuccess: () => {
      void queries.invalidateQueries({ queryKey: curationViewKeys.list(projectId) });
    },
  });
}

/** `run` computes a query again; `freeze` computes it and keeps the result. Each adds a revision. */
export function useComputeCurationView(projectId: string, name: string): UseMutationResult<CurationViewState, Error, "run" | "freeze"> {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (how) => {
      const params = { path: { project_id: projectId, name } };
      return how === "run"
        ? unwrap(await client.POST("/projects/{project_id}/curation-views/{name}/run", { params }), checkRunCurationView)
        : unwrap(await client.POST("/projects/{project_id}/curation-views/{name}/freeze", { params }), checkFreezeCurationView);
    },
    // Settled, not succeeded: a refusal such as a freeze from elsewhere means the view shown moved.
    onSettled: () => {
      void queries.invalidateQueries({ queryKey: curationViewKeys.all(projectId) });
    },
  });
}

export interface ItemStatusInput {
  readonly key: string;
  readonly status: CurationItemStatus;
  /** The revision on screen, so a newer one is never marked by mistake. */
  readonly revision: number;
}

export function useSetCurationItemStatus(projectId: string, name: string): UseMutationResult<CurationItem, Error, ItemStatusInput> {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (body) =>
      unwrap(
        await client.POST("/projects/{project_id}/curation-views/{name}/item-status", { params: { path: { project_id: projectId, name } }, body: { ...body } }),
        checkSetCurationItemStatus,
      ),
    onSuccess: (item) => {
      // The server's answer at once, so the row never shows its old status while the page is read again.
      queries.setQueriesData<CurationViewDetail>({ queryKey: curationViewKeys.view(projectId, name) }, (page) =>
        page === undefined ? page : { ...page, items: page.items.map((one) => (one.key === item.key ? item : one)) },
      );
    },
    onSettled: () => {
      void queries.invalidateQueries({ queryKey: curationViewKeys.view(projectId, name) });
    },
  });
}

export function useDeleteCurationView(projectId: string): UseMutationResult<unknown, Error, string> {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (name) =>
      unwrap(await client.DELETE("/projects/{project_id}/curation-views/{name}", { params: { path: { project_id: projectId, name } } }), checkDeleteCurationView),
    onSuccess: (_answer, name) => {
      queries.removeQueries({ queryKey: curationViewKeys.view(projectId, name) });
      void queries.invalidateQueries({ queryKey: curationViewKeys.list(projectId) });
    },
  });
}

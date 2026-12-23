/**
 * Sending an analytics selection to correction, through the generated client
 * (`docs/content/batches.md`, *Correcting an analytics selection*). The server
 * plans and judges; nothing here decides what can be corrected.
 */

import { keepPreviousData, useMutation, useQuery, useQueryClient, type UseMutationResult, type UseQueryResult } from "@tanstack/react-query";

import { useApiClient } from "../data/VisionSetDataProvider";
import { unwrap } from "../data/errors";
import type { components } from "../generated/api";
import { checkCreateSelectionCorrections, checkGetSelectionCorrectionPlan } from "../generated/checks";

export type CorrectionPlan = components["schemas"]["CorrectionPlanOut"];
export type CreatedCorrections = components["schemas"]["CreatedCorrectionsOut"];
export type CorrectionLeftOut = components["schemas"]["CorrectionLeftOutOut"];

const planKeys = {
  all: (token: string) => ["analytics", "selections", token, "correction-plan"] as const,
  named: (token: string, name: string) => [...planKeys.all(token), name] as const,
};

/**
 * What sending this selection would create under `name`. A plan is a claim about
 * now, so none is kept: each name and each opening asks again.
 */
export function useCorrectionPlan(token: string, name: string, enabled: boolean): UseQueryResult<CorrectionPlan, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: planKeys.named(token, name),
    enabled: enabled && name !== "",
    placeholderData: keepPreviousData,
    staleTime: 0,
    gcTime: 0,
    retry: false,
    queryFn: async () =>
      unwrap(await client.GET("/analytics/selections/{token}/correction-plan", { params: { path: { token }, query: { name } } }), checkGetSelectionCorrectionPlan),
  });
}

export function useCreateSelectionCorrections(projectId: string, datasetId: string | undefined, token: string): UseMutationResult<CreatedCorrections, Error, string> {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (name) =>
      unwrap(await client.POST("/analytics/selections/{token}/corrections", { params: { path: { token } }, body: { name } }), checkCreateSelectionCorrections),
    onSuccess: () => {
      void queries.invalidateQueries({ queryKey: ["batches"] });
      void queries.invalidateQueries({ queryKey: ["projects", projectId] });
      if (datasetId !== undefined) void queries.invalidateQueries({ queryKey: ["datasets", datasetId, "analytics"] });
    },
    // A refusal means the plan it was confirmed from no longer holds.
    onError: () => {
      void queries.invalidateQueries({ queryKey: planKeys.all(token) });
    },
  });
}

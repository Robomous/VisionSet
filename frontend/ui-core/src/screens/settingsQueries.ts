import { useQuery, type UseQueryResult } from "@tanstack/react-query";

import { unwrap } from "../data/errors";
import { useApiClient } from "../data/VisionSetDataProvider";
import { checkGetWorkspaceSettings, checkHealth } from "../generated/checks";
import type { components, operations } from "../generated/api";

export type Health = operations["health"]["responses"][200]["content"]["application/json"];
export type WorkspaceSettings = components["schemas"]["WorkspaceSettingsOut"];
export type TrackingStatus = components["schemas"]["TrackingStatusOut"];
export type ExecutorVariable = components["schemas"]["ExecutorVariableOut"];

export const settingsKeys = {
  health: () => ["health"] as const,
  workspace: () => ["settings", "workspace"] as const,
};

/** `GET /health`: the server's liveness answer, which carries the version it runs. */
export function useHealth(): UseQueryResult<Health, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: settingsKeys.health(),
    queryFn: async () => unwrap(await client.GET("/health", {}), checkHealth),
  });
}

/**
 * `GET /settings`: the tracking status and the executor's values of the process
 * answering, read once when it started. Nothing on the page can change them.
 */
export function useWorkspaceSettings(): UseQueryResult<WorkspaceSettings, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: settingsKeys.workspace(),
    queryFn: async () => unwrap(await client.GET("/settings", {}), checkGetWorkspaceSettings),
  });
}

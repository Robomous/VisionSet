/**
 * A tracking run over a sequence, as the annotation page asks for it: the
 * source's occurrences, the launch, the run's answer, its cancel, and the one
 * write — accepting the proposed tracks a person kept.
 *
 * Nothing before the acceptance writes: the launch and the read store only the
 * run's background job row, and a rejected proposal is never sent anywhere.
 */

import { useMutation, useQuery, useQueryClient, type UseQueryResult } from "@tanstack/react-query";

import { useApiClient } from "../data/VisionSetDataProvider";
import { unwrap } from "../data/errors";
import type { ClearedConnectionId } from "../data/remoteSend";
import {
  checkAcceptTrackProposals,
  checkCancelBackgroundJob,
  checkGetTrackProposals,
  checkListFrameOccurrences,
  checkProposeTracksJob,
} from "../generated/checks";
import type { components } from "../generated/api";
import { batchKeys, type BackgroundJob } from "../screens/queries";
import { jobKeys } from "./jobQueries";
import type { AssociationParameters, TrackProposal, TrackProposalOrigin, TrackProposalSet } from "./trackRunModel";
import { trackKeys, type FrameOccurrence } from "./trackQueries";

export type TrackProposalAcceptance = components["schemas"]["TrackProposalAcceptanceOut"];

export const trackRunKeys = {
  occurrencesOfSource: (sourceId: string) => ["occurrences", "source", sourceId] as const,
  /** Not under `["jobs", jobId]`: every write to the job invalidates that prefix, and a run's answer never changes. */
  proposals: (jobId: string, runId: string) => ["track-proposals", jobId, runId] as const,
};

/** Every occurrence of one sequence source, in position order. */
export function useSourceOccurrences(sourceId: string | null): UseQueryResult<readonly FrameOccurrence[], Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: trackRunKeys.occurrencesOfSource(sourceId ?? "none"),
    enabled: sourceId !== null,
    queryFn: async (): Promise<readonly FrameOccurrence[]> =>
      unwrap(
        await client.GET("/sources/{source_id}/occurrences", { params: { path: { source_id: sourceId ?? "" } } }),
        checkListFrameOccurrences,
      ).items,
  });
}

export interface ProposeTracksInput {
  readonly connectionId: ClearedConnectionId;
  readonly sourceId: string;
  readonly start: number;
  readonly end: number;
  readonly prompt: string | null;
  readonly association: AssociationParameters;
  readonly minimumConfidence: number | null;
}

/** Launch a run. The answer is the queued background job; nothing is written. */
export function useProposeTracks(jobId: string) {
  const client = useApiClient();
  return useMutation({
    mutationFn: async (input: ProposeTracksInput): Promise<BackgroundJob> =>
      unwrap(
        await client.POST("/jobs/{job_id}/track-proposals", {
          params: { path: { job_id: jobId } },
          body: {
            connection_id: input.connectionId,
            source_id: input.sourceId,
            start: input.start,
            end: input.end,
            mode: "detection_association",
            ...(input.prompt === null ? {} : { prompt: input.prompt }),
            association: input.association,
            ...(input.minimumConfidence === null ? {} : { minimum_confidence: input.minimumConfidence }),
          },
        }),
        checkProposeTracksJob,
      ),
  });
}

/** What a succeeded run proposed. Asked only once the run says it succeeded; the answer never changes. */
export function useTrackProposals(jobId: string, runId: string | null, ready: boolean): UseQueryResult<TrackProposalSet, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: trackRunKeys.proposals(jobId, runId ?? "none"),
    enabled: runId !== null && ready,
    staleTime: Infinity,
    queryFn: async () =>
      unwrap(
        await client.GET("/jobs/{job_id}/track-proposals/{run_id}", {
          params: { path: { job_id: jobId, run_id: runId ?? "" } },
        }),
        checkGetTrackProposals,
      ),
  });
}

/** Ask a run to stop. A running one is only told, and its poll says when it has. */
export function useCancelBackgroundJob() {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (runId: string): Promise<BackgroundJob> =>
      unwrap(
        await client.POST("/background-jobs/{job_id}/cancel", { params: { path: { job_id: runId } } }),
        checkCancelBackgroundJob,
      ),
    onSuccess: (job) => {
      queries.setQueryData(["background-jobs", job.id], job);
    },
  });
}

/**
 * Store the kept proposals, all or none: each box as a reviewed model label,
 * each track with one observation per occurrence. Every frame it can touch is
 * reread — its labels, its progress and its declaration.
 */
export function useAcceptTrackProposals(jobId: string, batchId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: { readonly origin: TrackProposalOrigin; readonly tracks: readonly TrackProposal[] }): Promise<TrackProposalAcceptance> =>
      unwrap(
        await client.POST("/jobs/{job_id}/track-proposals/accept", {
          params: { path: { job_id: jobId } },
          body: { origin: input.origin, tracks: [...input.tracks] },
        }),
        checkAcceptTrackProposals,
      ),
    onSettled: () => {
      void queries.invalidateQueries({ queryKey: trackKeys.all });
      void queries.invalidateQueries({ queryKey: ["jobs", jobId, "assets"] });
      void queries.invalidateQueries({ queryKey: jobKeys.progress(jobId) });
      void queries.invalidateQueries({ queryKey: jobKeys.job(jobId) });
      void queries.invalidateQueries({ queryKey: batchKeys.jobAssets(batchId, jobId) });
      void queries.invalidateQueries({ queryKey: batchKeys.batch(batchId) });
    },
  });
}

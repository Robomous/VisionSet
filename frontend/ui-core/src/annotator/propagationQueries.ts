/**
 * Propagation from keyframes, as the annotation page asks for it: the launch,
 * the run's progress and answer, the status of each proposal, and the one
 * write — accepting the proposals a person kept.
 *
 * Nothing before the acceptance writes: the launch stores only the run's
 * background job row, and a review reads. Cancelling goes through the queue's
 * own cancel (`useCancelBackgroundJob`).
 */

import { keepPreviousData, useMutation, useQuery, useQueryClient, type UseQueryResult } from "@tanstack/react-query";
import { useCallback } from "react";

import { useApiClient } from "../data/VisionSetDataProvider";
import { unwrap } from "../data/errors";
import { usePollingQuery } from "../data/polling";
import type { ClearedConnectionId } from "../data/remoteSend";
import {
  checkAcceptSequenceProposals,
  checkGetSequenceRun,
  checkListBackgroundJobs,
  checkProposeSequenceJob,
  checkRefreshSequenceProposals,
  checkReviewSequenceProposals,
} from "../generated/checks";
import type { components } from "../generated/api";
import { batchKeys, type BackgroundJob } from "../screens/queries";
import { jobKeys } from "./jobQueries";
import { sequenceJobRecords, watchedActive, type SequenceJobRecord } from "./propagationCorrection";
import type { PropagationDirection, PropagationOrigin, PropagationProposal, SequenceAcceptance, SequenceRun } from "./propagationModel";
import { trackKeys } from "./trackQueries";

export type SequenceReview = components["schemas"]["SequenceReviewOut"];

export const propagationKeys = {
  /** Not under `["jobs", jobId]`: a run's answer never changes once settled, so a write has nothing here to reread. */
  run: (jobId: string, runId: string) => ["sequence-runs", jobId, runId] as const,
  /** Under the job: every write to it can move a proposal's status, so every write rereads it. */
  review: (jobId: string, runId: string) => ["jobs", jobId, "sequence-review", runId] as const,
  /** Every background job, read for the sequence's runs; not a job id, so never one job's poll. */
  jobs: ["background-jobs", "sequence-runs"] as const,
};

export interface ProposeSequenceInput {
  readonly connectionId: ClearedConnectionId;
  readonly sourceId: string;
  readonly start: number;
  readonly end: number;
  readonly direction: PropagationDirection;
  readonly seeds: readonly { readonly occurrenceId: string; readonly annotationId: string }[];
}

/** Launch a run. The answer is the queued background job; nothing is written. */
export function useProposeSequence(jobId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: ProposeSequenceInput): Promise<BackgroundJob> =>
      unwrap(
        await client.POST("/jobs/{job_id}/sequence-proposals", {
          params: { path: { job_id: jobId } },
          body: {
            connection_id: input.connectionId,
            source_id: input.sourceId,
            start: input.start,
            end: input.end,
            direction: input.direction,
            seeds: input.seeds.map((one) => ({ occurrence_id: one.occurrenceId, annotation_id: one.annotationId })),
          },
        }),
        checkProposeSequenceJob,
      ),
    onSettled: () => void queries.invalidateQueries({ queryKey: propagationKeys.jobs }),
  });
}

const SETTLED = new Set(["succeeded", "failed", "cancelled"]);

/** A run's state and progress, polled until it settles; its proposals arrive with it once it completed or was cancelled. */
export function useSequenceRun(jobId: string, runId: string | null, live = true): UseQueryResult<SequenceRun, Error> {
  const client = useApiClient();
  return usePollingQuery({
    queryKey: propagationKeys.run(jobId, runId ?? "none"),
    enabled: live && runId !== null,
    isSettled: (run) => SETTLED.has(run.state),
    queryFn: async () =>
      unwrap(
        await client.GET("/jobs/{job_id}/sequence-proposals/{run_id}", {
          params: { path: { job_id: jobId, run_id: runId ?? "" } },
        }),
        checkGetSequenceRun,
      ),
  });
}

/**
 * Each proposal's status as the kernel reads it now. A read, though it is a
 * POST: keyed under the job so every write rereads it, and the rejects travel
 * with it because the kernel never stores them.
 */
export function useSequenceReview(
  jobId: string,
  runId: string | null,
  origin: PropagationOrigin | null,
  proposals: readonly PropagationProposal[],
  rejected: ReadonlySet<string>,
  live = true,
): UseQueryResult<SequenceReview, Error> {
  const client = useApiClient();
  const rejects = [...rejected].sort();
  return useQuery({
    queryKey: [...propagationKeys.review(jobId, runId ?? "none"), rejects],
    enabled: live && runId !== null && origin !== null && proposals.length > 0,
    placeholderData: keepPreviousData,
    queryFn: async () =>
      unwrap(
        await client.POST("/jobs/{job_id}/sequence-proposals/review", {
          params: { path: { job_id: jobId } },
          body: { origin: origin!, proposals: [...proposals], rejected: rejects },
        }),
        checkReviewSequenceProposals,
      ),
  });
}

/**
 * Store the kept proposals, all or none, as reviewed model labels. Every frame
 * it can touch is reread — its labels, its progress and its declaration — and
 * so is every status.
 */
export function useAcceptSequenceProposals(jobId: string, batchId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: {
      readonly origin: PropagationOrigin;
      readonly proposals: readonly PropagationProposal[];
    }): Promise<SequenceAcceptance> =>
      unwrap(
        await client.POST("/jobs/{job_id}/sequence-proposals/accept", {
          params: { path: { job_id: jobId } },
          body: { origin: input.origin, proposals: [...input.proposals] },
        }),
        checkAcceptSequenceProposals,
      ),
    onSettled: () => {
      void queries.invalidateQueries({ queryKey: trackKeys.all });
      void queries.invalidateQueries({ queryKey: jobKeys.job(jobId) });
      void queries.invalidateQueries({ queryKey: batchKeys.jobAssets(batchId, jobId) });
      void queries.invalidateQueries({ queryKey: batchKeys.batch(batchId) });
    },
  });
}

/** After a cancel is asked, read the run again at once rather than at the next poll. */
export function useCancelledRun(jobId: string): (runId: string) => void {
  const queries = useQueryClient();
  return useCallback((runId: string) => void queries.invalidateQueries({ queryKey: propagationKeys.run(jobId, runId) }), [queries, jobId]);
}

export interface RefreshSequenceInput {
  /** The origin's own connection: a refresh runs its model on the frames again. */
  readonly connectionId: ClearedConnectionId;
  readonly origin: PropagationOrigin;
  readonly proposals: readonly PropagationProposal[];
  readonly seeds: readonly { readonly occurrenceId: string; readonly annotationId: string }[];
}

/** Recompute a run after a keyframe correction, where it changed. The answer is the queued job; nothing is written. */
export function useRefreshSequence(jobId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: RefreshSequenceInput): Promise<BackgroundJob> =>
      unwrap(
        await client.POST("/jobs/{job_id}/sequence-proposals/refresh", {
          params: { path: { job_id: jobId } },
          body: {
            origin: input.origin,
            proposals: [...input.proposals],
            seeds: input.seeds.map((one) => ({ occurrence_id: one.occurrenceId, annotation_id: one.annotationId })),
          },
        }),
        checkRefreshSequenceProposals,
      ),
    onSettled: () => void queries.invalidateQueries({ queryKey: propagationKeys.jobs }),
  });
}

/**
 * The workspace's sequence runs, read once when asked for and polled only while
 * one of `watched` — the runs this page started for the sequence — is queued or
 * running; another person's or another sequence's run never keeps it polling.
 * The list has no paging, so each answer is cut to the sequence runs and their
 * results, which carry every proposal, are not kept.
 */
export function useSequenceJobs(enabled: boolean, watched: ReadonlySet<string>): UseQueryResult<readonly SequenceJobRecord[], Error> {
  const client = useApiClient();
  return usePollingQuery({
    queryKey: propagationKeys.jobs,
    enabled,
    isSettled: (records) => !watchedActive(records, watched),
    queryFn: async () => sequenceJobRecords(unwrap(await client.GET("/background-jobs", {}), checkListBackgroundJobs).items),
  });
}

/** Read the sequence's jobs again at once, after a launch, a cancel or a settle. */
export function useSequenceJobsReread(): () => void {
  const queries = useQueryClient();
  return useCallback(() => void queries.invalidateQueries({ queryKey: propagationKeys.jobs }), [queries]);
}

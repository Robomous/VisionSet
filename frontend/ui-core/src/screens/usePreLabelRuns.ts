/**
 * Refreshes a project once for every auto-label run that settles.
 *
 * Lives in the Overview, above the dialogs that launch runs, so a run somebody
 * closed the dialog on still refreshes the page when it lands (`useIngestRun`'s
 * reasoning). Each run is watched by its own background job and not through
 * `BatchOut.pre_label_run`, which is only the newest run across a batch's jobs:
 * a sibling settling behind it would go unseen.
 *
 * A run is watched when it was launched here, or when a listing shows it live.
 * Runs that had already settled when the page loaded are therefore never
 * watched, and one that settled before any listing showed it still is.
 */

import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { isLiveJobState, useSettledBackgroundJobs, type Batch, type BatchJobsRead, type PreLabelRun } from "./queries";

function liveRunIds(batches: readonly Batch[], jobsOf: ReadonlyMap<string, BatchJobsRead>): readonly string[] {
  const runs: (PreLabelRun | null)[] = batches.map((batch) => batch.pre_label_run);
  for (const read of jobsOf.values()) {
    if (read.status === "ready") runs.push(...read.jobs.map((job) => job.pre_label_run));
  }
  return runs.flatMap((run) => (run != null && isLiveJobState(run.state) ? [run.job_id] : []));
}

/** Answers the callback a launch hands its run ids to. */
export function usePreLabelRuns(
  projectId: string,
  batches: readonly Batch[] | undefined,
  jobsOf: ReadonlyMap<string, BatchJobsRead>,
): (runIds: readonly string[]) => void {
  const queries = useQueryClient();
  // Run id to its project: the Overview is re-rendered, not remounted, when the project changes.
  const [watched, setWatched] = useState<ReadonlyMap<string, string>>(() => new Map());
  const watch = useCallback(
    (runIds: readonly string[]) =>
      setWatched((previous) => {
        const unseen = runIds.filter((id) => !previous.has(id));
        return unseen.length === 0 ? previous : new Map([...previous, ...unseen.map((id) => [id, projectId] as const)]);
      }),
    [projectId],
  );

  const live = liveRunIds(batches ?? [], jobsOf).join(",");
  useEffect(() => {
    if (live !== "") watch(live.split(","));
  }, [live, watch]);

  const settled = useSettledBackgroundJobs(useMemo(() => [...watched.keys()], [watched]));
  // A listing read before the run ended may still call it live, so a refreshed run stays remembered.
  const refreshed = useRef<Set<string>>(new Set());
  useEffect(() => {
    const landed = settled.filter((id) => !refreshed.current.has(id));
    if (landed.length === 0) return;
    for (const id of landed) refreshed.current.add(id);
    for (const project of new Set(landed.map((id) => watched.get(id)))) {
      void queries.invalidateQueries({ queryKey: ["projects", project] });
    }
    void queries.invalidateQueries({ queryKey: ["batches"] });
    void queries.invalidateQueries({ queryKey: ["jobs"] });
  }, [settled, watched, queries]);

  return watch;
}

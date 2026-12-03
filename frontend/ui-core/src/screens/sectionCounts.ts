/**
 * What each of a project's sections holds: the project's images, its active
 * classes, and the images in its dataset — the quiet number beside a section's
 * name wherever the sections are listed (the project bar's tabs for a host that
 * draws them; the standalone app's rail otherwise).
 *
 * It is handed over whole once each count has answered (or failed, which leaves
 * that one out), so a list of sections settles once instead of once per query;
 * until then `PROJECT_COUNTED_SECTIONS` says which entries hold a count's place.
 * All three queries are ones the Overview already runs, under the same keys.
 */

import { asApiError } from "../data/errors";
import type { ProjectSection } from "../patterns/projectSections";
import { useActiveSchema, useDatasetStats, useProjectDataset, useProjectStats } from "./queries";

/** The sections that carry a count; the Overview is the page, not a collection. */
export const PROJECT_COUNTED_SECTIONS: readonly ProjectSection[] = ["images", "schema", "dataset"];

export function useProjectSectionCounts(projectId: string): Partial<Record<ProjectSection, number>> | undefined {
  const stats = useProjectStats(projectId);
  const schema = useActiveSchema(projectId);
  const dataset = useProjectDataset(projectId);
  const trunk = useDatasetStats(dataset.data?.id);
  const settled = (query: { isPending: boolean }): boolean => !query.isPending;
  const datasetSettled = dataset.isError || settled(trunk);
  if (!settled(stats) || !settled(schema) || !datasetSettled) return undefined;
  return {
    ...(stats.data === undefined ? {} : { images: stats.data.asset_count }),
    // A project with no schema yet has no classes; any other failure says nothing.
    ...(schema.data !== undefined
      ? { schema: schema.data.classes.length }
      : asApiError(schema.error).code === "SCHEMA_NOT_FOUND"
        ? { schema: 0 }
        : {}),
    ...(trunk.data === undefined ? {} : { dataset: trunk.data.asset_count }),
  };
}

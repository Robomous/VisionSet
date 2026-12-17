/**
 * What the New-model list's search and Task dropdown leave on screen.
 *
 * Presentation only: both filters narrow the headings `groupsOf` already built
 * and never decide which model is chosen, which is why nothing here reads or
 * returns a selection.
 */

import { offersOf, tasksAcross, type OfferedEntry } from "../data/modelOffers";
import type { CatalogGroup } from "./inferenceCatalog";
import { taskLabel } from "./modelCopy";

/** A list searches only past this many models (DESIGN.md: a value list searches only past six). */
export const SEARCH_PAST = 6;

export interface ModelFilters {
  readonly query: string;
  /** The task chosen, or `null` for All tasks. */
  readonly task: string | null;
}

export const NO_MODEL_FILTERS: ModelFilters = { query: "", task: null };

export function isNarrowing(filters: ModelFilters): boolean {
  return filters.query.trim() !== "" || filters.task !== null;
}

function withEntries<T extends OfferedEntry>(
  groups: readonly CatalogGroup<T>[],
  keep: (group: CatalogGroup<T>, entry: T) => boolean,
): readonly CatalogGroup<T>[] {
  return groups
    .map((group) => ({ ...group, entries: group.entries.filter((entry) => keep(group, entry)) }))
    .filter((group) => group.entries.length > 0);
}

/** The entries whose model id holds the trimmed query, ignoring case; headings left empty are dropped. */
export function searchModels<T extends OfferedEntry>(
  groups: readonly CatalogGroup<T>[],
  query: string,
): readonly CatalogGroup<T>[] {
  const wanted = query.trim().toLowerCase();
  if (wanted === "") return groups;
  return withEntries(groups, (_, entry) => entry.model_id.toLowerCase().includes(wanted));
}

/**
 * The headings for one task, each keeping only the entries that declare it.
 *
 * An entry that declares no offers has no task, so it is under All only, even
 * where its legacy capability's heading names one.
 */
export function narrowToTask<T extends OfferedEntry>(
  groups: readonly CatalogGroup<T>[],
  task: string | null,
): readonly CatalogGroup<T>[] {
  if (task === null) return groups;
  return withEntries(
    groups,
    (group, entry) => group.task === task && offersOf(entry).some((offer) => offer.task === task),
  );
}

export function filterModels<T extends OfferedEntry>(
  groups: readonly CatalogGroup<T>[],
  filters: ModelFilters,
): readonly CatalogGroup<T>[] {
  return narrowToTask(searchModels(groups, filters.query), filters.task);
}

/** Each model once, however many headings list it. */
export function modelsIn<T extends OfferedEntry>(groups: readonly CatalogGroup<T>[]): readonly T[] {
  return [...new Set(groups.flatMap((group) => group.entries))];
}

export interface TaskChoice {
  readonly value: string;
  readonly label: string;
}

/** The tasks the offers declare, in the order first named; a task this build has no name for reads as itself. */
export function taskChoices(entries: readonly OfferedEntry[]): readonly TaskChoice[] {
  return tasksAcross(entries).map((task) => ({ value: task, label: taskLabel(task) }));
}

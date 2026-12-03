import type { Offer } from "../data/modelOffers";

const TASK_OF: Record<string, string> = { bbox: "detect", polygon: "segment", mask: "segment" };

/** The offers a legacy stub's capabilities and shapes mean, partitioned by task as the server's adapter does. */
export function offersFrom(capabilities: readonly string[], produces: readonly string[]): Offer[] {
  return capabilities.flatMap((prompt) => {
    const byTask = new Map<string, string[]>();
    for (const shape of produces) {
      const task = TASK_OF[shape];
      if (task !== undefined) byTask.set(task, [...(byTask.get(task) ?? []), shape]);
    }
    return [...byTask].map(([task, shapes]) => ({ task, prompt, produces: shapes, modality: "image" }) as Offer);
  });
}

/** A connection stub with the offers its capabilities and shapes mean, unless it declares its own. */
export function withOffers<T extends { capabilities: readonly string[]; produces: readonly string[]; offers?: unknown }>(row: T): T {
  return row.offers === undefined ? { ...row, offers: offersFrom(row.capabilities, row.produces) } : row;
}

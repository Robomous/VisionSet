import type { Offer } from "../data/modelOffers";

const TASK_OF: Record<string, string> = { bbox: "detect", polygon: "segment", mask: "segment" };

/** The offers a legacy stub's capabilities and shapes mean, partitioned by task as the server's adapter does; a stub that writes no shape still answers its prompt. */
export function offersFrom(capabilities: readonly string[], produces: readonly string[]): Offer[] {
  return capabilities.flatMap((prompt) => {
    if (produces.length === 0) return [{ task: "detect", prompt, produces: [], modality: "image" } as Offer];
    const byTask = new Map<string, string[]>();
    for (const shape of produces) {
      const task = TASK_OF[shape];
      if (task !== undefined) byTask.set(task, [...(byTask.get(task) ?? []), shape]);
    }
    return [...byTask].map(([task, shapes]) => ({ task, prompt, produces: shapes, modality: "image" }) as Offer);
  });
}

/**
 * A connection stub with the offers the server would send: the server reads a model's
 * family, and so its offers, only once the connection is ready, so a row that is not
 * set up declares none.
 */
export function withOffers<T extends { capabilities: readonly string[]; produces: readonly string[]; setup_state?: string; offers?: unknown }>(row: T): T {
  if (row.offers !== undefined) return row;
  const ready = row.setup_state === undefined || row.setup_state === "ready";
  return { ...row, offers: ready ? offersFrom(row.capabilities, row.produces) : [] };
}

/** What a SigLIP 2 connection declares: whole-image tags from the schema's class names, and nothing else. */
export const CLASSIFY_OFFERS: Offer[] = [
  { task: "classify", prompt: "text_detect", produces: ["classification_tag"], modality: "image" } as Offer,
];

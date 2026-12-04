import { formatCount } from "../../lib/format";
import type { DatasetChange } from "../queries";

function shortId(id: string): string {
  return id.slice(0, 8);
}

/** One entry of the log in words: what it was, how much, and the surface that wrote it. */
export interface ChangeWords {
  /** The batch promoted, or how many assets came out. */
  readonly title: string;
  /** Quieter: the assets it moved, or which. Empty when there is nothing to add. */
  readonly detail: string;
  readonly actor: string | null;
}

/**
 * What one entry did and to what. `removed` is the assets of the removals
 * folded into this entry (one, for a removal on its own). `operation` is open,
 * so an unknown one is shown as written.
 */
export function describeChange(change: DatasetChange, batchName: (id: string) => string | undefined, removed: readonly string[] = []): ChangeWords {
  const [first, ...rest] = change.subject_ids;
  if (change.operation === "promote" && first !== undefined) {
    const assets = rest.length;
    return { title: batchName(first) ?? `Batch ${shortId(first)}`, detail: `+${formatCount(assets)} ${assets === 1 ? "asset" : "assets"}`, actor: change.actor };
  }
  if (change.operation === "remove_asset" && first !== undefined) {
    const ids = removed.length > 0 ? removed : [first];
    return { title: `${formatCount(ids.length)} ${ids.length === 1 ? "asset" : "assets"} removed`, detail: ids.map(shortId).join(", "), actor: change.actor };
  }
  return { title: change.operation, detail: change.subject_ids.map(shortId).join(", "), actor: change.actor };
}

import { formatCount } from "../../lib/format";
import type { DatasetChange } from "../queries";

function shortId(id: string): string {
  return id.slice(0, 8);
}

/** What one entry did and to what, in a line. `operation` is open, so an unknown one is shown as written. */
export function describeChange(change: DatasetChange, batchName: (id: string) => string | undefined): { readonly verb: string; readonly subject: string } {
  const [first, ...rest] = change.subject_ids;
  if (change.operation === "promote" && first !== undefined) {
    const assets = rest.length;
    return {
      verb: "Promoted",
      subject: `${batchName(first) ?? `batch ${shortId(first)}`} · ${formatCount(assets)} ${assets === 1 ? "asset" : "assets"}`,
    };
  }
  if (change.operation === "remove_asset" && first !== undefined) {
    return { verb: "Removed", subject: `asset ${shortId(first)}` };
  }
  return { verb: change.operation, subject: change.subject_ids.map(shortId).join(", ") };
}

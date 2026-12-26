/** What the Publish dialog's split keeps in one fold, and what to say about the choice. */

import { formatCount } from "../../lib/format";
import type { DatasetStats, SplitRecipe } from "../queries";

export type KeepTogether = "nothing" | "sequence" | "group_label";

export interface Keeping {
  readonly together: KeepTogether;
  /** As typed, and kept when another choice is made; sent only with `sequence`. */
  readonly blockSize: string;
}

export const KEEP_NOTHING: Keeping = { together: "nothing", blockSize: "" };

/** Whether the choice makes a recipe: a sequence split needs a whole number of frames per block. */
export function keepingIsComplete({ together, blockSize }: Keeping): boolean {
  if (together !== "sequence") return true;
  const size = Number(blockSize);
  return Number.isSafeInteger(size) && size >= 1;
}

export function groupingOf({ together, blockSize }: Keeping): Pick<SplitRecipe, "group_by" | "block_size"> {
  if (together === "nothing") return {};
  if (together === "sequence") return { group_by: "sequence", block_size: Number(blockSize) };
  return { group_by: "group_label" };
}

export interface KeepingWarning {
  readonly title: string;
  readonly why: string;
}

/** What the dataset's own counts say this choice risks; null too while they are unknown. */
export function keepingWarning(together: KeepTogether, stats: DatasetStats | undefined): KeepingWarning | null {
  if (stats === undefined || stats.sequenced_asset_count === 0) return null;
  const frames = `${formatCount(stats.sequenced_asset_count)} frames come from videos or imported sequences`;
  if (together === "nothing") {
    return {
      title: "Neighbouring frames can land in different folds",
      why: `${frames}. A random split can put near-identical neighbours in different folds. Choose Sequence to keep them together.`,
    };
  }
  if (together === "group_label" && stats.group_labelled_asset_count === 0) {
    return {
      title: "No image has a group label",
      why: `Every image would be placed on its own, as with Nothing, and ${frames}. Choose Sequence to keep neighbours together.`,
    };
  }
  return null;
}

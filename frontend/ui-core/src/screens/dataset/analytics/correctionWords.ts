/** What the *Correct selection* action and its dialog say. */

import { formatCount } from "../../../lib/format";
import type { CorrectionLeftOut, CorrectionPlan, CreatedCorrections } from "../../selectionCorrectionQueries";
import { defaultCorrectionName } from "../../batchWords";
import { spelled } from "./analyticsWords";

/** The longest part of a bar's label a suggested name keeps, well under the server's limit. */
const SUGGESTED_LABEL = 80;

export function suggestedName(label: string): string {
  return defaultCorrectionName([...label].slice(0, SUGGESTED_LABEL).join("").trim(), 0);
}

export function assetsWords(count: number): string {
  return `${formatCount(count)} ${count === 1 ? "asset" : "assets"}`;
}

const batchesWords = (count: number): string => `${formatCount(count)} correction ${count === 1 ? "batch" : "batches"}`;

export function leftOutWords({ reason, asset_count }: CorrectionLeftOut): string {
  const one = asset_count === 1;
  const known: Readonly<Record<string, string>> = {
    not_in_dataset: `no longer in the dataset.`,
    no_original_batch: `no batch on record that added ${one ? "it" : "them"} to the dataset.`,
    in_open_batch: `already in an open batch. Correct ${one ? "it" : "them"} there.`,
  };
  return `${assetsWords(asset_count)}: ${known[reason] ?? `${spelled(reason).toLowerCase()}.`}`;
}

export function planWords(plan: CorrectionPlan): string {
  if (!plan.can_create) return plan.asset_count === 0 ? "This selection holds no assets." : "Nothing in this selection can be corrected.";
  const covered = plan.batches.reduce((sum, one) => sum + one.asset_count, 0);
  const of = covered === plan.asset_count ? assetsWords(covered) : `${formatCount(covered)} of ${assetsWords(plan.asset_count)}`;
  return `Creates ${batchesWords(plan.batches.length)} from ${of}.`;
}

export function createdWords({ batches, left_out }: CreatedCorrections): string {
  const sum = (counts: readonly { readonly asset_count: number }[]): number => counts.reduce((total, one) => total + one.asset_count, 0);
  const left = sum(left_out);
  return `Created ${batchesWords(batches.length)} from ${assetsWords(sum(batches))}.${left === 0 ? "" : ` ${assetsWords(left)} left out.`}`;
}

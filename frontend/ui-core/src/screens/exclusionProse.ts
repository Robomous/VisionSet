import type { KnownMembers } from "../generated/api";
import type { PreLabelExclusion } from "./queries";

/**
 * How each reason a class is left out reads.
 *
 * A `Record` over the vocabulary's *known* members, on `inferenceCatalog.ts`'s
 * rule: a reason added to the kernel fails this build until its wording exists,
 * rather than rendering an empty pair of parentheses.
 */
const EXCLUSION_PROSE: Record<KnownMembers["PreLabelExclusionReason"], string> = {
  no_producible_geometry: "no shape this model produces",
  required_attribute: "requires an attribute a prediction cannot supply",
  name_collision: "reads as the same word as another class",
  incompatible_skeleton: "names other joints than the pose model",
  not_a_text_class: "designates no transcription",
};

/**
 * "vehicle (requires an attribute a prediction cannot supply)" — every reason
 * this build can word.
 *
 * The vocabulary is open, so a newer server may name a reason this build has
 * never compiled against. That one is dropped rather than printed raw, and a
 * class whose every reason is unknown is still named: *which* class is missing
 * from the prompt is the part that cannot be silently lost.
 */
export function excludedProse(excluded: PreLabelExclusion): string {
  const said = excluded.reasons
    .map((one) =>
      one === "name_collision" && excluded.conflicts_with.length > 0
        ? `reads as the same word as ${excluded.conflicts_with.join(", ")}`
        : EXCLUSION_PROSE[one as KnownMembers["PreLabelExclusionReason"]],
    )
    .filter((one) => one !== undefined);
  return said.length === 0 ? excluded.name : `${excluded.name} (${said.join(", ")})`;
}

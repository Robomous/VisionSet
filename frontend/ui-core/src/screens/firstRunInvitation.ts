/**
 * Which invitation a new project's state asks for. Pure, and kept apart from the Overview's components
 * so that file exports components only.
 */

import type { ProjectReadiness } from "./queries";

/**
 * Which invitation this project's state asks for, or `null` once it asks for
 * none.
 *
 * Three names for three states rather than a pair of booleans read at every
 * call site. `schema-first` and `ingest` are the same three steps at two
 * moments: "you have nothing yet — start with the classes" and "your classes
 * are in, bring the images" are sentences for different readers, and only the
 * first can honestly offer the other order.
 */
export type FirstRunInvitation = "schema-first" | "ingest" | "classes-after-ingest";

/**
 * The state-driven Overview's one rule.
 *
 * Exactly one invitation renders, and none at all once the project has both
 * halves — `DESIGN.md` principle 8 applied at minute zero rather than only once
 * a project has data. Over an empty project the invitation is drawn as the way
 * in, three steps (`firstRun/FirstRunSteps.tsx`) — the steps *are* the
 * invitation, each step's way on a link under its sentence, the step it is on
 * first. An onboarding strip
 * *beside* it would say *labels* while the header and the invitation both said
 * *ingest*: two hierarchies are none.
 *
 * **It guides and never gates.** Schema and Ingest stay independently reachable
 * throughout — both orders are legitimate — which is why the images step in
 * state 1 says so and carries its own link to Add images. The schema leads,
 * then the images, then labelling: the classes are what every image is labelled
 * with and what a batch is approved against, so naming them first is the order
 * the work itself takes.
 *
 * A pure function on `imbalanceNote`'s precedent: the state table is the thing
 * worth pinning, and pinning it should not need a DOM.
 */
export function firstRunInvitation({
  hasSchema,
  hasAssets,
}: ProjectReadiness): FirstRunInvitation | null {
  if (hasSchema) return hasAssets ? null : "ingest";
  return hasAssets ? "classes-after-ingest" : "schema-first";
}

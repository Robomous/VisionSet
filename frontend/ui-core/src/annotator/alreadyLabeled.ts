/**
 * How a proposal that restates a label already on the frame is worded, in the
 * Proposals section and in Suggest alike. Which ones do is the server's
 * `already_labeled`; nothing here compares shapes.
 */

import { chosenCount, isDetection, type SuggestionState } from "@visionset/annotator";

export const ALREADY_LABELED = "Already labeled";

const EVERY_ONE_LABELED = "Every proposal shown matches a label already on this frame. Select one to add it anyway.";
const POINTED_LABELED = "This shape matches a label already on this frame. Accepting it adds a second one.";

/** `count` restate a label and `rest` do not; `leftOut` ends the sentence. */
export function alreadyLabeledProse(count: number, rest: number, leftOut: string): string {
  if (rest === 0) return EVERY_ONE_LABELED;
  return count === 1
    ? `1 proposal matches a label already on this frame and is ${leftOut}.`
    : `${count} proposals match labels already on this frame and are ${leftOut}.`;
}

export function alreadyLabeledCount(session: SuggestionState): number {
  return session.suggestions.filter((one) => one.alreadyLabeled === true).length;
}

/** The sentence for a suggest session, or `null` when none of its candidates restates a label. */
export function sessionLabeledProse(session: SuggestionState): string | null {
  const count = alreadyLabeledCount(session);
  if (count > 0 && !isDetection(session)) return POINTED_LABELED;
  return count === 0 ? null : alreadyLabeledProse(count, session.suggestions.length - count, "left out unless selected");
}

/** Why Accept has nothing to write, or `undefined` when it has something. */
export function nothingChosenReason(session: SuggestionState): string | undefined {
  if (chosenCount(session) > 0) return undefined;
  const count = alreadyLabeledCount(session);
  return count > 0 && count === session.suggestions.length
    ? EVERY_ONE_LABELED
    : "Nothing chosen to accept";
}

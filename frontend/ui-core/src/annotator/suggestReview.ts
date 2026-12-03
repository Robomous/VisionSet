/**
 * When the canvas carries a proposal's decisions (`CanvasSuggestionBars`), read
 * off the session — shared with the suggest bar, which steps its own Clear aside
 * exactly when these are up.
 */

import type { SuggestionState } from "@visionset/annotator";

/** Whether a proposal is on the canvas to decide about — shown, or held while a refine is out. */
export function proposalOnCanvas(session: SuggestionState | null): boolean {
  return (
    session !== null &&
    session.labelClass !== null &&
    (session.status === "shown" || session.status === "asking") &&
    session.suggestions.length > 0
  );
}

/** Whether the queue bar is up: a proposal of several candidates. */
export function queueShown(session: SuggestionState | null): boolean {
  return proposalOnCanvas(session) && session !== null && session.suggestions.length > 1;
}

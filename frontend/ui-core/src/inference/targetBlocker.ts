import type { SuggestBlocker } from "../data/inferenceQueries.js";
import type { ActiveSuggestionTarget, BrowserSuggestionTarget } from "./browserPort.js";

/**
 * `SuggestBlocker` is server-connection vocabulary. A ready browser target is answerable
 * on its own terms, so it must never inherit "no-connections"/"not-ready"/"not-capable"
 * from a server that the active target isn't even asking.
 *
 * `choose-target` is the browser target that cannot be asked at all: one this build does not
 * know, or any while the host says this browser runs nothing. Nothing else is asked in its
 * place until a person picks.
 */
export type TargetBlocker = SuggestBlocker | "choose-target";

export function computeSuggestBlocker(
  target: ActiveSuggestionTarget,
  serverBlocker: SuggestBlocker | null | undefined,
  browserTargets: readonly BrowserSuggestionTarget[] | undefined,
  browserTargetGone = false,
): TargetBlocker | null | undefined {
  if (target.kind === "server") return serverBlocker;
  if (browserTargetGone) return "choose-target";
  if (browserTargets === undefined) return "checking";
  return browserTargets.some((row) => row.id === target.targetId) ? null : "not-ready";
}

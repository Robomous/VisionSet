/**
 * Why a model that is on screen cannot answer the question asked of it.
 *
 * Every reason is a fact the wire already carries and none is a verdict computed
 * here: the offers the server declared, the runtime decision a catalog entry
 * reports, the setup state and the connection's own `allowed_actions`. A model
 * showing one of these is shown disabled with the reason, never hidden — the
 * person who knows they installed it is told what to do about it.
 */

import { isUsable, type Connection, type CuratedEntry } from "../data/inferenceQueries";
import { modelsFor, offersOf, type ModelQuestion, type Offer, type OfferedEntry } from "../data/modelOffers";
import { entryFor } from "./inferenceCatalog";
import { CACHE_LABELS, offerLabel } from "./modelCopy";

type CacheStatus = NonNullable<Connection["weights_cache"]>["status"];

export type Unavailable =
  | { readonly why: "wrong-offer"; readonly serves: readonly Offer[] }
  | { readonly why: "runtime"; readonly message: string }
  | {
      readonly why: "weights";
      readonly status: CacheStatus;
      readonly action: "check_integrity" | "download_weights" | null;
    }
  | { readonly why: "not-set-up"; readonly canDownload: boolean }
  | { readonly why: "admission"; readonly state: string; readonly reason: string | null };

/**
 * The reason a connection cannot answer any of `questions`, or `null` when it can.
 *
 * What a model answers is its own offers, or — for a connection the server has
 * not read yet, which declares none until it is ready — its catalog entry's. A
 * model answering none of the questions is named for what it serves instead:
 * setting it up would change nothing. Otherwise the machine's runtime refusal
 * (local models only), the state of its weights, then a model not set up.
 */
export function unavailableFor(
  connection: Connection,
  questions: readonly ModelQuestion[],
  entries: readonly OfferedEntry[],
): Unavailable | null {
  const entry = entryFor(entries, connection.model_id, connection.model_revision) as OfferedEntry | undefined;
  const own = offersOf(connection);
  const offers = own.length > 0 ? own : offersOf(entry ?? {});
  const answers = questions.some((question) => modelsFor([{ offers }], question).length > 0);
  if (offers.length > 0 && !answers) return { why: "wrong-offer", serves: offers };
  if (!isUsable(connection)) {
    const runtime = connection.connection_type === "local" ? entry?.runtime : undefined;
    if (runtime !== undefined && !runtime.supported && runtime.reason != null) {
      return { why: "runtime", message: runtime.reason };
    }
    const status = connection.weights_cache?.status;
    if (connection.setup_state === "ready" && status !== undefined && status !== "available") {
      const actions = connection.allowed_actions;
      const wantsCheck = status === "damaged" || status === "unverified";
      const action = wantsCheck && actions.includes("check_integrity")
        ? "check_integrity"
        : !wantsCheck && actions.includes("download_weights")
          ? "download_weights"
          : null;
      return { why: "weights", status, action };
    }
    return { why: "not-set-up", canDownload: connection.allowed_actions.includes("download_weights") };
  }
  return answers ? null : { why: "wrong-offer", serves: offers };
}

/**
 * Why a catalog entry is not to be chosen: the project denied it. Its own verdict,
 * beside the runtime decision and never folded into whether the model answers
 * anything. An entry that is merely pending or unreviewed stays choosable and is
 * flagged instead; a connection that already exists is never touched by this.
 */
export function entryUnavailable(entry: Pick<CuratedEntry, "admission">): Unavailable | null {
  return entry.admission.state === "denied"
    ? { why: "admission", state: entry.admission.state, reason: entry.admission.reason }
    : null;
}

/** The reason as a sentence a person can act on. */
export function unavailableProse(reason: Unavailable): string {
  switch (reason.why) {
    case "wrong-offer":
      return reason.serves.length === 0
        ? "It has not declared what it can be asked."
        : `Not for this. It answers: ${reason.serves.map(offerLabel).join(", ")}.`;
    case "runtime":
      return reason.message;
    case "weights":
      return `${CACHE_LABELS[reason.status]}.${
        reason.action === "check_integrity"
          ? " Check them from Models, which can repair them."
          : reason.action === "download_weights"
            ? " Download them again from Models."
            : ""
      }`;
    case "admission":
      return reason.reason ?? "Not admitted to be offered.";
    case "not-set-up":
      return reason.canDownload
        ? "Not set up yet. Download its weights from Models."
        : "Not set up yet. Finish setting it up in Models.";
  }
}

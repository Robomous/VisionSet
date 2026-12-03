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
import { modelsFor, offersOf, type ModelQuestion, type Offer } from "../data/modelOffers";
import { entryFor } from "./inferenceCatalog";
import { offerLabel } from "./modelCopy";

export type Unavailable =
  | { readonly why: "wrong-offer"; readonly serves: readonly Offer[] }
  | { readonly why: "runtime"; readonly message: string }
  | { readonly why: "not-set-up"; readonly canDownload: boolean };

/**
 * The reason a connection cannot answer any of `questions`, or `null` when it can.
 *
 * A model whose offers answer none of them is named for what it serves instead —
 * setting it up would change nothing. Otherwise the machine's runtime refusal
 * where the catalog reports one, then a model that is not set up.
 */
export function unavailableFor(
  connection: Connection,
  questions: readonly ModelQuestion[],
  entries: readonly CuratedEntry[],
): Unavailable | null {
  const offers = offersOf(connection);
  const answers = questions.some((question) => modelsFor([connection], question).length > 0);
  if (offers.length > 0 && !answers) return { why: "wrong-offer", serves: offers };
  if (!isUsable(connection)) {
    const runtime = entryFor(entries, connection.model_id, connection.model_revision)?.runtime;
    if (runtime !== undefined && !runtime.supported && runtime.reason != null) {
      return { why: "runtime", message: runtime.reason };
    }
    return { why: "not-set-up", canDownload: connection.allowed_actions.includes("download_weights") };
  }
  return answers ? null : { why: "wrong-offer", serves: offers };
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
    case "not-set-up":
      return reason.canDownload
        ? "Not set up yet. Download its weights from Models."
        : "Not set up yet. Finish setting it up in Models.";
  }
}

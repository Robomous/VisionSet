/** What an accepted suggestion says about the model run it came from. */

import type { GeometryType, SuggestedBy, SuggestedInBrowser } from "@visionset/annotator";

import { SUGGEST_CAPABILITY, type Connection } from "../data/inferenceQueries";
import { offersOf, type Offering } from "../data/modelOffers";

/** The server's reserved `runtime` for a label whose model ran in a browser. */
export const BROWSER_RUNTIME = "browser";

export type AskedConnection = Pick<Connection, "id" | "model_id" | "model_revision">;

/**
 * Who was asked, held from the ask to its answer: the target can be changed while the
 * answer is out, and the label must name the one that made it.
 */
export type Asked =
  | { readonly kind: "server"; readonly connection: AskedConnection }
  | { readonly kind: "browser"; readonly model: Offering };

/**
 * The claim an accepted label sends about the stored connection that answered,
 * made only when the answer names that connection's own model: the server
 * records the connection's model, and refuses a label naming another.
 */
export function connectionClaim(by: AskedConnection, modelRef: string, prompt: string): SuggestedBy | undefined {
  if (modelRef !== `${by.model_id}@${by.model_revision}`) return undefined;
  return { connection_id: by.id, prompt, task: null };
}

/**
 * The claim for a browser answer. The task is the only one the model's offers declare for a
 * point prompt in this shape; a box or a polygon over a mask is that mask's own trace. A
 * reference that names no revision claims nothing, because the server would refuse the label.
 */
export function browserClaim(model: Offering, modelRef: string, shape: GeometryType): SuggestedInBrowser | undefined {
  const at = modelRef.lastIndexOf("@");
  if (at <= 0 || at === modelRef.length - 1) return undefined;
  const tasks = new Set(
    offersOf(model)
      .filter((offer) => offer.prompt === SUGGEST_CAPABILITY && offer.produces.some((one) => one === shape || one === "mask"))
      .map((offer) => offer.task),
  );
  const [task] = tasks;
  return { prompt: SUGGEST_CAPABILITY, task: tasks.size === 1 && task !== undefined ? task : null };
}

export function pointClaim(asked: Asked, modelRef: string, shape: GeometryType): SuggestedBy | SuggestedInBrowser | undefined {
  return asked.kind === "server"
    ? connectionClaim(asked.connection, modelRef, SUGGEST_CAPABILITY)
    : browserClaim(asked.model, modelRef, shape);
}

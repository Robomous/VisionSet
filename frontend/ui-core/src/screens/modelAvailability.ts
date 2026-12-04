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
import { offerLabel } from "./modelCopy";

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
    const refusal = localRuntimeRefusal(connection, entries);
    if (refusal !== null) return { why: "runtime", message: refusal };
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
 * The machine's refusal to run a local connection's model, as the server wrote
 * it, or `null`. The runtime decision is about the model's family on this
 * machine, so a connection pinned at another revision of a curated model reads
 * the curated entry's.
 */
export function localRuntimeRefusal(
  connection: Pick<Connection, "connection_type" | "model_id" | "model_revision">,
  entries: readonly Pick<CuratedEntry, "model_id" | "model_revision" | "runtime">[],
): string | null {
  if (connection.connection_type !== "local") return null;
  const entry =
    entries.find((one) => one.model_id === connection.model_id && one.model_revision === connection.model_revision) ??
    entries.find((one) => one.model_id === connection.model_id);
  const runtime = entry?.runtime;
  return runtime !== undefined && !runtime.supported && runtime.reason != null ? runtime.reason : null;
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

/** An admission verdict as the wire carries it: a state, and the reason the kernel wrote. */
export interface Admission {
  readonly state: string;
  readonly reason: string | null;
}

/**
 * What the project decided about a connection's exact weights: its catalog entry's
 * verdict when it runs a curated model at that revision, otherwise `unreviewed` —
 * what the decision record says a connection the catalog does not offer has.
 * `undefined` while the catalog has not been read: nothing is said rather than a
 * guess. A verdict never makes a connection unavailable; it is stated beside it.
 */
export function connectionAdmission(
  connection: Pick<Connection, "model_id" | "model_revision">,
  entries: readonly Pick<CuratedEntry, "model_id" | "model_revision" | "admission">[] | undefined,
): Admission | undefined {
  if (entries === undefined) return undefined;
  const entry = entries.find((one) => one.model_id === connection.model_id && one.model_revision === connection.model_revision);
  return entry?.admission ?? { state: "unreviewed", reason: NOT_CURATED };
}

const NOT_CURATED = "The catalog does not offer these weights at this revision, so nobody has reviewed them.";

/** The word each verdict wears — the New model list's and the device list's own. */
const ADMISSION_LABELS: Readonly<Record<string, string>> = {
  admitted: "Admitted",
  pending: "Pending review",
  denied: "Not admitted",
  unreviewed: "Unreviewed",
};

export function admissionLabel(state: string): string {
  return ADMISSION_LABELS[state] ?? state;
}

/** A verdict as one sentence: its word, then why — nothing more for an admitted one. */
export function admissionSentence(admission: Admission): string {
  const word = admissionLabel(admission.state);
  return admission.state === "admitted" ? `${word}.` : `${word}. ${admissionProse(admission.state, admission.reason)}`;
}

const EVIDENCE_NAMES: Readonly<Record<string, string>> = {
  implementation_license: "code licence",
  weights_license: "weights licence",
  base_model: "base model",
  training_data: "training data",
  runtime_dependencies: "runtime libraries",
  redistribution: "redistribution terms",
  provenance: "provenance",
  integrity: "integrity checks",
};

/** The two shapes `admission_verdict` in `kernel/domain/admission.py` writes a reason in. */
const KERNEL_REASON = /^(restricted|no permissive evidence for): ([a-z_]+(?:, [a-z_]+)*)$/;

function listed(items: readonly string[]): string {
  return items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items.at(-1)}`;
}

/** An admission verdict's reason in words; a reason in any other shape reads as itself. */
export function admissionProse(state: string, reason: string | null): string {
  const matched = reason === null ? null : KERNEL_REASON.exec(reason);
  if (matched === null) {
    if (reason !== null) return reason;
    return state === "denied" ? "Not admitted to be offered." : "Not reviewed yet.";
  }
  const axes = listed(matched[2]!.split(", ").map((axis) => EVIDENCE_NAMES[axis] ?? axis.replaceAll("_", " ")));
  return matched[1] === "restricted"
    ? `Not offered: restricted by its ${axes}.`
    : `Nothing on record yet permits its ${axes}.`;
}

/** What the shared cache holds of a model's weights, as a sentence with its subject. */
const WEIGHTS_PROSE: Readonly<Record<CacheStatus, string>> = {
  available: "Its weights are in the shared cache.",
  unverified: "Its weights are in the shared cache, not confirmed complete.",
  incomplete: "Its weights are only partly in the shared cache.",
  missing: "Its weights are not in the shared cache.",
  damaged: "Its weights are damaged in the shared cache.",
};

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
      return `${WEIGHTS_PROSE[reason.status]}${
        reason.action === "check_integrity"
          ? " Check them from Models, which can repair them."
          : reason.action === "download_weights"
            ? " Download them again from Models."
            : ""
      }`;
    case "admission":
      return admissionProse(reason.state, reason.reason);
    case "not-set-up":
      return reason.canDownload
        ? "Not set up yet. Download its weights from Models."
        : "Not set up yet. Finish setting it up in Models.";
  }
}

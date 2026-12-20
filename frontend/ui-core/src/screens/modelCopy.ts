/**
 * How a connection's facts read on the Models page — one module, so the row
 * and the filters cannot spell the same word two ways.
 *
 * Four vocabularies, each keyed the way its wire shape allows. Three are closed
 * (`ModelOrigin`, `ConnectionType`, `ConnectionSetupState`) and their tables are
 * total over the generated union: a member added to the kernel fails this build
 * until its copy exists. One is open (`ModelCapability`): `capabilities` is
 * **weights-derived** — the server reads the downloaded model's own config and
 * maps its family to a capability — and the vocabulary is declared open in the
 * contract, so a value a newer server or a driver this build does not ship
 * declares passes the generated response check and must still be shown. That
 * table is keyed by the *known* members, and the lookup passes an unknown value
 * through raw rather than dropping it — nothing the wire declares may be
 * invisible — without ever reading through the object prototype.
 *
 * None of this decides what a row may *do*: that is `allowed_actions`, a
 * different field answering a different question. This module only says how
 * the facts a row states, and a filter offers, are named.
 */

import type {
  Connection,
  ConnectionSetupState,
  ConnectionType,
  ModelOrigin,
  WeightsAvailability,
} from "../data/inferenceQueries";
import { offersOf, type Offer } from "../data/modelOffers";
import type { KnownMembers } from "../generated/api.js";

// --- origin: where the weights come from -------------------------------------------

interface OriginCopy {
  /**
   * The origin's name, in the publisher's own spelling: the logo's accessible
   * name on the row (`OriginLogo`), the panel's Origin fact and the filter's value.
   */
  readonly label: string;
}

/** Every origin, in the order a filter lists them. */
const ORIGIN_COPY: Record<ModelOrigin, OriginCopy> = {
  huggingface: { label: "Hugging Face" },
  custom: { label: "Customized" },
  robomous: { label: "Robomous" },
};

/** The origin as the row names it. */
export function originLabel(origin: ModelOrigin): string {
  return ORIGIN_COPY[origin].label;
}

// --- ability: what the model can be asked for -------------------------------------

interface CapabilityCopy {
  /** The row's label: what the model does, as product prose. */
  readonly prose: string;
  /** The filter's choice: the ability in a word or two. */
  readonly option: string;
}

/** Every capability this build can describe, in the order the filter lists them. */
const CAPABILITY_COPY: Record<KnownMembers["ModelCapability"], CapabilityCopy> = {
  point_suggest: { prose: "Suggests from clicks", option: "Point prompts" },
  text_detect: { prose: "Finds what you name", option: "Text prompts" },
  class_list: { prose: "Finds the classes it knows", option: "Class lists" },
  unprompted: { prose: "Answers without a prompt", option: "No prompt" },
  box_suggest: { prose: "Outlines what is in a box", option: "Box prompts" },
  text_recognize: { prose: "Reads the text in an image", option: "Text recognition" },
  visual_prompt: { prose: "Finds more of what examples show", option: "Example prompts" },
};

function knownCapability(capability: string): CapabilityCopy | undefined {
  return Object.hasOwn(CAPABILITY_COPY, capability)
    ? CAPABILITY_COPY[capability as KnownMembers["ModelCapability"]]
    : undefined;
}

/** How a declared capability reads on the row: this build's prose, or the value itself. */
export function capabilityProse(capability: string): string {
  return knownCapability(capability)?.prose ?? capability;
}

// --- task and offer: what one question the model answers reads as -----------------

/** Every task this build can name, in the order a filter lists them. */
const TASK_LABELS: Record<KnownMembers["Task"], string> = {
  detect: "Detect",
  segment: "Segment",
  classify: "Classify",
  pose: "Pose",
  obb: "Rotated boxes",
  semantic: "Semantic",
  depth: "Depth",
  text_recognize: "Text recognition",
};

/** A task as a person names it; a task a newer server declares reads as itself. */
export function taskLabel(task: string): string {
  return Object.hasOwn(TASK_LABELS, task) ? TASK_LABELS[task as keyof typeof TASK_LABELS] : task;
}

/** How each prompt kind completes "Detect …". */
const PROMPT_PHRASE: Record<KnownMembers["ModelCapability"], string> = {
  point_suggest: "from a click",
  text_detect: "from words",
  class_list: "from its own classes",
  unprompted: "with no prompt",
  box_suggest: "from a box",
  text_recognize: "with no prompt",
  visual_prompt: "from examples",
};

/** What a model was asked with, as a recorded fact rather than an offer. */
const PROMPT_LABELS: Record<KnownMembers["ModelCapability"], string> = {
  point_suggest: "Point prompt",
  text_detect: "Text prompt",
  class_list: "Its own class list",
  unprompted: "No prompt",
  box_suggest: "Box prompt",
  text_recognize: "Text recognition",
  visual_prompt: "Example prompt",
};

/** A prompt kind as a person names it; a kind a newer server records reads as itself. */
export function promptLabel(prompt: string): string {
  return Object.hasOwn(PROMPT_LABELS, prompt) ? PROMPT_LABELS[prompt as keyof typeof PROMPT_LABELS] : prompt;
}

/** One offer as a person reads it: `Detect from words`, `Segment from a click`. */
export function offerLabel(offer: Offer): string {
  const phrase = Object.hasOwn(PROMPT_PHRASE, offer.prompt)
    ? PROMPT_PHRASE[offer.prompt as KnownMembers["ModelCapability"]]
    : offer.prompt;
  return `${taskLabel(offer.task)} ${phrase}`;
}

// --- family: which architecture the catalog says it is ------------------------------

/**
 * The model families the catalog names, as people write them. The catalog's
 * `family` is the checkpoint's own `model_type` — `sam2_video`, `grounding-dino` —
 * an identifier, not a name: SAM 2.1 checkpoints declare `sam2_video`. Open, like
 * the capabilities: a family a newer driver serves reads through
 * {@link familyLabel}'s fallback rather than as its raw id.
 */
const FAMILY_LABELS: Readonly<Record<string, string>> = {
  sam: "SAM",
  sam2: "SAM 2",
  sam2_video: "SAM 2",
  sam3_video: "SAM 3",
  "grounding-dino": "Grounding DINO",
  "mm-grounding-dino": "MM Grounding DINO",
};

/**
 * A catalog family as a name: this build's spelling where it has one, and
 * otherwise the id made readable — separators to spaces, each word capitalised
 * (`depth_anything` → `Depth Anything`).
 */
export function familyLabel(family: string): string {
  if (Object.hasOwn(FAMILY_LABELS, family)) return FAMILY_LABELS[family] ?? family;
  return family
    .split(/[-_\s]+/)
    .filter((word) => word !== "")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

// --- kind and state: where it runs, and whether it is ready ------------------------

/** How each place a model can run reads, on the row's source line and in a filter. */
export const KIND_LABELS: Record<ConnectionType, string> = { local: "Local", http: "HTTP" };

/** The kind as the page names it; a value outside the vocabulary reads as itself. */
export function kindLabel(kind: string): string {
  return Object.hasOwn(KIND_LABELS, kind) ? KIND_LABELS[kind as ConnectionType] : kind;
}

/** How each setup state reads — on the row's status badge and in a filter. */
export const STATE_LABELS: Record<ConnectionSetupState, string> = {
  ready: "Ready",
  not_set_up: "Not set up",
};

/**
 * The word a `ready` connection wears when its weights are no longer usable from
 * the shared cache: set up once, and needing it again.
 */
export const STALE_LABEL = "Needs setup";

/** What the shared Hugging Face cache holds of a connection's pinned snapshot. */
export const CACHE_LABELS: Record<WeightsAvailability, string> = {
  available: "In the shared cache",
  unverified: "In the shared cache, not confirmed complete",
  incomplete: "Partly in the shared cache",
  missing: "Not in the shared cache",
  damaged: "Damaged in the shared cache",
};

/**
 * What the cache holds and what a set-up would still fetch, as the catalog states
 * it. A size the server could not say is left unsaid rather than guessed.
 */
export function cacheStanding(status: WeightsAvailability, bytesNeeded: number | null): string {
  return bytesNeeded === null ? CACHE_LABELS[status] : `${CACHE_LABELS[status]} · ${bytes(bytesNeeded)} to download`;
}

// --- what a filter offers ------------------------------------------------------------

/**
 * How the values this build names read in a filter, per vocabulary, in the order
 * it offers them. The keys are the wire values; a value outside a table is
 * offered by the value itself.
 */
export const OPTION_LABELS = {
  origin: Object.fromEntries(Object.entries(ORIGIN_COPY).map(([k, c]) => [k, c.label])),
  capability: Object.fromEntries(Object.entries(CAPABILITY_COPY).map(([k, c]) => [k, c.option])),
  task: TASK_LABELS as Readonly<Record<string, string>>,
  kind: KIND_LABELS,
  state: STATE_LABELS,
} as const satisfies Record<string, Readonly<Record<string, string>>>;

// --- the row's lines: where it runs, what it does, how big it is ------------------

/**
 * Where the model runs, in one line: `Local · cuda · fp16`, `HTTP · models.example`.
 *
 * Built from whichever of the four facts the connection carries rather than
 * from a layout per kind, so a kind this build has never seen renders the same
 * way — its raw value, then whatever it declares — with nothing rearranged.
 * The host rather than the whole URL, because a column's width is the point and
 * the path is re-readable in the edit form.
 */
export function sourceLine(connection: Connection): string {
  return [
    kindLabel(connection.connection_type),
    connection.device,
    connection.precision,
    hostOf(connection.endpoint_url),
  ]
    .filter((part): part is string => part !== null && part !== undefined && part !== "")
    .join(" · ");
}

/**
 * What the model answers, one label per offer: `Detect from words`, `Segment from a
 * click`. Empty for a row nobody has downloaded: the server declares offers only once
 * a connection is ready.
 */
export function abilityLabels(connection: Connection): readonly string[] {
  return offersOf(connection).map(offerLabel);
}

function hostOf(url: string | null): string | null {
  if (url === null || url === "") return null;
  try {
    return new URL(url).host;
  } catch {
    return url;
  }
}

/**
 * One decimal place, in the reader's own locale. See {@link bytes}.
 *
 * Built once at module scope rather than per call: constructing an
 * `Intl.NumberFormat` is the expensive half of formatting, and this one is called
 * on every row of a list that re-reads itself twice a second while a download
 * runs.
 */
const SCALED = new Intl.NumberFormat(undefined, {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

/**
 * Bytes as somebody reads them.
 *
 * Decimal units, because a download size is what a network moves and what a
 * publisher quotes; binary units would put a different number on screen from the
 * one the model's own page shows.
 *
 * **One helper, and every size on this screen goes through it** — the form's line
 * before a confirm, and both halves of a transfer in flight. `DESIGN.md`'s
 * Numbers rule states the reason: `1.2 GB` and `1,2 GB` on one screen is exactly
 * how a call-site decision goes wrong.
 *
 * Locale-aware for the same rule's sake, and a whole number of bytes stays whole:
 * `512 B` rather than `512.0 B`, because a unit small enough to count exactly is
 * one nobody wants rounded.
 */
export function bytes(count: number): string {
  const units = ["B", "kB", "MB", "GB", "TB"];
  let value = count;
  let unit = 0;
  while (value >= 1000 && unit < units.length - 1) {
    value /= 1000;
    unit += 1;
  }
  return `${unit === 0 ? value.toLocaleString() : SCALED.format(value)} ${units[unit]}`;
}

// --- runs: how a failure and a kind read ---------------------------------------

/**
 * A failure as a sentence, so the remedy after it starts a new one. A job's
 * error is often the worker's raw message — "Connection reset by peer" — with
 * no full stop of its own.
 */
export function sentence(text: string): string {
  return /[.!?…]$/.test(text.trimEnd()) ? text : `${text.trimEnd()}.`;
}

/** Whether the weights live on this machine, rather than behind an endpoint. */
export function isLocal(connection: Connection): boolean {
  return connection.connection_type === "local";
}

/**
 * Which models the suggest bar's list offers, and why the rest are not usable.
 *
 * ## Only what a click or Detect all can actually ask
 *
 * The list is a chooser, not an inventory: a row a person picks has to answer
 * when they click. So a connection is listed only when it is **ready**
 * (`setup_state`) and one of its **offers** answers the question the tool asks —
 * a point prompt for a click, a text prompt for Detect all, in a shape the held
 * class holds. The offers are the server's, matched whole (`modelsFor`): a model
 * serving boxes for words and masks for a point is not offered a point prompt
 * for boxes. Nothing here works any of that out from a model id, which is
 * `ui-capabilities`' rule.
 *
 * Everything else is **shown disabled with its reason** — not set up, refused by
 * this machine's runtime, or answering something else — so a person hunting for
 * a model they know they installed is told what to do about it.
 */

import type { SuggestibleGeometryType } from "@visionset/annotator";

import {
  DETECT_CAPABILITY,
  SUGGEST_CAPABILITY,
  isUsable,
  type Connection,
  } from "../data/inferenceQueries";
import { modelsFor, type ModelQuestion, type OfferedEntry } from "../data/modelOffers";
import { DEVICE_LABEL } from "../screens/inferenceCatalog";
import { unavailableFor, type Unavailable } from "../screens/modelAvailability";
import { bytes, kindLabel } from "../screens/modelCopy";

/** A model the list shows disabled, and the reason it cannot answer. */
export interface UnavailableModel {
  readonly connection: Connection;
  readonly reason: Unavailable;
}

/** The bar's list: what a click can ask, what Detect all can ask, and the rest with reasons. */
export interface SuggestModels {
  /** Ready, answers a click, draws a shape the class holds — in the list's own order. */
  readonly outline: readonly Connection[];
  /** Ready, answers a class name, draws a shape the class holds. */
  readonly detect: readonly Connection[];
  readonly unavailable: readonly UnavailableModel[];
}

const NO_CATALOG: readonly OfferedEntry[] = [];

/**
 * How suitable a ready model is to answer by default, from what the wire already
 * says: verified weights on disk outrank a connection with no weights to check,
 * and a named origin outranks `custom`, which is where test doubles and
 * hand-pointed endpoints land. Only the *default* — an explicit pick wins.
 */
function suitability(connection: Connection): number {
  const cache = connection.weights_cache ?? null;
  const weights = cache !== null && cache.status === "available" && cache.files_damaged === 0 ? 2 : 0;
  return weights + (connection.origin === "custom" ? 0 : 1);
}

/** The list in default order: most suitable first, creation order among equals. */
export function bySuitability(models: readonly Connection[]): Connection[] {
  return models
    .map((model, index) => ({ model, index }))
    .sort((a, b) => suitability(b.model) - suitability(a.model) || a.index - b.index)
    .map(({ model }) => model);
}

/** The questions the editor asks of a model for a class that holds `kinds`. */
export function suggestQuestions(kinds: readonly SuggestibleGeometryType[]): {
  readonly outline: ModelQuestion;
  readonly detect: ModelQuestion;
} {
  const geometries = kinds.length === 0 ? {} : { geometries: kinds };
  return {
    outline: { prompt: SUGGEST_CAPABILITY, ...geometries },
    detect: { prompt: DETECT_CAPABILITY, ...geometries },
  };
}

/**
 * The listing for a class that holds `kinds`.
 *
 * `kinds` empty means the class is not known yet (or the tool is parked): then
 * nothing is filtered on shape, because narrowing to nothing would empty a list
 * that is about to be right.
 */
export function suggestModels(
  connections: readonly Connection[] | undefined,
  kinds: readonly SuggestibleGeometryType[],
  catalog: readonly OfferedEntry[] = NO_CATALOG,
): SuggestModels {
  if (connections === undefined) return { outline: [], detect: [], unavailable: [] };
  const questions = suggestQuestions(kinds);
  const ready = connections.filter(isUsable);
  const outline = bySuitability(modelsFor(ready, questions.outline));
  const detect = bySuitability(modelsFor(ready, questions.detect));
  const offered = new Set<Connection>([...outline, ...detect]);
  const unavailable: UnavailableModel[] = [];
  for (const connection of connections) {
    if (offered.has(connection)) continue;
    const reason = unavailableFor(connection, [questions.outline, questions.detect], catalog);
    if (reason !== null) unavailable.push({ connection, reason });
  }
  return { outline, detect, unavailable };
}

/** A device as people say it: `Apple GPU`, `CPU`; a device outside the list reads as itself. */
export function deviceLabel(device: string | null): string | null {
  if (device === null || device === "") return null;
  return Object.hasOwn(DEVICE_LABEL, device) ? DEVICE_LABEL[device as keyof typeof DEVICE_LABEL] : device;
}

/** The option's one differentiating fact: the device it runs on, or how it is reached. */
export function whereItRuns(connection: Connection): string {
  if (connection.connection_type === "local") return deviceLabel(connection.device) ?? kindLabel("local");
  return kindLabel(connection.connection_type);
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
 * Where and how it runs, in a line: `fp32 · Apple GPU · 647.1 MB`, `HTTP ·
 * models.example.com`. The size only where the wire knows it — the last
 * download's total — and never guessed.
 */
export function runsLine(connection: Connection): string {
  if (connection.connection_type !== "local") {
    return [kindLabel(connection.connection_type), hostOf(connection.endpoint_url)].filter(Boolean).join(" · ");
  }
  const size = connection.download?.bytes_total;
  return [connection.precision, deviceLabel(connection.device), size == null ? null : bytes(size)]
    .filter((part): part is string => part !== null && part !== undefined && part !== "")
    .join(" · ");
}

/** A 40-character commit reads as its first seven; a tag or a branch as itself. */
export function shortRevision(revision: string): string {
  return /^[0-9a-f]{40}$/.test(revision) ? revision.slice(0, 7) : revision;
}

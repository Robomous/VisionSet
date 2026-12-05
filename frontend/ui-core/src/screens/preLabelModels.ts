/**
 * The models a pre-label run can be launched with, and the ones shown beside
 * them disabled with why.
 *
 * A run turns the pinned schema into whichever prompt the model's offer takes: its
 * words, its own class list, or none. The question is any of those three, in a shape
 * the schema's classes hold; a model that is only asked by a click never answers it.
 * The offers answer; this only reads them. A model the server says does not answer — or is not set up, or is refused by this machine's
 * runtime — stays in the select, disabled, with the reason.
 */

import { isUsable, type Connection } from "../data/inferenceQueries";
import { modelsFor, shapesOf, tasksOf, type ModelQuestion, type OfferedEntry } from "../data/modelOffers";
import type { ClassificationRun, GeometryType, SchemaVersion } from "./queries";
import { unavailableFor, type Unavailable } from "./modelAvailability";

/** The prompt kinds the server turns a schema into (`SCHEMA_PROMPTS` in `visionset.inference.prelabel`). */
export const SCHEMA_PROMPTS = ["text_detect", "class_list", "unprompted"] as const;

/** The task of a run that tags whole images. */
export const CLASSIFY = "classify" as const;

export interface PreLabelModels {
  readonly candidates: readonly Connection[];
  /** The shapes a run over this model writes: those of the first prompt kind it answers, never another offer's. */
  readonly writes: (connection: Connection) => readonly GeometryType[];
  /** Whether every offer of this model that answers the schema is a whole-image one, so its run is a classify run. */
  readonly classifies: (connection: Connection) => boolean;
  readonly unavailable: readonly { readonly connection: Connection; readonly reason: Unavailable }[];
}

/** The shapes any class of the schema can hold, or `undefined` while the schema is unread. */
export function schemaGeometries(schema: SchemaVersion | undefined): readonly string[] | undefined {
  if (schema === undefined) return undefined;
  return [...new Set(schema.classes.flatMap((one) => one.geometries))];
}

function questionsFor(geometries: readonly string[] | undefined): readonly ModelQuestion[] {
  return SCHEMA_PROMPTS.map((prompt) => ({ prompt, ...(geometries === undefined ? {} : { geometries }) }));
}

export function preLabelModels(
  connections: readonly Connection[],
  geometries: readonly string[] | undefined,
  catalog: readonly OfferedEntry[],
): PreLabelModels {
  const questions = questionsFor(geometries);
  const answering = new Set(questions.flatMap((question) => modelsFor(connections, question)));
  const candidates = connections.filter((connection) => answering.has(connection) && isUsable(connection));
  const chosen = new Set(candidates);
  const unavailable = connections.flatMap((connection) => {
    if (chosen.has(connection)) return [];
    const reason = unavailableFor(connection, questions, catalog);
    return reason === null ? [] : [{ connection, reason }];
  });
  const writes = (connection: Connection): readonly GeometryType[] => {
    const first = questions.map((question) => shapesOf(connection, question)).find((shapes) => shapes.length > 0);
    return (first ?? []) as GeometryType[];
  };
  const classifies = (connection: Connection): boolean => {
    const tasks = new Set(questions.flatMap((question) => tasksOf(connection, question)));
    return tasks.size > 0 && [...tasks].every((task) => task === CLASSIFY);
  };
  return { candidates, unavailable, writes, classifies };
}

/** The server's own default for `label_policy`, so a run that never touches the choice behaves as one sent without it. */
export const DEFAULT_LABEL_POLICY: ClassificationRun["labelPolicy"] = "multi_label";

/** Valid when empty (the server picks its floor) or a number from 0 to 1. */
export function floorValue(text: string): number | null | undefined {
  if (text.trim() === "") return null;
  const value = Number(text);
  return Number.isFinite(value) && value >= 0 && value <= 1 ? value : undefined;
}

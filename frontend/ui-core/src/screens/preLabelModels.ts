/**
 * The models a pre-label run can be launched with, and the ones shown beside
 * them disabled with why.
 *
 * A run asks in words, so the question is the text prompt, in a shape the pinned
 * schema's classes hold. The offers answer it; this only reads them. A model the
 * server says does not answer — or is not set up, or is refused by this machine's
 * runtime — stays in the select, disabled, with the reason.
 */

import { DETECT_CAPABILITY, isUsable, type Connection, type CuratedEntry } from "../data/inferenceQueries";
import { modelsFor, offersOf, shapesOf, type ModelQuestion } from "../data/modelOffers";
import type { GeometryType, SchemaVersion } from "./queries";
import { unavailableFor, type Unavailable } from "./modelAvailability";

export interface PreLabelModels {
  readonly candidates: readonly Connection[];
  /** The shapes a run over this model writes: those of the offers answering the question, never another offer's. */
  readonly writes: (connection: Connection) => readonly GeometryType[];
  readonly unavailable: readonly { readonly connection: Connection; readonly reason: Unavailable }[];
}

/** The shapes any class of the schema can hold, or `undefined` while the schema is unread. */
export function schemaGeometries(schema: SchemaVersion | undefined): readonly string[] | undefined {
  if (schema === undefined) return undefined;
  return [...new Set(schema.classes.flatMap((one) => one.geometries))];
}

export function preLabelModels(
  connections: readonly Connection[],
  geometries: readonly string[] | undefined,
  catalog: readonly CuratedEntry[],
): PreLabelModels {
  const question: ModelQuestion = { prompt: DETECT_CAPABILITY, ...(geometries === undefined ? {} : { geometries }) };
  const candidates = modelsFor(connections, question).filter(isUsable);
  const unavailable = connections.flatMap((connection) => {
    if (candidates.includes(connection)) return [];
    const reason = unavailableFor(connection, [question], catalog);
    return reason === null ? [] : [{ connection, reason }];
  });
  const writes = (connection: Connection): readonly GeometryType[] =>
    offersOf(connection).length === 0 ? connection.produces : (shapesOf(connection, question) as GeometryType[]);
  return { candidates, unavailable, writes };
}

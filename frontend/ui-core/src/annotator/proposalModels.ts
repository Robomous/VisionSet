/**
 * Which models an automatic proposal review can ask, in which task, and for which
 * classes — read off the offers the server declares, never computed.
 *
 * A model is asked with the pinned schema (`SCHEMA_PROMPTS`), so a model that is
 * only ever asked by a click is not offered here. The shapes asked of each class
 * are the class's own intersected with what the chosen offers draw, so nothing is
 * asked that the class could not hold.
 */

import { parseStoredGeometry, type ReviewAnswer, type ReviewCandidate, type ReviewProvenance } from "@visionset/annotator";

import { isUsable, type Connection, type ProposalSet } from "../data/inferenceQueries";
import { answeringOffers, modelsFor, type OfferedEntry } from "../data/modelOffers";
import type { Unavailable } from "../screens/modelAvailability";
import { SCHEMA_PROMPTS, preLabelModels } from "../screens/preLabelModels";
import type { GeometryType } from "../screens/queries";

/** What these rules read of the pinned schema: each class and the shapes it holds. */
export interface PinnedClasses {
  readonly classes: readonly { readonly name: string; readonly geometries: readonly string[] }[];
}

function schemaGeometries(schema: PinnedClasses | undefined): readonly string[] | undefined {
  return schema === undefined ? undefined : [...new Set(schema.classes.flatMap((one) => one.geometries))];
}

export interface ProposalModels {
  readonly candidates: readonly Connection[];
  /** Models that would answer but cannot run now, with why. Models that never answer are not listed. */
  readonly unavailable: readonly { readonly connection: Connection; readonly reason: Unavailable }[];
  /** A pose model could answer this schema, but no detector here can find the people it needs. */
  readonly poseNeedsDetector: boolean;
}

/** A top-down pose model: asked with a box, it answers keypoints. */
const POSE_QUESTION = { task: "pose", prompt: "box_suggest", geometries: ["keypoints"] } as const;

function holdsKeypoints(schema: PinnedClasses | undefined): boolean {
  return schema?.classes.some((one) => one.geometries.includes("keypoints")) ?? false;
}

/** Whether a model finds boxes when asked with a schema — what a pose model is prompted with. */
function findsBoxes(connection: Connection): boolean {
  return SCHEMA_PROMPTS.some((prompt) => answeringOffers(connection, { task: "detect", prompt, geometries: ["bbox"] }).length > 0);
}

function usablePosers(connections: readonly Connection[], schema: PinnedClasses | undefined): readonly Connection[] {
  return holdsKeypoints(schema) ? modelsFor(connections, POSE_QUESTION).filter(isUsable) : [];
}

/**
 * The schema-prompted models, and beside them every detector a usable pose model
 * could be paired with when the schema holds keypoints — such a detector answers
 * the schema through the pair even when no class holds its boxes.
 */
export function proposalModels(
  connections: readonly Connection[],
  schema: PinnedClasses | undefined,
  catalog: readonly OfferedEntry[],
): ProposalModels {
  const { candidates, unavailable } = preLabelModels(connections, schemaGeometries(schema), catalog);
  const posers = usablePosers(connections, schema);
  const pairable = new Set(
    connections.filter((one) => isUsable(one) && findsBoxes(one) && posers.some((poser) => poser.id !== one.id)),
  );
  const offered = new Set([...candidates, ...pairable]);
  return {
    candidates: connections.filter((one) => offered.has(one)),
    unavailable: unavailable.filter((one) => one.reason.why !== "wrong-offer" && !pairable.has(one.connection)),
    poseNeedsDetector: posers.length > 0 && pairable.size === 0,
  };
}

/** The schema-prompted offers of a model, for one task or any. */
function schemaOffers(connection: Connection, task: string | null) {
  return SCHEMA_PROMPTS.flatMap((prompt) => answeringOffers(connection, { prompt, ...(task === null ? {} : { task }) }));
}

/** The tasks a model answers when asked with a schema, in the order its offers name them. */
export function proposalTasks(connection: Connection, schema: PinnedClasses | undefined): readonly string[] {
  const holds = new Set(schemaGeometries(schema) ?? []);
  return [
    ...new Set(
      schemaOffers(connection, null)
        .filter((offer) => offer.produces.some((shape) => holds.has(shape)))
        .map((offer) => offer.task),
    ),
  ];
}

/**
 * The shapes a run in `task` writes: those of the first prompt kind that answers,
 * the server's own choice when none is named.
 */
export function proposalShapes(connection: Connection, task: string | null): readonly GeometryType[] {
  for (const prompt of SCHEMA_PROMPTS) {
    const offers = answeringOffers(connection, { prompt, ...(task === null ? {} : { task }) });
    if (offers.length > 0) return [...new Set(offers.flatMap((offer) => offer.produces))] as GeometryType[];
  }
  return [];
}

/** Each class of the pinned schema that can hold one of `shapes`, with the shapes it holds. */
export function classGeometriesFor(
  schema: PinnedClasses | undefined,
  shapes: readonly GeometryType[],
): Readonly<Record<string, readonly GeometryType[]>> {
  const drawn = new Set(shapes);
  const entries = (schema?.classes ?? []).flatMap((declared) => {
    const held = declared.geometries.filter((shape): shape is GeometryType => drawn.has(shape as GeometryType));
    return held.length === 0 ? [] : [[declared.name, held] as const];
  });
  return Object.fromEntries(entries);
}

/** The connection that outlines a detector's boxes: one answering a box prompt with polygons. */
const OUTLINE_QUESTION = { prompt: "box_suggest", geometries: ["polygon"] } as const;
const DETECT_QUESTION = { prompt: "text_detect", geometries: ["bbox"] } as const;

/** Segmenters that can outline what `detector` finds, when it finds boxes from words at all. */
export function outlinersFor(connections: readonly Connection[], detector: Connection | undefined): readonly Connection[] {
  if (detector === undefined || modelsFor([detector], DETECT_QUESTION).length === 0) return [];
  return modelsFor(connections, OUTLINE_QUESTION).filter((one) => one.id !== detector.id && isUsable(one));
}

/**
 * Pose models that can name the joints of each person `detector` finds, when the
 * schema holds keypoints. Never the detector itself: each stage needs its own connection.
 */
export function posersFor(
  connections: readonly Connection[],
  schema: PinnedClasses | undefined,
  detector: Connection | undefined,
): readonly Connection[] {
  if (detector === undefined || !findsBoxes(detector)) return [];
  return usablePosers(connections, schema).filter((one) => one.id !== detector.id);
}

type WireProposal = ProposalSet["proposals"][number];

function candidateOf(proposal: WireProposal, alreadyLabeled: boolean): ReviewCandidate {
  return {
    id: proposal.id,
    labelClass: proposal.label_class,
    label: proposal.label ?? null,
    confidence: proposal.confidence,
    maskConfidence: proposal.mask_confidence ?? null,
    task: proposal.task ?? null,
    geometry: parseStoredGeometry(proposal.geometry),
    alreadyLabeled,
  };
}

export function provenanceOf(set: ProposalSet): ReviewProvenance {
  const { origin } = set;
  return {
    modelRef: origin.model_ref,
    modelId: origin.model_id,
    modelRevision: origin.model_revision,
    runtime: origin.runtime ?? null,
    task: origin.task ?? null,
    prompt: origin.prompt,
    stages: (origin.components ?? []).map(({ component }) => ({
      role: component.role,
      modelId: component.model_id,
      modelRevision: component.model_revision,
      runtime: component.runtime ?? null,
      task: component.task ?? null,
      prompt: component.prompt ?? null,
    })),
  };
}

export function reviewAnswerOf(set: ProposalSet): ReviewAnswer {
  const labeled = new Set(set.already_labeled);
  return {
    provenance: provenanceOf(set),
    candidates: set.proposals.map((one) => candidateOf(one, labeled.has(one.id))),
  };
}

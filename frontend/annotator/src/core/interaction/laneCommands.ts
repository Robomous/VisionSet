/**
 * Lane edits as history commands: panel edits like a tag, with no machine state.
 * A host calls `store.execute(...)` with what these return, so each is one undo
 * step. `null` means there is nothing to execute — no such lane, not a polyline,
 * or the edit is refused or changes nothing.
 *
 * An edit replaces the lane's geometry and nothing else, so a model proposal keeps
 * its provenance, `model_ref`, confidence and class through every correction.
 */

import { MIN_POLYLINE_POINTS, insertPolylineVertex, removePolylineVertex } from "../geometry/polygon";
import {
  extendedLane,
  isDegenerateLane,
  joinedLanes,
  nudgedVertex,
  reversed,
  smoothedLane,
  splitLane,
  type LaneEnd,
} from "../geometry/lane";
import type { Command } from "../state/commandLog";
import { documentCommand, replaceAnnotationCommand } from "../state/commands";
import {
  addAnnotation,
  annotationById,
  removeAnnotations,
  replaceAnnotation,
  type AnnotationDocument,
} from "../state/document";
import type { IdFactory } from "../ids";
import type { Annotation, PolylineGeometry } from "../types";

interface Lane extends Annotation {
  readonly geometry: PolylineGeometry;
}

function laneOf(document: AnnotationDocument, id: string): Lane | null {
  const annotation = annotationById(document, id);
  return annotation !== undefined && annotation.geometry.type === "polyline" ? (annotation as Lane) : null;
}

function bounds(document: AnnotationDocument): { width: number; height: number } {
  return { width: document.asset.width, height: document.asset.height };
}

function replacing(document: AnnotationDocument, id: string, edit: (lane: Lane) => PolylineGeometry | null): Command | null {
  const lane = laneOf(document, id);
  if (lane === null) return null;
  const geometry = edit(lane);
  return geometry === null || isDegenerateLane(geometry) ? null : replaceAnnotationCommand({ ...lane, geometry });
}

export function nudgeVertexCommand(
  document: AnnotationDocument,
  id: string,
  index: number,
  dx: number,
  dy: number,
): Command | null {
  return replacing(document, id, (lane) => nudgedVertex(lane.geometry, index, dx, dy, bounds(document)));
}

/** The lane walked from its other end — an explicit choice, never done implicitly. */
export function reverseLaneCommand(document: AnnotationDocument, id: string): Command | null {
  return replacing(document, id, (lane) => reversed(lane.geometry));
}

export function extendLaneCommand(document: AnnotationDocument, id: string, end: LaneEnd): Command | null {
  return replacing(document, id, (lane) => extendedLane(lane.geometry, end, bounds(document)));
}

/** A vertex added at the midpoint of the segment after `index`. */
export function insertVertexAfterCommand(document: AnnotationDocument, id: string, index: number): Command | null {
  return replacing(document, id, (lane) => {
    const { points } = lane.geometry;
    if (index < 0 || index >= points.length - 1) return null;
    const a = points[index];
    const b = points[index + 1];
    return insertPolylineVertex(lane.geometry, index, [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]);
  });
}

/** Vertex `index` removed; refused at the two-point floor. */
export function deleteVertexCommand(document: AnnotationDocument, id: string, index: number): Command | null {
  return replacing(document, id, (lane) =>
    index < 0 || index >= lane.geometry.points.length ? null : removePolylineVertex(lane.geometry, index),
  );
}

/** Replace a lane's geometry with an already computed smoothing preview. */
export function applySmoothedLaneCommand(document: AnnotationDocument, id: string, preview: PolylineGeometry): Command | null {
  return replacing(document, id, (lane) => (preview.points.length === lane.geometry.points.length ? preview : null));
}

/** The smoothing preview for a lane, or `null` when it would not move. Not executable. */
export function smoothedLanePreview(document: AnnotationDocument, id: string, strength: number): PolylineGeometry | null {
  const lane = laneOf(document, id);
  return lane === null ? null : smoothedLane(lane.geometry, strength, bounds(document));
}

/**
 * The lane cut at vertex `index`: the original keeps the first half and a new
 * annotation, minted from `newId`, takes the second. The new one copies the
 * original's class, attributes, provenance and model fields — it is the same
 * label cut in two, not a new judgement.
 */
export function splitLaneCommand(
  document: AnnotationDocument,
  id: string,
  index: number,
  newId: IdFactory,
): Command | null {
  const lane = laneOf(document, id);
  if (lane === null) return null;
  const halves = splitLane(lane.geometry, index);
  if (halves === null) return null;
  const childId = newId();
  return documentCommand(`split ${lane.label_class}`, (current) =>
    addAnnotation(
      replaceAnnotation(current, { ...lane, geometry: halves[0] }),
      { ...lane, id: childId, geometry: halves[1] },
    ),
  );
}

export type JoinRefusal =
  | "missing"
  | "same-lane"
  | "class-differs"
  | "provenance-differs"
  | "attributes-differ";

function sameAttributes(a: Annotation, b: Annotation): boolean {
  const keys = new Set([...Object.keys(a.attributes), ...Object.keys(b.attributes)]);
  return [...keys].every((key) => a.attributes[key] === b.attributes[key]);
}

/** Why two lanes cannot be joined, or `null` when they can. */
export function joinRefusal(document: AnnotationDocument, firstId: string, secondId: string): JoinRefusal | null {
  const first = laneOf(document, firstId);
  const second = laneOf(document, secondId);
  if (first === null || second === null) return "missing";
  if (first.id === second.id) return "same-lane";
  if (first.label_class !== second.label_class) return "class-differs";
  if (first.provenance !== second.provenance || first.model_ref !== second.model_ref) return "provenance-differs";
  if (!sameAttributes(first, second)) return "attributes-differ";
  return null;
}

/**
 * Two lanes joined into the first, which keeps its id and metadata; the second
 * is removed. See `joinedLanes` for ordering and visibility.
 */
export function joinLanesCommand(
  document: AnnotationDocument,
  firstId: string,
  firstEnd: LaneEnd,
  secondId: string,
  secondEnd: LaneEnd,
): Command | null {
  if (joinRefusal(document, firstId, secondId) !== null) return null;
  const first = laneOf(document, firstId) as Lane;
  const second = laneOf(document, secondId) as Lane;
  const geometry = joinedLanes(first.geometry, firstEnd, second.geometry, secondEnd);
  if (geometry.points.length < MIN_POLYLINE_POINTS || isDegenerateLane(geometry)) return null;
  return documentCommand(`join ${first.label_class}`, (current) =>
    removeAnnotations(replaceAnnotation(current, { ...first, geometry }), [secondId]),
  );
}

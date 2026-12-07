/**
 * Precision edits as history commands, the lane commands' pattern for boxes,
 * rotated boxes and polygons. Each builder answers one command — one undo step,
 * multi-selection included — or `null` when there is nothing to execute; its
 * `…Refusal` sibling says why, and answers `null` exactly when the builder
 * answers a command.
 *
 * An edit replaces geometry and nothing else: class, attributes, provenance,
 * `model_ref`, confidence and job stay as they were. A split copies them to the
 * new half; a merge keeps the first polygon's and removes the second.
 */

import { offersPrecisionEdit, type PrecisionEdit } from "../capabilities/geometry";
import { insertPolygonVertex, movePolygonVertex, removePolygonVertex } from "../geometry/polygon";
import {
  alignDeltas,
  bboxFromFields,
  distributeDeltas,
  isTranslatable,
  obbFromFields,
  rigidDelta,
  rotatedByStep,
  snapPointToShapes,
  translatedBy,
  type AlignEdge,
  type BboxFields,
  type DistributeAxis,
  type ObbFields,
  type Outcome,
  type PrecisionRefusal,
  type TranslatableGeometry,
} from "../geometry/precision";
import {
  DEFAULT_MERGE_TOLERANCE,
  isSimplePolygon,
  mergedPolygons,
  simplifiedPolygon,
  splitPolygon,
  type SimplifyPreview,
} from "../geometry/topology";
import type { IdFactory } from "../ids";
import type { Command } from "../state/commandLog";
import { documentCommand, replaceAnnotationCommand } from "../state/commands";
import {
  addAnnotation,
  annotationById,
  annotationsInDrawOrder,
  removeAnnotations,
  replaceAnnotation,
  type AnnotationDocument,
} from "../state/document";
import type { Annotation, Geometry, Point, PolygonGeometry } from "../types";

type Plan = Command | PrecisionRefusal;

function commandOf(plan: Plan): Command | null {
  return typeof plan === "string" ? null : plan;
}

function refusalOf(plan: Plan): PrecisionRefusal | null {
  return typeof plan === "string" ? plan : null;
}

function sameGeometry(a: Geometry, b: Geometry): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}

function editing(annotation: Annotation, geometry: Geometry): Plan {
  return sameGeometry(annotation.geometry, geometry) ? "unchanged" : replaceAnnotationCommand({ ...annotation, geometry });
}

function target(document: AnnotationDocument, id: string, edit: PrecisionEdit): Annotation | PrecisionRefusal {
  const annotation = annotationById(document, id);
  if (annotation === undefined) return "missing";
  return offersPrecisionEdit(annotation.geometry.type, edit) ? annotation : "wrong-geometry";
}

interface PolygonAnnotation extends Annotation {
  readonly geometry: PolygonGeometry;
}

function polygonTarget(document: AnnotationDocument, id: string, edit: PrecisionEdit): PolygonAnnotation | PrecisionRefusal {
  const found = target(document, id, edit);
  if (typeof found === "string") return found;
  return found.geometry.type === "polygon" ? (found as PolygonAnnotation) : "wrong-geometry";
}

function outcome<T>(result: Outcome<T>, then: (value: T) => Plan): Plan {
  return result.ok ? then(result.value) : result.reason;
}

// ----- selection --------------------------------------------------------------

export interface SelectionTransforms {
  /** Nudge or drag the whole selection as one step. */
  readonly translate: boolean;
  /** Turn every selected rotated box by a step. */
  readonly rotateStep: boolean;
  /** Two or more translatable shapes: align their edges or centres. */
  readonly align: boolean;
  /** Three or more translatable shapes: space them evenly along an axis. */
  readonly distribute: boolean;
  /** Which typed-value form applies: one box or one rotated box selected. */
  readonly numeric: "bbox" | "obb" | null;
  /** One polygon selected: vertex navigation, insert, delete, nudge, snap. */
  readonly vertices: boolean;
  readonly simplify: boolean;
  readonly split: boolean;
  /** Exactly two polygons selected. Whether they can merge is `mergePolygonsRefusal`'s answer. */
  readonly merge: boolean;
  /** Why `translate` is off, or `null` when it is on. */
  readonly refusal: PrecisionRefusal | null;
}

function resolved(document: AnnotationDocument, ids: Iterable<string>): readonly Annotation[] | PrecisionRefusal {
  const found: Annotation[] = [];
  for (const id of new Set(ids)) {
    const annotation = annotationById(document, id);
    if (annotation === undefined) return "missing";
    found.push(annotation);
  }
  return found.length === 0 ? "empty-selection" : found;
}

function every(annotations: readonly Annotation[], edit: PrecisionEdit): boolean {
  return annotations.every((annotation) => offersPrecisionEdit(annotation.geometry.type, edit));
}

/** Which precision edits the selection offers, so a host can disable the rest. */
export function selectionTransforms(document: AnnotationDocument, selection: Iterable<string>): SelectionTransforms {
  const found = resolved(document, selection);
  if (typeof found === "string") {
    return { translate: false, rotateStep: false, align: false, distribute: false, numeric: null, vertices: false, simplify: false, split: false, merge: false, refusal: found };
  }
  const single = found.length === 1 ? found[0] : null;
  const type = single?.geometry.type;
  const translate = every(found, "translate");
  return {
    translate,
    rotateStep: every(found, "rotate-step"),
    align: translate && found.length >= 2,
    distribute: translate && found.length >= 3,
    numeric: type === "bbox" || type === "obb" ? type : null,
    vertices: single !== null && every(found, "vertices"),
    simplify: single !== null && every(found, "simplify"),
    split: single !== null && every(found, "split"),
    merge: found.length === 2 && every(found, "merge"),
    refusal: translate ? null : "not-editable",
  };
}

function planNudge(document: AnnotationDocument, ids: Iterable<string>, dx: number, dy: number): Plan {
  const found = resolved(document, ids);
  if (typeof found === "string") return found;
  if (!every(found, "translate")) return "not-editable";
  const geometries = found.map((annotation) => annotation.geometry as TranslatableGeometry);
  const delta = rigidDelta(geometries, dx, dy, document.asset);
  if (delta === null) return "non-finite";
  if (delta[0] === 0 && delta[1] === 0) return "unchanged";
  const moved = found.map((annotation, at) => ({ ...annotation, geometry: translatedBy(geometries[at], delta[0], delta[1]) }));
  const label = moved.length === 1 ? `move ${moved[0].label_class}` : `move ${moved.length} annotations`;
  return documentCommand(label, (current) => moved.reduce(replaceAnnotation, current));
}

/**
 * Every selected shape moved by `(dx, dy)` image pixels as one step, the delta
 * cut down so each stays in frame and the group keeps its arrangement. Refused
 * when any selected annotation has no coordinates to move.
 */
export function nudgeCommand(document: AnnotationDocument, ids: Iterable<string>, dx: number, dy: number): Command | null {
  return commandOf(planNudge(document, ids, dx, dy));
}

export function nudgeRefusal(document: AnnotationDocument, ids: Iterable<string>, dx: number, dy: number): PrecisionRefusal | null {
  return refusalOf(planNudge(document, ids, dx, dy));
}

function planArrange(
  document: AnnotationDocument,
  ids: Iterable<string>,
  label: string,
  deltasOf: (geometries: readonly TranslatableGeometry[]) => Outcome<readonly Point[]>,
  minimum: number,
): Plan {
  const found = resolved(document, ids);
  if (typeof found === "string") return found;
  if (!every(found, "translate")) return "not-editable";
  if (found.length < minimum) return "too-few-selected";
  const geometries = found.map((annotation) => annotation.geometry as TranslatableGeometry);
  return outcome(deltasOf(geometries), (deltas) => {
    const moved = found.flatMap((annotation, at) => {
      const [dx, dy] = deltas[at];
      return dx === 0 && dy === 0 ? [] : [{ ...annotation, geometry: translatedBy(geometries[at], dx, dy) }];
    });
    return documentCommand(label, (current) => moved.reduce(replaceAnnotation, current));
  });
}

function planAlign(document: AnnotationDocument, ids: Iterable<string>, edge: AlignEdge): Plan {
  return planArrange(document, ids, "align annotations", (geometries) => alignDeltas(geometries, edge, document.asset), 2);
}

/**
 * Every selected shape moved on one axis so its extent lines up on the
 * selection's left, right, top or bottom edge, or on the middle of the whole, as
 * one step. A rotated box counts by its corners. Refused, never clamped, when a
 * shape would leave the frame.
 */
export function alignCommand(document: AnnotationDocument, ids: Iterable<string>, edge: AlignEdge): Command | null {
  return commandOf(planAlign(document, ids, edge));
}

export function alignRefusal(document: AnnotationDocument, ids: Iterable<string>, edge: AlignEdge): PrecisionRefusal | null {
  return refusalOf(planAlign(document, ids, edge));
}

function planDistribute(document: AnnotationDocument, ids: Iterable<string>, axis: DistributeAxis): Plan {
  return planArrange(document, ids, "distribute annotations", (geometries) => distributeDeltas(geometries, axis, document.asset), 3);
}

/**
 * Three or more shapes spaced so the gaps between neighbouring extents are equal
 * along an axis, the two outermost staying put, as one step.
 */
export function distributeCommand(document: AnnotationDocument, ids: Iterable<string>, axis: DistributeAxis): Command | null {
  return commandOf(planDistribute(document, ids, axis));
}

export function distributeRefusal(
  document: AnnotationDocument,
  ids: Iterable<string>,
  axis: DistributeAxis,
): PrecisionRefusal | null {
  return refusalOf(planDistribute(document, ids, axis));
}

function planRotate(document: AnnotationDocument, ids: Iterable<string>, direction: -1 | 1, stepDegrees: number): Plan {
  const found = resolved(document, ids);
  if (typeof found === "string") return found;
  if (!every(found, "rotate-step")) return found.length === 1 ? "wrong-geometry" : "mixed-selection";
  const turned: Annotation[] = [];
  for (const annotation of found) {
    if (annotation.geometry.type !== "obb") return "mixed-selection";
    const result = rotatedByStep(annotation.geometry, direction, stepDegrees);
    if (!result.ok && result.reason !== "unchanged") return result.reason;
    if (result.ok) turned.push({ ...annotation, geometry: result.value });
  }
  if (turned.length === 0) return "unchanged";
  const label = found.length === 1 ? `rotate ${found[0].label_class}` : `rotate ${found.length} annotations`;
  return documentCommand(label, (current) => turned.reduce(replaceAnnotation, current));
}

/**
 * Every selected rotated box turned about its own centre by one step of
 * `stepDegrees`, snapped to the step's multiples, as one step. Refused unless
 * every selected annotation is a rotated box.
 */
export function rotateByStepCommand(
  document: AnnotationDocument,
  ids: Iterable<string>,
  direction: -1 | 1,
  stepDegrees: number,
): Command | null {
  return commandOf(planRotate(document, ids, direction, stepDegrees));
}

export function rotateByStepRefusal(
  document: AnnotationDocument,
  ids: Iterable<string>,
  direction: -1 | 1,
  stepDegrees: number,
): PrecisionRefusal | null {
  return refusalOf(planRotate(document, ids, direction, stepDegrees));
}

// ----- typed values -----------------------------------------------------------

function planBbox(document: AnnotationDocument, id: string, fields: BboxFields): Plan {
  const found = target(document, id, "numeric");
  if (typeof found === "string") return found;
  if (found.geometry.type !== "bbox") return "wrong-geometry";
  return outcome(bboxFromFields(fields, document.asset), (geometry) => editing(found, geometry));
}

/** The box set to typed values. Refused, never clamped, outside the frame or under the minimum size. */
export function setBboxCommand(document: AnnotationDocument, id: string, fields: BboxFields): Command | null {
  return commandOf(planBbox(document, id, fields));
}

export function setBboxRefusal(document: AnnotationDocument, id: string, fields: BboxFields): PrecisionRefusal | null {
  return refusalOf(planBbox(document, id, fields));
}

function planObb(document: AnnotationDocument, id: string, fields: ObbFields): Plan {
  const found = target(document, id, "numeric");
  if (typeof found === "string") return found;
  if (found.geometry.type !== "obb") return "wrong-geometry";
  return outcome(obbFromFields(fields, document.asset), (geometry) => editing(found, geometry));
}

/** The rotated box set to typed values, canonical; it stays a rotated box. */
export function setObbCommand(document: AnnotationDocument, id: string, fields: ObbFields): Command | null {
  return commandOf(planObb(document, id, fields));
}

export function setObbRefusal(document: AnnotationDocument, id: string, fields: ObbFields): PrecisionRefusal | null {
  return refusalOf(planObb(document, id, fields));
}

// ----- polygon vertices -------------------------------------------------------

function vertexIn(polygon: PolygonGeometry, index: number): boolean {
  return Number.isInteger(index) && index >= 0 && index < polygon.points.length;
}

function planVertexNudge(document: AnnotationDocument, id: string, index: number, dx: number, dy: number): Plan {
  const found = polygonTarget(document, id, "vertices");
  if (typeof found === "string") return found;
  if (!vertexIn(found.geometry, index)) return "invalid-vertex";
  if (!Number.isFinite(dx) || !Number.isFinite(dy)) return "non-finite";
  const [x, y] = found.geometry.points[index];
  return editing(found, movePolygonVertex(found.geometry, index, [x + dx, y + dy], document.asset));
}

/** Polygon vertex `index` moved by `(dx, dy)`, clamped into the frame as a drag is. */
export function nudgePolygonVertexCommand(
  document: AnnotationDocument,
  id: string,
  index: number,
  dx: number,
  dy: number,
): Command | null {
  return commandOf(planVertexNudge(document, id, index, dx, dy));
}

function planInsert(document: AnnotationDocument, id: string, index: number): Plan {
  const found = polygonTarget(document, id, "vertices");
  if (typeof found === "string") return found;
  if (!vertexIn(found.geometry, index)) return "invalid-vertex";
  const { points } = found.geometry;
  const a = points[index];
  const b = points[(index + 1) % points.length];
  return editing(found, insertPolygonVertex(found.geometry, index, [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]));
}

/** A vertex at the midpoint of the edge after vertex `index`, the closing edge included; it becomes `index + 1`. */
export function insertPolygonVertexAfterCommand(document: AnnotationDocument, id: string, index: number): Command | null {
  return commandOf(planInsert(document, id, index));
}

function planDelete(document: AnnotationDocument, id: string, index: number): Plan {
  const found = polygonTarget(document, id, "vertices");
  if (typeof found === "string") return found;
  if (!vertexIn(found.geometry, index)) return "invalid-vertex";
  const geometry = removePolygonVertex(found.geometry, index);
  return geometry === null ? "too-few-vertices" : editing(found, geometry);
}

/** Vertex `index` removed; refused at three vertices, never escalated to deleting the polygon. */
export function deletePolygonVertexCommand(document: AnnotationDocument, id: string, index: number): Command | null {
  return commandOf(planDelete(document, id, index));
}

export function deletePolygonVertexRefusal(document: AnnotationDocument, id: string, index: number): PrecisionRefusal | null {
  return refusalOf(planDelete(document, id, index));
}

/** Every other shape's geometry, in draw order: what a vertex of `id` may snap to. */
export function snapTargets(document: AnnotationDocument, id: string): readonly Geometry[] {
  return annotationsInDrawOrder(document)
    .filter((annotation) => annotation.id !== id && isTranslatable(annotation.geometry))
    .map((annotation) => annotation.geometry);
}

function planSnap(document: AnnotationDocument, id: string, index: number, tolerance: number): Plan {
  const found = polygonTarget(document, id, "vertices");
  if (typeof found === "string") return found;
  if (!vertexIn(found.geometry, index)) return "invalid-vertex";
  if (!Number.isFinite(tolerance) || tolerance <= 0) return "invalid-tolerance";
  const snapped = snapPointToShapes(found.geometry.points[index], snapTargets(document, id), tolerance);
  if (snapped.target === null) return "unchanged";
  return editing(found, movePolygonVertex(found.geometry, index, snapped.point, document.asset));
}

/** Vertex `index` pulled onto the nearest other shape's vertex, else edge, within `tolerance`. */
export function snapPolygonVertexCommand(
  document: AnnotationDocument,
  id: string,
  index: number,
  tolerance: number,
): Command | null {
  return commandOf(planSnap(document, id, index, tolerance));
}

// ----- simplify, split, merge -------------------------------------------------

/** The simplification preview: the candidate polygon and its vertex counts. Not executable. */
export function simplifyPolygonPreview(document: AnnotationDocument, id: string, tolerance: number): Outcome<SimplifyPreview> {
  const found = polygonTarget(document, id, "simplify");
  if (typeof found === "string") return { ok: false, reason: found };
  return simplifiedPolygon(found.geometry, tolerance);
}

/** Replace a polygon with a preview `simplifyPolygonPreview` answered: fewer vertices, still simple. */
export function applySimplifiedPolygonCommand(
  document: AnnotationDocument,
  id: string,
  preview: PolygonGeometry,
): Command | null {
  const found = polygonTarget(document, id, "simplify");
  if (typeof found === "string") return null;
  if (preview.points.length >= found.geometry.points.length || !isSimplePolygon(preview.points)) return null;
  return replaceAnnotationCommand({ ...found, geometry: preview });
}

function planSplit(document: AnnotationDocument, id: string, first: number, second: number, newId: IdFactory): Plan {
  const found = polygonTarget(document, id, "split");
  if (typeof found === "string") return found;
  return outcome(splitPolygon(found.geometry, first, second), ([kept, cut]) => {
    const childId = newId();
    return documentCommand(`split ${found.label_class}`, (current) =>
      addAnnotation(replaceAnnotation(current, { ...found, geometry: kept }), { ...found, id: childId, geometry: cut }),
    );
  });
}

/**
 * The polygon cut along the chord between two non-adjacent vertices. The
 * original keeps the part from the lower index to the higher; a new annotation
 * minted from `newId` takes the rest and copies every other field. `newId` is
 * called once, when the command is built, so redo restores the same id.
 */
export function splitPolygonCommand(
  document: AnnotationDocument,
  id: string,
  first: number,
  second: number,
  newId: IdFactory,
): Command | null {
  return commandOf(planSplit(document, id, first, second, newId));
}

export function splitPolygonRefusal(document: AnnotationDocument, id: string, first: number, second: number): PrecisionRefusal | null {
  return refusalOf(planSplit(document, id, first, second, () => ""));
}

function planMerge(document: AnnotationDocument, firstId: string, secondId: string, tolerance: number): Plan {
  if (firstId === secondId) return "not-two-polygons";
  const first = polygonTarget(document, firstId, "merge");
  const second = polygonTarget(document, secondId, "merge");
  if (first === "missing" || second === "missing") return "missing";
  if (typeof first === "string" || typeof second === "string") return "not-two-polygons";
  if (first.label_class !== second.label_class) return "class-differs";
  return outcome(mergedPolygons(first.geometry, second.geometry, tolerance), (geometry) =>
    documentCommand(`merge ${first.label_class}`, (current) =>
      removeAnnotations(replaceAnnotation(current, { ...first, geometry }), [secondId]),
    ),
  );
}

/**
 * Two polygons of one class joined along their shared edge into the first, which
 * keeps its id and every other field; the second is removed. Overlapping,
 * disjoint and hole-enclosing pairs are refused — a hole or a multipart region
 * is a mask's job, not a polygon's.
 */
export function mergePolygonsCommand(
  document: AnnotationDocument,
  firstId: string,
  secondId: string,
  tolerance: number = DEFAULT_MERGE_TOLERANCE,
): Command | null {
  return commandOf(planMerge(document, firstId, secondId, tolerance));
}

export function mergePolygonsRefusal(
  document: AnnotationDocument,
  firstId: string,
  secondId: string,
  tolerance: number = DEFAULT_MERGE_TOLERANCE,
): PrecisionRefusal | null {
  return refusalOf(planMerge(document, firstId, secondId, tolerance));
}

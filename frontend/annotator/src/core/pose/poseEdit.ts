/**
 * Placing and correcting joints, as commands on a {@link PoseDocument}.
 *
 * Every edit addresses a joint by its slot, the index the class's
 * `KeypointSpec` names. The slot count is fixed by the spec and no edit adds,
 * drops or reorders a slot, so nothing here can swap a left joint for a right
 * one. Coordinates are the asset's native pixels, clamped into its frame the
 * way every other edit is, never rounded.
 *
 * Visibility follows COCO, as the kernel does: `VISIBLE` (2), `OCCLUDED` (1),
 * and `UNLABELED` (0), a slot with no position. An unlabeled slot is stored at
 * `[0, 0]`, the position COCO writes for it, so a stale position never travels
 * with a joint nobody judged. Model confidence is the annotation's own field and
 * is never read or written here.
 */

import { moveKeypoint } from "../capabilities/authoring";
import { defaultAttributesOf } from "../interaction/draft";
import type { IdFactory } from "../ids";
import type { Command } from "../state/commandLog";
import {
  VERTEX_VISIBILITY,
  type KeypointsGeometry,
  type LabelClass,
  type Point,
  type VertexVisibility,
} from "../types";
import {
  addPoseAnnotationCommand,
  replacePoseAnnotation,
  type PoseAnnotation,
  type PoseDocument,
} from "./poseDocument";
import { poseEditability, type PoseRefusal } from "./posePolicy";

export type PoseEditRefusal = PoseRefusal | "unknown-annotation" | "unknown-joint" | "joint-not-placed";

export interface PoseEditRefused {
  readonly kind: "refused";
  readonly reason: PoseEditRefusal;
  readonly message: string;
}

export type PoseEditResult =
  | { readonly kind: "command"; readonly command: Command<PoseDocument>; readonly id: string }
  | { readonly kind: "unchanged" }
  | PoseEditRefused;

const UNLABELED_AT: Point = [0, 0];

function refused(reason: PoseEditRefusal, message: string): PoseEditRefused {
  return { kind: "refused", reason, message };
}

export function classOfPose(document: PoseDocument, name: string): LabelClass {
  return (
    document.schema.classes.find((declared) => declared.name === name) ?? {
      name,
      geometries: [],
      color: null,
      attributes: [],
      keypoints: null,
    }
  );
}

/** A joint's state; a geometry that carries no visibility says every point was seen. */
export function jointState(geometry: KeypointsGeometry, slot: number): VertexVisibility {
  return geometry.visibility?.[slot] ?? VERTEX_VISIBILITY.VISIBLE;
}

export function isJointPlaced(geometry: KeypointsGeometry, slot: number): boolean {
  return jointState(geometry, slot) !== VERTEX_VISIBILITY.UNLABELED;
}

/** How many joints have a position. */
export function placedJointCount(geometry: KeypointsGeometry): number {
  let placed = 0;
  for (let slot = 0; slot < geometry.points.length; slot += 1) if (isJointPlaced(geometry, slot)) placed += 1;
  return placed;
}

/**
 * The slot `step` joints from `from` in the spec's order, wrapping at either
 * end: the named next and previous joint. `from === null` starts at the first
 * (or, stepping back, the last) joint.
 */
export function stepJoint(slotCount: number, from: number | null, step: 1 | -1): number | null {
  if (slotCount <= 0) return null;
  if (from === null) return step === 1 ? 0 : slotCount - 1;
  return (((from + step) % slotCount) + slotCount) % slotCount;
}

/**
 * The first unlabeled slot after `after`, in the spec's order, or `null` when
 * every later joint is placed. Never wraps: a joint passed over was skipped on
 * purpose, and placement does not return to it unasked.
 */
export function nextUnplacedJoint(geometry: KeypointsGeometry, after: number): number | null {
  for (let slot = after + 1; slot < geometry.points.length; slot += 1) {
    if (!isJointPlaced(geometry, slot)) return slot;
  }
  return null;
}

function withJoint(
  geometry: KeypointsGeometry,
  slot: number,
  at: Point,
  state: VertexVisibility,
): KeypointsGeometry {
  const points = geometry.points.map((point, index) => (index === slot ? at : point));
  const visibility = geometry.points.map((_, index) => (index === slot ? state : jointState(geometry, index)));
  return { type: "keypoints", points, visibility };
}

function editableTarget(
  document: PoseDocument,
  id: string,
  slot: number,
): { readonly annotation: PoseAnnotation } | PoseEditRefused {
  const annotation = document.annotations.get(id);
  if (annotation === undefined) return refused("unknown-annotation", "That pose is no longer on this image.");
  const verdict = poseEditability(classOfPose(document, annotation.label_class), document.asset, annotation.geometry);
  if (!verdict.editable) return refused(verdict.reason, verdict.message);
  if (!Number.isInteger(slot) || slot < 0 || slot >= annotation.geometry.points.length) {
    return refused("unknown-joint", "That joint is not in this pose's skeleton.");
  }
  return { annotation };
}

function frameOf(document: PoseDocument): { readonly width: number; readonly height: number } {
  return { width: document.asset.width, height: document.asset.height };
}

function replaceGeometry(id: string, label: string, edit: (geometry: KeypointsGeometry) => KeypointsGeometry): Command<PoseDocument> {
  return {
    label,
    cost: 0,
    apply: (document) => {
      const annotation = document.annotations.get(id);
      if (annotation === undefined) return document;
      const geometry = edit(annotation.geometry);
      if (geometry === annotation.geometry) return document;
      return replacePoseAnnotation(document, { ...annotation, geometry });
    },
  };
}

function jointName(document: PoseDocument, annotation: PoseAnnotation, slot: number): string {
  return classOfPose(document, annotation.label_class).keypoints?.names[slot] ?? `joint ${slot + 1}`;
}

/**
 * A new pose of `labelClass` with one joint placed at `at` in `slot` (the first
 * joint by default) and every other slot explicitly unlabeled. `mint` is called
 * once, here, so redo restores the same id.
 */
export function newPoseCommand(
  document: PoseDocument,
  labelClass: string,
  at: Point,
  mint: IdFactory,
  options: { readonly slot?: number; readonly visibility?: VertexVisibility } = {},
): PoseEditResult {
  const declared = classOfPose(document, labelClass);
  const verdict = poseEditability(declared, document.asset);
  if (!verdict.editable) return refused(verdict.reason, verdict.message);
  const slot = options.slot ?? 0;
  if (!Number.isInteger(slot) || slot < 0 || slot >= verdict.spec.names.length) {
    return refused("unknown-joint", "That joint is not in this class's skeleton.");
  }
  const state = options.visibility ?? VERTEX_VISIBILITY.VISIBLE;
  if (state === VERTEX_VISIBILITY.UNLABELED) return { kind: "unchanged" };
  const blank: KeypointsGeometry = {
    type: "keypoints",
    points: verdict.spec.names.map(() => UNLABELED_AT),
    visibility: verdict.spec.names.map(() => VERTEX_VISIBILITY.UNLABELED),
  };
  const placed = moveKeypoint(blank, slot, at, frameOf(document));
  const geometry = withJoint(blank, slot, placed.points[slot]!, state);
  const annotation: PoseAnnotation = {
    id: mint(),
    asset_id: document.asset.id,
    label_class: labelClass,
    schema_version: document.schema.version,
    geometry,
    attributes: defaultAttributesOf(declared),
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
  };
  return { kind: "command", command: addPoseAnnotationCommand(annotation), id: annotation.id };
}

/** Put a joint at `at` with `visibility` (visible by default), whether or not it had a position. */
export function placeJointCommand(
  document: PoseDocument,
  id: string,
  slot: number,
  at: Point,
  visibility: VertexVisibility = VERTEX_VISIBILITY.VISIBLE,
): PoseEditResult {
  const target = editableTarget(document, id, slot);
  if ("kind" in target) return target;
  if (visibility === VERTEX_VISIBILITY.UNLABELED) return setJointVisibilityCommand(document, id, slot, visibility);
  const frame = frameOf(document);
  const name = jointName(document, target.annotation, slot);
  return {
    kind: "command",
    id,
    command: replaceGeometry(id, `place ${name}`, (geometry) => {
      const to = moveKeypoint(geometry, slot, at, frame).points[slot]!;
      return withJoint(geometry, slot, to, visibility);
    }),
  };
}

/** Move a placed joint, keeping its visibility. An unlabeled joint is placed, not moved. */
export function moveJointCommand(document: PoseDocument, id: string, slot: number, to: Point): PoseEditResult {
  const target = editableTarget(document, id, slot);
  if ("kind" in target) return target;
  if (!isJointPlaced(target.annotation.geometry, slot)) {
    return refused("joint-not-placed", `${jointName(document, target.annotation, slot)} is unlabeled; place it on the image first.`);
  }
  const frame = frameOf(document);
  return {
    kind: "command",
    id,
    command: replaceGeometry(id, `move ${jointName(document, target.annotation, slot)}`, (geometry) =>
      moveKeypoint(geometry, slot, to, frame),
    ),
  };
}

/** Nudge a placed joint by `delta` image pixels. */
export function nudgeJointCommand(document: PoseDocument, id: string, slot: number, delta: Point): PoseEditResult {
  const annotation = document.annotations.get(id);
  if (annotation === undefined) return refused("unknown-annotation", "That pose is no longer on this image.");
  const from = annotation.geometry.points[slot];
  if (from === undefined) return refused("unknown-joint", "That joint is not in this pose's skeleton.");
  return moveJointCommand(document, id, slot, [from[0] + delta[0], from[1] + delta[1]]);
}

/**
 * Set a joint's visibility. Between visible and occluded the position stays;
 * to unlabeled, the position is dropped to `[0, 0]`. An unlabeled joint is
 * not given a state without a position: it is placed instead.
 */
export function setJointVisibilityCommand(
  document: PoseDocument,
  id: string,
  slot: number,
  visibility: VertexVisibility,
): PoseEditResult {
  const target = editableTarget(document, id, slot);
  if ("kind" in target) return target;
  const { geometry } = target.annotation;
  const name = jointName(document, target.annotation, slot);
  const before = jointState(geometry, slot);
  if (before === visibility) return { kind: "unchanged" };
  if (before === VERTEX_VISIBILITY.UNLABELED) {
    return refused("joint-not-placed", `${name} is unlabeled; place it on the image to mark it visible or occluded.`);
  }
  const words =
    visibility === VERTEX_VISIBILITY.UNLABELED ? "unlabeled" : visibility === VERTEX_VISIBILITY.OCCLUDED ? "occluded" : "visible";
  return {
    kind: "command",
    id,
    command: replaceGeometry(id, `mark ${name} ${words}`, (now) => {
      const at = visibility === VERTEX_VISIBILITY.UNLABELED ? UNLABELED_AT : now.points[slot]!;
      return withJoint(now, slot, at, visibility);
    }),
  };
}


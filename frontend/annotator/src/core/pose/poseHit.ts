/**
 * Which joint a press lands on, in asset pixels.
 *
 * Only a placed joint has a position, so an unlabeled one is never hit. Among
 * overlapping people the preferred pose (the selected one) answers first, then
 * the others from the top of the draw order down; within one pose the nearest
 * joint inside the tolerance wins (`nearestKeypoint`).
 */

import { nearestKeypoint } from "../capabilities/authoring";
import type { Point } from "../types";
import type { PoseDocument } from "./poseDocument";

export interface JointRef {
  readonly id: string;
  readonly slot: number;
}

export function topmostJointAt(
  document: PoseDocument,
  at: Point,
  tolerance: number,
  options: { readonly hiddenIds?: ReadonlySet<string>; readonly preferId?: string | null } = {},
): JointRef | null {
  const hidden = options.hiddenIds;
  const order = [...document.annotations.values()].reverse();
  const preferred = options.preferId === undefined || options.preferId === null ? undefined : document.annotations.get(options.preferId);
  if (preferred !== undefined) order.unshift(preferred);
  for (const annotation of order) {
    if (hidden?.has(annotation.id) === true) continue;
    const slot = nearestKeypoint(annotation.geometry, at, tolerance);
    if (slot !== null) return { id: annotation.id, slot };
  }
  return null;
}

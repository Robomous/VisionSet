/**
 * A drawing tool's press on a visible annotation picks it instead of drawing.
 *
 * One rule, read by the machine (box, rotated box, polygon and path tools) and by
 * the React adapter (the presses it routes away from the machine: suggest, brush,
 * pose). Holding Shift, or the host's persistent "draw over" toggle for a device
 * with no keyboard, is the override that draws or asks over the annotation as
 * before. Shift is free in every drawing tool; it only means "add to the
 * selection" under the select tool, which never reaches this rule.
 */

import { selectOnly, toggleSelection } from "../state/selection";
import type { Selection } from "../state/selection";
import type { Point } from "../types";
import { isToggleModifier } from "./events";
import type { Modifiers } from "./events";
import { resolveTarget } from "./target";
import type { Scene, Target } from "./target";

/** Whether this press draws over whatever is under it. */
export function overridesPick(modifiers: Modifiers, drawOver: boolean | undefined): boolean {
  return modifiers.shift || drawOver === true;
}

/** The id a press would pick, or `null` for empty canvas. */
export function pickedId(target: Target): string | null {
  return target.kind === "empty" ? null : target.id;
}

/** The selection a pick leaves: ctrl/meta toggles `id`, a plain press selects it alone. */
export function pickedSelection(selection: Selection, id: string, modifiers: Modifiers): Selection {
  return isToggleModifier(modifiers) ? toggleSelection(selection, id) : selectOnly(id);
}

/**
 * The selection a drawing tool's press leaves when it lands on a visible
 * annotation, or `null` when the press should draw (empty canvas, or overridden).
 *
 * `scene.document` must already be the visible one: a hidden annotation is not
 * there, so it is never picked.
 */
export function pickOnPress(
  scene: Scene,
  point: Point,
  modifiers: Modifiers,
  drawOver: boolean | undefined,
): Selection | null {
  if (overridesPick(modifiers, drawOver)) return null;
  const id = pickedId(resolveTarget(scene, point));
  return id === null ? null : pickedSelection(scene.selection, id, modifiers);
}

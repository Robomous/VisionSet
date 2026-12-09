/**
 * `pickOnPress` for the presses this adapter routes away from the machine: a
 * suggest prompt, a brush stroke and a pose's first joint.
 *
 * Each picks only from a fresh start. A suggest session with points, an answer
 * or a request in flight is being refined, a stroke in flight is not a press at
 * all, and a pose with joints placed is still being placed, so those presses
 * continue whatever they are part of. An alt press in suggest is a negative
 * point and keeps its meaning.
 *
 * The scene is the visible document only. A brush press over a mask, or a pose
 * press over a pose, stays authoring-first: their own documents are not looked at.
 *
 * Pointer type is deliberately not an input: a pen or a finger press is routed
 * exactly as a mouse one, and a touch screen reaches the override through the
 * host's `drawOver` toggle rather than Shift.
 */

import { pickOnPress } from "../../core/interaction/pick";
import { hasPending } from "../../core/interaction/suggestion";
import type { SuggestionState } from "../../core/interaction/suggestion";
import type { Modifiers } from "../../core/interaction/events";
import type { Scene } from "../../core/interaction/target";
import type { Selection } from "../../core/state/selection";
import type { Point } from "../../core/types";

/** Which adapter-routed press this is, with what decides whether it is a fresh start. */
export type RoutedPress =
  | { readonly kind: "suggest"; readonly suggestion: SuggestionState }
  | { readonly kind: "mask" }
  | { readonly kind: "keypoints"; readonly placing: boolean };

/** The selection a routed press leaves by picking, or `null` when it does its own job. */
export function smartPick(
  press: RoutedPress,
  scene: Scene,
  point: Point,
  modifiers: Modifiers,
  drawOver: boolean,
): Selection | null {
  if (press.kind === "suggest" && (hasPending(press.suggestion) || modifiers.alt)) return null;
  if (press.kind === "keypoints" && press.placing) return null;
  return pickOnPress(scene, point, modifiers, drawOver);
}

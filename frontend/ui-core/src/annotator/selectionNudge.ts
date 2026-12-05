import {
  NUDGE_SELECTION_DOWN,
  NUDGE_SELECTION_DOWN_FAR,
  NUDGE_SELECTION_LEFT,
  NUDGE_SELECTION_LEFT_FAR,
  NUDGE_SELECTION_RIGHT,
  NUDGE_SELECTION_RIGHT_FAR,
  NUDGE_SELECTION_UP,
  NUDGE_SELECTION_UP_FAR,
  NUDGE_STEP,
  NUDGE_STEP_FAR,
  SELECTION_NUDGE_BINDINGS,
  nudgeCommand,
  selectionTransforms,
  type AnnotationDocument,
  type AnnotatorStore,
  type Binding,
  type Point,
  type Selection,
} from "@visionset/annotator";

const NUDGES: Readonly<Record<string, Point>> = {
  [NUDGE_SELECTION_LEFT]: [-NUDGE_STEP, 0],
  [NUDGE_SELECTION_RIGHT]: [NUDGE_STEP, 0],
  [NUDGE_SELECTION_UP]: [0, -NUDGE_STEP],
  [NUDGE_SELECTION_DOWN]: [0, NUDGE_STEP],
  [NUDGE_SELECTION_LEFT_FAR]: [-NUDGE_STEP_FAR, 0],
  [NUDGE_SELECTION_RIGHT_FAR]: [NUDGE_STEP_FAR, 0],
  [NUDGE_SELECTION_UP_FAR]: [0, -NUDGE_STEP_FAR],
  [NUDGE_SELECTION_DOWN_FAR]: [0, NUDGE_STEP_FAR],
};

const NONE: readonly Binding[] = [];

/** The arrows' overrides while the selection can be moved; the frame stepper keeps them otherwise. */
export function selectionNudgeBindings(document: AnnotationDocument, selection: Selection, readOnly: boolean): readonly Binding[] {
  return !readOnly && selectionTransforms(document, selection).translate ? SELECTION_NUDGE_BINDINGS : NONE;
}

/**
 * Answer a nudge row: `true` claims the key. A nudge that moves nothing (the
 * frame edge, or a gesture in flight) is still claimed, so an arrow meant to
 * move a shape never steps the frame instead.
 */
export function runSelectionNudge(store: AnnotatorStore, name: string, held: boolean): boolean {
  const delta = NUDGES[name];
  if (delta === undefined) return false;
  if (held) return true;
  const command = nudgeCommand(store.document, store.selection, delta[0], delta[1]);
  if (command !== null) store.execute(command);
  return true;
}

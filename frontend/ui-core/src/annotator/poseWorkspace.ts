/**
 * The page's half of pose editing: which person and joint are selected, which
 * joint the keypoints tool places next, and the pose document's own undo, redo
 * and delete.
 *
 * The rules are core's (`poseEditability`, the joint commands); this hook holds
 * the host's state, says why the tool cannot place, and answers the pose rows
 * of the keyboard. The pose document lives in the frame session beside the
 * scene's, with its own history: while poses have the keyboard (the tool in
 * hand, or a pose selected) `mod+z`, `mod+shift+z`, `Delete` and the joint keys
 * act on poses (`POSE_BINDINGS`), and the arrows nudge a selected joint.
 *
 * Placing walks the class's skeleton in its declared order. A press places the
 * joint in hand and moves on to the next unlabeled one; skipping leaves a joint
 * explicitly unlabeled. Nothing reorders a slot or reads order from anything
 * but the schema.
 */

import { useCallback, useMemo, useState } from "react";
import {
  DELETE_POSE,
  FINISH_POSE,
  NEW_POSE,
  NEXT_JOINT,
  NUDGE_JOINT_DOWN,
  NUDGE_JOINT_DOWN_FAR,
  NUDGE_JOINT_LEFT,
  NUDGE_JOINT_LEFT_FAR,
  NUDGE_JOINT_RIGHT,
  NUDGE_JOINT_RIGHT_FAR,
  NUDGE_JOINT_UP,
  NUDGE_JOINT_UP_FAR,
  POSE_BINDINGS,
  POSE_ESCAPE,
  POSE_NUDGE_BINDINGS,
  POSE_REDO,
  POSE_UNDO,
  PREV_JOINT,
  SKIP_JOINT,
  TOGGLE_OCCLUDED,
  VERTEX_VISIBILITY,
  classOfPose,
  drawableGeometries,
  isJointPlaced,
  jointState,
  newPoseCommand,
  nextUnplacedJoint,
  nudgeJointCommand,
  placeJointCommand,
  placedJointCount,
  poseEditability,
  posesInOrder,
  randomUuid,
  removePoseAnnotationsCommand,
  setJointVisibilityCommand,
  stepJoint,
  type AnnotatorStore,
  type Binding,
  type Point,
  type PoseAnnotation,
  type PoseDocument,
  type PoseEditResult,
  type Tool,
  type VertexVisibility,
} from "@visionset/annotator";
import { useAnnotatorSnapshot, type PoseCanvasLayer, type PoseSelection } from "@visionset/annotator/react";

const NO_BINDINGS: readonly Binding[] = [];
const NUDGE_STEP = 1;
const NUDGE_FAR = 10;

const NUDGES: Readonly<Record<string, Point>> = {
  [NUDGE_JOINT_LEFT]: [-NUDGE_STEP, 0],
  [NUDGE_JOINT_RIGHT]: [NUDGE_STEP, 0],
  [NUDGE_JOINT_UP]: [0, -NUDGE_STEP],
  [NUDGE_JOINT_DOWN]: [0, NUDGE_STEP],
  [NUDGE_JOINT_LEFT_FAR]: [-NUDGE_FAR, 0],
  [NUDGE_JOINT_RIGHT_FAR]: [NUDGE_FAR, 0],
  [NUDGE_JOINT_UP_FAR]: [0, -NUDGE_FAR],
  [NUDGE_JOINT_DOWN_FAR]: [0, NUDGE_FAR],
};

/** One joint as the inspector lists it. */
export interface JointRow {
  readonly slot: number;
  readonly name: string;
  readonly state: VertexVisibility;
}

/** One pose as the panel and the inspector speak of it. */
export interface PoseRow {
  readonly annotation: PoseAnnotation;
  /** Its place in draw order, from 1. */
  readonly number: number;
  /** Joints with a position. */
  readonly placed: number;
  /** The joints in the skeleton's order, or `null` when the class names none to list them by. */
  readonly joints: readonly JointRow[] | null;
  /** Why this pose cannot be corrected here, or `null` when it can. */
  readonly locked: string | null;
  /** A model's or an import's pose: one a person reviews. */
  readonly reviewable: boolean;
}

/** The joint the keypoints tool places next. */
export interface PlacingJoint {
  readonly id: string;
  readonly slot: number;
}

export interface PoseWorkspace {
  readonly store: AnnotatorStore<PoseDocument>;
  /** The committed pose document, one identity per change: what a save plans and an autosave keys on. */
  readonly snapshotDocument: PoseDocument;
  readonly snapshotPreview: boolean;
  readonly rows: readonly PoseRow[];
  readonly selected: PoseRow | null;
  /** The selected joint's slot, or `null` for the person as a whole. */
  readonly selectedSlot: number | null;
  readonly select: (selection: PoseSelection | null) => void;
  /** The keypoints tool is in hand. */
  readonly placingTool: boolean;
  /** The joint the next press places, or `null` when it starts a new person. */
  readonly placing: PlacingJoint | null;
  /** The name of the joint the next press places, or `null` where it cannot place. */
  readonly nextJointName: string | null;
  /** Why the tool cannot place with the class in hand, or `null`. */
  readonly toolBlocked: string | null;
  readonly refusal: string | null;
  readonly dismissRefusal: () => void;
  /** Place the selected (or next) joint at `at`, or start a new person there. */
  readonly place: (at: Point) => void;
  readonly skipJoint: () => void;
  readonly finishPlacing: () => void;
  /** Place this joint of this pose with the next press; `false`, with a refusal said, where it cannot be. */
  readonly placeJointNext: (id: string, slot: number) => boolean;
  readonly setVisibility: (id: string, slot: number, state: VertexVisibility) => void;
  readonly stepSelectedJoint: (step: 1 | -1) => void;
  readonly undo: () => void;
  readonly redo: () => void;
  readonly canUndo: boolean;
  readonly canRedo: boolean;
  readonly undoLabel: string | null;
  readonly redoLabel: string | null;
  readonly remove: (ids: readonly string[]) => void;
  /** Keep `kept` of the poses to review and delete the rest of them, as one undo step. */
  readonly keepOnly: (kept: ReadonlySet<string>) => void;
  readonly bindings: readonly Binding[];
  readonly hostAction: (name: string) => boolean;
  readonly canvas: PoseCanvasLayer;
}

export interface PoseWorkspaceInput {
  readonly store: AnnotatorStore<PoseDocument> | null;
  readonly tool: Tool;
  readonly activeClass: string | null;
  readonly readOnly: boolean;
  readonly hiddenIds: ReadonlySet<string>;
  /** Whether the scene has shapes selected: selecting one lets go of the pose. */
  readonly sceneSelected: boolean;
  /** A suggestion session is live: Enter and Escape stay its accept and discard. */
  readonly suggesting?: boolean;
}

function rowsOf(document: PoseDocument): readonly PoseRow[] {
  return posesInOrder(document).map((annotation, index) => {
    const declared = classOfPose(document, annotation.label_class);
    const verdict = poseEditability(declared, document.asset, annotation.geometry);
    const names = declared.keypoints?.names ?? null;
    return {
      annotation,
      number: index + 1,
      placed: placedJointCount(annotation.geometry),
      joints:
        names === null || names.length !== annotation.geometry.points.length
          ? null
          : names.map((name, slot) => ({ slot, name, state: jointState(annotation.geometry, slot) })),
      locked: verdict.editable ? null : verdict.message,
      reviewable: annotation.provenance !== "human",
    };
  });
}

/**
 * The selected row. A selection that undo took away, the scene's selection
 * replaced, or another tool superseded, is let go of.
 */
function useHeldPoseSelection(
  rows: readonly PoseRow[],
  selection: PoseSelection | null,
  setSelection: (selection: PoseSelection | null) => void,
  sceneSelected: boolean,
  poseTool: boolean,
): PoseRow | null {
  if (selection === null) return null;
  const selected = rows.find((row) => row.annotation.id === selection.id) ?? null;
  if (selected === null || sceneSelected || !poseTool) setSelection(null);
  return selected;
}

/** The joint in hand. Placing ends with the tool put down, the class switched, or the pose gone. */
function useHeldPlacing(
  placing: PlacingJoint | null,
  setPlacing: (placing: PlacingJoint | null) => void,
  document: PoseDocument | null,
  placingTool: boolean,
  activeClass: string | null,
): void {
  if (placing === null) return;
  const pose = document?.annotations.get(placing.id);
  if (!placingTool || pose === undefined || pose.label_class !== activeClass) setPlacing(null);
}

interface PoseKeyboardInput {
  readonly document: PoseDocument | null;
  readonly readOnly: boolean;
  readonly placingTool: boolean;
  readonly poseTool: boolean;
  readonly selected: PoseRow | null;
  readonly selectedSlot: number | null;
  readonly placing: PlacingJoint | null;
  readonly suggesting: boolean;
}

function usePoseBindings({
  document,
  readOnly,
  placingTool,
  poseTool,
  selected,
  selectedSlot,
  placing,
  suggesting,
}: PoseKeyboardInput): readonly Binding[] {
  const jointSelected =
    selected !== null && selectedSlot !== null && isJointPlaced(selected.annotation.geometry, selectedSlot) && selected.locked === null;
  const keyed = document !== null && !readOnly && (placingTool || (selected !== null && poseTool));
  // Enter and Escape are claimed only while there is something of the pose's to
  // finish or let go of, so a polygon's close and a suggestion's discard keep them.
  const finishes = placing !== null && !suggesting;
  const escapes = (placing !== null || selected !== null) && !suggesting;
  return useMemo(() => {
    if (!keyed) return NO_BINDINGS;
    const own = POSE_BINDINGS.filter(
      ({ action }) =>
        action?.kind !== "host" ||
        (action.name !== FINISH_POSE && action.name !== POSE_ESCAPE) ||
        (action.name === FINISH_POSE ? finishes : escapes),
    );
    return jointSelected ? [...own, ...POSE_NUDGE_BINDINGS] : own;
  }, [keyed, jointSelected, finishes, escapes]);
}

export function usePoseWorkspace({
  store,
  tool,
  activeClass,
  readOnly,
  hiddenIds,
  sceneSelected,
  suggesting = false,
}: PoseWorkspaceInput): PoseWorkspace | null {
  const snapshot = useAnnotatorSnapshot(store);
  const [selection, setSelection] = useState<PoseSelection | null>(null);
  const [placing, setPlacing] = useState<PlacingJoint | null>(null);
  const [refusal, setRefusal] = useState<string | null>(null);
  const document = snapshot?.document ?? null;

  const rows = useMemo(() => (document === null ? [] : rowsOf(document)), [document]);
  const placingTool = tool === "keypoints" && !readOnly && document !== null;
  // Only these tools act on a pose; reaching for any other puts the pose down.
  const poseTool = tool === "keypoints" || tool === "select";
  const selected = useHeldPoseSelection(rows, selection, setSelection, sceneSelected, poseTool);
  useHeldPlacing(placing, setPlacing, document, placingTool, activeClass);

  const toolBlocked = useMemo(() => {
    if (!placingTool || document === null || activeClass === null) return null;
    const verdict = poseEditability(classOfPose(document, activeClass), document.asset);
    if (verdict.editable) return null;
    // Only creating is refused: a joint of a pose already placed can still be placed.
    if (verdict.reason === "required-attribute" && placing !== null) return null;
    return verdict.message;
  }, [placingTool, document, activeClass, placing]);

  const run = useCallback(
    (result: PoseEditResult): boolean => {
      if (store === null) return false;
      if (result.kind === "refused") {
        setRefusal(result.message);
        return false;
      }
      if (result.kind === "unchanged") return false;
      store.execute(result.command);
      setRefusal(null);
      return true;
    },
    [store],
  );

  const select = useCallback((next: PoseSelection | null) => {
    setSelection(next);
    setPlacing((now) => (now !== null && now.id !== next?.id ? null : now));
  }, []);

  const place = useCallback(
    (at: Point) => {
      if (store === null || readOnly || activeClass === null) return;
      const now = store.document;
      if (placing !== null && now.annotations.has(placing.id)) {
        if (!run(placeJointCommand(now, placing.id, placing.slot, at))) return;
        const after = store.document.annotations.get(placing.id);
        const next = after === undefined ? null : nextUnplacedJoint(after.geometry, placing.slot);
        setSelection({ id: placing.id, slot: placing.slot });
        setPlacing(next === null ? null : { id: placing.id, slot: next });
        return;
      }
      const result = newPoseCommand(now, activeClass, at, randomUuid);
      if (!run(result) || result.kind !== "command") return;
      const created = store.document.annotations.get(result.id);
      setSelection({ id: result.id, slot: 0 });
      const next = created === undefined ? null : nextUnplacedJoint(created.geometry, 0);
      setPlacing(next === null ? null : { id: result.id, slot: next });
    },
    [store, readOnly, activeClass, placing, run],
  );

  const skipJoint = useCallback(() => {
    if (store === null || placing === null) return;
    const pose = store.document.annotations.get(placing.id);
    const next = pose === undefined ? null : nextUnplacedJoint(pose.geometry, placing.slot);
    setPlacing(next === null ? null : { id: placing.id, slot: next });
  }, [store, placing]);

  const finishPlacing = useCallback(() => setPlacing(null), []);

  // Set even before the tool is in hand: a host arms the pose's class in the
  // same event, and `useHeldPlacing` drops it if the tool never arrives.
  const placeJointNext = useCallback(
    (id: string, slot: number): boolean => {
      setSelection({ id, slot });
      if (readOnly || document === null) return false;
      const pose = document.annotations.get(id);
      if (pose === undefined) return false;
      if (!drawableGeometries(classOfPose(document, pose.label_class)).includes("keypoints")) {
        setRefusal(`${pose.label_class} does not offer the keypoints tool, so a joint cannot be placed here.`);
        return false;
      }
      setPlacing({ id, slot });
      return true;
    },
    [readOnly, document],
  );

  const setVisibility = useCallback(
    (id: string, slot: number, state: VertexVisibility) => {
      if (store === null || readOnly) return;
      run(setJointVisibilityCommand(store.document, id, slot, state));
    },
    [store, readOnly, run],
  );

  const stepSelectedJoint = useCallback(
    (step: 1 | -1) => {
      if (selected === null) return;
      const slot = stepJoint(selected.annotation.geometry.points.length, selection?.slot ?? null, step);
      if (slot === null) return;
      setSelection({ id: selected.annotation.id, slot });
      // With the tool in hand, landing on an unlabeled joint makes it the one the next press places.
      if (placingTool && !isJointPlaced(selected.annotation.geometry, slot)) setPlacing({ id: selected.annotation.id, slot });
      else setPlacing((now) => (now === null ? null : now.id === selected.annotation.id && placingTool ? now : null));
    },
    [selected, selection, placingTool],
  );

  const undo = useCallback(() => {
    if (store === null || readOnly) return;
    store.undo();
  }, [store, readOnly]);
  const redo = useCallback(() => {
    if (store === null || readOnly) return;
    store.redo();
  }, [store, readOnly]);

  const remove = useCallback(
    (ids: readonly string[]) => {
      if (store === null || readOnly) return;
      const present = ids.filter((id) => store.document.annotations.has(id));
      if (present.length === 0) return;
      store.execute(removePoseAnnotationsCommand(present));
    },
    [store, readOnly],
  );

  const keepOnly = useCallback(
    (kept: ReadonlySet<string>) => {
      remove(rows.filter((row) => row.reviewable && !kept.has(row.annotation.id)).map((row) => row.annotation.id));
    },
    [remove, rows],
  );

  const selectedSlot = selected === null ? null : (selection?.slot ?? null);
  const bindings = usePoseBindings({ document, readOnly, placingTool, poseTool, selected, selectedSlot, placing, suggesting });

  const hostAction = useCallback(
    (name: string): boolean => {
      if (store === null || document === null) return false;
      if (name === POSE_UNDO) {
        undo();
        return true;
      }
      if (name === POSE_REDO) {
        redo();
        return true;
      }
      if (name === DELETE_POSE) {
        if (selected !== null) remove([selected.annotation.id]);
        return true;
      }
      if (name === NEXT_JOINT || name === PREV_JOINT) {
        stepSelectedJoint(name === NEXT_JOINT ? 1 : -1);
        return selected !== null;
      }
      if (name === SKIP_JOINT) {
        if (placing !== null) {
          skipJoint();
          return true;
        }
        if (selected !== null && selectedSlot !== null) {
          setVisibility(selected.annotation.id, selectedSlot, VERTEX_VISIBILITY.UNLABELED);
          return true;
        }
        return false;
      }
      if (name === TOGGLE_OCCLUDED) {
        if (selected === null || selectedSlot === null) return false;
        const state = jointState(selected.annotation.geometry, selectedSlot);
        if (state === VERTEX_VISIBILITY.UNLABELED) {
          setRefusal(`${selected.joints?.[selectedSlot]?.name ?? "This joint"} is unlabeled; place it on the image first.`);
          return true;
        }
        setVisibility(
          selected.annotation.id,
          selectedSlot,
          state === VERTEX_VISIBILITY.OCCLUDED ? VERTEX_VISIBILITY.VISIBLE : VERTEX_VISIBILITY.OCCLUDED,
        );
        return true;
      }
      if (name === NEW_POSE) {
        if (!placingTool) return false;
        setPlacing(null);
        setSelection(null);
        return true;
      }
      if (name === FINISH_POSE) {
        if (placing === null) return false;
        setPlacing(null);
        return true;
      }
      if (name === POSE_ESCAPE) {
        if (placing !== null) {
          setPlacing(null);
          return true;
        }
        if (selection !== null) {
          setSelection(null);
          return true;
        }
        return false;
      }
      const delta = NUDGES[name];
      if (delta !== undefined) {
        if (selected === null || selectedSlot === null) return false;
        run(nudgeJointCommand(store.document, selected.annotation.id, selectedSlot, delta));
        return true;
      }
      return false;
    },
    [store, document, undo, redo, remove, selected, selectedSlot, selection, placing, placingTool, skipJoint, setVisibility, stepSelectedJoint, run],
  );

  const nextJointName = useMemo(() => {
    if (!placingTool || toolBlocked !== null || document === null) return null;
    if (placing !== null) {
      const pose = document.annotations.get(placing.id);
      if (pose === undefined) return null;
      return classOfPose(document, pose.label_class).keypoints?.names[placing.slot] ?? null;
    }
    if (activeClass === null) return null;
    const first = classOfPose(document, activeClass).keypoints?.names[0];
    return first === undefined ? null : `${first} — new person`;
  }, [placingTool, toolBlocked, document, placing, activeClass]);

  const canvas = useMemo(
    (): PoseCanvasLayer | null =>
      store === null
        ? null
        : {
            store,
            selected: selection,
            onSelect: select,
            hiddenIds,
            onPlace: placingTool && toolBlocked === null ? place : null,
            placingName: nextJointName,
            placing: placing !== null,
            onRefused: setRefusal,
          },
    [store, selection, select, hiddenIds, placingTool, toolBlocked, place, nextJointName, placing],
  );

  if (store === null || snapshot === null || canvas === null) return null;
  return {
    store,
    snapshotDocument: snapshot.document,
    snapshotPreview: snapshot.preview !== null,
    rows,
    selected,
    selectedSlot,
    select,
    placingTool,
    placing,
    nextJointName,
    toolBlocked,
    refusal,
    dismissRefusal: () => setRefusal(null),
    place,
    skipJoint,
    finishPlacing,
    placeJointNext,
    setVisibility,
    stepSelectedJoint,
    undo,
    redo,
    canUndo: !readOnly && snapshot.canUndo,
    canRedo: !readOnly && snapshot.canRedo,
    undoLabel: snapshot.undoLabel,
    redoLabel: snapshot.redoLabel,
    remove,
    keepOnly,
    bindings,
    hostAction,
    canvas,
  };
}

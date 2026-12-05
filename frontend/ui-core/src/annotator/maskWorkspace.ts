/**
 * The page's half of mask editing: which mask is selected, the brush in hand,
 * the overlay's opacity, and the mask document's own undo, redo and delete.
 *
 * The rules are core's (`maskEditability`, `beginMaskBrush`, the commands);
 * this hook holds the host's state, says why the brush cannot paint, and
 * answers the brush's host rows. The mask document lives in the frame session
 * beside the scene's, so its history is separate from the shapes': while masks
 * have the keyboard (the brush in hand, or a mask selected) `mod+z`,
 * `mod+shift+z` and `Delete` act on masks (`MASK_BINDINGS`).
 */

import { useCallback, useMemo, useState } from "react";
import {
  DELETE_MASK,
  MASK_BINDINGS,
  MASK_REDO,
  MASK_UNDO,
  NEW_MASK,
  TOGGLE_ERASER,
  COARSER_SUGGESTION,
  FINER_SUGGESTION,
  MaskEncodingError,
  indexMask,
  isMaskEmpty,
  maskEditability,
  masksInDrawOrder,
  removeMaskAnnotationsCommand,
  stepBrushDiameter,
  type AnnotatorStore,
  type Binding,
  type MaskAnnotation,
  type MaskDocument,
  type MaskEditingMode,
  type PaintMode,
  type Tool,
} from "@visionset/annotator";
import { useAnnotatorSnapshot, type MaskCanvasLayer } from "@visionset/annotator/react";

import { MASK_BRUSH_PREF, MASK_EXCLUSIVE_PREF, MASK_OPACITY_PREF, readPref, writePref } from "../data/prefs";

export const DEFAULT_BRUSH_DIAMETER = 24;
export const DEFAULT_MASK_OPACITY = 0.45;

const NO_BINDINGS: readonly Binding[] = [];

function areaOf(annotation: MaskAnnotation): number | null {
  try {
    return indexMask(annotation.geometry).area;
  } catch (error) {
    if (error instanceof MaskEncodingError) return null;
    throw error;
  }
}

function emptyOf(annotation: MaskAnnotation): boolean {
  try {
    return isMaskEmpty(annotation.geometry);
  } catch (error) {
    if (error instanceof MaskEncodingError) return false;
    throw error;
  }
}

function readNumber(key: string, fallback: number, min: number, max: number): number {
  const stored = Number(readPref(key));
  return readPref(key) !== null && Number.isFinite(stored) ? Math.min(max, Math.max(min, stored)) : fallback;
}

/** One mask as the panel and the inspector speak of it. */
export interface MaskRow {
  readonly annotation: MaskAnnotation;
  /** Its place in draw order, from 1. */
  readonly number: number;
  readonly empty: boolean;
  /** Lit pixels, or `null` when its counts do not decode. */
  readonly area: number | null;
  /** Why this mask cannot be repainted here, or `null` when it can. */
  readonly locked: string | null;
  /** A model's or an import's mask: one a person reviews. */
  readonly reviewable: boolean;
}

/**
 * The selected row. A selection that undo or a rebuild took away is let go of;
 * so is one the scene's selection replaced.
 */
function useHeldSelection(
  rows: readonly MaskRow[],
  selectedId: string | null,
  setSelectedId: (id: string | null) => void,
  sceneSelected: boolean,
): MaskRow | null {
  const selected = rows.find((row) => row.annotation.id === selectedId) ?? null;
  if (selectedId !== null && (selected === null || sceneSelected)) setSelectedId(null);
  return selected;
}

export interface MaskWorkspace {
  readonly store: AnnotatorStore<MaskDocument>;
  /** The committed mask document, one identity per change: what a save plans and an autosave keys on. */
  readonly snapshotDocument: MaskDocument;
  /** Whether the store is previewing a change that is not committed. */
  readonly snapshotPreview: boolean;
  readonly rows: readonly MaskRow[];
  readonly selected: MaskRow | null;
  readonly select: (id: string | null) => void;
  readonly mode: PaintMode;
  readonly setMode: (mode: PaintMode) => void;
  readonly diameter: number;
  readonly setDiameter: (diameter: number) => void;
  readonly opacity: number;
  readonly setOpacity: (opacity: number) => void;
  /** Whether painting takes pixels from every other mask (semantic ownership). */
  readonly exclusive: boolean;
  readonly setExclusive: (exclusive: boolean) => void;
  readonly ownership: MaskEditingMode;
  /** The brush is the tool in hand. */
  readonly brushing: boolean;
  /** Why the brush cannot paint with the class in hand, or `null`. */
  readonly brushBlocked: string | null;
  /** The last refusal a press or a stroke met, until the next stroke lands. */
  readonly refusal: string | null;
  readonly dismissRefusal: () => void;
  readonly undo: () => void;
  readonly redo: () => void;
  readonly canUndo: boolean;
  readonly canRedo: boolean;
  readonly undoLabel: string | null;
  readonly redoLabel: string | null;
  readonly remove: (ids: readonly string[]) => void;
  /** Keep `kept` of the masks to review and delete the rest of them, as one undo step. */
  readonly keepOnly: (kept: ReadonlySet<string>) => void;
  /** The overrides the canvas and the help sheet resolve keys with right now. */
  readonly bindings: readonly Binding[];
  /** The brush's host rows; `false` lets the key fall through. */
  readonly hostAction: (name: string, suggestionSteps: boolean) => boolean;
  readonly canvas: MaskCanvasLayer;
}

export interface MaskWorkspaceInput {
  readonly store: AnnotatorStore<MaskDocument> | null;
  readonly tool: Tool;
  readonly activeClass: string | null;
  readonly readOnly: boolean;
  readonly hiddenIds: ReadonlySet<string>;
  /** Whether the scene has shapes selected: selecting one lets go of the mask. */
  readonly sceneSelected: boolean;
}

export function useMaskWorkspace({
  store,
  tool,
  activeClass,
  readOnly,
  hiddenIds,
  sceneSelected,
}: MaskWorkspaceInput): MaskWorkspace | null {
  const snapshot = useAnnotatorSnapshot(store);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [mode, setMode] = useState<PaintMode>("add");
  const [diameter, setDiameterState] = useState(() => readNumber(MASK_BRUSH_PREF, DEFAULT_BRUSH_DIAMETER, 1, 1024));
  const [opacity, setOpacityState] = useState(() => readNumber(MASK_OPACITY_PREF, DEFAULT_MASK_OPACITY, 0.05, 1));
  const [exclusive, setExclusiveState] = useState(() => readPref(MASK_EXCLUSIVE_PREF) === "true");
  const [refusal, setRefusal] = useState<string | null>(null);

  const setDiameter = useCallback((next: number) => {
    const clamped = Math.min(1024, Math.max(1, Math.round(Number.isFinite(next) ? next : DEFAULT_BRUSH_DIAMETER)));
    setDiameterState(clamped);
    writePref(MASK_BRUSH_PREF, String(clamped));
  }, []);
  const setOpacity = useCallback((next: number) => {
    const clamped = Math.min(1, Math.max(0.05, Number.isFinite(next) ? next : DEFAULT_MASK_OPACITY));
    setOpacityState(clamped);
    writePref(MASK_OPACITY_PREF, String(clamped));
  }, []);
  const setExclusive = useCallback((next: boolean) => {
    setExclusiveState(next);
    writePref(MASK_EXCLUSIVE_PREF, String(next));
  }, []);

  const ownership: MaskEditingMode = exclusive ? "semantic" : "instance";
  const document = snapshot?.document ?? null;

  const rows = useMemo((): readonly MaskRow[] => {
    if (document === null) return [];
    return masksInDrawOrder(document).map((annotation, index) => {
      const declared = document.schema.classes.find((one) => one.name === annotation.label_class) ?? {
        name: annotation.label_class,
        geometries: [],
        color: null,
        attributes: [],
      };
      const verdict = maskEditability(declared, ownership, document.asset, annotation.geometry);
      return {
        annotation,
        number: index + 1,
        empty: emptyOf(annotation),
        area: areaOf(annotation),
        locked: verdict.editable ? null : verdict.message,
        reviewable: annotation.provenance !== "human",
      };
    });
  }, [document, ownership]);

  const selected = useHeldSelection(rows, selectedId, setSelectedId, sceneSelected);

  const brushing = tool === "mask" && !readOnly && document !== null;
  const brushBlocked = useMemo(() => {
    if (!brushing || document === null || activeClass === null) return null;
    const declared = document.schema.classes.find((one) => one.name === activeClass);
    if (declared === undefined) return null;
    const verdict = maskEditability(declared, ownership, document.asset);
    if (verdict.editable) return null;
    // Only creating is refused: the selected mask of the class, or an erase,
    // still paints a mask that already exists.
    if (verdict.reason === "required-attribute") {
      const paintsSelected =
        selectedId !== null &&
        !hiddenIds.has(selectedId) &&
        document.annotations.get(selectedId)?.label_class === activeClass;
      if (mode === "erase" || paintsSelected) return null;
    }
    return verdict.message;
  }, [brushing, document, activeClass, ownership, mode, selectedId, hiddenIds]);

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
      store.execute(removeMaskAnnotationsCommand(present));
    },
    [store, readOnly],
  );

  const keepOnly = useCallback(
    (kept: ReadonlySet<string>) => {
      remove(rows.filter((row) => row.reviewable && !kept.has(row.annotation.id)).map((row) => row.annotation.id));
    },
    [remove, rows],
  );

  const keyed = document !== null && !readOnly && (tool === "mask" || selectedId !== null);
  const bindings = keyed ? MASK_BINDINGS : NO_BINDINGS;

  const hostAction = useCallback(
    (name: string, suggestionSteps: boolean): boolean => {
      if (document === null) return false;
      if (name === MASK_UNDO) {
        undo();
        return true;
      }
      if (name === MASK_REDO) {
        redo();
        return true;
      }
      if (name === DELETE_MASK) {
        if (selectedId !== null) remove([selectedId]);
        return true;
      }
      if (!brushing) return false;
      if (name === TOGGLE_ERASER) {
        setMode((now) => (now === "add" ? "erase" : "add"));
        return true;
      }
      if (name === NEW_MASK) {
        setSelectedId(null);
        return true;
      }
      if (!suggestionSteps && (name === COARSER_SUGGESTION || name === FINER_SUGGESTION)) {
        setDiameter(stepBrushDiameter(diameter, name === FINER_SUGGESTION ? 1 : -1));
        return true;
      }
      return false;
    },
    [document, undo, redo, remove, selectedId, brushing, setDiameter, diameter],
  );

  const canvas = useMemo(
    (): MaskCanvasLayer | null =>
      store === null
        ? null
        : {
            store,
            selectedId,
            onSelect: setSelectedId,
            hiddenIds,
            opacity,
            brush: brushing && brushBlocked === null ? { mode, diameter, ownership } : null,
            onRefused: (refused) => setRefusal(refused.message),
            onPainted: (changed, created) => {
              setRefusal(null);
              if (created && changed[0] !== undefined) setSelectedId(changed[0]);
            },
          },
    [store, selectedId, hiddenIds, opacity, brushing, brushBlocked, mode, diameter, ownership],
  );

  if (store === null || snapshot === null || canvas === null) return null;
  return {
    store,
    snapshotDocument: snapshot.document,
    snapshotPreview: snapshot.preview !== null,
    rows,
    selected,
    select: setSelectedId,
    mode,
    setMode,
    diameter,
    setDiameter,
    opacity,
    setOpacity,
    exclusive,
    setExclusive,
    ownership,
    brushing,
    brushBlocked,
    refusal,
    dismissRefusal: () => setRefusal(null),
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

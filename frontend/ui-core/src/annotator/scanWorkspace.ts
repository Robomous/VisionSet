/**
 * The scan editor on the annotation page: the scan's own store beside the image
 * store, the rail's tools — Orbit, the view mode, and Select, Cuboid and 3D
 * polyline, which edit — the classes the drawing tools draw as, and the save plan
 * for the scan's 3D labels.
 *
 * On the annotation page the store is the frame's (`FrameSession`), built once
 * and kept across autosaves, and the plan is read against the session's record
 * of the server and the ids it minted. Without a session — a test, a host with
 * no autosave — the hook builds its own store per asset and rebuilds it on
 * `loaded`, so a save lands the server's ids and the history starts again. Editing is derived,
 * never mirrored: it is any tool but Orbit, on a scan that can be edited. A scan
 * whose source declares no frame, or a frame that turns read-only under somebody,
 * falls back to Orbit on the render that learns it.
 */

import {
  AnnotatorStore,
  documentCommand,
  removeScanAnnotations,
  replaceScanAnnotation,
  scanDocumentFromWire,
  scanEditability,
  type AnnotationSchema,
  type GeometryType,
  type LabelClass,
  type PointSample,
  type ScanAnnotation,
  type ScanDocument,
  type ScanEditability,
  type ScanTool,
  type StoreSnapshot,
} from "@visionset/annotator";
import { useAnnotatorSnapshot, useScanEditor, type ScanEditor } from "@visionset/annotator/react";
import { useCallback, useMemo, useState } from "react";

import { useSource } from "../screens/queries";
import { planScanSave, type SavePlan, type WireAnnotation } from "./jobQueries";

export interface ScanWorkspaceAsset {
  readonly id: string;
  readonly modality: "image" | "point_cloud";
  readonly source_id: string | null;
}

/** Orbit is the view mode — a left drag orbits; the others hand the left button to the editor. */
export type ScanToolKind = "orbit" | "select" | "cuboid" | "polyline";
export type ScanDrawKind = Exclude<ScanToolKind, "orbit" | "select">;

export interface ScanWorkspace {
  readonly store: AnnotatorStore<ScanDocument>;
  readonly snapshot: StoreSnapshot<ScanDocument>;
  readonly editability: ScanEditability;
  /** Whether the source has answered; until then nothing is said about the frame. */
  readonly frameKnown: boolean;
  /** Why the editing tools cannot be used, or `null` when they can. */
  readonly editBlocked: string | null;
  /** Any tool but Orbit, on a scan that can be edited. */
  readonly editing: boolean;
  /** The tool in hand: Orbit wherever the editing tools are blocked. */
  readonly toolKind: ScanToolKind;
  readonly setToolKind: (tool: ScanToolKind) => void;
  /** Arm the drawing tool a class is drawn with, drawing that class. */
  readonly armClass: (labelClass: string) => void;
  /** The class the armed drawing tool draws, or `null` with Orbit or Select. */
  readonly drawClass: string | null;
  /** Move a label to another class, as one undo step. */
  readonly reassign: (id: string, labelClass: string) => void;
  /** The classes a cuboid may be drawn as: those that declare `cuboid_3d`. */
  readonly cuboidClasses: readonly LabelClass[];
  readonly cuboidClass: string | null;
  readonly setCuboidClass: (labelClass: string) => void;
  /** The classes a polyline may be drawn as: those that declare `polyline_3d`. */
  readonly polylineClasses: readonly LabelClass[];
  readonly polylineClass: string | null;
  readonly setPolylineClass: (labelClass: string) => void;
  /** Why each drawing tool cannot draw, or `null` when it can. */
  readonly toolBlocked: Readonly<Record<ScanDrawKind, string | null>>;
  /** Why the picked drawing tool cannot draw; `null` when it can, or when Select is picked. */
  readonly drawBlocked: string | null;
  readonly groundHeight: number;
  readonly setGroundHeight: (height: number) => void;
  /** The loaded points a polyline vertex snaps its height to. */
  readonly setPoints: (points: PointSample | null) => void;
  readonly editor: ScanEditor;
  readonly plan: SavePlan<ScanAnnotation>;
  /** Delete through the command log, so the panel's delete undoes like the keyboard's. */
  readonly remove: (ids: readonly string[]) => void;
  /**
   * The scan's one undo and redo, for the island and the keys alike: a draft
   * being drawn steps back and keeps the history, a drag is discarded first.
   */
  readonly undo: () => void;
  readonly redo: () => void;
  readonly canUndo: boolean;
  readonly canRedo: boolean;
  readonly undoLabel: string | null;
  readonly redoLabel: string | null;
  /** A gesture is under way — a draft, or a drag the store previews — so nothing should be saved or read in yet. */
  readonly busy: boolean;
}

const EMPTY_PLAN: SavePlan<ScanAnnotation> = { created: [], updated: [], deleted: [] };

export const FRAME_UNDECLARED_REASON =
  "This scan's source declares no frame, so its labels cannot be edited. Declare the frame on the source to edit them.";
export const READ_ONLY_REASON = "This scan is open for viewing only, so its labels cannot be edited.";
export const SOURCE_LOADING_REASON = "Reading this scan's source for its frame — the editing tools open once it answers.";
export const SOURCE_FAILED_REASON =
  "This scan's source could not be read, so its frame is unknown and its labels cannot be edited until it is.";
export const NO_CUBOID_CLASS_REASON = "No class in this schema accepts a 3D cuboid.";
export const NO_POLYLINE_CLASS_REASON = "No class in this schema accepts a 3D polyline.";

const NO_CLASSES: readonly LabelClass[] = [];

/**
 * The schema a scan's classes region and digits read: only the classes a scan
 * can draw — a 3D cuboid or a 3D polyline — in their authored order, so digit N
 * arms the Nth of them, the way it arms the Nth drawable class on a picture.
 */
export function scanSchemaOf(schema: AnnotationSchema): AnnotationSchema {
  return { ...schema, classes: schema.classes.filter((one) => one.geometries.includes("cuboid_3d") || one.geometries.includes("polyline_3d")) };
}

/** The classes declaring `geometry`, and the one a tool draws as: the pick while it is declared, else the first. */
function useDrawClass(
  store: AnnotatorStore<ScanDocument> | null,
  geometry: GeometryType,
): { classes: readonly LabelClass[]; labelClass: string | null; setLabelClass: (labelClass: string) => void } {
  const classes = useMemo(
    () => (store === null ? NO_CLASSES : store.document.schema.classes.filter((declared) => declared.geometries.includes(geometry))),
    [store, geometry],
  );
  const [picked, setLabelClass] = useState<string | null>(null);
  const labelClass = picked !== null && classes.some((one) => one.name === picked) ? picked : (classes[0]?.name ?? null);
  return { classes, labelClass, setLabelClass };
}

/** The frame's scan store and its record of the server, when a `FrameSession` holds them. */
export interface ScanSession {
  readonly store: AnnotatorStore<ScanDocument>;
  readonly server: readonly WireAnnotation[];
  readonly minted: ReadonlyMap<string, string>;
}

export function useScanWorkspace({
  asset,
  schema,
  loaded,
  readOnly,
  session,
}: {
  readonly asset: ScanWorkspaceAsset;
  /** The pinned schema as the wire sent it; the store parses it. */
  readonly schema: unknown;
  readonly loaded: readonly WireAnnotation[];
  readonly readOnly: boolean;
  /** The page's frame session; absent, the hook keeps its own store. */
  readonly session?: ScanSession | null;
}): ScanWorkspace | null {
  const isScan = asset.modality === "point_cloud";
  const held = session?.store ?? null;
  const own = useMemo(
    () =>
      isScan && session === undefined
        ? new AnnotatorStore<ScanDocument>(
            scanDocumentFromWire({
              asset: { id: asset.id, width: 0, height: 0, modality: "point_cloud" },
              schema,
              annotations: loaded,
            }),
          )
        : null,
    [isScan, session, asset.id, schema, loaded],
  );
  const store = isScan ? (held ?? own) : null;
  const snapshot = useAnnotatorSnapshot(store);

  const source = useSource(isScan ? (asset.source_id ?? undefined) : undefined);
  const frameKnown = asset.source_id === null || source.data !== undefined;
  const sourceFailed = !frameKnown && source.isError;
  const declaredFrame = source.data?.frame;
  const editability = useMemo<ScanEditability>(
    () =>
      store === null
        ? { editable: false, reason: "not-a-scan" }
        : scanEditability(store.document.asset, declaredFrame),
    [store, declaredFrame],
  );

  const editBlocked = readOnly
    ? READ_ONLY_REASON
    : sourceFailed
      ? SOURCE_FAILED_REASON
      : !frameKnown
        ? SOURCE_LOADING_REASON
        : editability.editable
          ? null
          : FRAME_UNDECLARED_REASON;

  const cuboid = useDrawClass(store, "cuboid_3d");
  const polyline = useDrawClass(store, "polyline_3d");
  const toolBlocked = useMemo<Record<ScanDrawKind, string | null>>(
    () => ({
      cuboid: cuboid.labelClass === null ? NO_CUBOID_CLASS_REASON : null,
      polyline: polyline.labelClass === null ? NO_POLYLINE_CLASS_REASON : null,
    }),
    [cuboid.labelClass, polyline.labelClass],
  );
  // The view mode by default: a scan opens to be looked at, a left drag orbiting it.
  const [pickedTool, setToolKind] = useState<ScanToolKind>("orbit");
  const writable = editBlocked === null && editability.editable;
  const drawBlocked = pickedTool === "cuboid" || pickedTool === "polyline" ? toolBlocked[pickedTool] : null;
  const toolKind: ScanToolKind = !writable ? "orbit" : drawBlocked === null ? pickedTool : "select";
  const editing = toolKind !== "orbit";
  const drawClass = toolKind === "cuboid" ? cuboid.labelClass : toolKind === "polyline" ? polyline.labelClass : null;
  const tool = useMemo<ScanTool>(
    () =>
      (toolKind === "cuboid" || toolKind === "polyline") && drawClass !== null
        ? { kind: toolKind, labelClass: drawClass }
        : { kind: "select" },
    [toolKind, drawClass],
  );
  const { setLabelClass: setCuboidClass } = cuboid;
  const { setLabelClass: setPolylineClass } = polyline;
  const armClass = useCallback(
    (labelClass: string): void => {
      const declared = store?.document.schema.classes.find((one) => one.name === labelClass);
      if (declared === undefined) return;
      if (declared.geometries.includes("cuboid_3d")) {
        setCuboidClass(labelClass);
        setToolKind("cuboid");
      } else if (declared.geometries.includes("polyline_3d")) {
        setPolylineClass(labelClass);
        setToolKind("polyline");
      }
    },
    [store, setCuboidClass, setPolylineClass],
  );

  const [groundHeight, setGroundHeight] = useState(0);
  const [points, setPoints] = useState<PointSample | null>(null);
  const editor = useScanEditor({
    store,
    frame: editability.editable ? editability.frame : null,
    groundHeight,
    points,
    tool,
    enabled: editing,
  });

  const server = session?.server ?? loaded;
  const minted = session?.minted;
  const plan = useMemo(
    () => (snapshot === null ? EMPTY_PLAN : planScanSave(snapshot.document, server, minted)),
    [snapshot, server, minted],
  );

  const reassign = useCallback(
    (id: string, labelClass: string): void => {
      const annotation = store?.document.annotations.get(id);
      // The same class is the identity, and an identity command still drops a staged drag.
      if (store === null || annotation === undefined || annotation.label_class === labelClass) return;
      store.execute(
        documentCommand<ScanDocument>(`change class to ${labelClass}`, (document) => {
          const now = document.annotations.get(id);
          return now === undefined ? document : replaceScanAnnotation(document, { ...now, label_class: labelClass });
        }),
      );
    },
    [store],
  );

  const remove = useCallback(
    (ids: readonly string[]): void => {
      if (store === null) return;
      const present = ids.filter((id) => store.document.annotations.has(id));
      if (present.length === 0) return;
      store.execute(documentCommand<ScanDocument>("delete", (document) => removeScanAnnotations(document, present)));
    },
    [store],
  );

  if (store === null || snapshot === null) return null;
  const { drafting } = editor;
  return {
    store,
    snapshot,
    editability,
    frameKnown,
    editBlocked,
    editing,
    toolKind,
    setToolKind,
    armClass,
    drawClass,
    reassign,
    cuboidClasses: cuboid.classes,
    cuboidClass: cuboid.labelClass,
    setCuboidClass: cuboid.setLabelClass,
    polylineClasses: polyline.classes,
    polylineClass: polyline.labelClass,
    setPolylineClass: polyline.setLabelClass,
    toolBlocked,
    drawBlocked,
    groundHeight,
    setGroundHeight,
    setPoints,
    editor,
    plan,
    remove,
    undo: editor.undo,
    redo: editor.redo,
    canUndo: drafting || snapshot.canUndo,
    canRedo: !drafting && snapshot.canRedo,
    undoLabel: drafting ? null : snapshot.undoLabel,
    redoLabel: drafting ? null : snapshot.redoLabel,
    busy: editor.state.type !== "idle" || snapshot.preview !== null,
  };
}

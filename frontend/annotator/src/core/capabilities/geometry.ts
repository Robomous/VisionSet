/**
 * What this editor can do with each geometry, as one table.
 *
 * The kernel's `GeometryType` names nine shapes and the editor treats them very
 * differently: five live in the scene and are drawn and edited, one is drawn
 * read-only over it, three are carried past it and sent back untouched. That
 * split used to be implied by scattered `switch`es and comments; here it is
 * data, and `geometry.test.ts` ties it to the tool list and to the scene's
 * own list of drawn types so a tool cannot exist without a row or the reverse.
 *
 * Two things are kept out on purpose. **Model availability** is not a
 * parameter anywhere: what an editor can author is a property of the editor, not
 * of which model is connected. And the task table below is advisory — the kernel
 * stays the authority on what a schema may declare and what an annotation may
 * carry.
 */

import type { GeometryType, LabelClass } from "../types";

/**
 * Where a geometry lives in this editor.
 *
 * - `scene`: in `AnnotationDocument`, hit-tested, selectable, undoable.
 * - `overlay`: drawn read-only over the scene, never in the document.
 * - `layer`: in a document of its own beside the scene (`MaskDocument`,
 *   `PoseDocument`), with its own history; selectable and edited by its own tool.
 * - `carried`: kept by the host beside the document and sent back unchanged.
 */
export type Residence = "scene" | "layer" | "overlay" | "carried";

/** How an annotation of this geometry comes to exist in the editor. */
export type CreateMode = "tool" | "tag" | "none";

export interface GeometryCapability {
  readonly residence: Residence;
  /** Whether this editor draws it. */
  readonly display: boolean;
  /** Whether a pointer can select it. */
  readonly select: boolean;
  readonly create: CreateMode;
  readonly edit: "full" | "none";
  /** Whether a reviewer sees it in this editor. */
  readonly review: boolean;
  /**
   * `authored`: the editor produces and changes it. `roundtrip`: the editor
   * only preserves what arrived.
   */
  readonly persist: "authored" | "roundtrip";
}

const SCENE_SHAPE: GeometryCapability = {
  residence: "scene",
  display: true,
  select: true,
  create: "tool",
  edit: "full",
  review: true,
  persist: "authored",
};

const CARRIED: GeometryCapability = {
  residence: "carried",
  display: false,
  select: false,
  create: "none",
  edit: "none",
  review: false,
  persist: "roundtrip",
};

export const GEOMETRY_CAPABILITIES: Readonly<Record<GeometryType, GeometryCapability>> = {
  bbox: SCENE_SHAPE,
  obb: SCENE_SHAPE,
  polygon: SCENE_SHAPE,
  polyline: SCENE_SHAPE,
  classification_tag: { ...SCENE_SHAPE, create: "tag" },
  keypoints: { ...SCENE_SHAPE, residence: "layer" },
  mask: { ...SCENE_SHAPE, residence: "layer" },
  polyline_3d: CARRIED,
  cuboid_3d: CARRIED,
};

/**
 * The precision edits a scene geometry offers beside the pointer: typed values,
 * nudge and multi-selection translation, stepped rotation, polygon vertex work,
 * simplification, split and merge. Lane vertex work is `laneCommands`', not here.
 */
export const PRECISION_EDIT_NAMES = [
  "translate",
  "numeric",
  "rotate-step",
  "vertices",
  "simplify",
  "split",
  "merge",
] as const;

export type PrecisionEdit = (typeof PRECISION_EDIT_NAMES)[number];

export const PRECISION_EDITS: Readonly<Record<GeometryType, readonly PrecisionEdit[]>> = {
  bbox: ["translate", "numeric"],
  obb: ["translate", "numeric", "rotate-step"],
  polygon: ["translate", "vertices", "simplify", "split", "merge"],
  polyline: ["translate"],
  classification_tag: [],
  keypoints: [],
  mask: [],
  polyline_3d: [],
  cuboid_3d: [],
};

export function offersPrecisionEdit(type: GeometryType, edit: PrecisionEdit): boolean {
  return PRECISION_EDITS[type].includes(edit);
}

/** Labeling tasks, as the vocabulary a person uses rather than a gesture or a shape. */
export const ANNOTATION_TASK_NAMES = [
  "detection",
  "oriented_detection",
  "instance_segmentation",
  "semantic_segmentation",
  "pose",
  "lane",
  "classification",
] as const;

export type AnnotationTask = (typeof ANNOTATION_TASK_NAMES)[number];

/** The geometries each task admits. Advisory: the kernel validates, this only informs. */
export const ANNOTATION_TASKS: Readonly<Record<AnnotationTask, readonly GeometryType[]>> = {
  detection: ["bbox"],
  oriented_detection: ["obb"],
  instance_segmentation: ["polygon", "mask"],
  semantic_segmentation: ["mask"],
  pose: ["bbox", "keypoints"],
  lane: ["polyline"],
  classification: ["classification_tag"],
};

export interface ClassCapabilities {
  /** The class's declared geometries with their capability, in declared order. */
  readonly geometries: readonly (GeometryCapability & { readonly type: GeometryType })[];
  /** Declared geometries this editor can create: by tool or as a tag. */
  readonly authorable: readonly GeometryType[];
  /** Declared geometries this editor cannot create. They survive a save but are not made here. */
  readonly carriedOnly: readonly GeometryType[];
}

export function capabilitiesForClass(labelClass: LabelClass): ClassCapabilities {
  const declared = labelClass.geometries.filter((type) => type in GEOMETRY_CAPABILITIES);
  const geometries = declared.map((type) => ({ type, ...GEOMETRY_CAPABILITIES[type] }));
  return {
    geometries,
    authorable: geometries.filter((g) => g.create !== "none").map((g) => g.type),
    carriedOnly: geometries.filter((g) => g.create === "none").map((g) => g.type),
  };
}

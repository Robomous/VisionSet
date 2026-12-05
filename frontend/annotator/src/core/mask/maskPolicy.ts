/**
 * Whether this editor will paint a mask, and how ownership of a pixel works.
 *
 * - `instance`: masks are independent and may overlap; a stroke changes one mask.
 * - `semantic`: a pixel belongs to at most one mask; painting takes the pixels
 *   from every other mask on the asset, in the same undo step. Erasing only
 *   clears, it gives nothing back.
 * - `panoptic`: refused. Thing/stuff ownership is not decided yet, and
 *   this editor does not invent it.
 *
 * Advisory, like the capability table: the kernel stays the authority.
 */

import type { AnnotationTask } from "../capabilities/geometry";
import type { AssetDescriptor, LabelClass, MaskGeometry } from "../types";
import { MaskEncodingError, decodeMaskCounts } from "./rle";

export type MaskEditingMode = "instance" | "semantic" | "panoptic";

export type MaskRefusal =
  | "class-has-no-mask"
  | "panoptic-unsupported"
  | "not-an-image"
  | "size-mismatch"
  | "unreadable-mask";

export type MaskEditability =
  | { readonly editable: true }
  | { readonly editable: false; readonly reason: MaskRefusal; readonly message: string };

const EDITABLE: MaskEditability = { editable: true };

/** The ownership a task implies, or `null` for a task that has no mask. */
export function maskModeForTask(task: AnnotationTask): MaskEditingMode | null {
  if (task === "instance_segmentation") return "instance";
  if (task === "semantic_segmentation") return "semantic";
  return null;
}

function refuse(reason: MaskRefusal, message: string): MaskEditability {
  return { editable: false, reason, message };
}

/**
 * Whether a mask of `labelClass` may be created or painted on `asset` under
 * `mode`. Given an existing `geometry`, also whether that mask is one this
 * editor can repaint without loss: its size must be the asset's, and its counts
 * must decode.
 */
export function maskEditability(
  labelClass: LabelClass,
  mode: MaskEditingMode,
  asset: AssetDescriptor,
  geometry?: MaskGeometry,
): MaskEditability {
  if (mode === "panoptic") {
    return refuse("panoptic-unsupported", "Panoptic masks cannot be edited here yet; they are kept as they are.");
  }
  if (!labelClass.geometries.includes("mask")) {
    return refuse("class-has-no-mask", `The class "${labelClass.name}" does not accept masks.`);
  }
  if (asset.modality === "point_cloud" || !(asset.width >= 1 && asset.height >= 1)) {
    return refuse("not-an-image", "Masks are painted on images only.");
  }
  if (geometry === undefined) return EDITABLE;
  const [height, width] = geometry.size;
  if (height !== asset.height || width !== asset.width) {
    return refuse(
      "size-mismatch",
      `This mask is ${width}×${height} and the image is ${asset.width}×${asset.height}; it is kept as it is.`,
    );
  }
  try {
    decodeMaskCounts(geometry.counts, height, width);
  } catch (error) {
    if (error instanceof MaskEncodingError) {
      return refuse("unreadable-mask", "This mask's data cannot be read; it is kept as it is.");
    }
    throw error;
  }
  return EDITABLE;
}

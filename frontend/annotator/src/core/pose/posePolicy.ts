/**
 * Whether this editor will place or correct a pose, and why not.
 *
 * A pose is authored only against a class whose pinned schema declares a named
 * skeleton (`LabelClass.keypoints`): the names fix the slot count and say which
 * joint each slot is. Without one there is nothing to place in order, and an
 * annotation whose slot count is not the spec's cannot be corrected without
 * guessing which joint is which, so it is kept exactly as stored.
 *
 * Advisory, like the capability table: the kernel stays the authority.
 */

import type { AssetDescriptor, KeypointSpec, KeypointsGeometry, LabelClass } from "../types";

export type PoseRefusal =
  | "class-has-no-keypoints"
  | "class-has-no-skeleton"
  | "not-an-image"
  | "slot-count-mismatch"
  | "required-attribute";

export type PoseEditability =
  | { readonly editable: true; readonly spec: KeypointSpec }
  | { readonly editable: false; readonly reason: PoseRefusal; readonly message: string };

function refuse(reason: PoseRefusal, message: string): PoseEditability {
  return { editable: false, reason, message };
}

/**
 * Whether a pose of `labelClass` may be created on `asset`, or, given an
 * existing `geometry`, whether that pose can be corrected joint by joint.
 */
export function poseEditability(
  labelClass: LabelClass,
  asset: AssetDescriptor,
  geometry?: KeypointsGeometry,
): PoseEditability {
  if (!labelClass.geometries.includes("keypoints")) {
    return refuse("class-has-no-keypoints", `The class "${labelClass.name}" does not accept keypoints.`);
  }
  const spec = labelClass.keypoints ?? null;
  if (spec === null || spec.names.length === 0) {
    return refuse(
      "class-has-no-skeleton",
      `The class "${labelClass.name}" declares no named keypoints in this schema version, so there is no joint order to place. Add the keypoint names to the class in the schema first.`,
    );
  }
  if (asset.modality === "point_cloud" || !(asset.width >= 1 && asset.height >= 1)) {
    return refuse("not-an-image", "Poses are placed on images only.");
  }
  if (geometry === undefined) {
    const unset = labelClass.attributes.find((attribute) => attribute.required && attribute.default === null);
    if (unset !== undefined) {
      return refuse(
        "required-attribute",
        `The class "${labelClass.name}" requires the attribute "${unset.name}", which has no default and cannot be set while placing joints, so a new pose cannot be created.`,
      );
    }
    return { editable: true, spec };
  }
  if (geometry.points.length !== spec.names.length) {
    return refuse(
      "slot-count-mismatch",
      `This pose has ${geometry.points.length} points and the class's skeleton names ${spec.names.length} joints, so which point is which joint is unknown; it is kept as it is.`,
    );
  }
  return { editable: true, spec };
}

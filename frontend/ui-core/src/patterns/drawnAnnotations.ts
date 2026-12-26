/** Which stored annotations a static picture can draw, and how each is read. */

import { keypointLabels, parseGeometry, parseStoredGeometry, type Geometry, type KeypointsGeometry } from "@visionset/annotator";

import type { WireAnnotation } from "../annotator/jobQueries";

/** How many of these `AnnotationLayer` leaves out: whole-image tags, masks, 3D shapes, unreadable ones. */
export function undrawnCount(annotations: readonly WireAnnotation[]): number {
  const poses = new Set(keypointLabels(keypointsOf(annotations), []).flatMap((one) => (one.points.length > 0 ? [one.id] : [])));
  return annotations.filter((one) => !poses.has(one.id) && (geometryOf(one)?.type ?? "classification_tag") === "classification_tag").length;
}

/** The keypoints annotations, each read strictly; a malformed one is left out rather than failing the page. */
export function keypointsOf(
  annotations: readonly WireAnnotation[],
): { readonly id: string; readonly label_class: string; readonly geometry: KeypointsGeometry }[] {
  return annotations.flatMap((annotation) => {
    if ((annotation.geometry as { readonly type?: unknown } | null)?.type !== "keypoints") return [];
    try {
      const geometry = parseStoredGeometry(annotation.geometry);
      return geometry.type === "keypoints" ? [{ id: annotation.id, label_class: annotation.label_class, geometry }] : [];
    } catch {
      return [];
    }
  });
}

/** `null` for a geometry the engine does not draw — a stored shape is never a reason to fail the page. */
export function geometryOf(annotation: WireAnnotation): Geometry | null {
  try {
    return parseGeometry(annotation.geometry);
  } catch {
    return null;
  }
}

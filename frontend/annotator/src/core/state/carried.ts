/**
 * The annotations the scene does not hold, kept apart so a save can return them whole.
 *
 * `documentFromWire` drops what the image editor cannot hold, so a host keeps
 * the other half itself. These are the two operations it needs on that half,
 * pure, and neither reads a geometry: a carried annotation goes back out as the
 * same object it came in as.
 */

import { isDrawnAnnotation, type Annotation, type StoredAnnotation } from "../types";
import type { AnnotationDocument } from "./document";

export interface PartitionedAnnotations {
  readonly drawn: readonly Annotation[];
  readonly carried: readonly StoredAnnotation[];
}

/** Split parsed annotations into what the scene holds and what it carries past. Order is kept in each. */
export function partitionStored(stored: readonly StoredAnnotation[]): PartitionedAnnotations {
  const drawn: Annotation[] = [];
  const carried: StoredAnnotation[] = [];
  for (const annotation of stored) {
    if (isDrawnAnnotation(annotation)) drawn.push(annotation);
    else carried.push(annotation);
  }
  return { drawn, carried };
}

/** The document's annotations in draw order, then the carried ones, untouched. */
export function mergeCarried(
  document: AnnotationDocument,
  carried: readonly StoredAnnotation[],
): readonly StoredAnnotation[] {
  return [...document.annotations.values(), ...carried];
}

/**
 * The ids a host loaded that a save must delete: gone from the document and not
 * carried. A carried annotation is never in the document, so comparing against
 * the document alone would report every one of them.
 */
export function deletedIds(
  loadedIds: Iterable<string>,
  document: AnnotationDocument,
  carried: readonly StoredAnnotation[],
): readonly string[] {
  const kept = new Set(carried.map((annotation) => annotation.id));
  return [...loadedIds].filter((id) => !document.annotations.has(id) && !kept.has(id));
}

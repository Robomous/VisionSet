/**
 * The raster masks of one image, as a document of their own.
 *
 * A sibling of `AnnotationDocument`, for the scan editor's reason: `Geometry`
 * stays the five vector shapes the scene draws, and a mask is edited here, by
 * `AnnotatorStore<MaskDocument>` and its own `CommandLog`. A host keeps the two
 * documents side by side; their annotations are disjoint by geometry type.
 *
 * Draw order is insertion order, as in the scene: the last mask is on top.
 */

import { DocumentError } from "../state/document";
import type { Command } from "../state/commandLog";
import {
  isMaskAnnotation,
  type AnnotationSchema,
  type AssetDescriptor,
  type MaskAnnotation,
  type StoredAnnotation,
} from "../types";
import { parseAnnotations, parseAssetDescriptor, parseSchema } from "../wire";
import { maskAuthoring } from "../capabilities/authoring";

export { isMaskAnnotation, type MaskAnnotation };

export interface MaskDocument {
  readonly asset: AssetDescriptor;
  readonly schema: AnnotationSchema;
  readonly annotations: ReadonlyMap<string, MaskAnnotation>;
}

function requireOwnAsset(asset: AssetDescriptor, annotation: MaskAnnotation, what: string): void {
  if (annotation.asset_id !== asset.id) {
    throw new DocumentError(
      `cannot ${what} annotation ${annotation.id}: it belongs to asset ${annotation.asset_id}, and this document holds ${asset.id}`,
    );
  }
}

export function createMaskDocument(
  asset: AssetDescriptor,
  schema: AnnotationSchema,
  annotations: Iterable<MaskAnnotation> = [],
): MaskDocument {
  const byId = new Map<string, MaskAnnotation>();
  for (const annotation of annotations) {
    requireOwnAsset(asset, annotation, "load");
    if (byId.has(annotation.id)) throw new DocumentError(`two annotations share the id ${annotation.id}`);
    byId.set(annotation.id, annotation);
  }
  return { asset, schema, annotations: byId };
}

export function maskDocumentFromWire(payload: {
  readonly asset: unknown;
  readonly schema: unknown;
  readonly annotations: unknown;
}): MaskDocument {
  return createMaskDocument(
    parseAssetDescriptor(payload.asset),
    parseSchema(payload.schema),
    parseAnnotations(payload.annotations).filter(isMaskAnnotation),
  );
}

/**
 * Split a carried ledger into the masks a `MaskDocument` takes over and what
 * stays carried. A host that edits masks loads the first into the document;
 * for a save it passes the document's current masks plus `carried` wherever
 * `mergeCarried` and `deletedIds` take a carried list, so a mask removed in
 * the editor reads as deleted and every other carried annotation is untouched.
 */
export function partitionMasks(stored: readonly StoredAnnotation[]): {
  readonly masks: readonly MaskAnnotation[];
  readonly carried: readonly StoredAnnotation[];
} {
  const masks: MaskAnnotation[] = [];
  const carried: StoredAnnotation[] = [];
  for (const annotation of stored) {
    if (isMaskAnnotation(annotation)) masks.push(annotation);
    else carried.push(annotation);
  }
  return { masks, carried };
}

export function masksInDrawOrder(document: MaskDocument): readonly MaskAnnotation[] {
  return [...document.annotations.values()];
}

export function addMaskAnnotation(document: MaskDocument, annotation: MaskAnnotation): MaskDocument {
  requireOwnAsset(document.asset, annotation, "add");
  if (document.annotations.has(annotation.id)) {
    throw new DocumentError(`annotation ${annotation.id} is already in this document`);
  }
  const byId = new Map(document.annotations);
  byId.set(annotation.id, annotation);
  return { ...document, annotations: byId };
}

/** Replace several masks at once, each keeping its place. All or nothing. */
export function replaceMaskAnnotations(
  document: MaskDocument,
  annotations: Iterable<MaskAnnotation>,
): MaskDocument {
  const wanted = [...annotations];
  for (const annotation of wanted) {
    requireOwnAsset(document.asset, annotation, "replace");
    if (!document.annotations.has(annotation.id)) {
      throw new DocumentError(`no annotation ${annotation.id} in this document`);
    }
  }
  if (wanted.length === 0) return document;
  const byId = new Map(document.annotations);
  for (const annotation of wanted) byId.set(annotation.id, annotation);
  return { ...document, annotations: byId };
}

export function removeMaskAnnotations(document: MaskDocument, ids: Iterable<string>): MaskDocument {
  const wanted = new Set(ids);
  const missing = [...wanted].filter((id) => !document.annotations.has(id));
  if (missing.length > 0) {
    throw new DocumentError(`no annotation ${missing.join(", ")} in this document, so nothing was removed`);
  }
  if (wanted.size === 0) return document;
  const byId = new Map(document.annotations);
  for (const id of wanted) byId.delete(id);
  return { ...document, annotations: byId };
}

export function addMaskAnnotationCommand(annotation: MaskAnnotation): Command<MaskDocument> {
  return {
    label: `add ${annotation.label_class} mask`,
    cost: maskAuthoring.cost(annotation.geometry),
    apply: (document) => addMaskAnnotation(document, annotation),
  };
}

export function removeMaskAnnotationsCommand(ids: Iterable<string>): Command<MaskDocument> {
  const wanted = [...ids];
  return {
    label: wanted.length === 1 ? "delete mask" : `delete ${wanted.length} masks`,
    apply: (document) => removeMaskAnnotations(document, wanted),
  };
}

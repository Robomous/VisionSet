/**
 * The keypoint (pose) annotations of one image, as a document of their own.
 *
 * A sibling of `AnnotationDocument` for the mask document's reason: `Geometry`
 * stays the vector shapes the scene draws, and a pose is edited here, by
 * `AnnotatorStore<PoseDocument>` and its own `CommandLog`. A host keeps the
 * documents side by side; their annotations are disjoint by geometry type.
 *
 * A pose's joints are its `points`, in the order the class's `KeypointSpec`
 * names them. Nothing here sorts, merges, drops or reorders a slot: the index
 * is the joint's identity, so left stays left.
 */

import { DocumentError } from "../state/document";
import type { Command } from "../state/commandLog";
import { keypointsAuthoring } from "../capabilities/authoring";
import {
  isPoseAnnotation,
  type AnnotationSchema,
  type AssetDescriptor,
  type PoseAnnotation,
  type StoredAnnotation,
} from "../types";
import { parseAnnotations, parseAssetDescriptor, parseSchema } from "../wire";

export { isPoseAnnotation, type PoseAnnotation };

export interface PoseDocument {
  readonly asset: AssetDescriptor;
  readonly schema: AnnotationSchema;
  readonly annotations: ReadonlyMap<string, PoseAnnotation>;
}

function requireOwnAsset(asset: AssetDescriptor, annotation: PoseAnnotation, what: string): void {
  if (annotation.asset_id !== asset.id) {
    throw new DocumentError(
      `cannot ${what} annotation ${annotation.id}: it belongs to asset ${annotation.asset_id}, and this document holds ${asset.id}`,
    );
  }
}

export function createPoseDocument(
  asset: AssetDescriptor,
  schema: AnnotationSchema,
  annotations: Iterable<PoseAnnotation> = [],
): PoseDocument {
  const byId = new Map<string, PoseAnnotation>();
  for (const annotation of annotations) {
    requireOwnAsset(asset, annotation, "load");
    if (byId.has(annotation.id)) throw new DocumentError(`two annotations share the id ${annotation.id}`);
    byId.set(annotation.id, annotation);
  }
  return { asset, schema, annotations: byId };
}

export function poseDocumentFromWire(payload: {
  readonly asset: unknown;
  readonly schema: unknown;
  readonly annotations: unknown;
}): PoseDocument {
  return createPoseDocument(
    parseAssetDescriptor(payload.asset),
    parseSchema(payload.schema),
    parseAnnotations(payload.annotations).filter(isPoseAnnotation),
  );
}

/** Split a carried ledger into the poses a `PoseDocument` takes over and what stays carried. */
export function partitionPoses(stored: readonly StoredAnnotation[]): {
  readonly poses: readonly PoseAnnotation[];
  readonly carried: readonly StoredAnnotation[];
} {
  const poses: PoseAnnotation[] = [];
  const carried: StoredAnnotation[] = [];
  for (const annotation of stored) {
    if (isPoseAnnotation(annotation)) poses.push(annotation);
    else carried.push(annotation);
  }
  return { poses, carried };
}

/** The poses in insertion order: the last one is drawn on top and hit first. */
export function posesInOrder(document: PoseDocument): readonly PoseAnnotation[] {
  return [...document.annotations.values()];
}

export function addPoseAnnotation(document: PoseDocument, annotation: PoseAnnotation): PoseDocument {
  requireOwnAsset(document.asset, annotation, "add");
  if (document.annotations.has(annotation.id)) {
    throw new DocumentError(`annotation ${annotation.id} is already in this document`);
  }
  const byId = new Map(document.annotations);
  byId.set(annotation.id, annotation);
  return { ...document, annotations: byId };
}

/** Replace one pose, keeping its place. */
export function replacePoseAnnotation(document: PoseDocument, annotation: PoseAnnotation): PoseDocument {
  requireOwnAsset(document.asset, annotation, "replace");
  const before = document.annotations.get(annotation.id);
  if (before === undefined) throw new DocumentError(`no annotation ${annotation.id} in this document`);
  if (before === annotation) return document;
  const byId = new Map(document.annotations);
  byId.set(annotation.id, annotation);
  return { ...document, annotations: byId };
}

export function removePoseAnnotations(document: PoseDocument, ids: Iterable<string>): PoseDocument {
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

export function addPoseAnnotationCommand(annotation: PoseAnnotation): Command<PoseDocument> {
  return {
    label: `add ${annotation.label_class} pose`,
    cost: keypointsAuthoring.cost(annotation.geometry),
    apply: (document) => addPoseAnnotation(document, annotation),
  };
}

export function removePoseAnnotationsCommand(ids: Iterable<string>): Command<PoseDocument> {
  const wanted = [...ids];
  return {
    label: wanted.length === 1 ? "delete pose" : `delete ${wanted.length} poses`,
    apply: (document) => removePoseAnnotations(document, wanted),
  };
}

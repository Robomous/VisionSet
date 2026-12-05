/**
 * Creating and painting masks, as commands on a {@link MaskDocument}.
 *
 * ## One stroke, one command
 *
 * A stroke paints into a private copy of the mask while the pointer moves;
 * nothing reaches the document until `commit`, which re-encodes and answers one
 * command. The command replaces whole annotations, so the history keeps counts
 * strings, never rasters, and its `cost` is the counts characters it adds — what
 * `CommandLogOptions.maxCost` bounds. `cancel` leaves no trace.
 *
 * ## Ownership
 *
 * Under `semantic` ownership an added pixel is taken from every other mask on
 * the asset in the same command, so one undo restores all of them. Under
 * `instance` masks overlap freely. `panoptic` is refused by `maskEditability`.
 *
 * ## An emptied mask is kept
 *
 * Erasing every pixel leaves the annotation in place with an empty mask
 * (`isMaskEmpty`). It is never deleted implicitly: removing it is the person's
 * explicit `removeMaskAnnotationsCommand`, and a host should say it is empty.
 */

import type { Extent } from "../capabilities/authoring";
import type { IdFactory } from "../ids";
import { defaultAttributesOf } from "../interaction/draft";
import type { Command } from "../state/commandLog";
import { DocumentError } from "../state/document";
import type { LabelClass, MaskGeometry, Point } from "../types";
import type { BinaryMask } from "./binaryMask";
import { indexMask } from "./maskHit";
import {
  addMaskAnnotationCommand,
  replaceMaskAnnotations,
  type MaskAnnotation,
  type MaskDocument,
} from "./maskDocument";
import { maskEditability, type MaskEditingMode, type MaskRefusal } from "./maskPolicy";
import { brushDiameter, paintMask, paintPolygon, paintSegment, unionExtent, type PaintMode } from "./paint";
import { MaskEncodingError, decodeMask, emptyMaskGeometry, encodeMask } from "./rle";

export type MaskEditRefusal = MaskRefusal | "unknown-annotation" | "too-complex";

export interface MaskEditRefused {
  readonly kind: "refused";
  readonly reason: MaskEditRefusal;
  readonly message: string;
}

export type MaskEditResult =
  | { readonly kind: "command"; readonly command: Command<MaskDocument>; readonly changed: readonly string[] }
  | { readonly kind: "unchanged" }
  | MaskEditRefused;

function refused(reason: MaskEditRefusal, message: string): MaskEditRefused {
  return { kind: "refused", reason, message };
}

function classOf(document: MaskDocument, name: string): LabelClass {
  return (
    document.schema.classes.find((declared) => declared.name === name) ?? {
      name,
      geometries: [],
      color: null,
      attributes: [],
    }
  );
}

function editable(
  document: MaskDocument,
  labelClass: string,
  ownership: MaskEditingMode,
  geometry?: MaskGeometry,
): MaskEditRefused | null {
  const verdict = maskEditability(classOf(document, labelClass), ownership, document.asset, geometry);
  return verdict.editable ? null : refused(verdict.reason, verdict.message);
}

/**
 * A new, empty mask of the asset's size for `labelClass`, added as one command.
 * `mint` is called once, here, so redo restores the same id.
 */
export function newMaskCommand(
  document: MaskDocument,
  labelClass: string,
  ownership: MaskEditingMode,
  mint: IdFactory,
): MaskEditResult {
  const refusal = editable(document, labelClass, ownership);
  if (refusal) return refusal;
  const declared = classOf(document, labelClass);
  const annotation: MaskAnnotation = {
    id: mint(),
    asset_id: document.asset.id,
    label_class: labelClass,
    schema_version: document.schema.version,
    geometry: emptyMaskGeometry(document.asset.height, document.asset.width),
    attributes: defaultAttributesOf(declared),
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
  };
  return { kind: "command", command: addMaskAnnotationCommand(annotation), changed: [annotation.id] };
}

function clearWithin(target: BinaryMask, footprint: BinaryMask, area: Extent): boolean {
  let changed = false;
  const { width } = target;
  for (let y = area.y; y < area.y + area.height; y += 1) {
    for (let x = area.x; x < area.x + area.width; x += 1) {
      const pixel = y * width + x;
      if (footprint.mask[pixel] === 1 && target.mask[pixel] === 1) {
        target.mask[pixel] = 0;
        changed = true;
      }
    }
  }
  return changed;
}

function overlaps(a: Extent, b: Extent): boolean {
  return a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height;
}

/**
 * The command that sets `target`'s mask to `after`, and under semantic
 * ownership clears `footprint` from every other mask inside `dirty`.
 */
function editCommand(
  document: MaskDocument,
  target: MaskAnnotation,
  after: BinaryMask,
  footprint: BinaryMask | null,
  dirty: Extent,
  label: string,
): MaskEditResult {
  const losers: { readonly annotation: MaskAnnotation; readonly raster: BinaryMask }[] = [];
  if (footprint !== null) {
    for (const other of document.annotations.values()) {
      if (other.id === target.id) continue;
      const [height, width] = other.geometry.size;
      if (height !== after.height || width !== after.width) {
        return refused("size-mismatch", "Another mask on this image has a different size, so pixels cannot move between them.");
      }
      let raster: BinaryMask;
      try {
        const bounds = indexMask(other.geometry).bounds;
        if (bounds === null || !overlaps(bounds, dirty)) continue;
        raster = decodeMask(other.geometry);
      } catch (error) {
        if (error instanceof MaskEncodingError) {
          return refused("unreadable-mask", "Another mask on this image cannot be read, so pixels cannot move from it.");
        }
        throw error;
      }
      if (clearWithin(raster, footprint, dirty)) losers.push({ annotation: other, raster });
    }
  }
  const replacements: MaskAnnotation[] = [];
  try {
    replacements.push({ ...target, geometry: encodeMask(after) });
    for (const { annotation, raster } of losers) replacements.push({ ...annotation, geometry: encodeMask(raster) });
  } catch (error) {
    if (error instanceof MaskEncodingError) {
      return refused("too-complex", "This edit makes a mask too detailed to store; it was not applied.");
    }
    throw error;
  }
  const before = new Map(replacements.map((r) => [r.id, document.annotations.get(r.id)!.geometry]));
  const changed = replacements.filter((r) => r.geometry.counts !== before.get(r.id)!.counts);
  if (changed.length === 0) return { kind: "unchanged" };
  const command: Command<MaskDocument> = {
    label,
    cost: changed.reduce((sum, r) => sum + r.geometry.counts.length, 0),
    apply: (current) => {
      for (const r of changed) {
        if (current.annotations.get(r.id)?.geometry !== before.get(r.id)) {
          throw new DocumentError(`mask ${r.id} changed since this edit was made, so it was not applied`);
        }
      }
      return replaceMaskAnnotations(current, changed);
    },
  };
  return { kind: "command", command, changed: changed.map((r) => r.id) };
}

function targetOf(
  document: MaskDocument,
  id: string,
  ownership: MaskEditingMode,
): MaskAnnotation | MaskEditRefused {
  const target = document.annotations.get(id);
  if (target === undefined) return refused("unknown-annotation", `There is no mask ${id} on this image.`);
  return editable(document, target.label_class, ownership, target.geometry) ?? target;
}

/** A stroke in progress. Obtain one from {@link beginMaskStroke}. */
export class MaskStroke {
  private last: Point;
  private open = true;
  private changedArea: Extent | null = null;

  /** @internal */
  constructor(
    private readonly document: MaskDocument,
    private readonly target: MaskAnnotation,
    /** The mask as painted so far: what a preview draws. Owned by the stroke; read, never write. */
    readonly raster: BinaryMask,
    private readonly footprint: BinaryMask | null,
    readonly mode: PaintMode,
    readonly diameter: number,
    at: Point,
  ) {
    this.last = at;
    this.paint(at);
  }

  get annotationId(): string {
    return this.target.id;
  }

  /** Everything the stroke has changed in {@link raster} so far, or `null`. */
  get dirty(): Extent | null {
    return this.changedArea;
  }

  private paint(to: Point): Extent | null {
    const changed = paintSegment(this.raster, this.last, to, this.diameter, this.mode);
    if (this.footprint !== null) {
      const covered = paintSegment(this.footprint, this.last, to, this.diameter, "add");
      this.changedArea = unionExtent(this.changedArea, covered);
    }
    this.changedArea = unionExtent(this.changedArea, changed);
    if (Number.isFinite(to[0]) && Number.isFinite(to[1])) this.last = to;
    return changed;
  }

  /** Paint from the last point to `to`. Answers what changed in {@link raster}, for a partial repaint. */
  extend(to: Point): Extent | null {
    return this.open ? this.paint(to) : null;
  }

  /** End the stroke and answer its one command. A second call answers `unchanged`. */
  commit(): MaskEditResult {
    if (!this.open) return { kind: "unchanged" };
    this.open = false;
    if (this.changedArea === null) return { kind: "unchanged" };
    const what = this.mode === "add" ? "paint" : "erase";
    return editCommand(
      this.document,
      this.target,
      this.raster,
      this.footprint,
      this.changedArea,
      `${what} ${this.target.label_class} mask`,
    );
  }

  /** End the stroke with nothing recorded. */
  cancel(): void {
    this.open = false;
  }
}

export interface MaskStrokeOptions {
  readonly mode: PaintMode;
  /** In image pixels; clamped by `brushDiameter`. */
  readonly diameter: number;
  readonly ownership: MaskEditingMode;
}

/** Start painting mask `id` at `at`, or say why it cannot be painted. */
export function beginMaskStroke(
  document: MaskDocument,
  id: string,
  at: Point,
  options: MaskStrokeOptions,
): MaskStroke | MaskEditRefused {
  const target = targetOf(document, id, options.ownership);
  if ("kind" in target) return target;
  const raster = decodeMask(target.geometry);
  const semanticAdd = options.ownership === "semantic" && options.mode === "add";
  const footprint = semanticAdd
    ? { width: raster.width, height: raster.height, mask: new Uint8Array(raster.mask.length) }
    : null;
  return new MaskStroke(document, target, raster, footprint, options.mode, brushDiameter(options.diameter) ?? 1, at);
}

export type MaskRegion =
  | { readonly kind: "polygon"; readonly points: readonly Point[] }
  | { readonly kind: "mask"; readonly mask: BinaryMask };

/** Add or subtract a whole region from mask `id` as one command, with the stroke's ownership rules. */
export function maskRegionCommand(
  document: MaskDocument,
  id: string,
  region: MaskRegion,
  mode: PaintMode,
  ownership: MaskEditingMode,
): MaskEditResult {
  const target = targetOf(document, id, ownership);
  if ("kind" in target) return target;
  const raster = decodeMask(target.geometry);
  const footprint = { width: raster.width, height: raster.height, mask: new Uint8Array(raster.mask.length) };
  const covered =
    region.kind === "polygon"
      ? paintPolygon(footprint, region.points, "add")
      : paintMask(footprint, region.mask, "add");
  if (covered === null) return { kind: "unchanged" };
  paintMask(raster, footprint, mode);
  const steals = ownership === "semantic" && mode === "add";
  const label = `${mode === "add" ? "add to" : "subtract from"} ${target.label_class} mask`;
  return editCommand(document, target, raster, steals ? footprint : null, covered, label);
}

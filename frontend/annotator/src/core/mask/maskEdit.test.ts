import { describe, expect, it } from "vitest";

import { annotation as box, documentOf } from "../state/_sample";
import { deletedIds, mergeCarried } from "../state/carried";
import { CommandLog } from "../state/commandLog";
import { AnnotatorStore } from "../state/store";
import type { AnnotationSchema, AssetDescriptor, StoredAnnotation } from "../types";
import {
  createMaskDocument,
  partitionMasks,
  removeMaskAnnotationsCommand,
  type MaskAnnotation,
  type MaskDocument,
} from "./maskDocument";
import {
  beginMaskStroke,
  maskRegionCommand,
  newMaskCommand,
  type MaskEditResult,
  MaskStroke,
} from "./maskEdit";
import { maskEditability, maskModeForTask } from "./maskPolicy";
import { decodeMask, emptyMaskGeometry, encodeMask, isMaskEmpty } from "./rle";
import type { Command } from "../state/commandLog";
import { toAnnotationCreate, toAnnotationUpdate } from "../wire";

const ASSET: AssetDescriptor = { id: "asset-1", width: 20, height: 10 };
const SCHEMA: AnnotationSchema = {
  project_id: "p",
  version: 3,
  classes: [
    { name: "road", geometries: ["mask"], color: "#00ff00", attributes: [] },
    { name: "sky", geometries: ["mask", "polygon"], color: null, attributes: [
      { name: "clear", kind: "boolean", required: false, options: null, default: true },
    ] },
    { name: "sign", geometries: ["bbox"], color: null, attributes: [] },
  ],
  description: null,
  created_at: null,
  provenance: null,
};

function maskOf(id: string, labelClass: string, lit: (x: number, y: number) => boolean): MaskAnnotation {
  const mask = new Uint8Array(ASSET.width * ASSET.height);
  for (let y = 0; y < ASSET.height; y += 1)
    for (let x = 0; x < ASSET.width; x += 1) mask[y * ASSET.width + x] = lit(x, y) ? 1 : 0;
  return {
    ...box(id),
    label_class: labelClass,
    geometry: encodeMask({ width: ASSET.width, height: ASSET.height, mask }),
  };
}

function commandOf(result: MaskEditResult | MaskStroke): Command<MaskDocument> {
  const settled = result instanceof MaskStroke ? result.commit() : result;
  if (settled.kind !== "command") throw new Error(`expected a command, got ${JSON.stringify(settled)}`);
  return settled.command;
}

function strokeOf(
  document: MaskDocument,
  id: string,
  points: readonly (readonly [number, number])[],
  mode: "add" | "erase",
  ownership: "instance" | "semantic" = "instance",
): MaskStroke {
  const stroke = beginMaskStroke(document, id, points[0]!, { mode, diameter: 3, ownership });
  if (!(stroke instanceof MaskStroke)) throw new Error(stroke.message);
  for (const point of points.slice(1)) stroke.extend(point);
  return stroke;
}

function pixel(annotation: MaskAnnotation | undefined, x: number, y: number): number {
  const raster = decodeMask(annotation!.geometry);
  return raster.mask[y * raster.width + x]!;
}

describe("policy", () => {
  it("maps tasks to ownership and refuses panoptic and mask-less classes with a reason", () => {
    expect(maskModeForTask("instance_segmentation")).toBe("instance");
    expect(maskModeForTask("semantic_segmentation")).toBe("semantic");
    expect(maskModeForTask("detection")).toBeNull();
    const [road, , sign] = SCHEMA.classes;
    expect(maskEditability(road!, "semantic", ASSET)).toEqual({ editable: true });
    expect(maskEditability(road!, "panoptic", ASSET)).toMatchObject({ editable: false, reason: "panoptic-unsupported" });
    expect(maskEditability(sign!, "instance", ASSET)).toMatchObject({ reason: "class-has-no-mask" });
    expect(maskEditability(road!, "instance", ASSET, emptyMaskGeometry(5, 5))).toMatchObject({ reason: "size-mismatch" });
    expect(maskEditability(road!, "instance", ASSET, { type: "mask", size: [10, 20], counts: "!" })).toMatchObject({
      reason: "unreadable-mask",
    });
    expect(maskEditability(road!, "instance", { id: "s", width: 0, height: 0, modality: "point_cloud" })).toMatchObject({
      reason: "not-an-image",
    });
  });
});

describe("a new mask", () => {
  it("is an empty mask of the asset's size with the class's defaults, under a stable id", () => {
    const log = new CommandLog(createMaskDocument(ASSET, SCHEMA));
    const result = newMaskCommand(log.document, "sky", "instance", () => "m-1");
    log.execute(commandOf(result));
    log.undo();
    log.redo();
    const created = log.document.annotations.get("m-1")!;
    expect(created.geometry.size).toEqual([10, 20]);
    expect(isMaskEmpty(created.geometry)).toBe(true);
    expect(created).toMatchObject({ label_class: "sky", schema_version: 3, provenance: "human", attributes: { clear: true } });
  });

  it("is refused for a class or ownership that does not permit one", () => {
    const document = createMaskDocument(ASSET, SCHEMA);
    expect(newMaskCommand(document, "sign", "instance", () => "x")).toMatchObject({ kind: "refused", reason: "class-has-no-mask" });
    expect(newMaskCommand(document, "nope", "instance", () => "x")).toMatchObject({ reason: "class-has-no-mask" });
    expect(newMaskCommand(document, "road", "panoptic", () => "x")).toMatchObject({ reason: "panoptic-unsupported" });
  });

  it("is refused for a class with a required attribute that has no default, while its stored masks stay paintable", () => {
    const lane = {
      name: "lane",
      geometries: ["mask" as const],
      color: null,
      attributes: [
        { name: "kind", kind: "select" as const, required: true, options: ["solid", "dashed"], default: null },
        { name: "worn", kind: "boolean" as const, required: true, options: null, default: false },
      ],
    };
    const schema = { ...SCHEMA, classes: [...SCHEMA.classes, lane] };
    const stored = { ...maskOf("l", "lane", (x) => x < 3), attributes: { kind: "solid", worn: false } };
    const document = createMaskDocument(ASSET, schema, [stored]);
    const refusal = newMaskCommand(document, "lane", "instance", () => "x");
    expect(refusal).toMatchObject({ kind: "refused", reason: "required-attribute" });
    expect((refusal as { message: string }).message).toContain('"kind"');
    expect(maskEditability(lane, "instance", ASSET, stored.geometry)).toEqual({ editable: true });
    const log = new CommandLog(document);
    log.execute(commandOf(strokeOf(document, "l", [[8, 2]], "add")));
    expect(pixel(log.document.annotations.get("l"), 8, 2)).toBe(1);
  });
});

describe("a stroke", () => {
  it("is one undo step however many points it has, and cancel records nothing", () => {
    const store = new AnnotatorStore<MaskDocument>(createMaskDocument(ASSET, SCHEMA, [maskOf("m", "road", () => false)]));
    const stroke = strokeOf(store.getSnapshot().document, "m", [[2, 2], [5, 3], [9, 4], [15, 6]], "add");
    expect(pixel(store.getSnapshot().document.annotations.get("m"), 9, 4)).toBe(0);
    store.execute(commandOf(stroke));
    expect(pixel(store.getSnapshot().document.annotations.get("m"), 9, 4)).toBe(1);
    expect(store.undo()).toBe(true);
    expect(store.getSnapshot().canUndo).toBe(false);
    expect(isMaskEmpty(store.getSnapshot().document.annotations.get("m")!.geometry)).toBe(true);

    const cancelled = strokeOf(store.getSnapshot().document, "m", [[1, 1], [8, 8]], "add");
    cancelled.cancel();
    expect(cancelled.commit()).toEqual({ kind: "unchanged" });
  });

  it("keeps a mask it erased to nothing as an empty mask, never deleting it", () => {
    const log = new CommandLog(createMaskDocument(ASSET, SCHEMA, [maskOf("m", "road", (x, y) => x === 4 && y === 4)]));
    log.execute(commandOf(strokeOf(log.document, "m", [[4.5, 4.5]], "erase")));
    expect(log.document.annotations.has("m")).toBe(true);
    expect(isMaskEmpty(log.document.annotations.get("m")!.geometry)).toBe(true);
  });

  it("refuses a mask that is unknown, or whose class or size cannot be painted", () => {
    const wrongSize: MaskAnnotation = { ...maskOf("w", "road", () => false), geometry: emptyMaskGeometry(4, 4) };
    const document = createMaskDocument(ASSET, SCHEMA, [wrongSize]);
    const options = { mode: "add", diameter: 2, ownership: "instance" } as const;
    expect(beginMaskStroke(document, "gone", [1, 1], options)).toMatchObject({ reason: "unknown-annotation" });
    expect(beginMaskStroke(document, "w", [1, 1], options)).toMatchObject({ reason: "size-mismatch" });
  });

  it("is not applied over a document that moved under it", () => {
    const document = createMaskDocument(ASSET, SCHEMA, [maskOf("m", "road", () => false)]);
    const first = commandOf(strokeOf(document, "m", [[2, 2]], "add"));
    const second = commandOf(strokeOf(document, "m", [[8, 8]], "add"));
    const log = new CommandLog(document);
    log.execute(first);
    expect(() => log.execute(second)).toThrow(/changed since/);
    expect(log.undoDepth).toBe(1);
  });
});

describe("ownership", () => {
  const left = (x: number) => x < 10;
  const right = (x: number) => x >= 10;

  it("lets instance masks overlap: a stroke changes only its own mask", () => {
    const document = createMaskDocument(ASSET, SCHEMA, [maskOf("a", "road", left), maskOf("b", "sky", right)]);
    const log = new CommandLog(document);
    log.execute(commandOf(strokeOf(document, "a", [[8, 5], [14, 5]], "add")));
    expect(pixel(log.document.annotations.get("a"), 12, 5)).toBe(1);
    expect(log.document.annotations.get("b")).toBe(document.annotations.get("b"));
  });

  it("moves semantic pixels from every other mask in one undoable command", () => {
    const document = createMaskDocument(ASSET, SCHEMA, [maskOf("a", "road", left), maskOf("b", "sky", right)]);
    const log = new CommandLog(document);
    log.execute(commandOf(strokeOf(document, "a", [[8, 5], [14, 5]], "add", "semantic")));
    expect(pixel(log.document.annotations.get("a"), 12, 5)).toBe(1);
    expect(pixel(log.document.annotations.get("b"), 12, 5)).toBe(0);
    expect(pixel(log.document.annotations.get("b"), 18, 1)).toBe(1);
    log.undo();
    expect(log.document).toBe(document);
    expect(log.canUndo).toBe(false);
  });

  it("does not give pixels back on a semantic erase", () => {
    const document = createMaskDocument(ASSET, SCHEMA, [maskOf("a", "road", left), maskOf("b", "sky", right)]);
    const log = new CommandLog(document);
    log.execute(commandOf(strokeOf(document, "a", [[5, 5]], "erase", "semantic")));
    expect(pixel(log.document.annotations.get("a"), 5, 5)).toBe(0);
    expect(log.document.annotations.get("b")).toBe(document.annotations.get("b"));
  });

  it("adds and subtracts a polygon region with the same rules", () => {
    const document = createMaskDocument(ASSET, SCHEMA, [maskOf("a", "road", left), maskOf("b", "sky", right)]);
    const square = { kind: "polygon", points: [[8, 0], [14, 0], [14, 4], [8, 4]] } as const;
    const log = new CommandLog(document);
    log.execute(commandOf(maskRegionCommand(document, "a", square, "add", "semantic")));
    expect(pixel(log.document.annotations.get("b"), 12, 2)).toBe(0);
    log.execute(commandOf(maskRegionCommand(log.document, "a", square, "erase", "semantic")));
    expect(pixel(log.document.annotations.get("a"), 9, 2)).toBe(0);
    expect(log.undoDepth).toBe(2);
  });
});

describe("history and carried annotations", () => {
  it("stays bounded by maxCost, evicting the oldest strokes", () => {
    const document = createMaskDocument(ASSET, SCHEMA, [maskOf("m", "road", () => false)]);
    const log = new CommandLog(document, { maxCost: 40 });
    for (let x = 1; x < 19; x += 3) log.execute(commandOf(strokeOf(log.document, "m", [[x, 2], [x, 8]], "add")));
    expect(log.undoDepth).toBeGreaterThan(0);
    expect(log.undoDepth).toBeLessThan(6);
    while (log.undo());
    expect(log.document).not.toBe(document);
  });

  it("travels to the kernel with its canonical counts", () => {
    const painted = maskOf("m", "road", (x, y) => x === 2 && y === 3);
    expect(toAnnotationCreate(painted).geometry).toBe(painted.geometry);
    expect(toAnnotationUpdate(painted)).toMatchObject({ id: "m", geometry: painted.geometry });
  });

  it("leaves every other carried annotation untouched through a save", () => {
    const cuboid: StoredAnnotation = {
      ...box("cuboid-1"),
      geometry: { type: "cuboid_3d", center: [0, 0, 1], size: [1, 1, 1], yaw: 0 },
    };
    const stored: StoredAnnotation[] = [maskOf("m", "road", () => false), cuboid, maskOf("n", "sky", () => true)];
    const { masks, carried } = partitionMasks(stored);
    expect(carried).toEqual([cuboid]);
    const log = new CommandLog(createMaskDocument(ASSET, SCHEMA, masks));
    log.execute(commandOf(strokeOf(log.document, "m", [[3, 3]], "add")));
    log.execute(removeMaskAnnotationsCommand(["n"]));
    const ledger = [...log.document.annotations.values(), ...carried];
    const scene = documentOf("box-1");
    const saved = mergeCarried(scene, ledger);
    expect(saved.map((a) => a.id)).toEqual(["box-1", "m", "cuboid-1"]);
    expect(saved[2]).toBe(cuboid);
    expect(deletedIds(["box-1", "m", "n", "cuboid-1"], scene, ledger)).toEqual(["n"]);
  });
});

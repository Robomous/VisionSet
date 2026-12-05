import { describe, expect, it } from "vitest";

import { annotation as box } from "../state/_sample";
import { AnnotatorStore } from "../state/store";
import type { AnnotationSchema, AssetDescriptor } from "../types";
import { beginMaskBrush, maskBrushTarget, MaskBrushStroke, stepBrushDiameter } from "./maskBrush";
import { createMaskDocument, type MaskAnnotation, type MaskDocument } from "./maskDocument";
import { decodeMask, encodeMask } from "./rle";

const ASSET: AssetDescriptor = { id: "asset-1", width: 20, height: 10 };
const SCHEMA: AnnotationSchema = {
  project_id: "p",
  version: 3,
  classes: [
    { name: "road", geometries: ["mask"], color: "#00ff00", attributes: [] },
    { name: "sky", geometries: ["mask"], color: null, attributes: [] },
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
  return { ...box(id), label_class: labelClass, geometry: encodeMask({ width: ASSET.width, height: ASSET.height, mask }) };
}

const lit = (document: MaskDocument, id: string, x: number, y: number): boolean =>
  decodeMask(document.annotations.get(id)!.geometry).mask[y * ASSET.width + x] === 1;

const BRUSH = { diameter: 3, ownership: "instance" as const, mint: () => "minted" };

describe("which mask a press paints", () => {
  const document = createMaskDocument(ASSET, SCHEMA, [maskOf("r", "road", (x) => x < 5), maskOf("s", "sky", (x) => x < 10)]);

  it("paints the selected mask when it is the class in hand", () => {
    expect(maskBrushTarget(document, [1, 1], { selectedId: "r", labelClass: "road", mode: "add" })).toBe("r");
  });

  it("starts a new mask when the selection is another class's", () => {
    expect(maskBrushTarget(document, [1, 1], { selectedId: "s", labelClass: "road", mode: "add" })).toBeNull();
  });

  it("erases from the mask on top under the press when nothing of the class is selected", () => {
    expect(maskBrushTarget(document, [1, 1], { selectedId: null, labelClass: "road", mode: "erase" })).toBe("s");
    expect(maskBrushTarget(document, [15, 1], { selectedId: null, labelClass: "road", mode: "erase" })).toBeNull();
  });

  it("never lands on a hidden mask, selected or under an erase", () => {
    expect(maskBrushTarget(document, [1, 1], { selectedId: null, labelClass: "road", mode: "erase", hiddenIds: new Set(["s"]) })).toBe("r");
    expect(maskBrushTarget(document, [7, 1], { selectedId: null, labelClass: "road", mode: "erase", hiddenIds: new Set(["s"]) })).toBeNull();
    expect(maskBrushTarget(document, [1, 1], { selectedId: "r", labelClass: "road", mode: "add", hiddenIds: new Set(["r"]) })).toBeNull();
  });

  it("leaves a hidden mask's pixels alone when erasing over it", () => {
    const store = new AnnotatorStore<MaskDocument>(document);
    const stroke = beginMaskBrush(store.document, [7, 1], { ...BRUSH, mode: "erase", selectedId: null, labelClass: "road", hiddenIds: new Set(["s"]) });
    expect(stroke).toBeNull();
    expect(lit(store.document, "s", 7, 1)).toBe(true);
  });
});

describe("a brush stroke", () => {
  it("creates and paints a new mask as one undo step", () => {
    const store = new AnnotatorStore<MaskDocument>(createMaskDocument(ASSET, SCHEMA));
    const stroke = beginMaskBrush(store.document, [2, 2], { ...BRUSH, mode: "add", selectedId: null, labelClass: "road" });
    expect(stroke).toBeInstanceOf(MaskBrushStroke);
    const brush = stroke as MaskBrushStroke;
    expect(brush.creating).toBe(true);
    brush.extend([8, 2]);
    const result = brush.commit();
    if (result.kind !== "command") throw new Error(result.kind);
    store.execute(result.command);
    expect(result.changed).toEqual(["minted"]);
    expect(lit(store.document, "minted", 5, 2)).toBe(true);
    expect(store.document.annotations.get("minted")!.provenance).toBe("human");
    store.undo();
    expect(store.document.annotations.size).toBe(0);
    store.redo();
    expect(lit(store.document, "minted", 5, 2)).toBe(true);
  });

  it("leaves no mask behind when the stroke is cancelled or paints nothing", () => {
    const document = createMaskDocument(ASSET, SCHEMA);
    const stroke = beginMaskBrush(document, [-50, -50], { ...BRUSH, mode: "add", selectedId: null, labelClass: "road" }) as MaskBrushStroke;
    expect(stroke.commit().kind).toBe("unchanged");
    const other = beginMaskBrush(document, [2, 2], { ...BRUSH, mode: "add", selectedId: null, labelClass: "road" }) as MaskBrushStroke;
    other.cancel();
    expect(other.commit().kind).toBe("unchanged");
  });

  it("keeps the provenance of a model's mask it corrects", () => {
    const model = { ...maskOf("m", "road", (x) => x < 5), provenance: "model" as const, model_ref: "sam" };
    const store = new AnnotatorStore<MaskDocument>(createMaskDocument(ASSET, SCHEMA, [model]));
    const stroke = beginMaskBrush(store.document, [12, 2], { ...BRUSH, mode: "add", selectedId: "m", labelClass: "road" }) as MaskBrushStroke;
    const result = stroke.commit();
    if (result.kind !== "command") throw new Error(result.kind);
    store.execute(result.command);
    expect(store.document.annotations.get("m")).toMatchObject({ provenance: "model", model_ref: "sam" });
  });

  it("refuses a class that takes no mask, and does nothing for an erase over nothing", () => {
    const document = createMaskDocument(ASSET, SCHEMA);
    expect(beginMaskBrush(document, [2, 2], { ...BRUSH, mode: "add", selectedId: null, labelClass: "sign" })).toMatchObject({
      kind: "refused",
      reason: "class-has-no-mask",
    });
    expect(beginMaskBrush(document, [2, 2], { ...BRUSH, mode: "erase", selectedId: null, labelClass: "road" })).toBeNull();
  });

  it("refuses to create a mask whose class requires an attribute without a default", () => {
    const schema = {
      ...SCHEMA,
      classes: [
        ...SCHEMA.classes,
        { name: "lane", geometries: ["mask" as const], color: null, attributes: [{ name: "kind", kind: "string" as const, required: true, options: null, default: null }] },
      ],
    };
    const document = createMaskDocument(ASSET, schema);
    expect(beginMaskBrush(document, [2, 2], { ...BRUSH, mode: "add", selectedId: null, labelClass: "lane" })).toMatchObject({
      kind: "refused",
      reason: "required-attribute",
    });
  });

  it("refuses panoptic ownership without touching the document", () => {
    const document = createMaskDocument(ASSET, SCHEMA, [maskOf("r", "road", (x) => x < 5)]);
    expect(
      beginMaskBrush(document, [2, 2], { ...BRUSH, ownership: "panoptic", mode: "add", selectedId: "r", labelClass: "road" }),
    ).toMatchObject({ kind: "refused", reason: "panoptic-unsupported" });
  });
});

describe("stepping the brush size", () => {
  it("moves by at least a pixel and stays within the brush's limits", () => {
    expect(stepBrushDiameter(1, 1)).toBe(2);
    expect(stepBrushDiameter(2, -1)).toBe(1);
    expect(stepBrushDiameter(1, -1)).toBe(1);
    expect(stepBrushDiameter(40, 1)).toBe(50);
    expect(stepBrushDiameter(1024, 1)).toBe(1024);
  });
});

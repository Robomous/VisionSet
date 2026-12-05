/**
 * Mask editing on the page's side: what a save sends for the mask document,
 * when the brush is offered and why not, and the review that keeps a model's
 * masks or discards them.
 */

import { act, renderHook } from "@testing-library/react";
import {
  AnnotatorStore,
  COARSER_SUGGESTION,
  DELETE_MASK,
  FINER_SUGGESTION,
  MASK_UNDO,
  beginMaskBrush,
  decodeMask,
  encodeMask,
  maskDocumentFromWire,
  toAnnotationUpdate,
  type AnnotationSchema,
  type MaskBrushStroke,
  type MaskDocument,
  type Tool,
} from "@visionset/annotator";
import { describe, expect, it } from "vitest";

import { FrameSession } from "./frameSession";
import { isEmptyPlan, planMaskSave, planSave, settledSave, type WireAnnotation } from "./jobQueries";
import { useMaskWorkspace, type MaskWorkspaceInput } from "./maskWorkspace";
import { toolChoices } from "./toolChoices";

const ASSET = { id: "asset-1", width: 8, height: 4 };
const SCHEMA = {
  project_id: "11111111-1111-4111-8111-111111111111",
  version: 2,
  classes: [
    { name: "road", geometries: ["mask"], color: "#00ff00", attributes: [] },
    { name: "sign", geometries: ["bbox"], color: null, attributes: [] },
  ],
};

function counts(lit: (x: number, y: number) => boolean): string {
  const mask = new Uint8Array(ASSET.width * ASSET.height);
  for (let y = 0; y < ASSET.height; y += 1) for (let x = 0; x < ASSET.width; x += 1) mask[y * ASSET.width + x] = lit(x, y) ? 1 : 0;
  return encodeMask({ width: ASSET.width, height: ASSET.height, mask }).counts;
}

function wireMask(id: string, provenance: "human" | "model" | "import" = "human", lit = (x: number) => x < 2): WireAnnotation {
  return {
    id,
    asset_id: ASSET.id,
    label_class: "road",
    schema_version: 2,
    geometry: { type: "mask", size: [ASSET.height, ASSET.width], counts: counts(lit) },
    attributes: {},
    provenance,
    model_ref: provenance === "model" ? "sam-vit-b" : null,
    confidence: provenance === "model" ? 0.9 : null,
    job_id: null,
    inference: null,
  };
}

const BOX: WireAnnotation = {
  ...wireMask("box"),
  label_class: "sign",
  geometry: { type: "bbox", x: 1, y: 1, width: 2, height: 2 },
};

function maskStoreOf(server: readonly WireAnnotation[]): AnnotatorStore<MaskDocument> {
  return new AnnotatorStore<MaskDocument>(maskDocumentFromWire({ asset: ASSET, schema: SCHEMA, annotations: server }));
}

function paint(store: AnnotatorStore<MaskDocument>, selectedId: string | null, from: [number, number], to: [number, number], mode: "add" | "erase" = "add"): string[] {
  const stroke = beginMaskBrush(store.document, from, {
    mode,
    diameter: 1,
    ownership: "instance",
    selectedId,
    labelClass: "road",
    mint: () => "local-1",
  }) as MaskBrushStroke;
  stroke.extend(to);
  const result = stroke.commit();
  if (result.kind !== "command") throw new Error(result.kind);
  store.execute(result.command);
  return [...result.changed];
}

describe("planMaskSave", () => {
  it("plans nothing for masks nobody touched, and leaves the scene's shapes to planSave", () => {
    const server = [wireMask("m"), BOX];
    expect(isEmptyPlan(planMaskSave(maskStoreOf(server).document, server))).toBe(true);
    // The scene's plan never reads a mask row as deleted.
    const scene = new FrameSession(ASSET, SCHEMA, server).getSnapshot().store;
    expect(planSave(scene.document, server).deleted).toEqual([]);
  });

  it("creates a painted mask, updates a corrected one, and deletes a removed one", () => {
    const server = [wireMask("keep"), wireMask("gone", "human", (x) => x > 5)];
    const store = maskStoreOf(server);
    paint(store, null, [4, 0], [4, 3]);
    paint(store, "keep", [3, 0], [3, 3]);
    store.execute({ label: "delete", apply: (document) => ({ ...document, annotations: new Map([...document.annotations].filter(([id]) => id !== "gone")) }) });
    const plan = planMaskSave(store.document, server);
    expect(plan.created.map((one) => one.id)).toEqual(["local-1"]);
    expect(plan.updated.map((one) => one.id)).toEqual(["keep"]);
    expect(plan.deleted).toEqual(["gone"]);
    expect(decodeMask(plan.updated[0]!.geometry).mask[0 * ASSET.width + 3]).toBe(1);
  });

  it("sends a corrected model mask with the model's provenance, never as a person's", () => {
    const server = [wireMask("m", "model")];
    const store = maskStoreOf(server);
    paint(store, "m", [5, 0], [5, 3]);
    const [update] = planMaskSave(store.document, server).updated;
    expect(update).toBeDefined();
    expect(toAnnotationUpdate(update!)).toMatchObject({ provenance: "model", model_ref: "sam-vit-b", confidence: 0.9 });
  });

  it("addresses a mask created here by the server's id once the save landed", () => {
    const store = maskStoreOf([]);
    paint(store, null, [1, 1], [2, 1]);
    const first = planMaskSave(store.document, []);
    const stored: WireAnnotation = { ...wireMask("server-9"), geometry: first.created[0]!.geometry };
    const { server, minted } = settledSave([], new Map(), first, { created: [stored], updated: [] });
    expect(isEmptyPlan(planMaskSave(store.document, server, minted))).toBe(true);
    paint(store, "local-1", [5, 1], [6, 1]);
    expect(planMaskSave(store.document, server, minted).updated.map((one) => one.id)).toEqual(["server-9"]);
  });

  it("is part of the frame session's one plan, and survives a repin", () => {
    const server = [wireMask("m"), BOX];
    const session = new FrameSession(ASSET, SCHEMA, server);
    const masks = session.getSnapshot().maskStore!;
    paint(masks, "m", [6, 0], [6, 3]);
    expect(session.plan().updated.map((one) => one.id)).toEqual(["m"]);
    session.repin({ ...SCHEMA, version: 3 });
    expect(session.plan().updated.map((one) => one.id)).toEqual(["m"]);
  });
});

function workspace(overrides: Partial<MaskWorkspaceInput> & { store: AnnotatorStore<MaskDocument> }) {
  const input: MaskWorkspaceInput = {
    tool: "mask" as Tool,
    activeClass: "road",
    readOnly: false,
    hiddenIds: new Set(),
    sceneSelected: false,
    ...overrides,
  };
  return renderHook((props: MaskWorkspaceInput) => useMaskWorkspace(props), { initialProps: input });
}

describe("the brush's gating", () => {
  it("is offered as a live tool for a mask class", () => {
    expect(toolChoices(SCHEMA as unknown as AnnotationSchema).find((choice) => choice.tool === "mask")).toMatchObject({ labelClass: "road", unavailable: null });
  });

  it("paints for a mask class, and says why not for one that takes no mask", () => {
    const store = maskStoreOf([]);
    const ok = workspace({ store });
    expect(ok.result.current?.brushBlocked).toBeNull();
    expect(ok.result.current?.canvas.brush).toMatchObject({ mode: "add", ownership: "instance" });
    const refused = workspace({ store, activeClass: "sign" });
    expect(refused.result.current?.brushBlocked).toBe('The class "sign" does not accept masks.');
    expect(refused.result.current?.canvas.brush).toBeNull();
  });

  it("will not create a mask whose class requires an attribute it cannot set, yet paints a stored one", () => {
    const schema = {
      ...SCHEMA,
      classes: [
        ...SCHEMA.classes,
        { name: "lane", geometries: ["mask"], color: null, attributes: [{ name: "kind", kind: "string", required: true, options: null, default: null }] },
      ],
    };
    const stored = { ...wireMask("l"), label_class: "lane", attributes: { kind: "solid" } };
    const store = new AnnotatorStore<MaskDocument>(maskDocumentFromWire({ asset: ASSET, schema, annotations: [stored] }));
    const view = workspace({ store, activeClass: "lane" });
    expect(view.result.current?.brushBlocked).toContain('requires the attribute "kind"');
    expect(view.result.current?.canvas.brush).toBeNull();
    expect(view.result.current?.rows[0]?.locked).toBeNull();
    act(() => view.result.current?.select("l"));
    expect(view.result.current?.brushBlocked).toBeNull();
    expect(view.result.current?.canvas.brush).toMatchObject({ mode: "add" });
    act(() => view.result.current?.setMode("erase"));
    act(() => view.result.current?.select(null));
    expect(view.result.current?.brushBlocked).toBeNull();
  });

  it("lists a mask whose data cannot be read as locked and kept, instead of failing to render", () => {
    const corrupt = { ...wireMask("bad"), geometry: { type: "mask", size: [ASSET.height, ASSET.width], counts: "!!" } } as WireAnnotation;
    const view = workspace({ store: maskStoreOf([corrupt]) });
    expect(view.result.current?.rows[0]).toMatchObject({ empty: false, area: null, locked: "This mask's data cannot be read; it is kept as it is." });
  });

  it("offers no brush and no mask keys on a read-only frame", () => {
    const view = workspace({ store: maskStoreOf([wireMask("m")]), readOnly: true });
    expect(view.result.current?.brushing).toBe(false);
    expect(view.result.current?.canvas.brush).toBeNull();
    expect(view.result.current?.bindings).toEqual([]);
    expect(view.result.current?.canUndo).toBe(false);
  });

  it("takes the keyboard's undo and delete only while the brush is in hand or a mask is selected", () => {
    const store = maskStoreOf([wireMask("m")]);
    const view = workspace({ store, tool: "select" });
    expect(view.result.current?.bindings).toEqual([]);
    act(() => view.result.current?.select("m"));
    expect(view.result.current?.bindings.map((one) => one.chord)).toEqual(["mod+z", "mod+shift+z", "delete"]);
    act(() => {
      view.result.current?.hostAction(DELETE_MASK, false);
    });
    expect(store.document.annotations.size).toBe(0);
    act(() => {
      view.result.current?.hostAction(MASK_UNDO, false);
    });
    expect(store.document.annotations.has("m")).toBe(true);
  });

  it("steps the brush on the brackets, unless a suggestion owns them", () => {
    const view = workspace({ store: maskStoreOf([]) });
    const before = view.result.current!.diameter;
    act(() => {
      expect(view.result.current?.hostAction(FINER_SUGGESTION, false)).toBe(true);
    });
    expect(view.result.current!.diameter).toBeGreaterThan(before);
    expect(view.result.current?.hostAction(COARSER_SUGGESTION, true)).toBe(false);
  });
});

describe("reviewing a model's masks", () => {
  it("keeps the ticked ones untouched, discards the rest in one undo step, and writes nothing until saved", () => {
    const server = [wireMask("human-1"), wireMask("model-1", "model"), wireMask("model-2", "model"), wireMask("imported", "import")];
    const store = maskStoreOf(server);
    const view = workspace({ store, tool: "select" });
    expect(view.result.current?.rows.filter((row) => row.reviewable).map((row) => row.annotation.id)).toEqual([
      "model-1",
      "model-2",
      "imported",
    ]);
    act(() => view.result.current?.keepOnly(new Set(["model-1"])));
    expect([...store.document.annotations.keys()]).toEqual(["human-1", "model-1"]);
    expect(store.document.annotations.get("model-1")).toMatchObject({ provenance: "model", model_ref: "sam-vit-b" });
    const plan = planMaskSave(store.document, server);
    expect(plan).toEqual({ created: [], updated: [], deleted: ["model-2", "imported"] });
    act(() => view.result.current?.undo());
    expect(isEmptyPlan(planMaskSave(store.document, server))).toBe(true);
  });
});

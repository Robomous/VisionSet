/**
 * The save plan — the one piece of the annotation page that is pure and therefore
 * worth pinning away from a browser.
 *
 * Everything else on the annotation page is composition over screens that already
 * have their own tests; this is the part that decides what actually travels, and
 * getting it wrong is silent: an over-eager plan writes history entries nobody
 * asked for, and an under-eager one loses work.
 */

import {
  AnnotatorStore,
  addAnnotationCommand,
  addScanAnnotation,
  documentFromWire,
  isCuboidScanAnnotation,
  moveJointCommand,
  newPoseCommand,
  poseDocumentFromWire,
  isPolylineScanAnnotation,
  movePolylineVertex,
  removeScanAnnotations,
  replaceScanAnnotation,
  scanDocumentFromWire,
  toAnnotationUpdate,
  type CuboidScanAnnotation,
  type PolylineScanAnnotation,
  type ScanDocument,
} from "@visionset/annotator";
import { describe, expect, it, vi } from "vitest";

import {
  acceptedClaims,
  claimFromRecord,
  assetParamFor,
  assetPositionOf,
  isEmptyPlan,
  mergePlans,
  planPoseSave,
  planSave,
  planScanSave,
  sameAnnotations,
  settledSave,
  type WireAnnotation,
} from "./jobQueries";
import type { ProposalSet } from "../data/inferenceQueries";
import { FrameSession } from "./frameSession";

const SCHEMA = {
  project_id: "11111111-1111-4111-8111-111111111111",
  version: 2,
  classes: [
    { name: "vehicle", geometries: ["bbox"], color: null, attributes: [] },
    { name: "pedestrian", geometries: ["bbox"], color: null, attributes: [] },
  ],
};

function loaded(id: string, labelClass = "vehicle"): WireAnnotation {
  return {
    id,
    asset_id: "asset-1",
    label_class: labelClass,
    schema_version: 2,
    geometry: { type: "bbox", x: 10, y: 10, width: 20, height: 20 },
    attributes: {},
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
  };
}

function storeOf(annotations: readonly WireAnnotation[]): AnnotatorStore {
  return new AnnotatorStore(
    documentFromWire({
      asset: { id: "asset-1", width: 100, height: 100 },
      schema: SCHEMA,
      annotations,
    }),
  );
}

describe("planSave", () => {
  it("plans nothing for a document nobody touched", () => {
    const server = [loaded("a"), loaded("b")];
    const plan = planSave(storeOf(server).document, server);
    // The claim that matters: a round trip through `documentFromWire` and back out
    // through `toAnnotationUpdate` is the identity. If it were not, opening an
    // asset and closing it would look like an edit.
    expect(isEmptyPlan(plan)).toBe(true);
  });

  it("plans a create for an annotation the server has never seen", () => {
    const server = [loaded("a")];
    const store = storeOf(server);
    store.execute(
      addAnnotationCommand({
        id: "local-1",
        asset_id: "asset-1",
        label_class: "vehicle",
        schema_version: 2,
        geometry: { type: "bbox", x: 1, y: 1, width: 5, height: 5 },
        attributes: {},
        provenance: "human",
        model_ref: null,
        confidence: null,
        job_id: null,
        inference: null,
      }),
    );

    const plan = planSave(store.document, server);
    expect(plan.created.map((one) => one.id)).toEqual(["local-1"]);
    expect(plan.updated).toEqual([]);
    expect(plan.deleted).toEqual([]);
  });

  it("never plans a write for a 3D label, which loads and is carried past the scene", () => {
    const lane3d: WireAnnotation = {
      ...loaded("3d"),
      geometry: { type: "polyline_3d", points: [[-1.5, 1.2, 8], [-1.4, 1.2, 20]], visibility: [2, 1] },
    };
    const car3d: WireAnnotation = {
      ...loaded("cuboid"),
      geometry: { type: "cuboid_3d", center: [-2.5, 0.75, 12], size: [4.5, 1.9, 1.6], yaw: 1.2 },
    };
    const server = [loaded("a"), lane3d, car3d];
    const store = storeOf(server);
    expect(store.document.annotations.has("3d")).toBe(false);
    expect(store.document.annotations.has("cuboid")).toBe(false);
    expect(isEmptyPlan(planSave(store.document, server))).toBe(true);

    store.execute({ label: "drop", apply: (d) => ({ ...d, annotations: new Map() }) });
    const plan = planSave(store.document, server);
    expect(plan.deleted).toEqual(["a"]);
    expect(plan.updated).toEqual([]);
  });

  it("never plans a write for keypoints, which load, draw read-only and are carried past the scene", () => {
    const pose: WireAnnotation = {
      ...loaded("pose"),
      geometry: { type: "keypoints", points: [[40, 30], [52.5, 61.25]], visibility: [2, 0] },
    };
    const server = [loaded("a"), pose];
    const store = storeOf(server);
    expect(store.document.annotations.has("pose")).toBe(false);
    expect(isEmptyPlan(planSave(store.document, server))).toBe(true);

    store.execute({ label: "drop", apply: (d) => ({ ...d, annotations: new Map() }) });
    const plan = planSave(store.document, server);
    expect(plan.deleted).toEqual(["a"]);
    expect(plan.updated).toEqual([]);
    expect(plan.created).toEqual([]);
  });

  it("plans a create, under the row's own id, for a stored row an undo brings back after its delete was saved", () => {
    const outline: WireAnnotation = {
      ...loaded("srv-1"),
      provenance: "model",
      model_ref: "org/sam@r2",
      confidence: 0.9,
      inference: { model_id: "org/sam", model_revision: "r2", task: "segment", prompt: "box_suggest", runtime: "sam", components: [] },
    };
    const store = storeOf([outline]);
    store.execute({ label: "drop", apply: (d) => ({ ...d, annotations: new Map() }) });
    expect(planSave(store.document, [outline]).deleted).toEqual(["srv-1"]);

    store.undo();
    const plan = planSave(store.document, []);
    expect(plan.created.map((one) => one.id)).toEqual(["srv-1"]);
    expect(plan.created[0]?.inference).toEqual(outline.inference);
  });

  it("plans a delete for one the server has and the document does not", () => {
    const server = [loaded("a"), loaded("b")];
    const store = storeOf(server);
    store.execute({ label: "drop", apply: (d) => ({ ...d, annotations: new Map([["a", d.annotations.get("a")!]]) }) });

    const plan = planSave(store.document, server);
    expect(plan.deleted).toEqual(["b"]);
    expect(plan.created).toEqual([]);
  });

  it("plans an update only when what travels actually changed", () => {
    const server = [loaded("a")];
    const store = storeOf(server);
    const original = store.document.annotations.get("a")!;

    // A no-op replace: same values, new object. Re-sending it would be a write the
    // kernel accepts and a history entry nobody asked for.
    store.execute({
      label: "touch",
      apply: (d) => ({ ...d, annotations: new Map([["a", { ...original }]]) }),
    });
    expect(isEmptyPlan(planSave(store.document, server))).toBe(true);

    store.execute({
      label: "reclass",
      apply: (d) => ({
        ...d,
        annotations: new Map([["a", { ...original, label_class: "pedestrian" }]]),
      }),
    });
    const plan = planSave(store.document, server);
    expect(plan.updated.map((one) => one.id)).toEqual(["a"]);
  });

  it("an edited model suggestion is an update that still says a model made it", () => {
    const server = [{ ...loaded("a"), provenance: "model", model_ref: "sam@1", confidence: 0.91 }];
    const store = storeOf(server);
    const original = store.document.annotations.get("a")!;
    store.execute({
      label: "move",
      apply: (d) => ({
        ...d,
        annotations: new Map([
          ["a", { ...original, geometry: { type: "bbox", x: 12, y: 10, width: 20, height: 20 } as const }],
        ]),
      }),
    });

    const plan = planSave(store.document, server);
    expect(plan.created).toEqual([]);
    const sent = plan.updated.map(toAnnotationUpdate);
    expect(sent).toHaveLength(1);
    expect(sent[0]).toMatchObject({ id: "a", provenance: "model", model_ref: "sam@1", confidence: 0.91 });
  });

  it("plans all three at once, because a session is not one kind of edit", () => {
    const server = [loaded("a"), loaded("b")];
    const store = storeOf(server);
    const kept = store.document.annotations.get("a")!;
    store.execute({
      label: "session",
      apply: (d) => ({
        ...d,
        annotations: new Map([
          ["a", { ...kept, label_class: "pedestrian" }],
          [
            "local-1",
            {
              ...kept,
              id: "local-1",
              geometry: { type: "bbox", x: 50, y: 50, width: 5, height: 5 } as const,
            },
          ],
        ]),
      }),
    });

    const plan = planSave(store.document, server);
    expect(plan.updated.map((one) => one.id)).toEqual(["a"]);
    expect(plan.created.map((one) => one.id)).toEqual(["local-1"]);
    expect(plan.deleted).toEqual(["b"]);
  });
});

function loadedCuboid(id: string, geometry: Record<string, unknown> = {}): WireAnnotation {
  return {
    ...loaded(id, "car"),
    asset_id: "scan-1",
    geometry: { type: "cuboid_3d", center: [10, 0, 0.8], size: [4.2, 1.8, 1.5], yaw: 0.25, ...geometry },
    provenance: "import",
  };
}

const SCAN_SCHEMA = {
  ...SCHEMA,
  classes: [
    { name: "car", geometries: ["cuboid_3d"], color: null, attributes: [] },
    { name: "lane", geometries: ["polyline_3d"], color: null, attributes: [] },
    { name: "weather", geometries: ["classification_tag"], color: null, attributes: [] },
  ],
};

function scanStoreOf(annotations: readonly WireAnnotation[]): AnnotatorStore<ScanDocument> {
  return new AnnotatorStore<ScanDocument>(
    scanDocumentFromWire({
      asset: { id: "scan-1", width: null, height: null, modality: "point_cloud" },
      schema: SCAN_SCHEMA,
      annotations,
    }),
  );
}

function cuboidIn(document: ScanDocument, id: string): CuboidScanAnnotation {
  const found = document.annotations.get(id);
  if (found === undefined || !isCuboidScanAnnotation(found)) throw new Error(`no cuboid ${id}`);
  return found;
}

function polylineIn(document: ScanDocument, id: string): PolylineScanAnnotation {
  const found = document.annotations.get(id);
  if (found === undefined || !isPolylineScanAnnotation(found)) throw new Error(`no polyline ${id}`);
  return found;
}

describe("planScanSave", () => {
  const path: WireAnnotation = {
    ...loadedCuboid("path"),
    geometry: { type: "polyline_3d", points: [[0, 0, 0], [1, 1, 1]] },
  };
  const tag: WireAnnotation = { ...loaded("tag", "weather"), asset_id: "scan-1", geometry: { type: "classification_tag" } };

  it("plans nothing for a scan nobody touched, and never deletes what it carries past", () => {
    const server = [loadedCuboid("a"), path, tag, loadedCuboid("b", { yaw: -Math.PI })];
    expect(isEmptyPlan(planScanSave(scanStoreOf(server).document, server))).toBe(true);
  });

  it("an edited import is an update that keeps its provenance", () => {
    const server = [loadedCuboid("a")];
    const store = scanStoreOf(server);
    const box = cuboidIn(store.document, "a");
    store.execute({
      label: "move car",
      apply: (d) => replaceScanAnnotation(d, { ...box, geometry: { ...box.geometry, center: [11, 0, 0.8] } }),
    });
    const plan = planScanSave(store.document, server);
    expect(plan.created).toEqual([]);
    expect(plan.deleted).toEqual([]);
    expect(plan.updated.filter(isCuboidScanAnnotation).map((one) => [one.id, one.provenance, one.geometry.center])).toEqual([
      ["a", "import", [11, 0, 0.8]],
    ]);
  });

  it("wraps a yaw outside [-π, π] before it compares or sends", () => {
    const server = [loadedCuboid("a", { yaw: 3 })];
    const store = scanStoreOf(server);
    const box = cuboidIn(store.document, "a");
    store.execute({
      label: "turn",
      apply: (d) => replaceScanAnnotation(d, { ...box, geometry: { ...box.geometry, yaw: 3 + 2 * Math.PI } }),
    });
    expect(isEmptyPlan(planScanSave(store.document, server))).toBe(true);

    store.execute({
      label: "turn more",
      apply: (d) => replaceScanAnnotation(d, { ...box, geometry: { ...box.geometry, yaw: 3.5 } }),
    });
    const [sent] = planScanSave(store.document, server).updated.filter(isCuboidScanAnnotation);
    expect(sent.geometry.yaw).toBeCloseTo(3.5 - 2 * Math.PI, 12);
  });

  it("a drawn box is a create and a removed one a delete", () => {
    const server = [loadedCuboid("a"), loadedCuboid("b")];
    const store = scanStoreOf(server);
    const kept = cuboidIn(store.document, "a");
    store.execute({
      label: "session",
      apply: (d) => ({
        ...d,
        annotations: new Map([
          ["a", kept],
          ["local-1", { ...kept, id: "local-1", provenance: "human" as const }],
        ]),
      }),
    });
    const plan = planScanSave(store.document, server);
    expect(plan.created.map((one) => one.id)).toEqual(["local-1"]);
    expect(plan.deleted).toEqual(["b"]);
    expect(plan.updated).toEqual([]);
  });

  it("is disjoint from the image plan over the same scan, so a page may send both", () => {
    const server = [loadedCuboid("a"), tag, path];
    const scanPlan = planScanSave(scanStoreOf([]).document, server);
    const imagePlan = planSave(
      documentFromWire({ asset: { id: "scan-1", width: null, height: null, modality: "point_cloud" }, schema: SCAN_SCHEMA, annotations: [] }),
      server,
    );
    expect(scanPlan.deleted).toEqual(["a", "path"]);
    expect(imagePlan.deleted).toEqual(["tag"]);

    const merged = mergePlans(imagePlan, scanPlan);
    expect(merged.deleted).toEqual(["tag", "a", "path"]);
    expect(isEmptyPlan(merged)).toBe(false);
    expect(isEmptyPlan(mergePlans(imagePlan, { created: [], updated: [], deleted: [] }))).toBe(false);
    expect(isEmptyPlan(mergePlans({ created: [], updated: [], deleted: [] }, scanPlan))).toBe(false);
  });

  describe("polylines", () => {
    const lane: WireAnnotation = {
      ...loaded("lane", "lane"),
      asset_id: "scan-1",
      geometry: { type: "polyline_3d", points: [[0, 0, -1.7], [5, 0, -1.7], [10, 1, -1.7]] },
    };
    const seen: WireAnnotation = {
      ...lane,
      id: "seen",
      geometry: { type: "polyline_3d", points: [[0, 2, -1.7], [5, 2, -1.7]], visibility: [2, 1] },
    };

    it("plans nothing for loaded polylines nobody touched, with or without visibility", () => {
      const server = [lane, seen, loadedCuboid("car"), tag];
      expect(isEmptyPlan(planScanSave(scanStoreOf(server).document, server))).toBe(true);
    });

    it("a moved vertex updates only that polyline, never the cuboids beside it", () => {
      const server = [loadedCuboid("car"), lane, tag];
      const store = scanStoreOf(server);
      const line = polylineIn(store.document, "lane");
      store.execute({
        label: "move vertex",
        apply: (d) => replaceScanAnnotation(d, { ...line, geometry: movePolylineVertex(line.geometry, 1, [5, 0.5, -1.7]) }),
      });
      const plan = planScanSave(store.document, server);
      expect(plan.created).toEqual([]);
      expect(plan.deleted).toEqual([]);
      expect(plan.updated.map((one) => [one.id, one.geometry])).toEqual([
        ["lane", { type: "polyline_3d", points: [[0, 0, -1.7], [5, 0.5, -1.7], [10, 1, -1.7]], visibility: undefined }],
      ]);
    });

    it("a drawn polyline is a create and a removed one a delete, and a tag is never a delete", () => {
      const server = [lane, tag];
      const store = scanStoreOf(server);
      const drawn: PolylineScanAnnotation = {
        ...polylineIn(store.document, "lane"),
        id: "local-1",
        provenance: "human",
        geometry: { type: "polyline_3d", points: [[1, 1, -1.7], [2, 2, -1.7]], visibility: undefined },
      };
      store.execute({ label: "draw", apply: (d) => addScanAnnotation(removeScanAnnotations(d, ["lane"]), drawn) });
      const plan = planScanSave(store.document, server);
      expect(plan.created.map((one) => one.id)).toEqual(["local-1"]);
      expect(plan.deleted).toEqual(["lane"]);
      expect(plan.updated).toEqual([]);
    });
  });
});

/** A local shape, as the canvas would mint it. */
function drawnLocally(id: string, x = 1): Parameters<typeof addAnnotationCommand>[0] {
  return {
    id,
    asset_id: "asset-1",
    label_class: "vehicle",
    schema_version: 2,
    geometry: { type: "bbox", x, y: 1, width: 5, height: 5 },
    attributes: {},
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
  };
}

/** What the kernel would answer for a create: the same row under its own id. */
function storedAs(id: string, local: Parameters<typeof addAnnotationCommand>[0]): WireAnnotation {
  return { ...local, id, geometry: local.geometry };
}

describe("a save's answer, kept (settledSave)", () => {
  it("records the kernel's rows and maps each created shape to the id it minted", () => {
    const server = [loaded("a"), loaded("b")];
    const store = storeOf(server);
    store.execute(addAnnotationCommand(drawnLocally("local-1")));
    store.execute({
      label: "drop b",
      apply: (d) => ({ ...d, annotations: new Map([...d.annotations].filter(([id]) => id !== "b")) }),
    });
    const plan = planSave(store.document, server);

    const after = settledSave(server, new Map(), plan, {
      updated: [],
      created: [storedAs("srv-9", drawnLocally("local-1"))],
    });

    expect(after.server.map((one) => one.id)).toEqual(["a", "srv-9"]);
    expect(after.minted.get("local-1")).toBe("srv-9");
    // The document did not change name, and against the new record it is clean.
    expect(isEmptyPlan(planSave(store.document, after.server, after.minted))).toBe(true);
  });

  it("addresses a later edit of a saved shape by the server's id, never the local one", () => {
    const server = [loaded("a")];
    const store = storeOf(server);
    store.execute(addAnnotationCommand(drawnLocally("local-1")));
    const first = planSave(store.document, server);
    const after = settledSave(server, new Map(), first, {
      updated: [],
      created: [storedAs("srv-1", drawnLocally("local-1"))],
    });

    store.execute({
      label: "nudge",
      apply: (d) => {
        const moved = new Map(d.annotations);
        moved.set("local-1", { ...d.annotations.get("local-1")!, geometry: { type: "bbox", x: 9, y: 1, width: 5, height: 5 } });
        return { ...d, annotations: moved };
      },
    });
    const next = planSave(store.document, after.server, after.minted);
    expect(next.created).toEqual([]);
    expect(next.updated.map((one) => one.id)).toEqual(["srv-1"]);

    store.undo();
    store.undo();
    const removed = planSave(store.document, after.server, after.minted);
    expect(removed.deleted).toEqual(["srv-1"]);
  });

  it("reads a shape back as a create when its server row is gone", () => {
    // Deleted here and stored, then brought back by an undo: the mapping points
    // at a row the server no longer has, so the shape has to be stored again.
    const server = [loaded("a")];
    const minted = new Map([["local-1", "srv-1"]]);
    const store = storeOf(server);
    store.execute(addAnnotationCommand(drawnLocally("local-1")));

    const plan = planSave(store.document, server, minted);
    expect(plan.created.map((one) => one.id)).toEqual(["local-1"]);
    expect(plan.deleted).toEqual([]);
  });

  it("compares two reads by what a save would compare", () => {
    expect(sameAnnotations([loaded("a"), loaded("b")], [loaded("b"), loaded("a")])).toBe(true);
    expect(sameAnnotations([loaded("a")], [loaded("a", "pedestrian")])).toBe(false);
    expect(sameAnnotations([loaded("a")], [loaded("a"), loaded("b")])).toBe(false);
  });
});

describe("FrameSession: a read never takes back work", () => {
  const ASSET = { id: "asset-1", width: 100, height: 100 };

  it("keeps the store and its history through a save", () => {
    const session = new FrameSession(ASSET, SCHEMA, [loaded("a")]);
    const { store } = session.getSnapshot();
    store.execute(addAnnotationCommand(drawnLocally("local-1")));
    const plan = session.plan();

    session.saved(plan, { updated: [], created: [storedAs("srv-1", drawnLocally("local-1"))] });

    expect(session.getSnapshot().store).toBe(store);
    expect(store.canUndo).toBe(true);
    expect(isEmptyPlan(session.plan())).toBe(true);
  });

  it("leaves a read that arrives while there is work, and judges it once", () => {
    const session = new FrameSession(ASSET, SCHEMA, [loaded("a")]);
    const { store } = session.getSnapshot();
    store.execute(addAnnotationCommand(drawnLocally("local-1")));

    const elsewhere = [loaded("a"), loaded("z")];
    session.receive(elsewhere, false);
    expect(session.getSnapshot().store).toBe(store);
    expect(store.document.annotations.has("local-1")).toBe(true);

    // Going quiet later does not take the same read in after the fact.
    session.receive(elsewhere, true);
    expect(session.getSnapshot().store).toBe(store);
  });

  it("forgets rows deleted elsewhere from the record and the frame, so the next plan neither patches nor recreates them", () => {
    const session = new FrameSession(ASSET, SCHEMA, [loaded("a"), loaded("p2"), loaded("p3")]);

    session.forget(["p2", "p3", "elsewhere"], true);
    expect([...session.getSnapshot().store.document.annotations.keys()]).toEqual(["a"]);
    expect(session.getSnapshot().server.map((one) => one.id)).toEqual(["a"]);
    expect(isEmptyPlan(session.plan())).toBe(true);

    const settled = session.getSnapshot();
    session.forget(["p2"], true);
    expect(session.getSnapshot()).toBe(settled);
  });

  it("forgets rows deleted elsewhere while there is unsaved work, keeping that work", () => {
    const session = new FrameSession(ASSET, SCHEMA, [loaded("a"), loaded("p2"), loaded("p3")]);
    session.getSnapshot().store.execute(addAnnotationCommand(drawnLocally("local-1")));

    session.forget(["p2", "p3"], false);
    expect([...session.getSnapshot().store.document.annotations.keys()].sort()).toEqual(["a", "local-1"]);
    expect(session.getSnapshot().server.map((one) => one.id)).toEqual(["a"]);
    const plan = session.plan();
    expect(plan.created.map((one) => one.id)).toEqual(["local-1"]);
    expect(plan.updated).toEqual([]);
    expect(plan.deleted).toEqual([]);
  });

  it("takes a new read in when nothing could be lost, and ignores one that says nothing new", () => {
    const first = [loaded("a")];
    const session = new FrameSession(ASSET, SCHEMA, first);
    const { store } = session.getSnapshot();

    session.receive([loaded("a")], true);
    expect(session.getSnapshot().store).toBe(store);

    session.receive([loaded("a"), loaded("z")], true);
    expect(session.getSnapshot().store).not.toBe(store);
    expect([...session.getSnapshot().store.document.annotations.keys()]).toEqual(["a", "z"]);
    expect(isEmptyPlan(session.plan())).toBe(true);
  });

  it("re-pins against the document's own annotations, unsaved ones included", () => {
    const session = new FrameSession(ASSET, SCHEMA, [loaded("a")]);
    session.getSnapshot().store.execute(addAnnotationCommand(drawnLocally("local-1")));
    const widened = { ...SCHEMA, version: 3, classes: [...SCHEMA.classes, { name: "cone", geometries: ["bbox"], color: null, attributes: [] }] };

    session.repin(widened);

    const { document } = session.getSnapshot().store;
    expect(document.schema.classes.map((one) => one.name)).toContain("cone");
    expect([...document.annotations.keys()]).toEqual(["a", "local-1"]);
    expect(session.plan().created.map((one) => one.id)).toEqual(["local-1"]);
  });

  it("tells its subscribers, once per change", () => {
    const session = new FrameSession(ASSET, SCHEMA, [loaded("a")]);
    const heard = vi.fn();
    session.subscribe(heard);
    session.receive([loaded("a"), loaded("z")], true);
    expect(heard).toHaveBeenCalledTimes(1);
  });

  it("keeps a scan's cuboids through a save, and edits one later under the server's id", () => {
    const SCAN = { id: "scan-1", width: null, height: null, modality: "point_cloud" };
    const session = new FrameSession(SCAN, SCAN_SCHEMA, [loadedCuboid("a")]);
    const scanStore = session.getSnapshot().scanStore!;
    const kept = scanStore.document.annotations.get("a")!;
    scanStore.execute({
      label: "draw",
      apply: (d) => ({
        ...d,
        annotations: new Map([...d.annotations, ["local-1", { ...kept, id: "local-1", provenance: "human" as const }]]),
      }),
    });
    const plan = session.plan();
    expect(plan.created.map((one) => one.id)).toEqual(["local-1"]);

    const stored = { ...loadedCuboid("srv-1"), provenance: "human" };
    session.saved(plan, { updated: [], created: [stored] });
    expect(session.getSnapshot().scanStore).toBe(scanStore);
    expect(isEmptyPlan(session.plan())).toBe(true);

    const drawn = scanStore.document.annotations.get("local-1")!;
    const box = drawn.geometry;
    if (box.type !== "cuboid_3d") throw new Error("the drawn label should be a cuboid");
    scanStore.execute({
      label: "move",
      apply: (d) => replaceScanAnnotation(d, { ...drawn, geometry: { ...box, center: [12, 0, 0.8] } }),
    });
    const next = session.plan();
    expect(next.created).toEqual([]);
    expect(next.updated.map((one) => one.id)).toEqual(["srv-1"]);
  });
});

/**
 * Where the annotator opens, given the asset a gallery tile handed it.
 *
 * The "on that asset" half. Pure, so it is pinned here; that the tile *reaches*
 * the annotator at all is a browser claim and lives in `cycle/cycle.spec.ts`,
 * because jsdom reports every element as 0×0 and the gallery's virtualizer
 * therefore renders no tiles to click.
 */
describe("assetPositionOf", () => {
  const ASSETS = [{ id: "a" }, { id: "b" }, { id: "c" }];

  it("opens on the asset that was asked for", () => {
    expect(assetPositionOf(ASSETS, "c")).toBe(2);
  });

  it("opens on the first asset when nobody asked for one", () => {
    // A deep link, or a reload: what the page always did, and still does.
    expect(assetPositionOf(ASSETS, undefined)).toBe(0);
  });

  it("opens on the first asset when the one asked for is not in this job", () => {
    // A stale link — the asset moved to another job, or the batch was
    // re-partitioned. "Here is the job, from the start" beats an error page about
    // a query parameter.
    expect(assetPositionOf(ASSETS, "gone")).toBe(0);
  });

  it("answers zero while the assets are still loading", () => {
    // The position has to be readable before the answer exists, because it is
    // derived on every render rather than seeded once by an effect, which is the
    // shape that misses its one chance to run.
    expect(assetPositionOf(undefined, "c")).toBe(0);
  });
});

/**
 * `assetPositionOf`'s inverse: keeping the address bar naming the frame on screen.
 *
 * The wiring either side of it is a browser claim — that pressing next rewrites
 * the address, and that the address survives a reload — so it lives in
 * `frontend/app/e2e/annotate.spec.ts` against the real router. What is decidable
 * without one is *when* to write, and that is here.
 */
describe("assetParamFor", () => {
  it("names the frame on screen when the URL names another one", () => {
    // The defect itself: one press of next, and `?asset=` still named the frame
    // the annotator was entered on.
    expect(assetParamFor("b", "a")).toBe("b");
  });

  it("names the frame on screen when the URL names no asset at all", () => {
    // `/jobs/{id}` with no parameter is a legitimate way in, and the frame it
    // lands on is worth being able to send to somebody.
    expect(assetParamFor("a", null)).toBe("a");
  });

  it("names the frame on screen when the URL names one this job does not carry", () => {
    // A stale link falls back to the first asset (`assetPositionOf`). Until this,
    // it fell back invisibly — the address kept naming an asset nobody could see.
    expect(assetParamFor("a", "gone")).toBe("a");
  });

  it("leaves the URL alone when it already names the frame on screen", () => {
    // Load-bearing, not an optimisation. The page reports on arrival as well as on
    // a change, so without this every entry through a correct link would write to
    // history — and `replace` would write over whatever the annotator was opened
    // from, which is the one place Back has somewhere useful to go.
    expect(assetParamFor("a", "a")).toBeNull();
  });
});

describe("planPoseSave (#1508)", () => {
  const SCHEMA = {
    project_id: "p",
    version: 1,
    classes: [
      { name: "person", geometries: ["keypoints"], color: null, attributes: [], keypoints: { names: ["a", "b"], skeleton: [[0, 1]] } },
      { name: "car", geometries: ["bbox"], color: null, attributes: [] },
    ],
  };
  const ASSET = { id: "asset-1", width: 100, height: 100 };
  const wire = (id: string, geometry: Record<string, unknown>): WireAnnotation =>
    ({
      id,
      asset_id: "asset-1",
      label_class: "person",
      schema_version: 1,
      geometry,
      attributes: {},
      provenance: "model",
      model_ref: "m",
      confidence: 0.7,
      job_id: null,
      inference: null,
    }) as unknown as WireAnnotation;
  // The kernel's key order, and a key-sorted one: the same label either way.
  const LOADED = [
    wire("p1", { type: "keypoints", points: [[10, 10], [20, 20]], visibility: [2, 1] }),
    wire("p2", { points: [[30, 30], [40, 40]], type: "keypoints" }),
    { ...wire("box", { type: "bbox", x: 1, y: 1, width: 2, height: 2 }), label_class: "car" } as WireAnnotation,
  ];

  it("plans nothing for poses nobody touched, whatever their key order, and leaves other geometries alone", () => {
    const document = poseDocumentFromWire({ asset: ASSET, schema: SCHEMA, annotations: LOADED });
    expect(planPoseSave(document, LOADED)).toEqual({ created: [], updated: [], deleted: [] });
  });

  it("sends a corrected proposal with its stored provenance, a new person, and a removed one", () => {
    let document = poseDocumentFromWire({ asset: ASSET, schema: SCHEMA, annotations: LOADED });
    const moved = moveJointCommand(document, "p1", 0, [12, 14]);
    if (moved.kind !== "command") throw new Error("expected a command");
    document = moved.command.apply(document);
    const created = newPoseCommand(document, "person", [50, 50], () => "local-1");
    if (created.kind !== "command") throw new Error("expected a command");
    document = created.command.apply(document);
    document = { ...document, annotations: new Map([...document.annotations].filter(([id]) => id !== "p2")) };

    const plan = planPoseSave(document, LOADED);
    expect(plan.updated.map((one) => [one.id, one.provenance, one.confidence, one.geometry.points[0]])).toEqual([["p1", "model", 0.7, [12, 14]]]);
    expect(plan.created.map((one) => one.id)).toEqual(["local-1"]);
    expect(plan.deleted).toEqual(["p2"]);
  });
});

describe("acceptedClaims", () => {
  const STAGES = [
    {
      connection_id: "det",
      component: { role: "detector", model_id: "org/det", model_revision: "main", task: "detect", prompt: "text_detect", runtime: "grounding-dino", parameters: { minimum_confidence: 0.3 } },
    },
    {
      connection_id: "seg",
      component: { role: "segmenter", model_id: "org/sam", model_revision: "r2", task: "segment", prompt: "box_suggest", runtime: "sam", parameters: {} },
    },
  ];

  function setWith(components: typeof STAGES | []): ProposalSet {
    return { origin: { connection_id: "seg", prompt: "box_suggest", components } } as unknown as ProposalSet;
  }

  const recorded: WireAnnotation = {
    ...loaded("srv-1"),
    provenance: "model",
    model_ref: "org/sam@r2",
    inference: { model_id: "org/sam", model_revision: "r2", task: "segment", prompt: "box_suggest", runtime: "sam", components: [] },
  };

  it("claims the origin's connection and every stage it named, keyed by the stored row", () => {
    expect(acceptedClaims(setWith(STAGES), [recorded, loaded("srv-2")])).toEqual([
      ["srv-1", { connection_id: "seg", prompt: "box_suggest", task: "segment", components: STAGES }],
    ]);
  });

  it("names no stages for a single model's acceptance", () => {
    expect(acceptedClaims(setWith([]), [recorded])).toEqual([
      ["srv-1", { connection_id: "seg", prompt: "box_suggest", task: "segment" }],
    ]);
  });
});

describe("claimFromRecord", () => {
  const conn = (id: string, model_id: string, model_revision = "r1") => ({ id, model_id, model_revision });
  const record = { model_id: "m", model_revision: "r1", task: "detect", prompt: "text_detect", runtime: null };

  it("names the one connection that runs the recorded model", () => {
    expect(claimFromRecord(record, [conn("a", "m"), conn("b", "other")])).toEqual({
      connection_id: "a",
      prompt: "text_detect",
      task: "detect",
    });
  });

  it("claims nothing when two connections run the model, none does, or the prompt was not recorded", () => {
    expect(claimFromRecord(record, [conn("a", "m"), conn("b", "m")])).toBeNull();
    expect(claimFromRecord(record, [conn("a", "m", "r2")])).toBeNull();
    expect(claimFromRecord({ ...record, prompt: null }, [conn("a", "m")])).toBeNull();
  });

  it("rebuilds a pipeline from its recorded stages, ending at the last stage's connection", () => {
    const first = { role: "detector", model_id: "d", model_revision: "r1" };
    const last = { role: "segmenter", model_id: "m", model_revision: "r1" };
    expect(
      claimFromRecord({ ...record, components: [first, last] }, [conn("a", "d"), conn("b", "m")]),
    ).toEqual({
      connection_id: "b",
      prompt: "text_detect",
      task: "detect",
      components: [
        { connection_id: "a", component: first },
        { connection_id: "b", component: last },
      ],
    });
    expect(claimFromRecord({ ...record, components: [first, last] }, [conn("b", "m")])).toBeNull();
  });
});

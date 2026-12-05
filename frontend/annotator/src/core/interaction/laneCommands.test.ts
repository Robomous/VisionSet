import { describe, expect, it } from "vitest";

import { splitLane, joinedLanes, smoothedLane, extendedLane, nudgedVertex } from "../geometry/lane";
import { annotationById, createDocument } from "../state/document";
import { AnnotatorStore } from "../state/store";
import type { Annotation, PolylineGeometry } from "../types";
import { ASSET, SCHEMA } from "../state/_sample";
import { PATH_ID, World, path } from "./_scene";
import {
  applySmoothedLaneCommand,
  deleteVertexCommand,
  extendLaneCommand,
  insertVertexAfterCommand,
  joinLanesCommand,
  joinRefusal,
  nudgeVertexCommand,
  reverseLaneCommand,
  smoothedLanePreview,
  splitLaneCommand,
} from "./laneCommands";

const BOUNDS = { width: ASSET.width, height: ASSET.height };

function curved(): PolylineGeometry {
  return {
    type: "polyline",
    points: [
      [100, 400],
      [110, 340.25],
      [140, 300.5],
      [190, 270],
      [250, 255.75],
    ],
    visibility: [2, 2, 1, 1, 2],
  };
}

function geometryOf(store: AnnotatorStore, id: string): PolylineGeometry {
  const geometry = annotationById(store.document, id)?.geometry;
  if (geometry?.type !== "polyline") throw new Error("not a polyline");
  return geometry;
}

function laneWorld(extra: readonly Annotation[] = []): World {
  const lane: Annotation = { ...path(), geometry: curved() };
  return new World(createDocument(ASSET, SCHEMA, [lane, ...extra]));
}

function counter(): () => string {
  let n = 0;
  return () => `new-${(n += 1)}`;
}

describe("lane geometry", () => {
  it("splits at an interior vertex, keeping the cut vertex and visibility in both halves", () => {
    const halves = splitLane(curved(), 2);
    expect(halves?.[0].points).toEqual(curved().points.slice(0, 3));
    expect(halves?.[1].points).toEqual(curved().points.slice(2));
    expect(halves?.[0].visibility).toEqual([2, 2, 1]);
    expect(halves?.[1].visibility).toEqual([1, 1, 2]);
  });

  it("refuses to split at an end vertex or out of range", () => {
    expect(splitLane(curved(), 0)).toBeNull();
    expect(splitLane(curved(), 4)).toBeNull();
    expect(splitLane(curved(), 9)).toBeNull();
  });

  it("join is the inverse of split", () => {
    const halves = splitLane(curved(), 2);
    if (halves === null) throw new Error("split refused");
    expect(joinedLanes(halves[0], "end", halves[1], "start")).toEqual(curved());
  });

  it("joins reversed ends and keeps every vertex with its own state", () => {
    const a: PolylineGeometry = { type: "polyline", points: [[0, 0], [10, 10]], visibility: [2, 1] };
    const b: PolylineGeometry = { type: "polyline", points: [[40, 40], [20, 20]], visibility: [2, 2] };
    const joined = joinedLanes(a, "end", b, "end");
    expect(joined.points).toEqual([[0, 0], [10, 10], [20, 20], [40, 40]]);
    expect(joined.visibility).toEqual([2, 1, 2, 2]);
  });

  it("marks only the side that recorded nothing as unlabeled, and records nothing when neither did", () => {
    const a: PolylineGeometry = { type: "polyline", points: [[0, 0], [10, 10]], visibility: [2, 1] };
    const b: PolylineGeometry = { type: "polyline", points: [[20, 20], [30, 30]], visibility: undefined };
    expect(joinedLanes(a, "end", b, "start").visibility).toEqual([2, 1, 0, 0]);
    expect(joinedLanes(b, "end", { ...b }, "start").visibility).toBeUndefined();
  });

  it("extends either end along the last segment, in order, without closing", () => {
    const tail = extendedLane(curved(), "end", BOUNDS);
    expect(tail?.points).toHaveLength(6);
    expect(tail?.points.slice(0, 5)).toEqual(curved().points);
    expect(tail?.visibility).toEqual([2, 2, 1, 1, 2, 2]);
    const head = extendedLane(curved(), "start", BOUNDS);
    expect(head?.points.slice(1)).toEqual(curved().points);
    expect(head?.visibility).toEqual([2, 2, 2, 1, 1, 2]);
  });

  it("refuses an extension that the image edge clamps onto the end vertex", () => {
    const edge: PolylineGeometry = { type: "polyline", points: [[0, 5], [0, 0]], visibility: undefined };
    expect(extendedLane(edge, "end", BOUNDS)).toBeNull();
  });

  it("smooths without changing count, order, ends or visibility", () => {
    const smooth = smoothedLane(curved(), 0.5, BOUNDS);
    expect(smooth?.points).toHaveLength(5);
    expect(smooth?.points[0]).toEqual(curved().points[0]);
    expect(smooth?.points[4]).toEqual(curved().points[4]);
    expect(smooth?.visibility).toEqual(curved().visibility);
    expect(smooth?.points[2]).not.toEqual(curved().points[2]);
  });

  it("does not smooth a straight lane or one with no interior vertex", () => {
    const straight: PolylineGeometry = { type: "polyline", points: [[0, 0], [50, 50], [100, 100]], visibility: undefined };
    expect(smoothedLane(straight, 1, BOUNDS)).toBeNull();
    expect(smoothedLane({ ...straight, points: straight.points.slice(0, 2) }, 1, BOUNDS)).toBeNull();
  });

  it("keeps fractional native coordinates exactly", () => {
    const moved = nudgedVertex(curved(), 1, 1, 0, BOUNDS);
    expect(moved?.points[1]).toEqual([111, 340.25]);
  });

  it("refuses a split that would leave a half with every point the same", () => {
    const folded: PolylineGeometry = { type: "polyline", points: [[0, 0], [5, 5], [5, 5]], visibility: undefined };
    expect(splitLane(folded, 1)).toBeNull();
  });
});

describe("lane commands", () => {
  it("each committed edit is one undo step and redo restores it", () => {
    const world = laneWorld();
    const before = world.store.document;
    const steps = [
      nudgeVertexCommand(before, PATH_ID, 1, 0, 10),
      extendLaneCommand(before, PATH_ID, "end"),
      insertVertexAfterCommand(before, PATH_ID, 0),
      deleteVertexCommand(before, PATH_ID, 3),
    ];
    for (const command of steps) {
      if (command === null) throw new Error("expected a command");
      world.store.execute(command);
      const after = world.store.document;
      expect(after).not.toBe(before);
      world.store.undo();
      expect(world.store.document).toBe(before);
      world.store.redo();
      expect(world.store.document).toBe(after);
      world.store.undo();
    }
  });

  it("insert and delete keep visibility aligned to points", () => {
    const world = laneWorld();
    const insert = insertVertexAfterCommand(world.store.document, PATH_ID, 1);
    if (insert === null) throw new Error("expected a command");
    world.store.execute(insert);
    const lane = geometryOf(world.store, PATH_ID);
    expect(lane.points).toHaveLength(6);
    expect(lane.points[2]).toEqual([125, 320.375]);
    expect(lane.visibility).toEqual([2, 2, 2, 1, 1, 2]);
    expect(lane.visibility).toHaveLength(lane.points.length);
  });

  it("splits into two annotations of one class and joins them back, as single steps", () => {
    const world = laneWorld();
    const before = world.store.document;
    const split = splitLaneCommand(before, PATH_ID, 2, counter());
    if (split === null) throw new Error("expected a command");
    world.store.execute(split);
    const document = world.store.document;
    const child = annotationById(document, "new-1");
    expect(child?.label_class).toBe("path");
    expect(child?.provenance).toBe("human");
    expect(geometryOf(world.store, PATH_ID).points).toHaveLength(3);
    world.store.undo();
    expect(world.store.document).toBe(before);
    world.store.redo();

    const join = joinLanesCommand(world.store.document, PATH_ID, "end", "new-1", "start");
    if (join === null) throw new Error("expected a command");
    world.store.execute(join);
    expect(annotationById(world.store.document, "new-1")).toBeUndefined();
    expect(geometryOf(world.store, PATH_ID)).toEqual(curved());
    world.store.undo();
    expect(annotationById(world.store.document, "new-1")).toBeDefined();
  });

  it("reverses direction as one step, turning visibility with the points", () => {
    const world = laneWorld();
    const before = world.store.document;
    const command = reverseLaneCommand(before, PATH_ID);
    if (command === null) throw new Error("expected a command");
    world.store.execute(command);
    expect(geometryOf(world.store, PATH_ID).points).toEqual([...curved().points].reverse());
    expect(geometryOf(world.store, PATH_ID).visibility).toEqual([2, 1, 1, 2, 2]);
    world.store.undo();
    expect(world.store.document).toBe(before);
  });

  it("refuses to join lanes of different classes, provenance or attributes, or a lane to itself", () => {
    const other: Annotation = { ...path(), id: "other", label_class: "lane", geometry: curved() };
    const model: Annotation = { ...path(), id: "model", provenance: "model", model_ref: "m@1", geometry: curved() };
    const world = laneWorld([other, model]);
    const document = world.store.document;
    expect(joinRefusal(document, PATH_ID, "other")).toBe("class-differs");
    expect(joinRefusal(document, PATH_ID, "model")).toBe("provenance-differs");
    expect(joinRefusal(document, PATH_ID, PATH_ID)).toBe("same-lane");
    expect(joinRefusal(document, PATH_ID, "nope")).toBe("missing");
    expect(joinLanesCommand(document, PATH_ID, "end", "other", "start")).toBeNull();
    const tagged: Annotation = { ...path(), id: "tagged", attributes: { color: "white" }, geometry: curved() };
    expect(joinRefusal(laneWorld([tagged]).store.document, PATH_ID, "tagged")).toBe("attributes-differ");
  });

  it("correcting a model proposal keeps its provenance, model, confidence, class and vertex order", () => {
    const proposal: Annotation = {
      ...path(),
      id: "proposal",
      provenance: "model",
      model_ref: "lane-model@3",
      confidence: 0.73,
      geometry: curved(),
    };
    const world = laneWorld([proposal]);
    const command = nudgeVertexCommand(world.store.document, "proposal", 2, 3, -4);
    if (command === null) throw new Error("expected a command");
    world.store.execute(command);
    const edited = annotationById(world.store.document, "proposal");
    expect(edited).toMatchObject({ provenance: "model", model_ref: "lane-model@3", confidence: 0.73, label_class: "path" });
    expect(edited?.geometry).toMatchObject({ visibility: [2, 2, 1, 1, 2] });
    const points = (edited?.geometry as PolylineGeometry).points;
    expect(points.map((p) => p[1])).toEqual([400, 340.25, 296.5, 270, 255.75]);
  });

  it("previews a smoothing without touching the document, and applies it as one step", () => {
    const world = laneWorld();
    const before = world.store.document;
    const preview = smoothedLanePreview(before, PATH_ID, 0.5);
    if (preview === null) throw new Error("expected a preview");
    expect(world.store.document).toBe(before);
    const apply = applySmoothedLaneCommand(before, PATH_ID, preview);
    if (apply === null) throw new Error("expected a command");
    world.store.execute(apply);
    expect(geometryOf(world.store, PATH_ID)).toEqual(preview);
    world.store.undo();
    expect(world.store.document).toBe(before);
  });
});

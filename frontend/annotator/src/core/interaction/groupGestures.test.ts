import { describe, expect, it } from "vitest";

import { annotationById, createDocument } from "../state/document";
import { selectionOf } from "../state/selection";
import { ASSET, SCHEMA } from "../state/_sample";
import type { Annotation, Geometry } from "../types";
import {
  BOX_BODY,
  BOX_ID,
  OBB_ID,
  PATH_ID,
  POLY_ID,
  POLY_BODY,
  POLY_VERTEX,
  World,
  box,
  down,
  held,
  move,
  polygon,
  rotatedBox,
  sceneDocument,
  up,
} from "./_scene";

function geometryOf(world: World, id: string, rendered = false): Geometry | undefined {
  return annotationById(rendered ? world.store.rendered : world.store.document, id)?.geometry;
}

function selected(world: World, ...ids: string[]): World {
  world.store.select(selectionOf(ids));
  return world;
}

describe("dragging a multi-selection", () => {
  it("moves every selected shape by the same delta as one undo step", () => {
    const world = selected(new World(), BOX_ID, POLY_ID, OBB_ID, PATH_ID);
    world.send(down(BOX_BODY), move([150, 135]));
    expect(geometryOf(world, BOX_ID, true)).toEqual({ type: "bbox", x: 110, y: 105, width: 80, height: 60 });
    expect(geometryOf(world, BOX_ID)).toEqual(box().geometry);
    world.send(up([150, 135]));

    expect(geometryOf(world, BOX_ID)).toEqual({ type: "bbox", x: 110, y: 105, width: 80, height: 60 });
    expect(geometryOf(world, OBB_ID)).toMatchObject({ cx: 190, cy: 385 });
    expect(geometryOf(world, POLY_ID)).toMatchObject({ points: [[310, 305], [410, 305], [410, 385], [310, 385]] });
    expect([...world.store.selection].sort()).toEqual([BOX_ID, OBB_ID, PATH_ID, POLY_ID].sort());
    expect(world.store.getSnapshot().undoLabel).toBe("move 4 annotations");

    world.store.undo();
    expect(world.store.document).toEqual(sceneDocument());
    expect(world.store.canUndo).toBe(false);
  });

  it("keeps the group rigid at the frame edge", () => {
    const world = selected(new World(), BOX_ID, PATH_ID);
    world.send(down(BOX_BODY), move([BOX_BODY[0] + 100, BOX_BODY[1]]), up([BOX_BODY[0] + 100, BOX_BODY[1]]));
    expect(geometryOf(world, BOX_ID)).toMatchObject({ x: 120 });
    expect(geometryOf(world, PATH_ID)).toMatchObject({ points: [[520, 300], [640, 300], [640, 400]] });
  });

  it("treats a press and release that moved nothing as a click on the one shape", () => {
    const world = selected(new World(), BOX_ID, POLY_ID);
    world.send(down(BOX_BODY), up(BOX_BODY));
    expect([...world.store.selection]).toEqual([BOX_ID]);
    expect(world.store.canUndo).toBe(false);
  });

  it("reverts the whole group on Escape", () => {
    const world = selected(new World(), BOX_ID, POLY_ID);
    world.send(down(BOX_BODY), move([200, 200]), { type: "cancel" });
    expect(world.store.preview).toBeNull();
    expect(world.store.document).toEqual(sceneDocument());
    expect(world.state.type).toBe("idle");
  });

  it("abandons the drag when a member disappears mid-gesture", () => {
    const world = selected(new World(), BOX_ID, POLY_ID);
    world.send(down(BOX_BODY));
    world.store.execute({ label: "drop", apply: () => createDocument(ASSET, SCHEMA, [box()]) });
    world.send(move([200, 200]));
    expect(world.state.type).toBe("idle");
  });

  it("drags the pressed shape alone when the selection holds a tag", () => {
    const tag: Annotation = { ...box(), id: "tag", geometry: { type: "classification_tag" } };
    const world = new World(createDocument(ASSET, SCHEMA, [box(), polygon(), tag]));
    selected(world, BOX_ID, "tag");
    world.send(down(BOX_BODY), move([150, 130]), up([150, 130]));
    expect([...world.store.selection]).toEqual([BOX_ID]);
    expect(geometryOf(world, BOX_ID)).toMatchObject({ x: 110 });
  });

  it("drags the pressed shape alone when it is not in the selection", () => {
    const world = selected(new World(), POLY_ID, OBB_ID);
    world.send(down(BOX_BODY), move([150, 130]), up([150, 130]));
    expect([...world.store.selection]).toEqual([BOX_ID]);
    expect(geometryOf(world, POLY_ID)).toEqual(polygon().geometry);
  });

  it("still toggles with a modifier rather than dragging", () => {
    const world = selected(new World(), BOX_ID, POLY_ID);
    world.send(down(BOX_BODY, "primary", held("shift")));
    expect(world.state.type).toBe("idle");
  });
});

describe("vertex snapping", () => {
  function nearBox(): World {
    const world = new World(createDocument(ASSET, SCHEMA, [box(), polygon(), rotatedBox()]));
    world.send(down(POLY_BODY), up(POLY_BODY), down(POLY_VERTEX));
    return world;
  }

  it("is off by default", () => {
    const world = nearBox();
    world.send(move([182, 162]), up([182, 162]));
    expect(geometryOf(world, POLY_ID)).toMatchObject({ points: [[182, 162], [400, 300], [400, 380], [300, 380]] });
  });

  it("pulls a dragged polygon vertex onto another shape's corner when on", () => {
    const world = nearBox();
    world.snapping = true;
    world.send(move([182, 162]), up([182, 162]));
    expect(geometryOf(world, POLY_ID)).toMatchObject({ points: [[180, 160], [400, 300], [400, 380], [300, 380]] });
    expect(world.store.canUndo).toBe(true);
  });

  it("pulls onto an edge when no corner is near", () => {
    const world = nearBox();
    world.snapping = true;
    world.send(move([140, 162]), up([140, 162]));
    expect(geometryOf(world, POLY_ID)).toMatchObject({ points: [[140, 160], [400, 300], [400, 380], [300, 380]] });
  });
});

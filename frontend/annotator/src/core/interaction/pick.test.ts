/**
 * A drawing tool's click on an existing annotation picks it; a drag still draws;
 * Shift or the host's draw-over toggle draws as before. Every case asserts what
 * was *not* written — the document by reference, `canUndo`, the id counter — as
 * well as the state reached.
 */

import { describe, expect, it } from "vitest";

import { assetTolerances } from "../geometry/tolerance";
import { removeAnnotationsCommand } from "../state/commands";
import { createDocument } from "../state/document";
import { ASSET, SCHEMA, annotation } from "../state/_sample";
import { selectionOf } from "../state/selection";
import type { Point } from "../types";
import {
  BOX_BODY,
  BOX_ID,
  BOX_NW,
  EMPTY_POINT,
  OBB_BODY,
  OBB_ID,
  POLY_ID,
  World,
  box,
  doubleClick,
  down,
  held,
  move,
  up,
} from "./_scene";
import type { Effect } from "./effects";
import { IDLE } from "./state";

const ENTER_SELECT: Effect = { kind: "enter-select" };

function holding(activeClass: string): World {
  const world = new World();
  world.activeClass = activeClass;
  return world;
}

function selected(world: World): string[] {
  return [...world.store.selection].sort();
}

/** Every effect a sequence produced, flattened. */
function effectsOf(world: World, ...events: Parameters<World["dispatch"]>[0][]): Effect[] {
  return events.flatMap((event) => [...world.dispatch(event).effects]);
}

const BOX_TOOLS = [
  { tool: "bbox", activeClass: "sign", drawing: "drawing-bbox" },
  { tool: "obb", activeClass: "crate", drawing: "drawing-obb" },
] as const;

describe("a box tool's click on an annotation", () => {
  for (const { tool, activeClass, drawing } of BOX_TOOLS) {
    it(`${tool}: defers the press without clearing the selection`, () => {
      const world = holding(activeClass);
      world.store.select(selectionOf([POLY_ID]));
      const turn = world.dispatch(down(BOX_BODY));
      expect(turn.effects).toEqual([]);
      expect(world.state).toMatchObject({ type: drawing, pressedOn: BOX_ID });
      expect(selected(world)).toEqual([POLY_ID]);
    });

    it(`${tool}: selects it and asks for the select tool, creating nothing`, () => {
      const world = holding(activeClass);
      const before = world.store.document;
      const effects = effectsOf(world, down(BOX_BODY), up(BOX_BODY));
      expect(world.state).toBe(IDLE);
      expect(effects).toEqual([{ kind: "select", selection: selectionOf([BOX_ID]) }, ENTER_SELECT]);
      expect(selected(world)).toEqual([BOX_ID]);
      expect(world.store.document).toBe(before);
      expect(world.store.canUndo).toBe(false);
      expect(world.minted).toBe(0);
    });

    it(`${tool}: a drag from inside draws a new overlapping object and leaves the original alone`, () => {
      const world = holding(activeClass);
      const original = world.store.document.annotations.get(BOX_ID);
      const effects = effectsOf(world, down(BOX_BODY), move([170, 150]), move([200, 180]), up([200, 180]));
      expect(effects).not.toContainEqual(ENTER_SELECT);
      expect(world.minted).toBe(1);
      expect(world.store.document.annotations.get("n1")?.label_class).toBe(activeClass);
      expect(world.store.document.annotations.get(BOX_ID)).toBe(original);
      expect(selected(world)).toEqual(["n1"]);
      world.store.undo();
      expect(world.store.document.annotations.has("n1")).toBe(false);
      expect(world.store.canUndo).toBe(false);
    });

    it(`${tool}: lets go of the selection once, when the band becomes a drawn box`, () => {
      const world = holding(activeClass);
      world.store.select(selectionOf([POLY_ID]));
      world.dispatch(down(BOX_BODY));
      expect(world.dispatch(move([141, 130])).effects).toEqual([]);
      expect(world.dispatch(move([160, 131])).effects).toEqual([]);
      expect(selected(world)).toEqual([POLY_ID]);
      expect(world.dispatch(move([160, 150])).effects).toEqual([{ kind: "select", selection: selectionOf([]) }]);
      expect(world.dispatch(move([170, 160])).effects).toEqual([]);
    });

    it(`${tool}: a drag that wandered past a click and came back picks nothing`, () => {
      const world = holding(activeClass);
      world.store.select(selectionOf([POLY_ID]));
      const before = world.store.document;
      const effects = effectsOf(world, down(BOX_BODY), move([150, 130]), move([141, 130]), up([141, 130]));
      expect(world.state).toBe(IDLE);
      expect(effects).toEqual([]);
      expect(selected(world)).toEqual([POLY_ID]);
      expect(world.store.document).toBe(before);
      expect(world.minted).toBe(0);
    });

    for (const interruption of [{ type: "cancel" }, { type: "pointer-cancel" }, { type: "tool-changed" }] as const) {
      it(`${tool}: ${interruption.type} mid deferred press creates and selects nothing`, () => {
        const world = holding(activeClass);
        world.store.select(selectionOf([POLY_ID]));
        const before = world.store.document;
        const effects = effectsOf(world, down(BOX_BODY), interruption);
        expect(world.state).toBe(IDLE);
        expect(effects).toEqual([]);
        expect(selected(world)).toEqual([POLY_ID]);
        expect(world.store.document).toBe(before);
        expect(world.minted).toBe(0);
        // The release that follows a lost pointer finds idle and does nothing.
        expect(world.dispatch(up(BOX_BODY)).effects).toEqual([]);
      });
    }

    it(`${tool}: Shift draws over it, and a click is still nothing`, () => {
      const world = holding(activeClass);
      world.store.select(selectionOf([POLY_ID]));
      const turn = world.dispatch(down(BOX_BODY, "primary", held("shift")));
      expect(world.state).toMatchObject({ type: drawing });
      expect(world.state).not.toHaveProperty("pressedOn");
      expect(turn.effects).toEqual([{ kind: "select", selection: selectionOf([]) }]);
      expect(world.dispatch(up(BOX_BODY)).effects).toEqual([]);
      expect(world.store.canUndo).toBe(false);
    });

    it(`${tool}: the draw-over toggle draws over it as Shift does`, () => {
      const world = holding(activeClass);
      world.drawOver = true;
      world.send(down(BOX_BODY), move([200, 180]), up([200, 180]));
      expect(world.minted).toBe(1);
    });

    it(`${tool}: ctrl and meta toggle the picked annotation into the selection`, () => {
      for (const key of ["ctrl", "meta"] as const) {
        const world = holding(activeClass);
        world.store.select(selectionOf([POLY_ID]));
        world.send(down(BOX_BODY, "primary", held(key)), up(BOX_BODY, "primary", held(key)));
        expect(selected(world), key).toEqual([BOX_ID, POLY_ID].sort());
        world.send(down(BOX_BODY, "primary", held(key)), up(BOX_BODY, "primary", held(key)));
        expect(selected(world), key).toEqual([POLY_ID]);
        expect(world.store.canUndo).toBe(false);
      }
    });
  }

  it("leaves an empty-canvas click exactly as it was: nothing drawn, selection cleared", () => {
    const world = holding("sign");
    world.store.select(selectionOf([BOX_ID]));
    const effects = effectsOf(world, down(EMPTY_POINT), up(EMPTY_POINT));
    expect(effects).toEqual([{ kind: "select", selection: selectionOf([]) }]);
    expect(world.store.canUndo).toBe(false);
  });

  it("picks the rotated box under a bbox press, whatever its class", () => {
    const world = holding("sign");
    world.send(down(OBB_BODY), up(OBB_BODY));
    expect(selected(world)).toEqual([OBB_ID]);
  });

  it("picks the topmost of two overlapping annotations", () => {
    const top = { ...annotation("top"), geometry: { type: "bbox" as const, x: 120, y: 110, width: 80, height: 60 } };
    const world = new World(createDocument(ASSET, SCHEMA, [box(), top]));
    world.activeClass = "sign";
    world.send(down(BOX_BODY), up(BOX_BODY));
    expect(selected(world)).toEqual(["top"]);
  });

  it("picks nothing when the annotation went away under the press", () => {
    const world = holding("sign");
    world.dispatch(down(BOX_BODY));
    world.store.execute(removeAnnotationsCommand([BOX_ID]));
    expect(world.dispatch(up(BOX_BODY)).effects).toEqual([]);
    expect(world.minted).toBe(0);
  });
});

describe("the same physical movement reads the same at every zoom", () => {
  for (const zoom of [0.25, 1, 4]) {
    const screen = (dx: number, dy: number): Point => [BOX_BODY[0] + dx / zoom, BOX_BODY[1] + dy / zoom];

    it(`at ${zoom}x a 1 px diagonal wobble is a click and picks`, () => {
      const world = holding("sign");
      world.tolerances = assetTolerances(zoom);
      world.send(down(BOX_BODY), move(screen(1, 1)), up(screen(1, 1)));
      expect(selected(world)).toEqual([BOX_ID]);
      expect(world.minted).toBe(0);
    });

    it(`at ${zoom}x a 5 px drag draws`, () => {
      const world = holding("sign");
      world.tolerances = assetTolerances(zoom);
      world.send(down(BOX_BODY), move(screen(5, 5)), up(screen(5, 5)));
      expect(world.minted).toBe(1);
      expect(selected(world)).toEqual(["n1"]);
    });

    for (const { tool, activeClass } of BOX_TOOLS) {
      it(`at ${zoom}x a long thin ${tool} drag over the box picks nothing and creates nothing`, () => {
        const world = holding(activeClass);
        world.tolerances = assetTolerances(zoom);
        world.store.select(selectionOf([POLY_ID]));
        const before = world.store.document;
        const effects = effectsOf(world, down(BOX_BODY), move(screen(10, 1)), move(screen(30, 1)), up(screen(30, 1)));
        expect(world.state).toBe(IDLE);
        expect(effects).not.toContainEqual(ENTER_SELECT);
        expect(effects).toEqual([]);
        expect(selected(world)).toEqual([POLY_ID]);
        expect(world.store.document).toBe(before);
        expect(world.store.canUndo).toBe(false);
        expect(world.minted).toBe(0);
      });
    }
  }
});

const CLICK_TOOLS = [
  { tool: "polygon", activeClass: "lane", drawing: "drawing-polygon" },
  { tool: "polyline", activeClass: "path", drawing: "drawing-polyline" },
] as const;

describe("a click-built tool's first press on an annotation", () => {
  for (const { tool, activeClass, drawing } of CLICK_TOOLS) {
    it(`${tool}: picks it and asks for the select tool, opening no session`, () => {
      const world = holding(activeClass);
      const before = world.store.document;
      const turn = world.dispatch(down(BOX_BODY));
      expect(world.state).toBe(IDLE);
      expect(turn.effects).toEqual([{ kind: "select", selection: selectionOf([BOX_ID]) }, ENTER_SELECT]);
      world.dispatch(up(BOX_BODY));
      expect(world.store.document).toBe(before);
      expect(world.store.canUndo).toBe(false);
      expect(world.state).not.toMatchObject({ type: drawing });
    });

    it(`${tool}: Shift and the draw-over toggle start a session on it instead`, () => {
      const shifted = holding(activeClass);
      shifted.dispatch(down(BOX_BODY, "primary", held("shift")));
      expect(shifted.state).toMatchObject({ type: drawing, points: [BOX_BODY] });

      const toggled = holding(activeClass);
      toggled.drawOver = true;
      toggled.dispatch(down(BOX_BODY));
      expect(toggled.state).toMatchObject({ type: drawing, points: [BOX_BODY] });
    });

    it(`${tool}: ctrl toggles the pick into the selection`, () => {
      const world = holding(activeClass);
      world.store.select(selectionOf([OBB_ID]));
      world.dispatch(down(BOX_BODY, "primary", held("ctrl")));
      expect(selected(world)).toEqual([BOX_ID, OBB_ID].sort());
    });

    it(`${tool}: a session's later presses land over shapes and continue it`, () => {
      const world = holding(activeClass);
      world.send(down(EMPTY_POINT), down(BOX_BODY), down(OBB_BODY));
      expect(world.state).toMatchObject({ type: drawing, points: [EMPTY_POINT, BOX_BODY, OBB_BODY] });
      expect(selected(world)).toEqual([]);
    });

    it(`${tool}: a session ended over shapes is one undo step`, () => {
      const world = holding(activeClass);
      const before = world.store.document;
      world.send(down(EMPTY_POINT), down(BOX_BODY), down(OBB_BODY), doubleClick(OBB_BODY));
      expect(world.state).toBe(IDLE);
      expect(world.minted).toBe(1);
      expect(selected(world)).toEqual(["n1"]);
      world.store.undo();
      expect(world.store.document).toBe(before);
      expect(world.store.canUndo).toBe(false);
    });

    it(`${tool}: Escape over shapes drops the whole session and writes nothing`, () => {
      const world = holding(activeClass);
      const before = world.store.document;
      world.send(down(EMPTY_POINT), down(BOX_BODY), { type: "cancel" });
      expect(world.state).toBe(IDLE);
      expect(world.store.document).toBe(before);
      expect(world.minted).toBe(0);
    });
  }

  it("polygon: closing on the first vertex over a shape still closes", () => {
    const world = holding("lane");
    world.send(down(EMPTY_POINT), down(BOX_BODY), down(OBB_BODY), down(EMPTY_POINT));
    expect(world.state).toBe(IDLE);
    expect(world.minted).toBe(1);
  });
});

describe("after a pick, the select tool has the annotation in hand", () => {
  it("the next press on a grip resizes it, and undo and redo restore it", () => {
    const world = holding("sign");
    world.send(down(BOX_BODY), up(BOX_BODY));
    expect(world.store.canUndo).toBe(false);
    const before = world.store.document;
    // The host answers `enter-select` by clearing the active class.
    world.activeClass = null;
    world.send(down(BOX_NW), move([90, 90]), up([90, 90]));
    expect(world.store.document.annotations.get(BOX_ID)?.geometry).toEqual({
      type: "bbox",
      x: 90,
      y: 90,
      width: 90,
      height: 70,
    });
    const resized = world.store.document;
    world.store.undo();
    expect(world.store.document).toBe(before);
    world.store.redo();
    expect(world.store.document).toBe(resized);
  });

  it("the next press on its body moves it as one undo step", () => {
    const world = holding("lane");
    world.dispatch(down(BOX_BODY));
    world.activeClass = null;
    const before = world.store.document;
    world.send(down(BOX_BODY), move([150, 140]), up([150, 140]));
    expect(world.store.document.annotations.get(BOX_ID)?.geometry).toMatchObject({ x: 110, y: 110 });
    world.store.undo();
    expect(world.store.document).toBe(before);
    expect(world.store.canUndo).toBe(false);
  });
});

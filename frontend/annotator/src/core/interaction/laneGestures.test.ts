/**
 * Lane correction on the canvas, through the machine: double-click inserts at
 * the pointed position, a vertex drag moves one vertex, and Alt+press extends
 * the selected lane at its nearer end.
 */

import { describe, expect, it } from "vitest";

import { extendedLaneTo, laneEndToward } from "../geometry/lane";
import { assetTolerances } from "../geometry/tolerance";
import { annotationById, createDocument } from "../state/document";
import { ASSET, SCHEMA } from "../state/_sample";
import { selectAlso, selectOnly } from "../state/selection";
import type { Annotation, Point, PolylineGeometry } from "../types";
import { PATH_ID, World, doubleClick, down, held, move, path, up } from "./_scene";

const BOUNDS = { width: ASSET.width, height: ASSET.height };
const ALT = held("alt");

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

function long(count = 240): PolylineGeometry {
  const points: Point[] = [];
  for (let at = 0; at < count; at += 1) points.push([10 + at * 2, 240 + 100 * Math.sin(at / 20)]);
  return { type: "polyline", points, visibility: points.map((_, at) => (at >= 100 && at < 120 ? 1 : 2)) };
}

function proposal(geometry: PolylineGeometry): Annotation {
  return { ...path(), provenance: "model", model_ref: "lane-model@3", confidence: 0.73, geometry };
}

function world(geometry: PolylineGeometry, extra: readonly Annotation[] = []): World {
  const created = new World(createDocument(ASSET, SCHEMA, [proposal(geometry), ...extra]));
  created.store.select(selectOnly(PATH_ID));
  return created;
}

function lane(at: World): Annotation & { readonly geometry: PolylineGeometry } {
  const found = annotationById(at.store.document, PATH_ID);
  if (found?.geometry.type !== "polyline") throw new Error("not a polyline");
  return found as Annotation & { readonly geometry: PolylineGeometry };
}

/** A press and release, then the browser's double-click: what an adapter sends. */
function dblclick(at: World, point: Point): void {
  at.send(down(point), up(point), down(point), up(point), doubleClick(point));
}

function altClick(at: World, point: Point): void {
  at.send(down(point, "primary", ALT), up(point, "primary", ALT));
}

function expectProvenanceKept(at: World): void {
  expect(lane(at)).toMatchObject({ provenance: "model", model_ref: "lane-model@3", confidence: 0.73, label_class: "path" });
}

describe("double-click inserts at the pointed position", () => {
  it("projects onto the nearest segment, in order after its start vertex, as one undo step", () => {
    const at = world(curved());
    const before = at.store.document;
    dblclick(at, [167, 290]);

    const edited = lane(at).geometry;
    expect(edited.points).toHaveLength(6);
    expect(edited.points.slice(0, 3)).toEqual(curved().points.slice(0, 3));
    expect(edited.points.slice(4)).toEqual(curved().points.slice(3));
    const [x, y] = edited.points[3];
    expect(x).toBeGreaterThan(140);
    expect(x).toBeLessThan(190);
    expect(y).toBeCloseTo(300.5 + ((x - 140) / 50) * (270 - 300.5), 6);
    expectProvenanceKept(at);

    at.store.undo();
    expect(at.store.document).toBe(before);
  });

  it("inherits the preceding vertex's visibility, so an occluded run stays unbroken", () => {
    const at = world(curved());
    dblclick(at, [165, 285]);
    expect(lane(at).geometry.visibility).toEqual([2, 2, 1, 1, 1, 2]);
  });

  it("invents no visibility for a lane that records none", () => {
    const at = world({ ...curved(), visibility: undefined });
    dblclick(at, [165, 285]);
    expect(lane(at).geometry.points).toHaveLength(6);
    expect(lane(at).geometry.visibility).toBeUndefined();
  });

  it("refuses a double-click beyond the edge tolerance, or on a vertex", () => {
    const at = world(curved());
    const before = at.store.document;
    dblclick(at, [165, 250]);
    dblclick(at, [140, 300.5]);
    expect(lane(at).geometry).toEqual(curved());
    expect(at.store.document).toBe(before);
  });

  it("inserts in place on a lane of 240 vertices, zoomed in until its vertices separate", () => {
    const geometry = long();
    const at = world(geometry);
    at.tolerances = assetTolerances(8);
    const a = geometry.points[110];
    const b = geometry.points[111];
    dblclick(at, [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]);
    const edited = lane(at).geometry;
    expect(edited.points).toHaveLength(241);
    expect(edited.points.slice(0, 111)).toEqual(geometry.points.slice(0, 111));
    expect(edited.points.slice(112)).toEqual(geometry.points.slice(111));
    expect(edited.visibility?.[111]).toBe(1);
  });

  it("does not insert when Alt is held, because Alt is the extend gesture", () => {
    const at = world(curved());
    at.dispatch(doubleClick([165, 285], ALT));
    expect(lane(at).geometry).toEqual(curved());
  });
});

describe("a vertex drag is local", () => {
  it("moves only that vertex, clamped, keeping visibility and provenance, as one undo step", () => {
    const at = world(curved());
    const before = at.store.document;
    at.send(down([140, 300.5]), move([900, -50]), up([900, -50]));

    const edited = lane(at).geometry;
    expect(edited.points[2]).toEqual([ASSET.width, 0]);
    expect(edited.points.filter((_, index) => index !== 2)).toEqual(curved().points.filter((_, index) => index !== 2));
    expect(edited.visibility).toEqual(curved().visibility);
    expectProvenanceKept(at);
    at.store.undo();
    expect(at.store.document).toBe(before);
  });
});

describe("Alt+press extends the selected lane", () => {
  it("appends at the end nearer the press, recorded visible, as one undo step", () => {
    const at = world(curved());
    const before = at.store.document;
    altClick(at, [300.5, 240.25]);

    const edited = lane(at).geometry;
    expect(edited.points).toEqual([...curved().points, [300.5, 240.25]]);
    expect(edited.visibility).toEqual([2, 2, 1, 1, 2, 2]);
    expectProvenanceKept(at);
    expect(at.store.selection.has(PATH_ID)).toBe(true);
    at.store.undo();
    expect(at.store.document).toBe(before);
    at.store.redo();
    expect(lane(at).geometry).toEqual(edited);
  });

  it("prepends at the start when that end is nearer", () => {
    const at = world(curved());
    altClick(at, [95, 450]);
    expect(lane(at).geometry.points).toEqual([[95, 450], ...curved().points]);
    expect(lane(at).geometry.visibility).toEqual([2, 2, 2, 1, 1, 2]);
  });

  it("keeps an unrecorded lane unrecorded, and clamps a press beyond the image", () => {
    const at = world({ ...curved(), visibility: undefined });
    altClick(at, [99, 700]);
    expect(lane(at).geometry.points[0]).toEqual([99, ASSET.height]);
    expect(lane(at).geometry.visibility).toBeUndefined();
  });

  it("extends a lane of 240 vertices without disturbing it", () => {
    const geometry = long();
    const at = world(geometry);
    altClick(at, [600, 400]);
    expect(lane(at).geometry.points).toEqual([...geometry.points, [600, 400]]);
  });

  it("consumes a press on the lane's own body and changes nothing", () => {
    const at = world(curved());
    const before = at.store.document;
    altClick(at, [165, 285]);
    expect(at.store.document).toBe(before);
    expect(at.state.type).toBe("idle");
    expect(at.store.selection.has(PATH_ID)).toBe(true);
  });

  it("leaves a press on one of its vertices a drag", () => {
    const at = world(curved());
    at.send(down([250, 255.75], "primary", ALT), move([260, 250]), up([260, 250], "primary", ALT));
    expect(lane(at).geometry.points).toHaveLength(5);
    expect(lane(at).geometry.points[4]).toEqual([260, 250]);
  });

  it("does nothing special without exactly one lane selected", () => {
    const other: Annotation = { ...path(), id: "other", geometry: { ...curved(), points: curved().points.map(([x, y]) => [x + 300, y]) } };
    const none = world(curved());
    none.store.select(new Set());
    altClick(none, [300, 240]);
    expect(lane(none).geometry).toEqual(curved());

    const two = world(curved(), [other]);
    two.store.select(selectAlso(two.store.selection, "other"));
    altClick(two, [300, 100]);
    expect(lane(two).geometry).toEqual(curved());
  });

  it("is a select-tool gesture: an armed drawing tool draws instead", () => {
    const at = world(curved());
    at.activeClass = "path";
    at.dispatch(down([300, 240], "primary", ALT));
    expect(at.state.type).toBe("drawing-polyline");
    expect(lane(at).geometry).toEqual(curved());
  });

  it("a press just past an end, on the line, extends that end and never closes the lane", () => {
    const at = world({ type: "polyline", points: [[100, 100], [200, 100]], visibility: undefined });
    altClick(at, [90, 100]);
    expect(lane(at).geometry.points).toEqual([[90, 100], [100, 100], [200, 100]]);
  });
});

describe("lane end geometry", () => {
  it("picks the nearer end, and refuses a press on the lane short of an end", () => {
    expect(laneEndToward(curved(), [260, 250], 15)).toBe("end");
    expect(laneEndToward(curved(), [100, 410], 15)).toBe("start");
    expect(laneEndToward(curved(), [165, 285], 15)).toBeNull();
    expect(laneEndToward(curved(), [165, 200], 15)).toBe("end");
  });

  it("accepts a press just past an end even inside the tolerance", () => {
    expect(laneEndToward(curved(), [258, 254], 15)).toBe("end");
  });

  it("refuses an extension the clamp lands on the end vertex", () => {
    const edge: PolylineGeometry = { type: "polyline", points: [[5, 5], [0, 0]], visibility: undefined };
    expect(extendedLaneTo(edge, "end", [-20, -20], BOUNDS)).toBeNull();
  });
});

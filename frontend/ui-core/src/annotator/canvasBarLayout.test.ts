/**
 * Where the selected object's bar goes: clear of every drawn chip and leader —
 * its own wherever the tag layout put it, and its neighbours' — trying above,
 * below, then beside, and covering as little as it can when nothing is free.
 */

import { describe, expect, it } from "vitest";

import { BAR_PX, placeObjectBar, type ObjectBarSurroundings, type StageRect } from "./canvasBarLayout";

const STAGE = { width: 1000, height: 700 };
const WIDTH = 120;

/** A 60 × 80 box at (400, 300), its chip on the first step and its leader. */
const EXTENT: StageRect = { x: 400, y: 300, width: 60, height: 80 };
const OWN_CHIP: StageRect = { x: 390, y: 272, width: 80, height: 20 };
const OWN_LEADER: StageRect = { x: 399, y: 292, width: 2, height: 8 };

function around(overrides: Partial<ObjectBarSurroundings> = {}): ObjectBarSurroundings {
  return { extent: EXTENT, width: WIDTH, ceiling: 8, stage: STAGE, own: [OWN_CHIP, OWN_LEADER], others: [], ...overrides };
}

function bar(place: { readonly left: number; readonly top: number }): StageRect {
  return { x: place.left, y: place.top, width: WIDTH, height: BAR_PX };
}

function overlaps(a: StageRect, b: StageRect): boolean {
  return a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height;
}

describe("the selected object's bar", () => {
  it("rides above its subject, centred and clear of its chip, when nothing is in the way", () => {
    const place = placeObjectBar(around());
    expect(place.side).toBe("above");
    expect(place.left).toBe(400 + 30 - WIDTH / 2);
    // 34px above the box: the leader, the chip and 6px of air.
    expect(place.top + BAR_PX).toBe(300 - 34);
  });

  it("clears its own chip when that chip climbed its leader", () => {
    const climbed: StageRect = { x: 390, y: 248, width: 80, height: 20 };
    const leader: StageRect = { x: 399, y: 268, width: 2, height: 32 };
    const place = placeObjectBar(around({ own: [climbed, leader] }));
    expect(place.side).toBe("above");
    expect(overlaps(bar(place), climbed)).toBe(false);
    expect(place.top + BAR_PX).toBeLessThanOrEqual(248 - 6);
  });

  it("goes under its subject when a neighbour's chip sits where it would ride above", () => {
    const neighbour: StageRect = { x: 420, y: 238, width: 90, height: 20 };
    const place = placeObjectBar(around({ others: [neighbour] }));
    expect(place.side).toBe("below");
    expect(overlaps(bar(place), neighbour)).toBe(false);
    expect(place.top).toBeGreaterThanOrEqual(380);
  });

  it("goes beside its subject when chips block both above and below", () => {
    const above: StageRect = { x: 300, y: 200, width: 300, height: 70 };
    const below: StageRect = { x: 300, y: 390, width: 300, height: 60 };
    const place = placeObjectBar(around({ others: [above, below] }));
    expect(place.side).toBe("right");
    expect(place.left).toBe(400 + 60 + 8);
    expect([above, below, OWN_CHIP].some((rect) => overlaps(bar(place), rect))).toBe(false);
  });

  it("with nowhere free, takes the spot covering least, inside the stage", () => {
    const wall: StageRect = { x: 0, y: 0, width: 1000, height: 700 };
    const peek: StageRect = { x: 330, y: 230, width: 40, height: 10 };
    const place = placeObjectBar(around({ others: [wall, peek] }));
    expect(place.left).toBeGreaterThanOrEqual(8);
    expect(place.left + WIDTH).toBeLessThanOrEqual(1000 - 8);
    expect(place.top).toBeGreaterThanOrEqual(8);
    expect(place.top + BAR_PX).toBeLessThanOrEqual(700 - 8);
  });

  it("keeps out of the queue row and inside the stage's edges: under a subject at the top", () => {
    const high: StageRect = { x: 400, y: 30, width: 60, height: 80 };
    const place = placeObjectBar(around({ extent: high, own: [], ceiling: 52 }));
    expect(place.side).toBe("below");
    expect(place.top).toBe(30 + 80 + 34);
  });
});

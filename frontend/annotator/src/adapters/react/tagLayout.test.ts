/**
 * Where a tag goes: up its leader from its shape's corner, out of the frame's
 * edges, out of its neighbours' way, and never onto another shape when it has to
 * go under its own — answered as a decision, never as a position.
 */

import { describe, expect, it } from "vitest";

import { documentFromWire } from "../../core/state/document";
import { EMPTY_SELECTION } from "../../core/state/selection";
import { TAG_RISE_PX, chipAt, chipRect, shapeTagRects, tagPlan } from "./tagFacts";
import { DOT_X_PX, LEADER_PX, layoutTags, layoutZoom, leaderRect, tagRect, textWidth, type TagRequest } from "./tagLayout";

const FRAME = 1000;
const H = 20;

/** A chip on a box at (x, y), w × h, in screen pixels. */
function request(id: string, x: number, y: number, w = 80, h = 120, full = 60): TagRequest {
  return { id, anchor: [x, y], box: { x, y, w, h }, full, compact: 24, height: H };
}

describe("a chip on its own", () => {
  it("floats above its corner, whole, on the shortest leader", () => {
    const one = request("a", 100, 100);
    const placement = layoutTags([one], FRAME).get("a")!;
    expect(placement).toEqual({ side: "above", compact: false, step: 0 });
    // The leader rises straight into the chip's dot.
    expect(tagRect(one, placement, FRAME)).toEqual({ x: 100 - DOT_X_PX, y: 100 - LEADER_PX - H, w: 60, h: H });
    expect(leaderRect(one, placement)).toEqual({ x: 99, y: 100 - LEADER_PX, w: 2, h: LEADER_PX });
    expect(TAG_RISE_PX).toBe(LEADER_PX + H);
  });

  it("goes under its shape at the frame's top edge, hanging from the bottom-left corner", () => {
    const one = request("a", 100, 4, 30, 30);
    const placement = layoutTags([one], FRAME).get("a")!;
    expect(placement.side).toBe("below");
    expect(tagRect(one, placement, FRAME).y).toBe(4 + 30 + LEADER_PX);
  });

  it("stays inside the frame's right edge, and its leader still meets the corner", () => {
    const one = request("a", 980, 100);
    const placement = layoutTags([one], FRAME).get("a")!;
    expect(tagRect(one, placement, FRAME).x).toBe(FRAME - one.full);
    expect(leaderRect(one, placement).x).toBe(979);
  });
});

describe("chips that would collide", () => {
  it("lets the first keep its spot and collapses the second to its number", () => {
    const placements = layoutTags([request("a", 100, 100), request("b", 50, 100)], FRAME);
    expect(placements.get("a")).toEqual({ side: "above", compact: false, step: 0 });
    expect(placements.get("b")).toEqual({ side: "above", compact: true, step: 0 });
  });

  it("climbs its leader a step at a time before it gives up the space above the shape", () => {
    const placements = layoutTags(
      [request("a", 100, 100), request("b", 110, 100, 20, 20), request("c", 105, 100, 20, 20)],
      FRAME,
    );
    expect(placements.get("c")?.side).toBe("above");
    expect(placements.get("c")?.step).toBeGreaterThanOrEqual(1);
  });

  it("never goes under its shape onto another shape: it takes its corner collapsed instead", () => {
    // Four chips claim every step above the corner; under `d` lies `e`'s box.
    const crowd = [0, 1, 2, 3].map((step) => request(`s${step}`, 100, 100 - step * 24, 10, 10, 200));
    const d = request("d", 100, 100, 40, 40);
    const e: TagRequest = { ...request("e", 90, 150, 120, 120), anchor: [400, 400] };
    const placements = layoutTags([...crowd, e, d], FRAME);
    const placed = placements.get("d")!;
    const chip = tagRect(d, placed, FRAME);
    const onNeighbour = chip.x < e.box.x + e.box.w && e.box.x < chip.x + chip.w && chip.y < e.box.y + e.box.h && e.box.y < chip.y + chip.h;
    expect(onNeighbour).toBe(false);
  });

  it("does go under its shape when the spot there is clear", () => {
    const crowd = [0, 1, 2, 3].map((step) => request(`s${step}`, 100, 100 - step * 24, 10, 10, 200));
    const d = request("d", 100, 100, 40, 40);
    expect(layoutTags([...crowd, d], FRAME).get("d")?.side).toBe("below");
  });

  it("leaves out a droppable chip with nowhere free, and keeps a chip that is not droppable", () => {
    const crowd = [0, 1, 2, 3].map((step) => request(`s${step}`, 100, 100 - step * 24, 10, 10, 200));
    const e: TagRequest = { ...request("e", 90, 150, 120, 120), anchor: [400, 400] };
    const dropped = layoutTags([...crowd, e, { ...request("d", 100, 100, 40, 40), droppable: true }], FRAME);
    expect(dropped.has("d")).toBe(false);
    expect(dropped.has("s0")).toBe(true);
    const kept = layoutTags([...crowd, e, request("d", 100, 100, 40, 40)], FRAME);
    expect(kept.get("d")).toEqual({ side: "above", compact: true, step: 0 });
  });

  it("answers the same decisions at a zoom that moves nothing, so a memo can hold", () => {
    const at = (zoom: number): unknown =>
      [...layoutTags([request("a", 100 * zoom, 100 * zoom), request("b", 400 * zoom, 300 * zoom)], FRAME * zoom)];
    expect(at(1)).toEqual(at(1.2));
  });
});

const SCHEMA = { project_id: "p", version: 1, classes: [{ name: "car", geometries: ["bbox"], color: "#f97316", attributes: [] }] };

function box(id: string, x: number, y: number): unknown {
  return {
    id,
    asset_id: "asset",
    label_class: "car",
    schema_version: 1,
    geometry: { type: "bbox", x, y, width: 60, height: 60 },
    attributes: {},
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
  };
}

describe("the chip under a point", () => {
  const document = documentFromWire({ asset: { id: "asset", width: 1000, height: 800 }, schema: SCHEMA, annotations: [box("a", 100, 200), box("b", 600, 400)] });
  const input = { document, selection: EMPTY_SELECTION, hiddenIds: new Set<string>() };

  it("names the object whose chip is drawn there, at the live zoom, and nothing beside it", () => {
    for (const zoom of [0.5, 1, 1.3, 2]) {
      const plan = tagPlan(input, layoutZoom(zoom));
      const fact = plan.facts.find((one) => one.request.id === "b")!;
      const rect = chipRect(plan, fact, zoom)!;
      expect(chipAt(plan, zoom, rect.x + rect.w / 2, rect.y + rect.h / 2)?.request.id).toBe("b");
      // On the shape itself, under the chip, is the shape's, not the chip's.
      expect(chipAt(plan, zoom, 630 * zoom, 430 * zoom)).toBeNull();
    }
  });

  it("is where the obstacles the wait chip avoids say it is", () => {
    const plan = tagPlan(input, layoutZoom(1.3));
    const fact = plan.facts.find((one) => one.request.id === "a")!;
    expect(shapeTagRects(input, 1.3)).toContainEqual(chipRect(plan, fact, 1.3));
  });

  it("forgets a hidden object's chip", () => {
    const plan = tagPlan({ ...input, hiddenIds: new Set(["b"]) }, 1);
    expect(plan.facts.map((one) => one.request.id)).toEqual(["a"]);
  });
});

describe("a selected shape's grips", () => {
  it("leave the selected box's own chip on its first step, where the object bar expects it", () => {
    const document = documentFromWire({ asset: { id: "asset", width: 1000, height: 800 }, schema: SCHEMA, annotations: [box("a", 100, 200)] });
    const plan = tagPlan({ document, selection: new Set(["a"]), hiddenIds: new Set<string>() }, 1);
    expect(plan.placements.get("a")).toEqual({ side: "above", compact: false, step: 0 });
  });

  it("keep every chip off them — a small rotated box's rotation grip most of all", () => {
    const rotated = {
      ...(box("r", 0, 0) as Record<string, unknown>),
      geometry: { type: "obb", cx: 300, cy: 300, width: 40, height: 30, angle: 0 },
    };
    const document = documentFromWire({ asset: { id: "asset", width: 1000, height: 800 }, schema: { ...SCHEMA, classes: [{ ...SCHEMA.classes[0]!, geometries: ["obb"] }] }, annotations: [rotated] });
    const plan = tagPlan({ document, selection: new Set(["r"]), hiddenIds: new Set<string>() }, 1);
    const chip = chipRect(plan, plan.facts[0]!, 1)!;
    // The rotation grip rides 24px above the top side's middle: (300, 261).
    const grip = { x: 300, y: 300 - 15 - 24 };
    const clear = grip.x < chip.x - 6 || grip.x > chip.x + chip.w + 6 || grip.y < chip.y - 6 || grip.y > chip.y + chip.h + 6;
    expect(clear).toBe(true);
  });
});

describe("a text's width, estimated", () => {
  it("runs a digit wider than a narrow letter, and grows with the text", () => {
    expect(textWidth("1")).toBeGreaterThan(textWidth("i"));
    expect(textWidth("person")).toBeGreaterThan(textWidth("bag"));
  });
});

describe("the zoom tags are laid out at", () => {
  it("steps by √2, rounding down, so a notch inside a step changes nothing", () => {
    expect(layoutZoom(1)).toBe(1);
    expect(layoutZoom(1.3)).toBe(1);
    expect(layoutZoom(1.5)).toBeCloseTo(Math.SQRT2);
    expect(layoutZoom(0.34)).toBeCloseTo(0.25);
    expect(layoutZoom(0.36)).toBeCloseTo(Math.SQRT1_2 / 2);
  });
});

describe("a crowd of shapes", () => {
  const crowd = Array.from({ length: 60 }, (_unused, index) => box(`n${index}`, 100 + (index % 4) * 6, 100 + (index % 5) * 6));
  const document = documentFromWire({ asset: { id: "asset", width: 1000, height: 800 }, schema: SCHEMA, annotations: crowd });

  it("draws fewer names than shapes, and a dropped chip answers no press", () => {
    const plan = tagPlan({ document, selection: EMPTY_SELECTION, hiddenIds: new Set<string>() }, 1);
    expect(plan.placements.size).toBeLessThan(plan.facts.length);
    const dropped = plan.facts.find((one) => !plan.placements.has(one.request.id))!;
    expect(chipRect(plan, dropped, 1)).toBeNull();
    const anchor = dropped.request.anchor;
    expect(chipAt(plan, 1, anchor[0], anchor[1] - 18)?.request.id).not.toBe(dropped.request.id);
  });

  it("always draws a selected shape's name", () => {
    const selection = new Set(["n59"]);
    const plan = tagPlan({ document, selection, hiddenIds: new Set<string>() }, 1);
    expect(plan.placements.has("n59")).toBe(true);
  });
});

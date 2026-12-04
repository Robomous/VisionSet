/**
 * The wait on the picture: which region the sweep reads for each kind of ask,
 * what the chip says, and that it is there only while a request is out.
 */

import { DOT_X_PX, LEADER_PX } from "@visionset/annotator/react";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import type { JSX } from "react";

import {
  AnnotatorStore,
  IDENTITY_VIEWPORT,
  answered,
  armed,
  detecting,
  documentFromWire,
  EMPTY_SELECTION,
  withPoint,
  type SuggestionState,
  type Viewport,
} from "@visionset/annotator";
import { stubResizeObserver } from "../testing/resizeObserver.js";

import { CanvasSuggestionWait } from "./CanvasSuggestionWait";
import { CLICK_REACH_PX, chipSize, placeChip, searchRegion, waitObstacles, waitWords, type ScreenRect } from "./suggestWait";

beforeEach(() => {
  stubResizeObserver();
});

const SCHEMA = {
  project_id: "11111111-1111-4111-8111-111111111111",
  version: 1,
  classes: [{ name: "vehicle", geometries: ["bbox", "polygon"], color: "#38bdf8", attributes: [] }],
};

function storeWith(...boxes: readonly { readonly x: number; readonly y: number; readonly width: number; readonly height: number }[]): AnnotatorStore {
  return new AnnotatorStore(
    documentFromWire({
      asset: { id: "asset-1", width: 640, height: 480 },
      schema: SCHEMA,
      annotations: boxes.map((box, index) => ({
        id: `a${index}`,
        asset_id: "asset-1",
        label_class: "vehicle",
        schema_version: 1,
        geometry: { type: "bbox", ...box },
        attributes: {},
        provenance: "human",
        model_ref: null,
        confidence: null,
        job_id: null,
        inference: null,
      })),
    }),
  );
}

function wait(session: SuggestionState | null, overrides: { view?: Viewport | null; escalated?: boolean; store?: AnnotatorStore } = {}): JSX.Element {
  return (
    <CanvasSuggestionWait
      session={session}
      view={overrides.view === undefined ? IDENTITY_VIEWPORT : overrides.view}
      asset={ASSET}
      color="#8b5cf6"
      escalated={overrides.escalated ?? false}
      store={overrides.store ?? storeWith()}
      hiddenIds={new Set()}
    />
  );
}

function intersects(a: ScreenRect, b: ScreenRect): boolean {
  return a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height;
}

const ASSET = { width: 640, height: 480 };

function asked(at: readonly [number, number] = [100, 120]) {
  return withPoint(armed("vehicle"), at, "positive");
}

describe("the region a model is reading", () => {
  it("is a screen-sized neighbourhood around the click, the same at every zoom", () => {
    const near = searchRegion(asked([320, 240]), IDENTITY_VIEWPORT, ASSET);
    expect(near).toEqual({ x: 320 - CLICK_REACH_PX, y: 240 - CLICK_REACH_PX, width: 2 * CLICK_REACH_PX, height: 2 * CLICK_REACH_PX });

    const zoomed: Viewport = { ...IDENTITY_VIEWPORT, zoom: 2 };
    const far = searchRegion(asked([160, 120]), zoomed, ASSET);
    expect(far?.width).toBe(2 * CLICK_REACH_PX);
    expect(far?.height).toBe(2 * CLICK_REACH_PX);
  });

  it("is clipped to the picture near its edge", () => {
    const corner = searchRegion(asked([10, 10]), IDENTITY_VIEWPORT, ASSET);
    expect(corner).toEqual({ x: 0, y: 0, width: 10 + CLICK_REACH_PX, height: 10 + CLICK_REACH_PX });
  });

  it("is the held proposal's box, with a little air, on a refine", () => {
    const first = asked();
    const shown = answered(first, first.serial, {
      modelRef: "m",
      confidence: 0.9,
      suggestions: [
        { geometry: { type: "bbox", x: 200, y: 100, width: 40, height: 30 }, confidence: 0.9, modelRef: "m", contour: [] },
      ],
      parameters: [],
    });
    const refining = withPoint(shown, [210, 110], "positive");
    expect(searchRegion(refining, IDENTITY_VIEWPORT, ASSET)).toEqual({ x: 184, y: 84, width: 72, height: 62 });
  });

  it("is the whole frame for Detect all", () => {
    expect(searchRegion(detecting(armed("vehicle")), IDENTITY_VIEWPORT, ASSET)).toEqual({
      x: 0,
      y: 0,
      width: 640,
      height: 480,
    });
  });
});

describe("the chip's words", () => {
  it("says what it is doing, and once the wait is long, why", () => {
    expect(waitWords(asked(), false)).toEqual({ phrase: "Looking at that…", reason: null });
    expect(waitWords(asked(), true).phrase).toBe("Still looking…");
    expect(waitWords(asked(), true).reason).toContain("first click on a frame is the slow one");
    expect(waitWords(detecting(armed("vehicle")), false).phrase).toBe("Detecting every “vehicle”…");
  });
});

describe("where the chip goes", () => {
  const REGION: ScreenRect = { x: 200, y: 200, width: 192, height: 192 };
  const CHIP = { width: 130, height: 28 };
  const STAGE = { width: 1000, height: 800 };

  it("sits under the region, centred, when nothing is there", () => {
    expect(placeChip(REGION, "click", CHIP, STAGE, [])).toEqual({ x: 231, y: 400, side: "below" });
  });

  it("moves to the next free side when a tag is under the region", () => {
    const tag: ScreenRect = { x: 250, y: 402, width: 80, height: 18 };
    const place = placeChip(REGION, "click", CHIP, STAGE, [tag]);
    expect(place.side).toBe("above");
    expect(intersects({ ...CHIP, x: place.x, y: place.y }, tag)).toBe(false);
  });

  it("goes beside the region when above and below are both taken", () => {
    const below: ScreenRect = { x: 150, y: 400, width: 300, height: 40 };
    const above: ScreenRect = { x: 150, y: 150, width: 300, height: 45 };
    expect(placeChip(REGION, "click", CHIP, STAGE, [below, above]).side).toBe("right");
  });

  it("never covers the region it is talking about, and stays inside the stage", () => {
    const low: ScreenRect = { x: 400, y: 700, width: 192, height: 92 };
    const place = placeChip(low, "click", CHIP, STAGE, []);
    expect(intersects({ ...CHIP, x: place.x, y: place.y }, low)).toBe(false);
    expect(place.y + CHIP.height).toBeLessThanOrEqual(STAGE.height - 8);
  });

  it("for Detect all, slides along the frame's top before it drops to the bottom", () => {
    const frame: ScreenRect = { x: 0, y: 0, width: 1000, height: 600 };
    const centreTag: ScreenRect = { x: 450, y: 10, width: 100, height: 20 };
    const place = placeChip(frame, "frame", CHIP, STAGE, [centreTag]);
    expect(place.side).toBe("top");
    expect(intersects({ ...CHIP, x: place.x, y: place.y }, centreTag)).toBe(false);
  });

  it("covers as little as it can when every spot is taken", () => {
    const everywhere: ScreenRect = { x: 0, y: 0, width: 1000, height: 800 };
    expect(placeChip(REGION, "click", CHIP, STAGE, [everywhere]).side).toBe("below");
  });

  it("estimates a wider, two-line chip once it explains the wait", () => {
    expect(chipSize("Looking at that…", null).height).toBeLessThan(chipSize("Still looking…", "why").height);
    expect(chipSize("Still looking…", "why").width).toBe(256);
  });
});

describe("what the chip keeps clear of", () => {
  it("is every shape's tag where the tag layer puts it, from the same pure layout", () => {
    const store = storeWith({ x: 100, y: 200, width: 60, height: 40 });
    const rects = waitObstacles({
      session: asked([300, 300]),
      view: IDENTITY_VIEWPORT,
      document: store.document,
      selection: EMPTY_SELECTION,
      hiddenIds: new Set(),
      readOnly: false,
      stage: null,
    });
    // One chip floating above the box's top-left corner, and its leader down to it.
    expect(rects).toHaveLength(2);
    const [chip, leader] = rects;
    expect(chip?.x).toBe(100 - DOT_X_PX);
    expect((chip?.y ?? 0) + (chip?.height ?? 0)).toBe(200 - LEADER_PX);
    expect((leader?.y ?? 0) + (leader?.height ?? 0)).toBe(200);
  });

  it("leaves a hidden shape's tag out, and takes in the selected object's bar", () => {
    const store = storeWith({ x: 100, y: 200, width: 60, height: 40 });
    const around = {
      session: asked([300, 300]),
      view: IDENTITY_VIEWPORT,
      document: store.document,
      readOnly: false,
      stage: null,
    };
    expect(waitObstacles({ ...around, selection: EMPTY_SELECTION, hiddenIds: new Set(["a0"]) })).toHaveLength(0);
    const selected = waitObstacles({ ...around, selection: new Set(["a0"]), hiddenIds: new Set() });
    // The chip, its leader and the bar.
    expect(selected).toHaveLength(3);
  });
});

describe("the overlay", () => {
  it("draws the sweep and the chip while a request is out, inert and hidden from assistive technology", () => {
    render(wait(asked()));
    const layer = screen.getByTestId("suggest-wait");
    expect(layer.getAttribute("aria-hidden")).toBe("true");
    expect(layer.className).toContain("pointer-events-none");
    expect(screen.getByTestId("suggest-wait-region").getAttribute("data-kind")).toBe("click");
    expect(screen.getByTestId("suggest-wait-chip").textContent).toBe("Looking at that…");
  });

  it("puts the chip off a tag that sits under the clicked region", () => {
    // A box whose tag hangs just below the click's neighbourhood: the chip goes elsewhere.
    render(wait(asked([320, 140]), { store: storeWith({ x: 280, y: 260, width: 60, height: 40 }) }));
    expect(screen.getByTestId("suggest-wait-chip").getAttribute("data-side")).not.toBe("below");
  });

  it("adds the reason once the host's clock says the wait is long", () => {
    render(wait(asked(), { escalated: true }));
    expect(screen.getByTestId("suggest-wait-chip").textContent).toContain("Still looking…");
    expect(screen.getByTestId("suggest-wait-chip").textContent).toContain("refining after it is quick");
  });

  it("draws nothing when nothing is being asked, or before the stage has a view", () => {
    const { rerender } = render(wait(armed("vehicle")));
    expect(screen.queryByTestId("suggest-wait")).toBeNull();
    rerender(wait(asked(), { view: null }));
    expect(screen.queryByTestId("suggest-wait")).toBeNull();
    rerender(wait(null));
    expect(screen.queryByTestId("suggest-wait")).toBeNull();
  });
});

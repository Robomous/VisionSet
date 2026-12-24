/**
 * The precision panel against a real `AnnotatorStore`, mounted where the page
 * mounts it: typed values, nudge, stepped rotation, polygon vertex work,
 * simplify, split and merge, each one undo step, and every control off in the
 * read-only mode.
 */

import {
  AnnotatorStore,
  documentFromWire,
  selectOnly,
  selectionOf,
  type BboxGeometry,
  type ObbGeometry,
  type PolygonGeometry,
} from "@visionset/annotator";
import { AnnotatorCanvas } from "@visionset/annotator/react";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useState, type JSX } from "react";

import { TooltipProvider } from "@robomous/ui-core";

import { AnnotatorPanel } from "./AnnotatorPanel";
import { runSelectionNudge, selectionNudgeBindings } from "./selectionNudge";
import { stubResizeObserver } from "../testing/resizeObserver.js";

beforeEach(() => {
  stubResizeObserver();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

const SCHEMA = {
  project_id: "11111111-1111-4111-8111-111111111111",
  version: 1,
  classes: [
    { name: "vehicle", geometries: ["bbox"], color: "#38bdf8", attributes: [] },
    { name: "ship", geometries: ["obb"], color: "#a855f7", attributes: [] },
    { name: "field", geometries: ["polygon"], color: "#f97316", attributes: [] },
    { name: "road", geometries: ["polygon"], color: "#22c55e", attributes: [] },
    { name: "daytime", geometries: ["classification_tag"], color: "#a3e635", attributes: [] },
  ],
};

const DENSE: PolygonGeometry = {
  type: "polygon",
  points: [
    [100, 100],
    [150, 101],
    [200, 100],
    [250, 99],
    [300, 100],
    [300, 300],
    [100, 300],
  ],
};

function wire(id: string, labelClass: string, geometry: unknown, extra: Record<string, unknown> = {}): unknown {
  return {
    id,
    asset_id: "asset-1",
    label_class: labelClass,
    schema_version: 1,
    geometry,
    attributes: {},
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
    ...extra,
  };
}

const BOX = wire("box", "vehicle", { type: "bbox", x: 10, y: 20, width: 30, height: 40 }, { provenance: "model", model_ref: "det@1", confidence: 0.8 });
const SHIP = wire("ship", "ship", { type: "obb", cx: 500, cy: 400, width: 80, height: 20, angle: Math.PI / 6 });
const POLY = wire("poly", "field", DENSE);
const LEFT = wire("left", "field", { type: "polygon", points: [[400, 100], [500, 100], [500, 200], [400, 200]] });
const RIGHT = wire("right", "field", { type: "polygon", points: [[500, 100], [600, 100], [600, 200], [500, 200]] });
const FAR = wire("far", "field", { type: "polygon", points: [[700, 600], [800, 600], [800, 700]] });
const TAG = wire("tag", "daytime", { type: "classification_tag" });

function storeOf(annotations: readonly unknown[], selected: readonly string[]): AnnotatorStore {
  const store = new AnnotatorStore(
    documentFromWire({ asset: { id: "asset-1", width: 1000, height: 800 }, schema: SCHEMA, annotations }),
  );
  store.select(selectionOf(selected));
  return store;
}

function Panel({ store, readOnly = false }: { readonly store: AnnotatorStore; readonly readOnly?: boolean }): JSX.Element {
  const [snapping, setSnapping] = useState(false);
  return (
    <TooltipProvider>
      <AnnotatorPanel
        store={store}
        hiddenIds={new Set()}
        onHiddenChange={vi.fn()}
        activeClass={null}
        onActivateClass={vi.fn()}
        readOnly={readOnly}
        snapping={{ on: snapping, onChange: setSnapping }}
      />
    </TooltipProvider>
  );
}

const geometryOf = <G,>(store: AnnotatorStore, id: string): G => store.document.annotations.get(id)?.geometry as G;

async function typeInto(testId: string, text: string): Promise<HTMLInputElement> {
  const field = screen.getByTestId<HTMLInputElement>(testId);
  await userEvent.clear(field);
  await userEvent.type(field, text);
  return field;
}

describe("typed box values", () => {
  it("commits a field on Enter as one undo step and keeps the provenance", async () => {
    const store = storeOf([BOX], ["box"]);
    render(<Panel store={store} />);
    const before = store.document;
    await typeInto("precision-bbox-width", "55.5");
    expect(store.document).toBe(before);
    await userEvent.keyboard("{Enter}");
    expect(geometryOf<BboxGeometry>(store, "box")).toEqual({ type: "bbox", x: 10, y: 20, width: 55.5, height: 40 });
    expect(store.document.annotations.get("box")).toMatchObject({ provenance: "model", model_ref: "det@1", confidence: 0.8 });
    store.undo();
    expect(store.document).toBe(before);
  });

  it("commits on leaving the field", async () => {
    const store = storeOf([BOX], ["box"]);
    render(<Panel store={store} />);
    await typeInto("precision-bbox-x", "12");
    await userEvent.tab();
    expect(geometryOf<BboxGeometry>(store, "box").x).toBe(12);
  });

  it("puts the value back on Escape and changes nothing", async () => {
    const store = storeOf([BOX], ["box"]);
    render(<Panel store={store} />);
    const before = store.document;
    const field = await typeInto("precision-bbox-y", "70");
    await userEvent.keyboard("{Escape}");
    expect(field.value).toBe("20");
    field.blur();
    expect(store.document).toBe(before);
    expect(store.canUndo).toBe(false);
  });

  it("refuses a value that is not a number, with the reason beside it, and sends nothing", async () => {
    const store = storeOf([BOX], ["box"]);
    render(<Panel store={store} />);
    const before = store.document;
    const field = await typeInto("precision-bbox-width", "abc");
    await userEvent.keyboard("{Enter}");
    expect(store.document).toBe(before);
    expect(field.getAttribute("aria-invalid")).toBe("true");
    const error = screen.getByTestId("precision-bbox-error");
    expect(error.textContent).toBe("Enter a number.");
    expect(error.getAttribute("data-refusal")).toBe("non-finite");
  });

  it("refuses a value past the image edge rather than clamping it", async () => {
    const store = storeOf([BOX], ["box"]);
    render(<Panel store={store} />);
    await typeInto("precision-bbox-x", "990");
    await userEvent.keyboard("{Enter}");
    expect(geometryOf<BboxGeometry>(store, "box").x).toBe(10);
    expect(screen.getByTestId("precision-bbox-error").textContent).toMatch(/outside the image/);
  });
});

describe("typed rotated box values and stepped rotation", () => {
  it("sets the angle in degrees and says the values are canonical", async () => {
    const store = storeOf([SHIP], ["ship"]);
    render(<Panel store={store} />);
    expect(screen.getByTestId<HTMLInputElement>("precision-obb-angleDegrees").value).toBe("30");
    expect(screen.getByTestId("precision-obb-canonical").textContent).toMatch(/width is the longer side/);
    await typeInto("precision-obb-angleDegrees", "-45");
    await userEvent.keyboard("{Enter}");
    expect(geometryOf<ObbGeometry>(store, "ship").angle).toBeCloseTo(-Math.PI / 4);
  });

  // jsdom measures nothing: these hold the layout that leaves a value room in the w-64 panel.
  it("gives its long labels a row each, so a value has the panel's width", () => {
    render(<Panel store={storeOf([SHIP], ["ship"])} />);
    const field = screen.getByTestId("precision-obb-cx");
    expect(field.closest("label")!.parentElement!.className).toContain("grid-cols-1");
  });

  it("keeps a box's one-letter labels as narrow as a letter, two fields to a row", () => {
    render(<Panel store={storeOf([BOX], ["box"])} />);
    const label = screen.getByTestId("precision-bbox-x").closest("label")!;
    expect(label.parentElement!.className).toContain("grid-cols-2");
    expect(label.firstElementChild!.className.split(" ")).toContain("w-3");
  });

  it("swaps a typed height above the width into the canonical spelling", async () => {
    const store = storeOf([SHIP], ["ship"]);
    render(<Panel store={store} />);
    await typeInto("precision-obb-height", "120");
    await userEvent.keyboard("{Enter}");
    const ship = geometryOf<ObbGeometry>(store, "ship");
    expect([ship.width, ship.height]).toEqual([120, 80]);
    expect(screen.getByTestId<HTMLInputElement>("precision-obb-width").value).toBe("120");
  });

  it("turns by the chosen step, landing on its multiples, one undo step each", async () => {
    const store = storeOf([SHIP], ["ship"]);
    render(<Panel store={store} />);
    await userEvent.click(screen.getByRole("radio", { name: "90° step" }));
    await userEvent.click(screen.getByTestId("precision-rotate-cw"));
    expect(geometryOf<ObbGeometry>(store, "ship").angle).toBeCloseTo(-Math.PI / 2 + 0);
    await userEvent.click(screen.getByRole("radio", { name: "1° step" }));
    await userEvent.click(screen.getByTestId("precision-rotate-ccw"));
    expect((geometryOf<ObbGeometry>(store, "ship").angle * 180) / Math.PI).toBeCloseTo(89);
    store.undo();
    store.undo();
    expect(geometryOf<ObbGeometry>(store, "ship").angle).toBeCloseTo(Math.PI / 6);
  });
});

describe("nudging the selection", () => {
  it("moves a multi-selection by one press, undone in one step", async () => {
    const store = storeOf([BOX, POLY], ["box", "poly"]);
    render(<Panel store={store} />);
    const before = store.document;
    expect(screen.getByTestId("precision-count").textContent).toBe("2 selected");
    expect(screen.queryByTestId("precision-bbox-fields")).toBeNull();
    await userEvent.click(screen.getByTestId("precision-nudge-right"));
    expect(geometryOf<BboxGeometry>(store, "box").x).toBe(11);
    expect(geometryOf<PolygonGeometry>(store, "poly").points[0]).toEqual([101, 100]);
    store.undo();
    expect(store.document).toBe(before);
  });

  it("answers the arrows on the canvas while bound, ten pixels with Shift, one step a press", () => {
    const store = storeOf([BOX, POLY], ["box", "poly"]);
    const bindings = selectionNudgeBindings(store.document, store.selection, false);
    render(
      <AnnotatorCanvas
        store={store}
        imageSrc="blob:frame"
        activeClass={null}
        onActivateClass={vi.fn()}
        bindings={bindings}
        onHostAction={(name) => runSelectionNudge(store, name, false)}
      />,
    );
    const root = screen.getByTestId("annotator-root");
    fireEvent.keyDown(root, { key: "ArrowDown" });
    fireEvent.keyDown(root, { key: "ArrowLeft", shiftKey: true });
    expect(geometryOf<BboxGeometry>(store, "box")).toMatchObject({ x: 0, y: 21 });
    store.undo();
    expect(geometryOf<BboxGeometry>(store, "box")).toMatchObject({ x: 10, y: 21 });
  });

  it("leaves the arrows to the frame stepper when nothing can move", () => {
    const store = storeOf([BOX, TAG], ["box", "tag"]);
    expect(selectionNudgeBindings(store.document, store.selection, false)).toHaveLength(0);
    expect(selectionNudgeBindings(store.document, selectOnly("box"), true)).toHaveLength(0);
  });
});

describe("a mixed selection", () => {
  it("withholds rotation unless every shape is a rotated box, saying why", () => {
    const store = storeOf([BOX, SHIP], ["box", "ship"]);
    render(<Panel store={store} />);
    const rotate = screen.getByTestId("precision-rotate-cw");
    expect(rotate.getAttribute("aria-disabled")).toBe("true");
    expect(rotate.getAttribute("aria-label")).toMatch(/every selected shape is a rotated box/);
    expect(screen.getByTestId("precision-nudge-left").getAttribute("aria-disabled")).toBeNull();
  });

  it("withholds the nudge when a tag is selected", async () => {
    const store = storeOf([BOX, TAG], ["box", "tag"]);
    render(<Panel store={store} />);
    const before = store.document;
    const nudge = screen.getByTestId("precision-nudge-left");
    expect(nudge.getAttribute("aria-label")).toMatch(/tag in the selection/);
    await userEvent.click(nudge);
    expect(store.document).toBe(before);
  });
});

describe("align and distribute", () => {
  const A = wire("a", "vehicle", { type: "bbox", x: 100, y: 50, width: 40, height: 40 }, { provenance: "model", model_ref: "det@1", confidence: 0.8, job_id: "job-1" });
  const B = wire("b", "vehicle", { type: "bbox", x: 200, y: 120, width: 60, height: 40 });
  const C = wire("c", "vehicle", { type: "bbox", x: 500, y: 300, width: 20, height: 20 });

  it("is not offered for one shape", () => {
    render(<Panel store={storeOf([A], ["a"])} />);
    expect(screen.queryByTestId("precision-align-left")).toBeNull();
  });

  it("aligns two shapes as one undo step and keeps provenance, but withholds spacing", async () => {
    const store = storeOf([A, B], ["a", "b"]);
    render(<Panel store={store} />);
    const before = store.document;
    const distribute = screen.getByTestId("precision-distribute-horizontal");
    expect(distribute.getAttribute("aria-disabled")).toBe("true");
    expect(distribute.getAttribute("aria-label")).toMatch(/at least three shapes/);
    await userEvent.click(screen.getByTestId("precision-align-left"));
    expect(geometryOf<BboxGeometry>(store, "b").x).toBe(100);
    expect(store.document.annotations.get("a")).toMatchObject({ provenance: "model", model_ref: "det@1", confidence: 0.8, job_id: "job-1" });
    store.undo();
    expect(store.document).toBe(before);
  });

  it("spaces three shapes evenly as one undo step", async () => {
    const store = storeOf([A, B, C], ["a", "b", "c"]);
    render(<Panel store={store} />);
    const before = store.document;
    await userEvent.click(screen.getByTestId("precision-distribute-horizontal"));
    expect(["a", "b", "c"].map((id) => geometryOf<BboxGeometry>(store, id).x)).toEqual([100, 290, 500]);
    store.undo();
    expect(store.document).toBe(before);
  });

  it("explains a refusal and changes nothing", async () => {
    const store = storeOf([A, wire("o", "ship", { type: "obb", cx: 5, cy: 100, width: 80, height: 40, angle: 0 })], ["a", "o"]);
    render(<Panel store={store} />);
    const before = store.document;
    await userEvent.click(screen.getByTestId("precision-align-left"));
    expect(store.document).toBe(before);
    expect(screen.getByTestId("precision-refusal").textContent).toMatch(/outside the image/);
  });

  it("withholds both when a tag is selected", () => {
    render(<Panel store={storeOf([A, B, TAG], ["a", "b", "tag"])} />);
    expect(screen.getByTestId("precision-align-left").getAttribute("aria-disabled")).toBe("true");
    expect(screen.getByTestId("precision-distribute-vertical").getAttribute("aria-disabled")).toBe("true");
  });
});

describe("the polygon's vertices", () => {
  it("steps, inserts, nudges with Alt+arrow and deletes, each one undo step", async () => {
    const store = storeOf([POLY], ["poly"]);
    render(<Panel store={store} />);
    const before = store.document;
    await userEvent.click(screen.getByTestId("polygon-prev"));
    expect(screen.getByTestId("polygon-vertex-status").textContent).toBe("7 / 7");
    expect(store.getSnapshot().highlightedVertex).toEqual({ id: "poly", index: 6 });
    await userEvent.click(screen.getByTestId("polygon-insert"));
    expect(geometryOf<PolygonGeometry>(store, "poly").points[7]).toEqual([100, 200]);
    screen.getByTestId("vertex-toggle-6").focus();
    await userEvent.keyboard("{Alt>}{ArrowUp}{/Alt}");
    expect(geometryOf<PolygonGeometry>(store, "poly").points[6]).toEqual([100, 299]);
    await userEvent.click(screen.getByTestId("polygon-delete-vertex"));
    expect(geometryOf<PolygonGeometry>(store, "poly").points).toHaveLength(7);
    store.undo();
    store.undo();
    store.undo();
    expect(store.document).toBe(before);
  });

  it("refuses to delete below three vertices, with the reason", () => {
    const store = storeOf([FAR], ["far"]);
    render(<Panel store={store} />);
    expect(screen.getByTestId("polygon-delete-vertex").getAttribute("aria-label")).toMatch(/at least three vertices/);
  });

  it("toggles snapping for dragged vertices", async () => {
    const store = storeOf([POLY], ["poly"]);
    render(<Panel store={store} />);
    const snap = screen.getByTestId("polygon-snapping");
    expect(snap.getAttribute("aria-checked")).toBe("false");
    await userEvent.click(snap);
    expect(screen.getByTestId("polygon-snapping").getAttribute("aria-checked")).toBe("true");
  });
});

describe("simplify", () => {
  it("previews outside the history, and Cancel leaves the history clean", async () => {
    const store = storeOf([POLY], ["poly"]);
    render(<Panel store={store} />);
    const before = store.document;
    expect(screen.getByTestId("polygon-simplify-counts").textContent).toBe("7 → 4 vertices");
    await userEvent.click(screen.getByTestId("polygon-simplify-preview"));
    expect(store.document).toBe(before);
    expect((store.preview?.annotations.get("poly")?.geometry as PolygonGeometry).points).toHaveLength(4);
    await userEvent.click(screen.getByTestId("polygon-simplify-cancel"));
    expect(store.preview).toBeNull();
    expect(store.document).toBe(before);
    expect(store.canUndo).toBe(false);
  });

  it("applies the preview as one undo step", async () => {
    const store = storeOf([POLY], ["poly"]);
    render(<Panel store={store} />);
    const before = store.document;
    await userEvent.click(screen.getByTestId("polygon-simplify-preview"));
    await userEvent.click(screen.getByTestId("polygon-simplify-apply"));
    expect(store.preview).toBeNull();
    expect(geometryOf<PolygonGeometry>(store, "poly").points).toEqual([[100, 100], [300, 100], [300, 300], [100, 300]]);
    store.undo();
    expect(store.document).toBe(before);
  });

  it("follows the tolerance, and says why one is refused", () => {
    const store = storeOf([POLY, FAR], ["poly"]);
    const { unmount } = render(<Panel store={store} />);
    fireEvent.change(screen.getByTestId("polygon-simplify-range"), { target: { value: "0.5" } });
    expect(screen.getByTestId("polygon-simplify-counts").textContent).toBe("7 → 6 vertices");
    unmount();
    store.select(selectOnly("far"));
    render(<Panel store={store} />);
    expect(screen.getByTestId("polygon-simplify-counts").textContent).toMatch(/Nothing to remove/);
    expect(screen.getByTestId("polygon-simplify-preview").getAttribute("aria-disabled")).toBe("true");
  });
});

describe("split and merge", () => {
  it("cuts the polygon to a chosen vertex, the new half keeping every other field", async () => {
    const store = storeOf([POLY], ["poly"]);
    render(<Panel store={store} />);
    const before = store.document;
    await userEvent.selectOptions(screen.getByTestId("polygon-split-to"), "Vertex 6");
    await userEvent.click(screen.getByTestId("polygon-split"));
    const polygons = [...store.document.annotations.values()];
    expect(polygons).toHaveLength(2);
    expect(polygons.every((one) => one.label_class === "field")).toBe(true);
    store.undo();
    expect(store.document).toBe(before);
  });

  it("joins two polygons that share an edge into the first, as one step", async () => {
    const store = storeOf([LEFT, RIGHT], ["left", "right"]);
    render(<Panel store={store} />);
    const before = store.document;
    await userEvent.click(screen.getByTestId("precision-merge"));
    expect([...store.document.annotations.keys()]).toEqual(["left"]);
    expect(store.selection.has("left")).toBe(true);
    store.undo();
    expect(store.document).toBe(before);
  });

  it("refuses disjoint polygons and points at masks", async () => {
    const store = storeOf([LEFT, FAR], ["left", "far"]);
    render(<Panel store={store} />);
    const before = store.document;
    expect(screen.getByTestId("precision-merge-reason").textContent).toMatch(/mask/);
    await userEvent.click(screen.getByTestId("precision-merge"));
    expect(store.document).toBe(before);
  });
});

describe("the read-only mode", () => {
  it("keeps the values readable and every edit off", async () => {
    const store = storeOf([BOX, POLY], ["box"]);
    const { unmount } = render(<Panel store={store} readOnly />);
    const before = store.document;
    const field = screen.getByTestId<HTMLInputElement>("precision-bbox-x");
    expect(field.readOnly).toBe(true);
    await userEvent.type(field, "5{Enter}");
    const nudge = screen.getByTestId("precision-nudge-right");
    expect(nudge.getAttribute("aria-label")).toMatch(/Viewing only/);
    await userEvent.click(nudge);
    unmount();

    store.select(selectOnly("poly"));
    render(<Panel store={store} readOnly />);
    const tools = within(screen.getByTestId("polygon-tools"));
    for (const id of ["polygon-insert", "polygon-delete-vertex", "polygon-split", "polygon-simplify-preview"]) {
      expect(tools.getByTestId(id).getAttribute("aria-disabled")).toBe("true");
    }
    await userEvent.click(tools.getByTestId("polygon-insert"));
    expect(store.document).toBe(before);
  });
});

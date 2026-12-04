/**
 * A right-click on a shape, past the canvas's hit test: the menu it opens holds
 * this page's own verbs for one annotation, each landing through the same path
 * its other door uses, and leaves out the writes when the frame is read-only.
 */

import { AnnotatorStore, createClipboard, documentFromWire, selectOnly } from "@visionset/annotator";
import { render, screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { JSX } from "react";

import { stubResizeObserver } from "../testing/resizeObserver.js";
import { CanvasShapeMenu, type CanvasShapeMenuProps } from "./CanvasShapeMenu";

beforeEach(() => stubResizeObserver());

const SCHEMA = {
  project_id: "11111111-1111-4111-8111-111111111111",
  version: 1,
  classes: [
    { name: "vehicle", geometries: ["bbox"], color: "#38bdf8", attributes: [] },
    { name: "pedestrian", geometries: ["bbox"], color: null, attributes: [] },
    { name: "lane", geometries: ["polygon"], color: "#f97316", attributes: [] },
  ],
};

function box(id: string, labelClass: string): unknown {
  return {
    id,
    asset_id: "asset-1",
    label_class: labelClass,
    schema_version: 1,
    geometry: { type: "bbox", x: 10, y: 20, width: 30, height: 40 },
    attributes: {},
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
  };
}

function selectedBox(): AnnotatorStore {
  const store = new AnnotatorStore(
    documentFromWire({ asset: { id: "asset-1", width: 100, height: 100 }, schema: SCHEMA, annotations: [box("a", "vehicle")] }),
  );
  store.select(selectOnly("a"));
  return store;
}

function mount(store: AnnotatorStore, overrides: Partial<CanvasShapeMenuProps> = {}): JSX.Element {
  return (
    <CanvasShapeMenu
      store={store}
      request={{ annotationId: "a", clientX: 40, clientY: 50 }}
      onClose={vi.fn()}
      readOnly={false}
      clipboard={createClipboard()}
      onHide={vi.fn()}
      onReturnFocus={vi.fn()}
      {...overrides}
    />
  );
}

describe("the shape's menu", () => {
  it("is nothing without a request", () => {
    render(mount(selectedBox(), { request: null }));
    expect(screen.queryByTestId("shape-menu")).toBeNull();
  });

  it("offers Class, Copy, Hide and Delete on a writable frame", async () => {
    render(mount(selectedBox()));
    const menu = await screen.findByTestId("shape-menu");
    expect(menu.getAttribute("aria-label")).toBe("vehicle actions");
    for (const id of ["shape-menu-class", "shape-menu-copy", "shape-menu-hide", "shape-menu-delete"]) {
      expect(within(menu).getByTestId(id)).toBeTruthy();
    }
  });

  it("leaves the writes out of a read-only frame, keeping Copy and Hide", async () => {
    render(mount(selectedBox(), { readOnly: true }));
    const menu = await screen.findByTestId("shape-menu");
    expect(within(menu).queryByTestId("shape-menu-class")).toBeNull();
    expect(within(menu).queryByTestId("shape-menu-delete")).toBeNull();
    expect(within(menu).getByTestId("shape-menu-copy")).toBeTruthy();
    expect(within(menu).getByTestId("shape-menu-hide")).toBeTruthy();
  });

  it("deletes through the command, so undo brings the shape back", async () => {
    const store = selectedBox();
    render(mount(store));
    await userEvent.click(await screen.findByTestId("shape-menu-delete"));
    expect(store.document.annotations.has("a")).toBe(false);
    store.undo();
    expect(store.document.annotations.has("a")).toBe(true);
  });

  it("copies to the annotator's clipboard, and hides through the page", async () => {
    const clipboard = createClipboard();
    const onHide = vi.fn();
    const { unmount } = render(mount(selectedBox(), { clipboard }));
    await userEvent.click(await screen.findByTestId("shape-menu-copy"));
    expect(clipboard.read()).toHaveLength(1);
    unmount();

    render(mount(selectedBox(), { onHide }));
    await userEvent.click(await screen.findByTestId("shape-menu-hide"));
    expect(onHide).toHaveBeenCalledWith("a");
  });

  it("reassigns from its Class submenu, with the class picker's rows and refusals", async () => {
    const store = selectedBox();
    render(mount(store));
    await userEvent.click(await screen.findByTestId("shape-menu-class"));
    const lane = await screen.findByTestId("shape-menu-class-lane");
    expect(lane.getAttribute("aria-disabled")).toBe("true");
    expect(lane.textContent).toContain("needs polygon");
    expect(screen.getByTestId("shape-menu-class-vehicle").querySelector('[aria-label="current class"]')).not.toBeNull();
    await userEvent.click(screen.getByTestId("shape-menu-class-pedestrian"));
    expect(store.document.annotations.get("a")?.label_class).toBe("pedestrian");
  });

  it("closes itself when its shape is gone", () => {
    const store = selectedBox();
    render(mount(store, { request: { annotationId: "missing", clientX: 0, clientY: 0 } }));
    expect(screen.queryByTestId("shape-menu")).toBeNull();
  });
});

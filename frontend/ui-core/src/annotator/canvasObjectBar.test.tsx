/**
 * The selected object's toolbar on the canvas, driven against a real store.
 *
 * The same shape `panel.test.tsx` has: no `fetch`, no mock store. What is
 * asserted here is *wiring* — that the bar appears for the right subject with the
 * right buttons, that each button lands through the path its other door takes,
 * and that a read-only frame keeps only what reads. The claims that need a real
 * browser (the bar landing over the shape, clear of its tag) are in
 * `frontend/app/e2e/annotate.spec.ts`: jsdom's `getBoundingClientRect` answers
 * all zeros, so a layout assertion here would pass whatever the transform did.
 */

import {
  AnnotatorStore,
  IDENTITY_VIEWPORT,
  documentFromWire,
  selectOnly,
  selectionOf,
} from "@visionset/annotator";
import { fireEvent, render, screen } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { JSX } from "react";

import { TooltipProvider } from "@robomous/ui-core";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { CanvasObjectBar } from "./CanvasObjectBar";

// Every button is a tooltip trigger. See `testing/resizeObserver.ts`.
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
    {
      name: "pedestrian",
      geometries: ["bbox"],
      color: null,
      attributes: [{ name: "occluded", kind: "boolean", required: false, options: null, default: false }],
    },
    { name: "lane", geometries: ["polygon"], color: "#f97316", attributes: [] },
    { name: "daytime", geometries: ["classification_tag"], color: "#a3e635", attributes: [] },
  ],
};

function annotation(
  id: string,
  labelClass: string,
  type: "bbox" | "polygon" | "classification_tag",
): unknown {
  const shapes = {
    bbox: { type: "bbox", x: 10, y: 20, width: 30, height: 40 },
    polygon: { type: "polygon", points: [[0, 0], [10, 0], [10, 10]] },
    classification_tag: { type: "classification_tag" },
  } as const;
  return {
    id,
    asset_id: "asset-1",
    label_class: labelClass,
    schema_version: 1,
    geometry: shapes[type],
    attributes: {},
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
  };
}

function storeWith(annotations: readonly unknown[]): AnnotatorStore {
  return new AnnotatorStore(
    documentFromWire({
      asset: { id: "asset-1", width: 100, height: 100 },
      schema: SCHEMA,
      annotations,
    }),
  );
}

function mount(
  store: AnnotatorStore,
  overrides: Partial<Parameters<typeof CanvasObjectBar>[0]> = {},
): JSX.Element {
  return (
    <TooltipProvider>
      <CanvasObjectBar
        store={store}
        view={IDENTITY_VIEWPORT}
        openFor={null}
        onOpenChange={vi.fn()}
        hiddenIds={new Set()}
        onToggleHidden={vi.fn()}
        onEditAttributes={vi.fn()}
        {...overrides}
      />
    </TooltipProvider>
  );
}

/** One bbox, selected — the ordinary case every assertion below varies from. */
function selectedBox(labelClass = "vehicle"): AnnotatorStore {
  const store = storeWith([annotation("a", labelClass, "bbox")]);
  store.select(selectOnly("a"));
  return store;
}

/** The bar's buttons, by accessible name, in order. */
function buttons(): readonly string[] {
  return [...screen.getByTestId("canvas-object-bar").querySelectorAll("button")].map(
    (one) => one.getAttribute("aria-label") ?? "",
  );
}

describe("when the bar is up at all", () => {
  it("rides the one selected shape as a toolbar of icon buttons, each named", () => {
    render(mount(selectedBox("pedestrian")));

    expect(screen.getByRole("toolbar", { name: "Object: pedestrian" })).toBeTruthy();
    expect(buttons()).toEqual(["Change class: pedestrian", "Attributes", "Hide", "Delete"]);
    // Icons only: no button carries words of its own.
    for (const button of screen.getByTestId("canvas-object-bar").querySelectorAll("button")) {
      expect(button.textContent).toBe("");
    }
  });

  it("offers no attributes button for a class that declares none", () => {
    render(mount(selectedBox("vehicle")));

    expect(buttons()).toEqual(["Change class: vehicle", "Hide", "Delete"]);
  });

  it("is absent with nothing selected, because it has no subject", () => {
    render(mount(storeWith([annotation("a", "vehicle", "bbox")])));

    expect(screen.queryByTestId("canvas-object-bar")).toBeNull();
  });

  it("is absent with two selected, rather than silently acting on the first", () => {
    const store = storeWith([
      annotation("a", "vehicle", "bbox"),
      annotation("b", "pedestrian", "bbox"),
    ]);
    store.select(selectionOf(["a", "b"]));
    render(mount(store));

    expect(screen.queryByTestId("canvas-object-bar")).toBeNull();
  });

  it("is absent for a classification tag, which the canvas draws nowhere", () => {
    // Nothing is rendered for a tag, so there is no position on the stage that
    // means it. It is still reachable from its panel row, which is a list and
    // needs no anchor.
    const store = storeWith([annotation("a", "daytime", "classification_tag")]);
    store.select(selectOnly("a"));
    render(mount(store));

    expect(screen.queryByTestId("canvas-object-bar")).toBeNull();
  });

  it("is absent before the stage has been measured, rather than anchored at an invented origin", () => {
    render(mount(selectedBox(), { view: null }));

    expect(screen.queryByTestId("canvas-object-bar")).toBeNull();
  });

  it("steps aside while a gesture is in flight", () => {
    render(mount(selectedBox(), { gesturing: true }));

    expect(screen.queryByTestId("canvas-object-bar")).toBeNull();
  });

  it("keeps only what reads on a frame that cannot be written, and says it is locked", () => {
    // Class and Delete are gone rather than disabled: each is a write, and a
    // disabled one is an empty promise — the panel's own call.
    render(mount(selectedBox("pedestrian"), { readOnly: true }));

    expect(buttons()).toEqual(["Attributes", "Hide"]);
    expect(screen.queryByTestId("canvas-reclass")).toBeNull();
    expect(screen.getByRole("img", { name: "Read-only" })).toBeTruthy();
  });
});

describe("what the bar's buttons do", () => {
  it("deletes through the command, so undo brings the object back", async () => {
    const store = selectedBox();
    render(mount(store));

    await userEvent.click(screen.getByTestId("canvas-delete"));

    expect(store.document.annotations.has("a")).toBe(false);
    store.undo();
    expect(store.document.annotations.has("a")).toBe(true);
  });

  it("hides the object as the panel's eye does, and offers to show a hidden one", async () => {
    const onToggleHidden = vi.fn();
    const { unmount } = render(mount(selectedBox(), { onToggleHidden }));

    await userEvent.click(screen.getByRole("button", { name: "Hide" }));
    expect(onToggleHidden).toHaveBeenCalledWith("a");
    unmount();

    render(mount(selectedBox(), { hiddenIds: new Set(["a"]) }));
    expect(screen.getByRole("button", { name: "Show" }).getAttribute("aria-pressed")).toBe("true");
  });

  it("opens the object's attributes form through the panel's own door", async () => {
    const onEditAttributes = vi.fn();
    const store = selectedBox("pedestrian");
    render(mount(store, { onEditAttributes }));

    await userEvent.click(screen.getByTestId("canvas-attributes"));

    expect(onEditAttributes).toHaveBeenCalledWith(store.document.annotations.get("a"));
  });

  it("leaves the keyboard where it was: a press cancels its own focus move", () => {
    render(mount(selectedBox()));

    // `fireEvent` answers whether the default survived: `false` is a cancelled press.
    expect(fireEvent.mouseDown(screen.getByTestId("canvas-delete"))).toBe(false);
  });
});

describe("what the class menu does", () => {
  it("applies through the command, so undo takes the class back", async () => {
    const store = selectedBox();
    const onOpenChange = vi.fn();
    render(mount(store, { openFor: "a", onOpenChange }));

    await userEvent.click(screen.getByTestId("canvas-reclass-pedestrian"));

    expect(store.document.annotations.get("a")?.label_class).toBe("pedestrian");
    expect(store.getSnapshot().undoLabel).toBe("edit pedestrian");
    store.undo();
    expect(store.document.annotations.get("a")?.label_class).toBe("vehicle");
  });

  it("lists every class, disabling the ones this shape cannot become and saying why", () => {
    render(mount(selectedBox(), { openFor: "a" }));

    expect(
      screen.getByTestId("canvas-reclass-pedestrian").getAttribute("aria-disabled"),
    ).not.toBe("true");
    for (const name of ["lane", "daytime"]) {
      expect(screen.getByTestId(`canvas-reclass-${name}`).getAttribute("aria-disabled")).toBe(
        "true",
      );
    }
    expect(screen.getByTestId("canvas-reclass-lane").textContent).toContain("needs polygon");
  });

  it("checks the class the shape already carries", () => {
    render(mount(selectedBox(), { openFor: "a" }));

    expect(
      screen.getByTestId("canvas-reclass-vehicle").querySelector('[aria-label="current class"]'),
    ).not.toBeNull();
  });

  it("shows the class hotkey where it works, and the reason where it does not", () => {
    render(mount(selectedBox(), { openFor: "a" }));

    // `pedestrian` is the schema's second class, so digit 2 — the same numbering
    // the canvas arms a drawing class with.
    expect(screen.getByTestId("canvas-reclass-pedestrian").textContent).toContain("2");
    // A key chip on a row that refuses the key would be a lie; the reason takes
    // the slot instead.
    expect(screen.getByTestId("canvas-reclass-lane").textContent).not.toContain("3");
  });

  it("reassigns on a class hotkey and closes itself, since a digit is not an item press", async () => {
    const store = selectedBox();
    const onOpenChange = vi.fn();
    render(mount(store, { openFor: "a", onOpenChange }));

    await userEvent.keyboard("2");

    expect(store.document.annotations.get("a")?.label_class).toBe("pedestrian");
    expect(onOpenChange).toHaveBeenCalledWith(null);
  });

  it("changes nothing on a digit for a class this shape cannot become, and stays open", async () => {
    const store = selectedBox();
    const onOpenChange = vi.fn();
    render(mount(store, { openFor: "a", onOpenChange }));

    // `lane` is digit 3 and is a polygon class — the same refusal its own row
    // carries, reached by the other door.
    await userEvent.keyboard("3");

    expect(store.document.annotations.get("a")?.label_class).toBe("vehicle");
    expect(store.canUndo).toBe(false);
    expect(onOpenChange).not.toHaveBeenCalled();
  });

  it("closes on Escape with the document untouched", async () => {
    const store = selectedBox();
    const onOpenChange = vi.fn();
    render(mount(store, { openFor: "a", onOpenChange }));

    await userEvent.keyboard("{Escape}");

    expect(onOpenChange).toHaveBeenCalledWith(null);
    expect(store.document.annotations.get("a")?.label_class).toBe("vehicle");
    expect(store.canUndo).toBe(false);
  });
});

describe("an object a track observes", () => {
  const onTrack = new Map([["a", { labelClass: "vehicle", track: "vehicle 17" }]]);

  it("offers only the track's class, naming the track on every other", () => {
    render(mount(selectedBox(), { openFor: "a", classLocks: onTrack }));

    expect(screen.getByTestId("canvas-reclass-vehicle").getAttribute("aria-disabled")).not.toBe("true");
    for (const name of ["pedestrian", "lane", "daytime"]) {
      const item = screen.getByTestId(`canvas-reclass-${name}`);
      expect(item.getAttribute("aria-disabled")).toBe("true");
      expect(item.textContent).toContain("on track vehicle 17");
    }
  });

  it("names the class when the track is one this page cannot name", () => {
    render(mount(selectedBox(), { openFor: "a", classLocks: new Map([["a", { labelClass: "vehicle", track: null }]]) }));

    expect(screen.getByTestId("canvas-reclass-pedestrian").textContent).toContain("on a track of “vehicle”");
  });

  it("changes nothing on the hotkey of another class", async () => {
    const store = selectedBox();
    const onOpenChange = vi.fn();
    render(mount(store, { openFor: "a", onOpenChange, classLocks: onTrack }));

    await userEvent.keyboard("2");

    expect(store.document.annotations.get("a")?.label_class).toBe("vehicle");
    expect(store.canUndo).toBe(false);
    expect(onOpenChange).not.toHaveBeenCalled();
  });
});

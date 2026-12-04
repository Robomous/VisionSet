/**
 * A tag's chip selects its object — pressed, hovered and right-clicked as the
 * shape is — while nothing drawn ever becomes a press's target.
 *
 * The chips are hit-tested by the pane from the same plan the tag layer draws
 * (`chipAt`), so the focus rule in `AnnotatorCanvas` holds by construction: the
 * press lands on the pane, which no commit removes. jsdom lays nothing out, and
 * the canvas's first view is the identity, so a client coordinate here is an
 * asset coordinate — a chip's rectangle is read off that same plan.
 */

import {
  AnnotatorStore,
  documentFromWire,
  selectionOf,
  type AnnotationDocument,
  type Selection,
} from "@visionset/annotator";
import { AnnotatorCanvas, chipRect, layoutZoom, tagPlan } from "@visionset/annotator/react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

const SCHEMA = {
  project_id: "11111111-1111-4111-8111-111111111111",
  version: 1,
  classes: [{ name: "car", geometries: ["bbox"], color: "#f97316", attributes: [] }],
};

function box(id: string, x: number, y: number): unknown {
  return {
    id,
    asset_id: "asset-1",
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

function documentOf(): AnnotationDocument {
  return documentFromWire({
    asset: { id: "asset-1", width: 1000, height: 800 },
    schema: SCHEMA,
    annotations: [box("a", 100, 200), box("b", 400, 300)],
  });
}

interface Mounted {
  readonly store: AnnotatorStore;
  readonly onSelectionChange: ReturnType<typeof vi.fn>;
  readonly onAnnotationMenu: ReturnType<typeof vi.fn>;
}

function mount(activeClass: string | null = null, readOnly = false): Mounted {
  const store = new AnnotatorStore(documentOf());
  const onSelectionChange = vi.fn();
  const onAnnotationMenu = vi.fn();
  render(
    <AnnotatorCanvas
      store={store}
      imageSrc="blob:frame"
      activeClass={activeClass}
      onActivateClass={vi.fn()}
      onSelectionChange={onSelectionChange}
      onAnnotationMenu={onAnnotationMenu}
      readOnly={readOnly}
    />,
  );
  return { store, onSelectionChange, onAnnotationMenu };
}

/** The centre of an object's chip, as the tag layer places it at zoom 1. */
function chipCentre(id: string, selection: Selection = selectionOf([])): { readonly clientX: number; readonly clientY: number } {
  const plan = tagPlan({ document: documentOf(), selection, hiddenIds: new Set() }, layoutZoom(1));
  const fact = plan.facts.find((one) => one.request.id === id)!;
  const rect = chipRect(plan, fact, 1)!;
  return { clientX: rect.x + rect.w / 2, clientY: rect.y + rect.h / 2 };
}

const pane = (): HTMLElement => screen.getByTestId("annotator-pane");

function press(at: { readonly clientX: number; readonly clientY: number }, extra: Record<string, unknown> = {}): boolean {
  return fireEvent.pointerDown(pane(), { button: 0, pointerId: 1, ...at, ...extra });
}

describe("a tag's chip", () => {
  it("is drawn above its shape, clear of it, so a press there is not a press on the shape", () => {
    const at = chipCentre("a");
    expect(at.clientY).toBeLessThan(200);
  });

  it("selects its object when pressed, and the press goes no further", () => {
    const { store, onSelectionChange } = mount();
    const proceeded = press(chipCentre("a"));

    expect([...store.selection]).toEqual(["a"]);
    expect(onSelectionChange).toHaveBeenLastCalledWith(selectionOf(["a"]));
    // Its default is prevented, so the browser's mousedown focus fixup never runs.
    expect(proceeded).toBe(false);
  });

  it("keeps the keyboard on the canvas: the root holds the focus and no chip can take it", () => {
    mount();
    press(chipCentre("a"));

    expect(document.activeElement).toBe(screen.getByTestId("annotator-root"));
    const layer = screen.getByTestId("tag-layer");
    expect(layer.style.pointerEvents).toBe("none");
    expect(layer.querySelectorAll("button, a, [tabindex]")).toHaveLength(0);
  });

  it("starts no draw with a drawing tool armed: a drag from a chip selects and draws nothing", () => {
    const { store } = mount("car");
    const from = chipCentre("a");
    press(from);
    fireEvent.pointerMove(pane(), { pointerId: 1, clientX: from.clientX + 120, clientY: from.clientY + 90 });
    fireEvent.pointerUp(pane(), { button: 0, pointerId: 1, clientX: from.clientX + 120, clientY: from.clientY + 90 });

    expect(store.document.annotations.size).toBe(2);
    expect([...store.selection]).toEqual(["a"]);
  });

  it("moves nothing either: a drag from a selected object's chip leaves its geometry alone", () => {
    const { store } = mount();
    const from = chipCentre("a");
    press(from);
    fireEvent.pointerMove(pane(), { pointerId: 1, clientX: from.clientX + 50, clientY: from.clientY + 50 });
    fireEvent.pointerUp(pane(), { button: 0, pointerId: 1, clientX: from.clientX + 50, clientY: from.clientY + 50 });

    expect(store.document.annotations.get("a")?.geometry).toEqual({ type: "bbox", x: 100, y: 200, width: 60, height: 60 });
  });

  it("honours the press's modifiers as the shape does: shift adds, the toggle chord removes", () => {
    const { store } = mount();
    press(chipCentre("a"));
    press(chipCentre("b", selectionOf(["a"])), { shiftKey: true });
    expect(new Set(store.selection)).toEqual(new Set(["a", "b"]));

    press(chipCentre("a", selectionOf(["a", "b"])), { ctrlKey: true, metaKey: true });
    expect([...store.selection]).toEqual(["b"]);
  });

  it("still selects on a read-only frame, where selecting is the one thing a press does", () => {
    const { store } = mount(null, true);
    press(chipCentre("b"));
    expect([...store.selection]).toEqual(["b"]);
  });

  it("opens its object's menu on a right-click", () => {
    const { onAnnotationMenu } = mount();
    const at = chipCentre("b");
    fireEvent.contextMenu(pane(), at);
    expect(onAnnotationMenu).toHaveBeenCalledWith("b", { clientX: at.clientX, clientY: at.clientY });
  });

  it("is hovered as its shape is: the shape lights, the chip draws whole, the cursor offers a press", () => {
    mount();
    fireEvent.pointerMove(pane(), { pointerId: 1, ...chipCentre("a") });

    const chip = screen.getByTestId("tag-layer").querySelector("[data-tag-for='a'][data-testid='shape-tag']");
    expect(chip?.getAttribute("data-strong")).toBe("true");
    expect(pane().style.cursor).toBe("pointer");
    const body = screen.getByTestId("annotation-layer").querySelector("[data-annotation-id='a'] rect");
    expect(Number(body?.getAttribute("fill-opacity"))).toBeGreaterThan(0.14);
  });

  it("never takes a press from a selected shape's grip: a small rotated box still turns", () => {
    const store = new AnnotatorStore(
      documentFromWire({
        asset: { id: "asset-1", width: 1000, height: 800 },
        schema: { ...SCHEMA, classes: [{ ...SCHEMA.classes[0]!, geometries: ["obb"] }] },
        annotations: [{ ...(box("r", 0, 0) as Record<string, unknown>), geometry: { type: "obb", cx: 300, cy: 300, width: 40, height: 30, angle: 0 } }],
      }),
    );
    store.select(selectionOf(["r"]));
    render(<AnnotatorCanvas store={store} imageSrc="blob:frame" activeClass={null} onActivateClass={vi.fn()} />);
    // The rotation grip, 24px above the top side's middle, dragged a quarter turn round.
    press({ clientX: 300, clientY: 261 });
    fireEvent.pointerMove(pane(), { pointerId: 1, clientX: 360, clientY: 300 });
    fireEvent.pointerUp(pane(), { button: 0, pointerId: 1, clientX: 360, clientY: 300 });
    const geometry = store.document.annotations.get("r")?.geometry;
    expect(geometry?.type === "obb" ? Math.abs(geometry.angle) : 0).toBeGreaterThan(1);
  });

  it("leaves an empty press beside it alone: that clears the selection as before", () => {
    const { store } = mount();
    press(chipCentre("a"));
    press({ clientX: 900, clientY: 700 });
    fireEvent.pointerUp(pane(), { button: 0, pointerId: 1, clientX: 900, clientY: 700 });
    expect(store.selection.size).toBe(0);
  });
});

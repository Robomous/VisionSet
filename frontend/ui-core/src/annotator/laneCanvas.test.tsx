/**
 * The lane gestures through the real canvas adapter: a double-click on a
 * segment inserts there, Alt+press past an end extends, and a read-only frame
 * does neither. jsdom lays nothing out and the first view is the identity, so a
 * client coordinate is an asset coordinate.
 */

import { AnnotatorStore, documentFromWire, selectionOf, type PolylineGeometry } from "@visionset/annotator";
import { AnnotatorCanvas } from "@visionset/annotator/react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

const SCHEMA = {
  project_id: "11111111-1111-4111-8111-111111111111",
  version: 1,
  classes: [{ name: "lane", geometries: ["polyline"], color: "#f97316", attributes: [] }],
};

const POINTS: readonly (readonly [number, number])[] = [
  [200, 700],
  [300, 500],
  [400, 300],
];

function mount(readOnly: boolean): AnnotatorStore {
  const store = new AnnotatorStore(
    documentFromWire({
      asset: { id: "asset-1", width: 1000, height: 800 },
      schema: SCHEMA,
      annotations: [
        {
          id: "l",
          asset_id: "asset-1",
          label_class: "lane",
          schema_version: 1,
          geometry: { type: "polyline", points: POINTS, visibility: [2, 1, 2] },
          attributes: {},
          provenance: "model",
          model_ref: "lanes@1",
          confidence: 0.6,
          job_id: null,
          inference: null,
        },
      ],
    }),
  );
  store.select(selectionOf(["l"]));
  render(<AnnotatorCanvas store={store} imageSrc="blob:frame" activeClass={null} onActivateClass={vi.fn()} readOnly={readOnly} />);
  return store;
}

const pane = (): HTMLElement => screen.getByTestId("annotator-pane");

function geometry(store: AnnotatorStore): PolylineGeometry {
  return store.document.annotations.get("l")?.geometry as PolylineGeometry;
}

function doubleClick(clientX: number, clientY: number): void {
  for (let press = 0; press < 2; press += 1) {
    fireEvent.pointerDown(pane(), { button: 0, pointerId: 1, clientX, clientY });
    fireEvent.pointerUp(pane(), { button: 0, pointerId: 1, clientX, clientY });
  }
  fireEvent.doubleClick(pane(), { clientX, clientY });
}

function altClick(clientX: number, clientY: number): void {
  fireEvent.pointerDown(pane(), { button: 0, pointerId: 1, clientX, clientY, altKey: true });
  fireEvent.pointerUp(pane(), { button: 0, pointerId: 1, clientX, clientY, altKey: true });
}

describe("lane gestures on the canvas", () => {
  it("inserts a vertex where a segment is double-clicked, inheriting its visibility", () => {
    const store = mount(false);
    doubleClick(350, 400);
    expect(geometry(store).points).toEqual([POINTS[0], POINTS[1], [350, 400], POINTS[2]]);
    expect(geometry(store).visibility).toEqual([2, 1, 1, 2]);
    expect(store.document.annotations.get("l")).toMatchObject({ provenance: "model", model_ref: "lanes@1", confidence: 0.6 });
  });

  it("extends the nearer end with Alt+click, as one undo step", () => {
    const store = mount(false);
    altClick(450, 150);
    expect(geometry(store).points).toEqual([...POINTS, [450, 150]]);
    expect(geometry(store).visibility).toEqual([2, 1, 2, 2]);
    store.undo();
    expect(geometry(store).points).toEqual(POINTS);
  });

  it("does neither on a read-only frame", () => {
    const store = mount(true);
    const before = store.document;
    doubleClick(350, 400);
    altClick(450, 150);
    expect(store.document).toBe(before);
  });
});

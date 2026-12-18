/**
 * A preview the host hands the canvas — a propagated proposal under review — is
 * drawn as a candidate over the picture and is never part of the document or a
 * press's target.
 */

import { AnnotatorStore, documentFromWire } from "@visionset/annotator";
import { AnnotatorCanvas, type PreviewShape } from "@visionset/annotator/react";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

const SCHEMA = {
  project_id: "11111111-1111-4111-8111-111111111111",
  version: 1,
  classes: [{ name: "car", geometries: ["bbox", "polygon"], color: "#f97316", attributes: [] }],
};

function mount(previews: readonly PreviewShape[] | null): AnnotatorStore {
  const store = new AnnotatorStore(documentFromWire({ asset: { id: "asset-1", width: 1000, height: 800 }, schema: SCHEMA, annotations: [] }));
  render(
    <AnnotatorCanvas store={store} imageSrc="blob:frame" activeClass={null} onActivateClass={vi.fn()} onSelectionChange={vi.fn()} previews={previews} />,
  );
  return store;
}

describe("previews over the canvas", () => {
  it("draws a previewed box as a candidate that takes no press, and leaves the document alone", () => {
    const store = mount([
      { id: "p1", labelClass: "car", geometry: { type: "bbox", x: 100, y: 100, width: 50, height: 40 }, confidence: 0.9, focused: true },
      { id: "p2", labelClass: "car", geometry: { type: "polygon", points: [[0, 0], [10, 0], [10, 10]] }, confidence: 0.9, focused: false },
    ]);
    const drawn = screen.getAllByTestId("proposal-preview");
    expect(drawn.map((one) => [one.getAttribute("data-proposal-id"), one.getAttribute("data-focused")])).toEqual([["p1", "true"]]);
    expect(screen.getByTestId("proposal-previews").getAttribute("pointer-events")).toBe("none");
    expect(screen.queryAllByTestId("proposal-candidate")).toHaveLength(0);
    expect(store.document.annotations.size).toBe(0);
  });

  it("draws nothing without previews", () => {
    mount(null);
    expect(screen.queryByTestId("proposal-previews")).toBeNull();
  });
});

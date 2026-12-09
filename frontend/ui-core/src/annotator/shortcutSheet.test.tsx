/** The shortcut sheet names the precision keys: the selection nudge and the vertex list. */

import { SELECTION_NUDGE_BINDINGS, defaultRegistry, documentFromWire } from "@visionset/annotator";
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ShortcutSheet } from "./ShortcutSheet";

const schema = documentFromWire({
  asset: { id: "asset-1", width: 100, height: 100 },
  schema: {
    project_id: "11111111-1111-4111-8111-111111111111",
    version: 1,
    classes: [{ name: "vehicle", geometries: ["bbox"], color: "#38bdf8", attributes: [] }],
  },
  annotations: [],
}).schema;

describe("shortcut sheet", () => {
  it("lists the selection nudge rows beside the engine's chords", () => {
    render(<ShortcutSheet open onOpenChange={() => undefined} registry={defaultRegistry(schema, SELECTION_NUDGE_BINDINGS)} />);
    const rows = within(screen.getByTestId("shortcut-rows"));
    expect(rows.getAllByText("Move the selected shapes one pixel")).toHaveLength(4);
    expect(rows.getAllByText("Move the selected shapes ten pixels")).toHaveLength(4);
  });

  it("lists the vertex list keys", () => {
    render(<ShortcutSheet open onOpenChange={() => undefined} registry={defaultRegistry(schema)} />);
    const rows = within(screen.getByTestId("shortcut-vertex-rows"));
    expect(rows.getByText("Alt + arrows")).toBeTruthy();
    expect(rows.getByText("Nudge the vertex one pixel, ten with Shift")).toBeTruthy();
    expect(rows.getByText("Insert")).toBeTruthy();
    expect(rows.getByText("Delete")).toBeTruthy();
  });

  it("names the Shift override for a press that starts on an annotation", () => {
    render(<ShortcutSheet open onOpenChange={() => undefined} registry={defaultRegistry(schema)} />);
    const rows = within(screen.getByTestId("shortcut-press-rows"));
    expect(rows.getByText("Click an annotation")).toBeTruthy();
    expect(rows.getByText("Shift + click or drag")).toBeTruthy();
  });
});

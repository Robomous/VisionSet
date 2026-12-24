/** The shortcut sheet names the precision keys: the selection nudge and the vertex list. */

import { SELECTION_NUDGE_BINDINGS, defaultRegistry, documentFromWire } from "@visionset/annotator";
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ScanShortcutSheet, ShortcutSheet } from "./ShortcutSheet";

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

  it("writes a combination as one box per key on one line, and names the arrows", () => {
    render(<ShortcutSheet open onOpenChange={() => undefined} registry={defaultRegistry(schema)} />);
    const row = screen.getByTestId("shortcut-rows").querySelector('[data-chord="shift+arrowleft"]')!;
    const keys = [...row.querySelectorAll("kbd")];
    expect(keys.map((key) => within(key).queryByText("Left arrow")?.textContent ?? key.textContent)).toEqual(["Shift", "Left arrow"]);
    expect(keys[1]!.querySelector('[aria-hidden="true"]')!.textContent).toBe("←");
    for (const key of keys) expect(key.className).toContain("whitespace-nowrap");
    expect(keys[0]!.parentElement!.className).toContain("whitespace-nowrap");
    expect(screen.getByTestId("shortcut-sheet").textContent).not.toMatch(/Arrow(left|right|up|down)/);
  });

  it("draws the plus key as one box", () => {
    render(<ShortcutSheet open onOpenChange={() => undefined} registry={defaultRegistry(schema)} />);
    const row = screen.getByTestId("shortcut-rows").querySelector('[data-chord="+"]')!;
    expect([...row.querySelectorAll("kbd")].map((key) => key.textContent)).toEqual(["+"]);
  });

  it.each([
    ["picture", <ShortcutSheet key="picture" open onOpenChange={() => undefined} registry={defaultRegistry(schema)} />],
    ["scan", <ScanShortcutSheet key="scan" open onOpenChange={() => undefined} />],
  ])("scrolls inside the %s sheet, not the dialog whose corners are round", (_, sheet) => {
    render(sheet);
    const dialog = screen.getByTestId("shortcut-sheet");
    expect(dialog.className).not.toContain("overflow-y-auto");
    const scroller = screen.getByTestId("shortcut-scroll");
    expect(scroller.className).toContain("overflow-y-auto");
    expect(scroller.tabIndex).toBe(0);
    expect(scroller.contains(screen.getByTestId("shortcut-rows"))).toBe(true);
    for (const key of screen.getByTestId("shortcut-rows").querySelectorAll("kbd")) expect(key.className).toContain("whitespace-nowrap");
  });
});

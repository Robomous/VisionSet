/**
 * A text region's editor: the transcription field, the unreadable switch, the pending mark.
 *
 * Driven through the panel against a real store, like `attributeControls.test.tsx`, because the
 * road that matters is a press in the form landing in the document as one undoable edit.
 */

import { AnnotatorStore, documentFromWire, selectOnly } from "@visionset/annotator";
import { render, screen } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { JSX } from "react";

import { AnnotatorPanel } from "./AnnotatorPanel";
import { attributeChips } from "./attributes";
import { marksOf } from "./objectRowModel";
import { TooltipProvider } from "@robomous/ui-core";
import { stubResizeObserver } from "../testing/resizeObserver.js";

const WORD = {
  name: "word",
  geometries: ["bbox"],
  color: "#38bdf8",
  attributes: [
    { name: "order", kind: "number", required: false, options: null, default: null },
    { name: "legible", kind: "boolean", required: false, options: null, default: null },
    { name: "text", kind: "string", required: false, options: null, default: null },
  ],
  text: { transcription: "text", legibility: "legible", reading_order: "order" },
};

const SCHEMA = {
  project_id: "11111111-1111-4111-8111-111111111111",
  version: 1,
  classes: [WORD, { name: "tree", geometries: ["bbox"], color: null, attributes: [] }],
};

function annotation(id: string, attributes: Record<string, unknown>, provenance = "human"): unknown {
  return {
    id,
    asset_id: "asset-1",
    label_class: "word",
    schema_version: 1,
    geometry: { type: "bbox", x: 10, y: 10, width: 20, height: 20 },
    attributes,
    provenance,
    model_ref: provenance === "model" ? "ocr@1" : null,
    confidence: null,
    job_id: null,
    inference: null,
  };
}

function mount(store: AnnotatorStore, readOnly = false): JSX.Element {
  return (
    <TooltipProvider>
      <AnnotatorPanel
        store={store}
        hiddenIds={new Set()}
        onHiddenChange={vi.fn()}
        activeClass={null}
        onActivateClass={vi.fn()}
        readOnly={readOnly}
      />
    </TooltipProvider>
  );
}

async function opened(attributes: Record<string, unknown>, provenance = "human", readOnly = false): Promise<AnnotatorStore> {
  const store = new AnnotatorStore(
    documentFromWire({
      asset: { id: "asset-1", width: 100, height: 100 },
      schema: SCHEMA,
      annotations: [annotation("a", attributes, provenance)],
    }),
  );
  store.select(selectOnly("a"));
  render(mount(store, readOnly));
  await userEvent.click(screen.getByTestId("object-attributes-0"));
  await screen.findByTestId("object-attributes-form");
  return store;
}

const stored = (store: AnnotatorStore): Readonly<Record<string, unknown>> =>
  store.document.annotations.get("a")?.attributes ?? {};

beforeEach(() => {
  stubResizeObserver();
});

describe("the transcription field", () => {
  it("leads the form and takes the keyboard when the form opens", async () => {
    await opened({});

    const fields = screen.getByTestId("object-attributes-form").querySelectorAll("textarea, input, [role='switch']");
    expect(fields[0]?.getAttribute("data-testid")).toBe("object-attributes-0-text");
    expect(fields[1]?.getAttribute("data-testid")).toBe("object-attributes-0-legible");
    expect(document.activeElement).toBe(fields[0]);
  });

  it("commits a typed reading as one undoable edit", async () => {
    const store = await opened({});

    await userEvent.type(screen.getByTestId("object-attributes-0-text"), "STOP{Enter}");

    expect(stored(store)).toEqual({ text: "STOP" });
    expect(store.getSnapshot().undoLabel).toBe("edit word");
    store.undo();
    expect(stored(store)).toEqual({});
  });

  it("writes an emptied field as the empty reading, not as no reading", async () => {
    const store = await opened({ text: "STOP" });
    const field = screen.getByTestId("object-attributes-0-text");

    await userEvent.clear(field);
    await userEvent.tab();

    expect(stored(store)).toEqual({ text: "" });
    expect(screen.getByTestId("object-attributes-0-text-state").textContent).toBe("Read as empty");
  });

  it("clears to not read yet with the clear button, which is another answer", async () => {
    const store = await opened({ text: "" });
    expect(screen.getByTestId("object-attributes-0-text-state").textContent).toBe("Read as empty");

    await userEvent.click(screen.getByTestId("object-attributes-0-text-clear"));

    expect(stored(store)).toEqual({});
    expect(screen.getByTestId("object-attributes-0-text-state").textContent).toBe("Not read yet");
  });

  it("leaves an untouched empty field alone", async () => {
    const store = await opened({});
    await userEvent.click(screen.getByTestId("object-attributes-0-text"));
    await userEvent.tab();

    expect(stored(store)).toEqual({});
  });

  it("is read-only when the frame is", async () => {
    await opened({ text: "STOP" }, "human", true);

    expect(screen.getByTestId("object-attributes-0-text").hasAttribute("disabled")).toBe(true);
    expect(screen.getByTestId("object-attributes-0-legible").hasAttribute("disabled")).toBe(true);
  });
});

describe("the unreadable switch", () => {
  it("writes false on the legibility attribute and leaves the transcription alone", async () => {
    const store = await opened({ text: "ST" });
    const toggle = screen.getByTestId("object-attributes-0-legible");
    expect(toggle.getAttribute("aria-checked")).toBe("false");
    expect(screen.getByTestId("object-attributes-0-legible-state").textContent).toBe("Not judged");

    await userEvent.click(toggle);

    expect(stored(store)).toEqual({ text: "ST", legible: false });
    expect(toggle.getAttribute("aria-checked")).toBe("true");
    expect(screen.getByTestId("object-attributes-0-legible-state").textContent).toBe("Unreadable");
  });

  it("writes legible when switched back, never removing the key", async () => {
    const store = await opened({ legible: false });

    await userEvent.click(screen.getByTestId("object-attributes-0-legible"));

    expect(stored(store)).toEqual({ legible: true });
    expect(screen.getByTestId("object-attributes-0-legible-state").textContent).toBe("Legible");
  });

  it("is told apart from an empty reading in the transcription's own line", async () => {
    await opened({ legible: false });

    expect(screen.getByTestId("object-attributes-0-text-state").textContent).toBe("Unreadable: no reading needed");
  });
});

describe("a region awaiting its reading", () => {
  it("says so in the form header and the row, and stops once read", async () => {
    const store = await opened({}, "model");
    expect(screen.getByTestId("object-attributes-unread").textContent).toContain("Not read yet");
    expect(screen.getByTestId("object-transcribe-0").getAttribute("data-marks")).toContain("transcribe");

    await userEvent.type(screen.getByTestId("object-attributes-0-text"), "EXIT{Enter}");

    expect(stored(store)).toEqual({ text: "EXIT" });
    expect(screen.queryByTestId("object-attributes-unread")).toBeNull();
    expect(screen.queryByTestId("object-transcribe-0")).toBeNull();
  });

  it("does not ask for a reading of an unreadable region or of an empty one", async () => {
    await opened({ legible: false }, "model");
    expect(screen.queryByTestId("object-attributes-unread")).toBeNull();
  });

  it("ranks the pending mark after a missing value and before the model's", () => {
    const marks = marksOf({ missing: ["x"], awaitsTranscription: true, hidden: true, model: "ocr@1" });
    expect(marks.map((one) => one.kind)).toEqual(["missing", "transcribe", "hidden", "model"]);
    expect(marksOf({ missing: [], hidden: false }).map((one) => one.kind)).toEqual([]);
  });
});

describe("a row's words for a text region", () => {
  const declared = documentFromWire({
    asset: { id: "asset-1", width: 100, height: 100 },
    schema: SCHEMA,
    annotations: [],
  }).schema.classes[0];
  const chips = (attributes: Record<string, unknown>): unknown =>
    attributeChips({ attributes } as never, declared).map((one) => one.text);

  it("says an empty reading and an unreadable region, and nothing for an unread one", () => {
    expect(chips({})).toEqual([]);
    expect(chips({ text: "" })).toEqual(["empty"]);
    expect(chips({ legible: false })).toEqual(["unreadable"]);
    expect(chips({ legible: true })).toEqual([]);
    expect(chips({ text: "STOP", legible: true })).toEqual(["STOP"]);
  });
});

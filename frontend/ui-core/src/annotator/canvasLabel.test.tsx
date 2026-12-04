/**
 * What the canvas writes over a shape: its tag — a neutral chip floating above
 * it on a leader.
 *
 * Two rules, one element. **Every drawn object wears one** — its class and its
 * number, the panel row's own number, so the picture and the list say the same
 * "3" — and it says **the class and the number and nothing else**: a confidence
 * belongs to the accept-or-reject decision on the live preview, and which model
 * produced a stored shape is the panel row's mark. A tag is drawn display only:
 * `aria-hidden`, inert, never a control — pressing one selects its object
 * through the pane's hit test (`canvasChip.test.tsx`), not through the element.
 *
 * Here rather than in `@visionset/annotator`, which has no DOM to render into:
 * its suites are pure by construction, and this is a claim about markup. Where a
 * tag lands — above its corner, inside, collapsed — is `tagLayout.ts`'s, tested
 * there without a browser.
 */

import { EMPTY_SELECTION, documentFromWire, selectionOf } from "@visionset/annotator";
import { AnnotationLayer, ShapeTags } from "@visionset/annotator/react";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { JSX } from "react";
import type { Selection } from "@visionset/annotator";

const SCHEMA = {
  project_id: "11111111-1111-4111-8111-111111111111",
  version: 1,
  classes: [
    { name: "vehicle", geometries: ["bbox"], color: "#38bdf8", attributes: [] },
    { name: "pedestrian", geometries: ["bbox"], color: null, attributes: [] },
  ],
};

function annotation(id: string, labelClass: string, overrides: Record<string, unknown> = {}): unknown {
  return {
    id,
    asset_id: "asset-1",
    label_class: labelClass,
    schema_version: 1,
    geometry: { type: "bbox", x: 10, y: 10, width: 20, height: 20 },
    attributes: {},
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
    ...overrides,
  };
}

/** A model's own work: the three fields the accept path stamps together. */
function predicted(id: string, labelClass: string, confidence: number | null = 0.62): unknown {
  return annotation(id, labelClass, {
    provenance: "model",
    model_ref: "IDEA-Research/grounding-dino-tiny@abc123",
    confidence,
  });
}

function paint(
  annotations: readonly unknown[],
  selection: Selection = EMPTY_SELECTION,
  hidden: ReadonlySet<string> = new Set(),
): JSX.Element {
  const document = documentFromWire({
    asset: { id: "asset-1", width: 100, height: 100 },
    schema: SCHEMA,
    annotations,
  });
  return (
    <>
      <svg>
        <AnnotationLayer committed={document} selection={selection} skipId={null} hotId={null} zoom={1} handles />
      </svg>
      <ShapeTags
        document={document}
        selection={selection}
        hiddenIds={hidden}
        skipId={null}
        zoom={1}
        suggestions={[]}
        overlay={undefined}
      />
    </>
  );
}

/** Every tag the canvas is currently writing, as its text. */
function tags(): readonly string[] {
  return [...screen.getByTestId("tag-layer").querySelectorAll("[data-testid=shape-tag]")].map(
    (node) => node.textContent ?? "",
  );
}

/** Each tag's object and number, in the order they claimed their spots. */
function numbered(): readonly (readonly [string, string])[] {
  return [...screen.getByTestId("tag-layer").querySelectorAll("[data-testid=shape-tag]")].map((node) => [
    node.getAttribute("data-tag-for") ?? "",
    node.querySelector("[data-tag-number]")?.textContent ?? "",
  ]);
}

describe("every drawn object wears its tag", () => {
  it("tags an unselected shape with its class and its number", () => {
    render(paint([annotation("a", "vehicle")]));

    expect(tags()).toEqual(["vehicle1"]);
    // No SVG text anywhere: the name is the tag's, not the shape's.
    expect(screen.getByTestId("annotation-layer").querySelectorAll("text")).toHaveLength(0);
  });

  it("numbers by draw order, as the panel does, and keeps the number of a hidden neighbour", () => {
    render(
      paint(
        [annotation("a", "vehicle"), annotation("b", "pedestrian"), annotation("c", "vehicle")],
        EMPTY_SELECTION,
        new Set(["b"]),
      ),
    );

    // `b` is hidden, so untagged, and `c` is still 3 — hiding renumbers nothing.
    // (The three share a box, so the later tags collapse to their numbers.)
    expect(numbered()).toEqual([
      ["a", "1"],
      ["c", "3"],
    ]);
  });

  it("puts the selection's tag first, so it is the one that keeps its corner", () => {
    render(paint([annotation("a", "vehicle"), annotation("b", "pedestrian")], selectionOf(["b"])));

    expect(numbered()).toEqual([
      ["b", "2"],
      ["a", "1"],
    ]);
    // The first keeps its name; the one that gave way is its number.
    expect(tags()).toEqual(["pedestrian2", "1"]);
  });

  it("is display only: hidden from assistive technology, and no control", () => {
    render(paint([annotation("a", "vehicle")]));

    const layer = screen.getByTestId("tag-layer");
    expect(layer.getAttribute("aria-hidden")).toBe("true");
    expect(layer.style.pointerEvents).toBe("none");
    expect(layer.querySelectorAll("button, a, [tabindex]")).toHaveLength(0);
  });

  it("is a neutral chip that carries the class colour in its dot, and whole in its border once selected", () => {
    render(paint([annotation("a", "vehicle")], selectionOf(["a"])));

    // The popover's surface and ink, whatever the class: a chip reads the same on
    // a dark photograph and a bright one.
    const tag = screen.getByTestId("tag-layer").querySelector<HTMLElement>("[data-testid=shape-tag]")!;
    expect(tag.style.background).toContain("--popover");
    expect(tag.style.color).toContain("--popover-foreground");
    expect(tag.querySelector<HTMLElement>("[data-tag-dot]")?.style.background).toBe("rgb(56, 189, 248)");
    expect(tag.style.border).toBe("1px solid rgb(56, 189, 248)");
    expect(tag.getAttribute("data-strong")).toBe("true");
    // …tied to its corner by a leader, which is drawn beneath every chip.
    const layer = screen.getByTestId("tag-layer");
    const leader = layer.querySelector("[data-testid=tag-leader]");
    expect(leader?.getAttribute("data-leader-for")).toBe("a");
    expect(leader?.compareDocumentPosition(tag) ?? 0).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  });
});

describe("the tag is the class and the number, and nothing else", () => {
  it("writes no score over a model's shape", () => {
    render(paint([predicted("m", "vehicle")], selectionOf(["m"])));

    // The number aided a decision that has already been made. It is still
    // stored, and it still renders on the live suggestion preview.
    expect(tags()).toEqual(["vehicle1"]);
  });

  it("writes no provenance mark either — the panel row carries that", () => {
    render(paint([predicted("m", "vehicle", null)], selectionOf(["m"])));

    expect(tags()).toEqual(["vehicle1"]);
  });

  it("draws a model's selected shape exactly as it draws a person's", () => {
    const { container: mine } = render(paint([annotation("h", "vehicle")], selectionOf(["h"])));
    const person = mine.innerHTML;
    const { container: theirs } = render(paint([predicted("h", "vehicle")], selectionOf(["h"])));

    // Same id, same class, same geometry: the only difference in the fixture is
    // the three fields the canvas has stopped being given.
    expect(theirs.innerHTML).toBe(person);
  });
});

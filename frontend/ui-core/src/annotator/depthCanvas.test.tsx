/**
 * The depth layer through the real canvas adapter: drawn inside the stage's one
 * transform at the raster's own size, nearest-neighbour, its opacity a style that
 * repaints nothing; and the pointer reported in asset pixels for the readout.
 * jsdom lays nothing out and the first view is the identity, so a client
 * coordinate is an asset coordinate.
 */

import { AnnotatorStore, documentFromWire, type DepthRaster } from "@visionset/annotator";
import { AnnotatorCanvas, type DepthLayerInput } from "@visionset/annotator/react";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const SCHEMA = { project_id: "11111111-1111-4111-8111-111111111111", version: 1, classes: [] };

function store(): AnnotatorStore {
  return new AnnotatorStore(documentFromWire({ asset: { id: "asset-1", width: 4, height: 2 }, schema: SCHEMA, annotations: [] }));
}

const RASTER: DepthRaster = { width: 4, height: 2, values: new Float32Array([1, 2, Number.NaN, 4, 5, 6, 7, 8]) };

let puts: ImageData[];

beforeEach(() => {
  puts = [];
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(function (this: HTMLCanvasElement) {
    const isDepth = this.dataset["testid"] === "depth-layer";
    return {
      createImageData: (width: number, height: number) => ({ width, height, data: new Uint8ClampedArray(width * height * 4) }),
      putImageData: (image: ImageData) => {
        if (isDepth) puts.push(image);
      },
    } as unknown as CanvasRenderingContext2D;
  });
});

afterEach(() => vi.restoreAllMocks());

function canvas(depth: DepthLayerInput | null, onHoverChange?: (point: readonly [number, number] | null) => void) {
  const shared = store();
  const view = render(
    <AnnotatorCanvas store={shared} imageSrc="blob:frame" activeClass={null} onActivateClass={vi.fn()} depth={depth} {...(onHoverChange ? { onHoverChange } : {})} />,
  );
  const again = (next: DepthLayerInput | null) =>
    view.rerender(<AnnotatorCanvas store={shared} imageSrc="blob:frame" activeClass={null} onActivateClass={vi.fn()} depth={next} />);
  return { again };
}

describe("the depth layer in the stage", () => {
  it("draws nothing without a depth map", () => {
    canvas(null);
    expect(screen.queryByTestId("depth-layer")).toBeNull();
  });

  it("sits in the stage's transform, at the raster's size, over the picture and under the labels", () => {
    canvas({ raster: RASTER, range: { low: 1, high: 8 }, opacity: 0.5 });
    const layer = screen.getByTestId("depth-layer") as HTMLCanvasElement;
    const image = screen.getByTestId("annotator-image");
    expect(layer.parentElement).toBe(image.parentElement);
    expect(layer.parentElement?.style.transform).toContain("scale(");
    expect(image.compareDocumentPosition(layer) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(layer.compareDocumentPosition(screen.getByTestId("annotator-canvas")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect([layer.width, layer.height]).toEqual([4, 2]);
    expect(layer.style.imageRendering).toBe("pixelated");
    expect(layer.style.opacity).toBe("0.5");
    expect(layer.style.pointerEvents).toBe("none");
    expect(layer.getAttribute("aria-hidden")).toBe("true");
  });

  it("paints the valid pixels opaque and leaves the invalid one off the ramp", () => {
    canvas({ raster: RASTER, range: { low: 1, high: 8 }, opacity: 1 });
    expect(puts).toHaveLength(1);
    const data = puts[0]!.data;
    expect(data[0 * 4 + 3]).toBe(255);
    expect(data[2 * 4 + 3]).not.toBe(255);
  });

  it("repaints for a new raster or range, never for an opacity change", () => {
    const range = { low: 1, high: 8 };
    const { again } = canvas({ raster: RASTER, range, opacity: 0.7 });
    expect(puts).toHaveLength(1);
    again({ raster: RASTER, range, opacity: 0.3 });
    expect(screen.getByTestId("depth-layer").style.opacity).toBe("0.3");
    expect(puts).toHaveLength(1);
    again({ raster: RASTER, range: { low: 2, high: 8 }, opacity: 0.3 });
    expect(puts).toHaveLength(2);
  });

  it("reports the pointer in asset pixels, and null once it leaves", () => {
    const seen: (readonly [number, number] | null)[] = [];
    canvas({ raster: RASTER, range: { low: 1, high: 8 }, opacity: 1 }, (point) => seen.push(point));
    const pane = screen.getByTestId("annotator-pane");
    fireEvent.pointerMove(pane, { pointerId: 1, clientX: 2.5, clientY: 1.25 });
    expect(seen.at(-1)).toEqual([2.5, 1.25]);
    fireEvent.pointerLeave(pane);
    expect(seen.at(-1)).toBeNull();
  });
});

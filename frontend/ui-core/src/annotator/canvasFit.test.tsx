/**
 * A fitted picture follows its pane. jsdom lays nothing out, so the pane's size
 * and its `ResizeObserver` are both stood in for.
 */

import { AnnotatorStore, documentFromWire, type Viewport } from "@visionset/annotator";
import { AnnotatorCanvas, type AnnotatorView } from "@visionset/annotator/react";
import { act, render } from "@testing-library/react";
import { createRef } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

const size = { width: 800, height: 600 };
const observers = new Set<() => void>();

function mount() {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      readonly #notify: () => void;
      constructor(notify: () => void) {
        this.#notify = notify;
      }
      observe(): void {
        observers.add(this.#notify);
      }
      unobserve(): void {}
      disconnect(): void {
        observers.delete(this.#notify);
      }
    },
  );
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(() => ({ left: 0, top: 0, ...size }) as DOMRect);
  const store = new AnnotatorStore(
    documentFromWire({
      asset: { id: "asset-1", width: 1000, height: 800 },
      schema: { project_id: "11111111-1111-4111-8111-111111111111", version: 1, classes: [] },
      annotations: [],
    }),
  );
  const view = createRef<AnnotatorView>();
  const seen: Viewport[] = [];
  render(<AnnotatorCanvas store={store} imageSrc="blob:a" activeClass={null} onActivateClass={vi.fn()} viewRef={view} onViewChange={(next) => seen.push(next)} />);
  return { view, last: () => seen.at(-1)! };
}

function resize(width: number): void {
  size.width = width;
  act(() => observers.forEach((notify) => notify()));
}

afterEach(() => {
  size.width = 800;
  observers.clear();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("the canvas's fit", () => {
  it("is taken again when the pane changes size", () => {
    const { last } = mount();
    const before = last();
    resize(500);
    expect(last().zoom).toBeLessThan(before.zoom);
  });

  it("leaves a view the person zoomed where it is", () => {
    const { view, last } = mount();
    act(() => view.current!.zoomBy(2));
    const zoomed = last();
    resize(500);
    expect(last()).toBe(zoomed);
  });
});

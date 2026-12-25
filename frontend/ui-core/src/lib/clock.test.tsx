import { act, render } from "@testing-library/react";
import { StrictMode, type ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { When } from "./clock";

const NOW = Date.parse("2026-08-03T12:00:00Z");
const MINUTE = 60_000;

function iso(offset = 0): string {
  return new Date(NOW + offset).toISOString();
}

function show(node: ReactNode) {
  return render(<StrictMode>{node}</StrictMode>);
}

function pass(minutes: number): void {
  act(() => {
    vi.advanceTimersByTime(minutes * MINUTE);
  });
}

function setVisibility(state: "hidden" | "visible"): void {
  vi.spyOn(document, "visibilityState", "get").mockReturnValue(state);
  act(() => {
    document.dispatchEvent(new Event("visibilitychange"));
  });
}

describe("When", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(NOW);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  it("ages with no other update", () => {
    const view = show(<When iso={iso()} />);
    expect(view.container.textContent).toBe("just now");
    pass(1);
    expect(view.container.textContent).toBe("1m ago");
    pass(4);
    expect(view.container.textContent).toBe("5m ago");
    view.unmount();
  });

  it("runs one timer for many labels and none once they are gone", () => {
    const view = show(
      <>
        <When iso={iso()} />
        <When iso={iso()} />
        <When iso={iso()} />
      </>,
    );
    expect(vi.getTimerCount()).toBe(1);
    view.unmount();
    expect(vi.getTimerCount()).toBe(0);
  });

  it("stops while the tab is hidden and catches up when it returns", () => {
    const view = show(<When iso={iso()} />);
    setVisibility("hidden");
    expect(vi.getTimerCount()).toBe(0);
    pass(5);
    expect(view.container.textContent).toBe("just now");
    setVisibility("visible");
    expect(view.container.textContent).toBe("5m ago");
    expect(vi.getTimerCount()).toBe(1);
    view.unmount();
  });

  it("is current for a label mounted long after the last tick", () => {
    show(<When iso={iso()} />).unmount();
    vi.setSystemTime(NOW + 10 * MINUTE);
    const view = show(<When iso={iso()} />);
    expect(view.container.textContent).toBe("10m ago");
    view.unmount();
  });

  it("calls a moment newer than the last tick recent, not a date", () => {
    const view = show(<When iso={iso()} />);
    vi.setSystemTime(NOW + 30_000);
    view.rerender(
      <StrictMode>
        <When iso={iso(20_000)} />
      </StrictMode>,
    );
    expect(view.container.textContent).toBe("just now");
    view.unmount();
  });
});

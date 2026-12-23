import { describe, expect, it } from "vitest";

import { POPOVER_EDGE_PX, POPOVER_MIN_PX, popoverBottomReserve, popoverFit } from "./frameDockLayout";

describe("the room a popover leaves the frame dock", () => {
  const dock = { top: 700, left: 400, right: 800 };

  it("keeps the dock's band and a gap clear where the popover spans the dock", () => {
    expect(popoverBottomReserve(dock, 56, 560, 750)).toBe(58);
  });

  it("keeps only the window edge where the dock is beside it, or absent", () => {
    expect(popoverBottomReserve(dock, 820, 300, 750)).toBe(POPOVER_EDGE_PX);
    expect(popoverBottomReserve(dock, 0, 400, 750)).toBe(POPOVER_EDGE_PX);
    expect(popoverBottomReserve(null, 56, 560, 750)).toBe(POPOVER_EDGE_PX);
  });

  it("never reserves less than the window edge", () => {
    expect(popoverBottomReserve({ top: 760, left: 0, right: 900 }, 56, 560, 750)).toBe(POPOVER_EDGE_PX);
  });
});

describe("where a popover fits", () => {
  it("runs from its anchor to the room kept clear below", () => {
    expect(popoverFit(56, 58, 600)).toEqual({ top: 56, maxHeight: 486 });
  });

  it("is raised, keeping the dock clear, where its anchor leaves it less than its least", () => {
    expect(popoverFit(400, 58, 600)).toEqual({ top: 600 - 58 - POPOVER_MIN_PX, maxHeight: POPOVER_MIN_PX });
  });

  it("covers the dock only where the window has no room above it", () => {
    expect(popoverFit(56, 500, 600)).toEqual({ top: 56, maxHeight: 600 - 56 - POPOVER_EDGE_PX });
  });

  it("always ends inside the window, however short", () => {
    for (let height = 40; height <= 900; height += 20) {
      for (const top of [56, 300, 700]) {
        for (const bottom of [POPOVER_EDGE_PX, 58, 300]) {
          const fit = popoverFit(top, bottom, height);
          expect(fit.top).toBeGreaterThanOrEqual(POPOVER_EDGE_PX);
          expect(fit.top + fit.maxHeight).toBeLessThanOrEqual(height - POPOVER_EDGE_PX);
        }
      }
    }
  });
});

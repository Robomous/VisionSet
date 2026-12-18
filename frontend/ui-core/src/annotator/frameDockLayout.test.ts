import { describe, expect, it } from "vitest";

import { POPOVER_EDGE_PX, popoverBottomReserve } from "./frameDockLayout";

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

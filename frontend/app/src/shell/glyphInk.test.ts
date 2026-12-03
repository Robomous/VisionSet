import { describe, expect, it } from "vitest";

import { glyphInk } from "./glyphInk";

describe("glyphInk", () => {
  it("draws the initial light on the dark hues and dark on the light ones", () => {
    // The hash's lightness is fixed; the hue decides how light the ground reads.
    expect(glyphInk("hsl(240 72% 58%)")).toBe("text-neutral-50"); // blue
    expect(glyphInk("hsl(255 72% 58%)")).toBe("text-neutral-50"); // indigo
    // At 58% lightness most hues are light enough that near-black reads better than white.
    expect(glyphInk("hsl(290 72% 58%)")).toBe("text-neutral-950"); // purple
    expect(glyphInk("hsl(60 72% 58%)")).toBe("text-neutral-950"); // yellow
    expect(glyphInk("hsl(120 72% 58%)")).toBe("text-neutral-950"); // green
  });

  it("falls back to the dark ink for a colour it cannot read", () => {
    expect(glyphInk("#38bdf8")).toBe("text-neutral-950");
  });
});

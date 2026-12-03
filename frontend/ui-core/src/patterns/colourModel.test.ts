import { describe, expect, it } from "vitest";

import { formatColour, hexToHsv, hsvToHex, parseColour } from "./colourModel";

describe("the colour model", () => {
  it("goes from hex to hue, saturation and value and back", () => {
    expect(hexToHsv("#FF0000")).toEqual({ h: 0, s: 100, v: 100 });
    expect(hsvToHex({ h: 120, s: 100, v: 100 })).toBe("#00FF00");
    expect(hsvToHex(hexToHsv("#D0CE2A"))).toBe("#D0CE2A");
  });

  it("writes a colour in each format a person reads", () => {
    expect(formatColour("#D0CE2A", "hex")).toBe("D0CE2A");
    expect(formatColour("#D0CE2A", "rgb")).toBe("208, 206, 42");
    expect(formatColour("#FF0000", "hsl")).toBe("0°, 100%, 50%");
  });

  it("reads bare numbers in the field's format, and a written-out colour as itself", () => {
    expect(parseColour("2c68f6", "hex")).toBe("#2C68F6");
    expect(parseColour("#fff", "rgb")).toBe("#FFFFFF");
    expect(parseColour("208, 206, 42", "rgb")).toBe("#D0CE2A");
    expect(parseColour("rgb(208 206 42)", "hex")).toBe("#D0CE2A");
    expect(parseColour("0, 100%, 50%", "hsl")).toBe("#FF0000");
    expect(parseColour("hsl(120, 100%, 50%)", "rgb")).toBe("#00FF00");
  });

  it("answers nothing for what is not a colour yet", () => {
    expect(parseColour("2c6", "hex")).toBeNull();
    expect(parseColour("300, 0, 0", "rgb")).toBeNull();
    expect(parseColour("10, 20", "hsl")).toBeNull();
  });
});

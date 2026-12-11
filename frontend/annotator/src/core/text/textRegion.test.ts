import { describe, expect, it } from "vitest";

import type { Annotation, Attribute, LabelClass } from "../types";
import {
  awaitsTranscription,
  isUnreadable,
  legibilityValue,
  needsTranscription,
  readTextRegion,
  unreadableAttribute,
} from "./textRegion";

function attribute(name: string, kind: Attribute["kind"]): Attribute {
  return { name, kind, required: false, options: kind === "select" ? ["yes", "no"] : null, default: null };
}

function word(legibilityKind: Attribute["kind"] = "boolean"): LabelClass {
  return {
    name: "word",
    geometries: ["obb"],
    color: null,
    attributes: [attribute("text", "string"), attribute("legible", legibilityKind), attribute("order", "number")],
    text: { transcription: "text", legibility: "legible", reading_order: "order" },
  };
}

const withAttributes = (attributes: Annotation["attributes"]): Pick<Annotation, "attributes"> => ({ attributes });

describe("readTextRegion", () => {
  it("is null for a class that designates no text", () => {
    const plain: LabelClass = { name: "car", geometries: ["bbox"], color: null, attributes: [] };
    expect(readTextRegion(withAttributes({ text: "x" }), plain)).toBeNull();
    expect(readTextRegion(withAttributes({}), undefined)).toBeNull();
  });

  it("keeps an unread region, an empty reading and an unreadable region apart", () => {
    const unread = readTextRegion(withAttributes({}), word());
    const empty = readTextRegion(withAttributes({ text: "", legible: true }), word());
    const unreadable = readTextRegion(withAttributes({ legible: false }), word());
    expect(unread).toEqual({ transcription: null, legible: null, readingOrder: null });
    expect(empty).toEqual({ transcription: "", legible: true, readingOrder: null });
    expect(unreadable).toEqual({ transcription: null, legible: false, readingOrder: null });
    expect(needsTranscription(unread!)).toBe(true);
    expect(needsTranscription(empty!)).toBe(false);
    expect(needsTranscription(unreadable!)).toBe(false);
    expect(isUnreadable(unreadable!)).toBe(true);
    expect(isUnreadable(empty!)).toBe(false);
  });

  it("reads the reading order only as a number", () => {
    expect(readTextRegion(withAttributes({ order: 3 }), word())?.readingOrder).toBe(3);
    expect(readTextRegion(withAttributes({ order: "3" }), word())?.readingOrder).toBeNull();
  });

  it("does not interpret a select legibility", () => {
    const reading = readTextRegion(withAttributes({ legible: "no" }), word("select"));
    expect(reading?.legible).toBeNull();
    expect(needsTranscription(reading!)).toBe(true);
  });
});

describe("awaitsTranscription", () => {
  it("holds for an unread region of a text class only", () => {
    const plain: LabelClass = { name: "car", geometries: ["bbox"], color: null, attributes: [] };
    expect(awaitsTranscription(withAttributes({}), word())).toBe(true);
    expect(awaitsTranscription(withAttributes({ text: "" }), word())).toBe(false);
    expect(awaitsTranscription(withAttributes({ legible: false }), word())).toBe(false);
    expect(awaitsTranscription(withAttributes({}), plain)).toBe(false);
  });
});

describe("unreadableAttribute", () => {
  it("names the legibility attribute only when it is a boolean", () => {
    expect(unreadableAttribute(word())).toBe("legible");
    expect(unreadableAttribute(word("select"))).toBeNull();
    expect(unreadableAttribute(undefined)).toBeNull();
  });

  it("marks unreadable as false on the attribute", () => {
    expect(legibilityValue(true)).toBe(false);
    expect(legibilityValue(false)).toBe(true);
  });
});

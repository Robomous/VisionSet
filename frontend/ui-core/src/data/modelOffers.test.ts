import { describe, expect, it } from "vitest";

import { identityOf, modelsFor, offeredEntries, shapesOf, tasksAcross, tasksOf, type Offer } from "./modelOffers";
import type { InstalledProvider } from "./inferenceQueries";

const DETECT_TEXT: Offer = { task: "detect", prompt: "text_detect", produces: ["bbox"], modality: "image" };
const SEGMENT_POINT: Offer = { task: "segment", prompt: "point_suggest", produces: ["mask"], modality: "image" };

const twoTask = { model_id: "acme/duo", model_revision: "abc", offers: [DETECT_TEXT, SEGMENT_POINT] };
const segmenter = { model_id: "acme/seg", model_revision: "abc", offers: [SEGMENT_POINT] };
const undeclared: { model_id: string; model_revision: string; offers?: Offer[] } = { model_id: "acme/none", model_revision: "abc" };
const all = [twoTask, segmenter, undeclared];

describe("modelsFor", () => {
  it("lists a two-task checkpoint once in each task it answers", () => {
    expect(modelsFor(all, { task: "detect" })).toEqual([twoTask]);
    expect(modelsFor(all, { task: "segment" })).toEqual([twoTask, segmenter]);
  });

  it("never lists it where only a cross-offer combination would match", () => {
    expect(modelsFor(all, { task: "detect", prompt: "point_suggest" })).toEqual([]);
    expect(modelsFor(all, { task: "segment", prompt: "text_detect" })).toEqual([]);
    expect(modelsFor(all, { prompt: "point_suggest", geometries: ["bbox"] })).toEqual([]);
  });

  it("asks nothing of an axis it is not given, and a model declaring nothing answers nothing", () => {
    expect(modelsFor(all)).toEqual([twoTask, segmenter]);
    expect(modelsFor([undeclared], { task: "detect" })).toEqual([]);
  });

  it("reads one offer whole: its shapes and its tasks", () => {
    expect(tasksOf(twoTask)).toEqual(["detect", "segment"]);
    expect(tasksOf(twoTask, { prompt: "text_detect" })).toEqual(["detect"]);
    expect(shapesOf(twoTask, { prompt: "point_suggest" })).toEqual(["mask"]);
    expect(tasksAcross(all)).toEqual(["detect", "segment"]);
    expect(identityOf(twoTask)).toBe("acme/duo@abc");
  });
});

describe("browser models", () => {
  it("project through the same selector by their declared offers", () => {
    const browser = { id: "efficient-sam-ti", offers: [SEGMENT_POINT] };
    const undeclaredBrowser: { id: string; offers?: Offer[] } = { id: "other" };
    expect(modelsFor([browser, undeclaredBrowser], { prompt: "point_suggest", geometries: ["mask"] })).toEqual([browser]);
    expect(modelsFor([browser], { task: "detect" })).toEqual([]);
  });
});

describe("offeredEntries", () => {
  it("gives each curated entry the offers its family declares", () => {
    const provider = {
      provider_id: "p",
      families: {},
      runtime: {},
      offers: { duo: [DETECT_TEXT, SEGMENT_POINT] },
      curated: [
        { model_id: "acme/duo", model_revision: "abc", family: "duo", capability: "text_detect" },
        { model_id: "acme/other", model_revision: "abc", family: "other", capability: "text_detect" },
      ],
    } as unknown as InstalledProvider;
    const [duo, other] = offeredEntries([provider]);
    expect(modelsFor([duo!, other!], { task: "segment" })).toEqual([duo]);
  });
});

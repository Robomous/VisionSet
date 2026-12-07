import { describe, expect, it } from "vitest";

import type { Connection } from "../data/inferenceQueries";
import { classGeometriesFor, outlinersFor, proposalModels, proposalShapes, proposalTasks } from "./proposalModels";

function model(id: string, offers: readonly { task: string; prompt: string; produces: string[] }[], setup = "ready"): Connection {
  return {
    id,
    name: id,
    model_id: `org/${id}`,
    model_revision: "main",
    setup_state: setup,
    weights_cache: null,
    allowed_actions: [],
    offers: offers.map((offer) => ({ ...offer, modality: "image" })),
  } as unknown as Connection;
}

const SCHEMA = {
  classes: [
    { name: "car", geometries: ["bbox", "polygon"] },
    { name: "road", geometries: ["mask"] },
    { name: "night", geometries: ["classification_tag"] },
  ],
};

const DETECTOR = model("detector", [
  { task: "detect", prompt: "text_detect", produces: ["bbox"] },
  { task: "segment", prompt: "text_detect", produces: ["polygon", "mask"] },
  { task: "pose", prompt: "text_detect", produces: ["keypoints"] },
]);
const CLICKER = model("clicker", [{ task: "segment", prompt: "point_suggest", produces: ["polygon"] }]);
const OUTLINER = model("outliner", [{ task: "segment", prompt: "box_suggest", produces: ["polygon"] }]);
const PENDING = model("pending", [{ task: "detect", prompt: "text_detect", produces: ["bbox"] }], "not_set_up");

describe("proposal models", () => {
  it("offers only schema-prompted models, and lists one that would answer but is not set up", () => {
    const { candidates, unavailable } = proposalModels([DETECTOR, CLICKER, OUTLINER, PENDING], SCHEMA, []);
    expect(candidates.map((one) => one.id)).toEqual(["detector"]);
    expect(unavailable.map((one) => one.connection.id)).toEqual(["pending"]);
  });

  it("names the tasks whose shapes a class of the schema can hold", () => {
    expect(proposalTasks(DETECTOR, SCHEMA)).toEqual(["detect", "segment"]);
  });

  it("asks each class only for the shapes it holds and the offer draws", () => {
    expect(classGeometriesFor(SCHEMA, proposalShapes(DETECTOR, "segment"))).toEqual({ car: ["polygon"], road: ["mask"] });
    expect(classGeometriesFor(SCHEMA, proposalShapes(DETECTOR, "detect"))).toEqual({ car: ["bbox"] });
    expect(classGeometriesFor(SCHEMA, proposalShapes(DETECTOR, "pose"))).toEqual({});
  });

  it("offers an outliner only for a detector of boxes from words, never the detector itself", () => {
    expect(outlinersFor([DETECTOR, OUTLINER, CLICKER], DETECTOR).map((one) => one.id)).toEqual(["outliner"]);
    expect(outlinersFor([DETECTOR, OUTLINER], OUTLINER)).toEqual([]);
  });
});

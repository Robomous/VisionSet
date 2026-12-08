import { describe, expect, it } from "vitest";

import type { Connection } from "../data/inferenceQueries";
import { preLabelModels } from "../screens/preLabelModels";
import { classGeometriesFor, outlinersFor, posersFor, proposalModels, proposalShapes, proposalTasks } from "./proposalModels";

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

  describe("detector-to-pose", () => {
    const PEOPLE = { classes: [{ name: "person", geometries: ["keypoints"] }] };
    const FINDER = model("finder", [{ task: "detect", prompt: "class_list", produces: ["bbox"] }]);
    const POSER = model("poser", [{ task: "pose", prompt: "box_suggest", produces: ["keypoints"] }]);
    const UNSET_POSER = model("unset-poser", [{ task: "pose", prompt: "box_suggest", produces: ["keypoints"] }], "not_set_up");

    it("offers a detector for a keypoints-only schema only while a usable pose model can follow it", () => {
      expect(proposalModels([FINDER, POSER], PEOPLE, []).candidates.map((one) => one.id)).toEqual(["finder"]);
      expect(proposalModels([FINDER, UNSET_POSER], PEOPLE, []).candidates).toEqual([]);
      expect(proposalModels([FINDER, POSER], { classes: [{ name: "road", geometries: ["mask"] }] }, []).candidates).toEqual([]);
    });

    it("never offers the pose model itself as the model asked first, nor to pre-labeling", () => {
      expect(proposalModels([POSER], PEOPLE, []).candidates).toEqual([]);
      expect(preLabelModels([POSER, FINDER], ["keypoints", "bbox"], []).candidates.map((one) => one.id)).toEqual(["finder"]);
    });

    it("says a pose model is waiting for a detector when none can find people", () => {
      expect(proposalModels([POSER, CLICKER], PEOPLE, []).poseNeedsDetector).toBe(true);
      expect(proposalModels([POSER, FINDER], PEOPLE, []).poseNeedsDetector).toBe(false);
      expect(proposalModels([FINDER], PEOPLE, []).poseNeedsDetector).toBe(false);
    });

    it("pairs a box-finding detector with usable pose models only, never with itself or a segmenter", () => {
      expect(posersFor([FINDER, POSER, UNSET_POSER, OUTLINER], PEOPLE, FINDER).map((one) => one.id)).toEqual(["poser"]);
      expect(posersFor([FINDER, POSER], PEOPLE, CLICKER)).toEqual([]);
      expect(posersFor([FINDER, POSER], SCHEMA, FINDER)).toEqual([]);
      const both = model("both", [
        { task: "detect", prompt: "class_list", produces: ["bbox"] },
        { task: "pose", prompt: "box_suggest", produces: ["keypoints"] },
      ]);
      expect(posersFor([both, POSER], PEOPLE, both).map((one) => one.id)).toEqual(["poser"]);
    });
  });
});

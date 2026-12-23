import { expect, it } from "vitest";

import { recordLines } from "./objectRowModel";
import { browserClaim, pointClaim } from "./suggestClaim";

const offer = (task: string, prompt: string, produces: string[]) => ({ task, prompt, produces, modality: "image" }) as never;

it("claims the one task a browser model offers for a point in this shape, and none where it is not one", () => {
  const model = { offers: [offer("segment", "point_suggest", ["mask"]), offer("detect", "text_detect", ["bbox"])] };
  expect(browserClaim(model, "sam@r1", "bbox")).toEqual({ prompt: "point_suggest", task: "segment" });
  const two = { offers: [offer("segment", "point_suggest", ["polygon"]), offer("detect", "point_suggest", ["bbox", "polygon"])] };
  expect(browserClaim(two, "sam@r1", "bbox")).toEqual({ prompt: "point_suggest", task: "detect" });
  expect(browserClaim(two, "sam@r1", "polygon")).toEqual({ prompt: "point_suggest", task: null });
  expect(browserClaim({}, "sam@r1", "polygon")).toEqual({ prompt: "point_suggest", task: null });
});

it("claims nothing for a model reference the server would refuse", () => {
  for (const ref of ["sam", "sam@", "@r1"]) expect(browserClaim({}, ref, "bbox")).toBeUndefined();
});

it("claims whoever was asked, and a connection only for its own model", () => {
  const connection = { id: "c1", model_id: "org/sam", model_revision: "r1" };
  expect(pointClaim({ kind: "server", connection }, "org/sam@r1", "bbox")).toEqual({ connection_id: "c1", prompt: "point_suggest", task: null });
  expect(pointClaim({ kind: "server", connection }, "other@r1", "bbox")).toBeUndefined();
  expect(pointClaim({ kind: "browser", model: {} }, "org/sam@r1", "bbox")).toEqual({ prompt: "point_suggest", task: null });
});

it("names a browser's record in words", () => {
  const inference = { model_id: "sam", model_revision: "r1", task: "segment", prompt: "point_suggest", runtime: "browser" } as const;
  expect(recordLines({ provenance: "model", model_ref: "sam@r1", inference })).toContainEqual({ term: "Runtime", value: "In a browser" });
});

import { expect, it } from "vitest";

import type { CuratedEntry } from "../data/inferenceQueries";
import type { Offer, OfferedEntry } from "../data/modelOffers";
import { groupsOf } from "./inferenceCatalog";
import {
  NO_MODEL_FILTERS,
  filterModels,
  isNarrowing,
  modelsIn,
  narrowToTask,
  searchModels,
  taskChoices,
} from "./modelListFilter";

function offer(task: string, prompt: string, produces: Offer["produces"]): Offer {
  return { task, prompt, produces, modality: "image" };
}

function offered(model_id: string, capability: string, offers: readonly Offer[]): OfferedEntry {
  const entry: CuratedEntry = {
    provider_id: "acme",
    model_id,
    model_revision: "0".repeat(40),
    family: "acme",
    capability,
    hint: "",
    access_note: null,
    access_url: null,
    admission: { state: "admitted", reason: null },
    runtime: { supported: true, code: null, reason: null },
    weights_cache: null,
    bytes_needed: null,
  };
  return { ...entry, offers };
}

const SAM = offered("facebook/SAM-like", "point_suggest", [
  offer("detect", "point_suggest", ["bbox"]),
  offer("segment", "point_suggest", ["polygon"]),
]);
const DINO = offered("IDEA-Research/grounding-dino-tiny", "text_detect", [offer("detect", "text_detect", ["bbox"])]);
const POSE = offered("acme/rtmpose-like", "box_suggest", [offer("pose", "box_suggest", ["keypoints"])]);
const FUTURE = offered("acme/tracker", "unprompted", [offer("track", "unprompted", ["bbox"])]);
const LEGACY = offered("acme/legacy-seg", "point_suggest", []);

function ids(groups: ReturnType<typeof groupsOf<OfferedEntry>>): Record<string, string[]> {
  return Object.fromEntries(groups.map((group) => [group.key, group.entries.map((one) => one.model_id)]));
}

it("searches the model id for the trimmed query, ignoring case", () => {
  const groups = groupsOf([SAM, DINO, POSE]);

  expect(ids(searchModels(groups, "  sam-LIKE "))).toEqual({
    "segment:point_suggest": ["facebook/SAM-like"],
    "detect:point_suggest": ["facebook/SAM-like"],
  });
  expect(searchModels(groups, "   ")).toBe(groups);
});

it("matches the id only, never the hint or the heading", () => {
  const groups = groupsOf([{ ...DINO, hint: "pose all the things" }, POSE]);

  expect(ids(searchModels(groups, "pose"))).toEqual({ "pose:box_suggest": ["acme/rtmpose-like"] });
  expect(searchModels(groups, "Detect")).toEqual([]);
});

it("narrows to one task's headings, and a multi-task model appears only under that task's", () => {
  const groups = groupsOf([SAM, DINO, POSE]);

  expect(ids(narrowToTask(groups, "segment"))).toEqual({ "segment:point_suggest": ["facebook/SAM-like"] });
  expect(ids(narrowToTask(groups, "detect"))).toEqual({
    "detect:text_detect": ["IDEA-Research/grounding-dino-tiny"],
    "detect:point_suggest": ["facebook/SAM-like"],
  });
  expect(narrowToTask(groups, null)).toBe(groups);
});

it("keeps an entry that declares no task under All only, though its heading names one", () => {
  const groups = groupsOf([LEGACY, SAM]);

  expect(ids(groups)["segment:point_suggest"]).toEqual(["acme/legacy-seg", "facebook/SAM-like"]);
  expect(ids(narrowToTask(groups, "segment"))).toEqual({ "segment:point_suggest": ["facebook/SAM-like"] });
  expect(modelsIn(narrowToTask(groupsOf([LEGACY]), "segment"))).toEqual([]);
});

it("narrows to a task this build has no name for, rather than dropping it", () => {
  const groups = groupsOf([SAM, FUTURE]);

  expect(ids(narrowToTask(groups, "track"))).toEqual({ "track:unprompted": ["acme/tracker"] });
});

it("combines the search and the task, and drops every heading left empty", () => {
  const groups = groupsOf([SAM, DINO, POSE]);

  expect(ids(filterModels(groups, { query: "dino", task: "detect" }))).toEqual({
    "detect:text_detect": ["IDEA-Research/grounding-dino-tiny"],
  });
  expect(filterModels(groups, { query: "dino", task: "segment" })).toEqual([]);
  expect(filterModels(groups, NO_MODEL_FILTERS)).toBe(groups);
});

it("counts a model once however many headings list it", () => {
  const groups = groupsOf([SAM, DINO]);

  expect(modelsIn(groups).map((one) => one.model_id)).toEqual(["facebook/SAM-like", "IDEA-Research/grounding-dino-tiny"]);
});

it("offers only the tasks the offers declare, named, and an unknown one as its raw value", () => {
  expect(taskChoices([SAM, LEGACY, FUTURE])).toEqual([
    { value: "detect", label: "Detect" },
    { value: "segment", label: "Segment" },
    { value: "track", label: "track" },
  ]);
  expect(taskChoices([LEGACY])).toEqual([]);
});

it("narrows while a query or a task is set, and a blank query is none", () => {
  expect(isNarrowing(NO_MODEL_FILTERS)).toBe(false);
  expect(isNarrowing({ query: "  ", task: null })).toBe(false);
  expect(isNarrowing({ query: "x", task: null })).toBe(true);
  expect(isNarrowing({ query: "", task: "detect" })).toBe(true);
});

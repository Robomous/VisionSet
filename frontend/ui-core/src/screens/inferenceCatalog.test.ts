/**
 * What the form makes of a served catalog, which no screen test can see.
 *
 * A form test can prove the select is built from these functions. It cannot
 * prove what happens to an entry whose capability this build has never heard of,
 * to a catalog holding nothing, or to a preferred default that is not installed
 * — and those are the cases a served list has and a hardcoded one did not.
 *
 * What used to be asserted here and is **not** gone: that every entry pins a
 * commit rather than a branch, and that every entry says what it is for. Those
 * are properties of a driver's declaration now, and
 * `tests/inference/test_provider_conformance.py` holds every installed driver to
 * them — including drivers this repository did not write, which is the half no
 * test in this file could ever have covered.
 */

import { expect, it } from "vitest";

import type { CuratedEntry } from "../data/inferenceQueries";
import type { Offer, OfferedEntry } from "../data/modelOffers";
import fixture from "../testing/serverOffers.fixture.json";
import {
  DEVICES,
  PREFERRED_MODEL_ID,
  accessFor,
  defaultEntry,
  entriesOf,
  entryFor,
  groupsOf,
  precisionOn,
  precisionsFor,
} from "./inferenceCatalog";

const COMMIT = "0".repeat(40);

function entry(overrides: Partial<CuratedEntry> = {}): CuratedEntry {
  return {
    provider_id: "acme",
    model_id: "acme/seg-small",
    model_revision: COMMIT,
    family: "acme_seg",
    capability: "point_suggest",
    hint: "small — light on a CPU",
    access_note: null,
    access_url: null,
    admission: { state: "admitted", reason: null },
    runtime: { supported: true, code: null, reason: null },
    weights_cache: null,
    bytes_needed: null,
    ...overrides,
  };
}

it("flattens the drivers into one list of offers, in the order they were served", () => {
  const flat = entriesOf([
    { provider_id: "acme", families: {}, runtime: {}, curated: [entry({ model_id: "a" }), entry({ model_id: "b" })] },
    { provider_id: "zeta", families: {}, runtime: {}, curated: [entry({ model_id: "c" })] },
  ]);

  expect(flat.map((one) => one.model_id)).toEqual(["a", "b", "c"]);
});

it("groups the offers under the heading this build has for each ability", () => {
  const groups = groupsOf([
    entry({ model_id: "a", capability: "point_suggest" }),
    entry({ model_id: "b", capability: "text_detect" }),
  ]);

  expect(groups.map((one) => one.key)).toEqual(["segment:point_suggest", "detect:text_detect"]);
  expect(groups[0]!.label).toBe("Segment — click to mask");
});

it("renders no heading over an ability nothing offers a model for", () => {
  // A section of the dashboard that holds nothing is an invitation. A group in a
  // select that holds nothing is a heading over an empty space, which is chrome
  // rather than information.
  const groups = groupsOf([entry({ capability: "point_suggest" })]);

  expect(groups.map((one) => one.key)).toEqual(["segment:point_suggest"]);
});

it("shows an ability this build has never heard of under its own name", () => {
  // The capability vocabulary is open, so a newer server or an installed driver
  // may name one this build was not compiled against. Dropping it would hide a
  // model the installation can actually run.
  const groups = groupsOf([
    entry({ model_id: "a", capability: "point_suggest" }),
    entry({ model_id: "b", capability: "depth_estimate" }),
  ]);

  expect(groups.map((one) => one.key)).toEqual(["segment:point_suggest", "depth_estimate"]);
  expect(groups[1]!.label).toBe("depth_estimate");
});

it("keeps the catalog's size ladder within a group and the group order across them", () => {
  const groups = groupsOf([
    entry({ model_id: "det-tiny", capability: "text_detect" }),
    entry({ model_id: "seg-tiny" }),
    entry({ model_id: "seg-large" }),
    entry({ model_id: "det-base", capability: "text_detect" }),
  ]);

  expect(groups.map((one) => one.entries.map((e) => e.model_id))).toEqual([
    ["seg-tiny", "seg-large"],
    ["det-tiny", "det-base"],
  ]);
  expect(groups[1]!.label).toBe("Detect — describe in text");
});

function offer(task: string, prompt: string, produces: Offer["produces"]): Offer {
  return { task, prompt, produces, modality: "image" };
}

function offered(model_id: string, capability: string, offers: readonly Offer[]): OfferedEntry {
  return { ...entry({ model_id, capability }), offers };
}

const SAM = offered("facebook/sam-like", "point_suggest", [
  offer("detect", "point_suggest", ["bbox"]),
  offer("segment", "box_suggest", ["polygon"]),
  offer("segment", "point_suggest", ["polygon"]),
]);
const RTMPOSE = offered("acme/rtmpose-like", "box_suggest", [offer("pose", "box_suggest", ["keypoints"])]);
const SIGLIP = offered("google/siglip-like", "text_detect", [
  offer("classify", "text_detect", ["classification_tag"]),
]);
const RFDETR_SEG = offered("acme/rf-detr-seg-like", "class_list", [
  offer("detect", "class_list", ["bbox"]),
  offer("segment", "class_list", ["mask"]),
]);
const UPERNET = offered("acme/upernet-like", "class_list", [offer("semantic", "class_list", ["mask"])]);

function membership(groups: ReturnType<typeof groupsOf<OfferedEntry>>): Record<string, string[]> {
  return Object.fromEntries(groups.map((group) => [group.label, group.entries.map((one) => one.model_id)]));
}

it("lists a checkpoint under every pair one of its offers answers, and under no other", () => {
  const groups = groupsOf([SAM, RTMPOSE, SIGLIP, RFDETR_SEG, UPERNET]);

  expect(membership(groups)).toEqual({
    "Segment — click to mask": ["facebook/sam-like"],
    "Detect — from the model's own classes": ["acme/rf-detr-seg-like"],
    "Segment — outline a box": ["facebook/sam-like"],
    "Pose — joints of each person": ["acme/rtmpose-like"],
    "Detect from a click": ["facebook/sam-like"],
    "Classify from words": ["google/siglip-like"],
    "Segment from its own classes": ["acme/rf-detr-seg-like"],
    "Semantic from its own classes": ["acme/upernet-like"],
  });
  expect(groups.map((one) => one.key)).toEqual([
    "segment:point_suggest",
    "detect:class_list",
    "segment:box_suggest",
    "pose:box_suggest",
    "detect:point_suggest",
    "classify:text_detect",
    "segment:class_list",
    "semantic:class_list",
  ]);
});

it("keeps one identity across the groups and never lists it twice in one", () => {
  const groups = groupsOf([SAM, RFDETR_SEG, SAM]);

  for (const group of groups) {
    const ids = group.entries.map((one) => one.model_id);
    expect(new Set(ids).size).toBe(ids.length);
  }
  const listings = groups.flatMap((group) => group.entries.filter((one) => one.model_id === SAM.model_id));
  expect(listings).toHaveLength(3);
  expect(new Set(listings).size).toBe(1);
});

it("shares a heading between a legacy entry and an offer of the same pair", () => {
  const legacy = entry({ model_id: "acme/legacy-seg", capability: "point_suggest" });
  const groups = groupsOf([legacy, SAM]);

  expect(groups[0]).toMatchObject({ key: "segment:point_suggest", label: "Segment — click to mask" });
  expect(groups[0]!.entries.map((one) => one.model_id)).toEqual(["acme/legacy-seg", "facebook/sam-like"]);
});

it("opens on an offer answering a point prompt even when it is not the entry's first", () => {
  const textFirst = offered("acme/text-then-point", "text_detect", [
    offer("detect", "text_detect", ["bbox"]),
    offer("segment", "point_suggest", ["polygon"]),
  ]);
  const staleCapability = offered("acme/stale", "point_suggest", [offer("pose", "box_suggest", ["keypoints"])]);

  expect(defaultEntry([RTMPOSE, staleCapability, textFirst, SAM])?.model_id).toBe("acme/text-then-point");
  expect(defaultEntry([RTMPOSE, SIGLIP, RFDETR_SEG, staleCapability])).toBeUndefined();
});

it("groups a pose model under Pose, though it is asked with a box like an outliner", () => {
  const groups = groupsOf([
    offered("acme/outline", "box_suggest", [offer("segment", "box_suggest", ["polygon"])]),
    offered("acme/pose", "box_suggest", [offer("pose", "box_suggest", ["keypoints"])]),
  ]);

  expect(groups.map((one) => [one.key, one.label, one.entries.map((e) => e.model_id)])).toEqual([
    ["segment:box_suggest", "Segment — outline a box", ["acme/outline"]],
    ["pose:box_suggest", "Pose — joints of each person", ["acme/pose"]],
  ]);
});

it("places the served RTMPose checkpoint under Pose and nowhere else", () => {
  const groups = groupsOf(entriesOf(fixture.providers as never));
  const holding = groups.filter((one) => one.entries.some((e) => e.model_id === "robomous/rtmpose-m-coco-256x192"));

  expect(holding.map((one) => one.label)).toEqual(["Pose — joints of each person"]);
  expect(groups.find((one) => one.key === "pose:box_suggest")!.entries.map((e) => e.provider_id)).toEqual(["rtmpose"]);
});

it("opens on the preferred model when the installation offers it", () => {
  const chosen = defaultEntry([
    entry({ model_id: "acme/other" }),
    entry({ model_id: PREFERRED_MODEL_ID }),
  ]);

  expect(chosen?.model_id).toBe(PREFERRED_MODEL_ID);
});

it("falls back to the first point-prompt offer when the preferred one is absent", () => {
  // The whole reason the default is a product decision here rather than a flag on
  // the contract: an installation this repository never saw still opens on
  // something a person can use, and no plugin decides what that is.
  const chosen = defaultEntry([
    entry({ model_id: "acme/detect", capability: "text_detect" }),
    entry({ model_id: "acme/seg-tiny", capability: "point_suggest" }),
    entry({ model_id: "acme/seg-large", capability: "point_suggest" }),
  ]);

  expect(chosen?.model_id).toBe("acme/seg-tiny");
});

it("opens on nothing when no offer answers a point prompt", () => {
  expect(defaultEntry([])).toBeUndefined();
  expect(defaultEntry([entry({ capability: "text_detect" })])).toBeUndefined();
});

it("treats the pair as the identity of an offer", () => {
  const one = entry({ model_id: "acme/seg-small" });

  expect(entryFor([one], "acme/seg-small", COMMIT)).toBe(one);
  // The same model at another revision is a custom connection wearing a familiar
  // name, and calling it the offered entry would misreport its weights.
  expect(entryFor([one], "acme/seg-small", "deadbeef")).toBeUndefined();
});

it("answers the access requirement by model id alone", () => {
  // An access gate belongs to the repository: pinning another commit of the same
  // model exempts nobody from its terms, so a line that disappeared when the
  // revision was edited would hide a requirement that still applies.
  const gated = entry({
    model_id: "acme/gated",
    access_note: "Acme grants access by request.",
    access_url: "https://example.invalid/acme/gated",
    admission: { state: "admitted", reason: null },
  });

  expect(accessFor([gated], "acme/gated")).toEqual({
    note: "Acme grants access by request.",
    href: "https://example.invalid/acme/gated",
  });
  expect(accessFor([gated], "acme/ungated")).toBeUndefined();
});

it("says nothing about access when only half of it was declared", () => {
  // Either half alone is a requirement a form cannot finish stating before it
  // offers the download, so it states none of it and the refusal answers.
  const half = entry({ model_id: "acme/half", access_note: "Ask first." });

  expect(accessFor([half], "acme/half")).toBeUndefined();
});

it("offers the devices the kernel names, in the order the form offers them", () => {
  expect([...DEVICES]).toEqual(["cpu", "cuda", "mps"]);
});

it("offers half precision only where an adapter honours it", () => {
  expect(precisionsFor("cuda")).toEqual(["fp16", "fp32"]);
  expect(precisionsFor("cuda:1")).toEqual(["fp16", "fp32"]);
  expect(precisionsFor("cpu")).toEqual(["fp32"]);
  expect(precisionsFor("mps")).toEqual(["fp32"]);
});

it("keeps a precision that survives a device change and moves one that does not", () => {
  expect(precisionOn("cuda", "fp16")).toBe("fp16");
  expect(precisionOn("cpu", "fp16")).toBe("fp32");
  expect(precisionOn("cpu", "fp32")).toBe("fp32");
});

it("never opens on an entry the project has not admitted", () => {
  const entry = (model_id: string, state: string, capability = "point_suggest"): CuratedEntry =>
    ({ model_id, model_revision: "r", capability, admission: { state, reason: null } }) as never;
  expect(defaultEntry([entry("a/pending", "pending"), entry("a/denied", "denied"), entry("a/ok", "admitted")])?.model_id).toBe("a/ok");
  expect(defaultEntry([entry("a/pending", "pending"), entry("a/unreviewed", "unreviewed")])).toBeUndefined();
});

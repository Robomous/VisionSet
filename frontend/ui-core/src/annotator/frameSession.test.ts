/** An open frame's record of the server, when another client changes the frame. */

import type { AnnotatorStore, Command } from "@visionset/annotator";
import { describe, expect, it } from "vitest";

import { FrameSession } from "./frameSession";
import { isEmptyPlan, type WireAnnotation } from "./jobQueries";

const IMAGE = { id: "asset-1", width: 8, height: 4 };
const SCAN = { id: "asset-1", width: null, height: null, modality: "point_cloud" };

const SCHEMA = {
  project_id: "11111111-1111-4111-8111-111111111111",
  version: 1,
  classes: ["one", "other"].map((name) => ({
    name,
    geometries: ["bbox", "mask", "keypoints", "cuboid_3d"],
    color: null,
    attributes: [],
    keypoints: { names: ["a", "b"], skeleton: [[0, 1]] },
  })),
};

function row(id: string, geometry: Record<string, unknown>): WireAnnotation {
  return {
    id,
    asset_id: "asset-1",
    label_class: "one",
    schema_version: 1,
    geometry,
    attributes: {},
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
  } as WireAnnotation;
}

const BOX = row("box", { type: "bbox", x: 1, y: 1, width: 2, height: 2 });
const MASK = row("mask", { type: "mask", size: [4, 8], counts: "08h0" });
const POSE = row("pose", { type: "keypoints", points: [[1, 1], [2, 2]], visibility: [2, 2] });
const CUBOID = row("cuboid", { type: "cuboid_3d", center: [1, 0, 0], size: [4, 2, 1.5], yaw: 0 });

type Labeled = { readonly annotations: ReadonlyMap<string, { readonly label_class: string }> };

/** Reclassify every label of one document. */
function reclass<D extends Labeled>(store: AnnotatorStore<D> | null): void {
  const command: Command<D> = {
    label: "reclass",
    apply: (document) => ({
      ...document,
      annotations: new Map([...document.annotations].map(([id, one]) => [id, { ...one, label_class: "other" }])),
    }),
  };
  store?.execute(command);
}

/** A session whose every label was edited, saved, refused, and then found gone. */
function overtaken(asset: unknown, rows: readonly WireAnnotation[]): FrameSession {
  const session = new FrameSession(asset, SCHEMA, rows);
  const { store, scanStore, maskStore, poseStore } = session.getSnapshot();
  reclass(store);
  reclass(scanStore);
  reclass(maskStore);
  reclass(poseStore);
  const plan = session.plan();
  expect(plan.updated.map((one) => one.id).sort()).toEqual(rows.map((one) => one.id).sort());
  session.sending(plan);
  session.confirm([]);
  return session;
}

describe("labels edited here and deleted elsewhere", () => {
  const FRAMES = [
    ["an image's box, mask and pose", IMAGE, [BOX, MASK, POSE]],
    ["a scan's cuboid", SCAN, [CUBOID]],
  ] as const;

  it.each(FRAMES)("leaves %s out of the save until the person decides", (_name, asset, rows) => {
    const session = overtaken(asset, rows);
    expect(isEmptyPlan(session.plan())).toBe(true);
    expect(session.undecided().map((one) => one.id)).toEqual(rows.map((one) => one.id));
  });

  it.each(FRAMES)("drops %s, and asks again on an undo", (_name, asset, rows) => {
    const session = overtaken(asset, rows);
    session.dropDeleted();
    expect(session.undecided()).toEqual([]);
    expect(isEmptyPlan(session.plan())).toBe(true);

    const { store, scanStore, maskStore, poseStore } = session.getSnapshot();
    for (const one of [store, scanStore, maskStore, poseStore]) one?.undo();
    expect(session.undecided()).toHaveLength(rows.length);
  });

  it.each(FRAMES)("stores %s again as new labels, as edited", (_name, asset, rows) => {
    const session = overtaken(asset, rows);
    session.restoreDeleted();
    expect(session.undecided()).toEqual([]);
    const plan = session.plan();
    expect(plan.created.map((one) => [one.id, one.label_class])).toEqual(rows.map((one) => [one.id, "other"]));
    expect(plan.updated).toEqual([]);
    expect(plan.deleted).toEqual([]);
  });
});

describe("a read that arrives while somebody is working", () => {
  const ids = (session: FrameSession): string[] => [...session.getSnapshot().store.document.annotations.keys()];

  it("is taken in once the frame falls quiet", () => {
    const session = new FrameSession(IMAGE, SCHEMA, [BOX]);
    const read = [BOX, { ...BOX, id: "theirs" }];
    session.receive(read, false);
    expect(ids(session)).toEqual(["box"]);
    session.receive(read, true);
    expect(ids(session)).toEqual(["box", "theirs"]);
  });

  it("is never taken in after a save has moved the record", () => {
    const session = new FrameSession(IMAGE, SCHEMA, [BOX]);
    const read: WireAnnotation[] = [];
    reclass(session.getSnapshot().store);
    const plan = session.plan();
    session.sending(plan);
    session.receive(read, false);
    session.saved(plan, { created: [], updated: [{ ...BOX, label_class: "other" }] });
    session.receive(read, true);
    expect(ids(session)).toEqual(["box"]);
  });
});

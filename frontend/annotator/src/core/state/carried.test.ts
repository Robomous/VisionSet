import { describe, expect, it } from "vitest";

import type { Annotation, StoredAnnotation } from "../types";
import { parseAnnotations } from "../wire";
import { mergeCarried, deletedIds, partitionStored } from "./carried";
import { addAnnotationCommand, removeAnnotationsCommand, replaceAnnotationCommand } from "./commands";
import { CommandLog } from "./commandLog";
import { annotation, documentOf } from "./_sample";

const mask: StoredAnnotation = {
  ...annotation("mask-1"),
  geometry: { type: "mask", size: [480, 640], counts: "opaque" },
};
const cuboid: StoredAnnotation = {
  ...annotation("cuboid-1"),
  geometry: { type: "cuboid_3d", center: [0, 0, 1], size: [1, 1, 1], yaw: 0 },
};
const keypoints: StoredAnnotation = {
  ...annotation("kp-1"),
  geometry: { type: "keypoints", points: [[1, 2]], visibility: undefined },
};

describe("partitionStored", () => {
  it("splits drawn from carried, keeping order and identity", () => {
    const box = annotation("a");
    const tag: Annotation = { ...annotation("t"), geometry: { type: "classification_tag" } };
    const { drawn, carried } = partitionStored([mask, box, keypoints, tag, cuboid]);
    expect(drawn).toEqual([box, tag]);
    expect(drawn[0]).toBe(box);
    expect(carried).toEqual([mask, keypoints, cuboid]);
    expect(carried[0]).toBe(mask);
  });

  it("does not parse: a malformed annotation is still the parser's to refuse", () => {
    expect(() => parseAnnotations([{ id: "x", geometry: { type: "mask" } }])).toThrow();
  });
});

describe("carried annotations through an edit session", () => {
  const { drawn, carried } = partitionStored([annotation("a"), mask, cuboid, keypoints]);

  it("come back as the same objects after edits and an undo cycle", () => {
    const log = new CommandLog(documentOf());
    for (const a of drawn) log.execute(addAnnotationCommand(a));
    log.execute(replaceAnnotationCommand({ ...annotation("a"), geometry: { type: "classification_tag" } }));
    log.undo();
    log.redo();
    log.undo();
    log.undo();
    log.redo();
    const saved = mergeCarried(log.document, carried);
    expect(saved.slice(-3)).toEqual(carried);
    carried.forEach((c, i) => expect(saved[saved.length - 3 + i]).toBe(c));
    expect(saved.find((s) => s.id === "mask-1")?.geometry).toBe(mask.geometry);
  });

  it("are never reported deleted, while a drawn deletion is", () => {
    const loaded = ["a", "mask-1", "cuboid-1", "kp-1"];
    const log = new CommandLog(documentOf("a"));
    expect(deletedIds(loaded, log.document, carried)).toEqual([]);
    log.execute(removeAnnotationsCommand(["a"]));
    expect(deletedIds(loaded, log.document, carried)).toEqual(["a"]);
    log.undo();
    expect(deletedIds(loaded, log.document, carried)).toEqual([]);
  });
});

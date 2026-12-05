import { describe, expect, it } from "vitest";

import { AnnotatorStore } from "../state/store";
import { VERTEX_VISIBILITY, type AnnotationSchema, type AssetDescriptor, type StoredAnnotation } from "../types";
import { toAnnotationUpdate } from "../wire";
import {
  createPoseDocument,
  partitionPoses,
  poseDocumentFromWire,
  removePoseAnnotationsCommand,
  type PoseAnnotation,
  type PoseDocument,
} from "./poseDocument";
import {
  jointState,
  moveJointCommand,
  newPoseCommand,
  nextUnplacedJoint,
  nudgeJointCommand,
  placeJointCommand,
  placedJointCount,
  setJointVisibilityCommand,
  stepJoint,
  type PoseEditResult,
} from "./poseEdit";
import { topmostJointAt } from "./poseHit";
import { poseEditability } from "./posePolicy";

const { UNLABELED, OCCLUDED, VISIBLE } = VERTEX_VISIBILITY;

const ASSET: AssetDescriptor = { id: "asset-1", width: 200, height: 100 };
const NAMES = ["nose", "left_eye", "right_eye", "left_wrist", "right_wrist"];
const SCHEMA: AnnotationSchema = {
  project_id: "p",
  version: 4,
  classes: [
    {
      name: "person",
      geometries: ["bbox", "keypoints"],
      color: "#22c55e",
      attributes: [],
      keypoints: { names: NAMES, skeleton: [[0, 1], [0, 2], [1, 3], [2, 4]] },
    },
    { name: "loose", geometries: ["keypoints"], color: null, attributes: [], keypoints: null },
    {
      name: "strict",
      geometries: ["keypoints"],
      color: null,
      attributes: [{ name: "pose_kind", kind: "select", required: true, options: ["a", "b"], default: null }],
      keypoints: { names: ["a", "b"], skeleton: [] },
    },
    { name: "car", geometries: ["bbox"], color: null, attributes: [] },
  ],
  description: null,
  created_at: null,
  provenance: null,
};

function pose(id: string, points: [number, number][], visibility?: number[], extra: Partial<PoseAnnotation> = {}): PoseAnnotation {
  return {
    id,
    asset_id: ASSET.id,
    label_class: "person",
    schema_version: 4,
    geometry: { type: "keypoints", points, visibility: visibility as PoseAnnotation["geometry"]["visibility"] },
    attributes: {},
    provenance: "model",
    model_ref: "rtmpose",
    confidence: 0.42,
    job_id: null,
    inference: null,
    ...extra,
  };
}

const FIVE: [number, number][] = [
  [100, 20],
  [95, 15],
  [105, 15],
  [80, 60],
  [120, 60],
];

function command(result: PoseEditResult): NonNullable<Extract<PoseEditResult, { kind: "command" }>> {
  if (result.kind !== "command") throw new Error(`expected a command, got ${JSON.stringify(result)}`);
  return result;
}

function documentWith(...poses: PoseAnnotation[]): PoseDocument {
  return createPoseDocument(ASSET, SCHEMA, poses);
}

describe("the pose document", () => {
  it("takes only keypoints annotations from the wire and leaves the rest carried", () => {
    const box = { ...pose("b", FIVE), geometry: { type: "bbox", x: 1, y: 1, width: 5, height: 5 } } as unknown as StoredAnnotation;
    const kept = pose("k", FIVE);
    const { poses, carried } = partitionPoses([box, kept]);
    expect(poses.map((one) => one.id)).toEqual(["k"]);
    expect(carried.map((one) => one.id)).toEqual(["b"]);

    // Through the wire's text, which drops `kept`'s undefined `visibility`.
    const wire = JSON.stringify([box, kept]);
    const document = poseDocumentFromWire({
      asset: { id: ASSET.id, width: 200, height: 100 },
      schema: { project_id: "p", version: 4, classes: [{ name: "person", geometries: ["keypoints"], color: null, attributes: [], keypoints: { names: NAMES, skeleton: [] } }] },
      annotations: JSON.parse(wire),
    });
    expect([...document.annotations.keys()]).toEqual(["k"]);
  });
});

describe("whether a pose can be authored", () => {
  const classOf = (name: string) => SCHEMA.classes.find((one) => one.name === name)!;

  it("needs a class declaring keypoints and a named skeleton", () => {
    expect(poseEditability(classOf("person"), ASSET)).toMatchObject({ editable: true });
    expect(poseEditability(classOf("car"), ASSET)).toMatchObject({ editable: false, reason: "class-has-no-keypoints" });
    const loose = poseEditability(classOf("loose"), ASSET);
    expect(loose).toMatchObject({ editable: false, reason: "class-has-no-skeleton" });
    expect(loose.editable ? "" : loose.message).toContain("declares no named keypoints");
  });

  it("refuses a point cloud, and creating where a required attribute has no default", () => {
    expect(poseEditability(classOf("person"), { ...ASSET, modality: "point_cloud" })).toMatchObject({ reason: "not-an-image" });
    expect(poseEditability(classOf("strict"), ASSET)).toMatchObject({ reason: "required-attribute" });
    // A stored pose of that class is still correctable.
    expect(poseEditability(classOf("strict"), ASSET, { type: "keypoints", points: [[1, 1], [2, 2]], visibility: undefined })).toMatchObject({
      editable: true,
    });
  });

  it("keeps a pose whose slot count is not the skeleton's as it is", () => {
    const verdict = poseEditability(classOf("person"), ASSET, { type: "keypoints", points: [[1, 1], [2, 2]], visibility: undefined });
    expect(verdict).toMatchObject({ editable: false, reason: "slot-count-mismatch" });
  });
});

describe("placing a new pose", () => {
  it("creates one slot per named joint, the first placed and the rest explicitly unlabeled", () => {
    const document = documentWith();
    const result = command(newPoseCommand(document, "person", [10.5, 20.25], () => "new-1"));
    const after = result.command.apply(document);
    const created = after.annotations.get("new-1")!;
    expect(created.geometry.points).toHaveLength(NAMES.length);
    expect(created.geometry.points[0]).toEqual([10.5, 20.25]);
    expect(created.geometry.visibility).toEqual([VISIBLE, UNLABELED, UNLABELED, UNLABELED, UNLABELED]);
    expect(created.geometry.points.slice(1)).toEqual([[0, 0], [0, 0], [0, 0], [0, 0]]);
    expect(created).toMatchObject({ provenance: "human", confidence: null, model_ref: null, label_class: "person" });
  });

  it("clamps into the image frame and never rounds", () => {
    const document = documentWith();
    const after = command(newPoseCommand(document, "person", [250.7, -3], () => "n")).command.apply(document);
    expect(after.annotations.get("n")!.geometry.points[0]).toEqual([200, 0]);
  });

  it("refuses a class without a skeleton with the reason", () => {
    const result = newPoseCommand(documentWith(), "loose", [1, 1], () => "x");
    expect(result).toMatchObject({ kind: "refused", reason: "class-has-no-skeleton" });
  });

  it("walks the slots in schema order, and a skipped joint stays unlabeled", () => {
    let document = documentWith();
    document = command(newPoseCommand(document, "person", [100, 20], () => "p")).command.apply(document);
    const geometry = () => document.annotations.get("p")!.geometry;
    expect(nextUnplacedJoint(geometry(), 0)).toBe(1);
    document = command(placeJointCommand(document, "p", 1, [95, 15])).command.apply(document);
    // right_eye skipped: the cursor moves past it.
    expect(nextUnplacedJoint(geometry(), 2)).toBe(3);
    document = command(placeJointCommand(document, "p", 3, [80, 60], OCCLUDED)).command.apply(document);
    expect(geometry().visibility).toEqual([VISIBLE, VISIBLE, UNLABELED, OCCLUDED, UNLABELED]);
    expect(nextUnplacedJoint(geometry(), 4)).toBeNull();
    expect(placedJointCount(geometry())).toBe(3);
  });
});

describe("correcting joints", () => {
  it("moves one joint and leaves every other slot, its order and its visibility alone", () => {
    const document = documentWith(pose("p", FIVE, [2, 2, 1, 2, 0]));
    const after = command(moveJointCommand(document, "p", 3, [70.5, 65])).command.apply(document);
    const moved = after.annotations.get("p")!;
    expect(moved.geometry.points).toEqual([FIVE[0], FIVE[1], FIVE[2], [70.5, 65], FIVE[4]]);
    expect(moved.geometry.visibility).toEqual([2, 2, 1, 2, 0]);
    // Provenance and confidence are the model's still: a correction is not authorship.
    expect(moved).toMatchObject({ provenance: "model", confidence: 0.42, model_ref: "rtmpose" });
  });

  it("nudges by image pixels and refuses to move an unlabeled joint", () => {
    const document = documentWith(pose("p", FIVE, [2, 2, 2, 2, 0]));
    const after = command(nudgeJointCommand(document, "p", 0, [1, -10])).command.apply(document);
    expect(after.annotations.get("p")!.geometry.points[0]).toEqual([101, 10]);
    expect(moveJointCommand(document, "p", 4, [5, 5])).toMatchObject({ kind: "refused", reason: "joint-not-placed" });
  });

  it("switches visible and occluded in place, and drops an unlabeled joint's position", () => {
    const document = documentWith(pose("p", FIVE));
    const occluded = command(setJointVisibilityCommand(document, "p", 2, OCCLUDED)).command.apply(document);
    expect(occluded.annotations.get("p")!.geometry.points[2]).toEqual(FIVE[2]);
    expect(occluded.annotations.get("p")!.geometry.visibility).toEqual([2, 2, 1, 2, 2]);
    const unlabeled = command(setJointVisibilityCommand(occluded, "p", 2, UNLABELED)).command.apply(occluded);
    expect(unlabeled.annotations.get("p")!.geometry.points[2]).toEqual([0, 0]);
    expect(jointState(unlabeled.annotations.get("p")!.geometry, 2)).toBe(UNLABELED);
    expect(setJointVisibilityCommand(unlabeled, "p", 2, VISIBLE)).toMatchObject({ reason: "joint-not-placed" });
    expect(setJointVisibilityCommand(document, "p", 0, VISIBLE)).toEqual({ kind: "unchanged" });
  });

  it("re-places a skipped joint, which becomes visible", () => {
    const document = documentWith(pose("p", FIVE, [2, 2, 0, 2, 2]));
    const after = command(placeJointCommand(document, "p", 2, [104, 16])).command.apply(document);
    expect(after.annotations.get("p")!.geometry.points[2]).toEqual([104, 16]);
    expect(after.annotations.get("p")!.geometry.visibility).toEqual([2, 2, 2, 2, 2]);
  });

  it("refuses to correct a pose whose slot count is not the skeleton's", () => {
    const document = documentWith(pose("p", [[1, 1], [2, 2]]));
    expect(moveJointCommand(document, "p", 0, [5, 5])).toMatchObject({ kind: "refused", reason: "slot-count-mismatch" });
    expect(setJointVisibilityCommand(document, "p", 0, OCCLUDED)).toMatchObject({ reason: "slot-count-mismatch" });
  });

  it("leaves an untouched imported pose byte for byte, visibility omitted", () => {
    const imported = pose("p", FIVE, undefined, { provenance: "import" });
    expect(JSON.stringify(toAnnotationUpdate(imported).geometry)).toBe(JSON.stringify({ type: "keypoints", points: FIVE }));
  });

  it("undoes and redoes through the command history", () => {
    const store = new AnnotatorStore<PoseDocument>(documentWith(pose("a", FIVE)));
    store.execute(command(moveJointCommand(store.document, "a", 0, [10, 10])).command);
    store.execute(command(setJointVisibilityCommand(store.document, "a", 1, OCCLUDED)).command);
    store.execute(removePoseAnnotationsCommand(["a"]));
    expect(store.document.annotations.size).toBe(0);
    store.undo();
    store.undo();
    expect(store.document.annotations.get("a")!.geometry.points[0]).toEqual([10, 10]);
    expect(jointState(store.document.annotations.get("a")!.geometry, 1)).toBe(VISIBLE);
    expect(store.getSnapshot().undoLabel).toBe("move nose");
    store.undo();
    expect(store.document.annotations.get("a")!.geometry.points[0]).toEqual(FIVE[0]);
    store.redo();
    expect(store.getSnapshot().redoLabel).toBe("mark left_eye occluded");
  });
});

describe("named joint navigation", () => {
  it("steps in the skeleton's order and wraps at both ends", () => {
    expect(stepJoint(5, null, 1)).toBe(0);
    expect(stepJoint(5, null, -1)).toBe(4);
    expect(stepJoint(5, 4, 1)).toBe(0);
    expect(stepJoint(5, 0, -1)).toBe(4);
    expect(stepJoint(0, null, 1)).toBeNull();
  });
});

describe("hitting a joint", () => {
  it("answers the nearest placed joint, never an unlabeled one, preferring the selected person", () => {
    const back = pose("back", FIVE);
    const front = pose("front", FIVE.map(([x, y]) => [x + 2, y] as [number, number]), [2, 0, 2, 2, 2]);
    const document = documentWith(back, front);
    expect(topmostJointAt(document, [101, 20], 4)).toEqual({ id: "front", slot: 0 });
    expect(topmostJointAt(document, [101, 20], 4, { preferId: "back" })).toEqual({ id: "back", slot: 0 });
    // front's left eye is unlabeled at [0, 0], so the press near it lands on back's.
    expect(topmostJointAt(document, [96, 15], 2)).toEqual({ id: "back", slot: 1 });
    expect(topmostJointAt(document, [0, 0], 4)).toBeNull();
    expect(topmostJointAt(document, [101, 20], 4, { hiddenIds: new Set(["front"]) })).toEqual({ id: "back", slot: 0 });
  });
});

import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  AnnotatorStore,
  NEW_POSE,
  NEXT_JOINT,
  NUDGE_JOINT_LEFT_FAR,
  POSE_BINDINGS,
  POSE_ESCAPE,
  POSE_NUDGE_BINDINGS,
  POSE_REDO,
  POSE_UNDO,
  PREV_JOINT,
  SKIP_JOINT,
  TOGGLE_OCCLUDED,
  FINISH_POSE,
  createPoseDocument,
  type AnnotationSchema,
  type PoseAnnotation,
  type PoseDocument,
  type Tool,
} from "@visionset/annotator";

import { usePoseWorkspace } from "./poseWorkspace";

const SCHEMA: AnnotationSchema = {
  project_id: "p",
  version: 2,
  classes: [
    {
      name: "person",
      geometries: ["keypoints"],
      color: null,
      attributes: [],
      keypoints: { names: ["head", "left_hand", "right_hand"], skeleton: [[0, 1], [0, 2]] },
    },
    { name: "loose", geometries: ["keypoints"], color: null, attributes: [], keypoints: null },
    { name: "car", geometries: ["bbox"], color: null, attributes: [] },
  ],
  description: null,
  created_at: null,
  provenance: null,
};
const ASSET = { id: "a", width: 100, height: 80 };

function storeWith(...poses: PoseAnnotation[]): AnnotatorStore<PoseDocument> {
  return new AnnotatorStore<PoseDocument>(createPoseDocument(ASSET, SCHEMA, poses));
}

function mount(store: AnnotatorStore<PoseDocument>, tool: Tool = "keypoints", activeClass: string | null = "person") {
  return renderHook(
    (props: { tool: Tool; activeClass: string | null; suggesting?: boolean }) =>
      usePoseWorkspace({
        store,
        tool: props.tool,
        activeClass: props.activeClass,
        readOnly: false,
        hiddenIds: new Set(),
        sceneSelected: false,
        suggesting: props.suggesting ?? false,
      }),
    { initialProps: { tool, activeClass } as { tool: Tool; activeClass: string | null; suggesting?: boolean } },
  );
}

const chordsOf = (bindings: readonly { readonly chord: string }[]): string[] => bindings.map(({ chord }) => chord);
const JOINT_CHORDS = chordsOf(POSE_BINDINGS).filter((chord) => chord !== "enter" && chord !== "escape");
const NUDGE_CHORDS = chordsOf(POSE_NUDGE_BINDINGS);

const only = (store: AnnotatorStore<PoseDocument>): PoseAnnotation => [...store.document.annotations.values()][0]!;

describe("placing a person with the keypoints tool", () => {
  it("walks the skeleton in order, skips on request, and ends after the last joint", () => {
    const store = storeWith();
    const { result } = mount(store);
    expect(result.current!.nextJointName).toBe("head — new person");
    // Nothing placed yet: Enter and Escape are not the pose's to claim.
    expect(chordsOf(result.current!.bindings)).toEqual(JOINT_CHORDS);

    act(() => result.current!.place([10, 10]));
    const id = only(store).id;
    expect(result.current!.placing).toEqual({ id, slot: 1 });
    expect(result.current!.nextJointName).toBe("left_hand");
    expect(result.current!.selectedSlot).toBe(0);

    act(() => void result.current!.hostAction(SKIP_JOINT));
    expect(result.current!.placing).toEqual({ id, slot: 2 });
    act(() => result.current!.place([30, 40]));
    expect(result.current!.placing).toBeNull();
    expect(only(store).geometry).toEqual({ type: "keypoints", points: [[10, 10], [0, 0], [30, 40]], visibility: [2, 0, 2] });

    // The next press starts a second person.
    act(() => result.current!.place([60, 10]));
    expect(store.document.annotations.size).toBe(2);
    expect(result.current!.rows.map((row) => row.placed)).toEqual([2, 1]);
  });

  it("finishes a person early, and n lets go so the next press is a new one", () => {
    const store = storeWith();
    const { result } = mount(store);
    act(() => result.current!.place([10, 10]));
    let finished = false;
    act(() => {
      finished = result.current!.hostAction(FINISH_POSE);
    });
    expect(finished).toBe(true);
    expect(result.current!.placing).toBeNull();
    expect(result.current!.hostAction(FINISH_POSE)).toBe(false);
    act(() => void result.current!.hostAction(NEW_POSE));
    expect(result.current!.selected).toBeNull();
  });

  it("refuses a class with no skeleton, saying why, and places nothing", () => {
    const store = storeWith();
    const { result } = mount(store, "keypoints", "loose");
    expect(result.current!.toolBlocked).toContain("declares no named keypoints");
    expect(result.current!.canvas.onPlace).toBeNull();
  });

  it("stops placing when the tool is put down", () => {
    const store = storeWith();
    const { result, rerender } = mount(store);
    act(() => result.current!.place([10, 10]));
    rerender({ tool: "select", activeClass: null });
    expect(result.current!.placing).toBeNull();
  });
});

describe("correcting with the keyboard", () => {
  const POSE: PoseAnnotation = {
    id: "p1",
    asset_id: "a",
    label_class: "person",
    schema_version: 2,
    geometry: { type: "keypoints", points: [[50, 20], [40, 50], [60, 50]], visibility: undefined },
    attributes: {},
    provenance: "model",
    model_ref: "m",
    confidence: 0.5,
    job_id: null,
    inference: null,
  };

  it("steps named joints, nudges, toggles occlusion and undoes on the pose history", () => {
    const store = storeWith(POSE);
    const { result } = mount(store, "select", null);
    act(() => result.current!.select({ id: "p1", slot: null }));
    act(() => void result.current!.hostAction(NEXT_JOINT));
    expect(result.current!.selectedSlot).toBe(0);
    act(() => void result.current!.hostAction(PREV_JOINT));
    expect(result.current!.selectedSlot).toBe(2);
    expect(chordsOf(result.current!.bindings)).toEqual([...JOINT_CHORDS, "escape", ...NUDGE_CHORDS]);

    act(() => void result.current!.hostAction(NUDGE_JOINT_LEFT_FAR));
    expect(only(store).geometry.points[2]).toEqual([50, 50]);
    act(() => void result.current!.hostAction(TOGGLE_OCCLUDED));
    expect(only(store).geometry.visibility).toEqual([2, 2, 1]);
    // Correcting never changes whose pose it is or the model's confidence.
    expect(only(store)).toMatchObject({ provenance: "model", confidence: 0.5 });

    act(() => void result.current!.hostAction(POSE_UNDO));
    expect(only(store).geometry.visibility).toBeUndefined();
    act(() => void result.current!.hostAction(POSE_REDO));
    expect(only(store).geometry.visibility).toEqual([2, 2, 1]);

    act(() => void result.current!.hostAction(SKIP_JOINT));
    expect(only(store).geometry.visibility).toEqual([2, 2, 0]);
    // An unlabeled joint is not nudged, and the arrows fall through to the frame steps.
    expect(chordsOf(result.current!.bindings)).toEqual([...JOINT_CHORDS, "escape"]);

    act(() => void result.current!.hostAction(POSE_ESCAPE));
    expect(result.current!.selected).toBeNull();
    expect(result.current!.bindings).toEqual([]);
  });

  it("marks a reviewed proposal's rejects for deletion in one undo step", () => {
    const store = storeWith(POSE, { ...POSE, id: "p2" }, { ...POSE, id: "p3", provenance: "human" });
    const { result } = mount(store, "select", null);
    act(() => result.current!.keepOnly(new Set(["p1"])));
    expect([...store.document.annotations.keys()]).toEqual(["p1", "p3"]);
    act(() => result.current!.undo());
    expect(store.document.annotations.size).toBe(3);
  });
});

describe("the pose keys belong to the pose tools only", () => {
  const POSE: PoseAnnotation = {
    id: "p1",
    asset_id: "a",
    label_class: "person",
    schema_version: 2,
    geometry: { type: "keypoints", points: [[50, 20], [40, 50], [60, 50]], visibility: [2, 2, 2] },
    attributes: {},
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
  };

  it.each(["polygon", "bbox", "mask", "polyline"] as const)("puts the pose down and gives every key back when the %s tool is picked", (tool) => {
    const store = storeWith(POSE);
    const { result, rerender } = mount(store, "select", null);
    act(() => result.current!.select({ id: "p1", slot: 0 }));
    expect(result.current!.bindings.length).toBeGreaterThan(0);

    rerender({ tool, activeClass: "other" });
    expect(result.current!.bindings).toEqual([]);
    expect(result.current!.selected).toBeNull();
  });

  it("leaves Enter and Escape to a live suggestion session", () => {
    const store = storeWith(POSE);
    const { result, rerender } = mount(store);
    act(() => result.current!.placeJointNext("p1", 1));
    expect(chordsOf(result.current!.bindings)).toEqual(expect.arrayContaining(["enter", "escape"]));

    rerender({ tool: "keypoints", activeClass: "person", suggesting: true });
    expect(chordsOf(result.current!.bindings)).not.toContain("enter");
    expect(chordsOf(result.current!.bindings)).not.toContain("escape");
  });
});

describe("placing a joint from the inspector", () => {
  it("says why, and arms nothing, where the pose's class offers no keypoints tool", () => {
    const store = storeWith({
      id: "c1",
      asset_id: "a",
      label_class: "car",
      schema_version: 2,
      geometry: { type: "keypoints", points: [[1, 1]], visibility: [0] },
      attributes: {},
      provenance: "import",
      model_ref: null,
      confidence: null,
      job_id: null,
      inference: null,
    });
    const { result } = mount(store, "select", null);
    let armed = true;
    act(() => {
      armed = result.current!.placeJointNext("c1", 0);
    });
    expect(armed).toBe(false);
    expect(result.current!.placing).toBeNull();
    expect(result.current!.refusal).toContain("does not offer the keypoints tool");
  });
});

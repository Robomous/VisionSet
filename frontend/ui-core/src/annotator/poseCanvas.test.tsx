/**
 * Pressing a joint on the canvas (#1508): a click selects it and changes
 * nothing, and only a press that travels past the click slop drags it — from
 * where it was grabbed, not snapped to the pointer. jsdom lays nothing out and
 * the first view is the identity, so a client coordinate is an asset one.
 */

import {
  AnnotatorStore,
  documentFromWire,
  poseDocumentFromWire,
  type PoseDocument,
} from "@visionset/annotator";
import { AnnotatorCanvas, type PoseSelection } from "@visionset/annotator/react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { planPoseSave, type WireAnnotation } from "./jobQueries";

const SCHEMA = {
  project_id: "11111111-1111-4111-8111-111111111111",
  version: 1,
  classes: [
    {
      name: "person",
      geometries: ["keypoints"],
      color: "#a855f7",
      attributes: [],
      keypoints: { names: ["head", "hip"], skeleton: [[0, 1]] },
    },
  ],
};
const ASSET = { id: "asset-1", width: 1000, height: 800 };
const STORED: WireAnnotation = {
  id: "kp-1",
  asset_id: "asset-1",
  label_class: "person",
  schema_version: 1,
  geometry: { type: "keypoints", points: [[200, 200], [200, 400]], visibility: [2, 2] },
  attributes: {},
  provenance: "human",
  model_ref: null,
  confidence: null,
  job_id: null,
  inference: null,
} as unknown as WireAnnotation;

function mount(tool: "select" | "keypoints"): { readonly poses: AnnotatorStore<PoseDocument>; readonly onSelect: ReturnType<typeof vi.fn> } {
  const store = new AnnotatorStore(documentFromWire({ asset: ASSET, schema: SCHEMA, annotations: [] }));
  const poses = new AnnotatorStore<PoseDocument>(poseDocumentFromWire({ asset: ASSET, schema: SCHEMA, annotations: [STORED] }));
  const onSelect = vi.fn<(selected: PoseSelection | null) => void>();
  render(
    <AnnotatorCanvas
      store={store}
      imageSrc="blob:frame"
      activeClass={tool === "keypoints" ? "person" : null}
      onActivateClass={vi.fn()}
      tool={tool}
      poses={{ store: poses, selected: null, onSelect, onPlace: vi.fn() }}
    />,
  );
  return { poses, onSelect };
}

const pane = (): HTMLElement => screen.getByTestId("annotator-pane");
const head = (poses: AnnotatorStore<PoseDocument>) => poses.document.annotations.get("kp-1")!.geometry.points[0];

function gesture(path: readonly (readonly [number, number])[]): void {
  const [first, ...rest] = path;
  fireEvent.pointerDown(pane(), { button: 0, pointerId: 1, clientX: first![0], clientY: first![1] });
  for (const [x, y] of rest) fireEvent.pointerMove(pane(), { pointerId: 1, clientX: x, clientY: y });
  const last = path.at(-1)!;
  fireEvent.pointerUp(pane(), { button: 0, pointerId: 1, clientX: last[0], clientY: last[1] });
}

describe.each(["select", "keypoints"] as const)("a press on a joint with the %s tool", (tool) => {
  it("selects it and changes nothing — no coordinate, no history, no save", () => {
    const { poses, onSelect } = mount(tool);
    // Off the joint's centre, within its hit radius, with a jitter inside the click slop.
    gesture([[203, 202], [204, 203], [203, 202]]);

    expect(onSelect).toHaveBeenCalledWith({ id: "kp-1", slot: 0 });
    expect(head(poses)).toEqual([200, 200]);
    expect(poses.getSnapshot().canUndo).toBe(false);
    expect(planPoseSave(poses.document, [STORED]).updated).toEqual([]);
  });

  it("drags it once the pointer travels past the slop, keeping the grab offset", () => {
    const { poses } = mount(tool);
    gesture([[203, 202], [233, 252], [253, 282]]);

    expect(head(poses)).toEqual([250, 280]);
    expect(poses.getSnapshot().undoLabel).toBe("move head");
    expect(planPoseSave(poses.document, [STORED]).updated.map((one) => one.id)).toEqual(["kp-1"]);
  });

  it("records nothing for a drag that comes back to where it started", () => {
    const { poses } = mount(tool);
    gesture([[203, 202], [243, 242], [203, 202]]);

    expect(head(poses)).toEqual([200, 200]);
    expect(poses.getSnapshot().canUndo).toBe(false);
  });
});

import { describe, expect, it } from "vitest";

import {
  IDLE_REVIEW,
  answeredReview,
  askingReview,
  proposalToggled,
  withReviewFilters,
  type ReviewCandidate,
} from "../../core/interaction/proposalReview";
import { encodeMask } from "../../core/mask/rle";
import type { LabelClass, StoredGeometry } from "../../core/types";
import { paintPreviews, paintProposals } from "./paint";

const CLASSES: readonly LabelClass[] = [
  { name: "person", geometries: ["keypoints"], color: "#ff0000", attributes: [], keypoints: { names: ["a", "b", "c"], skeleton: [[0, 1], [1, 2]] } },
  { name: "road", geometries: ["mask"], color: "#00ff00", attributes: [] },
] as unknown as readonly LabelClass[];

function mask(): StoredGeometry {
  const width = 8;
  const height = 8;
  const data = new Uint8Array(width * height);
  for (let y = 2; y < 6; y += 1) for (let x = 2; x < 6; x += 1) data[y * width + x] = 1;
  return encodeMask({ width, height, mask: data });
}

const GEOMETRIES: readonly [string, StoredGeometry][] = [
  ["bbox", { type: "bbox", x: 1, y: 1, width: 4, height: 4 }],
  ["obb", { type: "obb", cx: 10, cy: 10, width: 4, height: 2, angle: 0.3 }],
  ["polygon", { type: "polygon", points: [[0, 0], [5, 0], [5, 5]] }],
  ["mask", mask()],
  ["polyline", { type: "polyline", points: [[0, 0], [10, 10], [20, 10]], visibility: undefined }],
  ["keypoints", { type: "keypoints", points: [[1, 1], [2, 2], [3, 3]], visibility: [2, 1, 0] }],
  ["tag", { type: "classification_tag" }],
];

function review(candidates: readonly ReviewCandidate[]) {
  const asked = askingReview(IDLE_REVIEW, "k");
  return answeredReview(asked, asked.serial, "k", {
    provenance: { modelRef: "m@r", modelId: "m", modelRevision: "r", runtime: null, task: null, prompt: "text_detect", stages: [] },
    candidates,
  });
}

const CANDIDATES: readonly ReviewCandidate[] = GEOMETRIES.map(([id, geometry], index) => ({
  id,
  labelClass: geometry.type === "keypoints" ? "person" : "road",
  label: null,
  confidence: 0.9 - index * 0.1,
  maskConfidence: null,
  task: null,
  geometry,
  alreadyLabeled: false,
}));

describe("paintProposals", () => {
  it("outlines every drawable kind and leaves a tag to the panel", () => {
    const painted = paintProposals(review(CANDIDATES), CLASSES);
    expect(painted.map((one) => [one.id, one.outline.kind])).toEqual([
      ["bbox", "area"],
      ["obb", "area"],
      ["polygon", "area"],
      ["mask", "area"],
      ["polyline", "path"],
      ["keypoints", "joints"],
    ]);
  });

  it("draws a mask by a closed boundary around its pixels", () => {
    const [painted] = paintProposals(review([CANDIDATES[3]!]), CLASSES);
    const points = painted!.outline.kind === "area" ? painted!.outline.points : [];
    expect(points.length).toBeGreaterThanOrEqual(4);
    for (const [x, y] of points) {
      expect(x).toBeGreaterThanOrEqual(2);
      expect(x).toBeLessThanOrEqual(6);
      expect(y).toBeGreaterThanOrEqual(2);
      expect(y).toBeLessThanOrEqual(6);
    }
  });

  it("joins labelled joints by the class skeleton and skips unlabelled ones", () => {
    const [painted] = paintProposals(review([CANDIDATES[5]!]), CLASSES);
    expect(painted!.outline.kind).toBe("joints");
    if (painted!.outline.kind !== "joints") return;
    expect(painted!.outline.points.map((mark) => mark.index)).toEqual([0, 1]);
    expect(painted!.outline.edges).toHaveLength(1);
    expect(painted!.outline.edges[0]!.occluded).toBe(true);
  });

  it("marks the selected and focused candidates and leaves filtered ones out", () => {
    let state = proposalToggled(review(CANDIDATES), "obb");
    state = withReviewFilters(state, { minimumConfidence: 0.7 });
    const painted = paintProposals(state, CLASSES);
    expect(painted.map((one) => one.id)).toEqual(["bbox", "obb", "polygon"]);
    expect(painted.find((one) => one.id === "obb")).toMatchObject({ selected: true, focused: true });
    expect(painted.find((one) => one.id === "bbox")).toMatchObject({ selected: false, focused: false, label: "road 90%" });
  });
});

describe("paintPreviews", () => {
  const previews = GEOMETRIES.map(([id, geometry]) => ({ id, labelClass: "road", geometry, confidence: 0.9, focused: id === "mask" }));

  it("draws a box and a mask as unselected candidates, the pointed-at one in focus, and nothing else", () => {
    const painted = paintPreviews(previews, CLASSES);
    expect(painted.map((one) => [one.id, one.outline.kind, one.selected, one.focused])).toEqual([
      ["bbox", "area", false, false],
      ["mask", "area", false, true],
    ]);
    expect(painted[1]!.outline.points.length).toBeGreaterThan(2);
    expect(painted[0]!.color).toBe("#00ff00");
  });
});

/**
 * How legible the read-only keypoints are: full-opacity class-colour strokes and
 * white-ringed dots, with nothing dark under them, sized in screen pixels at
 * every zoom.
 */

import { keypointLabels, type LabelClass } from "@visionset/annotator";
import { KEYPOINT_PX, KeypointLayer, STROKE_PX } from "@visionset/annotator/react";
import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

const PERSON: LabelClass = {
  name: "person",
  geometries: ["keypoints"],
  color: "#2f7fd1",
  attributes: [],
  keypoints: { names: ["head", "hip", "knee"], skeleton: [[0, 1], [1, 2]] },
};

const LABELS = keypointLabels(
  [
    {
      id: "pose",
      label_class: "person",
      geometry: { type: "keypoints", points: [[10, 10], [10, 40], [20, 70]], visibility: [2, 1, 2] },
    },
  ],
  [PERSON],
);

function layer(zoom: number): SVGGElement {
  const { container } = render(
    <svg>
      <KeypointLayer labels={LABELS} classes={[PERSON]} zoom={zoom} />
    </svg>,
  );
  const group = container.querySelector<SVGGElement>("[data-keypoints-id='pose']");
  if (group === null) throw new Error("the keypoints were not drawn");
  return group;
}

const width = (element: Element): number => Number(element.getAttribute("stroke-width"));

describe.each([1, 3.05])("at zoom %s", (zoom) => {
  it("strokes the skeleton at full opacity, no thinner than a shape's outline", () => {
    const edges = [...layer(zoom).querySelectorAll("line[data-keypoint-edge]")];
    expect(edges).toHaveLength(2);
    for (const edge of edges) {
      expect(edge.getAttribute("stroke")).toBe("#2f7fd1");
      expect(edge.getAttribute("stroke-opacity")).toBeNull();
      expect(width(edge) * zoom).toBeCloseTo(STROKE_PX);
    }
  });

  it("draws nothing dark under them: no halo, and a visible dot is ringed in white", () => {
    const group = layer(zoom);
    expect(group.querySelector("[data-keypoint-halo]")).toBeNull();
    for (const element of group.querySelectorAll("line, circle")) {
      expect(element.getAttribute("stroke")).not.toBe("#000000");
    }
    const visible = [...group.querySelectorAll("circle[data-keypoint]")].filter(
      (dot) => dot.getAttribute("data-occluded") !== "true",
    );
    expect(visible).toHaveLength(2);
    for (const dot of visible) {
      expect(dot.getAttribute("fill")).toBe("#2f7fd1");
      expect(dot.getAttribute("stroke")).toBe("#ffffff");
    }
  });

  it("sizes every dot in screen pixels, and rings an occluded one in even class-colour dashes", () => {
    const dots = [...layer(zoom).querySelectorAll("circle[data-keypoint]")];
    for (const dot of dots) expect(Number(dot.getAttribute("r")) * zoom).toBeCloseTo(KEYPOINT_PX);
    const occluded = dots.filter((dot) => dot.getAttribute("data-occluded") === "true");
    expect(occluded).toHaveLength(1);
    expect(occluded[0].getAttribute("stroke")).toBe("#2f7fd1");
    expect(width(occluded[0]) * zoom).toBeCloseTo(2);
    const dash = Number(occluded[0].getAttribute("stroke-dasharray"));
    expect(dash * 12).toBeCloseTo(2 * Math.PI * Number(occluded[0].getAttribute("r")));
    expect(occluded[0].getAttribute("fill")).toBe("none");
  });
});

/**
 * The scan's tag layer: positions written per camera frame, React told only when
 * a tag's decision changes. jsdom lays nothing out, which is all this needs: the
 * layer computes every position itself.
 */

import { ScanTags, type ScanTagLabel, type ScanTagsHandle } from "@visionset/annotator/react";
import type { OrbitCamera } from "@visionset/annotator";
import { act, render, screen } from "@testing-library/react";
import { createRef, type RefObject } from "react";
import { describe, expect, it } from "vitest";

const CAMERA: OrbitCamera = { yaw: Math.PI, pitch: 1.2, distance: 30, target: [0, 0, 0] };
const VIEWPORT = { width: 800, height: 600 };

const LABELS: readonly ScanTagLabel[] = [
  { id: "a", labelClass: "car", color: "#f97316", number: 1, geometry: { type: "cuboid_3d", center: [0, 0, 0], size: [4, 2, 1.5], yaw: 0 } },
  { id: "b", labelClass: "truck", color: "#eab308", number: 2, geometry: { type: "cuboid_3d", center: [8, -4, 0], size: [7, 2.3, 3], yaw: 0 } },
];

function mount(labels = LABELS): { handle: RefObject<ScanTagsHandle | null>; layer: () => HTMLElement } {
  const handle = createRef<ScanTagsHandle>();
  render(<ScanTags labels={labels} frame="lidar_flu" selection={new Set()} handle={handle} />);
  return { handle, layer: () => screen.getByTestId("scan-tag-layer") };
}

describe("the scan's tags", () => {
  it("tag each label with the picture's chip — its class's dot, its name, the panel's number — on a leader, inert", () => {
    const { handle, layer } = mount();
    act(() => handle.current?.update({ camera: CAMERA, viewport: VIEWPORT }));
    const tags = screen.getAllByTestId("scan-tag");
    expect(tags.map((one) => one.textContent)).toEqual(["car1", "truck2"]);
    expect(tags[0]?.style.background).toContain("--popover");
    expect(tags[0]?.querySelector<HTMLElement>("[data-tag-dot]")?.style.background).toBe("rgb(249, 115, 22)");
    expect(tags[0]?.style.transform).toMatch(/^translate\(-?\d+px, -?\d+px\)$/);
    // Every leader is drawn before every chip, so a climbing leader runs behind a chip.
    const leaders = screen.getAllByTestId("scan-tag-leader");
    expect(leaders).toHaveLength(2);
    expect(leaders[1]?.compareDocumentPosition(tags[0]!)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(layer().getAttribute("aria-hidden")).toBe("true");
    expect(layer().style.pointerEvents).toBe("none");
  });

  it("follow an orbit by writing positions, committing nothing while no tag's decision changes", () => {
    const { handle, layer } = mount();
    act(() => handle.current?.update({ camera: CAMERA, viewport: VIEWPORT }));
    const commits = Number(layer().dataset["commits"]);
    const first = screen.getAllByTestId("scan-tag")[0]?.style.transform;
    for (let step = 1; step <= 20; step += 1) {
      act(() => handle.current?.update({ camera: { ...CAMERA, yaw: Math.PI + step * 0.01 }, viewport: VIEWPORT }));
    }
    expect(screen.getAllByTestId("scan-tag")[0]?.style.transform).not.toBe(first);
    expect(Number(layer().dataset["updates"])).toBeGreaterThanOrEqual(21);
    expect(Number(layer().dataset["commits"])).toBe(commits);
  });

  it("drop the tag of a label that leaves the view", () => {
    const { handle } = mount();
    act(() => handle.current?.update({ camera: CAMERA, viewport: VIEWPORT }));
    expect(screen.getAllByTestId("scan-tag")).toHaveLength(2);
    act(() => handle.current?.update({ camera: { ...CAMERA, target: [0, 200, 0] }, viewport: VIEWPORT }));
    expect(screen.queryAllByTestId("scan-tag")).toHaveLength(0);
  });
});

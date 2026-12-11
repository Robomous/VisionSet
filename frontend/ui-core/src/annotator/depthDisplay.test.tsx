import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState, type JSX } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { DepthLegend, DepthMenu, useDepthDisplay, type DepthDisplay } from "./DepthDisplay";
import { DEFAULT_DEPTH_VIEW, DEPTH_MAPPING_LABEL } from "./depthView";

const PROJECT = "p1";
const ASSET = "a1";

function buffer(width: number, height: number, values: readonly number[]): ArrayBuffer {
  const out = new ArrayBuffer(16 + values.length * 4);
  const view = new DataView(out);
  for (let at = 0; at < 8; at += 1) view.setUint8(at, "VSDEPTH1".charCodeAt(at));
  view.setUint32(8, width, true);
  view.setUint32(12, height, true);
  values.forEach((value, at) => view.setFloat32(16 + at * 4, value, true));
  return out;
}

const DESCRIPTOR = {
  asset_id: ASSET,
  content_hash: "h",
  created_at: "2026-12-10T00:00:00.000000Z",
  width: 3,
  height: 2,
  valid_pixel_count: 5,
  min_depth_m: 1.5,
  max_depth_m: 12.25,
  source: "stereo rig",
  origin: "measured",
};

interface World {
  descriptor: { status: number; body: unknown };
  data: { status: number; body: ArrayBuffer | unknown };
  requests: string[];
}

let world: World;

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

beforeEach(() => {
  stubResizeObserver();
  world = {
    descriptor: { status: 200, body: DESCRIPTOR },
    data: { status: 200, body: buffer(3, 2, [1.5, 4, Number.NaN, 6, 9, 12.25]) },
    requests: [],
  };
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    world.requests.push(path);
    if (path.endsWith("/depth/data")) {
      return world.data.body instanceof ArrayBuffer
        ? new Response(world.data.body, { status: world.data.status, headers: { "content-type": "application/octet-stream" } })
        : json(world.data.status, world.data.body);
    }
    return json(world.descriptor.status, world.descriptor.body);
  });
});

afterEach(() => vi.unstubAllGlobals());

let display: DepthDisplay | null = null;

function Host({
  width = 3,
  height = 2,
  hasDepth = true,
}: {
  readonly width?: number;
  readonly height?: number;
  readonly hasDepth?: boolean;
}): JSX.Element {
  const [view, setView] = useState(DEFAULT_DEPTH_VIEW);
  const depth = useDepthDisplay(PROJECT, { id: ASSET, width, height, has_depth: hasDepth }, true, view, setView);
  display = depth;
  return (
    <div>
      <DepthMenu display={depth} />
      <DepthLegend display={depth} />
      <span data-testid="layer" data-opacity={depth.layer?.opacity ?? "none"} />
    </div>
  );
}

async function showLayer(): Promise<void> {
  const user = userEvent.setup();
  await user.click(await screen.findByTestId("depth-menu"));
  await user.click(await screen.findByRole("switch", { name: "Show the depth map" }));
}

function hover(point: readonly [number, number] | null): void {
  act(() => display?.onHoverChange(point));
}

describe("the depth layer on the stage", () => {
  it("asks nothing and offers nothing for an image whose listing says it has no depth map", async () => {
    renderWithData(<Host hasDepth={false} />);
    await waitFor(() => expect(display).not.toBeNull());
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 20));
    });
    expect(world.requests).toEqual([]);
    expect(display?.depth).toBeNull();
    expect(screen.queryByTestId("depth-menu")).toBeNull();
    expect(screen.queryByTestId("depth-legend")).toBeNull();
  });

  it("offers nothing when a flagged map turns out to be gone", async () => {
    world.descriptor = { status: 404, body: { code: "DEPTH_NOT_FOUND", message: "none" } };
    renderWithData(<Host />);
    await waitFor(() => expect(world.requests.some((path) => path.endsWith("/depth"))).toBe(true));
    await waitFor(() => expect(display?.descriptor.isSuccess).toBe(true));
    expect(screen.queryByTestId("depth-menu")).toBeNull();
    expect(screen.queryByTestId("depth-legend")).toBeNull();
  });

  it("is hidden until switched on, and reads the samples only then", async () => {
    renderWithData(<Host />);
    expect(await screen.findByTestId("depth-menu")).toBeTruthy();
    expect(screen.queryByTestId("depth-legend")).toBeNull();
    expect(screen.getByTestId("layer").dataset["opacity"]).toBe("none");
    expect(world.requests.some((path) => path.endsWith("/depth/data"))).toBe(false);

    await showLayer();
    await waitFor(() => expect(screen.getByTestId("layer").dataset["opacity"]).toBe("0.7"));
    expect(world.requests.filter((path) => path.endsWith("/depth/data"))).toHaveLength(1);
  });

  it("names the toggle and the opacity slider, and the slider moves only the opacity", async () => {
    renderWithData(<Host />);
    await showLayer();
    const slider = await screen.findByRole("slider", { name: "Depth map opacity: 70%" });
    slider.focus();
    await userEvent.setup().keyboard("{ArrowRight}");
    await waitFor(() => expect(screen.getByTestId("layer").dataset["opacity"]).toBe("0.75"));
    expect(screen.getByRole("slider", { name: "Depth map opacity: 75%" })).toBeTruthy();
    expect(world.requests.filter((path) => path.endsWith("/depth/data"))).toHaveLength(1);
  });

  it("labels the legend with the descriptor's range in metres and the mapping", async () => {
    renderWithData(<Host />);
    await showLayer();
    const legend = await screen.findByTestId("depth-legend");
    expect(within(legend).getByTestId("depth-range").textContent).toBe("1.50 m12.3 m");
    expect(within(legend).getByTestId("depth-mapping").textContent).toBe(DEPTH_MAPPING_LABEL);
    expect(within(legend).getByText("No measurement")).toBeTruthy();
    expect(within(legend).getByTestId("depth-source").textContent).toBe("stereo rig");
    expect(within(legend).getByRole("img", { name: "About the depth map" })).toBeTruthy();
    expect(within(legend).queryByTestId("depth-estimated")).toBeNull();
  });

  it("says in the legend that a model's map is an estimate", async () => {
    world.descriptor = { status: 200, body: { ...DESCRIPTOR, origin: "estimated" } };
    renderWithData(<Host />);
    await showLayer();
    const legend = await screen.findByTestId("depth-legend");
    expect(within(legend).getByTestId("depth-estimated").textContent).toBe("Estimated by a model, not measured.");
  });

  it("reads the sample of the asset pixel under the pointer, or says there is none", async () => {
    renderWithData(<Host />);
    await showLayer();
    const readout = await screen.findByTestId("depth-readout");
    expect(readout.textContent).toBe("Point at the picture to read its depth");
    hover([1.9, 0.1]);
    expect(readout.textContent).toBe("x 1, y 0 · 4.00 m");
    hover([2.5, 0.5]);
    expect(readout.textContent).toBe("x 2, y 0 · no measurement");
    hover([0.2, 1.8]);
    expect(readout.textContent).toBe("x 0, y 1 · 6.00 m");
    hover([3, 0]);
    expect(readout.textContent).toBe("Point at the picture to read its depth");
    hover(null);
    expect(readout.textContent).toBe("Point at the picture to read its depth");
  });

  it("says so when no pixel is valid, and never prints NaN", async () => {
    world.descriptor = { status: 200, body: { ...DESCRIPTOR, valid_pixel_count: 0, min_depth_m: null, max_depth_m: null } };
    world.data = { status: 200, body: buffer(3, 2, new Array<number>(6).fill(Number.NaN)) };
    renderWithData(<Host />);
    await showLayer();
    const legend = await screen.findByTestId("depth-legend");
    expect(within(legend).getByTestId("depth-empty").textContent).toBe("No pixel in this map carries a measurement.");
    expect(within(legend).queryByTestId("depth-range")).toBeNull();
    hover([1, 1]);
    await screen.findByTestId("depth-readout");
    expect(legend.textContent).not.toMatch(/NaN|Infinity/);
    expect(screen.getByTestId("depth-readout").textContent).toBe("x 1, y 1 · no measurement");
    expect(display?.layer?.range).toBeNull();
  });

  it("says a refused descriptor read in the menu", async () => {
    world.descriptor = { status: 500, body: { code: "WORKSPACE_CORRUPT", message: "broken" } };
    renderWithData(<Host />);
    const user = userEvent.setup();
    await user.click(await screen.findByTestId("depth-menu"));
    expect((await screen.findByTestId("depth-descriptor-error")).textContent).not.toBe("");
    expect(screen.queryByRole("switch")).toBeNull();
  });

  it("says a refused samples read in the legend and draws nothing", async () => {
    world.data = { status: 500, body: { code: "WORKSPACE_CORRUPT", message: "broken" } };
    renderWithData(<Host />);
    await showLayer();
    expect(await screen.findByTestId("depth-samples-error")).toBeTruthy();
    expect(display?.layer).toBeNull();
  });

  it("refuses to draw samples on another grid than the image's", async () => {
    renderWithData(<Host width={4} />);
    await showLayer();
    expect(await screen.findByTestId("depth-mismatch")).toBeTruthy();
    expect(display?.layer).toBeNull();
    expect(screen.queryByTestId("depth-readout")).toBeNull();
  });

  it("says it is loading until the samples answer", async () => {
    let release: (() => void) | null = null;
    const answered = new Promise<void>((resolve) => {
      release = resolve;
    });
    const stub = globalThis.fetch;
    vi.stubGlobal("fetch", async (request: Request) => {
      if (new URL(request.url).pathname.endsWith("/depth/data")) await answered;
      return stub(request);
    });
    renderWithData(<Host />);
    await showLayer();
    expect(await screen.findByTestId("depth-loading")).toBeTruthy();
    act(() => release?.());
    expect(await screen.findByTestId("depth-readout")).toBeTruthy();
  });
});

/**
 * The scan stage's display and its optional regions: the display menu off the
 * pill, the box close-ups, the camera band, and the selected box's bar. jsdom has
 * no WebGL2, so the view is a stand-in carrying the `data-scan-view` host and the
 * camera it reports; the store, the workspace and the stage are real.
 */

import { selectOnly, type AnnotationSchema, type OrbitCamera, type ScanAnnotation } from "@visionset/annotator";
import type { PointCloudView, ScanView } from "@visionset/annotator/react";
import { act, screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { useEffect, useImperativeHandle, type JSX, type RefObject } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { TooltipProvider } from "@robomous/ui-core";
import { readPref } from "../data/prefs";
import { renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { PointCloudStage, type PointCloudStageProps } from "./PointCloudStage";
import { CLOSE_UPS_PREF, CAMERAS_PREF } from "./scanDisplay";
import { useScanWorkspace, type ScanWorkspace } from "./scanWorkspace";

const LOOKING_DOWN: OrbitCamera = { yaw: Math.PI, pitch: 1.2, distance: 30, target: [0, 0, 0] };
const VIEW: ScanView = { camera: LOOKING_DOWN, viewport: { width: 800, height: 600 }, kind: "perspective" };
const cameras: OrbitCamera[] = [];

vi.mock("@visionset/annotator/react", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@visionset/annotator/react")>();
  return {
    ...actual,
    PointCloudCanvas: function StandIn(props: {
      pinned?: boolean;
      testIds?: { view: string };
      onCameraChange?: (view: ScanView) => void;
      viewRef?: RefObject<PointCloudView | null>;
    }): JSX.Element {
      const { onCameraChange } = props;
      useImperativeHandle(
        props.viewRef,
        () => ({ focus: () => {}, setCamera: (camera: OrbitCamera) => void cameras.push(camera), camera: () => LOOKING_DOWN, zoomBy: () => {} }),
        [],
      );
      useEffect(() => onCameraChange?.(VIEW), [onCameraChange]);
      return <div data-scan-view={props.pinned === true ? "top-down" : "perspective"} data-testid={props.testIds?.view ?? "point-cloud-canvas"} />;
    },
  };
});

const PROJECT = "11111111-1111-4111-8111-111111111111";
const SOURCE = "44444444-4444-4444-8444-444444444444";

const SCHEMA = {
  project_id: PROJECT,
  version: 3,
  classes: [
    { name: "vehicle", geometries: ["cuboid_3d"], color: "#38bdf8", attributes: [] },
    { name: "truck", geometries: ["cuboid_3d"], color: "#eab308", attributes: [] },
  ],
  description: null,
  created_at: null,
  provenance: null,
};

const ASSET: PointCloudStageProps["asset"] = { id: "scan-1", source_id: SOURCE, thumbnail_hash: null, point_cloud: null };

const CAR = {
  id: "car",
  asset_id: "scan-1",
  label_class: "vehicle",
  schema_version: 3,
  geometry: { type: "cuboid_3d", center: [0, 0, 1], size: [4.6, 1.9, 1.5], yaw: 0 },
  attributes: {},
  provenance: "human",
  model_ref: null,
  confidence: null,
  job_id: null,
  inference: null,
} as const;

function pointBuffer(count: number): ArrayBuffer {
  const out = new ArrayBuffer(16 + count * 12);
  const view = new DataView(out);
  for (let i = 0; i < 4; i += 1) view.setUint8(i, "VSPC".charCodeAt(i));
  view.setUint32(4, 1, true);
  view.setUint32(8, count, true);
  return out;
}

beforeEach(() => {
  cameras.length = 0;
  localStorage.clear();
  stubResizeObserver();
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    if (path.endsWith("/points")) return new Response(pointBuffer(3), { status: 200 });
    if (path.endsWith(`/sources/${SOURCE}`)) {
      return Response.json({ id: SOURCE, project_id: PROJECT, kind: "point_cloud_directory", name: "sweeps", registered_at: "2026-11-01T00:00:00Z", frame: "lidar_flu", video: null });
    }
    return Response.json({ code: "NO_STUB", message: path }, { status: 500 });
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

async function mount(loaded: readonly unknown[] = [CAR]): Promise<() => ScanWorkspace> {
  let latest: ScanWorkspace | null = null;
  function Page(): JSX.Element {
    latest = useScanWorkspace({ asset: { id: ASSET.id, modality: "point_cloud", source_id: SOURCE }, schema: SCHEMA, loaded: loaded as never[], readOnly: false });
    return <PointCloudStage projectId={PROJECT} asset={ASSET} loaded={loaded as never[]} schema={SCHEMA as AnnotationSchema} scan={latest} />;
  }
  renderWithData(
    <TooltipProvider>
      <Page />
    </TooltipProvider>,
  );
  await screen.findByTestId("point-cloud-canvas");
  await waitFor(() => expect(latest?.editBlocked).toBeNull());
  return () => {
    if (latest === null) throw new Error("no workspace");
    return latest;
  };
}

async function openMenu(): Promise<HTMLElement> {
  await userEvent.click(screen.getByTestId("scan-display"));
  return screen.findByTestId("scan-display-menu");
}

describe("the display menu off the pill", () => {
  it("holds the view, the colour, the points, a reset and the two regions; a colour the scan does not record is disabled with why", async () => {
    await mount();
    const menu = await openMenu();
    for (const id of ["scan-view-preset", "color-by", "scan-point-size", "scan-close-ups-toggle", "scan-cameras-toggle", "reset-scan-view"]) {
      expect(within(menu).getByTestId(id)).toBeDefined();
    }
    expect(within(menu).getByTestId("color-by").textContent).toContain("Height");
    await userEvent.click(within(menu).getByTestId("color-by"));
    const rgb = await screen.findByTestId("color-by-rgb");
    expect(rgb.getAttribute("aria-disabled")).toBe("true");
    expect(rgb.textContent).toContain("This scan records no colour");
    expect(screen.getByTestId("color-by-intensity").textContent).toContain("This scan records no intensity");
  });

  it("moves the camera to a preset, onto the selected box", async () => {
    const scan = await mount();
    act(() => scan().store.select(selectOnly("car")));
    const menu = await openMenu();
    await userEvent.click(within(menu).getByTestId("scan-view-preset-top"));
    const last = cameras.at(-1);
    expect(last?.projection).toBe("orthographic");
    expect(last?.target).toEqual([0, 0, 1]);
    expect(within(menu).getByTestId("scan-view-preset-top").getAttribute("aria-checked")).toBe("true");
  });
});

describe("the box close-ups", () => {
  it("say what they need while no box is selected, and are remembered", async () => {
    await mount();
    const menu = await openMenu();
    await userEvent.click(within(menu).getByTestId("scan-close-ups-toggle"));
    expect((await screen.findByTestId("scan-close-ups-empty")).textContent).toContain("Select a box to see it up close");
    expect(readPref(CLOSE_UPS_PREF)).toBe("on");
  });

  it("show the selected box from above, behind and its left, with its extents typed as one undo step each", async () => {
    const scan = await mount();
    const menu = await openMenu();
    await userEvent.click(within(menu).getByTestId("scan-close-ups-toggle"));
    act(() => scan().store.select(selectOnly("car")));
    for (const id of ["scan-top-down", "scan-close-up-back", "scan-close-up-side"]) expect(await screen.findByTestId(id)).toBeDefined();
    const height = screen.getByTestId("scan-fit-height");
    expect((height as HTMLInputElement).value).toBe("1.50");
    await userEvent.clear(height);
    await userEvent.type(height, "1.80{Enter}");
    const box = scan().snapshot.document.annotations.get("car") as Extract<ScanAnnotation, { geometry: { type: "cuboid_3d" } }>;
    expect(box.geometry.size[2]).toBeCloseTo(1.8);
    // The height grows from the ground: the bottom stays where it stood.
    expect(box.geometry.center[2] - box.geometry.size[2] / 2).toBeCloseTo(0.25);
    expect(scan().snapshot.undoLabel).toBe("set the height");
    act(() => scan().undo());
    expect((scan().snapshot.document.annotations.get("car")?.geometry as unknown as { size: number[] }).size[2]).toBeCloseTo(1.5);

    const length = screen.getByTestId("scan-fit-length");
    await userEvent.clear(length);
    await userEvent.type(length, "9{Escape}");
    expect((length as HTMLInputElement).value).toBe("4.60");
    expect(scan().snapshot.canRedo).toBe(true);
  });
});

describe("the camera band", () => {
  it("says no cameras are linked to this scan, and is remembered", async () => {
    await mount();
    const menu = await openMenu();
    await userEvent.click(within(menu).getByTestId("scan-cameras-toggle"));
    expect((await screen.findByTestId("scan-cameras-empty")).textContent).toBe("No cameras linked to this scan");
    expect(readPref(CAMERAS_PREF)).toBe("on");
  });
});

describe("the selected box's bar", () => {
  it("offers its class, framing it and deleting it, each through the store", async () => {
    const scan = await mount();
    act(() => scan().store.select(selectOnly("car")));
    const bar = await screen.findByTestId("scan-object-bar");
    await userEvent.click(within(bar).getByTestId("scan-frame-selection"));
    expect(cameras.at(-1)?.target).toEqual([0, 0, 1]);

    await userEvent.click(within(bar).getByTestId("scan-reclass"));
    await userEvent.click(await screen.findByTestId("scan-reclass-truck"));
    expect(scan().snapshot.document.annotations.get("car")?.label_class).toBe("truck");

    await userEvent.click(within(screen.getByTestId("scan-object-bar")).getByTestId("scan-delete"));
    expect(scan().snapshot.document.annotations.has("car")).toBe(false);
    act(() => scan().undo());
    expect(scan().snapshot.document.annotations.get("car")?.label_class).toBe("truck");
  });
});


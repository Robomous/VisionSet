/**
 * A scan label's chip selects its label — the picture's rule, on a scan — while
 * nothing drawn ever becomes a press's target.
 *
 * The stage hit-tests the chips from the rectangles the tag layer's last
 * placement wrote (`ScanTagsHandle.chipAt`), before the view hears the press, so
 * the view's canvas stays the target and keeps the keyboard. The view runs on a
 * fake WebGL2 context and a measured 800 × 600 canvas, which is all the
 * placement needs: a chip's position is read off its own written transform.
 */

import { scanHandleLayout, type ScanDocument } from "@visionset/annotator";
import type { PointCloudView } from "@visionset/annotator/react";
import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { createRef, type JSX, type RefObject } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { TooltipProvider } from "@robomous/ui-core";
import { renderWithData } from "../testing/dataHarness";
import { installFakeGl, type FakeGl } from "../testing/fakeGl";
import type { WireAnnotation } from "./jobQueries";
import { PointCloudStage, type PointCloudStageProps } from "./PointCloudStage";
import { useScanWorkspace, type ScanWorkspace, type ScanWorkspaceAsset } from "./scanWorkspace";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const SOURCE = "44444444-4444-4444-8444-444444444444";

const SCHEMA = {
  project_id: PROJECT,
  version: 3,
  classes: [{ name: "vehicle", geometries: ["cuboid_3d"], color: "#38bdf8", attributes: [] }],
};

const SCAN: ScanWorkspaceAsset = { id: "scan-1", modality: "point_cloud", source_id: SOURCE };

const STAGE_ASSET: PointCloudStageProps["asset"] = {
  id: "scan-1",
  source_id: SOURCE,
  thumbnail_hash: null,
  point_cloud: { format: "pcd", point_count: 5, fields: ["x", "y", "z"], bounds: { minimum: [-10, -10, -2], maximum: [10, 10, 2] } },
};

function cuboid(id: string, center: [number, number, number]): WireAnnotation {
  return {
    id,
    asset_id: "scan-1",
    label_class: "vehicle",
    schema_version: 3,
    geometry: { type: "cuboid_3d", center, size: [4, 2, 1.6], yaw: 0.3 },
    attributes: {},
    provenance: "import",
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
  } as WireAnnotation;
}

const LOADED: readonly WireAnnotation[] = [cuboid("car", [0, 0, 0]), cuboid("truck", [3, -3, 0])];

/** Five points, enough for the view to start. */
function points(): ArrayBuffer {
  const count = 5;
  const out = new ArrayBuffer(16 + count * 12);
  const view = new DataView(out);
  for (let i = 0; i < 4; i += 1) view.setUint8(i, "VSPC".charCodeAt(i));
  view.setUint32(4, 1, true);
  view.setUint32(8, count, true);
  view.setUint32(12, 0, true);
  for (let i = 0; i < count; i += 1) view.setFloat32(16 + i * 12, i - 2, true);
  return out;
}

let gl: FakeGl;

beforeEach(() => {
  gl = installFakeGl();
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(800);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(600);
  for (const name of ["setPointerCapture", "releasePointerCapture"] as const) {
    if (!(name in HTMLElement.prototype)) Object.defineProperty(HTMLElement.prototype, name, { value: () => undefined, configurable: true });
  }
  if (!("hasPointerCapture" in HTMLElement.prototype)) {
    Object.defineProperty(HTMLElement.prototype, "hasPointerCapture", { value: () => false, configurable: true });
  }
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    if (path.endsWith("/points")) return new Response(points(), { status: 200, headers: { "content-type": "application/octet-stream" } });
    if (path.endsWith(`/sources/${SOURCE}`)) {
      return Response.json({ id: SOURCE, project_id: PROJECT, kind: "point_cloud_directory", name: "sweeps", registered_at: "2026-11-01T00:00:00Z", frame: "lidar_flu", video: null });
    }
    return Response.json({ code: "NO_STUB", message: path }, { status: 500 });
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

interface Mounted {
  readonly scan: () => ScanWorkspace;
  readonly view: RefObject<PointCloudView | null>;
}

async function mount(readOnly = false): Promise<Mounted> {
  let latest: ScanWorkspace | null = null;
  const view = createRef<PointCloudView>();
  function Scene(): JSX.Element {
    const scan = useScanWorkspace({ asset: SCAN, schema: SCHEMA, loaded: LOADED, readOnly });
    latest = scan;
    return <PointCloudStage projectId={PROJECT} asset={STAGE_ASSET} loaded={LOADED} schema={SCHEMA as never} scan={scan} viewRef={view} />;
  }
  renderWithData(
    <TooltipProvider>
      <Scene />
    </TooltipProvider>,
  );
  await screen.findByTestId("point-cloud-gl");
  await waitFor(() => expect(latest?.frameKnown).toBe(true));
  act(() => gl.flushFrames());
  await waitFor(() => expect(screen.getAllByTestId("scan-tag")).toHaveLength(2));
  return { scan: () => latest!, view };
}

/** A point inside a label's chip, from the transform the placement wrote. */
function chipPoint(id: string): { readonly clientX: number; readonly clientY: number } {
  const chip = screen.getAllByTestId("scan-tag").find((one) => one.getAttribute("data-tag-for") === id)!;
  const [, x, y] = /translate\((-?\d+)px, (-?\d+)px\)/.exec(chip.style.transform)!.map(Number);
  return { clientX: x! + 12, clientY: y! + 10 };
}

const canvas = (): HTMLElement => screen.getByTestId("point-cloud-gl");

function press(at: { readonly clientX: number; readonly clientY: number }, extra: Record<string, unknown> = {}): boolean {
  return fireEvent.pointerDown(canvas(), { button: 0, pointerId: 1, ...at, ...extra });
}

function dragTo(at: { readonly clientX: number; readonly clientY: number }): void {
  fireEvent.pointerMove(canvas(), { pointerId: 1, clientX: at.clientX + 80, clientY: at.clientY + 60 });
  fireEvent.pointerUp(canvas(), { button: 0, pointerId: 1, clientX: at.clientX + 80, clientY: at.clientY + 60 });
}

describe("a scan label's chip", () => {
  it("selects its label in Orbit, and the press orbits nothing", async () => {
    const { scan, view } = await mount();
    expect(scan().toolKind).toBe("orbit");
    const before = view.current?.camera();
    const at = chipPoint("car");
    const proceeded = press(at);
    dragTo(at);

    expect([...scan().store.selection]).toEqual(["car"]);
    expect(proceeded).toBe(false);
    expect(view.current?.camera()).toEqual(before);
    // The view keeps the keyboard; no chip can take it.
    expect(document.activeElement).toBe(canvas());
    const layer = screen.getByTestId("scan-tag-layer");
    expect(layer.style.pointerEvents).toBe("none");
    expect(layer.querySelectorAll("button, a, [tabindex]")).toHaveLength(0);
  });

  it("selects with a drawing tool armed and draws nothing, and moves nothing with Select", async () => {
    const { scan } = await mount();
    act(() => scan().setToolKind("cuboid"));
    const at = chipPoint("truck");
    press(at);
    dragTo(at);
    expect([...scan().store.selection]).toEqual(["truck"]);
    expect(scan().store.document.annotations.size).toBe(2);
    expect(scan().editor.state.type).toBe("idle");

    act(() => scan().setToolKind("select"));
    const geometry = scan().store.document.annotations.get("car")?.geometry;
    const car = chipPoint("car");
    press(car);
    dragTo(car);
    expect([...scan().store.selection]).toEqual(["car"]);
    expect(scan().store.document.annotations.get("car")?.geometry).toEqual(geometry);
  });

  it("honours the modifiers: shift adds, the toggle chord removes", async () => {
    const { scan } = await mount();
    press(chipPoint("car"));
    press(chipPoint("truck"), { shiftKey: true });
    expect(new Set(scan().store.selection)).toEqual(new Set(["car", "truck"]));
    press(chipPoint("car"), { ctrlKey: true, metaKey: true });
    expect([...scan().store.selection]).toEqual(["truck"]);
  });

  it("still selects on a read-only scan", async () => {
    const { scan } = await mount(true);
    press(chipPoint("truck"));
    expect([...scan().store.selection]).toEqual(["truck"]);
  });

  it("is hovered as its label is: drawn whole, the cursor offering a press", async () => {
    await mount();
    fireEvent.pointerMove(canvas(), { pointerId: 1, ...chipPoint("car") });
    const chip = screen.getAllByTestId("scan-tag").find((one) => one.getAttribute("data-tag-for") === "car");
    expect(chip?.getAttribute("data-strong")).toBe("true");
    expect(canvas().style.cursor).toBe("pointer");
    fireEvent.pointerLeave(canvas());
    expect(canvas().style.cursor).toBe("");
  });

  it("keeps off the selected box's grips, and a grip still edits rather than selects", async () => {
    const { scan, view } = await mount();
    act(() => scan().setToolKind("select"));
    press(chipPoint("car"));
    expect([...scan().store.selection]).toEqual(["car"]);
    act(() => gl.flushFrames());
    const layout = scanHandleLayout({
      document: scan().store.document as ScanDocument,
      selection: scan().store.selection,
      frame: "lidar_flu",
      camera: view.current!.camera()!,
      viewport: { width: 800, height: 600 },
    });
    expect(layout?.handles.length ?? 0).toBeGreaterThan(0);
    for (const { point } of layout!.handles) {
      for (const id of ["car", "truck"]) {
        const at = chipPoint(id);
        // The chip's box, at its widest estimate: `vehicle 1` is under 90px.
        const [x, y] = [at.clientX - 12, at.clientY - 10];
        expect(point[0] >= x && point[0] <= x + 90 && point[1] >= y && point[1] <= y + 20).toBe(false);
      }
    }
    // A press on a face handle starts the face push, whatever floats nearby.
    const [handle] = layout!.handles;
    press({ clientX: handle!.point[0], clientY: handle!.point[1] });
    expect(scan().editor.state.type).not.toBe("idle");
    expect([...scan().store.selection]).toEqual(["car"]);
  });
});

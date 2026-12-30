import { act, screen, waitFor } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import type { JSX } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { TooltipProvider } from "@robomous/ui-core";
import { renderWithData } from "../testing/dataHarness";
import { keyboardFocus } from "../testing/keyboardFocus";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { ScanToolOptions } from "./ScanBar";
import { FLAT_VIEW_HINT } from "./scanHints";
import { ScanToolPalette } from "./ToolPalette";
import { NO_POLYLINE_CLASS_REASON, SOURCE_LOADING_REASON, useScanWorkspace, type ScanWorkspace } from "./scanWorkspace";

/** The scan's tools: the rail that arms them, and the bar that says what the armed one does. */

const PROJECT = "11111111-1111-4111-8111-111111111111";
const SOURCE = "44444444-4444-4444-8444-444444444444";
const ASSET = { id: "scan-1", modality: "point_cloud" as const, source_id: SOURCE };

const VEHICLE = { name: "vehicle", geometries: ["cuboid_3d"], color: "#38bdf8", attributes: [] };
const SIGN = { name: "sign", geometries: ["bbox"], color: "#f97316", attributes: [] };
const CURB = { name: "curb", geometries: ["polyline_3d"], color: "#a3e635", attributes: [] };

let holdSource: boolean;

beforeEach(() => {
  holdSource = false;
  stubResizeObserver();
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    if (path.endsWith(`/sources/${SOURCE}`)) {
      if (holdSource) return new Promise<Response>(() => {});
      return Response.json({
        id: SOURCE,
        project_id: PROJECT,
        kind: "point_cloud_directory",
        name: "sweeps",
        registered_at: "2026-11-01T00:00:00Z",
        frame: "lidar_flu",
        video: null,
      });
    }
    return Response.json({ code: "NO_STUB", message: path }, { status: 500 });
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function mount(classes: readonly unknown[], readOnly = false): () => ScanWorkspace {
  let latest: ScanWorkspace | null = null;
  const schema = { project_id: PROJECT, version: 1, classes };
  const loaded: never[] = [];
  function Probe(): JSX.Element | null {
    latest = useScanWorkspace({ asset: ASSET, schema, loaded, readOnly });
    return latest === null ? null : (
      <>
        <ScanToolPalette scan={latest} readOnly={readOnly} onToggleHelp={() => {}} />
        <ScanToolOptions scan={latest} preset="perspective" />
      </>
    );
  }
  renderWithData(
    <TooltipProvider>
      <Probe />
    </TooltipProvider>,
  );
  return () => {
    if (latest === null) throw new Error("no workspace");
    return latest;
  };
}

async function ready(classes: readonly unknown[]): Promise<() => ScanWorkspace> {
  const scan = mount(classes);
  await waitFor(() => expect(scan().editability.editable).toBe(true));
  return scan;
}

describe("the scan rail and its bar", () => {
  it("opens on Orbit, lit on the rail and named in the bar, with how to move about", async () => {
    await ready([VEHICLE, CURB]);
    expect(screen.getByTestId("tool-orbit").getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByTestId("tool-orbit").querySelector("[data-part=lit-edge]")).not.toBeNull();
    expect(screen.getByTestId("active-tool").textContent).toBe("Orbit");
    expect(screen.getByTestId("scan-orbit-hint").textContent).toContain("orbit");
  });

  it("arms Select, Cuboid and 3D polyline from the rail, with the class pick and its hint in the bar", async () => {
    const scan = await ready([VEHICLE, SIGN, CURB]);
    await userEvent.click(screen.getByTestId("tool-select"));
    expect(scan().toolKind).toBe("select");
    expect(scan().editing).toBe(true);

    await userEvent.click(screen.getByTestId("tool-polyline"));
    expect(screen.getByTestId("scan-polyline-class").textContent).toContain("curb");
    expect(screen.queryByTestId("scan-cuboid-class")).toBeNull();
    expect(screen.getByTestId("scan-polyline-hint").textContent).toContain("Enter");

    await userEvent.click(screen.getByTestId("tool-cuboid"));
    expect(screen.getByTestId("scan-cuboid-class").textContent).toContain("vehicle");
    expect(screen.getByTestId("scan-cuboid-hint").textContent).toContain("length");
  });

  it("names a drawing tool's digit among the scan's own classes", async () => {
    await ready([SIGN, VEHICLE, CURB]);
    expect(screen.getByTestId("tool-cuboid").getAttribute("aria-label")).toBe("Cuboid (1)");
    expect(screen.getByTestId("tool-polyline").getAttribute("aria-label")).toBe("3D polyline (2)");
  });

  it("dims the editing tools with the reason while the source is read, and keeps Orbit", async () => {
    holdSource = true;
    const scan = mount([VEHICLE]);
    const select = await screen.findByTestId("tool-select");
    expect(select.hasAttribute("disabled")).toBe(false);
    expect(select.getAttribute("aria-disabled")).toBe("true");
    expect(select.getAttribute("aria-label")).toBe(SOURCE_LOADING_REASON);
    await userEvent.click(select);
    expect(scan().toolKind).toBe("orbit");
    expect(screen.getByTestId("scan-edit-blocked").textContent).toBe(SOURCE_LOADING_REASON);
  });

  it("disables 3D polyline with the reason when no class accepts one, focusable so the reason reads", async () => {
    const scan = await ready([VEHICLE]);
    const tool = screen.getByTestId("tool-polyline");
    expect(tool.getAttribute("aria-disabled")).toBe("true");
    expect(tool.getAttribute("aria-label")).toBe(NO_POLYLINE_CLASS_REASON);
    await userEvent.click(tool);
    expect(scan().toolKind).not.toBe("polyline");
    keyboardFocus(tool);
    expect((await screen.findByRole("tooltip")).textContent).toContain(NO_POLYLINE_CLASS_REASON);
  });

  it("gives a viewer Orbit and the ways of looking, and nothing that edits", async () => {
    mount([VEHICLE], true);
    await screen.findByTestId("tool-orbit");
    expect(screen.queryByTestId("tool-select")).toBeNull();
    expect(screen.queryByTestId("tool-cuboid")).toBeNull();
    expect(screen.getByTestId("tool-help")).toBeTruthy();
  });
});

describe("the scan bar in a view along the ground", () => {
  it("says a footprint cannot be drawn there while a drawing tool is armed", async () => {
    let latest: ScanWorkspace | null = null;
    const schema = { project_id: PROJECT, version: 1, classes: [VEHICLE] };
    const loaded: never[] = [];
    function Probe(): JSX.Element | null {
      latest = useScanWorkspace({ asset: ASSET, schema, loaded, readOnly: false });
      return latest === null ? null : <ScanToolOptions scan={latest} preset="side" />;
    }
    renderWithData(<Probe />);
    await waitFor(() => expect(latest?.editability.editable).toBe(true));
    act(() => latest?.setToolKind("cuboid"));
    expect(screen.getByTestId("scan-flat-view-hint").textContent).toBe(FLAT_VIEW_HINT);
  });
});

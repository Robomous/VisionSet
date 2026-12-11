import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { refusalProse } from "../../data/refusals";
import { ApiError } from "../../data/errors";
import { renderWithData } from "../../testing/dataHarness";
import { stubResizeObserver } from "../../testing/resizeObserver.js";
import { DepthFacts } from "./DepthFacts";

const toasts = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn() }));
vi.mock("sonner", () => ({ toast: toasts }));

const DESCRIPTOR = {
  asset_id: "a1",
  content_hash: "h",
  created_at: "2026-12-10T00:00:00.000000Z",
  width: 3,
  height: 2,
  valid_pixel_count: 5,
  min_depth_m: 0.5,
  max_depth_m: 40,
  source: "lidar",
  origin: "measured",
};

let descriptor: { status: number; body: unknown };
let removal: { status: number; body: unknown };
let sent: { method: string; path: string }[];

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

beforeEach(() => {
  stubResizeObserver();
  toasts.success.mockReset();
  toasts.error.mockReset();
  descriptor = { status: 200, body: DESCRIPTOR };
  removal = { status: 204, body: null };
  sent = [];
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    sent.push({ method: request.method, path });
    if (request.method === "DELETE") {
      if (removal.status === 204) {
        descriptor = { status: 404, body: { code: "DEPTH_NOT_FOUND", message: "none" } };
        return new Response(null, { status: 204 });
      }
      return json(removal.status, removal.body);
    }
    return json(descriptor.status, descriptor.body);
  });
});

afterEach(() => vi.unstubAllGlobals());

describe("an image's depth facts", () => {
  it("lists the valid share, the range in metres and the source", async () => {
    renderWithData(<DepthFacts projectId="p1" assetId="a1" hasDepth />);
    const facts = await screen.findByTestId("depth-facts");
    expect(within(facts).getByRole("heading", { name: "Depth map" })).toBeTruthy();
    expect(within(facts).getByTestId("depth-facts-valid").textContent).toBe("83.3% · 5 of 6");
    expect(within(facts).getByTestId("depth-facts-range").textContent).toBe("0.50 m – 40.0 m");
    expect(within(facts).getByTestId("depth-facts-source").textContent).toBe("lidar");
    expect(within(facts).getByTestId("depth-facts-origin").textContent).toBe("Measured");
    expect(within(facts).getByText("metres, along the camera's z axis")).toBeTruthy();
  });

  it.each([
    ["imported", "Imported, not declared measured"],
    ["estimated", "Estimated by a model"],
  ])("says a map %s as %s", async (origin, said) => {
    descriptor = { status: 200, body: { ...DESCRIPTOR, origin } };
    renderWithData(<DepthFacts projectId="p1" assetId="a1" hasDepth />);
    const facts = await screen.findByTestId("depth-facts");
    expect(within(facts).getByTestId("depth-facts-origin").textContent).toBe(said);
  });

  it("says a map with no valid pixel has no range, and an unnamed source is not recorded", async () => {
    descriptor = { status: 200, body: { ...DESCRIPTOR, valid_pixel_count: 0, min_depth_m: null, max_depth_m: null, source: null } };
    renderWithData(<DepthFacts projectId="p1" assetId="a1" hasDepth />);
    const facts = await screen.findByTestId("depth-facts");
    expect(within(facts).getByTestId("depth-facts-valid").textContent).toBe("0.0% · 0 of 6");
    expect(within(facts).getByTestId("depth-facts-range").textContent).toBe("No pixel carries a measurement");
    expect(within(facts).getByTestId("depth-facts-source").textContent).toBe("Not recorded");
    expect(facts.textContent).not.toMatch(/NaN|null/);
  });

  it("asks nothing and renders nothing for an image whose listing says it has no depth map", async () => {
    const view = renderWithData(<DepthFacts projectId="p1" assetId="a1" hasDepth={false} />);
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 20));
    });
    expect(sent).toEqual([]);
    expect(view.container.textContent).toBe("");
  });

  it("renders nothing when a flagged map turns out to be gone", async () => {
    descriptor = { status: 404, body: { code: "DEPTH_NOT_FOUND", message: "none" } };
    const view = renderWithData(<DepthFacts projectId="p1" assetId="a1" hasDepth />);
    await waitFor(() => expect(screen.queryByTestId("depth-facts-loading")).toBeNull());
    expect(view.container.textContent).toBe("");
  });

  it("says a refused read", async () => {
    descriptor = { status: 500, body: { code: "WORKSPACE_CORRUPT", message: "broken" } };
    renderWithData(<DepthFacts projectId="p1" assetId="a1" hasDepth />);
    const said = await screen.findByTestId("depth-facts-error");
    expect(said.textContent).toBe(refusalProse(new ApiError({ code: "WORKSPACE_CORRUPT", message: "broken" })));
  });

  it("asks before removing, with Cancel first and focused, and removes nothing on Cancel", async () => {
    const user = userEvent.setup();
    renderWithData(<DepthFacts projectId="p1" assetId="a1" hasDepth />);
    await user.click(await screen.findByTestId("depth-remove"));
    const card = await screen.findByTestId("depth-remove-confirm");
    expect(within(card).getByText("Remove the depth map?")).toBeTruthy();
    const cancel = within(card).getByRole("button", { name: "Cancel" });
    await waitFor(() => expect(document.activeElement).toBe(cancel));
    await user.click(cancel);
    expect(sent.some((one) => one.method === "DELETE")).toBe(false);
    expect(screen.getByTestId("depth-facts")).toBeTruthy();
  });

  it("removes on confirmation, says so, and the facts leave", async () => {
    const user = userEvent.setup();
    renderWithData(<DepthFacts projectId="p1" assetId="a1" hasDepth />);
    await user.click(await screen.findByTestId("depth-remove"));
    await user.click(await screen.findByTestId("depth-remove-confirm-button"));
    await waitFor(() => expect(toasts.success).toHaveBeenCalledWith("Depth map removed", expect.anything()));
    expect(sent.filter((one) => one.method === "DELETE").map((one) => one.path)).toEqual(["/projects/p1/assets/a1/depth"]);
    await waitFor(() => expect(screen.queryByTestId("depth-facts")).toBeNull());
    expect(toasts.error).not.toHaveBeenCalled();
    expect(sent.filter((one) => one.method === "GET")).toHaveLength(1);
  });

  it("says a refused removal in prose and keeps the facts", async () => {
    removal = { status: 404, body: { code: "ASSET_NOT_FOUND", message: "gone" } };
    const user = userEvent.setup();
    renderWithData(<DepthFacts projectId="p1" assetId="a1" hasDepth />);
    await user.click(await screen.findByTestId("depth-remove"));
    await user.click(await screen.findByTestId("depth-remove-confirm-button"));
    await waitFor(() => expect(toasts.error).toHaveBeenCalled());
    expect(toasts.error).toHaveBeenCalledWith("Couldn’t remove the depth map", {
      description: refusalProse(new ApiError({ code: "ASSET_NOT_FOUND", message: "gone" })),
    });
    expect(toasts.success).not.toHaveBeenCalled();
    expect(screen.getByTestId("depth-facts")).toBeTruthy();
    expect(screen.queryByTestId("depth-remove-confirm")).toBeNull();
  });
});

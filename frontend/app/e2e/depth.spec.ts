/**
 * The depth layer (#1714), in a real browser: an image's metric depth map drawn
 * on the stage under its labels, moving with the zoom, its invalid pixels never on
 * the ramp, and a readout of the asset pixel under the pointer at any zoom. The
 * VSDEPTH1 bytes are built here; nothing is read from disk.
 */

import { expect, test, type Page, type Request } from "@playwright/test";

import { frameOf, zoomWheel } from "./_frame";
import { JOB, PROJECT, serveApi } from "./_wireApiStub";

const WIDTH = 640;
const HEIGHT = 480;
const BAND = 64;
/** No measurement inside this box. */
const HOLE = { x0: 400, y0: 100, x1: 560, y1: 300 } as const;

/** Ten vertical bands, 1 m to 10 m left to right, with a hole of NaN. */
function depthAt(x: number, y: number): number {
  if (x >= HOLE.x0 && x < HOLE.x1 && y >= HOLE.y0 && y < HOLE.y1) return Number.NaN;
  return Math.floor(x / BAND) + 1;
}

function vsdepth(): Buffer {
  const out = Buffer.alloc(16 + WIDTH * HEIGHT * 4);
  out.write("VSDEPTH1", 0, "latin1");
  out.writeUInt32LE(WIDTH, 8);
  out.writeUInt32LE(HEIGHT, 12);
  for (let y = 0; y < HEIGHT; y += 1) {
    for (let x = 0; x < WIDTH; x += 1) out.writeFloatLE(depthAt(x, y), 16 + (y * WIDTH + x) * 4);
  }
  return out;
}

const HOLE_PIXELS = (HOLE.x1 - HOLE.x0) * (HOLE.y1 - HOLE.y0);

const DESCRIPTOR = {
  asset_id: "asset-1",
  content_hash: "d".repeat(64),
  width: WIDTH,
  height: HEIGHT,
  valid_pixel_count: WIDTH * HEIGHT - HOLE_PIXELS,
  min_depth_m: 1,
  max_depth_m: 10,
  source: "stereo rig",
  origin: "measured",
  created_at: "2026-12-10T00:00:00.000000Z",
};

async function openWithDepth(page: Page, descriptor: typeof DESCRIPTOR | Omit<typeof DESCRIPTOR, "min_depth_m" | "max_depth_m"> & { min_depth_m: null; max_depth_m: null } = DESCRIPTOR, bytes: Buffer = vsdepth()): Promise<Request[]> {
  const sent: Request[] = [];
  // Every request the page makes, including those the routes below answer before the stub sees them.
  page.on("request", (request) => sent.push(request));
  await serveApi(page, [], undefined, undefined, undefined, undefined, undefined, undefined, undefined, ["asset-1"]);
  await page.route(`**/api/projects/${PROJECT}/assets/asset-1/depth`, (route) => route.fulfill({ json: descriptor }));
  await page.route(`**/api/projects/${PROJECT}/assets/asset-1/depth/data`, (route) =>
    route.fulfill({ contentType: "application/octet-stream", body: bytes }),
  );
  await page.goto(`/jobs/${JOB}`);
  await page.getByTestId("token-input").fill("a-token");
  await page.getByTestId("token-submit").click();
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  return sent;
}

/** From the keyboard: Tab to the dock's depth button, open its menu, switch the layer on. */
async function showDepth(page: Page): Promise<void> {
  const button = page.getByTestId("depth-menu");
  await expect(button).toBeVisible();
  await button.focus();
  await page.keyboard.press("Enter");
  const toggle = page.getByRole("switch", { name: "Show the depth map" });
  await toggle.focus();
  await page.keyboard.press("Space");
  await expect(toggle).toBeChecked();
  await expect(page.getByTestId("depth-readout")).toBeVisible();
  await page.keyboard.press("Escape");
}

async function readPixel(page: Page, x: number, y: number): Promise<number[]> {
  return page.getByTestId("depth-layer").evaluate(
    (canvas, at) => [...(canvas as HTMLCanvasElement).getContext("2d")!.getImageData(at.x, at.y, 1, 1).data],
    { x, y },
  );
}

test("a frame with a depth map offers the layer, hidden until asked for, and reads its samples only then", async ({ page }) => {
  const sent = await openWithDepth(page);
  await expect(page.getByTestId("depth-menu")).toBeVisible();
  await expect(page.getByTestId("depth-layer")).toHaveCount(0);
  expect(sent.some((one) => one.url().endsWith("/depth/data"))).toBe(false);
  await showDepth(page);
  const layer = page.getByTestId("depth-layer");
  await expect(layer).toHaveAttribute("width", String(WIDTH));
  await expect(layer).toHaveAttribute("height", String(HEIGHT));
});

test("the legend states the range in metres, the mapping, the axis, and the invalid swatch", async ({ page }) => {
  await openWithDepth(page);
  await showDepth(page);
  const legend = page.getByTestId("depth-legend");
  await expect(legend.getByTestId("depth-range")).toHaveText("1.00 m10.0 m");
  await expect(legend.getByTestId("depth-mapping")).toHaveText("Linear · full range of valid pixels");
  await expect(legend.getByText("No measurement")).toBeVisible();
  const tip = legend.getByRole("img", { name: "About the depth map" });
  await tip.focus();
  await expect(page.getByRole("tooltip", { name: "Metric depth, in metres" })).toContainText("forward (z) axis");
});

test("valid pixels are drawn on the ramp and the invalid ones never are", async ({ page }) => {
  await openWithDepth(page);
  await showDepth(page);
  const near = await readPixel(page, 10, 10);
  const far = await readPixel(page, WIDTH - 10, 10);
  expect(near[3]).toBe(255);
  expect(far[3]).toBe(255);
  expect(near).not.toEqual(far);
  for (let x = HOLE.x0; x < HOLE.x0 + 12; x += 1) {
    const pixel = await readPixel(page, x, HOLE.y0 + 5);
    expect(pixel[3]).not.toBe(255);
  }
});

test("the readout names the asset pixel under the pointer, at the fit and deep in", async ({ page }) => {
  await openWithDepth(page);
  await showDepth(page);
  const readout = page.getByTestId("depth-readout");
  let frame = await frameOf(page, { width: WIDTH, height: HEIGHT });
  let at = frame.at(BAND * 2 + BAND / 2, 40);
  await page.mouse.move(at.x, at.y);
  await expect(readout).toHaveText(/^x \d+, y \d+ · 3\.00 m$/);
  at = frame.at((HOLE.x0 + HOLE.x1) / 2, (HOLE.y0 + HOLE.y1) / 2);
  await page.mouse.move(at.x, at.y);
  await expect(readout).toHaveText(/· no measurement$/);

  for (let notch = 0; notch < 12; notch += 1) await zoomWheel(page, frame.at(BAND, 200), -240);
  frame = await frameOf(page, { width: WIDTH, height: HEIGHT });
  expect(frame.zoom).toBeGreaterThan(4);
  at = frame.at(BAND - 0.5, 200.5);
  await page.mouse.move(at.x, at.y);
  await expect(readout).toHaveText("x 63, y 200 · 1.00 m");
  at = frame.at(BAND + 0.5, 200.5);
  await page.mouse.move(at.x, at.y);
  await expect(readout).toHaveText("x 64, y 200 · 2.00 m");
});

test("the opacity moves from the keyboard and repaints nothing", async ({ page }) => {
  await openWithDepth(page);
  await showDepth(page);
  await page.getByTestId("depth-menu").click();
  const slider = page.getByRole("slider", { name: /^Depth map opacity: 70%$/ });
  await slider.focus();
  await page.keyboard.press("ArrowLeft");
  await expect(page.getByRole("slider", { name: /^Depth map opacity: 65%$/ })).toBeVisible();
  await expect(page.getByTestId("depth-layer")).toHaveCSS("opacity", "0.65");
});

test("a map with no valid pixel says so and draws only the hatch", async ({ page }) => {
  const empty = Buffer.alloc(16 + WIDTH * HEIGHT * 4);
  empty.write("VSDEPTH1", 0, "latin1");
  empty.writeUInt32LE(WIDTH, 8);
  empty.writeUInt32LE(HEIGHT, 12);
  for (let at = 0; at < WIDTH * HEIGHT; at += 1) empty.writeFloatLE(Number.NaN, 16 + at * 4);
  await openWithDepth(page, { ...DESCRIPTOR, valid_pixel_count: 0, min_depth_m: null, max_depth_m: null }, empty);
  await showDepth(page);
  const legend = page.getByTestId("depth-legend");
  await expect(legend.getByTestId("depth-empty")).toHaveText("No pixel in this map carries a measurement.");
  await expect(legend).not.toContainText("NaN");
  await expect(legend.getByTestId("depth-range")).toHaveCount(0);
  for (const [x, y] of [
    [0, 0],
    [3, 0],
    [320, 240],
  ] as const) {
    expect((await readPixel(page, x, y))[3]).not.toBe(255);
  }
});

test("a frame without a depth map offers no layer and never asks for one", async ({ page }) => {
  const sent = await openWithDepth(page);
  await expect(page.getByTestId("depth-menu")).toBeVisible();
  await page.getByTestId("next-asset").click();
  await expect(page).toHaveURL(/asset=asset-2/);
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  await expect(page.getByTestId("depth-menu")).toHaveCount(0);
  await expect(page.getByTestId("depth-legend")).toHaveCount(0);
  const asked = sent.map((one) => new URL(one.url()).pathname).filter((path) => path.includes("/depth"));
  expect(asked.some((path) => path.includes("/asset-1/depth"))).toBe(true);
  expect(asked.filter((path) => path.includes("/asset-2/"))).toEqual([]);
});

test("the layer stays as it was set from one frame to the next", async ({ page }) => {
  const sent: Request[] = [];
  await serveApi(page, sent, undefined, undefined, undefined, undefined, undefined, undefined, undefined, ["asset-1", "asset-2"]);
  for (const id of ["asset-1", "asset-2"]) {
    await page.route(`**/api/projects/${PROJECT}/assets/${id}/depth`, (route) => route.fulfill({ json: { ...DESCRIPTOR, asset_id: id } }));
    await page.route(`**/api/projects/${PROJECT}/assets/${id}/depth/data`, (route) =>
      route.fulfill({ contentType: "application/octet-stream", body: vsdepth() }),
    );
  }
  await page.goto(`/jobs/${JOB}`);
  await page.getByTestId("token-input").fill("a-token");
  await page.getByTestId("token-submit").click();
  await showDepth(page);
  await page.getByTestId("next-asset").click();
  await expect(page).toHaveURL(/asset=asset-2/);
  await expect(page.getByTestId("depth-readout")).toBeVisible();
  await expect(page.getByTestId("depth-layer")).toHaveCSS("opacity", "0.7");
});

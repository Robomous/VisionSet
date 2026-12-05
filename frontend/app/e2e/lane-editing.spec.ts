/**
 * Lane correction, end to end through the panel and the canvas: a curved lane
 * with an occluded stretch is drawn, extended, nudged, cut, joined, smoothed,
 * undone and redone; vertices are inserted by double-click and ends extended by
 * Alt+click; and a model-proposed lane is corrected and saved without losing
 * its provenance.
 */

import { expect, test, type Page, type Request } from "@playwright/test";

import { COORDINATE_SLACK, SHOWCASE, expectCounts, focusCanvas, frameOf, saveNow, wire, type Frame, type Point } from "./_frame";
import type { Wire } from "./_wire";
import { openJob } from "./_wireApiStub";

const LANE_HOTKEY = "5";
const JOB_ASSET = { width: 640, height: 480 } as const;
const SHOTS = process.env["VISIONSET_E2E_SHOTS"];

/** A curve bending left as it climbs, descending Y like every drawn lane. */
const CURVE: readonly Point[] = [
  { x: 500, y: 600 },
  { x: 520, y: 500 },
  { x: 570, y: 420 },
  { x: 650, y: 360 },
  { x: 760, y: 330 },
];

type Lane = { geometry: { points: number[][]; visibility?: number[] } };

async function lanes(page: Page): Promise<Lane[]> {
  return (await wire(page)) as unknown as Lane[];
}

async function drawCurve(page: Page, frame: Frame): Promise<void> {
  await focusCanvas(page);
  await page.keyboard.press(LANE_HOTKEY);
  for (const point of CURVE) {
    const at = frame.at(point.x, point.y);
    await page.mouse.click(at.x, at.y);
  }
  await page.keyboard.press("Enter");
  await page.keyboard.press("v");
}

async function shot(page: Page, name: string): Promise<void> {
  if (SHOTS !== undefined) await page.screenshot({ path: `${SHOTS}/${name}.png` });
}

test("create, extend, move, cut, join, smooth, undo and redo a curved lane with an occluded stretch", async ({ page }) => {
  await page.goto(SHOWCASE);
  const frame = await frameOf(page);
  await drawCurve(page, frame);
  await expectCounts(page, 1, 1);

  // Occlude the middle of the curve from the panel.
  await page.getByTestId("vertex-toggle-2").click();
  await page.getByTestId("vertex-toggle-3").click();
  expect((await lanes(page))[0].geometry.visibility).toEqual([2, 2, 1, 1, 2]);

  // Navigate: next vertex moves the highlighted ring.
  await page.getByTestId("vertex-toggle-0").focus();
  await page.getByTestId("lane-next").click();
  await expect(page.getByTestId("lane-vertex-status")).toHaveText("2 / 5");
  await expect(page.getByTestId("highlighted-vertex")).toHaveAttribute("data-vertex-index", "1");

  // Nudge by button and by Alt+Arrow; only vertex 1 moves.
  const before = (await lanes(page))[0].geometry.points;
  await page.getByTestId("lane-nudge-right").click();
  await page.getByTestId("vertex-toggle-1").focus();
  await page.keyboard.press("Alt+Shift+ArrowDown");
  const nudged = (await lanes(page))[0].geometry.points;
  expect(nudged[1][0] - before[1][0]).toBeCloseTo(1, 5);
  expect(nudged[1][1] - before[1][1]).toBeCloseTo(10, 5);
  expect(nudged[0]).toEqual(before[0]);
  expect(nudged[2]).toEqual(before[2]);

  // Extend the end: one more vertex, visible, order kept, still open.
  await page.getByTestId("lane-extend-end").click();
  let lane = (await lanes(page))[0].geometry;
  expect(lane.points).toHaveLength(6);
  expect(lane.points.slice(0, 5)).toEqual(nudged);
  expect(lane.visibility).toEqual([2, 2, 1, 1, 2, 2]);

  // Cut at vertex 3 (inside the occluded stretch): two lanes of one class, cut vertex shared.
  await page.getByTestId("vertex-toggle-3").focus();
  await page.getByTestId("lane-split").click();
  await expectCounts(page, 2, 1);
  const halves = await lanes(page);
  expect(halves[0].geometry.points).toHaveLength(4);
  expect(halves[1].geometry.points).toHaveLength(3);
  expect(halves[0].geometry.points[3]).toEqual(halves[1].geometry.points[0]);
  expect(halves[0].geometry.visibility).toEqual([2, 2, 1, 1]);
  expect(halves[1].geometry.visibility).toEqual([1, 2, 2]);
  await shot(page, "lane-split");

  // Join them back: one lane, the shared vertex once.
  await page.getByTestId("lane-join-select").selectOption({ index: 1 });
  await page.getByTestId("lane-join").click();
  await expectCounts(page, 1, 1);
  lane = (await lanes(page))[0].geometry;
  expect(lane.points).toHaveLength(6);
  expect(lane.visibility).toEqual([2, 2, 1, 1, 2, 2]);

  // Smoothing: a preview changes the canvas only; cancel leaves the lane; apply is one step.
  const settled = lane.points;
  await page.getByTestId("lane-smooth-preview").click();
  expect((await lanes(page))[0].geometry.points).toEqual(settled);
  await shot(page, "lane-smooth-preview");
  await page.getByTestId("lane-smooth-cancel").click();
  await expect(page.getByTestId("lane-smooth-apply")).toHaveAttribute("aria-disabled", "true");
  await page.getByTestId("lane-smooth-preview").click();
  await page.getByTestId("lane-smooth-apply").click();
  const smooth = (await lanes(page))[0].geometry;
  expect(smooth.points).not.toEqual(settled);
  expect(smooth.points).toHaveLength(6);
  expect(smooth.points[0]).toEqual(settled[0]);
  expect(smooth.points[5]).toEqual(settled[5]);
  expect(smooth.visibility).toEqual([2, 2, 1, 1, 2, 2]);

  // Undo the smoothing, redo it.
  await focusCanvas(page);
  await page.keyboard.press("ControlOrMeta+z");
  expect((await lanes(page))[0].geometry.points).toEqual(settled);
  await page.keyboard.press("ControlOrMeta+Shift+z");
  expect((await lanes(page))[0].geometry.points).toEqual(smooth.points);
  await shot(page, "lane-panel");
});

/** A model-proposed curve with an occluded stretch, as a representative (simulated) proposal. */
function proposal(): Wire["AnnotationOut"] {
  return {
    id: "proposed-lane",
    asset_id: "asset-1",
    label_class: "centerline",
    schema_version: 3,
    geometry: {
      type: "polyline",
      points: [
        [40, 120.25],
        [60, 90.5],
        [90, 66],
        [130, 50.75],
        [180, 44],
      ],
      visibility: [2, 2, 1, 1, 2] as Wire["VertexVisibility"][],
    },
    attributes: {},
    provenance: "model",
    model_ref: "simulated-lane-model@1",
    confidence: 0.81,
    job_id: null,
    inference: null,
  };
}

test("a model-proposed lane is corrected and saved with its provenance, order and visibility", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, { polyline: true }, [proposal()]);
  await page.getByTestId("object-row-0").click();

  await page.getByTestId("vertex-toggle-3").focus();
  await page.keyboard.press("Alt+ArrowLeft");
  await page.keyboard.press("Alt+Shift+ArrowUp");
  await shot(page, "lane-proposal");
  await saveNow(page);
  await expect(page.getByTestId("save-state").filter({ hasText: /unsaved|Saving/ })).toHaveCount(0);

  const patch = sent.filter((request) => request.method() === "PATCH" && request.url().endsWith("/annotations")).at(-1);
  expect(patch).toBeDefined();
  const [update] = patch?.postDataJSON() as {
    id: string;
    geometry: Lane["geometry"];
    provenance: string;
    model_ref: string;
    confidence: number;
  }[];
  expect(update.id).toBe("proposed-lane");
  expect(update.geometry.points).toEqual([
    [40, 120.25],
    [60, 90.5],
    [90, 66],
    [129, 40.75],
    [180, 44],
  ]);
  expect(update.geometry.visibility).toEqual([2, 2, 1, 1, 2]);
  expect(update).toMatchObject({ provenance: "model", model_ref: "simulated-lane-model@1", confidence: 0.81 });

  await page.reload();
  await page.getByTestId("object-row-0").click();
  const dots = page.getByTestId("annotation-layer").locator("[data-vertex]");
  await expect(dots).toHaveCount(5);
  await expect(page.getByTestId("annotation-layer").locator('[data-vertex][data-occluded="true"]')).toHaveCount(2);
});

test("the lane tools stay reachable at tablet width", async ({ page }) => {
  await page.setViewportSize({ width: 820, height: 1180 });
  await page.goto(SHOWCASE);
  const frame = await frameOf(page);
  await drawCurve(page, frame);
  const tools = page.getByTestId("lane-tools");
  await tools.scrollIntoViewIfNeeded();
  await expect(tools).toBeVisible();
  const box = (await tools.boundingBox())!;
  expect(box.x + box.width).toBeLessThanOrEqual(820);
  await page.getByTestId("lane-reverse").click();
  const [x, y] = (await lanes(page))[0].geometry.points[0];
  expect(Math.abs(x - CURVE[4].x)).toBeLessThan(COORDINATE_SLACK);
  expect(Math.abs(y - CURVE[4].y)).toBeLessThan(COORDINATE_SLACK);
  await shot(page, "lane-tablet");
});

function near(actual: number[], x: number, y: number): void {
  expect(Math.abs(actual[0] - x)).toBeLessThan(COORDINATE_SLACK);
  expect(Math.abs(actual[1] - y)).toBeLessThan(COORDINATE_SLACK);
}

async function altClick(page: Page, at: Point): Promise<void> {
  await page.keyboard.down("Alt");
  await page.mouse.click(at.x, at.y);
  await page.keyboard.up("Alt");
}

test("a drawn lane takes a vertex where a segment is double-clicked and grows at either end by Alt+click", async ({ page }) => {
  await page.goto(SHOWCASE);
  const frame = await frameOf(page);
  await drawCurve(page, frame);
  await page.getByTestId("vertex-toggle-2").click();
  await page.getByTestId("vertex-toggle-3").click();

  const drawn = (await lanes(page))[0].geometry.points;
  const mid = frame.at(705, 345);
  await page.mouse.dblclick(mid.x, mid.y);
  let lane = (await lanes(page))[0].geometry;
  expect(lane.points).toHaveLength(6);
  expect(lane.points.slice(0, 4)).toEqual(drawn.slice(0, 4));
  expect(lane.points.slice(5)).toEqual(drawn.slice(4));
  near(lane.points[4], 705, 345);
  expect(lane.visibility).toEqual([2, 2, 1, 1, 1, 2]);

  await altClick(page, frame.at(860, 310));
  lane = (await lanes(page))[0].geometry;
  expect(lane.points).toHaveLength(7);
  near(lane.points[6], 860, 310);
  expect(lane.visibility).toEqual([2, 2, 1, 1, 1, 2, 2]);

  await altClick(page, frame.at(490, 680));
  lane = (await lanes(page))[0].geometry;
  expect(lane.points).toHaveLength(8);
  near(lane.points[0], 490, 680);
  expect(lane.visibility).toEqual([2, 2, 2, 1, 1, 1, 2, 2]);
  await expectCounts(page, 1, 1);
  await shot(page, "lane-gestures");

  await focusCanvas(page);
  await page.keyboard.press("ControlOrMeta+z");
  expect((await lanes(page))[0].geometry.points).toHaveLength(7);
  await page.keyboard.press("ControlOrMeta+Shift+z");
  expect((await lanes(page))[0].geometry.points).toEqual(lane.points);
});

test("a model-proposed lane is corrected on the canvas and reloads with its order, visibility and provenance", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, { polyline: true }, [proposal()]);
  await page.getByTestId("object-row-0").click();
  const frame = await frameOf(page, JOB_ASSET);
  const dots = page.getByTestId("annotation-layer").locator("[data-vertex]");
  await expect(dots).toHaveCount(5);

  const mid = frame.at(155, 47.375);
  await page.mouse.dblclick(mid.x, mid.y);
  await expect(dots).toHaveCount(6);
  await altClick(page, frame.at(240, 40));
  await expect(dots).toHaveCount(7);

  await focusCanvas(page);
  await page.keyboard.press("ControlOrMeta+z");
  await expect(dots).toHaveCount(6);
  await page.keyboard.press("ControlOrMeta+Shift+z");
  await expect(dots).toHaveCount(7);
  await shot(page, "lane-proposal-gestures");

  await saveNow(page);
  await expect(page.getByTestId("save-state").filter({ hasText: /unsaved|Saving/ })).toHaveCount(0);
  const patch = sent.filter((request) => request.method() === "PATCH" && request.url().endsWith("/annotations")).at(-1);
  expect(patch).toBeDefined();
  const [update] = patch?.postDataJSON() as {
    id: string;
    geometry: Lane["geometry"];
    provenance: string;
    model_ref: string;
    confidence: number;
    label_class: string;
  }[];
  expect(update.id).toBe("proposed-lane");
  const points = update.geometry.points;
  expect(points).toHaveLength(7);
  expect(points.slice(0, 4)).toEqual([
    [40, 120.25],
    [60, 90.5],
    [90, 66],
    [130, 50.75],
  ]);
  near(points[4], 155, 47.375);
  expect(points[5]).toEqual([180, 44]);
  near(points[6], 240, 40);
  expect(update.geometry.visibility).toEqual([2, 2, 1, 1, 1, 2, 2]);
  expect(update).toMatchObject({ provenance: "model", model_ref: "simulated-lane-model@1", confidence: 0.81, label_class: "centerline" });

  await page.reload();
  await page.getByTestId("object-row-0").click();
  await expect(dots).toHaveCount(7);
  await expect(page.getByTestId("annotation-layer").locator('[data-vertex][data-occluded="true"]')).toHaveCount(3);
});

test("a read-only frame ignores the lane gestures", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, { batch: "completed", job: "completed" }, { polyline: true }, [proposal()]);
  await expect(page.getByTestId("readonly-banner")).toBeVisible();
  await page.getByTestId("object-row-0").click();
  const frame = await frameOf(page, JOB_ASSET);
  await expect(page.getByTestId("lane-tools")).toHaveCount(0);

  const mid = frame.at(155, 47.375);
  await page.mouse.dblclick(mid.x, mid.y);
  await altClick(page, frame.at(240, 40));

  // A read-only press only selects, so the press past the end let the lane go.
  await page.getByTestId("object-row-0").click();
  await expect(page.getByTestId("vertex-toggle-4")).toBeVisible();
  await expect(page.getByTestId("vertex-toggle-5")).toHaveCount(0);
  expect(sent.filter((request) => request.method() !== "GET" && request.url().endsWith("/annotations"))).toEqual([]);
});

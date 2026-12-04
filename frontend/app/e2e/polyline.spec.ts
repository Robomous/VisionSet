/**
 * v1's `polyline-tool.spec.ts`, ported — the last of its four specs to become
 * portable.
 *
 * `docs/content/annotations.md`'s reconciliation table has carried this file as *"out of
 * scope for a different and narrower reason: it drives a drawing tool, and 0.1.0
 * has none"*. The tool exists now, so the reason is spent and the port
 * is this file.
 *
 * ## What ports, and what does not
 *
 * v1 had **seven** scenarios over 257 lines, and most of that length was setup: it
 * created a `LANE_DETECTION` project through the API, uploaded an image, and
 * navigated to an editor, per test. The harness here has a fixture, so what is left
 * is the behaviour.
 *
 * | v1 scenario | here |
 * | --- | --- |
 * | the strip shows a Polyline tool | *the strip offers the tool a lane class earns* |
 * | pressing `L` activates it | *a class hotkey arms it* — the key is the class's digit, because tools are derived from classes and not dispatched (`tool.ts`) |
 * | drawing produces an SVG `<polyline>` | *drawing a lane places its points in the order they were clicked* |
 * | a floating bar shows the point count | **not ported** — there is no floating bar, and the point count lives on the Annotations panel |
 * | right-click undoes the last pending point | *backspace takes back the last point* — every non-primary press is a pan and never reaches the machine, so the keyboard is the browser's only spelling |
 * | dragging the body moves it | *a lane moves as one, and undo puts it back* |
 * | Delete removes the selected polyline | *delete removes the selected lane* |
 *
 * Two things v1 could not assert at all and this does: that a session is **one**
 * undo step however many points it has, and that the stored point order is the
 * order they were clicked. The second is the one that matters — TuSimple's
 * ascending-Y rule is enforced at export precisely so drawing never guesses which
 * way a lane runs, and a tool that sorted would reverse half of them invisibly.
 */

import { expect, test, type Page, type Request } from "@playwright/test";

import {
  COORDINATE_SLACK,
  SHOWCASE,
  expectCounts,
  focusCanvas,
  frameOf,
  toggleClick,
  vertices,
  wire,
  type Frame,
  type Point,
} from "./_frame";
import type { Wire } from "./_wire";
import { openJob } from "./_wireApiStub";

test.beforeEach(async ({ page }) => {
  await page.goto(SHOWCASE);
});

/** Digit 5 in the demo schema is `centerline`, the one polyline class. */
const LANE_HOTKEY = "5";

/** Three points running **upward** — descending Y, so a sort would reverse them. */
const LANE: readonly Point[] = [
  { x: 400, y: 500 },
  { x: 600, y: 380 },
  { x: 800, y: 260 },
];

async function drawLane(page: Page, frame: Frame, points: readonly Point[] = LANE): Promise<void> {
  await focusCanvas(page);
  await page.keyboard.press(LANE_HOTKEY);
  for (const point of points) {
    const at = frame.at(point.x, point.y);
    await page.mouse.click(at.x, at.y);
  }
  await page.keyboard.press("Enter");
}

test("the strip offers the tool a lane class earns", async ({ page }) => {
  await frameOf(page);

  const tool = page.getByTestId("tool-polyline");
  await expect(tool).toBeVisible();
  // Live, not disabled-with-reason: it spent one release as the strip's worked
  // example of not-yet-drawable, and it has a tool now.
  await expect(tool).not.toHaveAttribute("aria-disabled", /.*/);
  await expect(tool).toHaveAttribute("title", "Polyline (5)");
});

test("a class hotkey arms it, and the strip reports the derived tool", async ({ page }) => {
  await frameOf(page);
  await focusCanvas(page);

  await page.keyboard.press(LANE_HOTKEY);

  // v1 pressed `L` for a stored `activeTool`. Here the tool *is* the active class,
  // so the key is the class's digit and the strip is reporting rather than holding.
  await expect(page.getByTestId("tool-polyline")).toHaveAttribute("data-active", "true");
  await expect(page.getByTestId("tool-select")).toHaveAttribute("data-active", "false");
});

test("drawing a lane places its points in the order they were clicked", async ({ page }) => {
  const frame = await frameOf(page);
  await drawLane(page, frame);

  await expectCounts(page, 1, 1);
  const drawn = (await wire(page)).at(-1) as { geometry: { type: string; points: number[][] } };
  expect(drawn.geometry.type).toBe("polyline");
  // Y descends, exactly as clicked. A sort into TuSimple's ascending-Y order —
  // which is enforced at *export*, in `visionset.formats.lanes`, and must not be
  // enforced here — would reverse this and the reversed lane would look fine.
  // `COORDINATE_SLACK`, because a click lands on a device pixel and the fitted
  // zoom is not an integer ratio — the claim is the *order*, not the arithmetic.
  const ys = drawn.geometry.points.map(([, y]) => y);
  for (const [at, wanted] of [500, 380, 260].entries()) {
    expect(ys[at]).toBeGreaterThan(wanted - COORDINATE_SLACK);
    expect(ys[at]).toBeLessThan(wanted + COORDINATE_SLACK);
  }
});

test("a whole session is one undo step, however many points it has", async ({ page }) => {
  const frame = await frameOf(page);
  await drawLane(page, frame, [
    { x: 300, y: 500 },
    { x: 420, y: 440 },
    { x: 540, y: 380 },
    { x: 660, y: 320 },
    { x: 780, y: 260 },
  ]);
  await expectCounts(page, 1, 1);

  await page.keyboard.press("ControlOrMeta+z");

  await expectCounts(page, 0, 0);
  await expect(page.getByTestId("undo")).toBeDisabled();
});

test("backspace takes back the last point, which is the only spelling a browser has", async ({
  page,
}) => {
  // v1 used a right-click, and the React adapter answers **every** non-primary
  // press with a pan and returns before the machine is told, so the gesture has no
  // path through a browser — the keyboard is it. The engine still carries both, and
  // `polylineTool.test.ts` drives the secondary press directly.
  const frame = await frameOf(page);
  await focusCanvas(page);
  await page.keyboard.press(LANE_HOTKEY);
  for (const point of LANE) {
    const at = frame.at(point.x, point.y);
    await page.mouse.click(at.x, at.y);
  }

  await page.keyboard.press("Backspace");
  await page.keyboard.press("Enter");

  const drawn = (await wire(page)).at(-1) as { geometry: { points: number[][] } };
  expect(drawn.geometry.points).toHaveLength(2);
});

test("escape abandons the session and writes nothing", async ({ page }) => {
  const frame = await frameOf(page);
  await focusCanvas(page);
  await page.keyboard.press(LANE_HOTKEY);
  for (const point of LANE) {
    const at = frame.at(point.x, point.y);
    await page.mouse.click(at.x, at.y);
  }

  await page.keyboard.press("Escape");

  await expectCounts(page, 0, 0);
  await expect(page.getByTestId("undo")).toBeDisabled();
});

test("a lane moves as one, and undo puts it back", async ({ page }) => {
  const frame = await frameOf(page);
  await drawLane(page, frame);
  await page.keyboard.press("v");

  const before = (await wire(page)).at(-1) as { geometry: { points: number[][] } };
  // Press on the middle of the first segment — an open path is reached by its
  // outline, because it has no inside for a press to land in.
  const from = frame.at(500, 440);
  const to = frame.at(500 + 60, 440 + 40);
  await page.mouse.move(from.x, from.y);
  await page.mouse.down();
  await page.mouse.move(to.x, to.y, { steps: 8 });
  await page.mouse.up();

  const moved = (await wire(page)).at(-1) as { geometry: { points: number[][] } };
  expect(moved.geometry.points[0][0]).toBeGreaterThan(before.geometry.points[0][0]);
  // Rigid: every point took the same offset, so the shape is unchanged.
  const spans = (shape: { geometry: { points: number[][] } }) =>
    shape.geometry.points[2][0] - shape.geometry.points[0][0];
  expect(Math.round(spans(moved))).toBe(Math.round(spans(before)));

  await page.keyboard.press("ControlOrMeta+z");
  const back = (await wire(page)).at(-1) as { geometry: { points: number[][] } };
  expect(Math.round(back.geometry.points[0][0])).toBe(
    Math.round(before.geometry.points[0][0]),
  );
});

test("a selected lane draws its vertices, and one of them drags", async ({ page }) => {
  const frame = await frameOf(page);
  await drawLane(page, frame);
  await page.keyboard.press("v");

  // Three vertices, because the lane is selected — the same affordance a polygon
  // gets, over a geometry `resolveTarget` would not look at without a tool.
  await expect(vertices(page)).toHaveCount(3);

  const grip = frame.at(LANE[0].x, LANE[0].y);
  const to = frame.at(LANE[0].x - 80, LANE[0].y - 40);
  await page.mouse.move(grip.x, grip.y);
  await page.mouse.down();
  await page.mouse.move(to.x, to.y, { steps: 8 });
  await page.mouse.up();

  const edited = (await wire(page)).at(-1) as { geometry: { points: number[][] } };
  expect(Math.round(edited.geometry.points[0][0])).toBeCloseTo(320, -1);
  // And only that one moved.
  expect(Math.round(edited.geometry.points[2][1])).toBe(260);
});

test("delete removes the selected lane", async ({ page }) => {
  const frame = await frameOf(page);
  await drawLane(page, frame);
  await page.keyboard.press("v");
  await expectCounts(page, 1, 1);

  await focusCanvas(page);
  await page.keyboard.press("Delete");

  await expectCounts(page, 0, 0);
});

type Lane = { geometry: { points: number[][]; visibility?: number[] } };

async function lastLane(page: Page): Promise<Lane> {
  return (await wire(page)).at(-1) as Lane;
}

/** Mark one vertex of the selected lane occluded through its panel toggle, by keyboard. */
async function occludeFromKeyboard(page: Page, index: number): Promise<void> {
  const toggle = page.getByTestId(`vertex-toggle-${index}`);
  await toggle.focus();
  await page.keyboard.press("Space");
  await expect(toggle).toHaveAttribute("aria-pressed", "true");
}

test("a vertex marked occluded from the keyboard dashes its stretch, and undo takes it back", async ({
  page,
}) => {
  const frame = await frameOf(page);
  await drawLane(page, frame);
  await expectCounts(page, 1, 1);
  expect((await lastLane(page)).geometry.visibility).toEqual([2, 2, 2]);

  await occludeFromKeyboard(page, 1);

  expect((await lastLane(page)).geometry.visibility).toEqual([2, 1, 2]);
  const layer = page.getByTestId("annotation-layer");
  // The middle vertex touches both segments, so the whole lane is one dashed run.
  await expect(layer.locator('polyline[data-occluded="true"]')).toHaveCount(1);
  await expect(layer.locator('circle[data-occluded="true"]')).toHaveCount(1);
  // The dash is derived from the stage's stroke variable, so ask the browser
  // whether it resolved rather than trusting the declaration.
  const dash = await layer
    .locator('polyline[data-occluded="true"]')
    .evaluate((run) => getComputedStyle(run).strokeDasharray);
  const [on, off] = (dash.match(/[\d.]+(?=px)/g) ?? []).map(Number);
  expect(on).toBeGreaterThan(0);
  expect(off / on).toBeCloseTo(3, 3);

  await focusCanvas(page);
  await page.keyboard.press("ControlOrMeta+z");

  await expect(page.getByTestId("vertex-toggle-1")).toHaveAttribute("aria-pressed", "false");
  await expect(layer.locator('polyline[data-occluded="true"]')).toHaveCount(0);
  expect((await lastLane(page)).geometry.visibility).toEqual([2, 2, 2]);
});

test("a vertex inserted after an occluded one is occluded too", async ({ page }) => {
  const frame = await frameOf(page);
  await drawLane(page, frame);
  await page.keyboard.press("v");
  await occludeFromKeyboard(page, 0);

  const midpoint = frame.at(500, 440);
  await page.mouse.dblclick(midpoint.x, midpoint.y);

  await expect(vertices(page)).toHaveCount(4);
  expect((await lastLane(page)).geometry.visibility).toEqual([1, 1, 2, 2]);
  await expect(page.getByTestId("vertex-toggle-1")).toHaveAttribute("aria-pressed", "true");
});

test("deleting an occluded vertex takes its mark with it", async ({ page }) => {
  const frame = await frameOf(page);
  await drawLane(page, frame);
  await page.keyboard.press("v");
  await occludeFromKeyboard(page, 1);

  await toggleClick(page, frame.at(LANE[1].x, LANE[1].y));

  await expect(vertices(page)).toHaveCount(2);
  expect((await lastLane(page)).geometry.visibility).toEqual([2, 2]);
  await expect(page.getByTestId("annotation-layer").locator('[data-occluded="true"]')).toHaveCount(0);
});

/** Where screenshots for a reviewer land, when `VISIONSET_E2E_SHOTS` names a directory. */
const SHOTS = process.env["VISIONSET_E2E_SHOTS"];

/** Forty points zig-zagging across the frame, far enough apart to stay separate clicks. */
const LONG_LANE: readonly Point[] = Array.from({ length: 40 }, (_, index) => ({
  x: 100 + index * 27,
  y: index % 2 === 0 ? 300 : 340,
}));

test("hovering or focusing a vertex toggle rings that vertex on the canvas and numbers it", async ({
  page,
}) => {
  const frame = await frameOf(page);
  await drawLane(page, frame);

  const ring = page.getByTestId("highlighted-vertex");
  await expect(ring).toHaveCount(0);

  await page.getByTestId("vertex-toggle-1").hover();
  await expect(ring).toHaveAttribute("data-vertex-index", "1");
  await expect(page.getByTestId("highlighted-vertex-number")).toHaveText("2");
  const box = (await ring.locator("circle").first().boundingBox())!;
  const at = frame.at(LANE[1].x, LANE[1].y);
  expect(Math.abs(box.x + box.width / 2 - at.x)).toBeLessThan(COORDINATE_SLACK);
  expect(Math.abs(box.y + box.height / 2 - at.y)).toBeLessThan(COORDINATE_SLACK);

  await page.mouse.move(5, 5);
  await expect(ring).toHaveCount(0);

  await page.getByTestId("vertex-toggle-2").focus();
  await expect(page.getByTestId("highlighted-vertex-number")).toHaveText("3");
});

test("the vertex toggles are one tab stop, and the arrow keys move between them", async ({ page }) => {
  const frame = await frameOf(page);
  await drawLane(page, frame, LONG_LANE.slice(0, 12));

  const toolbar = page.getByRole("toolbar", { name: "Vertex occlusion" });
  await expect(toolbar.locator('[tabindex="0"]')).toHaveCount(1);

  await page.getByTestId("vertex-toggle-0").focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByTestId("vertex-toggle-1")).toBeFocused();
  await page.keyboard.press("ArrowDown");
  await expect(page.getByTestId("vertex-toggle-6")).toBeFocused();
  await expect(page.getByTestId("highlighted-vertex-number")).toHaveText("7");
  await page.keyboard.press("End");
  await expect(page.getByTestId("vertex-toggle-11")).toBeFocused();
  await page.keyboard.press("Home");
  await expect(page.getByTestId("vertex-toggle-0")).toBeFocused();

  await page.keyboard.press("Tab");
  const leftGroup = await page.evaluate(
    () => document.activeElement?.closest('[role="toolbar"]') === null,
  );
  expect(leftGroup).toBe(true);
  await page.keyboard.press("Shift+Tab");
  await expect(page.getByTestId("vertex-toggle-0")).toBeFocused();
});

test("undo and redo work from a focused vertex toggle", async ({ page }) => {
  const frame = await frameOf(page);
  await drawLane(page, frame);
  await occludeFromKeyboard(page, 1);
  await expect(page.getByTestId("vertex-toggle-1")).toBeFocused();

  await page.keyboard.press("ControlOrMeta+z");
  await expect(page.getByTestId("vertex-toggle-1")).toHaveAttribute("aria-pressed", "false");
  expect((await lastLane(page)).geometry.visibility).toEqual([2, 2, 2]);

  await page.keyboard.press("ControlOrMeta+Shift+z");
  await expect(page.getByTestId("vertex-toggle-1")).toHaveAttribute("aria-pressed", "true");
  expect((await lastLane(page)).geometry.visibility).toEqual([2, 1, 2]);
});

test("a forty-vertex lane lays its toggles on an even five-column grid that scrolls", async ({
  page,
}) => {
  const frame = await frameOf(page);
  await drawLane(page, frame, LONG_LANE);
  await expect(page.getByTestId("vertex-toggle-39")).toBeAttached();

  const boxes = await page
    .getByRole("toolbar", { name: "Vertex occlusion" })
    .getByRole("button")
    .evaluateAll((buttons) =>
      buttons.map((button) => {
        const rect = button.getBoundingClientRect();
        return { x: Math.round(rect.x), width: Math.round(rect.width) };
      }),
    );
  expect(boxes).toHaveLength(40);
  expect(new Set(boxes.map((box) => box.x)).size).toBe(5);
  expect(new Set(boxes.map((box) => box.width)).size).toBe(1);

  const scroller = page.getByTestId("vertex-scroller");
  const { client, scroll } = await scroller.evaluate((node) => ({
    client: node.clientHeight,
    scroll: node.scrollHeight,
  }));
  expect(client).toBeGreaterThan(200);
  expect(scroll).toBeGreaterThan(client);

  await page.getByTestId("vertex-toggle-22").hover();
  await expect(page.getByTestId("highlighted-vertex-number")).toHaveText("23");
  if (SHOTS !== undefined) {
    await page.getByTestId("vertex-region").screenshot({ path: `${SHOTS}/vertices-panel-40.png` });
    await page.getByTestId("annotator-canvas").screenshot({ path: `${SHOTS}/vertex-23-highlighted.png` });
  }
});

function storedLane(visibility: readonly number[]): Wire["AnnotationOut"] {
  return {
    id: "seeded-lane",
    asset_id: "asset-1",
    label_class: "centerline",
    schema_version: 3,
    geometry: {
      type: "polyline",
      points: [
        [40, 40],
        [80, 60],
        [120, 80],
      ],
      visibility: [...visibility] as Wire["VertexVisibility"][],
    },
    attributes: {},
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
  };
}

test("a completed batch's viewer draws a selected lane's vertex dots, and the toggles stay readable", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(
    page,
    sent,
    undefined,
    { batch: "completed", job: "completed" },
    { polyline: true },
    [storedLane([2, 1, 2])],
  );
  await page.getByTestId("object-row-0").click();
  await expect(page.getByTestId("object-row-0")).toHaveAttribute("data-selected", "true");

  const dots = page.getByTestId("annotation-layer").locator("[data-vertex]");
  await expect(dots).toHaveCount(3);
  await expect(dots.nth(1)).toHaveAttribute("data-occluded", "true");

  await expect(page.getByTestId("vertex-hint")).toHaveCount(0);
  const toggle = page.getByTestId("vertex-toggle-1");
  await expect(toggle).toHaveAttribute("aria-disabled", "true");
  await toggle.focus();
  await expect(page.getByTestId("highlighted-vertex-number")).toHaveText("2");
  await page.keyboard.press("Space");
  await expect(toggle).toHaveAttribute("aria-pressed", "true");
  await page.keyboard.press("ArrowRight");
  await expect(page.getByTestId("vertex-toggle-2")).toBeFocused();
});

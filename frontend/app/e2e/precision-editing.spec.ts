/**
 * Precision editing, end to end on a job: a dense frame of boxes, a rotated box
 * and polygons, one of them a model's proposal, is nudged as a multi-selection,
 * given typed values and a stepped rotation, simplified with a preview, split
 * and merged, undone and redone, autosaved and reloaded — and the proposal keeps
 * its provenance throughout.
 */

import { expect, test, type Page, type Request } from "@playwright/test";

import { focusCanvas, frameOf, type Frame, type Point } from "./_frame";
import type { Wire } from "./_wire";
import { openJob } from "./_wireApiStub";

const JOB_ASSET = { width: 640, height: 480 } as const;
const SHOTS = process.env["VISIONSET_E2E_SHOTS"];

function seed(id: string, labelClass: string, geometry: Wire["AnnotationOut"]["geometry"], extra: Partial<Wire["AnnotationOut"]> = {}): Wire["AnnotationOut"] {
  return {
    id,
    asset_id: "asset-1",
    label_class: labelClass,
    schema_version: 3,
    geometry,
    attributes: {},
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
    ...extra,
  };
}

const PROPOSAL = seed(
  "proposed-box",
  "vehicle",
  { type: "bbox", x: 40, y: 40, width: 60, height: 50 },
  { provenance: "model", model_ref: "simulated-detector@1", confidence: 0.77 },
);

const DENSE_POLYGON: [number, number][] = [
  [100, 250],
  [150, 251],
  [200, 250],
  [250, 249],
  [300, 250],
  [300, 400],
  [100, 400],
];

function frameSeeds(): Wire["AnnotationOut"][] {
  const crowd = Array.from({ length: 6 }, (_unused, at) =>
    seed(`box-${at}`, at % 2 === 0 ? "vehicle" : "pedestrian", { type: "bbox", x: 340 + at * 45, y: 30, width: 35, height: 40 }),
  );
  return [
    PROPOSAL,
    ...crowd,
    seed("crate", "crate", { type: "obb", cx: 420, cy: 160, width: 80, height: 30, angle: 0 }),
    seed("dense", "lane", { type: "polygon", points: DENSE_POLYGON }),
    seed("left", "lane", { type: "polygon", points: [[430, 300], [500, 300], [500, 400], [430, 400]] }),
    seed("right", "lane", { type: "polygon", points: [[500, 300], [570, 300], [570, 400], [500, 400]] }),
  ];
}

async function shot(page: Page, name: string): Promise<void> {
  if (SHOTS !== undefined) await page.screenshot({ path: `${SHOTS}/${name}.png` });
}

async function shiftClick(page: Page, at: Point): Promise<void> {
  await page.keyboard.down("Shift");
  await page.mouse.click(at.x, at.y);
  await page.keyboard.up("Shift");
}

async function pick(page: Page, frame: Frame, x: number, y: number): Promise<void> {
  const at = frame.at(x, y);
  await page.mouse.click(at.x, at.y);
}

async function field(page: Page, testId: string, value: string): Promise<void> {
  const input = page.getByTestId(testId);
  await input.fill(value);
  await input.press("Enter");
}

async function settled(page: Page): Promise<void> {
  await expect(page.getByTestId("save-state")).toHaveAttribute("data-state", "saved", { timeout: 10_000 });
}

type Written = { id: string; geometry: Record<string, unknown>; provenance?: string; model_ref?: string | null; confidence?: number | null };

/** The last body each annotation was written with, by id, across every save. */
function lastWritten(sent: readonly Request[]): Map<string, Written> {
  const out = new Map<string, Written>();
  for (const request of sent) {
    if (!request.url().endsWith("/annotations") || (request.method() !== "PATCH" && request.method() !== "POST")) continue;
    for (const one of request.postDataJSON() as Written[]) out.set(one.id ?? "", one);
  }
  return out;
}

test("nudge, typed values, rotation, simplify, split and merge survive an autosave and a reload", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, { obb: true }, frameSeeds());
  const frame = await frameOf(page, JOB_ASSET);

  // A multi-selection: the proposal and a crowded box, nudged together by the arrows.
  await pick(page, frame, 70, 65);
  await shiftClick(page, frame.at(357, 50));
  await expect(page.getByTestId("precision-count")).toHaveText("2 selected");
  await focusCanvas(page);
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Shift+ArrowDown");
  await page.keyboard.press("ControlOrMeta+z");
  await page.keyboard.press("ControlOrMeta+Shift+z");

  // Typed values on the proposal alone.
  await pick(page, frame, 71, 75);
  await expect(page.getByTestId("precision-bbox-x")).toHaveValue("41");
  await expect(page.getByTestId("precision-bbox-y")).toHaveValue("50");
  await field(page, "precision-bbox-width", "75");
  await field(page, "precision-bbox-height", "abc");
  await expect(page.getByTestId("precision-bbox-error")).toHaveText("Enter a number.");
  await page.getByTestId("precision-bbox-height").press("Escape");
  await expect(page.getByTestId("precision-bbox-height")).toHaveValue("50");
  await shot(page, "precision-bbox");

  // The rotated box: an angle typed in degrees, then a 15° step.
  await pick(page, frame, 420, 160);
  await field(page, "precision-obb-angleDegrees", "30");
  await page.getByRole("radio", { name: "15° step" }).click();
  await page.getByTestId("precision-rotate-cw").click();
  await expect(page.getByTestId("precision-obb-angleDegrees")).toHaveValue("45");
  await shot(page, "precision-obb");
  await settled(page);

  // Simplify the dense polygon: the preview leaves the document, Apply is one step.
  await pick(page, frame, 200, 330);
  await expect(page.getByTestId("vertex-count")).toHaveText("7 vertices");
  await expect(page.getByTestId("polygon-simplify-counts")).toHaveText("7 → 4 vertices");
  const dots = page.getByTestId("annotation-layer").locator("[data-vertex]");
  await expect(dots).toHaveCount(7);
  await page.getByTestId("polygon-simplify-preview").click();
  await expect(dots).toHaveCount(4);
  await expect(page.getByTestId("vertex-count")).toHaveText("7 vertices");
  await shot(page, "precision-simplify-preview");
  await page.getByTestId("polygon-simplify-apply").click();
  await expect(page.getByTestId("vertex-count")).toHaveText("4 vertices");

  // Split it along its diagonal: two polygons of one class.
  await page.getByTestId("polygon-split-to").selectOption({ label: "Vertex 3" });
  await page.getByTestId("polygon-split").click();
  await expect(page.getByTestId("vertex-count")).toHaveText("3 vertices");

  // Merge the two that share an edge, then undo and redo it.
  await pick(page, frame, 465, 350);
  await shiftClick(page, frame.at(535, 350));
  await expect(page.getByTestId("precision-merge")).not.toHaveAttribute("aria-disabled", "true");
  await page.getByTestId("precision-merge").click();
  await expect(page.getByTestId("vertex-count")).toHaveText("6 vertices");
  await focusCanvas(page);
  await page.keyboard.press("ControlOrMeta+z");
  await expect(page.getByTestId("vertex-count")).toHaveText("4 vertices");
  await page.keyboard.press("ControlOrMeta+Shift+z");
  await expect(page.getByTestId("vertex-count")).toHaveText("6 vertices");
  await settled(page);

  const written = lastWritten(sent);
  expect(written.get("proposed-box")).toMatchObject({
    geometry: { type: "bbox", x: 41, y: 50, width: 75, height: 50 },
    provenance: "model",
    model_ref: "simulated-detector@1",
    confidence: 0.77,
  });
  expect(written.get("box-0")?.geometry).toEqual({ type: "bbox", x: 341, y: 40, width: 35, height: 40 });
  expect(written.get("crate")?.geometry).toMatchObject({ type: "obb", cx: 420, cy: 160, width: 80, height: 30 });
  expect(Number(written.get("crate")?.geometry["angle"])).toBeCloseTo(Math.PI / 4, 9);
  expect(written.get("dense")?.geometry).toEqual({ type: "polygon", points: [[100, 250], [300, 250], [300, 400]] });
  expect(written.get("left")?.geometry["points"]).toHaveLength(6);
  const deleted = sent.filter((request) => request.method() === "DELETE" && request.url().includes("/annotations"));
  expect(deleted.map((request) => new URL(request.url()).searchParams.getAll("id")).flat()).toContain("right");

  await page.reload();
  const again = await frameOf(page, JOB_ASSET);
  await pick(page, again, 71, 75);
  await expect(page.getByTestId("precision-bbox-x")).toHaveValue("41");
  await expect(page.getByTestId("precision-bbox-width")).toHaveValue("75");
  await expect(page.getByTestId("polygon-tools")).toHaveCount(0);
  await expect(page.locator('[data-testid^="object-model-"]').first()).toBeVisible();
  await pick(page, again, 420, 160);
  await expect(page.getByTestId("precision-obb-angleDegrees")).toHaveValue("45");
  await pick(page, again, 465, 350);
  await expect(page.getByTestId("vertex-count")).toHaveText("6 vertices");
});

test("align and distribute a multi-selection as undoable steps that autosave and keep provenance", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, { obb: true }, frameSeeds());
  const frame = await frameOf(page, JOB_ASSET);

  await pick(page, frame, 70, 65);
  await shiftClick(page, frame.at(357, 50));
  await expect(page.getByTestId("precision-distribute-horizontal")).toHaveAttribute("aria-disabled", "true");
  await shiftClick(page, frame.at(447, 50));
  await expect(page.getByTestId("precision-count")).toHaveText("3 selected");
  await expect(page.getByTestId("precision-distribute-horizontal")).not.toHaveAttribute("aria-disabled", "true");

  await page.getByTestId("precision-align-top").click();
  await page.getByTestId("precision-distribute-horizontal").click();
  await focusCanvas(page);
  await page.keyboard.press("ControlOrMeta+z");
  await page.keyboard.press("ControlOrMeta+Shift+z");
  await settled(page);

  const written = lastWritten(sent);
  expect(written.get("proposed-box")).toMatchObject({
    geometry: { type: "bbox", x: 40, y: 30, width: 60, height: 50 },
    provenance: "model",
    model_ref: "simulated-detector@1",
    confidence: 0.77,
  });
  expect(written.get("box-0")?.geometry).toEqual({ type: "bbox", x: 247.5, y: 30, width: 35, height: 40 });
});

test("a read-only frame shows the values with every precision edit withheld", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, { batch: "completed", job: "completed" }, { obb: true }, frameSeeds());
  await expect(page.getByTestId("readonly-banner")).toBeVisible();
  const frame = await frameOf(page, JOB_ASSET);
  await pick(page, frame, 70, 65);
  await expect(page.getByTestId("precision-bbox-x")).toHaveValue("40");
  await expect(page.getByTestId("precision-bbox-x")).toHaveAttribute("readonly", "");
  await expect(page.getByTestId("precision-nudge-right")).toHaveAttribute("aria-disabled", "true");
  await focusCanvas(page);
  await page.keyboard.press("ArrowRight");
  expect(sent.filter((request) => request.method() !== "GET" && request.url().endsWith("/annotations"))).toEqual([]);
});

for (const [name, width, height] of [["portrait", 820, 1180], ["landscape", 1180, 820]] as const) {
  test(`the precision tools stay reachable and the list stays usable on a ${name} tablet`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    const sent: Request[] = [];
    await openJob(page, sent, undefined, undefined, { obb: true }, frameSeeds());
    const frame = await frameOf(page, JOB_ASSET);
    await pick(page, frame, 200, 330);
    const tools = page.getByTestId("precision-tools");
    await tools.scrollIntoViewIfNeeded();
    await expect(tools).toBeVisible();
    const box = (await tools.boundingBox())!;
    expect(box.x + box.width).toBeLessThanOrEqual(width);
    const list = (await page.getByTestId("objects-scroller").boundingBox())!;
    expect(list.height).toBeGreaterThanOrEqual(120);
    await page.getByTestId("polygon-simplify-preview").scrollIntoViewIfNeeded();
    await page.getByTestId("polygon-simplify-preview").click();
    await expect(page.getByTestId("polygon-simplify-preview")).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByTestId("polygon-simplify-apply")).not.toHaveAttribute("aria-disabled", "true");
    await shot(page, `precision-tablet-${name}-simplify-preview`);
    await page.getByTestId("polygon-simplify-cancel").click();
    await expect(page.getByTestId("annotation-layer").locator("[data-vertex]")).toHaveCount(7);
    await pick(page, frame, 70, 65);
    await shot(page, `precision-tablet-${name}-bbox`);
    await pick(page, frame, 420, 160);
    await shot(page, `precision-tablet-${name}-obb`);
  });
}

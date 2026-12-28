/**
 * The annotation paths the single cycle does not walk, against a **real server and a
 * real kernel**: a rotated box drawn, turned, undone and saved; the reviewer's refusal and
 * the second pass; a model's label confirmed and exported; and a save the kernel refuses.
 * Then the other drawable 2D geometries (#1313): polygons and polylines through a CVAT
 * export and a second release, a mixed frame against each format's declaration, an empty
 * frame against a skipped one, schema versions published mid-batch, and edits made zoomed
 * and panned — each checked against the stored pixel coordinates, not the screen.
 *
 * Its own spec rather than more steps in `cycle.spec.ts`, because that walk is one
 * ordered story from an empty workspace to a downloaded export and is already the
 * longest test in the repository. It shares that walk's harness — the same server,
 * the same fixture images, `_workspace.ts` and `_walk.ts` — and builds its project
 * through the API, which is setup: everything these steps claim happens in the
 * browser.
 *
 * Masks and keypoints have no step here on purpose. They are imported or written
 * through the SDK and never drawn, so there is no browser gesture to walk.
 */
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

import {
  COORDINATE_SLACK,
  closeInfo,
  closeReview,
  drag,
  expectPinnedSchema,
  focusCanvas,
  frameOf,
  openInfo,
  openReview,
  openReviewAll,
  reviewMove,
  reviewTile,
  saveNow,
  vertices,
  zoomWheel,
  type Frame,
  type Point,
} from "../e2e/_frame";
import {
  activate,
  attemptPublish as attemptPublishIn,
  closeTags,
  images,
  openBatch,
  openProject,
  openTags,
  publishInUi as publishIn,
  putAwayPanel,
  token,
  zipEntries,
  zipEntry,
} from "./_walk";
import { emptyWorkspace } from "./_workspace";

const ASSET = { width: 320, height: 240 } as const;
const PROJECT = "annotation-conformance";
const BATCH = "conformance-batch";
const CORRECTION = `${BATCH} — correction`;
const TAG = "v1";
const NEEDS_CONDITION = "bus";

/** The box every drawing step aims at: centre (160, 120), 120 by 80, in asset pixels. */
const AIMED = { cx: 160, cy: 120, width: 120, height: 80 } as const;

/** An eighth of a turn, clockwise: where the rotation grip is dragged to. */
const TURN = Math.PI / 4;

interface Obb {
  readonly type: "obb";
  readonly cx: number;
  readonly cy: number;
  readonly width: number;
  readonly height: number;
  readonly angle: number;
}

interface Stored {
  readonly label_class: string;
  readonly provenance: string;
  readonly geometry: Obb;
}

const headers = (): Record<string, string> => ({ Authorization: `Bearer ${token()}` });

test.beforeEach(async ({ request }) => {
  await emptyWorkspace(request, token());
});

async function json<T>(response: Awaited<ReturnType<APIRequestContext["get"]>>, what: string): Promise<T> {
  expect(response.ok(), `${what} answered ${response.status()}`).toBe(true);
  return (await response.json()) as T;
}

interface ClassBody {
  readonly name: string;
  readonly geometries: readonly string[];
  readonly color?: string;
  readonly attributes?: readonly Record<string, unknown>[];
}

const ROTATED_CLASSES: readonly ClassBody[] = [
  { name: "crate", geometries: ["obb"], color: "#38bdf8" },
  {
    name: NEEDS_CONDITION,
    geometries: ["obb"],
    color: "#f97316",
    attributes: [{ name: "condition", kind: "select", options: ["clean", "dented"], required: true }],
  },
];

/** A project holding `count` images in an approved, started batch, under `classes` as schema version 1. */
async function seed(
  request: APIRequestContext,
  classes: readonly ClassBody[] = ROTATED_CLASSES,
  count = 3,
): Promise<{ readonly project: string; readonly job: string; readonly batch: string }> {
  const { id: project } = await json<{ id: string }>(
    await request.post("/projects", { headers: headers(), data: { name: PROJECT } }),
    "POST /projects",
  );
  await json(
    await request.post(`/projects/${project}/schema/versions`, {
      headers: headers(),
      data: { provenance: "curated", classes },
    }),
    "POST schema/versions",
  );

  const form = new FormData();
  for (const file of images().slice(0, count)) {
    form.append("files", new Blob([readFileSync(file)], { type: "image/png" }), path.basename(file));
  }
  const source = await json<{ id: string }>(
    await request.post(`/projects/${project}/sources/images`, { headers: headers(), multipart: form }),
    "POST sources/images",
  );
  const ingest = await json<{ id: string }>(
    await request.post(`/sources/${source.id}/ingest-jobs`, { headers: headers(), data: { batch_name: BATCH } }),
    "POST ingest-jobs",
  );
  let run = { state: "pending", batch_id: null as string | null };
  await expect
    .poll(async () => {
      run = await json(await request.get(`/ingest-jobs/${ingest.id}`, { headers: headers() }), "GET ingest-jobs");
      return run.state;
    })
    .toBe("completed");

  const batch = run.batch_id as string;
  await json(await request.post(`/batches/${batch}/approve`, { headers: headers(), data: {} }), "approve");
  await json(await request.post(`/batches/${batch}/start`, { headers: headers() }), "start");
  const jobs = await json<{ items: { id: string }[] }>(
    await request.get(`/batches/${batch}/jobs`, { headers: headers() }),
    "GET jobs",
  );
  expect(jobs.items).toHaveLength(1);
  return { project, job: jobs.items[0].id, batch };
}

async function stored<T = Stored>(request: APIRequestContext, job: string, asset: string): Promise<T[]> {
  const page = await json<{ items: T[] }>(
    await request.get(`/jobs/${job}/assets/${asset}/annotations`, { headers: headers() }),
    "GET annotations",
  );
  return page.items;
}

async function progress(request: APIRequestContext, job: string): Promise<Record<string, number>> {
  return json(await request.get(`/jobs/${job}/progress`, { headers: headers() }), "GET progress");
}

async function assetOf(page: Page): Promise<string> {
  const asset = await page.getByTestId("annotation-page").getAttribute("data-asset");
  expect(asset).not.toBeNull();
  return asset as string;
}

async function drawCrate(page: Page, frame: Frame, name = "crate", drawn = 1): Promise<void> {
  await page.getByTestId(`class-row-${name}-name`).click();
  await expect(page.getByTestId(`class-row-${name}`)).toHaveAttribute("data-selected", "true");
  await focusCanvas(page);
  const half = { x: AIMED.width / 2, y: AIMED.height / 2 };
  await drag(page, frame.at(AIMED.cx - half.x, AIMED.cy - half.y), frame.at(AIMED.cx + half.x, AIMED.cy + half.y));
  await expect(page.getByTestId("annotation-layer").locator("[data-annotation-id]")).toHaveCount(drawn);
}

async function turn(page: Page, frame: Frame): Promise<void> {
  await page.keyboard.press("v");
  const grip = frame.at(AIMED.cx, AIMED.cy - AIMED.height / 2);
  const radius = 50;
  await drag(
    page,
    { x: grip.x, y: grip.y - 24 },
    frame.at(AIMED.cx + radius * Math.sin(TURN), AIMED.cy - radius * Math.cos(TURN)),
  );
}

function drawnAngle(page: Page) {
  return page.getByTestId("annotation-layer").locator("[data-obb-angle]");
}

async function expectAngle(page: Page, angle: number): Promise<void> {
  await expect
    .poll(async () => Number(await drawnAngle(page).first().getAttribute("data-obb-angle")))
    .toBeCloseTo(angle, 1);
}

async function saved(page: Page): Promise<void> {
  await saveNow(page);
  await expect(page.getByTestId("save-state")).toContainText("All saved");
}

function corners({ cx, cy, width, height, angle }: Omit<Obb, "type">): [number, number][] {
  const cos = Math.cos(angle);
  const sin = Math.sin(angle);
  return (
    [
      [-1, -1],
      [1, -1],
      [1, 1],
      [-1, 1],
    ] as const
  ).map(([sx, sy]) => [cx + (sx * width * cos - sy * height * sin) / 2, cy + (sx * width * sin + sy * height * cos) / 2]);
}

/** Whether every expected corner has a distinct label corner within `tolerance`, whichever corner the row starts at. */
function hasCorners(row: string, expected: [number, number][], tolerance: number): boolean {
  const numbers = row.trim().split(/\s+/).slice(1).map(Number);
  expect(numbers, `a yolo-obb row is a class and four corners: ${row}`).toHaveLength(8);
  const unmatched = [0, 2, 4, 6].map((at) => [numbers[at], numbers[at + 1]] as const);
  for (const [x, y] of expected) {
    const at = unmatched.findIndex(([ax, ay]) => Math.hypot(ax - x / ASSET.width, ay - y / ASSET.height) < tolerance);
    if (at < 0) return false;
    unmatched.splice(at, 1);
  }
  return true;
}

test("a rotated box, a review that is refused, a confirmed model label and a refused save, end to end", async ({
  page,
  request,
}) => {
  test.slow();
  const { project, job } = await seed(request);
  await page.goto(`./jobs/${job}`);
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 3");

  let first = "";
  let second = "";
  let third = "";
  let fix = "";

  await test.step("draw a rotated box, turn it, and undo and redo the turn", async () => {
    first = await assetOf(page);
    const frame = await frameOf(page, ASSET);
    await expect(page.getByTestId("tool-obb")).toBeVisible();
    await drawCrate(page, frame);
    await expect(page.getByTestId("tool-obb")).toHaveAttribute("data-active", "true");
    await expectAngle(page, 0);

    await turn(page, frame);
    await expectAngle(page, TURN);

    await page.getByTestId("tool-undo").click();
    await expectAngle(page, 0);
    await page.getByTestId("tool-redo").click();
    await expectAngle(page, TURN);
  });

  await test.step("save, reload, and the turned box is the stored one", async () => {
    await saved(page);
    await page.reload();
    await expect(page.getByTestId("annotation-page")).toBeVisible();
    await expect(page.getByTestId("object-count")).toHaveText("1");
    await expectAngle(page, TURN);

    const [only] = await stored(request, job, first);
    expect(only.label_class).toBe("crate");
    expect(only.geometry.type).toBe("obb");
    expect(Math.abs(only.geometry.cx - AIMED.cx)).toBeLessThan(COORDINATE_SLACK);
    expect(Math.abs(only.geometry.cy - AIMED.cy)).toBeLessThan(COORDINATE_SLACK);
    expect(Math.abs(only.geometry.width - AIMED.width)).toBeLessThan(2 * COORDINATE_SLACK);
    expect(Math.abs(only.geometry.height - AIMED.height)).toBeLessThan(2 * COORDINATE_SLACK);
    expect(Math.abs(only.geometry.angle - TURN)).toBeLessThan(0.05);
    expect(only.geometry.width).toBeGreaterThanOrEqual(only.geometry.height);
  });

  await test.step("a frame submitted for review is returned, editable and unchanged, then accepted", async () => {
    await page.getByTestId("next-asset").click();
    await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 3");
    second = await assetOf(page);
    const frame = await frameOf(page, ASSET);
    await drawCrate(page, frame);
    await saved(page);

    // The review moves are the job review's tiles: pressing one saves the frame
    // first and does not leave it, so each step stays on frame 2.
    await openReviewAll(page);
    await reviewMove(page, second, "submit_for_review").click();
    await expect(reviewTile(page, second)).toHaveAttribute("data-progress", "review_pending");
    await expect.poll(async () => (await progress(request, job))["review_pending"]).toBe(1);
    await closeReview(page);
    await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 3");
    await expect(page.getByTestId("asset-progress")).toHaveAttribute("data-progress", "review_pending");
    await expect(page.getByTestId("tool-obb")).toHaveCount(0);

    await openReviewAll(page);
    await reviewMove(page, second, "return_to_annotator").click();
    await expect(reviewTile(page, second)).toHaveAttribute("data-progress", "annotated");
    await expect.poll(async () => (await progress(request, job))["review_pending"]).toBe(0);
    await closeReview(page);
    await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 3");
    await expect(page.getByTestId("asset-progress")).toHaveAttribute("data-progress", "annotated");
    await expect(page.getByTestId("object-count")).toHaveText("1");
    expect(await stored(request, job, second)).toHaveLength(1);

    // Editable again: a second box can be drawn beside the first and is saved.
    await page.getByTestId("class-row-crate-name").click();
    await focusCanvas(page);
    await drag(page, frame.at(20, 20), frame.at(70, 60));
    await expect(page.getByTestId("object-count")).toHaveText("2");
    await saved(page);
    expect(await stored(request, job, second)).toHaveLength(2);

    await openReviewAll(page);
    await reviewMove(page, second, "submit_for_review").click();
    await expect(reviewTile(page, second)).toHaveAttribute("data-progress", "review_pending");
    await reviewMove(page, second, "accept").click();
    await expect(reviewTile(page, second)).toHaveAttribute("data-progress", "accepted");
    await closeReview(page);
    await expect.poll(async () => (await progress(request, job))["accepted"]).toBe(1);
  });

  await test.step("complete the batch, with a model's label on its last frame", async () => {
    await page.getByTestId("next-asset").click();
    await expect(page.getByTestId("asset-position")).toContainText("Frame 3 of 3");
    third = await assetOf(page);
    const written = await request.post(`/jobs/${job}/annotations`, {
      headers: headers(),
      data: [
        {
          asset_id: third,
          label_class: "crate",
          geometry: { type: "obb", cx: 100, cy: 100, width: 80, height: 40, angle: 0 },
          attributes: {},
          provenance: "model",
          model_ref: "conformance-spec@1",
          confidence: 0.9,
        },
      ],
    });
    expect(written.status()).toBe(201);

    await page.getByTestId("back").click();
    await expect(page.getByTestId("annotation-page")).toHaveCount(0);
    await openBatch(page, PROJECT, BATCH);
    await page.getByTestId(`complete-${BATCH}`).click();
    await page.getByTestId("complete-add").setChecked(true);
    await page.getByTestId("complete-submit").click();
    await expect(page.getByTestId("batch-sheet").getByTestId("batch-phase")).toHaveText("In dataset", {
      timeout: 30_000,
    });
  });

  await test.step("a correction seeded with only a model's label opens pre-labeled, and Confirm labels keeps it", async () => {
    const parent = (await json<{ items: { id: string; name: string }[] }>(
      await request.get(`/projects/${project}/batches`, { headers: headers() }),
      "GET batches",
    )).items.find((one) => one.name === BATCH);
    const correction = await json<{ id: string }>(
      await request.post(`/batches/${parent?.id}/corrections`, {
        headers: headers(),
        data: { name: CORRECTION, asset_ids: [third] },
      }),
      "POST corrections",
    );
    await json(await request.post(`/batches/${correction.id}/approve`, { headers: headers(), data: {} }), "approve");
    await json(await request.post(`/batches/${correction.id}/start`, { headers: headers() }), "start");
    const jobs = await json<{ items: { id: string }[] }>(
      await request.get(`/batches/${correction.id}/jobs`, { headers: headers() }),
      "GET jobs",
    );
    fix = jobs.items[0].id;

    await page.goto(`./jobs/${fix}?asset=${third}`);
    await expect(page.getByTestId("annotation-page")).toBeVisible();
    await expect(page.getByTestId("asset-progress")).toHaveAttribute("data-progress", "pre_labeled");
    // Said in the frame's information card, which stays shut until asked.
    await openInfo(page);
    await expect(page.getByTestId("from-model")).toHaveText("1 from the model");
    await closeInfo(page);
    await expect.poll(async () => (await progress(request, fix))["pre_labeled"]).toBe(1);

    await page.getByTestId("confirm").click();
    await expect(page.getByTestId("asset-progress")).toHaveAttribute("data-progress", "annotated");
    await expect(page.getByTestId("confirm")).toHaveCount(0);
    await expect.poll(async () => (await progress(request, fix))["pre_labeled"]).toBe(0);

    const [kept] = await stored(request, fix, third);
    expect(kept.provenance).toBe("model");
    expect(kept.geometry).toMatchObject({ type: "obb", cx: 100, cy: 100, width: 80, height: 40 });
  });

  await test.step("a save the kernel refuses shows its reason and stores nothing", async () => {
    const frame = await frameOf(page, ASSET);
    await drawCrate(page, frame, NEEDS_CONDITION, 2);

    // The row says what is missing; its form (the edit button opens it beside the panel)
    // offers the select, takes the keyboard, and gives it back on Escape.
    await expect(page.getByTestId("object-missing-1")).toHaveAttribute("aria-label", "Needs a value: condition");
    await page.getByTestId("object-attributes-1").click();
    await expect(page.getByTestId("object-attributes-form")).toBeVisible();
    await expect(page.getByTestId("object-attributes-1-condition-clean")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByTestId("object-attributes-form")).toHaveCount(0);
    await expect(page.getByTestId("object-attributes-1")).toBeFocused();

    await saveNow(page);
    const refusal = page.getByTestId("save-refusal");
    await expect(refusal).toBeVisible();
    await expect(refusal).toContainText(`class '${NEEDS_CONDITION}' requires attribute 'condition'`);
    await expect(page.getByTestId("save-state")).toContainText("Not saved");

    const after = await stored(request, fix, third);
    expect(after).toHaveLength(1);
    expect(after[0].label_class).toBe("crate");

    await page.goto(`./jobs/${fix}?asset=${third}`);
    await expect(page.getByTestId("annotation-page")).toBeVisible();
    await expect(page.getByTestId("object-count")).toHaveText("1");
  });

  await test.step("complete the correction and add it to the dataset", async () => {
    await page.getByTestId("back").click();
    await expect(page.getByTestId("annotation-page")).toHaveCount(0);
    await openBatch(page, PROJECT, CORRECTION, { correction: true });
    await page.getByTestId(`complete-${CORRECTION}`).click();
    await page.getByTestId("complete-add").setChecked(true);
    await page.getByTestId("complete-submit").click();
    await expect(page.getByTestId("batch-sheet").getByTestId("batch-phase")).toHaveText("In dataset", {
      timeout: 30_000,
    });
  });

  await test.step("publish a release and export it for yolo-obb", async () => {
    await putAwayPanel(page);
    await openProject(page, PROJECT, "dataset");
    await page.getByTestId("publish-release").click();
    await page.getByTestId("release-tag").fill(TAG);
    await page.getByTestId("publish-submit").click();
    await page.getByTestId(`version-${TAG}`).click();
    await expect(page.getByTestId("section-export")).toBeVisible();

    await page.getByTestId("export-target").click();
    await page.getByRole("option", { name: /yolo-obb/i }).click();
    // Every box is written; the model box's provenance has nowhere to go, but that is informational and asks for nothing.
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.getByTestId("export-submit").click(),
    ]);
    await expect(page.getByTestId("lossy-consent")).toHaveCount(0);
    const archive = readFileSync((await download.path()) as string);
    expect(archive.subarray(0, 2).toString("latin1")).toBe("PK");

    const labels = [...zipEntries(archive).keys()].filter((name) => /^labels\/.+\.txt$/.test(name));
    const rows = labels.flatMap((name) =>
      zipEntry(archive, name).toString("utf8").split("\n").filter((row) => row.trim() !== ""),
    );
    // One frame's single box, one frame's two boxes, one frame's confirmed model box.
    expect(rows).toHaveLength(4);
    expect(rows.every((row) => row.trim().split(/\s+/)[0] === "0")).toBe(true);

    // By corners rather than centre and angle, which the file does not carry.
    const tolerance = (3 * COORDINATE_SLACK) / ASSET.width;
    const turned = corners({ ...AIMED, angle: TURN });
    expect(rows.filter((row) => hasCorners(row, turned, tolerance))).toHaveLength(1);
    const upright = corners({ ...AIMED, angle: 0 });
    expect(rows.filter((row) => hasCorners(row, upright, tolerance))).toHaveLength(1);
    const confirmed = corners({ cx: 100, cy: 100, width: 80, height: 40, angle: 0 });
    expect(rows.filter((row) => hasCorners(row, confirmed, tolerance))).toHaveLength(1);
  });
});

// --- the other drawable 2D geometries, a mixed frame, empty versus skipped, schema versions, zoom ---

type Pt = readonly [number, number];

interface Labelled {
  readonly id: string;
  readonly label_class: string;
  readonly schema_version: number;
  readonly geometry: { readonly type: string } & Record<string, unknown>;
}

interface ReportRow {
  readonly label_class: string;
  readonly geometry: string;
  readonly status: string;
  readonly annotations: number;
}

interface Report {
  readonly classes: readonly ReportRow[];
  readonly compatible: boolean;
  readonly excluded_annotations: number;
  readonly degraded_annotations: number;
}

interface Release {
  readonly id: string;
  readonly tag: string;
  readonly manifest_hash: string;
  readonly schema_version: number;
  readonly asset_count: number;
  readonly annotation_count: number;
}

interface Manifest {
  readonly assets: readonly { readonly asset_id: string; readonly content_hash: string; readonly annotations: readonly unknown[] }[];
}

interface CvatShape {
  readonly kind: string;
  readonly image: string;
  readonly attrs: Readonly<Record<string, string>>;
}

function expectNear(actual: number, expected: number, what: string, slack = COORDINATE_SLACK): void {
  expect(Math.abs(actual - expected), `${what}: ${actual} against ${expected}`).toBeLessThan(slack);
}

/** In the order given: a polyline's direction and a polygon's winding are both what was clicked. */
function expectPoints(actual: unknown, expected: readonly Pt[], what: string): void {
  const points = actual as Pt[];
  expect(points, what).toHaveLength(expected.length);
  points.forEach(([x, y], at) => {
    expectNear(x, expected[at][0], `${what} x${at}`);
    expectNear(y, expected[at][1], `${what} y${at}`);
  });
}

async function clickShape(page: Page, frame: Frame, name: string, points: readonly Pt[]): Promise<void> {
  await activate(page, name);
  await focusCanvas(page);
  for (const [x, y] of points) {
    const at = frame.at(x, y);
    await page.mouse.click(at.x, at.y);
  }
  await page.keyboard.press("Enter");
}

async function dragShape(page: Page, frame: Frame, name: string, from: Pt, to: Pt): Promise<void> {
  await activate(page, name);
  await focusCanvas(page);
  await drag(page, frame.at(...from), frame.at(...to));
}

async function reloaded(page: Page): Promise<void> {
  await page.reload();
  await expect(page.getByTestId("annotation-page")).toBeVisible();
}

function byClass(items: readonly Labelled[], name: string): Labelled {
  const found = items.filter((one) => one.label_class === name);
  expect(found, `one ${name}`).toHaveLength(1);
  return found[0];
}

async function completeInUi(page: Page, batch: string, correction = false, phase = "In dataset"): Promise<void> {
  await openBatch(page, PROJECT, batch, { correction });
  await page.getByTestId(`complete-${batch}`).click();
  await page.getByTestId("complete-add").setChecked(true);
  await page.getByTestId("complete-submit").click();
  await expect(page.getByTestId("batch-sheet").getByTestId("batch-phase")).toHaveText(phase, {
    timeout: 30_000,
  });
}

const publishInUi = (page: Page, tag: string): Promise<void> => publishIn(page, PROJECT, tag);

/** Consent is given where the export asks for it; `asks` false says this export must not ask. */
async function exportInUi(page: Page, tag: string, option: RegExp, says?: string, asks = true): Promise<Buffer> {
  await page.getByTestId(`version-${tag}`).click();
  await expect(page.getByTestId("section-export")).toBeVisible();
  await page.getByTestId("export-target").click();
  await page.getByRole("option", { name: option }).click();
  const consent = page.getByTestId("lossy-consent");
  if (asks) {
    await page.getByTestId("export-submit").click();
    if (says !== undefined) await expect(consent).toContainText(says);
    await consent.getByTestId("lossy-checkbox").check();
  }
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByTestId("export-submit").click()]);
  if (!asks) await expect(consent).toHaveCount(0);
  const archive = readFileSync((await download.path()) as string);
  expect(archive.subarray(0, 2).toString("latin1")).toBe("PK");
  return archive;
}

async function releaseOf(request: APIRequestContext, project: string, tag: string): Promise<Release> {
  const dataset = await json<{ id: string }>(
    await request.get(`/projects/${project}/dataset`, { headers: headers() }),
    "GET dataset",
  );
  const releases = await json<{ items: Release[] }>(
    await request.get(`/datasets/${dataset.id}/releases`, { headers: headers() }),
    "GET releases",
  );
  const found = releases.items.find((one) => one.tag === tag);
  expect(found, `release ${tag}`).toBeDefined();
  return found as Release;
}

async function contentHash(request: APIRequestContext, project: string, asset: string): Promise<string> {
  const out = await json<{ content_hash: string }>(
    await request.get(`/projects/${project}/assets/${asset}`, { headers: headers() }),
    "GET asset",
  );
  return out.content_hash;
}

function reportOf(archive: Buffer): Report {
  return JSON.parse(zipEntry(archive, "visionset-export-report.json").toString("utf8")) as Report;
}

/**
 * The report in the archive against `GET /export-targets`: a row is written whole exactly
 * when the target declares its geometry, and what it drops is what the report counts as excluded.
 */
async function expectReportAsDeclared(request: APIRequestContext, archive: Buffer, target: string): Promise<Report> {
  const report = reportOf(archive);
  const targets = await json<{ items: { name: string; geometries: string[] }[] }>(
    await request.get("/export-targets", { headers: headers() }),
    "GET export-targets",
  );
  const declared = targets.items.find((one) => one.name === target)?.geometries;
  expect(declared, `target ${target}`).toBeDefined();
  for (const row of report.classes) {
    expect(row.status, `${target}: ${row.label_class} as ${row.geometry}`).toBe(
      declared?.includes(row.geometry) ? "supported" : "dropped",
    );
  }
  const dropped = report.classes.filter((row) => row.status === "dropped");
  expect(report.excluded_annotations).toBe(dropped.reduce((sum, row) => sum + row.annotations, 0));
  expect(report.degraded_annotations).toBe(0);
  expect(report.compatible).toBe(dropped.length === 0);
  return report;
}

function cvatShapes(archive: Buffer): CvatShape[] {
  const xml = zipEntry(archive, "annotations.xml").toString("utf8");
  const shapes: CvatShape[] = [];
  for (const image of xml.matchAll(/<image ([^>]*)>([\s\S]*?)<\/image>/g)) {
    const name = /name="([^"]+)"/.exec(image[1])?.[1] ?? "";
    for (const shape of image[2].matchAll(/<(box|polygon|polyline|tag) ([^>]*?)\/>/g)) {
      const attrs = Object.fromEntries([...shape[2].matchAll(/(\w+)="([^"]*)"/g)].map((m) => [m[1], m[2]]));
      shapes.push({ kind: shape[1], image: name, attrs });
    }
  }
  return shapes;
}

function cvatPoints(shape: CvatShape): Pt[] {
  return shape.attrs["points"].split(";").map((pair) => pair.split(",").map(Number) as unknown as Pt);
}

function the(shapes: readonly CvatShape[], kind: string, label: string, image?: string): CvatShape {
  const found = shapes.filter(
    (one) => one.kind === kind && one.attrs["label"] === label && (image === undefined || one.image === image),
  );
  expect(found, `one ${kind} ${label}`).toHaveLength(1);
  return found[0];
}

const OUTLINE_CLASSES: readonly ClassBody[] = [
  { name: "region", geometries: ["polygon"], color: "#22c55e" },
  { name: "lane", geometries: ["polyline"], color: "#eab308" },
];
const REGION: readonly Pt[] = [
  [60, 50],
  [140, 60],
  [120, 150],
  [50, 130],
];
const SECOND_REGION: readonly Pt[] = [
  [200, 40],
  [280, 50],
  [250, 110],
];
/** Running upward, so a tool or an exporter that sorted by Y would reverse it. */
const LANE: readonly Pt[] = [
  [200, 210],
  [230, 130],
  [270, 40],
];

test("a polygon and a polyline are drawn, reloaded, released and exported, and a later release leaves the first intact", async ({
  page,
  request,
}) => {
  test.slow();
  const { project, job } = await seed(request, OUTLINE_CLASSES, 2);
  await page.goto(`./jobs/${job}`);
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 2");

  let outlined = "";
  let laned = "";
  let first: Buffer = Buffer.alloc(0);
  let v1: Release | null = null;
  let manifestBefore = "";

  await test.step("draw a polygon, save, reload, and the stored ring is the one clicked", async () => {
    outlined = await assetOf(page);
    const frame = await frameOf(page, ASSET);
    await clickShape(page, frame, "region", REGION);
    await expect(page.getByTestId("tool-polygon")).toHaveAttribute("data-active", "true");
    await expect(page.getByTestId("object-count")).toHaveText("1");
    await saved(page);

    await reloaded(page);
    await expect(page.getByTestId("object-count")).toHaveText("1");
    await expect(page.locator("[data-annotation-id] polygon")).toHaveCount(1);
    const [only] = await stored<Labelled>(request, job, outlined);
    expect(only.label_class).toBe("region");
    expect(only.geometry.type).toBe("polygon");
    expectPoints(only.geometry["points"], REGION, "stored polygon");
  });

  await test.step("draw a polyline, save, reload, and its points are stored in the order clicked", async () => {
    await page.getByTestId("next-asset").click();
    await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");
    laned = await assetOf(page);
    const frame = await frameOf(page, ASSET);
    await clickShape(page, frame, "lane", LANE);
    await expect(page.getByTestId("object-count")).toHaveText("1");
    await saved(page);

    await reloaded(page);
    await expect(page.getByTestId("object-count")).toHaveText("1");
    await expect(page.locator("[data-annotation-id] polyline")).toHaveCount(1);
    await expect(page.locator("[data-annotation-id] polyline")).toHaveAttribute("fill", "none");
    const [only] = await stored<Labelled>(request, job, laned);
    expect(only.label_class).toBe("lane");
    expect(only.geometry.type).toBe("polyline");
    expectPoints(only.geometry["points"], LANE, "stored polyline");
  });

  await test.step("complete, publish v1 and export it for CVAT: both shapes are written as drawn", async () => {
    await completeInUi(page, BATCH);
    await publishInUi(page, "v1");
    first = await exportInUi(page, "v1", /^cvat-images/i);

    const report = await expectReportAsDeclared(request, first, "cvat-images");
    expect(report.excluded_annotations).toBe(0);
    const shapes = cvatShapes(first);
    expect(shapes).toHaveLength(2);
    const ring = the(shapes, "polygon", "region", `${await contentHash(request, project, outlined)}.png`);
    expectPoints(cvatPoints(ring), REGION, "exported polygon");
    const path = the(shapes, "polyline", "lane", `${await contentHash(request, project, laned)}.png`);
    expectPoints(cvatPoints(path), LANE, "exported polyline");

    v1 = await releaseOf(request, project, "v1");
    expect(v1.asset_count).toBe(2);
    expect(v1.annotation_count).toBe(2);
    const manifest = await request.get(`/releases/${v1.id}/manifest`, { headers: headers() });
    expect(manifest.ok()).toBe(true);
    manifestBefore = await manifest.text();
  });

  await test.step("a correction adds a second polygon in the browser and publishes v2", async () => {
    const parent = (await json<{ items: { id: string; name: string }[] }>(
      await request.get(`/projects/${project}/batches`, { headers: headers() }),
      "GET batches",
    )).items.find((one) => one.name === BATCH);
    const correction = await json<{ id: string }>(
      await request.post(`/batches/${parent?.id}/corrections`, {
        headers: headers(),
        data: { name: CORRECTION, asset_ids: [outlined] },
      }),
      "POST corrections",
    );
    await json(await request.post(`/batches/${correction.id}/approve`, { headers: headers(), data: {} }), "approve");
    await json(await request.post(`/batches/${correction.id}/start`, { headers: headers() }), "start");
    const jobs = await json<{ items: { id: string }[] }>(
      await request.get(`/batches/${correction.id}/jobs`, { headers: headers() }),
      "GET jobs",
    );

    await page.goto(`./jobs/${jobs.items[0].id}?asset=${outlined}`);
    await expect(page.getByTestId("annotation-page")).toBeVisible();
    await expect(page.getByTestId("object-count")).toHaveText("1");
    const frame = await frameOf(page, ASSET);
    await clickShape(page, frame, "region", SECOND_REGION);
    await expect(page.getByTestId("object-count")).toHaveText("2");
    await saved(page);

    await completeInUi(page, CORRECTION, true);
    await publishInUi(page, "v2");
  });

  await test.step("v1's manifest, hash and export are byte for byte what they were", async () => {
    const before = v1 as unknown as Release;
    const again = await releaseOf(request, project, "v1");
    expect(again.manifest_hash).toBe(before.manifest_hash);
    expect(again.annotation_count).toBe(2);
    const manifest = await request.get(`/releases/${before.id}/manifest`, { headers: headers() });
    expect(await manifest.text()).toBe(manifestBefore);
    const verdict = await json<{ ok: boolean; manifest_intact: boolean }>(
      await request.get(`/releases/${before.id}/verify`, { headers: headers() }),
      "GET verify",
    );
    expect(verdict.ok).toBe(true);
    expect(verdict.manifest_intact).toBe(true);

    const v2 = await releaseOf(request, project, "v2");
    expect(v2.manifest_hash).not.toBe(before.manifest_hash);
    expect(v2.annotation_count).toBe(3);

    const repeated = await exportInUi(page, "v1", /^cvat-images/i);
    expect(zipEntry(repeated, "annotations.xml").equals(zipEntry(first, "annotations.xml"))).toBe(true);
    const later = cvatShapes(await exportInUi(page, "v2", /^cvat-images/i));
    expect(later.filter((one) => one.kind === "polygon")).toHaveLength(2);
  });
});

const MIXED_CLASSES: readonly ClassBody[] = [
  { name: "box", geometries: ["bbox"], color: "#38bdf8" },
  { name: "crate", geometries: ["obb"], color: "#f97316" },
  { name: "region", geometries: ["polygon"], color: "#22c55e" },
  { name: "lane", geometries: ["polyline"], color: "#eab308" },
  { name: "daytime", geometries: ["classification_tag"], color: "#a855f7" },
];
const MIXED = {
  box: { from: [20, 20] as Pt, to: [90, 80] as Pt },
  crate: { from: [190, 30] as Pt, to: [290, 80] as Pt },
  region: [
    [30, 140],
    [110, 140],
    [90, 220],
  ] as readonly Pt[],
  lane: [
    [300, 120],
    [230, 170],
    [180, 225],
  ] as readonly Pt[],
} as const;

function expectMixed(items: readonly Labelled[]): void {
  expect(items).toHaveLength(5);
  const box = byClass(items, "box").geometry;
  expect(box.type).toBe("bbox");
  expectNear(box["x"] as number, 20, "box x");
  expectNear(box["y"] as number, 20, "box y");
  expectNear(box["width"] as number, 70, "box width", 2 * COORDINATE_SLACK);
  expectNear(box["height"] as number, 60, "box height", 2 * COORDINATE_SLACK);
  const crate = byClass(items, "crate").geometry;
  expect(crate.type).toBe("obb");
  expectNear(crate["cx"] as number, 240, "crate cx");
  expectNear(crate["cy"] as number, 55, "crate cy");
  expectNear(crate["width"] as number, 100, "crate width", 2 * COORDINATE_SLACK);
  expectNear(crate["height"] as number, 50, "crate height", 2 * COORDINATE_SLACK);
  expectNear(crate["angle"] as number, 0, "crate angle", 0.01);
  expect(byClass(items, "region").geometry.type).toBe("polygon");
  expectPoints(byClass(items, "region").geometry["points"], MIXED.region, "region");
  expect(byClass(items, "lane").geometry.type).toBe("polyline");
  expectPoints(byClass(items, "lane").geometry["points"], MIXED.lane, "lane");
  expect(byClass(items, "daytime").geometry.type).toBe("classification_tag");
}

test("a mixed frame — box, rotated box, polygon, polyline and tag — saves, reloads and exports as each format declares", async ({
  page,
  request,
}) => {
  test.slow();
  const { job } = await seed(request, MIXED_CLASSES, 1);
  await page.goto(`./jobs/${job}`);
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  const asset = await assetOf(page);

  await test.step("draw every drawable geometry and assign the tag", async () => {
    const frame = await frameOf(page, ASSET);
    await dragShape(page, frame, "box", MIXED.box.from, MIXED.box.to);
    await expect(page.getByTestId("object-count")).toHaveText("1");
    await dragShape(page, frame, "crate", MIXED.crate.from, MIXED.crate.to);
    await expect(page.getByTestId("object-count")).toHaveText("2");
    await clickShape(page, frame, "region", MIXED.region);
    await expect(page.getByTestId("object-count")).toHaveText("3");
    await clickShape(page, frame, "lane", MIXED.lane);
    await expect(page.getByTestId("object-count")).toHaveText("4");
    await openTags(page);
    await page.getByTestId("tag-chip-daytime").click();
    await expect(page.getByTestId("tag-chip-daytime")).toHaveAttribute("data-active", "true");
    await closeTags(page);
    await saved(page);
    expectMixed(await stored<Labelled>(request, job, asset));
  });

  await test.step("a reload brings every one of them back from the server", async () => {
    await reloaded(page);
    await expect(page.getByTestId("object-count")).toHaveText("4");
    await openTags(page);
    await expect(page.getByTestId("tag-count")).toHaveText("1 assigned");
    await expect(page.getByTestId("tag-chip-daytime")).toHaveAttribute("data-active", "true");
    await closeTags(page);
    const layer = page.getByTestId("annotation-layer");
    await expect(layer.locator("[data-obb-angle]")).toHaveCount(1);
    // The rotated box is drawn as a `<polygon>` too, so the outline is the second one.
    await expect(layer.locator("[data-annotation-id] polygon")).toHaveCount(2);
    await expect(layer.locator("[data-annotation-id] polyline")).toHaveCount(1);
    expectMixed(await stored<Labelled>(request, job, asset));
  });

  await test.step("released, the CVAT export writes all five and its report says so", async () => {
    await completeInUi(page, BATCH);
    await publishInUi(page, TAG);
    const archive = await exportInUi(page, TAG, /^cvat-images/i);
    const report = await expectReportAsDeclared(request, archive, "cvat-images");
    expect(report.classes.map((row) => row.geometry).sort()).toEqual(
      ["bbox", "classification_tag", "obb", "polygon", "polyline"],
    );

    const shapes = cvatShapes(archive);
    expect(shapes).toHaveLength(5);
    const box = the(shapes, "box", "box").attrs;
    expectNear(Number(box["xtl"]), 20, "cvat box xtl");
    expectNear(Number(box["ytl"]), 20, "cvat box ytl");
    expectNear(Number(box["xbr"]), 90, "cvat box xbr");
    expectNear(Number(box["ybr"]), 80, "cvat box ybr");
    const crate = the(shapes, "box", "crate").attrs;
    expectNear(Number(crate["xtl"]), 190, "cvat crate xtl");
    expectNear(Number(crate["ybr"]), 80, "cvat crate ybr");
    expectNear(Number(crate["rotation"] ?? 0), 0, "cvat crate rotation", 0.5);
    expectPoints(cvatPoints(the(shapes, "polygon", "region")), MIXED.region, "cvat polygon");
    expectPoints(cvatPoints(the(shapes, "polyline", "lane")), MIXED.lane, "cvat polyline");
    the(shapes, "tag", "daytime");
  });

  await test.step("the COCO export keeps the box and the polygon, and its report names the three it drops", async () => {
    const archive = await exportInUi(page, TAG, /^coco(?![\w-])/i, "would be dropped");
    const report = await expectReportAsDeclared(request, archive, "coco");
    expect(report.excluded_annotations).toBe(3);
    expect(
      report.classes.filter((row) => row.status === "dropped").map((row) => row.geometry).sort(),
    ).toEqual(["classification_tag", "obb", "polyline"]);

    const coco = JSON.parse(zipEntry(archive, "annotations/instances_train.json").toString("utf8")) as {
      categories: { id: number; name: string }[];
      annotations: { category_id: number; bbox: number[]; segmentation: number[][] }[];
    };
    const names = new Map(coco.categories.map((one) => [one.id, one.name]));
    const written = new Map(coco.annotations.map((one) => [names.get(one.category_id), one]));
    expect([...written.keys()].sort()).toEqual(["box", "region"]);
    const bbox = written.get("box")?.bbox ?? [];
    [20, 20, 70, 60].forEach((value, at) => expectNear(bbox[at], value, `coco bbox ${at}`, 2 * COORDINATE_SLACK));
    const ring = written.get("region")?.segmentation[0] ?? [];
    expectPoints(
      ring.flatMap((value, at) => (at % 2 === 0 ? [[value, ring[at + 1]] as Pt] : [])),
      MIXED.region,
      "coco polygon",
    );
  });
});

test("a frame reviewed as empty is released as a negative, and a skipped one is not released at all", async ({
  page,
  request,
}) => {
  test.slow();
  const { project, job, batch } = await seed(request, [{ name: "crate", geometries: ["bbox"], color: "#38bdf8" }], 3);
  await page.goto(`./jobs/${job}`);
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  let labelled = "";
  let skipped = "";
  let empty = "";

  await test.step("label the first frame", async () => {
    labelled = await assetOf(page);
    const frame = await frameOf(page, ASSET);
    await dragShape(page, frame, "crate", [40, 40], [120, 100]);
    await expect(page.getByTestId("object-count")).toHaveText("1");
    await saved(page);
    await page.getByTestId("next-asset").click();
    await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 3");
  });

  await test.step("exclude the second, and the browser says it will not reach the dataset", async () => {
    skipped = await assetOf(page);
    // There is no Skip beside the picture: a frame is excluded from the job's review, on
    // its tile, and the move leaves the person on the frame it was made on.
    await openReview(page);
    await reviewTile(page, skipped).getByTestId("review-skip").click();
    await expect.poll(async () => (await progress(request, job))["skipped"]).toBe(1);
    await closeReview(page);
    await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 3");
    await expect(page.getByTestId("asset-progress")).toHaveAttribute("data-progress", "skipped");
    await expect(page.getByTestId("skipped-notice")).toContainText("is excluded");
    await expect(page.getByTestId("skipped-notice")).toContainText("will not reach the dataset");
    await expect(page.getByTestId("unskip")).toHaveText("Include again");
    await page.getByTestId("next-asset").click();
    await expect(page.getByTestId("asset-position")).toContainText("Frame 3 of 3");
  });

  await test.step("the third is reviewed and holds nothing: annotated, empty, and not skipped", async () => {
    empty = await assetOf(page);
    await expect(page.getByTestId("asset-progress")).toHaveAttribute("data-progress", "unannotated");
    await expect(page.getByTestId("object-count")).toHaveText("0");
    // The annotator has no control that records "reviewed, nothing here" (#1313): its frame verbs
    // are Exclude (in the review) and the review moves, and none of them reaches `unannotated -> annotated`. The
    // kernel's mark is the only door, so the decision is recorded through it.
    const marked = await request.put(`/jobs/${job}/assets/${empty}/progress`, {
      headers: headers(),
      data: { progress: "annotated" },
    });
    expect(marked.ok(), `PUT progress answered ${marked.status()}`).toBe(true);

    await reloaded(page);
    await expect(page.getByTestId("asset-position")).toContainText("Frame 3 of 3");
    await expect(page.getByTestId("asset-progress")).toHaveAttribute("data-progress", "annotated");
    await expect(page.getByTestId("object-count")).toHaveText("0");
    await expect(page.getByTestId("skipped-notice")).toHaveCount(0);
    await page.getByTestId("prev-asset").click();
    await expect(page.getByTestId("asset-progress")).toHaveAttribute("data-progress", "skipped");
    await expect(page.getByTestId("skipped-notice")).toBeVisible();
  });

  await test.step("completed and released, the empty frame is a member with no labels and the skipped one is absent", async () => {
    // "In dataset" is only shown once every asset is promoted, and the skipped one never is.
    await completeInUi(page, BATCH, false, "Completed");
    await expect
      .poll(async () =>
        (await json<{ promoted_asset_count: number }>(
          await request.get(`/batches/${batch}`, { headers: headers() }),
          "GET batch",
        )).promoted_asset_count,
      )
      .toBe(2);
    await publishInUi(page, TAG);
    const release = await releaseOf(request, project, TAG);
    expect(release.asset_count).toBe(2);
    expect(release.annotation_count).toBe(1);
    const manifest = await json<Manifest>(
      await request.get(`/releases/${release.id}/manifest`, { headers: headers() }),
      "GET manifest",
    );
    const members = new Map(manifest.assets.map((one) => [one.asset_id, one.annotations.length]));
    expect(members.get(labelled)).toBe(1);
    expect(members.get(empty)).toBe(0);
    expect(members.has(skipped)).toBe(false);
  });

  await test.step("the YOLO11 export writes the empty frame as an empty label file and leaves the skipped one out", async () => {
    // One human box and an empty frame: nothing YOLO11 would lose, so it does not ask.
    const archive = await exportInUi(page, TAG, /^YOLO11(?![\w-])/i, undefined, false);
    const labels = [...zipEntries(archive).keys()].filter((name) => /^labels\/.+\.txt$/.test(name));
    expect(labels).toHaveLength(2);
    const hashOf = async (asset: string): Promise<string> => contentHash(request, project, asset);
    const fileOf = (hash: string): string | undefined => labels.find((name) => name.endsWith(`/${hash}.txt`));
    const emptyFile = fileOf(await hashOf(empty));
    const labelledFile = fileOf(await hashOf(labelled));
    expect(emptyFile).toBeDefined();
    expect(labelledFile).toBeDefined();
    expect(fileOf(await hashOf(skipped))).toBeUndefined();
    expect(zipEntry(archive, emptyFile as string).toString("utf8").trim()).toBe("");
    expect(zipEntry(archive, labelledFile as string).toString("utf8").trim().split("\n")).toHaveLength(1);
  });
});

async function batchPin(request: APIRequestContext, batch: string): Promise<number> {
  return (await json<{ schema_version: number }>(
    await request.get(`/batches/${batch}`, { headers: headers() }),
    "GET batch",
  )).schema_version;
}

async function openClass(page: Page, slot: number): Promise<void> {
  await page.getByTestId(`class-card-${slot}`).click();
  await expect(page.getByTestId("class-sheet")).toBeVisible();
}

test("schema versions published from the browser: a labelled class cannot be removed, a widening moves the pin, a narrowing does not and the release catches it", async ({
  page,
  request,
}) => {
  test.slow();
  const { project, job, batch } = await seed(
    request,
    [
      { name: "crate", geometries: ["bbox"], color: "#38bdf8" },
      { name: "spare", geometries: ["bbox"], color: "#f97316" },
    ],
    2,
  );
  let first = "";
  let second = "";

  await test.step("a box under version 1", async () => {
    await page.goto(`./jobs/${job}`);
    await expect(page.getByTestId("annotation-page")).toBeVisible();
    await expectPinnedSchema(page, 1);
    first = await assetOf(page);
    const frame = await frameOf(page, ASSET);
    await dragShape(page, frame, "crate", [40, 40], [120, 100]);
    await saved(page);
    const [early] = await stored<Labelled>(request, job, first);
    expect(early.schema_version).toBe(1);
  });

  await test.step("the class carrying it cannot be removed, and nothing is published", async () => {
    await openProject(page, PROJECT, "schema");
    await expect(page.getByTestId("schema-editor")).toBeVisible();
    await openClass(page, 0);
    await page.getByTestId("remove-class-0").click();
    const refusal = page.getByTestId("orphan-dialog");
    await expect(refusal).toContainText("“crate” can’t be removed yet");
    await expect(refusal).toContainText("There is no override for this one.");
    await refusal.getByTestId("orphan-close").click();
    await expect(refusal).toHaveCount(0);
    await expect(page.getByTestId("class-sheet")).toBeVisible();
    await page.getByTestId("class-dialog-cancel").click();
    await expect(page.getByTestId("class-sheet")).toHaveCount(0);
    await expect(page.getByTestId("class-list")).toContainText("crate");
    expect(await batchPin(request, batch)).toBe(1);
  });

  await test.step("adding a class publishes version 2 and moves the open batch onto it", async () => {
    await page.getByTestId("add-class").click();
    await page.getByTestId("class-name-2").fill("pallet");
    await page.getByTestId("class-sheet-done").click();
    await expect(page.getByTestId("class-sheet")).toHaveCount(0);
    await page.getByTestId("save-schema").click();
    await expect(page.getByTestId("open-history")).toHaveAttribute("aria-label", /version 2/);
    await expect.poll(() => batchPin(request, batch)).toBe(2);
  });

  await test.step("the new class is drawable, and each label keeps the version it was judged against", async () => {
    await page.goto(`./jobs/${job}?asset=${first}`);
    await expect(page.getByTestId("annotation-page")).toBeVisible();
    await expectPinnedSchema(page, 2);
    await expect(page.getByTestId("object-count")).toHaveText("1");
    await page.getByTestId("next-asset").click();
    await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");
    second = await assetOf(page);
    const frame = await frameOf(page, ASSET);
    await dragShape(page, frame, "pallet", [150, 60], [260, 160]);
    await saved(page);

    const [late] = await stored<Labelled>(request, job, second);
    expect(late.label_class).toBe("pallet");
    expect(late.schema_version).toBe(2);
    const [early] = await stored<Labelled>(request, job, first);
    expect(early.schema_version).toBe(1);
  });

  await test.step("removing an unused class publishes version 3 and leaves the open batch on 2", async () => {
    await openProject(page, PROJECT, "schema");
    await expect(page.getByTestId("schema-editor")).toBeVisible();
    await openClass(page, 1);
    await page.getByTestId("remove-class-1").click();
    await expect(page.getByTestId("class-sheet")).toHaveCount(0);
    await expect(page.getByTestId("class-list")).toContainText("Removed");
    await page.getByTestId("save-schema").click();
    await expect(page.getByTestId("destructive-dialog")).toBeVisible();
    await page.getByTestId("allow-destructive").click();
    await expect(page.getByTestId("open-history")).toHaveAttribute("aria-label", /version 3/);
    expect(await batchPin(request, batch)).toBe(2);
  });

  await test.step("the batch still offers the removed class, and a label written with it is stored under 2", async () => {
    await page.goto(`./jobs/${job}?asset=${second}`);
    await expect(page.getByTestId("annotation-page")).toBeVisible();
    // Pinned to 2 with 3 active: the footer says the project has moved on. Asserted
    // as such, because "not behind" only ever held while the active version was
    // still loading.
    await expectPinnedSchema(page, 2, { behind: true });
    const frame = await frameOf(page, ASSET);
    await dragShape(page, frame, "spare", [20, 160], [80, 220]);
    await expect(page.getByTestId("object-count")).toHaveText("2");
    await saved(page);
    const written = byClass(await stored<Labelled>(request, job, second), "spare");
    expect(written.schema_version).toBe(2);
  });

  await test.step("the release refuses, naming the class the active version no longer has", async () => {
    await completeInUi(page, BATCH);
    await putAwayPanel(page);
    await openProject(page, PROJECT, "dataset");
    await page.getByTestId("publish-release").click();
    await page.getByTestId("release-tag").fill(TAG);
    await page.getByTestId("publish-submit").click();
    await expect(page.getByTestId("publish-blockers")).toContainText("spare");
    const dataset = await json<{ id: string }>(
      await request.get(`/projects/${project}/dataset`, { headers: headers() }),
      "GET dataset",
    );
    const releases = await json<{ items: unknown[] }>(
      await request.get(`/datasets/${dataset.id}/releases`, { headers: headers() }),
      "GET releases",
    );
    expect(releases.items).toHaveLength(0);
  });
});

/** Zoom in over `at` until the frame is at least `factor` times its fitted size. */
async function zoomIn(page: Page, at: Point, fitted: number, factor: number): Promise<Frame> {
  for (let notch = 0; notch < 12; notch += 1) {
    const frame = await frameOf(page, ASSET);
    if (frame.zoom >= fitted * factor) return frame;
    await zoomWheel(page, at, -100);
  }
  const frame = await frameOf(page, ASSET);
  expect(frame.zoom, "zoomed in").toBeGreaterThanOrEqual(fitted * factor);
  return frame;
}

/** A pan is any non-primary drag. */
async function pan(page: Page, by: Point): Promise<Frame> {
  const pane = await page.getByTestId("annotator-pane").boundingBox();
  if (pane === null) throw new Error("annotator-pane has no bounding box");
  const from = { x: pane.x + pane.width / 2, y: pane.y + pane.height / 2 };
  await drag(page, from, { x: from.x + by.x, y: from.y + by.y }, "right");
  return frameOf(page, ASSET);
}

async function expectInPane(page: Page, frame: Frame, points: readonly Pt[]): Promise<void> {
  const pane = await page.getByTestId("annotator-pane").boundingBox();
  if (pane === null) throw new Error("annotator-pane has no bounding box");
  for (const [x, y] of points) {
    const at = frame.at(x, y);
    expect(at.x > pane.x && at.x < pane.x + pane.width && at.y > pane.y && at.y < pane.y + pane.height, `(${x}, ${y}) on screen`).toBe(true);
  }
}

const ZOOMED = { cx: 110, cy: 90, width: 60, height: 40 } as const;
const MOVE: Pt = [30, 20];
const ZOOMED_LANE: readonly Pt[] = [
  [180, 180],
  [200, 140],
  [230, 100],
];
const BENT: Pt = [215, 150];

test("zoomed and panned, a rotated box and a polyline are drawn and edited at their true pixel coordinates", async ({
  page,
  request,
}) => {
  test.slow();
  const { job } = await seed(
    request,
    [
      { name: "crate", geometries: ["obb"], color: "#38bdf8" },
      { name: "lane", geometries: ["polyline"], color: "#eab308" },
    ],
    1,
  );
  await page.goto(`./jobs/${job}`);
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  const asset = await assetOf(page);
  const fitted = (await frameOf(page, ASSET)).zoom;

  const expectStored = async (): Promise<void> => {
    const items = await stored<Labelled>(request, job, asset);
    expect(items).toHaveLength(2);
    const crate = byClass(items, "crate").geometry;
    expectNear(crate["cx"] as number, ZOOMED.cx + MOVE[0], "moved cx");
    expectNear(crate["cy"] as number, ZOOMED.cy + MOVE[1], "moved cy");
    expectNear(crate["width"] as number, ZOOMED.width, "width");
    expectNear(crate["height"] as number, ZOOMED.height, "height");
    expectNear(crate["angle"] as number, 0, "angle", 0.01);
    expectPoints(byClass(items, "lane").geometry["points"], [ZOOMED_LANE[0], BENT, ZOOMED_LANE[2]], "bent lane");
  };

  await test.step("zoom in and pan, then draw a rotated box", async () => {
    await zoomIn(page, (await frameOf(page, ASSET)).at(ZOOMED.cx, ZOOMED.cy), fitted, 1.6);
    const frame = await pan(page, { x: 60, y: 40 });
    const corners: Pt[] = [
      [ZOOMED.cx - ZOOMED.width / 2, ZOOMED.cy - ZOOMED.height / 2],
      [ZOOMED.cx + ZOOMED.width / 2, ZOOMED.cy + ZOOMED.height / 2],
    ];
    await expectInPane(page, frame, [...corners, [ZOOMED.cx + MOVE[0], ZOOMED.cy + MOVE[1]]]);
    await dragShape(page, frame, "crate", corners[0], corners[1]);
    await expect(page.getByTestId("object-count")).toHaveText("1");
  });

  await test.step("pan again and move the box by dragging its body", async () => {
    const frame = await pan(page, { x: -40, y: -30 });
    await expectInPane(page, frame, [[ZOOMED.cx, ZOOMED.cy], [ZOOMED.cx + MOVE[0], ZOOMED.cy + MOVE[1]]]);
    await focusCanvas(page);
    await page.keyboard.press("v");
    await drag(page, frame.at(ZOOMED.cx, ZOOMED.cy), frame.at(ZOOMED.cx + MOVE[0], ZOOMED.cy + MOVE[1]));
    await expect(page.getByTestId("object-count")).toHaveText("1");
  });

  await test.step("pan to the lane's corner, draw it, and drag its middle point", async () => {
    let frame = await pan(page, { x: -160, y: -80 });
    await expectInPane(page, frame, [...ZOOMED_LANE, BENT]);
    await clickShape(page, frame, "lane", ZOOMED_LANE);
    await expect(page.getByTestId("object-count")).toHaveText("2");
    frame = await frameOf(page, ASSET);
    await focusCanvas(page);
    await page.keyboard.press("v");
    await expect(vertices(page)).toHaveCount(ZOOMED_LANE.length);
    await drag(page, frame.at(...ZOOMED_LANE[1]), frame.at(...BENT));
    await saved(page);
    await expectStored();
  });

  await test.step("a reload, at the fitted zoom, shows the same stored coordinates", async () => {
    await reloaded(page);
    await expect(page.getByTestId("object-count")).toHaveText("2");
    await expect(page.getByTestId("annotation-layer").locator("[data-obb-angle]")).toHaveCount(1);
    await expect(page.locator("[data-annotation-id] polyline")).toHaveCount(1);
    await expectStored();
  });
});

const BOXES: readonly ClassBody[] = [
  { name: "crate", geometries: ["bbox"], color: "#38bdf8" },
  { name: "pallet", geometries: ["bbox"], color: "#f97316" },
];

const BOX = { x: 40, y: 40, width: 100, height: 80 } as const;

interface Boxed {
  readonly label_class: string;
  readonly geometry: { readonly type: string; readonly x: number; readonly y: number; readonly width: number; readonly height: number };
}

interface Refusal {
  readonly status: number;
  readonly code: string;
  readonly message: string;
}

async function refusal(response: Awaited<ReturnType<APIRequestContext["get"]>>): Promise<Refusal> {
  const body = (await response.json()) as { code: string; message: string };
  return { status: response.status(), code: body.code, message: body.message };
}

function boxPayload(asset: string, label_class: string, geometry: Record<string, unknown> = { type: "bbox", ...BOX }) {
  return { asset_id: asset, label_class, geometry, attributes: {}, provenance: "human" };
}

async function drawBoxAt(page: Page, frame: Frame, className: string, at: { x: number; y: number; width: number; height: number } = BOX): Promise<void> {
  await page.getByTestId(`class-row-${className}-name`).click();
  await expect(page.getByTestId(`class-row-${className}`)).toHaveAttribute("data-selected", "true");
  await focusCanvas(page);
  await drag(page, frame.at(at.x, at.y), frame.at(at.x + at.width, at.y + at.height));
}

function hasVisibleFocus(style: { boxShadow: string; outlineStyle: string; outlineWidth: string; line: string | null }): boolean {
  // A window splitter shows focus by colouring the line it draws, which is transparent at rest.
  if (style.line !== null) return style.line !== "rgba(0, 0, 0, 0)";
  const outlined = style.outlineStyle !== "none" && style.outlineWidth !== "0px";
  return outlined || / 0px 0px 0px [1-9]\d*px/.test(style.boxShadow);
}

test("keyboard-only: a class is chosen, a shape pasted, deleted, undone, redone, reclassed and the frame left, with focus visible and never trapped", async ({
  page,
  request,
}) => {
  test.slow();
  const { job } = await seed(request, BOXES);
  await page.goto(`./jobs/${job}`);
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  const first = await assetOf(page);
  const frame = await frameOf(page, ASSET);
  const total = page.getByTestId("object-count");

  await test.step("digits choose the class and v the select tool", async () => {
    await focusCanvas(page);
    for (const [key, active, idle] of [
      ["2", "pallet", "crate"],
      ["1", "crate", "pallet"],
    ] as const) {
      await page.keyboard.press(key);
      await expect(page.getByTestId(`class-row-${active}`)).toHaveAttribute("data-selected", "true");
      await expect(page.getByTestId(`class-row-${idle}`)).not.toHaveAttribute("data-selected", "true");
    }
    await page.keyboard.press("v");
    await expect(page.getByTestId("class-row-crate")).not.toHaveAttribute("data-selected", "true");
  });

  await test.step("a first shape needs the pointer; copy and paste then make the second from the keyboard", async () => {
    await page.keyboard.press("2");
    await expect(page.getByTestId("class-row-pallet")).toHaveAttribute("data-selected", "true");
    await drag(page, frame.at(BOX.x, BOX.y), frame.at(BOX.x + BOX.width, BOX.y + BOX.height));
    await expect(total).toHaveText("1");
    await page.keyboard.press("v");
    await page.keyboard.press("ControlOrMeta+c");
    await page.keyboard.press("ControlOrMeta+v");
    await expect(total).toHaveText("2");
    await saved(page);

    const rows = await stored<Boxed>(request, job, first);
    expect(rows.map((row) => row.label_class)).toEqual(["pallet", "pallet"]);
    expect(rows[0].geometry.x).toBeCloseTo(BOX.x, 0);
    expect(rows[1].geometry.x).toBeGreaterThan(rows[0].geometry.x + 5);
    expect(rows[1].geometry.width).toBeCloseTo(rows[0].geometry.width, 0);
  });

  await test.step("Delete, undo and redo act on the selection and the stored state follows the save", async () => {
    await focusCanvas(page);
    await page.keyboard.press("Delete");
    await expect(total).toHaveText("1");
    await page.keyboard.press("ControlOrMeta+z");
    await expect(total).toHaveText("2");
    await page.keyboard.press("ControlOrMeta+Shift+z");
    await expect(total).toHaveText("1");
    expect(await stored(request, job, first)).toHaveLength(2);
    await saved(page);
    const [kept] = await stored<Boxed>(request, job, first);
    expect(await stored(request, job, first)).toHaveLength(1);
    expect(kept.geometry.x).toBeCloseTo(BOX.x, 0);
  });

  await test.step("the class of a drawn object is changed from the keyboard", async () => {
    // The row's ⋯ opens its menu; Class ▸ opens on → and the class is an item in it.
    await page.getByTestId("object-menu-0").focus();
    await page.keyboard.press("Enter");
    await page.getByTestId("object-reclass-0").focus();
    await page.keyboard.press("ArrowRight");
    await page.getByRole("menuitem", { name: /crate/ }).first().focus();
    await page.keyboard.press("Enter");
    await expect(page.getByTestId("object-class-0")).toContainText("crate");
    await expect(page.getByRole("menu")).toHaveCount(0);
    await expect(page.getByTestId("object-menu-0")).toBeFocused();
    await saved(page);
    expect((await stored<Boxed>(request, job, first)).map((row) => row.label_class)).toEqual(["crate"]);
  });

  await test.step("→ moves to the next frame, saving first, and the previous one is reached by focusing its button", async () => {
    // Enter used to be the key for this and does nothing with nothing drawn now: the
    // stepping key is the arrow, and the dock's `›` and `‹` are the same save-first move.
    await focusCanvas(page);
    await page.keyboard.press("Enter");
    await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 3");
    await page.keyboard.press("ArrowRight");
    await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 3");
    await page.getByTestId("prev-asset").focus();
    await page.keyboard.press("Enter");
    await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 3");
    await expect(total).toHaveText("1");
  });

  await test.step("Tab leaves the canvas, reaches the frame controls and every stop shows where focus is", async () => {
    await focusCanvas(page);
    const reached = new Set<string>();
    const bare: string[] = [];
    let cycled = false;
    for (let stop = 0; stop < 120 && !cycled; stop++) {
      await page.keyboard.press("Tab");
      const sample = () =>
        page.evaluate(() => {
          const element = document.activeElement as HTMLElement;
          // A filter field draws its ring on the label around it (`focus-within`), the one
          // pattern where the focused element is not the one that shows the indicator.
          const ringed = element.matches("input") ? (element.closest("label") ?? element) : element;
          const style = getComputedStyle(ringed);
          return {
            id: element.getAttribute("data-testid") ?? "",
            body: element === document.body,
            visible: element.matches(":focus-visible"),
            boxShadow: style.boxShadow,
            outlineStyle: style.outlineStyle,
            outlineWidth: style.outlineWidth,
            line:
              element.getAttribute("role") === "separator" && element.firstElementChild !== null
                ? getComputedStyle(element.firstElementChild).backgroundColor
                : null,
          };
        });
      let focused = await sample();
      for (let wait = 0; wait < 10 && !focused.body && !hasVisibleFocus(focused); wait++) {
        await page.waitForTimeout(60);
        focused = await sample();
      }
      if (focused.body) continue;
      if (focused.id === "annotator-root") {
        expect(reached.size, "the first Tab left the canvas").toBeGreaterThan(0);
        cycled = true;
        continue;
      }
      expect(focused.visible).toBe(true);
      if (!hasVisibleFocus(focused)) bare.push(`${focused.id} ${focused.boxShadow} | ${focused.outlineStyle} ${focused.outlineWidth}`);
      reached.add(focused.id);
    }
    expect(bare, "stops that show no focus indicator").toEqual([]);
    expect(cycled, "Tab came back round to the canvas").toBe(true);
    expect([...reached]).toEqual(
      expect.arrayContaining(["class-row-crate", "object-menu-0", "tool-undo", "open-gallery", "next-asset"]),
    );

    await page.keyboard.press("Shift+Tab");
    await expect(page.getByTestId("annotator-root")).not.toBeFocused();
  });
});

test("destructive moves as they stand: a shape and an exclusion are instant and undoable, no asset can be removed here, a batch delete asks", async ({
  page,
  request,
}) => {
  test.slow();
  const { project, job, batch } = await seed(request, BOXES);
  await page.goto(`./jobs/${job}`);
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  const first = await assetOf(page);
  const frame = await frameOf(page, ASSET);
  const total = page.getByTestId("object-count");

  await test.step("the trash on an object deletes at once, with no dialog, and undo brings it back", async () => {
    await drawBoxAt(page, frame, "crate");
    await drawBoxAt(page, frame, "pallet", { x: 180, y: 40, width: 100, height: 80 });
    await expect(total).toHaveText("2");
    await saved(page);
    expect(await stored(request, job, first)).toHaveLength(2);

    await page.getByTestId("object-menu-0").click();
    await page.getByTestId("object-delete-0").click();
    await expect(total).toHaveText("1");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(page.getByRole("alertdialog")).toHaveCount(0);
    await expect(page.getByTestId("tool-undo")).not.toHaveAttribute("aria-disabled", "true");

    await page.getByTestId("tool-undo").click();
    await expect(total).toHaveText("2");
    expect(await stored(request, job, first)).toHaveLength(2);

    await page.getByTestId("object-menu-0").click();
    await page.getByTestId("object-delete-0").click();
    await expect(total).toHaveText("1");
    await saved(page);
    expect((await stored<Boxed>(request, job, first)).map((row) => row.label_class)).toEqual(["pallet"]);
    await page.reload();
    await expect(total).toHaveText("1");
  });

  await test.step("excluding a frame is instant, asks nothing, and Include again puts it back", async () => {
    // Excluded from the review, on the frame's tile. The review is the only dialog there is:
    // the move itself asks for no confirmation, and it stays on the frame it was made on.
    await openReview(page);
    // The review opens on the frames that still need a decision, and this one is labelled
    // and settled, so it is shown under All.
    await page.getByTestId("review-filter-all").click();
    await reviewTile(page, first).getByTestId("review-skip").click();
    await expect(page.locator('[role="dialog"]:not([data-testid="job-review"])')).toHaveCount(0);
    await expect(page.getByRole("alertdialog")).toHaveCount(0);
    await expect.poll(async () => (await progress(request, job))["skipped"]).toBe(1);
    await closeReview(page);
    await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 3");
    await expect(page.getByTestId("skipped-notice")).toContainText("is excluded");
    await page.getByTestId("unskip").click();
    await expect.poll(async () => (await progress(request, job))["skipped"]).toBe(0);
  });

  await test.step("no control on the frame removes an asset, and the kernel refuses it once the batch is approved", async () => {
    // An object's delete is an entry in its row's menu, and it removes the object —
    // nothing on the frame, at rest or in that menu, removes the asset.
    const buttons = await page.getByRole("button", { name: /remove|delete|discard/i }).evaluateAll((all) =>
      all.map((one) => one.getAttribute("aria-label") ?? one.textContent ?? ""),
    );
    expect(buttons).toEqual([]);
    await page.getByTestId("object-menu-0").click();
    // `evaluateAll` reads whatever is in the DOM at that instant and does not wait, so
    // the menu must be up first — otherwise a slow open reads as an empty menu.
    await expect(page.getByTestId("object-delete-0")).toBeVisible();
    const entries = await page.getByRole("menuitem").evaluateAll((all) => all.map((one) => one.textContent ?? ""));
    expect(entries.filter((name) => /remove|delete|discard/i.test(name))).toEqual([expect.stringMatching(/^Delete/)]);
    await page.keyboard.press("Escape");

    const refused = await refusal(
      await request.delete(`/batches/${batch}/assets`, { headers: headers(), params: { id: first } }),
    );
    expect(refused).toMatchObject({ status: 409, code: "BATCH_NOT_EDITABLE" });
    const members = await json<{ total: number }>(
      await request.get(`/batches/${batch}/assets`, { headers: headers() }),
      "GET batch assets",
    );
    expect(members.total).toBe(3);
  });

  await test.step("a batch delete is refused without confirm, cancelled in the dialog, and confirmed deletes the images and their labels", async () => {
    const noConfirm = await refusal(await request.delete(`/batches/${batch}`, { headers: headers() }));
    expect(noConfirm).toMatchObject({ status: 409, code: "CONFIRMATION_REQUIRED" });

    await page.getByTestId("back").click();
    await expect(page.getByTestId("annotation-page")).toHaveCount(0);
    await openBatch(page, PROJECT, BATCH);
    await page.getByTestId(`delete-batch-${BATCH}`).click();
    const dialog = page.getByTestId("delete-batch-dialog");
    await expect(dialog).toContainText("permanently deletes 3 images and their 1 annotation.");
    await dialog.getByRole("button", { name: "Cancel" }).click();
    await expect(dialog).toHaveCount(0);
    expect((await request.get(`/batches/${batch}`, { headers: headers() })).status()).toBe(200);
    expect(await stored(request, job, first)).toHaveLength(1);

    await page.getByTestId(`delete-batch-${BATCH}`).click();
    await page.getByTestId("delete-batch-submit").click();
    await expect(dialog).toHaveCount(0);
    await expect.poll(async () => (await request.get(`/batches/${batch}`, { headers: headers() })).status()).toBe(404);
    const stats = await json<{ asset_count: number; annotation_count: number }>(
      await request.get(`/projects/${project}/stats`, { headers: headers() }),
      "GET stats",
    );
    expect(stats).toMatchObject({ asset_count: 0, annotation_count: 0 });
  });
});

test("a refused save and a closed batch: the user is told, nothing stored changes, and the API gives the same kernel answer", async ({
  page,
  request,
}) => {
  test.slow();
  const { job, batch } = await seed(request, BOXES);
  await page.goto(`./jobs/${job}`);
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  const first = await assetOf(page);
  const frame = await frameOf(page, ASSET);
  const total = page.getByTestId("object-count");

  await test.step("the kernel refuses what the pinned schema does not describe, and the UI offers no way to draw it", async () => {
    await expect(page.getByTestId("tool-polygon")).toHaveCount(0);
    await expect(page.getByTestId("tool-obb")).toHaveCount(0);

    const unknownClass = await refusal(
      await request.post(`/jobs/${job}/annotations`, { headers: headers(), data: [boxPayload(first, "ghost")] }),
    );
    expect(unknownClass).toMatchObject({ status: 422, code: "LABEL_CLASS_NOT_IN_SCHEMA" });
    const wrongShape = await refusal(
      await request.post(`/jobs/${job}/annotations`, {
        headers: headers(),
        data: [boxPayload(first, "crate", { type: "polygon", points: [[10, 10], [60, 10], [30, 60]] })],
      }),
    );
    expect(wrongShape).toMatchObject({ status: 422, code: "DISALLOWED_GEOMETRY" });
    expect(await stored(request, job, first)).toHaveLength(0);
  });

  await test.step("a frame settled elsewhere refuses the open editor's save and keeps the stored truth", async () => {
    await drawBoxAt(page, frame, "crate");
    await expect(total).toHaveText("1");
    await saved(page);

    const settled = await request.put(`/jobs/${job}/assets/${first}/progress`, {
      headers: headers(),
      data: { progress: "review_pending" },
    });
    expect(settled.status()).toBe(200);

    await drawBoxAt(page, frame, "pallet", { x: 180, y: 40, width: 100, height: 80 });
    await saveNow(page);
    const shown = page.getByTestId("save-refusal");
    await expect(shown).toBeVisible();
    await expect(page.getByTestId("save-state")).toContainText("Not saved");
    await expect(shown).not.toContainText("ASSET_NOT_WRITABLE");

    const same = await refusal(
      await request.post(`/jobs/${job}/annotations`, {
        headers: headers(),
        data: [boxPayload(first, "pallet", { type: "bbox", x: 180, y: 40, width: 100, height: 80 })],
      }),
    );
    expect(same).toMatchObject({ status: 409, code: "ASSET_NOT_WRITABLE" });
    await expect(shown).toHaveAttribute("title", same.code);

    expect((await stored<Boxed>(request, job, first)).map((row) => row.label_class)).toEqual(["crate"]);
    await page.reload();
    await expect(page.getByTestId("annotation-page")).toBeVisible();
    await expect(total).toHaveText("1");
    await expect(page.getByTestId("readonly-banner")).toBeVisible();
  });

  await test.step("a completed batch opens read-only: nothing can be drawn or deleted, and the API refuses with one code", async () => {
    for (const asset of (await json<{ items: { id: string }[] }>(
      await request.get(`/batches/${batch}/assets`, { headers: headers() }),
      "GET batch assets",
    )).items) {
      if (asset.id === first) continue;
      expect((await request.put(`/jobs/${job}/assets/${asset.id}/progress`, { headers: headers(), data: { progress: "skipped" } })).status()).toBe(200);
    }
    expect((await request.put(`/jobs/${job}/assets/${first}/progress`, { headers: headers(), data: { progress: "annotated" } })).status()).toBe(200);
    await json(await request.post(`/batches/${batch}/finish`, { headers: headers() }), "finish");

    await page.reload();
    await expect(page.getByTestId("annotation-page")).toBeVisible();
    const banner = page.getByTestId("readonly-banner");
    await expect(banner).toContainText("Viewing only");
    await expect(banner).toContainText("completed");
    await expect(page.getByTestId("tool-bbox")).toHaveCount(0);
    await expect(page.getByTestId("tool-undo")).toHaveCount(0);
    // Absent from the row's menu, not greyed: the banner states the mode once.
    const rowMenu = page.getByTestId("object-menu-0");
    await rowMenu.click();
    await expect(page.getByTestId("object-delete-0")).toHaveCount(0);
    await page.keyboard.press("Escape");
    // The menu hands focus back to its button once it has finished leaving; moving
    // focus to the canvas any earlier loses that race.
    await expect(page.getByRole("menu")).toHaveCount(0);
    await expect(rowMenu).toBeFocused();

    await focusCanvas(page);
    await drag(page, frame.at(200, 150), frame.at(300, 220));
    await page.keyboard.press("ControlOrMeta+a");
    await page.keyboard.press("Delete");
    await expect(total).toHaveText("1");
    await expect(page.getByTestId("save-state")).toHaveAttribute("data-state", "idle");

    const attempts = {
      add: await refusal(await request.post(`/jobs/${job}/annotations`, { headers: headers(), data: [boxPayload(first, "crate")] })),
      progress: await refusal(
        await request.put(`/jobs/${job}/assets/${first}/progress`, { headers: headers(), data: { progress: "skipped" } }),
      ),
    };
    expect(attempts.add.status).toBe(409);
    expect(attempts.progress.status).toBe(409);
    expect(attempts.progress.code).toBe("BATCH_NOT_IN_ANNOTATION");
    expect(["BATCH_NOT_IN_ANNOTATION", "JOB_FINISHED"]).toContain(attempts.add.code);

    const [kept] = await stored<Boxed>(request, job, first);
    expect(kept.label_class).toBe("crate");
    expect(await stored(request, job, first)).toHaveLength(1);
  });
});

const TAG_CLASSES: readonly ClassBody[] = [
  { name: "daytime", geometries: ["classification_tag"], color: "#a855f7" },
  { name: "indoor", geometries: ["classification_tag"], color: "#14b8a6" },
];

async function tagNames(request: APIRequestContext, job: string, asset: string): Promise<string[]> {
  const rows = await stored<Labelled & { readonly provenance: string }>(request, job, asset);
  for (const row of rows) {
    expect(row.geometry.type).toBe("classification_tag");
    expect(row.provenance).toBe("human");
  }
  return rows.map((row) => row.label_class).sort();
}

test("a tag-only schema: tags are assigned in the browser, reload, release and export, and a correction leaves the earlier release as it was", async ({
  page,
  request,
}) => {
  test.slow();
  const { project, job } = await seed(request, TAG_CLASSES, 2);
  await page.goto(`./jobs/${job}`);
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  // The tags are the rail's popover now, not a section of the panel: opened to read them,
  // closed before anything behind its scrim is pressed.
  await openTags(page);
  await expect(page.getByTestId("tag-count")).toHaveText("0 assigned");
  await closeTags(page);
  let both = "";
  let one = "";
  let v1: Release | null = null;
  let manifestBefore = "";

  await test.step("two tags on the first frame and one on the second are stored as whole-image labels", async () => {
    both = await assetOf(page);
    await openTags(page);
    await page.getByTestId("tag-chip-daytime").click();
    await page.getByTestId("tag-chip-indoor").click();
    await expect(page.getByTestId("tag-count")).toHaveText("2 assigned");
    await expect(page.getByTestId("object-count")).toHaveText("0");
    await closeTags(page);
    await saved(page);
    expect(await tagNames(request, job, both)).toEqual(["daytime", "indoor"]);

    await page.getByTestId("next-asset").click();
    await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");
    one = await assetOf(page);
    await openTags(page);
    await expect(page.getByTestId("tag-count")).toHaveText("0 assigned");
    await page.getByTestId("tag-chip-daytime").click();
    await closeTags(page);
    await saved(page);
    expect(await tagNames(request, job, one)).toEqual(["daytime"]);
    expect(await progress(request, job)).toMatchObject({ annotated: 2, unannotated: 0 });
  });

  await test.step("a reload brings the same tags back, each frame with its own", async () => {
    await reloaded(page);
    await openTags(page);
    await expect(page.getByTestId("tag-count")).toHaveText("1 assigned");
    await expect(page.getByTestId("tag-chip-daytime")).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByTestId("tag-chip-indoor")).toHaveAttribute("aria-pressed", "false");
    await closeTags(page);
    await page.getByTestId("prev-asset").click();
    await openTags(page);
    await expect(page.getByTestId("tag-count")).toHaveText("2 assigned");
    await expect(page.getByTestId("tag-chip-indoor")).toHaveAttribute("aria-pressed", "true");
    await closeTags(page);
  });

  await test.step("released, COCO is refused because it would write none of the tags, and CVAT writes all three", async () => {
    await completeInUi(page, BATCH);
    await publishInUi(page, TAG);
    v1 = await releaseOf(request, project, TAG);
    expect(v1.asset_count).toBe(2);
    expect(v1.annotation_count).toBe(3);
    manifestBefore = await (await request.get(`/releases/${v1.id}/manifest`, { headers: headers() })).text();

    await page.getByTestId(`version-${TAG}`).click();
    await page.getByTestId("export-target").click();
    await page.getByRole("option", { name: /^coco(?![\w-])/i }).click();
    let downloaded = false;
    const onDownload = (): void => { downloaded = true; };
    page.on("download", onDownload);
    await page.getByTestId("export-submit").click();
    await expect(page.getByTestId("export-error")).toContainText("would write none of the 3 label(s)");
    await expect(page.getByTestId("export-error")).toContainText("classification_tag");
    await expect(page.getByTestId("lossy-consent")).toHaveCount(0);
    page.off("download", onDownload);
    expect(downloaded).toBe(false);

    const cvat = await exportInUi(page, TAG, /^cvat-images/i);
    await expectReportAsDeclared(request, cvat, "cvat-images");
    const shapes = cvatShapes(cvat);
    expect(shapes.map((shape) => `${shape.kind}:${shape.attrs["label"]}`).sort()).toEqual([
      "tag:daytime",
      "tag:daytime",
      "tag:indoor",
    ]);
    const bothName = `${await contentHash(request, project, both)}.png`;
    the(shapes, "tag", "indoor", bothName);
    expect(shapes.filter((shape) => shape.image === bothName)).toHaveLength(2);
  });

  await test.step("a correction removes one tag and publishes v2, and v1 is byte for byte what it was", async () => {
    const parent = (await json<{ items: { id: string; name: string }[] }>(
      await request.get(`/projects/${project}/batches`, { headers: headers() }),
      "GET batches",
    )).items.find((one) => one.name === BATCH);
    const correction = await json<{ id: string }>(
      await request.post(`/batches/${parent?.id}/corrections`, {
        headers: headers(),
        data: { name: CORRECTION, asset_ids: [both] },
      }),
      "POST corrections",
    );
    await json(await request.post(`/batches/${correction.id}/approve`, { headers: headers(), data: {} }), "approve");
    await json(await request.post(`/batches/${correction.id}/start`, { headers: headers() }), "start");
    const jobs = await json<{ items: { id: string }[] }>(
      await request.get(`/batches/${correction.id}/jobs`, { headers: headers() }),
      "GET jobs",
    );

    await page.goto(`./jobs/${jobs.items[0].id}?asset=${both}`);
    await expect(page.getByTestId("annotation-page")).toBeVisible();
    await openTags(page);
    await expect(page.getByTestId("tag-count")).toHaveText("2 assigned");
    await page.getByTestId("tag-chip-indoor").click();
    await expect(page.getByTestId("tag-chip-indoor")).toHaveAttribute("aria-pressed", "false");
    await closeTags(page);
    await saved(page);
    expect(await tagNames(request, jobs.items[0].id, both)).toEqual(["daytime"]);

    await completeInUi(page, CORRECTION, true);
    await publishInUi(page, "v2");

    const before = v1 as unknown as Release;
    expect((await releaseOf(request, project, TAG)).manifest_hash).toBe(before.manifest_hash);
    expect(await (await request.get(`/releases/${before.id}/manifest`, { headers: headers() })).text()).toBe(
      manifestBefore,
    );
    const v2 = await releaseOf(request, project, "v2");
    expect(v2.manifest_hash).not.toBe(before.manifest_hash);
    expect(v2.annotation_count).toBe(2);
  });
});

const attemptPublish = (page: Page, tag: string): Promise<void> => attemptPublishIn(page, PROJECT, tag);

async function releaseTags(request: APIRequestContext, project: string): Promise<string[]> {
  const dataset = await json<{ id: string }>(
    await request.get(`/projects/${project}/dataset`, { headers: headers() }),
    "GET dataset",
  );
  const releases = await json<{ items: { tag: string }[] }>(
    await request.get(`/datasets/${dataset.id}/releases`, { headers: headers() }),
    "GET releases",
  );
  return releases.items.map((one) => one.tag).sort();
}

test("refused moves in the browser: completing with a frame unjudged, a repeated release tag and a release over an open correction", async ({
  page,
  request,
}) => {
  test.slow();
  const { project, job, batch } = await seed(request, BOXES, 2);
  await page.goto(`./jobs/${job}`);
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  const labelled = await assetOf(page);
  const untouched = (await json<{ items: { id: string }[] }>(
    await request.get(`/batches/${batch}/assets`, { headers: headers() }),
    "GET batch assets",
  )).items.map((one) => one.id).find((id) => id !== labelled) as string;
  const frame = await frameOf(page, ASSET);
  await drawBoxAt(page, frame, "crate");
  await expect(page.getByTestId("object-count")).toHaveText("1");
  await saved(page);

  await test.step("a batch with a frame nobody judged offers no Complete, says why, and the API refuses the same move", async () => {
    await openBatch(page, PROJECT, BATCH);
    const complete = page.getByTestId(`complete-${BATCH}`);
    await expect(complete).toBeDisabled();
    await complete.hover();
    await expect(page.getByRole("tooltip").filter({ hasText: "still to annotate or skip" })).toBeVisible();
    await expect(page.getByTestId("complete-confirm")).toHaveCount(0);

    const same = await refusal(await request.post(`/batches/${batch}/complete`, { headers: headers() }));
    expect(same.status).toBe(409);
    expect(["JOB_NOT_COMPLETE", "BATCH_NOT_COMPLETE"]).toContain(same.code);
    expect((await json<{ state: string }>(await request.get(`/batches/${batch}`, { headers: headers() }), "GET batch")).state).toBe(
      "in_annotation",
    );
    expect(await progress(request, job)).toMatchObject({ annotated: 1, unannotated: 1 });
    expect(await stored(request, job, untouched)).toHaveLength(0);
  });

  await test.step("once judged, the batch completes and v1 is published", async () => {
    expect(
      (await request.put(`/jobs/${job}/assets/${untouched}/progress`, { headers: headers(), data: { progress: "annotated" } })).ok(),
    ).toBe(true);
    await page.goto(`./jobs/${job}`);
    await expect(page.getByTestId("annotation-page")).toBeVisible();
    await completeInUi(page, BATCH);
    await publishInUi(page, TAG);
  });

  let manifestBefore = "";
  await test.step("a second release under the same tag is refused in the dialog and v1 is unchanged", async () => {
    const before = await releaseOf(request, project, TAG);
    manifestBefore = await (await request.get(`/releases/${before.id}/manifest`, { headers: headers() })).text();

    await attemptPublish(page, TAG);
    const shown = page.getByTestId("publish-error");
    await expect(shown).toContainText("tags are never reused");
    await expect(shown).not.toContainText("RELEASE_TAG_TAKEN");
    await expect(page.getByTestId("publish-dialog")).toBeVisible();

    expect(await releaseTags(request, project)).toEqual([TAG]);
    const dataset = await json<{ id: string }>(
      await request.get(`/projects/${project}/dataset`, { headers: headers() }),
      "GET dataset",
    );
    const same = await refusal(
      await request.post(`/datasets/${dataset.id}/releases`, { headers: headers(), data: { tag: TAG } }),
    );
    expect(same).toMatchObject({ status: 409, code: "RELEASE_TAG_TAKEN" });
    expect((await releaseOf(request, project, TAG)).manifest_hash).toBe(before.manifest_hash);
    await page.getByTestId("publish-dialog").getByRole("button", { name: "Cancel" }).click();
    await expect(page.getByTestId("publish-dialog")).toHaveCount(0);
  });

  await test.step("a correction with a saved edit still open blocks the next release, and the API says the same", async () => {
    const correction = await json<{ id: string }>(
      await request.post(`/batches/${batch}/corrections`, {
        headers: headers(),
        data: { name: CORRECTION, asset_ids: [labelled] },
      }),
      "POST corrections",
    );
    await json(await request.post(`/batches/${correction.id}/approve`, { headers: headers(), data: {} }), "approve");
    await json(await request.post(`/batches/${correction.id}/start`, { headers: headers() }), "start");
    const jobs = await json<{ items: { id: string }[] }>(
      await request.get(`/batches/${correction.id}/jobs`, { headers: headers() }),
      "GET jobs",
    );
    await page.goto(`./jobs/${jobs.items[0].id}?asset=${labelled}`);
    await expect(page.getByTestId("annotation-page")).toBeVisible();
    await drawBoxAt(page, await frameOf(page, ASSET), "pallet", { x: 180, y: 40, width: 100, height: 80 });
    await expect(page.getByTestId("object-count")).toHaveText("2");
    await saved(page);

    await attemptPublish(page, "v2");
    const consent = page.getByTestId("publish-consent");
    await expect(consent).toBeVisible();
    await expect(consent).not.toContainText("RELEASE_HAS_UNREVIEWED_WORK");
    await expect(page.getByTestId("publish-error")).toHaveCount(0);
    await expect(page.getByTestId("publish-consent-batches")).toContainText(CORRECTION);
    await expect(page.getByTestId("publish-submit")).toBeDisabled();
    expect(await releaseTags(request, project)).toEqual([TAG]);
    const dataset = await json<{ id: string }>(
      await request.get(`/projects/${project}/dataset`, { headers: headers() }),
      "GET dataset",
    );
    const same = await refusal(
      await request.post(`/datasets/${dataset.id}/releases`, { headers: headers(), data: { tag: "v2" } }),
    );
    expect(same).toMatchObject({ status: 409, code: "RELEASE_HAS_UNREVIEWED_WORK" });
    await page.getByTestId("publish-dialog").getByRole("button", { name: "Cancel" }).click();

    await completeInUi(page, CORRECTION, true);
    await publishInUi(page, "v2");
    expect(await releaseTags(request, project)).toEqual([TAG, "v2"]);
    const first = await releaseOf(request, project, TAG);
    expect(await (await request.get(`/releases/${first.id}/manifest`, { headers: headers() })).text()).toBe(manifestBefore);
  });
});

const A11Y_CLASSES: readonly ClassBody[] = [
  { name: "crate", geometries: ["bbox"], color: "#38bdf8" },
  { name: "daytime", geometries: ["classification_tag"], color: "#a855f7" },
];

test("accessible names and states: class rows, tag chips, review moves and the delete dialog expose roles, and the dialog traps focus and cancels on Escape", async ({
  page,
  request,
}) => {
  test.slow();
  const { job, batch } = await seed(request, A11Y_CLASSES, 2);
  await page.goto(`./jobs/${job}`);
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  const frame = await frameOf(page, ASSET);

  await test.step("a class row is one named button, current only once chosen, and a tag class has no row", async () => {
    // The row is a single button now (hotkey, swatch, name) rather than a group holding the
    // name button beside shape chips, so the row itself is what carries `aria-current`.
    const row = page.getByRole("button", { name: /crate/ }).filter({ has: page.getByTestId("class-row-crate-name") });
    await expect(row).toHaveCount(1);
    await expect(row).not.toHaveAttribute("aria-current", "true");
    await row.click();
    await expect(row).toHaveAttribute("aria-current", "true");
    await expect(page.getByTestId("class-row-daytime")).toHaveCount(0);
  });

  await test.step("a tag chip is a named toggle button in the rail's tags popover that reports its state", async () => {
    await openTags(page);
    const popover = page.getByRole("dialog", { name: "Frame tags" });
    await expect(popover).toBeVisible();
    const chip = popover.getByRole("button", { name: /^daytime/ });
    await expect(chip).toHaveAttribute("aria-pressed", "false");
    await chip.click();
    await expect(chip).toHaveAttribute("aria-pressed", "true");
    await chip.click();
    await expect(chip).toHaveAttribute("aria-pressed", "false");
    await closeTags(page);
  });

  await test.step("a drawn object is a named row with a named menu holding its delete", async () => {
    await drawBoxAt(page, frame, "crate");
    await expect(page.getByRole("button", { name: "Select object 1, crate" })).toBeVisible();
    const actions = page.getByRole("button", { name: "Actions for object 1" });
    await actions.click();
    await expect(page.getByRole("menuitem", { name: /^Delete/ })).toBeVisible();
    await page.keyboard.press("Escape");
    // Escape closes the menu and hands focus back to the button that opened it, once the
    // menu has finished leaving. Moving focus to the canvas any earlier loses that race.
    await expect(page.getByRole("menuitem", { name: /^Delete/ })).toHaveCount(0);
    await expect(actions).toBeFocused();
    await saved(page);
  });

  await test.step("the review moves are named buttons in the job review, and Escape closes it with focus back on the canvas", async () => {
    const current = await assetOf(page);
    await openReviewAll(page);
    const dialog = page.getByRole("dialog", { name: "Review job" });
    await expect(dialog).toBeVisible();
    const tile = reviewTile(page, current);
    await tile.getByRole("button", { name: /submit for review/i }).click();
    await expect(tile).toHaveAttribute("data-progress", "review_pending");
    // It stays on the frame it settled: nothing advances.
    await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 2");
    await expect(tile.getByRole("button", { name: /submit for review/i })).toHaveCount(0);
    await expect(tile.getByRole("button", { name: /^accept/i })).toBeVisible();
    await expect(tile.getByRole("button", { name: /return to annotator/i })).toBeVisible();

    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    await expect(page.getByTestId("annotator-root")).toBeFocused();
    await expect(page.getByTestId("asset-progress")).toHaveAttribute("data-progress", "review_pending");
  });

  await test.step("the delete dialog is named, traps Tab both ways and cancels on Escape", async () => {
    await openBatch(page, PROJECT, BATCH);
    const trigger = page.getByTestId(`delete-batch-${BATCH}`);
    await trigger.click();
    const dialog = page.getByRole("dialog", { name: `Delete ${BATCH}?` });
    await expect(dialog).toBeVisible();
    await expect(page.getByRole("alertdialog")).toHaveCount(0);
    await expect(dialog).toHaveAccessibleDescription(/permanently deletes/);
    await expect(dialog.getByRole("button", { name: "Cancel" })).toBeVisible();
    await expect(dialog.getByRole("button", { name: "Delete batch" })).toBeVisible();

    const inside = (): Promise<boolean> =>
      dialog.evaluate((node) => node.contains(document.activeElement));
    await expect.poll(inside).toBe(true);
    for (const key of ["Tab", "Tab", "Tab", "Tab", "Shift+Tab", "Shift+Tab", "Shift+Tab"]) {
      await page.keyboard.press(key);
      expect(await inside(), `focus after ${key}`).toBe(true);
    }

    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    expect((await request.get(`/batches/${batch}`, { headers: headers() })).status()).toBe(200);
  });
});

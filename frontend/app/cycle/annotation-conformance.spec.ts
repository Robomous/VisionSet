/**
 * The annotation paths the single cycle does not walk, against a **real server and a
 * real kernel**: a rotated box drawn, turned, undone and saved; the reviewer's refusal and
 * the second pass; a model's label confirmed and exported; and a save the kernel refuses.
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

import { COORDINATE_SLACK, drag, focusCanvas, frameOf, saveNow, type Frame } from "../e2e/_frame";
import { images, openBatch, openProject, putAwayPanel, token, zipEntries, zipEntry } from "./_walk";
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

/** A project holding three images in an approved, started batch, with two rotated-box classes. */
async function seed(request: APIRequestContext): Promise<{ readonly project: string; readonly job: string }> {
  const { id: project } = await json<{ id: string }>(
    await request.post("/projects", { headers: headers(), data: { name: PROJECT } }),
    "POST /projects",
  );
  await json(
    await request.post(`/projects/${project}/schema/versions`, {
      headers: headers(),
      data: {
        provenance: "curated",
        classes: [
          { name: "crate", geometries: ["obb"], color: "#38bdf8" },
          {
            name: NEEDS_CONDITION,
            geometries: ["obb"],
            color: "#f97316",
            attributes: [{ name: "condition", kind: "select", options: ["clean", "dented"], required: true }],
          },
        ],
      },
    }),
    "POST schema/versions",
  );

  const form = new FormData();
  for (const file of images()) {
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
  return { project, job: jobs.items[0].id };
}

async function stored(request: APIRequestContext, job: string, asset: string): Promise<Stored[]> {
  const page = await json<{ items: Stored[] }>(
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
  await expect(page.getByTestId("save-state")).toContainText("Saved");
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
  await expect(page.getByTestId("asset-position")).toContainText("1/3");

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
    await expect(page.getByTestId("object-total")).toHaveText("1 object");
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
    await page.getByTestId("save-and-next").click();
    await expect(page.getByTestId("asset-position")).toContainText("2/3");
    second = await assetOf(page);
    const frame = await frameOf(page, ASSET);
    await drawCrate(page, frame);
    await saved(page);

    // Every review move settles the frame and advances, so each one is followed back.
    await page.getByTestId("submit-for-review").click();
    await expect(page.getByTestId("asset-position")).toContainText("3/3");
    await expect.poll(async () => (await progress(request, job))["review_pending"]).toBe(1);
    await page.getByTestId("prev-asset").click();
    await expect(page.getByTestId("asset-position")).toContainText("2/3");
    await expect(page.getByTestId("asset-progress")).toHaveAttribute("data-progress", "review_pending");
    await expect(page.getByTestId("tool-obb")).toHaveCount(0);

    await page.getByTestId("more-actions").click();
    await page.getByTestId("return-to-annotator").click();
    await expect(page.getByTestId("asset-position")).toContainText("3/3");
    await expect.poll(async () => (await progress(request, job))["review_pending"]).toBe(0);
    await page.getByTestId("prev-asset").click();
    await expect(page.getByTestId("asset-position")).toContainText("2/3");
    await expect(page.getByTestId("asset-progress")).toHaveAttribute("data-progress", "annotated");
    await expect(page.getByTestId("object-total")).toHaveText("1 object");
    expect(await stored(request, job, second)).toHaveLength(1);

    // Editable again: a second box can be drawn beside the first and is saved.
    await page.getByTestId("class-row-crate-name").click();
    await focusCanvas(page);
    await drag(page, frame.at(20, 20), frame.at(70, 60));
    await expect(page.getByTestId("object-total")).toHaveText("2 objects");
    await saved(page);
    expect(await stored(request, job, second)).toHaveLength(2);

    await page.getByTestId("submit-for-review").click();
    await expect(page.getByTestId("asset-position")).toContainText("3/3");
    await page.getByTestId("prev-asset").click();
    await expect(page.getByTestId("asset-progress")).toHaveAttribute("data-progress", "review_pending");
    await page.getByTestId("accept").click();
    await expect(page.getByTestId("asset-position")).toContainText("3/3");
    await expect.poll(async () => (await progress(request, job))["accepted"]).toBe(1);
  });

  await test.step("complete the batch, with a model's label on its last frame", async () => {
    await expect(page.getByTestId("asset-position")).toContainText("3/3");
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
    await expect(page.getByTestId("from-model")).toHaveText("1 from the model");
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
    await expect(page.getByTestId("object-total")).toHaveText("1 object");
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
    // The format is lossy as a format (a corner is read back within a tolerance), so the first press asks.
    await page.getByTestId("export-submit").click();
    const consent = page.getByTestId("lossy-consent");
    await expect(consent).toContainText("yolo-obb accepts rotated boxes only");
    await expect(consent.getByTestId("lossy-classes")).toHaveCount(0);
    await consent.getByTestId("lossy-checkbox").check();
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.getByTestId("export-submit").click(),
    ]);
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

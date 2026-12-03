/**
 * Annotating a 3D scan against the real server (#1316): the cuboid a person draws or
 * corrects in the browser is what the kernel stores, in the scan's own coordinates,
 * with the provenance the rules give it. `e2e/pointCloud.spec.ts` drives the same
 * editor against a stubbed API and so cannot show any of that.
 *
 * Every scan is built here, in memory or in the cycle directory — fixture media is
 * never committed. The browser must offer WebGL2, and without it these tests fail
 * rather than skip: the job that runs them is meant to have it, and must not pass by
 * drawing nothing.
 */
import { expect, test, type APIRequestContext, type Locator, type Page, type Response } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

import { emptyWorkspace } from "./_workspace";

const CYCLE_DIR = process.env["VISIONSET_CYCLE_DIR"] ?? "";
const ROOT = path.resolve(import.meta.dirname, "..", "..", "..");
const GROUND = -0.8;
const DEFAULT_POINT_BUDGET = 500_000;

function token(): string {
  return readFileSync(path.join(CYCLE_DIR, "token"), "utf8").trim();
}

const AUTH = (): { Authorization: string } => ({ Authorization: `Bearer ${token()}` });

type Point = readonly [number, number, number];

/** A ground plane of `columns` x `rows` points over `x` by `y`, in metres. */
function scanPoints(
  columns: number,
  rows: number,
  ground: number,
  x: readonly [number, number] = [-30, 30],
  y: readonly [number, number] = [-20, 20],
): Point[] {
  const points: Point[] = [];
  for (let i = 0; i < columns; i += 1) {
    for (let j = 0; j < rows; j += 1) {
      points.push([x[0] + ((x[1] - x[0]) * i) / (columns - 1), y[0] + ((y[1] - y[0]) * j) / (rows - 1), ground]);
    }
  }
  return points;
}

function binaryPcd(points: readonly Point[]): Buffer {
  const header = [
    "# .PCD v0.7 - Point Cloud Data file format",
    "VERSION 0.7",
    "FIELDS x y z",
    "SIZE 4 4 4",
    "TYPE F F F",
    "COUNT 1 1 1",
    `WIDTH ${points.length}`,
    "HEIGHT 1",
    "VIEWPOINT 0 0 0 1 0 0 0",
    `POINTS ${points.length}`,
    "DATA binary",
    "",
  ].join("\n");
  const body = Buffer.alloc(points.length * 12);
  points.forEach(([x, y, z], i) => {
    body.writeFloatLE(x, i * 12);
    body.writeFloatLE(y, i * 12 + 4);
    body.writeFloatLE(z, i * 12 + 8);
  });
  return Buffer.concat([Buffer.from(header, "latin1"), body]);
}

/** The `VSPC` buffer's own point count, from its header. */
function bufferCount(buffer: Buffer): number {
  expect(buffer.toString("latin1", 0, 4)).toBe("VSPC");
  return buffer.readUInt32LE(8);
}

interface Cuboid {
  type: "cuboid_3d";
  center: [number, number, number];
  size: [number, number, number];
  yaw: number;
}

interface Stored {
  id: string;
  asset_id: string;
  label_class: string;
  geometry: Cuboid;
  provenance: string;
}

interface Opened {
  project: string;
  asset: string;
  job: string;
}

async function ok(response: { ok(): boolean; status(): number; url(): string }, what: string): Promise<void> {
  expect(response.ok(), `${what} answered ${response.status()}`).toBe(true);
}

async function createProject(request: APIRequestContext, name: string): Promise<string> {
  const created = await request.post("/projects", { headers: AUTH(), data: { name } });
  await ok(created, "POST /projects");
  return ((await created.json()) as { id: string }).id;
}

/** The batch's one job started, ready for a label to be written or drawn. An import's batch arrives approved. */
async function startJob(request: APIRequestContext, project: string, batch: string, approved = false): Promise<Opened> {
  for (const step of approved ? ["start"] : ["approve", "start"]) {
    const moved = await request.post(`/batches/${batch}/${step}`, { headers: AUTH() });
    await ok(moved, `POST /batches/{id}/${step}`);
  }
  const jobs = await request.get(`/batches/${batch}/jobs`, { headers: AUTH() });
  const [job] = ((await jobs.json()) as { items: { id: string }[] }).items;
  expect(job).toBeDefined();
  const started = await request.post(`/jobs/${job?.id}/start`, { headers: AUTH() });
  await ok(started, "POST /jobs/{id}/start");
  const assets = await request.get(`/batches/${batch}/assets`, { headers: AUTH() });
  const items = ((await assets.json()) as { items: { id: string }[] }).items;
  expect(items).toHaveLength(1);
  return { project, asset: items[0]?.id ?? "", job: job?.id ?? "" };
}

/** A project with a `vehicle` cuboid class and one scan ingested into a batch whose job is started. */
async function projectWithScan(request: APIRequestContext, name: string, scan: Buffer): Promise<Opened> {
  const project = await createProject(request, name);
  const schema = await request.post(`/projects/${project}/schema/versions`, {
    headers: AUTH(),
    data: { classes: [{ name: "vehicle", geometries: ["cuboid_3d"], color: "#38bdf8" }] },
  });
  await ok(schema, "POST schema/versions");
  const registered = await request.post(`/projects/${project}/sources/point-clouds`, {
    headers: AUTH(),
    multipart: {
      frame: "lidar_flu",
      files: { name: "scan.pcd", mimeType: "application/octet-stream", buffer: scan },
    },
  });
  await ok(registered, "POST sources/point-clouds");
  const source = ((await registered.json()) as { id: string }).id;
  const ingest = await request.post(`/sources/${source}/ingest-jobs`, { headers: AUTH() });
  await ok(ingest, "POST ingest-jobs");
  const run = ((await ingest.json()) as { id: string }).id;
  let batch = "";
  await expect
    .poll(
      async () => {
        const state = (await (await request.get(`/ingest-jobs/${run}`, { headers: AUTH() })).json()) as {
          state: string;
          error: string | null;
          batch_id: string | null;
        };
        expect(state.state, `the ingest ended in ${state.state}: ${state.error}`).not.toBe("failed");
        batch = state.batch_id ?? "";
        return state.state;
      },
      { timeout: 90_000 },
    )
    .toBe("completed");
  return startJob(request, project, batch);
}

async function storedLabels(request: APIRequestContext, opened: Opened): Promise<Stored[]> {
  const response = await request.get(`/jobs/${opened.job}/assets/${opened.asset}/annotations`, { headers: AUTH() });
  await ok(response, "GET annotations");
  return ((await response.json()) as { items: Stored[] }).items;
}

async function pointsOf(request: APIRequestContext, opened: Opened, budget?: number): Promise<Buffer> {
  const response = await request.get(`/projects/${opened.project}/assets/${opened.asset}/points`, {
    headers: AUTH(),
    ...(budget === undefined ? {} : { params: { max_points: budget } }),
  });
  await ok(response, "GET points");
  return response.body();
}

async function openEditor(page: Page, opened: Opened): Promise<Locator> {
  await page.goto("about:blank");
  const webgl = await page.evaluate(() => document.createElement("canvas").getContext("webgl2") !== null);
  expect(webgl, "this browser offers no WebGL2").toBe(true);
  await page.goto(`./jobs/${opened.job}?asset=${opened.asset}`);
  await signIn(page);
  const view = page.getByTestId("point-cloud-canvas");
  await expect(view).toBeVisible();
  await expect.poll(() => drawCount(view)).toBeGreaterThan(0);
  return view;
}

async function signIn(page: Page): Promise<void> {
  const prompt = page.getByTestId("token-input");
  if (await prompt.isVisible().catch(() => false)) {
    await prompt.fill(token());
    await page.getByTestId("token-submit").click();
  }
  await expect(page.getByTestId("annotation-page")).toBeVisible();
}

async function drawCount(view: Locator): Promise<number> {
  return Number((await view.getAttribute("data-draws")) ?? "0");
}

async function dragIn(page: Page, view: Locator, from: readonly [number, number], to: readonly [number, number]): Promise<void> {
  const box = await view.boundingBox();
  if (box === null) throw new Error("the view has no box");
  await page.mouse.move(box.x + from[0], box.y + from[1]);
  await page.mouse.down();
  await page.mouse.move(box.x + to[0], box.y + to[1], { steps: 8 });
  await page.mouse.up();
}

/** A cuboid on the ground left of the car: its length dragged up the screen, then its width, then its height, then a click to finish. */
async function drawCuboid(page: Page, view: Locator): Promise<void> {
  const box = await view.boundingBox();
  if (box === null) throw new Error("the view has no box");
  const [cx, cy] = [box.width / 2, box.height / 2];
  await dragIn(page, view, [cx - 220, cy + 150], [cx - 220, cy + 60]);
  await page.mouse.move(box.x + cx - 100, box.y + cy + 105, { steps: 6 });
  await page.mouse.down();
  await page.mouse.up();
  await page.mouse.move(box.x + cx - 160, box.y + cy + 40, { steps: 6 });
  await page.mouse.down();
  await page.mouse.up();
}

async function handleAt(page: Page, face: string, prefix = "scan"): Promise<readonly [number, number]> {
  const handle = page.getByTestId(`${prefix}-handle-${face}`);
  return [Number(await handle.getAttribute("x")), Number(await handle.getAttribute("y"))];
}

async function saveNow(page: Page): Promise<void> {
  await page.getByTestId("point-cloud-gl").focus();
  await page.keyboard.press("ControlOrMeta+s");
  await expect(page.getByTestId("save-state")).toHaveAttribute("data-state", "saved");
}

/** Every cuboid body the page wrote to this job, oldest first: autosave may store part of an edit before the save. */
function recordWrites(page: Page, job: string): { geometry: Cuboid }[][] {
  const writes: { geometry: Cuboid }[][] = [];
  page.on("request", (request) => {
    const write = request.method() === "POST" || request.method() === "PATCH";
    if (write && new URL(request.url()).pathname === `/jobs/${job}/annotations`) {
      writes.push(request.postDataJSON() as { geometry: Cuboid }[]);
    }
  });
  return writes;
}

function lastCuboid(writes: { geometry: Cuboid }[][]): Cuboid {
  for (const rows of [...writes].reverse()) {
    const row = rows.find((one) => one.geometry.type === "cuboid_3d");
    if (row !== undefined) return row.geometry;
  }
  throw new Error("the page wrote no cuboid");
}

function expectGeometry(stored: Cuboid, expected: Cuboid, tolerance: number): void {
  expect(stored.type).toBe("cuboid_3d");
  for (let axis = 0; axis < 3; axis += 1) {
    expect(Math.abs((stored.center[axis] ?? NaN) - (expected.center[axis] ?? NaN))).toBeLessThan(tolerance);
    expect(Math.abs((stored.size[axis] ?? NaN) - (expected.size[axis] ?? NaN))).toBeLessThan(tolerance);
  }
  expect(Math.abs(stored.yaw - expected.yaw)).toBeLessThan(tolerance);
}

/** The drawn box stands on the scan's ground, left of the car, roughly forward, and has real extent. */
function expectDrawnOnGround(geometry: Cuboid): void {
  expect(Math.abs(geometry.yaw)).toBeLessThan(0.5);
  for (const side of geometry.size) expect(side).toBeGreaterThan(0.05);
  expect(geometry.center[2] - geometry.size[2] / 2).toBeCloseTo(GROUND, 1);
  expect(geometry.center[1]).toBeGreaterThan(0);
  expect(Math.abs(geometry.center[0])).toBeLessThan(30);
}

test.beforeEach(async ({ request }) => {
  await emptyWorkspace(request, token());
});

test("a cuboid drawn on a scan is stored as drawn, as human work, and is there after a reload", async ({ page, request }) => {
  const opened = await projectWithScan(request, "scan-draw", binaryPcd(scanPoints(121, 81, GROUND)));
  const writes = recordWrites(page, opened.job);
  const view = await openEditor(page, opened);

  // The rail's Cuboid: any tool but Orbit edits, a left drag drawing.
  await page.getByTestId("tool-cuboid").click();
  await expect(view).toHaveAttribute("data-editing", "on");
  await expect(page.getByTestId("scan-cuboid-class")).toContainText("vehicle");
  await drawCuboid(page, view);
  await expect(page.getByTestId("object-count")).toHaveText("1");
  await saveNow(page);

  const drawn = lastCuboid(writes);
  expectDrawnOnGround(drawn);
  const labels = await storedLabels(request, opened);
  expect(labels).toHaveLength(1);
  expect(labels[0]).toMatchObject({ label_class: "vehicle", provenance: "human", asset_id: opened.asset });
  // Float64 through JSON both ways: the server changes nothing it is sent.
  expectGeometry(labels[0]?.geometry as Cuboid, drawn, 1e-6);

  await page.reload();
  await signIn(page);
  await expect(page.getByTestId("object-count")).toHaveText("1");
  await expect(page.getByTestId("point-cloud-canvas")).toHaveAttribute("data-label-count", "1");
  expect(await storedLabels(request, opened)).toEqual(labels);
});

/** One KITTI frame in the cycle directory: a ground scan and a car label, as `visionset import kitti` reads them. */
function writeKittiFrame(directory: string): void {
  const points = scanPoints(81, 57, -1.6, [4, 20], [-6, 6]);
  const bin = Buffer.alloc(points.length * 16);
  points.forEach(([x, y, z], i) => {
    [x, y, z, 0.5].forEach((value, k) => bin.writeFloatLE(value, i * 16 + k * 4));
  });
  const car = "Car 0.00 0 -1.57 600.0 170.0 650.0 210.0 1.50 1.60 4.00 0.00 1.50 10.00 0.00\n";
  const calib = [
    "P2: 7.07e+02 0 6.04e+02 4.57e+01 0 7.07e+02 1.80e+02 -3.45e-01 0 0 1 4.98e-03",
    "R0_rect: 1 0 0 0 1 0 0 0 1",
    "Tr_velo_to_cam: 0 -1 0 0 0 0 -1 -0.08 1 0 0 -0.27",
    "",
  ].join("\n");
  for (const [folder, name, content] of [
    ["velodyne", "000000.bin", bin],
    ["label_2", "000000.txt", car],
    ["calib", "000000.txt", calib],
  ] as const) {
    mkdirSync(path.join(directory, folder), { recursive: true });
    writeFileSync(path.join(directory, folder, name), content);
  }
}

test("an imported cuboid moved and resized in the editor stays an import with its new geometry", async ({ page, request }) => {
  const name = "scan-correct";
  const project = await createProject(request, name);
  const dataset = path.join(CYCLE_DIR, "kitti");
  writeKittiFrame(dataset);
  const printed = execFileSync(
    "uv",
    [
      "run", "--no-sync", "visionset", "import", "kitti", dataset,
      "--project", name, "--workspace", path.join(CYCLE_DIR, "ws"),
      "--consent-lossy", "attribute", "--consent-lossy", "geometry",
    ],
    { cwd: ROOT, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] },
  );
  const batch = printed.trim().split("\n").at(-1) ?? "";
  expect(batch).toMatch(/^[0-9a-f-]{36}$/);
  const opened = await startJob(request, project, batch, true);

  const [seeded] = await storedLabels(request, opened);
  expect(seeded).toMatchObject({ label_class: "Car", provenance: "import" });
  const before = seeded?.geometry as Cuboid;
  // The KITTI box, moved into the lidar frame: 4.0 long, 1.6 wide, 1.5 tall, turned a quarter.
  expectGeometry(before, { type: "cuboid_3d", center: [10.27, 0, -0.83], size: [4, 1.6, 1.5], yaw: -Math.PI / 2 }, 1e-6);

  const writes = recordWrites(page, opened.job);
  const view = await openEditor(page, opened);
  await expect(page.getByTestId("object-count")).toHaveText("1");
  await page.getByTestId("tool-select").click();
  await expect(view).toHaveAttribute("data-editing", "on");
  await page.getByTestId("object-select-0").click();
  await expect(page.getByTestId("scan-handles")).toBeVisible();

  // A press on the body, between the top handle and the nearer side's, moves the box along the ground.
  const top = await handleAt(page, "top");
  const near = await handleAt(page, "right");
  await dragIn(page, view, [(top[0] + near[0]) / 2, (top[1] + near[1]) / 2], [(top[0] + near[0]) / 2 + 90, (top[1] + near[1]) / 2 - 10]);
  const moved = await handleAt(page, "top");
  expect(Math.hypot(moved[0] - top[0], moved[1] - top[1])).toBeGreaterThan(30);

  // The front face, pulled out in the box's close-up from above, lengthens the box.
  // The close-up looks down the box's heading, so its front is up the pane.
  await page.getByTestId("scan-display").click();
  await page.getByTestId("scan-close-ups-toggle").click();
  await page.keyboard.press("Escape");
  const topDown = page.getByTestId("scan-top-down-canvas");
  await expect(topDown).toBeVisible();
  const length = Number(await page.getByTestId("scan-fit-length").inputValue());
  const front = await handleAt(page, "front", "scan-top");
  await dragIn(page, topDown, front, [front[0], front[1] - 40]);
  await expect.poll(async () => Number(await page.getByTestId("scan-fit-length").inputValue())).toBeGreaterThan(length + 0.3);
  await saveNow(page);

  const edited = lastCuboid(writes);
  const labels = await storedLabels(request, opened);
  expect(labels).toHaveLength(1);
  expect(labels[0]).toMatchObject({ id: seeded?.id, label_class: "Car", provenance: "import" });
  const after = labels[0]?.geometry as Cuboid;
  expectGeometry(after, edited, 1e-6);
  const shift = Math.hypot(after.center[0] - before.center[0], after.center[1] - before.center[1]);
  expect(shift, `the box moved ${shift.toFixed(2)} m`).toBeGreaterThan(0.5);
  expect(Math.abs(after.size[0] - before.size[0]) + Math.abs(after.size[1] - before.size[1])).toBeGreaterThan(0.3);
  expect(Math.abs(after.size[2] - before.size[2])).toBeLessThan(1e-6);
  expect(Math.abs(after.center[2] - before.center[2])).toBeLessThan(1e-3);

  await page.reload();
  await signIn(page);
  await expect(page.getByTestId("object-count")).toHaveText("1");
  expect(await storedLabels(request, opened)).toEqual(labels);
});

test("a cuboid drawn on a thinned view is stored in scan coordinates and leaves the scan whole", async ({ page, request }) => {
  test.setTimeout(180_000);
  const points = scanPoints(1000, 600, GROUND);
  const total = points.length;
  expect(total).toBeGreaterThan(DEFAULT_POINT_BUDGET);
  const opened = await projectWithScan(request, "scan-thinned", binaryPcd(points));

  const asset = await request.get(`/projects/${opened.project}/assets/${opened.asset}`, { headers: AUTH() });
  expect(((await asset.json()) as { point_cloud: { point_count: number } }).point_cloud.point_count).toBe(total);
  const stride = Math.ceil(total / DEFAULT_POINT_BUDGET);
  const thinned = Math.ceil(total / stride);
  const wholeBefore = await pointsOf(request, opened, 2_000_000);
  expect(bufferCount(wholeBefore)).toBe(total);

  let served: Response | null = null;
  page.on("response", (response) => {
    if (new URL(response.url()).pathname === `/projects/${opened.project}/assets/${opened.asset}/points`) served = response;
  });
  const writes = recordWrites(page, opened.job);
  const view = await openEditor(page, opened);
  expect(served, "the editor never asked for the scan's points").not.toBeNull();
  const viewed = bufferCount(await (served as unknown as Response).body());
  expect(viewed).toBe(thinned);
  expect(viewed).toBeLessThan(total);
  await expect(page.getByText(`${viewed.toLocaleString("en-US")} of ${total.toLocaleString("en-US")} points`)).toBeVisible();

  await page.getByTestId("tool-cuboid").click();
  await drawCuboid(page, view);
  await expect(page.getByTestId("object-count")).toHaveText("1");
  await saveNow(page);

  const drawn = lastCuboid(writes);
  expectDrawnOnGround(drawn);
  const [label] = await storedLabels(request, opened);
  expect(label).toMatchObject({ provenance: "human" });
  expectGeometry(label?.geometry as Cuboid, drawn, 1e-6);

  const wholeAfter = await pointsOf(request, opened, 2_000_000);
  expect(bufferCount(wholeAfter)).toBe(total);
  expect(wholeAfter.equals(wholeBefore)).toBe(true);
  expect(bufferCount(await pointsOf(request, opened))).toBe(thinned);
  const after = await request.get(`/projects/${opened.project}/assets/${opened.asset}`, { headers: AUTH() });
  expect(((await after.json()) as { point_cloud: { point_count: number } }).point_cloud.point_count).toBe(total);
});

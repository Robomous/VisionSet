/**
 * The Analytics view against a **real server and a real kernel**: what the chart, the
 * gallery and a comparison show is what the analytics routes answer, a saved view brings its
 * filter and its bar back after a reload, and a selection read before the dataset changed is
 * refused as stale until it is measured again. A selection sent to correction moves the
 * dataset's chart once promoted, and leaves the release's chart where it was.
 *
 * The project, its labels, the first release and the removal are made through the API; every
 * analytics action is made in the browser.
 */
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";
import { crc32, deflateSync } from "node:zlib";

import { images, openBatch, openProject, putAwayPanel, token } from "./_walk";
import { emptyWorkspace } from "./_workspace";

const PROJECT = "analytics";
const VIEW = "boxed-crates";

const headers = (): Record<string, string> => ({ Authorization: `Bearer ${token()}` });

test.beforeEach(async ({ request }) => {
  await emptyWorkspace(request, token());
});

type Response = Awaited<ReturnType<APIRequestContext["get"]>>;

async function json<T>(response: Response, what: string): Promise<T> {
  expect(response.ok(), `${what} answered ${response.status()}: ${await response.text()}`).toBe(true);
  return (await response.json()) as T;
}

async function get<T>(request: APIRequestContext, url: string): Promise<T> {
  return json<T>(await request.get(url, { headers: headers() }), `GET ${url}`);
}

async function post<T>(request: APIRequestContext, url: string, data?: unknown): Promise<T> {
  return json<T>(await request.post(url, { headers: headers(), data }), `POST ${url}`);
}

interface Bucket {
  readonly key: string;
  readonly value: number;
  readonly assets: number;
  readonly selection: { readonly token: string };
}

interface Answer {
  readonly status: string;
  readonly buckets: readonly Bucket[];
  readonly next_cursor: string | null;
}

interface Comparison {
  readonly baseline: Answer;
  readonly proposed: Answer;
  readonly compatible: boolean;
  readonly deltas: readonly { readonly key: string; readonly baseline: number; readonly proposed: number; readonly delta: number }[];
  readonly overlap: Readonly<Record<"shared" | "only_baseline" | "only_proposed", { readonly assets: number }>>;
}

interface Occurrence {
  readonly asset_id: string;
  readonly occurrence_id: string | null;
}

type Counts = Readonly<Record<string, readonly [labels: number, assets: number]>>;

const BOXES = { classes: [], geometry_kinds: ["bbox"], splits: [] };

async function labelCounts(
  request: APIRequestContext,
  id: string,
  filters?: typeof BOXES,
  scope: "datasets" | "releases" = "datasets",
): Promise<readonly Bucket[]> {
  const answer = await post<Answer>(request, `/${scope}/${id}/analytics/query`, { metric: "class_counts", filters });
  expect(answer.status).toBe("available");
  expect(answer.next_cursor).toBeNull();
  return answer.buckets;
}

function bucketOf(buckets: readonly Bucket[], key: string): Bucket {
  const found = buckets.find((one) => one.key === key);
  expect(found, `the ${key} bucket`).toBeDefined();
  return found as Bucket;
}

function countsOf(buckets: readonly Bucket[]): Counts {
  return Object.fromEntries(buckets.map((one) => [one.key, [one.value, one.assets]]));
}

const assetsText = (count: number): string => `${count} ${count === 1 ? "asset" : "assets"}`;

/** The chart's bars, in order, each named with its value and the assets behind it. */
async function expectBars(page: Page, buckets: readonly Bucket[]): Promise<void> {
  const bars = page.getByTestId("analytics-chart").getByRole("option");
  await expect
    .poll(() => bars.evaluateAll((all) => all.map((one) => one.getAttribute("aria-label"))))
    .toEqual(buckets.map((one) => `${one.key}: ${one.value}, ${assetsText(one.assets)}`));
}

function bar(page: Page, key: string) {
  return page.getByTestId("analytics-chart").getByRole("option", { name: new RegExp(`^${key}: `) });
}

/** The gallery holds the occurrences the token resolves to, one by one, and they are on `assets`. */
async function expectGallery(page: Page, request: APIRequestContext, token: string, assets: readonly string[]): Promise<void> {
  const answered = await get<{ items: Occurrence[]; total: number }>(request, `/analytics/selections/${token}/occurrences`);
  expect(answered.items).toHaveLength(answered.total);
  expect(answered.items.map((one) => one.asset_id).sort()).toEqual([...assets].sort());

  const tiles = page.getByTestId("analytics-gallery").getByRole("option");
  await expect
    .poll(() => tiles.evaluateAll((all) => all.map((one) => one.getAttribute("data-testid"))))
    .toEqual(answered.items.map((one) => `gallery-${one.asset_id}:${one.occurrence_id ?? "-"}`));
  await expect(page.getByTestId("gallery-count")).toHaveText(assetsText(answered.total));
}

const box = (x: number) => ({ type: "bbox", x, y: 20, width: 60, height: 50 });
const TRIANGLE = {
  type: "polygon",
  points: [
    [20, 20],
    [120, 20],
    [70, 110],
  ],
};

/** A flat grey PNG, unlike any of the server's three, for the image that is reviewed and left unlabeled. */
function greyPng(): Buffer {
  const chunk = (type: string, data: Buffer): Buffer => {
    const body = Buffer.concat([Buffer.from(type, "ascii"), data]);
    const framed = Buffer.alloc(body.length + 8);
    framed.writeUInt32BE(data.length, 0);
    body.copy(framed, 4);
    framed.writeUInt32BE(crc32(body), body.length + 4);
    return framed;
  };
  const header = Buffer.from([0, 0, 1, 64, 0, 0, 0, 240, 8, 0, 0, 0, 0]);
  const pixels = Buffer.alloc(321 * 240, 128);
  for (let row = 0; row < 240; row += 1) pixels[row * 321] = 0;
  return Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
    chunk("IHDR", header),
    chunk("IDAT", deflateSync(pixels)),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}

interface World {
  readonly project: string;
  readonly dataset: string;
  readonly release: string;
  readonly assets: readonly [string, string, string];
}

/**
 * Four images in the dataset, and `v1` published over them with a split:
 * the first holds two crate boxes and a barrel box, the second a crate polygon and a cone
 * box, the third a crate box and a barrel box, and the fourth is reviewed with no label.
 */
async function seed(request: APIRequestContext): Promise<World> {
  const { id: project } = await post<{ id: string }>(request, "/projects", { name: PROJECT });
  await post(request, `/projects/${project}/schema/versions`, {
    provenance: "curated",
    classes: [
      { name: "crate", geometries: ["bbox", "polygon"], color: "#38bdf8" },
      { name: "barrel", geometries: ["bbox"], color: "#f97316" },
      { name: "cone", geometries: ["bbox"], color: "#22c55e" },
    ],
  });

  const form = new FormData();
  for (const file of images()) {
    form.append("files", new Blob([readFileSync(file)], { type: "image/png" }), path.basename(file));
  }
  form.append("files", new Blob([new Uint8Array(greyPng())], { type: "image/png" }), "frame-empty.png");
  const source = await json<{ id: string }>(
    await request.post(`/projects/${project}/sources/images`, { headers: headers(), multipart: form }),
    "POST sources/images",
  );
  const ingest = await post<{ id: string }>(request, `/sources/${source.id}/ingest-jobs`, { batch_name: "first" });
  let run = { state: "pending", batch_id: null as string | null };
  await expect
    .poll(async () => {
      run = await get(request, `/ingest-jobs/${ingest.id}`);
      return run.state;
    })
    .toBe("completed");
  const batch = run.batch_id as string;

  await post(request, `/batches/${batch}/approve`, {});
  await post(request, `/batches/${batch}/start`);
  const jobs = (await get<{ items: { id: string }[] }>(request, `/batches/${batch}/jobs`)).items;
  expect(jobs).toHaveLength(1);
  const assets = (await get<{ items: { id: string }[] }>(request, `/batches/${batch}/assets`)).items.map((one) => one.id);
  expect(assets).toHaveLength(4);
  const [first, second, third, unlabeled] = assets;

  const label = (asset_id: string, label_class: string, geometry: object) => ({ asset_id, label_class, geometry, attributes: {}, provenance: "human" });
  await post(request, `/jobs/${jobs[0].id}/annotations`, [
    label(first, "crate", box(20)),
    label(first, "crate", box(100)),
    label(first, "barrel", box(180)),
    label(second, "crate", TRIANGLE),
    label(second, "cone", box(180)),
    label(third, "crate", box(20)),
    label(third, "barrel", box(180)),
  ]);
  await json(
    await request.put(`/jobs/${jobs[0].id}/assets/${unlabeled}/progress`, { headers: headers(), data: { progress: "annotated" } }),
    "PUT progress",
  );
  await post(request, `/batches/${batch}/finish`);
  await post(request, `/batches/${batch}/promote`);

  const { id: dataset } = await get<{ id: string }>(request, `/projects/${project}/dataset`);
  const { id: release } = await post<{ id: string }>(request, `/datasets/${dataset}/releases`, {
    tag: "v1",
    split: { train: 0.4, val: 0.3, test: 0.3, seed: 0 },
  });
  const negatives = await post<Answer>(request, `/datasets/${dataset}/analytics/query`, { metric: "reviewed_negatives" });
  expect(countsOf(negatives.buckets)).toEqual({ reviewed_empty: [1, 1], unreviewed_empty: [0, 0] });
  return { project, dataset, release, assets: [first, second, third] };
}

test("the Analytics view shows what the routes answer, through a saved view, a changed dataset and a comparison", async ({ page, request }) => {
  test.slow();
  const { dataset, release, assets } = await seed(request);
  const [first, second, third] = assets;

  await test.step("the chart draws the buckets and counts the query route answers", async () => {
    await page.goto("./");
    await openProject(page, PROJECT, "dataset");
    await page.getByTestId("dataset-view-analytics").click();
    await expect(page.getByTestId("analytics-metric")).toHaveText("Label counts");

    const all = await labelCounts(request, dataset);
    expect(countsOf(all)).toEqual({ crate: [4, 3], barrel: [2, 2], cone: [1, 1] });
    await expectBars(page, all);
  });

  await test.step("a bar fills the gallery with the occurrences behind it", async () => {
    const all = await labelCounts(request, dataset);
    await bar(page, "barrel").click();
    await expect(page.getByTestId("gallery-title")).toHaveText("barrel");
    await expectGallery(page, request, bucketOf(all, "barrel").selection.token, [first, third]);

    await bar(page, "cone").click();
    await expect(page.getByTestId("gallery-title")).toHaveText("cone");
    await expectGallery(page, request, bucketOf(all, "cone").selection.token, [second]);
  });

  await test.step("filter to boxes, select crate and save the view", async () => {
    await page.getByTestId("analytics-filter").click();
    await page.getByTestId("analytics-filter-geometry").click();
    await page.getByTestId("analytics-filter-geometry-bbox").click();
    await page.keyboard.press("Escape");
    await expect(page.getByTestId("analytics-filter-panel")).toHaveCount(0);

    const boxed = await labelCounts(request, dataset, BOXES);
    expect(countsOf(boxed)).toEqual({ crate: [3, 2], barrel: [2, 2], cone: [1, 1] });
    await expectBars(page, boxed);
    await bar(page, "crate").click();
    await expectGallery(page, request, bucketOf(boxed, "crate").selection.token, [first, third]);

    await page.getByTestId("save-view").click();
    await expect(page.getByTestId("save-view-summary")).toContainText("only crate");
    await page.getByTestId("save-view-name").fill(VIEW);
    await page.getByTestId("save-view-submit").click();
    await expect(page.getByTestId("save-view-dialog")).toHaveCount(0);
    await expect(page.getByTestId("analytics-said")).toContainText(`Saved ${VIEW}.`);
  });

  await test.step("after a reload the saved view brings back its filter, its bar and its gallery", async () => {
    await page.reload();
    await page.getByTestId("dataset-view-analytics").click();
    await expectBars(page, await labelCounts(request, dataset));
    await expect(page.getByTestId("analytics-chip-geometry")).toHaveCount(0);

    await page.getByTestId("saved-views-trigger").click();
    await page.getByTestId(`saved-view-${VIEW}`).click();
    await page.getByTestId("saved-view-open").click();
    await expect(page.getByTestId("saved-views")).toHaveCount(0);

    await expect(page.getByTestId("analytics-chip-geometry")).toContainText("Box");
    await expect(page.getByTestId("analytics-said")).toContainText(`Opened ${VIEW}.`);
    const boxed = await labelCounts(request, dataset, BOXES);
    await expectBars(page, boxed);
    await expect(bar(page, "crate")).toHaveAttribute("aria-selected", "true");
    await expectGallery(page, request, bucketOf(boxed, "crate").selection.token, [first, third]);
  });

  await test.step("once the dataset changes, a bar measured before is stale until it is measured again", async () => {
    const removal = await request.delete(`/datasets/${dataset}/assets/${third}`, { headers: headers() });
    expect(removal.status()).toBe(204);

    await bar(page, "barrel").click();
    await expect(page.getByTestId("gallery-stale")).toBeVisible();
    await expect(page.getByTestId("analytics-gallery")).toHaveCount(0);

    await page.getByTestId("gallery-measure-again").click();
    const boxed = await labelCounts(request, dataset, BOXES);
    expect(countsOf(boxed)).toEqual({ crate: [2, 1], barrel: [1, 1], cone: [1, 1] });
    await expectBars(page, boxed);
    await bar(page, "barrel").click();
    await expectGallery(page, request, bucketOf(boxed, "barrel").selection.token, [first]);
  });

  await test.step("comparing the working copy with v1 shows the route's values, changes and shared assets", async () => {
    await page.getByTestId("analytics-clear-selection").click();
    await page.getByTestId("analytics-compare").click();
    await expect(page.getByTestId("compare-baseline")).toHaveText("v1");
    await expect(page.getByTestId("compare-proposed")).toHaveText("Working copy");

    const compared = await post<Comparison>(request, "/analytics/compare", {
      metric: "class_counts",
      filters: BOXES,
      baseline: { scope: { kind: "release", id: release } },
      proposed: { scope: { kind: "dataset", id: dataset } },
    });
    expect(compared.compatible).toBe(true);
    expect(Object.fromEntries(compared.deltas.map((one) => [one.key, [one.baseline, one.proposed, one.delta]]))).toEqual({
      crate: [3, 2, -1],
      barrel: [2, 1, -1],
      cone: [1, 1, 0],
    });

    await expect(page.getByTestId("compare-incompatible")).toHaveCount(0);
    await expect(page.getByTestId("compare-table").locator("tbody tr")).toHaveCount(compared.deltas.length);
    for (const [index, { key, baseline, proposed, delta }] of compared.deltas.entries()) {
      await expect(page.getByTestId(`compare-row-${index}`).getByRole("rowheader")).toHaveText(key);
      await expect(page.getByTestId(`compare-baseline-${index}`)).toHaveText(String(baseline));
      await expect(page.getByTestId(`compare-proposed-${index}`)).toHaveText(String(proposed));
      await expect(page.getByTestId(`compare-change-${index}`)).toHaveText(delta === 0 ? "0" : `−${Math.abs(delta)}`);
    }

    expect(compared.overlap).toMatchObject({ shared: { assets: 3 }, only_baseline: { assets: 1 }, only_proposed: { assets: 0 } });
    for (const [part, { assets: count }] of Object.entries(compared.overlap)) {
      await expect(page.getByTestId(`compare-overlap-${part}`)).toHaveAccessibleName(new RegExp(`: ${assetsText(count)}$`));
    }

    const crate = compared.deltas.findIndex((one) => one.key === "crate");
    await page.getByTestId(`compare-baseline-${crate}`).getByTestId("compare-press-baseline").click();
    await expectGallery(page, request, bucketOf(compared.baseline.buckets, "crate").selection.token, [first, third]);
    await page.getByTestId(`compare-proposed-${crate}`).getByTestId("compare-press-proposed").click();
    await expectGallery(page, request, bucketOf(compared.proposed.buckets, "crate").selection.token, [first]);
  });
});

test("a correction made from an Analytics selection moves the dataset's chart and leaves the release's", async ({ page, request }) => {
  test.slow();
  const { project, dataset, release, assets } = await seed(request);
  const second = assets[1];
  const original: Counts = { crate: [4, 3], barrel: [2, 2], cone: [1, 1] };
  let correction = "";

  await test.step("send the cone bar's selection to correction", async () => {
    await page.goto("./");
    await openProject(page, PROJECT, "dataset");
    await page.getByTestId("dataset-view-analytics").click();
    const all = await labelCounts(request, dataset);
    expect(countsOf(all)).toEqual(original);
    await expectBars(page, all);
    await bar(page, "cone").click();
    await expectGallery(page, request, bucketOf(all, "cone").selection.token, [second]);

    await page.getByTestId("correct-selection").click();
    correction = await page.getByTestId("correct-selection-name").inputValue();
    await page.getByTestId("correct-selection-submit").click();
    await expect(page.getByTestId("correct-selection-done")).toBeVisible();
    await page.getByTestId("correct-selection-done").click();
  });

  await test.step("relabel the cone as a barrel, then complete and promote the correction", async () => {
    await openBatch(page, PROJECT, correction, { correction: true, draft: true });
    await page.getByTestId("approve-batch").click();
    await expect(page.getByTestId("approve-start")).toBeChecked();
    await page.getByTestId("approve-submit").click();
    await expect(page.getByTestId("batch-sheet").getByTestId("batch-phase")).toHaveText("Labeling");

    const batches = await get<{ items: { id: string; name: string }[] }>(request, `/projects/${project}/batches`);
    const batch = batches.items.find((one) => one.name === correction)?.id;
    const [{ id: job }] = (await get<{ items: { id: string }[] }>(request, `/batches/${batch}/jobs`)).items;
    const stored = await get<{ items: { id: string; label_class: string; geometry: object }[] }>(
      request,
      `/jobs/${job}/assets/${second}/annotations`,
    );
    const cone = stored.items.find((one) => one.label_class === "cone");
    await json(
      await request.patch(`/jobs/${job}/annotations`, {
        headers: headers(),
        data: [{ id: cone?.id, label_class: "barrel", geometry: cone?.geometry, attributes: {}, provenance: "human" }],
      }),
      "PATCH annotations",
    );

    await page.getByTestId(`complete-${correction}`).click();
    await page.getByTestId("complete-add").setChecked(true);
    await page.getByTestId("complete-submit").click();
    await expect(page.getByTestId("batch-sheet").getByTestId("batch-phase")).toHaveText("In dataset");
  });

  await test.step("the dataset's chart shows the corrected counts and v1's chart the original ones", async () => {
    await putAwayPanel(page);
    await openProject(page, PROJECT, "dataset");
    await page.getByTestId("dataset-view-analytics").click();
    const corrected = await labelCounts(request, dataset);
    expect(countsOf(corrected)).toEqual({ crate: [4, 3], barrel: [3, 3] });
    await expectBars(page, corrected);

    await page.getByTestId("version-v1").click();
    const released = await labelCounts(request, release, undefined, "releases");
    expect(countsOf(released)).toEqual(original);
    await expectBars(page, released);
  });
});

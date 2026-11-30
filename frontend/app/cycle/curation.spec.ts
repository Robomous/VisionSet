/**
 * Curating the trunk after a release, against a **real server and a real kernel**: an
 * asset removed and promoted back, a correction of one label, and a second release,
 * with the first release's manifest and export unchanged byte for byte throughout.
 *
 * The project, the labels and the correction's approval are built through the API,
 * which is setup; the completions, the promotion, the removal and the correction are
 * made in the browser. The trunk's membership history has no screen, so its log is
 * read from `GET /datasets/{id}/changes`.
 */
import { expect, test, type APIRequestContext } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

import { images, openBatch, openProject, putAwayPanel, token, zipEntries, zipEntry } from "./_walk";
import { emptyWorkspace } from "./_workspace";

const PROJECT = "curation";
const BATCH = "curation-batch";
const CORRECTION = `${BATCH} — correction`;

const headers = (): Record<string, string> => ({ Authorization: `Bearer ${token()}` });

test.beforeEach(async ({ request }) => {
  await emptyWorkspace(request, token());
});

async function json<T>(response: Awaited<ReturnType<APIRequestContext["get"]>>, what: string): Promise<T> {
  expect(response.ok(), `${what} answered ${response.status()}`).toBe(true);
  return (await response.json()) as T;
}

async function get<T>(request: APIRequestContext, url: string): Promise<T> {
  return json<T>(await request.get(url, { headers: headers() }), `GET ${url}`);
}

interface Stored {
  readonly id: string;
  readonly label_class: string;
}

interface Change {
  readonly operation: string;
  readonly subject_ids: string[];
}

async function labelsOf(request: APIRequestContext, dataset: string, asset: string): Promise<string[]> {
  const page = await get<{ items: Stored[] }>(request, `/datasets/${dataset}/assets/${asset}/annotations`);
  return page.items.map((one) => one.label_class);
}

async function exportOf(request: APIRequestContext, release: string): Promise<Map<string, Buffer>> {
  const launched = await request.post(`/releases/${release}/export`, {
    headers: headers(),
    params: { target: "yolo11", allow_lossy: true },
  });
  expect(launched.status()).toBe(202);
  const { id } = (await launched.json()) as { id: string };
  await expect
    .poll(async () => (await get<{ state: string }>(request, `/background-jobs/${id}`)).state, { timeout: 60_000 })
    .toBe("succeeded");
  const artifact = await request.get(`/background-jobs/${id}/artifact`, { headers: headers() });
  expect(artifact.ok()).toBe(true);
  const archive = await artifact.body();
  return new Map([...zipEntries(archive).keys()].map((name) => [name, zipEntry(archive, name)]));
}

function expectSameEntries(actual: Map<string, Buffer>, expected: Map<string, Buffer>): void {
  expect([...actual.keys()].sort()).toEqual([...expected.keys()].sort());
  for (const [name, bytes] of expected) {
    expect(actual.get(name)?.equals(bytes), `${name} is unchanged`).toBe(true);
  }
}

test("remove, promote back and correct after a release leaves the release as it was", async ({ page, request }) => {
  test.slow();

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
          { name: "crate", geometries: ["bbox"], color: "#38bdf8" },
          { name: "barrel", geometries: ["bbox"], color: "#f97316" },
        ],
      },
    }),
    "POST schema/versions",
  );
  const { id: dataset } = await get<{ id: string }>(request, `/projects/${project}/dataset`);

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
  let batch = "";
  await expect
    .poll(async () => {
      const run = await get<{ state: string; batch_id: string | null }>(request, `/ingest-jobs/${ingest.id}`);
      batch = run.batch_id ?? "";
      return run.state;
    })
    .toBe("completed");
  await json(await request.post(`/batches/${batch}/approve`, { headers: headers(), data: {} }), "approve");
  await json(await request.post(`/batches/${batch}/start`, { headers: headers() }), "start");
  const [{ id: job }] = (await get<{ items: { id: string }[] }>(request, `/batches/${batch}/jobs`)).items;
  const assets = (await get<{ items: { id: string }[] }>(request, `/batches/${batch}/assets`)).items.map((a) => a.id);
  expect(assets).toHaveLength(3);
  const [removed, kept, other] = assets;

  await test.step("label every image and complete the batch into the dataset", async () => {
    const written = await request.post(`/jobs/${job}/annotations`, {
      headers: headers(),
      data: assets.map((asset) => ({
        asset_id: asset,
        label_class: "crate",
        geometry: { type: "bbox", x: 20, y: 20, width: 100, height: 80 },
        attributes: {},
        provenance: "human",
      })),
    });
    expect(written.status()).toBe(201);

    await page.goto("./");
    await openBatch(page, PROJECT, BATCH);
    await page.getByTestId(`complete-${BATCH}`).click();
    await page.getByTestId("complete-add").setChecked(true);
    await page.getByTestId("complete-submit").click();
    await expect(page.getByTestId("batch-sheet").getByTestId("batch-phase")).toHaveText("In dataset", {
      timeout: 30_000,
    });
  });

  let v1 = "";
  let v1Manifest = Buffer.alloc(0);
  let v1Export = new Map<string, Buffer>();

  await test.step("publish v1 and record its manifest and export", async () => {
    const release = await json<{ id: string; manifest_hash: string }>(
      await request.post(`/datasets/${dataset}/releases`, { headers: headers(), data: { tag: "v1" } }),
      "publish v1",
    );
    v1 = release.id;
    const manifest = await request.get(`/releases/${v1}/manifest`, { headers: headers() });
    v1Manifest = Buffer.from(await manifest.body());
    v1Export = await exportOf(request, v1);
    expect([...v1Export.keys()].some((name) => /^labels\/.+\.txt$/.test(name))).toBe(true);
  });

  await test.step("remove one asset from the dataset, in the dataset screen", async () => {
    await putAwayPanel(page);
    await openProject(page, PROJECT, "dataset");
    await expect(page.getByTestId("version-working")).toContainText("3");
    await page.getByTestId(`open-${removed}`).click();
    await page.getByTestId("preview-remove").click();
    await expect(page.getByTestId("remove-asset-dialog")).toBeVisible();
    await page.getByTestId("remove-asset-submit").click();

    await expect(page.getByTestId(`open-${removed}`)).toHaveCount(0);
    await expect(page.getByTestId("remove-asset-dialog")).toHaveCount(0);
    await expect(page.getByTestId("version-working")).toContainText("2");
    await expect(page.getByTestId(`open-${kept}`)).toBeVisible();

    const members = await get<{ total: number; items: { id: string }[] }>(request, `/datasets/${dataset}/assets`);
    expect(members.items.map((a) => a.id)).not.toContain(removed);
    expect(members.total).toBe(2);
  });

  await test.step("promote it back from the batch panel, labels intact", async () => {
    await openBatch(page, PROJECT, BATCH);
    await page.getByTestId(`promote-${BATCH}`).click();
    await expect(page.getByTestId(`promoted-${BATCH}`)).toHaveText(/Added 1 \w+ to the dataset/, {
      timeout: 30_000,
    });

    await putAwayPanel(page);
    await page.getByTestId("nav-dataset").click();
    await expect(page.getByTestId(`open-${removed}`)).toBeVisible();
    await expect(page.getByTestId("version-working")).toContainText("3");
    expect(await labelsOf(request, dataset, removed)).toEqual(["crate"]);
  });

  await test.step("the log names promote, remove and promote, in that order", async () => {
    const log = (await get<{ items: Change[] }>(request, `/datasets/${dataset}/changes`)).items;
    expect(log.map((change) => change.operation)).toEqual(["promote", "remove_asset", "promote"]);
    expect(log[0].subject_ids[0]).toBe(batch);
    expect(log[0].subject_ids.slice(1).sort()).toEqual([...assets].sort());
    expect(log[1].subject_ids).toEqual([removed]);
    expect(log[2].subject_ids).toEqual([batch, removed]);
  });

  await test.step("correct one label through a correction batch and complete it", async () => {
    await openBatch(page, PROJECT, BATCH);
    await page.getByTestId(`correct-${BATCH}`).click();
    await page.getByTestId("correction-submit").click();
    await expect(
      page.getByTestId("batch-sheet").getByRole("heading", { level: 2, name: CORRECTION }),
    ).toBeVisible();

    const batches = await get<{ items: { id: string; name: string }[] }>(request, `/projects/${project}/batches`);
    const correction = batches.items.find((one) => one.name === CORRECTION)?.id ?? "";
    expect(correction).not.toBe("");
    await page.getByTestId("approve-batch").click();
    await expect(page.getByTestId("approve-start")).toBeChecked();
    await page.getByTestId("approve-submit").click();
    await expect(page.getByTestId("batch-sheet").getByTestId("batch-phase")).toHaveText("Labeling");
    const [{ id: fix }] = (await get<{ items: { id: string }[] }>(request, `/batches/${correction}/jobs`)).items;

    const seeded = await get<{ items: { id: string; label_class: string; geometry: object }[] }>(
      request,
      `/jobs/${fix}/assets/${kept}/annotations`,
    );
    expect(seeded.items).toHaveLength(1);
    const [label] = seeded.items;
    const edited = await request.patch(`/jobs/${fix}/annotations`, {
      headers: headers(),
      data: [{ id: label.id, label_class: "barrel", geometry: label.geometry, attributes: {}, provenance: "human" }],
    });
    expect(edited.ok(), `PATCH annotations answered ${edited.status()}`).toBe(true);

    await openBatch(page, PROJECT, CORRECTION, { correction: true });
    await page.getByTestId(`complete-${CORRECTION}`).click();
    await page.getByTestId("complete-add").setChecked(true);
    await page.getByTestId("complete-submit").click();
    await expect(page.getByTestId("batch-sheet").getByTestId("batch-phase")).toHaveText("In dataset", {
      timeout: 30_000,
    });
    await expect(page.getByTestId(`completed-${CORRECTION}`)).toHaveText(/Already in the dataset/, {
      timeout: 30_000,
    });

    expect(await labelsOf(request, dataset, kept)).toEqual(["barrel"]);
    expect(await labelsOf(request, dataset, removed)).toEqual(["crate"]);
    expect(await labelsOf(request, dataset, other)).toEqual(["crate"]);
  });

  await test.step("publish v2: v1 is byte-identical and v2 differs", async () => {
    const release = await json<{ id: string }>(
      await request.post(`/datasets/${dataset}/releases`, { headers: headers(), data: { tag: "v2" } }),
      "publish v2",
    );
    const v2 = release.id;

    const manifestAfter = await (await request.get(`/releases/${v1}/manifest`, { headers: headers() })).body();
    expect(manifestAfter.equals(v1Manifest)).toBe(true);
    expectSameEntries(await exportOf(request, v1), v1Export);

    const v2Manifest = await (await request.get(`/releases/${v2}/manifest`, { headers: headers() })).body();
    expect(v2Manifest.equals(v1Manifest)).toBe(false);
    const v2Export = await exportOf(request, v2);
    const changed = [...v1Export].some(([name, bytes]) => !v2Export.get(name)?.equals(bytes));
    expect(changed, "v2's export differs from v1's").toBe(true);

    const log = (await get<{ items: Change[] }>(request, `/datasets/${dataset}/changes`)).items;
    expect(log.map((change) => change.operation)).toEqual(["promote", "remove_asset", "promote"]);
  });
});

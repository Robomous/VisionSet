/**
 * Curating the trunk after a release, against a **real server and a real kernel**, as one
 * flow: images ingested through the browser, labelled and completed into the dataset, a
 * first release published, an asset removed and promoted back, a correction of one label,
 * then a second release published over that open correction with the consent the dialog
 * asks for, and a third once the correction is completed. The first release's manifest
 * and export are unchanged byte for byte throughout, and a member emptied under open work
 * is an ordinary refusal with no consent to give.
 *
 * The project, its schema, the labels and the approvals are built through the API, which is
 * setup; the ingest, the completions, the promotion, the removal, the correction's
 * completion and every publish are made in the browser. The membership log is read from
 * the dataset's Changes panel and from `GET /datasets/{id}/changes`.
 */
import { expect, test, type APIRequestContext } from "@playwright/test";
import {
  attemptPublish,
  images,
  openBatch,
  openProject,
  publishInUi,
  putAwayPanel,
  token,
  zipEntries,
  zipEntry,
} from "./_walk";
import { emptyWorkspace } from "./_workspace";
import { openSection } from "../e2e/_sections";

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

interface Release {
  readonly id: string;
  readonly tag: string;
}

interface Change {
  readonly operation: string;
  readonly subject_ids: string[];
}

async function labelsOf(request: APIRequestContext, dataset: string, asset: string): Promise<string[]> {
  const page = await get<{ items: Stored[] }>(request, `/datasets/${dataset}/assets/${asset}/annotations`);
  return page.items.map((one) => one.label_class);
}

async function releaseOf(request: APIRequestContext, dataset: string, tag: string): Promise<Release> {
  const releases = await get<{ items: Release[] }>(request, `/datasets/${dataset}/releases`);
  const found = releases.items.find((one) => one.tag === tag);
  expect(found, `release ${tag}`).toBeDefined();
  return found as Release;
}

async function manifestOf(request: APIRequestContext, release: string): Promise<Buffer> {
  return Buffer.from(await (await request.get(`/releases/${release}/manifest`, { headers: headers() })).body());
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

  await page.goto("./");
  await openProject(page, PROJECT, "overview");

  await test.step("ingest three images into a new batch, in the browser", async () => {
    await page.getByTestId("overview-ingest").click();
    await expect(page.getByRole("dialog", { name: "Add images" })).toBeVisible();
    await page.getByTestId("file-input").setInputFiles(images());
    await expect(page.getByTestId("chosen")).toContainText("3 images");
    await page.getByTestId("register-source").click();
    await expect(page.getByTestId("source-card")).toBeVisible();
    await page.getByTestId("batch-name").fill(BATCH);
    await page.getByTestId("start-ingest").click();
    await expect(page.getByTestId("run-state")).toHaveText("Done", { timeout: 60_000 });
    await expect(page.getByTestId("run-progress")).toContainText("3 of 3");
    await expect(page.getByTestId("failures")).toHaveCount(0);
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog", { name: "Add images" })).toHaveCount(0);
  });

  const batch =
    (await get<{ items: { id: string; name: string }[] }>(request, `/projects/${project}/batches`)).items.find(
      (one) => one.name === BATCH,
    )?.id ?? "";
  expect(batch).not.toBe("");
  await json(await request.post(`/batches/${batch}/approve`, { headers: headers(), data: {} }), "approve");
  await json(await request.post(`/batches/${batch}/start`, { headers: headers() }), "start");
  const [{ id: fixJob }] = (await get<{ items: { id: string }[] }>(request, `/batches/${batch}/jobs`)).items;
  const assets = (await get<{ items: { id: string }[] }>(request, `/batches/${batch}/assets`)).items.map((a) => a.id);
  expect(assets).toHaveLength(3);
  const [removed, kept, other] = assets;

  await test.step("label every image and complete the batch into the dataset", async () => {
    const written = await request.post(`/jobs/${fixJob}/annotations`, {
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
  let v1Manifest: Buffer = Buffer.alloc(0);
  let v1Export = new Map<string, Buffer>();

  await test.step("publish v1 and record its manifest and export", async () => {
    await publishInUi(page, PROJECT, "v1");
    v1 = (await releaseOf(request, dataset, "v1")).id;
    v1Manifest = await manifestOf(request, v1);
    v1Export = await exportOf(request, v1);
    expect([...v1Export.keys()].some((name) => /^labels\/.+\.txt$/.test(name))).toBe(true);
  });

  await test.step("remove one asset from the dataset, in the dataset screen", async () => {
    await putAwayPanel(page);
    await openProject(page, PROJECT, "dataset");
    await expect(page.getByTestId("dataset-status")).toContainText("Working copy · 3 assets");
    await page.getByTestId(`open-${removed}`).click();
    await page.getByTestId("preview-remove").click();
    await expect(page.getByTestId("remove-asset-dialog")).toBeVisible();
    await page.getByTestId("remove-asset-submit").click();

    await expect(page.getByTestId(`open-${removed}`)).toHaveCount(0);
    await expect(page.getByTestId("remove-asset-dialog")).toHaveCount(0);
    await expect(page.getByTestId("dataset-status")).toContainText("Working copy · 2 assets");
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
    await openSection(page, "dataset");
    await expect(page.getByTestId(`open-${removed}`)).toBeVisible();
    await expect(page.getByTestId("dataset-status")).toContainText("Working copy · 3 assets");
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

  await test.step("the dataset's Changes panel lists the promotions and the removal", async () => {
    await putAwayPanel(page);
    await openProject(page, PROJECT, "dataset");
    await page.getByTestId("version-working").click();
    await page.getByTestId("section-changes").getByRole("button", { name: /Changes/ }).click();
    const panel = page.getByTestId("dataset-changes");
    await expect(panel.getByTestId("change-promote")).toHaveCount(2);
    await expect(panel.getByTestId("change-remove_asset")).toHaveCount(1);
    await expect(panel.getByTestId("change-promote").first()).toContainText(BATCH);
    await expect(panel.getByTestId("change-promote").first()).toContainText("+1 asset");
    await expect(panel.getByTestId("change-promote").last()).toContainText("+3 assets");
    await expect(panel.getByTestId("change-remove_asset")).toContainText("1 asset removed");
  });

  let correction = "";

  await test.step("correct one label through a correction batch, saving the edit and leaving it open", async () => {
    await openBatch(page, PROJECT, BATCH);
    await page.getByTestId(`correct-${BATCH}`).click();
    await page.getByTestId("correction-submit").click();
    await expect(
      page.getByTestId("batch-sheet").getByRole("heading", { level: 2, name: CORRECTION }),
    ).toBeVisible();

    const batches = await get<{ items: { id: string; name: string }[] }>(request, `/projects/${project}/batches`);
    correction = batches.items.find((one) => one.name === CORRECTION)?.id ?? "";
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
  });

  await test.step("publish v2 over the open correction: the dialog asks for consent, and the manifest records it", async () => {
    await attemptPublish(page, PROJECT, "v2");
    const consent = page.getByTestId("publish-consent");
    await expect(consent).toBeVisible();
    await expect(page.getByTestId("publish-error")).toHaveCount(0);
    await expect(page.getByTestId("publish-consent-batches")).toContainText(CORRECTION);
    await expect(page.getByTestId("publish-submit")).toBeDisabled();
    expect((await get<{ items: Release[] }>(request, `/datasets/${dataset}/releases`)).items.map((one) => one.tag)).toEqual(["v1"]);

    await page.getByTestId("publish-consent-checkbox").check();
    await expect(page.getByTestId("publish-submit")).toHaveText("Publish anyway");
    await page.getByTestId("publish-submit").click();
    await expect(page.getByTestId("version-v2")).toBeVisible();

    const manifest = JSON.parse((await manifestOf(request, (await releaseOf(request, dataset, "v2")).id)).toString("utf8")) as {
      unreviewed_consent?: { asset_ids: string[] };
    };
    expect(manifest.unreviewed_consent?.asset_ids.length).toBeGreaterThan(0);
    expect((await manifestOf(request, v1)).equals(v1Manifest)).toBe(true);
  });

  await test.step("complete the correction in the browser", async () => {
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

  await test.step("publish v3 without consent: v1 is byte-identical and v3 differs", async () => {
    await publishInUi(page, PROJECT, "v3");
    const v3 = (await releaseOf(request, dataset, "v3")).id;

    expect((await manifestOf(request, v1)).equals(v1Manifest)).toBe(true);
    expectSameEntries(await exportOf(request, v1), v1Export);

    const v3Manifest = await manifestOf(request, v3);
    expect(v3Manifest.equals(v1Manifest)).toBe(false);
    expect(v3Manifest.toString("utf8")).not.toContain("unreviewed_consent");
    const v3Export = await exportOf(request, v3);
    const changed = [...v1Export].some(([name, bytes]) => !v3Export.get(name)?.equals(bytes));
    expect(changed, "v3's export differs from v1's").toBe(true);

    const log = (await get<{ items: Change[] }>(request, `/datasets/${dataset}/changes`)).items;
    expect(log.map((change) => change.operation)).toEqual(["promote", "remove_asset", "promote"]);
  });

  await test.step("a member emptied under open work is an ordinary refusal with no consent to give", async () => {
    const emptying = await json<{ id: string }>(
      await request.post(`/batches/${batch}/corrections`, {
        headers: headers(),
        data: { name: "emptying", asset_ids: [other] },
      }),
      "POST corrections",
    );
    await json(await request.post(`/batches/${emptying.id}/approve`, { headers: headers(), data: {} }), "approve");
    await json(await request.post(`/batches/${emptying.id}/start`, { headers: headers() }), "start");
    const [{ id: fixJob }] = (await get<{ items: { id: string }[] }>(request, `/batches/${emptying.id}/jobs`)).items;
    const stored = await get<{ items: Stored[] }>(request, `/jobs/${fixJob}/assets/${other}/annotations`);
    expect(stored.items).toHaveLength(1);
    const deletion = await request.delete(`/jobs/${fixJob}/annotations`, {
      headers: headers(),
      params: { id: stored.items[0].id },
    });
    expect(deletion.status()).toBe(204);

    await attemptPublish(page, PROJECT, "v4");
    await expect(page.getByTestId("publish-error")).toContainText("lost all their labels");
    await expect(page.getByTestId("publish-error")).not.toContainText("RELEASE_HAS_DELETED_LABELS");
    await expect(page.getByTestId("publish-consent")).toHaveCount(0);
    await expect(page.getByTestId("publish-consent-checkbox")).toHaveCount(0);

    const consented = await request.post(`/datasets/${dataset}/releases`, {
      headers: headers(),
      data: { tag: "v4", allow_unreviewed: true },
    });
    expect(consented.status()).toBe(409);
    expect(((await consented.json()) as { code: string }).code).toBe("RELEASE_HAS_DELETED_LABELS");
    await page.getByTestId("publish-dialog").getByRole("button", { name: "Cancel" }).click();
    expect((await get<{ items: Release[] }>(request, `/datasets/${dataset}/releases`)).items.map((one) => one.tag).sort()).toEqual(
      ["v1", "v2", "v3"],
    );
  });
});

/**
 * Auto-label for a model that tags whole images, in a real browser.
 *
 * `preLabel.test.tsx` and `projectPreLabel.test.tsx` prove the dialog's
 * controls and bodies in jsdom. What only a browser shows is that the whole
 * chain holds on a rendered Overview: the model the schema allows is the one
 * offered, the policy and floor reach the request the server would receive,
 * and what the run wrote shows up where a person reviews it.
 *
 * ## The wire is stubbed and the screen is not
 *
 * Everything is routed under `/api/`, `_wire.ts`'s rule, and the generated
 * runtime checks reject a body that is missing a required field. The stubbed
 * kernel moves as the requests land: the launch is what turns untouched frames
 * into frames drafted by a model, so a dialog that never sent it shows nothing.
 */

import { expect, test, type Page, type Request } from "@playwright/test";
import { batchActions, jobActions, projectDigest, type Wire } from "./_wire";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const BATCH = "22222222-2222-4222-8222-222222222222";
const JOB = "33333333-3333-4333-8333-333333333333";
const DATASET = "44444444-4444-4444-8444-444444444444";
const TAGGER = "55555555-5555-4555-8555-555555555555";
const DETECTOR = "66666666-6666-4666-8666-666666666666";
const RUN = "77777777-7777-4777-8777-777777777777";
const NAME = "drive-01";

const UNTOUCHED = {
  total: 48,
  unannotated: 48,
  pre_labeled: 0,
  annotated: 0,
  review_pending: 0,
  accepted: 0,
  skipped: 0,
} satisfies Wire["ProgressCounts"];

const DRAFTED = { ...UNTOUCHED, unannotated: 0, pre_labeled: 48 } satisfies Wire["ProgressCounts"];

function connection(id: string, name: string, modelId: string, offer: Wire["OfferOut"]): Wire["ConnectionOut"] {
  return {
    id,
    name,
    connection_type: "local",
    model_id: modelId,
    model_revision: "main",
    device: "cpu",
    precision: "fp32",
    endpoint_url: null,
    provider_id: "stub",
    credential_env: null,
    origin: "huggingface",
    setup_state: "ready",
    allowed_actions: ["update", "delete"],
    capabilities: [offer.prompt] as never,
    produces: offer.produces,
    download: null,
    integrity_check: null,
    weights_cache: null,
    offers: [offer],
    created_at: "2026-08-08T00:00:00Z",
    updated_at: "2026-08-08T00:00:00Z",
  } as Wire["ConnectionOut"];
}

const TAG_OFFER = { task: "classify", prompt: "text_detect", produces: ["classification_tag"], modality: "image" } as Wire["OfferOut"];
const BOX_OFFER = { task: "detect", prompt: "text_detect", produces: ["bbox"], modality: "image" } as Wire["OfferOut"];

interface Options {
  readonly schema: readonly (readonly Wire["GeometryType"][])[];
  readonly connections: readonly Wire["ConnectionOut"][];
}

async function serveApi(page: Page, sent: Request[], options: Options): Promise<void> {
  let drafted = false;
  const schema = {
    project_id: PROJECT,
    version: 3,
    classes: options.schema.map((geometries, index) => ({
      name: geometries.includes("classification_tag") ? `scene-${index}` : `vehicle-${index}`,
      geometries: [...geometries],
      color: "#38bdf8",
      attributes: [],
    })),
  } satisfies Wire["SchemaVersionOut"];

  const batchOut = (): Wire["BatchOut"] => {
    const counts = drafted ? DRAFTED : UNTOUCHED;
    return {
      id: BATCH,
      project_id: PROJECT,
      name: NAME,
      state: "in_annotation",
      schema_version: 3,
      asset_count: 48,
      progress: counts,
      allowed_actions: batchActions("in_annotation", { settled: false }),
      modalities: ["image"],
      promoted_asset_count: 0,
      parent_batch_id: null,
      pre_label_run: null,
    };
  };

  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const method = request.method();
    const path = new URL(request.url()).pathname.replace(/^\/api/, "");

    if (path === "/session") return route.fulfill({ json: { issued: false } });
    sent.push(request);

    if (path === "/projects") {
      return route.fulfill({
        json: {
          items: [{ id: PROJECT, name: "road-signs", description: null, thumbnail_asset_id: null, thumbnail_hash: null, created_at: null, digest: projectDigest() }],
          total: 1,
        } satisfies Wire["ProjectPage"],
      });
    }
    if (path === `/projects/${PROJECT}`) {
      return route.fulfill({
        json: { id: PROJECT, name: "road-signs", description: null, thumbnail_asset_id: null, thumbnail_hash: null, created_at: null } satisfies Wire["ProjectOut"],
      });
    }
    if (path === `/projects/${PROJECT}/schema` || path === `/projects/${PROJECT}/schema/versions/3`) {
      return route.fulfill({ json: schema });
    }
    if (path === `/projects/${PROJECT}/schema/versions`) {
      return route.fulfill({ json: { items: [schema], total: 1 } satisfies Wire["SchemaVersionPage"] });
    }
    if (path === `/projects/${PROJECT}/dataset`) {
      return route.fulfill({
        json: { id: DATASET, project_id: PROJECT, name: "road-signs", description: null } satisfies Wire["DatasetOut"],
      });
    }
    if (path === `/datasets/${DATASET}/stats`) {
      return route.fulfill({
        json: { dataset_id: DATASET, asset_count: 0, annotated_asset_count: 0, annotation_count: 0, classes: [] } satisfies Wire["DatasetStatsOut"],
      });
    }
    if (path === `/projects/${PROJECT}/stats`) {
      return route.fulfill({
        json: {
          project_id: PROJECT,
          asset_count: 48,
          annotated_asset_count: 0,
          annotation_count: 0,
          class_count: options.schema.length,
          annotated_pct: 0,
          classes: [],
          last_ingest_at: null,
        } satisfies Wire["ProjectStatsOut"],
      });
    }
    if (path === `/projects/${PROJECT}/batches`) {
      return route.fulfill({ json: { items: [batchOut()], total: 1 } satisfies Wire["BatchPage"] });
    }
    if (path === "/inference/connections") {
      return route.fulfill({ json: { items: options.connections, total: options.connections.length } });
    }
    if (path === "/inference/providers") return route.fulfill({ json: { items: [], total: 0 } });

    if (method === "GET" && path === `/batches/${BATCH}/pre-label`) {
      const tagging = new URL(request.url()).searchParams.get("task") === "classify";
      return route.fulfill({
        json: {
          schema_version: 3,
          asked_classes: schema.classes.filter((one) => one.geometries.includes(tagging ? "classification_tag" : "bbox")).map((one) => one.name),
          schema_pinned: true,
          produces: tagging ? ["classification_tag"] : ["bbox"],
          excluded_classes: schema.classes
            .filter((one) => !one.geometries.includes(tagging ? "classification_tag" : "bbox"))
            .map((one) => ({ name: one.name, reasons: ["no_producible_geometry"], conflicts_with: [] })),
          prompt: "text_detect",
          tasks: [tagging ? "classify" : "detect"],
          class_geometries: [],
        } satisfies Wire["PreLabelPlanOut"],
      });
    }
    if (method === "POST" && path === `/projects/${PROJECT}/batches/pre-label`) {
      drafted = true;
      return route.fulfill({
        status: 202,
        json: {
          items: [
            {
              batch_id: BATCH,
              batch_name: NAME,
              annotation_job_id: JOB,
              joined: false,
              job: {
                id: RUN,
                type: "annotation.pre_label",
                state: "queued",
                processed: 0,
                total: 48,
                failures: [],
                error: null,
                error_code: null,
                result: {},
                cancel_requested: false,
                attempt: 0,
                created_at: "2026-12-05T00:00:00Z",
                started_at: null,
                finished_at: null,
              },
            },
          ],
          total: 1,
        },
      });
    }
    if (method === "GET" && path === `/batches/${BATCH}`) return route.fulfill({ json: batchOut() });
    if (path === `/batches/${BATCH}/jobs`) {
      const job = {
        id: JOB,
        batch_id: BATCH,
        state: "in_progress",
        asset_count: 48,
        allowed_actions: jobActions("in_progress"),
        assignee: null,
        pre_label_run: null,
      } satisfies Wire["JobOut"];
      return route.fulfill({ json: { items: [job], total: 1 } satisfies Wire["JobPage"] });
    }
    if (method === "GET" && /^\/jobs\/[^/]+\/progress$/.test(path)) {
      return route.fulfill({ json: (drafted ? DRAFTED : UNTOUCHED) satisfies Wire["ProgressCounts"] });
    }
    return route.fulfill({ json: { items: [], total: 0 } satisfies Wire["AssetPage"] });
  });
}

async function openDialog(page: Page, sent: Request[], options: Options): Promise<void> {
  await serveApi(page, sent, options);
  await page.goto(`/projects/${PROJECT}/overview`);
  await page.getByTestId("token-input").fill("a-token");
  await page.getByTestId("token-submit").click();
  await page.getByTestId("prelabel-offer-start").click();
  await expect(page.getByTestId("project-prelabel-dialog")).toBeVisible();
}

function launches(sent: Request[]): Request[] {
  return sent.filter((one) => one.method() === "POST" && new URL(one.url()).pathname.endsWith("/batches/pre-label"));
}

const TAG_SCHEMA: Wire["GeometryType"][][] = [["classification_tag"], ["classification_tag"]];

test("a model that tags whole images is asked for a policy and an optional floor, and its tags reach review", async ({ page }) => {
  const sent: Request[] = [];
  await openDialog(page, sent, {
    schema: TAG_SCHEMA,
    connections: [connection(TAGGER, "siglip-2", "google/siglip2-base-patch16-224", TAG_OFFER)],
  });
  const dialog = page.getByTestId("project-prelabel-dialog");

  await expect(dialog.getByTestId("prelabel-policy")).toBeVisible();
  await expect(dialog.getByText("Minimum prompt affinity")).toHaveCount(0);
  await expect(dialog.getByTestId("prelabel-confidence")).toHaveValue("");
  await expect(dialog).toContainText("raw similarity, not probabilities");
  await expect(dialog.getByTestId("prelabel-policy-multi_label")).toHaveAttribute("data-state", "on");

  await dialog.getByTestId("prelabel-policy-single_label").click();
  await expect(dialog).toContainText("only the top label");
  await dialog.getByTestId("prelabel-confidence").fill("2");
  await expect(dialog.getByTestId("project-prelabel-start")).toBeDisabled();
  await dialog.getByTestId("prelabel-confidence").fill("0.02");
  await expect(dialog.getByTestId("project-prelabel-start")).toBeEnabled();

  await dialog.getByTestId("project-prelabel-start").click();
  await expect(dialog.getByTestId("project-prelabel-result")).toContainText(NAME);
  expect(launches(sent)).toHaveLength(1);
  expect(launches(sent)[0]!.postDataJSON()).toEqual({
    connection_id: TAGGER,
    minimum_confidence: 0.02,
    batch_ids: [BATCH],
    task: "classify",
    label_policy: "single_label",
  });

  await dialog.getByRole("button", { name: "Close" }).first().click();
  await page.goto(`/projects/${PROJECT}/overview?batch=${BATCH}`);
  await page.getByTestId("batch-sheet").locator("[data-progress-trigger]").first().focus();
  await expect(page.getByTestId("progress-card")).toContainText("48drafted by a model");
});

test("an empty floor leaves minimum_confidence off the request", async ({ page }) => {
  const sent: Request[] = [];
  await openDialog(page, sent, {
    schema: TAG_SCHEMA,
    connections: [connection(TAGGER, "siglip-2", "google/siglip2-base-patch16-224", TAG_OFFER)],
  });

  await page.getByTestId("project-prelabel-start").click();
  await expect(page.getByTestId("project-prelabel-result")).toBeVisible();
  expect(launches(sent)[0]!.postDataJSON()).toEqual({
    connection_id: TAGGER,
    batch_ids: [BATCH],
    task: "classify",
    label_policy: "multi_label",
  });
});

test("a detector keeps its affinity field and sends neither task nor policy", async ({ page }) => {
  const sent: Request[] = [];
  await openDialog(page, sent, {
    schema: [["bbox"]],
    connections: [connection(DETECTOR, "grounding-dino", "some/grounding-model", BOX_OFFER)],
  });
  const dialog = page.getByTestId("project-prelabel-dialog");

  await expect(dialog.getByText("Minimum prompt affinity")).toBeVisible();
  await expect(dialog.getByTestId("prelabel-confidence")).toHaveValue("0.35");
  await expect(dialog.getByTestId("prelabel-policy")).toHaveCount(0);

  await dialog.getByTestId("project-prelabel-start").click();
  await expect(dialog.getByTestId("project-prelabel-result")).toBeVisible();
  expect(launches(sent)[0]!.postDataJSON()).toEqual({
    connection_id: DETECTOR,
    minimum_confidence: 0.35,
    batch_ids: [BATCH],
  });
});

test("a tagger is refused for a schema with no image-level class, with the reason", async ({ page }) => {
  const sent: Request[] = [];
  await openDialog(page, sent, {
    schema: [["bbox"]],
    connections: [connection(TAGGER, "siglip-2", "google/siglip2-base-patch16-224", TAG_OFFER)],
  });
  const dialog = page.getByTestId("project-prelabel-dialog");

  await expect(dialog.getByTestId("prelabel-no-connections")).toBeVisible();
  await expect(dialog.getByTestId("prelabel-unavailable")).toContainText("Classify from words");
  await expect(dialog.getByTestId("project-prelabel-start")).toBeDisabled();
  expect(launches(sent)).toHaveLength(0);
});

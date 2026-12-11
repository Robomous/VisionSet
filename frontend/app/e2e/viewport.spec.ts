/**
 * The annotator's minimum viewport, in a browser.
 *
 * jsdom has no widths, so the unit tests stub `matchMedia` and can only assert
 * what the component does with an answer. **This suite sets real viewport sizes**
 * and is therefore the only place the boundary itself is checked — including that
 * the floor is inclusive, which is one pixel of behaviour no stub can see.
 *
 * The other half is criterion 4: **nothing else gains a floor.** Lists, forms and
 * the batch's panel are usable on a phone and stay that way, so a scenario drives them
 * at 390px and asserts they render as normal.
 */

import { expect, test, type Page } from "@playwright/test";
import { assetActions, batchActions, jobActions, projectDigest, type Wire } from "./_wire";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const BATCH = "22222222-2222-4222-8222-222222222222";
const JOB = "33333333-3333-4333-8333-333333333333";

/** A standard iPad in portrait, and Tailwind's `md`. Kept in step by hand with
 *  `ANNOTATOR_MIN_VIEWPORT_PX`, which a scenario below asserts against the DOM. */
const FLOOR = 768;

/** iPhone 12/13/14 in portrait — the case the issue was filed about. */
const PHONE = { width: 390, height: 844 };

const NO_PROGRESS = {
  unannotated: 1,
  pre_labeled: 0,
  annotated: 0,
  skipped: 0,
  review_pending: 0,
  accepted: 0,
  total: 1,
} satisfies Wire["ProgressCounts"];

const SCHEMA = {
  project_id: PROJECT,
  version: 1,
  classes: [{ name: "vehicle", geometries: ["bbox"], color: "#38bdf8", attributes: [] }],
} satisfies Wire["SchemaVersionOut"];

const PIXEL = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

const ASSET = {
  id: "asset-1",
  project_id: PROJECT,
  modality: "image",
  point_cloud: null,
  group_label: null,
  has_depth: false,
  content_hash: "abcdef01abcdef01",
  width: 640,
  height: 480,
  format: "png",
  source_id: null,
  frame_index: 0,
  frame_timestamp: null,
  thumbnail_hash: null,
  ingested_at: null,
  job_id: JOB,
  progress: "unannotated",
  allowed_actions: assetActions("unannotated"),
  annotation_count: 0,
  min_confidence: null,
  model_count: 0,
  unscored_model_count: 0,
  classes: [],
  model_classes: [],
  bulk_confirmed: false,
  withheld_actions: [],
  observed: [],
} satisfies Wire["BatchAssetOut"];

async function serveApi(page: Page): Promise<void> {
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, "");
    if (path === "/session") return route.fulfill({ json: { issued: false } });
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
    if (path === `/jobs/${JOB}`) {
      return route.fulfill({
        json: {
          id: JOB,
          batch_id: BATCH,
          state: "in_progress",
          asset_count: 1,
          allowed_actions: jobActions("in_progress"),
          assignee: null,
          pre_label_run: null,
        } satisfies Wire["JobOut"],
      });
    }
    if (path === `/jobs/${JOB}/progress`) return route.fulfill({ json: NO_PROGRESS });
    if (path === `/batches/${BATCH}` || path === `/projects/${PROJECT}/batches`) {
      const batch = {
        id: BATCH,
        project_id: PROJECT,
        name: "drive-01",
        state: "in_annotation",
        schema_version: 1,
        allowed_actions: batchActions("in_annotation", { settled: false }),
        modalities: ["image"],
        promoted_asset_count: 0,
        parent_batch_id: null,
        pre_label_run: null,
        asset_count: 1,
        progress: NO_PROGRESS,
      } satisfies Wire["BatchOut"];
      // The batch's panel opens from the project's listing, which is what finds the
      // batch the address names — so the listing is as much this stub's as the read.
      return route.fulfill({
        json:
          path === `/batches/${BATCH}`
            ? batch
            : ({ items: [batch], total: 1 } satisfies Wire["BatchPage"]),
      });
    }
    if (path.endsWith("/schema/versions/1") || path === `/projects/${PROJECT}/schema`) {
      return route.fulfill({ json: SCHEMA });
    }
    // What the Overview reads before it draws the batches beside which the panel opens.
    if (path === `/projects/${PROJECT}/stats`) {
      return route.fulfill({
        json: {
          project_id: PROJECT,
          asset_count: 1,
          annotated_asset_count: 0,
          annotation_count: 0,
          class_count: 1,
          annotated_pct: 0,
          classes: [],
          last_ingest_at: null,
        } satisfies Wire["ProjectStatsOut"],
      });
    }
    if (path === `/batches/${BATCH}/assets`) {
      return route.fulfill({ json: { items: [ASSET], total: 1 } satisfies Wire["BatchAssetPage"] });
    }
    if (path.endsWith("/annotations")) {
      return route.fulfill({ json: { items: [], total: 0 } satisfies Wire["AnnotationPage"] });
    }
    if (path.endsWith("/content")) return route.fulfill({ contentType: "image/png", body: PIXEL });
    return route.fulfill({ json: { items: [], total: 0 } satisfies Wire["AssetPage"] });
  });
}

async function openAt(page: Page, url: string, size: { width: number; height: number }) {
  await page.setViewportSize(size);
  await serveApi(page);
  await page.goto(url);
  await page.getByTestId("token-input").fill("a-token");
  await page.getByTestId("token-submit").click();
}

test("a phone gets an explanation, not a broken editor", async ({ page }) => {
  await openAt(page, `/jobs/${JOB}`, PHONE);

  const state = page.getByTestId("viewport-too-narrow");
  await expect(state).toBeVisible();
  await expect(state).toContainText(`${FLOOR}px`);

  // Not hidden — absent. `AnnotatorCanvas` measures its pane to derive the fit
  // zoom, so an editor mounted inside a hidden ancestor would come back holding a
  // zoom nobody chose the moment the window widened.
  await expect(page.getByTestId("annotation-page")).toHaveCount(0);
  await expect(page.getByTestId("annotator-canvas")).toHaveCount(0);
  await expect(page.getByTestId("tool-palette")).toHaveCount(0);
});

test("the explanation offers the way back that a phone has no rail for", async ({ page }) => {
  await openAt(page, `/jobs/${JOB}`, PHONE);

  const back = page.getByRole("link", { name: "Back to the batch" });
  await expect(back).toHaveAttribute("href", `/projects/${PROJECT}/overview?batch=${BATCH}`);
  await back.click();
  // The batch is a panel on the Overview, so the way back is the Overview with that
  // batch open — and on a phone the panel is a sheet, which has to be what is showing.
  await expect(page).toHaveURL(new RegExp(`/projects/${PROJECT}/overview\\?batch=${BATCH}$`));
  await expect(page.getByTestId("batch-sheet")).toBeVisible();
  await expect(page.getByTestId("batch-sheet").getByRole("heading", { level: 2, name: "drive-01" })).toBeVisible();
});

test("the floor is inclusive: exactly at it, the editor opens", async ({ page }) => {
  // The one pixel of behaviour no stub can see. `min-width: 768px` matches at
  // 768, and a floor spelled `max-width: 767px` would be the same boundary
  // written twice and would drift the first time it moved.
  await openAt(page, `/jobs/${JOB}`, { width: FLOOR, height: 900 });

  await expect(page.getByTestId("annotation-page")).toBeVisible();
  await expect(page.getByTestId("viewport-too-narrow")).toHaveCount(0);
});

test("one pixel under it, the editor does not", async ({ page }) => {
  await openAt(page, `/jobs/${JOB}`, { width: FLOOR - 1, height: 900 });

  await expect(page.getByTestId("viewport-too-narrow")).toBeVisible();
  await expect(page.getByTestId("annotation-page")).toHaveCount(0);
});

test("it follows the viewport live, so widening the window opens the editor", async ({ page }) => {
  // The whole reason this is `matchMedia` and not a user-agent read: rotating a
  // tablet, dragging a desktop window, or opening devtools all cross this
  // boundary without changing the device.
  await openAt(page, `/jobs/${JOB}`, { width: FLOOR - 1, height: 900 });
  await expect(page.getByTestId("viewport-too-narrow")).toBeVisible();

  await page.setViewportSize({ width: 1280, height: 900 });
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  await expect(page.getByTestId("viewport-too-narrow")).toHaveCount(0);

  // …and back, without a reload. A one-shot read on mount would pass the first
  // half of this scenario and fail here.
  await page.setViewportSize({ width: FLOOR - 1, height: 900 });
  await expect(page.getByTestId("viewport-too-narrow")).toBeVisible();
});

test("nothing else gains a floor", async ({ page }) => {
  // Criterion 4. Lists, forms and the batch's panel are usable on a phone and stay
  // that way — a floor that spread would be a regression dressed as consistency.
  await openAt(page, "/projects", PHONE);
  await expect(page.getByTestId("projects-screen")).toBeVisible();
  await expect(page.getByTestId("viewport-too-narrow")).toHaveCount(0);

  await page.goto(`/projects/${PROJECT}/overview?batch=${BATCH}`);
  await expect(page.getByTestId("batch-sheet")).toBeVisible();
  await expect(page.getByTestId("viewport-too-narrow")).toHaveCount(0);
});

/**
 * The classification review queue's gallery at tablet width, which needs a browser's
 * layout. The keys, filters and per-tag review are `ui-core`'s `reviewNavigation.test.tsx`.
 *
 * `_wireApiStub.ts` serves the editor; this spec layers the job's frames on top —
 * a tag-only schema, four frames with the summary fields the wire now carries,
 * and a finished pre-label run — and falls back to the stub for everything else.
 */

import { expect, test, type Page, type Request } from "@playwright/test";

import { assetActions, assetWithheld, jobActions, type Wire } from "./_wire";
import { BATCH, JOB, PROJECT, progressStore, serveApi } from "./_wireApiStub";

interface Tag {
  readonly name: string;
  readonly model: boolean;
  readonly score: number | null;
}

const FRAMES: readonly { readonly id: string; readonly tags: readonly Tag[] }[] = [
  { id: "asset-1", tags: [{ name: "cat", model: true, score: 0.31 }, { name: "indoor", model: false, score: null }] },
  { id: "asset-2", tags: [{ name: "dog", model: false, score: null }] },
  { id: "asset-3", tags: [{ name: "dog", model: true, score: 0.82 }] },
  { id: "asset-4", tags: [] },
];

const SCHEMA = {
  project_id: PROJECT,
  version: 3,
  classes: ["cat", "dog", "indoor"].map((name) => ({ name, geometries: ["classification_tag" as const], color: null, attributes: [] })),
} satisfies Wire["SchemaVersionOut"];

function seeded(): Wire["AnnotationOut"][] {
  return FRAMES.flatMap((frame) =>
    frame.tags.map((tag) => ({
      id: `${frame.id}-${tag.name}`,
      asset_id: frame.id,
      label_class: tag.name,
      geometry: { type: "classification_tag" as const },
      schema_version: 3,
      attributes: {},
      provenance: tag.model ? ("model" as const) : ("human" as const),
      model_ref: tag.model ? "google/siglip2-base-patch16-224@main" : null,
      confidence: tag.score,
      job_id: JOB,
      inference: null,
    })),
  );
}

function batchAsset(index: number, progress: Wire["AssetProgress"]): Wire["BatchAssetOut"] {
  const frame = FRAMES[index]!;
  const model = frame.tags.filter((tag) => tag.model);
  const scores = model.flatMap((tag) => (tag.score === null ? [] : [tag.score]));
  return {
    id: frame.id,
    project_id: PROJECT,
    modality: "image",
    point_cloud: null,
    group_label: null,
    has_depth: false,
    content_hash: `${index}`.repeat(8) + "abcdef",
    width: 640,
    height: 480,
    format: "png",
    source_id: null,
    frame_index: index,
    frame_timestamp: null,
    thumbnail_hash: "ab".repeat(32),
    ingested_at: null,
    job_id: JOB,
    progress,
    allowed_actions: assetActions(progress, { batchState: "in_annotation", jobState: "in_progress" }),
    withheld_actions: assetWithheld(progress, { batchState: "in_annotation", jobState: "in_progress" }),
    annotation_count: frame.tags.length,
    model_count: model.length,
    unscored_model_count: model.filter((tag) => tag.score === null).length,
    min_confidence: scores.length === 0 ? null : Math.min(...scores),
    classes: [...new Set(frame.tags.map((tag) => tag.name))].sort(),
    model_classes: [...new Set(model.map((tag) => tag.name))].sort(),
    bulk_confirmed: false,
    observed: [],
  };
}

async function openReviewJob(page: Page, sent: Request[]): Promise<void> {
  const progress = progressStore({
    "asset-1": "pre_labeled",
    "asset-2": "annotated",
    "asset-3": "pre_labeled",
    "asset-4": "unannotated",
  });
  await serveApi(page, sent, progress, undefined, undefined, seeded());
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^\/api/, "");
    if (request.method() !== "GET") return route.fallback();
    if (path.endsWith("/schema/versions/3")) return route.fulfill({ json: SCHEMA });
    if (path === `/batches/${BATCH}/assets` || (path.endsWith("/assets") && path.startsWith("/batches"))) {
      const items = FRAMES.map((frame, index) => batchAsset(index, progress.get(frame.id) ?? "unannotated"));
      return route.fulfill({ json: { items, total: items.length } satisfies Wire["BatchAssetPage"] });
    }
    if (path === `/jobs/${JOB}`) {
      return route.fulfill({
        json: {
          id: JOB,
          batch_id: BATCH,
          state: "in_progress",
          asset_count: FRAMES.length,
          allowed_actions: jobActions("in_progress", { batchState: "in_annotation", settled: false }),
          assignee: null,
          pre_label_run: {
            annotation_job_id: "77777777-7777-4777-8777-777777777777",
            job_id: JOB,
            state: "succeeded",
            assets_processed: FRAMES.length,
            assets_total: FRAMES.length,
            assets_labeled: 2,
            assets_protected: 0,
            owner: null,
            owner_liveness: null,
            annotations_replaced: 0,
            regions_discarded: 0,
            regions_out_of_bounds: 0,
            stopped_early: false,
            error: null,
            error_code: null,
          },
        } satisfies Wire["JobOut"],
      });
    }
    return route.fallback();
  });
  await page.goto(`/jobs/${JOB}`);
  await page.getByTestId("token-input").fill("a-token");
  await page.getByTestId("token-submit").click();
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  await expect(page.getByTestId("asset-position")).toHaveText("Frame 1 of 4");
}

async function pressOnCanvas(page: Page, key: string): Promise<void> {
  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press(key);
}

test("the gallery's review controls fit an 820px tablet without overflowing", async ({ page }) => {
  await page.setViewportSize({ width: 820, height: 1180 });
  await openReviewJob(page, []);

  await pressOnCanvas(page, "g");
  const gallery = page.getByTestId("frame-gallery");
  await expect(gallery.getByTestId("frame-filters")).toBeVisible();
  const box = await gallery.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.x).toBeGreaterThanOrEqual(0);
  expect(box!.x + box!.width).toBeLessThanOrEqual(820);
  for (const id of ["frame-filter-class", "frame-filter-provenance", "frame-filter-threshold", "review-next-unsettled", "review-next-low-score"]) {
    const control = await gallery.getByTestId(id).boundingBox();
    expect(control, id).not.toBeNull();
    expect(control!.x + control!.width, id).toBeLessThanOrEqual(box!.x + box!.width);
  }
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);
});

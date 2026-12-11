/**
 * The classification review queue, in a real browser: the next-to-review
 * keys on the save-first path, the gallery's class and provenance filters,
 * per-tag accept and reject, and a frame where the model predicted nothing.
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

function progressWrites(sent: Request[]): Request[] {
  return sent.filter((one) => one.method() === "PUT" && new URL(one.url()).pathname.endsWith("/progress"));
}

test("U walks the frames still needing review, L finds a low score, and the gallery filters narrow both", async ({ page }) => {
  const sent: Request[] = [];
  await openReviewJob(page, sent);
  const position = page.getByTestId("asset-position");

  await pressOnCanvas(page, "u");
  await expect(position).toHaveText("Frame 3 of 4");
  await pressOnCanvas(page, "u");
  await expect(position).toHaveText("Frame 4 of 4");
  await pressOnCanvas(page, "u");
  await expect(position).toHaveText("Frame 1 of 4");

  // Frame 1 is the only one under 0.50, so there is nowhere else to go: a sentence, no move.
  await pressOnCanvas(page, "l");
  await expect(page.getByTestId("review-nav-none")).toHaveText("No other frame has a model score below 0.50 in this job.");
  await expect(position).toHaveText("Frame 1 of 4");

  await pressOnCanvas(page, "g");
  const gallery = page.getByTestId("frame-gallery");
  await expect(gallery.getByTestId("review-count-need")).toHaveText("3 need review");
  await gallery.getByTestId("frame-filter-threshold").fill("0.9");
  await expect(gallery.getByTestId("review-count-low")).toHaveText("2 low score");
  await gallery.getByTestId("review-next-low-score").click();
  await expect(position).toHaveText("Frame 3 of 4");

  await pressOnCanvas(page, "g");
  await gallery.getByTestId("frame-filter-class").selectOption("dog");
  await gallery.getByTestId("frame-filter-provenance").selectOption("model");
  await expect(gallery.locator("[data-frame]")).toHaveCount(1);
  await expect(gallery.getByTestId("frame-filter-chips")).toContainText("Class: dog");
  await expect(gallery.getByTestId("frame-asset-3")).toContainText("Model-labeled, not yet reviewed");
  // The filter outlives the frame: U now has nowhere else to go inside it.
  await page.keyboard.press("Escape");
  await pressOnCanvas(page, "u");
  await expect(page.getByTestId("review-nav-none")).toHaveText("No other frame needs review within the gallery's filters.");
  await expect(position).toHaveText("Frame 3 of 4");
  expect(progressWrites(sent)).toEqual([]);
});

test("rejecting a model tag keeps the person's, and an empty prediction never settles the frame", async ({ page }) => {
  const sent: Request[] = [];
  await openReviewJob(page, sent);

  await page.getByTestId("frame-tags").click();
  const popover = page.getByTestId("tags-popover");
  await expect(popover.getByTestId("tag-score-cat")).toHaveText("score 0.31");
  await expect(popover.getByTestId("tag-review-indoor")).toContainText("Person");

  await popover.getByTestId("tag-reject-cat").click();
  await expect(popover.getByTestId("tag-review-cat")).toHaveCount(0);
  await expect(page.getByTestId("frame-tags").getByTestId("frame-tag-chip-indoor")).toBeVisible();
  await expect(page.getByTestId("frame-tags").getByTestId("frame-tag-chip-cat")).toHaveCount(0);
  await page.keyboard.press("Escape");

  // Saved on the way out, and only the model's tag went.
  await pressOnCanvas(page, "End");
  await expect(page.getByTestId("asset-position")).toHaveText("Frame 4 of 4");
  const deletes = sent.filter((one) => one.method() === "DELETE" && new URL(one.url()).pathname.endsWith("/annotations"));
  expect(deletes.flatMap((one) => new URL(one.url()).searchParams.getAll("id"))).toEqual(["asset-1-cat"]);

  await page.getByTestId("frame-tags").click();
  await expect(page.getByTestId("tags-popover").getByTestId("tag-predicted-nothing")).toContainText("That is not a review");
  await page.keyboard.press("Escape");
  await pressOnCanvas(page, "g");
  await expect(page.getByTestId("frame-gallery").getByTestId("frame-asset-4")).toContainText("Model predicted nothing");
  expect(progressWrites(sent).filter((one) => new URL(one.url()).pathname.includes("asset-4"))).toEqual([]);
});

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

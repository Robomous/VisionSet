/**
 * The project's section toolbar: where it is, where it is not, and what it
 * becomes below `lg`.
 *
 * Everything here is a browser fact. Which layout renders is a `matchMedia`
 * answer, so a jsdom test sees the wide one whatever the CSS says; and "one
 * filled control per view" is a claim about a computed colour, not a class
 * string — a `bg-primary` that Tailwind never compiled would pass a class
 * assertion and paint nothing.
 */

import { expect, test, type Page } from "@playwright/test";
import { assetActions, batchActions, jobActions, projectDigest, type Wire } from "./_wire";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const BATCH = "22222222-2222-4222-8222-222222222222";
const DATASET = "44444444-4444-4444-8444-444444444444";
const JOB = "33333333-3333-4333-8333-333333333333";

const NO_PROGRESS = {
  unannotated: 0,
  pre_labeled: 0,
  annotated: 0,
  skipped: 0,
  review_pending: 0,
  accepted: 0,
  total: 0,
} satisfies Wire["ProgressCounts"];

const SCHEMA = {
  project_id: PROJECT,
  version: 4,
  classes: [{ name: "vehicle", geometries: ["bbox"], color: "#38bdf8", attributes: [] }],
} satisfies Wire["SchemaVersionOut"];

const OPEN_BATCH = {
  id: BATCH,
  project_id: PROJECT,
  name: "drive-01",
  state: "in_annotation",
  allowed_actions: batchActions("in_annotation", { settled: false }),
  modalities: ["image"],
  promoted_asset_count: 0,
  parent_batch_id: null,
  pre_label_run: null,
  schema_version: 4,
  asset_count: 1,
  progress: { ...NO_PROGRESS, unannotated: 1, total: 1 },
} satisfies Wire["BatchOut"];

/** A 1x1 PNG, so the annotator has real pixels to lay out. */
const PIXEL = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

/** A panel of the open batch's jobs accordion, waiting to be started. */
function pendingJob(id: string): Wire["JobOut"] {
  return {
    id,
    batch_id: BATCH,
    state: "pending",
    assignee: null,
    asset_count: 3,
    allowed_actions: jobActions("pending"),
    pre_label_run: null,
  };
}

/** The project's one image, as the Images section's paged read answers it. */
const PROJECT_ASSET = {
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
} satisfies Wire["AssetOut"];

/**
 * One project, one open batch, and the jobs cut from it — enough for every route
 * this suite visits. The job ids decide where the `Annotate` control lands.
 */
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
    if (path === `/projects/${PROJECT}/schema`) return route.fulfill({ json: SCHEMA });
    if (path === `/projects/${PROJECT}/schema/versions/4`) return route.fulfill({ json: SCHEMA });
    if (path === `/projects/${PROJECT}/batches`) {
      return route.fulfill({ json: { items: [OPEN_BATCH], total: 1 } satisfies Wire["BatchPage"] });
    }
    if (path === `/projects/${PROJECT}/dataset`) {
      return route.fulfill({
        json: { id: DATASET, project_id: PROJECT, name: "road-signs", description: null } satisfies Wire["DatasetOut"],
      });
    }
    if (path === `/datasets/${DATASET}/quality`) {
      return route.fulfill({
        json: {
          version: 1,
          scope: "draft",
          subject_id: DATASET,
          format: null,
          target: null,
          assets: 0,
          issues: [],
          counts: { blocking: 0, warning: 0, info: 0 },
          class_counts: [],
          truncated: false,
          limits: { evidence_per_issue: 20 },
        } satisfies Wire["QualityReportOut"],
      });
    }
    if (path === `/datasets/${DATASET}/stats`) {
      return route.fulfill({
        json: {
          dataset_id: DATASET,
          asset_count: 0,
          annotated_asset_count: 0,
          annotation_count: 0,
          sequenced_asset_count: 0,
          group_labelled_asset_count: 0,
          classes: [],
        } satisfies Wire["DatasetStatsOut"],
      });
    }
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
    if (path === `/batches/${BATCH}/jobs`) {
      return route.fulfill({
        json: { items: [pendingJob(JOB)], total: 1 } satisfies Wire["JobPage"],
      });
    }
    // Every job in the roster, not only the one the annotator opens: the
    // accordion holds its panels shut until all of their counts have answered.
    if (/^\/jobs\/[^/]+\/progress$/.test(path)) {
      return route.fulfill({
        json: { ...NO_PROGRESS, unannotated: 1, total: 1 } satisfies Wire["ProgressCounts"],
      });
    }
    if (path === `/batches/${BATCH}`) return route.fulfill({ json: OPEN_BATCH });
    if (path === `/batches/${BATCH}/assets`) {
      return route.fulfill({
        json: {
          items: [
            {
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
            },
          ],
          total: 1,
        } satisfies Wire["BatchAssetPage"],
      });
    }
    // The Images section's one read: every asset of the project, paged.
    if (path === `/projects/${PROJECT}/assets`) {
      return route.fulfill({
        json: { items: [PROJECT_ASSET], total: 1 } satisfies Wire["AssetPage"],
      });
    }
    if (path.endsWith("/annotations")) {
      return route.fulfill({ json: { items: [], total: 0 } satisfies Wire["AnnotationPage"] });
    }
    if (path.endsWith("/content")) return route.fulfill({ contentType: "image/png", body: PIXEL });
    return route.fulfill({ json: { items: [], total: 0 } satisfies Wire["AssetPage"] });
  });
}

async function openCold(page: Page, url: string): Promise<void> {
  await serveApi(page);
  await page.goto(url);
  await page.getByTestId("token-input").fill("a-token");
  await page.getByTestId("token-submit").click();
}

const SECTIONS = ["overview", "images", "schema", "dataset"] as const;

/** The one heading each section carries for the outline, in the words its tab uses. */
const HEADINGS = { overview: "Overview", images: "Assets", schema: "Classes", dataset: "Dataset" } as const;

/**
 * How many visible controls are filled with the `primary` token, by computed
 * colour. The token's resolved value is read off a probe painted with it, so the
 * comparison is between two strings the same engine produced; a hidden element
 * is not on the page and is not counted.
 */
async function filledControls(page: Page): Promise<number> {
  return page.evaluate(() => {
    const probe = document.createElement("div");
    probe.style.backgroundColor = "var(--primary)";
    document.body.append(probe);
    const primary = getComputedStyle(probe).backgroundColor;
    probe.remove();
    return [...document.querySelectorAll<HTMLElement>("button, a, [role='button']")].filter(
      (element) =>
        element.getClientRects().length > 0 && getComputedStyle(element).backgroundColor === primary,
    ).length;
  });
}

/** What the toolbar says about the open section, after the tabs; Images says nothing. */
const META = {
  overview: "0% labeled · 0 annotations",
  images: null,
  schema: "Version 4 in force",
  dataset: "No releases yet",
} as const;

for (const section of SECTIONS) {
  test(`at lg and above the toolbar renders on ${section}, with its one line and one filled control`, async ({
    page,
  }) => {
    await openCold(page, `/projects/${PROJECT}/${section}`);
    await expect(page.getByTestId("project-screen")).toBeVisible();

    const nav = page.getByTestId("project-nav");
    await expect(nav).toBeVisible();
    await expect(page.getByTestId(`nav-${section}`)).toHaveAttribute("aria-current", "page");
    // The tab strip is not merely hidden at this width; it is not rendered.
    await expect(page.getByTestId("project-tabs")).toHaveCount(0);

    // The toolbar holds controls only: the sections, what the open section
    // offers, and the overflow. Add images is the overflow's first entry on
    // Classes and Dataset; on the Overview it and Annotate are the batches
    // band's, beside the batches, and on Assets it ends the band. The identity is the
    // open-project tab above the toolbar: no eyebrow line is drawn over the
    // content, and no way out, because the toolbar, the tabs and the rail are it.
    const imagesSubject = section === "overview" || section === "images";
    await expect(nav.getByTestId("go-annotate")).toHaveCount(0);
    await expect(nav.getByTestId("go-ingest")).toHaveCount(0);
    await expect(nav.getByTestId("project-menu")).toBeVisible();
    await expect(nav.getByTestId("project-menu")).toHaveAccessibleName("Project actions");
    await expect(page.getByTestId("project-identity")).toHaveCount(0);
    await expect(page.getByTestId("project-title")).toHaveCount(0);
    await expect(page.getByTestId("chip-version")).toHaveCount(0);
    await expect(page.getByTestId("back-link")).toHaveCount(0);
    await expect(page.getByTestId(`open-tab-${PROJECT}`)).toContainText("road-signs");
    // It spans the pane — everything right of the rail — so it lines up with the
    // open-project tabs above it rather than with the capped content column.
    const rail = (await page.getByTestId("app-rail").boundingBox())!;
    const bar = (await nav.boundingBox())!;
    expect(bar.x).toBeCloseTo(rail.x + rail.width, 0);
    expect(bar.width).toBeCloseTo((page.viewportSize()?.width ?? 0) - rail.width, 0);

    // No section header: the tab is the title to the eye, and one heading
    // names the section to the outline. Counted as painted, not class-asserted.
    await expect(page.getByTestId("section-header")).toHaveCount(0);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(HEADINGS[section]);
    await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
    // One Add images where images are the subject, never two. At most one
    // filled control: Assets has none, its Add images being the band's ghost.
    await expect(page.getByTestId("go-ingest")).toHaveCount(imagesSubject ? 1 : 0);
    expect(await filledControls(page)).toBe(section === "images" ? 0 : 1);

    const meta = META[section];
    if (meta === null) {
      // The counts are the last thing the toolbar settles on: after them the
      // absence is an answer rather than a pending query.
      await expect(page.getByTestId("nav-images")).toContainText("1");
      await expect(page.getByTestId("section-meta")).toHaveCount(0);
    } else {
      await expect(nav.getByTestId("section-meta")).toHaveText(meta);
      await expect(page.getByTestId("section-meta")).toHaveCount(1);
    }
  });
}

test("on the overview Add images and Annotate end the batches band: a ghost icon, then the filled control", async ({
  page,
}) => {
  await openCold(page, `/projects/${PROJECT}/overview`);
  const band = page.getByTestId("overview-batches");
  const annotate = band.getByTestId("go-annotate");
  await expect(annotate).toBeVisible();
  await expect(annotate).toHaveText("Annotate");
  await expect(annotate).toHaveClass(/bg-primary/);
  const add = band.getByTestId("go-ingest");
  await expect(add).toHaveAccessibleName("Add images");
  await expect(add).toHaveText("");
  await expect(add).not.toHaveClass(/bg-primary/);
  // Once on the page, and none in the bar.
  await expect(page.getByTestId("go-ingest")).toHaveCount(1);
  await expect(page.getByTestId("project-nav").getByTestId("go-ingest")).toHaveCount(0);
  // After the band's tools (the filter is the last of them besides Auto-label), Add images (a 28px square) before Annotate, all on one line at the tools' height.
  const filter = (await band.getByTestId("batches-filter-menu").boundingBox())!;
  const addBox = (await add.boundingBox())!;
  const annotateBox = (await annotate.boundingBox())!;
  expect(filter.x + filter.width).toBeLessThanOrEqual(addBox.x);
  expect(addBox.x + addBox.width).toBeLessThanOrEqual(annotateBox.x + 1);
  expect(addBox.height).toBeCloseTo(filter.height, 0);
  expect(addBox.width).toBeCloseTo(addBox.height, 0);
  expect(annotateBox.height).toBeCloseTo(filter.height, 0);
  expect(Math.abs(addBox.y - filter.y)).toBeLessThanOrEqual(1);
  expect(await filledControls(page)).toBe(1);
});

test("on the Assets section Add images is a ghost button after the band's tools, the bar draws none, and Annotate is not offered", async ({
  page,
}) => {
  await openCold(page, `/projects/${PROJECT}/images`);
  const nav = page.getByTestId("project-nav");
  await expect(page.getByTestId("images-screen")).toBeVisible();
  // Annotate is the Overview's, where the batches are listed.
  await expect(nav.getByTestId("go-annotate")).toHaveCount(0);
  await expect(nav.getByTestId("go-ingest")).toHaveCount(0);
  const add = page.getByTestId("images-screen").getByTestId("go-ingest");
  await expect(add).toBeVisible();
  await expect(add).toHaveAttribute("data-variant", "ghost");
  await expect(page.getByTestId("go-ingest")).toHaveCount(1);
  await expect(page.getByTestId("images-ingest")).toHaveCount(0);
  // After the band's tools (the View options is the last), on their line and at their 28px height.
  const tools = (await page.getByTestId("images-view").boundingBox())!;
  const addBox = (await add.boundingBox())!;
  expect(addBox.x).toBeGreaterThanOrEqual(tools.x + tools.width);
  expect(Math.abs(addBox.y + addBox.height / 2 - (tools.y + tools.height / 2))).toBeLessThanOrEqual(1);
  expect(tools.height).toBeCloseTo(28, 0);
  expect(addBox.height).toBeCloseTo(tools.height, 0);
  expect(addBox.width).toBeCloseTo(addBox.height, 0);
  expect(await filledControls(page)).toBe(0);

  // It opens the dialog over the section.
  await add.click();
  await expect(page.getByRole("dialog", { name: "Add images" })).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`/projects/${PROJECT}/images\\?add=images$`));
});

test("on dataset Add images is the overflow's first entry, not a button, and it opens the dialog over the section", async ({
  page,
}) => {
  await openCold(page, `/projects/${PROJECT}/dataset`);
  const nav = page.getByTestId("project-nav");
  await expect(page.getByTestId("nav-dataset")).toHaveAttribute("aria-current", "page");
  await expect(nav.getByTestId("go-ingest")).toHaveCount(0);
  await expect(page.getByTestId("go-ingest")).toHaveCount(0);

  await nav.getByTestId("project-menu").click();
  const item = page.getByTestId("menu-ingest");
  await expect(item).toHaveText("Add images");
  // First of the menu, ahead of Rename and Delete project.
  await expect(page.getByRole("menuitem").first()).toHaveAttribute("data-testid", "menu-ingest");
  await expect(page.getByTestId("delete-project")).toHaveText("Delete project");

  await item.click();
  // A dialog over the section it was asked from, not a page of its own: the
  // section stays lit underneath, and the address says the dialog is open.
  await expect(page.getByRole("dialog", { name: "Add images" })).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`/projects/${PROJECT}/dataset\\?add=images$`));
  await expect(page.getByTestId("nav-dataset")).toHaveAttribute("aria-current", "page");
});

test("Add images in the batches band opens its dialog over the section, and closing it leaves the section as it was", async ({ page }) => {
  await openCold(page, `/projects/${PROJECT}/overview`);
  await page.getByTestId("overview-batches").getByTestId("go-ingest").click();
  const dialog = page.getByRole("dialog", { name: "Add images" });
  await expect(dialog).toBeVisible();
  // The address holds it open, so a reload or a pasted link opens it too.
  await expect(page).toHaveURL(new RegExp(`/projects/${PROJECT}/overview\\?add=images$`));
  await page.reload();
  await expect(dialog).toBeVisible();

  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(page).toHaveURL(new RegExp(`/projects/${PROJECT}/overview$`));
  await expect(page.getByTestId("nav-overview")).toHaveAttribute("aria-current", "page");
});

test("the Images section lists every image of the project, with the total stated, in a pane that fits the window", async ({ page }) => {
  await openCold(page, `/projects/${PROJECT}/images`);
  await expect(page.getByTestId("images-screen")).toBeVisible();
  // The section bar names the page; the heading is for whoever navigates by headings.
  await expect(page.getByRole("heading", { level: 1, name: "Assets" })).toBeAttached();
  await expect(page.getByTestId("images-sheet").getByTestId("image-asset-1")).toBeVisible();
  await expect(page.getByTestId("images-count")).toHaveText("1 image");
  // An app pane, not a document: only the grid scrolls.
  expect(await page.evaluate(() => document.documentElement.scrollHeight - window.innerHeight)).toBeLessThanOrEqual(0);
});

test("a depth map's long unbroken source wraps in the Images detail panel instead of scrolling it sideways", async ({ page }) => {
  const source = "google/tipsv2-b14-dpt@da81b552538c453432e7a1efea39737c89580424";
  await serveApi(page);
  await page.route(/\/api\/projects\/[^/]+\/assets(\?.*)?$/, (route) =>
    route.fulfill({ json: { items: [{ ...PROJECT_ASSET, has_depth: true }], total: 1 } satisfies Wire["AssetPage"] }),
  );
  await page.route(/\/api\/projects\/[^/]+\/assets\/asset-1\/depth(\?.*)?$/, (route) =>
    route.fulfill({
      json: {
        asset_id: "asset-1",
        content_hash: "d".repeat(64),
        width: 640,
        height: 480,
        valid_pixel_count: 300000,
        min_depth_m: 1,
        max_depth_m: 10,
        source,
        origin: "imported",
        created_at: "2026-12-10T00:00:00.000000Z",
      },
    }),
  );
  await page.goto(`/projects/${PROJECT}/images`);
  await page.getByTestId("token-input").fill("a-token");
  await page.getByTestId("token-submit").click();
  const value = page.getByTestId("depth-facts-source");
  await expect(value).toHaveText(source);
  const facts = page.getByTestId("image-detail-facts");
  const [scrollWidth, clientWidth] = await facts.evaluate((el) => [el.scrollWidth, el.clientWidth]);
  expect(scrollWidth).toBeLessThanOrEqual(clientWidth);
});

test("the Images section narrowed by ?batch= shows that batch's images under a chip, and removing it replaces the address", async ({ page }) => {
  await openCold(page, `/projects/${PROJECT}/images?batch=${BATCH}`);

  // Read from the batch's own listing, named by the batches the project lists.
  await expect(page.getByTestId("images-batch-name")).toHaveText("drive-01");
  await expect(page.getByTestId("images-sheet").getByTestId("image-asset-1")).toBeVisible();
  await expect(page.getByTestId("images-source-menu")).toHaveCount(0);
  await expect(page.getByTestId("images-count")).toHaveText("1 of 1 images");

  // The chip is not history: removing it replaces the entry, so Back leaves the page.
  const before = await page.evaluate(() => window.history.length);
  await page.getByRole("button", { name: "Remove batch filter" }).click();
  await expect(page).toHaveURL(new RegExp(`/projects/${PROJECT}/images$`));
  await expect(page.getByTestId("images-batch")).toHaveCount(0);
  await expect(page.getByTestId("images-sheet").getByTestId("image-asset-1")).toBeVisible();
  expect(await page.evaluate(() => window.history.length)).toBe(before);
});

/** Two sources of the project, the second a clip, and the images each produced. */
const FOLDER = "66666666-6666-4666-8666-666666666666";
const CLIP = "77777777-7777-4777-8777-777777777777";

/**
 * Serves the project's sources and an asset listing that honours `source_id`,
 * recording every `source_id` it was asked for. Registered after `serveApi`, so
 * it answers first.
 */
async function serveSources(page: Page): Promise<string[]> {
  const asked: string[] = [];
  const source = (id: string, name: string, kind: "image_directory" | "video"): Wire["SourceOut"] => ({
    id,
    project_id: PROJECT,
    kind,
    name,
    registered_at: "2026-08-01T08:00:00Z",
    video: null,
    frame: null,
  });
  const frame = (id: string, from: string): Wire["AssetOut"] => ({
    ...PROJECT_ASSET,
    id,
    source_id: from,
    frame_index: from === CLIP ? 30 : null,
    frame_timestamp: from === CLIP ? 65 : null,
  });
  const held = [frame("asset-1", FOLDER), frame("asset-2", FOLDER), frame("asset-3", CLIP)];
  await page.route(`**/api/projects/${PROJECT}/sources`, (route) =>
    route.fulfill({
      json: {
        items: [source(FOLDER, "Camera drop", "image_directory"), source(CLIP, "Walkthrough.mp4", "video")],
        total: 2,
      } satisfies Wire["SourcePage"],
    }),
  );
  await page.route(`**/api/projects/${PROJECT}/assets?**`, (route) => {
    const only = new URL(route.request().url()).searchParams.get("source_id");
    if (only !== null) asked.push(only);
    const items = only === null ? held : held.filter((one) => one.source_id === only);
    return route.fulfill({ json: { items, total: items.length } satisfies Wire["AssetPage"] });
  });
  return asked;
}

test("the selected image sits beside the grid, the arrows walk it, and one toggle focuses it and brings it back", async ({ page }) => {
  await serveApi(page);
  await serveSources(page);
  await page.goto(`/projects/${PROJECT}/images`);
  await page.getByTestId("token-input").fill("a-token");
  await page.getByTestId("token-submit").click();

  await page.getByTestId("image-asset-3").click();
  const detail = page.getByTestId("image-detail");
  await expect(detail.getByTestId("image-detail-position")).toHaveText("3 of 3");
  await expect(detail.getByTestId("image-facts")).toContainText("Walkthrough.mp4");
  await expect(detail.getByTestId("image-facts")).toContainText("1:05");
  await expect(page.getByTestId("image-asset-3")).toBeFocused();

  // Selection and focus move together, across the boundary between sources.
  await page.keyboard.press("ArrowLeft");
  await expect(detail.getByTestId("image-detail-position")).toHaveText("2 of 3");
  await expect(detail.getByTestId("image-facts")).toContainText("Camera drop");
  await expect(page.getByTestId("image-asset-2")).toBeFocused();

  // The control that expands is the control that collapses, in the same place.
  const toggle = page.getByTestId("image-focus-toggle");
  // The panel slides in from the right when it opens; a position read mid-slide
  // is the motion's, not the layout's, so the slide is let finish first.
  // (Transitions only: a loading shimmer inside it runs forever.)
  await detail.evaluate((el) =>
    Promise.all(
      (el.closest("aside") ?? el)
        .getAnimations({ subtree: true })
        .filter((a) => a instanceof CSSTransition)
        .map((a) => a.finished),
    ),
  );
  const before = await toggle.boundingBox();
  await page.keyboard.press("Enter");
  await expect(toggle).toHaveAttribute("aria-label", "Back to grid");
  expect(await toggle.boundingBox()).toEqual(before);
  await expect(page.getByTestId("image-detail-picture")).toBeVisible();
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-label", "Focus on image");
});

test("the toolbar is absent from every route that is not the project's", async ({ page }) => {
  await openCold(page, "/");
  await expect(page.getByTestId("app-rail")).toBeVisible();
  await expect(page.getByTestId("project-nav")).toHaveCount(0);

  await page.goto("/projects");
  await expect(page.getByTestId("open-road-signs")).toBeVisible();
  await expect(page.getByTestId("project-nav")).toHaveCount(0);

  await page.goto("/models");
  await expect(page.getByTestId("app-rail")).toBeVisible();
  await expect(page.getByTestId("project-nav")).toHaveCount(0);

  await page.goto(`/jobs/${JOB}`);
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  await expect(page.getByTestId("project-nav")).toHaveCount(0);
});

test("below lg the tab strip renders and the toolbar does not, with nothing lost", async ({
  page,
}) => {
  await page.setViewportSize({ width: 900, height: 800 });
  await openCold(page, `/projects/${PROJECT}/overview`);
  await expect(page.getByTestId("overview-batches")).toBeVisible();

  await expect(page.getByTestId("project-nav")).toHaveCount(0);
  await expect(page.getByTestId("project-tabs")).toBeVisible();
  await expect(page.getByTestId("nav-overview")).toHaveAttribute("aria-selected", "true");

  // Narrower still, the strip's own tabs can no longer all fit: it scrolls
  // within its own row instead of widening the page (#754).
  await page.setViewportSize({ width: 320, height: 800 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
  ).toBe(true);
  await page.setViewportSize({ width: 900, height: 800 });

  // No eyebrow above the strip (the open-project tab names the project), the
  // overflow beside the tabs, and the batches band's Add images and Annotate:
  // nothing lost.
  await expect(page.getByTestId("project-identity")).toHaveCount(0);
  await expect(page.getByTestId("go-ingest")).toHaveCount(1);
  await expect(page.getByTestId("go-annotate")).toBeVisible();
  await expect(page.getByTestId("project-menu")).toBeVisible();
  expect(await filledControls(page)).toBe(1);

  // And the strip navigates: the URL moves with the tab.
  await page.getByTestId("nav-dataset").click();
  await expect(page).toHaveURL(new RegExp(`/projects/${PROJECT}/dataset$`));
  await expect(page.getByTestId("dataset-screen")).toBeVisible();
});

/**
 * The product's responsive floor, asserted rather than eyeballed.
 *
 * A page that scrolls sideways is a defect; a *local* scroller that does not
 * widen the page is not, and this file's own strip is deliberately one. So the
 * assertion is on the document, which is the thing a user drags.
 *
 * Every width here caught something real: the schema's action row came to 460px
 * and overflowed to about 500px, the dataset tabs could not shrink past their
 * labels and counts, and the batch panel's actions and the Overview's state filter
 * each widened the page on their own. A regression in any of them is a sideways
 * scrollbar on a screen somebody works in all day.
 *
 * One test per route rather than one sweep: fifteen navigations in a single test
 * runs past the suite's 20s budget, and a timeout reads as "the floor is broken"
 * when it means "the test did too much".
 */
const FLOOR_WIDTHS = [320, 375, 480] as const;

for (const route of [...SECTIONS, "batch-panel"] as const) {
  // The batch's panel is a sheet over the Overview below `lg`, so it is the one
  // surface here that is not a section, and the address that opens it is the
  // Overview's own.
  const path =
    route === "batch-panel"
      ? `/projects/${PROJECT}/overview?batch=${BATCH}`
      : `/projects/${PROJECT}/${route}`;

  test(`${route} does not scroll the document sideways at the responsive floor`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: FLOOR_WIDTHS[0], height: 800 });
    await openCold(page, path);
    await expect(page.getByTestId("project-tabs")).toBeVisible();
    // The panel is the subject of its own case, so it has to be on screen when the
    // width is measured rather than assumed to have opened.
    if (route === "batch-panel") await expect(page.getByTestId("batch-sheet")).toBeVisible();

    for (const width of FLOOR_WIDTHS) {
      await page.setViewportSize({ width, height: 800 });
      const overflow = await page.evaluate(() => {
        const de = document.documentElement;
        return de.scrollWidth - de.clientWidth;
      });
      expect(overflow, `${path} at ${width}px scrolls the document sideways`).toBeLessThanOrEqual(
        0,
      );
    }
  });
}

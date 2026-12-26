/**
 * A view's empty state stands on one spot of the screen, whichever view it is.
 *
 * Moving between empty views — an empty project's Overview (its steps),
 * Assets and Classes, an empty Projects or Models page, a search that matches
 * nothing —
 * must never shift the drawing: the same box, on the same pixels, in the
 * middle of the screen, at every width. That is a layout fact a browser
 * answers (`.vs-empty-top` and each view's `--vs-empty-offset`), so it is
 * held here rather than in jsdom.
 */

import { expect, test, type Page } from "@playwright/test";
import { projectDigest, type Wire } from "./_wire";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const DATASET = "44444444-4444-4444-8444-444444444444";

const ROW = { id: PROJECT, name: "empty-one", description: null, thumbnail_asset_id: null, thumbnail_hash: null, created_at: null } as const;

/** An API with one project in it and nothing else: no images, no schema, no models. */
async function serveEmpty(page: Page, projects: "one" | "none" = "one"): Promise<void> {
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, "");
    const none = { items: [], total: 0 };
    if (path === "/session") return route.fulfill({ json: { issued: false } });
    if (path === "/inference/connections") return route.fulfill({ json: none });
    if (path === "/projects") {
      return route.fulfill({
        json: (projects === "none" ? none : { items: [{ ...ROW, digest: projectDigest() }], total: 1 }) satisfies Wire["ProjectPage"],
      });
    }
    if (path === `/projects/${PROJECT}`) return route.fulfill({ json: ROW satisfies Wire["ProjectOut"] });
    if (path === `/projects/${PROJECT}/schema`) {
      return route.fulfill({ status: 404, json: { code: "SCHEMA_NOT_FOUND", message: "no schema yet", detail: null } });
    }
    if (path === `/projects/${PROJECT}/schema/drafts/curated`) {
      return route.fulfill({ status: 404, json: { code: "SCHEMA_DRAFT_NOT_FOUND", message: "no draft", detail: null } });
    }
    if (path === `/projects/${PROJECT}/stats`) {
      return route.fulfill({
        json: { project_id: PROJECT, asset_count: 0, annotated_asset_count: 0, annotation_count: 0, class_count: 0, annotated_pct: 0, classes: [], last_ingest_at: null } satisfies Wire["ProjectStatsOut"],
      });
    }
    if (path === `/projects/${PROJECT}/dataset`) {
      return route.fulfill({ json: { id: DATASET, project_id: PROJECT, name: "empty-one", description: null } satisfies Wire["DatasetOut"] });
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
      return route.fulfill({ json: { dataset_id: DATASET, asset_count: 0, annotated_asset_count: 0, annotation_count: 0, sequenced_asset_count: 0, group_labelled_asset_count: 0, classes: [] } satisfies Wire["DatasetStatsOut"] });
    }
    // Batches, assets, schema versions: every collection answers empty.
    return route.fulfill({ json: none });
  });
}

async function signIn(page: Page, path: string): Promise<void> {
  await page.goto(path);
  await page.getByTestId("token-input").fill("a-token");
  await page.getByTestId("token-submit").click();
}

/** A box, once every entrance on the page has played out. */
async function settled(page: Page, testId: string): Promise<{ x: number; y: number; width: number; height: number }> {
  const el = page.getByTestId(testId);
  await expect(el).toBeVisible();
  await el.evaluate((node) => Promise.all(node.closest("body")!.getAnimations({ subtree: true }).map((a) => a.finished)));
  const box = await el.boundingBox();
  if (box === null) throw new Error(`${testId} has no box`);
  return box;
}

/** The drawing's box, once its entrance has played out. */
async function drawing(page: Page): Promise<{ x: number; y: number; width: number; height: number }> {
  const art = page.locator("[data-art]").first();
  await expect(art).toBeVisible();
  await art.evaluate((el) => Promise.all(el.closest("body")!.getAnimations({ subtree: true }).map((a) => a.finished)));
  const box = await art.boundingBox();
  if (box === null) throw new Error("the drawing has no box");
  return box;
}

// 1280 and 1600 with the project bar; 900 and 390 with the tab strip, where a
// list page leaves the strip's room (`--vs-empty-strip`). 900px tall each time.
for (const width of [1280, 900, 390]) {
  test(`at ${width}px every empty view draws its empty state in one box`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await serveEmpty(page);
    await signIn(page, `/projects/${PROJECT}/overview`);
    // An empty project's Overview is the way in, as steps: its first line on the same line.
    const way = await settled(page, "first-run-way");

    await page.goto(`/projects/${PROJECT}/images`);
    const spot = await drawing(page);
    // The middle of the screen: a typical state (drawing, headline, one line,
    // a button — 294px) centred on it, so its drawing starts 147px above.
    expect(spot.y, "centred on the screen").toBe(900 / 2 - 147);
    expect(way.y, "the Overview's steps").toBe(spot.y);

    const views: [string, string][] = [
      ["Classes", `/projects/${PROJECT}/schema`],
      ["Models", "/models"],
    ];
    for (const [name, path] of views) {
      await page.goto(path);
      expect(await drawing(page), name).toEqual(spot);
    }

    // A search that matches nothing takes the grid's place, on the same spot.
    await page.goto("/projects");
    await page.getByTestId("projects-search-open").click();
    await page.keyboard.type("zebra");
    await expect(page.getByTestId("projects-no-match")).toBeVisible();
    expect(await drawing(page), "Projects, no match").toEqual(spot);
  });
}

for (const width of [1280, 390]) {
  test(`at ${width}px a workspace with no projects draws its empty state on the same spot`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await serveEmpty(page);
    await signIn(page, `/projects/${PROJECT}/images`);
    const spot = await drawing(page);
    await page.unrouteAll();
    await serveEmpty(page, "none");
    await page.goto("/projects");
    await expect(page.getByText("No projects yet")).toBeVisible();
    expect(await drawing(page)).toEqual(spot);
  });
}

test("on a short screen the spot rises no higher than just under the chrome, for every view", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 560 });
  await serveEmpty(page);
  await signIn(page, `/projects/${PROJECT}/overview`);
  expect((await settled(page, "first-run-way")).y, "the Overview's steps, at the floor").toBe(193);
  await page.goto(`/projects/${PROJECT}/images`);
  const spot = await drawing(page);
  expect(spot.y, "the floor, under the project bar").toBe(193);
  for (const path of [`/projects/${PROJECT}/schema`, "/models"]) {
    await page.goto(path);
    expect(await drawing(page), path).toEqual(spot);
  }
});

/** Each animated piece of the drawing, with when it starts and what it moves. */
async function pieces(page: Page): Promise<{ where: "window" | "card" | "back" | "front" | "mark"; delay: number; props: string[] }[]> {
  const art = page.locator("[data-art]").first();
  await expect(art).toBeVisible();
  return art.evaluate((root) => {
    const card = root.children[1]!.firstElementChild!;
    return document
      .getAnimations()
      .filter((a) => a.effect instanceof KeyframeEffect && a.effect.target !== null && root.contains(a.effect.target))
      .map((a) => {
        const effect = a.effect as KeyframeEffect;
        const target = effect.target!;
        const where = target === root.children[0] ? "window" : target === card ? "card" : target.classList.contains("vs-empty-mark") ? "mark" : card.contains(target) ? "front" : "back";
        const props = [...new Set(effect.getKeyframes().flatMap((k) => Object.keys(k).filter((p) => !["offset", "computedOffset", "easing", "composite"].includes(p))))];
        return { where, delay: Number(effect.getTiming().delay), props };
      });
  });
}

test("the drawing settles in piece by piece, the accent landing first on its card", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await serveEmpty(page);
  await signIn(page, `/projects/${PROJECT}/overview`);
  await expect(page.getByTestId("first-run")).toBeVisible();
  await page.goto(`/projects/${PROJECT}/images`);
  const played = await pieces(page);
  const mark = Math.min(...played.filter((p) => p.where === "mark").map((p) => p.delay));
  const front = played.filter((p) => p.where === "front").map((p) => p.delay);
  expect(played.filter((p) => p.where === "back").length, "the window's pieces play on their own").toBeGreaterThan(5);
  expect(front.length, "the card's pieces play on their own").toBeGreaterThan(0);
  expect(mark, "the accent before the card's other pieces").toBeLessThan(Math.min(...front));
});

test("under reduced motion the drawing only fades", async ({ browser }) => {
  const context = await browser.newContext({ reducedMotion: "reduce", viewport: { width: 1280, height: 900 } });
  const page = await context.newPage();
  await serveEmpty(page);
  await signIn(page, `/projects/${PROJECT}/overview`);
  await expect(page.getByTestId("first-run")).toBeVisible();
  await page.goto(`/projects/${PROJECT}/images`);
  const played = await pieces(page);
  expect(played.length).toBeGreaterThan(0);
  expect(played.every((p) => p.props.length === 1 && p.props[0] === "opacity" && p.delay === 0)).toBe(true);
  await context.close();
});

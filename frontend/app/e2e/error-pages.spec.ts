/**
 * The pages that cannot be what was asked for stand on the screen's centre,
 * with one way on, and their drawing's box behaves as a labelling tool's.
 *
 * An address nothing lives at, a project that is not on record (inside the
 * shell), a job that is not on record (the whole window): each block's centre
 * on the screen's — the shell's tabs are 8px taller than its status bar, and
 * the page gives that back. Then the canvas: on a missing page the box looks
 * around once and comes back asking for the address; the pointer snaps it to a
 * thing and a click says no page is there. Under reduced motion it does not
 * travel on its own. A layout and a timeline a browser answers, so held here
 * rather than in jsdom (`ui-core`'s `errorPage.test.tsx` holds the contract).
 */

import { expect, test, type Page } from "@playwright/test";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const JOB = "33333333-3333-4333-8333-333333333333";

/** An API with no projects, and nothing on record under the ids above. */
async function serve(page: Page): Promise<void> {
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, "");
    if (path === "/session") return route.fulfill({ json: { issued: false } });
    if (path.startsWith(`/projects/${PROJECT}`)) {
      return route.fulfill({ status: 404, json: { code: "PROJECT_NOT_FOUND", message: "not found", detail: null } });
    }
    if (path === `/jobs/${JOB}`) return route.fulfill({ status: 404, json: { code: "JOB_NOT_FOUND", message: "not found", detail: null } });
    return route.fulfill({ json: { items: [], total: 0 } });
  });
}

async function signIn(page: Page, path: string): Promise<void> {
  await page.goto(path);
  await page.getByTestId("token-input").fill("a-token");
  await page.getByTestId("token-submit").click();
}

/** The block's vertical centre, once its entrance has played out. */
async function centreOf(page: Page, testId: string): Promise<number> {
  const block = page.getByTestId(testId).locator(":scope > div");
  await expect(block).toBeVisible();
  await block.evaluate((el) => Promise.all(el.closest("body")!.getAnimations({ subtree: true }).filter((a) => a.effect?.getComputedTiming().iterations !== Infinity).map((a) => a.finished)));
  const box = await block.boundingBox();
  if (box === null) throw new Error(`${testId} has no box`);
  return box.y + box.height / 2;
}

for (const width of [1280, 390]) {
  test(`each error page stands on the screen's centre with one way on, at ${width}px`, async ({ page }) => {
    const height = 820;
    await page.setViewportSize({ width, height });
    await serve(page);
    await signIn(page, "/no-such/overvew");

    expect(Math.abs((await centreOf(page, "not-found")) - height / 2)).toBeLessThanOrEqual(1);
    await expect(page.getByTestId("not-found").getByRole("link")).toHaveCount(1);
    await expect(page.getByTestId("not-found").getByRole("link", { name: "Back to projects" })).toHaveAttribute("href", "/projects");
    await expect(page.getByTestId("not-found").getByRole("button")).toHaveCount(0);

    await page.goto(`/projects/${PROJECT}/overview`);
    expect(Math.abs((await centreOf(page, "project-not-found")) - height / 2)).toBeLessThanOrEqual(1);
    // The page instead of the project's frame: no tabs over a project that is not there.
    await expect(page.getByTestId("project-screen")).toHaveCount(0);
    await expect(page.getByTestId("project-not-found").getByRole("link")).toHaveCount(1);

    if (width >= 1024) {
      // The annotator needs a roomy window; under it, it says so instead.
      await page.goto(`/jobs/${JOB}`);
      expect(Math.abs((await centreOf(page, "job-not-found")) - height / 2)).toBeLessThanOrEqual(1);
      await page.getByTestId("job-not-found").getByRole("link", { name: "Back to projects" }).click();
      await expect(page).toHaveURL(/\/projects$/);
    }
  });
}

test("on a missing page the box looks around once, then is the pointer's: it snaps to a thing, and a look finds no page", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 820 });
  await serve(page);
  await signIn(page, "/no-such/overvew");

  const art = page.locator("[data-art=viewfinder]");
  const tag = art.locator("[data-tag]");
  const count = art.locator("[data-count]");
  await expect(tag).toHaveText("overvew?");
  // Three things looked at, then back to the sky, asking.
  await expect(count).toHaveText("3 looks · 0 pages", { timeout: 8000 });
  await expect(tag).toHaveText("overvew?");

  const box = await art.boundingBox();
  if (box === null) throw new Error("no canvas");
  // Over the car: the box snaps to it and names it.
  await page.mouse.move(box.x + 198, box.y + 118);
  await expect(tag).toHaveText("car");
  // Through the sky: free, asking again.
  await page.mouse.move(box.x + 60, box.y + 30);
  await expect(tag).toHaveText("overvew?");
  // A look on the car: not a page.
  await page.mouse.click(box.x + 198, box.y + 118);
  await expect(tag).toHaveText("car · not a page");
  await expect(count).toHaveText("4 looks · 0 pages");
});

test("under reduced motion the box does not travel on its own", async ({ browser }) => {
  const context = await browser.newContext({ reducedMotion: "reduce", viewport: { width: 1280, height: 820 } });
  const page = await context.newPage();
  // The page's own clock, so the look-around's whole schedule can be run through
  // at once instead of waited out.
  await page.clock.install();
  await serve(page);
  await signIn(page, "/no-such/overvew");

  const art = page.locator("[data-art=viewfinder]");
  await expect(art.locator("[data-tag]")).toHaveText("overvew?");
  // Past the last look (1000ms + 3 × 1250ms) with time to spare.
  await page.clock.runFor(6000);
  await expect(art.locator("[data-count]")).toHaveText("0 looks · 0 pages");
  await expect(art.locator("[data-tag]")).toHaveText("overvew?");
  await context.close();
});

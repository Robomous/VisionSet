/**
 * The annotation page, against a stubbed API.
 *
 * The cycle suite drives the whole product against a **real server**; this suite is
 * narrower and earlier: it asserts the page's own contract — what it reads, what a save sends,
 * and what the top bar does — with the API held still, so a failure names the page
 * rather than the stack under it.
 *
 * The stub itself — its route table, and why everything answers under `/api/` —
 * lives in `./_wireApiStub`.
 */

import { expect, test, type Page, type Request } from "@playwright/test";
import { offersFor, type Wire } from "./_wire";
import {
  closeInfo,
  closeReview,
  expectNothingToSave,
  expectProgress,
  openInfo,
  openReview,
  openReviewAll,
  reviewMove,
  reviewTile,
  saveNow,
  zoomWheel,
} from "./_frame";
import {
  BATCH,
  JOB,
  openedWorld,
  openJob,
  progressStore,
  READY_SAM,
  serveApi,
  serveDetectAndOutline,
} from "./_wireApiStub";

test("the page loads the job's assets, its pinned schema and its progress", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 2");
  // One of the two frames is settled — the fixture's second one is `annotated`.
  // This asserted `0 / 2` against a **frozen** progress stub that described a job
  // nobody had touched; the stub is derived from the same map the PUTs move now,
  // so the number is the one a server would have sent. Read as `1 / 2`; the
  // spaces are margins.
  await expect(page.getByTestId("job-progress")).toHaveAttribute("data-settled", "1");
  await expect(page.getByTestId("job-progress")).toContainText("1/2");

  // The **pinned** version, not the project's active schema. A batch pins at
  // approval and never moves, so asking for the active one is asking a different
  // question — and the answer would offer classes the API then refuses.
  const paths = sent.map((r) => new URL(r.url()).pathname);
  expect(paths.some((p) => p.endsWith("/schema/versions/3"))).toBe(true);
  expect(paths.some((p) => p.endsWith("/schema"))).toBe(false);

  // …and the asset's pixels came through the client, not an <img src>: every route
  // but /health needs `Authorization: Bearer`, which an <img> cannot send.
  const content = sent.find((r) => r.url().endsWith("/content"));
  expect(await content?.headerValue("authorization")).toBe("Bearer a-token");
});

/**
 * #572: opening a frame pays for its bytes once.
 *
 * Under StrictMode the mount effect runs twice in development, and before the
 * abort landed both passes ran their full-size download to completion — the
 * duplicate pair the issue was filed about. With the first pass's transfer
 * aborted in the effect cleanup, exactly one request *finishes* whatever the
 * mode — which is also all a production build (single mount) ever issues.
 *
 * Counted as settled-vs-issued rather than with a timeout: both requests are
 * issued at mount, so once every issued content request has settled, a
 * duplicate that completed has already been counted.
 */
test("opening a frame completes exactly one download of its bytes", async ({ page }) => {
  const settled = new Map<Request, "finished" | "failed">();
  page.on("requestfinished", (request) => {
    if (request.url().endsWith("/content")) settled.set(request, "finished");
  });
  page.on("requestfailed", (request) => {
    if (request.url().endsWith("/content")) settled.set(request, "failed");
  });

  const sent: Request[] = [];
  await openJob(page, sent);
  await expect(page.getByTestId("annotator-canvas")).toBeVisible();

  const issued = (): number => sent.filter((r) => r.url().endsWith("/content")).length;
  await expect.poll(() => issued() > 0 && settled.size === issued()).toBe(true);

  const finished = [...settled.values()].filter((state) => state === "finished");
  expect(finished).toHaveLength(1);
});

/**
 * The dock's `›` (and `→`) claim: they **save first, then advance**. There is no Next
 * button in the editor any more; stepping forward is the one way on.
 *
 * This is the assertion jsdom structurally cannot make. Making a document dirty
 * means drawing, drawing means a canvas with a real size, and jsdom's
 * `getBoundingClientRect` returns all zeros — which is what keeps every ordering
 * claim on this page in a browser. A component test clicking the button over a clean document
 * would pass with the commit deleted.
 *
 * The order is read off the request log rather than off the screen, because
 * "the boxes are still there on frame 2" is what a *lost* save also looks like
 * until the next reload.
 */
test("stepping forward stores the frame before it moves off it", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  const canvas = page.getByTestId("annotator-canvas");
  const box = (await canvas.boundingBox())!;
  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("1");
  await page.mouse.move(box.x + box.width * 0.3, box.y + box.height * 0.3);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.6, box.y + box.height * 0.6, { steps: 8 });
  await page.mouse.up();
  await expect(page.getByTestId("save-state")).toContainText("Edited");
  // Pressed before the autosave's wait is up, so the save it waits for is its own.
  // There is no Next button: the dock's `›` is the one way forward, and it saves first.
  await expect(page.getByTestId("next-asset")).not.toHaveAttribute("aria-disabled", "true");

  await page.getByTestId("next-asset").click();

  await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");
  const post = sent.find((r) => r.method() === "POST" && r.url().endsWith("/annotations"));
  expect(post).toBeDefined();
  const body = JSON.parse(post?.postData() ?? "[]") as Record<string, unknown>[];
  expect(body).toHaveLength(1);
  // Written against the frame it was drawn on, which is the half an advance-then-
  // save would get wrong while still looking identical on screen.
  expect(body[0]["asset_id"]).toBe("asset-1");
  await expectNothingToSave(page);
});

/**
 * `enter` closes a ring while one is open, and is inert when none is: the editor
 * has no Next, so a stray Enter no longer walks off the frame. `→` is the key that
 * steps, and it saves first, like the dock's `›`.
 *
 * Both halves in one scenario on purpose — a test of the inert Enter alone would
 * pass over an implementation that had stopped closing polygons.
 */
test("Enter closes a ring while one is open and does nothing when none is; → steps on", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  const canvas = page.getByTestId("annotator-canvas");
  const box = (await canvas.boundingBox())!;
  const at = (fx: number, fy: number): { x: number; y: number } => ({
    x: box.x + box.width * fx,
    y: box.y + box.height * fy,
  });
  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("2");
  for (const [fx, fy] of [
    [0.3, 0.3],
    [0.5, 0.3],
    [0.4, 0.5],
  ] as const) {
    const point = at(fx, fy);
    await page.mouse.click(point.x, point.y);
  }

  // Still on frame 1: the ring took the press.
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("object-count")).toHaveText("1");
  await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 2");

  // Nothing in progress now. Enter used to mean Next; it means nothing here.
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 2");
  await expect(page.getByTestId("object-count")).toHaveText("1");

  // The stepping key saves first, then moves. The drawn ring is still selected, and
  // a selection takes the arrows as a nudge, so it is let go first.
  await page.keyboard.press("Escape");
  await page.keyboard.press("ArrowRight");
  await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");
  const post = sent.find((r) => r.method() === "POST" && r.url().endsWith("/annotations"));
  expect(post).toBeDefined();
  expect((JSON.parse(post?.postData() ?? "[]") as Record<string, unknown>[])[0]["asset_id"]).toBe("asset-1");
  // And `←` walks back, from the focused view the arrival left focus on — handed over
  // once the frame has arrived, so the key waits for it.
  await expect(page.getByTestId("annotator-root")).toBeFocused();
  await page.keyboard.press("ArrowLeft");
  await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 2");
});

/**
 * The panel's and the context bar's geometry.
 *
 * **In chromium and nowhere else.** jsdom's `getBoundingClientRect` returns all
 * zeros, so every claim below — the panel beside the picture, its head on top, the
 * bar's far end unmoved — is one a component test would report as passing over a
 * page laid out any way at all. The panel's and the bar's *membership* and order are
 * asserted in `topBar.test.tsx`, which is what jsdom can see.
 */
test("the panel stands right of the picture at 256px, and nothing moves whatever the bar carries", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  const stage = (await page.getByTestId("canvas-stage").boundingBox())!;
  const column = (await page.locator('aside[aria-label="Frame"]').boundingBox())!;
  const pill = (await page.getByTestId("frame-dock").boundingBox())!;
  const panel = (await page.getByTestId("annotator-panel").boundingBox())!;
  // On the right, 256px wide, wholly after the picture, and the panel is its top.
  expect(Math.round(column.width)).toBe(256);
  expect(column.x).toBeGreaterThanOrEqual(stage.x + stage.width - 0.5);
  expect(panel.y).toBeCloseTo(column.y, 0);
  // The frame dock floats on the picture, centred on its bottom edge, in one row.
  expect(pill.x).toBeGreaterThanOrEqual(stage.x);
  expect(pill.x + pill.width).toBeLessThanOrEqual(stage.x + stage.width + 0.5);
  expect(Math.abs(pill.x + pill.width / 2 - (stage.x + stage.width / 2))).toBeLessThanOrEqual(1);
  expect(pill.y + pill.height).toBeLessThanOrEqual(stage.y + stage.height);
  for (const testId of ["prev-asset", "asset-position", "next-asset", "open-gallery", "zoom-in", "fit"]) {
    const control = (await page.getByTestId(testId).boundingBox())!;
    expect(control.y, testId).toBeGreaterThanOrEqual(pill.y);
    expect(control.y + control.height, testId).toBeLessThanOrEqual(pill.y + pill.height + 0.5);
  }
  // Nothing of the frame's controls is in the picture's column any more.
  await expect(page.getByTestId("frame-island")).toHaveCount(0);
  await expect(page.getByTestId("save-and-next")).toHaveCount(0);
  await expect(page.getByTestId("skip")).toHaveCount(0);

  // The bar over the picture ends in `context-end`, flush with the stage's edge.
  const bar = (await page.getByTestId("tool-options").boundingBox())!;
  const end = (await page.getByTestId("context-end").boundingBox())!;
  expect(end.x + end.width).toBeLessThanOrEqual(bar.x + bar.width + 0.5);
  expect(end.y).toBeGreaterThanOrEqual(bar.y);
  expect(end.y + end.height).toBeLessThanOrEqual(bar.y + bar.height + 0.5);

  const before = (await page.getByTestId("next-asset").boundingBox())!;
  const endBefore = (await page.getByTestId("context-end").boundingBox())!;
  // Make the header's readouts far longer than they ever are. The header is a
  // different row from the dock and the stage, so nothing in them may move — and the
  // breadcrumb must give way rather than push the session's readouts off.
  await page.evaluate(() => {
    document.querySelector('[data-testid="batch-name"]')!.textContent =
      `${"a-very-long-batch-name-".repeat(8)}end`;
  });
  const after = (await page.getByTestId("next-asset").boundingBox())!;
  expect(after.x).toBeCloseTo(before.x, 1);
  expect(after.y).toBeCloseTo(before.y, 1);
  const endAfter = (await page.getByTestId("context-end").boundingBox())!;
  expect(endAfter.x).toBeCloseTo(endBefore.x, 1);
  expect(endAfter.y).toBeCloseTo(endBefore.y, 1);

  // The header ends in the save state and the progress pill: the breadcrumb gives
  // way to them, and the pill stays inside the viewport.
  const name = (await page.getByTestId("batch-name").boundingBox())!;
  const progress = (await page.getByTestId("job-progress").boundingBox())!;
  expect(name.x + name.width).toBeLessThanOrEqual(progress.x);
  const viewport = page.viewportSize()!;
  expect(progress.x + progress.width).toBeLessThanOrEqual(viewport.width);
});

/**
 * Nothing the frame offers is on the header: the review moves are the job
 * review's tiles, there is no Save to put anywhere, and there is no overflow menu.
 */
test("the header holds no review move, no menu and no Save button", async ({ page }) => {
  const sent: Request[] = [];
  // An `annotated` frame, because that is the state that declares
  // `submit_for_review`.
  await openJob(page, sent, progressStore({ "asset-1": "annotated", "asset-2": "annotated" }));

  for (const gone of ["submit-for-review", "accept", "return-to-annotator", "more-actions", "menu-shortcuts", "save-and-stay", "menu-save", "pinned-schema", "pin-popover"]) {
    await expect(page.getByTestId(gone), gone).toHaveCount(0);
  }
  // What is left on it is the session's two readouts, the save state then the progress pill.
  const header = page.locator("header");
  await expect(header.getByTestId("save-state")).toHaveCount(1);
  await expect(header.getByTestId("job-progress")).toBeVisible();
  const save = (await header.getByTestId("save-state").boundingBox())!;
  const progress = (await header.getByTestId("job-progress").boundingBox())!;
  expect(save.x + save.width).toBeLessThanOrEqual(progress.x + 0.5);
});

test("the frame dock and the bar's far end do not move when the frame becomes a skipped one", async ({ page }) => {
  // A skipped frame is a viewer — so walking onto one swaps the bar's contents (the
  // notice, the withheld undo/redo) and must leave the stepper, and the right edge
  // of `context-end`, exactly where they were.
  const sent: Request[] = [];
  await openJob(
    page,
    sent,
    progressStore({ "asset-1": "annotated", "asset-2": "skipped" }),
  );

  const prevBefore = (await page.getByTestId("prev-asset").boundingBox())!;
  const nextBefore = (await page.getByTestId("next-asset").boundingBox())!;
  const headBefore = (await page.getByTestId("frame-dock").boundingBox())!;
  const endBefore = (await page.getByTestId("context-end").boundingBox())!;

  await page.getByTestId("next-asset").click();
  await expect(page.getByTestId("unskip")).toBeVisible();

  const prevAfter = (await page.getByTestId("prev-asset").boundingBox())!;
  const nextAfter = (await page.getByTestId("next-asset").boundingBox())!;
  const headAfter = (await page.getByTestId("frame-dock").boundingBox())!;
  const endAfter = (await page.getByTestId("context-end").boundingBox())!;
  expect(prevAfter.x).toBeCloseTo(prevBefore.x, 1);
  expect(nextAfter.x).toBeCloseTo(nextBefore.x, 1);
  expect(headAfter.width).toBeCloseTo(headBefore.width, 1);
  expect(headAfter.y).toBeCloseTo(headBefore.y, 1);
  // The bar's far end is right-aligned: its right edge is what has to hold. (Its
  // width may change, since `Review job` appears on the last frame.)
  expect(endAfter.x + endAfter.width).toBeCloseTo(endBefore.x + endBefore.width, 1);
  expect(endAfter.y).toBeCloseTo(endBefore.y, 1);
});

/**
 * The side panel's two regions, in a browser because none of it is
 * visible to jsdom.
 *
 * `getBoundingClientRect` answers zero for everything there, and `scrollHeight`
 * against `clientHeight` — which is what "scrolls internally" means — is exactly
 * the comparison that needs a layout engine. The height *rule* is arithmetic and
 * is asserted in `classRegion.test.tsx`; what is asserted here is that the
 * arithmetic reaches the screen.
 */
test("the panel stacks a sized classes region over an objects region that takes the rest", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  const panelElement = page.getByTestId("annotator-panel");
  const panel = (await panelElement.boundingBox())!;
  const inset = await panelElement.evaluate((el) => parseFloat(getComputedStyle(el).paddingBottom));
  const classes = (await page.getByTestId("class-region").boundingBox())!;
  const objects = (await page.getByTestId("objects-region").boundingBox())!;

  // Stacked, not side by side, and in that order.
  expect(classes.y).toBeLessThan(objects.y);
  expect(Math.round(classes.width)).toBe(Math.round(objects.width));
  // The objects region reaches the bottom of the panel: it is what absorbs the
  // remainder, which is the half of the split that has no number of its own.
  // Within the panel's own bottom padding, read off the element rather than
  // restated, and to the pixel rather than the subpixel: what is being asserted
  // is *reaches the bottom*, not a rounding mode.
  expect(Math.abs(objects.y + objects.height - (panel.y + panel.height - inset))).toBeLessThan(2);
  // And the panel did not grow to fit its contents — the whole point of the cap.
  expect(panel.height).toBeLessThanOrEqual(page.viewportSize()!.height);
});

test("the two regions scroll independently, neither pushing the other", async ({ page }) => {
  const sent: Request[] = [];
  // Twelve classes is past the six-row cap, so the classes list has surplus to
  // scroll; the objects list has its own scroller whatever is drawn in it.
  await openJob(page, sent, undefined, undefined, { classes: 12 });

  const classList = page.getByTestId("class-list");
  const objectScroller = page.getByTestId("objects-scroller");

  const overflowing = await classList.evaluate((el) => el.scrollHeight > el.clientHeight + 1);
  expect(overflowing).toBe(true);

  // Scrolling one moves nothing in the other — two scrollers, not one panel that
  // scrolls as a whole.
  const objectsTopBefore = await objectScroller.evaluate((el) => el.scrollTop);
  await classList.evaluate((el) => {
    el.scrollTop = 200;
  });
  expect(await classList.evaluate((el) => el.scrollTop)).toBeGreaterThan(0);
  expect(await objectScroller.evaluate((el) => el.scrollTop)).toBe(objectsTopBefore);

  // The header and the filter are not rows and do not scroll away with them.
  await expect(page.getByTestId("class-filter")).toBeVisible();
  await expect(page.getByTestId("class-count")).toBeVisible();
});

test("the frame's information is an ⓘ on the stage's corner that opens on a press or I, and closes on Escape or a press outside", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, progressStore({ "asset-1": "annotated", "asset-2": "annotated" }));

  const trigger = page.getByTestId("frame-info-trigger");
  const stage = (await page.getByTestId("canvas-stage").boundingBox())!;
  const closed = (await trigger.boundingBox())!;
  // The stage's top-left, 32px, and nothing else is there while it is shut.
  expect(closed.x).toBeLessThan(stage.x + 64);
  expect(closed.width).toBeLessThanOrEqual(32);
  await expect(trigger).toHaveAttribute("aria-expanded", "false");
  // Folded away rather than unmounted: the card's row is clipped to nothing, so its facts
  // are on the page but nowhere on screen (and inert, out of reach of focus).
  await expect(page.getByTestId("asset-identity")).not.toBeInViewport();

  await trigger.click();
  await expect(trigger).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByTestId("asset-progress")).toContainText(/annotated/i);
  await expect(page.getByTestId("asset-progress").locator("xpath=..")).toContainText("Frame 1 of 2");
  await expect(page.getByTestId("asset-identity")).toBeInViewport();
  await expect(page.getByTestId("frame-info-schema")).toContainText("pinned");
  // Opening it moved nothing: the corner placeholder keeps its size.
  expect((await page.getByTestId("frame-info").boundingBox())!.width).toBeCloseTo(closed.width, 0);

  await page.keyboard.press("Escape");
  await expect(trigger).toHaveAttribute("aria-expanded", "false");

  // `I` from the canvas, the same toggle.
  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("i");
  await expect(trigger).toHaveAttribute("aria-expanded", "true");
  // A press outside it, on the header's non-interactive progress pill.
  await page.getByTestId("job-progress").click();
  await expect(trigger).toHaveAttribute("aria-expanded", "false");
});

test("the frame dock and the bar never wrap, drop a control or leave the stage, down to the narrowest supported width", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent);
  // The last frame, where the bar carries the most: `Review job` joins undo and redo.
  await page.getByTestId("next-asset").click();
  await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");

  // 768 is `ANNOTATOR_MIN_VIEWPORT_PX` — one pixel below it the page renders the
  // too-narrow explanation instead, so this is the tightest the stage is ever
  // asked to be. The panel keeps its width; the picture absorbs it.
  await page.setViewportSize({ width: 768, height: 900 });
  await expect(page.getByTestId("annotation-page")).toBeVisible();

  const stage = (await page.getByTestId("canvas-stage").boundingBox())!;
  const dock = (await page.locator('aside[aria-label="Frame"]').boundingBox())!;
  const pill = (await page.getByTestId("frame-dock").boundingBox())!;
  const bar = (await page.getByTestId("tool-options").boundingBox())!;
  const end = (await page.getByTestId("context-end").boundingBox())!;
  expect(Math.round(dock.width)).toBe(256);
  // One row each: the frame dock is a 36px pill and the bar's controls sit in one line.
  expect(pill.height).toBeLessThanOrEqual(36.5);
  expect(bar.height).toBeLessThanOrEqual(48);
  expect(end.height).toBeLessThanOrEqual(bar.height);
  expect(end.x).toBeGreaterThanOrEqual(bar.x);
  expect(end.x + end.width).toBeLessThanOrEqual(bar.x + bar.width + 0.5);
  expect(bar.x + bar.width).toBeLessThanOrEqual(stage.x + stage.width + 0.5);

  for (const testId of ["tool-undo", "tool-redo", "open-review", "prev-asset", "open-gallery", "asset-position", "next-asset", "zoom-in", "fit"]) {
    await expect(page.getByTestId(testId), testId).toBeVisible();
  }
  // Every one of the bar's far-end controls is inside it, and none sits over another.
  const farEnd = [];
  for (const testId of ["open-review", "tool-undo", "tool-redo"]) {
    farEnd.push((await page.getByTestId(testId).boundingBox())!);
  }
  for (const control of farEnd) {
    expect(control.x).toBeGreaterThanOrEqual(end.x - 0.5);
    expect(control.x + control.width).toBeLessThanOrEqual(end.x + end.width + 0.5);
  }
  for (let i = 1; i < farEnd.length; i += 1) {
    expect(farEnd[i - 1]!.x + farEnd[i - 1]!.width).toBeLessThanOrEqual(farEnd[i]!.x + 0.5);
  }

  // The frame dock sits at the picture's foot, clear of the bar and the stage's
  // top-left ⓘ, and wholly inside the stage — the zoom in it too.
  const zoom = (await page.getByTestId("zoom-widget").boundingBox())!;
  const tag = (await page.getByTestId("frame-info").boundingBox())!;
  expect(pill.y).toBeGreaterThanOrEqual(bar.y + bar.height);
  expect(pill.y).toBeGreaterThanOrEqual(tag.y + tag.height);
  expect(pill.x).toBeGreaterThanOrEqual(stage.x);
  expect(pill.x + pill.width).toBeLessThanOrEqual(stage.x + stage.width);
  expect(pill.y + pill.height).toBeLessThanOrEqual(stage.y + stage.height);
  expect(zoom.x + zoom.width).toBeLessThanOrEqual(pill.x + pill.width + 0.5);
});

test("Save is inert until something changes, then sends exactly the new annotation", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  await expectNothingToSave(page);
  // Always mounted now, and silent while there is nothing to say.
  await expect(page.getByTestId("save-state")).toHaveAttribute("data-state", "idle");

  // Draw one box: digit 1 is `vehicle`, the pinned schema's first class.
  const canvas = page.getByTestId("annotator-canvas");
  const box = (await canvas.boundingBox())!;
  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("1");
  await page.mouse.move(box.x + box.width * 0.3, box.y + box.height * 0.3);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.6, box.y + box.height * 0.6, { steps: 8 });
  await page.mouse.up();

  await expect(page.getByTestId("save-state")).toContainText("Edited");
  await expect(page.getByTestId("object-count")).toHaveText("1");

  await saveNow(page);
  await expect.poll(() => sent.filter((r) => r.method() === "POST").length).toBeGreaterThan(0);

  const post = sent.find((r) => r.method() === "POST" && r.url().endsWith("/annotations"));
  const body = JSON.parse(post?.postData() ?? "[]") as Record<string, unknown>[];
  expect(body).toHaveLength(1);
  expect(body[0]["label_class"]).toBe("vehicle");
  // `toAnnotationCreate` drops the client-minted id and the provisional schema
  // version: the kernel mints one and stamps the other.
  expect(body[0]["id"]).toBeUndefined();
  expect(body[0]["schema_version"]).toBeUndefined();

  // Only creates — nothing was updated or deleted, so nothing else was sent.
  expect(sent.filter((r) => r.method() === "PATCH")).toHaveLength(0);
  expect(sent.filter((r) => r.method() === "DELETE")).toHaveLength(0);
});

/** The start moves this page sent, in the order they were sent. */
function startsSent(sent: Request[]): string[] {
  return sent
    .filter((request) => request.method() === "POST" && request.url().endsWith("/start"))
    .map((request) => new URL(request.url()).pathname.replace(/^\/api/, ""));
}

/**
 * The workspace routes into the annotator from an *approved* batch — a job's
 * `Open` in the batch's panel, a pasted URL — and looking must not start the
 * batch. The page opens read-only, and the banner's `Start annotating` makes both
 * moves in their one legal order: the batch, then the job once it is startable.
 */
test("an approved batch opens read-only, and Start annotating starts the batch, then the job", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, { batch: "approved", job: "pending" });

  await expect(page.getByTestId("readonly-banner")).toContainText("Viewing only.");
  await expect(page.getByTestId("class-row-vehicle-name")).toHaveCount(0);
  expect(startsSent(sent)).toEqual([]);

  await page.getByTestId("banner-start-batch").click();
  await expect.poll(() => startsSent(sent)).toEqual([
    `/batches/${BATCH}/start`,
    `/jobs/${JOB}/start`,
  ]);
  await expect(page.getByTestId("readonly-banner")).toHaveCount(0);
  await expect(page.getByTestId("class-row-vehicle-name")).toBeVisible();

  // …and the page is usable without a reload: draw one box, save, and the bar
  // answers Saved rather than a code.
  const canvas = page.getByTestId("annotator-canvas");
  const box = (await canvas.boundingBox())!;
  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("1");
  await page.mouse.move(box.x + box.width * 0.3, box.y + box.height * 0.3);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.6, box.y + box.height * 0.6, { steps: 8 });
  await page.mouse.up();
  await saveNow(page);
  await expect(page.getByTestId("save-state")).toContainText("All saved");
});

test("a refused Start annotating is sent once, never looped, and stays read-only", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, {
    batch: "approved",
    job: "pending",
    refuseBatchStart: "BATCH_NOT_IN_ANNOTATION",
  });

  await page.getByTestId("banner-start-batch").click();
  await expect.poll(() => startsSent(sent)).toEqual([`/batches/${BATCH}/start`]);
  await expect(page.getByTestId("opening-refusal")).toContainText(/not open for annotation/i);

  // Force a run of re-renders, then look at the wire. The zoom is the re-render
  // that survives read-only: it moves the viewport, not the document.
  const zoomIn = page.getByTestId("zoom-in");
  for (let notch = 0; notch < 8; notch += 1) await zoomIn.click();
  await expect(page.getByTestId("zoom-readout")).not.toHaveText("100%");
  await expect(page.getByTestId("opening-refusal")).toContainText(/not open for annotation/i);
  await expect(page.getByTestId("readonly-banner")).toContainText("Viewing only.");

  // Once — and the job's own start never fired, because the batch never reached
  // `in_annotation` for it to be legal in.
  expect(startsSent(sent)).toEqual([`/batches/${BATCH}/start`]);
});

/**
 * The stale-declaration window, and a source of intermittent red.
 *
 * The page fires its opening moves against a *cached* read of the job. An
 * invalidation's refetch is asynchronous, so there is a window where the cache
 * still says `pending` and declares `start` while the server has already moved
 * the job on — and the kernel answers that second start `INVALID_TRANSITION`.
 *
 * Two things were wrong with what happened next, and they are separable.
 *
 * The first is this one: writing the refusal into the slot the **save** reports
 * through, and never clearing it, makes a save that fully succeeded render
 * `INVALID_TRANSITION`'s prose instead of `Saved`, for the life of the mount, for
 * a reason that had nothing to do with the save. A slot that can be filled by an
 * unrelated failure is not a report.
 */
test("a save reports its own outcome, not an opening move's refusal", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, {
    batch: "in_annotation",
    job: "pending",
    refuseJobStart: "INVALID_TRANSITION",
  });

  await expect.poll(() => startsSent(sent)).toEqual([`/jobs/${JOB}/start`]);

  const canvas = page.getByTestId("annotator-canvas");
  const box = (await canvas.boundingBox())!;
  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("1");
  await page.mouse.move(box.x + box.width * 0.3, box.y + box.height * 0.3);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.6, box.y + box.height * 0.6, { steps: 8 });
  await page.mouse.up();
  await saveNow(page);

  // The save landed, so the save says so. This is the assertion the cycle suite
  // was making at `cycle.spec.ts:321` when it failed.
  await expect(page.getByTestId("save-state")).toContainText("All saved");
});

/**
 * The second half: an opening move refused **because it was already made** is
 * not a failure, and reporting it is reporting a non-event.
 *
 * `start` moves a job `pending → in_progress`. The only way that is refused
 * `INVALID_TRANSITION` is that the job is no longer `pending` — which is the
 * state the effect was trying to reach. The honest answer is to go and read the
 * truth, not to tell somebody their page is broken. Anything else the kernel
 * refuses with still surfaces; the scenario above this one proves that.
 */
test("an opening move refused as already-made is not reported, and the page re-reads", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, {
    batch: "in_annotation",
    job: "pending",
    refuseJobStart: "INVALID_TRANSITION",
  });

  await expect.poll(() => startsSent(sent)).toEqual([`/jobs/${JOB}/start`]);

  // Nothing is claimed at the user. The page opened, the job is open, and the
  // one thing that happened is a POST nobody needed to know about.
  await expect(page.getByTestId("opening-refusal")).toBeHidden();
  await expectNothingToSave(page);

  // And it went back to the wire rather than trusting the read that misled it:
  // a second `GET /jobs/{id}` after the refusal is the re-read.
  const reads = (): number =>
    sent.filter((r) => r.method() === "GET" && new URL(r.url()).pathname.endsWith(`/jobs/${JOB}`))
      .length;
  await expect.poll(reads).toBeGreaterThan(1);
});

/**
 * The slot contract on its own, with a refusal that is **not** suppressed.
 *
 * The two halves need separating, or reverting either one leaves the
 * other's test green. `INVALID_TRANSITION` never reaches the bar, so a
 * scenario built on it cannot tell whether the save's slot still falls back to
 * an opening refusal. This one uses a refusal that does reach the bar — the
 * batch closed under a stale read, which `require_open_batch` answers
 * `BATCH_NOT_IN_ANNOTATION` — and then saves successfully anyway, because the
 * stub is the server and the page's cache is what is stale.
 *
 * Both statements must be true at once: the opening failure is still on screen,
 * and the save reports the save.
 */
test("an opening refusal stays on the bar without claiming the next save failed", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, {
    batch: "in_annotation",
    job: "pending",
    refuseJobStart: "BATCH_NOT_IN_ANNOTATION",
  });

  await expect(page.getByTestId("opening-refusal")).toContainText(/not open for annotation/i);

  const canvas = page.getByTestId("annotator-canvas");
  const box = (await canvas.boundingBox())!;
  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("1");
  await page.mouse.move(box.x + box.width * 0.3, box.y + box.height * 0.3);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.6, box.y + box.height * 0.6, { steps: 8 });
  await page.mouse.up();
  await saveNow(page);

  await expect(page.getByTestId("save-state")).toContainText("All saved");
  // …and the opening failure did not disappear either. It is a fact about this
  // page, not about the last press.
  await expect(page.getByTestId("opening-refusal")).toContainText(/not open for annotation/i);
});

test("the zoom buttons drive the same stage mod+0 resets", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  const readout = page.getByTestId("zoom-readout");
  // Waited for, not read: `onViewChange` fires in an effect after mount, so the
  // readout is `—` until the fit is announced. Reading it straight away passes on a
  // quiet machine and fails under load, which is what this scenario did once.
  await expect(readout).toHaveText(/%$/);
  const fitted = (await readout.textContent()) ?? "";

  await page.getByTestId("zoom-in").click();
  await expect(readout).not.toHaveText(fitted);

  await page.getByTestId("fit").click();
  await expect(readout).toHaveText(fitted);

  // …and the chord reaches the same implementation, which is why `mod+0` stays
  // intercepted by the adapter rather than forwarded to the host.
  await page.getByTestId("zoom-in").click();
  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("ControlOrMeta+0");
  await expect(readout).toHaveText(fitted);
});

/**
 * The zoom's three settled facts, in the one place all three are visible.
 *
 * The ceiling is a decision rather than a bug: past 8x the picture has no more
 * information in it, and the browser's raster of a scaled stage is where the frame
 * budget goes (`docs/content/annotations.md`, "The ceiling is raster"). What a person must
 * not meet is a control that accepts presses and does nothing — so the limit is
 * *stated* at both ends, the readout stops at the capped number, and deep zoom
 * shows real pixel blocks instead of interpolated blur.
 *
 * A wheel notch and not twenty button presses: `zoomAbout` is exponential, so one
 * large `deltaY` lands on the ceiling in a single event, and it exercises the path
 * that has no button to be disabled — a wheel past the limit must stop too.
 */
test("the zoom stops at 8x, and the control says so rather than going quiet", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  const readout = page.getByTestId("zoom-readout");
  const zoomIn = page.getByTestId("zoom-in");
  await expect(readout).toHaveText(/%$/);

  // Below the pixelated threshold at the fit, which is what makes the assertion
  // after the wheel a change rather than a coincidence.
  await expect(page.getByTestId("annotator-image")).toHaveCSS("image-rendering", "auto");
  await expect(zoomIn).toHaveAttribute("data-at-bound", "false");

  // Moved onto the pane before *every* notch, never once at the top. The wheel
  // listener is the pane's own, and a `mouse.wheel` after a button press is
  // dispatched wherever that press left the cursor — over the header, where it
  // reaches nothing. That silently turned this scenario's refusal assertions into
  // assertions about a wheel event nobody received.
  const wheelOverCanvas = async (delta: number): Promise<void> => {
    const box = await page.getByTestId("annotator-root").boundingBox();
    if (box === null) throw new Error("annotator-root has no bounding box");
    // Held, because a bare wheel pans (#576). Without it this scenario would
    // still move the picture and would assert nothing at all about the zoom.
    await zoomWheel(page, { x: box.x + box.width / 2, y: box.y + box.height / 2 }, delta);
  };

  await wheelOverCanvas(-4000);

  // The capped value exactly — never an uncapped internal number, and never a
  // rounding of one. `MAX_ZOOM` is 8.
  await expect(readout).toHaveText("800%");
  await expect(page.getByTestId("annotator-image")).toHaveCSS("image-rendering", "pixelated");

  // Disabled with the reason, and `aria-disabled` rather than the native
  // attribute — a natively disabled button takes no pointer events, so its
  // tooltip never opens and the reason is unreadable.
  await expect(zoomIn).toHaveAttribute("aria-disabled", "true");
  await expect(zoomIn).toHaveAttribute("aria-label", "Maximum zoom — 8× image pixels");
  await zoomIn.hover();
  await expect(page.getByRole("tooltip")).toHaveText("Maximum zoom — 8× image pixels");

  // Playwright's own actionability check reads `aria-disabled`, so an ordinary
  // click waits for it to become enabled and times out — which is the assertion
  // this line makes, and evidence the control is disabled to more than the eye.
  await expect(zoomIn).toBeDisabled();

  // Both ways past it are refused, and neither moves the readout. The press is
  // forced past the actionability wait on purpose: the guard inside `onClick` is
  // what refuses, and a click that never lands would not exercise it.
  await zoomIn.click({ force: true });
  await wheelOverCanvas(-4000);
  await expect(readout).toHaveText("800%");

  // The floor gets the same treatment.
  const zoomOut = page.getByTestId("zoom-out");
  await expect(zoomOut).toHaveAttribute("data-at-bound", "false");
  await wheelOverCanvas(8000);
  await expect(readout).toHaveText("5%");
  await expect(zoomOut).toHaveAttribute("aria-disabled", "true");
  await expect(page.getByTestId("annotator-image")).toHaveCSS("image-rendering", "auto");
  // …and the other control is live again, which is what tells the two apart from
  // a pair that is simply always disabled.
  await expect(zoomIn).toHaveAttribute("data-at-bound", "false");
});

test("excluding a frame in the review settles it, and stays on it", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  // There is no Skip beside the picture: a frame is excluded from the job's review,
  // opened here with `r`, and the move names the tile it is on.
  await expect(page.getByTestId("skip")).toHaveCount(0);
  await openReview(page);
  await reviewTile(page, "asset-1").getByTestId("review-skip").click();
  await expect.poll(() => sent.filter((r) => r.method() === "PUT").length).toBeGreaterThan(0);

  const put = sent.find((r) => r.method() === "PUT");
  expect(JSON.parse(put?.postData() ?? "{}")).toEqual({ progress: "skipped" });
  expect(put?.url()).toContain("/asset-1/progress");
  await closeReview(page);
  // Settling a frame no longer advances: the review is a place to decide, not a
  // flow verb, and the frame on screen simply says what became of it.
  await expectProgress(page, "skipped");
  await expect(page.getByTestId("skipped-notice")).toBeVisible();
  await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 2");
  await expect(page).toHaveURL(/asset=asset-1/);
});

/**
 * The address bar names the frame on screen.
 *
 * Left alone, `?asset=` records where the annotator was *entered* — the next and
 * previous buttons move through the job in component state and never touch it.
 * Copy the URL on frame 7, send it, and the reader lands on frame 1 with nothing
 * saying so; worse, they answer about a picture that was never meant.
 *
 * `data-asset` on the page root is the truth these assert against, and it is here
 * for exactly this reason: a harness reading the frame *out of the URL* writes
 * against the wrong id and watches every assertion pass. So the claim
 * worth pinning is not "the URL changes" but "the URL and the screen agree".
 */
async function frameOnScreen(page: Page): Promise<{ url: string | null; screen: string | null }> {
  return {
    url: new URL(page.url()).searchParams.get("asset"),
    screen: await page.getByTestId("annotation-page").getAttribute("data-asset"),
  };
}

test("the address names the frame on screen, and keeps naming it as the job is walked", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  // Entered with no parameter at all, which is a legitimate way in — a reload, or
  // a job id typed by hand. The frame it lands on is now sendable.
  await expect(page).toHaveURL(/asset=asset-1/);
  expect(await frameOnScreen(page)).toEqual({ url: "asset-1", screen: "asset-1" });

  await page.getByTestId("next-asset").click();
  await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");
  expect(await frameOnScreen(page)).toEqual({ url: "asset-2", screen: "asset-2" });

  await page.getByTestId("prev-asset").click();
  await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 2");
  expect(await frameOnScreen(page)).toEqual({ url: "asset-1", screen: "asset-1" });
});

test("the address follows the walk even when the link named a frame to start on", async ({
  page,
}) => {
  const sent: Request[] = [];
  await serveApi(page, sent);
  // The way in that actually happens: the annotator writes the frame it is showing
  // into the address as it walks, so a reload or a shared link carries `?asset=`.
  // Entering *without* one cannot tell "reports the frame on screen" apart from
  // "reports the frame it was entered on" — they are the same value there, and
  // the second is the defect.
  await page.goto(`/jobs/${JOB}?asset=asset-1`);
  await page.getByTestId("token-input").fill("a-token");
  await page.getByTestId("token-submit").click();
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  expect(await frameOnScreen(page)).toEqual({ url: "asset-1", screen: "asset-1" });

  await page.getByTestId("next-asset").click();
  await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");
  expect(await frameOnScreen(page)).toEqual({ url: "asset-2", screen: "asset-2" });
});

test("walking the job leaves the history alone, so Back still means leave", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);
  await expect(page).toHaveURL(/asset=asset-1/);

  // `replace`, not `push`, and this is the assertion that tells them apart. With
  // `push`, Back would walk an annotation session backwards one picture at a time
  // — the browser's own button turned into an undo nobody asked for, two keys away
  // from the real one.
  const before = await page.evaluate(() => history.length);
  await page.getByTestId("next-asset").click();
  await expect(page).toHaveURL(/asset=asset-2/);
  expect(await page.evaluate(() => history.length)).toBe(before);
});

test("a reload lands on the frame the address names, not back at the start", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  await page.getByTestId("next-asset").click();
  await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");

  await page.reload();
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");
  expect(await frameOnScreen(page)).toEqual({ url: "asset-2", screen: "asset-2" });
});

/**
 * A skipped asset must not be a dead end.
 *
 * The kernel is right and is not the problem — `progress_after_annotating`
 * moves an asset only between `unannotated` and `annotated`, because `skipped` is
 * a person's decision and drawing a box does not contradict a decision. What was
 * needed is the door the kernel names: `ASSET_PROGRESS_TRANSITIONS` allows
 * exactly one exit from `skipped`. Without it a user
 * can label a skipped asset, watch `Save` succeed, and lose the work at
 * promotion — `PROMOTABLE_PROGRESS` excludes `skipped`.
 */
test("a skipped asset says so, and the page offers the kernel's one way out", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, progressStore({ "asset-1": "skipped", "asset-2": "annotated" }));

  // 1. It says so — visibly, not by the absence of something.
  await expectProgress(page, "skipped");

  // 2. …and the way back is offered on the notice that says so, labelled for what it
  //    does.
  await expect(page.getByTestId("skipped-notice")).toContainText(/excluded/i);
  await expect(page.getByTestId("unskip")).toHaveText("Include again");
  await page.getByTestId("unskip").click();

  await expect.poll(() => sent.filter((r) => r.method() === "PUT").length).toBeGreaterThan(0);
  const put = sent.find((r) => r.method() === "PUT");
  // Spelled the way the kernel spells it. `skipped -> unannotated` is the only
  // edge out; anything else would be asking for a refusal.
  expect(JSON.parse(put?.postData() ?? "{}")).toEqual({ progress: "unannotated" });

  // 3. Reversing a decision is about *this* asset, so it does not advance the way
  //    settling one does — the user came back here to work on it.
  await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 2");

  // 4. …and the page reflects what actually changed: the notice is gone, the frame
  //    can be excluded again from the review, and `Accept` stays absent from its
  //    tile because `unannotated` is not where that move is legal. The gate is the
  //    kernel's and is not loosened to paper over this.
  await expectProgress(page, "unannotated");
  await expect(page.getByTestId("skipped-notice")).toHaveCount(0);
  await openReview(page);
  await expect(reviewTile(page, "asset-1").getByTestId("review-skip")).toBeVisible();
  await expect(reviewTile(page, "asset-1").getByTestId("review-accept")).toHaveCount(0);
  await closeReview(page);
});

test("a skipped asset cannot be drawn on at all, and the page says how to get it back", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent, progressStore({ "asset-1": "skipped", "asset-2": "annotated" }));

  // **This scenario used to assert the opposite — that drawing on a skipped frame
  // saved.** It did, and that was the hole: `PROMOTABLE_PROGRESS` excludes
  // `skipped`, so the labels were stored and then dropped at promotion, with
  // every layer agreeing because each half is separately valid. The kernel closes
  // it (`WRITABLE_PROGRESS`, 409 `ASSET_NOT_WRITABLE`); this closes it
  // in the browser, so the work is never drawn rather than drawn and refused.
  const canvas = page.getByTestId("annotator-canvas");
  const box = (await canvas.boundingBox())!;
  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("1");
  await page.mouse.move(box.x + box.width * 0.3, box.y + box.height * 0.3);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.6, box.y + box.height * 0.6, { steps: 8 });
  await page.mouse.up();

  // Nothing was drawn, so there is nothing to save and no request to send. That
  // is the guarantee `readOnly` on the canvas exists for: a host that only greyed
  // out the Save would still have a box on the screen and no way to keep it.
  await expect(page.getByTestId("object-count")).toHaveText("0");
  await expectNothingToSave(page);
  expect(sent.filter((r) => r.method() === "POST" && r.url().includes("/annotations"))).toEqual([]);

  // And the way back is one click, on the same bar.
  await expectProgress(page, "skipped");
  await expect(page.getByTestId("skipped-notice")).toBeVisible();
  await expect(page.getByTestId("unskip")).toBeEnabled();
});

/**
 * Read-only mode, which did not exist — audit finding F2.
 *
 * The batch is `completed`, so the kernel declares nothing on any of its frames
 * and every write it could send would answer 409. What shipped instead was a
 * fully live editor: the canvas drew, the palette armed tools, the panel deleted
 * objects, and the first Save rendered `BATCH_NOT_IN_ANNOTATION` as a raw badge —
 * with navigation blocked while dirty, because `go()` commits first. The only way
 * out was to undo your own work.
 */
test("a completed batch opens as a viewer, and says so", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, { batch: "completed", job: "completed" });

  const banner = page.getByTestId("readonly-banner");
  await expect(banner).toBeVisible();
  // Prose with a route onward, not a code. The forward-only correction model is
  // the answer to "then how do I fix this frame".
  await expect(banner).toContainText(/viewing only/i);
  await expect(banner).toContainText(/correction batch/i);

  // Every control that writes is out, absent rather than disabled: the frame's
  // verbs leave once the job is closed, which a completed batch's is.
  await expectNothingToSave(page);
  await expect(page.getByTestId("confirm")).toHaveCount(0);
  // …and the review's tiles offer none of their moves either.
  await openReviewAll(page);
  for (const action of ["confirm", "skip", "restore", "submit_for_review", "accept", "return_to_annotator"] as const) {
    await expect(reviewMove(page, "asset-1", action), action).toHaveCount(0);
  }
  await closeReview(page);

  // The strip is present and carries navigation only (#576). It used to be
  // absent entirely, and the reason was sound while every control on it picked a
  // drawing tool — but navigating a batch nobody may edit is most of what a
  // viewer does, and on a trackpad the hand is the only way to do it.
  await expect(page.getByTestId("tool-palette")).toHaveCount(1);
  await expect(page.getByTestId("tool-hand")).toHaveCount(1);
  await expect(page.getByTestId("tool-help")).toHaveCount(1);
  for (const drawing of ["tool-select", "tool-bbox", "tool-polygon", "tool-add-class", "tool-undo"]) {
    await expect(page.getByTestId(drawing)).toHaveCount(0);
  }
});

test("a completed batch's canvas cannot be drawn on, however hard it is asked", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, { batch: "completed", job: "completed" });

  const canvas = page.getByTestId("annotator-canvas");
  const box = (await canvas.boundingBox())!;
  await page.getByTestId("annotator-root").focus();
  // A class hotkey, then a full drag — the exact gesture that draws a box.
  await page.keyboard.press("1");
  await page.mouse.move(box.x + box.width * 0.3, box.y + box.height * 0.3);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.6, box.y + box.height * 0.6, { steps: 8 });
  await page.mouse.up();

  // The claim, and the reason `readOnly` is a prop on the engine rather than a
  // convention in the host: pointer input goes straight into the machine, so a
  // greyed-out toolbar would not have stopped this.
  await expect(page.getByTestId("object-count")).toHaveText("0");
  await expectNothingToSave(page);
  expect(sent.filter((r) => r.method() === "POST" && r.url().includes("/annotations"))).toEqual([]);
});

/**
 * The add-a-class doors, closed by absence: the classes
 * region does not render in the read-only mode at all, so no create path into
 * the add-a-class dialog exists — the region, its filter, its quick-create and
 * its hotkey badges are gone, and the objects region takes the whole panel.
 */
test("a completed batch's viewer renders no classes region, and the objects region takes the panel", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, { batch: "completed", job: "completed" });
  await expect(page.getByTestId("readonly-banner")).toBeVisible();

  await expect(page.getByTestId("class-region")).toHaveCount(0);
  await expect(page.getByTestId("class-add")).toHaveCount(0);
  await expect(page.getByTestId("class-filter")).toHaveCount(0);
  await expect(page.getByTestId("panel-split")).toHaveCount(0);
  await expect(page.getByTestId("add-class-dialog")).toHaveCount(0);

  // `c` reaches nothing: the chord is still claimed, and there is no filter for
  // it to focus, so the keyboard stays on the canvas root.
  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("c");
  await expect(page.getByTestId("annotator-root")).toBeFocused();

  // The layout half of decision (a): the objects region is handed the whole
  // panel by the same flex rule that always sized it. Measured, not assumed —
  // the region's top sits where the classes region used to, at the panel's
  // padding edge.
  const panel = (await page.getByTestId("annotator-panel").boundingBox())!;
  const objects = (await page.getByTestId("objects-region").boundingBox())!;
  expect(objects.y - panel.y).toBeLessThanOrEqual(12);
  expect(panel.y + panel.height - (objects.y + objects.height)).toBeLessThanOrEqual(12);
});

/** A stored `vehicle` box on the given asset, in the wire mirror's exact shape. */
function storedBox(assetId: string): Wire["AnnotationOut"] {
  return {
    id: "seeded-1",
    asset_id: assetId,
    label_class: "vehicle",
    schema_version: 3,
    geometry: { type: "bbox", x: 40, y: 40, width: 44, height: 34 },
    attributes: {},
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
  };
}

/**
 * Read-only selection highlights and advertises nothing: no grips, no vertex
 * dots. The editor is asserted beside it, so the claim is about the mode and not
 * about the fixture. The cursor no longer separates them (#567) and is not
 * compared here.
 */
test("read-only selection grows no handles, where the editor's does", async ({
  page,
}) => {
  const sent: Request[] = [];
  // A stored box, seeded at the stub: a completed batch's viewer cannot draw
  // one, which is the point of the mode.
  await openJob(page, sent, undefined, { batch: "completed", job: "completed" }, undefined, [
    storedBox("asset-1"),
  ]);
  await expect(page.getByTestId("object-row-0")).toBeVisible();

  // Select on the canvas — the viewer's one pointer gesture.
  const shape = page.locator("[data-annotation-id]").first();
  const box = (await shape.boundingBox())!;
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await expect(page.getByTestId("object-row-0")).toHaveAttribute("data-selected", "true");

  // (c) Selection did not grow handles…
  await expect(page.locator("[data-handle]")).toHaveCount(0);
  await expect(page.locator("[data-vertex]")).toHaveCount(0);

});

test("the editor grows grips on selection, and hovering a shape stays a plain arrow", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, undefined, [storedBox("asset-1")]);
  await expect(page.getByTestId("object-row-0")).toBeVisible();

  const shape = page.locator("[data-annotation-id]").first();
  const box = (await shape.boundingBox())!;
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await expect(page.getByTestId("object-row-0")).toHaveAttribute("data-selected", "true");

  await expect(page.locator("[data-handle]").first()).toBeVisible();

  // Hovering the body is a plain arrow, not the four-arrow `move` (#567). Only a
  // browser has a computed cursor at all.
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  const editing = await page
    .getByTestId("annotator-pane")
    .evaluate((node) => getComputedStyle(node).cursor);
  expect(editing).toBe("default");
});

/**
 * Selection is one state, reflected everywhere. A shape
 * picked on the canvas selects its panel row and scrolls it into view — here
 * with enough objects that the row genuinely starts outside the scroller.
 */
test("selecting on the canvas scrolls the object's row into view", async ({ page }) => {
  const sent: Request[] = [];

  // Seeded, not drawn: 20 real drags under a loaded ten-worker gate both
  // starve the 20s test-timeout budget and can swallow a gesture entirely
  // (#550) — the claim this scenario makes is selection→scroll, and drawing
  // was only ever setup for it. Four rows of 10 non-overlapping boxes, well
  // inside the stub's 640×480 asset frame (`asset()` above — not the demo
  // page's 1280×720 `ASSET` in `_frame.ts`, a different fixture entirely) and
  // at least 20px from every edge and every neighbour. Forty, because the
  // panel's one-line rows fit twenty in the list at this viewport, and the row
  // has to start outside the scroller for the claim to mean anything.
  const seededCount = 40;
  const seeded = Array.from({ length: seededCount }, (_, index): Wire["AnnotationOut"] => ({
    id: `seeded-${String(index + 1).padStart(2, "0")}`,
    asset_id: "asset-1",
    label_class: "vehicle",
    schema_version: 3,
    geometry: {
      type: "bbox",
      x: 20 + (index % 10) * 60,
      y: 40 + Math.floor(index / 10) * 105,
      width: 40,
      height: 60,
    },
    attributes: {},
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
  }));
  await openJob(page, sent, undefined, undefined, undefined, seeded);

  // The render settle: with the objects seeded rather than drawn, this is no
  // longer a wait for the last gesture to land — it is the checkpoint that
  // the page finished mounting all 20 rows before anything is clicked.
  await expect(page.getByTestId("object-count")).toHaveText(`${seededCount}`);

  // The page opens in the select tool already (the suite's own "the palette
  // is on the page as it opens, with select" scenario), so no arming press is
  // needed. Select the *last* shape first — its row is the one the panel
  // starts scrolled away from, so selecting it is what scrolls the list to
  // the bottom and pushes row 0 out through the top.
  // On the canvas: the panel's rows carry `data-annotation-id` too.
  const shapes = page.getByTestId("annotation-layer").locator("[data-annotation-id]");
  const last = shapes.last();
  const lastTarget = (await last.boundingBox())!;
  await page.mouse.click(lastTarget.x + lastTarget.width / 2, lastTarget.y + lastTarget.height / 2);

  // Precondition, polled for the same after-paint reason as the bounds below:
  // row 0 must have left through the scroller's top before the click on the
  // first shape can bring it back. Without this, a scroll that never happens
  // at all would pass the "comes back" claim vacuously.
  const row = page.getByTestId("object-row-0");
  const scroller = page.getByTestId("objects-scroller");
  await expect
    .poll(async () => {
      const pane = (await scroller.boundingBox())!;
      const where = (await row.boundingBox())!;
      return pane.y - (where.y + where.height);
    })
    .toBeGreaterThanOrEqual(0);

  // Select the *first* box on the canvas while the list sits scrolled to the
  // bottom. Its row must come back into the scroller.
  const first = shapes.first();
  const target = (await first.boundingBox())!;
  await page.mouse.click(target.x + target.width / 2, target.y + target.height / 2);

  await expect(row).toHaveAttribute("data-selected", "true");
  // The scroll lands in a passive effect after paint (each ObjectRow watches its
  // own `selected`), so `data-selected` flips a frame before the row has moved.
  // Read once, the geometry races that frame — and under a loaded ten-worker run
  // the race loses (#550). Both bounds are therefore polled: the claim is "the
  // row ends up inside the scroller", not "it is inside by the time the
  // attribute flips". Same ±1px tolerance as before, per bound.
  await expect
    .poll(async () => {
      const pane = (await scroller.boundingBox())!;
      const where = (await row.boundingBox())!;
      return where.y - pane.y;
    })
    .toBeGreaterThanOrEqual(-1);
  await expect
    .poll(async () => {
      const pane = (await scroller.boundingBox())!;
      const where = (await row.boundingBox())!;
      return pane.y + pane.height - (where.y + where.height);
    })
    .toBeGreaterThanOrEqual(-1);
});

/**
 * **The transition itself**, which is the part easiest to get wrong.
 *
 * Without the job dimension, pressing Finish completes the job and leaves the
 * workspace a live editor — tool strip, classes panel, Skip, Save and next, on
 * every frame — because the declaration the page reads does not move. Completing
 * a job does not complete its batch (`BatchService` derives that separately), so
 * the batch dimension cannot cover it; `asset_actions` reads the job's state, and the
 * invalidation the mutation already performed does the rest.
 *
 * Asserted **in place**: a sentinel written on `window` before the press is read
 * back after it, so a reload — which would hide the whole defect by rebuilding
 * the page from a fresh fetch — fails the test rather than passing it.
 */
test("finishing the job turns the workspace into a viewer in place, on every frame", async ({
  page,
}) => {
  const sent: Request[] = [];
  // Both frames settled, so the job declares `complete` and Finish is live; a
  // stored box on the last frame so the post-transition selection rules have
  // something to select.
  await openJob(
    page,
    sent,
    progressStore({ "asset-1": "annotated", "asset-2": "annotated" }),
    openedWorld(),
    undefined,
    [storedBox("asset-2")],
  );

  // Frame 2 of 2 — where the bar offers `Review job`, the review being where Finish
  // job lives now.
  await page.getByTestId("next-asset").click();
  await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");

  // The editor, before: the state the defect left behind afterwards.
  await expect(page.getByTestId("tool-palette")).toBeVisible();
  await expect(page.getByTestId("class-region")).toBeVisible();
  await expect(page.getByTestId("readonly-banner")).toHaveCount(0);
  // Finish job is not on any frame: it is in the review, and filled once nothing
  // is outstanding.
  await expect(page.getByTestId("finish-job")).toHaveCount(0);
  await page.getByTestId("open-review").click();
  const finish = page.getByTestId("job-review").getByTestId("finish-job");
  await expect(finish).toHaveAttribute("data-withheld", "false");

  await page.evaluate(() => {
    (window as unknown as { __sameDocument?: number }).__sameDocument = 439;
  });
  await finish.click();
  // The review closes on success: the viewer is what the person came to see.
  await expect(page.getByTestId("job-review")).toHaveCount(0);

  // The mode flipped, and the banner names the cause the batch cannot: this
  // batch is still `in_annotation`, so there is no correction route to offer and
  // the sentence stops at the cause.
  const banner = page.getByTestId("readonly-banner");
  await expect(banner).toBeVisible();
  await expect(banner).toContainText(/viewing only/i);
  await expect(banner).toContainText(/this job is finished/i);
  await expect(page.getByTestId("banner-create-correction")).toHaveCount(0);

  // Same document — no navigation, no reload.
  expect(
    await page.evaluate(() => (window as unknown as { __sameDocument?: number }).__sameDocument),
  ).toBe(439);

  // Visible success, in the vocabulary the add-a-class chain already uses.
  await expect(page.getByText(/job finished/i).first()).toBeVisible();

  // Everything that only ever performed an edit is **absent**, not disabled —
  // the strip included, down to the one button on it that is navigation (#576).
  await expect(page.getByTestId("tool-select")).toHaveCount(0);
  await expect(page.getByTestId("tool-undo")).toHaveCount(0);
  await expect(page.getByTestId("tool-hand")).toHaveCount(1);
  await expect(page.getByTestId("class-region")).toHaveCount(0);
  await expect(page.getByTestId("panel-split")).toHaveCount(0);
  await expect(page.getByTestId("confirm")).toHaveCount(0);
  await expectNothingToSave(page);
  // The job's own control is in the review still, and states the outcome. A viewer
  // may look at the review too, so it opens by key.
  await openReview(page);
  const finished = page.getByTestId("job-review").getByTestId("finish-job");
  await expect(finished).toHaveText(/finished/i);
  await expect(finished).toBeDisabled();
  await closeReview(page);

  // The objects region takes the whole panel, measured after the flip
  // rather than assumed from the completed-batch scenario.
  const panel = (await page.getByTestId("annotator-panel").boundingBox())!;
  const objects = (await page.getByTestId("objects-region").boundingBox())!;
  expect(objects.y - panel.y).toBeLessThanOrEqual(12);
  expect(panel.y + panel.height - (objects.y + objects.height)).toBeLessThanOrEqual(12);

  // Both read-only rules hold on the far side of the transition: a press selects,
  // the row follows, and the selection grows no handles.
  const shape = page.locator("[data-annotation-id]").first();
  const where = (await shape.boundingBox())!;
  await page.mouse.click(where.x + where.width / 2, where.y + where.height / 2);
  await expect(page.getByTestId("object-row-0")).toHaveAttribute("data-selected", "true");
  await expect(page.locator("[data-handle]")).toHaveCount(0);
  await expect(page.locator("[data-vertex]")).toHaveCount(0);

  // **Every frame, not only the one Finish was pressed on.** Navigation is what
  // proves it, and navigation still working is half the decision.
  await page.getByTestId("prev-asset").click();
  await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 2");
  await expect(page.getByTestId("readonly-banner")).toBeVisible();
  await expect(page.getByTestId("tool-select")).toHaveCount(0);
  await expect(page.getByTestId("tool-hand")).toHaveCount(1);
  await expect(page.getByTestId("class-region")).toHaveCount(0);

  // The other half: the gallery still opens, and no save-first guard engages —
  // there is nothing to save.
  await page.getByTestId("open-gallery").click();
  await expect(page.getByTestId("frame-gallery")).toBeVisible();
  expect(sent.filter((r) => r.method() === "POST" && r.url().includes("/annotations"))).toEqual([]);
});

/**
 * The one frame where the read-only mode could say nothing at all: a banner
 * that renders only while the frame is not skipped leaves a skipped frame in a
 * completed batch with no "viewing only", no route onward, and a skipped notice
 * whose "Un-skip it" names a move the wire withholds there.
 */
test("a skipped frame in a completed batch still says viewing only, and names the correction path", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent, progressStore({ "asset-1": "skipped", "asset-2": "annotated" }), {
    batch: "completed",
    job: "completed",
  });

  const banner = page.getByTestId("readonly-banner");
  await expect(banner).toBeVisible();
  await expect(banner).toContainText(/viewing only/i);
  await expect(page.getByTestId("banner-create-correction")).toBeVisible();

  // The notice's remedy is not available here, so the banner is the one surface
  // that speaks — two banners saying different things about one frame is how a
  // person learns to trust neither.
  await expect(page.getByTestId("skipped-notice")).toHaveCount(0);
  // Absent rather than disabled — the frame's own verbs leave once
  // the job is closed, and a completed batch's is. Inside an *open* batch this
  // same frame keeps its Un-skip, which is the distinction that rule turns on.
  await expect(page.getByTestId("unskip")).toHaveCount(0);
});

/**
 * The browser's native image drag must be impossible in every mode. A
 * drag on the asset means whatever the active tool means — draw, move, pan —
 * and a gesture that lifts a ghost of the picture instead is one the product
 * never offers. Two `<img>` elements exist product-wide: the canvas image
 * (inert since the adapter's first commit — `draggable` off, no pointer
 * events) and `AssetThumbnail`, which the frame-gallery overlay puts inside
 * the workspace. Both are held here, against real browser drag machinery.
 */

/** Count native drags anywhere on the page, before any gesture runs. */
async function armDragCounter(page: Page): Promise<void> {
  await page.evaluate(() => {
    const counted = window as { __drags?: number };
    counted.__drags = 0;
    document.addEventListener(
      "dragstart",
      () => {
        counted.__drags = (counted.__drags ?? 0) + 1;
      },
      true,
    );
  });
}

async function nativeDrags(page: Page): Promise<number> {
  return page.evaluate(() => (window as { __drags?: number }).__drags ?? 0);
}

test("no drag lifts the picture, and the tool's own gesture survives the attempt", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent);
  await armDragCounter(page);

  // A long, slow drag straight across the image with the select tool — the
  // exact gesture that picks a picture up in a browser that offers it.
  const canvas = page.getByTestId("annotator-canvas");
  const box = (await canvas.boundingBox())!;
  await page.mouse.move(box.x + box.width * 0.2, box.y + box.height * 0.5);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.8, box.y + box.height * 0.5, { steps: 12 });
  await page.mouse.up();
  expect(await nativeDrags(page)).toBe(0);

  // The gallery overlay's thumbnails are pictures too, inside the workspace.
  await page.getByTestId("open-gallery").click();
  const tile = page.getByTestId("frame-gallery").getByTestId("thumbnail").first();
  await expect(tile).toBeVisible();
  const thumb = (await tile.boundingBox())!;
  await page.mouse.move(thumb.x + thumb.width * 0.3, thumb.y + thumb.height * 0.5);
  await page.mouse.down();
  await page.mouse.move(thumb.x + thumb.width * 2, thumb.y + thumb.height * 0.5, { steps: 12 });
  await page.mouse.up();
  expect(await nativeDrags(page)).toBe(0);
  await page.keyboard.press("Escape");
  // Waited for, not fired and forgotten: the frame dock's panel hands the
  // keyboard back to the canvas as it goes, and a `focus()` racing it would leave
  // the digit arming nothing and the drag drawing nothing. Every other `Escape`
  // in this file is followed by the same kind of assertion.
  await expect(page.getByTestId("frame-gallery")).toHaveCount(0);

  // The interaction state came through the attempts untouched: the next
  // gesture is an ordinary draw and it lands.
  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("1");
  await page.mouse.move(box.x + box.width * 0.3, box.y + box.height * 0.3);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.5, { steps: 8 });
  await page.mouse.up();
  await expect(page.getByTestId("object-count")).toHaveText("1");
});

test("the read-only mode is no more draggable than the editor", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, { batch: "completed", job: "completed" });
  await expect(page.getByTestId("readonly-banner")).toBeVisible();
  await armDragCounter(page);

  const canvas = page.getByTestId("annotator-canvas");
  const box = (await canvas.boundingBox())!;
  await page.mouse.move(box.x + box.width * 0.2, box.y + box.height * 0.5);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.8, box.y + box.height * 0.5, { steps: 12 });
  await page.mouse.up();
  expect(await nativeDrags(page)).toBe(0);
});

/**
 * The half no unit test can reach: **the clipboard survives moving to the next
 * frame.**
 *
 * A store is per asset — `Workspace` is remounted with `key={asset.id}` so an
 * undo history cannot walk into the previous picture — so this is a claim about
 * where the clipboard is *held*: `JobScreen`, which outlives the remount. Copy on
 * frame 1, walk forward, paste on frame 2.
 */
test("a copied annotation can be pasted onto the next frame", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  const canvas = page.getByTestId("annotator-canvas");
  const box = (await canvas.boundingBox())!;
  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("1");
  await page.mouse.move(box.x + box.width * 0.3, box.y + box.height * 0.3);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.6, box.y + box.height * 0.6, { steps: 8 });
  await page.mouse.up();
  await expect(page.getByTestId("object-count")).toHaveText("1");

  await page.keyboard.press("ControlOrMeta+c");

  // Navigating commits first, so frame 1 is saved on the way out — which is also
  // why the stub answers annotations per asset.
  await page.getByTestId("next-asset").click();
  await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");
  await expect(page.getByTestId("object-count")).toHaveText("0");

  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("ControlOrMeta+v");
  await expect(page.getByTestId("object-count")).toHaveText("1");
  await expect(page.getByTestId("save-state")).toContainText("Edited");

  // And it is written against **this** frame, not the one it was copied from.
  await saveNow(page);
  await expect(page.getByTestId("save-state")).toContainText("All saved");
  const posted = sent.filter((r) => r.method() === "POST" && r.url().endsWith("/annotations"));
  const body = JSON.parse(posted.at(-1)?.postData() ?? "[]") as Record<string, unknown>[];
  expect(body).toHaveLength(1);
  expect(body[0].asset_id).toBe("asset-2");
  expect(body[0].label_class).toBe("vehicle");
});

/**
 * Read-only splits the pair, which is the whole reason they are two action kinds.
 *
 * Copy is a read and stays live — carrying a box out of a closed batch is how
 * somebody starts a correction. Paste is a write and is refused by the engine
 * itself, before any request is made, with the banner already on screen saying
 * why. No control is offered for it, so there is nothing to disable-with-reason:
 * the standing explanation is the reason.
 */
test("a viewer may copy but not paste, and the page already says why", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, progressStore({ "asset-1": "annotated", "asset-2": "annotated" }), {
    batch: "completed",
    job: "completed",
  });

  await expect(page.getByTestId("readonly-banner")).toBeVisible();
  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.press("ControlOrMeta+c");
  await page.keyboard.press("ControlOrMeta+v");

  await expect(page.getByTestId("object-count")).toHaveText("0");
  await expectNothingToSave(page);
  expect(sent.filter((r) => r.method() === "POST" && r.url().includes("/annotations"))).toEqual([]);
  // The explanation was there before the keystroke and is still the only one.
  await expect(page.getByTestId("readonly-banner")).toContainText(/viewing only/i);
});

test("a viewer can still navigate between frames, because a read-only mode you cannot move in is a screenshot", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, { batch: "completed", job: "completed" });

  await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 2");
  await page.getByTestId("next-asset").click();
  // Never blocked: nothing can be dirty, so `go()`'s commit-first is a no-op
  // rather than a save that rejects and swallows the navigation with it.
  await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");
  await page.getByTestId("prev-asset").click();
  await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 2");
});

/**
 * The version-select and Merge slots are **absent**. Drawing them disabled to hold
 * the design's shape leaves nothing to explain them with, and principle 9 forbids a
 * bare disabled control. They come back when the model behind them does.
 */
test("the versioning controls are absent, not disabled", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);
  await expect(page.getByTestId("version-select")).toHaveCount(0);
  await expect(page.getByTestId("merge")).toHaveCount(0);
  // The bar did not lose anything real with them: the controls either side are
  // still there, so this is a removal rather than a header that failed to render.
  await expect(page.getByTestId("open-gallery")).toBeVisible();
  // There is no Save button, so the witness that the page rendered is the frame's
  // progress, said in the information card the ⓘ opens.
  await expect(page.getByTestId("save")).toHaveCount(0);
  await openInfo(page);
  await expect(page.getByTestId("asset-progress")).toBeVisible();
  await closeInfo(page);
});

/**
 * The annotation page owns the viewport.
 *
 * Every other route in the product is a list or a form, and the shell's padded,
 * `max-w-7xl` container is right for those. The annotator is the one screen
 * somebody sits in front of for an hour, and boxing it costs more than looks:
 * `fitToViewport` derives the zoom from `getBoundingClientRect` on the pane, so a
 * pane the shell has shrunk means every asset opens smaller than it needs to and
 * the tolerance constants — all in *screen* pixels, divided by zoom — are applied
 * at a zoom nobody chose.
 */

/** Viewport width minus the rail, which is what a page beside the rail is entitled to. */
async function paneWidth(page: Page): Promise<number> {
  const rail = await page.getByTestId("app-rail").boundingBox();
  const width = page.viewportSize()?.width ?? 0;
  return width - (rail?.width ?? 0);
}

test("the annotation page fills the whole viewport, with no rail, no cap and no padding", async ({
  page,
}) => {
  // Wider than `max-w-7xl` (1280px), so the cap is a real constraint rather than
  // one that happens not to bite. At the suite's default 1440 the content area is
  // 1200 and the cap never engages — which is exactly how this defect survived.
  await page.setViewportSize({ width: 1800, height: 900 });

  const sent: Request[] = [];
  await openJob(page, sent);

  const box = await page.getByTestId("annotation-page").boundingBox();
  expect(box).not.toBeNull();
  // The main rail is not there at all, and the page is the whole width: no
  // gutters, and nothing taken off the left edge.
  await expect(page.getByTestId("app-rail")).toHaveCount(0);
  expect(box!.x).toBe(0);
  expect(box!.width).toBe(1800);
  // No padding above the top bar either.
  expect(box!.y).toBe(0);
  expect(box!.height).toBe(900);
});

test("nothing on the annotation page scrolls the document", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  // `h-screen` inside a `py-6` container made the document 948px tall in a 900px
  // window, so the canvas's own badge was cut off and the whole page scrolled.
  const scrolls = await page.evaluate(() => ({
    vertical: document.documentElement.scrollHeight > window.innerHeight,
    horizontal: document.documentElement.scrollWidth > window.innerWidth,
  }));
  expect(scrolls).toEqual({ vertical: false, horizontal: false });

  // The zoom widget pinned to the foot of the canvas pane is on screen, which is the
  // symptom a user actually reported (the count badge that used to sit there left
  // with the stage's tag).
  const badge = await page.getByTestId("zoom-widget").boundingBox();
  expect(badge).not.toBeNull();
  expect(badge!.y + badge!.height).toBeLessThanOrEqual(900);
});

test("the annotation page has no main rail, and the rail's chord leaves it alone", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  await expect(page.getByTestId("app-rail")).toHaveCount(0);
  await expect(page.getByTestId("rail-projects")).toHaveCount(0);
  await expect(page.getByTestId("rail-models")).toHaveCount(0);

  // ⌘B is the rail's chord, and the rail is not mounted: pressing it must move
  // nothing and break nothing, so the page keeps the box it had.
  const before = (await page.getByTestId("annotation-page").boundingBox())!;
  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("ControlOrMeta+b");
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  await expect(page.getByTestId("app-rail")).toHaveCount(0);
  expect(await page.getByTestId("annotation-page").boundingBox()).toEqual(before);
});

test("every other route keeps the padded, capped container", async ({ page }) => {
  await page.setViewportSize({ width: 1800, height: 900 });

  const sent: Request[] = [];
  await serveApi(page, sent);
  // An address nothing answers: the padded, centred column is what "forms and
  // everything else" render in. (The project and model lists are full-bleed tables, the
  // project's sections lay themselves out across their own pane, and the annotator
  // stands outside the workbench; none of them is this column.)
  await page.goto(`/some/address/nothing/answers`);
  await page.getByTestId("token-input").fill("a-token");
  await page.getByTestId("token-submit").click();

  const main = page.locator("main");
  await expect(main).toBeVisible();
  const box = (await main.boundingBox())!;
  const inner = (await main.locator(".max-w-page").first().boundingBox())!;

  // The pane is still the full width beside the rail…
  expect(box.width).toBeCloseTo(await paneWidth(page), 0);
  // …and the *content* inside it is capped at `max-w-page` (96rem) and inset on both axes,
  // which is right for a list and is what must not move. Measured against the
  // pane's own origin, because the padding lives inside `<main>` rather than
  // above it.
  expect(inner.width).toBeLessThanOrEqual(1536);
  expect(inner.x - box.x).toBeGreaterThan(0);
  expect(inner.y - box.y).toBeGreaterThan(0);
});

/**
 * The annotator stands outside the shell: no rail and no workbench chrome, and
 * leaving it by its back control lands in a shell that has all of it.
 *
 * Crossing the boundary is a client-side navigation, because a reload would
 * remount everything and prove nothing about the route tree. The annotator, which
 * derives its fit zoom from its pane, gets the whole viewport: no rail beside it,
 * no open-project tabs above it and no status bar below it, while every shell pane
 * has all three.
 */
test("the annotator has no rail or workbench chrome, and its back control returns to the shell", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent);
  await expect(page.getByTestId("app-rail")).toHaveCount(0);
  await expect(page.getByTestId("project-tabs-bar")).toHaveCount(0);
  await expect(page.getByTestId("status-bar")).toHaveCount(0);

  // Out of the annotator and into the shell, by its own back control.
  await page.getByTestId("back").click();
  await expect(page.getByTestId("annotation-page")).toHaveCount(0);
  await expect(page.getByTestId("app-rail")).toBeVisible();
  await expect(page.getByTestId("project-tabs-bar")).toBeVisible();
  await expect(page.getByTestId("status-bar")).toBeVisible();

  // …and back the other way: the rail does not follow the user in.
  await page.goBack();
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  await expect(page.getByTestId("app-rail")).toHaveCount(0);
  await expect(page.getByTestId("status-bar")).toHaveCount(0);
});

/**
 * `?` must not be *claimed* rather than served.
 *
 * `onHostAction={(name) => name === TOGGLE_HELP}` returns
 * `true`, which means **the host handled this action**, so pressing `?` — a real
 * binding in `core/input/bindings.ts` — is consumed and then discarded. The user
 * gets nothing, and the engine has been told the request was served, so nothing
 * else can pick it up.
 */
test("? opens the shortcut sheet, and ? closes it again", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("?");
  await expect(page.getByTestId("shortcut-sheet")).toBeVisible();

  await page.keyboard.press("?");
  await expect(page.getByTestId("shortcut-sheet")).toHaveCount(0);
});

test("Escape closes the shortcut sheet", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("?");
  await expect(page.getByTestId("shortcut-sheet")).toBeVisible();

  await page.keyboard.press("Escape");
  await expect(page.getByTestId("shortcut-sheet")).toHaveCount(0);
});

test("the sheet lists the engine's own bindings, and the schema's class hotkeys", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("?");
  const sheet = page.getByTestId("shortcut-sheet");
  await expect(sheet).toBeVisible();

  // Engine rows, addressed by the chord they were registered under — which is
  // what makes this a claim about the registry rather than about this markup.
  for (const chord of ["escape", "enter", "delete", "backspace", "mod+z", "mod+shift+z", "mod+a", "mod+c", "mod+v", "mod+0", "?", "v", "i", "r"]) {
    await expect(sheet.locator(`[data-chord="${chord}"]`)).toHaveCount(1);
  }

  // …and the class hotkeys are the *pinned schema's* own classes, in authored
  // order, with no fourth digit invented.
  const classes = sheet.getByTestId("shortcut-class-rows");
  await expect(classes.locator("[data-chord]")).toHaveCount(3);
  await expect(classes.locator('[data-chord="1"]')).toContainText("vehicle");
  await expect(classes.locator('[data-chord="2"]')).toContainText("lane");
  await expect(classes.locator('[data-chord="3"]')).toContainText("pedestrian");

  // `mod+c` and `mod+v` are claimed, so they are ordinary rows — and what the
  // sheet states in the "left to the browser" slot instead is the fact that is
  // now the surprising one.
  await expect(sheet.locator('[data-chord="mod+c"]')).toContainText("Copy");
  await expect(sheet.locator('[data-chord="mod+v"]')).toContainText("Paste");
  await expect(sheet.getByTestId("shortcut-text-fields")).toContainText(
    /typing in a field they are the browser/i,
  );

  // `h` arrives as an ordinary derived row, which is the whole claim the sheet
  // makes about itself: a binding was added and nobody edited this component.
  await expect(sheet.locator('[data-chord="h"]')).toContainText(/hand/i);

  // The gestures are the half that cannot be derived — a two-finger scroll has
  // no chord to be read off — so they are written, and this is what says they
  // are on the sheet at all (#576).
  await expect(sheet.getByTestId("shortcut-pan-rows")).toContainText(/two-finger scroll/i);
  await expect(sheet.getByTestId("shortcut-pan-rows")).toContainText(/hold space/i);
  await expect(sheet.getByTestId("shortcut-zoom-rows")).toContainText(/pinch/i);
  await expect(sheet.getByTestId("shortcut-touch-rows")).toContainText(/two fingers/i);
});

/**
 * The hand, both doors, and the proof that they are one state.
 *
 * `h` and the strip's button reach the same `handTool` on the page — the suggest
 * tool's arrangement — so pressing one must light the other. A scenario driving
 * only the button would pass with the chord unbound, which is exactly the half a
 * trackpad user reaches for first.
 */
test("the hand turns a plain drag into a pan, from the key and from the button", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  const canvas = page.getByTestId("annotator-canvas");
  const pane = (await page.getByTestId("annotator-pane").boundingBox())!;
  const button = page.getByTestId("tool-hand");
  await expect(button).toHaveAttribute("data-active", "false");

  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("h");
  await expect(button).toHaveAttribute("data-active", "true");

  const before = (await canvas.boundingBox())!;
  const from = { x: pane.x + pane.width * 0.5, y: pane.y + pane.height * 0.5 };
  await page.mouse.move(from.x, from.y);
  await page.mouse.down();
  await page.mouse.move(from.x - 140, from.y - 60, { steps: 8 });
  await page.mouse.up();

  await expect.poll(async () => Math.round((await canvas.boundingBox())!.x)).toBe(
    Math.round(before.x - 140),
  );
  // A pan is not an edit: the drag drew nothing and there is nothing to save.
  await expectNothingToSave(page);

  // The button turns it back off.
  await button.click();
  await expect(button).toHaveAttribute("data-active", "false");

  // And so does reaching for a class, which is the half that makes the strip
  // readable: the hand is a mode, the canvas answers a primary press with a pan
  // before the machine hears it, and a class armed under a raised hand would be
  // a tool that draws nothing while the strip lit it and the hand at once. Every
  // route to a class goes through one funnel on the page, so the digit proves
  // the panel's list and the strip's own buttons too.
  await page.keyboard.press("h");
  await expect(button).toHaveAttribute("data-active", "true");
  await page.keyboard.press("1");
  await expect(button).toHaveAttribute("data-active", "false");
  await expect(page.getByTestId("tool-bbox")).toHaveAttribute("data-active", "true");

  // And the same drag draws again.
  const draw = { x: pane.x + pane.width * 0.4, y: pane.y + pane.height * 0.4 };
  await page.mouse.move(draw.x, draw.y);
  await page.mouse.down();
  await page.mouse.move(draw.x + 90, draw.y + 70, { steps: 6 });
  await page.mouse.up();
  await expect(page.getByTestId("object-count")).toHaveText("1");
});

/**
 * The hand puts the *tools* away, not only the cursor.
 *
 * `hover` has two readers — the affordance and the drawing guides — and the hand
 * used to reach neither, only the cursor. So a raised hand over an armed tool
 * still drew the crosshair across the picture and still lit the grip under the
 * pointer: offers the very next press cannot keep, because it is answered by a
 * pan before the machine hears it. This is that half, in the one place it is
 * visible from outside.
 *
 * The tool is armed with a digit rather than by pressing the strip, and the hand
 * with `h` rather than the button, so neither half of the scenario depends on
 * the palette wiring the scenario above already covers. Arming the suggest tool
 * takes the same path — it activates a class, so `tool` is that class's geometry
 * — and needs a model behind it, which this suite does not have.
 */
test("the hand takes the crosshair off the picture, and gives it back", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  const pane = (await page.getByTestId("annotator-pane").boundingBox())!;
  const crosshair = page.getByTestId("crosshair");

  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("1");
  await page.mouse.move(pane.x + pane.width * 0.5, pane.y + pane.height * 0.5);
  await expect(crosshair).toHaveCount(1);

  await page.keyboard.press("h");
  await expect(crosshair).toHaveCount(0);

  // And back, with no pointer move to wake it: `hover` never stopped tracking,
  // so the guides return where the pointer already is.
  await page.keyboard.press("h");
  await expect(crosshair).toHaveCount(1);
});

/**
 * The surround is its own role — not `background`, not `muted`
 * (`docs/content/ui/annotator.md#the-stage`). Its distance from the page is
 * asserted further down; this one pins what kind of colour it is.
 */

/**
 * A CSS colour, read back as the sRGB bytes it actually paints.
 *
 * Every token here is authored in `oklch()`, and Chromium's computed style
 * reports an oklch()-authored colour as an `oklch(...)`/`oklab(...)` string,
 * not `rgb(...)` — a digit-regex over that string would slice a decimal like
 * `0.94` into `0` and `94` and reason about nonsense. A 1×1 canvas sidesteps
 * the serialisation entirely: it is the browser's own conversion of *any*
 * valid CSS colour into the four 0–255 bytes it actually paints.
 */
async function channelsOf(page: Page, colour: string): Promise<readonly number[]> {
  return page.evaluate((value) => {
    const canvas = document.createElement("canvas");
    canvas.width = 1;
    canvas.height = 1;
    const ctx = canvas.getContext("2d")!;
    ctx.fillStyle = value;
    ctx.fillRect(0, 0, 1, 1);
    return Array.from(ctx.getImageData(0, 0, 1, 1).data.slice(0, 3));
  }, colour);
}

test("the canvas surround is a light neutral", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  const stageColour = await page
    .getByTestId("canvas-stage")
    .evaluate((node) => getComputedStyle(node).backgroundColor);
  const stage = await channelsOf(page, stageColour);

  // Light: every channel well above the midpoint. `#111827` fails all three.
  expect(stage.every((value) => value > 200)).toBe(true);
  // Neutral: no channel dominates, so the picture is judged against grey.
  expect(Math.max(...stage) - Math.min(...stage)).toBeLessThan(24);
});

/**
 * A guard on the *new* value rather than a regression test — the dark surround
 * passed this one, being obviously distinguishable from white.
 *
 * What it rejects is the tempting wrong fix: reaching for an existing surface
 * token. `background` and `card` are `oklch(1 0 0)` (pure white), and `muted`
 * is `oklch(0.97 0 0)` — close enough to white that a white-bordered asset
 * would bleed into its own surround. Measured against a minimum gap of ten
 * (sRGB bytes), which `muted` fails and `stage` (`oklch(0.94 0 0)`) clears.
 */
test("the surround is distinguishable from the page and from a white image edge", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  const [stageColour, bodyColour] = await Promise.all([
    page.getByTestId("canvas-stage").evaluate((node) => getComputedStyle(node).backgroundColor),
    page.evaluate(() => getComputedStyle(document.body).backgroundColor),
  ]);

  // The asset is drawn on white in this stub, and the page behind it is white
  // too. A surround equal to either would hide where the picture ends.
  expect(stageColour).not.toBe(bodyColour);
  const stage = await channelsOf(page, stageColour);
  const body = await channelsOf(page, bodyColour);
  const gap = Math.min(...body.map((value, at) => value - stage[at]));
  expect(gap).toBeGreaterThanOrEqual(10);
});

/**
 * The third acceptance criterion, and also a guard rather than a regression test:
 * a dark surround passed it too. It fails if a later change makes the stage equal
 * to `background`, which is what the stage's info chip is filled with.
 */
test("what is drawn on the surround stays legible against it", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  const stage = await page
    .getByTestId("canvas-stage")
    .evaluate((node) => getComputedStyle(node).backgroundColor);
  const badge = await page
    .getByTestId("frame-info")
    .locator("> div")
    .evaluate((node) => getComputedStyle(node).backgroundColor);

  // The info chip is pinned to the pane's top-left and sits directly on the
  // surround — chrome that does, with the zoom widget.
  expect(badge).not.toBe(stage);
});

/**
 * The tool palette.
 *
 * The absence these cover is not "a control is missing" but "the primary gesture
 * does nothing": the page opens with no active class, `toolFor` answers `select`,
 * and a drag draws nothing. Every scenario below therefore starts from the page as
 * it opens and reaches the canvas **through the palette** — the digit row and the
 * Labels tab are already covered elsewhere and both worked while this was broken.
 */

/** The stage's rect, which is what a drag's coordinates are taken against. */
async function stageBox(page: Page): Promise<{ x: number; y: number; width: number; height: number }> {
  const box = await page.getByTestId("annotator-canvas").boundingBox();
  if (box === null) throw new Error("no canvas");
  return box;
}

test("the palette is on the page as it opens, with select the tool you are in", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  const palette = page.getByTestId("tool-palette");
  await expect(palette).toBeVisible();

  // The schema declares one bbox class and one polygon class, so exactly three
  // tools plus help. A tag or a `polyline` would add neither.
  await expect(page.getByTestId("tool-select")).toHaveAttribute("data-active", "true");
  await expect(page.getByTestId("tool-bbox")).toHaveAttribute("data-active", "false");
  await expect(page.getByTestId("tool-polygon")).toHaveAttribute("data-active", "false");
  await expect(page.getByTestId("tool-help")).toBeVisible();
});

test("pressing the box tool and dragging draws an object, from the page as it opens", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  // Nothing drawn, and — the part that was broken — no class chosen by anything
  // other than the palette below.
  await expect(page.getByTestId("object-count")).toHaveText("0");

  await page.getByTestId("tool-bbox").click();
  // A palette press reaches the machine through `AnnotatorCanvas`'s `tool-changed`
  // effect, which lands a tick after the state change, so the drag waits on the
  // button's own report rather than on a timer.
  await expect(page.getByTestId("tool-bbox")).toHaveAttribute("data-active", "true");

  const box = await stageBox(page);
  await page.mouse.move(box.x + box.width * 0.3, box.y + box.height * 0.3);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.6, box.y + box.height * 0.6, { steps: 8 });
  await page.mouse.up();

  await expect(page.getByTestId("object-count")).toHaveText("1");
  // And it is in the Objects panel, carrying the class the box tool activated.
  await expect(page.getByTestId("annotator-panel")).toContainText("vehicle");
});

test("pressing the polygon tool and clicking draws a polygon", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  await page.getByTestId("tool-polygon").click();
  await expect(page.getByTestId("tool-polygon")).toHaveAttribute("data-active", "true");

  const box = await stageBox(page);
  const at = (fx: number, fy: number): [number, number] => [
    box.x + box.width * fx,
    box.y + box.height * fy,
  ];
  for (const [x, y] of [at(0.35, 0.3), at(0.25, 0.55), at(0.5, 0.55)]) {
    await page.mouse.click(x, y);
  }
  // Enter closes the ring — the close a keyboard can always reach, and the one
  // `drawTriangle` uses in the showcase suite.
  await page.keyboard.press("Enter");

  await expect(page.getByTestId("object-count")).toHaveText("1");
  await expect(page.getByTestId("annotator-panel")).toContainText("lane");
});

test("the palette reports the tool whatever moved the class", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  // The tool is resolved and never stored, so the digit row and the panel's class
  // list must light the same button the palette's own press does. A palette
  // holding its own idea of the tool is the pair v1 spent two mechanisms keeping
  // in step.
  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("2");
  await expect(page.getByTestId("tool-polygon")).toHaveAttribute("data-active", "true");
  await expect(page.getByTestId("tool-select")).toHaveAttribute("data-active", "false");

  await page.getByTestId("class-row-vehicle-name").click();
  await expect(page.getByTestId("tool-bbox")).toHaveAttribute("data-active", "true");
  // **Present, not lit.** The rail is the project's whole set whatever class is held
  // (pressing a shape the held class cannot produce arms the class that can), so the
  // polygon does not vanish when a boxes-only class is chosen.
  await expect(page.getByTestId("tool-polygon")).toHaveAttribute("data-active", "false");
});

test("pressing a tool leaves the keyboard alive", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  // The claim: the palette refuses the focus a `mousedown` would otherwise take.
  // If it did not, every chord would be dead until the user clicked back on the
  // picture — and the failure is silent, which is what makes this class of bug
  // expensive.
  await page.getByTestId("annotator-root").focus();
  await page.getByTestId("tool-bbox").click();

  await page.keyboard.press("2");
  await expect(page.getByTestId("tool-polygon")).toHaveAttribute("data-active", "true");
});

test("the palette's help entry opens the shortcut sheet", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  await expect(page.getByTestId("shortcut-sheet")).toHaveCount(0);
  await page.getByTestId("tool-help").click();
  await expect(page.getByTestId("shortcut-sheet")).toBeVisible();
});

/**
 * The four refusals with nowhere to go — audit findings F3 and F4.
 *
 * `setProgress.isError` and `finishJob.isError` were read **nowhere in
 * `AnnotationPage`**. Pressing Skip, Un-skip, Accept or Finish job against a
 * refusal did nothing at all and said nothing about it: the button came back
 * enabled, the badge did not move, and the page read as having ignored the
 * click. Three of the four are one-press actions with no other feedback surface,
 * which is what made these the quietest failures in the product.
 */
test("a refused Skip says why, instead of looking like an ignored click", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, {
    batch: "in_annotation",
    job: "in_progress",
    refuseProgress: "ASSET_NOT_WRITABLE",
  });

  await openReview(page);
  await reviewTile(page, "asset-1").getByTestId("review-skip").click();

  // The review has its own alert, since the dialog sits over the bar's notices.
  const said = page.getByTestId("review-refusal");
  await expect(said).toBeVisible();
  // Prose, never the kernel's identifier (F16).
  await expect(said).toContainText(/labeling is settled/i);
  await expect(said).not.toContainText("ASSET_NOT_WRITABLE");
  // And the page did not pretend the move landed.
  await closeReview(page);
  await expectProgress(page, "unannotated");
});

test("a refused Un-skip says why too, since it is the same silence backwards", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, progressStore({ "asset-1": "skipped", "asset-2": "annotated" }), {
    batch: "in_annotation",
    job: "in_progress",
    refuseProgress: "BATCH_NOT_IN_ANNOTATION",
  });

  await page.getByTestId("unskip").click();

  await expect(page.getByTestId("action-refusal")).toContainText(/not open for annotation/i);
  await expectProgress(page, "skipped");
});

test("a refused Accept says why", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(
    page,
    sent,
    progressStore({ "asset-1": "review_pending", "asset-2": "annotated" }),
    { batch: "in_annotation", job: "in_progress", refuseProgress: "INVALID_TRANSITION" },
  );

  await openReview(page);
  await reviewMove(page, "asset-1", "accept").click();

  await expect(page.getByTestId("review-refusal")).toContainText(/already moved on/i);
});

/**
 * Principle 9 with principle 4 riding on it: the withheld Finish job
 * carries its reason as a real tooltip that opens on **focus**, not only on
 * hover — which is only possible because the withheld state is `aria-disabled`
 * rather than natively disabled, and only provable in a real browser, where
 * focus and Radix's open-on-focus actually run.
 */
test("a withheld Finish job explains itself on focus, with the count", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, progressStore({ "asset-1": "unannotated", "asset-2": "annotated" }), {
    batch: "in_annotation",
    job: "in_progress",
    jobSettled: false,
  });

  // The review, where Finish job lives. Frame 1 stays unannotated — the one
  // undecided frame the sentence counts — and the bar's `Review job` says so too.
  await page.getByTestId("next-asset").click();
  await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");
  await expect(page.getByTestId("open-review")).toContainText("1");
  await page.getByTestId("open-review").click();

  const finish = page.getByTestId("job-review").getByTestId("finish-job");
  await expect(finish).toHaveAttribute("aria-disabled", "true");

  // Keyboard first: the reason is reachable without a pointer.
  await finish.focus();
  await expect(page.getByTestId("finish-withheld")).toContainText(
    "1 frame still needs a decision — label, confirm or exclude it to finish the job.",
  );

  // The press is refused in the handler, so nothing reaches the wire — the
  // `aria-disabled` spelling must not have quietly made the button live.
  // `force`, because Playwright itself honours `aria-disabled` and would
  // refuse to press at all — which is the assistive-tech contract working, but
  // here the claim is about the handler behind it.
  await finish.click({ force: true });
  expect(sent.filter((r) => r.method() === "POST" && r.url().endsWith("/complete"))).toEqual([]);
});

test("a refused Finish job says why, rather than re-enabling in silence", async ({ page }) => {
  const sent: Request[] = [];
  // Every frame settled, so `complete` is declared and the button is live — the
  // only state this refusal is reachable from.
  await openJob(page, sent, progressStore({ "asset-1": "annotated", "asset-2": "annotated" }), {
    batch: "in_annotation",
    job: "in_progress",
    refuseJobComplete: "JOB_NOT_COMPLETE",
  });

  await openReview(page);
  await page.getByTestId("job-review").getByTestId("finish-job").click();

  // The refusal is on the page, over the dialog it left open: a refused finish does
  // not close the review, which is still where the person is deciding.
  await expect(page.getByTestId("action-refusal")).toContainText(/still need annotating/i);
  // Not "Finished": the job did not move, and a label that said it had would be
  // the page asserting something the server refused.
  await expect(page.getByTestId("job-review").getByTestId("finish-job")).toHaveText(/Finish job/);
});

test("a refusal on the bar is a sentence now, not a kernel identifier", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, {
    batch: "approved",
    job: "pending",
    refuseBatchStart: "BATCH_NOT_IN_ANNOTATION",
  });
  await page.getByTestId("banner-start-batch").click();

  // A raw code rendered as a destructive badge is a kernel identifier in front of
  // a user. This is an *opening* refusal, which takes its own notice at the top
  // of the stage's column. Every refusal renders through `refusalProse`, so all
  // of them carry the prose and keep the code in `title`.
  const state = page.getByTestId("opening-refusal");
  await expect(state).toContainText(/not open for annotation/i);
  await expect(state).not.toContainText("BATCH_NOT_IN_ANNOTATION");
  await expect(state).toHaveAttribute("title", "BATCH_NOT_IN_ANNOTATION");
});

/**
 * The review round-trip — the half of the progress machine that is easiest to
 * leave without a door.
 *
 * `annotated -> review_pending -> accepted | annotated` are three legal kernel
 * edges. Without controls for them `review_pending` can only be reached through
 * the API or MCP, and `accepted` — the
 * one state that says a human checked the work — is unreachable by any sequence
 * of clicks.
 *
 * Driven end to end on one frame, because the round-trip is the claim: a reviewer
 * sending work back has to leave it in a state the annotator can pick up, and
 * "can pick up" means the canvas is live again.
 */
test("a frame goes out for review, comes back, and is accepted the second time", async ({
  page,
}) => {
  // The longest walk in the file — four round trips over the review machine.
  // Every step waits on state, but their sum under a loaded ten-worker run can
  // cross the config's fixed 20s test budget, which reported as a flake a retry
  // absorbed (#550). Playwright's own marker for exactly this: triple the
  // budget, change nothing about what is asserted or waited on.
  test.slow();
  const sent: Request[] = [];
  await openJob(page, sent, progressStore({ "asset-1": "annotated", "asset-2": "annotated" }));

  // The reviewer's moves are the job review's tiles; the dialog stays open under
  // them and nothing navigates, so every step below happens on the first frame.
  const move = (action: "submit_for_review" | "accept" | "return_to_annotator") => reviewMove(page, "asset-1", action);

  // 1. An annotated frame offers the way in, and nothing else in the review half:
  //    nothing to send back until somebody has sent it.
  await openReviewAll(page);
  await expect(move("submit_for_review")).toBeVisible();
  await expect(move("accept")).toHaveCount(0);
  await expect(move("return_to_annotator")).toHaveCount(0);

  await move("submit_for_review").click();
  // Pressing it does not move off the frame: the person decides from the tile.
  await expect(reviewTile(page, "asset-1")).toHaveAttribute("data-progress", "review_pending");
  await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 2");

  // 2. Seen as a reviewer: the two decisions, and no way to draw. Same screen
  //    wearing the state it is looking at — this product has no annotator
  //    identity to assign work to, so "reviewer" is a thing somebody is doing.
  await expect(move("return_to_annotator")).toBeVisible();
  await expect(move("accept")).toBeVisible();
  await expect(move("submit_for_review")).toHaveCount(0);
  await closeReview(page);
  await expectProgress(page, "review_pending");
  // `review_pending` is not in `WRITABLE_PROGRESS`, so the frame is read-only —
  // and the banner names the control that undoes that, which is on the review's tile.
  await expect(page.getByTestId("readonly-banner")).toContainText(/return it to the annotator/i);

  // 3. Sent back. The claim that matters: the annotator can pick it up again.
  await openReviewAll(page);
  await move("return_to_annotator").click();
  await expect(reviewTile(page, "asset-1")).toHaveAttribute("data-progress", "annotated");
  await closeReview(page);
  await expectProgress(page, "annotated");
  await expect(page.getByTestId("readonly-banner")).toHaveCount(0);
  await expect(page.getByTestId("tool-palette")).toBeVisible();

  // 4. Round two, and this time the reviewer says yes.
  await openReviewAll(page);
  await expect(move("submit_for_review")).toBeVisible();
  await move("submit_for_review").click();
  await expect(reviewTile(page, "asset-1")).toHaveAttribute("data-progress", "review_pending");
  await move("accept").click();
  await expect(reviewTile(page, "asset-1")).toHaveAttribute("data-progress", "accepted");

  // 5. `accepted` has no exit at all, which is why correcting accepted work needs
  //    a new batch rather than a progress move — and the banner says so. The tile
  //    offers none of the three: the wire declares nothing here.
  for (const action of ["submit_for_review", "accept", "return_to_annotator"] as const) {
    await expect(move(action), action).toHaveCount(0);
  }
  await closeReview(page);
  await expectProgress(page, "accepted");
  await expect(page.getByTestId("readonly-banner")).toContainText(/correction batch/i);
});

test("an unannotated frame is not offered to a reviewer at all", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, progressStore({ "asset-1": "unannotated", "asset-2": "annotated" }));

  // `annotated` is the only origin of `review_pending`: there is nothing to
  // review until somebody has labelled it, so its tile carries none of the review
  // moves — the wire declares none and names no refusal, so they are absent
  // rather than grey. Nothing is sent.
  await openReview(page);
  await expect(reviewTile(page, "asset-1")).toBeVisible();
  for (const action of ["submit_for_review", "accept", "return_to_annotator"] as const) {
    await expect(reviewMove(page, "asset-1", action), action).toHaveCount(0);
  }
  expect(sent.filter((r) => r.method() === "PUT")).toEqual([]);
});

test("a refused review move says why, like every other one", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, progressStore({ "asset-1": "annotated", "asset-2": "annotated" }), {
    batch: "in_annotation",
    job: "in_progress",
    refuseProgress: "INVALID_TRANSITION",
  });

  await openReviewAll(page);
  await reviewMove(page, "asset-1", "submit_for_review").click();

  await expect(page.getByTestId("review-refusal")).toContainText(/already moved on/i);
  await expect(reviewTile(page, "asset-1")).toHaveAttribute("data-progress", "annotated");
  await closeReview(page);
  await expectProgress(page, "annotated");
});

test("the job's progress counts settled frames, and accepting never takes it backwards", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, progressStore({ "asset-1": "annotated", "asset-2": "annotated" }));

  // **The readout counted `annotated` literally**, so accepting a frame moved it
  // out of that bucket and the number dropped — caught by the real-server cycle
  // run: 3 of 3 became 2 of 3 on an accept. It counts *settled* frames now,
  // `SETTLED_PROGRESS` (annotated, skipped, accepted): the total less
  // `outstandingWork`, the same count Finish job's reason names.
  const progress = page.getByTestId("job-progress");
  await expect(progress).toHaveAttribute("data-settled", "2");
  await expect(progress).toContainText("2/2");

  // Sending a frame out for review is handing it work it is owed, so it leaves
  // the settled count until somebody accepts it…
  await openReviewAll(page);
  await reviewMove(page, "asset-1", "submit_for_review").click();
  await expect(progress).toHaveAttribute("data-settled", "1");

  await reviewMove(page, "asset-1", "accept").click();

  // …and accepting it brings it back: `accepted` is settled, so the readout that
  // used to drop here climbs.
  await expect(reviewTile(page, "asset-1")).toHaveAttribute("data-progress", "accepted");
  await expect(progress).toHaveAttribute("data-settled", "2");
  await expect(progress).toContainText("2/2");
});

/**
 * Principle 10: the annotation workspace is self-sufficient/**
 * Principle 10: the annotation workspace is self-sufficient — no flow may
 * force navigation out of the editor, and **no exit may lose work**.
 *
 * A back arrow that navigates straight out while `prev`/`next` go through the
 * save-first path loses an afternoon's boxes to the one gesture somebody makes
 * when they think they have finished.
 *
 * The grid button is not an exit: it opens an overlay over the workspace, and the
 * save-first claim belongs to the *tile press* below, where the frame actually
 * changes.
 *
 * Asserted in a browser rather than in jsdom on purpose: the claim only exists
 * over a *dirty* document, making one dirty means drawing, and drawing needs a
 * canvas with a real size. jsdom's `getBoundingClientRect` answers all zeros.
 */

/** Draw one box and leave it unsaved — the state the whole principle is about. */
async function drawOneUnsavedBox(page: Page): Promise<void> {
  const canvas = page.getByTestId("annotator-canvas");
  const box = (await canvas.boundingBox())!;
  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("1");
  await page.mouse.move(box.x + box.width * 0.3, box.y + box.height * 0.3);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.6, box.y + box.height * 0.6, { steps: 8 });
  await page.mouse.up();
  await expect(page.getByTestId("save-state")).toContainText("Edited");
}

test("back saves the work before it leaves", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);
  await expectNothingToSave(page);
  await drawOneUnsavedBox(page);

  await page.getByTestId("back").click();

  // The POST is the whole assertion: the work reached the server on the way out.
  // Without the guard this leaves nothing behind at all.
  await expect
    .poll(() =>
      sent.filter((r) => r.method() === "POST" && r.url().endsWith("/annotations")).length,
    )
    .toBe(1);
});

test("choosing a frame from the gallery saves first, then switches (#390)", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);
  await expectNothingToSave(page);
  await drawOneUnsavedBox(page);

  // Opening is free: nothing is being left, so nothing is saved yet.
  await page.getByTestId("open-gallery").click();
  await expect(page.getByTestId("frame-gallery")).toBeVisible();
  expect(sent.filter((r) => r.method() === "POST" && r.url().endsWith("/annotations"))).toEqual(
    [],
  );

  // The second frame, by its position — the same save-first `attempt(...)` the
  // navigator's `›` runs, which is the point of routing the tile through it.
  await page.getByRole("button", { name: /^Frame 2,/ }).click();

  await expect
    .poll(() =>
      sent.filter((r) => r.method() === "POST" && r.url().endsWith("/annotations")).length,
    )
    .toBe(1);
  await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");
  await expect(page.getByTestId("frame-gallery")).toHaveCount(0);
});

/**
 * A right-click on a shape, and the class picker's tag button.
 *
 * The panel's own half of this is `panel.spec.ts`, against the showcase. What is
 * here is the part jsdom structurally cannot make a claim about: a right-click has
 * to travel through the pane's rect, the viewport transform and the hit test before
 * anybody knows which shape it landed on, and `getBoundingClientRect` answers all
 * zeros in jsdom — so the transform, which is the risky part, is exactly what a
 * unit test would prove nothing about. Everything the *menus* decide is asserted in
 * `canvasShapeMenu.test.tsx` and `canvasReassign.test.tsx` against a real store.
 */

/** One box, drawn and left selected — what a drag leaves behind. */
async function drawSelectedBox(
  page: Page,
): Promise<{ x: number; y: number; width: number; height: number }> {
  const box = (await page.getByTestId("annotator-canvas").boundingBox())!;
  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("1");
  await page.mouse.move(box.x + box.width * 0.3, box.y + box.height * 0.3);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.6, box.y + box.height * 0.6, { steps: 8 });
  await page.mouse.up();
  await expect(page.getByTestId("object-count")).toHaveText("1");
  return box;
}

test("right-clicking a shape opens its menu at the pointer, and a class lands through the command", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent);
  const box = await drawSelectedBox(page);
  const at = { x: box.x + box.width * 0.45, y: box.y + box.height * 0.45 };

  await page.mouse.click(at.x, at.y, { button: "right" });

  // Opened where the pointer was, not at the shape's corner.
  const menu = page.getByTestId("shape-menu");
  const where = (await menu.boundingBox())!;
  expect(Math.abs(where.x - at.x)).toBeLessThan(16);
  expect(Math.abs(where.y - at.y)).toBeLessThan(16);

  // The class picker's rows, judged against this shape's geometry: the other bbox
  // class is offered, and the polygon class is present and refused rather than
  // filtered out — the panel's rule, because it is the panel's rows.
  await page.getByTestId("shape-menu-class").click();
  await expect(page.getByTestId("shape-menu-class-lane")).toHaveAttribute("aria-disabled", "true");
  await expect(page.getByTestId("shape-menu-class-lane")).toContainText("needs polygon");

  await page.getByTestId("shape-menu-class-pedestrian").click();

  await expect(page.getByTestId("object-row-0")).toContainText("pedestrian");
  // Through `replaceAnnotationCommand`, so it is one entry in the history and the
  // frame is dirty exactly as a drawn box makes it.
  await expect(page.getByTestId("save-state")).toContainText("Edited");
  await page.getByTestId("annotator-root").focus();
  await page.keyboard.press("ControlOrMeta+z");
  await expect(page.getByTestId("object-row-0")).toContainText("vehicle");
});

test("a shape's menu deletes it, and the stage keeps the keys afterwards", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);
  const box = await drawSelectedBox(page);

  await page.mouse.click(box.x + box.width * 0.45, box.y + box.height * 0.45, { button: "right" });
  await page.getByTestId("shape-menu-delete").click();

  await expect(page.getByTestId("object-count")).toHaveText("0");
  // Focus went back to the stage, so undo answers without a click first. The menu
  // hands it back as it leaves, so the barrier is the menu's going and the stage
  // holding the focus — pressed any earlier, the chord reaches a menu that is on its
  // way out.
  await expect(page.getByTestId("shape-menu")).toHaveCount(0);
  await expect(page.getByTestId("annotator-root")).toBeFocused();
  await page.keyboard.press("ControlOrMeta+z");
  await expect(page.getByTestId("object-count")).toHaveText("1");
});

test("the object bar rides the shape: centred over it, clear of its tag and its grips", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent);
  await drawSelectedBox(page);
  // The bar pops in (a short scale), and a box read mid-entrance is a scaled one.
  await page.getByTestId("canvas-object-bar").evaluate((node) => Promise.all(node.getAnimations().map((one) => one.finished)));

  const bar = (await page.getByTestId("canvas-object-bar").boundingBox())!;
  const tag = (await page.getByTestId("tag-layer").getByTestId("shape-tag").first().boundingBox())!;
  const shape = (await page.getByTestId("annotation-layer").locator("rect").first().boundingBox())!;

  // Above the shape, and above the tag that hangs on its corner: a bar on the
  // tag would hide the name of the thing it acts on, and one on the top edge
  // would sit on the grips that resize it.
  expect(bar.y + bar.height).toBeLessThanOrEqual(tag.y + 1);
  expect(bar.y + bar.height).toBeLessThan(shape.y);
  // …centred over it, and near it, which is what "riding the shape" means: a
  // bar that merely floated somewhere on the stage would pass the two above.
  expect(Math.abs(bar.x + bar.width / 2 - (shape.x + shape.width / 2))).toBeLessThan(2);
  expect(shape.y - (bar.y + bar.height)).toBeLessThan(40);
  // Icon buttons, 28px, in a 32px bar.
  expect(Math.round(bar.height)).toBe(32);
});

test("a right-click on empty canvas opens nothing, because the hit test is real", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent);
  const box = await drawSelectedBox(page);

  // Well outside the box that was just drawn. Without the hit test this would
  // open the shape's menu anyway — the shape is still selected, so only the
  // *press* is being judged here.
  await page.mouse.click(box.x + box.width * 0.9, box.y + box.height * 0.9, { button: "right" });

  await expect(page.getByTestId("shape-menu")).toHaveCount(0);
  await expect(page.getByTestId("object-row-0")).toContainText("vehicle");
});

test("the no-connection panel now has somewhere to send you (#424 D6)", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  // Arming the tool is what makes the editor ask whether a model is reachable —
  // a job nobody suggests on makes no inference request at all.
  await page.getByTestId("tool-suggest").click();
  await expect(page.getByTestId("suggest-no-connections")).toBeVisible();

  // The half that did not exist until this slice. `ui-core` imports no router,
  // so the bar's action is a callback and `routes.tsx` is the only place that
  // can name a destination for it — which is why this is asserted here and not
  // in a component test.
  await page.getByTestId("suggest-configure").click();
  await expect(page).toHaveURL(/\/models$/);
  await expect(page.getByTestId("models-screen")).toBeVisible();
});

/**
 * The stage surround is not the asset — and this claim needs a browser, because
 * jsdom has no surround.
 *
 * The pane spans the whole stage while the picture is fitted inside it with
 * padding, so there is a margin around the image that is still the input
 * surface. In jsdom every rectangle is zero, so that margin does not exist and a
 * component test asserting anything about it would be asserting about nothing.
 * Here the two rectangles are measured and the press is put between them.
 *
 * Run at a **non-default zoom**, because the rule has to be applied in asset
 * pixels: one written against screen coordinates would pass at the fitted scale
 * and refuse half the picture at any other.
 */
test("a suggest click in the margin around the picture asks nothing, at any zoom", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, undefined, undefined, true);

  await page.getByTestId("tool-suggest").click();
  await expect(page.getByTestId("suggest-idle")).toBeVisible();

  // Off the fitted scale, so nothing below can be true by accident of zoom 1.
  await page.getByTestId("zoom-in").click();
  await expect(page.getByTestId("zoom-readout")).not.toHaveText("100%");

  const asks = (): Request[] =>
    sent.filter((r) => r.method() === "POST" && r.url().endsWith("/inference/suggest"));

  // The `<svg>` is laid out at the asset's own size inside the scaled wrapper,
  // so its box on screen *is* the picture's rectangle.
  const picture = (await page.getByTestId("annotator-canvas").boundingBox())!;
  const pane = (await page.getByTestId("annotator-pane").boundingBox())!;
  // The fit leaves room on at least one axis, and this test is meaningless
  // without it — so it is asserted rather than assumed.
  expect(picture.x).toBeGreaterThan(pane.x + 2);

  // Left of the picture and inside the pane: on the stage, off the asset.
  await page.mouse.click((pane.x + picture.x) / 2, picture.y + picture.height / 2);
  // Nothing to wait for, so the absence is given a chance to be wrong: a press
  // that *did* ask would have its request logged well inside this.
  await expect(page.getByTestId("suggest-idle")).toBeVisible();
  expect(asks()).toHaveLength(0);
  await expect(page.getByTestId("suggestion-shape")).toHaveCount(0);

  // The same gesture on the picture itself, so the absence above is a rule and
  // not a broken fixture.
  await page.mouse.click(picture.x + picture.width / 2, picture.y + picture.height / 2);

  await expect(page.getByTestId("suggestion-shape")).toBeVisible();
  expect(asks()).toHaveLength(1);
});

/**
 * The notice surface, measured — which is the only way any of it can be claimed.
 *
 * Every assertion below is about geometry, and jsdom has none:
 * `getBoundingClientRect` answers all zeros, and `scrollWidth` / `clientWidth`
 * answer zero with it. A component test asserting "the notice does not overflow"
 * would pass with the wrap rule deleted, the width halved and the anchor moved
 * back to the corner the zoom widget lives in.
 *
 * A save refusal is the vehicle because it is the one refusal whose *text* the
 * stub controls: a code with no entry in `REFUSAL_PROSE` falls through to the
 * server's own message, so an arbitrarily long unbroken token can be put on
 * screen the way a real model reference arrives.
 */

/** 120 characters, no break opportunity anywhere in it. */
const LONG_MODEL_REF = `IDEA-Research/grounding-dino-tiny@${"0123456789abcdef".repeat(6).slice(0, 86)}`;

/** A job whose every write refuses, carrying `message` back verbatim. */
async function openRefusingSave(page: Page, sent: Request[], message: string): Promise<void> {
  await openJob(page, sent, undefined, {
    ...openedWorld(),
    refuseSave: { code: "STUB_UNMAPPED_REFUSAL", message },
  });
  await drawOneUnsavedBox(page);
  await saveNow(page);
  await expect(page.getByTestId("save-refusal")).toBeVisible();
}

test("an in-editor notice anchors top-right of the stage, clear of both corners", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openRefusingSave(page, sent, "the kernel's own wording");

  const stage = (await page.getByTestId("canvas-stage").boundingBox())!;
  const card = (await page.getByTestId("save-refusal").boundingBox())!;
  // The stage's hairline, subtracted rather than absorbed into the number: an
  // absolutely positioned child is offset from the padding edge, so a bare
  // `boundingBox` comparison reads 17 and would have to be explained as 16 + 1
  // every time somebody changed the border.
  const border = await page
    .getByTestId("canvas-stage")
    .evaluate((element) => Number.parseFloat(getComputedStyle(element).borderTopWidth));

  // 16px — the `md` step — in from the stage's top and right edges. Measured
  // against the *stage*, which is the surface the notice floats over; the top bar
  // is above it and is not what the inset is relative to.
  expect(Math.round(card.y - stage.y - border)).toBe(16);
  expect(Math.round(stage.x + stage.width - border - (card.x + card.width))).toBe(16);

  // The two occupied corners, and the whole reason this one was chosen. The
  // suggest card used to clear the zoom widget with a hard-coded `bottom-16`,
  // and before that sat *under* it, where the widget's subtree swallowed the
  // presses meant for the card's own buttons.
  const strip = (await page.getByTestId("tool-palette").boundingBox())!;
  expect(card.x).toBeGreaterThan(strip.x + strip.width);
  const zoom = (await page.getByTestId("zoom-widget").boundingBox())!;
  expect(card.y + card.height).toBeLessThan(zoom.y);
});

test("a notice wraps a model reference no fixed width could have fitted", async ({ page }) => {
  const sent: Request[] = [];
  await openRefusingSave(page, sent, `Could not reach ${LONG_MODEL_REF} on this machine.`);

  const notice = page.getByTestId("save-refusal");
  // The whole token is on screen, not an elided prefix.
  await expect(notice).toContainText(LONG_MODEL_REF);

  // Nothing to scroll sideways: the token broke mid-word rather than pushing the
  // card's content past its own edge. Widening alone would not have done this —
  // `wrap-anywhere` is the invariant and the width is comfort.
  const overflow = await notice.evaluate((element) => element.scrollWidth - element.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);

  // And the card itself did not grow out of the stage to make room.
  const stage = (await page.getByTestId("canvas-stage").boundingBox())!;
  const card = (await notice.boundingBox())!;
  expect(card.x).toBeGreaterThanOrEqual(stage.x);
  expect(card.x + card.width).toBeLessThanOrEqual(stage.x + stage.width);
  // The page never scrolls sideways for a message.
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
  ).toBe(true);
});

/**
 * Autosave, in a browser — the half jsdom cannot draw.
 *
 * The component suite (`autosave.test.tsx`) pins the debounce, the queue and the
 * reconciliation by changing the document through the panel; what only a real
 * canvas can show is that a drawn shape saves on its own, and that a shape whose
 * points are still being placed holds the save until it is finished.
 */
test("a drawn box saves on its own once the canvas is still, with nothing pressed", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  await drawOneUnsavedBox(page);
  await expect(page.getByTestId("save-state")).toHaveAttribute("data-state", "edited");

  await expect
    .poll(() => sent.filter((r) => r.method() === "POST" && r.url().endsWith("/annotations")).length)
    .toBe(1);
  await expect(page.getByTestId("save-state")).toContainText("All saved");
  // Still on the frame it was drawn on, and the shape is still there.
  await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 2");
  await expect(page.getByTestId("object-count")).toHaveText("1");
});

test("a polygon whose points are still being placed holds the save until it closes", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);
  const posts = (): number =>
    sent.filter((r) => r.method() === "POST" && r.url().endsWith("/annotations")).length;

  // Something to save — and then, before the wait is up, an open polygon.
  await drawOneUnsavedBox(page);
  const canvas = page.getByTestId("annotator-canvas");
  const box = (await canvas.boundingBox())!;
  await page.keyboard.press("2");
  await page.mouse.click(box.x + box.width * 0.7, box.y + box.height * 0.2);
  await page.mouse.click(box.x + box.width * 0.85, box.y + box.height * 0.2);

  // The autosave's wait runs out while the polygon is open, and it is held — the
  // page says so rather than the test sleeping past it — with nothing sent.
  await expect(page.getByTestId("save-state")).toHaveAttribute("data-autosave", "held");
  expect(posts()).toBe(0);
  await expect(page.getByTestId("save-state")).toHaveAttribute("data-state", "edited");

  await page.mouse.click(box.x + box.width * 0.78, box.y + box.height * 0.4);
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("object-count")).toHaveText("2");

  await expect.poll(posts).toBe(1);
  const body = JSON.parse(
    sent.find((r) => r.method() === "POST" && r.url().endsWith("/annotations"))?.postData() ?? "[]",
  ) as Record<string, unknown>[];
  expect(body).toHaveLength(2);
  await expect(page.getByTestId("save-state")).toContainText("All saved");
});

/**
 * Saving must not move the camera.
 *
 * The viewport is `AnnotatorCanvas`'s own state and only a real browser has one:
 * jsdom's `getBoundingClientRect` answers all zeros, so there is no fit to
 * disturb, no wheel notch to apply and no pan to measure. A component test for
 * this would pass with the bug fully present.
 *
 * Both halves are read at once off the `<svg>`'s box, which is `_frame.ts`'s own
 * idiom: the element is laid out at the asset's native size inside the
 * `translate(pan) scale(zoom)` wrapper, so its on-screen rect folds zoom, pan and
 * the pane's origin into one measurement. The readout is asserted beside it
 * because a zoom that survived while the pan did not would otherwise read as a
 * pass.
 */
test("saving leaves the viewport exactly where it was", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);

  const canvas = page.getByTestId("annotator-canvas");
  const pane = (await page.getByTestId("annotator-pane").boundingBox())!;

  // Off the fitted view in both dimensions: a wheel notch over a point that is
  // not the pane's centre changes the zoom *and* the pan, and the secondary drag
  // after it moves the pan again on its own.
  await zoomWheel(page, { x: pane.x + pane.width * 0.35, y: pane.y + pane.height * 0.35 }, -600);
  await page.mouse.down({ button: "right" });
  await page.mouse.move(pane.x + pane.width * 0.55, pane.y + pane.height * 0.5, { steps: 8 });
  await page.mouse.up({ button: "right" });

  const zoomBefore = await page.getByTestId("zoom-readout").textContent();
  expect(zoomBefore).not.toBe("100%");
  const frameBefore = (await canvas.boundingBox())!;

  // Something to actually store — a save with an empty plan sends no request and
  // rebuilds nothing, so a clean frame could not reproduce this at all.
  await drawOneUnsavedBox(page);
  await saveNow(page);
  await expect(page.getByTestId("save-state")).toContainText("All saved");
  // A save no longer rebuilds the document at all; wait for the settled state
  // anyway, so the assertion below runs after everything the save set off.
  await expect(page.getByTestId("object-count")).toHaveText("1");

  expect(await page.getByTestId("zoom-readout").textContent()).toBe(zoomBefore);
  const frameAfter = (await canvas.boundingBox())!;
  expect({
    x: Math.round(frameAfter.x),
    y: Math.round(frameAfter.y),
    width: Math.round(frameAfter.width),
    height: Math.round(frameAfter.height),
  }).toEqual({
    x: Math.round(frameBefore.x),
    y: Math.round(frameBefore.y),
    width: Math.round(frameBefore.width),
    height: Math.round(frameBefore.height),
  });
});

/**
 * Where a wait is reported, and where it must not be.
 *
 * jsdom cannot answer either half: a cursor is a computed style on a laid-out
 * element, and "nothing is drawn near the click" is a claim about coordinates
 * that every rectangle being zero makes meaningless.
 *
 * The request is **held open** rather than delayed by a sleep. `e2e_discipline`
 * bans fixed waits and is right to: a sleep is a coin toss against any real
 * timing, while a route that has genuinely not answered keeps the wait true for
 * as long as the assertions need it.
 */
test("a suggest request that is out says so on the panel and nowhere else", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, undefined, undefined, true);

  // Registered after `serveApi`'s, so it wins: Playwright consults the most
  // recently added matching handler first.
  let answer = (): void => {};
  const held = new Promise<void>((resolve) => {
    answer = resolve;
  });
  await page.route("**/inference/suggest", async (route) => {
    await held;
    await route.fulfill({
      json: {
        model_ref: "facebook/sam2-hiera-base-plus@main",
        confidence: 0.91,
        regions: [
          {
            geometry: { type: "bbox", x: 100, y: 100, width: 80, height: 60 },
            contour: [],
          },
        ],
        applied: { tolerance: 1 },
        parameters: [],
      } satisfies Wire["SuggestionOut"],
    });
  });

  await page.getByTestId("tool-suggest").click();
  await expect(page.getByTestId("suggest-idle")).toBeVisible();

  const picture = (await page.getByTestId("annotator-canvas").boundingBox())!;
  await page.mouse.click(picture.x + picture.width / 2, picture.y + picture.height / 2);

  // The bar is the report, and it is up on the frame the request left — with no
  // cold-start note behind its ⓘ on a wait this short.
  await expect(page.getByTestId("suggest-asking")).toBeVisible();
  await expect(page.getByTestId("suggest-tip")).toHaveCount(0);

  // The mutation test for the removal: restore the ring or the busy cursor and
  // one of these turns red (#557).
  await expect(page.getByTestId("suggest-halo")).toHaveCount(0);
  await expect(page.getByTestId("annotator-pane")).not.toHaveCSS("cursor", "progress");

  // The clicks themselves are still drawn — those are what makes a refine
  // legible, and they are not an indicator.
  await expect(page.getByTestId("prompt-points")).toBeVisible();

  answer();

  await expect(page.getByTestId("suggestion-shape")).toBeVisible();
  await expect(page.getByTestId("annotator-pane")).not.toHaveCSS("cursor", "progress");
});

test("escape takes the wait back while the request is still out", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, undefined, undefined, true);

  let answer = (): void => {};
  const held = new Promise<void>((resolve) => {
    answer = resolve;
  });
  await page.route("**/inference/suggest", async (route) => {
    await held;
    // Never parsed — Escape aborts the request before this resolves, and the
    // fulfil exists only to release the held route at teardown. A real
    // `SuggestionOut` all the same: a stub that answers a document the endpoint
    // never sends is one the next change to this test would believe.
    await route.fulfill({
      status: 200,
      json: {
        model_ref: "m@1",
        confidence: 0.5,
        regions: [],
        applied: { tolerance: 1 },
        parameters: [],
      } satisfies Wire["SuggestionOut"],
    });
  });

  await page.getByTestId("tool-suggest").click();
  await expect(page.getByTestId("suggest-idle")).toBeVisible();

  const picture = (await page.getByTestId("annotator-canvas").boundingBox())!;
  await page.mouse.click(picture.x + picture.width / 2, picture.y + picture.height / 2);
  await expect(page.getByTestId("suggest-asking")).toBeVisible();

  await page.keyboard.press("Escape");

  // Down with the points — the request is still out, so nothing but the explicit
  // cancel could have done this.
  await expect(page.getByTestId("suggest-asking")).toHaveCount(0);
  await expect(page.getByTestId("prompt-points")).toHaveCount(0);

  answer();
});

/**
 * The adjustments, in a real browser.
 *
 * jsdom can say the section renders. What it cannot say is that a bracket
 * reaches it from the keyboard, that the shape changes without a request
 * leaving, that pressing a control leaves the keyboard working, or that a press
 * in the bar never reaches the picture — all of which are about a live document
 * with focus and hit-testing in it.
 */
test("a box class is offered no adjustments at all", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, undefined, undefined, true);

  await page.getByTestId("tool-suggest").click();
  // Armed on the page before the press is aimed: the click lands on a tool that has taken.
  await expect(page.getByTestId("suggest-idle")).toBeVisible();
  const picture = (await page.getByTestId("annotator-canvas").boundingBox())!;
  await page.mouse.click(picture.x + picture.width / 2, picture.y + picture.height / 2);
  await expect(page.getByTestId("suggestion-shape")).toBeVisible();

  // The stub declares `[]`, which is what the kernel declares for a box — and the
  // editor renders exactly that. No condition in the app mentions a box at all.
  await expect(page.getByTestId("suggest-adjustments")).toHaveCount(0);
  await expect(page.getByTestId("suggest-detail-chip")).toHaveCount(0);
});

/** A traced ring big enough that the tolerances genuinely differ. */
const RING = Array.from({ length: 64 }, (_, index) => {
  const angle = (index / 64) * 2 * Math.PI;
  return [Math.round(160 + 90 * Math.cos(angle)), Math.round(160 + 90 * Math.sin(angle))];
}) satisfies [number, number][];

/** A polygon answer over that ring, with the tolerance declared as the one setting. */
async function servePolygonSuggestion(page: Page): Promise<void> {
  await page.route("**/inference/suggest", async (route) =>
    route.fulfill({
      json: {
        model_ref: "facebook/sam2-hiera-base-plus@main",
        confidence: 0.9,
        regions: [{ geometry: { type: "polygon", points: RING }, contour: RING }],
        applied: { tolerance: 1 },
        parameters: ["tolerance"],
      } satisfies Wire["SuggestionOut"],
    }),
  );
}

/** The vertex count the canvas is actually drawing, read off the polygon itself. */
async function drawnVertices(page: Page): Promise<number> {
  const points = (await page.getByTestId("suggestion-shape").getAttribute("points")) ?? "";
  return points.trim().split(/\s+/).filter(Boolean).length;
}

const asks = (sent: readonly Request[]): number =>
  sent.filter((one) => one.url().includes("/inference/suggest")).length;

test("a polygon class steps its tolerance from the keyboard, with no request", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, undefined, undefined, true);
  await servePolygonSuggestion(page);

  await page.getByTestId("tool-suggest").click();
  // Armed on the page before the press is aimed: the click lands on a tool that has taken.
  await expect(page.getByTestId("suggest-idle")).toBeVisible();
  const picture = (await page.getByTestId("annotator-canvas").boundingBox())!;
  await page.mouse.click(picture.x + picture.width / 2, picture.y + picture.height / 2);
  await expect(page.getByTestId("suggestion-shape")).toBeVisible();

  // The bracket first, with nothing opened — which is the whole point of it.
  // The shape on the canvas is what has to move, so that is what is measured.
  const before = asks(sent);

  await page.keyboard.press("[");
  const coarse = await drawnVertices(page);
  expect(asks(sent)).toBe(before);

  await page.keyboard.press("]");
  await page.keyboard.press("]");
  const fine = await drawnVertices(page);
  expect(fine).toBeGreaterThan(coarse);
  expect(asks(sent)).toBe(before);

  // Down to the floor, and then one more: it stops rather than wrapping.
  await page.keyboard.press("]");
  const finest = await drawnVertices(page);
  await page.keyboard.press("]");
  expect(await drawnVertices(page)).toBe(finest);

  // Back up to 2 px: 0.25 → 0.5 → 1 → 2.
  await page.keyboard.press("[");
  await page.keyboard.press("[");
  await page.keyboard.press("[");

  // The Detail chip on the bar followed every press, with nothing opened.
  await expect(page.getByTestId("suggest-detail-count")).toHaveText(`${coarse} pts`);
  await expect(page.getByTestId("suggest-detail-chip")).toHaveAttribute("aria-label", `Detail: ${coarse} points, 2.0 px`);

  await page.keyboard.press("]");
  await expect(page.getByTestId("suggest-detail-chip")).toHaveAttribute("aria-label", /, 1\.0 px$/);

  // Escape is two layers now — there is no section to close first — so one
  // press takes the proposal back.
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("suggestion-shape")).toHaveCount(0);
  await expect(page.getByTestId("suggest-idle")).toBeVisible();
});

test("the preview draws its vertices, and a committed shape does not", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, undefined, undefined, true);
  await servePolygonSuggestion(page);

  await page.getByTestId("tool-suggest").click();
  // Armed on the page before the press is aimed: the click lands on a tool that has taken.
  await expect(page.getByTestId("suggest-idle")).toBeVisible();
  const picture = (await page.getByTestId("annotator-canvas").boundingBox())!;
  await page.mouse.click(picture.x + picture.width / 2, picture.y + picture.height / 2);

  const preview = page.getByTestId("suggestion-preview");
  await expect(preview.getByTestId("suggestion-shape")).toBeVisible();

  // Dashed, and carrying one dot per vertex. Without the dots the tolerance control
  // moves a number and nothing anybody can see.
  // `SUGGESTION_DASH_PX`, in screen pixels: at 100% the attribute is the constant.
  await expect(preview.locator("polygon")).toHaveAttribute("stroke-dasharray", "5 3");
  const drawn = await drawnVertices(page);
  expect(drawn).toBeGreaterThan(3);
  await expect(preview.locator("circle")).toHaveCount(drawn);

  // The set follows the tolerance, with no request — the same fact the counter
  // reports, read off the canvas instead.
  await page.keyboard.press("[");
  await expect(preview.locator("circle")).toHaveCount(await drawnVertices(page));

  // Accept it, and it becomes an ordinary shape: solid, and no vertices until it
  // is selected. That is the contrast the preview state exists to make.
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("suggestion-preview")).toHaveCount(0);
  const committed = page.getByTestId("annotator-canvas").locator("g[data-annotation-id]");
  await expect(committed).toHaveCount(1);
  // The shape itself, not the white halo an accepted (and so selected) shape wears.
  await expect(committed.locator("polygon:not([data-selection-halo])")).not.toHaveAttribute("stroke-dasharray", /.+/);
});

test("the detail slider moves under the pointer, and hands the keyboard back", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, undefined, undefined, true);
  await servePolygonSuggestion(page);

  await page.getByTestId("tool-suggest").click();
  // Armed on the page before the press is aimed: the click lands on a tool that has taken.
  await expect(page.getByTestId("suggest-idle")).toBeVisible();
  const picture = (await page.getByTestId("annotator-canvas").boundingBox())!;
  await page.mouse.click(picture.x + picture.width / 2, picture.y + picture.height / 2);
  await expect(page.getByTestId("suggestion-shape")).toBeVisible();

  // Detail is a chip on the bar; its card holds the slider.
  await page.getByTestId("suggest-detail-chip").click();
  const slider = page.getByTestId("suggest-detail").getByRole("slider");
  // Seven stops on the doubling ladder, coarse (0, 16 px) to fine (6, 0.25 px); 1 px is the fifth.
  await expect(slider).toHaveAttribute("aria-valuenow", "4");
  const before = asks(sent);

  // A real drag: press the thumb, travel, release. Coarse is on the left.
  const track = (await page.getByTestId("suggest-detail").boundingBox())!;
  const thumb = (await slider.boundingBox())!;
  await page.mouse.move(thumb.x + thumb.width / 2, thumb.y + thumb.height / 2);
  await page.mouse.down();
  await page.mouse.move(track.x + 1, track.y + track.height / 2, { steps: 8 });
  await page.mouse.up();

  await expect(slider).toHaveAttribute("aria-valuenow", "0");
  await expect(page.getByTestId("suggest-detail-label")).toContainText("16.0 px");
  const coarse = await drawnVertices(page);
  // Still no round trip: the drag is arithmetic, like the brackets.
  expect(asks(sent)).toBe(before);

  // Dragging the other way, to the finest stop.
  const moved = (await slider.boundingBox())!;
  await page.mouse.move(moved.x + moved.width / 2, moved.y + moved.height / 2);
  await page.mouse.down();
  await page.mouse.move(track.x + track.width - 1, track.y + track.height / 2, { steps: 8 });
  await page.mouse.up();
  await expect(slider).toHaveAttribute("aria-valuenow", "6");
  await expect(page.getByTestId("suggest-detail-label")).toContainText("0.25 px");
  expect(await drawnVertices(page)).toBeGreaterThan(coarse);

  // And the canvas has its keyboard back once the card closes — without this
  // the brackets, Esc and Enter are all dead and nothing says why.
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("suggest-detail-card")).toHaveCount(0);
  await expect(page.getByTestId("annotator-root")).toBeFocused();
  await page.keyboard.press("[");
  await expect(page.getByTestId("suggest-detail-chip")).toHaveAttribute("aria-label", /, 0\.5 px$/);
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("suggestion-shape")).toHaveCount(0);
});

/**
 * Detect all, in a real browser: a text-detection connection answers every
 * instance of the held class, a click on a candidate leaves it out, and Accept
 * writes the chosen ones as one undo step. The detect route is faked here: the
 * stub segmenter cannot detect, and no detector runs in this suite.
 */
test("detect all proposes every instance, and accepting two of five is one undo step", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, undefined, undefined, true);
  const detector = {
    ...READY_SAM,
    id: "77777777-7777-4777-8777-777777777777",
    name: "grounding dino",
    model_id: "IDEA-Research/grounding-dino-tiny",
    capabilities: ["text_detect"],
    produces: ["bbox"],
    offers: offersFor(["text_detect"], ["bbox"]),
  } satisfies Wire["ConnectionOut"];
  await page.route("**/inference/connections", async (route) =>
    route.fulfill({ json: { items: [READY_SAM, detector], total: 2 } satisfies Wire["ConnectionPage"] }),
  );
  const scores = [0.91, 0.82, 0.73, 0.64, 0.55];
  const asked: unknown[] = [];
  await page.route("**/inference/detect", async (route) => {
    asked.push(route.request().postDataJSON());
    await route.fulfill({
      json: {
        model_ref: "IDEA-Research/grounding-dino-tiny@main",
        phrase: "vehicle",
        candidates: scores.map((confidence, at) => ({
          id: `c${at}`,
          label_class: "vehicle",
          label: "vehicle",
          geometry: { type: "bbox", x: 40 + at * 120, y: 80, width: 90, height: 70 },
          confidence,
        })),
        discarded: {
          unmapped_label: 0,
          incompatible_geometry: 0,
          out_of_bounds: 0,
          below_minimum_confidence: 0,
          over_limit: 0,
        },
        limit: 100,
      } satisfies Wire["DetectionOut"],
    });
  });

  await page.getByTestId("tool-suggest").click();
  // Armed on the page before the press is aimed: the click lands on a tool that has taken.
  await expect(page.getByTestId("suggest-idle")).toBeVisible();
  await page.getByTestId("suggest-detect").click();
  await expect(page.getByTestId("suggestion-shape")).toHaveCount(5);
  await expect(page.getByTestId("suggest-status")).toHaveText("5 of 5 chosen");
  expect(asked).toEqual([expect.objectContaining({ label_class: "vehicle", allowed_geometries: ["bbox"] })]);

  for (const at of [1, 3, 4]) {
    const shape = (await page.getByTestId("suggestion-shape").nth(at).boundingBox())!;
    await page.mouse.click(shape.x + shape.width / 2, shape.y + shape.height / 2);
  }
  await expect(page.getByTestId("suggest-status")).toHaveText("2 of 5 chosen");
  await expect(page.getByTestId("suggestion-preview").nth(1)).toHaveAttribute("data-chosen", "false");
  // The set's decision is the queue bar's, which names how many it will write.
  await expect(page.getByTestId("suggest-queue-bar").getByTestId("suggest-accept")).toHaveAttribute(
    "aria-label",
    "Accept 2 chosen",
  );
  await expect(page.getByTestId("suggest-queue-count")).toHaveAttribute("aria-label", "2 of 5 candidates chosen");

  await page.keyboard.press("Enter");
  await expect(page.getByTestId("object-count")).toHaveText("2");
  await expect(page.getByTestId("suggestion-shape")).toHaveCount(0);

  await page.getByTestId("tool-undo").click();
  await expect(page.getByTestId("object-count")).toHaveText("0");
  await page.getByTestId("tool-redo").click();
  await expect(page.getByTestId("object-count")).toHaveText("2");
});

/**
 * Detect and outline, in a real browser: a detector finds the held class, a segmenter outlines
 * each find, a click leaves one out, and Accept stores the rest through the accept route as one
 * undo step. The proposals and accept routes are faked here: no model runs in this suite.
 */
test("detect and outline proposes outlines, and accepting two of three is one undo step", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, undefined, undefined, true);
  const accepted: unknown[] = [];
  const { asked } = await serveDetectAndOutline(page, accepted);

  await page.getByTestId("tool-suggest").click();
  await expect(page.getByTestId("suggest-idle")).toBeVisible();
  await expect(page.getByTestId("suggest-detect-outline")).toHaveCount(0);
  await page.getByTestId("class-row-lane-name").click();
  await page.getByTestId("suggest-detect-outline").click();

  await expect(page.getByTestId("suggestion-shape")).toHaveCount(3);
  await expect(page.getByTestId("suggest-status")).toHaveText("3 of 3 chosen");
  expect(asked).toEqual([
    {
      connection_id: "77777777-7777-4777-8777-777777777777",
      segmenter_connection_id: "99999999-9999-4999-8999-999999999999",
      class_geometries: { lane: ["polygon"] },
    },
  ]);

  const second = (await page.getByTestId("suggestion-shape").nth(1).boundingBox())!;
  await page.mouse.click(second.x + second.width / 2, second.y + second.height / 2);
  await expect(page.getByTestId("suggest-status")).toHaveText("2 of 3 chosen");

  await page.keyboard.press("Enter");
  await expect(page.getByTestId("object-count")).toHaveText("2");
  await expect(page.getByTestId("suggestion-shape")).toHaveCount(0);
  expect(accepted).toEqual([
    expect.objectContaining({
      intent: "reviewed",
      proposals: [
        expect.objectContaining({ id: "a0000000-0000-4000-8000-000000000001", mask_confidence: 0.96 }),
        expect.objectContaining({ id: "a0000000-0000-4000-8000-000000000003" }),
      ],
    }),
  ]);

  await page.getByTestId("tool-undo").click();
  await expect(page.getByTestId("object-count")).toHaveText("0");
  await page.getByTestId("tool-redo").click();
  await expect(page.getByTestId("object-count")).toHaveText("2");
});

test("a press in the suggest bar never reaches the picture", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, undefined, undefined, true);
  await servePolygonSuggestion(page);

  await page.getByTestId("tool-suggest").click();
  // Armed on the page before the press is aimed: the click lands on a tool that has taken.
  await expect(page.getByTestId("suggest-idle")).toBeVisible();
  const picture = (await page.getByTestId("annotator-canvas").boundingBox())!;
  await page.mouse.click(picture.x + picture.width / 2, picture.y + picture.height / 2);
  await expect(page.getByTestId("suggestion-shape")).toBeVisible();

  const seeded = await page.getByTestId("prompt-points").locator("circle").count();
  const before = asks(sent);

  // The bar's controls, in turn. None of them may fire a suggest or move the
  // seed point — a press that fell through would place a prompt point where
  // somebody was aiming at a control (#557).
  await expect(page.getByTestId("suggest-adjustments")).toBeVisible();
  await page.getByTestId("suggest-info").hover();

  await page.getByTestId("suggest-detail-chip").click();
  const slider = page.getByTestId("suggest-detail");
  const box = (await slider.boundingBox())!;
  await page.mouse.click(box.x + 2, box.y + box.height / 2);
  await slider.getByRole("slider").click();
  await page.keyboard.press("Escape");

  expect(asks(sent)).toBe(before);
  await expect(page.getByTestId("prompt-points").locator("circle")).toHaveCount(seeded);

  // And the keyboard still belongs to the canvas after all of it, which is the
  // half a click that merely *took focus* would break.
  await page.keyboard.press("]");
  await expect(page.getByTestId("suggest-adjustments")).toBeVisible();
  expect(asks(sent)).toBe(before);
});

/**
 * ## Reopening a menu that was just dismissed
 *
 * `DESIGN.md`'s *Motion*: a floating surface leaves on the frame it is dismissed,
 * because an animated exit keeps Radix's dismissable layer mounted and the next
 * press on the trigger is then read as both an open and an outside-dismiss, which
 * cancel. These two scenarios are the presses that catch a fade being restored —
 * both failed against `duration-100` on the way out, the first in four runs of
 * five and the second in five.
 *
 * Neither waits for the menu to leave. Waiting is what a suite does to stay honest
 * about a surface that is still leaving; the product's contract is that there is
 * nothing to wait for. They ran against the header's overflow menu until it left;
 * the object row's ⋯ menu is a Radix dropdown that takes the same presses.
 */
test("a menu reopens on a press straight after Escape", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);
  await drawSelectedBox(page);

  // The object row's ⋯ menu, the page's one dropdown now the header has none.
  await page.getByTestId("object-menu-0").click();
  await expect(page.getByRole("menu")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByTestId("object-menu-0").click();
  await expect(page.getByRole("menu")).toBeVisible();
});

test("a menu reopens on a press straight after a second Escape", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent);
  await drawSelectedBox(page);

  await page.getByTestId("object-menu-0").click();
  await expect(page.getByRole("menu")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await page.getByTestId("object-menu-0").click();
  await expect(page.getByRole("menu")).toBeVisible();
});

async function armVehicle(page: Page): Promise<void> {
  await page.getByTestId("class-row-vehicle-name").click();
  await expect(page.getByTestId("tool-bbox")).toHaveAttribute("data-active", "true");
}

async function expectSelectOnly(page: Page): Promise<void> {
  await expect(page.getByTestId("tool-select")).toHaveAttribute("data-active", "true");
  await expect(page.getByTestId("tool-bbox")).toHaveAttribute("data-active", "false");
  await expect(page.getByTestId("class-row-vehicle")).not.toHaveAttribute("data-selected", "true");
}

test("moving to the next frame lands in Select with no class armed", async ({ page }) => {
  await openJob(page, [], undefined, undefined, undefined, undefined, true);
  await armVehicle(page);

  await page.getByTestId("next-asset").click();

  await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");
  await expectSelectOnly(page);
});

test("the keep-drawing-tool preference carries the class and shape and leaves AI off", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("visionset.prefs.annotator.keep-drawing-tool", "true"));
  await openJob(page, [], undefined, undefined, undefined, undefined, true);
  await armVehicle(page);

  await page.getByTestId("next-asset").click();

  await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");
  await expect(page.getByTestId("tool-bbox")).toHaveAttribute("data-active", "true");
  await expect(page.getByTestId("class-row-vehicle")).toHaveAttribute("data-selected", "true");
  await expect(page.getByTestId("tool-suggest")).toHaveAttribute("data-active", "false");
});

test.describe("on a tablet", () => {
  test.use({ viewport: { width: 820, height: 1180 }, hasTouch: true });

  test("the tool strip stays reachable and reads Select after tapping next", async ({ page }) => {
    await openJob(page, [], undefined, undefined, undefined, undefined, true);
    await armVehicle(page);

    await page.getByTestId("next-asset").tap();

    await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");
    await expect(page.getByTestId("tool-select")).toBeInViewport();
    await expectSelectOnly(page);
  });
});

/**
 * The one piece of arithmetic between a browser's coordinates and the asset's own
 * pixel frame — and the gestures built on it.
 *
 * Underscore-prefixed, the convention `@visionset/annotator` uses for a harness
 * module, and outside Playwright's default `*.spec.ts` glob for the same reason.
 *
 * ## Why the scale is read and never assumed
 *
 * `AnnotatorCanvas` fits the asset on mount — `useLayoutEffect(fit)` runs *before
 * the first paint*, so a visible canvas is a fitted canvas — which means the zoom
 * is not 1 and depends on the window. The demo also ships no CSS reset, so `body`
 * keeps its 8px margin, the page is a little taller than the viewport, and the
 * scrollbar that follows moves the fit by about 1.5%. At x = 1280 that is fifteen
 * screen pixels of error: wider than `EDGE_TOLERANCE_PX`, and the difference
 * between hitting an edge and missing the shape.
 *
 * So nothing here is derived from the layout. The `<svg data-testid="annotator-canvas">`
 * is laid out at the asset's native 1280x720 inside the wrapper carrying
 * `translate(pan) scale(zoom)` with `transformOrigin: 0 0`, which makes its
 * `boundingBox()` *exactly* the asset rect on screen. One read folds in the zoom,
 * the pan, the pane rect, the body margin and the scrollbar.
 *
 * ## Why the tolerances need no adjustment at a fit zoom
 *
 * Every constant in `core/geometry/tolerance.ts` is declared in **screen** pixels
 * and divided by the zoom to reach asset pixels. The grab radius is therefore
 * invariant: the close ring is 10 screen px and a vertex 6 screen px whether the
 * fit is 0.80 or 0.20. The risk runs the other way — asset-space features sit
 * *closer together* on screen — so every spec keeps an intended target at least
 * 60 asset pixels from every unintended one, which is 48 screen px at 0.80 and
 * more than three times the widest tolerance.
 */

import { expect, type Locator, type Page } from "@playwright/test";

/**
 * Where the annotator showcase lives.
 *
 * A route of its own — outside the token gate, because its picture is a `data:`
 * URI and it has no server to authenticate against — and naming it once here is
 * what keeps a move to one line instead of nine `beforeEach` blocks.
 */
export const SHOWCASE = "/demo";

/** `SAMPLE_ASSET` in `src/demo/sampleAsset.ts`. The frame every coordinate is in. */
export const ASSET = { width: 1280, height: 720 } as const;

/** Either frame, as `frameOf` takes it. */
export interface AssetSize {
  readonly width: number;
  readonly height: number;
}

/** How far a committed coordinate may sit from where it was aimed, in asset pixels. */
export const COORDINATE_SLACK = 2;

export interface Point {
  readonly x: number;
  readonly y: number;
}

/** The asset's rect on screen, and the conversions that need it. */
export interface Frame {
  /** `box.width / ASSET.width` — the adapter's `view.zoom`, measured rather than assumed. */
  readonly zoom: number;
  /** An asset pixel as an integer page coordinate, for `page.mouse`. */
  at(x: number, y: number): Point;
}

/**
 * Read the frame. Call again after a pan or a zoom; nothing else invalidates one.
 *
 * The visibility check is the page's real load barrier — there is no network to go
 * idle, since the asset is a `data:` URI and there is no backend — and it is also
 * what guarantees the fit already ran. On `?scene=bench` it waits for something
 * more: that page renders no canvas at all until its 4K raster has been encoded,
 * so the same check is the readiness barrier there too.
 *
 * `asset` defaults to the demo's frame. The benchmark page is 3840x2160, and a
 * zoom read against the wrong width is not a wrong number — it is a *plausible*
 * one, which is the kind that survives review.
 */
export async function frameOf(page: Page, asset: AssetSize = ASSET): Promise<Frame> {
  const canvas = page.getByTestId("annotator-canvas");
  await expect(canvas).toBeVisible();
  const box = await canvas.boundingBox();
  if (box === null) throw new Error("annotator-canvas has no bounding box");
  const zoom = box.width / asset.width;
  // The invariant that is true at *every* zoom, and the one a wrong reading would
  // break: the stage scales uniformly. The fitted band is a different claim — it is
  // only true before anybody zooms — so it is asserted by `expectFitted` in the
  // scenarios that are actually about the fit, not smuggled in here where a wheel
  // test would trip over it.
  expect(zoom).toBeGreaterThan(0);
  expect(box.height / asset.height).toBeCloseTo(zoom, 3);
  return {
    zoom,
    at: (x, y) => ({ x: Math.round(box.x + x * zoom), y: Math.round(box.y + y * zoom) }),
  };
}

/**
 * The mount fitted the whole asset into the pane and nobody has zoomed since.
 *
 * A separate assertion rather than a rule inside `frameOf`, because it is only true
 * of a fresh page: it is the check that a layout regression halving the pane shows
 * up as itself, instead of as a handful of scenarios mysteriously missing targets.
 */
export function expectFitted(frame: Frame): void {
  expect(frame.zoom).toBeGreaterThan(0.4);
  expect(frame.zoom).toBeLessThanOrEqual(1);
}

/** Where the asset's top-left corner currently sits on screen. Moves when the view pans. */
export async function canvasOrigin(page: Page): Promise<Point> {
  const box = await page.getByTestId("annotator-canvas").boundingBox();
  if (box === null) throw new Error("annotator-canvas has no bounding box");
  return { x: box.x, y: box.y };
}

/**
 * Focus the canvas without pressing on it.
 *
 * Nothing is focused on load — `handlePointerDown`'s first act is
 * `rootRef.current?.focus()`, the deliberate answer to "`mod+z` would do nothing
 * until the canvas was clicked". A scenario whose subject is a keystroke should not
 * have to place a click somewhere harmless first, so it says so directly.
 */
export async function focusCanvas(page: Page): Promise<void> {
  await page.getByTestId("annotator-root").focus();
  await expect(page.getByTestId("annotator-root")).toBeFocused();
}

/** `"{n} annotation(s), {m} selected"`, the demo's settled-state readout. */
export function counts(page: Page): Locator {
  return page.getByTestId("counts");
}

/** Assert the whole document in one line, which is also the universal barrier. */
export async function expectCounts(page: Page, drawn: number, selected: number): Promise<void> {
  await expect(counts(page)).toHaveText(`${drawn} annotation(s), ${selected} selected`);
}

/** The committed layer's vertex handles. Scoped, because the transient layer draws circles too. */
export function vertices(page: Page): Locator {
  return page.getByTestId("annotation-layer").locator("[data-vertex]");
}

/** What the host would send to `POST /annotations` — the demo's `toAnnotationCreate` projection. */
export async function wire(page: Page): Promise<readonly Record<string, unknown>[]> {
  // `textContent`, never `innerText`: the <pre> is `maxHeight: 220; overflow: auto`,
  // so anything past the fold is not rendered text.
  const text = (await page.getByTestId("wire").textContent()) ?? "[]";
  return JSON.parse(text) as readonly Record<string, unknown>[];
}

/**
 * A drag. The intermediate moves are the point: without at least one, the adapter
 * receives no `pointer-move` and every drag reads as a click.
 */
export async function drag(
  page: Page,
  from: Point,
  to: Point,
  button: "left" | "right" = "left",
): Promise<void> {
  await page.mouse.move(from.x, from.y);
  await page.mouse.down({ button });
  await page.mouse.move(to.x, to.y, { steps: 8 });
  await page.mouse.up({ button });
}

/**
 * A press carrying the multi-select / vertex-delete modifier — `isToggleModifier`,
 * which is ctrl **or** meta.
 *
 * The modifier is held around the click rather than passed to it: `page.mouse.click`
 * has no `modifiers` option (only `locator.click` does), and passing one is accepted
 * and silently ignored, which reads as a working test that exercises nothing. This
 * suite found that the honest way — a scenario asserting the *refusal* passed while
 * its sibling asserting the *removal* failed.
 *
 * `ControlOrMeta` resolves to Meta on macOS and Control elsewhere, which also keeps
 * the gesture off macOS's ctrl-click-is-a-right-click path.
 */
export async function toggleClick(page: Page, at: Point): Promise<void> {
  await page.keyboard.down("ControlOrMeta");
  try {
    await page.mouse.click(at.x, at.y);
  } finally {
    await page.keyboard.up("ControlOrMeta");
  }
}

/**
 * Draw one box with the `vehicle` class, from asset corner to asset corner.
 *
 * The class arrives by digit rather than by clicking the palette, and that is not
 * a shortcut: a palette click reaches the machine through `AnnotatorCanvas`'s
 * `tool-changed` **effect**, which lands one tick later, while `runAction`
 * dispatches synchronously. `palette.spec.ts` covers the click path on purpose.
 */
export async function drawBbox(page: Page, frame: Frame, from: Point, to: Point): Promise<void> {
  await focusCanvas(page);
  await page.keyboard.press("1");
  await drag(page, frame.at(from.x, from.y), frame.at(to.x, to.y));
}

/**
 * Draw a triangle centred on `(cx, cy)` with the `lane` class, and leave select mode
 * active — v1's `drawTriangle`, whose `size` of 60-80 asset pixels this keeps.
 *
 * Closed with Enter, as v1 closed it. The other two closes — a double-click, and a
 * press inside the close ring on the first vertex — have their own scenarios, since
 * v1 had no way to spell them.
 */
export async function drawTriangle(
  page: Page,
  frame: Frame,
  cx: number,
  cy: number,
  size = 70,
): Promise<void> {
  await focusCanvas(page);
  await page.keyboard.press("2");
  for (const [x, y] of triangleOf(cx, cy, size)) {
    await page.mouse.click(frame.at(x, y).x, frame.at(x, y).y);
  }
  await page.keyboard.press("Enter");
  // `finishDrawing` emits `add` then `select`, so a drawn shape arrives selected —
  // which is why no scenario below has to click it to select it first.
  await expectCounts(page, 1, 1);
  // `machine.ts` refuses a double-click insertion unless the tool is `select`.
  await page.keyboard.press("v");
}

/** The three corners, in the order `drawTriangle` places them. */
export function triangleOf(cx: number, cy: number, size = 70): readonly (readonly [number, number])[] {
  return [
    [cx, cy - size],
    [cx - size, cy + size],
    [cx + size, cy + size],
  ];
}

/**
 * Save the work now, the way the product offers it.
 *
 * `⌘S` is the chord. A helper rather than the chord written out at every call
 * site, because the two
 * are one decision: if the shortcut ever moves, the specs move with it in one
 * place instead of twenty.
 *
 * The canvas has to hold the focus first — the annotator reads the keyboard off
 * its own root, so a chord pressed while a toolbar button has the ring reaches
 * nothing. That is the same reason `focusCanvas` exists for every other chord.
 */
export async function saveNow(page: Page): Promise<void> {
  await focusCanvas(page);
  await page.keyboard.press("ControlOrMeta+s");
}

/**
 * Assert there is nothing to save — the replacement for the old
 * `expect(save).toBeDisabled()`.
 *
 * Read off the **save state** rather than off the overflow menu's item: the
 * indicator is what a person actually sees, it is on screen at all times, and
 * asserting through a menu would make every one of these scenarios open and
 * close a popup to learn something the bar is already saying.
 */
export async function expectNothingToSave(page: Page): Promise<void> {
  await expect(page.getByTestId("save-state").filter({ hasText: /unsaved|Saving/ })).toHaveCount(0);
}

/**
 * Assert the frame's progress, which is a dot **and its word** in the first line of
 * the frame's information card (`openInfo` to read it).
 *
 * It is read off `data-progress`, the machine-readable half, so the card may stay
 * shut: the node is mounted either way, and the assertion is about what the frame
 * *is*, not about the card showing it. `DESIGN.md`'s "status is never colour alone"
 * is why the word exists beside it.
 */
export async function expectProgress(page: Page, progress: string): Promise<void> {
  await expect(page.getByTestId("asset-progress")).toHaveAttribute("data-progress", progress);
}

/**
 * Open the frame's information card: the ⓘ on the stage's corner grows, in place,
 * into the card whose first line is "Frame n of m · <state>" and whose body holds
 * the hash, the labels, the picture's facts and the pinned schema.
 *
 * While it is shut those nodes (`asset-progress`, `asset-identity`, `from-model`,
 * `frame-info-schema`) stay mounted but are `inert` and faded, so a scenario that
 * reads what they *say* opens it first. Opening takes no focus, so the canvas keeps
 * the keyboard.
 */
export async function openInfo(page: Page): Promise<void> {
  const trigger = page.getByTestId("frame-info-trigger");
  if ((await trigger.getAttribute("aria-expanded")) !== "true") await trigger.click();
  await expect(trigger).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByTestId("asset-progress")).toBeVisible();
}

/** Close the information card with its own button, and assert it has shut. */
export async function closeInfo(page: Page): Promise<void> {
  const trigger = page.getByTestId("frame-info-trigger");
  if ((await trigger.getAttribute("aria-expanded")) === "true") await trigger.click();
  await expect(trigger).toHaveAttribute("aria-expanded", "false");
}

/**
 * Assert which schema version the batch is pinned to, as the information card's
 * footer says it ("v1 pinned", and "· v2 is active" when the project has moved on).
 * The card is opened to read it and shut again.
 */
export async function expectPinnedSchema(page: Page, version: number, options: { readonly behind?: boolean } = {}): Promise<void> {
  await openInfo(page);
  const footer = page.getByTestId("frame-info-schema");
  await expect(footer).toContainText(`v${version}`);
  await expect(footer).toContainText("pinned");
  await expect(footer).toHaveAttribute("data-behind", options.behind === true ? "true" : "false");
  await closeInfo(page);
}

/**
 * Open the sequence's tracks: the rail's `tool-tracks` button (a scan's bar holds
 * the same button) opens `tracks-popover`, which holds the Tracks region
 * (`track-region`, `track-start`, `track-count`, …). The region left the panel for
 * it, so a scenario that reads or presses anything of a track opens it first.
 *
 * It is a popover over a scrim that takes the outside press: a step that goes on to
 * click anything else on the page closes it first (`closeTracks`), and stepping to
 * another frame leaves it shut, so a walk along a track opens it again (idempotent
 * here).
 */
export async function openTracks(page: Page): Promise<void> {
  const popover = page.getByTestId("tracks-popover");
  if ((await popover.count()) === 0) await page.getByTestId("tool-tracks").click();
  await expect(popover).toBeVisible();
}

/**
 * Escape out of the tracks popover if it is open, and assert it has left. Its
 * scrim covers the page, so a scenario closes it before pressing anything outside it.
 */
export async function closeTracks(page: Page): Promise<void> {
  if ((await page.getByTestId("tracks-popover").count()) > 0) await page.keyboard.press("Escape");
  await expect(page.getByTestId("tracks-popover")).toHaveCount(0);
}

/**
 * A zoom notch over `at`, which is a wheel **with the modifier held**.
 *
 * A bare wheel is read as a device now (#576): Chromium's synthetic wheel looks
 * like a mouse notch, so it would zoom anyway, but the modifier is what makes a
 * scenario say which gesture it means. Every scenario that zooms is routed
 * through here rather than holding the key inline — a spec that forgot it would
 * still pass its "the picture moved" assertions while measuring whatever the
 * device test happened to answer.
 *
 * `Control` and not `Meta`: both work in the product, and Playwright's
 * `mouse.wheel` reads the keyboard's live modifier state, so the down/up pair is
 * what puts `ctrlKey` on the event. The cursor is moved first because a
 * `mouse.wheel` lands wherever the last press left the pointer, which after a
 * button click is over the chrome and not the canvas.
 */
export async function zoomWheel(page: Page, at: Point, delta: number): Promise<void> {
  await page.mouse.move(at.x, at.y);
  await page.keyboard.down("Control");
  await page.mouse.wheel(0, delta);
  await page.keyboard.up("Control");
}

/** The pane's centre, which is where a scenario zooms when it does not care where. */
export async function paneCentre(page: Page): Promise<Point> {
  const box = await page.getByTestId("annotator-pane").boundingBox();
  if (box === null) throw new Error("annotator-pane has no bounding box");
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
}

/**
 * Open the job's review, from the keyboard, and return the dialog.
 *
 * `r` and not the context bar's `Review job`: that button renders on the last
 * frame only, while the key opens the review on any frame, which is what a scenario
 * about excluding a frame (or finishing the job) wants. The canvas holds the focus
 * first, for the reason `focusCanvas` gives.
 */
export async function openReview(page: Page): Promise<Locator> {
  await focusCanvas(page);
  await page.keyboard.press("r");
  const review = page.getByTestId("job-review");
  await expect(review).toBeVisible();
  return review;
}

/**
 * Open the review on its "All" filter, so a settled frame's tile is on screen too.
 * The dialog opens on the frames waiting for a decision, and forgets the filter on
 * close.
 */
export async function openReviewAll(page: Page): Promise<Locator> {
  const review = await openReview(page);
  await page.getByTestId("review-filter-all").click();
  return review;
}

/** A review move on one tile: `review-${action}` for the wire's action name. */
export function reviewMove(
  page: Page,
  assetId: string,
  action: "confirm" | "skip" | "restore" | "submit_for_review" | "accept" | "return_to_annotator",
): Locator {
  return reviewTile(page, assetId).getByTestId(`review-${action}`);
}

/**
 * One frame's tile in the open review. Its moves (`review-confirm`, `review-skip`,
 * `review-restore`, `review-submit_for_review`, `review-accept`,
 * `review-return_to_annotator`) repeat on every tile, so a scenario reaches them
 * through it.
 */
export function reviewTile(page: Page, assetId: string): Locator {
  return page.getByTestId("job-review").getByTestId(`review-${assetId}`);
}

/** Escape out of the review, and assert it has left. */
export async function closeReview(page: Page): Promise<void> {
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("job-review")).toHaveCount(0);
}

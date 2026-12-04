/**
 * The suggest tool's bar, in a real browser: it is the tool's own row over the
 * canvas (`tool-options`), not a card over the picture, and the decisions about
 * a proposal are on the proposal (the review bar), not in that row a second
 * time. What jsdom cannot say is geometry and focus — that the row stays one row
 * at the editor's minimum viewport without widening the page, that its words
 * drop while its controls stay reachable, that the review bar rides the
 * proposal, and that a press on either leaves the keyboard with the canvas.
 */

import { expect, test, type Page, type Request } from "@playwright/test";

import { offersFor } from "./_wire";
import { openJob, READY_SAM } from "./_wireApiStub";

/** The annotator's floor (`viewportFloor.ts`), where the stage column is narrowest. */
const MINIMUM = { width: 768, height: 720 };

async function arm(page: Page): Promise<void> {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, undefined, undefined, true);
  await page.getByTestId("tool-suggest").click();
  // Attached rather than visible: below 48rem the invitation is the ⓘ card's alone.
  await expect(page.getByTestId("suggest-idle")).toBeAttached();
}

async function showProposal(page: Page): Promise<void> {
  await arm(page);
  const canvas = await page.getByTestId("annotator-canvas").boundingBox();
  if (canvas === null) throw new Error("The annotation canvas is not visible");
  await page.mouse.click(canvas.x + canvas.width / 2, canvas.y + canvas.height / 2);
  await expect(page.getByTestId("suggestion-shape")).toBeVisible();
}

/** The bar's height and its column, so a wrap or a page-widening shows as a number. */
async function barFits(page: Page): Promise<void> {
  const bar = page.getByTestId("tool-options");
  const box = (await bar.boundingBox())!;
  // One row: `h-12`, never two lines of controls.
  expect(Math.round(box.height)).toBe(48);
  // Inside its own column, between the rail and the side panel.
  const rail = (await page.getByTestId("tool-palette").boundingBox())!;
  expect(box.x).toBeGreaterThanOrEqual(rail.x + rail.width - 1);
  const panel = (await page.getByRole("complementary", { name: "Frame" }).boundingBox())!;
  expect(box.x + box.width).toBeLessThanOrEqual(panel.x + 1);
  // The page itself never scrolls sideways for the bar.
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  // Whatever does not fit scrolls inside the bar, with no scrollbar drawn.
  await expect(bar).toHaveCSS("overflow-x", "auto");
  await expect(bar).toHaveCSS("scrollbar-width", "none");
}

test("the suggest options live in the tool's bar, and the decisions ride the proposal", async ({ page }) => {
  await showProposal(page);

  const bar = page.getByTestId("tool-options");
  await expect(bar.getByTestId("suggest-bar")).toBeVisible();
  await expect(bar.getByTestId("suggest-shown")).toBeVisible();
  // Once, and on the proposal: not in the tool's row a second time.
  await expect(bar.getByTestId("suggest-accept")).toHaveCount(0);
  const review = page.getByTestId("suggest-review-bar");
  await expect(review.getByTestId("suggest-accept")).toBeVisible();
  await expect(review.getByTestId("suggest-discard")).toBeVisible();
  const shape = (await page.getByTestId("suggestion-shape").boundingBox())!;
  const riding = (await review.boundingBox())!;
  expect(riding.y + riding.height).toBeLessThan(shape.y);
  await expect(page.getByTestId("editor-notices").locator("[data-testid^='suggest-']")).toHaveCount(0);
  await expect(page.getByTestId("suggest-panel")).toHaveCount(0);
});

test("idle, the bar is one row at the minimum viewport and never widens the page", async ({ page }) => {
  await page.setViewportSize(MINIMUM);
  await arm(page);
  await barFits(page);
});

test("with a proposal up, the bar is still one row at the minimum viewport", async ({ page }) => {
  await page.setViewportSize(MINIMUM);
  await showProposal(page);
  await barFits(page);
});

test("words drop at a narrow bar, while every control keeps its name", async ({ page }) => {
  await showProposal(page);
  await page.setViewportSize(MINIMUM);
  // The decisions are icon buttons at every width, named for what they do.
  await expect(page.getByTestId("suggest-accept")).toHaveAccessibleName("Accept");
  await expect(page.getByTestId("suggest-discard")).toHaveAccessibleName("Discard");
  // The tool's word leaves the eye and stays for a screen reader.
  await expect(page.getByTestId("active-tool")).toContainText("Suggest");
  await expect(page.getByTestId("active-tool").getByText("Suggest")).toHaveClass(/@max-\[48rem\]:sr-only/);
});

test("accept works from the proposal's bar at the minimum viewport", async ({ page }) => {
  await page.setViewportSize(MINIMUM);
  await showProposal(page);

  await page.getByTestId("suggest-review-bar").getByTestId("suggest-accept").click();

  await expect(page.getByTestId("suggestion-shape")).toHaveCount(0);
  await expect(page.getByTestId("object-count")).toHaveText("1");
  // Armed still, ready for the next object.
  await expect(page.getByTestId("suggest-idle")).toBeAttached();
});

test("a press on the bar leaves the keyboard with the canvas", async ({ page }) => {
  await showProposal(page);
  await page.getByTestId("annotator-root").focus();

  // Discard with the mouse, then a fresh proposal accepted with the key: if the
  // button had taken focus, `↵` would land on it instead of the canvas.
  await page.getByTestId("suggest-discard").click();
  await expect(page.getByTestId("annotator-root")).toBeFocused();
  const canvas = (await page.getByTestId("annotator-canvas").boundingBox())!;
  await page.mouse.click(canvas.x + canvas.width / 2, canvas.y + canvas.height / 2);
  await expect(page.getByTestId("suggestion-shape")).toBeVisible();
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("object-count")).toHaveText("1");
});

test("at a tablet held upright, Detect all and the class stay in the bar's visible width", async ({ page }) => {
  await page.setViewportSize({ width: 820, height: 1180 });
  const detector = {
    ...READY_SAM,
    id: "77777777-7777-4777-8777-777777777777",
    name: "grounding-dino-tiny",
    model_id: "IDEA-Research/grounding-dino-tiny",
    provider_id: "grounding-dino",
    capabilities: ["text_detect"],
    produces: ["bbox"],
    offers: offersFor(["text_detect"], ["bbox"]),
  };
  await page.route("**/api/inference/connections*", (route) =>
    route.fulfill({ json: { items: [READY_SAM, detector], total: 2 } }),
  );
  await arm(page);
  const bar = (await page.getByTestId("tool-options").boundingBox())!;
  for (const id of ["suggest-detect", "held-class"]) {
    const box = (await page.getByTestId(id).boundingBox())!;
    expect(box.x + box.width, id).toBeLessThanOrEqual(bar.x + bar.width);
  }
  await expect(page.getByTestId("suggest-detect")).toHaveAccessibleName("Detect all");
  // The invitation leaves the eye and stays the live region's words.
  await expect(page.getByTestId("suggest-status")).toHaveText("Click the thing you want");
});

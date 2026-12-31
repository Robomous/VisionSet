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

import { offersFor, type Wire } from "./_wire";
import { JOB, openJob, READY_SAM, serveApi } from "./_wireApiStub";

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
  // Options that do not fit scroll inside the bar, with no scrollbar drawn; undo and redo never leave it.
  const options = page.getByTestId("tool-options-scroll");
  await expect(options).toHaveCSS("overflow-x", "auto");
  await expect(options).toHaveCSS("scrollbar-width", "none");
  for (const id of ["tool-undo", "tool-redo"]) {
    const step = (await page.getByTestId(id).boundingBox())!;
    expect(step.x + step.width, id).toBeLessThanOrEqual(box.x + box.width);
  }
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

test("with a proposal up, the bar is still one row at the minimum viewport, and accept works from the proposal's bar", async ({ page }) => {
  await page.setViewportSize(MINIMUM);
  await showProposal(page);
  await barFits(page);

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
  const inSight = async (): Promise<void> => {
    const bar = (await page.getByTestId("tool-options-scroll").boundingBox())!;
    for (const id of ["suggest-detect", "held-class"]) {
      const box = (await page.getByTestId(id).boundingBox())!;
      // Clear of the edge fade too (2.5rem), which would leave it dimmed.
      expect(box.x + box.width, id).toBeLessThanOrEqual(bar.x + bar.width - 40);
    }
  };
  await arm(page);
  await expect(page.getByTestId("suggest-detect")).toBeDisabled();
  await inSight();

  // After the page's own stubs, which would answer instead of this one.
  await page.route("**/api/inference/connections*", (route) =>
    route.fulfill({ json: { items: [READY_SAM, detector], total: 2 } }),
  );
  await page.reload();
  await page.getByTestId("tool-suggest").click();
  await expect(page.getByTestId("suggest-detect")).toBeEnabled();
  await inSight();
  await expect(page.getByTestId("suggest-detect")).toHaveAccessibleName(/^Detect all/);
  // The invitation leaves the eye and stays the live region's words.
  await expect(page.getByTestId("suggest-status")).toHaveText("Click the thing you want");
});

const TABLET = { width: 820, height: 1180 };
const DESKTOP = { width: 1440, height: 900 };

/** Where the picture sits in the stage: inside it, centred sideways, and clear of the frame dock. */
async function pictureIsCentred(page: Page): Promise<void> {
  const stage = (await page.getByTestId("canvas-stage").boundingBox())!;
  const canvas = (await page.getByTestId("annotator-canvas").boundingBox())!;
  expect(canvas.x).toBeGreaterThanOrEqual(stage.x - 1);
  expect(canvas.x + canvas.width).toBeLessThanOrEqual(stage.x + stage.width + 1);
  expect(Math.abs(canvas.x - stage.x - (stage.x + stage.width - canvas.x - canvas.width))).toBeLessThanOrEqual(2);
  const dock = (await page.getByTestId("frame-dock").boundingBox())!;
  expect(canvas.y + canvas.height).toBeLessThanOrEqual(dock.y + 1);
  expect(canvas.y).toBeGreaterThanOrEqual(stage.y);
}

for (const [name, size] of [
  ["tablet portrait", TABLET],
  ["desktop", DESKTOP],
] as const) {
  test(`the picture is fitted and centred in the stage at ${name} width`, async ({ page }) => {
    await page.setViewportSize(size);
    await openJob(page, [], undefined, undefined, undefined, undefined, true);
    await pictureIsCentred(page);
  });
}

test("with a crowd of boxes, no two tag chips overlap", async ({ page }) => {
  await page.setViewportSize(TABLET);
  const crowd = Array.from({ length: 40 }, (_unused, index): Wire["AnnotationOut"] => ({
    id: `crowd-${index}`,
    asset_id: "asset-1",
    label_class: "vehicle",
    schema_version: 3,
    geometry: { type: "bbox", x: 20 + (index % 8) * 70, y: 40 + Math.floor(index / 8) * 40, width: 50, height: 30 },
    attributes: {},
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
  }));
  await openJob(page, [], undefined, undefined, undefined, crowd);
  await expect(page.getByTestId("object-count")).toHaveText("40");
  const chips = page.getByTestId("tag-layer").getByTestId("shape-tag");
  const boxes = await chips.evaluateAll((nodes) =>
    nodes.map((node) => {
      const rect = node.getBoundingClientRect();
      return { x: rect.x, y: rect.y, w: rect.width, h: rect.height };
    }),
  );
  expect(boxes.length).toBeGreaterThan(0);
  expect(boxes.length).toBeLessThan(40);
  for (const [i, a] of boxes.entries()) {
    for (const b of boxes.slice(i + 1)) {
      const apart = a.x + a.w <= b.x || b.x + b.w <= a.x || a.y + a.h <= b.y || b.y + b.h <= a.y;
      expect(apart).toBe(true);
    }
  }
});

const NOT_SET_UP = {
  ...READY_SAM,
  setup_state: "not_set_up",
  capabilities: [],
  produces: [],
  offers: [],
  allowed_actions: ["download_weights"],
} satisfies Wire["ConnectionOut"];

test("the model picker shows every unavailable reason above its footer, and the card follows the hovered row", async ({ page }) => {
  await page.setViewportSize(TABLET);
  const second = { ...READY_SAM, id: "77777777-7777-4777-8777-777777777777", name: "second sam" };
  const items = [
    READY_SAM,
    second,
    {
      ...READY_SAM,
      id: "55555555-5555-4555-8555-555555555555",
      name: "gdino-tiny",
      capabilities: ["text_detect"],
      produces: ["bbox"] as Wire["ConnectionOut"]["produces"],
      offers: offersFor(["text_detect"], ["bbox"]),
    },
    { ...NOT_SET_UP, id: "88888888-8888-4888-8888-888888888888", name: "sam2-base-plus-notfetched" },
    { ...NOT_SET_UP, id: "99999999-9999-4999-8999-999999999999", name: "slimsam-notfetched" },
  ];
  await serveApi(page, [], undefined, undefined, undefined, undefined, true);
  await page.route("**/inference/connections", (route) =>
    route.fulfill({ json: { items, total: items.length } satisfies Wire["ConnectionPage"] }),
  );
  await page.goto(`/jobs/${JOB}`);
  await page.getByTestId("token-input").fill("a-token");
  await page.getByTestId("token-submit").click();
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  await page.getByTestId("tool-suggest").click();
  await page.getByTestId("suggest-connection-select").click();
  await expect(page.getByTestId("suggest-model-list")).toBeVisible();

  const last = page.getByTestId("suggest-model-reason-99999999-9999-4999-8999-999999999999");
  const footer = (await page.getByTestId("suggest-manage-models").boundingBox())!;
  const reason = (await last.boundingBox())!;
  expect(reason.y + reason.height).toBeLessThanOrEqual(footer.y);

  await page.getByTestId("suggest-model-99999999-9999-4999-8999-999999999999").hover();
  await expect(page.getByTestId("suggest-model-card")).toContainText("slimsam-notfetched");
  await expect(page.getByTestId("suggest-model-card-reason")).toContainText("Not set up yet");
  await page.getByTestId(`suggest-model-${second.id}`).hover();
  await expect(page.getByTestId("suggest-model-card")).toContainText("second sam");
});

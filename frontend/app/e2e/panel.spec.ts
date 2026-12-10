/**
 * The side panel in a browser, and the one claim only a browser can settle:
 * **a hidden object neither renders nor hit-tests.**
 *
 * The panel's markup and its commands are covered by `ui-core`'s component tests,
 * which drive a real `AnnotatorStore` and need no page. What they cannot reach is
 * the half that lives in the canvas — `resolveTarget` reads the document the
 * machine is given, so hiding is only real if a press *over* a hidden shape
 * behaves as if the shape were not there. In jsdom every element is 0×0 and there
 * is no press to place.
 */

import { expect, test } from "@playwright/test";

import { SHOWCASE, drawBbox, expectCounts, focusCanvas, frameOf } from "./_frame";

/**
 * A bbox's grips — **eight**, four corners and four edges, which is
 * `BBOX_HANDLES`. `vertices()` in `_frame.ts` is the polygon's `[data-vertex]`.
 */
function grips(page: import("@playwright/test").Page) {
  return page.getByTestId("annotation-layer").locator("[data-handle]");
}

/**
 * Back to select mode.
 *
 * `drawBbox` leaves the `vehicle` class active, and while a *drawing* tool is
 * active the canvas draws — `tool.ts`'s flat rule, and v1's own guard minus the
 * escape hatch. A scenario about pressing a shape has to say so first.
 */
async function selectMode(page: import("@playwright/test").Page): Promise<void> {
  await focusCanvas(page);
  await page.keyboard.press("v");
}

test.beforeEach(async ({ page }) => {
  await page.goto(SHOWCASE);
});

test("the panel lists what is drawn, and the selection round-trips", async ({ page }) => {
  const frame = await frameOf(page);
  await drawBbox(page, frame, { x: 300, y: 200 }, { x: 520, y: 340 });

  await expect(page.getByTestId("object-count")).toHaveText("1");
  await expect(page.getByTestId("object-row-0")).toContainText("vehicle");
  // The number leads the row now, and nothing trails it.
  await expect(page.getByTestId("object-row-0")).toHaveText(/^1\s*vehicle/);
  await expect(page.getByTestId("object-row-0")).not.toContainText("#1");
  // Drawn shapes arrive selected, so the row is already highlighted.
  await expect(page.getByTestId("object-row-0")).toHaveAttribute("data-selected", "true");

  // Canvas → row: a press on empty canvas clears the selection, and the row follows.
  await selectMode(page);
  await page.mouse.click(frame.at(900, 620).x, frame.at(900, 620).y);
  await expect(page.getByTestId("object-row-0")).toHaveAttribute("data-selected", "false");

  // Row → canvas: selecting from the panel puts the grips back on the shape.
  await page.getByTestId("object-select-0").click();
  await expect(page.getByTestId("object-row-0")).toHaveAttribute("data-selected", "true");
  await expect(grips(page)).toHaveCount(8);
});

test("selecting a row far down a long list scrolls the list and nothing around it (#1693)", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  const frame = await frameOf(page);
  for (let index = 0; index < 14; index += 1) {
    const x = 60 + (index % 7) * 130;
    const y = 80 + Math.floor(index / 7) * 200;
    await drawBbox(page, frame, { x, y }, { x: x + 100, y: y + 120 });
  }
  await expect(page.getByTestId("object-count")).toHaveText("14");

  const scrolledOutside = await page.evaluate(() =>
    [document.documentElement, ...document.querySelectorAll("*")]
      .filter((element) => element.scrollTop !== 0 && element.getAttribute("data-testid") !== "objects-scroller")
      .map((element) => `${element.tagName}.${element.getAttribute("class") ?? ""}`)
      .filter((label) => !/overflow-y-auto|overflow-auto|vs-scroll/.test(label)),
  );
  expect(scrolledOutside).toEqual([]);
});

/**
 * The acceptance criterion, and both halves of it.
 *
 * The press is aimed at the middle of the box. While it is visible that press
 * selects it; while it is hidden the same press must land on empty canvas — which
 * is only true because `AnnotatorCanvas` filters the document the machine hit
 * tests against, not merely the layer it draws.
 */
test("a hidden object neither renders nor hit-tests", async ({ page }) => {
  const frame = await frameOf(page);
  await drawBbox(page, frame, { x: 300, y: 200 }, { x: 520, y: 340 });
  const middle = frame.at(410, 270);

  // Visible: pressing the body selects it.
  await selectMode(page);
  await page.mouse.click(frame.at(900, 620).x, frame.at(900, 620).y);
  await expectCounts(page, 1, 0);
  await page.mouse.click(middle.x, middle.y);
  await expectCounts(page, 1, 1);

  await page.getByTestId("object-visibility-0").click();
  await expect(page.getByTestId("object-row-0")).toHaveAttribute("data-hidden", "true");

  // Not drawn: the committed layer has no shape left.
  await expect(page.getByTestId("annotation-layer").locator("g")).toHaveCount(0);

  // Not hit-tested: the same press now clears the selection instead of making one.
  await page.mouse.click(middle.x, middle.y);
  await expectCounts(page, 1, 0);

  // Still an object — hiding is a view decision, and the document did not move.
  await expect(page.getByTestId("object-count")).toHaveText("1");

  // And showing it again restores both halves.
  await page.getByTestId("object-visibility-0").click();
  await page.mouse.click(middle.x, middle.y);
  await expectCounts(page, 1, 1);
});

test("the tags section toggles a whole-asset tag, and the demo's own checkbox agrees", async ({
  page,
}) => {
  await frameOf(page);

  // A tag is a command, not an active class — `classAction`'s split, and this
  // section is the only surface that offers one: it is not a shape, so no
  // tool and no canvas gesture reaches it.
  await page.getByTestId("tag-chip-daytime").click();
  await expect(page.getByTestId("tag-chip-daytime")).toHaveAttribute("data-active", "true");
  // One document, two views of it: the demo's own checkbox reads the same store.
  await expect(page.getByTestId("tag-daytime")).toBeChecked();
  // It is counted where it is assigned…
  await expect(page.getByTestId("tag-count")).toHaveText("1 assigned");
  // …and **not** in the object list, which it used to be: a tag was a chip and a
  // numbered row at once, with a hide button that hides nothing and a
  // reassignment menu onto classes that cannot hold it.
  await expect(page.getByTestId("object-count")).toHaveText("0");
  await expect(page.getByTestId("objects-empty")).toBeVisible();

  await page.getByTestId("tag-chip-daytime").click();
  await expect(page.getByTestId("tag-chip-daytime")).toHaveAttribute("data-active", "false");
  await expect(page.getByTestId("tag-daytime")).not.toBeChecked();
  await expect(page.getByTestId("tag-count")).toHaveText("0 assigned");
});

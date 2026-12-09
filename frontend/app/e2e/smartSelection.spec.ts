/**
 * #1658: with a drawing tool or Suggest armed, a click on an existing annotation
 * selects it and hands over the select tool; a drag still draws; the Draw over
 * toggle restores drawing and asking over annotations.
 *
 * Run at desktop with a mouse and at tablet width with touch, where there is no
 * Shift and the toggle is the only override. Touch input goes through CDP's
 * `Input.dispatchTouchEvent` for the same reason `touch.spec.ts` gives.
 */

import { expect, test, type Locator, type Page, type Request } from "@playwright/test";

import type { Wire } from "./_wire";
import { expectNothingToSave } from "./_frame";
import { openJob } from "./_wireApiStub";

const STORED_BOX: Wire["AnnotationOut"] = {
  id: "stored-box",
  asset_id: "asset-1",
  label_class: "vehicle",
  schema_version: 3,
  geometry: { type: "bbox", x: 200, y: 150, width: 200, height: 150 },
  attributes: {},
  provenance: "human",
  model_ref: null,
  confidence: null,
  job_id: null,
  inference: null,
};

/** The stub's asset is 640 px wide. */
const ASSET_WIDTH = 640;

interface Point {
  readonly x: number;
  readonly y: number;
}

interface Hand {
  press(target: Locator): Promise<void>;
  click(at: Point): Promise<void>;
  drag(from: Point, to: Point): Promise<void>;
}

function mouseHand(page: Page): Hand {
  return {
    press: (target) => target.click(),
    click: (at) => page.mouse.click(at.x, at.y),
    async drag(from, to) {
      await page.mouse.move(from.x, from.y);
      await page.mouse.down();
      await page.mouse.move(to.x, to.y, { steps: 8 });
      await page.mouse.up();
    },
  };
}

async function touchHand(page: Page): Promise<Hand> {
  const client = await page.context().newCDPSession(page);
  const touch = async (type: "touchStart" | "touchMove" | "touchEnd", at: Point): Promise<void> => {
    await client.send("Input.dispatchTouchEvent", { type, touchPoints: [{ id: 1, x: at.x, y: at.y }] });
  };
  return {
    press: (target) => target.tap(),
    async click(at) {
      await touch("touchStart", at);
      await touch("touchEnd", at);
    },
    async drag(from, to) {
      await touch("touchStart", from);
      for (let step = 1; step <= 8; step += 1) {
        await touch("touchMove", {
          x: from.x + ((to.x - from.x) * step) / 8,
          y: from.y + ((to.y - from.y) * step) / 8,
        });
      }
      await touch("touchEnd", to);
    },
  };
}

/** Where an asset pixel sits on screen. */
async function onScreen(page: Page, x: number, y: number): Promise<Point> {
  const picture = (await page.getByTestId("annotator-canvas").boundingBox())!;
  const zoom = picture.width / ASSET_WIDTH;
  return { x: picture.x + x * zoom, y: picture.y + y * zoom };
}

function writes(sent: readonly Request[]): Request[] {
  return sent.filter((r) => r.method() !== "GET" && new URL(r.url()).pathname.includes("/annotations"));
}

function asks(sent: readonly Request[]): Request[] {
  return sent.filter((r) => r.method() === "POST" && r.url().endsWith("/inference/suggest"));
}

const SIZES = [
  { name: "desktop", width: 1440, height: 900, touch: false },
  { name: "tablet", width: 820, height: 1180, touch: true },
] as const;

for (const size of SIZES) {
  test.describe(`at ${size.name} width`, () => {
    test.use({ viewport: { width: size.width, height: size.height }, hasTouch: size.touch });

    const handFor = async (page: Page): Promise<Hand> => (size.touch ? await touchHand(page) : mouseHand(page));

    test("a manual box click on an annotation selects it and creates nothing; a drag from inside draws", async ({
      page,
    }) => {
      const sent: Request[] = [];
      await openJob(page, sent, undefined, undefined, undefined, [STORED_BOX]);
      const hand = await handFor(page);
      await expect(page.getByTestId("object-count")).toHaveText("1");

      await hand.press(page.getByTestId("tool-bbox"));
      await expect(page.getByTestId("tool-bbox")).toHaveAttribute("data-active", "true");

      await hand.click(await onScreen(page, 300, 225));
      await expect(page.getByTestId("tool-select")).toHaveAttribute("data-active", "true");
      await expect(page.getByTestId("tool-bbox")).toHaveAttribute("data-active", "false");
      await expect(page.getByTestId("object-row-0")).toHaveAttribute("data-selected", "true");
      await expect(page.getByTestId("object-count")).toHaveText("1");
      await expectNothingToSave(page);
      expect(writes(sent)).toHaveLength(0);

      await hand.press(page.getByTestId("tool-bbox"));
      await hand.drag(await onScreen(page, 250, 200), await onScreen(page, 450, 350));
      await expect(page.getByTestId("object-count")).toHaveText("2");
      await expect(page.getByTestId("tool-bbox")).toHaveAttribute("data-active", "true");
    });

    test("a Suggest click on an annotation asks nothing; with Draw over it asks", async ({ page }) => {
      const sent: Request[] = [];
      await openJob(page, sent, undefined, undefined, undefined, [STORED_BOX], true);
      const hand = await handFor(page);
      await expect(page.getByTestId("object-count")).toHaveText("1");

      await hand.press(page.getByTestId("tool-suggest"));
      // At tablet width the invitation is visually hidden and stays in the live region.
      await expect(page.getByTestId("suggest-idle")).toBeAttached();

      await hand.click(await onScreen(page, 300, 225));
      await expect(page.getByTestId("tool-select")).toHaveAttribute("data-active", "true");
      await expect(page.getByTestId("object-row-0")).toHaveAttribute("data-selected", "true");
      await expect(page.getByTestId("suggest-idle")).toHaveCount(0);
      await expect(page.getByTestId("suggestion-shape")).toHaveCount(0);
      expect(asks(sent)).toHaveLength(0);

      await hand.press(page.getByTestId("tool-suggest"));
      await expect(page.getByTestId("suggest-idle")).toBeAttached();
      await hand.press(page.getByTestId("tool-draw-over"));
      await expect(page.getByTestId("tool-draw-over")).toHaveAttribute("data-active", "true");

      await hand.click(await onScreen(page, 300, 225));
      await expect(page.getByTestId("suggestion-shape")).toBeVisible();
      expect(asks(sent)).toHaveLength(1);
      await expect(page.getByTestId("object-count")).toHaveText("1");
    });
  });
}

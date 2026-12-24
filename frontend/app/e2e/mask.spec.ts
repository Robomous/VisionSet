/**
 * Native mask authoring in the browser editor, end to end against the stubbed
 * API: paint, erase, undo and redo on the mask history, save, reload, and the
 * same pixels back — then a model's mask reviewed and discarded.
 *
 * Pixels are read two ways: off the overlay canvas the editor draws (what a
 * person sees) and by decoding the counts the page sent (what the kernel
 * stores). Either alone could agree with a broken other half.
 */

import { expect, test, type Page, type Request } from "@playwright/test";
import { decodeMask, encodeMask } from "@visionset/annotator";

import { drag, focusCanvas, frameOf, saveNow } from "./_frame";
import { openJob } from "./_wireApiStub";
import type { Wire } from "./_wire";

const ASSET = { width: 640, height: 480 };
const SIZE = { mask: true } as const;

function rectangleCounts(x0: number, y0: number, x1: number, y1: number): string {
  const mask = new Uint8Array(ASSET.width * ASSET.height);
  for (let y = y0; y < y1; y += 1) for (let x = x0; x < x1; x += 1) mask[y * ASSET.width + x] = 1;
  return encodeMask({ width: ASSET.width, height: ASSET.height, mask }).counts;
}

const MODEL_MASK: Wire["AnnotationOut"] = {
  id: "model-mask-1",
  asset_id: "asset-1",
  label_class: "road",
  schema_version: 3,
  geometry: { type: "mask", size: [ASSET.height, ASSET.width], counts: rectangleCounts(400, 300, 480, 380) },
  attributes: {},
  provenance: "model",
  model_ref: "sam-vit-b",
  confidence: 0.91,
  job_id: null,
  inference: null,
};

/** Whether the overlay is lit at each image pixel. The overlay canvas is in image pixels. */
async function litAt(page: Page, points: readonly (readonly [number, number])[]): Promise<boolean[]> {
  return page.getByTestId("annotator-masks").evaluate(
    (canvas, at) => {
      const context = (canvas as HTMLCanvasElement).getContext("2d");
      if (context === null) throw new Error("no 2D context on the mask overlay");
      return at.map(([x, y]) => context.getImageData(x, y, 1, 1).data[3]! > 0);
    },
    points as [number, number][],
  );
}

/** Every lit overlay pixel, as one signature: how many, and a hash of where. */
async function overlaySignature(page: Page): Promise<{ lit: number; hash: number }> {
  return page.getByTestId("annotator-masks").evaluate((canvas) => {
    const element = canvas as HTMLCanvasElement;
    const data = element.getContext("2d")!.getImageData(0, 0, element.width, element.height).data;
    let lit = 0;
    let hash = 0;
    for (let pixel = 0; pixel < data.length / 4; pixel += 1) {
      if (data[pixel * 4 + 3]! === 0) continue;
      lit += 1;
      hash = (Math.imul(hash, 31) + pixel) | 0;
    }
    return { lit, hash };
  });
}

function writes(sent: readonly Request[], method: string): Request[] {
  return sent.filter((request) => request.method() === method && new URL(request.url()).pathname.endsWith("/annotations"));
}

test("a mask is painted, erased, undone and redone, saved, and reads back pixel for pixel", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, SIZE, [MODEL_MASK]);
  const frame = await frameOf(page, ASSET);

  await focusCanvas(page);
  await page.keyboard.press("4");
  await expect(page.getByTestId("active-tool")).toContainText("Brush");
  await page.getByTestId("mask-size-input").fill("30");
  await expect(page.getByTestId("mask-target")).toContainText("A stroke starts a new mask");

  await drag(page, frame.at(100, 100), frame.at(300, 100));
  await expect(page.getByTestId("mask-target")).toContainText("Painting mask 2");
  expect(await litAt(page, [[150, 100], [200, 100], [250, 160]])).toEqual([true, true, false]);

  await page.keyboard.press("e");
  await expect(page.getByTestId("mask-mode-erase")).toHaveAttribute("aria-pressed", "true");
  await drag(page, frame.at(200, 50), frame.at(200, 150));
  expect(await litAt(page, [[150, 100], [200, 100]])).toEqual([true, false]);

  // The mask history, on the scene's keys while the brush is in hand.
  await expect(page.getByTestId("context-end")).toHaveAttribute("data-history", "masks");
  await page.keyboard.press("ControlOrMeta+z");
  await expect.poll(() => litAt(page, [[200, 100]])).toEqual([true]);
  await page.keyboard.press("ControlOrMeta+Shift+z");
  await expect.poll(() => litAt(page, [[200, 100]])).toEqual([false]);

  await saveNow(page);
  await expect(page.getByTestId("save-state")).toContainText("All saved");
  const posted = writes(sent, "POST");
  expect(posted).toHaveLength(1);
  const body = JSON.parse(posted[0]!.postData() ?? "[]") as Wire["AnnotationCreate"][];
  expect(body).toHaveLength(1);
  expect(body[0]).toMatchObject({ asset_id: "asset-1", label_class: "road", provenance: "human" });
  const geometry = body[0]!.geometry as { type: "mask"; size: [number, number]; counts: string };
  expect(geometry.size).toEqual([ASSET.height, ASSET.width]);
  const stored = decodeMask(geometry);
  const at = (x: number, y: number): number => stored.mask[y * ASSET.width + x]!;
  expect([at(150, 100), at(200, 100), at(250, 160), at(440, 340)]).toEqual([1, 0, 0, 0]);
  // The model's mask was neither touched nor re-sent.
  expect(writes(sent, "PATCH")).toHaveLength(0);
  const before = await overlaySignature(page);
  expect(before.lit).toBeGreaterThan(80 * 80);

  await page.reload();
  const token = page.getByTestId("token-input");
  if (await token.isVisible()) {
    await token.fill("a-token");
    await page.getByTestId("token-submit").click();
  }
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  await expect(page.getByTestId("mask-row-2")).toBeVisible();
  await expect.poll(() => overlaySignature(page)).toEqual(before);
  // A lossless round trip plans nothing: a save after reload sends no write.
  const changes = (): number => writes(sent, "POST").length + writes(sent, "PATCH").length + writes(sent, "DELETE").length;
  const writesBefore = changes();
  await saveNow(page);
  await expect(page.getByTestId("save-state")).not.toContainText(/unsaved|Saving/);
  expect(changes()).toBe(writesBefore);
});

test("a model's mask is picked on the canvas, shows how it was made, and a discard deletes it on save", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, SIZE, [MODEL_MASK]);
  const frame = await frameOf(page, ASSET);

  await focusCanvas(page);
  await page.keyboard.press("v");
  const inside = frame.at(440, 340);
  await page.mouse.click(inside.x, inside.y);
  await expect(page.getByTestId("mask-row-1")).toHaveAttribute("data-selected", "true");
  await expect(page.getByTestId("mask-inspector-provenance")).toHaveText("A model");
  await page.getByTestId("mask-record-open").click();
  await expect(page.getByTestId("mask-record")).toContainText("sam-vit-b");
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("mask-record")).toBeHidden();

  await page.getByTestId("mask-keep-1").click();
  await page.getByTestId("mask-review-apply").click();
  await expect(page.getByTestId("mask-section")).toHaveCount(0);
  // Nothing is written until the frame saves.
  expect(writes(sent, "DELETE")).toHaveLength(0);

  await saveNow(page);
  await expect(page.getByTestId("save-state")).toContainText("All saved");
  const deleted = writes(sent, "DELETE");
  expect(deleted).toHaveLength(1);
  expect(new URL(deleted[0]!.url()).searchParams.getAll("id")).toEqual(["model-mask-1"]);
});

test("a mask the image cannot hold is shown locked, and a stroke on it is refused and writes nothing", async ({ page }) => {
  const sent: Request[] = [];
  const mismatched: Wire["AnnotationOut"] = {
    ...MODEL_MASK,
    id: "imported-1",
    provenance: "import",
    model_ref: null,
    confidence: null,
    geometry: {
      type: "mask",
      size: [ASSET.height / 2, ASSET.width / 2],
      counts: encodeMask({ width: ASSET.width / 2, height: ASSET.height / 2, mask: new Uint8Array((ASSET.width * ASSET.height) / 4) }).counts,
    },
  };
  await openJob(page, sent, undefined, undefined, SIZE, [mismatched]);
  const frame = await frameOf(page, ASSET);

  await page.getByTestId("mask-row-1").getByRole("button", { name: /Mask 1/ }).click();
  await expect(page.getByTestId("mask-inspector-locked")).toContainText("the image is 640×480");
  await focusCanvas(page);
  await page.keyboard.press("4");
  await drag(page, frame.at(50, 50), frame.at(120, 50));
  await expect(page.getByTestId("mask-stroke-refusal")).toContainText("it is kept as it is");
  await saveNow(page);
  await expect(page.getByTestId("save-state")).not.toContainText(/unsaved|Saving/);
  expect(writes(sent, "PATCH")).toHaveLength(0);
  expect(writes(sent, "POST")).toHaveLength(0);
});

test("the eraser passes over a hidden mask and leaves it as stored", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, SIZE, [MODEL_MASK]);
  const frame = await frameOf(page, ASSET);

  await page.getByTestId("mask-visibility-1").click();
  await focusCanvas(page);
  await page.keyboard.press("4");
  await page.keyboard.press("e");
  await expect(page.getByTestId("mask-mode-erase")).toHaveAttribute("aria-pressed", "true");
  await page.getByTestId("mask-size-input").fill("30");
  await drag(page, frame.at(400, 340), frame.at(480, 340));
  await page.getByTestId("mask-visibility-1").click();
  expect(await litAt(page, [[440, 340]])).toEqual([true]);

  await saveNow(page);
  await expect(page.getByTestId("save-state")).not.toContainText(/unsaved|Saving/);
  expect(writes(sent, "PATCH")).toHaveLength(0);
});

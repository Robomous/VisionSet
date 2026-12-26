/**
 * Tracks in the annotation workspace, in a real browser: the Tracks panel opened
 * from the rail, the two writes, and copy and paste staying independent of tracks.
 *
 * The job carries asset-1 and asset-2 of one sequence source. Position 2 decoded
 * to an asset another job carries, and position 4 repeats asset-1's bytes, so
 * asset-1 is one asset at two occurrences.
 */

import { mkdirSync } from "node:fs";
import path from "node:path";

import { expect, test, type Page, type Request } from "@playwright/test";

import type { Wire } from "./_wire";
import { closeTracks, focusCanvas, openTracks, saveNow } from "./_frame";
import { openJob, type TrackWorld } from "./_wireApiStub";

const SOURCE = "source-1";

const OCCURRENCES: readonly Wire["FrameOccurrenceOut"][] = [
  { id: "occ-1", source_id: SOURCE, position: 1, timestamp: 0.1, asset_id: "asset-1" },
  { id: "occ-2", source_id: SOURCE, position: 2, timestamp: 0.2, asset_id: "asset-9" },
  { id: "occ-3", source_id: SOURCE, position: 3, timestamp: 0.3, asset_id: "asset-2" },
  { id: "occ-4", source_id: SOURCE, position: 4, timestamp: 0.4, asset_id: "asset-1" },
];

function stored(id: string, assetId: string, x: number): Wire["AnnotationOut"] {
  return {
    id,
    asset_id: assetId,
    label_class: "vehicle",
    schema_version: 3,
    geometry: { type: "bbox", x, y: 40, width: 60, height: 40 },
    attributes: {},
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
  };
}

const SEEDED = [stored("seeded-a", "asset-1", 40), stored("seeded-c", "asset-1", 300), stored("seeded-b", "asset-2", 40)];

function observed(occurrence: string, annotationId: string): Wire["TrackObservationOut"] {
  const at = OCCURRENCES.find((one) => one.id === occurrence)!;
  return { occurrence_id: at.id, position: at.position, timestamp: at.timestamp, asset_id: at.asset_id, annotation_id: annotationId };
}

function world(): TrackWorld {
  return {
    sourceId: SOURCE,
    occurrences: OCCURRENCES,
    tracks: [
      {
        id: "track-1",
        source_id: SOURCE,
        label_class: "vehicle",
        external_id: "7",
        observations: [observed("occ-1", "seeded-a"), observed("occ-2", "elsewhere"), observed("occ-3", "seeded-b")],
      },
    ],
  };
}

async function open(page: Page, tracks: TrackWorld = world()): Promise<Request[]> {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, undefined, SEEDED, undefined, undefined, tracks);
  // The region lives in a panel opened from the rail's button, so it is not on
  // screen until a scenario opens it (`openTracks`).
  await expect(page.getByTestId("tool-tracks")).toBeVisible();
  await expect(page.getByTestId("track-region")).toHaveCount(0);
  return sent;
}

function trackWrites(sent: readonly Request[]): string[] {
  return sent
    .filter((one) => one.method() !== "GET" && /\/(tracks|annotations)/.test(one.url()))
    .map((one) => `${one.method()} ${new URL(one.url()).pathname.replace(/^\/api/, "")}`);
}

async function shot(page: Page, name: string): Promise<void> {
  const shots = process.env.VISIONSET_SHOTS;
  if (shots === undefined) return;
  mkdirSync(shots, { recursive: true });
  await page.screenshot({ path: path.join(shots, `${name}.png`) });
}

async function boxOf(page: Page, testId: string): Promise<{ left: number; right: number; width: number }> {
  const box = (await page.getByTestId(testId).boundingBox())!;
  return { left: box.x, right: box.x + box.width, width: box.width };
}

test("the tracks open beside the rail, and close from it and on Escape inside them", async ({ page }) => {
  await open(page);
  const rail = page.getByTestId("tool-palette");
  await expect(rail.getByTestId("tool-tracks")).toBeVisible();
  await expect(page.getByTestId("annotator-panel").getByTestId("track-region")).toHaveCount(0);

  await openTracks(page);
  const panel = page.getByTestId("tracks-panel");
  await expect(panel.getByTestId("track-region")).toBeVisible();
  await expect(panel.getByTestId("track-row-track-1")).toContainText("vehicle 7");
  const button = await boxOf(page, "tool-tracks");
  expect((await boxOf(page, "tracks-panel")).left).toBeGreaterThanOrEqual(button.right);

  await closeTracks(page);
  await expect(page.getByTestId("track-region")).toHaveCount(0);

  await openTracks(page);
  await page.getByTestId("track-row-track-1").click();
  await page.keyboard.press("Escape");
  await expect(panel).toHaveCount(0);
  await expect(page.getByTestId("annotator-root")).toBeFocused();

  // Opened from the keyboard, the panel takes the focus.
  await page.getByTestId("tool-tracks").focus();
  await page.keyboard.press("Enter");
  await expect(panel).toBeFocused();
});

const CLIP = "drive-front-camera.mp4";
const LONG = 300;

/** 300 tracks over 300 frames, and the same clip imported a second time. */
function busyWorld(): TrackWorld {
  const occurrences = (source: string): Wire["FrameOccurrenceOut"][] =>
    Array.from({ length: LONG }, (_, position) => ({
      id: `${source}-occ-${position}`,
      source_id: source,
      position,
      timestamp: position / 10,
      asset_id: position < 2 ? `asset-${position + 1}` : `other-${position}`,
    }));
  const source = (id: string, registered_at: string): Wire["SourceOut"] => ({
    id,
    project_id: "11111111-1111-4111-8111-111111111111",
    kind: "video",
    name: CLIP,
    registered_at,
    frame: null,
    video: null,
  });
  const frames = occurrences(SOURCE);
  const track = (id: string, source_id: string, index: number, over: readonly Wire["FrameOccurrenceOut"][]): Wire["TrackOut"] => ({
    id,
    source_id,
    label_class: "vehicle",
    external_id: String(index),
    observations: over.map((at) => ({
      occurrence_id: at.id,
      position: at.position,
      timestamp: at.timestamp,
      asset_id: at.asset_id,
      annotation_id: index === 1 && at.position === 0 ? "seeded-a" : `${id}-${at.position}`,
    })),
  });
  return {
    sourceId: SOURCE,
    occurrences: frames,
    source: source(SOURCE, "2026-12-01T09:30:00Z"),
    tracks: Array.from({ length: LONG }, (_, at) => track(`track-${at + 1}`, SOURCE, at + 1, frames.slice(at === 0 ? 0 : at, at + 12))),
    second: {
      source: source("source-2", "2026-12-14T16:05:00Z"),
      occurrences: occurrences("source-2"),
      tracks: [track("second-1", "source-2", 1, []), track("second-2", "source-2", 2, [])],
    },
  };
}

/** The track rows whose whole height is inside the list and the window. */
async function rowsInView(page: Page): Promise<number> {
  return page.getByTestId("track-sources").evaluate((list) => {
    const room = list.getBoundingClientRect();
    const bottom = Math.min(room.bottom, window.innerHeight);
    return [...list.querySelectorAll("[data-testid^='track-row-']")].filter((row) => {
      const at = row.getBoundingClientRect();
      return at.top >= room.top - 1 && at.bottom <= bottom + 1;
    }).length;
  });
}

test("at 1440 x 900 ten tracks of hundreds are in view beside the picture, and two same-named sources differ", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page, busyWorld());
  const wide = await boxOf(page, "annotator-canvas");
  await openTracks(page);
  await expect(page.getByTestId("track-row-track-300")).toBeAttached();
  await shot(page, "tracks-open");
  expect(await rowsInView(page)).toBeGreaterThanOrEqual(10);

  // The picture is fitted again in the room left, clear of the panel on one side and the objects on the other.
  await expect.poll(async () => (await boxOf(page, "annotator-canvas")).left).toBeGreaterThanOrEqual((await boxOf(page, "tracks-panel")).right);
  const picture = await boxOf(page, "annotator-canvas");
  expect(picture.right).toBeLessThanOrEqual((await boxOf(page, "annotator-panel")).left);
  expect(picture.width).toBeLessThanOrEqual(wide.width);

  const names = await page.getByTestId("track-source-name").allTextContents();
  expect(names).toHaveLength(2);
  expect(names.every((one) => one.startsWith(`${CLIP} (imported `))).toBe(true);
  expect(new Set(names).size).toBe(2);

  // Following a track opens its tools under the list, which keeps its ten rows.
  await page.getByTestId("track-row-track-1").click();
  await expect(page.getByTestId("track-focus")).toBeVisible();
  await page.getByTestId("propagation-toggle").click();
  await shot(page, "tracks-followed");
  expect(await rowsInView(page)).toBeGreaterThanOrEqual(10);

  // The previous track is the last one, far down the list.
  await focusCanvas(page);
  await page.keyboard.press("Shift+m");
  await expect(page.getByTestId("track-row-track-1")).toHaveAttribute("aria-pressed", "false");
  await expect(page.locator("[data-testid^='track-row-'][aria-pressed='true']")).toBeInViewport({ ratio: 1 });
});

test("opening and closing the tracks keeps a zoomed view and a polygon being drawn", async ({ page }) => {
  const sent = await open(page);
  await page.getByTestId("zoom-in").click();
  await page.getByTestId("tool-polygon").click();
  const place = async (x: number, y: number): Promise<void> => {
    const canvas = (await page.getByTestId("annotator-canvas").boundingBox())!;
    await page.mouse.click(canvas.x + canvas.width * x, canvas.y + canvas.height * y);
  };
  await place(0.3, 0.5);
  await place(0.5, 0.5);
  const zoomed = await boxOf(page, "annotator-canvas");

  await openTracks(page);
  expect((await boxOf(page, "annotator-canvas")).width).toBe(zoomed.width);
  await place(0.5, 0.7);
  await closeTracks(page);
  expect(await boxOf(page, "annotator-canvas")).toEqual(zoomed);
  await focusCanvas(page);
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("object-count")).toHaveText("3");

  await saveNow(page);
  await expect(page.getByTestId("save-state")).toContainText("All saved");
  const drawn = sent.filter((one) => one.method() === "POST" && one.url().endsWith("/annotations")).at(-1)!;
  expect(drawn.postData()).toContain('"type":"polygon"');
});

for (const width of [768, 1024]) {
  test(`at ${width}px the tracks take the objects' place, and give it back`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await open(page, busyWorld());
    await expect(page.getByTestId("annotator-panel")).toBeVisible();
    await openTracks(page);
    await expect(page.getByTestId("annotator-panel")).toBeHidden();
    await shot(page, `tracks-${width}`);
    expect(await rowsInView(page)).toBeGreaterThanOrEqual(10);
    const panel = await boxOf(page, "tracks-panel");
    await expect.poll(async () => (await boxOf(page, "annotator-canvas")).left).toBeGreaterThanOrEqual(panel.right);
    expect((await boxOf(page, "annotator-canvas")).right).toBeLessThanOrEqual(width);
    expect(await page.getByTestId("tracks-panel").evaluate((one) => one.scrollWidth - one.clientWidth)).toBe(0);
    await closeTracks(page);
    await expect(page.getByTestId("annotator-panel")).toBeVisible();
  });
}

test("adds the selected object at the repeated frame's other position, then takes it off", async ({ page }) => {
  const sent = await open(page);

  await page.getByTestId("object-select-1").click();
  await openTracks(page);
  await page.getByTestId("track-row-track-1").click();
  await page.getByTestId("track-observe").click();
  await expect(page.getByTestId("track-done")).toHaveText("Added at frame 1 · source 4");
  await expect(page.getByTestId("object-track-1")).toBeVisible();
  await expect(page.getByTestId("track-row-track-1")).toContainText("4 frames");

  await page.getByTestId("track-unobserve-4").click();
  await expect(page.getByTestId("track-done")).toContainText("the object stays");
  await expect(page.getByTestId("object-track-1")).toHaveCount(0);
  await expect(page.getByTestId("object-count")).toHaveText("2");

  expect(trackWrites(sent)).toEqual([
    "POST /jobs/33333333-3333-4333-8333-333333333333/tracks/track-1/observations",
    "DELETE /jobs/33333333-3333-4333-8333-333333333333/tracks/track-1/observations/occ-4",
  ]);
});

test("a newly drawn object is saved first, then starts a track", async ({ page }) => {
  const sent = await open(page);
  await page.getByTestId("next-asset").click();
  await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");

  const canvas = (await page.getByTestId("annotator-canvas").boundingBox())!;
  await focusCanvas(page);
  await page.keyboard.press("1");
  await page.mouse.move(canvas.x + canvas.width * 0.5, canvas.y + canvas.height * 0.5);
  await page.mouse.down();
  await page.mouse.move(canvas.x + canvas.width * 0.7, canvas.y + canvas.height * 0.7, { steps: 8 });
  await page.mouse.up();
  await expect(page.getByTestId("object-count")).toHaveText("2");

  await page.getByTestId("object-select-1").click();
  await openTracks(page);
  await page.getByTestId("track-start").click();
  await expect(page.getByTestId("track-done")).toHaveText("Started a track at frame 2 · source 3");
  await expect(page.getByTestId("track-row-track-2")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("object-track-1")).toBeVisible();

  const writes = trackWrites(sent);
  expect(writes.slice(-2)).toEqual([
    "POST /jobs/33333333-3333-4333-8333-333333333333/annotations",
    "POST /jobs/33333333-3333-4333-8333-333333333333/tracks",
  ]);
  const start = sent.filter((one) => one.url().endsWith("/jobs/33333333-3333-4333-8333-333333333333/tracks")).at(-1)!;
  expect(JSON.parse(start.postData() ?? "{}")).toEqual({ occurrence_id: "occ-3", annotation_id: expect.stringMatching(/^server-/) });
});

test("a pasted copy of an observed object is on no track", async ({ page }) => {
  const sent = await open(page);

  // The observed row carries a track badge over the middle of the row's select
  // surface, which is a press of its own; the surface's left edge is the row's.
  await page.getByTestId("object-select-0").click({ position: { x: 4, y: 4 } });
  await focusCanvas(page);
  await page.keyboard.press("ControlOrMeta+c");
  await page.keyboard.press("ControlOrMeta+v");
  await expect(page.getByTestId("object-count")).toHaveText("3");

  await expect(page.getByTestId("object-track-0")).toBeVisible();
  await expect(page.locator("[data-testid^='object-track-']")).toHaveCount(1);

  await saveNow(page);
  await expect(page.getByTestId("save-state")).toContainText("All saved");
  await expect(page.locator("[data-testid^='object-track-']")).toHaveCount(1);
  expect(trackWrites(sent).filter((one) => one.includes("/tracks"))).toEqual([]);
  await openTracks(page);
  await expect(page.getByTestId("track-row-track-1")).toContainText("3 frames");
});

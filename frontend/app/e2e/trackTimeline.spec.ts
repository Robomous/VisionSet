/**
 * The tracks popover's sequence tools, in a real browser: the timeline, a tracking
 * run and its non-writing review, the one accepting write, and split and merge.
 *
 * Frames are the occurrences of tracks.spec.ts's source: position 2 is held by a
 * job elsewhere, and position 4 repeats asset-1's bytes, so asset-1 is two cells.
 */

import { mkdirSync } from "node:fs";
import path from "node:path";

import { expect, test, type Page, type Request } from "@playwright/test";

import type { Wire } from "./_wire";
import { focusCanvas, openTracks } from "./_frame";
import { openJob, READY_DETECTOR, TRACK_RUN_ID, type TrackWorld } from "./_wireApiStub";

const SOURCE = "source-1";
const JOB = "33333333-3333-4333-8333-333333333333";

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

function proposedFrame(occurrence: string, x: number): Wire["TrackProposalFrameBody"] {
  const at = OCCURRENCES.find((one) => one.id === occurrence)!;
  return {
    occurrence_id: at.id,
    position: at.position,
    asset_id: at.asset_id,
    annotation_id: `proposed-${occurrence}`,
    content_hash: at.asset_id.padEnd(64, "0"),
    geometry: { type: "bbox", x, y: 60, width: 50, height: 40 },
    confidence: 0.88,
  };
}

const PROPOSED_A = { id: "prop-a", label_class: "vehicle", frames: [proposedFrame("occ-3", 90), proposedFrame("occ-4", 100)] };
const PROPOSED_B = { id: "prop-b", label_class: "vehicle", frames: [proposedFrame("occ-1", 200)] };

const ORIGIN: Wire["TrackProposalOriginBody"] = {
  algorithm: "iou-association",
  connection_id: READY_DETECTOR.id,
  end: 4,
  job_id: JOB,
  minimum_confidence: 0.3,
  mode: "detection_association",
  model_id: READY_DETECTOR.model_id,
  model_ref: `${READY_DETECTOR.model_id}@main`,
  model_revision: "main",
  parameters: { iou_threshold: 0.5, max_gap: 2, minimum_track_length: 1 },
  prompt: "text_detect",
  runtime: "sam",
  schema_version: 3,
  source_id: SOURCE,
  start: 1,
};

function world(extra: Partial<TrackWorld> = {}): TrackWorld {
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
    run: {
      state: "running",
      processed: 1,
      total: 4,
      proposals: {
        origin: ORIGIN,
        tracks: [PROPOSED_A, PROPOSED_B],
        frames_run: 4,
        detections_unlinked: 2,
        detections_discarded: 0,
        detections_out_of_bounds: 0,
        stopped_at: null,
        stopped_progress: null,
      },
    },
    ...extra,
  };
}

async function open(page: Page, tracks: TrackWorld = world()): Promise<Request[]> {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, undefined, SEEDED, undefined, undefined, tracks);
  await expect(page.getByTestId("tool-tracks")).toBeVisible();
  return sent;
}

function requestsTo(sent: readonly Request[], method: string, suffix: string): Request[] {
  return sent.filter((one) => one.method() === method && new URL(one.url()).pathname.endsWith(suffix));
}

async function runUntilProposed(page: Page, tracks: TrackWorld): Promise<void> {
  await openTracks(page);
  await page.getByTestId("track-run-toggle").click();
  await page.getByTestId("track-run-start").fill("1");
  await page.getByTestId("track-run-end").fill("4");
  await expect(page.getByTestId("track-run-range")).toHaveText("4 frames, at most 300 a run");
  await page.getByTestId("track-run-launch").click();
  await expect(page.getByTestId("track-run-status")).toHaveText("Tracking — 1 of 4 frames asked…");
  tracks.run!.state = "succeeded";
  tracks.run!.processed = 4;
  await expect(page.getByTestId("track-proposals")).toBeVisible({ timeout: 10_000 });
}

test("the timeline shows observed, gap, other-job and repeated frames as distinct navigable cells", async ({ page }) => {
  await open(page);
  await page.getByTestId("object-track-0").click();
  const timeline = page.getByTestId("track-timeline");
  await expect(timeline).toBeVisible();

  await expect(page.getByTestId("track-cell-occ-1")).toHaveAttribute("data-state", "observed");
  await expect(page.getByTestId("track-cell-occ-3")).toHaveAttribute("data-state", "observed");
  await expect(page.getByTestId("track-cell-occ-4")).toHaveAttribute("data-state", "gap");
  const outside = page.getByTestId("track-cell-occ-2");
  await expect(outside).toHaveAttribute("data-state", "outside");
  await expect(outside).toHaveAttribute("aria-disabled", "true");
  await expect(page.getByTestId("track-cell-occ-3")).toHaveAttribute("aria-label", /reviewed|annotated/i);

  await expect(timeline.locator("[data-cell]")).toHaveCount(4);
  await expect(page.getByTestId("track-cell-occ-1")).toHaveAttribute("data-current", "true");
  await page.getByTestId("track-cell-occ-4").click();
  await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 2");
  await openTracks(page);
  await expect(page.getByTestId("track-cell-occ-4")).toHaveAttribute("data-current", "true");
  await expect(page.getByTestId("track-cell-occ-1")).not.toHaveAttribute("data-current", "true");

  await outside.click({ force: true });
  await expect(page.getByTestId("asset-position")).toContainText("Frame 1 of 2");
});

test("a run's proposals are ghosts on the timeline, and rejecting them writes nothing", async ({ page }) => {
  const tracks = world();
  const sent = await open(page, tracks);
  await runUntilProposed(page, tracks);

  await page.getByTestId("track-proposal-prop-a-preview").click();
  await expect(page.getByTestId("track-ghost-occ-3")).toBeVisible();
  await expect(page.getByTestId("track-ghost-occ-4")).toBeVisible();
  await expect(page.getByTestId("track-ghost-occ-1")).toHaveCount(0);
  await expect(page.getByTestId("track-proposal-provenance")).toContainText(READY_DETECTOR.model_id);

  await page.getByTestId("track-proposal-prop-a-reject").click();
  await page.getByTestId("track-proposal-prop-b-reject").click();
  await expect(page.getByTestId("track-proposals-none")).toHaveText("Nothing left to review.");
  await expect(page.getByTestId("track-ghost-occ-3")).toHaveCount(0);

  expect(requestsTo(sent, "POST", "/track-proposals/accept")).toEqual([]);
  expect(sent.filter((one) => one.method() === "POST" && /\/(tracks|annotations)/.test(one.url()))).toEqual([]);
  expect(tracks.tracks).toHaveLength(1);
});

test("accepting sends the kept proposals and the run's origin, and nothing else", async ({ page }) => {
  const tracks = world();
  const sent = await open(page, tracks);
  await runUntilProposed(page, tracks);

  await page.getByTestId("track-proposal-prop-a-select").click();
  await page.getByTestId("track-proposals-accept").click();
  await expect(page.getByTestId("track-run-done")).toContainText("Stored 1 track and 2 boxes");

  const accepts = requestsTo(sent, "POST", "/track-proposals/accept");
  expect(accepts).toHaveLength(1);
  const body = JSON.parse(accepts[0]!.postData() ?? "{}") as Wire["TrackProposalAcceptRequest"];
  expect(body.tracks.map((one) => one.id)).toEqual(["prop-a"]);
  expect(body.origin).toEqual(ORIGIN);
  expect(tracks.tracks.map((one) => one.id)).toEqual(["track-1", "prop-a"]);
});

test("a run can be cancelled, and says nothing was written", async ({ page }) => {
  const tracks = world();
  const sent = await open(page, tracks);
  await openTracks(page);
  await page.getByTestId("track-run-toggle").click();
  await page.getByTestId("track-run-start").fill("1");
  await page.getByTestId("track-run-end").fill("4");
  await page.getByTestId("track-run-launch").click();
  await expect(page.getByTestId("track-run-status")).toHaveText("Tracking — 1 of 4 frames asked…");

  await page.getByTestId("track-run-cancel").click();
  await expect(page.getByTestId("track-run-status")).toHaveText(/^Stopping after the frame in hand/);
  await expect(page.getByTestId("track-run-cancel")).toHaveText("Stopping…");
  await expect(page.getByTestId("track-run-cancel")).toBeDisabled();
  expect(tracks.run!.state).toBe("running");
  tracks.run!.state = "cancelled";
  await expect(page.getByTestId("track-run-status")).toHaveText("Cancelled — nothing was proposed and nothing was written.");
  expect(requestsTo(sent, "POST", `/background-jobs/${TRACK_RUN_ID}/cancel`)).toHaveLength(1);
  await expect(page.getByTestId("track-proposals")).toHaveCount(0);
});

test("a stale acceptance is refused in words and the proposals are dropped", async ({ page }) => {
  const tracks = world({ refuse: { accept: { code: "PROPOSAL_STALE", message: "the kernel's own wording" } } });
  await open(page, tracks);
  await runUntilProposed(page, tracks);

  await page.getByTestId("track-proposal-prop-a-select").click();
  await page.getByTestId("track-proposals-accept").click();
  const stale = page.getByTestId("track-proposals-stale");
  await expect(stale).toContainText("changed since this run");
  await expect(stale).toContainText("nothing was written");
  await expect(page.getByTestId("track-proposals")).toHaveCount(0);
  expect(tracks.tracks).toHaveLength(1);
});

test("split and merge repair a track, and a kernel refusal is said in words", async ({ page }) => {
  const tracks = world();
  tracks.tracks.push({ id: "track-2", source_id: SOURCE, label_class: "vehicle", external_id: null, observations: [observed("occ-4", "seeded-c")] });
  const sent = await open(page, tracks);
  await page.getByTestId("object-track-0").click();

  await page.getByTestId("track-next").click();
  await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");
  await openTracks(page);
  await page.getByTestId("track-split").click();
  await page.getByTestId("track-repair-yes").click();
  await expect(page.getByTestId("track-done")).toContainText("Split");
  expect(requestsTo(sent, "POST", "/tracks/track-1/split")).toHaveLength(1);
  expect(tracks.tracks.find((one) => one.id === "track-1")!.observations.map((one) => one.occurrence_id)).toEqual(["occ-1", "occ-2"]);

  await page.getByTestId("track-merge").click();
  await page.getByTestId("track-merge-track-2").click();
  await page.getByTestId("track-repair-yes").click();
  await expect(page.getByTestId("track-done")).toContainText("Merged");
  expect(requestsTo(sent, "POST", "/merge")).toHaveLength(1);
});

test("a kernel refusal of a split is said in words", async ({ page }) => {
  const tracks = world({ refuse: { split: { code: "TRACK_SPLIT_EMPTY", message: "the kernel's own wording" } } });
  await open(page, tracks);
  await page.getByTestId("object-track-0").click();
  await page.getByTestId("track-next").click();
  await expect(page.getByTestId("asset-position")).toContainText("Frame 2 of 2");
  await openTracks(page);
  await page.getByTestId("track-split").click();
  await page.getByTestId("track-repair-yes").click();
  await expect(page.getByTestId("track-refusal")).toHaveText("A split there would leave one of the two tracks empty.");
});

test("mask propagation is visibly unavailable and launches nothing", async ({ page }) => {
  const sent = await open(page);
  await openTracks(page);
  await page.getByTestId("track-run-toggle").click();
  await expect(page.getByTestId("track-mode-detection")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("track-mode-mask-reason")).toContainText("not supported");
  await page.getByTestId("track-mode-mask").click({ force: true });
  await expect(page.getByTestId("track-mode-mask")).toHaveAttribute("aria-pressed", "false");
  expect(requestsTo(sent, "POST", "/track-proposals")).toEqual([]);
});

const SIZES = [
  { name: "desktop", width: 1440, height: 900 },
  { name: "tablet", width: 820, height: 1180 },
] as const;

for (const size of SIZES) {
  test(`the sequence tools do not overflow at ${size.name} width`, async ({ page }) => {
    await page.setViewportSize({ width: size.width, height: size.height });
    const tracks = world();
    await open(page, tracks);
    await page.getByTestId("object-track-0").click();
    await runUntilProposed(page, tracks);
    await page.getByTestId("track-proposal-prop-a-preview").click();
    await page.getByTestId("track-proposal-prop-a-select").click();
    await focusCanvas(page);
    await openTracks(page);

    const overflow = await page.getByTestId("tracks-popover").evaluate((popover) => {
      const wide = (element: Element): boolean => element.scrollWidth > element.clientWidth + 1;
      const timeline = popover.querySelector("[data-testid='track-timeline']");
      const inner = [...popover.querySelectorAll("*")].filter((one) => {
        if (one === timeline || timeline?.contains(one)) return false;
        return one.getBoundingClientRect().right > popover.getBoundingClientRect().right + 1;
      });
      return { popover: wide(popover), inner: inner.map((one) => one.getAttribute("data-testid") ?? one.tagName) };
    });
    expect(overflow).toEqual({ popover: false, inner: [] });

    const shots = process.env.VISIONSET_SHOTS;
    if (shots !== undefined) {
      mkdirSync(shots, { recursive: true });
      for (const part of ["track-timeline", "track-run-panel", "track-proposals"]) {
        await page.getByTestId(part).scrollIntoViewIfNeeded();
        await page.getByTestId("tracks-popover").screenshot({ path: path.join(shots, `${part}-${size.name}.png`) });
      }
    }
  });
}

/**
 * Propagation from keyframes and its correction loop, in a real browser: stale suggestions
 * and their repropagation, the sequence's propagation jobs, and an accept taken back and
 * stored again from the keyboard.
 *
 * The world is trackTimeline.spec.ts's: asset-1 is a reviewed keyframe at position 1, and
 * the run proposes a label on position 3 (asset-2) and position 4 (asset-1 again).
 */

import { expect, test, type Page, type Request } from "@playwright/test";

import type { Wire } from "./_wire";
import { closeTracks, drag, focusCanvas, frameOf, openTracks } from "./_frame";
import {
  JOB,
  openJob,
  PROPAGATION_REFRESH_ID,
  PROPAGATION_RUN_ID,
  progressStore,
  READY_SAM2,
  type PropagationWorld,
  type TrackWorld,
} from "./_wireApiStub";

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

const ORIGIN: Wire["PropagationOriginBody"] = {
  algorithm: "nearest_seed_v1",
  connection_id: READY_SAM2.id,
  direction: "forward",
  end: 4,
  job_id: JOB,
  known: [],
  earlier_seeds: [],
  label_class: "vehicle",
  model_id: READY_SAM2.model_id,
  model_ref: `${READY_SAM2.model_id}@main`,
  model_revision: "main",
  runtime: "sam",
  schema_version: 3,
  seeds: [
    {
      annotation_id: "seeded-a",
      asset_id: "asset-1",
      geometry_type: "bbox",
      label_class: "vehicle",
      occurrence_id: "occ-1",
      position: 1,
      revision: "r1",
      source_id: SOURCE,
    },
  ],
  source_id: SOURCE,
  start: 1,
};

function proposal(id: string, occurrence: string, x: number): Wire["PropagationProposalBody"] {
  const at = OCCURRENCES.find((one) => one.id === occurrence)!;
  return {
    id,
    occurrence_id: at.id,
    position: at.position,
    asset_id: at.asset_id,
    content_hash: at.asset_id.padEnd(64, "0"),
    seed_annotation_id: "seeded-a",
    seed_occurrence_id: "occ-1",
    rank: 0,
    confidence: 0.9,
    geometry: { type: "bbox", x, y: 60, width: 50, height: 40 },
    attributes: {},
  };
}

function proposed(...proposals: Wire["PropagationProposalBody"][]): Wire["PropagationProposalSetOut"] {
  return { origin: ORIGIN, proposals, skipped: [], discarded: 0, frames_run: proposals.length };
}

function run(id: string, extra: Partial<Wire["SequenceRunOut"]> = {}): Wire["SequenceRunOut"] {
  return { id, state: "succeeded", done: 2, total: 2, error_code: null, outcome: "completed", proposals: null, unanswered: 0, refresh: null, ...extra };
}

const FIRST = [proposal("prop-a", "occ-3", 90), proposal("prop-b", "occ-4", 100)];
const SWAPPED = [proposal("prop-a2", "occ-3", 95), proposal("prop-b2", "occ-4", 100)];

function propagation(stale: boolean): PropagationWorld {
  return {
    run: run(PROPAGATION_RUN_ID, { proposals: proposed(...FIRST) }),
    refresh: run(PROPAGATION_REFRESH_ID, { state: "running", done: 0, total: 1, outcome: null }),
    stale: new Map(stale ? [["prop-a", ["seed_edited"]]] : []),
  };
}

function world(extra: PropagationWorld): TrackWorld {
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
    propagation: extra,
  };
}

function requestsTo(sent: readonly Request[], method: string, suffix: string): Request[] {
  return sent.filter((one) => one.method() === method && new URL(one.url()).pathname.endsWith(suffix));
}

async function launched(page: Page, tracks: TrackWorld): Promise<Request[]> {
  const sent: Request[] = [];
  const progress = progressStore({ "asset-1": "annotated", "asset-2": "annotated" });
  await openJob(page, sent, progress, undefined, undefined, SEEDED, undefined, undefined, tracks);
  await page.getByTestId("object-track-0").click();
  await expect(page.getByTestId("tracks-popover")).toBeVisible();
  await page.getByTestId("propagation-toggle").click();
  await page.getByTestId("propagation-seed-occ-1").getByRole("checkbox").check();
  await page.getByTestId("propagation-direction-forward").click();
  await page.getByTestId("propagation-fit").click();
  await page.getByTestId("propagation-launch").click();
  await expect(page.getByTestId("propagation-review")).toBeVisible();
  return sent;
}

async function repropagate(page: Page): Promise<void> {
  await expect(page.getByTestId("propagation-invalidated-count")).toHaveText("1 suggestion invalidated — frame 2 · source 3.");
  await expect(page.getByTestId("propagation-invalidated-reasons")).toContainText("A keyframe was edited since the run.");
  await page.getByTestId("propagation-repropagate").click();
  await expect(page.getByTestId("propagation-refresh-status")).toBeVisible();
  await expect(page.getByTestId("propagation-refresh-cancel")).toBeVisible();
}

test("stale suggestions say why, and repropagating swaps them in once the run succeeds", async ({ page }) => {
  const propagating = propagation(true);
  const sent = await launched(page, world(propagating));
  await repropagate(page);

  const refreshes = requestsTo(sent, "POST", "/sequence-proposals/refresh");
  expect(refreshes).toHaveLength(1);
  const body = JSON.parse(refreshes[0]!.postData() ?? "{}") as Wire["SequenceRefreshRequest"];
  expect(body.proposals.map((one) => one.id)).toEqual(["prop-a", "prop-b"]);
  expect(body.seeds.map((one) => one.occurrence_id)).toEqual(["occ-1"]);

  propagating.stale.clear();
  propagating.refresh = run(PROPAGATION_REFRESH_ID, {
    proposals: proposed(...SWAPPED),
    refresh: { affected: ["occ-3"], carried: [{ old_id: "prop-b", new_id: "prop-b2" }], superseded: ["prop-a"] },
  });
  await expect(page.getByTestId("propagation-done")).toContainText("Repropagated frame 2 · source 3", { timeout: 15_000 });
  await expect(page.getByTestId("propagation-list").locator("li")).toHaveCount(2);
  await expect(page.getByTestId("propagation-proposal-prop-a2")).toHaveCount(1);
  await expect(page.getByTestId("propagation-proposal-prop-a")).toHaveCount(0);
  await expect(page.getByTestId("propagation-invalidated")).toHaveCount(0);
});

test("cancelling a repropagation keeps the suggestions shown", async ({ page }) => {
  const sent = await launched(page, world(propagation(true)));
  await repropagate(page);

  await page.getByTestId("propagation-refresh-cancel").click();
  await expect(page.getByTestId("propagation-done")).toContainText("Repropagation cancelled — the suggestions shown are kept", { timeout: 15_000 });
  expect(requestsTo(sent, "POST", `/background-jobs/${PROPAGATION_REFRESH_ID}/cancel`)).toHaveLength(1);
  await expect(page.getByTestId("propagation-proposal-prop-a")).toHaveCount(1);
  await expect(page.getByTestId("propagation-invalidated-count")).toBeVisible();
});

test("the jobs list shows the launched runs and cancels an active one", async ({ page }) => {
  const sent = await launched(page, world(propagation(true)));
  const jobs = page.getByRole("region", { name: "Propagation jobs" });
  await expect(jobs.getByTestId(`propagation-job-${PROPAGATION_RUN_ID}`)).toHaveAttribute("data-state", "succeeded");
  await expect(jobs.getByTestId(`propagation-job-${PROPAGATION_RUN_ID}`)).toContainText("Propagation · done");
  await expect(page.getByTestId(`propagation-job-cancel-${PROPAGATION_RUN_ID}`)).toHaveCount(0);

  await repropagate(page);
  const row = jobs.getByTestId(`propagation-job-${PROPAGATION_REFRESH_ID}`);
  await expect(row).toHaveAttribute("data-state", "running", { timeout: 10_000 });
  await expect(row).toContainText("Repropagation · running");
  await page.getByTestId(`propagation-job-cancel-${PROPAGATION_REFRESH_ID}`).click();
  await expect.poll(() => requestsTo(sent, "POST", `/background-jobs/${PROPAGATION_REFRESH_ID}/cancel`).length).toBe(1);
  await expect(row).toHaveAttribute("data-state", "cancelled", { timeout: 10_000 });
  await expect(page.getByTestId(`propagation-job-cancel-${PROPAGATION_REFRESH_ID}`)).toHaveCount(0);
});

async function accepted(page: Page, tracks: TrackWorld): Promise<Request[]> {
  const sent = await launched(page, tracks);
  await page.getByTestId("propagation-select-pending").click();
  await page.getByTestId("propagation-accept").click();
  await expect(page.getByTestId("propagation-done")).toHaveText("Stored 2 labels.");
  await expect(page.getByTestId("propagation-undo-accept")).toBeVisible();
  return sent;
}

test("Ctrl+Z takes an accept back, and Ctrl+Shift+Z stores it again", async ({ page }) => {
  const tracks = world(propagation(false));
  const sent = await accepted(page, tracks);
  expect(tracks.propagation!.labels!.filter((one) => one.id.startsWith("prop-"))).toHaveLength(2);
  await expect(page.getByTestId("tool-undo")).toHaveAttribute("aria-label", /^Undo accept — /);

  await focusCanvas(page);
  await page.keyboard.press("ControlOrMeta+z");
  const notice = page.getByTestId("accept-history-notice");
  await expect(notice).toContainText("Accept undone — removed 2 labels on source frames 3–4");
  const deletes = requestsTo(sent, "DELETE", "/annotations");
  expect(deletes).toHaveLength(1);
  expect(new URL(deletes[0]!.url()).searchParams.getAll("id").sort()).toEqual(["prop-a", "prop-b"]);
  expect(tracks.propagation!.labels!.some((one) => one.id.startsWith("prop-"))).toBe(false);

  await focusCanvas(page);
  await page.keyboard.press("ControlOrMeta+Shift+z");
  await expect(notice).toContainText("Accept redone");
  const accepts = requestsTo(sent, "POST", "/sequence-proposals/accept");
  expect(accepts).toHaveLength(2);
  const [first, again] = accepts.map((one) => JSON.parse(one.postData() ?? "{}") as Wire["SequenceAcceptRequest"]);
  expect(again!.origin).toEqual(first!.origin);
  expect(again!.proposals.map((one) => one.id)).toEqual(first!.proposals.map((one) => one.id));
  expect(tracks.propagation!.labels!.filter((one) => one.id.startsWith("prop-"))).toHaveLength(2);
});

test("an undo is refused, and nothing removed, when an accepted label was edited since", async ({ page }) => {
  const tracks = world(propagation(false));
  const sent = await accepted(page, tracks);
  const edited = tracks.propagation!.labels!.find((one) => one.id === "prop-a")!;
  edited.geometry = { type: "bbox", x: 5, y: 5, width: 10, height: 10 };

  await focusCanvas(page);
  await page.keyboard.press("ControlOrMeta+z");
  await expect(page.getByTestId("accept-history-notice")).toHaveText(
    "Undo refused — The label on frame 2 · source 3 was edited since the accept — nothing was removed, so the correction stays.",
  );
  expect(requestsTo(sent, "DELETE", "/annotations")).toEqual([]);
  expect(tracks.propagation!.labels!.filter((one) => one.id.startsWith("prop-"))).toHaveLength(2);
});

test("the frame takes no edits while an undo's delete is out, so nothing lands between the read-back and the delete", async ({ page }) => {
  const tracks = world(propagation(false));
  const sent = await accepted(page, tracks);
  let release = (): void => {};
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  let deleting = false;
  await page.route(
    (url) => url.pathname.endsWith(`/jobs/${JOB}/annotations`),
    async (route) => {
      if (route.request().method() === "DELETE") {
        deleting = true;
        await held;
      }
      await route.fallback();
    },
  );
  await page.getByTestId("propagation-undo-accept").click();
  await expect.poll(() => deleting).toBe(true);
  const banner = page.getByTestId("accept-hold-banner");
  await expect(banner).toHaveText("Undoing the accept — this frame takes no edits until it is done.");

  // prop-b is the accepted label on this frame (asset-1, position 4): try to drag it away.
  await closeTracks(page);
  const frame = await frameOf(page, { width: 640, height: 480 });
  await drag(page, frame.at(125, 80), frame.at(400, 300));
  await expect(page.getByTestId("save-state")).not.toHaveAttribute("data-state", "edited");
  expect(requestsTo(sent, "PATCH", "/annotations")).toEqual([]);

  release();
  await expect(banner).toHaveCount(0);
  await openTracks(page);
  await expect(page.getByTestId("propagation-done")).toContainText("Accept undone — removed 2 labels");
  await expect(banner).toHaveCount(0);
  expect(requestsTo(sent, "PATCH", "/annotations")).toEqual([]);
  expect(requestsTo(sent, "POST", "/annotations")).toEqual([]);
  expect(tracks.propagation!.labels!.some((one) => one.id.startsWith("prop-"))).toBe(false);
  await expect(page.getByTestId("save-state")).not.toHaveAttribute("data-state", "edited");
});

test("an undo's notice belongs to the frame it was said on", async ({ page }) => {
  await accepted(page, world(propagation(false)));
  await focusCanvas(page);
  await page.keyboard.press("ControlOrMeta+z");
  await expect(page.getByTestId("accept-history-notice")).toContainText("Accept undone");
  await focusCanvas(page);
  await page.keyboard.press("Escape");
  await page.keyboard.press("ArrowRight");
  await expect(page.getByTestId("annotation-page")).not.toHaveAttribute("data-asset", "asset-1");
  await expect(page.getByTestId("accept-history-notice")).toHaveCount(0);
});

test("following a suggestion to its frame keeps its row focused and in view, and draws it dashed", async ({ page }) => {
  await launched(page, world(propagation(false)));
  const link = page.getByTestId("propagation-proposal-prop-a").locator("[data-row-link]");
  await link.click();
  await expect(page.getByTestId("annotation-page")).toHaveAttribute("data-asset", "asset-2");
  await expect(link).toBeFocused();
  await expect(link).toBeInViewport();
  const drawn = page.getByTestId("proposal-preview");
  await expect(drawn).toHaveAttribute("data-proposal-id", "prop-a");
  await expect(drawn.locator("polygon").last()).toHaveAttribute("stroke-dasharray", /.+/);
});

test("the invalidated group and the jobs list do not overflow the popover at tablet width", async ({ page }) => {
  await page.setViewportSize({ width: 820, height: 1180 });
  await launched(page, world(propagation(true)));
  await repropagate(page);
  await expect(page.getByTestId("propagation-jobs")).toBeVisible();
  await focusCanvas(page);
  await openTracks(page);

  const overflow = await page.getByTestId("tracks-popover").evaluate((popover) => {
    const timeline = popover.querySelector("[data-testid='track-timeline']");
    const edge = popover.getBoundingClientRect().right + 1;
    const inner = [...popover.querySelectorAll("*")].filter((one) => {
      if (one === timeline || timeline?.contains(one)) return false;
      return one.getBoundingClientRect().right > edge;
    });
    return { popover: popover.scrollWidth > popover.clientWidth + 1, inner: inner.map((one) => one.getAttribute("data-testid") ?? one.tagName) };
  });
  expect(overflow).toEqual({ popover: false, inner: [] });
});

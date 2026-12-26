/**
 * A tracking run from the sequence under the Tracks region: the timeline, the
 * launch and its refusals, cancelling, and the review that writes nothing until
 * an Accept. Rendered on its own with the page's session held in a wrapper,
 * because every claim here is about what is sent and what is said.
 */

import { screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { useState, type JSX } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { QueryClient } from "@tanstack/react-query";

import { inferenceKeys } from "../data/inferenceQueries";
import { clearPrefs } from "../data/prefs";
import type { VisionSetBrowserInferenceRuntime } from "../inference/browserPort";
import { VisionSetBrowserInferenceProvider } from "../inference/VisionSetBrowserInferenceProvider";
import { BROWSER_TRACKING_UNAVAILABLE } from "./TrackingTarget";
import { harnessQueryClient, renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { TrackSequenceTools } from "./TrackSequenceTools";
import { IDLE_TRACK_RUN, MASK_PROPAGATION_UNAVAILABLE, type TrackRunSession } from "./trackRunModel";
import type { TimelineAsset } from "./trackTimelineModel";
import type { Track, TrackSequence } from "./trackQueries";

const JOB = "33333333-3333-4333-8333-333333333333";
const SOURCE = "55555555-5555-4555-8555-555555555555";
const DETECTOR = "77777777-7777-4777-8777-777777777777";
const RUN = "99999999-9999-4999-8999-999999999999";

/** Positions 0..5; the bytes at 3 repeat those at 1. */
const OCCURRENCES = [0, 1, 2, 3, 4, 5].map((position) => ({
  id: `occ-${position}`,
  source_id: SOURCE,
  position,
  timestamp: null,
  asset_id: position === 3 ? "a1" : `a${position}`,
}));

const JOB_ASSETS = new Map<string, TimelineAsset>(
  ["a0", "a1", "a2", "a4", "a5"].map((id, index) => [id, { index, locked: id === "a5" ? "accepted, not writable here" : null, progress: "unannotated" }]),
);

const TRACK: Track = {
  id: "track-1",
  source_id: SOURCE,
  label_class: "car",
  external_id: null,
  observations: [{ occurrence_id: "occ-1", position: 1, asset_id: "a1", annotation_id: "ann-1", timestamp: null }],
};

const SEQUENCE: TrackSequence = { sourceId: SOURCE, heading: null, name: null, here: [OCCURRENCES[1]!, OCCURRENCES[3]!], tracks: [TRACK], failure: null };

/** A second sequence the same frame sits in, with no track. */
const OTHER_SOURCE = "66666666-6666-4666-8666-666666666666";
const OTHER_OCCURRENCES = [0, 1, 2].map((position) => ({ id: `other-${position}`, source_id: OTHER_SOURCE, position, timestamp: null, asset_id: `b${position}` }));
const OTHER_SEQUENCE: TrackSequence = { sourceId: OTHER_SOURCE, heading: null, name: null, here: [OTHER_OCCURRENCES[1]!], tracks: [], failure: null };

function connection(revision = "main"): Record<string, unknown> {
  return {
    ...LOCAL_ROW(revision),
    ...world.connection,
  };
}

function LOCAL_ROW(revision: string): Record<string, unknown> {
  return {
    id: DETECTOR,
    name: "detector",
    connection_type: "local",
    model_id: "org/detector",
    model_revision: revision,
    device: "cpu",
    precision: null,
    endpoint_url: null,
    provider_id: "transformers",
    credential_env: null,
    origin: "huggingface",
    setup_state: "ready",
    allowed_actions: [],
    capabilities: ["text_detect"],
    produces: ["bbox"],
    offers: [{ task: "detect", prompt: "text_detect", produces: ["bbox"], modality: "image" }],
    download: null,
    integrity_check: null,
    weights_cache: null,
    created_at: "2026-08-08T00:00:00Z",
    updated_at: "2026-08-08T00:00:00Z",
  };
}

function backgroundJob(state: string, extra: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    id: RUN,
    type: "track_proposals",
    state,
    attempt: 1,
    cancel_requested: false,
    created_at: "2026-12-01T00:00:00Z",
    started_at: null,
    finished_at: null,
    error: null,
    error_code: null,
    failures: [],
    processed: 3,
    total: 5,
    result: {},
    ...extra,
  };
}

function frame(position: number, confidence: number) {
  const at = OCCURRENCES[position]!;
  return {
    annotation_id: `box-${position}`,
    asset_id: at.asset_id,
    occurrence_id: at.id,
    position,
    confidence,
    content_hash: "ab".padEnd(64, "0"),
    geometry: { type: "bbox", x: 10, y: 10, width: 20, height: 20 },
    label: "car",
  };
}

const ORIGIN = {
  algorithm: "greedy_iou_v1",
  connection_id: DETECTOR,
  job_id: JOB,
  source_id: SOURCE,
  start: 0,
  end: 4,
  minimum_confidence: 0.25,
  mode: "detection_association",
  model_id: "org/detector",
  model_ref: "org/detector@main",
  model_revision: "main",
  parameters: { iou_threshold: 0.5, max_gap: 2, minimum_track_length: 1 },
  prompt: "text_detect",
  runtime: "transformers",
  schema_version: 1,
};

const PROPOSALS = {
  frames_run: 4,
  stopped_at: 4,
  stopped_progress: "annotated",
  detections_discarded: 0,
  detections_out_of_bounds: 0,
  detections_unlinked: 1,
  origin: ORIGIN,
  tracks: [
    { id: "prop-1", label_class: "car", frames: [frame(2, 0.9), frame(3, 0.7)] },
    { id: "prop-2", label_class: "car", frames: [frame(0, 0.6)] },
  ],
};

interface World {
  run: Record<string, unknown>;
  refuseLaunch: { status: number; body: { code: string; message: string } } | null;
  refuseAccept: { status: number; body: { code: string; message: string } } | null;
  revision: string;
  /** What the detector's connection row says instead. */
  connection: Record<string, unknown>;
  /** While set, an acceptance is held until it settles. */
  acceptGate: Promise<void> | null;
  proposals: typeof PROPOSALS;
}

let world: World;
const sent: { method: string; path: string; body: unknown }[] = [];

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

function answer(method: string, path: string): Response {
  if (path === `/sources/${SOURCE}/occurrences`) return json({ items: OCCURRENCES, total: OCCURRENCES.length });
  if (path === `/sources/${OTHER_SOURCE}/occurrences`) return json({ items: OTHER_OCCURRENCES, total: OTHER_OCCURRENCES.length });
  if (path === "/inference/connections") return json({ items: [connection(world.revision)], total: 1 });
  if (path === "/inference/providers") return json({ code: "INTERNAL", message: "not here" }, 500);
  if (method === "POST" && path === `/jobs/${JOB}/track-proposals`) {
    return world.refuseLaunch === null ? json(world.run, 202) : json(world.refuseLaunch.body, world.refuseLaunch.status);
  }
  if (method === "GET" && path === `/background-jobs/${RUN}`) return json(world.run);
  if (method === "POST" && path === `/background-jobs/${RUN}/cancel`) {
    world.run = { ...world.run, cancel_requested: true };
    return json(world.run);
  }
  if (method === "GET" && path === `/jobs/${JOB}/track-proposals/${RUN}`) return json(world.proposals);
  if (method === "POST" && path === `/jobs/${JOB}/track-proposals/accept`) {
    if (world.refuseAccept !== null) return json(world.refuseAccept.body, world.refuseAccept.status);
    return json({ tracks: [{ ...TRACK, id: "prop-1" }], annotations_written: 2, already_accepted: 0 });
  }
  return json({ code: "NOT_FOUND", message: `no ${path}` }, 404);
}

beforeEach(() => {
  clearPrefs();
  world = { run: backgroundJob("running"), refuseLaunch: null, refuseAccept: null, revision: "main", connection: {}, acceptGate: null, proposals: PROPOSALS };
  sent.length = 0;
  stubResizeObserver();
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    const text = request.method === "GET" ? "" : await request.text();
    sent.push({ method: request.method, path, body: text === "" ? null : (JSON.parse(text) as unknown) });
    if (path.endsWith("/track-proposals/accept") && world.acceptGate !== null) await world.acceptGate;
    return answer(request.method, path);
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

const openAsset = vi.fn((_index: number, then: () => void) => then());
const saveThen = vi.fn((then: () => void) => then());

function Harness({ initial = IDLE_TRACK_RUN, track = TRACK }: { readonly initial?: TrackRunSession; readonly track?: Track | null }): JSX.Element {
  const [session, setSession] = useState<TrackRunSession>(initial);
  const [onOther, setOnOther] = useState(false);
  return (
    <>
      <button type="button" data-testid="harness-other-sequence" onClick={() => setOnOther((now) => !now)} />
      <TrackSequenceTools
        jobId={JOB}
        batchId="batch"
        schemaVersion={1}
        sequence={onOther ? OTHER_SEQUENCE : SEQUENCE}
        track={onOther ? null : track}
        label={(one) => `${one.label_class} #1`}
        currentPosition={3}
        jobAssets={JOB_ASSETS}
        jobAssetsComplete
        openAsset={openAsset}
        onFocus={() => {}}
        session={session}
        onSession={setSession}
        withheld={null}
        saveThen={saveThen}
      />
    </>
  );
}

function writes(): { method: string; path: string; body: unknown }[] {
  return sent.filter((one) => one.method !== "GET");
}

async function openPanel(): Promise<void> {
  await userEvent.click(await screen.findByTestId("track-run-toggle"));
  await screen.findByTestId("track-run-panel");
}

async function fillRange(start: string, end: string): Promise<void> {
  await userEvent.clear(screen.getByTestId("track-run-start"));
  await userEvent.type(screen.getByTestId("track-run-start"), start);
  await userEvent.clear(screen.getByTestId("track-run-end"));
  await userEvent.type(screen.getByTestId("track-run-end"), end);
}

describe("the timeline", () => {
  it("draws one cell per occurrence — the repeated frame twice — with this frame current and the observation filled", async () => {
    renderWithData(<Harness />);
    const timeline = await screen.findByTestId("track-timeline");
    const cells = within(timeline).getAllByRole("button");
    expect(cells).toHaveLength(6);
    expect(screen.getByTestId("track-cell-occ-1").dataset["state"]).toBe("observed");
    expect(screen.getByTestId("track-cell-occ-3").dataset["state"]).toBe("gap");
    expect(screen.getByTestId("track-cell-occ-3").getAttribute("aria-current")).toBe("location");
    expect(screen.getByTestId("track-cell-occ-1").getAttribute("aria-current")).toBeNull();
    expect(screen.getByTestId("track-cell-occ-5").getAttribute("aria-label")).toContain("accepted, not writable here");
  });

  it("opens a cell's frame through the page's save-first path, by its index in the job", async () => {
    openAsset.mockClear();
    renderWithData(<Harness />);
    await userEvent.click(await screen.findByTestId("track-cell-occ-4"));
    expect(openAsset).toHaveBeenCalledWith(3, expect.any(Function));
  });

  it("moves between cells with the arrow keys, and Enter opens one", async () => {
    openAsset.mockClear();
    renderWithData(<Harness />);
    const current = await screen.findByTestId("track-cell-occ-3");
    current.focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(document.activeElement).toBe(screen.getByTestId("track-cell-occ-4"));
    await userEvent.keyboard("{Enter}");
    expect(openAsset).toHaveBeenCalledWith(3, expect.any(Function));
  });

  it("jumps to the track's gap only inside the track, and says why it cannot", async () => {
    renderWithData(<Harness />);
    const next = await screen.findByTestId("track-gap-next");
    await waitFor(() => expect(next.getAttribute("data-reason")).toBe("No later gap in this track"));
  });
});

describe("launching a run", () => {
  it("shows mask propagation as unavailable, with its reason, and never sends it", async () => {
    renderWithData(<Harness />);
    await openPanel();
    const mask = screen.getByTestId("track-mode-mask");
    expect(mask.getAttribute("aria-disabled")).toBe("true");
    expect(mask.getAttribute("data-reason")).toBe(MASK_PROPAGATION_UNAVAILABLE);
    await userEvent.click(mask);
    expect(mask.getAttribute("aria-pressed")).toBe("false");
    expect(screen.getByTestId("track-mode-detection").getAttribute("aria-pressed")).toBe("true");
    expect(writes()).toEqual([]);
    await fillRange("0", "4");
    await userEvent.click(screen.getByTestId("track-run-launch"));
    await waitFor(() => expect(writes()).toHaveLength(1));
    expect(writes()[0]!.body).toMatchObject({ mode: "detection_association" });
  });

  it("says where it runs once a browser runtime is wired: Backend, with Browser disabled and why", async () => {
    const runtime: VisionSetBrowserInferenceRuntime = { listTargets: async () => [], executorFor: () => ({ suggest: () => Promise.reject(new Error("unused")) }) };
    renderWithData(
      <VisionSetBrowserInferenceProvider runtime={runtime}>
        <Harness />
      </VisionSetBrowserInferenceProvider>,
    );
    await openPanel();
    expect(screen.getByTestId("track-target-server").getAttribute("aria-pressed")).toBe("true");
    const browser = screen.getByTestId("track-target-browser");
    expect(browser.getAttribute("aria-disabled")).toBe("true");
    browser.focus();
    expect(document.activeElement).toBe(browser);
    expect(document.getElementById(browser.getAttribute("aria-describedby")!)?.textContent).toBe(`${BROWSER_TRACKING_UNAVAILABLE}.`);
    await userEvent.click(browser);
    expect(browser.getAttribute("aria-pressed")).toBe("false");
  });

  it("says nothing about where it runs with no browser runtime", async () => {
    renderWithData(<Harness />);
    await openPanel();
    expect(screen.queryByTestId("track-target-server")).toBeNull();
  });

  it("asks before the frames leave for a detector over HTTP: nothing on decline, one run on agreement", async () => {
    world.connection = { connection_type: "http", endpoint_url: "https://models.example.com/v1", device: null };
    renderWithData(<Harness />);
    await openPanel();
    await fillRange("0", "4");
    await waitFor(() => expect(screen.getByTestId("track-run-launch").getAttribute("aria-disabled")).toBeNull());
    await userEvent.click(screen.getByTestId("track-run-launch"));
    const dialog = await screen.findByTestId("remote-consent");
    expect(dialog.textContent).toContain("every frame in the range");
    expect(dialog.textContent).toContain("detector, at models.example.com");
    await userEvent.click(screen.getByTestId("remote-consent-decline"));
    expect(writes()).toEqual([]);
    expect(screen.queryByTestId("track-run-status")).toBeNull();
    await userEvent.click(screen.getByTestId("track-run-launch"));
    await userEvent.click(await screen.findByTestId("remote-consent-agree"));
    await waitFor(() => expect(writes()).toHaveLength(1));
    expect(writes()[0]!.body).toMatchObject({ connection_id: DETECTOR, start: 0, end: 4 });
  });

  it("holds a range over 300 frames or not held by the sequence back, in words", async () => {
    renderWithData(<Harness />);
    await openPanel();
    await fillRange("0", "9");
    expect(screen.getByTestId("track-run-range").textContent).toBe("Source frame 9 is not a position of this sequence.");
    expect(screen.getByTestId("track-run-launch").getAttribute("aria-disabled")).toBe("true");
  });

  it("takes the range from this frame and sends the detector, prompt and link settings", async () => {
    renderWithData(<Harness />);
    await openPanel();
    await fillRange("0", "4");
    await userEvent.click(screen.getByTestId("track-run-from-here"));
    expect((screen.getByTestId("track-run-start") as HTMLInputElement).value).toBe("3");
    await userEvent.clear(screen.getByTestId("track-run-start"));
    await userEvent.type(screen.getByTestId("track-run-start"), "0");
    await userEvent.clear(screen.getByTestId("track-run-maxGap"));
    await userEvent.type(screen.getByTestId("track-run-maxGap"), "3");
    await waitFor(() => expect(screen.getByTestId("track-run-launch").getAttribute("aria-disabled")).toBeNull());
    await userEvent.click(screen.getByTestId("track-run-launch"));
    await waitFor(() => expect(writes()).toHaveLength(1));
    expect(writes()[0]).toEqual({
      method: "POST",
      path: `/jobs/${JOB}/track-proposals`,
      body: {
        connection_id: DETECTOR,
        source_id: SOURCE,
        start: 0,
        end: 4,
        mode: "detection_association",
        prompt: "text_detect",
        association: { iou_threshold: 0.5, max_gap: 3, minimum_track_length: 1 },
      },
    });
    expect(await screen.findByTestId("track-run-status")).toHaveProperty("textContent", "Tracking — 3 of 5 frames asked…");
  });

  it("says a launch refusal in words, from the server's message", async () => {
    world.refuseLaunch = { status: 422, body: { code: "INVALID_SEQUENCE_RANGE", message: "positions 0..4 hold no occurrence at 4" } };
    renderWithData(<Harness />);
    await openPanel();
    await fillRange("0", "4");
    await userEvent.click(screen.getByTestId("track-run-launch"));
    expect((await screen.findByTestId("track-run-refusal")).textContent).toBe("positions 0..4 hold no occurrence at 4");
  });

  it("cancels the run in flight, and says it is stopping", async () => {
    renderWithData(<Harness />);
    await openPanel();
    await fillRange("0", "4");
    await userEvent.click(screen.getByTestId("track-run-launch"));
    await userEvent.click(await screen.findByTestId("track-run-cancel"));
    await waitFor(() => expect(writes().map((one) => one.path)).toContain(`/background-jobs/${RUN}/cancel`));
    await waitFor(() => expect(screen.getByTestId("track-run-status").textContent).toMatch(/^Stopping/));
  });

  it("never drops a run still working, and judges its answer once it has one", async () => {
    const queryClient = harnessQueryClient();
    renderWithData(<Harness />, { queryClient });
    await openPanel();
    await fillRange("0", "4");
    await userEvent.click(screen.getByTestId("track-run-launch"));
    await screen.findByTestId("track-run-cancel");
    world.run = backgroundJob("running");
    await userEvent.click(screen.getByTestId("harness-other-sequence"));
    await userEvent.click(screen.getByTestId("harness-other-sequence"));
    expect(screen.queryByTestId("track-proposals-stale")).toBeNull();
    expect(screen.getByTestId("track-run-cancel")).toBeTruthy();
    world.run = backgroundJob("succeeded", { processed: 4, total: 4 });
    world.revision = "v2";
    await queryClient.invalidateQueries({ queryKey: inferenceKeys.connections() });
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(screen.queryByTestId("track-proposals-stale")).toBeNull();
    expect(screen.getByTestId("track-run-status").textContent).toMatch(/^Tracking/);
    await queryClient.invalidateQueries({ queryKey: ["background-jobs", RUN] });
    expect((await screen.findByTestId("track-proposals-stale")).textContent).toMatch(/now at revision v2/);
  });

  it("says a cancelled run proposed and wrote nothing", async () => {
    world.run = backgroundJob("cancelled");
    renderWithData(<Harness />);
    await openPanel();
    await fillRange("0", "4");
    await userEvent.click(screen.getByTestId("track-run-launch"));
    expect((await screen.findByTestId("track-run-status")).textContent).toBe("Cancelled — nothing was proposed and nothing was written.");
    expect(screen.queryByTestId("track-proposals")).toBeNull();
  });
});

async function reviewing(queryClient: QueryClient = harnessQueryClient()): Promise<void> {
  world.run = backgroundJob("succeeded", { processed: 4, total: 4 });
  renderWithData(<Harness />, { queryClient });
  await openPanel();
  await fillRange("0", "4");
  await userEvent.click(screen.getByTestId("track-run-launch"));
  await screen.findByTestId("track-proposal-list");
}

describe("reviewing what a run proposed", () => {
  it("lists the proposals with their provenance and the reviewed-boundary stop", async () => {
    await reviewing();
    expect(screen.getByTestId("track-proposal-provenance").textContent).toContain("org/detector @ main");
    expect(screen.getByTestId("track-proposal-provenance").textContent).toContain("Source frames 0–4");
    expect(screen.getByTestId("track-proposal-parameters").textContent).toContain("greedy_iou_v1");
    expect(screen.getByTestId("track-proposal-prop-1").textContent).toContain("org/detector @ main · greedy_iou_v1");
    expect(screen.getByTestId("track-proposal-prop-1").textContent).toContain("80%");
    expect(screen.getByTestId("track-proposal-stop").textContent).toMatch(/Stopped at frame 4 · source 4 of source frames 0–4: it is annotated/);
    expect(screen.getByTestId("track-cell-occ-4").dataset["stop"]).toBe("true");
  });

  it("previews a proposal as a distinct row on the timeline, on both occurrences of a repeated frame", async () => {
    await reviewing();
    expect(screen.queryByTestId("track-ghost-occ-2")).toBeNull();
    await userEvent.click(screen.getByTestId("track-proposal-prop-1-preview"));
    expect(screen.getByTestId("track-ghost-occ-2")).toBeTruthy();
    expect(screen.getByTestId("track-ghost-occ-3")).toBeTruthy();
    expect(screen.queryByTestId("track-ghost-occ-1")).toBeNull();
    expect(screen.getByTestId("track-cell-occ-3").dataset["state"]).toBe("gap");
  });

  it("says a previewed frame's score without a percent and never marks a track's frames low for the run", async () => {
    world.proposals = { ...PROPOSALS, tracks: [{ id: "prop-1", label_class: "car", frames: [frame(0, 0.9), frame(1, 0.92), frame(2, 0.2), frame(3, 0.95)] }] };
    await reviewing();
    await userEvent.click(screen.getByTestId("track-proposal-prop-1-preview"));
    const cell = screen.getByTestId("track-cell-occ-2").getAttribute("aria-label");
    expect(cell).toContain("proposed, model score 0.20 of 1, not a probability");
    expect(cell).not.toContain("low for this run");
    expect(screen.getByTestId("track-timeline").querySelector("[data-low]")).toBeNull();
  });

  it("rejecting and discarding send nothing", async () => {
    await reviewing();
    const before = writes().length;
    await userEvent.click(screen.getByTestId("track-proposal-prop-2-reject"));
    expect(screen.queryByTestId("track-proposal-prop-2")).toBeNull();
    await userEvent.click(screen.getByTestId("track-proposals-discard"));
    expect(screen.queryByTestId("track-proposals")).toBeNull();
    expect(writes()).toHaveLength(before);
  });

  it("accepts only the selected proposals, unchanged with their origin, after saving first", async () => {
    await reviewing();
    saveThen.mockClear();
    expect(screen.getByTestId("track-proposals-accept").getAttribute("aria-disabled")).toBe("true");
    await userEvent.click(screen.getByTestId("track-proposal-prop-1-select"));
    await userEvent.click(screen.getByTestId("track-proposals-accept"));
    await waitFor(() => expect(writes().map((one) => one.path)).toContain(`/jobs/${JOB}/track-proposals/accept`));
    expect(saveThen).toHaveBeenCalledTimes(1);
    const accept = writes().find((one) => one.path.endsWith("/accept"))!;
    expect(accept.body).toEqual({ origin: ORIGIN, tracks: [PROPOSALS.tracks[0]] });
    expect((await screen.findByTestId("track-run-done")).textContent).toBe("Stored 1 track and 2 boxes.");
    expect(screen.queryByTestId("track-proposal-prop-1")).toBeNull();
  });

  it("drops the proposals and says why when the acceptance finds them stale, and asks nothing again", async () => {
    world.refuseAccept = { status: 409, body: { code: "PROPOSAL_STALE", message: "an occurrence moved" } };
    await reviewing();
    await userEvent.click(screen.getByTestId("track-proposal-prop-1-select"));
    await userEvent.click(screen.getByTestId("track-proposals-accept"));
    expect((await screen.findByTestId("track-proposals-stale")).textContent).toMatch(/changed since this run.*nothing was written/);
    expect(screen.queryByTestId("track-proposals")).toBeNull();
    expect(writes().filter((one) => one.path.endsWith("/track-proposals"))).toHaveLength(1);
  });

  it("keeps the proposals and says a refusal that is not staleness, with nothing stored", async () => {
    world.refuseAccept = { status: 409, body: { code: "ASSET_NOT_WRITABLE", message: "settled" } };
    await reviewing();
    await userEvent.click(screen.getByTestId("track-proposal-prop-1-select"));
    await userEvent.click(screen.getByTestId("track-proposals-accept"));
    expect((await screen.findByTestId("track-run-error")).textContent).toMatch(/^Nothing was stored\. This asset's labeling is settled/);
    expect(screen.getByTestId("track-proposal-prop-1")).toBeTruthy();
  });

  it("drops the proposals when the range is changed after the run", async () => {
    await reviewing();
    await userEvent.clear(screen.getByTestId("track-run-end"));
    await userEvent.type(screen.getByTestId("track-run-end"), "3");
    expect((await screen.findByTestId("track-proposals-stale")).textContent).toMatch(/The range changed since this run, which tracked source frames 0–4/);
    expect(screen.queryByTestId("track-proposals")).toBeNull();
  });

  it("drops the proposals with the reason when the detector's revision changed after the run", async () => {
    const queryClient = harnessQueryClient();
    await reviewing(queryClient);
    world.revision = "v2";
    await queryClient.invalidateQueries({ queryKey: inferenceKeys.connections() });
    expect((await screen.findByTestId("track-proposals-stale")).textContent).toMatch(
      /The detector changed since this run — it is now at revision v2\..*nothing was written/,
    );
    expect(screen.queryByTestId("track-proposals")).toBeNull();
  });

  it("only hides the proposals while another sequence is on screen, and shows them again on return", async () => {
    await reviewing();
    await userEvent.click(screen.getByTestId("harness-other-sequence"));
    await screen.findByTestId("track-cell-other-1");
    expect(screen.queryByTestId("track-proposals")).toBeNull();
    expect(screen.queryByTestId("track-proposals-stale")).toBeNull();
    await userEvent.click(screen.getByTestId("harness-other-sequence"));
    expect(await screen.findByTestId("track-proposal-prop-1")).toBeTruthy();
    expect(screen.queryByTestId("track-proposals-stale")).toBeNull();
  });

  it("holds the selection and rejecting while an acceptance is in flight, and does not reread the run's answer", async () => {
    let release = (): void => {};
    world.acceptGate = new Promise((resolve) => {
      release = resolve;
    });
    await reviewing();
    await userEvent.click(screen.getByTestId("track-proposal-prop-1-select"));
    await userEvent.click(screen.getByTestId("track-proposals-accept"));
    await waitFor(() => expect(screen.getByTestId("track-proposal-prop-2-select")).toHaveProperty("disabled", true));
    const reject = screen.getByTestId("track-proposal-prop-2-reject");
    expect(reject.getAttribute("aria-disabled")).toBe("true");
    expect(reject.getAttribute("data-reason")).toBe("Accepting…");
    await userEvent.click(reject);
    expect(screen.getByTestId("track-proposal-prop-2")).toBeTruthy();
    release();
    await screen.findByTestId("track-run-done");
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(sent.filter((one) => one.method === "GET" && one.path === `/jobs/${JOB}/track-proposals/${RUN}`)).toHaveLength(1);
  });
});

/**
 * Propagation from keyframes under the sequence timeline: the keyframe marks,
 * the launch and what holds it back, progress and cancelling, and a review that
 * writes nothing until an Accept. Rendered with the page's session held in a
 * wrapper, because every claim here is about what is sent and what is said.
 */

import { screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { useState, type JSX } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { QueryClient } from "@tanstack/react-query";

import { harnessQueryClient, renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { TrackSequenceTools } from "./TrackSequenceTools";
import { ACCEPT_DROPPED } from "./SequencePropagation";
import { IDLE_PROPAGATION, STALE_CHANGED, rejectedProposal, type SelectedSeed } from "./propagationModel";
import { IDLE_TRACK_RUN, type TrackRunSession } from "./trackRunModel";
import type { TimelineAsset } from "./trackTimelineModel";
import type { Track, TrackSequence } from "./trackQueries";

const JOB = "33333333-3333-4333-8333-333333333333";
const SOURCE = "55555555-5555-4555-8555-555555555555";
const SAM = "77777777-7777-4777-8777-777777777777";
const DETECTOR = "88888888-8888-4888-8888-888888888888";
const RUN = "99999999-9999-4999-8999-999999999999";

const OCCURRENCES = [0, 1, 2, 3, 4, 5].map((position) => ({ id: `occ-${position}`, source_id: SOURCE, position, timestamp: null, asset_id: `a${position}` }));

/** `a1` is a reviewed keyframe; `a5` is accepted, so a keyframe a run skips. */
const JOB_ASSETS = new Map<string, TimelineAsset>(
  OCCURRENCES.map((one, index) => {
    const progress = one.asset_id === "a1" ? "annotated" : one.asset_id === "a5" ? "accepted" : "unannotated";
    const locked = one.asset_id === "a5" ? "accepted, not writable here" : null;
    return [one.asset_id, { index, locked, progress, annotations: progress === "unannotated" ? 0 : 1 }];
  }),
);

const TRACK: Track = {
  id: "track-1",
  source_id: SOURCE,
  label_class: "car",
  external_id: null,
  geometry_kind: "bbox",
  observations: [{ occurrence_id: "occ-1", position: 1, asset_id: "a1", annotation_id: "ann-1", timestamp: null }],
};

const SEQUENCE: TrackSequence = { sourceId: SOURCE, heading: null, name: null, here: [OCCURRENCES[1]!], tracks: [TRACK], failure: null };

function connection(id: string, modelId: string): Record<string, unknown> {
  return {
    id,
    name: modelId.split("/")[1],
    connection_type: "local",
    model_id: modelId,
    model_revision: "rev",
    device: "cpu",
    precision: null,
    endpoint_url: null,
    provider_id: "transformers",
    credential_env: null,
    origin: "huggingface",
    setup_state: "ready",
    allowed_actions: [],
    capabilities: ["point_suggest"],
    produces: ["mask"],
    offers: [],
    download: null,
    integrity_check: null,
    weights_cache: null,
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-01T00:00:00Z",
  };
}

const QUEUED = {
  id: RUN,
  type: "annotation.sequence_proposal",
  state: "queued",
  attempt: 1,
  cancel_requested: false,
  created_at: "2026-12-01T00:00:00Z",
  started_at: null,
  finished_at: null,
  error: null,
  error_code: null,
  failures: [],
  processed: 0,
  total: null,
  result: {},
};

const ORIGIN = {
  job_id: JOB,
  source_id: SOURCE,
  start: 1,
  end: 5,
  direction: "forward",
  schema_version: 1,
  label_class: "car",
  seeds: [
    { source_id: SOURCE, occurrence_id: "occ-1", position: 1, asset_id: "a1", annotation_id: "ann-1", label_class: "car", geometry_type: "bbox", revision: "r1" },
  ],
  connection_id: SAM,
  model_id: "facebook/sam2.1-hiera-tiny",
  model_revision: "rev",
  model_ref: "facebook/sam2.1-hiera-tiny@rev",
  runtime: "transformers",
  algorithm: "nearest_seed_v1",
  known: [],
};

function proposal(position: number) {
  return {
    id: `p${position}`,
    occurrence_id: `occ-${position}`,
    position,
    asset_id: `a${position}`,
    content_hash: "ab".padEnd(64, "0"),
    seed_annotation_id: "ann-1",
    seed_occurrence_id: "occ-1",
    rank: 0,
    confidence: 0.9,
    geometry: { type: "bbox", x: 10, y: 10, width: 20, height: 20 },
    attributes: {},
  };
}

function proposalSet(positions: readonly number[]) {
  return { origin: ORIGIN, proposals: positions.map(proposal), skipped: [{ occurrence_id: "occ-5", position: 5, asset_id: "a5", progress: "accepted" }], discarded: 0, frames_run: positions.length };
}

function sequenceRun(state: string, extra: Record<string, unknown> = {}): Record<string, unknown> {
  return { id: RUN, state, done: null, total: null, error_code: null, outcome: null, proposals: null, unanswered: 0, refresh: null, ...extra };
}

type Refusal = { status: number; body: { code: string; message: string } };

interface World {
  run: Record<string, unknown>;
  connections: Record<string, unknown>[];
  refuseLaunch: Refusal | null;
  refuseAccept: Refusal | null;
  accepted: Set<string>;
  stale: Set<string>;
  /** What a cancel turns the run into. */
  onCancel: Record<string, unknown>;
  /** While set, the page's save does not finish, so nothing after it may run. */
  saveHolds: boolean;
  /** While set, a review is held until it settles. */
  reviewGate: Promise<void> | null;
  /** While set, each save's continuation waits here until the test runs it. */
  deferredSaves: (() => void)[] | null;
  /** While set, the page's save is refused: `failed` runs and `then` never does. */
  saveFails: boolean;
  /** While set, an acceptance is held until it settles. */
  acceptGate: Promise<void> | null;
}

let world: World;
const sent: { method: string; path: string; body: unknown }[] = [];

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

function answer(method: string, path: string, body: unknown): Response {
  if (path === `/sources/${SOURCE}/occurrences`) return json({ items: OCCURRENCES, total: OCCURRENCES.length });
  if (path === "/inference/connections") return json({ items: world.connections, total: world.connections.length });
  if (path === "/inference/providers") return json({ items: [], total: 0 });
  if (method === "POST" && path === `/jobs/${JOB}/sequence-proposals`) {
    return world.refuseLaunch === null ? json(QUEUED, 202) : json(world.refuseLaunch.body, world.refuseLaunch.status);
  }
  if (method === "GET" && path === `/jobs/${JOB}/sequence-proposals/${RUN}`) return json(world.run);
  if (method === "POST" && path === `/background-jobs/${RUN}/cancel`) {
    world.run = world.onCancel;
    return json({ ...QUEUED, state: "running", cancel_requested: true });
  }
  if (method === "POST" && path === `/jobs/${JOB}/sequence-proposals/review`) {
    const asked = body as { proposals: { id: string }[]; rejected: string[] };
    return json({
      proposals: asked.proposals.map((one) => ({
        proposal: one,
        status: world.accepted.has(one.id) ? "accepted" : world.stale.has(one.id) ? "stale" : asked.rejected.includes(one.id) ? "rejected" : "pending",
        reasons: !world.accepted.has(one.id) && world.stale.has(one.id) ? ["seed_edited"] : [],
      })),
    });
  }
  if (method === "POST" && path === `/jobs/${JOB}/sequence-proposals/accept`) {
    if (world.refuseAccept !== null) return json(world.refuseAccept.body, world.refuseAccept.status);
    const asked = body as { proposals: { id: string }[] };
    const already = asked.proposals.filter((one) => world.accepted.has(one.id)).length;
    for (const one of asked.proposals) world.accepted.add(one.id);
    return json({ written: [], already_accepted: already });
  }
  return json({ code: "NOT_FOUND", message: `no ${path}` }, 404);
}

beforeEach(() => {
  world = {
    run: sequenceRun("running", { done: 1, total: 4 }),
    connections: [connection(DETECTOR, "org/detector"), connection(SAM, "facebook/sam2.1-hiera-tiny")],
    refuseLaunch: null,
    refuseAccept: null,
    accepted: new Set(),
    stale: new Set(),
    onCancel: sequenceRun("cancelled", { done: 1, total: 4, outcome: "cancelled", proposals: proposalSet([2]), unanswered: 3 }),
    saveHolds: false,
    reviewGate: null,
    deferredSaves: null,
    saveFails: false,
    acceptGate: null,
  };
  sent.length = 0;
  stubResizeObserver();
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    const text = request.method === "GET" ? "" : await request.text();
    const body = text === "" ? null : (JSON.parse(text) as unknown);
    sent.push({ method: request.method, path, body });
    if (path.endsWith("/sequence-proposals/review") && world.reviewGate !== null) await world.reviewGate;
    if (path.endsWith("/sequence-proposals/accept") && world.acceptGate !== null) await world.acceptGate;
    return answer(request.method, path, body);
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

const openAsset = vi.fn((_index: number, then: () => void) => then());
/** The page's save-first path: it records that it ran, then lets `then` run unless a save is held. */
const saveThen = vi.fn((then: () => void, failed?: () => void) => {
  sent.push({ method: "SAVE", path: "save", body: null });
  if (world.saveFails) failed?.();
  else if (world.deferredSaves !== null) world.deferredSaves.push(then);
  else if (!world.saveHolds) then();
});

const LAUNCHED: TrackRunSession = {
  ...IDLE_TRACK_RUN,
  propagation: {
    ...IDLE_PROPAGATION,
    launch: { runId: RUN, jobId: JOB, sourceId: SOURCE, range: { start: 1, end: 5 }, direction: "forward", connectionName: "sam2.1-hiera-tiny" },
  },
};

const SELECTED_ON_5: SelectedSeed = { occurrence: OCCURRENCES[5]!, annotationId: "ann-5", labelClass: "car", geometry: "bbox" };

function Harness({
  initial = IDLE_TRACK_RUN,
  propagationWithheld = null,
  selecting = false,
}: {
  readonly initial?: TrackRunSession;
  readonly propagationWithheld?: string | null;
  /** Start on frame 5 with its saved box selected; the harness button steps to frame 1. */
  readonly selecting?: boolean;
}): JSX.Element {
  const [session, setSession] = useState<TrackRunSession>(initial);
  const [onSelection, setOnSelection] = useState(selecting);
  return (
    <>
    <button type="button" data-testid="harness-step" onClick={() => setOnSelection(false)} />
    <button
      type="button"
      data-testid="harness-reject-p3"
      onClick={() => setSession((now) => ({ ...now, propagation: rejectedProposal(now.propagation, "p3") }))}
    />
    <TrackSequenceTools
      jobId={JOB}
      batchId="batch"
      schemaVersion={1}
      sequence={SEQUENCE}
      track={TRACK}
      label={(one) => `${one.label_class} #1`}
      currentPosition={onSelection ? 5 : 1}
      jobAssets={JOB_ASSETS}
      openAsset={openAsset}
      onFocus={() => {}}
      session={session}
      onSession={setSession}
      withheld={null}
      saveThen={saveThen}
      selectedSeed={onSelection ? SELECTED_ON_5 : null}
      propagationWithheld={propagationWithheld}
    />
    </>
  );
}

const writes = (): { method: string; path: string; body: unknown }[] => sent.filter((one) => one.method !== "GET" && one.method !== "SAVE");
/** The request to `suffix` came after a save finished first, and the save before it was the last one. */
function afterSave(suffix: string): void {
  const at = sent.findIndex((one) => one.method === "POST" && one.path.endsWith(suffix));
  expect(at).toBeGreaterThan(0);
  expect(sent.slice(0, at).some((one) => one.method === "SAVE")).toBe(true);
}
const reviews = (): { rejected: string[] }[] =>
  sent.filter((one) => one.path.endsWith("/sequence-proposals/review")).map((one) => one.body as { rejected: string[] });
const launchReason = (): string | null => screen.getByTestId("propagation-launch").getAttribute("data-reason");

async function openPanel(): Promise<void> {
  await userEvent.click(await screen.findByTestId("propagation-toggle"));
  await screen.findByTestId("propagation-panel");
}

async function chooseRun(): Promise<void> {
  await openPanel();
  await userEvent.click(within(screen.getByTestId("propagation-seed-occ-1")).getByRole("checkbox"));
  await userEvent.click(screen.getByTestId("propagation-direction-forward"));
  await userEvent.click(screen.getByTestId("propagation-fit"));
}

describe("the sequence timeline", () => {
  it("marks each reviewed keyframe by icon and in words, with a legend that names it", async () => {
    renderWithData(<Harness />);
    const keyframe = await screen.findByTestId("track-cell-occ-1");
    expect(keyframe.dataset["mark"]).toBe("keyframe");
    expect(keyframe.getAttribute("aria-label")).toContain("reviewed keyframe");
    expect(keyframe.querySelector('svg[data-mark="keyframe"]')).not.toBeNull();
    expect(screen.getByTestId("track-cell-occ-5").dataset["mark"]).toBe("keyframe");
    expect(screen.getByTestId("track-cell-occ-2").dataset["mark"]).toBeUndefined();
    expect(screen.getByTestId("timeline-legend-keyframe").textContent).toContain("reviewed keyframe");
  });

  it("ends its legend with a help button whose entries say each sign in the legend's own words", async () => {
    await reviewing();
    await waitFor(() => expect(screen.getByTestId("track-cell-occ-2").dataset["mark"]).toBe("pending"));
    const legend = screen.getByRole("list", { name: "What the timeline shows" });
    const button = screen.getByRole("button", { name: "What the marks mean" });
    expect(legend.nextElementSibling).toBe(button);
    expect(button.className).toContain("focus-visible:ring-foreground");
    await userEvent.click(button);
    const panel = await screen.findByTestId("timeline-help-panel");
    const helpWords = within(panel).getAllByTestId("timeline-help-entry").map((one) => one.querySelector("p")?.textContent);
    const legendWords = within(legend).getAllByRole("listitem").map((one) => one.textContent?.trim());
    expect(legendWords.length).toBeGreaterThan(4);
    for (const said of legendWords) expect(helpWords).toContain(said);
  });

  it("moves across the cells with Home and End and the arrows, one tab stop, and Enter opens the occurrence", async () => {
    openAsset.mockClear();
    renderWithData(<Harness />);
    const current = await screen.findByTestId("track-cell-occ-1");
    expect(within(screen.getByTestId("track-timeline")).getAllByRole("button").filter((one) => one.tabIndex === 0)).toEqual([current]);
    current.focus();
    await userEvent.keyboard("{End}");
    expect(document.activeElement).toBe(screen.getByTestId("track-cell-occ-5"));
    await userEvent.keyboard("{Home}");
    expect(document.activeElement).toBe(screen.getByTestId("track-cell-occ-0"));
    await userEvent.keyboard("{ArrowRight}{ArrowRight}{Enter}");
    expect(openAsset).toHaveBeenCalledWith(2, expect.any(Function));
  });
});

describe("launching a propagation", () => {
  it("holds the launch back until a keyframe, a direction and a valid range are chosen, saying why", async () => {
    renderWithData(<Harness />);
    await openPanel();
    expect(launchReason()).toBe("Choose a reviewed keyframe to start from.");
    await userEvent.click(within(screen.getByTestId("propagation-seed-occ-1")).getByRole("checkbox"));
    expect(launchReason()).toBe("Choose a direction.");
    await userEvent.click(screen.getByTestId("propagation-direction-backward"));
    await userEvent.type(screen.getByTestId("propagation-start"), "1");
    await userEvent.type(screen.getByTestId("propagation-end"), "9");
    expect(launchReason()).toBe("Frame 9 is not a position of this sequence.");
    await userEvent.clear(screen.getByTestId("propagation-end"));
    await userEvent.type(screen.getByTestId("propagation-end"), "3");
    expect(screen.getByTestId("propagation-check").textContent).toBe(
      "No frame of 1–3 lies before the keyframes before another keyframe — widen the range or change direction.",
    );
    await userEvent.click(screen.getByTestId("propagation-launch"));
    expect(writes()).toEqual([]);
  });

  it("fits the range to the keyframe, counts what it reaches, and sends the seeds, range, direction and SAM 2.1 model", async () => {
    renderWithData(<Harness />);
    await chooseRun();
    expect((screen.getByTestId("propagation-start") as HTMLInputElement).value).toBe("1");
    expect((screen.getByTestId("propagation-end") as HTMLInputElement).value).toBe("5");
    expect(screen.getByTestId("propagation-check").textContent).toBe(
      "5 frames in range · 3 frames to propagate into · 1 frame skipped: submitted, accepted, unjudged or another job's.",
    );
    await waitFor(() => expect(launchReason()).toBeNull());
    await userEvent.click(screen.getByTestId("propagation-launch"));
    await waitFor(() => expect(writes()).toHaveLength(1));
    expect(writes()[0]).toEqual({
      method: "POST",
      path: `/jobs/${JOB}/sequence-proposals`,
      body: { connection_id: SAM, source_id: SOURCE, start: 1, end: 5, direction: "forward", seeds: [{ occurrence_id: "occ-1", annotation_id: "ann-1" }] },
    });
    afterSave("/sequence-proposals");
    expect((await screen.findByTestId("propagation-status")).textContent).toBe("Propagating — 1 of 4 frames answered…");
    expect(screen.getByTestId("propagation-progress")).toBeTruthy();
  });

  it("waits for the page's save before launching, so the run seeds from the stored label", async () => {
    world.saveHolds = true;
    renderWithData(<Harness />);
    await chooseRun();
    await waitFor(() => expect(launchReason()).toBeNull());
    await userEvent.click(screen.getByTestId("propagation-launch"));
    await waitFor(() => expect(sent.some((one) => one.method === "SAVE")).toBe(true));
    expect(writes()).toEqual([]);
  });

  it("keeps the selected object chosen as a seed after stepping to another frame", async () => {
    renderWithData(<Harness selecting />);
    await openPanel();
    await userEvent.click(within(screen.getByTestId("propagation-seed-occ-5")).getByRole("checkbox"));
    await userEvent.click(screen.getByTestId("harness-step"));
    expect(within(screen.getByTestId("propagation-seed-occ-5")).getByRole("checkbox").getAttribute("aria-checked")).toBe("true");
    await userEvent.click(screen.getByTestId("propagation-direction-backward"));
    await userEvent.click(screen.getByTestId("propagation-fit"));
    await waitFor(() => expect(launchReason()).toBeNull());
    await userEvent.click(screen.getByTestId("propagation-launch"));
    await waitFor(() => expect(writes()).toHaveLength(1));
    expect(writes()[0]!.body).toMatchObject({ seeds: [{ occurrence_id: "occ-5", annotation_id: "ann-5" }] });
  });

  it("withholds the launch on the job's own declaration, not the frame's", async () => {
    renderWithData(<Harness propagationWithheld="This job is finished or its batch is not open for annotation." />);
    await chooseRun();
    expect(launchReason()).toBe("This job is finished or its batch is not open for annotation.");
    await userEvent.click(screen.getByTestId("propagation-launch"));
    expect(writes()).toEqual([]);
  });

  it("says nothing about the range until it is edited or a launch is pressed, and then politely", async () => {
    renderWithData(<Harness />);
    await openPanel();
    const check = screen.getByTestId("propagation-check");
    expect(check.getAttribute("role")).toBe("status");
    expect(check.textContent).toBe("");
    await userEvent.click(screen.getByTestId("propagation-launch"));
    expect(check.textContent).toBe("Choose a reviewed keyframe to start from.");
  });

  it("offers a model that is not SAM 2.1 with a note that the run will refuse it", async () => {
    world.connections = [connection(DETECTOR, "org/detector")];
    renderWithData(<Harness />);
    await openPanel();
    expect((await screen.findByTestId("propagation-other-model")).textContent).toContain("Only the SAM 2.1 checkpoints");
  });

  it("says a launch refusal in words", async () => {
    world.refuseLaunch = { status: 409, body: { code: "ASSET_NOT_JUDGED", message: "not judged" } };
    renderWithData(<Harness />);
    await chooseRun();
    await waitFor(() => expect(launchReason()).toBeNull());
    await userEvent.click(screen.getByTestId("propagation-launch"));
    expect((await screen.findByTestId("propagation-refusal")).textContent).toBe(
      "A keyframe's frame holds a model's labels nobody has judged — confirm or edit them first.",
    );
  });

  it("cancels a run, keeps the answered frames' proposals for review, and writes nothing", async () => {
    renderWithData(<Harness />);
    await chooseRun();
    await waitFor(() => expect(launchReason()).toBeNull());
    await userEvent.click(screen.getByTestId("propagation-launch"));
    await userEvent.click(await screen.findByTestId("propagation-cancel"));
    await waitFor(() => expect(writes().map((one) => one.path)).toContain(`/background-jobs/${RUN}/cancel`));
    await waitFor(() =>
      expect(screen.getByTestId("propagation-status").textContent).toBe(
        "Cancelled — 1 proposal from the frames answered are kept for review; 3 frames were never asked. Nothing was written.",
      ),
    );
    expect((await screen.findByTestId("propagation-proposal-p2")).dataset["status"]).toBe("pending");
    expect(writes().some((one) => one.path.endsWith("/accept"))).toBe(false);
  });

  it("says a model that opens no sequence session as a run-time refusal", async () => {
    world.run = sequenceRun("failed", { error_code: "SEQUENCE_SESSION_UNSUPPORTED" });
    renderWithData(<Harness initial={{ ...LAUNCHED, propagation: { ...LAUNCHED.propagation, open: true } }} />);
    const status = await screen.findByTestId("propagation-status");
    await waitFor(() => expect(status.textContent).toContain("only the SAM 2.1 checkpoints admitted for propagation can"));
    expect(status.getAttribute("role")).toBe("alert");
    expect(screen.queryByTestId("propagation-review")).toBeNull();
  });
});

async function reviewing(queryClient: QueryClient = harnessQueryClient()): Promise<void> {
  world.run = sequenceRun("succeeded", { done: 3, total: 3, outcome: "completed", proposals: proposalSet([2, 3, 4]) });
  renderWithData(<Harness initial={LAUNCHED} />, { queryClient });
  await screen.findByTestId("propagation-list");
  await waitFor(() => expect(reviews().length).toBeGreaterThan(0));
}

describe("reviewing what a propagation proposed", () => {
  it("marks each proposal on its own cell, and a reached frame with none as a gap", async () => {
    await reviewing();
    await waitFor(() => expect(screen.getByTestId("track-cell-occ-2").dataset["mark"]).toBe("pending"));
    expect(screen.getByTestId("track-cell-occ-4").getAttribute("aria-label")).toContain("proposal pending");
    expect(screen.getByTestId("track-cell-occ-5").dataset["mark"]).toBe("keyframe");
    expect(screen.getByTestId("track-cell-occ-0").dataset["mark"]).toBeUndefined();
    expect(screen.getByTestId("propagation-origin-toggle").textContent).toContain("facebook/sam2.1-hiera-tiny");
  });

  it("sends a rejection only to the review, and accepts the kept proposals unchanged with their origin, all at once", async () => {
    await reviewing();
    await userEvent.click(screen.getByTestId("propagation-select-pending"));
    await userEvent.click(screen.getByTestId("propagation-proposal-p4-reject"));
    await waitFor(() => expect(reviews().at(-1)?.rejected).toEqual(["p4"]));
    await waitFor(() => expect(screen.getByTestId("propagation-proposal-p4").dataset["status"]).toBe("rejected"));
    expect(screen.getByTestId("track-cell-occ-4").dataset["mark"]).toBe("rejected");
    await userEvent.click(screen.getByTestId("propagation-accept"));
    await waitFor(() => expect(writes().filter((one) => one.path.endsWith("/accept"))).toHaveLength(1));
    const accepted = writes().find((one) => one.path.endsWith("/accept"))!;
    expect(accepted.body).toEqual({ origin: ORIGIN, proposals: [proposal(2), proposal(3)] });
    afterSave("/sequence-proposals/accept");
    expect((await screen.findByTestId("propagation-done")).textContent).toBe("Nothing new was stored.");
    await waitFor(() => expect(screen.getByTestId("propagation-proposal-p2").dataset["status"]).toBe("accepted"));
    expect(screen.getByTestId("track-cell-occ-3").dataset["mark"]).toBe("accepted");
  });

  it("will not select a stale proposal, and says a refused acceptance stored nothing", async () => {
    world.stale = new Set(["p3"]);
    world.refuseAccept = { status: 409, body: { code: "PROPOSAL_STALE", message: "stale" } };
    const queryClient = harnessQueryClient();
    await reviewing(queryClient);
    await waitFor(() => expect(screen.getByTestId("propagation-proposal-p3").dataset["status"]).toBe("stale"));
    expect(screen.getByTestId("propagation-proposal-p3-select").getAttribute("data-disabled")).not.toBeNull();
    expect(screen.getByTestId("track-cell-occ-3").dataset["mark"]).toBe("stale");
    expect(screen.getByTestId("propagation-proposal-p3-stale").textContent).toBe(STALE_CHANGED);
    expect(screen.queryByTestId("propagation-proposal-p2-stale")).toBeNull();
    await userEvent.click(screen.getByTestId("propagation-select-pending"));
    await userEvent.click(screen.getByTestId("propagation-accept"));
    expect((await screen.findByTestId("propagation-error")).textContent).toBe(
      "Nothing was stored. A keyframe, the schema or the model changed since this run — those proposals no longer stand. Propagate again.",
    );
    expect(writes().filter((one) => one.path.endsWith("/accept"))).toHaveLength(1);
    expect(screen.queryByTestId("propagation-done")).toBeNull();
    expect(screen.getByTestId("propagation-proposal-p2").dataset["status"]).toBe("pending");
    expect(screen.getByTestId("propagation-proposal-p4").dataset["status"]).toBe("pending");
  });

  it("shows a rejection at once, before the review that carries it answers", async () => {
    await reviewing();
    let release = (): void => {};
    world.reviewGate = new Promise((resolve) => {
      release = resolve;
    });
    await userEvent.click(screen.getByTestId("propagation-proposal-p4-reject"));
    expect(screen.getByTestId("propagation-proposal-p4").dataset["status"]).toBe("rejected");
    await userEvent.click(screen.getByTestId("propagation-proposal-p4-restore"));
    expect(screen.getByTestId("propagation-proposal-p4").dataset["status"]).toBe("pending");
    release();
    world.reviewGate = null;
  });

  it("names each row's frame and its keyframe in full, and counts proposals over frames", async () => {
    await reviewing();
    expect(screen.getByTestId("propagation-proposal-p3").textContent).toContain("Frame 3");
    expect(screen.getByTestId("propagation-proposal-p3-source").textContent).toBe("from keyframe 1");
    expect(screen.getByTestId("propagation-provenance").textContent).toContain("3 proposals over 3 frames");
  });

  it("forgets the run on Discard all without sending anything", async () => {
    await reviewing();
    const before = writes().length;
    await userEvent.click(screen.getByTestId("propagation-discard"));
    expect(screen.queryByTestId("propagation-review")).toBeNull();
    expect(writes()).toHaveLength(before);
  });
});

describe("a proposal's score and where it came from", () => {
  /** p3 scores lowest of four; p4 reads stale; p4b is a farther keyframe's answer on frame 4. */
  async function spreadRun(): Promise<void> {
    world.stale = new Set(["p4"]);
    const scored = (one: ReturnType<typeof proposal>, confidence: number) => ({ ...one, confidence });
    const proposals = [scored(proposal(2), 0.91), scored(proposal(3), 0.62), scored(proposal(4), 0.88), scored({ ...proposal(4), id: "p4b", rank: 1 }, 0.85)];
    world.run = sequenceRun("succeeded", { done: 3, total: 3, outcome: "completed", proposals: { ...proposalSet([2, 3, 4]), proposals } });
    renderWithData(<Harness initial={LAUNCHED} />);
    await screen.findByTestId("propagation-list");
    await waitFor(() => expect(status("p4")).toBe("stale"));
  }

  it("says the score on a 0–1 scale as an uncalibrated model score, and never as a percent", async () => {
    await reviewing();
    const review = screen.getByTestId("propagation-review");
    expect(review.textContent).not.toMatch(/\d\s*%/);
    const words = "Model score 0.90 of 1 — a raw model score, not a probability; it is not calibrated.";
    const meter = screen.getByTestId("propagation-proposal-p3-score");
    expect(meter.tagName).toBe("METER");
    expect(meter.getAttribute("aria-label")).toBe(words);
    expect(meter.getAttribute("value")).toBe("0.9");
    expect(meter.getAttribute("aria-valuetext")).toBe("0.90 of 1");
    expect(within(review).getAllByRole("meter", { name: words })).toHaveLength(3);
    for (const cell of within(screen.getByTestId("track-timeline")).getAllByRole("button")) {
      expect(cell.getAttribute("aria-label")).not.toMatch(/%|confidence/);
    }
  });

  it("clamps the meter's value to 0–1 while the words say the score as sent", async () => {
    world.run = sequenceRun("succeeded", { done: 3, total: 3, outcome: "completed", proposals: { ...proposalSet([2, 3, 4]), proposals: [{ ...proposal(2), confidence: 1.5 }, proposal(3), proposal(4)] } });
    renderWithData(<Harness initial={LAUNCHED} />);
    const meter = await screen.findByTestId("propagation-proposal-p2-score");
    expect(meter.getAttribute("value")).toBe("1");
    expect(meter.getAttribute("aria-valuetext")).toBe("1.50 of 1");
  });

  it("marks nothing low when four or more scores lie within 0.05 of each other", async () => {
    const scored = (one: ReturnType<typeof proposal>, confidence: number) => ({ ...one, confidence });
    const proposals = [scored(proposal(2), 0.9), scored(proposal(3), 0.92), scored(proposal(4), 0.94), scored({ ...proposal(4), id: "p4b", rank: 1 }, 0.93)];
    world.run = sequenceRun("succeeded", { done: 3, total: 3, outcome: "completed", proposals: { ...proposalSet([2, 3, 4]), proposals } });
    renderWithData(<Harness initial={LAUNCHED} />);
    await screen.findByTestId("propagation-list");
    await waitFor(() => expect(reviews().length).toBeGreaterThan(0));
    expect(screen.getAllByRole("meter")).toHaveLength(4);
    expect(screen.queryByTestId("propagation-proposal-p2-low")).toBeNull();
    expect(screen.getByTestId("track-timeline").querySelector("[data-low]")).toBeNull();
    expect(screen.queryByTestId("timeline-legend-low")).toBeNull();
  });

  it("marks the lowest of a spread run as low for this run, apart from stale by icon and words, on its row and its cell", async () => {
    await spreadRun();
    const low = screen.getByTestId("propagation-proposal-p3-low");
    expect(low.textContent).toContain("low for this run");
    expect(low.textContent).toContain("relative to this run only, not a fixed threshold");
    expect(low.querySelector("svg[data-low]")).not.toBeNull();
    expect(screen.queryByTestId("propagation-proposal-p3-stale")).toBeNull();
    const described = (name: string): string => {
      const box = screen.getByRole("checkbox", { name });
      return (box.getAttribute("aria-describedby") ?? "").split(" ").map((id) => document.getElementById(id)?.textContent ?? "<missing>").join(" | ");
    };
    expect(described("Keep Frame 3, from keyframe 1")).toBe(
      "from keyframe 1 | Model score 0.62 of 1 — a raw model score, not a probability; it is not calibrated. | low for this run. Among the lowest quarter of this run's scores — relative to this run only, not a fixed threshold.",
    );
    expect(described("Keep Frame 4, from keyframe 1 · a nearer keyframe also answered")).toBe(
      "from keyframe 1 · a nearer keyframe also answered | Model score 0.85 of 1 — a raw model score, not a probability; it is not calibrated.",
    );
    expect(described("Keep Frame 4, from keyframe 1")).toBe(
      `from keyframe 1 | Model score 0.88 of 1 — a raw model score, not a probability; it is not calibrated. | ${STALE_CHANGED}`,
    );
    expect(screen.getByRole("checkbox", { name: "Keep Frame 4, from keyframe 1", description: `from keyframe 1 Model score 0.88 of 1 — a raw model score, not a probability; it is not calibrated. ${STALE_CHANGED}` })).toBeTruthy();

    const staleRow = screen.getByTestId("propagation-proposal-p4");
    expect(screen.queryByTestId("propagation-proposal-p4-low")).toBeNull();
    expect(staleRow.querySelector("svg[data-low]")).toBeNull();
    expect(within(staleRow).getByTestId("propagation-proposal-p4-status").querySelector('svg[data-mark="stale"]')).not.toBeNull();

    const lowCell = screen.getByTestId("track-cell-occ-3");
    expect(lowCell.dataset["low"]).toBe("true");
    expect(lowCell.getAttribute("aria-label")).toContain("proposal pending, score low for this run");
    expect(lowCell.querySelector("svg[data-low]")).not.toBeNull();
    expect(lowCell.querySelector("svg[data-low]")?.parentElement?.querySelector("svg[data-mark]")).toBeNull();
    expect(lowCell.querySelector('svg[data-mark="pending"]')?.getAttribute("class")).not.toContain("size-3 ");
    expect(screen.getByRole("checkbox", { name: "Keep Frame 3, from keyframe 1" }).className).toContain("focus-visible:ring-foreground");
    expect(lowCell.className).toContain("focus-visible:ring-foreground");
    const staleCell = screen.getByTestId("track-cell-occ-4");
    expect(staleCell.dataset["mark"]).toBe("stale");
    expect(staleCell.dataset["low"]).toBeUndefined();
    expect(staleCell.getAttribute("aria-label")).not.toContain("low for this run");
    expect(screen.getByTestId("timeline-legend-low").textContent).toContain("score low for this run");
  });

  it("opens where the proposals came from by keyboard, Enter and Space alike", async () => {
    await reviewing();
    const toggle = screen.getByTestId("propagation-origin-toggle");
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByTestId("propagation-origin-details")).toBeNull();
    toggle.focus();
    await userEvent.keyboard("{Enter}");
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    const details = screen.getByTestId("propagation-origin-details");
    for (const fact of ["facebook/sam2.1-hiera-tiny", "rev", "facebook/sam2.1-hiera-tiny@rev", "transformers", "nearest_seed_v1", "Forward", "1–5", "Keyframe1"]) {
      expect(details.textContent).toContain(fact);
    }
    await userEvent.keyboard(" ");
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByTestId("propagation-origin-details")).toBeNull();
  });

  it("draws a withheld Accept as disabled while it keeps its focus and its reason", async () => {
    await reviewing();
    const accept = screen.getByTestId("propagation-accept") as HTMLButtonElement;
    expect(accept.getAttribute("aria-disabled")).toBe("true");
    expect(accept.disabled).toBe(false);
    expect(accept.getAttribute("data-reason")).not.toBeNull();
    for (const look of ["opacity-50", "cursor-not-allowed", "data-[variant=default]:hover:bg-primary"]) expect(accept.classList).toContain(look);
    const clear = screen.getByTestId("propagation-select-clear");
    expect(clear.getAttribute("aria-disabled")).toBe("true");
    for (const look of ["data-[variant=ghost]:hover:bg-transparent", "dark:data-[variant=ghost]:hover:bg-transparent"]) expect(clear.classList).toContain(look);
    accept.focus();
    expect(document.activeElement).toBe(accept);
  });
});

const accepts = (): { proposals: { id: string }[] }[] =>
  writes()
    .filter((one) => one.path.endsWith("/accept"))
    .map((one) => one.body as { proposals: { id: string }[] });
const status = (id: string): string | undefined => screen.getByTestId(`propagation-proposal-${id}`).dataset["status"];

describe("reviewing in bulk", () => {
  it("accepts only the selected proposals and leaves every other one, and every rejection, as it was", async () => {
    await reviewing();
    await userEvent.click(screen.getByTestId("propagation-proposal-p4-reject"));
    await userEvent.click(screen.getByTestId("propagation-proposal-p2-select"));
    expect(screen.getByTestId("propagation-preview-summary").textContent).toBe("Stores 1 label on frame 2, all or none.");
    await userEvent.click(screen.getByTestId("propagation-accept"));
    await waitFor(() => expect(status("p2")).toBe("accepted"));
    expect(accepts().map((one) => one.proposals.map((p) => p.id))).toEqual([["p2"]]);
    expect(status("p3")).toBe("pending");
    expect(status("p4")).toBe("rejected");
    expect(screen.getByTestId("propagation-proposal-p3-select").getAttribute("data-state")).toBe("unchecked");
    expect(reviews().at(-1)?.rejected).toEqual(["p4"]);
  });

  it("sends one acceptance however many times Accept is pressed, during the save and while the request is in flight", async () => {
    await reviewing();
    await userEvent.click(screen.getByTestId("propagation-select-pending"));
    world.deferredSaves = [];
    let release = (): void => {};
    world.acceptGate = new Promise((resolve) => {
      release = resolve;
    });
    await userEvent.click(screen.getByTestId("propagation-accept"));
    expect(screen.getByTestId("propagation-accept").getAttribute("data-reason")).toBe("Accepting…");
    expect(screen.getByTestId("propagation-discard").hasAttribute("disabled")).toBe(true);
    expect(screen.getByTestId("propagation-proposal-p2-select").hasAttribute("disabled")).toBe(true);
    await userEvent.click(screen.getByTestId("propagation-accept"));
    const queued = world.deferredSaves;
    expect(queued).toHaveLength(1);
    world.deferredSaves = null;
    queued[0]!();
    await waitFor(() => expect(accepts()).toHaveLength(1));
    await userEvent.click(screen.getByTestId("propagation-accept"));
    expect(screen.getByTestId("propagation-accept").getAttribute("data-reason")).toBe("Accepting…");
    release();
    await screen.findByTestId("propagation-done");
    world.acceptGate = null;
    expect(accepts()).toHaveLength(1);
  });

  it("gives Accept back when the page's save is refused, having sent nothing", async () => {
    await reviewing();
    await userEvent.click(screen.getByTestId("propagation-select-pending"));
    world.saveFails = true;
    await userEvent.click(screen.getByTestId("propagation-accept"));
    expect(screen.getByTestId("propagation-accept").getAttribute("data-reason")).toBeNull();
    expect(accepts()).toHaveLength(0);
  });

  it("drops an acceptance whose selection changed while the frame saved, and says so", async () => {
    await reviewing();
    await userEvent.click(screen.getByTestId("propagation-select-pending"));
    world.deferredSaves = [];
    await userEvent.click(screen.getByTestId("propagation-accept"));
    const queued = world.deferredSaves;
    world.deferredSaves = null;
    await userEvent.click(screen.getByTestId("harness-reject-p3"));
    queued[0]!();
    expect((await screen.findByTestId("propagation-error")).textContent).toBe(ACCEPT_DROPPED);
    expect(accepts()).toHaveLength(0);
    expect(screen.getByTestId("propagation-accept").getAttribute("data-reason")).toBeNull();
  });

  it("rejects the selection at once, sends it only to the review, and one undo selects it again", async () => {
    await reviewing();
    await userEvent.click(screen.getByTestId("propagation-select-pending"));
    await userEvent.click(screen.getByTestId("propagation-reject-selected"));
    expect(["p2", "p3", "p4"].map(status)).toEqual(["rejected", "rejected", "rejected"]);
    await waitFor(() => expect(reviews().at(-1)?.rejected).toEqual(["p2", "p3", "p4"]));
    expect(screen.getByTestId("propagation-accept").getAttribute("data-reason")).toBe("Select the proposals to keep");
    await userEvent.click(screen.getByTestId("propagation-undo-reject"));
    expect(["p2", "p3", "p4"].map(status)).toEqual(["pending", "pending", "pending"]);
    expect(screen.getByTestId("propagation-accept").textContent).toBe("Accept 3 selected");
    expect(screen.queryByTestId("propagation-undo-reject")).toBeNull();
    expect(accepts()).toHaveLength(0);
  });

  it("moves focus to Reject selected when Undo reject goes, keeps Clear in place, and announces a bulk reject and its undo politely", async () => {
    await reviewing();
    await userEvent.click(screen.getByTestId("propagation-select-pending"));
    await userEvent.click(screen.getByTestId("propagation-reject-selected"));
    const said = screen.getByTestId("propagation-said");
    expect(said.getAttribute("aria-live")).toBe("polite");
    expect(said.textContent).toBe("Rejected 3 proposals — never stored. Undo reject takes it back.");
    const undo = screen.getByTestId("propagation-undo-reject");
    await userEvent.click(undo);
    expect(said.textContent).toBe("Rejection undone — 3 proposals selected again.");
    expect(screen.queryByTestId("propagation-undo-reject")).toBeNull();
    expect(document.activeElement).toBe(screen.getByTestId("propagation-reject-selected"));
    const clear = screen.getByTestId("propagation-select-clear");
    await userEvent.click(clear);
    expect(document.activeElement).toBe(clear);
    expect(clear.getAttribute("data-reason")).toBe("Nothing is selected");
  });

  it("makes only the preview's summary live, not its list", async () => {
    await reviewing();
    await userEvent.click(screen.getByTestId("propagation-select-pending"));
    const preview = screen.getByTestId("propagation-preview");
    expect(preview.getAttribute("role")).toBeNull();
    expect(within(preview).getAllByRole("status")).toEqual([screen.getByTestId("propagation-preview-summary")]);
    expect(screen.getByTestId("propagation-preview-summary").textContent).toBe("Stores 3 labels on frames 2–4, all or none.");
  });

  it("says truthfully what an undo left pending, and clears the notice and the outcome on the next action", async () => {
    const alternative = { ...proposal(2), id: "p2b", rank: 1 };
    world.run = sequenceRun("succeeded", { done: 3, total: 3, outcome: "completed", proposals: { ...proposalSet([2, 3]), proposals: [proposal(2), alternative, proposal(3)] } });
    renderWithData(<Harness initial={LAUNCHED} />);
    await screen.findByTestId("propagation-list");
    await waitFor(() => expect(reviews().length).toBeGreaterThan(0));
    await userEvent.click(screen.getByTestId("propagation-select-pending"));
    await userEvent.click(screen.getByTestId("propagation-reject-selected"));
    await userEvent.click(screen.getByTestId("propagation-proposal-p2b-select"));
    await userEvent.click(screen.getByTestId("propagation-undo-reject"));
    const said = screen.getByTestId("propagation-said");
    expect(said.textContent).toBe("Rejection undone — 1 proposal selected again; 1 is left pending because its picture already has a chosen proposal.");
    expect(status("p2")).toBe("pending");
    expect(screen.getByTestId("propagation-proposal-p2-select").getAttribute("data-state")).toBe("unchecked");
    await userEvent.click(screen.getByTestId("propagation-accept"));
    expect(await screen.findByTestId("propagation-done")).toBeTruthy();
    expect(said.textContent).toBe("");
    await userEvent.click(screen.getByTestId("propagation-select-pending"));
    expect(screen.queryByTestId("propagation-done")).toBeNull();
  });

  it("offers no reject on an accepted or stale row, and withholds a conflicting acceptance without saying what it would store", async () => {
    world.accepted = new Set(["p2"]);
    world.stale = new Set(["p3"]);
    const alternative = { ...proposal(4), id: "p4b", rank: 1 };
    world.run = sequenceRun("succeeded", { done: 3, total: 3, outcome: "completed", proposals: { ...proposalSet([2, 3, 4]), proposals: [proposal(2), proposal(3), proposal(4), alternative] } });
    renderWithData(<Harness initial={LAUNCHED} />);
    await waitFor(() => expect(status("p2")).toBe("accepted"));
    expect(screen.queryByTestId("propagation-proposal-p2-reject")).toBeNull();
    expect(screen.queryByTestId("propagation-proposal-p3-reject")).toBeNull();
    expect(screen.getByTestId("propagation-proposal-p4-reject")).toBeTruthy();
    await userEvent.click(screen.getByTestId("propagation-proposal-p4-select"));
    await userEvent.click(screen.getByTestId("propagation-proposal-p4b-select"));
    const preview = screen.getByTestId("propagation-preview");
    expect(preview.textContent).toBe("Accept is withheld: Frame 4 holds two proposals — keep one.");
    expect(preview.querySelector("svg")).not.toBeNull();
  });

  it("says the statuses are not read while the review shown is the answer to an earlier request", async () => {
    await reviewing();
    await userEvent.click(screen.getByTestId("propagation-proposal-p2-select"));
    await waitFor(() => expect(screen.queryByTestId("propagation-preview-unread")).toBeNull());
    world.reviewGate = new Promise(() => {});
    await userEvent.click(screen.getByTestId("propagation-proposal-p4-reject"));
    expect(await screen.findByTestId("propagation-preview-unread")).toBeTruthy();
    world.reviewGate = null;
  });

  it("adds a range of frames to the selection, inverts it and clears it", async () => {
    await reviewing();
    await userEvent.type(screen.getByTestId("propagation-select-from"), "3");
    await userEvent.type(screen.getByTestId("propagation-select-to"), "4");
    await userEvent.click(screen.getByTestId("propagation-select-frames"));
    expect(screen.getByTestId("propagation-preview-summary").textContent).toBe("Stores 2 labels on frames 3–4, all or none.");
    await userEvent.click(screen.getByTestId("propagation-select-invert"));
    expect(screen.getByTestId("propagation-accept").textContent).toBe("Accept 1 selected");
    expect(screen.getByTestId("propagation-proposal-p2-select").getAttribute("data-state")).toBe("checked");
    await userEvent.click(screen.getByTestId("propagation-select-clear"));
    expect(screen.queryByTestId("propagation-preview")).toBeNull();
  });

  it("says a refused stale acceptance stored nothing, then shows which selected proposal went stale and sends the rest", async () => {
    await reviewing();
    await userEvent.click(screen.getByTestId("propagation-select-pending"));
    world.stale = new Set(["p3"]);
    world.refuseAccept = { status: 409, body: { code: "PROPOSAL_STALE", message: "stale" } };
    await userEvent.click(screen.getByTestId("propagation-accept"));
    expect((await screen.findByTestId("propagation-error")).textContent).toContain("Nothing was stored.");
    await waitFor(() => expect(status("p3")).toBe("stale"));
    expect(screen.getByTestId("propagation-preview-stale").textContent).toBe("Frame 3: stale — not sent; propagate again for it.");
    expect(screen.getByTestId("propagation-proposal-p3-stale").textContent).toBe(STALE_CHANGED);
    world.refuseAccept = null;
    await userEvent.click(screen.getByTestId("propagation-accept"));
    await waitFor(() => expect(accepts()).toHaveLength(2));
    expect(accepts()[1]!.proposals.map((one) => one.id)).toEqual(["p2", "p4"]);
  });

  it("previews a frame that already holds labels, and says an acceptance the server found already stored is nothing new", async () => {
    world.run = sequenceRun("succeeded", { done: 4, total: 4, outcome: "completed", proposals: proposalSet([1, 2]) });
    world.reviewGate = new Promise(() => {});
    renderWithData(<Harness initial={LAUNCHED} />);
    await screen.findByTestId("propagation-list");
    world.accepted = new Set(["p2"]);
    await userEvent.click(screen.getByTestId("propagation-proposal-p1-select"));
    expect(screen.getByTestId("propagation-preview-holding").textContent).toBe(
      "Frame 1 already holds labels — each proposal is added beside them; nothing stored is changed.",
    );
    expect(screen.getByTestId("propagation-preview-unread")).toBeTruthy();
    await userEvent.click(screen.getByTestId("propagation-proposal-p1-select"));
    await userEvent.click(screen.getByTestId("propagation-proposal-p2-select"));
    await userEvent.click(screen.getByTestId("propagation-accept"));
    expect((await screen.findByTestId("propagation-done")).textContent).toBe("Nothing new was stored — it was already accepted.");
    world.reviewGate = null;
  });
});

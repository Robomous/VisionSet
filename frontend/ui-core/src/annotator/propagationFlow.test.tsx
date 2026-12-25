/**
 * Propagation from keyframes under the sequence timeline: the keyframe marks,
 * the launch and what holds it back, progress and cancelling, and a review that
 * writes nothing until an Accept. Rendered with the page's session held in a
 * wrapper, because every claim here is about what is sent and what is said.
 */

import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { useCallback, useEffect, useState, type Dispatch, type JSX, type ReactNode, type SetStateAction } from "react";

import { encodeMask } from "@visionset/annotator";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { QueryClient } from "@tanstack/react-query";

import { clearPrefs } from "../data/prefs";
import { VisionSetBrowserInferenceProvider } from "../inference/VisionSetBrowserInferenceProvider";
import { harnessQueryClient, renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { TrackSequenceTools } from "./TrackSequenceTools";
import { inferenceKeys } from "../data/inferenceQueries";
import { ACCEPT_DROPPED, REFRESHING, REFRESH_NO_CONNECTION, usePropagationPreviewShapes } from "./SequencePropagation";
import { frameEdited, REFRESH_HISTORY_PENDING, REFRESH_OVERTAKEN, REFRESH_PROPOSE_AGAIN, REFRESH_STALE, type HistoryScope } from "./propagationCorrection";
import { PROPAGATION_PROSE, propagationDiscarded, propagationLaunched, seedKey, type SeedCandidate } from "./propagationModel";
import { IDLE_PROPAGATION, ONE_PER_KEYFRAME, rejectedProposal, staleSentence, type PropagationSession, type SelectedSeed } from "./propagationModel";
import { EDITED_DURING, PropagationHistoryContext, usePropagationHistory } from "./propagationHistory";

/** What a row says for the review's `seed_edited`, the reason this world gives every stale proposal. */
const EDITED = staleSentence(["seed_edited"]);
const REFRESH_NOTE = "From the run's keyframe on frame 2 · source 1 as they are now, plus any label accepted from it that you edited since.";
import { IDLE_TRACK_RUN, type TrackRunSession } from "./trackRunModel";
import type { TimelineAsset } from "./trackTimelineModel";
import type { Track, TrackSequence } from "./trackQueries";

const JOB = "33333333-3333-4333-8333-333333333333";
const SOURCE = "55555555-5555-4555-8555-555555555555";
const SAM = "77777777-7777-4777-8777-777777777777";
const DETECTOR = "88888888-8888-4888-8888-888888888888";
const RUN = "99999999-9999-4999-8999-999999999999";
const RUN_2 = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";
const REFRESH = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";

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

const OVER_HTTP = { connection_type: "http", endpoint_url: "https://models.example.com/v1", device: null };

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
  earlier_seeds: [],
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
  /** Each stale proposal's reasons, where the review names others than `seed_edited`. */
  reasons: Map<string, string[]>;
  refreshRun: Record<string, unknown>;
  refreshLost: boolean;
  refuseRefresh: Refusal | null;
  refreshCancel: Record<string, unknown>;
  jobs: Record<string, unknown>[] | null;
  /** While set, an acceptance answers the labels it wrote, kept in `labels` for the frames' reads. */
  writesLabels: boolean;
  labels: Map<string, Record<string, unknown>>;
  refuseDelete: Refusal | null;
  /** While set, a delete is held until it settles. */
  deleteGate: Promise<void> | null;
}

let world: World;
const sent: { method: string; path: string; body: unknown }[] = [];

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

/** What an acceptance stores for a proposal: a reviewed model label under the proposal's id. */
function stored(one: ReturnType<typeof proposal>): Record<string, unknown> {
  return {
    id: one.id,
    asset_id: one.asset_id,
    label_class: "car",
    schema_version: 1,
    geometry: one.geometry,
    attributes: one.attributes,
    provenance: "model",
    model_ref: ORIGIN.model_ref,
    confidence: one.confidence,
    job_id: JOB,
    inference: null,
  };
}

function answer(method: string, path: string, body: unknown, query: URLSearchParams = new URLSearchParams()): Response {
  if (path === `/sources/${SOURCE}/occurrences`) return json({ items: OCCURRENCES, total: OCCURRENCES.length });
  if (path === "/inference/connections") return json({ items: world.connections, total: world.connections.length });
  if (path === "/inference/providers") return json({ items: [], total: 0 });
  if (method === "POST" && path === `/jobs/${JOB}/sequence-proposals`) {
    return world.refuseLaunch === null ? json(QUEUED, 202) : json(world.refuseLaunch.body, world.refuseLaunch.status);
  }
  if (method === "GET" && path === `/jobs/${JOB}/sequence-proposals/${RUN}`) return json(world.run);
  if (method === "GET" && path === `/jobs/${JOB}/sequence-proposals/${RUN_2}`) {
    const set = proposalSet([2, 3, 4]);
    return json(sequenceRun("succeeded", { id: RUN_2, outcome: "completed", proposals: { ...set, proposals: set.proposals.map((one) => ({ ...one, id: `n${one.position}` })) } }));
  }
  if (method === "POST" && path === `/background-jobs/${RUN}/cancel`) {
    world.run = world.onCancel;
    world.jobs = world.jobs?.map((one) => (one["id"] === RUN ? { ...one, state: "cancelled" } : one)) ?? null;
    return json({ ...QUEUED, state: "running", cancel_requested: true });
  }
  if (method === "POST" && path === `/jobs/${JOB}/sequence-proposals/review`) {
    const asked = body as { proposals: { id: string }[]; rejected: string[] };
    return json({
      proposals: asked.proposals.map((one) => ({
        proposal: one,
        status: world.accepted.has(one.id) ? "accepted" : world.stale.has(one.id) ? "stale" : asked.rejected.includes(one.id) ? "rejected" : "pending",
        reasons: !world.accepted.has(one.id) && world.stale.has(one.id) ? (world.reasons.get(one.id) ?? ["seed_edited"]) : [],
      })),
    });
  }
  if (method === "POST" && path === `/jobs/${JOB}/sequence-proposals/accept`) {
    if (world.refuseAccept !== null) return json(world.refuseAccept.body, world.refuseAccept.status);
    const asked = body as { proposals: { id: string }[] };
    const already = asked.proposals.filter((one) => world.accepted.has(one.id)).length;
    const fresh = asked.proposals.filter((one) => !world.accepted.has(one.id));
    for (const one of asked.proposals) world.accepted.add(one.id);
    if (!world.writesLabels) return json({ written: [], already_accepted: already });
    const written = fresh.map((one) => stored(one as ReturnType<typeof proposal>));
    for (const row of written) world.labels.set(row["id"] as string, row);
    return json({ written, already_accepted: already });
  }
  if (method === "POST" && path === `/jobs/${JOB}/sequence-proposals/refresh`) {
    return world.refuseRefresh === null ? json({ ...QUEUED, id: REFRESH, type: "annotation.sequence_refresh" }, 202) : json(world.refuseRefresh.body, world.refuseRefresh.status);
  }
  if (method === "GET" && path === `/jobs/${JOB}/sequence-proposals/${REFRESH}`) {
    return world.refreshLost ? json({ code: "NOT_FOUND", message: "No such job" }, 404) : json(world.refreshRun);
  }
  if (method === "POST" && path === `/background-jobs/${REFRESH}/cancel`) {
    world.refreshRun = world.refreshCancel;
    return json({ ...QUEUED, id: REFRESH, state: "running", cancel_requested: true });
  }
  if (method === "GET" && path === "/background-jobs") {
    return world.jobs === null ? json({ code: "INTERNAL", message: "down" }, 500) : json({ items: world.jobs, total: world.jobs.length });
  }
  const frame = /^\/jobs\/[^/]+\/assets\/([^/]+)\/annotations$/.exec(path);
  if (method === "GET" && frame !== null) {
    const items = [...world.labels.values()].filter((one) => one["asset_id"] === frame[1]);
    return json({ items, total: items.length });
  }
  if (method === "DELETE" && path === `/jobs/${JOB}/annotations`) {
    if (world.refuseDelete !== null) return json(world.refuseDelete.body, world.refuseDelete.status);
    for (const id of query.getAll("id")) {
      world.labels.delete(id);
      world.accepted.delete(id);
    }
    return new Response(null, { status: 204 });
  }
  return json({ code: "NOT_FOUND", message: `no ${path}` }, 404);
}

beforeEach(() => {
  clearPrefs();
  forget.mockClear();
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
    reasons: new Map(),
    refreshRun: sequenceRun("running", { id: REFRESH, done: 0, total: 2 }),
    refreshLost: false,
    refuseRefresh: null,
    refreshCancel: sequenceRun("cancelled", { id: REFRESH, outcome: "cancelled" }),
    jobs: [],
    writesLabels: false,
    labels: new Map(),
    refuseDelete: null,
    deleteGate: null,
  };
  sent.length = 0;
  sessions.length = 0;
  stubResizeObserver();
  vi.stubGlobal("fetch", async (request: Request) => {
    const url = new URL(request.url);
    const path = url.pathname;
    const text = request.method === "GET" || request.method === "DELETE" ? "" : await request.text();
    const body = text === "" ? null : (JSON.parse(text) as unknown);
    sent.push({ method: request.method, path, body });
    if (path.endsWith("/sequence-proposals/review") && world.reviewGate !== null) await world.reviewGate;
    if (path.endsWith("/sequence-proposals/accept") && world.acceptGate !== null) await world.acceptGate;
    if (request.method === "DELETE" && world.deleteGate !== null) await world.deleteGate;
    return answer(request.method, path, body, url.searchParams);
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

const forget = vi.fn<(ids: readonly string[]) => void>();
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

/** The page's accept history, held beside the session as the page holds it. */
const HERE: HistoryScope = { jobId: JOB, sourceIds: [SOURCE] };

function WithHistory({
  session,
  onSession,
  withheld,
  scope,
  onLeave,
  children,
}: {
  readonly session: TrackRunSession;
  readonly onSession: Dispatch<SetStateAction<TrackRunSession>>;
  readonly withheld: string | null;
  readonly scope: HistoryScope;
  /** Step to another frame: the page's frame, and the history hook in it, mount again. */
  readonly onLeave: () => void;
  readonly children: ReactNode;
}): JSX.Element {
  const onPropagation: Dispatch<SetStateAction<PropagationSession>> = useCallback(
    (update) => onSession((now) => ({ ...now, propagation: typeof update === "function" ? update(now.propagation) : update })),
    [onSession],
  );
  const handle = usePropagationHistory({ jobId: JOB, batchId: "batch", session: session.propagation, onSession: onPropagation, withheld, saveThen, forget, scope, jobAssets: JOB_ASSETS });
  return (
    <PropagationHistoryContext.Provider value={handle}>
      <button type="button" data-testid="harness-key-undo" onClick={() => handle.undo("keys")} />
      <button
        type="button"
        data-testid="harness-key-undo-twice"
        onClick={() => {
          handle.undo("keys");
          handle.undo("keys");
        }}
      />
      <button type="button" data-testid="harness-leave" onClick={onLeave} />
      <button
        type="button"
        data-testid="harness-launch-another"
        onClick={() =>
          onPropagation((now) =>
            propagationLaunched(now, { runId: RUN_2, jobId: JOB, sourceId: SOURCE, range: { start: 1, end: 5 }, direction: "forward", connectionName: "sam2.1-hiera-tiny" }),
          )
        }
      />
      <button type="button" data-testid="harness-discard" onClick={() => onPropagation(propagationDiscarded)} />
      <button type="button" data-testid="harness-key-redo" onClick={() => handle.redo("keys")} />
      <button type="button" data-testid="harness-frame-edit" onClick={() => onPropagation((now) => ({ ...now, history: frameEdited(now.history) }))} />
      <p data-testid="harness-key-notice">{session.propagation.historyNotice?.text ?? ""}</p>
      <p data-testid="harness-key-binds">{`${handle.keyUndo ? "undo" : ""}${handle.keyRedo ? "redo" : ""}`}</p>
      {children}
    </PropagationHistoryContext.Provider>
  );
}

/** Every session the harness held, in order, so a test can tell an unchanged one by identity. */
const sessions: TrackRunSession[] = [];

/** A 4×4 mask with its middle 2×2 set, as the kernel encodes one. */
const MASK = encodeMask({ width: 4, height: 4, mask: Uint8Array.from([0, 0, 0, 0, 0, 1, 1, 0, 0, 1, 1, 0, 0, 0, 0, 0]) });

/** What the canvas would draw over picture `a3`, as `id` and `*` for the row pointed at. */
function PreviewProbe({ session }: { readonly session: PropagationSession }): JSX.Element {
  const shapes = usePropagationPreviewShapes(JOB, "a3", session);
  return <output data-testid="harness-previews">{shapes.map((one) => `${one.id}${one.focused ? "*" : ""}:${one.geometry.type}`).join(",")}</output>;
}

function Harness({
  initial = IDLE_TRACK_RUN,
  propagationWithheld = null,
  selecting = false,
  history = false,
  historyWithheld = null,
  scope = HERE,
  jobAssets = JOB_ASSETS,
  jobAssetsComplete = true,
}: {
  readonly initial?: TrackRunSession;
  readonly propagationWithheld?: string | null;
  /** Start on frame 5 with its saved box selected; the harness button steps to frame 1. */
  readonly selecting?: boolean;
  /** Hold the page's accept history around the tools. */
  readonly history?: boolean;
  readonly historyWithheld?: string | null;
  readonly scope?: HistoryScope;
  readonly jobAssets?: ReadonlyMap<string, TimelineAsset>;
  readonly jobAssetsComplete?: boolean;
}): JSX.Element {
  const [session, setSession] = useState<TrackRunSession>(initial);
  const [visit, setVisit] = useState(0);
  const [onSelection, setOnSelection] = useState(selecting);
  const [shown, setShown] = useState(true);
  useEffect(() => {
    sessions.push(session);
  }, [session]);
  const tools = (
    <>
    <button type="button" data-testid="harness-step" onClick={() => setOnSelection(false)} />
    {/* Unmounts and remounts the tools, as a step to another frame remounts the page's workspace. */}
    <button type="button" data-testid="harness-close" onClick={() => setShown((was) => !was)} />
    <button
      type="button"
      data-testid="harness-reject-p3"
      onClick={() => setSession((now) => ({ ...now, propagation: rejectedProposal(now.propagation, "p3") }))}
    />
    {shown && <TrackSequenceTools
      jobId={JOB}
      batchId="batch"
      schemaVersion={1}
      sequence={SEQUENCE}
      track={TRACK}
      label={(one) => `${one.label_class} #1`}
      currentPosition={onSelection ? 5 : 1}
      jobAssets={jobAssets}
      jobAssetsComplete={jobAssetsComplete}
      openAsset={openAsset}
      onFocus={() => {}}
      session={session}
      onSession={setSession}
      withheld={null}
      saveThen={saveThen}
      selectedSeed={onSelection ? SELECTED_ON_5 : null}
      propagationWithheld={propagationWithheld}
    />}
    <PreviewProbe session={session.propagation} />
    </>
  );
  return history ? (
    <WithHistory key={visit} session={session} onSession={setSession} withheld={historyWithheld} scope={scope} onLeave={() => setVisit((now) => now + 1)}>
      {tools}
    </WithHistory>
  ) : (
    tools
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

const seedBox = (occurrence: string): HTMLElement => within(screen.getByTestId(`propagation-seed-${occurrence}`)).getByRole("checkbox");
const field = (name: "start" | "end"): string => (screen.getByTestId(`propagation-${name}`) as HTMLInputElement).value;

async function chooseRun(): Promise<void> {
  await openPanel();
  expect(seedBox("occ-1").getAttribute("aria-checked")).toBe("true");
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
  it("opens ready to run: the only usable keyframe, forward, over the frames after it", async () => {
    renderWithData(<Harness />);
    await openPanel();
    expect(seedBox("occ-1").getAttribute("aria-checked")).toBe("true");
    expect(screen.getByTestId("propagation-direction-forward").getAttribute("data-state")).toBe("on");
    expect([field("start"), field("end")]).toEqual(["1", "5"]);
    await waitFor(() => expect(launchReason()).toBeNull());
    await userEvent.click(screen.getByTestId("propagation-launch"));
    await waitFor(() => expect(writes()).toHaveLength(1));
    expect(writes()[0]!.body).toMatchObject({ start: 1, end: 5, direction: "forward", seeds: [{ occurrence_id: "occ-1" }] });
  });

  it("follows the direction with its range until the range is edited, and never brings back a keyframe unticked by hand", async () => {
    renderWithData(<Harness />);
    await openPanel();
    await userEvent.click(screen.getByTestId("propagation-direction-backward"));
    expect([field("start"), field("end")]).toEqual(["0", "1"]);
    await userEvent.click(screen.getByTestId("propagation-direction-backward"));
    expect(screen.getByTestId("propagation-direction-backward").getAttribute("data-state")).toBe("on");
    fireEvent.change(screen.getByTestId("propagation-end"), { target: { value: "3" } });
    await userEvent.click(screen.getByTestId("propagation-direction-forward"));
    expect([field("start"), field("end")]).toEqual(["0", "3"]);
    await userEvent.click(seedBox("occ-1"));
    await userEvent.click(screen.getByTestId("propagation-toggle"));
    await openPanel();
    expect(seedBox("occ-1").getAttribute("aria-checked")).toBe("false");
    expect([field("start"), field("end")]).toEqual(["0", "3"]);
  });

  it("withholds a run no frame can take, saying at once and beside the button what blocks the frames", async () => {
    const blocked = new Map([...JOB_ASSETS].map(([id, one]) => [id, id === "a1" ? one : { ...one, progress: "pre_labeled", annotations: 1 }]));
    renderWithData(<Harness jobAssets={blocked} />);
    await openPanel();
    const reason = "No frame reached can take a proposal: 4 frames still have unreviewed model labels. Confirm or clear those labels first.";
    const check = screen.getByTestId("propagation-check");
    expect(check.textContent).toBe(reason);
    await waitFor(() => expect(launchReason()).toBe(reason));
    const launch = screen.getByTestId("propagation-launch");
    expect(launch.getAttribute("aria-disabled")).toBe("true");
    expect(launch.getAttribute("aria-describedby")).toBe(check.id);
    await userEvent.click(launch);
    expect(writes()).toEqual([]);
  });

  it("leaves a range of frames it never loaded to the server, and blocks the same range once the whole job is read", async () => {
    const read = new Map([...JOB_ASSETS].filter(([id]) => id === "a1"));
    const { unmount } = renderWithData(<Harness jobAssets={read} jobAssetsComplete={false} />);
    await openPanel();
    expect(seedBox("occ-1").getAttribute("aria-checked")).toBe("true");
    expect([field("start"), field("end")]).toEqual(["1", "5"]);
    expect(screen.getByTestId("propagation-check").textContent).toBe("5 frames in range · 4 frames not loaded here, for the server to check.");
    await waitFor(() => expect(launchReason()).toBeNull());
    await userEvent.click(screen.getByTestId("propagation-launch"));
    await waitFor(() => expect(writes()).toHaveLength(1));
    unmount();
    renderWithData(<Harness jobAssets={read} />);
    await openPanel();
    await waitFor(() =>
      expect(launchReason()).toBe("No frame reached can take a proposal: 4 frames are outside this job. Choose another range or direction."),
    );
  });

  it("holds the launch back until a keyframe and a valid range are chosen, saying why", async () => {
    renderWithData(<Harness />);
    await openPanel();
    await userEvent.click(seedBox("occ-1"));
    await waitFor(() => expect(launchReason()).toBe("Choose a reviewed keyframe to start from."));
    await userEvent.click(seedBox("occ-1"));
    await userEvent.click(screen.getByTestId("propagation-direction-backward"));
    await userEvent.clear(screen.getByTestId("propagation-start"));
    await userEvent.type(screen.getByTestId("propagation-start"), "1");
    await userEvent.clear(screen.getByTestId("propagation-end"));
    await userEvent.type(screen.getByTestId("propagation-end"), "9");
    expect(launchReason()).toBe("Source frame 9 is not a position of this sequence.");
    await userEvent.clear(screen.getByTestId("propagation-end"));
    await userEvent.type(screen.getByTestId("propagation-end"), "3");
    expect(screen.getByTestId("propagation-check").textContent).toBe(
      "No frame of source frames 1–3 lies before the keyframes before another keyframe — widen the range or change direction.",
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

  it("says where it runs once a browser runtime is wired", async () => {
    renderWithData(
      <VisionSetBrowserInferenceProvider runtime={{ listTargets: async () => [], executorFor: () => ({ suggest: () => Promise.reject(new Error("unused")) }) }}>
        <Harness />
      </VisionSetBrowserInferenceProvider>,
    );
    await openPanel();
    expect(screen.getByTestId("track-target-server").getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByTestId("track-target-browser").getAttribute("aria-disabled")).toBe("true");
  });

  it("asks before the frames leave for a model over HTTP, ahead of the save, and sends one run on agreement", async () => {
    world.connections = [{ ...connection(SAM, "facebook/sam2.1-hiera-tiny"), ...OVER_HTTP }];
    renderWithData(<Harness />);
    await chooseRun();
    await waitFor(() => expect(launchReason()).toBeNull());
    await userEvent.click(screen.getByTestId("propagation-launch"));
    expect((await screen.findByTestId("remote-consent")).textContent).toContain("sam2.1-hiera-tiny, at models.example.com");
    await userEvent.keyboard("{Escape}");
    expect(sent.filter((one) => one.method !== "GET")).toEqual([]);
    await userEvent.click(screen.getByTestId("propagation-launch"));
    await userEvent.click(await screen.findByTestId("remote-consent-agree"));
    await waitFor(() => expect(writes()).toHaveLength(1));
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
    expect(seedBox("occ-5").getAttribute("aria-checked")).toBe("true");
    await userEvent.click(screen.getByTestId("harness-step"));
    expect(within(screen.getByTestId("propagation-seed-occ-5")).getByRole("checkbox").getAttribute("aria-checked")).toBe("true");
    await waitFor(() => expect(launchReason()).toBeNull());
    await userEvent.click(screen.getByTestId("propagation-launch"));
    await waitFor(() => expect(writes()).toHaveLength(1));
    expect(writes()[0]!.body).toMatchObject({ direction: "backward", start: 2, end: 5, seeds: [{ occurrence_id: "occ-5", annotation_id: "ann-5" }] });
  });

  it("withholds the launch on the job's own declaration, not the frame's", async () => {
    renderWithData(<Harness propagationWithheld="This job is finished or its batch is not open for annotation." />);
    await chooseRun();
    expect(launchReason()).toBe("This job is finished or its batch is not open for annotation.");
    await userEvent.click(screen.getByTestId("propagation-launch"));
    expect(writes()).toEqual([]);
  });

  it("says nothing about an empty form until a launch is pressed, and then politely", async () => {
    renderWithData(<Harness jobAssets={new Map([...JOB_ASSETS].map(([id, one]) => [id, { ...one, progress: "pre_labeled" }]))} />);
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
  it("offers nothing to accept or reject when the run proposed nothing, only to dismiss it", async () => {
    world.run = sequenceRun("succeeded", { done: 1, total: 1, outcome: "completed", proposals: proposalSet([]) });
    renderWithData(<Harness initial={{ ...LAUNCHED, propagation: { ...LAUNCHED.propagation, open: true } }} />);
    expect((await screen.findByTestId("propagation-none")).textContent).toBe("The run proposed nothing over these frames.");
    expect(screen.getByTestId("propagation-status").textContent).toBe("Done — the run proposed nothing. Nothing was written.");
    expect(screen.queryByTestId("propagation-accept")).toBeNull();
    expect(screen.queryByTestId("propagation-reject-selected")).toBeNull();
    const dismiss = screen.getByTestId("propagation-discard");
    expect(dismiss.textContent).toBe("Dismiss");
    await userEvent.click(dismiss);
    expect(screen.queryByTestId("propagation-review")).toBeNull();
  });

  it("marks each proposal on its own cell, and a reached frame with none as a gap", async () => {
    await reviewing();
    await waitFor(() => expect(screen.getByTestId("track-cell-occ-2").dataset["mark"]).toBe("pending"));
    expect(screen.getByTestId("track-cell-occ-4").getAttribute("aria-label")).toContain("proposal pending");
    expect(screen.getByTestId("track-cell-occ-5").dataset["mark"]).toBe("keyframe");
    expect(screen.getByTestId("track-cell-occ-0").dataset["mark"]).toBeUndefined();
    expect(screen.getByTestId("propagation-origin-toggle").textContent).toContain("facebook/sam2.1-hiera-tiny");
    expect(screen.queryByTestId("propagation-invalidated")).toBeNull();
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
    expect(screen.getByTestId("propagation-proposal-p3-stale").textContent).toBe(EDITED);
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

  it("names each row's frame as the editor counts it and by its source position, and its keyframe alike", async () => {
    await reviewing();
    expect(screen.getByTestId("propagation-proposal-p3").textContent).toContain("Frame 4 · source 3");
    expect(screen.getByTestId("propagation-proposal-p3-source").textContent).toBe("from the keyframe on frame 2 · source 1");
    expect(screen.getByRole("button", { name: "Frame 4 · source 3" }).getAttribute("title")).toBe("Open frame 4 · source 3");
    expect(screen.getByLabelText("Source frames from")).toBeTruthy();
    expect(screen.getByTestId("propagation-provenance").textContent).toContain("3 proposals on 3 frames");
    expect(screen.queryByTestId("propagation-one-per-keyframe")).toBeNull();
  });

  it("draws a pending proposal over its own frame while its row is ticked or pointed at, and lets go on reject, accept and discard", async () => {
    await reviewing();
    const drawn = (): string => screen.getByTestId("harness-previews").textContent ?? "";
    const row = screen.getByTestId("propagation-proposal-p3");
    expect(drawn()).toBe("");
    await userEvent.click(screen.getByTestId("propagation-proposal-p2-select"));
    expect(drawn()).toBe("");
    await userEvent.hover(screen.getByTestId("propagation-proposal-p4"));
    expect(drawn()).toBe("");
    await userEvent.hover(row);
    expect(drawn()).toBe("p3*:bbox");
    await userEvent.unhover(row);
    expect(drawn()).toBe("");
    const focus = (id: string): void => act(() => (screen.getByTestId(`propagation-proposal-${id}-select`) as HTMLElement).focus());
    const elsewhere = (): void => act(() => screen.getByTestId("propagation-select-pending").focus());
    await userEvent.click(screen.getByTestId("propagation-proposal-p3-select"));
    expect(drawn()).toBe("p3*:bbox");
    await userEvent.unhover(row);
    expect(drawn()).toBe("p3*:bbox");
    elsewhere();
    expect(drawn()).toBe("p3:bbox");
    focus("p3");
    expect(drawn()).toBe("p3*:bbox");
    await userEvent.click(screen.getByTestId("propagation-proposal-p3-reject"));
    elsewhere();
    expect(drawn()).toBe("");
    await userEvent.click(screen.getByTestId("propagation-proposal-p3-restore"));
    await userEvent.click(screen.getByTestId("propagation-proposal-p3-select"));
    elsewhere();
    await waitFor(() => expect(drawn()).toBe("p3*:bbox"));
    await userEvent.unhover(screen.getByTestId("propagation-proposal-p3"));
    expect(drawn()).toBe("p3:bbox");
    world.accepted = new Set(["p2", "p3"]);
    await userEvent.click(screen.getByTestId("propagation-accept"));
    await screen.findByTestId("propagation-done");
    await waitFor(() => expect(drawn()).toBe(""));
    await userEvent.hover(screen.getByTestId("propagation-proposal-p3"));
    expect(drawn()).toBe("");
  });

  it("keeps a pointed-at and a ticked row drawn when the list remounts, as a step to the row's frame does", async () => {
    await reviewing();
    await userEvent.click(screen.getByTestId("propagation-proposal-p3-select"));
    await userEvent.hover(screen.getByTestId("propagation-proposal-p3"));
    expect(screen.getByTestId("harness-previews").textContent).toBe("p3*:bbox");
    // `fireEvent`, so no focus moves: the list goes while the pointer and focus are still on its row.
    fireEvent.click(screen.getByTestId("harness-close"));
    expect(screen.getByTestId("harness-previews").textContent).toBe("p3*:bbox");
    fireEvent.click(screen.getByTestId("harness-close"));
    await screen.findByTestId("propagation-list");
    expect(screen.getByTestId("harness-previews").textContent).toBe("p3*:bbox");
  });

  it("lets go of a row whose list remounted away from the pointer, at the pointer's next move", async () => {
    await reviewing();
    await userEvent.hover(screen.getByTestId("propagation-proposal-p3"));
    fireEvent.click(screen.getByTestId("harness-close"));
    fireEvent.click(screen.getByTestId("harness-close"));
    await screen.findByTestId("propagation-list");
    expect(screen.getByTestId("harness-previews").textContent).toBe("p3*:bbox");
    fireEvent.pointerMove(screen.getByTestId("propagation-counts"));
    expect(screen.getByTestId("harness-previews").textContent).toBe("");
  });

  it("draws the focused row again once another row is no longer pointed at", async () => {
    await reviewing();
    const drawn = (): string => screen.getByTestId("harness-previews").textContent ?? "";
    act(() => screen.getByTestId("propagation-proposal-p3-select").focus());
    expect(drawn()).toBe("p3*:bbox");
    await userEvent.hover(screen.getByTestId("propagation-proposal-p4"));
    expect(drawn()).toBe("");
    await userEvent.unhover(screen.getByTestId("propagation-proposal-p4"));
    expect(drawn()).toBe("p3*:bbox");
  });

  it("draws a mask proposal as a mask", async () => {
    world.run = sequenceRun("succeeded", {
      done: 1,
      total: 1,
      outcome: "completed",
      proposals: { ...proposalSet([3]), proposals: [{ ...proposal(3), geometry: MASK }] },
    });
    renderWithData(<Harness initial={LAUNCHED} />);
    await screen.findByTestId("propagation-list");
    await userEvent.click(screen.getByTestId("propagation-proposal-p3-select"));
    await waitFor(() => expect(screen.getByTestId("harness-previews").textContent).toBe("p3*:mask"));
  });

  it("leaves the session as it was when pointing changes nothing, so the page does not re-render", async () => {
    await reviewing();
    await userEvent.hover(screen.getByTestId("propagation-proposal-p3"));
    const pointed = sessions.length;
    fireEvent.pointerEnter(screen.getByTestId("propagation-proposal-p3"));
    fireEvent.pointerLeave(screen.getByTestId("propagation-proposal-p4"));
    fireEvent.pointerEnter(screen.getByTestId("propagation-proposal-p3"));
    expect(sessions.length).toBe(pointed);
    expect(screen.getByTestId("harness-previews").textContent).toBe("p3*:bbox");
  });

  it("forgets the run on Discard all without sending anything", async () => {
    await reviewing();
    await userEvent.hover(screen.getByTestId("propagation-proposal-p3"));
    expect(screen.getByTestId("harness-previews").textContent).toBe("p3*:bbox");
    const before = writes().length;
    await userEvent.click(screen.getByTestId("propagation-discard"));
    expect(screen.queryByTestId("propagation-review")).toBeNull();
    expect(writes()).toHaveLength(before);
    expect(screen.getByTestId("harness-previews").textContent).toBe("");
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
    expect(described("Keep Frame 4 · source 3, from the keyframe on frame 2 · source 1")).toBe(
      "from the keyframe on frame 2 · source 1 | Model score 0.62 of 1 — a raw model score, not a probability; it is not calibrated. | low for this run. Among the lowest quarter of this run's scores — relative to this run only, not a fixed threshold.",
    );
    expect(described("Keep Frame 5 · source 4, from the keyframe on frame 2 · source 1 · a nearer keyframe also answered")).toBe(
      "from the keyframe on frame 2 · source 1 · a nearer keyframe also answered | Model score 0.85 of 1 — a raw model score, not a probability; it is not calibrated.",
    );
    expect(described("Keep Frame 5 · source 4, from the keyframe on frame 2 · source 1")).toBe(
      `from the keyframe on frame 2 · source 1 | Model score 0.88 of 1 — a raw model score, not a probability; it is not calibrated. | ${EDITED}`,
    );
    expect(screen.getByRole("checkbox", { name: "Keep Frame 5 · source 4, from the keyframe on frame 2 · source 1", description: `from the keyframe on frame 2 · source 1 Model score 0.88 of 1 — a raw model score, not a probability; it is not calibrated. ${EDITED}` })).toBeTruthy();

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
    expect(screen.getByRole("checkbox", { name: "Keep Frame 4 · source 3, from the keyframe on frame 2 · source 1" }).className).toContain("focus-visible:*:data-[slot=checkbox-box]:ring-foreground");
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
    expect(screen.getByTestId("propagation-origin-details").closest("[inert]")).not.toBeNull();
    toggle.focus();
    await userEvent.keyboard("{Enter}");
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    const details = screen.getByTestId("propagation-origin-details");
    expect(details.closest("[inert]")).toBeNull();
    for (const fact of ["facebook/sam2.1-hiera-tiny", "rev", "facebook/sam2.1-hiera-tiny@rev", "transformers", "nearest_seed_v1", "Forward", "Source frames1–5", "KeyframeFrame 2 · source 1"]) {
      expect(details.textContent).toContain(fact);
    }
    await userEvent.keyboard(" ");
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(screen.getByTestId("propagation-origin-details").closest("[inert]")).not.toBeNull();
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
    expect(screen.getByTestId("propagation-preview-summary").textContent).toBe("Stores 1 label on frame 3 · source 2, all or none.");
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
    expect(said.className).not.toContain("sr-only");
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
    expect(screen.getByTestId("propagation-preview-summary").textContent).toBe("Stores 3 labels on source frames 2–4, all or none.");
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
    expect(preview.textContent).toBe("Accept is withheld: Frame 5 · source 4 holds two proposals — keep one.");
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
    expect(screen.getByTestId("propagation-preview-summary").textContent).toBe("Stores 2 labels on source frames 3–4, all or none.");
    await userEvent.click(screen.getByTestId("propagation-select-invert"));
    expect(screen.getByTestId("propagation-accept").textContent).toBe("Accept 1 selected");
    expect(screen.getByTestId("propagation-proposal-p2-select").getAttribute("data-state")).toBe("checked");
    await userEvent.click(screen.getByTestId("propagation-select-clear"));
    expect(screen.queryByTestId("propagation-preview")).toBeNull();
  });

  it("empties the frame range once an acceptance lands, so it never names frames with nothing left", async () => {
    await reviewing();
    await userEvent.type(screen.getByTestId("propagation-select-from"), "3");
    await userEvent.type(screen.getByTestId("propagation-select-to"), "4");
    await userEvent.click(screen.getByTestId("propagation-select-frames"));
    world.accepted = new Set(["p3", "p4"]);
    await userEvent.click(screen.getByTestId("propagation-accept"));
    await screen.findByTestId("propagation-done");
    await waitFor(() => expect(status("p3")).toBe("accepted"));
    expect((screen.getByTestId("propagation-select-from") as HTMLInputElement).value).toBe("");
    expect((screen.getByTestId("propagation-select-to") as HTMLInputElement).value).toBe("");
  });

  it("names what Invert selection does, and says on screen why it is withheld", async () => {
    await reviewing();
    const invert = screen.getByTestId("propagation-select-invert");
    expect(invert.textContent).toBe("Invert selection");
    expect(invert.getAttribute("aria-disabled")).toBeNull();
    expect(screen.queryByTestId("propagation-invert-why")).toBeNull();
    act(() => invert.focus());
    await waitFor(() => expect(document.getElementById(invert.getAttribute("aria-describedby") ?? "")?.textContent).toContain("It rejects nothing"));
    await userEvent.click(screen.getByTestId("propagation-select-pending"));
    await userEvent.click(screen.getByTestId("propagation-reject-selected"));
    expect(invert.getAttribute("aria-disabled")).toBe("true");
    const why = screen.getByTestId("propagation-invert-why");
    expect(invert.getAttribute("aria-describedby")).toBe(why.id);
    await userEvent.click(invert);
    expect(["p2", "p3", "p4"].map(status)).toEqual(["rejected", "rejected", "rejected"]);
  });

  it("does nothing on a press of Invert selection while it is withheld for an acceptance in flight", async () => {
    await reviewing();
    await userEvent.click(screen.getByTestId("propagation-proposal-p2-select"));
    let release = (): void => {};
    world.acceptGate = new Promise((resolve) => {
      release = resolve;
    });
    await userEvent.click(screen.getByTestId("propagation-accept"));
    const invert = screen.getByTestId("propagation-select-invert");
    expect(invert.getAttribute("data-reason")).toBe("Accepting…");
    await userEvent.click(invert);
    expect(["p2", "p3", "p4"].map((id) => screen.getByTestId(`propagation-proposal-${id}-select`).getAttribute("data-state"))).toEqual([
      "checked",
      "unchecked",
      "unchecked",
    ]);
    release();
    await screen.findByTestId("propagation-done");
    world.acceptGate = null;
  });

  it("keeps the frame range when a status moves under it or an acceptance is refused, and empties it only once one lands", async () => {
    await reviewing();
    const from = (): string => (screen.getByTestId("propagation-select-from") as HTMLInputElement).value;
    const to = (): string => (screen.getByTestId("propagation-select-to") as HTMLInputElement).value;
    await userEvent.type(screen.getByTestId("propagation-select-from"), "3");
    await userEvent.type(screen.getByTestId("propagation-select-to"), "4");
    world.accepted = new Set(["p2"]);
    await userEvent.click(screen.getByTestId("harness-reject-p3"));
    await waitFor(() => expect(status("p2")).toBe("accepted"));
    expect([from(), to()]).toEqual(["3", "4"]);
    await userEvent.click(screen.getByTestId("propagation-proposal-p4-select"));
    world.refuseAccept = { status: 409, body: { code: "PROPOSAL_STALE", message: "stale" } };
    await userEvent.click(screen.getByTestId("propagation-accept"));
    await screen.findByTestId("propagation-error");
    expect([from(), to()]).toEqual(["3", "4"]);
    expect((screen.getByTestId("propagation-select-to") as HTMLInputElement).value).toBe("4");
  });

  it("counts proposals on frames, and says why a frame two keyframes reach holds two", async () => {
    const alternative = { ...proposal(2), id: "p2b", rank: 1 };
    world.run = sequenceRun("succeeded", { done: 2, total: 2, outcome: "completed", proposals: { ...proposalSet([2, 3]), proposals: [proposal(2), alternative, proposal(3)] } });
    renderWithData(<Harness initial={LAUNCHED} />);
    await screen.findByTestId("propagation-list");
    expect(screen.getByTestId("propagation-spread").textContent).toContain("3 proposals on 2 frames");
    expect(screen.getByTestId("propagation-one-per-keyframe").textContent).toBe(ONE_PER_KEYFRAME);
    expect(screen.getByTestId("propagation-counts").textContent).toMatch(/^Proposals: 3 pending/);
  });

  it("says a refused stale acceptance stored nothing, then shows which selected proposal went stale and sends the rest", async () => {
    await reviewing();
    await userEvent.click(screen.getByTestId("propagation-select-pending"));
    world.stale = new Set(["p3"]);
    world.refuseAccept = { status: 409, body: { code: "PROPOSAL_STALE", message: "stale" } };
    await userEvent.click(screen.getByTestId("propagation-accept"));
    expect((await screen.findByTestId("propagation-error")).textContent).toContain("Nothing was stored.");
    await waitFor(() => expect(status("p3")).toBe("stale"));
    expect(screen.getByTestId("propagation-preview-stale").textContent).toBe("Frame 4 · source 3: stale — not sent; propagate again for it.");
    expect(screen.getByTestId("propagation-proposal-p3-stale").textContent).toBe(EDITED);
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
      "Frame 2 · source 1 already holds labels — each proposal is added beside them; nothing stored is changed.",
    );
    expect(screen.getByTestId("propagation-preview-unread")).toBeTruthy();
    await userEvent.click(screen.getByTestId("propagation-proposal-p1-select"));
    await userEvent.click(screen.getByTestId("propagation-proposal-p2-select"));
    await userEvent.click(screen.getByTestId("propagation-accept"));
    expect((await screen.findByTestId("propagation-done")).textContent).toBe("Nothing new was stored — it was already accepted.");
    world.reviewGate = null;
  });
});

const SEED_1: SeedCandidate = {
  key: seedKey("occ-1", "ann-1"),
  occurrenceId: "occ-1",
  annotationId: "ann-1",
  position: 1,
  assetId: "a1",
  labelClass: "car",
  geometry: "bbox",
  from: "track",
  unusable: null,
};

/** The run launched from keyframe 1, which the form still has chosen. */
const LAUNCHED_FROM_1: TrackRunSession = {
  ...LAUNCHED,
  propagation: {
    ...LAUNCHED.propagation,
    form: { ...LAUNCHED.propagation.form, seeds: new Map([[SEED_1.key, SEED_1]]) },
    runs: [{ id: RUN, sourceId: SOURCE }],
  },
};

const refreshes = () => writes().filter((one) => one.path.endsWith("/sequence-proposals/refresh"));
const deletes = () => sent.filter((one) => one.method === "DELETE");
async function correcting(
  initial: TrackRunSession = LAUNCHED_FROM_1,
  queryClient: QueryClient = harnessQueryClient(),
  harness: { propagationWithheld?: string | null; history?: boolean } = {},
): Promise<QueryClient> {
  world.run = sequenceRun("succeeded", { done: 3, total: 3, outcome: "completed", proposals: proposalSet([2, 3, 4]) });
  world.stale = new Set(["p3"]);
  renderWithData(<Harness initial={initial} {...harness} />, { queryClient });
  await screen.findByTestId("propagation-list");
  await waitFor(() => expect(status("p3")).toBe("stale"));
  return queryClient;
}

describe("after a correction", () => {
  it("counts the invalidated suggestions with their frames and the review's reasons, in words, and writes nothing", async () => {
    world.reasons.set("p2", ["seed_edited", "schema_changed"]);
    world.reasons.set("p3", ["seed_edited", "a_reason_from_a_newer_server"]);
    world.run = sequenceRun("succeeded", { done: 3, total: 3, outcome: "completed", proposals: proposalSet([2, 3, 4]) });
    world.stale = new Set(["p2", "p3"]);
    renderWithData(<Harness initial={LAUNCHED_FROM_1} />);
    expect((await screen.findByTestId("propagation-invalidated-count")).textContent).toBe("2 suggestions invalidated — source frames 2–3.");
    expect(within(screen.getByTestId("propagation-invalidated-reasons")).getAllByRole("listitem").map((one) => one.textContent)).toEqual([
      "A keyframe was edited since the run.",
      "The batch now pins another schema version.",
      "Something the run relied on changed.",
    ]);
    expect(screen.getByTestId("propagation-proposal-p2-stale").textContent).toBe(
      "Stale: a keyframe was edited since the run; the batch now pins another schema version.",
    );
    expect(screen.getByTestId("propagation-proposal-p3-stale").textContent).toBe("Stale: a keyframe was edited since the run; something the run relied on changed.");
    expect(screen.getByRole("group", { name: "Invalidated suggestions" })).toBeTruthy();
    expect(screen.getByTestId("propagation-refresh-note").textContent).toContain(REFRESH_NOTE);
    expect(refreshes()).toEqual([]);
  });

  it("repropagates only when asked, then carries the selection and the rejections to the refreshed suggestions", async () => {
    const queryClient = await correcting();
    await userEvent.click(screen.getByTestId("propagation-proposal-p2-select"));
    await userEvent.click(screen.getByTestId("propagation-proposal-p4-reject"));
    expect(refreshes()).toEqual([]);
    await userEvent.click(screen.getByTestId("propagation-repropagate"));
    await waitFor(() => expect(refreshes()).toHaveLength(1));
    expect(refreshes()[0]!.body).toEqual({ origin: ORIGIN, proposals: [proposal(2), proposal(3), proposal(4)], seeds: [{ occurrence_id: "occ-1", annotation_id: "ann-1" }] });
    afterSave("/sequence-proposals/refresh");
    expect((await screen.findByTestId("propagation-refresh-status")).textContent).toBe("Repropagating the affected frames — 0 of 2 frames answered…");
    await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId("propagation-refresh-cancel")));
    expect(screen.getByTestId("propagation-accept").getAttribute("data-reason")).toBe(REFRESHING);

    const refreshed = { ...proposalSet([2, 3, 4]), proposals: [2, 3, 4].map((at) => ({ ...proposal(at), id: `q${at}` })) };
    world.refreshRun = sequenceRun("succeeded", {
      id: REFRESH,
      done: 1,
      total: 1,
      outcome: "completed",
      proposals: refreshed,
      refresh: { affected: ["occ-3"], carried: [{ old_id: "p2", new_id: "q2" }, { old_id: "p4", new_id: "q4" }], superseded: ["p3"] },
    });
    await queryClient.invalidateQueries({ queryKey: ["sequence-runs"] });
    expect((await screen.findByTestId("propagation-done")).textContent).toBe(
      "Repropagated frame 4 · source 3 — 1 new suggestion · 2 kept as they were · 1 replaced. Nothing is stored until you accept.",
    );
    await waitFor(() => expect(status("q3")).toBe("pending"));
    expect(screen.queryByTestId("propagation-proposal-p2")).toBeNull();
    expect(screen.getByTestId("propagation-proposal-q2-select").getAttribute("aria-checked")).toBe("true");
    expect(status("q4")).toBe("rejected");
    await waitFor(() => expect(reviews().at(-1)?.rejected).toEqual(["q4"]));
    expect(screen.queryByTestId("propagation-invalidated")).toBeNull();
    expect(writes().filter((one) => one.path.endsWith("/accept"))).toEqual([]);
  });

  it("asks before a repropagation sends frames over HTTP, and refuses one whose connection is gone", async () => {
    world.connections = world.connections.map((one) => ({ ...one, ...OVER_HTTP }));
    const queryClient = await correcting();
    await userEvent.click(screen.getByTestId("propagation-repropagate"));
    await userEvent.click(await screen.findByTestId("remote-consent-decline"));
    expect(refreshes()).toEqual([]);
    world.connections = [];
    await queryClient.invalidateQueries({ queryKey: inferenceKeys.connections() });
    await waitFor(async () => {
      await userEvent.click(screen.getByTestId("propagation-repropagate"));
      expect(screen.getByTestId("propagation-error").textContent).toBe(REFRESH_NO_CONNECTION);
    });
    expect(refreshes()).toEqual([]);
  });

  it("names an edited accepted label's rule, sends only the run's seeds, and takes the answer that made it a keyframe", async () => {
    const queryClient = harnessQueryClient();
    await reviewing(queryClient);
    await userEvent.click(screen.getByTestId("propagation-proposal-p2-select"));
    await userEvent.click(screen.getByTestId("propagation-accept"));
    await waitFor(() => expect(status("p2")).toBe("accepted"));
    world.reasons = new Map([["p3", ["overtaken"]], ["p4", ["overtaken"]]]);
    world.stale = new Set(["p3", "p4"]);
    await queryClient.invalidateQueries({ queryKey: ["jobs", JOB, "sequence-review"] });
    await waitFor(() => expect(status("p4")).toBe("stale"));
    expect(screen.getByTestId("propagation-refresh-note").textContent).toContain(REFRESH_NOTE);

    await userEvent.click(screen.getByTestId("propagation-repropagate"));
    await waitFor(() => expect(refreshes()).toHaveLength(1));
    expect((refreshes()[0]!.body as { seeds: unknown }).seeds).toEqual([{ occurrence_id: "occ-1", annotation_id: "ann-1" }]);

    const corrected = { ...ORIGIN.seeds[0]!, occurrence_id: "occ-2", position: 2, asset_id: "a2", annotation_id: "p2", revision: "r2" };
    world.stale = new Set();
    world.refreshRun = sequenceRun("succeeded", {
      id: REFRESH,
      outcome: "completed",
      proposals: { ...proposalSet([3, 4]), origin: { ...ORIGIN, seeds: [...ORIGIN.seeds, corrected] }, proposals: [3, 4].map((at) => ({ ...proposal(at), id: `q${at}`, seed_annotation_id: "p2", seed_occurrence_id: "occ-2" })) },
      refresh: { affected: ["occ-3", "occ-4"], carried: [], superseded: ["p3", "p4"] },
    });
    await queryClient.invalidateQueries({ queryKey: ["sequence-runs"] });
    expect((await screen.findByTestId("propagation-done")).textContent).toContain("Repropagated source frames 3–4 — 2 new suggestions");
    await waitFor(() => expect(status("q3")).toBe("pending"));
    expect(screen.queryByTestId("propagation-proposal-p3")).toBeNull();
    expect(screen.queryByTestId("propagation-invalidated")).toBeNull();

    world.stale = new Set(["q4"]);
    await queryClient.invalidateQueries({ queryKey: ["jobs", JOB, "sequence-review"] });
    expect((await screen.findByTestId("propagation-refresh-note")).textContent).toContain("From the run's keyframes on frame 2 · source 1, frame 3 · source 2 as they are now");
  });

  it("cancels a repropagation and keeps the suggestions shown", async () => {
    await correcting();
    await userEvent.click(screen.getByTestId("propagation-repropagate"));
    await userEvent.click(await screen.findByTestId("propagation-refresh-cancel"));
    await waitFor(() => expect(writes().some((one) => one.path === `/background-jobs/${REFRESH}/cancel`)).toBe(true));
    expect((await screen.findByTestId("propagation-done")).textContent).toBe(
      "Repropagation cancelled — the suggestions shown are kept as they were. Nothing was written.",
    );
    expect(status("p3")).toBe("stale");
    expect(screen.getByTestId("propagation-repropagate")).toBeTruthy();
  });

  it("keeps the suggestions shown when a keyframe changed again while it ran, and says so", async () => {
    const queryClient = await correcting();
    await userEvent.click(screen.getByTestId("propagation-repropagate"));
    await screen.findByTestId("propagation-refresh-status");
    world.refreshRun = sequenceRun("failed", { id: REFRESH, error_code: "PROPOSAL_STALE" });
    await queryClient.invalidateQueries({ queryKey: ["sequence-runs"] });
    expect((await screen.findByTestId("propagation-error")).textContent).toBe(REFRESH_STALE);
    expect(status("p2")).toBe("pending");
  });

  it("lets go of a repropagation it cannot read, keeps the suggestions and gives Accept back", async () => {
    await correcting();
    world.refreshLost = true;
    await userEvent.click(screen.getByTestId("propagation-repropagate"));
    expect((await screen.findByTestId("propagation-error")).textContent).toMatch(
      /^The repropagation could not be read — the suggestions shown are kept; it may still be running in Propagation jobs\./,
    );
    expect(screen.queryByTestId("propagation-refresh-status")).toBeNull();
    expect(status("p3")).toBe("stale");
    expect(screen.getByTestId("propagation-accept").getAttribute("data-reason")).not.toBe(REFRESHING);
  });

  it("forgets a repropagation still running when the run is discarded", async () => {
    const queryClient = await correcting();
    await userEvent.click(screen.getByTestId("propagation-repropagate"));
    await screen.findByTestId("propagation-refresh-status");
    await userEvent.click(screen.getByTestId("propagation-discard"));
    world.refreshRun = sequenceRun("succeeded", { id: REFRESH, outcome: "completed", proposals: proposalSet([2]), refresh: { affected: [], carried: [], superseded: [] } });
    await queryClient.invalidateQueries({ queryKey: ["sequence-runs"] });
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(screen.queryByTestId("propagation-review")).toBeNull();
    expect(screen.queryByTestId("propagation-done")).toBeNull();
    expect(screen.queryByTestId("propagation-error")).toBeNull();
  });

  it("never lets a repropagation pressed before another run was launched replace that run's suggestions", async () => {
    const queryClient = await correcting(LAUNCHED_FROM_1, harnessQueryClient(), { history: true });
    world.deferredSaves = [];
    await userEvent.click(screen.getByTestId("propagation-repropagate"));
    await userEvent.click(screen.getByTestId("harness-launch-another"));
    world.deferredSaves.splice(0).forEach((then) => then());
    await waitFor(() => expect(refreshes()).toHaveLength(1));
    await waitFor(() => expect(status("n3")).toBe("pending"));
    await userEvent.click(screen.getByTestId("propagation-proposal-n2-select"));
    world.refreshRun = sequenceRun("succeeded", {
      id: REFRESH,
      outcome: "completed",
      proposals: { ...proposalSet([3]), proposals: [{ ...proposal(3), id: "q3" }] },
      refresh: { affected: ["occ-3"], carried: [], superseded: ["p3"] },
    });
    await queryClient.invalidateQueries({ queryKey: ["sequence-runs"] });
    expect((await screen.findByTestId("propagation-error")).textContent).toBe(REFRESH_OVERTAKEN);
    expect(screen.queryByTestId("propagation-proposal-q3")).toBeNull();
    expect(status("n3")).toBe("pending");
    expect(screen.getByTestId("propagation-proposal-n2-select").getAttribute("aria-checked")).toBe("true");
  });

  it("forgets a repropagation running when another run is launched, so the new run's review is not held by it", async () => {
    const queryClient = await correcting(LAUNCHED_FROM_1, harnessQueryClient(), { history: true });
    await userEvent.click(screen.getByTestId("propagation-repropagate"));
    await screen.findByTestId("propagation-refresh-status");
    await userEvent.click(screen.getByTestId("harness-launch-another"));
    await waitFor(() => expect(status("n3")).toBe("pending"));
    expect(screen.queryByTestId("propagation-refresh-status")).toBeNull();
    expect(screen.getByTestId("propagation-accept").getAttribute("data-reason")).not.toBe(REFRESHING);
    world.refreshRun = sequenceRun("succeeded", {
      id: REFRESH,
      outcome: "completed",
      proposals: { ...proposalSet([3]), proposals: [{ ...proposal(3), id: "q3" }] },
      refresh: { affected: ["occ-3"], carried: [], superseded: ["p3"] },
    });
    await queryClient.invalidateQueries({ queryKey: ["sequence-runs"] });
    expect(screen.queryByTestId("propagation-proposal-q3")).toBeNull();
    expect(status("n3")).toBe("pending");
  });

  it("shows nothing from a repropagation pressed before the run was discarded", async () => {
    const queryClient = await correcting(LAUNCHED_FROM_1, harnessQueryClient(), { history: true });
    world.deferredSaves = [];
    await userEvent.click(screen.getByTestId("propagation-repropagate"));
    await userEvent.click(screen.getByTestId("harness-discard"));
    world.deferredSaves.splice(0).forEach((then) => then());
    await waitFor(() => expect(refreshes()).toHaveLength(1));
    world.refreshRun = sequenceRun("succeeded", { id: REFRESH, outcome: "completed", proposals: proposalSet([3]), refresh: { affected: ["occ-3"], carried: [], superseded: [] } });
    await queryClient.invalidateQueries({ queryKey: ["sequence-runs"] });
    expect((await screen.findByTestId("propagation-error")).textContent).toBe(REFRESH_OVERTAKEN);
    expect(screen.queryByTestId("propagation-review")).toBeNull();
  });

  it("says a refused repropagation in words and changes nothing", async () => {
    world.refuseRefresh = { status: 409, body: { code: "PROPOSAL_STALE", message: "stale" } };
    await correcting();
    await userEvent.click(screen.getByTestId("propagation-repropagate"));
    expect((await screen.findByTestId("propagation-error")).textContent).toBe(`Nothing was repropagated. ${PROPAGATION_PROSE["PROPOSAL_STALE"]}`);
    expect(status("p3")).toBe("stale");
  });

  it("sends the run's own keyframes, never a keyframe of another object ticked in the form, and says which", async () => {
    const another: SeedCandidate = { ...SEED_1, key: seedKey("occ-5", "ann-5"), occurrenceId: "occ-5", annotationId: "ann-5", position: 5, assetId: "a5", from: "selection" };
    await correcting({ ...LAUNCHED, propagation: { ...LAUNCHED.propagation, form: { ...LAUNCHED.propagation.form, seeds: new Map([[another.key, another]]) } } });
    expect(screen.getByTestId("propagation-refresh-note").textContent).toContain(REFRESH_NOTE);
    await userEvent.click(screen.getByTestId("propagation-repropagate"));
    await waitFor(() => expect(refreshes()).toHaveLength(1));
    expect((refreshes()[0]!.body as { seeds: unknown }).seeds).toEqual([{ occurrence_id: "occ-1", annotation_id: "ann-1" }]);
  });

  it("withholds Repropagate when the schema or the model moved, and says to propose again", async () => {
    world.reasons.set("p3", ["seed_edited", "model_changed"]);
    await correcting();
    const button = screen.getByTestId("propagation-repropagate");
    expect(button.getAttribute("data-reason")).toBe(REFRESH_PROPOSE_AGAIN);
    await userEvent.click(button);
    expect(refreshes()).toEqual([]);
  });

  it("withholds Repropagate on the job's own declaration", async () => {
    await correcting(LAUNCHED_FROM_1, harnessQueryClient(), { propagationWithheld: "This job is finished or its batch is not open for annotation." });
    expect(screen.getByTestId("propagation-repropagate").getAttribute("data-reason")).toBe("This job is finished or its batch is not open for annotation.");
  });
});

describe("the sequence's propagation jobs", () => {
  const job = (id: string, type: string, state: string, result: Record<string, unknown> = {}) => ({ ...QUEUED, id, type, state, result, processed: 1, total: 3 });

  it("lists this job's propagation and repropagation jobs with their state, and cancels an active one", async () => {
    world.jobs = [
      job(RUN, "annotation.sequence_proposal", "running"),
      job("settled", "annotation.sequence_refresh", "cancelled", { sequence_refresh: { refresh: { proposals: { origin: ORIGIN } } } }),
      job("another-job", "annotation.sequence_proposal", "succeeded", { sequence_proposals: { proposals: { origin: { ...ORIGIN, job_id: "other" } } } }),
      job("an-ingest", "ingest", "running"),
    ];
    renderWithData(<Harness initial={LAUNCHED_FROM_1} />);
    const list = await screen.findByRole("region", { name: "Propagation jobs" });
    expect(within(list).getAllByRole("listitem").map((one) => one.textContent)).toEqual(["Propagation · running — 1 of 3 framesCancel", "Repropagation · cancelled"]);
    await userEvent.click(within(list).getByRole("button", { name: "Cancel the propagation" }));
    await waitFor(() => expect(writes().some((one) => one.path === `/background-jobs/${RUN}/cancel`)).toBe(true));
    await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId(`propagation-job-${RUN}`)));
    expect(within(list).queryByRole("button", { name: "Cancel the propagation" })).toBeNull();
  });

  it("reads the list once and polls it only while a run this page started is active", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      world.jobs = [job("someone-elses", "annotation.sequence_proposal", "running")];
      renderWithData(<Harness initial={LAUNCHED_FROM_1} />);
      await waitFor(() => expect(sent.filter((one) => one.path === "/background-jobs")).toHaveLength(1));
      await vi.advanceTimersByTimeAsync(10_000);
      expect(sent.filter((one) => one.path === "/background-jobs")).toHaveLength(1);
    } finally {
      vi.useRealTimers();
    }
  });

  it("hides the list when the sequence has no such job", async () => {
    renderWithData(<Harness initial={LAUNCHED_FROM_1} />);
    await waitFor(() => expect(sent.some((one) => one.path === "/background-jobs")).toBe(true));
    expect(screen.queryByTestId("propagation-jobs")).toBeNull();
  });

  it("says when the list cannot be read", async () => {
    world.jobs = null;
    renderWithData(<Harness initial={LAUNCHED_FROM_1} />);
    expect((await screen.findByTestId("propagation-jobs-failed")).textContent).toContain("cannot be read right now");
  });
});

describe("undoing an accept", () => {
  async function accepted(extra: { historyWithheld?: string | null; scope?: HistoryScope } = {}): Promise<void> {
    world.writesLabels = true;
    world.run = sequenceRun("succeeded", { done: 3, total: 3, outcome: "completed", proposals: proposalSet([2, 3, 4]) });
    renderWithData(<Harness initial={LAUNCHED} history {...extra} />);
    await screen.findByTestId("propagation-list");
    await userEvent.click(screen.getByTestId("propagation-select-pending"));
    await userEvent.click(screen.getByTestId("propagation-accept"));
    expect((await screen.findByTestId("propagation-done")).textContent).toBe("Stored 3 labels.");
  }

  it("removes exactly the labels the accept stored through the delete path, after a save, and a redo stores them again", async () => {
    await accepted();
    expect(screen.getByTestId("propagation-undo-what").textContent).toBe("Removes the 3 labels on source frames 2–4 the last accept stored.");
    expect(screen.getByTestId("harness-key-binds").textContent).toBe("undo");
    world.labels.set("unrelated", { ...stored(proposal(3)), id: "unrelated" });
    sent.length = 0;
    await userEvent.click(screen.getByTestId("propagation-undo-accept"));
    expect((await screen.findByTestId("propagation-done")).textContent).toBe("Accept undone — removed 3 labels on source frames 2–4. Redo stores them again.");
    expect(deletes()).toHaveLength(1);
    expect(sent.find((one) => one.method === "DELETE")!.path).toBe(`/jobs/${JOB}/annotations`);
    expect([...world.labels.keys()]).toEqual(["unrelated"]);
    const reads = sent.filter((one) => one.method === "GET" && one.path.endsWith("/annotations")).map((one) => one.path);
    expect(reads.sort()).toEqual(["a2", "a3", "a4"].map((asset) => `/jobs/${JOB}/assets/${asset}/annotations`));
    expect(sent.findIndex((one) => one.method === "SAVE")).toBeLessThan(sent.findIndex((one) => one.method === "DELETE"));
    expect(forget).toHaveBeenLastCalledWith(["p2", "p3", "p4"]);
    await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId("propagation-redo-accept")));
    expect(screen.getByTestId("propagation-redo-accept").textContent).toContain("⇧");
    expect(screen.queryByTestId("propagation-undo-accept")).toBeNull();
    expect(screen.getByTestId("harness-key-binds").textContent).toBe("redo");

    await userEvent.click(screen.getByTestId("propagation-redo-accept"));
    expect((await screen.findByTestId("propagation-done")).textContent).toBe("Accept redone — Stored 3 labels.");
    const accepts = writes().filter((one) => one.path.endsWith("/accept"));
    expect(accepts.at(-1)!.body).toEqual({ origin: ORIGIN, proposals: [proposal(2), proposal(3), proposal(4)] });
    expect([...world.labels.keys()].sort()).toEqual(["p2", "p3", "p4", "unrelated"]);
    await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId("propagation-undo-accept")));
  });

  it("refuses the whole undo when one accepted label was edited since, and removes nothing", async () => {
    await accepted();
    world.labels.set("p3", { ...world.labels.get("p3")!, geometry: { type: "bbox", x: 12, y: 10, width: 20, height: 20 } });
    await userEvent.click(screen.getByTestId("propagation-undo-accept"));
    expect((await screen.findByTestId("propagation-error")).textContent).toBe(
      "Undo refused — The label on frame 4 · source 3 was edited since the accept — nothing was removed, so the correction stays.",
    );
    expect(deletes()).toEqual([]);
    expect([...world.labels.keys()].sort()).toEqual(["p2", "p3", "p4"]);
    expect(screen.getByTestId("propagation-undo-accept")).toBeTruthy();
  });

  it("refuses the undo, and removes nothing, when a frame is edited while it runs, and the edit then covers the step", async () => {
    await accepted();
    world.deferredSaves = [];
    await userEvent.click(screen.getByTestId("propagation-undo-accept"));
    expect(screen.getByTestId("harness-key-binds").textContent).toBe("");
    await userEvent.click(screen.getByTestId("harness-frame-edit"));
    world.deferredSaves.splice(0).forEach((then) => then());
    expect((await screen.findByTestId("propagation-error")).textContent).toBe(`Undo refused — ${EDITED_DURING}`);
    expect(deletes()).toEqual([]);
    expect(forget).not.toHaveBeenCalled();
    expect([...world.labels.keys()].sort()).toEqual(["p2", "p3", "p4"]);
    expect(screen.getByTestId("propagation-undo-accept")).toBeTruthy();
    expect(screen.getByTestId("harness-key-binds").textContent).toBe("");
  });

  it("refuses the undo, and removes nothing, when the frame is left before the labels are removed", async () => {
    await accepted();
    world.deferredSaves = [];
    await userEvent.click(screen.getByTestId("propagation-undo-accept"));
    await userEvent.click(screen.getByTestId("harness-leave"));
    world.deferredSaves.splice(0).forEach((then) => then());
    expect((await screen.findByTestId("propagation-error")).textContent).toBe(`Undo refused — ${EDITED_DURING}`);
    expect(deletes()).toEqual([]);
    expect([...world.labels.keys()].sort()).toEqual(["p2", "p3", "p4"]);
  });

  it("sends one undo for two presses in the same moment", async () => {
    await accepted();
    world.deferredSaves = [];
    const before = saveThen.mock.calls.length;
    await userEvent.click(screen.getByTestId("harness-key-undo-twice"));
    expect(saveThen.mock.calls.length).toBe(before + 1);
    world.deferredSaves.splice(0).forEach((then) => then());
    await waitFor(() => expect(deletes()).toHaveLength(1));
  });

  it("reads back at most four frames at once", async () => {
    world.writesLabels = true;
    world.run = sequenceRun("succeeded", { done: 5, total: 5, outcome: "completed", proposals: proposalSet([0, 1, 2, 3, 4]) });
    renderWithData(<Harness initial={LAUNCHED} history />);
    await screen.findByTestId("propagation-list");
    await userEvent.click(screen.getByTestId("propagation-select-pending"));
    await userEvent.click(screen.getByTestId("propagation-accept"));
    expect((await screen.findByTestId("propagation-done")).textContent).toBe("Stored 5 labels.");
    let open = 0;
    let most = 0;
    const fetching = globalThis.fetch;
    vi.stubGlobal("fetch", async (request: Request) => {
      const read = request.method === "GET" && /\/assets\/[^/]+\/annotations$/.test(new URL(request.url).pathname);
      if (read) {
        open += 1;
        most = Math.max(most, open);
        await new Promise((resolve) => setTimeout(resolve, 5));
      }
      try {
        return await fetching(request);
      } finally {
        if (read) open -= 1;
      }
    });
    await userEvent.click(screen.getByTestId("propagation-undo-accept"));
    expect((await screen.findByTestId("propagation-done")).textContent).toMatch(/^Accept undone — removed \d labels/);
    expect(most).toBe(4);
  });

  it("holds Repropagate back while an undo is out", async () => {
    world.stale = new Set(["p4"]);
    world.writesLabels = true;
    world.run = sequenceRun("succeeded", { done: 3, total: 3, outcome: "completed", proposals: proposalSet([2, 3, 4]) });
    renderWithData(<Harness initial={LAUNCHED_FROM_1} history />);
    await screen.findByTestId("propagation-list");
    await userEvent.click(screen.getByTestId("propagation-select-pending"));
    await userEvent.click(screen.getByTestId("propagation-accept"));
    expect((await screen.findByTestId("propagation-done")).textContent).toBe("Stored 2 labels.");
    expect(screen.getByTestId("propagation-repropagate").getAttribute("data-reason")).toBeNull();
    world.deferredSaves = [];
    await userEvent.click(screen.getByTestId("propagation-undo-accept"));
    expect(screen.getByTestId("propagation-repropagate").getAttribute("data-reason")).toBe(REFRESH_HISTORY_PENDING);
    world.deferredSaves.splice(0).forEach((then) => then());
    await screen.findByTestId("propagation-redo-accept");
    expect(screen.getByTestId("propagation-repropagate").getAttribute("data-reason")).not.toBe(REFRESH_HISTORY_PENDING);
  });

  it("offers no undo of an accept made on another sequence, by button or key", async () => {
    await accepted({ scope: { jobId: JOB, sourceIds: ["another-source"] } });
    expect(screen.queryByTestId("propagation-undo-accept")).toBeNull();
    expect(screen.getByTestId("harness-key-binds").textContent).toBe("");
    sent.length = 0;
    await userEvent.click(screen.getByTestId("harness-key-undo"));
    expect(sent.filter((one) => one.method !== "GET")).toEqual([]);
    expect(screen.getByTestId("harness-key-notice").textContent).toBe("");
  });

  it("keeps the second press of the key on the undo in flight, so it never steps the frame's history", async () => {
    await accepted();
    world.deferredSaves = [];
    const saveCallsBeforeUndo = saveThen.mock.calls.length;
    await userEvent.click(screen.getByTestId("harness-key-undo"));
    await userEvent.click(screen.getByTestId("harness-key-undo"));
    world.deferredSaves.splice(0).forEach((then) => then());
    expect((await screen.findByTestId("harness-key-notice")).textContent).toMatch(/^Accept undone/);
    await waitFor(() => expect(deletes()).toHaveLength(1));
    expect(saveThen.mock.calls.length).toBe(saveCallsBeforeUndo + 1);
  });

  it("says a refused delete in words and keeps the step", async () => {
    await accepted();
    world.refuseDelete = { status: 409, body: { code: "BATCH_NOT_IN_ANNOTATION", message: "closed" } };
    await userEvent.click(screen.getByTestId("propagation-undo-accept"));
    expect((await screen.findByTestId("propagation-error")).textContent).toMatch(/^Undo refused — nothing was removed\. /);
    expect([...world.labels.keys()].sort()).toEqual(["p2", "p3", "p4"]);
    expect(screen.getByTestId("propagation-undo-accept")).toBeTruthy();
  });

  it("draws nothing of an accept undone or redone by the keys with the list closed, though its proposals were ticked again", async () => {
    await accepted();
    const drawn = (): string => screen.getByTestId("harness-previews").textContent ?? "";
    await userEvent.click(screen.getByTestId("harness-key-undo"));
    await screen.findByTestId("propagation-redo-accept");
    expect(drawn()).toBe("");
    await waitFor(() => expect(screen.getByTestId("propagation-proposal-p3").dataset["status"]).toBe("pending"));
    await userEvent.click(screen.getByTestId("propagation-proposal-p3-select"));
    act(() => screen.getByTestId("propagation-select-clear").focus());
    fireEvent.pointerMove(document.body);
    expect(drawn()).toBe("p3:bbox");
    fireEvent.click(screen.getByTestId("harness-close"));
    fireEvent.click(screen.getByTestId("harness-key-redo"));
    await waitFor(() => expect(screen.getByTestId("harness-key-notice").textContent).toContain("Accept redone"));
    expect(drawn()).toBe("");
    fireEvent.click(screen.getByTestId("harness-key-undo"));
    await waitFor(() => expect(screen.getByTestId("harness-key-notice").textContent).toContain("Accept undone"));
    expect(drawn()).toBe("");
  });

  it("says a redo refused as stale and stores nothing", async () => {
    await accepted();
    await userEvent.click(screen.getByTestId("propagation-undo-accept"));
    await screen.findByTestId("propagation-redo-accept");
    world.refuseAccept = { status: 409, body: { code: "PROPOSAL_STALE", message: "stale" } };
    await userEvent.click(screen.getByTestId("propagation-redo-accept"));
    expect((await screen.findByTestId("propagation-error")).textContent).toBe(`Redo refused — nothing was stored. ${PROPAGATION_PROSE["PROPOSAL_STALE"]}`);
    expect([...world.labels.keys()]).toEqual([]);
  });

  it("answers the keys' undo where the keys were pressed, and refuses it with the job's reason while writes are closed", async () => {
    await accepted();
    await userEvent.click(screen.getByTestId("harness-key-undo"));
    await waitFor(() => expect(screen.getByTestId("harness-key-notice").textContent).toBe("Accept undone — removed 3 labels on source frames 2–4. Redo stores them again."));
    expect(screen.getByTestId("propagation-done").textContent).toBe("Stored 3 labels.");
    await userEvent.click(screen.getByTestId("harness-key-redo"));
    await waitFor(() => expect(screen.getByTestId("harness-key-notice").textContent).toBe("Accept redone — Stored 3 labels."));
  });

  it("withholds Undo accept, and refuses the keys, while the job takes no writes", async () => {
    const reason = "This job is finished or its batch is not open for annotation.";
    await accepted({ historyWithheld: reason });
    expect(screen.getByTestId("propagation-undo-accept").getAttribute("data-reason")).toBe(reason);
    expect(screen.getByTestId("harness-key-binds").textContent).toBe("");
    sent.length = 0;
    await userEvent.click(screen.getByTestId("harness-key-undo"));
    expect(screen.getByTestId("harness-key-notice").textContent).toBe(`Undo refused — nothing was removed. ${reason}`);
    expect(sent.filter((one) => one.method !== "GET")).toEqual([]);
  });
});

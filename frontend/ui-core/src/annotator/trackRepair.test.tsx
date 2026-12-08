/**
 * Correcting a track from the frame on screen: split, merge, reset from here,
 * each asked first and judged by the kernel, through the hooks' own requests.
 */

import { screen, waitFor } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { REFUSAL_PROSE } from "../data/refusals";
import { renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { TrackRepair, type TrackRepairProps } from "./TrackRepair";
import type { TimelineAsset } from "./trackTimelineModel";
import type { Track } from "./trackQueries";

const JOB = "33333333-3333-4333-8333-333333333333";
const SOURCE = "source";

function observation(position: number, assetId = `a${position}`) {
  return { occurrence_id: `occ-${position}`, position, asset_id: assetId, annotation_id: `ann-${position}`, timestamp: null };
}

function track(id: string, positions: number[]): Track {
  return { id, source_id: SOURCE, label_class: "car", external_id: null, observations: positions.map((one) => observation(one)) };
}

const FOLLOWED = track("track-1", [1, 2, 3, 4, 5]);
const OTHER = track("track-2", [7, 8]);
const JOB_ASSETS = new Map<string, TimelineAsset>([
  ["a1", { index: 0, locked: null, progress: null }],
  ["a2", { index: 1, locked: null, progress: null }],
  ["a3", { index: 2, locked: "accepted, not writable here", progress: "accepted" }],
  ["a4", { index: 3, locked: null, progress: null }],
]);

let refuse: { status: number; body: { code: string; message: string } } | null;
let refuseDeleteOf: string | null;
const sent: { method: string; path: string; body: unknown }[] = [];

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

beforeEach(() => {
  refuse = null;
  refuseDeleteOf = null;
  sent.length = 0;
  stubResizeObserver();
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    const text = request.method === "GET" ? "" : await request.text();
    sent.push({ method: request.method, path, body: text === "" ? null : (JSON.parse(text) as unknown) });
    if (request.method === "GET") return json({ items: [], total: 0 });
    if (refuse !== null) return json(refuse.body, refuse.status);
    if (path.endsWith("/split")) return json({ kept: track("track-1", [1]), created: track("track-9", [2, 3, 4, 5]) });
    if (path.endsWith("/merge")) return json(track("track-1", [1, 2, 3, 4, 5, 7, 8]));
    if (request.method === "DELETE") {
      if (refuseDeleteOf !== null && path.endsWith(refuseDeleteOf)) return json({ code: "ASSET_NOT_WRITABLE", message: "settled" }, 409);
      return new Response(null, { status: 204 });
    }
    return json({ code: "NOT_FOUND", message: path }, 404);
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function writes(): { method: string; path: string; body: unknown }[] {
  return sent.filter((one) => one.method !== "GET");
}

function mount(overrides: Partial<TrackRepairProps> = {}) {
  const props: TrackRepairProps = {
    jobId: JOB,
    batchId: "batch",
    track: FOLLOWED,
    siblings: [OTHER],
    label: (one) => (one.id === "track-1" ? "car #1" : "car #2"),
    here: { id: "occ-2", source_id: SOURCE, position: 2, timestamp: null, asset_id: "a2" },
    jobAssets: JOB_ASSETS,
    withheld: null,
    onFocus: vi.fn(),
    onOutcome: vi.fn(),
    onRerun: vi.fn(),
    rerunWithheld: null,
    ...overrides,
  };
  renderWithData(<TrackRepair {...props} />);
  return props;
}

describe("splitting a track", () => {
  it("asks first, then cuts at this frame's occurrence and follows the new track", async () => {
    const props = mount();
    await userEvent.click(screen.getByTestId("track-split"));
    expect(screen.getByTestId("track-repair-confirm").textContent).toMatch(/Split car #1 at frame 2\?.*undo does not take it back/);
    expect(writes()).toEqual([]);
    await userEvent.click(screen.getByTestId("track-repair-yes"));
    await waitFor(() => expect(props.onFocus).toHaveBeenCalledWith({ trackId: "track-9", position: 2, passed: 0 }));
    expect(writes()).toEqual([{ method: "POST", path: `/jobs/${JOB}/tracks/track-1/split`, body: { occurrence_id: "occ-2" } }]);
    expect(props.onOutcome).toHaveBeenLastCalledWith({ tone: "done", text: expect.stringMatching(/^Split car #1 at frame 2/) });
  });

  it("sends nothing when the confirmation is declined", async () => {
    mount();
    await userEvent.click(screen.getByTestId("track-split"));
    await userEvent.click(screen.getByTestId("track-repair-no"));
    expect(screen.queryByTestId("track-repair-confirm")).toBeNull();
    expect(writes()).toEqual([]);
  });

  it("says the kernel's refusal in words", async () => {
    refuse = { status: 409, body: { code: "TRACK_SPLIT_EMPTY", message: "empty" } };
    const props = mount();
    await userEvent.click(screen.getByTestId("track-split"));
    await userEvent.click(screen.getByTestId("track-repair-yes"));
    await waitFor(() => expect(props.onOutcome).toHaveBeenLastCalledWith({ tone: "error", text: REFUSAL_PROSE.TRACK_SPLIT_EMPTY }));
    expect(props.onFocus).not.toHaveBeenCalled();
  });
});

describe("merging two tracks", () => {
  it("asks which track, then asks first, then merges it into the followed one", async () => {
    const props = mount();
    await userEvent.click(screen.getByTestId("track-merge"));
    await userEvent.click(await screen.findByTestId("track-merge-track-2"));
    expect(screen.getByTestId("track-repair-confirm").textContent).toMatch(/Merge car #2 into car #1\? Its 2 frames move onto car #1, and car #2 is deleted/);
    await userEvent.click(screen.getByTestId("track-repair-yes"));
    await waitFor(() => expect(writes()).toEqual([{ method: "POST", path: `/jobs/${JOB}/tracks/track-1/merge`, body: { track_id: "track-2" } }]));
    await waitFor(() => expect(props.onOutcome).toHaveBeenLastCalledWith({ tone: "done", text: expect.stringMatching(/^Merged car #2 into car #1/) }));
  });

  it("withholds merging with no other track of the sequence", () => {
    mount({ siblings: [] });
    expect(screen.getByTestId("track-merge").getAttribute("data-reason")).toBe("No other track of this sequence to merge");
  });

  it("says a merge refusal in words", async () => {
    refuse = { status: 409, body: { code: "TRACK_CLASS_MISMATCH", message: "class" } };
    const props = mount();
    await userEvent.click(screen.getByTestId("track-merge"));
    await userEvent.click(await screen.findByTestId("track-merge-track-2"));
    await userEvent.click(screen.getByTestId("track-repair-yes"));
    await waitFor(() => expect(props.onOutcome).toHaveBeenLastCalledWith({ tone: "error", text: REFUSAL_PROSE.TRACK_CLASS_MISMATCH }));
  });
});

describe("resetting a track from here", () => {
  it("removes the writable frames from here on, keeping the settled and the other job's, and names them", async () => {
    const props = mount();
    await userEvent.click(screen.getByTestId("track-reset"));
    expect(screen.getByTestId("track-repair-confirm").textContent).toMatch(/Remove 2 frames of car #1 from frame 2 on\?/);
    expect(screen.getByTestId("track-reset-kept").textContent).toBe("Frame 3 stays: accepted, not writable hereFrame 5 stays: outside this job");
    await userEvent.click(screen.getByTestId("track-repair-yes"));
    await waitFor(() => expect(props.onOutcome).toHaveBeenLastCalledWith({ tone: "done", text: expect.stringMatching(/^Removed 2 frames from car #1 — the objects stay/) }));
    expect(writes().map((one) => `${one.method} ${one.path}`)).toEqual([
      `DELETE /jobs/${JOB}/tracks/track-1/observations/occ-2`,
      `DELETE /jobs/${JOB}/tracks/track-1/observations/occ-4`,
    ]);
  });

  it("stops at the first refusal and says how far it got", async () => {
    refuseDeleteOf = "occ-4";
    const props = mount();
    await userEvent.click(screen.getByTestId("track-reset"));
    await userEvent.click(screen.getByTestId("track-repair-yes"));
    await waitFor(() =>
      expect(props.onOutcome).toHaveBeenLastCalledWith({ tone: "error", text: `Removed 1 of 2 frames from car #1, then: ${REFUSAL_PROSE.ASSET_NOT_WRITABLE}` }),
    );
  });

  it("withholds every write on a read-only frame, and tracking again needs none", async () => {
    const props = mount({ withheld: "Viewing only" });
    for (const id of ["track-split", "track-merge", "track-reset"]) {
      expect(screen.getByTestId(id).getAttribute("data-reason")).toBe("Viewing only");
    }
    await userEvent.click(screen.getByTestId("track-split"));
    expect(screen.queryByTestId("track-repair-confirm")).toBeNull();
    await userEvent.click(screen.getByTestId("track-rerun"));
    expect(props.onRerun).toHaveBeenCalledWith(2);
    expect(writes()).toEqual([]);
  });

  it("withholds tracking again while a run is still working, and does not touch the range", async () => {
    const props = mount({ rerunWithheld: "A run is in progress" });
    expect(screen.getByTestId("track-rerun").getAttribute("data-reason")).toBe("A run is in progress");
    await userEvent.click(screen.getByTestId("track-rerun"));
    expect(props.onRerun).not.toHaveBeenCalled();
  });
});

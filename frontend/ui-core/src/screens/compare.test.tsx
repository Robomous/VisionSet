/**
 * Comparing two sides in the Analytics view: which sides a comparison starts
 * from and asks for, and that a missing value, a withheld change and a reason
 * they do not compare are said as the server gave them. The stub answers the
 * comparison; the view decides none of it.
 */

import { act, cleanup, screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { visionSetQueryClient } from "../data/queryClient";
import { renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver";
import { DatasetScreen } from "./DatasetScreen";
import { analyticsReducer, INITIAL_ANALYTICS, type AnalyticsViewState, type CompareSide } from "./dataset/analytics/analyticsState";
import { changeText, reasonOf } from "./dataset/analytics/compareWords";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const DATASET = "22222222-2222-4222-8222-222222222222";
const V1 = "33333333-3333-4333-8333-333333333331";
const V2 = "33333333-3333-4333-8333-333333333332";
const CAR = "aaaaaaaa-0000-4000-8000-000000000001";

type Json = Record<string, unknown>;
type Answer = { readonly status: number; readonly body: unknown };

let releases: Json[] = [];
let compare: (body: Json) => Answer | Promise<Answer> = () => ({ status: 200, body: comparison() });
const compared: Json[] = [];
const resolved: string[] = [];
let queries = 0;
let client: ReturnType<typeof visionSetQueryClient>;

function release(id: string, tag: string, day: number, split: Json | null = null): Json {
  return {
    id,
    dataset_id: DATASET,
    tag,
    manifest_hash: "abcdef0123456789",
    schema_version: 3,
    asset_count: 3,
    annotation_count: 9,
    split,
    created_at: `2026-07-${day}T10:00:00.000000Z`,
    visionset_version: "0.0.1.dev0",
    unreviewed_asset_count: 0,
    excluded_estimated_depth_count: 0,
  };
}

function bucket(key: string, value: number, token: string, assets = 2): Json {
  return { key, value, assets, per_asset: null, selection: { token, assets }, facet: null };
}

function side(name: string, buckets: Json[], overrides: Json = {}): Json {
  return {
    schema_version: 1,
    scope: { kind: "dataset", id: DATASET, evidence_revision: "rev0123456789abcdef", computed_at: "2026-12-14T10:00:00Z" },
    metric: "class_counts",
    status: "available",
    reason: null,
    unit: "annotations",
    group_by: "class",
    denominator: { name: "annotations", value: 9 },
    denominators: [],
    coverage: { total: 3, measured: 3, missing: 0, stale: 0 },
    provenance: { algorithm: "class_counts", version: 1, params_hash: "p", thresholds: null, embedding_model: null },
    buckets,
    histogram: null,
    next_cursor: null,
    quantiles: [],
    quantile_rows: 0,
    selection: { token: `${name}-all`, assets: 3 },
    ...overrides,
  };
}

/** "vehicle" on both sides, "lane" on the baseline alone. */
function comparison(overrides: Json = {}): Json {
  return {
    schema_version: 1,
    metric: "class_counts",
    baseline: side("base", [bucket("vehicle", 5, "base-vehicle"), bucket("lane", 3, "base-lane")]),
    proposed: side("prop", [bucket("vehicle", 7, "prop-vehicle", 3)]),
    compatible: true,
    incompatibilities: [],
    deltas: [
      { key: "lane", facet: null, baseline: 3, proposed: null, delta: null },
      { key: "vehicle", facet: null, baseline: 5, proposed: 7, delta: 2 },
    ],
    overlap: { shared: { token: "ov-shared", assets: 2 }, only_baseline: { token: "ov-base", assets: 1 }, only_proposed: { token: "ov-prop", assets: 0 } },
    ...overrides,
  };
}

const METRIC = { unit: "annotations", available: true, reason: null };

function served(method: string, path: string): Answer {
  const ok = (body: unknown): Answer => ({ status: 200, body });
  if (method === "POST") {
    queries += 1;
    return ok(side("open", [bucket("vehicle", 5, "tok-vehicle"), bucket("lane", 3, "tok-lane")]));
  }
  if (path.endsWith("/dataset")) return ok({ id: DATASET, project_id: PROJECT, name: "highway", description: null });
  if (path.endsWith("/stats")) return ok({ dataset_id: DATASET, asset_count: 3, annotated_asset_count: 3, annotation_count: 9, sequenced_asset_count: 0, group_labelled_asset_count: 0, classes: [{ label_class: "vehicle", annotations: 5, assets: 2 }] });
  if (path.endsWith("/releases")) return ok({ items: releases, total: releases.length });
  if (path.endsWith("/analytics/metrics")) {
    return ok({ items: [{ ...METRIC, name: "class_counts", group_by: ["class", "split"] }, { ...METRIC, name: "diversity", group_by: ["similarity"] }], total: 2 });
  }
  if (path.endsWith("/occurrences")) {
    resolved.push(decodeURIComponent(path.split("/").at(-2) ?? ""));
    return ok({ items: [{ asset_id: CAR, occurrence_id: null, source_id: null, position: null }], total: 1, assets: 1 });
  }
  if (/\/projects\/[^/]+\/assets\/[^/]+$/.test(path)) {
    return ok({
      id: CAR, project_id: PROJECT, modality: "image", point_cloud: null, group_label: null, has_depth: false, content_hash: "0".repeat(64), width: 640, height: 480,
      format: "png", source_id: null, frame_index: 1, frame_timestamp: null, thumbnail_hash: null, ingested_at: "2026-07-31T09:00:00.000000Z",
    });
  }
  if (path.endsWith("/assets")) return ok({ items: [], total: 0 });
  return { status: 500, body: { code: "NO_STUB", message: path } };
}

beforeEach(() => {
  releases = [];
  compared.length = 0;
  resolved.length = 0;
  queries = 0;
  compare = () => ({ status: 200, body: comparison() });
  stubResizeObserver();
  vi.stubGlobal("fetch", async (request: Request) => {
    const { pathname } = new URL(request.url);
    let answer: Answer;
    if (pathname.endsWith("/analytics/compare")) {
      const body = (await request.clone().json()) as Json;
      compared.push(body);
      answer = await compare(body);
    } else answer = served(request.method, pathname);
    return new Response(JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": "application/json" } });
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function open(version?: string): Promise<void> {
  client = visionSetQueryClient();
  renderWithData(<DatasetScreen projectId={PROJECT} />, { queryClient: client });
  if (version !== undefined) await userEvent.click(await screen.findByTestId(`version-${version}`));
  await userEvent.click(await screen.findByTestId("dataset-view-analytics"));
  await screen.findByTestId("analytics-chart");
}

async function press(testId: string): Promise<void> {
  await userEvent.click(await screen.findByTestId(testId));
}

/** Two releases, and the working copy compared with the newer. */
async function comparing(answer?: Json): Promise<void> {
  releases = [release(V1, "v1", 10), release(V2, "v2", 20)];
  if (answer !== undefined) compare = () => ({ status: 200, body: answer });
  await open();
  await press("analytics-compare");
  await screen.findByTestId("compare-result");
}

const text = (testId: string): string => screen.getByTestId(testId).textContent ?? "";
const baselineIs = (id: string): unknown => ({ scope: { kind: "release", id } });
const TRUNK = { scope: { kind: "dataset", id: DATASET } };

describe("the sides a comparison starts from", () => {
  it("compares the working copy with the latest release, and leaves its own answer unasked", async () => {
    await comparing();
    expect(compared[0]).toMatchObject({ baseline: baselineIs(V2), proposed: TRUNK, metric: "class_counts", mode: "read" });
    expect(compared[0]).not.toHaveProperty("limit");
    expect(compared[0]).not.toHaveProperty("cursor");
    expect(text("compare-baseline")).toBe("v2");
    expect(text("compare-proposed")).toBe("Working copy");
    expect(text("analytics-selection-status")).toBe("Working copy against v2 · nothing selected");
    const before = queries;
    await press("compare-swap");
    await waitFor(() => expect(compared.at(-1)).toMatchObject({ baseline: TRUNK, proposed: baselineIs(V2) }));
    expect(queries).toBe(before);
  });

  it("compares a release with the one before it", async () => {
    releases = [release(V1, "v1", 10), release(V2, "v2", 20)];
    await open("v2");
    await press("analytics-compare");
    await waitFor(() => expect(compared[0]).toMatchObject({ baseline: baselineIs(V1), proposed: baselineIs(V2) }));
  });

  it("compares a selected bar with the version it is part of, and keeps an earlier bar to compare with", async () => {
    await open();
    await press("analytics-bucket-0");
    await press("analytics-compare");
    await waitFor(() => expect(compared[0]).toMatchObject({ baseline: TRUNK, proposed: { selection: "tok-vehicle" } }));
    expect(text("compare-proposed")).toBe("vehicle · Label counts, in Working copy");
    await press("compare-end");
    await press("analytics-bucket-1");
    await press("analytics-compare");
    await waitFor(() => expect(compared.at(-1)).toMatchObject({ proposed: { selection: "tok-lane" } }));
    await press("compare-baseline");
    // The other side's choice is not offered twice.
    expect((await screen.findByTestId("compare-baseline-kept-1")).getAttribute("aria-disabled")).toBe("true");
    await press("compare-baseline-kept-0");
    await waitFor(() => expect(compared.at(-1)).toMatchObject({ baseline: { selection: "tok-vehicle" }, proposed: { selection: "tok-lane" } }));
  });

  it("says why there is nothing to compare with, and asks for nothing", async () => {
    await open();
    const tool = screen.getByTestId("analytics-compare");
    expect(tool.getAttribute("aria-disabled")).toBe("true");
    expect(text("compare-withheld")).toMatch(/select a bar, or publish a release/);
    await userEvent.click(tool);
    expect(text("analytics-said")).toMatch(/select a bar, or publish a release/);
    expect(screen.queryByTestId("compare-sides")).toBeNull();
    expect(compared).toEqual([]);
  });

  it("moves the focus to the first side, and back to the tool", async () => {
    await comparing();
    expect(document.activeElement).toBe(screen.getByTestId("compare-baseline"));
    await press("compare-end");
    expect(document.activeElement).toBe(screen.getByTestId("analytics-compare"));
    expect(await screen.findByTestId("analytics-chart")).toBeTruthy();
  });
});

describe("the aligned answer", () => {
  it("draws the server's change, and never a missing value or change as zero", async () => {
    await comparing();
    const row = (at: number): string[] => within(screen.getByTestId(`compare-row-${at}`)).getAllByRole("cell").map((one) => one.textContent ?? "");
    expect(row(0)).toEqual(["3", "—not counted on this side", "—no change given"]);
    expect(row(1)).toEqual(["5", "7", "+2"]);
    expect(screen.queryByTestId("compare-incompatible")).toBeNull();
  });

  it("gives every reason the sides do not compare, an unknown one too, and still shows both values", async () => {
    await comparing(
      comparison({
        compatible: false,
        incompatibilities: [
          { field: "schema_version", baseline: "3", proposed: "4" },
          { field: "classes", baseline: '["lane","vehicle"]', proposed: '["vehicle"]' },
          { field: "sensor.frame_rate", baseline: "10", proposed: null },
        ],
        deltas: [{ key: "vehicle", facet: null, baseline: 5, proposed: 7, delta: null }],
      }),
    );
    expect(text("compare-incompatible")).toMatch(/no change is given/);
    expect(text("compare-reason-schema_version")).toMatch(/different schema versions\.Baseline: 3 · Proposed: 4/);
    expect(text("compare-reason-classes")).toMatch(/Baseline: lane, vehicle · Proposed: vehicle/);
    expect(text("compare-reason-sensor.frame_rate")).toBe("The sides differ in sensor frame rate.Baseline: 10 · Proposed: none");
    expect(text("compare-baseline-0")).toBe("5");
    expect(text("compare-proposed-0")).toBe("7");
    expect(text("compare-change-0")).toBe("—no change given");
  });

  it("says a side was not measured, and why", async () => {
    const unavailable = side("prop", [], { status: "unavailable", reason: "no vectors are stored", coverage: null, provenance: null, denominator: null, selection: null });
    await comparing(comparison({ proposed: unavailable, baseline: { ...unavailable }, compatible: false, incompatibilities: [{ field: "status", baseline: "unavailable", proposed: "unavailable" }], deltas: [] }));
    expect(text("compare-status-proposed")).toBe("Not available hereNo vectors are stored.");
    expect(text("compare-counted-proposed")).toBe("—not given");
    expect(screen.queryByTestId("compare-table")).toBeNull();
    // Not measured is not the same as nothing counted.
    expect(screen.queryByTestId("compare-empty")).toBeNull();
  });

  it("says when neither side counted anything", async () => {
    await comparing(comparison({ deltas: [] }));
    expect(text("compare-empty")).toMatch(/Nothing counted on either side\./);
  });

  it("draws a long answer a part at a time, and moves the focus to what it adds", async () => {
    const keys = Array.from({ length: 230 }, (_, at) => `c${at}`);
    await comparing(
      comparison({
        baseline: side("base", keys.map((key) => bucket(key, 1, `base-${key}`))),
        deltas: keys.map((key) => ({ key, facet: null, baseline: 1, proposed: null, delta: null })),
      }),
    );
    expect(screen.queryByTestId("compare-row-200")).toBeNull();
    await press("compare-more");
    expect(screen.getByTestId("compare-row-229")).toBeTruthy();
    expect(screen.queryByTestId("compare-more")).toBeNull();
    expect(screen.getByTestId("compare-row-200").contains(document.activeElement)).toBe(true);
  });
});

describe("the assets behind a value", () => {
  it("resolves the token of the side pressed, and the overlap's own", async () => {
    await comparing();
    const [, baseline] = screen.getAllByTestId("compare-press-baseline");
    const [proposed] = screen.getAllByTestId("compare-press-proposed");
    expect(baseline?.getAttribute("aria-label")).toBe("vehicle, baseline: 5, 2 assets");
    expect(proposed?.getAttribute("aria-label")).toBe("vehicle, proposed: 7, 3 assets");
    await userEvent.click(baseline as HTMLElement);
    await waitFor(() => expect(resolved.at(-1)).toBe("base-vehicle"));
    expect(text("gallery-title")).toBe("vehicle, baseline");
    expect(baseline?.getAttribute("aria-pressed")).toBe("true");
    expect(proposed?.getAttribute("aria-pressed")).toBe("false");
    await userEvent.click(proposed as HTMLElement);
    await waitFor(() => expect(resolved.at(-1)).toBe("prop-vehicle"));
    expect(text("analytics-selection-status")).toBe("vehicle, proposed: 3 assets selected");
    await press("compare-overlap-only_baseline");
    await waitFor(() => expect(resolved.at(-1)).toBe("ov-base"));
    expect(text("gallery-title")).toBe("Only in the baseline");
    await userEvent.keyboard("{Escape}");
    expect(text("gallery-title")).toBe("Everything counted, proposed");
  });

  it("holds the selection by its bucket when the dataset changes: its new token, or nothing once the bucket is gone", async () => {
    await comparing();
    await userEvent.click(screen.getAllByTestId("compare-press-proposed")[0] as HTMLElement);
    await waitFor(() => expect(resolved.at(-1)).toBe("prop-vehicle"));
    const reread = async (buckets: Json[]): Promise<void> => {
      compare = () => ({ status: 200, body: comparison({ proposed: side("again", buckets) }) });
      await act(() => client.invalidateQueries({ queryKey: ["datasets", DATASET] }));
    };
    await reread([bucket("vehicle", 8, "prop-vehicle-2", 4)]);
    await waitFor(() => expect(resolved.at(-1)).toBe("prop-vehicle-2"));
    expect(text("analytics-selection-status")).toBe("vehicle, proposed: 4 assets selected");
    await reread([]);
    await waitFor(() => expect(resolved.at(-1)).toBe("again-all"));
    expect(text("gallery-title")).toBe("Everything counted, proposed");
  });

  it("offers no removal, no correction and no saving, though the working copy is open", async () => {
    await comparing();
    await userEvent.click(await screen.findByTestId(`gallery-${CAR}:-`));
    expect(await screen.findByTestId("analytics-picked")).toBeTruthy();
    expect(screen.queryByTestId("analytics-remove")).toBeNull();
    expect((screen.getByTestId("save-view") as HTMLButtonElement).disabled).toBe(true);
    expect(text("save-view-withheld")).toMatch(/comparison cannot be saved/);
    expect((screen.getByTestId("correct-selection") as HTMLButtonElement).disabled).toBe(true);
    expect(text("correct-selection-withheld")).toMatch(/comparison cannot be sent to correction/);
    await press("compare-end");
    await userEvent.click(await screen.findByTestId(`gallery-${CAR}:-`));
    expect(await screen.findByTestId("analytics-remove")).toBeTruthy();
    await waitFor(() => expect((screen.getByTestId("correct-selection") as HTMLButtonElement).disabled).toBe(false));
  });
});

describe("what moves while comparing", () => {
  it("shows no numbers of the last measure while both sides are measured by the next", async () => {
    await comparing();
    let release = (): void => {};
    const held = new Promise<void>((resolve) => (release = resolve));
    compare = async () => {
      await held;
      return { status: 200, body: comparison({ metric: "diversity" }) };
    };
    await press("analytics-metric");
    await press("analytics-metric-diversity");
    expect(screen.queryByTestId("compare-result")).toBeNull();
    expect(screen.getByText("Measuring both sides")).toBeTruthy();
    release();
    await screen.findByTestId("compare-result");
  });

  it("measures both sides by another measure, with the settings it needs, and offers no map", async () => {
    await comparing();
    await press("compare-overlap-shared");
    await press("analytics-metric");
    expect(screen.queryByTestId("analytics-metric-embedding-map")).toBeNull();
    await press("analytics-metric-diversity");
    await waitFor(() => expect(compared.at(-1)).toMatchObject({ metric: "diversity", embedding_model: "curated", baseline: baselineIs(V2), proposed: TRUNK }));
    expect(text("gallery-title")).toBe("Everything counted, proposed");
  });

  it("never shows one pair's answer under another pair's names", async () => {
    await comparing();
    compare = () => new Promise<Answer>(() => undefined);
    await press("compare-swap");
    expect(await screen.findByText("Measuring both sides")).toBeTruthy();
    expect(screen.queryByTestId("compare-table")).toBeNull();
  });

  it("offers the split filter when only the other side has folds", async () => {
    releases = [release(V1, "v1", 10, { seed: 0, train: 0.7, val: 0.2, test: 0.1 })];
    await open();
    await press("analytics-filter");
    expect(await screen.findByTestId("analytics-filter-class")).toBeTruthy();
    expect(screen.queryByTestId("analytics-filter-split")).toBeNull();
    await userEvent.keyboard("{Escape}");
    await press("analytics-compare");
    await screen.findByTestId("compare-result");
    await press("analytics-filter");
    expect(await screen.findByTestId("analytics-filter-split")).toBeTruthy();
  });
});

describe("a refused comparison", () => {
  it("explains a kept selection that went stale, asks once, and offers whole versions instead", async () => {
    releases = [release(V1, "v1", 10)];
    compare = (body) => ("selection" in (body["proposed"] as Json) ? { status: 409, body: { code: "ANALYTICS_SELECTION_STALE", message: "stale" } } : { status: 200, body: comparison() });
    await open();
    await press("analytics-bucket-0");
    await press("analytics-compare");
    expect((await screen.findByTestId("compare-stale")).textContent).toMatch(/can no longer be used/);
    expect(compared).toHaveLength(1);
    await press("compare-forget");
    await screen.findByTestId("compare-result");
    expect(compared.at(-1)).toMatchObject({ baseline: baselineIs(V1), proposed: TRUNK });
    await press("compare-baseline");
    expect(screen.queryByTestId("compare-baseline-kept-0")).toBeNull();
  });

  it("says any other refusal in prose, and can be asked again", async () => {
    releases = [release(V1, "v1", 10)];
    compare = () => ({ status: 404, body: { code: "RELEASE_NOT_FOUND", message: "gone" } });
    await open();
    await press("analytics-compare");
    const again = await screen.findByRole("button", { name: "Try again" }, { timeout: 8000 });
    expect(screen.queryByTestId("compare-stale")).toBeNull();
    compare = () => ({ status: 200, body: comparison() });
    await userEvent.click(again);
    expect(await screen.findByTestId("compare-result")).toBeTruthy();
  }, 12_000);
});

describe("the comparison's state and words", () => {
  const trunk: CompareSide = { kind: "version", id: "~working" };
  const v1: CompareSide = { kind: "version", id: V1 };
  const started: AnalyticsViewState = { ...INITIAL_ANALYTICS, compare: { baseline: v1, proposed: trunk }, bucket: { id: "x", label: "x", token: "t", assets: 1 } };

  it("keeps the sides through a filter and a reset, and drops what was selected", () => {
    for (const next of [analyticsReducer(started, { type: "filter", filters: { labelClass: "lane" } }), analyticsReducer(started, { type: "reset" })]) {
      expect(next.compare).toEqual(started.compare);
      expect(next.bucket).toBeNull();
    }
  });

  it("refuses the same side twice", () => {
    expect(analyticsReducer(started, { type: "side", role: "baseline", side: trunk })).toBe(started);
  });

  it("signs a change, and never rounds a small one to none", () => {
    expect([2, -1200, 0, -0.25, 0.004, 0.1 + 0.2 - 0.3].map(changeText)).toEqual(["+2", "−1,200", "0", "−0.25", "+0.004", "0"]);
  });

  it("reads a value the server rendered as JSON", () => {
    expect(reasonOf({ field: "histogram.edges", baseline: "[0,5,10]", proposed: null }).values).toBe("Baseline: 2 bins from 0 to 10 · Proposed: none");
    expect(reasonOf({ field: "folds", baseline: "true", proposed: "false" }).values).toBe("Baseline: split folds · Proposed: no split folds");
  });
});

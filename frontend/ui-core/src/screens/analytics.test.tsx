/**
 * The Dataset's Analytics view: reached from the wall's switch, withheld with its
 * reason where a version holds nothing, and one selection in two directions —
 * a bar selects the occurrences its token resolves to, and an occurrence picked
 * in the gallery marks the bars whose tokens hold its asset. Every answer here is
 * the server's: the stubs below resolve tokens, the view never decides membership.
 * The embedding map is that selection over points, whose assets its report names.
 */

import { cleanup, screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { QueryClient } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DatasetScreen } from "./DatasetScreen";
import { sourceNames } from "./dataset/analytics/occurrenceWords";
import { analyticsReducer, INITIAL_ANALYTICS, occurrenceKey, queryBody } from "./dataset/analytics/analyticsState";
import { bucketLabel, coverageNoun, reviewNote, savedBucketLabel, scoreThresholds, valueText } from "./dataset/analytics/analyticsWords";
import type { AnalyticsBucket, AnalyticsResult } from "./analyticsQueries";
import { spotsOf, stepSpot } from "./dataset/analytics/mapPoints";
import { visionSetQueryClient } from "../data/queryClient";
import { renderWithData } from "../testing/dataHarness";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const DATASET = "22222222-2222-4222-8222-222222222222";
const CAR = "aaaaaaaa-0000-4000-8000-000000000001";
const VAN = "aaaaaaaa-0000-4000-8000-000000000002";
const BIKE = "aaaaaaaa-0000-4000-8000-000000000003";
const FRAME = "bbbbbbbb-0000-4000-8000-000000000001";
const CLIP = "dddddddd-0000-4000-8000-000000000001";
const RELEASE = "33333333-3333-4333-8333-333333333333";
const RELEASE_ROW = {
  id: RELEASE,
  dataset_id: DATASET,
  tag: "v1",
  manifest_hash: "abcdef0123456789",
  schema_version: 3,
  asset_count: 3,
  annotation_count: 9,
  split: null,
  created_at: "2026-07-31T10:00:00.000000Z",
  visionset_version: "0.0.1.dev0",
  unreviewed_asset_count: 0,
  excluded_estimated_depth_count: 0,
};

type Answer = { readonly status: number; readonly body?: unknown };
type Handler = (request: Request, url: URL, body: unknown) => Answer | Promise<Answer> | undefined;
let handlers: Handler[] = [];
const queried: Record<string, unknown>[] = [];
const requested: string[] = [];

function on(method: string, pattern: RegExp, answer: Answer | ((url: URL, body: unknown) => Answer | Promise<Answer>)): void {
  handlers.push((request, url, body) => {
    if (request.method !== method || !pattern.test(url.pathname)) return undefined;
    return typeof answer === "function" ? answer(url, body) : answer;
  });
}

beforeEach(() => {
  handlers = [];
  queried.length = 0;
  requested.length = 0;
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe(): void {}
      unobserve(): void {}
      disconnect(): void {}
    },
  );
  vi.stubGlobal("fetch", async (request: Request) => {
    const url = new URL(request.url);
    requested.push(`${request.method} ${url.pathname}${url.search}`);
    const body: unknown = request.method === "POST" ? await request.clone().json() : null;
    if (request.method === "POST" && url.pathname.endsWith("/analytics/query")) queried.push(body as Record<string, unknown>);
    for (const handler of handlers) {
      const answer = await handler(request, url, body);
      if (answer !== undefined) {
        return new Response(answer.status === 204 ? null : JSON.stringify(answer.body ?? null), { status: answer.status, headers: { "content-type": "application/json" } });
      }
    }
    return new Response(JSON.stringify({ code: "NO_STUB", message: request.url }), { status: 500, headers: { "content-type": "application/json" } });
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function asset(id: string, frame: number): Record<string, unknown> {
  return {
    id,
    project_id: PROJECT,
    modality: "image",
    point_cloud: null,
    group_label: null,
    has_depth: false,
    content_hash: `${id.replace(/-/g, "")}`.padEnd(64, "0"),
    width: 640,
    height: 480,
    format: "png",
    source_id: null,
    frame_index: frame,
    frame_timestamp: null,
    thumbnail_hash: null,
    ingested_at: "2026-07-31T09:00:00.000000Z",
  };
}

/** Which assets each token resolves to: the server's answer, nothing derived. */
interface Ref {
  readonly asset_id: string;
  readonly occurrence_id: string | null;
  readonly source_id: string | null;
  readonly position: number | null;
}

const still = (asset_id: string): Ref => ({ asset_id, occurrence_id: null, source_id: null, position: null });
const seen = (asset_id: string, occurrence_id: string, source_id: string, position: number): Ref => ({ asset_id, occurrence_id, source_id, position });
const occurrences = (items: readonly Ref[]): Record<string, unknown> => ({ items, total: items.length, assets: new Set(items.map((one) => one.asset_id)).size });

const TOKENS: Record<string, readonly Ref[]> = {
  "tok-all": [
    seen(CAR, FRAME, CLIP, 1),
    still(VAN),
    still(BIKE),
  ],
  "tok-vehicle": [
    seen(CAR, FRAME, CLIP, 1),
    still(VAN),
  ],
  "tok-lane": [
    seen(CAR, FRAME, CLIP, 1),
    still(BIKE),
  ],
  "tok-sign": [still(BIKE)],
  "tok-none": [],
};

function bucket(key: string, value: number, token: string): Record<string, unknown> {
  return { key, value, assets: TOKENS[token]?.length ?? 0, per_asset: null, selection: { token, assets: TOKENS[token]?.length ?? 0 }, facet: null };
}

function result(overrides: Record<string, unknown> = {}): Record<string, unknown> {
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
    buckets: [bucket("vehicle", 5, "tok-vehicle"), bucket("lane", 3, "tok-lane"), bucket("sign", 1, "tok-sign")],
    histogram: null,
    next_cursor: null,
    quantiles: [],
    quantile_rows: 0,
    selection: { token: "tok-all", assets: 3 },
    ...overrides,
  };
}

const CATALOGUE = {
  items: [
    { name: "class_counts", unit: "annotations", group_by: ["class", "geometry_kind", "split"], available: true, reason: null },
    { name: "split_breakdown", unit: "annotations", group_by: ["split"], available: true, reason: null },
    { name: "disagreement", unit: "annotations", group_by: [], available: false, reason: "needs predictions; none are stored" },
    { name: "review_status_breakdown", unit: "assets", group_by: [], available: true, reason: null },
    { name: "reviewed_negatives", unit: "assets", group_by: [], available: true, reason: null },
    { name: "image_quality_distribution", unit: "assets", group_by: ["sharpness", "brightness", "contrast", "clipped_fraction", "short_edge"], available: true, reason: null },
    { name: "embedding_score_distribution", unit: "assets", group_by: ["uniqueness", "representativeness", "outlier_score"], available: true, reason: null },
    { name: "split_leakage", unit: "groups", group_by: ["split_pair"], available: true, reason: null },
  ],
  total: 8,
};

function dataset(assets = 3): void {
  on("GET", /\/dataset$/, { status: 200, body: { id: DATASET, project_id: PROJECT, name: "highway", description: null } });
  on("GET", /\/stats$/, {
    status: 200,
    body: {
      dataset_id: DATASET,
      asset_count: assets,
      annotated_asset_count: assets,
      annotation_count: assets === 0 ? 0 : 9,
      sequenced_asset_count: 0,
      group_labelled_asset_count: 0,
      classes: assets === 0 ? [] : [{ label_class: "vehicle", annotations: 5, assets: 2 }, { label_class: "lane", annotations: 3, assets: 2 }],
    },
  });
  on("GET", /\/releases$/, { status: 200, body: { items: [], total: 0 } });
  on("GET", /\/datasets\/[^/]+\/assets$/, { status: 200, body: { items: [], total: 0 } });
  on("GET", /\/analytics\/metrics$/, { status: 200, body: CATALOGUE });
  on("GET", /\/projects\/[^/]+\/assets\/[^/]+$/, (url) => {
    const id = url.pathname.split("/").pop() ?? "";
    return { status: 200, body: asset(id, [CAR, VAN, BIKE].indexOf(id) + 1) };
  });
  on("GET", /\/analytics\/selections\/[^/]+\/occurrences$/, (url) => {
    const token = decodeURIComponent(url.pathname.split("/")[url.pathname.split("/").length - 2] ?? "");
    const items = TOKENS[token];
    if (items === undefined) return { status: 409, body: { code: "ANALYTICS_SELECTION_STALE", message: "stale token" } };
    return { status: 200, body: occurrences(items) };
  });
  on("GET", /\/projects\/[^/]+\/sources$/, { status: 200, body: { items: [source(CLIP, "drive.webm")], total: 1 } });
}

function source(id: string, name: string): Record<string, unknown> {
  return { id, project_id: PROJECT, kind: "image_sequence", name, registered_at: "2026-12-01T09:00:00Z", frame: null, video: null };
}

function answers(answer: Record<string, unknown> | ((body: Record<string, unknown>) => Record<string, unknown>)): void {
  on("POST", /\/analytics\/query$/, (_url, body) => ({ status: 200, body: typeof answer === "function" ? answer(body as Record<string, unknown>) : answer }));
}

async function openAnalytics(): Promise<HTMLElement> {
  await userEvent.click(await screen.findByTestId("dataset-view-analytics"));
  return await screen.findByTestId("analytics-view");
}

function status(): string {
  return screen.getByTestId("analytics-selection-status").textContent ?? "";
}

describe("reaching the Analytics view", () => {
  it("switches the wall from images to analytics, and back", async () => {
    dataset();
    answers(result());
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    expect(await screen.findByTestId("analytics-chart")).toBeTruthy();
    expect(screen.queryByTestId("trunk-assets")).toBeNull();
    await userEvent.click(screen.getByTestId("dataset-view-images"));
    expect(await screen.findByTestId("trunk-assets")).toBeTruthy();
    expect(screen.queryByTestId("analytics-view")).toBeNull();
  });

  it("opens on Analytics when the host holds that name, and hands a switch back to the host", async () => {
    dataset();
    answers(result());
    const onTabChange = vi.fn();
    renderWithData(<DatasetScreen projectId={PROJECT} tab="analytics" onTabChange={onTabChange} />);
    expect(await screen.findByTestId("analytics-view")).toBeTruthy();
    await userEvent.click(screen.getByTestId("dataset-view-images"));
    expect(onTabChange).toHaveBeenCalledWith("overview");
  });

  it("withholds Analytics with its reason while the version holds nothing", async () => {
    dataset(0);
    answers(result());
    renderWithData(<DatasetScreen projectId={PROJECT} tab="analytics" onTabChange={() => undefined} />);
    expect((await screen.findByTestId("analytics-withheld")).textContent).toMatch(/Nothing to measure yet/);
    expect((screen.getByTestId("dataset-view-analytics") as HTMLButtonElement).disabled).toBe(true);
    expect(screen.queryByTestId("analytics-view")).toBeNull();
    expect(screen.getByTestId("trunk-assets")).toBeTruthy();
    expect(queried).toHaveLength(0);
  });
});

describe("the answer's states", () => {
  it("says it is measuring while the first answer is on its way", async () => {
    dataset();
    on("POST", /\/analytics\/query$/, () => new Promise<Answer>(() => undefined));
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    const view = await openAnalytics();
    expect(within(view).getByText("Measuring")).toBeTruthy();
    expect(view.querySelector('[aria-busy="true"]')).not.toBeNull();
  });

  it("renders the measured buckets with their status, coverage and provenance", async () => {
    dataset();
    answers(result());
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    const chart = await screen.findByTestId("analytics-chart");
    expect(within(chart).getAllByRole("option").map((one) => one.getAttribute("aria-label"))).toEqual([
      "vehicle: 5, 2 assets",
      "lane: 3, 2 assets",
      "sign: 1, 1 asset",
    ]);
    expect(screen.getByTestId("analytics-status").textContent).toBe("Measured");
    expect(screen.getByTestId("analytics-coverage").textContent).toMatch(/3 of 3 assets measured · 0 missing · 0 stale/);
    expect(screen.getByTestId("analytics-provenance").textContent).toMatch(/class_counts v1/);
    expect(status()).toBe("No bar selected · 3 assets counted");
  });

  it("is an empty state, offering to clear the filters, when nothing matches them", async () => {
    dataset();
    answers((body) => {
      const filtered = ((body.filters as { classes: string[] }).classes ?? []).length > 0;
      return filtered ? result({ buckets: [], selection: { token: "tok-none", assets: 0 } }) : result();
    });
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    await screen.findByTestId("analytics-chart");
    await userEvent.click(screen.getByTestId("analytics-filter"));
    await userEvent.click(await screen.findByTestId("analytics-filter-class"));
    await userEvent.click(await screen.findByTestId("analytics-filter-class-lane"));
    await userEvent.keyboard("{Escape}");
    expect(await screen.findByTestId("analytics-empty")).toBeTruthy();
    expect(queried.at(-1)?.filters).toEqual({ classes: ["lane"], geometry_kinds: [], splits: [] });
    expect(screen.getByTestId("analytics-chip-class").textContent).toMatch(/Class\s*lane/);
    await userEvent.click(screen.getByTestId("analytics-empty-clear"));
    expect(await screen.findByTestId("analytics-chart")).toBeTruthy();
    expect(screen.queryByTestId("analytics-chip-class")).toBeNull();
  });

  it("shows nothing of the last metric while the next one is measured", async () => {
    dataset();
    let release = (): void => {};
    const held = new Promise<void>((resolve) => (release = resolve));
    on("POST", /\/analytics\/query$/, async (_url, body) => {
      const { metric } = body as { metric: string };
      if (metric === "class_counts") return { status: 200, body: result() };
      await held;
      return { status: 200, body: result({ metric, group_by: null, buckets: [bucket("labeled", 3, "tok-vehicle")] }) };
    });
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    await screen.findByTestId("analytics-chart");
    await waitFor(() => expect(screen.getByTestId("gallery-count").textContent).toBe("3 assets"));
    await chooseMetric("review_status_breakdown");
    expect(screen.queryByTestId("analytics-chart")).toBeNull();
    expect(screen.queryByTestId("analytics-status")).toBeNull();
    expect(screen.queryByTestId("gallery-count")).toBeNull();
    expect(screen.getByText("Measuring")).toBeTruthy();
    release();
    await screen.findByTestId("analytics-chart");
    expect(screen.getByTestId("analytics-status").textContent).toBe("Measured");
  });

  it("calls the answer it keeps under a new filter Updating, never Measured", async () => {
    dataset();
    let release = (): void => {};
    const held = new Promise<void>((resolve) => (release = resolve));
    on("POST", /\/analytics\/query$/, async (_url, body) => {
      if ((body as { filters: { classes?: string[] } }).filters.classes?.length) await held;
      return { status: 200, body: result() };
    });
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    await screen.findByTestId("analytics-chart");
    await userEvent.click(screen.getByTestId("analytics-filter"));
    await userEvent.click(await screen.findByTestId("analytics-filter-class"));
    await userEvent.click(await screen.findByTestId("analytics-filter-class-lane"));
    await userEvent.keyboard("{Escape}");
    expect(screen.getByTestId("analytics-chart")).toBeTruthy();
    expect(screen.getByTestId("analytics-status").textContent).toBe("Updating");
    release();
    await waitFor(() => expect(screen.getByTestId("analytics-status").textContent).toBe("Measured"));
  });

  it("says why a metric is not available here, in words and never as a code", async () => {
    dataset();
    answers(result({ metric: "split_breakdown", status: "unavailable", reason: "a dataset's trunk has no split folds", buckets: [], selection: null, coverage: null, provenance: null }));
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    const unavailable = await screen.findByTestId("analytics-unavailable");
    expect(unavailable.textContent).toMatch(/Labels per split cannot be measured here\./);
    expect(unavailable.textContent).toMatch(/A dataset's trunk has no split folds\./);
    expect(unavailable.textContent).not.toMatch(/split_breakdown/);
    expect(screen.getByTestId("analytics-status").textContent).toBe("Not available here");
    expect(screen.getByTestId("gallery-none")).toBeTruthy();
  });

  it("says how much an answer left out beside its chart, and why", async () => {
    dataset();
    answers(result({ reason: "media is missing or does not decode", coverage: { total: 6, measured: 3, missing: 2, stale: 1 } }));
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    expect((await screen.findByTestId("analytics-coverage-gap")).textContent).toMatch(/^2 missing and 1 out-of-date .* are not in this answer\.$/);
    const why = screen.getByTestId("analytics-coverage-reason");
    expect(why.getAttribute("aria-label")).toBe("Warning: Some were not measured");
    expect(document.getElementById(why.getAttribute("aria-describedby") ?? "")?.textContent).toBe("Media is missing or does not decode.");
  });

  it("marks a stale answer and measures again on request", async () => {
    dataset();
    let calls = 0;
    answers(() => (++calls === 1 ? result({ status: "stale", reason: "the stored vectors changed", buckets: [], selection: null }) : result()));
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    expect((await screen.findByTestId("analytics-stale")).textContent).toMatch(/out of date: The stored vectors changed\./);
    expect(screen.getByTestId("analytics-status").textContent).toBe("Out of date");
    await userEvent.click(screen.getByTestId("analytics-measure-again"));
    expect(await screen.findByTestId("analytics-chart")).toBeTruthy();
  });

  it("offers a metric this build cannot compute as disabled, with its reason", async () => {
    dataset();
    answers(result());
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    await screen.findByTestId("analytics-chart");
    await userEvent.click(screen.getByTestId("analytics-metric"));
    const withheld = await screen.findByTestId("analytics-metric-disagreement");
    expect(withheld.getAttribute("aria-disabled")).toBe("true");
    expect(withheld.textContent).toMatch(/Model disagreement.*Needs predictions; none are stored\./);
  });

  it.each([
    ["review_status_breakdown", ["labeled", "reviewed_empty", "unreviewed"], ["Labeled: 2, 2 assets", "Reviewed, empty: 0, 0 assets", "Not reviewed: 1, 1 asset"]],
    ["reviewed_negatives", ["reviewed_empty", "unreviewed_empty"], ["Reviewed, empty: 2, 2 assets", "Empty, not reviewed: 0, 0 assets"]],
  ])("words the buckets of %s, empty ones included, and defines the measure", async (metric, keys, expected) => {
    dataset();
    const counts = metric === "review_status_breakdown" ? [2, 0, 1] : [2, 0];
    answers((body) =>
      body.metric === metric
        ? result({ metric, unit: "assets", group_by: null, buckets: keys.map((key, at) => ({ ...bucket(key, counts[at] ?? 0, "tok-vehicle"), assets: counts[at] ?? 0 })) })
        : result(),
    );
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    await screen.findByTestId("analytics-chart");
    await userEvent.click(screen.getByTestId("analytics-metric"));
    await userEvent.click(await screen.findByTestId(`analytics-metric-${metric}`));
    await waitFor(() =>
      expect(within(screen.getByTestId("analytics-chart")).getAllByRole("option").map((one) => one.getAttribute("aria-label"))).toEqual(expected),
    );
    await userEvent.click(screen.getByTestId("analytics-about-toggle"));
    expect((await screen.findByTestId("analytics-definition")).textContent).toMatch(/settled (them )?as annotated or accepted/);
  });

  it("says why a filtered answer counts nothing, when the server says why", async () => {
    dataset();
    answers((body) => {
      const filtered = ((body.filters as { classes: string[] }).classes ?? []).length > 0;
      return filtered
        ? result({ reason: "a class filter keeps only labeled assets", denominators: [{ name: "assets without labels", value: 0 }, { name: "assets", value: 2 }], buckets: [bucket("reviewed_empty", 0, "tok-none")].map((one) => ({ ...one, assets: 0 })) })
        : result();
    });
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    await screen.findByTestId("analytics-chart");
    await userEvent.click(screen.getByTestId("analytics-filter"));
    await userEvent.click(await screen.findByTestId("analytics-filter-class"));
    await userEvent.click(await screen.findByTestId("analytics-filter-class-lane"));
    await userEvent.keyboard("{Escape}");
    expect((await screen.findByTestId("analytics-empty")).textContent).toMatch(/matches these filters\. A class filter keeps only labeled assets\./);
    expect(screen.getByTestId("analytics-denominators").textContent).toBe("0 assets without labels · 2 assets");
    expect(screen.getByTestId("analytics-empty-clear")).toBeTruthy();
  });
});

describe("linked selection", () => {
  it("drives the gallery from a selected bar, and counts it", async () => {
    dataset();
    answers(result());
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    const gallery = await screen.findByTestId("analytics-gallery");
    expect(within(gallery).getAllByRole("option")).toHaveLength(3);
    expect(screen.getByTestId("gallery-title").textContent).toBe("Everything counted");

    await userEvent.click(screen.getByTestId("analytics-bucket-2"));
    expect(screen.getByTestId("analytics-bucket-2").getAttribute("aria-selected")).toBe("true");
    await waitFor(() => expect(within(screen.getByTestId("analytics-gallery")).getAllByRole("option")).toHaveLength(1));
    expect(screen.getByTestId(`gallery-${occurrenceKey({ asset_id: BIKE, occurrence_id: null })}`)).toBeTruthy();
    expect(screen.getByTestId("gallery-title").textContent).toBe("sign");
    expect(screen.getByTestId("gallery-count").textContent).toBe("1 asset");
    expect(status()).toBe("sign: 1 asset selected");
  });

  it("tells the occurrences of one asset apart by source and frame, and says how often the assets were seen", async () => {
    const at = (n: number): string => `bbbbbbbb-0000-4000-8000-00000000001${n}`;
    const from = (n: number): string => `dddddddd-0000-4000-8000-00000000001${n}`;
    const shown = [seen(CAR, at(1), from(1), 4), seen(CAR, at(2), from(1), 7), seen(CAR, at(3), from(2), 4), seen(CAR, at(4), from(3), 4), still(VAN)];
    let named = 0;
    on("GET", /\/tok-all\/occurrences$/, { status: 200, body: occurrences(shown) });
    on("GET", /\/tok-sign\/occurrences$/, { status: 200, body: occurrences(shown.slice(0, 4)) });
    on("GET", /\/projects\/[^/]+\/sources$/, () => {
      named += 1;
      return { status: 200, body: { items: [source(from(1), "drive.webm"), source(from(2), "night.webm"), source(from(3), "drive.webm")], total: 3 } };
    });
    dataset();
    answers(result());
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    const names = (): (string | null)[] =>
      within(screen.getByTestId("analytics-gallery"))
        .getAllByRole("option")
        .map((one) => one.getAttribute("aria-label"));
    await screen.findByTestId("analytics-gallery");
    await waitFor(() => expect(names()).toEqual(["drive.webm (1), frame 4", "drive.webm (1), frame 7", "night.webm, frame 4", "drive.webm (2), frame 4", "frame 2"]));
    expect(screen.getByTestId("gallery-count").textContent).toBe("2 assets, seen 5 times");
    expect(named).toBe(1);

    await userEvent.click(screen.getByTestId(`gallery-${occurrenceKey({ asset_id: CAR, occurrence_id: at(4) })}`));
    expect(screen.getByTestId("analytics-picked").textContent).toContain("Picked drive.webm (2), frame 4");

    await userEvent.click(screen.getByTestId("analytics-bucket-2"));
    await waitFor(() => expect(screen.getByTestId("gallery-count").textContent).toBe("1 asset, seen 4 times"));
  });

  it("numbers sources of one name without taking a name another source has", () => {
    const named = sourceNames([
      { id: "a", name: "drive" },
      { id: "b", name: "drive (1)" },
      { id: "c", name: "drive" },
    ]);
    expect([...named.values()].map(({ name, mark }) => (mark === null ? name : `${name} ${mark}`))).toEqual(["drive (2)", "drive (1)", "drive (3)"]);
  });

  it("selects a bar from the keyboard and clears it with Escape", async () => {
    dataset();
    answers(result());
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    await screen.findByTestId("analytics-chart");
    screen.getByTestId("analytics-bucket-0").focus();
    await userEvent.keyboard("{ArrowDown}");
    expect(document.activeElement).toBe(screen.getByTestId("analytics-bucket-1"));
    await userEvent.keyboard("{Enter}");
    expect(status()).toBe("lane: 2 assets selected");
    await userEvent.keyboard("{Escape}");
    expect(status()).toBe("No bar selected · 3 assets counted");
  });

  it("marks the bars that hold an asset picked in the gallery, by the server's tokens", async () => {
    dataset();
    answers(result());
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    await screen.findByTestId("analytics-gallery");
    await userEvent.click(screen.getByTestId(`gallery-${occurrenceKey({ asset_id: CAR, occurrence_id: FRAME })}`));
    await waitFor(() => expect(status()).toBe("No bar selected · 3 assets counted · 1 picked, in 2 bars"));
    expect(screen.getByTestId("analytics-bucket-0").getAttribute("data-holds")).toBe("true");
    expect(screen.getByTestId("analytics-bucket-1").getAttribute("data-holds")).toBe("true");
    expect(screen.getByTestId("analytics-bucket-2").getAttribute("data-holds")).toBeNull();
    expect(screen.getByTestId("analytics-bucket-0").getAttribute("aria-label")).toMatch(/holds the picked asset/);

    await userEvent.click(screen.getByTestId(`gallery-${occurrenceKey({ asset_id: BIKE, occurrence_id: null })}`));
    await waitFor(() => expect(screen.getByTestId("analytics-bucket-2").getAttribute("data-holds")).toBe("true"));
    expect(screen.getByTestId("analytics-bucket-0").getAttribute("data-holds")).toBeNull();
  });

  it("clears the selection, and resets filters and selection together", async () => {
    dataset();
    answers(result());
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    await screen.findByTestId("analytics-chart");
    expect(screen.getByTestId("analytics-reset").getAttribute("aria-disabled")).toBe("true");
    await userEvent.click(screen.getByTestId("analytics-bucket-0"));
    await userEvent.click(screen.getByTestId("analytics-clear-selection"));
    expect(screen.getByTestId("analytics-bucket-0").getAttribute("aria-selected")).toBe("false");

    await userEvent.click(screen.getByTestId("analytics-filter"));
    await userEvent.click(await screen.findByTestId("analytics-filter-class"));
    await userEvent.click(await screen.findByTestId("analytics-filter-class-vehicle"));
    await userEvent.keyboard("{Escape}");
    await userEvent.click(await screen.findByTestId("analytics-bucket-1"));
    expect(screen.getByTestId("analytics-chip-class")).toBeTruthy();
    await userEvent.click(screen.getByTestId("analytics-reset"));
    expect(screen.queryByTestId("analytics-chip-class")).toBeNull();
    await waitFor(() => expect(status()).toBe("No bar selected · 3 assets counted"));
    expect(queried.at(-1)?.filters).toEqual({ classes: [], geometry_kinds: [], splits: [] });
  });

  it("says a selection went stale in words and measures again", async () => {
    dataset();
    let calls = 0;
    answers(() => (++calls === 1 ? result({ buckets: [bucket("vehicle", 5, "tok-gone")] }) : result()));
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    await userEvent.click(await screen.findByTestId("analytics-bucket-0"));
    const stale = await screen.findByTestId("gallery-stale");
    expect(stale.textContent).toMatch(/The dataset changed since this was measured/);
    expect(stale.textContent).not.toMatch(/ANALYTICS_SELECTION_STALE/);
    await userEvent.click(screen.getByTestId("gallery-measure-again"));
    expect(await screen.findByTestId("analytics-gallery")).toBeTruthy();
    expect(status()).toBe("No bar selected · 3 assets counted");
  });
});

describe("the requests an overview makes", () => {
  it("asks once per answer, page and distinct asset, and never per bucket", async () => {
    const TRUCK = "aaaaaaaa-0000-4000-8000-000000000004";
    const BUS = "aaaaaaaa-0000-4000-8000-000000000005";
    const at = (n: number): string => `bbbbbbbb-0000-4000-8000-00000000001${n}`;
    const pages: Record<string, readonly Ref[]> = {
      "tok-all?0": [seen(CAR, at(1), CLIP, 1), seen(CAR, at(2), CLIP, 2), still(VAN), still(BIKE)],
      "tok-7?0": [still(VAN), seen(BIKE, at(3), CLIP, 3), still(TRUCK)],
      "tok-7?48": [still(CAR), still(BUS)],
    };
    on("GET", /\/analytics\/selections\/[^/]+\/occurrences$/, (url) => {
      const items = pages[`${url.pathname.split("/").at(-2)}?${url.searchParams.get("offset")}`] ?? [];
      return { status: 200, body: { ...occurrences(items), total: 50 } };
    });
    on("GET", /\/assets\/[^/]+$/, (url) => ({ status: 200, body: { ...asset(url.pathname.split("/").at(-1) ?? "", 1), thumbnail_hash: "t" } }));
    on("GET", /\/thumbnail$/, { status: 200, body: null });
    dataset();
    const buckets = Array.from({ length: 30 }, (_, n) => ({ ...bucket(`class-${n}`, 1, `tok-${n}`), assets: 3, selection: { token: `tok-${n}`, assets: 3 } }));
    answers(result({ buckets }));

    // Never stale, so a slow run cannot add a refetch of its own.
    const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Number.POSITIVE_INFINITY, refetchOnWindowFocus: false } } });
    async function settled(tiles: number): Promise<void> {
      await waitFor(() => {
        const gallery = screen.getByTestId("analytics-gallery");
        expect(within(gallery).getAllByRole("option")).toHaveLength(tiles);
        expect(gallery.getAttribute("aria-busy")).toBe("false");
        expect(within(gallery).queryAllByTestId("thumbnail-loading")).toHaveLength(0);
        expect(within(gallery).getAllByTestId(/^thumbnail/)).toHaveLength(tiles);
        expect(client.isFetching()).toBe(0);
      });
    }
    const taken = (): string[] => requested.splice(0).sort();
    const assetsOf = (...ids: string[]): string[] => ids.map((id) => `GET /projects/${PROJECT}/assets/${id}`);
    const thumbnailsOf = (...ids: string[]): string[] => ids.map((id) => `GET /projects/${PROJECT}/assets/${id}/thumbnail`);
    const pageOf = (token: string, offset: number): string => `GET /analytics/selections/${token}/occurrences?limit=48&offset=${offset}`;

    renderWithData(<DatasetScreen projectId={PROJECT} tab="analytics" />, { queryClient: client });
    await settled(4);
    expect(taken()).toEqual(
      [
        `GET /projects/${PROJECT}/dataset`,
        `GET /projects/${PROJECT}/batches`,
        `GET /projects/${PROJECT}/schema`,
        `GET /datasets/${DATASET}/changes`,
        `GET /datasets/${DATASET}/quality`,
        `GET /datasets/${DATASET}/stats`,
        `GET /datasets/${DATASET}/releases`,
        `GET /datasets/${DATASET}/analytics/metrics`,
        `POST /datasets/${DATASET}/analytics/query`,
        pageOf("tok-all", 0),
        `GET /projects/${PROJECT}/sources`,
        ...assetsOf(CAR, VAN, BIKE),
        ...thumbnailsOf(CAR, CAR, VAN, BIKE),
      ].sort(),
    );
    expect(queried.map((one) => one.limit)).toEqual([200]);

    await userEvent.click(screen.getByTestId("analytics-bucket-7"));
    await settled(3);
    expect(taken()).toEqual([pageOf("tok-7", 0), ...assetsOf(TRUCK), ...thumbnailsOf(BIKE, TRUCK)].sort());

    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await settled(2);
    expect(taken()).toEqual([pageOf("tok-7", 48), ...assetsOf(BUS), ...thumbnailsOf(CAR, BUS)].sort());
  });
});

describe("the one curation offered", () => {
  it("removes the picked asset from the working copy and says what it did", async () => {
    dataset();
    answers(result());
    on("DELETE", /\/datasets\/[^/]+\/assets\/[^/]+$/, { status: 204 });
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    await userEvent.click(await screen.findByTestId(`gallery-${occurrenceKey({ asset_id: VAN, occurrence_id: null })}`));
    await userEvent.click(await screen.findByTestId("analytics-remove"));
    await userEvent.click(await screen.findByTestId("remove-asset-submit"));
    expect((await screen.findByTestId("analytics-said")).textContent).toMatch(/Removed frame 2 from the dataset\./);
    expect(screen.queryByTestId("analytics-picked")).toBeNull();
  });

  it("offers no curation inside a release", async () => {
    dataset();
    handlers.unshift((request, url) =>
      request.method === "GET" && /\/releases$/.test(url.pathname)
        ? { status: 200, body: { items: [RELEASE_ROW], total: 1 } }
        : undefined,
    );
    on("POST", /\/releases\/[^/]+\/analytics\/query$/, { status: 200, body: result({ scope: { kind: "release", id: RELEASE, evidence_revision: RELEASE, computed_at: "2026-12-14T10:00:00Z" } }) });
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await userEvent.click(await screen.findByTestId("version-v1"));
    await openAnalytics();
    await userEvent.click(await screen.findByTestId(`gallery-${occurrenceKey({ asset_id: VAN, occurrence_id: null })}`));
    expect(await screen.findByTestId("analytics-picked")).toBeTruthy();
    expect(screen.queryByTestId("analytics-remove")).toBeNull();
    expect(queried.length).toBeGreaterThan(0);
  });
});

describe("the selection reducer", () => {
  const vehicle = { id: "vehicle", label: "vehicle", token: "t", assets: 2 };

  it("toggles a bar, and drops bar and pick when what is measured changes", () => {
    const selected = analyticsReducer(INITIAL_ANALYTICS, { type: "bucket", bucket: vehicle });
    expect(selected.bucket).toEqual(vehicle);
    expect(analyticsReducer(selected, { type: "bucket", bucket: vehicle }).bucket).toBeNull();
    const picked = analyticsReducer(selected, { type: "pick", occurrence: { asset_id: CAR, occurrence_id: null } });
    for (const action of [
      { type: "metric", metric: "split_breakdown" },
      { type: "groupBy", groupBy: "geometry_kind" },
      { type: "filter", filters: { labelClass: "lane" } },
    ] as const) {
      const next = analyticsReducer(picked, action);
      expect([next.bucket, next.picked]).toEqual([null, null]);
    }
  });

  it("keeps the selected bar across a re-read under its new token", () => {
    const selected = analyticsReducer(INITIAL_ANALYTICS, { type: "bucket", bucket: vehicle });
    expect(analyticsReducer(selected, { type: "rebucket", token: "t2", assets: 3 }).bucket).toEqual({ ...vehicle, token: "t2", assets: 3 });
  });
});

describe("the score distributions' knobs", () => {
  it("decodes images for image quality and compares curated vectors for embedding scores", () => {
    const image = queryBody({ ...INITIAL_ANALYTICS, metric: "image_quality_distribution", groupBy: "brightness" });
    expect([image.mode, image.embedding_model, image.group_by]).toEqual(["compute", null, "brightness"]);
    const scores = queryBody({ ...INITIAL_ANALYTICS, metric: "embedding_score_distribution", groupBy: "uniqueness" });
    expect([scores.mode, scores.embedding_model, scores.group_by]).toEqual(["read", "curated", "uniqueness"]);
    expect(coverageNoun("embedding_score_distribution", 2)).toBe("vectors");
  });
});

describe("the words for label size and shape", () => {
  it("names anomaly buckets and thresholds as labels' own, and keeps a small threshold visible", () => {
    const answer = result({
      metric: "geometry_distribution",
      group_by: "geometry_anomaly",
      provenance: { algorithm: "geometry_distribution", version: 1, params_hash: "p", thresholds: { min_relative_area: 0.001, max_aspect_ratio: 10 }, embedding_model: null },
    }) as unknown as AnalyticsResult;
    expect(bucketLabel(answer, bucket("outside_image", 1, "tok-sign") as unknown as AnalyticsBucket)).toBe("Partly outside the image");
    expect(scoreThresholds(answer).map((one) => `${one.label} ${valueText(one.value)}`)).toEqual(["Tiny below 0.001", "Very long or thin above 10"]);
    expect(reviewNote(answer)).toMatch(/Labels are counted, not images.*never a verdict/);
    expect(savedBucketLabel("geometry_distribution", "geometry_anomaly", "tiny")).toBe("Tiny");
    expect(savedBucketLabel("geometry_distribution", null, "2")).toBe("bar 3");
    expect(coverageNoun("geometry_distribution", 2)).toBe("labels");
  });
});

const CURATED = { model_id: "google/siglip2-base", revision: "0123456789abcdef0123", preprocessing_hash: "h" };

/** Four outlier-score bins, listed out of order: the view orders them by their numeric key. */
function outlierScores(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return result({
    metric: "embedding_score_distribution",
    unit: "assets",
    group_by: "outlier_score",
    denominator: { name: "vectors", value: 4 },
    coverage: { total: 7, measured: 4, missing: 2, stale: 1 },
    provenance: { algorithm: "embedding_outliers", version: 2, params_hash: "p", thresholds: { k: 5, max_lof: 1.5, max_knn_distance: 0.5 }, embedding_model: CURATED },
    histogram: { edges: [0.5, 1, 1.5, 2, 2.5], counts: [2, 0, 1, 2] },
    buckets: [bucket("2", 1, "tok-sign"), bucket("0", 2, "tok-vehicle"), bucket("3", 2, "tok-lane"), bucket("1", 0, "tok-none")],
    ...overrides,
  });
}

async function chooseMetric(name: string): Promise<void> {
  await userEvent.click(screen.getByTestId("analytics-metric"));
  await userEvent.click(await screen.findByTestId(`analytics-metric-${name}`));
}

describe("score distributions as histograms", () => {
  it("draws the bins in numeric order with the provenance's threshold, and a column resolves to its occurrences", async () => {
    dataset();
    answers((body) => (body.metric === "embedding_score_distribution" ? outlierScores() : result()));
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    await screen.findByTestId("analytics-chart");
    await chooseMetric("embedding_score_distribution");
    const histogram = await screen.findByTestId("analytics-histogram");
    expect(queried.at(-1)).toMatchObject({ metric: "embedding_score_distribution", embedding_model: "curated" });
    expect(within(histogram).getAllByRole("option").map((one) => one.getAttribute("aria-label"))).toEqual([
      "Outlier score 0.5–1: 2, 2 assets",
      "Outlier score 1–1.5: 0, 0 assets",
      "Outlier score 1.5–2: 1, 1 asset",
      "Outlier score 2–2.5: 2, 2 assets",
    ]);
    expect(screen.getByTestId("analytics-mark-max_lof").style.left).toBe("50%");
    expect(screen.getByTestId("analytics-marks").textContent).toMatch(/Outlier above 1\.5/);
    expect(screen.getByTestId("analytics-coverage-gap").textContent).toBe("2 missing and 1 out-of-date vectors are not in this answer.");
    expect(screen.getByTestId("analytics-review-note").textContent).toMatch(/signal to review, never a verdict/);
    await userEvent.click(screen.getByTestId("analytics-about-toggle"));
    expect(screen.getByTestId("analytics-threshold-k").textContent).toMatch(/^5/);
    expect(screen.getByTestId("analytics-threshold-max_lof").textContent).toMatch(/^1\.5/);
    expect(screen.queryByTestId("analytics-threshold-max_knn_distance")).toBeNull();
    expect(screen.getByTestId("analytics-about-model").textContent).toMatch(/google\/siglip2-base/);

    await userEvent.click(screen.getByTestId("analytics-bucket-2"));
    await waitFor(() => expect(within(screen.getByTestId("analytics-gallery")).getAllByRole("option")).toHaveLength(1));
    expect(screen.getByTestId(`gallery-${occurrenceKey({ asset_id: BIKE, occurrence_id: null })}`)).toBeTruthy();
    expect(screen.getByTestId("gallery-title").textContent).toBe("Outlier score 1.5–2");
    expect(status()).toBe("Outlier score 1.5–2: 1 asset selected");
    expect(screen.queryByTestId("analytics-remove")).toBeNull();
  });

  it("walks the columns from the keyboard, and a new metric drops the selection and the pick", async () => {
    dataset();
    answers((body) => (body.metric === "embedding_score_distribution" ? outlierScores() : result()));
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    await screen.findByTestId("analytics-chart");
    await chooseMetric("embedding_score_distribution");
    await screen.findByTestId("analytics-histogram");
    screen.getByTestId("analytics-bucket-0").focus();
    await userEvent.keyboard("{ArrowRight}{ArrowRight}");
    expect(document.activeElement).toBe(screen.getByTestId("analytics-bucket-2"));
    await userEvent.keyboard("{Enter}");
    expect(screen.getByTestId("analytics-bucket-2").getAttribute("aria-selected")).toBe("true");
    expect(screen.getByTestId("analytics-histogram-readout").textContent).toBe("Selected Outlier score 1.5–2: 1 asset.");
    await userEvent.click(await screen.findByTestId(`gallery-${occurrenceKey({ asset_id: BIKE, occurrence_id: null })}`));
    expect(await screen.findByTestId("analytics-picked")).toBeTruthy();

    await chooseMetric("class_counts");
    await waitFor(() => expect(status()).toBe("No bar selected · 3 assets counted"));
    expect(screen.queryByTestId("analytics-picked")).toBeNull();
    expect(queried.at(-1)).toMatchObject({ metric: "class_counts", group_by: null });
  });

  it("says a bin's selection went stale and measures again", async () => {
    dataset();
    let calls = 0;
    answers(() => (++calls === 1 ? outlierScores({ buckets: [bucket("0", 1, "tok-gone"), bucket("1", 0, "tok-none"), bucket("2", 0, "tok-none"), bucket("3", 0, "tok-none")] }) : outlierScores()));
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    await userEvent.click(await screen.findByTestId("analytics-bucket-0"));
    expect((await screen.findByTestId("gallery-stale")).textContent).toMatch(/The dataset changed since this was measured/);
    await userEvent.click(screen.getByTestId("gallery-measure-again"));
    await waitFor(() => expect(status()).toBe("No bar selected · 3 assets counted"));
  });

  it("explains an image score with only its own thresholds, its version and no verdict", async () => {
    dataset();
    answers(
      result({
        metric: "image_quality_distribution",
        unit: "assets",
        group_by: "sharpness",
        provenance: { algorithm: "image_signals", version: 3, params_hash: "p", thresholds: { min_short_edge: 64, min_sharpness: 25, min_brightness: 40 }, embedding_model: null },
        histogram: { edges: [0, 100, 200], counts: [2, 1] },
        buckets: [bucket("0", 2, "tok-vehicle"), bucket("1", 1, "tok-sign")],
      }),
    );
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    await screen.findByTestId("analytics-histogram");
    expect(screen.getByTestId("analytics-mark-min_sharpness").style.left).toBe("12.5%");
    const about = screen.getByTestId("analytics-about-details");
    expect(about.closest("[inert]")).not.toBeNull();
    await userEvent.click(screen.getByTestId("analytics-about-toggle"));
    expect(about.closest("[inert]")).toBeNull();
    expect(screen.getByTestId("analytics-about-toggle").textContent).toMatch(/About this score.*Sharpness/);
    expect(screen.getByTestId("analytics-definition").textContent).toMatch(/Variance of a Laplacian filter over a grey copy reduced to fit 512 pixels/);
    expect(screen.getByTestId("analytics-threshold-min_sharpness").textContent).toMatch(/^25/);
    expect(screen.queryByTestId("analytics-threshold-min_brightness")).toBeNull();
    expect(about.textContent).toMatch(/image_signals v3/);
    expect(screen.queryByTestId("analytics-about-model")).toBeNull();
  });

  it("labels narrow bins at a precision that keeps every one distinct", async () => {
    dataset();
    const edges = Array.from({ length: 21 }, (_, at) => (at * 0.03) / 20);
    answers(
      result({
        metric: "image_quality_distribution",
        unit: "assets",
        group_by: "clipped_fraction",
        provenance: { algorithm: "image_signals", version: 3, params_hash: "p", thresholds: { max_clipped_fraction: 0.25 }, embedding_model: null },
        histogram: { edges, counts: edges.slice(1).map(() => 1) },
        buckets: edges.slice(1).map((_, at) => bucket(String(at), 1, "tok-sign")),
      }),
    );
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    const labels = within(await screen.findByTestId("analytics-histogram"))
      .getAllByRole("option")
      .map((one) => one.getAttribute("aria-label"));
    expect(labels).toHaveLength(20);
    expect(new Set(labels).size).toBe(20);
    expect(labels[1]).toBe("Clipped pixels 0.0015–0.003: 1, 1 asset");
    expect(screen.getByTestId("analytics-marks").textContent).toMatch(/Clipped above 0\.25, outside the range measured/);
  });

  it("says why nothing was scored when too few vectors are comparable, and why a score is unavailable", async () => {
    dataset();
    answers(
      outlierScores({
        coverage: { total: 4, measured: 0, missing: 4, stale: 0 },
        reason: "4 comparable vectors; a group needs 6, so nothing is scored",
        histogram: null,
        buckets: [],
        selection: { token: "tok-none", assets: 0 },
      }),
    );
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    expect((await screen.findByTestId("analytics-empty")).textContent).toMatch(/4 comparable vectors; a group needs 6, so nothing is scored\./);
    expect(screen.getByTestId("analytics-coverage-gap").textContent).toBe("4 missing and 0 out-of-date vectors are not in this answer.");
    expect(screen.getByTestId("analytics-coverage").textContent).toMatch(/0 of 4 vectors measured · 4 missing · 0 stale/);
    expect(screen.getByTestId("analytics-about-toggle").textContent).toMatch(/About this measure/);
    cleanup();

    handlers = [];
    dataset();
    answers(outlierScores({ status: "unavailable", reason: "name an embedding_model to compare vectors", buckets: [], selection: null, coverage: null, provenance: null, histogram: null }));
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    expect((await screen.findByTestId("analytics-unavailable")).textContent).toMatch(/Embedding scores cannot be measured here\.Name an embedding_model to compare vectors\./);
  });
});

describe("split leakage as a fold-by-fold matrix", () => {
  const leakage = (buckets: Record<string, unknown>[]): Record<string, unknown> =>
    result({
      metric: "split_leakage",
      unit: "groups",
      group_by: "split_pair",
      provenance: { algorithm: "split_leakage", version: 1, params_hash: "p", thresholds: { min_cosine: 0.95 }, embedding_model: CURATED },
      buckets,
    });

  it("puts each pair in its cell, reads an unlisted pair as 0, and a cell resolves to its occurrences", async () => {
    dataset();
    answers(leakage([bucket("train:test", 1, "tok-lane"), bucket("similar:train:val", 2, "tok-vehicle"), bucket("similar:val:test", 1, "tok-sign")]));
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    const exact = await screen.findByTestId("analytics-pairs-exact");
    expect(within(exact).getAllByRole("columnheader").map((one) => one.textContent)).toEqual(["Validation", "Test"]);
    expect(within(exact).getAllByRole("rowheader").map((one) => one.textContent)).toEqual(["Train", "Validation"]);
    expect(screen.getByTestId("analytics-pair-exact-train-test").getAttribute("aria-label")).toBe("Train and Test: 1 identical group, 2 assets");
    expect(screen.getByTestId("analytics-pair-exact-train-val").textContent).toBe("0");
    expect(screen.getByTestId("analytics-pair-similar-train-val").getAttribute("aria-label")).toBe("Train and Validation: 2 near-duplicate groups, 2 assets");
    expect(screen.getByTestId("analytics-pair-similar-train-test").textContent).toBe("0");

    await userEvent.click(screen.getByTestId("analytics-pair-similar-val-test"));
    expect(screen.getByTestId("analytics-pair-similar-val-test").getAttribute("aria-pressed")).toBe("true");
    await waitFor(() => expect(within(screen.getByTestId("analytics-gallery")).getAllByRole("option")).toHaveLength(1));
    expect(screen.getByTestId(`gallery-${occurrenceKey({ asset_id: BIKE, occurrence_id: null })}`)).toBeTruthy();
    expect(status()).toBe("Similar in Validation and Test: 1 asset selected");
    expect(screen.getByTestId("analytics-coverage").textContent).toMatch(/of 3 vectors measured/);
  });

  it("lists the pairs instead when the keys do not form a matrix", async () => {
    dataset();
    answers(leakage([bucket("train:val:test", 1, "tok-lane")]));
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    expect(within(await screen.findByTestId("analytics-chart")).getAllByRole("option")).toHaveLength(1);
    expect(screen.queryByTestId("analytics-pair-matrix")).toBeNull();
  });

  it("shows what the browser really receives, exact hashes only, and says what a zero means", async () => {
    const exactOnly = (buckets: Record<string, unknown>[]): Record<string, unknown> =>
      result({ metric: "split_leakage", unit: "groups", group_by: "split_pair", provenance: { algorithm: "split_leakage", version: 1, params_hash: "p", thresholds: null, embedding_model: null }, buckets });
    dataset();
    answers(exactOnly([bucket("train:test", 1, "tok-lane")]));
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    expect(await screen.findByTestId("analytics-pairs-exact")).toBeTruthy();
    expect(screen.queryByTestId("analytics-pairs-similar")).toBeNull();
    expect(screen.getByTestId("analytics-pair-exact-train-test").getAttribute("aria-label")).toBe("Train and Test: 1 identical group, 2 assets");
    expect(screen.getByTestId("analytics-coverage").textContent).toMatch(/3 of 3 assets measured/);
    expect(screen.getByTestId("analytics-review-note").textContent).toMatch(/Only identical bytes were compared: a zero is not a claim that the folds hold no similar images\./);
    cleanup();

    handlers = [];
    dataset();
    answers(exactOnly([]));
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    expect((await screen.findByTestId("analytics-empty")).textContent).toMatch(/No identical content is shared across splits\./);
    expect(screen.getByTestId("analytics-review-note").textContent).toMatch(/not a claim that the folds hold no similar images/);
  });

  it("draws only the folds a release's split recipe holds", async () => {
    dataset();
    handlers.unshift((request, url) =>
      request.method === "GET" && /\/releases$/.test(url.pathname)
        ? { status: 200, body: { items: [{ ...RELEASE_ROW, split: { seed: 0, train: 0.8, val: 0.2, test: 0 } }], total: 1 } }
        : undefined,
    );
    on("POST", /\/releases\/[^/]+\/analytics\/query$/, { status: 200, body: leakage([bucket("train:val", 1, "tok-lane")]) });
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await userEvent.click(await screen.findByTestId("version-v1"));
    await openAnalytics();
    const exact = await screen.findByTestId("analytics-pairs-exact");
    expect(within(exact).getAllByRole("columnheader").map((one) => one.textContent)).toEqual(["Validation"]);
    expect(within(exact).getAllByRole("rowheader").map((one) => one.textContent)).toEqual(["Train"]);
    expect(within(screen.getByTestId("analytics-pair-matrix")).queryByText("Test")).toBeNull();
  });
});

describe("answers longer than one page", () => {
  const PICK_CAR = `gallery-${occurrenceKey({ asset_id: CAR, occurrence_id: FRAME })}`;
  const STALE: Answer = { status: 409, body: { code: "ANALYTICS_SELECTION_STALE", message: "stale cursor" } };

  /** A bucket whose token only the membership stub below resolves. */
  function plain(key: string, value: number, assets: number): Record<string, unknown> {
    return { key, value, assets, per_asset: null, selection: { token: `many-${key}`, assets }, facet: null };
  }

  function classes(from: number, to: number): Record<string, unknown>[] {
    return Array.from({ length: to - from }, (_, at) => plain(`class-${String(from + at).padStart(3, "0")}`, 1, 1));
  }

  /** Every cell but the one at column 3, row 1, so an empty cell is on the first page. */
  const CELLS = Array.from({ length: 400 }, (_, at) => ({ x: at % 20, y: Math.floor(at / 20) }))
    .filter(({ x, y }) => !(x === 2 && y === 0))
    .map(({ x, y }) => (x === 19 && y === 19 ? { ...plain("19,19", 7, 2), selection: { token: "tok-vehicle", assets: 2 } } : plain(`${x},${y}`, 1, 1)));

  /** Answers the first page, and hands each later one to `next`. */
  function paged(first: Record<string, unknown>, next: (cursor: string) => Answer | Promise<Answer>): void {
    on("POST", /\/analytics\/query$/, (_url, body) => {
      const { cursor } = body as { cursor: string | null };
      return cursor === null ? { status: 200, body: first } : next(cursor);
    });
  }

  function spatial(buckets: Record<string, unknown>[], next_cursor: string | null): Record<string, unknown> {
    return result({ metric: "spatial_distribution", group_by: null, buckets, next_cursor });
  }

  /** The buckets asked about; the car is in those `holders` names. */
  function members(holders: readonly string[] = []): string[] {
    const asked: string[] = [];
    handlers.unshift((_request, url) => {
      const key = /\/selections\/many-([^/]+)\/occurrences$/.exec(decodeURIComponent(url.pathname))?.[1];
      if (key === undefined) return undefined;
      asked.push(key);
      return { status: 200, body: occurrences([still(holders.includes(key) ? CAR : VAN)]) };
    });
    return asked;
  }

  async function open(): Promise<void> {
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
  }

  it("reads every page of the spatial distribution and draws all 400 cells, the bottom row included", async () => {
    dataset();
    paged(spatial(CELLS.slice(0, 200), "c1"), () => ({ status: 200, body: spatial(CELLS.slice(200), null) }));
    await open();
    const grid = await screen.findByRole("grid");
    expect(queried.map((one) => [one.cursor, one.limit, one.bins])).toEqual([[null, 200, 20], ["c1", 200, 20]]);
    expect(within(grid).getAllByRole("row")).toHaveLength(20);
    expect(within(grid).getAllByRole("gridcell")).toHaveLength(400);
    expect(screen.getByTestId("analytics-cell-19-19").getAttribute("aria-label")).toBe("Column 20, row 20: 7, 2 assets");
    expect(screen.getByTestId("analytics-cell-2-0").getAttribute("aria-label")).toBe("Column 3, row 1: no labels");
    expect(screen.getByTestId("analytics-spatial").textContent).toMatch(/20 by 20 cells/);
    expect(screen.getByTestId("analytics-spatial-legend").textContent).toMatch(/No labels.*1.*7 labels in a cell/);
    expect(screen.queryByTestId("analytics-more")).toBeNull();
    expect(status()).toBe("No cell selected · 3 assets counted");
  });

  it("draws no grid while a page of it is still on its way", async () => {
    dataset();
    let release: (answer: Answer) => void = () => undefined;
    paged(spatial(CELLS.slice(0, 200), "c1"), () => new Promise<Answer>((resolve) => (release = resolve)));
    await open();
    await waitFor(() => expect(queried).toHaveLength(2));
    expect(within(screen.getByTestId("analytics-chart-pane")).getByText("Measuring")).toBeTruthy();
    expect(screen.queryByTestId("analytics-chart")).toBeNull();
    release({ status: 200, body: spatial(CELLS.slice(200), null) });
    expect(await screen.findByRole("grid")).toBeTruthy();
  });

  it("says why a grid could not be read whole, asks once, and measures again on request", async () => {
    dataset();
    let refuse = true;
    paged(spatial(CELLS.slice(0, 200), "c1"), () => (refuse ? STALE : { status: 200, body: spatial(CELLS.slice(200), null) }));
    await open();
    const again = await screen.findByRole("button", { name: "Measure again" });
    expect(screen.getByTestId("analytics-chart-pane").textContent).toMatch(/The dataset changed since this was measured/);
    expect(screen.queryByTestId("analytics-chart")).toBeNull();
    expect(queried).toHaveLength(2);
    refuse = false;
    await userEvent.click(again);
    expect(await screen.findByRole("grid")).toBeTruthy();
    expect(queried.map((one) => one.cursor)).toEqual([null, "c1", null, "c1"]);
  });

  it("tries the page that failed again, without starting over, when the evidence has not moved", async () => {
    dataset();
    let refuse = true;
    paged(spatial(CELLS.slice(0, 200), "c1"), () => (refuse ? { status: 500, body: { code: "INTERNAL_ERROR", message: "boom" } } : { status: 200, body: spatial(CELLS.slice(200), null) }));
    await open();
    const again = await within(await screen.findByTestId("analytics-chart-pane")).findByRole("button", { name: "Try again" });
    refuse = false;
    await userEvent.click(again);
    expect(await screen.findByRole("grid")).toBeTruthy();
    expect(queried.map((one) => one.cursor)).toEqual([null, "c1", "c1"]);
  });

  it("lists the cells as bars when a key is outside the grid", async () => {
    dataset();
    answers(spatial([plain("20,0", 1, 1)], null));
    await open();
    expect(within(await screen.findByTestId("analytics-chart")).getAllByRole("option")).toHaveLength(1);
    expect(screen.queryByRole("grid")).toBeNull();
    expect(status()).toBe("No bar selected · 3 assets counted");
  });

  it("walks the grid in two dimensions from one tab stop, and selects only a cell with labels", async () => {
    dataset();
    members();
    paged(spatial(CELLS.slice(0, 200), "c1"), () => ({ status: 200, body: spatial(CELLS.slice(200), null) }));
    await open();
    const grid = await screen.findByRole("grid");
    const focused = (): string | null | undefined => document.activeElement?.getAttribute("data-testid");
    screen.getByTestId("analytics-cell-0-0").focus();
    await userEvent.keyboard("{ArrowUp}{ArrowLeft}");
    expect(focused()).toBe("analytics-cell-0-0");
    await userEvent.keyboard("{ArrowRight}{ArrowRight}{Enter}");
    expect(focused()).toBe("analytics-cell-2-0");
    expect(status()).toBe("No cell selected · 3 assets counted");
    expect(screen.getByTestId("analytics-cell-2-0").hasAttribute("aria-selected")).toBe(false);
    await userEvent.keyboard("{ArrowDown}{End}");
    expect(focused()).toBe("analytics-cell-19-1");
    await userEvent.keyboard("{Home}{ArrowDown}");
    expect(focused()).toBe("analytics-cell-0-2");
    expect(within(grid).getAllByRole("gridcell").filter((one) => one.tabIndex === 0)).toEqual([document.activeElement]);
    await userEvent.keyboard(" ");
    expect(status()).toBe("Column 1, row 3: 1 asset selected");
    expect(screen.getByTestId("analytics-cell-0-2").getAttribute("aria-selected")).toBe("true");
    await userEvent.keyboard("{Escape}");
    expect(status()).toBe("No cell selected · 3 assets counted");
  });

  it("says a chart is partial in its caption, and Show more adds the rest and moves focus to it", async () => {
    dataset();
    paged(result({ buckets: classes(0, 200), next_cursor: "c1" }), () => ({ status: 200, body: result({ buckets: classes(200, 230) }) }));
    await open();
    const chart = await screen.findByTestId("analytics-chart");
    expect(chart.closest("figure")?.querySelector("figcaption")?.textContent).toMatch(/only the first 200 shown/);
    expect(screen.getByTestId("analytics-more").textContent).toMatch(/those not shown may be longer/);
    expect(queried).toHaveLength(1);
    screen.getByTestId("analytics-show-more").focus();
    await userEvent.keyboard("{Enter}");
    await waitFor(() => expect(within(screen.getByTestId("analytics-chart")).getAllByRole("option")).toHaveLength(230));
    expect(queried.at(-1)?.cursor).toBe("c1");
    expect(document.activeElement).toBe(screen.getByTestId("analytics-bucket-200"));
    expect(screen.getByTestId("analytics-bucket-200").tabIndex).toBe(0);
    expect(screen.queryByTestId("analytics-more")).toBeNull();
    expect(screen.getByTestId("analytics-chart").closest("figure")?.textContent).not.toMatch(/only the first/);
  });

  it("keeps the bars when Show more meets a stale cursor, never asks it twice, and measures again", async () => {
    dataset();
    let refuse = true;
    paged(result({ buckets: classes(0, 200), next_cursor: "c1" }), () => (refuse ? STALE : { status: 200, body: result({ buckets: classes(200, 210) }) }));
    renderWithData(<DatasetScreen projectId={PROJECT} />, { queryClient: visionSetQueryClient() });
    await openAnalytics();
    await userEvent.click(await screen.findByTestId("analytics-show-more"));
    expect((await screen.findByTestId("analytics-more-refused")).textContent).toMatch(/The dataset changed since this was measured/);
    expect(within(screen.getByTestId("analytics-chart")).getAllByRole("option")).toHaveLength(200);
    expect(queried.map((one) => one.cursor)).toEqual([null, "c1"]);
    refuse = false;
    expect(screen.getByTestId("analytics-show-more").textContent).toBe("Measure again");
    await userEvent.click(screen.getByTestId("analytics-show-more"));
    await waitFor(() => expect(screen.queryByTestId("analytics-more-refused")).toBeNull());
    expect(queried.at(-1)?.cursor).toBeNull();
    await waitFor(() => expect(screen.getByTestId("analytics-show-more").textContent).toBe("Show more"));
    await userEvent.click(screen.getByTestId("analytics-show-more"));
    await waitFor(() => expect(within(screen.getByTestId("analytics-chart")).getAllByRole("option")).toHaveLength(210));
  });

  it("never counts 0 bars for a pick whose bar is past the loaded ones", async () => {
    dataset();
    members(["class-200"]);
    paged(result({ buckets: classes(0, 20), next_cursor: "c1" }), () => ({ status: 200, body: result({ buckets: classes(200, 201) }) }));
    await open();
    await userEvent.click(await screen.findByTestId(PICK_CAR));
    await waitFor(() => expect(status()).toBe("No bar selected · 3 assets counted · 1 picked, not in the bars shown"));
    await userEvent.click(screen.getByTestId("analytics-show-more"));
    await waitFor(() => expect(status()).toBe("No bar selected · 3 assets counted · 1 picked, in 1 bar"));
  });

  it("asks about 50 buckets at a time, the most assets first, and says how many it asked about", async () => {
    dataset();
    const asked = members(["class-100", "class-119"]);
    const buckets = classes(0, 120).map((one, at) => (at === 119 ? { ...one, assets: 9 } : at === 118 ? { ...one, assets: 0 } : one));
    answers(result({ buckets }));
    await open();
    await userEvent.click(await screen.findByTestId(PICK_CAR));
    await waitFor(() => expect(status()).toBe("No bar selected · 3 assets counted · 1 picked, in at least 1 bar"));
    expect(asked).toHaveLength(50);
    expect(asked).toContain("class-119");
    expect(screen.getByTestId("analytics-checked").textContent).toBe("50 of 119 bars checked for the picked asset.");
    await userEvent.click(screen.getByTestId("analytics-check-more"));
    await waitFor(() => expect(screen.getByTestId("analytics-checked").textContent).toMatch(/^100 of 119/));
    expect(asked).toHaveLength(100);
    expect(screen.getByTestId("analytics-check-more").textContent).toBe("Check 19 more");
    await userEvent.click(screen.getByTestId("analytics-check-more"));
    await waitFor(() => expect(status()).toBe("No bar selected · 3 assets counted · 1 picked, in 2 bars"));
    expect(new Set(asked).size).toBe(119);
    expect(asked).not.toContain("class-118");
    expect(screen.queryByTestId("analytics-check-more")).toBeNull();

    await userEvent.click(screen.getByTestId(`gallery-${occurrenceKey({ asset_id: BIKE, occurrence_id: null })}`));
    await waitFor(() => expect(screen.getByTestId("analytics-checked").textContent).toMatch(/^50 of 119/));
    expect(status()).toBe("No bar selected · 3 assets counted · 1 picked, not in the bars checked");
  });

  it("keeps a mark and asks about nothing new when a page loaded later holds larger buckets", async () => {
    dataset();
    const asked = members(["class-000"]);
    const larger = classes(200, 260).map((one) => ({ ...one, assets: 5 }));
    paged(result({ buckets: classes(0, 200), next_cursor: "c1" }), () => ({ status: 200, body: result({ buckets: larger }) }));
    await open();
    await userEvent.click(await screen.findByTestId(PICK_CAR));
    await waitFor(() => expect(status()).toMatch(/1 picked, in at least 1 bar$/));
    await userEvent.click(screen.getByTestId("analytics-show-more"));
    await waitFor(() => expect(screen.getByTestId("analytics-checked").textContent).toBe("50 of 260 bars checked for the picked asset."));
    expect(asked).toHaveLength(50);
    expect(screen.getByTestId("analytics-bucket-0").getAttribute("data-holds")).toBe("true");
  });

  it("marks the cell that holds the picked asset", async () => {
    dataset();
    members();
    paged(spatial(CELLS.slice(0, 200), "c1"), () => ({ status: 200, body: spatial(CELLS.slice(200), null) }));
    await open();
    await screen.findByRole("grid");
    await userEvent.click(await screen.findByTestId(PICK_CAR));
    await waitFor(() => expect(status()).toBe("No cell selected · 3 assets counted · 1 picked, in at least 1 cell"));
    expect(screen.getByTestId("analytics-cell-19-19").getAttribute("aria-label")).toBe("Column 20, row 20: 7, 2 assets, holds the picked asset");
  });
});

describe("the embedding map", () => {
  type Point = { asset_id: string; annotation_id: string | null; occurrence_id: string | null; key: string; label_class: string | null; x: number; y: number };
  const label = (n: number, asset_id: string, occurrence_id: string | null, label_class: string, x: number, y: number): Point => ({
    asset_id,
    annotation_id: `cccccccc-0000-4000-8000-00000000000${n}`,
    occurrence_id,
    key: `k${n}`,
    label_class,
    x,
    y,
  });
  const image = (asset_id: string, x: number, y: number): Point => ({ asset_id, annotation_id: null, occurrence_id: null, key: asset_id, label_class: null, x, y });

  // Spans 444 by 324, which the 480 by 360 plane draws at scale 1 inside its margin: (x, y) is at (18 + x, 342 - y).
  const LABELS = [
    label(1, CAR, FRAME, "vehicle", 0, 324),
    label(2, CAR, FRAME, "lane", 100, 324),
    label(3, VAN, null, "vehicle", 200, 0),
    label(4, BIKE, null, "sign", 444, 162),
    label(5, BIKE, null, "lane", 444, 162),
  ];
  const IMAGES = [image(CAR, 0, 324), image(VAN, 200, 0), image(BIKE, 444, 162)];

  function projection(kind: string, overrides: Record<string, unknown> = {}): Record<string, unknown> {
    const points = kind === "asset" ? IMAGES : LABELS;
    return {
      version: 1,
      evidence_version: 1,
      subject_id: `dataset:${DATASET}`,
      model: { model_id: "google/siglip2-base-patch16-224", revision: "a".repeat(40), preprocessing_hash: "p".repeat(64) },
      kind,
      extraction: { version: 1, context_margin: 0.1, min_side: 32, square: true, mask_outside: false },
      parameters: { method: "pca", limit: 500, k: 5, seed: 0, min_per_class: kind === "asset" ? null : 1 },
      read_only: true,
      note: "a picture",
      status: "projected",
      reason: null,
      current: points.length,
      sampled: points.length,
      stale: 2,
      unusable: 1,
      compared: points.length,
      missing: 4,
      digest: "digest-one-0123456789",
      guaranteed_classes: kind === "asset" ? null : 3,
      runtime: { visionset: "0.3.0", python: "3.13.1", algorithm: "pca-gram-power-iteration/1" },
      points,
      classes: kind === "asset" ? [] : [["lane", 2], ["sign", 1], ["vehicle", 2]].map(([name, members]) => ({ label: name, members, projected: members })),
      quality: { k: 5, trustworthiness: 0.931, explained_variance_ratio: [0.31, 0.12], converged: true },
      ...overrides,
    };
  }

  const asked: string[] = [];
  function maps(answer: (kind: string, call: number) => Answer | Promise<Answer>): void {
    asked.length = 0;
    on("GET", /\/datasets\/[^/]+\/projection$/, (url) => {
      asked.push(url.search);
      return answer(url.searchParams.get("kind") ?? "", asked.length);
    });
  }

  beforeEach(() => {
    vi.spyOn(SVGElement.prototype, "getBoundingClientRect").mockReturnValue(new DOMRect(0, 0, 480, 360));
    dataset();
    answers(result());
  });
  afterEach(() => vi.restoreAllMocks());

  async function openMap(kind: "asset" | "region" = "region"): Promise<void> {
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await openAnalytics();
    await screen.findByTestId("analytics-chart");
    await chooseMeasure("embedding-map");
    if (kind === "region") await userEvent.click(await screen.findByTestId("embedding-map-kind-region"));
  }
  async function chooseMeasure(name: string): Promise<void> {
    await userEvent.click(screen.getByTestId("analytics-metric"));
    await userEvent.click(await screen.findByTestId(`analytics-metric-${name}`));
  }
  async function filterClass(name: string): Promise<void> {
    await userEvent.click(screen.getByTestId("analytics-filter"));
    await userEvent.click(await screen.findByTestId("analytics-filter-class"));
    await userEvent.click(await screen.findByTestId(`analytics-filter-class-${name}`));
    await userEvent.keyboard("{Escape}");
  }
  const at = (clientX: number, clientY: number) => ({ target: screen.getByTestId("embedding-map-plane"), coords: { clientX, clientY } });
  async function press(x: number, y: number, shift = false): Promise<void> {
    const user = userEvent.setup();
    if (shift) await user.keyboard("{Shift>}");
    await user.pointer([{ ...at(x, y) }, { ...at(x, y), keys: "[MouseLeft]" }]);
    if (shift) await user.keyboard("{/Shift}");
  }
  async function drag(from: [number, number], to: [number, number], shift = false): Promise<void> {
    const user = userEvent.setup();
    if (shift) await user.keyboard("{Shift>}");
    await user.pointer([{ ...at(...from), keys: "[MouseLeft>]" }, at(...to), { ...at(...to), keys: "[/MouseLeft]" }]);
  }
  const point = (n: number): HTMLElement => screen.getByTestId(`embedding-point-${n}`);
  const plane = async (points: number): Promise<void> => {
    await waitFor(() => expect(within(screen.getByTestId("embedding-map-plane")).getAllByRole("option")).toHaveLength(points));
  };
  const selectedPoints = (): number[] => LABELS.map((_, n) => n).filter((n) => screen.queryByTestId(`embedding-point-${n}`)?.getAttribute("aria-selected") === "true");
  const tiles = (): string[] =>
    within(screen.getByTestId("analytics-gallery"))
      .getAllByRole("option")
      .map((one) => (one.getAttribute("data-testid") ?? "").replace("gallery-", ""));
  const CAR_FRAME = occurrenceKey({ asset_id: CAR, occurrence_id: FRAME });
  const ALONE = (asset_id: string): string => occurrenceKey({ asset_id, occurrence_id: null });

  it("draws whole images first, asks no metric while it is open and shows none of the last one's answer", async () => {
    maps((kind) => ({ status: 200, body: projection(kind) }));
    await openMap("asset");
    await plane(3);
    const metricsAsked = queried.length;
    expect(asked).toEqual(["?kind=asset"]);
    expect(screen.queryByTestId("analytics-chart")).toBeNull();
    expect(screen.queryByTestId("analytics-facts")).toBeNull();
    expect(screen.queryByTestId("analytics-status")).toBeNull();
    expect(screen.getByTestId("gallery-title").textContent).toBe("Everything on the map");
    expect(screen.getByTestId("gallery-count").textContent).toBe("3 assets");
    expect(tiles()).toEqual([ALONE(CAR), ALONE(VAN), ALONE(BIKE)]);
    expect(status()).toBe("No points selected · 3 assets on the map");
    await filterClass("lane");
    await press(218, 342);
    expect(status()).toBe("1 asset selected");
    expect(queried).toHaveLength(metricsAsked);
  });

  it("shows nothing of the last metric while the map is on its way", async () => {
    maps(() => new Promise<Answer>(() => undefined));
    await openMap("asset");
    expect(screen.getByText("Drawing the map")).toBeTruthy();
    expect(screen.queryByTestId("analytics-gallery")).toBeNull();
    expect(screen.getByTestId("gallery-none")).toBeTruthy();
    expect(status()).toBe("No points selected");
  });

  it("opens exactly the occurrences of one point, several, and a box, a shared occurrence once", async () => {
    maps((kind) => ({ status: 200, body: projection(kind) }));
    await openMap();
    await plane(5);
    expect(tiles()).toEqual([CAR_FRAME, ALONE(VAN), ALONE(BIKE)]);

    await press(219, 340);
    expect(selectedPoints()).toEqual([2]);
    expect(tiles()).toEqual([ALONE(VAN)]);
    expect(screen.getByTestId("gallery-title").textContent).toBe("1 selected label");

    await press(18, 18, true);
    expect(selectedPoints()).toEqual([0, 2]);
    expect(tiles()).toEqual([CAR_FRAME, ALONE(VAN)]);
    await press(218, 342, true);
    expect(selectedPoints()).toEqual([0]);

    await drag([5, 5], [130, 60]);
    expect(selectedPoints()).toEqual([0, 1]);
    expect(tiles()).toEqual([CAR_FRAME]);
    expect(status()).toBe("2 labels selected in 1 occurrence");
    expect(screen.getByTestId("gallery-count").textContent).toBe("1 occurrence");
    expect(screen.queryByTestId("embedding-map-box")).toBeNull();
    await drag([400, 100], [475, 200], true);
    expect(selectedPoints()).toEqual([0, 1, 3, 4]);
    expect(tiles()).toEqual([CAR_FRAME, ALONE(BIKE)]);
  });

  it("names the source and frame of an asset the map holds at two occurrences, asking about that asset only", async () => {
    const second = "bbbbbbbb-0000-4000-8000-000000000002";
    const places: string[] = [];
    on("GET", /\/assets\/[^/]+\/occurrences$/, (url) => {
      places.push(url.pathname);
      const place = (id: string, position: number) => ({ id, source_id: CLIP, position, timestamp: null, asset_id: CAR });
      return { status: 200, body: { items: [place(FRAME, 1), place(second, 8)], total: 2 } };
    });
    const points = [...LABELS, label(6, CAR, second, "vehicle", 300, 162)];
    maps((kind) => ({ status: 200, body: projection(kind, kind === "asset" ? {} : { points, current: 6, sampled: 6, compared: 6 }) }));
    await openMap();
    await plane(6);
    const names = (): (string | null)[] =>
      within(screen.getByTestId("analytics-gallery"))
        .getAllByRole("option")
        .map((one) => one.getAttribute("aria-label"));
    await waitFor(() => expect(names()).toEqual(["drive.webm, frame 1", "frame 2", "frame 3", "drive.webm, frame 8"]));
    expect(places).toHaveLength(1);
  });

  it("reaches a point under another by pressing again, and names how many overlap", async () => {
    maps((kind) => ({ status: 200, body: projection(kind) }));
    await openMap();
    await plane(5);
    await press(462, 180);
    expect(selectedPoints()).toEqual([3]);
    expect(screen.getByTestId("embedding-map-readout").textContent).toMatch(/sign, point 4 of 5.*2 points overlap here/);
    await press(462, 180);
    expect(selectedPoints()).toEqual([4]);
    await press(462, 180, true);
    expect(selectedPoints()).toEqual([3, 4]);
  });

  it("marks every point of the asset picked in the gallery, and only those", async () => {
    maps((kind) => ({ status: 200, body: projection(kind) }));
    await openMap();
    await plane(5);
    await userEvent.click(screen.getByTestId(`gallery-${CAR_FRAME}`));
    expect([0, 1, 2, 3, 4].filter((n) => point(n).getAttribute("data-holds") === "true")).toEqual([0, 1]);
    expect(point(0).getAttribute("aria-label")).toBe("vehicle, point 1 of 5, holds the picked asset");
    expect(status()).toBe("No points selected · 5 labels on the map · 1 picked, marked at 2 points");
    expect(await screen.findByTestId("analytics-remove")).toBeTruthy();
  });

  it("draws the map again without an asset removed from it", async () => {
    maps((kind, call) => ({ status: 200, body: projection(kind, call === 1 ? {} : { digest: "digest-two-0123456789", points: IMAGES.filter((one) => one.asset_id !== VAN) }) }));
    on("DELETE", /\/datasets\/[^/]+\/assets\/[^/]+$/, { status: 204 });
    await openMap("asset");
    await plane(3);
    await userEvent.click(screen.getByTestId(`gallery-${ALONE(VAN)}`));
    await userEvent.click(await screen.findByTestId("analytics-remove"));
    await userEvent.click(await screen.findByTestId("remove-asset-submit"));
    await plane(2);
    expect(tiles()).toEqual([ALONE(CAR), ALONE(BIKE)]);
    expect(screen.getByTestId("embedding-map-redrawn")).toBeTruthy();
  });

  it("holds the pointer from the press, so a release outside the plane still ends the box", async () => {
    maps((kind) => ({ status: 200, body: projection(kind) }));
    await openMap();
    await plane(5);
    const capture = vi.fn();
    Object.assign(screen.getByTestId("embedding-map-plane"), { setPointerCapture: capture });
    await userEvent.setup().pointer([{ ...at(5, 5), keys: "[MouseLeft>]" }]);
    expect(capture).toHaveBeenCalledTimes(1);
  });

  it("walks from one tab stop, selects, adds, and clears from the keyboard", async () => {
    maps((kind) => ({ status: 200, body: projection(kind) }));
    await openMap();
    await plane(5);
    expect(within(screen.getByTestId("embedding-map-plane")).getAllByRole("option").filter((one) => one.getAttribute("tabindex") === "0")).toEqual([point(0)]);
    point(0).focus();
    const walk = async (keys: string, to: number): Promise<void> => {
      await userEvent.keyboard(keys);
      expect(document.activeElement, keys).toBe(point(to));
      expect(point(to).getAttribute("tabindex")).toBe("0");
    };
    await walk("{ArrowRight}", 1);
    expect(screen.getByTestId("embedding-map-focus").getAttribute("transform")).toBe(point(1).getAttribute("transform"));
    await walk("{ArrowDown}", 2);
    await walk("{End}", 4);
    await walk("{ArrowLeft}", 3);
    await walk("{ArrowRight}", 4);
    await walk("{Home}", 0);
    await walk("{PageDown}", 1);
    await walk("{PageUp}", 0);
    await userEvent.keyboard("{Enter}");
    expect(selectedPoints()).toEqual([0]);
    await userEvent.keyboard("{ArrowRight}{Shift>} {/Shift}");
    expect(selectedPoints()).toEqual([0, 1]);
    await userEvent.keyboard("{Shift>}{Enter}{/Shift}");
    expect(selectedPoints()).toEqual([0]);
    await userEvent.keyboard("{Escape}");
    expect(selectedPoints()).toEqual([]);
    expect(status()).toMatch(/^No points selected/);
  });

  it("goes to the nearest point in a direction, and stays where there is none", () => {
    const spots = spotsOf([label(1, CAR, null, "a", 0, 0), label(2, CAR, null, "b", 10, 9), label(3, CAR, null, "c", 30, 0), label(4, CAR, null, "d", 12, -40)]);
    const from = (id: string): number => spots.findIndex((one) => one.point.label_class === id);
    expect(spots[stepSpot(spots, from("a"), "right")]?.point.label_class).toBe("b");
    expect(spots[stepSpot(spots, from("a"), "down")]?.point.label_class).toBe("d");
    expect(spots[stepSpot(spots, from("c"), "left")]?.point.label_class).toBe("b");
    expect(stepSpot(spots, from("a"), "left")).toBe(from("a"));
    expect(spotsOf([label(1, CAR, null, "a", 3, 3)])[0]).toMatchObject({ x: 240, y: 180 });

    // Nearer, but more below than beside.
    const steep = spotsOf([label(1, CAR, null, "a", 0, 0), label(2, CAR, null, "b", 5, -8), label(3, CAR, null, "c", 12, 0)]);
    expect(steep[stepSpot(steep, 0, "right")]?.point.label_class).toBe("c");
    const covered = spotsOf([label(1, CAR, null, "a", 0, 0), label(2, CAR, null, "b", 0, 0), label(3, CAR, null, "c", 12, 0)]);
    expect([stepSpot(covered, 2, "left"), stepSpot(covered, 1, "left"), stepSpot(covered, 0, "right"), stepSpot(covered, 1, "right")]).toEqual([1, 0, 1, 2]);
  });

  it("dims the points of other classes and counts the ones that match, keeping the selection", async () => {
    maps((kind) => ({ status: 200, body: projection(kind) }));
    await openMap();
    await plane(5);
    await press(218, 342);
    await userEvent.click(screen.getByTestId(`gallery-${ALONE(VAN)}`));
    await filterClass("lane");
    expect(screen.getByTestId("analytics-picked")).toBeTruthy();
    expect([0, 1, 2, 3, 4].filter((n) => point(n).getAttribute("data-dimmed") === "true")).toEqual([0, 2, 3]);
    expect(screen.getByTestId("embedding-map-filters").textContent).toBe("2 of 5 points are labeled lane. The others are dimmed, not removed.");
    expect(selectedPoints()).toEqual([2]);
    expect(asked).toHaveLength(2);
    await userEvent.click(screen.getByTestId("embedding-map-kind-asset"));
    await plane(3);
    expect(screen.getByTestId("embedding-map-filters").textContent).toMatch(/class filter does not apply here/);
    expect([0, 1, 2].some((n) => point(n).hasAttribute("data-dimmed"))).toBe(false);
  });

  it("says the shape filter does not apply", async () => {
    maps((kind) => ({ status: 200, body: projection(kind) }));
    await openMap();
    await plane(5);
    await userEvent.click(screen.getByTestId("analytics-filter"));
    await userEvent.click(await screen.findByTestId("analytics-filter-geometry"));
    await userEvent.click(await screen.findByTestId("analytics-filter-geometry-bbox"));
    await userEvent.keyboard("{Escape}");
    expect(screen.getByTestId("embedding-map-filters").textContent).toMatch(/shape filter does not apply to the map/);
  });

  it("drops the selection and the pick on Clear, Reset, another kind and another measure", async () => {
    maps((kind) => ({ status: 200, body: projection(kind) }));
    await openMap();
    await plane(5);
    await press(18, 18);
    await userEvent.click(screen.getByTestId("analytics-clear-selection"));
    expect(selectedPoints()).toEqual([]);

    await press(18, 18);
    await filterClass("lane");
    await userEvent.click(screen.getByTestId("analytics-reset"));
    expect(selectedPoints()).toEqual([]);
    expect(screen.queryByTestId("analytics-chip-class")).toBeNull();
    expect(screen.getByTestId("embedding-map-kind-region").getAttribute("data-state")).toBe("on");

    await press(18, 18);
    await userEvent.click(screen.getByTestId(`gallery-${CAR_FRAME}`));
    await userEvent.click(screen.getByTestId("embedding-map-kind-asset"));
    await plane(3);
    expect(status()).toBe("No points selected · 3 assets on the map");

    await press(18, 18);
    await chooseMeasure("class_counts");
    expect(await screen.findByTestId("analytics-chart")).toBeTruthy();
    expect(status()).toBe("No bar selected · 3 assets counted");
    await chooseMeasure("embedding-map");
    await plane(3);
    expect(status()).toBe("No points selected · 3 assets on the map");
  });

  it("says the map was drawn again and drops the selection when a check finds another drawing, and only then", async () => {
    maps((kind, call) => ({ status: 200, body: projection(kind, call <= 3 ? {} : { digest: "digest-two", points: LABELS.slice(0, 3) }) }));
    await openMap();
    await plane(5);
    await press(18, 18);
    await userEvent.click(screen.getByTestId("embedding-map-check"));
    await waitFor(() => expect(asked).toHaveLength(3));
    await waitFor(() => expect(screen.getByTestId("embedding-map-freshness").textContent).toMatch(/^Checked/));
    expect(selectedPoints()).toEqual([0]);
    expect(screen.queryByTestId("embedding-map-redrawn")).toBeNull();

    await userEvent.click(screen.getByTestId("embedding-map-check"));
    expect((await screen.findByTestId("embedding-map-redrawn")).textContent).toMatch(/dataset changed, so the map was drawn again/);
    await plane(3);
    expect(selectedPoints()).toEqual([]);
    expect(status()).toBe("The dataset changed and the map was drawn again · No points selected · 3 labels on the map");
    // Three points span 200 across, so the first is drawn 140 from the left.
    await press(140, 18);
    expect(selectedPoints()).toEqual([0]);
    expect(screen.queryByTestId("embedding-map-redrawn")).toBeNull();
  });

  it.each([
    ["parameters", { parameters: { method: "pca", limit: 500, k: 5, seed: 1, min_per_class: null } }],
    ["runtime", { runtime: { visionset: "0.3.1", python: "3.13.1", algorithm: "pca-gram-power-iteration/1" } }],
  ])("takes other %s for another drawing", async (_name, changed) => {
    maps((kind, call) => ({ status: 200, body: projection(kind, call === 1 ? {} : changed) }));
    await openMap("asset");
    await plane(3);
    await userEvent.click(screen.getByTestId("embedding-map-check"));
    expect(await screen.findByTestId("embedding-map-redrawn")).toBeTruthy();
  });

  it("says a map may be out of date while it is read again and when that failed, and tries again", async () => {
    let release: (answer: Answer) => void = () => undefined;
    maps((kind, call) => (call === 2 ? new Promise<Answer>((resolve) => (release = resolve)) : { status: 200, body: projection(kind) }));
    await openMap("asset");
    await plane(3);
    await userEvent.click(screen.getByTestId("embedding-map-check"));
    await waitFor(() => expect(screen.getByTestId("embedding-map-freshness").textContent).toMatch(/Checking for changes.*may be out of date/));
    release({ status: 404, body: { code: "DATASET_NOT_FOUND", message: "gone" } });
    await waitFor(() => expect(screen.getByTestId("embedding-map-freshness").textContent).toMatch(/may be out of date: it could not be checked/));
    expect(screen.getByTestId("embedding-map-freshness").textContent).not.toMatch(/DATASET_NOT_FOUND/);
    await plane(3);
    expect(screen.getByTestId("embedding-map-check").textContent).toBe("Try again");
    await userEvent.click(screen.getByTestId("embedding-map-check"));
    await waitFor(() => expect(screen.getByTestId("embedding-map-freshness").textContent).toMatch(/^Checked/));
  });

  it("always says a distance is no similarity, and states quality, sampling and what is not on the map", async () => {
    maps((kind) => ({
      status: 200,
      body: projection(kind, { current: 1240, sampled: 500, compared: 497, unusable: 3, guaranteed_classes: 2, quality: { k: 5, trustworthiness: 0.931, explained_variance_ratio: [0.31, 0.12], converged: false } }),
    }));
    await openMap();
    await plane(5);
    expect(screen.getByTestId("embedding-map-distance").textContent).toMatch(/not a similarity score/);
    expect(screen.getByTestId("embedding-map-sample").textContent).toMatch(/497 of 1,240 current vectors drawn: a seeded sample/);
    expect(screen.getByTestId("embedding-map-sample").textContent).toMatch(/Only 2 of 3 classes were sure of a place/);
    expect(screen.getByTestId("embedding-map-gaps").textContent).toBe("2 out of date · 4 missing · 3 could not be compared");
    expect(screen.getByTestId("embedding-map-trust").textContent).toMatch(/^0\.93, where 1 means/);
    expect(screen.getByTestId("embedding-map-variance").textContent).toMatch(/^43\.0% .*31\.0% left to right, 12\.0% up and down/);
    expect(screen.getByTestId("embedding-map-unconverged").textContent).toMatch(/not settled/);
  });

  it("says nothing about a sample or an unsettled plane when there is neither", async () => {
    maps((kind) => ({ status: 200, body: projection(kind) }));
    await openMap();
    await plane(5);
    expect(screen.queryByTestId("embedding-map-sample")).toBeNull();
    expect(screen.queryByTestId("embedding-map-unconverged")).toBeNull();
    expect(screen.getByTestId("embedding-map-distance")).toBeTruthy();
  });

  it.each([
    ["none are stored", { current: 0, stale: 0, compared: 0 }, /No vectors to draw yet\..*visionset embed run --assets/],
    ["all are out of date", { current: 0, stale: 3, compared: 0 }, /No current vectors to draw\..*out of date/],
    ["too few compare", { current: 4, compared: 4 }, /Too few vectors to draw\..*at least 11 vectors that can be compared, and there are 4/],
    ["none differ", { current: 12, compared: 12 }, /The vectors do not differ\..*All 12 vectors point the same way/],
  ])("explains an empty map when %s", async (_name, counts, expected) => {
    maps((kind) => ({ status: 200, body: projection(kind, { status: "not_enough_vectors", reason: "a terminal's sentence", points: [], quality: null, sampled: counts.current, ...counts }) }));
    await openMap("asset");
    expect((await screen.findByTestId("embedding-map-empty")).textContent).toMatch(expected);
    expect(screen.queryByTestId("embedding-map-plane")).toBeNull();
    expect(screen.getByTestId("embedding-map-gaps")).toBeTruthy();
    expect(screen.getByTestId("gallery-none")).toBeTruthy();
  });

  it("says a refusal in words, and tries again", async () => {
    maps((kind, call) => (call === 1 ? { status: 404, body: { code: "DATASET_NOT_FOUND", message: "gone" } } : { status: 200, body: projection(kind) }));
    await openMap("asset");
    const retry = await within(screen.getByTestId("analytics-chart-pane")).findByRole("button", { name: "Try again" });
    expect(screen.getByTestId("analytics-chart-pane").textContent).not.toMatch(/DATASET_NOT_FOUND/);
    expect(screen.getByTestId("gallery-none")).toBeTruthy();
    await userEvent.click(retry);
    await plane(3);
  });

  it("says a release has no map, and asks for none", async () => {
    maps((kind) => ({ status: 200, body: projection(kind) }));
    handlers.unshift((request, url) => (request.method === "GET" && /\/releases$/.test(url.pathname) ? { status: 200, body: { items: [RELEASE_ROW], total: 1 } } : undefined));
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await userEvent.click(await screen.findByTestId("version-v1"));
    await openAnalytics();
    await screen.findByTestId("analytics-chart");
    await chooseMeasure("embedding-map");
    expect((await screen.findByTestId("embedding-map-unsupported")).textContent).toMatch(/A release has no embedding map\..*dataset as it stands/);
    expect(screen.queryByTestId("embedding-map-kind")).toBeNull();
    expect(screen.getByTestId("gallery-none")).toBeTruthy();
    expect(asked).toEqual([]);
  });
});

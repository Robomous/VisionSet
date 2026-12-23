/**
 * The Dataset's Analytics view: reached from the wall's switch, withheld with its
 * reason where a version holds nothing, and one selection in two directions —
 * a bar selects the occurrences its token resolves to, and an occurrence picked
 * in the gallery marks the bars whose tokens hold its asset. Every answer here is
 * the server's: the stubs below resolve tokens, the view never decides membership.
 */

import { cleanup, screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DatasetScreen } from "./DatasetScreen";
import { analyticsReducer, INITIAL_ANALYTICS, occurrenceKey, queryBody } from "./dataset/analytics/analyticsState";
import { coverageNoun } from "./dataset/analytics/analyticsWords";
import { visionSetQueryClient } from "../data/queryClient";
import { renderWithData } from "../testing/dataHarness";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const DATASET = "22222222-2222-4222-8222-222222222222";
const CAR = "aaaaaaaa-0000-4000-8000-000000000001";
const VAN = "aaaaaaaa-0000-4000-8000-000000000002";
const BIKE = "aaaaaaaa-0000-4000-8000-000000000003";
const FRAME = "bbbbbbbb-0000-4000-8000-000000000001";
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

function on(method: string, pattern: RegExp, answer: Answer | ((url: URL, body: unknown) => Answer | Promise<Answer>)): void {
  handlers.push((request, url, body) => {
    if (request.method !== method || !pattern.test(url.pathname)) return undefined;
    return typeof answer === "function" ? answer(url, body) : answer;
  });
}

beforeEach(() => {
  handlers = [];
  queried.length = 0;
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
const TOKENS: Record<string, readonly { asset_id: string; occurrence_id: string | null }[]> = {
  "tok-all": [
    { asset_id: CAR, occurrence_id: FRAME },
    { asset_id: VAN, occurrence_id: null },
    { asset_id: BIKE, occurrence_id: null },
  ],
  "tok-vehicle": [
    { asset_id: CAR, occurrence_id: FRAME },
    { asset_id: VAN, occurrence_id: null },
  ],
  "tok-lane": [
    { asset_id: CAR, occurrence_id: FRAME },
    { asset_id: BIKE, occurrence_id: null },
  ],
  "tok-sign": [{ asset_id: BIKE, occurrence_id: null }],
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
    return { status: 200, body: { items, total: items.length } };
  });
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
    expect(screen.getByTestId("gallery-count").textContent).toBe("1 occurrence");
    expect(status()).toBe("sign: 1 asset selected");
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
    expect((screen.getByTestId("analytics-reset") as HTMLButtonElement).disabled).toBe(true);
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
    expect(screen.queryByTestId("analytics-about-details")).toBeNull();
    await userEvent.click(screen.getByTestId("analytics-about-toggle"));
    const about = await screen.findByTestId("analytics-about-details");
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
      return { status: 200, body: { items: [{ asset_id: holders.includes(key) ? CAR : VAN, occurrence_id: null }], total: 1 } };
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

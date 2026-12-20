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
    { name: "review_status_breakdown", unit: "assets", group_by: [], available: false, reason: "review progress is per-job evidence" },
    { name: "image_quality_distribution", unit: "assets", group_by: ["sharpness", "brightness", "contrast", "clipped_fraction", "short_edge"], available: true, reason: null },
    { name: "embedding_score_distribution", unit: "assets", group_by: ["uniqueness", "representativeness", "outlier_score"], available: true, reason: null },
    { name: "split_leakage", unit: "groups", group_by: ["split_pair"], available: true, reason: null },
  ],
  total: 6,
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
    const withheld = await screen.findByTestId("analytics-metric-review_status_breakdown");
    expect(withheld.getAttribute("aria-disabled")).toBe("true");
    expect(withheld.textContent).toMatch(/Review progress.*Review progress is per-job evidence\./);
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

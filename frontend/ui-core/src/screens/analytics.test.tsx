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
  ],
  total: 3,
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

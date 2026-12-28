/**
 * Saved curation views in the Dataset's Analytics view: saved from what is
 * measured, opened on the version they were saved for, and reviewed in a sheet.
 * The server stub keeps the views, so what is asserted is what was sent.
 */

import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DatasetScreen } from "./DatasetScreen";
import { INITIAL_ANALYTICS, type AnalyticsViewState } from "./dataset/analytics/analyticsState";
import { restoredState, savedBucket, specOf } from "./dataset/analytics/savedViewSpec";
import type { AnalyticsResult } from "./analyticsQueries";
import type { CurationSpec } from "./curationViewQueries";
import { renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const DATASET = "22222222-2222-4222-8222-222222222222";
const RELEASE = "33333333-3333-4333-8333-333333333333";
const GONE = "44444444-4444-4444-8444-444444444444";
const CAR = "aaaaaaaa-0000-4000-8000-000000000001";
const VAN = "aaaaaaaa-0000-4000-8000-000000000002";
const WHEN = "2026-07-31T10:00:00.000000Z";
const MODEL = { model_id: "m", revision: "r", preprocessing_hash: "p" };

type Json = Record<string, unknown>;
type Answer = { readonly status: number; readonly body?: unknown };

interface Stored {
  name: string;
  mode: "query" | "frozen";
  number: number;
  spec: Json;
  freshness: "fresh" | "stale" | "missing";
  computed: boolean;
  items: Json[];
  coverage?: Json;
}

let views: Stored[] = [];
let releases: Json[] = [];
let sent: { method: string; path: string; body: Json | null }[] = [];
let refuse: ((method: string, path: string) => Answer | undefined) | null = null;
let answer: (body: Json) => Json = () => result();

function spec(overrides: Json = {}, parameters: Json = {}): Json {
  return {
    version: 1,
    kind: "analytics_selection",
    scope: { kind: "dataset", id: DATASET },
    filters: { classes: [], geometry_kinds: [], splits: [] },
    sort: "ranked",
    thresholds: {},
    weights: {},
    seed: null,
    parameters: { metric: "class_counts", group_by: null, bucket: null, bins: 20, mode: "read", ...parameters },
    embedding_model: null,
    ...overrides,
  };
}

function item(asset: string, status = "pending"): Json {
  return { position: 0, key: `${asset}/-`, asset_id: asset, occurrence_id: null, annotation_id: null, related_asset_id: null, group: null, score: null, status, status_at: null };
}

function stored(name: string, overrides: Partial<Stored> = {}): Stored {
  return { name, mode: "query", number: 2, spec: spec(), freshness: "fresh", computed: true, items: [item(CAR), item(VAN)], ...overrides };
}

const viewOut = (one: Stored): Json => ({ id: GONE.replace(/4444$/, String(1000 + views.indexOf(one))), project_id: PROJECT, name: one.name, created_at: WHEN, updated_at: WHEN, revisions: one.number });
const revisionOut = (one: Stored): Json => ({
  id: GONE,
  view_id: GONE,
  number: one.number,
  mode: one.mode,
  spec: one.spec,
  spec_digest: "d",
  evidence: one.computed ? { scope: "a", algorithm: "b" } : null,
  result_digest: one.computed ? "r" : null,
  coverage: one.coverage ?? null,
  items: one.computed ? one.items.length : 0,
  created_at: WHEN,
});

function detailOut(one: Stored, url: URL): Json {
  const status = url.searchParams.get("status");
  const held = one.computed ? one.items : [];
  const shown = status === null ? held : held.filter((it) => it["status"] === status);
  const count = (which: string): number => held.filter((it) => it["status"] === which).length;
  const offset = Number(url.searchParams.get("offset") ?? 0);
  return {
    view: viewOut(one),
    revision: revisionOut(one),
    freshness: one.computed ? one.freshness : "missing",
    evidence: [
      { component: "scope", status: one.computed ? one.freshness : "missing", stored: one.computed ? "a" : null, current: "c" },
      { component: "algorithm", status: one.computed ? "fresh" : "missing", stored: one.computed ? "b" : null, current: "b" },
    ],
    counts: { pending: count("pending"), reviewed: count("reviewed"), skipped: count("skipped") },
    items: shown.slice(offset, offset + Number(url.searchParams.get("limit") ?? 50)),
    total: shown.length,
  };
}

function curation(method: string, path: string, url: URL, body: Json | null): Answer | undefined {
  const at = path.indexOf("/curation-views");
  if (at < 0) return undefined;
  const [, name, act] = path.slice(at + 1).split("/");
  if (name === undefined) {
    if (method === "GET") return { status: 200, body: { items: views.map(viewOut), total: views.length } };
    const made = stored(String(body?.["name"]), { number: 1, computed: false, spec: body?.["spec"] as Json });
    views.push(made);
    return { status: 201, body: { view: viewOut(made), revision: { ...revisionOut(made), spec: spec() } } };
  }
  const one = views.find((view) => view.name === name);
  if (one === undefined) return { status: 404, body: { code: "CURATION_VIEW_NOT_FOUND", message: "kernel words" } };
  if (method === "DELETE") {
    views = views.filter((view) => view !== one);
    return { status: 204 };
  }
  if (act === "item-status") {
    const marked = one.items.find((it) => it["key"] === body?.["key"]) as Json;
    marked["status"] = body?.["status"];
    return { status: 200, body: marked };
  }
  if (act !== undefined) {
    one.number += 1;
    one.computed = true;
    one.freshness = "fresh";
    if (act === "freeze") one.mode = "frozen";
    return { status: 200, body: { view: viewOut(one), revision: revisionOut(one) } };
  }
  return { status: 200, body: detailOut(one, url) };
}

function bucket(key: string, facet: string | null = null): Json {
  return { key, value: 2, assets: 1, per_asset: null, selection: { token: `tok-${key}`, assets: 1 }, facet };
}

function result(overrides: Json = {}): Json {
  return {
    schema_version: 1,
    scope: { kind: "dataset", id: DATASET, evidence_revision: "rev", computed_at: WHEN },
    metric: "class_counts",
    status: "available",
    reason: null,
    unit: "annotations",
    group_by: "class",
    denominator: { name: "annotations", value: 4 },
    denominators: [],
    coverage: { total: 2, measured: 2, missing: 0, stale: 0 },
    provenance: { algorithm: "class_counts", version: 1, params_hash: "p", thresholds: null, embedding_model: null },
    buckets: [bucket("vehicle"), bucket("lane")],
    histogram: null,
    next_cursor: null,
    quantiles: [],
    quantile_rows: 0,
    selection: { token: "tok-all", assets: 2 },
    ...overrides,
  };
}

function served(method: string, path: string, body: Json | null): Answer | undefined {
  if (method === "POST" && path.endsWith("/analytics/query")) return { status: 200, body: answer(body ?? {}) };
  if (path.endsWith("/dataset")) return { status: 200, body: { id: DATASET, project_id: PROJECT, name: "highway", description: null } };
  if (path.endsWith("/stats")) {
    return { status: 200, body: { dataset_id: DATASET, asset_count: 2, annotated_asset_count: 2, annotation_count: 4, sequenced_asset_count: 0, group_labelled_asset_count: 0, classes: [{ label_class: "vehicle", annotations: 2, assets: 1 }] } };
  }
  if (path.endsWith("/releases")) return { status: 200, body: { items: releases, total: releases.length } };
  if (path.endsWith("/analytics/metrics")) {
    return { status: 200, body: { items: [{ name: "class_counts", unit: "annotations", group_by: ["class", "geometry_kind"], available: true, reason: null }], total: 1 } };
  }
  if (path.endsWith("/occurrences")) return { status: 200, body: { items: [{ asset_id: CAR, occurrence_id: null, source_id: null, position: null }], total: 1, assets: 1 } };
  const asset = /\/projects\/[^/]+\/assets\/([^/]+)$/.exec(path)?.[1];
  if (asset === undefined) return undefined;
  return {
    status: 200,
    body: {
      id: asset, project_id: PROJECT, modality: "image", point_cloud: null, group_label: null, has_depth: false, content_hash: "0".repeat(64), width: 640, height: 480,
      format: "png", source_id: null, frame_index: asset === CAR ? 1 : 2, frame_timestamp: null, thumbnail_hash: null, ingested_at: WHEN,
    },
  };
}

beforeEach(() => {
  views = [];
  releases = [];
  sent = [];
  refuse = null;
  answer = () => result();
  stubResizeObserver();
  vi.stubGlobal("fetch", async (request: Request) => {
    const url = new URL(request.url);
    const path = decodeURIComponent(url.pathname);
    const text = request.method === "GET" ? "" : await request.clone().text();
    const body = text === "" ? null : (JSON.parse(text) as Json);
    if (path.includes("/curation-views") || path.endsWith("/analytics/query")) sent.push({ method: request.method, path, body });
    const got = refuse?.(request.method, path) ?? curation(request.method, path, url, body) ?? served(request.method, path, body);
    const { status, body: said } = got ?? { status: 500, body: { code: "NO_STUB", message: request.url } };
    return new Response(status === 204 ? null : JSON.stringify(said), { status, headers: { "content-type": "application/json" } });
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const press = async (testId: string): Promise<void> => userEvent.click(await screen.findByTestId(testId));
const said = async (words: RegExp): Promise<void> => waitFor(() => expect(screen.getByTestId("saved-views-said").textContent).toMatch(words));
const posted = (end: string): (Json | null)[] => sent.filter((one) => one.method === "POST" && one.path.endsWith(end)).map((one) => one.body);

async function openAnalytics(): Promise<void> {
  renderWithData(<DatasetScreen projectId={PROJECT} />);
  await press("dataset-view-analytics");
  await screen.findByTestId("analytics-bucket-0");
}

async function openView(name: string): Promise<void> {
  await openAnalytics();
  await press("saved-views-trigger");
  await press(`saved-view-${name}`);
  await screen.findByTestId("saved-view-detail");
}

function release(tag: string): Json {
  return { id: RELEASE, dataset_id: DATASET, tag, manifest_hash: "abc", schema_version: 3, asset_count: 2, annotation_count: 4, split: null, created_at: WHEN, visionset_version: "0", unreviewed_asset_count: 0, excluded_estimated_depth_count: 0 };
}

describe("saving a view", () => {
  it("says what is kept and any refusal in words, sends what is measured with the selected bar, and is withheld on the map", async () => {
    await openAnalytics();
    await press("analytics-bucket-1");
    await press("save-view");
    expect(document.activeElement).toBe(screen.getByTestId("save-view-name"));
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId("save-view")));
    await press("save-view");
    expect(screen.getByTestId("save-view-summary").textContent).toMatch(/Working copy.*Label counts.*only lane/);
    await userEvent.type(screen.getByTestId("save-view-name"), "lanes");
    refuse = (method, path) => (method === "POST" && path.endsWith("/curation-views") ? { status: 409, body: { code: "CURATION_VIEW_NAME_TAKEN", message: `project ${PROJECT} already has one` } } : undefined);
    await press("save-view-submit");
    expect((await screen.findByTestId("save-view-error")).textContent).toBe("This project already has a saved view with that name — choose another.");
    refuse = null;
    sent = [];
    fireEvent.click(screen.getByTestId("save-view-submit"));
    fireEvent.click(screen.getByTestId("save-view-submit"));
    await waitFor(() => expect(screen.getByTestId("analytics-said").textContent).toContain("Saved lanes."));
    expect(posted("/curation-views")).toEqual([
      {
        name: "lanes",
        mode: "query",
        spec: expect.objectContaining({
          kind: "analytics_selection",
          scope: { kind: "dataset", id: DATASET },
          parameters: { metric: "class_counts", group_by: null, bucket: "lane", bins: 20, mode: "read" },
        }),
      },
    ]);

    await userEvent.click(screen.getByTestId("analytics-metric"));
    await press("analytics-metric-embedding-map");
    expect((await screen.findByTestId("save-view-withheld")).textContent).toMatch(/cannot be saved/);
    expect(screen.getByTestId<HTMLButtonElement>("save-view").disabled).toBe(true);
  });

  it("saves everything counted only once the person agrees, when another bar shares the key", async () => {
    answer = () => result({ buckets: [bucket("vehicle", "verified"), bucket("vehicle", "unreviewed")] });
    await openAnalytics();
    await press("analytics-bucket-1");
    await press("save-view");
    await userEvent.type(screen.getByTestId("save-view-name"), "v");
    expect(screen.getByTestId("save-view-unclear").textContent).toMatch(/Another bar in this answer has the same key/);
    expect(screen.getByTestId<HTMLButtonElement>("save-view-submit").disabled).toBe(true);
    await press("save-view-widen");
    await press("save-view-submit");
    await waitFor(() => expect(posted("/curation-views")).toHaveLength(1));
    expect(posted("/curation-views")[0]).toMatchObject({ spec: { parameters: { bucket: null } } });
  });
});

describe("the spec, both ways", () => {
  const scope = { kind: "dataset", id: DATASET } as const;
  const selected = (key: string, facet = ""): AnalyticsViewState => ({ ...INITIAL_ANALYTICS, bucket: { id: `${key}\u0000${facet}`, label: key, token: "t", assets: 1 } });

  it("gives back the same question for every measure's own settings", () => {
    for (const metric of ["class_counts", "image_quality_distribution", "embedding_score_distribution"] as const) {
      const state: AnalyticsViewState = { ...INITIAL_ANALYTICS, metric, filters: { labelClass: "lane", geometry: "bbox", split: "val" } };
      const sentSpec = specOf(scope, state, "3");
      const read = { ...sentSpec, seed: null, embedding_model: sentSpec.embedding_model === null ? null : MODEL } as CurationSpec;
      const back = restoredState("v", read);
      expect(back.blocked).toBeNull();
      expect(back.state).toMatchObject({ metric, filters: state.filters, saved: { bucket: "3", step: "seeking" } });
      expect(specOf(scope, back.state as AnalyticsViewState, "3")).toEqual(sentSpec);
    }
  });

  it("never names a bar whose key could belong to another", () => {
    const answered = (overrides: Json): AnalyticsResult => result(overrides) as unknown as AnalyticsResult;
    expect(savedBucket(INITIAL_ANALYTICS, answered({}))).toEqual({ kind: "none" });
    expect(savedBucket(selected("lane"), answered({}))).toEqual({ kind: "one", key: "lane" });
    expect(savedBucket(selected("lane"), answered({ next_cursor: "more" }))).toEqual({ kind: "unclear", why: "partial" });
    expect(savedBucket(selected("lane"), undefined)).toEqual({ kind: "unclear", why: "partial" });
    expect(savedBucket(selected("a", "x"), answered({ buckets: [bucket("a", "x"), bucket("a", "y")] }))).toEqual({ kind: "unclear", why: "shared" });
  });

  it("refuses to open what Analytics would answer differently", () => {
    const refused: Record<string, Json> = {
      "another kind": spec({ kind: "near_duplicates", parameters: {}, embedding_model: MODEL }),
      "two classes": spec({ filters: { classes: ["a", "b"], geometry_kinds: [], splits: [] } }),
      "other bins": spec({}, { bins: 5 }),
      "another mode": spec({}, { mode: "compute" }),
      "a model this measure does not read": spec({ embedding_model: MODEL }),
      "a later spec version": spec({ version: 2 }),
    };
    for (const [what, given] of Object.entries(refused)) {
      expect(restoredState("v", given as unknown as CurationSpec).blocked, what).toMatch(/\w/);
    }
  });
});

describe("opening a view", () => {
  it("restores the measure, grouping, filter and bar on the same version, and gives the focus back", async () => {
    views = [stored("lanes", { spec: spec({ filters: { classes: ["vehicle"], geometry_kinds: [], splits: [] } }, { group_by: "class", bucket: "lane" }) })];
    await openView("lanes");
    await press("saved-view-open");
    await waitFor(() => expect(screen.getByTestId("analytics-said").textContent).toContain("Opened lanes."));
    expect(screen.getByTestId("gallery-title").textContent).toBe("lane");
    expect(screen.getByTestId("analytics-chip-class").textContent).toContain("vehicle");
    expect(posted("/analytics/query").at(-1)).toMatchObject({ group_by: "class", filters: { classes: ["vehicle"] } });
    await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId("saved-views-trigger")));
    expect(screen.queryByRole("tooltip")).toBeNull();
  });

  it("switches to the release it was saved for, once: coming back starts afresh", async () => {
    releases = [release("v1")];
    views = [stored("frozen-lanes", { spec: spec({ scope: { kind: "release", id: RELEASE } }, { bucket: "lane" }) })];
    await openView("frozen-lanes");
    expect(screen.getByTestId("saved-view-version").textContent).toBe("v1");
    await press("saved-view-open");
    await waitFor(() => expect(screen.getByTestId("analytics-view").getAttribute("aria-label")).toBe("Analytics of v1"));
    await waitFor(() => expect(screen.getByTestId("gallery-title").textContent).toBe("lane"));
    expect(sent.some((one) => one.path === `/releases/${RELEASE}/analytics/query`)).toBe(true);

    await press("dataset-view-images");
    await press("dataset-view-analytics");
    await screen.findByTestId("analytics-bucket-0");
    expect(screen.queryByTestId("analytics-said")).toBeNull();
    expect(screen.getByTestId("gallery-title").textContent).toBe("Everything counted");
  });

  it("names a reopened histogram bar as the chart did", async () => {
    answer = () => result({ metric: "image_dimensions", group_by: null, buckets: [bucket("0"), bucket("1")], histogram: { counts: [2, 2], edges: [0, 10, 20] } });
    views = [stored("wide", { spec: spec({}, { metric: "image_dimensions", bucket: "1" }) })];
    await openView("wide");
    await press("saved-view-open");
    await waitFor(() => expect(screen.getByTestId("analytics-said").textContent).toContain("Opened wide."));
    const reopened = screen.getByTestId("gallery-title").textContent;
    await press("analytics-bucket-0");
    await press("analytics-bucket-1");
    expect(screen.getByTestId("gallery-title").textContent).toBe(reopened);
  });

  it("reads further pages for the saved bar, and says when no page holds it", async () => {
    answer = (body) => (body["cursor"] === null ? result({ next_cursor: "p2" }) : result({ buckets: [bucket("sign")] }));
    views = [stored("signs", { spec: spec({}, { bucket: "sign" }) }), stored("cones", { spec: spec({}, { bucket: "cone" }) })];
    await openView("signs");
    await press("saved-view-open");
    await waitFor(() => expect(screen.getByTestId("gallery-title").textContent).toBe("sign"));

    await press("saved-views-trigger");
    await press("saved-view-cones");
    await press("saved-view-open");
    await waitFor(() => expect(screen.getByTestId("analytics-said").textContent).toMatch(/cone, is not in this answer any more, so everything counted is shown/));
    expect(screen.getByTestId("gallery-title").textContent).toBe("Everything counted");
  });

  it("withholds opening a view Analytics cannot show or whose release is gone, and still lists its items", async () => {
    views = [stored("dups", { spec: spec({ kind: "near_duplicates", parameters: {}, embedding_model: MODEL }) }), stored("old", { spec: spec({ scope: { kind: "release", id: GONE } }) })];
    await openView("dups");
    expect(screen.getByTestId<HTMLButtonElement>("saved-view-open").disabled).toBe(true);
    expect(screen.getByTestId("saved-view-withheld").textContent).toMatch(/cannot draw this kind of view/);
    expect(within(screen.getByTestId("saved-view-items")).getAllByRole("listitem")).toHaveLength(2);
    await press("saved-views-back");
    await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId("saved-view-dups")));
    await press("saved-view-old");
    expect((await screen.findByTestId("saved-view-withheld")).textContent).toMatch(/release this view was saved for is not here any more/);
  });
});

describe("a view's result", () => {
  it("computes nothing by being read, says a refused run in words, runs on request, and withholds Run once frozen", async () => {
    views = [stored("lanes", { number: 1, computed: false })];
    refuse = (_method, path) => (path.endsWith("/run") ? { status: 409, body: { code: "CURATION_VIEW_FROZEN", message: "revision 2 of 'lanes' is frozen" } } : undefined);
    await openView("lanes");
    expect(screen.getByTestId("saved-view-freshness").textContent).toContain("Not run yet");
    expect(screen.queryByTestId("saved-view-items")).toBeNull();
    expect(posted("/run").length + posted("/freeze").length).toBe(0);
    await press("saved-view-run");
    expect((await screen.findByTestId("saved-view-compute-error")).textContent).toMatch(/^This view's result is frozen/);

    refuse = null;
    sent = [];
    fireEvent.click(screen.getByTestId("saved-view-run"));
    fireEvent.click(screen.getByTestId("saved-view-run"));
    await said(/^Ran lanes: 2 items, kept as revision 2\.$/);
    expect(await screen.findByTestId("saved-view-items")).toBeTruthy();
    expect(posted("/run")).toHaveLength(1);

    await press("saved-view-freeze");
    await said(/^Froze lanes: 2 items, kept as revision 3\.$/);
    expect((await screen.findByTestId("saved-view-frozen")).textContent).toMatch(/Freeze it again/);
    expect(screen.getByTestId<HTMLButtonElement>("saved-view-run").disabled).toBe(true);
    expect(screen.getByTestId("saved-view-freeze").textContent).toBe("Freeze again");
    await press("saved-view-freeze");
    await said(/^Froze lanes: 2 items, kept as revision 4\.$/);
  });

  it("says a current result is current, and what its comparison left out", async () => {
    views = [stored("whole", { coverage: { vectors: 7, unembedded: 0, saturated: 0 } }), stored("partial", { coverage: { vectors: 6, unembedded: 2, saturated: 1 } })];
    await openView("whole");
    expect(screen.getByTestId("saved-view-freshness").textContent).toMatch(/Current/);
    expect(screen.getByTestId("saved-view-coverage").textContent).toMatch(/7 vectors compared\.$/);
    await press("saved-views-back");
    await press("saved-view-partial");
    expect((await screen.findByTestId("saved-view-coverage")).textContent).toMatch(
      /6 vectors compared\. 2 had none to compare, so this says nothing about them\. 1 vector may have more matches than were found\.$/,
    );
  });

  it("says stale and missing evidence by their parts and runs nothing", async () => {
    views = [stored("moved", { freshness: "stale" }), stored("lost", { freshness: "missing" })];
    await openView("moved");
    expect(screen.getByTestId("saved-view-freshness").textContent).toMatch(/Out of date/);
    expect(screen.getByTestId("saved-view-evidence").textContent).toMatch(/What it measured: changed since.*How it is computed: unchanged/);
    await press("saved-views-back");
    await press("saved-view-lost");
    expect((await screen.findByTestId("saved-view-freshness")).textContent).toMatch(/Evidence missing/);
    expect(screen.getByTestId("saved-view-evidence").textContent).toMatch(/What it measured: cannot be read/);
    expect(posted("/run").length + posted("/freeze").length).toBe(0);
  });
});

describe("reviewing the items", () => {
  it("says a refused status beside its item, marks it on the revision shown from the keyboard, and moves the focus on when it leaves the filter", async () => {
    views = [stored("lanes")];
    await openView("lanes");
    await press("saved-view-filter-pending");
    const row = await screen.findByTestId(`saved-item-${CAR}/-`);
    refuse = (_method, path) => (path.endsWith("/item-status") ? { status: 404, body: { code: "CURATION_ITEM_NOT_FOUND", message: "no item" } } : undefined);
    await userEvent.click(within(row).getByTestId("item-status-skipped"));
    expect((await within(row).findByTestId("item-status-error")).textContent).toBe("That item is no longer in this view.");
    expect(within(row).getByTestId("item-status-pending").getAttribute("data-state")).toBe("on");

    refuse = null;
    sent = [];
    within(row).getByTestId("item-status-pending").focus();
    await userEvent.keyboard("{ArrowRight}{Enter}");
    await said(/^Marked frame 1 reviewed\.$/);
    expect(posted("/item-status")).toEqual([{ key: `${CAR}/-`, status: "reviewed", revision: 2 }]);
    await waitFor(() => expect(screen.queryByTestId(`saved-item-${CAR}/-`)).toBeNull());
    const next = within(screen.getByTestId(`saved-item-${VAN}/-`)).getByTestId("item-status-pending");
    await waitFor(() => expect(document.activeElement).toBe(next));
    expect(screen.getByTestId("saved-view-filter-reviewed").textContent).toBe("Reviewed 1");
  });

  it("pages through the items, leaving the focus where the person put it when a marked one is paged away", async () => {
    views = [stored("many", { items: Array.from({ length: 60 }, (_, at) => ({ ...item(CAR), key: `k${at}` })) })];
    await openView("many");
    await userEvent.click(within(await screen.findByTestId("saved-item-k0")).getByTestId("item-status-reviewed"));
    await said(/^Marked frame 1 reviewed\.$/);
    await press("saved-view-next");
    expect(await screen.findByTestId("saved-item-k24")).toBeTruthy();
    expect(document.activeElement).toBe(screen.getByTestId("saved-view-next"));
    await press("saved-view-next");
    expect(await screen.findByTestId("saved-item-k48")).toBeTruthy();
    expect(screen.getByTestId("saved-view-next").getAttribute("aria-disabled")).toBe("true");
  });
});

describe("deleting a view", () => {
  it("asks first, says nothing it names is deleted, and goes back to the list", async () => {
    views = [stored("lanes"), stored("signs")];
    await openView("lanes");
    await press("saved-view-delete");
    expect((await screen.findByTestId("delete-view-dialog")).textContent).toMatch(/Nothing it names is deleted/);
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId("saved-view-delete")));
    expect(views).toHaveLength(2);
    await press("saved-view-delete");
    sent = [];
    fireEvent.click(await screen.findByTestId("delete-view-submit"));
    fireEvent.click(screen.getByTestId("delete-view-submit"));
    await said(/^Deleted lanes\.$/);
    expect(sent.filter((one) => one.method === "DELETE")).toHaveLength(1);
    await waitFor(() => expect(screen.queryByTestId("saved-view-lanes")).toBeNull());
    expect(screen.getByTestId("saved-view-signs")).toBeTruthy();
    await waitFor(() => expect(screen.getByTestId("saved-views").contains(document.activeElement)).toBe(true));
  });
});

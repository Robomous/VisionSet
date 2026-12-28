/**
 * The Analytics view worked without a mouse: a control that leaves or switches
 * itself off never drops the focus, a histogram says the value of the column the
 * keyboard is on, and a field names the rules and the refusal that are about it.
 */

import { cleanup, screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DatasetScreen } from "./DatasetScreen";
import { renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const DATASET = "22222222-2222-4222-8222-222222222222";
const RELEASE = "33333333-3333-4333-8333-333333333333";
const WHEN = "2026-07-31T10:00:00.000000Z";
const HELD = 60;

type Json = Record<string, unknown>;
type Answer = { readonly status: number; readonly body?: unknown };

let answer: (body: Json) => Json;
let releases: Json[];
let refuseView: Answer;
let savedItems: Json[];
let staleTokens: Set<string>;

const assetId = (at: number): string => `aaaaaaaa-0000-4000-8000-${String(at).padStart(12, "0")}`;

function asset(id: string): Json {
  return {
    id, project_id: PROJECT, modality: "image", point_cloud: null, group_label: null, has_depth: false, content_hash: "0".repeat(64), width: 640, height: 480,
    format: "png", source_id: null, frame_index: Number(id.slice(-3)), frame_timestamp: null, thumbnail_hash: null, ingested_at: WHEN,
    annotation_count: 1, label_classes: ["lane"], class_counts: [{ label_class: "lane", annotations: 1 }], promoted_at: WHEN, promoted_by_batch_id: null, release_tags: [],
  };
}

function bucket(key: string, value: number, assets: number): Json {
  return { key, value, assets, per_asset: null, selection: { token: `tok-${key}`, assets }, facet: null };
}

function result(overrides: Json = {}): Json {
  return {
    schema_version: 1,
    scope: { kind: "dataset", id: DATASET, evidence_revision: "rev0123456789abcdef", computed_at: WHEN },
    metric: "class_counts",
    status: "available",
    reason: null,
    unit: "annotations",
    group_by: "class",
    denominator: null,
    denominators: [],
    coverage: null,
    provenance: null,
    buckets: [bucket("vehicle", 5, 2), bucket("lane", 3, 2)],
    histogram: null,
    next_cursor: null,
    quantiles: [],
    quantile_rows: 0,
    selection: { token: "tok-all", assets: HELD },
    ...overrides,
  };
}

const nothing = (): Json => result({ buckets: [], selection: null });
const filtered = (body: Json): boolean => Object.values(body["filters"] as Record<string, unknown[]>).some((one) => one.length > 0);

function compared(body: Json): Json {
  const side = filtered(body) ? nothing() : result();
  const part = { token: "tok-part", assets: 1 };
  return {
    schema_version: 1, metric: "class_counts", baseline: side, proposed: side, compatible: true, incompatibilities: [],
    deltas: filtered(body) ? [] : [{ key: "lane", facet: null, baseline: 3, proposed: 3, delta: 0 }],
    overlap: { shared: part, only_baseline: part, only_proposed: part },
  };
}

function savedView(url: URL): Json {
  const offset = Number(url.searchParams.get("offset") ?? 0);
  return {
    view: { id: RELEASE, project_id: PROJECT, name: "many", created_at: WHEN, updated_at: WHEN, revisions: 1 },
    revision: {
      id: RELEASE, view_id: RELEASE, number: 1, mode: "query", spec_digest: "d", evidence: { scope: "a", algorithm: "b" }, result_digest: "r", coverage: null, items: savedItems.length, created_at: WHEN,
      spec: {
        version: 1, kind: "analytics_selection", scope: { kind: "dataset", id: DATASET }, filters: { classes: [], geometry_kinds: [], splits: [] }, sort: "ranked", thresholds: {}, weights: {}, seed: null,
        parameters: { metric: "class_counts", group_by: null, bucket: null, bins: 20, mode: "read" }, embedding_model: null,
      },
    },
    freshness: "fresh",
    evidence: [],
    counts: { pending: savedItems.length, reviewed: 0, skipped: 0 },
    items: savedItems.slice(offset, offset + Number(url.searchParams.get("limit") ?? 50)),
    total: savedItems.length,
  };
}

function served(method: string, url: URL, body: Json): Answer {
  const path = decodeURIComponent(url.pathname);
  const ok = (value: unknown): Answer => ({ status: 200, body: value });
  const list = (items: readonly unknown[]): Answer => ok({ items, total: items.length });
  if (method === "DELETE") return { status: 204 };
  if (path.endsWith("/analytics/query")) return ok(answer(body));
  if (path.endsWith("/analytics/compare")) return ok(compared(body));
  if (path.endsWith("/curation-views")) return method === "POST" ? refuseView : list([savedView(url)["view"]]);
  if (path.endsWith("/curation-views/many")) return ok(savedView(url));
  if (path.endsWith("/dataset")) return ok({ id: DATASET, project_id: PROJECT, name: "highway", description: null });
  if (path.endsWith("/stats")) return ok({ dataset_id: DATASET, asset_count: 3, annotated_asset_count: 3, annotation_count: 8, sequenced_asset_count: 0, group_labelled_asset_count: 0, classes: [{ label_class: "vehicle", annotations: 5, assets: 2 }, { label_class: "lane", annotations: 3, assets: 2 }] });
  if (path.endsWith("/releases")) return list(releases);
  if (path.endsWith("/analytics/metrics")) return list(["class_counts", "confidence_distribution"].map((name) => ({ name, unit: "annotations", group_by: [], available: true, reason: null })));
  if (path.endsWith("/occurrences")) {
    if (staleTokens.has(path.split("/").at(-2) ?? "")) return { status: 409, body: { code: "ANALYTICS_SELECTION_STALE", message: "stale" } };
    const offset = Number(url.searchParams.get("offset") ?? 0);
    const all = Array.from({ length: HELD }, (_, at) => ({ asset_id: assetId(at + 1), occurrence_id: null, source_id: null, position: null }));
    return ok({ items: all.slice(offset, offset + Number(url.searchParams.get("limit") ?? 50)), total: HELD, assets: HELD });
  }
  const one = /\/projects\/[^/]+\/assets\/([^/]+)$/.exec(path)?.[1];
  if (one !== undefined) return ok(asset(one));
  if (path.endsWith("/assets")) return list([asset(assetId(1)), asset(assetId(2))]);
  if (/\/(changes|batches|sources|annotations)$/.test(path)) return list([]);
  return { status: 500, body: { code: "NO_STUB", message: path } };
}

beforeEach(() => {
  answer = () => result();
  releases = [];
  refuseView = { status: 500, body: { code: "NO_STUB", message: "" } };
  savedItems = [];
  staleTokens = new Set();
  stubResizeObserver();
  vi.stubGlobal("fetch", async (request: Request) => {
    const body = request.method === "POST" ? ((await request.clone().json()) as Json) : {};
    const { status, body: sent } = served(request.method, new URL(request.url), body);
    return new Response(status === 204 ? null : JSON.stringify(sent), { status, headers: { "content-type": "application/json" } });
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const at = (testId: string): HTMLElement => screen.getByTestId(testId);
const click = async (testId: string): Promise<void> => userEvent.click(await screen.findByTestId(testId));

async function key(control: HTMLElement, pressed = "{Enter}"): Promise<void> {
  control.focus();
  expect(document.activeElement).toBe(control);
  await userEvent.keyboard(pressed);
}

async function holds(testId: string): Promise<void> {
  await waitFor(() => expect(document.activeElement?.getAttribute("data-testid")).toBe(testId));
}

async function open(): Promise<void> {
  renderWithData(<DatasetScreen projectId={PROJECT} />);
  await click("dataset-view-analytics");
  await screen.findByTestId("analytics-view");
}

async function filter(dimension: string, value: string): Promise<void> {
  await click("analytics-filter");
  await click(`analytics-filter-${dimension}`);
  await click(`analytics-filter-${dimension}-${value}`);
  await userEvent.keyboard("{Escape}");
  await screen.findByTestId(`analytics-chip-${dimension}`);
  await waitFor(() => expect(screen.queryByTestId(`analytics-filter-${dimension}-${value}`)).toBeNull());
}

const firstTile = async (): Promise<HTMLElement> => within(await screen.findByTestId("analytics-gallery")).getAllByRole("option")[0] as HTMLElement;

describe("a control that its own press takes away", () => {
  it("hands a removed filter's focus to the chip beside it, and the last one's to the line that says what is selected", async () => {
    await open();
    await screen.findByTestId("analytics-chart");
    await filter("class", "lane");
    await filter("geometry", "bbox");
    await key(within(at("analytics-chip-geometry")).getByRole("button"));
    expect(screen.queryByTestId("analytics-chip-geometry")).toBeNull();
    expect(document.activeElement).toBe(within(at("analytics-chip-class")).getByRole("button"));
    await userEvent.keyboard("{Enter}");
    expect(screen.queryByTestId("analytics-chip-class")).toBeNull();
    await holds("analytics-selection-status");
  });

  it("keeps it in the bar when the selection is cleared", async () => {
    await open();
    await click("analytics-bucket-0");
    await key(at("analytics-clear-selection"));
    expect(screen.queryByTestId("analytics-clear-selection")).toBeNull();
    await holds("analytics-selection-status");
  });

  it.each([
    ["Clear filters", "analytics-empty-clear", (body: Json) => (filtered(body) ? nothing() : result())],
    ["Measure again", "analytics-measure-again", undefined],
  ])("goes to the measure when %s is answered", async (_name, control, stub) => {
    let calls = 0;
    answer = stub ?? (() => (++calls === 1 ? result({ status: "stale", reason: "it changed", buckets: [], selection: null }) : result()));
    await open();
    if (stub !== undefined) {
      await screen.findByTestId("analytics-chart");
      await filter("class", "lane");
    }
    await key(await screen.findByTestId(control));
    await screen.findByTestId("analytics-chart");
    await holds("analytics-metric");
  });

  it("goes to the measure from a comparison's empty answer too", async () => {
    releases = [{ id: RELEASE, dataset_id: DATASET, tag: "v1", manifest_hash: "abc", schema_version: 3, asset_count: 2, annotation_count: 4, split: null, created_at: WHEN, visionset_version: "0", unreviewed_asset_count: 0, excluded_estimated_depth_count: 0 }];
    await open();
    await click("analytics-compare");
    await screen.findByTestId("compare-table");
    await filter("class", "lane");
    await key(await screen.findByTestId("compare-empty-clear"));
    await screen.findByTestId("compare-table");
    await holds("analytics-metric");
  });

  it("goes to the gallery's name when a stale gallery is measured again", async () => {
    staleTokens.add("tok-vehicle");
    await open();
    await click("analytics-bucket-0");
    await key(await screen.findByTestId("gallery-measure-again"));
    await screen.findByTestId("analytics-gallery");
    await holds("gallery-title");
  });

  it("goes back to the gallery's tile when the picked asset is cleared", async () => {
    await open();
    const tile = await firstTile();
    await userEvent.click(tile);
    await key(at("analytics-unpick"));
    expect(screen.queryByTestId("analytics-picked")).toBeNull();
    expect(document.activeElement).toBe(tile);
  });

  it("takes no focus that was elsewhere", async () => {
    await open();
    await click("analytics-bucket-0");
    await key(at("analytics-bucket-0"), "{Escape}");
    expect(screen.queryByTestId("analytics-clear-selection")).toBeNull();
    expect(document.activeElement).toBe(at("analytics-bucket-0"));
  });
});

describe("a control that switches itself off", () => {
  it("keeps the focus on Reset, which then does nothing", async () => {
    await open();
    await click("analytics-bucket-0");
    const reset = at("analytics-reset");
    expect(reset.getAttribute("aria-disabled")).toBeNull();
    await key(reset);
    expect(reset.getAttribute("aria-disabled")).toBe("true");
    expect(document.activeElement).toBe(reset);
    await userEvent.keyboard("{Enter}");
    expect(at("analytics-bucket-0").getAttribute("aria-selected")).toBe("false");
  });

  it.each([
    ["the gallery", "analytics-gallery-pane"],
    ["a saved view's items", "saved-view-detail"],
  ])("keeps the focus at both ends of %s, and turns no page past them", async (_where, region) => {
    savedItems = Array.from({ length: HELD }, (_, n) => ({ position: n, key: `k${n}`, asset_id: assetId(n + 1), occurrence_id: null, annotation_id: null, related_asset_id: null, group: null, score: null, status: "pending", status_at: null }));
    await open();
    if (region === "saved-view-detail") {
      await click("saved-views-trigger");
      await click("saved-view-many");
    }
    const pane = within(await screen.findByTestId(region));
    for (const name of ["Next", "Previous"]) {
      const turn = await pane.findByRole("button", { name });
      for (let press = 0; press < 5 && turn.getAttribute("aria-disabled") === null; press += 1) {
        const before = pane.getByText(/ of 60$/).textContent;
        await key(turn);
        await waitFor(() => expect(pane.getByText(/ of 60$/).textContent).not.toBe(before));
      }
      expect(turn.getAttribute("aria-disabled")).toBe("true");
      expect(document.activeElement).toBe(turn);
      const end = pane.getByText(/ of 60$/).textContent;
      expect(end).toMatch(name === "Next" ? /60 of 60$/ : /^1–/);
      await userEvent.keyboard("{Enter}");
      expect(pane.getByText(/ of 60$/).textContent).toBe(end);
    }
  });
});

describe("removing an asset from the dataset", () => {
  it.each([
    ["Cancel", async () => userEvent.click(screen.getByRole("button", { name: "Cancel" }))],
    ["Escape", async () => userEvent.keyboard("{Escape}")],
  ])("gives the focus back to its button on %s, in Analytics and on the wall", async (_name, leave) => {
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await click(`open-${assetId(1)}`);
    await key(await screen.findByTestId("preview-remove"), " ");
    await screen.findByTestId("remove-asset-dialog");
    await leave();
    await holds("preview-remove");

    await click("dataset-view-analytics");
    await userEvent.click(await firstTile());
    await key(await screen.findByTestId("analytics-remove"));
    await screen.findByTestId("remove-asset-dialog");
    await leave();
    await holds("analytics-remove");
  });

  it("goes to the gallery's name, and to the wall's, once the asset is gone", async () => {
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await click(`open-${assetId(1)}`);
    await key(await screen.findByTestId("preview-remove"), " ");
    await key(await screen.findByTestId("remove-asset-submit"));
    await holds("wall-title");

    await click("dataset-view-analytics");
    await userEvent.click(await firstTile());
    await key(await screen.findByTestId("analytics-remove"));
    await key(await screen.findByTestId("remove-asset-submit"));
    await holds("gallery-title");
  });
});

describe("a histogram without a mouse", () => {
  it("reads out the value of the column the focus is on, and of the selected one once it leaves", async () => {
    answer = () =>
      result({
        metric: "confidence_distribution",
        unit: "model labels by reported confidence, not a calibrated probability",
        group_by: null,
        histogram: { edges: [0, 0.5, 1], counts: [1, 7] },
        buckets: [bucket("0", 1, 1), bucket("1", 7, 2)],
      });
    await open();
    await screen.findByTestId("analytics-histogram");
    const readout = (): string => at("analytics-histogram-readout").textContent ?? "";
    expect(readout()).toMatch(/2 equal bins/);
    await key(at("analytics-bucket-0"));
    expect(readout()).toMatch(/^Selected .*: value 1, 1 asset\.$/);
    await userEvent.keyboard("{ArrowRight}");
    expect(readout()).toMatch(/: value 7, 2 assets\.$/);
    expect(readout()).not.toMatch(/^Selected/);
    at("analytics-metric").focus();
    await waitFor(() => expect(readout()).toMatch(/^Selected .*: value 1, 1 asset\.$/));
    expect(at("analytics-histogram-readout").getAttribute("aria-live")).toBeNull();
  });
});

describe("naming a saved view", () => {
  const described = (input: HTMLElement): string => (input.getAttribute("aria-describedby") ?? "").split(" ").map((id) => document.getElementById(id)?.textContent ?? "missing").join(" | ");

  it.each([
    ["CURATION_VIEW_NAME_TAKEN", 409, "true"],
    ["CURATION_VIEW_SPEC_INVALID", 422, null],
  ])("ties the rules to the field, and a refusal after them (%s, status %i)", async (code, status, invalid) => {
    refuseView = { status, body: { code, message: "that cannot be saved" } };
    await open();
    await screen.findByTestId("analytics-chart");
    await click("save-view");
    const input = await screen.findByTestId("save-view-name");
    expect(described(input)).toMatch(/^Lowercase letters/);
    expect(input.getAttribute("aria-invalid")).toBeNull();
    await userEvent.type(input, "lanes{Enter}");
    const refusal = await screen.findByTestId("save-view-error");
    expect(described(input)).toMatch(/^Lowercase letters.* \| ./);
    expect(described(input)).toContain(refusal.textContent);
    expect(input.getAttribute("aria-invalid")).toBe(invalid);
  });
});

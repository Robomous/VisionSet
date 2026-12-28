/**
 * *Correct selection* in the Dataset's Analytics view: what the gallery shows,
 * sent to correction. The server stub plans and creates; what is asserted is
 * what was sent and what the person is told.
 */

import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DatasetScreen } from "./DatasetScreen";
import { leftOutWords, suggestedName } from "./dataset/analytics/correctionWords";
import type { CorrectionLeftOut } from "./selectionCorrectionQueries";
import { harnessQueryClient, renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver";
import { batchActions } from "../testing/wire.fixtures";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const DATASET = "22222222-2222-4222-8222-222222222222";
const RELEASE = "33333333-3333-4333-8333-333333333333";
const WHEN = "2026-07-31T10:00:00.000000Z";

type Json = Record<string, unknown>;
type Answer = { readonly status: number; readonly body?: unknown };

let parents: { name: string; assets: number }[] = [];
let leftOut: Json[] = [];
let releases: Json[] = [];
let measured: Json = {};
let refuse: ((method: string, path: string, name: string) => Answer | undefined) | null = null;
/** While set, a plan for this name waits for `release()`. */
let held: { name: string; until: Promise<void>; release: () => void } | null = null;
let plans: { token: string; name: string }[] = [];
let created: { token: string; body: Json }[] = [];
let queries = 0;
let measuring: Promise<void> | null = null;

const bucket = (key: string): Json => ({ key, value: 2, assets: 1, per_asset: null, selection: { token: `tok-${key}`, assets: 1 }, facet: null });

function result(scope: Json): Json {
  return {
    schema_version: 1,
    scope: { ...scope, evidence_revision: "rev", computed_at: WHEN },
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
    ...measured,
  };
}

const finalName = (name: string, parent: string): string => (parents.length === 1 ? name : `${name} - ${parent}`);

async function corrections(method: string, path: string, url: URL, body: Json | null): Promise<Answer | undefined> {
  const [, token, act] = /\/analytics\/selections\/([^/]+)\/(correction-plan|corrections)$/.exec(path) ?? [];
  if (token === undefined) return undefined;
  const name = String(act === "corrections" ? body?.["name"] : url.searchParams.get("name"));
  if (act === "corrections") created.push({ token, body: body ?? {} });
  else plans.push({ token, name });
  if (held?.name === name) await held.until;
  const refused = refuse?.(method, path, name);
  if (refused !== undefined) return refused;
  if (act === "correction-plan") {
    const planned = parents.map((one, at) => ({ parent_batch_id: `p${at}`, parent_name: one.name, name: finalName(name, one.name), asset_count: one.assets }));
    const total = [...planned, ...leftOut].reduce((sum, one) => sum + Number(one["asset_count"]), 0);
    return { status: 200, body: { can_create: planned.length > 0, asset_count: total, batches: planned, left_out: leftOut } };
  }
  const batches = parents.map((one, at) => ({
    id: `c${at}`, project_id: PROJECT, name: finalName(name, one.name), state: "draft", schema_version: null, parent_batch_id: `p${at}`, asset_count: one.assets, promoted_asset_count: 0,
    progress: { unannotated: one.assets, pre_labeled: 0, annotated: 0, accepted: 0, skipped: 0, review_pending: 0, total: one.assets }, allowed_actions: batchActions("draft"), pre_label_run: null, modalities: ["image"],
  }));
  return { status: 201, body: { batches, left_out: leftOut } };
}

function served(method: string, path: string): Answer | undefined {
  if (method === "POST" && path.endsWith("/analytics/query")) {
    queries += 1;
    return { status: 200, body: result(path.startsWith("/releases/") ? { kind: "release", id: RELEASE } : { kind: "dataset", id: DATASET }) };
  }
  if (path.endsWith("/dataset")) return { status: 200, body: { id: DATASET, project_id: PROJECT, name: "highway", description: null } };
  if (path.endsWith("/stats")) return { status: 200, body: { dataset_id: DATASET, asset_count: 2, annotated_asset_count: 2, annotation_count: 4, sequenced_asset_count: 0, group_labelled_asset_count: 0, classes: [{ label_class: "vehicle", annotations: 2, assets: 1 }] } };
  if (path.endsWith("/releases")) return { status: 200, body: { items: releases, total: releases.length } };
  if (path.endsWith("/analytics/metrics")) return { status: 200, body: { items: [{ name: "class_counts", unit: "annotations", group_by: ["class"], available: true, reason: null }], total: 1 } };
  if (path.endsWith("/occurrences")) return { status: 200, body: { items: [], total: 0, assets: 0 } };
  return undefined;
}

beforeEach(() => {
  parents = [{ name: "drive-1", assets: 2 }];
  leftOut = [];
  releases = [];
  measured = {};
  refuse = null;
  held = null;
  plans = [];
  created = [];
  queries = 0;
  measuring = null;
  stubResizeObserver();
  vi.stubGlobal("fetch", async (request: Request) => {
    const url = new URL(request.url);
    const path = decodeURIComponent(url.pathname);
    const text = request.method === "GET" ? "" : await request.clone().text();
    const body = text === "" ? null : (JSON.parse(text) as Json);
    if (path.endsWith("/analytics/query")) await measuring;
    const { status, body: said } = (await corrections(request.method, path, url, body)) ?? served(request.method, path) ?? { status: 500, body: { code: "NO_STUB", message: request.url } };
    return new Response(JSON.stringify(said), { status, headers: { "content-type": "application/json" } });
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const press = async (testId: string): Promise<void> => userEvent.click(await screen.findByTestId(testId));
const summary = (): string => screen.getByTestId("correct-selection-summary").textContent ?? "";
const says = async (words: RegExp): Promise<void> => waitFor(() => expect(summary()).toMatch(words));
const confirm = (): HTMLElement => screen.getByTestId("correct-selection-submit");
const withheld = (): boolean => confirm().getAttribute("aria-disabled") === "true";
const nameField = (): HTMLInputElement => screen.getByTestId("correct-selection-name");
const rename = (name: string): void => void fireEvent.change(nameField(), { target: { value: name } });

function hold(name: string): void {
  let release = (): void => {};
  const until = new Promise<void>((resolve) => (release = resolve));
  held = { name, until, release };
}

async function openAnalytics(onOpenBatch?: (id: string) => void): Promise<void> {
  renderWithData(<DatasetScreen projectId={PROJECT} onOpenBatch={onOpenBatch} />);
  await press("dataset-view-analytics");
  await screen.findByTestId("analytics-bucket-0");
}

describe("correcting what the gallery shows", () => {
  it("plans the selected bar's token under a suggested name, sends one request on a double press, and says what was created", async () => {
    const onOpenBatch = vi.fn();
    await openAnalytics(onOpenBatch);
    await press("analytics-bucket-1");
    await press("correct-selection");
    expect(document.activeElement).toBe(nameField());
    expect(nameField().value).toBe("lane — correction");
    await says(/^Creates 1 correction batch from 2 assets\.$/);
    expect(plans).toEqual([{ token: "tok-lane", name: "lane — correction" }]);
    expect(screen.getByTestId("correct-selection-batch").textContent).toMatch(/lane — correction.*Corrects drive-1.*2 assets/);

    const measuredBefore = queries;
    confirm().focus();
    fireEvent.click(confirm());
    fireEvent.click(confirm());
    await says(/^Created 1 correction batch from 2 assets\.$/);
    expect(created).toEqual([{ token: "tok-lane", body: { name: "lane — correction" } }]);
    expect(document.activeElement).toBe(screen.getByTestId("correct-selection-done"));
    await waitFor(() => expect(queries).toBeGreaterThan(measuredBefore));
    await userEvent.click(screen.getByRole("button", { name: "Open lane — correction" }));
    expect(onOpenBatch).toHaveBeenCalledWith("c0");

    await press("correct-selection-done");
    await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId("correct-selection")));
  });

  it("names every batch and every reason before confirming, and again from what was really created", async () => {
    parents = [{ name: "drive-1", assets: 1200 }, { name: "drive-2", assets: 1 }];
    leftOut = [{ reason: "not_in_dataset", asset_count: 1 }, { reason: "in_open_batch", asset_count: 3 }];
    await openAnalytics();
    await press("correct-selection");
    await says(/^Creates 2 correction batches from 1,201 of 1,205 assets\.$/);
    expect(plans.at(-1)?.token).toBe("tok-all");
    expect(screen.getAllByTestId("correct-selection-batch").map((one) => one.textContent)).toEqual([
      "Label counts — correction - drive-1Corrects drive-11,200 assets",
      "Label counts — correction - drive-2Corrects drive-21 asset",
    ]);
    expect(screen.getByTestId("correct-selection-left-out").textContent).toMatch(/1 asset: no longer in the dataset\..*3 assets: already in an open batch\. Correct them there\./);

    leftOut = [{ reason: "in_open_batch", asset_count: 5 }];
    parents = [{ name: "drive-1", assets: 1200 }];
    await userEvent.click(confirm());
    await says(/^Created 1 correction batch from 1,200 assets\. 5 assets left out\.$/);
    expect(screen.getByTestId("correct-selection-left-out").textContent).toMatch(/5 assets/);
    // A host with nowhere to open a batch gets its name and no dead link.
    expect(screen.queryByRole("button", { name: /^Open / })).toBeNull();
  });

  it("works on a release, from the release's own selection", async () => {
    releases = [{ id: RELEASE, dataset_id: DATASET, tag: "v1", manifest_hash: "abc", schema_version: 3, asset_count: 2, annotation_count: 4, split: null, created_at: WHEN, visionset_version: "0", unreviewed_asset_count: 0, excluded_estimated_depth_count: 0 }];
    measured = { selection: { token: "tok-release", assets: 2 } };
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await press("version-v1");
    await press("dataset-view-analytics");
    await screen.findByTestId("analytics-bucket-0");
    await press("correct-selection");
    expect(screen.getByTestId("correct-selection-dialog").textContent).toMatch(/releases stay as they are/);
    await says(/^Creates 1/);
    await userEvent.click(confirm());
    await says(/^Created 1/);
    expect(created.map((one) => one.token)).toEqual(["tok-release"]);
  });
});

describe("a plan that cannot be confirmed", () => {
  it("never confirms a plan for another name, asks nothing for a blank one, and asks once per settled name", async () => {
    await openAnalytics();
    await press("correct-selection");
    await says(/^Creates 1/);
    hold("night fixes");
    for (const typed of ["n", "nig", "night fixes "]) rename(typed);
    expect(withheld()).toBe(true);
    expect(summary()).toBe("Checking what can be corrected…");
    await waitFor(() => expect(plans.at(-1)?.name).toBe("night fixes"));
    expect(plans).toHaveLength(2);
    // The earlier plan keeps its place, marked as out of date.
    expect(screen.getByTestId("correct-selection-batches").getAttribute("aria-busy")).toBe("true");
    expect(withheld()).toBe(true);
    fireEvent.click(confirm());
    fireEvent.submit(nameField());
    expect(created).toEqual([]);

    held?.release();
    await says(/^Creates 1/);
    expect(withheld()).toBe(false);
    expect(screen.getByTestId("correct-selection-batches").getAttribute("aria-busy")).toBe("false");

    rename("   ");
    expect(summary()).toBe("Type a name to see what will be created.");
    expect(withheld()).toBe(true);
    await new Promise((resolve) => setTimeout(resolve, 400));
    expect(plans).toHaveLength(2);
    fireEvent.click(confirm());
    expect(created).toEqual([]);
  });

  it("shows why when the server says nothing can be corrected, and gives the focus back on Escape", async () => {
    parents = [];
    leftOut = [{ reason: "no_original_batch", asset_count: 2 }];
    await openAnalytics();
    await press("correct-selection");
    await says(/^Nothing in this selection can be corrected\.$/);
    expect(screen.getByTestId("correct-selection-left-out").textContent).toMatch(/2 assets: no batch on record/);
    expect(withheld()).toBe(true);
    fireEvent.click(confirm());
    expect(created).toEqual([]);
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId("correct-selection")));
  });
});

describe("while the answer behind the dialog moves", () => {
  it("keeps the selection it was opened for, and is withheld until a changed question is answered", async () => {
    const queryClient = harnessQueryClient();
    renderWithData(<DatasetScreen projectId={PROJECT} />, { queryClient });
    await press("dataset-view-analytics");
    await press("analytics-bucket-1");
    await press("correct-selection");
    await says(/^Creates 1/);
    measured = { buckets: [bucket("vehicle")] };
    await queryClient.invalidateQueries({ queryKey: ["datasets", DATASET, "analytics"] });
    await waitFor(() => expect(screen.getByTestId("gallery-title").textContent).toBe("Everything counted"));
    await userEvent.click(confirm());
    await says(/^Created 1/);
    expect(created.map((one) => one.token)).toEqual(["tok-lane"]);
    await press("correct-selection-done");

    let answer = (): void => {};
    measuring = new Promise((resolve) => (answer = resolve));
    await press("analytics-filter");
    await press("analytics-filter-class");
    await press("analytics-filter-class-vehicle");
    await waitFor(() => expect(screen.getByTestId("correct-selection-withheld").textContent).toBe("Still measuring."));
    expect(screen.getByTestId<HTMLButtonElement>("correct-selection").disabled).toBe(true);
    answer();
    await waitFor(() => expect(screen.getByTestId<HTMLButtonElement>("correct-selection").disabled).toBe(false));
  });
});

describe("a refusal", () => {
  it("is said in the dialog in words, reads the plan again, and measures again once the selection is stale", async () => {
    await openAnalytics();
    await press("analytics-bucket-0");
    await press("correct-selection");
    await says(/^Creates 1/);
    refuse = (method) => {
      if (method !== "POST") return undefined;
      parents = [];
      leftOut = [{ reason: "in_open_batch", asset_count: 2 }];
      return { status: 409, body: { code: "NOTHING_TO_CORRECT", message: "no asset (in_open_batch: 2)" } };
    };
    await userEvent.click(confirm());
    expect((await screen.findByTestId("correct-selection-error")).textContent).toBe("Nothing in this selection can be corrected any more, so nothing was created.");
    await says(/^Nothing in this selection/);
    expect(within(screen.getByTestId("correct-selection-batches")).getByText(/already in an open batch/)).toBeTruthy();
    expect(document.activeElement).toBe(confirm());

    refuse = () => ({ status: 422, body: { code: "INVALID_NAME", message: "a batch name must be at most 255 characters, not 300" } });
    rename("x".repeat(300));
    await waitFor(() => expect(screen.getByTestId("correct-selection-error").textContent).toBe("A batch name must be at most 255 characters, not 300."));
    expect(screen.queryByTestId("correct-selection-retry")).toBeNull();

    refuse = () => ({ status: 503, body: { code: "WORKSPACE_BUSY", message: "busy" } });
    rename("again");
    await press("correct-selection-retry");
    expect(document.activeElement).toBe(screen.getByTestId("correct-selection-retry"));
    refuse = null;
    await press("correct-selection-retry");
    await waitFor(() => expect(screen.queryByTestId("correct-selection-retry")).toBeNull());
    await waitFor(() => expect(document.activeElement).toBe(nameField()));

    refuse = () => ({ status: 409, body: { code: "ANALYTICS_SELECTION_STALE", message: "moved" } });
    rename("later");
    const before = queries;
    await press("correct-selection-measure-again");
    await waitFor(() => expect(queries).toBeGreaterThan(before));
    expect(screen.queryByTestId("correct-selection-dialog")).toBeNull();
    expect(screen.getByTestId("gallery-title").textContent).toBe("Everything counted");
    await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId("correct-selection")));
  });
});

describe("without a selection", () => {
  it("is disabled with its reason for an answer that names none and for the map", async () => {
    measured = { status: "unavailable", reason: "no predictions are stored", buckets: [], selection: null };
    renderWithData(<DatasetScreen projectId={PROJECT} />);
    await press("dataset-view-analytics");
    await screen.findByTestId("analytics-unavailable");
    const reasonOf = (): string => {
      const button = screen.getByTestId<HTMLButtonElement>("correct-selection");
      expect(button.disabled).toBe(true);
      return document.getElementById(button.getAttribute("aria-describedby") ?? "")?.textContent ?? "";
    };
    expect(reasonOf()).toBe("Nothing measured to correct.");
    await userEvent.click(screen.getByTestId("analytics-metric"));
    await press("analytics-metric-embedding-map");
    await waitFor(() => expect(reasonOf()).toBe("A map selection cannot be sent to correction."));
  });
});

describe("the words", () => {
  it("say every reason, one this build does not know included, and suggest a name of bounded length", () => {
    const words: Record<string, [string, string]> = {
      not_in_dataset: ["1 asset: no longer in the dataset.", "2 assets: no longer in the dataset."],
      no_original_batch: ["1 asset: no batch on record that added it to the dataset.", "2 assets: no batch on record that added them to the dataset."],
      in_open_batch: ["1 asset: already in an open batch. Correct it there.", "2 assets: already in an open batch. Correct them there."],
      locked_by_import: ["1 asset: locked by import.", "2 assets: locked by import."],
    };
    for (const [reason, [one, two]] of Object.entries(words)) {
      expect(leftOutWords({ reason, asset_count: 1 } as unknown as CorrectionLeftOut)).toBe(one);
      expect(leftOutWords({ reason, asset_count: 2 } as unknown as CorrectionLeftOut)).toBe(two);
    }
    expect(suggestedName("lane")).toBe("lane — correction");
    expect(suggestedName("x".repeat(400)).length).toBeLessThan(255);
  });
});

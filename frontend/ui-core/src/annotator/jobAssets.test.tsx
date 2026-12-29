/** The annotation page's frame list: every asset of the job, however large its batch. */

import { screen, waitFor } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { TooltipProvider } from "@robomous/ui-core";

import { AnnotationPage } from "./AnnotationPage";
import { JOB_ASSETS_INCOMPLETE_PROSE } from "./jobQueries";
import { renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { assetActions, assetWithheld, batchActions, jobActions } from "../testing/wire.fixtures.js";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const BATCH = "22222222-2222-4222-8222-222222222222";
const JOB = "33333333-3333-4333-8333-333333333333";
const OTHER = "33333333-3333-4333-8333-333333333334";

const idOf = (at: number): string => `44444444-4444-4444-8444-${String(at).padStart(12, "0")}`;

/** The job of each asset of the batch, in membership order. */
let members: string[] = [];
/** The listing serves no row at or past this one, whatever its `total` says. */
let servedUpTo = Infinity;
let asked: URLSearchParams[] = [];

function assetOut(at: number) {
  return {
    id: idOf(at),
    project_id: PROJECT,
    modality: "image",
    point_cloud: null,
    group_label: null,
    has_depth: false,
    content_hash: String(at).padStart(64, "0"),
    width: 640,
    height: 480,
    format: "png",
    thumbnail_hash: null,
    frame_index: null,
    frame_timestamp: null,
    source_id: null,
    ingested_at: null,
    job_id: members[at],
    progress: "unannotated",
    allowed_actions: assetActions("unannotated"),
    withheld_actions: assetWithheld("unannotated"),
    annotation_count: 0,
    min_confidence: null,
    model_count: 0,
    unscored_model_count: 0,
    classes: [],
    model_classes: [],
    bulk_confirmed: false,
    observed: [],
  };
}

/** The route's own rules: narrow by `job`, then window by `limit` and `offset`. */
function listing(query: URLSearchParams) {
  const job = query.get("job");
  const matched = members.map((_, at) => at).filter((at) => job === null || members[at] === job);
  const offset = Number(query.get("offset") ?? 0);
  const limit = Number(query.get("limit") ?? matched.length);
  const items = matched.slice(0, servedUpTo).slice(offset, offset + limit);
  return { items: items.map(assetOut), total: matched.length };
}

function answer(url: URL): unknown {
  const path = url.pathname;
  const total = members.length;
  const count = members.filter((one) => one === JOB).length;
  if (path === `/jobs/${JOB}`) {
    return {
      id: JOB,
      batch_id: BATCH,
      state: "in_progress",
      asset_count: count,
      allowed_actions: jobActions("in_progress", { settled: false }),
      assignee: null,
      pre_label_run: null,
    };
  }
  if (path === `/batches/${BATCH}`) {
    return {
      id: BATCH,
      project_id: PROJECT,
      name: "drive-01",
      state: "in_annotation",
      schema_version: 1,
      asset_count: total,
      allowed_actions: batchActions("in_annotation", { settled: false }),
      modalities: ["image"],
      promoted_asset_count: 0,
      parent_batch_id: null,
      pre_label_run: null,
      progress: { unannotated: total, pre_labeled: 0, annotated: 0, skipped: 0, review_pending: 0, accepted: 0, total },
    };
  }
  if (path.endsWith("/schema/versions/1")) {
    return {
      project_id: PROJECT,
      version: 1,
      description: null,
      created_at: null,
      provenance: "curated",
      classes: [{ name: "vehicle", geometries: ["bbox"], color: "#3355ff", attributes: [] }],
    };
  }
  if (path === `/batches/${BATCH}/assets`) {
    asked.push(url.searchParams);
    return listing(url.searchParams);
  }
  return { items: [], total: 0 };
}

beforeEach(() => {
  asked = [];
  servedUpTo = Infinity;
  stubResizeObserver();
  vi.stubGlobal("matchMedia", (query: string) => ({
    media: query,
    matches: true,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
  vi.stubGlobal("fetch", async (request: Request) => {
    return new Response(JSON.stringify(answer(new URL(request.url))), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
  globalThis.sessionStorage.clear();
});

function open(assetId?: string) {
  const onAssetChange = vi.fn();
  renderWithData(
    <TooltipProvider>
      <AnnotationPage jobId={JOB} initialAssetId={assetId} onAssetChange={onAssetChange} />
    </TooltipProvider>,
  );
  return onAssetChange;
}

describe("the job's frames", () => {
  it("opens a frame past the first page of a job larger than one page", async () => {
    members = Array.from({ length: 1100 }, () => JOB);
    const onAssetChange = open(idOf(1099));

    await screen.findByTestId("annotation-page");
    expect(onAssetChange.mock.calls).toEqual([[idOf(1099)]]);
    expect(asked.map((query) => [query.get("job"), query.get("offset")])).toEqual([
      [JOB, "0"],
      [JOB, "1000"],
    ]);
  });

  it("opens a small job whose frames all lie past the batch's first thousand", async () => {
    members = [...Array.from({ length: 1000 }, () => OTHER), JOB, JOB];
    const onAssetChange = open();

    await screen.findByTestId("annotation-page");
    expect(onAssetChange.mock.calls).toEqual([[idOf(1000)]]);
    expect(asked).toHaveLength(1);
  });

  it("says the list is short when it ends before its total, and Retry asks for it again", async () => {
    members = [JOB, JOB, JOB];
    servedUpTo = 2;
    open();

    expect(await screen.findByText(JOB_ASSETS_INCOMPLETE_PROSE)).toBeTruthy();
    expect(screen.queryByTestId("annotation-page")).toBeNull();

    servedUpTo = Infinity;
    await userEvent.click(screen.getByRole("button", { name: /retry|try again/i }));
    await screen.findByTestId("annotation-page");
  });

  it("says so, rather than loading for ever, when the job lists no frame", async () => {
    members = [OTHER];
    open();

    await waitFor(() => expect(screen.queryByText(JOB_ASSETS_INCOMPLETE_PROSE)).not.toBeNull());
  });
});

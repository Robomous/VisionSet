/**
 * A drawing tool's or Suggest's click on an existing annotation picks it (#1658),
 * wired through `AnnotationPage`: the class is put down, Suggest is disarmed, and
 * nothing is written, asked or added to the history on the way.
 *
 * jsdom's rect is all zeros and the initial view is identity, so a client
 * coordinate is an asset coordinate: the stored box covers 50–150 on both axes.
 */

import { fireEvent, screen, waitFor } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { JSX, ReactNode } from "react";

import { TooltipProvider } from "@robomous/ui-core";
import { clearPrefs } from "../data/prefs";
import { withOffers } from "../testing/offers";
import { renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { assetActions, batchActions, jobActions } from "../testing/wire.fixtures.js";
import { AnnotationPage } from "./AnnotationPage";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const BATCH = "22222222-2222-4222-8222-222222222222";
const JOB = "33333333-3333-4333-8333-333333333333";
const ASSET = "44444444-4444-4444-8444-444444444444";
const CONNECTION = "66666666-6666-4666-8666-666666666666";

const SCHEMA = {
  project_id: PROJECT,
  version: 1,
  description: null,
  created_at: null,
  provenance: "curated",
  classes: [
    { name: "vehicle", geometries: ["bbox"], color: null, attributes: [] },
    { name: "lane-area", geometries: ["polygon"], color: null, attributes: [] },
    {
      name: "person",
      geometries: ["keypoints"],
      color: null,
      attributes: [],
      keypoints: { names: ["head", "hip"], skeleton: [[0, 1]] },
    },
  ],
};

const BOX = {
  id: "box-1",
  asset_id: ASSET,
  label_class: "vehicle",
  schema_version: 1,
  geometry: { type: "bbox", x: 50, y: 50, width: 100, height: 100 },
  attributes: {},
  provenance: "human",
  model_ref: null,
  confidence: null,
  job_id: JOB,
  inference: null,
};

interface Sent {
  readonly method: string;
  readonly path: string;
}

const sent: Sent[] = [];
let annotatable = true;
let suggestHold: { readonly wait: Promise<void>; readonly release: () => void } | null = null;

function held(): { readonly release: () => void } {
  let open = (): void => {};
  const wait = new Promise<void>((resolve) => {
    open = resolve;
  });
  suggestHold = { wait, release: open };
  return { release: open };
}

function json(body: unknown): Response {
  return new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
}

function connection(): Record<string, unknown> {
  return withOffers({
    id: CONNECTION,
    name: "local sam",
    connection_type: "local",
    model_id: "facebook/sam2-hiera-base-plus",
    model_revision: "main",
    device: "cuda",
    precision: "fp16",
    endpoint_url: null,
    provider_id: "sam",
    credential_env: null,
    origin: "huggingface",
    setup_state: "ready",
    allowed_actions: [],
    capabilities: ["point_suggest"],
    produces: ["bbox", "polygon"],
    download: null,
    integrity_check: null,
    weights_cache: null,
    created_at: "2026-08-08T00:00:00Z",
    updated_at: "2026-08-08T00:00:00Z",
  });
}

function assetRow(): Record<string, unknown> {
  return {
    id: ASSET,
    project_id: PROJECT,
    modality: "image",
    point_cloud: null,
    group_label: null,
    has_depth: false,
    content_hash: "abcdef0".padEnd(64, "0"),
    width: 640,
    height: 480,
    format: "png",
    thumbnail_hash: null,
    frame_index: null,
    frame_timestamp: null,
    source_id: null,
    ingested_at: null,
    job_id: JOB,
    progress: "unannotated",
    allowed_actions: annotatable ? assetActions("unannotated", { batchState: "in_annotation" }) : [],
    annotation_count: 1,
    min_confidence: null,
    model_count: 0,
    unscored_model_count: 0,
    classes: [],
    model_classes: [],
    bulk_confirmed: false,
    withheld_actions: [],
    observed: [],
  };
}

function answer(path: string): unknown {
  if (path === "/inference/connections") return { items: [connection()], total: 1 };
  if (path === "/inference/providers") return { items: [], total: 0 };
  if (path === `/jobs/${JOB}`) {
    return {
      id: JOB,
      batch_id: BATCH,
      state: "in_progress",
      asset_count: 1,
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
      asset_count: 1,
      allowed_actions: batchActions("in_annotation", { settled: false }),
      modalities: ["image"],
      promoted_asset_count: 0,
      parent_batch_id: null,
      pre_label_run: null,
      progress: { unannotated: 1, pre_labeled: 0, annotated: 0, skipped: 0, review_pending: 0, accepted: 0, total: 1 },
    };
  }
  if (path.endsWith("/schema/versions/1") || path.endsWith("/schema")) return SCHEMA;
  if (path.endsWith("/assets")) return { items: [assetRow()], total: 1 };
  if (path.endsWith("/annotations")) return { items: [BOX], total: 1 };
  return { items: [], total: 0 };
}

beforeEach(() => {
  sent.length = 0;
  annotatable = true;
  suggestHold = null;
  clearPrefs();
  stubResizeObserver();
  vi.stubGlobal("matchMedia", (query: string) => ({
    media: query,
    matches: true,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    if (request.method === "GET") return json(answer(path));
    sent.push({ method: request.method, path });
    if (path === "/inference/suggest") {
      if (suggestHold !== null) await suggestHold.wait;
      return json({
        model_ref: "facebook/sam2-hiera-base-plus@main",
        confidence: 0.9,
        regions: [{ geometry: { type: "bbox", x: 300, y: 300, width: 40, height: 40 }, contour: [] }],
        applied: { tolerance: 1 },
        parameters: [],
      });
    }
    return json({});
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
  globalThis.sessionStorage.clear();
});

function mount(node: ReactNode): JSX.Element {
  return <TooltipProvider>{node}</TooltipProvider>;
}

async function open(): Promise<void> {
  renderWithData(mount(<AnnotationPage jobId={JOB} />));
  await screen.findByTestId("annotation-page");
  await screen.findByTestId("object-row-0");
}

const pane = (): HTMLElement => screen.getByTestId("annotator-pane");

interface Press {
  readonly shift?: boolean;
  readonly pointerType?: "mouse" | "pen" | "touch";
}

function down(x: number, y: number, { shift = false, pointerType = "mouse" }: Press = {}): void {
  fireEvent.pointerDown(pane(), { button: 0, pointerId: 1, clientX: x, clientY: y, shiftKey: shift, pointerType });
}

function up(x: number, y: number, { shift = false, pointerType = "mouse" }: Press = {}): void {
  fireEvent.pointerUp(pane(), { button: 0, pointerId: 1, clientX: x, clientY: y, shiftKey: shift, pointerType });
}

function click(x: number, y: number, press: Press = {}): void {
  down(x, y, press);
  up(x, y, press);
}

function drag(from: number, to: number): void {
  down(from, from);
  fireEvent.pointerMove(pane(), { pointerId: 1, clientX: (from + to) / 2, clientY: (from + to) / 2 });
  fireEvent.pointerMove(pane(), { pointerId: 1, clientX: to, clientY: to });
  up(to, to);
}

/** Lets a fetch the page might have started settle, so its absence means something. */
async function settle(): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, 30));
}

const boxSelected = (): string | null => screen.getByTestId("object-row-0").getAttribute("data-selected");
const objects = (): string | null | undefined => screen.getByTestId("object-count").textContent;
const undoDisabled = (): string | null => screen.getByTestId("tool-undo").getAttribute("aria-disabled");
const classArmed = (name: string): string | null => screen.getByTestId(`class-row-${name}`).getAttribute("data-selected");
const selectLit = (): string | null => screen.getByTestId("tool-select").getAttribute("data-active");
const asks = (): number => sent.filter((row) => row.path === "/inference/suggest").length;
const writes = (): number => sent.filter((row) => row.path.includes("/annotations")).length;

async function arm(name: string): Promise<void> {
  await userEvent.click(screen.getByTestId(`class-row-${name}-name`));
  expect(classArmed(name)).toBe("true");
}

async function armSuggest(): Promise<void> {
  await userEvent.click(screen.getByTestId("tool-suggest"));
  await screen.findByTestId("suggest-bar");
}

describe("a manual drawing tool", () => {
  it("picks on a click: selected, Select lit, class put down, nothing created or recorded", async () => {
    await open();
    await arm("vehicle");
    expect(screen.getByTestId("tool-draw-over")).toBeTruthy();

    click(100, 100);
    await settle();

    expect(boxSelected()).toBe("true");
    expect(selectLit()).toBe("true");
    expect(classArmed("vehicle")).toBeNull();
    expect(objects()).toBe("1");
    expect(undoDisabled()).toBe("true");
    expect(writes()).toBe(0);
    expect(screen.queryByTestId("tool-draw-over")).toBeNull();
  });

  it("draws a new box on a drag that starts inside one, leaving the class armed", async () => {
    await open();
    await arm("vehicle");

    drag(100, 220);

    expect(objects()).toBe("2");
    expect(undoDisabled()).toBeNull();
    expect(classArmed("vehicle")).toBe("true");
  });

  it("stays in Select after the picked box is edited and let go", async () => {
    await open();
    await arm("vehicle");
    click(100, 100);

    drag(100, 120);
    expect(undoDisabled()).toBeNull();
    click(500, 400);

    expect(boxSelected()).toBe("false");
    expect(selectLit()).toBe("true");
    expect(classArmed("vehicle")).toBeNull();
    expect(objects()).toBe("1");
  });

  it("creates and selects nothing when the pointer capture is lost mid-press", async () => {
    await open();
    await arm("vehicle");

    down(100, 100);
    fireEvent.lostPointerCapture(pane(), { pointerId: 1 });
    up(100, 100);
    await settle();

    expect(boxSelected()).toBe("false");
    expect(classArmed("vehicle")).toBe("true");
    expect(objects()).toBe("1");
    expect(undoDisabled()).toBe("true");
  });

  it("picks with the polygon tool, and Shift starts a polygon over the box instead", async () => {
    await open();
    await arm("lane-area");

    click(100, 100, { shift: true });
    expect(screen.getByTestId("pending-polygon")).toBeTruthy();
    expect(boxSelected()).toBe("false");
    await userEvent.keyboard("{Escape}");

    await arm("lane-area");
    click(100, 100);
    expect(screen.queryByTestId("pending-polygon")).toBeNull();
    expect(boxSelected()).toBe("true");
    expect(selectLit()).toBe("true");
  });

  it("continues a pose already being placed instead of picking the box under its next joint", async () => {
    await open();
    await arm("person");

    click(400, 400);
    const poses = (): number => document.querySelectorAll("[data-pose-id]").length;
    expect(poses()).toBe(1);
    expect(screen.getByTestId("pose-next-joint").textContent).toContain("hip");
    click(100, 100);

    expect(boxSelected()).toBe("false");
    expect(classArmed("person")).toBe("true");
    expect(poses()).toBe(1);
    expect(screen.getByTestId("pose-joint-1").dataset["state"]).toBe("visible");
  });
});

describe("the suggest tool", () => {
  it("picks instead of asking: no request, disarmed, selection kept, nothing accepted", async () => {
    await open();
    await armSuggest();

    click(100, 100);
    await settle();

    expect(asks()).toBe(0);
    expect(screen.queryByTestId("suggest-bar")).toBeNull();
    expect(screen.getByTestId("tool-suggest").getAttribute("data-active")).toBe("false");
    expect(boxSelected()).toBe("true");
    expect(selectLit()).toBe("true");
    expect(undoDisabled()).toBe("true");
    expect(writes()).toBe(0);
  });

  it("still asks on empty canvas", async () => {
    await open();
    await armSuggest();

    click(400, 400);

    await waitFor(() => expect(asks()).toBe(1));
    expect(boxSelected()).toBe("false");
  });

  it("treats a click on the box as a refinement once a session has points", async () => {
    await open();
    await armSuggest();
    click(400, 400);
    await screen.findByTestId("suggestion-shape");

    click(100, 100);

    await waitFor(() => expect(asks()).toBe(2));
    expect(boxSelected()).toBe("false");
  });

  it("ignores the late answer to an ask taken back before the pick", async () => {
    await open();
    await armSuggest();
    const latch = held();
    click(400, 400);
    await waitFor(() => expect(asks()).toBe(1));
    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("{Escape}");
    expect(screen.getByTestId("suggest-bar")).toBeTruthy();

    click(100, 100);
    latch.release();
    await settle();

    expect(asks()).toBe(1);
    expect(boxSelected()).toBe("true");
    expect(screen.queryByTestId("suggest-bar")).toBeNull();
    expect(screen.queryByTestId("suggestion-shape")).toBeNull();
    expect(objects()).toBe("1");
    expect(undoDisabled()).toBe("true");
  });

  it("asks over the box with Shift held, accepting nothing", async () => {
    await open();
    await armSuggest();

    click(100, 100, { shift: true });

    await waitFor(() => expect(asks()).toBe(1));
    await screen.findByTestId("suggestion-shape");
    expect(boxSelected()).toBe("false");
    expect(objects()).toBe("1");
    expect(undoDisabled()).toBe("true");
    expect(writes()).toBe(0);
  });

  it.each(["mouse", "pen", "touch"] as const)("asks over the box with Draw over on, from a %s", async (pointerType) => {
    await open();
    await armSuggest();
    await userEvent.click(screen.getByTestId("tool-draw-over"));
    expect(screen.getByTestId("tool-draw-over").getAttribute("aria-pressed")).toBe("true");

    click(100, 100, { pointerType });

    await waitFor(() => expect(asks()).toBe(1));
    expect(boxSelected()).toBe("false");
    expect(objects()).toBe("1");
    expect(writes()).toBe(0);
  });

  it.each(["pen", "touch"] as const)("picks from a %s exactly as from a mouse with Draw over off", async (pointerType) => {
    await open();
    await armSuggest();

    click(100, 100, { pointerType });
    await settle();

    expect(asks()).toBe(0);
    expect(boxSelected()).toBe("true");
  });
});

describe("a read-only frame", () => {
  it("selects on a click and offers nothing that writes", async () => {
    annotatable = false;
    await open();
    expect(screen.queryByTestId("tool-bbox")).toBeNull();
    expect(screen.queryByTestId("tool-draw-over")).toBeNull();

    click(100, 100);
    await settle();

    expect(boxSelected()).toBe("true");
    expect(screen.queryByTestId("tool-bbox")).toBeNull();
    expect(screen.queryByTestId("tool-draw-over")).toBeNull();
    expect(writes()).toBe(0);
  });
});

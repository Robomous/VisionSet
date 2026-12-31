/**
 * The suggest gesture wired end to end: arm, click, preview, accept, save.
 *
 * Driven through `AnnotationPage` rather than through the parts, on `topBar`'s
 * argument: every claim here is about how the pieces are wired — that a press
 * reaches the route instead of the drawing tool, that the preview is outside the
 * command log until somebody accepts it, and that the annotation which finally
 * leaves carries where it came from. None of the three is visible from a
 * component in isolation.
 *
 * The wire is stubbed with a route table rather than mocked at the hook, so what
 * is asserted is **the request that actually leaves**.
 *
 * jsdom has no layout, so every rectangle is zero and a click lands at the
 * asset's origin. That is fine and is the reason no assertion here is about
 * *where* the shape came out: the coordinates a press converts to are a browser
 * claim and belong in `e2e/`. What is testable here is the wiring.
 */

import { withOffers } from "../testing/offers";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { JSX, ReactNode } from "react";

import { KEEP_DRAWING_TOOL_PREF, clearPrefs, readPref, writeFlagPref, writePref } from "../data/prefs";
import { AnnotationPage } from "./AnnotationPage";
import { TooltipProvider } from "@robomous/ui-core";
import { harnessQueryClient, renderWithData } from "../testing/dataHarness";
import type { QueryClient } from "@tanstack/react-query";
import { inferenceKeys } from "../data/inferenceQueries";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { assetActions, batchActions, jobActions } from "../testing/wire.fixtures.js";
const PROJECT = "11111111-1111-4111-8111-111111111111";
const BATCH = "22222222-2222-4222-8222-222222222222";
const JOB = "33333333-3333-4333-8333-333333333333";
const ASSET = "44444444-4444-4444-8444-444444444444";
/** The second frame, so "switching assets discards" has somewhere to switch to. */
const ASSET_TWO = "55555555-5555-4555-8555-555555555555";
const CONNECTION = "66666666-6666-4666-8666-666666666666";
/** A second capable connection, so "which one" is a question worth asking. */
const OTHER_CONNECTION = "88888888-8888-4888-8888-888888888888";
const MODEL_REF = "facebook/sam2-hiera-base-plus@main";

const SCHEMA = {
  project_id: PROJECT,
  version: 1,
  description: null,
  created_at: null,
  provenance: "curated",
  classes: [
    { name: "vehicle", geometries: ["bbox"], color: "#3355ff", attributes: [] },
    { name: "lane-area", geometries: ["polygon"], color: null, attributes: [] },
    // Drawable, and not suggestible: a mask narrows to a region and a lane is an
    // open path. It is what parks the tool, and it is a `polyline` rather
    // than a tag on purpose — a class that can still be drawn on is the case where
    // a parked tool swallowing presses would be a bug rather than a nuisance.
    { name: "lane", geometries: ["polyline"], color: null, attributes: [] },
    // The only class here that accepts more than one shape, and the reason it had
    // to be added: every fixture in this file was single-geometry, so the whole
    // suite could not see which of a set the request asked for. Last, so
    // `suggestClassFor`'s "the schema's first suggestible class" fallback still
    // answers `vehicle` and no existing expectation moves.
    { name: "sign", geometries: ["bbox", "polygon"], color: null, attributes: [] },
    {
      name: "person",
      geometries: ["keypoints"],
      color: null,
      attributes: [],
      keypoints: { names: ["head", "hip"], skeleton: [[0, 1]] },
    },
  ],
};

interface Sent {
  readonly method: string;
  readonly path: string;
  readonly body: string;
}

const sent: Sent[] = [];

/** The connection rows the workspace answers with. Replaced per test. */
let connections: readonly Record<string, unknown>[] = [];
/** What `POST /inference/suggest` answers, or the refusal it answers with. */
let suggestion: Record<string, unknown> | null = null;
let suggestRefusal: { status: number; code: string; message: string } | null = null;
/**
 * A latch the suggest route waits on, for the cases about *how long* a wait is.
 *
 * A held response rather than a sleep: the indicator's thresholds are real
 * milliseconds, so a test about them has to keep a request genuinely out, and the
 * one thing it must not do is race a timer against a fixed delay. `held()` opens
 * the latch and the test decides when to close it.
 */
let suggestHold: { readonly wait: Promise<void>; readonly release: () => void } | null = null;
/** What `POST /inference/detect` answers. */
let detection: Record<string, unknown> | null = null;
/** A latch the detect route waits on, as `suggestHold` is for the suggest route. */
let detectHold: { readonly wait: Promise<void>; readonly release: () => void } | null = null;

/** What `POST .../proposals` answers, or the refusal it answers with. */
let proposals: Record<string, unknown> | null = null;
let acceptRefusal: { status: number; code: string } | null = null;
let deleting = (): Promise<Response> => Promise.resolve(new Response(null, { status: 204 }));

function held(): { readonly release: () => void } {
  let open = (): void => {};
  const wait = new Promise<void>((resolve) => {
    open = resolve;
  });
  suggestHold = { wait, release: open };
  return { release: open };
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

function connectionRow(
  setup: "ready" | "not_set_up",
  overrides: Record<string, unknown> = {},
): Record<string, unknown> {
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
    setup_state: setup,
    allowed_actions: [],
    // What the server resolved from this model's own config. A row that has
    // never been downloaded declares nothing, which is why the default only
    // makes sense beside `setup`.
    capabilities: setup === "ready" ? ["point_suggest"] : [],
    produces: setup === "ready" ? ["bbox", "polygon"] : [],
    // Not optional on the wire, so not optional here — the generated runtime
    // check refuses a response missing them.
    download: null,
    integrity_check: null,
    weights_cache: null,
    created_at: "2026-08-08T00:00:00Z",
    updated_at: "2026-08-08T00:00:00Z",
    ...overrides,
  });
}

/** A second connection this tool could equally go through. */
function theOtherSam(): Record<string, unknown> {
  return connectionRow("ready", {
    id: OTHER_CONNECTION,
    name: "the big one",
    model_id: "facebook/sam2-hiera-large",
  });
}

/** The workspace as it was observed: one ready connection, and it answers words. */
function aDetector(): Record<string, unknown> {
  return connectionRow("ready", {
    id: "77777777-7777-4777-8777-777777777777",
    name: "grounding dino",
    model_id: "IDEA-Research/grounding-dino-tiny",
    capabilities: ["text_detect"],
  });
}

let assetSize: { width: number | null; height: number | null } = { width: 640, height: 480 };
/** Whether the wire declares the frame annotatable; off is a read-only page. */
let annotatable = true;

function assetRow(id: string, hash: string): Record<string, unknown> {
  return {
    id,
    project_id: PROJECT,
    modality: "image",
    point_cloud: null,
    group_label: null,
    has_depth: false,
    content_hash: hash.padEnd(64, "0"),
    ...assetSize,
    format: "png",
    thumbnail_hash: null,
    frame_index: null,
    frame_timestamp: null,
    source_id: null,
    ingested_at: null,
    job_id: JOB,
    progress: "unannotated",
    allowed_actions: annotatable ? assetActions("unannotated", { batchState: "in_annotation" }) : [],
    annotation_count: 0,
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

let stored: Record<string, unknown>[] = [];

function answer(path: string): unknown {
  if (path === "/inference/connections") {
    return { items: connections, total: connections.length };
  }
  if (path === "/inference/providers") return { items: [], total: 0 };
  if (path === `/jobs/${JOB}`) {
    return {
      id: JOB,
      batch_id: BATCH,
      state: "in_progress",
      asset_count: 2,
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
      asset_count: 2,
      allowed_actions: batchActions("in_annotation", { settled: false }),
      modalities: ["image"],
      promoted_asset_count: 0,
      parent_batch_id: null,
      pre_label_run: null,
      progress: {
        unannotated: 2,
        pre_labeled: 0,
        annotated: 0,
        skipped: 0,
        review_pending: 0,
        accepted: 0,
        total: 2,
      },
    };
  }
  if (path.endsWith("/schema/versions/1") || path.endsWith("/schema")) return SCHEMA;
  if (path.endsWith("/assets")) {
    return { items: [assetRow(ASSET, "abcdef0"), assetRow(ASSET_TWO, "1234560")], total: 2 };
  }
  if (path.endsWith("/annotations")) return { items: stored, total: stored.length };
  return { items: [], total: 0 };
}

beforeEach(() => {
  sent.length = 0;
  stored = [];
  // The remembered model choice is a preference like any other, and a test
  // that inherited the last one's would pass alone and fail in a suite.
  clearPrefs();
  connections = [connectionRow("ready")];
  assetSize = { width: 640, height: 480 };
  annotatable = true;
  suggestion = {
    model_ref: MODEL_REF,
    confidence: 0.9125,
    regions: [
      {
        geometry: { type: "bbox", x: 12, y: 34, width: 56, height: 78 },
        contour: [],
      },
    ],
    applied: { tolerance: 1 },
    // Declared as the server declares it for a box class: nothing at all, so the
    // bar renders no Detail. It works none of that out for itself.
    parameters: [],
  };
  suggestRefusal = null;
  suggestHold = null;
  detection = null;
  detectHold = null;
  proposals = null;
  acceptRefusal = null;
  deleting = () => Promise.resolve(new Response(null, { status: 204 }));
  vi.stubGlobal("matchMedia", (query: string) => ({
    media: query,
    matches: true,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
  // The tool palette's tooltips open on the same hover `userEvent.click`
  // produces. See `testing/resizeObserver.ts`.
  stubResizeObserver();
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    if (request.method !== "GET") {
      sent.push({ method: request.method, path, body: await request.clone().text() });
      if (path === "/inference/suggest") {
        if (suggestHold !== null) await suggestHold.wait;
        if (suggestRefusal !== null) {
          return new Response(
            JSON.stringify({
              code: suggestRefusal.code,
              message: suggestRefusal.message,
            }),
            { status: suggestRefusal.status, headers: { "content-type": "application/json" } },
          );
        }
        return new Response(JSON.stringify(suggestion), {
          status: 200,
          headers: { "content-type": "application/json" },
        });
      }
      if (path === "/inference/detect") {
        if (detectHold !== null) await detectHold.wait;
        return new Response(JSON.stringify(detection), {
          status: 200,
          headers: { "content-type": "application/json" },
        });
      }
      if (path === `/jobs/${JOB}/assets/${ASSET}/proposals`) {
        if (suggestHold !== null) await suggestHold.wait;
        return json(proposals);
      }
      if (path === `/jobs/${JOB}/assets/${ASSET}/proposals/accept`) {
        if (acceptRefusal !== null) {
          return json({ code: acceptRefusal.code, message: "refused" }, acceptRefusal.status);
        }
        const { proposals: kept } = JSON.parse(sent[sent.length - 1].body) as {
          proposals: Record<string, unknown>[];
        };
        stored = kept.map((one) => ({
          id: crypto.randomUUID(),
          asset_id: ASSET,
          label_class: one["label_class"],
          schema_version: 1,
          geometry: one["geometry"],
          attributes: {},
          provenance: "model",
          model_ref: MODEL_REF,
          confidence: one["confidence"],
          job_id: JOB,
          inference: {
            model_id: "facebook/sam2-hiera-base-plus",
            model_revision: "main",
            task: "segment",
            prompt: "box_suggest",
            runtime: "sam",
            components: [],
          },
        }));
        return json({ already_accepted: 0, written: stored });
      }
      if (path.endsWith("/annotations") && request.method === "DELETE") {
        const answered = await deleting();
        const gone = new Set(new URL(request.url).searchParams.getAll("id"));
        if (answered.ok) stored = stored.filter((row) => !gone.has(row["id"] as string));
        return answered;
      }
      if (path.endsWith("/annotations") && request.method === "POST") {
        const bodies = JSON.parse(sent[sent.length - 1].body) as Record<string, unknown>[];
        // As the kernel does: a claim becomes the connection's record, and is not stored itself.
        const written = bodies.map(({ suggested_by: claim, ...body }) => ({
          id: crypto.randomUUID(),
          schema_version: 1,
          job_id: JOB,
          ...Object.fromEntries(Object.entries(body).filter(([key]) => key !== "suggested_in_browser")),
          inference:
            claim == null
              ? null
              : {
                  model_id: "facebook/sam2-hiera-base-plus",
                  model_revision: "main",
                  task: "detect",
                  prompt: (claim as { prompt: string }).prompt,
                  runtime: "sam",
                },
        }));
        stored = [...stored, ...written];
        return new Response(JSON.stringify({ items: written, total: written.length }), {
          status: 200,
          headers: { "content-type": "application/json" },
        });
      }
      return new Response(JSON.stringify({}), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    }
    return new Response(JSON.stringify(answer(path)), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
  globalThis.sessionStorage.clear();
});

function mount(node: ReactNode): JSX.Element {
  return <TooltipProvider>{node}</TooltipProvider>;
}

async function open(onConfigureInference?: () => void, queryClient?: QueryClient): Promise<void> {
  renderWithData(
    mount(
      <AnnotationPage
        jobId={JOB}
        {...(onConfigureInference === undefined ? {} : { onConfigureInference })}
      />,
    ),
    ...(queryClient === undefined ? [] : [{ queryClient }]),
  );
  await screen.findByTestId("annotation-page");
}

/** Arm the suggest tool from the strip, and wait for its bar to answer. */
async function arm(): Promise<void> {
  await userEvent.click(screen.getByTestId("tool-suggest"));
  await screen.findByTestId("suggest-bar");
}

/**
 * One press on the canvas, at a client position.
 *
 * jsdom's rect is all zeros and the initial view is identity, so a client
 * coordinate here **is** an asset coordinate — which is what lets a test place a
 * press inside or outside a 640 × 480 frame without any layout. `alt` is D2's
 * negative point.
 */
function clickCanvasAt(clientX: number, clientY: number, alt = false): void {
  fireEvent.pointerDown(screen.getByTestId("annotator-pane"), {
    button: 0,
    clientX,
    clientY,
    altKey: alt,
    pointerId: 1,
  });
}

/** One press well inside the asset. `alt` is D2's negative point. */
function clickCanvas(alt = false): void {
  clickCanvasAt(100, 100, alt);
}

/** Every suggest request that has left, newest last. */
function asks(): readonly Record<string, unknown>[] {
  return sent
    .filter((row) => row.path === "/inference/suggest")
    .map((row) => JSON.parse(row.body) as Record<string, unknown>);
}

describe("an asset with no usable pixel frame", () => {
  it.each([
    ["unmeasured", { width: null, height: null }],
    ["zero-sized", { width: 0, height: 0 }],
  ])("refuses a %s asset instead of annotating a 0 × 0 frame", async (_name, size) => {
    assetSize = size;
    renderWithData(mount(<AnnotationPage jobId={JOB} />));
    await screen.findByText("ASSET_FRAME_INVALID");
    expect(screen.queryByTestId("annotation-page")).toBeNull();
  });
});

describe("arming the tool", () => {
  it("arms idle on a class that can hold the answer, and disarms when it is pressed again", async () => {
    await open();
    // A job nobody suggests on makes no inference request at all.
    expect(screen.getByTestId("tool-suggest")).toBeTruthy();

    await arm();

    await waitFor(() => {
      expect(screen.getByTestId("suggest-idle")).toBeTruthy();
    });
    // Nothing was armed before; the strip's own rule moves the active class to
    // one that derives the tool asked for — here, the first suggestible class.
    expect(screen.getByTestId("class-row-vehicle").getAttribute("data-selected")).toBe("true");
    await userEvent.click(screen.getByTestId("tool-suggest"));
    expect(screen.queryByTestId("suggest-bar")).toBeNull();
  });

});

/**
 * The class moving under an armed tool.
 *
 * The session survives it. Replacing `withClass` in the page's effect with
 * `setSession(null)` turns every test here red, starting with the first.
 */
describe("the active class moves and the tool stays armed", () => {

  it("discards a preview the new class may not be able to hold, stays armed and asks under it", async () => {
    await open();
    await arm();
    clickCanvas();
    await screen.findByTestId("suggestion-shape");

    await userEvent.click(screen.getByTestId("class-row-lane-area-name"));

    // The shape was answered under `vehicle`'s allowed kinds; accepting it as a
    // `lane-area` could write a geometry that class does not admit.
    expect(screen.queryByTestId("suggestion-shape")).toBeNull();
    expect(screen.getByTestId("suggest-bar")).toBeTruthy();
    // And nothing reached the document on the way past.
    expect(screen.getByTestId("tool-undo").getAttribute("aria-disabled")).toBe("true");
    expect(screen.getByTestId("object-count").textContent).toBe("0");
    // Still armed, and the next ask is under the new class.
    clickCanvas();
    await waitFor(() => expect(asks()).toHaveLength(2));
    expect(asks()[1]!["allowed_geometries"]).toEqual(["polygon"]);
  });

  it("parks on a class that can hold nothing, and says why; re-arms on the way back, and offers a way out", async () => {
    await open();
    await arm();

    await userEvent.click(screen.getByTestId("class-row-lane-name"));

    const parked = await screen.findByTestId("suggest-parked");
    expect(parked.textContent).toContain("lane");
    // Principle 9: dimmed with the reason readable, never a bare disabled state.
    const button = screen.getByTestId("tool-suggest");
    expect(button.getAttribute("aria-disabled")).toBe("true");
    expect(button.getAttribute("aria-label")).toContain("lane");
    // Still lit, because it is still armed. Both halves are true at once.
    expect(button.getAttribute("data-active")).toBe("true");
    await userEvent.click(screen.getByTestId("class-row-lane-area-name"));

    // Nobody pressed the tool again; the armed intent was remembered.
    await screen.findByTestId("suggest-idle");
    expect(screen.getByTestId("tool-suggest").getAttribute("aria-disabled")).toBeNull();
    await userEvent.click(screen.getByTestId("class-row-lane-name"));
    await screen.findByTestId("suggest-parked");
    await userEvent.click(screen.getByTestId("suggest-discard"));
    expect(screen.queryByTestId("suggest-bar")).toBeNull();
    expect(screen.getByTestId("tool-suggest").getAttribute("aria-disabled")).toBeNull();
  });

  it("leaves the canvas alone while parked, so the class can still be drawn", async () => {
    await open();
    await arm();
    await userEvent.click(screen.getByTestId("class-row-lane-name"));
    await screen.findByTestId("suggest-parked");

    clickCanvas();

    // The press reached the interaction machine — a lane is being drawn — and no
    // request left for a suggestion nobody can hold.
    expect(screen.getByTestId("pending-polygon")).toBeTruthy();
    expect(asks()).toHaveLength(0);
  });

  it("still disarms and discards when the asset changes, which is unchanged", async () => {
    await open();
    await arm();
    clickCanvas();
    await screen.findByTestId("suggestion-shape");

    await userEvent.click(screen.getByTestId("next-asset"));

    // D2's other discard, enforced by the per-asset remount rather than by an
    // effect — and the one a class switch was wrongly grouped with.
    await waitFor(() => expect(screen.queryByTestId("suggest-bar")).toBeNull());
    expect(screen.queryByTestId("suggestion-shape")).toBeNull();
    expect(screen.getByTestId("tool-select").getAttribute("data-active")).toBe("true");
    expect(screen.getByTestId("class-row-vehicle").getAttribute("data-selected")).toBeNull();
  });

  it("disarms on the next frame with the keep-drawing-tool preference on, leaving only the manual tool", async () => {
    writeFlagPref(KEEP_DRAWING_TOOL_PREF, true);
    await open();
    await arm();
    clickCanvas();
    await screen.findByTestId("suggestion-shape");

    await userEvent.click(screen.getByTestId("next-asset"));

    await waitFor(() => expect(screen.getByTestId("annotation-page").dataset["asset"]).toBe(ASSET_TWO));
    expect(screen.queryByTestId("suggest-bar")).toBeNull();
    expect(screen.getByTestId("tool-suggest").getAttribute("data-active")).toBe("false");
    expect(screen.getByTestId("tool-bbox").getAttribute("data-active")).toBe("true");
    expect(screen.getByTestId("class-row-vehicle").getAttribute("data-selected")).toBe("true");
    clickCanvas();
    expect(asks()).toHaveLength(1);
  });

  it("drops a suggestion that answers after the frame changed, and asks nothing there", async () => {
    await open();
    // A visit first, so the destination's annotations are cached and the step
    // below swaps frames without passing through the loading state.
    await userEvent.click(screen.getByTestId("next-asset"));
    await waitFor(() => expect(screen.getByTestId("annotation-page").dataset["asset"]).toBe(ASSET_TWO));
    await userEvent.click(screen.getByTestId("prev-asset"));
    await waitFor(() => expect(screen.getByTestId("annotation-page").dataset["asset"]).toBe(ASSET));
    const gate = held();
    await arm();
    clickCanvas();
    await screen.findByTestId("suggest-asking");

    await userEvent.click(screen.getByTestId("next-asset"));
    await waitFor(() => expect(screen.getByTestId("annotation-page").dataset["asset"]).toBe(ASSET_TWO));
    gate.release();
    await waitFor(() => expect(sent.filter((row) => row.path === "/inference/suggest")).toHaveLength(1));
    await new Promise((resolve) => setTimeout(resolve, 50));

    expect(screen.queryByTestId("suggest-bar")).toBeNull();
    expect(screen.queryByTestId("suggestion-shape")).toBeNull();
    expect(screen.getByTestId("object-count").textContent).toBe("0");
    expect(asks()).toHaveLength(1);
    expect(asks()[0]?.["asset_id"]).toBe(ASSET);
  });
});

describe("a click asks the model", () => {
  it("sends the asset, the connection and the class's own geometry kinds", async () => {
    await open();
    await arm();
    expect(screen.queryByTestId("suggest-shape")).toBeNull();
    clickCanvas();

    await waitFor(() => expect(asks()).toHaveLength(1));
    const ask = asks()[0];
    expect(ask["project_id"]).toBe(PROJECT);
    expect(ask["asset_id"]).toBe(ASSET);
    expect(ask["connection_id"]).toBe(CONNECTION);
    // The caller's schema, not a preference: `vehicle` is a bbox class, so a
    // polygon answer would be a suggestion that could not be accepted.
    expect(ask["allowed_geometries"]).toEqual(["bbox"]);
    expect(ask["label_class"]).toBe("vehicle");
    expect(ask["positive"]).toHaveLength(1);
    expect(ask["negative"]).toEqual([]);
    fireEvent.pointerUp(screen.getByTestId("annotator-pane"), {
      button: 0,
      clientX: 140,
      clientY: 140,
      pointerId: 1,
    });

    await waitFor(() => expect(asks()).toHaveLength(1));
    expect(screen.getByTestId("object-count").textContent).toBe("0");
  });

  /**
   * A class accepting a set, and the shape the answer must come back in.
   *
   * The request carries `allowed_geometries`, and the server narrows a mask by
   * preferring polygon over box whenever both are named (`masks.py::target_kind`).
   * So a class taking both, asked for both, is answered as a polygon **whatever
   * the tool strip is showing** — which is what shipped when a class became a set
   * and nothing threaded the held tool into this request.
   *
   * Sending the one shape the strip resolved is what makes the two agree. It stays
   * within the field's contract, since the kind asked for is still one the class
   * admits.
   */
  it("asks for the shape the tool strip is showing", async () => {
    await open();
    // Arm the class first: `sign` is suggestible so arming the tool keeps it rather than falling back.
    await userEvent.click(screen.getByTestId("class-row-sign-name"));
    await arm();
    clickCanvas();

    await waitFor(() => expect(asks()).toHaveLength(1));
    // Box, because `toolForClass` resolves the first drawable geometry with no
    // preference held — the same answer the strip gives.
    expect(asks()[0]["allowed_geometries"]).toEqual(["bbox"]);
  });

  it("follows the shape picker to the other shape", async () => {
    await open();
    await userEvent.click(screen.getByTestId("class-row-sign-name"));
    await userEvent.click(screen.getByTestId("tool-polygon"));
    await arm();
    clickCanvas();

    await waitFor(() => expect(asks()).toHaveLength(1));
    expect(asks()[0]["allowed_geometries"]).toEqual(["polygon"]);
  });

  it("offers the same choice in the tool's bar, for a class that admits both", async () => {
    await open();
    await userEvent.click(screen.getByTestId("class-row-sign-name"));
    await arm();

    // Box, the strip's resolution with no preference held — the bar reads the
    // same preference and never one of its own.
    const shape = screen.getByTestId("suggest-shape");
    expect(shape.textContent).toContain("Box");
    await userEvent.click(shape);
    await userEvent.click(await screen.findByTestId("suggest-shape-polygon"));
    await waitFor(() => expect(screen.getByTestId("suggest-shape").textContent).toContain("Polygon"));
    // One preference, so the rail's own polygon tool follows the bar.
    expect(screen.getByTestId("tool-polygon").getAttribute("aria-pressed")).toBe("true");
    clickCanvas();

    await waitFor(() => expect(asks()).toHaveLength(1));
    expect(asks()[0]["allowed_geometries"]).toEqual(["polygon"]);
  });

  it("draws the answer as a preview: dashed, faint, and tagged ✦ with its class and score", async () => {
    await open();
    await arm();
    clickCanvas();

    const shape = await screen.findByTestId("suggestion-shape");
    expect(shape.getAttribute("stroke-dasharray")).toBeTruthy();
    expect(Number(shape.getAttribute("fill-opacity"))).toBeLessThan(0.1);
    const tag = screen.getByTestId("tag-layer").querySelector("[data-tag-kind='suggestion']");
    expect(tag?.textContent).toBe("vehicle91%");
    expect(tag?.querySelector("[data-tag-confidence]")?.getAttribute("data-tag-confidence")).toBe("high");
    // …and its decisions ride it: the review bar, with the same score.
    expect(screen.getByTestId("suggest-review-score").textContent).toBe("91%");
  });

  it("sends the accumulated points on a refine, never a diff", async () => {
    await open();
    await arm();
    clickCanvas();
    await waitFor(() => expect(asks()).toHaveLength(1));

    clickCanvas(true);
    await waitFor(() => expect(asks()).toHaveLength(2));

    const second = asks()[1];
    // The route is stateless, so "the model already knows about my first click"
    // is not a thing that can be true.
    expect(second["positive"]).toHaveLength(1);
    expect(second["negative"]).toHaveLength(1);
  });

});

/**
 * The stage surround is not the asset.
 *
 * The pane spans the whole viewport on purpose, so a press in the margin around
 * the picture reaches the adapter with a coordinate outside the frame. A *drag*
 * wants that — "make the box this big" survives leaving the picture. A prompt
 * point cannot use it: there is nothing under the margin to segment.
 *
 * Before this, such a press was a prompt like any other. Measured on the fixture
 * below: a click at (900, 700) on a 640 × 480 asset sent
 * `positive: [{"x":900,"y":700}]`, painted a dot there, and drew whatever came
 * back.
 */
describe("a press outside the asset is not a prompt", () => {

  it("sends nothing, shows nothing and records no point, so the next real click is still the first one", async () => {
    await open();
    await arm();
    clickCanvasAt(900, 700);
    clickCanvasAt(320, -40);
    clickCanvasAt(-5, 200, true);
    await waitFor(() => expect(screen.getByTestId("suggest-idle")).toBeTruthy());
    expect(asks()).toHaveLength(0);
    expect(screen.queryByTestId("suggestion-shape")).toBeNull();

    clickCanvas();

    await waitFor(() => expect(asks()).toHaveLength(1));
    // One point, not three. A dropped press that had quietly accumulated would
    // send the model two coordinates nobody clicked on.
    expect(asks()[0]["positive"]).toHaveLength(1);
    expect(asks()[0]["negative"]).toEqual([]);
  });

  it("leaves a preview that is already showing exactly where it is", async () => {
    await open();
    await arm();
    clickCanvas();
    await screen.findByTestId("suggestion-shape");

    clickCanvasAt(900, 700);

    // Not a refine, and not a discard either: nothing happened at all, so the
    // shape a person was about to accept is still there and still acceptable.
    expect(screen.getByTestId("suggestion-shape")).toBeTruthy();
    expect(asks()).toHaveLength(1);
  });

  it("counts the asset's own edge as inside", async () => {
    await open();
    await arm();

    // The last row of pixels is part of the picture; a rule that excluded it
    // would make the border a place where a press silently stopped working.
    clickCanvasAt(640, 480);

    await waitFor(() => expect(asks()).toHaveLength(1));
  });

  it("asks in asset pixels, so the same screen position changes answer under zoom", async () => {
    await open();
    await arm();

    // Outside at 1x: the asset is 640 wide and this is 700.
    clickCanvasAt(700, 100);
    await waitFor(() => expect(screen.getByTestId("suggest-idle")).toBeTruthy());
    expect(asks()).toHaveLength(0);

    // The same screen position, one zoom step in. jsdom's pane measures zero, so
    // zooming about its centre leaves the pan at the origin and 700 screen
    // pixels is now 560 asset pixels — inside. A bounds check written against
    // screen coordinates would still refuse it.
    await userEvent.click(screen.getByTestId("zoom-in"));
    clickCanvasAt(700, 100);

    await waitFor(() => expect(asks()).toHaveLength(1));
    expect(asks()[0]["positive"]).toEqual([{ x: 560, y: 80 }]);
  });
});

describe("what the wait looks like, and where it is not reported", () => {
  /*
    The bar is the only surface that says a request is out (#557). A ring at the
    click point and a busy cursor were both removed: sitting on the picture next
    to the pointer, they read as the machine having hung rather than as work in
    progress, and the tool's bar already says so in words.

    Real timers, because the request is real: the route is held open, so the wait
    is genuine rather than simulated, and `findBy*` does the waiting that a fixed
    sleep would guess at.
  */

  it("says so in the bar and puts nothing at all on the canvas", async () => {
    const gate = held();
    await open();
    await arm();
    clickCanvas();

    await screen.findByTestId("suggest-asking");
    // The mutation test for the removal: restore either affordance and one of
    // these turns red.
    expect(screen.queryByTestId("suggest-halo")).toBeNull();
    expect(screen.getByTestId("annotator-pane").style.cursor).not.toBe("progress");

    gate.release();
    await screen.findByTestId("suggest-shown");
    expect(screen.queryByTestId("suggest-halo")).toBeNull();
  });

  it("keeps the shape drawn through a refine, while the bar reports the new ask", async () => {
    await open();
    await arm();
    clickCanvas();
    await screen.findByTestId("suggestion-shape");

    const gate = held();
    clickCanvasAt(140, 160);
    await screen.findByTestId("suggest-asking");
    // The best answer anyone has stays on screen while the next one is fetched.
    expect(screen.getByTestId("suggestion-shape")).toBeTruthy();

    gate.release();
    await screen.findByTestId("suggest-shown");
  });

  it("clears the report when the answer is a refusal", async () => {
    const gate = held();
    await open();
    await arm();
    clickCanvas();
    await screen.findByTestId("suggest-asking");

    suggestRefusal = { status: 422, code: "UNSUPPORTED_PROMPT", message: "not a segmenter" };
    gate.release();

    await screen.findByTestId("suggest-refused");
    expect(screen.getByTestId("suggest-tip").textContent).toContain("not a segmenter");
    expect(screen.queryByTestId("suggest-asking")).toBeNull();
  });
});

describe("the preview is outside the document and outside the history", () => {

  it("discards on Esc without touching the document", async () => {
    await open();
    await arm();
    clickCanvas();
    await screen.findByTestId("suggestion-shape");
    expect(screen.getByTestId("tool-undo").getAttribute("aria-disabled")).toBe("true");
    expect(screen.getByTestId("object-count").textContent).toBe("0");

    await userEvent.click(screen.getByTestId("suggest-discard"));

    expect(screen.queryByTestId("suggestion-shape")).toBeNull();
    expect(screen.getByTestId("tool-undo").getAttribute("aria-disabled")).toBe("true");
    // Armed still, not put away: somebody who cleared a preview is about to
    // click again.
    expect(screen.getByTestId("suggest-bar")).toBeTruthy();
  });
});

describe("a pose selected before the suggestion (#1508)", () => {
  it("leaves Esc the suggestion's discard", async () => {
    stored = [
      {
        id: "kp-1",
        asset_id: ASSET,
        label_class: "person",
        schema_version: 1,
        geometry: { type: "keypoints", points: [[300, 300], [300, 400]], visibility: [2, 2] },
        attributes: {},
        provenance: "human",
        model_ref: null,
        confidence: null,
        job_id: JOB,
        inference: null,
      },
    ];
    await open();
    await userEvent.click(await screen.findByRole("button", { name: /^Person 1, person/ }));
    await arm();
    clickCanvas();
    await screen.findByTestId("suggestion-shape");

    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByTestId("suggestion-shape")).toBeNull();
  });
});

describe("acceptance", () => {

  /**
   * **The mutation test for D4's provenance.** Drop the three overrides in
   * `acceptedAnnotation` and this is what turns red: the annotation that leaves
   * claims a human drew it, and the model that proposed it is unrecorded.
   */
  it("adds one object as one undo step, and writes it through the ordinary create path with where it came from", async () => {
    await open();
    await arm();
    clickCanvas();
    await screen.findByTestId("suggestion-shape");
    await userEvent.click(screen.getByTestId("suggest-accept"));
    expect(screen.getByTestId("object-count").textContent).toBe("1");
    expect(screen.getByTestId("tool-undo").getAttribute("aria-disabled")).toBeNull();
    expect(screen.queryByTestId("suggestion-shape")).toBeNull();

    // `mod+s`, the one explicit save left now that the page saves on its own.
    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("{Control>}s{/Control}");

    await waitFor(() => {
      expect(sent.some((row) => row.path.endsWith("/annotations"))).toBe(true);
    });
    const write = sent.find((row) => row.path.endsWith("/annotations"));
    const body = JSON.parse(write?.body ?? "[]") as readonly Record<string, unknown>[];
    expect(body).toHaveLength(1);
    expect(body[0]["provenance"]).toBe("model");
    expect(body[0]["model_ref"]).toBe(MODEL_REF);
    expect(body[0]["confidence"]).toBe(0.9125);
    expect(body[0]["label_class"]).toBe("vehicle");
    expect(body[0]["geometry"]).toEqual({ type: "bbox", x: 12, y: 34, width: 56, height: 78 });
    // The connection that answered and the prompt kind; never the model, which the
    // server reads from the connection, and never the points.
    expect(body[0]["suggested_by"]).toEqual({ connection_id: CONNECTION, prompt: "point_suggest", task: null });
    // The details show the record the save answered with, before any reload.
    await userEvent.click(screen.getByTestId("object-model-0"));
    await waitFor(() => expect(screen.getByTestId("object-record-0-prompt").textContent).toBe("Point prompt"));
    expect(screen.getByTestId("object-record-0-runtime").textContent).toBe("sam");
  });

  it("claims no connection for an answer naming a model the connection does not run", async () => {
    suggestion = { ...suggestion, model_ref: "someone/else@1" };
    await open();
    await arm();
    clickCanvas();
    await screen.findByTestId("suggestion-shape");
    await userEvent.click(screen.getByTestId("suggest-accept"));
    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("{Control>}s{/Control}");

    await waitFor(() => expect(sent.some((row) => row.path.endsWith("/annotations"))).toBe(true));
    const write = sent.find((row) => row.path.endsWith("/annotations"));
    const body = JSON.parse(write?.body ?? "[]") as readonly Record<string, unknown>[];
    expect(body[0]["model_ref"]).toBe("someone/else@1");
    expect(body[0]["suggested_by"]).toBeNull();
  });
});

describe("a clicked shape already labeled", () => {
  const BOX = { type: "bbox", x: 12, y: 34, width: 56, height: 78 };
  const label = (id: string, geometry: Record<string, unknown>): Record<string, unknown> => ({
    id,
    asset_id: ASSET,
    label_class: "vehicle",
    schema_version: 1,
    geometry,
    attributes: {},
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: JOB,
    inference: null,
  });
  const matching = (geometry: Record<string, unknown> = BOX, contour: unknown[] = []): Record<string, unknown> => ({
    ...suggestion,
    regions: [{ geometry, contour, already_labeled: true }],
    parameters: contour.length === 0 ? [] : ["tolerance"],
  });
  const press = async (keys: string): Promise<void> => {
    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard(keys);
  };

  async function clicked(): Promise<void> {
    stored = [label("a0000000-0000-4000-8000-000000000001", BOX)];
    suggestion = matching();
    await open();
    await waitFor(() => expect(screen.getByTestId("object-count").textContent).toBe("1"));
    await arm();
    clickCanvas();
    await screen.findByTestId("suggest-review-labeled");
  }

  /** Leaves an edit nothing has saved: an accepted shape, saved, then undone. */
  async function unsavedEdit(): Promise<void> {
    await open();
    await arm();
    clickCanvas();
    await screen.findByTestId("suggestion-shape");
    await press("{Enter}");
    await press("{Control>}s{/Control}");
    await waitFor(() => expect(screen.getByTestId("save-state").dataset["state"]).not.toBe("dirty"));
    await waitFor(() => expect(sent.some((row) => row.path.endsWith("/annotations"))).toBe(true));
    await new Promise((resolve) => setTimeout(resolve, 50));
    await userEvent.click(screen.getByTestId("tool-undo"));
    await waitFor(() => expect(screen.getByTestId("object-count").textContent).toBe("0"));
    sent.length = 0;
  }

  it("is marked, stays chosen, and is still accepted on purpose", async () => {
    await clicked();
    expect(screen.getByTestId("suggest-status").textContent).toContain("Already labeled · accept to add it anyway");
    expect(screen.getByTestId("suggestion-preview").getAttribute("data-chosen")).toBe("true");
    // Nothing was unsaved, so the click sent the ask and no save.
    expect(sent.map((row) => row.path)).toEqual(["/inference/suggest"]);
    await press("{Enter}");
    expect(screen.getByTestId("object-count").textContent).toBe("2");
  });

  it("is not marked when the server says it is new, or compared nothing", async () => {
    await open();
    await arm();
    clickCanvas();
    await screen.findByTestId("suggestion-shape");
    expect(screen.queryByTestId("suggest-review-labeled")).toBeNull();
    expect(screen.getByTestId("suggest-status").textContent).toContain("Proposed shape");
  });

  it("loses its mark when the label it matched is deleted, and regains it on undo", async () => {
    await clicked();
    await userEvent.click(screen.getByTestId("object-menu-0"));
    await userEvent.click(await screen.findByTestId("object-delete-0"));
    await waitFor(() => expect(screen.getByTestId("object-count").textContent).toBe("0"));
    expect(screen.queryByTestId("suggest-review-labeled")).toBeNull();
    expect(screen.getByTestId("suggestion-shape")).toBeTruthy();
    await userEvent.click(screen.getByTestId("tool-undo"));
    await screen.findByTestId("suggest-review-labeled");
  });

  it("loses its mark with its preview when the class changes", async () => {
    await clicked();
    await userEvent.click(screen.getByTestId("class-row-sign-name"));
    expect(screen.queryByTestId("suggest-review-labeled")).toBeNull();
    expect(screen.queryByTestId("suggestion-shape")).toBeNull();
  });

  it("loses its mark when Detail changes the shape", async () => {
    const ring = Array.from({ length: 48 }, (_, at) => [160 + 90 * Math.cos((at / 24) * Math.PI), 160 + 90 * Math.sin((at / 24) * Math.PI)]);
    suggestion = matching({ type: "polygon", points: ring }, ring);
    await open();
    await userEvent.click(screen.getByTestId("class-row-lane-area-name"));
    await arm();
    clickCanvas();
    await screen.findByTestId("suggest-review-labeled");
    await press("[[");
    await waitFor(() => expect(screen.queryByTestId("suggest-review-labeled")).toBeNull());
    expect(asks()).toHaveLength(1);
  });

  it("takes the next answer's mark when a point is added", async () => {
    await clicked();
    suggestion = { ...matching(), regions: [{ geometry: { ...BOX, x: 200 }, contour: [], already_labeled: false }] };
    clickCanvasAt(210, 60);
    await waitFor(() => expect(asks()).toHaveLength(2));
    await waitFor(() => expect(screen.queryByTestId("suggest-review-labeled")).toBeNull());
    expect(screen.getByTestId("suggestion-shape")).toBeTruthy();
  });

  it("never takes the answer of a session put away before it, on another class", async () => {
    suggestion = matching();
    const first = held();
    await open();
    await arm();
    clickCanvas();
    await waitFor(() => expect(asks()).toHaveLength(1));
    await userEvent.click(screen.getByTestId("tool-suggest"));
    await userEvent.click(screen.getByTestId("class-row-sign-name"));
    const second = held();
    await arm();
    clickCanvas();
    await waitFor(() => expect(asks()).toHaveLength(2));
    first.release();
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(screen.queryByTestId("suggestion-shape")).toBeNull();
    second.release();
    await screen.findByTestId("suggestion-shape");
  });

  it("saves unsaved edits before asking", async () => {
    await unsavedEdit();
    clickCanvas();
    await waitFor(() => expect(asks()).toHaveLength(1));
    expect(sent.map((row) => row.method)).toEqual(["DELETE", "POST"]);
  });

  it("shows a refused save and asks nothing", async () => {
    deleting = () => Promise.resolve(json({ code: "STALE_WRITE", message: "refused" }, 409));
    await unsavedEdit();
    clickCanvas();
    await screen.findByTestId("suggest-refused");
    expect(asks()).toHaveLength(0);
  });

  it.each([
    ["Escape", 0],
    ["another click", 1],
  ])("sends only the live ask when %s comes while the save is out", async (way, left) => {
    let release = (): void => {};
    const out = new Promise<void>((resolve) => {
      release = resolve;
    });
    await unsavedEdit();
    deleting = async () => {
      await out;
      return new Response(null, { status: 204 });
    };
    clickCanvas();
    await waitFor(() => expect(sent).toHaveLength(1));
    if (way === "Escape") await press("{Escape}");
    else clickCanvasAt(120, 120);
    release();
    await new Promise((resolve) => setTimeout(resolve, 100));
    expect(asks()).toHaveLength(left);
    if (left === 1) expect(asks()[0]!["positive"]).toHaveLength(2);
  });
});

describe("a connection over HTTP, before its first send", () => {
  const REMOTE = { connection_type: "http", endpoint_url: "https://models.example.com/v1?key=abc", device: null, precision: null };
  const DETECTOR = "77777777-7777-4777-8777-777777777777";
  const OUTLINER = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";

  async function settle(): Promise<void> {
    await new Promise((resolve) => setTimeout(resolve, 30));
  }

  it("holds the click until a person agrees, sends it once, and does not ask on the next one", async () => {
    connections = [connectionRow("ready", REMOTE)];
    await open();
    await arm();
    await screen.findByTestId("suggest-idle");
    clickCanvas();
    const dialog = await screen.findByTestId("remote-consent");
    expect(dialog.textContent).toContain("local sam, at models.example.com");
    expect(dialog.textContent).not.toContain("abc");
    await settle();
    expect(sent).toHaveLength(0);

    await userEvent.click(screen.getByTestId("remote-consent-agree"));
    await waitFor(() => expect(asks()).toHaveLength(1));
    expect(asks()[0]).toMatchObject({ connection_id: CONNECTION, positive: [{ x: 100, y: 100 }] });
    await screen.findByTestId("suggestion-shape");
    clickCanvas(true);
    await waitFor(() => expect(asks()).toHaveLength(2));
    expect(screen.queryByTestId("remote-consent")).toBeNull();
  });

  it("sends nothing on Escape, keeps the tool armed with nothing pending, and asks again", async () => {
    connections = [connectionRow("ready", REMOTE)];
    await open();
    await arm();
    await screen.findByTestId("suggest-idle");
    clickCanvas();
    await screen.findByTestId("remote-consent");
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByTestId("remote-consent")).toBeNull());
    expect(screen.getByTestId("suggest-idle")).toBeTruthy();
    clickCanvas();
    await screen.findByTestId("remote-consent");
    await userEvent.click(screen.getByTestId("remote-consent-decline"));
    await settle();
    expect(screen.getByTestId("suggest-idle")).toBeTruthy();
    expect(sent).toHaveLength(0);
  });

  it("drops the held click when the class, the frame or the endpoint moves under the question", async () => {
    connections = [connectionRow("ready", REMOTE)];
    const queryClient = harnessQueryClient();
    await open(undefined, queryClient);
    await arm();
    await screen.findByTestId("suggest-idle");
    clickCanvas();
    await screen.findByTestId("remote-consent");
    fireEvent.click(screen.getByTestId("class-row-lane-area-name"));
    await waitFor(() => expect(screen.queryByTestId("remote-consent")).toBeNull());

    clickCanvas();
    await screen.findByTestId("remote-consent");
    connections = [connectionRow("ready", { ...REMOTE, endpoint_url: "https://elsewhere.example.org/" })];
    await queryClient.invalidateQueries({ queryKey: inferenceKeys.connections() });
    await waitFor(() => expect(screen.queryByTestId("remote-consent")).toBeNull());

    clickCanvas();
    expect((await screen.findByTestId("remote-consent")).textContent).toContain("elsewhere.example.org");
    fireEvent.keyDown(screen.getByTestId("annotator-root"), { key: "ArrowRight", code: "ArrowRight" });
    await waitFor(() => expect(screen.getByTestId("annotation-page").dataset["asset"]).toBe(ASSET_TWO));
    expect(screen.queryByTestId("remote-consent")).toBeNull();
    await settle();
    expect(asks()).toHaveLength(0);
  });

  it("asks before Detect all, for the detector", async () => {
    connections = [connectionRow("ready"), { ...aDetector(), ...REMOTE }];
    detection = { model_ref: "IDEA-Research/grounding-dino-tiny@main", phrase: "vehicle", candidates: [], already_labeled: [], limit: 100, discarded: { unmapped_label: 0, incompatible_geometry: 0, out_of_bounds: 0, below_minimum_confidence: 0, over_limit: 0 } };
    await open();
    await arm();
    await userEvent.click(await screen.findByTestId("suggest-detect"));
    expect((await screen.findByTestId("remote-consent")).textContent).toContain("grounding dino");
    await settle();
    expect(sent).toHaveLength(0);
    await userEvent.click(screen.getByTestId("remote-consent-agree"));
    await waitFor(() => expect(sent.map((row) => row.path)).toEqual(["/inference/detect"]));
  });

  it.each([
    ["detector", [DETECTOR]],
    ["outliner", [OUTLINER]],
    ["both", [DETECTOR, OUTLINER]],
  ])("asks before Detect and outline when the remote stage is %s", async (_name, remote) => {
    const over = (id: string) => (remote.includes(id) ? REMOTE : {});
    connections = [
      connectionRow("ready", { id: DETECTOR, name: "finder", model_id: "org/finder", capabilities: ["text_detect"], produces: ["bbox"], offers: [{ task: "detect", prompt: "text_detect", produces: ["bbox"], modality: "image" }], ...over(DETECTOR) }),
      connectionRow("ready", { id: OUTLINER, name: "outliner", model_id: "org/outliner", capabilities: ["box_suggest"], offers: [{ task: "segment", prompt: "box_suggest", produces: ["polygon"], modality: "image" }], ...over(OUTLINER) }),
    ];
    await open();
    await arm();
    await userEvent.click(screen.getByTestId("class-row-sign-name"));
    await userEvent.click(await screen.findByTestId("suggest-detect-outline"));
    await screen.findByTestId("remote-consent");
    for (const id of [DETECTOR, OUTLINER]) expect(screen.queryByTestId(`remote-consent-${id}`) !== null).toBe(remote.includes(id));
    await settle();
    expect(sent).toHaveLength(0);
    await userEvent.click(screen.getByTestId("remote-consent-agree"));
    await waitFor(() => expect(sent.map((row) => row.path)).toEqual([`/jobs/${JOB}/assets/${ASSET}/proposals`]));
  });
});

describe("Detect all, and accepting some of it", () => {
  const DETECTOR = "77777777-7777-4777-8777-777777777777";
  const DINO_REF = "IDEA-Research/grounding-dino-tiny@main";
  const BOXES = [0, 1, 2, 3, 4].map((at) => ({ type: "bbox", x: 20 + at * 120, y: 40, width: 80, height: 60 }));
  const SCORES = [0.91, 0.82, 0.73, 0.64, 0.55];

  function fiveDetected(): Record<string, unknown> {
    return {
      model_ref: DINO_REF,
      phrase: "vehicle",
      candidates: BOXES.map((geometry, at) => ({
        id: `c${at}`,
        label_class: "vehicle",
        label: "vehicle",
        geometry,
        confidence: SCORES[at],
      })),
      discarded: {
        unmapped_label: 0,
        incompatible_geometry: 0,
        out_of_bounds: 0,
        below_minimum_confidence: 0,
        over_limit: 0,
      },
      limit: 100,
      already_labeled: [],
    };
  }

  function detects(): readonly Record<string, unknown>[] {
    return sent
      .filter((row) => row.path === "/inference/detect")
      .map((row) => JSON.parse(row.body) as Record<string, unknown>);
  }

  /** Press on the middle of the candidate at that index. */
  function clickCandidate(at: number): void {
    const box = BOXES[at]!;
    clickCanvasAt(box.x + box.width / 2, box.y + box.height / 2);
  }

  async function detectFive(): Promise<void> {
    connections = [connectionRow("ready"), aDetector()];
    detection = fiveDetected();
    await open();
    await arm();
    await userEvent.click(await screen.findByTestId("suggest-detect"));
    await waitFor(() => expect(screen.getAllByTestId("suggestion-shape")).toHaveLength(5));
  }

  async function saved(): Promise<readonly Record<string, unknown>[]> {
    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("{Control>}s{/Control}");
    await waitFor(() => expect(sent.some((row) => row.path.endsWith("/annotations"))).toBe(true));
    const write = sent.find((row) => row.path.endsWith("/annotations"));
    return JSON.parse(write?.body ?? "[]") as readonly Record<string, unknown>[];
  }

  it("asks the detection connection for every instance of the held class, never the segmenter", async () => {
    await detectFive();
    expect(detects()).toEqual([
      {
        project_id: PROJECT,
        asset_id: ASSET,
        connection_id: DETECTOR,
        label_class: "vehicle",
        allowed_geometries: ["bbox"],
        minimum_confidence: 0.35,
      },
    ]);
    expect(asks()).toHaveLength(0);
    expect(screen.getByTestId("suggest-status").textContent).toBe("5 of 5 chosen");
    // A click on no candidate places no point and asks nothing.
    clickCanvasAt(300, 400);
    expect(asks()).toHaveLength(0);
    expect(detects()).toHaveLength(1);
    expect(screen.getByTestId("suggest-status").textContent).toBe("5 of 5 chosen");
    // Esc discards every candidate and writes nothing.
    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByTestId("suggestion-shape")).toBeNull();
    expect(screen.getByTestId("object-count").textContent).toBe("0");
  });

  it("never substitutes a remembered detector that is gone: Detect all waits for a pick", async () => {
    connections = [connectionRow("ready"), aDetector()];
    detection = fiveDetected();
    writePref(`suggest.detector.${PROJECT}`, "deadbeef-0000-4000-8000-000000000000");
    await open();
    await arm();

    const button = await screen.findByTestId("suggest-detect");
    expect(button.hasAttribute("disabled")).toBe(true);
    expect(screen.getByTestId("suggest-detect-reason").textContent).toContain("Choose a detector");
    await userEvent.click(button);
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(detects()).toHaveLength(0);

    await userEvent.click(screen.getByTestId("suggest-connection-select"));
    const dino = await screen.findByTestId("suggest-model-77777777-7777-4777-8777-777777777777");
    expect(dino.getAttribute("data-checked")).toBe("false");
    await userEvent.click(dino);
    await userEvent.click(screen.getByTestId("suggest-detect"));
    await waitFor(() => expect(detects()).toHaveLength(1));
  });

  it("asks the detector picked in the model list — one pick per ask — and remembers it per project", async () => {
    const OTHER_DETECTOR = "88888888-8888-4888-8888-888888888888";
    connections = [
      connectionRow("ready"),
      aDetector(),
      connectionRow("ready", {
        id: OTHER_DETECTOR,
        name: "dino base",
        model_id: "IDEA-Research/grounding-dino-base",
        capabilities: ["text_detect"],
      }),
    ];
    detection = fiveDetected();
    await open();
    await arm();

    await userEvent.click(await screen.findByTestId("suggest-connection-select"));
    await userEvent.click(await screen.findByTestId(`suggest-model-${OTHER_DETECTOR}`));
    await userEvent.click(screen.getByTestId("suggest-detect"));
    await waitFor(() => expect(detects()).toHaveLength(1));
    expect(detects()[0]?.["connection_id"]).toBe(OTHER_DETECTOR);
    expect(readPref(`suggest.detector.${PROJECT}`)).toBe(OTHER_DETECTOR);

    // The click's model is untouched by the detector's pick.
    await userEvent.keyboard("{Escape}");
    clickCanvas();
    await waitFor(() => expect(asks()).toHaveLength(1));
    expect(asks()[0]?.["connection_id"]).toBe(CONNECTION);
  });

  it("sweeps the whole frame while Detect all is out, and says so on the picture", async () => {
    connections = [connectionRow("ready"), aDetector()];
    detection = fiveDetected();
    const latch = held();
    detectHold = suggestHold;
    suggestHold = null;
    await open();
    await arm();
    await userEvent.click(await screen.findByTestId("suggest-detect"));

    const region = await screen.findByTestId("suggest-wait-region");
    expect(region.getAttribute("data-kind")).toBe("frame");
    expect(screen.getByTestId("suggest-wait-chip").textContent).toContain("Detecting every “vehicle”…");
    // The bar keeps one voice for it: a spinner, the detector's name, and the phrase for a screen reader.
    expect(screen.getByTestId("suggest-answering").textContent).toBe("grounding dino");

    latch.release();
    await waitFor(() => expect(screen.queryByTestId("suggest-wait")).toBeNull());
  });

  it("is not offered without a ready detection connection, and says why", async () => {
    await open();
    await arm();
    const button = (await screen.findByTestId("suggest-detect")) as HTMLButtonElement;
    await waitFor(() => expect(button.disabled).toBe(true));
    expect(screen.getByTestId("suggest-detect-reason").textContent).toContain("Detect all needs");
  });

  it("writes only the two of five chosen, each with its own score, as one undo step", async () => {
    await detectFive();
    for (const at of [1, 3, 4]) clickCandidate(at);
    expect(asks()).toHaveLength(0);
    expect(screen.getByTestId("suggest-accept").getAttribute("aria-label")).toBe("Accept 2 chosen");

    await userEvent.click(screen.getByTestId("suggest-accept"));
    expect(screen.getByTestId("object-count").textContent).toBe("2");
    expect(screen.queryByTestId("suggestion-shape")).toBeNull();

    await userEvent.click(screen.getByTestId("tool-undo"));
    expect(screen.getByTestId("object-count").textContent).toBe("0");
    expect(screen.getByTestId("tool-undo").getAttribute("aria-disabled")).toBe("true");
    await userEvent.click(screen.getByTestId("tool-redo"));
    expect(screen.getByTestId("object-count").textContent).toBe("2");

    const body = await saved();
    expect(body.map((one) => one["geometry"])).toEqual([BOXES[0], BOXES[2]]);
    expect(body.map((one) => one["confidence"])).toEqual([0.91, 0.73]);
    expect(body.every((one) => one["model_ref"] === DINO_REF && one["provenance"] === "model")).toBe(true);
    expect(body.every((one) => one["label_class"] === "vehicle")).toBe(true);
    expect(body.map((one) => one["suggested_by"])).toEqual([
      { connection_id: DETECTOR, prompt: "text_detect", task: null },
      { connection_id: DETECTOR, prompt: "text_detect", task: null },
    ]);
  });

  it("marks candidates already labeled, and leaves them out until one is chosen", async () => {
    connections = [connectionRow("ready"), aDetector()];
    detection = { ...fiveDetected(), already_labeled: ["c0", "c3"] };
    await open();
    await arm();
    await userEvent.click(await screen.findByTestId("suggest-detect"));
    await waitFor(() => expect(screen.getByTestId("suggest-status").textContent).toBe("3 of 5 chosen · 2 already labeled"));
    expect(screen.getByTestId("suggest-review-labeled").textContent).toBe("Already labeled");
    clickCandidate(3);
    await userEvent.click(screen.getByTestId("suggest-accept"));
    const body = await saved();
    expect(body.map((one) => one["geometry"])).toEqual([BOXES[1], BOXES[2], BOXES[3], BOXES[4]]);
  });

  it("draws a let-go candidate as excluded: dotted, hatched, and named so in its label", async () => {
    await detectFive();
    clickCandidate(1);
    const previews = screen.getAllByTestId("suggestion-preview");
    const kept = previews[0];
    const dropped = previews[1];
    const keptShape = kept?.querySelector("[data-testid='suggestion-shape']");
    const droppedShape = dropped?.querySelector("[data-testid='suggestion-shape']");
    expect(dropped?.getAttribute("data-chosen")).toBe("false");
    expect(droppedShape?.getAttribute("stroke-dasharray")).not.toBe(keptShape?.getAttribute("stroke-dasharray"));
    const hatch = dropped?.querySelector("[data-testid='suggestion-hatch']");
    expect(droppedShape?.getAttribute("fill")).toBe(`url(#${hatch?.id ?? "missing"})`);
    const tags = screen.getByTestId("tag-layer").querySelectorAll("[data-tag-kind='suggestion']");
    const tagOf = (index: number): Element | undefined =>
      [...tags].find((one) => one.getAttribute("data-tag-for") === `suggestion-${index}`);
    expect(tagOf(1)?.getAttribute("data-chosen")).toBe("false");
    expect(tagOf(1)?.textContent).toMatch(/left out$/);
    expect(tagOf(0)?.textContent).toContain("91");
    // No black anywhere on the drawing: the hatch is white and the class colour.
    for (const stripe of hatch?.querySelectorAll("rect") ?? []) expect(stripe.getAttribute("fill")).not.toBe("#000000");
  });

  it("writes nothing and stays on the frame when ↵ lands with none chosen", async () => {
    await detectFive();
    const frame = screen.getByTestId("asset-identity").textContent;
    for (const at of [0, 1, 2, 3, 4]) clickCandidate(at);
    expect(screen.getByTestId("suggest-accept").getAttribute("aria-disabled")).toBe("true");

    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("{Enter}");
    expect(screen.getByTestId("object-count").textContent).toBe("0");

    // Taking one back and saving goes through the same save queue a frame advance
    // would have joined, so the write landing here proves no advance was queued.
    clickCandidate(2);
    await userEvent.keyboard("{Enter}");
    const body = await saved();
    expect(body.map((one) => one["geometry"])).toEqual([BOXES[2]]);
    expect(body[0]?.["asset_id"]).toBe(ASSET);
    expect(screen.getByTestId("asset-identity").textContent).toBe(frame);
  });

  it("writes nothing and stays on the frame when ↵ lands while the detection is out", async () => {
    connections = [connectionRow("ready"), aDetector()];
    detection = fiveDetected();
    const latch = held();
    detectHold = suggestHold;
    suggestHold = null;
    await open();
    await arm();
    const frame = screen.getByTestId("asset-identity").textContent;
    await userEvent.click(await screen.findByTestId("suggest-detect"));
    await waitFor(() => expect(detects()).toHaveLength(1));

    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("{Enter}");
    latch.release();

    // The answer landing on this frame is the proof: a frame advance would have
    // cleared the session before it arrived.
    await waitFor(() => expect(screen.getAllByTestId("suggestion-shape")).toHaveLength(5));
    expect(screen.getByTestId("asset-identity").textContent).toBe(frame);
    expect(screen.getByTestId("object-count").textContent).toBe("0");
  });

  it("drops a detection answer that lands after the class moved, and writes nothing", async () => {
    connections = [connectionRow("ready"), aDetector()];
    detection = fiveDetected();
    const latch = held();
    detectHold = suggestHold;
    suggestHold = null;
    await open();
    await arm();
    await userEvent.click(await screen.findByTestId("suggest-detect"));
    await waitFor(() => expect(detects()).toHaveLength(1));

    await userEvent.click(screen.getByTestId("class-row-sign-name"));
    latch.release();
    await waitFor(() => expect(screen.getByTestId("suggest-idle")).toBeTruthy());
    expect(screen.queryByTestId("suggestion-shape")).toBeNull();
    expect(screen.getByTestId("object-count").textContent).toBe("0");
  });

  it("after an empty detection, detects again at the lower confidence chosen, and remembers it", async () => {
    connections = [connectionRow("ready"), aDetector()];
    detection = { ...fiveDetected(), candidates: [] };
    await open();
    await arm();
    await userEvent.click(await screen.findByTestId("suggest-detect"));
    await screen.findByTestId("suggest-none");

    await userEvent.click(screen.getByTestId("suggest-floor"));
    await userEvent.click(await screen.findByTestId("suggest-floor-0.20"));
    expect(screen.getByTestId("suggest-floor").textContent).toContain("0.20");
    await userEvent.click(screen.getByTestId("suggest-detect"));
    await waitFor(() => expect(detects().map((body) => body["minimum_confidence"])).toEqual([0.35, 0.2]));
    expect(readPref(`suggest.floor.${PROJECT}`)).toBe("0.2");
  });

  it("detects at the confidence this project last used", async () => {
    writePref(`suggest.floor.${PROJECT}`, "0.25");
    await detectFive();
    expect(detects().map((body) => body["minimum_confidence"])).toEqual([0.25]);
  });

  it("after an empty detection, offers Detect all again and takes a click as a point", async () => {
    connections = [connectionRow("ready"), aDetector()];
    detection = { ...fiveDetected(), candidates: [] };
    await open();
    await arm();
    await userEvent.click(await screen.findByTestId("suggest-detect"));
    await screen.findByTestId("suggest-none");
    expect(screen.getByTestId("suggest-detect")).toBeTruthy();

    clickCanvas();
    await waitFor(() => expect(asks()).toHaveLength(1));
  });

  it("offers nothing to detect or write on a read-only frame", async () => {
    annotatable = false;
    connections = [connectionRow("ready"), aDetector()];
    detection = fiveDetected();
    await open();
    expect(screen.queryByTestId("tool-suggest")).toBeNull();
    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("s");
    expect(screen.queryByTestId("suggest-bar")).toBeNull();
    expect(screen.queryByTestId("suggest-detect")).toBeNull();
    expect(detects()).toHaveLength(0);
    expect(sent.some((row) => row.path.endsWith("/annotations"))).toBe(false);
  });

  it("drops a detection that answers after the frame changed, and writes nothing", async () => {
    connections = [connectionRow("ready"), aDetector()];
    detection = fiveDetected();
    const latch = held();
    detectHold = suggestHold;
    suggestHold = null;
    await open();
    await arm();
    await userEvent.click(await screen.findByTestId("suggest-detect"));
    await waitFor(() => expect(detects()).toHaveLength(1));

    await userEvent.click(screen.getByTestId("next-asset"));
    await waitFor(() => expect(screen.getByTestId("annotation-page").dataset["asset"]).toBe(ASSET_TWO));
    latch.release();
    await new Promise((resolve) => setTimeout(resolve, 50));

    expect(screen.queryByTestId("suggest-bar")).toBeNull();
    expect(screen.queryByTestId("suggestion-shape")).toBeNull();
    expect(screen.getByTestId("object-count").textContent).toBe("0");
    expect(detects()).toHaveLength(1);
    expect(sent.some((row) => row.path.endsWith("/annotations"))).toBe(false);
  });

  it("drops the candidates when the frame changes, and writes nothing", async () => {
    await detectFive();
    await userEvent.click(screen.getByTestId("next-asset"));
    await waitFor(() => expect(screen.queryByTestId("suggest-bar")).toBeNull());
    expect(screen.queryByTestId("suggestion-shape")).toBeNull();
    expect(sent.some((row) => row.path.endsWith("/annotations"))).toBe(false);
  });
});

describe("the save state (#1063)", () => {
  it("claims All saved only after a save on this visit", async () => {
    await open();
    // Always mounted, so the header does not shift when the first word arrives —
    // but with nothing to say it is idle and hidden from assistive tech, so no
    // word in it is a claim anyone is told.
    const pill = screen.getByTestId("save-state");
    expect(pill.getAttribute("data-state")).toBe("idle");
    expect(pill.getAttribute("aria-hidden")).toBe("true");

    await arm();
    clickCanvas();
    await screen.findByTestId("suggestion-shape");
    await userEvent.click(screen.getByTestId("suggest-accept"));
    expect(screen.getByTestId("save-state").textContent).toBe("Edited");

    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("{Control>}s{/Control}");
    await waitFor(() => expect(screen.getByTestId("save-state").textContent).toBe("All saved"));
    expect(screen.getByTestId("save-state").getAttribute("data-state")).toBe("saved");
  });
});

describe("when there is nothing to suggest through (D6)", () => {
  it("says nothing is configured, and renders no control without a destination", async () => {
    connections = [];
    await open();
    expect(screen.getByTestId("object-count").textContent).toBe("0");
    expect(screen.getByTestId("tool-undo")).not.toBeNull();
    expect(screen.getByTestId("tool-suggest").getAttribute("aria-disabled")).toBeNull();
    await arm();

    await screen.findByTestId("suggest-no-connections");
    expect(screen.queryByTestId("suggest-configure")).toBeNull();
    clickCanvas();
    expect(asks()).toHaveLength(0);
  });

  it("offers the way out when the host wires one", async () => {
    connections = [];
    const onConfigureInference = vi.fn();
    await open(onConfigureInference);
    await arm();

    await userEvent.click(await screen.findByTestId("suggest-configure"));
    expect(onConfigureInference).toHaveBeenCalledTimes(1);
  });

  it("sends no click through a model whose point offer draws a shape the class cannot hold", async () => {
    connections = [
      connectionRow("ready", {
        capabilities: ["text_detect", "point_suggest"],
        produces: ["bbox", "mask"],
        offers: [
          { task: "detect", prompt: "text_detect", produces: ["bbox"], modality: "image" },
          { task: "segment", prompt: "point_suggest", produces: ["mask"], modality: "image" },
        ],
      }),
    ];
    await open();
    await arm();
    await screen.findByTestId("suggest-not-capable");
  });

  it("says why it cannot run over a workspace whose model answers words, and sends no request", async () => {
    connections = [aDetector()];
    await open();
    await arm();
    await screen.findByTestId("suggest-not-capable");
    clickCanvas();

    expect(asks()).toHaveLength(0);
  });

  it("says the weights are missing before it says the model is the wrong kind", async () => {
    // An undownloaded connection has no capability *yet* — nothing has read its
    // config. Ranking capability first would tell somebody their SAM connection
    // answers the wrong question when the truth is that it has not arrived.
    connections = [connectionRow("not_set_up")];
    await open();
    await arm();
    await screen.findByTestId("suggest-not-ready");
    expect(screen.queryByTestId("suggest-not-capable")).toBeNull();
  });

  it("suggests through the capable connection when a workspace holds both kinds", async () => {
    connections = [aDetector(), connectionRow("ready")];
    await open();
    await arm();
    clickCanvas();

    await waitFor(() => expect(asks()).toHaveLength(1));
    expect(asks()[0]?.["connection_id"]).toBe(CONNECTION);
  });

  it("remembers, per project, which of several models a click goes through", async () => {
    // Seeded before the page mounts, which is the claim: the choice survives
    // leaving the editor and coming back, because it is read at mount rather
    // than held in the session.
    connections = [connectionRow("ready"), theOtherSam()];
    writePref(`suggest.connection.${PROJECT}`, OTHER_CONNECTION);
    await open();
    await arm();
    clickCanvas();

    await waitFor(() => expect(asks()).toHaveLength(1));
    expect(asks()[0]?.["connection_id"]).toBe(OTHER_CONNECTION);
  });

  it("does not carry one project's choice into another", async () => {
    // The key names the project, so a workspace whose two projects want
    // different models does not have them fighting over one setting.
    connections = [connectionRow("ready"), theOtherSam()];
    writePref("suggest.connection.99999999-9999-4999-8999-999999999999", OTHER_CONNECTION);
    await open();
    await arm();
    clickCanvas();

    await waitFor(() => expect(asks()).toHaveLength(1));
    expect(asks()[0]?.["connection_id"]).toBe(CONNECTION);
  });

  it("restores a usable remembered model only on an explicit re-arm after navigation", async () => {
    connections = [connectionRow("ready"), theOtherSam()];
    await open();
    await arm();
    await userEvent.click(await screen.findByTestId("suggest-connection-select"));
    await userEvent.click(await screen.findByTestId(`suggest-model-${OTHER_CONNECTION}`));
    expect(readPref(`suggest.connection.${PROJECT}`)).toBe(OTHER_CONNECTION);

    await userEvent.click(screen.getByTestId("next-asset"));
    await waitFor(() => expect(screen.getByTestId("annotation-page").dataset["asset"]).toBe(ASSET_TWO));
    expect(screen.queryByTestId("suggest-bar")).toBeNull();
    await arm();
    expect(screen.getByTestId("suggest-connection-select").textContent).toContain("the big one");
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(asks()).toHaveLength(0);

    clickCanvas();
    await waitFor(() => expect(asks()).toHaveLength(1));
    expect(asks()[0]?.["connection_id"]).toBe(OTHER_CONNECTION);
    expect(asks()[0]?.["asset_id"]).toBe(ASSET_TWO);
  });

  it("asks for an explicit pick, and sends nothing, when the remembered model is no longer usable", async () => {
    connections = [connectionRow("ready"), theOtherSam()];
    writePref(`suggest.connection.${PROJECT}`, "deadbeef-0000-4000-8000-000000000000");
    await open();
    await arm();

    await screen.findByTestId("suggest-pick-model");
    expect(screen.getByTestId("suggest-connection-select").getAttribute("aria-label")).toBe("Model: none chosen");
    clickCanvas();
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(asks()).toHaveLength(0);

    await userEvent.click(screen.getByTestId("suggest-connection-select"));
    await userEvent.click(await screen.findByTestId(`suggest-model-${CONNECTION}`));
    expect(readPref(`suggest.connection.${PROJECT}`)).toBe(CONNECTION);
    expect(screen.queryByTestId("suggest-pick-model")).toBeNull();
    clickCanvas();
    await waitFor(() => expect(asks()).toHaveLength(1));
    expect(asks()[0]?.["connection_id"]).toBe(CONNECTION);
  });

  it("asks for a pick when the remembered model is not downloaded any more, even with one candidate", async () => {
    connections = [connectionRow("ready"), { ...theOtherSam(), setup_state: "not_set_up" }];
    writePref(`suggest.connection.${PROJECT}`, OTHER_CONNECTION);
    await open();
    await arm();

    await screen.findByTestId("suggest-pick-model");
    clickCanvas();
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(asks()).toHaveLength(0);
  });

});

describe("a refusal", () => {
  it("renders the server's own words, which carry the install command", async () => {
    suggestRefusal = {
      status: 500,
      code: "LOCAL_INFERENCE_UNAVAILABLE",
      message:
        "running a model locally needs the 'local-inference' extra, and 'torch' is not " +
        'installed here. Install it with: pip install "visionset[local-inference]"',
    };
    await open();
    await arm();
    clickCanvas();

    await screen.findByTestId("suggest-refused");
    // Behind the bar's ⓘ, verbatim — and the button's description, so it is
    // reachable without opening anything.
    expect(screen.getByTestId("suggest-tip").textContent).toContain("visionset[local-inference]");
    // No 500 page, no toast, no raw code — the editor stays where it is and the
    // work on it is untouched (principle 10).
    expect(screen.getByTestId("annotation-page")).toBeTruthy();
    expect(screen.getByTestId("object-count").textContent).toBe("0");
  });

  it("can be retried, and the failed attempt wrote nothing", async () => {
    suggestRefusal = { status: 502, code: "INFERENCE_ENDPOINT_UNAVAILABLE", message: "down" };
    await open();
    await arm();
    clickCanvas();
    await screen.findByTestId("suggest-refused");

    suggestRefusal = null;
    clickCanvas();

    await screen.findByTestId("suggest-shown");
    expect(asks()).toHaveLength(2);
    expect(screen.getByTestId("object-count").textContent).toBe("0");
    expect(sent.some((row) => row.path.endsWith("/annotations"))).toBe(false);
  });
});

describe("Detect and outline", () => {
  const DETECTOR = "77777777-7777-4777-8777-777777777777";
  const OUTLINER = "99999999-9999-4999-8999-999999999999";
  const IDS = ["a0000000-0000-4000-8000-000000000001", "a0000000-0000-4000-8000-000000000002", "a0000000-0000-4000-8000-000000000003"];

  function detector(): Record<string, unknown> {
    return { ...aDetector(), ...withOffers({ capabilities: ["text_detect"], produces: ["bbox"] }) };
  }

  const STAGES = [
    {
      connection_id: DETECTOR,
      component: {
        role: "detector",
        model_id: "IDEA-Research/grounding-dino-tiny",
        model_revision: "main",
        task: "detect",
        prompt: "text_detect",
        runtime: "grounding-dino",
        parameters: { minimum_confidence: 0.3 },
      },
    },
    {
      connection_id: OUTLINER,
      component: {
        role: "segmenter",
        model_id: "facebook/sam2.1-hiera-large",
        model_revision: "main",
        task: "segment",
        prompt: "box_suggest",
        runtime: "sam",
        parameters: { minimum_confidence: 0 },
      },
    },
  ];

  function outliner(overrides: Record<string, unknown> = {}): Record<string, unknown> {
    return connectionRow("ready", {
      id: OUTLINER,
      name: "sam 2.1",
      model_id: "facebook/sam2.1-hiera-large",
      capabilities: ["box_suggest"],
      produces: ["polygon"],
      offers: undefined,
      ...overrides,
    });
  }

  function proposalSet(count = 3): Record<string, unknown> {
    return {
      origin: {
        job_id: JOB,
        asset_id: ASSET,
        connection_id: OUTLINER,
        content_hash: "abcdef0".padEnd(64, "0"),
        model_id: "facebook/sam2.1-hiera-large",
        model_ref: "facebook/sam2.1-hiera-large@main",
        model_revision: "main",
        prompt: "box_suggest",
        runtime: "sam",
        schema_version: 1,
        task: "segment",
        components: STAGES,
      },
      plan: {
        asked_classes: ["sign"],
        schema_pinned: true,
        class_geometries: [{ name: "sign", geometries: ["polygon"] }],
        excluded_classes: [],
        produces: ["polygon"],
        prompt: "text_detect",
        schema_version: 1,
        tasks: ["segment"],
      },
      proposals: IDS.slice(0, count).map((id, at) => ({
        id,
        task: "segment",
        label_class: "sign",
        label: "sign",
        geometry: {
          type: "polygon",
          points: [
            [20 + at * 120, 40],
            [100 + at * 120, 40],
            [100 + at * 120, 100],
          ],
        },
        confidence: 0.9 - at * 0.1,
        mask_confidence: 0.95 - at * 0.1,
      })),
      instances_unsegmented: 0,
      already_labeled: [],
      regions_already_tagged: 0,
      regions_discarded: 0,
      regions_out_of_bounds: 0,
    };
  }

  function proposed(): readonly Record<string, unknown>[] {
    return sent
      .filter((row) => row.path === `/jobs/${JOB}/assets/${ASSET}/proposals`)
      .map((row) => JSON.parse(row.body) as Record<string, unknown>);
  }

  function accepted(): readonly Record<string, unknown>[] {
    return sent
      .filter((row) => row.path === `/jobs/${JOB}/assets/${ASSET}/proposals/accept`)
      .map((row) => JSON.parse(row.body) as Record<string, unknown>);
  }

  async function outline(labeled: readonly string[] = []): Promise<void> {
    connections = [connectionRow("ready"), detector(), outliner()];
    proposals = { ...proposalSet(), already_labeled: labeled };
    await open();
    await arm();
    await userEvent.click(screen.getByTestId("class-row-sign-name"));
    await userEvent.click(await screen.findByTestId("suggest-detect-outline"));
    await waitFor(() => expect(screen.getAllByTestId("suggestion-shape")).toHaveLength(3));
  }

  it("is not offered without an outline model, and Detect all stays as it was", async () => {
    connections = [connectionRow("ready"), detector()];
    await open();
    await arm();
    await userEvent.click(screen.getByTestId("class-row-sign-name"));
    expect(screen.queryByTestId("suggest-detect-outline")).toBeNull();
    expect(screen.getByTestId("suggest-detect")).toBeTruthy();
  });

  it("is not offered for a class that holds no polygon", async () => {
    connections = [connectionRow("ready"), detector(), outliner()];
    await open();
    await arm();
    expect(screen.getByTestId("suggest-detect")).toBeTruthy();
    expect(screen.queryByTestId("suggest-detect-outline")).toBeNull();
  });

  it("asks the proposals route with both stages and writes nothing", async () => {
    await outline();
    expect(proposed()).toEqual([
      {
        connection_id: DETECTOR,
        segmenter_connection_id: OUTLINER,
        classes: ["sign"],
        class_geometries: { sign: ["polygon"] },
        minimum_confidence: 0.35,
      },
    ]);
    expect(sent.filter((row) => row.path === "/inference/detect")).toHaveLength(0);
    expect(accepted()).toHaveLength(0);
    expect(screen.getByTestId("suggest-status").textContent).toBe("3 of 3 chosen");
    expect(screen.getByTestId("object-count").textContent).toBe("0");
    await userEvent.click(screen.getByTestId("suggest-chosen"));
    expect((await screen.findByTestId("suggest-chosen-0")).textContent).toBe("sign 1 · 90% · outline 95%");
    expect(screen.getByTestId("suggest-chosen-2").textContent).toBe("sign 3 · 70% · outline 75%");
  });

  it("accepts on Enter after the class was picked in the panel with the mouse", async () => {
    await outline();
    await userEvent.keyboard("{Enter}");
    await waitFor(() => expect(accepted()).toHaveLength(1));
    await waitFor(() => expect(screen.getByTestId("object-count").textContent).toBe("3"));
  });

  it("accepts the chosen proposals through the accept route, as one undo step, and stores nothing twice", async () => {
    await outline();
    await userEvent.click(screen.getByTestId("suggest-chosen"));
    await userEvent.click(await screen.findByTestId("suggest-chosen-1"));
    await userEvent.keyboard("{Escape}");

    await userEvent.click(screen.getByTestId("suggest-accept"));
    await waitFor(() => expect(screen.getByTestId("object-count").textContent).toBe("2"));

    const [body] = accepted();
    const set = proposalSet();
    expect(body?.["intent"]).toBe("reviewed");
    expect(body?.["origin"]).toEqual(set["origin"]);
    const sentProposals = body?.["proposals"] as Record<string, unknown>[];
    expect(sentProposals.map((one) => one["id"])).toEqual([IDS[0], IDS[2]]);
    expect(sentProposals[0]).toMatchObject({ confidence: 0.9, mask_confidence: 0.95, label_class: "sign" });

    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("{Control>}s{/Control}");
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(sent.filter((row) => row.path.endsWith("/annotations") && row.method === "POST")).toHaveLength(0);

    await userEvent.click(screen.getByTestId("tool-undo"));
    expect(screen.getByTestId("object-count").textContent).toBe("0");
    expect(screen.getByTestId("tool-undo").getAttribute("aria-disabled")).toBe("true");
  });

  const acceptedIds = (): unknown[] =>
    (accepted()[0]?.["proposals"] as Record<string, unknown>[]).map((one) => one["id"]);

  it("marks outlines already labeled and leaves them out of the default acceptance", async () => {
    await outline([IDS[0]!, IDS[2]!]);
    expect(screen.getByTestId("suggest-status").textContent).toBe("1 of 3 chosen · 2 already labeled");
    expect(screen.getAllByTestId("suggestion-preview").map((one) => one.getAttribute("data-chosen"))).toEqual(["false", "true", "false"]);
    await userEvent.click(screen.getByTestId("suggest-chosen"));
    await screen.findByTestId("suggest-chosen-0");
    expect([0, 1, 2].map((at) => screen.getByTestId(`suggest-chosen-${at}`).textContent.includes("Already labeled"))).toEqual([true, false, true]);
    await userEvent.keyboard("{Escape}");

    await userEvent.click(screen.getByTestId("suggest-accept"));
    await waitFor(() => expect(accepted()).toHaveLength(1));
    expect(acceptedIds()).toEqual([IDS[1]]);
  });

  it("with every outline already labeled, says why nothing is accepted and still sends one chosen by hand", async () => {
    await outline(IDS);
    expect(screen.getByTestId("suggest-status").textContent).toContain("Already labeled · choose one to add it anyway");
    const accept = screen.getByTestId("suggest-accept");
    expect(accept.getAttribute("aria-disabled")).toBe("true");
    expect(accept.getAttribute("aria-label")).toContain("Every proposal shown matches a label already on this frame");
    await userEvent.click(accept);
    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("{Enter}");
    expect(accepted()).toHaveLength(0);

    await userEvent.click(screen.getByTestId("suggest-chosen"));
    await userEvent.click(await screen.findByTestId("suggest-chosen-1"));
    await userEvent.keyboard("{Escape}");
    await userEvent.click(screen.getByTestId("suggest-accept"));
    await waitFor(() => expect(accepted()).toHaveLength(1));
    expect(acceptedIds()).toEqual([IDS[1]]);
  });

  /** Leaves an edit no save has stored, an accepted outline undone, and asks again. */
  async function askWithUnsavedEdit(): Promise<void> {
    await outline();
    await userEvent.click(screen.getByTestId("suggest-accept"));
    await waitFor(() => expect(screen.getByTestId("object-count").textContent).toBe("3"));
    await userEvent.click(screen.getByTestId("tool-undo"));
    await waitFor(() => expect(screen.getByTestId("object-count").textContent).toBe("0"));
    sent.length = 0;
    await userEvent.click(await screen.findByTestId("suggest-detect-outline"));
  }

  it("saves local edits before asking", async () => {
    await askWithUnsavedEdit();
    await waitFor(() => expect(proposed()).toHaveLength(1));
    expect(sent.map((row) => row.method)).toEqual(["DELETE", "POST"]);
  });

  it("shows a refused save and does not ask the model", async () => {
    deleting = () => Promise.resolve(json({ code: "STALE_WRITE", message: "refused" }, 409));
    await askWithUnsavedEdit();
    await screen.findByTestId("suggest-refused");
    expect(proposed()).toHaveLength(0);
  });

  it.each(["Escape", "next-asset"])("asks nothing when %s comes while the save is out", async (way) => {
    let release = (): void => {};
    const out = new Promise<void>((resolve) => {
      release = resolve;
    });
    deleting = async () => {
      await out;
      return new Response(null, { status: 204 });
    };
    await askWithUnsavedEdit();
    await waitFor(() => expect(sent).toHaveLength(1));
    stored = [];
    if (way === "Escape") {
      screen.getByTestId("annotator-root").focus();
      await userEvent.keyboard("{Escape}");
    } else {
      await userEvent.click(screen.getByTestId("next-asset"));
    }
    release();
    await new Promise((resolve) => setTimeout(resolve, 50));
    if (way === "next-asset") await waitFor(() => expect(screen.getByTestId("asset-position").textContent).toContain("2 of 2"));
    expect(proposed()).toHaveLength(0);
  });

  it("re-creates an undone acceptance with both stages claimed, so its record keeps the pipeline", async () => {
    await outline();
    await userEvent.click(screen.getByTestId("suggest-accept"));
    await waitFor(() => expect(screen.getByTestId("object-count").textContent).toBe("3"));
    const writes = (): typeof sent => sent.filter((row) => row.path.endsWith("/annotations"));
    async function save(): Promise<void> {
      screen.getByTestId("annotator-root").focus();
      await userEvent.keyboard("{Control>}s{/Control}");
    }

    await save();
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(writes()).toHaveLength(0);

    await userEvent.click(screen.getByTestId("tool-undo"));
    await save();
    await waitFor(() => expect(writes().map((row) => row.method)).toEqual(["DELETE"]));

    await userEvent.click(screen.getByTestId("tool-redo"));
    expect(screen.getByTestId("object-count").textContent).toBe("3");
    await save();
    await waitFor(() => expect(writes().map((row) => row.method)).toEqual(["DELETE", "POST"]));
    const created = JSON.parse(writes()[1]!.body) as Record<string, unknown>[];
    expect(created.map((one) => one["suggested_by"])).toEqual(
      Array.from({ length: 3 }, () => ({
        connection_id: OUTLINER,
        prompt: "box_suggest",
        task: "segment",
        components: STAGES,
      })),
    );
  });

  it("says so when nothing was found, and writes nothing", async () => {
    connections = [connectionRow("ready"), detector(), outliner()];
    proposals = { ...proposalSet(), proposals: [] };
    await open();
    await arm();
    await userEvent.click(screen.getByTestId("class-row-sign-name"));
    await userEvent.click(await screen.findByTestId("suggest-detect-outline"));
    await screen.findByTestId("suggest-none");
    expect(accepted()).toHaveLength(0);
    expect(screen.getByTestId("suggest-detect-outline")).toBeTruthy();
  });

  it("renders a stale acceptance as a refusal, leaves the frame as it was, and offers to detect again", async () => {
    await outline();
    acceptRefusal = { status: 409, code: "PROPOSAL_STALE" };
    await userEvent.click(screen.getByTestId("suggest-accept"));
    await screen.findByTestId("suggest-refused");
    expect(screen.getByTestId("object-count").textContent).toBe("0");
    expect(screen.getByTestId("suggest-detect-outline")).toBeTruthy();
  });

  it("writes nothing when the ask is cancelled before it answers", async () => {
    connections = [connectionRow("ready"), detector(), outliner()];
    proposals = proposalSet();
    const latch = held();
    await open();
    await arm();
    await userEvent.click(screen.getByTestId("class-row-sign-name"));
    await userEvent.click(await screen.findByTestId("suggest-detect-outline"));
    await waitFor(() => expect(proposed()).toHaveLength(1));
    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("{Escape}");
    latch.release();
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(screen.queryByTestId("suggestion-shape")).toBeNull();
    expect(accepted()).toHaveLength(0);
    expect(screen.getByTestId("object-count").textContent).toBe("0");
  });

  it("never substitutes a remembered outliner that is gone: Detect and outline waits for a pick", async () => {
    connections = [connectionRow("ready"), detector(), outliner()];
    proposals = proposalSet();
    writePref(`suggest.outliner.${PROJECT}`, "deadbeef-0000-4000-8000-000000000000");
    await open();
    await arm();
    await userEvent.click(screen.getByTestId("class-row-sign-name"));

    const run = await screen.findByTestId("suggest-detect-outline");
    expect(run.hasAttribute("disabled")).toBe(true);
    await userEvent.click(run);
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(proposed()).toHaveLength(0);

    const select = screen.getByTestId("suggest-outliner");
    expect(select.textContent).toContain("Choose");
    await userEvent.click(select);
    await userEvent.click(await screen.findByTestId(`suggest-outliner-${OUTLINER}`));
    await userEvent.click(screen.getByTestId("suggest-detect-outline"));
    await waitFor(() => expect(proposed()).toHaveLength(1));
    expect(proposed()[0]?.["segmenter_connection_id"]).toBe(OUTLINER);
  });

  it("asks the outline model picked on the bar", async () => {
    const OTHER = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";
    connections = [connectionRow("ready"), detector(), outliner(), outliner({ id: OTHER, name: "sam 2.1 base" })];
    proposals = proposalSet();
    await open();
    await arm();
    await userEvent.click(screen.getByTestId("class-row-sign-name"));
    await userEvent.click(await screen.findByTestId("suggest-outliner"));
    await userEvent.click(await screen.findByTestId(`suggest-outliner-${OTHER}`));
    await userEvent.click(screen.getByTestId("suggest-detect-outline"));
    await waitFor(() => expect(proposed()).toHaveLength(1));
    expect(proposed()[0]?.["segmenter_connection_id"]).toBe(OTHER);
    expect(readPref(`suggest.outliner.${PROJECT}`)).toBe(OTHER);
  });
});

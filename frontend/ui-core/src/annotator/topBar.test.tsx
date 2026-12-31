/**
 * The editor's chrome: the header's progress and save state, the panel's
 * stepper, the context bar's far end (Confirm labels, Review job, undo and
 * redo), the job's review where the review moves and Finish job live, and
 * principle 10's save-first guard.
 *
 * Driven through `AnnotationPage` rather than through the parts, because every
 * claim here is about how the parts are wired: which control the wire's
 * declarations put where, whether activating a class moves the tool, and
 * whether leaving the editor saves first. A test of `ClassField` alone could not
 * see any of them.
 *
 * The wire is stubbed with a route table rather than mocked at the hook, so what
 * is asserted is the request that actually leaves — the standing rule since the
 * capabilities contract landed, and the reason a hand-mirrored gate cannot hide
 * in a green suite.
 */

import { act, cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useImperativeHandle, useRef, type JSX, type ReactNode, type RefObject } from "react";

import { SCAN_KEY_BINDINGS } from "@visionset/annotator";
import type { PointCloudView } from "@visionset/annotator/react";
import { AnnotationPage } from "./AnnotationPage";
import { TooltipProvider } from "@robomous/ui-core";
import { TONE_BORDER, TONE_FILL } from "../screens/batchState";
import { renderWithData } from "../testing/dataHarness";
import { keyboardFocus } from "../testing/keyboardFocus";
import { deleteRow, openRowMenu } from "../testing/rowMenu";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { assetActions, batchActions, jobActions } from "../testing/wire.fixtures.js";
// jsdom has no WebGL2, so the scan view is a stand-in carrying the same
// `data-scan-view` host and focusable canvas; the page and the stage's key
// handling are real (as in `scanFocus.test.tsx`).
vi.mock("@visionset/annotator/react", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@visionset/annotator/react")>();
  return {
    ...actual,
    PointCloudCanvas: function StandIn(props: { pinned?: boolean; viewRef?: RefObject<PointCloudView | null> }): JSX.Element {
      const canvas = useRef<HTMLCanvasElement>(null);
      useImperativeHandle(props.viewRef, () => ({ focus: () => canvas.current?.focus(), setCamera: () => {}, camera: () => null, zoomBy: () => {} }), []);
      return (
        <div data-scan-view={props.pinned === true ? "top-down" : "perspective"}>
          <canvas ref={canvas} tabIndex={0} data-testid={props.pinned === true ? "top-gl" : "perspective-gl"} />
        </div>
      );
    },
  };
});

const PROJECT = "11111111-1111-4111-8111-111111111111";
const BATCH = "22222222-2222-4222-8222-222222222222";
const JOB = "33333333-3333-4333-8333-333333333333";
const ASSET = "44444444-4444-4444-8444-444444444444";

const SCHEMA = {
  project_id: PROJECT,
  version: 1,
  description: null,
  created_at: null,
  provenance: "curated",
  classes: [
    { name: "vehicle", geometries: ["bbox"], color: "#3355ff", attributes: [] },
    { name: "lane-area", geometries: ["polygon"], color: null, attributes: [] },
  ],
};

type Progress =
  | "unannotated"
  | "pre_labeled"
  | "annotated"
  | "skipped"
  | "review_pending"
  | "accepted";

const sent: { method: string; path: string; body: string }[] = [];
let progress: Progress = "unannotated";
/** Each frame's own progress, by position; a position not named here is `progress`. */
let progressByIndex: Progress[] = [];
/** The version the project's active schema is at; the batch is pinned to 1. */
let activeSchemaVersion = 1;
/** Whether every frame in the job is settled — what gates the job's `complete`. */
let jobSettled = false;
let jobCompleted = false;
/**
 * How many frames the job carries.
 *
 * One by default, which is also the last frame — so a module that never touches
 * this is testing the end of a job. The bar's right zone is occupied differently
 * there, which is why several tests below set it to two and stay on the first.
 */
let assetCount = 1;

/**
 * What `/jobs/{id}/progress` answers — the counts the Finish-job tooltip reads
 * Null keeps the route unanswered, which is what the page treats as "no counts
 * yet".
 */
let jobCounts: {
  unannotated: number;
  pre_labeled: number;
  annotated: number;
  skipped: number;
  review_pending: number;
  accepted: number;
  total: number;
} | null = null;

/** Whether the frames arrive carrying a box — what `drawn > 0` reads. */
let annotated = false;
/** Whether that box came from a model rather than a person. */
let modelBox = false;

/**
 * Whether the batch has closed — the dimension that withholds every move on
 * every frame at once, which is what the frame verbs' own lifetime keys on.
 */
let closedBatch = false;

/** The schema's tag classes, by name — none by default, which is most schemas. */
let tagClasses: string[] = [];
/** The tags the first frame carries, by class name. */
let taggedNames: string[] = [];

/** What the job's assets are: a 2D frame, or a scan. */
let modality: "image" | "point_cloud" = "image";
let frameTimestamp: number | null = null;

/**
 * What every frame's `withheld_actions` names — the kernel's refusal for a move
 * a frame would otherwise offer. Empty by default, which is most frames.
 */
let withheldActions: { code: string; actions: string[] }[] = [];

/** The label facts each frame's listing carries, by position; a position not named has no labels. */
let labelFacts: Record<number, { annotation_count?: number; min_confidence?: number | null; unscored_model_count?: number }> = {};
/** What a progress write answers; `{}` by default, which the client refuses to read. */
let progressAnswer: unknown = {};
/** Asset ids whose annotations route refuses. */
let failingAnnotations: string[] = [];
/** Every asset id whose annotations were asked for. */
const annotationReads: string[] = [];

/** The nth asset's id, distinct enough to read in a failure message. */
function assetId(index: number): string {
  return `4444444${index}-4444-4444-8444-444444444444`;
}

/** Every progress the kernel declares, swept rather than sampled. */
const PROGRESS_STATES = [
  "unannotated",
  "pre_labeled",
  "annotated",
  "skipped",
  "review_pending",
  "accepted",
] as const satisfies readonly Progress[];


function pointBuffer(count: number): ArrayBuffer {
  const out = new ArrayBuffer(16 + count * 12);
  const view = new DataView(out);
  for (let i = 0; i < 4; i += 1) view.setUint8(i, "VSPC".charCodeAt(i));
  view.setUint32(4, 1, true);
  view.setUint32(8, count, true);
  return out;
}

/** The schema, with the tag classes this test declared appended. */
function schemaNow(): typeof SCHEMA {
  return {
    ...SCHEMA,
    classes: [
      ...SCHEMA.classes,
      ...tagClasses.map((name) => ({ name, geometries: ["classification_tag"], color: null, attributes: [] })),
    ],
  };
}

function tagAnnotation(name: string): unknown {
  return {
    id: `tag-${name}`,
    asset_id: ASSET,
    label_class: name,
    schema_version: 1,
    geometry: { type: "classification_tag" },
    attributes: {},
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: JOB,
    inference: null,
  };
}

function answer(path: string): unknown {
  if (path === `/jobs/${JOB}/progress` && jobCounts !== null) {
    return jobCounts;
  }
  if (path === `/jobs/${JOB}`) {
    return {
      id: JOB,
      batch_id: BATCH,
      state: jobCompleted ? "completed" : "in_progress",
      asset_count: 1,
      allowed_actions: jobActions(jobCompleted ? "completed" : "in_progress", {
        batchState: closedBatch ? "completed" : "in_annotation",
        settled: jobSettled,
      }),
      assignee: null,
      pre_label_run: null,
    };
  }
  if (path === `/batches/${BATCH}`) {
    return {
      id: BATCH,
      project_id: PROJECT,
      name: "drive-01",
      state: closedBatch ? "completed" : "in_annotation",
      schema_version: 1,
      asset_count: 1,
      allowed_actions: batchActions(closedBatch ? "completed" : "in_annotation", { settled: false }),
      modalities: [modality],
      promoted_asset_count: 0,
      parent_batch_id: null,
      pre_label_run: null,
      progress: {
        unannotated: 1,
        pre_labeled: 0,
        annotated: 0,
        skipped: 0,
        review_pending: 0,
        accepted: 0,
        total: 1,
      },
    };
  }
  if (path.endsWith("/schema/versions/1")) return schemaNow();
  if (path.endsWith("/schema")) return { ...schemaNow(), version: activeSchemaVersion };
  if (path.endsWith("/assets")) {
    const items = Array.from({ length: assetCount }, (_unused, index) => {
      const own = progressByIndex[index] ?? progress;
      return {
      id: index === 0 ? ASSET : assetId(index),
      project_id: PROJECT,
      modality,
      point_cloud: null,
      group_label: null,
      has_depth: false,
      content_hash: `abcdef0${index}`.padEnd(64, "0"),
      width: 640,
      height: 480,
      format: "png",
      thumbnail_hash: null,
      frame_index: frameTimestamp === null ? null : 599,
      frame_timestamp: frameTimestamp,
      source_id: null,
      ingested_at: null,
      job_id: JOB,
      progress: own,
      allowed_actions: assetActions(own, {
        batchState: closedBatch ? "completed" : "in_annotation",
      }),
      annotation_count: 0,
      min_confidence: null,
      model_count: 0,
      unscored_model_count: 0,
      classes: [],
      model_classes: [],
      bulk_confirmed: false,
      withheld_actions: withheldActions,
      observed: [],
      ...labelFacts[index],
      };
    });
    return { items, total: items.length };
  }
  // The box is on the first frame only: every other frame is an empty one.
  if (path.endsWith("/annotations") && (annotated || taggedNames.length > 0) && path.includes(ASSET)) {
    const tags = taggedNames.map(tagAnnotation);
    return {
      items: [
        ...tags,
        ...(!annotated ? [] : [
        {
          id: "55555555-5555-4555-8555-555555555555",
          asset_id: ASSET,
          label_class: "vehicle",
          schema_version: 1,
          geometry: { type: "bbox", x: 10, y: 10, width: 40, height: 30 },
          attributes: {},
          provenance: modelBox ? "model" : "human",
          model_ref: modelBox ? "sam@1" : null,
          confidence: modelBox ? 0.8 : null,
          job_id: JOB,
          inference: null,
        },
        ]),
      ],
      total: tags.length + (annotated ? 1 : 0),
    };
  }
  return { items: [], total: 0 };
}

beforeEach(() => {
  sent.length = 0;
  jobCounts = null;
  progress = "unannotated";
  progressByIndex = [];
  activeSchemaVersion = 1;
  jobSettled = false;
  jobCompleted = false;
  assetCount = 1;
  annotated = false;
  modelBox = false;
  closedBatch = false;
  modality = "image";
  frameTimestamp = null;
  tagClasses = [];
  taggedNames = [];
  withheldActions = [];
  labelFacts = {};
  failingAnnotations = [];
  progressAnswer = {};
  annotationReads.length = 0;
  vi.stubGlobal("matchMedia", (query: string) => ({
    media: query,
    matches: true,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
  // This file hovers a trigger long enough for the tooltip to open. See
  // `testing/resizeObserver.ts`, which carries the reason it is scoped.
  stubResizeObserver();
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    if (request.method !== "GET") {
      sent.push({ method: request.method, path, body: await request.clone().text() });
      return new Response(JSON.stringify(path.endsWith("/progress") ? progressAnswer : {}), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    }
    const readFor = /\/assets\/([^/]+)\/annotations$/.exec(path)?.[1];
    if (readFor !== undefined) {
      annotationReads.push(readFor);
      if (failingAnnotations.includes(readFor)) {
        return new Response(JSON.stringify({ code: "INTERNAL", message: "down" }), { status: 500, headers: { "content-type": "application/json" } });
      }
    }
    if (path.endsWith("/points")) return new Response(pointBuffer(3), { status: 200 });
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

async function open(onOpenGallery?: () => void): Promise<void> {
  renderWithData(
    mount(
      <AnnotationPage
        jobId={JOB}
        {...(onOpenGallery === undefined ? {} : { onOpenGallery })}
      />,
    ),
  );
  await screen.findByTestId("annotation-page");
}

/** Opens the job's review from the context bar's own button — the last frame's. */
async function openReview(): Promise<HTMLElement> {
  await userEvent.click(await screen.findByTestId("open-review"));
  return screen.findByTestId("job-review");
}

/** Opens the frame's information card from its ⓘ, and returns the card's root. */
async function openInfo(): Promise<HTMLElement> {
  const trigger = await screen.findByTestId("frame-info-trigger");
  if (trigger.getAttribute("aria-expanded") !== "true") await userEvent.click(trigger);
  expect(trigger.getAttribute("aria-expanded")).toBe("true");
  return screen.getByTestId("frame-info");
}

/**
 * One frame's tile in the job's review, under a filter that shows it.
 *
 * `all` by default: the review opens on the frames waiting for a decision, and a
 * settled frame's tile is only there once the filter says so.
 */
async function reviewTile(
  id: string = ASSET,
  filter: "attention" | "review_pending" | "pre_labeled" | "unannotated" | "skipped" | "all" = "all",
): Promise<ReturnType<typeof within>> {
  await openReviewByKey();
  await userEvent.click(screen.getByTestId(`review-filter-${filter}`));
  return within(await screen.findByTestId(`review-${id}`));
}

/** Opens the job's review with `r` on the canvas, which works on any frame. */
async function openReviewByKey(): Promise<HTMLElement> {
  screen.getByTestId("annotator-root").focus();
  await userEvent.keyboard("r");
  return screen.findByTestId("job-review");
}

describe("the class list, now in the panel (#420)", () => {
  it("arms a class from the panel or the filter's Enter, and keeps each class's digit under a filter", async () => {
    await open();
    // Nothing armed on arrival — `activeClass` is null until somebody picks,
    // which is `toolFor`'s answer too. There is no "Select" row: leaving drawing
    // mode is the tool strip's `V`, and a second door to it would be a second
    // rule about what "no drawing class" means.
    expect(screen.getByTestId("class-row-vehicle").getAttribute("data-selected")).toBeNull();

    await userEvent.click(screen.getByTestId("class-row-vehicle-name"));

    expect(screen.getByTestId("class-row-vehicle").getAttribute("data-selected")).toBe("true");
    expect(screen.getByTestId("class-row-vehicle").textContent).toContain("1");
    expect(screen.getByTestId("class-row-lane-area").textContent).toContain("2");
    // Filtering does not remap the digits, and Enter takes the first match.
    await userEvent.type(screen.getByTestId("class-filter"), "lane");
    expect(screen.queryByTestId("class-row-vehicle")).toBeNull();
    expect(screen.getByTestId("class-row-lane-area").textContent).toContain("2");
    await userEvent.type(screen.getByTestId("class-filter"), "{Enter}");
    expect(screen.getByTestId("class-row-lane-area").getAttribute("data-selected")).toBe("true");
  });

  it("changes the lit tool, and keeps the whole strip, when the class picked accepts another geometry", async () => {
    // The tool is *resolved* from the active class and the held preference and
    // never stored (`core/interaction/tool.ts`), so this asserts the resolution
    // still runs through the panel — it does not re-derive anything itself.
    //
    // The strip does not narrow with it: it is the project's whole set whatever is
    // held, and the class's own shape is the one that is lit. Both fixture classes
    // accept exactly one shape, so each selection lights exactly one tool.
    await open();
    await userEvent.click(screen.getByTestId("class-row-vehicle-name"));
    expect(screen.getByTestId("tool-bbox").getAttribute("data-active")).toBe("true");
    expect(screen.getByTestId("tool-polygon").getAttribute("data-active")).toBe("false");

    await userEvent.click(screen.getByTestId("class-row-lane-area-name"));

    expect(screen.getByTestId("tool-polygon").getAttribute("data-active")).toBe("true");
    expect(screen.getByTestId("tool-bbox").getAttribute("data-active")).toBe("false");
  });

  it("focuses the panel's filter on `c`, which is the whole point of the host action", async () => {
    await open();
    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("c");

    expect(document.activeElement).toBe(screen.getByTestId("class-filter"));
  });

  it("offers to create the class nobody declared, and not one the schema already has", async () => {
    await open(() => {});
    await userEvent.type(screen.getByTestId("class-filter"), "vehicle");
    expect(screen.queryByTestId("class-create")).toBeNull();
    await userEvent.clear(screen.getByTestId("class-filter"));
    await userEvent.type(screen.getByTestId("class-filter"), "pedestrian");

    await userEvent.click(screen.getByTestId("class-create"));

    expect(screen.getByTestId("add-class-dialog")).toBeDefined();
  });

  it("renders no classes region at all on a settled frame (#426)", async () => {
    // An accepted frame opens in the read-only mode, and there the region — its
    // rows, its filter, its quick-create — is absent, not disabled. The banner
    // above the stage is the one surface that says why.
    progress = "accepted";
    await open();

    expect(screen.queryByTestId("class-region")).toBeNull();
    expect(screen.queryByTestId("class-row-vehicle")).toBeNull();
    expect(screen.getByTestId("objects-region")).toBeDefined();
  });
});

describe("the single review action", () => {

  it("runs Confirm labels through the same settle path, and does not move off the frame", async () => {
    // Confirming is keeping what is on screen; the way on is the stepper.
    progress = "pre_labeled";
    assetCount = 2;
    await open();

    await userEvent.click(screen.getByTestId("confirm"));

    await waitFor(() =>
      expect(sent.some((request) => request.path.endsWith("/progress"))).toBe(true),
    );
    expect(sent.find((request) => request.path.endsWith("/progress"))?.body).toContain("annotated");
    expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(ASSET);
  });

  it("offers no confirm where the wire does not declare it", async () => {
    for (const state of ["unannotated", "annotated", "review_pending"] as const) {
      progress = state;
      const view = renderWithData(mount(<AnnotationPage jobId={JOB} />));
      await screen.findByTestId("annotation-page");
      expect(screen.queryByTestId("confirm"), state).toBeNull();
      view.unmount();
    }
  });

  it("offers Submit for review on an annotated frame's tile, and sends review_pending without leaving the frame", async () => {
    progress = "annotated";
    assetCount = 2;
    await open();

    const tile = await reviewTile();
    const move = tile.getByTestId("review-submit_for_review");
    expect(move.textContent).toMatch(/submit for review/i);
    expect(move.getAttribute("aria-disabled")).toBeNull();
    expect(tile.queryByTestId("review-accept")).toBeNull();
    expect(tile.queryByTestId("review-return_to_annotator")).toBeNull();

    await userEvent.click(move);
    await waitFor(() => expect(sent.some((request) => request.path.endsWith("/progress"))).toBe(true));
    const put = sent.find((request) => request.path.endsWith("/progress"))!;
    expect(put.method).toBe("PUT");
    expect(JSON.parse(put.body)).toMatchObject({ progress: "review_pending" });
    expect(put.path).toContain(ASSET);
    expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(ASSET);
  });

  it("offers Accept and Return to annotator on a frame waiting for a review, and sends accepted on Accept", async () => {
    progress = "review_pending";
    assetCount = 2;
    await open();

    const tile = await reviewTile(ASSET, "attention");
    expect(tile.getByTestId("review-accept").getAttribute("aria-disabled")).toBeNull();
    expect(tile.getByTestId("review-return_to_annotator").getAttribute("aria-disabled")).toBeNull();
    expect(tile.queryByTestId("review-submit_for_review")).toBeNull();

    await userEvent.click(tile.getByTestId("review-accept"));
    await waitFor(() => expect(sent.some((request) => request.path.endsWith("/progress"))).toBe(true));
    const put = sent.find((request) => request.path.endsWith("/progress"))!;
    expect(put.method).toBe("PUT");
    expect(JSON.parse(put.body)).toMatchObject({ progress: "accepted" });
    expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(ASSET);
  });

  it("sends annotated on Return to annotator, from the tile of a frame in review", async () => {
    progress = "review_pending";
    assetCount = 2;
    await open();

    const tile = await reviewTile(ASSET, "attention");
    await userEvent.click(tile.getByTestId("review-return_to_annotator"));

    await waitFor(() => expect(sent.some((request) => request.path.endsWith("/progress"))).toBe(true));
    const put = sent.find((request) => request.path.endsWith("/progress"))!;
    expect(put.method).toBe("PUT");
    expect(JSON.parse(put.body)).toMatchObject({ progress: "annotated" });
    expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(ASSET);
  });

  it("offers each review move live exactly where the wire declares it, across every progress the kernel declares", async () => {
    // Swept, not sampled: a tile's three review moves are live where the frame's
    // `allowed_actions` names them and absent everywhere else — nothing in the
    // tile reads a progress and decides for itself.
    const MOVES = { "review-submit_for_review": "submit_for_review", "review-accept": "accept", "review-return_to_annotator": "return_to_annotator" } as const;
    for (const state of PROGRESS_STATES) {
      progress = state;
      const view = renderWithData(mount(<AnnotationPage jobId={JOB} />));
      await screen.findByTestId("annotation-page");
      const tile = await reviewTile();

      const declared: readonly string[] = assetActions(state);
      for (const [testId, action] of Object.entries(MOVES)) {
        const node = tile.queryByTestId(testId);
        if (declared.includes(action)) {
          expect(node, `${state} offered no ${action}`).not.toBeNull();
          expect(node!.getAttribute("aria-disabled"), `${state}: ${action} was withheld`).toBeNull();
        } else {
          expect(node, `${state} offered ${action} undeclared`).toBeNull();
        }
      }
      view.unmount();
    }
  });

  it("draws a review move disabled with the kernel's reason where the wire names a refusal, and sends nothing on a press", async () => {
    // `withheld_actions` names the code; the sentence is the shared refusal prose.
    progress = "unannotated";
    withheldActions = [{ code: "ASSET_NOT_WRITABLE", actions: ["submit_for_review"] }];
    assetCount = 2;
    await open();

    const tile = await reviewTile(ASSET, "attention");
    const move = tile.getByTestId("review-submit_for_review");
    expect(move.getAttribute("aria-disabled")).toBe("true");
    await userEvent.hover(move);
    expect((await screen.findAllByText(/labeling is settled/i)).length).toBeGreaterThan(0);
    await userEvent.click(move);
    expect(sent.some((request) => request.path.endsWith("/progress"))).toBe(false);
    // Accept was neither declared nor refused here, so it is not drawn at all.
    expect(tile.queryByTestId("review-accept")).toBeNull();
  });

  it("filters the review to the frames in review, with their count", async () => {
    progressByIndex = ["review_pending", "annotated", "unannotated"];
    assetCount = 3;
    await open();
    await openReviewByKey();

    const filter = screen.getByTestId("review-filter-review_pending");
    expect(filter.textContent).toBe("In review1");
    // The default filter is every frame waiting on a decision: the unlabelled one and the one in review.
    expect(screen.getByTestId(`review-${ASSET}`)).toBeDefined();
    expect(screen.getByTestId(`review-${assetId(2)}`)).toBeDefined();
    expect(screen.queryByTestId(`review-${assetId(1)}`)).toBeNull();

    await userEvent.click(filter);
    expect(filter.getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByTestId(`review-${ASSET}`)).toBeDefined();
    expect(screen.queryByTestId(`review-${assetId(1)}`)).toBeNull();
    expect(screen.queryByTestId(`review-${assetId(2)}`)).toBeNull();
  });

  it("says so under the In review filter when no frame is waiting for a review", async () => {
    progress = "annotated";
    assetCount = 2;
    await open();
    await openReviewByKey();

    await userEvent.click(screen.getByTestId("review-filter-review_pending"));
    expect(screen.getByTestId("review-filter-review_pending").textContent).toBe("In review0");
    expect((await screen.findByTestId("review-empty")).textContent).toMatch(/no frames here/i);
  });

});

/**
 * The filled slot: exactly one weight on the bar.
 *
 * `variant="default"` is the one weight on the bar, so "exactly one filled
 * control" is a claim about `bg-primary` rather than about a `data-` attribute
 * nobody styles from — asserting a marker the design does not read would pass
 * over a bar with two coral buttons on it.
 */
function filled(): HTMLElement[] {
  // `classList.contains`, never `className.includes`: the substring form also
  // matches `hover:bg-primary/80`, which every filled *and* every hovered
  // control would answer to.
  // The whole page, the tool rail aside: an armed tool there is a pressed
  // state, not a verb.
  return [...document.querySelectorAll<HTMLElement>('[data-testid="annotation-page"] button')].filter(
    (button) => button.closest('nav[aria-label="Tools"]') === null && button.classList.contains("bg-primary"),
  );
}

describe("the frame dock and the context bar's end", () => {
  /** Every control whose press puts a different picture on screen, and the zoom. */
  const DOCKED = ["open-gallery", "prev-asset", "next-asset", "zoom-in", "zoom-out", "fit"];

  it("holds the frame's controls and the zoom in one pill on the stage, and none on the header or the panel", async () => {
    assetCount = 2;
    await open();

    const dock = screen.getByTestId("frame-dock");
    expect(screen.getByTestId("canvas-stage").contains(dock)).toBe(true);
    const header = document.querySelector<HTMLElement>("header")!;
    const aside = document.querySelector<HTMLElement>('aside[aria-label="Frame"]')!;
    for (const testId of DOCKED) {
      const control = screen.getByTestId(testId);
      expect(dock.contains(control), `${testId} is outside the dock`).toBe(true);
      expect(header.contains(control), `${testId} is on the header`).toBe(false);
      expect(aside.contains(control), `${testId} is in the panel`).toBe(false);
    }
    // One pill: the zoom is the dock's, not a second widget in a corner.
    expect(screen.getAllByTestId("zoom-widget")).toHaveLength(1);
    expect(dock.contains(screen.getByTestId("zoom-widget"))).toBe(true);
    const order = [...dock.querySelectorAll("[data-testid]")].map((node) => node.getAttribute("data-testid"));
    expect(order).toEqual(["prev-asset", "asset-position", "next-asset", "open-gallery", "zoom-widget", "zoom-out", "zoom-readout", "zoom-in", "fit"]);
    expect(document.querySelector("main")!.compareDocumentPosition(aside) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("goes to a frame by number, refuses one the job does not have, and puts the position back on Escape", async () => {
    assetCount = 2;
    await open();

    await userEvent.click(screen.getByTestId("asset-position"));
    const field = screen.getByTestId("asset-position-field");
    expect(document.activeElement).toBe(field);
    await userEvent.keyboard("{Escape}");
    expect(screen.getByTestId("asset-position").textContent).toBe("Frame 1 of 2");
    // A number the job does not have is refused, and goes nowhere.
    await userEvent.click(screen.getByTestId("asset-position"));
    await userEvent.keyboard("{Backspace}9{Enter}");
    expect(screen.getByTestId("asset-position-field").getAttribute("aria-invalid")).toBe("true");
    expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(ASSET);
    await userEvent.keyboard("{Escape}");
    expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(ASSET);

    await userEvent.click(screen.getByTestId("asset-position"));
    await userEvent.keyboard("{Backspace}2{Enter}");
    await waitFor(() => expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(assetId(1)));
    expect(screen.getByTestId("asset-position").textContent).toBe("Frame 2 of 2");
  });

  it("answers the dock's keys from the canvas: End, Home, shift+→, g", async () => {
    assetCount = 2;
    await open();
    const page = (): HTMLElement => screen.getByTestId("annotation-page");

    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("{End}");
    await waitFor(() => expect(page().getAttribute("data-asset")).toBe(assetId(1)));

    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("{Home}");
    await waitFor(() => expect(page().getAttribute("data-asset")).toBe(ASSET));

    // Ten on, clamped to the last of two.
    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("{Shift>}{ArrowRight}{/Shift}");
    await waitFor(() => expect(page().getAttribute("data-asset")).toBe(assetId(1)));

    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("g");
    expect(await screen.findByTestId("frame-gallery")).not.toBeNull();
  });

  it("reads Confirm labels, Review job | undo, redo at the far end of the context bar, in that order", async () => {
    // The frame-wide moves first, then the command log's two steps behind a
    // hairline. The last frame with a model's labels on it is the one state that
    // shows all four.
    progress = "pre_labeled";
    annotated = true;
    modelBox = true;
    assetCount = 1;
    await open();

    const end = screen.getByTestId("context-end");
    expect(screen.getByTestId("tool-options").contains(end)).toBe(true);
    // Outside what scrolls, so the options cannot push it out of sight (#2402).
    expect(screen.getByTestId("tool-options-scroll").contains(end)).toBe(false);
    const order = [...end.querySelectorAll("button[data-testid]")].map((button) => button.getAttribute("data-testid"));
    expect(order).toEqual(["confirm", "open-review", "tool-undo", "tool-redo"]);
    await waitFor(() => expect(screen.getByTestId("confirm").textContent).toBe("Confirm labels1"));
  });

  it("says which frame in the stepper, and says where it ends instead of disabling the arrow", async () => {
    assetCount = 2;
    await open();

    expect(screen.getByTestId("asset-position").textContent).toBe("Frame 1 of 2");
    expect(screen.getByTestId("open-gallery").getAttribute("aria-label")).toBe("Show the job's frames");
    const prev = screen.getByTestId("prev-asset");
    // `aria-disabled`, never the native attribute: a disabled button cannot be
    // hovered or focused, so its reason could never be read.
    expect(prev.getAttribute("aria-disabled")).toBe("true");
    expect(prev.hasAttribute("disabled")).toBe(false);
    expect(prev.getAttribute("aria-label")).toBe("This is the first frame");
    await userEvent.hover(prev);
    expect((await screen.findAllByText("This is the first frame")).length).toBeGreaterThan(0);
    expect(screen.queryByText("←")).toBeNull();
    const next = screen.getByTestId("next-asset");
    expect(next.getAttribute("aria-disabled")).toBeNull();
    expect(next.getAttribute("aria-label")).toBe("Following frame");
    // The hash stays in the info card, a label and not a control.
    const identity = screen.getByTestId("asset-identity");
    expect(identity.tagName).toBe("SPAN");
    expect(identity.textContent).not.toContain("/");
    await userEvent.hover(next);
    expect((await screen.findAllByText("→")).length).toBeGreaterThan(0);
  });

  it("steps on › and ‹, and stays on the frame at either end", async () => {
    assetCount = 2;
    await open();
    const page = (): HTMLElement => screen.getByTestId("annotation-page");

    await userEvent.click(screen.getByTestId("prev-asset"));
    expect(page().getAttribute("data-asset")).toBe(ASSET);

    await userEvent.click(screen.getByTestId("next-asset"));
    await waitFor(() => expect(page().getAttribute("data-asset")).toBe(assetId(1)));
    expect(screen.getByTestId("asset-position").textContent).toBe("Frame 2 of 2");
    expect(screen.getByTestId("next-asset").getAttribute("aria-disabled")).toBe("true");
    expect(screen.getByTestId("next-asset").getAttribute("aria-label")).toBe("This is the last frame");

    await userEvent.click(screen.getByTestId("next-asset"));
    expect(page().getAttribute("data-asset")).toBe(assetId(1));

    await userEvent.click(screen.getByTestId("prev-asset"));
    await waitFor(() => expect(page().getAttribute("data-asset")).toBe(ASSET));
  });

  it("keeps the keyboard on the canvas when one of its buttons is pressed", async () => {
    assetCount = 2;
    await open();
    screen.getByTestId("annotator-root").focus();

    await userEvent.click(screen.getByTestId("tool-undo"));

    expect(document.activeElement).toBe(screen.getByTestId("annotator-root"));
  });

  it("withholds undo and redo with the reason on a settled frame, so the bar keeps its shape", async () => {
    progress = "accepted";
    assetCount = 2;
    await open();

    const end = screen.getByTestId("context-end");
    for (const testId of ["tool-undo", "tool-redo"]) {
      expect(within(end).getByTestId(testId).getAttribute("aria-disabled")).toBe("true");
      expect(within(end).getByTestId(testId).getAttribute("aria-label")).toMatch(/viewing only/i);
    }
    expect(screen.getByTestId("next-asset")).toBeDefined();
  });

  it("keeps the way through the frames once the job is closed, and drops undo, redo and Include again", async () => {
    closedBatch = true;
    assetCount = 2;
    await open();

    expect(screen.queryByTestId("unskip")).toBeNull();
    expect(screen.getByTestId("open-gallery")).toBeDefined();
    expect(screen.getByTestId("prev-asset")).toBeDefined();
    expect(screen.getByTestId("next-asset")).toBeDefined();
    expect(screen.queryByTestId("tool-undo")).toBeNull();
    expect(screen.queryByTestId("tool-redo")).toBeNull();
  });

  it("offers Include again on a skipped frame, in the notice that says it is excluded", async () => {
    progress = "skipped";
    assetCount = 2;
    await open();

    const notice = screen.getByTestId("skipped-notice");
    expect(notice.textContent).toContain("is excluded");
    // The remedy is the notice's own, and stays out of the context bar.
    expect(screen.getByTestId("context-end").contains(screen.getByTestId("unskip"))).toBe(false);
    await userEvent.click(within(notice).getByTestId("unskip"));
    await waitFor(() =>
      expect(sent.find((request) => request.path.endsWith("/progress"))?.body).toContain("unannotated"),
    );
    // Back in play is not a step: the frame on screen is still this one.
    expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(ASSET);
  });

  it("offers Include again only while the wire declares restore", async () => {
    // `skipped` declares `restore` in an open batch and nothing in a closed one,
    // where the read-only banner speaks for the frame instead of the notice.
    progress = "skipped";
    closedBatch = true;
    await open();

    expect(screen.queryByTestId("skipped-notice")).toBeNull();
    expect(screen.queryByTestId("unskip")).toBeNull();
  });
});

describe("stepping through the job", () => {

  it("does not render Review job off the last frame, and Finish job nowhere outside the review", async () => {
    // The old Finish job rendered on every frame, disabled with nothing attached
    // (#416). The job's end is a place now rather than a button on every frame:
    // the context bar offers it on the last, and `r` opens it anywhere.
    //
    // Deliberately the *most* favourable mid-job state there is — every frame
    // settled, so `complete` is declared — so absence is about position, not
    // about legality.
    assetCount = 2;
    jobSettled = true;
    progress = "annotated";
    await open();

    expect(screen.queryByTestId("open-review")).toBeNull();
    expect(screen.queryByTestId("finish-job")).toBeNull();
    expect(screen.getByTestId("next-asset")).toBeDefined();
  });

  it("does not leave the frame on ↵ with nothing drawn: there is no Next to press", async () => {
    // `↵` still reaches the page as the old flow verb, and the page answers it
    // `false`. Finishing a shape is the adapter's, so a press meant for one still
    // works; an idle one used to advance and now does nothing.
    assetCount = 2;
    await open();
    screen.getByTestId("annotator-root").focus();

    await userEvent.keyboard("{Enter}");

    expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(ASSET);
    expect(sent).toEqual([]);
  });

  it("steps on → and ← from the canvas, and answers neither at the end of the job", async () => {
    assetCount = 2;
    await open();
    const page = (): HTMLElement => screen.getByTestId("annotation-page");
    const root = (): HTMLElement => screen.getByTestId("annotator-root");
    root().focus();

    await userEvent.keyboard("{ArrowLeft}");
    expect(page().getAttribute("data-asset")).toBe(ASSET);

    await userEvent.keyboard("{ArrowRight}");
    await waitFor(() => expect(page().getAttribute("data-asset")).toBe(assetId(1)));

    root().focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(page().getAttribute("data-asset")).toBe(assetId(1));

    await userEvent.keyboard("{ArrowLeft}");
    await waitFor(() => expect(page().getAttribute("data-asset")).toBe(ASSET));
  });

  it("does not step on → or advance on ↵ while the panel's class filter owns the keyboard", async () => {
    // The guard that matters most, because the filter is one Enter away from the
    // canvas at all times: it lives outside the annotator's focus root, so the
    // press never reaches the binding table at all — it arms the first match
    // instead, which is `ClassRegion`'s own typeahead.
    assetCount = 2;
    await open();
    await userEvent.type(screen.getByTestId("class-filter"), "veh{ArrowRight}{Enter}");

    expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(ASSET);
  });

  it("does nothing on X: Skip left the keyboard with the island", async () => {
    // `x` was the island's Skip. It is unbound now, so it neither skips nor
    // moves, on a frame the wire would have let go of and on one it would not.
    for (const state of ["unannotated", "accepted"] as const) {
      progress = state;
      assetCount = 2;
      const view = renderWithData(mount(<AnnotationPage jobId={JOB} />));
      await screen.findByTestId("annotation-page");
      screen.getByTestId("annotator-root").focus();

      await userEvent.keyboard("x");

      expect(sent.some((request) => request.path.endsWith("/progress")), state).toBe(false);
      expect(screen.getByTestId("annotation-page").getAttribute("data-asset"), state).toBe(ASSET);
      view.unmount();
    }
  });

  it("fills Review job on the last frame once nothing is outstanding, and outlines it while frames wait", async () => {
    // The fill is a verdict about the job and not about the frame on screen: the
    // job's end is the one place the page has a primary, and it is quiet while a
    // decision is owed.
    assetCount = 1;
    progress = "annotated";
    jobCounts = { unannotated: 0, pre_labeled: 0, annotated: 4, skipped: 0, review_pending: 0, accepted: 0, total: 4 };
    const view = renderWithData(mount(<AnnotationPage jobId={JOB} />));
    await screen.findByTestId("annotation-page");

    await waitFor(() => expect(screen.getByTestId("open-review").getAttribute("data-variant")).toBe("default"));
    expect(screen.getByTestId("open-review").textContent).toBe("Review job");
    expect(filled().map((button) => button.getAttribute("data-testid"))).toEqual(["open-review"]);
    view.unmount();

    jobCounts = { unannotated: 2, pre_labeled: 0, annotated: 2, skipped: 0, review_pending: 0, accepted: 0, total: 4 };
    renderWithData(mount(<AnnotationPage jobId={JOB} />));
    await screen.findByTestId("annotation-page");

    await waitFor(() => expect(screen.getByTestId("open-review").getAttribute("data-variant")).toBe("outline"));
    // It names how many frames are waiting, so the count is read before the dialog opens.
    expect(screen.getByTestId("open-review").textContent).toBe("Review job2");
    expect(filled()).toEqual([]);
  });

  it("does not offer Review job on a job the wire declares nothing for", async () => {
    jobCompleted = true;
    progress = "annotated";
    await open();
    expect(screen.queryByTestId("open-review")).toBeNull();
    expect(filled()).toEqual([]);
  });

  it("leaves at most one filled control in every progress, crossed with the last frame", async () => {
    // The occupancy rule stated as a sweep rather than as prose: the one fill is
    // Review job on the last frame and nothing else, so it is exclusive by
    // arithmetic and cannot be contended by a declaration. A review action
    // promoted back to `primary` would fail here. The batch is open in every row,
    // so the frame's own state never changes the answer.
    for (const state of PROGRESS_STATES) {
      for (const count of [1, 2]) {
        progress = state;
        assetCount = count;
        const view = renderWithData(mount(<AnnotationPage jobId={JOB} />));
        await screen.findByTestId("annotation-page");

        const names = filled().map((button) => button.getAttribute("data-testid"));
        expect(names, `${state}, ${count} frame(s): ${names.join(", ")}`).toEqual(
          count === 1 ? ["open-review"] : [],
        );
        view.unmount();
      }
    }
  });
});

describe("the job's review, where Finish job lives", () => {

  it("is where Finish job is, and keeps it live on a settled annotated frame in a settled job", async () => {
    // WS2's stop-and-flag, pinned. `submit_for_review` and the job's `complete`
    // co-declare on the commonest path there is: an annotated frame in a job whose
    // every frame is settled. They sit in the same dialog now — the tile's move
    // and the head's Finish job — and neither may hide the other.
    progress = "annotated";
    jobSettled = true;
    await open();
    expect(screen.queryByTestId("finish-job")).toBeNull();

    const review = await openReview();
    await userEvent.click(within(review).getByTestId("review-filter-all"));
    expect(within(review).getByTestId("review-submit_for_review").getAttribute("aria-disabled")).toBeNull();

    const finish = within(review).getByTestId("finish-job");
    expect(finish.hasAttribute("disabled")).toBe(false);
    expect(finish.getAttribute("aria-disabled")).toBeNull();
    expect(finish.getAttribute("data-withheld")).toBe("false");
  });

  it("says why Finish job cannot be pressed where it does render (#416, principle 9)", async () => {
    // It owes a reason wherever it can be seen and cannot be pressed.
    //
    // `aria-disabled`, never the native attribute, and a real tooltip rather
    // than a `title`: a natively disabled button cannot be hovered or
    // focused, so its reason could never be read. The press is refused in the
    // handler instead, which the mutation assertion below holds.
    assetCount = 1;
    jobSettled = false;
    await open();
    await openReview();

    const finish = screen.getByTestId("finish-job");
    expect(finish.hasAttribute("disabled")).toBe(false);
    expect(finish.getAttribute("aria-disabled")).toBe("true");
    expect(finish.getAttribute("data-withheld")).toBe("true");
    expect(finish.getAttribute("title")).toBeNull();

    await userEvent.hover(finish);
    expect(
      (await screen.findAllByText(/before this job can finish/i)).length,
    ).toBeGreaterThan(0);

    // After the reason was read: the press is refused in the handler, so the
    // `aria-disabled` spelling has not quietly made the button live.
    await userEvent.click(finish);
    expect(sent.some((request) => request.path.endsWith("/complete"))).toBe(false);
  });

  it("keeps its reason reachable on a closed batch (#1063)", async () => {
    // A viewer has nothing to finish from, and the reason is still on the control
    // itself — focusable, so the keyboard reads it too. It is the batch's state,
    // and the banner above the stage says the same.
    assetCount = 1;
    closedBatch = true;
    await open();
    expect(screen.getByTestId("readonly-banner").textContent).toContain("Viewing only");
    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("r");
    await screen.findByTestId("job-review");

    const finish = screen.getByTestId("finish-job") as HTMLButtonElement;
    expect(finish.getAttribute("aria-disabled")).toBe("true");
    expect(finish.getAttribute("data-withheld")).toBe("true");
    finish.focus();
    expect((await screen.findByTestId("finish-withheld")).textContent).toContain("This batch is completed");

    await userEvent.click(finish);
    expect(sent.some((request) => request.path.endsWith("/complete"))).toBe(false);
  });

  it("keeps its reason reachable on a settled frame's read-only page (#1063)", async () => {
    assetCount = 1;
    jobSettled = false;
    progress = "accepted";
    await open();
    expect(screen.getByTestId("readonly-banner")).toBeDefined();
    await openReview();

    const finish = screen.getByTestId("finish-job") as HTMLButtonElement;
    expect(finish.getAttribute("aria-disabled")).toBe("true");
    keyboardFocus(finish);
    expect(document.activeElement).toBe(finish);
    expect((await screen.findByTestId("finish-withheld")).textContent).toMatch(/before this job can finish/i);

    await userEvent.click(finish);
    expect(sent.some((request) => request.path.endsWith("/complete"))).toBe(false);
  });

  it("names the blocker with its count, from the same progress the readout shows (#427)", async () => {
    assetCount = 1;
    jobSettled = false;
    jobCounts = { unannotated: 2, pre_labeled: 0, annotated: 1, skipped: 0, review_pending: 1, accepted: 0, total: 4 };
    await open();
    await waitFor(() => expect(screen.getByTestId("open-review").textContent).toBe("Review job3"));
    await openReview();

    // `outstandingWork`: unannotated + pre_labeled + review_pending — the states
    // whose settling is what makes the kernel declare `complete`.
    await userEvent.hover(screen.getByTestId("finish-job"));
    expect(
      (await screen.findAllByText("3 frames still need a decision — label, confirm or exclude them to finish the job.")).length,
    ).toBeGreaterThan(0);
  });

  it("carries no tooltip once it is live, and finishes the job", async () => {
    // An enabled Finish job explains itself by being pressable.
    assetCount = 1;
    jobSettled = true;
    progress = "annotated";
    jobCounts = { unannotated: 0, pre_labeled: 0, annotated: 4, skipped: 0, review_pending: 0, accepted: 0, total: 4 };
    await open();
    await openReview();

    const finish = screen.getByTestId("finish-job");
    expect(finish.hasAttribute("disabled")).toBe(false);
    expect(finish.getAttribute("aria-disabled")).toBeNull();
    expect(finish.getAttribute("data-withheld")).toBe("false");
    await userEvent.hover(finish);
    expect(screen.queryByTestId("finish-withheld")).toBeNull();
    await userEvent.click(finish);
    await waitFor(() => expect(sent.some((request) => request.path.endsWith("/complete"))).toBe(true));
  });

  it("settles a frame from its tile without leaving it, where the frame declares the move", async () => {
    // `confirm` and `skip` are the wire's declarations on a pre-labeled frame, and
    // `restore` is not, so the tile offers the first two and nothing for the third.
    progress = "pre_labeled";
    assetCount = 2;
    await open();
    await openReviewByKey();

    const tile = within(screen.getByTestId(`review-${ASSET}`));
    expect(tile.getByTestId("review-skip")).toBeDefined();
    expect(tile.queryByTestId("review-restore")).toBeNull();
    await userEvent.click(tile.getByTestId("review-confirm"));

    await waitFor(() =>
      expect(sent.find((request) => request.path.endsWith("/progress"))?.body).toContain("annotated"),
    );
    expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(ASSET);
  });

  it("puts a skipped frame back from its tile, under the Excluded filter", async () => {
    progress = "skipped";
    assetCount = 2;
    await open();
    await openReviewByKey();
    // Excluded is settled: the default filter is the frames waiting on a decision.
    expect(screen.queryByTestId(`review-${ASSET}`)).toBeNull();

    await userEvent.click(screen.getByTestId("review-filter-skipped"));
    await userEvent.click(within(await screen.findByTestId(`review-${ASSET}`)).getByTestId("review-restore"));

    await waitFor(() =>
      expect(sent.find((request) => request.path.endsWith("/progress"))?.body).toContain("unannotated"),
    );
  });

  it("offers no move the frame does not declare, and says why where the wire names a refusal", async () => {
    // A frame waiting on a review declares neither `skip` nor `confirm`, so with
    // no refusal named the tile has no such controls at all — absent, not grey.
    progress = "review_pending";
    assetCount = 2;
    await open();
    await openReviewByKey();
    let tile = within(screen.getByTestId(`review-${ASSET}`));
    expect(tile.queryByTestId("review-skip")).toBeNull();
    expect(tile.queryByTestId("review-confirm")).toBeNull();
    expect(tile.queryByTestId("review-restore")).toBeNull();
    cleanup();
    sent.length = 0;

    // Where the kernel names a refusal for the move, the control is drawn
    // disabled with its sentence, and pressing it sends nothing.
    withheldActions = [{ code: "ASSET_NOT_WRITABLE", actions: ["skip"] }];
    await open();
    await openReviewByKey();
    tile = within(screen.getByTestId(`review-${ASSET}`));
    const skip = tile.getByTestId("review-skip");
    expect(skip.getAttribute("aria-disabled")).toBe("true");
    await userEvent.hover(skip);
    expect((await screen.findAllByText(/labeling is settled/i)).length).toBeGreaterThan(0);
    await userEvent.click(skip);
    expect(sent.some((request) => request.path.endsWith("/progress"))).toBe(false);
  });
});

describe("the labels on a review tile (#2126)", () => {
  /** Stands in for the browser's observer: `scroll(id, within)` moves a tile in or out of reach. */
  function stubIntersection(): { readonly roots: Set<unknown>; readonly scroll: (id: string, within: boolean) => void } {
    const seen = new Map<Element, (within: boolean) => void>();
    const roots = new Set<unknown>();
    vi.stubGlobal(
      "IntersectionObserver",
      class {
        constructor(
          private readonly callback: IntersectionObserverCallback,
          options?: IntersectionObserverInit,
        ) {
          roots.add(options?.root);
        }
        observe(target: Element): void {
          seen.set(target, (within) => this.callback([{ isIntersecting: within, target } as IntersectionObserverEntry], this as unknown as IntersectionObserver));
        }
        disconnect(): void {}
      },
    );
    return { roots, scroll: (id, within) => act(() => seen.get(screen.getByTestId(`review-${id}`))?.(within)) };
  }

  const facts = (id: string): string | null => within(screen.getByTestId(`review-${id}`)).getByTestId("review-label-facts").textContent;

  it("draws a frame's labels in the schema's colour, with the count and the lowest score in words", async () => {
    progress = "pre_labeled";
    annotated = true;
    modelBox = true;
    labelFacts = { 0: { annotation_count: 1, min_confidence: 0.34, unscored_model_count: 2 } };
    await open();
    await openReviewByKey();

    const tile = screen.getByTestId(`review-${ASSET}`);
    const shape = await within(tile).findByTestId("preview-shape-55555555-5555-4555-8555-555555555555");
    expect(shape.innerHTML).toContain("#3355ff");
    const overlay = within(tile).getByTestId("preview-overlay");
    expect(overlay.getAttribute("aria-hidden")).toBe("true");
    expect(overlay.parentElement?.style.aspectRatio).toBe("640 / 480");
    expect(tile.textContent).toContain("1 label");
    expect(facts(ASSET)).toBe("lowest 34% · 2 unscored");
  });

  it("asks for labels only on a tile in reach that has some, and not again once it has left", async () => {
    progress = "pre_labeled";
    assetCount = 4;
    labelFacts = { 1: { annotation_count: 1 }, 2: { annotation_count: 1 } };
    const view = stubIntersection();
    await open();
    annotationReads.length = 0;
    await openReviewByKey();
    expect([...view.roots]).toEqual([screen.getByTestId("review-grid").parentElement]);
    expect(annotationReads).toEqual([]);

    view.scroll(assetId(1), true);
    view.scroll(assetId(3), true);
    await waitFor(() => expect(annotationReads).toEqual([assetId(1)]));

    // A settled frame invalidates every read of the job; a tile out of reach stays quiet.
    view.scroll(assetId(1), false);
    progressAnswer = { asset_id: assetId(3), job_id: JOB, progress: "annotated" };
    annotationReads.length = 0;
    await userEvent.click(within(screen.getByTestId(`review-${assetId(3)}`)).getByTestId("review-confirm"));
    await waitFor(() => expect(annotationReads).toContain(ASSET));
    expect(annotationReads).not.toContain(assetId(1));
    expect(annotationReads).not.toContain(assetId(2));
    expect(annotationReads).not.toContain(assetId(3));
  });

  it("says how many labels it does not draw", async () => {
    progress = "pre_labeled";
    annotated = true;
    tagClasses = ["night"];
    taggedNames = ["night"];
    labelFacts = { 0: { annotation_count: 2 } };
    await open();
    await openReviewByKey();
    await waitFor(() => expect(facts(ASSET)).toBe("1 not drawn, open to check"));
  });

  it("says when labels could not be loaded, and leaves Confirm to the wire", async () => {
    progressByIndex = ["pre_labeled", "pre_labeled", "review_pending"];
    assetCount = 3;
    labelFacts = { 1: { annotation_count: 3, min_confidence: 0.5 }, 2: { annotation_count: 1 } };
    failingAnnotations = [assetId(1)];
    await open();
    await openReviewByKey();

    await waitFor(() => expect(facts(assetId(1))).toContain("Labels could not be loaded, open to check"));
    const failed = within(screen.getByTestId(`review-${assetId(1)}`));
    expect(failed.queryByTestId("preview-overlay")).toBeNull();
    expect(within(screen.getByTestId(`review-${assetId(2)}`)).queryByTestId("review-confirm")).toBeNull();
    await userEvent.click(failed.getByTestId("review-confirm"));
    await waitFor(() => expect(sent.some((one) => one.path.endsWith(`/assets/${assetId(1)}/progress`))).toBe(true));
  });
});

describe("the frame's state, in prose", () => {

  it("takes its colour from the shared vocabulary, and skipped is not an error (#391)", async () => {
    // This dot kept a third private colour map: `skipped` was `destructive`, so
    // a frame somebody had deliberately passed over was drawn in the colour this
    // product uses for a failure. Skipping is a settled decision; it is neutral.
    progress = "skipped";
    await open();
    await openInfo();

    const state = screen.getByTestId("asset-progress");
    expect(state.textContent).toContain("skipped");
    expect(state.getAttribute("data-tone")).toBe("neutral");
    expect(state.innerHTML).not.toContain("destructive");
  });

  it("draws an accepted frame with the success token the gallery uses (#391)", async () => {
    progress = "accepted";
    await open();
    await openInfo();

    const state = screen.getByTestId("asset-progress");
    expect(state.textContent).toContain("accepted");
    expect(state.getAttribute("data-tone")).toBe("success");
    expect(state.innerHTML).toContain(TONE_FILL.success);
  });

  it("draws a frame awaiting review with the warning token (#391)", async () => {
    progress = "review_pending";
    await open();
    await openInfo();

    const state = screen.getByTestId("asset-progress");
    // `PROGRESS_LABEL`'s wording, not the wire's `review_pending`.
    expect(state.textContent).toContain("in review");
    expect(state.getAttribute("data-tone")).toBe("warning");
    expect(state.innerHTML).toContain(TONE_BORDER.warning);
  });

  it("says how many labels a model wrote, beside the word", async () => {
    progress = "pre_labeled";
    annotated = true;
    modelBox = true;
    await open();
    await openInfo();

    const said = await screen.findByTestId("from-model");
    expect(said.textContent).toBe("1 from the model");
    expect(screen.getByTestId("frame-info").contains(said)).toBe(true);
  });

  it("says nothing about a model on a frame a person labelled", async () => {
    annotated = true;
    progress = "annotated";
    await open();

    await screen.findByTestId("object-menu-0");
    await openInfo();
    expect(screen.queryByTestId("from-model")).toBeNull();
  });

  it("sits in the info card's first line, above the frame's hash, and claims no save on a frame only looked at (#1063)", async () => {
    // Where the frame stands is a fact about the picture, so it rides the frame's
    // info card with the hash; whether the work is stored is a fact about the session,
    // and a frame that has only been looked at has had no save to report — the
    // header's pill is mounted but idle, and says nothing.
    await open();
    await openInfo();

    const info = screen.getByTestId("frame-info");
    const state = screen.getByTestId("asset-progress");
    // The first line names the frame and its state; the hash is in the body below.
    expect(state.parentElement?.textContent).toMatch(/^Frame 1 of 1/);
    expect(info.contains(screen.getByTestId("asset-identity"))).toBe(true);
    expect(state.parentElement?.contains(screen.getByTestId("asset-identity"))).toBe(false);
    expect(screen.getByTestId("canvas-stage").contains(state)).toBe(true);
    expect(state.parentElement?.textContent).not.toMatch(/saved/i);
    const save = screen.getByTestId("save-state");
    expect(save.getAttribute("data-state")).toBe("idle");
    expect(save.getAttribute("aria-hidden")).toBe("true");
    // Nothing for a screen reader either: the status's own text is empty.
    expect(save.querySelector(".sr-only")?.textContent).toBe("");
  });
});

describe("the frame's information card", () => {

  it("opens on a press of the ⓘ, saying which frame, its state and its hash, and closes on a second press", async () => {
    progress = "annotated";
    assetCount = 3;
    await open();
    const trigger = screen.getByTestId("frame-info-trigger");
    expect(screen.getByTestId("canvas-stage").contains(trigger)).toBe(true);
    expect(trigger.getAttribute("aria-label")).toBe("Frame information");
    expect(trigger.getAttribute("aria-expanded")).toBe("false");
    expect(trigger.getAttribute("aria-keyshortcuts")).toBe("I");
    expect(screen.getByTestId("frame-info").querySelector("[inert]")).not.toBeNull();
    expect(screen.getByTestId("asset-identity").closest("[inert]")).not.toBeNull();

    const card = await openInfo();
    expect(trigger.getAttribute("aria-controls")).not.toBeNull();
    expect(screen.getByTestId("asset-progress").parentElement?.textContent).toMatch(/^Frame 1 of 3\s*·\s*annotated/i);
    expect(screen.getByTestId("asset-identity").closest("[inert]")).toBeNull();
    expect(screen.getByTestId("asset-identity").textContent).toBe("abcdef00");
    expect(within(card).getByTestId("frame-info-copy")).toBeDefined();

    await userEvent.click(trigger);
    expect(trigger.getAttribute("aria-expanded")).toBe("false");
    expect(screen.getByTestId("asset-identity").closest("[inert]")).not.toBeNull();
  });

  it("stays open across a step to another frame, and then describes that frame", async () => {
    // The workspace remounts per frame; the card's state lives above it.
    assetCount = 2;
    await open();
    const page = (): HTMLElement => screen.getByTestId("annotation-page");
    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("i");
    expect(screen.getByTestId("frame-info-trigger").getAttribute("aria-expanded")).toBe("true");

    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("{ArrowRight}");
    await waitFor(() => expect(page().getAttribute("data-asset")).toBe(assetId(1)));
    expect(screen.getByTestId("frame-info-trigger").getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByTestId("asset-progress").parentElement?.textContent).toMatch(/^Frame 2 of 2/);
  });

  it("toggles on I from the canvas, and closes on Escape or a press outside it", async () => {
    await open();
    const trigger = screen.getByTestId("frame-info-trigger");
    screen.getByTestId("annotator-root").focus();

    await userEvent.keyboard("i");
    expect(trigger.getAttribute("aria-expanded")).toBe("true");
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(trigger.getAttribute("aria-expanded")).toBe("false"));

    await userEvent.keyboard("i");
    expect(trigger.getAttribute("aria-expanded")).toBe("true");
    await userEvent.keyboard("i");
    expect(trigger.getAttribute("aria-expanded")).toBe("false");
    await openInfo();

    fireEvent.pointerDown(screen.getByTestId("annotator-panel"));
    await waitFor(() => expect(screen.getByTestId("frame-info-trigger").getAttribute("aria-expanded")).toBe("false"));
  });

  it("names the schema version the batch is pinned to, and says when the project's active one is newer", async () => {
    await open();
    await openInfo();
    const footer = await screen.findByTestId("frame-info-schema");
    expect(footer.textContent).toBe("v1pinned");
    expect(footer.getAttribute("data-behind")).toBe("false");
    cleanup();

    activeSchemaVersion = 2;
    await open();
    await openInfo();
    await waitFor(() => expect(screen.getByTestId("frame-info-schema").getAttribute("data-behind")).toBe("true"));
    expect(screen.getByTestId("frame-info-schema").textContent).toContain("v2 is active");
  });

  it("rounds the time in the video to the tenth, carrying into the second", async () => {
    frameTimestamp = 19.98;
    await open();

    expect((await openInfo()).textContent).toContain("0:20.0");
  });

  it("names the scan, on a scan", async () => {
    modality = "point_cloud";
    await open();

    expect(screen.getByTestId("frame-info-trigger").getAttribute("aria-label")).toBe("Scan information");
    await openInfo();
    expect(screen.getByTestId("asset-progress").parentElement?.textContent).toMatch(/^Scan 1 of 1/);
  });
});

describe("the frame's tags, on the stage", () => {
  const TAGS = ["daytime", "raining", "highway", "tunnel", "night", "snow"];

  it("says nothing at all when the schema declares no tag class", async () => {
    await open();
    await screen.findByTestId("frame-info");
    expect(screen.queryByTestId("frame-tags")).toBeNull();
  });

  it("says No tags, quietly, beside the ⓘ when the schema has tag classes and the frame none", async () => {
    tagClasses = TAGS;
    await open();
    const row = await screen.findByTestId("frame-tags");
    expect(screen.getByTestId("canvas-stage").contains(row)).toBe(true);
    expect(screen.getByTestId("frame-tags-empty").textContent).toBe("No tags");
    expect(row.getAttribute("aria-label")).toBe("Frame tags: none");
    expect(row.getAttribute("aria-haspopup")).toBe("dialog");
    expect(row.getAttribute("aria-expanded")).toBe("false");
    // Beside the ⓘ, not inside its card: the two are siblings of the same corner.
    expect(screen.getByTestId("frame-info").contains(row)).toBe(false);
  });

  it("names four and folds the rest into +n, in the schema's order", async () => {
    tagClasses = TAGS;
    taggedNames = ["snow", "tunnel", "daytime", "night", "highway", "raining"];
    await open();
    const row = await screen.findByTestId("frame-tags");
    await waitFor(() => expect(within(row).getByTestId("frame-tags-more")).toBeDefined());
    expect(within(row).getAllByTestId(/^frame-tag-chip-/).map((chip) => chip.textContent)).toEqual([
      "daytime",
      "raining",
      "highway",
      "tunnel",
    ]);
    expect(within(row).getByTestId("frame-tags-more").textContent).toBe("+2");
    // The whole list is still said to a screen reader.
    expect(row.getAttribute("aria-label")).toBe("Frame tags: daytime, raining, highway, tunnel, night, snow");
  });

  it("opens the tags popover under the row on a press, holding the real tags, and closes on a second press outside", async () => {
    tagClasses = TAGS;
    taggedNames = ["daytime"];
    await open();
    const row = await screen.findByTestId("frame-tags");
    await userEvent.click(row);

    const popover = await screen.findByTestId("tags-popover");
    expect(popover.getAttribute("aria-label")).toBe("Frame tags");
    expect(within(popover).getByTestId("tag-region")).toBeDefined();
    expect(row.getAttribute("aria-expanded")).toBe("true");
    // Under the row, a hair below it: a fixed position set from the row's own box.
    expect(popover.style.top).not.toBe("");
    expect(popover.style.left).not.toBe("");

    fireEvent.pointerDown(popover.previousElementSibling as HTMLElement);
    await waitFor(() => expect(screen.queryByTestId("tags-popover")).toBeNull());
    expect(row.getAttribute("aria-expanded")).toBe("false");
  });

  it("opens the same popover from the rail's button and the T key, and the row lights while it is open", async () => {
    tagClasses = TAGS;
    await open();
    const row = await screen.findByTestId("frame-tags");

    await userEvent.click(await screen.findByTestId("tool-tags"));
    expect(await screen.findByTestId("tags-popover")).toBeDefined();
    expect(row.getAttribute("aria-expanded")).toBe("true");
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByTestId("tags-popover")).toBeNull());

    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("t");
    expect(await screen.findByTestId("tags-popover")).toBeDefined();
    expect(row.getAttribute("aria-expanded")).toBe("true");
  });

  it("follows a tag as it is toggled in the popover, live", async () => {
    tagClasses = TAGS;
    await open();
    const row = await screen.findByTestId("frame-tags");
    await userEvent.click(row);
    const popover = await screen.findByTestId("tags-popover");

    await userEvent.click(within(popover).getByTestId("tag-chip-night"));
    expect(within(row).getByTestId("frame-tag-chip-night")).toBeDefined();
    expect(within(row).queryByTestId("frame-tags-empty")).toBeNull();

    await userEvent.click(within(popover).getByTestId("tag-chip-snow"));
    expect(within(row).getAllByTestId(/^frame-tag-chip-/).map((chip) => chip.textContent)).toEqual(["night", "snow"]);

    await userEvent.click(within(popover).getByTestId("tag-chip-night"));
    await userEvent.click(within(popover).getByTestId("tag-chip-snow"));
    expect(within(row).getByTestId("frame-tags-empty")).toBeDefined();
  });

  it("is still shown on a frame that cannot be written, and the popover's chips are disabled", async () => {
    closedBatch = true;
    tagClasses = TAGS;
    taggedNames = ["tunnel"];
    await open();
    const row = await screen.findByTestId("frame-tags");
    await waitFor(() => expect(within(row).getByTestId("frame-tag-chip-tunnel")).toBeDefined());

    await userEvent.click(row);
    const popover = await screen.findByTestId("tags-popover");
    expect(within(popover).getByTestId("tag-chip-night")).toHaveProperty("disabled", true);
    await userEvent.click(within(popover).getByTestId("tag-chip-night"));
    expect(within(row).queryByTestId("frame-tag-chip-night")).toBeNull();
  });

  it("fades out and leaves the tab order while the ⓘ card is open over it", async () => {
    tagClasses = TAGS;
    await open();
    const row = await screen.findByTestId("frame-tags");
    const wrapper = row.parentElement as HTMLElement;
    expect(wrapper.hasAttribute("inert")).toBe(false);
    expect(wrapper.getAttribute("data-hidden")).toBe("false");

    await openInfo();
    expect(wrapper.hasAttribute("inert")).toBe(true);
    expect(wrapper.getAttribute("data-hidden")).toBe("true");
  });
});

describe("undo and redo at the context bar's end", () => {
  it("start disabled with a reason, because an opened frame has no history", async () => {
    await open();

    expect(screen.getByTestId("tool-undo").getAttribute("aria-disabled")).toBe("true");
    expect(screen.getByTestId("tool-undo").getAttribute("aria-label")).toBe("Nothing to undo");
    expect(screen.getByTestId("tool-redo").getAttribute("aria-disabled")).toBe("true");
    expect(screen.getByTestId("tool-redo").getAttribute("aria-label")).toBe("Nothing to redo");
  });

});

describe("principle 10 — no exit loses work", () => {
  // **The ordering claim is not made here**, and the reason is worth stating: a
  // save only happens over a *dirty* document, and making one dirty means
  // drawing — which needs a canvas with a real size, and jsdom's
  // `getBoundingClientRect` returns all zeros, which is what keeps canvas claims
  // out of component tests. A test that clicked Back over a clean
  // document and watched the navigation happen would pass with the guard
  // deleted, which is a description rather than a test.
  //
  // So the save-first ordering is proved in `e2e/annotate.spec.ts`, in a real
  // browser, against the request log. What these two assert is the half jsdom
  // *can* see: that both exits are wired at all.
  it("routes the back arrow at the gallery", async () => {
    const onOpenGallery = vi.fn();
    await open(onOpenGallery);

    await userEvent.click(screen.getByTestId("back"));

    await waitFor(() => expect(onOpenGallery).toHaveBeenCalled());
  });

  it("keeps the grid button inside the editor (#390)", async () => {
    // It used to call `onOpenGallery` — the arrow's own exit — so the only way to
    // look at your own frames was to stop looking at the one you were on. The
    // overlay's own claims live in `frameGallery.test.tsx`; what belongs here is
    // that the two controls on this bar no longer share a destination.
    const onOpenGallery = vi.fn();
    await open(onOpenGallery);

    await userEvent.click(screen.getByTestId("open-gallery"));

    expect(await screen.findByTestId("frame-gallery")).not.toBeNull();
    expect(onOpenGallery).not.toHaveBeenCalled();
  });

});

describe("the review_pending read-only notice names its remedy", () => {
  it("names Return to annotator on the banner while the batch is open", async () => {
    progress = "review_pending";
    assetCount = 2;
    await open();

    // `settledBecause` for `review_pending`, read off the general read-only
    // banner — the same surface `accepted` and `unannotated`-elsewhere use, and
    // the one `skipped` alone is exempted from.
    const said = screen.getByTestId("readonly-banner");
    expect(said.textContent).toMatch(/return it to the annotator/i);

    // The control the sentence names is real — on the frame's tile in the job's
    // review now, gated on the same wire declaration.
    const tile = await reviewTile(ASSET, "attention");
    expect(tile.getByTestId("review-return_to_annotator").textContent).toMatch(/return to annotator/i);
  });

  it("withholds the sentence once the batch is closed, and the control with it", async () => {
    // `return_to_annotator` is withheld by the wire once the batch stops being
    // `in_annotation` — `assetActions` answers `[]` for every progress there —
    // so the closed-batch sentence takes over rather than naming a move that
    // no longer exists.
    progress = "review_pending";
    closedBatch = true;
    assetCount = 2;
    await open();

    const said = screen.getByTestId("readonly-banner");
    expect(said.textContent).not.toMatch(/return it to the annotator/i);
    expect(said.textContent).toContain("Viewing only");

    const tile = await reviewTile(ASSET, "attention");
    expect(tile.queryByTestId("review-return_to_annotator")).toBeNull();
    expect(tile.queryByTestId("review-accept")).toBeNull();
  });

});

describe("a pre_labeled frame opens editable, not viewed", () => {

  it("renders no read-only banner, offers the classes region and leaves the delete control live", async () => {
    // Asserted on the property rather than by clicking and reading nothing
    // back — a disabled button silently no-ops a click.
    progress = "pre_labeled";
    annotated = true;
    await open();
    expect(screen.queryByTestId("readonly-banner")).toBeNull();
    expect(screen.getByTestId("class-region")).toBeDefined();

    // The row's delete lives in its ⋯ menu, and on an editable frame it is there and live.
    await openRowMenu(userEvent, 0);
    expect(screen.getByTestId("object-delete-0").getAttribute("aria-disabled")).toBeNull();
  });

  it("excluding a model's unjudged guess from the review settles the frame skipped and never confirms it", async () => {
    // Skip left the editor with the island; the review's tile is where a frame is
    // excluded now, and the move is the same `skip` — so the guard it carries is
    // the same: a guess nobody judged is never settled as annotated on the way.
    progress = "pre_labeled";
    annotated = true;
    modelBox = true;
    assetCount = 2;
    await open();
    await openReviewByKey();

    await userEvent.click(within(screen.getByTestId(`review-${ASSET}`)).getByTestId("review-skip"));

    await waitFor(() =>
      expect(sent.some((request) => request.path.endsWith("/progress"))).toBe(true),
    );
    const moves = sent.filter((request) => request.path.endsWith("/progress"));
    expect(moves).toHaveLength(1);
    expect(moves[0].body).toContain("skipped");
    expect(moves[0].body).not.toContain("annotated");
    // A move on a tile is not a step: the frame on screen is still this one.
    expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(ASSET);
  });

});

describe("the job's progress, the one place it is shown", () => {
  it("counts settled frames the way the product does, never `n / m annotated`", async () => {
    // Settled is `SETTLED_PROGRESS` — annotated, skipped, accepted — so it is the
    // total less `outstandingWork`. 1 + 1 + 1 of 6 here.
    jobCounts = { unannotated: 1, pre_labeled: 1, annotated: 1, skipped: 1, review_pending: 1, accepted: 1, total: 6 };
    await open();

    const readout = await screen.findByTestId("job-progress");
    await waitFor(() => expect(readout.getAttribute("data-settled")).toBe("3"));
    // The pill's text is `3/6 settled` (the spaces are margins; the word is hidden
    // by container query on a narrow header, not removed).
    expect(readout.textContent).toBe("3/6 settled");
    expect(readout.getAttribute("aria-label")).toBe("3 of 6 frames settled");
    expect(document.querySelector("header")?.contains(readout)).toBe(true);
    // The old readout is gone everywhere, not moved.
    expect(document.body.textContent).not.toMatch(/\d+ \/ \d+ annotated/);
    expect(screen.getAllByTestId("job-progress")).toHaveLength(1);
    expect(readout.getAttribute("role")).toBe("img");
  });

});

describe("the save state", () => {
  it("is mounted on arrival but idle and hidden, and a live status with no tooltip once there is work", async () => {
    // Always in the DOM, so the header never changes width when the first edit
    // lands; while there is nothing to say it is invisible and out of the
    // accessibility tree, because `All saved` would claim a save a frame only
    // looked at never had.
    annotated = true;
    progress = "annotated";
    await open();
    const idle = screen.getByTestId("save-state");
    expect(idle.getAttribute("data-state")).toBe("idle");
    expect(idle.getAttribute("aria-hidden")).toBe("true");
    expect(idle.classList.contains("opacity-0")).toBe(true);

    await deleteRow(userEvent, 0);

    const state = screen.getByTestId("save-state");
    expect(document.querySelector("header")?.contains(state)).toBe(true);
    expect(state.getAttribute("role")).toBe("status");
    expect(state.getAttribute("data-state")).toBe("edited");
    expect(state.getAttribute("aria-hidden")).toBeNull();
    expect(state.classList.contains("opacity-0")).toBe(false);
    await userEvent.hover(state);
    expect(screen.queryByRole("tooltip")).toBeNull();
  });

});

describe("hiding every object from the rail", () => {
  it("drives the same hidden set the panel reads, all hidden and back", async () => {
    annotated = true;
    progress = "annotated";
    await open();
    await screen.findByTestId("object-menu-0");

    const toggle = screen.getByTestId("tool-visibility");
    expect(toggle.getAttribute("aria-pressed")).toBe("false");
    await userEvent.click(toggle);

    expect(screen.getByTestId("tool-visibility").getAttribute("aria-pressed")).toBe("true");
    // The panel's rows read the same set — the rail is the one hide-all there is.
    expect(screen.getByTestId("object-row-0").dataset["hidden"]).toBe("true");
    expect(screen.queryByTestId("toggle-all-visibility")).toBeNull();

    await userEvent.click(screen.getByTestId("tool-visibility"));
    expect(screen.getByTestId("object-row-0").dataset["hidden"]).toBe("false");
  });

  it("is withheld, with its reason, on a frame with nothing on it", async () => {
    await open(() => {});

    const toggle = screen.getByTestId("tool-visibility");
    expect(toggle.getAttribute("aria-disabled")).toBe("true");
    expect(toggle.getAttribute("aria-label")).toBe("No objects to hide");
    // A class is added from the panel, not from the rail.
    await userEvent.click(screen.getByTestId("class-add"));
    expect(await screen.findByTestId("add-class-dialog")).toBeDefined();
  });

});

describe("closing the shortcuts dialog (#2158)", () => {
  const openers = {
    "?": async (view: HTMLElement) => {
      fireEvent.keyDown(view, { key: "?", shiftKey: true });
    },
    "the Shortcuts button": async () => {
      await userEvent.click(within(screen.getByRole("navigation", { name: "Tools" })).getByRole("button", { name: /^Shortcuts/ }));
    },
  };
  const closers = {
    Escape: () => userEvent.keyboard("{Escape}"),
    "?": () => userEvent.keyboard("?"),
    "the close button": () => userEvent.click(within(screen.getByTestId("shortcut-sheet")).getByRole("button", { name: "Close" })),
  };
  const cases = Object.keys(openers).flatMap((by) =>
    Object.keys(closers).map((closing) => [by as keyof typeof openers, closing as keyof typeof closers] as const),
  );

  async function closedFocus(view: () => Promise<HTMLElement>, by: keyof typeof openers, closing: keyof typeof closers): Promise<void> {
    await open();
    const target = await view();
    target.focus();
    await openers[by](target);
    await screen.findByTestId("shortcut-sheet");
    await closers[closing]();
    await waitFor(() => expect(screen.queryByTestId("shortcut-sheet")).toBeNull());
    await waitFor(() => expect(document.activeElement).toBe(target));
  }

  it.each(cases)("opened by %s and closed by %s, hands the keyboard back to the canvas", async (by, closing) => {
    await closedFocus(() => screen.findByRole("application", { name: "Annotation canvas" }), by, closing);
  });

  it.each(cases)("on a scan, opened by %s and closed by %s, hands the keyboard back to the view", async (by, closing) => {
    modality = "point_cloud";
    await closedFocus(() => screen.findByTestId("perspective-gl"), by, closing);
  });
});

describe("a scan's page carries no 2D chrome and names scans (#1113)", () => {
  beforeEach(() => {
    modality = "point_cloud";
  });

  it("gives a scan the rail and the tool bar — the tool in hand, its hint, the same far end — and no 2D chrome", async () => {
    await open();
    const bar = screen.getByTestId("tool-options");
    expect(bar.getAttribute("role")).toBe("toolbar");
    expect(bar.contains(screen.getByTestId("context-end"))).toBe(true);
    expect((await within(bar).findByTestId("active-tool")).textContent).toBe("Orbit");
    const rail = screen.getByRole("navigation", { name: "Tools" });
    expect(within(rail).getByTestId("tool-orbit").getAttribute("aria-pressed")).toBe("true");
    // The scan's zoom and display menu are the pill's end, where a picture's zoom is.
    expect(within(screen.getByTestId("frame-dock")).getByTestId("stage-controls-slot")).toBeDefined();
    expect(screen.queryByTestId("canvas-hint")).toBeNull();
    expect(screen.queryByTestId("object-total")).toBeNull();
    expect(screen.getByTestId("annotation-page").textContent).not.toContain("picks a class");
  });

  it("opens the scan editor's own shortcut list on ?, row for row its binding table", async () => {
    // The ⋯ menu that also opened it left the header; the key is the way in.
    await open();
    expect(screen.queryByTestId("menu-shortcuts")).toBeNull();
    fireEvent.keyDown(await screen.findByTestId("perspective-gl"), { key: "?", shiftKey: true });
    const sheet = await screen.findByTestId("shortcut-sheet");
    expect(sheet.getAttribute("data-sheet")).toBe("scan");
    const chords = [...within(sheet).getByTestId("shortcut-rows").querySelectorAll("tr")].map((row) =>
      row.getAttribute("data-chord"),
    );
    expect(chords).toEqual(SCAN_KEY_BINDINGS.map((binding) => binding.chord));
    expect(sheet.textContent).not.toMatch(/frame|class to draw/i);
    fireEvent.keyDown(sheet, { key: "?" });
    await waitFor(() => expect(screen.queryByTestId("shortcut-sheet")).toBeNull());
  });

  it("names scans in the stepper, the landmarks and the job's progress", async () => {
    assetCount = 2;
    jobCounts = { unannotated: 2, pre_labeled: 0, annotated: 0, skipped: 0, review_pending: 0, accepted: 0, total: 2 };
    await open();
    expect(screen.getByTestId("prev-asset").getAttribute("aria-label")).toBe("This is the first scan");
    expect(screen.getByTestId("next-asset").getAttribute("aria-label")).toBe("Following scan");
    expect(screen.getByTestId("asset-position").textContent).toBe("Scan 1 of 2");
    expect(screen.getByTestId("open-gallery").getAttribute("aria-label")).toBe("Show the job's scans");
    expect(within(screen.getByTestId("frame-dock")).getByRole("group", { name: "Scan navigation" })).toBeDefined();
    // A scan's view zooms itself, so its pill carries no zoom.
    expect(within(screen.getByTestId("frame-dock")).queryByTestId("zoom-widget")).toBeNull();
    expect(screen.getByRole("complementary", { name: "Scan" })).toBeDefined();
    const readout = await screen.findByTestId("job-progress");
    await waitFor(() => expect(readout.getAttribute("aria-label")).toBe("0 of 2 scans settled"));
    await userEvent.hover(screen.getByTestId("open-gallery"));
    expect((await screen.findAllByText("All scans")).length).toBeGreaterThan(0);
  });

  it("opens and closes the gallery on G, handing the keyboard back to the view (#2220)", async () => {
    await open();
    const view = await screen.findByTestId("perspective-gl");
    view.focus();
    await userEvent.keyboard("g");
    await screen.findByTestId("frame-gallery");
    await userEvent.keyboard("g");
    await waitFor(() => expect(screen.queryByTestId("frame-gallery")).toBeNull());
    expect(document.activeElement).toBe(view);
  });

  it.each([
    ["point_cloud", "next-asset", "Following scan"],
    ["point_cloud", "open-gallery", "All scansG"],
    ["image", "next-asset", "Following frame→"],
    ["image", "open-gallery", "All framesG"],
  ] as const)("on a job of %s, the tooltip of %s reads %s", async (kind, button, words) => {
    modality = kind;
    assetCount = 2;
    await open();
    await userEvent.hover(screen.getByTestId(button));
    expect((await screen.findByRole("tooltip")).textContent).toBe(words);
  });

  it("shows no arrow key on the way back to the previous scan (#2220)", async () => {
    assetCount = 2;
    await open();
    await userEvent.click(screen.getByTestId("next-asset"));
    await waitFor(() => expect(screen.getByTestId("asset-position").textContent).toBe("Scan 2 of 2"));
    await userEvent.hover(screen.getByTestId("prev-asset"));
    expect((await screen.findByRole("tooltip")).textContent).toBe("Previous scan");
  });

  it("says why Finish job is withheld in scans, from the review where it lives", async () => {
    jobCounts = { unannotated: 1, pre_labeled: 0, annotated: 0, skipped: 0, review_pending: 0, accepted: 0, total: 1 };
    await open();
    await openReview();
    await userEvent.hover(screen.getByTestId("finish-job"));
    expect(
      (await screen.findAllByText("1 scan still needs a decision — label, confirm or exclude it to finish the job.")).length,
    ).toBeGreaterThan(0);
  });

  it("calls a skipped scan a scan, in its notice, and names Include again", async () => {
    progress = "skipped";
    await open();
    const notice = screen.getByTestId("skipped-notice");
    expect(notice.textContent).toContain("This scan is excluded");
    expect(within(notice).getByTestId("unskip").textContent).toBe("Include again");
  });
});

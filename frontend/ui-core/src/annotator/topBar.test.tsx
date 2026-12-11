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

import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useImperativeHandle, useRef, type JSX, type ReactNode, type RefObject } from "react";

import { SCAN_KEY_BINDINGS } from "@visionset/annotator";
import type { PointCloudView } from "@visionset/annotator/react";
import { AnnotationPage } from "./AnnotationPage";
import { TooltipProvider } from "@robomous/ui-core";
import { TONE_BORDER, TONE_FILL } from "../screens/batchState";
import { renderWithData } from "../testing/dataHarness";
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

/**
 * What every frame's `withheld_actions` names — the kernel's refusal for a move
 * a frame would otherwise offer. Empty by default, which is most frames.
 */
let withheldActions: { code: string; actions: string[] }[] = [];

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
      state: "in_progress",
      asset_count: 1,
      allowed_actions: jobActions("in_progress", {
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
      frame_index: null,
      frame_timestamp: null,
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
  assetCount = 1;
  annotated = false;
  modelBox = false;
  closedBatch = false;
  modality = "image";
  tagClasses = [];
  taggedNames = [];
  withheldActions = [];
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
      return new Response(JSON.stringify({}), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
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
  it("arms a class from the panel and marks the row", async () => {
    await open();
    // Nothing armed on arrival — `activeClass` is null until somebody picks,
    // which is `toolFor`'s answer too. There is no "Select" row: leaving drawing
    // mode is the tool strip's `V`, and a second door to it would be a second
    // rule about what "no drawing class" means.
    expect(screen.getByTestId("class-row-vehicle").getAttribute("data-selected")).toBeNull();

    await userEvent.click(screen.getByTestId("class-row-vehicle-name"));

    expect(screen.getByTestId("class-row-vehicle").getAttribute("data-selected")).toBe("true");
  });

  it("shows the digit each class answers to, in schema order", async () => {
    // The badge is on the row so the mapping is read rather than memorised, and
    // it comes from `hotkeyForClass` — the same derivation the input layer binds
    // — so the row and the keyboard cannot disagree.
    await open();

    expect(screen.getByTestId("class-row-vehicle").textContent).toContain("1");
    expect(screen.getByTestId("class-row-lane-area").textContent).toContain("2");
  });

  it("does not remap the digits when the list is filtered", async () => {
    // The whole reason the hotkeys are stated in schema order: a digit whose
    // meaning depended on what was typed in a filter box would be a keystroke
    // nobody could predict.
    await open();
    await userEvent.type(screen.getByTestId("class-filter"), "lane");

    expect(screen.queryByTestId("class-row-vehicle")).toBeNull();
    expect(screen.getByTestId("class-row-lane-area").textContent).toContain("2");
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

  it("takes the first match on Enter, so typeahead still arms a class", async () => {
    await open();
    await userEvent.type(screen.getByTestId("class-filter"), "lane{Enter}");

    expect(screen.getByTestId("class-row-lane-area").getAttribute("data-selected")).toBe("true");
  });

  it("offers to create the class nobody declared, once something is typed", async () => {
    await open(() => {});
    await userEvent.type(screen.getByTestId("class-filter"), "pedestrian");

    await userEvent.click(screen.getByTestId("class-create"));

    expect(screen.getByTestId("add-class-dialog")).toBeDefined();
  });

  it("does not offer to create a class the schema already has", async () => {
    // Otherwise the row sits under an exact match and one stray Enter publishes a
    // schema version for a class that is right there.
    await open(() => {});
    await userEvent.type(screen.getByTestId("class-filter"), "vehicle");

    expect(screen.queryByTestId("class-create")).toBeNull();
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
  it("offers no review move outside the job's review: the header has none, and no menu holds one", async () => {
    // Submit for review, Accept and Return to annotator left the header and its
    // ⋯ menu for the review's tiles, where frames are settled side by side.
    for (const state of PROGRESS_STATES) {
      progress = state;
      const view = renderWithData(mount(<AnnotationPage jobId={JOB} />));
      await screen.findByTestId("annotation-page");
      for (const gone of ["submit-for-review", "accept", "return-to-annotator", "more-actions", "menu-shortcuts", "pinned-schema"]) {
        expect(screen.queryByTestId(gone), `${state}: ${gone}`).toBeNull();
      }
      view.unmount();
    }
  });

  it("puts Confirm labels at the context bar's far end, not on the header or the frame's info", async () => {
    // It sits where the tool's options are, ahead of the command log's two steps:
    // keeping what is on screen is a move on the frame as a whole.
    progress = "pre_labeled";
    annotated = true;
    modelBox = true;
    await open();

    const confirm = screen.getByTestId("confirm");
    expect(screen.getByTestId("context-end").contains(confirm)).toBe(true);
    expect(screen.getByTestId("tool-options").contains(confirm)).toBe(true);
    expect(screen.getByTestId("frame-info").contains(confirm)).toBe(false);
    expect(document.querySelector("header")?.contains(confirm)).toBe(false);
    expect(confirm.textContent).toMatch(/confirm labels/i);
    // The model's label count rides the button, so it is read where it is decided.
    await waitFor(() => expect(confirm.textContent).toBe("Confirm labels1"));
  });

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
  });

  it("sits right of the picture: the panel comes after the stage in the page, 256px wide, with its border on the left", async () => {
    // Reading order is tools, picture, panel.
    await open();

    const panel = document.querySelector<HTMLElement>('aside[aria-label="Frame"]')!;
    const main = document.querySelector<HTMLElement>("main")!;
    expect(main.compareDocumentPosition(panel) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(panel.contains(main)).toBe(false);
    expect(panel.classList.contains("border-l")).toBe(true);
    expect(panel.classList.contains("border-r")).toBe(false);
    expect(panel.classList.contains("w-64")).toBe(true);
    expect(main.contains(screen.getByTestId("canvas-stage"))).toBe(true);
    // The panel is the two regions and nothing above them: the frame's controls
    // are the dock's, and the tracks and the tags are popovers.
    expect(screen.queryByTestId("dock-head")).toBeNull();
    expect(panel.firstElementChild).toBe(screen.getByTestId("annotator-panel"));
    expect(panel.contains(screen.getByTestId("class-region"))).toBe(true);
    expect(panel.contains(screen.getByTestId("objects-region"))).toBe(true);
    expect(panel.querySelector('[data-testid="track-region"], [data-testid="tag-region"]')).toBeNull();
  });

  it("reads ‹, which frame, ›, the frames, then the zoom in the dock, in that order", async () => {
    assetCount = 2;
    await open();

    const dock = screen.getByTestId("frame-dock");
    const order = [...dock.querySelectorAll("[data-testid]")].map((node) => node.getAttribute("data-testid"));
    // No fullscreen here: jsdom has no Fullscreen API, and the control is absent, not disabled, without one.
    expect(order).toEqual(["prev-asset", "asset-position", "next-asset", "open-gallery", "zoom-widget", "zoom-out", "zoom-readout", "zoom-in", "fit"]);
  });

  it("goes to a frame by number from the position, and puts the position back on Escape", async () => {
    assetCount = 2;
    await open();

    await userEvent.click(screen.getByTestId("asset-position"));
    const field = screen.getByTestId("asset-position-field");
    expect(document.activeElement).toBe(field);
    await userEvent.keyboard("{Escape}");
    expect(screen.getByTestId("asset-position").textContent).toBe("Frame 1 of 2");
    expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(ASSET);

    await userEvent.click(screen.getByTestId("asset-position"));
    await userEvent.keyboard("{Backspace}2{Enter}");
    await waitFor(() => expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(assetId(1)));
    expect(screen.getByTestId("asset-position").textContent).toBe("Frame 2 of 2");
  });

  it("refuses a number the job does not have, and goes nowhere", async () => {
    assetCount = 2;
    await open();

    await userEvent.click(screen.getByTestId("asset-position"));
    await userEvent.keyboard("{Backspace}9{Enter}");
    expect(screen.getByTestId("asset-position-field").getAttribute("aria-invalid")).toBe("true");
    expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(ASSET);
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
    const order = [...end.querySelectorAll("button[data-testid]")].map((button) => button.getAttribute("data-testid"));
    expect(order).toEqual(["confirm", "open-review", "tool-undo", "tool-redo"]);
  });

  it("has no Next, no Skip, no island and no frame column left", async () => {
    // There is one forward control and it is the stepper's `›`; what Next and
    // Skip did between frames is the review's now.
    assetCount = 2;
    await open();

    for (const gone of ["save-and-next", "skip", "frame-island", "frame-navigation", "frame-moves", "stage-bottom-row"]) {
      expect(screen.queryByTestId(gone), gone).toBeNull();
    }
    expect(screen.getByTestId("next-asset")).toBeDefined();
    // The panel is the whole of the column.
    const aside = document.querySelector<HTMLElement>('aside[aria-label="Frame"]')!;
    expect(aside.querySelectorAll("[data-testid='annotator-panel']")).toHaveLength(1);
    expect(aside.contains(screen.getByTestId("class-filter"))).toBe(true);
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
    const next = screen.getByTestId("next-asset");
    expect(next.getAttribute("aria-disabled")).toBeNull();
    expect(next.getAttribute("aria-label")).toBe("Following frame");
    // The hash stays in the info card, a label and not a control.
    const identity = screen.getByTestId("asset-identity");
    expect(identity.tagName).toBe("SPAN");
    expect(identity.textContent).not.toContain("/");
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

  it("names its chord in the tooltip while the step is open", async () => {
    assetCount = 2;
    await open();

    await userEvent.hover(screen.getByTestId("next-asset"));

    expect((await screen.findAllByText("→")).length).toBeGreaterThan(0);
  });

  it("drops the chord where there is nowhere to go", async () => {
    // No chord on a step that cannot be taken: the first frame's `‹`.
    assetCount = 2;
    await open();

    await userEvent.hover(screen.getByTestId("prev-asset"));

    expect((await screen.findAllByText("This is the first frame")).length).toBeGreaterThan(0);
    expect(screen.queryByText("←")).toBeNull();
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

  it("drops undo and redo once the whole job is closed", async () => {
    closedBatch = true;
    assetCount = 2;
    await open();

    expect(screen.queryByTestId("tool-undo")).toBeNull();
    expect(screen.queryByTestId("tool-redo")).toBeNull();
  });

  it("keeps the way through the frames once the job is closed, and offers nothing to put a frame back", async () => {
    closedBatch = true;
    assetCount = 2;
    await open();

    expect(screen.queryByTestId("unskip")).toBeNull();
    expect(screen.getByTestId("open-gallery")).toBeDefined();
    expect(screen.getByTestId("prev-asset")).toBeDefined();
    expect(screen.getByTestId("next-asset")).toBeDefined();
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
  it("leaves no filled control on a frame that has somewhere to step to", async () => {
    assetCount = 2;
    await open();

    expect(filled()).toEqual([]);
  });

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

  it("steps on ›, whatever the frame carries — the save before it is the page's business", async () => {
    // It used to read `Save and next` over a frame with work on it. With autosave
    // the save is not the control's promise: it always happens first, and the
    // header says where the work is.
    for (const carries of [false, true]) {
      annotated = carries;
      assetCount = 2;
      progress = carries ? "annotated" : "unannotated";
      const view = renderWithData(mount(<AnnotationPage jobId={JOB} />));
      await screen.findByTestId("annotation-page");
      expect(screen.getByTestId("asset-position").textContent).toBe("Frame 1 of 2");

      await userEvent.click(screen.getByTestId("next-asset"));

      await waitFor(() =>
        expect(screen.getByTestId("annotation-page").getAttribute("data-asset"), `carries ${carries}`).toBe(assetId(1)),
      );
      view.unmount();
    }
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

  it("does not advance on ↵ while the panel's class filter owns the keyboard", async () => {
    // The guard that matters most, because the filter is one Enter away from the
    // canvas at all times: it lives outside the annotator's focus root, so the
    // press never reaches the binding table at all — it arms the first match
    // instead, which is `ClassRegion`'s own typeahead.
    assetCount = 2;
    await open();
    await userEvent.type(screen.getByTestId("class-filter"), "veh{Enter}");

    expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(ASSET);
  });

  it("does not step on → while the panel's class filter owns the keyboard", async () => {
    // The arrows are the filter's caret keys while it is typed in.
    assetCount = 2;
    await open();
    await userEvent.type(screen.getByTestId("class-filter"), "veh{ArrowRight}");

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
  it("opens from the context bar on the last frame, and from R on any frame", async () => {
    assetCount = 2;
    await open();
    expect(screen.queryByTestId("open-review")).toBeNull();
    expect(screen.queryByTestId("job-review")).toBeNull();

    await openReviewByKey();

    expect(screen.getByTestId("job-review")).toBeDefined();
  });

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
    await openReview();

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
    finish.focus();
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

  it("speaks singular for a single unresolved frame", async () => {
    assetCount = 1;
    jobSettled = false;
    jobCounts = { unannotated: 1, pre_labeled: 0, annotated: 3, skipped: 0, review_pending: 0, accepted: 0, total: 4 };
    await open();
    await waitFor(() => expect(screen.getByTestId("open-review").textContent).toBe("Review job1"));
    await openReview();

    await userEvent.hover(screen.getByTestId("finish-job"));
    expect(
      (await screen.findAllByText("1 frame still needs a decision — label, confirm or exclude it to finish the job.")).length,
    ).toBeGreaterThan(0);
  });

  it("carries no tooltip at all once it is live", async () => {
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
  });

  it("finishes the job from the dialog when it is live", async () => {
    assetCount = 1;
    jobSettled = true;
    progress = "annotated";
    await open();
    await openReview();

    await userEvent.click(screen.getByTestId("finish-job"));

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

/**
 * No filled control mid-job, and no Save button.
 *
 * `DESIGN.md`'s *one filled button per view* is a count and is tested as one.
 * Save and stay is gone: the page saves on its own, `mod+s` saves at once, and
 * the header says where the work is. The one fill left is Review job, on the
 * last frame.
 */
describe("one filled control, and nothing to press to save", () => {
  /** Any control still carrying the retired `success` variant. */
  function successVariantButtons(): HTMLElement[] {
    return [...document.querySelectorAll<HTMLElement>("button")].filter(
      (button) => button.getAttribute("data-variant") === "success",
    );
  }

  it("has no Save and stay, and no tooltip teaching its chord", async () => {
    assetCount = 2;
    await open();

    expect(screen.queryByTestId("save-and-stay")).toBeNull();
    expect(screen.queryByTestId("save-and-stay-shortcut")).toBeNull();
    expect(screen.queryByTestId("menu-save")).toBeNull();
    // Mid-job there is nothing to fill: stepping is the dock's, and quiet.
    expect(filled()).toEqual([]);
    expect(successVariantButtons()).toEqual([]);
  });

  it("keeps the review's tile moves outline, with Review job the one fill on the page", async () => {
    progress = "annotated";
    assetCount = 1;
    await open();
    expect(filled().map((button) => button.getAttribute("data-testid"))).toEqual(["open-review"]);

    const review = await openReview();
    await userEvent.click(within(review).getByTestId("review-filter-all"));
    const move = await within(review).findByTestId("review-submit_for_review");
    expect(move.classList.contains("bg-primary")).toBe(false);
    expect(move.classList.contains("border")).toBe(true);
  });
});

describe("the frame's state, in prose", () => {
  it("says the word beside the dot rather than keeping it in a tooltip", async () => {
    progress = "annotated";
    await open();
    await openInfo();

    const state = screen.getByTestId("asset-progress");
    expect(state.getAttribute("data-progress")).toBe("annotated");
    // `PROGRESS_LABEL`'s own wording, which is what makes the microtext read
    // `● annotated · Saved` rather than a second spelling of the six states.
    expect(state.textContent).toContain("annotated");
  });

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
  it("is only an ⓘ on the stage's corner until asked, with its facts inert", async () => {
    progress = "annotated";
    await open();

    const trigger = screen.getByTestId("frame-info-trigger");
    expect(screen.getByTestId("canvas-stage").contains(trigger)).toBe(true);
    expect(trigger.getAttribute("aria-label")).toBe("Frame information");
    expect(trigger.getAttribute("aria-expanded")).toBe("false");
    expect(trigger.getAttribute("aria-keyshortcuts")).toBe("I");
    expect(screen.getByTestId("frame-info").querySelector("[inert]")).not.toBeNull();
    expect(screen.getByTestId("asset-identity").closest("[inert]")).not.toBeNull();
  });

  it("opens on a press of the ⓘ, saying which frame, its state and its hash, and closes on a second press", async () => {
    progress = "annotated";
    assetCount = 3;
    await open();

    const card = await openInfo();
    const trigger = screen.getByTestId("frame-info-trigger");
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

  it("toggles on I from the canvas, and closes on Escape", async () => {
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
  });

  it("closes on a press outside it", async () => {
    await open();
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

  it("names the tags the frame has, with the class colour and the word", async () => {
    tagClasses = TAGS;
    taggedNames = ["daytime", "raining"];
    await open();
    const row = await screen.findByTestId("frame-tags");
    await waitFor(() => expect(within(row).getByTestId("frame-tag-chip-daytime")).toBeDefined());
    expect(within(row).getByTestId("frame-tag-chip-raining").textContent).toBe("raining");
    expect(within(row).queryByTestId("frame-tag-chip-highway")).toBeNull();
    expect(within(row).queryByTestId("frame-tags-empty")).toBeNull();
    expect(within(row).queryByTestId("frame-tags-more")).toBeNull();
    expect(row.getAttribute("aria-label")).toBe("Frame tags: daytime, raining");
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

  it("follow the command log the keyboard drives, because they read one store", async () => {
    await open();
    // Draw nothing; instead move the class, which is not a command — the point is
    // that a *non*-command leaves the history empty, so the buttons are honest.
    await userEvent.click(screen.getByTestId("class-row-vehicle-name"));

    expect(screen.getByTestId("tool-undo").getAttribute("aria-disabled")).toBe("true");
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

  it("has no Save button left on the bar", async () => {
    await open();

    expect(screen.queryByTestId("save")).toBeNull();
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

  it("sends review_pending → annotated when the tile's own control is pressed", async () => {
    progress = "review_pending";
    assetCount = 2;
    await open();

    const tile = await reviewTile(ASSET, "attention");
    await userEvent.click(tile.getByTestId("review-return_to_annotator"));

    await waitFor(() =>
      expect(sent.some((request) => request.path.endsWith("/progress"))).toBe(true),
    );
    expect(sent.find((request) => request.path.endsWith("/progress"))?.body).toContain(
      "annotated",
    );
  });
});

describe("a pre_labeled frame opens editable, not viewed", () => {
  it("renders no read-only banner over a model's unjudged guess", async () => {
    // `pre_labeled` is in `WRITABLE_PROGRESS`, so the wire declares `annotate`
    // on it exactly as it does for `unannotated` — this is the fix for the
    // defect a user hit, proved at the surface that showed it.
    progress = "pre_labeled";
    annotated = true;
    await open();

    expect(screen.queryByTestId("readonly-banner")).toBeNull();
  });

  it("leaves the delete control live, unlike a settled frame's", async () => {
    // Asserted on the property rather than by clicking and reading nothing
    // back — a disabled button silently no-ops a click.
    progress = "pre_labeled";
    annotated = true;
    await open();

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

  it("still offers the classes region a settled frame withholds", async () => {
    progress = "pre_labeled";
    annotated = true;
    await open();

    expect(screen.getByTestId("class-region")).toBeDefined();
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
  });

  it("draws the settled share as a ring in the pill, with no per-state segments", async () => {
    jobCounts = { unannotated: 1, pre_labeled: 1, annotated: 1, skipped: 1, review_pending: 1, accepted: 1, total: 6 };
    await open();

    const readout = await screen.findByTestId("job-progress");
    await waitFor(() => expect(readout.getAttribute("data-settled")).toBe("3"));
    // Two circles — the track and the arc — and no segments in the trigger.
    expect(readout.querySelectorAll("svg circle")).toHaveLength(2);
    expect(readout.querySelector("[data-progress]")).toBeNull();
  });

  it("is a plain image-role pill: hovering it opens no breakdown, and no state has a row", async () => {
    // The hover card, its stacked bar and its per-state rows left the header;
    // the pill says the one number and is not a control.
    jobCounts = { unannotated: 2, pre_labeled: 0, annotated: 1, skipped: 0, review_pending: 1, accepted: 0, total: 4 };
    await open();

    const pill = await screen.findByTestId("job-progress");
    await waitFor(() => expect(pill.getAttribute("data-settled")).toBe("1"));
    expect(pill.getAttribute("role")).toBe("img");
    expect(pill.getAttribute("aria-label")).toBe("1 of 4 frames settled");
    expect(pill.closest("button")).toBeNull();

    await userEvent.hover(pill);
    expect(screen.queryByTestId("job-progress-breakdown")).toBeNull();
    for (const state of PROGRESS_STATES) {
      expect(screen.queryByTestId(`progress-row-${state}`), state).toBeNull();
    }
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

  it("keeps every word in one grid cell, so its width never changes", async () => {
    // Asserted from arrival, idle: the words are all there before the first edit.
    await open();

    const state = screen.getByTestId("save-state");
    const words = [...state.querySelectorAll<HTMLElement>("[data-word]")];
    expect(words.map((word) => word.dataset["word"])).toEqual(["Edited", "Saving", "All saved", "Not saved"]);
    for (const word of words) expect(word.className).toContain("col-start-1 row-start-1");
    // One grid, one parent: a word in a cell of its own would add its width.
    expect(new Set(words.map((word) => word.parentElement)).size).toBe(1);
    expect(words[0]?.parentElement?.classList.contains("grid")).toBe(true);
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
    await open();

    const toggle = screen.getByTestId("tool-visibility");
    expect(toggle.getAttribute("aria-disabled")).toBe("true");
    expect(toggle.getAttribute("aria-label")).toBe("No objects to hide");
  });

  it("is not where a class is added any more", async () => {
    await open(() => {});

    expect(screen.queryByTestId("tool-add-class")).toBeNull();
    await userEvent.click(screen.getByTestId("class-add"));
    expect(await screen.findByTestId("add-class-dialog")).toBeDefined();
  });
});

describe("a scan's page carries no 2D chrome and names scans (#1113)", () => {
  beforeEach(() => {
    modality = "point_cloud";
  });

  it("keeps the tool bar and the tool rail on an image, and has no count chip or canvas hint", async () => {
    // The chip and the hint both left the stage with the island: the count is the
    // panel's `object-count` and what to draw is the context bar's tool word.
    modality = "image";
    await open();
    expect(screen.getByTestId("tool-options")).toBeDefined();
    expect(screen.getByRole("navigation", { name: "Tools" })).toBeDefined();
    expect(screen.queryByTestId("canvas-hint")).toBeNull();
    expect(screen.queryByTestId("object-total")).toBeNull();
    expect(screen.getByTestId("annotation-page").textContent).not.toContain("picks a class");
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

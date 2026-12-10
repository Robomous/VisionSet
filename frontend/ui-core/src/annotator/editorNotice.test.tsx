/**
 * The editor's one notice surface, asserted as a *unification* rather than as a
 * card.
 *
 * The claim is not "a refusal renders" — three suites already say that, and they
 * said it while the refusals were scattered across four placements in three
 * treatments. The claim is that every sentence the editor floats over the stage
 * comes out of one anchor, so a message's position stops depending on which
 * mutation produced it. That is a containment check, which is why it is written
 * here and not inside whichever component happens to own a given error.
 *
 * Geometry is deliberately **not** asserted in jsdom: `getBoundingClientRect`
 * answers all zeros there, so "top-right, clear of the tool strip, wrapping a
 * 120-character token" is `e2e/annotate.spec.ts`'s to prove in a real browser.
 * What this file can prove is *which element contains which*, and that survives
 * a layout engine's absence.
 */

import { screen } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { JSX, ReactNode } from "react";

import { AnnotationPage } from "./AnnotationPage";
import { TooltipProvider } from "@robomous/ui-core";
import { renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { assetActions, batchActions, jobActions } from "../testing/wire.fixtures.js";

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
  classes: [{ name: "vehicle", geometries: ["bbox"], color: "#3355ff", attributes: [] }],
};

/** The batch's state, which decides whether the page offers to start it. */
let batchState: "approved" | "in_annotation" = "in_annotation";
/** The frame's progress on the wire; `skipped` is what offers `Include again`. */
let progress: "unannotated" | "skipped" = "unannotated";
/** The code every write is refused with, or `null` for a wire that accepts. */
let refuseWith: string | null = null;

function answer(path: string): unknown {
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
      state: batchState,
      schema_version: 1,
      asset_count: 1,
      allowed_actions: batchActions(batchState, { settled: false }),
      modalities: ["image"],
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
  if (path.endsWith("/schema/versions/1") || path.endsWith("/schema")) return SCHEMA;
  if (path.endsWith("/assets")) {
    return {
      items: [
        {
          id: ASSET,
          project_id: PROJECT,
          modality: "image",
          point_cloud: null,
          group_label: null,
          has_depth: false,
          content_hash: "abcdef00".padEnd(64, "0"),
          width: 640,
          height: 480,
          format: "png",
          thumbnail_hash: null,
          frame_index: null,
          frame_timestamp: null,
          source_id: null,
          ingested_at: null,
          job_id: JOB,
          progress,
          allowed_actions: assetActions(progress, { batchState }),
          annotation_count: 0,
          min_confidence: null,
          model_count: 0,
          unscored_model_count: 0,
          classes: [],
          model_classes: [],
          bulk_confirmed: false,
          withheld_actions: [],
          observed: [],
        },
      ],
      total: 1,
    };
  }
  return { items: [], total: 0 };
}

beforeEach(() => {
  batchState = "in_annotation";
  refuseWith = null;
  progress = "unannotated";
  // The tool strip this file clicks through is a row of Tooltip triggers, and it
  // is where this absence was first reported. See `testing/resizeObserver.ts`.
  stubResizeObserver();
  vi.stubGlobal("matchMedia", (query: string) => ({
    media: query,
    matches: true,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    if (request.method !== "GET") {
      if (refuseWith !== null) {
        return new Response(JSON.stringify({ code: refuseWith, message: "refused" }), {
          status: 409,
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

async function open(): Promise<void> {
  renderWithData(mount(<AnnotationPage jobId={JOB} />));
  await screen.findByTestId("annotation-page");
}

describe("the notice column", () => {
  it("floats over the stage rather than over the bar or the side panel", async () => {
    // The anchor is the stage, which is what makes "over the picture" true and
    // what keeps a notice off the tool strip and the object list. It exists
    // whether or not it is holding anything: an anchor that appeared with its
    // first message would be a second thing that can be absent.
    await open();

    const column = screen.getByTestId("editor-notices");
    expect(screen.getByTestId("canvas-stage").contains(column)).toBe(true);
    expect(screen.getByTestId("annotation-page").querySelector("header")?.contains(column)).toBe(
      false,
    );
  });

  it("is where a refused progress move lands, not a strip under the header", async () => {
    // `Include again` on an excluded frame, against a refusal. It used to be a
    // full-bleed `<p>` between the header and the workspace — a fourth placement
    // for the same class of message.
    progress = "skipped";
    refuseWith = "ASSET_NOT_WRITABLE";
    await open();

    await userEvent.click(await screen.findByTestId("unskip"));

    const said = await screen.findByTestId("action-refusal");
    expect(screen.getByTestId("editor-notices").contains(said)).toBe(true);
    // Prose, with the kernel's identifier kept where a bug report can quote it.
    expect(said.textContent).toContain("labeling is settled");
    expect(said.textContent).not.toContain("ASSET_NOT_WRITABLE");
    expect(said.getAttribute("title")).toBe("ASSET_NOT_WRITABLE");
  });

  it("is where a refused opening lands, not a badge in the top bar", async () => {
    // A refusal of `Start annotating` that is not `INVALID_TRANSITION` is a real
    // one and is surfaced.
    batchState = "approved";
    refuseWith = "BATCH_NOT_IN_ANNOTATION";
    await open();
    await userEvent.click(await screen.findByTestId("banner-start-batch"));

    const said = await screen.findByTestId("opening-refusal");
    expect(screen.getByTestId("editor-notices").contains(said)).toBe(true);
    expect(said.textContent).toContain("not open for annotation");
    expect(said.getAttribute("title")).toBe("BATCH_NOT_IN_ANNOTATION");
  });

  it("is not where the suggest tool speaks — its bar over the picture is", async () => {
    // The card that moved again. Suggest's state and options are the tool's, so
    // they live in the tool's own bar (`tool-options`); the notice column keeps
    // only the messages that are not the tool's — a refused save, a refused
    // progress move, a refused opening.
    await open();
    await userEvent.click(screen.getByTestId("class-row-vehicle-name"));
    await userEvent.click(screen.getByTestId("tool-suggest"));

    const bar = await screen.findByTestId("suggest-bar");
    expect(screen.getByTestId("tool-options").contains(bar)).toBe(true);
    expect(screen.getByTestId("editor-notices").contains(bar)).toBe(false);
    expect(screen.getByTestId("editor-notices").querySelector("[data-testid^='suggest-']")).toBeNull();
    expect(screen.queryByTestId("suggest-panel")).toBeNull();
  });

  it("leaves the top bar's microtext saying where the work is, not why it refused", async () => {
    // The save state used to carry a fourth reading — the refusal itself, as a
    // destructive badge in a 44px row. It answers *where is the work*, and after
    // a refused save the honest answer there is `unsaved`.
    await open();

    await screen.findByTestId("asset-progress");
    // The pill is always mounted, and says nothing until there is work: idle and
    // hidden from the accessibility tree, with no word announced.
    const pill = screen.getByTestId("save-state");
    expect(pill.getAttribute("data-state")).toBe("idle");
    expect(pill.getAttribute("aria-hidden")).toBe("true");
    expect(pill.textContent).toBe("");
    // And there is nowhere else on the bar a refusal could still be hiding.
    const header = screen.getByTestId("annotation-page").querySelector("header");
    expect(header?.querySelector("[data-testid='opening-refusal']")).toBeNull();
    expect(header?.querySelector("[data-testid='save-refusal']")).toBeNull();
  });
});

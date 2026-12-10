/**
 * The classification review queue in the editor: the gallery's
 * filters and counts, the next-to-review keys, and per-tag accept and reject.
 * Driven through `AnnotationPage`, because the claims are about wiring — which
 * state outlives the per-frame remount and which path a key takes.
 */

import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { JSX, ReactNode } from "react";

import { AnnotationPage } from "./AnnotationPage";
import { TooltipProvider } from "@robomous/ui-core";
import { renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { assetActions, assetWithheld, batchActions, jobActions } from "../testing/wire.fixtures.js";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const BATCH = "22222222-2222-4222-8222-222222222222";
const JOB = "33333333-3333-4333-8333-333333333333";

const SCHEMA = {
  project_id: PROJECT,
  version: 1,
  description: null,
  created_at: null,
  provenance: "curated",
  classes: ["cat", "dog", "indoor"].map((name) => ({ name, geometries: ["classification_tag"], color: null, attributes: [] })),
};

type Progress = "unannotated" | "pre_labeled" | "annotated";

interface Tag {
  readonly name: string;
  readonly model: boolean;
  readonly score: number | null;
}

interface Frame {
  readonly progress: Progress;
  readonly tags: readonly Tag[];
  readonly bulk?: boolean;
}

let frames: Frame[] = [];
const sent: { method: string; path: string }[] = [];

function assetId(index: number): string {
  return `4444444${index}-4444-4444-8444-444444444444`;
}

function summary(frame: Frame): Record<string, unknown> {
  const model = frame.tags.filter((tag) => tag.model);
  const scores = model.flatMap((tag) => (tag.score === null ? [] : [tag.score]));
  return {
    annotation_count: frame.tags.length,
    model_count: model.length,
    unscored_model_count: model.filter((tag) => tag.score === null).length,
    min_confidence: scores.length === 0 ? null : Math.min(...scores),
    classes: [...new Set(frame.tags.map((tag) => tag.name))].sort(),
    model_classes: [...new Set(model.map((tag) => tag.name))].sort(),
    bulk_confirmed: frame.bulk ?? false,
  };
}

function answer(path: string): unknown {
  if (path === `/jobs/${JOB}`) {
    return {
      id: JOB,
      batch_id: BATCH,
      state: "in_progress",
      asset_count: frames.length,
      allowed_actions: jobActions("in_progress", { settled: false }),
      assignee: null,
      pre_label_run: {
        annotation_job_id: "66666666-6666-4666-8666-666666666666",
        job_id: JOB,
        state: "succeeded",
        assets_processed: frames.length,
        assets_total: frames.length,
        assets_labeled: 2,
        assets_protected: 0,
        owner: null,
        owner_liveness: null,
        annotations_replaced: 0,
        regions_discarded: 0,
        regions_out_of_bounds: 0,
        stopped_early: false,
        error: null,
        error_code: null,
      },
    };
  }
  if (path === `/batches/${BATCH}`) {
    return {
      id: BATCH,
      project_id: PROJECT,
      name: "pets",
      state: "in_annotation",
      schema_version: 1,
      asset_count: frames.length,
      allowed_actions: batchActions("in_annotation", { settled: false }),
      modalities: ["image"],
      promoted_asset_count: 0,
      parent_batch_id: null,
      pre_label_run: null,
      progress: { unannotated: 0, pre_labeled: 0, annotated: 0, skipped: 0, review_pending: 0, accepted: 0, total: frames.length },
    };
  }
  if (path.endsWith("/schema/versions/1") || path.endsWith("/schema")) return SCHEMA;
  if (path.endsWith("/assets")) {
    const items = frames.map((frame, index) => ({
      id: assetId(index),
      project_id: PROJECT,
      modality: "image",
      point_cloud: null,
      group_label: null,
      has_depth: false,
      content_hash: `abcdef0${index}`.padEnd(64, "0"),
      width: 640,
      height: 480,
      format: "png",
      thumbnail_hash: null,
      frame_index: index,
      frame_timestamp: index,
      source_id: null,
      ingested_at: null,
      job_id: JOB,
      progress: frame.progress,
      allowed_actions: assetActions(frame.progress, { batchState: "in_annotation" }),
      withheld_actions: assetWithheld(frame.progress, { batchState: "in_annotation" }),
      observed: [],
      ...summary(frame),
    }));
    return { items, total: items.length };
  }
  if (path.endsWith("/annotations")) {
    const index = frames.findIndex((_frame, at) => path.includes(assetId(at)));
    const items = (frames[index]?.tags ?? []).map((tag, at) => ({
      id: `77777777-777${index}-4777-8777-77777777777${at}`,
      asset_id: assetId(index),
      label_class: tag.name,
      schema_version: 1,
      geometry: { type: "classification_tag" },
      attributes: {},
      provenance: tag.model ? "model" : "human",
      model_ref: tag.model ? "siglip2@1" : null,
      confidence: tag.score,
      job_id: JOB,
      inference: null,
    }));
    return { items, total: items.length };
  }
  return { items: [], total: 0 };
}

beforeEach(() => {
  sent.length = 0;
  frames = [
    { progress: "pre_labeled", tags: [{ name: "cat", model: true, score: 0.31 }, { name: "indoor", model: false, score: null }] },
    { progress: "annotated", tags: [{ name: "dog", model: false, score: null }] },
    { progress: "pre_labeled", tags: [{ name: "dog", model: true, score: 0.82 }] },
    { progress: "unannotated", tags: [] },
  ];
  stubResizeObserver();
  vi.stubGlobal("matchMedia", (query: string) => ({
    media: query,
    matches: true,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    sent.push({ method: request.method, path });
    const body = request.method === "GET" ? answer(path) : {};
    return new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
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
  await waitFor(() => expect(screen.getByTestId("asset-position").textContent).toBe("Frame 1 of 4"));
}

async function openGallery(): Promise<HTMLElement> {
  await userEvent.click(screen.getByTestId("open-gallery"));
  return screen.findByTestId("frame-gallery");
}

async function press(key: string): Promise<void> {
  screen.getByTestId("annotator-root").focus();
  await userEvent.keyboard(key);
}

const writes = (): { method: string; path: string }[] => sent.filter((request) => request.method !== "GET");

function tiles(gallery: HTMLElement): string[] {
  return within(gallery)
    .getAllByTestId(/^frame-4444444/)
    .map((tile) => tile.getAttribute("data-testid") ?? "");
}

describe("the gallery's review filters", () => {
  it("counts what needs review, what scores low and what has no score, and says why per frame", async () => {
    await open();
    const gallery = await openGallery();

    expect(within(gallery).getByTestId("review-count-need").textContent).toBe("3 need review");
    expect(within(gallery).getByTestId("review-count-low").textContent).toBe("1 low score");
    expect(within(gallery).getByTestId("review-count-unscored").textContent).toBe("0 unscored");
    expect(within(gallery).getByTestId("review-count-bulk").textContent).toBe("0 bulk-confirmed");
    expect(within(gallery).getByTestId("review-count-shown").textContent).toBe("4 of 4 shown");
    expect(within(gallery).getByTestId("frame-score-note").textContent).toContain("not a calibrated probability");

    const first = within(gallery).getByTestId(`frame-${assetId(0)}`);
    expect(within(first).getByTestId("frame-reason").textContent).toBe("Model-labeled, not yet reviewed · Score 0.31 below 0.50");
    const empty = within(gallery).getByTestId(`frame-${assetId(3)}`);
    expect(within(empty).getByTestId("frame-reason").textContent).toBe("Model predicted nothing — not reviewed");
    // A frame a person settled has nothing to say.
    expect(within(within(gallery).getByTestId(`frame-${assetId(1)}`)).queryByTestId("frame-reason")).toBeNull();
  });

  it("narrows by class and by where the labels came from, with chips that clear", async () => {
    await open();
    const gallery = await openGallery();

    await userEvent.selectOptions(within(gallery).getByTestId("frame-filter-class"), "dog");
    expect(tiles(gallery)).toEqual([`frame-${assetId(1)}`, `frame-${assetId(2)}`]);
    await userEvent.selectOptions(within(gallery).getByTestId("frame-filter-provenance"), "model");
    expect(tiles(gallery)).toEqual([`frame-${assetId(2)}`]);
    expect(within(gallery).getByTestId("review-count-shown").textContent).toBe("1 of 4 shown");

    await userEvent.click(within(gallery).getByTestId("frame-filter-clear-provenance"));
    expect(tiles(gallery)).toHaveLength(2);
    await userEvent.click(within(gallery).getByTestId("frame-filter-clear-all"));
    expect(tiles(gallery)).toHaveLength(4);
    expect(within(gallery).queryByTestId("frame-filter-chips")).toBeNull();
  });

  it("moves the low-score line with the threshold", async () => {
    await open();
    const gallery = await openGallery();

    const threshold = within(gallery).getByTestId("frame-filter-threshold");
    fireEvent.change(threshold, { target: { value: "0.9" } });
    expect(within(gallery).getByTestId("review-count-low").textContent).toBe("2 low score");
    await userEvent.selectOptions(within(gallery).getByTestId("frame-filter-score"), "low");
    expect(tiles(gallery)).toEqual([`frame-${assetId(0)}`, `frame-${assetId(2)}`]);
  });

  it("keeps the filter across a move to another frame", async () => {
    await open();
    let gallery = await openGallery();
    await userEvent.selectOptions(within(gallery).getByTestId("frame-filter-class"), "dog");
    await userEvent.click(within(gallery).getByTestId(`frame-${assetId(2)}`));
    await waitFor(() => expect(screen.getByTestId("asset-position").textContent).toBe("Frame 3 of 4"));

    gallery = await openGallery();
    expect((within(gallery).getByTestId("frame-filter-class") as HTMLSelectElement).value).toBe("dog");
  });
});

describe("the next-to-review keys", () => {
  it("steps through the unsettled frames with U, skipping the settled one and wrapping", async () => {
    await open();

    await press("u");
    await waitFor(() => expect(screen.getByTestId("asset-position").textContent).toBe("Frame 3 of 4"));
    await press("u");
    await waitFor(() => expect(screen.getByTestId("asset-position").textContent).toBe("Frame 4 of 4"));
    await press("u");
    await waitFor(() => expect(screen.getByTestId("asset-position").textContent).toBe("Frame 1 of 4"));
  });

  it("respects the gallery's filters", async () => {
    await open();
    const gallery = await openGallery();
    await userEvent.selectOptions(within(gallery).getByTestId("frame-filter-provenance"), "none");

    await userEvent.click(within(gallery).getByTestId("review-next-unsettled"));
    await waitFor(() => expect(screen.getByTestId("asset-position").textContent).toBe("Frame 4 of 4"));
  });

  it("says so and stays put when no other frame scores low", async () => {
    await open();

    await press("l");

    const notice = await screen.findByTestId("review-nav-none");
    expect(notice.textContent).toBe("No other frame has a model score below 0.50 in this job.");
    expect(screen.getByTestId("asset-position").textContent).toBe("Frame 1 of 4");
    expect(writes()).toEqual([]);
  });

  it("finds the low-score frame once the threshold admits it", async () => {
    await open();
    const gallery = await openGallery();
    fireEvent.change(within(gallery).getByTestId("frame-filter-threshold"), { target: { value: "0.9" } });

    await userEvent.click(within(gallery).getByTestId("review-next-low-score"));
    await waitFor(() => expect(screen.getByTestId("asset-position").textContent).toBe("Frame 3 of 4"));
  });
});

async function openTags(): Promise<HTMLElement> {
  await userEvent.click(await screen.findByTestId("frame-tags"));
  return screen.findByTestId("tags-popover");
}

describe("per-tag review", () => {
  it("shows each tag's provenance and a model tag's raw score", async () => {
    await open();
    const popover = await openTags();

    const cat = within(popover).getByTestId("tag-review-cat");
    expect(cat.getAttribute("data-provenance")).toBe("model");
    expect(within(cat).getByTestId("tag-score-cat").textContent).toBe("score 0.31");
    expect(within(cat).getByTestId("tag-score-cat").getAttribute("title")).toContain("not a calibrated probability");
    const indoor = within(popover).getByTestId("tag-review-indoor");
    expect(indoor.textContent).toContain("Person");
    expect(within(indoor).queryByTestId("tag-accept-indoor")).toBeNull();
    expect(within(screen.getByTestId("frame-tags")).getByTestId("frame-tag-chip-cat").textContent).toBe("cat0.31");
  });

  it("accepts as a session mark that writes nothing and survives a move", async () => {
    await open();
    let popover = await openTags();

    await userEvent.click(within(popover).getByTestId("tag-accept-cat"));
    expect(within(popover).getByTestId("tag-state-cat").textContent).toBe("Accepted");
    expect(within(popover).getByTestId("tag-review-summary").textContent).toContain("Every model label is reviewed — Confirm labels");
    expect(writes()).toEqual([]);

    await userEvent.keyboard("{Escape}");
    await press("{ArrowRight}");
    await waitFor(() => expect(screen.getByTestId("asset-position").textContent).toBe("Frame 2 of 4"));
    await press("{ArrowLeft}");
    await waitFor(() => expect(screen.getByTestId("asset-position").textContent).toBe("Frame 1 of 4"));
    popover = await openTags();
    expect(within(popover).getByTestId("tag-state-cat").textContent).toBe("Accepted");
  });

  it("rejects a model tag and keeps the person's", async () => {
    await open();
    const popover = await openTags();

    await userEvent.click(within(popover).getByTestId("tag-reject-cat"));

    expect(within(popover).queryByTestId("tag-review-cat")).toBeNull();
    expect(within(popover).getByTestId("tag-review-indoor")).toBeDefined();
    const row = screen.getByTestId("frame-tags");
    expect(within(row).queryByTestId("frame-tag-chip-cat")).toBeNull();
    expect(within(row).getByTestId("frame-tag-chip-indoor")).toBeDefined();
  });

  it("withholds a second label under single-label review, naming what to reject", async () => {
    await open();
    const popover = await openTags();

    await userEvent.click(within(popover).getByTestId("tag-policy-single_label"));
    expect(within(popover).queryByTestId("tag-policy-refusal")).toBeNull();

    const accept = within(popover).getByTestId("tag-accept-cat");
    expect(accept.getAttribute("aria-disabled")).toBe("true");
    expect(within(popover).getByTestId("tag-accept-refusal-cat").textContent).toBe("Single-label: reject indoor first");
    await userEvent.click(accept);
    expect(within(popover).getByTestId("tag-state-cat").textContent).toBe("Not reviewed");
    expect(within(popover).getByTestId("tag-chip-dog").getAttribute("aria-disabled")).toBe("true");
    await userEvent.click(within(popover).getByTestId("tag-chip-dog"));
    expect(within(screen.getByTestId("frame-tags")).queryByTestId("frame-tag-chip-dog")).toBeNull();
    expect(within(popover).getByTestId("tag-policy-refusal").textContent).toContain("Single-label: reject indoor first");
  });

  it("rejects only the model's own tag, so a person's tag of the same class stays", async () => {
    frames[0] = { progress: "pre_labeled", tags: [{ name: "cat", model: true, score: 0.31 }, { name: "cat", model: false, score: null }] };
    await open();
    const popover = await openTags();
    expect(within(popover).getAllByTestId("tag-review-cat")).toHaveLength(2);

    await userEvent.click(within(popover).getByTestId("tag-reject-cat"));

    const left = within(popover).getAllByTestId("tag-review-cat");
    expect(left.map((row) => row.getAttribute("data-provenance"))).toEqual(["other"]);
    expect(within(screen.getByTestId("frame-tags")).getByTestId("frame-tag-chip-cat")).toBeDefined();
  });

  it("refuses Confirm labels under single-label while the frame holds two tags, and sends nothing", async () => {
    await open();
    const popover = await openTags();
    await userEvent.click(within(popover).getByTestId("tag-policy-single_label"));
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByTestId("confirm-policy-refusal")).toBeNull();

    await userEvent.click(screen.getByTestId("confirm"));

    expect(screen.getByTestId("confirm-policy-refusal").textContent).toContain("2 tags (cat, indoor) — reject all but one");
    expect(writes().filter((request) => request.path.includes("progress"))).toEqual([]);
  });

  it("lets Confirm labels through under multi-label", async () => {
    await open();
    await userEvent.click(screen.getByTestId("confirm"));
    await waitFor(() => expect(writes().filter((request) => request.path.includes("progress"))).toHaveLength(1));
    expect(screen.queryByTestId("confirm-policy-refusal")).toBeNull();
  });

  it("holds the class hotkeys to single-label review too, with a notice and no removal", async () => {
    await open();
    const popover = await openTags();
    await userEvent.click(within(popover).getByTestId("tag-policy-single_label"));
    await userEvent.keyboard("{Escape}");
    const row = (): HTMLElement => screen.getByTestId("frame-tags");

    await press("2");
    expect(within(row()).queryByTestId("frame-tag-chip-dog")).toBeNull();
    expect(within(row()).getByTestId("frame-tag-chip-indoor")).toBeDefined();
    expect(within(row()).getByTestId("frame-tag-chip-cat")).toBeDefined();
    expect(screen.getByTestId("tag-hotkey-refusal").textContent).toContain("Single-label: reject indoor first");

    await press("3");
    expect(within(row()).queryByTestId("frame-tag-chip-indoor")).toBeNull();
    expect(screen.queryByTestId("tag-hotkey-refusal")).toBeNull();
    await press("2");
    expect(within(row()).getByTestId("frame-tag-chip-dog")).toBeDefined();
  });

  it("lets the class hotkeys add a second label under multi-label review", async () => {
    await open();
    await press("2");
    expect(within(screen.getByTestId("frame-tags")).getByTestId("frame-tag-chip-dog")).toBeDefined();
    expect(screen.queryByTestId("tag-hotkey-refusal")).toBeNull();
  });

  it("says the model predicted nothing on an empty frame, and the frame stays unsettled", async () => {
    await open();
    const gallery = await openGallery();
    await userEvent.click(within(gallery).getByTestId(`frame-${assetId(3)}`));
    await waitFor(() => expect(screen.getByTestId("asset-position").textContent).toBe("Frame 4 of 4"));

    const popover = await openTags();
    expect(within(popover).getByTestId("tag-predicted-nothing").textContent).toContain("That is not a review");
    expect(writes().filter((request) => request.path.includes("progress"))).toEqual([]);
  });
});

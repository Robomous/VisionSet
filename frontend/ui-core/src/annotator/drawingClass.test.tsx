/**
 * The drawing class is held at job scope so it survives a remount, and is reset
 * on a real change of frame (#1657).
 *
 * As `Workspace`'s state it would die on every re-pin, because
 * `usePinnedSchema`'s query key names the version and `JobScreen` falls through
 * to `LoadingState` while a moved pin refetches — which would break "you are
 * drawing with the class you just made". That half is asserted in
 * `addClassProvenance.test.tsx`. This is the navigation half: moving to another
 * frame lands in Select, unless the viewer opted into keeping a tool the
 * destination can still draw with.
 */

import { act, screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { JSX, ReactNode } from "react";

import { TooltipProvider } from "@robomous/ui-core";
import { KEEP_DRAWING_TOOL_PREF, clearPrefs, writeFlagPref } from "../data/prefs";
import { AnnotationPage } from "./AnnotationPage";
import { harnessQueryClient, renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { assetActions, batchActions, jobActions } from "../testing/wire.fixtures.js";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const BATCH = "22222222-2222-4222-8222-222222222222";
const JOB = "33333333-3333-4333-8333-333333333333";
const FIRST = "44444444-4444-4444-8444-444444444444";
const SECOND = "55555555-5555-4555-8555-555555555555";
const THIRD = "66666666-6666-4666-8666-666666666666";

const SCHEMA = {
  project_id: PROJECT,
  version: 1,
  classes: [
    { name: "sign", geometries: ["bbox"], color: null, attributes: [] },
    { name: "vehicle", geometries: ["bbox", "polygon"], color: null, attributes: [] },
    { name: "crate", geometries: ["obb"], color: null, attributes: [] },
    { name: "lane", geometries: ["polyline"], color: null, attributes: [] },
    { name: "road", geometries: ["mask"], color: null, attributes: [] },
    {
      name: "person",
      geometries: ["keypoints"],
      color: null,
      attributes: [],
      keypoints: { names: ["head", "hip"], skeleton: [[0, 1]] },
    },
  ],
  description: null,
  created_at: null,
  provenance: "curated",
};

/** The middle frame of `frames`, when set, is read-only: it declares no `annotate`. */
let middleReadOnly = false;

function asset(id: string, hash: string, progress: "unannotated" | "review_pending" = "unannotated"): unknown {
  return {
    id,
    project_id: PROJECT,
    modality: "image",
    point_cloud: null,
    group_label: null,
    has_depth: false,
    content_hash: hash.padEnd(64, "0"),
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
    allowed_actions: assetActions(progress, { batchState: "in_annotation" }),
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

function answer(path: string): unknown {
  if (path === `/jobs/${JOB}`) {
    return {
      id: JOB,
      batch_id: BATCH,
      state: "in_progress",
      asset_count: 3,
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
      asset_count: 3,
      allowed_actions: batchActions("in_annotation", { settled: false }),
      modalities: ["image"],
      promoted_asset_count: 0,
      parent_batch_id: null,
      pre_label_run: null,
      progress: { unannotated: 3, pre_labeled: 0, annotated: 0, skipped: 0, review_pending: 0, accepted: 0, total: 3 },
    };
  }
  if (path.endsWith("/schema/versions/1") || path.endsWith("/schema")) return SCHEMA;
  if (path.endsWith("/assets")) {
    return {
      items: [
        asset(FIRST, "aaaaaaaa"),
        asset(SECOND, "bbbbbbbb", middleReadOnly ? "review_pending" : "unannotated"),
        asset(THIRD, "cccccccc"),
      ],
      total: 3,
    };
  }
  return { items: [], total: 0 };
}

beforeEach(() => {
  // This file clicks through the tool strip and the top bar, both rows of
  // Tooltip triggers. See `testing/resizeObserver.ts`.
  stubResizeObserver();
  // A viewport at least the annotator's floor, or no store and no top bar mount
  // at all — see `viewportFloor.test.tsx` for why that gate exists.
  vi.stubGlobal("matchMedia", (query: string) => ({
    media: query,
    matches: true,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    return new Response(JSON.stringify(answer(path)), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
  globalThis.sessionStorage.clear();
  clearPrefs();
  middleReadOnly = false;
});

function mount(node: ReactNode): JSX.Element {
  return <TooltipProvider>{node}</TooltipProvider>;
}

async function showing(id: string): Promise<void> {
  await waitFor(() => expect(screen.getByTestId("annotation-page").dataset["asset"]).toBe(id));
}

function activeTool(): string | undefined {
  const lit = within(screen.getByTestId("tool-palette"))
    .getAllByRole("button")
    .filter((one) => one.getAttribute("data-active") === "true")
    .map((one) => one.dataset["testid"]);
  expect(lit).toHaveLength(1);
  return lit[0];
}

function selectedClasses(): string[] {
  return screen
    .getAllByTestId(/^class-row-[a-z]+$/)
    .filter((row) => row.getAttribute("data-selected") === "true")
    .map((row) => row.dataset["testid"] ?? "");
}

function expectSelect(): void {
  expect(activeTool()).toBe("tool-select");
  expect(selectedClasses()).toEqual([]);
}

async function armTool(tool: string): Promise<void> {
  await userEvent.click(await screen.findByTestId(`tool-${tool}`));
  expect(activeTool()).toBe(`tool-${tool}`);
}

async function press(key: string): Promise<void> {
  screen.getByTestId("annotator-root").focus();
  await userEvent.keyboard(key);
}

describe("leaving a frame, by default", () => {
  it.each(["bbox", "obb", "polygon", "polyline", "mask", "keypoints"])(
    "lands the next frame in Select from %s, with no class armed",
    async (tool) => {
      renderWithData(mount(<AnnotationPage jobId={JOB} />));
      await armTool(tool);

      await userEvent.click(screen.getByTestId("next-asset"));

      await showing(SECOND);
      expectSelect();
    },
  );

  const routes: [string, () => Promise<void>, string][] = [
    ["the previous button", () => userEvent.click(screen.getByTestId("prev-asset")), FIRST],
    ["the arrow key", () => press("{ArrowLeft}"), FIRST],
    [
      "a gallery tile",
      async () => {
        await userEvent.click(screen.getByTestId("open-gallery"));
        await userEvent.click(within(await screen.findByTestId("frame-gallery")).getByTestId(`frame-${THIRD}`));
      },
      THIRD,
    ],
    ["the review queue's next unsettled frame", () => press("u"), THIRD],
  ];

  it.each(routes)("lands in Select through %s", async (_route, go, destination) => {
    renderWithData(mount(<AnnotationPage jobId={JOB} initialAssetId={SECOND} />));
    await showing(SECOND);
    await armTool("polygon");

    await go();

    await showing(destination);
    expectSelect();
  });

  // The loading remount a re-pin causes is asserted in `addClassProvenance.test.tsx`.
  it("keeps the tool through a refetch of the same frame", async () => {
    const client = harnessQueryClient();
    renderWithData(mount(<AnnotationPage jobId={JOB} />), { queryClient: client });
    await armTool("polygon");

    await act(() => client.refetchQueries());

    await showing(FIRST);
    expect(activeTool()).toBe("tool-polygon");
    expect(selectedClasses()).toEqual(["class-row-vehicle"]);
  });
});

describe("with the keep-drawing-tool preference on", () => {
  it("keeps a compatible class and shape on the next frame, read when the frame changes", async () => {
    renderWithData(mount(<AnnotationPage jobId={JOB} />));
    await userEvent.click(await screen.findByTestId("class-row-vehicle-name"));
    await armTool("polygon");
    // Set after mounting: the preference is read at the moment of navigation.
    writeFlagPref(KEEP_DRAWING_TOOL_PREF, true);

    await userEvent.click(screen.getByTestId("next-asset"));

    await showing(SECOND);
    expect(activeTool()).toBe("tool-polygon");
    expect(selectedClasses()).toEqual(["class-row-vehicle"]);
  });

  it("falls back to Select through a read-only frame, and does not restore the tool after it", async () => {
    middleReadOnly = true;
    writeFlagPref(KEEP_DRAWING_TOOL_PREF, true);
    renderWithData(mount(<AnnotationPage jobId={JOB} />));
    await armTool("bbox");

    await userEvent.click(screen.getByTestId("next-asset"));
    await showing(SECOND);
    await userEvent.click(screen.getByTestId("next-asset"));

    await showing(THIRD);
    expectSelect();
  });

  it("does not restore a tool somebody put away before leaving", async () => {
    writeFlagPref(KEEP_DRAWING_TOOL_PREF, true);
    renderWithData(mount(<AnnotationPage jobId={JOB} />));
    await armTool("bbox");
    await userEvent.click(screen.getByTestId("tool-select"));
    expectSelect();

    await userEvent.click(screen.getByTestId("next-asset"));
    await showing(SECOND);
    expectSelect();
    await userEvent.click(screen.getByTestId("prev-asset"));
    await showing(FIRST);
    expectSelect();
  });
});

it("does not carry it into a different job", async () => {
  // The other edge of the same scope. `AnnotationPage` is rebuilt when the job
  // changes, which is what stops a class — like a clipboard — reaching a frame
  // judged against somebody else's pinned schema.
  const { unmount } = renderWithData(mount(<AnnotationPage jobId={JOB} />));

  await userEvent.click(await screen.findByTestId("class-row-vehicle-name"));
  expect(screen.getByTestId("class-row-vehicle").getAttribute("data-selected")).toBe("true");
  unmount();

  renderWithData(mount(<AnnotationPage jobId={JOB} />));

  // Nothing armed: the panel's rows are the readout now, and none of them is
  // selected. There is no "Select" row to read — select mode is the tool strip's.
  expect((await screen.findByTestId("class-row-vehicle")).getAttribute("data-selected")).toBeNull();
});

/**
 * The frame's poses on the annotation page (#1508): their own section and
 * layer, hidden by the rail and by their own rows, corrected joint by joint in
 * the inspector, and sent by a save only when a person changed them — with the
 * stored provenance, slot for slot.
 */

import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { JSX, ReactNode } from "react";

import { TooltipProvider } from "@robomous/ui-core";
import { encodeMask } from "@visionset/annotator";
import { AnnotationPage } from "./AnnotationPage";
import { renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { assetActions, batchActions, jobActions } from "../testing/wire.fixtures.js";
import { deleteRow } from "../testing/rowMenu";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const BATCH = "22222222-2222-4222-8222-222222222222";
const JOB = "33333333-3333-4333-8333-333333333333";
const FIRST = "44444444-4444-4444-8444-444444444444";
const SECOND = "55555555-5555-4555-8555-555555555555";

const SCHEMA = {
  project_id: PROJECT,
  version: 1,
  classes: [
    { name: "vehicle", geometries: ["bbox"], color: null, attributes: [] },
    { name: "loose", geometries: ["keypoints"], color: null, attributes: [], keypoints: null },
    {
      name: "person",
      geometries: ["keypoints"],
      color: "#a855f7",
      attributes: [],
      keypoints: { names: ["head", "hip", "knee"], skeleton: [[0, 1], [1, 2]] },
    },
    { name: "zone", geometries: ["polygon"], color: null, attributes: [] },
    { name: "blob", geometries: ["mask"], color: null, attributes: [] },
    {
      name: "athlete",
      geometries: ["bbox", "keypoints"],
      color: null,
      attributes: [],
      keypoints: { names: ["head", "hip", "knee"], skeleton: [[0, 1], [1, 2]] },
    },
  ],
  description: null,
  created_at: null,
  provenance: "curated",
};

function asset(id: string, hash: string): unknown {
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
    progress: "unannotated",
    allowed_actions: assetActions("unannotated", { batchState: "in_annotation" }),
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

function stored(id: string, labelClass: string, geometry: unknown, extra: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    id,
    asset_id: FIRST,
    label_class: labelClass,
    schema_version: 1,
    geometry,
    attributes: {},
    provenance: "import",
    model_ref: null,
    confidence: null,
    job_id: JOB,
    inference: null,
    ...extra,
  };
}

const POSE = { type: "keypoints", points: [[100, 100], [100, 200], [120, 300]], visibility: [2, 1, 0] };
const ANNOTATIONS = [
  stored("box-1", "vehicle", { type: "bbox", x: 10, y: 10, width: 40, height: 30 }),
  stored("kp-1", "person", POSE),
  stored("kp-2", "person", POSE),
  stored("kp-3", "person", POSE, { provenance: "model", model_ref: "rtmpose-m", confidence: 0.83 }),
];

/** Annotations one test adds to the frame's ledger, after the shared four. */
let extra: Record<string, unknown>[] = [];

const sent: { method: string; path: string; search: string; body: string }[] = [];

function answer(path: string): unknown {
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
      progress: { unannotated: 2, pre_labeled: 0, annotated: 0, skipped: 0, review_pending: 0, accepted: 0, total: 2 },
    };
  }
  if (path.endsWith("/schema/versions/1") || path.endsWith("/schema")) return SCHEMA;
  if (path === `/jobs/${JOB}/assets/${FIRST}/annotations`) {
    const items = [...ANNOTATIONS, ...extra];
    return { items, total: items.length };
  }
  if (path.endsWith("/assets")) {
    return { items: [asset(FIRST, "aaaaaaaa"), asset(SECOND, "bbbbbbbb")], total: 2 };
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
  sent.length = 0;
  extra = [];
  vi.stubGlobal("fetch", async (request: Request) => {
    const url = new URL(request.url);
    const path = url.pathname;
    sent.push({ method: request.method, path, search: url.search, body: await request.text() });
    if (request.method === "DELETE") return new Response(null, { status: 204 });
    if (request.method === "PATCH") {
      const body = JSON.parse(sent.at(-1)?.body ?? "[]") as { id: string }[];
      const items = body.map((update) => ({ ...([...ANNOTATIONS, ...extra].find((one) => one.id === update.id) ?? {}), ...update }));
      return new Response(JSON.stringify({ items, total: items.length }), {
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


const drawnGroups = (): string[] =>
  [...document.querySelectorAll("[data-pose-id]")].map((group) => group.getAttribute("data-pose-id") ?? "");

const writes = () => sent.filter((one) => one.method !== "GET" && one.path.endsWith("/annotations"));

describe("poses on the annotation page (#1508)", () => {
  it("lists each person in the pose section and draws it in the pose layer", async () => {
    renderWithData(mount(<AnnotationPage jobId={JOB} />));

    await waitFor(() => expect(drawnGroups()).toEqual(["kp-1", "kp-2", "kp-3"]));
    expect(screen.getByTestId("pose-section").textContent).toContain("Poses 3");
    expect(screen.getByTestId("pose-words-1").textContent).toBe("2/3 joints · imported");
    expect(screen.getByTestId("pose-words-3").textContent).toBe("2/3 joints · model");
    // The pose class is an ordinary class row now: the keypoints tool draws it.
    expect(screen.getByTestId("class-row-person").getAttribute("aria-disabled")).toBeNull();
  });

  it("counts poses and masks with the frame's labels, the model's and each class's (#2398)", async () => {
    const lit = new Uint8Array(640 * 480).fill(1, 0, 50);
    const mask = { type: "mask", size: [480, 640], counts: encodeMask({ width: 640, height: 480, mask: lit }).counts };
    extra = [stored("m-1", "blob", mask), stored("m-2", "blob", mask, { provenance: "model", model_ref: "sam", confidence: 0.9 })];
    renderWithData(mount(<AnnotationPage jobId={JOB} />));
    await waitFor(() => expect(drawnGroups()).toHaveLength(3));

    expect(screen.getByTestId("class-row-vehicle-count").textContent).toBe(", 1 on this frame");
    expect(screen.getByTestId("class-row-person-count").textContent).toBe(", 3 on this frame");
    expect(screen.getByTestId("class-row-blob-count").textContent).toBe(", 2 on this frame");
    await userEvent.click(screen.getByTestId("frame-info-trigger"));
    expect((await screen.findByTestId("from-model")).parentElement?.textContent).toBe("6 labels2 from the model");
  });

  it("hides them with the rail's hide-all, and shows them again", async () => {
    renderWithData(mount(<AnnotationPage jobId={JOB} />));
    await waitFor(() => expect(drawnGroups()).toHaveLength(3));

    await userEvent.click(screen.getByTestId("tool-visibility"));
    expect(drawnGroups()).toEqual([]);

    await userEvent.click(screen.getByTestId("tool-visibility"));
    expect(drawnGroups()).toEqual(["kp-1", "kp-2", "kp-3"]);
  });

  it("stops drawing one hidden from its own row", async () => {
    renderWithData(mount(<AnnotationPage jobId={JOB} />));
    await waitFor(() => expect(drawnGroups()).toHaveLength(3));

    await userEvent.click(screen.getByTestId("pose-visibility-2"));
    expect(drawnGroups()).toEqual(["kp-1", "kp-3"]);
  });

  it("never sends an untouched pose with a save, even one that deletes the rest of the frame", async () => {
    renderWithData(mount(<AnnotationPage jobId={JOB} />));
    await waitFor(() => expect(drawnGroups()).toHaveLength(3));

    await deleteRow(userEvent, 0);
    await userEvent.click(screen.getByTestId("next-asset"));

    await waitFor(() => expect(sent.some((one) => one.method === "DELETE")).toBe(true));
    expect(writes().map(({ method, search }) => [method, search])).toEqual([["DELETE", "?id=box-1"]]);
    for (const one of sent.filter((request) => request.method !== "GET")) {
      expect(`${one.search} ${one.body}`).not.toMatch(/kp-\d|keypoints/);
    }
  });

  it("names each joint with its state, and keeps a model's confidence apart from visibility", async () => {
    renderWithData(mount(<AnnotationPage jobId={JOB} />));
    await waitFor(() => expect(drawnGroups()).toHaveLength(3));

    await userEvent.click(screen.getByRole("button", { name: "Person 3, person" }));
    const inspector = screen.getByTestId("pose-inspector");
    expect(within(inspector).getByTestId("pose-inspector-provenance").textContent).toBe("A model (proposal)");
    expect(within(inspector).getByTestId("pose-inspector-confidence").textContent).toBe("0.83 for the person");
    await userEvent.click(within(inspector).getByRole("button", { name: /^Model details of person/ }));
    expect(screen.getByTestId("pose-record").textContent).toContain("rtmpose-m");
    await userEvent.keyboard("{Escape}");
    expect(["head", "hip", "knee"].map((_, slot) => screen.getByTestId(`pose-joint-${slot}`).dataset["state"])).toEqual([
      "visible",
      "occluded",
      "unlabeled",
    ]);
    expect(screen.getByTestId("pose-joint-0").textContent).toContain("head");
  });

  it("corrects an occluded joint to visible and saves it with the stored provenance, slot for slot", async () => {
    renderWithData(mount(<AnnotationPage jobId={JOB} />));
    await waitFor(() => expect(drawnGroups()).toHaveLength(3));

    await userEvent.click(screen.getByRole("button", { name: "Person 1, person" }));
    await userEvent.click(screen.getByTestId("pose-joint-1-visible"));
    expect(screen.getByTestId("pose-joint-1").dataset["state"]).toBe("visible");
    // An unlabeled joint cannot be made visible without a position.
    expect(screen.getByTestId("pose-joint-2-visible").hasAttribute("disabled")).toBe(true);
    await userEvent.click(screen.getByTestId("next-asset"));

    await waitFor(() => expect(sent.some((one) => one.method === "PATCH")).toBe(true));
    const patch = writes().find((one) => one.method === "PATCH")!;
    expect(JSON.parse(patch.body)).toEqual([
      expect.objectContaining({
        id: "kp-1",
        provenance: "import",
        geometry: { type: "keypoints", points: [[100, 100], [100, 200], [120, 300]], visibility: [2, 2, 0] },
      }),
    ]);
  });

  it("rejects a model's person from the inspector, deleted when the frame saves", async () => {
    renderWithData(mount(<AnnotationPage jobId={JOB} />));
    await waitFor(() => expect(drawnGroups()).toHaveLength(3));

    await userEvent.click(screen.getByRole("button", { name: "Person 3, person" }));
    await userEvent.click(screen.getByTestId("pose-delete"));
    expect(drawnGroups()).toEqual(["kp-1", "kp-2"]);
    await userEvent.click(screen.getByTestId("next-asset"));

    await waitFor(() => expect(sent.some((one) => one.method === "DELETE")).toBe(true));
    expect(writes().map(({ method, search }) => [method, search])).toEqual([["DELETE", "?id=kp-3"]]);
  });

  it("says why a class with no skeleton cannot place a pose", async () => {
    renderWithData(mount(<AnnotationPage jobId={JOB} />));
    await waitFor(() => expect(drawnGroups()).toHaveLength(3));

    await userEvent.click(screen.getByTestId("class-row-loose"));
    expect((await screen.findByTestId("pose-tool-refusal")).textContent).toContain("declares no named keypoints");
  });
});

describe("the pose keys after a pose was selected (#1508)", () => {
  const pane = (): HTMLElement => screen.getByTestId("annotator-pane");
  /** A click at an asset pixel: jsdom's rect is all zeros and the first view is the identity. */
  function clickAt(x: number, y: number): void {
    fireEvent.pointerDown(pane(), { button: 0, pointerId: 1, clientX: x, clientY: y });
    fireEvent.pointerUp(pane(), { button: 0, pointerId: 1, clientX: x, clientY: y });
  }

  async function selectAPoseThenArm(className: string): Promise<void> {
    renderWithData(mount(<AnnotationPage jobId={JOB} />));
    await waitFor(() => expect(drawnGroups()).toHaveLength(3));
    await userEvent.click(screen.getByRole("button", { name: /^Person 1, person/ }));
    expect(screen.getByTestId("pose-inspector")).toBeTruthy();
    await userEvent.click(screen.getByTestId(`class-row-${className}`));
    screen.getByTestId("annotator-root").focus();
  }

  it("lets `u` step to the next frame needing review when a pose is selected with no joint to skip", async () => {
    renderWithData(mount(<AnnotationPage jobId={JOB} />));
    await waitFor(() => expect(drawnGroups()).toHaveLength(3));
    await waitFor(() => expect(screen.getByTestId("asset-position").textContent).toContain("1 of 2"));
    await userEvent.click(screen.getByRole("button", { name: /^Person 1, person/ }));
    expect(screen.getByTestId("pose-inspector")).toBeTruthy();
    screen.getByTestId("annotator-root").focus();

    await userEvent.keyboard("u");

    await waitFor(() => expect(screen.getByTestId("asset-position").textContent).toContain("2 of 2"));
  });

  it("lets Enter close a polygon drawn after a pose was selected", async () => {
    await selectAPoseThenArm("zone");
    expect(screen.queryByTestId("pose-inspector")).toBeNull();
    clickAt(400, 300);
    clickAt(500, 300);
    clickAt(500, 400);
    expect(screen.getByTestId("pending-polygon")).toBeTruthy();

    await userEvent.keyboard("{Enter}");
    expect(screen.queryByTestId("pending-polygon")).toBeNull();
    await userEvent.click(screen.getByTestId("next-asset"));
    await waitFor(() => expect(writes().some((one) => one.method === "POST")).toBe(true));
    const created = JSON.parse(writes().find((one) => one.method === "POST")!.body) as { label_class: string }[];
    expect(created.map((one) => one.label_class)).toEqual(["zone"]);
  });

  it("lets Escape take back a polygon draft after a pose was selected", async () => {
    await selectAPoseThenArm("zone");
    clickAt(400, 300);
    clickAt(500, 300);
    expect(screen.getByTestId("pending-polygon")).toBeTruthy();

    await userEvent.keyboard("{Escape}");
    expect(screen.queryByTestId("pending-polygon")).toBeNull();
  });

  it("leaves the mask tool's undo alone after a pose was corrected and selected", async () => {
    renderWithData(mount(<AnnotationPage jobId={JOB} />));
    await waitFor(() => expect(drawnGroups()).toHaveLength(3));
    await userEvent.click(screen.getByRole("button", { name: /^Person 1, person/ }));
    await userEvent.click(screen.getByTestId("pose-joint-1-visible"));
    await userEvent.click(screen.getByTestId("class-row-blob"));
    screen.getByTestId("annotator-root").focus();

    await userEvent.keyboard("{Control>}z{/Control}");
    await userEvent.click(screen.getByTestId("next-asset"));

    await waitFor(() => expect(sent.some((one) => one.method === "PATCH")).toBe(true));
    expect(JSON.parse(writes().find((one) => one.method === "PATCH")!.body)).toEqual([
      expect.objectContaining({ id: "kp-1", geometry: expect.objectContaining({ visibility: [2, 2, 0] }) }),
    ]);
  });
});

describe("placing a missing joint from the inspector (#1508)", () => {
  it("arms the keypoints tool for a class that also takes a box, and the next press places the joint", async () => {
    extra = [stored("kp-4", "athlete", POSE)];
    renderWithData(mount(<AnnotationPage jobId={JOB} />));
    await waitFor(() => expect(drawnGroups()).toHaveLength(4));

    await userEvent.click(screen.getByRole("button", { name: "Person 4, athlete" }));
    await userEvent.click(screen.getByTestId("pose-joint-place-2"));
    expect(screen.getByTestId("tool-keypoints").getAttribute("data-active")).toBe("true");
    expect(screen.getByTestId("tool-bbox").getAttribute("data-active")).toBe("false");
    expect(screen.getByTestId("pose-next-joint").textContent).toContain("knee");

    fireEvent.pointerDown(screen.getByTestId("annotator-pane"), { button: 0, pointerId: 1, clientX: 130, clientY: 310 });
    fireEvent.pointerUp(screen.getByTestId("annotator-pane"), { button: 0, pointerId: 1, clientX: 130, clientY: 310 });
    expect(screen.getByTestId("pose-joint-2").dataset["state"]).toBe("visible");
  });
});

describe("a locked person's row (#1508)", () => {
  it("says why it is locked in its accessible name", async () => {
    extra = [stored("kp-4", "person", { type: "keypoints", points: [[10, 10], [20, 20]], visibility: [2, 2] })];
    renderWithData(mount(<AnnotationPage jobId={JOB} />));
    await waitFor(() => expect(drawnGroups()).toHaveLength(4));

    const row = screen.getByRole("button", { name: /^Person 4, person, locked: / });
    expect(row.getAttribute("aria-label")).toMatch(/3/);
  });
});

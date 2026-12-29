/**
 * Autosave, over the wire.
 *
 * The page saves once the document has been still for `AUTOSAVE_MS`. What has to
 * stay true is about *which* requests leave and *when*, so this drives
 * `AnnotationPage` against a stub that behaves like the kernel — it keeps the
 * rows it is sent, mints its own ids, answers each write with what it stored —
 * and can hold a write open or refuse it.
 *
 * The document is changed through the panel (deleting an object, undoing it),
 * never by drawing: jsdom's `getBoundingClientRect` is all zeros, so a drag draws
 * nothing. The drawing path is the browser suite's (`e2e/annotate.spec.ts`).
 *
 * Fake timers that also follow real time (`shouldAdvanceTime`), so the query
 * layer's own scheduling runs as it does in a browser while the debounce is
 * stepped by hand.
 */

import { offersFrom } from "../testing/offers";
import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { JSX, ReactNode } from "react";

import { AUTOSAVE_MS, AnnotationPage } from "./AnnotationPage";
import { TooltipProvider } from "@robomous/ui-core";
import { renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { assetActions, assetWithheld, batchActions, jobActions } from "../testing/wire.fixtures.js";
import { deleteRow } from "../testing/rowMenu";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const BATCH = "22222222-2222-4222-8222-222222222222";
const JOB = "33333333-3333-4333-8333-333333333333";
const ASSET = "44444444-4444-4444-8444-444444444444";
const SECOND = "44444441-4444-4444-8444-444444444444";
const SOURCE = "55555555-5555-4555-8555-555555555555";

const SCHEMA = {
  project_id: PROJECT,
  version: 1,
  description: null,
  created_at: null,
  provenance: "curated",
  classes: [{ name: "vehicle", geometries: ["bbox"], color: null, attributes: [] }],
};

const SCAN_SCHEMA = {
  ...SCHEMA,
  classes: [{ name: "vehicle", geometries: ["cuboid_3d"], color: null, attributes: [] }],
};

interface Row {
  id: string;
  asset_id: string;
  label_class: string;
  schema_version: number;
  geometry: unknown;
  attributes: Record<string, unknown>;
  provenance: string;
  model_ref: string | null;
  confidence: number | null;
  job_id: string | null;
  inference: null;
}

function box(id: string, x: number): Row {
  return {
    id,
    asset_id: ASSET,
    label_class: "vehicle",
    schema_version: 1,
    geometry: { type: "bbox", x, y: 10, width: 40, height: 30 },
    attributes: {},
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: JOB,
    inference: null,
  };
}

function cuboid(id: string, x: number): Row {
  return { ...box(id, x), geometry: { type: "cuboid_3d", center: [x, 0, 0], size: [4, 2, 1.5], yaw: 0 } };
}

/** What the "server" holds. */
let stored: Row[] = [];
let modality: "image" | "point_cloud" = "image";
let minted = 0;
let progress = "unannotated";
/** Every write that left, in order. */
const writes: { method: string; path: string; url: string; body: string }[] = [];
/** When set, every annotation write refuses with this code. */
let refuse: string | null = null;
/** Methods whose next write is refused, stored with its reply lost, or the last thing the server answers. */
const failNext = new Map<string, "refused" | "unheard" | "last">();
/** Every frame's work is done, so the job can be finished. */
let settled = false;
/** Moves asked of the job and its frames, in order. */
const moves: string[] = [];
/** While set, no request is answered. */
let offline = false;
/** When set, the next annotation write waits until `release()` is called. */
let hold = false;
let release: () => void = () => {};

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

/** One ready connection that answers a click, so the suggest tool can be armed. */
const CONNECTION = {
  id: "66666666-6666-4666-8666-666666666666",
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
  offers: offersFrom(["point_suggest"], ["bbox", "polygon"]),
  download: null,
  integrity_check: null,
  weights_cache: null,
  created_at: "2026-08-08T00:00:00Z",
  updated_at: "2026-08-08T00:00:00Z",
};

/** What `POST /inference/suggest` answers: one box, declared as a box class gets. */
const SUGGESTION = {
  model_ref: "facebook/sam2-hiera-base-plus@main",
  confidence: 0.9,
  regions: [{ geometry: { type: "bbox", x: 200, y: 200, width: 50, height: 40 }, contour: [] }],
  applied: { tolerance: 1 },
  parameters: [],
};

function answer(path: string): unknown {
  if (path === "/inference/connections") return { items: [CONNECTION], total: 1 };
  if (path === `/jobs/${JOB}`) {
    return {
      id: JOB,
      batch_id: BATCH,
      state: "in_progress",
      asset_count: 2,
      allowed_actions: jobActions("in_progress", { batchState: "in_annotation", settled }),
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
  if (path.endsWith(`/sources/${SOURCE}`)) {
    return {
      id: SOURCE,
      project_id: PROJECT,
      kind: "point_cloud_directory",
      name: "sweeps",
      registered_at: "2026-11-01T00:00:00Z",
      frame: "lidar_flu",
      video: null,
    };
  }
  if (path.endsWith("/schema/versions/1")) return modality === "image" ? SCHEMA : SCAN_SCHEMA;
  if (path.endsWith("/assets")) {
    const items = [ASSET, SECOND].map((id, index) => ({
      id,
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
      source_id: modality === "image" ? null : SOURCE,
      ingested_at: null,
      job_id: JOB,
      progress,
      allowed_actions: assetActions(progress as never, { batchState: "in_annotation" }),
      annotation_count: 0,
      min_confidence: null,
      model_count: 0,
      unscored_model_count: 0,
      classes: [],
      model_classes: [],
      bulk_confirmed: false,
      withheld_actions: assetWithheld(progress as never, { batchState: "in_annotation" }),
      observed: [],
    }));
    return { items, total: items.length };
  }
  if (path.endsWith("/annotations")) {
    const assetId = path.split("/").at(-2);
    const mine = stored.filter((row) => row.asset_id === assetId);
    return { items: mine, total: mine.length };
  }
  if (path.endsWith("/progress")) {
    return { unannotated: 2, pre_labeled: 0, annotated: 0, skipped: 0, review_pending: 0, accepted: 0, total: 2 };
  }
  return { items: [], total: 0 };
}

/** The kernel's three writes, all-or-nothing, each answered with what it stored. */
function write(method: string, url: URL, body: string): Response {
  if (method === "DELETE") {
    const gone = new Set(url.searchParams.getAll("id"));
    if ([...gone].some((id) => !stored.some((row) => row.id === id))) {
      return json({ code: "ANNOTATION_NOT_FOUND", message: "no such annotation" }, 404);
    }
    stored = stored.filter((row) => !gone.has(row.id));
    return new Response(null, { status: 204 });
  }
  const sentRows = JSON.parse(body) as Row[];
  if (method === "PATCH") {
    if (sentRows.some((row) => !stored.some((one) => one.id === row.id))) {
      return json({ code: "ANNOTATION_NOT_FOUND", message: "no such annotation" }, 404);
    }
    const kept = sentRows.map((row) => ({ ...(stored.find((one) => one.id === row.id) as Row), ...row }));
    stored = stored.map((row) => kept.find((one) => one.id === row.id) ?? row);
    return json({ items: kept, total: kept.length });
  }
  const created = sentRows.map((row) => ({
    ...row,
    id: `server-${(minted += 1)}`,
    schema_version: 1,
    job_id: JOB,
    inference: null,
  }));
  stored.push(...created);
  return json({ items: created, total: created.length }, 201);
}

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  stored = [box("a", 10), box("b", 100)];
  modality = "image";
  minted = 0;
  progress = "unannotated";
  writes.length = 0;
  refuse = null;
  failNext.clear();
  offline = false;
  settled = false;
  moves.length = 0;
  hold = false;
  vi.stubGlobal("matchMedia", (query: string) => ({
    media: query,
    matches: true,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
  stubResizeObserver();
  vi.stubGlobal("fetch", async (request: Request) => {
    const url = new URL(request.url);
    const path = url.pathname;
    if (offline) throw new TypeError("connection refused");
    if (request.method === "GET") return json(answer(path));
    const body = await request.clone().text();
    if (path === "/inference/suggest") return json(SUGGESTION);
    if (path.endsWith("/annotations")) {
      writes.push({ method: request.method, path, url: request.url, body });
      if (refuse !== null) return json({ code: refuse, message: "refused" }, 409);
      if (hold) {
        hold = false;
        await new Promise<void>((resolve) => {
          release = resolve;
        });
      }
      const failure = failNext.get(request.method);
      failNext.delete(request.method);
      if (failure === "refused") return json({ code: "MISSING_REQUIRED_ATTRIBUTE", message: "refused" }, 422);
      const answered = write(request.method, url, body);
      if (failure === "unheard") throw new TypeError("connection reset");
      if (failure === "last") offline = true;
      return answered;
    }
    moves.push(`${request.method} ${path}`);
    return json({});
  });
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  globalThis.sessionStorage.clear();
});

function mount(node: ReactNode): JSX.Element {
  return <TooltipProvider>{node}</TooltipProvider>;
}

const user = userEvent.setup({ advanceTimers: (ms) => vi.advanceTimersByTime(ms) });

async function open(readOnly = false): Promise<void> {
  renderWithData(mount(<AnnotationPage jobId={JOB} />));
  await screen.findByTestId("annotation-page");
  await screen.findByTestId(readOnly ? "readonly-banner" : "object-menu-0");
}

/** Step the clock, letting React and the query layer catch up. */
async function wait(ms: number): Promise<void> {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

function saveState(): string | null {
  return screen.getByTestId("save-state").getAttribute("data-state");
}

/** The pill before there is anything to say: present, idle, unannounced. */
function expectQuiet(): void {
  const pill = screen.getByTestId("save-state");
  expect(pill.getAttribute("data-state")).toBe("idle");
  expect(pill.getAttribute("aria-hidden")).toBe("true");
  expect(pill.textContent).toBe("");
}

describe("autosave", () => {
  it("waits for the document to be still, then sends what changed", async () => {
    await open();
    // Nothing to say on arrival: `All saved` claims a save, and none has happened
    // (#1063). The pill is mounted — so the header does not shift when it speaks —
    // but idle, hidden from the accessibility tree and announcing nothing.
    expectQuiet();

    await deleteRow(user, 0);
    expect(saveState()).toBe("edited");
    await wait(AUTOSAVE_MS - 100);
    expect(writes).toEqual([]);

    await wait(200);
    await waitFor(() => expect(writes.map((one) => one.method)).toEqual(["DELETE"]));
    expect(new URL(writes[0]!.url).searchParams.getAll("id")).toEqual(["a"]);
    await waitFor(() => expect(saveState()).toBe("saved"));
    // The element's text is the current word alone; the others are drawn from
    // an attribute, so they share its width without being read.
    expect(screen.getByTestId("save-state").textContent).toBe("All saved");
  });

  it("restarts the wait on every change, so a run of edits is one save", async () => {
    await open();

    await deleteRow(user, 0);
    await wait(AUTOSAVE_MS - 400);
    await deleteRow(user, 0);
    await wait(AUTOSAVE_MS - 400);
    expect(writes).toEqual([]);

    await wait(500);
    await waitFor(() => expect(writes).toHaveLength(1));
    expect(new URL(writes[0]!.url).searchParams.getAll("id").sort()).toEqual(["a", "b"]);
  });

  it("keeps an edit made while a save is out, through the refetch that follows it", async () => {
    // The structure this guards against: the page used to rebuild its document
    // from every read, and every save is followed by one. A delete made while the
    // first save was out would come back from the server's copy.
    await open();
    hold = true;

    await deleteRow(user, 0);
    await wait(AUTOSAVE_MS + 50);
    await waitFor(() => expect(writes).toHaveLength(1));
    expect(saveState()).toBe("saving");

    // The second edit, while the first save is still out.
    await deleteRow(user, 0);
    expect(screen.getByTestId("object-count").textContent).toBe("0");

    await act(async () => {
      release();
    });
    // The save landed and its refetch answers `b` — still on the server.
    await wait(100);
    expect(screen.getByTestId("object-count").textContent).toBe("0");
    expect(saveState()).toBe("edited");

    await wait(AUTOSAVE_MS + 50);
    await waitFor(() => expect(writes).toHaveLength(2));
    expect(new URL(writes[1]!.url).searchParams.getAll("id")).toEqual(["b"]);
    await waitFor(() => expect(saveState()).toBe("saved"));
    expect(stored).toEqual([]);
    expect(screen.getByTestId("object-count").textContent).toBe("0");
  });

  it("stores a shape again under the server's id when an undo brings it back mid-save", async () => {
    // The other direction: an undo while the delete is out. The server no longer
    // holds `a`, so the next save creates it — and the delete after that must
    // address the id the server minted, never the local one.
    await open();
    hold = true;

    await deleteRow(user, 0);
    await wait(AUTOSAVE_MS + 50);
    await waitFor(() => expect(writes).toHaveLength(1));

    await user.click(screen.getByTestId("tool-undo"));
    expect(screen.getByTestId("object-count").textContent).toBe("2");
    await act(async () => {
      release();
    });
    await wait(AUTOSAVE_MS + 100);
    await waitFor(() => expect(writes.map((one) => one.method)).toEqual(["DELETE", "POST"]));
    await waitFor(() => expect(saveState()).toBe("saved"));
    expect(stored.map((row) => row.id).sort()).toEqual(["b", "server-1"]);
    // Nothing was lost locally either, and the history survived the save.
    expect(screen.getByTestId("object-count").textContent).toBe("2");
    // The delete is still there to redo: a save no longer empties the history.
    expect(screen.getByTestId("tool-redo").getAttribute("aria-disabled")).toBeNull();

    await user.click(screen.getByTestId("tool-redo"));
    await wait(AUTOSAVE_MS + 100);
    await waitFor(() => expect(writes).toHaveLength(3));
    expect(new URL(writes[2]!.url).searchParams.getAll("id")).toEqual(["server-1"]);
  });

  it("does not retry a refused save on a timer — it waits for the next change", async () => {
    refuse = "ASSET_NOT_WRITABLE";
    await open();

    await deleteRow(user, 0);
    await wait(AUTOSAVE_MS + 50);
    await waitFor(() => expect(writes).toHaveLength(1));
    expect(await screen.findByTestId("save-refusal")).toBeDefined();
    await waitFor(() => expect(saveState()).toBe("failed"));
    expect(screen.getByTestId("save-state").textContent).toBe("Not saved");

    await wait(AUTOSAVE_MS * 5);
    expect(writes).toHaveLength(1);

    await deleteRow(user, 0);
    await wait(AUTOSAVE_MS + 50);
    await waitFor(() => expect(writes).toHaveLength(2));
  });

  describe("when a save fails part-way", () => {
    const methods = (): string[] => writes.map((one) => one.method);
    const xs = (): number[] => stored.map((row) => (row.geometry as { x: number }).x).sort((a, b) => a - b);

    /** One unsaved save that deletes `a` and creates a copy of `b`. */
    async function deleteAndPaste(): Promise<void> {
      await open();
      await user.click(await screen.findByTestId("object-select-1"));
      screen.getByTestId("annotator-root").focus();
      await user.keyboard("{Control>}c{/Control}");
      await deleteRow(user, 0);
      screen.getByTestId("annotator-root").focus();
      await user.keyboard("{Control>}v{/Control}");
      await waitFor(() => expect(screen.getByTestId("object-count").textContent).toBe("2"));
    }

    async function autosave(): Promise<void> {
      await wait(AUTOSAVE_MS + 100);
    }

    async function saveNow(): Promise<void> {
      screen.getByTestId("annotator-root").focus();
      await user.keyboard("{Control>}s{/Control}");
      await wait(100);
    }

    it("sends only what is still missing once the deletion landed", async () => {
      failNext.set("POST", "refused");
      await deleteAndPaste();
      await autosave();
      await waitFor(() => expect(saveState()).toBe("failed"));
      expect(methods()).toEqual(["DELETE", "POST"]);

      await saveNow();
      await waitFor(() => expect(saveState()).toBe("saved"));
      expect(methods()).toEqual(["DELETE", "POST", "POST"]);
      expect(stored.map((row) => row.id)).toEqual(["b", "server-1"]);
      expect(screen.queryByTestId("save-refusal")).toBeNull();
    });

    it("stores the deleted label again when both edits are undone", async () => {
      failNext.set("POST", "refused");
      await deleteAndPaste();
      await autosave();
      await waitFor(() => expect(saveState()).toBe("failed"));

      await user.click(screen.getByTestId("tool-undo"));
      await user.click(screen.getByTestId("tool-undo"));
      expect(saveState()).not.toBe("saved");
      await autosave();
      await waitFor(() => expect(saveState()).toBe("saved"));
      expect(xs()).toEqual([10, 100]);
    });

    it("drops the refusal when undoing it leaves nothing to save", async () => {
      refuse = "ASSET_NOT_WRITABLE";
      await open();
      await deleteRow(user, 0);
      await autosave();
      expect(await screen.findByTestId("save-refusal")).toBeDefined();

      await user.click(screen.getByTestId("tool-undo"));
      await autosave();
      await waitFor(() => expect(saveState()).toBe("saved"));
      expect(screen.queryByTestId("save-refusal")).toBeNull();
      expect(writes).toHaveLength(1);
    });

    it("takes a deletion whose reply was lost as done, and moves on", async () => {
      failNext.set("DELETE", "unheard");
      await open();
      await deleteRow(user, 0);
      await autosave();
      await waitFor(() => expect(saveState()).toBe("failed"));

      await user.click(screen.getByTestId("next-asset"));
      await waitFor(() =>
        expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(SECOND),
      );
      expect(methods()).toEqual(["DELETE"]);
      expect(stored.map((row) => row.id)).toEqual(["b"]);
    });

    it("does not read as saved when a deletion whose reply was lost is undone, and restores the label", async () => {
      failNext.set("DELETE", "unheard");
      await open();
      await deleteRow(user, 0);
      await autosave();
      await waitFor(() => expect(saveState()).toBe("failed"));

      await user.click(screen.getByTestId("tool-undo"));
      expect(saveState()).toBe("failed");
      await autosave();
      await waitFor(() => expect(saveState()).toBe("saved"));
      expect(xs()).toEqual([10, 100]);
    });

    it("puts back an edit whose reply was lost when it is undone", async () => {
      failNext.set("PATCH", "unheard");
      await open();
      await user.click(await screen.findByTestId("object-select-0"));
      await user.click(await screen.findByTestId("precision-nudge-right"));
      await autosave();
      await waitFor(() => expect(saveState()).toBe("failed"));
      expect(xs()).toEqual([11, 100]);

      await user.click(screen.getByTestId("tool-undo"));
      await autosave();
      await waitFor(() => expect(saveState()).toBe("saved"));
      expect(xs()).toEqual([10, 100]);
    });

    it("does not store a shape twice when the reply to its creation was lost", async () => {
      failNext.set("POST", "unheard");
      await deleteAndPaste();
      await autosave();
      await waitFor(() => expect(saveState()).toBe("failed"));

      await saveNow();
      await waitFor(() => expect(saveState()).toBe("saved"));
      expect(methods()).toEqual(["DELETE", "POST"]);
      expect(stored.map((row) => row.id)).toEqual(["b", "server-1"]);
    });

    it("stores only the shape that is missing when a creation whose reply was lost is found in part", async () => {
      failNext.set("POST", "unheard");
      await deleteAndPaste();
      await user.keyboard("{Control>}v{/Control}");
      await waitFor(() => expect(screen.getByTestId("object-count").textContent).toBe("3"));
      await autosave();
      await waitFor(() => expect(saveState()).toBe("failed"));
      expect(stored).toHaveLength(3);
      stored = stored.filter((row) => row.id !== "server-1");

      await saveNow();
      await waitFor(() => expect(saveState()).toBe("saved"));
      expect(stored.map((row) => row.id)).toEqual(["b", "server-2", "server-3"]);
    });

    it("keeps the unsaved work on screen when the server stops answering after the deletion", async () => {
      failNext.set("DELETE", "last");
      await deleteAndPaste();
      await autosave();
      await waitFor(() => expect(saveState()).toBe("failed"));
      await wait(500);
      expect(screen.getByTestId("object-count").textContent).toBe("2");

      offline = false;
      await saveNow();
      await waitFor(() => expect(saveState()).toBe("saved"));
      expect(stored.map((row) => row.id)).toEqual(["b", "server-1"]);
    });

    it("still deletes the rest when one of the labels is already gone", async () => {
      await open();
      stored = stored.filter((row) => row.id !== "a");
      await deleteRow(user, 0);
      await deleteRow(user, 0);
      await autosave();
      await waitFor(() => expect(saveState()).toBe("saved"));
      expect(stored).toEqual([]);
      expect(screen.queryByTestId("save-refusal")).toBeNull();
    });
  });

  describe("when a label edited here was deleted elsewhere", () => {
    const methods = (): string[] => writes.map((one) => one.method);
    const xs = (): number[] => stored.map((row) => (row.geometry as { x: number }).x);
    const deletedElsewhere = (...ids: string[]): void => {
      stored = stored.filter((row) => !ids.includes(row.id));
    };

    async function nudge(row: number): Promise<void> {
      await user.click(await screen.findByTestId(`object-select-${row}`));
      await user.click(await screen.findByTestId("precision-nudge-right"));
    }

    async function pasteCopyOf(row: number): Promise<void> {
      await user.click(await screen.findByTestId(`object-select-${row}`));
      screen.getByTestId("annotator-root").focus();
      await user.keyboard("{Control>}c{/Control}{Control>}v{/Control}");
    }

    const asked = (): Promise<HTMLElement> => screen.findByTestId("deleted-elsewhere");

    it("saves the rest of the frame and asks about the label", async () => {
      await open();
      deletedElsewhere("a");
      await nudge(0);
      await pasteCopyOf(1);
      await wait(AUTOSAVE_MS + 100);

      expect((await asked()).textContent).toContain("vehicle 1");
      expect(methods()).toEqual(["PATCH", "POST"]);
      expect(stored.map((row) => row.id)).toEqual(["b", "server-1"]);
      expect(saveState()).toBe("failed");
      expect(screen.queryByTestId("save-refusal")).toBeNull();

      await wait(AUTOSAVE_MS * 3);
      expect(writes).toHaveLength(2);
    });

    it("drops the label, lets the frame go, and asks again when the drop is undone", async () => {
      await open();
      deletedElsewhere("a");
      await nudge(0);
      await wait(AUTOSAVE_MS + 100);
      await asked();

      await user.click(screen.getByTestId("deleted-elsewhere-drop"));
      await waitFor(() => expect(saveState()).toBe("saved"));
      expect(screen.queryByTestId("deleted-elsewhere")).toBeNull();
      expect(screen.getByTestId("object-count").textContent).toBe("1");

      await user.click(screen.getByTestId("tool-undo"));
      await asked();
      expect(saveState()).toBe("failed");

      await user.click(screen.getByTestId("deleted-elsewhere-drop"));
      await user.click(screen.getByTestId("next-asset"));
      await waitFor(() =>
        expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(SECOND),
      );
      expect(methods()).toEqual(["PATCH"]);
      expect(stored.map((row) => row.id)).toEqual(["b"]);
    });

    it("stores the label again as it was edited, once", async () => {
      await open();
      deletedElsewhere("a");
      await nudge(0);
      await wait(AUTOSAVE_MS + 100);
      await asked();

      await user.click(screen.getByTestId("deleted-elsewhere-restore"));
      await waitFor(() => expect(saveState()).toBe("saved"));
      await wait(AUTOSAVE_MS * 2);
      expect(methods()).toEqual(["PATCH", "POST"]);
      expect(xs()).toEqual([100, 11]);
      expect(screen.queryByTestId("deleted-elsewhere")).toBeNull();
    });

    it("stays on the frame when leaving it is what finds the deletion", async () => {
      await open();
      deletedElsewhere("a");
      await nudge(0);
      await user.click(screen.getByTestId("next-asset"));
      await asked();
      await wait(200);
      expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(ASSET);
    });

    it("does not read as saved when the edit is undone while the label is still drawn", async () => {
      await open();
      deletedElsewhere("a");
      await nudge(0);
      await wait(AUTOSAVE_MS + 100);
      await asked();

      await user.click(screen.getByTestId("tool-undo"));
      await wait(AUTOSAVE_MS + 100);
      expect(screen.getByTestId("object-count").textContent).toBe("2");
      expect(saveState()).toBe("failed");
      expect(screen.getByTestId("deleted-elsewhere")).toBeDefined();
    });

    it("asks about a label that was created on this page", async () => {
      await open();
      await pasteCopyOf(1);
      await wait(AUTOSAVE_MS + 100);
      await waitFor(() => expect(saveState()).toBe("saved"));
      hold = true;
      await user.click(screen.getByTestId("precision-nudge-right"));
      await wait(AUTOSAVE_MS + 100);
      deletedElsewhere("server-1");
      release();

      await asked();
      await user.click(screen.getByTestId("deleted-elsewhere-restore"));
      await waitFor(() => expect(saveState()).toBe("saved"));
      expect(stored.map((row) => row.id)).toEqual(["a", "b", "server-2"]);
    });

    it("settles a deletion and an edit that were both overtaken in one save", async () => {
      await open();
      deletedElsewhere("a", "b");
      await nudge(1);
      await deleteRow(user, 0);
      await pasteCopyOf(0);
      await wait(AUTOSAVE_MS + 100);

      await asked();
      expect(methods()).toEqual(["DELETE", "PATCH", "POST"]);
      expect(stored.map((row) => row.id)).toEqual(["server-1"]);
    });

    it("clears the untouched labels that were deleted with it once the question is answered", async () => {
      await open();
      deletedElsewhere("a", "b");
      await nudge(0);
      await wait(AUTOSAVE_MS + 100);
      await asked();
      await wait(100);

      await user.click(screen.getByTestId("deleted-elsewhere-drop"));
      await waitFor(() => expect(screen.queryAllByTestId(/^object-select-/)).toHaveLength(0));
      expect(saveState()).toBe("saved");
      expect(stored).toEqual([]);
    });

    it("uncovers the question when a move in the job's review is what waits on it", async () => {
      await open();
      deletedElsewhere("a");
      await nudge(0);
      await wait(AUTOSAVE_MS + 100);
      await asked();
      screen.getByTestId("annotator-root").focus();
      await user.keyboard("r");
      await user.click((await screen.findAllByTestId(/^review-skip/))[0]!);
      await waitFor(() => expect(screen.queryByTestId("job-review")).toBeNull());
      expect(screen.getByTestId("deleted-elsewhere")).toBeDefined();
      expect(moves).toEqual([]);
    });

    it("clears an untouched label that several overtaken edits were saved around", async () => {
      stored.push(box("c", 200));
      await open();
      deletedElsewhere("a", "b", "c");
      await nudge(0);
      await wait(AUTOSAVE_MS + 100);
      await asked();
      await nudge(1);
      await wait(AUTOSAVE_MS + 100);
      await waitFor(() => expect(screen.getByTestId("deleted-elsewhere").textContent).toContain("vehicle 1, vehicle 2"));

      await user.click(screen.getByTestId("deleted-elsewhere-drop"));
      await waitFor(() => expect(screen.queryAllByTestId(/^object-select-/)).toHaveLength(0));
      expect(saveState()).toBe("saved");
    });

    it("saves before finishing the job, and does not finish it while the question is open", async () => {
      settled = true;
      progress = "annotated";
      await open();
      deletedElsewhere("a");
      await nudge(0);
      screen.getByTestId("annotator-root").focus();
      await user.keyboard("r");
      await user.click(await screen.findByTestId("finish-job"));
      await asked();
      await waitFor(() => expect(screen.queryByTestId("job-review")).toBeNull());
      expect(moves).toEqual([]);

      await user.click(screen.getByTestId("deleted-elsewhere-drop"));
      screen.getByTestId("annotator-root").focus();
      await user.keyboard("r");
      await user.click(await screen.findByTestId("finish-job"));
      await waitFor(() => expect(moves).toEqual([`POST /jobs/${JOB}/complete`]));
    });
  });

  it("holds while a gesture is in flight on the canvas", async () => {
    await open();
    await deleteRow(user, 0);

    // A press that has not been released: the machine is mid-gesture.
    fireEvent.pointerDown(screen.getByTestId("annotator-pane"), {
      button: 0,
      clientX: 500,
      clientY: 400,
      pointerId: 1,
    });
    await wait(AUTOSAVE_MS * 3);
    expect(writes).toEqual([]);
    // The wait ran out and is held, and the page says so.
    expect(screen.getByTestId("save-state").getAttribute("data-autosave")).toBe("held");

    fireEvent.pointerUp(screen.getByTestId("annotator-pane"), {
      button: 0,
      clientX: 500,
      clientY: 400,
      pointerId: 1,
    });
    // Held, not restarted: the save goes as soon as the gesture lets go.
    await wait(50);
    await waitFor(() => expect(writes).toHaveLength(1));
  });

  describe("while a suggestion waits to be accepted", () => {
    /** A proposal on screen, then an unsaved edit: one made before the click is saved by the click itself. */
    async function proposeThenEdit(): Promise<void> {
      await open();
      await user.click(screen.getByTestId("tool-suggest"));
      await screen.findByTestId("suggest-idle");
      fireEvent.pointerDown(screen.getByTestId("annotator-pane"), {
        button: 0,
        clientX: 100,
        clientY: 100,
        pointerId: 1,
      });
      await screen.findByTestId("suggest-accept");
      await deleteRow(user, 0);
    }

    it("holds the save, and sends it once the proposal is accepted", async () => {
      await proposeThenEdit();

      // The proposal is a decision still being made, like a drag: a save now
      // would be a write somebody is in the middle of changing their mind about.
      await wait(AUTOSAVE_MS * 3);
      expect(writes).toEqual([]);
      expect(screen.getByTestId("save-state").getAttribute("data-autosave")).toBe("held");

      await user.click(screen.getByTestId("suggest-accept"));
      await wait(AUTOSAVE_MS + 100);

      // One save, carrying both the edit and the shape accepted.
      await waitFor(() => expect(writes.map((one) => one.method).sort()).toEqual(["DELETE", "POST"]));
      const created = JSON.parse(writes.find((one) => one.method === "POST")!.body) as Row[];
      expect(created.map((row) => row.provenance)).toEqual(["model"]);
      await waitFor(() => expect(saveState()).toBe("saved"));
    });

    it("holds the save, and sends it once the proposal is discarded", async () => {
      await proposeThenEdit();

      await wait(AUTOSAVE_MS * 3);
      expect(writes).toEqual([]);

      await user.click(screen.getByTestId("suggest-discard"));
      // Held, not restarted: nothing changed in the document, so the save that
      // was waiting goes as soon as nothing is pending — and holds only the edit.
      await wait(50);
      await waitFor(() => expect(writes.map((one) => one.method)).toEqual(["DELETE"]));
      expect(screen.queryByTestId("suggestion-shape")).toBeNull();
    });
  });

  it("saves at once on mod+s, without waiting", async () => {
    await open();
    await deleteRow(user, 0);

    screen.getByTestId("annotator-root").focus();
    await user.keyboard("{Control>}s{/Control}");

    await waitFor(() => expect(writes).toHaveLength(1));
  });

  it("saves first and at once when the frame changes", async () => {
    await open();
    await deleteRow(user, 0);

    await user.click(screen.getByTestId("next-asset"));

    await waitFor(() => expect(writes).toHaveLength(1));
    await waitFor(() =>
      expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(SECOND),
    );
  });

  it("keeps the drawing tool through its own save and the refetch that follows", async () => {
    await open();
    await user.click(screen.getByTestId("tool-bbox"));
    await deleteRow(user, 0);

    await wait(AUTOSAVE_MS + 100);
    await waitFor(() => expect(saveState()).toBe("saved"));

    expect(screen.getByTestId("tool-bbox").getAttribute("data-active")).toBe("true");
    expect(screen.getByTestId("class-row-vehicle").getAttribute("data-selected")).toBe("true");
  });

  it("keeps the drawing tool and the unsaved edit when a refused save blocks the frame change", async () => {
    refuse = "ASSET_NOT_WRITABLE";
    await open();
    await user.click(screen.getByTestId("tool-bbox"));
    await deleteRow(user, 0);

    await user.click(screen.getByTestId("next-asset"));

    await waitFor(() => expect(saveState()).toBe("failed"));
    expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(ASSET);
    expect(screen.getByTestId("tool-bbox").getAttribute("data-active")).toBe("true");
    expect(screen.getByTestId("class-row-vehicle").getAttribute("data-selected")).toBe("true");
    expect(screen.getByTestId("object-count").textContent).toBe("1");
  });

  it("still pastes on the next frame what was copied on this one, though the tool went back to Select", async () => {
    await open();
    await user.click(screen.getByTestId("tool-bbox"));
    await user.click(await screen.findByTestId("object-select-0"));
    screen.getByTestId("annotator-root").focus();
    await user.keyboard("{Control>}c{/Control}");

    await user.click(screen.getByTestId("next-asset"));
    await waitFor(() =>
      expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(SECOND),
    );
    expect(screen.getByTestId("tool-select").getAttribute("data-active")).toBe("true");
    expect(screen.getByTestId("object-count").textContent).toBe("0");

    screen.getByTestId("annotator-root").focus();
    await user.keyboard("{Control>}v{/Control}");
    await waitFor(() => expect(screen.getByTestId("object-count").textContent).toBe("1"));
  });

  it("saves a precision nudge first and at once when the frame changes, as a patch of its geometry", async () => {
    await open();
    await user.click(await screen.findByTestId("object-select-0"));
    await user.click(await screen.findByTestId("precision-nudge-right"));
    expect(saveState()).toBe("edited");
    expect(writes).toEqual([]);

    await user.click(screen.getByTestId("next-asset"));

    await waitFor(() => expect(writes.map((one) => one.method)).toEqual(["PATCH"]));
    const [sent] = JSON.parse(writes[0]!.body) as Row[];
    expect(sent).toMatchObject({ id: "a", geometry: { type: "bbox", x: 11, y: 10, width: 40, height: 30 } });
    await waitFor(() =>
      expect(screen.getByTestId("annotation-page").getAttribute("data-asset")).toBe(SECOND),
    );
  });

  it("on a scan, saves every edit to its labels on its own, not only the first", async () => {
    modality = "point_cloud";
    stored = [cuboid("a", 0), cuboid("b", 10)];
    await open();

    await deleteRow(user, 0);
    await wait(AUTOSAVE_MS + 50);
    await waitFor(() => expect(writes).toHaveLength(1));
    await waitFor(() => expect(saveState()).toBe("saved"));

    await deleteRow(user, 0);
    expect(saveState()).toBe("edited");
    await wait(AUTOSAVE_MS + 50);
    await waitFor(() => expect(writes).toHaveLength(2));
    expect(new URL(writes[1]!.url).searchParams.getAll("id")).toEqual(["b"]);
    await waitFor(() => expect(saveState()).toBe("saved"));
    expect(stored).toEqual([]);
  });

  it("on a scan, the context bar's undo and redo name the step they take", async () => {
    modality = "point_cloud";
    stored = [cuboid("a", 0), cuboid("b", 10)];
    await open();
    expect(screen.getByTestId("tool-undo").getAttribute("aria-label")).toBe("Nothing to undo");

    await deleteRow(user, 0);
    expect(screen.getByTestId("tool-undo").getAttribute("aria-label")).toBe("Undo delete");
    await user.click(screen.getByTestId("tool-undo"));
    expect(screen.getByTestId("tool-redo").getAttribute("aria-label")).toBe("Redo delete");
  });

  it("never saves a read-only frame", async () => {
    progress = "accepted";
    await open(true);

    await wait(AUTOSAVE_MS * 3);
    expect(writes).toEqual([]);
    expectQuiet();
  });
});

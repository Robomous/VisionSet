/**
 * The Overview's project-wide auto-label, opened from the line over the Batches
 * table (`AutoLabel.tsx`): offered off the wire, the checklist defaults to what
 * has work, and the POST carries exactly what was checked.
 *
 * Reuses the fetch-stub harness `preLabel.test.tsx` established — `on`, `mount`,
 * a `handlers` array consulted in registration order — copied rather than shared,
 * so the two suites stay independent files.
 */

import { CLASSIFY_OFFERS, withOffers } from "../testing/offers";
import { screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { clearPrefs } from "../data/prefs";
import { OverviewPanel } from "./OverviewPanel";
import { renderWithData } from "../testing/dataHarness";
import { batchActions } from "../testing/wire.fixtures.js";
import type { Connection } from "../data/inferenceQueries";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const OPEN = "22222222-2222-4222-8222-222222222222";
const OPEN_EMPTY = "33333333-3333-4333-8333-333333333333";
const DRAFT = "44444444-4444-4444-8444-444444444444";
const JOB = "55555555-5555-4555-8555-555555555555";
const JOB_2 = "66666666-6666-4666-8666-666666666666";

type Answer = { status: number; body?: unknown };
let handlers: ((request: Request) => Answer | undefined)[] = [];
const sent: Request[] = [];

beforeEach(() => {
  handlers = [];
  sent.length = 0;
  vi.stubGlobal("fetch", async (request: Request) => {
    sent.push(request);
    for (const handler of handlers) {
      const answer = handler(request);
      if (answer !== undefined) {
        return new Response(answer.status === 204 ? null : JSON.stringify(answer.body ?? null), {
          status: answer.status,
          headers: { "content-type": "application/json" },
        });
      }
    }
    return new Response(JSON.stringify({ code: "NO_STUB", message: request.url }), {
      status: 500,
      headers: { "content-type": "application/json" },
    });
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
  globalThis.sessionStorage.clear();
  // "Not now" is remembered per project; no test inherits the last one's.
  clearPrefs();
});

function on(method: string, pattern: RegExp, answer: Answer): void {
  handlers.push((request) =>
    request.method === method && pattern.test(new URL(request.url).pathname) ? answer : undefined,
  );
}

const NO_PROGRESS = {
  unannotated: 0,
  pre_labeled: 0,
  annotated: 0,
  skipped: 0,
  review_pending: 0,
  accepted: 0,
  total: 0,
};

/** A full `ConnectionOut`, on `models.test.tsx`'s fixture — every field the check reads. */
function connectionOf(overrides: Partial<Connection> = {}): Connection {
  return withOffers({
    id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
    name: "detector",
    connection_type: "local",
    model_id: "some/grounding-model",
    model_revision: "main",
    device: "cuda",
    precision: "fp16",
    endpoint_url: null,
    provider_id: "sam",
    credential_env: null,
    origin: "huggingface",
    setup_state: "ready",
    allowed_actions: ["update", "delete"],
    capabilities: ["text_detect"],
    produces: ["bbox", "polygon"],
    download: null,
    integrity_check: null,
    weights_cache: null,
    created_at: "2026-08-08T00:00:00Z",
    updated_at: "2026-08-08T00:00:00Z",
    ...overrides,
  });
}

function batch(id: string, name: string, state: "in_annotation" | "draft", unannotated: number) {
  return {
    id,
    project_id: PROJECT,
    name,
    state,
    schema_version: state === "draft" ? null : 1,
    asset_count: 10,
    progress: { ...NO_PROGRESS, total: 10, unannotated },
    allowed_actions: batchActions(state, { settled: unannotated === 0 }),
    modalities: ["image"],
    promoted_asset_count: 0,
    parent_batch_id: null,
    pre_label_run: null,
  };
}

/**
 * A full `PreLabelPlanOut`, answered from the selection the request carries the
 * way the server does: `produces` is the selection, and a polygon-only class is
 * left out once polygons are.
 */
function planFor(request: Request): Answer {
  const selected = new URL(request.url).searchParams.getAll("geometries");
  const produces = selected.length === 0 ? ["bbox", "polygon"] : selected;
  const lane = produces.includes("polygon") ? [] : [{ name: "lane", reasons: ["no_producible_geometry"], conflicts_with: [] }];
  return {
    status: 200,
    body: {
      schema_version: 1,
      asked_classes: produces.includes("polygon") ? ["person", "lane"] : ["person"],
      schema_pinned: true,
      produces,
      excluded_classes: [{ name: "vehicle", reasons: ["required_attribute"], conflicts_with: [] }, ...lane],
      prompt: "text_detect",
      tasks: ["detect"],
      class_geometries: [],
    },
  };
}

function stubBatches(items: unknown[], connections: readonly Connection[] = [connectionOf()]): void {
  // The Overview draws the batches panel only for a project that has images.
  on("GET", /\/stats$/, {
    status: 200,
    body: {
      project_id: PROJECT,
      asset_count: 8,
      annotated_asset_count: 0,
      annotation_count: 0,
      class_count: 0,
      annotated_pct: 0,
      classes: [],
    },
  });
  on("GET", new RegExp(`/projects/${PROJECT}/batches$`), {
    status: 200,
    body: { items, total: items.length },
  });
  on("GET", /\/inference\/connections$/, {
    status: 200,
    body: { items: connections, total: connections.length },
  });
  handlers.push((request) =>
    request.method === "GET" && /\/pre-label$/.test(new URL(request.url).pathname)
      ? planFor(request)
      : undefined,
  );
}

function renderBatches(): void {
  renderWithData(<OverviewPanel projectId={PROJECT} />);
}

/** A full `BackgroundJobOut`, the shape every `PreLabelFanOutItemOut.job` carries. */
function jobOf(id: string) {
  return {
    id,
    type: "annotation.pre_label",
    state: "queued",
    processed: 0,
    total: 8,
    failures: [],
    error: null,
    error_code: null,
    result: {},
    cancel_requested: false,
    attempt: 0,
    created_at: "2026-08-21T00:00:00Z",
    started_at: null,
    finished_at: null,
  };
}

/** The text an element renders, for the assertions jest-dom would otherwise carry. */
function textOf(element: HTMLElement): string {
  return element.textContent ?? "";
}

it("offers the project launch only when some batch declares pre_label", async () => {
  stubBatches([batch(DRAFT, "draft-01", "draft", 0)]);
  renderBatches();
  await screen.findByTestId("overview-batches");
  expect(screen.queryByTestId("project-prelabel")).toBeNull();
  // The line stays closed: no row, nothing to reach.
  expect(screen.getByTestId("prelabel-offer").dataset.state).toBe("closed");
});

it("checks every open batch with untouched assets by default and posts exactly those", async () => {
  stubBatches([
    batch(OPEN, "drive-01", "in_annotation", 8),
    batch(OPEN_EMPTY, "drive-02", "in_annotation", 0),
    batch(DRAFT, "draft-01", "draft", 0),
  ]);
  on("POST", new RegExp(`/projects/${PROJECT}/batches/pre-label$`), {
    status: 202,
    body: {
      items: [
        {
          batch_id: OPEN,
          batch_name: "drive-01",
          annotation_job_id: "77777777-7777-4777-8777-777777777777",
          joined: false,
          job: {
            id: JOB,
            type: "annotation.pre_label",
            state: "queued",
            processed: 0,
            total: 8,
            failures: [],
            error: null,
            error_code: null,
            result: {},
            cancel_requested: false,
            attempt: 0,
            created_at: "2026-08-21T00:00:00Z",
            started_at: null,
            finished_at: null,
          },
        },
      ],
      total: 1,
    },
  });
  renderBatches();
  await userEvent.click(await screen.findByTestId("prelabel-offer-start"));
  const dialog = await screen.findByTestId("project-prelabel-dialog");
  expect(dialog).toBeTruthy();
  expect((screen.getByTestId(`prelabel-pick-${OPEN}`) as HTMLInputElement).checked).toBe(true);
  expect((screen.getByTestId(`prelabel-pick-${OPEN_EMPTY}`) as HTMLInputElement).checked).toBe(
    false,
  );
  expect(screen.queryByTestId(`prelabel-pick-${DRAFT}`)).toBeNull();
  expect(screen.getByText(/8 untouched/)).toBeTruthy();
  // Titled with the verb, and Start says what it will reach.
  expect(within(dialog).getByText("Auto-label batches")).toBeTruthy();
  await waitFor(() => expect(textOf(screen.getByTestId("project-prelabel-start"))).toBe("Auto-label · 8 images"));

  await userEvent.click(screen.getByTestId("project-prelabel-start"));

  const posted = sent.find(
    (request) => request.method === "POST" && request.url.endsWith("/batches/pre-label"),
  );
  expect(posted).toBeDefined();
  expect(await posted!.clone().json()).toEqual({
    connection_id: connectionOf().id,
    minimum_confidence: 0.35,
    batch_ids: [OPEN],
    geometries: ["bbox", "polygon"],
  });
  const result = await screen.findByTestId("project-prelabel-result");
  expect(textOf(result)).toMatch(/drive-01/);
  expect(textOf(result)).toMatch(/queued/i);
});

it("cannot start with nothing checked", async () => {
  stubBatches([batch(OPEN, "drive-01", "in_annotation", 8)]);
  renderBatches();
  await userEvent.click(await screen.findByTestId("prelabel-offer-start"));
  await screen.findByTestId("project-prelabel-dialog");

  const start = (): HTMLButtonElement =>
    screen.getByTestId("project-prelabel-start") as HTMLButtonElement;
  // Waited for rather than asserted straight away, so what follows cannot pass
  // for the connection's reason: Start is dead while `useConnections` is still
  // in flight, whatever is checked.
  await waitFor(() => expect(start().disabled).toBe(false));

  await userEvent.click(screen.getByTestId(`prelabel-pick-${OPEN}`));
  expect(start().disabled).toBe(true);

  await userEvent.click(screen.getByTestId(`prelabel-pick-${OPEN}`));
  expect(start().disabled).toBe(false);
});

it("with no model to run, says why beside the disabled start and asks nothing else", async () => {
  stubBatches([batch(OPEN, "drive-01", "in_annotation", 8)], []);
  renderBatches();
  await userEvent.click(await screen.findByTestId("prelabel-offer-start"));
  await screen.findByTestId("project-prelabel-dialog");

  const reason = await screen.findByTestId("prelabel-no-connections");
  const start = screen.getByTestId("project-prelabel-start") as HTMLButtonElement;
  expect(start.disabled).toBe(true);
  expect(start.getAttribute("aria-describedby")).toBe(reason.id);
  expect(screen.queryByTestId("prelabel-confidence")).toBeNull();
  expect(screen.queryByTestId("project-prelabel-batches")).toBeNull();
  expect(screen.queryByTestId(`prelabel-pick-${OPEN}`)).toBeNull();
});

it("renders a refusal as prose", async () => {
  stubBatches([batch(OPEN, "drive-01", "in_annotation", 8)]);
  on("POST", new RegExp(`/projects/${PROJECT}/batches/pre-label$`), {
    status: 409,
    body: {
      code: "SCHEMA_HAS_NO_DETECTABLE_CLASS",
      message:
        "batch 'drive-01': schema version 1 declares no class that a box can be written as",
    },
  });
  renderBatches();
  await userEvent.click(await screen.findByTestId("prelabel-offer-start"));
  await screen.findByTestId("project-prelabel-dialog");
  await userEvent.click(screen.getByTestId("project-prelabel-start"));
  const refusal = await screen.findByTestId("project-prelabel-error");
  expect(textOf(refusal)).toMatch(/drive-01/);
  expect(textOf(refusal)).toMatch(/no class that a box can be written as/);
});

it("marks a batch whose remembered run is live, on its row in the batches panel", async () => {
  stubBatches([
    {
      ...batch(OPEN, "drive-01", "in_annotation", 8),
      pre_label_run: {
        job_id: JOB,
        annotation_job_id: "77777777-7777-4777-8777-777777777777",
        state: "running",
        assets_processed: 3,
        assets_total: 8,
        error: null,
        error_code: null,
        stopped_early: null,
        assets_labeled: null,
        regions_discarded: null,
        regions_out_of_bounds: null,
        annotations_replaced: null,
        assets_protected: null,
        owner: null,
        owner_liveness: null,
      },
    },
  ]);
  renderBatches();
  // The Overview draws a live run as "Drafting n/total" on the batch's own row.
  const row = await screen.findByTestId("overview-batch-drive-01");
  expect(textOf(row)).toContain("Drafting 3/8");
});

// --- what each run would ask for and write, and which shapes ---------------------

it("names what each batch's run would ask for and write, beside the batch", async () => {
  stubBatches([
    batch(OPEN, "drive-01", "in_annotation", 8),
    batch(OPEN_EMPTY, "drive-02", "in_annotation", 0),
  ]);
  renderBatches();
  await userEvent.click(await screen.findByTestId("prelabel-offer-start"));
  await screen.findByTestId("project-prelabel-dialog");

  const asked = await screen.findAllByTestId("prelabel-asked-classes");
  expect(asked).toHaveLength(2);
  expect(textOf(asked[0]!)).toBe("Asks for person, lane.");
  expect(textOf(screen.getAllByTestId("prelabel-produces")[0]!)).toBe("Writes boxes or polygons.");
  expect(textOf(screen.getAllByTestId("prelabel-excluded-classes")[0]!)).toBe(
    "Not asked for: vehicle (requires an attribute a prediction cannot supply).",
  );
});

it("offers a ticked checkbox per shape, re-reads every plan for the selection, and posts it", async () => {
  stubBatches([batch(OPEN, "drive-01", "in_annotation", 8)]);
  on("POST", new RegExp(`/projects/${PROJECT}/batches/pre-label$`), {
    status: 202,
    body: { items: [], total: 0 },
  });
  renderBatches();
  await userEvent.click(await screen.findByTestId("prelabel-offer-start"));
  await screen.findByTestId("project-prelabel-dialog");
  const boxes = (await screen.findByTestId("prelabel-shape-bbox")) as HTMLInputElement;
  const polygons = screen.getByTestId("prelabel-shape-polygon") as HTMLInputElement;
  expect(boxes.checked).toBe(true);
  expect(polygons.checked).toBe(true);
  await screen.findByTestId("prelabel-asked-classes");

  await userEvent.click(polygons);

  await waitFor(() =>
    expect(textOf(screen.getByTestId("prelabel-produces"))).toBe("Writes boxes."),
  );
  expect(textOf(screen.getByTestId("prelabel-excluded-classes"))).toContain(
    "lane (no shape this model produces)",
  );

  await userEvent.click(screen.getByTestId("project-prelabel-start"));
  const posted = sent.find(
    (request) => request.method === "POST" && request.url.endsWith("/batches/pre-label"),
  );
  expect(posted).toBeDefined();
  expect(((await posted!.clone().json()) as { geometries: unknown }).geometries).toEqual(["bbox"]);
});

it("cannot start with no shape ticked, and says why", async () => {
  stubBatches([batch(OPEN, "drive-01", "in_annotation", 8)]);
  renderBatches();
  await userEvent.click(await screen.findByTestId("prelabel-offer-start"));
  await screen.findByTestId("project-prelabel-dialog");
  const start = (): HTMLButtonElement =>
    screen.getByTestId("project-prelabel-start") as HTMLButtonElement;
  await waitFor(() => expect(start().disabled).toBe(false));

  await userEvent.click(screen.getByTestId("prelabel-shape-bbox"));
  await userEvent.click(screen.getByTestId("prelabel-shape-polygon"));

  expect(start().disabled).toBe(true);
  expect(textOf(await screen.findByTestId("prelabel-shapes-error"))).toMatch(/at least one shape/i);
});

it("shows no shape control for a model that writes one shape, and sends no selection", async () => {
  stubBatches(
    [batch(OPEN, "drive-01", "in_annotation", 8)],
    [connectionOf({ produces: ["bbox"] })],
  );
  on("POST", new RegExp(`/projects/${PROJECT}/batches/pre-label$`), {
    status: 202,
    body: { items: [], total: 0 },
  });
  renderBatches();
  await userEvent.click(await screen.findByTestId("prelabel-offer-start"));
  await screen.findByTestId("project-prelabel-dialog");
  await screen.findByTestId("prelabel-asked-classes");

  expect(screen.queryByTestId("prelabel-shapes")).toBeNull();
  await userEvent.click(screen.getByTestId("project-prelabel-start"));
  const posted = sent.find(
    (request) => request.method === "POST" && request.url.endsWith("/batches/pre-label"),
  );
  expect(await posted!.clone().json()).toEqual({
    connection_id: connectionOf().id,
    minimum_confidence: 0.35,
    batch_ids: [OPEN],
  });
});

it("will not start while a checked batch's plan is refused, and names it", async () => {
  stubBatches([
    batch(OPEN, "drive-01", "in_annotation", 8),
    batch(OPEN_EMPTY, "drive-02", "in_annotation", 0),
  ]);
  handlers.unshift((request) =>
    request.method === "GET" &&
    /\/pre-label$/.test(new URL(request.url).pathname) &&
    request.url.includes(OPEN)
      ? {
          status: 409,
          body: {
            code: "SCHEMA_HAS_NO_DETECTABLE_CLASS",
            message: "schema version 1 declares no class that a box can be written as",
          },
        }
      : undefined,
  );
  renderBatches();
  await userEvent.click(await screen.findByTestId("prelabel-offer-start"));
  await screen.findByTestId("project-prelabel-dialog");

  expect(textOf(await screen.findByTestId("prelabel-plan-error"))).toMatch(
    /no class that a box can be written as/,
  );
  const start = (): HTMLButtonElement =>
    screen.getByTestId("project-prelabel-start") as HTMLButtonElement;
  expect(start().disabled).toBe(true);
  expect(textOf(screen.getByTestId("project-prelabel-blocked"))).toMatch(/drive-01/);

  // Unchecking the refused batch lifts the block, and checking the other keeps it up.
  await userEvent.click(screen.getByTestId(`prelabel-pick-${OPEN}`));
  await userEvent.click(screen.getByTestId(`prelabel-pick-${OPEN_EMPTY}`));
  await waitFor(() => expect(start().disabled).toBe(false));
});

it("renders one row per job when a batch fans out to more than one, without a duplicate key", async () => {
  stubBatches([batch(OPEN, "drive-01", "in_annotation", 8)]);
  on("POST", new RegExp(`/projects/${PROJECT}/batches/pre-label$`), {
    status: 202,
    body: {
      items: [
        {
          batch_id: OPEN,
          batch_name: "drive-01",
          annotation_job_id: "77777777-7777-4777-8777-777777777777",
          joined: false,
          job: jobOf(JOB),
        },
        {
          batch_id: OPEN,
          batch_name: "drive-01",
          annotation_job_id: "88888888-8888-4888-8888-888888888888",
          joined: true,
          job: jobOf(JOB_2),
        },
      ],
      total: 2,
    },
  });
  const errorSpy = vi.spyOn(console, "error").mockImplementation(() => undefined);

  renderBatches();
  await userEvent.click(await screen.findByTestId("prelabel-offer-start"));
  await screen.findByTestId("project-prelabel-dialog");
  await userEvent.click(screen.getByTestId("project-prelabel-start"));

  const result = await screen.findByTestId("project-prelabel-result");
  const rows = within(result).getAllByRole("listitem");
  expect(rows).toHaveLength(2);
  expect(textOf(rows[0]!)).not.toBe(textOf(rows[1]!));
  expect(
    errorSpy.mock.calls.some((call) =>
      String(call[0]).includes("Encountered two children with the same key"),
    ),
  ).toBe(false);

  errorSpy.mockRestore();
});


const TAGGER = connectionOf({
  id: "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
  name: "siglip-2",
  produces: ["classification_tag"],
  offers: CLASSIFY_OFFERS,
});

function stubSchema(geometries: readonly (readonly string[])[]): void {
  on("GET", new RegExp(`/projects/${PROJECT}/schema$`), {
    status: 200,
    body: {
      project_id: PROJECT,
      version: 1,
      classes: geometries.map((one, index) => ({ name: `class-${index}`, attributes: [], geometries: one })),
    },
  });
}

async function openProjectDialog(): Promise<void> {
  await userEvent.click(await screen.findByTestId("prelabel-offer-start"));
  await screen.findByTestId("project-prelabel-dialog");
}

it("asks a whole-image model for a policy and an optional floor, and posts task, policy and no floor", async () => {
  stubSchema([["classification_tag"]]);
  stubBatches([batch(OPEN, "drive-01", "in_annotation", 8)], [TAGGER]);
  on("POST", new RegExp(`/projects/${PROJECT}/batches/pre-label$`), { status: 202, body: { items: [], total: 0 } });
  renderBatches();
  await openProjectDialog();

  expect(await screen.findByTestId("prelabel-policy")).toBeTruthy();
  expect(screen.queryByText(/minimum prompt affinity/i)).toBeNull();
  expect((screen.getByTestId("prelabel-confidence") as HTMLInputElement).value).toBe("");
  await userEvent.click(screen.getByTestId("prelabel-policy-single_label"));
  await waitFor(() => expect(screen.getByTestId("project-prelabel-start").hasAttribute("disabled")).toBe(false));
  await userEvent.click(screen.getByTestId("project-prelabel-start"));

  const posted = sent.find((request) => request.method === "POST" && request.url.endsWith("/batches/pre-label"));
  expect(await posted!.clone().json()).toEqual({
    connection_id: TAGGER.id,
    batch_ids: [OPEN],
    task: "classify",
    label_policy: "single_label",
  });
  const plan = sent.find((request) => request.method === "GET" && request.url.includes("/pre-label?"));
  expect(new URL(plan!.url).searchParams.get("task")).toBe("classify");
});

it("posts a typed floor and refuses one outside 0 to 1", async () => {
  stubSchema([["classification_tag"]]);
  stubBatches([batch(OPEN, "drive-01", "in_annotation", 8)], [TAGGER]);
  on("POST", new RegExp(`/projects/${PROJECT}/batches/pre-label$`), { status: 202, body: { items: [], total: 0 } });
  renderBatches();
  await openProjectDialog();

  await userEvent.type(await screen.findByTestId("prelabel-confidence"), "2");
  expect(screen.getByTestId("project-prelabel-start").hasAttribute("disabled")).toBe(true);
  await userEvent.clear(screen.getByTestId("prelabel-confidence"));
  await userEvent.type(screen.getByTestId("prelabel-confidence"), "0.01");
  await waitFor(() => expect(screen.getByTestId("project-prelabel-start").hasAttribute("disabled")).toBe(false));
  await userEvent.click(screen.getByTestId("project-prelabel-start"));

  const posted = sent.find((request) => request.method === "POST" && request.url.endsWith("/batches/pre-label"));
  expect(await posted!.clone().json()).toEqual({
    connection_id: TAGGER.id,
    minimum_confidence: 0.01,
    batch_ids: [OPEN],
    task: "classify",
    label_policy: "multi_label",
  });
});

it("will not offer a whole-image model for a schema with no image-level class", async () => {
  stubSchema([["bbox"]]);
  stubBatches([batch(OPEN, "drive-01", "in_annotation", 8)], [TAGGER]);
  renderBatches();
  await openProjectDialog();

  expect(await screen.findByTestId("prelabel-no-connections")).toBeTruthy();
  expect(screen.getByTestId("project-prelabel-start").hasAttribute("disabled")).toBe(true);
  expect(screen.queryByTestId("prelabel-policy")).toBeNull();
});

// --- following the runs a launch started, to their end ---------------------------

const ANNOTATION_JOB = "77777777-7777-4777-8777-777777777777";
const ANNOTATION_JOB_2 = "88888888-8888-4888-8888-888888888888";

type Run = ReturnType<typeof jobOf>;

/** The server's queue, moved by the test. */
let queue: Map<string, Omit<Run, "error" | "error_code"> & { error: string | null; error_code: string | null }>;

function moveRun(id: string, change: Record<string, unknown>): void {
  queue.set(id, { ...(queue.get(id) ?? jobOf(id)), ...change });
}

function runOf(id: string, annotationJob: string) {
  const { state, processed, total, error, error_code } = queue.get(id)!;
  return {
    job_id: id,
    annotation_job_id: annotationJob,
    state,
    assets_processed: processed,
    assets_total: total,
    error,
    error_code,
    stopped_early: null,
    assets_labeled: null,
    regions_discarded: null,
    regions_out_of_bounds: null,
    annotations_replaced: null,
    assets_protected: null,
    owner: null,
    owner_liveness: null,
  };
}

/** The batch listing as the server would answer it now, and the queue's own reads. */
function stubRuns(items: () => unknown[]): void {
  handlers.push((request) =>
    request.method === "GET" && new RegExp(`/projects/${PROJECT}/batches$`).test(new URL(request.url).pathname)
      ? { status: 200, body: { items: items(), total: items().length } }
      : undefined,
  );
  handlers.push((request) => {
    const id = /\/background-jobs\/([^/]+)$/.exec(new URL(request.url).pathname)?.[1];
    const run = id === undefined ? undefined : queue.get(id);
    return run === undefined ? undefined : { status: 200, body: run };
  });
  stubBatches([]);
}

function stubLaunch(...rows: { run: string; annotationJob: string; joined?: boolean }[]): void {
  handlers.push((request) => {
    if (request.method !== "POST" || !request.url.endsWith("/batches/pre-label")) return undefined;
    for (const { run } of rows) if (!queue.has(run)) moveRun(run, {});
    return {
      status: 202,
      body: {
        items: rows.map(({ run, annotationJob, joined = false }) => ({
          batch_id: OPEN,
          batch_name: "drive-01",
          annotation_job_id: annotationJob,
          joined,
          job: jobOf(run),
        })),
        total: rows.length,
      },
    };
  });
}

const statsReads = (): number => sent.filter((request) => /\/stats$/.test(new URL(request.url).pathname)).length;
const nextPoll = (): Promise<unknown> => vi.advanceTimersByTimeAsync(2_100);
const resultRowsShown = (): HTMLElement[] => within(screen.getByTestId("project-prelabel-result")).getAllByRole("listitem");

async function launchFromLine(): Promise<void> {
  await openProjectDialog();
  await waitFor(() => expect(screen.getByTestId("project-prelabel-start").hasAttribute("disabled")).toBe(false));
  await userEvent.click(screen.getByTestId("project-prelabel-start"));
  await screen.findByTestId("project-prelabel-result");
}

/** One batch whose newest run is `JOB`; once it has succeeded the batch no longer declares the action. */
function drivenBatch() {
  const run = queue.get(JOB);
  const done = run?.state === "succeeded";
  return {
    ...batch(OPEN, "drive-01", "in_annotation", done ? 0 : 8),
    ...(done ? { allowed_actions: [] } : {}),
    pre_label_run: run === undefined ? null : runOf(JOB, ANNOTATION_JOB),
  };
}

describe("a run, followed to its end", () => {
  beforeEach(() => {
    queue = new Map();
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("moves its row from queued to labeling to done, and re-reads the project once", async () => {
    // A second batch, so the dialog's title is the project's and has something to lose.
    stubRuns(() => [drivenBatch(), batch(OPEN_EMPTY, "drive-02", "in_annotation", 0)]);
    stubLaunch({ run: JOB, annotationJob: ANNOTATION_JOB });
    renderBatches();
    await launchFromLine();
    expect(textOf(screen.getByRole("status"))).toBe("drive-01: Queued");

    moveRun(JOB, { state: "running", processed: 3 });
    await nextPoll();
    await waitFor(() => expect(textOf(screen.getByRole("status"))).toBe("drive-01: Labeling"));
    expect(textOf(resultRowsShown()[0]!)).toContain("3 of 8");
    // The count is not announced: it moves on every poll.
    expect(textOf(screen.getByRole("status"))).not.toContain("3 of 8");
    const before = statsReads();

    moveRun(JOB, { state: "succeeded", processed: 8 });
    await nextPoll();
    await waitFor(() => expect(textOf(screen.getByRole("status"))).toBe("drive-01: Done"));
    await waitFor(() => expect(statsReads()).toBe(before + 1));
    expect(within(screen.getByTestId("project-prelabel-dialog")).getByText("Auto-label batches")).toBeTruthy();
    expect(screen.getByTestId("prelabel-offer").dataset.state).toBe("closed");

    const settledRequests = sent.length;
    await nextPoll();
    await nextPoll();
    expect(sent.length).toBe(settledRequests);
  });

  it("re-reads the project when the run ends with the dialog closed", async () => {
    stubRuns(() => [drivenBatch()]);
    stubLaunch({ run: JOB, annotationJob: ANNOTATION_JOB });
    renderBatches();
    await launchFromLine();
    await userEvent.click(within(screen.getByTestId("project-prelabel-dialog")).getAllByRole("button", { name: "Close" })[0]!);
    await waitFor(() => expect(screen.queryByTestId("project-prelabel-dialog")).toBeNull());
    const before = statsReads();

    moveRun(JOB, { state: "succeeded", processed: 8 });
    await nextPoll();
    await waitFor(() => expect(statsReads()).toBe(before + 1));
  });

  it("follows a run launched from one batch's own menu, which stays open once the batch declares nothing", async () => {
    stubRuns(() => [drivenBatch()]);
    stubLaunch({ run: JOB, annotationJob: ANNOTATION_JOB });
    renderBatches();
    await userEvent.click(await screen.findByTestId("batch-menu-drive-01"));
    await userEvent.click(await screen.findByTestId("menu-prelabel"));
    await waitFor(() => expect(screen.getByTestId("project-prelabel-start").hasAttribute("disabled")).toBe(false));
    await userEvent.click(screen.getByTestId("project-prelabel-start"));
    await screen.findByTestId("project-prelabel-result");
    const before = statsReads();

    moveRun(JOB, { state: "succeeded", processed: 8 });
    await nextPoll();
    await waitFor(() => expect(textOf(screen.getByRole("status"))).toBe("drive-01: Done"));
    await waitFor(() => expect(statsReads()).toBe(before + 1));
  });

  it("says why a run failed in words, never its code", async () => {
    stubRuns(() => [drivenBatch()]);
    stubLaunch({ run: JOB, annotationJob: ANNOTATION_JOB });
    renderBatches();
    await launchFromLine();

    moveRun(JOB, { state: "failed", processed: 2, error: "handler text", error_code: "INFERENCE_CONNECTION_NOT_SET_UP" });
    await nextPoll();
    await waitFor(() => expect(textOf(screen.getByRole("status"))).toBe("drive-01: Failed"));
    expect(textOf(within(resultRowsShown()[0]!).getByRole("alert"))).toBe(
      "This connection is not set up yet — download its weights, or test its endpoint, first.",
    );
  });

  it("keeps two jobs of one batch apart, and re-reads the project as each ends", async () => {
    stubRuns(() => [drivenBatch()]);
    stubLaunch({ run: JOB, annotationJob: ANNOTATION_JOB }, { run: JOB_2, annotationJob: ANNOTATION_JOB_2, joined: true });
    renderBatches();
    await launchFromLine();
    const before = statsReads();

    // The batch's newest run ends first, so its listing stops saying anything is live.
    moveRun(JOB, { state: "succeeded", processed: 8 });
    moveRun(JOB_2, { state: "running", processed: 5 });
    await nextPoll();
    const states = (): string[] => screen.getAllByRole("status").map(textOf);
    await waitFor(() => expect(states()).toEqual(["drive-01 · job 1: Done", "drive-01 · job 2: Labeling"]));
    expect(textOf(resultRowsShown()[1]!)).toContain("joined a run already in flight");
    expect(textOf(resultRowsShown()[1]!)).toContain("5 of 8");
    await waitFor(() => expect(statsReads()).toBe(before + 1));

    moveRun(JOB_2, { state: "cancelled" });
    await nextPoll();
    await waitFor(() => expect(states()).toEqual(["drive-01 · job 1: Done", "drive-01 · job 2: Cancelled"]));
    await waitFor(() => expect(statsReads()).toBe(before + 2));
  });

  it("re-reads the project for a run that ended before any listing showed it live", async () => {
    stubRuns(() => [drivenBatch()]);
    handlers.unshift((request) => {
      if (request.method === "POST") moveRun(JOB, { state: "succeeded", processed: 8 });
      return undefined;
    });
    stubLaunch({ run: JOB, annotationJob: ANNOTATION_JOB });
    renderBatches();
    await screen.findByTestId("prelabel-offer-start");
    const before = statsReads();
    await launchFromLine();

    await waitFor(() => expect(textOf(screen.getByRole("status"))).toBe("drive-01: Done"));
    await waitFor(() => expect(statsReads()).toBe(before + 1));
  });

  it("re-reads the project when a run launched elsewhere ends", async () => {
    moveRun(JOB, { state: "running", processed: 1 });
    stubRuns(() => [drivenBatch()]);
    renderBatches();
    expect(textOf(await screen.findByTestId("overview-batch-drive-01"))).toContain("Drafting 1/8");
    const before = statsReads();

    moveRun(JOB, { state: "succeeded", processed: 8 });
    await nextPoll();
    await waitFor(() => expect(statsReads()).toBe(before + 1));
  });

  it("re-reads the project for a job's run its batch does not name, launched elsewhere", async () => {
    moveRun(JOB, { state: "succeeded", processed: 8 });
    moveRun(JOB_2, { state: "running", processed: 1 });
    stubRuns(() => [drivenBatch()]);
    handlers.push((request) =>
      /\/batches\/[^/]+\/jobs$/.test(new URL(request.url).pathname)
        ? {
            status: 200,
            body: {
              items: [
                {
                  id: ANNOTATION_JOB_2,
                  batch_id: OPEN,
                  state: "in_progress",
                  asset_count: 8,
                  assignee: null,
                  pre_label_run: runOf(JOB_2, ANNOTATION_JOB_2),
                  allowed_actions: [],
                },
              ],
              total: 1,
            },
          }
        : undefined,
    );
    renderBatches();
    await waitFor(() => expect(sent.some((request) => request.url.endsWith(`/background-jobs/${JOB_2}`))).toBe(true));
    const before = statsReads();

    moveRun(JOB_2, { state: "succeeded", processed: 8 });
    await nextPoll();
    await waitFor(() => expect(statsReads()).toBe(before + 1));
  });

  it("asks nothing again for a run that had ended before the page loaded", async () => {
    moveRun(JOB, { state: "succeeded", processed: 8 });
    stubRuns(() => [drivenBatch()]);
    renderBatches();
    await screen.findByTestId("overview-batch-drive-01");
    await nextPoll();
    await nextPoll();
    expect(statsReads()).toBe(1);
    expect(sent.some((request) => request.url.includes("/background-jobs/"))).toBe(false);
  });
});

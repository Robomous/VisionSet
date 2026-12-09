/**
 * The pre-labeling control on a job: gated on the job's own declaration,
 * narrowed to connections that answer words, and honest about a refusal.
 *
 * Reuses the fetch-stub harness `gallery.test.tsx` established — `on`, `mount`,
 * a `handlers` array consulted in registration order — rather than inventing a
 * second shape for the same work. `batchActions` and `jobActions` come from the
 * shared `wire.fixtures.js` transcription so the stubs here are ones the server
 * could really have sent.
 *
 * The button is mounted over a batch and a job both read off the wire, rather
 * than through the gallery that hosts it: what this file is about is the dialog,
 * and the job panel it hangs from is `gallery.test.tsx`'s subject.
 */

import { CLASSIFY_OFFERS, withOffers } from "../testing/offers";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { JSX } from "react";

import { PreLabelButton } from "./PreLabelDialog";
import { batchKeys, useBatch, useBatchJobs } from "./queries";
import { renderWithData } from "../testing/dataHarness";
import { batchActions, jobActions, settledOf } from "../testing/wire.fixtures.js";
import type { Segment } from "./batchState";
import type { Connection } from "../data/inferenceQueries";
import type { components } from "../generated/api";

type BatchState = components["schemas"]["BatchState"];

const PROJECT = "11111111-1111-4111-8111-111111111111";
const BATCH = "55555555-5555-4555-8555-555555555555";
const JOB = "77777777-7777-4777-8777-777777777777";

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

function batch(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  const state = (overrides.state as BatchState | undefined) ?? "in_annotation";
  const progress = (overrides.progress as Record<string, number> | undefined) ?? { ...NO_PROGRESS, total: 48, unannotated: 48 };
  return {
    id: BATCH,
    project_id: PROJECT,
    name: "drive-01",
    state: "in_annotation",
    schema_version: 3,
    asset_count: 48,
    progress,
    allowed_actions: batchActions(state, { settled: settledOf(progress) }),
    modalities: ["image"],
    promoted_asset_count: 0,
    parent_batch_id: null,
    pre_label_run: null,
    ...overrides,
  };
}

/** A full `JobOut` — the resource the button is gated on and the dialog is about. */
function job(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    id: JOB,
    batch_id: BATCH,
    state: "in_progress",
    assignee: null,
    asset_count: 48,
    allowed_actions: jobActions("in_progress"),
    pre_label_run: null,
    ...overrides,
  };
}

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

const DETECTOR = connectionOf({
  id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
  name: "grounding-dino",
  capabilities: ["text_detect"],
});
const SEGMENTER = connectionOf({
  id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
  name: "sam2-local",
  capabilities: ["point_suggest"],
});

/** A full `BackgroundJobOut` — every field `checkPreLabelBatch` requires. */
function backgroundJobOf(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    id: "99999999-9999-4999-8999-999999999999",
    type: "annotation.pre_label",
    state: "queued",
    attempt: 1,
    cancel_requested: false,
    created_at: "2026-08-17T09:00:00Z",
    started_at: null,
    finished_at: null,
    error: null,
    error_code: null,
    failures: [],
    processed: 0,
    total: null,
    result: {},
    ...overrides,
  };
}

/** A full `PreLabelRunOut` — every field `checkListBatchJobs` requires, `JobOut.pre_label_run`. */
function preLabelRunOf(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    job_id: "88888888-8888-4888-8888-888888888888",
    annotation_job_id: JOB,
    state: "cancelled",
    assets_processed: 12,
    assets_total: 48,
    error: null,
    error_code: null,
    stopped_early: true,
    assets_labeled: 9,
    regions_discarded: 0,
    regions_out_of_bounds: 0,
    annotations_replaced: 0,
    assets_protected: 0,
    owner: null,
    owner_liveness: null,
    ...overrides,
  };
}

/**
 * A full `PreLabelPlanOut` — the classes a run would ask for, and the rest.
 *
 * Two left out for different reasons and one left out for both, because a
 * single-reason default would let a dialog that only ever renders the first
 * reason pass.
 */
function planOf(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    schema_version: 3,
    asked_classes: ["person", "car"],
    schema_pinned: true,
    produces: ["bbox"],
    excluded_classes: [
      { name: "vehicle", reasons: ["required_attribute"], conflicts_with: [] },
      { name: "lane", reasons: ["no_producible_geometry"], conflicts_with: [] },
      { name: "crossing", reasons: ["no_producible_geometry", "required_attribute"], conflicts_with: [] },
    ],
    prompt: "text_detect",
    tasks: ["detect"],
    class_geometries: [],
    ...overrides,
  };
}

/** The exact prose the kernel writes for each refusal `pre-label` can answer. */
const REFUSAL_MESSAGE: Record<string, string> = {
  SCHEMA_HAS_NO_DETECTABLE_CLASS:
    "schema version 3 declares no class that a box can be written as, so a detector has " +
    "nowhere to put what it finds; add a class whose geometries include bbox, or pre-label " +
    "a batch pinned to one that has",
  UNSUPPORTED_PROMPT:
    "connection 'sam2-local' runs a model that answers places rather than words, so it " +
    "cannot be asked what is in a picture; use a connection whose model declares text_detect",
  BATCH_NOT_IN_ANNOTATION: "batch 'drive-01' is not in annotation",
};

function refuses(status: number, code: string): Answer {
  return { status, body: { code, message: REFUSAL_MESSAGE[code] ?? `${code} refused` } };
}

interface Extra {
  readonly connections?: readonly Connection[];
  readonly counts?: {
    readonly unannotated: number;
    readonly total: number;
    readonly pre_labeled?: number;
  };
  readonly preLabel?: Answer;
  readonly plan?: Answer;
  readonly connectionsAnswer?: Answer;
  /** The geometries of the pinned schema's classes, one class each; unread when left out. */
  readonly schema?: readonly (readonly string[])[];
}

/** What the gallery's job panel hands the button, read off the wire exactly as it is there. */
function Host({
  onSegment,
}: {
  readonly onSegment: (segment: Segment) => void;
}): JSX.Element | null {
  const host = useBatch(BATCH);
  const jobs = useBatchJobs(BATCH);
  const first = jobs.data?.items[0];
  if (host.data === undefined || first === undefined) return null;
  return <PreLabelButton batch={host.data} job={first} ordinal={1} onSegment={onSegment} />;
}

/** Answers with the spy the "Edit these frames" press reports its segment to. */
function renderDialog(
  jobOverrides: Record<string, unknown> = {},
  extra: Extra = {},
): (segment: Segment) => void {
  const counts = extra.counts;
  on("GET", /\/batches\/[^/]+$/, { status: 200, body: batch() });
  on("GET", /\/jobs$/, { status: 200, body: { items: [job(jobOverrides)], total: 1 } });
  on("GET", /\/jobs\/[^/]+\/progress$/, {
    status: 200,
    body:
      counts === undefined
        ? { ...NO_PROGRESS, total: 48, unannotated: 48 }
        : {
            ...NO_PROGRESS,
            total: counts.total,
            unannotated: counts.unannotated,
            pre_labeled: counts.pre_labeled ?? 0,
          },
  });
  if (extra.schema !== undefined) {
    on("GET", /\/schema\/versions$/, {
      status: 200,
      body: {
        items: [
          {
            project_id: PROJECT,
            version: 3,
            classes: extra.schema.map((geometries, index) => ({ name: `class-${index}`, attributes: [], geometries })),
          },
        ],
        total: 1,
      },
    });
  }
  const connections = extra.connections ?? [DETECTOR];
  on("GET", /\/inference\/connections$/, extra.connectionsAnswer ?? {
    status: 200,
    body: { items: connections, total: connections.length },
  });
  on(
    "POST",
    /\/jobs\/[^/]+\/pre-label$/,
    extra.preLabel ?? { status: 202, body: backgroundJobOf() },
  );
  // Every test that opens this dialog reads the plan, so it is stubbed here
  // rather than per test — and overridable, because the refusal is one of the
  // things the dialog has to render.
  on("GET", /\/pre-label$/, extra.plan ?? { status: 200, body: planOf() });

  const onSegment = vi.fn();
  renderWithData(<Host onSegment={onSegment} />);
  return onSegment;
}

/** The jobs read, which is what an assertion about an absence has to wait on. */
async function jobsRead(): Promise<void> {
  await waitFor(() =>
    expect(sent.some((r) => new URL(r.url).pathname === `/batches/${BATCH}/jobs`)).toBe(true),
  );
}

it("offers pre-labeling only when the job declares it", async () => {
  renderDialog();
  expect(await screen.findByTestId(`pre-label-${JOB}`)).not.toBeNull();
});

it("does not offer it when the job does not declare it", async () => {
  renderDialog({ allowed_actions: [] });
  await jobsRead();
  expect(screen.queryByRole("button", { name: /pre-label/i })).toBeNull();
});

it("names the job the run is for, not the batch alone", async () => {
  renderDialog();
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  expect((await screen.findByTestId("pre-label-dialog")).textContent).toContain(
    "Pre-label drive-01 · job 1",
  );
});

it("offers only connections that answer words, and shows the rest disabled with what they serve", async () => {
  renderDialog({}, { connections: [DETECTOR, SEGMENTER] });
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));
  await userEvent.click(await screen.findByLabelText(/model/i));

  expect(screen.getByRole("option", { name: new RegExp(DETECTOR.name) })).not.toBeNull();
  const other = screen.getByRole("option", { name: new RegExp(SEGMENTER.name) });
  expect(other.getAttribute("aria-disabled")).toBe("true");
  expect(other.textContent).toContain("Not for this. It answers: Detect from a click, Segment from a click.");
  // Closed rather than left open: Radix's focus scope schedules its own cleanup,
  // and leaving the popover open races that timer against `cleanup()`.
  await userEvent.keyboard("{Escape}");
});

it("names what the confidence number measures", async () => {
  renderDialog();
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  // Not `/prompt affinity/i` alone: the gallery's own sort control names the same
  // scale, so an unscoped match now finds two elements.
  expect(await screen.findByText(/minimum prompt affinity/i)).not.toBeNull();
  const input = screen.getByTestId("prelabel-confidence") as HTMLInputElement;
  expect(input.value).toBe("0.35");
});

it("says how many assets the run will touch", async () => {
  renderDialog({}, { counts: { unannotated: 412, total: 500 } });
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  expect(await screen.findByText(/412 of 500/)).not.toBeNull();
});

it("says how many of the job's assets the run will touch, off the job's own counts", async () => {
  // A run reaches this job's frames and no others, so the batch's 48 untouched
  // would be an offer to label frames somebody else holds.
  renderDialog({}, { counts: { unannotated: 3, total: 3 } });
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  expect((await screen.findByTestId("prelabel-count")).textContent).toBe(
    "Labels up to 3 of 3 untouched assets.",
  );
  expect(screen.queryByText(/48/)).toBeNull();
});

it("names the classes the run will ask for", async () => {
  renderDialog();
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  expect((await screen.findByTestId("prelabel-asked-classes")).textContent).toBe(
    "Asks for person, car.",
  );
});

it("names every class it will not ask for, with the reason beside it", async () => {
  renderDialog();
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  // `crossing` carries both reasons: told only that no shape of it is producible,
  // somebody adds one and watches it stay absent from the next run's prompt.
  expect((await screen.findByTestId("prelabel-excluded-classes")).textContent).toBe(
    "Not asked for: vehicle (requires an attribute a prediction cannot supply); " +
      "lane (no shape this model produces); crossing (no shape this model produces, " +
      "requires an attribute a prediction cannot supply).",
  );
});

it("still names a class whose reason this build has never compiled against", async () => {
  // The vocabulary is open, so a newer server may word a reason this build has
  // no prose for. Which class is missing from the prompt must survive that —
  // dropping the whole line would be the failure the plan exists to prevent.
  renderDialog(
    {},
    {
      plan: {
        status: 200,
        body: planOf({
          excluded_classes: [
            { name: "vehicle", reasons: ["something_this_build_never_saw"], conflicts_with: [] },
            { name: "lane", reasons: ["no_producible_geometry"], conflicts_with: [] },
          ],
        }),
      },
    },
  );
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  expect((await screen.findByTestId("prelabel-excluded-classes")).textContent).toBe(
    "Not asked for: vehicle; lane (no shape this model produces).",
  );
});

it("reads the plan for the chosen connection and says what the run writes", async () => {
  renderDialog({}, { connections: [DETECTOR] });
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  expect((await screen.findByTestId("prelabel-produces")).textContent).toBe("Writes boxes.");
  expect(
    sent.some(
      (request) =>
        request.method === "GET" &&
        request.url.includes(`/pre-label?connection_id=${DETECTOR.id}`),
    ),
  ).toBe(true);
});

it("words a polygon-producing model's plan", async () => {
  renderDialog(
    {},
    { connections: [DETECTOR], plan: { status: 200, body: planOf({ produces: ["bbox", "polygon"] }) } },
  );
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  expect((await screen.findByTestId("prelabel-produces")).textContent).toBe(
    "Writes boxes or polygons.",
  );
});

it("says nothing about exclusions when the whole schema is askable", async () => {
  renderDialog(
    {},
    { plan: { status: 200, body: planOf({ excluded_classes: [] }) } },
  );
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  await screen.findByTestId("prelabel-asked-classes");
  expect(screen.queryByTestId("prelabel-excluded-classes")).toBeNull();
});

it("names the classes again beside a finished run's result", async () => {
  on("GET", /\/background-jobs\//, {
    status: 200,
    body: backgroundJobOf({
      state: "succeeded",
      processed: 48,
      total: 48,
      result: {
        assets_labeled: 0,
        annotations_written: 0,
        regions_discarded: 0,
        assets_skipped: 0,
        stopped_early: false,
      },
    }),
  });
  renderDialog();

  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));
  await userEvent.click(await screen.findByRole("button", { name: /start/i }));

  // A run that labeled nothing is exactly where the left-out classes are the
  // answer, and the dialog that named them before the run is long closed.
  await screen.findByRole("button", { name: /edit these frames/i });
  expect((await screen.findByTestId("prelabel-excluded-classes")).textContent).toContain(
    "vehicle (requires an attribute a prediction cannot supply)",
  );
});

it("shows the plan's own refusal and will not offer a run behind it", async () => {
  renderDialog(
    {},
    { plan: refuses(409, "SCHEMA_HAS_NO_DETECTABLE_CLASS") },
  );
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  expect(
    (await screen.findByTestId("prelabel-plan-error")).textContent,
  ).toMatch(/no class that a box can be written as/i);
  expect(screen.queryByTestId("prelabel-classes")).toBeNull();
  expect(
    (screen.getByTestId("prelabel-submit") as HTMLButtonElement).disabled,
  ).toBe(true);
});

it("shows the refusal rather than swallowing it", async () => {
  renderDialog({}, { preLabel: refuses(409, "SCHEMA_HAS_NO_DETECTABLE_CLASS") });
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));
  await userEvent.click(await screen.findByRole("button", { name: /start/i }));

  expect(await screen.findByText(/no class that a box can be written as/i)).not.toBeNull();
});

it("shows the places-not-words refusal too, in the kernel's own sentence", async () => {
  renderDialog({}, { preLabel: refuses(422, "UNSUPPORTED_PROMPT") });
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));
  await userEvent.click(await screen.findByRole("button", { name: /start/i }));

  expect(await screen.findByText(/answers places rather than words/i)).not.toBeNull();
});

it("says nothing answers text prompts yet, when nothing does", async () => {
  renderDialog({}, { connections: [] });
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  expect(await screen.findByTestId("prelabel-no-connections")).not.toBeNull();
  // No dead control beside the explanation: a select with nothing to choose
  // from is worse than no select at all.
  expect(screen.queryByTestId("prelabel-model")).toBeNull();
});

it("says why the models could not be read, rather than that none fits", async () => {
  renderDialog({}, { connectionsAnswer: { status: 503, body: { code: "WORKSPACE_BUSY", message: "The workspace is busy." } } });
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  expect((await screen.findByTestId("prelabel-models-error")).textContent).not.toBe("");
  expect(screen.queryByTestId("prelabel-no-connections")).toBeNull();
});

it("disables the start press for a prompt affinity outside 0 to 1", async () => {
  renderDialog();
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  const confidence = await screen.findByTestId("prelabel-confidence");
  await userEvent.clear(confidence);
  await userEvent.type(confidence, "1.5");

  const submit = screen.getByRole("button", { name: /start/i }) as HTMLButtonElement;
  expect(submit.disabled).toBe(true);
});

it("disables the start press when the confidence field is cleared", async () => {
  // `Number("")` is `0`, a value inside the valid range, so an emptied field
  // must be refused on its own rather than falling through as a valid `0` —
  // which would silently post a floor that writes every region the model
  // returns.
  renderDialog();
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  const confidence = await screen.findByTestId("prelabel-confidence");
  await userEvent.clear(confidence);

  const submit = screen.getByRole("button", { name: /start/i }) as HTMLButtonElement;
  expect(submit.disabled).toBe(true);
});

it("sends the chosen model and the typed confidence, not a default nobody set", async () => {
  renderDialog();
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  const confidence = screen.getByTestId("prelabel-confidence");
  await userEvent.clear(confidence);
  await userEvent.type(confidence, "0.5");
  await userEvent.click(await screen.findByRole("button", { name: /start/i }));

  await waitFor(() => expect(sent.some((r) => r.method === "POST")).toBe(true));
  const post = sent.find((r) => r.method === "POST" && r.url.endsWith("/pre-label"));
  const body = JSON.parse(await post!.clone().text());
  // `geometries` rides along because the detector writes two shapes and both
  // are ticked: the wire carries exactly what the person saw checked.
  expect(body).toEqual({
    connection_id: DETECTOR.id,
    minimum_confidence: 0.5,
    replace_model_labels: false,
    geometries: ["bbox", "polygon"],
  });
});

it("offers no replace control while nothing is pre-labeled", async () => {
  renderDialog();
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));
  await screen.findByTestId("prelabel-submit");
  expect(screen.queryByTestId("prelabel-replace")).toBeNull();
});

it("offers replace, off by default, once frames are pre-labeled \u2014 and it unblocks Start", async () => {
  renderDialog(
    {},
    { counts: { unannotated: 0, pre_labeled: 48, total: 48 } },
  );
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  const replace = (await screen.findByTestId("prelabel-replace")) as HTMLInputElement;
  expect(replace.checked).toBe(false);
  const start = (await screen.findByTestId("prelabel-submit")) as HTMLButtonElement;
  expect(start.disabled).toBe(true);
  expect((await screen.findByTestId("prelabel-blocked-reason")).textContent).toMatch(/replace/i);

  await userEvent.click(replace);
  await waitFor(() => expect(start.disabled).toBe(false));
  expect(screen.queryByTestId("prelabel-blocked-reason")).toBeNull();
  expect((await screen.findByTestId("prelabel-count")).textContent).toMatch(
    /replaces the model labels on 48 pre-labeled frames/i,
  );
});

it("posts replace_model_labels only when ticked", async () => {
  on("POST", /\/pre-label$/, { status: 202, body: backgroundJobOf({ state: "queued" }) });
  renderDialog(
    {},
    { counts: { unannotated: 10, pre_labeled: 38, total: 48 } },
  );
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));
  await userEvent.click(await screen.findByTestId("prelabel-replace"));
  await userEvent.click(await screen.findByTestId("prelabel-submit"));

  const posted = sent.find((r) => r.method === "POST" && r.url.endsWith("/pre-label"));
  expect(posted).toBeDefined();
  const body = JSON.parse(await posted!.clone().text()) as Record<string, unknown>;
  expect(body.replace_model_labels).toBe(true);
});

it("says how many earlier model labels a finished run replaced", async () => {
  on("GET", /\/background-jobs\//, {
    status: 200,
    body: backgroundJobOf({
      state: "succeeded",
      result: {
        assets_labeled: 40,
        annotations_written: 90,
        regions_discarded: 0,
        regions_out_of_bounds: 0,
        annotations_replaced: 75,
        assets_skipped: 0,
        stopped_early: false,
      },
    }),
  });
  renderDialog();
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));
  await userEvent.click(await screen.findByRole("button", { name: /start/i }));

  expect((await screen.findByTestId("prelabel-replaced")).textContent).toContain(
    "Replaced 75 earlier model regions",
  );
});

it("says how many pre-labeled frames a finished run left alone as confirmed", async () => {
  on("GET", /\/background-jobs\//, {
    status: 200,
    body: backgroundJobOf({
      state: "succeeded",
      result: {
        assets_labeled: 0,
        annotations_written: 0,
        regions_discarded: 0,
        regions_out_of_bounds: 0,
        annotations_replaced: 0,
        assets_protected: 3,
        assets_skipped: 0,
        stopped_early: false,
      },
    }),
  });
  renderDialog();
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));
  await userEvent.click(await screen.findByRole("button", { name: /start/i }));

  expect((await screen.findByTestId("prelabel-protected")).textContent).toContain(
    "Left 3 pre-labeled frames alone",
  );
});

/**
 * The second invalidation, driven across a real poll transition.
 *
 * The only piece of logic in this dialog nothing else in the suite proves:
 * `PreLabelDialog`'s own `useEffect` re-invalidates the batch and its assets
 * when the polled job *settles*, guarded so it fires once. Answering the
 * final state on the first read (`dataset.test.tsx`'s `exportWith` does
 * exactly that) would never exercise the guard at all — the job has to
 * genuinely move `queued` -> `running` -> `succeeded` across sequential
 * polls, which needs a counter-based stub and fake timers to cross the
 * `DEFAULT_POLL_MS` interval without a real two-second wait per tick.
 */
it("invalidates the batch a second time only once the polled job settles, and only once", async () => {
  vi.useFakeTimers();
  try {
    renderDialog();

    // Three different bodies for the same route, in call order — the shape
    // no existing fixture in this suite provides, and the one thing that
    // actually exercises the `settled` guard.
    const jobAt = [
      backgroundJobOf({ state: "queued" }),
      backgroundJobOf({ state: "running", processed: 2, total: 5 }),
      backgroundJobOf({ state: "succeeded", processed: 5, total: 5 }),
    ];
    let poll = 0;
    handlers.push((request) => {
      if (request.method !== "GET" || !/\/background-jobs\//.test(new URL(request.url).pathname)) {
        return undefined;
      }
      const body = jobAt[Math.min(poll, jobAt.length - 1)];
      poll += 1;
      return { status: 200, body };
    });

    // `screen.findByRole` and `userEvent` both wait on the *native*
    // `setTimeout`, unaware that it is now fake; `fireEvent` is synchronous
    // and needs no timer at all, and `vi.waitFor` pumps the fake clock on
    // every check it makes, which is what lets React Query's own
    // `setTimeout(fn, 0)` notification (`notifyManager`) actually fire.
    //
    // Waiting for *enabled*, not merely present: the submit button renders
    // immediately but stays `disabled` until `useConnections` resolves and
    // picks a default candidate, and a click on a disabled native button is
    // a silent no-op rather than a refusal to render one.
    async function press(name: RegExp): Promise<void> {
      const button = await vi.waitFor(() => {
        const found = screen.queryByRole("button", { name }) as HTMLButtonElement | null;
        if (found === null) throw new Error(`button ${name} not yet rendered`);
        if (found.disabled) throw new Error(`button ${name} still disabled`);
        return found;
      });
      fireEvent.click(button);
    }

    await press(/pre-label/i);
    await press(/start/i);

    const batchGets = () =>
      sent.filter((r) => r.method === "GET" && new URL(r.url).pathname === `/batches/${BATCH}`).length;

    // The launch's own invalidation (on the 202) plus the first poll read,
    // "queued" — nothing about the settle-time invalidation has run yet.
    await vi.waitFor(() => expect(poll).toBeGreaterThanOrEqual(1));
    const afterLaunch = batchGets();

    // One interval: queued -> running. Still not settled, so the guard must
    // not have fired.
    await vi.advanceTimersByTimeAsync(2_000);
    await vi.waitFor(() => expect(poll).toBe(2));
    expect(batchGets()).toBe(afterLaunch);

    // The second interval: running -> succeeded. This is the transition the
    // `settled` guard exists for, and the batch and its assets should be
    // re-read because of it.
    await vi.advanceTimersByTimeAsync(2_000);
    await vi.waitFor(() => expect(poll).toBe(3));
    await vi.waitFor(() => expect(batchGets()).toBe(afterLaunch + 1));

    // Further ticks: `isSettled` stops the poll itself, and even if it did
    // not, the guard would not fire a second time.
    await vi.advanceTimersByTimeAsync(4_000);
    expect(poll).toBe(3);
    expect(batchGets()).toBe(afterLaunch + 1);
  } finally {
    vi.useRealTimers();
  }
});

/**
 * The four-mode redesign: a Start that cannot be a no-op, a Done that says
 * what happened and points forward, and a segment filter it can actually set.
 */

it("disables the start press when nothing untouched remains", async () => {
  renderDialog({}, { counts: { unannotated: 0, total: 48 } });
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  const submit = (await screen.findByTestId("prelabel-submit")) as HTMLButtonElement;
  expect(submit.disabled).toBe(true);
});

it("says there is nothing left to run, rather than a count of zero", async () => {
  renderDialog({}, { counts: { unannotated: 0, total: 48 } });
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  expect(await screen.findByText(/nothing left for a run to touch/i)).not.toBeNull();
  expect(screen.queryByText(/0 of 48/)).toBeNull();
});

it("offers Edit these frames once a run succeeds, and sets the segment filter", async () => {
  on("GET", /\/background-jobs\//, {
    status: 200,
    body: backgroundJobOf({
      state: "succeeded",
      processed: 48,
      total: 48,
      result: {
        assets_labeled: 48,
        annotations_written: 120,
        regions_discarded: 0,
        assets_skipped: 0,
        stopped_early: false,
      },
    }),
  });
  const onSegment = renderDialog();

  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));
  await userEvent.click(await screen.findByRole("button", { name: /start/i }));

  const edit = await screen.findByRole("button", { name: /edit these frames/i });
  // The run just finished: re-running it is not the primary action any more.
  expect(screen.queryByRole("button", { name: /^start$/i })).toBeNull();
  await userEvent.click(edit);

  expect(onSegment).toHaveBeenCalledWith("pre_labeled");
});

it("separates unmappable and out-of-bounds model regions in a completed job", async () => {
  on("GET", /\/background-jobs\//, {
    status: 200,
    body: backgroundJobOf({
      state: "succeeded",
      result: {
        assets_labeled: 40,
        annotations_written: 90,
        regions_discarded: 3,
        regions_out_of_bounds: 2,
        assets_skipped: 0,
        stopped_early: false,
      },
    }),
  });
  renderDialog();

  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));
  await userEvent.click(await screen.findByRole("button", { name: /start/i }));

  const summary = await screen.findByTestId("prelabel-summary");
  expect(summary.textContent).toContain("3 model regions did not match a requested class");
  expect(summary.textContent).toContain("2 model regions were outside their asset and were skipped");
});

it("says nothing about discarded regions when a run discarded none", async () => {
  on("GET", /\/background-jobs\//, {
    status: 200,
    body: backgroundJobOf({
      state: "succeeded",
      result: {
        assets_labeled: 40,
        annotations_written: 90,
        regions_discarded: 0,
        regions_out_of_bounds: 0,
        assets_skipped: 0,
        stopped_early: false,
      },
    }),
  });
  renderDialog();

  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));
  await userEvent.click(await screen.findByRole("button", { name: /start/i }));

  await screen.findByRole("button", { name: /edit these frames/i });
  expect(screen.queryByTestId("prelabel-discarded")).toBeNull();
  expect(screen.queryByText(/^0$/)).toBeNull();
  expect(screen.queryByText(/did not match a requested class/i)).toBeNull();
  expect(screen.queryByText(/outside their asset and were skipped/i)).toBeNull();
});

/**
 * Reopening the dialog with no job id of its own: `BatchOut.pre_label_run` is
 * the only way it can know what happened, on `ConnectionJob`'s reasoning for a
 * connection's download. Three prior outcomes, three verbs — none of them
 * `Start`.
 */

it("on reopen after a cancelled run, states the prior outcome and offers Continue", async () => {
  renderDialog(
    {
      pre_label_run: preLabelRunOf({
        state: "cancelled",
        assets_processed: 12,
        assets_total: 48,
        stopped_early: true,
        assets_labeled: 9,
      }),
    },
    { counts: { unannotated: 36, total: 48 } },
  );

  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  expect(await screen.findByText(/laboured over 12 of 48 assets and stopped/i)).not.toBeNull();
  expect(await screen.findByText(/36 assets remain untouched/i)).not.toBeNull();
  expect(screen.queryByRole("button", { name: /^start$/i })).toBeNull();

  const resume = (await screen.findByRole("button", { name: /^continue$/i })) as HTMLButtonElement;
  // Asserted directly: a disabled native button silently no-ops a click, so
  // clicking it and finding nothing happened would pass whether or not it was
  // actually enabled.
  expect(resume.disabled).toBe(false);
});

it("on reopen after a failed run, shows the handler's error and offers Try again", async () => {
  renderDialog(
    {
      pre_label_run: preLabelRunOf({
        state: "failed",
        assets_processed: 5,
        assets_total: 48,
        error: "the model server is unreachable",
        stopped_early: null,
        assets_labeled: null,
        regions_discarded: null,
        regions_out_of_bounds: null,
        annotations_replaced: null,
        assets_protected: null,
        owner: null,
        owner_liveness: null,
      }),
    },
    { counts: { unannotated: 43, total: 48 } },
  );

  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  expect(await screen.findByText("the model server is unreachable")).not.toBeNull();
  expect(await screen.findByText(/reached 5 of 48 assets before stopping/i)).not.toBeNull();
  expect(screen.queryByRole("button", { name: /^start$/i })).toBeNull();

  const retry = (await screen.findByRole("button", { name: /try again/i })) as HTMLButtonElement;
  expect(retry.disabled).toBe(false);
});

it("on reopen after a complete run, disables Start with its reason adjacent and offers Review", async () => {
  const onSegment = renderDialog(
    {
      pre_label_run: preLabelRunOf({
        state: "succeeded",
        assets_processed: 48,
        assets_total: 48,
        error: null,
        stopped_early: false,
        assets_labeled: 48,
        regions_discarded: 0,
        regions_out_of_bounds: 2,
      }),
    },
    { counts: { unannotated: 0, total: 48 } },
  );

  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  const start = (await screen.findByTestId("prelabel-submit")) as HTMLButtonElement;
  expect(start.disabled).toBe(true);
  // Nothing is pre-labeled here, so there is no replace to offer and the press
  // stays a dead `Start` — the other half of the distinction the test below pins.
  expect(screen.queryByTestId("prelabel-replace")).toBeNull();
  const reason = await screen.findByTestId("prelabel-blocked-reason");
  expect(reason.textContent).toMatch(/pre-labeled/i);
  expect((await screen.findByTestId("prelabel-summary")).textContent).toContain(
    "2 model regions were outside their asset and were skipped",
  );

  const edit = await screen.findByRole("button", { name: /edit these frames/i });
  await userEvent.click(edit);
  expect(onSegment).toHaveBeenCalledWith("pre_labeled");
});

it("offers the replacing re-run when a completed run left nothing untouched", async () => {
  renderDialog(
    {
      pre_label_run: preLabelRunOf({
        state: "succeeded",
        assets_processed: 48,
        assets_total: 48,
        error: null,
        stopped_early: false,
        assets_labeled: 48,
      }),
    },
    { counts: { unannotated: 0, pre_labeled: 48, total: 48 } },
  );

  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  const replace = (await screen.findByTestId("prelabel-replace")) as HTMLInputElement;
  expect(replace.checked).toBe(false);
  const again = (await screen.findByTestId("prelabel-run-again")) as HTMLButtonElement;
  expect(again.disabled).toBe(true);
  expect((await screen.findByTestId("prelabel-blocked-reason")).textContent).toMatch(/replace/i);

  await userEvent.click(replace);
  await waitFor(() => expect(again.disabled).toBe(false));
  expect(screen.queryByTestId("prelabel-blocked-reason")).toBeNull();
});

it("forgets a ticked replace once the dialog closes", async () => {
  renderDialog(
    {
      pre_label_run: preLabelRunOf({
        state: "succeeded",
        assets_processed: 48,
        assets_total: 48,
        error: null,
        stopped_early: false,
        assets_labeled: 48,
      }),
    },
    { counts: { unannotated: 0, pre_labeled: 48, total: 48 } },
  );

  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));
  await userEvent.click(await screen.findByTestId("prelabel-replace"));
  const again = (await screen.findByTestId("prelabel-run-again")) as HTMLButtonElement;
  await waitFor(() => expect(again.disabled).toBe(false));

  // This dialog is never unmounted — `PreLabelButton` keeps it mounted and
  // passes `job={null}` instead — so nothing but `close()` clears the tick,
  // and a reopened dialog arriving pre-armed would replace on the next press.
  await userEvent.click(screen.getAllByRole("button", { name: /^close$/i })[0]);
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  expect(((await screen.findByTestId("prelabel-replace")) as HTMLInputElement).checked).toBe(false);
  expect((screen.getByTestId("prelabel-run-again") as HTMLButtonElement).disabled).toBe(true);
  expect(await screen.findByTestId("prelabel-blocked-reason")).not.toBeNull();
});

it("will not let the tick change while a run is under way", async () => {
  renderDialog(
    {
      pre_label_run: preLabelRunOf({
        state: "running",
        assets_processed: 5,
        assets_total: 48,
        stopped_early: null,
        assets_labeled: null,
        regions_discarded: null,
        regions_out_of_bounds: null,
        annotations_replaced: null,
        assets_protected: null,
        owner: null,
        owner_liveness: null,
      }),
    },
    { counts: { unannotated: 43, pre_labeled: 5, total: 48 } },
  );

  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  expect(((await screen.findByTestId("prelabel-replace")) as HTMLInputElement).disabled).toBe(true);
});

it("stops promising Continue cannot duplicate a label once replace is ticked", async () => {
  renderDialog(
    {
      pre_label_run: preLabelRunOf({ state: "cancelled", assets_processed: 12, assets_total: 48 }),
    },
    { counts: { unannotated: 36, pre_labeled: 9, total: 48 } },
  );
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  const hint = await screen.findByTestId("prelabel-continue-hint");
  expect(hint.textContent).toMatch(/can.t create a duplicate label/i);

  // The sentence above is a promise about what a run reaches, and ticking
  // replace is precisely what breaks it.
  await userEvent.click(await screen.findByTestId("prelabel-replace"));
  await waitFor(() => expect(hint.textContent).not.toMatch(/duplicate label/i));
  expect(hint.textContent).toContain("rewrites the model labels on the 9 pre-labeled frames");
});

// --- choosing which of the model's shapes a run writes -------------------------

/** A detector whose model writes one shape: nothing to choose between. */
const BOX_DETECTOR = connectionOf({
  id: "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
  name: "box-detector",
  produces: ["bbox"],
});

/** The geometries a plan request named, in the order the query string carries them. */
function geometriesOf(request: Request): string[] {
  return new URL(request.url).searchParams.getAll("geometries");
}

/**
 * Answer the plan from the selection the request carries, the way the server
 * does: `produces` is the selection, and a polygon-only class is left out once
 * polygons are.
 */
function planFollowsSelection(): void {
  handlers.unshift((request) => {
    if (request.method !== "GET" || !/\/pre-label$/.test(new URL(request.url).pathname)) {
      return undefined;
    }
    const selected = geometriesOf(request);
    const produces = selected.length === 0 ? ["bbox", "polygon"] : selected;
    const asked = produces.includes("bbox") ? ["person", "car"] : [];
    const lane = produces.includes("polygon") ? [] : [{ name: "lane", reasons: ["no_producible_geometry"], conflicts_with: [] }];
    return {
      status: 200,
      body: planOf({
        produces,
        asked_classes: produces.includes("polygon") ? [...asked, "lane"] : asked,
        schema_pinned: true,
        excluded_classes: [{ name: "vehicle", reasons: ["required_attribute"], conflicts_with: [] }, ...lane],
      }),
    };
  });
}

it("offers no shape control when the model writes one shape, and sends no selection", async () => {
  renderDialog({}, { connections: [BOX_DETECTOR] });
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));
  await screen.findByTestId("prelabel-asked-classes");

  expect(screen.queryByTestId("prelabel-shapes")).toBeNull();
  const plan = sent.find((r) => r.method === "GET" && r.url.includes("/pre-label?"));
  expect(plan).toBeDefined();
  expect(geometriesOf(plan!)).toEqual([]);

  await userEvent.click(await screen.findByRole("button", { name: /start/i }));
  await waitFor(() => expect(sent.some((r) => r.method === "POST")).toBe(true));
  const post = sent.find((r) => r.method === "POST" && r.url.endsWith("/pre-label"));
  expect(JSON.parse(await post!.clone().text())).toEqual({
    connection_id: BOX_DETECTOR.id,
    minimum_confidence: 0.35,
    replace_model_labels: false,
  });
});

it("offers one ticked checkbox per shape when the model writes several, and reads the plan for them", async () => {
  renderDialog({}, { connections: [DETECTOR] });
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));

  const boxes = (await screen.findByTestId("prelabel-shape-bbox")) as HTMLInputElement;
  const polygons = screen.getByTestId("prelabel-shape-polygon") as HTMLInputElement;
  expect(boxes.checked).toBe(true);
  expect(polygons.checked).toBe(true);
  expect(screen.getByLabelText("Boxes")).toBe(boxes);
  expect(screen.getByLabelText("Polygons")).toBe(polygons);

  await screen.findByTestId("prelabel-asked-classes");
  const plan = sent.find((r) => r.method === "GET" && r.url.includes("/pre-label?"));
  expect(geometriesOf(plan!)).toEqual(["bbox", "polygon"]);
});

it("re-reads the plan for the ticked shapes and the prose follows the selection", async () => {
  renderDialog({}, { connections: [DETECTOR] });
  planFollowsSelection();
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));
  expect((await screen.findByTestId("prelabel-produces")).textContent).toBe(
    "Writes boxes or polygons.",
  );
  expect(screen.queryByTestId("prelabel-excluded-classes")?.textContent).not.toMatch(/lane/);

  await userEvent.click(screen.getByTestId("prelabel-shape-polygon"));

  await waitFor(() =>
    expect(screen.getByTestId("prelabel-produces").textContent).toBe("Writes boxes."),
  );
  expect(screen.getByTestId("prelabel-excluded-classes").textContent).toContain(
    "lane (no shape this model produces)",
  );
  const reread = sent.filter((r) => r.method === "GET" && r.url.includes("/pre-label?"));
  expect(geometriesOf(reread[reread.length - 1]!)).toEqual(["bbox"]);
});

it("blocks the launch with an explanation when no shape is ticked, and lifts it on a tick", async () => {
  renderDialog({}, { connections: [DETECTOR] });
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));
  const start = (await screen.findByTestId("prelabel-submit")) as HTMLButtonElement;
  await waitFor(() => expect(start.disabled).toBe(false));

  await userEvent.click(screen.getByTestId("prelabel-shape-bbox"));
  await userEvent.click(screen.getByTestId("prelabel-shape-polygon"));

  expect(start.disabled).toBe(true);
  expect((await screen.findByTestId("prelabel-shapes-error")).textContent).toMatch(
    /at least one shape/i,
  );

  await userEvent.click(screen.getByTestId("prelabel-shape-polygon"));
  await waitFor(() => expect(start.disabled).toBe(false));
  expect(screen.queryByTestId("prelabel-shapes-error")).toBeNull();
});

it("posts exactly the ticked shapes", async () => {
  renderDialog({}, { connections: [DETECTOR] });
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));
  await userEvent.click(await screen.findByTestId("prelabel-shape-bbox"));
  await userEvent.click(await screen.findByTestId("prelabel-submit"));

  await waitFor(() => expect(sent.some((r) => r.method === "POST")).toBe(true));
  const post = sent.find((r) => r.method === "POST" && r.url.endsWith("/pre-label"));
  const body = JSON.parse(await post!.clone().text()) as Record<string, unknown>;
  expect(body.geometries).toEqual(["polygon"]);
});

it("says in the selector what each connection writes, before one is chosen", async () => {
  renderDialog({}, { connections: [DETECTOR, BOX_DETECTOR] });
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));
  await userEvent.click(await screen.findByLabelText(/model/i));

  expect(
    screen.getByRole("option", { name: new RegExp(`${DETECTOR.name}.*boxes or polygons`) }),
  ).not.toBeNull();
  expect(
    screen.getByRole("option", { name: new RegExp(`${BOX_DETECTOR.name}.*boxes`) }),
  ).not.toBeNull();
  await userEvent.keyboard("{Escape}");
});

it("forgets an unticked shape when the model changes", async () => {
  const OTHER = connectionOf({
    id: "dddddddd-dddd-4ddd-8ddd-dddddddddddd",
    name: "other-detector",
    produces: ["bbox", "polygon"],
  });
  renderDialog({}, { connections: [DETECTOR, OTHER] });
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));
  await userEvent.click(await screen.findByTestId("prelabel-shape-polygon"));
  expect((screen.getByTestId("prelabel-shape-polygon") as HTMLInputElement).checked).toBe(false);

  await userEvent.click(await screen.findByLabelText(/model/i));
  await userEvent.click(screen.getByRole("option", { name: new RegExp(OTHER.name) }));

  await waitFor(() =>
    expect((screen.getByTestId("prelabel-shape-polygon") as HTMLInputElement).checked).toBe(true),
  );
});


const TAGGER = connectionOf({
  id: "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
  name: "siglip-2",
  model_id: "google/siglip2-base-patch16-224",
  produces: ["classification_tag"],
  offers: CLASSIFY_OFFERS,
});

const TAG_SCHEMA = [["classification_tag"], ["classification_tag"]];

async function openDialog(): Promise<void> {
  await userEvent.click(await screen.findByRole("button", { name: /pre-label/i }));
}

async function postedBody(): Promise<Record<string, unknown>> {
  await waitFor(() => expect(sent.some((r) => r.method === "POST")).toBe(true));
  const post = sent.find((r) => r.method === "POST" && r.url.endsWith("/pre-label"));
  return JSON.parse(await post!.clone().text());
}

it("asks a whole-image model for a policy and an optional score floor, not an affinity", async () => {
  renderDialog({}, { connections: [TAGGER], schema: TAG_SCHEMA });
  await openDialog();

  expect(await screen.findByTestId("prelabel-policy")).not.toBeNull();
  expect(screen.queryByText(/minimum prompt affinity/i)).toBeNull();
  expect((screen.getByTestId("prelabel-confidence") as HTMLInputElement).value).toBe("");
  const dialog = screen.getByTestId("pre-label-dialog").textContent ?? "";
  expect(dialog).toMatch(/raw similarity, not probabilities/i);
  expect(dialog).toMatch(/higher floor returns fewer labels/i);
  expect(dialog).toMatch(/never overwritten/i);
  expect(screen.getByTestId("prelabel-policy-multi_label").getAttribute("data-state")).toBe("on");
});

it("sends task and the default policy and leaves the floor off, so the server applies its own", async () => {
  renderDialog({}, { connections: [TAGGER], schema: TAG_SCHEMA });
  await openDialog();
  await userEvent.click(await screen.findByRole("button", { name: /start/i }));

  expect(await postedBody()).toEqual({
    connection_id: TAGGER.id,
    replace_model_labels: false,
    task: "classify",
    label_policy: "multi_label",
  });
});

it("reads the plan for the classify task", async () => {
  renderDialog({}, { connections: [TAGGER], schema: TAG_SCHEMA });
  await openDialog();
  await screen.findByTestId("prelabel-asked-classes");

  const plan = sent.find((r) => r.method === "GET" && r.url.includes("/pre-label?"));
  expect(new URL(plan!.url).searchParams.get("task")).toBe("classify");
});

it("keys a cached plan by task so a classify plan never answers a detect read", () => {
  expect(batchKeys.preLabelPlan("b", 1, "c", null, "classify")).not.toEqual(
    batchKeys.preLabelPlan("b", 1, "c", null, null),
  );
});

it("sends the chosen policy and a typed floor", async () => {
  renderDialog({}, { connections: [TAGGER], schema: TAG_SCHEMA });
  await openDialog();
  await userEvent.click(await screen.findByTestId("prelabel-policy-single_label"));
  await userEvent.type(screen.getByTestId("prelabel-confidence"), "0.02");
  await userEvent.click(screen.getByRole("button", { name: /start/i }));

  expect(await postedBody()).toEqual({
    connection_id: TAGGER.id,
    minimum_confidence: 0.02,
    replace_model_labels: false,
    task: "classify",
    label_policy: "single_label",
  });
});

it("says what single-label keeps, and refuses a floor outside 0 to 1", async () => {
  renderDialog({}, { connections: [TAGGER], schema: TAG_SCHEMA });
  await openDialog();
  await userEvent.click(await screen.findByTestId("prelabel-policy-single_label"));
  expect(screen.getByTestId("pre-label-dialog").textContent).toMatch(/only the top label.*none on an image that already has a tag/i);

  await userEvent.type(screen.getByTestId("prelabel-confidence"), "1.5");
  expect((screen.getByTestId("prelabel-submit") as HTMLButtonElement).disabled).toBe(true);
  await userEvent.clear(screen.getByTestId("prelabel-confidence"));
  expect((screen.getByTestId("prelabel-submit") as HTMLButtonElement).disabled).toBe(false);
});

it("keeps a region model's body free of task, policy and any new key on a mixed schema", async () => {
  renderDialog({}, { connections: [DETECTOR], schema: [["bbox"], ["classification_tag"]] });
  await openDialog();
  await screen.findByText(/minimum prompt affinity/i);
  expect(screen.queryByTestId("prelabel-policy")).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: /start/i }));

  expect(await postedBody()).toEqual({
    connection_id: DETECTOR.id,
    minimum_confidence: 0.35,
    replace_model_labels: false,
  });
  const plan = sent.find((r) => r.method === "GET" && r.url.includes("/pre-label?"));
  expect(new URL(plan!.url).searchParams.has("task")).toBe(false);
});

it("makes the run explicit on a mixed schema: choosing the tagger switches the dialog to a classify run", async () => {
  renderDialog({}, { connections: [DETECTOR, TAGGER], schema: [["bbox"], ["classification_tag"]] });
  await openDialog();
  await screen.findByText(/minimum prompt affinity/i);

  await userEvent.click(screen.getByTestId("prelabel-model"));
  await userEvent.click(await screen.findByRole("option", { name: new RegExp(TAGGER.name) }));

  expect(await screen.findByTestId("prelabel-policy")).not.toBeNull();
  expect(screen.queryByText(/minimum prompt affinity/i)).toBeNull();
});

it("will not offer a whole-image model for a schema with no image-level class", async () => {
  renderDialog({}, { connections: [TAGGER], schema: [["bbox"]] });
  await openDialog();

  expect(await screen.findByTestId("prelabel-no-connections")).not.toBeNull();
  expect((await screen.findByTestId("prelabel-unavailable")).textContent).toContain("It answers: Classify from words.");
  expect((screen.getByTestId("prelabel-submit") as HTMLButtonElement).disabled).toBe(true);
  expect(screen.queryByTestId("prelabel-policy")).toBeNull();
});

it("will not offer a detector for a schema of image-level classes alone", async () => {
  renderDialog({}, { connections: [DETECTOR], schema: TAG_SCHEMA });
  await openDialog();

  expect(await screen.findByTestId("prelabel-no-connections")).not.toBeNull();
  expect((screen.getByTestId("prelabel-submit") as HTMLButtonElement).disabled).toBe(true);
});

it("names the classes whose words collide, beside a classify run", async () => {
  renderDialog(
    {},
    {
      connections: [TAGGER],
      schema: [["classification_tag"], ["classification_tag"], ["bbox"]],
      plan: {
        status: 200,
        body: planOf({
          asked_classes: ["scene"],
          schema_pinned: true,
          produces: ["classification_tag"],
          excluded_classes: [
            { name: "Car", reasons: ["name_collision"], conflicts_with: ["car"] },
            { name: "car", reasons: ["name_collision"], conflicts_with: ["Car"] },
            { name: "truck", reasons: ["no_producible_geometry"], conflicts_with: [] },
          ],
          prompt: "text_detect",
          tasks: ["classify"],
        }),
      },
    },
  );
  await openDialog();

  expect((await screen.findByTestId("prelabel-excluded-classes")).textContent).toBe(
    "Not asked for: Car (reads as the same word as car); car (reads as the same word as Car); " +
      "truck (no shape this model produces).",
  );
});

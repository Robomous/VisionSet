/**
 * New project, end to end against stubbed endpoints: every step is required,
 * Create makes the project, its classes as version 1, the upload and the
 * draft batch — in that order — and a failure after the project exists picks
 * up where it stopped rather than making a second one.
 */

import { screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { geometryPage } from "../../testing/geometries";
import { renderWithData } from "../../testing/dataHarness";
import { ProjectsScreen } from "../ProjectsScreen";
import type { ProjectListItem } from "../queries";
import { NewProjectDialog } from "./NewProjectDialog";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const SOURCE = "22222222-2222-4222-8222-222222222222";
const JOB = "33333333-3333-4333-8333-333333333333";
const BATCH = "44444444-4444-4444-8444-444444444444";

type Answer = { status: number; body?: unknown };
type Handler = (request: Request) => Answer | undefined;

let handlers: Handler[] = [];
const sent: { readonly method: string; readonly path: string; readonly body: FormData | string }[] = [];

async function readBody(request: Request): Promise<FormData | string> {
  try {
    return await request.clone().formData();
  } catch {
    return await request.text();
  }
}

beforeEach(() => {
  handlers = [];
  sent.length = 0;
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    if (request.method !== "GET") sent.push({ method: request.method, path, body: await readBody(request) });
    for (const handler of handlers) {
      const answer = handler(request);
      if (answer !== undefined) {
        return new Response(JSON.stringify(answer.body ?? null), { status: answer.status, headers: { "content-type": "application/json" } });
      }
    }
    return new Response(JSON.stringify({ code: "NO_STUB", message: `${request.method} ${path}` }), { status: 500, headers: { "content-type": "application/json" } });
  });
  on("GET", /^\/projects$/, { status: 200, body: { items: [], total: 0 } });
  on("GET", /\/geometries$/, { status: 200, body: geometryPage() });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function on(method: string, pattern: RegExp, answer: Answer | (() => Answer)): void {
  handlers.unshift((request) => (request.method === method && pattern.test(new URL(request.url).pathname) ? (typeof answer === "function" ? answer() : answer) : undefined));
}

const CREATED = { id: PROJECT, name: "north-gate", description: null, thumbnail_asset_id: null, thumbnail_hash: null, created_at: null };
const SOURCE_OUT = { id: SOURCE, project_id: PROJECT, kind: "image_directory", name: "gate", registered_at: "2026-07-31T00:00:00.000000Z", frame: null, video: null };
const JOB_DONE = { id: JOB, source_id: SOURCE, state: "completed", error: null, batch_id: BATCH, batch_name: "first", processed: 2, total: 2, failures: [], group_label: null };

function listed(digest: Partial<ProjectListItem["digest"]>): ProjectListItem {
  return {
    ...CREATED,
    digest: {
      asset_count: 0,
      annotated_asset_count: 0,
      annotated_fraction: 0,
      class_count: 0,
      batch_count: 0,
      frames_left: 0,
      frames_in_review: 0,
      dataset_asset_count: 0,
      latest_release: null,
      last_activity_at: null,
      stage: "empty",
      ...digest,
    },
  };
}

function listOf(items: readonly ProjectListItem[]): Answer {
  return { status: 200, body: { items, total: items.length } };
}

/** The writes after the project's own all answer. */
function serverAccepts(): void {
  on("POST", /^\/projects$/, { status: 201, body: CREATED });
  on("POST", /\/schema\/versions$/, { status: 201, body: { published: { project_id: PROJECT, version: 1, classes: [] }, advanced_batches: [] } });
  on("POST", /\/sources\/images$/, { status: 201, body: SOURCE_OUT });
  on("POST", /\/ingest-jobs$/, { status: 202, body: { ...JOB_DONE, state: "running", processed: 0, batch_id: null } });
  on("GET", /\/ingest-jobs\//, { status: 200, body: JOB_DONE });
}

function open(onCreated = vi.fn(), onClose = vi.fn()): { readonly onCreated: typeof onCreated; readonly onClose: typeof onClose } {
  renderWithData(<NewProjectDialog open onClose={onClose} onCreated={onCreated} />);
  return { onCreated, onClose };
}

function reason(): string {
  return screen.getByTestId("create-reason").textContent ?? "";
}

/** Details, two classes, two images, a named batch — up to Review. */
async function walkToReview(): Promise<void> {
  await userEvent.type(await screen.findByTestId("project-name"), "north-gate");
  await userEvent.click(screen.getByTestId("create-continue"));
  // The step opens on one empty row, focused; Enter goes on to a new one.
  await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId("class-name-new-0")));
  await userEvent.type(screen.getByTestId("class-name-new-0"), "car{Enter}");
  await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId("class-name-new-1")));
  await userEvent.type(screen.getByTestId("class-name-new-1"), "bus");
  await waitFor(() => expect(screen.getAllByTestId("new-project-class")).toHaveLength(2));
  await userEvent.click(screen.getByTestId("create-continue"));
  await userEvent.upload(await screen.findByTestId("file-input"), [new File(["a"], "gate_001.png", { type: "image/png" }), new File(["b"], "gate_002.png", { type: "image/png" })]);
  await userEvent.click(screen.getByTestId("create-continue"));
  // Arriving at Batch puts the focus in its name.
  await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId("batch-name")));
  await userEvent.type(screen.getByTestId("batch-name"), "first");
  await userEvent.click(screen.getByTestId("create-continue"));
  await screen.findByTestId("new-project-review");
}

describe("New project", () => {
  it("goes on from no step until it has what it needs, and says why beside Continue", async () => {
    open();
    await screen.findByTestId("project-name");
    expect(screen.getByTestId("create-continue")).toHaveProperty("disabled", true);
    expect(reason()).toBe("Name the project to continue.");

    await userEvent.type(screen.getByTestId("project-name"), "north-gate");
    await userEvent.click(screen.getByTestId("create-continue"));
    // Everything is on screen from the start: one empty row, its colour, shape and attributes, under headed columns.
    await screen.findByTestId("class-name-new-0");
    expect(screen.getByTestId("class-color-trigger-new-0")).not.toBeNull();
    expect(screen.getByTestId("class-geometry-new-0")).not.toBeNull();
    expect(screen.getByTestId("class-attributes-new-0").getAttribute("aria-label")).toBe("Attributes of class 1: none");
    expect(screen.getByRole("img", { name: "About classes" })).not.toBeNull();
    expect(reason()).toBe("Add a class to continue.");
    // A step after an unfinished one is not offered.
    expect(within(screen.getByTestId("new-project-step-assets")).getByRole("button")).toHaveProperty("disabled", true);

    await userEvent.type(screen.getByTestId("class-name-new-0"), "car");
    await userEvent.click(screen.getByTestId("create-continue"));
    await screen.findByTestId("file-input");
    // No media runtime here, so no clip is offered — and the reason does not mention one.
    expect(reason()).toBe("Add images or scans to continue.");
    expect(screen.getByTestId("create-continue")).toHaveProperty("disabled", true);
  });

  it("creates the project, its classes, the upload and the draft batch in order, then opens it", async () => {
    serverAccepts();
    const { onCreated, onClose } = open();
    await walkToReview();
    expect(sent).toHaveLength(0);

    await userEvent.click(screen.getByTestId("create-submit"));

    // Done, it says so, and opening the project is the one press left.
    const openIt = await screen.findByRole("button", { name: "Open north-gate" });
    expect(onCreated).not.toHaveBeenCalled();
    await userEvent.click(openIt);
    expect(onCreated).toHaveBeenCalledWith(PROJECT);
    expect(onClose).toHaveBeenCalled();
    expect(sent.map((one) => `${one.method} ${one.path}`)).toEqual([
      "POST /projects",
      `POST /projects/${PROJECT}/schema/versions`,
      `POST /projects/${PROJECT}/sources/images`,
      `POST /sources/${SOURCE}/ingest-jobs`,
    ]);
    const schema = JSON.parse(sent[1]?.body as string) as { classes: { name: string }[]; provenance: string };
    expect(schema.classes.map((one) => one.name)).toEqual(["car", "bus"]);
    expect(schema.provenance).toBe("curated");
    expect((sent[2]?.body as FormData).getAll("files")).toHaveLength(2);
    // The batch takes the name typed on its step.
    expect(JSON.parse(sent[3]?.body as string)).toMatchObject({ batch_name: "first" });
  });

  it("says a refused name where it stopped, and goes back to editing with nothing made", async () => {
    on("POST", /^\/projects$/, { status: 409, body: { code: "PROJECT_NAME_TAKEN", message: "a project named 'North-Gate' already exists" } });
    const { onCreated } = open();
    await walkToReview();

    await userEvent.click(screen.getByTestId("create-submit"));

    const error = await screen.findByTestId("create-error");
    expect(error.textContent).toContain("a project named 'North-Gate' already exists");
    expect(error.textContent).not.toContain("PROJECT_NAME_TAKEN");
    await userEvent.click(screen.getByTestId("create-back"));
    await screen.findByTestId("new-project-review");
    expect(onCreated).not.toHaveBeenCalled();
  });

  it("picks up after the project from where a write stopped, never making a second project", async () => {
    serverAccepts();
    let refuse = true;
    on("POST", /\/schema\/versions$/, () =>
      refuse ? { status: 500, body: { code: "INTERNAL", message: "The schema could not be saved." } } : { status: 201, body: { published: { project_id: PROJECT, version: 1, classes: [] }, advanced_batches: [] } },
    );
    const { onCreated } = open();
    await walkToReview();
    await userEvent.click(screen.getByTestId("create-submit"));

    await screen.findByTestId("create-error");
    // The project exists by now, so it can be opened as it stands.
    expect(screen.getByTestId("create-open-project")).not.toBeNull();
    refuse = false;
    await userEvent.click(screen.getByTestId("create-retry"));

    await userEvent.click(await screen.findByRole("button", { name: "Open north-gate" }));
    expect(onCreated).toHaveBeenCalledWith(PROJECT);
    expect(sent.filter((one) => one.path === "/projects")).toHaveLength(1);
  });

  it.each([
    ["completed", JOB_DONE],
    ["failed", { ...JOB_DONE, state: "failed", error: "the disk is full", batch_id: null, processed: 1 }],
  ])("refreshes the projects list behind it when the import has %s", async (_, job) => {
    serverAccepts();
    let settled = false;
    on("GET", /\/ingest-jobs\//, () => {
      settled = true;
      return { status: 200, body: job };
    });
    on("GET", /^\/projects$/, () => listOf(sent.length === 0 ? [] : [listed({ asset_count: settled ? 2 : 0, class_count: 2 })]));
    renderWithData(<ProjectsScreen onOpenProject={vi.fn()} />);
    await userEvent.click(screen.getByTestId("new-project"));
    await walkToReview();

    await userEvent.click(screen.getByTestId("create-submit"));

    const assets = async (): Promise<string | null | undefined> => (await screen.findByTestId("project-north-gate")).querySelectorAll("td")[1]?.textContent;
    await waitFor(async () => expect(await assets()).toBe("2"));
  });

  it("shows the classes on the projects list when the upload after them is refused", async () => {
    serverAccepts();
    on("POST", /\/sources\/images$/, { status: 500, body: { code: "INTERNAL", message: "The upload could not be saved." } });
    let classes = 0;
    on("POST", /\/schema\/versions$/, () => {
      classes = 2;
      return { status: 201, body: { published: { project_id: PROJECT, version: 1, classes: [] }, advanced_batches: [] } };
    });
    on("GET", /^\/projects$/, () => listOf(sent.length === 0 ? [] : [listed({ class_count: classes })]));
    renderWithData(<ProjectsScreen onOpenProject={vi.fn()} />);
    await userEvent.click(screen.getByTestId("new-project"));
    await walkToReview();

    await userEvent.click(screen.getByTestId("create-submit"));

    await screen.findByTestId("create-error");
    await waitFor(() => expect(screen.getByTestId("project-north-gate").querySelectorAll("td")[3]?.textContent).toBe("2"));
  });

  it("asks before closing on what was entered, and closes at once on nothing", async () => {
    const { onClose } = open();
    await userEvent.click(await screen.findByTestId("create-project-close"));
    expect(onClose).toHaveBeenCalledTimes(1);

    await userEvent.type(screen.getByTestId("project-name"), "north-gate");
    await userEvent.click(screen.getByTestId("create-project-close"));
    const guard = await screen.findByTestId("create-discard");
    expect(guard.textContent).toContain("The name “north-gate” will be lost.");
    expect(onClose).toHaveBeenCalledTimes(1);
    await userEvent.click(screen.getByTestId("create-discard-confirm"));
    expect(onClose).toHaveBeenCalledTimes(2);
  });
});

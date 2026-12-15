/**
 * The New-model list's search and Task dropdown, through the dialog as the
 * Models page opens it. The filtering itself is `modelListFilter.test.ts`;
 * this is what the form does around it.
 */

import { screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { ModelsScreen } from "./ModelsScreen";
import { renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver.js";

type Answer = { status: number; body?: unknown };
let handlers: ((request: Request) => Answer | undefined)[] = [];
const sent: { method: string; path: string; body: string }[] = [];

beforeEach(() => {
  handlers = [];
  sent.length = 0;
  stubResizeObserver();
  vi.stubGlobal("fetch", async (input: RequestInfo | URL, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(String(input), init);
    sent.push({ method: request.method, path: new URL(request.url).pathname, body: await request.clone().text() });
    for (const handler of handlers) {
      const answer = handler(request);
      if (answer !== undefined) {
        return new Response(JSON.stringify(answer.body ?? null), {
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

afterEach(() => vi.unstubAllGlobals());

function on(method: string, pattern: RegExp, answer: Answer): void {
  handlers.push((request) =>
    request.method === method && pattern.test(new URL(request.url).pathname) ? answer : undefined,
  );
}

const SEGMENT = { task: "segment", prompt: "point_suggest", produces: ["polygon"], modality: "image" };
const DETECT = { task: "detect", prompt: "text_detect", produces: ["bbox"], modality: "image" };
const TRACK = { task: "track", prompt: "unprompted", produces: ["bbox"], modality: "image" };

const SAM_BASE_PLUS = "facebook/sam2.1-hiera-base-plus";
const SAM3 = "facebook/sam3";
const DINO_TINY = "IDEA-Research/grounding-dino-tiny";
const LEGACY = "acme/legacy-seg";
const TRACKER = "acme/tracker";

function curated(model_id: string, family: string, overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    provider_id: "acme",
    model_id,
    model_revision: "0".repeat(40),
    family,
    capability: "point_suggest",
    hint: `${model_id} hint`,
    access_note: null,
    access_url: null,
    admission: { state: "admitted", reason: null },
    runtime: { supported: true, code: null, reason: null },
    weights_cache: null,
    bytes_needed: null,
    ...overrides,
  };
}

/** Nine offers: five segmenters, one of them also detecting; two detectors; a legacy entry; a task this build has no name for. */
const SERVED = {
  items: [
    {
      provider_id: "acme",
      families: {},
      runtime: {},
      offers: { sam: [SEGMENT], sam3: [SEGMENT, DETECT], dino: [DETECT], tracker: [TRACK] },
      curated: [
        curated("facebook/sam2.1-hiera-tiny", "sam"),
        curated("facebook/sam2.1-hiera-small", "sam"),
        curated(SAM_BASE_PLUS, "sam"),
        curated("facebook/sam2.1-hiera-large", "sam"),
        curated(SAM3, "sam3", {
          access_note: "Ask for access first.",
          access_url: "https://huggingface.co/facebook/sam3",
          weights_cache: { status: "available", files_expected: 3, files_missing: 0, files_damaged: 0, bytes_cached: 10, bytes_total: 10 },
          bytes_needed: 0,
        }),
        curated(DINO_TINY, "dino", { capability: "text_detect" }),
        curated("IDEA-Research/grounding-dino-base", "dino", { capability: "text_detect" }),
        curated(LEGACY, "legacy"),
        curated(TRACKER, "tracker", { capability: "unprompted" }),
      ],
    },
  ],
  total: 1,
  runtime: { tier: "modern", platform: "linux", architecture: "x86_64", platform_label: "Linux (x86_64)", python: "3.12.4", implementation: "cpython", versions: {}, devices: ["cpu"], device_probe: { status: "not_probed", cuda_visible_devices: null, devices: [] }, reasons: [] },
};

function serve(body: unknown = SERVED): void {
  on("GET", /^\/inference\/connections$/, { status: 200, body: { items: [], total: 0 } });
  on("GET", /\/inference\/providers$/, { status: 200, body });
  on("GET", /^\/inference\/download-size$/, {
    status: 200,
    body: { model_id: "m", model_revision: "r", total_bytes: 1000, file_count: 1, cached_bytes: 0, needed_bytes: 1000 },
  });
}

async function openNew(): Promise<HTMLElement> {
  await userEvent.click(await screen.findByTestId("new-connection"));
  const dialog = await screen.findByTestId("connection-dialog");
  await within(dialog).findByTestId("connection-model");
  return dialog;
}

function list(): HTMLElement {
  return screen.getByTestId("connection-model");
}

function headings(): string[] {
  return Array.from(list().querySelectorAll("p")).map((one) => one.textContent ?? "");
}

function shownIds(): string[] {
  return [...new Set(within(list()).getAllByRole("radio").map((one) => one.dataset.testid!.replace(/^model-option-/, "")))];
}

async function chosen(modelId: string): Promise<void> {
  await waitFor(() => expect(screen.getAllByTestId(`model-option-${modelId}`)[0]!.getAttribute("aria-checked")).toBe("true"));
}

async function search(text: string): Promise<void> {
  await userEvent.type(screen.getByTestId("model-search"), text);
}

async function pickTask(name: string): Promise<void> {
  await userEvent.click(screen.getByTestId("model-task"));
  await userEvent.click(screen.getByRole("option", { name }));
}

it("offers a search and a Task dropdown, All first, the declared tasks named and an unknown one raw", async () => {
  serve();
  renderWithData(<ModelsScreen />);
  await openNew();

  expect(screen.getByTestId("model-search").getAttribute("type")).toBe("search");
  expect(screen.getByTestId("model-task").textContent).toBe("All tasks");
  await userEvent.click(screen.getByTestId("model-task"));
  expect(screen.getAllByRole("option").map((one) => one.textContent)).toEqual(["All tasks", "Segment", "Detect", "track"]);
});

it("withholds the search at six models or fewer, and the Task dropdown below two tasks", async () => {
  const few = structuredClone(SERVED);
  few.items[0]!.curated = few.items[0]!.curated.filter((one) => one.family === "sam");
  serve(few);
  renderWithData(<ModelsScreen />);
  await openNew();

  expect(screen.queryByTestId("model-search")).toBeNull();
  expect(screen.queryByTestId("model-task")).toBeNull();
  expect(screen.queryByTestId("model-filters")).toBeNull();
});

it("narrows by a trimmed, case-insensitive piece of the id, counts what is shown, and keeps Custom", async () => {
  serve();
  renderWithData(<ModelsScreen />);
  await openNew();
  expect(screen.getByTestId("model-count").textContent).toBe("");
  expect(screen.getByTestId("model-count").getAttribute("aria-live")).toBe("polite");

  await search("  DINO ");

  expect(shownIds()).toEqual([DINO_TINY, "IDEA-Research/grounding-dino-base", "custom"]);
  expect(headings()).toEqual(["Detect — describe in text"]);
  expect(screen.getByTestId("model-count").textContent).toBe("2 of 9 models");
});

it("narrows to one task's headings: a two-task model only under that task, a legacy entry under All only", async () => {
  serve();
  renderWithData(<ModelsScreen />);
  await openNew();
  expect(shownIds()).toContain(LEGACY);
  expect(screen.getAllByTestId(`model-option-${SAM3}`)).toHaveLength(2);

  await pickTask("Detect");

  expect(headings()).toEqual(["Detect — describe in text"]);
  expect(shownIds()).toEqual([SAM3, DINO_TINY, "IDEA-Research/grounding-dino-base", "custom"]);
  expect(screen.getAllByTestId(`model-option-${SAM3}`)).toHaveLength(1);
  expect(screen.getByTestId("model-count").textContent).toBe("3 of 9 models");

  await pickTask("track");
  expect(shownIds()).toEqual([TRACKER, "custom"]);

  await pickTask("All tasks");
  expect(shownIds()).toContain(LEGACY);
  expect(screen.getByTestId("model-count").textContent).toBe("");
});

it("keeps the markers a row carries when the list is filtered", async () => {
  serve();
  renderWithData(<ModelsScreen />);
  await openNew();

  await search("sam3");

  const row = screen.getAllByTestId(`model-option-${SAM3}`)[0]!;
  expect(within(row).getByTestId("gated-badge")).not.toBeNull();
  expect(within(row).getByTestId("model-cache")).not.toBeNull();
  expect(within(row).getAllByTestId("model-tasks")).toHaveLength(1);
});

it("never moves the selection, says when it is hidden, and Create still sends it", async () => {
  serve();
  on("POST", /^\/inference\/connections$/, { status: 500, body: { code: "X", message: "refused" } });
  renderWithData(<ModelsScreen />);
  await openNew();
  await chosen(SAM_BASE_PLUS);

  await pickTask("Detect");

  expect(screen.queryAllByTestId(`model-option-${SAM_BASE_PLUS}`)).toHaveLength(0);
  expect(screen.getByTestId("model-hidden").textContent).toContain(SAM_BASE_PLUS);
  expect(screen.getByTestId("connection-name")).toHaveProperty("value", "sam2.1-hiera-base-plus");
  await userEvent.click(screen.getByTestId("connection-submit"));
  await waitFor(() => expect(sent.some((one) => one.method === "POST")).toBe(true));
  expect(JSON.parse(sent.find((one) => one.method === "POST")!.body)).toMatchObject({ model_id: SAM_BASE_PLUS });

  await userEvent.click(screen.getByTestId("model-hidden-clear"));
  expect(screen.queryByTestId("model-hidden")).toBeNull();
  expect(screen.getByTestId("model-task").textContent).toBe("All tasks");
  await chosen(SAM_BASE_PLUS);
});

it("says nothing matches, offers Clear filters, and still offers Custom", async () => {
  serve();
  renderWithData(<ModelsScreen />);
  await openNew();

  await search("nothing-like-this");

  expect(within(list()).getByTestId("model-none").textContent).toContain("No model matches the filters.");
  expect(shownIds()).toEqual(["custom"]);
  expect(screen.getByTestId("model-count").textContent).toBe("0 of 9 models");
  // Said once: the list's own Clear filters, not a second one in the hidden notice.
  expect(screen.queryByTestId("model-hidden-clear")).toBeNull();

  await userEvent.click(screen.getByTestId("model-clear-filters"));
  expect(screen.getByTestId("model-search")).toHaveProperty("value", "");
  expect(document.activeElement).toBe(screen.getByTestId("model-search"));
  expect(shownIds()).toContain(LEGACY);
});

it("clears a search on Escape and stays open; Escape in an empty search closes", async () => {
  serve();
  renderWithData(<ModelsScreen />);
  await openNew();
  await search("dino");

  await userEvent.keyboard("{Escape}");
  expect(screen.getByTestId("model-search")).toHaveProperty("value", "");
  expect(screen.getByTestId("connection-dialog")).not.toBeNull();

  await userEvent.keyboard("{Escape}");
  await waitFor(() => expect(screen.queryByTestId("connection-dialog")).toBeNull());
});

it("moves the arrow keys only through the rows the filters leave", async () => {
  serve();
  renderWithData(<ModelsScreen />);
  await openNew();
  await chosen(SAM_BASE_PLUS);
  await search("dino");

  screen.getByTestId(`model-option-${DINO_TINY}`).focus();
  await userEvent.keyboard("{ArrowDown}");
  await chosen("IDEA-Research/grounding-dino-base");
  await userEvent.keyboard("{ArrowDown}");
  await chosen("custom");
  await userEvent.keyboard("{ArrowDown}");
  await chosen(DINO_TINY);
  expect(document.activeElement).toBe(screen.getByTestId(`model-option-${DINO_TINY}`));
});

it("opens again with no filters and the focus on the selected model", async () => {
  serve();
  renderWithData(<ModelsScreen />);
  await openNew();
  await chosen(SAM_BASE_PLUS);
  await search("dino");
  await pickTask("Detect");
  await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
  await waitFor(() => expect(screen.queryByTestId("connection-dialog")).toBeNull());

  await openNew();
  await chosen(SAM_BASE_PLUS);

  expect(screen.getByTestId("model-search")).toHaveProperty("value", "");
  expect(screen.getByTestId("model-task").textContent).toBe("All tasks");
  await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId(`model-option-${SAM_BASE_PLUS}`)));
});

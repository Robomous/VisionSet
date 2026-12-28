/**
 * The batch delete control: one component, one gate.
 *
 * Three claims here that nothing else in the suite makes:
 *
 * 1. **Availability is the wire's**, not a rule this client keeps. Every case
 *    below builds its batch from `batchActions(state, { settled: false })` — the transcription of
 *    `capabilities.py` — so a state's answer changes here only when the kernel's
 *    does. `completed` renders the button disabled *with the reason* (its tooltip), which is the
 *    `ui-capabilities` requirement that a meaningful-but-unavailable action
 *    explains itself.
 * 2. **The dialog's numbers are the server's.** They come from the deletion read,
 *    and Delete waits for them.
 * 3. **Every mount is the same component.** The last case is what turns a fork
 *    into a failure rather than a duplication.
 *
 * The request is stubbed, never the question: the DELETE goes out on every path
 * that reaches it, and the refusal comes back from the stub.
 */

import { screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DeleteBatchButton } from "./DeleteBatch";
import type { Batch } from "./queries";
import { harnessQueryClient, renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { batchActions } from "../testing/wire.fixtures.js";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const BATCH = "55555555-5555-4555-8555-555555555555";

type Answer = { status: number; body?: unknown };
let handlers: ((request: Request) => Answer | undefined)[] = [];
const sent: Request[] = [];

beforeEach(() => {
  stubResizeObserver();
  handlers = [];
  sent.length = 0;
  vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(String(input), init);
    sent.push(request);
    for (const handler of handlers) {
      const answer = handler(request);
      if (answer !== undefined) {
        return Promise.resolve(
          new Response(answer.status === 204 ? null : JSON.stringify(answer.body ?? null), {
            status: answer.status,
            headers: { "content-type": "application/json" },
          }),
        );
      }
    }
    return Promise.resolve(
      new Response(JSON.stringify({ code: "NO_STUB", message: request.url }), {
        status: 500,
        headers: { "content-type": "application/json" },
      }),
    );
  });
});

afterEach(() => vi.unstubAllGlobals());

function on(method: string, pattern: RegExp, answer: Answer): void {
  handlers.push((request) =>
    request.method === method && pattern.test(new URL(request.url).pathname) ? answer : undefined,
  );
}

function batch(state: Batch["state"], overrides: Partial<Batch> = {}): Batch {
  return {
    id: BATCH,
    project_id: PROJECT,
    name: "drive-01",
    state,
    schema_version: state === "draft" ? null : 1,
    asset_count: 48,
    allowed_actions: batchActions(state, { settled: false }),
    modalities: ["image"],
    promoted_asset_count: 0,
    parent_batch_id: null,
    pre_label_run: null,
    progress: {
      unannotated: 48,
      pre_labeled: 0,
      annotated: 0,
      skipped: 0,
      review_pending: 0,
      accepted: 0,
      total: state === "draft" ? 0 : 48,
    },
    ...overrides,
  };
}

function counted({ going, kept, labels }: { going: number; kept: number; labels: number }): void {
  on("GET", /\/batches\/[^/]+\/deletion$/, {
    status: 200,
    body: { assets_deleted: going, assets_kept: kept, annotations_deleted: labels },
  });
}

function submit(): HTMLButtonElement {
  return screen.getByTestId("delete-batch-submit") as HTMLButtonElement;
}

async function pressDelete(): Promise<void> {
  await waitFor(() => expect(submit().disabled).toBe(false));
  await userEvent.click(submit());
}

/** Press the delete button, and hand it back. */
async function openMenu(): Promise<HTMLElement> {
  const button = screen.getByTestId("delete-batch-drive-01");
  await userEvent.click(button);
  return button;
}

/** The delete button without pressing it. */
function deleteButton(): HTMLButtonElement {
  return screen.getByTestId("delete-batch-drive-01") as HTMLButtonElement;
}

describe("what the delete button offers", () => {
  it.each(["draft", "approved", "in_annotation"] as const)(
    "offers delete on a %s batch, because the wire declares it",
    async (state) => {
      renderWithData(<DeleteBatchButton batch={batch(state)} projectId={PROJECT} />);

      expect(deleteButton().disabled).toBe(false);
      expect(deleteButton().getAttribute("aria-label")).toBe("Delete batch");
    },
  );

  it("disables it on a completed batch and says why, rather than hiding it", async () => {
    renderWithData(<DeleteBatchButton batch={batch("completed")} projectId={PROJECT} />);

    expect(deleteButton().getAttribute("aria-disabled")).toBe("true");
    // The reason is the tooltip's, reached by keyboard: the withheld button stays focusable.
    await userEvent.tab();
    expect((await screen.findAllByText(/kept as the record of finished work/)).length).toBeGreaterThan(0);
  });

  it("still offers it on a completed batch that declares it — the declaration decides", () => {
    renderWithData(<DeleteBatchButton batch={batch("completed", { allowed_actions: ["delete", "promote"] })} projectId={PROJECT} />);

    expect(deleteButton().getAttribute("aria-disabled")).toBeNull();
  });

  it("withholds it with its reason while the batch may yet be deleted", async () => {
    renderWithData(<DeleteBatchButton batch={batch("in_annotation", { allowed_actions: ["complete"] })} projectId={PROJECT} />);

    expect(deleteButton().getAttribute("aria-disabled")).toBe("true");
    // The reason is the tooltip's, reached by keyboard: the withheld button stays focusable.
    await userEvent.tab();
    expect((await screen.findAllByText(/can’t be deleted right now/)).length).toBeGreaterThan(0);
  });

  it("follows the declaration and not the state word, when the two disagree", async () => {
    /*
     * **The one case a mirror cannot pass**, and the reason it is here.
     *
     * `batch.state !== "completed"` gives the same answer as the wire for every
     * state this server has today — which is exactly the shape of the mirror
     * `batchState.ts` carried until it drifted and shipped two blockers. A test
     * built only from agreeing fixtures cannot tell the two implementations
     * apart, so this one hands the component a batch whose declaration and state
     * word disagree and asserts the *declaration* wins.
     *
     * Not a contrived pair, either: it is what a newer server looks like from an
     * older client, which is the case the contract exists for.
     */
    renderWithData(
      <DeleteBatchButton
        batch={batch("in_annotation", { allowed_actions: ["complete", "repin"] })}
        projectId={PROJECT}
      />,
    );

    expect(deleteButton().getAttribute("aria-disabled")).toBe("true");
    await userEvent.click(deleteButton());
    expect(screen.queryByTestId("delete-batch-dialog")).toBeNull();
    expect(sent).toEqual([]);
  });

  it("does not open the dialog from a disabled button", async () => {
    renderWithData(<DeleteBatchButton batch={batch("in_annotation", { allowed_actions: ["complete"] })} projectId={PROJECT} />);

    await openMenu();

    expect(screen.queryByTestId("delete-batch-dialog")).toBeNull();
    expect(sent).toEqual([]);
  });
});

describe("what the dialog says", () => {
  async function said(over: Partial<Batch>, counts: Parameters<typeof counted>[0]): Promise<string> {
    counted(counts);
    renderWithData(<DeleteBatchButton batch={batch("draft", over)} projectId={PROJECT} />);
    await openMenu();
    await waitFor(() => expect(submit().disabled).toBe(false));
    return screen.getByTestId("delete-batch-dialog").textContent ?? "";
  }

  it("says the images and their annotations are deleted permanently, and how many stay", async () => {
    const text = await said({}, { going: 46, kept: 2, labels: 120 });

    expect(text).toContain("permanently deletes 46 images and their 120 annotations.");
    expect(text).toContain("2 images stay, with their annotations, because another batch, the dataset or a release uses them.");
    expect(text).not.toContain("The annotations stay.");
  });

  it.each([
    [{ modalities: ["point_cloud"] }, { going: 1, kept: 1, labels: 1 }, "deletes 1 scan and its 1 annotation.", "1 scan stays, with its annotations, because another batch, the dataset or a release uses it."],
    [{ modalities: ["image"] }, { going: 3, kept: 0, labels: 0 }, "deletes 3 images, which have no annotations.", "This can’t be undone."],
    [{ modalities: ["image", "point_cloud"] }, { going: 5, kept: 4, labels: 2 }, "deletes 5 assets and their 2 annotations.", "4 assets stay"],
  ] satisfies [Partial<Batch>, Parameters<typeof counted>[0], string, string][])(
    "words %o holding %o",
    async (over, counts, going, rest) => {
      const text = await said(over, counts);

      expect(text).toContain(going);
      expect(text).toContain(rest);
    },
  );

  it("leaves out what is zero", async () => {
    const kept = await said({}, { going: 0, kept: 3, labels: 0 });

    expect(kept).not.toContain("permanently deletes");
    expect(kept).toContain("3 images stay");
  });

  it("keeps Delete disabled while the numbers load, and when they cannot be read, until a retry", async () => {
    let answer: Answer | undefined;
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => (release = resolve));
    const answering = globalThis.fetch;
    vi.stubGlobal("fetch", async (input: RequestInfo | URL, init?: RequestInit) => {
      await held;
      return answering(input, init);
    });
    handlers.push((request) => (request.url.endsWith("/deletion") ? answer : undefined));
    answer = { status: 409, body: { code: "WORKSPACE_BUSY", message: "busy" } };
    renderWithData(<DeleteBatchButton batch={batch("draft")} projectId={PROJECT} />);

    await openMenu();
    expect(screen.getByTestId("delete-batch-dialog").textContent).toContain("Counting what this deletes");
    expect(submit().disabled).toBe(true);
    // One live region throughout, so each change of its text is announced.
    const dialog = screen.getByTestId("delete-batch-dialog");
    const live = within(dialog).getByRole("status");
    expect(document.getElementById(dialog.getAttribute("aria-describedby") ?? "")?.contains(live)).toBe(true);

    release();
    expect((await screen.findByTestId("delete-batch-count-error")).textContent).toContain("Couldn’t count");
    expect(submit().disabled).toBe(true);

    answer = { status: 200, body: { assets_deleted: 7, assets_kept: 0, annotations_deleted: 0 } };
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(submit().disabled).toBe(false));
    expect(screen.queryByTestId("delete-batch-count-error")).toBeNull();
    expect(within(dialog).getByRole("status")).toBe(live);
    expect(live.textContent).toContain("deletes 7 images");
  });

  it("counts again each time it opens", async () => {
    const text = await said({}, { going: 1, kept: 0, labels: 0 });
    expect(text).toContain("deletes 1 image,");
    await userEvent.click(screen.getByText("Cancel"));
    await waitFor(() => expect(screen.queryByTestId("delete-batch-dialog")).toBeNull());

    handlers = [];
    counted({ going: 9, kept: 0, labels: 0 });
    await openMenu();

    expect(screen.getByTestId("delete-batch-dialog").textContent).not.toContain("1 image");
    await waitFor(() => expect(screen.getByTestId("delete-batch-dialog").textContent).toContain("deletes 9 images"));
  });
});

describe("what pressing Delete does", () => {
  it("sends the delete with the confirmation the dialog already took", async () => {
    counted({ going: 48, kept: 0, labels: 0 });
    on("DELETE", /\/batches\/[^/]+$/, { status: 204 });
    const gone = vi.fn();
    renderWithData(
      <DeleteBatchButton batch={batch("draft")} projectId={PROJECT} onDeleted={gone} />,
    );

    await openMenu();
    await pressDelete();

    await waitFor(() => expect(gone).toHaveBeenCalledTimes(1));
    const request = sent.find((one) => one.method === "DELETE");
    expect(request).toBeDefined();
    const url = new URL(request!.url);
    expect(url.pathname).toBe(`/batches/${BATCH}`);
    // The gate is a query parameter, so the retry is the identical request plus
    // one — and the dialog in front of the hook is what satisfies it.
    expect(url.searchParams.get("confirm")).toBe("true");
  });

  it("reads again everything the deleted images were counted in, and never the deleted batch", async () => {
    counted({ going: 48, kept: 0, labels: 0 });
    on("DELETE", /\/batches\/[^/]+$/, { status: 204 });
    const gone = vi.fn();
    const client = harnessQueryClient();
    renderWithData(<DeleteBatchButton batch={batch("draft")} projectId={PROJECT} onDeleted={gone} />, {
      queryClient: client,
    });
    const stale = [
      ["home"],
      ["projects", PROJECT, "stats"],
      ["projects", PROJECT, "assets", "all", 0, "any"],
      ["projects", PROJECT, "sources"],
      ["projects", PROJECT, "batches"],
      ["projects", PROJECT, "curation-views"],
      ["sources", "s"],
      ["tracks", "source", "s"],
      ["occurrences", "source", "s"],
    ];
    for (const key of stale) client.setQueryData(key, {});
    client.setQueryData(["batches", BATCH, "assets"], {});

    await openMenu();
    await pressDelete();

    await waitFor(() => expect(gone).toHaveBeenCalledTimes(1));
    for (const key of stale) expect(client.getQueryState(key)?.isInvalidated, key.join("/")).toBe(true);
    expect(client.getQueryState(["batches", BATCH, "assets"])).toBeUndefined();
    expect(sent.filter((one) => one.url.endsWith("/deletion"))).toHaveLength(1);
  });

  it("renders a refusal as prose and leaves the dialog open", async () => {
    counted({ going: 48, kept: 0, labels: 0 });
    on("DELETE", /\/batches\/[^/]+$/, {
      status: 409,
      body: {
        code: "BATCH_IMMUTABLE",
        message: "batch 'drive-01' is 'completed' and cannot be deleted",
      },
    });
    const gone = vi.fn();
    renderWithData(
      <DeleteBatchButton batch={batch("draft")} projectId={PROJECT} onDeleted={gone} />,
    );

    await openMenu();
    await pressDelete();

    const said = (await screen.findByTestId("delete-batch-error")).textContent ?? "";
    // Prose, never the raw code — `refusalProse` owns the vocabulary, product-wide.
    expect(said).toContain("completed batches are kept");
    expect(said).not.toContain("BATCH_IMMUTABLE");
    expect(gone).not.toHaveBeenCalled();
    expect(screen.getByTestId("delete-batch-dialog")).toBeTruthy();
  });

  it("closes with no write when Cancel is pressed", async () => {
    renderWithData(<DeleteBatchButton batch={batch("draft")} projectId={PROJECT} />);

    const button = await openMenu();
    await userEvent.click(screen.getByText("Cancel"));

    await waitFor(() => expect(screen.queryByTestId("delete-batch-dialog")).toBeNull());
    expect(sent.filter((one) => one.method !== "GET")).toEqual([]);
    // No `DialogTrigger` to return to, so the dialog has to say where focus goes back.
    await waitFor(() => expect(document.activeElement).toBe(button));
  });
});

describe("the one component, wherever a host mounts it", () => {
  it("renders the same testids, button and dialog with and without a host callback", async () => {
    // The mount points differ only in their `onDeleted`; a fork that let one of
    // them diverge — a different gate, a different sentence, a different apply —
    // turns this and the cases above red at the anchor that drifted.
    counted({ going: 48, kept: 0, labels: 0 });
    for (const onDeleted of [undefined, vi.fn()]) {
      const { unmount } = renderWithData(
        <DeleteBatchButton batch={batch("approved")} projectId={PROJECT} {...(onDeleted === undefined ? {} : { onDeleted })} />,
      );

      await openMenu();

      await waitFor(() =>
        expect(screen.getByTestId("delete-batch-dialog").textContent).toContain("permanently deletes 48 images"),
      );
      unmount();
    }
  });
});

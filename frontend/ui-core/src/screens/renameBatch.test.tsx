import { screen, waitFor } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { RenameBatchButton } from "./RenameBatch";
import type { Batch } from "./queries";
import { harnessQueryClient, renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { batchActions } from "../testing/wire.fixtures.js";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const BATCH = "55555555-5555-4555-8555-555555555555";

function batch(state: Batch["state"], overrides: Partial<Batch> = {}): Batch {
  return {
    id: BATCH,
    project_id: PROJECT,
    name: "drive-01.mp4",
    state,
    schema_version: state === "draft" ? null : 1,
    asset_count: 48,
    allowed_actions: batchActions(state, { settled: false }),
    modalities: ["image"],
    promoted_asset_count: 0,
    parent_batch_id: null,
    pre_label_run: null,
    progress: { unannotated: 48, pre_labeled: 0, annotated: 0, skipped: 0, review_pending: 0, accepted: 0, total: 48 },
    ...overrides,
  };
}

let answer: () => Promise<Response>;
const sent: { readonly method: string; readonly path: string; readonly body: unknown }[] = [];

const json = (status: number, body: unknown): Response =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

beforeEach(() => {
  stubResizeObserver();
  sent.length = 0;
  answer = () => Promise.resolve(json(200, batch("draft", { name: "Night drive" })));
  vi.stubGlobal("fetch", async (input: RequestInfo | URL, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(String(input), init);
    sent.push({ method: request.method, path: new URL(request.url).pathname, body: await request.json() });
    return answer();
  });
});

afterEach(() => vi.unstubAllGlobals());

async function openDialog(): Promise<HTMLInputElement> {
  await userEvent.click(screen.getByTestId("rename-batch"));
  return (await screen.findByTestId("rename-batch-input")) as HTMLInputElement;
}

const submit = (): HTMLElement => screen.getByTestId("rename-batch-submit");

describe("renaming a batch", () => {
  it.each(["draft", "approved", "in_annotation", "completed"] as const)("is offered on a %s batch, because the wire declares it", (state) => {
    renderWithData(<RenameBatchButton batch={batch(state)} />);
    expect(screen.getByTestId("rename-batch").getAttribute("aria-label")).toBe("Rename batch");
  });

  it("is not drawn where the batch does not declare it", () => {
    renderWithData(<RenameBatchButton batch={batch("draft", { allowed_actions: ["approve", "delete"] })} />);
    expect(screen.queryByTestId("rename-batch")).toBeNull();
  });

  it("opens on the current name, selected, and Enter sends the new one trimmed", async () => {
    renderWithData(<RenameBatchButton batch={batch("draft")} />);

    const input = await openDialog();
    expect(input.value).toBe("drive-01.mp4");
    await waitFor(() => expect(document.activeElement).toBe(input));
    expect([input.selectionStart, input.selectionEnd]).toEqual([0, "drive-01.mp4".length]);

    await userEvent.keyboard("  Night drive {Enter}");
    await waitFor(() => expect(screen.queryByTestId("rename-batch-dialog")).toBeNull());
    expect(sent).toEqual([{ method: "PATCH", path: `/batches/${BATCH}`, body: { name: "Night drive" } }]);
  });

  it("sends nothing for an unchanged or a blank name", async () => {
    renderWithData(<RenameBatchButton batch={batch("draft")} />);

    const input = await openDialog();
    expect(submit()).toHaveProperty("disabled", true);
    await userEvent.type(input, "{Enter}");
    await userEvent.clear(input);
    expect(submit()).toHaveProperty("disabled", true);
    await userEvent.type(input, "   {Enter}");
    expect(sent).toEqual([]);
  });

  it("waits for the answer before it can be sent again", async () => {
    let settle: (response: Response) => void = () => undefined;
    answer = () => new Promise((resolve) => (settle = resolve));
    renderWithData(<RenameBatchButton batch={batch("draft")} />);

    await openDialog();
    await userEvent.keyboard("Night drive{Enter}");
    await waitFor(() => expect(submit()).toHaveProperty("disabled", true));
    await userEvent.keyboard("{Enter}");
    settle(json(200, batch("draft", { name: "Night drive" })));

    await waitFor(() => expect(screen.queryByTestId("rename-batch-dialog")).toBeNull());
    expect(sent).toHaveLength(1);
  });

  it("says a refusal as prose, keeps what was typed, and forgets it once closed", async () => {
    answer = () => Promise.resolve(json(422, { code: "INVALID_NAME", message: "a batch name must be at most 200 characters, not 300" }));
    renderWithData(<RenameBatchButton batch={batch("draft")} />);

    await openDialog();
    await userEvent.keyboard("Night drive{Enter}");
    const said = await screen.findByTestId("rename-batch-error");
    expect(said.textContent).toContain("at most 200 characters");
    expect(said.textContent).not.toContain("INVALID_NAME");
    expect(screen.getByTestId("rename-batch-input")).toHaveProperty("value", "Night drive");

    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByTestId("rename-batch-dialog")).toBeNull());
    await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId("rename-batch")));
    expect((await openDialog()).value).toBe("drive-01.mp4");
    expect(screen.queryByTestId("rename-batch-error")).toBeNull();
  });

  it("asks again for every read that carries the name, and leaves the batch's own frames and jobs alone", async () => {
    const client = harnessQueryClient();
    renderWithData(<RenameBatchButton batch={batch("draft")} />, { queryClient: client });
    const listing = ["projects", PROJECT, "batches"];
    const other = batch("draft", { id: "other", name: "Other" });
    client.setQueryData(listing, { items: [batch("draft"), other], total: 2 });
    const named = [["home"], ["ingest-jobs", "run"]];
    const unnamed = [["batches", BATCH, "assets"], ["batches", BATCH, "jobs"], ["projects", PROJECT, "stats"]];
    for (const key of [...named, ...unnamed]) client.setQueryData(key, {});

    await openDialog();
    await userEvent.keyboard("Night drive{Enter}");
    await waitFor(() => expect(screen.queryByTestId("rename-batch-dialog")).toBeNull());

    expect(client.getQueryData<{ items: Batch[] }>(listing)?.items.map((one) => one.name)).toEqual(["Night drive", "Other"]);
    for (const key of [listing, ["batches", BATCH], ...named]) expect(client.getQueryState(key)?.isInvalidated, key.join("/")).toBe(true);
    for (const key of unnamed) expect(client.getQueryState(key)?.isInvalidated, key.join("/")).toBe(false);
  });
});

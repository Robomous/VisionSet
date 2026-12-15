/**
 * The Models page in a real browser: a grid of connection cards narrowed by
 * dropdowns, and a weight download somebody watches on one of them.
 *
 * The cards and filters are asserted here as well as in `models.test.tsx` because
 * the two claims differ: jsdom proves the filtering is total over what the wire
 * can say, and this proves a real workspace opens on it — and that a run in
 * flight is still found, after a reload, on the card its connection is.
 *
 * ## Why this is not `models.test.tsx`
 *
 * The claim is **recovery**, and recovery is a claim about a page that did not
 * start the thing it is showing. jsdom can assert that a component renders a prop;
 * only a browser can throw the whole application away — the React tree, the query
 * cache, every closure that might have been holding a job id — and prove that what
 * comes back still knows a transfer is running. `page.reload()` is the assertion,
 * and there is no jsdom equivalent of it.
 *
 * It is also where the *poll* is real: the bar below moves because a timer fired
 * and an answer changed, with nothing clicked after the screen opened.
 *
 * What is **not** here is the counting half — *and it stops asking once nothing is
 * moving*. That is a claim that nothing happens over an interval, and the only way
 * to make it in a browser is to wait on a clock, which `tests/scripts/e2e_discipline`
 * forbids for the reason it gives. It is asserted in `models.test.tsx`, which
 * can count requests without a browser scheduler deciding the outcome.
 *
 * ## The wire is stubbed and the screen is not
 *
 * `page.route` answers `/api/inference/connections` from a mutable fixture, so the
 * bodies are what the server would send — `_wire.ts`'s rule, and the generated
 * runtime checks enforce it: a row missing a required field is rejected before the
 * screen renders, which is exactly what that gate is for.
 */

import { expect, test, type Page } from "@playwright/test";

import { offersFor, type Wire } from "./_wire";

const CONNECTION = "22222222-2222-4222-8222-222222222222";
const JOB = "44444444-4444-4444-8444-444444444444";
const CHECK_JOB = "55555555-5555-4555-8555-555555555555";

const GIGABYTE = 1_000_000_000;

/**
 * What `GET /inference/providers` answers once the two shipped drivers are
 * installed — the curated ladder each declares, mirrored field for field so a
 * missing one fails the generated shape check rather than the assertion below it.
 */
const PROVIDERS = {
  items: [
    {
      provider_id: "grounding-dino",
      families: { "grounding-dino": "text_detect", "mm-grounding-dino": "text_detect" },
      runtime: {},
      curated: [
        {
          provider_id: "grounding-dino",
          model_id: "IDEA-Research/grounding-dino-tiny",
          model_revision: "a2bb814dd30d776dcf7e30523b00659f4f141c71",
          family: "grounding-dino",
          capability: "text_detect",
          hint: "tiny — fastest, comfortable on a CPU",
          access_note: null,
          access_url: null,
          admission: { state: "admitted", reason: null },
          runtime: { supported: true, code: null, reason: null },
          weights_cache: null,
          bytes_needed: null,
        },
        {
          provider_id: "grounding-dino",
          model_id: "IDEA-Research/grounding-dino-base",
          model_revision: "12bdfa3120f3e7ec7b434d90674b3396eccf88eb",
          family: "grounding-dino",
          capability: "text_detect",
          hint: "base — more accurate, wants a GPU",
          access_note: null,
          access_url: null,
          admission: { state: "admitted", reason: null },
          runtime: { supported: true, code: null, reason: null },
          weights_cache: null,
          bytes_needed: null,
        },
      ],
    },
    {
      provider_id: "sam",
      families: {
        sam2: "point_suggest",
        sam2_video: "point_suggest",
        sam3_video: "point_suggest",
      },
      runtime: {},
      curated: [
        {
          provider_id: "sam",
          model_id: "facebook/sam2.1-hiera-tiny",
          model_revision: "de431c4043854a71d8101e17995dfe596bf101a5",
          family: "sam2_video",
          capability: "point_suggest",
          hint: "tiny — fastest, comfortable on a CPU",
          access_note: null,
          access_url: null,
          admission: { state: "admitted", reason: null },
          runtime: { supported: true, code: null, reason: null },
          weights_cache: null,
          bytes_needed: null,
        },
        {
          provider_id: "sam",
          model_id: "facebook/sam2.1-hiera-small",
          model_revision: "ee5bba1d82bb8749febdf90f45e84b687142ba03",
          family: "sam2_video",
          capability: "point_suggest",
          hint: "small — a little more accurate, still light",
          access_note: null,
          access_url: null,
          admission: { state: "admitted", reason: null },
          runtime: { supported: true, code: null, reason: null },
          weights_cache: null,
          bytes_needed: null,
        },
        {
          provider_id: "sam",
          model_id: "facebook/sam2.1-hiera-base-plus",
          model_revision: "b7320756a13354e7530a63935656d35b2f91a290",
          family: "sam2_video",
          capability: "point_suggest",
          hint: "base-plus — the balanced default",
          access_note: null,
          access_url: null,
          admission: { state: "admitted", reason: null },
          runtime: { supported: true, code: null, reason: null },
          weights_cache: null,
          bytes_needed: null,
        },
        {
          provider_id: "sam",
          model_id: "facebook/sam2.1-hiera-large",
          model_revision: "665f8e2ad61cf5f53d65644ff27c8ee525124610",
          family: "sam2_video",
          capability: "point_suggest",
          hint: "large — the most accurate, wants a GPU",
          access_note: null,
          access_url: null,
          admission: { state: "admitted", reason: null },
          runtime: { supported: true, code: null, reason: null },
          weights_cache: null,
          bytes_needed: null,
        },
        {
          provider_id: "sam",
          model_id: "facebook/sam3",
          model_revision: "3c879f39826c281e95690f02c7821c4de09afae7",
          family: "sam3_video",
          capability: "point_suggest",
          hint: "wants a GPU",
          access_note:
            "Meta publishes these weights under the SAM License and grants access by " +
            "request. Ask for it, then set HF_TOKEN before downloading.",
          access_url: "https://huggingface.co/facebook/sam3",
          admission: { state: "admitted", reason: null },
          runtime: { supported: true, code: null, reason: null },
          weights_cache: null,
          bytes_needed: null,
        },
      ],
    },
    {
      // The third installed driver — the no-op stand-in `cycle.spec.ts` uses
      // against a real server. It curates nothing by name, but it is still a
      // row the real route reports, and a fixture that drops it is answering
      // a question the server was never asked.
      provider_id: "stub",
      families: { visionset_stub: "point_suggest" },
      runtime: {},
      curated: [],
    },
  ],
  runtime: { tier: "modern", platform: "linux", architecture: "x86_64", platform_label: "Linux (x86_64)", python: "3.12.4", implementation: "cpython", versions: {}, devices: ["cpu"], device_probe: { status: "not_probed", cuda_visible_devices: null, devices: [] }, reasons: [] },
  total: 3,
} satisfies Wire["ProviderPage"];

// Derived from the generated run shapes rather than transcribed, because a
// transcription is the defect this file is being typed against, one level down:
// the pair below spelt `state` as `string` and would have gone on accepting a
// job state the server can never send. `job_id` and `error` are supplied by
// `connection` for every caller, so a scenario names neither.
type Download = Omit<Wire["WeightDownloadOut"], "job_id" | "error" | "error_code"> & {
  readonly error?: string | null;
  readonly error_code?: string | null;
};

type Check = Omit<Wire["IntegrityCheckOut"], "job_id" | "error" | "error_code"> & {
  readonly error?: string | null;
  readonly error_code?: string | null;
};

/**
 * What the server answers for one local connection, in the state a test wants.
 *
 * `capabilities` defaults the way the server derives it: nothing until the
 * weights are here, because the ability is read out of the model's own config.
 * That is also why a download in flight is watched on a card with no ability
 * label — the connection cannot say what it answers until the transfer lands.
 */
function connection(
  setup: "not_set_up" | "ready",
  download: Download | null,
  check: Check | null = null,
  capabilities: Wire["ConnectionOut"]["capabilities"] = setup === "ready" ? ["point_suggest"] : [],
  cache: Wire["ConnectionOut"]["weights_cache"] = null,
): Wire["ConnectionOut"] {
  return {
    id: CONNECTION,
    name: "sam2-local",
    connection_type: "local",
    model_id: "facebook/sam2.1-hiera-base-plus",
    model_revision: "b73207",
    device: "cuda",
    precision: "fp16",
    endpoint_url: null,
    provider_id: "sam",
    credential_env: null,
    origin: "huggingface",
    setup_state: setup,
    // A waiting row may still change its model; a set-up one may not.
    allowed_actions:
      setup === "ready"
        ? ["download_weights", "update", "delete"]
        : ["download_weights", "update", "update_model", "delete"],
    capabilities,
    produces: capabilities.length === 0 ? [] : ["bbox", "polygon"],
    offers: setup === "ready" ? offersFor(capabilities, capabilities.length === 0 ? [] : ["bbox", "polygon"]) : [],
    download:
      download === null ? null : { job_id: JOB, error: null, error_code: null, ...download },
    integrity_check:
      check === null ? null : { job_id: CHECK_JOB, error: null, error_code: null, ...check },
    weights_cache: cache,
    created_at: "2026-08-08T00:00:00Z",
    updated_at: "2026-08-08T00:00:00Z",
  };
}

/**
 * A workspace whose one connection is whatever `next` last returned.
 *
 * Mutable rather than frozen, and derived rather than replayed, for the reason
 * the rule about doubles: a stub that answers from a script
 * makes a test assert against its own fixture, and a stub whose answer depends on
 * registration order makes it assert against the order too. `next` is asked on
 * every request, so what a test changes is the *workspace*, and the screen reads
 * it the way it reads a server.
 */
async function serveApi(page: Page, next: () => Wire["ConnectionOut"]): Promise<void> {
  // These scenarios reach Models by signing in at `/`, which is a real page
  // now rather than a redirect to the project list — so it makes this request on
  // the way past. Empty totals: nothing here is about the dashboard, and an
  // unrouted request would leave the page waiting on a network that is not there.
  await page.route("**/api/home", (route) =>
    route.fulfill({
      status: 200,
      json: {
        totals: { projects: 0, assets: 0, annotations: 0, releases: 0 },
        resume: null,
        attention: [],
        projects: [],
        activity: [],
      } satisfies Wire["HomeOut"],
    }),
  );
  await page.route("**/api/session", (route) => route.fulfill({ json: { issued: false } }));
  await page.route("**/api/inference/connections*", (route) =>
    route.fulfill({ status: 200, json: { items: [next()], total: 1 } satisfies Wire["ConnectionPage"] }),
  );
  // The create form's own read. It has to hold the whole offered set, because
  // one scenario below asserts the list is taller than the window.
  await page.route("**/api/inference/providers*", (route) =>
    route.fulfill({ status: 200, json: PROVIDERS }),
  );
  // What a card below Ready asks on its own, and the form asks before a confirm.
  // Answered here so no scenario's request escapes to whatever answers on the
  // proxy's port — a real server there replies 401 to this suite's token, and
  // the app signs out on any 401, which reads as the shell vanishing mid-test.
  await page.route("**/api/inference/download-size*", (route) =>
    route.fulfill({
      status: 200,
      json: {
        model_id: "facebook/sam2.1-hiera-base-plus",
        model_revision: "b73207",
        total_bytes: 1.6 * GIGABYTE,
        file_count: 3,
        cached_bytes: 0,
        needed_bytes: 1.6 * GIGABYTE,
      } satisfies Wire["DownloadSizeOut"],
    }),
  );
  await page.route("**/api/projects**", (route) =>
    route.fulfill({ status: 200, json: { items: [], total: 0 } satisfies Wire["ProjectPage"] }),
  );
}

async function openModels(page: Page): Promise<void> {
  await page.goto("/");
  await page.getByTestId("token-input").fill("a-token");
  await page.getByTestId("token-submit").click();
  await page.getByTestId("rail-models").click();
  await expect(page.getByTestId("models-screen")).toBeVisible();
}

test("the page is a grid of cards, and a dropdown narrows it to the ability a card declares", async ({
  page,
}) => {
  await serveApi(page, () => connection("ready", null));
  // A second card, so there is a choice to make: one ability per connection
  // would leave the page with nothing to offer and no dropdown at all.
  const detector: Wire["ConnectionOut"] = {
    ...connection("ready", null, null, ["text_detect"]),
    id: "detector-1",
    name: "grounding-dino",
    model_id: "IDEA-Research/grounding-dino-tiny",
    produces: ["bbox"],
  };
  await page.route("**/api/inference/connections*", (route) =>
    route.fulfill({
      status: 200,
      json: { items: [connection("ready", null), detector], total: 2 } satisfies Wire["ConnectionPage"],
    }),
  );
  await openModels(page);

  // One row per connection in a full-width table, saying where its weights come
  // from, what it is *for*, what it writes, and where it runs.
  const grid = page.getByTestId("models-grid");
  await expect(grid.getByTestId("connection-sam2-local")).toHaveCount(1);
  const card = grid.getByTestId("connection-sam2-local");
  // Where the weights come from is the origin's logo in front of the weights
  // id, named by the origin's plain word.
  await expect(card.getByTestId("connection-origin")).toHaveAttribute("aria-label", "Hugging Face");
  await expect(card.getByTestId("ability-label")).toHaveText([
    "Detect from a click",
    "Segment from a click",
  ]);
  await expect(card.getByTestId("connection-source")).toHaveText("Local · cuda · fp16");
  // A drawn mark, not an empty box.
  await expect(card.getByTestId("connection-origin").locator("svg").first()).toBeVisible();
  // What the list adds up to is said in the workbench's status bar, not on the
  // page; which models are on screen is the footer's, under the grid.
  await expect(page.getByTestId("status-bar").getByTestId("models-ready")).toHaveText("2 ready");
  await expect(page.getByTestId("models-screen").getByTestId("models-ready")).toHaveCount(0);
  await expect(page.getByTestId("models-screen").getByTestId("table-pager-range")).toHaveText("1–2 of 2 models");

  // Two tasks and two prompts on the page, so Task and Prompt are offered — and
  // nothing else is, because the two rows agree on origin, kind and state.
  await expect(page.getByTestId("model-filter-menu")).toBeVisible();
  await page.getByTestId("model-filter-menu").click();
  await expect(page.getByTestId("filter-task")).toBeVisible();
  await expect(page.getByTestId("filter-origin")).toHaveCount(0);
  await page.getByTestId("filter-capability").click();
  await page.getByRole("option", { name: "Text prompts" }).click();
  await expect(grid.getByTestId("connection-grounding-dino")).toBeVisible();
  await expect(grid.getByTestId("connection-sam2-local")).toHaveCount(0);
  await expect(page.getByTestId("table-pager-range")).toHaveText("1 model · filtered from 2");
  // One filter applies, said on the tool; its menu's Clear puts the list back.
  await expect(page.getByTestId("model-filter-menu")).toHaveAccessibleName("Filter, 1 applied");
  // With several properties the menu stays open on the one just chosen.
  if (!(await page.getByTestId("model-filter-menu-clear").isVisible())) {
    await page.getByTestId("model-filter-menu").click();
  }
  await page.getByTestId("model-filter-menu-clear").click();
  await expect(grid.getByTestId("connection-sam2-local")).toBeVisible();
  await expect(page.getByTestId("table-pager-range")).toHaveText("1–2 of 2 models");
});

test("a tablet held upright keeps what a model does and its state in view, without scrolling sideways", async ({ page }) => {
  await page.setViewportSize({ width: 820, height: 1180 });
  await serveApi(page, () => connection("ready", null));
  await openModels(page);
  const grid = page.getByTestId("models-grid");
  await expect(grid.getByRole("columnheader", { name: "Weights" })).toBeHidden();
  await expect(grid.getByRole("columnheader", { name: "Runs on" })).toBeHidden();
  for (const name of ["What it does", "State"]) {
    const box = (await grid.getByRole("columnheader", { name }).boundingBox())!;
    expect(box.x + box.width, name).toBeLessThanOrEqual(820);
  }
  const state = (await page.getByTestId("connection-status").boundingBox())!;
  expect(state.x + state.width).toBeLessThanOrEqual(820);
  const frame = await grid.evaluate((table) => {
    const scroller = table.closest(".overflow-x-auto")!;
    return { scroll: scroller.scrollWidth, client: scroller.clientWidth };
  });
  expect(frame.scroll).toBeLessThanOrEqual(frame.client);
});

test("a workspace with no connection invites the first one", async ({ page }) => {
  await serveApi(page, () => connection("ready", null));
  // Registered after `serveApi`, because the newest matching route answers first.
  await page.route("**/api/inference/connections*", (route) =>
    route.fulfill({ status: 200, json: { items: [], total: 0 } satisfies Wire["ConnectionPage"] }),
  );
  await openModels(page);
  await expect(page.getByText("Connect a model to enable auto-labeling")).toBeVisible();
  await expect(page.getByText(/already in the shared Hugging Face cache are listed here once connected/)).toBeVisible();
  await expect(page.getByTestId("models-grid")).toHaveCount(0);
  await expect(page.getByTestId("model-filters")).toHaveCount(0);
});

test("a transfer left running is where it got to when you come back", async ({ page }) => {
  // Navigating away is the ordinary way somebody loses sight of a download, and
  // the poll that was watching it goes with the screen. What comes back is read
  // from the wire, so it shows the *current* number rather than the last one this
  // browser happened to see.
  let done = 0.4 * GIGABYTE;
  await serveApi(page, () =>
    connection("not_set_up", { state: "running", bytes_done: done, bytes_total: 1.6 * GIGABYTE }),
  );
  await openModels(page);
  await expect(page.getByTestId("download-progress-prose")).toContainText("25%");

  // On Models the row is where the run is read, so the status bar does not repeat it.
  await expect(page.getByTestId("status-download-sam2-local")).toHaveCount(0);

  await page.getByTestId("rail-projects").click();
  await expect(page.getByTestId("models-screen")).toHaveCount(0);
  // Anywhere else the bar carries it, with its progress, so it is not lost from sight.
  await expect(page.getByTestId("status-download-sam2-local")).toContainText("25%");
  // The worker keeps going, because nothing about it was ever this browser's.
  done = 1.2 * GIGABYTE;

  await page.getByTestId("rail-models").click();
  await expect(page.getByTestId("download-progress-prose")).toHaveText("1.2 GB of 1.6 GB · 75%");
  await expect(page.getByTestId("status-download-sam2-local")).toHaveCount(0);
});

test("the bar moves on the poll alone, and stops being a bar when it lands", async ({ page }) => {
  // Nothing is clicked after the screen opens. Every number below arrives because
  // a timer fired, a request went out, and the answer changed — which is the one
  // part of this feature that only a browser can be asked about.
  let done = 0.8 * GIGABYTE;
  let settled = false;
  await serveApi(page, () =>
    settled
      ? connection("ready", {
          state: "succeeded",
          bytes_done: 1.6 * GIGABYTE,
          bytes_total: 1.6 * GIGABYTE,
        })
      : connection("not_set_up", {
          state: "running",
          bytes_done: done,
          bytes_total: 1.6 * GIGABYTE,
        }),
  );
  await openModels(page);
  await expect(page.getByTestId("download-progress-prose")).toContainText("50%");

  done = 1.4 * GIGABYTE;
  await expect(page.getByTestId("download-progress-prose")).toContainText("88%");

  settled = true;
  await expect(page.getByTestId("connection-status")).toContainText("Ready");
  // The success treatment is the row's own status; the bar goes with the transfer.
  await expect(page.getByTestId("download-progress")).toHaveCount(0);
});

test("a check nobody on this page started survives a reload", async ({ page }) => {
  // The download's proof, one action over. The check kept its job id in a
  // component until now, so only the mount that pressed the menu item could see a
  // run reading gigabytes — and a check somebody started from a terminal was
  // invisible to every browser.
  await serveApi(page, () =>
    connection("ready", null, { state: "running", files_read: 4, files_total: 9 }),
  );
  await openModels(page);

  await expect(page.getByTestId("integrity-progress-prose")).toHaveText("4 of 9 files · 44%");
  await expect(page.getByTestId("integrity-progress-bar")).toHaveAttribute("aria-valuenow", "44");

  // Throw the application away. Nothing survives this that a client is holding.
  await page.reload();
  await expect(page.getByTestId("models-screen")).toBeVisible();

  await expect(page.getByTestId("integrity-progress-prose")).toHaveText("4 of 9 files · 44%");
  await expect(page.getByTestId("integrity-progress-bar")).toHaveAttribute("aria-valuenow", "44");
  // A check in flight is not a setup state: the connection is still ready. The
  // row shows the run in the state's place, so the word is read off the sheet.
  await page.getByTestId("open-sam2-local").click();
  await expect(page.getByTestId("model-detail").getByTestId("connection-status")).toContainText("Ready");
});

test("a transfer and a re-read are two records on one row", async ({ page }) => {
  await serveApi(page, () =>
    connection(
      "ready",
      { state: "succeeded", bytes_done: 1.6 * GIGABYTE, bytes_total: 1.6 * GIGABYTE },
      { state: "running", files_read: 3, files_total: 9 },
    ),
  );
  await openModels(page);

  // Files here, and no byte count borrowed from the settled transfer beside it.
  await expect(page.getByTestId("integrity-progress-prose")).toHaveText("3 of 9 files · 33%");
  await expect(page.getByTestId("download-progress")).toHaveCount(0);
});

test("an http connection is asked what it answers, and moves under it", async ({ page }) => {
  let hosted: Wire["ConnectionOut"] = {
    ...connection("ready", null, null, []),
    id: "hosted-1",
    name: "remote-seg",
    connection_type: "http",
    device: null,
    precision: null,
    endpoint_url: "https://models.example/predict",
    provider_id: null,
    credential_env: null,
    origin: "custom",
    allowed_actions: ["test_endpoint", "update", "delete"],
  };
  await serveApi(page, () => hosted);
  await page.route("**/api/inference/connections/hosted-1/test-endpoint", (route) => {
    hosted = {
      ...hosted,
      capabilities: ["point_suggest"],
      produces: ["bbox", "polygon"],
      offers: offersFor(["point_suggest"], ["bbox", "polygon"]),
      provider_id: "http",
    };
    return route.fulfill({ status: 200, json: hosted });
  });
  await openModels(page);
  const card = page.getByTestId("connection-remote-seg");
  await expect(card).toBeVisible();
  await expect(card.getByTestId("connection-source")).toHaveText("HTTP · models.example");
  await expect(card.getByTestId("connection-origin")).toHaveAttribute("aria-label", "Customized");
  await expect(card.getByTestId("ability-label")).toHaveCount(0);
  // The test is the model sheet's: a row is read, and pressing it opens the
  // sheet where the connection is managed.
  await page.getByTestId("open-remote-seg").click();
  await expect(page.getByTestId("model-sheet")).toBeVisible();
  await page.getByTestId("action-test-endpoint").click();
  await expect(page.getByTestId("test-endpoint-ok")).toHaveText("The endpoint answered.");
  await expect(card.getByTestId("ability-label")).toHaveText([
    "Detect from a click",
    "Segment from a click",
  ]);
});

test("a model list taller than the window scrolls instead of running off it", async ({ page }) => {
  // Layout under a real viewport, so it cannot live in `models.test.tsx`:
  // jsdom reports every height as zero. The catalog is a list inside the dialog
  // that scrolls in its own frame, and the dialog itself never runs past the
  // window — the last row, the one a clipped list loses, stays reachable with a
  // pointer, and so does the footer.
  await serveApi(page, () => connection("ready", null));
  await page.route("**/api/inference/download-size*", (route) =>
    route.fulfill({
      status: 200,
      json: {
        model_id: "m",
        model_revision: "r",
        total_bytes: 1_200_000_000,
        file_count: 3,
        cached_bytes: 0,
        needed_bytes: 1_200_000_000,
      } satisfies Wire["DownloadSizeOut"],
    }),
  );
  // Short enough that the curated list cannot be shown whole whatever the
  // catalog holds — the condition being tested, rather than a window size that
  // happens to provoke it today.
  await page.setViewportSize({ width: 1280, height: 600 });
  await openModels(page);
  await page.getByTestId("new-connection").click();
  // The list only exists once the catalog request has answered — wait for it
  // rather than racing the click against the still-open request.
  const list = page.getByTestId("connection-model");
  await expect(list).toBeVisible();

  const box = (await list.boundingBox())!;
  expect(box.y + box.height).toBeLessThanOrEqual(600 + 1);
  // It scrolls rather than growing: there is more behind its bottom edge.
  expect(await list.evaluate((node) => node.scrollHeight > node.clientHeight)).toBe(true);

  const last = page.getByTestId("model-option-custom");
  await last.scrollIntoViewIfNeeded();
  await expect(last).toBeVisible();
  await last.click();
  await expect(last).toHaveAttribute("aria-checked", "true");
  await expect(page.getByTestId("connection-custom-model")).toBeVisible();
  await page.getByTestId("connection-submit").scrollIntoViewIfNeeded();
  await expect(page.getByTestId("connection-submit")).toBeInViewport();
});

test("a model the installation offers is chosen and becomes a connection", async ({ page }) => {
  // The whole slice in one journey, and it cannot live in `models.test.tsx`:
  // the claim is that the pair sent to the server is the pair the server itself
  // served. `IDEA-Research/grounding-dino-tiny` and its revision are also what
  // the deleted frontend constant used to hold, so asserting those wouldn't tell
  // a copy from a read — a build that still carried the old copy would pass
  // identically. This catalog's id and revision exist nowhere in this build:
  // `acme/vision-widget` is offered by nothing shipped, so the only way the form
  // can send it back is by having read it off the wire just now.
  await serveApi(page, () => connection("not_set_up", null));
  const ACME_REVISION = "beefbeefbeefbeefbeefbeefbeefbeefbeefbeef";
  await page.route("**/api/inference/providers*", (route) =>
    route.fulfill({
      status: 200,
      json: {
        items: [
          {
            provider_id: "acme",
            families: { acme_widget: "point_suggest" },
            runtime: {},
            curated: [
              {
                provider_id: "acme",
                model_id: "acme/vision-widget",
                model_revision: ACME_REVISION,
                family: "acme_widget",
                capability: "point_suggest",
                hint: "a model no shipped driver curates",
                access_note: null,
                access_url: null,
                admission: { state: "admitted", reason: null },
                runtime: { supported: true, code: null, reason: null },
                weights_cache: null,
                bytes_needed: null,
              },
            ],
          },
        ],
        runtime: { tier: "modern", platform: "linux", architecture: "x86_64", platform_label: "Linux (x86_64)", python: "3.12.4", implementation: "cpython", versions: {}, devices: ["cpu"], device_probe: { status: "not_probed", cuda_visible_devices: null, devices: [] }, reasons: [] },
        total: 1,
      } satisfies Wire["ProviderPage"],
    }),
  );
  const created: unknown[] = [];
  await page.route("**/api/inference/connections", async (route, request) => {
    if (request.method() !== "POST") return route.fallback();
    created.push(JSON.parse(request.postData() ?? "{}"));
    return route.fulfill({ status: 201, json: connection("not_set_up", null) });
  });
  await page.route("**/api/inference/download-size*", (route) =>
    route.fulfill({
      status: 200,
      json: {
        model_id: "m",
        model_revision: "r",
        total_bytes: 1_200_000_000,
        file_count: 3,
        cached_bytes: 0,
        needed_bytes: 1_200_000_000,
      } satisfies Wire["DownloadSizeOut"],
    }),
  );
  await openModels(page);

  await page.getByTestId("new-connection").click();
  await expect(page.getByTestId("connection-model")).toBeVisible();
  await page.getByTestId("model-option-acme/vision-widget").click();
  // The name followed the model; this one is somebody's own.
  await expect(page.getByTestId("connection-name")).toHaveValue("vision-widget");
  await page.getByTestId("connection-name").fill("widget");
  await page.getByTestId("connection-submit").click();

  await expect.poll(() => created.length).toBe(1);
  expect(created[0]).toMatchObject({
    model_id: "acme/vision-widget",
    model_revision: ACME_REVISION,
    // The third value read off the wire, and the one nothing in this build could
    // have supplied: `acme` is offered by no shipped driver, so the form can only
    // be sending it back because the catalog said so a moment ago.
    provider_id: "acme",
  });
});

/** What the shared cache holds of the connection's snapshot, in the state a scenario wants. */
function cacheOf(
  status: NonNullable<Wire["ConnectionOut"]["weights_cache"]>["status"],
  overrides: Partial<NonNullable<Wire["ConnectionOut"]["weights_cache"]>> = {},
): NonNullable<Wire["ConnectionOut"]["weights_cache"]> {
  return {
    status,
    files_expected: 3,
    files_missing: 0,
    files_damaged: 0,
    bytes_cached: 1.6 * GIGABYTE,
    bytes_total: 1.6 * GIGABYTE,
    ...overrides,
  };
}

const QUEUED_DOWNLOAD = {
  id: JOB,
  type: "inference.download_weights",
  state: "queued",
  attempt: 0,
  cancel_requested: false,
  created_at: "2026-08-08T00:00:00Z",
  started_at: null,
  finished_at: null,
  error: null,
  error_code: null,
  failures: [],
  processed: 0,
  total: null,
  result: {},
} satisfies Wire["BackgroundJobOut"];

test("a ready model whose weights left the shared cache is set up again, and a cache hit transfers nothing", async ({
  page,
}) => {
  // Set up once, then evicted from the user's Hugging Face cache by something
  // outside this workspace. The stored state still says ready; the cache does not.
  let current = connection("ready", null, null, ["point_suggest"], cacheOf("missing", { files_missing: 3, bytes_cached: 0 }));
  await serveApi(page, () => current);
  const posted: string[] = [];
  await page.route(`**/api/inference/connections/${CONNECTION}/download*`, (route) => {
    posted.push(route.request().url());
    // The files are back by the time the run starts, so it transfers nothing.
    current = connection(
      "ready",
      { state: "running", bytes_done: 0, bytes_total: 0 },
      null,
      ["point_suggest"],
      cacheOf("available"),
    );
    return route.fulfill({ status: 202, json: QUEUED_DOWNLOAD });
  });
  await openModels(page);

  const row = page.getByTestId("connection-sam2-local");
  await expect(row.getByTestId("connection-status")).toHaveText("Needs setup");
  await expect(row.getByTestId("connection-failed-note")).toHaveText("Not in the shared cache");

  await page.getByTestId("open-sam2-local").click();
  const sheet = page.getByTestId("model-detail");
  await expect(sheet.getByTestId("cache-stale")).toContainText("same model and revision");
  await expect(sheet.getByTestId("download-weights")).toHaveAttribute("aria-label", "Set up again");
  await sheet.getByTestId("download-weights").click();

  await expect(page.getByTestId("download-progress-prose").first()).toHaveText(
    "Already in the shared cache · nothing to transfer",
  );
  await expect(page.getByTestId("download-progress-bar")).toHaveCount(0);
  expect(posted).toHaveLength(1);
  expect(new URL(posted[0]).searchParams.has("repair")).toBe(false);
});

test("damage in the shared cache is repaired by an explicit repair, never a plain download", async ({ page }) => {
  await serveApi(page, () =>
    connection("not_set_up", null, null, [], cacheOf("damaged", { files_damaged: 1 })),
  );
  const posted: string[] = [];
  await page.route(`**/api/inference/connections/${CONNECTION}/download*`, (route) => {
    posted.push(route.request().url());
    return route.fulfill({ status: 202, json: QUEUED_DOWNLOAD });
  });
  await openModels(page);

  await expect(page.getByTestId("connection-sam2-local").getByTestId("connection-failed-note")).toHaveText("Needs repair");
  await page.getByTestId("open-sam2-local").click();
  const sheet = page.getByTestId("model-detail");
  await expect(sheet.getByTestId("connection-cache")).toHaveAttribute("data-cache", "damaged");
  await expect(sheet.getByTestId("download-weights")).toHaveCount(0);
  await sheet.getByTestId("action-repair-weights").click();
  await expect.poll(() => posted.length).toBe(1);
  expect(new URL(posted[0]).searchParams.get("repair")).toBe("true");
});

/** The installation's catalog as a machine whose shared cache holds some of it would serve it. */
function seededCatalog(
  readings: Readonly<Record<string, readonly [NonNullable<Wire["ConnectionOut"]["weights_cache"]>, number | null]>>,
): unknown {
  return {
    ...PROVIDERS,
    items: PROVIDERS.items.map((item) => ({
      ...item,
      curated: item.curated.map((entry) => {
        const reading = readings[entry.model_id];
        return reading === undefined ? entry : { ...entry, weights_cache: reading[0], bytes_needed: reading[1] };
      }),
    })),
  };
}

test("a seeded shared cache marks the cached models on the page and in the picker, and none reads as ready", async ({ page }) => {
  const BASE_PLUS_REVISION = "b7320756a13354e7530a63935656d35b2f91a290";
  await serveApi(page, () => ({
    ...connection("not_set_up", null, null, [], cacheOf("available")),
    model_revision: BASE_PLUS_REVISION,
  }));
  await page.route("**/api/inference/providers*", (route) =>
    route.fulfill({
      status: 200,
      json: seededCatalog({
        "facebook/sam2.1-hiera-base-plus": [cacheOf("available"), 0],
        "facebook/sam3": [cacheOf("incomplete", { files_missing: 1, bytes_cached: 0.4 * GIGABYTE }), 1.2 * GIGABYTE],
        "IDEA-Research/grounding-dino-tiny": [cacheOf("missing", { files_missing: 3, bytes_cached: 0 }), 0.7 * GIGABYTE],
      }),
    }),
  );
  await openModels(page);

  const row = page.getByTestId("connection-sam2-local");
  await expect(row.getByTestId("connection-status")).toHaveText("Not set up");
  await expect(row.getByTestId("connection-cache-standing")).toHaveText("In the shared cache · 0 B to download");
  await expect(row.getByTestId("connection-cache-standing")).toHaveAttribute("data-cache", "available");

  await page.getByTestId("new-connection").click();
  const list = page.getByTestId("connection-model");
  const cached = list.getByTestId("model-option-facebook/sam2.1-hiera-base-plus").getByTestId("model-cache");
  await expect(cached).toHaveText("In the shared cache · 0 B to download");
  await expect(cached).toHaveAttribute("data-cache", "available");
  await expect(list.getByTestId("model-option-facebook/sam3").getByTestId("model-cache")).toHaveText(
    "Partly in the shared cache · 1.2 GB to download",
  );
  await expect(list.getByTestId("model-option-IDEA-Research/grounding-dino-tiny").getByTestId("model-cache")).toHaveText(
    "Not in the shared cache · 700.0 MB to download",
  );
  await expect(list.getByTestId("model-option-facebook/sam2.1-hiera-tiny").getByTestId("model-cache")).toHaveCount(0);
  await expect(list.getByText(/ready/i)).toHaveCount(0);
});

test("a long model list is searched and narrowed to a task, and the model picked there is created", async ({ page }) => {
  // The shipped ladder with the offers each family declares: seven models, two tasks, and SAM 3
  // serving both — so a search and a Task dropdown are offered, and Detect shows SAM 3 once.
  const segment: Wire["OfferOut"] = { task: "segment", prompt: "point_suggest", produces: ["polygon"], modality: "image" };
  const detect: Wire["OfferOut"] = { task: "detect", prompt: "text_detect", produces: ["bbox"], modality: "image" };
  const offers: Record<string, Wire["OfferOut"][]> = {
    "grounding-dino": [detect],
    sam2_video: [segment],
    sam3_video: [segment, detect],
  };
  const catalog: Wire["ProviderPage"] = {
    ...PROVIDERS,
    items: PROVIDERS.items.map((item) => ({ ...item, families: Object.fromEntries(Object.entries(item.families)), offers })),
  };
  await serveApi(page, () => connection("not_set_up", null));
  await page.route("**/api/inference/providers*", (route) => route.fulfill({ status: 200, json: catalog }));
  const created: unknown[] = [];
  await page.route("**/api/inference/connections", async (route, request) => {
    if (request.method() !== "POST") return route.fallback();
    created.push(JSON.parse(request.postData() ?? "{}"));
    return route.fulfill({ status: 201, json: connection("not_set_up", null) });
  });
  await openModels(page);

  await page.getByTestId("new-connection").click();
  const list = page.getByTestId("connection-model");
  await expect(list).toBeVisible();
  await expect(list.getByRole("radio", { checked: true }).first()).toHaveAttribute(
    "data-testid",
    "model-option-facebook/sam2.1-hiera-base-plus",
  );

  await page.getByTestId("model-search").fill("sam3");
  await expect(page.getByTestId("model-count")).toHaveText("1 of 7 models");
  await expect(list.getByTestId("model-option-facebook/sam3")).toHaveCount(2);
  await expect(page.getByTestId("model-hidden")).toContainText("facebook/sam2.1-hiera-base-plus");

  await page.getByTestId("model-task").click();
  await page.getByRole("option", { name: "Detect" }).click();
  await expect(list.getByTestId("model-option-facebook/sam3")).toHaveCount(1);
  await expect(list.getByText("Detect — describe in text")).toBeVisible();
  await expect(list.getByText("Segment — click to mask")).toHaveCount(0);
  await expect(list.getByTestId("model-option-custom")).toBeVisible();

  await list.getByTestId("model-option-facebook/sam3").click();
  await expect(page.getByTestId("model-hidden")).toHaveCount(0);
  await expect(page.getByTestId("connection-name")).toHaveValue("sam3");

  await page.getByTestId("model-search").press("Escape");
  await expect(page.getByTestId("model-search")).toHaveValue("");
  await expect(page.getByTestId("connection-dialog")).toBeVisible();

  await page.getByTestId("connection-submit").click();
  await expect.poll(() => created.length).toBe(1);
  expect(created[0]).toMatchObject({
    model_id: "facebook/sam3",
    model_revision: "3c879f39826c281e95690f02c7821c4de09afae7",
    provider_id: "sam",
  });
});

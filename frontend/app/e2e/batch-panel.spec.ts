/**
 * A batch, in its panel on the Overview — the one place it is looked at and the
 * one place it moves.
 *
 * ## What this replaces
 *
 * A batch used to have a page of its own, a gallery at
 * `/projects/:id/batches/:batchId`, and every lifecycle action was made there.
 * The page is gone: a batch opens in the Overview's right-hand panel
 * (`<aside aria-label="Batch">`, `batch-sheet`), addressed by `?batch=`, and the
 * old URL redirects to it. What the gallery did that has no successor — the
 * frame grid, per-frame progress moves, draft membership editing, the density
 * slider, the job accordions — went with it, and so did the scenarios that
 * covered them. The lifecycle scenarios did not: *Approve*, *Start annotating*,
 * *Complete* (whose confirmation decides whether the images are added to the
 * dataset) and *Add to dataset*, with *Delete batch* and *Correct* at its start, are ghost buttons at the end of the
 * panel's top bar (`batch-sheet-actions`), icons named by their tooltips, after
 * *Auto-label*; *Annotate* and *Correct* say their names. One path through each write is asserted here, against
 * the same stubbed kernel gates the gallery's were.
 *
 * ## Why a browser
 *
 * Which controls a person can press, in what order the writes reach the server,
 * and what the address says after each are claims about a rendered page and a
 * router. The components' own claims — gating, wording, refusals — live in
 * `ui-core`'s vitest suites; the claim that lives here is that the Overview, the
 * URL and the panel agree with each other, and that every write is the one the
 * kernel would accept.
 *
 * Everything is routed under `/api/`, which is where the app sends requests in
 * development. Routing the bare paths would also intercept the *document*
 * navigation, and the failure reads as "the shell disappeared".
 */

import { expect, test, type Locator, type Page, type Request } from "@playwright/test";
import { expectSection } from "./_sections";
import { batchActions, jobActions, projectDigest, type Wire } from "./_wire";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const BATCH = "22222222-2222-4222-8222-222222222222";
const CORRECTION = "66666666-6666-4666-8666-666666666666";
const JOB = "33333333-3333-4333-8333-333333333333";
const DATASET = "44444444-4444-4444-8444-444444444444";
const NAME = "drive-01";

/** Mid-flight, and deliberately not what the batch's own total says about a page of it. */
const BATCH_COUNTS = {
  total: 48,
  unannotated: 30,
  pre_labeled: 0,
  annotated: 8,
  review_pending: 5,
  accepted: 1,
  skipped: 4,
} satisfies Wire["ProgressCounts"];

/**
 * Nothing outstanding, which is the whole precondition for finishing.
 *
 * The default fixture is mid-flight (30 of 48 unannotated), which is the wrong
 * shape for every claim about *finishing*: the batch does not declare `complete`
 * while work is outstanding, so a test written against the default would assert
 * against a control that is correctly withheld.
 */
const SETTLED_COUNTS = {
  total: 48,
  unannotated: 0,
  pre_labeled: 0,
  annotated: 3,
  review_pending: 0,
  accepted: 0,
  skipped: 45,
} satisfies Wire["ProgressCounts"];

/** A draft has no jobs, so its counts are documented zeros rather than data. */
const DRAFT_COUNTS = {
  total: 0,
  unannotated: 0,
  pre_labeled: 0,
  annotated: 0,
  review_pending: 0,
  accepted: 0,
  skipped: 0,
} satisfies Wire["ProgressCounts"];

const SCHEMA = {
  project_id: PROJECT,
  version: 3,
  classes: [{ name: "vehicle", geometries: ["bbox"], color: "#38bdf8", attributes: [] }],
} satisfies Wire["SchemaVersionOut"];

interface Options {
  /** `draft` is the state with the approve CTA, and the state with no jobs. */
  readonly state?: Wire["BatchState"];
  /** Every frame settled and nothing outstanding. */
  readonly settled?: boolean;
}

/**
 * The kernel, as far as one batch's lifecycle goes.
 *
 * It moves as the requests land, for the same reason the server's would: a static
 * stub lets an implementation that never sent the write — which is the entire
 * defect in most of these — pass. The gates the kernel keeps are kept here too,
 * so a control that skipped a link in the chain meets the real 409 rather than a
 * permissive fixture.
 */
async function serveApi(page: Page, sent: Request[], options: Options = {}): Promise<void> {
  let current = options.state ?? "in_annotation";
  let job: Wire["AnnotationJobState"] = "in_progress";
  // What a promotion moved into the trunk, read back by the batch the way the
  // server derives `promoted_asset_count` per read.
  let promoted = 0;
  let deleted = false;
  let name = NAME;
  let correction: Wire["BatchOut"] | null = null;

  const countsFor = (state: Wire["BatchState"]): Wire["ProgressCounts"] =>
    state === "draft" ? DRAFT_COUNTS : options.settled === true ? SETTLED_COUNTS : BATCH_COUNTS;

  const batchOut = (): Wire["BatchOut"] => {
    const counts = countsFor(current);
    return {
      id: BATCH,
      project_id: PROJECT,
      name,
      state: current,
      schema_version: current === "draft" ? null : 3,
      asset_count: 48,
      progress: counts,
      allowed_actions: batchActions(current, { settled: counts.unannotated + counts.pre_labeled + counts.review_pending === 0 }),
      modalities: ["image"],
      promoted_asset_count: promoted,
      parent_batch_id: null,
      pre_label_run: null,
    };
  };

  const jobOut = (id: string): Wire["JobOut"] => ({
    id,
    batch_id: BATCH,
    state: job,
    asset_count: 48,
    allowed_actions: jobActions(job),
    assignee: null,
    pre_label_run: null,
  });

  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const method = request.method();
    const path = new URL(request.url()).pathname.replace(/^\/api/, "");

    // Answered before anything is recorded: every page load asks whether this
    // server will sign the browser in by itself, and here it will not.
    if (path === "/session") return route.fulfill({ json: { issued: false } });
    sent.push(request);

    if (path === "/projects") {
      return route.fulfill({
        json: {
          items: [{ id: PROJECT, name: "road-signs", description: null, thumbnail_asset_id: null, thumbnail_hash: null, created_at: null, digest: projectDigest() }],
          total: 1,
        } satisfies Wire["ProjectPage"],
      });
    }
    if (path === `/projects/${PROJECT}`) {
      return route.fulfill({
        json: { id: PROJECT, name: "road-signs", description: null, thumbnail_asset_id: null, thumbnail_hash: null, created_at: null } satisfies Wire["ProjectOut"],
      });
    }
    if (path === `/projects/${PROJECT}/schema`) return route.fulfill({ json: SCHEMA });
    if (path === `/projects/${PROJECT}/schema/versions/3`) return route.fulfill({ json: SCHEMA });
    if (path === `/projects/${PROJECT}/dataset`) {
      return route.fulfill({
        json: { id: DATASET, project_id: PROJECT, name: "road-signs", description: null } satisfies Wire["DatasetOut"],
      });
    }
    if (path === `/datasets/${DATASET}/quality`) {
      return route.fulfill({
        json: {
          version: 1,
          scope: "draft",
          subject_id: DATASET,
          format: null,
          target: null,
          assets: 0,
          issues: [],
          counts: { blocking: 0, warning: 0, info: 0 },
          class_counts: [],
          truncated: false,
          limits: { evidence_per_issue: 20 },
        } satisfies Wire["QualityReportOut"],
      });
    }
    if (path === `/datasets/${DATASET}/stats`) {
      return route.fulfill({
        json: { dataset_id: DATASET, asset_count: 0, annotated_asset_count: 0, annotation_count: 0, sequenced_asset_count: 0, group_labelled_asset_count: 0, classes: [] } satisfies Wire["DatasetStatsOut"],
      });
    }
    if (path === `/projects/${PROJECT}/stats`) {
      return route.fulfill({
        json: {
          project_id: PROJECT,
          asset_count: 48,
          annotated_asset_count: 0,
          annotation_count: 0,
          class_count: 1,
          annotated_pct: 0,
          classes: [],
          last_ingest_at: null,
        } satisfies Wire["ProjectStatsOut"],
      });
    }
    if (path === `/projects/${PROJECT}/batches`) {
      const items = [...(deleted ? [] : [batchOut()]), ...(correction === null ? [] : [correction])];
      return route.fulfill({ json: { items, total: items.length } satisfies Wire["BatchPage"] });
    }

    // --- one batch's lifecycle ---------------------------------------------
    if (method === "POST" && path === `/batches/${BATCH}/approve`) {
      current = "approved";
      return route.fulfill({ json: batchOut() });
    }
    if (method === "POST" && path === `/batches/${BATCH}/start`) {
      current = "in_annotation";
      return route.fulfill({ json: batchOut() });
    }
    if (method === "POST" && path === `/batches/${BATCH}/finish`) {
      // The kernel's gate: only a batch that declares `complete` finishes, and
      // then its open jobs close with it in the same answer.
      if (!batchOut().allowed_actions.includes("complete")) {
        return route.fulfill({
          status: 409,
          json: { code: "BATCH_NOT_COMPLETE", message: `batch '${NAME}' has assets still unsettled` },
        });
      }
      const jobsCompleted = job === "completed" ? 0 : 1;
      job = "completed";
      current = "completed";
      return route.fulfill({ json: { batch: batchOut(), jobs_completed: jobsCompleted } satisfies Wire["BatchFinishedOut"] });
    }
    if (method === "POST" && path === `/batches/${BATCH}/promote`) {
      // Only finished work is promoted, and the kernel says so before this
      // fixture would — a control that promoted first would meet the real refusal.
      if (current !== "completed") {
        return route.fulfill({
          status: 409,
          json: { code: "BATCH_NOT_COMPLETE", message: `batch '${NAME}' is '${current}'` },
        });
      }
      promoted = SETTLED_COUNTS.annotated;
      return route.fulfill({
        json: {
          items: Array.from({ length: promoted }, (_, at) => ({
            id: `asset-${at}`,
            project_id: PROJECT,
            modality: "image",
            point_cloud: null,
            group_label: null,
            has_depth: false,
            content_hash: `${at}`.padStart(8, "0") + "deadbeef",
            width: 1280,
            height: 720,
            format: "jpeg",
            source_id: null,
            frame_index: at,
            frame_timestamp: null,
            thumbnail_hash: null,
            ingested_at: "2026-08-01T09:00:00Z",
          })),
          total: promoted,
        } satisfies Wire["AssetPage"],
      });
    }
    if (method === "POST" && path === `/batches/${BATCH}/corrections`) {
      // Only a completed batch is corrected, and the child starts as a draft over
      // the parent's frames — `parent_batch_id` is the lineage the panel follows.
      if (current !== "completed") {
        return route.fulfill({
          status: 409,
          json: { code: "BATCH_NOT_COMPLETE", message: `batch '${NAME}' is '${current}'` },
        });
      }
      const body = request.postDataJSON() as { name: string };
      correction = {
        id: CORRECTION,
        project_id: PROJECT,
        name: body.name,
        state: "draft",
        schema_version: null,
        asset_count: 48,
        progress: DRAFT_COUNTS,
        allowed_actions: batchActions("draft"),
        modalities: ["image"],
        promoted_asset_count: 0,
        parent_batch_id: BATCH,
        pre_label_run: null,
      };
      return route.fulfill({ json: correction });
    }
    if (method === "GET" && path === `/batches/${BATCH}/deletion`) {
      return route.fulfill({ json: { assets_deleted: 3, assets_kept: 1, annotations_deleted: 4 } });
    }
    if (method === "DELETE" && path === `/batches/${BATCH}`) {
      // `completed` is the one state with no delete, and the kernel says so
      // before the menu would have to.
      if (current === "completed") {
        return route.fulfill({
          status: 409,
          json: { code: "BATCH_NOT_DELETABLE", message: `batch '${NAME}' is completed` },
        });
      }
      deleted = true;
      return route.fulfill({ status: 204 });
    }
    if (method === "PATCH" && path === `/batches/${BATCH}`) {
      ({ name } = request.postDataJSON() as { name: string });
      return route.fulfill({ json: batchOut() });
    }
    if (method === "GET" && path === `/batches/${BATCH}`) return route.fulfill({ json: batchOut() });
    if (method === "GET" && path === `/batches/${CORRECTION}` && correction !== null) {
      return route.fulfill({ json: correction });
    }

    // --- its jobs -------------------------------------------------------------
    if (path === `/batches/${BATCH}/jobs`) {
      // A draft has no jobs at all.
      const ids = current === "draft" ? [] : [JOB];
      return route.fulfill({
        json: { items: ids.map(jobOut), total: ids.length } satisfies Wire["JobPage"],
      });
    }
    if (method === "GET" && /^\/jobs\/[^/]+\/progress$/.test(path)) {
      return route.fulfill({ json: countsFor(current) satisfies Wire["ProgressCounts"] });
    }
    if (method === "GET" && path === `/jobs/${JOB}`) return route.fulfill({ json: jobOut(JOB) });
    if (method === "POST" && path === `/jobs/${JOB}/complete`) {
      // A job may only be completed from `in_progress`, so a control that skipped
      // `start` gets the 409 a real server would send instead of a silent pass.
      if (job !== "in_progress") {
        return route.fulfill({
          status: 409,
          json: { code: "INVALID_TRANSITION", message: `job cannot become completed from ${job}` },
        });
      }
      // And only once every asset is settled, as `JobService.complete` requires.
      if (options.settled !== true) {
        return route.fulfill({
          status: 409,
          json: { code: "JOB_NOT_COMPLETE", message: `job ${JOB} has 35 of 48 assets still unsettled` },
        });
      }
      job = "completed";
      return route.fulfill({ json: jobOut(JOB) });
    }
    return route.fulfill({ json: { items: [], total: 0 } satisfies Wire["AssetPage"] });
  });
}

/** Sign in at `url`, which is where a pasted link lands. */
async function openAt(page: Page, sent: Request[], url: string, options: Options = {}): Promise<void> {
  await serveApi(page, sent, options);
  await page.goto(url);
  await page.getByTestId("token-input").fill("a-token");
  await page.getByTestId("token-submit").click();
}

/** The batch open in its panel, from the address a person would paste. */
async function openPanel(page: Page, sent: Request[], options: Options = {}): Promise<Locator> {
  await openAt(page, sent, `/projects/${PROJECT}/overview?batch=${BATCH}`, options);
  const panel = page.getByTestId("batch-sheet");
  await expect(panel).toBeVisible();
  await expect(panel.getByRole("heading", { level: 2, name: NAME })).toBeVisible();
  // The actions are the panel's second read: they are drawn from the batch's own
  // declarations, which arrive after the listing that opened it.
  await expect(panel.getByTestId("batch-sheet-actions")).toBeVisible();
  return panel;
}

/** Every write the page made, as `METHOD path`, in the order the server saw them. */
function writes(sent: Request[]): string[] {
  return sent
    .filter((one) => one.method() !== "GET")
    .map((one) => `${one.method()} ${new URL(one.url()).pathname.replace(/^\/api/, "")}`);
}

// --- the old address, and the new one ------------------------------------------
//
// That the old URL lands on the panel, naming its batch, is asserted with the other
// addresses a project answers, in `navigation.spec.ts`; what is here is the half
// only a history stack can show.

test("the redirect replaces the old address, so Back does not bounce into it", async ({ page }) => {
  const sent: Request[] = [];
  await serveApi(page, sent);
  // One page of history before the old address, which is what Back would land on.
  await page.goto(`/projects/${PROJECT}/images`);
  await page.getByTestId("token-input").fill("a-token");
  await page.getByTestId("token-submit").click();
  await expectSection(page, "images");

  await page.goto(`/projects/${PROJECT}/batches/${BATCH}`);
  await expect(page).toHaveURL(new RegExp(`/projects/${PROJECT}/overview\\?batch=${BATCH}$`));
  await expect(page.getByTestId("batch-sheet")).toBeVisible();

  // `replace`: were the old address left in history, Back would redirect straight
  // back to the panel and the person could never leave.
  await page.goBack();
  await expect(page).toHaveURL(new RegExp(`/projects/${PROJECT}/images$`));
});

test("opening a batch from its row writes it into the address, and closing takes it out", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openAt(page, sent, `/projects/${PROJECT}/overview`);

  await expect(page.getByTestId("overview-batches")).toBeVisible();
  await expect(page.getByTestId("batch-sheet")).toHaveCount(0);
  await page.locator(`[data-row-open="${BATCH}"]`).click();

  // The open batch is the URL's, so a reload or a pasted link opens the same panel.
  await expect(page).toHaveURL(new RegExp(`/projects/${PROJECT}/overview\\?batch=${BATCH}$`));
  await expect(page.getByTestId("batch-sheet").getByRole("heading", { level: 2, name: NAME })).toBeVisible();

  await page.getByTestId("batch-close").click();
  await expect(page).toHaveURL(new RegExp(`/projects/${PROJECT}/overview$`));
  await expect(page.getByTestId("batch-sheet")).toHaveCount(0);
});

test("a press outside the panel puts it away and takes it out of the address, and the next press goes where it points", async ({
  page,
}) => {
  const sent: Request[] = [];
  await openAt(page, sent, `/projects/${PROJECT}/overview?batch=${BATCH}`);
  await expect(page.getByTestId("batch-sheet").getByRole("heading", { level: 2, name: NAME })).toBeVisible();

  // The panel is modal, as a dialog is: the page under it is behind a scrim, so a press
  // on the rail lands on the scrim and only dismisses the panel.
  await page.locator('[data-slot="sheet-overlay"]').click({ position: { x: 8, y: 8 } });
  await expect(page.getByTestId("batch-sheet")).toHaveCount(0);
  await expect(page).toHaveURL(new RegExp(`/projects/${PROJECT}/overview$`));

  // And the dismissal does not land on top of the navigation the next press asks for.
  await page.getByTestId("rail-projects").click();
  await expect(page).toHaveURL(/\/projects$/);
  await expect(page.getByTestId("projects-screen")).toBeVisible();
});

// --- jobs ----------------------------------------------------------------------

test("a one-job batch lists its job, and Annotate and the job's Open both go into it", async ({
  page,
}) => {
  const sent: Request[] = [];
  const panel = await openPanel(page, sent);

  const jobs = panel.getByTestId("batch-sheet-jobs");
  await expect(jobs.getByTestId("batch-sheet-job-Job 1")).toContainText("Unassigned");
  await expect(jobs.getByTestId(/^batch-sheet-job-/)).toHaveCount(1);

  // Annotate is the panel's forward step while there is work left — the panel
  // opens on it — and with exactly one job it goes straight into the editor.
  const annotate = panel.getByTestId("sheet-annotate");
  await expect(annotate).toHaveText("Annotate");
  await expect(annotate).toHaveAttribute("data-autofocus", "");
  await annotate.click();
  await expect(page).toHaveURL(new RegExp(`/jobs/${JOB}$`));
});

// --- approval ------------------------------------------------------------------

test("approving starts the batch by default: approve, then start, and the panel reads Labeling", async ({ page }) => {
  const sent: Request[] = [];
  const panel = await openPanel(page, sent, { state: "draft" });

  await panel.getByTestId("approve-batch").click();
  await expect(page.getByTestId("partition-answer")).toHaveText("One job");
  await page.getByTestId("approve-submit").click();

  await expect(page.getByTestId("approve-dialog")).toHaveCount(0);
  await expect(panel.getByTestId("batch-phase")).toHaveText("Labeling");
  await expect(panel.getByTestId("start-batch")).toHaveCount(0);
  expect(writes(sent)).toEqual([`POST /batches/${BATCH}/approve`, `POST /batches/${BATCH}/start`]);
});

// --- starting ------------------------------------------------------------------

test("an approved batch is started from its panel", async ({ page }) => {
  const sent: Request[] = [];
  const panel = await openPanel(page, sent, { state: "approved" });

  await expect(panel.getByTestId("batch-phase")).toHaveText("Approved");
  await panel.getByTestId("start-batch").click();

  await expect(panel.getByTestId("batch-phase")).toHaveText("Labeling");
  await expect(panel.getByTestId("start-batch")).toHaveCount(0);
  expect(writes(sent)).toEqual([`POST /batches/${BATCH}/start`]);
  // It does not navigate: starting a batch is not going anywhere.
  await expect(page).toHaveURL(new RegExp(`/overview\\?batch=${BATCH}$`));
});

// --- finishing -----------------------------------------------------------------

test("Complete with the switch on finishes the job, closes the batch, adds it to the dataset, and says all three", async ({
  page,
}) => {
  const sent: Request[] = [];
  const panel = await openPanel(page, sent, { settled: true });

  // With nothing outstanding, Complete is the panel's forward step — the one it
  // opens on — and *Annotate* steps down beside it.
  const complete = panel.getByTestId(`complete-${NAME}`);
  await expect(complete).toHaveAttribute("data-autofocus", "");
  await expect(panel.getByTestId("sheet-annotate")).not.toHaveAttribute("data-autofocus", "");
  await complete.click();
  const confirm = page.getByTestId("complete-confirm");
  await expect(confirm.getByTestId("complete-add")).toBeChecked();
  await confirm.getByTestId("complete-submit").click();

  // One request finishes the job and the batch; the promotion follows it.
  await expect(page.getByTestId(`completed-${NAME}`)).toHaveText(
    "Completed, closing 1 open job. Added 3 images to the dataset. 45 skipped images stayed out.",
  );
  expect(writes(sent)).toEqual([`POST /batches/${BATCH}/finish`, `POST /batches/${BATCH}/promote`]);
  // The batch is `completed` now and declares no `complete`, so the button is gone —
  // the line that says what it did is not.
  await expect(complete).toHaveCount(0);
  // Every finished image was added; the skipped ones are not waited for.
  await expect(panel.getByTestId("batch-phase")).toHaveText("In dataset");
  await expect(page.getByTestId(`complete-promote-open-dataset-${NAME}`)).toBeVisible();
  // A link's words are selectable like the sentence they sit in (the package's Button is select-none).
  await expect(page.getByTestId(`complete-promote-open-dataset-${NAME}`)).toHaveCSS("user-select", "text");
  // The step it took is not offered again beside its report.
  await expect(panel.getByTestId(`promote-${NAME}`)).toHaveCount(0);
});

// --- correcting ----------------------------------------------------------------

test("a completed batch is corrected from its panel, and the panel moves to the correction", async ({
  page,
}) => {
  const sent: Request[] = [];
  const panel = await openPanel(page, sent, { state: "completed", settled: true });

  await expect(panel.getByTestId(`correct-${NAME}`)).toHaveAccessibleName("Correct");
  await panel.getByTestId(`correct-${NAME}`).click();
  const dialog = page.getByTestId("correction-dialog");
  await expect(dialog).toBeVisible();
  // The name is suggested, so the common case is a press rather than typing.
  await expect(dialog.getByTestId("correction-name")).not.toHaveValue("");
  const name = await dialog.getByTestId("correction-name").inputValue();
  expect(writes(sent)).toEqual([]);

  await dialog.getByTestId("correction-submit").click();

  expect(writes(sent)).toEqual([`POST /batches/${BATCH}/corrections`]);
  expect(sent.find((one) => one.method() === "POST")!.postDataJSON()).toEqual({ name });
  // The panel moves to the child — a draft, with its own address — and the parent is
  // untouched and still listed.
  await expect(page).toHaveURL(new RegExp(`/overview\\?batch=${CORRECTION}$`));
  // Named for what it is: the suggested name already says it is a correction, and the
  // panel does not say so twice.
  expect(name).toMatch(/— correction$/);
  await expect(panel.getByRole("heading", { level: 2, name })).toBeVisible();
  await expect(panel.getByTestId("batch-phase")).toHaveText("Draft");
  await expect(panel.getByTestId("approve-batch")).toBeVisible();
  await expect(page.getByTestId(`overview-batch-${NAME}`)).toBeVisible();
});

// --- renaming ------------------------------------------------------------------

test("a completed batch is renamed from its row's menu and from its panel, and each hands the focus back", async ({ page }) => {
  const sent: Request[] = [];
  await openAt(page, sent, `/projects/${PROJECT}/overview`, { state: "completed", settled: true });
  const dialog = page.getByTestId("rename-batch-dialog");

  await page.getByTestId(`batch-menu-${NAME}`).click();
  await page.getByTestId("menu-rename").click();
  // The old name arrives selected, so typing replaces it.
  await expect(dialog.getByTestId("rename-batch-input")).toBeFocused();
  await page.keyboard.type("dusk");
  await page.keyboard.press("Enter");
  await expect(dialog).toHaveCount(0);
  await expect(page.getByTestId("batch-menu-dusk")).toBeFocused();

  await page.locator(`[data-row-open="${BATCH}"]`).click();
  const panel = page.getByTestId("batch-sheet");
  const trigger = panel.getByTestId("rename-batch");
  await trigger.click();
  await page.keyboard.type("dark junk");
  await page.keyboard.press("Enter");
  await expect(panel.getByRole("heading", { level: 2, name: "dark junk" })).toBeVisible();
  await expect(trigger).toBeFocused();
  expect(writes(sent)).toEqual([`PATCH /batches/${BATCH}`, `PATCH /batches/${BATCH}`]);
});

// --- deleting ------------------------------------------------------------------

test("a batch is deleted from its panel's top bar, and the panel closes with it", async ({ page }) => {
  const sent: Request[] = [];
  const panel = await openPanel(page, sent, { state: "draft" });
  const trigger = panel.getByTestId(`delete-batch-${NAME}`);
  const dialog = page.getByTestId("delete-batch-dialog");

  // Dismissed either way, the dialog hands the keyboard back to the button that opened it.
  await trigger.click();
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(trigger).toBeFocused();
  await trigger.click();
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(trigger).toBeFocused();

  await trigger.click();

  // The gate is a gate: nothing is sent until the question is answered, and the
  // question states the consequence rather than asking for a nod.
  await expect(dialog).toContainText("permanently deletes 3 images and their 4 annotations");
  await expect(dialog).toContainText("1 image stays");
  expect(writes(sent)).toEqual([]);
  await dialog.getByTestId("delete-batch-submit").click();

  await expect.poll(() => writes(sent)).toEqual([`DELETE /batches/${BATCH}`]);
  // The batch is gone, so its panel is — and so is the `?batch=` that named it.
  await expect(page.getByTestId("batch-sheet")).toHaveCount(0);
  await expect(page).toHaveURL(new RegExp(`/projects/${PROJECT}/overview$`));
  await expect(page.getByTestId(`overview-batch-${NAME}`)).toHaveCount(0);
});

test("a batch is deleted from its row's menu, and dismissing hands the focus to the row's ⋯", async ({ page }) => {
  const sent: Request[] = [];
  await openAt(page, sent, `/projects/${PROJECT}/overview`, { state: "draft" });
  const row = page.getByTestId(`overview-batch-${NAME}`);
  const trigger = page.getByTestId(`batch-menu-${NAME}`);
  const dialog = page.getByTestId("delete-batch-dialog");

  for (const open of [() => row.click({ button: "right" }), () => trigger.click()]) {
    await open();
    await page.getByTestId("menu-delete").click();
    await expect(dialog).toBeVisible();
    await dialog.getByRole("button", { name: "Cancel" }).click();
    await expect(dialog).toHaveCount(0);
    await expect(trigger).toBeFocused();
  }
  expect(writes(sent)).toEqual([]);

  await trigger.click();
  await page.getByTestId("menu-delete").click();
  await dialog.getByTestId("delete-batch-submit").click();
  await expect.poll(() => writes(sent)).toEqual([`DELETE /batches/${BATCH}`]);
  await expect(dialog).toHaveCount(0);
  await expect(row).toHaveCount(0);
});

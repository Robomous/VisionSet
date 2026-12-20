/**
 * Propagation from keyframes, against a **real server and a real kernel**: a clip
 * imported through the published routes, a reviewed keyframe a track observes, and the
 * editor's "Propagate from keyframes" form launching a run the server queues, runs and
 * answers.
 *
 * The connection is the shipped `visionset/stub-segmenter`, the only model that reaches
 * `ready` without weights. It opens no sequence session, so the run is queued and then
 * fails on the server with `SEQUENCE_SESSION_UNSUPPORTED`; a keyframe deleted under the
 * open form is refused before anything queues. A run that proposes — and so its cancel,
 * its stale review and its acceptance — needs an admitted SAM 2.1 checkpoint, and is
 * covered against the stubbed API in `ui-core`'s `propagationFlow.test.tsx` and against
 * REST in `tests/examples/test_sequence_workflow.py`.
 */
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

import { token } from "./_walk";
import { emptyWorkspace } from "./_workspace";
import { openTracks } from "../e2e/_frame";

const PROJECT = "propagation";
const BATCH = "clip";
const STUB_MODEL_ID = "visionset/stub-segmenter";
const FRAMES = 4;
const KEYFRAME = 1;
const SIZE = { width: 320, height: 240 };

const headers = (): Record<string, string> => ({ Authorization: `Bearer ${token()}` });

test.beforeEach(async ({ request }) => {
  await emptyWorkspace(request, token());
});

type Response = Awaited<ReturnType<APIRequestContext["get"]>>;

async function json<T>(response: Response, what: string): Promise<T> {
  expect(response.ok(), `${what} answered ${response.status()}: ${await response.text()}`).toBe(true);
  return (await response.json()) as T;
}

/** Distinct JPEG frames, encoded by the page's own canvas: the import route takes JPEG only. */
async function jpegFrames(page: Page): Promise<Buffer[]> {
  const encoded = await page.evaluate(
    ({ count, width, height }) =>
      Array.from({ length: count }, (_, index) => {
        const canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;
        const context = canvas.getContext("2d")!;
        context.fillStyle = `rgb(${40 + index * 50}, 90, 140)`;
        context.fillRect(0, 0, width, height);
        context.fillStyle = "white";
        context.fillRect(40 + index * 30, 80, 60, 50);
        return canvas.toDataURL("image/jpeg", 0.95).split(",")[1];
      }),
    { count: FRAMES, ...SIZE },
  );
  return encoded.map((one) => Buffer.from(one, "base64"));
}

interface World {
  readonly job: string;
  readonly track: string;
  readonly keyframeAsset: string;
  readonly keyframeOccurrence: string;
  readonly seed: string;
  /** The assets of the frames after the keyframe, which a run would propose into. */
  readonly reached: readonly string[];
}

/** A clip of `FRAMES` frames in a started batch, a reviewed box at `KEYFRAME` that a track observes, and a ready stub connection. */
async function seed(request: APIRequestContext, frames: readonly Buffer[]): Promise<World> {
  const post = async <T>(url: string, data?: unknown): Promise<T> =>
    json<T>(await request.post(url, { headers: headers(), data }), `POST ${url}`);
  const get = async <T>(url: string): Promise<T> => json<T>(await request.get(url, { headers: headers() }), `GET ${url}`);

  const { id: project } = await post<{ id: string }>("/projects", { name: PROJECT });
  await post(`/projects/${project}/schema/versions`, {
    provenance: "curated",
    classes: [{ name: "car", geometries: ["bbox"], color: "#38bdf8" }],
  });

  const session = await post<{ id: string; source_id: string }>(`/projects/${project}/video-imports`, {
    display_name: "clip.webm",
    metadata: { ...SIZE, fps: 30, duration_seconds: FRAMES, codec: "vp9" },
    extraction_fps: 1,
    batch_name: BATCH,
    materializer: "canvas",
  });
  const form = new FormData();
  frames.forEach((bytes, ordinal) => form.append("files", new Blob([new Uint8Array(bytes)], { type: "image/jpeg" }), `frame-${ordinal}.jpg`));
  form.append(
    "descriptors",
    JSON.stringify(frames.map((_, ordinal) => ({ ordinal, requested_timestamp: ordinal, source_timestamp: null, ...SIZE }))),
  );
  await json(
    await request.post(`/video-imports/${session.id}/frames`, { headers: headers(), multipart: form }),
    "POST frames",
  );
  const { id: batch } = await post<{ id: string }>(`/video-imports/${session.id}/commit`);
  await post(`/batches/${batch}/approve`, {});
  await post(`/batches/${batch}/start`);
  const jobs = await get<{ items: { id: string }[] }>(`/batches/${batch}/jobs`);
  expect(jobs.items).toHaveLength(1);
  const job = jobs.items[0].id;

  const occurrences = await get<{ items: { id: string; position: number; asset_id: string }[] }>(
    `/sources/${session.source_id}/occurrences`,
  );
  expect(occurrences.items).toHaveLength(FRAMES);
  const keyframe = occurrences.items.find((one) => one.position === KEYFRAME)!;

  const written = await post<{ items: { id: string }[] }>(`/jobs/${job}/annotations`, [
    {
      asset_id: keyframe.asset_id,
      label_class: "car",
      geometry: { type: "bbox", x: 70, y: 80, width: 60, height: 50 },
      provenance: "human",
    },
  ]);
  const annotation = written.items[0].id;
  await json(
    await request.put(`/jobs/${job}/assets/${keyframe.asset_id}/progress`, {
      headers: headers(),
      data: { progress: "annotated" },
    }),
    "PUT progress",
  );
  const track = await post<{ id: string }>(`/jobs/${job}/tracks`, { occurrence_id: keyframe.id, annotation_id: annotation });

  const connection = await post<{ id: string }>("/inference/connections", {
    name: "stub",
    connection_type: "local",
    model_id: STUB_MODEL_ID,
    model_revision: "v1",
    device: "cpu",
    precision: "fp32",
  });
  const download = await request.post(`/inference/connections/${connection.id}/download`, { headers: headers() });
  expect(download.status()).toBe(202);
  await expect
    .poll(async () => (await get<{ setup_state: string }>(`/inference/connections/${connection.id}`)).setup_state, { timeout: 30_000 })
    .toBe("ready");

  return {
    job,
    track: track.id,
    keyframeAsset: keyframe.asset_id,
    keyframeOccurrence: keyframe.id,
    seed: annotation,
    reached: occurrences.items.filter((one) => one.position > KEYFRAME).map((one) => one.asset_id),
  };
}

/** The editor on the keyframe, following the track, with the form filled to propagate forward from it. */
async function fillForm(page: Page, world: World): Promise<void> {
  await page.goto(`./jobs/${world.job}?asset=${world.keyframeAsset}`);
  await expect(page.getByTestId("annotation-page")).toBeVisible();
  await openTracks(page);
  await page.getByTestId(`track-row-${world.track}`).click();
  await page.getByTestId("propagation-toggle").click();
  await expect(page.getByTestId("propagation-panel")).toBeVisible();
  await expect(page.getByTestId("propagation-other-model")).toContainText("Only the SAM 2.1 checkpoints");
  await page.getByTestId(`propagation-seed-${world.keyframeOccurrence}`).getByRole("checkbox").click();
  await page.getByTestId("propagation-direction-forward").click();
  await page.getByTestId("propagation-fit").click();
  await expect(page.getByTestId("propagation-check")).toHaveText(
    `${FRAMES - KEYFRAME} frames in range · ${FRAMES - KEYFRAME - 1} frames to propagate into.`,
  );
  await expect(page.getByTestId("propagation-launch")).toBeEnabled();
}

/** Every answer to a propose the page sends, by status and the queued run's id. */
function proposeAnswers(page: Page): { status: number; id?: string }[] {
  const answers: { status: number; id?: string }[] = [];
  page.on("response", async (response) => {
    if (response.request().method() === "POST" && /\/jobs\/[^/]+\/sequence-proposals$/.test(new URL(response.url()).pathname)) {
      const body = (await response.json()) as { id?: string };
      answers.push({ status: response.status(), ...(response.status() === 202 ? { id: body.id } : {}) });
    }
  });
  return answers;
}

async function sequenceRuns(request: APIRequestContext): Promise<number> {
  const runs = await json<{ items: { type: string }[] }>(
    await request.get("/background-jobs", { headers: headers() }),
    "GET background-jobs",
  );
  return runs.items.filter((one) => one.type === "annotation.sequence_proposal").length;
}

async function labelsAfterKeyframe(request: APIRequestContext, world: World, occurrences: readonly string[]): Promise<number> {
  let total = 0;
  for (const asset of occurrences) {
    const page = await json<{ items: unknown[] }>(
      await request.get(`/jobs/${world.job}/assets/${asset}/annotations`, { headers: headers() }),
      "GET annotations",
    );
    total += page.items.length;
  }
  return total;
}

test("a run launched from the editor is queued and run by the server, and its refusal is said in words", async ({
  page,
  request,
}) => {
  test.slow();
  await page.goto("./");
  const world = await seed(request, await jpegFrames(page));
  const answers = proposeAnswers(page);
  await fillForm(page, world);

  await page.getByTestId("propagation-launch").click();

  const status = page.getByTestId("propagation-status");
  await expect(status).toHaveText(
    "The run failed — nothing was written. This model cannot carry an object through a sequence — only the SAM 2.1 checkpoints admitted for propagation can. Choose one of those and run again.",
  );
  await expect(status).toHaveAttribute("role", "alert");
  await expect.poll(() => answers.map((one) => one.status)).toEqual([202]);
  const run = await json<{ state: string; error_code: string }>(
    await request.get(`/background-jobs/${answers[0].id}`, { headers: headers() }),
    "GET the run",
  );
  expect(run).toMatchObject({ state: "failed", error_code: "SEQUENCE_SESSION_UNSUPPORTED" });
  await expect(page.getByTestId("propagation-review")).toHaveCount(0);
  expect(await labelsAfterKeyframe(request, world, world.reached)).toBe(0);
});

test("a keyframe deleted while the form is open is refused at launch, and nothing runs", async ({ page, request }) => {
  test.slow();
  await page.goto("./");
  const world = await seed(request, await jpegFrames(page));
  const answers = proposeAnswers(page);
  await fillForm(page, world);
  const before = await sequenceRuns(request);

  const deleted = await request.delete(`/jobs/${world.job}/annotations`, { headers: headers(), params: { id: world.seed } });
  expect(deleted.ok(), `DELETE annotation answered ${deleted.status()}`).toBe(true);
  await page.getByTestId("propagation-launch").click();

  await expect(page.getByTestId("propagation-refusal")).toHaveText("That annotation is no longer on record.");
  await expect.poll(() => answers).toEqual([{ status: 404 }]);
  await expect(page.getByTestId("propagation-status")).toHaveCount(0);
  expect(await sequenceRuns(request)).toBe(before);
  expect(await labelsAfterKeyframe(request, world, world.reached)).toBe(0);
});

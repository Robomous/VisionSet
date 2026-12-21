/**
 * `annotate.spec.ts`'s stubbed API, lifted out so a second spec can drive the same
 * job without duplicating the route table.
 *
 * Everything is routed under `/api/`, which is where the app sends requests in
 * development. Routing the bare paths would also intercept the *document*
 * navigation, and the failure reads as "the shell disappeared".
 */

import { expect, type Page, type Request } from "@playwright/test";
import { assetActions, assetWithheld, batchActions, geometryPage, jobActions, offersFor, type Wire } from "./_wire";
import { LANDMARKS, PERSON } from "./_poseFixture";

export const PROJECT = "11111111-1111-4111-8111-111111111111";
export const BATCH = "22222222-2222-4222-8222-222222222222";
export const JOB = "33333333-3333-4333-8333-333333333333";

const SCHEMA = {
  project_id: PROJECT,
  version: 3,
  classes: [
    { name: "vehicle", geometries: ["bbox"], color: "#38bdf8", attributes: [] },
    { name: "lane", geometries: ["polygon"], color: "#f97316", attributes: [] },
    // A second **bbox** class, so a reassignment has somewhere to land.
    // It adds no tool — the palette is per geometry — and one hotkey row, which
    // the shortcut-sheet scenario below counts.
    { name: "pedestrian", geometries: ["bbox"], color: "#22c55e", attributes: [] },
  ],
} satisfies Wire["SchemaVersionOut"];

function asset(
  index: number,
  progress: Wire["AssetProgress"],
  batchState: Wire["BatchState"] = "in_annotation",
  jobState: Wire["AnnotationJobState"] = "in_progress",
  sourceId: string | null = null,
  observed: Wire["ObservedLabelOut"][] = [],
  hasDepth = false,
): Wire["BatchAssetOut"] {
  return {
    id: `asset-${index}`,
    project_id: PROJECT,
    modality: "image",
    point_cloud: null,
    group_label: null,
    has_depth: hasDepth,
    content_hash: `${index}`.repeat(8) + "abcdef",
    width: 640,
    height: 480,
    format: "png",
    source_id: sourceId,
    frame_index: index,
    frame_timestamp: null,
    thumbnail_hash: "ab".repeat(32),
    ingested_at: null,
    job_id: JOB,
    progress,
    // Threaded from the batch **and from the job**, because that is what the
    // server does: `asset_actions` returns `[]` for every frame of a batch that
    // is not `in_annotation` and for every frame of a job that has been
    // completed, whatever the frame's own progress is. Without the first a mock
    // would declare `annotate` on a completed batch; without the second it would
    // declare it on a finished job — and since the job's state is what the
    // Finish press moves, that is the whole of the live transition below.
    allowed_actions: assetActions(progress, { batchState, jobState }),
    annotation_count: 0,
    min_confidence: null,
    model_count: 0,
    unscored_model_count: 0,
    classes: [],
    model_classes: [],
    bulk_confirmed: false,
    withheld_actions: assetWithheld(progress, { batchState, jobState }),
    observed,
  };
}

/** What the kernel says each track keeps this asset's labels to, from the tracks the stub holds. */
function observedOn(world: TrackWorld | undefined, assetId: string): Wire["ObservedLabelOut"][] {
  return (world?.tracks ?? []).flatMap((track) =>
    track.observations
      .filter((one) => one.asset_id === assetId)
      .map((one) => ({ annotation_id: one.annotation_id, track_id: track.id, label_class: track.label_class })),
  );
}

/** A 1x1 PNG, so the canvas has real pixels to lay out. */
const PIXEL = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

/**
 * The stub's progress, which a `PUT` actually moves.
 *
 * Every other piece of this stub is static, and that is right for a suite about
 * what the page *sends*. Progress is the exception because the skip claims are
 * about what the page *shows afterwards*: a `PUT` the server accepts and a listing that
 * keeps answering the old value is exactly the state the defect looked like from
 * the user's side, and a static stub would reproduce the bug rather than the fix.
 */
export function progressStore(
  seed: Readonly<Record<string, Wire["AssetProgress"]>>,
): Map<string, Wire["AssetProgress"]> {
  return new Map(Object.entries(seed));
}

/**
 * The lifecycle half of the stub: batch and job state that the two `start`
 * POSTs actually move, on `progressStore`'s reasoning. The default is everything
 * already open; the
 * approved-batch scenarios are claims about the moves the page itself makes on
 * open, and a stub whose state never moved would reproduce the bug rather than
 * the fix.
 */
export interface Lifecycle {
  batch: Wire["BatchState"];
  job: Wire["AnnotationJobState"];
  /** When set, `POST /batches/{id}/start` refuses 409 with this code instead. */
  refuseBatchStart?: string;
  /**
   * When set, `POST /jobs/{id}/start` refuses 409 with this code instead.
   *
   * The stale-read case, made deterministic: the client's cached `JobOut`
   * says `pending` and declares `start`, while the server's job has already been
   * started. In a real browser that window is opened by an invalidation whose
   * refetch has not landed yet, which is why it only ever appeared on a loaded
   * CI runner. Here it is simply what the stub answers, every time.
   */
  refuseJobStart?: string;
  /** When set, every `PUT .../progress` refuses 409 with this code instead. */
  refuseProgress?: string;
  /**
   * When set, every write to `/annotations` refuses 409 with this code and this
   * message.
   *
   * The message is the interesting half: a code with no entry in `REFUSAL_PROSE`
   * falls through to the server's own wording, which is how an install command —
   * or a model reference — reaches a person verbatim. It is also the only way to
   * put an arbitrarily long unbroken token on screen.
   */
  refuseSave?: { code: string; message: string };
  /** When set, `POST /jobs/{id}/complete` refuses 409 with this code instead. */
  refuseJobComplete?: string;
  /**
   * Whether every asset is settled, which is what makes the job declare
   * `complete`. Defaults true; the withheld Finish-job scenarios set it false.
   */
  jobSettled?: boolean;
}

export function openedWorld(): Lifecycle {
  return { batch: "in_annotation", job: "in_progress" };
}

/**
 * How many classes the served schema declares.
 *
 * Only the classes-region scenarios pass one — everything else wants the three
 * `SCHEMA` names its assertions are written against. Padding rather than
 * replacing, so a scenario asking for twelve still gets `vehicle` and `lane`
 * where it expects them.
 */
export interface SchemaSize {
  readonly classes?: number;
  /** Append a `centerline` polyline class, for the scenarios that seed a lane. */
  readonly polyline?: boolean;
  /** Append a `crate` rotated-box class, after any lane class. */
  readonly obb?: boolean;
  /** Append a `road` mask class, after the rest. */
  readonly mask?: boolean;
  /** Append `wire_pose.json`'s `person` (COCO-17 skeleton) and `landmarks` (no skeleton) keypoints classes, after the rest. */
  readonly pose?: boolean;
}

const CENTERLINE = {
  name: "centerline",
  geometries: ["polyline"],
  color: "#eb5a47",
  attributes: [],
} satisfies Wire["SchemaVersionOut"]["classes"][number];

const CRATE = {
  name: "crate",
  geometries: ["obb"],
  color: "#2dd4bf",
  attributes: [],
} satisfies Wire["SchemaVersionOut"]["classes"][number];

const ROAD = {
  name: "road",
  geometries: ["mask"],
  color: "#a855f7",
  attributes: [],
} satisfies Wire["SchemaVersionOut"]["classes"][number];

function schemaOfSize(size: SchemaSize | undefined): Wire["SchemaVersionOut"] {
  const base = {
    ...SCHEMA,
    classes: [
      ...SCHEMA.classes,
      ...(size?.polyline === true ? [CENTERLINE] : []),
      ...(size?.obb === true ? [CRATE] : []),
      ...(size?.mask === true ? [ROAD] : []),
      ...(size?.pose === true ? [PERSON, LANDMARKS] : []),
    ],
  };
  const want = size?.classes ?? base.classes.length;
  if (want <= base.classes.length) return base;
  return {
    ...base,
    classes: [
      ...base.classes,
      ...Array.from(
        { length: want - base.classes.length },
        (_unused, index): Wire["SchemaVersionOut"]["classes"][number] => ({
          name: `filler-${index + 1}`,
          geometries: ["bbox"],
          color: "#94a3b8",
          attributes: [],
        }),
      ),
    ],
  };
}

/**
 * A workspace with a segmenter in it, for the one scenario that needs the
 * suggest tool to actually work.
 *
 * Off by default, because the interesting answer for every other test here is
 * the empty list — that is the state the tool's explanation panel exists for,
 * and it is what a workspace that has never been to the Models page is in.
 */
export const READY_SAM = {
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
  offers: offersFor(["point_suggest"], ["bbox", "polygon"]),
  download: null,
  integrity_check: null,
  weights_cache: null,
  created_at: "2026-08-08T00:00:00Z",
  updated_at: "2026-08-08T00:00:00Z",
} satisfies Wire["ConnectionOut"];

/**
 * A sequence source the job's frames sit in, its occurrences and its tracks,
 * which the observe, unobserve and create POSTs actually move — `progressStore`'s
 * reasoning: the track claims are about what the page shows afterwards.
 *
 * Absent by default, and then every frame sits in no sequence and no source is
 * asked about tracks.
 */
export interface TrackWorld {
  readonly sourceId: string;
  readonly occurrences: readonly Wire["FrameOccurrenceOut"][];
  tracks: Wire["TrackOut"][];
  /** When set, every observe refuses 409 with this code and this message. */
  refuseObserve?: { code: string; message: string };
  /** A tracking run's background job and answer; absent, no detector is set up and no run is served. */
  run?: TrackRunWorld;
  /** When set, that route refuses 409 with this code and message. */
  refuse?: Partial<Record<"accept" | "split" | "merge", { code: string; message: string }>>;
  /** Propagation from keyframes: the launched run, its review and its repropagation; absent, none is served. */
  propagation?: PropagationWorld;
}

export const PROPAGATION_RUN_ID = "99999999-9999-4999-8999-999999999999";
export const PROPAGATION_REFRESH_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";

export const READY_SAM2 = {
  ...READY_SAM,
  id: "66666666-6666-4666-8666-666666666666",
  name: "sam2.1 tiny",
  model_id: "facebook/sam2.1-hiera-tiny",
  capabilities: ["point_suggest"],
} satisfies Wire["ConnectionOut"];

/**
 * What the sequence-proposal routes answer, moved by the page's own requests:
 * a launch and a refresh make their jobs appear, a cancel stops the refresh, and an
 * acceptance writes the labels it names into the job's stored annotations.
 */
export interface PropagationWorld {
  /** The launched run, answered as it stands. */
  run: Wire["SequenceRunOut"];
  /** The repropagation, answered as it stands once it is launched. */
  refresh: Wire["SequenceRunOut"];
  /** Proposal ids the review reads stale, with why. */
  stale: Map<string, Wire["ProposalStaleReason"][]>;
  launched?: boolean;
  refreshLaunched?: boolean;
  /** The job's stored annotations, shared with the annotation routes so a spec can edit one. */
  labels?: Wire["AnnotationOut"][];
}

export const TRACK_RUN_ID = "88888888-8888-4888-8888-888888888888";

export interface TrackRunWorld {
  state: Wire["BackgroundJobState"];
  processed: number;
  total: number;
  proposals: Wire["TrackProposalSetOut"];
  /** Set by a cancel: a live run is only told and keeps its state, as the server's does, until the test stops it. */
  cancelRequested?: boolean;
}

export const READY_DETECTOR = {
  ...READY_SAM,
  id: "77777777-7777-4777-8777-777777777777",
  name: "grounding dino",
  model_id: "IDEA-Research/grounding-dino-tiny",
  capabilities: ["text_detect"],
  produces: ["bbox"],
  offers: offersFor(["text_detect"], ["bbox"]),
} satisfies Wire["ConnectionOut"];

function runJob(run: TrackRunWorld): Wire["BackgroundJobOut"] {
  return {
    id: TRACK_RUN_ID,
    type: "track_proposals",
    state: run.state,
    processed: run.processed,
    total: run.total,
    attempt: 1,
    cancel_requested: run.cancelRequested === true,
    created_at: "2026-12-07T00:00:00Z",
    started_at: run.state === "queued" ? null : "2026-12-07T00:00:01Z",
    finished_at: run.state === "succeeded" || run.state === "cancelled" ? "2026-12-07T00:00:05Z" : null,
    error: null,
    error_code: null,
    failures: [],
    result: {},
  };
}

function observationAt(world: TrackWorld, occurrenceId: string, annotationId: string): Wire["TrackObservationOut"] | null {
  const at = world.occurrences.find((one) => one.id === occurrenceId);
  if (at === undefined) return null;
  return { occurrence_id: at.id, position: at.position, timestamp: at.timestamp, asset_id: at.asset_id, annotation_id: annotationId };
}

export async function serveApi(
  page: Page,
  sent: Request[],
  progress: Map<string, Wire["AssetProgress"]> = progressStore({
    "asset-1": "unannotated",
    "asset-2": "annotated",
  }),
  lifecycle: Lifecycle = openedWorld(),
  size?: SchemaSize,
  seeded: readonly Wire["AnnotationOut"][] = [],
  suggestible = false,
  calibrations: Readonly<Record<string, Wire["CalibrationOut"]>> = {},
  tracks?: TrackWorld,
  /** The frames whose listing says `has_depth`; a spec routes their descriptor itself. */
  withDepth: readonly string[] = [],
): Promise<void> {
  const stored: Wire["AnnotationOut"][] = [...seeded];
  if (tracks?.propagation !== undefined) tracks.propagation.labels = stored;
  /** How many ids the "kernel" has minted, so each is new. */
  let minted = 0;
  const batchBody = (): Wire["BatchOut"] => ({
    id: BATCH,
    project_id: PROJECT,
    name: "drive-01",
    state: lifecycle.batch,
    schema_version: 3,
    asset_count: 2,
    allowed_actions: batchActions(lifecycle.batch, { settled: false }),
    modalities: ["image"],
    promoted_asset_count: 0,
    parent_batch_id: null,
    pre_label_run: null,
    progress: {
      unannotated: 2,
      pre_labeled: 0,
      annotated: 0,
      skipped: 0,
      review_pending: 0,
      accepted: 0,
      total: 2,
    },
  });
  const jobBody = (): Wire["JobOut"] => ({
    id: JOB,
    batch_id: BATCH,
    state: lifecycle.job,
    asset_count: 2,
    allowed_actions: jobActions(lifecycle.job, {
      batchState: lifecycle.batch,
      settled: lifecycle.jobSettled ?? true,
    }),
    assignee: null,
    pre_label_run: null,
  });
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^\/api/, "");

    // Answered before anything is recorded: every page load asks whether this
    // server will sign the browser in by itself, and here it will not —
    // this suite is about the annotation page, and it reaches it with a token.
    if (path === "/session") return route.fulfill({ json: { issued: false } });
    if (path === "/geometries") return route.fulfill({ json: geometryPage() });

    sent.push(request);

    if (path === `/jobs/${JOB}/start` && request.method() === "POST") {
      if (lifecycle.refuseJobStart !== undefined) {
        return route.fulfill({
          status: 409,
          json: { code: lifecycle.refuseJobStart, message: "the kernel's own wording" },
        });
      }
      lifecycle.job = "in_progress";
      return route.fulfill({ json: jobBody() });
    }
    if (path === `/jobs/${JOB}/complete` && request.method() === "POST") {
      if (lifecycle.refuseJobComplete !== undefined) {
        return route.fulfill({
          status: 409,
          json: { code: lifecycle.refuseJobComplete, message: "the kernel's own wording" },
        });
      }
      lifecycle.job = "completed";
      return route.fulfill({ json: jobBody() });
    }
    if (path === `/jobs/${JOB}`) {
      return route.fulfill({ json: jobBody() });
    }
    if (path === `/batches/${BATCH}/start` && request.method() === "POST") {
      if (lifecycle.refuseBatchStart !== undefined) {
        return route.fulfill({
          status: 409,
          json: { code: lifecycle.refuseBatchStart, message: "the stub refuses" },
        });
      }
      lifecycle.batch = "in_annotation";
      return route.fulfill({ json: batchBody() });
    }
    if (path === `/batches/${BATCH}`) {
      return route.fulfill({ json: batchBody() });
    }
    if (path.endsWith("/schema/versions/3")) return route.fulfill({ json: schemaOfSize(size) });
    if (path.endsWith("/assets") && path.startsWith("/batches")) {
      return route.fulfill({
        json: {
          items: [
            asset(1, progress.get("asset-1") ?? "unannotated", lifecycle.batch, lifecycle.job, tracks?.sourceId ?? null, observedOn(tracks, "asset-1"), withDepth.includes("asset-1")),
            asset(2, progress.get("asset-2") ?? "annotated", lifecycle.batch, lifecycle.job, tracks?.sourceId ?? null, observedOn(tracks, "asset-2"), withDepth.includes("asset-2")),
          ],
          total: 2,
        } satisfies Wire["BatchAssetPage"],
      });
    }
    if (path.endsWith("/annotations") && request.method() === "GET") {
      // **Per asset**, because the route is `/jobs/{id}/assets/{asset_id}/annotations`
      // and that is what it answers. It used to hand back everything stored, which
      // was harmless only while nothing was saved before navigating — the moment
      // something was, the next frame's document was built from an annotation
      // belonging to the previous one and `createDocument` refuses it outright.
      // Cross-frame paste is what walks that path.
      const assetId = path.split("/").at(-2) ?? "";
      const mine = stored.filter((one) => one.asset_id === assetId);
      return route.fulfill({
        json: { items: mine, total: mine.length } satisfies Wire["AnnotationPage"],
      });
    }
    if (path.endsWith("/annotations") && request.method() !== "GET" && lifecycle.refuseSave !== undefined) {
      return route.fulfill({ status: 409, json: lifecycle.refuseSave });
    }
    if (path.endsWith("/annotations") && request.method() === "POST") {
      // Kept, and stamped with a server id — the kernel mints its own — and
      // answered with **exactly the rows this call stored, in the order sent**,
      // which is `add_annotations`' contract. The page maps each shape it created
      // to the id at the same position (`settledSave`), so a stub answering every
      // row on the asset would hand the second save somebody else's id.
      //
      // What was sent is kept as sent: the kernel stamps `schema_version` and
      // `job_id` and nothing else, so a stub that overwrote provenance or the
      // attributes would describe a server that rewrites labels.
      const body = JSON.parse(request.postData() ?? "[]") as Wire["AnnotationCreate"][];
      // Field by field rather than spread: `suggested_by` is a claim the kernel
      // resolves into `inference`, never a field a stored label carries.
      const written = body.map(
        (one): Wire["AnnotationOut"] => ({
          id: `server-${(minted += 1)}`,
          // `asset_id` is the client's own, not a literal: `AnnotationCreate`
          // carries it and the kernel writes the label against it.
          asset_id: one.asset_id,
          label_class: one.label_class,
          geometry: one.geometry,
          schema_version: 3,
          attributes: one.attributes ?? {},
          provenance: one.provenance ?? "human",
          model_ref: one.model_ref ?? null,
          confidence: one.confidence ?? null,
          job_id: null,
          inference: null,
        }),
      );
      stored.push(...written);
      return route.fulfill({
        status: 201,
        json: { items: written, total: written.length } satisfies Wire["AnnotationPage"],
      });
    }
    if (path.endsWith("/annotations") && request.method() === "PATCH") {
      // A whole replacement, addressed by id; `model_ref` and `confidence` are
      // the stored ones, as the kernel keeps them.
      const body = JSON.parse(request.postData() ?? "[]") as Wire["AnnotationUpdate"][];
      const written: Wire["AnnotationOut"][] = [];
      for (const one of body) {
        const at = stored.findIndex((row) => row.id === one.id);
        if (at < 0) {
          return route.fulfill({
            status: 404,
            json: { code: "ANNOTATION_NOT_FOUND", message: `no annotation ${one.id}` },
          });
        }
        const before = stored[at]!;
        const after: Wire["AnnotationOut"] = {
          ...before,
          label_class: one.label_class,
          geometry: one.geometry,
          attributes: one.attributes ?? before.attributes,
        };
        stored[at] = after;
        written.push(after);
      }
      return route.fulfill({
        json: { items: written, total: written.length } satisfies Wire["AnnotationPage"],
      });
    }
    if (path.endsWith("/annotations") && request.method() === "DELETE") {
      const gone = new Set(new URL(request.url()).searchParams.getAll("id"));
      for (let at = stored.length - 1; at >= 0; at -= 1) {
        if (gone.has(stored[at]!.id)) stored.splice(at, 1);
      }
      return route.fulfill({ status: 204, body: "" });
    }
    if (path.endsWith("/progress") && request.method() === "GET") {
      // **Derived from the same map the PUTs move**, not a frozen literal. It
      // was a literal — `unannotated: 2, annotated: 0` — which meant the counts
      // described a job nobody had touched however far the test had walked it,
      // and any claim about the readout was a claim about the stub. That is the
      // habit worth making impossible: a mock that answers something the
      // endpoint would never have sent is worse than no mock.
      const states = [...progress.values()];
      const count = (of: Wire["AssetProgress"]): number =>
        states.filter((one) => one === of).length;
      return route.fulfill({
        json: {
          unannotated: count("unannotated"),
          pre_labeled: count("pre_labeled"),
          annotated: count("annotated"),
          skipped: count("skipped"),
          review_pending: count("review_pending"),
          accepted: count("accepted"),
          total: states.length,
        } satisfies Wire["ProgressCounts"],
      });
    }
    if (path.endsWith("/progress") && request.method() === "PUT") {
      if (lifecycle.refuseProgress !== undefined) {
        return route.fulfill({
          status: 409,
          json: { code: lifecycle.refuseProgress, message: "the kernel's own wording" },
        });
      }
      const assetId = path.split("/").at(-2) ?? "";
      const body = JSON.parse(request.postData() ?? "{}") as {
        progress?: Wire["AssetProgress"];
      };
      if (body.progress !== undefined) progress.set(assetId, body.progress);
      // `AssetProgressOut`, not `{}`. The route answers where the asset now is, and a
      // stub that answered an empty object was describing a response the endpoint has
      // never sent.
      return route.fulfill({
        status: 200,
        json: {
          asset_id: assetId,
          progress: progress.get(assetId) ?? "unannotated",
        } satisfies Wire["AssetProgressOut"],
      });
    }
    // A client asks only for a frame whose listing says `has_depth`; this answers one that asks anyway.
    if (/\/assets\/[^/]+\/depth$/.test(path) && request.method() === "GET") {
      return route.fulfill({ status: 404, json: { code: "DEPTH_NOT_FOUND", message: "this asset carries no depth map" } });
    }
    // Only a frame carrying a 3D label asks; `effective` is null for any other.
    if (path.endsWith("/calibration") && request.method() === "GET") {
      const assetId = path.split("/").at(-2) ?? "";
      return route.fulfill({
        json: {
          asset_id: assetId,
          override: null,
          effective: calibrations[assetId] ?? null,
        } satisfies Wire["AssetCalibrationOut"],
      });
    }
    const sourceOccurrences = /^\/sources\/([^/]+)\/occurrences$/.exec(path);
    if (sourceOccurrences !== null && tracks !== undefined && sourceOccurrences[1] === tracks.sourceId) {
      const items = [...tracks.occurrences];
      return route.fulfill({ json: { items, total: items.length } satisfies Wire["FrameOccurrencePage"] });
    }
    const assetOccurrences = /^\/projects\/[^/]+\/assets\/([^/]+)\/occurrences$/.exec(path);
    if (assetOccurrences !== null) {
      const items = (tracks?.occurrences ?? []).filter((one) => one.asset_id === assetOccurrences[1]);
      return route.fulfill({ json: { items, total: items.length } satisfies Wire["FrameOccurrencePage"] });
    }
    if (tracks !== undefined) {
      const classOf = (annotationId: string): string | undefined => stored.find((one) => one.id === annotationId)?.label_class;
      const answered = trackRoute(tracks, request.method(), path, request.postData(), progress, classOf, stored);
      if (answered !== null) return route.fulfill(answered);
    }
    if (path.endsWith("/content") || path.endsWith("/thumbnail")) {
      return route.fulfill({ contentType: "image/png", body: PIXEL });
    }
    if (path === "/projects") {
      return route.fulfill({ json: { items: [], total: 0 } satisfies Wire["ProjectPage"] });
    }
    // The suggest tool's own read. Empty is the interesting answer
    // here: it is the state the panel's explanation exists for, and it is what a workspace
    // that has never been to the Models page is in.
    if (path === "/inference/connections") {
      const items = suggestible ? [READY_SAM] : [];
      return route.fulfill({
        json: { items, total: items.length } satisfies Wire["ConnectionPage"],
      });
    }
    if (path === "/inference/suggest" && request.method() === "POST") {
      // `SuggestionOut`, in full: the score rides on the answer, the shapes are
      // a list, each carries the contour it was reduced from, and `parameters`
      // declares which settings apply to this kind. Every field is required, and
      // a shape missing one is refused by the generated runtime check — which
      // reads as "the server answered something this app does not recognise" and
      // looks nothing like a stub bug.
      return route.fulfill({
        json: {
          model_ref: "facebook/sam2-hiera-base-plus@main",
          confidence: 0.91,
          regions: [
            {
              geometry: { type: "bbox", x: 100, y: 100, width: 80, height: 60 },
              contour: [],
            },
          ],
          applied: { tolerance: 1 },
          // A box class, so the wire names no settings at all — which is how the
          // editor is told to render no adjustments section (#557).
          parameters: [],
        } satisfies Wire["SuggestionOut"],
      });
    }
    return route.fulfill({ status: 500, json: { code: "NO_STUB", message: path } });
  });
}

type Fulfilment = { status?: number; json?: unknown; body?: string; headers?: Record<string, string> };

/** The track routes, against `world`; null for a path that is not one of them. */
function trackRoute(
  world: TrackWorld,
  method: string,
  path: string,
  posted: string | null,
  progress: Map<string, Wire["AssetProgress"]>,
  classOf: (annotationId: string) => string | undefined,
  labels: Wire["AnnotationOut"][],
): Fulfilment | null {
  const sourcePath = `/sources/${world.sourceId}`;
  if (path === `${sourcePath}/tracks` && method === "GET") {
    return { json: { items: world.tracks, total: world.tracks.length } satisfies Wire["TrackPage"] };
  }
  if (path === `${sourcePath}/tracks` && method === "POST") {
    const body = JSON.parse(posted ?? "{}") as Wire["TrackCreate"];
    const created: Wire["TrackOut"] = {
      id: `track-${world.tracks.length + 1}`,
      source_id: world.sourceId,
      label_class: body.label_class,
      external_id: body.external_id ?? null,
      observations: [],
    };
    world.tracks.push(created);
    return { status: 201, json: created };
  }
  const status = /^\/tracks\/([^/]+)\/status$/.exec(path);
  if (status !== null) {
    const track = world.tracks.find((one) => one.id === status[1]);
    const held = (track?.observations ?? []).filter((one) => progress.has(one.asset_id));
    const count = (of: Wire["AssetProgress"]): number => held.filter((one) => progress.get(one.asset_id) === of).length;
    const counts: Wire["ProgressCounts"] = {
      unannotated: count("unannotated"),
      pre_labeled: count("pre_labeled"),
      annotated: count("annotated"),
      skipped: count("skipped"),
      review_pending: count("review_pending"),
      accepted: count("accepted"),
      total: held.length,
    };
    const outside = (track?.observations.length ?? 0) - held.length;
    const settled = held.length > 0 && outside === 0 && counts.unannotated + counts.pre_labeled + counts.review_pending === 0;
    return { json: { track_id: status[1]!, batch_id: BATCH, progress: counts, outside, settled } satisfies Wire["TrackStatusOut"] };
  }
  if (path === `/jobs/${JOB}/tracks` && method === "POST") {
    if (world.refuseObserve !== undefined) return { status: 409, json: world.refuseObserve };
    const body = JSON.parse(posted ?? "{}") as Wire["ObservationCreate"];
    const seen = observationAt(world, body.occurrence_id, body.annotation_id);
    const labelClass = classOf(body.annotation_id);
    if (seen === null || labelClass === undefined) return { status: 404, json: { code: "ANNOTATION_NOT_FOUND", message: path } };
    const started: Wire["TrackOut"] = {
      id: `track-${world.tracks.length + 1}`,
      source_id: world.sourceId,
      label_class: labelClass,
      external_id: null,
      observations: [seen],
    };
    world.tracks.push(started);
    return { status: 201, json: started };
  }
  const observe = new RegExp(`^/jobs/${JOB}/tracks/([^/]+)/observations$`).exec(path);
  if (observe !== null && method === "POST") {
    if (world.refuseObserve !== undefined) return { status: 409, json: world.refuseObserve };
    const body = JSON.parse(posted ?? "{}") as Wire["ObservationCreate"];
    const track = world.tracks.find((one) => one.id === observe[1]);
    const seen = observationAt(world, body.occurrence_id, body.annotation_id);
    if (track === undefined || seen === null) return { status: 404, json: { code: "TRACK_NOT_FOUND", message: path } };
    track.observations = [...track.observations, seen].sort((a, b) => a.position - b.position);
    return { status: 201, json: track };
  }
  if (world.propagation !== undefined) {
    const answered = propagationRoute(world.propagation, method, path, posted, labels);
    if (answered !== null) return answered;
  }
  const run = world.run;
  if (run !== undefined) {
    if (path === "/inference/connections" && method === "GET") {
      return { json: { items: [READY_DETECTOR], total: 1 } satisfies Wire["ConnectionPage"] };
    }
    if (path === `/jobs/${JOB}/track-proposals` && method === "POST") {
      return { status: 202, json: runJob(run), headers: { Location: `/background-jobs/${TRACK_RUN_ID}` } };
    }
    if (path === `/background-jobs/${TRACK_RUN_ID}` && method === "GET") return { json: runJob(run) };
    if (path === `/background-jobs/${TRACK_RUN_ID}/cancel` && method === "POST") {
      if (run.state === "queued" || run.state === "running") run.cancelRequested = true;
      return { json: runJob(run) };
    }
    if (path === `/jobs/${JOB}/track-proposals/${TRACK_RUN_ID}` && method === "GET") {
      return run.state === "succeeded"
        ? { json: run.proposals }
        : { status: 409, json: { code: "TRACK_PROPOSALS_NOT_READY", message: path } };
    }
    if (path === `/jobs/${JOB}/track-proposals/accept` && method === "POST") {
      if (world.refuse?.accept !== undefined) return { status: 409, json: world.refuse.accept };
      const body = JSON.parse(posted ?? "{}") as Wire["TrackProposalAcceptRequest"];
      const stored = body.tracks.map((one): Wire["TrackOut"] => ({
        id: one.id,
        source_id: world.sourceId,
        label_class: one.label_class,
        external_id: null,
        observations: one.frames.map((frame) => ({
          occurrence_id: frame.occurrence_id,
          position: frame.position,
          timestamp: world.occurrences.find((seen) => seen.id === frame.occurrence_id)?.timestamp ?? null,
          asset_id: frame.asset_id,
          annotation_id: frame.annotation_id,
        })),
      }));
      world.tracks.push(...stored);
      const boxes = stored.reduce((total, one) => total + one.observations.length, 0);
      return { json: { tracks: stored, annotations_written: boxes, already_accepted: 0 } satisfies Wire["TrackProposalAcceptanceOut"] };
    }
  }
  const split = new RegExp(`^/jobs/${JOB}/tracks/([^/]+)/split$`).exec(path);
  if (split !== null && method === "POST") {
    if (world.refuse?.split !== undefined) return { status: 409, json: world.refuse.split };
    const body = JSON.parse(posted ?? "{}") as Wire["TrackSplit"];
    const track = world.tracks.find((one) => one.id === split[1]);
    const at = world.occurrences.find((one) => one.id === body.occurrence_id);
    if (track === undefined || at === undefined) return { status: 404, json: { code: "TRACK_NOT_FOUND", message: path } };
    const later = track.observations.filter((one) => one.position >= at.position);
    track.observations = track.observations.filter((one) => one.position < at.position);
    const created: Wire["TrackOut"] = { ...track, id: `track-${world.tracks.length + 1}`, external_id: null, observations: later };
    world.tracks.push(created);
    return { json: { kept: track, created } satisfies Wire["TrackSplitOut"] };
  }
  const merge = new RegExp(`^/jobs/${JOB}/tracks/([^/]+)/merge$`).exec(path);
  if (merge !== null && method === "POST") {
    if (world.refuse?.merge !== undefined) return { status: 409, json: world.refuse.merge };
    const body = JSON.parse(posted ?? "{}") as Wire["TrackMerge"];
    const track = world.tracks.find((one) => one.id === merge[1]);
    const absorbed = world.tracks.find((one) => one.id === body.track_id);
    if (track === undefined || absorbed === undefined) return { status: 404, json: { code: "TRACK_NOT_FOUND", message: path } };
    track.observations = [...track.observations, ...absorbed.observations].sort((a, b) => a.position - b.position);
    world.tracks = world.tracks.filter((one) => one.id !== absorbed.id);
    return { json: track };
  }
  const unobserve = new RegExp(`^/jobs/${JOB}/tracks/([^/]+)/observations/([^/]+)$`).exec(path);
  if (unobserve !== null && method === "DELETE") {
    const track = world.tracks.find((one) => one.id === unobserve[1]);
    if (track === undefined) return { status: 404, json: { code: "TRACK_NOT_FOUND", message: path } };
    track.observations = track.observations.filter((one) => one.occurrence_id !== unobserve[2]);
    return { status: 204, body: "" };
  }
  return null;
}

function sequenceJob(id: string, type: string, run: Wire["SequenceRunOut"]): Wire["BackgroundJobOut"] {
  return {
    id,
    type,
    state: run.state,
    processed: run.done ?? 0,
    total: run.total,
    attempt: 1,
    cancel_requested: false,
    created_at: "2026-12-07T00:00:00Z",
    started_at: run.state === "queued" ? null : "2026-12-07T00:00:01Z",
    finished_at: run.state === "queued" || run.state === "running" ? null : "2026-12-07T00:00:05Z",
    error: null,
    error_code: null,
    failures: [],
    result: {},
  };
}

/** The propagation routes, against `world`; null for a path that is not one of them. */
function propagationRoute(
  world: PropagationWorld,
  method: string,
  path: string,
  posted: string | null,
  labels: Wire["AnnotationOut"][],
): Fulfilment | null {
  const base = `/jobs/${JOB}/sequence-proposals`;
  if (path === "/inference/connections" && method === "GET") {
    return { json: { items: [READY_SAM2], total: 1 } satisfies Wire["ConnectionPage"] };
  }
  if (path === base && method === "POST") {
    world.launched = true;
    return { status: 202, json: sequenceJob(PROPAGATION_RUN_ID, "annotation.sequence_proposal", { ...world.run, state: "queued" }) };
  }
  if (path === `${base}/${PROPAGATION_RUN_ID}` && method === "GET") return { json: world.run };
  if (path === `${base}/${PROPAGATION_REFRESH_ID}` && method === "GET") return { json: world.refresh };
  if (path === `${base}/refresh` && method === "POST") {
    world.refreshLaunched = true;
    return { status: 202, json: sequenceJob(PROPAGATION_REFRESH_ID, "annotation.sequence_refresh", { ...world.refresh, state: "queued" }) };
  }
  if (path === `/background-jobs/${PROPAGATION_REFRESH_ID}/cancel` && method === "POST") {
    world.refresh = { ...world.refresh, state: "cancelled", outcome: "cancelled" };
    return { json: { ...sequenceJob(PROPAGATION_REFRESH_ID, "annotation.sequence_refresh", world.refresh), cancel_requested: true } };
  }
  if (path === "/background-jobs" && method === "GET") {
    const items = [
      ...(world.launched === true ? [sequenceJob(PROPAGATION_RUN_ID, "annotation.sequence_proposal", world.run)] : []),
      ...(world.refreshLaunched === true ? [sequenceJob(PROPAGATION_REFRESH_ID, "annotation.sequence_refresh", world.refresh)] : []),
    ];
    return { json: { items, total: items.length } satisfies Wire["BackgroundJobPage"] };
  }
  if (path === `${base}/review` && method === "POST") {
    const body = JSON.parse(posted ?? "{}") as Wire["SequenceReviewRequest"];
    const states = body.proposals.map((proposal): Wire["SequenceProposalStateOut"] => {
      const reasons = world.stale.get(proposal.id) ?? [];
      const status: Wire["ProposalStatus"] = labels.some((one) => one.id === proposal.id)
        ? "accepted"
        : reasons.length > 0
          ? "stale"
          : (body.rejected ?? []).includes(proposal.id)
            ? "rejected"
            : "pending";
      return { proposal, status, reasons: status === "stale" ? reasons : [] };
    });
    return { json: { proposals: states } satisfies Wire["SequenceReviewOut"] };
  }
  if (path === `${base}/accept` && method === "POST") {
    const body = JSON.parse(posted ?? "{}") as Wire["SequenceAcceptRequest"];
    const fresh = body.proposals.filter((one) => !labels.some((row) => row.id === one.id));
    const written = fresh.map(
      (one): Wire["AnnotationOut"] => ({
        id: one.id,
        asset_id: one.asset_id,
        label_class: body.origin.label_class,
        schema_version: body.origin.schema_version,
        geometry: one.geometry,
        attributes: one.attributes ?? {},
        provenance: "model",
        model_ref: body.origin.model_ref,
        confidence: one.confidence,
        job_id: JOB,
        inference: null,
      }),
    );
    labels.push(...written);
    return { json: { written, already_accepted: body.proposals.length - fresh.length } satisfies Wire["ProposalAcceptanceOut"] };
  }
  return null;
}

export async function openJob(
  page: Page,
  sent: Request[],
  progress?: Map<string, Wire["AssetProgress"]>,
  lifecycle?: Lifecycle,
  size?: SchemaSize,
  seeded?: readonly Wire["AnnotationOut"][],
  suggestible?: boolean,
  calibrations?: Readonly<Record<string, Wire["CalibrationOut"]>>,
  tracks?: TrackWorld,
): Promise<void> {
  await serveApi(page, sent, progress, lifecycle, size, seeded, suggestible, calibrations, tracks);
  await page.goto(`/jobs/${JOB}`);
  await page.getByTestId("token-input").fill("a-token");
  await page.getByTestId("token-submit").click();
  await expect(page.getByTestId("annotation-page")).toBeVisible();
}

/** A text detector and a box-prompted outline model, and what they propose for the polygon class `lane`. */
export async function serveDetectAndOutline(
  page: Page,
  accepted: unknown[],
): Promise<{ readonly asked: unknown[]; readonly stored: Wire["AnnotationOut"][] }> {
  const detector = {
    ...READY_SAM,
    id: "77777777-7777-4777-8777-777777777777",
    name: "grounding dino",
    model_id: "IDEA-Research/grounding-dino-tiny",
    capabilities: ["text_detect"],
    produces: ["bbox"],
    offers: offersFor(["text_detect"], ["bbox"]),
  } satisfies Wire["ConnectionOut"];
  const outliner = {
    ...READY_SAM,
    id: "99999999-9999-4999-8999-999999999999",
    name: "sam 2.1",
    model_id: "facebook/sam2.1-hiera-large",
    capabilities: ["box_suggest"],
    produces: ["polygon"],
    offers: offersFor(["box_suggest"], ["polygon"]),
  } satisfies Wire["ConnectionOut"];
  await page.route("**/inference/connections", async (route) =>
    route.fulfill({ json: { items: [READY_SAM, detector, outliner], total: 3 } satisfies Wire["ConnectionPage"] }),
  );
  const asked: unknown[] = [];
  const stored: Wire["AnnotationOut"][] = [];
  const ids = ["a0000000-0000-4000-8000-000000000001", "a0000000-0000-4000-8000-000000000002", "a0000000-0000-4000-8000-000000000003"];
  const proposals = ids.map((id, at) => ({
    id,
    task: "segment",
    label_class: "lane",
    label: "lane",
    geometry: {
      type: "polygon" as const,
      points: [
        [60 + at * 150, 120],
        [190 + at * 150, 120],
        [190 + at * 150, 240],
        [60 + at * 150, 240],
      ],
    },
    confidence: 0.92 - at * 0.1,
    mask_confidence: 0.96 - at * 0.1,
  }));
  const origin = {
    job_id: JOB,
    asset_id: "asset-1",
    connection_id: outliner.id,
    content_hash: "abcdef0".padEnd(64, "0"),
    model_id: outliner.model_id,
    model_ref: `${outliner.model_id}@main`,
    model_revision: "main",
    prompt: "box_suggest",
    runtime: "sam",
    schema_version: 3,
    task: "segment",
    components: [],
  };
  await page.route("**/assets/*/proposals", async (route) => {
    asked.push(route.request().postDataJSON());
    await route.fulfill({
      json: {
        origin,
        plan: {
          asked_classes: ["lane"],
          schema_pinned: true,
          class_geometries: [{ name: "lane", geometries: ["polygon"] }],
          excluded_classes: [],
          produces: ["polygon"],
          prompt: "text_detect",
          schema_version: 3,
          tasks: ["segment"],
        },
        proposals,
        instances_unsegmented: 0,
        regions_already_tagged: 0,
        regions_discarded: 0,
        regions_out_of_bounds: 0,
      } as never,
    });
  });
  await page.route("**/assets/*/proposals/accept", async (route) => {
    const body = route.request().postDataJSON() as { proposals: (typeof proposals)[number][] };
    accepted.push(body);
    stored.push(
      ...body.proposals.map(
        (one) =>
          ({
            id: crypto.randomUUID(),
            asset_id: "asset-1",
            label_class: one.label_class,
            schema_version: 3,
            geometry: one.geometry,
            attributes: {},
            provenance: "model",
            model_ref: origin.model_ref,
            confidence: one.confidence,
            job_id: JOB,
            inference: {
              model_id: origin.model_id,
              model_revision: "main",
              task: "segment",
              prompt: "box_suggest",
              runtime: "sam",
              components: [],
            },
          }) as never,
      ),
    );
    await route.fulfill({ json: { already_accepted: 0, written: stored } as never });
  });
  await page.route("**/assets/asset-1/annotations", async (route) =>
    route.request().method() === "GET"
      ? route.fulfill({ json: { items: stored, total: stored.length } as never })
      : route.fallback(),
  );
  return { asked, stored };
}

/**
 * The automatic proposal review on the annotation page, against a stubbed API:
 * the ask, filters, selection, rejection, acceptance, its refusals, and late
 * answers after the asset moved.
 */

import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { encodeMask } from "@visionset/annotator";
import { TooltipProvider } from "@robomous/ui-core";

import { AnnotationPage } from "./AnnotationPage";
import { clearPrefs } from "../data/prefs";
import { harnessQueryClient, renderWithData } from "../testing/dataHarness";
import { inferenceKeys } from "../data/inferenceQueries";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { assetActions, batchActions, jobActions } from "../testing/wire.fixtures.js";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const BATCH = "22222222-2222-4222-8222-222222222222";
const JOB = "33333333-3333-4333-8333-333333333333";
const ASSET = "44444444-4444-4444-8444-444444444444";
const ASSET_TWO = "55555555-5555-4555-8555-555555555555";
const DETECTOR = "77777777-7777-4777-8777-777777777777";
const OTHER = "88888888-8888-4888-8888-888888888888";
const POSER = "99999999-9999-4999-8999-999999999999";

const SCHEMA = {
  project_id: PROJECT,
  version: 1,
  description: null,
  created_at: null,
  provenance: "curated",
  classes: [
    { name: "vehicle", geometries: ["bbox"], color: "#3355ff", attributes: [] },
    { name: "crate", geometries: ["obb"], color: null, attributes: [] },
    { name: "lane-area", geometries: ["polygon"], color: null, attributes: [] },
    { name: "road", geometries: ["mask"], color: null, attributes: [] },
    { name: "lane", geometries: ["polyline"], color: null, attributes: [] },
    { name: "person", geometries: ["keypoints"], color: null, attributes: [], keypoints: { names: ["head", "hip"], skeleton: [[0, 1]] } },
    { name: "night", geometries: ["classification_tag"], color: null, attributes: [] },
  ],
};

const OFFERS = [
  { task: "detect", prompt: "text_detect", produces: ["bbox"], modality: "image" },
  { task: "obb", prompt: "text_detect", produces: ["obb"], modality: "image" },
  { task: "segment", prompt: "text_detect", produces: ["polygon", "mask"], modality: "image" },
  { task: "classify", prompt: "text_detect", produces: ["classification_tag"], modality: "image" },
];

function connection(id: string, name: string, revision = "main", offers: readonly Record<string, unknown>[] = OFFERS): Record<string, unknown> {
  return {
    id,
    name,
    connection_type: "local",
    model_id: `org/${name}`,
    model_revision: revision,
    device: "cuda",
    precision: "fp16",
    endpoint_url: null,
    provider_id: "transformers",
    credential_env: null,
    origin: "huggingface",
    setup_state: "ready",
    allowed_actions: [],
    capabilities: ["text_detect"],
    produces: ["bbox", "obb", "polygon", "mask", "classification_tag"],
    offers,
    download: null,
    integrity_check: null,
    weights_cache: null,
    created_at: "2026-08-08T00:00:00Z",
    updated_at: "2026-08-08T00:00:00Z",
  };
}

function maskCounts() {
  const width = 16;
  const height = 16;
  const data = new Uint8Array(width * height);
  for (let y = 4; y < 10; y += 1) for (let x = 4; x < 10; x += 1) data[y * width + x] = 1;
  return encodeMask({ width, height, mask: data });
}

const id = (n: number): string => `a0000000-0000-4000-8000-00000000000${n}`;

/** One proposal of every reviewable kind, contract-valid. */
function mixedProposals(): Record<string, unknown>[] {
  return [
    { id: id(1), task: "detect", label_class: "vehicle", label: "car", confidence: 0.95, geometry: { type: "bbox", x: 10, y: 10, width: 40, height: 30 } },
    { id: id(2), task: "obb", label_class: "crate", label: "crate", confidence: 0.85, geometry: { type: "obb", cx: 200, cy: 100, width: 40, height: 20, angle: 0.3 } },
    { id: id(3), task: "segment", label_class: "lane-area", label: "area", confidence: 0.75, geometry: { type: "polygon", points: [[300, 300], [360, 300], [360, 360]] } },
    { id: id(4), task: "segment", label_class: "road", label: "road", confidence: 0.65, geometry: maskCounts() },
    { id: id(5), task: "detect", label_class: "lane", label: "lane", confidence: 0.55, geometry: { type: "polyline", points: [[0, 400], [100, 420], [200, 450]] } },
    { id: id(6), task: "pose", label_class: "person", label: "person", confidence: 0.45, geometry: { type: "keypoints", points: [[500, 100], [500, 200]], visibility: [2, 1] } },
    { id: id(7), task: "classify", label_class: "night", label: "night", confidence: 0.35, geometry: { type: "classification_tag" } },
  ];
}

function proposalSet(assetId: string, components: unknown[] = []): Record<string, unknown> {
  return {
    origin: {
      job_id: JOB,
      asset_id: assetId,
      content_hash: "abcdef0".padEnd(64, "0"),
      schema_version: 1,
      connection_id: DETECTOR,
      model_id: "org/detector",
      model_revision: "main",
      model_ref: "org/detector@main",
      prompt: "text_detect",
      task: null,
      runtime: "transformers",
      components,
    },
    plan: {
      schema_version: 1,
      asked_classes: ["vehicle"],
      schema_pinned: true,
      produces: ["bbox"],
      excluded_classes: [],
      prompt: "text_detect",
      tasks: ["detect"],
      class_geometries: [],
    },
    proposals: mixedProposals(),
    regions_discarded: 0,
    regions_out_of_bounds: 0,
    already_labeled: [],
    regions_already_tagged: 0,
    instances_unsegmented: 0,
  };
}

interface Sent {
  readonly method: string;
  readonly path: string;
  readonly body: string;
}

const sent: Sent[] = [];
let stored: Record<string, unknown>[] = [];
let connections: Record<string, unknown>[] = [];
let answerOf: (assetId: string) => Record<string, unknown> = (assetId) => proposalSet(assetId);
let acceptRefusal: { status: number; code: string } | null = null;
let hold: { wait: Promise<void>; release: () => void } | null = null;
let assetProgress: "unannotated" | "accepted" = "unannotated";
/** Holds or refuses the annotation save, while set. */
let saving: (() => Promise<Response>) | null = null;

function held(): { release: () => void } {
  let release = (): void => {};
  const wait = new Promise<void>((resolve) => {
    release = resolve;
  });
  hold = { wait, release };
  return { release };
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

function assetRow(assetId: string, hash: string): Record<string, unknown> {
  return {
    id: assetId,
    project_id: PROJECT,
    modality: "image",
    point_cloud: null,
    group_label: null,
    has_depth: false,
    content_hash: hash.padEnd(64, "0"),
    width: 640,
    height: 480,
    format: "png",
    thumbnail_hash: null,
    frame_index: null,
    frame_timestamp: null,
    source_id: null,
    ingested_at: null,
    job_id: JOB,
    progress: assetProgress,
    allowed_actions: assetActions(assetProgress, { batchState: "in_annotation" }),
    annotation_count: 0,
    min_confidence: null,
    model_count: 0,
    unscored_model_count: 0,
    classes: [],
    model_classes: [],
    bulk_confirmed: false,
    withheld_actions: [],
    observed: [],
  };
}

function read(path: string): unknown {
  if (path === "/inference/connections") return { items: connections, total: connections.length };
  if (path === "/inference/providers") return { items: [], total: 0 };
  if (path === `/jobs/${JOB}`) {
    return { id: JOB, batch_id: BATCH, state: "in_progress", asset_count: 2, allowed_actions: jobActions("in_progress", { settled: false }), assignee: null, pre_label_run: null };
  }
  if (path === `/batches/${BATCH}`) {
    return {
      id: BATCH,
      project_id: PROJECT,
      name: "drive-01",
      state: "in_annotation",
      schema_version: 1,
      asset_count: 2,
      allowed_actions: batchActions("in_annotation", { settled: false }),
      modalities: ["image"],
      promoted_asset_count: 0,
      parent_batch_id: null,
      pre_label_run: null,
      progress: { unannotated: 2, pre_labeled: 0, annotated: 0, skipped: 0, review_pending: 0, accepted: 0, total: 2 },
    };
  }
  if (path.endsWith("/schema/versions/1") || path.endsWith("/schema")) return SCHEMA;
  if (path.endsWith("/assets")) return { items: [assetRow(ASSET, "abcdef0"), assetRow(ASSET_TWO, "1234560")], total: 2 };
  if (path.endsWith("/annotations")) {
    const items = stored.filter((one) => path.includes(`/assets/${String(one["asset_id"])}/`));
    return { items, total: items.length };
  }
  return { items: [], total: 0 };
}

beforeEach(() => {
  sent.length = 0;
  stored = [];
  clearPrefs();
  connections = [connection(DETECTOR, "detector")];
  answerOf = (assetId) => proposalSet(assetId);
  acceptRefusal = null;
  hold = null;
  assetProgress = "unannotated";
  saving = null;
  vi.stubGlobal("matchMedia", (query: string) => ({ media: query, matches: true, addEventListener: () => {}, removeEventListener: () => {} }));
  stubResizeObserver();
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    if (request.method === "GET") return json(read(path));
    const body = await request.clone().text();
    sent.push({ method: request.method, path, body: body === "" ? decodeURIComponent(new URL(request.url).search) : body });
    const asked = /^\/jobs\/[^/]+\/assets\/([^/]+)\/proposals$/.exec(path);
    if (asked !== null) {
      if (hold !== null) await hold.wait;
      return json(answerOf(asked[1]!));
    }
    if (path.endsWith("/proposals/accept")) {
      if (acceptRefusal !== null) return json({ code: acceptRefusal.code, message: "refused" }, acceptRefusal.status);
      const { proposals: kept } = JSON.parse(body) as { proposals: Record<string, unknown>[] };
      const written = kept.map((one) => ({
        id: crypto.randomUUID(),
        asset_id: ASSET,
        label_class: one["label_class"],
        schema_version: 1,
        geometry: one["geometry"],
        attributes: {},
        provenance: "model",
        model_ref: "org/detector@main",
        confidence: one["confidence"],
        job_id: JOB,
        inference: { model_id: "org/detector", model_revision: "main", task: one["task"], prompt: "text_detect", runtime: "transformers", components: [] },
      }));
      stored = [...stored, ...written];
      return json({ already_accepted: 0, written });
    }
    if (saving !== null && path.endsWith("/annotations")) return saving();
    if (request.method === "DELETE") {
      const gone = new Set(new URL(request.url).searchParams.getAll("id"));
      stored = stored.filter((row) => !gone.has(row["id"] as string));
      return new Response(null, { status: 204 });
    }
    return json({});
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
  globalThis.sessionStorage.clear();
});

async function openPage(): Promise<void> {
  renderWithData(
    <TooltipProvider>
      <AnnotationPage jobId={JOB} />
    </TooltipProvider>,
  );
  await screen.findByTestId("annotation-page");
}

async function propose(): Promise<void> {
  await userEvent.click(await screen.findByTestId("proposal-open"));
  await userEvent.click(await screen.findByTestId("proposal-run"));
}

const asks = (): Sent[] => sent.filter((one) => one.path.endsWith("/proposals"));
const accepts = (): Sent[] => sent.filter((one) => one.path.endsWith("/proposals/accept"));
const rows = (): HTMLElement[] => screen.queryAllByTestId("proposal-row");

describe("asking", () => {
  it("asks the chosen model with the schema classes its offers can draw, and lists every kind", async () => {
    await openPage();
    await propose();
    await waitFor(() => expect(rows()).toHaveLength(7));
    expect(JSON.parse(asks()[0]!.body)).toEqual({
      connection_id: DETECTOR,
      task: "detect",
      class_geometries: { vehicle: ["bbox"] },
    });
    expect(rows().map((row) => row.getAttribute("data-proposal-id"))).toEqual([1, 2, 3, 4, 5, 6, 7].map(id));
    const painted = document.querySelectorAll('[data-testid="proposal-candidate"]');
    expect([...painted].map((one) => one.getAttribute("data-geometry"))).toEqual([
      "bbox",
      "obb",
      "polygon",
      "mask",
      "polyline",
      "keypoints",
    ]);
    expect(screen.getByTestId("proposal-kind").textContent).toBe("Automatic");
    expect(screen.getByTestId("proposal-model-exact").textContent).toContain("org/detector @ main");
  });

  it("asks before the first proposal through a model over HTTP, and sends nothing when declined", async () => {
    connections = [{ ...connection(DETECTOR, "detector"), connection_type: "http", endpoint_url: "https://models.example.com/v1" }];
    await openPage();
    await propose();
    expect((await screen.findByTestId("remote-consent")).textContent).toContain("detector, at models.example.com");
    await userEvent.click(screen.getByTestId("remote-consent-decline"));
    expect(asks()).toHaveLength(0);
    await userEvent.click(screen.getByTestId("proposal-run"));
    await userEvent.click(await screen.findByTestId("remote-consent-agree"));
    await waitFor(() => expect(asks()).toHaveLength(1));
    expect(JSON.parse(asks()[0]!.body)).toMatchObject({ connection_id: DETECTOR, task: "detect" });
  });

  it("offers a task choice when the model answers several, and asks under the one chosen", async () => {
    await openPage();
    await userEvent.click(await screen.findByTestId("proposal-open"));
    await userEvent.click(await screen.findByTestId("proposal-task"));
    await userEvent.click(screen.getByRole("option", { name: "segment" }));
    await userEvent.click(screen.getByTestId("proposal-run"));
    await waitFor(() => expect(asks()).toHaveLength(1));
    expect(JSON.parse(asks()[0]!.body)).toMatchObject({ task: "segment", class_geometries: { "lane-area": ["polygon"], road: ["mask"] } });
  });

  it("names a composite pipeline and its stages in run order, the last the author", async () => {
    answerOf = (assetId) =>
      proposalSet(assetId, [
        { connection_id: DETECTOR, component: { role: "detector", model_id: "org/detector", model_revision: "main", runtime: "transformers", task: "detect", prompt: "text_detect", parameters: {} } },
        { connection_id: OTHER, component: { role: "segmenter", model_id: "org/sam", model_revision: "r2", runtime: "sam", task: "segment", prompt: "box_suggest", parameters: {} } },
      ]);
    await openPage();
    await propose();
    await screen.findByTestId("proposal-stages");
    expect(screen.getByTestId("proposal-kind").textContent).toBe("Composite pipeline");
    const stages = within(screen.getByTestId("proposal-stages")).getAllByRole("listitem");
    expect(stages.map((one) => one.textContent)).toEqual([
      "1. detector: org/detector @ main · transformers · detect",
      "2. segmenter: org/sam @ r2 · sam · segment · author",
    ]);
  });

  it("renders a refused ask as prose and never falls back to another model", async () => {
    connections = [connection(DETECTOR, "detector"), connection(OTHER, "other")];
    vi.stubGlobal("fetch", async (request: Request) => {
      const path = new URL(request.url).pathname;
      if (request.method === "GET") return json(read(path));
      sent.push({ method: request.method, path, body: await request.clone().text() });
      return json({ code: "CONNECTION_NOT_READY", message: "The model is not set up." }, 409);
    });
    await openPage();
    await propose();
    expect((await screen.findByTestId("proposal-refusal")).textContent).not.toBe("");
    expect(asks().map((one) => JSON.parse(one.body).connection_id)).toEqual([DETECTOR]);
  });
});

describe("reviewing and accepting", () => {
  it("filters, selects a subset, rejects one, and sends only the selected and kept", async () => {
    await openPage();
    await propose();
    await waitFor(() => expect(rows()).toHaveLength(7));

    await userEvent.click(screen.getByTestId("proposal-check-" + id(1)));
    await userEvent.click(screen.getByTestId("proposal-check-" + id(3)));
    await userEvent.click(screen.getByTestId("proposal-check-" + id(5)));
    await userEvent.click(screen.getByTestId("proposal-reject-" + id(5)));
    await userEvent.click(screen.getByTestId("proposal-reject-" + id(2)));
    expect(rows()).toHaveLength(5);
    expect(screen.getByTestId("proposal-counts").textContent).toBe("5 shown · 2 selected · 2 rejected");

    await userEvent.click(screen.getByTestId("proposal-class-vehicle"));
    expect(rows().map((row) => row.getAttribute("data-proposal-id"))).not.toContain(id(1));
    expect(screen.getByTestId("proposal-accept-selected").textContent).toBe("Accept selected (1)");
    await userEvent.click(screen.getByTestId("proposal-class-vehicle"));

    await userEvent.click(screen.getByTestId("proposal-accept-selected"));
    await waitFor(() => expect(accepts()).toHaveLength(1));
    const body = JSON.parse(accepts()[0]!.body) as { intent: string; proposals: { id: string }[]; origin: { asset_id: string } };
    expect(body.intent).toBe("reviewed");
    expect(body.origin.asset_id).toBe(ASSET);
    expect(body.proposals.map((one) => one.id)).toEqual([id(1), id(3)]);
    await waitFor(() => expect(screen.getByTestId("object-count").textContent).toBe("2"));
    expect(rows()).toHaveLength(3);

    await userEvent.click(screen.getByTestId("tool-undo"));
    expect(screen.getByTestId("object-count").textContent).toBe("0");
  });

  it("accepts every proposal shown, and a mask and a pose land in their own layers", async () => {
    await openPage();
    await propose();
    await waitFor(() => expect(rows()).toHaveLength(7));
    await userEvent.click(screen.getByTestId("proposal-reject-" + id(7)));
    expect(screen.getByTestId("proposal-accept-shown").textContent).toBe("Accept all shown (6)");
    await userEvent.click(screen.getByTestId("proposal-accept-shown"));
    await waitFor(() => expect(accepts()).toHaveLength(1));
    const body = JSON.parse(accepts()[0]!.body) as { proposals: { id: string; geometry: unknown }[] };
    expect(body.proposals.map((one) => one.id)).toEqual([1, 2, 3, 4, 5, 6].map(id));
    await waitFor(() => expect(screen.queryByTestId("proposal-list")).toBeNull());
    expect(await screen.findByTestId("mask-section")).toBeTruthy();
    // Every geometry is sent and stored in the asset's own pixels, unscaled.
    const offered = new Map(mixedProposals().map((one) => [one["id"], one["geometry"]]));
    for (const one of body.proposals) expect(one.geometry).toEqual(offered.get(one.id));
    expect(stored.find((row) => (row["geometry"] as { type: string }).type === "bbox")?.["geometry"]).toEqual({ type: "bbox", x: 10, y: 10, width: 40, height: 30 });
  });

  it("the next save does not create the accepted rows again, and undoing one deletes it through the save", async () => {
    await openPage();
    await propose();
    await waitFor(() => expect(rows()).toHaveLength(7));
    await userEvent.click(screen.getByTestId("proposal-check-" + id(1)));
    await userEvent.click(screen.getByTestId("proposal-accept-selected"));
    await waitFor(() => expect(screen.getByTestId("object-count").textContent).toBe("1"));
    const storedId = stored[0]!["id"] as string;
    const writes = (): Sent[] => sent.filter((one) => one.path.endsWith("/annotations"));

    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("{Control>}s{/Control}");
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(writes()).toHaveLength(0);

    await userEvent.click(screen.getByTestId("tool-undo"));
    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("{Control>}s{/Control}");
    await waitFor(() => expect(writes().length).toBeGreaterThan(0));
    expect(writes().map((one) => one.method)).toEqual(["DELETE"]);
    expect(writes()[0]!.body).toContain(storedId);

    await userEvent.click(screen.getByTestId("tool-redo"));
    screen.getByTestId("annotator-root").focus();
    await userEvent.keyboard("{Control>}s{/Control}");
    await waitFor(() => expect(writes().map((one) => one.method)).toEqual(["DELETE", "POST"]));
    const [created] = JSON.parse(writes()[1]!.body) as Record<string, unknown>[];
    expect(created?.["suggested_by"]).toEqual({ connection_id: DETECTOR, prompt: "text_detect", task: "detect" });
  });

  it("offers no proposal run on a frame whose labels are protected", async () => {
    assetProgress = "accepted";
    await openPage();
    expect(screen.queryByTestId("proposal-run")).toBeNull();
    expect(asks()).toHaveLength(0);
    expect(accepts()).toHaveLength(0);
  });

  it("a stale acceptance keeps the candidates and says to propose again", async () => {
    acceptRefusal = { status: 409, code: "PROPOSAL_STALE" };
    await openPage();
    await propose();
    await waitFor(() => expect(rows()).toHaveLength(7));
    await userEvent.click(screen.getByTestId("proposal-check-" + id(1)));
    await userEvent.click(screen.getByTestId("proposal-accept-selected"));
    const refusal = await screen.findByTestId("proposal-accept-refusal");
    expect(refusal.textContent).toContain("changed since these were proposed");
    expect(rows()).toHaveLength(7);
    expect(screen.getByTestId("proposal-again")).toBeTruthy();
  });

  it("drives the list from the keyboard", async () => {
    await openPage();
    await propose();
    await waitFor(() => expect(rows()).toHaveLength(7));
    screen.getByTestId("proposal-list").focus();
    await userEvent.keyboard("j");
    await userEvent.keyboard(" ");
    await userEvent.keyboard("j");
    await userEvent.keyboard("x");
    expect(rows()).toHaveLength(6);
    await userEvent.keyboard("{Control>}a{/Control}");
    expect(accepts()).toHaveLength(0);
    await userEvent.keyboard("a");
    await waitFor(() => expect(accepts()).toHaveLength(1));
    expect((JSON.parse(accepts()[0]!.body) as { proposals: { id: string }[] }).proposals.map((one) => one.id)).toEqual([id(2)]);
    screen.getByTestId("proposal-list").focus();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByTestId("proposal-list")).toBeNull();
    expect(accepts()).toHaveLength(1);
  });
});

describe("proposals already labeled", () => {
  const labeled = (...numbers: number[]): void => {
    answerOf = (assetId) => ({ ...proposalSet(assetId), already_labeled: numbers.map(id) });
  };
  const sentIds = (): string[] =>
    (JSON.parse(accepts()[0]!.body) as { proposals: { id: string }[] }).proposals.map((one) => one.id);

  it("says how many, and leaves them out of All, Invert and Accept all shown", async () => {
    labeled(1, 3);
    await openPage();
    await propose();
    await waitFor(() => expect(rows()).toHaveLength(7));
    expect(screen.getByTestId("proposal-already-labeled").textContent).toContain("2 proposals match labels already on this frame");
    expect(rows().filter((row) => row.textContent.includes("Already labeled")).map((row) => row.getAttribute("data-proposal-id"))).toEqual([1, 3].map(id));

    fireEvent.click(screen.getByTestId("proposal-select-shown"));
    expect(screen.getByTestId("proposal-accept-selected").textContent).toBe("Accept selected (5)");
    fireEvent.click(screen.getByTestId("proposal-select-none"));
    fireEvent.click(screen.getByTestId("proposal-select-invert"));
    expect(screen.getByTestId("proposal-accept-selected").textContent).toBe("Accept selected (5)");

    expect(screen.getByTestId("proposal-accept-shown").textContent).toBe("Accept all shown (5)");
    fireEvent.click(screen.getByTestId("proposal-accept-shown"));
    await waitFor(() => expect(accepts()).toHaveLength(1));
    expect(sentIds()).toEqual([2, 4, 5, 6, 7].map(id));
  });

  it("with nothing new, offers no bulk acceptance and still sends one selected by hand", async () => {
    labeled(1, 2, 3, 4, 5, 6, 7);
    await openPage();
    await propose();
    await waitFor(() => expect(rows()).toHaveLength(7));
    expect(screen.getByTestId("proposal-already-labeled").textContent).toContain("Every proposal shown matches a label");
    expect((screen.getByTestId("proposal-accept-shown") as HTMLButtonElement).disabled).toBe(true);
    fireEvent.keyDown(screen.getByTestId("proposal-list"), { key: "A", shiftKey: true });

    fireEvent.click(screen.getByTestId("proposal-check-" + id(1)));
    fireEvent.click(screen.getByTestId("proposal-accept-selected"));
    await waitFor(() => expect(accepts()).toHaveLength(1));
    expect(sentIds()).toEqual([id(1)]);
  });
});

/** Leaves the page with an edit no save has stored: an accepted label, undone. */
async function editUnsaved(): Promise<void> {
  await openPage();
  await propose();
  await waitFor(() => expect(rows()).toHaveLength(7));
  fireEvent.click(screen.getByTestId("proposal-check-" + id(1)));
  fireEvent.click(screen.getByTestId("proposal-accept-selected"));
  await waitFor(() => expect(screen.getByTestId("object-count").textContent).toBe("1"));
  fireEvent.click(screen.getByTestId("proposal-discard"));
  fireEvent.click(screen.getByTestId("tool-undo"));
  await waitFor(() => expect(screen.getByTestId("object-count").textContent).toBe("0"));
  sent.length = 0;
}

describe("saving before asking", () => {
  it("stores local edits first, then asks", async () => {
    await editUnsaved();
    fireEvent.click(await screen.findByTestId("proposal-run"));
    await waitFor(() => expect(asks()).toHaveLength(1));
    expect(sent.map((one) => one.method)).toEqual(["DELETE", "POST"]);
  });

  it("shows a refused save and does not ask the model", async () => {
    await editUnsaved();
    saving = () => Promise.resolve(json({ code: "STALE_WRITE", message: "refused" }, 409));
    fireEvent.click(await screen.findByTestId("proposal-run"));
    expect((await screen.findByTestId("proposal-refusal")).textContent).not.toBe("");
    expect(asks()).toHaveLength(0);
  });

  it.each(["proposal-cancel", "next-asset"])("asks nothing when %s comes while the save is out", async (control) => {
    await editUnsaved();
    let release = (): void => {};
    const out = new Promise<void>((resolve) => {
      release = resolve;
    });
    saving = async () => {
      await out;
      return new Response(null, { status: 204 });
    };
    fireEvent.click(await screen.findByTestId("proposal-run"));
    await screen.findByTestId("proposal-asking");
    await waitFor(() => expect(sent).toHaveLength(1));
    fireEvent.click(screen.getByTestId(control));
    release();
    await new Promise((resolve) => setTimeout(resolve, 50));
    if (control === "next-asset") await waitFor(() => expect(screen.getByTestId("asset-position").textContent).toContain("2 of 2"));
    expect(asks()).toHaveLength(0);
    expect(rows()).toHaveLength(0);
  });
});

describe("staleness", () => {
  it("a late answer after moving to another asset never appears there, and nothing is written", async () => {
    const latch = held();
    await openPage();
    await propose();
    await waitFor(() => expect(asks()).toHaveLength(1));
    await userEvent.click(screen.getByTestId("next-asset"));
    await waitFor(() => expect(screen.getByTestId("asset-position").textContent).toContain("2 of 2"));
    latch.release();
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(rows()).toHaveLength(0);
    expect(document.querySelectorAll('[data-testid="proposal-candidate"]')).toHaveLength(0);
    expect(accepts()).toHaveLength(0);
  });

  it("an answer held across a model revision change on the same asset is dropped", async () => {
    const queryClient = harnessQueryClient();
    renderWithData(
      <TooltipProvider>
        <AnnotationPage jobId={JOB} />
      </TooltipProvider>,
      { queryClient },
    );
    await screen.findByTestId("annotation-page");
    const latch = held();
    await propose();
    await waitFor(() => expect(asks()).toHaveLength(1));
    connections = [connection(DETECTOR, "detector", "v2")];
    await queryClient.refetchQueries({ queryKey: inferenceKeys.connections() });
    await waitFor(() => expect(screen.queryByTestId("proposal-asking")).toBeNull());
    latch.release();
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(rows()).toHaveLength(0);
    expect(screen.getByTestId("proposal-run")).toBeTruthy();
  });

  it("a model that leaves the list is not swapped for another", async () => {
    const queryClient = harnessQueryClient();
    connections = [connection(DETECTOR, "detector"), connection(OTHER, "other")];
    renderWithData(
      <TooltipProvider>
        <AnnotationPage jobId={JOB} />
      </TooltipProvider>,
      { queryClient },
    );
    await screen.findByTestId("annotation-page");
    await userEvent.click(await screen.findByTestId("proposal-open"));
    await userEvent.click(await screen.findByTestId("proposal-model"));
    await userEvent.click(screen.getByRole("option", { name: "other" }));
    connections = [connection(DETECTOR, "detector")];
    await queryClient.refetchQueries({ queryKey: inferenceKeys.connections() });
    await screen.findByTestId("proposal-withdrawn");
    expect((screen.getByTestId("proposal-run") as HTMLButtonElement).disabled).toBe(true);
  });

  it("a new model revision clears what the old revision proposed", async () => {
    const queryClient = harnessQueryClient();
    renderWithData(
      <TooltipProvider>
        <AnnotationPage jobId={JOB} />
      </TooltipProvider>,
      { queryClient },
    );
    await screen.findByTestId("annotation-page");
    await propose();
    await waitFor(() => expect(rows()).toHaveLength(7));
    connections = [connection(DETECTOR, "detector", "v2")];
    await queryClient.refetchQueries({ queryKey: inferenceKeys.connections() });
    await waitFor(() => expect(rows()).toHaveLength(0));
    expect(document.querySelectorAll('[data-testid="proposal-candidate"]')).toHaveLength(0);
  });

  it("cancelling aborts the request in flight", async () => {
    const latch = held();
    let aborted: AbortSignal | null = null;
    const inner = globalThis.fetch;
    vi.stubGlobal("fetch", async (request: Request) => {
      if (request.method === "POST" && new URL(request.url).pathname.endsWith("/proposals")) aborted = request.signal;
      return inner(request);
    });
    await openPage();
    await propose();
    await screen.findByTestId("proposal-asking");
    await userEvent.click(screen.getByTestId("proposal-cancel"));
    expect(aborted).not.toBeNull();
    expect(aborted!.aborted).toBe(true);
    latch.release();
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(rows()).toHaveLength(0);
  });
});

describe("detector to pose", () => {
  const POSE_OFFERS = [{ task: "pose", prompt: "box_suggest", produces: ["keypoints"], modality: "image" }];

  function poseSet(assetId: string): Record<string, unknown> {
    const base = proposalSet(assetId, [
      { connection_id: DETECTOR, component: { role: "detector", model_id: "org/detector", model_revision: "main", runtime: "transformers", task: "detect", prompt: "text_detect", parameters: {} } },
      { connection_id: POSER, component: { role: "pose_estimator", model_id: "org/rtmpose", model_revision: "r1", runtime: "onnxruntime", task: "pose", prompt: "box_suggest", parameters: {} } },
    ]);
    return {
      ...base,
      plan: {
        ...(base["plan"] as Record<string, unknown>),
        asked_classes: ["person"],
        schema_pinned: true,
        produces: ["keypoints"],
        excluded_classes: [{ name: "hand", reasons: ["incompatible_skeleton"], conflicts_with: [] }],
        tasks: ["pose"],
      },
      proposals: [
        { id: id(1), task: "pose", label_class: "person", label: "person", confidence: 0.9, geometry: { type: "keypoints", points: [[100, 100], [100, 200]] } },
        { id: id(2), task: "pose", label_class: "person", label: "person", confidence: 0.6, geometry: { type: "keypoints", points: [[300, 100], [300, 200]] } },
      ],
    };
  }

  async function choosePoser(): Promise<void> {
    await userEvent.click(await screen.findByTestId("proposal-open"));
    await userEvent.click(await screen.findByTestId("proposal-poser"));
    await userEvent.click(screen.getByRole("option", { name: "rtmpose" }));
  }

  beforeEach(() => {
    connections = [connection(DETECTOR, "detector"), connection(POSER, "rtmpose", "r1", POSE_OFFERS)];
    answerOf = poseSet;
  });

  it("offers no pose step when no pose model is set up", async () => {
    connections = [connection(DETECTOR, "detector")];
    await openPage();
    await userEvent.click(await screen.findByTestId("proposal-open"));
    await screen.findByTestId("proposal-run");
    expect(screen.queryByTestId("proposal-poser")).toBeNull();
  });

  it("asks the detector with the pose model as its second stage, for the keypoints classes, and accepts one person of two into the pose layer", async () => {
    await openPage();
    await choosePoser();
    expect(screen.queryByTestId("proposal-task")).toBeNull();
    expect(screen.queryByTestId("proposal-outliner")).toBeNull();
    expect(screen.getByTestId("proposal-pose-note").textContent).toContain("Runs on the server");
    await userEvent.click(screen.getByTestId("proposal-run"));
    await waitFor(() => expect(rows()).toHaveLength(2));
    expect(JSON.parse(asks()[0]!.body)).toEqual({
      connection_id: DETECTOR,
      pose_connection_id: POSER,
      task: "pose",
      class_geometries: { person: ["keypoints"] },
    });
    expect(screen.getByTestId("proposal-kind").textContent).toBe("Composite pipeline");
    expect(screen.getByTestId("proposal-skeleton-excluded").textContent).toBe("Left out: hand (names other joints than the pose model).");
    await userEvent.click(screen.getByTestId("proposal-check-" + id(2)));
    await userEvent.click(screen.getByTestId("proposal-accept-selected"));
    await waitFor(() => expect(accepts()).toHaveLength(1));
    const body = JSON.parse(accepts()[0]!.body) as { proposals: { id: string }[] };
    expect(body.proposals.map((one) => one.id)).toEqual([id(2)]);
    expect(await screen.findByTestId("pose-row-1")).toBeTruthy();
    expect(screen.queryByTestId("pose-row-2")).toBeNull();
    expect(rows()).toHaveLength(1);
  });

  it.each([
    ["KEYPOINT_SKELETON_MISMATCH", 409, "no keypoints class names these 17 joints in order: nose, left_eye", "nose, left_eye"],
    ["UNSUPPORTED_MEDIA", 422, "asset 1 is a point_cloud, and this reads images only", "reads images only"],
    ["LOCAL_INFERENCE_UNAVAILABLE", 500, 'install it with pip install "visionset[onnx]"', "visionset[onnx]"],
    ["POSE_ANSWER_MISALIGNED", 500, "An internal error occurred.", "cannot be matched to the people the detector found"],
  ])("renders %s as a sentence a person can act on", async (code, status, message, expected) => {
    vi.stubGlobal("fetch", async (request: Request) => {
      const path = new URL(request.url).pathname;
      if (request.method === "GET") return json(read(path));
      sent.push({ method: request.method, path, body: await request.clone().text() });
      return json({ code, message }, status);
    });
    await openPage();
    await choosePoser();
    await userEvent.click(screen.getByTestId("proposal-run"));
    const refusal = await screen.findByTestId("proposal-refusal");
    expect(refusal.textContent).toContain(expected);
    expect(refusal.textContent).not.toContain(code);
  });

  it("names the missing detector when only a pose model is set up", async () => {
    connections = [connection(POSER, "rtmpose", "r1", POSE_OFFERS)];
    await openPage();
    await userEvent.click(await screen.findByTestId("proposal-open"));
    expect((await screen.findByTestId("proposal-pose-needs-detector")).textContent).toContain("needs a detector");
  });
});

/**
 * The image ingest flow, success and failure, against a stubbed `fetch`.
 *
 * A clip never comes through here: it is decoded in the browser and its frames
 * are staged against a session, which `videoImport.test.tsx` covers.
 *
 * Two things here can only be checked this way.
 *
 * **The multipart encoding.** A host encodes a body as JSON by default and has no
 * idea a `File` is special, so a request without `encode: "multipart"` sends
 * `[object File]` and the server answers 422 about a field that looks correct.
 * The type system is no help — the generated body type is `string` for a binary
 * part — so the only place that bug is visible is in the request that went out.
 *
 * **The per-file report.** `IngestFailureKind` exists so a report can be
 * *grouped*: `unsupported` is operator noise, `corrupt` is data loss. A table that
 * rendered fifty rows in arrival order would make finding the second kind the
 * reader's problem.
 */

import { fireEvent, renderHook, screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useState, type JSX, type ReactNode } from "react";

import { AddImagesDialog, type AddImagesDialogProps } from "./addImages/AddImagesDialog";

/** The dialog, open, as the project bar opens it. */
function AddImages(props: Omit<AddImagesDialogProps, "open" | "onOpenChange">): JSX.Element {
  return <AddImagesDialog open onOpenChange={() => undefined} {...props} />;
}
import { useRegisterPointCloudSource } from "./queries";
import { VisionSetDataProvider } from "../data/VisionSetDataProvider";
import { harnessClient, harnessQueryClient, renderWithData } from "../testing/dataHarness";
import { batchActions, datasetOf } from "../testing/wire.fixtures.js";

// `ProgressCounts` is seven counters and the server always sends all seven.
const NO_PROGRESS = {
  unannotated: 0,
  pre_labeled: 0,
  annotated: 0,
  review_pending: 0,
  accepted: 0,
  skipped: 0,
  total: 0,
} as const;

const PROJECT = "11111111-1111-4111-8111-111111111111";
const SOURCE = "22222222-2222-4222-8222-222222222222";
const JOB = "33333333-3333-4333-8333-333333333333";

type Answer = { status: number; body?: unknown };
type Handler = (request: Request) => Answer | undefined;

let handlers: Handler[] = [];
const sent: Request[] = [];
/**
 * Bodies are consumed by the time an assertion runs, so they are read up front.
 *
 * Read by *attempting* `formData()` rather than by inspecting `content-type`:
 * a host's transport deletes that header when its encoder produces a
 * `FormData`, because only the browser can write the multipart boundary. So the
 * header on a multipart request is absent, and branching on it puts every upload
 * down the JSON path.
 */
const bodies = new Map<Request, FormData | string>();

async function readBody(request: Request): Promise<FormData | string> {
  try {
    return await request.clone().formData();
  } catch {
    return await request.text();
  }
}

/**
 * `instanceof FormData` is **not** usable here.
 *
 * vitest's jsdom environment leaves Node's undici `Request` in place while
 * providing jsdom's `FormData`, so `request.formData()` answers with undici's
 * class and the check fails against a value that is, in every way that matters, a
 * `FormData`. Duck-typing is the honest test of what a caller can do with it.
 */
function isFormData(value: unknown): value is FormData {
  return (
    typeof value === "object" &&
    value !== null &&
    typeof (value as FormData).getAll === "function"
  );
}

beforeEach(() => {
  handlers = [];
  sent.length = 0;
  bodies.clear();
  vi.stubGlobal("fetch", async (request: Request) => {
    sent.push(request);
    if (request.method !== "GET") bodies.set(request, await readBody(request));
    for (const handler of handlers) {
      const answer = handler(request);
      if (answer !== undefined) {
        return new Response(answer.status === 204 ? null : JSON.stringify(answer.body ?? null), {
          status: answer.status,
          headers: { "content-type": "application/json" },
        });
      }
    }
    return new Response(
      JSON.stringify({ code: "NO_STUB", message: `${request.method} ${request.url}` }),
      { status: 500, headers: { "content-type": "application/json" } },
    );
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

const IMAGE_SOURCE = {
  id: SOURCE,
  project_id: PROJECT,
  kind: "image_directory",
  name: "photos",
  registered_at: "2026-07-31T00:00:00.000000Z",
  frame: null,
  video: null,
};

function job(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    id: JOB,
    source_id: SOURCE,
    state: "completed",
    error: null,
    batch_id: "44444444-4444-4444-8444-444444444444",
    batch_name: "drive.mp4",
    processed: 25,
    total: 25,
    failures: [],
    group_label: null,
    ...overrides,
  };
}

function pick(name: string, type: string): File {
  return new File(["bytes"], name, { type });
}

async function choose(files: readonly File[]): Promise<void> {
  await userEvent.upload(screen.getByTestId("file-input"), [...files]);
}

describe("the Add images dialog", () => {
  it("is titled Add images, in the words the toolbar uses", async () => {
    on("GET", /\/batches$/, { status: 200, body: { items: [], total: 0 } });
    renderWithData(<AddImages projectId={PROJECT} />);

    expect(await screen.findByRole("dialog", { name: "Add images" })).not.toBeNull();
  });
});

describe("registering a source", () => {
  beforeEach(() => {
    on("GET", /\/batches$/, { status: 200, body: { items: [], total: 0 } });
  });

  it("sends images as one multipart part each, not as a JSON body", async () => {
    on("POST", /\/sources\/images$/, { status: 201, body: IMAGE_SOURCE });

    renderWithData(<AddImages projectId={PROJECT} />);
    await choose([pick("a.png", "image/png"), pick("b.png", "image/png")]);
    await userEvent.click(screen.getByTestId("register-source"));

    await waitFor(() => expect(sent.some((r) => r.method === "POST")).toBe(true));
    const request = sent.find((r) => r.method === "POST");
    const form = bodies.get(request as Request);
    // A `FormData` at all is the claim: without `encode: "multipart"`, a host
    // JSON-encodes the body and the server answers 422 about a field that looks
    // correct. The type system cannot see it — a binary part types as `string`.
    expect(isFormData(form)).toBe(true);
    // Repeated under one name, because that is what `list[UploadFile]` reads. A
    // single part holding an array is silently one file with a stringified name.
    expect((form as FormData).getAll("files")).toHaveLength(2);
    // And the source is named: blank field, so the suggestion — the first
    // file's *stem*, because "a.png" is a file and "a" is a thing you can call a
    // source. Without a name the server would call it by the upload's digest.
    expect((form as FormData).get("name")).toBe("a");
  });

  it("renders a refusal with its code rather than a bare failure", async () => {
    on("POST", /\/sources\/images$/, {
      status: 422,
      body: { code: "UNSUPPORTED_MEDIA", message: "notes.txt is not an image." },
    });

    renderWithData(<AddImages projectId={PROJECT} />);
    await choose([pick("notes.txt", "text/plain")]);
    await userEvent.click(screen.getByTestId("register-source"));

    const error = await screen.findByTestId("register-error");
    // The server's own sentence, which is already written for a person — the
    // vocabulary has no entry for this code precisely because it could not
    // improve on one naming the file. What is gone is the identifier in front
    // of it (F16).
    expect(error.textContent).toContain("notes.txt is not an image.");
    expect(error.textContent).not.toContain("UNSUPPORTED_MEDIA");
  });
});

describe("registering point-cloud scans", () => {
  const queryClient = harnessQueryClient();
  const scope = Symbol("point-cloud-registration");

  function wrapper({ children }: { readonly children: ReactNode }): JSX.Element {
    return (
      <VisionSetDataProvider client={harnessClient()} scope={scope} makeQueryClient={() => queryClient}>
        {children}
      </VisionSetDataProvider>
    );
  }

  async function register(input: { files: readonly File[]; frame: "lidar_rfu"; name?: string }): Promise<FormData> {
    on("POST", /\/sources\/point-clouds$/, {
      status: 201,
      body: { ...IMAGE_SOURCE, kind: "point_cloud_directory", frame: "lidar_rfu" },
    });
    const { result } = renderHook(() => useRegisterPointCloudSource(PROJECT), { wrapper });
    await result.current.mutateAsync(input);
    const request = sent.find((r) => r.method === "POST" && r.url.endsWith("/sources/point-clouds"));
    const form = bodies.get(request as Request);
    expect(isFormData(form)).toBe(true);
    return form as FormData;
  }

  it("sends the scans, the frame and the name as multipart parts", async () => {
    const form = await register({
      files: [pick("a.pcd", ""), pick("b.pcd", "")],
      frame: "lidar_rfu",
      name: "lot",
    });

    expect(form.getAll("files")).toHaveLength(2);
    expect(form.get("frame")).toBe("lidar_rfu");
    expect(form.get("name")).toBe("lot");
  });

  it("sends no name part without a name", async () => {
    const form = await register({ files: [pick("a.pcd", "")], frame: "lidar_rfu" });

    expect(form.has("name")).toBe(false);
  });
});

describe("uploading point-cloud scans", () => {
  const SCAN_SOURCE = { ...IMAGE_SOURCE, kind: "point_cloud_directory", name: "a", frame: "camera_rdf" };

  beforeEach(() => {
    on("GET", /\/batches$/, { status: 200, body: { items: [], total: 0 } });
  });

  function registerRequests(): Request[] {
    return sent.filter((r) => r.method === "POST" && r.url.endsWith("/sources/point-clouds"));
  }

  async function chooseScan(): Promise<void> {
    renderWithData(<AddImages projectId={PROJECT} />);
    await choose([pick("a.pcd", "")]);
  }

  it("asks for a frame and offers no registration until one is picked", async () => {
    await chooseScan();

    expect(screen.getByTestId("scan-frame")).not.toBeNull();
    expect((screen.getByTestId("register-source") as HTMLButtonElement).disabled).toBe(true);

    await userEvent.click(screen.getByRole("radio", { name: /Camera RDF/ }));
    expect((screen.getByTestId("register-source") as HTMLButtonElement).disabled).toBe(false);
  });

  it("registers with the chosen frame, then launches the run from step 2", async () => {
    on("POST", /\/sources\/point-clouds$/, { status: 201, body: SCAN_SOURCE });
    on("POST", /\/ingest-jobs$/, { status: 202, body: job({ state: "running", processed: 0 }) });
    on("GET", /\/ingest-jobs\//, { status: 200, body: job({ state: "running", batch_id: null }) });
    await chooseScan();

    await userEvent.click(screen.getByRole("radio", { name: /Camera RDF/ }));
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("source-card");
    expect(screen.getByTestId("source-frame").textContent).toBe("camera_rdf");

    const form = bodies.get(registerRequests()[0]) as FormData;
    expect(form.get("frame")).toBe("camera_rdf");
    expect(form.getAll("files")).toHaveLength(1);
    expect(screen.getByTestId("step-2").dataset.state).toBe("active");

    await userEvent.click(screen.getByTestId("start-ingest"));
    await screen.findByTestId("run-card");
    expect(sent.some((r) => r.method === "POST" && r.url.endsWith("/ingest-jobs"))).toBe(true);
  });

  it("refuses a mix of scans and other files without opening either flow", async () => {
    renderWithData(<AddImages projectId={PROJECT} />);
    await choose([pick("a.pcd", ""), pick("b.jpg", "image/jpeg")]);

    expect(screen.getByTestId("mixed-drop").textContent).toBe(
      "Add point clouds (.pcd, .ply) separately from other files.",
    );
    // Neither flow opens: nothing to upload, no frame to ask, no source to name.
    expect((screen.getByTestId("register-source") as HTMLButtonElement).disabled).toBe(true);
    expect(screen.queryByTestId("scan-frame")).toBeNull();
    expect(screen.queryByTestId("source-name")).toBeNull();

    await userEvent.click(screen.getByTestId("clear-files"));
    expect(screen.queryByTestId("mixed-drop")).toBeNull();
  });

  it.each([
    [409, "CALIBRATION_IN_USE", "already carry 3D labels drawn in their declared frame"],
    [422, "INVALID_NAME", "That name is not allowed."],
  ])("renders a %i %s, keeps the files and frame, and a retry with another frame works", async (status, code, message) => {
    let refuse = true;
    handlers.push((request) =>
      request.method === "POST" && request.url.endsWith("/sources/point-clouds")
        ? refuse
          ? { status, body: { code, message } }
          : { status: 201, body: { ...SCAN_SOURCE, frame: "lidar_flu" } }
        : undefined,
    );
    await chooseScan();
    await userEvent.click(screen.getByRole("radio", { name: /Camera RDF/ }));
    await userEvent.click(screen.getByTestId("register-source"));

    expect((await screen.findByTestId("register-error")).textContent).toContain(message);
    expect(screen.getByTestId("chosen").textContent).toBe("a.pcd");
    expect(screen.getByRole("radio", { name: /Camera RDF/ }).getAttribute("aria-checked")).toBe("true");

    refuse = false;
    await userEvent.click(screen.getByRole("radio", { name: /LiDAR FLU/ }));
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("source-card");
    expect((bodies.get(registerRequests()[1]) as FormData).get("frame")).toBe("lidar_flu");
  });

  it("sends one request for a second click while the upload is pending", async () => {
    const answer = globalThis.fetch;
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    vi.stubGlobal("fetch", async (request: Request) => {
      if (request.method === "POST" && request.url.endsWith("/sources/point-clouds")) await gate;
      return answer(request);
    });
    on("POST", /\/sources\/point-clouds$/, { status: 201, body: SCAN_SOURCE });
    await chooseScan();
    await userEvent.click(screen.getByRole("radio", { name: /Camera RDF/ }));

    await userEvent.click(screen.getByTestId("register-source"));
    await userEvent.click(screen.getByTestId("register-source"));
    release();

    await screen.findByTestId("source-card");
    expect(registerRequests()).toHaveLength(1);
  });

  it("a new drop of scans drops the refusal", async () => {
    on("POST", /\/sources\/point-clouds$/, {
      status: 409,
      body: { code: "CALIBRATION_IN_USE", message: "Labels were drawn against this calibration." },
    });
    await chooseScan();
    await userEvent.click(screen.getByRole("radio", { name: /Camera RDF/ }));
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("register-error");

    // Dropping again onto the selection replaces it.
    fireEvent.drop(screen.getByTestId("selection"), { dataTransfer: { files: [pick("b.ply", "")] } });
    expect(screen.getByTestId("chosen").textContent).toBe("b.ply");
    expect(screen.queryByTestId("register-error")).toBeNull();
  });

  it("clearing the selection drops the refusal and the frame", async () => {
    on("POST", /\/sources\/point-clouds$/, {
      status: 409,
      body: { code: "CALIBRATION_IN_USE", message: "Labels were drawn against this calibration." },
    });
    await chooseScan();
    await userEvent.click(screen.getByRole("radio", { name: /Camera RDF/ }));
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("register-error");

    await userEvent.click(screen.getByTestId("clear-files"));
    expect(screen.queryByTestId("register-error")).toBeNull();

    await choose([pick("a.pcd", "")]);
    expect(screen.getByRole("radio", { name: /Camera RDF/ }).getAttribute("aria-checked")).toBe("false");
    expect((screen.getByTestId("register-source") as HTMLButtonElement).disabled).toBe(true);
  });

  it("keeps the source card when the launch is refused", async () => {
    on("POST", /\/sources\/point-clouds$/, { status: 201, body: SCAN_SOURCE });
    on("POST", /\/ingest-jobs$/, {
      status: 409,
      body: { code: "BATCH_NOT_EDITABLE", message: "That batch is already in annotation." },
    });
    await chooseScan();
    await userEvent.click(screen.getByRole("radio", { name: /Camera RDF/ }));
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("source-card");
    await userEvent.click(screen.getByTestId("start-ingest"));

    expect((await screen.findByTestId("start-error")).textContent).toContain(
      "can no longer be edited",
    );
    expect(screen.getByTestId("source-card")).not.toBeNull();
  });

  it("never calls a scan an image", async () => {
    on("POST", /\/sources\/point-clouds$/, { status: 201, body: SCAN_SOURCE });
    await chooseScan();
    expect(screen.getByTestId("point-cloud-flow").textContent).not.toMatch(/image/i);
    expect(screen.getByTestId("register-source").textContent).toBe("Upload 1 scan");

    await userEvent.click(screen.getByRole("radio", { name: /Camera RDF/ }));
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("source-card");
    expect(screen.getByTestId("add-images-step").textContent).not.toMatch(/image/i);
    expect(screen.getByTestId("start-ingest").textContent).not.toMatch(/image/i);
  });
});

/**
 * The selection panel: what was chosen, read back before anything uploads.
 *
 * Two claims: the rate exists only for a clip, and a rate the request could not
 * carry disables the registration — with the explanation adjacent, which is what
 * makes an inline field legal under `DESIGN.md` principle 9.
 */
describe("the selection panel", () => {
  beforeEach(() => {
    on("GET", /\/batches$/, { status: 200, body: { items: [], total: 0 } });
  });

  it("reads the choice back with a way out that costs nothing", async () => {
    renderWithData(<AddImages projectId={PROJECT} />);
    await choose([pick("a.png", "image/png"), pick("b.png", "image/png")]);

    const selection = screen.getByTestId("selection");
    // Count and size head the pictures, with the ✕ on the same line.
    expect(within(selection).getByTestId("chosen").textContent).toBe("2 images");
    expect(within(selection).getByTestId("clear-files")).not.toBeNull();
    // A bunch reads back its contents, not only its count: the pictures, named.
    expect(within(selection).getAllByTestId("selection-thumb").map((one) => one.title)).toEqual(["a.png", "b.png"]);
    // Images have no rate, anywhere — not a hidden field, not a dialog.
    expect(screen.queryByTestId("extraction-fps")).toBeNull();

    await userEvent.click(screen.getByTestId("clear-files"));
    expect(screen.queryByTestId("selection")).toBeNull();
    expect(sent.some((r) => r.method === "POST")).toBe(false);
    // And the flow is back at its start, dropzone included.
    expect(screen.getByTestId("file-input")).not.toBeNull();
  });

  it("previews the first pictures of a large bunch and counts the rest", async () => {
    renderWithData(<AddImages projectId={PROJECT} />);
    await choose(Array.from({ length: 20 }, (_, at) => pick(`p${at}.png`, "image/png")));

    // Recognition, not inventory: seventeen pictures, and the rest as a count.
    // A mosaic of five — the first at twice the size — and the last says how many more.
    expect(screen.getAllByTestId("selection-thumb")).toHaveLength(5);
    expect(screen.getByTestId("selection-more").textContent).toBe("+15");
    expect(screen.getByTestId("chosen").textContent).toBe("20 images");
  });

  it("names the source from the field, and suggests the first file's stem", async () => {
    on("POST", /\/sources\/images$/, { status: 201, body: IMAGE_SOURCE });

    renderWithData(<AddImages projectId={PROJECT} />);
    await choose([pick("a.png", "image/png"), pick("b.png", "image/png")]);

    const field = screen.getByTestId("source-name") as HTMLInputElement;
    // The placeholder is what a blank submits — the batch-name pattern.
    expect(field.placeholder).toBe("a");

    await userEvent.type(field, "vacation shots");
    await userEvent.click(screen.getByTestId("register-source"));

    await waitFor(() => expect(sent.some((r) => r.method === "POST")).toBe(true));
    const form = bodies.get(sent.find((r) => r.method === "POST") as Request) as FormData;
    expect(form.get("name")).toBe("vacation shots");
  });

});

/**
 * The choreography: three steps, exactly one active.
 *
 * The claims here are about what is and is not *mounted*: a layout that keeps
 * every card fully live at once lets a user
 * swap the files in step 1 while step 2 still describes the old ones. `data-state`
 * is asserted rather than any class, and the absence of controls is asserted
 * rather than their styling — a dimmed-but-live dropzone would pass a style
 * check and still have the bug.
 */
describe("one step at a time", () => {
  beforeEach(() => {
    on("GET", /\/batches$/, { status: 200, body: { items: [], total: 0 } });
    on("POST", /\/sources\/images$/, { status: 201, body: IMAGE_SOURCE });
    on("POST", /\/ingest-jobs$/, { status: 202, body: job({ state: "running", processed: 0 }) });
    on("GET", /\/ingest-jobs\//, { status: 200, body: job({ state: "running", batch_id: null }) });
  });

  function state(step: string): string | undefined {
    return screen.getByTestId(step).dataset.state;
  }

  it("opens with the road ahead visible and only the first step live", async () => {
    renderWithData(<AddImages projectId={PROJECT} />);

    expect(state("step-1")).toBe("active");
    expect(state("step-2")).toBe("upcoming");
    expect(state("step-3")).toBe("upcoming");
    // The track names the road ahead; an upcoming step cannot be jumped to.
    expect(screen.getByTestId("step-2").textContent).toContain("Frames & settings");
    expect((within(screen.getByTestId("step-2")).getByRole("button") as HTMLButtonElement).disabled).toBe(true);
    expect(screen.queryByTestId("source-card")).toBeNull();
    expect(screen.queryByTestId("run-card")).toBeNull();
  });

  it("registering walks on to step 2, and the first step's controls leave with it", async () => {
    renderWithData(<AddImages projectId={PROJECT} />);
    await choose([pick("a.png", "image/png")]);
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("source-card");

    expect(state("step-1")).toBe("complete");
    expect(state("step-2")).toBe("active");
    // The hole one step at a time closes: no dropzone and no register button
    // remain, so the selection cannot drift out from under the source card.
    expect(screen.queryByTestId("file-input")).toBeNull();
    expect(screen.queryByTestId("register-source")).toBeNull();
  });

  it("walks back to the first step with the choice read back, and its ✕ starts clean", async () => {
    renderWithData(<AddImages projectId={PROJECT} />);
    await choose([pick("a.png", "image/png")]);
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("source-card");

    // Back, in the footer — or the track's first segment, which is the same walk.
    await userEvent.click(screen.getByTestId("back-to-files"));

    expect(state("step-1")).toBe("active");
    expect(screen.queryByTestId("source-card")).toBeNull();
    // What was uploaded stands: read back, named, and the way on is forward.
    expect(screen.getByTestId("chosen").textContent).toBe("a.png");
    expect((screen.getByTestId("source-name") as HTMLInputElement).disabled).toBe(true);
    await userEvent.click(screen.getByTestId("continue"));
    expect(state("step-2")).toBe("active");

    // The ✕ is a full restart: the source stays on the server (registration is
    // idempotent), and every choice here resets with the files.
    await userEvent.click(within(screen.getByTestId("step-1")).getByRole("button"));
    await userEvent.click(screen.getByTestId("clear-files"));
    expect(state("step-1")).toBe("active");
    expect(state("step-2")).toBe("upcoming");
    expect(screen.queryByTestId("selection")).toBeNull();
    expect(screen.getByTestId("file-input")).not.toBeNull();
  });

  it("shortens a digest-named source instead of printing 64 hex characters", async () => {
    // A staged upload of images is named by its content digest — the server
    // stages parts under `uploads/<digest>/` and `SourceOut.name` is that
    // directory's basename. The full string survives in `title`; the visible
    // text does not shout hex at the user. The naming itself is not this screen's
    // to fix.
    const digest = "4a3192814961e3d8b7f84a79dedfd8ecd7aaab876b0630cdcdf7536b3ad352c6";
    handlers.length = 0;
    on("GET", /\/batches$/, { status: 200, body: { items: [], total: 0 } });
    on("POST", /\/sources\/images$/, {
      status: 201,
      body: { ...IMAGE_SOURCE, name: digest },
    });
    on("POST", /\/ingest-jobs$/, {
      status: 202,
      body: job({ state: "running", processed: 0, batch_name: digest }),
    });
    on("GET", /\/ingest-jobs\//, { status: 200, body: job({ batch_name: digest }) });

    renderWithData(<AddImages projectId={PROJECT} onOpenBatch={vi.fn()} />);
    await choose([pick("a.png", "image/png")]);
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("source-card");

    expect(screen.getByTestId("source-card").textContent).toContain("4a319281…");
    expect(screen.getByTestId("source-card").textContent).not.toContain(digest);

    await userEvent.click(screen.getByTestId("start-ingest"));
    const outcome = await screen.findByTestId("run-outcome");
    expect(outcome.textContent).toContain("4a319281…");
    expect(outcome.textContent).not.toContain(digest);
    expect(screen.getByTestId("add-images-step").textContent).not.toContain(digest);
  });

  it("launching collapses step 2 and hands the flow to the run", async () => {
    renderWithData(<AddImages projectId={PROJECT} />);
    await choose([pick("a.png", "image/png")]);
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("source-card");
    await userEvent.click(screen.getByTestId("start-ingest"));

    await screen.findByTestId("run-card");
    expect(state("step-2")).toBe("complete");
    expect(state("step-3")).toBe("active");
    expect(screen.queryByTestId("start-ingest")).toBeNull();
    expect(screen.queryByTestId("target-batch")).toBeNull();
    // A run in flight cannot be un-launched, so no back control of any kind
    // survives the launch — a back that cancels nothing would be a lie.
    expect(screen.queryByTestId("back-to-files")).toBeNull();
    expect(screen.queryByTestId("rerun-source")).toBeNull();
    for (const step of ["step-1", "step-2"]) {
      expect((within(screen.getByTestId(step)).getByRole("button") as HTMLButtonElement).disabled).toBe(true);
    }
  });
});

describe("launching a run", () => {
  it("offers only draft batches, because anything else is refused at the launch", async () => {
    on("GET", /\/batches$/, {
      status: 200,
      body: {
        items: [
          { id: "b1", project_id: PROJECT, name: "open", state: "draft", schema_version: null, asset_count: 4, progress: NO_PROGRESS, allowed_actions: batchActions("draft"), modalities: ["image"], promoted_asset_count: 0, parent_batch_id: null, pre_label_run: null },
          { id: "b2", project_id: PROJECT, name: "frozen", state: "in_annotation", schema_version: 1, asset_count: 9, progress: NO_PROGRESS, allowed_actions: batchActions("in_annotation", { settled: true }), modalities: ["image"], promoted_asset_count: 0, parent_batch_id: null, pre_label_run: null },
        ],
        total: 2,
      },
    });
    on("POST", /\/sources\/images$/, { status: 201, body: IMAGE_SOURCE });

    renderWithData(<AddImages projectId={PROJECT} />);
    await choose([pick("a.png", "image/png")]);
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("source-card");

    await userEvent.click(screen.getByTestId("target-batch"));
    expect(screen.queryByRole("option", { name: /open/ })).not.toBeNull();
    // A batch past `draft` answers 409 `BATCH_NOT_EDITABLE`, so offering it would
    // be offering a refusal.
    expect(screen.queryByRole("option", { name: /frozen/ })).toBeNull();
  });

  it("reads what may take images off `edit_membership`, not off the batch's state", async () => {
    on("GET", /\/batches$/, {
      status: 200,
      body: {
        items: [
          { id: "b1", project_id: PROJECT, name: "declared", state: "in_annotation", schema_version: 1, asset_count: 4, progress: NO_PROGRESS, allowed_actions: ["edit_membership"], modalities: ["image"], promoted_asset_count: 0, parent_batch_id: null, pre_label_run: null },
          { id: "b2", project_id: PROJECT, name: "withheld", state: "draft", schema_version: null, asset_count: 9, progress: NO_PROGRESS, allowed_actions: [], modalities: ["image"], promoted_asset_count: 0, parent_batch_id: null, pre_label_run: null },
        ],
        total: 2,
      },
    });
    on("POST", /\/sources\/images$/, { status: 201, body: IMAGE_SOURCE });

    renderWithData(<AddImages projectId={PROJECT} />);
    await choose([pick("a.png", "image/png")]);
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("source-card");

    await userEvent.click(screen.getByTestId("target-batch"));
    expect(screen.queryByRole("option", { name: /declared/ })).not.toBeNull();
    // A draft that does not declare it is listed — it is a draft — and withheld,
    // with its reason, rather than offered as a refusal.
    const withheld = screen.getByRole("option", { name: /withheld/ });
    expect(withheld.getAttribute("aria-disabled")).toBe("true");
    expect(withheld.textContent).toContain("not taking images now");
  });

  it("names a new batch after the source when nobody typed one", async () => {
    on("GET", /\/batches$/, { status: 200, body: { items: [], total: 0 } });
    on("POST", /\/sources\/images$/, { status: 201, body: IMAGE_SOURCE });
    on("POST", /\/ingest-jobs$/, { status: 202, body: job({ state: "running" }) });
    on("GET", /\/ingest-jobs\//, { status: 200, body: job() });

    renderWithData(<AddImages projectId={PROJECT} />);
    await choose([pick("a.png", "image/png")]);
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("source-card");
    await userEvent.click(screen.getByTestId("start-ingest"));

    await waitFor(() => expect(sent.some((r) => r.url.endsWith("/ingest-jobs"))).toBe(true));
    const request = sent.find((r) => r.url.endsWith("/ingest-jobs") && r.method === "POST");
    expect(JSON.parse(bodies.get(request as Request) as string)).toEqual({
      batch_name: "photos",
    });
  });

  it("surfaces a synchronous launch refusal on the form, not on a job", async () => {
    // Anything the request can refuse is refused before a job row exists — so
    // there is nothing to poll and the message belongs here.
    on("GET", /\/batches$/, { status: 200, body: { items: [], total: 0 } });
    on("POST", /\/sources\/images$/, { status: 201, body: IMAGE_SOURCE });
    on("POST", /\/ingest-jobs$/, {
      status: 409,
      body: { code: "BATCH_NOT_EDITABLE", message: "That batch is already in annotation." },
    });

    renderWithData(<AddImages projectId={PROJECT} />);
    await choose([pick("a.png", "image/png")]);
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("source-card");
    await userEvent.click(screen.getByTestId("start-ingest"));

    expect((await screen.findByTestId("start-error")).textContent).toContain(
      "can no longer be edited",
    );
    expect(screen.queryByTestId("run-card")).toBeNull();
  });
});

describe("watching a run", () => {
  beforeEach(() => {
    on("GET", /\/batches$/, { status: 200, body: { items: [], total: 0 } });
    on("POST", /\/sources\/images$/, { status: 201, body: IMAGE_SOURCE });
    on("POST", /\/ingest-jobs$/, { status: 202, body: job({ state: "running", processed: 0 }) });
  });

  async function launch(): Promise<void> {
    renderWithData(<AddImages projectId={PROJECT} />);
    await choose([pick("a.png", "image/png")]);
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("source-card");
    await userEvent.click(screen.getByTestId("start-ingest"));
  }

  it("shows processed of total for a directory", async () => {
    on("GET", /\/ingest-jobs\//, { status: 200, body: job({ processed: 12, total: 25 }) });
    await launch();
    expect((await screen.findByTestId("run-progress")).textContent).toBe("12 of 25");
  });

  it("shows a count and no denominator for a clip, because there is none", async () => {
    // `VideoMetadata` carries no frame count by design, so an extraction has no
    // total until it is over. A bar that invented one would be a lie with a
    // percentage on it.
    on("GET", /\/ingest-jobs\//, { status: 200, body: job({ processed: 7, total: null }) });
    await launch();
    expect((await screen.findByTestId("run-progress")).textContent).toBe("7 extracted");
  });

  it("groups the per-file report by kind, and leads with the one that is data loss", async () => {
    on("GET", /\/ingest-jobs\//, {
      status: 200,
      body: job({
        processed: 3,
        total: 5,
        failures: [
          {
            name: "/srv/data/photos/notes.txt",
            kind: "unsupported",
            reason: "not an image",
            frames_produced: null,
            frames_expected_estimate: null,
          },
          {
            name: "/srv/data/photos/truncated.jpg",
            kind: "corrupt",
            reason: "unexpected end of file",
            frames_produced: null,
            frames_expected_estimate: null,
          },
        ],
      }),
    });
    await launch();

    const failures = await screen.findByTestId("failures");
    expect(within(failures).getByTestId("corrupt-count").textContent).toContain("1 corrupt");
    expect(within(failures).getByTestId("unsupported-count").textContent).toContain(
      "1 unsupported",
    );
    // Corrupt first: an unsupported file is operator noise and a corrupt one is
    // data loss, which is the whole reason the kind exists.
    expect(within(failures).getByTestId("failure-0").textContent).toContain("truncated.jpg");

    // And the name is rendered defensively. For a *directory* ingest,
    // `IngestFailure.name` is the full server path — a known kernel inconsistency,
    // deliberately left alone — so an absolute path from somebody else's machine
    // must not land in the table. The full string stays in `title`.
    expect(within(failures).getByTestId("failure-0").textContent).not.toContain("/srv/data");
    expect(within(failures).getByTestId("failure-0").querySelector("[title]")?.getAttribute("title")).toBe(
      "/srv/data/photos/truncated.jpg",
    );
  });

  it("lists entries that could not be opened or were not files, not only refused images", async () => {
    on("GET", /\/ingest-jobs\//, {
      status: 200,
      body: job({
        processed: 2,
        total: 2,
        failures: [
          { name: "locked.png", kind: "unreadable", reason: "Permission denied" },
          { name: "nested", kind: "skipped", reason: "a subdirectory" },
        ],
      }),
    });
    await launch();

    const failures = await screen.findByTestId("failures");
    expect(failures.textContent).toContain("2 files could not be read");
    expect(within(failures).getByTestId("failure-0").textContent).toContain("Could not open");
    expect(within(failures).getByTestId("failure-1").textContent).toContain("Not a file");
  });

  it("says nothing at all about a run in which everything was read", async () => {
    // Silence is the ok-state: surfacing a clean run again would only be noise,
    // and the first place that holds is here.
    on("GET", /\/ingest-jobs\//, { status: 200, body: job({ failures: [] }) });
    await launch();

    await waitFor(() => expect(screen.getByTestId("run-state").textContent).toBe("Done"));
    expect(screen.queryByTestId("failures")).toBeNull();
  });

  it("offers a resume only for a failed run, and says what a resume is", async () => {
    on("GET", /\/ingest-jobs\//, {
      status: 200,
      body: job({ state: "failed", error: "the staging directory is not readable", processed: 0 }),
    });
    await launch();

    await screen.findByTestId("run-error");
    const resume = screen.getByTestId("resume-ingest");
    expect(resume).not.toBeNull();
    // `failed → running` is the kernel's first backward edge. `running → running`
    // is deliberately absent, so a stuck job has no button here at all.
    expect(screen.getByTestId("run-card").textContent).toContain("a redo, not a skip");
  });

  it("has no resume for a completed run", async () => {
    on("GET", /\/ingest-jobs\//, { status: 200, body: job() });
    await launch();
    await waitFor(() => expect(screen.getByTestId("run-state").textContent).toBe("Done"));
    expect(screen.queryByTestId("resume-ingest")).toBeNull();
  });

  it("calls a finished run done in the colour a finished batch uses (#391)", async () => {
    // "Finished" had two colours: a completed batch was `success` and a
    // completed ingest run was `outline`, which is the treatment this product
    // uses for a decision nobody has acted on yet.
    on("GET", /\/ingest-jobs\//, { status: 200, body: job() });
    await launch();

    const badge = await screen.findByTestId("run-state");
    await waitFor(() => expect(badge.textContent).toBe("Done"));
    expect(badge.getAttribute("data-variant")).toBe("success");
  });

  it("keeps a failed run in the error colour, and the word with it (#391)", async () => {
    on("GET", /\/ingest-jobs\//, {
      status: 200,
      body: job({ state: "failed", error: "the staging directory is not readable", processed: 0 }),
    });
    await launch();

    const badge = await screen.findByTestId("run-state");
    await waitFor(() => expect(badge.textContent).toBe("Failed"));
    expect(badge.className).toContain("text-destructive");
  });

  /**
   * A refused resume, which is a different fact from the run's own error (F9).
   *
   * `resume.isError` was read nowhere, and the `run-error` alert a few lines up
   * shows the *job row's* stored cause — so a rejected resume left the old
   * failure on screen unchanged and the button re-enabled. Nothing distinguished
   * "the resume was refused" from "the press did nothing", which is why the two
   * assertions below are about them being told apart.
   */
  it("says a refused resume was refused, and does not disguise it as the run's own error", async () => {
    on("GET", /\/ingest-jobs\//, {
      status: 200,
      body: job({ state: "failed", error: "the staging directory is not readable", processed: 0 }),
    });
    on("POST", /\/resume$/, {
      status: 409,
      body: { code: "INVALID_TRANSITION", message: "job cannot become running from completed" },
    });
    await launch();

    await userEvent.click(await screen.findByTestId("resume-ingest"));

    const said = (await screen.findByTestId("resume-error")).textContent ?? "";
    expect(said).toContain("already moved on");
    expect(said).not.toContain("INVALID_TRANSITION");
    // Two different things went wrong and the screen says both. The run's own
    // cause is still there, unchanged and still about the run.
    expect(screen.getByTestId("run-error").textContent).toContain("the staging directory is not readable");
  });
});

/**
 * A settled run must not be a dead end.
 *
 * Without this the card reaches `completed` and the screen goes inert — no route
 * to the batch it has just filled, and `Start ingest` stays `disabled` for the
 * rest of the page's life. Ingest is the product's entry point, so a terminal
 * state naming no next step leaves a first-time user guessing where their assets
 * went.
 *
 * The batch id is what makes the button conditional rather than decorative:
 * `enqueue` stores only an id it was *handed*, which is null for a run creating
 * its own batch, and the row learns the real one in the transaction that
 * completes the job. So "offer it when there is one" is a live branch, not
 * defensive programming.
 */
describe("what a settled run offers next", () => {
  beforeEach(() => {
    on("GET", /\/batches$/, { status: 200, body: { items: [], total: 0 } });
    on("POST", /\/sources\/images$/, { status: 201, body: IMAGE_SOURCE });
    on("POST", /\/ingest-jobs$/, { status: 202, body: job({ state: "running", processed: 0 }) });
  });

  async function launch(node: JSX.Element): Promise<void> {
    renderWithData(node);
    await choose([pick("a.png", "image/png")]);
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("source-card");
    await userEvent.click(screen.getByTestId("start-ingest"));
  }

  it("names the batch a completed run filled and offers to open it", async () => {
    on("GET", /\/ingest-jobs\//, { status: 200, body: job() });
    const open = vi.fn();
    await launch(<AddImages projectId={PROJECT} onOpenBatch={open} />);

    const outcome = await screen.findByTestId("run-outcome");
    expect(outcome.textContent).toContain("drive.mp4");
    await userEvent.click(screen.getByTestId("open-batch"));
    // The id, not the name — the route is `/projects/{id}/batches/{id}`, and the
    // name is a label a user typed that two batches may share.
    expect(open).toHaveBeenCalledWith("44444444-4444-4444-8444-444444444444");
  });

  it("offers nothing to open while the run is still going", async () => {
    // There is nothing to open yet: a run creating its own batch has no id on
    // the row until the transaction that completes it.
    on("GET", /\/ingest-jobs\//, { status: 200, body: job({ state: "running", batch_id: null }) });
    await launch(<AddImages projectId={PROJECT} onOpenBatch={vi.fn()} />);

    await screen.findByTestId("run-progress");
    expect(screen.queryByTestId("run-outcome")).toBeNull();
    expect(screen.queryByTestId("open-batch")).toBeNull();
  });

  it("says so when a completed run made no batch because everything was batched already", async () => {
    on("GET", /\/ingest-jobs\//, {
      status: 200,
      body: job({ state: "completed", batch_id: null, batch_name: null }),
    });
    await launch(<AddImages projectId={PROJECT} onOpenBatch={vi.fn()} />);

    const outcome = await screen.findByTestId("run-outcome");
    expect(outcome.textContent).toContain("already in a batch");
    expect(screen.queryByTestId("open-batch")).toBeNull();
  });

  it("names an unnamed run's batch with a phrase, not a null", async () => {
    on("GET", /\/ingest-jobs\//, {
      status: 200,
      body: job({ batch_name: null }),
    });
    await launch(<AddImages projectId={PROJECT} onOpenBatch={vi.fn()} />);

    expect((await screen.findByTestId("run-outcome")).textContent).toContain("this run's batch");
  });

  it("degrades to no button when the run reached no batch", async () => {
    on("GET", /\/ingest-jobs\//, {
      status: 200,
      body: job({ state: "failed", batch_id: null, error: "the staging directory is not readable" }),
    });
    await launch(<AddImages projectId={PROJECT} onOpenBatch={vi.fn()} />);

    const outcome = await screen.findByTestId("run-outcome");
    expect(outcome.textContent).toContain("never reached a batch");
    expect(screen.queryByTestId("open-batch")).toBeNull();
    // The remedy for this one is the resume that is already there.
    expect(screen.getByTestId("resume-ingest")).not.toBeNull();
  });

  it("degrades to no button when the host passed nowhere to go", async () => {
    on("GET", /\/ingest-jobs\//, { status: 200, body: job() });
    await launch(<AddImages projectId={PROJECT} />);

    // `ui-core` may not import a router, so navigation is the shell's to supply
    // — and a host with no route for a batch still gets the outcome.
    expect((await screen.findByTestId("run-outcome")).textContent).toContain("drive.mp4");
    expect(screen.queryByTestId("open-batch")).toBeNull();
  });

  it("still says where the assets that landed went when the run reported failures", async () => {
    on("GET", /\/ingest-jobs\//, {
      status: 200,
      body: job({
        processed: 3,
        total: 5,
        failures: [
          {
            name: "notes.txt",
            kind: "unsupported",
            reason: "not an image",
            frames_produced: null,
            frames_expected_estimate: null,
          },
          {
            name: "truncated.jpg",
            kind: "corrupt",
            reason: "unexpected end of file",
            frames_produced: null,
            frames_expected_estimate: null,
          },
        ],
      }),
    });
    await launch(<AddImages projectId={PROJECT} onOpenBatch={vi.fn()} />);

    const outcome = await screen.findByTestId("run-outcome");
    expect(outcome.textContent).toContain("What this run managed to read");
    expect(outcome.textContent).toContain("drive.mp4");
    expect(screen.getByTestId("open-batch")).not.toBeNull();
    // Both at once, which is the argument against redirecting on completion: the
    // report is exactly what a partial run needs read.
    expect(screen.getByTestId("failures")).not.toBeNull();
  });

  it("walks back to step 2 with the same source, for a run into another batch", async () => {
    on("GET", /\/ingest-jobs\//, { status: 200, body: job() });
    await launch(<AddImages projectId={PROJECT} onOpenBatch={vi.fn()} />);
    await screen.findByTestId("run-outcome");

    await userEvent.click(screen.getByTestId("rerun-source"));

    // Step 2 again, with the *registered* source — nothing was re-uploaded and
    // step 1 stays collapsed, because the point is reusing the decision.
    expect(screen.getByTestId("step-2").dataset.state).toBe("active");
    expect(screen.getByTestId("step-1").dataset.state).toBe("complete");
    expect(screen.getByTestId("step-3").dataset.state).toBe("upcoming");
    expect(screen.queryByTestId("run-card")).toBeNull();
    expect(screen.getByTestId("source-card").textContent).toContain("photos");
    expect(
      sent.filter((r) => r.method === "POST" && r.url.endsWith("/sources/images")),
    ).toHaveLength(1);

    // And the second launch is real.
    await userEvent.click(screen.getByTestId("start-ingest"));
    await waitFor(() =>
      expect(
        sent.filter((r) => r.method === "POST" && r.url.endsWith("/ingest-jobs")),
      ).toHaveLength(2),
    );
  });

  it("goes back to a clean form, so a second source is ingestable without a reload", async () => {
    on("GET", /\/ingest-jobs\//, { status: 200, body: job() });
    await launch(<AddImages projectId={PROJECT} onOpenBatch={vi.fn()} />);
    await screen.findByTestId("run-outcome");

    await userEvent.click(screen.getByTestId("ingest-another"));
    expect(screen.queryByTestId("run-card")).toBeNull();
    expect(screen.queryByTestId("source-card")).toBeNull();
    expect(screen.queryByTestId("chosen")).toBeNull();

    // And the whole flow runs again on the same page, which is the claim: the
    // launch used to stay `disabled` for the rest of the page's life.
    await choose([pick("b.png", "image/png")]);
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("source-card");
    expect((screen.getByTestId("start-ingest") as HTMLButtonElement).disabled).toBe(false);
    await userEvent.click(screen.getByTestId("start-ingest"));

    await waitFor(() =>
      expect(
        sent.filter((r) => r.method === "POST" && r.url.endsWith("/ingest-jobs")),
      ).toHaveLength(2),
    );
  });
});

describe("the labels foreshadowing banner (#290)", () => {
  /** The readiness sources beside the screen's own project and batches reads. */
  function withSchema(exists: boolean): void {
    // `SchemaForeshadow` reads `useProjectReadiness`, which needs the schema and
    // the project's counts to answer at all — an unanswered source leaves
    // readiness `null` and the banner never renders, which looks exactly like
    // the banner being wrong. The dataset and its releases are stubbed too,
    // because this screen's own cards still ask for them.
    on("GET", /^\/projects\/[^/]+\/dataset$/, {
      status: 200,
      body: datasetOf(PROJECT, "22222222-2222-4222-8222-222222222222"),
    });
    on("GET", /\/releases$/, { status: 200, body: { items: [], total: 0 } });
    on(
      "GET",
      /^\/projects\/[^/]+\/schema$/,
      exists
        ? { status: 200, body: { project_id: PROJECT, version: 1, classes: [] } }
        : { status: 404, body: { code: "SCHEMA_NOT_FOUND", message: "none yet" } },
    );
    on("GET", /\/stats$/, {
      status: 200,
      body: {
        project_id: PROJECT,
        asset_count: 0,
        annotated_asset_count: 0,
        annotation_count: 0,
        class_count: 0,
        annotated_pct: 0,
        classes: [],
        last_ingest_at: null,
      },
    });
    on("GET", /\/batches$/, { status: 200, body: { items: [], total: 0 } });
  }

  it("warns while the project has no labels, and the link goes to the schema", async () => {
    withSchema(false);
    const opened = vi.fn();
    renderWithData(<AddImages projectId={PROJECT} onOpenSchema={opened} />);

    const banner = await screen.findByTestId("schema-foreshadow");
    // Foreshadowing, not a gate: ingest itself stays fully usable.
    expect(banner.textContent).toContain("You can ingest now");
    expect(screen.getByTestId("dropzone")).not.toBeNull();
    await userEvent.click(screen.getByTestId("foreshadow-schema"));
    expect(opened).toHaveBeenCalledOnce();
  });

  it("says nothing once a schema exists", async () => {
    withSchema(true);
    renderWithData(<AddImages projectId={PROJECT} onOpenSchema={vi.fn()} />);

    await waitFor(() =>
      expect(sent.some((request) => request.url.endsWith("/schema"))).toBe(true),
    );
    await waitFor(() =>
      expect(sent.some((request) => request.url.endsWith("/stats"))).toBe(true),
    );
    expect(screen.queryByTestId("schema-foreshadow")).toBeNull();
  });
});

/**
 * The batch a settled run filled, and the two ways on from it.
 *
 * Approving is the step's own content — the same form `ApproveDialog` draws —
 * never a dialog over the dialog; *Add another source* starts the walk over and
 * keeps the batches this session made. Approval is offered only on the wire's
 * word (`approve` declared) and an active schema, the same rule the panel
 * follows; without a schema the step says what approving needs and where.
 */
describe("approving the batch, or adding another source", () => {
  const BATCH_ID = "44444444-4444-4444-8444-444444444444";

  function draftBatch(overrides: Record<string, unknown> = {}): Record<string, unknown> {
    return {
      id: BATCH_ID,
      project_id: PROJECT,
      name: "drive.mp4",
      state: "draft",
      schema_version: null,
      asset_count: 30,
      progress: NO_PROGRESS,
      allowed_actions: batchActions("draft"),
      modalities: ["image"],
      promoted_asset_count: 0,
      parent_batch_id: null,
      pre_label_run: null,
      ...overrides,
    };
  }

  function schemaExists(exists: boolean): void {
    on(
      "GET",
      /^\/projects\/[^/]+\/schema$/,
      exists
        ? { status: 200, body: { project_id: PROJECT, version: 3, classes: [] } }
        : { status: 404, body: { code: "SCHEMA_NOT_FOUND", message: "none yet" } },
    );
  }

  beforeEach(() => {
    on("GET", /\/batches$/, { status: 200, body: { items: [], total: 0 } });
    on("POST", /\/sources\/images$/, { status: 201, body: IMAGE_SOURCE });
    on("POST", /\/ingest-jobs$/, { status: 202, body: job({ state: "running", processed: 0 }) });
    on("GET", /\/ingest-jobs\//, { status: 200, body: job() });
  });

  async function landBatch(node: JSX.Element): Promise<void> {
    renderWithData(node);
    await choose([pick("a.png", "image/png")]);
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("source-card");
    await userEvent.click(screen.getByTestId("start-ingest"));
    await screen.findByTestId("run-outcome");
  }

  it("says the batch is ready as a draft, with the batch's own count", async () => {
    schemaExists(true);
    on("GET", new RegExp(`/batches/${BATCH_ID}$`), { status: 200, body: draftBatch() });
    await landBatch(<AddImages projectId={PROJECT} onOpenBatch={vi.fn()} />);

    const outcome = screen.getByTestId("run-outcome");
    expect(outcome.textContent).toContain("“drive.mp4” is ready, as a draft");
    await waitFor(() => expect(outcome.textContent).toContain("It holds 30 images."));
    expect(screen.getByTestId("approve-open").textContent).toContain("Approve batch");
    expect(screen.getByTestId("ingest-another")).not.toBeNull();
  });

  it("approves in place: the switch, the cut and the button are the approve form's, and the line says what landed", async () => {
    schemaExists(true);
    let state: "draft" | "in_annotation" = "draft";
    handlers.unshift((request) =>
      request.method === "GET" && new URL(request.url).pathname === `/batches/${BATCH_ID}`
        ? { status: 200, body: draftBatch({ state, schema_version: state === "draft" ? null : 3 }) }
        : undefined,
    );
    on("POST", /\/approve$/, { status: 200, body: draftBatch({ state: "approved", schema_version: 3 }) });
    handlers.push((request) => {
      if (request.method === "POST" && new URL(request.url).pathname.endsWith("/start")) {
        state = "in_annotation";
        return { status: 200, body: draftBatch({ state, schema_version: 3 }) };
      }
      return undefined;
    });
    const open = vi.fn();
    await landBatch(<AddImages projectId={PROJECT} onOpenBatch={open} />);

    await userEvent.click(await screen.findByTestId("approve-open"));
    // No dialog over the dialog: the step's body is the approval now.
    expect(screen.getAllByRole("dialog")).toHaveLength(1);
    const step = await screen.findByTestId("approve-step");
    expect(step.textContent).toContain("Approve “drive.mp4”?");
    expect(within(step).getByTestId("approve-start")).not.toBeNull();
    // The cut is folded behind its answer, and split by the stepper.
    expect(screen.getByTestId("partition-answer").textContent).toContain("One job");
    await userEvent.click(screen.getByTestId("partition-toggle"));
    await userEvent.click(screen.getByTestId("partition-split"));
    expect(screen.getByTestId("partition-answer").textContent).toContain("2 jobs of up to 25");
    // Add another source is still offered beside the approval.
    expect(screen.getByTestId("ingest-another")).not.toBeNull();

    await userEvent.click(screen.getByTestId("approve-submit"));

    const approved = await screen.findByTestId("approved-outcome");
    expect(approved.textContent).toContain("Approved against v3, cut into 2 jobs, and open for annotation.");
    const approve = sent.find((r) => r.method === "POST" && r.url.endsWith("/approve"))!;
    expect(JSON.parse(bodies.get(approve) as string)).toEqual({ partition: { kind: "by_size", size: 25 } });

    await userEvent.click(screen.getByTestId("open-batch"));
    expect(open).toHaveBeenCalledWith(BATCH_ID);
  });

  it("walks back out of the approval without approving anything", async () => {
    schemaExists(true);
    on("GET", new RegExp(`/batches/${BATCH_ID}$`), { status: 200, body: draftBatch() });
    await landBatch(<AddImages projectId={PROJECT} onOpenBatch={vi.fn()} />);

    await userEvent.click(await screen.findByTestId("approve-open"));
    await screen.findByTestId("approve-step");
    await userEvent.click(screen.getByTestId("approve-back"));
    expect(screen.queryByTestId("approve-step")).toBeNull();
    expect(screen.getByTestId("run-outcome")).not.toBeNull();
    expect(sent.some((r) => r.url.endsWith("/approve"))).toBe(false);
  });

  it("says what approving needs when there is no schema, and offers the batch instead", async () => {
    schemaExists(false);
    on("GET", new RegExp(`/batches/${BATCH_ID}$`), { status: 200, body: draftBatch() });
    const schema = vi.fn();
    await landBatch(<AddImages projectId={PROJECT} onOpenBatch={vi.fn()} onOpenSchema={schema} />);

    const remedy = await screen.findByTestId("approve-needs-schema");
    expect(remedy.textContent).toContain("Approving needs a schema");
    expect(screen.queryByTestId("approve-open")).toBeNull();
    expect(screen.getByTestId("open-batch").textContent).toBe("Open the batch");
    await userEvent.click(screen.getByTestId("approve-needs-schema-go"));
    expect(schema).toHaveBeenCalledOnce();
  });

  it("offers no approval on a batch that does not declare it", async () => {
    schemaExists(true);
    on("GET", new RegExp(`/batches/${BATCH_ID}$`), { status: 200, body: draftBatch({ allowed_actions: ["edit_membership"] }) });
    await landBatch(<AddImages projectId={PROJECT} onOpenBatch={vi.fn()} />);

    await waitFor(() => expect(screen.getByTestId("run-outcome").textContent).toContain("It holds 30 images."));
    expect(screen.queryByTestId("approve-open")).toBeNull();
    expect(screen.getByTestId("open-batch")).not.toBeNull();
  });

  it("starts the walk over for another source, and lists the batches this session made", async () => {
    schemaExists(true);
    on("GET", new RegExp(`/batches/${BATCH_ID}$`), { status: 200, body: draftBatch() });
    await landBatch(<AddImages projectId={PROJECT} onOpenBatch={vi.fn()} />);

    await userEvent.click(screen.getByTestId("ingest-another"));
    expect(screen.getByTestId("step-1").dataset.state).toBe("active");
    expect(screen.getByTestId("landed").textContent).toContain("“drive.mp4”");
    expect(screen.getByTestId("dropzone")).not.toBeNull();
  });
});

/**
 * Closing hides the flow; it does not discard it.
 *
 * The host keeps the dialog mounted while it is closed, so a run somebody
 * closed the dialog on still polls — and still refreshes the batch table when
 * it lands — and Add images reopens on it. A flow that has settled starts over.
 */
describe("closing and opening again", () => {
  function Host(): JSX.Element {
    const [open, setOpen] = useState(true);
    return (
      <>
        <button type="button" data-testid="reopen" onClick={() => setOpen(true)}>
          Add images
        </button>
        <AddImagesDialog projectId={PROJECT} open={open} onOpenChange={setOpen} />
      </>
    );
  }

  beforeEach(() => {
    on("GET", /\/batches$/, { status: 200, body: { items: [], total: 0 } });
    on("POST", /\/sources\/images$/, { status: 201, body: IMAGE_SOURCE });
    on("POST", /\/ingest-jobs$/, { status: 202, body: job({ state: "running", processed: 0 }) });
  });

  it("keeps a run in flight, and reopens on it", async () => {
    on("GET", /\/ingest-jobs\//, { status: 200, body: job({ state: "running", processed: 3, batch_id: null }) });
    renderWithData(<Host />);
    await choose([pick("a.png", "image/png")]);
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("source-card");
    await userEvent.click(screen.getByTestId("start-ingest"));
    await screen.findByTestId("run-progress");

    await userEvent.click(screen.getByTestId("add-images-close"));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

    await userEvent.click(screen.getByTestId("reopen"));
    expect((await screen.findByTestId("run-progress")).textContent).toBe("3 of 25");
    expect(screen.getByTestId("step-3").dataset.state).toBe("active");
  });

  it("starts over once the flow has settled", async () => {
    on("GET", /\/ingest-jobs\//, { status: 200, body: job({ batch_id: null }) });
    renderWithData(<Host />);
    await choose([pick("a.png", "image/png")]);
    await userEvent.click(screen.getByTestId("register-source"));
    await screen.findByTestId("source-card");
    await userEvent.click(screen.getByTestId("start-ingest"));
    await screen.findByTestId("run-outcome");

    await userEvent.click(screen.getByTestId("add-images-close"));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await userEvent.click(screen.getByTestId("reopen"));

    expect(await screen.findByTestId("dropzone")).not.toBeNull();
    expect(screen.getByTestId("step-1").dataset.state).toBe("active");
  });
});

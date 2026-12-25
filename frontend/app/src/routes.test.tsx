/**
 * The route table's promises, held without a browser.
 *
 * `ui-core` imports no router, so whether a URL lands on the right screen — and
 * where an old address goes — is a claim only this package can make. Each test
 * mounts the real `AppRoutes` under a `MemoryRouter` at one address, behind a
 * token so the gate opens, and reads where the router ended up. The screens
 * themselves reach a stub that answers nothing, which is fine: the question here
 * is the address, never the data.
 */

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { setThemePreference, THEME_PREF_STORAGE_KEY } from "@visionset/ui-core";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { JSX } from "react";
import { MemoryRouter, useLocation, useNavigate } from "react-router";

import { OssSessionProvider } from "./data/OssSession";
import { writeToken } from "./data/token";
import { AppRoutes, PARENT, projectRedirectTarget } from "./routes";

const PROJECT = "11111111-1111-4111-8111-111111111111";

const WORKSPACE_SETTINGS = {
  version: "9.8.7",
  tracking: {
    enabled: true,
    experiment: "visionset-dev",
    server: { scheme: "http", host: "mlflow", port: 5000 },
    auth: "none",
    ca_bundle_configured: false,
    client_certificate_configured: false,
    client_installed: true,
    problem: null,
  },
  executor: { variables: [{ name: "VISIONSET_JOB_WORKERS", value: 1, default: 1 }], problem: null },
};

const OPEN_PROJECTS_KEY = "visionset.open-projects";
const RAIL_KEY = "visionset.rail";

const PROJECT_BODY = {
  id: PROJECT,
  name: "Highway cameras",
  description: null,
  thumbnail_asset_id: null,
  thumbnail_hash: null,
  created_at: "2026-08-08T00:00:00Z",
};

const PROJECT_STATS = {
  project_id: PROJECT,
  asset_count: 3,
  annotated_asset_count: 0,
  annotation_count: 0,
  class_count: 0,
  annotated_pct: 0,
  classes: [],
  last_ingest_at: null,
};

let projectGone = false;
let deleted: string[] = [];

function Location(): JSX.Element {
  const location = useLocation();
  return <output data-testid="location">{`${location.pathname}${location.search}`}</output>;
}

function open(url: string): void {
  render(
    <MemoryRouter initialEntries={[url]}>
      <OssSessionProvider baseUrl="http://localhost/api">
        <AppRoutes />
        <Location />
      </OssSessionProvider>
    </MemoryRouter>,
  );
}

function openUnder(basename: string, url: string): void {
  render(
    <MemoryRouter basename={basename} initialEntries={[url]}>
      <OssSessionProvider baseUrl="http://localhost/api">
        <AppRoutes />
        <Location />
      </OssSessionProvider>
    </MemoryRouter>,
  );
}

async function landed(): Promise<string> {
  let where = "";
  await waitFor(() => {
    where = screen.getByTestId("location").textContent ?? "";
    // A redirect is a second render; the probe's first answer is the address
    // it was given, so the wait is for anything *but* a bare project URL.
    expect(where).not.toMatch(/^\/projects\/[^/]+(\?.*)?$/);
  });
  return where;
}

describe("projectRedirectTarget", () => {
  it("sends a bare project URL to its default section", () => {
    expect(projectRedirectTarget(PROJECT, "")).toBe(`/projects/${PROJECT}/overview`);
  });

  it("turns ?tab= into the section segment, keeping every other parameter", () => {
    expect(projectRedirectTarget(PROJECT, "?tab=schema&foo=1&bar=2")).toBe(
      `/projects/${PROJECT}/schema?foo=1&bar=2`,
    );
  });

  it("carries a ?tab= that has moved to where it went, and an unknown one to the default", () => {
    expect(projectRedirectTarget(PROJECT, "?tab=versions")).toBe(`/projects/${PROJECT}/schema`);
    // `batches` was a section until its list moved onto the Overview.
    expect(projectRedirectTarget(PROJECT, "?tab=batches")).toBe(`/projects/${PROJECT}/overview`);
    expect(projectRedirectTarget(PROJECT, "?tab=nonsense")).toBe(`/projects/${PROJECT}/overview`);
  });
});

describe("the project's addresses", () => {
  beforeEach(() => {
    writeToken("a-token");
    // Every screen's reads reach this and get nothing; the address is the
    // question, and a screen in its error state answers it as well as a loaded one.
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify({ detail: "stub" }), { status: 404 })),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("redirects the bare project URL to Overview", async () => {
    open(`/projects/${PROJECT}`);
    expect(await landed()).toBe(`/projects/${PROJECT}/overview`);
  });

  it("keeps the other query parameters when it turns ?tab= into the section", async () => {
    // The mutation anchor: reverting the `?tab=` redirect turns this red.
    open(`/projects/${PROJECT}?tab=schema&foo=1`);
    expect(await landed()).toBe(`/projects/${PROJECT}/schema?foo=1`);
  });

  it("redirects the old Batches section address to Overview, replacing the entry", async () => {
    // `batches` was a bookmarkable section; its list now lives on the Overview.
    open(`/projects/${PROJECT}/batches`);
    await waitFor(() =>
      expect(screen.getByTestId("location").textContent).toBe(`/projects/${PROJECT}/overview`),
    );
  });

  it("lands a batch's old gallery address on its panel in the Overview, replacing the entry", async () => {
    // A batch had a page of its own; it now opens beside the Overview's list,
    // where every action on it lives, and the old link still means that batch.
    open(`/projects/${PROJECT}/batches/b-1`);
    await waitFor(() =>
      expect(screen.getByTestId("location").textContent).toBe(`/projects/${PROJECT}/overview?batch=b-1`),
    );
  });

  it("spells a batch as the Overview holding it open", () => {
    expect(PARENT.batch(PROJECT, "b-1")).toBe(`/projects/${PROJECT}/overview?batch=b-1`);
  });

  it("spells a batch's images as the Images section narrowed, not the Overview's panel", () => {
    expect(PARENT.batchAssets(PROJECT, "b-1")).toBe(`/projects/${PROJECT}/images?batch=b-1`);
    expect(PARENT.batchAssets(PROJECT, "a b")).toBe(`/projects/${PROJECT}/images?batch=a%20b`);
  });

  it("keeps ?batch= on Images as that section's own parameter, and leaves the address as it was", async () => {
    open(`/projects/${PROJECT}/images?batch=b-1`);
    await screen.findByTestId("project-screen");
    expect(screen.getByTestId("location").textContent).toBe(`/projects/${PROJECT}/images?batch=b-1`);
  });

  it("answers the dataset's old address as the Dataset section itself", async () => {
    // It used to redirect to `?tab=dataset`; it is a real section now, so the
    // promise is kept by the route rather than by a bounce.
    open(`/projects/${PROJECT}/dataset`);
    await screen.findByTestId("project-screen");
    expect(screen.getByTestId("location").textContent).toBe(`/projects/${PROJECT}/dataset`);
    await screen.findByTestId("dataset-screen");
  });

  it("says not found for a segment that was never a section", async () => {
    open(`/projects/${PROJECT}/nonsense`);
    await screen.findByText("No such page");
    expect(screen.getByTestId("location").textContent).toBe(`/projects/${PROJECT}/nonsense`);
  });

  it("spells every parent as a section, never as a bare project URL", () => {
    expect(PARENT.project(PROJECT)).toBe(`/projects/${PROJECT}/overview`);
    expect("batches" in PARENT).toBe(false);
    expect(PARENT.dataset(PROJECT)).toBe(`/projects/${PROJECT}/dataset`);
    expect(PARENT.schema(PROJECT)).toBe(`/projects/${PROJECT}/schema`);
  });

  it("spells a project's section links with the wheel's /app base, so a new tab reaches the app and not the API", async () => {
    openUnder("/app", `/app/projects/${PROJECT}/overview`);
    const nav = await screen.findByRole("navigation", { name: "Project" });
    const hrefs = within(nav)
      .getAllByRole("link")
      .map((link) => link.getAttribute("href"));
    expect(hrefs).toEqual([
      `/app/projects/${PROJECT}/overview`,
      `/app/projects/${PROJECT}/images`,
      `/app/projects/${PROJECT}/schema`,
      `/app/projects/${PROJECT}/dataset`,
    ]);
  });
});

describe("the rail and the project bar", () => {
  const DATASET = "22222222-2222-4222-8222-222222222222";
  let assets = 3;
  beforeEach(() => {
    writeToken("a-token");
    assets = 3;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const request = input instanceof Request ? input : new Request(String(input), init);
        const path = new URL(request.url).pathname;
        const json = (body: unknown): Response =>
          new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
        if (path.endsWith(`/projects/${PROJECT}`)) return json(PROJECT_BODY);
        if (path.endsWith(`/projects/${PROJECT}/stats`)) return json({ ...PROJECT_STATS, asset_count: assets });
        // What the tabs' counts read: the classes in force, the dataset and its stats.
        if (path.endsWith(`/projects/${PROJECT}/schema`)) {
          return json({ project_id: PROJECT, version: 2, classes: [{ name: "car", geometries: ["bbox"], color: null, attributes: [] }] });
        }
        if (path.endsWith(`/projects/${PROJECT}/dataset`)) return json({ id: DATASET, project_id: PROJECT, name: "trunk", description: null });
        if (path.endsWith(`/datasets/${DATASET}/stats`)) {
          return json({ dataset_id: DATASET, asset_count: 2, annotated_asset_count: 2, annotation_count: 5, sequenced_asset_count: 0, group_labelled_asset_count: 0, classes: [] });
        }
        return new Response(JSON.stringify({ detail: "stub" }), { status: 404 });
      }),
    );
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.removeItem(RAIL_KEY);
    localStorage.removeItem(OPEN_PROJECTS_KEY);
  });

  it("lists a project's sections as the project bar's tabs, never in the rail, with Projects lit as the place you are inside", async () => {
    localStorage.setItem(RAIL_KEY, "expanded");
    open(`/projects/${PROJECT}/images`);
    const nav = await screen.findByRole("navigation", { name: "Project" });
    expect(within(nav).getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual([
      `/projects/${PROJECT}/overview`,
      `/projects/${PROJECT}/images`,
      `/projects/${PROJECT}/schema`,
      `/projects/${PROJECT}/dataset`,
    ]);
    expect(screen.getByTestId("nav-images").getAttribute("aria-current")).toBe("page");
    // The rail holds the workspace's destinations only.
    const rail = screen.getByTestId("app-rail");
    expect(within(rail).getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual(["/projects", "/models", "/settings"]);
    expect(screen.getByTestId("rail-projects").getAttribute("aria-current")).toBeNull();
    expect(screen.getByTestId("rail-projects").getAttribute("data-state")).toBe("inside");
  });

  it("does not light Projects as inside off a project's routes", async () => {
    open("/models");
    await screen.findByTestId("models-screen");
    expect(screen.getByTestId("rail-projects").getAttribute("data-state")).toBeNull();
  });
});

describe("the Settings page's addresses", () => {
  beforeEach(() => {
    writeToken("a-token");
    projectGone = false;
    deleted = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const request = input instanceof Request ? input : new Request(String(input), init);
        const url = new URL(request.url);
        const path = url.pathname;
        const json = (body: unknown, status = 200): Response =>
          new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
        if (path.endsWith(`/projects/${PROJECT}`) && request.method === "DELETE") {
          deleted.push(url.search);
          projectGone = true;
          return new Response(null, { status: 204 });
        }
        if (path.endsWith(`/projects/${PROJECT}`)) {
          return projectGone
            ? json({ code: "PROJECT_NOT_FOUND", message: "no such project", detail: null }, 404)
            : json(PROJECT_BODY);
        }
        if (path.endsWith(`/projects/${PROJECT}/stats`)) return json(PROJECT_STATS);
        if (path.endsWith("/health")) {
          return new Response(JSON.stringify({ status: "ok", version: "9.8.7" }), {
            status: 200,
            headers: { "content-type": "application/json" },
          });
        }
        if (path.endsWith("/settings")) {
          return new Response(JSON.stringify(WORKSPACE_SETTINGS), {
            status: 200,
            headers: { "content-type": "application/json" },
          });
        }
        return new Response(JSON.stringify({ detail: "stub" }), { status: 404 });
      }),
    );
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    setThemePreference("system");
    localStorage.removeItem(THEME_PREF_STORAGE_KEY);
    localStorage.removeItem(OPEN_PROJECTS_KEY);
    document.documentElement.classList.remove("dark");
  });

  it("sends a project's old settings address to the project, whose menu edits its details now", async () => {
    open(`/settings/projects/${PROJECT}`);
    await waitFor(() => expect(screen.getByTestId("location").textContent).toBe(`/projects/${PROJECT}/overview`));
  });

  it("lights the rail's Settings entry on a section's address, and marks that section in the index", async () => {
    open("/settings/about");
    await screen.findByTestId("settings-version");
    expect(screen.getByTestId("rail-settings").getAttribute("aria-current")).toBe("page");
    expect(screen.getByTestId("settings-nav-about").getAttribute("aria-current")).toBe("location");
    expect(screen.getByTestId("settings-nav-about").getAttribute("href")).toBe("/settings/about");
  });

  it("redirects /settings to its first section", async () => {
    open("/settings");
    await waitFor(() => expect(screen.getByTestId("location").textContent).toBe("/settings/appearance"));
    await screen.findByTestId("settings-screen");
  });

  it("replaces the bare address rather than leaving a bounce in the history", async () => {
    render(
      <MemoryRouter initialEntries={["/projects", "/settings"]} initialIndex={1}>
        <OssSessionProvider baseUrl="http://localhost/api">
          <AppRoutes />
          <Location />
          <BackButton />
        </OssSessionProvider>
      </MemoryRouter>,
    );
    await screen.findByTestId("settings-screen");
    expect(screen.getByTestId("location").textContent).toBe("/settings/appearance");
    screen.getByTestId("back").click();
    await waitFor(() => expect(screen.getByTestId("location").textContent).toBe("/projects"));
  });

  it("shows the version the server reports", async () => {
    open("/settings/about");
    expect((await screen.findByTestId("settings-version")).textContent).toBe("9.8.7");
  });

  it("opens Integrations at its own address", async () => {
    open("/settings/integrations");
    expect((await screen.findByTestId("settings-tracking-experiment")).textContent).toBe("visionset-dev");
  });

  it("opens Server at its own address", async () => {
    open("/settings/server");
    // The row is the field: its label, then the value beside its default.
    expect((await screen.findByTestId("settings-executor-VISIONSET_JOB_WORKERS")).textContent).toMatch(/^Workers1 · default/);
  });

  it("links Integrations to the Models page through the router", async () => {
    const user = userEvent.setup();
    open("/settings/integrations");
    const link = await screen.findByRole("link", { name: "Open Models" });
    expect(link.getAttribute("href")).toBe("/models");
    await user.click(link);
    await waitFor(() => expect(screen.getByTestId("location").textContent).toBe("/models"));
  });

  it("says not found for a section that does not exist", async () => {
    open("/settings/nowhere");
    await screen.findByText("No such page");
    expect(screen.getByTestId("location").textContent).toBe("/settings/nowhere");
  });

  it("switches the page's theme from Appearance and keeps the choice in this browser", async () => {
    const user = userEvent.setup();
    open("/settings/appearance");
    await user.click(await screen.findByRole("radio", { name: "Dark" }));
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    expect(localStorage.getItem(THEME_PREF_STORAGE_KEY)).toBe("dark");
    expect(screen.getByRole("radio", { name: "Dark" }).getAttribute("aria-checked")).toBe("true");
    await user.click(screen.getByRole("radio", { name: "Light" }));
    expect(document.documentElement.classList.contains("dark")).toBe(false);
    expect(localStorage.getItem(THEME_PREF_STORAGE_KEY)).toBe("light");
  });

  it("leaves the theme off the rail", async () => {
    open("/settings/appearance");
    await screen.findByTestId("settings-screen");
    expect(screen.queryByTestId("rail-theme")).toBeNull();
    expect(screen.queryByRole("button", { name: /^Theme/ })).toBeNull();
  });

  it("lights the rail's Settings entry on every Settings address, and only there", async () => {
    open("/settings/about");
    await screen.findByTestId("settings-screen");
    const entry = screen.getByTestId("rail-settings");
    expect(entry.getAttribute("aria-current")).toBe("page");
    expect(entry.getAttribute("href")).toBe("/settings");
    expect(entry.getAttribute("aria-label")).toBe("Settings");
    expect(screen.getByTestId("rail-projects").getAttribute("aria-current")).toBeNull();
  });

  it("leaves the Settings entry unlit elsewhere", async () => {
    open("/models");
    await screen.findByTestId("models-screen");
    expect(screen.getByTestId("rail-settings").getAttribute("aria-current")).toBeNull();
    expect(screen.getByTestId("rail-models").getAttribute("aria-current")).toBe("page");
  });

  it("spells the first section outright and every section as a segment", () => {
    expect(PARENT.settings).toBe("/settings/appearance");
    expect(PARENT.settingsSection("about")).toBe("/settings/about");
    expect(PARENT.settingsSection("integrations")).toBe("/settings/integrations");
    expect(PARENT.settingsSection("server")).toBe("/settings/server");
  });

  it("spells Settings' section links with the wheel's /app base", async () => {
    openUnder("/app", "/app/settings/about");
    await screen.findByTestId("settings-version");
    expect(screen.getByTestId("settings-nav-about").getAttribute("href")).toBe("/app/settings/about");
  });
});

function BackButton(): JSX.Element {
  const navigate = useNavigate();
  return <button type="button" data-testid="back" onClick={() => void navigate(-1)} />;
}

describe("the browser tab's title", () => {
  const BATCH = "33333333-3333-4333-8333-333333333333";
  const JOB = "44444444-4444-4444-8444-444444444444";
  const progress = { total: 1, unannotated: 1, pre_labeled: 0, annotated: 0, skipped: 0, review_pending: 0, accepted: 0 };
  const bodies: Record<string, unknown> = {
    [`/projects/${PROJECT}`]: PROJECT_BODY,
    [`/jobs/${JOB}`]: { id: JOB, batch_id: BATCH, state: "pending", asset_count: 1, assignee: null, pre_label_run: null, allowed_actions: [] },
    [`/batches/${BATCH}`]: {
      id: BATCH,
      project_id: PROJECT,
      name: "Night run",
      state: "in_annotation",
      asset_count: 1,
      promoted_asset_count: 0,
      schema_version: 2,
      parent_batch_id: null,
      modalities: ["image"],
      pre_label_run: null,
      progress,
      allowed_actions: [],
    },
  };

  beforeEach(() => {
    writeToken("a-token");
    document.title = "Robomous VisionSet";
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const request = input instanceof Request ? input : new Request(String(input), init);
        const body = bodies[new URL(request.url).pathname.replace(/^\/api/, "")];
        return new Response(JSON.stringify(body ?? { detail: "stub" }), {
          status: body === undefined ? 404 : 200,
          headers: { "content-type": "application/json" },
        });
      }),
    );
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.removeItem(OPEN_PROJECTS_KEY);
  });

  it.each([
    ["/projects", "Projects · VisionSet"],
    ["/models", "Models · VisionSet"],
    ["/settings/about", "About · Settings · VisionSet"],
    [`/projects/${PROJECT}/dataset`, "Dataset · Highway cameras · VisionSet"],
    [`/projects/${PROJECT}/overview?add=images`, "Add images · Highway cameras · VisionSet"],
    [`/jobs/${JOB}`, "Annotate · Night run · Highway cameras · VisionSet"],
    ["/nowhere", "Page not found · VisionSet"],
  ])("names %s", async (url, title) => {
    open(url);
    await waitFor(() => expect(document.title).toBe(title));
  });

  it("names the page before the project is read", async () => {
    vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>(() => undefined)));
    open(`/projects/${PROJECT}/schema`);
    await waitFor(() => expect(document.title).toBe("Classes · VisionSet"));
  });

  it("follows navigation inside the app", async () => {
    open(`/projects/${PROJECT}/images`);
    await waitFor(() => expect(document.title).toBe("Assets · Highway cameras · VisionSet"));
    await userEvent.click(screen.getByTestId("nav-schema"));
    await waitFor(() => expect(document.title).toBe("Classes · Highway cameras · VisionSet"));
    await userEvent.click(screen.getByTestId("rail-models"));
    await waitFor(() => expect(document.title).toBe("Models · VisionSet"));
  });
});

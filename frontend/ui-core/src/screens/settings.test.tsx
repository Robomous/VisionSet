import { screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { clearPrefs, readPref, writePref } from "../data/prefs";
import type { ThemePreference } from "../lib/theme";
import type { Connection } from "../data/inferenceQueries";
import { renderWithData } from "../testing/dataHarness";
import { SettingsScreen, TRACKING_DOCS_URL } from "./SettingsScreen";
import type { WorkspaceSettings } from "./settingsQueries";
import { DEFAULT_SETTINGS_SECTION, isSettingsSection, SETTINGS_NAV_GROUPS, SETTINGS_SECTIONS } from "./settingsSections";

type Answer = { status: number; body: unknown };
let health: Answer;
let workspace: Answer;
let connections: Answer;
let asked: string[];

function settingsOf(overrides: { tracking?: Partial<WorkspaceSettings["tracking"]>; executor?: Partial<WorkspaceSettings["executor"]> } = {}): WorkspaceSettings {
  return {
    version: "1.2.3",
    tracking: {
      enabled: true,
      experiment: "visionset",
      server: { scheme: "https", host: "mlflow.example", port: 5000 },
      auth: "token",
      ca_bundle_configured: true,
      client_certificate_configured: false,
      client_installed: true,
      problem: null,
      ...overrides.tracking,
    },
    executor: {
      variables: [
        { name: "VISIONSET_JOB_WORKERS", value: 2, default: 1 },
        { name: "VISIONSET_JOB_POLL_INTERVAL_S", value: 1, default: 1 },
        { name: "VISIONSET_JOB_PROGRESS_MIN_INTERVAL_S", value: 0.5, default: 0.5 },
      ],
      problem: null,
      ...overrides.executor,
    },
  };
}

function connectionOf(id: string, setup_state: Connection["setup_state"]): Connection {
  return {
    id,
    name: id,
    connection_type: "http",
    model_id: "acme/detector",
    model_revision: "main",
    device: null,
    precision: null,
    endpoint_url: "https://models.example/v1/predict",
    provider_id: null,
    credential_env: "MODELS_KEY",
    origin: "custom",
    setup_state,
    allowed_actions: ["update", "delete"],
    capabilities: [],
    produces: [],
    download: null,
    integrity_check: null,
    created_at: "2026-08-08T00:00:00Z",
    updated_at: "2026-08-08T00:00:00Z",
  };
}

beforeEach(() => {
  health = { status: 200, body: { status: "ok", version: "1.2.3" } };
  workspace = { status: 200, body: settingsOf() };
  connections = { status: 200, body: { items: [], total: 0 } };
  asked = [];
  vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(String(input), init);
    const path = new URL(request.url).pathname;
    asked.push(path);
    const answer = path.endsWith("/health")
      ? health
      : path.endsWith("/settings")
        ? workspace
        : path.endsWith("/inference/connections")
          ? connections
          : { status: 500, body: { detail: "unstubbed" } };
    return Promise.resolve(
      new Response(JSON.stringify(answer.body), {
        status: answer.status,
        headers: { "content-type": "application/json" },
      }),
    );
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
  clearPrefs();
});

const THEME = { theme: "system", onThemeChange: () => {}, onOpenModels: () => {} } as const;

describe("the settings sections", () => {
  it("opens on Appearance, and lists only the sections with content", () => {
    expect(SETTINGS_SECTIONS).toEqual(["appearance", "browser", "integrations", "server", "about"]);
    expect(DEFAULT_SETTINGS_SECTION).toBe("appearance");
  });

  it("puts the workspace's sections under one labelled group", () => {
    expect(SETTINGS_NAV_GROUPS.map((group) => group.label)).toEqual([null, "Workspace"]);
    expect(SETTINGS_NAV_GROUPS.flatMap((group) => group.sections)).toEqual(SETTINGS_SECTIONS);
  });

  it("knows its own segments and nothing else", () => {
    expect(isSettingsSection("about")).toBe(true);
    expect(isSettingsSection("appearance")).toBe(true);
    expect(isSettingsSection("browser")).toBe(true);
    expect(isSettingsSection("integrations")).toBe(true);
    expect(isSettingsSection("server")).toBe(true);
    expect(isSettingsSection("project")).toBe(false);
    expect(isSettingsSection(undefined)).toBe(false);
  });
});

describe("SettingsScreen", () => {
  it("shows the version the server reports", async () => {
    renderWithData(<SettingsScreen section="about" {...THEME} onSectionChange={() => {}} />);
    expect((await screen.findByTestId("settings-version")).textContent).toBe("1.2.3");
    expect(asked.some((path) => path.endsWith("/health"))).toBe(true);
  });

  it("says the version is not reported when the answer carries none", async () => {
    health = { status: 200, body: { status: "ok" } };
    renderWithData(<SettingsScreen section="about" {...THEME} onSectionChange={() => {}} />);
    expect((await screen.findByTestId("settings-version")).textContent).toBe("Not reported");
  });

  it("renders a failed read as an alert, not as an empty group", async () => {
    health = { status: 500, body: { code: "INTERNAL_ERROR", message: "no", detail: null } };
    renderWithData(<SettingsScreen section="about" {...THEME} onSectionChange={() => {}} />);
    const group = screen.getByTestId("settings-about");
    expect(await within(group).findByRole("alert")).toBeTruthy();
    expect(screen.queryByTestId("settings-version")).toBeNull();
  });

  it("names the page and the group, and says the group's scope", async () => {
    renderWithData(<SettingsScreen section="about" {...THEME} onSectionChange={() => {}} />);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Settings");
    const group = screen.getByRole("region", { name: "About" });
    expect(within(group).getByText("Workspace")).toBeTruthy();
    await screen.findByTestId("settings-version");
  });

  it("draws each section as a link the host spelled, marking the open one", async () => {
    renderWithData(
      <SettingsScreen section="about" {...THEME} hrefFor={(section) => `/settings/${section}`} onSectionChange={() => {}} />,
    );
    const nav = screen.getByRole("navigation", { name: "Settings sections" });
    const links = within(nav).getAllByRole("link");
    expect(links.map((link) => link.getAttribute("href"))).toEqual([
      "/settings/appearance",
      "/settings/browser",
      "/settings/integrations",
      "/settings/server",
      "/settings/about",
    ]);
    expect(links.map((link) => link.getAttribute("aria-current"))).toEqual([null, null, null, null, "page"]);
    const group = within(nav).getByRole("group", { name: "Workspace" });
    expect(within(group).getAllByRole("link").map((link) => link.textContent)).toEqual(["Integrations", "Server", "About"]);
    await screen.findByTestId("settings-version");
  });

  it("turns a plain click into the host's navigation and leaves a modified one to the browser", async () => {
    const user = userEvent.setup();
    const onSectionChange = vi.fn();
    renderWithData(
      <SettingsScreen section="about" {...THEME} hrefFor={(section) => `/settings/${section}`} onSectionChange={onSectionChange} />,
    );
    const link = screen.getByTestId("settings-nav-about");
    await user.click(link);
    expect(onSectionChange).toHaveBeenCalledWith("about");

    onSectionChange.mockClear();
    // jsdom cannot open a new tab; stop the default only after the screen has seen the click.
    const stopNavigation = (event: Event): void => event.preventDefault();
    document.addEventListener("click", stopNavigation);
    await user.keyboard("{Control>}");
    await user.click(link);
    await user.keyboard("{/Control}");
    document.removeEventListener("click", stopNavigation);
    expect(onSectionChange).not.toHaveBeenCalled();
    await screen.findByTestId("settings-version");
  });

  it("falls back to buttons when the host spells no URLs", async () => {
    const user = userEvent.setup();
    const onSectionChange = vi.fn();
    renderWithData(<SettingsScreen section="about" {...THEME} onSectionChange={onSectionChange} />);
    const nav = screen.getByRole("navigation", { name: "Settings sections" });
    expect(within(nav).queryAllByRole("link")).toHaveLength(0);
    await user.click(within(nav).getByRole("button", { name: "About" }));
    expect(onSectionChange).toHaveBeenCalledWith("about");
    await screen.findByTestId("settings-version");
  });
});

describe("the Appearance section", () => {
  function renderAppearance(theme: ThemePreference, onThemeChange = vi.fn()): typeof onThemeChange {
    renderWithData(
      <SettingsScreen
        section="appearance"
        onSectionChange={() => {}}
        theme={theme}
        onThemeChange={onThemeChange}
        onOpenModels={() => {}}
      />,
    );
    return onThemeChange;
  }

  it("offers System, Light and Dark as radios, the host's choice checked", () => {
    renderAppearance("light");
    const group = screen.getByRole("radiogroup", { name: "Theme" });
    const radios = ["System", "Light", "Dark"].map((name) => within(group).getByRole("radio", { name }));
    expect(within(group).getAllByRole("radio")).toEqual(radios);
    expect(radios.map((radio) => radio.getAttribute("aria-checked"))).toEqual(["false", "true", "false"]);
  });

  it("names the group, its scope, and where the choice is kept", () => {
    renderAppearance("system");
    const card = screen.getByRole("region", { name: "Theme" });
    expect(within(card).getByText("This browser")).toBeTruthy();
    expect(within(card).getByText(/Stored in this browser only\. It never reaches the server/)).toBeTruthy();
  });

  it("reports a picked tile to the host and sets nothing itself", async () => {
    const user = userEvent.setup();
    const onThemeChange = renderAppearance("system");
    await user.click(screen.getByTestId("settings-theme-dark"));
    expect(onThemeChange).toHaveBeenCalledWith("dark");
    expect(document.documentElement.classList.contains("dark")).toBe(false);
    expect(readPref("theme")).toBeNull();
  });

  it("is operable from the keyboard alone", async () => {
    const user = userEvent.setup();
    const onThemeChange = renderAppearance("system");
    for (let stop = 0; stop <= SETTINGS_SECTIONS.length; stop += 1) await user.tab();
    expect(document.activeElement).toBe(screen.getByRole("radio", { name: "System" }));
    // A browser checks on the arrow's focus; jsdom moves focus only, so Space confirms.
    await user.keyboard("{ArrowRight}");
    expect(document.activeElement).toBe(screen.getByRole("radio", { name: "Light" }));
    await user.keyboard("[Space]");
    expect(onThemeChange).toHaveBeenLastCalledWith("light");
  });
});

describe("the This browser section", () => {
  function renderBrowser(): void {
    renderWithData(<SettingsScreen section="browser" onSectionChange={() => {}} {...THEME} />);
  }

  it("resets panel widths and nothing else, and says it did", async () => {
    const user = userEvent.setup();
    writePref("detail-width:model-sheet", "600");
    writePref("autolabel.dismissed.p1", "4");
    writePref("theme", "dark");
    renderBrowser();
    await user.click(screen.getByRole("button", { name: "Reset layout" }));
    expect(readPref("detail-width:model-sheet")).toBeNull();
    expect(readPref("autolabel.dismissed.p1")).toBe("4");
    expect(readPref("theme")).toBe("dark");
    expect(screen.getByTestId("settings-reset-layout-status").textContent).toBe(
      "Panel widths are back to their defaults.",
    );
  });

  it("brings dismissed tips back and nothing else, and says it did", async () => {
    const user = userEvent.setup();
    writePref("autolabel.dismissed.p1", "4");
    writePref("annotator.precise-device", "seen");
    writePref("detail-width:batch-sheet", "500");
    renderBrowser();
    await user.click(screen.getByRole("button", { name: "Show again" }));
    expect(readPref("autolabel.dismissed.p1")).toBeNull();
    expect(readPref("annotator.precise-device")).toBeNull();
    expect(readPref("detail-width:batch-sheet")).toBe("500");
    expect(screen.getByTestId("settings-reset-tips-status").textContent).toBe("Dismissed tips will show again.");
  });

  it("tells nothing-to-do apart from done", async () => {
    const user = userEvent.setup();
    renderBrowser();
    expect(screen.getByTestId("settings-reset-layout-status").textContent).toBe("");
    await user.click(screen.getByRole("button", { name: "Reset layout" }));
    expect(screen.getByTestId("settings-reset-layout-status").textContent).toMatch(/^Nothing to reset/);
    await user.click(screen.getByRole("button", { name: "Show again" }));
    expect(screen.getByTestId("settings-reset-tips-status").textContent).toMatch(/^Nothing to bring back/);
  });

  it("announces the answer, and describes each button by its row", () => {
    renderBrowser();
    const button = screen.getByRole("button", { name: "Reset layout" });
    expect(button.getAttribute("aria-describedby")).toBe("settings-reset-layout-description");
    expect(screen.getByTestId("settings-reset-layout-status").getAttribute("role")).toBe("status");
    expect(screen.getByRole("region", { name: "This browser" })).toBeTruthy();
  });
});

describe("the Integrations section", () => {
  function renderIntegrations(props: { modelsHref?: string; onOpenModels?: () => void } = {}): void {
    renderWithData(<SettingsScreen section="integrations" onSectionChange={() => {}} {...THEME} {...props} />);
  }

  it("shows the tracking facts the server reports, and says tracking is on", async () => {
    renderIntegrations();
    expect((await screen.findByTestId("settings-tracking-server")).textContent).toBe("https://mlflow.example:5000");
    expect(screen.getByTestId("settings-tracking-experiment").textContent).toBe("visionset");
    expect(screen.getByTestId("settings-tracking-auth").textContent).toBe("Token, configured");
    expect(screen.getByTestId("settings-tracking-certificates").textContent).toBe(
      "CA bundle configuredClient certificate not configured",
    );
    expect(screen.getByTestId("settings-tracking-client").textContent).toBe("Installed");
    expect(screen.getByTestId("settings-tracking-state").textContent).toBe("Enabled");
    expect(screen.queryByTestId("settings-tracking-problem")).toBeNull();
    expect(asked.some((path) => path.endsWith("/settings"))).toBe(true);
  });

  it("names a local store by its scheme, and an unset address as not set", async () => {
    workspace = { status: 200, body: settingsOf({ tracking: { server: { scheme: "file", host: null, port: null }, auth: "none" } }) };
    renderIntegrations();
    expect((await screen.findByTestId("settings-tracking-server")).textContent).toBe("file (local store)");
    expect(screen.getByTestId("settings-tracking-auth").textContent).toBe("None");
  });

  it("with tracking off, says so and shows only what is read", async () => {
    workspace = {
      status: 200,
      body: settingsOf({
        tracking: { enabled: false, experiment: null, server: null, auth: null, ca_bundle_configured: false, client_installed: false },
      }),
    };
    renderIntegrations();
    expect((await screen.findByTestId("settings-tracking-state")).textContent).toBe("Off");
    expect(screen.getByTestId("settings-tracking-off").textContent).toMatch(/VISIONSET_MLFLOW_ENABLED/);
    expect(screen.queryByTestId("settings-tracking-server")).toBeNull();
    expect(screen.getByTestId("settings-tracking-client").textContent).toBe("Not installed");
  });

  it("shows the refusal a run would meet", async () => {
    workspace = {
      status: 200,
      body: settingsOf({ tracking: { problem: "Install the MLflow client: pip install \"visionset[mlflow]\"." } }),
    };
    renderIntegrations();
    const problem = await screen.findByTestId("settings-tracking-problem");
    expect(problem.textContent).toMatch(/Install the MLflow client/);
  });

  it("offers no field to type into, says a change takes a restart, and links to the guide", async () => {
    renderIntegrations();
    const card = screen.getByRole("region", { name: "MLflow tracking" });
    await within(card).findByTestId("settings-tracking-server");
    expect(within(card).queryAllByRole("textbox")).toHaveLength(0);
    expect(card.querySelector("input")).toBeNull();
    expect(within(card).getByText(/a change takes a restart/)).toBeTruthy();
    const guide = within(card).getByRole("link", { name: "How to set up tracking" });
    expect(guide.getAttribute("href")).toBe(TRACKING_DOCS_URL);
    expect(guide.getAttribute("target")).toBe("_blank");
  });

  it("renders a failed read as an alert, not as an empty group", async () => {
    workspace = { status: 500, body: { code: "INTERNAL_ERROR", message: "no", detail: null } };
    renderIntegrations();
    const card = screen.getByTestId("settings-tracking");
    expect(await within(card).findByRole("alert")).toBeTruthy();
    expect(screen.queryByTestId("settings-tracking-state")).toBeNull();
  });

  it("counts the connections and links to Models, through the host", async () => {
    const user = userEvent.setup();
    const onOpenModels = vi.fn();
    connections = {
      status: 200,
      body: { items: [connectionOf("a", "ready"), connectionOf("b", "not_set_up"), connectionOf("c", "ready")], total: 3 },
    };
    renderIntegrations({ modelsHref: "/models", onOpenModels });
    const card = screen.getByRole("region", { name: "Models and connections" });
    await waitForText(within(card).getByTestId("settings-models-count"), "3 connections · 1 needs setup");
    const link = within(card).getByRole("link", { name: "Open Models" });
    expect(link.getAttribute("href")).toBe("/models");
    await user.click(link);
    expect(onOpenModels).toHaveBeenCalledOnce();
  });

  it("falls back to a button when the host spells no URL for Models", async () => {
    const user = userEvent.setup();
    const onOpenModels = vi.fn();
    renderIntegrations({ onOpenModels });
    await user.click(screen.getByRole("button", { name: "Open Models" }));
    expect(onOpenModels).toHaveBeenCalledOnce();
  });
});

describe("the Server section", () => {
  function renderServer(): void {
    renderWithData(<SettingsScreen section="server" onSectionChange={() => {}} {...THEME} />);
  }

  it("shows each executor variable beside its default", async () => {
    renderServer();
    const workers = await screen.findByTestId("settings-executor-VISIONSET_JOB_WORKERS");
    expect(workers.textContent).toBe("2 · default 1VISIONSET_JOB_WORKERS");
    expect(screen.getByTestId("settings-executor-VISIONSET_JOB_POLL_INTERVAL_S").textContent).toBe(
      "1 s · defaultVISIONSET_JOB_POLL_INTERVAL_S",
    );
    const card = screen.getByRole("region", { name: "Job executor" });
    expect(within(card).getByText("Workspace")).toBeTruthy();
    expect(within(card).getByText(/a change takes a restart/)).toBeTruthy();
    expect(card.querySelector("input")).toBeNull();
  });

  it("withholds the values and says which one is refused", async () => {
    workspace = {
      status: 200,
      body: settingsOf({
        executor: {
          variables: [{ name: "VISIONSET_JOB_WORKERS", value: null, default: 1 }],
          problem: "VISIONSET_JOB_WORKERS is not a valid value, and `visionset server` does not start until it is.",
        },
      }),
    };
    renderServer();
    expect((await screen.findByTestId("settings-executor-problem")).textContent).toMatch(/VISIONSET_JOB_WORKERS/);
    expect(screen.getByTestId("settings-executor-VISIONSET_JOB_WORKERS").textContent).toMatch(/^Not read/);
  });

  it("renders a failed read as an alert", async () => {
    workspace = { status: 500, body: { code: "INTERNAL_ERROR", message: "no", detail: null } };
    renderServer();
    expect(await within(screen.getByTestId("settings-executor")).findByRole("alert")).toBeTruthy();
  });
});

async function waitForText(element: HTMLElement, text: string): Promise<void> {
  await vi.waitFor(() => expect(element.textContent).toBe(text));
}

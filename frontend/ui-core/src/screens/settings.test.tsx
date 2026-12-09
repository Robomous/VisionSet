import { cleanup, screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { clearPrefs, KEEP_DRAWING_TOOL_PREF, readFlagPref, readPref, writePref } from "../data/prefs";
import type { ThemePreference } from "../lib/theme";
import type { Connection } from "../data/inferenceQueries";
import { renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { ProjectDetailsDialog } from "./ProjectFrame";
import { SettingsScreen, TRACKING_DOCS_URL } from "./SettingsScreen";
import type { SettingsAccess } from "./settings/AccessSection";
import type { Project } from "./queries";
import type { WorkspaceSettings } from "./settingsQueries";
import { DEFAULT_SETTINGS_SECTION, isSettingsSection, SETTINGS_NAV_GROUPS, SETTINGS_SECTIONS } from "./settingsSections";

type Answer = { status: number; body: unknown };
let health: Answer;
let workspace: Answer;
let connections: Answer;
let asked: string[];
/** Answers for the project routes, by method and path suffix; checked before the rest. */
let routes: Array<{ method: string; path: string; answer: Answer }>;
let sent: Array<{ method: string; path: string; search: string; body: unknown }>;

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
    weights_cache: null,
    created_at: "2026-08-08T00:00:00Z",
    updated_at: "2026-08-08T00:00:00Z",
  };
}

beforeEach(() => {
  // A scope's info card opens on focus, and Radix measures it.
  stubResizeObserver();
  health = { status: 200, body: { status: "ok", version: "1.2.3" } };
  workspace = { status: 200, body: settingsOf() };
  connections = { status: 200, body: { items: [], total: 0 } };
  asked = [];
  routes = [];
  sent = [];
  vi.stubGlobal("fetch", async (input: RequestInfo | URL, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(String(input), init);
    const url = new URL(request.url);
    const path = url.pathname;
    asked.push(path);
    const text = await request.clone().text();
    sent.push({ method: request.method, path, search: url.search, body: text === "" ? undefined : JSON.parse(text) });
    const routed = routes.find((one) => one.method === request.method && path.endsWith(one.path))?.answer;
    if (routed !== undefined) {
      return new Response(routed.status === 204 ? null : JSON.stringify(routed.body), {
        status: routed.status,
        headers: { "content-type": "application/json" },
      });
    }
    const answer = path.endsWith("/health")
      ? health
      : path.endsWith("/settings")
        ? workspace
        : path.endsWith("/inference/connections")
          ? connections
          : { status: 500, body: { detail: "unstubbed" } };
    return new Response(JSON.stringify(answer.body), {
      status: answer.status,
      headers: { "content-type": "application/json" },
    });
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
  clearPrefs();
});

const ACCESS: SettingsAccess = { credential: "session", adoptToken: async () => null };

const THEME = { theme: "system", onThemeChange: () => {}, onOpenModels: () => {} } as const;

describe("the settings sections", () => {
  it("opens on Appearance, and lists only the sections with content", () => {
    expect(SETTINGS_SECTIONS).toEqual(["appearance", "browser", "access", "integrations", "server", "about"]);
    expect(DEFAULT_SETTINGS_SECTION).toBe("appearance");
  });

  it("puts each section under the scope it belongs to, this browser's first", () => {
    expect(SETTINGS_NAV_GROUPS.map((group) => group.label)).toEqual(["This browser", "Workspace"]);
    expect(SETTINGS_NAV_GROUPS.flatMap((group) => group.sections)).toEqual(SETTINGS_SECTIONS);
  });

  it("knows its own segments and nothing else", () => {
    expect(isSettingsSection("about")).toBe(true);
    expect(isSettingsSection("appearance")).toBe(true);
    expect(isSettingsSection("browser")).toBe(true);
    expect(isSettingsSection("access")).toBe(true);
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
    const group = screen.getByTestId("settings-section-about");
    expect(await within(group).findByRole("alert")).toBeTruthy();
    expect(screen.queryByTestId("settings-version")).toBeNull();
  });

  it("is one page: every section on it, each under the scope it belongs to, said once", async () => {
    renderWithData(<SettingsScreen section="about" {...THEME} access={ACCESS} onSectionChange={() => {}} />);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Settings");
    const page = screen.getByTestId("settings-screen");
    for (const section of SETTINGS_SECTIONS) expect(within(page).getByTestId(`settings-section-${section}`)).toBeTruthy();
    expect(screen.getByRole("region", { name: "About" }).closest('[role="group"]')?.getAttribute("aria-label")).toBe("Workspace");
    // Said once, behind the info button beside the scope's name in the index — and reachable as its description.
    const workspaceInfo = screen.getByRole("img", { name: "About Workspace" });
    expect(screen.getByTestId("settings-scope-description-workspace").textContent).toMatch(/Set where the server starts; a change takes a restart/);
    expect(workspaceInfo.getAttribute("aria-describedby")).toBe(screen.getByTestId("settings-scope-description-workspace").id);
    expect(screen.getByTestId("settings-scope-description-browser").textContent).toMatch(/Nothing here is saved on the server/);
    // No strip on the page says it a second time.
    expect(within(page).queryByText(/Kept in this browser only/)).toBeNull();
    await screen.findByTestId("settings-version");
  });

  it("draws each section as a link the host spelled, marking the open one", async () => {
    renderWithData(
      <SettingsScreen section="about" {...THEME} access={ACCESS} hrefFor={(section) => `/settings/${section}`} onSectionChange={() => {}} />,
    );
    const nav = screen.getByRole("navigation", { name: "Settings sections" });
    const links = within(nav).getAllByRole("link");
    expect(links.map((link) => link.getAttribute("href"))).toEqual([
      "/settings/appearance",
      "/settings/browser",
      "/settings/access",
      "/settings/integrations",
      "/settings/server",
      "/settings/about",
    ]);
    // The address's section is the place being read until the page scrolls.
    expect(links.map((link) => link.getAttribute("aria-current"))).toEqual([null, null, null, null, null, "location"]);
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

  it("offers System, Light and Dark as one choice, the host's checked", () => {
    renderAppearance("light");
    const group = screen.getByRole("radiogroup", { name: "Theme" });
    const radios = ["System", "Light", "Dark"].map((name) => within(group).getByRole("radio", { name }));
    expect(within(group).getAllByRole("radio")).toEqual(radios);
    expect(radios.map((radio) => radio.getAttribute("aria-checked"))).toEqual(["false", "true", "false"]);
  });

  it("sits under This browser, which says where the choice is kept", () => {
    renderAppearance("system");
    expect(screen.getByRole("region", { name: "Appearance" })).toBeTruthy();
    expect(screen.getByTestId("settings-scope-description-browser").textContent).toMatch(/Nothing here is saved on the server/);
    expect(within(screen.getByTestId("settings-theme")).getByText("Follows your operating system.")).toBeTruthy();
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
    // Past the index (no Access here: this host offers none): each scope's info button, then its sections' links.
    for (let stop = 0; stop <= SETTINGS_SECTIONS.filter((one) => one !== "access").length + SETTINGS_NAV_GROUPS.length; stop += 1) await user.tab();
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
    expect(screen.getByRole("region", { name: "Layout and tips" })).toBeTruthy();
  });
});

describe("the keep-drawing-tool preference", () => {
  function renderBrowser(): void {
    renderWithData(<SettingsScreen section="browser" onSectionChange={() => {}} {...THEME} />);
  }

  it("is a labelled switch, off until someone turns it on", () => {
    renderBrowser();
    const toggle = screen.getByRole("switch", { name: "Keep drawing tool between frames" });
    expect(toggle.getAttribute("aria-checked")).toBe("false");
    expect(screen.getByText(/^Off by default\./)).toBeTruthy();
  });

  it("writes the preference locally and reads it back on the next visit", async () => {
    const user = userEvent.setup();
    renderBrowser();
    await user.click(screen.getByRole("switch", { name: "Keep drawing tool between frames" }));
    expect(readFlagPref(KEEP_DRAWING_TOOL_PREF)).toBe(true);
    expect(readPref(KEEP_DRAWING_TOOL_PREF)).toBe("true");
    cleanup();
    renderBrowser();
    expect(screen.getByRole("switch", { name: "Keep drawing tool between frames" }).getAttribute("aria-checked")).toBe("true");
    await user.click(screen.getByRole("switch", { name: "Keep drawing tool between frames" }));
    expect(readFlagPref(KEEP_DRAWING_TOOL_PREF)).toBe(false);
  });

  it("reads corrupt data as off", () => {
    writePref(KEEP_DRAWING_TOOL_PREF, "yes");
    renderBrowser();
    expect(screen.getByRole("switch", { name: "Keep drawing tool between frames" }).getAttribute("aria-checked")).toBe("false");
  });

  it("works when browser storage is unavailable", async () => {
    const user = userEvent.setup();
    const broken = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("denied");
    });
    renderBrowser();
    await user.click(screen.getByRole("switch", { name: "Keep drawing tool between frames" }));
    expect(screen.getByRole("switch", { name: "Keep drawing tool between frames" }).getAttribute("aria-checked")).toBe("true");
    broken.mockRestore();
  });

  it("survives the reset buttons", async () => {
    const user = userEvent.setup();
    writePref(KEEP_DRAWING_TOOL_PREF, "true");
    renderBrowser();
    await user.click(screen.getByRole("button", { name: "Reset layout" }));
    await user.click(screen.getByRole("button", { name: "Show again" }));
    expect(readFlagPref(KEEP_DRAWING_TOOL_PREF)).toBe(true);
  });
});

describe("the Access section", () => {
  function renderAccess(access: Partial<SettingsAccess> = {}): SettingsAccess {
    const full: SettingsAccess = { credential: "token", adoptToken: vi.fn(async () => null), onSignOut: vi.fn(), ...access };
    renderWithData(<SettingsScreen section="access" onSectionChange={() => {}} {...THEME} access={full} />);
    return full;
  }

  it("is left out of the page and the index when the host offers no credential", () => {
    renderWithData(<SettingsScreen section="appearance" onSectionChange={() => {}} {...THEME} />);
    expect(screen.queryByTestId("settings-section-access")).toBeNull();
    expect(screen.queryByTestId("settings-nav-access")).toBeNull();
  });

  it("sits under This browser, after Layout and tips", () => {
    renderAccess();
    const group = within(screen.getByTestId("settings-nav")).getByRole("group", { name: "This browser" });
    expect(within(group).getAllByRole("button", { name: /^(Appearance|Layout and tips|Access)$/ }).map((one) => one.textContent)).toEqual(["Appearance", "Layout and tips", "Access"]);
    expect(screen.getByRole("region", { name: "Access" })).toBeTruthy();
  });

  it("on a browser session, says so and offers no sign out", () => {
    renderAccess({ credential: "session", onSignOut: undefined });
    expect(screen.getByTestId("settings-access-kind").textContent).toBe("Browser session");
    expect(within(screen.getByTestId("settings-access-credential")).getByText("Signed in by this server.")).toBeTruthy();
    expect(screen.queryByTestId("settings-access-sign-out")).toBeNull();
    expect(screen.getByRole("button", { name: "Use a different token" })).toBeTruthy();
  });

  it("on a token, says so without showing it, and signs out through the host", async () => {
    const user = userEvent.setup();
    const access = renderAccess({ credential: "token" });
    expect(screen.getByTestId("settings-access-kind").textContent).toBe("Token");
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(access.onSignOut).toHaveBeenCalledTimes(1);
  });

  it("opens a masked field on press, focuses it, and does nothing until something is typed", async () => {
    const user = userEvent.setup();
    renderAccess();
    expect(screen.queryByTestId("settings-access-form")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Use a different token" }));
    const input = screen.getByLabelText("API token");
    expect(input.getAttribute("type")).toBe("password");
    expect(document.activeElement).toBe(input);
    expect((screen.getByTestId("settings-access-token-submit") as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByTestId("settings-access-form").textContent).toContain("visionset token create --name <name>");
  });

  it("hands a trimmed token to the host, and closes and forgets it once adopted", async () => {
    const user = userEvent.setup();
    const access = renderAccess();
    await user.click(screen.getByRole("button", { name: "Use a different token" }));
    await user.type(screen.getByLabelText("API token"), "  vs_secret  ");
    await user.click(screen.getByRole("button", { name: "Connect" }));
    expect(access.adoptToken).toHaveBeenCalledWith("vs_secret");
    await waitFor(() => expect(screen.queryByTestId("settings-access-form")).toBeNull());
    // Focus returns to the button that opened it, and the secret is not in the page.
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Use a different token" }));
    expect(document.body.innerHTML).not.toContain("vs_secret");
  });

  it("shows the host's refusal, keeps what was typed, and stays open", async () => {
    const user = userEvent.setup();
    const adoptToken = vi.fn(async () => "That token was refused. It may be mistyped, revoked, or minted for a different workspace.");
    renderAccess({ adoptToken });
    await user.click(screen.getByRole("button", { name: "Use a different token" }));
    await user.type(screen.getByLabelText("API token"), "wrong");
    await user.click(screen.getByRole("button", { name: "Connect" }));
    expect((await screen.findByTestId("settings-access-token-error")).textContent).toMatch(/^That token was refused/);
    expect((screen.getByLabelText("API token") as HTMLInputElement).value).toBe("wrong");
  });

  it("says it is checking, and will not send a second request meanwhile", async () => {
    const user = userEvent.setup();
    let answer: (refusal: string | null) => void = () => {};
    const adoptToken = vi.fn(() => new Promise<string | null>((resolve) => (answer = resolve)));
    renderAccess({ adoptToken });
    await user.click(screen.getByRole("button", { name: "Use a different token" }));
    await user.type(screen.getByLabelText("API token"), "pending{Enter}");
    expect(await screen.findByRole("button", { name: "Checking…" })).toBeTruthy();
    await user.type(screen.getByLabelText("API token"), "{Enter}");
    expect(adoptToken).toHaveBeenCalledTimes(1);
    answer("No answer from the server. Is `visionset server` running?");
    expect((await screen.findByTestId("settings-access-token-error")).textContent).toMatch(/^No answer from the server/);
  });

  it("closes on Cancel and on Escape, and drops what was typed", async () => {
    const user = userEvent.setup();
    renderAccess();
    await user.click(screen.getByRole("button", { name: "Use a different token" }));
    await user.type(screen.getByLabelText("API token"), "abc");
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByTestId("settings-access-form")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Use a different token" }));
    expect((screen.getByLabelText("API token") as HTMLInputElement).value).toBe("");
    await user.keyboard("{Escape}");
    expect(screen.queryByTestId("settings-access-form")).toBeNull();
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
    const card = screen.getByRole("region", { name: "Integrations" });
    await within(card).findByTestId("settings-tracking-server");
    expect(within(card).queryAllByRole("textbox")).toHaveLength(0);
    expect(card.querySelector("input")).toBeNull();
    expect(screen.getByTestId("settings-scope-description-workspace").textContent).toMatch(/a change takes a restart/);
    const guide = within(card).getByRole("link", { name: "Setup guide" });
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
    const card = screen.getByTestId("settings-models");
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
    // Label, value beside its default, and the variable that sets it.
    expect(workers.textContent).toBe("Workers2 · default 1VISIONSET_JOB_WORKERS");
    expect(screen.getByTestId("settings-executor-VISIONSET_JOB_POLL_INTERVAL_S").textContent).toBe(
      "Idle poll1 s · defaultVISIONSET_JOB_POLL_INTERVAL_S",
    );
    const card = screen.getByRole("region", { name: "Server" });
    expect(within(card).getByRole("button", { name: "Copy VISIONSET_JOB_WORKERS" })).toBeTruthy();
    expect(card.querySelector("input")).toBeNull();
  });

  it("stands in as the rows it will become, so nothing below moves when the answer lands", async () => {
    renderServer();
    const section = screen.getByTestId("settings-section-server");
    // Before the answer: one row per executor variable, its label and name known, only the value a skeleton.
    expect(section.querySelector('[aria-busy="true"]')).not.toBeNull();
    const pending = section.querySelectorAll('[aria-busy="true"] > div');
    expect(pending).toHaveLength(3);
    expect(Array.from(pending, (row) => row.textContent)).toEqual([
      "WorkersVISIONSET_JOB_WORKERS",
      "Idle pollVISIONSET_JOB_POLL_INTERVAL_S",
      "Progress writesVISIONSET_JOB_PROGRESS_MIN_INTERVAL_S",
    ]);
    const loaded = await screen.findByTestId("settings-executor-variables");
    expect(loaded.querySelectorAll(':scope > [data-testid^="settings-executor-VISIONSET_"]')).toHaveLength(3);
    expect(section.querySelector('[aria-busy="true"]')).toBeNull();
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
    expect(screen.getByTestId("settings-executor-VISIONSET_JOB_WORKERS").textContent).toMatch(/^WorkersNot read/);
  });

  it("renders a failed read as an alert", async () => {
    workspace = { status: 500, body: { code: "INTERNAL_ERROR", message: "no", detail: null } };
    renderServer();
    expect(await within(screen.getByTestId("settings-section-server")).findByRole("alert")).toBeTruthy();
  });
});

const HIGHWAY = "11111111-1111-4111-8111-111111111111";

function projectOf(id: string, name: string, description: string | null = null): Project {
  return { id, name, description, thumbnail_asset_id: null, thumbnail_hash: null, created_at: "2026-08-08T00:00:00Z" };
}

describe("a project's details", () => {
  function renderDetails(project: Project): void {
    renderWithData(<ProjectDetailsDialog projectId={project.id} name={project.name} description={project.description} open onClose={() => {}} />);
  }

  const patches = (): unknown[] => sent.filter((one) => one.method === "PATCH").map((one) => one.body);

  it("shows the name and description, with nothing to save", () => {
    renderDetails(projectOf(HIGHWAY, "Highway cameras", "Roadside footage."));
    expect(screen.getByTestId("rename-input")).toHaveProperty("value", "Highway cameras");
    expect(screen.getByTestId("rename-description")).toHaveProperty("value", "Roadside footage.");
    expect(screen.getByTestId("rename-submit")).toHaveProperty("disabled", true);
  });

  it("sends only the description when only it changed", async () => {
    const user = userEvent.setup();
    routes.unshift({ method: "PATCH", path: `/projects/${HIGHWAY}`, answer: { status: 200, body: projectOf(HIGHWAY, "Highway cameras", "Roadside footage.") } });
    renderDetails(projectOf(HIGHWAY, "Highway cameras", "Old."));
    const description = screen.getByTestId("rename-description");
    await user.clear(description);
    await user.type(description, "Roadside footage.");
    await user.click(screen.getByTestId("rename-submit"));
    await vi.waitFor(() => expect(patches()).toEqual([{ description: "Roadside footage." }]));
  });

  it("sends a trimmed name alone when only it changed", async () => {
    const user = userEvent.setup();
    routes.unshift({ method: "PATCH", path: `/projects/${HIGHWAY}`, answer: { status: 200, body: projectOf(HIGHWAY, "Motorway", "Kept.") } });
    renderDetails(projectOf(HIGHWAY, "Highway cameras", "Kept."));
    const name = screen.getByTestId("rename-input");
    await user.clear(name);
    await user.type(name, "  Motorway  ");
    await user.click(screen.getByTestId("rename-submit"));
    await vi.waitFor(() => expect(patches()).toEqual([{ name: "Motorway" }]));
  });

  it("sends an emptied description, which is how it is cleared", async () => {
    const user = userEvent.setup();
    routes.unshift({ method: "PATCH", path: `/projects/${HIGHWAY}`, answer: { status: 200, body: projectOf(HIGHWAY, "Highway cameras") } });
    renderDetails(projectOf(HIGHWAY, "Highway cameras", "Old."));
    await user.clear(screen.getByTestId("rename-description"));
    await user.click(screen.getByTestId("rename-submit"));
    await vi.waitFor(() => expect(patches()).toEqual([{ description: "" }]));
  });

  it("will not save a blank name", async () => {
    const user = userEvent.setup();
    renderDetails(projectOf(HIGHWAY, "Highway cameras"));
    const name = screen.getByTestId("rename-input");
    await user.clear(name);
    await user.type(name, "   ");
    expect(screen.getByTestId("rename-submit")).toHaveProperty("disabled", true);
    await user.type(name, "{Enter}");
    expect(patches()).toEqual([]);
  });

  it("renders a refusal as prose and keeps what was typed", async () => {
    const user = userEvent.setup();
    routes.unshift({
      method: "PATCH",
      path: `/projects/${HIGHWAY}`,
      answer: { status: 409, body: { code: "PROJECT_NAME_TAKEN", message: "a project named 'Harbour' already exists", detail: null } },
    });
    renderDetails(projectOf(HIGHWAY, "Highway cameras"));
    const name = screen.getByTestId("rename-input");
    await user.clear(name);
    await user.type(name, "Harbour");
    await user.click(screen.getByTestId("rename-submit"));
    const error = await screen.findByTestId("rename-error");
    expect(error.textContent).toContain("a project named 'Harbour' already exists");
    expect(error.textContent).not.toContain("PROJECT_NAME_TAKEN");
    expect(name).toHaveProperty("value", "Harbour");
  });
});

async function waitForText(element: HTMLElement, text: string): Promise<void> {
  await vi.waitFor(() => expect(element.textContent).toBe(text));
}

import { screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { clearPrefs, readPref, writePref } from "../data/prefs";
import type { ThemePreference } from "../lib/theme";
import { renderWithData } from "../testing/dataHarness";
import { SettingsScreen } from "./SettingsScreen";
import { DEFAULT_SETTINGS_SECTION, isSettingsSection, SETTINGS_SECTIONS } from "./settingsSections";

type Answer = { status: number; body: unknown };
let health: Answer;
let asked: string[];

beforeEach(() => {
  health = { status: 200, body: { status: "ok", version: "1.2.3" } };
  asked = [];
  vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(String(input), init);
    const path = new URL(request.url).pathname;
    asked.push(path);
    const answer = path.endsWith("/health") ? health : { status: 500, body: { detail: "unstubbed" } };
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

const THEME = { theme: "system", onThemeChange: () => {} } as const;

describe("the settings sections", () => {
  it("opens on Appearance, and lists only the sections with content", () => {
    expect(SETTINGS_SECTIONS).toEqual(["appearance", "browser", "about"]);
    expect(DEFAULT_SETTINGS_SECTION).toBe("appearance");
  });

  it("knows its own segments and nothing else", () => {
    expect(isSettingsSection("about")).toBe(true);
    expect(isSettingsSection("appearance")).toBe(true);
    expect(isSettingsSection("browser")).toBe(true);
    expect(isSettingsSection("integrations")).toBe(false);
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
      "/settings/about",
    ]);
    expect(links.map((link) => link.getAttribute("aria-current"))).toEqual([null, null, "page"]);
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
      <SettingsScreen section="appearance" onSectionChange={() => {}} theme={theme} onThemeChange={onThemeChange} />,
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

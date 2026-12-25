/**
 * The sections of the workspace's Settings page, in page order, under the
 * scope each belongs to. Each id is a URL segment (`/settings/:section`) and a
 * place on the one page; a section joins this list only when it has content,
 * so the index never points at nothing.
 */
export type SettingsSection = "appearance" | "browser" | "access" | "integrations" | "server" | "about";

/** Whose a setting is: this browser's, or the workspace's (read-only here). */
export type SettingsScope = "browser" | "workspace";

export interface SettingsNavGroup {
  readonly scope: SettingsScope;
  /** Said once where the scope begins, on the page and in the index. */
  readonly label: string;
  readonly sections: readonly SettingsSection[];
}

export const SETTINGS_NAV_GROUPS: readonly SettingsNavGroup[] = [
  { scope: "browser", label: "This browser", sections: ["appearance", "browser", "access"] },
  { scope: "workspace", label: "Workspace", sections: ["integrations", "server", "about"] },
];

export const SETTINGS_SECTIONS: readonly SettingsSection[] = SETTINGS_NAV_GROUPS.flatMap((group) => group.sections);

export const DEFAULT_SETTINGS_SECTION: SettingsSection = "appearance";

export const SETTINGS_SECTION_LABELS: Readonly<Record<SettingsSection, string>> = {
  appearance: "Appearance",
  browser: "Layout and tips",
  access: "Access",
  integrations: "Integrations",
  server: "Server",
  about: "About",
};

export function isSettingsSection(value: string | undefined): value is SettingsSection {
  return SETTINGS_SECTIONS.includes(value as SettingsSection);
}

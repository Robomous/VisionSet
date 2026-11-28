/**
 * The groups of the workspace's Settings page. Each id is a URL segment
 * (`/settings/:section`), and a group joins this list only when it has content,
 * so the page never links to a section that would render nothing.
 */
export type SettingsSection = "appearance" | "browser" | "integrations" | "server" | "about";

export interface SettingsNavGroup {
  /** Drawn above the group's first section; `null` draws no label. */
  readonly label: string | null;
  readonly sections: readonly SettingsSection[];
}

export const SETTINGS_NAV_GROUPS: readonly SettingsNavGroup[] = [
  { label: null, sections: ["appearance", "browser"] },
  { label: "Workspace", sections: ["integrations", "server", "about"] },
];

export const SETTINGS_SECTIONS: readonly SettingsSection[] = SETTINGS_NAV_GROUPS.flatMap((group) => group.sections);

export const DEFAULT_SETTINGS_SECTION: SettingsSection = "appearance";

export function isSettingsSection(value: string | undefined): value is SettingsSection {
  return SETTINGS_SECTIONS.includes(value as SettingsSection);
}

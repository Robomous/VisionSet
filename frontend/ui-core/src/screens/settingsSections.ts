/**
 * The groups of the workspace's Settings page. Each id is a URL segment
 * (`/settings/:section`), and a group joins this list only when it has content,
 * so the page never links to a section that would render nothing.
 */
export type SettingsSection = "appearance" | "browser" | "about";

export const SETTINGS_SECTIONS: readonly SettingsSection[] = ["appearance", "browser", "about"];

export const DEFAULT_SETTINGS_SECTION: SettingsSection = "appearance";

export function isSettingsSection(value: string | undefined): value is SettingsSection {
  return SETTINGS_SECTIONS.includes(value as SettingsSection);
}

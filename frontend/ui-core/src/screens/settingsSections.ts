/**
 * The groups of the workspace's Settings page. Each id is a URL segment
 * (`/settings/:section`), and a group joins this list only when it has content,
 * so the page never links to a section that would render nothing. The Project
 * group is not here: its entries are the projects open as tabs, which the host
 * hands the screen.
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

/** One open project's settings (`/settings/projects/:projectId`), listed under the Project group. */
export interface ProjectSettingsPage {
  readonly projectId: string;
}

/** What the Settings page can show: a workspace or browser section, or one project. */
export type SettingsPage = SettingsSection | ProjectSettingsPage;

export const PROJECT_SETTINGS_LABEL = "Project";

export const SETTINGS_SECTIONS: readonly SettingsSection[] = SETTINGS_NAV_GROUPS.flatMap((group) => group.sections);

export const DEFAULT_SETTINGS_SECTION: SettingsSection = "appearance";

export function isSettingsSection(value: string | undefined): value is SettingsSection {
  return SETTINGS_SECTIONS.includes(value as SettingsSection);
}

export function isProjectSettingsPage(page: SettingsPage): page is ProjectSettingsPage {
  return typeof page !== "string";
}

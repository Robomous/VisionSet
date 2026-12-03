/**
 * A project's sections, reached the way a person reaches them: from the
 * project bar's tabs — the toolbar's links from `lg` up, the strip's tabs
 * below it. Either way each is `nav-<section>`.
 */

import { expect, type Page } from "@playwright/test";

export type Section = "overview" | "images" | "schema" | "dataset";

/** The words a person reads for each section on its tab. */
export const SECTION_LABEL: Readonly<Record<Section, string>> = {
  overview: "Overview",
  images: "Assets",
  schema: "Classes",
  dataset: "Dataset",
};

/** Opens a section of the open project from its tab. */
export async function openSection(page: Page, section: Section): Promise<void> {
  await page.getByTestId(`nav-${section}`).click();
}

/** The open section: its tab is the current page (the toolbar) or the selected tab (the strip). */
export async function expectSection(page: Page, section: Section): Promise<void> {
  await expect(page.locator(`[data-testid="nav-${section}"][aria-current="page"], [data-testid="nav-${section}"][aria-selected="true"]`)).toHaveCount(1);
}

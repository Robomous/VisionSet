/**
 * What the walks in this directory share: the way a person reaches a project and a
 * batch, the way a class is picked, and the reading of an export's zip.
 */
import { expect, type Page } from "@playwright/test";
import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { inflateRawSync } from "node:zlib";

import { openSection } from "../e2e/_sections";

const CYCLE_DIR = process.env["VISIONSET_CYCLE_DIR"] ?? "";


/** Written by `scripts/cycle_server.sh`, which minted it once. */
export function token(): string {
  return readFileSync(path.join(CYCLE_DIR, "token"), "utf8").trim();
}

export function images(): string[] {
  const dir = path.join(CYCLE_DIR, "images");
  return readdirSync(dir)
    .filter((name) => name.endsWith(".png"))
    .sort()
    .map((name) => path.join(dir, name));
}

/**
 * A batch's panel is modal: the rail and the section nav are under its scrim, so a
 * step that leaves for another screen puts the panel away first, as a person would.
 */
export async function putAwayPanel(page: Page): Promise<void> {
  // The address says whether a panel is open even before it has drawn (arriving back
  // from the annotator, it opens a beat after the route does).
  if (/[?&]batch=/.test(page.url())) {
    await expect(page.getByTestId("batch-sheet")).toBeVisible();
    await page.getByTestId("batch-close").click();
    await expect(page.getByTestId("batch-sheet")).toHaveCount(0);
  }
}

/**
 * The walk back to a project, and to one of its sections.
 *
 * The schema, the batches and the dataset are sections of the project, so
 * "reach the batch table" is two clicks rather than one. It is clicked rather
 * than reached by its URL, for the same reason nothing here types a URL: a step
 * that navigates by address cannot notice that the control is missing.
 */
export async function openProject(
  page: Page,
  project: string,
  section: "overview" | "images" | "schema" | "dataset",
): Promise<void> {
  // The job annotator owns the whole viewport and has no rail: its own back
  // arrow is the way out, and it saves on the way.
  if (await page.getByTestId("annotation-page").isVisible()) {
    await page.getByTestId("back").click();
    await expect(page.getByTestId("annotation-page")).toHaveCount(0);
  }
  await putAwayPanel(page);
  await page.getByTestId("rail-projects").click();
  await expect(page.getByTestId(`open-${project}`)).toBeVisible();
  await page.getByTestId(`open-${project}`).click();
  await expect(page.getByTestId("project-screen")).toBeVisible();
  await openSection(page, section);
}

/**
 * A batch opened the way a person opens one: from the Overview's Batches table —
 * batches have no section of their own — by pressing its row, which opens it in the
 * panel beside the table. Every batch action (approve, start, complete, promote,
 * correct, delete) is made in that panel's top bar, and the address gains
 * `?batch=` so the panel survives a reload.
 *
 * The panel stays on the Overview, so there is no page to arrive at: what is
 * waited for is the panel's heading naming the batch asked for.
 */
export async function openBatch(
  page: Page,
  project: string,
  name: string,
  { correction = false, draft = false }: { readonly correction?: boolean; readonly draft?: boolean } = {},
): Promise<void> {
  await openProject(page, project, "overview");
  await expect(page.getByTestId("overview-batches")).toBeVisible();
  // The panel labels a correction batch "<name> — correction" unless its own name
  // already ends that way, and its row and heading carry that label rather than the
  // batch's own name. (The bar's controls are keyed by the batch's own name.)
  const label = correction && !name.endsWith("— correction") ? `${name} — correction` : name;
  if (draft) {
    // A draft's row opens its approval, so its panel is the row menu's Details.
    await page.getByTestId(`batch-menu-${label}`).click();
    await page.getByTestId("menu-details").click();
  } else {
    await page.getByTestId(`overview-batch-${label}`).locator("[data-row-open]").click();
  }
  await expect(page.getByTestId("batch-sheet").getByRole("heading", { level: 2, name: label })).toBeVisible();
  await expect(page).toHaveURL(/\/projects\/[0-9a-f-]+\/overview\?batch=[0-9a-f-]+$/);
}

/** Opens the publish dialog from the dataset screen, fills the tag and presses Publish, whatever the answer. */
export async function attemptPublish(page: Page, project: string, tag: string): Promise<void> {
  await putAwayPanel(page);
  await openProject(page, project, "dataset");
  await page.getByTestId("publish-release").click();
  await page.getByTestId("release-tag").fill(tag);
  await page.getByTestId("publish-submit").click();
}

export async function publishInUi(page: Page, project: string, tag: string): Promise<void> {
  await attemptPublish(page, project, tag);
  await expect(page.getByTestId(`version-${tag}`)).toBeVisible();
}

/**
 * Pick a class and **wait until it is active**.
 *
 * Through the panel's class list rather than the digit, and the difference is
 * not cosmetic: a hotkey's effect reaches the machine through the host's own state,
 * so a press and a drag issued back to back can both be seen while the old class is
 * still current. The row marks itself selected, which turns that into something to
 * wait on — and it is also how a person picks a class.
 *
 * The cycle lost a run to exactly this before the wait existed.
 *
 * The list lives in the side panel; the reason for the wait is the same wherever
 * it is.
 */
export async function activate(page: Page, name: string): Promise<void> {
  // The name handle, which is the one target a caller that wants to *choose this
  // class* presses (the row is one button, with nothing else in it any more).
  await page.getByTestId(`class-row-${name}-name`).click();
  await expect(page.getByTestId(`class-row-${name}`)).toHaveAttribute("data-selected", "true");
}

/**
 * Open the frame's tags: the rail's `tool-tags` button opens `tags-popover`, which
 * holds the chip strip (`tag-chip-*`) and `tag-count`. The tags left the panel for it.
 *
 * It is a popover over a scrim that takes the outside press, so a step that goes on to
 * click anything else closes it first (`closeTags`).
 */
export async function openTags(page: Page): Promise<void> {
  await page.getByTestId("tool-tags").click();
  await expect(page.getByTestId("tags-popover")).toBeVisible();
}

/** Escape out of the tags popover, and assert it has left. */
export async function closeTags(page: Page): Promise<void> {
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("tags-popover")).toHaveCount(0);
}

/** Where an entry's bytes are in a zip, and how they were written. */
interface ZipEntry {
  readonly method: number;
  readonly compressed: number;
  readonly local: number;
}


/**
 * What a zip holds, by name — enough of the format to read a descriptor.
 *
 * Walks the central directory from the end-of-central-directory record, which
 * is where a zip says what it holds. Stored and deflated entries are the two
 * `shutil.make_archive` writes; `zipEntry` inflates one from its local header.
 */
export function zipEntries(archive: Buffer): Map<string, ZipEntry> {
  let end = archive.length - 22;
  while (end >= 0 && archive.readUInt32LE(end) !== 0x06054b50) end -= 1;
  expect(end, "end-of-central-directory record").toBeGreaterThanOrEqual(0);
  const count = archive.readUInt16LE(end + 10);
  let offset = archive.readUInt32LE(end + 16);
  const entries = new Map<string, ZipEntry>();
  for (let index = 0; index < count; index += 1) {
    expect(archive.readUInt32LE(offset)).toBe(0x02014b50);
    const method = archive.readUInt16LE(offset + 10);
    const compressed = archive.readUInt32LE(offset + 20);
    const nameLength = archive.readUInt16LE(offset + 28);
    const extraLength = archive.readUInt16LE(offset + 30);
    const commentLength = archive.readUInt16LE(offset + 32);
    const local = archive.readUInt32LE(offset + 42);
    const name = archive.subarray(offset + 46, offset + 46 + nameLength).toString("utf8");
    entries.set(name, { method, compressed, local });
    offset += 46 + nameLength + extraLength + commentLength;
  }
  return entries;
}

export function zipEntry(archive: Buffer, name: string): Buffer {
  const entry = zipEntries(archive).get(name);
  if (entry === undefined) throw new Error(`${name} is not in the archive`);
  const { method, compressed, local } = entry;
  expect(archive.readUInt32LE(local)).toBe(0x04034b50);
  const start = local + 30 + archive.readUInt16LE(local + 26) + archive.readUInt16LE(local + 28);
  const bytes = archive.subarray(start, start + compressed);
  return method === 8 ? inflateRawSync(bytes) : Buffer.from(bytes);
}

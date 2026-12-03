/**
 * New project, walked from the project list to the project it made, against a
 * **real server and a real kernel**.
 *
 * The dialog is one form over four writes: the project, its first schema version,
 * the upload of the chosen files and the draft batch filled from them. The unit
 * suite stubs each write and proves the order; this walk proves the writes are the
 * ones the server takes, by reading back what it stored rather than what the
 * dialog says it did.
 */

import { expect, test, type APIRequestContext } from "@playwright/test";

import { images, token } from "./_walk";
import { emptyWorkspace } from "./_workspace";

const PROJECT = "browser-new-project";
const BATCH = "first-look";

const AUTH = (): { Authorization: string } => ({ Authorization: `Bearer ${token()}` });

async function read<T>(request: APIRequestContext, path: string): Promise<T> {
  const response = await request.get(path, { headers: AUTH() });
  expect(response.ok(), `GET ${path} answered ${response.status()}`).toBe(true);
  return (await response.json()) as T;
}

test.beforeEach(async ({ request }) => {
  await emptyWorkspace(request, token());
});

test("New project makes the project, its classes and a draft batch of its files, then opens it", async ({ page, request }) => {
  const consoleErrors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(`${message.text()} @ ${message.location().url}`);
  });

  await page.goto("./");
  await expect(page.getByTestId("projects-screen")).toBeVisible();
  await page.getByTestId("new-project").click();
  const dialog = page.getByTestId("create-project-dialog");
  await expect(dialog).toBeVisible();

  await test.step("details", async () => {
    await page.getByTestId("project-name").fill(PROJECT);
    await page.getByTestId("project-description").fill("Made by the New project walk");
    await page.getByTestId("create-continue").click();
    await expect(page.getByTestId("new-project-step-classes")).toHaveAttribute("data-state", "current");
  });

  await test.step("classes: one box, one polygon", async () => {
    // The step opens on one blank row, so there is no empty list to start from.
    await page.getByTestId("class-name-new-0").fill("vehicle");
    await page.getByTestId("new-project-add-class").click();
    await page.getByTestId("class-name-new-1").fill("lane");
    // Pick the polygon before taking the box off: the last shape standing refuses to come off.
    await page.getByTestId("class-geometry-new-1-input").click();
    await page.getByTestId("class-geometry-new-1-polygon").click();
    await page.getByTestId("class-geometry-new-1-bbox").click();
    await page.keyboard.press("Escape");
    await expect(page.getByTestId("class-geometry-new-1-chip-polygon")).toBeVisible();
    await expect(page.getByTestId("class-geometry-new-1-chip-bbox")).toHaveCount(0);
    // Escape put the list away and nothing else: the dialog is still here.
    await expect(dialog).toBeVisible();
    await page.getByTestId("create-continue").click();
    await expect(page.getByTestId("new-project-step-assets")).toHaveAttribute("data-state", "current");
  });

  await test.step("assets and batch", async () => {
    await page.getByTestId("file-input").setInputFiles(images());
    await expect(page.getByTestId("chosen")).toContainText("3 images");
    await page.getByTestId("create-continue").click();
    await expect(page.getByTestId("batch-name")).toBeFocused();
    await page.getByTestId("batch-name").fill(BATCH);
    await page.getByTestId("create-continue").click();
  });

  await test.step("review, then create", async () => {
    const review = page.getByTestId("new-project-review");
    await expect(review).toContainText(PROJECT);
    await expect(review).toContainText("vehicle");
    await expect(review).toContainText("lane");
    await expect(review).toContainText(BATCH);
    await page.getByTestId("create-submit").click();
    await expect(page.getByTestId("new-project-run")).toBeVisible();
    // Done is said on the dialog, and opening the project is one press.
    await expect(page.getByTestId("create-open-project")).toBeVisible({ timeout: 60_000 });
    await expect(page.getByTestId("create-error")).toHaveCount(0);
    await page.getByTestId("create-open-project").click();
    await expect(page.getByTestId("project-screen")).toBeVisible();
    await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}\/overview$/);
    await expect(page.getByTestId(/^open-tab-[0-9a-f-]{36}$/)).toContainText(PROJECT);
  });

  await test.step("the server holds what the dialog said it made", async () => {
    const projects = await read<{ items: { id: string; name: string; description: string | null }[] }>(request, "/projects");
    const made = projects.items.find((one) => one.name === PROJECT);
    expect(made?.description).toBe("Made by the New project walk");
    const id = made?.id ?? "";

    const schema = await read<{ version: number; classes: { name: string; geometries: string[] }[] }>(request, `/projects/${id}/schema`);
    expect(schema.version).toBe(1);
    expect(schema.classes.map((one) => [one.name, one.geometries])).toEqual([
      ["vehicle", ["bbox"]],
      ["lane", ["polygon"]],
    ]);

    const batches = await read<{ items: { id: string; name: string; state: string }[] }>(request, `/projects/${id}/batches`);
    expect(batches.items.map((one) => [one.name, one.state])).toEqual([[BATCH, "draft"]]);
    const assets = await read<{ total: number }>(request, `/batches/${batches.items[0]?.id ?? ""}/assets`);
    expect(assets.total).toBe(3);

    // And the Overview lists it, so the project it opened on is the one that was made.
    await expect(page.getByTestId("overview-batches")).toContainText(BATCH);
  });

  expect(consoleErrors).toEqual([]);
});

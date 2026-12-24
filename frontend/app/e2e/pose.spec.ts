/**
 * Pose authoring in the browser editor, end to end against the stubbed API
 * (#1508): place a person joint by joint in the skeleton's order, skip one,
 * move one, mark one occluded, undo and redo on the pose history, save,
 * reload, and the same joints back — then a model's proposals and an import
 * reviewed and corrected beside a person's own pose.
 *
 * Joints are read two ways: off the pose layer the editor draws (what a person
 * sees) and off the bodies the page sent (what the kernel stores).
 */

import { expect, test, type Locator, type Page, type Request } from "@playwright/test";

import { COORDINATE_SLACK, drag, focusCanvas, frameOf, saveNow, type Frame } from "./_frame";
import { JOINTS, seededPoses } from "./_poseFixture";
import { openJob } from "./_wireApiStub";
import type { Wire } from "./_wire";

const ASSET = { width: 640, height: 480 };
const SIZE = { pose: true } as const;
/** `person` is the fourth class: after `vehicle`, `lane` and `pedestrian`. */
const PERSON_KEY = "4";
const SHOTS = process.env["VISIONSET_E2E_SHOTS"];

type Keypoints = { type: "keypoints"; points: [number, number][]; visibility?: number[] };

function writes(sent: readonly Request[], method: string): Request[] {
  return sent.filter((request) => request.method() === method && new URL(request.url()).pathname.endsWith("/annotations"));
}

function joint(page: Page, person: number, slot: number): Locator {
  return page.getByTestId("pose-layer").locator("g[data-pose-id]").nth(person).locator(`circle[data-keypoint="${slot}"]`);
}

async function jointAt(page: Page, person: number, slot: number): Promise<[number, number]> {
  const circle = joint(page, person, slot);
  return [Number(await circle.getAttribute("cx")), Number(await circle.getAttribute("cy"))];
}

function expectNear(actual: readonly number[], expected: readonly number[]): void {
  expect(actual).toHaveLength(2);
  expect(Math.abs(actual[0]! - expected[0]!)).toBeLessThanOrEqual(COORDINATE_SLACK);
  expect(Math.abs(actual[1]! - expected[1]!)).toBeLessThanOrEqual(COORDINATE_SLACK);
}

async function click(page: Page, frame: Frame, x: number, y: number): Promise<void> {
  const at = frame.at(x, y);
  await page.mouse.click(at.x, at.y);
}

async function reload(page: Page): Promise<void> {
  await page.reload();
  const token = page.getByTestId("token-input");
  if (await token.isVisible()) {
    await token.fill("a-token");
    await page.getByTestId("token-submit").click();
  }
  await expect(page.getByTestId("annotation-page")).toBeVisible();
}

test("a person is placed joint by joint, corrected, undone and redone, saved, and reads back slot for slot", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, SIZE);
  const frame = await frameOf(page, ASSET);

  await focusCanvas(page);
  await page.keyboard.press(PERSON_KEY);
  await expect(page.getByTestId("active-tool")).toContainText("Keypoints");
  await expect(page.getByTestId("pose-next-joint")).toContainText("A press starts a new person");

  // nose, left_eye, (right_eye skipped), left_ear — in the schema's order.
  await click(page, frame, 200, 100);
  await expect(page.getByTestId("pose-next-joint")).toContainText("left_eye");
  await click(page, frame, 215, 90);
  await expect(page.getByTestId("pose-next-joint")).toContainText("right_eye");
  await page.keyboard.press("u");
  await expect(page.getByTestId("pose-next-joint")).toContainText("left_ear");
  await click(page, frame, 230, 100);
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("pose-next-joint")).toContainText("A press starts a new person");
  await expect(page.getByTestId("pose-words-1")).toHaveText(`3/${JOINTS.length} joints`);

  // Move the nose by dragging it with the tool still in hand.
  await drag(page, frame.at(200, 100), frame.at(260, 160));
  expectNear(await jointAt(page, 0, 0), [260, 160]);
  await expect(page.getByTestId("pose-inspector-joint")).toHaveText("nose · Visible");

  // left_eye, by name, then occluded.
  await page.keyboard.press(".");
  await expect(page.getByTestId("pose-inspector-joint")).toHaveText("left_eye · Visible");
  await page.keyboard.press("o");
  await expect(page.getByTestId("pose-inspector-joint")).toHaveText("left_eye · Occluded");
  await expect(joint(page, 0, 1)).toHaveAttribute("data-occluded", "true");
  // An edge to an occluded joint is drawn dashed.
  await expect(page.getByTestId("pose-layer").locator('line[data-occluded="true"]')).not.toHaveCount(0);

  // The pose history, on the scene's keys while poses have the keyboard.
  await expect(page.getByTestId("context-end")).toHaveAttribute("data-history", "poses");
  await page.keyboard.press("ControlOrMeta+z");
  await expect(joint(page, 0, 1)).not.toHaveAttribute("data-occluded", "true");
  await page.keyboard.press("ControlOrMeta+Shift+z");
  await expect(joint(page, 0, 1)).toHaveAttribute("data-occluded", "true");

  // Nudge it ten pixels right with the arrows.
  const before = await jointAt(page, 0, 1);
  await page.keyboard.press("Shift+ArrowRight");
  expect(await jointAt(page, 0, 1)).toEqual([before[0] + 10, before[1]]);

  if (SHOTS !== undefined) {
    await page.screenshot({ path: `${SHOTS}/pose-desktop.png` });
    await page.setViewportSize({ width: 1024, height: 768 });
    await expect(page.getByTestId("pose-section")).toBeVisible();
    await page.screenshot({ path: `${SHOTS}/pose-tablet.png` });
    await page.setViewportSize({ width: 1440, height: 900 });
  }

  await saveNow(page);
  await expect(page.getByTestId("save-state")).toContainText("All saved");
  const posted = writes(sent, "POST");
  expect(posted).toHaveLength(1);
  const body = JSON.parse(posted[0]!.postData() ?? "[]") as Wire["AnnotationCreate"][];
  expect(body).toHaveLength(1);
  expect(body[0]).toMatchObject({ asset_id: "asset-1", label_class: "person", provenance: "human", confidence: null });
  const geometry = body[0]!.geometry as Keypoints;
  // A fixed slot count: one per named joint, never more or fewer.
  expect(geometry.points).toHaveLength(JOINTS.length);
  expect(geometry.visibility).toEqual([2, 1, 0, 2, ...Array<number>(JOINTS.length - 4).fill(0)]);
  expectNear(geometry.points[0]!, [260, 160]);
  expectNear(geometry.points[1]!, [before[0] + 10, before[1]]);
  expect(geometry.points[2]).toEqual([0, 0]);
  expectNear(geometry.points[3]!, [230, 100]);
  const drawn = [await jointAt(page, 0, 0), await jointAt(page, 0, 1), await jointAt(page, 0, 3)];

  await reload(page);
  await expect(page.getByTestId("pose-row-1")).toBeVisible();
  expect([await jointAt(page, 0, 0), await jointAt(page, 0, 1), await jointAt(page, 0, 3)]).toEqual(drawn);
  await expect(joint(page, 0, 1)).toHaveAttribute("data-occluded", "true");
  await expect(joint(page, 0, 2)).toHaveCount(0);
  // A lossless round trip plans nothing: a save after reload sends no write.
  const changes = (): number => writes(sent, "POST").length + writes(sent, "PATCH").length + writes(sent, "DELETE").length;
  const writesBefore = changes();
  await saveNow(page);
  await expect(page.getByTestId("save-state")).not.toContainText(/unsaved|Saving/);
  expect(changes()).toBe(writesBefore);
});

test("model proposals are reviewed and corrected beside a person's pose and an import that cannot be", async ({ page }) => {
  const sent: Request[] = [];
  const seeded = seededPoses();
  await openJob(page, sent, undefined, undefined, SIZE, seeded);
  const frame = await frameOf(page, ASSET);

  // Four people on one image: the person's own, the import, two proposals.
  await expect(page.getByTestId("pose-section")).toContainText("Poses 4");
  await expect(page.getByTestId("pose-layer").locator("g[data-pose-id]")).toHaveCount(4);

  // The import's class names no joints: it is shown, locked, with the reason.
  await page.getByTestId("pose-row-2").getByRole("button", { name: /Person 2/ }).click();
  await expect(page.getByTestId("pose-inspector-locked")).toContainText("declares no named keypoints");
  await expect(page.getByTestId("pose-delete")).toHaveText("Reject this person");

  // Pick the first proposal's nose on the canvas, in select mode.
  const proposal = seeded[2]!.geometry as Keypoints;
  await focusCanvas(page);
  await page.keyboard.press("v");
  await click(page, frame, proposal.points[0]![0], proposal.points[0]![1]);
  await expect(page.getByTestId("pose-row-3")).toHaveAttribute("data-selected", "true");
  await expect(page.getByTestId("pose-inspector-provenance")).toHaveText("A model (proposal)");
  await expect(page.getByTestId("pose-inspector-confidence")).toHaveText("0.91 for the person");
  await page.getByTestId("pose-record-open").click();
  await expect(page.getByTestId("pose-record")).toContainText("simulated/pose-fixture@0");
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("pose-record")).toBeHidden();
  await expect(page.getByTestId("pose-inspector-joint")).toHaveText("nose · Visible");

  // Correct it: the occluded left_elbow (7) is plainly visible, and the
  // missing left_ankle (15) is placed where it is.
  await page.getByTestId("pose-joint-7-visible").click();
  await expect(page.getByTestId("pose-joint-7")).toHaveAttribute("data-state", "visible");
  await page.getByTestId("pose-joint-place-15").click();
  await expect(page.getByTestId("active-tool")).toContainText("Keypoints");
  await expect(page.getByTestId("pose-next-joint")).toContainText("left_ankle");
  await click(page, frame, 352, 372);
  await expect(page.getByTestId("pose-joint-15")).toHaveAttribute("data-state", "visible");

  // Reject the second proposal; keep the rest.
  await page.getByTestId("pose-keep-4").click();
  await page.getByTestId("pose-review-apply").click();
  await expect(page.getByTestId("pose-layer").locator("g[data-pose-id]")).toHaveCount(3);
  expect(writes(sent, "DELETE")).toHaveLength(0);

  await saveNow(page);
  await expect(page.getByTestId("save-state")).toContainText("All saved");
  const deleted = writes(sent, "DELETE");
  expect(deleted).toHaveLength(1);
  expect(new URL(deleted[0]!.url()).searchParams.getAll("id")).toEqual(["model-2"]);
  // An autosave may have sent the first correction on its own; the last write of each label is what is stored.
  const updates = writes(sent, "PATCH").flatMap((one) => JSON.parse(one.postData() ?? "[]") as Wire["AnnotationUpdate"][]);
  // Only the corrected proposal travels, still the model's, its confidence untouched by visibility.
  expect(new Set(updates.map((one) => one.id))).toEqual(new Set(["model-1"]));
  const last = updates.at(-1)!;
  expect(last).toMatchObject({ provenance: "model", label_class: "person" });
  const corrected = last.geometry as Keypoints;
  expect(corrected.points).toHaveLength(JOINTS.length);
  expect(corrected.visibility![7]).toBe(2);
  expect(corrected.visibility![15]).toBe(2);
  expect(corrected.visibility![16]).toBe(0);
  expectNear(corrected.points[15]!, [352, 372]);
  // Every other slot is exactly as proposed: nothing reordered, nothing swapped left for right.
  for (const slot of [0, 1, 2, 5, 6, 9, 10, 13, 14]) expect(corrected.points[slot]).toEqual(proposal.points[slot]);
  expect(writes(sent, "POST")).toHaveLength(0);
});

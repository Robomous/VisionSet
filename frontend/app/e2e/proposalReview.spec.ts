/**
 * The automatic proposal review in a real browser: a model's mixed-geometry
 * proposals are filtered, a subset selected, one rejected, the rest accepted as
 * one undo step — and only what was kept reaches the accept route. The proposals
 * and accept routes are faked here: no model runs in this suite.
 */

import { expect, test, type Page, type Request } from "@playwright/test";
import { encodeMask } from "@visionset/annotator";

import { offersFor, type Wire } from "./_wire";
import { JOB, READY_SAM, openJob } from "./_wireApiStub";

const SIZE = { polyline: true, obb: true, mask: true, pose: true } as const;
const DETECTOR = {
  ...READY_SAM,
  id: "77777777-7777-4777-8777-777777777777",
  name: "mixed detector",
  model_id: "org/mixed-detector",
  capabilities: ["text_detect"],
  produces: ["bbox", "polygon"],
  offers: [
    ...offersFor(["text_detect"], ["bbox", "polygon"]),
    { task: "obb", prompt: "text_detect", produces: ["obb"], modality: "image" },
  ],
} satisfies Wire["ConnectionOut"];

const id = (n: number): string => `b0000000-0000-4000-8000-00000000000${n}`;

function maskCounts(): string {
  const width = 640;
  const height = 480;
  const mask = new Uint8Array(width * height);
  for (let y = 300; y < 380; y += 1) for (let x = 420; x < 560; x += 1) mask[y * width + x] = 1;
  return encodeMask({ width, height, mask }).counts;
}

function proposals(): unknown[] {
  return [
    { id: id(1), task: "detect", label_class: "vehicle", label: "car", confidence: 0.94, geometry: { type: "bbox", x: 40, y: 40, width: 120, height: 80 } },
    { id: id(2), task: "obb", label_class: "crate", label: "crate", confidence: 0.86, geometry: { type: "obb", cx: 300, cy: 90, width: 90, height: 40, angle: 0.4 } },
    { id: id(3), task: "segment", label_class: "lane", label: "lane", confidence: 0.78, geometry: { type: "polygon", points: [[60, 220], [200, 220], [200, 300], [60, 300]] } },
    { id: id(4), task: "segment", label_class: "road", label: "road", confidence: 0.66, geometry: { type: "mask", size: [480, 640], counts: maskCounts() } },
    { id: id(5), task: "detect", label_class: "centerline", label: "lane line", confidence: 0.52, geometry: { type: "polyline", points: [[250, 460], [320, 360], [380, 260]] } },
    {
      id: id(6),
      task: "pose",
      label_class: "person",
      label: "person",
      confidence: 0.41,
      geometry: {
        type: "keypoints",
        points: Array.from({ length: 17 }, (_unused, at) => [560 + (at % 3) * 12, 60 + at * 8]),
        visibility: Array.from({ length: 17 }, () => 2),
      },
    },
  ];
}

function proposalSet(assetId: string): unknown {
  return {
    origin: {
      job_id: JOB,
      asset_id: assetId,
      connection_id: DETECTOR.id,
      content_hash: "abcdef0".padEnd(64, "0"),
      model_id: DETECTOR.model_id,
      model_ref: `${DETECTOR.model_id}@main`,
      model_revision: "main",
      prompt: "text_detect",
      runtime: "transformers",
      schema_version: 3,
      task: null,
      components: [],
    },
    plan: {
      asked_classes: ["vehicle"],
      schema_pinned: true,
      class_geometries: [{ name: "vehicle", geometries: ["bbox"] }],
      excluded_classes: [],
      produces: ["bbox"],
      prompt: "text_detect",
      schema_version: 3,
      tasks: ["detect"],
    },
    proposals: proposals(),
    instances_unsegmented: 0,
    already_labeled: [],
    regions_already_tagged: 0,
    regions_discarded: 0,
    regions_out_of_bounds: 0,
  };
}

interface Served {
  readonly asked: unknown[];
  readonly accepted: { proposals: { id: string }[]; intent: string }[];
}

async function serveProposals(page: Page): Promise<Served> {
  const served: Served = { asked: [], accepted: [] };
  const stored: Wire["AnnotationOut"][] = [];
  await page.route("**/inference/connections", (route) =>
    route.fulfill({ json: { items: [DETECTOR], total: 1 } satisfies Wire["ConnectionPage"] }),
  );
  await page.route("**/inference/providers", (route) => route.fulfill({ json: { items: [], total: 0 } as never }));
  await page.route("**/assets/*/proposals", async (route) => {
    served.asked.push(route.request().postDataJSON());
    const assetId = /assets\/([^/]+)\/proposals/.exec(route.request().url())![1]!;
    await route.fulfill({ json: proposalSet(assetId) as never });
  });
  await page.route("**/assets/*/proposals/accept", async (route) => {
    const body = route.request().postDataJSON() as { intent: string; proposals: (Record<string, unknown> & { id: string })[] };
    served.accepted.push(body);
    const written = body.proposals.map(
      (one) =>
        ({
          id: crypto.randomUUID(),
          asset_id: "asset-1",
          label_class: one["label_class"],
          schema_version: 3,
          geometry: one["geometry"],
          attributes: {},
          provenance: "model",
          model_ref: `${DETECTOR.model_id}@main`,
          confidence: one["confidence"],
          job_id: JOB,
          inference: { model_id: DETECTOR.model_id, model_revision: "main", task: one["task"], prompt: "text_detect", runtime: "transformers", components: [] },
        }) as never,
    );
    stored.push(...written);
    await route.fulfill({ json: { already_accepted: 0, written } as never });
  });
  await page.route("**/assets/asset-1/annotations", async (route) =>
    route.request().method() === "GET"
      ? route.fulfill({ json: { items: stored, total: stored.length } as never })
      : route.fallback(),
  );
  return served;
}

test("propose, filter, select a subset, reject one, accept the selection as one undo step", async ({ page }) => {
  const sent: Request[] = [];
  await openJob(page, sent, undefined, undefined, SIZE);
  const served = await serveProposals(page);

  await page.getByTestId("proposal-open").click();
  await page.getByTestId("proposal-run").click();
  await expect(page.getByTestId("proposal-row")).toHaveCount(6);
  await expect(page.getByTestId("proposal-candidate")).toHaveCount(6);
  expect(served.asked).toEqual([{ connection_id: DETECTOR.id, task: "detect", class_geometries: { vehicle: ["bbox"], pedestrian: ["bbox"] } }]);
  await expect(page.getByTestId("proposal-kind")).toHaveText("Automatic");

  await page.getByTestId("proposal-class-crate").click();
  await expect(page.getByTestId("proposal-row")).toHaveCount(5);
  await page.getByTestId("proposal-class-crate").click();

  await page.getByTestId(`proposal-check-${id(1)}`).click();
  const lane = (await page.locator(`[data-testid="proposal-candidate"][data-proposal-id="${id(3)}"]`).boundingBox())!;
  await page.mouse.click(lane.x + lane.width / 2, lane.y + lane.height / 2);
  await expect(page.locator(`[data-testid="proposal-candidate"][data-proposal-id="${id(3)}"]`)).toHaveAttribute("data-selected", "true");
  await page.getByTestId(`proposal-check-${id(5)}`).click();
  await page.getByTestId(`proposal-reject-${id(5)}`).click();
  await expect(page.getByTestId("proposal-counts")).toHaveText("5 shown · 2 selected · 1 rejected");

  await page.getByTestId("proposal-accept-selected").click();
  await expect(page.getByTestId("object-count")).toHaveText("2");
  expect(served.accepted).toHaveLength(1);
  expect(served.accepted[0]!.intent).toBe("reviewed");
  expect(served.accepted[0]!.proposals.map((one) => one.id)).toEqual([id(1), id(3)]);
  await expect(page.getByTestId("proposal-row")).toHaveCount(3);

  await page.getByTestId("tool-undo").click();
  await expect(page.getByTestId("object-count")).toHaveText("0");
  await page.getByTestId("tool-redo").click();
  await expect(page.getByTestId("object-count")).toHaveText("2");
});

test("Detect and outline marks an outline already labeled and leaves it out until it is chosen", async ({ page }) => {
  await openJob(page, [], undefined, undefined, SIZE);
  const served = await serveProposals(page);
  const finder = { ...DETECTOR, produces: ["bbox"], offers: offersFor(["text_detect"], ["bbox"]) } satisfies Wire["ConnectionOut"];
  const outliner = {
    ...READY_SAM,
    id: "99999999-9999-4999-8999-999999999999",
    name: "outliner",
    capabilities: ["box_suggest"],
    produces: ["polygon"],
    offers: offersFor(["box_suggest"], ["polygon"]),
  } satisfies Wire["ConnectionOut"];
  const lane = (n: number, x: number): Record<string, unknown> => ({
    id: id(n),
    task: "segment",
    label_class: "lane",
    label: "lane",
    confidence: 0.9 - n / 100,
    mask_confidence: 0.9,
    geometry: { type: "polygon", points: [[x, 220], [x + 140, 220], [x + 140, 300], [x, 300]] },
  });
  await page.route("**/inference/connections", (route) =>
    route.fulfill({ json: { items: [finder, outliner], total: 2 } satisfies Wire["ConnectionPage"] }),
  );
  let labeled: string[] = [];
  await page.route("**/assets/*/proposals", (route) =>
    route.fulfill({
      json: { ...(proposalSet("asset-1") as object), proposals: [lane(1, 60), lane(2, 260), lane(3, 440)], already_labeled: labeled } as never,
    }),
  );

  await page.getByTestId("class-row-lane-name").click();
  await page.getByTestId("tool-suggest").click();
  await page.getByTestId("suggest-detect-outline").click();
  await page.getByTestId("suggest-chosen").click();
  await page.getByTestId("suggest-chosen-1").click();
  await page.getByTestId("suggest-chosen-2").click();
  await page.keyboard.press("Escape");
  await page.getByTestId("suggest-accept").click();
  await expect(page.getByTestId("object-count")).toHaveText("1");

  labeled = [id(1)];
  await page.getByTestId("suggest-detect-outline").click();
  await expect(page.getByTestId("suggest-status")).toHaveText("2 of 3 chosen · 1 already labeled");
  await expect(page.getByTestId("suggest-review-labeled")).toHaveText("Already labeled");
  await page.getByTestId("suggest-chosen").click();
  await expect(page.getByTestId("suggest-chosen-0")).toContainText("Already labeled");
  await expect(page.getByTestId("suggest-chosen-0")).toHaveAttribute("aria-checked", "false");
  await page.keyboard.press("Escape");
  await page.getByTestId("suggest-accept").click();
  await expect(page.getByTestId("object-count")).toHaveText("3");
  expect(served.accepted.at(-1)!.proposals.map((one) => one.id)).toEqual([id(2), id(3)]);
});

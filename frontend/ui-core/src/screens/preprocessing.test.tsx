/**
 * Recipes: a project resource chosen in a release's Export section and written
 * in a modal dialog over the page, on one page: the name and the model, the
 * controls (resize, augmentation), and what they make for the release.
 *
 * Three parts. `recipeDraft` is pure and holds the rules a form restates — the
 * hints preselecting only untouched fields, the body's bounds, the cross-field
 * constraints — so those are asserted without a DOM. The editor's own rules
 * (its fields, drawings, info cards, preview, counts, saving and discarding) are driven
 * through `RecipeDialog` in a minimal host. The entry points — where a recipe
 * is chosen, created, edited and deleted — are driven through the real
 * Dataset page and a release's Export section. Both go through a stubbed wire
 * and assert what a person sees and what the server was sent.
 */

import { act, cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { useRef, useState, type JSX } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DatasetScreen } from "./DatasetScreen";
import { DiscardRecipeDialog, RecipeDialog, type OpenRecipe, type RecipeEditorHandle } from "./dataset/recipe/RecipeDialog";
import { composingProbeSpec, probeSpec, verdictsByStep } from "./dataset/recipe/assessment";
import { AugmentFields } from "./dataset/recipe/fields";
import { suggestName, useRecipeFlow } from "./dataset/recipe/flow";
import { opWords, reasonLines } from "./dataset/recipe/words";
import type { AugmentOperation, AugmentParameter, ExportTarget, RecipePreset, StepCompatibility } from "./queries";
import {
  applyTargetHints,
  canonicalSpec,
  describeRecipeSpec,
  draftFromSpec,
  draftToSpec,
  EMPTY_DRAFT,
  newAugment,
  inRecipeOrder,
  touch,
  type AugmentOp,
  type DraftAugment,
  type RecipeSpec,
} from "./recipeDraft";
import { renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const DATASET = "22222222-2222-4222-8222-222222222222";
const RELEASE = "33333333-3333-4333-8333-333333333333";
const ASSET_A = "aaaaaaaa-0000-4000-8000-000000000001";
const ASSET_B = "aaaaaaaa-0000-4000-8000-000000000002";
const ASSET_C = "aaaaaaaa-0000-4000-8000-000000000003";
const ASSET_D = "aaaaaaaa-0000-4000-8000-000000000004";

const YOLO11: ExportTarget = {
  name: "yolo11",
  label: "YOLO11",
  family: "ultralytics-yolo",
  format: "ultralytics",
  tasks: ["detect", "segment"],
  geometries: ["bbox", "polygon"],
  depth: false,
  hints: {
    recommended_size: [640, 640],
    recommended_strategy: "letterbox",
    trainer_resizes: true,
    augmentation_common: true,
  },
};
const WIDE: ExportTarget = {
  ...YOLO11,
  name: "wide",
  label: "Wide",
  hints: { ...YOLO11.hints, recommended_size: [1280, 720], recommended_strategy: "stretch" },
};
const DUMMY: ExportTarget = {
  name: "dummy",
  label: "dummy",
  family: "other",
  format: "dummy",
  tasks: [],
  geometries: ["bbox"],
  depth: false,
  hints: {
    recommended_size: null,
    recommended_strategy: null,
    trainer_resizes: true,
    augmentation_common: false,
  },
};
const TARGETS = [YOLO11, WIDE, DUMMY];

const LETTERBOX: RecipeSpec = {
  target: "yolo11",
  steps: [
    { kind: "resize", strategy: "letterbox", width: 640, height: 640, pad_value: 114 },
    { kind: "augment", op: "hflip", amount: 0.2, version: 1, params: {} },
    { kind: "augment", op: "brightness_contrast", amount: 0.3, version: 1, params: {} },
  ],
  variants_per_asset: 2,
  balance: null,
};

// --- the augmentation catalog, as `GET /augmentation-operations` lists it -----------

const AMOUNT: AugmentParameter = {
  name: "amount",
  kind: "float",
  default: 0.2,
  minimum: 0,
  maximum: 0.5,
  exclusive_minimum: true,
  inert: false,
  description: "Brightness and contrast factors are each drawn from [1 - amount, 1 + amount].",
};
const INERT_AMOUNT: AugmentParameter = { ...AMOUNT, inert: true, description: "Carried and validated; this operation reads nothing from it." };

function operation(op: AugmentOp, rest: Partial<AugmentOperation> = {}): AugmentOperation {
  return {
    op,
    version: 1,
    family: op === "brightness_contrast" ? "photometric" : "spatial",
    parameters: [op === "brightness_contrast" ? AMOUNT : INERT_AMOUNT],
    modalities: ["image"],
    geometries: ["bbox", "polygon"],
    tasks: ["detect", "segment"],
    semantics: op === "hflip" ? "mirrors" : op === "rot90" ? "reorients" : "preserves",
    loss: "lossless",
    depth: op === "brightness_contrast" ? "unchanged" : "resampled",
    drivers: ["pillow"],
    preview: true,
    reads_labels: false,
    reads_donors: false,
    ...rest,
  };
}

const CATALOG: AugmentOperation[] = [operation("hflip"), operation("brightness_contrast"), operation("rot90")];

/** A brightness version 2 declaring a parameter of each kind the catalog can: what a future registry adds. */
const GAMMA: AugmentParameter = { name: "gamma", kind: "float", default: 1, minimum: 0.5, maximum: 2, exclusive_minimum: false, inert: false, description: "Gamma applied before the shift." };
const PER_CHANNEL: AugmentParameter = { name: "per_channel", kind: "bool", default: false, minimum: null, maximum: null, exclusive_minimum: false, inert: false, description: "Draw each channel's factor apart." };
const SEED_OFFSET: AugmentParameter = { name: "seed_offset", kind: "int", default: 0, minimum: 0, maximum: null, exclusive_minimum: false, inert: false, description: "Offsets the variant's draw." };
const UNUSED: AugmentParameter = { name: "unused", kind: "float", default: 1, minimum: 0, maximum: 4, exclusive_minimum: false, inert: true, description: "Carried and validated; this operation reads nothing from it." };
const BRIGHTNESS_V2 = operation("brightness_contrast", { version: 2, parameters: [AMOUNT, GAMMA, PER_CHANNEL, SEED_OFFSET, UNUSED] });
const CATALOG_V2: AugmentOperation[] = [...CATALOG, BRIGHTNESS_V2];

interface RecipeUsage {
  readonly export_count: number;
  readonly release_id: string;
  readonly release_tag: string;
  readonly target: string | null;
  readonly format: string;
}

/** What a warning says: its button's name — the title — and the description under it. */
function warningSaid(button: HTMLElement): string {
  const described = button.getAttribute("aria-describedby");
  const body = described === null ? "" : (document.getElementById(described)?.textContent ?? "");
  return `${button.getAttribute("aria-label") ?? ""} ${body}`;
}

function recipeRow(name: string, spec: RecipeSpec, usedBy: RecipeUsage | null = null) {
  return {
    id: `cccccccc-0000-4000-8000-${name.padStart(12, "0")}`,
    project_id: PROJECT,
    name,
    spec,
    created_at: "2026-08-20T10:00:00.000000Z",
    updated_at: "2026-08-20T10:00:00.000000Z",
    used_by: usedBy,
  };
}

function assetRow(id: string) {
  return {
    id,
    project_id: PROJECT,
    modality: "image",
    point_cloud: null,
    group_label: null,
    has_depth: false,
    content_hash: id.slice(-12).padStart(64, "0"),
    width: 640,
    height: 480,
    format: "png",
    source_id: null,
    frame_index: null,
    frame_timestamp: null,
    thumbnail_hash: null,
    ingested_at: null,
  };
}

// --- the pure half ---------------------------------------------------------------

const flip: DraftAugment = { op: "hflip", version: 1, amount: "0.2", params: {} };
const brightness: DraftAugment = { op: "brightness_contrast", version: 1, amount: "0.2", params: {} };

describe("recipeDraft", () => {
  it("preselects the strategy and size from the target's hints", () => {
    const draft = applyTargetHints(EMPTY_DRAFT, YOLO11);
    expect(draft.target).toBe("yolo11");
    expect(draft.strategy).toBe("letterbox");
    expect(draft.width).toBe("640");
    expect(draft.height).toBe("640");
  });

  it("rewrites the suggestion only for fields nobody has touched", () => {
    const typed = touch({ ...applyTargetHints(EMPTY_DRAFT, YOLO11), width: "800" }, "width");
    const moved = applyTargetHints(typed, WIDE);
    // The width was chosen; the height and the strategy were not.
    expect(moved.width).toBe("800");
    expect(moved.height).toBe("720");
    expect(moved.strategy).toBe("stretch");
  });

  it("leaves untouched fields alone when the target has no recommendation", () => {
    const from = applyTargetHints(EMPTY_DRAFT, YOLO11);
    const moved = applyTargetHints(from, DUMMY);
    expect(moved.target).toBe("dummy");
    expect(moved.width).toBe("640");
    expect(moved.strategy).toBe("letterbox");
  });

  it("round-trips a stored spec through the draft", () => {
    const outcome = draftToSpec(draftFromSpec("yolo-640", LETTERBOX));
    expect(outcome.kind).toBe("spec");
    if (outcome.kind === "spec") expect(outcome.spec).toEqual(LETTERBOX);
  });

  it("restates the body's bounds beside the field, with the rule named", () => {
    const base = applyTargetHints(EMPTY_DRAFT, YOLO11);
    const tooSmall = draftToSpec({ ...base, width: "16" });
    expect(tooSmall.kind).toBe("problems");
    if (tooSmall.kind === "problems") {
      expect(tooSmall.problems.map((one) => one.step)).toEqual(["resize"]);
      expect(tooSmall.problems[0]?.text).toContain("32 to 8192");
    }
    const pad = draftToSpec({ ...base, padValue: "300" });
    expect(pad.kind === "problems" && pad.problems[0]?.text).toContain("0 to 255");
    // Stretch has no padding, so a pad value out of range is not a problem there.
    expect(draftToSpec({ ...base, strategy: "stretch", padValue: "300" }).kind).toBe("spec");
  });

  it("sends the pad value for the fits that pad, and the default for the ones that cover the frame", () => {
    const base = { ...applyTargetHints(EMPTY_DRAFT, YOLO11), padValue: "0" };
    const padOf = (strategy: "center_crop" | "fill"): number | undefined => {
      const outcome = draftToSpec({ ...base, strategy });
      const resize = outcome.kind === "spec" ? outcome.spec.steps[0] : undefined;
      return resize?.kind === "resize" ? resize.pad_value : undefined;
    };
    expect(padOf("center_crop")).toBe(0);
    expect(padOf("fill")).toBe(114);
    expect(draftToSpec({ ...base, strategy: "center_crop", padValue: "300" }).kind).toBe("problems");
    expect(draftToSpec({ ...base, strategy: "fill", padValue: "300" }).kind).toBe("spec");
  });

  it("round-trips a stored cropping spec and names it by its fit", () => {
    const crop: RecipeSpec = {
      target: null,
      steps: [{ kind: "resize", strategy: "center_crop", width: 512, height: 512, pad_value: 0 }],
      variants_per_asset: 0,
      balance: null,
    };
    const draft = draftFromSpec("crop", crop);
    const outcome = draftToSpec(draft);
    expect(outcome.kind === "spec" && outcome.spec).toEqual(crop);
    expect(suggestName({ ...draft, strategy: "fill" })).toBe("recipe-512-fill");
    expect(describeRecipeSpec(crop)).toBe("center_crop 512×512");
  });

  it("holds the cross-field rule in both directions", () => {
    const base = applyTargetHints(EMPTY_DRAFT, YOLO11);
    const opsWithoutVariants = draftToSpec({ ...base, augments: [flip], variants: "0" });
    expect(opsWithoutVariants.kind === "problems" && opsWithoutVariants.problems[0]?.text).toContain(
      "from 1 to 8",
    );
    const variantsWithoutOps = draftToSpec({ ...base, augments: [], variants: "2" });
    expect(variantsWithoutOps.kind === "problems" && variantsWithoutOps.problems[0]?.text).toContain(
      "at least one augmentation",
    );
    const amount = draftToSpec({ ...base, augments: [{ ...brightness, amount: "0.7" }], variants: "1" }, CATALOG);
    expect(amount.kind === "problems" && amount.problems[0]?.text).toBe("Amount is above 0 and at most 0.5.");
    // The open lower bound is the catalog's: zero is refused, a hair above it is not.
    expect(draftToSpec({ ...base, augments: [{ ...brightness, amount: "0" }], variants: "1" }, CATALOG).kind).toBe("problems");
    expect(draftToSpec({ ...base, augments: [{ ...brightness, amount: "0.01" }], variants: "1" }, CATALOG).kind).toBe("spec");
  });

  it("judges each parameter by the range its registered version declares, and leaves an inert one alone", () => {
    const base = { ...applyTargetHints(EMPTY_DRAFT, YOLO11), variants: "1" };
    const v2 = (params: DraftAugment["params"]): DraftAugment => ({ op: "brightness_contrast", version: 2, amount: "0.2", params });
    const said = (params: DraftAugment["params"]): string | false | undefined => {
      const outcome = draftToSpec({ ...base, augments: [v2(params)] }, CATALOG_V2);
      return outcome.kind === "problems" && outcome.problems[0]?.text;
    };
    expect(said({ gamma: "2.5" })).toBe("Gamma is a number from 0.5 to 2.");
    expect(said({ seed_offset: "-1" })).toBe("Seed offset is a whole number of at least 0.");
    expect(said({ seed_offset: "1.5" })).toBe("Seed offset is a whole number of at least 0.");
    // Inert: carried and never read, so no value of it is a problem here.
    expect(draftToSpec({ ...base, augments: [v2({ unused: "9" })] }, CATALOG_V2).kind).toBe("spec");
    // A version the catalog does not list is the server's to judge.
    expect(draftToSpec({ ...base, augments: [{ ...v2({ gamma: "9" }), version: 7 }] }, CATALOG_V2).kind).toBe("spec");
    const sent = draftToSpec({ ...base, augments: [v2({ gamma: "1.5", per_channel: true, seed_offset: "3" })] }, CATALOG_V2);
    expect(sent.kind === "spec" && sent.spec.steps[1]).toEqual({ kind: "augment", op: "brightness_contrast", amount: 0.2, version: 2, params: { gamma: 1.5, per_channel: true, seed_offset: 3 } });
  });

  it("round-trips a step's version, params, inert amount and order, and the canonical spelling tells them apart", () => {
    const stored: RecipeSpec = {
      target: null,
      steps: [
        { kind: "augment", op: "rot90", amount: 0.35, version: 1, params: {} },
        { kind: "augment", op: "brightness_contrast", amount: 0.1, version: 2, params: { per_channel: true, gamma: 1.25 } },
      ],
      variants_per_asset: 3,
      balance: null,
    };
    const outcome = draftToSpec(draftFromSpec("v2", stored), CATALOG_V2);
    expect(outcome.kind === "spec" && outcome.spec).toEqual(stored);
    const at = (change: Partial<{ version: number; params: Record<string, number | boolean> }>): string =>
      canonicalSpec({ ...stored, steps: [stored.steps[0]!, { ...(stored.steps[1] as Extract<RecipeSpec["steps"][number], { kind: "augment" }>), ...change }] });
    expect(at({})).toBe(canonicalSpec(stored));
    expect(at({ version: 1 })).not.toBe(canonicalSpec(stored));
    expect(at({ params: { per_channel: true, gamma: 1.5 } })).not.toBe(canonicalSpec(stored));
    // Key order is not a difference.
    expect(at({ params: { gamma: 1.25, per_channel: true } })).toBe(canonicalSpec(stored));
  });

  it("suggests a name from the choices, until somebody types one", () => {
    expect(suggestName(EMPTY_DRAFT)).toBe("recipe");
    const sized = applyTargetHints(EMPTY_DRAFT, YOLO11);
    expect(suggestName(sized)).toBe("yolo11-640");
    expect(suggestName({ ...sized, augments: [flip], variants: "2" })).toBe("yolo11-640-aug2");
    expect(suggestName({ ...applyTargetHints(EMPTY_DRAFT, WIDE) })).toBe("wide-1280x720-stretch");
  });

  it("says a spec in one line", () => {
    expect(describeRecipeSpec(LETTERBOX)).toBe("letterbox 640×640 · flip, brightness/contrast · 2 variants");
    expect(describeRecipeSpec({ target: null, steps: [], variants_per_asset: 0 })).toBe("No transform");
  });
});

// --- the screen ------------------------------------------------------------------

function entry(step: string, verdict: StepCompatibility["verdict"], message: string, rest: Partial<StepCompatibility> = {}): StepCompatibility {
  return {
    step,
    version: 1,
    label_class: "lane",
    geometry: "polyline",
    modality: "image",
    verdict,
    reasons: verdict === "supported" ? [] : ["geometry_unsupported"],
    message,
    annotations: 2,
    ...rest,
  };
}

describe("the resolver's verdicts, per operation", () => {
  it("gathers a step's entries: refused when any is, conditions apart", () => {
    const lane = entry("rot90", "refused", "rot90 over class 'lane' (polyline): cannot turn a polyline.");
    const car = entry("rot90", "supported", "rot90 over class 'car' (bbox): supported.", { label_class: "car", geometry: "bbox", reasons: [] });
    const kept = entry("hflip", "conditional", "hflip over class 'lane' (polyline): kept, mirrored.", { reasons: ["loss_requires_consent"] });
    const verdicts = verdictsByStep([lane, car, kept, entry("brightness_contrast", "supported", "supported.", { reasons: [] })]);
    expect(verdicts.get("rot90")).toEqual({ refused: true, reasons: [lane], notes: [] });
    expect(verdicts.get("hflip")).toEqual({ refused: false, reasons: [], notes: [kept] });
    expect(verdicts.get("brightness_contrast")?.refused).toBe(false);
  });

  const step = (reason: string, rest: Partial<StepCompatibility> = {}): StepCompatibility =>
    entry("rot90", "refused", `rot90: raw words for ${reason}.`, { reasons: [reason], ...rest });
  const whole = { label_class: null, geometry: null } as const;

  it("says each reason the resolver gives in a plain sentence, naming the geometry and class it is about", () => {
    expect(reasonLines([step("geometry_unsupported")])).toEqual(["Can't be used with polyline labels (class 'lane')."]);
    expect(reasonLines([step("task_unsupported")])).toEqual(["Doesn't serve what this model trains from polyline labels (class 'lane')."]);
    expect(reasonLines([step("modality_unsupported", { ...whole, modality: "point_cloud" })])).toEqual(["Can't read point cloud assets."]);
    expect(reasonLines([step("driver_unavailable", whole)])).toEqual(["No driver on this server applies it."]);
    expect(reasonLines([step("semantics_unrepresentable", { geometry: "classification_tag", label_class: "weather" })])).toEqual([
      "This model's format can't express what it does to classification tag labels (class 'weather').",
    ]);
    expect(reasonLines([step("loss_requires_consent")])).toEqual(["Loses polyline labels (class 'lane'); the export asks first."]);
    expect(reasonLines([step("requires_split", whole)])).toEqual(["Needs a release with a split: variants are written for the training split only."]);
    expect(reasonLines([step("unknown_combination", whole)])).toEqual(["Not known to work with these labels."]);
  });

  it("collapses one reason over several classes into one line, naming three and counting the rest", () => {
    const over = (label_class: string, geometry: StepCompatibility["geometry"] = "polyline"): StepCompatibility => step("geometry_unsupported", { label_class, geometry });
    expect(reasonLines([over("lane"), over("kerb"), over("lane")])).toEqual(["Can't be used with polyline labels (classes 'lane', 'kerb')."]);
    expect(reasonLines(["a", "b", "c", "d", "e"].map((one) => over(one)))).toEqual(["Can't be used with polyline labels (classes 'a', 'b', 'c' +2 more)."]);
    // Another geometry is another line.
    expect(reasonLines([over("lane"), over("box", "obb")])).toEqual(["Can't be used with polyline labels (class 'lane').", "Can't be used with obb labels (class 'box')."]);
  });

  it("says a reason this build has no words for in the resolver's own sentence, once", () => {
    const newer = step("needs_calibration");
    expect(reasonLines([newer, newer])).toEqual(["rot90: raw words for needs_calibration."]);
    // A newer code beside a known one: the whole sentence, so nothing the server said is lost.
    expect(reasonLines([entry("rot90", "refused", "rot90: both.", { reasons: ["geometry_unsupported", "needs_calibration"] })])).toEqual(["rot90: both."]);
  });

  it("probes every operation once, at its newest version and declared amount", () => {
    expect(probeSpec(CATALOG_V2)).toEqual({
      target: null,
      steps: [
        { kind: "augment", op: "hflip", amount: 0.2, version: 1, params: {} },
        { kind: "augment", op: "brightness_contrast", amount: 0.2, version: 2, params: {} },
        { kind: "augment", op: "rot90", amount: 0.2, version: 1, params: {} },
      ],
      variants_per_asset: 1,
      balance: null,
    });
  });

  it("puts an occluding operation after every other step, in the probe and in the draft, because the kernel refuses it before a cut", () => {
    const catalog = [
      operation("coarse_dropout", { family: "photometric", semantics: "occludes", loss: "lossy", parameters: [INERT_AMOUNT] }),
      operation("translate", { family: "spatial", loss: "lossy", parameters: [INERT_AMOUNT] }),
      operation("hflip"),
    ];
    expect(probeSpec(catalog).steps.map((one) => (one.kind === "augment" ? one.op : null))).toEqual(["translate", "hflip", "coarse_dropout"]);
    const steps = [newAugment(catalog[0]!), newAugment(catalog[1]!), newAugment(catalog[2]!)];
    expect(inRecipeOrder(steps, catalog).map((one) => one.op)).toEqual(["translate", "hflip", "coarse_dropout"]);
  });

  it("puts an operation that reads labels before every other step, because the kernel refuses one after a step that moves them", () => {
    const catalog = [
      operation("hflip"),
      operation("coarse_dropout", { family: "photometric", semantics: "occludes", loss: "lossy", parameters: [INERT_AMOUNT] }),
      operation("object_safe_crop", { loss: "lossy", parameters: [INERT_AMOUNT], reads_labels: true }),
    ];
    expect(probeSpec(catalog).steps.map((one) => (one.kind === "augment" ? one.op : null))).toEqual(["object_safe_crop", "hflip", "coarse_dropout"]);
    const steps = catalog.map((one) => newAugment(one));
    expect(inRecipeOrder(steps, catalog).map((one) => one.op)).toEqual(["object_safe_crop", "hflip", "coarse_dropout"]);
  });

  it("probes an operation that composes images apart from the rest, and refuses it beside a step that moves a label or a balance", () => {
    const catalog = [operation("hflip"), operation("mosaic", { loss: "lossy", parameters: [INERT_AMOUNT], reads_donors: true, preview: false })];
    expect(probeSpec(catalog).steps.map((one) => (one.kind === "augment" ? one.op : null))).toEqual(["hflip"]);
    expect(composingProbeSpec(catalog).steps.map((one) => (one.kind === "augment" ? one.op : null))).toEqual(["mosaic"]);
    const steps = catalog.map((one) => newAugment(one));
    expect(inRecipeOrder(steps, catalog).map((one) => one.op)).toEqual(["mosaic", "hflip"]);
    const draft = { ...applyTargetHints(EMPTY_DRAFT, YOLO11), augments: steps, variants: "1" };
    const outcome = draftToSpec(draft, catalog);
    expect(outcome.kind).toBe("problems");
    if (outcome.kind === "problems") expect(outcome.problems.map((one) => one.text)).toEqual(["mosaic cannot share a recipe with flip: after it only colour, tone, camera and dropout steps may run."]);
    const alone = draftToSpec({ ...draft, augments: [steps[1]!] }, catalog);
    expect(alone.kind).toBe("spec");
    const balanced = draftToSpec({ ...draft, augments: [steps[1]!], balance: "uniform" }, catalog);
    expect(balanced.kind).toBe("problems");
  });
});

// --- the modal, over a stubbed wire ---------------------------------------------

type Answer = { status: number; body?: unknown };
let handlers: ((request: Request) => Answer | undefined)[] = [];
const sent: Request[] = [];
const bodies = new Map<Request, string>();

beforeEach(() => {
  // The amount and pad sliders measure their track on mount.
  stubResizeObserver();
  handlers = [];
  sent.length = 0;
  bodies.clear();
  vi.stubGlobal("fetch", async (request: Request) => {
    sent.push(request);
    if (request.method !== "GET") bodies.set(request, await request.clone().text());
    for (const handler of handlers) {
      const answer = handler(request);
      if (answer !== undefined) {
        return new Response(answer.status === 204 ? null : JSON.stringify(answer.body ?? null), {
          status: answer.status,
          headers: { "content-type": "application/json" },
        });
      }
    }
    return new Response(JSON.stringify({ code: "NO_STUB", message: request.url }), {
      status: 500,
      headers: { "content-type": "application/json" },
    });
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
  globalThis.sessionStorage.clear();
});

function on(method: string, pattern: RegExp, answer: Answer): void {
  handlers.push((request) =>
    request.method === method && pattern.test(new URL(request.url).pathname) ? answer : undefined,
  );
}

function pathOf(request: Request): string {
  return new URL(request.url).pathname;
}

function bodyOf(request: Request): Record<string, unknown> {
  return JSON.parse(bodies.get(request) ?? "{}") as Record<string, unknown>;
}

const FORMAT_REST = { geometries: [], modalities: [], degraded_geometries: [], targets: [] } as const;

const RELEASE_ROW = {
  id: RELEASE,
  dataset_id: DATASET,
  tag: "v1",
  manifest_hash: "abcdef0123456789",
  schema_version: 1,
  asset_count: 4,
  annotation_count: 0,
  split: null,
  created_at: "2026-07-31T10:00:00.000000Z",
  visionset_version: "0.0.1.dev0",
  unreviewed_asset_count: 0,
  excluded_estimated_depth_count: 0,
};

/** Every read the page makes, with the project holding four assets and one release, `v1`. */
function baseline(recipes: ReturnType<typeof recipeRow>[] = []): void {
  on("GET", /\/preprocessing-recipes$/, { status: 200, body: { items: recipes, total: recipes.length } });
  on("GET", /\/export-targets$/, { status: 200, body: { items: TARGETS, total: TARGETS.length } });
  on("GET", /\/augmentation-operations$/, { status: 200, body: { items: CATALOG, total: CATALOG.length } });
  on("GET", /\/schema$/, {
    status: 200,
    body: {
      project_id: PROJECT,
      version: 1,
      classes: [
        { name: "car", geometries: ["bbox"], color: null, attributes: [] },
        { name: "lane", geometries: ["polygon"], color: null, attributes: [] },
      ],
    },
  });
  on("GET", /\/dataset$/, {
    status: 200,
    body: { id: DATASET, project_id: PROJECT, name: "highway", description: null },
  });
  on("GET", /\/releases$/, { status: 200, body: { items: [RELEASE_ROW], total: 1 } });
  on("GET", /\/formats$/, {
    status: 200,
    body: { items: [{ name: "ultralytics", lossy: false, ...FORMAT_REST, targets: ["yolo11", "wide"] }], total: 1 },
  });
  on("GET", /\/stats$/, {
    status: 200,
    body: { dataset_id: DATASET, asset_count: 0, annotated_asset_count: 0, annotation_count: 0, classes: [] },
  });
  on("GET", /\/projects\/[^/]+\/assets$/, {
    status: 200,
    body: { items: [ASSET_A, ASSET_B, ASSET_C, ASSET_D].map(assetRow), total: 4 },
  });
}

/** Choose a target through the grouped picker. */
async function chooseTarget(label: RegExp): Promise<void> {
  await userEvent.click(screen.getByTestId("recipe-target"));
  await userEvent.click(await screen.findByRole("option", { name: label }));
}

const PLAIN: RecipeSpec = { target: null, steps: [], variants_per_asset: 0, balance: null };

/**
 * The recipe dialog and the question that guards it, hosted as the export
 * dialog hosts them: a close asks the editor whether it holds unsaved work, and
 * a saved recipe is the one the dialog now shows.
 */
function Host({ name, onSaved }: { readonly name: string | null; readonly onSaved?: (name: string) => void }): JSX.Element {
  const [open, setOpen] = useState<OpenRecipe | null>({ session: 1, name });
  const [asking, setAsking] = useState(false);
  const editor = useRef<RecipeEditorHandle>(null);
  return (
    <>
      <RecipeDialog
        projectId={PROJECT}
        recipe={open}
        editor={editor}
        onRequestClose={() => {
          if (editor.current?.hasUnsavedChanges() === true) setAsking(true);
          else setOpen(null);
        }}
        onSaved={(saved) => {
          setOpen((before) => (before === null ? null : { session: before.session, name: saved }));
          onSaved?.(saved);
        }}
      />
      <DiscardRecipeDialog
        name={open?.name ?? null}
        open={asking}
        onKeep={() => setAsking(false)}
        onDiscard={() => {
          setAsking(false);
          setOpen(null);
        }}
      />
    </>
  );
}

/** A new recipe's dialog. */
async function openNew(): Promise<HTMLElement> {
  renderWithData(<Host name={null} />);
  const dialog = await screen.findByTestId("recipe-dialog");
  await within(dialog).findByTestId("recipe-editor");
  return dialog;
}

/** A stored recipe's dialog. */
async function openStored(name: string): Promise<HTMLElement> {
  renderWithData(<Host name={name} />);
  const dialog = await screen.findByTestId("recipe-dialog");
  await within(dialog).findByTestId("recipe-editor");
  return dialog;
}

/** The Dataset page, with release `v1` opened: its Export section, in the left column. */
async function openExport(): Promise<HTMLElement> {
  renderWithData(<DatasetScreen projectId={PROJECT} />);
  await userEvent.click(await screen.findByTestId("version-v1"));
  const section = await screen.findByTestId("section-export");
  await within(section).findByTestId("export-form");
  return section;
}

/** The recipe the export's select shows chosen — "No recipe" for none. */
function chosen(exported: HTMLElement): string {
  return within(exported).getByTestId("export-recipe").textContent ?? "";
}

/** Open the export's recipe select and read its options, in order; Escape closes it again. */
async function recipeOptions(exported: HTMLElement): Promise<string[]> {
  await userEvent.click(within(exported).getByTestId("export-recipe"));
  await screen.findByTestId("recipe-row-~none");
  return screen.getAllByRole("option").map((one) => one.getAttribute("data-testid") ?? "");
}

/** Choose a recipe from the export's select, once its option has arrived. */
async function chooseRecipe(exported: HTMLElement, name: string): Promise<void> {
  await waitFor(async () => {
    await userEvent.click(within(exported).getByTestId("export-recipe"));
    await userEvent.click(await screen.findByTestId(`recipe-row-${name}`, {}, { timeout: 200 }));
  });
}

/** The chosen recipe's Edit recipe or Delete, from the "⋯" beside what it does. */
async function recipeAction(exported: HTMLElement, kind: "edit" | "delete"): Promise<void> {
  await userEvent.click(within(exported).getByTestId("recipe-actions"));
  await userEvent.click(await screen.findByTestId(`recipe-${kind}`));
}

/** The variants chosen, by the radio that is checked; "none" while none is. */
function variantsOf(dialog: HTMLElement): string {
  const checked = within(within(dialog).getByTestId("augment-variants")).queryAllByRole("radio").find((one) => one.getAttribute("aria-checked") === "true");
  return checked?.textContent ?? "none";
}

const chooseVariants = (dialog: HTMLElement, count: number): Promise<void> => userEvent.click(within(dialog).getByTestId(`augment-variants-${count}`));

/**
 * The pointer moving off `from` onto `to`. Inside the modal user-event moves
 * the pointer without the out/over pair React derives a leave from, so the
 * pair is sent as a browser sends it.
 */
function pointerLeaves(from: HTMLElement, to: HTMLElement): void {
  fireEvent.pointerOut(from, { relatedTarget: to });
  fireEvent.pointerOver(to, { relatedTarget: from });
}

/** Opens the variants' info tooltip and reads it. */
async function variantsNote(dialog: HTMLElement): Promise<string> {
  return infoNote(within(dialog).getByTestId("augment-variants-info"));
}

/** Opens the model's info tooltip and reads it. */
async function modelNote(dialog: HTMLElement): Promise<string> {
  return infoNote(within(dialog).getByTestId("recipe-target-info"));
}

async function infoNote(button: HTMLElement): Promise<string> {
  await userEvent.hover(button);
  return (await screen.findByRole("tooltip")).textContent ?? "";
}

describe("the editor", () => {
  it("opens a stored recipe on one page, every field filled from it", async () => {
    baseline([recipeRow("yolo-640", LETTERBOX)]);
    const dialog = await openStored("yolo-640");

    expect(within(dialog).getByTestId("recipe-title").textContent).toBe("Edit recipe");
    expect(within(dialog).getByTestId("recipe-editor").getAttribute("data-mode")).toBe("edit");
    expect(within(dialog).getByTestId("recipe-name")).toHaveProperty("value", "yolo-640");
    expect(within(dialog).getByTestId("recipe-target").textContent?.trim()).toBe("YOLO11");
    expect(within(dialog).getByTestId("resize-letterbox").getAttribute("data-state")).toBe("on");
    expect(within(dialog).getByTestId("resize-width")).toHaveProperty("value", "640");
    expect(within(dialog).getByTestId("augment-hflip").getAttribute("aria-checked")).toBe("true");
    expect(variantsOf(dialog)).toBe("2");
    // Nothing has changed, so there is nothing to save.
    expect(within(dialog).getByTestId("recipe-save")).toHaveProperty("disabled", true);
  });

  it("holds the save on the first problem down the page, says it once beside the save, and points the field at it", async () => {
    baseline();
    const dialog = await openNew();
    await chooseTarget(/YOLO11/);

    expect(within(dialog).getByTestId("recipe-title").textContent).toBe("New recipe");
    expect(within(dialog).getByTestId("recipe-save").textContent).toContain("Create recipe");
    expect(within(dialog).getByTestId("recipe-save")).toHaveProperty("disabled", false);

    // A bad width holds the save, says why, and points the field at the message.
    const width = within(dialog).getByTestId("resize-width");
    await userEvent.clear(width);
    await userEvent.type(width, "16");
    expect(within(dialog).getByTestId("recipe-problem").textContent).toContain("32 to 8192");
    expect(width.getAttribute("aria-invalid")).toBe("true");
    expect(width.getAttribute("aria-describedby")).toBe("recipe-status");
    expect(within(dialog).getByTestId("recipe-problem").id).toBe("recipe-status");
    expect(within(dialog).getByTestId("recipe-save")).toHaveProperty("disabled", true);

    // The name sits above the size, so a missing name is the problem said first, and only it.
    const name = within(dialog).getByTestId("recipe-name");
    await userEvent.clear(name);
    expect(within(dialog).getByTestId("recipe-problem").textContent).toContain("Enter a name");
    expect(within(dialog).getAllByTestId("recipe-problem")).toHaveLength(1);
    await userEvent.type(name, "plain");
    expect(within(dialog).getByTestId("recipe-problem").textContent).toContain("32 to 8192");

    await userEvent.clear(within(dialog).getByTestId("resize-width"));
    await userEvent.type(within(dialog).getByTestId("resize-width"), "320");
    expect(within(dialog).queryByTestId("recipe-problem")).toBeNull();
    expect(within(dialog).getByTestId("recipe-save")).toHaveProperty("disabled", false);
  });

  it("holds the save on a missing name, and Enter in a field saves like Create recipe", async () => {
    baseline();
    on("POST", /\/preprocessing-recipes$/, { status: 201, body: recipeRow("plain", PLAIN) });
    const dialog = await openNew();
    const name = within(dialog).getByTestId("recipe-name");

    await userEvent.clear(name);
    expect(within(dialog).getByTestId("recipe-problem").textContent).toContain("Enter a name");
    expect(name.getAttribute("aria-invalid")).toBe("true");
    expect(name.getAttribute("aria-describedby")).toBe("recipe-status");
    expect(within(dialog).getByTestId("recipe-save")).toHaveProperty("disabled", true);
    await userEvent.type(name, "{Enter}");
    expect(sent.some((r) => r.method === "POST")).toBe(false);

    await userEvent.type(name, "plain{Enter}");
    await within(dialog).findByTestId("recipe-saved");
    expect(bodyOf(sent.find((r) => r.method === "POST") as Request)).toEqual({ name: "plain", spec: PLAIN });
  });

  it("asks before Cancel would throw unsaved work away, like any other close", async () => {
    baseline();
    const dialog = await openNew();
    await userEvent.type(within(dialog).getByTestId("recipe-name"), "-x");

    await userEvent.click(within(dialog).getByTestId("recipe-cancel"));
    expect((await screen.findByTestId("recipe-discard-dialog")).textContent).toContain("Discard the new recipe?");
    await userEvent.click(screen.getByTestId("recipe-discard-changes"));
    await waitFor(() => expect(screen.queryByTestId("recipe-dialog")).toBeNull());
  });

  it("asks before a close would throw unsaved work away, and keeps it on Keep editing", async () => {
    baseline([recipeRow("yolo-640", LETTERBOX)]);
    const dialog = await openStored("yolo-640");
    const name = within(dialog).getByTestId("recipe-name");
    await userEvent.clear(name);
    await userEvent.type(name, "yolo-640-v2");

    await userEvent.keyboard("{Escape}");
    expect((await screen.findByTestId("recipe-discard-dialog")).textContent).toContain("Discard changes to yolo-640?");
    await userEvent.click(screen.getByTestId("recipe-keep-editing"));
    await waitFor(() => expect(screen.queryByTestId("recipe-discard-dialog")).toBeNull());
    expect(within(screen.getByTestId("recipe-dialog")).getByTestId("recipe-name")).toHaveProperty("value", "yolo-640-v2");

    await userEvent.keyboard("{Escape}");
    await userEvent.click(await screen.findByTestId("recipe-discard-changes"));
    await waitFor(() => expect(screen.queryByTestId("recipe-dialog")).toBeNull());
  });

  it("closes without asking when nothing changed", async () => {
    baseline([recipeRow("yolo-640", LETTERBOX)]);
    await openStored("yolo-640");

    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByTestId("recipe-dialog")).toBeNull());
    expect(screen.queryByTestId("recipe-discard-dialog")).toBeNull();
  });

  it("says which export used the open recipe, and shows no such row when none did", async () => {
    const stored = [
      recipeRow("yolo-640", LETTERBOX, { export_count: 3, release_id: RELEASE, release_tag: "v0.5", target: "yolo11", format: "ultralytics" }),
      recipeRow("by-format", LETTERBOX, { export_count: 1, release_id: RELEASE, release_tag: "v1", target: null, format: "coco" }),
      recipeRow("plain", PLAIN),
    ];
    baseline(stored);
    const dialog = await openStored("yolo-640");
    expect(within(dialog).getByTestId("recipe-used-by").textContent).toBe("The v0.5 YOLO11 export and 2 earlier");

    cleanup();
    const byFormat = await openStored("by-format");
    expect(within(byFormat).getByTestId("recipe-used-by").textContent).toBe("The v1 coco export");

    cleanup();
    const plain = await openStored("plain");
    expect(within(plain).queryByTestId("recipe-used-by")).toBeNull();
  });

  it("shows no used-by row on a new recipe", async () => {
    baseline([recipeRow("yolo-640", LETTERBOX, { export_count: 1, release_id: RELEASE, release_tag: "v1", target: "yolo11", format: "ultralytics" })]);
    const dialog = await openNew();
    expect(within(dialog).queryByTestId("recipe-used-by")).toBeNull();
  });
});

describe("the recipe in a release's Export section", () => {
  it("lists No recipe first and chosen, then the project's recipes, each with its summary and model for a reader of the page", async () => {
    baseline([recipeRow("yolo-640", LETTERBOX), recipeRow("plain", PLAIN)]);
    const exported = await openExport();

    expect(chosen(exported)).toBe("No recipe");
    await waitFor(async () => {
      await userEvent.keyboard("{Escape}");
      expect(await recipeOptions(exported)).toEqual(["recipe-row-~none", "recipe-row-yolo-640", "recipe-row-plain"]);
    });
    expect(screen.getByTestId("recipe-row-~none").getAttribute("aria-selected")).toBe("true");

    // The detail is in a card beside the highlighted option and, as words, with the option for a screen reader.
    const said = (name: string): string => screen.getByTestId(`recipe-row-${name}`).querySelector("span.sr-only")?.textContent ?? "";
    expect(said("yolo-640")).toContain("Letterbox 640×640");
    expect(said("yolo-640")).toContain("For YOLO11");
    expect(said("plain")).toContain("No transform");
    expect(said("plain")).toContain("For any model");
    await userEvent.keyboard("{Escape}");
    // Nothing is written until the "+" asks for it, and no recipe is chosen for the person.
    expect(screen.queryByTestId("recipe-dialog")).toBeNull();
    // Edit and Delete belong to a chosen recipe.
    expect(within(exported).queryByTestId("recipe-actions")).toBeNull();
  });

  it("says what the chosen recipe does under the select, with its Edit recipe and Delete, and nothing for No recipe", async () => {
    baseline([recipeRow("yolo-640", LETTERBOX), recipeRow("plain", PLAIN)]);
    const exported = await openExport();
    await chooseRecipe(exported, "yolo-640");

    expect(chosen(exported)).toBe("yolo-640");
    expect(within(exported).getByTestId("recipe-chosen").textContent).toContain("Letterbox 640×640");
    expect(within(exported).getByTestId("recipe-actions").getAttribute("aria-label")).toBe("Actions for yolo-640");

    await chooseRecipe(exported, "plain");
    expect(within(exported).getByTestId("recipe-chosen").textContent).toContain("No transform");
    expect(within(exported).getByTestId("recipe-actions").getAttribute("aria-label")).toBe("Actions for plain");

    await chooseRecipe(exported, "~none");
    expect(within(exported).queryByTestId("recipe-chosen")).toBeNull();
    expect(within(exported).queryByTestId("recipe-actions")).toBeNull();
  });

  it("shelves no recipes in the working copy, and the project bar publishes", async () => {
    baseline([recipeRow("yolo-640", LETTERBOX)]);
    renderWithData(<DatasetScreen projectId={PROJECT} />);

    const nav = await screen.findByTestId("version-nav");
    expect(await within(nav).findByTestId("version-working")).not.toBeNull();
    await within(nav).findByTestId("version-v1");
    expect(screen.queryByTestId("recipe-shelf")).toBeNull();
    expect(screen.queryByTestId("recipe-list")).toBeNull();
    expect(screen.queryByTestId("recipe-yolo-640")).toBeNull();
    expect(screen.queryByTestId("recipe-new")).toBeNull();
    expect(screen.queryByTestId("recipe-dialog")).toBeNull();
    expect(screen.getByTestId("publish-release").getAttribute("data-variant")).not.toBe("outline");
  });

  it("opens the working copy for every tab the host names, and opens no recipe", async () => {
    baseline([recipeRow("yolo-640", LETTERBOX)]);
    renderWithData(<DatasetScreen projectId={PROJECT} tab="preprocessing" />);

    const nav = await screen.findByTestId("version-nav");
    await within(nav).findByTestId("version-v1");
    expect(within(nav).getByTestId("version-working").getAttribute("aria-current")).toBe("true");
    expect(screen.getByTestId("publish-release")).not.toBeNull();
    expect(screen.queryByTestId("recipe-dialog")).toBeNull();
  });

  it("writes a new recipe from the \"+\" beside the label, and the saved recipe becomes the export's", async () => {
    let created = false;
    handlers.push((request) => {
      if (request.method !== "GET" || !pathOf(request).endsWith("/preprocessing-recipes")) return undefined;
      const items = created ? [recipeRow("recipe", PLAIN)] : [];
      return { status: 200, body: { items, total: items.length } };
    });
    baseline();
    on("POST", /\/preprocessing-recipes$/, { status: 201, body: recipeRow("recipe", PLAIN) });
    const exported = await openExport();
    expect(chosen(exported)).toBe("No recipe");

    await userEvent.click(within(exported).getByTestId("recipe-new"));
    const dialog = await screen.findByTestId("recipe-dialog");
    await within(dialog).findByTestId("recipe-editor");
    expect(within(dialog).getByTestId("recipe-editor").getAttribute("data-mode")).toBe("create");
    created = true;
    await userEvent.click(within(dialog).getByTestId("recipe-save"));
    const saved = await within(dialog).findByTestId("recipe-saved");
    await userEvent.click(within(saved).getByTestId("recipe-saved-done"));
    await waitFor(() => expect(screen.queryByTestId("recipe-dialog")).toBeNull());

    // The export now runs the recipe that was just written, and the select shows it chosen.
    await waitFor(() => expect(chosen(exported)).toBe("recipe"));
  });

  it("opens the chosen recipe to edit, over the page, and the export keeps it chosen after a save", async () => {
    baseline([recipeRow("yolo-640", LETTERBOX)]);
    on("PUT", /\/preprocessing-recipes\/yolo-640$/, { status: 200, body: recipeRow("yolo-640", { ...LETTERBOX, variants_per_asset: 3 }) });
    const exported = await openExport();
    await chooseRecipe(exported, "yolo-640");

    await recipeAction(exported, "edit");
    const dialog = await screen.findByTestId("recipe-dialog");
    await within(dialog).findByTestId("recipe-editor");
    expect(within(dialog).getByTestId("recipe-editor").getAttribute("data-mode")).toBe("edit");
    expect(within(dialog).getByTestId("recipe-name")).toHaveProperty("value", "yolo-640");
    // The export's section is still on the page beneath it.
    expect(screen.getByTestId("section-export")).not.toBeNull();

    await chooseVariants(dialog, 3);
    await userEvent.click(within(dialog).getByTestId("recipe-save"));
    await within(dialog).findByTestId("recipe-saved");
    expect(sent.some((r) => r.method === "PUT")).toBe(true);
    await userEvent.click(within(dialog).getByTestId("recipe-saved-done"));
    await waitFor(() => expect(screen.queryByTestId("recipe-dialog")).toBeNull());
    expect(chosen(exported)).toBe("yolo-640");
  });

  it("asks before an edit's close throws changes away, and leaves the Export section and its choice standing", async () => {
    baseline([recipeRow("yolo-640", LETTERBOX)]);
    const exported = await openExport();
    await chooseRecipe(exported, "yolo-640");
    await recipeAction(exported, "edit");
    const dialog = await screen.findByTestId("recipe-dialog");
    const name = await within(dialog).findByTestId("recipe-name");
    await userEvent.clear(name);
    await userEvent.type(name, "yolo-640-v2");

    await userEvent.keyboard("{Escape}");
    const ask = await screen.findByTestId("recipe-discard-dialog");
    expect(ask.textContent).toContain("Discard changes to yolo-640?");
    await userEvent.click(within(ask).getByTestId("recipe-discard-changes"));

    await waitFor(() => expect(screen.queryByTestId("recipe-dialog")).toBeNull());
    expect(screen.getByTestId("section-export")).not.toBeNull();
    expect(chosen(exported)).toBe("yolo-640");
    expect(sent.some((r) => r.method === "PUT")).toBe(false);
  });

  it("says when the recipes could not be read, and the export still runs without one", async () => {
    on("GET", /\/preprocessing-recipes$/, { status: 503, body: { code: "WORKSPACE_BUSY", message: "Busy." } });
    baseline();
    const exported = await openExport();

    const said = warningSaid(await within(exported).findByTestId("export-recipes-error"));
    expect(said).toContain("busy");
    expect(said).toContain("The export runs without a recipe");
    expect(within(exported).queryByTestId("recipe-row-~none")).toBeNull();
    expect(within(exported).getByTestId("export-submit")).not.toBeNull();
  });
});

describe("writing a new recipe", () => {
  it("opens on the name and model; a model fills in the size and the name, and says what it takes behind the info button", async () => {
    baseline();
    const dialog = await openNew();

    expect(within(dialog).getByTestId("recipe-title").textContent).toBe("New recipe");
    expect(within(dialog).getByTestId("recipe-editor").getAttribute("data-mode")).toBe("create");
    expect(within(dialog).getByTestId("recipe-target").textContent?.trim()).toBe("Any model");
    // The dialog takes focus itself, not its close button.
    expect(document.activeElement).toBe(dialog);

    await chooseTarget(/YOLO11/);
    // The field says the model's name; what it takes is one press away.
    expect(within(dialog).getByTestId("recipe-target").textContent?.trim()).toBe("YOLO11");
    const meta = await modelNote(dialog);
    expect(meta).toContain("detect · segment");
    expect(meta).toContain("Letterboxes to 640 on its own.");
    expect(within(dialog).getByTestId("recipe-name")).toHaveProperty("value", "yolo11-640");
    expect(within(dialog).getByTestId("recipe-name-suggested").textContent).toBe("Suggested");

    // One Escape closes the model's card and leaves the dialog open.
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("tooltip")).toBeNull());
    expect(screen.getByTestId("recipe-dialog")).not.toBeNull();

    // The controls under it start from what the model recommends.
    expect(within(dialog).getByTestId("resize-letterbox").getAttribute("data-state")).toBe("on");
    expect(within(dialog).getByTestId("resize-width")).toHaveProperty("value", "640");
    expect(within(dialog).getByTestId("resize-height")).toHaveProperty("value", "640");
    expect(await variantsNote(dialog)).toContain("Usual when training YOLO11");
    expect(within(dialog).getByTestId("recipe-save").textContent).toContain("Create recipe");
  });

  it("clears the model from the list itself", async () => {
    baseline();
    const dialog = await openNew();
    await chooseTarget(/YOLO11/);

    await chooseTarget(/^Any model$/);
    expect(within(dialog).getByTestId("recipe-target").textContent?.trim()).toBe("Any model");
    const meta = await modelNote(dialog);
    expect(meta).toContain("A model fills in the fit and size it trains at.");
    expect(meta).not.toContain("on its own");
  });

  it("names the models alone in the list, and says what one takes in a card beside the highlighted option", async () => {
    baseline();
    await openNew();
    await userEvent.click(screen.getByTestId("recipe-target"));
    const option = await screen.findByRole("option", { name: /YOLO11/ });
    // The name is all that shows; the tasks are heard with it, not seen.
    expect(option.querySelector(".text-muted-foreground")).toBeNull();
    expect(option.textContent).toContain("YOLO11");

    // Highlighting it, by pointer or keyboard, opens its card after a moment.
    act(() => option.focus());
    const card = await screen.findByTestId("target-card-yolo11");
    expect(card.textContent).toContain("detect · segment");

    // One Escape closes the list, card and all, and leaves the recipe open.
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("listbox")).toBeNull());
    expect(screen.queryByTestId("target-card-yolo11")).toBeNull();
    expect(screen.getByTestId("recipe-dialog")).not.toBeNull();
  });

  it("keeps a typed size when the model changes, and moves the rest", async () => {
    baseline();
    const dialog = await openNew();
    await chooseTarget(/YOLO11/);
    await userEvent.clear(within(dialog).getByTestId("resize-width"));
    await userEvent.type(within(dialog).getByTestId("resize-width"), "800");

    // The model is changed under the typed width.
    await chooseTarget(/Wide/);

    expect(within(dialog).getByTestId("resize-width")).toHaveProperty("value", "800");
    expect(within(dialog).getByTestId("resize-height")).toHaveProperty("value", "720");
    expect(within(dialog).getByTestId("resize-stretch").getAttribute("data-state")).toBe("on");
  });

  it("names the rule beside the save, points the field at it, and Enter does not get past it", async () => {
    baseline();
    const dialog = await openNew();
    await chooseTarget(/YOLO11/);
    const width = within(dialog).getByTestId("resize-width");
    await userEvent.clear(width);
    await userEvent.type(width, "16");

    expect(within(dialog).getByTestId("recipe-problem").textContent).toContain("32 to 8192");
    expect(width.getAttribute("aria-invalid")).toBe("true");
    expect(width.getAttribute("aria-describedby")).toBe("recipe-status");
    expect(within(dialog).getByTestId("recipe-save")).toHaveProperty("disabled", true);
    // Enter in the field is the save, so it does not get past the problem either.
    await userEvent.type(width, "{Enter}");
    expect(sent.some((r) => r.method === "POST")).toBe(false);
    expect(within(dialog).queryByTestId("recipe-saved")).toBeNull();

    await userEvent.clear(within(dialog).getByTestId("resize-width"));
    await userEvent.type(within(dialog).getByTestId("resize-width"), "320");
    expect(within(dialog).queryByTestId("recipe-problem")).toBeNull();
    expect(within(dialog).getByTestId("recipe-status").textContent).toBe("");
    expect(within(dialog).getByTestId("recipe-save")).toHaveProperty("disabled", false);
  });

  it("draws what the fit does at the size, and the option pointed at before it is chosen", async () => {
    baseline();
    const dialog = await openNew();
    await chooseTarget(/YOLO11/);

    // Every fit's card draws its own fit, as decoration: the card's label names it.
    for (const fit of ["letterbox", "stretch", "fill", "center_crop", "none"]) {
      const art = within(dialog).getByTestId(`resize-${fit}`).querySelector("svg");
      expect(art?.getAttribute("data-fit")).toBe(fit);
      expect(art?.getAttribute("aria-hidden")).toBe("true");
    }

    const stage = within(dialog).getByTestId("recipe-stage");
    expect(stage.getAttribute("aria-hidden")).toBe("true");
    const drawn = (): string | null | undefined => stage.querySelector("svg")?.getAttribute("data-fit");
    expect(drawn()).toBe("letterbox");
    // The caption says what the fit does; the fit and the size are the fields under it, not repeated.
    expect(within(dialog).getByTestId("recipe-stage-caption").textContent).toBe("Keeps the shape and pads the rest.");

    // Pointing at Stretch draws it without choosing it; leaving hands the stage back.
    await userEvent.hover(within(dialog).getByTestId("resize-stretch"));
    expect(drawn()).toBe("stretch");

    expect(within(dialog).getByTestId("resize-letterbox").getAttribute("data-state")).toBe("on");
    pointerLeaves(within(dialog).getByTestId("resize-stretch"), dialog);
    expect(drawn()).toBe("letterbox");

    // The cropping fits are offered beside them, each drawn and captioned with its loss.
    for (const fit of ["fill", "center_crop"]) {
      await userEvent.hover(within(dialog).getByTestId(`resize-${fit}`));
      expect(drawn()).toBe(fit);
      expect(within(dialog).getByTestId("recipe-stage-caption").textContent).toContain("Labels cut mostly away are dropped.");
      pointerLeaves(within(dialog).getByTestId(`resize-${fit}`), dialog);
    }

    await userEvent.click(within(dialog).getByTestId("resize-none"));
    pointerLeaves(within(dialog).getByTestId("resize-none"), dialog);
    expect(within(dialog).getByTestId("recipe-stage-caption").textContent).toBe("Keeps each image at its own size.");
  });

  it("keeps the fit a choice of one while it wraps: one radio per option, the chosen one checked, arrows walk them", async () => {
    baseline();
    const dialog = await openNew();
    await chooseTarget(/YOLO11/);

    const fit = within(dialog).getByTestId("resize-fit");
    const options = within(fit).getAllByRole("radio");
    expect(options.map((one) => one.getAttribute("data-testid"))).toEqual(["resize-letterbox", "resize-stretch", "resize-fill", "resize-center_crop", "resize-none"]);
    expect(options.map((one) => one.getAttribute("aria-checked"))).toEqual(["true", "false", "false", "false", "false"]);
    // Separate options, not a joined strip: a wrapped strip would draw its joins in mid-row.
    expect(fit.getAttribute("data-spacing")).not.toBe("0");

    options[0]?.focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(document.activeElement).toBe(options[1]);
    await userEvent.keyboard(" ");
    expect(options[1]?.getAttribute("aria-checked")).toBe("true");
    expect(options[0]?.getAttribute("aria-checked")).toBe("false");
  });

  it("draws Crop's photograph clearly larger than Fill's, so the two fits read apart", async () => {
    baseline();
    const dialog = await openNew();
    await chooseTarget(/YOLO11/);
    const stage = within(dialog).getByTestId("recipe-stage");
    const photoScale = (): number => {
      const transform = stage.querySelectorAll<SVGGElement>("svg > g")[1]?.style.transform ?? "";
      return Number(/scale\(([\d.]+)/.exec(transform)?.[1]);
    };

    await userEvent.click(within(dialog).getByTestId("resize-fill"));
    const fill = photoScale();
    await userEvent.click(within(dialog).getByTestId("resize-center_crop"));
    const crop = photoScale();
    expect(fill).toBeGreaterThan(0);
    expect(crop / fill).toBeGreaterThanOrEqual(1.2);
  });

  it("draws the common sizes at the control's own size, not the small one", async () => {
    baseline();
    const dialog = await openNew();
    await chooseTarget(/YOLO11/);
    const presets = within(within(dialog).getByTestId("resize-presets")).getAllByRole("radio");
    expect(presets.map((one) => one.textContent)).toEqual(["320 × 320", "416 × 416", "640 × 640", "1024 × 1024", "1280 × 1280"]);
    for (const preset of presets) expect(preset.getAttribute("data-size")).not.toBe("sm");
  });

  it("disables the size where it stands when the fit keeps each image's own size, so nothing can be typed into it", async () => {
    baseline();
    const dialog = await openNew();
    // The pad is not asked: a letterbox keeps the grey it has.
    expect(dialog.querySelector("#recipe-pad")).toBeNull();
    await userEvent.click(within(dialog).getByTestId("resize-none"));

    // Disabled on the inputs and the common sizes themselves, not only through the fieldset.
    const width = within(dialog).getByTestId("resize-width");
    expect(width).toHaveProperty("disabled", true);
    expect(within(dialog).getByTestId("resize-height")).toHaveProperty("disabled", true);
    expect(within(dialog).getByRole("radio", { name: "640 × 640" })).toHaveProperty("disabled", true);
    const before = (width as HTMLInputElement).value;
    await userEvent.type(width, "77");
    expect(width).toHaveProperty("value", before);

    await userEvent.click(within(dialog).getByTestId("resize-letterbox"));
    expect(within(dialog).getByTestId("resize-width")).toHaveProperty("disabled", false);
  });

  it("opens brightness's amount inside its row only while the switch is on, its value in a chip", async () => {
    baseline();
    const dialog = await openNew();
    expect(within(dialog).queryByRole("slider")).toBeNull();

    await userEvent.click(within(dialog).getByTestId("augment-brightness_contrast"));
    const slider = await within(dialog).findByRole("slider");
    // Inside Brightness's own row, with the value it is at beside it.
    expect(within(dialog).getByTestId("augment-row-brightness_contrast").contains(slider)).toBe(true);
    expect(within(dialog).getByTestId("augment-brightness_contrast-amount-value").textContent).toBe("±20%");
    // Its range is the catalog's, the open lower bound one step in.
    expect(slider.getAttribute("aria-valuemin")).toBe("0.05");
    expect(slider.getAttribute("aria-valuemax")).toBe("0.5");
    // Flip's and Rotate's amount is inert: carried, never read, never drawn.
    expect(within(dialog).queryByTestId("recipe-hflip-params")).toBeNull();
    expect(within(dialog).queryByTestId("augment-hflip-amount")).toBeNull();
    // It follows the switch and comes before Rotate's.
    const rotate = within(dialog).getByRole("switch", { name: "Rotate" });
    expect(slider.compareDocumentPosition(rotate) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(dialog).getByRole("switch", { name: "Brightness" }).compareDocumentPosition(slider) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

    await userEvent.click(within(dialog).getByTestId("augment-brightness_contrast"));
    await waitFor(() => expect(within(dialog).queryByRole("slider")).toBeNull());
  });

  it("offers the variants only while an augmentation is on: the first one makes one, and the last one off clears them", async () => {
    baseline();
    const dialog = await openNew();
    const choices = (): HTMLElement[] => within(within(dialog).getByTestId("augment-variants")).getAllByRole("radio");
    expect(choices().map((one) => one.textContent)).toEqual(["1", "2", "3", "4", "5", "6", "7", "8"]);
    // Nothing on: none chosen, and none can be.
    expect(variantsOf(dialog)).toBe("none");
    for (const one of choices()) expect(one).toHaveProperty("disabled", true);

    await userEvent.click(within(dialog).getByTestId("augment-brightness_contrast"));
    expect(variantsOf(dialog)).toBe("1");
    for (const one of choices()) expect(one).toHaveProperty("disabled", false);
    await chooseVariants(dialog, 4);
    expect(variantsOf(dialog)).toBe("4");

    await userEvent.click(within(dialog).getByTestId("augment-brightness_contrast"));
    expect(variantsOf(dialog)).toBe("none");
    for (const one of choices()) expect(one).toHaveProperty("disabled", true);
    // What variants are for is one press away, not a line under the row.
    expect(await variantsNote(dialog)).toContain("training split");
  });

  it("draws what each augmentation does in a card beside its label, and one Escape closes only the card", async () => {
    baseline();
    const dialog = await openNew();

    const flip = within(dialog).getByTestId("augment-hflip-info");
    expect(flip.getAttribute("aria-label")).toBe("About flip");
    await userEvent.hover(flip);
    const card = await screen.findByRole("tooltip");
    expect(card.textContent).toContain("Mirrors left to right");
    expect(card.textContent).toContain("Its labels are mirrored with it.");
    // The drawing is decoration: the card says it in words.
    expect(card.querySelector("svg")?.getAttribute("aria-hidden")).toBe("true");
    expect(flip.getAttribute("aria-describedby")).toBe(card.id);

    // Brightness's card says how far its amount reaches; Rotate's, what it refuses.
    pointerLeaves(flip, dialog);
    await userEvent.hover(within(dialog).getByTestId("augment-brightness_contrast-info"));
    expect((await screen.findByRole("tooltip")).textContent).toContain("by up to its amount");
    pointerLeaves(within(dialog).getByTestId("augment-brightness_contrast-info"), dialog);
    within(dialog).getByTestId("augment-rot90-info").focus();
    expect((await screen.findByRole("tooltip")).textContent).toContain("Its labels turn with it.");

    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("tooltip")).toBeNull());
    expect(screen.getByTestId("recipe-dialog")).not.toBeNull();
  });

  it("labels each augmentation switch by its row and says what it does", async () => {
    baseline();
    const dialog = await openNew();

    const flip = within(dialog).getByRole("switch", { name: "Flip" });
    expect(flip.getAttribute("aria-describedby")).toBe("augment-hflip-detail");
    // Said once on screen, in the info card; the switch carries the same words for a screen reader only.
    const detail = dialog.querySelector("#augment-hflip-detail");
    expect(detail?.textContent?.trim()).toBe("Mirrors left to right. Its labels are mirrored with it.");
    expect(detail?.classList.contains("sr-only")).toBe(true);
    expect(within(dialog).getByRole("switch", { name: "Brightness" })).not.toBeNull();
    expect(within(dialog).getByRole("switch", { name: "Rotate" })).not.toBeNull();
  });

  it("creates the recipe the page describes, and says it is ready", async () => {
    baseline();
    on("POST", /\/preprocessing-recipes$/, { status: 201, body: recipeRow("yolo-640", LETTERBOX) });
    const dialog = await openNew();
    await chooseTarget(/YOLO11/);
    const name = within(dialog).getByTestId("recipe-name");
    await userEvent.clear(name);
    await userEvent.type(name, "yolo-640");
    expect(within(dialog).queryByTestId("recipe-name-suggested")).toBeNull();
    await userEvent.click(within(dialog).getByTestId("augment-hflip"));
    await userEvent.click(within(dialog).getByTestId("augment-brightness_contrast"));
    // The amount, from 0.20 to 0.30 in two of its 0.05 steps.
    const amount = within(dialog).getByRole("slider", { name: "Amount" });
    amount.focus();
    await userEvent.keyboard("{ArrowRight}{ArrowRight}");
    await chooseVariants(dialog, 2);

    await userEvent.click(within(dialog).getByTestId("recipe-save"));

    const create = () => sent.find((r) => r.method === "POST" && pathOf(r).endsWith("/preprocessing-recipes"));
    await waitFor(() => expect(create()).not.toBeUndefined());
    expect(bodyOf(create() as Request)).toEqual({ name: "yolo-640", spec: LETTERBOX });
    const saved = await within(dialog).findByTestId("recipe-saved");
    expect(saved.textContent).toContain("yolo-640 is ready");
    expect(saved.textContent).toContain("Letterbox 640×640 · flip, brightness/contrast · 2 variants");
    // Done closes; nothing is left to lose.
    await userEvent.click(within(saved).getByTestId("recipe-saved-done"));
    await waitFor(() => expect(screen.queryByTestId("recipe-dialog")).toBeNull());
    expect(screen.queryByTestId("recipe-discard-dialog")).toBeNull();
  });

  it("renders a refused save as prose beside the save, never as its code, until the draft changes", async () => {
    baseline();
    on("POST", /\/preprocessing-recipes$/, {
      status: 409,
      body: { code: "PREPROCESSING_RECIPE_NAME_TAKEN", message: "project 1111 already has a recipe named 'yolo-640'" },
    });
    const dialog = await openNew();
    await userEvent.click(within(dialog).getByTestId("recipe-save"));

    const said = (await within(dialog).findByTestId("recipe-save-error")).textContent ?? "";
    expect(said).toContain("already exists");
    expect(said).not.toContain("PREPROCESSING_RECIPE_NAME_TAKEN");
    expect(said).not.toContain("1111");
    expect(within(dialog).queryByTestId("recipe-saved")).toBeNull();
    // Answering it — a change to the draft — retires it.
    await userEvent.click(within(dialog).getByTestId("augment-hflip"));
    expect(within(dialog).queryByTestId("recipe-save-error")).toBeNull();
  });

  it("says why the model cannot be chosen when the catalog could not be read", async () => {
    on("GET", /\/export-targets$/, { status: 503, body: { code: "WORKSPACE_BUSY", message: "Busy." } });
    baseline();
    const dialog = await openNew();

    expect(within(dialog).getByTestId("recipe-targets-error").textContent).toContain("Try again to choose a model");
    expect(within(dialog).queryByTestId("recipe-target")).toBeNull();
    // The model is optional: the recipe can still be created without one.
    expect(within(dialog).getByTestId("recipe-save")).toHaveProperty("disabled", false);
  });
});

describe("what the recipe makes for the release it was opened from", () => {
  const SPLIT_RELEASE = { ...RELEASE_ROW, split: { train: 0.5, val: 0.25, test: 0.25, seed: 0, group_by: null, block_size: null } };
  const PICTURE = {
    annotations: [],
    asset_id: ASSET_B,
    frame_index: null,
    height: 48,
    width: 64,
    image_base64: "iVBORw0KGgo=",
    media_type: "image/png",
    original_height: 480,
    original_width: 640,
    source_name: null,
    variant: 0,
    content_hash: "9f8e7d6c5b4a39281706f5e4d3c2b1a0",
    recipe_hash: "1a2b3c4d5e6f70819293a4b5c6d7e8f9",
    showcase: false,
    draws: [],
    export_width: 64,
    export_height: 48,
    downsampled: false,
    losses: [],
  };

  /** The Dataset page with `v1` split three ways, and a new recipe opened from its export. */
  async function openFromSplitRelease(): Promise<HTMLElement> {
    on("GET", /\/releases$/, { status: 200, body: { items: [SPLIT_RELEASE], total: 1 } });
    on("GET", new RegExp(`/releases/${RELEASE}/assignment$`), { status: 200, body: { train: [ASSET_B, ASSET_A], val: [ASSET_C], test: [ASSET_D] } });
    baseline();
    const exported = await openExport();
    await userEvent.click(within(exported).getByTestId("recipe-new"));
    const dialog = await screen.findByTestId("recipe-dialog");
    await within(dialog).findByTestId("recipe-editor");
    return dialog;
  }

  const count = (dialog: HTMLElement, row: string): string => within(dialog).getByTestId(`recipe-tally-${row}`).querySelector("dd")?.textContent ?? "";
  const assessments = (): Request[] => sent.filter((r) => r.method === "POST" && pathOf(r).endsWith("/recipe-assessment"));

  it("counts what the export writes from the server's assessment, for the model it names, and the variants on the training split only", async () => {
    // The server's answer, as a function of what it was sent: two train, one val, one test, and the variants it was asked for.
    handlers.push((request) => {
      if (request.method !== "POST" || !pathOf(request).endsWith("/recipe-assessment")) return undefined;
      return { status: 200, body: { release_id: RELEASE, target: "yolo11", format: "ultralytics", resolution: [], refusal: null, balance: null, depth: null, counts: { source_files: 4, augmented_files: 6, train_images: 8, val_images: 1, test_images: 1, dropped_labels: 0, clipped_labels: 0, augment_dropped_labels: 0, augment_clipped_labels: 0, estimated_bytes: null } } };
    });
    const dialog = await openFromSplitRelease();
    // No model, here or in the export: nothing to count against, and nothing asked.
    expect((await within(dialog).findByTestId("recipe-tally-no-model")).textContent).toContain("Choose a model");
    expect(assessments()).toHaveLength(0);

    await chooseTarget(/YOLO11/);
    await within(dialog).findByTestId("recipe-tally-written", {}, { timeout: 2000 });
    expect(within(dialog).getByTestId("recipe-tally").textContent).toContain("For v1 · YOLO11");
    expect(new URL(assessments()[0]!.url).searchParams.get("target")).toBe("yolo11");
    expect(pathOf(assessments()[0]!)).toBe(`/releases/${RELEASE}/recipe-assessment`);
    expect(count(dialog, "train")).toBe("2");
    expect(count(dialog, "added")).toBe("+6");
    expect(count(dialog, "val")).toBe("1· unchanged");
    expect(count(dialog, "test")).toBe("1· unchanged");
    expect(count(dialog, "written")).toBe("10");

    // The draft's own spec is what is sent once it settles.
    await userEvent.click(within(dialog).getByTestId("augment-hflip"));
    await chooseVariants(dialog, 3);
    await waitFor(() => expect(assessments().map(bodyOf).some((body) => body.variants_per_asset === 3 && JSON.stringify(body.steps).includes('"op":"hflip"'))).toBe(true), { timeout: 2000 });
  });

  it("says the refusal an export of the draft would answer with, in prose, never its code", async () => {
    on("POST", /\/recipe-assessment$/, {
      status: 200,
      body: { release_id: RELEASE, target: "yolo11", format: "ultralytics", resolution: [], balance: null, depth: null, counts: null, refusal: { code: "AUGMENTATION_REQUIRES_SPLIT", message: "release v1 has no split" } },
    });
    baseline();
    const exported = await openExport();
    await userEvent.click(within(exported).getByTestId("recipe-new"));
    const dialog = await screen.findByTestId("recipe-dialog");
    await within(dialog).findByTestId("recipe-editor");
    await chooseTarget(/YOLO11/);

    const said = (await within(dialog).findByTestId("recipe-tally-refused", {}, { timeout: 2000 })).textContent ?? "";
    expect(said).toContain("published without a split");
    expect(said).not.toContain("AUGMENTATION_REQUIRES_SPLIT");
    expect(within(dialog).queryByTestId("recipe-tally-written")).toBeNull();
  });

  it("previews the release's first training image through the draft, and each variant on its tab", async () => {
    on("POST", /\/preprocessing-preview$/, { status: 200, body: PICTURE });
    const dialog = await openFromSplitRelease();

    const image = await within(dialog).findByTestId("recipe-preview-image", {}, { timeout: 2000 });
    expect(image.querySelector("img")?.getAttribute("src")).toBe("data:image/png;base64,iVBORw0KGgo=");
    expect(within(dialog).queryByTestId("recipe-stage")).toBeNull();
    const previews = (): Record<string, unknown>[] => sent.filter((r) => r.method === "POST" && pathOf(r).endsWith("/preprocessing-preview")).map(bodyOf);
    expect(previews()[0]).toMatchObject({ asset_id: ASSET_B, variant: 0, spec: { steps: [], variants_per_asset: 0 } });
    // No variants, no tabs: the original is all there is to show.
    expect(within(dialog).queryByTestId("recipe-preview-tabs")).toBeNull();

    await userEvent.click(within(dialog).getByTestId("augment-hflip"));
    await chooseVariants(dialog, 2);
    const tabs = await within(dialog).findByTestId("recipe-preview-tabs", {}, { timeout: 2000 });
    expect(within(tabs).getAllByRole("radio").map((one) => one.textContent)).toEqual(["Original", "Variant 1", "Variant 2"]);
    await userEvent.click(within(tabs).getByRole("radio", { name: "Variant 2" }));
    await waitFor(() => expect(previews().at(-1)).toMatchObject({ asset_id: ASSET_B, variant: 2, spec: { variants_per_asset: 2 } }));
  });

  describe("the preview's account of the draw", () => {
    const previews = (): Record<string, unknown>[] => sent.filter((r) => r.method === "POST" && pathOf(r).endsWith("/preprocessing-preview")).map(bodyOf);

    async function openOnVariant(body: Record<string, unknown>): Promise<HTMLElement> {
      handlers.push((request) => {
        if (request.method !== "POST" || !pathOf(request).endsWith("/preprocessing-preview")) return undefined;
        const asked = JSON.parse(bodies.get(request) ?? "{}") as { variant: number; showcase: boolean };
        return { status: 200, body: { ...PICTURE, ...body, variant: asked.variant, showcase: asked.showcase && asked.variant > 0 } };
      });
      const dialog = await openFromSplitRelease();
      await userEvent.click(within(dialog).getByTestId("augment-hflip"));
      await chooseVariants(dialog, 2);
      const tabs = await within(dialog).findByTestId("recipe-preview-tabs", {}, { timeout: 2000 });
      await userEvent.click(within(tabs).getByRole("radio", { name: "Variant 2" }));
      await waitFor(() => expect(previews().at(-1)).toMatchObject({ variant: 2 }));
      return dialog;
    }

    it("captions the exact draw, lists what was sampled and the key that finds it in the export report", async () => {
      const dialog = await openOnVariant({ draws: [{ op: "rotate", version: 1, values: { angle: 12.34567, "window.x": 4, flip: true } }] });
      await waitFor(() => expect(within(dialog).getByTestId("recipe-preview-caption").textContent).toBe("Variant 2 of this image, drawn exactly as the export draws it."));
      expect(previews().at(-1)).toMatchObject({ showcase: false });
      expect(within(dialog).getByTestId("recipe-preview-draw-0").textContent).toBe("angle 12.346 · window x 4 · flip true");
      expect(within(dialog).getByTestId("recipe-preview-key").textContent).toBe("recipe 1a2b3c4d · image 9f8e7d6c · variant 2");
    });

    it("sends showcase and says it is illustrative, with no reproduce key", async () => {
      const dialog = await openOnVariant({ draws: [{ op: "rotate", version: 1, values: { angle: 30 } }] });
      await userEvent.click(within(dialog).getByTestId("recipe-preview-mode-showcase"));
      await waitFor(() => expect(previews().at(-1)).toMatchObject({ variant: 2, showcase: true }));
      await waitFor(() => expect(within(dialog).getByTestId("recipe-preview-caption").textContent).toBe("Illustrative: every step at its full strength. No export writes this image."));
      expect(within(dialog).queryByTestId("recipe-preview-key")).toBeNull();
    });

    it("lists each label a step cut, hid or hazed, with the class and the step", async () => {
      const dialog = await openOnVariant({
        losses: [
          { annotation_id: ASSET_A, label_class: "car", step: "rotate", dropped: true },
          { annotation_id: ASSET_C, label_class: "dog", step: "resize", dropped: false },
          { annotation_id: ASSET_D, label_class: "cat", step: "coarse_dropout", dropped: false },
          { annotation_id: ASSET_C, label_class: "dog", step: "rotate", dropped: true },
          { annotation_id: ASSET_B, label_class: "clear", step: "fog", dropped: false },
        ],
      });
      const losses = await within(dialog).findByTestId("recipe-preview-losses");
      expect(losses.textContent).toContain("4 labels affected");
      expect(within(losses).getAllByTestId("recipe-preview-loss").map((one) => one.textContent)).toEqual([
        "car: cut away by Tilt",
        "dog: cut down by the resize",
        "cat: hidden by Cutout",
        "dog: cut away by Tilt",
        "clear: hazed by Fog",
      ]);
    });

    it("keeps the image selector after a refusal, so another image can be chosen", async () => {
      handlers.push((request) => {
        if (request.method !== "POST" || !pathOf(request).endsWith("/preprocessing-preview")) return undefined;
        const asked = JSON.parse(bodies.get(request) ?? "{}") as { asset_id: string };
        return asked.asset_id === ASSET_B
          ? { status: 409, body: { code: "EXPORT_SOURCE_UNREADABLE", message: "asset bytes are gone" } }
          : { status: 200, body: PICTURE };
      });
      const dialog = await openFromSplitRelease();
      await within(dialog).findByTestId("recipe-preview-error", {}, { timeout: 2000 });
      const samples = within(dialog).getByTestId("recipe-preview-samples");
      await userEvent.click(within(samples).getByRole("radio", { name: "Image 2" }));
      await waitFor(() => expect(previews().at(-1)).toMatchObject({ asset_id: ASSET_A }));
      await within(dialog).findByTestId("recipe-preview-image", {}, { timeout: 2000 });
    });

    it("says the shown size is not the export's when the preview was shrunk", async () => {
      const dialog = await openOnVariant({ downsampled: true, width: 512, height: 384, export_width: 2048, export_height: 1536 });
      expect((await within(dialog).findByTestId("recipe-preview-downsampled")).textContent).toBe("Shown at 512×384; the export writes 2048×1536.");
    });

    it("previews the second training image when it is chosen", async () => {
      on("POST", /\/preprocessing-preview$/, { status: 200, body: PICTURE });
      const dialog = await openFromSplitRelease();
      const samples = await within(dialog).findByTestId("recipe-preview-samples", {}, { timeout: 2000 });
      expect(within(samples).getAllByRole("radio").map((one) => one.textContent)).toEqual(["Image 1", "Image 2"]);
      await userEvent.click(within(samples).getByRole("radio", { name: "Image 2" }));
      await waitFor(() => expect(previews().at(-1)).toMatchObject({ asset_id: ASSET_A }));
    });

    it("says an export would refuse the recipe beside the picture", async () => {
      on("POST", /\/preprocessing-preview$/, { status: 200, body: PICTURE });
      on("POST", /\/recipe-assessment$/, {
        status: 200,
        body: { release_id: RELEASE, target: "yolo11", format: "ultralytics", resolution: [], balance: null, depth: null, counts: null, refusal: { code: "AUGMENTATION_REQUIRES_SPLIT", message: "release v1 has no split" } },
      });
      const dialog = await openFromSplitRelease();
      await chooseTarget(/YOLO11/);
      expect((await within(dialog).findByTestId("recipe-preview-refused", {}, { timeout: 2000 })).textContent).toContain("would refuse this recipe");
    });
  });

  it("draws the fit instead when the server refuses the picture, says why quietly, and the save is not held", async () => {
    on("POST", /\/preprocessing-preview$/, {
      status: 409,
      body: { code: "EXPORT_SOURCE_UNREADABLE", message: "asset bytes are gone" },
    });
    const dialog = await openFromSplitRelease();

    const said = await within(dialog).findByTestId("recipe-preview-error", {}, { timeout: 2000 });
    expect(said.textContent).not.toContain("EXPORT_SOURCE_UNREADABLE");
    expect(said.className).not.toContain("destructive");
    expect(within(dialog).getByTestId("recipe-stage")).not.toBeNull();
    expect(within(dialog).queryByTestId("recipe-preview-image")).toBeNull();
    expect(within(dialog).getByTestId("recipe-save")).toHaveProperty("disabled", false);
  });

  it("says an unsplit release's count without folds, and asks for no folds", async () => {
    on("POST", /\/recipe-assessment$/, {
      status: 200,
      body: { release_id: RELEASE, target: "yolo11", format: "ultralytics", resolution: [], refusal: null, balance: null, depth: null, counts: { source_files: 4, augmented_files: 0, train_images: null, val_images: null, test_images: null, dropped_labels: 1, clipped_labels: 0, augment_dropped_labels: 0, augment_clipped_labels: 0, estimated_bytes: null } },
    });
    baseline();
    const exported = await openExport();
    await userEvent.click(within(exported).getByTestId("recipe-new"));
    const dialog = await screen.findByTestId("recipe-dialog");
    await within(dialog).findByTestId("recipe-editor");
    await chooseTarget(/YOLO11/);

    expect((await within(dialog).findByTestId("recipe-tally-written", {}, { timeout: 2000 })).querySelector("dd")?.textContent).toBe("4· no split");
    expect(count(dialog, "dropped")).toBe("1· cut away");
    expect(within(dialog).queryByTestId("recipe-tally-train")).toBeNull();
    expect(sent.some((r) => pathOf(r).endsWith("/assignment"))).toBe(false);
    // Nothing to preview without a training image: the fit is drawn.
    expect(within(dialog).getByTestId("recipe-stage")).not.toBeNull();
  });

  it("counts nothing and asks for nothing when opened without a release", async () => {
    baseline();
    const dialog = await openNew();
    await userEvent.click(within(dialog).getByTestId("augment-hflip"));

    expect(within(dialog).queryByTestId("recipe-tally")).toBeNull();
    expect(within(dialog).getByTestId("recipe-stage")).not.toBeNull();
    await new Promise((resolve) => setTimeout(resolve, 400));
    expect(sent.some((r) => pathOf(r).endsWith("/assignment") || pathOf(r).endsWith("/preprocessing-preview") || pathOf(r).endsWith("/recipe-assessment"))).toBe(false);
  });
});

describe("the augment rows read the catalog", () => {
  const ROT90_REFUSED = "rot90 over class 'lane' (polyline): a quarter turn cannot move a polyline.";

  const HFLIP_HELD = "hflip over class 'lane' (polyline): kept, with the loss consented to.";

  /** The resolver's answer for whatever spec is sent: rot90 refused over the lanes, hflip conditional, the rest supported. */
  function verdictFor(op: string): StepCompatibility {
    if (op === "rot90") return entry("rot90", "refused", ROT90_REFUSED);
    if (op === "hflip") return entry("hflip", "conditional", HFLIP_HELD, { reasons: ["loss_requires_consent"] });
    return entry(op, "supported", `${op}: supported.`, { reasons: [] });
  }

  function resolver(): void {
    handlers.push((request) => {
      if (request.method !== "POST" || !pathOf(request).endsWith("/recipe-assessment")) return undefined;
      const steps = (JSON.parse(bodies.get(request) ?? "{}") as { steps: { kind: string; op?: string }[] }).steps;
      const resolution = steps
        .filter((step) => step.kind === "augment")
        .map((step) => verdictFor(step.op ?? ""));
      const refused = resolution.some((one) => one.verdict === "refused");
      return {
        status: 200,
        body: {
          release_id: RELEASE,
          target: new URL(request.url).searchParams.get("target"),
          format: "ultralytics",
          resolution,
          balance: null,
          depth: null,
          counts: refused ? null : { source_files: 4, augmented_files: 0, train_images: null, val_images: null, test_images: null, dropped_labels: 0, clipped_labels: 0, augment_dropped_labels: 0, augment_clipped_labels: 0, estimated_bytes: null },
          refusal: refused ? { code: "AUGMENTATION_INCOMPATIBLE", message: ROT90_REFUSED } : null,
        },
      };
    });
  }

  async function openFromRelease(): Promise<HTMLElement> {
    resolver();
    baseline();
    const exported = await openExport();
    await userEvent.click(within(exported).getByTestId("recipe-new"));
    const dialog = await screen.findByTestId("recipe-dialog");
    await within(dialog).findByTestId("recipe-editor");
    return dialog;
  }

  /** Dimmed unconditionally: the label primitive's own `peer-disabled:opacity-50` does not count. */
  const dimmed = (node: HTMLElement): boolean => node.className.split(/\s+/).includes("opacity-50");

  const rows = (dialog: HTMLElement): string[] => [...dialog.querySelectorAll("[data-testid^='augment-row-']")].map((one) => one.getAttribute("data-testid") ?? "");

  it("draws one row per op the catalog lists, in its order, and nothing the catalog leaves out", async () => {
    on("GET", /\/augmentation-operations$/, { status: 200, body: { items: [CATALOG[2], CATALOG[0]], total: 2 } });
    baseline();
    const dialog = await openNew();
    expect(rows(dialog)).toEqual(["augment-row-rot90", "augment-row-hflip"]);
    expect(within(dialog).queryByTestId("augment-brightness_contrast")).toBeNull();
  });

  it("keeps a refused operation on the page, dimmed, with the resolver's sentence, and it cannot be switched on", async () => {
    const dialog = await openFromRelease();
    await chooseTarget(/YOLO11/);

    const rotate = within(dialog).getByTestId("augment-row-rot90");
    await waitFor(() => expect(rotate.getAttribute("data-refused")).toBe("true"), { timeout: 2000 });
    expect(within(rotate).getByTestId("augment-rot90-reason").textContent).toBe("Can't be used with polyline labels (class 'lane').");
    expect(dimmed(within(rotate).getByText("Rotate"))).toBe(true);
    const toggle = within(dialog).getByRole("switch", { name: "Rotate" });
    expect(toggle).toHaveProperty("disabled", true);
    // The reason is heard with the switch.
    expect(document.getElementById(toggle.getAttribute("aria-describedby") ?? "")?.textContent).toContain("Can't be used with polyline labels (class 'lane').");
    // The info button keeps its colour: what the op is for is still worth knowing.
    expect(within(rotate).getByTestId("augment-rot90-info").closest(".opacity-50")).toBeNull();
    // The others are untouched.
    expect(within(dialog).getByTestId("augment-row-hflip").getAttribute("data-refused")).toBeNull();
    expect(within(dialog).getByRole("switch", { name: "Flip" })).toHaveProperty("disabled", false);
    // The verdicts are the probe's: every op asked about at once, for the model chosen.
    const probe = sent.filter((r) => pathOf(r).endsWith("/recipe-assessment")).map(bodyOf).find((body) => body.variants_per_asset === 1);
    expect(probe).toEqual(probeSpec(CATALOG));
  });

  it("draws each verdict the wire carries: refused dimmed with its reason, conditional with a warning, supported plain", async () => {
    const dialog = await openFromRelease();
    await chooseTarget(/YOLO11/);
    const rotate = within(dialog).getByTestId("augment-row-rot90");
    await waitFor(() => expect(rotate.getAttribute("data-refused")).toBe("true"), { timeout: 2000 });
    expect(within(rotate).queryByTestId("augment-rot90-note")).toBeNull();

    const flip = within(dialog).getByTestId("augment-row-hflip");
    expect(flip.getAttribute("data-refused")).toBeNull();
    expect(within(flip).queryByTestId("augment-hflip-reason")).toBeNull();
    expect(dimmed(within(flip).getByText("Flip"))).toBe(false);
    const note = within(flip).getByTestId("augment-hflip-note");
    expect(warningSaid(note)).toContain("Loses polyline labels (class 'lane'); the export asks first.");
    const flipSwitch = within(dialog).getByRole("switch", { name: "Flip" });
    expect(flipSwitch).toHaveProperty("disabled", false);
    expect(document.getElementById(flipSwitch.getAttribute("aria-describedby") ?? "")?.textContent).toContain("Loses polyline labels (class 'lane'); the export asks first.");

    const brightness = within(dialog).getByTestId("augment-row-brightness_contrast");
    expect(brightness.getAttribute("data-refused")).toBeNull();
    expect(within(brightness).queryByTestId("augment-brightness_contrast-reason")).toBeNull();
    expect(within(brightness).queryByTestId("augment-brightness_contrast-note")).toBeNull();
    const brightnessSwitch = within(dialog).getByRole("switch", { name: "Brightness" });
    expect(brightnessSwitch).toHaveProperty("disabled", false);
    expect(document.getElementById(brightnessSwitch.getAttribute("aria-describedby") ?? "")?.textContent).not.toMatch(/Can't|Loses/);
  });

  it("keeps a refused operation that is already on switchable off, with its reason, and disables it once off", async () => {
    const dialog = await openFromRelease();
    await userEvent.click(within(dialog).getByRole("switch", { name: "Rotate" }));
    await chooseTarget(/YOLO11/);

    const rotate = within(dialog).getByTestId("augment-row-rot90");
    await waitFor(() => expect(rotate.getAttribute("data-refused")).toBe("true"), { timeout: 2000 });
    expect(within(rotate).getByTestId("augment-rot90-reason").textContent).toBe("Can't be used with polyline labels (class 'lane').");
    const toggle = within(dialog).getByRole("switch", { name: "Rotate" });
    expect(toggle.getAttribute("aria-checked")).toBe("true");
    expect(toggle).toHaveProperty("disabled", false);

    await userEvent.click(toggle);
    expect(toggle.getAttribute("aria-checked")).toBe("false");
    expect(toggle).toHaveProperty("disabled", true);
    expect(rotate.getAttribute("data-refused")).toBe("true");
  });

  it("asks again when the model changes, and asks for nothing without one", async () => {
    const dialog = await openFromRelease();
    await new Promise((resolve) => setTimeout(resolve, 400));
    expect(sent.some((r) => pathOf(r).endsWith("/recipe-assessment"))).toBe(false);
    expect(within(dialog).getByTestId("augment-row-rot90").getAttribute("data-refused")).toBeNull();

    await chooseTarget(/YOLO11/);
    await waitFor(() => expect(within(dialog).getByTestId("augment-row-rot90").getAttribute("data-refused")).toBe("true"), { timeout: 2000 });
    await chooseTarget(/Wide/);
    const targets = (): (string | null)[] => sent.filter((r) => pathOf(r).endsWith("/recipe-assessment")).map((r) => new URL(r.url).searchParams.get("target"));
    await waitFor(() => expect(targets()).toContain("wide"), { timeout: 2000 });
    expect(targets()).toContain("yolo11");
  });

  it("judges the release for the export's model while the recipe names none", async () => {
    resolver();
    baseline();
    const exported = await openExport();
    await userEvent.click(within(exported).getByTestId("export-target"));
    await userEvent.click(await screen.findByRole("option", { name: /Wide/ }));
    await userEvent.click(within(exported).getByTestId("recipe-new"));
    const dialog = await screen.findByTestId("recipe-dialog");
    await within(dialog).findByTestId("recipe-editor");
    expect(within(dialog).getByTestId("recipe-target").textContent?.trim()).toBe("Any model");

    await waitFor(() => expect(within(dialog).getByTestId("recipe-tally").textContent).toContain("For v1 · Wide"), { timeout: 2000 });
    expect(sent.filter((r) => pathOf(r).endsWith("/recipe-assessment")).every((r) => new URL(r.url).searchParams.get("target") === "wide")).toBe(true);
  });

  it("draws each parameter its version declares — a slider for a bounded number, a field for an open one, a switch for a flag — and hides an inert one", async () => {
    on("GET", /\/augmentation-operations$/, { status: 200, body: { items: CATALOG_V2, total: CATALOG_V2.length } });
    on("POST", /\/preprocessing-recipes$/, { status: 201, body: recipeRow("v2", PLAIN) });
    baseline();
    const dialog = await openNew();
    await userEvent.click(within(dialog).getByTestId("augment-brightness_contrast"));

    const params = await within(dialog).findByTestId("recipe-brightness_contrast-params");
    const gamma = within(params).getByRole("slider", { name: "Gamma" });
    expect(gamma.getAttribute("aria-valuemin")).toBe("0.5");
    expect(gamma.getAttribute("aria-valuemax")).toBe("2");
    expect(gamma.getAttribute("aria-valuenow")).toBe("1");
    expect(within(params).getByRole("switch", { name: "Per channel" }).getAttribute("aria-checked")).toBe("false");
    const offset = within(params).getByRole("textbox", { name: "Seed offset" });
    expect(offset).toHaveProperty("value", "0");
    expect(within(params).queryByText("Unused")).toBeNull();

    // Out of the declared range holds the save, and says the rule.
    await userEvent.clear(offset);
    await userEvent.type(offset, "-1");
    expect(within(dialog).getByTestId("recipe-problem").textContent).toBe("Seed offset is a whole number of at least 0.");
    expect(offset.getAttribute("aria-invalid")).toBe("true");
    expect(within(dialog).getByTestId("recipe-save")).toHaveProperty("disabled", true);
    await userEvent.clear(offset);
    await userEvent.type(offset, "2");
    await userEvent.click(within(params).getByRole("switch", { name: "Per channel" }));
    gamma.focus();
    await userEvent.keyboard("{ArrowRight}");

    const name = within(dialog).getByTestId("recipe-name");
    await userEvent.clear(name);
    await userEvent.type(name, "v2");
    await userEvent.click(within(dialog).getByTestId("recipe-save"));
    await within(dialog).findByTestId("recipe-saved");
    const step = (bodyOf(sent.find((r) => r.method === "POST" && pathOf(r).endsWith("/preprocessing-recipes")) as Request).spec as RecipeSpec).steps.find((one) => one.kind === "augment");
    expect(step).toEqual({ kind: "augment", op: "brightness_contrast", amount: 0.2, version: 2, params: { seed_offset: 2, per_channel: true, gamma: 1.1 } });
  });

  it("offers the spatial ops in their own words, and rotate's angle as a slider bounded by the catalog", async () => {
    const MAX_DEGREES: AugmentParameter = { name: "max_degrees", kind: "float", default: 15, minimum: 0.01, maximum: 45, exclusive_minimum: false, inert: false, description: "Each variant turns by up to this angle." };
    const spatial = [
      ...CATALOG,
      operation("vflip", { semantics: "mirrors" }),
      operation("rotate", { semantics: "reorients", loss: "lossy", parameters: [INERT_AMOUNT, MAX_DEGREES] }),
    ];
    on("GET", /\/augmentation-operations$/, { status: 200, body: { items: spatial, total: spatial.length } });
    on("POST", /\/preprocessing-recipes$/, { status: 201, body: recipeRow("tilted", PLAIN) });
    baseline();
    const dialog = await openNew();

    expect(rows(dialog)).toEqual(["augment-row-hflip", "augment-row-brightness_contrast", "augment-row-rot90", "augment-row-vflip", "augment-row-rotate"]);
    expect(dialog.querySelector("#augment-vflip-detail")?.textContent?.trim()).toBe("Mirrors top to bottom. Its labels are mirrored with it.");
    expect(dialog.querySelector("#augment-rotate-detail")?.textContent).toContain("Labels the frame's edge cuts are trimmed or dropped");
    await userEvent.click(within(dialog).getByRole("switch", { name: "Upside down" }));
    await userEvent.click(within(dialog).getByRole("switch", { name: "Tilt" }));

    const params = await within(dialog).findByTestId("recipe-rotate-params");
    const angle = within(params).getByRole("slider");
    expect(angle.getAttribute("aria-valuemax")).toBe("45");
    expect(angle.getAttribute("aria-valuenow")).toBe("15");
    angle.focus();
    await userEvent.keyboard("{ArrowRight}");

    const name = within(dialog).getByTestId("recipe-name");
    await userEvent.clear(name);
    await userEvent.type(name, "tilted");
    await userEvent.click(within(dialog).getByTestId("recipe-save"));
    await within(dialog).findByTestId("recipe-saved");
    const steps = (bodyOf(sent.find((r) => r.method === "POST" && pathOf(r).endsWith("/preprocessing-recipes")) as Request).spec as RecipeSpec).steps.filter((one) => one.kind === "augment");
    expect(steps.map((one) => (one.kind === "augment" ? one.op : null))).toEqual(["vflip", "rotate"]);
    const rotate = steps.find((one) => one.kind === "augment" && one.op === "rotate");
    expect(rotate?.kind === "augment" ? rotate.params?.max_degrees : undefined).toBeGreaterThan(15);
  });

  it("gives the photometric ops their own words and drawing, and says what recolouring and cutout do to labels", async () => {
    const more = [
      ...CATALOG,
      operation("grayscale", { family: "photometric", semantics: "recolors", parameters: [INERT_AMOUNT] }),
      operation("coarse_dropout", { family: "photometric", semantics: "occludes", loss: "lossy", geometries: ["bbox"], tasks: ["detect"], parameters: [INERT_AMOUNT] }),
      operation("gaussian_blur", { family: "photometric", parameters: [INERT_AMOUNT] }),
    ];
    on("GET", /\/augmentation-operations$/, { status: 200, body: { items: more, total: more.length } });
    baseline();
    const dialog = await openNew();

    expect(dialog.querySelector("#augment-grayscale-detail")?.textContent?.trim()).toBe(
      "Drops the colour. Its labels stay where they are, but a class defined by its colour, such as a traffic light's state, may not survive.",
    );
    expect(dialog.querySelector("#augment-coarse_dropout-detail")?.textContent).toContain("so the export asks first");
    expect(dialog.querySelector("#augment-gaussian_blur-detail")?.textContent).toContain("Small objects and text can become hard to see.");
    for (const op of ["grayscale", "coarse_dropout", "gaussian_blur"]) {
      expect(within(dialog).getByTestId(`augment-row-${op}`).querySelector(`svg[data-op="${op}"], svg.lucide`)).not.toBeNull();
    }
    expect(within(dialog).getByRole("switch", { name: "Cutout" })).toBeTruthy();
  });

  it("gives the spatial ops their own words and drawing, and says the export asks before a cut", async () => {
    const more = [
      ...CATALOG,
      operation("zoom", { family: "spatial", loss: "lossy", parameters: [INERT_AMOUNT] }),
      operation("random_crop", { family: "spatial", loss: "lossy", parameters: [INERT_AMOUNT] }),
    ];
    on("GET", /\/augmentation-operations$/, { status: 200, body: { items: more, total: more.length } });
    baseline();
    const dialog = await openNew();

    for (const op of ["zoom", "random_crop"]) {
      expect(dialog.querySelector(`#augment-${op}-detail`)?.textContent).toContain("so the export asks first");
      expect(within(dialog).getByTestId(`augment-row-${op}`).querySelector(`svg[data-op="${op}"], svg.lucide`)).not.toBeNull();
    }
    expect(dialog.querySelector("#augment-random_crop-detail")?.textContent).toContain("Image-level tags are refused");
    expect(within(dialog).getByRole("switch", { name: "Zoom" })).toBeTruthy();
    expect(within(dialog).getByRole("switch", { name: "Random crop" })).toBeTruthy();
  });

  it("opens a stored recipe's version and params as they are, saves nothing unchanged, and sends them back with an edit", async () => {
    const stored: RecipeSpec = {
      target: "yolo11",
      steps: [
        { kind: "augment", op: "rot90", amount: 0.35, version: 1, params: {} },
        { kind: "augment", op: "brightness_contrast", amount: 0.1, version: 2, params: { gamma: 1.5 } },
      ],
      variants_per_asset: 2,
      balance: null,
    };
    on("GET", /\/augmentation-operations$/, { status: 200, body: { items: CATALOG_V2, total: CATALOG_V2.length } });
    on("PUT", /\/preprocessing-recipes\/v2$/, { status: 200, body: recipeRow("v2", { ...stored, variants_per_asset: 3 }) });
    baseline([recipeRow("v2", stored)]);
    const dialog = await openStored("v2");

    const gamma = within(within(dialog).getByTestId("recipe-brightness_contrast-params")).getByRole("slider", { name: "Gamma" });
    expect(gamma.getAttribute("aria-valuenow")).toBe("1.5");
    expect(within(dialog).getByTestId("augment-brightness_contrast-amount-value").textContent).toBe("±10%");
    // Opened and untouched: nothing to save.
    expect(within(dialog).getByTestId("recipe-save")).toHaveProperty("disabled", true);

    await chooseVariants(dialog, 3);
    await userEvent.click(within(dialog).getByTestId("recipe-save"));
    await within(dialog).findByTestId("recipe-saved");
    expect(bodyOf(sent.find((r) => r.method === "PUT") as Request)).toEqual({ name: "v2", spec: { ...stored, variants_per_asset: 3 } });
  });

  it("says why the augmentations cannot be listed, and a stored recipe keeps the ones it has", async () => {
    on("GET", /\/augmentation-operations$/, { status: 503, body: { code: "WORKSPACE_BUSY", message: "Busy." } });
    on("PUT", /\/preprocessing-recipes\/yolo-640$/, { status: 200, body: recipeRow("yolo-640", { ...LETTERBOX, variants_per_asset: 3 }) });
    baseline([recipeRow("yolo-640", LETTERBOX)]);
    const dialog = await openStored("yolo-640");

    const said = within(dialog).getByTestId("recipe-operations-error").textContent ?? "";
    expect(said).toContain("busy");
    expect(said).not.toContain("WORKSPACE_BUSY");
    await chooseVariants(dialog, 3);
    await userEvent.click(within(dialog).getByTestId("recipe-save"));
    await within(dialog).findByTestId("recipe-saved");
    expect(bodyOf(sent.find((r) => r.method === "PUT") as Request)).toEqual({ name: "yolo-640", spec: { ...LETTERBOX, variants_per_asset: 3 } });
  });
});

/** The augment rows over a catalog handed in directly: what an op this build has no words for looks like. */
function Rows({ operations }: { readonly operations: readonly AugmentOperation[] }): JSX.Element {
  const flow = useRecipeFlow([], operations, null, undefined);
  return <AugmentFields flow={flow} verdicts={new Map()} />;
}

describe("an op this build has no words for", () => {
  const ELASTIC = operation("elastic" as AugmentOp, { family: "spatial", semantics: "reorients", parameters: [INERT_AMOUNT] });

  it("is named by its id and described by what the catalog declares", () => {
    expect(opWords("elastic", ELASTIC)).toEqual({ label: "elastic", title: "Moves pixels", body: "Its labels turn with it.", known: false });
    expect(opWords("hflip", CATALOG[0]).label).toBe("Flip");
  });

  it("says a mosaic moves its boxes rather than the sentence its declared semantics would give", () => {
    const mosaic = operation("mosaic", { semantics: "preserves", loss: "lossy", reads_donors: true, preview: false });
    const body = opWords("mosaic", mosaic).body;
    expect(body.startsWith("Its boxes move with the tile they land in. ")).toBe(true);
    expect(body).not.toContain("stay where they are");
  });

  it("warns that fog can make a weather or visibility tag untrue, and that the export asks first", () => {
    const fog = operation("fog", { family: "photometric", semantics: "obscures", parameters: [INERT_AMOUNT] });
    expect(opWords("fog", fog)).toEqual({
      label: "Fog",
      title: "Veils the picture in a light grey haze",
      body: "Its labels stay where they are, but a class naming the weather or visibility may not survive. Image-level tags are kept, but a haze can make a tag such as clear or sunny untrue, so the export asks first.",
      known: true,
    });
  });

  it("still gets a row and a switch that works, without a drawing it does not have", async () => {
    renderWithData(<Rows operations={[...CATALOG, ELASTIC]} />);
    const row = await screen.findByTestId("augment-row-elastic");
    expect(within(row).getByRole("switch", { name: "elastic" })).toHaveProperty("disabled", false);
    await userEvent.hover(within(row).getByTestId("augment-elastic-info"));
    const card = await screen.findByRole("tooltip");
    expect(card.textContent).toContain("Its labels turn with it.");
    expect(card.querySelector("svg[data-op]")).toBeNull();
    await userEvent.click(within(row).getByRole("switch", { name: "elastic" }));
    expect(within(row).getByRole("switch", { name: "elastic" }).getAttribute("aria-checked")).toBe("true");
  });
});

describe("editing a stored recipe", () => {
  it("replaces it with PUT at its current name, and the save waits for a change", async () => {
    baseline([recipeRow("yolo-640", LETTERBOX)]);
    on("PUT", /\/preprocessing-recipes\/yolo-640$/, { status: 200, body: recipeRow("yolo-640", { ...LETTERBOX, variants_per_asset: 3 }) });
    const dialog = await openStored("yolo-640");

    // Nothing changed yet, so Save changes has nothing to save.
    expect(within(dialog).getByTestId("recipe-save").textContent).toContain("Save changes");
    expect(within(dialog).getByTestId("recipe-save")).toHaveProperty("disabled", true);
    await chooseVariants(dialog, 3);
    expect(within(dialog).getByTestId("recipe-save")).toHaveProperty("disabled", false);
    await userEvent.click(within(dialog).getByTestId("recipe-save"));

    const replace = () => sent.find((r) => r.method === "PUT");
    await waitFor(() => expect(replace()).not.toBeUndefined());
    expect(pathOf(replace() as Request)).toMatch(/\/preprocessing-recipes\/yolo-640$/);
    expect(bodyOf(replace() as Request)).toEqual({ name: "yolo-640", spec: { ...LETTERBOX, variants_per_asset: 3 } });
    expect((await within(dialog).findByTestId("recipe-saved")).textContent).toContain("Changes to yolo-640 are saved");

    // Keep editing returns to the recipe as saved, with nothing unsaved.
    await userEvent.click(within(dialog).getByTestId("recipe-saved-again"));
    expect(within(dialog).getByTestId("recipe-save")).toHaveProperty("disabled", true);
  });

  it("asks before closing a changed recipe, and Discard closes without a request", async () => {
    baseline([recipeRow("yolo-640", LETTERBOX)]);
    const dialog = await openStored("yolo-640");
    const width = within(dialog).getByTestId("resize-width");
    await userEvent.clear(width);
    await userEvent.type(width, "320");

    await userEvent.keyboard("{Escape}");
    const ask = await screen.findByTestId("recipe-discard-dialog");
    expect(ask.textContent).toContain("Discard changes to yolo-640?");
    await userEvent.click(within(ask).getByTestId("recipe-discard-changes"));

    await waitFor(() => expect(screen.queryByTestId("recipe-dialog")).toBeNull());
    expect(sent.some((r) => r.method === "PUT")).toBe(false);
  });
});

describe("deleting a recipe", () => {
  it("asks first, sends DELETE at the recipe's name, and the export falls back to No recipe", async () => {
    const stored = [recipeRow("yolo-640", LETTERBOX), recipeRow("wide-720", { ...LETTERBOX, target: "wide" })];
    handlers.push((request) => {
      if (request.method !== "GET" || !pathOf(request).endsWith("/preprocessing-recipes")) return undefined;
      const items = sent.some((r) => r.method === "DELETE") ? stored.slice(1) : stored;
      return { status: 200, body: { items, total: items.length } };
    });
    baseline();
    on("DELETE", /\/preprocessing-recipes\/yolo-640$/, { status: 204 });
    const exported = await openExport();
    await chooseRecipe(exported, "yolo-640");

    await recipeAction(exported, "delete");
    const dialog = await screen.findByTestId("delete-recipe-dialog");
    expect(dialog.textContent).toContain("Delete yolo-640?");
    expect(sent.some((r) => r.method === "DELETE")).toBe(false);
    await userEvent.click(within(dialog).getByTestId("delete-recipe-submit"));

    const remove = () => sent.find((r) => r.method === "DELETE");
    await waitFor(() => expect(remove()).not.toBeUndefined());
    expect(pathOf(remove() as Request)).toMatch(/\/preprocessing-recipes\/yolo-640$/);
    await waitFor(() => expect(screen.queryByTestId("delete-recipe-dialog")).toBeNull());
    // The recipe the export was set to is gone, so it runs without one, and the select no longer offers it.
    await waitFor(() => expect(chosen(exported)).toBe("No recipe"));
    expect(within(exported).queryByTestId("recipe-actions")).toBeNull();
    await waitFor(async () => {
      await userEvent.keyboard("{Escape}");
      expect(await recipeOptions(exported)).toEqual(["recipe-row-~none", "recipe-row-wide-720"]);
    });
    await userEvent.keyboard("{Escape}");
  });

  it("renders a refused delete as prose in the dialog, never as its code", async () => {
    baseline([recipeRow("yolo-640", LETTERBOX)]);
    on("DELETE", /\/preprocessing-recipes\/yolo-640$/, {
      status: 404,
      body: { code: "PREPROCESSING_RECIPE_NOT_FOUND", message: "project 1111 has no recipe named 'yolo-640'" },
    });
    const exported = await openExport();
    await chooseRecipe(exported, "yolo-640");

    await recipeAction(exported, "delete");
    await userEvent.click(await screen.findByTestId("delete-recipe-submit"));

    const said = (await screen.findByTestId("delete-recipe-error")).textContent ?? "";
    expect(said).toContain("no longer on record");
    expect(said).not.toContain("PREPROCESSING_RECIPE_NOT_FOUND");
    expect(said).not.toContain("1111");
    expect(screen.getByTestId("delete-recipe-dialog")).toBeTruthy();
    // Refused, so the export keeps the choice it had.
    expect(chosen(exported)).toBe("yolo-640");
  });

  it("can be cancelled without a request", async () => {
    baseline([recipeRow("yolo-640", LETTERBOX)]);
    const exported = await openExport();
    await chooseRecipe(exported, "yolo-640");

    await recipeAction(exported, "delete");
    await userEvent.click(await screen.findByTestId("delete-recipe-cancel"));

    await waitFor(() => expect(screen.queryByTestId("delete-recipe-dialog")).toBeNull());
    expect(sent.some((r) => r.method === "DELETE")).toBe(false);
    expect(chosen(exported)).toBe("yolo-640");
  });
});

const PRESET: RecipePreset = {
  name: "detection",
  title: "Detection",
  description: "Flips and light colour changes for boxes.",
  tasks: ["detect"],
  kinds: ["bbox"],
  spec: {
    target: null,
    steps: [
      { kind: "augment", op: "hflip", amount: 0.2, version: 1, params: {} },
      { kind: "augment", op: "brightness_contrast", amount: 0.3, version: 1, params: {} },
    ],
    variants_per_asset: 3,
    balance: null,
  },
};

function stubPresets(): void {
  on("GET", /\/recipe-presets$/, { status: 200, body: { items: [PRESET], total: 1 } });
}

function stubSchemaVersions(): void {
  on("GET", /\/schema\/versions$/, {
    status: 200,
    body: {
      items: [
        {
          project_id: PROJECT,
          version: 1,
          classes: [
            { name: "car", geometries: ["bbox"], color: null, attributes: [] },
            { name: "lane", geometries: ["polygon"], color: null, attributes: [] },
          ],
        },
      ],
      total: 1,
    },
  });
}

const createdBodies = (): Record<string, unknown>[] => sent.filter((r) => r.method === "POST" && pathOf(r).endsWith("/preprocessing-recipes")).map(bodyOf);

describe("starting from a preset", () => {
  it("copies the preset's steps and variants into an editable draft, and saves that spec", async () => {
    baseline();
    stubPresets();
    on("POST", /\/preprocessing-recipes$/, { status: 201, body: recipeRow("detection-recipe", PRESET.spec) });
    const dialog = await openNew();
    await userEvent.click(await within(dialog).findByTestId("recipe-preset"));
    await userEvent.click(await screen.findByTestId("recipe-preset-detection"));

    expect(within(dialog).getByRole("switch", { name: "Flip" }).getAttribute("aria-checked")).toBe("true");
    expect(within(dialog).getByRole("switch", { name: "Brightness" }).getAttribute("aria-checked")).toBe("true");
    expect(variantsOf(dialog)).toBe("3");
    expect(within(dialog).getByTestId("recipe-preset-note").textContent).toContain("Started from Detection");

    await userEvent.clear(within(dialog).getByTestId("recipe-name"));
    await userEvent.type(within(dialog).getByTestId("recipe-name"), "detection-recipe");
    await userEvent.click(within(dialog).getByTestId("recipe-save"));
    await waitFor(() => expect(createdBodies()).toHaveLength(1));
    expect(createdBodies()[0]).toEqual({ name: "detection-recipe", spec: PRESET.spec });
  });

  it("applies nothing until one is chosen, and keeps the draft's resize", async () => {
    baseline();
    stubPresets();
    const dialog = await openNew();
    await chooseTarget(/YOLO11/);
    await within(dialog).findByTestId("recipe-preset");
    expect(within(dialog).getByRole("switch", { name: "Flip" }).getAttribute("aria-checked")).toBe("false");

    await userEvent.click(within(dialog).getByTestId("recipe-preset"));
    await userEvent.click(await screen.findByTestId("recipe-preset-detection"));
    expect(within(dialog).getByTestId("resize-letterbox").getAttribute("data-state")).toBe("on");
    expect(within(dialog).getByTestId("resize-width")).toHaveProperty("value", "640");
  });
});

describe("balancing", () => {
  it("is off by default and sends no balance", async () => {
    baseline();
    on("POST", /\/preprocessing-recipes$/, { status: 201, body: recipeRow("plain", PLAIN) });
    const dialog = await openNew();
    expect(within(dialog).getByTestId("recipe-balance-off").getAttribute("data-state")).toBe("on");
    await userEvent.clear(within(dialog).getByTestId("recipe-name"));
    await userEvent.type(within(dialog).getByTestId("recipe-name"), "plain");
    await userEvent.click(within(dialog).getByTestId("recipe-save"));
    await waitFor(() => expect(createdBodies()).toHaveLength(1));
    expect(createdBodies()[0]).toEqual({ name: "plain", spec: PLAIN });
  });

  it("sends class targets and a cap for the schema's classes, and holds the save without a target", async () => {
    baseline();
    stubSchemaVersions();
    on("POST", /\/preprocessing-recipes$/, { status: 201, body: recipeRow("balanced", PLAIN) });
    const dialog = await openNew();
    await userEvent.click(within(dialog).getByRole("switch", { name: "Flip" }));
    await userEvent.click(within(dialog).getByTestId("recipe-balance-class_target"));
    await userEvent.clear(within(dialog).getByTestId("recipe-name"));
    await userEvent.type(within(dialog).getByTestId("recipe-name"), "balanced");

    expect(await within(dialog).findByTestId("recipe-balance-target-lane")).not.toBeNull();
    expect(within(dialog).getByTestId("recipe-problem").textContent).toContain("target for at least one class");
    expect(within(dialog).getByTestId("recipe-save")).toHaveProperty("disabled", true);

    await userEvent.type(within(dialog).getByTestId("recipe-balance-target-lane"), "500");
    await userEvent.type(within(dialog).getByTestId("recipe-balance-max"), "40");
    await userEvent.click(within(dialog).getByTestId("recipe-save"));
    await waitFor(() => expect(createdBodies()).toHaveLength(1));
    expect(createdBodies()[0]).toMatchObject({
      spec: { balance: { policy: "class_target", targets: { lane: 500 }, max_variants: 40 }, variants_per_asset: 1 },
    });
  });

  it("reads a stored balance back into the editor", async () => {
    stubSchemaVersions();
    baseline([
      recipeRow("balanced", {
        ...LETTERBOX,
        balance: { policy: "class_target", targets: { lane: 500 }, max_variants: 40 },
      }),
    ]);
    const dialog = await openStored("balanced");
    expect(within(dialog).getByTestId("recipe-balance-class_target").getAttribute("data-state")).toBe("on");
    expect(await within(dialog).findByTestId("recipe-balance-target-lane")).toHaveProperty("value", "500");
    expect(within(dialog).getByTestId("recipe-balance-target-car")).toHaveProperty("value", "");
    expect(within(dialog).getByTestId("recipe-balance-max")).toHaveProperty("value", "40");
    expect(within(dialog).getByTestId("recipe-save")).toHaveProperty("disabled", true);
  });

  it("draftToSpec refuses uniform without an augmentation and sends uniform with no targets", () => {
    const base = draftFromSpec("b", { ...LETTERBOX, balance: { policy: "uniform", targets: {}, max_variants: null } });
    const outcome = draftToSpec(base);
    expect(outcome.kind === "spec" && outcome.spec.balance).toEqual({ policy: "uniform", targets: {}, max_variants: null });
    expect(draftToSpec({ ...base, augments: [], variants: "0" }).kind).toBe("problems");
  });
});

describe("the distribution a balance plans", () => {
  const SPLIT_RELEASE = { ...RELEASE_ROW, split: { train: 0.5, val: 0.25, test: 0.25, seed: 0, group_by: null, block_size: null } };
  const REPORT = {
    policy: "class_target",
    variants: 12,
    images: 8,
    classes: [
      { label_class: "car", before: 100, after: 100, target: null },
      { label_class: "lane", before: 20, after: 45, target: 60 },
      { label_class: "cone", before: 0, after: 0, target: 30 },
    ],
  };

  async function openWith(refused: boolean): Promise<HTMLElement> {
    on("GET", /\/releases$/, { status: 200, body: { items: [SPLIT_RELEASE], total: 1 } });
    on("GET", new RegExp(`/releases/${RELEASE}/assignment$`), { status: 200, body: { train: [ASSET_B], val: [ASSET_C], test: [ASSET_D] } });
    on("POST", /\/recipe-assessment$/, {
      status: 200,
      body: {
        release_id: RELEASE,
        target: "yolo11",
        format: "ultralytics",
        resolution: [],
        balance: REPORT,
        depth: null,
        counts: refused ? null : { source_files: 4, augmented_files: 12, train_images: 14, val_images: 1, test_images: 1, dropped_labels: 0, clipped_labels: 0, augment_dropped_labels: 0, augment_clipped_labels: 0, estimated_bytes: null },
        refusal: refused ? { code: "AUGMENTATION_INCOMPATIBLE", message: "Refused." } : null,
      },
    });
    baseline();
    const exported = await openExport();
    await userEvent.click(within(exported).getByTestId("recipe-new"));
    const dialog = await screen.findByTestId("recipe-dialog");
    await within(dialog).findByTestId("recipe-editor");
    await chooseTarget(/YOLO11/);
    return dialog;
  }

  it("lists each class before and after with its target, and marks the ones that cannot rise or fall short", async () => {
    const dialog = await openWith(false);
    const report = await within(dialog).findByTestId("recipe-balance-report", {}, { timeout: 2000 });
    expect(within(report).getByTestId("recipe-balance-summary").textContent).toBe("12 variants for 8 train images");
    const lane = within(report).getByTestId("recipe-balance-class-lane");
    expect(Array.from(lane.querySelectorAll("td")).map((cell) => cell.textContent)).toEqual(["lanebelow target", "20", "45", "60"]);
    expect(within(report).getByTestId("recipe-balance-note-cone").textContent).toBe("no train label to copy");
    expect(within(report).queryByTestId("recipe-balance-note-car")).toBeNull();
  });

  it("shows it for a refused recipe too", async () => {
    const dialog = await openWith(true);
    await within(dialog).findByTestId("recipe-tally-refused", {}, { timeout: 2000 });
    expect(within(dialog).getByTestId("recipe-balance-summary")).not.toBeNull();
  });
});

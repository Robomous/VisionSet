/**
 * The recipe editor's state, and the two directions between it and the wire.
 *
 * A draft holds every field as the person typed it — strings, not numbers — so
 * a half-typed width is a value the form can show rather than a `NaN` it has to
 * hide. `draftToSpec` is the one place the draft becomes a `RecipeSpecBody`, and
 * it refuses with the rule named rather than sending a body the server will
 * answer 422 to: the bounds it checks are the request body's own shape, which
 * is a different thing from the kernel's state gating that the `ui-capabilities`
 * skill keeps out of the client.
 *
 * `touched` records the fields a person has edited by hand. A target's hints
 * preselect the strategy and the size, and changing the target rewrites those
 * suggestions — but only where nobody has typed, so a size chosen on purpose
 * survives a change of model.
 */

import type { AugmentOperation, AugmentParameter, ExportTarget } from "./queries";
import type { components } from "../generated/api";

export type RecipeSpec = components["schemas"]["RecipeSpecBody"];
export type ResizeStepSpec = components["schemas"]["ResizeStepBody"];
export type AugmentStepSpec = components["schemas"]["AugmentStepBody"];
export type AugmentOp = components["schemas"]["AugmentOp"];
export type ResizeStrategy = components["schemas"]["ResizeStrategy"];

export type ClassBalance = components["schemas"]["ClassBalanceBody"];
export type BalanceChoice = "off" | ClassBalance["policy"];

export type ResizeChoice = ResizeStrategy | "none";

const RESIZE_STRATEGIES: readonly string[] = ["stretch", "letterbox", "fill", "center_crop"] satisfies readonly ResizeStrategy[];

/** A target's hint names its strategy as a plain string; this says whether this build knows it. */
function isResizeStrategy(value: string | null | undefined): value is ResizeStrategy {
  return value != null && RESIZE_STRATEGIES.includes(value);
}

/** The fits that leave part of the canvas to `pad_value`. */
function pads(strategy: ResizeChoice): boolean {
  return strategy === "letterbox" || strategy === "center_crop";
}
export type ResizeField = "strategy" | "width" | "height";

/** The parameter every augment step carries as its own field rather than in `params`. */
export const AMOUNT = "amount";

/** One augment step as typed: numbers as text, so a half-typed value is shown rather than hidden. */
export interface DraftAugment {
  readonly op: AugmentOp;
  readonly version: number;
  readonly amount: string;
  readonly params: Readonly<Record<string, string | boolean>>;
}

/** One entry per op, at its newest registered version, in the catalog's order. */
export function latestOperations(operations: readonly AugmentOperation[]): readonly AugmentOperation[] {
  const newest = new Map<string, AugmentOperation>();
  for (const one of operations) {
    const seen = newest.get(one.op);
    if (seen === undefined || one.version > seen.version) newest.set(one.op, one);
  }
  return [...newest.values()];
}

export function operationOf(operations: readonly AugmentOperation[], op: string, version: number): AugmentOperation | undefined {
  return operations.find((one) => one.op === op && one.version === version);
}

/**
 * The steps in the order a recipe may hold them: what reads the labels reads them
 * before any step moves them, so it comes first, and what hides part of the
 * picture is judged once, so it follows every step that can cut. What composes
 * other images comes before all of them: it tiles the images as the resize left them.
 */
export function inRecipeOrder<T extends { readonly op: string; readonly version: number }>(steps: readonly T[], operations: readonly AugmentOperation[]): T[] {
  const of = (step: T): AugmentOperation | undefined => operationOf(operations, step.op, step.version);
  const composes = (step: T): boolean => of(step)?.reads_donors === true;
  const reads = (step: T): boolean => of(step)?.reads_labels === true;
  const hides = (step: T): boolean => of(step)?.semantics === "occludes";
  const first = (step: T): boolean => composes(step) || reads(step);
  return [...steps.filter(composes), ...steps.filter(reads), ...steps.filter((step) => !first(step) && !hides(step)), ...steps.filter((step) => !first(step) && hides(step))];
}

/** A step switched on: the operation's version, its declared amount, and no params beyond their defaults. */
export function newAugment(operation: AugmentOperation): DraftAugment {
  const amount = operation.parameters.find((one) => one.name === AMOUNT)?.default;
  return { op: operation.op, version: operation.version, amount: String(typeof amount === "number" ? amount : 0.2), params: {} };
}

/** What a parameter holds in the draft: its typed value, or its declared default. */
export function paramValue(step: DraftAugment, parameter: AugmentParameter): string | boolean {
  if (parameter.name === AMOUNT) return step.amount;
  return step.params[parameter.name] ?? (typeof parameter.default === "boolean" ? parameter.default : String(parameter.default));
}

export const SIZE_MIN = 32;
export const SIZE_MAX = 8192;
export const PAD_MIN = 0;
export const PAD_MAX = 255;
export const VARIANTS_MAX = 8;

export interface RecipeDraft {
  readonly name: string;
  /** The chosen target's `name`; `""` while none is chosen. */
  readonly target: string;
  readonly strategy: ResizeChoice;
  readonly width: string;
  readonly height: string;
  readonly padValue: string;
  /** In the order they run. */
  readonly augments: readonly DraftAugment[];
  readonly variants: string;
  /** Off until the person turns it on: balancing is never automatic. */
  readonly balance: BalanceChoice;
  /** Class name to the target as typed; a blank entry names no target. */
  readonly balanceTargets: Readonly<Record<string, string>>;
  readonly maxVariants: string;
  readonly touched: readonly ResizeField[];
}

export const EMPTY_DRAFT: RecipeDraft = {
  name: "",
  target: "",
  strategy: "none",
  width: "",
  height: "",
  padValue: "114",
  augments: [],
  variants: "0",
  balance: "off",
  balanceTargets: {},
  maxVariants: "",
  touched: [],
};

/** The draft a stored recipe opens as. Every field counts as touched: it was chosen. */
export function draftFromSpec(name: string, spec: RecipeSpec): RecipeDraft {
  const resize = spec.steps.find((step): step is ResizeStepSpec => step.kind === "resize");
  const augments = spec.steps.filter((step): step is AugmentStepSpec => step.kind === "augment");
  return {
    name,
    target: spec.target ?? "",
    strategy: resize === undefined ? "none" : resize.strategy,
    width: resize === undefined ? "" : String(resize.width),
    height: resize === undefined ? "" : String(resize.height),
    padValue: String(resize?.pad_value ?? 114),
    augments: augments.map((step) => ({
      op: step.op,
      version: step.version,
      amount: String(step.amount),
      params: Object.fromEntries(Object.entries(step.params).map(([name, value]) => [name, typeof value === "boolean" ? value : String(value)])),
    })),
    variants: String(spec.variants_per_asset),
    balance: spec.balance == null ? "off" : spec.balance.policy,
    balanceTargets: Object.fromEntries(Object.entries(spec.balance?.targets ?? {}).map(([name, count]) => [name, String(count)])),
    maxVariants: spec.balance?.max_variants == null ? "" : String(spec.balance.max_variants),
    touched: ["strategy", "width", "height"],
  };
}

/**
 * The target's hints written into the fields nobody has touched.
 *
 * A target with no recommendation leaves the untouched fields as they are: a
 * hint that says nothing is not an instruction to clear what a previous target
 * suggested.
 */
export function applyTargetHints(draft: RecipeDraft, target: ExportTarget | undefined): RecipeDraft {
  if (target === undefined) return { ...draft, target: "" };
  const touched = new Set(draft.touched);
  const strategy = target.hints.recommended_strategy;
  const size = target.hints.recommended_size;
  return {
    ...draft,
    target: target.name,
    strategy:
      !touched.has("strategy") && isResizeStrategy(strategy) ? strategy : draft.strategy,
    width: !touched.has("width") && size != null ? String(size[0]) : draft.width,
    height: !touched.has("height") && size != null ? String(size[1]) : draft.height,
  };
}

/** Record a hand edit, so a later change of target leaves the field alone. */
export function touch(draft: RecipeDraft, field: ResizeField): RecipeDraft {
  return draft.touched.includes(field) ? draft : { ...draft, touched: [...draft.touched, field] };
}

function integer(text: string): number | null {
  if (!/^\d+$/.test(text.trim())) return null;
  return Number(text.trim());
}

export interface SpecProblem {
  readonly step: "resize" | "augment" | "balance";
  readonly text: string;
}

export type SpecOutcome =
  | { readonly kind: "spec"; readonly spec: RecipeSpec }
  | { readonly kind: "problems"; readonly problems: readonly SpecProblem[] };

/**
 * The draft as the wire takes it, or every reason it cannot be sent yet.
 *
 * The rules are the request body's own — `RecipeSpecBody`'s bounds and its
 * cross-field constraints, restated so the reason sits beside the field rather
 * than arriving as a 422 after the press — and each augment parameter's range
 * as `operations` (the catalog) declares it. Steps keep their order, version
 * and params, so a stored recipe opened and sent back unchanged is the same.
 */
export function draftToSpec(draft: RecipeDraft, operations: readonly AugmentOperation[] = []): SpecOutcome {
  const problems: SpecProblem[] = [];
  const steps: (ResizeStepSpec | AugmentStepSpec)[] = [];

  if (draft.strategy !== "none") {
    const width = integer(draft.width);
    const height = integer(draft.height);
    const pad = integer(draft.padValue);
    if (width === null || width < SIZE_MIN || width > SIZE_MAX) {
      problems.push({ step: "resize", text: `Width is a whole number from ${SIZE_MIN} to ${SIZE_MAX}.` });
    }
    if (height === null || height < SIZE_MIN || height > SIZE_MAX) {
      problems.push({ step: "resize", text: `Height is a whole number from ${SIZE_MIN} to ${SIZE_MAX}.` });
    }
    if (pads(draft.strategy) && (pad === null || pad < PAD_MIN || pad > PAD_MAX)) {
      problems.push({ step: "resize", text: `Pad value is a whole number from ${PAD_MIN} to ${PAD_MAX}.` });
    }
    if (width !== null && height !== null && pad !== null) {
      steps.push({
        kind: "resize",
        strategy: draft.strategy,
        width,
        height,
        pad_value: pads(draft.strategy) ? pad : 114,
      });
    }
  }

  const variants = integer(draft.variants);
  for (const step of draft.augments) {
    const problem = paramProblem(step, operationOf(operations, step.op, step.version));
    if (problem !== undefined) problems.push({ step: "augment", text: problem });
  }
  if (draft.augments.length > 0) {
    if (variants === null || variants < 1 || variants > VARIANTS_MAX) {
      problems.push({
        step: "augment",
        text: `Variants per image is a whole number from 1 to ${VARIANTS_MAX} while an augmentation is on.`,
      });
    }
  } else if (variants !== null && variants > 0) {
    problems.push({
      step: "augment",
      text: "Variants need at least one augmentation — tick one, or set the variants to 0.",
    });
  } else if (variants === null) {
    problems.push({ step: "augment", text: `Variants per image is a whole number from 0 to ${VARIANTS_MAX}.` });
  }
  const composing = draft.augments.find((step) => operationOf(operations, step.op, step.version)?.reads_donors === true);
  if (composing !== undefined) {
    const moving = draft.augments.find((step) => step !== composing && operationOf(operations, step.op, step.version)?.family === "spatial");
    if (moving !== undefined) {
      problems.push({
        step: "augment",
        text: `${OP_WORDS[composing.op] ?? composing.op} cannot share a recipe with ${OP_WORDS[moving.op] ?? moving.op}: after it only colour, tone, camera and dropout steps may run.`,
      });
    }
    if (draft.balance !== "off") {
      problems.push({ step: "balance", text: `Balancing cannot count ${OP_WORDS[composing.op] ?? composing.op} variants, which hold four images' labels; turn one off.` });
    }
  }
  const balance = balanceOf(draft, problems);
  for (const step of draft.augments) {
    steps.push({
      kind: "augment",
      op: step.op,
      amount: Number(step.amount.trim()),
      version: step.version,
      params: Object.fromEntries(Object.entries(step.params).map(([name, value]) => [name, typeof value === "boolean" ? value : Number(value.trim())])),
    });
  }

  if (problems.length > 0) return { kind: "problems", problems };
  return {
    kind: "spec",
    spec: {
      target: draft.target === "" ? null : draft.target,
      steps,
      variants_per_asset: draft.augments.length === 0 ? 0 : (variants ?? 0),
      balance,
    },
  };
}

/** The balance as the wire takes it, or `null` while it is off; a problem is added to `problems`. */
function balanceOf(draft: RecipeDraft, problems: SpecProblem[]): ClassBalance | null {
  if (draft.balance === "off") return null;
  const problem = (text: string): void => void problems.push({ step: "balance", text });
  if (draft.augments.length === 0) problem("Balancing needs at least one augmentation, so there are variants to plan.");
  const typed = draft.maxVariants.trim();
  const cap = typed === "" ? null : integer(typed);
  if (typed !== "" && (cap === null || cap < 1)) problem("Max variants is a whole number of at least 1, or empty for no cap.");
  const targets: Record<string, number> = {};
  if (draft.balance === "class_target") {
    for (const [name, text] of Object.entries(draft.balanceTargets)) {
      if (text.trim() === "") continue;
      const count = integer(text);
      if (count === null || count < 1) problem(`The target for ${name} is a whole number of at least 1, or empty for none.`);
      else targets[name] = count;
    }
    if (Object.keys(targets).length === 0 && !problems.some((one) => one.step === "balance" && one.text.startsWith("The target"))) {
      problem("Set a target for at least one class.");
    }
  }
  return { policy: draft.balance, targets, max_variants: cap };
}

/** `Amount`, from `amount`. */
export function paramLabel(name: string): string {
  const words = name.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/**
 * Why a step's typed parameters cannot be sent, against the bounds its
 * registered operation declares. An operation this build has no catalog entry
 * for is left to the server; an inert parameter is never shown, so never judged.
 */
function paramProblem(step: DraftAugment, operation: AugmentOperation | undefined): string | undefined {
  for (const parameter of operation?.parameters ?? []) {
    if (parameter.inert || parameter.kind === "bool") continue;
    const typed = paramValue(step, parameter);
    if (typeof typed === "boolean") continue;
    const value = Number(typed.trim());
    const whole = parameter.kind === "int";
    const fits =
      typed.trim() !== "" &&
      Number.isFinite(value) &&
      (!whole || Number.isInteger(value)) &&
      (parameter.minimum === null || (parameter.exclusive_minimum ? value > parameter.minimum : value >= parameter.minimum)) &&
      (parameter.maximum === null || value <= parameter.maximum);
    if (!fits) return `${paramLabel(parameter.name)} is ${boundsText(parameter)}.`;
  }
  return undefined;
}

function boundsText(parameter: AugmentParameter): string {
  const kind = parameter.kind === "int" ? "a whole number" : "a number";
  const { minimum, maximum } = parameter;
  if (minimum !== null && maximum !== null) {
    if (!parameter.exclusive_minimum) return `${kind} from ${minimum} to ${maximum}`;
    return `${parameter.kind === "int" ? "a whole number " : ""}above ${minimum} and at most ${maximum}`;
  }
  if (minimum !== null) return parameter.exclusive_minimum ? `${kind} above ${minimum}` : `${kind} of at least ${minimum}`;
  if (maximum !== null) return `${kind} of at most ${maximum}`;
  return kind;
}

const OP_WORDS: Partial<Record<AugmentOp, string>> = {
  hflip: "flip",
  brightness_contrast: "brightness/contrast",
  rot90: "rot90",
  vflip: "vflip",
  rotate: "rotate",
  hue_saturation: "hue/saturation",
  gamma: "gamma",
  grayscale: "grayscale",
  channel_shift: "channel shift",
  autocontrast: "autocontrast",
  gaussian_blur: "blur",
  motion_blur: "motion blur",
  noise: "noise",
  jpeg: "jpeg",
  downscale: "downscale",
  coarse_dropout: "dropout",
  shadow: "shadow",
  vignette: "vignette",
  translate: "translate",
  zoom: "zoom",
  shear: "shear",
  random_crop: "crop",
  random_resized_crop: "resized crop",
  object_safe_crop: "object-safe crop",
  mosaic: "mosaic",
  fog: "fog",
  perspective: "perspective",
  chromatic_aberration: "chromatic aberration",
};

/** A spec in one line: `letterbox 640×640 · flip, brightness/contrast · 2 variants`. */
export function describeRecipeSpec(spec: RecipeSpec): string {
  const parts: string[] = [];
  const resize = spec.steps.find((step): step is ResizeStepSpec => step.kind === "resize");
  if (resize !== undefined) parts.push(`${resize.strategy} ${resize.width}×${resize.height}`);
  const ops = spec.steps
    .filter((step): step is AugmentStepSpec => step.kind === "augment")
    .map((step) => OP_WORDS[step.op] ?? step.op);
  if (ops.length > 0) {
    parts.push(ops.join(", "));
    parts.push(`${spec.variants_per_asset} ${spec.variants_per_asset === 1 ? "variant" : "variants"}`);
  }
  if (ops.length > 0 && spec.balance != null) parts.push(spec.balance.policy === "uniform" ? "balanced" : "balanced to targets");
  return parts.length === 0 ? "No transform" : parts.join(" · ");
}

/** Whether two specs would be stored the same; `target` included, since it is stored. */
export function sameSpec(a: RecipeSpec, b: RecipeSpec): boolean {
  return canonicalSpec(a) === canonicalSpec(b);
}

/** A stable spelling of a spec, for a query key and for comparison. */
export function canonicalSpec(spec: RecipeSpec): string {
  return JSON.stringify({
    target: spec.target ?? null,
    variants_per_asset: spec.variants_per_asset,
    balance:
      spec.balance == null
        ? null
        : {
            policy: spec.balance.policy,
            targets: Object.fromEntries(Object.entries(spec.balance.targets).sort(([a], [b]) => a.localeCompare(b))),
            max_variants: spec.balance.max_variants ?? null,
          },
    steps: spec.steps.map((step) =>
      step.kind === "resize"
        ? { kind: "resize", strategy: step.strategy, width: step.width, height: step.height, pad_value: step.pad_value }
        : {
            kind: "augment",
            op: step.op,
            amount: step.amount,
            version: step.version,
            params: Object.fromEntries(Object.entries(step.params).sort(([a], [b]) => a.localeCompare(b))),
          },
    ),
  });
}

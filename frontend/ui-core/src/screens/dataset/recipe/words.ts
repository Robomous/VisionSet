/**
 * The recipe's words and the class every pressable shares: what each choice
 * is called and the line that says what it does. Only what a person needs to
 * decide.
 */

import { exportTargetMeta } from "../../../patterns/exportTargets";
import type { components } from "../../../generated/api";
import type { AugmentOperation, ExportTarget, StepCompatibility } from "../../queries";
import type { AugmentOp, ResizeChoice } from "../../recipeDraft";

type AugmentFamily = components["schemas"]["AugmentFamily"];
type SemanticEffect = components["schemas"]["SemanticEffect"];
type DepthRule = components["schemas"]["DepthRule"];
type ReasonCode = components["schemas"]["ReasonCode"];
import type { RecipeFlow } from "./flow";

/** Press feedback: a slight scale while held, none under reduced motion. */
export const PRESS = "transition-transform duration-150 ease-out active:scale-[0.97] motion-reduce:active:scale-100";

/** Strong ease-out: what every recipe transition answering a press uses. */
export const EASE_OUT = "ease-[cubic-bezier(0.23,1,0.32,1)]";

export const SIZES: readonly number[] = [320, 416, 640, 1024, 1280];

export const FITS: readonly { readonly value: ResizeChoice; readonly label: string; readonly detail: string }[] = [
  { value: "letterbox", label: "Letterbox", detail: "Keeps the shape and pads the rest." },
  { value: "stretch", label: "Stretch", detail: "Fills the frame and bends the shape. An export refuses it over rotated boxes." },
  { value: "fill", label: "Fill", detail: "Covers the frame and crops what spills over. Labels cut mostly away are dropped. An export refuses it over rotated boxes." },
  { value: "center_crop", label: "Crop", detail: "Cuts the middle out at its own size. Labels cut mostly away are dropped. An export refuses it over rotated boxes." },
  { value: "none", label: "Original", detail: "Keeps each image at its own size." },
];

/**
 * What each augmentation is called, and the answer in a few words. Only the
 * words: which ops exist, their versions, family, effect on labels and
 * parameters are the catalog's (`GET /augmentation-operations`), so an op this
 * build has no words for still gets a row, under its own id.
 */
/** `effect` replaces the sentence the op's declared semantics would give, for an op that sentence would misdescribe. */
const OP_COPY: Partial<
  Record<AugmentOp, { readonly label: string; readonly title: string; readonly body?: string; readonly effect?: string }>
> = {
  hflip: { label: "Flip", title: "Mirrors left to right" },
  brightness_contrast: { label: "Brightness", title: "Darker or lighter", body: "Each variant shifts brightness and contrast, by up to its amount." },
  rot90: { label: "Rotate", title: "Quarter turns" },
  vflip: { label: "Upside down", title: "Mirrors top to bottom" },
  rotate: {
    label: "Tilt",
    title: "Small turns",
    body: "Each variant turns by up to its angle. Labels the frame's edge cuts are trimmed or dropped, so the export asks first.",
  },
  hue_saturation: { label: "Colour shift", title: "Shifts hue and saturation" },
  gamma: { label: "Gamma", title: "Brightens or darkens the midtones" },
  grayscale: { label: "Grayscale", title: "Drops the colour" },
  channel_shift: { label: "Colour cast", title: "Shifts each colour channel" },
  autocontrast: { label: "Auto contrast", title: "Stretches the tones to fill the range" },
  gaussian_blur: { label: "Blur", title: "Softens the picture", body: "Small objects and text can become hard to see." },
  motion_blur: { label: "Motion blur", title: "Smears the picture along a line", body: "Small objects and text can become hard to see." },
  noise: { label: "Noise", title: "Adds grain", body: "Small objects and text can become hard to see." },
  jpeg: { label: "JPEG artifacts", title: "Recompresses at lower quality", body: "Small objects and text can become hard to see." },
  downscale: { label: "Low resolution", title: "Shrinks, then scales back up", body: "Small objects and text can become hard to see." },
  coarse_dropout: {
    label: "Cutout",
    title: "Hides rectangles of the picture",
    body: "Boxes more than half hidden are dropped from the variant, so the export asks first.",
  },
  shadow: { label: "Shadow", title: "Casts a soft shadow across the picture" },
  vignette: {
    label: "Vignette",
    title: "Darkens the picture toward its edges",
    body: "Each variant darkens by up to its strength, leaving the centre as it was.",
  },
  translate: {
    label: "Move",
    title: "Slides the picture sideways or up and down",
    body: "Each variant shifts by up to its share of the frame. Labels the frame's edge cuts are trimmed or dropped, so the export asks first.",
  },
  zoom: {
    label: "Zoom",
    title: "Zooms in or out about the centre",
    body: "Zooming in crops the edges. Labels the frame's edge cuts are trimmed or dropped, so the export asks first.",
  },
  shear: {
    label: "Shear",
    title: "Slants the picture along one axis",
    body: "Each variant slants by up to its angle. Labels the frame's edge cuts are trimmed or dropped, so the export asks first.",
  },
  random_crop: {
    label: "Random crop",
    title: "Keeps a random window of the picture",
    body: "Labels the window cuts are trimmed or dropped, so the export asks first. Image-level tags are refused, as a crop cannot say the tagged object is still in view.",
  },
  random_resized_crop: {
    label: "Resized crop",
    title: "Keeps a random window and scales it back up",
    body: "Labels the window cuts are trimmed or dropped, so the export asks first. Image-level tags are refused, as a crop cannot say the tagged object is still in view.",
  },
  object_safe_crop: {
    label: "Object-safe crop",
    title: "Keeps a window that holds at least one labelled object whole",
    body: "The window is placed from each image's own labels, so it runs before any step that moves them. Other labels it cuts are trimmed or dropped, so the export asks first. An image with no labels gets a centred window. Image-level tags are refused.",
  },
  mosaic: {
    label: "Mosaic",
    title: "Tiles the image with three others from the training split",
    effect: "Its boxes move with the tile they land in.",
    body: "Each variant is four training images in a 2×2 grid, so it needs at least four, and runs before any step that moves a label. Boxes under the share kept, or cut by their tile, are dropped or trimmed, so the export asks first. Only boxes, written as YOLO, COCO or VOC. The preview shows the original only.",
  },
  fog: {
    label: "Fog",
    title: "Veils the picture in a light grey haze",
    body: "Image-level tags are kept, but a haze can make a tag such as clear or sunny untrue, so the export asks first.",
  },
  perspective: {
    label: "Perspective",
    title: "Warps the picture as if seen from another angle",
    body: "Each variant moves every corner by up to its share of the short side. Labels the warp cuts are trimmed or dropped, so the export asks first. Boxes and rotated boxes are refused.",
  },
  chromatic_aberration: {
    label: "Colour fringing",
    title: "Pulls the red and blue channels slightly apart",
    body: "Each variant moves them by up to its share of the width, never more than 2 pixels. 3D labels are refused.",
  },
};

const FAMILY_WORDS: Record<AugmentFamily, string> = {
  spatial: "Moves pixels",
  photometric: "Changes pixel values only",
};

const SEMANTICS_WORDS: Record<SemanticEffect, string> = {
  preserves: "Its labels stay where they are.",
  mirrors: "Its labels are mirrored with it.",
  reorients: "Its labels turn with it.",
  recolors: "Its labels stay where they are, but a class defined by its colour, such as a traffic light's state, may not survive.",
  occludes: "Its labels stay where they are, but parts of the picture are hidden.",
  obscures: "Its labels stay where they are, but a class naming the weather or visibility may not survive.",
};

/** Only a rule that costs something is said: a map moved nearest-neighbour or left as it is loses nothing. */
const DEPTH_WORDS: Partial<Record<DepthRule, string>> = {
  dropped: "Its variants are written without a depth map; the originals keep theirs.",
};

export interface OpWords {
  readonly label: string;
  readonly title: string;
  readonly body: string;
  /** Whether this build has its own words and drawing for the op. */
  readonly known: boolean;
}

/** The row's words: this build's copy where it has some, the catalog's declaration otherwise. */
export function opWords(op: string, operation: AugmentOperation | undefined): OpWords {
  const copy = OP_COPY[op as AugmentOp];
  const effect = copy?.effect ?? (operation === undefined ? undefined : SEMANTICS_WORDS[operation.semantics]);
  const family = operation === undefined ? undefined : FAMILY_WORDS[operation.family];
  return {
    label: copy?.label ?? op,
    title: copy?.title ?? family ?? op,
    body: [effect, copy?.body, operation === undefined ? undefined : DEPTH_WORDS[operation.depth]].filter((one) => one !== undefined).join(" "),
    known: copy !== undefined,
  };
}

/** `Moves pixels · version 1`: what the catalog says the op is, under its words. */
export function opFacts(operation: AugmentOperation | undefined): string | undefined {
  if (operation === undefined) return undefined;
  return `${FAMILY_WORDS[operation.family]} · version ${operation.version}`;
}

/** How many classes a reason names before the rest become `+N more`. */
const CLASSES_SHOWN = 3;

interface ReasonGroup {
  readonly code: ReasonCode;
  readonly geometry: string | null;
  readonly modality: string | null;
  readonly classes: string[];
}

/** `polyline labels`, or `these labels` when the entry is about the step as a whole. */
function labels(group: ReasonGroup): string {
  return group.geometry === null ? "these labels" : `${group.geometry.replaceAll("_", " ")} labels`;
}

/** ` (class 'lane')`, ` (classes 'lane', 'kerb' +2 more)`, or nothing. */
function classList(group: ReasonGroup): string {
  if (group.classes.length === 0) return "";
  const named = group.classes.slice(0, CLASSES_SHOWN).map((one) => `'${one}'`).join(", ");
  const more = group.classes.length > CLASSES_SHOWN ? ` +${group.classes.length - CLASSES_SHOWN} more` : "";
  return ` (${group.classes.length === 1 ? "class" : "classes"} ${named}${more})`;
}

/**
 * One plain sentence per reason code the resolver gives. Presentation only:
 * which code applies is the resolver's answer, and a code this build has no
 * sentence for is said in the resolver's own words.
 */
const REASON_WORDS: Partial<Record<string, (group: ReasonGroup) => string>> = {
  geometry_unsupported: (group) => `Can't be used with ${labels(group)}${classList(group)}.`,
  task_unsupported: (group) => `Doesn't serve what this model trains from ${labels(group)}${classList(group)}.`,
  modality_unsupported: (group) => `Can't read ${group.modality === null ? "these" : group.modality.replaceAll("_", " ")} assets.`,
  driver_unavailable: () => "No driver on this server applies it.",
  semantics_unrepresentable: (group) => `This model's format can't express what it does to ${labels(group)}${classList(group)}.`,
  loss_requires_consent: (group) => `Loses ${labels(group)}${classList(group)}; the export asks first.`,
  requires_split: () => "Needs a release with a split: variants are written for the training split only.",
  unknown_combination: (group) => `Not known to work with ${labels(group)}${classList(group)}.`,
};

/**
 * The resolver's entries as sentences, each said once: entries with the same
 * reason over the same geometry become one line naming their classes.
 */
export function reasonLines(entries: readonly StepCompatibility[]): readonly string[] {
  const lines = new Map<string, ReasonGroup | string>();
  for (const entry of entries) {
    const known = entry.reasons.filter((code) => REASON_WORDS[code] !== undefined);
    // A code this build has no words for: the resolver's own sentence, whole, so nothing it said is lost.
    if (known.length < entry.reasons.length || entry.reasons.length === 0) {
      lines.set(`raw:${entry.message}`, entry.message);
      continue;
    }
    for (const code of known) {
      const key = `${code}|${entry.geometry ?? ""}|${entry.modality ?? ""}`;
      const group = lines.get(key);
      const classes = typeof group === "object" ? group.classes : [];
      if (entry.label_class !== null && !classes.includes(entry.label_class)) classes.push(entry.label_class);
      if (typeof group !== "object") lines.set(key, { code, geometry: entry.geometry, modality: entry.modality, classes });
    }
  }
  return [...lines.values()].map((line) => (typeof line === "string" ? line : (REASON_WORDS[line.code]?.(line) ?? "")));
}

/** `640`, or nothing while a size field holds no whole number. */
export function wholePx(value: string): number | undefined {
  return /^\d+$/.test(value) && Number(value) > 0 ? Number(value) : undefined;
}

export const SPLIT_NOTE = "Variants are written for the training split only, so the release needs a split.";

export function fitLabel(fit: ResizeChoice): string {
  return FITS.find((one) => one.value === fit)?.label ?? fit;
}

/**
 * `classify · detect · segment` — what the model takes, on one line. Its
 * family is the heading it sits under in the list, so not said again here.
 */
export function targetLine(target: ExportTarget | undefined): string {
  if (target === undefined) return "Any task, any exporter";
  return exportTargetMeta(target) ?? `Writes ${target.format}`;
}

/**
 * `Letterboxes to 640 on its own.` — the model's own fit and size, on one
 * line: what the resize was filled in from.
 */
export function hintLine(target: ExportTarget): string | undefined {
  const fit = target.hints.recommended_strategy as ResizeChoice | null | undefined;
  if (fit == null) return undefined;
  const size = target.hints.recommended_size;
  const at = size == null ? "" : `${size[0] === size[1] ? size[0] : `${size[0]} × ${size[1]}`}`;
  if (target.hints.trainer_resizes) {
    const verb = { letterbox: "Letterboxes", stretch: "Stretches", fill: "Fills", center_crop: "Crops", none: "Resizes" }[fit] ?? "Resizes";
    return `${verb}${at === "" ? "" : ` to ${at}`} on its own.`;
  }
  return `Trains with ${fitLabel(fit).toLowerCase()}${at === "" ? "" : ` at ${at}`}.`;
}

/** The size's problem, only while the recipe resizes at all. */
export function sizeProblem(flow: RecipeFlow): string | undefined {
  return flow.draft.strategy === "none" ? undefined : flow.problems.resize[0];
}

/** What holds the save: the first problem down the page. */
export function pageProblem(flow: RecipeFlow): string | undefined {
  return flow.problems.name ?? sizeProblem(flow) ?? flow.problems.augment[0] ?? flow.problems.balance[0];
}

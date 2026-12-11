/**
 * The pure half of per-object attributes: what a change does to an annotation, what a
 * row says about its values (as chips), and which required values are empty.
 *
 * Apart from `AttributeControls.tsx` so the components file exports components only,
 * and because the row reads the last two without rendering a single control.
 */

import { unreadableAttribute, type Annotation, type Attribute, type AttributeValue, type LabelClass } from "@visionset/annotator";

import { geometryLabel } from "../data/geometryCategory";

/** A change to one attribute: a value sets it, `null` removes the key. */
export type AttributeChange = (name: string, value: AttributeValue | null) => void;

/**
 * The annotation with one attribute set or removed — or the **same object** when the
 * change is no change, so a caller can skip the command: an identity command still
 * drops a staged preview, the panel's `remove` guard's reason.
 */
export function withAttribute(
  annotation: Annotation,
  name: string,
  value: AttributeValue | null,
): Annotation {
  const current = annotation.attributes[name];
  if (value === null ? current === undefined : current === value) return annotation;
  const attributes: Record<string, AttributeValue> = { ...annotation.attributes };
  if (value === null) delete attributes[name];
  else attributes[name] = value;
  return { ...annotation, attributes };
}

/**
 * One value a row says, as a whole chip: never cut inside, so a row wraps between values
 * instead of truncating one mid-word.
 */
export interface ValueChip {
  readonly key: string;
  /** Shown muted before the value, only where the value alone would not say what it is. */
  readonly name?: string;
  readonly text: string;
  /** The whole value, for the chip's tooltip when `text` was shortened. */
  readonly full?: string;
}

/** At most this many characters of a free-text value in a chip, cut at a word and never inside one. */
const CHIP_TEXT_MAX = 18;

/** A free-text value shortened at a word boundary, with an ellipsis when it was cut. */
export function chipText(text: string): string {
  if (text.length <= CHIP_TEXT_MAX) return text;
  const space = text.slice(0, CHIP_TEXT_MAX + 1).lastIndexOf(" ");
  const head = space > 0 ? text.slice(0, space) : (text.split(" ")[0] ?? text);
  return `${head}\u2026`;
}

/**
 * The values worth reading at a glance, in declared order, as chips: a select's value, a true
 * boolean's *name*, and a number's or a string's value with its name muted before it (a bare
 * "12.5" says nothing). A false boolean says nothing — "not occluded" is the unremarkable case
 * and would crowd out the remarkable ones — and neither does an absent key or an empty string.
 */
export function attributeChips(annotation: Annotation, declared: LabelClass | undefined): readonly ValueChip[] {
  const chips: ValueChip[] = [];
  const transcription = declared?.text?.transcription;
  const unreadable = unreadableAttribute(declared);
  for (const attribute of declared?.attributes ?? []) {
    const value = annotation.attributes[attribute.name];
    // An empty reading is an answer and an unreadable region is another: a row says both in words.
    if (attribute.name === transcription && value === "") {
      chips.push({ key: attribute.name, name: attribute.name, text: "empty" });
      continue;
    }
    if (attribute.name === unreadable) {
      if (value === false) chips.push({ key: attribute.name, text: "unreadable" });
      continue;
    }
    if (value === undefined || value === "") continue;
    if (attribute.kind === "boolean") {
      if (value === true) chips.push({ key: attribute.name, text: attribute.name });
    } else if (attribute.kind === "select") {
      chips.push({ key: attribute.name, text: String(value) });
    } else {
      const full = String(value);
      chips.push({ key: attribute.name, name: attribute.name, text: chipText(full), full });
    }
  }
  return chips;
}

/** A boolean in words: an off switch is an answer (*No*); an absent key is not one. */
export function booleanWord(value: AttributeValue | undefined): string {
  return value === undefined ? "Not set" : value === true ? "Yes" : "No";
}

/**
 * Whether a select reads whole as segments: at most three options, each short enough to
 * stand as a third of the form's control. Anything else is a dropdown, which has the room
 * for the longest option.
 */
export function segmentable(options: readonly string[]): boolean {
  return options.length <= 3 && options.every((option) => option.length <= 8);
}

/**
 * Required attributes this annotation carries no key for — the kernel's own reading of
 * "missing", so the dot and `MissingRequiredAttribute` agree. Information only.
 */
export function missingRequired(
  annotation: Annotation,
  declared: LabelClass | undefined,
): readonly Attribute[] {
  return (declared?.attributes ?? []).filter(
    (attribute) => attribute.required && !(attribute.name in annotation.attributes),
  );
}

/**
 * Everything a row says after its class name, as chips: the shape, where the class accepts
 * more than one and so the class alone does not tell two rows apart, then the values.
 */
export function rowChips(annotation: Annotation, declared: LabelClass | undefined): readonly ValueChip[] {
  const shape =
    declared !== undefined && declared.geometries.length > 1
      ? [{ key: "@shape", text: geometryLabel(annotation.geometry.type) } satisfies ValueChip]
      : [];
  return [...shape, ...attributeChips(annotation, declared)];
}

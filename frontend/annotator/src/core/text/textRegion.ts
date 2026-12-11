/**
 * What a text region says, read off its attributes through its class's text designation.
 *
 * The same rule as the kernel's `read_text_region`: a transcription is a string attribute, an
 * empty string is a reading, an absent key is no reading yet, and an unreadable region is one
 * whose boolean legibility attribute is `false` — never an empty transcription. A select
 * legibility names no option that means unreadable, so it is not interpreted.
 */

import type { Annotation, AttributeValue, LabelClass } from "../types";

export interface TextReading {
  /** `null`: not read yet. `""`: read, and says nothing. */
  readonly transcription: string | null;
  /** `false`: unreadable. `null`: nobody said, or the class cannot say. */
  readonly legible: boolean | null;
  readonly readingOrder: number | null;
}

type Carrier = Pick<Annotation, "attributes">;

export function readTextRegion(annotation: Carrier, labelClass: LabelClass | undefined): TextReading | null {
  const spec = labelClass?.text;
  if (spec === undefined || spec === null) return null;
  const transcription = annotation.attributes[spec.transcription];
  const legibility = spec.legibility == null ? undefined : annotation.attributes[spec.legibility];
  const order = spec.reading_order == null ? undefined : annotation.attributes[spec.reading_order];
  return {
    transcription: typeof transcription === "string" ? transcription : null,
    legible: typeof legibility === "boolean" ? legibility : null,
    readingOrder: typeof order === "number" ? order : null,
  };
}

export function isUnreadable(reading: TextReading): boolean {
  return reading.legible === false;
}

/** Whether the region still awaits a reading: unread, and not marked unreadable. */
export function needsTranscription(reading: TextReading): boolean {
  return reading.transcription === null && !isUnreadable(reading);
}

/** Whether `annotation` is a text region still awaiting a reading; `false` for any other class. */
export function awaitsTranscription(annotation: Carrier, labelClass: LabelClass | undefined): boolean {
  const reading = readTextRegion(annotation, labelClass);
  return reading !== null && needsTranscription(reading);
}

/** The attribute that is the unreadable switch: a designated boolean legibility attribute, else `null`. */
export function unreadableAttribute(labelClass: LabelClass | undefined): string | null {
  const name = labelClass?.text?.legibility;
  if (name === undefined || name === null) return null;
  return labelClass?.attributes.find((one) => one.name === name)?.kind === "boolean" ? name : null;
}

/** The value that marks a region unreadable (`true`) or legible (`false`) on its legibility attribute. */
export function legibilityValue(unreadable: boolean): AttributeValue {
  return !unreadable;
}

/**
 * The class picker's rows as menu data — the one derivation every anchor draws:
 * the panel row's menu, the canvas object bar's class button, and the **Class** submenu of a
 * shape's right-click menu. Why the rows are what they are (refused classes
 * stay, a digit is always claimed, the chip only where the key works) is
 * `ReassignMenu.tsx`'s header.
 */

import { hotkeyForClass } from "@visionset/annotator";
import { digitFromCode } from "@visionset/annotator/react";
import type { Annotation, AnnotationSchema, LabelClass } from "@visionset/annotator";
import type { KeyboardEvent } from "react";

import { formatGeometries } from "../data/geometryCategory";
import { classColor } from "../palette";
import type { MenuAction } from "../patterns/itemMenuModel";

/** The class a track keeps an object to, and the track's name where this page can name it. */
export interface ClassLock {
  readonly labelClass: string;
  readonly track: string | null;
}

export interface ReassignInput {
  readonly annotation: Annotation;
  /** The pinned schema — the document's own. */
  readonly schema: AnnotationSchema;
  readonly idPrefix: string;
  readonly lock?: ClassLock | undefined;
  readonly onReassign: (labelClass: string) => void;
  /** A hotkey is not an item press, so nothing closes the menu unless this does. */
  readonly onClose: () => void;
}

export interface ReassignChoices {
  readonly choices: readonly MenuAction[];
  /** For the surface the rows are drawn on: a class digit reassigns and closes. */
  readonly onKeyDown: (event: KeyboardEvent<HTMLDivElement>) => void;
}

export function reassignChoices({ annotation, schema, idPrefix, lock, onReassign, onClose }: ReassignInput): ReassignChoices {
  const geometry = annotation.geometry.type;

  // Membership, not equality: a class accepting boxes *and* polygons can take
  // either. A shape can only ever be reclassed to a class that accepts the shape
  // it already is; reassignment never converts one geometry into another.
  function refusal(declared: LabelClass): string | null {
    if (lock !== undefined && declared.name !== lock.labelClass) {
      return lock.track === null ? `on a track of “${lock.labelClass}”` : `on track ${lock.track}`;
    }
    // Named in full: the question somebody has is what this class *does* take.
    return declared.geometries.includes(geometry) ? null : `needs ${formatGeometries(declared.geometries)}`;
  }

  const choices = schema.classes.map((declared): MenuAction => {
    const hotkey = hotkeyForClass(schema, declared.name);
    return {
      kind: "action",
      id: declared.name,
      label: declared.name,
      // The schema's colour, and the same `classColor` the canvas draws the shape with.
      swatch: classColor(declared, declared.name),
      ...(hotkey === null ? {} : { shortcut: hotkey }),
      reason: refusal(declared),
      checked: declared.name === annotation.label_class,
      checkedLabel: "current class",
      testId: `${idPrefix}-${declared.name}`,
      onSelect: () => onReassign(declared.name),
    };
  });

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>): void {
    // A chord belongs to the engine's own table — `mod+z` while a menu is open is still undo.
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    const digit = digitFromCode(event.code) ?? event.key;
    const declared = schema.classes.find((candidate) => hotkeyForClass(schema, candidate.name) === digit);
    if (declared === undefined) return;
    // Claimed either way; `preventDefault` also stops Radix's typeahead.
    event.preventDefault();
    if (refusal(declared) !== null) return;
    onReassign(declared.name);
    onClose();
  }

  return { choices, onKeyDown };
}

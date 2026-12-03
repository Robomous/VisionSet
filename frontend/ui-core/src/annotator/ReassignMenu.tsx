/**
 * Reassigning an annotation's class: **one component, two anchors**.
 *
 * ## Why this file exists
 *
 * The picker is anchored to an object row in `AnnotatorPanel` and to the shape
 * itself on the canvas — the class button on its toolbar, and the **Class** submenu of the shape's
 * right-click menu — and the whole point is that it is the *same* picker. So the
 * part that decides anything lives in `reassignChoices.ts` and every mount draws
 * it: the class list, the legality rendering, the hotkey, and the call that
 * applies the change. The rows are the product's one menu-item spelling
 * (`patterns/ItemMenu.tsx`), so a refused class reads exactly like any other
 * withheld action.
 *
 * What is **not** here is the trigger or where the menu opens. Those are the only
 * two things that legitimately differ between a row in a list and a shape on a
 * stage, and keeping them out is what makes "no new rules" checkable rather than
 * aspirational: a second class-list derivation or a second `fits` predicate cannot
 * hide in a caller, because a caller has neither.
 *
 * ## The disabled items are the point
 *
 * A menu listing only the compatible classes answers "which class do you want"
 * while silently withholding the answer to "where is `lane`" — and `lane` is
 * missing for a reason the person can act on, which is to draw a polygon instead.
 * So the row is there, greyed, naming the geometry it needs. The rule itself is the
 * kernel's (`DisallowedGeometry`) and is matched per class against
 * `LabelClass.geometry`, never against the union across the schema, which would let
 * a polygon through under a bbox class.
 *
 * An object a track observes carries the track's class, so every other class is
 * refused the same way, naming the track (the kernel's `TRACK_CLASS_MISMATCH`).
 * Changing a whole track's class is a track operation, not a row's.
 *
 * ## A digit reassigns, and a digit for a class that does not fit does nothing
 *
 * The same numbering the canvas draws with — `hotkeyForClass`, so this menu and the
 * input layer cannot disagree about which number a class answers to — read through
 * `digitFromCode` for the reason `AnnotatorCanvas` reads it that way: the digit row
 * is a row of *positions*, and on AZERTY `1` arrives as `&`.
 *
 * The keystroke is claimed **whether or not the class fits**. A digit naming a
 * class this shape cannot become is still a digit this menu owns, and letting it
 * fall through would hand it to Radix's typeahead, which would move the highlight
 * to whichever class name happens to start with that character — a keystroke that
 * silently did something other than what it says on the row beside it.
 *
 * ## The hotkey is shown only where it works
 *
 * A disabled row drops its key chip and says its reason under the class name
 * instead. A key chip on a row that refuses the key is a lie, and the reason is
 * the actionable half — which is the same argument the disabled rows exist for.
 */

import type { Annotation, AnnotationSchema } from "@visionset/annotator";
import type { JSX } from "react";

import { DropdownMenuContent } from "@robomous/ui-core";
import { ItemMenuBody } from "../patterns/ItemMenu";
import { reassignChoices, type ClassLock } from "./reassignChoices";

export type { ClassLock } from "./reassignChoices";

export interface ReassignMenuProps {
  /** The object whose class is being changed. Its geometry decides what fits. */
  readonly annotation: Annotation;
  /**
   * The **pinned** schema, which is the document's own — every write here is
   * judged against the version the batch pinned at approval, never the project's
   * active one.
   */
  readonly schema: AnnotationSchema;
  /**
   * What each item's `data-testid` is built from, so the mounts address
   * distinctly. The panel numbers by row (`reclass-0-…`); the canvas has one
   * subject and says so (`canvas-reclass-…`).
   */
  readonly idPrefix: string;
  /**
   * Apply. Every mount routes this to `replaceAnnotationCommand`, so a
   * reassignment lands in the history and undo takes it back like anything else.
   */
  readonly onReassign: (labelClass: string) => void;
  /**
   * Close, for the one path Radix does not close by itself: a hotkey is not an
   * item selection, so nothing dismisses the menu unless this is called.
   */
  readonly onClose: () => void;
  readonly align?: "start" | "center" | "end";
  /** Which side of its trigger it opens on; the canvas's bar opens it away from the shape. */
  readonly side?: "top" | "bottom";
  /** The track that observes this object, if one does: only its class is offered. */
  readonly lock?: ClassLock | undefined;
  /** Where the focus goes as the menu closes — the canvas's bar hands it back to the stage. */
  readonly onCloseAutoFocus?: (event: Event) => void;
}

export function ReassignMenu({ annotation, schema, idPrefix, onReassign, onClose, align = "end", side, lock, onCloseAutoFocus }: ReassignMenuProps): JSX.Element {
  const { choices, onKeyDown } = reassignChoices({ annotation, schema, idPrefix, lock, onReassign, onClose });
  return (
    <DropdownMenuContent
      align={align}
      {...(side === undefined ? {} : { side })}
      className="min-w-52 max-w-64"
      onKeyDown={onKeyDown}
      {...(onCloseAutoFocus === undefined ? {} : { onCloseAutoFocus })}
    >
      <ItemMenuBody as="dropdown" groups={[choices]} />
    </DropdownMenuContent>
  );
}

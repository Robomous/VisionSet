/**
 * A right-click on a shape: its menu, opened at the pointer.
 *
 * The product's one item-menu spelling (`patterns/ItemMenu.tsx`), holding only
 * what this page can already do to one annotation — no new verbs:
 *
 * | entry | the same as | offered when |
 * | --- | --- | --- |
 * | **Class ▸** | the class picker (`reassignChoices`), the object bar's class button and the panel row | the frame is writable |
 * | **Copy** | `mod+c` — the annotator's clipboard, never the system's | always (reading is allowed) |
 * | **Hide** | the eye on the shape's panel row | always (a view, not a write) |
 * | **Delete** | `Delete`, and the panel row's ✕ | the frame is writable |
 *
 * A write that the frame does not permit is **absent**, not disabled, the rule
 * the object bar (`CanvasObjectBar`) already follows: read-only is a mode the page
 * states once, where the person can see it, and a menu full of greyed verbs
 * would only repeat it.
 *
 * Hide has no Show beside it: a hidden shape is out of the hit test
 * (`visibility.ts`), so it can never be right-clicked; the panel's eye brings
 * it back.
 *
 * The canvas reports the hit and the pointer (`onAnnotationMenu`); this opens
 * a controlled dropdown on a zero-size anchor there, because a Radix context
 * menu only opens from its own trigger's event, and the canvas — which decides
 * whether anything was hit — owns that event.
 */

import {
  copiedEntries,
  reassignedAnnotation,
  removeAnnotationsCommand,
  replaceAnnotationCommand,
  type AnnotatorStore,
  type Clipboard,
} from "@visionset/annotator";
import { useAnnotatorSnapshot } from "@visionset/annotator/react";
import { Copy, EyeOff, Tag, Trash2 } from "lucide-react";
import type { JSX } from "react";

import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@robomous/ui-core";
import { ItemMenuBody } from "../patterns/ItemMenu";
import type { MenuGroups } from "../patterns/itemMenuModel";
import { modKey } from "./modKey";
import { reassignChoices, type ClassLock } from "./reassignChoices";

/** Which shape a right-click landed on, and where. */
export interface ShapeMenuRequest {
  readonly annotationId: string;
  readonly clientX: number;
  readonly clientY: number;
}

export interface CanvasShapeMenuProps {
  readonly store: AnnotatorStore;
  readonly request: ShapeMenuRequest | null;
  readonly onClose: () => void;
  /** No writes: Class and Delete are absent. */
  readonly readOnly: boolean;
  readonly clipboard: Clipboard;
  readonly onHide: (annotationId: string) => void;
  /** Focus back on the stage once the menu is gone, so the keys keep working. */
  readonly onReturnFocus: () => void;
  readonly classLocks?: ReadonlyMap<string, ClassLock>;
}

export function CanvasShapeMenu({
  store,
  request,
  onClose,
  readOnly,
  clipboard,
  onHide,
  onReturnFocus,
  classLocks,
}: CanvasShapeMenuProps): JSX.Element | null {
  const snapshot = useAnnotatorSnapshot(store);
  // Looked up live: a shape deleted or undone away while its menu is open
  // takes the menu with it.
  const subject = request === null ? undefined : snapshot.document.annotations.get(request.annotationId);
  if (request === null || subject === undefined) return null;

  const classes = reassignChoices({
    annotation: subject,
    schema: snapshot.document.schema,
    idPrefix: "shape-menu-class",
    lock: classLocks?.get(subject.id),
    onClose,
    onReassign: (labelClass) => {
      // Same class is the identity, and an identity command would still drop a
      // staged preview — the class picker's guard.
      if (labelClass === subject.label_class) return;
      store.execute(replaceAnnotationCommand(reassignedAnnotation(store.document, subject, labelClass)));
    },
  });

  const groups: MenuGroups = [
    [
      !readOnly && {
        kind: "sub",
        id: "class",
        label: "Class",
        icon: Tag,
        entries: classes.choices,
        onKeyDown: classes.onKeyDown,
        testId: "shape-menu-class",
      },
    ],
    [
      {
        kind: "action",
        id: "copy",
        label: "Copy",
        icon: Copy,
        shortcut: modKey() === "⌘" ? "⌘C" : "Ctrl+C",
        testId: "shape-menu-copy",
        onSelect: () => clipboard.write(copiedEntries([subject])),
      },
      { kind: "action", id: "hide", label: "Hide", icon: EyeOff, testId: "shape-menu-hide", onSelect: () => onHide(subject.id) },
    ],
    [
      !readOnly && {
        kind: "action",
        id: "delete",
        label: "Delete",
        icon: Trash2,
        shortcut: "Del",
        destructive: true,
        testId: "shape-menu-delete",
        onSelect: () => {
          if (store.document.annotations.has(subject.id)) store.execute(removeAnnotationsCommand([subject.id]));
        },
      },
    ],
  ];

  return (
    <DropdownMenu open modal={false} onOpenChange={(open) => !open && onClose()}>
      <DropdownMenuTrigger asChild>
        <span
          aria-hidden="true"
          tabIndex={-1}
          className="pointer-events-none fixed size-0"
          style={{ left: request.clientX, top: request.clientY }}
        />
      </DropdownMenuTrigger>
      <DropdownMenuContent
        align="start"
        side="bottom"
        sideOffset={2}
        className="min-w-52 max-w-72"
        data-testid="shape-menu"
        aria-label={`${subject.label_class} actions`}
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          onReturnFocus();
        }}
      >
        <ItemMenuBody as="dropdown" groups={groups} />
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

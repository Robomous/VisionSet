/**
 * One object's attributes, as a form anchored to its row and open to the *left* of the panel.
 *
 * ## Why beside the panel and not under the row
 *
 * The panel is 256px. Under a row, a select's longest option, a switch and its words and a
 * label column do not fit, so every field was squeezed. Beside the panel the form is 344px —
 * a 6.5rem label column and a control wide enough for the whole option — and nothing in the
 * list moves when it opens. The cost is one press (the row's edit button) and a strip of the
 * picture covered while it is open. It never covers the panel: its right edge is the panel's
 * left edge, and the row it is about is the height it opens at.
 *
 * ## A non-modal dialog
 *
 * It is a Radix popover that never dismisses on an outside press or on focus leaving: the
 * canvas stays live under it, because choosing a value and drawing are one working session.
 * It closes on Escape and on its ×; the panel closes it when its object is deselected or
 * can no longer be edited, and moves it to another row when that row is selected.
 *
 * Focus follows the WAI-ARIA pattern for a non-modal dialog: pressing the edit button
 * moves focus to the first control, and closing from inside returns it to that button. A
 * form that merely followed the selection did not ask for the keyboard and does not take it.
 *
 * Escape closes it from anywhere in it *except* from a field with a draft, where the field
 * reverts first (see `AttributeControls`); a select's open menu is the topmost layer and
 * takes its own Escape.
 */

import { awaitsTranscription, classNamed, selectOnly, type Annotation, type AnnotationDocument, type AnnotatorStore, type LabelClass, type Selection } from "@visionset/annotator";
import { X } from "lucide-react";
import { useImperativeHandle, useRef, useState, type JSX, type RefObject } from "react";

import { Button, Popover, PopoverAnchor, PopoverContent } from "@robomous/ui-core";
import { AttributeControls, NeedsValueDot } from "./AttributeControls";
import { missingRequired, type AttributeChange } from "./attributes";

export interface AttributesFormProps {
  readonly annotation: Annotation;
  readonly declared: LabelClass;
  /** The object's one-based number, as the list says it. */
  readonly number: number;
  readonly swatch: string;
  /** The panel's column: the form opens against its left edge, at the height of the object's row. */
  readonly panel: RefObject<HTMLElement | null>;
  /** Absent in read-only: the controls render disabled and a line says why. */
  readonly onChange?: AttributeChange;
  /** Whether opening takes the keyboard — only a press on the edit button does. */
  readonly takeFocus: boolean;
  /** `fromInside` when the focus was in the form, so the row's edit button can have it back. */
  readonly onClose: (fromInside: boolean) => void;
}

/** What a person can act on first in the form. */
const FIRST_CONTROL =
  "input:not(:disabled), textarea:not(:disabled), [role='combobox']:not(:disabled), [role='switch']:not(:disabled), [role='radio']:not(:disabled)";

/**
 * The popper's anchor: the panel's left edge, at the object's row's height. Measured whenever
 * the popper asks, so a scrolled list or a resized window moves the form with its row; the
 * objects scroller is its context, which is what makes the popper listen to that scroll.
 */
function rowAnchor(panel: RefObject<HTMLElement | null>, annotationId: string): { getBoundingClientRect(): DOMRect; readonly contextElement: Element | undefined } {
  return {
    get contextElement() {
      return panel.current?.querySelector('[data-testid="objects-scroller"]') ?? panel.current ?? undefined;
    },
    getBoundingClientRect() {
      const column = panel.current;
      const row = Array.from(column?.querySelectorAll<HTMLElement>("[data-annotation-id]") ?? []).find((one) => one.dataset["annotationId"] === annotationId);
      const edge = (column?.closest("aside") ?? column)?.getBoundingClientRect();
      const box = row?.getBoundingClientRect();
      return new DOMRect(edge?.left ?? 0, box?.top ?? 0, 0, box?.height ?? 0);
    },
  };
}

export function AttributesForm({ annotation, declared, number, swatch, panel, onChange, takeFocus, onClose }: AttributesFormProps): JSX.Element {
  const content = useRef<HTMLDivElement | null>(null);
  const missing = missingRequired(annotation, declared);
  const unread = awaitsTranscription(annotation, declared);
  const [anchor] = useState(() => ({ current: rowAnchor(panel, annotation.id) }));

  function close(): void {
    onClose(content.current?.contains(document.activeElement) === true);
  }

  return (
    <Popover open onOpenChange={(open) => !open && close()}>
      <PopoverAnchor virtualRef={anchor} />
      <PopoverContent
        ref={content}
        side="left"
        align="start"
        sideOffset={8}
        collisionPadding={8}
        aria-label={`Attributes of object ${number}`}
        data-testid="object-attributes-form"
        onOpenAutoFocus={(event) => {
          event.preventDefault();
          if (!takeFocus) return;
          (content.current?.querySelector<HTMLElement>(FIRST_CONTROL) ?? content.current)?.focus({ preventScroll: true });
        }}
        // Radix would hand the focus to a trigger it does not have; the panel decides.
        onCloseAutoFocus={(event) => event.preventDefault()}
        // Non-modal: neither a press nor the focus going elsewhere dismisses it.
        onInteractOutside={(event) => event.preventDefault()}
        onEscapeKeyDown={(event) => {
          // A field with a draft reverts on this Escape; the form stays.
          if (event.target instanceof HTMLElement && event.target.dataset["draft"] === "true") event.preventDefault();
        }}
        tabIndex={-1}
        className="w-[344px] gap-0 rounded-xl p-0 motion-reduce:animate-none"
      >
        <div className="flex h-11 shrink-0 items-center gap-2 border-b border-border pr-1.5 pl-3">
          <span aria-hidden="true" className="size-2.5 shrink-0 rounded-sm" style={{ background: swatch }} />
          <span className="min-w-0 truncate text-sm font-medium">{annotation.label_class}</span>
          <span className="font-mono text-[11px] text-muted-foreground tabular-nums">{number}</span>
          <span className="ml-auto" />
          {unread && (
            <span className="flex items-center gap-1.5 text-xs text-muted-foreground" data-testid="object-attributes-unread">
              <NeedsValueDot names={["transcription"]} />
              Not read yet
            </span>
          )}
          {missing.length > 0 && (
            <span className="flex items-center gap-1.5 text-xs text-muted-foreground tabular-nums" data-testid="object-attributes-needed">
              <NeedsValueDot names={missing.map((one) => one.name)} />
              {missing.length} needed
            </span>
          )}
          <Button type="button" variant="ghost" size="icon-sm" aria-label="Close attributes" data-testid="object-attributes-close" onClick={close} className="active:scale-[0.97]">
            <X className="size-3.5" aria-hidden="true" />
          </Button>
        </div>
        <div className="max-h-[min(var(--radix-popover-content-available-height),32rem)] overflow-y-auto p-3">
          <AttributeControls
            annotation={annotation}
            declared={declared}
            idPrefix={`object-attributes-${number - 1}`}
            {...(onChange === undefined ? {} : { onChange })}
          />
          {onChange === undefined && (
            <p className="mt-3 text-xs text-muted-foreground" data-testid="object-attributes-read-only">
              Read-only: these values can be read here, not changed.
            </p>
          )}
        </div>
      </PopoverContent>
    </Popover>
  );
}

/** A listed object: the annotation and its position in the draw order, which is its number less one. */
interface ListedObject {
  readonly annotation: Annotation;
  readonly index: number;
}

/** What the canvas's object bar can ask of the panel: open an object's attributes form. */
export interface AttributesHandle {
  /** The row's edit button, pressed from elsewhere: opens the object's form, or puts it away. */
  readonly edit: (annotationId: string) => void;
}

export interface AttributesFormState {
  /** The object the form is open for, and whether opening took the keyboard; null while shut. */
  readonly form: { readonly id: string; readonly focus: boolean } | null;
  /** The form's object after the selection has had its say — what the panel actually shows. */
  readonly formId: string | null;
  readonly formRow: ListedObject | undefined;
  readonly formDeclared: LabelClass | undefined;
  /** The row's edit button: opens its form — selecting the row first — or, pressed again, puts it away. */
  readonly edit: (annotation: Annotation) => void;
  /** Closing from inside the form gives the keyboard back to the button that opened it. */
  readonly close: (fromInside: boolean) => void;
}

/** Whether this object is a listed row whose class declares something to set. */
function canEdit(document: AnnotationDocument, rows: readonly ListedObject[], id: string): boolean {
  const annotation = rows.find((row) => row.annotation.id === id)?.annotation;
  return annotation !== undefined && (classNamed(document, annotation.label_class)?.attributes.length ?? 0) > 0;
}

/** Where the form is after the selection moved: on its object while that is selected, else on the one selected object, else nowhere. */
function followSelection(id: string, selection: Selection, editable: (id: string) => boolean): string | null {
  if (selection.has(id) && editable(id)) return id;
  const only = selection.size === 1 ? ([...selection][0] ?? null) : null;
  return only !== null && editable(only) ? only : null;
}

/**
 * The attributes form's state, held by the panel: which object it is about.
 *
 * It follows the selection rather than pinning it: another object selected moves it there,
 * and it closes with nothing selected or when its object has nothing to edit. The object must
 * also be a listed row, so a filter that hides it closes the form instead of anchoring it to
 * nothing. `focus` is whether opening took the keyboard. `handle` is the form's other door —
 * the canvas's object bar presses the same edit button through it.
 */
export function useAttributesForm(
  store: AnnotatorStore,
  snapshot: { readonly document: AnnotationDocument; readonly selection: Selection },
  rows: readonly ListedObject[],
  column: RefObject<HTMLElement | null>,
  handle?: RefObject<AttributesHandle | null>,
): AttributesFormState {
  const [form, setForm] = useState<{ readonly id: string; readonly focus: boolean } | null>(null);
  const { selection } = snapshot;

  const formId = form === null ? null : followSelection(form.id, selection, (id) => canEdit(snapshot.document, rows, id));
  // Adjusted while rendering, not in an effect: the form is derived from the selection, and
  // a frame of it pointing at a row that is gone would be wrong for one paint.
  if (form !== null && formId !== form.id) setForm(formId === null ? null : { id: formId, focus: false });
  const formRow = formId === null ? undefined : rows.find((row) => row.annotation.id === formId);
  const formDeclared = formRow === undefined ? undefined : classNamed(snapshot.document, formRow.annotation.label_class);

  function edit(annotation: Annotation): void {
    if (form?.id === annotation.id) {
      setForm(null);
      return;
    }
    if (!selection.has(annotation.id)) store.select(selectOnly(annotation.id));
    setForm({ id: annotation.id, focus: true });
  }

  function close(fromInside: boolean): void {
    const id = form?.id;
    setForm(null);
    if (!fromInside || id === undefined) return;
    const row = Array.from(column.current?.querySelectorAll<HTMLElement>("[data-annotation-id]") ?? []).find((one) => one.dataset["annotationId"] === id);
    row?.querySelector<HTMLElement>("[data-testid^='object-attributes-']")?.focus({ preventScroll: true });
  }

  useImperativeHandle(handle, () => ({
    edit: (annotationId: string) => {
      const annotation = store.document.annotations.get(annotationId);
      if (annotation !== undefined) edit(annotation);
    },
  }));

  return { form, formId, formRow, formDeclared, edit, close };
}

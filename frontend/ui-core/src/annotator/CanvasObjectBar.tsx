/**
 * The selected object's toolbar, riding the shape: its class, its attributes,
 * hiding it and deleting it — each the same path the panel's row and the
 * keyboard already take, reached without leaving the picture.
 *
 * | button | the same as | offered when |
 * | --- | --- | --- |
 * | **Class** (swatch ⌄) | `ReassignMenu` — the panel row's picker and the right-click menu's Class | the frame is writable |
 * | **Attributes** | the panel row's edit button: the same `AttributesForm`, beside the panel | the class declares any |
 * | **Hide / Show** | the eye on the panel row | always (a view, not a write) |
 * | **Delete** | `Delete`, and the panel row's ✕ | the frame is writable |
 *
 * A write the frame does not permit is **absent**, not disabled, and a lock says
 * the object can be looked at here and not changed — read-only is a mode the
 * page states once, where the person can see it (`ui-capabilities`). Nothing
 * here decides legality: `readOnly` is the page's reading of the wire's
 * `annotate`, handed down.
 *
 * ## The subject is a single selection, and that is a rule rather than a shortcut
 *
 * The bar acts on one annotation. With two selected there is no honest subject
 * to anchor to and no honest thing to change, and a bar that silently acted on
 * the first of them would be the quiet kind of wrong. A classification tag is
 * excluded for the other half of the same reason: nothing is drawn for it, so
 * no position on the stage means it. It stays reachable from its panel row.
 *
 * ## `openFor` is an id, not a boolean
 *
 * If the class menu's open state were a boolean, deleting the selected shape
 * while the menu was open — or selecting a different one from the panel — would
 * leave it open over a subject that had changed underneath it. An id is false by
 * construction the moment the subject is not the one that was opened.
 *
 * ## It enters once per subject
 *
 * The bar pops in (140ms, `vs-pop`) when a shape is selected, keyed on its id —
 * so panning, zooming or a shape moving under it re-places it without replaying
 * the entrance — and it steps aside for the length of a drag, since it would
 * otherwise sit where the shape *was* while the shape is being put somewhere
 * else.
 */

import {
  reassignedAnnotation,
  removeAnnotationsCommand,
  replaceAnnotationCommand,
  selectedAnnotations,
  type Annotation,
  type AnnotatorStore,
  type Viewport,
} from "@visionset/annotator";
import { classColor, placedTags, useAnnotatorSnapshot } from "@visionset/annotator/react";
import { ChevronDown, Eye, EyeOff, Lock, SlidersHorizontal, Trash2 } from "lucide-react";
import type { JSX } from "react";
import { imageToScreen } from "@visionset/annotator";

import { DropdownMenu, DropdownMenuTrigger, Tooltip, TooltipContent, TooltipTrigger } from "@robomous/ui-core";
import { BarButton, BarDivider, BarShell } from "./CanvasBar";
import { barCeiling, barWidth, objectBarParts, placeBar, placeObjectBar, screenExtent, type StageRect } from "./canvasBarLayout";
import { useStageSize } from "./useStageSize";
import { ReassignMenu, type ClassLock } from "./ReassignMenu";

export interface CanvasObjectBarProps {
  readonly store: AnnotatorStore;
  /**
   * The stage's transform, reported by `AnnotatorCanvas`. Null until the first
   * fit lands, which is the one moment there is no honest place to put a bar.
   */
  readonly view: Viewport | null;
  /** Which annotation's class menu is open, if any. See the note above on why an id. */
  readonly openFor: string | null;
  readonly onOpenChange: (annotationId: string | null) => void;
  readonly readOnly?: boolean;
  readonly hiddenIds: ReadonlySet<string>;
  readonly onToggleHidden: (annotationId: string) => void;
  /** Open the object's attributes form, as its row's edit button does. Absent offers no button. */
  readonly onEditAttributes?: (annotation: Annotation) => void;
  /** For each object a track observes, by its id in the document: the class it keeps. */
  readonly classLocks?: ReadonlyMap<string, ClassLock>;
  /** A gesture is in flight: the bar steps aside until it ends. */
  readonly gesturing?: boolean;
  /** Whether a queue bar holds the stage's top row, which this bar never rises into. */
  readonly queue?: boolean;
  /** Focus back on the stage once a menu closes, so the keys keep working. */
  readonly onReturnFocus?: () => void;
}

export function CanvasObjectBar(props: CanvasObjectBarProps): JSX.Element | null {
  const { store, view, readOnly = false, onEditAttributes, gesturing = false, queue = false } = props;
  const snapshot = useAnnotatorSnapshot(store);
  const stage = useStageSize();

  const selected = selectedAnnotations(snapshot.document, snapshot.selection);
  const subject = selected.length === 1 ? selected[0] : undefined;
  const extent = subject === undefined || view === null ? null : screenExtent(subject.geometry, view);
  if (subject === undefined || extent === null || gesturing) return null;

  const declared = snapshot.document.schema.classes.find((one) => one.name === subject.label_class);
  const attributes = onEditAttributes !== undefined && (declared?.attributes.length ?? 0) > 0;
  const width = barWidth(objectBarParts(readOnly, attributes));
  const place = stage.size === null ? placeBar(extent, width, barCeiling(queue)) : placeClear(props, subject.id, extent, width, stage.size);

  return (
    <>
      {/* Fills the stage, so the bar can be kept inside it and off every chip. */}
      <div ref={stage.ref} aria-hidden="true" className="pointer-events-none absolute inset-0" />
      <BarShell
        key={subject.id}
        label={`Object: ${subject.label_class}`}
        testId="canvas-object-bar"
        left={place.left}
        top={place.top}
        side={place.side}
        width={width}
        pop
      >
        <ObjectBarActions
          {...props}
          subject={subject}
          color={classColor(declared, subject.label_class)}
          attributes={attributes}
          // Away from the shape, so the menu never covers what it is changing.
          menuSide={place.side === "above" ? "top" : "bottom"}
        />
      </BarShell>
    </>
  );
}

/** The bar's buttons: the class (or the lock), the attributes, hide and delete. */
function ObjectBarActions(
  props: CanvasObjectBarProps & {
    readonly subject: Annotation;
    readonly color: string;
    readonly attributes: boolean;
    readonly menuSide: "top" | "bottom";
  },
): JSX.Element {
  const { store, readOnly = false, hiddenIds, onToggleHidden, onEditAttributes, subject, attributes } = props;
  const hidden = hiddenIds.has(subject.id);
  return (
    <>
      {readOnly ? <ReadOnlyMark /> : <ClassButton {...props} />}
      {attributes && (
        <BarButton
          label="Attributes"
          aria-haspopup="dialog"
          data-testid="canvas-attributes"
          onClick={() => onEditAttributes?.(subject)}
        >
          <SlidersHorizontal aria-hidden="true" />
        </BarButton>
      )}
      <BarDivider />
      <BarButton
        label={hidden ? "Show" : "Hide"}
        aria-pressed={hidden}
        data-testid="canvas-hide"
        onClick={() => onToggleHidden(subject.id)}
      >
        {hidden ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}
      </BarButton>
      {!readOnly && <DeleteButton store={store} subject={subject} />}
    </>
  );
}

/**
 * The bar clear of every drawn chip and leader — the subject's own wherever it
 * climbed — from the same pure layout the tag layer draws (`placedTags`).
 */
function placeClear(
  props: CanvasObjectBarProps,
  subjectId: string,
  extent: StageRect,
  width: number,
  stage: { readonly width: number; readonly height: number },
): { readonly left: string; readonly top: string; readonly side: "above" | "below" | "right" | "left" } {
  const { store, view, hiddenIds, queue = false } = props;
  if (view === null) return placeBar(extent, width, barCeiling(queue));
  const [frameX, frameY] = imageToScreen(view, [0, 0]);
  const own: StageRect[] = [];
  const others: StageRect[] = [];
  for (const tag of placedTags({ document: store.document, selection: store.selection, hiddenIds }, view.zoom)) {
    const rects = [tag.chip, tag.leader].map((rect) => ({ x: frameX + rect.x, y: frameY + rect.y, width: rect.w, height: rect.h }));
    (tag.id === subjectId ? own : others).push(...rects);
  }
  const place = placeObjectBar({ extent, width, ceiling: barCeiling(queue), stage, own, others });
  return { left: `${place.left}px`, top: `${place.top}px`, side: place.side };
}

/** The class swatch, opening the same reassign rows the panel row and the right-click menu do. */
function ClassButton({
  store,
  subject,
  color,
  openFor,
  onOpenChange,
  classLocks,
  onReturnFocus,
  menuSide,
}: CanvasObjectBarProps & {
  readonly subject: Annotation;
  readonly color: string;
  readonly menuSide: "top" | "bottom";
}): JSX.Element {
  return (
    <DropdownMenu open={openFor === subject.id} onOpenChange={(next) => onOpenChange(next ? subject.id : null)}>
      <DropdownMenuTrigger asChild>
        <BarButton label={`Change class: ${subject.label_class}`} data-testid="canvas-reclass" className="w-10 gap-1 px-1.5">
          <span aria-hidden="true" className="size-3 shrink-0 rounded-[3px]" style={{ background: color }} />
          <ChevronDown aria-hidden="true" className="size-3 text-muted-foreground" />
        </BarButton>
      </DropdownMenuTrigger>
      <ReassignMenu
        annotation={subject}
        schema={store.document.schema}
        idPrefix="canvas-reclass"
        align="start"
        side={menuSide}
        lock={classLocks?.get(subject.id)}
        onClose={() => onOpenChange(null)}
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          onReturnFocus?.();
        }}
        onReassign={(labelClass) => {
          // Same class is the identity, and an identity command still goes
          // through `store.execute`, which drops a staged preview — the panel's
          // guard, one anchor over.
          if (labelClass === subject.label_class) return;
          store.execute(replaceAnnotationCommand(reassignedAnnotation(store.document, subject, labelClass)));
        }}
      />
    </DropdownMenu>
  );
}

/** Delete, as the `Delete` key and the panel row's ✕ do it: one command, one undo. */
function DeleteButton({ store, subject }: { readonly store: AnnotatorStore; readonly subject: Annotation }): JSX.Element {
  return (
    <BarButton
      label="Delete"
      shortcut="Del"
      tone="danger"
      data-testid="canvas-delete"
      onClick={() => {
        // The panel's guard: an identity command still drops a staged preview.
        if (!store.document.annotations.has(subject.id)) return;
        store.execute(removeAnnotationsCommand([subject.id]));
      }}
    >
      <Trash2 aria-hidden="true" />
    </BarButton>
  );
}

/** The lock a read-only object's bar carries where its writes would be. */
function ReadOnlyMark(): JSX.Element {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span
          role="img"
          aria-label="Read-only"
          tabIndex={0}
          data-testid="canvas-read-only"
          className="grid size-7 shrink-0 place-items-center rounded-[6px] text-muted-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring/30"
        >
          <Lock className="size-4" aria-hidden="true" />
        </span>
      </TooltipTrigger>
      <TooltipContent side="bottom">Read-only — this object can be looked at here, not changed</TooltipContent>
    </Tooltip>
  );
}

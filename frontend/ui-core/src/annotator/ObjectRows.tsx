/**
 * The Annotations region's rows — **calm rows**: one quiet line per object, the
 * detail on demand.
 *
 * ## The line
 *
 * At rest a row is 28px: its number, an 8px dot in the class's colour, the class,
 * its values as **one muted line** (truncated; the whole line is the row's title),
 * and **one** status glyph. The glyph shows what most needs attention — a required
 * value still missing, then hidden, then a model's work, then a track — and its
 * tooltip and accessible name say every one of them; a small corner dot says there
 * is more than the glyph shows. Absence is the human case: a person's complete,
 * visible, untracked box carries no glyph at all.
 *
 * Colour is the class's dot and nothing else — no class-coloured text, no
 * saturated chip. The warning colour is the missing-value dot alone.
 *
 * ## Actions without reflow
 *
 * Attributes, hide and ⋯ fade in (150ms) over the end of the line on hover, on
 * focus inside the row and on the selected row, on a ground that fades in from the
 * left so the words under them dissolve rather than clip. They are laid over the
 * line, never laid out in it, so nothing moves. The ⋯ holds the rest — class ▸
 * (the same `reassignChoices` the canvas uses, digits included), the object's
 * track, how a model made it, hide, delete — and a right-click on the row opens the same menu.
 *
 * ## The selected row
 *
 * Gets the tint, keeps its actions, and opens a second line (200ms, `grid-rows`
 * so it can be caught mid-way) with its values as quiet chips and each missing
 * value as an outlined chip with the warning dot. Display only: values change in
 * the attributes form, from the row's edit action, Enter on the selected row, or
 * the canvas bar. How a model made the label is not here: the sparkles, a button,
 * open it beside the panel (`ModelDetails`), so selecting a label moves nothing for it.
 *
 * ## One surface, siblings above it
 *
 * An invisible button fills the row and selects it. The few controls of the row's
 * own sit above it as siblings — a button cannot hold a button — so a press on
 * them never also selects, without a propagation rule anyone has to remember.
 */

import { awaitsTranscription, type Annotation, type AnnotationSchema, type InferenceProvenance, type LabelClass, type ScanAnnotation } from "@visionset/annotator";
import { Eye, EyeOff, MoreHorizontal, Route, SlidersHorizontal, Sparkles, TextCursorInput, Trash2 } from "lucide-react";
import { useEffect, useRef, useState, type JSX, type KeyboardEvent, type MouseEvent, type ReactNode, type RefObject } from "react";

import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger, Tooltip, TooltipContent, TooltipTrigger, cn } from "@robomous/ui-core";
import { ItemMenuBody } from "../patterns/ItemMenu";
import { classColor } from "../palette";
import type { MenuGroups } from "../patterns/itemMenuModel";
import { missingRequired, rowChips, type ValueChip } from "./attributes";
import { TracksIcon } from "./GeometryIcon";
import { keepCanvasFocus } from "./keepCanvasFocus";
import { ModelDetails } from "./ModelDetails";
import { marksOf, objectMenuGroups, recordLines, valueWords, type Mark, type RecordLine, type TrackMark } from "./objectRowModel";
import type { ClassLock } from "./reassignChoices";
import { revealInScroller } from "./revealInScroller";
import { ValueChips } from "./ValueChips";

function MarkGlyph({ kind }: { readonly kind: Mark["kind"] }): JSX.Element {
  switch (kind) {
    case "missing":
      return <span className="size-1.5 rounded-full bg-warning" />;
    case "transcribe":
      return <TextCursorInput className="size-3" />;
    case "hidden":
      return <EyeOff className="size-3" />;
    case "model":
      return <Sparkles className="size-3" />;
    case "track":
      return <TracksIcon size={12} />;
  }
}

/** The model mark as a button: what it opens is the row's, since the row's menu opens it too. */
interface DetailsTrigger {
  readonly trigger: RefObject<HTMLButtonElement | null>;
  readonly open: boolean;
  readonly onToggle: () => void;
}

/**
 * The one status glyph, in a 16px slot that is always there. The glyph is the most
 * urgent mark; the name and the tooltip say them all. When that mark is the track,
 * the glyph is a button opening the track in the Tracks region, as the row's track
 * badge was; when it is the model, a button opening how the model made the label.
 */
export function StatusMark({ index, marks, track, details }: { readonly index: number; readonly marks: readonly Mark[]; readonly track?: TrackMark | undefined; readonly details?: DetailsTrigger | undefined }): JSX.Element {
  const first = marks[0];
  if (first === undefined) return <span className="size-4 shrink-0" aria-hidden="true" />;
  const label = marks.map((one) => one.words).join(". ");
  const glyph = (
    <>
      <MarkGlyph kind={first.kind} />
      {marks.length > 1 && <span aria-hidden="true" className="absolute top-0 right-0 size-1 rounded-full bg-muted-foreground/60" />}
    </>
  );
  const common = {
    "data-testid": `object-${first.kind}-${index}`,
    "data-marks": marks.map((one) => one.kind).join(" "),
    "aria-label": label,
  };
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        {first.kind === "track" && track !== undefined ? (
          <button
            type="button"
            {...common}
            onMouseDown={keepCanvasFocus}
            onClick={track.onShow}
            className="pointer-events-auto relative grid size-4 shrink-0 place-items-center rounded-[4px] text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/40"
          >
            {glyph}
          </button>
        ) : first.kind === "model" && details !== undefined ? (
          <button
            ref={details.trigger}
            type="button"
            {...common}
            aria-haspopup="dialog"
            aria-expanded={details.open}
            onMouseDown={keepCanvasFocus}
            onClick={details.onToggle}
            // The press reaches 24px; the slot stays 16px.
            className="pointer-events-auto relative grid size-4 shrink-0 place-items-center rounded-[4px] text-muted-foreground outline-none after:absolute after:-inset-1 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/40 aria-expanded:text-foreground"
          >
            {glyph}
          </button>
        ) : (
          <span role="img" {...common} className="pointer-events-auto relative grid size-4 shrink-0 place-items-center text-muted-foreground">
            {glyph}
          </span>
        )}
      </TooltipTrigger>
      {details?.open !== true && (
        <TooltipContent side="left" collisionPadding={8} className="max-w-64">
          {marks.map((one) => (
            <span key={one.kind} className="block [overflow-wrap:anywhere]">
              {one.words}
            </span>
          ))}
        </TooltipContent>
      )}
    </Tooltip>
  );
}

/** The row: a container that carries the row's state, and keeps the selected one in view. */
export function RowShell({
  index,
  annotationId,
  selected,
  hidden,
  readOnly = false,
  children,
}: {
  readonly index: number;
  readonly annotationId?: string;
  readonly selected: boolean;
  readonly hidden: boolean;
  readonly readOnly?: boolean;
  readonly children: ReactNode;
}): JSX.Element {
  const row = useRef<HTMLLIElement | null>(null);
  // Selection is one state, reflected everywhere: a shape picked on the canvas brings
  // its row into view, within the list's own scroller and nowhere else; a visible
  // row stays exactly where it is. DOM focus does not move — the canvas reads its
  // chords off its own root.
  useEffect(() => {
    if (selected && row.current !== null) revealInScroller(row.current);
  }, [selected]);
  return (
    <li
      ref={row}
      data-testid={`object-row-${index}`}
      data-annotation-id={annotationId}
      data-selected={selected ? "true" : "false"}
      data-hidden={hidden ? "true" : "false"}
      {...(readOnly ? { "data-read-only": "true" } : {})}
      className={cn(
        // Selection is a tint, never a border.
        "group/row relative flex flex-col rounded-md transition-[background-color] duration-100 ease-out motion-reduce:transition-none",
        selected ? "bg-foreground/[0.05]" : "hover:bg-foreground/[0.025]",
      )}
    >
      {children}
    </li>
  );
}

/** The invisible button filling the row: a press selects; Enter on the selected row opens its attributes. */
export function SelectSurface({
  index,
  label,
  title,
  onSelect,
  onEnterSelected,
  onMenu,
}: {
  readonly index: number;
  readonly label: string;
  readonly title?: string | undefined;
  readonly onSelect: () => void;
  /** Enter on the row that is already selected; absent when there is nothing to open. */
  readonly onEnterSelected?: (() => void) | undefined;
  /** A right-click: select, and open the row's menu. */
  readonly onMenu?: (() => void) | undefined;
}): JSX.Element {
  return (
    <button
      type="button"
      data-testid={`object-select-${index}`}
      data-row-select=""
      aria-label={label}
      title={title === "" ? undefined : title}
      onMouseDown={keepCanvasFocus}
      onClick={onSelect}
      onKeyDown={(event: KeyboardEvent<HTMLButtonElement>) => {
        if (event.key !== "Enter" || onEnterSelected === undefined) return;
        event.preventDefault();
        onEnterSelected();
      }}
      onContextMenu={(event: MouseEvent<HTMLButtonElement>) => {
        if (onMenu === undefined) return;
        event.preventDefault();
        onMenu();
      }}
      className="absolute inset-0 rounded-[inherit] outline-none focus-visible:ring-2 focus-visible:ring-ring/40"
    />
  );
}

/** Number, dot, class, the values in one muted line, and the status slot. */
export function RowLine({
  number,
  color,
  labelClass,
  words,
  wordsTestId,
  selected,
  hidden,
  status,
  interactive = false,
  spoken = false,
  classTestId,
}: {
  readonly number: number;
  readonly color: string;
  readonly labelClass: string;
  readonly words: ReactNode;
  readonly wordsTestId?: string;
  readonly selected: boolean;
  readonly hidden: boolean;
  readonly status: ReactNode;
  /** A row with no select surface takes its own pointer (its tooltips are on it). */
  readonly interactive?: boolean;
  /** Say the number in the row's text too — for a row with no select surface to name it. */
  readonly spoken?: boolean;
  readonly classTestId?: string;
}): JSX.Element {
  return (
    <div className={cn("relative flex h-7 min-w-0 items-center gap-2 pr-1.5 pl-1", !interactive && "pointer-events-none", hidden && "[&>[data-dim]]:opacity-45")}>
      <span data-dim="" aria-hidden="true" className="w-5 shrink-0 text-right font-mono text-[11px] tabular-nums text-muted-foreground">
        {number}
      </span>
      {/* The schema's colour, which no utility can name — the one sanctioned inline colour. */}
      <span data-dim="" aria-hidden="true" className="size-2 shrink-0 rounded-full" style={{ background: color }} />
      <span data-dim="" data-testid={classTestId} className={cn("max-w-[48%] shrink-0 truncate text-[13px]", selected ? "font-medium text-foreground" : "text-foreground/90")}>
        {spoken && <span className="sr-only">{number}. </span>}
        {labelClass}
      </span>
      <span data-dim="" data-testid={wordsTestId} className="min-w-0 flex-1 truncate text-xs text-muted-foreground">
        {words}
      </span>
      {status}
    </div>
  );
}

const ACTION =
  "relative grid size-6 shrink-0 place-items-center rounded-[5px] text-muted-foreground outline-none transition-[background-color,color,scale] duration-100 ease-out hover:bg-foreground/[0.06] hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/40 active:scale-[0.96] motion-reduce:transition-none";

/**
 * The row's own controls, floated over the end of its line just before its status
 * mark: revealed on hover, on focus inside the row and on the selected row, and
 * never laid out — so nothing in the line moves. Always shown where there is no
 * hover to reveal them.
 */
export function FloatingActions({ selected, pinned = false, children }: { readonly selected: boolean; readonly pinned?: boolean; readonly children: ReactNode }): JSX.Element {
  const shown = selected || pinned;
  return (
    <span
      className={cn(
        // Ending before the status slot (the line's 6px inset, the 16px mark, its 8px gap),
        // never over it: the mark is a control too — a track's opens its track.
        "absolute top-0.5 right-[1.875rem] flex items-center gap-0.5 rounded-md bg-card pl-4 [mask-image:linear-gradient(to_right,transparent,black_14px)]",
        "before:pointer-events-none before:absolute before:inset-0 before:rounded-md before:content-['']",
        selected ? "before:bg-foreground/[0.05]" : "before:bg-foreground/[0.025]",
        "transition-opacity duration-150 ease-out motion-reduce:transition-none",
        shown
          ? "opacity-100"
          : // Hidden by opacity alone, never by `pointer-events`: a pointer reaches the
            // end of the row only by hovering it, which reveals them first, and a hit
            // test taken before the hover (assistive tools, automation) must still
            // land on the control rather than on the row's select surface under it.
            "opacity-0 group-focus-within/row:opacity-100 group-hover/row:opacity-100 [@media(hover:none)]:opacity-100",
      )}
    >
      {children}
    </span>
  );
}

export function ActionButton({
  label,
  tooltip,
  testId,
  onPress,
  children,
  ...aria
}: {
  /** The accessible name, which says which object. */
  readonly label: string;
  /** What the tooltip says — the verb alone, since the row says which object. */
  readonly tooltip: string;
  readonly testId: string;
  readonly onPress: () => void;
  readonly children: ReactNode;
  readonly "aria-haspopup"?: "dialog";
  readonly "aria-expanded"?: boolean;
}): JSX.Element {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button type="button" aria-label={label} data-testid={testId} onMouseDown={keepCanvasFocus} onClick={onPress} className={ACTION} {...aria}>
          {children}
        </button>
      </TooltipTrigger>
      <TooltipContent side="top">{tooltip}</TooltipContent>
    </Tooltip>
  );
}

/**
 * The row's ⋯ and its menu — the product's one item-menu spelling. Open is held
 * here, not left to Radix, because a class digit is not an item press: nothing
 * would dismiss the menu after a digit reassigns. A right-click on the row opens
 * the same menu through `open`.
 */
export function RowMenu({
  index,
  groups,
  open,
  onOpenChange,
  onCloseAutoFocus,
}: {
  readonly index: number;
  readonly groups: MenuGroups;
  readonly open: boolean;
  readonly onOpenChange: (open: boolean) => void;
  readonly onCloseAutoFocus?: (event: Event) => void;
}): JSX.Element {
  return (
    <DropdownMenu open={open} onOpenChange={onOpenChange} modal={false}>
      <DropdownMenuTrigger asChild>
        <button type="button" aria-label={`Actions for object ${index + 1}`} data-testid={`object-menu-${index}`} onMouseDown={keepCanvasFocus} className={cn(ACTION, "data-[state=open]:bg-foreground/[0.06]")}>
          <MoreHorizontal className="size-3.5" aria-hidden="true" />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="min-w-52 max-w-72" {...(onCloseAutoFocus === undefined ? {} : { onCloseAutoFocus })}>
        <ItemMenuBody as="dropdown" groups={groups} />
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/** The selected row's second line: its values as quiet chips, and each missing one outlined with the warning dot. */
export function SelectedValues({
  index,
  chips,
  missing,
  open,
}: {
  readonly index: number;
  readonly chips: readonly ValueChip[];
  readonly missing: readonly string[];
  readonly open: boolean;
}): JSX.Element | null {
  if (chips.length === 0 && missing.length === 0) return null;
  return (
    <div
      className={cn(
        "pointer-events-none relative grid transition-[grid-template-rows] duration-200 ease-[cubic-bezier(0.23,1,0.32,1)] motion-reduce:transition-none",
        open ? "grid-rows-[1fr]" : "grid-rows-[0fr]",
      )}
      {...(open ? {} : { inert: true })}
    >
      <div className="min-h-0 overflow-hidden">
        <div className="pr-2 pb-2 pl-[50px]" data-testid={`object-summary-${index}`}>
          <ValueChips chips={chips}>
            {missing.map((name) => (
              <span key={name} data-testid={`object-needs-${index}-${name}`} className="flex h-[18px] items-center gap-1 rounded-[4px] px-1.5 text-[11px] text-muted-foreground ring-1 ring-border ring-inset">
                <span aria-hidden="true" className="size-1.5 rounded-full bg-warning" />
                {name}
                <span className="sr-only"> needs a value</span>
              </span>
            ))}
          </ValueChips>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// The rows the region lists, each the same calm anatomy.

export interface ObjectRowProps {
  readonly annotation: Annotation;
  readonly index: number;
  readonly declared: LabelClass | undefined;
  /** The pinned schema — the class menu reads its classes and hotkeys. */
  readonly schema: AnnotationSchema;
  readonly selected: boolean;
  /** Whether this row's attributes form is open. */
  readonly attributesOpen: boolean;
  readonly onEditAttributes: () => void;
  readonly hidden: boolean;
  readonly trackMark: TrackMark | undefined;
  readonly classLock: ClassLock | undefined;
  /** The record the server stored for this object since the frame was read, if any. */
  readonly savedRecord?: InferenceProvenance | undefined;
  readonly onSelect: () => void;
  readonly onToggleVisible: () => void;
  /** Absent in read-only: there is no delete to offer, so the menu has none. */
  readonly onRemove?: () => void;
  /** Absent in read-only for the same reason — every item under Class is a write. */
  readonly onReassign?: (labelClass: string) => void;
}

/**
 * The muted values line, which a selected row leaves empty when its second line
 * carries chips: the line would only repeat them, cut short under the actions.
 */
function restingWords(words: string, selected: boolean, chipCount: number): string {
  return selected && chipCount > 0 ? "" : words;
}

/**
 * How a model made a row's label, whether that is open, and what had the keyboard
 * before. A person's label has no record, so nothing to open it with. The menu
 * asks for them and they open only once it has shut: a closing menu moves the focus,
 * which an open popover would take as a dismissal.
 */
function useModelDetails(annotation: Annotation, savedRecord: InferenceProvenance | undefined): {
  readonly lines: readonly RecordLine[] | null;
  readonly mark: DetailsTrigger | undefined;
  readonly trigger: RefObject<HTMLButtonElement | null>;
  readonly open: boolean;
  readonly returnTo: Element | null;
  readonly close: () => void;
  readonly noteFocus: () => void;
  readonly askFromMenu: (() => void) | undefined;
  readonly onMenuClosed: (event: Event) => void;
} {
  const [opened, setOpened] = useState<{ readonly from: Element | null } | null>(null);
  const trigger = useRef<HTMLButtonElement | null>(null);
  const beforeMenu = useRef<Element | null>(null);
  const asked = useRef(false);
  const lines = recordLines(savedRecord === undefined ? annotation : { ...annotation, inference: savedRecord });
  const open = opened !== null;
  const onToggle = (): void => setOpened(open ? null : { from: document.activeElement });
  const askFromMenu = (): void => {
    asked.current = true;
  };
  return {
    lines,
    mark: lines === null ? undefined : { trigger, open, onToggle },
    trigger,
    open,
    returnTo: opened?.from ?? null,
    close: () => setOpened(null),
    noteFocus: () => {
      beforeMenu.current = document.activeElement;
    },
    askFromMenu: lines === null ? undefined : askFromMenu,
    onMenuClosed: (event) => {
      if (!asked.current) return;
      asked.current = false;
      event.preventDefault();
      setOpened({ from: beforeMenu.current });
    },
  };
}

/** An object's own controls: its attributes where its class has any, its eye, then the row's menu. */
function ObjectActions({
  index,
  shown,
  hidden,
  attributesOpen,
  onEditAttributes,
  onToggleVisible,
  children,
}: {
  readonly index: number;
  readonly shown: boolean;
  readonly hidden: boolean;
  readonly attributesOpen: boolean;
  /** Absent for a class with no attributes. */
  readonly onEditAttributes: (() => void) | undefined;
  readonly onToggleVisible: () => void;
  readonly children: ReactNode;
}): JSX.Element {
  const number = index + 1;
  return (
    <FloatingActions selected={shown}>
      {onEditAttributes !== undefined && (
        <ActionButton label={`Edit attributes of object ${number}`} tooltip="Edit attributes" testId={`object-attributes-${index}`} onPress={onEditAttributes} aria-haspopup="dialog" aria-expanded={attributesOpen}>
          <SlidersHorizontal className="size-3.5" aria-hidden="true" />
        </ActionButton>
      )}
      <ActionButton label={hidden ? `Show object ${number}` : `Hide object ${number}`} tooltip={hidden ? "Show" : "Hide"} testId={`object-visibility-${index}`} onPress={onToggleVisible}>
        {hidden ? <EyeOff className="size-3.5" aria-hidden="true" /> : <Eye className="size-3.5" aria-hidden="true" />}
      </ActionButton>
      {children}
    </FloatingActions>
  );
}

/** One drawn object. */
export function ObjectRow({
  annotation,
  index,
  declared,
  schema,
  selected,
  attributesOpen,
  onEditAttributes,
  hidden,
  trackMark,
  classLock,
  savedRecord,
  onSelect,
  onToggleVisible,
  onRemove,
  onReassign,
}: ObjectRowProps): JSX.Element {
  const [menuOpen, setMenuOpen] = useState(false);
  const details = useModelDetails(annotation, savedRecord);
  const number = index + 1;
  const editable = declared !== undefined && declared.attributes.length > 0;
  const chips = rowChips(annotation, declared);
  const missing = missingRequired(annotation, declared).map((one) => one.name);
  const allWords = valueWords(chips);
  const words = restingWords(allWords, selected, chips.length + missing.length);
  const marks = marksOf({ missing, awaitsTranscription: awaitsTranscription(annotation, declared), hidden, model: annotation.provenance === "model" ? annotation.model_ref : undefined, track: trackMark });
  const groups = objectMenuGroups({
    index,
    annotation,
    schema,
    hidden,
    lock: classLock,
    trackMark,
    onEditAttributes: editable ? onEditAttributes : undefined,
    onModelDetails: details.askFromMenu,
    onToggleVisible,
    onReassign,
    onRemove,
    onClose: () => setMenuOpen(false),
    readOnly: onRemove === undefined,
  });

  function openMenu(open: boolean): void {
    if (open) details.noteFocus();
    setMenuOpen(open);
  }

  return (
    <RowShell index={index} annotationId={annotation.id} selected={selected} hidden={hidden}>
      <SelectSurface
        index={index}
        label={`Select object ${number}, ${annotation.label_class}`}
        title={allWords}
        onSelect={onSelect}
        onEnterSelected={selected && editable ? onEditAttributes : undefined}
        onMenu={() => {
          onSelect();
          openMenu(true);
        }}
      />
      <RowLine
        number={number}
        color={classColor(declared, annotation.label_class)}
        labelClass={annotation.label_class}
        classTestId={`object-class-${index}`}
        words={words}
        wordsTestId={words === "" ? undefined : `object-values-${index}`}
        selected={selected}
        hidden={hidden}
        status={<StatusMark index={index} marks={marks} track={trackMark} details={details.mark} />}
      />
      <ObjectActions
        index={index}
        shown={selected || menuOpen || attributesOpen || details.open}
        hidden={hidden}
        attributesOpen={attributesOpen}
        onEditAttributes={editable ? onEditAttributes : undefined}
        onToggleVisible={onToggleVisible}
      >
        <RowMenu index={index} groups={groups} open={menuOpen} onOpenChange={openMenu} onCloseAutoFocus={details.onMenuClosed} />
      </ObjectActions>
      <SelectedValues index={index} chips={chips} missing={missing} open={selected} />
      {details.open && details.lines !== null && (
        <ModelDetails subject={`object ${number}`} lines={details.lines} testId={`object-record-${index}`} trigger={details.trigger} returnTo={details.returnTo} onClose={details.close} />
      )}
    </RowShell>
  );
}

/**
 * One cuboid or polyline on a scan, as a calm row: what it is and its true
 * attributes on the values line, and — selected — its extents and heading on a
 * second line. Its eye hides it from the scan view; its track and its delete are
 * in its menu.
 */
export function CuboidRow({
  annotation,
  index,
  color,
  kind,
  selected,
  hidden,
  trackMark,
  onSelect,
  onToggleVisible,
  onRemove,
}: {
  readonly annotation: ScanAnnotation;
  readonly index: number;
  readonly color: string;
  /** What it is, in words — "3D box" or "3D polyline". */
  readonly kind: string;
  readonly selected: boolean;
  readonly hidden: boolean;
  readonly trackMark: TrackMark | undefined;
  readonly onSelect: () => void;
  readonly onToggleVisible: () => void;
  /** Absent where the scan cannot be edited or the frame is read-only: the menu then has no delete. */
  readonly onRemove: (() => void) | null;
}): JSX.Element {
  const [menuOpen, setMenuOpen] = useState(false);
  const number = index + 1;
  const marks = marksOf({ missing: [], hidden, track: trackMark });
  const groups: MenuGroups = [
    [trackMark !== undefined && { kind: "action", id: "track", label: `Show track ${trackMark.label}`, icon: Route, testId: `object-show-track-${index}`, onSelect: trackMark.onShow }],
    [onRemove !== null && { kind: "action", id: "delete", label: "Delete", icon: Trash2, destructive: true, shortcut: "Del", testId: `object-delete-${index}`, onSelect: onRemove }],
  ];
  const hasMenu = trackMark !== undefined || onRemove !== null;
  const words = [kind, ...Object.entries(annotation.attributes).filter(([, value]) => value === true).map(([name]) => name)].join(" · ");
  const detail = extentWords(annotation);
  return (
    <RowShell index={index} annotationId={annotation.id} selected={selected} hidden={hidden}>
      <SelectSurface
        index={index}
        label={`Select object ${number}, ${annotation.label_class}`}
        title={words}
        onSelect={onSelect}
        onMenu={
          hasMenu
            ? () => {
                onSelect();
                setMenuOpen(true);
              }
            : undefined
        }
      />
      <RowLine number={number} color={color} labelClass={annotation.label_class} classTestId={`object-class-${index}`} words={words} wordsTestId={`object-values-${index}`} selected={selected} hidden={hidden} status={<StatusMark index={index} marks={marks} track={trackMark} />} spoken />
      <FloatingActions selected={selected || menuOpen}>
        <ActionButton label={hidden ? `Show object ${number}` : `Hide object ${number}`} tooltip={hidden ? "Show" : "Hide"} testId={`object-visibility-${index}`} onPress={onToggleVisible}>
          {hidden ? <EyeOff className="size-3.5" aria-hidden="true" /> : <Eye className="size-3.5" aria-hidden="true" />}
        </ActionButton>
        {hasMenu && <RowMenu index={index} groups={groups} open={menuOpen} onOpenChange={setMenuOpen} />}
      </FloatingActions>
      <div
        className={cn(
          "pointer-events-none relative grid transition-[grid-template-rows] duration-200 ease-[cubic-bezier(0.23,1,0.32,1)] motion-reduce:transition-none",
          selected ? "grid-rows-[1fr]" : "grid-rows-[0fr]",
        )}
        {...(selected ? {} : { inert: true })}
      >
        <div className="min-h-0 overflow-hidden">
          <p className="pr-2 pb-2 pl-[50px] text-[11px] text-muted-foreground tabular-nums" data-testid={`object-extent-${index}`}>
            {detail}
          </p>
        </div>
      </div>
    </RowShell>
  );
}

/** A box's extents and heading, or a line's vertex count, in the row's second line. */
function extentWords(annotation: ScanAnnotation): string {
  if (annotation.geometry.type === "polyline_3d") {
    const count = annotation.geometry.points.length;
    return `${count} ${count === 1 ? "vertex" : "vertices"}`;
  }
  const [length, width, height] = annotation.geometry.size.map((value) => value.toFixed(2));
  return `${length} × ${width} × ${height} m · yaw ${Math.round((annotation.geometry.yaw * 180) / Math.PI)}°`;
}

/** A scan's 3D label shown read-only over an image: listed and counted, nothing to press. */
export function Label3DRow({ index, labelClass, kind, color }: { readonly index: number; readonly labelClass: string; readonly kind: string; readonly color: string }): JSX.Element {
  return (
    <RowShell index={index} selected={false} hidden={false} readOnly>
      <RowLine number={index + 1} color={color} labelClass={labelClass} classTestId={`object-class-${index}`} words={kind} selected={false} hidden={false} status={<StatusMark index={index} marks={[]} />} interactive spoken />
    </RowShell>
  );
}

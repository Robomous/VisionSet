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
 * track, hide, delete — and a right-click on the row opens the same menu.
 *
 * ## The selected row
 *
 * Gets the tint, keeps its actions, and opens a second line (200ms, `grid-rows`
 * so it can be caught mid-way) with its values as quiet chips and each missing
 * value as an outlined chip with the warning dot. Display only: values change in
 * the attributes form, from the row's edit action, Enter on the selected row, or
 * the canvas bar.
 *
 * ## One surface, siblings above it
 *
 * An invisible button fills the row and selects it. The few controls of the row's
 * own sit above it as siblings — a button cannot hold a button — so a press on
 * them never also selects, without a propagation rule anyone has to remember.
 */

import type { Annotation, AnnotationSchema, InferenceProvenance, KeypointLabel, LabelClass, ScanAnnotation } from "@visionset/annotator";
import { Eye, EyeOff, MoreHorizontal, Route, SlidersHorizontal, Sparkles, Trash2 } from "lucide-react";
import { Fragment, useEffect, useRef, useState, type JSX, type KeyboardEvent, type MouseEvent, type ReactNode } from "react";

import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger, Tooltip, TooltipContent, TooltipTrigger, cn } from "@robomous/ui-core";
import { ItemMenuBody } from "../patterns/ItemMenu";
import { geometryLabel } from "../data/geometryCategory";
import { classColor } from "../palette";
import type { MenuGroups } from "../patterns/itemMenuModel";
import { missingRequired, rowChips, type ValueChip } from "./attributes";
import { TracksIcon } from "./GeometryIcon";
import { keepCanvasFocus } from "./keepCanvasFocus";
import { NOT_RECORDED, marksOf, objectMenuGroups, recordLines, valueWords, type Mark, type RecordLine, type TrackMark } from "./objectRowModel";
import type { ClassLock } from "./reassignChoices";
import { KEYPOINTS_READ_ONLY } from "./toolChoices";
import { ValueChips } from "./ValueChips";

function MarkGlyph({ kind }: { readonly kind: Mark["kind"] }): JSX.Element {
  switch (kind) {
    case "missing":
      return <span className="size-1.5 rounded-full bg-warning" />;
    case "hidden":
      return <EyeOff className="size-3" />;
    case "model":
      return <Sparkles className="size-3" />;
    case "track":
      return <TracksIcon size={12} />;
  }
}

/**
 * The one status glyph, in a 16px slot that is always there. The glyph is the most
 * urgent mark; the name and the tooltip say them all. When that mark is the track,
 * the glyph is a button opening the track in the Tracks region, as the row's track
 * badge was.
 */
export function StatusMark({ index, marks, track }: { readonly index: number; readonly marks: readonly Mark[]; readonly track?: TrackMark | undefined }): JSX.Element {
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
        ) : (
          <span role="img" {...common} className="pointer-events-auto relative grid size-4 shrink-0 place-items-center text-muted-foreground">
            {glyph}
          </span>
        )}
      </TooltipTrigger>
      <TooltipContent side="left" collisionPadding={8} className="max-w-64">
        {marks.map((one) => (
          <span key={one.kind} className="block [overflow-wrap:anywhere]">
            {one.words}
          </span>
        ))}
      </TooltipContent>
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
  // its row into view. `nearest` keeps a visible row exactly where it is. DOM focus
  // does not move — the canvas reads its chords off its own root.
  useEffect(() => {
    if (selected) row.current?.scrollIntoView({ block: "nearest" });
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
}: {
  readonly index: number;
  readonly groups: MenuGroups;
  readonly open: boolean;
  readonly onOpenChange: (open: boolean) => void;
}): JSX.Element {
  return (
    <DropdownMenu open={open} onOpenChange={onOpenChange} modal={false}>
      <DropdownMenuTrigger asChild>
        <button type="button" aria-label={`Actions for object ${index + 1}`} data-testid={`object-menu-${index}`} onMouseDown={keepCanvasFocus} className={cn(ACTION, "data-[state=open]:bg-foreground/[0.06]")}>
          <MoreHorizontal className="size-3.5" aria-hidden="true" />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="min-w-52 max-w-72">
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
  record = null,
}: {
  readonly index: number;
  readonly chips: readonly ValueChip[];
  readonly missing: readonly string[];
  readonly open: boolean;
  /** How a model made the label, for a model's label; `null` for a person's. */
  readonly record?: readonly RecordLine[] | null;
}): JSX.Element | null {
  if (chips.length === 0 && missing.length === 0 && record === null) return null;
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
          {(chips.length > 0 || missing.length > 0) && (
          <ValueChips chips={chips}>
            {missing.map((name) => (
              <span key={name} data-testid={`object-needs-${index}-${name}`} className="flex h-[18px] items-center gap-1 rounded-[4px] px-1.5 text-[11px] text-muted-foreground ring-1 ring-border ring-inset">
                <span aria-hidden="true" className="size-1.5 rounded-full bg-warning" />
                {name}
                <span className="sr-only"> needs a value</span>
              </span>
            ))}
          </ValueChips>
          )}
          {record !== null && <ModelRecord index={index} lines={record} />}
        </div>
      </div>
    </div>
  );
}

/** How a model made the label, as the stored record says: the selected row's inspector. */
function ModelRecord({ index, lines }: { readonly index: number; readonly lines: readonly RecordLine[] }): JSX.Element {
  return (
    <dl
      aria-label="How the model made this label"
      data-testid={`object-record-${index}`}
      className="mt-1 grid grid-cols-[4.75rem_minmax(0,1fr)] gap-x-2 gap-y-0.5 text-[11px] first:mt-0"
    >
      {lines.map((line) => (
        <Fragment key={line.term}>
          <dt className="text-muted-foreground">{line.term}</dt>
          <dd
            className={cn("min-w-0 truncate", line.value === NOT_RECORDED ? "text-muted-foreground" : "text-foreground/90")}
            title={line.value}
            data-testid={`object-record-${index}-${line.term.toLowerCase().replaceAll(" ", "-")}`}
          >
            {line.value}
          </dd>
        </Fragment>
      ))}
    </dl>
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
  const number = index + 1;
  const editable = declared !== undefined && declared.attributes.length > 0;
  const chips = rowChips(annotation, declared);
  const missing = missingRequired(annotation, declared).map((one) => one.name);
  const allWords = valueWords(chips);
  const words = restingWords(allWords, selected, chips.length + missing.length);
  const marks = marksOf({ missing, hidden, model: annotation.provenance === "model" ? annotation.model_ref : undefined, track: trackMark });
  const groups = objectMenuGroups({
    index,
    annotation,
    schema,
    hidden,
    lock: classLock,
    trackMark,
    onEditAttributes: editable ? onEditAttributes : undefined,
    onToggleVisible,
    onReassign,
    onRemove,
    onClose: () => setMenuOpen(false),
    readOnly: onRemove === undefined,
  });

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
          setMenuOpen(true);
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
        status={<StatusMark index={index} marks={marks} track={trackMark} />}
      />
      <FloatingActions selected={selected || menuOpen || attributesOpen}>
        {editable && (
          <ActionButton label={`Edit attributes of object ${number}`} tooltip="Edit attributes" testId={`object-attributes-${index}`} onPress={onEditAttributes} aria-haspopup="dialog" aria-expanded={attributesOpen}>
            <SlidersHorizontal className="size-3.5" aria-hidden="true" />
          </ActionButton>
        )}
        <ActionButton label={hidden ? `Show object ${number}` : `Hide object ${number}`} tooltip={hidden ? "Show" : "Hide"} testId={`object-visibility-${index}`} onPress={onToggleVisible}>
          {hidden ? <EyeOff className="size-3.5" aria-hidden="true" /> : <Eye className="size-3.5" aria-hidden="true" />}
        </ActionButton>
        <RowMenu index={index} groups={groups} open={menuOpen} onOpenChange={setMenuOpen} />
      </FloatingActions>
      <SelectedValues index={index} chips={chips} missing={missing} open={selected} record={recordLines(savedRecord === undefined ? annotation : { ...annotation, inference: savedRecord })} />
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

/** One keypoints label: listed and hideable, never selected or edited, with the tool strip's reason on hover. */
export function KeypointRow({
  label,
  index,
  color,
  hidden,
  onToggleVisible,
}: {
  readonly label: KeypointLabel;
  readonly index: number;
  readonly color: string;
  readonly hidden: boolean;
  readonly onToggleVisible: () => void;
}): JSX.Element {
  const number = index + 1;
  return (
    <RowShell index={index} selected={false} hidden={hidden} readOnly>
      <RowLine
        number={number}
        color={color}
        labelClass={label.labelClass}
        classTestId={`object-class-${index}`}
        words={
          <Tooltip>
            <TooltipTrigger asChild>
              <span data-testid={`object-read-only-${index}`} tabIndex={0} className="rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-ring/40">
                {geometryLabel("keypoints")} · view only
                <span className="sr-only">. {KEYPOINTS_READ_ONLY}</span>
              </span>
            </TooltipTrigger>
            <TooltipContent side="left">{KEYPOINTS_READ_ONLY}</TooltipContent>
          </Tooltip>
        }
        selected={false}
        hidden={hidden}
        status={<StatusMark index={index} marks={marksOf({ missing: [], hidden })} />}
        interactive
      />
      <FloatingActions selected={false}>
        <ActionButton label={hidden ? `Show object ${number}` : `Hide object ${number}`} tooltip={hidden ? "Show" : "Hide"} testId={`object-visibility-${index}`} onPress={onToggleVisible}>
          {hidden ? <EyeOff className="size-3.5" aria-hidden="true" /> : <Eye className="size-3.5" aria-hidden="true" />}
        </ActionButton>
      </FloatingActions>
    </RowShell>
  );
}

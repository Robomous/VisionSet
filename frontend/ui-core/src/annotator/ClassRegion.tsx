/**
 * The workspace panel's upper region: **the schema's classes, always on screen**.
 *
 * ## Why a list and not a dropdown
 *
 * A combobox on the top bar reads as right — the drawing class is the most-used
 * control on the page and the eye is already up there. What that misses is
 * *what is being chosen between*: the classes are the ontology,
 * and a picker keeps all of them one click away, so the answer to "what can I
 * draw here" was never on screen. A list shows the ontology and — stacked over
 * the objects region — puts it beside the things drawn from it, which are the two
 * surfaces an annotator alternates between.
 *
 * It also removes a defect rather than moving one. A top-bar combobox is clipped
 * by the fixed-width reservation it sits in: the popup is
 * `position: absolute` at `top-9` inside a 32px-tall `overflow-hidden` slot, so
 * the listbox renders entirely outside its clip and never appears. A list in a
 * region that scrolls has no popup to clip.
 *
 * ## The height rule, and why it is stated in rows
 *
 * One row's worth of height minimum, one 28px row per class after that, six rows
 * maximum — then the region is fixed and the list scrolls inside it. Small
 * schemas get a region proportional to what they hold instead of a fixed box with
 * five empty rows in it, and large ones cannot push the objects region off the
 * bottom of the panel.
 *
 * **It is computed from the schema's drawable class count, never from the
 * filtered one.** A height that tracked the filter would resize this region — and
 * reflow the objects region under it — on every keystroke, which is the same
 * controls-moving-under-the-cursor problem the top bar's constant widths exist to
 * prevent. So typing narrows the list inside a region that does not move.
 *
 * A row may take **two** lines — a long name pushes its chips under itself — and
 * the rule does not know which rows those are. Knowing would take a measurement;
 * a wrapped row is absorbed by the scroller instead, exactly as a ninth class is.
 *
 * ## Only classes something can be drawn with, and keypoints
 *
 * A class declaring nothing but `classification_tag` is not listed here: it has
 * no canvas gesture, and the Tags section below is where it is assigned. The
 * height rule reads the same count, so it does not size a region it has no row in.
 * A keypoints class is listed and counted, though nothing draws one: its labels are
 * on the canvas, so its row is there disabled, carrying the tool strip's reason.
 *
 * ## Hotkeys are the schema's order and nothing else's
 *
 * `hotkeyForClass` is the one derivation — schema position, capped at nine — so
 * the badge on a row and the digit the input layer claims cannot disagree.
 * Filtering deliberately does **not** remap them: a digit whose meaning depended
 * on what was typed in a filter box would be a keystroke nobody could predict, and
 * the badge is on the row precisely so the mapping is read rather than memorised.
 */

import {
  hotkeyForClass,
  type AnnotationSchema,
  type LabelClass,
} from "@visionset/annotator";
import { Plus, Search } from "lucide-react";
import { useState, type JSX, type RefObject } from "react";

import { classColor } from "../palette";
import { Button, Kbd, Tooltip, TooltipContent, TooltipTrigger, cn } from "@robomous/ui-core";
import { MAX_CLASS_ROWS, MIN_CLASS_ROWS, classListHeight } from "./classRegionLayout";
import { listedInPanel, readOnlyClassReason } from "./toolChoices";

export interface ClassRegionProps {
  readonly schema: AnnotationSchema;
  /** The drawing class, or `null` for select mode — the tool palette's `V`. */
  readonly activeClass: string | null;
  readonly onActivateClass: (labelClass: string) => void;
  /**
   * Focus target for `c`, held by the page because the keystroke arrives at the
   * canvas's own keyboard root and not at anything in this tree.
   */
  readonly filterRef?: RefObject<HTMLInputElement | null>;
  /**
   * Open the add-a-class dialog, seeded with a name, or absent where there is
   * nowhere to add one.
   *
   * The argument is what the filter had in it, so the no-match row can hand over
   * what somebody typed — the WS4 prefill, relocated. `+` in the header passes
   * the empty string: it means *I want a class*, not a particular one, and
   * carrying the last opening's name into it would be a prefill nobody asked for.
   */
  readonly onAddClass?: (name: string) => void;
  /**
   * How many of each class are on this frame, by class name — what a row ends in.
   * Absent where the region is shown with no frame behind it, and the rows then
   * end in their name.
   */
  readonly counts?: ReadonlyMap<string, number>;
  /**
   * Which of the schema's classes the region lists; absent, the classes a picture
   * can draw and the keypoints ones. A scan hands over its own — the 3D classes.
   */
  readonly listed?: (declared: LabelClass) => boolean;
}

export function ClassRegion({
  schema,
  activeClass,
  onActivateClass,
  filterRef,
  onAddClass,
  counts,
  listed = listedInPanel,
}: ClassRegionProps): JSX.Element {
  const [filter, setFilter] = useState("");

  /**
   * The classes this region is about: the ones something can be drawn with, and
   * keypoints classes, listed read-only.
   *
   * A tag-only class has no canvas gesture, so a row here would arm a tool the
   * canvas cannot answer. Everything below counts from this, so it does not size
   * the region either. `hotkeyForClass` is deliberately not derived from it —
   * digits are schema positions and the tag chips show the same ones.
   */
  const listedClasses = schema.classes.filter(listed);

  const query = filter.trim().toLowerCase();
  const shown = listedClasses.filter((declared) =>
    declared.name.toLowerCase().includes(query),
  );

  /**
   * The name a "create it" row would carry, or null for no such row.
   *
   * Only when something was typed **and** nothing matched: an always-present
   * create row would put a schema change one stray Enter away from somebody who
   * was picking a class. An exact match suppresses it too, so the row never sits
   * under the very class it offers to add.
   */
  const creatable =
    onAddClass === undefined || query === "" || shown.length > 0 ? null : filter.trim();

  /**
   * Enter takes the first match, which is the typeahead the top-bar field had.
   *
   * The *first shown* rather than the active class or an exact match: somebody
   * who typed enough to narrow the list to one row means that row, and a
   * requirement to arrow down to it first would make the fast path slower than
   * the list it replaced.
   */
  function onKeyDown(event: React.KeyboardEvent<HTMLInputElement>): void {
    if (event.key !== "Enter") return;
    event.preventDefault();
    const first = shown.find((declared) => readOnlyClassReason(declared) === null);
    // Nothing matched what was typed, so Enter means the row that is actually
    // on screen — creating it. The same fallthrough the top-bar field had, and
    // the reason the create row is a row rather than a button underneath: it is
    // reachable by the keys that reach every other one.
    if (first === undefined) {
      if (creatable !== null) onAddClass?.(creatable);
      return;
    }
    onActivateClass(first.name);
  }

  return (
    <div className="flex shrink-0 flex-col pb-1" data-testid="class-region">
      {/* Paper's section head: the word and its count, quiet, then the one tool. */}
      <div className="flex h-9 shrink-0 items-center gap-1.5 pr-2 pl-4">
        <span className="text-xs font-medium text-muted-foreground">Classes</span>
        <span className="text-xs tabular-nums text-muted-foreground opacity-70" data-testid="class-count">
          {listedClasses.length}
        </span>
        <span className="flex-1" />
        {/* The dialog every way of adding a class opens, with the same session
            semantics — one session publishes one version, and the
            save→publish→repin chain is the page's. */}
        <Tooltip>
          <TooltipTrigger asChild>
            <Button
              variant="ghost"
              size="icon-xs"
              className="size-7 text-muted-foreground"
              aria-label="Add a class"
              data-testid="class-add"
              disabled={onAddClass === undefined}
              onClick={() => onAddClass?.("")}
            >
              <Plus className="size-3.5" />
            </Button>
          </TooltipTrigger>
          <TooltipContent side="bottom">Add a class</TooltipContent>
        </Tooltip>
      </div>

      {/* Client-side and instant: the schema is already in hand. */}
      <div className="px-2 pb-1">
        <label className="flex h-7 items-center gap-1.5 rounded-md border border-input bg-input/20 pr-1 pl-2 focus-within:ring-2 focus-within:ring-ring/40">
          <Search className="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
          <input
            ref={filterRef}
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
            onKeyDown={onKeyDown}
            placeholder="Filter classes"
            aria-label="Filter classes"
            data-testid="class-filter"
            className="min-w-0 flex-1 bg-transparent text-xs outline-none placeholder:text-muted-foreground"
          />
          <Kbd className="h-5 min-w-5 text-[10px]">C</Kbd>
        </label>
      </div>

      {listedClasses.length === 0 ? (
        // An invitation rather than an empty list: a project with no classes yet
        // cannot draw anything, and a list showing nothing explains none of that.
        <p className="px-4 py-4 text-center text-xs text-muted-foreground" data-testid="classes-empty">
          No classes yet — add one to start drawing.
        </p>
      ) : (
        <div
          className="overflow-y-auto px-2"
          // The one inline dimension in this file, and it is arithmetic rather
          // than a token: the rule is *rows*, and no utility names a multiple of
          // a row height. `classListHeight` is the single spelling of it.
          style={{ height: `${classListHeight(listedClasses.length)}px` }}
          data-testid="class-list"
          data-rows={Math.min(Math.max(listedClasses.length, MIN_CLASS_ROWS), MAX_CLASS_ROWS)}
        >
          {shown.length === 0 && creatable === null ? (
            <p className="px-2 py-4 text-center text-xs text-muted-foreground" data-testid="classes-no-match">
              No class matches that filter.
            </p>
          ) : (
            shown.map((declared) => (
              <ClassRow
                key={declared.name}
                declared={declared}
                schema={schema}
                selected={declared.name === activeClass}
                count={counts === undefined ? undefined : (counts.get(declared.name) ?? 0)}
                onSelect={() => onActivateClass(declared.name)}
              />
            ))
          )}
          {creatable !== null && (
            <button
              type="button"
              data-testid="class-create"
              className="flex h-7 w-full shrink-0 items-center gap-2 rounded-md px-2 text-left text-[13px] text-muted-foreground outline-none hover:bg-foreground/[0.03] focus-visible:ring-2 focus-visible:ring-ring"
              onClick={() => onAddClass?.(creatable)}
            >
              <Plus className="size-3 shrink-0" aria-hidden="true" />
              <span className="truncate">Create class “{creatable}”</span>
            </button>
          )}
        </div>
      )}
    </div>
  );
}

/**
 * One class, as a calm row: the digit that arms it as plain muted text, an 8px dot
 * in its colour, its name, and how many of it are on this frame — a zero faint,
 * since it is the common case and not news. Nothing else trails it: which shape
 * the class is drawn as is the rail's, one column over; the row only picks the
 * class. Its colour is the dot alone — the name is never painted with it.
 */
function ClassRow({
  declared,
  schema,
  selected,
  count,
  onSelect,
}: {
  readonly declared: LabelClass;
  readonly schema: AnnotationSchema;
  readonly selected: boolean;
  readonly count: number | undefined;
  readonly onSelect: () => void;
}): JSX.Element {
  const refusal = readOnlyClassReason(declared);
  const hotkey = hotkeyForClass(schema, declared.name);
  const row = (
    <button
      type="button"
      data-testid={`class-row-${declared.name}`}
      aria-current={selected ? "true" : undefined}
      data-selected={selected ? "true" : undefined}
      aria-disabled={refusal !== null || undefined}
      onClick={() => {
        if (refusal === null) onSelect();
      }}
      className={cn(
        "flex h-7 w-full items-center gap-2 rounded-md px-2 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring",
        "transition-[background-color] duration-100 ease-out motion-reduce:transition-none",
        selected ? "bg-foreground/[0.06]" : "hover:bg-foreground/[0.03]",
        refusal !== null && "cursor-not-allowed opacity-50",
      )}
    >
      <span className="w-3 shrink-0 text-center text-[11px] tabular-nums text-muted-foreground">{hotkey ?? ""}</span>
      {/* The schema's colour, which no utility could name — the one sanctioned inline colour. */}
      <span aria-hidden="true" className="size-2 shrink-0 rounded-full" style={{ background: classColor(declared, declared.name) }} />
      {/* The `-name` handle every class row has carried: the one target a caller
          that wants to *choose this class* presses. */}
      <span
        className={cn("min-w-0 flex-1 truncate text-[13px]", selected ? "font-medium text-foreground" : "text-foreground/90")}
        title={declared.name}
        data-testid={`class-row-${declared.name}-name`}
      >
        {declared.name}
      </span>
      {count !== undefined && (
        <span
          className={cn("shrink-0 text-xs tabular-nums", count === 0 ? "text-muted-foreground/40" : "text-muted-foreground")}
          data-testid={`class-row-${declared.name}-count`}
        >
          <span className="sr-only">, </span>
          {count}
          <span className="sr-only"> on this frame</span>
        </span>
      )}
    </button>
  );
  if (refusal === null) return row;
  // The reason opens on hover and focus; the press is refused in the handler.
  return (
    <Tooltip>
      <TooltipTrigger asChild>{row}</TooltipTrigger>
      <TooltipContent side="left">{refusal}</TooltipContent>
    </Tooltip>
  );
}

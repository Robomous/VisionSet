/**
 * The tools of a band that shapes a view — Assets, Batches, Models, Projects —
 * as one row of quiet icons, then a hairline, then the band's action.
 *
 * ## One shape for every band
 *
 * Each tool is a 28px `ghost` square in the muted ink, named by its tooltip:
 * **Search** (folds out into a field), **Filter** (a searchable menu in two
 * steps: what to filter on, then its value — `BandFilter`), **Sort** (a menu)
 * and **View options** (a popover).
 * A band offers only the tools it has; the order is always search, filter,
 * sort, view. A count on Filter says how many filters apply; a dot on Sort or
 * View says the order or the view left its default — so what narrows or
 * rearranges the list is visible without opening anything.
 *
 * ## Motion
 *
 * Hover is instant: a band's icons are swept many times a session. A press
 * scales to 0.96 in 100ms. A filter's count and a moved default's dot arrive
 * from 75% scale and nothing in 150ms, eased out — something new is now
 * applied — and changing from one count to another does not move. Search unfolds
 * out of its icon on a press (`unfold` in `lib/motion.ts`) and folds back when
 * it is left empty; from the keyboard it opens and closes at once. The menus and
 * popovers grow from their trigger, as `ui-core`'s primitives draw them, and a
 * filter step reached by a press slides 4px in from the side it was reached
 * from — never the first step, and never a step reached by a key.
 */

import {
  Button,
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
  Kbd,
  Popover,
  PopoverContent,
  PopoverTrigger,
  SearchInput,
  Tooltip,
  TooltipContent,
  TooltipTrigger,
  cn,
} from "@robomous/ui-core";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  ListFilter,
  Search,
  SlidersHorizontal,
  X,
  type LucideIcon,
} from "lucide-react";
import {
  useEffect,
  useEffectEvent,
  useLayoutEffect,
  useRef,
  useState,
  type ComponentProps,
  type JSX,
  type ReactNode,
  type RefObject,
} from "react";
import { flushSync } from "react-dom";

import { formatCount } from "../lib/format";
import { DURATION, fadeIn, prefersReducedMotion, unfold, type MorphFrom, type MorphParts, type Unfolding } from "../lib/motion";
import { lastInputWasKey, quietUnlessVisible } from "./iconFocus";

/** A press scales to 0.96 in 100ms; the colours change at once. */
export const BAND_PRESS =
  // The primitive's 1px press shift is put back: one answer to a press, the same on every tool.
  "transition-[scale] duration-100 ease-out active:scale-[0.96] active:not-aria-[haspopup]:translate-y-0 motion-reduce:transition-none";

/** What arrives on a tool — a count, a dot — grows in from three quarters of its size. */
const ARRIVES =
  "transition-[scale,opacity] duration-150 ease-[cubic-bezier(0.23,1,0.32,1)] starting:scale-75 starting:opacity-0 motion-reduce:transition-[opacity] motion-reduce:starting:scale-100";

/** A tooltip over a hand-composed trigger, opening on keyboard focus only. */
export function BandTip({
  label,
  children,
}: {
  readonly label: ReactNode;
  readonly children: ReactNode;
}): JSX.Element {
  return (
    <Tooltip>
      <TooltipTrigger asChild onFocus={quietUnlessVisible}>
        {children}
      </TooltipTrigger>
      <TooltipContent side="bottom">{label}</TooltipContent>
    </Tooltip>
  );
}

/**
 * One tool: a 28px ghost square, its icon muted until hovered, open or carrying
 * something applied. `applied` is a count (filters) or a dot (an order or a
 * view moved off its default).
 */
export function ToolIcon({
  label,
  icon: Icon,
  applied,
  className,
  ...props
}: ComponentProps<typeof Button> & {
  readonly label: string;
  readonly icon: LucideIcon;
  readonly applied?: number | "dot" | undefined;
}): JSX.Element {
  const counted = typeof applied === "number" && applied > 0;
  return (
    <Button
      variant="ghost"
      size="icon"
      aria-label={counted ? `${label}, ${applied} applied` : label}
      className={cn(
        "relative shrink-0 text-muted-foreground hover:text-foreground aria-expanded:text-foreground",
        (counted || applied === "dot") && "text-foreground",
        BAND_PRESS,
        className,
      )}
      {...props}
    >
      <Icon aria-hidden="true" strokeWidth={1.75} />
      {applied === "dot" && (
        <span
          aria-hidden="true"
          data-testid="tool-dot"
          className={cn(
            "absolute top-1 right-1 size-1.5 rounded-full bg-primary",
            ARRIVES,
          )}
        />
      )}
      {counted && (
        <span
          aria-hidden="true"
          data-testid="tool-count"
          className={cn(
            "absolute -top-0.5 -right-0.5 flex h-3.5 min-w-3.5 items-center justify-center rounded-full bg-primary px-1 text-[9px] leading-none font-medium text-primary-foreground tabular-nums",
            ARRIVES,
          )}
        >
          {applied}
        </span>
      )}
    </Button>
  );
}

/** The tools' row: tight, so they read as one group. */
export function BandTools({
  label,
  children,
  className,
  "data-testid": testId,
}: {
  readonly label: string;
  readonly children: ReactNode;
  readonly className?: string;
  readonly "data-testid"?: string;
}): JSX.Element {
  return (
    <div
      role="group"
      aria-label={label}
      className={cn("flex shrink-0 items-center gap-0.5", className)}
      data-testid={testId}
    >
      {children}
    </div>
  );
}

/**
 * The band's action with the hairline before it, kept on one line so a wrap
 * never strands the hairline at the start of a row.
 */
export function BandAction({
  children,
  className,
}: {
  readonly children: ReactNode;
  readonly className?: string;
}): JSX.Element {
  return (
    <div className={cn("flex shrink-0 items-center gap-1.5", className)}>
      {/* Hidden when the action renders nothing, so no hairline is left alone. */}
      <span
        aria-hidden="true"
        className="mx-1 h-4 w-px shrink-0 bg-border last:hidden"
      />
      {children}
    </div>
  );
}

/* Filter ------------------------------------------------------------------------------ */

/** One value a dimension can be narrowed to. */
export interface FilterChoice {
  readonly value: string;
  /** The words searched and shown; `content` replaces what is shown. */
  readonly label: string;
  readonly count?: number;
  readonly content?: ReactNode;
  /** A heading the choice sits under — Videos, Folders. Choices keep their order within it. */
  readonly group?: string;
  /** `false` for a value this build has no words for, offered raw. */
  readonly known?: boolean;
}

/** One thing the list can be filtered on — Origin, Show, Source. */
export interface FilterDimension {
  readonly key: string;
  readonly label: string;
  readonly icon: LucideIcon;
  readonly choices: readonly FilterChoice[];
  /** The chosen value, or `null` for every one. */
  readonly value: string | null;
  readonly onChange: (next: string | null) => void;
  /** The words for no narrowing — `All` unless said otherwise. */
  readonly allLabel?: string;
  readonly allContent?: ReactNode;
  /** Prefix of its test ids: the property row carries it, each value `${testId}-${value}`. */
  readonly testId?: string;
  /** The values step's width, when its rows need more than the default. */
  readonly panelClassName?: string;
}

/** Past this many values, a dimension's step carries its own search. */
const SEARCH_ABOVE = 6;

/**
 * A step reached by a press arrives with a 150ms fade and, where motion is
 * welcome, a 4px slide from the side it was reached from. The popover's first
 * step does not: the popover's own entrance is the motion then.
 */
const STEP = "transition-[opacity,translate] duration-150 ease-[cubic-bezier(0.23,1,0.32,1)] starting:opacity-0";
const FROM: Readonly<Record<"forward" | "back", string>> = {
  forward: "motion-safe:starting:translate-x-1",
  back: "motion-safe:starting:-translate-x-1",
};

/**
 * Filter as a searchable menu in two steps, after the product's reference: the
 * properties the list can be filtered on — each with its icon and, once chosen,
 * its value — then, in the same popover, that property's values with All at
 * the top — searchable past six. Choosing a value goes back to the properties,
 * so several combine; ← or Backspace while nothing is typed, or the header's
 * arrow, goes back too. With one
 * property there is nothing to pick between, so the popover opens on its
 * values and closes on a choice. Clear closes the list while anything applies.
 */
export function BandFilter({
  dimensions,
  label = "Filter",
  "data-testid": testId = "band-filter",
}: {
  readonly dimensions: readonly FilterDimension[];
  readonly label?: string;
  readonly "data-testid"?: string;
}): JSX.Element {
  const single = dimensions.length === 1 ? dimensions[0] : undefined;
  const [open, setOpen] = useState(false);
  /** The step shown, and how it was reached: `null` on opening, or by a key — neither moves. */
  const [step, setStep] = useState<{
    readonly key: string | null;
    readonly from: "forward" | "back" | null;
  }>({ key: null, from: null });
  /** A step change answers a press with motion and a key with none: keys walk this menu fast. */
  const go = (key: string | null, from: "forward" | "back"): void => setStep({ key, from: lastInputWasKey() ? null : from });
  const applied = dimensions.filter((d) => d.value !== null).length;
  const current = single ?? dimensions.find((d) => d.key === step.key);

  function clear(): void {
    for (const d of dimensions) if (d.value !== null) d.onChange(null);
    setOpen(false);
  }

  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (next) setStep({ key: null, from: null });
      }}
    >
      <BandTip label={label}>
        <PopoverTrigger asChild>
          <ToolIcon
            label={label}
            icon={ListFilter}
            applied={applied}
            data-testid={testId}
          />
        </PopoverTrigger>
      </BandTip>
      <PopoverContent
        align="end"
        className={cn(
          "w-60 gap-0 overflow-hidden p-0",
          current?.panelClassName,
        )}
        aria-label={label}
        data-testid={`${testId}-panel`}
        // The search takes the focus, not the header's back arrow.
        onOpenAutoFocus={(event) => event.preventDefault()}
      >
        <div
          key={current?.key ?? "properties"}
          className={cn(step.from !== null && [STEP, FROM[step.from]])}
        >
          {current === undefined ? (
            <Properties
              dimensions={dimensions}
              applied={applied}
              testId={testId}
              onPick={(key) => go(key, "forward")}
              onClear={clear}
            />
          ) : (
            <Values
              dimension={current}
              testId={testId}
              onBack={
                single === undefined
                  ? () => go(null, "back")
                  : undefined
              }
              onChoose={(value) => {
                current.onChange(value);
                if (single === undefined) go(null, "back");
                else setOpen(false);
              }}
              onClear={applied > 0 && single !== undefined ? clear : undefined}
            />
          )}
        </div>
      </PopoverContent>
    </Popover>
  );
}

function ClearItem({
  testId,
  onClear,
}: {
  readonly testId: string;
  readonly onClear: () => void;
}): JSX.Element {
  return (
    <>
      <CommandSeparator />
      <CommandGroup>
        {/* Always listed, whatever is typed: it is not a thing searched for. */}
        <CommandItem
          forceMount
          value="__clear__"
          onSelect={onClear}
          data-testid={`${testId}-clear`}
          className="text-muted-foreground"
        >
          <X aria-hidden="true" strokeWidth={1.75} />
          Clear
        </CommandItem>
      </CommandGroup>
    </>
  );
}

function choiceLabel(d: FilterDimension): string | null {
  return d.value === null
    ? null
    : (d.choices.find((c) => c.value === d.value)?.label ?? d.value);
}

function Properties({
  dimensions,
  applied,
  testId,
  onPick,
  onClear,
}: {
  readonly dimensions: readonly FilterDimension[];
  readonly applied: number;
  readonly testId: string;
  readonly onPick: (key: string) => void;
  readonly onClear: () => void;
}): JSX.Element {
  return (
    <Command>
      <CommandInput placeholder="Filter by…" autoFocus aria-label="Filter by" />
      <CommandList>
        <CommandEmpty>Nothing to filter by that name.</CommandEmpty>
        <CommandGroup>
          {dimensions.map((d) => (
            <CommandItem
              key={d.key}
              value={d.label}
              onSelect={() => onPick(d.key)}
              data-testid={d.testId ?? `${testId}-${d.key}`}
              data-chosen={d.value !== null || undefined}
            >
              <d.icon
                aria-hidden="true"
                strokeWidth={1.75}
                className="text-muted-foreground"
              />
              <span className="shrink-0">{d.label}</span>
              {/* Marked as the item's shortcut slot, so the item draws no check of its own: the chevron ends the row. */}
              <span
                data-slot="command-shortcut"
                className="ml-auto flex min-w-0 items-center gap-1.5 text-muted-foreground"
              >
                {d.value !== null && (
                  <span className="truncate">{choiceLabel(d)}</span>
                )}
                <ChevronRight aria-hidden="true" strokeWidth={1.75} />
              </span>
            </CommandItem>
          ))}
        </CommandGroup>
        {applied > 0 && <ClearItem testId={testId} onClear={onClear} />}
      </CommandList>
    </Command>
  );
}

function Values({
  dimension: d,
  testId,
  onBack,
  onChoose,
  onClear,
}: {
  readonly dimension: FilterDimension;
  readonly testId: string;
  readonly onBack: (() => void) | undefined;
  readonly onChoose: (value: string | null) => void;
  readonly onClear: (() => void) | undefined;
}): JSX.Element {
  const prefix = d.testId ?? `${testId}-${d.key}`;
  const headings = [...new Set(d.choices.map((c) => c.group))];
  // A handful of values reads at a glance; a search earns its place past that.
  const searchable = d.choices.length > SEARCH_ABOVE;
  const root = useRef<HTMLDivElement>(null);
  // Without a search, the list itself takes the focus, so the arrows and Enter work at once.
  useLayoutEffect(() => {
    if (!searchable) root.current?.focus();
  }, [searchable]);
  const all = (
    <CommandItem
      value={d.allLabel ?? "All"}
      onSelect={() => onChoose(null)}
      data-checked={d.value === null}
      data-testid={`${prefix}-all`}
    >
      {d.allContent ?? d.allLabel ?? "All"}
    </CommandItem>
  );
  return (
    <Command
      ref={root}
      tabIndex={searchable ? undefined : -1}
      className="outline-none"
      aria-label={d.label}
      onKeyDown={(event) => {
        // Back to the properties: ← or Backspace, while nothing is typed in the search.
        if (onBack === undefined || (event.key !== "ArrowLeft" && event.key !== "Backspace")) return;
        if (event.target instanceof HTMLInputElement && event.target.value !== "") return;
        event.preventDefault();
        onBack();
      }}
    >
      {onBack !== undefined && (
        <button
          type="button"
          onClick={onBack}
          className={cn(
            "flex h-8 w-full items-center gap-1.5 px-3 text-xs font-medium outline-none hover:bg-muted focus-visible:bg-muted",
            BAND_PRESS,
          )}
          data-testid={`${testId}-back`}
        >
          <ChevronLeft
            aria-hidden="true"
            strokeWidth={1.75}
            className="size-3.5 text-muted-foreground"
          />
          {d.label}
        </button>
      )}
      {searchable && (
        <CommandInput
          placeholder={`Filter ${d.label.toLowerCase()}…`}
          aria-label={`Filter ${d.label.toLowerCase()}`}
          autoFocus
        />
      )}
      <CommandList>
        <CommandEmpty>Nothing matches.</CommandEmpty>
        {headings[0] !== undefined && <CommandGroup>{all}</CommandGroup>}
        {headings.map((heading) => (
          <CommandGroup key={heading ?? "choices"} heading={heading}>
            {/* Without headings, All leads the one list. */}
            {heading === undefined && all}
            {d.choices
              .filter((c) => c.group === heading)
              .map((c) => (
                <CommandItem
                  key={c.value}
                  value={c.value}
                  keywords={[c.label]}
                  onSelect={() => onChoose(c.value)}
                  data-checked={d.value === c.value}
                  data-known={c.known}
                  data-testid={`${prefix}-${c.value}`}
                >
                  {c.content ?? (
                    <>
                      <span className="min-w-0 truncate">{c.label}</span>
                      {c.count !== undefined && (
                        <span className="ml-auto text-muted-foreground tabular-nums">
                          {formatCount(c.count)}
                        </span>
                      )}
                    </>
                  )}
                </CommandItem>
              ))}
          </CommandGroup>
        ))}
        {onClear !== undefined && (
          <ClearItem testId={testId} onClear={onClear} />
        )}
      </CommandList>
    </Command>
  );
}

/* Sort -------------------------------------------------------------------------------- */

export type SortDirection = "ascending" | "descending";

/** Sort as a menu: a key, then which way. The tooltip says the order in force. */
export function SortMenu<K extends string>({
  labels,
  value,
  isDefault,
  onKey,
  onDirection,
  "data-testid": testId = "band-sort",
}: {
  readonly labels: Readonly<Record<K, string>>;
  readonly value: { readonly key: K; readonly direction: SortDirection };
  readonly isDefault: boolean;
  readonly onKey: (key: K) => void;
  readonly onDirection: (direction: SortDirection) => void;
  readonly "data-testid"?: string;
}): JSX.Element {
  const said = `Sorted by ${labels[value.key]}, ${value.direction}`;
  return (
    <DropdownMenu>
      <BandTip label={said}>
        <DropdownMenuTrigger asChild>
          <ToolIcon
            label="Sort"
            icon={ArrowUpDown}
            applied={isDefault ? undefined : "dot"}
            aria-description={said}
            data-testid={testId}
          />
        </DropdownMenuTrigger>
      </BandTip>
      <DropdownMenuContent align="end" className="w-48">
        <DropdownMenuLabel className="text-xs font-normal text-muted-foreground">
          Sort by
        </DropdownMenuLabel>
        <DropdownMenuRadioGroup
          value={value.key}
          onValueChange={(key) => onKey(key as K)}
        >
          {(Object.keys(labels) as K[]).map((key) => (
            <DropdownMenuRadioItem
              key={key}
              value={key}
              data-testid={`${testId}-${key}`}
            >
              {labels[key]}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
        <DropdownMenuSeparator />
        <DropdownMenuRadioGroup
          value={value.direction}
          onValueChange={(d) => onDirection(d as SortDirection)}
        >
          <DropdownMenuRadioItem value="ascending" className="gap-2">
            <ArrowUp
              aria-hidden="true"
              strokeWidth={1.75}
              className="text-muted-foreground"
            />
            Ascending
          </DropdownMenuRadioItem>
          <DropdownMenuRadioItem value="descending" className="gap-2">
            <ArrowDown
              aria-hidden="true"
              strokeWidth={1.75}
              className="text-muted-foreground"
            />
            Descending
          </DropdownMenuRadioItem>
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/* View -------------------------------------------------------------------------------- */

export function ViewPopover({
  changed,
  children,
  "data-testid": testId = "band-view",
}: {
  readonly changed: boolean;
  readonly children: ReactNode;
  readonly "data-testid"?: string;
}): JSX.Element {
  return (
    <Popover>
      <BandTip label="View options">
        <PopoverTrigger asChild>
          <ToolIcon
            label="View options"
            icon={SlidersHorizontal}
            applied={changed ? "dot" : undefined}
            data-testid={testId}
          />
        </PopoverTrigger>
      </BandTip>
      <PopoverContent
        align="end"
        className="w-60 gap-3 p-3"
        data-testid={`${testId}-panel`}
      >
        <span className="text-xs font-medium">View</span>
        {children}
      </PopoverContent>
    </Popover>
  );
}

/* Search ------------------------------------------------------------------------------ */

export type SearchShortcut = "/" | "mod+k";

function isTyping(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null;
  return (
    el !== null &&
    (/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || el.isContentEditable)
  );
}

function isMac(): boolean {
  return (
    typeof navigator !== "undefined" &&
    /Mac|iPhone|iPad/.test(navigator.platform)
  );
}

/** Whether a keydown is the shortcut — never while somebody is typing, or with a dialog or menu open. */
function isShortcut(event: KeyboardEvent, shortcut: SearchShortcut): boolean {
  if (document.querySelector("[role=dialog],[role=menu]") !== null)
    return false;
  if (shortcut === "/")
    return (
      event.key === "/" &&
      !event.metaKey &&
      !event.ctrlKey &&
      !event.altKey &&
      !isTyping(event.target)
    );
  return (
    event.key.toLowerCase() === "k" &&
    (event.metaKey || event.ctrlKey) &&
    !event.altKey
  );
}

function ShortcutKeys({
  shortcut,
}: {
  readonly shortcut: SearchShortcut;
}): JSX.Element {
  return <Kbd>{shortcut === "/" ? "/" : isMac() ? "⌘K" : "Ctrl K"}</Kbd>;
}

function keyshortcutsOf(
  shortcut: SearchShortcut | undefined,
): string | undefined {
  if (shortcut === undefined) return undefined;
  if (shortcut === "/") return "/";
  return isMac() ? "Meta+K" : "Control+K";
}

/** Runs `onShortcut` on the search's key, from anywhere on the page. */
function useSearchShortcut(
  shortcut: SearchShortcut | undefined,
  onShortcut: () => void,
): void {
  const latest = useRef(onShortcut);
  useLayoutEffect(() => {
    latest.current = onShortcut;
  });
  useEffect(() => {
    if (shortcut === undefined) return;
    function onKey(event: KeyboardEvent): void {
      if (!isShortcut(event, shortcut!)) return;
      event.preventDefault();
      latest.current();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [shortcut]);
}

/**
 * The search's open state and its morph (`unfold` in `lib/motion.ts`):
 * `unfoldNow` and `fold` morph on a press (`animate`) and switch at once from
 * the keyboard. A fold that starts mid-unfold plays the unfold back from where
 * it got to; the field taking the focus again mid-fold (`keep`) turns the fold
 * around, so it stays open. While anything morphs the box carries
 * `data-morphing`, which holds the field's own transitions and focus ring back
 * so the morph alone draws it; the ring arrives when it lands.
 */
function useUnfolding() {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const glyph = useRef<SVGSVGElement>(null);
  const hint = useRef<HTMLSpanElement>(null);
  const flight = useRef<Unfolding | null>(null);
  /** Whether the flight in the air is putting the field away. */
  const leaving = useRef(false);
  /** The icon as a press found it — its box and its fill — read before the swap. */
  const from = useRef<MorphFrom | null>(null);

  function morphing(on: boolean): void {
    if (box.current === null) return;
    if (on) box.current.dataset.morphing = "";
    else delete box.current.dataset.morphing;
  }

  function stop(): void {
    flight.current?.cancel();
    flight.current = null;
    leaving.current = false;
    morphing(false);
  }

  function parts(): MorphParts | null {
    const field = box.current;
    if (field === null) return null;
    return {
      field,
      surface: field.querySelector<HTMLElement>("[data-slot=search-input]"),
      edge: field.querySelector<HTMLElement>("[data-slot=search-edge]"),
      glyph: glyph.current,
      content: [input.current, hint.current].filter((one): one is HTMLInputElement | HTMLSpanElement => one !== null),
    };
  }

  /** Lets the field rest once `opening` lands, unless something turned it around first. */
  function restAfter(opening: Unfolding): void {
    flight.current = opening;
    leaving.current = false;
    void opening.finished.then((done) => {
      if (!done || flight.current !== opening) return;
      opening.cancel();
      flight.current = null;
      // Landing: the ring held back during the morph fades in, once.
      const field = box.current;
      if (field !== null) {
        field.dataset.landing = "";
        window.setTimeout(() => delete field.dataset.landing, 200);
      }
      morphing(false);
    });
  }

  /** Swaps the icon back in once `away` lands — unless something turned it around first. */
  function closeAfter(away: Unfolding): void {
    flight.current = away;
    leaving.current = true;
    void away.finished.then((done) => {
      if (!done || flight.current !== away) return;
      // Committed before the held frame is let go, so the whole field never shows for a frame.
      flushSync(() => setOpen(false));
      stop();
      // Under reduced motion the field only faded out, so the icon fades back in rather than popping.
      if (prefersReducedMotion() && box.current !== null) fadeIn(box.current, DURATION.exit);
    });
  }

  function unfoldNow(animate: boolean): void {
    stop();
    const icon = box.current;
    from.current =
      animate && icon !== null ? { rect: icon.getBoundingClientRect(), fill: getComputedStyle(icon.firstElementChild ?? icon).backgroundColor } : null;
    // Set before the field mounts, so its own transitions never start under the morph.
    if (from.current !== null) morphing(true);
    setOpen(true);
    if (!animate) requestAnimationFrame(() => input.current?.focus());
  }

  function fold(animate: boolean): void {
    const current = flight.current;
    const shape = parts();
    if (!animate || shape === null) {
      stop();
      setOpen(false);
      return;
    }
    if (current !== null && !leaving.current && current.running()) {
      closeAfter(current.reverse());
      return;
    }
    morphing(true);
    const rect = shape.field.getBoundingClientRect();
    // It folds into the icon's place: the field's end, where the icon will stand, unwashed.
    closeAfter(unfold(shape, { rect: new DOMRect(rect.right - rect.height, rect.top, rect.height, rect.height), fill: "rgba(0, 0, 0, 0)" }, true));
  }

  function keep(): void {
    const current = flight.current;
    if (current === null || !leaving.current || !current.running()) return;
    restAfter(current.reverse());
  }

  /** Once the field has mounted after a press: focus it and morph it out of the icon. */
  const morphOpen = useEffectEvent((): void => {
    if (from.current === null) return;
    const icon = from.current;
    from.current = null;
    input.current?.focus();
    const shape = parts();
    if (shape !== null) restAfter(unfold(shape, icon));
  });

  useLayoutEffect(() => {
    if (open) morphOpen();
  }, [open]);

  useEffect(() => () => flight.current?.cancel(), []);

  return { open, box, input, glyph, hint, unfoldNow, fold, keep };
}

interface SearchProps {
  readonly value: string;
  readonly onChange: (next: string) => void;
  readonly label: string;
  readonly placeholder: string;
  readonly shortcut?: SearchShortcut;
  /** The field's width, e.g. `w-48`. */
  readonly className?: string;
  /** On the field; the folded icon carries `${testId}-open`. */
  readonly "data-testid"?: string;
  /** The field's id, for a caller that hands the focus back to it. */
  readonly id?: string;
}

function FoldedSearch({
  label,
  shortcut,
  testId,
  onOpen,
}: {
  readonly label: string;
  readonly shortcut: SearchShortcut | undefined;
  readonly testId: string | undefined;
  readonly onOpen: () => void;
}): JSX.Element {
  const tip =
    shortcut === undefined ? (
      label
    ) : (
      <span className="flex items-center gap-1.5">
        {label} <ShortcutKeys shortcut={shortcut} />
      </span>
    );
  return (
    <BandTip label={tip}>
      <ToolIcon
        label={label}
        icon={Search}
        aria-keyshortcuts={keyshortcutsOf(shortcut)}
        data-testid={testId === undefined ? undefined : `${testId}-open`}
        onClick={onOpen}
      />
    </BandTip>
  );
}

function OpenSearch({
  value,
  onChange,
  label,
  placeholder,
  shortcut,
  className,
  "data-testid": testId,
  id,
  input,
  glyph,
  hint: hintRef,
  onFold,
  onKeep,
}: SearchProps & {
  readonly input: RefObject<HTMLInputElement | null>;
  readonly glyph: RefObject<SVGSVGElement | null>;
  readonly hint: RefObject<HTMLSpanElement | null>;
  readonly onFold: (animate: boolean) => void;
  /** The field took the focus again: a fold under way turns around. */
  readonly onKeep: () => void;
}): JSX.Element {
  /** Set while Escape puts the field away, so the blur it causes does not fold it a second time. */
  const escaping = useRef(false);
  const hint = shortcut !== undefined && value === "";

  return (
    <>
      <SearchInput
        ref={input}
        value={value}
        onValueChange={onChange}
        icon={<Search ref={glyph} aria-hidden="true" strokeWidth={1.75} className="size-3.5" />}
        onFocus={onKeep}
        onBlur={(event) => {
          if (escaping.current) {
            escaping.current = false;
            return;
          }
          // Folds only when left empty, and not while focus moves to the field's own clear button.
          if (
            value === "" &&
            !event.currentTarget.parentElement?.contains(
              event.relatedTarget as Node | null,
            )
          )
            onFold(true);
        }}
        onKeyDown={(event) => {
          if (event.key !== "Escape" || value !== "") return;
          // Escape on an empty field puts it away at once — it came from the keyboard.
          escaping.current = true;
          onFold(false);
          event.currentTarget.blur();
        }}
        placeholder={placeholder}
        aria-label={label}
        data-testid={testId}
        id={id}
        className={cn(
          "h-7 w-48 text-xs max-sm:w-36",
          // Nothing on the field transitions by itself — a key opens it at once, ring and all. While it
          // morphs the morph alone draws it, ring held back; landing from a morph, the ring fades in.
          "transition-none [&_input]:transition-none",
          "in-data-morphing:ring-0! in-data-landing:transition-[box-shadow] in-data-landing:duration-150",
          hint && "pr-9",
          className,
        )}
      />
      {/* The field's left border and corners, riding the clip's moving side while it morphs; unseen at rest. */}
      <span
        aria-hidden="true"
        data-slot="search-edge"
        className="pointer-events-none absolute inset-y-0 left-0 z-10 w-2 rounded-l-md border-y border-l border-transparent opacity-0"
      />
      {hint && (
        <span
          ref={hintRef}
          aria-hidden="true"
          className="pointer-events-none absolute right-1.5 max-sm:hidden"
        >
          <ShortcutKeys shortcut={shortcut} />
        </span>
      )}
    </>
  );
}

/**
 * The band's name filter: an icon that unfolds into the field on a press or its
 * shortcut, and folds back when it is left empty. A query keeps it open — what
 * narrows the list stays in view. Put it first among the band's tools, so it
 * grows into the band's free space and nothing beside it moves.
 */
export function BandSearch(props: SearchProps): JSX.Element {
  const { open, box, input, glyph, hint, unfoldNow, fold, keep } = useUnfolding();
  const shown = open || props.value !== "";
  // A key opens at once: no motion on what is done a hundred times a day.
  useSearchShortcut(props.shortcut, () =>
    shown ? input.current?.focus() : unfoldNow(false),
  );
  return (
    <div ref={box} className="relative flex shrink-0 items-center">
      {shown ? (
        <OpenSearch {...props} input={input} glyph={glyph} hint={hint} onFold={fold} onKeep={keep} />
      ) : (
        <FoldedSearch
          label={props.label}
          shortcut={props.shortcut}
          testId={props["data-testid"]}
          onOpen={() => unfoldNow(true)}
        />
      )}
    </div>
  );
}

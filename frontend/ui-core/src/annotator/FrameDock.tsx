/**
 * The frame dock: one floating pill at the bottom centre of the stage that holds
 * the way between frames and the way to look at this one.
 *
 * `‹ Frame 3 of 48 › │ ▦ │ − 86% + │ ⛶ ⤢` — the stepper, the job's frames,
 * and the zoom. It replaced three places: the dock head at the top of the right
 * panel (the stepper and the gallery button), the gallery's modal, and the zoom
 * widget at the stage's bottom-right. Moving through the job and looking at the
 * picture are both about the picture, so they sit on it, together, and the
 * panel beside the stage starts with what can be drawn.
 *
 * ## Built like the canvas bars
 *
 * `CanvasBar.tsx`'s build one size up: the `popover` surface lifted with
 * `vs-float`, a 2px inset, 32px icon buttons with 8px corners in a 10px pill —
 * concentric — each saying its action and its key in a tooltip, refusing with
 * `aria-disabled` and its reason rather than `disabled`. A press keeps the
 * keyboard on the canvas (`keepCanvasFocus`).
 *
 * ## Nothing moves
 *
 * The position is as wide as the job's widest number — a hidden copy with every
 * digit an 8 shares its grid cell — so stepping from 9 to 10 shifts no button.
 * The picture is fitted above the band the pill stands in (`DOCK_RESERVE_PX` in
 * `frameDockLayout.ts`, through `AnnotatorCanvas`'s `fitReserveBottom`), so at fit the pill covers
 * none of it; the panel floats over the picture and moves nothing either.
 *
 * ## The frames panel
 *
 * The grid button (or `g`) raises the job's frames from the button itself:
 * each frame's picture with the image outline, and under it its number and its
 * state as a soft dot and the word (`progressDotClass` — DESIGN.md, *A frame's
 * progress is a dot*). The filter is a muted segmented control with counts —
 * All, To do, Model-labeled, In review, Done, `segmentOf`'s grouping over the
 * job's own frames — whose chosen segment is a raised surface and a heavier
 * weight, never an inverted fill. The frame on screen is a soft ring.
 *
 * It is a switcher and nothing else: no batch operation, nothing that changes a
 * frame. Choosing a frame closes it and opens that frame through the page's
 * save-first path, the one `‹` / `›` use. A press outside or Escape shuts it and
 * hands the keyboard back to the canvas. It enters from the button (200ms on the
 * strong ease-out, a fade alone under reduced motion) and leaves at once; it is
 * mounted only while open, so a step to the next frame never fetches the job's
 * thumbnails.
 *
 * The arrow keys inside the grid move the focus between tiles and stop there —
 * they never reach the page's frame keys — and opening starts on the frame on
 * screen, which is also what scrolls a long job to the right place.
 */
import { Button, Kbd, Tooltip, TooltipContent, TooltipTrigger, cn } from "@robomous/ui-core";
import { isTextEntry } from "@visionset/annotator/react";
import { ChevronLeft, ChevronRight, LayoutGrid, Maximize2, Minimize2, Minus, Plus, Scan, X } from "lucide-react";
import {
  forwardRef,
  useEffect,
  useEffectEvent,
  useLayoutEffect,
  useRef,
  useState,
  type ComponentPropsWithoutRef,
  type CSSProperties,
  type JSX,
  type KeyboardEvent,
  type ReactNode,
} from "react";

import { AssetThumbnail } from "../screens/AssetThumbnail";
import { inSegment, progressDotClass, progressLabel, progressTone, segmentOf, type Segment } from "../screens/batchState";
import type { BatchAsset } from "../screens/queries";
import { keepCanvasFocus } from "./keepCanvasFocus";
import { modKey } from "./modKey";
import {
  NO_FILTER,
  PROVENANCE_WORD,
  RAW_SCORE_NOTE,
  SCORE_WORD,
  THRESHOLD_STEP,
  activeFilterChips,
  clampThreshold,
  clearFilterKey,
  formatScore,
  isFiltered,
  matchesFilter,
  reviewCounts,
  reviewReasons,
  type ProvenanceFilter,
  type ReviewFilter,
  type ReviewTarget,
  type ScoreFilter,
} from "./reviewQueue";
import { useFullscreen } from "./useFullscreen";

/** The filter's segments, in the order work moves through them. */
const SEGMENTS: readonly Segment[] = ["all", "unannotated", "pre_labeled", "review", "done"];

/**
 * The words. `SEGMENT_LABEL` but for `unannotated`, which reads *To do* here:
 * the panel answers what is left, and a segment named for an absence reads as a
 * fault. Each frame's own state keeps its word.
 */
const SEGMENT_WORD: Record<Segment, string> = {
  all: "All",
  unannotated: "To do",
  pre_labeled: "Model-labeled",
  review: "In review",
  done: "Done",
};

export interface DockZoom {
  /** The live scale, or `null` before the stage has measured itself. */
  readonly zoom: number | null;
  readonly atFloor: boolean;
  readonly atCeiling: boolean;
  readonly floorReason: string;
  readonly ceilingReason: string;
  readonly onZoomIn: () => void;
  readonly onZoomOut: () => void;
  readonly onFit: () => void;
  /** The element fullscreen applies to — the stage, never the document. */
  readonly fullscreenTarget: HTMLElement | null;
}

/** The review queue as the gallery sees it — held above the per-frame remount. */
export interface GalleryReview {
  readonly filter: ReviewFilter;
  readonly onFilter: (filter: ReviewFilter) => void;
  readonly threshold: number;
  readonly onThreshold: (threshold: number) => void;
  readonly preLabelRan: boolean;
  /** The pinned schema's classes, in authored order. */
  readonly classNames: readonly string[];
  /** Save first, then the next eligible frame — or a sentence saying there is none. */
  readonly onNext: (target: ReviewTarget) => void;
}

export interface FrameDockProps {
  readonly projectId: string;
  /** The job's frames, in the job's order. Already loaded by the page. */
  readonly assets: readonly BatchAsset[];
  /** Zero-based position of the frame on screen. */
  readonly index: number;
  /** `Frame` or `Scan`, capitalised for a sentence start, and its lower-case forms. */
  readonly Noun: string;
  readonly noun: string;
  readonly nouns: string;
  /** One step, through the page's save-first `go`. */
  readonly onStep: (delta: -1 | 1) => void;
  /** Whether `←` and `→` step too, so the buttons may name them. */
  readonly arrowsStep: boolean;
  /** Open a frame by position, through the same save-first path. */
  readonly onGoTo: (index: number) => void;
  readonly framesOpen: boolean;
  readonly onFramesOpenChange: (open: boolean) => void;
  /** Hand the keyboard back to the view. */
  readonly onReturnFocus?: () => void;
  /** Open the job's review instead — absent where the host has none. */
  readonly onReview?: () => void;
  readonly review: GalleryReview;
  /** The zoom, or `null` where the view zooms itself (a scan's). */
  readonly zoom: DockZoom | null;
  /**
   * The view's own controls, after a divider, where the zoom would be: a scan's
   * zoom and its display menu. Absent, the pill ends with the job's frames.
   */
  readonly extra?: ReactNode;
  /** Where the pill stands, when not at the stage's bottom centre. */
  readonly className?: string;
}

export function FrameDock({
  projectId,
  assets,
  index,
  Noun,
  noun,
  nouns,
  onStep,
  arrowsStep,
  onGoTo,
  framesOpen,
  onFramesOpenChange,
  onReturnFocus,
  onReview,
  review,
  zoom,
  extra,
  className,
}: FrameDockProps): JSX.Element {
  const root = useRef<HTMLDivElement>(null);
  const bar = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLElement>(null);
  /** Whether the last opening was a press — the frame on screen takes the focus without a ring nobody asked for. */
  const pressed = useRef(false);
  const [origin, setOrigin] = useState("50% 100%");
  const count = assets.length;
  const zooms = zoom !== null;
  const first = index === 0;
  const last = index >= count - 1;

  // The panel grows from the grid button, wherever the button sits in the pill.
  useLayoutEffect(() => {
    const button = trigger.current;
    const pill = bar.current;
    if (button === null || pill === null) return;
    const offset = button.offsetLeft + button.offsetWidth / 2 - pill.offsetWidth / 2;
    setOrigin(`calc(50% + ${offset}px) 100%`);
  }, [count, zooms]);

  // Opening starts on the frame on screen: the arrows' anchor, and — because a
  // browser scrolls to what it focuses — how a long job opens at the right place.
  useEffect(() => {
    if (!framesOpen) return;
    panel.current?.querySelector<HTMLElement>('[aria-current="true"]')?.focus({ focusVisible: !pressed.current } as FocusOptions);
    pressed.current = false;
  }, [framesOpen]);

  const close = useEffectEvent((returnFocus: boolean): void => {
    onFramesOpenChange(false);
    if (returnFocus) onReturnFocus?.();
  });
  // Escape and `g` shut it wherever the focus is, before the canvas hears them; a
  // press outside shuts it and leaves the focus where the press put it.
  useEffect(() => {
    if (!framesOpen) return undefined;
    const onKey = (event: globalThis.KeyboardEvent): void => {
      const toggle =
        event.key.toLowerCase() === "g" &&
        !(event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) &&
        !isTextEntry(event.target as HTMLElement);
      if (event.key !== "Escape" && !toggle) return;
      event.preventDefault();
      event.stopPropagation();
      close(true);
    };
    const onPress = (event: PointerEvent): void => {
      if (root.current?.contains(event.target as Node) !== true) close(false);
    };
    window.addEventListener("keydown", onKey, true);
    document.addEventListener("pointerdown", onPress);
    return () => {
      window.removeEventListener("keydown", onKey, true);
      document.removeEventListener("pointerdown", onPress);
    };
  }, [framesOpen]);

  return (
    <div ref={root} data-stage-ui className={cn("pointer-events-auto absolute bottom-3 left-1/2 z-20 -translate-x-1/2", className)} data-testid="frame-dock">
      {framesOpen && (
        <div className="absolute bottom-full left-1/2 mb-2 -translate-x-1/2">
          <FramesPanel
            ref={panel}
            projectId={projectId}
            assets={assets}
            index={index}
            Noun={Noun}
            origin={origin}
            review={review}
            onPick={(at) => {
              // Close first: a refused save renders its notice on the stage,
              // and nothing should sit over it.
              onFramesOpenChange(false);
              onGoTo(at);
            }}
            {...(onReview === undefined
              ? {}
              : {
                  onReview: () => {
                    onFramesOpenChange(false);
                    onReview();
                  },
                })}
          />
        </div>
      )}

      <div
        ref={bar}
        role="toolbar"
        aria-label={zooms || extra !== undefined ? `${Noun}s and zoom` : `${Noun}s`}
        className="vs-float flex h-9 items-center gap-0.5 rounded-[10px] bg-popover p-0.5 text-popover-foreground"
      >
        <span className="flex items-center gap-0.5" role="group" aria-label={`${Noun} navigation`}>
          <DockButton
            label={first ? `This is the first ${noun}` : `Previous ${noun}`}
            keys={arrowsStep ? ["←"] : []}
            refused={first}
            data-testid="prev-asset"
            onClick={() => onStep(-1)}
          >
            <ChevronLeft aria-hidden="true" />
          </DockButton>
          <Position index={index} count={count} Noun={Noun} noun={noun} onGoTo={onGoTo} onReturnFocus={onReturnFocus} />
          <DockButton
            label={last ? `This is the last ${noun}` : `Following ${noun}`}
            keys={arrowsStep ? ["→"] : []}
            refused={last}
            data-testid="next-asset"
            onClick={() => onStep(1)}
          >
            <ChevronRight aria-hidden="true" />
          </DockButton>
        </span>
        <Divider />
        <DockButton
          ref={trigger}
          label={framesOpen ? `Hide the job's ${nouns}` : `Show the job's ${nouns}`}
          tip={`All ${nouns}`}
          keys={["G"]}
          aria-expanded={framesOpen}
          data-state={framesOpen ? "on" : "off"}
          data-testid="open-gallery"
          onClick={(event) => {
            pressed.current = event.detail > 0;
            onFramesOpenChange(!framesOpen);
          }}
        >
          <LayoutGrid aria-hidden="true" />
        </DockButton>
        {zoom !== null && (
          <>
            <Divider />
            <ZoomGroup zoom={zoom} />
          </>
        )}
        {extra !== undefined && (
          <>
            <Divider />
            {extra}
          </>
        )}
      </div>
    </div>
  );
}

export function Divider(): JSX.Element {
  return <span aria-hidden="true" className="mx-0.5 h-4 w-px shrink-0 bg-border" />;
}

interface DockButtonProps extends Omit<ComponentPropsWithoutRef<"button">, "children"> {
  /** What the button does — its accessible name and, unless `tip` says otherwise, its tooltip. */
  readonly label: string;
  readonly tip?: string;
  /** The keys that do the same, as printed. */
  readonly keys?: readonly string[];
  /** Whether it refuses its press; the label is then the reason. */
  readonly refused?: boolean;
  readonly children: ReactNode;
}

/** One icon button, 32px in the 36px pill — `BarButton`'s rules one size up. */
export const DockButton = forwardRef<HTMLButtonElement, DockButtonProps>(function DockButton(
  { label, tip, keys, refused = false, className, onClick, children, ...rest },
  ref,
) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button
          ref={ref}
          type="button"
          variant="ghost"
          size="icon"
          aria-label={label}
          aria-disabled={refused || undefined}
          onMouseDown={keepCanvasFocus}
          onClick={(event) => {
            if (!refused) onClick?.(event);
          }}
          className={cn(
            "size-8 shrink-0 rounded-[8px] text-muted-foreground transition-[transform,background-color,color] duration-100 ease-out [&_svg:not([class*='size-'])]:size-4",
            "active:not-aria-disabled:scale-[0.96] active:translate-y-0 motion-reduce:active:scale-100",
            "data-[state=on]:bg-muted data-[state=on]:text-foreground",
            refused ? "cursor-not-allowed opacity-40 hover:bg-transparent" : "hover:text-foreground",
            className,
          )}
          {...rest}
        >
          {children}
        </Button>
      </TooltipTrigger>
      {/* Up, because the pill sits on the stage's bottom edge. */}
      <TooltipContent side="top" sideOffset={8}>
        {refused ? label : (tip ?? label)}
        {!refused && keys?.map((key) => <Kbd key={key}>{key}</Kbd>)}
      </TooltipContent>
    </Tooltip>
  );
});

/**
 * Which frame, and the way to any other by number: a press turns the position
 * into a field, Enter goes, Escape or leaving it puts it back.
 */
function Position({
  index,
  count,
  Noun,
  noun,
  onGoTo,
  onReturnFocus,
}: {
  readonly index: number;
  readonly count: number;
  readonly Noun: string;
  readonly noun: string;
  readonly onGoTo: (index: number) => void;
  readonly onReturnFocus: (() => void) | undefined;
}): JSX.Element {
  const [editing, setEditing] = useState(false);
  const widest = "8".repeat(String(count).length);
  const words = (n: string): ReactNode => (
    <>
      {Noun} <span className="font-medium text-foreground">{n}</span> of {count}
    </>
  );

  return (
    <span className="grid h-8 shrink-0 items-center text-xs whitespace-nowrap text-muted-foreground tabular-nums">
      {/* The widest this job's position can be, holding the cell's width. */}
      <span aria-hidden="true" className="invisible col-start-1 row-start-1 px-2">
        {words(widest)}
      </span>
      {editing ? (
        <GoTo
          index={index}
          count={count}
          noun={noun}
          onGo={onGoTo}
          onDone={(refocus) => {
            setEditing(false);
            if (refocus) onReturnFocus?.();
          }}
        />
      ) : (
        <Tooltip>
          <TooltipTrigger asChild>
            <button
              type="button"
              data-testid="asset-position"
              onMouseDown={keepCanvasFocus}
              onClick={() => setEditing(true)}
              className="col-start-1 row-start-1 h-8 rounded-[8px] px-2 text-center outline-none transition-colors duration-100 ease-out hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring"
            >
              {words(String(index + 1))}
            </button>
          </TooltipTrigger>
          <TooltipContent side="top" sideOffset={8}>
            Go to a {noun} by number
          </TooltipContent>
        </Tooltip>
      )}
    </span>
  );
}

function GoTo({
  index,
  count,
  noun,
  onGo,
  onDone,
}: {
  readonly index: number;
  readonly count: number;
  readonly noun: string;
  readonly onGo: (index: number) => void;
  readonly onDone: (refocus: boolean) => void;
}): JSX.Element {
  const [value, setValue] = useState(String(index + 1));
  const field = useRef<HTMLInputElement>(null);
  // The field exists only once it was asked for, so taking the focus is the point.
  useEffect(() => {
    field.current?.focus();
    field.current?.select();
  }, []);
  const n = Number.parseInt(value, 10);
  const valid = Number.isInteger(n) && n >= 1 && n <= count;
  return (
    <input
      ref={field}
      inputMode="numeric"
      aria-label={`Go to ${noun}, 1 to ${count}`}
      aria-invalid={!valid || undefined}
      data-testid="asset-position-field"
      value={value}
      onChange={(event) => setValue(event.currentTarget.value.replace(/\D/g, ""))}
      onBlur={() => onDone(false)}
      onKeyDown={(event) => {
        // The field's keys are the field's: the canvas and the panel hear none of them.
        event.stopPropagation();
        if (event.key === "Escape") onDone(true);
        if (event.key === "Enter" && valid) {
          onDone(false);
          onGo(n - 1);
        }
      }}
      className={cn(
        "col-start-1 row-start-1 h-7 w-0 min-w-full rounded-[6px] border bg-background px-2 text-center text-xs font-medium text-foreground tabular-nums outline-none focus-visible:ring-2 focus-visible:ring-ring",
        valid ? "border-input" : "border-destructive",
      )}
    />
  );
}

/** − 86% + │ fit ⤢ — the stage's zoom. */
function ZoomGroup({ zoom }: { readonly zoom: DockZoom }): JSX.Element {
  const fullscreen = useFullscreen(zoom.fullscreenTarget);
  return (
    <span className="flex shrink-0 items-center gap-0.5" role="group" aria-label="Zoom" data-testid="zoom-widget">
      <DockButton
        label={zoom.atFloor ? zoom.floorReason : "Zoom out"}
        keys={["−"]}
        refused={zoom.atFloor}
        data-testid="zoom-out"
        data-at-bound={zoom.atFloor ? "true" : "false"}
        onClick={zoom.onZoomOut}
      >
        <Minus aria-hidden="true" />
      </DockButton>
      {/* The stage's own scale, capped by it — so the ceiling reads exactly
          `800%` and never an internal number the clamp already refused. */}
      <span className="w-11 text-center text-xs text-muted-foreground tabular-nums" data-testid="zoom-readout">
        {zoom.zoom === null ? "—" : `${Math.round(zoom.zoom * 100)}%`}
      </span>
      <DockButton
        label={zoom.atCeiling ? zoom.ceilingReason : "Zoom in"}
        keys={["="]}
        refused={zoom.atCeiling}
        data-testid="zoom-in"
        data-at-bound={zoom.atCeiling ? "true" : "false"}
        onClick={zoom.onZoomIn}
      >
        <Plus aria-hidden="true" />
      </DockButton>
      <Divider />
      {/* The same implementation `mod+0` reaches. */}
      <DockButton label="Fit to window" keys={[`${modKey()}0`]} data-testid="fit" onClick={zoom.onFit}>
        <Scan aria-hidden="true" />
      </DockButton>
      {/* Absent, not disabled, where the browser has no fullscreen. */}
      {fullscreen !== null && (
        <DockButton label={fullscreen.active ? "Leave fullscreen" : "Fullscreen"} data-testid="fullscreen" onClick={fullscreen.toggle}>
          {fullscreen.active ? <Minimize2 aria-hidden="true" /> : <Maximize2 aria-hidden="true" />}
        </DockButton>
      )}
    </span>
  );
}

const FramesPanel = forwardRef<
  HTMLElement,
  {
    readonly projectId: string;
    readonly assets: readonly BatchAsset[];
    readonly index: number;
    readonly Noun: string;
    readonly origin: string;
    readonly review: GalleryReview;
    readonly onPick: (index: number) => void;
    readonly onReview?: () => void;
  }
>(function FramesPanel({ projectId, assets, index, Noun, origin, review, onPick, onReview }, ref) {
  const { filter, onFilter, threshold, preLabelRan } = review;
  const grid = useRef<HTMLDivElement>(null);
  const count = assets.length;
  const few = count <= 8;
  const shown = assets.map((asset, at) => ({ asset, at })).filter(({ asset }) => matchesFilter(asset, filter, threshold));
  const settled = assets.filter((asset) => segmentOf(asset.progress) === "done").length;
  const counts = reviewCounts(assets, filter, threshold);
  const chips = activeFilterChips(filter, threshold, (one) => SEGMENT_WORD[one]);
  const classOptions = [...new Set([...review.classNames, ...assets.flatMap((asset) => asset.classes)])];
  const nouns = `${Noun.toLowerCase()}s`;

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>): void {
    const tiles = [...(grid.current?.querySelectorAll<HTMLElement>("[data-frame]") ?? [])];
    const at = tiles.indexOf(event.target as HTMLElement);
    if (at === -1) return;
    // The grid's own column count, read off the layout: the tiles on the first row.
    const columns = Math.max(1, tiles.filter((tile) => tile.offsetTop === tiles[0]?.offsetTop).length);
    const moves: Record<string, number> = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: columns, ArrowUp: -columns };
    let next: HTMLElement | undefined;
    if (event.key in moves) next = tiles[at + (moves[event.key] ?? 0)];
    else if (event.key === "Home") next = tiles[0];
    else if (event.key === "End") next = tiles.at(-1);
    else return;
    // Inside the grid the arrows move the focus, never the frame behind it.
    event.preventDefault();
    event.stopPropagation();
    next?.focus();
  }

  return (
    <section
      ref={ref}
      aria-label={`The job's ${nouns}`}
      data-testid="frame-gallery"
      className="vs-float vs-dock-panel flex flex-col overflow-hidden rounded-[12px] bg-popover text-popover-foreground"
      style={{ "--vs-dock-origin": origin, width: `min(calc(100cqw - 2rem), ${few ? Math.max(count * 136 + 16, 560) : 720}px)` } as CSSProperties}
    >
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 px-3 pt-3 pb-2">
        <span className="text-sm font-medium">{Noun}s</span>
        <span className="text-xs text-muted-foreground tabular-nums" data-testid="frame-settled">
          <span className="font-medium text-foreground">{settled}</span> of {count} settled
        </span>
        <span className="ml-auto flex flex-wrap items-center gap-1">
          <ReviewNextButton target="unsettled" keyName="U" label="Next to review" onNext={review.onNext} />
          <ReviewNextButton target="low-score" keyName="L" label="Next low score" onNext={review.onNext} />
          {counts.bulkConfirmed > 0 && (
            <ReviewNextButton target="bulk-confirmed" keyName={null} label="Next bulk-confirmed" onNext={review.onNext} />
          )}
          {onReview !== undefined && (
            <Button variant="ghost" size="sm" className="h-7 text-xs pointer-coarse:h-10" data-testid="gallery-review" onClick={onReview}>
              Review job
            </Button>
          )}
        </span>
      </div>

      <div role="group" aria-label="Show" className="mx-2.5 mb-2 flex w-fit max-w-full flex-wrap gap-0.5 rounded-[8px] bg-muted p-0.5" data-testid="frame-segments">
        {SEGMENTS.map((one) => {
          const on = one === filter.segment;
          const tally = assets.filter((asset) => inSegment(asset.progress, one)).length;
          return (
            <button
              key={one}
              type="button"
              aria-pressed={on}
              data-testid={`frame-segment-${one}`}
              onClick={() => onFilter({ ...filter, segment: one })}
              className={cn(
                "flex h-6 items-center gap-1 rounded-[6px] px-2 text-xs whitespace-nowrap outline-none transition-[background-color,color,box-shadow] duration-100 ease-out focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:h-10",
                on ? "bg-popover font-medium text-foreground shadow-xs ring-1 ring-foreground/8" : "text-muted-foreground hover:text-foreground",
              )}
            >
              {SEGMENT_WORD[one]}
              <span className="font-normal text-muted-foreground tabular-nums">{tally}</span>
            </button>
          );
        })}
      </div>

      <div className="mx-3 mb-2 flex flex-wrap items-end gap-2" data-testid="frame-filters">
        <FilterField label="Class">
          <select
            className={FIELD}
            aria-label="Class"
            data-testid="frame-filter-class"
            value={filter.labelClass ?? ""}
            onChange={(event) => onFilter({ ...filter, labelClass: event.currentTarget.value === "" ? null : event.currentTarget.value })}
          >
            <option value="">Any class</option>
            {classOptions.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </FilterField>
        <FilterField label="Labels from">
          <select
            className={FIELD}
            aria-label="Labels from"
            data-testid="frame-filter-provenance"
            value={filter.provenance}
            onChange={(event) => onFilter({ ...filter, provenance: event.currentTarget.value as ProvenanceFilter })}
          >
            {PROVENANCES.map((one) => (
              <option key={one} value={one}>
                {one === "bulk" ? `${PROVENANCE_WORD[one]} (${counts.bulkConfirmed})` : PROVENANCE_WORD[one]}
              </option>
            ))}
          </select>
        </FilterField>
        <FilterField label="Model score">
          <select
            className={FIELD}
            aria-label="Model score"
            data-testid="frame-filter-score"
            value={filter.score}
            onChange={(event) => onFilter({ ...filter, score: event.currentTarget.value as ScoreFilter })}
          >
            {SCORES.map((one) => (
              <option key={one} value={one}>
                {SCORE_WORD[one]}
              </option>
            ))}
          </select>
        </FilterField>
        <ThresholdField threshold={threshold} onThreshold={review.onThreshold} />
      </div>
      <p className="mx-3 mb-1.5 text-[11px] text-muted-foreground" data-testid="frame-score-note">
        Model score: {RAW_SCORE_NOTE.toLowerCase()}. A frame whose model labels carry no score is unscored, never low.
      </p>

      <div className="mx-3 mb-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground tabular-nums" data-testid="review-counts">
        <span data-testid="review-count-need">
          <span className="font-medium text-foreground">{counts.needReview}</span> need review
        </span>
        <span data-testid="review-count-low">
          <span className="font-medium text-foreground">{counts.lowScore}</span> low score
        </span>
        <span data-testid="review-count-unscored">
          <span className="font-medium text-foreground">{counts.unscored}</span> unscored
        </span>
        <span data-testid="review-count-bulk">
          <span className="font-medium text-foreground">{counts.bulkConfirmed}</span> bulk-confirmed
        </span>
        <span data-testid="review-count-shown">
          <span className="font-medium text-foreground">{counts.shown}</span> of {counts.total} shown
        </span>
      </div>

      {chips.length > 0 && (
        <div className="mx-3 mb-2 flex flex-wrap items-center gap-1" data-testid="frame-filter-chips">
          {chips.map((chip) => (
            <button
              key={`${chip.key}-${chip.text}`}
              type="button"
              data-testid={`frame-filter-clear-${chip.key}`}
              aria-label={`Clear filter: ${chip.text}`}
              onClick={() => onFilter(clearFilterKey(filter, chip.key))}
              className="flex h-6 items-center gap-1 rounded-[6px] bg-muted px-2 text-xs text-foreground outline-none hover:bg-muted/70 focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:h-10"
            >
              {chip.text}
              <X aria-hidden="true" className="size-3 text-muted-foreground" />
            </button>
          ))}
          <button
            type="button"
            data-testid="frame-filter-clear-all"
            onClick={() => onFilter(NO_FILTER)}
            className="h-6 rounded-[6px] px-2 text-xs text-muted-foreground underline-offset-2 outline-none hover:text-foreground hover:underline focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:h-10"
          >
            Clear filters
          </button>
        </div>
      )}

      <div className="max-h-[min(24rem,calc(100dvh-22rem))] min-h-24 overflow-y-auto overscroll-contain border-t border-border px-1.5 pt-1.5 pb-2">
        <div
          ref={grid}
          role="group"
          aria-label={`${shown.length} of ${count} ${nouns}`}
          onKeyDown={onKeyDown}
          className="grid gap-x-1 gap-y-0.5"
          style={{ gridTemplateColumns: few ? `repeat(${Math.max(count, 2)}, minmax(0, 1fr))` : "repeat(auto-fill, minmax(6.75rem, 1fr))" }}
        >
          {shown.map(({ asset, at }) => (
            <FrameTile
              key={asset.id}
              projectId={projectId}
              asset={asset}
              position={at + 1}
              Noun={Noun}
              current={at === index}
              reasons={reviewReasons(asset, { threshold, preLabelRan }).map((reason) => reason.text)}
              onPick={() => onPick(at)}
            />
          ))}
        </div>
        {shown.length === 0 && (
          <p className="py-6 text-center text-xs text-muted-foreground" data-testid="frame-none">
            {isFiltered({ ...filter, segment: "all" })
              ? `No ${nouns} match these filters.`
              : `No ${nouns} are ${SEGMENT_WORD[filter.segment].toLowerCase()} in this job.`}
          </p>
        )}
      </div>
    </section>
  );
});

const PROVENANCES: readonly ProvenanceFilter[] = ["any", "model", "person", "mixed", "none", "bulk"];
const SCORES: readonly ScoreFilter[] = ["any", "low", "unscored"];

const FIELD =
  "h-7 min-w-0 max-w-40 rounded-md border border-input bg-background px-1.5 text-xs outline-none focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:h-10";

function FilterField({ label, children }: { readonly label: string; readonly children: ReactNode }): JSX.Element {
  return (
    <span className="flex min-w-0 flex-col gap-0.5">
      <span aria-hidden="true" className="text-[11px] text-muted-foreground">
        {label}
      </span>
      {children}
    </span>
  );
}

function ThresholdField({ threshold, onThreshold }: { readonly threshold: number; readonly onThreshold: (threshold: number) => void }): JSX.Element {
  const [text, setText] = useState(() => formatScore(threshold));
  return (
    <FilterField label="Low below">
      <input
        type="number"
        inputMode="decimal"
        min={0}
        max={1}
        step={THRESHOLD_STEP}
        aria-label="Low score threshold"
        title={RAW_SCORE_NOTE}
        data-testid="frame-filter-threshold"
        className={cn(FIELD, "w-20 tabular-nums")}
        value={text}
        onChange={(event) => {
          const raw = event.currentTarget.value;
          setText(raw);
          const value = Number.parseFloat(raw);
          if (Number.isFinite(value) && value >= 0 && value <= 1) onThreshold(clampThreshold(value));
        }}
        onBlur={() => setText(formatScore(threshold))}
        onKeyDown={(event) => event.stopPropagation()}
      />
    </FilterField>
  );
}

function ReviewNextButton({
  target,
  keyName,
  label,
  onNext,
}: {
  readonly target: ReviewTarget;
  readonly keyName: string | null;
  readonly label: string;
  readonly onNext: (target: ReviewTarget) => void;
}): JSX.Element {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button
          variant="outline"
          size="sm"
          className="h-7 gap-1 text-xs pointer-coarse:h-10"
          data-testid={`review-next-${target}`}
          aria-keyshortcuts={keyName ?? undefined}
          onMouseDown={keepCanvasFocus}
          onClick={() => onNext(target)}
        >
          {label}
          {keyName !== null && <Kbd>{keyName}</Kbd>}
        </Button>
      </TooltipTrigger>
      <TooltipContent side="top" sideOffset={8}>
        Saves first, then opens the next matching frame
      </TooltipContent>
    </Tooltip>
  );
}

/**
 * One frame: its picture, then its number and its state — the soft dot and the
 * word — and, while it wants a look, why. **The number is the frame's position
 * in the job and filtering does not change it**, so the grid never disagrees
 * with the stepper about which is "3".
 */
function FrameTile({
  projectId,
  asset,
  position,
  Noun,
  current,
  reasons,
  onPick,
}: {
  readonly projectId: string;
  readonly asset: BatchAsset;
  readonly position: number;
  readonly Noun: string;
  readonly current: boolean;
  readonly reasons: readonly string[];
  readonly onPick: () => void;
}): JSX.Element {
  const word = progressLabel(asset.progress);
  const label = [`${Noun} ${position}, ${word}`, ...reasons].join(". ");
  return (
    <button
      type="button"
      data-frame=""
      data-testid={`frame-${asset.id}`}
      data-tone={progressTone(asset.progress)}
      aria-label={label}
      title={label}
      aria-current={current || undefined}
      onClick={onPick}
      className={cn(
        "group flex min-w-0 flex-col gap-1.5 rounded-[10px] p-1.5 text-left outline-none transition-colors duration-100 ease-out focus-visible:ring-2 focus-visible:ring-ring",
        current ? "bg-muted" : "hover:bg-muted/60",
      )}
    >
      <span
        className={cn(
          "vs-image-outline block aspect-video overflow-hidden rounded-[6px] bg-muted",
          current && "ring-2 ring-foreground/25 ring-offset-2 ring-offset-muted",
        )}
      >
        <AssetThumbnail projectId={projectId} assetId={asset.id} thumbnailHash={asset.thumbnail_hash} alt="" className="size-full object-cover" />
      </span>
      <span className="flex min-w-0 items-center gap-1.5 px-0.5 text-xs leading-4">
        <span className={cn("tabular-nums", current ? "font-medium text-foreground" : "text-foreground/80")}>{position}</span>
        <span aria-hidden="true" className={cn("size-2 shrink-0 rounded-full border-[1.5px]", progressDotClass(asset.progress))} />
        <span className="truncate text-[11px] text-muted-foreground first-letter:uppercase">{word}</span>
      </span>
      {reasons.length > 0 && (
        <span className="truncate px-0.5 text-[11px] leading-4 text-muted-foreground" data-testid="frame-reason">
          {reasons.join(" · ")}
        </span>
      )}
    </button>
  );
}

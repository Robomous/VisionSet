/**
 * The plane itself: one mark per vector, a listbox with one tab stop. The arrows
 * go to the nearest point that way and Page Up / Page Down step through every
 * point, so one the arrows pass over or another point covers is still reachable.
 */

import { memo, useEffect, useMemo, useRef, useState, type JSX, type KeyboardEvent, type MouseEvent, type PointerEvent, type ReactNode } from "react";

import { cn } from "@robomous/ui-core";

import { formatCount } from "../../../lib/format";
import { trunkAssetLabel } from "../../datasetAsset";
import { useProjectAsset, type ProjectionKind, type ProjectionPoint } from "../../analyticsQueries";
import { MAP_HEIGHT, MAP_WIDTH, boxPoints, nearestSpot, pressPoint, pressedSpot, spotsOf, stackOf, stepSpot, type At, type Direction, type Spot } from "./mapPoints";

const REACH_PX = 14;
const DRAG_PX = 4;
const ARROWS: Readonly<Record<string, Direction>> = { ArrowLeft: "left", ArrowRight: "right", ArrowUp: "up", ArrowDown: "down" };

interface Box {
  readonly from: At;
  readonly to: At;
}

export function EmbeddingScatter({
  projectId,
  points,
  kind,
  selected,
  pickedAsset,
  labelClass,
  onSelect,
}: {
  readonly projectId: string;
  readonly points: readonly ProjectionPoint[];
  readonly kind: ProjectionKind;
  readonly selected: readonly string[];
  readonly pickedAsset: string | null;
  /** The class whose points stay full; null where no class dims the others. */
  readonly labelClass: string | null;
  readonly onSelect: (points: readonly string[]) => void;
}): JSX.Element {
  const svg = useRef<SVGSVGElement>(null);
  const press = useRef<At | null>(null);
  const [box, setBox] = useState<Box | null>(null);
  const [active, setActive] = useState<string | null>(null);
  const [hovered, setHovered] = useState<string | null>(null);
  const [ringed, setRinged] = useState<string | null>(null);
  const spots = useMemo(() => spotsOf(points), [points]);
  const chosen = useMemo(() => new Set(selected), [selected]);
  const indexOf = (id: string | null | undefined): number => spots.findIndex((one) => one.id === id);
  const activeAt = indexOf(active);
  const tabStop = activeAt >= 0 ? activeAt : Math.max(0, indexOf(selected[0]));
  const ring = spots[indexOf(ringed)];
  const shown = spots[indexOf(hovered)] ?? spots[activeAt];
  const noun = kind === "asset" ? "image" : "label";

  function place(event: MouseEvent): At & { readonly reach: number } {
    const rect = svg.current?.getBoundingClientRect();
    const scale = rect === undefined || rect.width === 0 ? 1 : MAP_WIDTH / rect.width;
    return { x: (event.clientX - (rect?.left ?? 0)) * scale, y: (event.clientY - (rect?.top ?? 0)) * scale, reach: scale };
  }

  function focusAt(index: number, options?: FocusOptions): void {
    svg.current?.querySelectorAll<SVGElement>('[role="option"]')[index]?.focus(options);
  }

  function choose(id: string, adding: boolean): void {
    setActive(id);
    onSelect(pressPoint(selected, id, adding));
  }

  function onPointerDown(event: PointerEvent<SVGSVGElement>): void {
    if (event.button !== 0 || event.isPrimary === false) return;
    press.current = place(event);
    if (event.pointerType !== "touch") event.currentTarget.setPointerCapture?.(event.pointerId);
  }

  function onPointerMove(event: PointerEvent<SVGSVGElement>): void {
    const at = place(event);
    const from = press.current;
    if (from === null || event.pointerType === "touch") {
      setHovered(nearestSpot(spots, at, REACH_PX * at.reach)?.id ?? null);
      return;
    }
    if (box === null && Math.hypot(at.x - from.x, at.y - from.y) <= DRAG_PX * at.reach) return;
    setHovered(null);
    setBox({ from, to: at });
  }

  function onPointerUp(event: PointerEvent<SVGSVGElement>): void {
    const from = press.current;
    press.current = null;
    setBox(null);
    if (from === null) return;
    const at = place(event);
    if (box !== null) {
      onSelect(boxPoints(spots, from, at, selected, event.shiftKey));
      return;
    }
    const spot = pressedSpot(spots, at, REACH_PX * at.reach, selected, event.shiftKey);
    if (spot === null) return;
    choose(spot.id, event.shiftKey);
    focusAt(spots.indexOf(spot), { preventScroll: true });
  }

  function onPointerCancel(): void {
    press.current = null;
    setBox(null);
  }

  /** A screen reader's press carries no position and no pointer events. */
  function onClick(event: MouseEvent<SVGSVGElement>): void {
    const id = event.detail === 0 ? optionId(event.target) : null;
    if (id !== null) choose(id, event.shiftKey);
  }

  function onKeyDown(event: KeyboardEvent<SVGSVGElement>): void {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    const at = indexOf(optionId(event.target));
    const here = spots[at];
    if (here === undefined) return;
    const last = spots.length - 1;
    const direction = ARROWS[event.key];
    const jumps: Record<string, number> = { Home: 0, End: last, PageUp: Math.max(0, at - 1), PageDown: Math.min(last, at + 1) };
    const to = direction === undefined ? jumps[event.key] : stepSpot(spots, at, direction);
    if (to !== undefined) focusAt(to);
    else if (event.key === "Enter" || event.key === " ") choose(here.id, event.shiftKey);
    else if (event.key === "Escape" && selected.length > 0) onSelect([]);
    else return;
    event.preventDefault();
  }

  return (
    <figure className="flex flex-col gap-2">
      <svg
        ref={svg}
        viewBox={`0 0 ${MAP_WIDTH} ${MAP_HEIGHT}`}
        role="listbox"
        aria-multiselectable="true"
        aria-label={`Embedding map, ${formatCount(spots.length)} ${spots.length === 1 ? noun : `${noun}s`}`}
        className="h-auto w-full max-w-2xl cursor-crosshair rounded-md border border-border/70 select-none"
        data-testid="embedding-map-plane"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerCancel}
        onPointerLeave={() => setHovered(null)}
        onClick={onClick}
        onKeyDown={onKeyDown}
        onFocus={(event) => {
          const id = optionId(event.target);
          setActive(id);
          setRinged(event.target.matches(":focus-visible") ? id : null);
        }}
        onBlur={() => setRinged(null)}
      >
        <Marks spots={spots} noun={noun} chosen={chosen} tabStop={tabStop} pickedAsset={pickedAsset} labelClass={labelClass} />
        <g aria-hidden="true" className="pointer-events-none">
          {spots.map((one) => (
            <Emphasis key={one.id} spot={one} selected={chosen.has(one.id)} picked={one.point.asset_id === pickedAsset} hovered={one.id === hovered} />
          ))}
          {ring !== undefined && (
            <g transform={`translate(${ring.x} ${ring.y})`} data-testid="embedding-map-focus">
              <circle r={13} strokeWidth={4} className="fill-none stroke-background" />
              <circle r={13} strokeWidth={1.5} strokeDasharray="3 2" className="fill-none stroke-foreground" />
            </g>
          )}
          {box !== null && (
            <rect
              x={Math.min(box.from.x, box.to.x)}
              y={Math.min(box.from.y, box.to.y)}
              width={Math.abs(box.to.x - box.from.x)}
              height={Math.abs(box.to.y - box.from.y)}
              strokeDasharray="4 3"
              className="fill-foreground/5 stroke-foreground/70"
              data-testid="embedding-map-box"
            />
          )}
        </g>
      </svg>
      <p id="embedding-map-readout" className="min-h-4 truncate text-xs tabular-nums" data-testid="embedding-map-readout">
        {shown === undefined ? (
          <span className="text-muted-foreground">Point at a mark to see what it is.</span>
        ) : (
          <Readout key={shown.id} projectId={projectId} spot={shown} at={spots.indexOf(shown)} count={spots.length} noun={noun} stacked={stackOf(spots, shown).length} />
        )}
      </p>
      <Legend noun={noun} labelClass={labelClass} />
      <p className="text-xs text-pretty text-muted-foreground">
        Click a point, or drag a box around several. Shift+click adds or removes a point, and Shift+drag adds a box. Click again where points overlap to reach the next one. From the keyboard, the arrows move, Page Up and Page Down go
        through every point, Enter selects and Escape clears.
      </p>
    </figure>
  );
}

function optionId(target: EventTarget): string | null {
  return target instanceof Element ? (target.closest('[role="option"]')?.getAttribute("data-point") ?? null) : null;
}

function describe(spot: Spot, at: number, count: number, noun: string): string {
  return `${spot.point.label_class ?? (noun === "image" ? "Image" : "Label")}, point ${formatCount(at + 1)} of ${formatCount(count)}`;
}

/** The marks alone, so moving the pointer over the plane does not draw 500 of them again. */
const Marks = memo(function Marks({
  spots,
  noun,
  chosen,
  tabStop,
  pickedAsset,
  labelClass,
}: {
  readonly spots: readonly Spot[];
  readonly noun: string;
  readonly chosen: ReadonlySet<string>;
  readonly tabStop: number;
  readonly pickedAsset: string | null;
  readonly labelClass: string | null;
}): JSX.Element {
  return (
    <>
      {spots.map((one, index) => {
        const dimmed = labelClass !== null && one.point.label_class !== labelClass;
        const picked = one.point.asset_id === pickedAsset;
        return (
          <g
            key={one.id}
            role="option"
            aria-selected={chosen.has(one.id)}
            aria-label={`${describe(one, index, spots.length, noun)}${dimmed ? ", outside the class filter" : ""}${picked ? ", holds the picked asset" : ""}`}
            aria-describedby={index === tabStop ? "embedding-map-readout" : undefined}
            tabIndex={index === tabStop ? 0 : -1}
            transform={`translate(${one.x} ${one.y})`}
            className="cursor-pointer outline-none"
            data-point={one.id}
            data-dimmed={dimmed || undefined}
            data-holds={picked || undefined}
            data-testid={`embedding-point-${index}`}
          >
            <circle r={dimmed ? 3 : 4} className={cn(dimmed ? "fill-background stroke-muted-foreground/50" : "fill-muted-foreground/80 stroke-background")} />
          </g>
        );
      })}
    </>
  );
});

/** Selected, picked and pointed at, drawn over every mark so none is hidden under a neighbour. */
function Emphasis({ spot, selected, picked, hovered }: { readonly spot: Spot; readonly selected: boolean; readonly picked: boolean; readonly hovered: boolean }): JSX.Element | null {
  if (!selected && !picked && !hovered) return null;
  return (
    <g transform={`translate(${spot.x} ${spot.y})`}>
      {selected && <circle r={6.5} strokeWidth={1.5} className="fill-primary stroke-background" />}
      {picked && <circle r={9.5} strokeWidth={2} className="fill-none stroke-foreground" />}
      {hovered && !selected && <circle r={6.5} strokeWidth={1.5} className="fill-none stroke-foreground/60" />}
    </g>
  );
}

function Legend({ noun, labelClass }: { readonly noun: string; readonly labelClass: string | null }): JSX.Element {
  return (
    <ul aria-label="What the marks mean" className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground" data-testid="embedding-map-legend">
      <Key words={labelClass === null ? `One ${noun}` : `Labeled ${labelClass}`}>
        <circle r={4} className="fill-muted-foreground/80" />
      </Key>
      {labelClass !== null && (
        <Key words="Another class">
          <circle r={3} className="fill-background stroke-muted-foreground/50" />
        </Key>
      )}
      <Key words="Selected">
        <circle r={6.5} className="fill-primary" />
      </Key>
      <Key words="Of the picked asset">
        <circle r={4} className="fill-muted-foreground/80" />
        <circle r={9} strokeWidth={2} className="fill-none stroke-foreground" />
      </Key>
    </ul>
  );
}

function Key({ words, children }: { readonly words: string; readonly children: ReactNode }): JSX.Element {
  return (
    <li className="flex items-center gap-1.5">
      <svg aria-hidden="true" viewBox="-11 -11 22 22" className="size-5 shrink-0">
        {children}
      </svg>
      {words}
    </li>
  );
}

function Readout({
  projectId,
  spot,
  at,
  count,
  noun,
  stacked,
}: {
  readonly projectId: string;
  readonly spot: Spot;
  readonly at: number;
  readonly count: number;
  readonly noun: string;
  readonly stacked: number;
}): JSX.Element {
  // The pointer crosses many points on its way to one: only a point it rests on is read.
  const [rested, setRested] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setRested(true), 150);
    return () => clearTimeout(timer);
  }, []);
  return (
    <>
      {describe(spot, at, count, noun)}
      {rested && <AssetName projectId={projectId} assetId={spot.point.asset_id} />}
      {stacked > 1 && ` · ${formatCount(stacked)} points overlap here`}
    </>
  );
}

function AssetName({ projectId, assetId }: { readonly projectId: string; readonly assetId: string }): JSX.Element | null {
  const asset = useProjectAsset(projectId, assetId);
  return asset.data === undefined ? null : <span className="font-mono"> · {trunkAssetLabel(asset.data)}</span>;
}

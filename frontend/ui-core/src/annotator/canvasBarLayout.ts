/**
 * Where a canvas toolbar goes (`CanvasBar`), as arithmetic.
 *
 * Above its subject, centred, clear of the tag that hangs on the subject's
 * corner; below it where there is no room above; kept inside the stage on every
 * side; and never up into the row a queue bar holds at the stage's top. The
 * selected object's bar goes further (`placeObjectBar`): it keeps clear of every
 * drawn chip and leader, and tries the subject's sides before covering one. Placed
 * from the shape's geometry and the stage's transform — `imageToScreen`, the
 * transform the stage draws with — so it needs no DOM read and cannot disagree
 * with what is drawn. The stage's own size is never measured: the horizontal and
 * bottom clamps are CSS against `100%`, which resolves on the stage itself.
 */

import { TAG_RISE_PX } from "@visionset/annotator/react";
import { imageToScreen, obbExtent, polygonBbox, type Geometry, type Viewport } from "@visionset/annotator";

/** A bar's height: a 28px button and two pixels of padding either side. */
export const BAR_PX = 32;

/** One button's side, the gap between two, and a divider with its margins. */
export const BUTTON_PX = 28;
export const GAP_PX = 2;
export const DIVIDER_PX = 9;

/** The stage inset every bar keeps. */
const INSET_PX = 8;

/** The queue bar's distance from the stage's top. */
export const QUEUE_TOP_PX = 12;

/** Where a shape-anchored bar may rise to: below the queue bar's row when one is up. */
export function barCeiling(queue: boolean): number {
  return queue ? QUEUE_TOP_PX + BAR_PX + INSET_PX : INSET_PX;
}

/**
 * How far clear of its subject a bar sits: the reach of the chip that floats
 * above it — its leader and the chip, `TAG_RISE_PX` — and a little air, so a bar
 * never lands on the name of the thing it acts on. 34px.
 */
const CLEARANCE_PX = TAG_RISE_PX + 6;

/** A shape's extent on screen, relative to the stage. `null` for a tag, which is drawn nowhere. */
export function screenExtent(
  geometry: Geometry,
  view: Viewport,
): { readonly x: number; readonly y: number; readonly width: number; readonly height: number } | null {
  const box =
    geometry.type === "bbox"
      ? geometry
      : geometry.type === "obb"
        ? obbExtent(geometry)
        : geometry.type === "polygon" || geometry.type === "polyline"
          ? polygonBbox(geometry)
          : null;
  if (box === null) return null;
  const [left, top] = imageToScreen(view, [box.x, box.y]);
  const [right, bottom] = imageToScreen(view, [box.x + box.width, box.y + box.height]);
  return { x: left, y: top, width: right - left, height: bottom - top };
}

export interface BarPlacement {
  readonly left: string;
  readonly top: string;
  readonly side: "above" | "below";
}

/** Above the subject and centred, or below it where the ceiling leaves no room. */
export function placeBar(
  extent: { readonly x: number; readonly y: number; readonly width: number; readonly height: number },
  width: number,
  ceiling: number,
): BarPlacement {
  const above = extent.y - CLEARANCE_PX - BAR_PX;
  const side = above >= ceiling ? "above" : "below";
  const x = extent.x + extent.width / 2 - width / 2;
  const y = side === "above" ? above : extent.y + extent.height + CLEARANCE_PX;
  return {
    left: `clamp(${INSET_PX}px, ${x}px, calc(100% - ${width + INSET_PX}px))`,
    top: `clamp(${ceiling}px, ${y}px, calc(100% - ${BAR_PX + INSET_PX}px))`,
    side,
  };
}

/**
 * Where a subject-anchored bar sits, as numbers rather than CSS: the same
 * arithmetic as {@link placeBar}, before the stage's clamps. For a caller that
 * has to keep something clear of the bar (the suggest tool's wait chip).
 */
export function barBox(
  extent: { readonly x: number; readonly y: number; readonly width: number; readonly height: number },
  width: number,
  ceiling: number,
): { readonly x: number; readonly y: number; readonly width: number; readonly height: number } {
  const above = extent.y - CLEARANCE_PX - BAR_PX;
  const y = above >= ceiling ? above : extent.y + extent.height + CLEARANCE_PX;
  return { x: extent.x + extent.width / 2 - width / 2, y, width, height: BAR_PX };
}

/** A rectangle on the stage, in screen pixels. */
export interface StageRect {
  readonly x: number;
  readonly y: number;
  readonly width: number;
  readonly height: number;
}

/** Which side of its subject an object bar went to. */
export type ObjectBarSide = "above" | "below" | "right" | "left";

export interface ObjectBarPlacement {
  readonly left: number;
  readonly top: number;
  readonly side: ObjectBarSide;
}

export interface ObjectBarSurroundings {
  /** The subject's extent on the stage. */
  readonly extent: StageRect;
  readonly width: number;
  /** The highest a bar may rise: `barCeiling`. */
  readonly ceiling: number;
  readonly stage: { readonly width: number; readonly height: number };
  /** The subject's own chip and leader, wherever the tag layout put them — climbed or under. */
  readonly own: readonly StageRect[];
  /** Every other drawn chip and leader. */
  readonly others: readonly StageRect[];
}

/** The air between a bar and the reach of its subject's chip, and between a bar and a side of its subject. */
const CHIP_AIR_PX = 6;
const SIDE_GAP_PX = 8;

function area(a: StageRect, b: StageRect): number {
  const w = Math.min(a.x + a.width, b.x + b.width) - Math.max(a.x, b.x);
  const h = Math.min(a.y + a.height, b.y + b.height) - Math.max(a.y, b.y);
  return w > 0 && h > 0 ? w * h : 0;
}

/**
 * Where the selected object's bar goes, clear of **every** drawn chip and leader,
 * its subject's own included wherever the layout put it.
 *
 * Tried in order: above the subject and centred, clear of its own chip even when
 * that chip climbed its leader; below it, clear of a chip hanging there; then to
 * its right and to its left, level with its middle. Each is kept inside the stage
 * across its free axis (a bar above may slide sideways, not down onto the
 * subject). The first that fits the stage and covers no chip wins; with none, the
 * one covering the least, so a crowded frame still gets its bar and loses as
 * little of its names as it can.
 */
export function placeObjectBar(around: ObjectBarSurroundings): ObjectBarPlacement {
  const { extent, width, ceiling, stage, own, others } = around;
  const bottom = extent.y + extent.height;
  const reachTop = own.reduce((top, one) => Math.min(top, one.y), extent.y);
  const reachBottom = own.reduce((low, one) => Math.max(low, one.y + one.height), bottom);
  const maxLeft = stage.width - width - INSET_PX;
  const maxTop = stage.height - BAR_PX - INSET_PX;
  const clamp = (value: number, low: number, high: number): number => Math.max(low, Math.min(value, Math.max(low, high)));
  const centred = clamp(extent.x + extent.width / 2 - width / 2, INSET_PX, maxLeft);
  const level = clamp(extent.y + extent.height / 2 - BAR_PX / 2, ceiling, maxTop);
  const tries: readonly ObjectBarPlacement[] = [
    { side: "above", left: centred, top: Math.min(extent.y - CLEARANCE_PX, reachTop - CHIP_AIR_PX) - BAR_PX },
    { side: "below", left: centred, top: Math.max(bottom + CLEARANCE_PX, reachBottom + CHIP_AIR_PX) },
    { side: "right", left: extent.x + extent.width + SIDE_GAP_PX, top: level },
    { side: "left", left: extent.x - SIDE_GAP_PX - width, top: level },
  ];
  const fits = (one: ObjectBarPlacement): boolean => one.left >= INSET_PX && one.left <= maxLeft && one.top >= ceiling && one.top <= maxTop;
  const covered = (one: ObjectBarPlacement): number => {
    const bar = { x: one.left, y: one.top, width, height: BAR_PX };
    return [...own, ...others].reduce((sum, rect) => sum + area(bar, rect), 0);
  };
  const free = tries.find((one) => fits(one) && covered(one) === 0);
  if (free !== undefined) return free;
  // Nowhere clear: every spot pulled into the stage, and the one covering least.
  let best: ObjectBarPlacement | null = null;
  let least = Infinity;
  for (const one of tries) {
    const kept = { ...one, left: clamp(one.left, INSET_PX, maxLeft), top: clamp(one.top, ceiling, maxTop) };
    const cost = covered(kept) + area({ x: kept.left, y: kept.top, width, height: BAR_PX }, extent);
    if (cost < least) {
      least = cost;
      best = kept;
    }
  }
  return best ?? tries[0]!;
}

/** The object bar's class button: a swatch and a chevron, wider than an icon button. */
const CLASS_BUTTON_PX = 40;

/** What the object bar holds, as widths: the class (or the lock), attributes, a divider, hide, delete. */
export function objectBarParts(readOnly: boolean, attributes: boolean): readonly number[] {
  return [
    readOnly ? BUTTON_PX : CLASS_BUTTON_PX,
    ...(attributes ? [BUTTON_PX] : []),
    DIVIDER_PX,
    BUTTON_PX,
    ...(readOnly ? [] : [BUTTON_PX]),
  ];
}

/** A bar's width from what it holds: buttons, wider parts and dividers. */
export function barWidth(parts: readonly number[]): number {
  return 2 * GAP_PX + parts.reduce((sum, one) => sum + one, 0) + Math.max(0, parts.length - 1) * GAP_PX;
}


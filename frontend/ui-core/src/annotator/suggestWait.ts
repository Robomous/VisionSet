/**
 * The arithmetic and the words behind `CanvasSuggestionWait`: which region of the
 * stage a model is reading, in screen pixels, what the chip says about it, and
 * where the chip goes so it covers no tag and no bar. Pure, so the rules are
 * tested without a browser and the component file holds only the component.
 */

import {
  imageToScreen,
  isDetection,
  selectedAnnotations,
  type AnnotationDocument,
  type Selection,
  type SuggestionState,
  type Viewport,
} from "@visionset/annotator";
import { DOT_X_PX, TAG_RISE_PX, shapeTagRects } from "@visionset/annotator/react";

import {
  BAR_PX,
  BUTTON_PX,
  DIVIDER_PX,
  QUEUE_TOP_PX,
  barBox,
  barCeiling,
  barWidth,
  objectBarParts,
  screenExtent,
} from "./canvasBarLayout";

/** Half the side of a click's neighbourhood, in screen pixels. */
export const CLICK_REACH_PX = 96;

/** Air around a held proposal's box on a refine, in screen pixels. */
const REFINE_AIR_PX = 16;

/** A rectangle on the stage, in screen pixels. */
export interface ScreenRect {
  readonly x: number;
  readonly y: number;
  readonly width: number;
  readonly height: number;
}

/** What is being searched: the frame for Detect all, the click's neighbourhood, or the held proposal. */
export function searchRegion(
  session: SuggestionState,
  view: Viewport,
  asset: { readonly width: number; readonly height: number },
): ScreenRect | null {
  const [left, top] = imageToScreen(view, [0, 0]);
  const [right, bottom] = imageToScreen(view, [asset.width, asset.height]);
  const frame = { x: left, y: top, width: right - left, height: bottom - top };
  if (isDetection(session)) return frame;
  const held = session.suggestions[0];
  const extent = held === undefined ? null : screenExtent(held.geometry, view);
  if (extent !== null) {
    return clip(
      {
        x: extent.x - REFINE_AIR_PX,
        y: extent.y - REFINE_AIR_PX,
        width: extent.width + 2 * REFINE_AIR_PX,
        height: extent.height + 2 * REFINE_AIR_PX,
      },
      frame,
    );
  }
  const last = session.points[session.points.length - 1];
  if (last === undefined) return null;
  const [x, y] = imageToScreen(view, last.point);
  return clip(
    { x: x - CLICK_REACH_PX, y: y - CLICK_REACH_PX, width: 2 * CLICK_REACH_PX, height: 2 * CLICK_REACH_PX },
    frame,
  );
}

function clip(rect: ScreenRect, frame: ScreenRect): ScreenRect | null {
  const x = Math.max(rect.x, frame.x);
  const y = Math.max(rect.y, frame.y);
  const width = Math.min(rect.x + rect.width, frame.x + frame.width) - x;
  const height = Math.min(rect.y + rect.height, frame.y + frame.height) - y;
  return width <= 0 || height <= 0 ? null : { x, y, width, height };
}

/** The chip's words: the phrase, and once the wait is long, why. */
export function waitWords(session: SuggestionState, escalated: boolean): { readonly phrase: string; readonly reason: string | null } {
  const detection = isDetection(session);
  if (escalated) {
    return {
      phrase: "Still looking…",
      reason: detection
        ? "Detect all reads the whole frame, so it takes longer than a click."
        : "The first click on a frame is the slow one — refining after it is quick.",
    };
  }
  return {
    phrase: detection ? `Detecting every “${session.labelClass ?? ""}”…` : "Looking at that…",
    reason: null,
  };
}

/** The chip's size, estimated from its words rather than measured — see `chipSize`. */
export interface ChipSize {
  readonly width: number;
  readonly height: number;
}

/** The chip's widest (`max-w-64`), and its heights with one line and with the reason. */
const CHIP_MAX_PX = 256;
const CHIP_LINE_PX = 28;
const CHIP_REASONED_PX = 64;

/**
 * How big the chip will be: the phrase at 12px medium, its swatch, gap and
 * padding — a generous estimate, so a chip placed by it never lands a pixel onto
 * a tag it was meant to miss. With a reason it wraps at its widest.
 */
export function chipSize(phrase: string, reason: string | null): ChipSize {
  if (reason !== null) return { width: CHIP_MAX_PX, height: CHIP_REASONED_PX };
  let text = 0;
  for (const char of phrase) text += /[ilj.,·'|!“”]/.test(char) ? 3.4 : /[mwMW]/.test(char) ? 9.5 : 6.8;
  return { width: Math.min(CHIP_MAX_PX, Math.ceil(text) + 8 + 6 + 20 + 4), height: CHIP_LINE_PX };
}

/** Where the chip sits relative to the region — and so the side it grows from. */
export type ChipSide = "below" | "above" | "right" | "left" | "top" | "bottom";

export interface ChipPlacement {
  /** Its top-left corner on the stage, in screen pixels. */
  readonly x: number;
  readonly y: number;
  readonly side: ChipSide;
}

/** The clear space the chip keeps from the region and from what it avoids. */
const CHIP_GAP_PX = 8;

/** The stage inset the chip keeps, as the bars do. */
const CHIP_INSET_PX = 8;

function overlapArea(a: ScreenRect, b: ScreenRect, gap: number): number {
  const width = Math.min(a.x + a.width + gap, b.x + b.width) - Math.max(a.x - gap, b.x);
  const height = Math.min(a.y + a.height + gap, b.y + b.height) - Math.max(a.y - gap, b.y);
  return width <= 0 || height <= 0 ? 0 : width * height;
}

/**
 * Where the chip goes: the first of a short list of spots around the region that
 * covers nothing it must keep clear of — the shapes' tags, the canvas's bars,
 * and, for a click, the region itself — kept inside the stage.
 *
 * For a click the spots are below the region, centred (the reading order: the
 * object, then what is happening to it), above it, to its right and to its left,
 * then below and above again slid a half-chip either way. For Detect all, whose
 * region is the whole frame, they are inside it along its top and then its
 * bottom edge, centred and at the quarters. Where every spot covers something,
 * the one covering least wins, earliest first, so the chip always says the words.
 *
 * `stage` is `null` before the stage has been measured; the spots are then only
 * kept off the stage's top and left, and the layer's own overflow does the rest.
 */
export function placeChip(
  region: ScreenRect,
  kind: "click" | "frame",
  chip: ChipSize,
  stage: { readonly width: number; readonly height: number } | null,
  avoid: readonly ScreenRect[],
): ChipPlacement {
  const { width: w, height: h } = chip;
  const centre = region.x + region.width / 2 - w / 2;
  const middle = region.y + region.height / 2 - h / 2;
  const spots: readonly ChipPlacement[] =
    kind === "click"
      ? [
          { x: centre, y: region.y + region.height + CHIP_GAP_PX, side: "below" },
          { x: centre, y: region.y - CHIP_GAP_PX - h, side: "above" },
          { x: region.x + region.width + CHIP_GAP_PX, y: middle, side: "right" },
          { x: region.x - CHIP_GAP_PX - w, y: middle, side: "left" },
          { x: centre - w / 2, y: region.y + region.height + CHIP_GAP_PX, side: "below" },
          { x: centre + w / 2, y: region.y + region.height + CHIP_GAP_PX, side: "below" },
          { x: centre - w / 2, y: region.y - CHIP_GAP_PX - h, side: "above" },
          { x: centre + w / 2, y: region.y - CHIP_GAP_PX - h, side: "above" },
        ]
      : (["top", "bottom"] as const).flatMap((side) =>
          [0.5, 0.25, 0.75].map((at) => ({
            x: region.x + region.width * at - w / 2,
            y: side === "top" ? region.y + 12 : region.y + region.height - 12 - h,
            side,
          })),
        );
  const kept = spots.map((spot) => clampToStage(spot, chip, stage));
  const obstacles = kind === "click" ? [...avoid, region] : avoid;
  let best = kept[0] ?? { x: centre, y: region.y, side: "below" as const };
  let least = Number.POSITIVE_INFINITY;
  for (const spot of kept) {
    const rect = { x: spot.x, y: spot.y, width: w, height: h };
    const covered = obstacles.reduce((sum, one) => sum + overlapArea(rect, one, CHIP_GAP_PX / 2), 0);
    if (covered === 0) return spot;
    if (covered < least) {
      least = covered;
      best = spot;
    }
  }
  return best;
}

function clampToStage(
  spot: ChipPlacement,
  chip: ChipSize,
  stage: { readonly width: number; readonly height: number } | null,
): ChipPlacement {
  const right = stage === null || stage.width <= 0 ? Number.POSITIVE_INFINITY : stage.width - chip.width - CHIP_INSET_PX;
  const bottom = stage === null || stage.height <= 0 ? Number.POSITIVE_INFINITY : stage.height - chip.height - CHIP_INSET_PX;
  return {
    ...spot,
    x: Math.max(CHIP_INSET_PX, Math.min(spot.x, right)),
    y: Math.max(CHIP_INSET_PX, Math.min(spot.y, bottom)),
  };
}

/** What is on the stage while a model is asked, that the chip must keep clear of. */
export interface WaitSurroundings {
  readonly session: SuggestionState;
  readonly view: Viewport;
  readonly document: AnnotationDocument;
  readonly selection: Selection;
  readonly hiddenIds: ReadonlySet<string>;
  readonly readOnly: boolean;
  readonly stage: { readonly width: number; readonly height: number } | null;
}

/** A held proposal's review bar: its confidence, a divider, Accept and Discard. */
const REVIEW_BAR_PX = barWidth([40, DIVIDER_PX, BUTTON_PX, BUTTON_PX]);

/** The queue bar: the count, a divider, Accept the chosen and Discard all. */
const QUEUE_BAR_PX = barWidth([60, DIVIDER_PX, BUTTON_PX, BUTTON_PX]);

/** A proposal's chip, at its widest: ✦, the class and the confidence. */
const PROPOSAL_TAG_PX = 120;

/**
 * Every rectangle the chip must not cover, on the stage in screen pixels: each
 * shape's chip and leader where the tag layer puts them (`shapeTagRects`, the
 * same pure layout, not a DOM read), the selected object's bar, and a held
 * proposal's chip with its leader, review
 * bar and — with several — the queue bar. Bars are taken at their widest, so a
 * guess errs towards more room.
 */
export function waitObstacles(around: WaitSurroundings): readonly ScreenRect[] {
  const { session, view, document, selection, hiddenIds, readOnly, stage } = around;
  const [frameX, frameY] = imageToScreen(view, [0, 0]);
  const rects: ScreenRect[] = shapeTagRects({ document, selection, hiddenIds }, view.zoom).map((tag) => ({
    x: frameX + tag.x,
    y: frameY + tag.y,
    width: tag.w,
    height: tag.h,
  }));
  const several = session.suggestions.length > 1;
  const selected = selectedAnnotations(document, selection);
  const subject = selected.length === 1 ? selected[0] : undefined;
  const subjectExtent = subject === undefined ? null : screenExtent(subject.geometry, view);
  if (subjectExtent !== null) {
    rects.push(barBox(subjectExtent, barWidth(objectBarParts(readOnly, true)), barCeiling(several)));
  }
  const held = session.suggestions[0];
  const heldExtent = held === undefined ? null : screenExtent(held.geometry, view);
  if (heldExtent !== null) {
    // Its chip floats up its leader from the top-left corner, the dot's width to the left.
    rects.push({ x: heldExtent.x - DOT_X_PX, y: heldExtent.y - TAG_RISE_PX, width: PROPOSAL_TAG_PX, height: TAG_RISE_PX });
    rects.push(barBox(heldExtent, REVIEW_BAR_PX, barCeiling(several)));
  }
  if (several && stage !== null) {
    rects.push({ x: stage.width / 2 - QUEUE_BAR_PX / 2, y: QUEUE_TOP_PX, width: QUEUE_BAR_PX, height: BAR_PX });
  }
  return rects;
}

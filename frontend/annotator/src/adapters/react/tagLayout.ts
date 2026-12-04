/**
 * Where each shape's tag goes. Pure arithmetic in screen pixels, so the rule can
 * be read and tested without a browser.
 *
 * A tag is a chip that floats above its shape, tied to the shape's top-left
 * corner by a short leader. When two chips would collide the later one first
 * collapses to its number on the same spot (a short chip close to its corner
 * beats a long one far away), then climbs: each step lifts it one chip-height
 * further up the same leader, which may pass behind the chip it climbed over —
 * every leader is drawn beneath every chip. Only when no step is free does it go under the
 * shape, hanging from the shape's bottom-left corner — and only where that spot
 * covers **no other shape**: a chip parked on a neighbour's box reads as that
 * neighbour's name, which is the one mistake a label must not make. Nowhere free
 * at all, it takes its corner collapsed and may overlap another chip, because a
 * missing name would leave one shape unnamed on a canvas where every other one
 * has one. A `droppable` chip (an unselected object in a crowd) is left out
 * instead, so the crowd shows the names that fit rather than a pile; every name
 * stays in the objects list.
 *
 * Priority is the order of the requests: the caller puts the selected shape and
 * the focused suggestion first, so the chip a person is looking at keeps its spot.
 *
 * ## What a placement says, and why it is not a position
 *
 * The answer is a **side, a compact flag and a step** — never an x and a y. The
 * tag layer turns those into CSS on elements anchored at an *asset* coordinate,
 * and every screen-pixel part of the position (the chip's height, the leader's
 * run, the dot's offset) rides a transform scaled by the stage's
 * `--vs-tag-scale`. So a wheel notch changes the answer only where the zoom
 * changed a *decision* — a chip that now fits on its step, a pair that no longer
 * collides — and every other tag's props are equal across the notch, which is
 * what lets its `memo` bail out. A position would change on every notch for every
 * tag, the 880-records trap `stageScreenSizes` describes, moved one layer over.
 *
 * Text widths are estimates (`textWidth`), not measurements: the layout must run
 * where there is no canvas to measure with, and it decides collisions with a
 * two-pixel margin that an estimate a pixel or two out of true does not cross.
 */

/** A rectangle in screen pixels, relative to the frame's top-left corner. */
export interface ScreenRect {
  readonly x: number;
  readonly y: number;
  readonly w: number;
  readonly h: number;
}

export interface TagRequest {
  readonly id: string;
  /** The corner the leader starts from, in screen pixels of the frame: the shape's top-left. */
  readonly anchor: readonly [number, number];
  /**
   * The corner a chip hangs from when it goes under the shape: its bottom-left.
   * Defaults to the extent's bottom-left corner.
   */
  readonly under?: readonly [number, number];
  /** The shape's extent in screen pixels — what another shape's chip must not land on. */
  readonly box: ScreenRect;
  /** The chip's width with everything on it, and with its number alone. */
  readonly full: number;
  readonly compact: number;
  readonly height: number;
  /** Left out rather than piled on another chip when nowhere is free. */
  readonly droppable?: boolean;
}

/** `above` the shape, `step` rows up its leader, or `below` it. */
export type TagSide = "above" | "below";

export interface TagPlacement {
  readonly side: TagSide;
  /** Whether only the number (or the confidence) is shown. */
  readonly compact: boolean;
  /** How many chip rows above the shortest leader, from 0. Always 0 below. */
  readonly step: number;
}

/** The leader's shortest run, from the shape's corner to the chip's edge. */
export const LEADER_PX = 8;

/** The clear space two tags keep between them. */
export const TAG_GAP_PX = 2;

/**
 * Where the leader meets the chip, from the chip's left edge: the centre of its
 * class dot (1px border, 5px padding, half an 8px dot). The chip is placed so the
 * leader rises straight into the dot.
 */
export const DOT_X_PX = 10;

/** How many rows a chip climbs before giving up the space above its shape. */
const MAX_STEP = 3;

/** How far one step lifts a chip: its own height and the gap, twice. */
export function stepPx(height: number): number {
  return height + 2 * TAG_GAP_PX;
}

/** The leader's run, from the corner to the chip, for a placement. */
export function leaderPx(placement: TagPlacement, height: number): number {
  return placement.side === "below" ? LEADER_PX : LEADER_PX + placement.step * stepPx(height);
}

/**
 * The zoom the tags are laid out at: the stage's zoom, rounded **down** to a
 * step of √2.
 *
 * Measured on the 220-object bench scene: laid out at the live zoom, each of
 * the first wheel notches out of the fit rewrote 470–540 tag records — at a third
 * of the 4K asset nearly every tag is crowded, so every notch moved some
 * decision and the cascade moved the rest. Stepped, a notch inside a step costs
 * **nothing** (the layer's `zoom` prop does not change, so its `memo` holds) and
 * about one notch in two crosses a step and pays one re-layout. Rounded down
 * because a smaller zoom predicts tags *closer* together than they are on
 * screen: the error only ever compacts a tag that had room, never lets two
 * collide.
 */
export function layoutZoom(zoom: number): number {
  if (!Number.isFinite(zoom) || zoom <= 0) return 1;
  return 2 ** (Math.floor(Math.log2(zoom) * 2) / 2);
}

function overlaps(a: ScreenRect, b: ScreenRect): boolean {
  return (
    a.x < b.x + b.w + TAG_GAP_PX &&
    b.x < a.x + a.w + TAG_GAP_PX &&
    a.y < b.y + b.h + TAG_GAP_PX &&
    b.y < a.y + a.h + TAG_GAP_PX
  );
}

/** Strict overlap, with no gap: a chip touching a neighbour's box is not on it. */
function covers(a: ScreenRect, b: ScreenRect): boolean {
  return a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
}

function underOf(request: TagRequest): readonly [number, number] {
  return request.under ?? [request.box.x, request.box.y + request.box.h];
}

/** Where a chip lands on screen — the same rule the tag layer writes as CSS. */
export function tagRect(request: TagRequest, placement: TagPlacement, frameWidth: number): ScreenRect {
  const h = request.height;
  const w = placement.compact ? request.compact : request.full;
  const [ax, ay] = placement.side === "below" ? underOf(request) : request.anchor;
  const x = Math.max(0, Math.min(ax - DOT_X_PX, frameWidth - w));
  const y = placement.side === "below" ? ay + LEADER_PX : ay - leaderPx(placement, h) - h;
  return { x, y, w, h };
}

/** The leader's run as a thin rectangle, so no other chip parks across it. */
export function leaderRect(request: TagRequest, placement: TagPlacement): ScreenRect {
  const run = leaderPx(placement, request.height);
  const [ax, ay] = placement.side === "below" ? underOf(request) : request.anchor;
  return placement.side === "below" ? { x: ax - 1, y: ay, w: 2, h: run } : { x: ax - 1, y: ay - run, w: 2, h: run };
}

/** The spots to try, best first: up the leader, whole then collapsed, then under the shape. */
function attempts(): readonly TagPlacement[] {
  const list: TagPlacement[] = [
    { side: "above", compact: false, step: 0 },
    { side: "above", compact: true, step: 0 },
    { side: "above", compact: false, step: 1 },
    { side: "above", compact: true, step: 1 },
  ];
  for (let step = 2; step <= MAX_STEP; step += 1) list.push({ side: "above", compact: true, step });
  list.push({ side: "below", compact: false, step: 0 }, { side: "below", compact: true, step: 0 });
  return list;
}

const ATTEMPTS = attempts();

/**
 * Lay out every tag, in priority order: the first request wins its preferred
 * spot. Answers a placement for every request, except a `droppable` one with nowhere free — see the note at the top for
 * what a chip with nowhere free does.
 */
export function layoutTags(
  requests: readonly TagRequest[],
  frameWidth: number,
  frameHeight = Number.POSITIVE_INFINITY,
  keepClear: readonly ScreenRect[] = [],
): ReadonlyMap<string, TagPlacement> {
  // What no chip may cover from the start: the selected shapes' grips. A grip
  // under a chip would still answer a press (the canvas asks for grips first),
  // but a grip nobody can see is a grip nobody presses.
  const placed: ScreenRect[] = [...keepClear];
  const result = new Map<string, TagPlacement>();
  for (const request of requests) {
    const placement = placeOne(request, requests, frameWidth, frameHeight, placed);
    if (placement === null) continue;
    // A placed chip and its leader are both kept clear by the chips after it.
    placed.push(tagRect(request, placement, frameWidth), leaderRect(request, placement));
    result.set(request.id, placement);
  }
  return result;
}

function placeOne(
  request: TagRequest,
  everyone: readonly TagRequest[],
  frameWidth: number,
  frameHeight: number,
  placed: readonly ScreenRect[],
): TagPlacement | null {
  const inFrame = (rect: ScreenRect): boolean => rect.y >= 0 && rect.y + rect.h <= frameHeight;
  const free = (placement: TagPlacement): boolean => {
    const chip = tagRect(request, placement, frameWidth);
    if (!inFrame(chip)) return false;
    // The chip must land clear of every chip and leader already placed. Its own
    // leader may run *behind* a chip below it — the tag layer draws every leader
    // under every chip — which is what lets a chip climb above a neighbour's.
    if (placed.some((other) => overlaps(chip, other))) return false;
    // Under the shape is the one spot that hangs into the picture's subject, so
    // it must be clear of every other shape too.
    if (placement.side === "below") return !everyone.some((other) => other !== request && covers(chip, other.box));
    return true;
  };
  for (const attempt of ATTEMPTS) if (free(attempt)) return attempt;
  if (request.droppable === true) return null;
  const corner: TagPlacement = { side: "above", compact: true, step: 0 };
  return inFrame(tagRect(request, corner, frameWidth)) ? corner : { side: "below", compact: true, step: 0 };
}

/**
 * A tag's text width estimated from its text, in screen pixels: an 11px medium face
 * averages under 6.2px a character and a tabular digit is 6.6. Generous on
 * purpose — an estimate that runs wide leaves a pixel of air, one that runs
 * narrow lets two tags touch.
 */
export function textWidth(text: string): number {
  let width = 0;
  for (const char of text) width += /[0-9%]/.test(char) ? 6.6 : /[ilj.,·'|!]/.test(char) ? 3.2 : /[mwMW]/.test(char) ? 9 : 6.2;
  return Math.ceil(width);
}

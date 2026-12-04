/**
 * What each tag says and how big it is, before it is placed — and, from the same
 * facts and the same `layoutTags`, where every chip lands on screen.
 *
 * Pure, so three readers can ask the same question and get the same answer: the
 * tag layer (`ShapeTags`) draws from it, the canvas asks it which chip is under
 * the pointer (`chipAt` — a chip selects its object), and a host that has to keep
 * something clear of the tags — the suggest tool's wait chip — reads
 * `shapeTagRects` instead of measuring the DOM.
 */

import { bboxHandlePositions } from "../../core/geometry/bbox";
import { obbCorners, obbHandlePositions, obbRotateBase, obbRotateHandle } from "../../core/geometry/obb";
import { ROTATE_HANDLE_OFFSET_PX } from "../../core/geometry/tolerance";
import type { Projected3DLabel } from "../../core/geometry/projection";
import { annotationsInDrawOrder } from "../../core/state/document";
import type { AnnotationDocument } from "../../core/state/document";
import { selectedAnnotations } from "../../core/state/selection";
import type { Selection } from "../../core/state/selection";
import type { Geometry, Point } from "../../core/types";
import { UNCHOSEN_SUGGESTION_MARK, classColor, confidencePercent, objectNumbers, pointsExtent, tagAnchor } from "./paint";
import type { Extent, PaintedSuggestion } from "./paint";
import { LEADER_PX, layoutTags, layoutZoom, leaderRect, tagRect, textWidth } from "./tagLayout";
import type { ScreenRect, TagPlacement, TagRequest } from "./tagLayout";

/** A chip's height, in screen pixels: every kind of tag is one height. */
export const TAG_PX = 20;

/** A suggestion's chip: the same height since chips stopped being solid tags. */
export const SUGGESTION_TAG_PX = TAG_PX;

/**
 * How far above its shape a chip reaches when it has its first spot: the
 * leader's shortest run and the chip. What a bar riding the shape keeps clear of.
 */
export const TAG_RISE_PX = LEADER_PX + TAG_PX;

/** The chip's left inset to its mark (1px border and 5px padding), its right inset, and the gap between its parts. */
export const PAD_PX = 6;
export const PAD_END_PX = 8;
export const PART_GAP_PX = 5;

/** The class dot, and a proposal's ✦ in its place. */
export const DOT_PX = 8;
export const SPARK_PX = 10;

/** A projected 3D label's marks: the bordered "3D" and the lock. */
export const MARK_3D_PX = 18;
export const LOCK_PX = 10;

/** One tag's facts, before it is placed. */
export interface TagFacts {
  readonly request: TagRequest;
  readonly kind: "object" | "overlay" | "suggestion";
  readonly color: string;
  readonly labelClass: string;
  readonly number: number | null;
  /** The corner the leader starts from, and the one a chip under the shape hangs from, in asset pixels. */
  readonly at: Point;
  readonly under: Point;
  readonly suggestion?: PaintedSuggestion;
}

/**
 * Every tag this frame carries, in the order they claim their spots: the
 * selected objects and the focused suggestion first, then the suggestions — a
 * proposal is what somebody is deciding about — then everything else in draw
 * order.
 */
export function tagFacts(
  document: AnnotationDocument,
  selection: Selection,
  hiddenIds: ReadonlySet<string> | undefined,
  skipId: string | null,
  zoom: number,
  suggestions: readonly PaintedSuggestion[],
  overlay: readonly Projected3DLabel[] | undefined,
): readonly TagFacts[] {
  const numbers = objectNumbers(document);
  const classes = new Map(document.schema.classes.map((one) => [one.name, one]));
  const selected: TagFacts[] = [];
  const proposals: TagFacts[] = [];
  const rest: TagFacts[] = [];

  suggestions.forEach((suggestion, index) => {
    const points =
      suggestion.geometry.type === "bbox" ? boxCorners(suggestion.geometry) : suggestion.geometry.points;
    const one = facts(`suggestion-${index}`, "suggestion", points, zoom, suggestion.color, suggestion.labelClass, null, suggestion);
    if (suggestion.focused) proposals.unshift(one);
    else proposals.push(one);
  });
  for (const annotation of annotationsInDrawOrder(document)) {
    const points = outline(annotation.geometry);
    if (points === null || annotation.id === skipId || hiddenIds?.has(annotation.id) === true) continue;
    const color = classColor(classes.get(annotation.label_class), annotation.label_class);
    const one = facts(annotation.id, "object", points, zoom, color, annotation.label_class, numbers.get(annotation.id) ?? null);
    if (selection.has(annotation.id)) selected.push(one);
    else rest.push({ ...one, request: { ...one.request, droppable: true } });
  }
  for (const label of overlay ?? []) {
    if (hiddenIds?.has(label.id) === true) continue;
    const points = label.paths.flatMap((path) => path.points);
    if (points.length === 0) continue;
    const color = classColor(classes.get(label.labelClass), label.labelClass);
    rest.push(facts(`overlay-${label.id}`, "overlay", points, zoom, color, label.labelClass, null));
  }
  return [...selected, ...proposals, ...rest];
}

function facts(
  id: string,
  kind: TagFacts["kind"],
  points: readonly Point[],
  zoom: number,
  color: string,
  labelClass: string,
  number: number | null,
  suggestion?: PaintedSuggestion,
): TagFacts {
  const at = tagAnchor(points);
  const under = bottomAnchor(points);
  const extent: Extent = pointsExtent(points);
  const { full, compact } = widths(kind, labelClass, number, suggestion);
  return {
    request: {
      id,
      anchor: [at[0] * zoom, at[1] * zoom],
      under: [under[0] * zoom, under[1] * zoom],
      box: { x: extent.x * zoom, y: extent.y * zoom, w: extent.width * zoom, h: extent.height * zoom },
      full,
      compact,
      height: TAG_PX,
    },
    kind,
    color,
    labelClass,
    number,
    at,
    under,
    ...(suggestion === undefined ? {} : { suggestion }),
  };
}

/** How wide a chip is with everything on it, and collapsed — the same parts `TagChip` draws. */
function widths(
  kind: TagFacts["kind"],
  labelClass: string,
  number: number | null,
  suggestion: PaintedSuggestion | undefined,
): { readonly full: number; readonly compact: number } {
  const name = textWidth(labelClass) + PART_GAP_PX;
  if (kind === "suggestion") {
    const confidence = suggestion?.confidence ?? null;
    const score = confidence === null ? 0 : textWidth(confidencePercent(confidence)) + PART_GAP_PX;
    const mark = suggestion?.chosen === false ? textWidth(UNCHOSEN_SUGGESTION_MARK) + PART_GAP_PX : 0;
    const chrome = PAD_PX + SPARK_PX + PAD_END_PX;
    return { full: chrome + name + score + mark, compact: chrome + score };
  }
  const chrome = PAD_PX + DOT_PX + PAD_END_PX;
  if (kind === "overlay") {
    const marks = MARK_3D_PX + PART_GAP_PX;
    return { full: chrome + name + marks + LOCK_PX + PART_GAP_PX, compact: chrome + marks };
  }
  const digits = number === null ? 0 : textWidth(String(number)) + PART_GAP_PX;
  return { full: chrome + name + digits, compact: chrome + digits };
}

/** The vertex nearest the bottom-left: where a chip under the shape hangs. A box's bottom-left corner. */
function bottomAnchor(points: readonly Point[]): Point {
  let best: Point = points[0] ?? [0, 0];
  for (const point of points) if (point[1] - point[0] > best[1] - best[0]) best = point;
  return best;
}

function boxCorners(box: { readonly x: number; readonly y: number; readonly width: number; readonly height: number }): readonly Point[] {
  return [
    [box.x, box.y],
    [box.x + box.width, box.y],
    [box.x + box.width, box.y + box.height],
    [box.x, box.y + box.height],
  ];
}

/** The points a tag is placed against, or `null` for a tag — which is not drawn. */
function outline(geometry: Geometry): readonly Point[] | null {
  switch (geometry.type) {
    case "bbox":
      return boxCorners(geometry);
    case "obb":
      return obbCorners(geometry);
    case "polygon":
    case "polyline":
      return geometry.points.length === 0 ? null : geometry.points;
    default:
      return null;
  }
}

/** What the tag layer is fed, minus what only drawing needs. */
export interface ShapeTagInput {
  readonly document: AnnotationDocument;
  readonly selection: Selection;
  readonly hiddenIds: ReadonlySet<string> | undefined;
  readonly skipId?: string | null;
  readonly suggestions?: readonly PaintedSuggestion[];
  readonly overlay?: readonly Projected3DLabel[] | undefined;
}

/** Every tag's facts and where each was placed: what the tag layer draws and the canvas hit-tests. */
export interface TagPlan {
  readonly facts: readonly TagFacts[];
  readonly placements: ReadonlyMap<string, TagPlacement>;
  /** The asset's width, in asset pixels: the right edge a chip is kept inside. */
  readonly frameWidth: number;
}

/**
 * Lay out every tag at `zoom` — which the canvas passes **stepped**
 * (`layoutZoom`), so the plan, and every layer fed it, holds still across a
 * notch inside a step.
 */
export function tagPlan(input: ShapeTagInput, zoom: number): TagPlan {
  const { document, selection, hiddenIds, skipId = null, suggestions = [], overlay } = input;
  const facts = tagFacts(document, selection, hiddenIds, skipId, zoom, suggestions, overlay);
  const placements = layoutTags(
    facts.map((one) => one.request),
    document.asset.width * zoom,
    document.asset.height * zoom,
    gripRects(document, selection, hiddenIds, zoom),
  );
  return { facts, placements, frameWidth: document.asset.width };
}

/**
 * A grip's reach on screen: the largest grip's radius (the rotation grip's 5.5).
 * The layout's own two-pixel gap is the air — and it is what keeps a selected
 * box's own chip on its first step: the corner grip under its leader ends 7.5px
 * above the corner, and the chip starts 8px above it.
 */
const GRIP_REACH_PX = 5.5;

/**
 * Where the selected shapes' grips are, in screen pixels at `zoom`: the resize
 * grips, a rotated box's rotation grip and its stem, a polygon's or a path's
 * vertices. No chip is placed over them.
 */
function gripRects(
  document: AnnotationDocument,
  selection: Selection,
  hiddenIds: ReadonlySet<string> | undefined,
  zoom: number,
): readonly ScreenRect[] {
  const rects: ScreenRect[] = [];
  const around = ([x, y]: Point): ScreenRect => ({
    x: x * zoom - GRIP_REACH_PX,
    y: y * zoom - GRIP_REACH_PX,
    w: 2 * GRIP_REACH_PX,
    h: 2 * GRIP_REACH_PX,
  });
  for (const annotation of selectedAnnotations(document, selection)) {
    if (hiddenIds?.has(annotation.id) === true) continue;
    const geometry = annotation.geometry;
    if (geometry.type === "bbox") rects.push(...Object.values(bboxHandlePositions(geometry)).map(around));
    else if (geometry.type === "obb") {
      rects.push(...Object.values(obbHandlePositions(geometry)).map(around));
      const grip = obbRotateHandle(geometry, ROTATE_HANDLE_OFFSET_PX / zoom);
      const base = obbRotateBase(geometry);
      rects.push(around(grip), {
        x: Math.min(grip[0], base[0]) * zoom - 2,
        y: Math.min(grip[1], base[1]) * zoom - 2,
        w: Math.abs(grip[0] - base[0]) * zoom + 4,
        h: Math.abs(grip[1] - base[1]) * zoom + 4,
      });
    } else if (geometry.type === "polygon" || geometry.type === "polyline") rects.push(...geometry.points.map(around));
  }
  return rects;
}

/** A fact's request re-measured at the live zoom: its anchors move, its chip does not grow. */
function liveRequest(fact: TagFacts, zoom: number): TagRequest {
  return {
    ...fact.request,
    anchor: [fact.at[0] * zoom, fact.at[1] * zoom],
    under: [fact.under[0] * zoom, fact.under[1] * zoom],
  };
}

/** One placed chip at the live zoom, in screen pixels from the frame's top-left corner. */
export function chipRect(plan: TagPlan, fact: TagFacts, zoom: number): ScreenRect | null {
  const placement = plan.placements.get(fact.request.id);
  if (placement === undefined) return null;
  return tagRect(liveRequest(fact, zoom), placement, plan.frameWidth * zoom);
}

/**
 * The chip under a point, as screen pixels from the frame's top-left corner, or
 * `null`. The last drawn wins, as on screen. Only an **object's** chip answers:
 * a proposal's and a projected 3D label's name nothing a press could select.
 */
export function chipAt(plan: TagPlan, zoom: number, x: number, y: number): TagFacts | null {
  for (let index = plan.facts.length - 1; index >= 0; index -= 1) {
    const fact = plan.facts[index]!;
    if (fact.kind !== "object") continue;
    const rect = chipRect(plan, fact, zoom);
    if (rect !== null && x >= rect.x && x <= rect.x + rect.w && y >= rect.y && y <= rect.y + rect.h) return fact;
  }
  return null;
}

/**
 * Every chip's rectangle at `zoom`, and its leader's, in screen pixels relative
 * to the frame's top-left corner — what the tag layer draws, computed rather than
 * measured.
 *
 * The *decisions* are taken at `layoutZoom(zoom)`, exactly as the canvas hands
 * the tag layer, and then placed at the live zoom, because that is where the
 * tag layer draws them: anchored at an asset coordinate, screen-sized.
 */
export function shapeTagRects(input: ShapeTagInput, zoom: number): readonly ScreenRect[] {
  return placedTags(input, zoom).flatMap((one) => [one.chip, one.leader]);
}

/** One drawn tag on screen: whose it is, its chip and its leader's run. */
export interface PlacedTag {
  /** The annotation's id; a proposal's `suggestion-<n>`, a projected label's `overlay-<id>`. */
  readonly id: string;
  readonly chip: ScreenRect;
  readonly leader: ScreenRect;
}

/**
 * Every drawn tag at `zoom`, with whose it is, in screen pixels from the frame's
 * top-left corner — what a bar riding a shape keeps clear of, its own tag
 * included, wherever the layout put it.
 */
export function placedTags(input: ShapeTagInput, zoom: number): readonly PlacedTag[] {
  const plan = tagPlan(input, layoutZoom(zoom));
  const out: PlacedTag[] = [];
  for (const fact of plan.facts) {
    const placement = plan.placements.get(fact.request.id);
    if (placement === undefined) continue;
    const live = liveRequest(fact, zoom);
    out.push({ id: fact.request.id, chip: tagRect(live, placement, plan.frameWidth * zoom), leader: leaderRect(live, placement) });
  }
  return out;
}

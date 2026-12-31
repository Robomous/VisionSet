/**
 * Engine state → a draw list. Pure, so the interesting half of the renderer can
 * be tested without rendering anything.
 *
 * The components in this directory are wiring: refs, handlers, JSX. Everything
 * they would otherwise decide inline lives here instead — what is drawn, in what
 * order, in what colour, at what thickness — which is what leaves the `.tsx`
 * files thin enough that reading them is the review.
 *
 * ## Every screen measurement is divided by the zoom, in exactly one place
 *
 * The `<svg>` is laid out at the asset's native size inside a scaled wrapper, so
 * an SVG user unit **is** an asset pixel. A 2-pixel stroke asked for as `2` is
 * therefore 2 *asset* pixels — half a hair at 8× zoom and a slab at 10%. Every
 * thickness, radius and font size goes through `screenPx`.
 *
 * That is the hit-testing rule pointed at rendering. v1
 * compared an asset-pixel distance *against* a screen-pixel constant, making its
 * grab radius 4.5 screen pixels at 30% zoom; drawing has the identical trap with
 * the identical fix, and it is the easiest thing in this task to get backwards
 * because a 2-pixel stroke looks correct at 100% either way.
 *
 * ## The committed layer skips what a drag is holding, and skips it by *id*
 *
 * `AnnotatorStore.stage` leaves the committed document untouched and moves only
 * the preview, so during a move the annotation exists in *both* — once where it
 * was and once where the pointer is. The committed layer therefore takes a
 * `skipId`, and `editedId` reads it off the interaction state.
 *
 * That it is a `string | null` rather than a set of ids is the whole of
 * acceptance criterion 2. React's `memo` compares props with `Object.is`, so a
 * freshly allocated `Set` — however correct, and however small — is a new prop on
 * every pointer-move and defeats the bail-out entirely. A string is the same
 * string. Diffing the committed document against the preview would have the same
 * defect for the same reason, which is why the answer is read off the state.
 *
 * One id and not many because the machine holds one gesture at a time:
 * `events.ts` says so ("there is no pointer id ... a second `pointer-down`
 * arriving mid-gesture is ignored"), and the three drag states each name exactly
 * one annotation.
 */

import { normalizeBbox } from "../../core/geometry/bbox";
import { annotationsInDrawOrder } from "../../core/state/document";
import type { AnnotationDocument } from "../../core/state/document";
import { EMPTY_SELECTION } from "../../core/state/selection";
import type { Selection } from "../../core/state/selection";
import type { VertexRef } from "../../core/state/store";
import type { InteractionState } from "../../core/interaction/state";
import type { PromptPoint, SuggestionState } from "../../core/interaction/suggestion";
import { visibleProposals, type ProposalReviewState } from "../../core/interaction/proposalReview";
import { keypointLabels, type KeypointEdge, type KeypointMark } from "../../core/geometry/keypoints";
import { obbCorners } from "../../core/geometry/obb";
import { contour } from "../../core/mask/outline";
import { decodeMask, MaskEncodingError } from "../../core/mask/rle";
import {
  VERTEX_VISIBILITY,
  type Annotation,
  type BboxGeometry,
  type LabelClass,
  type MaskGeometry,
  type ObbGeometry,
  type Point,
  type PolygonGeometry,
  type PolylineGeometry,
  type StoredGeometry,
} from "../../core/types";

/** A shape whose class the schema declares, ready to draw. */
export interface PaintedAnnotation {
  readonly id: string;
  readonly labelClass: string;
  /** Never a `classification_tag` — a tag has no coordinates. */
  readonly geometry: BboxGeometry | ObbGeometry | PolygonGeometry | PolylineGeometry;
  readonly selected: boolean;
  /** Under the pointer, or held by the drag in flight. */
  readonly hot: boolean;
  readonly color: string;
}

/**
 * `screenPixels` as an SVG user unit at this zoom — the drawing twin of
 * `toleranceInAssetPixels`.
 *
 * Not shared with it, deliberately: that one is in `core/geometry/`, where a
 * `RangeError` on a bad zoom is right because a bad tolerance silently changes
 * what a hit test answers. A bad stroke width draws a funny line. This one
 * degrades to the screen value instead of throwing out of a render.
 */
export function screenPx(screenPixels: number, zoom: number): number {
  if (!Number.isFinite(zoom) || zoom <= 0) return screenPixels;
  return screenPixels / zoom;
}

/**
 * The colour a class draws in: the schema's own, or one derived from its name.
 *
 * `LabelClass.color` is the kernel's field and its docstring already settles the
 * precedence — *"a renderer choosing its own palette when it is null is a
 * rendering decision, not a document one"*. So a project that assigned colours
 * gets them, and one that did not gets a stable arbitrary hue rather than
 * twenty identical rectangles.
 *
 * The derivation is a hash of the name, so the same class is the same colour in
 * every session, on every machine, with no palette prop to thread down and no
 * state to keep. v1 threaded a `classColors` map through eleven props to achieve
 * less than this.
 *
 * It is returned as one colour rather than a stroke/fill pair because the fill is
 * the same colour at an opacity the shape applies. Baking alpha in would mean
 * parsing whatever CSS colour the kernel stored, and `#ff0000` and
 * `rgb(255 0 0)` are both legal there.
 */
export function classColor(declared: LabelClass | undefined, labelClass: string): string {
  const stored = declared?.color;
  if (stored !== undefined && stored !== null && stored !== "") return stored;
  // FNV-1a over the name: small, stable, and spread well enough over 360 hues
  // that two classes in one schema are unlikely to collide.
  let hash = 0x811c9dc5;
  for (let index = 0; index < labelClass.length; index += 1) {
    hash ^= labelClass.charCodeAt(index);
    hash = Math.imul(hash, 0x01000193) >>> 0;
  }
  return `hsl(${hash % 360} 72% 58%)`;
}

/**
 * One annotation, ready to draw — or `null` when it is gone or is a tag.
 *
 * `null` for a missing id rather than a throw: this runs inside a render, and an
 * undo landing between a machine turn and the next paint is an ordinary race
 * (`runEffects.ts` closes the same window one layer down for the same reason).
 */
export function paintAnnotation(
  document: AnnotationDocument,
  selection: Selection,
  id: string,
  hotId: string | null,
): PaintedAnnotation | null {
  const annotation = document.annotations.get(id);
  if (annotation === undefined) return null;
  const declared = document.schema.classes.find(
    (candidate) => candidate.name === annotation.label_class,
  );
  return painted(annotation, declared, selection, hotId);
}

/** The vertex another surface is pointing at, resolved to where it is drawn. */
export interface PaintedVertex {
  readonly index: number;
  readonly point: Point;
  readonly color: string;
}

/**
 * Resolve `StoreSnapshot.highlightedVertex` against what is drawn: `null` for a
 * shape that is gone, hidden, has no vertices, or no longer has that index.
 */
export function paintHighlightedVertex(
  document: AnnotationDocument,
  vertex: VertexRef | null,
): PaintedVertex | null {
  if (vertex === null) return null;
  const shape = paintAnnotation(document, EMPTY_SELECTION, vertex.id, null);
  if (shape === null || shape.geometry.type === "bbox" || shape.geometry.type === "obb") return null;
  const point = shape.geometry.points[vertex.index];
  if (point === undefined) return null;
  return { index: vertex.index, point, color: shape.color };
}

/**
 * Everything the committed layer draws, in draw order.
 *
 * Order is the document's own — later annotations paint over earlier ones, which
 * is the order `topmostAnnotationAt` resolves against, so what a click picks is
 * what a user sees on top.
 *
 * Tags are absent: a `classification_tag` has no coordinates, so it belongs in a
 * panel. Filtering here rather than in the component is what keeps
 * the rule in one place and testable.
 */
export function paintDocument(
  document: AnnotationDocument,
  selection: Selection,
  skipId: string | null,
  hotId: string | null,
): readonly PaintedAnnotation[] {
  const classes = new Map(document.schema.classes.map((declared) => [declared.name, declared]));
  const shapes: PaintedAnnotation[] = [];
  for (const annotation of annotationsInDrawOrder(document)) {
    if (annotation.id === skipId) continue;
    const shape = painted(annotation, classes.get(annotation.label_class), selection, hotId);
    if (shape !== null) shapes.push(shape);
  }
  return shapes;
}

function painted(
  annotation: Annotation,
  declared: LabelClass | undefined,
  selection: Selection,
  hotId: string | null,
): PaintedAnnotation | null {
  const geometry = annotation.geometry;
  if (geometry.type === "classification_tag") return null;
  return {
    id: annotation.id,
    labelClass: annotation.label_class,
    geometry,
    selected: selection.has(annotation.id),
    hot: annotation.id === hotId,
    color: classColor(declared, annotation.label_class),
  };
}

/**
 * The annotation the preview is speaking for, so the committed layer can skip it.
 *
 * Read off the state rather than diffed out of the two documents, and answered as
 * one id rather than as a set — see the note above; both choices are what let the
 * committed layer sit still through a drag.
 */
export function editedId(state: InteractionState): string | null {
  switch (state.type) {
    case "moving":
    case "resizing":
    case "rotating":
    case "moving-vertex":
      return state.id;
    default:
      return null;
  }
}

/**
 * The box being dragged out, or `null`.
 *
 * Normalized here rather than in the state, because `drawing-bbox` holds the two
 * corners the gesture actually has — which way the pointer went is information
 * the machine's own `pointer-up` still needs.
 */
export function rubberBand(state: InteractionState): BboxGeometry | null {
  return state.type === "drawing-bbox" || state.type === "drawing-obb"
    ? normalizeBbox(state.start, state.current)
    : null;
}

/**
 * A shape under construction click by click: the vertices placed, and where the
 * rubber band ends.
 *
 * One projection for both sessions, because the painter's job is the same
 * for both: a chain of placed vertices plus a band to the cursor. `closable` is
 * the single bit that differs, and it is carried rather than re-derived from the
 * state type so the renderer never learns which states exist.
 */
export interface PendingPolygon {
  readonly points: readonly Point[];
  readonly cursor: Point | null;
  readonly labelClass: string;
  /**
   * Whether a press near the first vertex would close this shape.
   *
   * `false` for a path, which is the whole of what "open" means at the render
   * layer: no ring, because there is nothing to promise.
   */
  readonly closable: boolean;
}

/** The shape being built click by click, or `null`. */
export function pendingPolygon(state: InteractionState): PendingPolygon | null {
  if (state.type !== "drawing-polygon" && state.type !== "drawing-polyline") return null;
  return {
    points: state.points,
    cursor: state.cursor,
    labelClass: state.labelClass,
    closable: state.type === "drawing-polygon",
  };
}

/**
 * How a proposal is told apart from a stored annotation.
 *
 * **Several signals, and never colour alone.** A suggestion is drawn in its
 * class's own colour — that is the point of it, since the class is what it will
 * be labelled — so hue cannot be what distinguishes it. A dashed outline, a
 * fainter fill than a stored shape's, and a tag in the popover's surface with ✦
 * on it are each visible to somebody who cannot tell two hues apart, and the
 * dash is the one that survives a screenshot at any zoom.
 *
 * The dash is in **screen pixels**, like every stroke the transient layer draws,
 * and deliberately not the rubber band's `6 4`: that one is a box the pointer is
 * dragging, and this is a shape waiting to be accepted.
 */
export const SUGGESTION_DASH_PX = [5, 3] as const;

/**
 * A weak proposal — `confidenceTier` says `low` — reads weaker before anybody
 * reads its number: a shorter dash at a lighter stroke. Still a dash rather than
 * the let-go dots, because it is still going to be written on accept.
 */
export const WEAK_SUGGESTION_DASH_PX = [2.5, 3.5] as const;

/** A weak proposal's stroke opacity while nothing points at it. */
export const WEAK_SUGGESTION_OPACITY = 0.6;

/** A proposal's interior: fainter than a stored shape's, stronger when it is the one in focus. */
export const SUGGESTION_FILL_OPACITY = 0.06;
export const FOCUSED_SUGGESTION_FILL_OPACITY = 0.14;

/**
 * A proposal somebody has let go of: still on screen so it can be taken back,
 * and marked excluded by four signals rather than by strength alone — a dotted
 * outline, a hatch over it in white and the class colour (so it reads on a dark
 * or a bright photograph, with no black anywhere on the drawing), the whole
 * shape at half strength, and a tag that says so in words. Opacity alone
 * failed: over the image a let-go outline read nearly as solid as a chosen one.
 */
export const UNCHOSEN_SUGGESTION_OPACITY = 0.5;

/** The let-go outline: true dots (a zero-length dash on a round cap), so it is a different line, not a fainter one. */
export const UNCHOSEN_SUGGESTION_DASH_PX = [0.01, 4.5] as const;

/** What a let-go shape's tag adds after its class and confidence. */
export const UNCHOSEN_SUGGESTION_MARK = "left out";

/** A dash pattern in screen pixels, as a `stroke-dasharray` at this zoom. */
export function dashAt(pattern: readonly number[], zoom: number): string {
  return pattern.map((length) => screenPx(length, zoom)).join(" ");
}

/**
 * How sure a model was, in three words — the same three the review bar colours
 * its number by. `null` for a model that reported no confidence.
 */
export type ConfidenceTier = "high" | "medium" | "low";

export function confidenceTier(confidence: number | null): ConfidenceTier | null {
  if (confidence === null) return null;
  if (confidence >= 0.8) return "high";
  if (confidence >= 0.5) return "medium";
  return "low";
}

/** A pending suggestion, ready to draw. */
export interface PaintedSuggestion {
  /** Never a tag or a path: the two kinds `SUGGESTIBLE_GEOMETRY_TYPES` names. */
  readonly geometry: BboxGeometry | PolygonGeometry;
  readonly color: string;
  /** The class it will be written as. */
  readonly labelClass: string;
  /** The model's confidence, or `null` when it reported none. */
  readonly confidence: number | null;
  /** The class, and the model's confidence when it reported one. */
  readonly label: string;
  /** The clicks that produced it, so the preview shows what it was asked. */
  readonly points: readonly PromptPoint[];
  /** Whether accepting would write it. A let-go shape is drawn excluded. */
  readonly chosen: boolean;
  /** The candidate the host's review bar is on, drawn stronger than the rest. */
  readonly focused: boolean;
}

/**
 * The pending suggestions as a draw list — empty when there is nothing to draw.
 *
 * Empty covers every state holding no shape — an armed tool nobody has clicked
 * with, a first ask still in flight, an answer with nothing in it, a refusal. Each
 * of those is a *sentence*, and a sentence is the host's to render: this package
 * ships no chrome, and `AnnotatorPanel`'s argument applies to a spinner and an
 * error message exactly as it does to a toolbar.
 *
 * **The test is the shape, not the status**, and that is a correction. This read
 * `status !== "shown"` and so blanked the canvas on every refine click — while
 * `withPoint` was deliberately *keeping* the suggestion across the ask for the
 * stated reason that "a refine click that blanked the canvas and then repainted it
 * would flicker on every press". The engine kept its half of that and the renderer
 * threw it away, so the flicker it argues against was happening on every press.
 * A held suggestion is the best answer anyone has until a better one arrives,
 * whichever status is carrying it. The one status that does decide is `none`,
 * which holds the shapes the current tolerance reduced to nothing so that a
 * finer one can re-derive them — held to be re-simplified, not to be drawn.
 *
 * The **points are carried whatever the status**, which is why the caller checks
 * for them separately: the dots are what makes a refine click legible, and they
 * must stay on screen while the answer to the click that placed them is still
 * coming back.
 *
 * **A list, because a detection answers with every instance it found.** Each is
 * drawn chosen or let go, and only the chosen ones are written on accept.
 * `focused` is the index the host's review bar is on, if any — a view of the
 * session the host keeps, never part of it, so it is passed in rather than read.
 * The label rides on each, because a reader looking at one shape should not have
 * to find another to learn what class it is.
 */
export function paintSuggestions(
  state: SuggestionState,
  classes: readonly LabelClass[],
  focused: number | null = null,
): readonly PaintedSuggestion[] {
  // A parked session has no class, so there is no colour to draw it in and
  // no label to write on it. It also cannot be `shown`, so this is the same kind
  // of guard as the one below: what the type allows, not what the machine does.
  const held = state.labelClass;
  if (held === null) return [];
  if (state.status === "none") return [];
  const painted: PaintedSuggestion[] = [];
  state.suggestions.forEach((suggestion, index) => {
    const geometry = suggestion.geometry;
    if (geometry.type !== "bbox" && geometry.type !== "polygon") return;
    const labelClass = suggestion.labelClass ?? held;
    const color = classColor(classes.find((one) => one.name === labelClass), labelClass);
    const chosen = state.chosen[index] !== false;
    const label = confidenceLabel(labelClass, suggestion.confidence);
    painted.push({
      geometry,
      color,
      labelClass,
      confidence: suggestion.confidence,
      label: chosen ? label : `${label} · ${UNCHOSEN_SUGGESTION_MARK}`,
      points: state.points,
      chosen,
      focused: index === focused,
    });
  });
  return painted;
}

function proposalOutline(id: string, labelClass: string, geometry: StoredGeometry, classes: readonly LabelClass[]): ProposalOutline | null {
  if (geometry.type === "bbox") {
    const { x, y, width, height } = geometry;
    return { kind: "area", points: [[x, y], [x + width, y], [x + width, y + height], [x, y + height]] };
  }
  if (geometry.type === "obb") return { kind: "area", points: obbCorners(geometry) };
  if (geometry.type === "polygon") return { kind: "area", points: geometry.points };
  if (geometry.type === "mask") return { kind: "area", points: maskOutline(geometry) };
  if (geometry.type === "polyline") return { kind: "path", points: geometry.points };
  if (geometry.type === "keypoints") {
    const [joints] = keypointLabels([{ id, label_class: labelClass, geometry }], classes);
    return { kind: "joints", points: joints?.points ?? [], edges: joints?.edges ?? [] };
  }
  return null;
}

/**
 * A shape a host shows for a moment and never stores — a propagated proposal
 * under review, say. Drawn dashed over a light fill, so it is never
 * taken for a stored label, and never hit-tested.
 */
export interface PreviewShape {
  readonly id: string;
  readonly labelClass: string;
  readonly geometry: StoredGeometry;
  readonly confidence: number;
  /** The one the reviewer is pointing at or has focused. */
  readonly focused: boolean;
}

/** Previews as a draw list. A box and a mask only: nothing else is previewed. */
export function paintPreviews(previews: readonly PreviewShape[], classes: readonly LabelClass[]): readonly PaintedProposal[] {
  const byName = new Map<string, LabelClass>();
  for (const one of classes) if (!byName.has(one.name)) byName.set(one.name, one);
  const painted: PaintedProposal[] = [];
  for (const preview of previews) {
    if (preview.geometry.type !== "bbox" && preview.geometry.type !== "mask") continue;
    const outline = proposalOutline(preview.id, preview.labelClass, preview.geometry, classes);
    if (outline === null) continue;
    painted.push({
      id: preview.id,
      geometryType: preview.geometry.type,
      outline,
      color: classColor(byName.get(preview.labelClass), preview.labelClass),
      confidence: preview.confidence,
      label: preview.labelClass,
      selected: false,
      focused: preview.focused,
    });
  }
  return painted;
}

/** A candidate's outline: a closed area, an open path, or a set of joints. */
export type ProposalOutline =
  | { readonly kind: "area"; readonly points: readonly Point[] }
  | { readonly kind: "path"; readonly points: readonly Point[] }
  | { readonly kind: "joints"; readonly points: readonly KeypointMark[]; readonly edges: readonly KeypointEdge[] };

/** A proposal under review, ready to draw. Tags have no outline and are not painted. */
export interface PaintedProposal {
  readonly id: string;
  readonly geometryType: string;
  readonly outline: ProposalOutline;
  readonly color: string;
  readonly confidence: number;
  readonly label: string;
  readonly selected: boolean;
  readonly focused: boolean;
}

const MASK_OUTLINES = new WeakMap<MaskGeometry, readonly Point[]>();

/** A mask is drawn by its canonical boundary, the one the editor and the kernel trace. */
function maskOutline(geometry: MaskGeometry): readonly Point[] {
  const known = MASK_OUTLINES.get(geometry);
  if (known !== undefined) return known;
  let ring: readonly Point[] = [];
  try {
    ring = contour(decodeMask(geometry));
  } catch (error) {
    if (!(error instanceof MaskEncodingError)) throw error;
  }
  MASK_OUTLINES.set(geometry, ring);
  return ring;
}

/**
 * The visible candidates of a review as a draw list, highest confidence first so
 * the least confident is on top — the order `candidateAt` hit-tests in.
 */
export function paintProposals(state: ProposalReviewState, classes: readonly LabelClass[]): readonly PaintedProposal[] {
  const painted: PaintedProposal[] = [];
  const byName = new Map<string, LabelClass>();
  for (const one of classes) if (!byName.has(one.name)) byName.set(one.name, one);
  for (const candidate of visibleProposals(state)) {
    const { geometry } = candidate;
    const outline = proposalOutline(candidate.id, candidate.labelClass, geometry, classes);
    if (outline === null) continue;
    const declared = byName.get(candidate.labelClass);
    painted.push({
      id: candidate.id,
      geometryType: geometry.type,
      outline,
      color: classColor(declared, candidate.labelClass),
      confidence: candidate.confidence,
      label: confidenceLabel(candidate.labelClass, candidate.confidence),
      selected: state.selected.has(candidate.id),
      focused: state.focused === candidate.id,
    });
  }
  return painted;
}

/**
 * How a model's confidence is written down, everywhere it is written down.
 *
 * Whole percent, because a confidence is a rough signal about whether to look
 * closely and two decimal places would suggest a precision the number does not
 * have. A confidence outside `[0, 1]` cannot arrive — the kernel's
 * `PredictedRegion` refuses one — so nothing is clamped here.
 *
 * **Two consumers** — the live suggestion's tag, through `confidenceLabel`, and
 * `ui-core`'s review bar riding the same proposal. Exported for that second one,
 * for the reason `classColor` is exported: this is the spelling, and a second
 * `Math.round` in `ui-core` would be the same number disagreeing with itself
 * across two surfaces an inch apart, which is the defect the shared helper
 * exists to make impossible rather than merely unlikely.
 *
 * The editor deliberately shows it nowhere else. A confidence helps somebody
 * decide whether to accept a proposal; once accepted, the shape is a label like
 * any other, and the number would be decoration on every subsequent reading of
 * it.
 */
export function confidencePercent(confidence: number): string {
  return `${Math.round(confidence * 100)}%`;
}

/** `class 87%`, or the bare class when the model reported no confidence. */
export function confidenceLabel(labelClass: string, confidence: number | null): string {
  if (confidence === null) return labelClass;
  return `${labelClass} ${confidencePercent(confidence)}`;
}

/** A stretch of a polyline drawn one way: solid, or dashed because it is occluded. */
export interface PolylineRun {
  readonly points: readonly Point[];
  readonly occluded: boolean;
}

/**
 * The polyline cut where its occlusion changes. A segment is occluded when
 * either end is — the line is hidden from the hidden vertex onward — and an
 * `UNLABELED` vertex draws like a visible one. Adjacent runs share their joining
 * vertex, so the pieces meet with no gap.
 */
export function polylineRuns(geometry: PolylineGeometry): readonly PolylineRun[] {
  const { points, visibility } = geometry;
  if (visibility === undefined || points.length < 2) return [{ points, occluded: false }];
  const hidden = (at: number): boolean => visibility[at] === VERTEX_VISIBILITY.OCCLUDED;
  const runs: { points: Point[]; occluded: boolean }[] = [];
  for (let at = 0; at < points.length - 1; at += 1) {
    const occluded = hidden(at) || hidden(at + 1);
    const last = runs[runs.length - 1];
    if (last !== undefined && last.occluded === occluded) {
      last.points.push(points[at + 1]);
    } else {
      runs.push({ points: [points[at], points[at + 1]], occluded });
    }
  }
  return runs;
}

/**
 * Dark or white ink — whichever reads on a solid fill of this colour.
 *
 * A class tag is the class colour, solid, with its name on it, and the schema
 * may store any CSS colour: `#ff0000`, `#f00`, `rgb(255 0 0)`, or the `hsl()`
 * `classColor` derives. WCAG's relative luminance decides, at 0.2 — a little
 * past the point where white and near-black have equal contrast on the fill,
 * because white on a mid colour reads as the colour's own and dark ink as a
 * stamp on it — so an orange or a teal takes dark ink and a violet or a blue
 * takes white. A colour
 * that cannot be parsed takes white, which is right for every hue
 * `classColor` derives at its 58% lightness except the yellows.
 */
export function inkOn(color: string): string {
  const rgb = parseRgb(color.trim());
  if (rgb === null) return WHITE_INK;
  const linear = (channel: number): number => {
    const c = channel / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  const luminance = 0.2126 * linear(rgb[0]) + 0.7152 * linear(rgb[1]) + 0.0722 * linear(rgb[2]);
  return luminance > 0.2 ? DARK_INK : WHITE_INK;
}

/** The two inks a tag is written in. Near-black rather than black: it is text, and a pure black reads harsher than the fill around it. */
export const DARK_INK = "#0a0a0a";
export const WHITE_INK = "#ffffff";

function parseRgb(color: string): readonly [number, number, number] | null {
  const hex = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(color);
  if (hex !== null) {
    const digits = hex[1]!;
    const full = digits.length === 3 ? [...digits].map((one) => one + one).join("") : digits;
    return [0, 2, 4].map((at) => Number.parseInt(full.slice(at, at + 2), 16)) as unknown as readonly [number, number, number];
  }
  const numbers = /^(rgba?|hsla?)\(([^)]*)\)$/i.exec(color);
  if (numbers === null) return null;
  const parts = numbers[2]!.split(/[\s,/]+/).filter((one) => one !== "").map((one) => Number.parseFloat(one));
  if (parts.length < 3 || parts.slice(0, 3).some((one) => !Number.isFinite(one))) return null;
  const [a, b, c] = parts as [number, number, number];
  if (numbers[1]!.toLowerCase().startsWith("rgb")) return [a, b, c];
  return hslToRgb(a, b / 100, c / 100);
}

function hslToRgb(hue: number, saturation: number, lightness: number): readonly [number, number, number] {
  const chroma = (1 - Math.abs(2 * lightness - 1)) * saturation;
  const h = (((hue % 360) + 360) % 360) / 60;
  const x = chroma * (1 - Math.abs((h % 2) - 1));
  const [r, g, b] =
    h < 1 ? [chroma, x, 0] : h < 2 ? [x, chroma, 0] : h < 3 ? [0, chroma, x] : h < 4 ? [0, x, chroma] : h < 5 ? [x, 0, chroma] : [chroma, 0, x];
  const m = lightness - chroma / 2;
  return [(r + m) * 255, (g + m) * 255, (b + m) * 255];
}

/**
 * Each drawn object's number, by id: its place in the draw order among the
 * annotations the canvas draws, from 1.
 *
 * The panel's own rule (`AnnotatorPanel` numbers its rows over
 * `annotationsInDrawOrder` less the tags), here so the canvas's tag and the
 * panel's row say the same "3" for the same object. Counted over the **whole**
 * document — a hidden object keeps its number, so the ones after it do not
 * renumber when somebody hides it.
 */
export function objectNumbers(document: AnnotationDocument): ReadonlyMap<string, number> {
  const numbers = new Map<string, number>();
  for (const annotation of annotationsInDrawOrder(document)) {
    if (annotation.geometry.type === "classification_tag") continue;
    numbers.set(annotation.id, numbers.size + 1);
  }
  return numbers;
}

/** An axis-aligned extent, in asset pixels. */
export interface Extent {
  readonly x: number;
  readonly y: number;
  readonly width: number;
  readonly height: number;
}

/** The extent of a set of points. */
export function pointsExtent(points: readonly Point[]): Extent {
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  for (const [x, y] of points) {
    minX = Math.min(minX, x);
    minY = Math.min(minY, y);
    maxX = Math.max(maxX, x);
    maxY = Math.max(maxY, y);
  }
  if (!Number.isFinite(minX)) return { x: 0, y: 0, width: 0, height: 0 };
  return { x: minX, y: minY, width: maxX - minX, height: maxY - minY };
}

/**
 * Where a shape's tag hangs: a box's top-left corner, or — for anything with
 * vertices — the vertex nearest the top-left, so a tilted or irregular outline
 * has its tag on a point of the outline rather than floating at a corner of its
 * extent that nothing is drawn at.
 */
export function tagAnchor(points: readonly Point[]): Point {
  let best: Point = points[0] ?? [0, 0];
  for (const point of points) if (point[0] + point[1] < best[0] + best[1]) best = point;
  return best;
}

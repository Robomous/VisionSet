/**
 * Everything that follows the pointer: the shape a drag is holding, the rubber
 * band, the polygon under construction, and the grip the cursor is promising.
 *
 * The layer that *does* re-render on every pointer-move, and the only one. It is
 * deliberately cheap — at most one annotation, one rectangle, one polyline and a
 * handful of dots, no matter how many thousand shapes the document holds.
 *
 * It is not `memo`'d, because there would be nothing to bail out of: its props
 * move by design. Splitting it out is what gives the expensive layer beside it
 * something to bail out *to*.
 *
 * ## What is drawn where, and why the hot grip lives here
 *
 * A hot *body* is drawn by the committed layer, through `hotId` — the shape is
 * already there and only its fill changes. A hot *grip* or *vertex* is drawn
 * here, because it is an overlay that appears and disappears with the pointer and
 * would otherwise make the committed layer's props move on every hover.
 */

import { useId, type JSX } from "react";

import { polygonCloseAttempt } from "../../core/geometry/hitTest";
import type { Target } from "../../core/interaction/target";
import type { InteractionState } from "../../core/interaction/state";
import type { PromptPoint } from "../../core/interaction/suggestion";
import type { AssetDescriptor, Point } from "../../core/types";
import {
  FOCUSED_SUGGESTION_FILL_OPACITY,
  SUGGESTION_DASH_PX,
  SUGGESTION_FILL_OPACITY,
  UNCHOSEN_SUGGESTION_DASH_PX,
  UNCHOSEN_SUGGESTION_OPACITY,
  WEAK_SUGGESTION_DASH_PX,
  WEAK_SUGGESTION_OPACITY,
  confidenceTier,
  dashAt,
  pendingPolygon,
  rubberBand,
  screenPx,
} from "./paint";
import type { PaintedAnnotation, PaintedProposal, PaintedSuggestion, PaintedVertex, ProposalOutline } from "./paint";
import {
  AnnotationShape,
  GRIP_STROKE_PX,
  HANDLE_PX,
  LABEL_PX,
  STROKE_PX,
  VERTEX_PX,
  Vertices,
} from "./Shapes";

export interface TransientLayerProps {
  /** The shape the drag is holding, painted from `store.rendered`. */
  readonly edited: PaintedAnnotation | null;
  readonly state: InteractionState;
  /** What a press would act on. `NO_TARGET` when the pointer is over nothing. */
  readonly hot: Target;
  /**
   * The class colour of the shape the hot grip, vertex or edge belongs to, so
   * the promise is ringed in the shape's own colour rather than in a dark one.
   */
  readonly hotColor?: string;
  /** The active class's colour — what a shape being drawn will become. */
  readonly drawColor: string;
  readonly zoom: number;
  /** `Tolerances.closePolygon`, in asset pixels: the ring around vertex zero. */
  readonly closeRing: number;
  /** The pointer, in asset pixels, when a drawing tool wants a crosshair. */
  readonly crosshair: Point | null;
  readonly asset: AssetDescriptor;
  /**
   * The proposals waiting to be accepted, if any are showing.
   *
   * Here rather than in `AnnotationLayer` because it is exactly what this layer
   * is for: something on screen that is not in the document. They never enter
   * `AnnotatorStore`, so the committed layer has nothing to draw them from —
   * their ephemerality made visible rather than merely promised.
   *
   * A list because a detection proposes every instance it found, and the chosen
   * ones are accepted together.
   */
  readonly suggestions?: readonly PaintedSuggestion[];
  /** An automatic proposal review's visible candidates. */
  readonly proposals?: readonly PaintedProposal[];
  /** Shapes the host previews without a review session: a suggestion's dashes over a lighter fill, never pressed. */
  readonly previews?: readonly PaintedProposal[];
  /**
   * Every click of the suggest session so far, drawn whatever the answer is
   * doing — including while one is in flight and after a refusal.
   *
   * Separate from `suggestion` for that reason: the dots are what makes a refine
   * click legible, and blanking them while the server thinks would make each
   * press look like it had been dropped.
   */
  readonly promptPoints?: readonly PromptPoint[];
  /**
   * The vertex the side panel is pointing at, ringed and numbered so a toggle
   * can be matched to its place on the lane. Drawn in the read-only mode too:
   * it is a read.
   */
  readonly highlightedVertex?: PaintedVertex | null;
}

const DASH = "6 4";

/** A positive prompt point's fill and a negative one's ring: green for "this", red for "not this". */
const POSITIVE_POINT = "#22c55e";
const NEGATIVE_POINT = "#ef4444";

/**
 * One frozen empty list, so a render with nothing to propose hands `memo` the
 * same reference every time. A fresh `[]` per render is #49's `skipId` finding
 * on a different prop: allocated before it is compared, so it defeats the bail-out
 * before anything looks at it.
 */
const NO_SUGGESTIONS: readonly PaintedSuggestion[] = [];
const NO_PROPOSALS: readonly PaintedProposal[] = [];

export function TransientLayer({
  edited,
  state,
  hot,
  hotColor = "#ffffff",
  drawColor,
  zoom,
  closeRing,
  crosshair,
  asset,
  suggestions = NO_SUGGESTIONS,
  proposals = NO_PROPOSALS,
  previews = NO_PROPOSALS,
  promptPoints,
  highlightedVertex = null,
}: TransientLayerProps): JSX.Element {
  const band = rubberBand(state);
  const pending = pendingPolygon(state);
  const stroke = screenPx(STROKE_PX, zoom);

  return (
    // See `AnnotationLayer` — the `<svg>` is the input surface, and a shape that
    // could be a press's hit target is a shape whose removal can take the focus
    // with it.
    <g data-testid="transient-layer" pointerEvents="none">
      {crosshair !== null && (
        // Named so a browser can assert its absence: the guides are the most
        // visible thing an armed tool puts on the picture, and "the hand put the
        // tools away" is a claim about exactly that.
        <g data-testid="crosshair" opacity={0.55}>
          <line x1={0} y1={crosshair[1]} x2={asset.width} y2={crosshair[1]} stroke="#ffffff" strokeWidth={screenPx(1, zoom)} strokeDasharray={DASH} />
          <line x1={crosshair[0]} y1={0} x2={crosshair[0]} y2={asset.height} stroke="#ffffff" strokeWidth={screenPx(1, zoom)} strokeDasharray={DASH} />
        </g>
      )}

      {/* `handles` unconditionally: this layer only ever draws a shape a
          gesture is holding, and no gesture exists in the read-only mode. */}
      {edited !== null && <AnnotationShape shape={edited} zoom={zoom} handles={true} />}

      {band !== null && (
        <rect
          data-testid="rubber-band"
          x={band.x}
          y={band.y}
          width={band.width}
          height={band.height}
          fill={drawColor}
          fillOpacity={0.12}
          stroke={drawColor}
          strokeWidth={stroke}
          strokeDasharray={DASH}
        />
      )}

      {pending !== null && (
        <PendingPolygonShape
          points={pending.points}
          cursor={pending.cursor}
          color={drawColor}
          zoom={zoom}
          closeRing={pending.closable ? closeRing : null}
        />
      )}

      {suggestions.map((one) => (
        <SuggestedShape key={suggestionKey(one)} suggestion={one} zoom={zoom} />
      ))}

      {proposals.length > 0 && (
        <g data-testid="proposal-candidates">
          {proposals.map((one) => (
            <ProposalCandidate key={one.id} proposal={one} zoom={zoom} />
          ))}
        </g>
      )}

      {previews.length > 0 && (
        <g data-testid="proposal-previews" pointerEvents="none">
          {previews.map((one) => (
            <ProposalCandidate key={one.id} proposal={one} zoom={zoom} preview />
          ))}
        </g>
      )}

      {promptPoints !== undefined && promptPoints.length > 0 && (
        <PromptPoints points={promptPoints} zoom={zoom} />
      )}

      <HotTarget hot={hot} color={hotColor} zoom={zoom} />

      {highlightedVertex !== null && <HighlightedVertex vertex={highlightedVertex} zoom={zoom} />}
    </g>
  );
}

/**
 * A proposal, drawn as a proposal: a dashed outline in its class colour over a
 * faint fill — fainter than a stored shape's, stronger when it is the candidate
 * in focus — with its class and confidence on its tag (`ShapeTags`).
 *
 * A **weak** one, by `confidenceTier`, reads weaker before anybody reads its
 * number: a shorter dash at a lighter stroke. A **let-go** one keeps four
 * signals, for `paint.ts`'s reason: dots instead of dashes, a hatch over it, the
 * whole shape at half strength, and "left out" on its tag. Nothing here is
 * black — the hatch is white and the class colour, so it holds on a dark and a
 * bright photograph alike.
 */
function SuggestedShape({
  suggestion,
  zoom,
}: {
  readonly suggestion: PaintedSuggestion;
  readonly zoom: number;
}): JSX.Element {
  const { geometry, color, chosen } = suggestion;
  const hatchId = `vs-left-out-${useId().replace(/[^\w-]/g, "")}`;
  const outline = suggestionOutline(suggestion, zoom, hatchId);
  return (
    <g
      data-testid="suggestion-preview"
      data-chosen={chosen}
      data-focused={suggestion.focused ? "true" : undefined}
      opacity={chosen ? 1 : UNCHOSEN_SUGGESTION_OPACITY}
    >
      {!chosen && <ExcludedHatch id={hatchId} color={color} zoom={zoom} />}
      {geometry.type === "bbox" ? (
        <rect x={geometry.x} y={geometry.y} width={geometry.width} height={geometry.height} {...outline} />
      ) : (
        <polygon points={geometry.points.map((point) => `${point[0]},${point[1]}`).join(" ")} {...outline} />
      )}
      {/*
        A preview is a **third visual state**, not a shape marked selected.

        `DESIGN.md` has vertices render only on a selected shape, and a proposal
        is not one — selection carries the panel row, the delete key and the
        keyboard rules a preview must not have. So it gets its own rule: the
        vertices are up the whole time the preview is, undecimated at every step,
        because where precision was gained or lost *is* what the tolerance is about and
        a counter alone made it a blind control.

        Polygons only. A box has no vertex list — its corners are grips, and a
        preview has nothing to drag.
      */}
      {geometry.type === "polygon" && (
        <g opacity={chosen ? undefined : 0.4}>
          <Vertices points={geometry.points} color={color} zoom={zoom} hotIndex={null} />
        </g>
      )}
    </g>
  );
}

/**
 * A proposal's outline and interior, by its three readings: let go (dots over a
 * hatch), weak and not in focus (a short, lighter dash), or ordinary (the dash).
 */
function suggestionOutline(suggestion: PaintedSuggestion, zoom: number, hatchId: string) {
  const { color, chosen, focused } = suggestion;
  if (!chosen) {
    return {
      "data-testid": "suggestion-shape",
      fill: `url(#${hatchId})`,
      fillOpacity: 1,
      stroke: color,
      strokeOpacity: 1,
      strokeWidth: screenPx(STROKE_PX, zoom),
      strokeDasharray: dashAt(UNCHOSEN_SUGGESTION_DASH_PX, zoom),
      strokeLinecap: "round" as const,
      strokeLinejoin: "round" as const,
    };
  }
  const receding = !focused && confidenceTier(suggestion.confidence) === "low";
  return {
    "data-testid": "suggestion-shape",
    fill: color,
    fillOpacity: focused ? FOCUSED_SUGGESTION_FILL_OPACITY : SUGGESTION_FILL_OPACITY,
    stroke: color,
    strokeOpacity: receding ? WEAK_SUGGESTION_OPACITY : 1,
    strokeWidth: screenPx(focused ? STROKE_PX : STROKE_PX - 0.5, zoom),
    strokeDasharray: dashAt(receding ? WEAK_SUGGESTION_DASH_PX : SUGGESTION_DASH_PX, zoom),
    strokeLinecap: undefined,
    strokeLinejoin: "round" as const,
  };
}

/**
 * A proposal under review, in the suggestion's vocabulary: a dashed outline in
 * its class colour, weaker when the model was unsure. Selected candidates are
 * drawn solid-edged and filled stronger, and the focused one carries a white
 * halo, so the three states read apart without colour.
 */
function ProposalCandidate({
  proposal,
  zoom,
  preview = false,
}: {
  readonly proposal: PaintedProposal;
  readonly zoom: number;
  /** A host's preview: dashed like every shape not stored yet, ticked or not. */
  readonly preview?: boolean;
}): JSX.Element {
  const { outline, focused } = proposal;
  const selected = proposal.selected && !preview;
  const look = preview ? previewLook(proposal, zoom) : candidateLook(proposal, zoom);
  return (
    <g
      data-testid={preview ? "proposal-preview" : "proposal-candidate"}
      data-proposal-id={proposal.id}
      data-geometry={proposal.geometryType}
      data-selected={selected ? "true" : "false"}
      data-focused={focused ? "true" : undefined}
    >
      {outline.kind === "area" && (
        <CandidateArea points={outline.points} color={proposal.color} fillOpacity={preview ? PREVIEW_FILL_OPACITY : undefined} selected={selected} look={look} />
      )}
      {outline.kind === "path" && <CandidatePath points={outline.points} look={look} />}
      {outline.kind === "joints" && <CandidateJoints outline={outline} proposal={proposal} look={look} zoom={zoom} />}
    </g>
  );
}

interface CandidateLook {
  readonly receding: boolean;
  readonly stroke: {
    readonly stroke: string;
    readonly strokeOpacity: number;
    readonly strokeWidth: number;
    readonly strokeDasharray: string | undefined;
    readonly strokeLinejoin: "round";
    readonly strokeLinecap: "round";
  };
  readonly halo: { readonly stroke: string; readonly strokeOpacity: number; readonly strokeWidth: number; readonly fill: "none" } | null;
}

function candidateLook(proposal: PaintedProposal, zoom: number): CandidateLook {
  const { color, selected, focused } = proposal;
  const receding = !selected && !focused && confidenceTier(proposal.confidence) === "low";
  const width = screenPx(selected || focused ? STROKE_PX : STROKE_PX - 0.5, zoom);
  const dash = selected ? undefined : dashAt(receding ? WEAK_SUGGESTION_DASH_PX : SUGGESTION_DASH_PX, zoom);
  return {
    receding,
    stroke: {
      stroke: color,
      strokeOpacity: receding ? WEAK_SUGGESTION_OPACITY : 1,
      strokeWidth: width,
      strokeDasharray: dash,
      strokeLinejoin: "round",
      strokeLinecap: "round",
    },
    halo: focused ? { stroke: "#ffffff", strokeOpacity: 0.85, strokeWidth: width * 3, fill: "none" } : null,
  };
}

const PREVIEW_FILL_OPACITY = 0.1;

/** A preview: a suggestion's dashed edge in its class colour over a light fill, haloed while its row is pointed at. */
function previewLook(proposal: PaintedProposal, zoom: number): CandidateLook {
  const width = screenPx(STROKE_PX - 0.5, zoom);
  return {
    receding: false,
    stroke: {
      stroke: proposal.color,
      strokeOpacity: 1,
      strokeWidth: width,
      strokeDasharray: dashAt(SUGGESTION_DASH_PX, zoom),
      strokeLinejoin: "round",
      strokeLinecap: "round",
    },
    halo: proposal.focused ? { stroke: "#ffffff", strokeOpacity: 0.85, strokeWidth: width * 3, fill: "none" } : null,
  };
}

function pointList(list: readonly Point[]): string {
  return list.map((point) => `${point[0]},${point[1]}`).join(" ");
}

function CandidateArea({
  points,
  color,
  fillOpacity: fill,
  selected,
  look,
}: {
  readonly points: readonly Point[];
  readonly color: string;
  readonly fillOpacity?: number | undefined;
  readonly selected: boolean;
  readonly look: CandidateLook;
}): JSX.Element {
  const fillOpacity = fill ?? (selected ? FOCUSED_SUGGESTION_FILL_OPACITY : SUGGESTION_FILL_OPACITY);
  return (
    <>
      {look.halo !== null && <polygon points={pointList(points)} {...look.halo} />}
      <polygon points={pointList(points)} fill={color} fillOpacity={fillOpacity} {...look.stroke} />
    </>
  );
}

function CandidatePath({ points, look }: { readonly points: readonly Point[]; readonly look: CandidateLook }): JSX.Element {
  return (
    <>
      {look.halo !== null && <polyline points={pointList(points)} {...look.halo} />}
      <polyline points={pointList(points)} fill="none" {...look.stroke} />
    </>
  );
}

function CandidateJoints({
  outline,
  proposal,
  look,
  zoom,
}: {
  readonly outline: Extract<ProposalOutline, { readonly kind: "joints" }>;
  readonly proposal: PaintedProposal;
  readonly look: CandidateLook;
  readonly zoom: number;
}): JSX.Element {
  const { color, focused } = proposal;
  const radius = screenPx(VERTEX_PX, zoom);
  return (
    <>
      {outline.edges.map((edge, index) => (
        <line key={index} x1={edge.from[0]} y1={edge.from[1]} x2={edge.to[0]} y2={edge.to[1]} {...look.stroke} />
      ))}
      {outline.points.map((mark) => (
        <circle
          key={mark.index}
          cx={mark.at[0]}
          cy={mark.at[1]}
          r={radius}
          fill={mark.occluded ? "#ffffff" : color}
          fillOpacity={look.receding ? WEAK_SUGGESTION_OPACITY : 1}
          stroke={focused ? "#ffffff" : color}
          strokeWidth={screenPx(GRIP_STROKE_PX, zoom)}
        />
      ))}
    </>
  );
}

/**
 * The let-go shape's hatch: a white stroke and a class-colour stroke side by
 * side. The class colour can be the colour of the very thing under it, so the
 * white is what holds on a dark photograph and the class colour what holds on a
 * bright one — and neither is black, which no drawn shape is. Spaced in screen
 * pixels, like every other stroke here.
 */
function ExcludedHatch({ id, color, zoom }: { readonly id: string; readonly color: string; readonly zoom: number }): JSX.Element {
  const step = screenPx(7, zoom);
  const line = screenPx(1.25, zoom);
  return (
    <defs>
      <pattern
        id={id}
        data-testid="suggestion-hatch"
        patternUnits="userSpaceOnUse"
        width={step}
        height={step}
        patternTransform="rotate(45)"
      >
        <rect x={0} y={0} width={line} height={step} fill={color} fillOpacity={0.8} />
        <rect x={line} y={0} width={line} height={step} fill="#ffffff" fillOpacity={0.7} />
      </pattern>
    </defs>
  );
}

/**
 * Where the user clicked, and what each click meant.
 *
 * Filled for a positive point and hollow for a negative one, on top of the
 * colour difference rather than instead of it: "this is the thing" and "this is
 * not the thing" are opposite instructions, and a person who cannot tell green
 * from red must still be able to see which of their four clicks was the
 * subtraction. A positive dot is ringed in white, the ring a grip has, so it
 * holds over a green field; nothing here is drawn in black.
 */
function PromptPoints({
  points,
  zoom,
}: {
  readonly points: readonly PromptPoint[];
  readonly zoom: number;
}): JSX.Element {
  const radius = screenPx(VERTEX_PX + 1, zoom);
  return (
    <g data-testid="prompt-points">
      {points.map((placed, index) => (
        <circle
          // A click *is* its position in the sequence, and nothing else names it.
          key={index}
          data-polarity={placed.polarity}
          cx={placed.point[0]}
          cy={placed.point[1]}
          r={radius}
          fill={placed.polarity === "positive" ? POSITIVE_POINT : "none"}
          stroke={placed.polarity === "positive" ? "#ffffff" : NEGATIVE_POINT}
          strokeWidth={screenPx(placed.polarity === "positive" ? 2 : 2.5, zoom)}
        />
      ))}
    </g>
  );
}

/**
 * A shape mid-session: the vertices placed, the rubber band to the cursor, and —
 * for a polygon — the ring around vertex zero that says where a click would close
 * it.
 *
 * A **path draws no ring at all**, and that is not a missing decoration: the ring
 * is a promise about what a press near vertex zero does, and near a path's first
 * vertex a press places another vertex like any other. Drawing an inert ring there
 * would be the same lie as an inert cursor, which is what `affordanceAt`'s
 * `too-few` note is about.
 *
 * The ring is drawn from `Tolerances.closePolygon` and its filled state comes
 * from `polygonCloseAttempt` — the same function `affordanceAt` and the
 * transition table both consult. Drawing a ring of some other radius, or lighting
 * it under some other rule, is how a cursor comes to promise something a press
 * does not do.
 */
function PendingPolygonShape({ points, cursor, color, zoom, closeRing }: {
  readonly points: readonly Point[];
  readonly cursor: Point | null;
  readonly color: string;
  readonly zoom: number;
  /** The ring's radius, or `null` for a shape that does not close. */
  readonly closeRing: number | null;
}): JSX.Element {
  const first = points[0];
  const last = points[points.length - 1];
  const attempt =
    cursor === null || closeRing === null ? "no" : polygonCloseAttempt(points, cursor, closeRing);
  const stroke = screenPx(STROKE_PX, zoom);
  return (
    <g data-testid="pending-polygon">
      {points.length > 1 && (
        <polyline
          points={points.map((point) => `${point[0]},${point[1]}`).join(" ")}
          fill="none"
          stroke={color}
          strokeWidth={stroke}
          strokeLinejoin="round"
        />
      )}
      {cursor !== null && last !== undefined && (
        <line
          x1={last[0]}
          y1={last[1]}
          x2={cursor[0]}
          y2={cursor[1]}
          stroke={color}
          strokeWidth={stroke}
          strokeDasharray={DASH}
        />
      )}
      {first !== undefined && closeRing !== null && (
        <circle
          data-testid="close-ring"
          data-close={attempt}
          cx={first[0]}
          cy={first[1]}
          r={closeRing}
          fill={attempt === "closes" ? color : "none"}
          fillOpacity={0.35}
          stroke={color}
          strokeWidth={screenPx(1.5, zoom)}
          strokeDasharray={attempt === "closes" ? undefined : DASH}
        />
      )}
      {points.map((point, index) => (
        <circle
          key={index}
          cx={point[0]}
          cy={point[1]}
          r={screenPx(VERTEX_PX, zoom)}
          fill="#ffffff"
          stroke={color}
          strokeWidth={screenPx(1.5, zoom)}
        />
      ))}
    </g>
  );
}

/** A ring in the class colour around the vertex, and its 1-based number beside it. */
function HighlightedVertex({
  vertex,
  zoom,
}: {
  readonly vertex: PaintedVertex;
  readonly zoom: number;
}): JSX.Element {
  const [x, y] = vertex.point;
  const radius = screenPx(VERTEX_PX * 2, zoom);
  return (
    <g data-testid="highlighted-vertex" data-vertex-index={vertex.index}>
      <circle
        cx={x}
        cy={y}
        r={radius}
        fill="none"
        stroke="#ffffff"
        strokeWidth={screenPx(4, zoom)}
      />
      <circle
        cx={x}
        cy={y}
        r={radius}
        fill="none"
        stroke={vertex.color}
        strokeWidth={screenPx(2, zoom)}
      />
      <text
        data-testid="highlighted-vertex-number"
        x={x + radius + screenPx(3, zoom)}
        y={y - radius}
        fill="#ffffff"
        fontFamily="system-ui, sans-serif"
        fontWeight={700}
        fontSize={screenPx(LABEL_PX + 1, zoom)}
        paintOrder="stroke"
        stroke={vertex.color}
        strokeWidth={screenPx(3, zoom)}
        strokeLinejoin="round"
      >
        {vertex.index + 1}
      </text>
    </g>
  );
}

/**
 * The grip, vertex or insertion point under the pointer, drawn hot: the shape's
 * own white dot, grown, and ringed in its class colour — the same dot the grip
 * is at rest, so the promise reads as that grip, nearer, and never as a dark
 * stranger laid over it.
 *
 * `body` and `empty` draw nothing: a hot body is the committed layer's to fill,
 * and empty canvas has nothing to promise. An `edge` shows where a double-click
 * would insert a vertex — the one affordance with no shape of its own, and since
 * #567 no cursor of its own either, so this is the whole of the hint.
 */
function HotTarget({
  hot,
  color,
  zoom,
}: {
  readonly hot: Target;
  readonly color: string;
  readonly zoom: number;
}): JSX.Element | null {
  const ring = { fill: "#ffffff", stroke: color, strokeWidth: screenPx(GRIP_STROKE_PX + 0.5, zoom) };
  if (hot.kind === "handle") {
    return (
      <circle
        data-testid="hot-handle"
        cx={hot.point[0]}
        cy={hot.point[1]}
        r={screenPx((HANDLE_PX / 2) * 1.35, zoom)}
        {...ring}
      />
    );
  }
  if (hot.kind === "rotate") {
    return (
      <circle
        data-testid="hot-rotate"
        cx={hot.point[0]}
        cy={hot.point[1]}
        r={screenPx(HANDLE_PX * 0.75, zoom)}
        {...ring}
      />
    );
  }
  if (hot.kind === "vertex") {
    return (
      <circle
        data-testid="hot-vertex"
        cx={hot.point[0]}
        cy={hot.point[1]}
        r={screenPx(VERTEX_PX * 1.5, zoom)}
        {...ring}
      />
    );
  }
  if (hot.kind === "edge") {
    return (
      <circle
        data-testid="hot-edge"
        cx={hot.point[0]}
        cy={hot.point[1]}
        r={screenPx(VERTEX_PX + 1, zoom)}
        fill="none"
        stroke={color}
        strokeWidth={screenPx(1.5, zoom)}
        strokeDasharray={DASH}
      />
    );
  }
  return null;
}

/**
 * A proposal's identity in the session: what it is written as and where it lies.
 * Two candidates of one answer never share a class and an outline.
 */
function suggestionKey(suggestion: PaintedSuggestion): string {
  const { geometry } = suggestion;
  const where =
    geometry.type === "bbox"
      ? `${geometry.x},${geometry.y},${geometry.width},${geometry.height}`
      : geometry.points.map((point) => point.join(",")).join(" ");
  return `${suggestion.labelClass}|${geometry.type}|${where}`;
}

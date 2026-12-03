/**
 * The SVG vocabulary: a box, a polygon, a path, and their grips.
 *
 * ## The look: the class colour, and no black anywhere
 *
 * A shape is its class colour and nothing else — a 1.5px stroke in it with
 * round joins over a soft fill of it (14%), the stroke a little heavier and the
 * fill a little stronger under the pointer, and heavier again when selected —
 * selection is a weight, never a second hue. No dark under-stroke, no dark halo, no dark grip ring: a
 * black edge is what made a frame of forty boxes read as forty black boxes. A
 * *selected* shape alone stands on a thin white under-stroke, which lifts it off
 * a dark or busy photograph without adding a second hue. Grips and vertices are
 * white dots ringed in the class colour, round, at exactly the positions the hit
 * test measures. A shape's name is its tag — an HTML chip floating above it on a
 * leader, in `ShapeTags` — which the pane hit-tests like the shape itself: a
 * press on the chip selects, and still nothing drawn is a press's target.
 *
 * Presentational and nothing else. **No element in this file carries a pointer
 * handler**, and that is the concrete dividend of a headless hit test rather
 * than a style preference: `resolveTarget` already answers what is under a point
 * — grip, vertex, body, edge or nothing, in a stated precedence — so the root
 * `<svg>` handles every pointer event and these draw what it decided.
 *
 * v1 did the opposite and paid for it in the props list: `onPointerDown`,
 * `onResizeStart`, `onMoveStart`, `onVertexMoveStart`, `onVertexDelete`,
 * `onEdgeDoubleClick` and `onVertexClick` were threaded into each shape
 * component, once per shape *type*, so the hit precedence was spread across the
 * DOM's own z-order and could never be stated in one place — which is exactly
 * how a grip belonging to one box came to be reachable through another.
 *
 * Both layers therefore carry `pointer-events: none`, so no shape can ever be a
 * press's target.
 *
 * ## That attribute is load-bearing, and the bug it prevents is invisible
 *
 * Without it the whole keyboard silently stops working after a polygon is closed
 * by clicking its first vertex, and nothing anywhere reports an error.
 *
 * The chain, measured in Chrome rather than reasoned about: a shape is the hit
 * target of the press → React 19 flushes discrete events **synchronously**, so
 * the machine's commit removes that shape *during* the event → the browser then
 * runs its own focus fixup for the `mousedown`, which resolves the nearest
 * focusable ancestor of a node that is no longer in the document → it finds
 * nothing and focus lands on `<body>` → the focus root has blurred, and every
 * shortcut is dead until the canvas is clicked again. Observed as
 * `focusout target=annotator-root relatedTarget=null` between `mousedown` and
 * `pointerup`, with no `blur()` call anywhere and the root still connected.
 *
 * With the layers inert the target is the `<svg>` itself, which no commit ever
 * removes, and no `focusout` fires at all. This was verified by removing the
 * attribute and watching the bug come back, so it is one fix and not two.
 *
 * v1 could not have this fix: its shapes carried the handlers, so they *had* to be
 * hit targets. A headless hit test is what makes an inert render layer possible.
 *
 * ## Every size is a screen size, and most of them are variables
 *
 * The `<svg>` is laid out at the asset's native size inside a scaled wrapper, so
 * a user unit is an asset pixel. A 2 written here would be 2 *asset* pixels.
 * Everything visual is therefore divided by the zoom — but *where* that division
 * happens matters.
 *
 * Anything drawn once per annotation reads a CSS custom property published by the
 * stage (`stageScreenSizes`), so its attributes never mention the zoom and a wheel
 * notch costs one style write rather than four per shape. Anything drawn only for
 * a *selected* shape — grips, vertex dots — still divides here through
 * `screenPx(…, zoom)`, because there is at most a handful of them and a variable
 * per grip attribute would buy nothing.
 */

import type { JSX } from "react";

import { BBOX_HANDLES, bboxHandlePositions } from "../../core/geometry/bbox";
import { obbCorners, obbHandlePositions, obbRotateBase, obbRotateHandle } from "../../core/geometry/obb";
import { ROTATE_HANDLE_OFFSET_PX } from "../../core/geometry/tolerance";
import {
  VERTEX_VISIBILITY,
  type BboxGeometry,
  type ObbGeometry,
  type Point,
  type PolygonGeometry,
  type PolylineGeometry,
  type VertexVisibility,
} from "../../core/types";
import { polylineRuns, screenPx } from "./paint";
import type { PaintedAnnotation, PolylineRun } from "./paint";

/** Stroke thickness, in screen pixels, for an unselected shape. */
export const STROKE_PX = 1.5;

/** …under the pointer (its own shape or its chip)… */
export const HOT_STROKE_PX = 2;

/** …and for a selected one, so selection reads without relying on colour alone. */
export const SELECTED_STROKE_PX = 3;

/**
 * How far a selected shape's white under-stroke reaches past its own stroke on
 * each side, in screen pixels. Drawn as a multiple of the selected stroke, so it
 * rides `--vs-stroke-selected` with a `calc` rather than costing the stage a
 * variable of its own.
 */
export const SELECTED_HALO_PX = 1.5;

/** A resize grip's diameter, in screen pixels: a round dot centred on the handle. */
export const HANDLE_PX = 9;

/** The radius of a polygon or path vertex dot, in screen pixels. */
export const VERTEX_PX = 3.5;

/** The class-colour ring round a grip or a vertex dot, in screen pixels. */
export const GRIP_STROKE_PX = 1.75;

/** Tag type size, in screen pixels — `ShapeTags`, and the highlighted vertex's number. */
export const LABEL_PX = 11;

/**
 * An occluded polyline run's dash and gap, in screen pixels: short and widely
 * spaced, so it reads apart from the drawing preview's `6 4` and a suggestion's
 * `5 3`. Exactly one and three unselected strokes, which is what lets a run
 * derive it from `--vs-stroke` rather than costing the stage another variable.
 */
export const OCCLUDED_DASH_PX = [STROKE_PX, 3 * STROKE_PX] as const;

const OCCLUDED_RUN_DASH = "var(--vs-stroke) calc(var(--vs-stroke) * 3)";

/** `OCCLUDED_DASH_PX` as a `stroke-dasharray`, each length scaled by `perScreenPx`. */
export function occludedDash(perScreenPx: number): string {
  return OCCLUDED_DASH_PX.map((length) => length * perScreenPx).join(" ");
}

/**
 * The screen sizes a whole document draws with, as CSS custom properties for the
 * stage to carry.
 *
 * ## Why these are variables rather than attributes
 *
 * A stroke width written as an attribute is `screenPx(2, zoom)`, so `zoom` is an
 * input to every shape: a wheel notch changes it, `AnnotationLayer`'s `memo`
 * correctly fails to bail out, and React rewrites the attributes on every
 * annotation. That was measured at **880 records for one notch** on the
 * 220-annotation bench scene, against 0 for a pan and 3 for a whole drag.
 *
 * A custom property inherits, so the same numbers written **once on the stage**
 * reach every shape without React touching any of them. The per-shape attributes
 * stop mentioning the zoom, the diff finds no work, and a notch costs one style
 * write per variable instead of one per attribute per shape. The tags ride the
 * same mechanism: `--vs-tag-scale` draws each one at screen size from an
 * asset-pixel anchor (`ShapeTags`), so a tag's props do not mention the zoom
 * either.
 *
 * ## Why not `vector-effect="non-scaling-stroke"`, the obvious alternative
 *
 * Because it does nothing here, and that is measured rather than reasoned about.
 * It compensates for transforms up to the **SVG viewport**, and this stage scales
 * an HTML *ancestor* of the `<svg>` with a CSS transform. Two identical rects, one
 * carrying the attribute and one not, paint the same width at every zoom — 2.05px
 * at zoom 1, 4.05 at 2, 8.05 at 4. It would also have reached only the strokes,
 * and a tag is not one.
 *
 * ## What stays on `screenPx`, which is not an oversight
 *
 * Grips and vertex dots, drawn only for a *selected* shape and so contributing
 * nothing to the 880; and everything in `TransientLayer`, which is not memoized
 * because its props move by design, so making it zoom-independent would buy
 * nothing. `screenPx` is still the rule for anything that is not a whole document.
 */
export function stageScreenSizes(zoom: number): Readonly<Record<string, string>> {
  const ratio = (screenPixels: number): string => String(screenPx(screenPixels, zoom));
  return {
    "--vs-stroke": ratio(STROKE_PX),
    "--vs-stroke-selected": ratio(SELECTED_STROKE_PX),
    // The inverse of the zoom: what draws every tag at screen size from an
    // asset-pixel anchor — see `ShapeTags`.
    "--vs-tag-scale": ratio(1),
  };
}

/** How translucent a shape's interior is. A fill, not a colour — see `classColor`. */
export const FILL_OPACITY = 0.14;

/** …when the pointer is over it… */
export const HOT_FILL_OPACITY = 0.2;

/** …and when it is selected. */
export const SELECTED_FILL_OPACITY = 0.22;

/** A path's stroke at rest. A path has no interior to carry its weight, so its line is nearly whole. */
const PATH_OPACITY = 0.85;

function fillOf(hot: boolean, selected: boolean): number {
  return selected ? SELECTED_FILL_OPACITY : hot ? HOT_FILL_OPACITY : FILL_OPACITY;
}

/** The selected shape's white under-stroke, as a `stroke-width` riding the stage's variable. */
const HALO_WIDTH = `calc(var(--vs-stroke-selected) * ${(SELECTED_STROKE_PX + 2 * SELECTED_HALO_PX) / SELECTED_STROKE_PX})`;

/** White, a touch under whole, so the photograph shows through the band at its edges. */
const HALO_OPACITY = 0.9;

function pointsAttribute(points: readonly Point[]): string {
  return points.map((point) => `${point[0]},${point[1]}`).join(" ");
}

interface ShapeProps {
  readonly shape: PaintedAnnotation;
  readonly zoom: number;
  /** Whether selection grows grips and vertex dots — `false` in a viewer. */
  readonly handles: boolean;
}

/**
 * The hot stroke, as a multiple of the rest stroke rather than a third stage
 * variable: a wheel notch keeps writing the same four style properties.
 */
const HOT_STROKE = `calc(var(--vs-stroke) * ${HOT_STROKE_PX / STROKE_PX})`;

/**
 * Which stroke a shape draws with.
 *
 * A `var()` reference and not a number, so the string is the same at every zoom —
 * see `stageScreenSizes`. It still changes when the shape is *selected* or hot,
 * which is a document or pointer change and not a viewport one.
 */
function strokeOf(selected: boolean, hot = false): string {
  if (selected) return "var(--vs-stroke-selected)";
  return hot ? HOT_STROKE : "var(--vs-stroke)";
}

/** An axis-aligned box: its outline, its interior, and nothing else. */
export function BboxShape({ geometry, color, hot, selected }: {
  readonly geometry: BboxGeometry;
  readonly color: string;
  readonly hot: boolean;
  readonly selected: boolean;
}): JSX.Element {
  return (
    <rect
      x={geometry.x}
      y={geometry.y}
      width={geometry.width}
      height={geometry.height}
      fill={color}
      fillOpacity={fillOf(hot, selected)}
      stroke={color}
      strokeLinejoin="round"
      style={{ strokeWidth: strokeOf(selected, hot) }}
    />
  );
}

/** A rotated box: its four turned corners, filled like a box. */
export function ObbShape({ geometry, color, hot, selected }: {
  readonly geometry: ObbGeometry;
  readonly color: string;
  readonly hot: boolean;
  readonly selected: boolean;
}): JSX.Element {
  return (
    <polygon
      data-obb-angle={geometry.angle}
      points={pointsAttribute(obbCorners(geometry))}
      fill={color}
      fillOpacity={fillOf(hot, selected)}
      stroke={color}
      strokeLinejoin="round"
      style={{ strokeWidth: strokeOf(selected, hot) }}
    />
  );
}

/** A closed polygon. The closing edge is implicit, so `<polygon>` and not `<polyline>`. */
export function PolygonShape({ geometry, color, hot, selected }: {
  readonly geometry: PolygonGeometry;
  readonly color: string;
  readonly hot: boolean;
  readonly selected: boolean;
}): JSX.Element {
  return (
    <polygon
      points={pointsAttribute(geometry.points)}
      fill={color}
      fillOpacity={fillOf(hot, selected)}
      stroke={color}
      style={{ strokeWidth: strokeOf(selected, hot) }}
      strokeLinejoin="round"
    />
  );
}

/**
 * The white under-stroke a selected closed shape stands on: drawn before it,
 * unfilled, so what shows is a band either side of the class stroke. White and
 * never black — it lifts the selection off a dark or busy photograph without a
 * second hue, and on a bright one it is all but invisible, which is fine: there
 * the class colour already holds.
 */
function SelectionHalo({ geometry }: {
  readonly geometry: BboxGeometry | ObbGeometry | PolygonGeometry;
}): JSX.Element {
  const common = {
    "data-selection-halo": "",
    fill: "none",
    stroke: "#ffffff",
    strokeOpacity: HALO_OPACITY,
    strokeLinejoin: "round" as const,
    style: { strokeWidth: HALO_WIDTH },
  };
  if (geometry.type === "bbox") {
    return <rect x={geometry.x} y={geometry.y} width={geometry.width} height={geometry.height} {...common} />;
  }
  const points = geometry.type === "obb" ? obbCorners(geometry) : geometry.points;
  return <polygon points={pointsAttribute(points)} {...common} />;
}

/**
 * The eight resize grips of a selected box: white dots ringed in the class
 * colour.
 *
 * Drawn from `bboxHandlePositions`, the same function `nearestHandle` measures
 * against, so what is painted and what can be grabbed cannot drift apart. Round
 * rather than square: the grab radius a grip stands for is a circle too.
 */
export function Grips({ geometry, color, zoom, hotHandle }: {
  readonly geometry: BboxGeometry | ObbGeometry;
  readonly color: string;
  readonly zoom: number;
  readonly hotHandle: string | null;
}): JSX.Element {
  const positions =
    geometry.type === "obb" ? obbHandlePositions(geometry) : bboxHandlePositions(geometry);
  const radius = screenPx(HANDLE_PX / 2, zoom);
  return (
    <g>
      {geometry.type === "obb" && (
        <RotateGrip geometry={geometry} color={color} zoom={zoom} hot={hotHandle === "rotate"} />
      )}
      {BBOX_HANDLES.map((handle) => {
        const [x, y] = positions[handle];
        return (
          <circle
            key={handle}
            data-handle={handle}
            cx={x}
            cy={y}
            r={radius}
            fill={handle === hotHandle ? color : "#ffffff"}
            stroke={color}
            strokeWidth={screenPx(GRIP_STROKE_PX, zoom)}
          />
        );
      })}
    </g>
  );
}

/** The rotation grip, on a stem from the middle of the box's uppermost side. */
function RotateGrip({ geometry, color, zoom, hot }: {
  readonly geometry: ObbGeometry;
  readonly color: string;
  readonly zoom: number;
  readonly hot: boolean;
}): JSX.Element {
  const [x, y] = obbRotateHandle(geometry, screenPx(ROTATE_HANDLE_OFFSET_PX, zoom));
  const [sx, sy] = obbRotateBase(geometry);
  return (
    <g>
      <line
        x1={sx}
        y1={sy}
        x2={x}
        y2={y}
        stroke={color}
        strokeWidth={screenPx(1.5, zoom)}
        strokeLinecap="round"
      />
      <circle
        data-handle="rotate"
        cx={x}
        cy={y}
        r={screenPx(HANDLE_PX / 2 + 1, zoom)}
        fill={hot ? color : "#ffffff"}
        stroke={color}
        strokeWidth={screenPx(GRIP_STROKE_PX, zoom)}
      />
    </g>
  );
}

/**
 * The draggable vertices of a selected polygon or polyline. An occluded polyline
 * vertex is hollow with a dashed outline, the same signal its run carries.
 */
export function Vertices({ points, color, zoom, hotIndex, visibility }: {
  readonly points: readonly Point[];
  readonly color: string;
  readonly zoom: number;
  readonly hotIndex: number | null;
  readonly visibility?: readonly VertexVisibility[] | undefined;
}): JSX.Element {
  const radius = screenPx(VERTEX_PX, zoom);
  return (
    <g>
      {points.map((point, index) => {
        const occluded = visibility?.[index] === VERTEX_VISIBILITY.OCCLUDED;
        return (
          <circle
            // A vertex *is* its position — `state.ts` says so, and there is nothing
            // else to name it by. The index is the honest key here.
            key={index}
            data-vertex={index}
            data-occluded={occluded ? "true" : undefined}
            cx={point[0]}
            cy={point[1]}
            r={radius}
            fill={index === hotIndex ? color : occluded ? "none" : "#ffffff"}
            stroke={color}
            strokeWidth={screenPx(GRIP_STROKE_PX, zoom)}
            strokeDasharray={occluded ? occludedDash(screenPx(0.5, zoom)) : undefined}
          />
        );
      })}
    </g>
  );
}

/**
 * An open path. `<polyline>` and not `<polygon>`, and it is never filled.
 *
 * A fill on an open path is not undefined — SVG closes it implicitly to paint the
 * interior — so a lane drawn with `fill` would show a translucent wedge between
 * its ends that no annotation contains. `fill="none"` is therefore load-bearing
 * rather than stylistic, and it is why `hot` moves the *stroke* here where it
 * moves the fill on a closed shape: a little under whole at rest, whole when hot
 * or selected. A selected path stands on the same white under-stroke a closed
 * shape does.
 */
export function PolylineShape({ geometry, color, hot, selected }: {
  readonly geometry: PolylineGeometry;
  readonly color: string;
  readonly hot: boolean;
  readonly selected: boolean;
}): JSX.Element {
  const runs = polylineRuns(geometry);
  const run = ({ points, occluded }: PolylineRun, key?: number): JSX.Element => (
    <polyline
      key={key}
      data-occluded={occluded ? "true" : undefined}
      points={pointsAttribute(points)}
      fill="none"
      stroke={color}
      strokeOpacity={hot || selected ? 1 : PATH_OPACITY}
      strokeLinecap="round"
      strokeLinejoin="round"
      style={{
        strokeWidth: strokeOf(selected, hot),
        ...(occluded ? { strokeDasharray: OCCLUDED_RUN_DASH } : {}),
      }}
    />
  );
  // One element for the common case, so an unselected polyline with nothing
  // occluded draws exactly as it always has.
  if (!selected && runs.length === 1 && !runs[0].occluded) return run(runs[0]);
  return (
    <g>
      {selected && (
        <polyline
          data-selection-halo=""
          points={pointsAttribute(geometry.points)}
          fill="none"
          stroke="#ffffff"
          strokeOpacity={HALO_OPACITY}
          strokeLinecap="round"
          strokeLinejoin="round"
          style={{ strokeWidth: HALO_WIDTH }}
        />
      )}
      {runs.map((one, index) => run(one, index))}
    </g>
  );
}

/**
 * One committed annotation: its shape, and — while it is selected — the white
 * under-stroke and the grips. Its name is its tag, which `ShapeTags` draws for
 * every shape, selected or not.
 *
 * Grips and vertices are drawn only for a selected shape, which mirrors
 * `resolveTarget` — it looks for a handle or a vertex only among the *selected*
 * annotations, so painting them on an unselected one would offer a grip that
 * cannot be taken. `handles` is the same mirror for the read-only mode:
 * a viewer's press cannot take a grip either, so none is painted — selection
 * there is the stroke and its halo. The one exception is a polyline's vertex
 * dots, which carry its recorded visibility (the hollow occluded marker) and so
 * are information a viewer reads, not only a grip.
 */
export function AnnotationShape({ shape, zoom, handles }: ShapeProps): JSX.Element {
  return (
    <g data-annotation-id={shape.id} data-label-class={shape.labelClass}>
      {shape.selected && shape.geometry.type !== "polyline" && (
        <SelectionHalo geometry={shape.geometry} />
      )}
      {shape.geometry.type === "bbox" ? (
        <BboxShape
          geometry={shape.geometry}
          color={shape.color}
          hot={shape.hot}
          selected={shape.selected}
        />
      ) : shape.geometry.type === "obb" ? (
        <ObbShape
          geometry={shape.geometry}
          color={shape.color}
          hot={shape.hot}
          selected={shape.selected}
        />
      ) : shape.geometry.type === "polyline" ? (
        <PolylineShape
          geometry={shape.geometry}
          color={shape.color}
          hot={shape.hot}
          selected={shape.selected}
        />
      ) : (
        <PolygonShape
          geometry={shape.geometry}
          color={shape.color}
          hot={shape.hot}
          selected={shape.selected}
        />
      )}
      {handles && shape.selected && (shape.geometry.type === "bbox" || shape.geometry.type === "obb") && (
        <Grips geometry={shape.geometry} color={shape.color} zoom={zoom} hotHandle={null} />
      )}
      {shape.selected &&
        ((handles && shape.geometry.type === "polygon") || shape.geometry.type === "polyline") && (
        <Vertices
          points={shape.geometry.points}
          color={shape.color}
          zoom={zoom}
          hotIndex={null}
          visibility={shape.geometry.type === "polyline" ? shape.geometry.visibility : undefined}
        />
      )}
    </g>
  );
}

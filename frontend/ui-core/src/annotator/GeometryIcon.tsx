/**
 * The annotator's glyph for each geometry, and there is exactly one of each.
 *
 * Every surface that names a shape by an icon draws it from here — the tool
 * rail, the context bar's armed tool, the suggest bar's shape choice, the model
 * picker's kinds and the scan's draw strip — so one shape has one glyph across
 * the product. The class editor and the schema marks draw the coloured,
 * filled cousin of the same shapes at row size (`patterns/ShapeGlyph.tsx`),
 * on the same grammar: a box carries its corner grips, a polygon and a line
 * their vertices, a figure its skeleton.
 *
 * ## Drawn, not borrowed
 *
 * lucide has no icon for an annotation shape. What stood in for them said
 * something else: `Square` is a stop button, `Spline` a curve tool, `Waypoints`
 * a graph, `RotateCwSquare` an action and `Share2` the share icon. These are
 * drawn on lucide's own 24-unit grid instead, as the canvas hands them to you:
 *
 * - **box** — a landscape box with solid grips on its corners;
 * - **rotated box** — the same box turned, drawn a little smaller so it weighs
 *   what the box weighs;
 * - **polygon** — a closed path with its vertices, wider than the box because
 *   cut corners give back area the eye misses;
 * - **polyline** — an open path that visibly stops at both ends;
 * - **keypoints** — a figure's head, shoulders and hips on a faint skeleton;
 * - **mask** — a painted region, filled the way the canvas fills one.
 *
 * ## One optical stroke
 *
 * Every glyph renders a 1.5px line whatever its size — the arithmetic
 * `absoluteStrokeWidth` does for lucide, done here for the drawn ones — so a
 * 12px chip and the rail's 18px button carry the weight of the text beside
 * them. The size is a number for that reason, and it is set as the element's
 * own style so a button primitive's default icon size cannot override it.
 */

import { MousePointer2 } from "lucide-react";
import type { JSX, ReactNode } from "react";

/** The rendered line weight, in CSS pixels, at every size. */
const STROKE_PX = 1.5;

export interface GeometryIconProps {
  /**
   * A `Tool`, or a geometry name that is not one — the suggest bar passes the
   * shape it asks a model for, and the strip passes a geometry declared before
   * it is drawable (`mask` and `keypoints` today). Anything unrecognised answers
   * the pointer, which is what `select` draws.
   */
  readonly tool: string;
  /** The glyph's size in pixels: 18 on the rail, 16 in a bar, 12–14 in a chip. */
  readonly size?: number;
  readonly className?: string;
}

type Point = readonly [number, number];

function Drawn({
  size,
  className,
  children,
}: {
  readonly size: number;
  readonly className?: string | undefined;
  readonly children: ReactNode;
}): JSX.Element {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={(STROKE_PX * 24) / size}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={className === undefined ? "shrink-0" : `shrink-0 ${className}`}
      style={{ width: size, height: size }}
    >
      {children}
    </svg>
  );
}

function points(list: readonly Point[]): string {
  return list.map((point) => point.join(",")).join(" ");
}

/** A grip as the canvas draws one: a small solid square on a corner. */
function Grips({ at }: { readonly at: readonly Point[] }): JSX.Element {
  return (
    <>
      {at.map(([x, y]) => (
        <rect key={`${x},${y}`} x={x - 1.6} y={y - 1.6} width={3.2} height={3.2} rx={0.5} fill="currentColor" stroke="none" />
      ))}
    </>
  );
}

/** A vertex: a small solid dot on the path. */
function Vertices({ at }: { readonly at: readonly Point[] }): JSX.Element {
  return (
    <>
      {at.map(([x, y]) => (
        <circle key={`${x},${y}`} cx={x} cy={y} r={1.65} fill="currentColor" stroke="none" />
      ))}
    </>
  );
}

const BOX: readonly Point[] = [
  [4.5, 6.5],
  [19.5, 6.5],
  [19.5, 17.5],
  [4.5, 17.5],
];

const ROTATED: readonly Point[] = [
  [5.5, 7.5],
  [18.5, 7.5],
  [18.5, 16.5],
  [5.5, 16.5],
];

const POLYGON: readonly Point[] = [
  [4.5, 15],
  [8, 5.5],
  [16.5, 4],
  [20, 11.5],
  [14, 19.5],
];

const LINE: readonly Point[] = [
  [3.5, 18],
  [9, 9],
  [15, 15],
  [20.5, 6],
];

/** A head, two shoulders and two hips. */
const FIGURE: readonly Point[] = [
  [12, 4.5],
  [6.5, 10.5],
  [17.5, 10.5],
  [8.5, 19.5],
  [15.5, 19.5],
];

function geometryPaths(tool: string): JSX.Element | null {
  switch (tool) {
    case "bbox":
      return (
        <>
          <rect x={4.5} y={6.5} width={15} height={11} />
          <Grips at={BOX} />
        </>
      );
    case "obb":
      return (
        <g transform="rotate(-24 12 12)">
          <rect x={5.5} y={7.5} width={13} height={9} />
          <Grips at={ROTATED} />
        </g>
      );
    case "polygon":
      return (
        <>
          <polygon points={points(POLYGON)} />
          <Vertices at={POLYGON} />
        </>
      );
    case "polyline":
    case "polyline_3d":
      return (
        <>
          <polyline points={points(LINE)} />
          <Vertices at={LINE} />
        </>
      );
    case "keypoints":
      return (
        <>
          <path d="M12 4.5L6.5 10.5L8.5 19.5M12 4.5L17.5 10.5L15.5 19.5" strokeOpacity={0.7} />
          <Vertices at={FIGURE} />
        </>
      );
    case "mask":
      return (
        <path
          d="M7 5.5C11 3.5 17 4.5 19 8C21 11.5 18.5 14 19 17C19.5 19.5 15 20.5 12 19C9 17.5 6.5 19.5 4.5 17C2.5 14.5 4.5 11.5 4.5 9.5C4.5 7.5 5.5 6.3 7 5.5Z"
          fill="currentColor"
          fillOpacity={0.22}
        />
      );
    default:
      return null;
  }
}

/** One glyph per geometry, or the pointer for `select` and anything unrecognised. */
export function GeometryIcon({ tool, size = 16, className }: GeometryIconProps): JSX.Element {
  const paths = geometryPaths(tool);
  if (paths === null) {
    return (
      <MousePointer2
        size={size}
        strokeWidth={STROKE_PX}
        absoluteStrokeWidth
        aria-hidden="true"
        className={className === undefined ? "shrink-0" : `shrink-0 ${className}`}
        style={{ width: size, height: size }}
      />
    );
  }
  return (
    <Drawn size={size} className={className}>
      {paths}
    </Drawn>
  );
}

/**
 * A track: one object followed across frames — the same box, its earlier frames
 * stacked behind it and fading. The rail's Tracks button, the scan bar's, and an
 * object row's track mark.
 */
export function TracksIcon({ size = 16, className }: { readonly size?: number; readonly className?: string }): JSX.Element {
  return (
    <Drawn size={size} className={className}>
      <path d="M7.5 11.5H3.5V20.5H12.5V16.5" strokeOpacity={0.4} />
      <path d="M11.5 7.5H7.5V16.5H16.5V12.5" strokeOpacity={0.7} />
      <rect x={11.5} y={3.5} width={9} height={9} rx={1} />
    </Drawn>
  );
}

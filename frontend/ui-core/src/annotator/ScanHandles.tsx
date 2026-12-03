/**
 * What is drawn over a scan view for the label in hand: the selected cuboid's
 * outline, face handles and yaw ring — over a top-down view also its footprint
 * and a yaw handle where its heading crosses the ring; the selected polyline's
 * line and a handle on each vertex; and the box or line being drawn.
 *
 * The picture's rule for a canvas: **class colour and white, never black**. The
 * selected and the drafted label stand on a white under-stroke in their class
 * colour (the points draw the others, thinner, in theirs); a handle is a white
 * dot ringed in the class colour; the edges a box's own body hides are dashed.
 *
 * Positioned by `scanHandleLayout`, the same projection the editor's hit test
 * measures against, so a handle sits where a press finds it. It takes no input:
 * every press reaches the canvas, and the engine decides what it hit.
 */

import {
  cuboidCorners3D,
  facesCamera,
  isCuboidScanAnnotation,
  scanHandleLayout,
  scanVertexLayout,
  screenOf,
  screenVertices,
  type Cuboid3DGeometry,
  type CuboidFace,
  type Point,
  type Point3D,
  type ScanHandleLayout,
  type ScanAnnotation,
  type Scene3D,
  type ScreenVertex,
} from "@visionset/annotator";
import { WHITE_INK } from "@visionset/annotator/react";
import type { JSX } from "react";

const HANDLE_PX = 5;
const YAW_HANDLE_PX = 6;
const VERTEX_PX = 4;
const LINE_PX = 2;
const UNDER_PX = 4;

/** For each corner bit, the face on either side: along (back, front), across (left, right), up (top, bottom). */
const FACE_OF_BIT: readonly (readonly [CuboidFace, CuboidFace])[] = [
  ["back", "front"],
  ["left", "right"],
  ["top", "bottom"],
];

export interface ScanHandlesProps {
  readonly scene: Scene3D;
  /** The class colour of a label, by its class. */
  readonly colorOf: (labelClass: string) => string;
  /** The box being drawn, and its class. */
  readonly draftBox?: Cuboid3DGeometry | null;
  /** The polyline being drawn: its placed vertices, then where the pointer is. */
  readonly draftLine?: readonly Point3D[];
  /** The vertices placed so far of a polyline being drawn. */
  readonly draft?: readonly Point3D[];
  readonly draftClass?: string | null;
  readonly testIdPrefix?: string;
  /** The outline alone, for a view whose presses do not reach the editor. */
  readonly outlineOnly?: boolean;
}

export function ScanHandles({ scene, colorOf, draftBox = null, draftLine = [], draft = [], draftClass = null, testIdPrefix = "scan", outlineOnly = false }: ScanHandlesProps): JSX.Element | null {
  const layout = scanHandleLayout(scene);
  const vertices = scanVertexLayout(scene);
  const drafted = draft.length === 0 ? null : screenVertices(scene, draft);
  const drawing = draftBox !== null || draftLine.length >= 2 || drafted !== null;
  const target = drawing ? "draft" : (layout?.id ?? vertices?.id);
  if (target === undefined) return null;
  const selected = target === "draft" ? undefined : scene.document.annotations.get(target);
  const color = colorOf(selected?.label_class ?? draftClass ?? "");
  const { width, height } = scene.viewport;
  const handles = !outlineOnly;
  return (
    <svg
      data-testid={`${testIdPrefix}-handles`}
      data-target={target}
      className="pointer-events-none absolute left-0 top-0"
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      aria-hidden="true"
    >
      <Outlines scene={scene} selected={selected} draftBox={draftBox} draftLine={draftLine} color={color} testIdPrefix={testIdPrefix} />
      {handles && layout !== null && <CuboidHandles layout={layout} topDown={scene.view === "top-down"} testIdPrefix={testIdPrefix} color={color} />}
      {handles && vertices !== null && <VertexHandles vertices={vertices.vertices} testId={`${testIdPrefix}-vertex`} color={color} />}
      {drafted !== null && <VertexHandles vertices={drafted} testId={`${testIdPrefix}-draft-vertex`} color={color} />}
    </svg>
  );
}

/** The selected label's outline, and the box or line being drawn. */
function Outlines({
  scene,
  selected,
  draftBox,
  draftLine,
  color,
  testIdPrefix,
}: {
  readonly scene: Scene3D;
  readonly selected: ScanAnnotation | undefined;
  readonly draftBox: Cuboid3DGeometry | null;
  readonly draftLine: readonly Point3D[];
  readonly color: string;
  readonly testIdPrefix: string;
}): JSX.Element {
  return (
    <>
      {selected !== undefined &&
        (isCuboidScanAnnotation(selected) ? (
          <BoxOutline scene={scene} geometry={selected.geometry} color={color} testId={`${testIdPrefix}-outline`} />
        ) : (
          <LineOutline scene={scene} points={selected.geometry.points} color={color} testId={`${testIdPrefix}-outline`} />
        ))}
      {draftBox !== null && <BoxOutline scene={scene} geometry={draftBox} color={color} testId={`${testIdPrefix}-draft`} />}
      {draftLine.length >= 2 && <LineOutline scene={scene} points={draftLine} color={color} testId={`${testIdPrefix}-draft`} />}
    </>
  );
}

/** A path drawn twice: the white under-stroke, then the class colour over it. */
function Stroked({ d, color, dashed = false, testId }: { readonly d: string; readonly color: string; readonly dashed?: boolean; readonly testId?: string }): JSX.Element | null {
  if (d === "") return null;
  return (
    <g data-testid={testId} fill="none" strokeLinecap="round" strokeLinejoin="round">
      <path d={d} style={{ stroke: WHITE_INK }} strokeWidth={dashed ? UNDER_PX - 1 : UNDER_PX} strokeOpacity={dashed ? 0.6 : 0.9} {...(dashed ? { strokeDasharray: "4 3" } : {})} />
      <path d={d} style={{ stroke: color }} strokeWidth={dashed ? LINE_PX - 0.75 : LINE_PX} {...(dashed ? { strokeDasharray: "4 3" } : {})} />
    </g>
  );
}

function BoxOutline({ scene, geometry, color, testId }: { readonly scene: Scene3D; readonly geometry: Cuboid3DGeometry; readonly color: string; readonly testId: string }): JSX.Element | null {
  const { camera, frame, viewport } = scene;
  const corners = cuboidCorners3D(geometry, frame).map((corner) => screenOf(camera, frame, viewport, corner));
  if (corners.some((corner) => corner === null)) return null;
  const at = corners as readonly Point[];
  const facing = new Set((["front", "back", "left", "right", "top", "bottom"] as const).filter((face) => facesCamera(geometry, frame, camera, face)));
  let front = "";
  let back = "";
  for (let a = 0; a < 8; a += 1) {
    for (const bit of [0, 1, 2]) {
      const b = a | (1 << bit);
      if (b === a) continue;
      const faces = [0, 1, 2].filter((one) => one !== bit).map((one) => FACE_OF_BIT[one]![(a >> one) & 1]!);
      const d = `M${at[a]![0]},${at[a]![1]}L${at[b]![0]},${at[b]![1]}`;
      if (faces.some((face) => facing.has(face))) front += d;
      else back += d;
    }
  }
  return (
    <g data-testid={testId}>
      <Stroked d={back} color={color} dashed />
      <Stroked d={front} color={color} />
    </g>
  );
}

function LineOutline({ scene, points, color, testId }: { readonly scene: Scene3D; readonly points: readonly Point3D[]; readonly color: string; readonly testId: string }): JSX.Element {
  let d = "";
  let pen = false;
  for (const point of points) {
    const at = screenOf(scene.camera, scene.frame, scene.viewport, point);
    if (at === null) {
      pen = false;
      continue;
    }
    d += `${pen ? "L" : "M"}${at[0]},${at[1]}`;
    pen = true;
  }
  return <Stroked d={d} color={color} testId={testId} />;
}

function VertexHandles({ vertices, testId, color }: { readonly vertices: readonly ScreenVertex[]; readonly testId: string; readonly color: string }): JSX.Element {
  return (
    <>
      {vertices.map(({ index, point: [x, y] }) => (
        <circle key={index} data-testid={`${testId}-${index}`} cx={x} cy={y} r={VERTEX_PX} style={{ fill: WHITE_INK, stroke: color }} strokeWidth={1.75} />
      ))}
    </>
  );
}

function CuboidHandles({
  layout,
  topDown,
  testIdPrefix,
  color,
}: {
  readonly layout: ScanHandleLayout;
  readonly topDown: boolean;
  readonly testIdPrefix: string;
  readonly color: string;
}): JSX.Element {
  const centre = layout.footprint.length === 4 ? average(layout.footprint) : null;
  return (
    <>
      {topDown && layout.footprint.length === 4 && (
        <polygon
          data-testid={`${testIdPrefix}-footprint`}
          points={layout.footprint.map(([x, y]) => `${x},${y}`).join(" ")}
          style={{ fill: color, fillOpacity: 0.12, stroke: color }}
          strokeWidth={1}
        />
      )}
      {layout.ring.map((run, at) => (
        <polyline
          key={at}
          data-testid={`${testIdPrefix}-yaw-ring`}
          points={run.map(([x, y]) => `${x},${y}`).join(" ")}
          fill="none"
          style={{ stroke: color }}
          strokeWidth={1.5}
          strokeDasharray="4 3"
        />
      ))}
      {topDown && layout.heading !== null && (
        <>
          {centre !== null && <line x1={centre[0]} y1={centre[1]} x2={layout.heading[0]} y2={layout.heading[1]} style={{ stroke: color }} strokeWidth={1} />}
          <circle
            data-testid={`${testIdPrefix}-yaw-handle`}
            cx={layout.heading[0]}
            cy={layout.heading[1]}
            r={YAW_HANDLE_PX}
            style={{ fill: color, stroke: WHITE_INK }}
            strokeWidth={1.5}
          />
        </>
      )}
      {layout.handles.map(({ face, point: [x, y] }) => (
        <rect
          key={face}
          data-testid={`${testIdPrefix}-handle-${face}`}
          x={x - HANDLE_PX}
          y={y - HANDLE_PX}
          width={HANDLE_PX * 2}
          height={HANDLE_PX * 2}
          rx={2}
          style={{ fill: WHITE_INK, stroke: color }}
          strokeWidth={1.75}
        />
      ))}
    </>
  );
}

function average(points: readonly (readonly [number, number])[]): readonly [number, number] {
  const sum = points.reduce<[number, number]>((total, [x, y]) => [total[0] + x, total[1] + y], [0, 0]);
  return [sum[0] / points.length, sum[1] / points.length];
}

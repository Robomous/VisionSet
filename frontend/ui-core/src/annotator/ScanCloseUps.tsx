/**
 * The box close-ups: a column at the stage's right of three orthographic views on
 * the selected cuboid — from above, from behind it and from its left — each near
 * enough to fit it and keeping only the points round it, for fitting a box to its
 * points. Over them, the box's extents and heading, typed.
 *
 * Every change goes through the scan's store as one undo step. The top view is
 * the editor's own top-down view on the product's machine: move, side faces, the
 * yaw handle. Seen from behind or from the side, a box's side faces are edge-on,
 * where the machine offers no handle; there a face is pushed, or the box slid,
 * by a drag staged on the store and committed on release — the store's preview
 * and commit, the path every drag on a scan takes.
 */

import {
  FIELD_OF_VIEW,
  closeUpCamera,
  closeUpClip,
  cuboidAxes,
  documentCommand,
  faceCenter,
  faceSpec,
  isCuboidScanAnnotation,
  replaceScanAnnotation,
  resizeCuboidFace,
  screenOf,
  viewBasis,
  wrapYaw,
  type CloseUpKind,
  type ColorMode,
  type Cuboid3DGeometry,
  type CuboidFace,
  type CuboidScanAnnotation,
  type PointSample,
  type ScanDocument,
  type ScanFrame,
} from "@visionset/annotator";
import { PointCloudCanvas, WHITE_INK, type PointCloudView, type ScanView as ScanCamera } from "@visionset/annotator/react";
import { Cuboid } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type JSX, type PointerEvent as ReactPointerEvent } from "react";

import { cn } from "@robomous/ui-core";
import { ScanHandles } from "./ScanHandles";
import type { ScanWorkspace } from "./scanWorkspace";

const PANES: readonly { readonly kind: CloseUpKind; readonly title: string }[] = [
  { kind: "top", title: "Top" },
  { kind: "back", title: "Back" },
  { kind: "side", title: "Side" },
];

const PANE_ASPECT = 1.25;
const NO_LABELS: readonly never[] = [];

export interface ScanCloseUpsProps {
  readonly sample: PointSample;
  readonly frame: ScanFrame;
  readonly colorMode: ColorMode;
  readonly theme: "light" | "dark";
  readonly pointSize: number;
  readonly scan: ScanWorkspace;
  readonly colorOf: (labelClass: string) => string;
}

export function ScanCloseUps({ sample, frame, colorMode, theme, pointSize, scan, colorOf }: ScanCloseUpsProps): JSX.Element {
  const { selection, document } = scan.snapshot;
  const id = selection.size === 1 ? [...selection][0]! : null;
  const committed = id === null ? undefined : document.annotations.get(id);
  const box = committed !== undefined && isCuboidScanAnnotation(committed) ? committed : null;
  return (
    <aside aria-label="Box close-ups" data-testid="scan-close-ups" className="flex w-[15.5rem] shrink-0 flex-col border-l border-border">
      {box === null ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-1.5 px-6 text-center" data-testid="scan-close-ups-empty">
          <Cuboid className="mb-1 size-5 text-muted-foreground" strokeWidth={1.5} aria-hidden="true" />
          <p className="text-sm font-medium">Select a box to see it up close</p>
          <p className="text-xs text-pretty text-muted-foreground">
            {committed !== undefined ? "Close-ups are for a box — a polyline has none." : "Its top, back and side show here, with only the points round it."}
          </p>
        </div>
      ) : (
        <>
          <FitFields scan={scan} box={box} frame={frame} />
          {PANES.map(({ kind, title }) => (
            <CloseUpPane key={kind} kind={kind} title={title} box={box} sample={sample} frame={frame} colorMode={colorMode} theme={theme} pointSize={pointSize} scan={scan} colorOf={colorOf} />
          ))}
        </>
      )}
    </aside>
  );
}

function paneWords(kind: CloseUpKind, geometry: Cuboid3DGeometry): string {
  const [l, w, h] = geometry.size.map((value) => value.toFixed(2));
  return kind === "top" ? `L ${l} · W ${w}` : kind === "back" ? `W ${w} · H ${h}` : `L ${l} · H ${h}`;
}

function CloseUpPane({
  kind,
  title,
  box,
  sample,
  frame,
  colorMode,
  theme,
  pointSize,
  scan,
  colorOf,
}: Omit<ScanCloseUpsProps, "pointSize"> & { readonly kind: CloseUpKind; readonly title: string; readonly box: CuboidScanAnnotation; readonly pointSize: number }): JSX.Element {
  const viewRef = useRef<PointCloudView | null>(null);
  const [view, setView] = useState<ScanCamera | null>(null);
  const committed = box.geometry;
  const [home] = useState(() => closeUpCamera(kind, committed, PANE_ASPECT));
  const clip = useMemo(() => closeUpClip(kind, committed, frame), [kind, committed, frame]);
  const aspect = view === null ? PANE_ASPECT : view.viewport.width / Math.max(1, view.viewport.height);
  // Follow the committed box, never a drag under way, so the pane holds still under the pointer.
  useEffect(() => {
    viewRef.current?.setCamera(closeUpCamera(kind, committed, aspect));
  }, [kind, committed, aspect]);
  const rendered = scan.snapshot.rendered;
  const top = kind === "top";
  const editing = scan.editing && scan.toolKind === "select";
  const geometry = liveGeometry(rendered, box);
  const identity = PANE_IDENTITY[kind];
  return (
    <section aria-label={`${title} of the selected box`} data-testid={identity.section} className="relative min-h-0 flex-1 border-t border-border">
      <PointCloudCanvas
        sample={sample}
        frame={frame}
        colorMode={colorMode}
        labels={NO_LABELS}
        showLabels={false}
        theme={theme}
        pinned
        home={home}
        clip={clip}
        pointSize={pointSize + 1}
        editing={top && editing}
        ariaLabel={identity.label}
        testIds={identity.testIds}
        viewRef={viewRef}
        onCameraChange={setView}
        {...(top && editing ? { onScanPointer: scan.editor.onScanPointer } : {})}
      />
      {view !== null && (
        <ScanHandles
          testIdPrefix={identity.prefix}
          scene={{ document: rendered, selection: scan.snapshot.selection, frame, camera: view.camera, viewport: view.viewport, view: top ? "top-down" : "perspective" }}
          colorOf={colorOf}
          outlineOnly={!top || !editing}
        />
      )}
      {view !== null && !top && editing && (
        <EdgeHandles kind={kind} scan={scan} id={box.id} geometry={geometry} committed={committed} frame={frame} camera={view} color={colorOf(box.label_class)} />
      )}
      <p className="pointer-events-none absolute top-2 left-2 flex items-center gap-1.5 rounded-full border border-border bg-muted px-2 py-0.5 text-xs text-muted-foreground tabular-nums">
        <span className="font-medium text-foreground">{title}</span>
        {paneWords(kind, geometry)}
      </p>
    </section>
  );
}

/** Each pane's names: its section, its view and canvas, its handles' prefix, and what it says it is. */
const PANE_IDENTITY: Readonly<Record<CloseUpKind, { readonly section: string; readonly testIds: { readonly view: string; readonly canvas: string }; readonly prefix: string; readonly label: string }>> = {
  top: {
    section: "scan-top-down",
    testIds: { view: "scan-top-down-canvas", canvas: "scan-top-down-gl" },
    prefix: "scan-top",
    label: "The selected box from above, close up. Drag the box to move it, a side handle to push that face, the yaw handle to turn it; right-drag pans, scroll zooms.",
  },
  back: {
    section: "scan-close-up-back",
    testIds: { view: "scan-close-up-back-canvas", canvas: "scan-close-up-back-gl" },
    prefix: "scan-back",
    label: "The selected box from behind, close up. Drag a handle to push that face, the box to slide it; right-drag pans, scroll zooms.",
  },
  side: {
    section: "scan-close-up-side",
    testIds: { view: "scan-close-up-side-canvas", canvas: "scan-close-up-side-gl" },
    prefix: "scan-side",
    label: "The selected box from its left, close up. Drag a handle to push that face, the box to slide it; right-drag pans, scroll zooms.",
  },
};

/** The box as drawn now — a drag under way included — or as committed. */
function liveGeometry(rendered: ScanDocument, box: CuboidScanAnnotation): Cuboid3DGeometry {
  const live = rendered.annotations.get(box.id);
  return live !== undefined && isCuboidScanAnnotation(live) ? live.geometry : box.geometry;
}

const EDGE_FACES: Readonly<Record<"back" | "side", readonly CuboidFace[]>> = {
  back: ["left", "right", "top", "bottom"],
  side: ["front", "back", "top", "bottom"],
};

/**
 * The faces seen edge-on from behind or from the side, each a white square ringed
 * in the class colour at its middle, and the box's body to slide it by. A drag
 * stages the change and commits it on release; a release where it began, or a
 * cancelled pointer, discards it.
 */
function EdgeHandles({
  kind,
  scan,
  id,
  geometry,
  committed,
  frame,
  camera,
  color,
}: {
  readonly kind: CloseUpKind;
  readonly scan: ScanWorkspace;
  readonly id: string;
  readonly geometry: Cuboid3DGeometry;
  readonly committed: Cuboid3DGeometry;
  readonly frame: ScanFrame;
  readonly camera: ScanCamera;
  readonly color: string;
}): JSX.Element | null {
  const drag = useRef<{ readonly x: number; readonly y: number; readonly face: CuboidFace | "body" } | null>(null);
  if (kind === "top") return null;
  const { width, height } = camera.viewport;
  const project = (point: readonly [number, number, number]) => screenOf(camera.camera, frame, camera.viewport, point);
  const centre = project(geometry.center);
  if (centre === null) return null;
  const metresPerPixel = (2 * camera.camera.distance * Math.tan(FIELD_OF_VIEW / 2)) / Math.max(1, height);
  const basis = viewBasis(camera.camera, frame);
  const store = scan.store;

  const stage = (dx: number, dy: number, face: CuboidFace | "body"): void => {
    const moved = [0, 1, 2].map((i) => (basis.right[i]! * dx - basis.up[i]! * dy) * metresPerPixel) as [number, number, number];
    let next: Cuboid3DGeometry;
    if (face === "body") {
      next = { ...committed, center: [committed.center[0] + moved[0], committed.center[1] + moved[1], committed.center[2] + moved[2]] };
    } else {
      const { axis, sign } = faceSpec(face);
      const along = cuboidAxes(committed, frame)[axis];
      next = resizeCuboidFace(committed, frame, face, (moved[0] * along[0] + moved[1] * along[1] + moved[2] * along[2]) * sign);
    }
    store.stage((document) => {
      const annotation = document.annotations.get(id);
      return annotation === undefined || !isCuboidScanAnnotation(annotation) ? document : replaceScanAnnotation(document, { ...annotation, geometry: next });
    });
  };
  const start = (face: CuboidFace | "body") => (event: ReactPointerEvent<SVGElement>) => {
    if (event.button !== 0) return;
    event.preventDefault();
    event.stopPropagation();
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { x: event.clientX, y: event.clientY, face };
  };
  const move = (event: ReactPointerEvent<SVGElement>): void => {
    const now = drag.current;
    if (now !== null) stage(event.clientX - now.x, event.clientY - now.y, now.face);
  };
  const end = (event: ReactPointerEvent<SVGElement>): void => {
    const now = drag.current;
    if (now === null) return;
    drag.current = null;
    if (event.type === "pointercancel" || (event.clientX === now.x && event.clientY === now.y) || store.preview === null) {
      store.discard();
      return;
    }
    store.commit(now.face === "body" ? `slide ${scan.snapshot.document.annotations.get(id)?.label_class ?? "box"}` : `push the ${now.face} face`);
  };
  const handlers = (face: CuboidFace | "body") => ({ onPointerDown: start(face), onPointerMove: move, onPointerUp: end, onPointerCancel: end });
  const corners = EDGE_FACES[kind].map((face) => project(faceCenter(geometry, frame, face)));
  const xs = corners.filter((one) => one !== null).map((one) => one![0]);
  const ys = corners.filter((one) => one !== null).map((one) => one![1]);
  return (
    <svg className="absolute inset-0" width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden="true" data-testid={`scan-${kind}-edges`}>
      <rect
        x={Math.min(...xs)}
        y={Math.min(...ys)}
        width={Math.max(...xs) - Math.min(...xs)}
        height={Math.max(...ys) - Math.min(...ys)}
        className="pointer-events-auto cursor-move fill-transparent"
        data-testid={`scan-${kind}-body`}
        {...handlers("body")}
      />
      {EDGE_FACES[kind].map((face, at) => {
        const point = corners[at];
        if (point === null || point === undefined) return null;
        return (
          <rect
            key={face}
            data-testid={`scan-${kind}-handle-${face}`}
            x={point[0] - 5}
            y={point[1] - 5}
            width={10}
            height={10}
            rx={2}
            style={{ fill: WHITE_INK, stroke: color }}
            strokeWidth={1.75}
            className={cn("pointer-events-auto", face === "top" || face === "bottom" ? "cursor-ns-resize" : "cursor-ew-resize")}
            {...handlers(face)}
          />
        );
      })}
    </svg>
  );
}

/** The selected box's extents and heading, typed: Enter or leaving a field commits it as one undo step, Escape puts it back. */
function FitFields({ scan, box, frame }: { readonly scan: ScanWorkspace; readonly box: CuboidScanAnnotation; readonly frame: ScanFrame }): JSX.Element {
  const writable = scan.editBlocked === null;
  const geometry = box.geometry;
  const write = (label: string, next: Cuboid3DGeometry): void => {
    scan.store.execute(
      documentCommand<ScanDocument>(label, (document) => {
        const annotation = document.annotations.get(box.id);
        return annotation === undefined || !isCuboidScanAnnotation(annotation) ? document : replaceScanAnnotation(document, { ...annotation, geometry: next });
      }),
    );
  };
  const extent = (axis: 0 | 1 | 2, label: string) => (value: number) => {
    // The height grows from the ground up; the length and width about the centre.
    if (axis === 2) {
      write(label, resizeCuboidFace(geometry, frame, "top", value - geometry.size[2]));
      return;
    }
    const size = [...geometry.size] as [number, number, number];
    size[axis] = value;
    write(label, { ...geometry, size });
  };
  return (
    <div role="group" aria-label="Extents and heading" data-testid="scan-fit-fields" className="grid shrink-0 grid-cols-2 gap-1 p-2">
      <FitField name="Length" short="L" unit="m" value={geometry.size[0]} digits={2} min={0.05} writable={writable} onCommit={extent(0, "set the length")} />
      <FitField name="Width" short="W" unit="m" value={geometry.size[1]} digits={2} min={0.05} writable={writable} onCommit={extent(1, "set the width")} />
      <FitField name="Height" short="H" unit="m" value={geometry.size[2]} digits={2} min={0.05} writable={writable} onCommit={extent(2, "set the height")} />
      <FitField name="Yaw" short="Yaw" unit="°" value={(geometry.yaw * 180) / Math.PI} digits={0} writable={writable} onCommit={(degrees) => write("set the yaw", { ...geometry, yaw: wrapYaw((degrees * Math.PI) / 180) })} />
    </div>
  );
}

function FitField({
  name,
  short,
  unit,
  value,
  digits,
  min,
  writable,
  onCommit,
}: {
  readonly name: string;
  readonly short: string;
  readonly unit: string;
  readonly value: number;
  readonly digits: number;
  readonly min?: number;
  readonly writable: boolean;
  readonly onCommit: (value: number) => void;
}): JSX.Element {
  const shown = value.toFixed(digits);
  const [draft, setDraft] = useState<string | null>(null);
  // Escape puts the value back and leaves; the leaving must then write nothing.
  const dropped = useRef(false);
  const commit = (): void => {
    if (dropped.current) {
      dropped.current = false;
      return;
    }
    if (draft === null) return;
    const parsed = Number.parseFloat(draft.replace(",", "."));
    setDraft(null);
    if (!Number.isFinite(parsed) || parsed.toFixed(digits) === shown || (min !== undefined && parsed < min)) return;
    onCommit(parsed);
  };
  return (
    <label className="flex h-7 min-w-0 items-center gap-1 rounded-md border border-input bg-input/20 pr-1.5 pl-2 text-xs focus-within:ring-2 focus-within:ring-ring/40">
      <span className="text-muted-foreground" aria-hidden="true">
        {short}
      </span>
      <input
        aria-label={`${name}, in ${unit === "m" ? "metres" : "degrees"}`}
        data-testid={`scan-fit-${name.toLowerCase()}`}
        inputMode="decimal"
        readOnly={!writable}
        value={draft ?? shown}
        onChange={(event) => setDraft(event.target.value)}
        onBlur={commit}
        onKeyDown={(event) => {
          // The field's keys are the field's: the view hears none of them.
          event.stopPropagation();
          // Enter leaves the field, and leaving it commits: one write, however the field is left.
          if (event.key === "Enter") {
            event.currentTarget.blur();
          } else if (event.key === "Escape") {
            dropped.current = true;
            setDraft(null);
            event.currentTarget.blur();
          }
        }}
        className="min-w-0 flex-1 bg-transparent text-right font-medium tabular-nums outline-none"
      />
      <span className="text-muted-foreground" aria-hidden="true">
        {unit}
      </span>
    </label>
  );
}

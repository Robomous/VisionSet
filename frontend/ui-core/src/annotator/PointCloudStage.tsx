/**
 * A point-cloud scan on the annotation page: its points, thinned by the server
 * to a budget, and the open job's 3D labels on it, in the frame the scan's
 * source declares. No calibration takes part.
 *
 * Given the page's scan workspace, it also hosts the 3D label editor: the
 * editor's keys (the rail's tools, the digit row's classes), the selected label's
 * outline and handles, and its floating bar. Its display — the view preset, the
 * colour, the point size, and the two optional regions, the box close-ups and the
 * camera band — is the page's `ScanDisplay`, changed from the display menu the
 * stage puts in the frame pill. Without a workspace it is the read-only viewer.
 *
 * The points are fetched with the credential for the same reason `AssetImage`
 * fetches the picture. A browser with no WebGL2 gets the scan's metadata and
 * its top-down thumbnail instead of a view.
 */

import {
  EMPTY_SELECTION,
  PointBufferError,
  decodePoints,
  defaultColorMode,
  framedOn,
  framingDistance,
  groundHeight,
  hitTest3D,
  isCuboidScanAnnotation,
  isScanAnnotation,
  isScanFrame,
  isToggleModifier,
  parseAnnotations,
  presetCamera,
  scanKeyIntent,
  scanLabels,
  selectAlso,
  selectOnly,
  toggleSelection,
  type AnnotationSchema,
  type ColorMode,
  type Point3D,
  type PointSample,
  type ScanFrame,
  type ScanKeyIntent,
  type ScanViewPreset,
} from "@visionset/annotator";
import {
  PointCloudCanvas,
  ScanTags,
  classColor,
  digitFromCode,
  type PlacedTag,
  type ScanPressModifiers,
  type ScanTagLabel,
  type ScanTagsHandle,
  type PointCloudLabel,
  type PointCloudView,
  type PointCloudStatus,
  type ScanView as ScanCamera,
} from "@visionset/annotator/react";
import { Cuboid } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type JSX, type KeyboardEvent, type MouseEvent, type RefObject } from "react";
import { createPortal } from "react-dom";

import type { components } from "../generated/api.js";
import { asApiError } from "../data/errors";
import { useTheme } from "../lib/theme";
import { refusalProse } from "../data/refusals";
import { useApiClient } from "../data/VisionSetDataProvider";
import { ErrorState } from "../patterns/AsyncStates";
import { AssetThumbnail } from "../screens/AssetThumbnail";
import { useSource } from "../screens/queries";
import type { WireAnnotation } from "./jobQueries";
import { ScanCameraBand } from "./ScanCameraBand";
import { ScanCloseUps } from "./ScanCloseUps";
import { POINT_PX, useScanDisplay, type ScanDisplay } from "./scanDisplay";
import { ScanDisplayMenu } from "./ScanDisplayMenu";
import { ScanHandles } from "./ScanHandles";
import { looksAlongGround } from "./scanHints";
import { ScanObjectBar } from "./ScanObjectBar";
import { scanSchemaOf, type ScanWorkspace } from "./scanWorkspace";

type PointCloudMetadata = components["schemas"]["PointCloudMetadataOut"];

const NO_TAGS: readonly PlacedTag[] = [];

/** Whether two placements put the same chips in the same places, to the pixel. */
function sameTags(a: readonly PlacedTag[], b: readonly PlacedTag[]): boolean {
  if (a.length !== b.length) return false;
  return a.every((one, index) => {
    const other = b[index]!;
    return one.id === other.id && Math.round(one.chip.x) === Math.round(other.chip.x) && Math.round(one.chip.y) === Math.round(other.chip.y) && one.chip.w === other.chip.w && one.leader.h === other.leader.h;
  });
}

export interface PointCloudStageProps {
  readonly projectId: string;
  readonly asset: {
    readonly id: string;
    readonly source_id: string | null;
    readonly thumbnail_hash: string | null;
    readonly point_cloud: PointCloudMetadata | null;
  };
  readonly loaded: readonly WireAnnotation[];
  readonly schema: AnnotationSchema;
  /** The page's scan editor; absent, the stage is a viewer. */
  readonly scan?: ScanWorkspace | null;
  /** `mod+s` from the view. */
  readonly onSave?: () => void;
  /** `?` from the view: the scan's shortcut list. */
  readonly onToggleHelp?: () => void;
  /** `i`: the scan's information card, on the stage's corner. */
  readonly onToggleInfo?: () => void;
  /** `g`: the panel of the job's scans. */
  readonly onToggleGallery?: () => void;
  /** `u` / `l`: the review queue's next frame, on the host's save-first path. */
  readonly onReviewNext?: (target: "unsettled" | "low-score") => void;
  /**
   * Where the host wants the view's own controls — the zoom and the display menu:
   * the frame pill's end. Absent, they float bottom-right of the view.
   */
  readonly controlsSlot?: HTMLElement | null;
  /** How the scan is shown; absent, the stage keeps its own. */
  readonly display?: ScanDisplay;
  /** Labels hidden from the view, the panel's eyes and the rail's alike. */
  readonly hiddenIds?: ReadonlySet<string>;
  /** Hand the keyboard back to the view, after a press on chrome. */
  readonly onReturnFocus?: () => void;
  /** The perspective view's handle, for a host that hands the keyboard back to it. */
  readonly viewRef?: RefObject<PointCloudView | null>;
}

const VIEW_LABEL =
  "Point cloud. Drag to orbit, right-drag or shift-drag to pan, scroll to zoom. " +
  "With the view focused, the arrow keys orbit, plus and minus zoom, and 0 resets the view.";

const EDIT_LABEL =
  "Point cloud, editing 3D labels. Drag to draw or adjust a cuboid, click to place a polyline's vertices, " +
  "right-drag to orbit, middle-drag or shift and right-drag to pan, scroll to zoom. Delete removes the selected label, " +
  "Escape cancels, and Enter finishes a polyline, or a cuboid's height, which a click in either view also finishes.";

interface SourceFailure {
  readonly error: unknown;
  readonly retry: () => void;
}

type Fetched =
  | { readonly kind: "loading" }
  | { readonly kind: "failed"; readonly detail: string | null }
  | { readonly kind: "ready"; readonly sample: PointSample };

function usePointSample(projectId: string, assetId: string): Fetched {
  const client = useApiClient();
  const [fetched, setFetched] = useState<Fetched>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    setFetched({ kind: "loading" });
    void (async () => {
      try {
        const result = await client.GET("/projects/{project_id}/assets/{asset_id}/points", {
          params: { path: { project_id: projectId, asset_id: assetId } },
          accept: "blob",
          signal: controller.signal,
        });
        if (controller.signal.aborted) return;
        if (!result.ok || result.data === undefined) {
          setFetched({ kind: "failed", detail: null });
          return;
        }
        const buffer = await (result.data as unknown as Blob).arrayBuffer();
        if (controller.signal.aborted) return;
        setFetched({ kind: "ready", sample: decodePoints(buffer) });
      } catch (error) {
        if (controller.signal.aborted) return;
        setFetched({ kind: "failed", detail: error instanceof PointBufferError ? error.message : null });
      }
    })();
    return () => controller.abort();
  }, [client, projectId, assetId]);

  return fetched;
}

/** The frame the scan's source declares; `settled` once the source answered or refused. */
function useScanSource(sourceId: string | null): {
  readonly frame: ScanFrame | null;
  readonly settled: boolean;
  readonly failure: SourceFailure | null;
} {
  const source = useSource(sourceId ?? undefined);
  const declared = source.data?.frame;
  const failed = sourceId !== null && source.data === undefined && source.isError;
  return {
    frame: isScanFrame(declared) ? declared : null,
    settled: sourceId === null || source.data !== undefined || source.isError,
    failure: failed ? { error: source.error, retry: () => void source.refetch() } : null,
  };
}

export function PointCloudStage({
  projectId,
  asset,
  loaded,
  schema,
  scan,
  onSave,
  onToggleHelp,
  onToggleInfo,
  onToggleGallery,
  onReviewNext,
  controlsSlot,
  viewRef,
  display,
  hiddenIds,
  onReturnFocus,
}: PointCloudStageProps): JSX.Element {
  const fetched = usePointSample(projectId, asset.id);
  const own = useScanDisplay();
  const { frame, settled: frameKnown, failure: sourceFailure } = useScanSource(asset.source_id);

  if (fetched.kind === "failed") {
    return (
      <div
        data-testid="point-cloud-error"
        className="flex size-full flex-col items-center justify-center gap-2 text-muted-foreground"
      >
        <Cuboid className="size-6" aria-hidden="true" />
        <span className="text-xs">The scan&rsquo;s points could not be loaded.</span>
        {fetched.detail !== null && <span className="max-w-md text-center text-xs">{fetched.detail}</span>}
      </div>
    );
  }
  if (fetched.kind === "loading" || !frameKnown) {
    return <div data-testid="point-cloud-loading" className="size-full animate-pulse bg-muted/10" />;
  }
  return (
    <ScanView
      projectId={projectId}
      asset={asset}
      sample={fetched.sample}
      frame={frame}
      loaded={loaded}
      schema={schema}
      scan={scan ?? null}
      sourceFailure={sourceFailure}
      controlsSlot={controlsSlot ?? null}
      display={display ?? own}
      hiddenIds={hiddenIds ?? NO_HIDDEN}
      {...(onReturnFocus === undefined ? {} : { onReturnFocus })}
      {...(onSave === undefined ? {} : { onSave })}
      {...(onToggleHelp === undefined ? {} : { onToggleHelp })}
      {...(onToggleInfo === undefined ? {} : { onToggleInfo })}
      {...(onToggleGallery === undefined ? {} : { onToggleGallery })}
      {...(onReviewNext === undefined ? {} : { onReviewNext })}
      {...(viewRef === undefined ? {} : { viewRef })}
    />
  );
}

function ScanView({
  projectId,
  asset,
  sample,
  frame,
  loaded,
  schema,
  scan,
  onSave,
  onToggleHelp,
  onToggleInfo,
  onToggleGallery,
  onReviewNext,
  controlsSlot,
  sourceFailure,
  viewRef,
  display,
  hiddenIds,
  onReturnFocus,
}: Omit<PointCloudStageProps, "asset" | "scan" | "controlsSlot" | "display" | "hiddenIds"> & {
  readonly sourceFailure: SourceFailure | null;
  readonly asset: PointCloudStageProps["asset"];
  readonly sample: PointSample;
  readonly frame: ScanFrame | null;
  readonly scan: ScanWorkspace | null;
  readonly controlsSlot: HTMLElement | null;
  readonly display: ScanDisplay;
  readonly hiddenIds: ReadonlySet<string>;
}): JSX.Element {
  const [colorMode, setColorMode] = useState<ColorMode>(() => defaultColorMode(sample));
  const theme = useTheme();
  const [resetSignal, setResetSignal] = useState(0);
  const [status, setStatus] = useState<PointCloudStatus | null>(null);
  const [mainView, setMainView] = useState<ScanCamera | null>(null);

  const setGround = scan?.setGroundHeight;
  const setPoints = scan?.setPoints;
  useEffect(() => {
    if (setGround !== undefined && frame !== null) setGround(groundHeight(sample.positions, frame, sample.origin));
  }, [setGround, sample, frame]);
  useEffect(() => {
    if (setPoints === undefined) return;
    setPoints(sample);
    return () => setPoints(null);
  }, [setPoints, sample]);

  const editing = scan?.editing === true;
  const drawing = scan?.toolKind === "cuboid" || scan?.toolKind === "polyline";
  // A footprint is drawn on the ground, which front and side views look along.
  const presses = editing && !(drawing && looksAlongGround(display.preset));
  const rendered = scan?.snapshot.rendered ?? null;
  const selection = scan?.snapshot.selection ?? EMPTY_SELECTION;
  const draft = scan?.editor.draft ?? null;
  const polylineDraft = scan?.editor.polylineDraft ?? null;
  const placed = scan?.editor.state.type === "drawing-polyline" ? scan.editor.state.points : NO_POINTS;
  const drawingClass = scan?.drawClass ?? null;

  const colorOf = useMemo(() => {
    const classes = new Map(schema.classes.map((declared) => [declared.name, declared]));
    return (labelClass: string): string => classColor(classes.get(labelClass), labelClass);
  }, [schema]);

  // The points draw every label but the one in hand, which the overlay draws in
  // its class colour on a white under-stroke, over the points and the others.
  const labels = useMemo<readonly PointCloudLabel[]>(() => {
    if (frame === null) return [];
    const parsed = parseAnnotations(loaded);
    const carried = rendered === null ? parsed : parsed.filter((one) => !isScanAnnotation(one));
    const shown = (id: string): boolean => !hiddenIds.has(id) && !selection.has(id);
    const out: PointCloudLabel[] = scanLabels(carried, frame)
      .filter((label) => !hiddenIds.has(label.id))
      .map((label) => ({ id: label.id, color: colorOf(label.labelClass), segments: label.segments }));
    for (const label of scanLabels([...(rendered?.annotations.values() ?? [])], frame)) {
      if (shown(label.id)) out.push({ id: label.id, color: colorOf(label.labelClass), segments: label.segments });
    }
    return out;
  }, [frame, loaded, rendered, selection, hiddenIds, colorOf]);

  // Every visible label's tag, numbered as the panel numbers it. A label being
  // dragged is left out until it lands, as on a picture; the one being drawn is
  // in no document yet, so it has none.
  const dragged = scan?.snapshot.preview !== null && scan?.snapshot.preview !== undefined;
  const tagLabels = useMemo<readonly ScanTagLabel[]>(() => {
    if (rendered === null) return [];
    const out: ScanTagLabel[] = [];
    let number = 0;
    for (const annotation of rendered.annotations.values()) {
      number += 1;
      if (hiddenIds.has(annotation.id) || (dragged && selection.has(annotation.id))) continue;
      out.push({ id: annotation.id, labelClass: annotation.label_class, color: colorOf(annotation.label_class), number, geometry: annotation.geometry });
    }
    return out;
  }, [rendered, hiddenIds, dragged, selection, colorOf]);
  const tags = useRef<ScanTagsHandle | null>(null);
  // The label whose chip is under the pointer: hovering a chip is hovering its label.
  const [chipHot, setChipHot] = useState<string | null>(null);
  // Every chip the tags last placed, for the selected box's bar to keep clear of —
  // kept only when it changed, so an orbit that moves nothing renders nothing more.
  const [placedChips, setPlacedChips] = useState<readonly PlacedTag[]>(NO_TAGS);
  const onPlaced = useCallback((next: readonly PlacedTag[]) => {
    setPlacedChips((before) => (sameTags(before, next) ? before : next));
  }, []);

  const ownView = useRef<PointCloudView | null>(null);
  const perspective = viewRef ?? ownView;
  const pastFootprint = scan?.editor.state.type === "drawing-width" || scan?.editor.state.type === "drawing-height";
  useEffect(() => {
    if (!pastFootprint || inScanView(document.activeElement)) return;
    perspective.current?.focus();
  }, [pastFootprint, perspective]);

  const selectedId = selection.size === 1 ? [...selection][0]! : null;
  const selected = selectedId === null || rendered === null ? undefined : rendered.annotations.get(selectedId);

  const applyPreset = (preset: ScanViewPreset): void => {
    const camera = perspective.current?.camera();
    if (camera === null || camera === undefined) return;
    display.setPreset(preset);
    if (selected !== undefined && isCuboidScanAnnotation(selected)) {
      const { center, size, yaw } = selected.geometry;
      perspective.current?.setCamera(presetCamera(preset, center, framingDistance(Math.max(...size)), preset === "perspective" ? 0 : yaw));
      return;
    }
    perspective.current?.setCamera(presetCamera(preset, camera.target, camera.distance));
  };
  const frameSelection = (): void => {
    const camera = perspective.current?.camera();
    if (camera === null || camera === undefined || selected === undefined) return;
    if (isCuboidScanAnnotation(selected)) {
      perspective.current?.setCamera(framedOn(camera, selected.geometry.center, Math.max(...selected.geometry.size)));
      return;
    }
    const points = selected.geometry.points;
    const middle = points[Math.floor(points.length / 2)];
    if (middle !== undefined) perspective.current?.setCamera(framedOn(camera, middle, 12));
  };
  const reset = (): void => {
    display.setPreset("perspective");
    setResetSignal((signal) => signal + 1);
  };

  if (status === "unsupported") {
    return <NoWebGl projectId={projectId} asset={asset} frame={frame} sourceFailed={sourceFailure !== null} />;
  }

  /**
   * The label whose chip is under a point of the main view, when a press there
   * selects it: whenever the editor is idle — in any tool, Orbit included, and on
   * a read-only scan — and never over the selected label's own grips, which win
   * (the layout keeps chips off them, and where it could not, the grip still
   * edits). Mid-draw or mid-drag every press is the view's.
   */
  function chipUnder(point: readonly [number, number], view: ScanCamera): string | null {
    if (scan === null || frame === null || scan.editor.state.type !== "idle") return null;
    const id = tags.current?.chipAt(point) ?? null;
    if (id === null || !presses) return id;
    const hit = hitTest3D(
      {
        document: scan.store.document,
        selection: scan.store.selection,
        frame,
        camera: view.camera,
        viewport: view.viewport,
        ...(view.kind === undefined ? {} : { view: view.kind }),
      },
      [point[0], point[1]],
    );
    return hit !== null && (hit.kind === "face" || hit.kind === "yaw-ring" || hit.kind === "vertex") ? null : id;
  }

  /** A press on a chip: its label, picked with the modifiers a press on a label honours. */
  function pressChip(point: readonly [number, number], modifiers: ScanPressModifiers, view: ScanCamera): boolean {
    const id = chipUnder(point, view);
    if (id === null || scan === null) return false;
    const current = scan.store.selection;
    if (isToggleModifier(modifiers)) scan.store.select(toggleSelection(current, id));
    else if (modifiers.shift) scan.store.select(selectAlso(current, id));
    else scan.store.select(selectOnly(id));
    return true;
  }

  function hoverChip(point: readonly [number, number] | null, view: ScanCamera | null): boolean {
    const id = point === null || view === null ? null : chipUnder(point, view);
    setChipHot(id);
    return id !== null;
  }

  function onDoubleClick(event: MouseEvent<HTMLDivElement>): void {
    if (scan === null || !presses || !inScanView(event.target)) return;
    // Both presses were a chip's, so the double-click is too.
    if (event.target instanceof Element && mainView !== null) {
      const rect = event.target.getBoundingClientRect();
      if (chipUnder([event.clientX - rect.left, event.clientY - rect.top], mainView) !== null) return;
    }
    scan.editor.onDoubleClick();
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>): void {
    if (!inScanView(event.target)) return;
    if (event.key === "0" && !event.ctrlKey && !event.metaKey && !event.altKey) display.setPreset("perspective");
    if (scan === null) return;
    // The digit row arms the scan's classes, as it arms a picture's.
    const digit = event.ctrlKey || event.metaKey || event.altKey ? null : digitFromCode(event.code);
    if (digit !== null) {
      const declared = scanSchemaOf(schema).classes[Number(digit) - 1];
      if (declared !== undefined && scan.editBlocked === null) scan.armClass(declared.name);
      if (declared !== undefined) event.preventDefault();
      return;
    }
    const intent = scanKeyIntent({ key: event.key, shift: event.shiftKey, ctrl: event.ctrlKey, meta: event.metaKey, alt: event.altKey });
    if (intent === null) return;
    if (!runIntent(intent)) return;
    event.preventDefault();
  }

  /** One key's intent; `false` where it does nothing here, so the key falls through. */
  function runIntent(intent: ScanKeyIntent): boolean {
    if (scan === null) return false;
    const writable = scan.editBlocked === null;
    switch (intent) {
      case "undo":
      case "redo":
        if (!writable) return false;
        if (intent === "undo") scan.undo();
        else scan.redo();
        return true;
      case "save":
        onSave?.();
        return true;
      case "help":
        onToggleHelp?.();
        return true;
      case "info":
        onToggleInfo?.();
        return true;
      case "toggle-gallery":
        if (onToggleGallery === undefined) return false;
        onToggleGallery();
        return true;
      case "select-tool":
        if (!writable) return false;
        scan.setToolKind("select");
        return true;
      case "orbit-tool":
        scan.setToolKind("orbit");
        return true;
      case "frame-selection":
        frameSelection();
        return true;
      case "next-unsettled":
      case "next-low-score":
        if (onReviewNext === undefined) return false;
        onReviewNext(intent === "next-unsettled" ? "unsettled" : "low-score");
        return true;
      case "delete":
        if (!editing) return false;
        scan.editor.send({ type: "delete-selected" });
        return true;
      case "commit":
        if (!editing) return false;
        scan.editor.send({ type: "commit" });
        return true;
      case "cancel":
        if (scan.editor.state.type === "idle" && scan.store.selection.size > 0) scan.store.select(EMPTY_SELECTION);
        else if (editing) scan.editor.send({ type: "cancel" });
        else return false;
        return true;
    }
  }

  const controls = (
    <ScanDisplayMenu
      sample={sample}
      colorMode={colorMode}
      onColorMode={setColorMode}
      display={display}
      onPreset={applyPreset}
      onReset={reset}
      onZoom={(factor) => perspective.current?.zoomBy(factor)}
      {...(onReturnFocus === undefined ? {} : { onReturnFocus })}
    />
  );
  const writable = scan !== null && scan.editBlocked === null;
  const pointSize = POINT_PX[display.pointSize];
  const total = asset.point_cloud?.point_count ?? sample.count;

  return (
    <div className="@container relative flex size-full flex-col" data-testid="point-cloud-stage" onKeyDown={onKeyDown} onDoubleClick={onDoubleClick}>
      {display.cameras && <ScanCameraBand />}
      <div className="flex min-h-0 flex-1">
        <div className="@container/view relative min-h-0 min-w-0 flex-1" data-testid="scan-perspective">
          <PointCloudCanvas
            sample={sample}
            frame={frame ?? "lidar_flu"}
            colorMode={colorMode}
            labels={labels}
            showLabels
            resetSignal={resetSignal}
            onStatusChange={setStatus}
            ariaLabel={editing ? EDIT_LABEL : VIEW_LABEL}
            editing={presses}
            theme={theme}
            pointSize={pointSize}
            viewRef={perspective}
            onCameraChange={(view) => {
              // The tags follow in this same frame, written straight to their elements.
              tags.current?.update(view);
              setMainView(view);
              scan?.editor.onCameraChange(view);
            }}
            {...(scan === null ? {} : { onScanPointer: scan.editor.onScanPointer })}
            onChipPress={pressChip}
            onChipHover={hoverChip}
          />

          {frame !== null && (
            <ScanTags labels={tagLabels} frame={frame} selection={selection} handle={tags} hotId={chipHot} document={rendered} onPlaced={onPlaced} />
          )}

          {rendered !== null && mainView !== null && frame !== null && (
            <ScanHandles
              scene={{ document: rendered, selection, frame, camera: mainView.camera, viewport: mainView.viewport, view: mainView.kind ?? "perspective" }}
              colorOf={colorOf}
              draft={placed}
              draftBox={draft}
              draftLine={polylineDraft?.points ?? NO_POINTS}
              draftClass={drawingClass}
              outlineOnly={!editing}
            />
          )}

          {scan !== null && mainView !== null && frame !== null && selected !== undefined && isCuboidScanAnnotation(selected) && !hiddenIds.has(selected.id) && scan.editor.state.type === "idle" && (
            <ScanObjectBar
              scene={{ camera: mainView.camera, frame, viewport: mainView.viewport }}
              subject={selected}
              classes={scan.cuboidClasses}
              colorOf={colorOf}
              onFrame={frameSelection}
              tags={placedChips}
              {...(onReturnFocus === undefined ? {} : { onReturnFocus })}
              {...(writable ? { onReassign: (labelClass: string) => scan.reassign(selected.id, labelClass), onDelete: () => scan.remove([selected.id]) } : {})}
            />
          )}

          {sourceFailure !== null && (
            <div className="absolute inset-x-3 bottom-16 flex justify-center" data-testid="scan-source-error">
              <ErrorState
                className="max-w-md"
                code={asApiError(sourceFailure.error).code}
                message={`This scan's source could not be read, so its frame is unknown. ${refusalProse(sourceFailure.error)}`}
                onRetry={sourceFailure.retry}
              />
            </div>
          )}

          {/* What the view holds, quietly: how many points of the scan's, and its frame. Left of the
              pill, and gone where the view is too narrow for both (the ⓘ card has the count). */}
          <p data-testid="point-cloud-summary" className="pointer-events-none absolute bottom-5 left-3 text-xs text-muted-foreground tabular-nums @max-[56rem]/view:hidden">
            {sample.count === total ? `${total.toLocaleString("en-US")} points` : `${sample.count.toLocaleString("en-US")} of ${total.toLocaleString("en-US")} points`}
            {" · "}
            {frame ?? (sourceFailure === null ? "no declared frame, shown with z up" : "frame unknown, shown with z up")}
          </p>

          {sample.count === 0 && (
            <p data-testid="point-cloud-empty" className="pointer-events-none absolute inset-x-0 top-1/2 mx-auto w-fit -translate-y-1/2 text-xs text-muted-foreground">
              This scan holds no points.
            </p>
          )}

          {status === "lost" && (
            <p
              data-testid="point-cloud-lost"
              className="absolute inset-x-0 top-1/2 mx-auto w-fit -translate-y-1/2 rounded-lg border border-border bg-muted px-3 py-2 text-xs text-muted-foreground"
            >
              The graphics context was lost. The view comes back when the browser restores it.
            </p>
          )}

          {controlsSlot === null && <div className="absolute right-3 bottom-3 flex items-center rounded-[10px] bg-popover p-0.5 vs-float">{controls}</div>}
        </div>

        {display.closeUps && scan !== null && frame !== null && (
          <ScanCloseUps sample={sample} frame={frame} colorMode={colorMode} theme={theme} pointSize={pointSize} scan={scan} colorOf={colorOf} />
        )}
      </div>
      {controlsSlot !== null && createPortal(controls, controlsSlot)}
    </div>
  );
}

const NO_POINTS: readonly Point3D[] = [];
const NO_HIDDEN: ReadonlySet<string> = new Set();

function inScanView(target: EventTarget | null): boolean {
  return target instanceof Element && target.closest("[data-scan-view]") !== null;
}

function NoWebGl({
  projectId,
  asset,
  frame,
  sourceFailed,
}: {
  readonly projectId: string;
  readonly asset: PointCloudStageProps["asset"];
  readonly frame: ScanFrame | null;
  readonly sourceFailed: boolean;
}): JSX.Element {
  const metadata = asset.point_cloud;
  return (
    <div
      data-testid="point-cloud-unsupported"
      className="flex size-full flex-col items-center justify-center gap-3 overflow-auto p-6 text-xs text-muted-foreground"
    >
      <AssetThumbnail
        projectId={projectId}
        assetId={asset.id}
        thumbnailHash={asset.thumbnail_hash}
        alt="The scan seen from above"
        className="max-h-80 max-w-80 rounded-lg border border-border"
      />
      <p className="max-w-md text-center">
        This browser cannot draw the scan in 3D, because it offers no WebGL2. Above is the scan
        seen from above.
      </p>
      {metadata !== null && (
        <dl className="grid grid-cols-[auto_auto] gap-x-3 gap-y-1">
          <dt>Points</dt>
          <dd className="font-mono" data-testid="point-cloud-count">
            {metadata.point_count.toLocaleString()}
          </dd>
          <dt>Format</dt>
          <dd className="font-mono">{metadata.format}</dd>
          <dt>Frame</dt>
          <dd className="font-mono">{frame ?? (sourceFailed ? "unknown" : "not declared")}</dd>
          <dt>Minimum</dt>
          <dd className="font-mono">{formatPoint(metadata.bounds.minimum)}</dd>
          <dt>Maximum</dt>
          <dd className="font-mono">{formatPoint(metadata.bounds.maximum)}</dd>
        </dl>
      )}
    </div>
  );
}

function formatPoint(point: readonly number[]): string {
  return `(${point.map((value) => value.toFixed(2)).join(", ")})`;
}

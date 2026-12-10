/**
 * An image's depth map on the annotator's stage: whether it is drawn and how
 * strongly (the frame dock's depth menu), and what the colours mean and what lies
 * under the pointer (the legend at the stage's bottom-left).
 *
 * Read-only. A depth map is measured, never drawn by hand, so there is no tool
 * here — only a layer to look at the picture through. The ramp's ends are the
 * descriptor's minimum and maximum over valid pixels, never recomputed here, and
 * the readout reads the decoded sample of the asset pixel under the pointer.
 */

import {
  DEPTH_LUT_SIZE,
  NO_MEASUREMENT_RGBA,
  depthAt,
  depthLut,
  depthRange,
  onHatch,
  type DepthRange,
  type Point,
} from "@visionset/annotator";
import type { DepthLayerInput } from "@visionset/annotator/react";
import { Layers } from "lucide-react";
import { useCallback, useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore, type JSX } from "react";

import { Popover, PopoverContent, PopoverTrigger, Slider, Switch, cn } from "@robomous/ui-core";
import { useAssetDepth, useAssetDepthData, type AssetDepth, type DepthSamples } from "../data/depthQueries";
import { refusalProse } from "../data/refusals";
import { formatMetres } from "../lib/format";
import { InfoTip } from "../patterns/InfoTip";
import { DockButton } from "./FrameDock";

export interface DepthView {
  readonly shown: boolean;
  /** In `[0, 1]`. */
  readonly opacity: number;
}

export const DEFAULT_DEPTH_VIEW: DepthView = { shown: false, opacity: 0.7 };

/** The mapping the legend names: linear between the descriptor's ends, nothing clipped. */
export const DEPTH_MAPPING_LABEL = "Linear · full range of valid pixels";

interface PointChannel {
  readonly set: (point: Point | null) => void;
  readonly get: () => Point | null;
  readonly subscribe: (listener: () => void) => () => void;
}

/** The pointer's place, handed from the canvas to the readout alone, so a move re-renders nothing else. */
function pointChannel(): PointChannel {
  let point: Point | null = null;
  const listeners = new Set<() => void>();
  return {
    set: (next) => {
      point = next;
      for (const listener of listeners) listener();
    },
    get: () => point,
    subscribe: (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}

export interface DepthDisplay {
  readonly descriptor: ReturnType<typeof useAssetDepth>;
  readonly samples: ReturnType<typeof useAssetDepthData>;
  /** The map, when the asset carries one; `null` when it does not or the read has not answered. */
  readonly depth: AssetDepth | null;
  readonly shown: boolean;
  readonly setShown: (shown: boolean) => void;
  readonly opacity: number;
  readonly setOpacity: (opacity: number) => void;
  readonly range: DepthRange | null;
  /** What the canvas draws, or `null` while hidden, loading or unusable. */
  readonly layer: DepthLayerInput | null;
  /** The samples, once they answer and sit on the asset's grid. */
  readonly raster: DepthSamples | null;
  /** The samples answered on a grid other than the asset's. */
  readonly mismatch: boolean;
  readonly onHoverChange: (point: Point | null) => void;
  readonly channel: PointChannel;
}

/**
 * The depth state of the open image. Whether the layer is shown and how strongly
 * are the job's (`view`), so they carry from one frame to the next; the samples
 * are read only once the layer is shown.
 */
export function useDepthDisplay(
  projectId: string,
  asset: {
    readonly id: string;
    readonly width?: number | null;
    readonly height?: number | null;
    readonly has_depth: boolean;
  },
  enabled: boolean,
  view: DepthView,
  onView: (view: DepthView) => void,
): DepthDisplay {
  const { shown, opacity } = view;
  const setShown = useCallback((next: boolean) => onView({ ...view, shown: next }), [view, onView]);
  const setOpacity = useCallback((next: number) => onView({ ...view, opacity: next }), [view, onView]);
  const [channel] = useState(pointChannel);
  const descriptor = useAssetDepth(projectId, asset.id, enabled && asset.has_depth);
  const depth = descriptor.data ?? null;
  const samples = useAssetDepthData(projectId, asset.id, enabled && shown && depth !== null);
  const min = depth?.min_depth_m;
  const max = depth?.max_depth_m;
  const range = useMemo(() => depthRange(min, max), [min, max]);
  const data = samples.data ?? null;
  const mismatch = data !== null && (data.width !== asset.width || data.height !== asset.height);
  const raster = data !== null && !mismatch ? data : null;
  const layer = useMemo(
    () => (shown && raster !== null ? { raster, range, opacity } : null),
    [shown, raster, range, opacity],
  );
  const onHoverChange = useCallback((point: Point | null) => channel.set(point), [channel]);
  return { descriptor, samples, depth, shown, setShown, opacity, setOpacity, range, layer, raster, mismatch, onHoverChange, channel };
}

/** The frame dock's depth button and the menu that rises from it. Rendered only for an image that may carry a map. */
export function DepthMenu({ display, onReturnFocus }: { readonly display: DepthDisplay; readonly onReturnFocus?: () => void }): JSX.Element | null {
  const [open, setOpen] = useState(false);
  const { descriptor, depth, shown, setShown, opacity, setOpacity } = display;
  if (descriptor.isPending || (depth === null && !descriptor.isError)) return null;
  const percent = Math.round(opacity * 100);
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <DockButton
          label={open ? "Hide depth options" : "Depth map"}
          tip={shown ? "Depth map · shown" : "Depth map"}
          data-state={shown ? "on" : "off"}
          data-testid="depth-menu"
        >
          <Layers aria-hidden="true" />
        </DockButton>
      </PopoverTrigger>
      <PopoverContent
        side="top"
        align="end"
        sideOffset={10}
        className="vs-float vs-dock-panel w-64 gap-0 rounded-[12px] p-3 text-popover-foreground shadow-none ring-0 [--vs-dock-origin:100%_100%] data-open:animate-none"
        data-testid="depth-menu-panel"
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          onReturnFocus?.();
        }}
      >
        {descriptor.isError ? (
          <p className="text-xs text-pretty text-destructive" data-testid="depth-descriptor-error">
            {refusalProse(descriptor.error)}
          </p>
        ) : (
          <div className="grid grid-cols-[4.5rem_minmax(0,1fr)] items-center gap-x-3 gap-y-2.5">
            <label htmlFor="depth-shown" className="text-xs text-muted-foreground">
              Depth
            </label>
            <Switch id="depth-shown" aria-label="Show the depth map" data-testid="depth-toggle" checked={shown} onCheckedChange={setShown} />
            <span id="depth-opacity-label" className="text-xs text-muted-foreground">
              Opacity
            </span>
            <span className="flex items-center gap-2">
              <Slider
                aria-label={`Depth map opacity: ${percent}%`}
                data-testid="depth-opacity"
                className="w-28 py-2"
                min={10}
                max={100}
                step={5}
                value={[percent]}
                disabled={!shown}
                onValueChange={([next]) => {
                  if (next !== undefined) setOpacity(next / 100);
                }}
              />
              <span className="text-xs text-muted-foreground tabular-nums" aria-hidden="true">
                {percent}%
              </span>
            </span>
          </div>
        )}
      </PopoverContent>
    </Popover>
  );
}

/** The legend, while the layer is shown: the ramp in metres, how it maps, the invalid swatch, and the readout. */
export function DepthLegend({ display }: { readonly display: DepthDisplay }): JSX.Element | null {
  const { depth, shown, samples, range, mismatch, raster } = display;
  if (!shown || depth === null) return null;
  const empty = depth.valid_pixel_count === 0 || range === null;
  return (
    <section
      aria-label="Depth map legend"
      data-stage-ui
      data-testid="depth-legend"
      className="vs-float pointer-events-auto absolute bottom-3 left-3 z-10 flex w-60 flex-col gap-2 rounded-[12px] bg-popover p-3 text-xs text-popover-foreground"
    >
      <div className="flex items-center gap-1">
        <h2 className="text-xs font-medium">Depth</h2>
        <InfoTip label="About the depth map" title="Metric depth, in metres" size="sm" testId="depth-units-tip">
          Distance along the camera&rsquo;s forward (z) axis, not along each pixel&rsquo;s ray. Measured values: not relative,
          not inverse, not a colour image.
        </InfoTip>
        {depth.source !== null && (
          <span className="ml-auto truncate text-muted-foreground" data-testid="depth-source">
            {depth.source}
          </span>
        )}
      </div>
      {empty ? (
        <p className="text-pretty text-muted-foreground" data-testid="depth-empty">
          No pixel in this map carries a measurement.
        </p>
      ) : (
        <div className="flex flex-col gap-1">
          <RampBar />
          <div className="flex justify-between tabular-nums" data-testid="depth-range">
            <span>{formatMetres(range.low)}</span>
            <span>{formatMetres(range.high)}</span>
          </div>
          <p className="text-muted-foreground" data-testid="depth-mapping">
            {DEPTH_MAPPING_LABEL}
          </p>
        </div>
      )}
      <p className="flex items-center gap-2 text-muted-foreground">
        <HatchSwatch />
        No measurement
      </p>
      {samples.isError ? (
        <p className="text-pretty text-destructive" data-testid="depth-samples-error">
          {refusalProse(samples.error)}
        </p>
      ) : mismatch ? (
        <p className="text-pretty text-destructive" data-testid="depth-mismatch">
          The depth map&rsquo;s size does not match this image, so it is not drawn.
        </p>
      ) : raster === null ? (
        <p className="text-muted-foreground" data-testid="depth-loading">
          Loading the depth map…
        </p>
      ) : (
        <Readout display={display} raster={raster} />
      )}
    </section>
  );
}

function Readout({ display, raster }: { readonly display: DepthDisplay; readonly raster: DepthSamples }): JSX.Element {
  const { channel } = display;
  const point = useSyncExternalStore(channel.subscribe, channel.get, channel.get);
  const probe = point === null ? null : depthAt(raster, point[0], point[1]);
  let text: string;
  if (probe === null || probe.kind === "outside") text = "Point at the picture to read its depth";
  else if (probe.kind === "invalid") text = `x ${probe.x}, y ${probe.y} · no measurement`;
  else text = `x ${probe.x}, y ${probe.y} · ${formatMetres(probe.metres)}`;
  return (
    <p className={cn("tabular-nums", probe?.kind === "depth" ? "text-foreground" : "text-muted-foreground")} data-testid="depth-readout">
      {text}
    </p>
  );
}

/** The ramp as the layer draws it: the same table, so the legend cannot drift from the picture. */
function RampBar(): JSX.Element {
  const ref = useRef<HTMLCanvasElement | null>(null);
  useLayoutEffect(() => {
    const context = ref.current?.getContext("2d");
    if (context == null) return;
    const image = context.createImageData(DEPTH_LUT_SIZE, 1);
    const table = depthLut();
    for (let at = 0; at < DEPTH_LUT_SIZE; at += 1) {
      image.data[at * 4] = table[at * 3] ?? 0;
      image.data[at * 4 + 1] = table[at * 3 + 1] ?? 0;
      image.data[at * 4 + 2] = table[at * 3 + 2] ?? 0;
      image.data[at * 4 + 3] = 255;
    }
    context.putImageData(image, 0, 0);
  }, []);
  return <canvas ref={ref} width={DEPTH_LUT_SIZE} height={1} aria-hidden="true" className="h-2.5 w-full rounded-sm" data-testid="depth-ramp" />;
}

const SWATCH_PX = 12;
const SWATCH_PERIOD = 6;

function HatchSwatch(): JSX.Element {
  const ref = useRef<HTMLCanvasElement | null>(null);
  useLayoutEffect(() => {
    const context = ref.current?.getContext("2d");
    if (context == null) return;
    const image = context.createImageData(SWATCH_PX, SWATCH_PX);
    const [r, g, b, a] = NO_MEASUREMENT_RGBA;
    for (let y = 0; y < SWATCH_PX; y += 1) {
      for (let x = 0; x < SWATCH_PX; x += 1) {
        if (!onHatch(x, y, SWATCH_PERIOD)) continue;
        const o = (y * SWATCH_PX + x) * 4;
        image.data[o] = r;
        image.data[o + 1] = g;
        image.data[o + 2] = b;
        image.data[o + 3] = a;
      }
    }
    context.putImageData(image, 0, 0);
  }, []);
  return (
    <canvas
      ref={ref}
      width={SWATCH_PX}
      height={SWATCH_PX}
      aria-hidden="true"
      className="size-3 shrink-0 rounded-[2px] ring-1 ring-border"
      style={{ imageRendering: "pixelated" }}
      data-testid="depth-hatch-swatch"
    />
  );
}

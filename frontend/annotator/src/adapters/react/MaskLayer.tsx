/**
 * The raster masks of the open image, drawn on two `<canvas>` elements inside
 * the stage: one composites the committed masks, the other shows a brush
 * stroke while it runs. Everything blitted here is bytes `maskOverlay` wrote;
 * this layer only places them.
 *
 * Each committed mask becomes a sprite the size of its foreground's extent,
 * kept per geometry object (geometries are immutable, so a new one is a new
 * key) and composited in draw order at the host's opacity. A stroke paints a
 * full-size buffer once when it starts and then repaints only the extent each
 * pointer move changed.
 */

import { useImperativeHandle, useLayoutEffect, useMemo, useRef, useState, type JSX, type RefObject } from "react";

import type { Extent } from "../../core/capabilities/authoring";
import type { BinaryMask } from "../../core/mask/binaryMask";
import type { MaskCache } from "../../core/mask/maskHit";
import { masksInDrawOrder, type MaskAnnotation, type MaskDocument } from "../../core/mask/maskDocument";
import { maskOverlay, type Rgb } from "../../core/mask/maskOverlay";
import { unionExtent } from "../../core/mask/paint";
import { MaskEncodingError } from "../../core/mask/rle";
import type { AnnotatorStore } from "../../core/state/store";
import type { MaskGeometry, Point } from "../../core/types";
import { imageRenderingAt } from "../viewport";
import { useAnnotatorSnapshot } from "./hooks";
import { classColor } from "./paint";
import { cssColorToRgb } from "./pointCloudGl";

/** How much stronger the selected mask, and a stroke, are drawn than the rest. */
export const SELECTED_MASK_BOOST = 0.2;

/** What a running stroke shows the layer. */
export interface MaskLayerStroke {
  readonly annotationId: string;
  readonly labelClass: string;
  readonly raster: BinaryMask;
  readonly dirty: Extent | null;
}

export interface MaskLayerHandle {
  /** A stroke began on a mask whose foreground was `bounds`: draw it in that mask's place. */
  begin(stroke: MaskLayerStroke, bounds: Extent | null): void;
  /** Repaint what the stroke changed inside `region`. */
  repaint(region: Extent): void;
  /** The stroke ended, committed or not. */
  end(): void;
}

export interface MaskLayerProps {
  readonly store: AnnotatorStore<MaskDocument>;
  readonly selectedId: string | null;
  readonly hiddenIds?: ReadonlySet<string> | undefined;
  /** The fill opacity of an unselected mask, in `[0, 1]`. */
  readonly opacity: number;
  readonly cache: MaskCache;
  readonly zoom: number;
  readonly handle: RefObject<MaskLayerHandle | null>;
}

interface Sprite {
  readonly canvas: HTMLCanvasElement;
  readonly x: number;
  readonly y: number;
}

function colorOf(document: MaskDocument, labelClass: string): Rgb {
  const declared = document.schema.classes.find((one) => one.name === labelClass);
  const [red, green, blue] = cssColorToRgb(classColor(declared, labelClass));
  return [Math.round(red * 255), Math.round(green * 255), Math.round(blue * 255)];
}

function clampOpacity(value: number): number {
  return Number.isFinite(value) ? Math.min(1, Math.max(0, value)) : 0;
}

export function MaskLayer({ store, selectedId, hiddenIds, opacity, cache, zoom, handle }: MaskLayerProps): JSX.Element {
  const { document } = useAnnotatorSnapshot(store);
  const { width, height } = document.asset;
  const committedRef = useRef<HTMLCanvasElement | null>(null);
  const strokeRef = useRef<HTMLCanvasElement | null>(null);
  const sprites = useRef(new WeakMap<MaskGeometry, Map<string, Sprite | null>>());
  const scratch = useRef<ImageData | null>(null);
  const strokeImage = useRef<{ image: ImageData; stroke: MaskLayerStroke; color: Rgb } | null>(null);
  const [strokingId, setStrokingId] = useState<string | null>(null);

  const documentNow = useRef(document);
  useLayoutEffect(() => {
    documentNow.current = document;
  }, [document]);

  function scratchOf(context: CanvasRenderingContext2D, w: number, h: number): ImageData {
    const current = scratch.current;
    if (current !== null && current.width === w && current.height === h) return current;
    const made = context.createImageData(w, h);
    scratch.current = made;
    return made;
  }

  function spriteOf(context: CanvasRenderingContext2D, mask: MaskAnnotation, color: Rgb): Sprite | null {
    const key = color.join(",");
    let byColor = sprites.current.get(mask.geometry);
    if (byColor === undefined) {
      byColor = new Map();
      sprites.current.set(mask.geometry, byColor);
    }
    const known = byColor.get(key);
    if (known !== undefined) return known;
    let made: Sprite | null = null;
    try {
      const bounds = cache.index(mask.geometry).bounds;
      if (bounds !== null) {
        const raster = cache.raster(mask.geometry);
        const buffer = scratchOf(context, raster.width, raster.height);
        maskOverlay(raster, color, 1, { into: buffer.data, region: bounds });
        const canvas = window.document.createElement("canvas");
        canvas.width = bounds.width;
        canvas.height = bounds.height;
        canvas.getContext("2d")?.putImageData(buffer, -bounds.x, -bounds.y, bounds.x, bounds.y, bounds.width, bounds.height);
        made = { canvas, x: bounds.x, y: bounds.y };
      }
    } catch (error) {
      // A mask whose counts do not decode is kept as it is and drawn as nothing;
      // `maskEditability` is what tells the person.
      if (!(error instanceof MaskEncodingError)) throw error;
    }
    byColor.set(key, made);
    return made;
  }

  const base = clampOpacity(opacity);
  const strong = clampOpacity(opacity + SELECTED_MASK_BOOST);

  useLayoutEffect(() => {
    const canvas = committedRef.current;
    const context = canvas?.getContext("2d") ?? null;
    if (canvas === null || context === null) return;
    context.clearRect(0, 0, canvas.width, canvas.height);
    for (const mask of masksInDrawOrder(document)) {
      if (mask.id === strokingId || hiddenIds?.has(mask.id) === true) continue;
      const sprite = spriteOf(context, mask, colorOf(document, mask.label_class));
      if (sprite === null) continue;
      context.globalAlpha = mask.id === selectedId ? strong : base;
      context.drawImage(sprite.canvas, sprite.x, sprite.y);
    }
    context.globalAlpha = 1;
    // `spriteOf` reads only refs and `cache`, which is stable for the layer's life.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [document, selectedId, hiddenIds, base, strong, strokingId, width, height]);

  useLayoutEffect(() => {
    if (strokingId !== null) return;
    const canvas = strokeRef.current;
    canvas?.getContext("2d")?.clearRect(0, 0, canvas.width, canvas.height);
  }, [strokingId]);

  function put(region: Extent): void {
    const held = strokeImage.current;
    const context = strokeRef.current?.getContext("2d") ?? null;
    if (held === null || context === null) return;
    const { raster } = held.stroke;
    const x0 = Math.max(0, Math.floor(region.x));
    const y0 = Math.max(0, Math.floor(region.y));
    const x1 = Math.min(raster.width, Math.ceil(region.x + region.width));
    const y1 = Math.min(raster.height, Math.ceil(region.y + region.height));
    if (x1 <= x0 || y1 <= y0) return;
    const area = { x: x0, y: y0, width: x1 - x0, height: y1 - y0 };
    maskOverlay(raster, held.color, 1, { into: held.image.data, region: area });
    context.putImageData(held.image, 0, 0, area.x, area.y, area.width, area.height);
  }

  useImperativeHandle(
    handle,
    () => ({
      begin(stroke, bounds) {
        const canvas = strokeRef.current;
        const context = canvas?.getContext("2d") ?? null;
        setStrokingId(stroke.annotationId);
        if (canvas === null || context === null) return;
        const { raster } = stroke;
        const previous = strokeImage.current?.image;
        const image =
          previous !== undefined && previous.width === raster.width && previous.height === raster.height
            ? previous
            : context.createImageData(raster.width, raster.height);
        image.data.fill(0);
        strokeImage.current = { image, stroke, color: colorOf(documentNow.current, stroke.labelClass) };
        context.clearRect(0, 0, canvas.width, canvas.height);
        const first = unionExtent(bounds, stroke.dirty);
        if (first !== null) put(first);
      },
      repaint(region) {
        put(region);
      },
      end() {
        strokeImage.current = null;
        setStrokingId(null);
      },
    }),
    [],
  );

  const style = useMemo(
    () =>
      ({
        position: "absolute",
        inset: 0,
        width,
        height,
        pointerEvents: "none",
        imageRendering: imageRenderingAt(zoom),
      }) as const,
    [width, height, zoom],
  );

  return (
    <>
      <canvas ref={committedRef} data-testid="annotator-masks" width={width} height={height} style={style} aria-hidden="true" />
      <canvas
        ref={strokeRef}
        data-testid="annotator-mask-stroke"
        data-stroking={strokingId === null ? undefined : "true"}
        width={width}
        height={height}
        style={{ ...style, opacity: strong }}
        aria-hidden="true"
      />
    </>
  );
}

/**
 * The brush's footprint under the pointer, inside the stage's `<svg>`: a white
 * ring over a class-colour one, so it reads on any picture.
 */
export function MaskBrushCursor({ at, diameter, color, erasing }: {
  readonly at: Point;
  readonly diameter: number;
  readonly color: string;
  readonly erasing: boolean;
}): JSX.Element {
  const r = Math.max(0.5, diameter / 2);
  return (
    <g data-testid="mask-brush-cursor" data-erasing={erasing ? "true" : undefined} pointerEvents="none">
      <circle cx={at[0]} cy={at[1]} r={r} fill="none" stroke="white" strokeWidth={3} vectorEffect="non-scaling-stroke" />
      <circle
        cx={at[0]}
        cy={at[1]}
        r={r}
        fill="none"
        stroke={color}
        strokeWidth={1.5}
        strokeDasharray={erasing ? "4 3" : undefined}
        vectorEffect="non-scaling-stroke"
      />
    </g>
  );
}


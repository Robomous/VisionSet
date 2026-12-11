/**
 * An asset's depth map, drawn on one `<canvas>` at the asset's own pixel size
 * inside the stage, so it moves with the stage's zoom and pan and adds nothing to
 * the stage's own style. Always nearest-neighbour: a smoothed upscale would blend
 * a measured pixel into an unmeasured neighbour.
 *
 * The bytes are `paintDepth`'s; the opacity is a style, so moving it repaints nothing.
 */

import { memo, useLayoutEffect, useRef, type JSX } from "react";

import { paintDepth, type DepthRange, type DepthRaster } from "../../core/depth/depthMap";

export interface DepthLayerInput {
  readonly raster: DepthRaster;
  /** The metres the ramp's ends stand for; `null` when no pixel is valid. */
  readonly range: DepthRange | null;
  /** In `[0, 1]`. */
  readonly opacity: number;
}

export interface DepthLayerProps {
  readonly depth: DepthLayerInput;
}

export const DepthLayer = memo(function DepthLayer({ depth }: DepthLayerProps): JSX.Element {
  const ref = useRef<HTMLCanvasElement | null>(null);
  const { raster, range, opacity } = depth;

  useLayoutEffect(() => {
    const context = ref.current?.getContext("2d");
    if (context == null || raster.width === 0 || raster.height === 0) return;
    const image = context.createImageData(raster.width, raster.height);
    paintDepth(raster, range, image.data);
    context.putImageData(image, 0, 0);
  }, [raster, range]);

  return (
    <canvas
      ref={ref}
      data-testid="depth-layer"
      aria-hidden="true"
      width={raster.width}
      height={raster.height}
      style={{
        position: "absolute",
        inset: 0,
        width: "100%",
        height: "100%",
        pointerEvents: "none",
        imageRendering: "pixelated",
        opacity: Number.isFinite(opacity) ? Math.min(1, Math.max(0, opacity)) : 0,
      }}
    />
  );
});

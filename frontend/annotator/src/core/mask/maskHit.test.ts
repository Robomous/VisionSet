import { describe, expect, it } from "vitest";

import { annotation as box } from "../state/_sample";
import type { AnnotationSchema, AssetDescriptor } from "../types";
import { maskOf as rasterOf } from "./runs";
import { createMaskDocument, type MaskAnnotation } from "./maskDocument";
import { MaskCache, indexMask, maskContains, topmostMaskAt } from "./maskHit";
import { encodeMask } from "./rle";

const ASSET: AssetDescriptor = { id: "asset-1", width: 8, height: 6 };
const SCHEMA: AnnotationSchema = {
  project_id: "p",
  version: 1,
  classes: [{ name: "cell", geometries: ["mask"], color: null, attributes: [] }],
  description: null,
  created_at: null,
  provenance: null,
};

const ring = encodeMask(rasterOf(8, 6, [[1, 1, 3], [2, 1, 1], [2, 3, 3], [3, 1, 3]]));
const corner = encodeMask(rasterOf(8, 6, [[5, 7, 7]]));
const wide = encodeMask(rasterOf(8, 6, [[2, 0, 7]]));

function mask(id: string, geometry: typeof ring): MaskAnnotation {
  return { ...box(id), label_class: "cell", geometry };
}

describe("mask hit-testing", () => {
  it("is pixel-accurate: a hole and the pixel beside an edge miss", () => {
    expect(maskContains(ring, [1.2, 1.9])).toBe(true);
    expect(maskContains(ring, [2.5, 2.5])).toBe(false);
    expect(maskContains(ring, [4, 1])).toBe(false);
    expect(maskContains(ring, [3.999, 3.999])).toBe(true);
  });

  it("reaches the last pixel and refuses outside or non-finite points", () => {
    expect(maskContains(corner, [7.5, 5.5])).toBe(true);
    expect(maskContains(corner, [8, 5.5])).toBe(false);
    expect(maskContains(corner, [-0.1, 0])).toBe(false);
    expect(maskContains(corner, [Number.NaN, 5])).toBe(false);
    expect(maskContains({ type: "mask", size: [6, 8], counts: "!" }, [1, 1])).toBe(false);
  });

  it("answers the topmost of overlapping masks, then the one beneath", () => {
    const document = createMaskDocument(ASSET, SCHEMA, [mask("under", ring), mask("over", wide)]);
    const cache = new MaskCache();
    expect(topmostMaskAt(document, [1.5, 2.5], cache)?.id).toBe("over");
    expect(topmostMaskAt(document, [1.5, 1.5], cache)?.id).toBe("under");
    expect(topmostMaskAt(document, [6.5, 0.5], cache)).toBeNull();
  });

  it("indexes the foreground's extent for a prefilter, and caches by counts", () => {
    expect(indexMask(ring).bounds).toEqual({ x: 1, y: 1, width: 3, height: 3 });
    expect(indexMask(ring).area).toBe(8);
    const cache = new MaskCache({ maxIndexes: 1, maxRasterBytes: 48 });
    expect(cache.index(ring)).toBe(cache.index({ ...ring }));
    const raster = cache.raster(ring);
    expect(cache.raster({ ...ring })).toBe(raster);
    cache.raster(corner);
    expect(cache.raster(ring)).not.toBe(raster);
  });
});

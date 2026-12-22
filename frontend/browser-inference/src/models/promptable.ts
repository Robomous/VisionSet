import type { ExecutionProvider } from "../capabilities.js";

/**
 * The shape a promptable-segmentation model presents, whatever its weights are.
 *
 * EfficientSAM is the first model behind this, and the only one, but nothing here names
 * it: a second model (a bigger SAM, a different prompt encoder) implements the same four
 * methods, and the worker plumbing above this layer does not change to host it.
 */

/** A decoded image, ready for a model to look at. */
export interface PixelImage {
  readonly width: number;
  readonly height: number;
  /** Row-major RGB, exactly `width * height * 3` bytes. */
  readonly rgb: Uint8Array;
}

/** The points a caller clicked, in the pixel frame of the image they clicked on. */
export interface PointPrompt {
  readonly positive: readonly (readonly [number, number])[];
  /**
   * Background clicks, for a model that defines them. EfficientSAM-Ti does not: its prompt
   * encoder assigns a learned type embedding to labels `-1`, `1`, `2` and `3` and none to
   * `0`, so a point sent as a negative reaches the graph with no polarity and the model has
   * no way to express exclusion. It refuses any prompt with a non-empty `negative` rather
   * than answering with something that is not an exclusion. The field stays on the shared
   * type anyway — it is the seam a future promptable model with a real negative point reads
   * from, and dropping it now would make adding one later a breaking change.
   */
  readonly negative: readonly (readonly [number, number])[];
}

/**
 * What makes two prepared images the same embedding: the asset's content digest and the
 * caller's name for how its pixels were derived (decode, resize, orientation). Both are
 * the caller's assertion; the runtime checks only that a hit has the same size.
 *
 * Occurrence identity (which frame, batch or sequence position this asset is) is not part
 * of it and never reaches the worker: each `prepareImage` call returns its own handle.
 */
export interface EmbeddingKey {
  readonly assetDigest: string;
  readonly preprocessing: string;
}

/**
 * A handle to an image embedding the runtime is holding, not the image itself.
 *
 * Handles are per call. Two handles prepared under one `EmbeddingKey` share one embedding,
 * and both stop answering when it is evicted. A `suggest` against an evicted or replaced
 * handle is refused rather than silently answered with the wrong image's mask.
 */
export interface PreparedImage {
  readonly width: number;
  readonly height: number;
}

/** What a model answers a prompt with, before it becomes application geometry. */
export interface RawSegmentation {
  readonly width: number;
  readonly height: number;
  /**
   * `width * height` bytes, row-major, each exactly `0` or `1` — the shape a
   * mask-to-geometry step consumes, not a rendering format.
   */
  readonly mask: Uint8Array;
  readonly confidence: number;
}

/** The contract a promptable-segmentation model implements, independent of ONNX Runtime. */
export interface PromptableSegmentationRuntime {
  ready(): Promise<readonly ExecutionProvider[]>;
  prepareImage(
    image: PixelImage,
    options?: { readonly signal?: AbortSignal; readonly key?: EmbeddingKey },
  ): Promise<PreparedImage>;
  suggest(
    image: PreparedImage,
    prompt: PointPrompt,
    options?: { readonly signal?: AbortSignal },
  ): Promise<RawSegmentation>;
  dispose(): void;
}

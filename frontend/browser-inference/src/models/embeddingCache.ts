import { InferenceRuntimeError } from "../errors.js";
import type { EmbeddingKey } from "./promptable.js";
import type { ModelTensor } from "./session.js";

/** A key field longer than this is refused, so a cache index cannot grow with a caller's strings. */
export const MAX_EMBEDDING_KEY_LENGTH = 512;

export function requireEmbeddingCacheBytes(value: number | undefined): number {
  const bytes = value ?? 0;
  if (!Number.isSafeInteger(bytes) || bytes < 0) {
    throw new RangeError(
      `embeddingCacheBytes must be a non-negative safe integer, not ${String(value)}.`,
    );
  }
  return bytes;
}

export function requireEmbeddingKey(key: EmbeddingKey): void {
  for (const field of ["assetDigest", "preprocessing"] as const) {
    const value: unknown = (key as unknown as Record<string, unknown>)[field];
    if (typeof value !== "string" || value.length === 0 || value.length > MAX_EMBEDDING_KEY_LENGTH) {
      throw new InferenceRuntimeError(
        "prompt-rejected",
        `An embedding key's ${field} must be a string of 1 to ${MAX_EMBEDDING_KEY_LENGTH} characters.`,
      );
    }
  }
}

export interface CachedEmbedding {
  readonly generation: number;
  readonly width: number;
  readonly height: number;
  readonly embedding: ModelTensor;
}

/**
 * The embeddings one loaded graph pair has produced, least recently used first.
 *
 * Scoped to that graph pair: the host clears it whenever the pair is replaced or
 * released, so the model revision is part of every key by construction rather than a
 * string a caller could misstate. Occurrence identity is never stored here — two
 * occurrences of one asset are two caller handles naming one generation.
 *
 * The newest entry is kept even when it alone exceeds `maxBytes`, so a budget of `0` is
 * the one-slot behaviour: every insertion releases everything older.
 */
export interface EmbeddingCache {
  lookup(key: EmbeddingKey): CachedEmbedding | undefined;
  get(generation: number): CachedEmbedding | undefined;
  insert(entry: CachedEmbedding, key: EmbeddingKey | undefined): void;
  drop(generation: number): void;
  clear(): void;
  readonly bytes: number;
  readonly size: number;
}

function indexOf(key: EmbeddingKey): string {
  return JSON.stringify([key.assetDigest, key.preprocessing]);
}

export function createEmbeddingCache(maxBytes: number): EmbeddingCache {
  const entries = new Map<number, { entry: CachedEmbedding; index: string | null; bytes: number }>();
  const byIndex = new Map<string, number>();
  let bytes = 0;

  function touch(generation: number): CachedEmbedding | undefined {
    const record = entries.get(generation);
    if (record === undefined) return undefined;
    entries.delete(generation);
    entries.set(generation, record);
    return record.entry;
  }

  function drop(generation: number): void {
    const record = entries.get(generation);
    if (record === undefined) return;
    entries.delete(generation);
    if (record.index !== null) byIndex.delete(record.index);
    bytes -= record.bytes;
    record.entry.embedding.dispose?.();
  }

  return {
    lookup(key) {
      const generation = byIndex.get(indexOf(key));
      return generation === undefined ? undefined : touch(generation);
    },

    get: touch,

    insert(entry, key) {
      const index = key === undefined ? null : indexOf(key);
      if (index !== null) {
        const previous = byIndex.get(index);
        if (previous !== undefined) drop(previous);
        byIndex.set(index, entry.generation);
      }
      const size = entry.embedding.data.byteLength;
      entries.set(entry.generation, { entry, index, bytes: size });
      bytes += size;
      for (const generation of entries.keys()) {
        if (bytes <= maxBytes || entries.size <= 1) break;
        drop(generation);
      }
    },

    drop,

    clear() {
      for (const generation of [...entries.keys()]) drop(generation);
    },

    get bytes() {
      return bytes;
    },

    get size() {
      return entries.size;
    },
  };
}

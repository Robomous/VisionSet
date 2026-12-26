/** How the gallery names what it holds: the source and frame of each occurrence, and how many assets the occurrences show. */

import { formatCount } from "../../../lib/format";
import type { ProjectAsset } from "../../analyticsQueries";
import { trunkAssetLabel } from "../../datasetAsset";
import type { Source } from "../../queries";
import type { GalleryOccurrence } from "./analyticsState";

export interface SourceName {
  readonly name: string;
  /** Tells sources of one name apart, as `(2)`; null when the name is the only one. */
  readonly mark: string | null;
}

/** Each source's name, numbered in the order given wherever several share it. */
export function sourceNames(sources: readonly Pick<Source, "id" | "name">[]): ReadonlyMap<string, SourceName> {
  const uses = new Map<string, number>();
  for (const { name } of sources) uses.set(name, (uses.get(name) ?? 0) + 1);
  const taken = new Set(uses.keys());
  const next = new Map<string, number>();
  const named = new Map<string, SourceName>();
  for (const { id, name } of sources) {
    if (uses.get(name) === 1) {
      named.set(id, { name, mark: null });
      continue;
    }
    let n = next.get(name) ?? 1;
    while (taken.has(`${name} (${n})`)) n += 1;
    next.set(name, n + 1);
    named.set(id, { name, mark: `(${n})` });
  }
  return named;
}

export interface OccurrenceCaption {
  readonly source: SourceName | null;
  readonly frame: string;
  readonly full: string;
}

/** `names` is undefined until the sources are read. */
export function occurrenceCaption(
  { source_id: sourceId, position }: GalleryOccurrence,
  asset: ProjectAsset | undefined,
  names: ReadonlyMap<string, SourceName> | undefined,
): OccurrenceCaption {
  if (sourceId == null || position == null) {
    const label = asset === undefined ? "Asset" : trunkAssetLabel(asset);
    return { source: null, frame: label, full: label };
  }
  const frame = `frame ${position}`;
  if (names === undefined) return { source: null, frame, full: frame };
  const source = names.get(sourceId) ?? { name: `source ${sourceId.slice(0, 8)}`, mark: null };
  return { source, frame, full: `${source.name}${source.mark === null ? "" : ` ${source.mark}`}, ${frame}` };
}

/** The number of times is left out when every asset was seen once. */
export function seenWords(assets: number, occurrences: number): string {
  const held = `${formatCount(assets)} ${assets === 1 ? "asset" : "assets"}`;
  return assets === occurrences ? held : `${held}, seen ${formatCount(occurrences)} times`;
}

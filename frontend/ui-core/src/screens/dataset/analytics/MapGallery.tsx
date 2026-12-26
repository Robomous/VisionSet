/** The gallery of the embedding map: the assets behind the points, named by the report itself. */

import { useQueries } from "@tanstack/react-query";
import { useRef, useState, type JSX } from "react";

import { assetOccurrencesQuery } from "../../../annotator/trackQueries";
import { useApiClient } from "../../../data/VisionSetDataProvider";
import { EmptyState } from "../../../patterns/AsyncStates";
import type { EmbeddingProjection } from "../../analyticsQueries";
import { GALLERY_PAGE, type EmbeddingMapState, type GalleryOccurrence } from "./analyticsState";
import { occurrencesOf } from "./mapPoints";
import { galleryNoun, mapTitle } from "./mapWords";
import { CorrectSelectionButton } from "./CorrectSelection";
import { GalleryFrame, GalleryGrid, type GalleryHost } from "./Gallery";

/** The shown items, with the source and position of those whose asset the map holds at more than one occurrence. */
function useToldApart(projectId: string, items: readonly GalleryOccurrence[], shown: readonly GalleryOccurrence[]): readonly GalleryOccurrence[] {
  const client = useApiClient();
  const times = new Map<string, number>();
  for (const { asset_id: id } of items) times.set(id, (times.get(id) ?? 0) + 1);
  const repeated = [...new Set(shown.filter((one) => (times.get(one.asset_id) ?? 0) > 1).map((one) => one.asset_id))];
  const reads = useQueries({ queries: repeated.map((assetId) => assetOccurrencesQuery(client, projectId, assetId)) });
  const places = new Map(reads.flatMap((read) => read.data ?? []).map((one) => [one.id, one]));
  return shown.map((one) => {
    const place = one.occurrence_id === null ? undefined : places.get(one.occurrence_id);
    return place === undefined ? one : { ...one, source_id: place.source_id, position: place.position };
  });
}

export function MapGallery({ report, map, ...host }: Omit<GalleryHost, "onOpenBatch"> & { readonly report: EmbeddingProjection | undefined; readonly map: EmbeddingMapState }): JSX.Element {
  const shown = [map.drawn, ...map.points].join(" ");
  const [paging, setPaging] = useState({ shown, offset: 0 });
  const offset = paging.shown === shown ? paging.offset : 0;
  const items = report === undefined ? [] : occurrencesOf(report.points, map.points);
  const tiles = useToldApart(host.projectId, items, items.slice(offset, offset + GALLERY_PAGE));
  const heading = useRef<HTMLHeadingElement>(null);
  const title = mapTitle(map);
  // The report mints no selection token, which is what a correction is made from.
  const action = <CorrectSelectionButton withheld="A map selection cannot be sent to correction." />;
  return (
    <GalleryFrame {...host} heading={heading} title={title} action={action} count={items.length === 0 ? null : galleryNoun(map.kind, items.length)} total={items.length} offset={offset} onPage={(next) => setPaging({ shown, offset: next })}>
      {items.length === 0 ? (
        <EmptyState size="inline" art="dataset" data-testid="gallery-none" title="Nothing to show yet." description="Once a map is drawn, the assets on it appear here." />
      ) : (
        <GalleryGrid projectId={host.projectId} items={tiles} title={title} busy={false} state={host.state} dispatch={host.dispatch} />
      )}
    </GalleryFrame>
  );
}

/** The gallery of the embedding map: the assets behind the points, named by the report itself. */

import { useRef, useState, type JSX } from "react";

import { EmptyState } from "../../../patterns/AsyncStates";
import type { EmbeddingProjection } from "../../analyticsQueries";
import { GALLERY_PAGE, type EmbeddingMapState } from "./analyticsState";
import { occurrencesOf } from "./mapPoints";
import { galleryNoun, mapTitle } from "./mapWords";
import { CorrectSelectionButton } from "./CorrectSelection";
import { GalleryFrame, GalleryGrid, type GalleryHost } from "./Gallery";

export function MapGallery({ report, map, ...host }: Omit<GalleryHost, "onOpenBatch"> & { readonly report: EmbeddingProjection | undefined; readonly map: EmbeddingMapState }): JSX.Element {
  const shown = [map.drawn, ...map.points].join(" ");
  const [paging, setPaging] = useState({ shown, offset: 0 });
  const offset = paging.shown === shown ? paging.offset : 0;
  const items = report === undefined ? [] : occurrencesOf(report.points, map.points);
  const heading = useRef<HTMLHeadingElement>(null);
  const title = mapTitle(map);
  // The report mints no selection token, which is what a correction is made from.
  const action = <CorrectSelectionButton withheld="A map selection cannot be sent to correction." />;
  return (
    <GalleryFrame {...host} heading={heading} title={title} action={action} count={items.length === 0 ? null : galleryNoun(map.kind, items.length)} total={items.length} offset={offset} onPage={(next) => setPaging({ shown, offset: next })}>
      {items.length === 0 ? (
        <EmptyState size="inline" art="dataset" data-testid="gallery-none" title="Nothing to show yet." description="Once a map is drawn, the assets on it appear here." />
      ) : (
        <GalleryGrid projectId={host.projectId} items={items.slice(offset, offset + GALLERY_PAGE)} title={title} busy={false} state={host.state} dispatch={host.dispatch} />
      )}
    </GalleryFrame>
  );
}

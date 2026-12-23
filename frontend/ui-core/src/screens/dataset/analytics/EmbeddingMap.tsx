/**
 * The embedding map: the dataset's stored vectors on a plane, and everything the
 * report says about how far the picture can be trusted. A picture, never a
 * measure (`docs/content/quality.md`, *Embedding projection*).
 */

import { Orbit, RefreshCw } from "lucide-react";
import type { JSX } from "react";

import { Button, cn } from "@robomous/ui-core";

import { refusalProse } from "../../../data/refusals";
import { formatWhen } from "../../../lib/format";
import { EmptyState, ErrorState, LoadingState } from "../../../patterns/AsyncStates";
import { DescriptionRow } from "../../../patterns/DataDisplay";
import { Segmented, type SegmentOption } from "../../../patterns/Segmented";
import type { EmbeddingProjection, ProjectionKind, useEmbeddingProjection } from "../../analyticsQueries";
import type { AnalyticsViewState, EmbeddingMapState } from "./analyticsState";
import { DISTANCE_NOTE, UNCONVERGED_NOTE, emptyMap, filterNotes, gapWords, sampleNotes, trustWords, varianceWords } from "./mapWords";
import { EmbeddingScatter } from "./EmbeddingScatter";

const KINDS: readonly SegmentOption<ProjectionKind>[] = [
  { value: "asset", label: "An image", testId: "embedding-map-kind-asset" },
  { value: "region", label: "A label", testId: "embedding-map-kind-region" },
];

export function MapKindControl({ kind, onKind }: { readonly kind: ProjectionKind; readonly onKind: (kind: ProjectionKind) => void }): JSX.Element {
  return (
    <div className="flex flex-col gap-1.5">
      <span aria-hidden="true" className="text-xs font-medium text-muted-foreground">
        Each point is
      </span>
      <Segmented value={kind} options={KINDS} onChange={onKind} label="Each point is" testId="embedding-map-kind" />
    </div>
  );
}

function UnsupportedMap(): JSX.Element {
  return (
    <EmptyState
      size="compact"
      className="flex-none"
      data-testid="embedding-map-unsupported"
      icon={<Orbit aria-hidden="true" className="size-5" />}
      title="A release has no embedding map."
      description="The map is drawn from the dataset as it stands, not from a release. Open the working copy to see it."
    />
  );
}

export function EmbeddingMap({
  projectId,
  offered,
  query,
  state,
  map,
  onSelect,
}: {
  readonly projectId: string;
  /** False for a release, which no projection covers. */
  readonly offered: boolean;
  readonly query: ReturnType<typeof useEmbeddingProjection>;
  readonly state: AnalyticsViewState;
  readonly map: EmbeddingMapState;
  readonly onSelect: (points: readonly string[]) => void;
}): JSX.Element {
  const report = query.data;
  if (!offered) return <UnsupportedMap />;
  if (report === undefined) {
    if (query.isError) return <ErrorState message={refusalProse(query.error)} onRetry={() => void query.refetch()} />;
    return <LoadingState rows={6} label="Drawing the map" />;
  }
  const drawn = report.points.length > 0;
  return (
    <div className="flex flex-col gap-4" data-testid="embedding-map">
      {map.redrawn && (
        <p className="rounded-md border border-border/70 p-3 text-sm text-pretty" data-testid="embedding-map-redrawn">
          The dataset changed, so the map was drawn again and any selection was cleared.
        </p>
      )}
      {drawn ? (
        <>
          <Notes testId="embedding-map-filters" notes={filterNotes(state.filters, report, map.kind)} />
          <EmbeddingScatter
            projectId={projectId}
            points={report.points}
            kind={map.kind}
            selected={map.points}
            pickedAsset={state.picked?.asset_id ?? null}
            labelClass={map.kind === "region" ? state.filters.labelClass : null}
            onSelect={onSelect}
          />
          <p className="text-sm text-pretty" data-testid="embedding-map-distance">
            {DISTANCE_NOTE}
          </p>
          <Notes testId="embedding-map-sample" notes={sampleNotes(report)} />
        </>
      ) : (
        <EmptyState size="compact" art="dataset" className="flex-none" data-testid="embedding-map-empty" {...emptyMap(report, map.kind)} />
      )}
      <Freshness query={query} />
      <MapFacts report={report} />
    </div>
  );
}

function Notes({ notes, testId }: { readonly notes: readonly string[]; readonly testId: string }): JSX.Element | null {
  if (notes.length === 0) return null;
  return (
    <div className="flex flex-col gap-1 text-xs text-pretty text-muted-foreground" data-testid={testId}>
      {notes.map((note) => (
        <p key={note}>{note}</p>
      ))}
    </div>
  );
}

/** Whether what is on screen still is the dataset. The line keeps its place, so a check on focus moves nothing. */
function Freshness({ query }: { readonly query: ReturnType<typeof useEmbeddingProjection> }): JSX.Element {
  const checking = query.fetchStatus !== "idle";
  const failed = query.isError && !checking;
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs">
      <p className={cn("min-w-0 text-pretty", failed ? "text-destructive" : "text-muted-foreground")} data-testid="embedding-map-freshness">
        {checking
          ? "Checking for changes. Until that is done, this may be out of date."
          : failed
            ? `This may be out of date: it could not be checked. ${refusalProse(query.error)}`
            : `Checked ${formatWhen(new Date(query.dataUpdatedAt).toISOString())}.`}
      </p>
      <Button
        variant="outline"
        size="sm"
        aria-disabled={checking || undefined}
        className="aria-disabled:opacity-50"
        data-testid="embedding-map-check"
        onClick={() => {
          if (!checking) void query.refetch();
        }}
      >
        <RefreshCw data-icon="inline-start" aria-hidden="true" className="size-3.5" />
        {failed ? "Try again" : "Check again"}
      </Button>
    </div>
  );
}

function MapFacts({ report }: { readonly report: EmbeddingProjection }): JSX.Element {
  const quality = report.quality;
  return (
    <dl className="grid grid-cols-[7rem_minmax(0,1fr)] gap-x-3 gap-y-1.5 border-t border-border/70 pt-3 text-xs" data-testid="embedding-map-facts">
      <DescriptionRow term="Not on the map" data-testid="embedding-map-gaps">
        {gapWords(report)}
      </DescriptionRow>
      {quality !== null && (
        <>
          <DescriptionRow term="Neighbours kept" data-testid="embedding-map-trust">
            {trustWords(quality)}
          </DescriptionRow>
          <DescriptionRow term="Difference shown" data-testid="embedding-map-variance">
            {varianceWords(quality.explained_variance_ratio)}
          </DescriptionRow>
          {!quality.converged && (
            <DescriptionRow term="Not settled" data-testid="embedding-map-unconverged">
              {UNCONVERGED_NOTE}
            </DescriptionRow>
          )}
        </>
      )}
      <DescriptionRow term="Drawn by">
        <span className="font-mono">{report.parameters.method}</span> · vectors of {report.model.model_id}
      </DescriptionRow>
      <DescriptionRow term="Evidence">
        <span className="font-mono">{report.digest.slice(0, 12)}</span>
      </DescriptionRow>
    </dl>
  );
}

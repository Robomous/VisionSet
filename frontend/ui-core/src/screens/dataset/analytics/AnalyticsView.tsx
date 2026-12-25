/**
 * The open version, measured: one metric's buckets beside the occurrences
 * behind them (`docs/content/analytics.md`).
 *
 * ## Two directions of one selection
 *
 * A bar pressed in the chart selects its bucket, and the gallery shows the
 * occurrences its selection token resolves to; with no bar selected it shows
 * everything the answer counted. An occurrence picked in the gallery marks the
 * bars whose tokens resolve to its asset. Both are the server's answers: the
 * client never decides which bucket an asset belongs to. The embedding map is the
 * same selection over points, whose assets and occurrences its report names.
 *
 * ## Read-only, but for two actions
 *
 * Analytics only read. The working copy's existing *Remove from dataset* acts on
 * the picked occurrence's asset, through the same dialog and service as the wall;
 * a release is frozen and offers none. *Correct selection* sends everything the
 * gallery shows to correction, from a release too: it creates draft batches and
 * changes no release (`CorrectSelection.tsx`). A comparison offers neither.
 */

import { ChartColumn, CircleDot, RotateCcw, Shapes, Split, Tag, X } from "lucide-react";
import { useEffect, useRef, useState, type JSX, type ReactNode } from "react";

import { Button, Select, SelectContent, SelectItem, SelectTrigger, SelectValue, cn } from "@robomous/ui-core";

import { GEOMETRY_LABELS } from "../../../data/geometryCategory";
import { refusalProse } from "../../../data/refusals";
import { When } from "../../../lib/clock";
import { formatCount } from "../../../lib/format";
import { EmptyState, ErrorState, LoadingState } from "../../../patterns/AsyncStates";
import { BandFilter, BandTools, type FilterDimension } from "../../../patterns/BandTools";
import { StateChip } from "../../../patterns/StateChip";
import { WarnTip } from "../../../patterns/WarnTip";
import {
  useAnalyticsMetrics,
  useAnalyticsQuery,
  useEmbeddingProjection,
  type AnalyticsMetricInfo,
  type AnalyticsResult,
  type AnalyticsScope,
  type EmbeddingProjection,
} from "../../analyticsQueries";
import type { GeometryType } from "../../queries";
import type { DatasetVersion } from "../versions";
import {
  appliedFilters,
  queryBody,
  type AnalyticsAction,
  type AnalyticsViewState,
  type EmbeddingMapState,
  type SplitFold,
} from "./analyticsState";
import {
  UPDATING,
  bucketId,
  bucketLabel,
  coverageNoun,
  emptyProse,
  groupLabel,
  metricLabel,
  raised,
  reasonProse,
  reviewNote,
  spelled,
  statusState,
  valueText,
} from "./analyticsWords";
import { selectionOf, useBucketListbox, type BucketChartProps } from "./bucketListbox";
import { ScoreAbout } from "./ScoreAbout";
import { histogramOf } from "./histogramBins";
import { ScoreHistogram } from "./ScoreHistogram";
import { pairMatrixOf } from "./pairMatrix";
import { SplitPairMatrix } from "./SplitPairMatrix";
import { MoreBuckets, UnfinishedGrid, useWholeGrid } from "./MoreBuckets";
import { CheckMore } from "./CheckMore";
import { pickedWords, usePickedBuckets, type PickedBuckets } from "./pickedBuckets";
import { SpatialGrid } from "./SpatialGrid";
import { awaitsWholeGrid, chartNoun, spatialGridOf, type ChartNoun } from "./spatialCells";
import { drawingOf } from "./mapPoints";
import { EmbeddingMap, MapKindControl } from "./EmbeddingMap";
import { MAP_LABEL, mapSelectionWords } from "./mapWords";
import { FOCUS_OUTLINE } from "./focusOutline";
import { Gallery, type GalleryHost } from "./Gallery";
import { LeavingButton } from "./LeavingButton";
import { METRIC_TRIGGER, metricTrigger } from "./metricTrigger";
import { MapGallery } from "./MapGallery";
import { SavedViewTools } from "./SavedViewTools";
import { openedWords } from "./savedViewWords";
import { useStartingState } from "./useOpenedVersion";
import { useHeldBucket } from "./useHeldBucket";
import { CompareResult, CompareSides } from "./ComparePane";
import { anyFolds, sideName } from "./compareSides";
import { CompareTool } from "./CompareTool";
import { comparisonWords } from "./compareWords";
import { useComparison, type ComparisonRead } from "./useComparison";

const EMBEDDING_MAP = "view:embedding-map";
const SPLIT_CHOICES: readonly { readonly value: SplitFold; readonly label: string }[] = [
  { value: "train", label: "Train" },
  { value: "val", label: "Validation" },
  { value: "test", label: "Test" },
];

export interface AnalyticsViewProps {
  readonly projectId: string;
  readonly datasetId: string | undefined;
  readonly version: DatasetVersion;
  /** Every version of the dataset, newest first: what the open one can be compared with. */
  readonly versions: readonly DatasetVersion[];
  /** The classes the dataset's labels use, for the class filter. */
  readonly classes: readonly string[];
  /** The control that switches the wall between Images and Analytics, drawn at the band's end. */
  readonly switcher?: ReactNode;
  readonly onSavedViews: () => void;
  /** Opens a batch in the project's Overview; absent, a created correction is only named. */
  readonly onOpenBatch: ((batchId: string) => void) | undefined;
}

export function AnalyticsView({ projectId, datasetId, version, versions, classes, switcher, onSavedViews, onOpenBatch }: AnalyticsViewProps): JSX.Element {
  const [held, dispatch] = useStartingState();
  const [said, setSaid] = useState<string | null>(null);
  const release = version.release;
  const scope = scopeOf(version, datasetId);
  const split = release?.split ?? null;
  const catalogue = useAnalyticsMetrics(datasetId);
  const comparison = useComparison(held, versions, datasetId);
  const { state } = comparison;
  const body = queryBody(state);
  const { map, compare } = state;
  // While the map or a comparison is open the version's own answer is not asked for, and the last one is not on screen.
  const alone = map === null && compare === null;
  const query = useAnalyticsQuery(alone ? scope : undefined, body);
  useWholeGrid(query);
  const result = alone ? query.data : undefined;
  const projection = useDrawnMap(release === null ? datasetId : undefined, map, dispatch);
  const measured = result?.status === "available" ? result : undefined;

  useEffect(() => setSaid(null), [held.metric, held.groupBy, held.filters, held.bucket?.id, held.map?.kind, held.compare]);

  useHeldBucket(state, measured, query, dispatch);

  const found = usePickedBuckets(searchableOf(measured, query.isPlaceholderData), state.picked, state.bucket?.id, JSON.stringify([scope, body]));

  const filterDimensions = filterDimensionsOf(state, dispatch, classes, anyFolds(state, version, versions));
  const host = {
    projectId,
    datasetId,
    // Comparing only reads, and what it shows may be another version's.
    working: release === null && compare === null,
    state,
    dispatch,
    onOpenBatch,
    onRemoved: (label: string) => {
      setSaid(`Removed ${label} from the dataset.`);
      dispatch({ type: "pick", occurrence: null });
    },
  };

  return (
    <section className="flex min-h-0 min-w-0 flex-1 flex-col" aria-label={`Analytics of ${version.title}`} data-testid="analytics-view">
      <header className="flex min-h-12 shrink-0 flex-wrap items-center gap-x-2.5 gap-y-1 border-b border-border/70 px-4 py-2 md:px-6">
        <ChartColumn aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" strokeWidth={1.75} />
        <h2 className="shrink-0 text-sm font-semibold tracking-tight whitespace-nowrap">Analytics</h2>
        <span className="min-w-0 truncate text-xs text-muted-foreground">
          {shownWords(state, version)}
        </span>
        <div className="ml-auto flex shrink-0 items-center gap-2">
          <BandTools label="Analytics tools">
            <BandFilter dimensions={filterDimensions} data-testid="analytics-filter" />
            <CompareTool state={state} dispatch={dispatch} version={version} versions={versions} onSaid={setSaid} />
            <SavedViewTools
              projectId={projectId}
              scope={scope}
              title={version.title}
              state={state}
              result={query.isPlaceholderData ? undefined : measured}
              onSaved={(name) => setSaid(`Saved ${name}.`)}
              onBrowse={onSavedViews}
            />
          </BandTools>
          {switcher}
        </div>
      </header>

      <FilterBar
        state={state}
        dispatch={dispatch}
        words={statusWords(state, versions, measured, found, projection.data)}
        said={said}
        opened={openedWords(state, result, query.isError)}
        filterNames={filterDimensions}
      />

      <div className="grid min-h-0 flex-1 gap-px overflow-y-auto bg-border/70 xl:grid-cols-2 xl:overflow-hidden">
        <div className="flex min-h-0 min-w-0 flex-col gap-4 overflow-y-auto bg-background p-4 md:p-6" data-testid="analytics-chart-pane">
          {compare !== null && <CompareSides state={state} dispatch={dispatch} versions={versions} sides={compare} />}
          <MetricControls
            state={state}
            dispatch={dispatch}
            catalogue={catalogue.data?.items}
            result={result}
            updating={compare === null ? alone && query.isPlaceholderData : comparison.query.isPlaceholderData}
            mapped={release === null}
          />
          {compare !== null ? (
            <CompareResult state={state} dispatch={dispatch} versions={versions} version={version} read={comparison} />
          ) : map === null ? (
            <ResultBody folds={foldsOf(split)} query={query} state={state} dispatch={dispatch} found={found} onRetry={() => void query.refetch()} />
          ) : (
            <EmbeddingMap
              key={map.kind}
              projectId={projectId}
              offered={release === null}
              query={projection}
              state={state}
              map={map}
              onSelect={(points) => {
                setSaid(null);
                dispatch({ type: "points", points });
              }}
            />
          )}
        </div>
        <div className="flex min-h-0 min-w-0 flex-col bg-background" data-testid="analytics-gallery-pane">
          {map === null ? <AnswerGallery {...host} measured={measured} query={query} comparison={comparison} /> : <MapGallery {...host} report={projection.data} map={map} />}
        </div>
      </div>
    </section>
  );
}

/** The gallery of the version's own answer, or of the comparison open in its place. */
function AnswerGallery({ measured, query, comparison, ...host }: GalleryHost & { readonly measured: AnalyticsResult | undefined; readonly query: ReturnType<typeof useAnalyticsQuery>; readonly comparison: ComparisonRead }): JSX.Element {
  const comparing = host.state.compare !== null;
  return (
    <Gallery
      // Drops the occurrence page held for the last metric.
      key={host.state.metric}
      {...host}
      result={comparing ? comparison.data?.proposed : measured}
      query={query}
      comparing={comparing}
      onMeasureAgain={() => {
        host.dispatch({ type: "bucket", bucket: null });
        void (comparing ? comparison.query : query).refetch();
      }}
    />
  );
}

/** The answer a picked occurrence can be looked for in; undefined while it is another question's or unfinished. */
function searchableOf(measured: AnalyticsResult | undefined, isPlaceholderData: boolean): AnalyticsResult | undefined {
  return measured === undefined || isPlaceholderData || awaitsWholeGrid(measured) ? undefined : measured;
}

/** What the band says is on screen. */
function shownWords({ compare }: AnalyticsViewState, { title, release }: DatasetVersion): string {
  if (compare !== null) return "Comparing two sides · changes nothing";
  return `${title} · ${release === null ? "the dataset as it stands" : "frozen, never changes"}`;
}

function statusWords(state: AnalyticsViewState, versions: readonly DatasetVersion[], measured: AnalyticsResult | undefined, found: PickedBuckets, report: EmbeddingProjection | undefined): string {
  const { compare, kept, map } = state;
  if (compare !== null) return comparisonWords(state, { baseline: sideName(compare.baseline, versions, kept), proposed: sideName(compare.proposed, versions, kept) });
  return map === null ? selectionWords(state, measured, found) : mapSelectionWords(state, map, report);
}

/** The folds a release's split holds; null where the version has none. */
function foldsOf(split: Readonly<Record<SplitFold, number>> | null): readonly SplitFold[] | null {
  return split === null ? null : SPLIT_CHOICES.map((one) => one.value).filter((fold) => split[fold] > 0);
}

function scopeOf({ release }: DatasetVersion, datasetId: string | undefined): AnalyticsScope | undefined {
  if (release !== null) return { kind: "release", id: release.id };
  return datasetId === undefined ? undefined : { kind: "dataset", id: datasetId };
}

function filterDimensionsOf(state: AnalyticsViewState, dispatch: (action: AnalyticsAction) => void, classes: readonly string[], folded: boolean): readonly FilterDimension[] {
  return [
    {
      key: "class",
      label: "Class",
      icon: Tag,
      testId: "analytics-filter-class",
      choices: classes.map((name) => ({ value: name, label: name })),
      value: state.filters.labelClass,
      onChange: (next) => dispatch({ type: "filter", filters: { labelClass: next } }),
    },
    {
      key: "geometry",
      label: "Shape",
      icon: Shapes,
      testId: "analytics-filter-geometry",
      choices: Object.entries(GEOMETRY_LABELS).map(([value, label]) => ({ value, label: raised(label) })),
      value: state.filters.geometry,
      onChange: (next) => dispatch({ type: "filter", filters: { geometry: next as GeometryType | null } }),
    },
    ...(!folded
      ? []
      : [
          {
            key: "split",
            label: "Split",
            icon: Split,
            testId: "analytics-filter-split",
            choices: SPLIT_CHOICES,
            value: state.filters.split,
            onChange: (next: string | null) => dispatch({ type: "filter", filters: { split: next as SplitFold | null } }),
          },
        ]),
  ];
}

/** The map's report, with a drawing other than the one the person had told to the selection before it is on screen. */
function useDrawnMap(datasetId: string | undefined, map: EmbeddingMapState | null, dispatch: (action: AnalyticsAction) => void): ReturnType<typeof useEmbeddingProjection> {
  const projection = useEmbeddingProjection(datasetId, map?.kind ?? null);
  const drawing = projection.data === undefined ? undefined : drawingOf(projection.data);
  if (map !== null && drawing !== undefined && drawing !== map.drawn) dispatch({ type: "drawn", drawing });
  return projection;
}

/* The shared filter bar ------------------------------------------------------------- */

function FilterBar({
  state,
  dispatch,
  words,
  said: pressed,
  opened,
  filterNames,
}: {
  readonly state: AnalyticsViewState;
  readonly dispatch: (action: AnalyticsAction) => void;
  readonly words: string;
  /** What a press just did; it goes before what opening a saved view found. */
  readonly said: string | null;
  readonly opened: string | null;
  readonly filterNames: readonly FilterDimension[];
}): JSX.Element {
  const status = useRef<HTMLParagraphElement>(null);
  const said = pressed ?? opened;
  const applied = filterNames.filter((one) => one.value !== null);
  const selected = state.bucket !== null || (state.map !== null && state.map.points.length > 0);
  const anything = appliedFilters(state.filters) > 0 || selected || state.picked !== null;
  return (
    <div className="flex min-h-11 shrink-0 flex-wrap items-center gap-x-3 gap-y-1.5 border-b border-border/70 bg-muted/40 px-4 py-1.5 text-sm md:px-6" data-testid="analytics-filter-bar">
      {applied.length > 0 && (
        <ul className="flex flex-wrap items-center gap-1.5" aria-label="Filters applied">
          {applied.map((one) => {
            const choice = one.choices.find((c) => c.value === one.value);
            return (
              <li key={one.key} className="inline-flex h-6 items-center gap-1 rounded-md bg-background pr-0.5 pl-2 text-xs shadow-xs ring-1 ring-foreground/10" data-testid={`analytics-chip-${one.key}`}>
                <span className="text-muted-foreground">{one.label}</span>
                <span className="font-medium">{choice?.label ?? one.value}</span>
                <LeavingButton
                  variant="ghost"
                  size="icon-sm"
                  className="size-5"
                  aria-label={`Remove the ${one.label.toLowerCase()} filter`}
                  fallback={(leaving) => neighbouringChip(leaving) ?? status.current}
                  onClick={() => one.onChange(null)}
                >
                  <X aria-hidden="true" className="size-3" />
                </LeavingButton>
              </li>
            );
          })}
        </ul>
      )}
      <p ref={status} tabIndex={-1} role="status" aria-live="polite" className={cn("min-w-0 flex-1 truncate rounded-sm text-xs text-muted-foreground tabular-nums", FOCUS_OUTLINE)} data-testid="analytics-selection-status">
        {words}
        {said !== null && (
          <span className="text-foreground" data-testid="analytics-said">
            {" · "}
            {said}
          </span>
        )}
      </p>
      {selected && (
        <LeavingButton
          variant="ghost"
          size="sm"
          data-testid="analytics-clear-selection"
          fallback={() => status.current}
          onClick={() => dispatch(state.map === null ? { type: "bucket", bucket: null } : { type: "points", points: [] })}
        >
          <X data-icon="inline-start" aria-hidden="true" className="size-3.5" />
          Clear selection
        </LeavingButton>
      )}
      <Button
        variant="ghost"
        size="sm"
        className="aria-disabled:opacity-50"
        data-testid="analytics-reset"
        aria-disabled={!anything || undefined}
        onClick={() => {
          if (anything) dispatch({ type: "reset" });
        }}
      >
        <RotateCcw data-icon="inline-start" aria-hidden="true" className="size-3.5" />
        Reset
      </Button>
    </div>
  );
}

function neighbouringChip(leaving: HTMLElement): HTMLElement | null {
  const chip = leaving.closest("li");
  return (chip?.nextElementSibling ?? chip?.previousElementSibling)?.querySelector("button") ?? null;
}

function selectionWords(state: AnalyticsViewState, result: AnalyticsResult | undefined, found: PickedBuckets): string {
  const noun = chartNoun(result);
  const assets = (count: number): string => `${formatCount(count)} ${count === 1 ? "asset" : "assets"}`;
  const head =
    state.bucket !== null
      ? `${state.bucket.label}: ${assets(state.bucket.assets)} selected`
      : result?.selection != null
        ? `No ${noun} selected · ${assets(result.selection.assets)} counted`
        : `No ${noun} selected`;
  if (state.picked === null) return head;
  return `${head} · ${pickedWords(found, noun)}`;
}

/* Metric and grouping -------------------------------------------------------------- */

function MetricControls({
  state,
  dispatch,
  catalogue,
  result,
  updating,
  mapped,
}: {
  readonly state: AnalyticsViewState;
  readonly dispatch: (action: AnalyticsAction) => void;
  readonly catalogue: readonly AnalyticsMetricInfo[] | undefined;
  readonly result: AnalyticsResult | undefined;
  readonly updating: boolean;
  /** Whether this version can be drawn as an embedding map. */
  readonly mapped: boolean;
}): JSX.Element {
  const { map } = state;
  const entries = catalogue ?? [];
  const info = map === null ? entries.find((one) => one.name === state.metric) : undefined;
  const groupings = info?.group_by ?? [];
  const grouping = state.groupBy ?? result?.group_by ?? groupings[0] ?? null;
  return (
    <div className="flex flex-wrap items-end gap-3">
      <div className="flex min-w-48 flex-col gap-1.5">
        <label htmlFor={METRIC_TRIGGER} className="text-xs font-medium text-muted-foreground">
          Measure
        </label>
        <Select
          value={map === null ? state.metric : EMBEDDING_MAP}
          onValueChange={(next) => dispatch(next === EMBEDDING_MAP ? { type: "map", kind: "asset" } : { type: "metric", metric: next as AnalyticsViewState["metric"] })}
        >
          <SelectTrigger id={METRIC_TRIGGER} data-testid="analytics-metric" size="sm" className="w-56">
            <SelectValue>{map === null ? metricLabel(state.metric) : MAP_LABEL}</SelectValue>
          </SelectTrigger>
          <SelectContent>
            <MetricItems entries={entries.filter((one) => one.available)} />
            {state.compare === null && (
              <SelectItem value={EMBEDDING_MAP} data-testid="analytics-metric-embedding-map">
                {MAP_LABEL}
              </SelectItem>
            )}
            <MetricItems entries={entries.filter((one) => !one.available)} />
          </SelectContent>
        </Select>
      </div>
      {map !== null && mapped && <MapKindControl kind={map.kind} onKind={(kind) => dispatch({ type: "map", kind })} />}
      {groupings.length > 1 && grouping !== null && (
        <div className="flex flex-col gap-1.5">
          <label htmlFor="analytics-group" className="text-xs font-medium text-muted-foreground">
            Grouped by
          </label>
          <Select value={grouping} onValueChange={(next) => dispatch({ type: "groupBy", groupBy: next as AnalyticsViewState["groupBy"] })}>
            <SelectTrigger id="analytics-group" data-testid="analytics-group" size="sm" className="w-40">
              <SelectValue>{groupLabel(grouping)}</SelectValue>
            </SelectTrigger>
            <SelectContent>
              {groupings.map((one) => (
                <SelectItem key={one} value={one} data-testid={`analytics-group-${one}`}>
                  {groupLabel(one)}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      )}
      {(updating || result !== undefined) && <StateChip state={updating || result === undefined ? UPDATING : statusState(result)} testId="analytics-status" className="mb-0.5" />}
    </div>
  );
}

function MetricItems({ entries }: { readonly entries: readonly AnalyticsMetricInfo[] }): JSX.Element {
  return (
    <>
      {entries.map((one) => (
        <SelectItem key={one.name} value={one.name} disabled={!one.available} data-testid={`analytics-metric-${one.name}`}>
          <span className="flex flex-col">
            <span>{metricLabel(one.name)}</span>
            {!one.available && one.reason !== null && <span className="text-xs text-muted-foreground">{reasonProse(one.reason)}</span>}
          </span>
        </SelectItem>
      ))}
    </>
  );
}

/* The answer ---------------------------------------------------------------------- */

function ResultBody({
  folds,
  query,
  state,
  dispatch,
  found,
  onRetry,
}: {
  readonly query: ReturnType<typeof useAnalyticsQuery>;
  readonly state: AnalyticsViewState;
  readonly dispatch: (action: AnalyticsAction) => void;
  readonly found: PickedBuckets;
  readonly onRetry: () => void;
  /** The folds a release's split recipe holds; null where the scope has none. */
  readonly folds: readonly string[] | null;
}): JSX.Element {
  const chart = useRef<HTMLDivElement>(null);
  const result = query.data;
  if (result === undefined) {
    if (query.isError) return <ErrorState message={refusalProse(query.error)} onRetry={onRetry} />;
    return <LoadingState rows={6} label="Measuring" />;
  }
  if (result.status === "unavailable") return <UnavailableAnswer result={result} />;
  if (result.status === "stale") return <StaleAnswer result={result} onRetry={onRetry} />;
  if (awaitsWholeGrid(result)) return <UnfinishedGrid query={query} />;
  const noun = chartNoun(result);
  return (
    <div className={cn("flex flex-col gap-4 transition-opacity", query.isPlaceholderData && "opacity-60")} aria-busy={query.isPlaceholderData}>
      <div ref={chart}>
        <CountedAnswer result={result} state={state} dispatch={dispatch} holding={found.holding} folds={folds} />
      </div>
      <MoreBuckets query={query} result={result} chart={chart} />
      <CheckMore found={found} noun={noun} />
      <PickedBarsNotes unchecked={found.tooLarge} unreadable={found.unreadable} noun={noun} />
      <EvidenceNotes result={result} />
      <ScoreAbout result={result} />
      <Facts result={result} />
    </div>
  );
}

function UnavailableAnswer({ result }: { readonly result: AnalyticsResult }): JSX.Element {
  return (
    <EmptyState
      size="compact"
      className="flex-none"
      data-testid="analytics-unavailable"
      icon={<ChartColumn aria-hidden="true" className="size-5" />}
      title={`${metricLabel(result.metric)} cannot be measured here.`}
      description={result.reason === null ? "This build does not compute it for this version." : reasonProse(result.reason)}
    />
  );
}

function StaleAnswer({ result, onRetry }: { readonly result: AnalyticsResult; readonly onRetry: () => void }): JSX.Element {
  return (
    <div className="flex flex-col items-start gap-2 rounded-md border border-border/70 p-3 text-sm" data-testid="analytics-stale">
      <p className="text-pretty">
        This answer is out of date{result.reason === null ? "." : `: ${reasonProse(result.reason)}`}
      </p>
      <LeavingButton variant="outline" size="sm" fallback={metricTrigger} onClick={onRetry} data-testid="analytics-measure-again">
        Measure again
      </LeavingButton>
    </div>
  );
}

function CountedAnswer({
  result,
  state,
  dispatch,
  holding,
  folds,
}: {
  readonly result: AnalyticsResult;
  readonly state: AnalyticsViewState;
  readonly dispatch: (action: AnalyticsAction) => void;
  readonly holding: ReadonlySet<string>;
  readonly folds: readonly string[] | null;
}): JSX.Element {
  const counted = result.buckets.some((one) => one.value !== 0 || one.assets !== 0);
  const props = { result, state, dispatch, holding };
  const matrix = pairMatrixOf(result, folds);
  const cells = spatialGridOf(result);
  if (counted && cells !== null) return <SpatialGrid {...props} cells={cells} />;
  if (counted && matrix !== null) return <SplitPairMatrix {...props} matrix={matrix} />;
  const bins = histogramOf(result);
  if (counted && bins !== null) return <ScoreHistogram {...props} bins={bins} />;
  if (counted) return <BucketChart {...props} />;
  const filtered = appliedFilters(state.filters) > 0;
  return (
    <EmptyState
      size="compact"
      art="dataset"
      className="flex-none"
      data-testid="analytics-empty"
      title="Nothing counted."
      description={
        filtered
          ? `Nothing in this version matches these filters.${result.reason === null ? "" : ` ${reasonProse(result.reason)}`}`
          : result.reason !== null
            ? reasonProse(result.reason)
            : (emptyProse(result) ?? "Nothing in this version carries what this measures.")
      }
      {...(filtered
        ? {
            action: (
              <LeavingButton variant="outline" size="sm" fallback={metricTrigger} onClick={() => dispatch({ type: "clearFilters" })} data-testid="analytics-empty-clear">
                Clear filters
              </LeavingButton>
            ),
          }
        : {})}
    />
  );
}

function PickedBarsNotes({ unchecked, unreadable, noun }: { readonly unchecked: number; readonly unreadable: Error | undefined; readonly noun: ChartNoun }): JSX.Element {
  return (
    <>
      {unchecked > 0 && (
        <p className="text-xs text-muted-foreground" data-testid="analytics-unchecked">
          {formatCount(unchecked)} {unchecked === 1 ? `${noun} holds` : `${noun}s hold`} too many assets to check for the picked one.
        </p>
      )}
      {unreadable !== undefined && (
        <p className="text-xs text-pretty text-destructive" data-testid="analytics-unreadable">
          Which {noun}s hold the picked asset could not be read. {refusalProse(unreadable)}
        </p>
      )}
    </>
  );
}

function BucketChart({ result, state, dispatch, holding }: BucketChartProps): JSX.Element {
  const max = Math.max(...result.buckets.map((one) => Math.abs(one.value)), 0);
  const selectedAt = result.buckets.findIndex((one) => bucketId(one) === state.bucket?.id);
  // The grouping is named only once somebody chose one: a metric's own first grouping is in its name.
  const title = `${metricLabel(result.metric)}${state.groupBy === null || result.group_by === null ? "" : ` by ${groupLabel(result.group_by).toLowerCase()}`}`;
  const partial = result.next_cursor === null ? "" : `only the first ${formatCount(result.buckets.length)} shown`;
  const listbox = useBucketListbox<HTMLUListElement>(
    result.buckets.length,
    selectedAt,
    (at) => {
      const bucket = result.buckets[at];
      if (bucket !== undefined) dispatch({ type: "bucket", bucket: selectionOf(bucket, bucketLabel(result, bucket)) });
    },
    dispatch,
    state.bucket !== null,
  );

  return (
    <figure className="flex flex-col gap-2">
      <figcaption className="text-xs text-muted-foreground">
        {title}
        {result.unit === null ? "" : ` · in ${result.unit}`}
        {partial === "" ? "" : ` · ${partial}`}
      </figcaption>
      <ul ref={listbox.ref} role="listbox" aria-label={partial === "" ? title : `${title}, ${partial}`} className="flex flex-col" data-testid="analytics-chart">
        {result.buckets.map((bucket, index) => {
          const id = bucketId(bucket);
          const selected = state.bucket?.id === id;
          const holds = holding.has(id);
          const label = bucketLabel(result, bucket);
          const share = max === 0 ? 0 : (Math.abs(bucket.value) / max) * 100;
          return (
            <li
              key={id}
              role="option"
              aria-selected={selected}
              aria-label={`${label}: ${valueText(bucket.value)}, ${formatCount(bucket.assets)} ${bucket.assets === 1 ? "asset" : "assets"}${holds ? ", holds the picked asset" : ""}`}
              tabIndex={index === listbox.tabStop ? 0 : -1}
              data-testid={`analytics-bucket-${index}`}
              data-holds={holds || undefined}
              onFocus={() => listbox.reach(index)}
              onClick={() => listbox.press(index)}
              onKeyDown={(event) => listbox.onKey(event, index)}
              className={cn(
                "group/bar grid cursor-pointer grid-cols-[minmax(0,12rem)_minmax(0,1fr)_auto] items-center gap-3 rounded-md px-2 py-1.5 text-sm hover:bg-muted/50",
                FOCUS_OUTLINE,
                selected && "bg-muted",
              )}
            >
              <span className="flex min-w-0 items-center gap-1.5">
                {holds ? (
                  <CircleDot aria-hidden="true" className="size-3 shrink-0 text-foreground" strokeWidth={2} data-testid={`analytics-holds-${index}`} />
                ) : (
                  <span aria-hidden="true" className="size-3 shrink-0" />
                )}
                <span className={cn("truncate", selected ? "font-medium text-foreground" : "text-foreground/90")} title={label}>
                  {label}
                </span>
              </span>
              <span aria-hidden="true" className="h-2 overflow-hidden rounded-[2px] bg-foreground/10">
                <span className={cn("block h-full rounded-[2px]", selected ? "bg-primary" : holds ? "bg-foreground/70" : "bg-muted-foreground")} style={{ width: `${share}%` }} />
              </span>
              <span className={cn("w-24 text-right text-xs tabular-nums", selected ? "text-foreground" : "text-muted-foreground")}>
                <span className="font-medium text-foreground">{valueText(bucket.value)}</span> · {formatCount(bucket.assets)}
              </span>
            </li>
          );
        })}
      </ul>
      <p className="text-xs text-muted-foreground">Each bar: its value · the assets behind it. Select a bar to see them.</p>
    </figure>
  );
}

/** Evidence the answer could not read, and how to take what it did: said where the chart is, not only in the facts. */
function EvidenceNotes({ result }: { readonly result: AnalyticsResult }): JSX.Element | null {
  const coverage = result.coverage;
  const gap = coverage === null ? 0 : coverage.missing + coverage.stale;
  const note = reviewNote(result);
  if (gap === 0 && note === null) return null;
  return (
    <div className="flex flex-col gap-1 text-xs text-pretty text-muted-foreground">
      {coverage !== null && gap > 0 && (
        <p data-testid="analytics-coverage-gap">
          {formatCount(coverage.missing)} missing and {formatCount(coverage.stale)} out-of-date {coverageNoun(result.metric, gap, result.provenance?.embedding_model != null)} are not in this answer.
        </p>
      )}
      {note !== null && <p data-testid="analytics-review-note">{note}</p>}
    </div>
  );
}

function Facts({ result }: { readonly result: AnalyticsResult }): JSX.Element {
  const coverage = result.coverage;
  const denominators = result.denominators.length > 0 ? result.denominators : result.denominator === null ? [] : [result.denominator];
  return (
    <dl className="grid grid-cols-[7rem_minmax(0,1fr)] gap-x-3 gap-y-1.5 border-t border-border/70 pt-3 text-xs" data-testid="analytics-facts">
      {coverage !== null && (
        <>
          <dt className="text-muted-foreground">Coverage</dt>
          <dd className="flex items-center gap-1.5 tabular-nums" data-testid="analytics-coverage">
            {formatCount(coverage.measured)} of {formatCount(coverage.total)} {coverageNoun(result.metric, coverage.total, result.provenance?.embedding_model != null)} measured · {formatCount(coverage.missing)} missing · {formatCount(coverage.stale)} stale
            {result.reason !== null && coverage.missing > 0 && (
              <WarnTip title="Some were not measured" size="sm" testId="analytics-coverage-reason">
                {reasonProse(result.reason)}
              </WarnTip>
            )}
          </dd>
        </>
      )}
      {denominators.length > 0 && (
        <>
          <dt className="text-muted-foreground">Out of</dt>
          <dd className="tabular-nums" data-testid="analytics-denominators">
            {denominators.map((one) => `${formatCount(one.value)} ${spelled(one.name).toLowerCase()}`).join(" · ")}
          </dd>
        </>
      )}
      {result.provenance !== null && (
        <>
          <dt className="text-muted-foreground">Measured by</dt>
          <dd className="truncate" data-testid="analytics-provenance">
            <span className="font-mono">{result.provenance.algorithm}</span> v{result.provenance.version}
            {result.provenance.embedding_model === null ? "" : ` · vectors of ${result.provenance.embedding_model.model_id}`}
          </dd>
        </>
      )}
      <dt className="text-muted-foreground">Evidence</dt>
      <dd className="truncate" title={result.scope.evidence_revision}>
        <span className="font-mono">{result.scope.evidence_revision.slice(0, 12)}</span> · <When iso={result.scope.computed_at} />
      </dd>
    </dl>
  );
}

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
 * client never decides which bucket an asset belongs to.
 *
 * ## Read-only, but for one curation
 *
 * Analytics only read. The one action offered is the working copy's existing
 * *Remove from dataset*, on the picked occurrence's asset, through the same
 * dialog and service as the wall. A release is frozen and offers none. No other
 * review action has a service that takes an analytics selection, so none is
 * offered.
 */

import { ChartColumn, CircleDot, RotateCcw, Shapes, Split, Tag, Trash2, X } from "lucide-react";
import { useEffect, useRef, useState, type JSX, type KeyboardEvent, type ReactNode } from "react";

import { Button, Select, SelectContent, SelectItem, SelectTrigger, SelectValue, cn } from "@robomous/ui-core";

import { asApiError } from "../../../data/errors";
import { GEOMETRY_LABELS } from "../../../data/geometryCategory";
import { refusalProse } from "../../../data/refusals";
import { formatCount, formatWhen } from "../../../lib/format";
import { EmptyState, ErrorState, LoadingState } from "../../../patterns/AsyncStates";
import { BandFilter, BandTools, type FilterDimension } from "../../../patterns/BandTools";
import { StateChip } from "../../../patterns/StateChip";
import { WarnTip } from "../../../patterns/WarnTip";
import { AssetThumbnail } from "../../AssetThumbnail";
import { trunkAssetLabel } from "../../datasetAsset";
import {
  useAnalyticsMetrics,
  useAnalyticsQuery,
  useProjectAsset,
  useSelectionOccurrences,
  type AnalyticsMetricInfo,
  type AnalyticsResult,
  type AnalyticsScope,
  type OccurrenceRef,
} from "../../analyticsQueries";
import type { GeometryType } from "../../queries";
import { RemoveAssetDialog } from "../dialogs";
import type { DatasetVersion } from "../versions";
import {
  appliedFilters,
  occurrenceKey,
  queryBody,
  sameOccurrence,
  useAnalyticsViewState,
  type AnalyticsAction,
  type AnalyticsViewState,
  type SplitFold,
} from "./analyticsState";
import {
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

const GALLERY_PAGE = 48;
const SPLIT_CHOICES: readonly { readonly value: SplitFold; readonly label: string }[] = [
  { value: "train", label: "Train" },
  { value: "val", label: "Validation" },
  { value: "test", label: "Test" },
];

export interface AnalyticsViewProps {
  readonly projectId: string;
  readonly datasetId: string | undefined;
  readonly version: DatasetVersion;
  /** The classes the dataset's labels use, for the class filter. */
  readonly classes: readonly string[];
  /** The control that switches the wall between Images and Analytics, drawn at the band's end. */
  readonly switcher?: ReactNode;
}

export function AnalyticsView({ projectId, datasetId, version, classes, switcher }: AnalyticsViewProps): JSX.Element {
  const [state, dispatch] = useAnalyticsViewState();
  const [said, setSaid] = useState<string | null>(null);
  const release = version.release;
  const scope: AnalyticsScope | undefined = release !== null ? { kind: "release", id: release.id } : datasetId === undefined ? undefined : { kind: "dataset", id: datasetId };
  const split = release?.split ?? null;
  const folds = split === null ? null : SPLIT_CHOICES.map((one) => one.value).filter((fold) => split[fold] > 0);
  const catalogue = useAnalyticsMetrics(datasetId);
  const body = queryBody(state);
  const query = useAnalyticsQuery(scope, body);
  useWholeGrid(query);
  const result = query.data;
  const measured = result !== undefined && result.status === "available" ? result : undefined;

  useEffect(() => setSaid(null), [state.metric, state.groupBy, state.filters, state.bucket?.id]);

  // A re-read answer mints new tokens; the selected bar keeps its place by its key.
  useEffect(() => {
    if (measured === undefined || state.bucket === null) return;
    const same = measured.buckets.find((one) => bucketId(one) === state.bucket?.id);
    if (same === undefined) dispatch({ type: "bucket", bucket: null });
    else if (same.selection.token !== state.bucket.token) dispatch({ type: "rebucket", token: same.selection.token, assets: same.selection.assets });
  }, [measured, state.bucket, dispatch]);

  const searchable = measured === undefined || query.isPlaceholderData || awaitsWholeGrid(measured) ? undefined : measured;
  const found = usePickedBuckets(searchable, state.picked, state.bucket?.id, JSON.stringify([scope, body]));

  const filterDimensions: FilterDimension[] = [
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
    ...(release?.split == null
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

  return (
    <section className="flex min-h-0 min-w-0 flex-1 flex-col" aria-label={`Analytics of ${version.title}`} data-testid="analytics-view">
      <header className="flex min-h-12 shrink-0 flex-wrap items-center gap-x-2.5 gap-y-1 border-b border-border/70 px-4 py-2 md:px-6">
        <ChartColumn aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" strokeWidth={1.75} />
        <h2 className="shrink-0 text-sm font-semibold tracking-tight whitespace-nowrap">Analytics</h2>
        <span className="min-w-0 truncate text-xs text-muted-foreground">
          {version.title} · {release === null ? "the dataset as it stands" : "frozen, never changes"}
        </span>
        <div className="ml-auto flex shrink-0 items-center gap-2">
          <BandTools label="Analytics tools">
            <BandFilter dimensions={filterDimensions} data-testid="analytics-filter" />
          </BandTools>
          {switcher}
        </div>
      </header>

      <FilterBar state={state} dispatch={dispatch} result={measured} found={found} said={said} filterNames={filterDimensions} />

      <div className="grid min-h-0 flex-1 gap-px overflow-y-auto bg-border/70 xl:grid-cols-2 xl:overflow-hidden">
        <div className="flex min-h-0 min-w-0 flex-col gap-4 overflow-y-auto bg-background p-4 md:p-6" data-testid="analytics-chart-pane">
          <MetricControls state={state} dispatch={dispatch} catalogue={catalogue.data?.items} result={result} />
          <ResultBody
            folds={folds}
            query={query}
            state={state}
            dispatch={dispatch}
            found={found}
            onRetry={() => void query.refetch()}
          />
        </div>
        <div className="flex min-h-0 min-w-0 flex-col bg-background" data-testid="analytics-gallery-pane">
          <Gallery
            projectId={projectId}
            datasetId={datasetId}
            working={release === null}
            result={measured}
            state={state}
            dispatch={dispatch}
            onMeasureAgain={() => {
              dispatch({ type: "bucket", bucket: null });
              void query.refetch();
            }}
            onRemoved={(label) => {
              setSaid(`Removed ${label} from the dataset.`);
              dispatch({ type: "pick", occurrence: null });
            }}
          />
        </div>
      </div>
    </section>
  );
}

/* The shared filter bar ------------------------------------------------------------- */

function FilterBar({
  state,
  dispatch,
  result,
  found,
  said,
  filterNames,
}: {
  readonly state: AnalyticsViewState;
  readonly dispatch: (action: AnalyticsAction) => void;
  readonly result: AnalyticsResult | undefined;
  readonly found: PickedBuckets;
  readonly said: string | null;
  readonly filterNames: readonly FilterDimension[];
}): JSX.Element {
  const applied = filterNames.filter((one) => one.value !== null);
  const anything = appliedFilters(state.filters) > 0 || state.bucket !== null || state.picked !== null;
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
                <Button variant="ghost" size="icon-sm" className="size-5" aria-label={`Remove the ${one.label.toLowerCase()} filter`} onClick={() => one.onChange(null)}>
                  <X aria-hidden="true" className="size-3" />
                </Button>
              </li>
            );
          })}
        </ul>
      )}
      <p role="status" aria-live="polite" className="min-w-0 flex-1 truncate text-xs text-muted-foreground tabular-nums" data-testid="analytics-selection-status">
        {selectionWords(state, result, found)}
        {said !== null && (
          <span className="text-foreground" data-testid="analytics-said">
            {" · "}
            {said}
          </span>
        )}
      </p>
      {state.bucket !== null && (
        <Button variant="ghost" size="sm" data-testid="analytics-clear-selection" onClick={() => dispatch({ type: "bucket", bucket: null })}>
          <X data-icon="inline-start" aria-hidden="true" className="size-3.5" />
          Clear selection
        </Button>
      )}
      <Button variant="ghost" size="sm" data-testid="analytics-reset" disabled={!anything} onClick={() => dispatch({ type: "reset" })}>
        <RotateCcw data-icon="inline-start" aria-hidden="true" className="size-3.5" />
        Reset
      </Button>
    </div>
  );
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
}: {
  readonly state: AnalyticsViewState;
  readonly dispatch: (action: AnalyticsAction) => void;
  readonly catalogue: readonly AnalyticsMetricInfo[] | undefined;
  readonly result: AnalyticsResult | undefined;
}): JSX.Element {
  const entries = catalogue ?? [];
  const ordered = [...entries.filter((one) => one.available), ...entries.filter((one) => !one.available)];
  const info = entries.find((one) => one.name === state.metric);
  const groupings = info?.group_by ?? [];
  const grouping = state.groupBy ?? result?.group_by ?? groupings[0] ?? null;
  return (
    <div className="flex flex-wrap items-end gap-3">
      <div className="flex min-w-48 flex-col gap-1.5">
        <label htmlFor="analytics-metric" className="text-xs font-medium text-muted-foreground">
          Measure
        </label>
        <Select value={state.metric} onValueChange={(next) => dispatch({ type: "metric", metric: next as AnalyticsViewState["metric"] })}>
          <SelectTrigger id="analytics-metric" data-testid="analytics-metric" size="sm" className="w-56">
            <SelectValue>{metricLabel(state.metric)}</SelectValue>
          </SelectTrigger>
          <SelectContent>
            {ordered.map((one) => (
              <SelectItem key={one.name} value={one.name} disabled={!one.available} data-testid={`analytics-metric-${one.name}`}>
                <span className="flex flex-col">
                  <span>{metricLabel(one.name)}</span>
                  {!one.available && one.reason !== null && <span className="text-xs text-muted-foreground">{reasonProse(one.reason)}</span>}
                </span>
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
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
      {result !== undefined && <StateChip state={statusState(result)} testId="analytics-status" className="mb-0.5" />}
    </div>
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
      <Button variant="outline" size="sm" onClick={onRetry} data-testid="analytics-measure-again">
        Measure again
      </Button>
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
              <Button variant="outline" size="sm" onClick={() => dispatch({ type: "clearFilters" })} data-testid="analytics-empty-clear">
                Clear filters
              </Button>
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
                "group/bar grid cursor-pointer grid-cols-[minmax(0,12rem)_minmax(0,1fr)_auto] items-center gap-3 rounded-md px-2 py-1.5 text-sm outline-none hover:bg-muted/60 focus-visible:ring-2 focus-visible:ring-ring/50",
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
                <span className={cn("block h-full rounded-[2px]", selected ? "bg-primary" : holds ? "bg-foreground/70" : "bg-muted-foreground/70")} style={{ width: `${share}%` }} />
              </span>
              <span className="w-24 text-right text-xs text-muted-foreground tabular-nums">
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
        <span className="font-mono">{result.scope.evidence_revision.slice(0, 12)}</span> · {formatWhen(result.scope.computed_at)}
      </dd>
    </dl>
  );
}

/* The gallery --------------------------------------------------------------------- */

function Gallery({
  projectId,
  datasetId,
  working,
  result,
  state,
  dispatch,
  onMeasureAgain,
  onRemoved,
}: {
  readonly projectId: string;
  readonly datasetId: string | undefined;
  readonly working: boolean;
  readonly result: AnalyticsResult | undefined;
  readonly state: AnalyticsViewState;
  readonly dispatch: (action: AnalyticsAction) => void;
  readonly onMeasureAgain: () => void;
  readonly onRemoved: (label: string) => void;
}): JSX.Element {
  const token = state.bucket?.token ?? result?.selection?.token ?? null;
  const [paging, setPaging] = useState({ token, offset: 0 });
  const offset = paging.token === token ? paging.offset : 0;
  const page = useSelectionOccurrences(token, GALLERY_PAGE, offset);
  const title = state.bucket?.label ?? "Everything counted";

  return (
    <>
      <div className="flex min-h-12 shrink-0 flex-wrap items-center gap-x-2.5 gap-y-1 border-b border-border/70 px-4 py-2 md:px-6">
        <h3 className="min-w-0 truncate text-sm font-semibold tracking-tight" data-testid="gallery-title">
          {title}
        </h3>
        <GalleryCount shown={token !== null && page.data !== undefined && !page.isError} total={page.data?.total ?? 0} />
        <GalleryPager offset={offset} total={page.data?.total ?? 0} onPage={(next) => setPaging({ token, offset: next })} />
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto p-4 md:p-6">
        <GalleryBody projectId={projectId} token={token} page={page} title={title} state={state} dispatch={dispatch} onMeasureAgain={onMeasureAgain} />
      </div>
      {state.picked !== null && (
        <Picked projectId={projectId} datasetId={datasetId} working={working} occurrence={state.picked} onClear={() => dispatch({ type: "pick", occurrence: null })} onRemoved={onRemoved} />
      )}
    </>
  );
}

function GalleryCount({ shown, total }: { readonly shown: boolean; readonly total: number }): JSX.Element | null {
  if (!shown) return null;
  return (
    <span className="shrink-0 text-xs text-muted-foreground tabular-nums" data-testid="gallery-count">
      {formatCount(total)} {total === 1 ? "occurrence" : "occurrences"}
    </span>
  );
}

function GalleryPager({ offset, total, onPage }: { readonly offset: number; readonly total: number; readonly onPage: (offset: number) => void }): JSX.Element | null {
  if (total <= GALLERY_PAGE) return null;
  return (
    <div className="ml-auto flex shrink-0 items-center gap-2">
      <span className="text-xs text-muted-foreground tabular-nums">
        {offset + 1}&ndash;{Math.min(offset + GALLERY_PAGE, total)} of {formatCount(total)}
      </span>
      <Button variant="outline" size="sm" disabled={offset === 0} onClick={() => onPage(Math.max(0, offset - GALLERY_PAGE))}>
        Previous
      </Button>
      <Button variant="outline" size="sm" disabled={offset + GALLERY_PAGE >= total} onClick={() => onPage(offset + GALLERY_PAGE)}>
        Next
      </Button>
    </div>
  );
}

function GalleryBody({
  projectId,
  token,
  page,
  title,
  state,
  dispatch,
  onMeasureAgain,
}: {
  readonly projectId: string;
  readonly token: string | null;
  readonly page: ReturnType<typeof useSelectionOccurrences>;
  readonly title: string;
  readonly state: AnalyticsViewState;
  readonly dispatch: (action: AnalyticsAction) => void;
  readonly onMeasureAgain: () => void;
}): JSX.Element {
  if (token === null) {
    return <EmptyState size="inline" art="dataset" data-testid="gallery-none" title="Nothing to show yet." description="Once this measures something, what it counted appears here." />;
  }
  if (page.isError && asApiError(page.error).code === "ANALYTICS_SELECTION_STALE") {
    return (
      <div className="flex flex-col items-start gap-2 text-sm" data-testid="gallery-stale">
        <p className="text-pretty">{refusalProse(page.error)}</p>
        <Button variant="outline" size="sm" onClick={onMeasureAgain} data-testid="gallery-measure-again">
          Measure again
        </Button>
      </div>
    );
  }
  if (page.isError) return <ErrorState message={refusalProse(page.error)} onRetry={() => void page.refetch()} />;
  if (page.data === undefined) return <LoadingState rows={4} label="Loading assets" />;
  if (page.data.items.length === 0) {
    return <EmptyState size="inline" art="dataset" data-testid="gallery-empty" title="No assets here." description="Nothing this selection names is in this version." />;
  }
  return <GalleryGrid projectId={projectId} items={page.data.items} title={title} busy={page.isPlaceholderData} state={state} dispatch={dispatch} />;
}

/** The one tile that takes Tab: the picked one while it is shown here, else the first. */
function tabStopAt(items: readonly OccurrenceRef[], picked: OccurrenceRef | null): number {
  const at = picked === null ? -1 : items.findIndex((one) => sameOccurrence(one, picked));
  return at >= 0 ? at : 0;
}

function GalleryGrid({
  projectId,
  items,
  title,
  busy,
  state,
  dispatch,
}: {
  readonly projectId: string;
  readonly items: readonly OccurrenceRef[];
  readonly title: string;
  readonly busy: boolean;
  readonly state: AnalyticsViewState;
  readonly dispatch: (action: AnalyticsAction) => void;
}): JSX.Element {
  const grid = useRef<HTMLDivElement>(null);
  const tabStop = tabStopAt(items, state.picked);

  function columns(): number {
    const template = grid.current === null ? "" : getComputedStyle(grid.current).gridTemplateColumns;
    return Math.max(1, template.split(" ").filter(Boolean).length);
  }

  function onKey(event: KeyboardEvent<HTMLDivElement>, at: number): void {
    const moves: Record<string, number> = { ArrowLeft: at - 1, ArrowRight: at + 1, ArrowUp: at - columns(), ArrowDown: at + columns() };
    const to = moves[event.key];
    if (to !== undefined) {
      const next = Math.max(0, Math.min(items.length - 1, to));
      grid.current?.querySelectorAll<HTMLElement>('[role="option"]')[next]?.focus();
    } else if (event.key === "Enter" || event.key === " ") {
      const occurrence = items[at];
      if (occurrence !== undefined) dispatch({ type: "pick", occurrence });
    } else if (event.key === "Escape" && state.picked !== null) dispatch({ type: "pick", occurrence: null });
    else return;
    event.preventDefault();
  }

  return (
    <div ref={grid} role="listbox" aria-label={`Assets in ${title}`} aria-busy={busy} data-testid="analytics-gallery" className="grid grid-cols-[repeat(auto-fill,minmax(8rem,1fr))] gap-2">
      {items.map((occurrence, index) => (
        <GalleryTile
          key={occurrenceKey(occurrence)}
          projectId={projectId}
          occurrence={occurrence}
          picked={sameOccurrence(occurrence, state.picked)}
          tabbable={index === tabStop}
          onPick={() => dispatch({ type: "pick", occurrence })}
          onKeyDown={(event) => onKey(event, index)}
        />
      ))}
    </div>
  );
}

function GalleryTile({
  projectId,
  occurrence,
  picked,
  tabbable,
  onPick,
  onKeyDown,
}: {
  readonly projectId: string;
  readonly occurrence: OccurrenceRef;
  readonly picked: boolean;
  readonly tabbable: boolean;
  readonly onPick: () => void;
  readonly onKeyDown: (event: KeyboardEvent<HTMLDivElement>) => void;
}): JSX.Element {
  const asset = useProjectAsset(projectId, occurrence.asset_id);
  const label = asset.data === undefined ? "Asset" : trunkAssetLabel(asset.data);
  return (
    <div
      role="option"
      aria-selected={picked}
      aria-label={label}
      tabIndex={tabbable ? 0 : -1}
      data-testid={`gallery-${occurrenceKey(occurrence)}`}
      onClick={onPick}
      onKeyDown={onKeyDown}
      className={cn(
        "vs-image-outline relative block aspect-[4/3] w-full cursor-pointer overflow-hidden rounded-md bg-stage outline-none transition-transform duration-100 ease-out focus-visible:ring-2 focus-visible:ring-ring/60 active:scale-[0.98] motion-reduce:transition-none",
        picked && "ring-2 ring-foreground ring-offset-2 ring-offset-background",
      )}
    >
      {asset.data !== undefined && <AssetThumbnail projectId={projectId} assetId={occurrence.asset_id} thumbnailHash={asset.data.thumbnail_hash} alt="" className="size-full object-cover" />}
      <span className="dark pointer-events-none absolute inset-x-0 bottom-0 flex h-2/5 items-end bg-linear-to-t from-background/80 via-background/35 to-transparent px-2 pb-1.5 text-[11px] leading-none text-foreground tabular-nums [text-shadow:0_1px_2px_var(--background)]">
        <span className="truncate font-mono text-foreground/80">{label}</span>
      </span>
    </div>
  );
}

function Picked({
  projectId,
  datasetId,
  working,
  occurrence,
  onClear,
  onRemoved,
}: {
  readonly projectId: string;
  readonly datasetId: string | undefined;
  readonly working: boolean;
  readonly occurrence: OccurrenceRef;
  readonly onClear: () => void;
  readonly onRemoved: (label: string) => void;
}): JSX.Element {
  const asset = useProjectAsset(projectId, occurrence.asset_id);
  const [removing, setRemoving] = useState(false);
  const label = asset.data === undefined ? "Asset" : trunkAssetLabel(asset.data);
  return (
    <div className="flex h-11 shrink-0 items-center gap-2 border-t border-border/70 bg-muted/40 px-4 text-sm md:px-6" data-testid="analytics-picked">
      <span className="min-w-0 flex-1 truncate">
        <span className="text-muted-foreground">Picked </span>
        <span className="font-mono">{label}</span>
      </span>
      {working && datasetId !== undefined && asset.data !== undefined && (
        <Button variant="ghost" size="sm" data-testid="analytics-remove" onClick={() => setRemoving(true)}>
          <Trash2 data-icon="inline-start" aria-hidden="true" className="size-3.5" />
          Remove from dataset
        </Button>
      )}
      <Button variant="ghost" size="icon-sm" aria-label="Clear the picked asset" data-testid="analytics-unpick" onClick={onClear}>
        <X aria-hidden="true" className="size-3.5" />
      </Button>
      {removing && datasetId !== undefined && asset.data !== undefined && (
        <RemoveAssetDialog datasetId={datasetId} asset={asset.data} onClose={() => setRemoving(false)} onRemoved={() => onRemoved(label)} />
      )}
    </div>
  );
}

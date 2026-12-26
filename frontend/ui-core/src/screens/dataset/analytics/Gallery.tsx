/** The occurrences beside the chart, as tiles: a tile picked marks what holds it, the bar under them removes it, and the head sends all of them to correction. */

import { Trash2, X } from "lucide-react";
import { useMemo, useRef, useState, type JSX, type KeyboardEvent, type ReactNode, type RefObject } from "react";

import { Button, cn } from "@robomous/ui-core";

import { asApiError } from "../../../data/errors";
import { refusalProse } from "../../../data/refusals";
import { formatCount } from "../../../lib/format";
import { EmptyState, ErrorState, LoadingState } from "../../../patterns/AsyncStates";
import { AssetThumbnail } from "../../AssetThumbnail";
import { trunkAssetLabel } from "../../datasetAsset";
import { useProjectAsset, useSelectionOccurrences, type AnalyticsResult, type useAnalyticsQuery } from "../../analyticsQueries";
import { useSources } from "../../queries";
import { RemoveAssetDialog } from "../dialogs";
import { metricLabel } from "./analyticsWords";
import { CorrectSelection } from "./CorrectSelection";
import { FOCUS_OUTLINE, PAST_THE_RING } from "./focusOutline";
import { LeavingButton } from "./LeavingButton";
import { GALLERY_PAGE, occurrenceKey, sameOccurrence, type AnalyticsAction, type AnalyticsViewState, type GalleryOccurrence } from "./analyticsState";
import { occurrenceCaption, seenWords, sourceNames, type OccurrenceCaption, type SourceName } from "./occurrenceWords";

/** What every gallery is handed, whatever names its occurrences. */
export interface GalleryHost {
  readonly projectId: string;
  readonly datasetId: string | undefined;
  readonly working: boolean;
  readonly state: AnalyticsViewState;
  readonly dispatch: (action: AnalyticsAction) => void;
  readonly onRemoved: (label: string) => void;
  readonly onOpenBatch: ((batchId: string) => void) | undefined;
}

const NOTHING_TO_CORRECT = "Nothing measured to correct.";

/** Why what is shown cannot be sent to correction; null when it can. */
function correctionWithheld(comparing: boolean, { isPending, isPlaceholderData }: ReturnType<typeof useAnalyticsQuery>, token: string | null): string | null {
  if (comparing) return "A comparison cannot be sent to correction.";
  // Until the question asked now is answered, what is on screen is the last one's.
  if (isPending || isPlaceholderData) return "Still measuring.";
  return token === null ? NOTHING_TO_CORRECT : null;
}

/** The gallery of a measured answer, read a page at a time from its selection tokens. */
export function Gallery({
  result,
  query,
  comparing,
  onMeasureAgain,
  ...host
}: GalleryHost & {
  readonly result: AnalyticsResult | undefined;
  readonly query: ReturnType<typeof useAnalyticsQuery>;
  /** The answer is one side of a comparison, which only reads. */
  readonly comparing: boolean;
  readonly onMeasureAgain: () => void;
}): JSX.Element {
  const { projectId, state, dispatch } = host;
  const token = state.bucket?.token ?? result?.selection?.token ?? null;
  const [paging, setPaging] = useState({ token, offset: 0 });
  const offset = paging.token === token ? paging.offset : 0;
  const page = useSelectionOccurrences(token, GALLERY_PAGE, offset);
  const heading = useRef<HTMLHeadingElement>(null);
  const title = state.bucket?.label ?? (comparing ? "Everything counted, proposed" : "Everything counted");

  const total = page.data?.total ?? 0;
  const count = token === null || page.data === undefined || page.isError ? null : seenWords(page.data.assets, page.data.total);

  const withheld = correctionWithheld(comparing, query, token);
  const action = (
    <CorrectSelection
      projectId={projectId}
      datasetId={host.datasetId}
      selection={token === null || withheld !== null ? { withheld: withheld ?? NOTHING_TO_CORRECT } : { token, title, about: state.bucket?.label ?? metricLabel(state.metric) }}
      onMeasureAgain={onMeasureAgain}
      onOpenBatch={host.onOpenBatch}
    />
  );

  return (
    <GalleryFrame {...host} heading={heading} title={title} action={action} count={count} total={total} offset={offset} onPage={(next) => setPaging({ token, offset: next })}>
      <GalleryBody projectId={projectId} token={token} page={page} title={title} state={state} dispatch={dispatch} heading={heading} onMeasureAgain={onMeasureAgain} />
    </GalleryFrame>
  );
}

export function GalleryFrame({
  projectId,
  datasetId,
  working,
  state,
  dispatch,
  onRemoved,
  heading,
  title,
  action,
  count,
  total,
  offset,
  onPage,
  children,
}: Omit<GalleryHost, "onOpenBatch"> & {
  /** The gallery's name, which takes the focus of a control that leaves. */
  readonly heading: RefObject<HTMLHeadingElement | null>;
  readonly title: string;
  /** What can be done with everything the gallery holds. */
  readonly action: ReactNode;
  /** What the gallery holds, counted in words; null while that is not known. */
  readonly count: string | null;
  readonly total: number;
  readonly offset: number;
  readonly onPage: (offset: number) => void;
  readonly children: ReactNode;
}): JSX.Element {
  const body = useRef<HTMLDivElement>(null);
  return (
    <>
      <div className="flex min-h-12 shrink-0 flex-wrap items-center gap-x-2.5 gap-y-1 border-b border-border/70 px-4 py-2 md:px-6">
        <h3 ref={heading} tabIndex={-1} className={cn("min-w-0 truncate rounded-sm text-sm font-semibold tracking-tight", FOCUS_OUTLINE)} data-testid="gallery-title">
          {title}
        </h3>
        {count !== null && (
          <span className="shrink-0 text-xs text-muted-foreground tabular-nums" data-testid="gallery-count">
            {count}
          </span>
        )}
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {action}
          <GalleryPager offset={offset} total={total} onPage={onPage} />
        </div>
      </div>
      <div ref={body} className="min-h-0 flex-1 overflow-y-auto p-4 md:p-6">
        {children}
      </div>
      {state.picked !== null && (
        <Picked
          projectId={projectId}
          datasetId={datasetId}
          working={working}
          occurrence={state.picked}
          heading={heading}
          tile={() => body.current?.querySelector<HTMLElement>('[role="option"][tabindex="0"]') ?? null}
          onClear={() => dispatch({ type: "pick", occurrence: null })}
          onRemoved={onRemoved}
        />
      )}
    </>
  );
}

function GalleryPager({ offset, total, onPage }: { readonly offset: number; readonly total: number; readonly onPage: (offset: number) => void }): JSX.Element | null {
  if (total <= GALLERY_PAGE) return null;
  return (
    <div className="flex shrink-0 items-center gap-2">
      <span className="text-xs text-muted-foreground tabular-nums">
        {offset + 1}&ndash;{Math.min(offset + GALLERY_PAGE, total)} of {formatCount(total)}
      </span>
      <Button variant="outline" size="sm" className="aria-disabled:opacity-50" aria-disabled={offset === 0 || undefined} onClick={() => offset > 0 && onPage(Math.max(0, offset - GALLERY_PAGE))}>
        Previous
      </Button>
      <Button variant="outline" size="sm" className="aria-disabled:opacity-50" aria-disabled={offset + GALLERY_PAGE >= total || undefined} onClick={() => offset + GALLERY_PAGE < total && onPage(offset + GALLERY_PAGE)}>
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
  heading,
  onMeasureAgain,
}: {
  readonly projectId: string;
  readonly token: string | null;
  readonly page: ReturnType<typeof useSelectionOccurrences>;
  readonly title: string;
  readonly state: AnalyticsViewState;
  readonly dispatch: (action: AnalyticsAction) => void;
  readonly heading: RefObject<HTMLHeadingElement | null>;
  readonly onMeasureAgain: () => void;
}): JSX.Element {
  if (token === null) {
    return <EmptyState size="inline" art="dataset" data-testid="gallery-none" title="Nothing to show yet." description="Once this measures something, what it counted appears here." />;
  }
  if (page.isError && asApiError(page.error).code === "ANALYTICS_SELECTION_STALE") {
    return (
      <div className="flex flex-col items-start gap-2 text-sm" data-testid="gallery-stale">
        <p className="text-pretty">{refusalProse(page.error)}</p>
        <LeavingButton variant="outline" size="sm" fallback={() => heading.current} onClick={onMeasureAgain} data-testid="gallery-measure-again">
          Measure again
        </LeavingButton>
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

/** The project's source names, read once however many tiles ask; undefined while they are on their way. */
function useGallerySourceNames(projectId: string, wanted: boolean): ReadonlyMap<string, SourceName> | undefined {
  const { data, isError } = useSources(projectId, wanted);
  return useMemo(() => (data === undefined && !isError ? undefined : sourceNames(data?.items ?? [])), [data, isError]);
}

/** The one tile that takes Tab: the picked one while it is shown here, else the first. */
function tabStopAt(items: readonly GalleryOccurrence[], picked: GalleryOccurrence | null): number {
  const at = picked === null ? -1 : items.findIndex((one) => sameOccurrence(one, picked));
  return at >= 0 ? at : 0;
}

export function GalleryGrid({
  projectId,
  items,
  title,
  busy,
  state,
  dispatch,
}: {
  readonly projectId: string;
  readonly items: readonly GalleryOccurrence[];
  readonly title: string;
  readonly busy: boolean;
  readonly state: AnalyticsViewState;
  readonly dispatch: (action: AnalyticsAction) => void;
}): JSX.Element {
  const grid = useRef<HTMLDivElement>(null);
  const names = useGallerySourceNames(projectId, items.some((one) => one.source_id != null));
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
          names={names}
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
  names,
  picked,
  tabbable,
  onPick,
  onKeyDown,
}: {
  readonly projectId: string;
  readonly occurrence: GalleryOccurrence;
  readonly names: ReadonlyMap<string, SourceName> | undefined;
  readonly picked: boolean;
  readonly tabbable: boolean;
  readonly onPick: () => void;
  readonly onKeyDown: (event: KeyboardEvent<HTMLDivElement>) => void;
}): JSX.Element {
  const asset = useProjectAsset(projectId, occurrence.asset_id);
  const caption = occurrenceCaption(occurrence, asset.data, names);
  return (
    <div
      role="option"
      aria-selected={picked}
      aria-label={caption.full}
      title={caption.full}
      tabIndex={tabbable ? 0 : -1}
      data-testid={`gallery-${occurrenceKey(occurrence)}`}
      onClick={onPick}
      onKeyDown={onKeyDown}
      className={cn(
        "vs-image-outline relative block aspect-[4/3] w-full cursor-pointer overflow-hidden rounded-md bg-stage transition-transform duration-100 ease-out active:scale-[0.98] motion-reduce:transition-none",
        FOCUS_OUTLINE,
        picked && ["ring-2 ring-foreground ring-offset-2 ring-offset-background", PAST_THE_RING],
      )}
    >
      {asset.data !== undefined && <AssetThumbnail projectId={projectId} assetId={occurrence.asset_id} thumbnailHash={asset.data.thumbnail_hash} alt="" className="size-full object-cover" />}
      <TileCaption caption={caption} />
    </div>
  );
}

/** A name too long for a tile is cut in the middle: recordings of one session often differ only at the end. */
const NAME_END = 10;

function TileCaption({ caption: { source, frame } }: { readonly caption: OccurrenceCaption }): JSX.Element {
  const cut = source === null || source.name.length <= NAME_END ? undefined : -NAME_END;
  return (
    <span
      className={cn(
        "dark pointer-events-none absolute inset-x-0 bottom-0 flex flex-col justify-end gap-1 bg-linear-to-t from-background/80 to-transparent px-2 pb-1.5 font-mono text-[11px] leading-none text-foreground/80 tabular-nums [text-shadow:0_1px_2px_var(--background)]",
        source === null ? "h-2/5 via-background/35" : "h-3/5 via-background/55",
      )}
    >
      {source !== null && (
        <span className="flex leading-tight whitespace-pre">
          <span className="truncate">{source.name.slice(0, cut)}</span>
          <span className="shrink-0">
            {cut !== undefined && source.name.slice(cut)}
            {source.mark !== null && ` ${source.mark}`}
          </span>
        </span>
      )}
      <span className="truncate">{frame}</span>
    </span>
  );
}

function Picked({
  projectId,
  datasetId,
  working,
  occurrence,
  heading,
  tile,
  onClear,
  onRemoved,
}: {
  readonly projectId: string;
  readonly datasetId: string | undefined;
  readonly working: boolean;
  readonly occurrence: GalleryOccurrence;
  readonly heading: RefObject<HTMLHeadingElement | null>;
  /** The gallery tile Tab reaches, if any is shown. */
  readonly tile: () => HTMLElement | null;
  readonly onClear: () => void;
  readonly onRemoved: (label: string) => void;
}): JSX.Element {
  const asset = useProjectAsset(projectId, occurrence.asset_id);
  const [removing, setRemoving] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  const names = useGallerySourceNames(projectId, occurrence.source_id != null);
  const label = asset.data === undefined ? "Asset" : trunkAssetLabel(asset.data);
  const caption = occurrenceCaption(occurrence, asset.data, names).full;
  return (
    <div className="flex h-11 shrink-0 items-center gap-2 border-t border-border/70 bg-muted/40 px-4 text-sm md:px-6" data-testid="analytics-picked">
      <span className="min-w-0 flex-1 truncate">
        <span className="text-muted-foreground">Picked </span>
        <span className="font-mono" title={caption}>{caption}</span>
      </span>
      {working && datasetId !== undefined && asset.data !== undefined && (
        <Button ref={opener} variant="ghost" size="sm" data-testid="analytics-remove" onClick={() => setRemoving(true)}>
          <Trash2 data-icon="inline-start" aria-hidden="true" className="size-3.5" />
          Remove from dataset
        </Button>
      )}
      <LeavingButton variant="ghost" size="icon-sm" aria-label="Clear the picked asset" data-testid="analytics-unpick" fallback={() => tile() ?? heading.current} onClick={onClear}>
        <X aria-hidden="true" className="size-3.5" />
      </LeavingButton>
      {removing && datasetId !== undefined && asset.data !== undefined && (
        <RemoveAssetDialog datasetId={datasetId} asset={asset.data} returnFocus={() => opener.current ?? heading.current} onClose={() => setRemoving(false)} onRemoved={() => onRemoved(label)} />
      )}
    </div>
  );
}

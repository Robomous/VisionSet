/**
 * The job's review: every frame at once, the ones still waiting on a decision
 * first, and the job finished from here.
 *
 * It replaced the island's Skip and Next. Walking a job is navigation now — a
 * frame with labels is settled by the kernel as the labels are written
 * (`progress_after_annotating`) — so what is left at the end is a short list of
 * frames somebody has to decide about, and deciding them one at a time on the way
 * through was the slow part. Here they are side by side.
 *
 * **Every move is the wire's.** A tile offers Confirm, Exclude or Include again
 * only where the frame declares `confirm`, `skip` or `restore` — and the review
 * pass's own three, Submit for review, Accept and Return to annotator, where it
 * declares `submit_for_review`, `accept` or `return_to_annotator` (they left the
 * editor's bar, so a reviewer settles frames here, beside each other); where the kernel
 * names a refusal for one (`withheld_actions`), the control is drawn disabled with
 * that sentence, and otherwise it is absent. Nothing here reads a progress and
 * decides a move is legal — `ui-capabilities`. There is no "No objects": recording
 * a reviewed empty frame has no declared action, and the editor offers none
 * (`docs/content/annotations.md`), so an empty frame is excluded or labelled.
 *
 * **A tile shows the labels it asks about**: drawn over the whole picture, with
 * their count and the lowest model score in words. They are fetched only while
 * the tile is near the visible part of the list, and what is not drawn — a tag, a
 * mask, a read that failed — is said, so an empty picture never passes for a frame
 * without labels.
 *
 * Each move saves the open frame first (`saveThen`, the page's `attempt`), like
 * every other way off it, and its refusal is said here, above the frames, where
 * the press was.
 */
import {
  Button,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
  Tooltip,
  TooltipContent,
  TooltipTrigger,
  cn,
} from "@robomous/ui-core";
import { Ban, CheckCheck, CircleCheck, CornerUpLeft, Send, Undo2 } from "lucide-react";
import { useRef, useState, type JSX, type ReactNode, type RefObject } from "react";

import { confidencePercent } from "@visionset/annotator/react";

import { ASSET_ACTION, declares, withheldCode, type AssetAction } from "../data/capabilities";
import { REFUSAL_PROSE, refusalProse } from "../data/refusals";
import { useNear } from "../lib/useIntersection";
import type { LabelClass } from "../palette";
import { undrawnCount } from "../patterns/drawnAnnotations";
import { AnnotationLayer } from "../patterns/StaticAnnotationOverlay";
import { AssetThumbnail } from "../screens/AssetThumbnail";
import { progressDotClass, progressLabel } from "../screens/batchState";
import type { BatchAsset } from "../screens/queries";
import { useAssetAnnotations, useSetAssetProgress, type WireAnnotation } from "./jobQueries";
import { Withheld } from "./Withheld";

/** Where a tile's moves take a frame: each is the edge its declared action rides. */
type TileProgress = "annotated" | "skipped" | "unannotated" | "review_pending" | "accepted";

type Filter = "attention" | "review_pending" | "pre_labeled" | "unannotated" | "skipped" | "all";

/** What still blocks `complete`: the three states `outstandingWork` counts. */
const OUTSTANDING: ReadonlySet<string> = new Set(["unannotated", "pre_labeled", "review_pending"]);

const FILTERS: readonly { readonly id: Filter; readonly label: string; readonly test: (progress: string) => boolean }[] = [
  { id: "attention", label: "Needs a decision", test: (p) => OUTSTANDING.has(p) },
  { id: "review_pending", label: "In review", test: (p) => p === "review_pending" },
  { id: "pre_labeled", label: "Pre-labeled", test: (p) => p === "pre_labeled" },
  { id: "unannotated", label: "Not labeled", test: (p) => p === "unannotated" },
  { id: "skipped", label: "Excluded", test: (p) => p === "skipped" },
  { id: "all", label: "All", test: () => true },
];

export interface JobReviewProps {
  readonly open: boolean;
  readonly onOpenChange: (open: boolean) => void;
  readonly jobId: string;
  readonly projectId: string;
  readonly assets: readonly BatchAsset[];
  /** The classes of the schema the batch is pinned to, for the labels' colours. */
  readonly classes: readonly LabelClass[];
  readonly currentIndex: number;
  readonly noun: string;
  readonly nouns: string;
  readonly Noun: string;
  /** Open a frame, through the page's save-first path. */
  readonly onPick: (index: number) => void;
  /** Run a move after the open frame's work is saved — the page's `attempt`. */
  readonly saveThen: (then: () => void) => void;
  readonly finish: {
    /** Why it cannot be pressed, or `null` when it can (or the job is finished). */
    readonly withheld: string | null;
    readonly finished: boolean;
    readonly pending: boolean;
    readonly onFinish: () => void;
  };
  readonly onReturnFocus?: () => void;
}

export function JobReview({
  open,
  onOpenChange,
  jobId,
  projectId,
  assets,
  classes,
  currentIndex,
  noun,
  nouns,
  Noun,
  onPick,
  saveThen,
  finish,
  onReturnFocus,
}: JobReviewProps): JSX.Element {
  const [filter, setFilter] = useState<Filter>("attention");
  const move = useSetAssetProgress(jobId);
  const list = useRef<HTMLDivElement>(null);
  const outstanding = assets.filter((asset) => OUTSTANDING.has(asset.progress ?? "unannotated")).length;
  const active = FILTERS.find((one) => one.id === filter)!;
  const shown = assets.map((asset, index) => ({ asset, index })).filter(({ asset }) => active.test(asset.progress ?? "unannotated"));

  const press = (asset: BatchAsset, progress: TileProgress) =>
    saveThen(() => move.mutate({ assetId: asset.id, progress }));

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) setFilter("attention");
        onOpenChange(next);
      }}
    >
      <DialogContent
        data-testid="job-review"
        className="flex max-h-[min(52rem,calc(100dvh-4rem))] flex-col gap-0 p-0 sm:max-w-5xl"
        // The filters take the focus, not Finish job: a withheld button would
        // open its reason on arrival, before anybody asked.
        onOpenAutoFocus={(event) => {
          event.preventDefault();
          (event.currentTarget as HTMLElement | null)?.querySelector<HTMLElement>('[data-testid="review-filters"] button')?.focus();
        }}
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          onReturnFocus?.();
        }}
      >
        <ReviewHead outstanding={outstanding} noun={noun} nouns={nouns} finish={finish} />
        <ReviewFilters assets={assets} filter={filter} onFilter={setFilter} />

        {move.isError && (
          <p role="alert" className="shrink-0 border-b border-border bg-warning/5 px-5 py-2 text-xs text-warning" data-testid="review-refusal">
            {refusalProse(move.error)}
          </p>
        )}

        <div ref={list} className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
          {shown.length === 0 ? (
            <div className="grid place-items-center py-16 text-center" data-testid="review-empty">
              <CircleCheck className="size-6 text-success" aria-hidden="true" />
              <p className="mt-2 text-sm font-medium">{filter === "attention" ? `Every ${noun} is settled` : `No ${nouns} here`}</p>
              <p className="mt-1 text-xs text-muted-foreground">{filter === "attention" ? "Nothing is waiting on a decision." : "Try another filter."}</p>
            </div>
          ) : (
            <div className="grid grid-cols-[repeat(auto-fill,minmax(16rem,1fr))] gap-3" data-testid="review-grid">
              {shown.map(({ asset, index }) => (
                <ReviewTile
                  key={asset.id}
                  jobId={jobId}
                  projectId={projectId}
                  classes={classes}
                  list={list}
                  asset={asset}
                  position={index + 1}
                  Noun={Noun}
                  current={index === currentIndex}
                  pending={move.isPending}
                  onOpen={() => onPick(index)}
                  onMove={(progress) => press(asset, progress)}
                />
              ))}
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}

/** The review's head: what is left in a sentence, and Finish job with its reason. */
function ReviewHead({
  outstanding,
  noun,
  nouns,
  finish,
}: {
  readonly outstanding: number;
  readonly noun: string;
  readonly nouns: string;
  readonly finish: JobReviewProps["finish"];
}): JSX.Element {
  const withheld = finish.withheld !== null && !finish.finished;
  return (
    // `pr-14` keeps Finish job clear of the dialog's own close button.
    <div className="flex shrink-0 items-start gap-4 border-b border-border pt-5 pr-14 pb-4 pl-5">
      <div className="min-w-0 flex-1">
        <DialogTitle>Review job</DialogTitle>
        <DialogDescription className="mt-1 text-pretty">
          {outstanding === 0
            ? `Every ${noun} is settled. Finish the job to send it on.`
            : `${outstanding} ${outstanding === 1 ? `${noun} needs` : `${nouns} need`} a decision before the job can finish. Excluded ${nouns} stay in the batch and out of the dataset.`}
        </DialogDescription>
      </div>
      {/* The reason a withheld Finish job cannot be pressed is its tooltip, and
          the press is refused in the handler (`aria-disabled`). */}
      <Withheld reason={finish.finished ? null : finish.withheld} side="bottom" contentTestId="finish-withheld">
        <Button
          className={cn("shrink-0 gap-2", withheld && "cursor-not-allowed opacity-40")}
          data-testid="finish-job"
          data-withheld={finish.withheld === null ? "false" : "true"}
          aria-disabled={withheld || undefined}
          disabled={finish.finished || finish.pending}
          onClick={() => {
            if (finish.withheld === null && !finish.pending) finish.onFinish();
          }}
        >
          <CheckCheck className="size-4" aria-hidden="true" />
          {finish.finished ? "Finished" : "Finish job"}
        </Button>
      </Withheld>
    </div>
  );
}

/** Which frames the grid shows, each filter with its count. */
function ReviewFilters({
  assets,
  filter,
  onFilter,
}: {
  readonly assets: readonly BatchAsset[];
  readonly filter: Filter;
  readonly onFilter: (filter: Filter) => void;
}): JSX.Element {
  return (
    <div className="flex shrink-0 flex-wrap items-center gap-1 border-b border-border px-4 py-2" role="group" aria-label="Show" data-testid="review-filters">
      {FILTERS.map((one) => {
        const count = assets.filter((asset) => one.test(asset.progress ?? "unannotated")).length;
        const on = one.id === filter;
        return (
          <button
            key={one.id}
            type="button"
            aria-pressed={on}
            data-testid={`review-filter-${one.id}`}
            onClick={() => onFilter(one.id)}
            className={cn(
              "flex h-7 items-center gap-1.5 rounded-md px-2.5 text-xs outline-none focus-visible:ring-2 focus-visible:ring-ring",
              on ? "bg-muted font-medium text-foreground" : "text-muted-foreground hover:text-foreground",
            )}
          >
            {one.label}
            <span className="tabular-nums text-muted-foreground">{count}</span>
          </button>
        );
      })}
    </div>
  );
}

/** How wide a tile's 4:3 picture box is drawn, near enough for the outlines' weight. */
const TILE_WIDTH = 280;
const TILE_ASPECT = 4 / 3;

interface PictureSize {
  readonly width: number;
  readonly height: number;
}

const sizeOf = ({ width, height }: BatchAsset): PictureSize | null => (width && height ? { width, height } : null);

interface TileLabels {
  /** The labels to draw, or undefined while there are none to show. */
  readonly read: readonly WireAnnotation[] | undefined;
  readonly failed: boolean;
  readonly loading: boolean;
}

/**
 * The labels of one tile's frame, read only while the tile is near: a settled
 * frame invalidates every read of the job, and only the tiles in view should
 * answer that with a request.
 */
function useTileLabels(jobId: string, asset: BatchAsset, near: boolean): TileLabels {
  const labels = asset.annotation_count ?? 0;
  const drawable = labels > 0 && sizeOf(asset) !== null;
  const { data, isError, isFetching } = useAssetAnnotations(jobId, asset.id, drawable && near);
  if (!drawable) return { read: undefined, failed: false, loading: false };
  return {
    read: isError ? undefined : data,
    failed: isError,
    loading: data === undefined || (isFetching && data.length !== labels),
  };
}

/** The whole frame with its labels over it. */
function TilePicture({
  projectId,
  asset,
  classes,
  read,
}: {
  readonly projectId: string;
  readonly asset: BatchAsset;
  readonly classes: readonly LabelClass[];
  readonly read: readonly WireAnnotation[] | undefined;
}): JSX.Element {
  const size = sizeOf(asset);
  const picture = <AssetThumbnail projectId={projectId} assetId={asset.id} thumbnailHash={asset.thumbnail_hash} alt="" className="size-full object-contain" />;
  if (size === null) return picture;
  const aspect = size.width / size.height;
  // The box is the picture's own shape, so the labels land on it exactly.
  return (
    <span className={cn("absolute inset-0 m-auto block", aspect >= TILE_ASPECT ? "w-full" : "h-full")} style={{ aspectRatio: `${size.width} / ${size.height}` }}>
      {picture}
      {read !== undefined && (
        <AnnotationLayer {...size} annotations={read} classes={classes} drawnWidth={TILE_WIDTH * Math.min(1, aspect / TILE_ASPECT)} />
      )}
    </span>
  );
}

/** One frame: its picture with its labels, its state in words, and the moves the wire offers on it. */
function ReviewTile({
  jobId,
  projectId,
  classes,
  list,
  asset,
  position,
  Noun,
  current,
  pending,
  onOpen,
  onMove,
}: {
  readonly jobId: string;
  readonly projectId: string;
  readonly classes: readonly LabelClass[];
  /** The scrolling list the tile is in. */
  readonly list: RefObject<HTMLElement | null>;
  readonly asset: BatchAsset;
  readonly position: number;
  readonly Noun: string;
  readonly current: boolean;
  readonly pending: boolean;
  readonly onOpen: () => void;
  readonly onMove: (progress: TileProgress) => void;
}): JSX.Element {
  const word = progressLabel(asset.progress);
  const labels = asset.annotation_count ?? 0;
  const tile = useRef<HTMLDivElement>(null);
  const near = useNear(tile, list, "200px 0px");
  const { read, failed, loading } = useTileLabels(jobId, asset, near);
  return (
    <div ref={tile} className="flex flex-col gap-2 rounded-xl border border-border p-1.5" data-testid={`review-${asset.id}`} data-progress={asset.progress ?? "unannotated"}>
      <button
        type="button"
        onClick={onOpen}
        aria-label={`Open ${Noun.toLowerCase()} ${position}, ${word}`}
        {...(current ? { "aria-current": "true" } : {})}
        className="relative aspect-[4/3] overflow-hidden rounded-md bg-stage outline-none after:pointer-events-none after:absolute after:inset-0 after:rounded-md after:outline after:outline-1 after:-outline-offset-1 after:outline-black/10 dark:after:outline-white/10 focus-visible:ring-2 focus-visible:ring-ring"
      >
        <TilePicture projectId={projectId} asset={asset} classes={classes} read={read} />
        {current && <span className="absolute top-1.5 left-1.5 rounded-sm bg-background/90 px-1.5 py-0.5 text-[11px] font-medium">On screen</span>}
      </button>
      <div className="flex items-center justify-between gap-2 px-1 text-xs">
        <span className="font-medium tabular-nums">{position}</span>
        <span className="flex min-w-0 items-center gap-1.5 text-muted-foreground">
          <span aria-hidden="true" className={cn("inline-block size-2 shrink-0 rounded-full border-[1.5px]", progressDotClass(asset.progress))} />
          <span className="truncate">{word}</span>
          <span aria-hidden="true">·</span>
          <span className="shrink-0 tabular-nums">{labels === 1 ? "1 label" : `${labels} labels`}</span>
        </span>
      </div>
      {labels > 0 && (
        <LabelFacts
          asset={asset}
          failed={failed}
          loading={loading}
          drawn={read === undefined ? 0 : read.length - undrawnCount(read)}
        />
      )}
      {/* Wraps rather than clips: a frame in review can offer two moves and a withheld third. */}
      <div className="flex min-w-0 flex-wrap items-center gap-1 px-0.5 pb-0.5">
        <TileMove asset={asset} action={ASSET_ACTION.confirm} pending={pending} onPress={() => onMove("annotated")}>
          <CheckCheck className="size-3.5" aria-hidden="true" /> Confirm labels
        </TileMove>
        <TileMove asset={asset} action={ASSET_ACTION.skip} pending={pending} onPress={() => onMove("skipped")} quiet>
          <Ban className="size-3.5 -scale-x-100" aria-hidden="true" /> Exclude
        </TileMove>
        <TileMove asset={asset} action={ASSET_ACTION.restore} pending={pending} onPress={() => onMove("unannotated")} quiet>
          <Undo2 className="size-3.5" aria-hidden="true" /> Include again
        </TileMove>
        <TileMove asset={asset} action={ASSET_ACTION.submitForReview} pending={pending} onPress={() => onMove("review_pending")}>
          <Send className="size-3.5" aria-hidden="true" /> Submit for review
        </TileMove>
        <TileMove asset={asset} action={ASSET_ACTION.accept} pending={pending} onPress={() => onMove("accepted")}>
          <CircleCheck className="size-3.5" aria-hidden="true" /> Accept
        </TileMove>
        <TileMove asset={asset} action={ASSET_ACTION.returnToAnnotator} pending={pending} onPress={() => onMove("annotated")} quiet>
          <CornerUpLeft className="size-3.5" aria-hidden="true" /> Return to annotator
        </TileMove>
        <button type="button" onClick={onOpen} className="ml-auto flex h-6 shrink-0 items-center rounded-sm px-1.5 text-xs font-medium text-muted-foreground transition-transform duration-100 ease-out hover:bg-muted hover:text-foreground active:scale-[0.96] motion-reduce:transition-none">
          Open
        </button>
      </div>
    </div>
  );
}

/** What to know before confirming that the picture cannot say. Its line is always there, so nothing moves as labels arrive. */
function LabelFacts({
  asset,
  failed,
  loading,
  drawn,
}: {
  readonly asset: BatchAsset;
  readonly failed: boolean;
  readonly loading: boolean;
  readonly drawn: number;
}): JSX.Element {
  const undrawn = (asset.annotation_count ?? 0) - drawn;
  const facts = [
    asset.min_confidence === null ? null : `lowest ${confidencePercent(asset.min_confidence)}`,
    asset.unscored_model_count > 0 ? `${asset.unscored_model_count} unscored` : null,
    failed || !loading ? null : "loading labels…",
    failed || loading || undrawn <= 0 ? null : `${undrawn} not drawn, open to check`,
  ].filter((fact) => fact !== null);
  return (
    <p className="min-h-4 px-1 text-xs text-pretty text-muted-foreground tabular-nums" data-testid="review-label-facts">
      {facts.join(" · ")}
      {failed && <span className="block text-warning">Labels could not be loaded, open to check</span>}
    </p>
  );
}

/**
 * A move on one frame: live where the frame declares it, disabled with the
 * kernel's sentence where it names a refusal, absent otherwise.
 */
function TileMove({
  asset,
  action,
  pending,
  onPress,
  quiet = false,
  children,
}: {
  readonly asset: BatchAsset;
  readonly action: AssetAction;
  readonly pending: boolean;
  readonly onPress: () => void;
  readonly quiet?: boolean;
  readonly children: ReactNode;
}): JSX.Element | null {
  const live = declares(asset, action);
  const code = live ? null : withheldCode(asset, action);
  if (!live && code === null) return null;
  const button = (
    <button
      type="button"
      aria-disabled={!live || undefined}
      disabled={pending}
      onClick={() => {
        if (live) onPress();
      }}
      className={cn(
        "flex h-6 shrink-0 items-center gap-1 whitespace-nowrap rounded-sm px-1.5 text-xs font-medium outline-none transition-transform duration-100 ease-out focus-visible:ring-2 focus-visible:ring-ring active:scale-[0.96] disabled:opacity-50 motion-reduce:transition-none",
        quiet ? "text-muted-foreground hover:bg-muted hover:text-foreground" : "border border-border hover:bg-muted",
        !live && "cursor-not-allowed opacity-40",
      )}
      data-testid={`review-${action}`}
    >
      {children}
    </button>
  );
  if (live) return button;
  return (
    <Tooltip>
      <TooltipTrigger asChild>{button}</TooltipTrigger>
      <TooltipContent side="top">{REFUSAL_PROSE[code!] ?? code}</TooltipContent>
    </Tooltip>
  );
}

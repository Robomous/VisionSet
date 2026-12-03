/**
 * The frame on screen, said in full on request: an ⓘ on the stage's corner that
 * grows, in place, into a card.
 *
 * It replaced the status chip that sat there — *Frame 1 · hash · annotated · 1
 * from the model* — which said four things all the time and nothing more when
 * asked. Collapsed it is only the ⓘ. Open, the same surface grows down and to
 * the right from the same corner; the chip's first line, *Frame 1 of 24 ·
 * Annotated*, appears beside the icon where the chip was, and the rest unrolls
 * beneath it: the hash (copyable), the labels and how many a model wrote, the
 * picture's or the scan's facts, where it came from, and the class contract the
 * batch is judged against — which left the header with this card.
 *
 * ## Nothing moves for it
 *
 * The stage reserves 32px either way: the card is an absolutely positioned
 * surface over a fixed placeholder, so opening it shifts no notice, no picture
 * and no control. Its body is laid out at its final width, so text never
 * reflows while it opens.
 *
 * ## Motion
 *
 * Width, the body's grid row (0fr → 1fr) and the radius transition on that one
 * out-of-flow surface, 200 ms on the strong ease-out, 100 ms back — transitions,
 * not keyframes, so a second press mid-way turns it around where it is. The
 * words fade in once the shape has begun to open. Under reduced motion the shape
 * does not move; the words fade and that is all.
 *
 * ## Keyboard
 *
 * A WAI-ARIA disclosure: the trigger carries `aria-expanded` and `aria-controls`,
 * and the card follows it in the DOM, so Tab from the trigger reaches the copy
 * button. Opening does not take focus — a card that only informs must not take
 * the keyboard from the canvas. `I` toggles it (the page's `TOGGLE_INFO`);
 * Escape and a press outside close it, and focus inside it returns to the
 * trigger first, since the card leaves the tab order once shut.
 *
 * The source's name and the active schema version are read only while it is
 * open: a frame walked past with the card shut asks for neither.
 */
import { Button, Kbd, Tooltip, TooltipContent, TooltipTrigger, cn } from "@robomous/ui-core";
import { Check, Copy, Info, Sparkles } from "lucide-react";
import { useEffect, useId, useRef, useState, type JSX, type ReactNode, type RefObject } from "react";

import { formatCount } from "../lib/format";
import { PROGRESS_LABEL, progressDotClass, progressTone } from "../screens/batchState";
import { useActiveSchema, useSources, type Asset, type AssetProgress } from "../screens/queries";

export interface FrameInfoProps {
  readonly projectId: string;
  /**
   * The frame as the page holds it. A job's asset listing carries fewer facts
   * than the asset itself, so the rest are optional and the card says only
   * what it has.
   */
  readonly asset: Pick<Asset, "content_hash" | "modality" | "width" | "height" | "point_cloud" | "source_id"> & {
    readonly progress?: string | null;
  } & Partial<Pick<Asset, "format" | "frame_index" | "frame_timestamp" | "ingested_at">>;
  /** One-based position in the job, and the job's size. */
  readonly position: number;
  readonly count: number;
  /** `Frame` or `Scan`. */
  readonly Noun: string;
  /** The labels on the frame now, and how many of them a model wrote. */
  readonly labels: number;
  readonly fromModel: number;
  /** The schema version the batch is pinned to; null while it is unknown. */
  readonly pinned: number | null;
  readonly open: boolean;
  readonly onOpenChange: (open: boolean) => void;
}

interface Fact {
  readonly label: string;
  readonly value: string;
  readonly mono?: boolean;
  readonly hint?: string;
}

const ADDED = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });

function clock(seconds: number): string {
  const whole = Math.floor(seconds);
  const tenths = Math.round((seconds - whole) * 10) % 10;
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}.${tenths}`;
}

/** The picture's facts, or the scan's — only the ones the wire has. */
function factsOf(asset: FrameInfoProps["asset"], source: string | null): Fact[] {
  const facts: Fact[] = [];
  if (asset.modality === "point_cloud" && asset.point_cloud !== null) {
    facts.push({ label: "Points", value: formatCount(asset.point_cloud.point_count) });
    facts.push({ label: "Format", value: asset.point_cloud.format.toUpperCase() });
    facts.push({ label: "Fields", value: asset.point_cloud.fields.join(" "), mono: true });
  } else if (asset.width !== null && asset.height !== null) {
    facts.push({ label: "Size", value: `${asset.width} × ${asset.height}`, hint: `${((asset.width * asset.height) / 1_000_000).toFixed(1)} MP` });
    if (asset.format != null) facts.push({ label: "Format", value: asset.format.toUpperCase() });
  }
  if (source !== null) facts.push({ label: "Source", value: source, mono: true });
  if (asset.frame_timestamp != null && asset.frame_index != null) {
    facts.push({ label: "In video", value: clock(asset.frame_timestamp), hint: `frame ${formatCount(asset.frame_index)}` });
  }
  if (asset.ingested_at != null) facts.push({ label: "Added", value: ADDED.format(new Date(asset.ingested_at)) });
  return facts;
}

/** *4 labels*, *No labels yet* — or *No labels* on a frame set aside. */
function labelWordOf(progress: AssetProgress, labels: number): string {
  if (progress === "skipped") return "No labels";
  if (labels === 0) return "No labels yet";
  return `${formatCount(labels)} ${labels === 1 ? "label" : "labels"}`;
}

/** Where the frame came from, and the project's active version — read only while the card is open. */
function useOpenFacts(projectId: string, sourceId: string | null, pinned: number | null, open: boolean): { readonly source: string | null; readonly active: number | null } {
  const sources = useSources(projectId, open && sourceId !== null);
  const active = useActiveSchema(projectId, open && pinned !== null);
  const source = sourceId === null ? null : (sources.data?.items.find((one) => one.id === sourceId)?.name ?? null);
  return { source, active: active.data?.version ?? null };
}

/**
 * Escape closes it wherever the focus is, before the canvas hears it as a cancel;
 * a press outside closes it and leaves the focus where the press put it. Focus
 * inside the card goes back to the trigger first, since the card leaves the tab
 * order once shut.
 */
function useDismiss(open: boolean, root: RefObject<HTMLDivElement | null>, trigger: RefObject<HTMLButtonElement | null>, onOpenChange: (open: boolean) => void): () => void {
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (event: KeyboardEvent): void => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      event.stopPropagation();
      if (root.current?.contains(document.activeElement) === true) trigger.current?.focus({ preventScroll: true });
      onOpenChange(false);
    };
    const onPress = (event: PointerEvent): void => {
      if (root.current?.contains(event.target as Node) !== true) onOpenChange(false);
    };
    window.addEventListener("keydown", onKey, true);
    document.addEventListener("pointerdown", onPress);
    return () => {
      window.removeEventListener("keydown", onKey, true);
      document.removeEventListener("pointerdown", onPress);
    };
  }, [open, root, trigger, onOpenChange]);
  return () => {
    if (root.current?.contains(document.activeElement) === true) trigger.current?.focus({ preventScroll: true });
    onOpenChange(false);
  };
}

export function FrameInfo({ projectId, asset, position, count, Noun, labels, fromModel, pinned, open, onOpenChange }: FrameInfoProps): JSX.Element {
  const id = useId();
  const cardId = `${id}-card`;
  const root = useRef<HTMLDivElement | null>(null);
  const trigger = useRef<HTMLButtonElement | null>(null);
  const progress = (asset.progress ?? "unannotated") as AssetProgress;
  const title = `${Noun} ${position} of ${count}`;
  const { source, active } = useOpenFacts(projectId, asset.source_id, pinned, open);
  const close = useDismiss(open, root, trigger, onOpenChange);

  return (
    // The stage keeps a 32px corner either way; the card is laid over it.
    <div ref={root} className="pointer-events-auto relative size-8" data-stage-ui data-testid="frame-info">
      <div
        data-open={open}
        className={cn(
          "absolute top-0 left-0 z-20 grid w-8 grid-rows-[2rem_0fr] rounded-[10px] bg-background text-xs text-popover-foreground vs-stage-chip",
          "transition-[width,grid-template-rows,border-radius,background-color] duration-100 ease-[cubic-bezier(0.23,1,0.32,1)]",
          "data-[open=true]:w-75 data-[open=true]:grid-rows-[2rem_1fr] data-[open=true]:rounded-xl data-[open=true]:bg-popover data-[open=true]:duration-200",
          "motion-reduce:transition-none",
        )}
      >
        <div className="flex h-8 min-w-0 items-center">
          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                ref={trigger}
                type="button"
                variant="ghost"
                size="icon"
                aria-label={`${Noun} information`}
                aria-expanded={open}
                aria-controls={cardId}
                aria-keyshortcuts="I"
                data-testid="frame-info-trigger"
                onClick={() => (open ? close() : onOpenChange(true))}
                className="size-8 shrink-0 rounded-[10px] text-muted-foreground transition-[color,scale] duration-100 ease-out hover:text-foreground active:scale-[0.97] aria-expanded:bg-transparent aria-expanded:text-foreground motion-reduce:transition-none dark:aria-expanded:bg-transparent"
              >
                <Info className="size-4" aria-hidden="true" strokeWidth={1.75} />
              </Button>
            </TooltipTrigger>
            {!open && (
              <TooltipContent side="right" sideOffset={6}>
                {Noun} information <Kbd className="ml-1">I</Kbd>
              </TooltipContent>
            )}
          </Tooltip>
          <p
            inert={!open}
            data-open={open}
            className="flex min-w-0 flex-1 items-center gap-2 overflow-hidden pr-3 pl-0.5 whitespace-nowrap transition-opacity duration-100 data-[open=false]:opacity-0 data-[open=true]:delay-75 data-[open=true]:duration-150"
          >
            <span className="text-sm font-medium tabular-nums">{title}</span>
            <span aria-hidden="true" className="text-muted-foreground">
              ·
            </span>
            {/* The dot and **its word** — a state is never colour alone. */}
            <span className="flex items-center gap-1.5 font-medium" data-testid="asset-progress" data-progress={progress} data-tone={progressTone(progress)}>
              <span aria-hidden="true" className={cn("size-2 shrink-0 rounded-full border-[1.5px]", progressDotClass(progress))} />
              {PROGRESS_LABEL[progress] ?? progress}
            </span>
          </p>
        </div>

        <div id={cardId} role="group" aria-label={`${title} details`} inert={!open} className="min-h-0 overflow-hidden">
          <div
            data-open={open}
            className="w-75 border-t border-border transition-opacity duration-100 data-[open=false]:opacity-0 data-[open=true]:delay-75 data-[open=true]:duration-150"
          >
            <dl className="grid grid-cols-[4.25rem_minmax(0,1fr)] items-center gap-x-3 gap-y-1 px-3 py-2.5">
              <Row label="Hash">
                <span className="truncate font-mono" title={asset.content_hash} data-testid="asset-identity">
                  {asset.content_hash.slice(0, 8)}
                </span>
                <CopyHash hash={asset.content_hash} />
              </Row>
              <Row label="Labels">
                <span className="tabular-nums">{labelWordOf(progress, labels)}</span>
                {fromModel > 0 && (
                  <span className="flex items-center gap-1 truncate text-info tabular-nums" data-testid="from-model">
                    <Sparkles aria-hidden="true" className="size-3 shrink-0" strokeWidth={1.75} />
                    {formatCount(fromModel)} from the model
                  </span>
                )}
              </Row>
              {factsOf(asset, source).map((fact) => (
                <Row key={fact.label} label={fact.label}>
                  <span className={cn("truncate tabular-nums", fact.mono === true && "font-mono")} title={fact.value}>
                    {fact.value}
                  </span>
                  {fact.hint !== undefined && <span className="shrink-0 text-muted-foreground tabular-nums">{fact.hint}</span>}
                </Row>
              ))}
            </dl>
            {pinned !== null && <SchemaFooter pinned={pinned} active={active} />}
          </div>
        </div>
      </div>
    </div>
  );
}

/**
 * The class contract the batch is judged against: why a class made today may not
 * be drawable here. Says so when the project has moved on.
 */
function SchemaFooter({ pinned, active }: { readonly pinned: number; readonly active: number | null }): JSX.Element {
  const behind = active !== null && active > pinned;
  return (
    <div
      className={cn("flex items-center gap-1.5 rounded-b-xl border-t border-border px-3 py-2", behind ? "bg-info/10 text-info" : "bg-muted/50 text-muted-foreground")}
      data-testid="frame-info-schema"
      data-behind={behind}
    >
      <span className="font-mono font-medium">v{pinned}</span>
      <span>pinned</span>
      {behind && <span>· v{active} is active</span>}
    </div>
  );
}

function Row({ label, children }: { readonly label: string; readonly children: ReactNode }): JSX.Element {
  return (
    <>
      <dt className="truncate text-muted-foreground">{label}</dt>
      <dd className="flex min-h-6 min-w-0 items-center gap-1.5">{children}</dd>
    </>
  );
}

/** Copy the full hash; the icon becomes a check for a moment, and a screen reader hears it. */
function CopyHash({ hash }: { readonly hash: string }): JSX.Element {
  const [copied, setCopied] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  function copy(): void {
    navigator.clipboard.writeText(hash).then(
      () => {
        setCopied(true);
        window.clearTimeout(timer.current);
        timer.current = window.setTimeout(() => setCopied(false), 1600);
      },
      () => undefined,
    );
  }
  return (
    <>
      <Tooltip>
        <TooltipTrigger asChild>
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            aria-label="Copy hash"
            data-testid="frame-info-copy"
            onClick={copy}
            className="-my-1 shrink-0 text-muted-foreground hover:text-foreground active:scale-[0.97]"
          >
            {/* Both icons stay mounted and cross-fade, so the swap has an exit too. */}
            <span className="relative grid size-3.5 place-items-center" aria-hidden="true">
              <Copy
                className={cn("col-start-1 row-start-1 size-3.5 transition-[opacity,scale] duration-150 ease-out motion-reduce:transition-opacity", copied ? "opacity-0 motion-safe:scale-75" : "opacity-100")}
                strokeWidth={1.75}
              />
              <Check
                className={cn("col-start-1 row-start-1 size-3.5 text-success transition-[opacity,scale] duration-150 ease-out motion-reduce:transition-opacity", copied ? "opacity-100" : "opacity-0 motion-safe:scale-75")}
                strokeWidth={2}
              />
            </span>
          </Button>
        </TooltipTrigger>
        <TooltipContent side="top">{copied ? "Copied" : "Copy hash"}</TooltipContent>
      </Tooltip>
      <span role="status" className="sr-only">
        {copied ? "Hash copied" : ""}
      </span>
    </>
  );
}

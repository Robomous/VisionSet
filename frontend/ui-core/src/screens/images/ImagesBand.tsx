/**
 * The band above the Assets grid: what the page holds on the left — every
 * source, the chosen one, or the one source's name — and on the right its tools
 * as one row of quiet icons (`BandTools.tsx`): Filter by source, while there is
 * more than one, and View options (the tile size); then, past a hairline, Add
 * images.
 *
 * Add images is a `ghost` icon button named by its tooltip: the band's one
 * action, always on offer and never the urgent thing, the same control the
 * Overview's batches band ends with (`BatchesActions`).
 */

import { ToggleGroup, ToggleGroupItem, cn } from "@robomous/ui-core";
import { Grid2x2, Grid3x3, ImagePlus, Layers, Rows3, X } from "lucide-react";
import type { JSX } from "react";

import { formatCount } from "../../lib/format";
import { BandAction, BandTip, BandTools, ToolIcon, ViewPopover } from "../../patterns/BandTools";
import { groupLine, type ImageGroup } from "./imageFacts";
import { SourceIcon } from "./ImageParts";
import { type Density } from "./imageDensity";
import { INSET } from "./ImageSheet";
import { SourceFilter, SourceLine } from "./SourceMenu";

/** The density the section opens at; any other puts a dot on View options. */
const DEFAULT_DENSITY: Density = "m";

/** What the page holds: every source or the chosen one, a lone source's line, or nothing yet. */
function SourceLabel({ groups, filter }: { readonly groups: readonly ImageGroup[]; readonly filter: string | null }): JSX.Element | null {
  const [only] = groups;
  if (groups.length > 1) return <SourceLine groups={groups} value={filter} />;
  if (only === undefined) return null;
  return (
    <span className="flex min-w-0 items-center gap-2 text-[13px]" data-testid="images-source-line">
      {only.source !== undefined && <SourceIcon source={only.source} className="text-muted-foreground" />}
      <span className="truncate font-medium">{only.source?.name ?? "All images"}</span>
      <span className="truncate text-muted-foreground tabular-nums">{groupLine(only)}</span>
    </span>
  );
}

/**
 * The batch the page is narrowed to, as one chip that names it and removes the
 * narrowing — the same outline and height as the source menu's button, so
 * the band reads the same whichever is in it. The count sits beside it.
 */
function BatchChip({ name, total, onClear }: { readonly name: string | null; readonly total: number | null; readonly onClear: (() => void) | undefined }): JSX.Element {
  return (
    <div className="flex min-w-0 items-center gap-3" data-testid="images-batch">
      <span className="inline-flex h-8 max-w-72 shrink-0 items-center gap-1.5 rounded-md border bg-background pr-1 pl-2.5 text-[13px]" data-testid="images-batch-chip">
        <Layers aria-hidden="true" strokeWidth={1.75} className="size-3.5 shrink-0 text-muted-foreground" />
        <span className="shrink-0 text-muted-foreground">Batch:</span>
        <span className="truncate font-medium" data-testid="images-batch-name">
          {name ?? "…"}
        </span>
        {onClear !== undefined && (
          <button
            type="button"
            onClick={onClear}
            aria-label="Remove batch filter"
            data-testid="images-batch-clear"
            className={cn(
              "ml-0.5 inline-flex size-6 shrink-0 items-center justify-center rounded-sm text-muted-foreground outline-none",
              "transition-[background-color,color] duration-150 ease-[cubic-bezier(0.23,1,0.32,1)] motion-reduce:transition-none",
              "hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring",
            )}
          >
            <X aria-hidden="true" strokeWidth={1.75} className="size-3.5" />
          </button>
        )}
      </span>
      {total !== null && (
        <span className="min-w-0 truncate text-[13px] text-muted-foreground tabular-nums" data-testid="images-source-line">
          {formatCount(total)} {total === 1 ? "image" : "images"}
        </span>
      )}
    </div>
  );
}

function DensityToggle({ density, onDensity }: { readonly density: Density; readonly onDensity: (next: Density) => void }): JSX.Element {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-xs text-muted-foreground">Tile size</span>
      <ToggleGroup
        type="single"
        size="sm"
        variant="outline"
        value={density}
        onValueChange={(v) => v !== "" && onDensity(v as Density)}
        aria-label="Tile size"
        className="shrink-0"
      >
        <ToggleGroupItem value="s" aria-label="Small tiles">
          <Grid3x3 strokeWidth={1.75} />
        </ToggleGroupItem>
        <ToggleGroupItem value="m" aria-label="Medium tiles">
          <Grid2x2 strokeWidth={1.75} />
        </ToggleGroupItem>
        <ToggleGroupItem value="l" aria-label="Large tiles">
          <Rows3 strokeWidth={1.75} />
        </ToggleGroupItem>
      </ToggleGroup>
    </div>
  );
}

export function ImagesBand({
  projectId,
  groups,
  filter,
  onFilter,
  density,
  onDensity,
  focus,
  batch,
  onIngest,
}: {
  readonly projectId: string;
  readonly groups: readonly ImageGroup[];
  readonly filter: string | null;
  readonly onFilter: (key: string | null) => void;
  readonly density: Density;
  readonly onDensity: (next: Density) => void;
  /** Focus mode folds the grid into a rail, where a tile size means nothing. */
  readonly focus: boolean;
  /** Narrowed to one batch: the chip stands where the source line does, and there is no source to filter by. */
  readonly batch?: { readonly name: string | null; readonly total: number | null; readonly onClear: (() => void) | undefined } | undefined;
  /** Opens the Add images dialog. Absent, the band offers no Add images. */
  readonly onIngest?: (() => void) | undefined;
}): JSX.Element {
  return (
    <div className={cn("flex h-11 shrink-0 items-center gap-1.5 border-b bg-background", INSET)}>
      <div className="flex min-w-0 flex-1 items-center">
        {batch === undefined ? (
          <SourceLabel groups={groups} filter={filter} />
        ) : (
          <BatchChip {...batch} />
        )}
      </div>
      {(groups.length > 1 && batch === undefined) || !focus ? (
        <BandTools label="View the assets">
          {groups.length > 1 && batch === undefined && <SourceFilter projectId={projectId} groups={groups} value={filter} onChange={onFilter} />}
          {!focus && (
            <ViewPopover changed={density !== DEFAULT_DENSITY} data-testid="images-view">
              <DensityToggle density={density} onDensity={onDensity} />
            </ViewPopover>
          )}
        </BandTools>
      ) : null}
      {onIngest !== undefined && (
        <BandAction>
          <BandTip label="Add images">
            <ToolIcon label="Add images" icon={ImagePlus} data-testid="go-ingest" onClick={onIngest} />
          </BandTip>
        </BandAction>
      )}
    </div>
  );
}

/**
 * Which source the Assets section shows — the band's Filter tool, and the line
 * that says what the page holds.
 *
 * The filter is one of the band's quiet icons (`BandTools.tsx`), carrying a
 * count of one while a source is chosen. Source is its one property, so it opens
 * straight on the sources, searchable by name, each the way you would recognise
 * it — its first image as a cover, its name, then a short line of what it is —
 * grouped by kind once a project has both videos and folders. The current
 * choice carries the check; counts sit in a right-aligned tabular column. The band's left says, once, what the sheet holds: the chosen
 * source's name and line, or all of them (`SourceLine`).
 */

import { Layers } from "lucide-react";
import type { JSX, ReactNode } from "react";

import { formatCount } from "../../lib/format";
import { BandFilter } from "../../patterns/BandTools";
import { dimsOf, groupLine, isVideo, type ImageGroup } from "./imageFacts";
import { SourceIcon, Thumb } from "./ImageParts";

/** A row's second line: short enough not to truncate in the menu. */
function shortLine(g: ImageGroup): string {
  const sizes = new Set(g.images.map((i) => dimsOf(i.asset))).size;
  return [isVideo(g.source) ? "Video" : "Folder", g.dims ?? `${sizes} sizes`, g.added === null ? null : `added ${g.added}`].filter(Boolean).join(" · ");
}

/** What the sheet holds right now: the chosen source, or every source together. */
export function SourceLine({ groups, value }: { readonly groups: readonly ImageGroup[]; readonly value: string | null }): JSX.Element {
  const total = groups.reduce((n, g) => n + g.total, 0);
  const current = value === null ? undefined : groups.find((g) => g.key === value);
  return (
    <span className="flex min-w-0 items-center gap-2 text-[13px]" data-testid="images-source-current">
      {current === undefined ? (
        <Layers aria-hidden="true" strokeWidth={1.75} className="size-3.5 shrink-0 text-muted-foreground" />
      ) : (
        <SourceIcon source={current.source} className="text-muted-foreground" />
      )}
      <span className="truncate font-medium">{current === undefined ? "All sources" : (current.source?.name ?? "Unknown source")}</span>
      <span className="min-w-0 truncate text-muted-foreground tabular-nums" data-testid="images-source-line">
        {current === undefined ? `${formatCount(total)} images from ${groups.length} sources` : groupLine(current)}
      </span>
    </span>
  );
}

export function SourceFilter({
  projectId,
  groups,
  value,
  onChange,
}: {
  readonly projectId: string;
  readonly groups: readonly ImageGroup[];
  readonly value: string | null;
  readonly onChange: (key: string | null) => void;
}): JSX.Element {
  const total = groups.reduce((n, g) => n + g.total, 0);
  const byKind = groups.some((g) => isVideo(g.source)) && groups.some((g) => !isVideo(g.source));
  // Videos before folders when a project has both; the newest-first order within each.
  const ordered = byKind ? [...groups.filter((g) => isVideo(g.source)), ...groups.filter((g) => !isVideo(g.source))] : groups;

  return (
    <BandFilter
      label="Filter by source"
      data-testid="images-source-menu"
      dimensions={[
        {
          key: "source",
          label: "Source",
          icon: Layers,
          value,
          onChange,
          allLabel: "All sources",
          allContent: <Row cover={<Stack projectId={projectId} groups={groups} />} name="All sources" line={`${groups.length} sources`} count={total} />,
          choices: ordered.map((g) => ({
            value: g.key,
            label: g.source?.name ?? "Unknown source",
            group: byKind ? (isVideo(g.source) ? "Videos" : "Folders") : "Sources",
            content: (
              <Row
                cover={g.images[0] === undefined ? null : <Thumb projectId={projectId} asset={g.images[0].asset} className="size-full" />}
                icon={<SourceIcon source={g.source} className="size-3 text-muted-foreground" />}
                name={g.source?.name ?? "Unknown source"}
                line={shortLine(g)}
                count={g.total}
              />
            ),
          })),
          testId: "images-source-option",
          panelClassName: "w-[26rem]",
        },
      ]}
    />
  );
}

/** A source as the menu shows it: its cover, its name and kind, its count. */
function Row({ cover, icon, name, line, count }: { readonly cover: ReactNode; readonly icon?: ReactNode; readonly name: string; readonly line: string; readonly count: number }): JSX.Element {
  return (
    <>
      {/* 16:9 at 48px, with a 3px radius inside the item's own corners. */}
      <span className="h-[27px] w-12 shrink-0 overflow-hidden rounded-[3px]">{cover}</span>
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="flex min-w-0 items-center gap-1.5">
          {icon}
          <span className="truncate font-medium">{name}</span>
        </span>
        <span className="truncate text-xs text-muted-foreground tabular-nums">{line}</span>
      </span>
      <span className="min-w-8 shrink-0 text-right text-xs text-muted-foreground tabular-nums">{formatCount(count)}</span>
    </>
  );
}

/** "All sources" as a fanned stack of the first sources' covers. */
function Stack({ projectId, groups }: { readonly projectId: string; readonly groups: readonly ImageGroup[] }): JSX.Element {
  const covers = groups.slice(0, 3).flatMap((g) => (g.images[0] === undefined ? [] : [g.images[0].asset]));
  return (
    <span className="relative block size-full">
      {covers.map((asset, i) => (
        <span
          key={asset.id}
          className="absolute inset-0 overflow-hidden rounded-[3px] ring-1 ring-background"
          style={{ translate: `${i * 4}px ${-i * 2}px`, scale: `${1 - i * 0.12}`, zIndex: covers.length - i }}
        >
          <Thumb projectId={projectId} asset={asset} className="size-full" />
        </span>
      ))}
      {covers.length === 0 && <Layers aria-hidden="true" className="size-4" />}
    </span>
  );
}

/**
 * The trunk's membership log, read-only: who put assets into the dataset or took
 * them out, and when. The kernel appends one entry per change that moved
 * something and never edits or deletes one, so this is the answer to "how did the
 * working copy get to what it holds" without opening a release.
 *
 * ## On the releases' rail
 *
 * The log is drawn on the same rail as the releases: every change is a small
 * dot with two lines — what it was (the batch, or how many assets came out)
 * and, quieter, how many assets, the surface that wrote it and when — and each
 * release published in between is its tag as a pill on the same line, so the
 * log reads which changes went into which release. A pill opens that release.
 * Removals one after another, by the same surface on the same day, fold into
 * one entry: clearing a few assets is one act. A date is said once per run —
 * a change dated as the row above it leaves the date to that row, the exact
 * time on hover. Nothing is coloured: an asset taken out is a decision, not an
 * error.
 */

import { useState, type JSX } from "react";

import { Button, cn } from "@robomous/ui-core";
import { Async } from "../../data/Async";
import { useWhen, When } from "../../lib/clock";
import { formatCount } from "../../lib/format";
import { useBatches, useDatasetChanges, useReleases, type DatasetChange, type Release } from "../queries";
import { describeChange, type ChangeWords } from "./describeChange";

/** Rows shown before *Show all*. */
const SHOWN = 10;

type Row =
  | { readonly kind: "change"; readonly key: string; readonly operation: string; readonly at: string; readonly words: ChangeWords }
  | { readonly kind: "release"; readonly key: string; readonly at: string; readonly release: Release };

function sameDay(a: string, b: string): boolean {
  return new Date(a).toDateString() === new Date(b).toDateString();
}

/** Newest first: the changes, consecutive removals by one surface on one day folded together, and the releases between them. */
function rows(changes: readonly DatasetChange[], releases: readonly Release[], batchName: (id: string) => string | undefined): readonly Row[] {
  const newest = [...changes].reverse();
  const folded: { change: DatasetChange; removed: string[] }[] = [];
  for (const change of newest) {
    const last = folded.at(-1);
    const removal = change.operation === "remove_asset" && change.subject_ids[0] !== undefined;
    if (removal && last !== undefined && last.change.operation === "remove_asset" && last.change.actor === change.actor && sameDay(last.change.occurred_at, change.occurred_at)) {
      last.removed.push(change.subject_ids[0]!);
    } else {
      folded.push({ change, removed: removal ? [change.subject_ids[0]!] : [] });
    }
  }
  const out: Row[] = [
    ...folded.map(({ change, removed }): Row => ({ kind: "change", key: change.id, operation: change.operation, at: change.occurred_at, words: describeChange(change, batchName, removed) })),
    ...releases.map((release): Row => ({ kind: "release", key: release.id, at: release.created_at, release })),
  ];
  return out.sort((a, b) => b.at.localeCompare(a.at));
}

export function Changes({
  projectId,
  datasetId,
  onOpenVersion,
}: {
  readonly projectId: string;
  readonly datasetId: string | undefined;
  /** Opens a release from its pill; without it, the pills are tags only. */
  readonly onOpenVersion?: ((id: string) => void) | undefined;
}): JSX.Element {
  const changes = useDatasetChanges(datasetId);
  const batches = useBatches(projectId);
  const releases = useReleases(datasetId);
  const [all, setAll] = useState(false);
  const names = new Map((batches.data?.items ?? []).map((batch) => [batch.id, batch.name] as const));

  return (
    <div data-testid="dataset-changes">
      <Async query={changes} empty={{ title: "No changes yet", description: "Promoting a batch, or removing an asset, is recorded here.", size: "inline" }} loadingRows={3}>
        {(page) => {
          const entries = rows(page.items, releases.data?.items ?? [], (id) => names.get(id));
          const shown = all ? entries : entries.slice(0, SHOWN);
          return (
            <div className="flex flex-col gap-1">
              <ol>
                {shown.map((row, index) => (
                  <RailRow
                    key={row.key}
                    row={row}
                    first={index === 0}
                    last={index === shown.length - 1}
                    above={shown[index - 1]?.at}
                    onOpenVersion={onOpenVersion}
                  />
                ))}
              </ol>
              {entries.length > SHOWN && (
                // Under the entries' words, not the rail.
                <Button variant="ghost" size="sm" className="mr-auto ml-10 text-xs text-muted-foreground" data-testid="changes-toggle" onClick={() => setAll(!all)}>
                  {all ? "Show fewer" : `Show all ${formatCount(page.total)}`}
                </Button>
              )}
            </div>
          );
        }}
      </Async>
    </div>
  );
}

function RailRow({
  row,
  first,
  last,
  above,
  onOpenVersion,
}: {
  readonly row: Row;
  readonly first: boolean;
  readonly last: boolean;
  readonly above: string | undefined;
  readonly onOpenVersion: ((id: string) => void) | undefined;
}): JSX.Element {
  // Where the rail meets the row's marker: a pill's centre, or a dot's beside the first line.
  const center = row.kind === "release" ? "0.75rem" : "0.625rem";
  return (
    <li className={cn("relative grid grid-cols-[3.5rem_minmax(0,1fr)] gap-x-3", !last && "pb-3")} data-testid={row.kind === "release" ? `change-release-${row.release.tag}` : `change-${row.operation}`}>
      {/* Full height, from the first marker's centre to the last's; the markers are opaque, so it runs behind them. */}
      {!(first && last) && (
        <span
          aria-hidden="true"
          className="pointer-events-none absolute left-[calc(1.75rem-0.5px)] border-l border-foreground/15"
          style={{ top: first ? center : 0, bottom: last ? `calc(100% - ${center})` : 0 }}
        />
      )}
      {row.kind === "release" ? <ReleaseMark release={row.release} onOpenVersion={onOpenVersion} /> : <ChangeEntry row={row} above={above} />}
    </li>
  );
}

/** A release published between the changes: its tag as a pill, and when. Pressed, it opens the release. */
function ReleaseMark({ release, onOpenVersion }: { readonly release: Release; readonly onOpenVersion: ((id: string) => void) | undefined }): JSX.Element {
  const content = (
    <>
      <span className="flex justify-center">
        <span title={release.tag} className="relative inline-flex h-6 max-w-full min-w-9 items-center justify-center rounded-full bg-muted px-1.5 text-[11px] font-medium text-muted-foreground tabular-nums transition-colors duration-150 ease-out group-hover:text-foreground motion-reduce:transition-none">
          <span className="truncate">{release.tag}</span>
        </span>
      </span>
      <span className="text-xs text-muted-foreground">
        Published ·{" "}
        <time dateTime={release.created_at} title={new Date(release.created_at).toLocaleString()}>
          <When iso={release.created_at} />
        </time>
      </span>
    </>
  );
  if (onOpenVersion === undefined) return <div className="col-span-2 grid grid-cols-subgrid items-center">{content}</div>;
  return (
    <button
      type="button"
      aria-label={`Open ${release.tag}`}
      onClick={() => onOpenVersion(release.id)}
      className="group col-span-2 grid cursor-pointer grid-cols-subgrid items-center rounded-md text-left outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
    >
      {content}
    </button>
  );
}

/** One change: a dot on the rail, what it was, and quieter under it how much, by what and — when it differs from the row above — when. */
function ChangeEntry({ row, above }: { readonly row: Extract<Row, { kind: "change" }>; readonly above: string | undefined }): JSX.Element {
  const { title, detail, actor } = row.words;
  const when = useWhen(row.at);
  const aboveWhen = useWhen(above ?? row.at);
  // Said once per run: a change dated as the row above it leaves the date to that row.
  const dated = above === undefined || aboveWhen !== when;
  return (
    <>
      <span aria-hidden="true" className="flex h-5 items-center justify-center">
        {/* Opaque: the tint sits on the page's own ground, so the rail stops at it. */}
        <span className="size-2 rounded-full bg-background ring-[3px] ring-background">
          <span className="block size-full rounded-full bg-muted-foreground/45" />
        </span>
      </span>
      <span className="flex min-w-0 flex-col gap-0.5">
        <span className="truncate text-[13px] leading-5">{title}</span>
        <span className="truncate text-xs text-muted-foreground tabular-nums" title={new Date(row.at).toLocaleString()}>
          {detail === "" ? "" : `${detail} · `}
          {actor ?? "Unknown actor"}
          {dated && (
            <>
              {" · "}
              <time dateTime={row.at}>{when}</time>
            </>
          )}
        </span>
      </span>
    </>
  );
}

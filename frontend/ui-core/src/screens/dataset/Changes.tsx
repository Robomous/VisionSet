/**
 * The trunk's membership log, read-only: who put assets into the dataset or took
 * them out, and when. The kernel appends one entry per change that moved
 * something and never edits or deletes one, so this is the answer to "how did the
 * working copy get to what it holds" without opening a release.
 */

import { useState, type JSX } from "react";

import { Button } from "@robomous/ui-core";
import { Async } from "../../data/Async";
import { formatCount, formatWhen } from "../../lib/format";
import { useBatches, useDatasetChanges, type DatasetChange } from "../queries";

const SHOWN = 10;

function shortId(id: string): string {
  return id.slice(0, 8);
}

/** What one entry did and to what, in a line. `operation` is open, so an unknown one is shown as written. */
export function describeChange(change: DatasetChange, batchName: (id: string) => string | undefined): { readonly verb: string; readonly subject: string } {
  const [first, ...rest] = change.subject_ids;
  if (change.operation === "promote" && first !== undefined) {
    const assets = rest.length;
    return {
      verb: "Promoted",
      subject: `${batchName(first) ?? `batch ${shortId(first)}`} · ${formatCount(assets)} ${assets === 1 ? "asset" : "assets"}`,
    };
  }
  if (change.operation === "remove_asset" && first !== undefined) {
    return { verb: "Removed", subject: `asset ${shortId(first)}` };
  }
  return { verb: change.operation, subject: change.subject_ids.map(shortId).join(", ") };
}

export function Changes({ projectId, datasetId }: { readonly projectId: string; readonly datasetId: string | undefined }): JSX.Element {
  const changes = useDatasetChanges(datasetId);
  const batches = useBatches(projectId);
  const [all, setAll] = useState(false);
  const names = new Map((batches.data?.items ?? []).map((batch) => [batch.id, batch.name] as const));

  return (
    <div data-testid="dataset-changes">
      <Async query={changes} empty={{ title: "No changes yet", description: "Promoting a batch, or removing an asset, is recorded here.", size: "inline" }} loadingRows={3}>
        {(page) => {
          const newest = [...page.items].reverse();
          const shown = all ? newest : newest.slice(0, SHOWN);
          return (
            <>
              <ol className="flex flex-col divide-y divide-border/70 text-sm">
                {shown.map((change) => {
                  const { verb, subject } = describeChange(change, (id) => names.get(id));
                  return (
                    <li key={change.id} className="flex flex-col gap-0.5 py-2" data-testid={`change-${change.operation}`}>
                      <span className="min-w-0 truncate">
                        <span className="font-medium">{verb}</span> {subject}
                      </span>
                      <span className="text-xs text-muted-foreground">
                        {change.actor === null ? "Unknown actor" : change.actor} ·{" "}
                        <time dateTime={change.occurred_at} title={new Date(change.occurred_at).toLocaleString()}>
                          {formatWhen(change.occurred_at)}
                        </time>
                      </span>
                    </li>
                  );
                })}
              </ol>
              {newest.length > SHOWN && (
                <Button variant="ghost" size="sm" className="-ml-2 mt-1 text-xs" data-testid="changes-toggle" onClick={() => setAll(!all)}>
                  {all ? "Show fewer" : `Show all ${formatCount(page.total)}`}
                </Button>
              )}
            </>
          );
        }}
      </Async>
    </div>
  );
}

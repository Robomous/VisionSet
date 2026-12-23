/** How many of the loaded buckets were asked about the picked asset, and the control that asks the next batch. */

import { useRef, type JSX } from "react";

import { Button } from "@robomous/ui-core";

import { formatCount } from "../../../lib/format";
import { CHECK_BATCH, type PickedBuckets } from "./pickedBuckets";
import type { ChartNoun } from "./spatialCells";

export function CheckMore({ found, noun }: { readonly found: PickedBuckets; readonly noun: ChartNoun }): JSX.Element | null {
  const note = useRef<HTMLParagraphElement>(null);
  if (!found.ready || found.checkable <= CHECK_BATCH) return null;
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-muted-foreground">
      <p ref={note} tabIndex={-1} className="tabular-nums outline-none" data-testid="analytics-checked">
        {formatCount(found.checked)} of {formatCount(found.checkable)} {noun}s checked for the picked asset.
      </p>
      {found.remaining > 0 && (
        <Button
          variant="outline"
          size="sm"
          aria-disabled={found.checking || undefined}
          className="aria-disabled:opacity-50"
          data-testid="analytics-check-more"
          onClick={() => {
            if (found.checking) return;
            // The last batch takes this button away with it.
            if (found.remaining <= CHECK_BATCH) note.current?.focus();
            found.checkMore();
          }}
        >
          Check {formatCount(Math.min(CHECK_BATCH, found.remaining))} more
        </Button>
      )}
    </div>
  );
}

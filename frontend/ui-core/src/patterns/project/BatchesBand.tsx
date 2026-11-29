/**
 * The batch table's band: the page header's voice, its count beside the title,
 * and at the right its tools as one row of quiet icons (`BandTools.tsx`) —
 * search by name (`/` from anywhere), the Show lens as its one filter, and the
 * caller's own (Auto-label) — then, past a hairline, the batches' ways forward
 * (`BatchesActions`): Add images and Annotate.
 */

import { Eye, FolderOpen } from "lucide-react";
import type { JSX, ReactNode } from "react";

import { formatCount } from "../../lib/format";
import { BandAction, BandFilter, BandSearch, BandTools } from "../BandTools";
import { LENSES, type Lens } from "./batchRowModel";

export function BatchesBand({
  rows,
  shown,
  lens,
  setLens,
  query,
  setQuery,
  tools,
  actions,
}: {
  /** Every batch the project has. */
  readonly rows: number;
  /** The ones the lens and filter leave. */
  readonly shown: number;
  readonly lens: Lens;
  readonly setLens: (lens: Lens) => void;
  readonly query: string;
  readonly setQuery: (query: string) => void;
  /** More of the band's tools, after search and filter. */
  readonly tools?: ReactNode;
  /** Add images and Annotate, last in the band. */
  readonly actions?: ReactNode;
}): JSX.Element {
  return (
    <header className="flex min-h-12 shrink-0 flex-wrap items-center gap-x-2.5 gap-y-2 border-b border-border/70 px-4 py-2 md:px-6">
      <FolderOpen aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" strokeWidth={1.75} />
      <h2 className="text-sm font-semibold tracking-tight">Batches</h2>
      <span className="text-xs text-muted-foreground tabular-nums" data-testid="batches-count">
        {shown === rows ? formatCount(rows) : `${formatCount(shown)} of ${formatCount(rows)}`}
      </span>
      <div className="ml-auto flex min-w-0 flex-wrap items-center justify-end gap-x-1.5 gap-y-2">
        {rows > 0 && (
          <BandTools label="View the batches">
            <BandSearch value={query} onChange={setQuery} label="Filter batches by name" placeholder="Filter" shortcut="/" className="w-40" data-testid="batches-filter" />
            <BandFilter
              data-testid="batches-filter-menu"
              dimensions={[
                {
                  key: "lens",
                  label: "Show",
                  icon: Eye,
                  choices: LENSES.filter((l) => l.value !== "all").map((l) => ({ value: l.value, label: l.label })),
                  value: lens === "all" ? null : lens,
                  onChange: (next) => setLens((next ?? "all") as Lens),
                  testId: "batches-lens",
                },
              ]}
            />
            {tools}
          </BandTools>
        )}
        {actions !== undefined && actions !== null && (rows > 0 ? <BandAction>{actions}</BandAction> : actions)}
      </div>
    </header>
  );
}

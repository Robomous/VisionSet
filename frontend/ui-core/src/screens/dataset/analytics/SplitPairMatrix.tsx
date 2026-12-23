/**
 * `split_leakage` by split pair as a fold-by-fold matrix: one table for identical
 * bytes and, when a model compared vectors, one for near-duplicates. Each pair
 * the server counted is a cell that selects its bucket; a pair it did not list
 * shared nothing and reads 0. Only folds the scope holds are drawn. Keys that do
 * not name two folds are not forced into a grid: the caller falls back to the
 * list of pairs.
 */

import { CircleDot } from "lucide-react";
import type { JSX } from "react";

import { cn } from "@robomous/ui-core";

import { formatCount } from "../../../lib/format";
import type { AnalyticsBucket, AnalyticsResult } from "../../analyticsQueries";
import { bucketId, bucketLabel, splitWord, valueText } from "./analyticsWords";
import { selectionOf, type BucketChartProps } from "./bucketListbox";
import { FOCUS_OUTLINE, PAST_THE_RING } from "./focusOutline";
import { cellKey, type Kind, type PairMatrix } from "./pairMatrix";

const KIND_WORDS: Readonly<Record<Kind, { readonly caption: string; readonly unit: string }>> = {
  exact: { caption: "Identical bytes in two folds", unit: "identical" },
  similar: { caption: "Near-duplicate vectors in two folds", unit: "near-duplicate" },
};

export function SplitPairMatrix({ result, state, dispatch, holding, matrix }: BucketChartProps & { readonly matrix: PairMatrix }): JSX.Element {
  const rows = matrix.folds.slice(0, -1);
  const columns = matrix.folds.slice(1);
  return (
    <figure className="flex flex-col gap-4" data-testid="analytics-pair-matrix">
      <figcaption className="text-xs text-muted-foreground">Shared across splits · groups of content found in both folds of a pair</figcaption>
      {matrix.kinds.map((kind) => (
        <table key={kind} className="w-full table-fixed border-collapse text-sm" data-testid={`analytics-pairs-${kind}`}>
          <caption className="pb-1.5 text-left text-xs font-medium">{KIND_WORDS[kind].caption}</caption>
          <thead>
            <tr>
              <td className="w-24" />
              {columns.map((fold) => (
                <th key={fold} scope="col" className="px-3 pb-1 text-left text-xs font-medium text-muted-foreground">
                  {splitWord(fold)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, r) => (
              <tr key={row}>
                <th scope="row" className="py-1 pr-2 text-left text-xs font-medium text-muted-foreground">
                  {splitWord(row)}
                </th>
                {columns.map((column, c) => {
                  if (c < r) return <td key={column} aria-hidden="true" />;
                  const bucket = matrix.cells.get(cellKey(kind, row, column));
                  return (
                    <td key={column} className="p-1">
                      {bucket === undefined ? (
                        <span className="block px-2 py-1.5 text-muted-foreground tabular-nums" data-testid={`analytics-pair-${kind}-${row}-${column}`}>
                          0
                        </span>
                      ) : (
                        <PairCell result={result} bucket={bucket} kind={kind} pair={[row, column]} state={state} dispatch={dispatch} holds={holding.has(bucketId(bucket))} />
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      ))}
      {matrix.kinds.length > 1 && (
        <p className="text-xs text-pretty text-muted-foreground">Identical copies are near-duplicates too, so the two tables can name the same group: never add them.</p>
      )}
    </figure>
  );
}

function PairCell({
  result,
  bucket,
  kind,
  pair,
  state,
  dispatch,
  holds,
}: {
  readonly result: AnalyticsResult;
  readonly bucket: AnalyticsBucket;
  readonly kind: Kind;
  readonly pair: readonly [string, string];
  readonly state: BucketChartProps["state"];
  readonly dispatch: BucketChartProps["dispatch"];
  readonly holds: boolean;
}): JSX.Element {
  const selected = state.bucket?.id === bucketId(bucket);
  const groups = `${valueText(bucket.value)} ${KIND_WORDS[kind].unit} ${bucket.value === 1 ? "group" : "groups"}`;
  const assets = `${formatCount(bucket.assets)} ${bucket.assets === 1 ? "asset" : "assets"}`;
  return (
    <button
      type="button"
      aria-pressed={selected}
      aria-label={`${splitWord(pair[0])} and ${splitWord(pair[1])}: ${groups}, ${assets}${holds ? ", holds the picked asset" : ""}`}
      data-testid={`analytics-pair-${kind}-${pair[0]}-${pair[1]}`}
      data-holds={holds || undefined}
      onClick={() => dispatch({ type: "bucket", bucket: selectionOf(bucket, bucketLabel(result, bucket)) })}
      onKeyDown={(event) => {
        if (event.key === "Escape" && state.bucket !== null) {
          event.preventDefault();
          dispatch({ type: "bucket", bucket: null });
        }
      }}
      className={cn(
        "flex w-full cursor-pointer flex-col items-start gap-0.5 rounded-md px-2 py-1.5 text-left ring-1 ring-border hover:bg-muted/50",
        FOCUS_OUTLINE,
        selected && ["bg-muted ring-2 ring-foreground", PAST_THE_RING],
      )}
    >
      <span className="flex items-center gap-1 font-medium tabular-nums">
        {holds && <CircleDot aria-hidden="true" className="size-3 text-foreground" strokeWidth={2} />}
        {valueText(bucket.value)}
      </span>
      <span className={cn("text-xs tabular-nums", selected ? "text-foreground" : "text-muted-foreground")}>{assets}</span>
    </button>
  );
}

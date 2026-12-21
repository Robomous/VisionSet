import type { AnalyticsBucket, AnalyticsResult } from "../../analyticsQueries";

const FOLD_ORDER = ["train", "val", "test"];
const SIMILAR = "similar";

export type Kind = "exact" | "similar";

export interface PairMatrix {
  readonly folds: readonly string[];
  readonly cells: ReadonlyMap<string, AnalyticsBucket>;
  readonly kinds: readonly Kind[];
}

export function cellKey(kind: Kind, a: string, b: string): string {
  return `${kind}\u0000${a}\u0000${b}`;
}

function rank(fold: string): number {
  const at = FOLD_ORDER.indexOf(fold);
  return at < 0 ? FOLD_ORDER.length : at;
}

function byRank(a: string, b: string): number {
  return rank(a) - rank(b) || a.localeCompare(b);
}

/**
 * The answer's pairs as cells of a fold-by-fold matrix, or null when a key does not name exactly
 * two folds. The axes are the folds the scope holds where it says (`scopeFolds`), else those the
 * keys name, and any a key names beyond them.
 */
export function pairMatrixOf(result: AnalyticsResult, scopeFolds: readonly string[] | null): PairMatrix | null {
  if (result.group_by !== "split_pair") return null;
  const folds = new Set(scopeFolds ?? []);
  const cells = new Map<string, AnalyticsBucket>();
  for (const bucket of result.buckets) {
    const parts = bucket.key.split(":");
    const kind: Kind = parts[0] === SIMILAR ? "similar" : "exact";
    const pair = kind === "similar" ? parts.slice(1) : parts;
    const [a, b] = pair;
    if (pair.length !== 2 || a === undefined || b === undefined || a === b || a === "" || b === "" || bucket.facet !== null) return null;
    const [first, second] = [a, b].sort(byRank) as [string, string];
    if (cells.has(cellKey(kind, first, second))) return null;
    folds.add(first);
    folds.add(second);
    cells.set(cellKey(kind, first, second), bucket);
  }
  const similar = result.provenance?.embedding_model != null || [...cells.keys()].some((one) => one.startsWith("similar"));
  return { folds: [...folds].sort(byRank), cells, kinds: similar ? ["exact", "similar"] : ["exact"] };
}

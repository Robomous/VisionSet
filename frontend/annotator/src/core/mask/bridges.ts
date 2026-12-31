/**
 * Joining the pieces of a mask that were each clicked.
 *
 * `_bridges` in `src/visionset/inference/masks.py` is authoritative and explains
 * the rule; `tests/fixtures/mask_geometry.json` holds the two to the same pixels.
 */

import type { Run } from "./runs";

/** `[firstX, firstY, lastX, lastY]`, inclusive. */
export type Block = readonly [number, number, number, number];

/** How much longer than the typical gap between two clicked pieces is still filled. */
export const BRIDGE_REACH = 2;

interface Gaps {
  readonly one: number;
  readonly other: number;
  readonly blocks: Block[];
}

interface Link extends Gaps {
  readonly length: number;
}

const lengthOf = ([left, top, right, bottom]: Block): number => Math.max(right - left, bottom - top) + 1;

/** The straight gaps between wanted pieces, by the pair of pieces they separate. */
function strips(found: readonly Run[], labels: readonly number[], wanted: ReadonlySet<number>): Gaps[] {
  const gaps = new Map<string, Gaps>();
  const gap = (from: number, to: number, block: Block): void => {
    if (from === to || !wanted.has(from) || !wanted.has(to)) return;
    const one = Math.min(from, to);
    const other = Math.max(from, to);
    const key = `${one},${other}`;
    const known = gaps.get(key);
    if (known) known.blocks.push(block);
    else gaps.set(key, { one, other, blocks: [block] });
  };

  const width = found.reduce((widest, run) => Math.max(widest, run[2] + 1), 0);
  const lastRow = new Int32Array(width).fill(-1);
  const lastLabel = new Int32Array(width);
  found.forEach(([y, first, last], index) => {
    const label = labels[index]!;
    const before = index > 0 ? found[index - 1]! : null;
    if (before !== null && before[0] === y) gap(labels[index - 1]!, label, [before[2] + 1, y, first - 1, y]);
    for (let x = first; x <= last; x += 1) {
      const bottom = lastRow[x]!;
      if (bottom >= 0 && bottom < y - 1) gap(lastLabel[x]!, label, [x, bottom + 1, x, y - 1]);
      lastRow[x] = y;
      lastLabel[x] = label;
    }
  });
  return [...gaps.values()];
}

/** The first run with the highest score, as Python's `max` picks it. */
function furthest(found: readonly Run[], score: (run: Run) => number): Run {
  let best = found[0]!;
  for (const run of found) if (score(run) > score(best)) best = run;
  return best;
}

/** A narrow band between two pieces that share no row and no column. */
function diagonal(above: readonly Run[], below: readonly Run[]): Block[] {
  const side = above[0]![1] < below[0]![1] ? 1 : -1;
  const facingDown = side < 0 ? 1 : 2;
  const facingUp = side < 0 ? 2 : 1;
  const start = furthest(above, (run) => run[0] + side * run[facingDown]);
  const end = furthest(below, (run) => -(run[0] + side * run[facingUp]));
  const [top, xTop] = [start[0], start[facingDown]];
  const [bottom, xBottom] = [end[0], end[facingUp]];
  const low = Math.min(xTop, xBottom);
  const high = Math.max(xTop, xBottom);
  const across = (step: number): number => xTop + Math.floor(((xBottom - xTop) * step) / (bottom - top));
  return Array.from({ length: bottom - top }, (_, step): Block => {
    const here = across(step);
    const next = across(step + 1);
    return [Math.max(low, Math.min(here, next) - 1), top + step, Math.min(high, Math.max(here, next) + 1), top + step];
  });
}

/** What to light so that the wanted pieces become one. */
export function bridgesBetween(
  found: readonly Run[],
  labels: readonly number[],
  wanted: ReadonlySet<number>,
): Block[] {
  const group = new Map([...wanted].map((label) => [label, label]));
  const blocks: Block[] = [];
  const isOne = (): boolean => new Set(group.values()).size === 1;

  const link = (options: Link[]): void => {
    options.sort((a, b) => a.length - b.length || a.one - b.one || a.other - b.other);
    for (const option of options) {
      const joined = group.get(option.one)!;
      const gone = group.get(option.other)!;
      if (joined === gone) continue;
      for (const [label, owner] of group) if (owner === gone) group.set(label, joined);
      for (const block of option.blocks) blocks.push(block);
    }
  };
  const straight = (gaps: readonly Gaps[]): void =>
    link(
      gaps.map((between) => {
        const lengths = between.blocks.map(lengthOf).sort((a, b) => a - b);
        const typical = lengths[(lengths.length - 1) >> 1]!;
        const near = between.blocks.filter((block) => lengthOf(block) <= typical * BRIDGE_REACH);
        return { ...between, length: typical, blocks: near };
      }),
    );

  straight(strips(found, labels, wanted));
  if (isOne()) return blocks;

  const isWanted = (_: unknown, index: number): boolean => wanted.has(labels[index]!);
  straight(strips(found.filter(isWanted), labels.filter(isWanted), wanted));
  if (isOne()) return blocks;

  const pieceOf = (label: number): Run[] => found.filter((_, index) => labels[index] === label);
  const ordered = [...wanted].sort((a, b) => a - b);
  const options: Link[] = [];
  ordered.forEach((one, index) => {
    for (const other of ordered.slice(index + 1)) {
      if (group.get(one) === group.get(other)) continue;
      const band = diagonal(pieceOf(one), pieceOf(other));
      options.push({ one, other, blocks: band, length: band.reduce((sum, block) => sum + lengthOf(block), 0) });
    }
  });
  link(options);
  return blocks;
}

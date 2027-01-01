/**
 * Joining the pieces of a mask that were each clicked.
 *
 * `_joined_pieces` in `src/visionset/inference/masks.py` is authoritative and explains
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

/** The widest unbroken stretch of these gaps, down the columns or along the rows. */
function oneSide(blocks: readonly Block[]): Block[] {
  const stretches: Block[][] = [];
  const split = (along: readonly Block[]): void => {
    let before: Block | null = null;
    for (const block of along) {
      const touching =
        before !== null &&
        block[0] <= before[2] + 1 &&
        before[0] <= block[2] + 1 &&
        block[1] <= before[3] + 1 &&
        before[1] <= block[3] + 1;
      if (touching) stretches[stretches.length - 1]!.push(block);
      else stretches.push([block]);
      before = block;
    }
  };
  split(blocks.filter((block) => block[0] === block[2]).sort((a, b) => a[0] - b[0] || a[1] - b[1]));
  split(blocks.filter((block) => block[0] !== block[2]).sort((a, b) => a[1] - b[1] || a[0] - b[0]));
  return stretches.reduce<Block[]>((widest, stretch) => (stretch.length > widest.length ? stretch : widest), []);
}

interface Joined {
  readonly chosen: ReadonlySet<number>;
  readonly bridges: Block[];
}

/** Which wanted pieces become one, and what to light so that they do. */
export function joinedPieces(
  found: readonly Run[],
  labels: readonly number[],
  wanted: ReadonlySet<number>,
): Joined {
  const keptRuns: Run[] = [];
  const keptLabels: number[] = [];
  const others: Run[] = [];
  const pieces = new Map<number, Run[]>();
  found.forEach((run, index) => {
    const label = labels[index]!;
    if (!wanted.has(label)) {
      others.push(run);
      return;
    }
    keptRuns.push(run);
    keptLabels.push(label);
    const piece = pieces.get(label);
    if (piece) piece.push(run);
    else pieces.set(label, [run]);
  });
  const extent = new Map<number, Block>();
  for (const [label, piece] of pieces) {
    const left = piece.reduce((least, run) => Math.min(least, run[1]), Infinity);
    const right = piece.reduce((most, run) => Math.max(most, run[2]), -Infinity);
    extent.set(label, [left, piece[0]![0], right, piece[piece.length - 1]![0]]);
  }
  const group = new Map([...wanted].map((label) => [label, label]));
  const filled: Link[] = [];

  const link = (options: Link[]): void => {
    options.sort((a, b) => a.length - b.length || a.one - b.one || a.other - b.other);
    for (const option of options) {
      const reach = Math.max(lengthOf(extent.get(option.one)!), lengthOf(extent.get(option.other)!));
      const joined = group.get(option.one)!;
      const gone = group.get(option.other)!;
      if (option.length > reach || joined === gone) continue;
      for (const [label, owner] of group) if (owner === gone) group.set(label, joined);
      filled.push(option);
    }
  };

  const through = new Map(
    strips(keptRuns, keptLabels, wanted).map(({ one, other, blocks }) => [`${one},${other}`, blocks.length]),
  );
  link(
    strips(found, labels, wanted).map(({ one, other, blocks }) => {
      const lengths = blocks.map(lengthOf).sort((a, b) => a - b);
      const typical = lengths[(lengths.length - 1) >> 1]!;
      const near = blocks.filter((block) => lengthOf(block) <= typical * BRIDGE_REACH);
      const interrupted = blocks.length < through.get(`${one},${other}`)!;
      return { one, other, length: typical, blocks: interrupted ? oneSide(near) : near };
    }),
  );

  const ordered = [...wanted].sort((a, b) => a - b);
  const options: Link[] = [];
  ordered.forEach((one, index) => {
    for (const other of ordered.slice(index + 1)) {
      const above = extent.get(one)!;
      const below = extent.get(other)!;
      const apart = above[3] < below[1] && (above[2] < below[0] || below[2] < above[0]);
      if (!apart || group.get(one) === group.get(other)) continue;
      const band = diagonal(pieces.get(one)!, pieces.get(other)!);
      const rows = new Map(band.map((block) => [block[1], block]));
      const blocked = others.some(([y, first, last]) => {
        const row = rows.get(y);
        return row !== undefined && first <= row[2] && row[0] <= last;
      });
      if (blocked) continue;
      const left = band.reduce((least, block) => Math.min(least, block[0]), Infinity);
      const right = band.reduce((most, block) => Math.max(most, block[2]), -Infinity);
      options.push({ one, other, blocks: band, length: Math.max(band.length, right - left) - 1 });
    }
  });
  link(options);

  const size = new Map<number, number>();
  keptRuns.forEach(([, first, last], index) => {
    const owner = group.get(keptLabels[index]!)!;
    size.set(owner, (size.get(owner) ?? 0) + last - first + 1);
  });
  const [best] = [...size].sort(([one, area], [other, than]) => than - area || one - other)[0]!;
  const chosen = new Set(ordered.filter((label) => group.get(label) === best));
  return { chosen, bridges: filled.filter(({ one }) => chosen.has(one)).flatMap(({ blocks }) => blocks) };
}

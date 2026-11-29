/**
 * The class distribution's arithmetic, shared by the Overview's Classes KPI and
 * its donut (`ClassDonut`): a share as the Overview says it, the tail folded
 * into one part, and how few classes carry most of the annotations.
 */

import type { ShareRow } from "./ClassShareBar";

/** The largest classes drawn as their own arcs; the rest fold into one. */
export const DONUT_PARTS = 5;
/** The folded tail's colour: no class's hue, so it never reads as one. */
export const OTHER_COLOR = "var(--color-muted-foreground)";

export interface Part extends ShareRow {
  /** How many classes the part stands for: 1, or the folded tail's count. */
  readonly classes: number;
}

/** A class's share of all annotations as the Overview says it: whole percents, `<1%` under one. */
export function classShare(part: number, whole: number): string {
  if (whole === 0 || part === 0) return "—";
  const v = (part / whole) * 100;
  return v < 1 ? "<1%" : `${Math.round(v)}%`;
}

/** The largest `keep` as they are and the rest as one part — never a "part" of one class, which is shown by name. */
export function foldClasses(rows: readonly ShareRow[], keep = DONUT_PARTS): readonly Part[] {
  const drawn = rows.filter((row) => row.annotations > 0);
  const parts = drawn.map((row): Part => ({ ...row, classes: 1 }));
  if (drawn.length <= keep + 1) return parts;
  const tail = drawn.slice(keep);
  return [
    ...parts.slice(0, keep),
    {
      name: `${tail.length} more`,
      color: OTHER_COLOR,
      annotations: tail.reduce((sum, row) => sum + row.annotations, 0),
      images: Math.max(...tail.map((row) => row.images)),
      classes: tail.length,
    },
  ];
}

/** How many of the largest classes it takes to make `part` of the annotations. */
export function classesCarrying(rows: readonly ShareRow[], whole: number, part = 0.8): number {
  let sum = 0;
  const drawn = rows.filter((row) => row.annotations > 0);
  for (let i = 0; i < drawn.length; i += 1) {
    sum += drawn[i]!.annotations;
    if (sum >= whole * part) return i + 1;
  }
  return drawn.length;
}

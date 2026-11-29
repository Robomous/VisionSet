/**
 * The empty state's words, after its drawing: when each starts and how far it
 * rises (`.vs-empty-step` in styles.css plays it). The drawing's own pieces
 * are timed in `settle.ts`; the headline starts as its last pieces land.
 *
 *   headline   300ms   300ms  6px
 *   line       350ms   300ms  4px
 *   action     390ms   280ms  4px
 *
 * Each is opaque by 60% of its step. A table row's state arrives in one 200ms step instead.
 */

import type { CSSProperties } from "react";

export const STEP = "vs-empty-step";

export interface Step {
  readonly at: number;
  readonly from: number;
  readonly scale?: number;
  readonly for: number;
}

/** A part's step, as the inline variables `.vs-empty-step` reads. */
export function step(part: Step): CSSProperties {
  return {
    "--vs-empty-at": `${part.at}ms`,
    "--vs-empty-from": `${part.from}px`,
    "--vs-empty-scale": part.scale ?? 1,
    "--vs-empty-for": `${part.for}ms`,
  } as CSSProperties;
}

export const STEPS = {
  title: step({ at: 300, from: 6, for: 300 }),
  line: step({ at: 350, from: 4, for: 300 }),
  action: step({ at: 390, from: 4, for: 280 }),
  inline: step({ at: 0, from: 4, for: 200 }),
} as const;

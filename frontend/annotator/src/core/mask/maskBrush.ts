/**
 * The brush tool's decisions, above the stroke API: which mask a press paints,
 * and a stroke that may also create that mask, still as one command.
 *
 * - A press paints the **selected** mask when its class is the class in hand.
 * - A hidden mask is never a target: not when selected, not under an erase.
 * - Otherwise painting starts a **new** mask of that class: created and painted
 *   in one command, so one undo takes the whole stroke back, mask and all.
 * - Otherwise erasing takes pixels from the mask on top under the press.
 *   An erase that lands on no mask does nothing.
 */

import type { Extent } from "../capabilities/authoring";
import type { IdFactory } from "../ids";
import type { Command } from "../state/commandLog";
import type { Point } from "../types";
import type { BinaryMask } from "./binaryMask";
import { MaskCache, topmostMaskAt } from "./maskHit";
import type { MaskDocument } from "./maskDocument";
import {
  beginMaskStroke,
  newMaskCommand,
  type MaskEditRefused,
  type MaskEditResult,
  type MaskStroke,
  type MaskStrokeOptions,
} from "./maskEdit";
import { MAX_BRUSH_DIAMETER, MIN_BRUSH_DIAMETER } from "./paint";

export interface MaskBrushPress extends MaskStrokeOptions {
  /** The mask the host has selected, or `null`. */
  readonly selectedId: string | null;
  /** The class in hand: what a new mask is created as. */
  readonly labelClass: string;
  readonly mint: IdFactory;
  readonly cache?: MaskCache;
  /** Masks the person has hidden: a press never paints or erases one. */
  readonly hiddenIds?: ReadonlySet<string>;
}

/** The mask a press at `at` paints, or `null` for a new one (or, erasing, for nothing). */
export function maskBrushTarget(
  document: MaskDocument,
  at: Point,
  press: Pick<MaskBrushPress, "selectedId" | "labelClass" | "mode" | "cache" | "hiddenIds">,
): string | null {
  const hidden = press.hiddenIds;
  const visible =
    hidden === undefined || hidden.size === 0
      ? document
      : { ...document, annotations: new Map([...document.annotations].filter(([id]) => !hidden.has(id))) };
  const selected = press.selectedId === null ? undefined : visible.annotations.get(press.selectedId);
  if (selected !== undefined && selected.label_class === press.labelClass) return selected.id;
  if (press.mode === "add") return null;
  return topmostMaskAt(visible, at, press.cache)?.id ?? null;
}

/** A brush stroke in progress: a {@link MaskStroke}, plus the mask it created if it created one. */
export class MaskBrushStroke {
  /** @internal */
  constructor(
    private readonly stroke: MaskStroke,
    private readonly created: Command<MaskDocument> | null,
  ) {}

  get annotationId(): string {
    return this.stroke.annotationId;
  }

  /** Whether the stroke paints a mask it is creating. */
  get creating(): boolean {
    return this.created !== null;
  }

  /** The mask as painted so far. Owned by the stroke: read, never write. */
  get raster(): BinaryMask {
    return this.stroke.raster;
  }

  get dirty(): Extent | null {
    return this.stroke.dirty;
  }

  extend(to: Point): Extent | null {
    return this.stroke.extend(to);
  }

  /** One command, the creation included; `unchanged` when the stroke painted nothing. */
  commit(): MaskEditResult {
    const result = this.stroke.commit();
    const created = this.created;
    if (created === null || result.kind !== "command") return result;
    const painted = result.command;
    return {
      kind: "command",
      command: {
        label: painted.label,
        cost: (created.cost ?? 0) + (painted.cost ?? 0),
        apply: (document) => painted.apply(created.apply(document)),
      },
      changed: result.changed,
    };
  }

  cancel(): void {
    this.stroke.cancel();
  }
}

/** Start a brush stroke at `at`; `null` when there is nothing to do (an erase over no mask). */
export function beginMaskBrush(
  document: MaskDocument,
  at: Point,
  press: MaskBrushPress,
): MaskBrushStroke | MaskEditRefused | null {
  const options: MaskStrokeOptions = { mode: press.mode, diameter: press.diameter, ownership: press.ownership };
  const target = maskBrushTarget(document, at, press);
  if (target !== null) {
    const stroke = beginMaskStroke(document, target, at, options);
    return "kind" in stroke ? stroke : new MaskBrushStroke(stroke, null);
  }
  if (press.mode !== "add") return null;
  const created = newMaskCommand(document, press.labelClass, press.ownership, press.mint);
  if (created.kind === "refused") return created;
  if (created.kind !== "command") return null;
  const id = created.changed[0]!;
  const stroke = beginMaskStroke(created.command.apply(document), id, at, options);
  return "kind" in stroke ? stroke : new MaskBrushStroke(stroke, created.command);
}

const BRUSH_STEP = 1.25;

/** The next brush size up (`+1`) or down (`-1`): a quarter each way, always at least one pixel, within the brush's limits. */
export function stepBrushDiameter(diameter: number, direction: 1 | -1): number {
  const from = Number.isFinite(diameter) ? Math.round(diameter) : MIN_BRUSH_DIAMETER;
  const scaled = direction > 0 ? Math.max(from + 1, Math.round(from * BRUSH_STEP)) : Math.min(from - 1, Math.round(from / BRUSH_STEP));
  return Math.min(MAX_BRUSH_DIAMETER, Math.max(MIN_BRUSH_DIAMETER, scaled));
}

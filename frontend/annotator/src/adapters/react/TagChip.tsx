/**
 * The parts of a tag chip and its leader, shared by the picture's tags
 * (`ShapeTags`) and a scan's (`ScanTags`). Their look is `tagStyle.ts`.
 */

import type { JSX } from "react";

import type { ConfidenceTier } from "./paint";
import { DOT_PX, LOCK_PX, MARK_3D_PX, SPARK_PX } from "./tagFacts";
import { LEADER_OPACITY, MUTED_INK } from "./tagStyle";

/** A confidence's ink, by tier — the review bar's, through the same tokens. */
const TIER_INK: Readonly<Record<ConfidenceTier, string>> = {
  high: "var(--success, #16a34a)",
  medium: "var(--warning, #d97706)",
  low: "var(--destructive, #dc2626)",
};

/** The class, as a dot: what ties a neutral chip to its colour. */
function ClassDot({ color }: { readonly color: string }): JSX.Element {
  return (
    <span
      aria-hidden="true"
      data-tag-dot=""
      style={{ width: DOT_PX, height: DOT_PX, flexShrink: 0, borderRadius: "50%", background: color }}
    />
  );
}

/** An object's chip: its class and the panel's number, muted and tabular. */
export function ObjectChipParts({
  color,
  labelClass,
  number,
  compact,
}: {
  readonly color: string;
  readonly labelClass: string;
  readonly number: number | null;
  readonly compact: boolean;
}): JSX.Element {
  return (
    <>
      <ClassDot color={color} />
      {!compact && <span data-tag-class="">{labelClass}</span>}
      {number !== null && (
        <span data-tag-number="" style={{ color: MUTED_INK, fontVariantNumeric: "tabular-nums" }}>
          {number}
        </span>
      )}
    </>
  );
}

/** A projected 3D label's chip: its class, "3D" and the lock — it is changed in its scan, not here. */
export function OverlayChipParts({
  color,
  labelClass,
  compact,
}: {
  readonly color: string;
  readonly labelClass: string;
  readonly compact: boolean;
}): JSX.Element {
  return (
    <>
      <ClassDot color={color} />
      {!compact && <span data-tag-class="">{labelClass}</span>}
      <span
        data-tag-3d=""
        style={{
          width: MARK_3D_PX,
          flexShrink: 0,
          boxSizing: "border-box",
          textAlign: "center",
          fontSize: 9,
          lineHeight: "11px",
          borderRadius: 3,
          border: "1px solid currentColor",
          color: MUTED_INK,
        }}
      >
        3D
      </span>
      {!compact && <LockGlyph />}
    </>
  );
}

/** A proposal's chip: ✦, its class, its tier-coloured confidence and, let go, the words that say so. */
export function SuggestionChipParts({
  color,
  labelClass,
  compact,
  percent,
  tier,
  unchosenMark,
}: {
  readonly color: string;
  readonly labelClass: string;
  readonly compact: boolean;
  readonly percent: string | null;
  readonly tier: ConfidenceTier | null;
  readonly unchosenMark: string | null;
}): JSX.Element {
  return (
    <>
      <SparkGlyph color={color} />
      {!compact && <span data-tag-class="">{labelClass}</span>}
      {percent !== null && (
        <span
          data-tag-confidence={tier ?? undefined}
          style={{ color: tier === null ? undefined : TIER_INK[tier], fontVariantNumeric: "tabular-nums" }}
        >
          {percent}
        </span>
      )}
      {unchosenMark !== null && !compact && <span style={{ color: MUTED_INK, fontWeight: 400 }}>{unchosenMark}</span>}
    </>
  );
}

/**
 * The leader and its anchor dot, drawn about a zero-size box at the corner:
 * the line runs `run` screen pixels up (or down, `below`) to the chip's edge.
 */
export function LeaderParts({
  color,
  run,
  below,
  strong,
  dashed = false,
}: {
  readonly color: string;
  readonly run: number;
  readonly below: boolean;
  readonly strong: boolean;
  readonly dashed?: boolean;
}): JSX.Element {
  return (
    <>
      <span
        style={{
          position: "absolute",
          left: -0.5,
          top: below ? 0 : -run,
          width: 0,
          height: run,
          borderLeft: `1px ${dashed ? "dashed" : "solid"} ${color}`,
          opacity: strong ? 1 : LEADER_OPACITY,
        }}
      />
      <span
        data-tag-anchor=""
        style={{
          position: "absolute",
          left: -3.5,
          top: -3.5,
          width: 7,
          height: 7,
          boxSizing: "border-box",
          borderRadius: "50%",
          background: color,
          border: "1px solid rgb(255 255 255 / 0.9)",
        }}
      />
    </>
  );
}

/** ✦, the mark every model proposal carries — Sparkles' four-point star, filled. */
function SparkGlyph({ color }: { readonly color: string }): JSX.Element {
  return (
    <svg width={SPARK_PX} height={SPARK_PX} viewBox="0 0 24 24" aria-hidden="true" style={{ flexShrink: 0 }}>
      <path d="M12 1.5 14.4 9.6 22.5 12 14.4 14.4 12 22.5 9.6 14.4 1.5 12 9.6 9.6Z" fill={color} />
    </svg>
  );
}

/** Read-only: a projected 3D label can be looked at here and changed only in its scan. */
function LockGlyph(): JSX.Element {
  return (
    <svg
      data-tag-lock=""
      width={LOCK_PX}
      height={LOCK_PX}
      viewBox="0 0 24 24"
      aria-hidden="true"
      fill="none"
      stroke={MUTED_INK}
      strokeWidth={2.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      style={{ flexShrink: 0 }}
    >
      <rect width={18} height={11} x={3} y={11} rx={2} />
      <path d="M7 11V7a5 5 0 0 1 10 0v4" />
    </svg>
  );
}

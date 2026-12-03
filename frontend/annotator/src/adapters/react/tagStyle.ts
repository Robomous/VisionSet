/**
 * How a tag looks, as style objects: one chip for the picture's tags
 * (`ShapeTags`) and a scan's (`ScanTags`), so the two cannot drift apart.
 *
 * ## A neutral chip, tied to its shape by a leader
 *
 * The chip is the popover's surface — theme-following, so it reads the same on a
 * dark photograph and a bright one, in either theme — with the class carried by
 * a dot and a one-pixel border in the class colour: at 55% at rest, whole when the
 * object is hovered or selected. A short leader, one pixel of the class colour,
 * runs from the chip down to the shape's corner and ends in a 7px dot ringed in
 * white. No shadow and no dark edge on any of it: elevation is the floating bars'
 * alone (DESIGN.md, "The image canvas").
 *
 * Nothing here moves: hover and selection change a colour and an opacity at
 * once, as the shapes' own fill does. A tag is looked past hundreds of times a
 * session, and a transition there is latency, not polish.
 */

import type { CSSProperties } from "react";

import { LABEL_PX } from "./Shapes";
import { PAD_END_PX, PAD_PX, PART_GAP_PX, TAG_PX } from "./tagFacts";

/** The leader at rest; whole while its object is hovered or selected. */
export const LEADER_OPACITY = 0.8;

/** The muted ink a chip's number and marks are written in. */
export const MUTED_INK = "var(--muted-foreground, #737373)";

/** The class colour at the border's rest strength, for any CSS colour the schema stores. */
export function restBorder(color: string): string {
  return `color-mix(in srgb, ${color} 55%, transparent)`;
}

/** The chip, wherever it is placed. `strong` is hovered or selected. */
export function chipStyle(color: string, strong: boolean, dashed = false): CSSProperties {
  return {
    height: TAG_PX,
    display: "flex",
    alignItems: "center",
    gap: PART_GAP_PX,
    // The border is inside the box: 1 + 5 to the mark, 7 + 1 after the last part.
    paddingLeft: PAD_PX - 1,
    paddingRight: PAD_END_PX - 1,
    boxSizing: "border-box",
    borderRadius: TAG_PX / 2,
    border: `1px ${dashed ? "dashed" : "solid"} ${strong ? color : restBorder(color)}`,
    background: "var(--popover, #ffffff)",
    color: "var(--popover-foreground, #0a0a0a)",
    fontFamily: "inherit",
    fontSize: LABEL_PX,
    fontWeight: 500,
    lineHeight: 1,
    whiteSpace: "nowrap",
    overflow: "hidden",
    userSelect: "none",
  };
}

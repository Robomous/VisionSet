import { MIN_BBOX_SIZE, type PrecisionRefusal } from "@visionset/annotator";

/** Which control asked, where one code reads differently for it. */
export type PrecisionContext = "bbox" | "obb" | "nudge" | "rotate" | "vertex" | "simplify" | "split" | "merge" | "arrange";

const MASK_HINT = "Paint the region as a mask instead: a mask holds holes and separate parts.";

const MESSAGES: Readonly<Record<PrecisionRefusal, string>> = {
  missing: "That annotation is no longer on this frame.",
  "not-editable": "A tag in the selection has no position to move.",
  "wrong-geometry": "This edit does not apply to that shape.",
  "empty-selection": "Select a shape first.",
  "mixed-selection": "Rotate steps apply only when every selected shape is a rotated box.",
  "non-finite": "Enter a number.",
  "too-small": `Too small: a side must be at least ${MIN_BBOX_SIZE} px.`,
  "out-of-frame": "That would put the box outside the image.",
  "invalid-step": "Choose a step of 1°, 15° or 90°.",
  unchanged: "Nothing would change.",
  "invalid-vertex": "Pick a vertex of this polygon.",
  "too-few-vertices": "A polygon keeps at least three vertices.",
  "adjacent-vertices": "Pick two vertices that are not neighbours.",
  "self-intersecting": "The polygon would cross itself.",
  "chord-outside": "A cut between those two vertices would leave the polygon or run along its edge.",
  "invalid-tolerance": "Enter a tolerance above 0 px.",
  "not-two-polygons": "Select exactly two polygons to merge.",
  "too-few-selected": "Select two shapes to align, or three to space evenly.",
  "class-differs": "Only two polygons of the same class can merge.",
  disjoint: `These polygons share no edge, so joined they would be two parts. ${MASK_HINT}`,
  overlapping: "These polygons overlap. Merge joins polygons that share an edge; it does not union overlapping ones.",
  "would-have-hole": `Joined, these polygons would enclose a hole, which a polygon cannot hold. ${MASK_HINT}`,
};

const IN_CONTEXT: Partial<Record<PrecisionContext, Partial<Record<PrecisionRefusal, string>>>> = {
  obb: { "out-of-frame": "The centre must lie on the image." },
  arrange: {
    "out-of-frame": "That would carry a shape outside the image.",
    "too-few-selected": "Spacing needs at least three shapes.",
  },
  simplify: {
    "too-few-vertices": "That tolerance would leave fewer than three vertices. Lower it.",
    "self-intersecting": "That tolerance would make the polygon cross itself. Lower it.",
    unchanged: "Nothing to remove at that tolerance. Raise it.",
  },
};

/** The sentence a person reads for a precision refusal. The code stays on the element for a bug report. */
export function precisionMessage(code: PrecisionRefusal, context?: PrecisionContext): string {
  return (context === undefined ? undefined : IN_CONTEXT[context]?.[code]) ?? MESSAGES[code];
}

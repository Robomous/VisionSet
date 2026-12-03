/**
 * What the scan's tool bar says: the tool in hand in a word, and one line on what
 * the next press does — the step of a box being drawn, how to finish a line, how
 * to move about — or, where the editing tools cannot be used, why not.
 */

import type { ScanViewPreset } from "@visionset/annotator";

import type { ScanToolKind, ScanWorkspace } from "./scanWorkspace";

export const SCAN_TOOL_WORD: Readonly<Record<ScanToolKind, string>> = {
  orbit: "Orbit",
  select: "Select",
  cuboid: "Cuboid",
  polyline: "3D polyline",
};

export const ORBIT_HINT = "Drag to orbit · right-drag to pan · scroll to zoom";
export const SELECT_HINT = "Click a label to adjust it · right-drag to orbit · middle-drag to pan";
export const CUBOID_HINT = "Drag the box's length on the ground";
export const POLYLINE_HINT = "Click along the line. Enter or double-click finishes it.";
export const WIDTH_HINT = "Move the pointer to set the width. Enter or a click sets it.";
export const HEIGHT_HINT = "Move the pointer to raise the height. Enter or a click finishes it.";
export const FLAT_VIEW_HINT = "A footprint is drawn on the ground — switch the view to Perspective or Top.";

/** Whether a preset looks along the ground, where no footprint can be drawn. */
export function looksAlongGround(preset: ScanViewPreset | null): boolean {
  return preset === "front" || preset === "side";
}

export interface ScanHint {
  readonly text: string;
  readonly testId: string;
}

export function scanHint(scan: ScanWorkspace, preset: ScanViewPreset | null): ScanHint | null {
  if (scan.editBlocked !== null) return { text: scan.editBlocked, testId: "scan-edit-blocked" };
  const state = scan.editor.state.type;
  if (state === "drawing-width") return { text: WIDTH_HINT, testId: "scan-width-hint" };
  if (state === "drawing-height") return { text: HEIGHT_HINT, testId: "scan-height-hint" };
  const drawing = scan.toolKind === "cuboid" || scan.toolKind === "polyline";
  if (drawing && looksAlongGround(preset)) return { text: FLAT_VIEW_HINT, testId: "scan-flat-view-hint" };
  switch (scan.toolKind) {
    case "polyline":
      return { text: POLYLINE_HINT, testId: "scan-polyline-hint" };
    case "cuboid":
      return { text: CUBOID_HINT, testId: "scan-cuboid-hint" };
    case "select":
      return { text: SELECT_HINT, testId: "scan-select-hint" };
    case "orbit":
      return { text: ORBIT_HINT, testId: "scan-orbit-hint" };
  }
}

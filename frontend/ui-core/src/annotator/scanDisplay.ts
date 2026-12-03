/**
 * How a scan is shown, beyond its points' colour: the point size, the view preset
 * last picked, and the two optional regions of the stage — the box close-ups and
 * the camera band. The page holds it, because the stage's chrome makes room for
 * the band; the scan view and the pill's display menu both read it.
 *
 * The size and the two regions are the viewer's preference, kept across scans and
 * visits (`prefs`); the preset is this visit's.
 */

import type { ScanViewPreset } from "@visionset/annotator";
import { useCallback, useState } from "react";

import { readPref, writePref } from "../data/prefs";

export type PointSize = "small" | "medium" | "large";

/** CSS pixels a point is drawn across, per size; medium is the view's own 2px. */
export const POINT_PX: Readonly<Record<PointSize, number>> = { small: 1.25, medium: 2, large: 3 };

const SIZES: readonly PointSize[] = ["small", "medium", "large"];

export const CLOSE_UPS_PREF = "scan.closeUps";
export const CAMERAS_PREF = "scan.cameras";
export const POINT_SIZE_PREF = "scan.pointSize";

export interface ScanDisplay {
  readonly pointSize: PointSize;
  readonly setPointSize: (size: PointSize) => void;
  /** The last preset picked, or `null` once the camera has been moved by hand since. */
  readonly preset: ScanViewPreset | null;
  readonly setPreset: (preset: ScanViewPreset | null) => void;
  readonly closeUps: boolean;
  readonly setCloseUps: (on: boolean) => void;
  readonly cameras: boolean;
  readonly setCameras: (on: boolean) => void;
}

function readSize(): PointSize {
  const stored = readPref(POINT_SIZE_PREF);
  return SIZES.find((size) => size === stored) ?? "medium";
}

export function useScanDisplay(): ScanDisplay {
  const [pointSize, setSize] = useState<PointSize>(readSize);
  const [closeUps, setOpen] = useState(() => readPref(CLOSE_UPS_PREF) === "on");
  const [cameras, setBand] = useState(() => readPref(CAMERAS_PREF) === "on");
  const [preset, setPreset] = useState<ScanViewPreset | null>("perspective");

  const setPointSize = useCallback((size: PointSize) => {
    writePref(POINT_SIZE_PREF, size);
    setSize(size);
  }, []);
  const setCloseUps = useCallback((on: boolean) => {
    writePref(CLOSE_UPS_PREF, on ? "on" : "off");
    setOpen(on);
  }, []);
  const setCameras = useCallback((on: boolean) => {
    writePref(CAMERAS_PREF, on ? "on" : "off");
    setBand(on);
  }, []);
  return { pointSize, setPointSize, preset, setPreset, closeUps, setCloseUps, cameras, setCameras };
}

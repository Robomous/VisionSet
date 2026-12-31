/** The confidence floor *Detect all* and *Detect and outline* ask the detector with. */

import { useState } from "react";

import { readStep, writePref } from "../data/prefs";

/** The floors the bar offers. Close together where detectors score most of what they find. */
export const DETECT_FLOORS = [0.5, 0.35, 0.3, 0.25, 0.2, 0.15, 0.1] as const;

/** The server's own default, so a project nobody changed asks as it always did. */
export const DEFAULT_DETECT_FLOOR = 0.35;

export interface DetectFloor {
  readonly floor: number;
  readonly onChoose: (floor: number) => void;
}

export function floorLabel(floor: number): string {
  return floor.toFixed(2);
}

export function isLowestFloor(floor: number): boolean {
  return floor <= Math.min(...DETECT_FLOORS);
}

/** Remembered per project: what suits one dataset's objects does not suit another's. */
export function useDetectFloor(projectId: string): DetectFloor {
  const key = `suggest.floor.${projectId}`;
  const [floor, setFloor] = useState<number>(() => readStep(key, DETECT_FLOORS, DEFAULT_DETECT_FLOOR));
  return {
    floor,
    onChoose: (next) => {
      setFloor(next);
      writePref(key, String(next));
    },
  };
}

/**
 * The camera band over a scan: where the pictures the car's cameras took at the
 * scan's moment would run, with the scan's boxes projected onto them. No scan
 * carries linked cameras in this release — synchronized multisensor data is
 * outside it — so the band says so, quietly, and keeps its place for when one does.
 */

import { CameraOff } from "lucide-react";
import type { JSX } from "react";

import { InfoTip } from "../patterns/InfoTip";

const NO_CAMERAS = "No cameras linked to this scan";

export function ScanCameraBand(): JSX.Element {
  return (
    <section aria-label="Cameras" data-testid="scan-camera-band" className="flex h-10 shrink-0 items-center gap-2 border-b border-border px-3 text-xs text-muted-foreground">
      <CameraOff className="size-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
      <span data-testid="scan-cameras-empty">{NO_CAMERAS}</span>
      <InfoTip label="About linked cameras" title="Cameras show here when a scan has them" testId="scan-cameras-info">
        A scan with pictures taken at the same moment would show them here, its boxes drawn on them. This release does not hold synchronized camera data, so no scan has any yet.
      </InfoTip>
    </section>
  );
}

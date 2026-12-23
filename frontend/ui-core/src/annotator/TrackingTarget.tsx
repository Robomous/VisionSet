import { Button } from "@robomous/ui-core";
import { useId, type JSX } from "react";

import { useBrowserInferenceRuntime } from "../inference/VisionSetBrowserInferenceProvider";
import { Withheld } from "./Withheld";

export const BROWSER_TRACKING_UNAVAILABLE = "No model for tracking in the browser is available yet";

/** Where a run over the sequence happens. Backend alone is not a choice, so nothing shows without a browser runtime. */
export function TrackingTarget(): JSX.Element | null {
  const reasonId = useId();
  if (useBrowserInferenceRuntime() === null) return null;
  return (
    <div className="flex flex-col gap-1">
      <span className="text-xs font-medium text-muted-foreground">Runs on</span>
      <div className="flex flex-wrap gap-1" role="group" aria-label="Runs on">
        <Button variant="secondary" size="xs" aria-pressed="true" data-testid="track-target-server" className="pointer-coarse:h-10">
          Backend
        </Button>
        <Withheld reason={BROWSER_TRACKING_UNAVAILABLE}>
          <Button
            variant="outline"
            size="xs"
            aria-pressed="false"
            aria-describedby={reasonId}
            data-testid="track-target-browser"
            className="pointer-coarse:h-10"
          >
            Browser
          </Button>
        </Withheld>
      </div>
      <p id={reasonId} className="text-xs text-muted-foreground" data-testid="track-target-reason">
        {BROWSER_TRACKING_UNAVAILABLE}.
      </p>
    </div>
  );
}

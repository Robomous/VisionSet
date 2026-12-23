/** The band's tool that compares what is open with another side, and ends it. */

import { GitCompareArrows } from "lucide-react";
import type { JSX } from "react";

import { BandTip, ToolIcon } from "../../../patterns/BandTools";
import type { DatasetVersion } from "../versions";
import type { AnalyticsAction, AnalyticsViewState } from "./analyticsState";
import { startOf } from "./compareSides";

/** The id of the control that opens a comparison, and takes the focus back. */
export const COMPARE_TRIGGER = "analytics-compare-trigger";

export interface CompareToolProps {
  readonly state: AnalyticsViewState;
  readonly dispatch: (action: AnalyticsAction) => void;
  readonly version: DatasetVersion;
  readonly versions: readonly DatasetVersion[];
  /** Says why a press did nothing, where the view says what a press did. */
  readonly onSaid: (words: string) => void;
}

export function CompareTool({ state, dispatch, version, versions, onSaid }: CompareToolProps): JSX.Element {
  const comparing = state.compare !== null;
  const start = state.map === null ? startOf(state, version, versions) : null;
  const withheld = comparing || start !== null ? null : state.map !== null ? "The map cannot be compared." : "Nothing to compare with yet: select a bar, or publish a release.";
  const label = comparing ? "Stop comparing" : "Compare";

  function press(): void {
    if (comparing) dispatch({ type: "endCompare" });
    else if (start !== null) dispatch({ type: "compare", ...start });
    else if (withheld !== null) onSaid(withheld);
  }

  return (
    <>
      {withheld !== null && (
        <span id="compare-withheld" className="sr-only" data-testid="compare-withheld">
          {withheld}
        </span>
      )}
      <BandTip label={withheld ?? label}>
        {/* Not `disabled`: a disabled control takes no focus and no hover, so its reason could not be reached. */}
        <ToolIcon
          id={COMPARE_TRIGGER}
          label={label}
          icon={GitCompareArrows}
          applied={comparing ? "dot" : undefined}
          aria-disabled={withheld !== null || undefined}
          aria-describedby={withheld !== null ? "compare-withheld" : undefined}
          className="aria-disabled:cursor-not-allowed aria-disabled:opacity-50"
          data-testid="analytics-compare"
          onClick={press}
        />
      </BandTip>
    </>
  );
}

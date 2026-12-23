/** The band's two tools for saved views: keep what is measured, and open the list. */

import { Bookmark, BookmarkPlus } from "lucide-react";
import { useRef, useState, type JSX } from "react";

import { BandTip, ToolIcon } from "../../../patterns/BandTools";
import type { AnalyticsResult, AnalyticsScope } from "../../analyticsQueries";
import type { AnalyticsViewState } from "./analyticsState";
import { SaveViewDialog } from "./SaveViewDialog";
import { SAVED_VIEWS_TRIGGER } from "./savedViewWords";

export interface SavedViewToolsProps {
  readonly projectId: string;
  readonly scope: AnalyticsScope | undefined;
  readonly title: string;
  readonly state: AnalyticsViewState;
  /** The answer on screen; undefined while it is another question's. */
  readonly result: AnalyticsResult | undefined;
  readonly onSaved: (name: string) => void;
  readonly onBrowse: () => void;
}

export function SavedViewTools({ projectId, scope, title, state, result, onSaved, onBrowse }: SavedViewToolsProps): JSX.Element {
  const [saving, setSaving] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const withheld = state.map !== null ? "The map cannot be saved as a view." : state.compare !== null ? "A comparison cannot be saved as a view." : null;
  return (
    <>
      {withheld !== null && (
        <span id="save-view-withheld" className="mx-1 text-xs text-muted-foreground" data-testid="save-view-withheld">
          {withheld}
        </span>
      )}
      <BandTip label="Save view">
        <ToolIcon
          ref={trigger}
          label="Save view"
          icon={BookmarkPlus}
          data-testid="save-view"
          disabled={withheld !== null || scope === undefined}
          aria-describedby={withheld !== null ? "save-view-withheld" : undefined}
          onClick={() => setSaving(true)}
        />
      </BandTip>
      <BandTip label="Saved views">
        <ToolIcon id={SAVED_VIEWS_TRIGGER} label="Saved views" icon={Bookmark} aria-haspopup="dialog" data-testid="saved-views-trigger" onClick={onBrowse} />
      </BandTip>
      {saving && scope !== undefined && <SaveViewDialog projectId={projectId} scope={scope} title={title} state={state} result={result} returnFocus={() => trigger.current} onClose={() => setSaving(false)} onSaved={onSaved} />}
    </>
  );
}

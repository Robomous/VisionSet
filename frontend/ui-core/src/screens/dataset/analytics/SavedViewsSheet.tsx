/**
 * The project's saved curation views, in a sheet over the page: the list, and
 * the one chosen from it. Which is chosen is the sheet's own state, never a place.
 *
 * It belongs to the Dataset screen rather than the Analytics view, because
 * opening a saved view may replace that view with another version's.
 */

import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { useEffect, useRef, useState, type JSX } from "react";

import { Button } from "@robomous/ui-core";

import { PANEL_WIDTH_PREF_PREFIX } from "../../../data/prefs";
import { refusalProse } from "../../../data/refusals";
import { When } from "../../../lib/clock";
import { formatCount } from "../../../lib/format";
import { EmptyState, ErrorState, LoadingState } from "../../../patterns/AsyncStates";
import { SideSheet } from "../../../patterns/SideSheet";
import { useCurationViews, type CurationView } from "../../curationViewQueries";
import { SAVED_VIEWS_TRIGGER } from "./savedViewWords";
import { SavedViewDetail, type SavedViewHost } from "./SavedViewDetail";

const WIDTH = { key: `${PANEL_WIDTH_PREF_PREFIX}saved-views`, default: 560, min: 380, max: 960 } as const;

export function SavedViewsSheet({ open, onClose, ...host }: Omit<SavedViewHost, "onSaid"> & { readonly open: boolean; readonly onClose: () => void }): JSX.Element {
  return (
    <SideSheet
      open={open}
      id="saved-views-panel"
      label="Saved views"
      widthKey={WIDTH.key}
      defaultWidth={WIDTH.default}
      minWidth={WIDTH.min}
      maxWidth={WIDTH.max}
      onClose={onClose}
      returnFocus={() => document.getElementById(SAVED_VIEWS_TRIGGER)}
      testId="saved-views"
    >
      <SheetBody {...host} onClose={onClose} />
    </SideSheet>
  );
}

function SheetBody({ onClose, ...host }: Omit<SavedViewHost, "onSaid"> & { readonly onClose: () => void }): JSX.Element {
  const views = useCurationViews(host.projectId, true);
  const [chosen, setChosen] = useState<string | null>(null);
  const [left, setLeft] = useState<string | null>(null);
  const [said, setSaid] = useState("");

  function choose(next: string | null, words = ""): void {
    setLeft(chosen);
    setChosen(next);
    setSaid(words);
  }

  return (
    <div className="flex min-h-0 min-w-0 flex-1 flex-col bg-background">
      <header className="flex h-12 shrink-0 items-center gap-1 border-b border-border/70 px-2">
        {chosen !== null && (
          <Button variant="ghost" size="icon-lg" aria-label="All saved views" data-testid="saved-views-back" autoFocus onClick={() => choose(null)}>
            <ChevronLeft strokeWidth={1.75} aria-hidden="true" />
          </Button>
        )}
        <h2 className="min-w-0 flex-1 truncate px-2 text-sm font-semibold tracking-tight">{chosen ?? "Saved views"}</h2>
        <Button variant="ghost" size="icon-lg" aria-label="Close saved views" data-testid="saved-views-close" onClick={onClose}>
          <X strokeWidth={1.75} aria-hidden="true" />
        </Button>
      </header>
      <p role="status" aria-live="polite" className="border-b border-border/70 bg-muted/40 px-4 py-2 text-xs empty:sr-only" data-testid="saved-views-said">
        {said}
      </p>
      <div className="min-h-0 flex-1 overflow-y-auto p-4">
        {chosen === null ? (
          <ViewList views={views} left={left} onChoose={choose} />
        ) : (
          <SavedViewDetail key={chosen} name={chosen} {...host} onSaid={setSaid} onDeleted={() => choose(null, `Deleted ${chosen}.`)} />
        )}
      </div>
    </div>
  );
}

function ViewList({ views, left, onChoose }: { readonly views: ReturnType<typeof useCurationViews>; readonly left: string | null; readonly onChoose: (name: string) => void }): JSX.Element {
  const root = useRef<HTMLDivElement>(null);
  // Back from a view, the focus is on its row, or on the list once it is deleted.
  useEffect(() => {
    if (left === null) return;
    const row = [...(root.current?.querySelectorAll<HTMLElement>("[data-view]") ?? [])].find((one) => one.dataset["view"] === left);
    (row ?? root.current)?.focus();
  }, [left]);

  return (
    <div ref={root} tabIndex={-1} role="group" aria-label="Saved views of this project" className="outline-none">
      {views.data === undefined ? (
        views.isError ? (
          <ErrorState message={refusalProse(views.error)} onRetry={() => void views.refetch()} />
        ) : (
          <LoadingState rows={4} label="Loading saved views" />
        )
      ) : views.data.items.length === 0 ? (
        <EmptyState size="inline" art="dataset" data-testid="saved-views-empty" title="No saved views yet." description="Save view, in the Analytics band, keeps what is being measured so it can be opened again." />
      ) : (
        <ul className="flex flex-col divide-y divide-border/70" data-testid="saved-views-list">
          {views.data.items.map((view) => (
            <li key={view.id}>
              <ViewRow view={view} onChoose={() => onChoose(view.name)} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function ViewRow({ view, onChoose }: { readonly view: CurationView; readonly onChoose: () => void }): JSX.Element {
  return (
    <Button variant="ghost" className="h-auto w-full justify-start gap-3 px-2 py-2.5 text-left" data-view={view.name} data-testid={`saved-view-${view.name}`} onClick={onChoose}>
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="truncate text-sm font-medium">{view.name}</span>
        <span className="text-xs font-normal text-muted-foreground tabular-nums">
          {formatCount(view.revisions)} {view.revisions === 1 ? "revision" : "revisions"} · changed <When iso={view.updated_at} />
        </span>
      </span>
      <ChevronRight aria-hidden="true" className="size-4 text-muted-foreground" strokeWidth={1.75} />
    </Button>
  );
}

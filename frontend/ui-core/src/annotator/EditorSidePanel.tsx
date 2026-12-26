/**
 * The annotation editor's columns beside the stage: the right-hand panel, at a
 * width the person sets, and the tracks, between the tool rail and the stage.
 *
 * The width lives here rather than on the page, so a drag re-renders this shell
 * and not the editor around it.
 */

import { cn } from "@robomous/ui-core";
import { useEffect, useId, useLayoutEffect, useRef, useState, useSyncExternalStore, type JSX, type ReactNode } from "react";

import { PANEL_WIDTH_PREF_PREFIX, readPref, writePref } from "../data/prefs";
import { clampTo } from "../patterns/clamp";
import { ResizeHandle } from "../patterns/DetailPane";
import { ANNOTATOR_MIN_VIEWPORT_PX, useViewportAtLeast } from "./viewportFloor";

const MIN_WIDTH = 256;
const MAX_WIDTH = 640;
const PREF_KEY = `${PANEL_WIDTH_PREF_PREFIX}annotator`;
/** Lifts a toast above the frame dock at the stage's bottom. */
const DOCK_CLEARANCE = "3.5rem";

/** The rail and the stage at the narrowest viewport the editor is offered on: the stage never gets narrower. */
const STAGE_FLOOR = ANNOTATOR_MIN_VIEWPORT_PX - MIN_WIDTH;
const TRACKS_WIDTH = 360;
/** From this viewport the tracks and the side panel both fit beside the stage; under it the tracks take the panel's place. */
export const TRACKS_BESIDE_PANEL_PX = STAGE_FLOOR + TRACKS_WIDTH + MIN_WIDTH;

function ceilingNow(taken: number): number {
  return clampTo(window.innerWidth - STAGE_FLOOR - taken, MIN_WIDTH, MAX_WIDTH);
}

function onWindowResize(onChange: () => void): () => void {
  window.addEventListener("resize", onChange);
  return () => window.removeEventListener("resize", onChange);
}

export function EditorSidePanel({
  label,
  onReturnFocus,
  tracksOpen = false,
  children,
}: {
  readonly label: string;
  /** The tracks column is open: the panel leaves it room, or gives it its own where both do not fit. */
  readonly tracksOpen?: boolean;
  readonly onReturnFocus: () => void;
  readonly children: ReactNode;
}): JSX.Element {
  const domId = useId();
  const hidden = !useViewportAtLeast(TRACKS_BESIDE_PANEL_PX) && tracksOpen;
  const ceiling = useSyncExternalStore(onWindowResize, () => ceilingNow(tracksOpen ? TRACKS_WIDTH : 0), () => MAX_WIDTH);
  // What the person chose, which a narrow window shows less of but never overwrites.
  const [preferred, setPreferred] = useState(() => clampTo(Number(readPref(PREF_KEY)) || MIN_WIDTH, MIN_WIDTH, MAX_WIDTH));
  const width = clampTo(preferred, MIN_WIDTH, ceiling);

  useLayoutEffect(() => {
    const root = document.documentElement.style;
    root.setProperty("--vs-toast-inset-right", `${String(hidden ? 0 : width)}px`);
    root.setProperty("--vs-toast-inset-bottom", DOCK_CLEARANCE);
    return () => {
      root.removeProperty("--vs-toast-inset-right");
      root.removeProperty("--vs-toast-inset-bottom");
    };
  }, [width, hidden]);

  function choose(next: number): void {
    setPreferred(next);
    writePref(PREF_KEY, String(next));
  }

  return (
    <aside
      id={domId}
      aria-label={label}
      className={cn("relative row-start-2 min-h-0 flex-col border-l border-border bg-card", hidden ? "hidden" : "flex")}
      style={{ width }}
    >
      {/* Only a pointer gives the keyboard back: the arrows keep it on the separator. */}
      <div className="contents" onPointerUp={(event) => event.button === 0 && onReturnFocus()}>
        <ResizeHandle
          controls={domId}
          label="Resize the side panel"
          width={width}
          min={MIN_WIDTH}
          ceiling={() => ceiling}
          onResize={(next) => next !== width && setPreferred(next)}
          // A press that moved nothing settles on the width shown, which may be less than the one chosen.
          onSettle={(next) => choose(next === width ? preferred : next)}
          onReset={() => choose(MIN_WIDTH)}
        />
      </div>
      {children}
    </aside>
  );
}

/**
 * The sequence's tracks, a column beside the rail that opened it, so the picture is
 * fitted next to it and never under it. Nothing covers the page: the canvas keeps its
 * own Escape, and the panel closes on one pressed inside it.
 */
export function TracksPanel({ onClose, children }: { readonly onClose: () => void; readonly children: ReactNode }): JSX.Element {
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    // A press keeps the canvas's keyboard; only the button pressed from the keyboard holds the focus.
    if (document.activeElement?.getAttribute("data-testid") === "tool-tracks") panel.current?.focus();
  }, []);
  return (
    <aside
      ref={panel}
      aria-label="Tracks"
      tabIndex={-1}
      data-testid="tracks-panel"
      className="row-start-2 flex min-h-0 flex-col border-r border-border bg-popover px-2 text-popover-foreground outline-none"
      style={{ width: `clamp(${String(MIN_WIDTH)}px, calc(100vw - ${String(STAGE_FLOOR)}px), ${String(TRACKS_WIDTH)}px)` }}
      onKeyDown={(event) => {
        // A menu or a popover opened from the panel is outside it in the document, and closes on its own Escape.
        if (event.key !== "Escape" || !event.currentTarget.contains(event.target as Node)) return;
        event.stopPropagation();
        onClose();
      }}
    >
      {children}
    </aside>
  );
}

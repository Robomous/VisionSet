/**
 * The annotation editor's right-hand panel, at a width the person sets.
 *
 * The width lives here rather than on the page, so a drag re-renders this shell
 * and not the editor around it.
 */

import { useId, useLayoutEffect, useState, useSyncExternalStore, type JSX, type ReactNode } from "react";

import { PANEL_WIDTH_PREF_PREFIX, readPref, writePref } from "../data/prefs";
import { clampTo } from "../patterns/clamp";
import { ResizeHandle } from "../patterns/DetailPane";
import { ANNOTATOR_MIN_VIEWPORT_PX } from "./viewportFloor";

const MIN_WIDTH = 256;
const MAX_WIDTH = 640;
const PREF_KEY = `${PANEL_WIDTH_PREF_PREFIX}annotator`;
/** Lifts a toast above the frame dock at the stage's bottom. */
const DOCK_CLEARANCE = "3.5rem";

/** The stage never gets narrower than it is at the narrowest viewport the editor is offered on. */
function ceilingNow(): number {
  return clampTo(window.innerWidth - (ANNOTATOR_MIN_VIEWPORT_PX - MIN_WIDTH), MIN_WIDTH, MAX_WIDTH);
}

function onWindowResize(onChange: () => void): () => void {
  window.addEventListener("resize", onChange);
  return () => window.removeEventListener("resize", onChange);
}

export function EditorSidePanel({
  label,
  onReturnFocus,
  children,
}: {
  readonly label: string;
  readonly onReturnFocus: () => void;
  readonly children: ReactNode;
}): JSX.Element {
  const domId = useId();
  const ceiling = useSyncExternalStore(onWindowResize, ceilingNow, () => MAX_WIDTH);
  // What the person chose, which a narrow window shows less of but never overwrites.
  const [preferred, setPreferred] = useState(() => clampTo(Number(readPref(PREF_KEY)) || MIN_WIDTH, MIN_WIDTH, MAX_WIDTH));
  const width = clampTo(preferred, MIN_WIDTH, ceiling);

  useLayoutEffect(() => {
    const root = document.documentElement.style;
    root.setProperty("--vs-toast-inset-right", `${String(width)}px`);
    root.setProperty("--vs-toast-inset-bottom", DOCK_CLEARANCE);
    return () => {
      root.removeProperty("--vs-toast-inset-right");
      root.removeProperty("--vs-toast-inset-bottom");
    };
  }, [width]);

  function choose(next: number): void {
    setPreferred(next);
    writePref(PREF_KEY, String(next));
  }

  return (
    <aside id={domId} aria-label={label} className="relative row-start-2 flex min-h-0 flex-col border-l border-border bg-card" style={{ width }}>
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

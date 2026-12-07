/**
 * The selected lane's or polygon's vertices, one toggle each. A lane's toggle
 * marks its vertex occluded; a polygon has no occlusion, so its toggle picks the
 * vertex the polygon tools below act on.
 *
 * A vertex has no selection of its own and every canvas gesture on one is taken,
 * so the panel is where a vertex is marked occluded. Each press is a
 * `setVertexOccludedCommand`, one undo step like any other edit. In the
 * read-only mode the toggles stay, `aria-disabled`: what is recorded is still
 * worth reading there, and a toggle that can still take focus can still point
 * at its vertex on the canvas.
 *
 * The toggles are one toolbar with a roving tab stop. Hovering or focusing one
 * sets `highlightedVertex` on the store, which the canvas rings and numbers.
 */

import {
  DEFAULT_BINDINGS,
  VERTEX_VISIBILITY,
  NUDGE_STEP,
  NUDGE_STEP_FAR,
  deletePolygonVertexCommand,
  deleteVertexCommand,
  insertPolygonVertexAfterCommand,
  insertVertexAfterCommand,
  isVertexOccluded,
  keystrokeOf,
  nudgePolygonVertexCommand,
  nudgeVertexCommand,
  registryOf,
  resolve,
  setVertexOccludedCommand,
  type AnnotatorStore,
  type Command,
  type PolygonGeometry,
  type PolylineGeometry,
} from "@visionset/annotator";
import { Circle, CircleDashed, CircleDot, CircleQuestionMark } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { JSX, KeyboardEvent as ReactKeyboardEvent } from "react";

import { Toggle } from "@robomous/ui-core";

import { LaneTools } from "./LaneTools";
import { PolygonTools, type Snapping } from "./PolygonTools";

/** Cells per row, matching `grid-cols-5`: five fit three-digit numbers in the 288px panel. */
const VERTEX_COLUMNS = 5;

/**
 * The canvas reads the keyboard off its own root, which this panel is not inside,
 * so the history chords are forwarded from the toggles. The host passes no
 * bindings of its own, so the default table is the canvas's table.
 */
const HISTORY_REGISTRY = registryOf(
  DEFAULT_BINDINGS.filter((binding) => binding.action?.kind === "undo" || binding.action?.kind === "redo"),
);

const MOVES: Readonly<Record<string, (at: number, last: number) => number>> = {
  ArrowRight: (at, last) => Math.min(at + 1, last),
  ArrowLeft: (at) => Math.max(at - 1, 0),
  ArrowDown: (at, last) => (at + VERTEX_COLUMNS <= last ? at + VERTEX_COLUMNS : at),
  ArrowUp: (at) => (at - VERTEX_COLUMNS >= 0 ? at - VERTEX_COLUMNS : at),
  Home: () => 0,
  End: (_at, last) => last,
  PageDown: (at, last) => Math.min(at + PAGE, last),
  PageUp: (at) => Math.max(at - PAGE, 0),
};

/** Vertices a Page key skips, so a long lane is crossed in a few presses. */
const PAGE = 10;

const NUDGE_KEYS: Readonly<Record<string, readonly [number, number]>> = {
  ArrowLeft: [-1, 0],
  ArrowRight: [1, 0],
  ArrowUp: [0, -1],
  ArrowDown: [0, 1],
};

interface VertexEdits {
  readonly nudge: (store: AnnotatorStore, id: string, index: number, dx: number, dy: number) => Command | null;
  readonly insert: (store: AnnotatorStore, id: string, index: number) => Command | null;
  readonly remove: (store: AnnotatorStore, id: string, index: number) => Command | null;
}

const LANE_EDITS: VertexEdits = {
  nudge: (store, id, index, dx, dy) => nudgeVertexCommand(store.document, id, index, dx, dy),
  insert: (store, id, index) => insertVertexAfterCommand(store.document, id, index),
  remove: (store, id, index) => deleteVertexCommand(store.document, id, index),
};

const POLYGON_EDITS: VertexEdits = {
  nudge: (store, id, index, dx, dy) => nudgePolygonVertexCommand(store.document, id, index, dx, dy),
  insert: (store, id, index) => insertPolygonVertexAfterCommand(store.document, id, index),
  remove: (store, id, index) => deletePolygonVertexCommand(store.document, id, index),
};

interface VertexView {
  readonly pressed: boolean;
  readonly Icon: typeof Circle;
  readonly label: string;
  readonly visibility: string | undefined;
}

/** How one vertex's toggle reads: a polygon's picks the vertex in hand, a lane's marks it occluded. */
function vertexView(geometry: PolylineGeometry | PolygonGeometry, index: number, inHand: number): VertexView {
  if (geometry.type === "polygon") {
    const here = index === inHand;
    return { pressed: here, Icon: here ? CircleDot : Circle, label: `Vertex ${index + 1}`, visibility: undefined };
  }
  const occluded = isVertexOccluded(geometry, index);
  const unlabeled = geometry.visibility?.[index] === VERTEX_VISIBILITY.UNLABELED;
  return {
    pressed: occluded,
    Icon: occluded ? CircleDashed : unlabeled ? CircleQuestionMark : Circle,
    label: `Vertex ${index + 1} occluded${unlabeled ? " (unlabeled)" : ""}`,
    visibility: geometry.visibility === undefined ? "unrecorded" : occluded ? "occluded" : unlabeled ? "unlabeled" : "visible",
  };
}

function VertexSummary({ geometry }: { readonly geometry: PolylineGeometry | PolygonGeometry }): JSX.Element {
  if (geometry.type === "polygon") {
    return (
      <span className="text-xs text-muted-foreground tabular-nums" data-testid="vertex-count">
        {geometry.points.length} vertices
      </span>
    );
  }
  const recorded = geometry.visibility;
  const occludedCount = geometry.points.filter((_, index) => isVertexOccluded(geometry, index)).length;
  const unlabeledCount = recorded?.filter((state) => state === VERTEX_VISIBILITY.UNLABELED).length ?? 0;
  return (
    <span className="text-xs text-muted-foreground" data-testid="vertex-occluded-count">
      {recorded === undefined
        ? "Not recorded"
        : `${occludedCount} occluded${unlabeledCount > 0 ? `, ${unlabeledCount} unlabeled` : ""}`}
    </span>
  );
}

export function VertexRegion({
  store,
  annotationId,
  geometry,
  readOnly,
  snapping,
}: {
  readonly store: AnnotatorStore;
  readonly annotationId: string;
  readonly geometry: PolylineGeometry | PolygonGeometry;
  readonly readOnly: boolean;
  /** The polygon tools' snapping switch; absent where the host keeps no snapping. */
  readonly snapping?: Snapping;
}): JSX.Element {
  const polygon = geometry.type === "polygon";
  const edits = polygon ? POLYGON_EDITS : LANE_EDITS;
  const [active, setActive] = useState(0);
  const toolbar = useRef<HTMLDivElement>(null);
  const focused = useRef<number | null>(null);
  const last = geometry.points.length - 1;
  const tabStop = Math.min(active, last);

  useEffect(() => () => store.highlightVertex(null), [store, annotationId]);

  function press(index: number, occluded: boolean): void {
    if (polygon) {
      select(index);
      return;
    }
    if (readOnly) return;
    const command = setVertexOccludedCommand(store.document, annotationId, index, occluded);
    if (command !== null) store.execute(command);
  }

  function execute(command: Command | null): void {
    if (command !== null) store.execute(command);
  }

  function select(index: number): void {
    const next = Math.max(0, index);
    setActive(next);
    highlight(next);
    toolbar.current?.querySelector<HTMLElement>(`[data-vertex-index="${next}"]`)?.focus();
  }

  function highlight(index: number | null): void {
    store.highlightVertex(index === null ? null : { id: annotationId, index });
  }

  function handleKeyDown(event: ReactKeyboardEvent<HTMLDivElement>): void {
    if (event.nativeEvent.isComposing) return;
    const at = focused.current ?? tabStop;
    const nudge = NUDGE_KEYS[event.key];
    if (nudge !== undefined && event.altKey && !event.ctrlKey && !event.metaKey) {
      event.preventDefault();
      const step = event.shiftKey ? NUDGE_STEP_FAR : NUDGE_STEP;
      if (!readOnly) execute(edits.nudge(store, annotationId, at, nudge[0] * step, nudge[1] * step));
      return;
    }
    if (!readOnly && !event.ctrlKey && !event.metaKey && !event.altKey) {
      if (event.key === "Delete" || event.key === "Backspace") {
        event.preventDefault();
        execute(edits.remove(store, annotationId, at));
        select(Math.min(at, last - 1));
        return;
      }
      if (event.key === "Insert") {
        event.preventDefault();
        execute(edits.insert(store, annotationId, at));
        return;
      }
    }
    const move = MOVES[event.key];
    if (move !== undefined && !event.ctrlKey && !event.metaKey && !event.altKey) {
      event.preventDefault();
      select(move(at, last));
      return;
    }
    const keystroke = keystrokeOf({
      key: event.key,
      repeat: event.repeat,
      shiftKey: event.shiftKey,
      ctrlKey: event.ctrlKey,
      metaKey: event.metaKey,
      altKey: event.altKey,
    });
    const action = keystroke === null ? null : resolve(HISTORY_REGISTRY, keystroke);
    if (action === null) return;
    event.preventDefault();
    if (readOnly) return;
    if (action.kind === "undo") store.undo();
    else if (action.kind === "redo") store.redo();
  }

  return (
    <div className="flex shrink-0 flex-col gap-2" data-testid="vertex-region">
      <div className="flex items-center justify-between px-1">
        <span className="text-sm font-medium" id={`vertex-heading-${annotationId}`}>
          Vertices
        </span>
        <VertexSummary geometry={geometry} />
      </div>
      {!readOnly && (
        <p className="px-1 text-xs text-muted-foreground" data-testid="vertex-hint">
          {polygon ? "Press a vertex to work on it." : "Press a vertex to mark it occluded."} Arrows, Home, End and
          Page keys move between vertices; Alt+arrows nudge, Insert adds and Delete removes one.
        </p>
      )}
      {/* About seven rows of the foundation's `sm` toggle (24px), and a part of the
          next, so a long lane says there is more by being cut, not by a count. */}
      <div className="max-h-52 overflow-y-auto" data-testid="vertex-scroller">
        <div
          ref={toolbar}
          role="toolbar"
          aria-label={polygon ? "Polygon vertices" : "Vertex occlusion"}
          aria-describedby={`vertex-heading-${annotationId}`}
          className="grid grid-cols-5 gap-1 p-1"
          onKeyDown={handleKeyDown}
        >
          {geometry.points.map((_, index) => {
            const { pressed, Icon, label, visibility } = vertexView(geometry, index, tabStop);
            return (
              <Toggle
                key={index}
                variant="outline"
                size="sm"
                className="w-full gap-1 px-1 aria-disabled:opacity-50 data-[visibility=unlabeled]:text-muted-foreground"
                pressed={pressed}
                aria-disabled={(readOnly && !polygon) || undefined}
                tabIndex={index === tabStop ? 0 : -1}
                onPressedChange={(next) => press(index, next)}
                onFocus={() => {
                  focused.current = index;
                  setActive(index);
                  highlight(index);
                }}
                onBlur={(event) => {
                  focused.current = null;
                  if (!toolbar.current?.contains(event.relatedTarget as Node | null)) highlight(null);
                }}
                onPointerEnter={() => highlight(index)}
                onPointerLeave={() => highlight(focused.current)}
                aria-label={label}
                data-testid={`vertex-toggle-${index}`}
                data-vertex-index={index}
                data-visibility={visibility}
              >
                <Icon aria-hidden="true" />
                <span className="tabular-nums">{index + 1}</span>
              </Toggle>
            );
          })}
        </div>
      </div>
      {geometry.type === "polygon" ? (
        <PolygonTools
          store={store}
          annotationId={annotationId}
          geometry={geometry}
          vertex={tabStop}
          onVertex={select}
          readOnly={readOnly}
          {...(snapping === undefined ? {} : { snapping })}
        />
      ) : (
        !readOnly && <LaneTools store={store} annotationId={annotationId} geometry={geometry} vertex={tabStop} onVertex={select} />
      )}
    </div>
  );
}

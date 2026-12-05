/**
 * Corrections for the selected lane, beside its vertex toggles: add or remove the
 * vertex in hand, nudge it, extend an end, cut the lane or join another into it,
 * and smooth with a preview. Every button is one `store.execute`, so one undo
 * step; the smoothing preview is staged, never in the history, until applied.
 *
 * A refused edit stays pressable-looking but `aria-disabled`, with the reason in
 * its label, rather than vanishing.
 */

import {
  NUDGE_STEP,
  NUDGE_STEP_FAR,
  DEFAULT_SMOOTH_STRENGTH,
  MAX_SMOOTH_STRENGTH,
  MIN_SMOOTH_STRENGTH,
  annotationById,
  applySmoothedLaneCommand,
  deleteVertexCommand,
  extendLaneCommand,
  insertVertexAfterCommand,
  joinLanesCommand,
  joinRefusal,
  nearestEnds,
  nudgeVertexCommand,
  reverseLaneCommand,
  randomUuid,
  replaceAnnotationCommand,
  smoothedLanePreview,
  splitLaneCommand,
  type AnnotatorStore,
  type PolylineGeometry,
} from "@visionset/annotator";
import {
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Check,
  Link2,
  Minus,
  Plus,
  ArrowLeftRight,
  ArrowLeftToLine,
  ArrowRightToLine,
  Scissors,
  Spline,
  StepBack,
  StepForward,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";
import type { JSX } from "react";

import { OptionButton } from "./MaskOptions";

const NUDGES = [
  { name: "Left", label: "Nudge left", dx: -1, dy: 0, Icon: ArrowLeft },
  { name: "Up", label: "Nudge up", dx: 0, dy: -1, Icon: ArrowUp },
  { name: "Down", label: "Nudge down", dx: 0, dy: 1, Icon: ArrowDown },
  { name: "Right", label: "Nudge right", dx: 1, dy: 0, Icon: ArrowRight },
] as const;

export function LaneTools({
  store,
  annotationId,
  geometry,
  vertex,
  onVertex,
}: {
  readonly store: AnnotatorStore;
  readonly annotationId: string;
  readonly geometry: PolylineGeometry;
  readonly vertex: number;
  readonly onVertex: (index: number) => void;
}): JSX.Element {
  const [strength, setStrength] = useState(DEFAULT_SMOOTH_STRENGTH);
  const [previewing, setPreviewing] = useState(false);
  const [joinWith, setJoinWith] = useState("");
  const count = geometry.points.length;
  const document = store.document;
  const own = annotationById(document, annotationId);

  useEffect(() => () => void store.discard(), [store, annotationId]);

  function run(command: ReturnType<typeof nudgeVertexCommand>): void {
    if (command !== null) store.execute(command);
    setPreviewing(false);
  }

  function showPreview(next: number): void {
    const preview = smoothedLanePreview(store.document, annotationId, next);
    if (preview === null) {
      store.discard();
      setPreviewing(false);
      return;
    }
    store.stage((current) => {
      const lane = annotationById(current, annotationId);
      return lane === undefined ? current : replaceAnnotationCommand({ ...lane, geometry: preview }).apply(current);
    });
    setPreviewing(true);
  }

  function applyPreview(): void {
    const preview = smoothedLanePreview(store.document, annotationId, strength);
    store.discard();
    setPreviewing(false);
    if (preview === null) return;
    const command = applySmoothedLaneCommand(store.document, annotationId, preview);
    if (command !== null) store.execute(command);
  }

  function cancelPreview(): void {
    store.discard();
    setPreviewing(false);
  }

  const candidates = [...document.annotations.values()].filter(
    (other) => other.id !== annotationId && other.geometry.type === "polyline" && joinRefusal(document, annotationId, other.id) === null,
  );
  const target = candidates.find((other) => other.id === joinWith) ?? null;
  const interior = vertex >= 1 && vertex <= count - 2;
  const atFloor = count <= 2;

  function join(): void {
    if (target === null || target.geometry.type !== "polyline") return;
    const [a, b] = nearestEnds(geometry, target.geometry);
    run(joinLanesCommand(store.document, annotationId, a, target.id, b));
    setJoinWith("");
  }

  return (
    <div className="flex flex-col gap-2" data-testid="lane-tools">
      <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Vertex and lane edits">
        <OptionButton label="Previous vertex" shortcut="←" disabled={vertex <= 0 ? "This is the first vertex" : null} testId="lane-prev" onPress={() => onVertex(vertex - 1)}>
          <StepBack className="size-4" aria-hidden="true" />
        </OptionButton>
        <span className="min-w-12 text-center text-xs tabular-nums text-muted-foreground" data-testid="lane-vertex-status" role="status">
          {vertex + 1} / {count}
        </span>
        <OptionButton label="Next vertex" shortcut="→" disabled={vertex >= count - 1 ? "This is the last vertex" : null} testId="lane-next" onPress={() => onVertex(vertex + 1)}>
          <StepForward className="size-4" aria-hidden="true" />
        </OptionButton>
        <OptionButton
          label="Add a vertex halfway to the next one"
          shortcut="Insert"
          disabled={vertex >= count - 1 ? "The last vertex has no segment after it" : null}
          testId="lane-insert"
          onPress={() => run(insertVertexAfterCommand(store.document, annotationId, vertex))}
        >
          <Plus className="size-4" aria-hidden="true" />
        </OptionButton>
        <OptionButton
          label="Delete this vertex"
          shortcut="Delete"
          disabled={atFloor ? "A lane keeps at least two vertices" : null}
          testId="lane-delete-vertex"
          onPress={() => {
            run(deleteVertexCommand(store.document, annotationId, vertex));
            onVertex(Math.max(0, Math.min(vertex, count - 2)));
          }}
        >
          <Minus className="size-4" aria-hidden="true" />
        </OptionButton>
        <OptionButton label="Reverse the lane's direction" testId="lane-reverse" onPress={() => run(reverseLaneCommand(store.document, annotationId))}>
          <ArrowLeftRight className="size-4" aria-hidden="true" />
        </OptionButton>
      </div>

      <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Move the vertex">
        {NUDGES.map(({ name, label, dx, dy, Icon }) => (
          <OptionButton
            key={label}
            label={`${label} ${NUDGE_STEP} px`}
            shortcut={`Alt+${name}`}
            testId={`lane-nudge-${name.toLowerCase()}`}
            onPress={() => run(nudgeVertexCommand(store.document, annotationId, vertex, dx * NUDGE_STEP, dy * NUDGE_STEP))}
          >
            <Icon className="size-4" aria-hidden="true" />
          </OptionButton>
        ))}
        <span className="text-xs text-muted-foreground">Shift: {NUDGE_STEP_FAR}px</span>
      </div>

      <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Extend or cut the lane">
        <span className="text-xs text-muted-foreground">Extend</span>
        <OptionButton label="Extend the lane at its first end" testId="lane-extend-start" onPress={() => run(extendLaneCommand(store.document, annotationId, "start"))}>
          <ArrowLeftToLine className="size-4" aria-hidden="true" />
          <span className="text-xs">Start</span>
        </OptionButton>
        <OptionButton label="Extend the lane at its last end" testId="lane-extend-end" onPress={() => run(extendLaneCommand(store.document, annotationId, "end"))}>
          <ArrowRightToLine className="size-4" aria-hidden="true" />
          <span className="text-xs">End</span>
        </OptionButton>
        <OptionButton
          label="Split the lane at this vertex"
          disabled={interior ? null : "Pick a vertex that is not an end"}
          testId="lane-split"
          onPress={() => run(splitLaneCommand(store.document, annotationId, vertex, randomUuid))}
        >
          <Scissors className="size-4" aria-hidden="true" />
          <span className="text-xs">Split</span>
        </OptionButton>
      </div>
      <p className="text-xs text-muted-foreground" data-testid="lane-canvas-hint">
        On the canvas: double-click a segment to add a vertex there, Alt+click past an end to extend it.
      </p>

      <div className="flex items-center gap-1" role="group" aria-label="Join another lane">
        <select
          className="h-7 min-w-0 flex-1 rounded-md border bg-background px-1 text-xs"
          aria-label="Lane to join into this one"
          data-testid="lane-join-select"
          value={target?.id ?? ""}
          onChange={(event) => setJoinWith(event.target.value)}
        >
          <option value="">{candidates.length === 0 ? "No compatible lane" : "Join lane…"}</option>
          {candidates.map((other, at) => (
            <option key={other.id} value={other.id}>{`${other.label_class} ${at + 1}`}</option>
          ))}
        </select>
        <OptionButton
          label="Join the chosen lane into this one at their nearest ends"
          disabled={target === null ? "Choose a lane of the same class" : null}
          testId="lane-join"
          onPress={join}
        >
          <Link2 className="size-4" aria-hidden="true" />
          <span className="text-xs">Join</span>
        </OptionButton>
      </div>

      <div className="flex flex-col gap-1" role="group" aria-label="Smooth the lane">
        <label className="flex items-center gap-2 text-xs text-muted-foreground">
          <Spline className="size-4 shrink-0" aria-hidden="true" />
          <input
            type="range"
            className="min-w-0 flex-1"
            min={MIN_SMOOTH_STRENGTH}
            max={MAX_SMOOTH_STRENGTH}
            step={0.05}
            value={strength}
            aria-label="Smoothing strength"
            data-testid="lane-smooth-strength"
            onChange={(event) => {
              const next = Number(event.target.value);
              setStrength(next);
              if (previewing) showPreview(next);
            }}
          />
        </label>
        <div className="flex items-center gap-1">
          <OptionButton label="Preview smoothing" testId="lane-smooth-preview" pressed={previewing} onPress={() => showPreview(strength)}>
            <span className="text-xs">Preview</span>
          </OptionButton>
          <OptionButton label="Apply the previewed smoothing" disabled={previewing ? null : "Preview it first"} testId="lane-smooth-apply" onPress={applyPreview}>
            <Check className="size-4" aria-hidden="true" />
            <span className="sr-only">Apply</span>
          </OptionButton>
          <OptionButton label="Cancel the preview" disabled={previewing ? null : "Nothing is previewed"} testId="lane-smooth-cancel" onPress={cancelPreview}>
            <X className="size-4" aria-hidden="true" />
            <span className="sr-only">Cancel</span>
          </OptionButton>
        </div>
        {own?.provenance === "model" && (
          <p className="text-xs text-muted-foreground">Model proposal: edits keep its model and confidence.</p>
        )}
      </div>
    </div>
  );
}

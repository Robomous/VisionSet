/**
 * Corrections for the selected polygon, beside its vertex list: step between
 * vertices, add or remove the one in hand, nudge it, cut the polygon along a
 * chord, snap dragged vertices, and simplify with a preview. Every edit is one
 * `store.execute`, so one undo step; the simplify preview is staged, never in
 * the history, until applied.
 */

import {
  NUDGE_STEP,
  NUDGE_STEP_FAR,
  annotationById,
  applySimplifiedPolygonCommand,
  deletePolygonVertexCommand,
  deletePolygonVertexRefusal,
  insertPolygonVertexAfterCommand,
  nudgePolygonVertexCommand,
  randomUuid,
  replaceAnnotationCommand,
  simplifyPolygonPreview,
  splitPolygonCommand,
  splitPolygonRefusal,
  steppedRingVertex,
  type AnnotatorStore,
  type Command,
  type PolygonGeometry,
  type PrecisionRefusal,
} from "@visionset/annotator";
import { useAnnotatorSnapshot } from "@visionset/annotator/react";
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, Check, Minus, Plus, Scissors, StepBack, StepForward, X } from "lucide-react";
import { useEffect, useId, useState } from "react";
import type { JSX } from "react";

import { Input, Label, Switch } from "@robomous/ui-core";

import { OptionButton } from "./MaskOptions";
import { precisionMessage } from "./precisionMessages";

export interface Snapping {
  readonly on: boolean;
  readonly onChange: (on: boolean) => void;
}

export const DEFAULT_SIMPLIFY_TOLERANCE = 2;
const MIN_TOLERANCE = 0.5;
const MAX_TOLERANCE = 20;

export const VIEWING_ONLY = "Viewing only — nothing here can be changed";

const NUDGES = [
  { name: "Left", dx: -1, dy: 0, Icon: ArrowLeft },
  { name: "Up", dx: 0, dy: -1, Icon: ArrowUp },
  { name: "Down", dx: 0, dy: 1, Icon: ArrowDown },
  { name: "Right", dx: 1, dy: 0, Icon: ArrowRight },
] as const;

export function PolygonTools({
  store,
  annotationId,
  geometry,
  vertex,
  onVertex,
  readOnly,
  snapping,
}: {
  readonly store: AnnotatorStore;
  readonly annotationId: string;
  readonly geometry: PolygonGeometry;
  readonly vertex: number;
  readonly onVertex: (index: number) => void;
  readonly readOnly: boolean;
  readonly snapping?: Snapping;
}): JSX.Element {
  const snapshot = useAnnotatorSnapshot(store);
  const count = geometry.points.length;
  const [splitTo, setSplitTo] = useState("");
  const [refusal, setRefusal] = useState<string | null>(null);
  const locked = readOnly ? VIEWING_ONLY : null;
  const own = annotationById(snapshot.document, annotationId);

  function run(command: Command | null, refused: PrecisionRefusal | null = null): void {
    if (readOnly) return;
    if (command !== null) {
      store.execute(command);
      setRefusal(null);
    } else if (refused !== null && refused !== "unchanged") {
      setRefusal(precisionMessage(refused, "vertex"));
    }
  }

  const deleteRefused = deletePolygonVertexRefusal(snapshot.document, annotationId, vertex);
  const splitTargets = geometry.points
    .map((_, index) => index)
    .filter((index) => index !== vertex && splitPolygonRefusal(snapshot.document, annotationId, vertex, index) === null);
  const target = splitTargets.includes(Number(splitTo)) && splitTo !== "" ? Number(splitTo) : null;

  function split(): void {
    if (target === null) return;
    run(splitPolygonCommand(store.document, annotationId, vertex, target, randomUuid), splitPolygonRefusal(store.document, annotationId, vertex, target));
    setSplitTo("");
  }

  return (
    <div className="flex flex-col gap-2" data-testid="polygon-tools">
      <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Polygon vertex edits">
        <OptionButton label="Previous vertex" testId="polygon-prev" onPress={() => onVertex(steppedRingVertex(vertex, count, -1))}>
          <StepBack className="size-4" aria-hidden="true" />
        </OptionButton>
        <span className="min-w-12 text-center text-xs tabular-nums text-muted-foreground" data-testid="polygon-vertex-status" role="status">
          {vertex + 1} / {count}
        </span>
        <OptionButton label="Next vertex" testId="polygon-next" onPress={() => onVertex(steppedRingVertex(vertex, count, 1))}>
          <StepForward className="size-4" aria-hidden="true" />
        </OptionButton>
        <OptionButton
          label="Add a vertex halfway to the next one"
          shortcut="Insert"
          disabled={locked}
          testId="polygon-insert"
          onPress={() => run(insertPolygonVertexAfterCommand(store.document, annotationId, vertex))}
        >
          <Plus className="size-4" aria-hidden="true" />
        </OptionButton>
        <OptionButton
          label="Delete this vertex"
          shortcut="Delete"
          disabled={locked ?? (deleteRefused === null ? null : precisionMessage(deleteRefused, "vertex"))}
          testId="polygon-delete-vertex"
          onPress={() => {
            run(deletePolygonVertexCommand(store.document, annotationId, vertex));
            onVertex(Math.min(vertex, count - 2));
          }}
        >
          <Minus className="size-4" aria-hidden="true" />
        </OptionButton>
      </div>

      <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Move the vertex">
        {NUDGES.map(({ name, dx, dy, Icon }) => (
          <OptionButton
            key={name}
            label={`Nudge vertex ${name.toLowerCase()} ${NUDGE_STEP} px`}
            shortcut={`Alt+${name}`}
            disabled={locked}
            testId={`polygon-nudge-${name.toLowerCase()}`}
            onPress={() => run(nudgePolygonVertexCommand(store.document, annotationId, vertex, dx * NUDGE_STEP, dy * NUDGE_STEP))}
          >
            <Icon className="size-4" aria-hidden="true" />
          </OptionButton>
        ))}
        <span className="text-xs text-muted-foreground">Shift: {NUDGE_STEP_FAR} px</span>
      </div>

      <div className="flex items-center gap-1" role="group" aria-label="Split the polygon">
        <select
          className="h-8 min-w-0 flex-1 rounded-md border border-input bg-background px-1 text-xs focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none disabled:opacity-50"
          aria-label={`Vertex to cut to from vertex ${vertex + 1}`}
          data-testid="polygon-split-to"
          disabled={readOnly}
          value={target === null ? "" : String(target)}
          onChange={(event) => setSplitTo(event.target.value)}
        >
          <option value="">{splitTargets.length === 0 ? "No vertex to cut to" : `Cut from vertex ${vertex + 1} to…`}</option>
          {splitTargets.map((index) => (
            <option key={index} value={index}>{`Vertex ${index + 1}`}</option>
          ))}
        </select>
        <OptionButton
          label="Split the polygon along the cut"
          disabled={locked ?? (target === null ? (splitTargets.length === 0 ? "No cut from this vertex stays inside the polygon" : "Choose the vertex to cut to") : null)}
          testId="polygon-split"
          onPress={split}
        >
          <Scissors className="size-4" aria-hidden="true" />
          <span className="text-xs">Split</span>
        </OptionButton>
      </div>

      {snapping !== undefined && (
        <div className="flex items-center gap-2 px-1">
          <Switch
            id={`snap-${annotationId}`}
            checked={snapping.on}
            disabled={readOnly}
            onCheckedChange={snapping.onChange}
            data-testid="polygon-snapping"
          />
          <Label htmlFor={`snap-${annotationId}`} className="text-xs font-normal">
            Snap dragged vertices to other shapes
          </Label>
        </div>
      )}

      <SimplifyControls store={store} annotationId={annotationId} readOnly={readOnly} />

      {refusal !== null && (
        <p className="px-1 text-xs text-destructive" role="alert" data-testid="polygon-refusal">
          {refusal}
        </p>
      )}
      {own?.provenance === "model" && (
        <p className="px-1 text-xs text-muted-foreground">Model proposal: edits keep its model and confidence.</p>
      )}
    </div>
  );
}

function SimplifyControls({
  store,
  annotationId,
  readOnly,
}: {
  readonly store: AnnotatorStore;
  readonly annotationId: string;
  readonly readOnly: boolean;
}): JSX.Element {
  const snapshot = useAnnotatorSnapshot(store);
  const [tolerance, setTolerance] = useState(DEFAULT_SIMPLIFY_TOLERANCE);
  const [previewing, setPreviewing] = useState(false);
  const fieldId = useId();
  const live = previewing && snapshot.preview !== null;
  const outcome = simplifyPolygonPreview(snapshot.document, annotationId, tolerance);
  const locked = readOnly ? VIEWING_ONLY : null;

  useEffect(() => () => void store.discard(), [store, annotationId]);

  function show(next: number): void {
    const preview = simplifyPolygonPreview(store.document, annotationId, next);
    if (!preview.ok) {
      store.discard();
      setPreviewing(false);
      return;
    }
    store.stage((current) => {
      const polygon = annotationById(current, annotationId);
      return polygon === undefined ? current : replaceAnnotationCommand({ ...polygon, geometry: preview.value.geometry }).apply(current);
    });
    setPreviewing(true);
  }

  function apply(): void {
    const preview = simplifyPolygonPreview(store.document, annotationId, tolerance);
    store.discard();
    setPreviewing(false);
    if (!preview.ok) return;
    const command = applySimplifiedPolygonCommand(store.document, annotationId, preview.value.geometry);
    if (command !== null) store.execute(command);
  }

  function cancel(): void {
    store.discard();
    setPreviewing(false);
  }

  function change(next: number): void {
    setTolerance(next);
    if (live) show(next);
  }

  const refusalText = outcome.ok ? null : precisionMessage(outcome.reason, "simplify");

  return (
    <div className="flex flex-col gap-1 px-1" role="group" aria-label="Simplify the polygon" data-testid="polygon-simplify">
      <div className="flex items-center gap-2">
        <Label htmlFor={fieldId} className="shrink-0 text-xs font-normal">
          Simplify
        </Label>
        <input
          type="range"
          className="min-w-0 flex-1 accent-primary"
          min={MIN_TOLERANCE}
          max={MAX_TOLERANCE}
          step={0.5}
          value={tolerance}
          disabled={readOnly}
          aria-label="Simplify tolerance, px"
          data-testid="polygon-simplify-range"
          onChange={(event) => change(Number(event.target.value))}
        />
        <Input
          id={fieldId}
          type="number"
          inputMode="decimal"
          className="h-8 w-16 px-1.5 text-xs tabular-nums"
          min={MIN_TOLERANCE}
          max={MAX_TOLERANCE}
          step={0.5}
          value={tolerance}
          disabled={readOnly}
          aria-describedby={`${fieldId}-counts`}
          data-testid="polygon-simplify-tolerance"
          onChange={(event) => {
            const next = event.target.valueAsNumber;
            if (Number.isFinite(next) && next > 0) change(next);
          }}
        />
        <span className="text-xs text-muted-foreground">px</span>
      </div>
      <p id={`${fieldId}-counts`} className="text-xs text-muted-foreground tabular-nums" data-testid="polygon-simplify-counts" role="status">
        {outcome.ok ? `${outcome.value.before} → ${outcome.value.after} vertices` : refusalText}
      </p>
      <div className="flex items-center gap-1">
        <OptionButton
          label="Preview the simplified polygon"
          disabled={locked ?? refusalText}
          pressed={live}
          testId="polygon-simplify-preview"
          onPress={() => show(tolerance)}
        >
          <span className="text-xs">Preview</span>
        </OptionButton>
        <OptionButton label="Apply the previewed simplification" disabled={live ? null : "Preview it first"} testId="polygon-simplify-apply" onPress={apply}>
          <Check className="size-4" aria-hidden="true" />
          <span className="text-xs">Apply</span>
        </OptionButton>
        <OptionButton label="Cancel the preview" disabled={live ? null : "Nothing is previewed"} testId="polygon-simplify-cancel" onPress={cancel}>
          <X className="size-4" aria-hidden="true" />
          <span className="text-xs">Cancel</span>
        </OptionButton>
      </div>
    </div>
  );
}

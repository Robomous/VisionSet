/**
 * Precision edits for the scene selection: typed values for one box or rotated
 * box, nudge and stepped rotation for the whole selection, the polygon's vertex
 * work, and merging two polygons. What applies is `selectionTransforms`' answer;
 * a control that does not apply here stays, `aria-disabled`, with the reason.
 * Every edit is one `store.execute`, so one undo step.
 */

import {
  NUDGE_STEP,
  NUDGE_STEP_FAR,
  PRECISION_EDITS,
  ROTATE_STEPS,
  alignCommand,
  alignRefusal,
  annotationById,
  bboxFromFields,
  distributeCommand,
  distributeRefusal,
  mergePolygonsCommand,
  mergePolygonsRefusal,
  nudgeCommand,
  nudgeRefusal,
  obbFields,
  rotateByStepCommand,
  rotateByStepRefusal,
  selectOnly,
  selectionTransforms,
  setBboxCommand,
  setBboxRefusal,
  setObbCommand,
  setObbRefusal,
  type Annotation,
  type AnnotationDocument,
  type AlignEdge,
  type AnnotatorStore,
  type BboxGeometry,
  type DistributeAxis,
  type ObbGeometry,
  type PrecisionRefusal,
  type Selection,
} from "@visionset/annotator";
import {
  AlignHorizontalDistributeCenter,
  AlignHorizontalJustifyCenter,
  AlignHorizontalJustifyEnd,
  AlignHorizontalJustifyStart,
  AlignVerticalDistributeCenter,
  AlignVerticalJustifyCenter,
  AlignVerticalJustifyEnd,
  AlignVerticalJustifyStart,
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Merge,
  RotateCcw,
  RotateCw,
} from "lucide-react";
import { useId, useState } from "react";
import type { JSX, KeyboardEvent } from "react";

import { Input, ToggleGroup, ToggleGroupItem, cn } from "@robomous/ui-core";

import { OptionButton } from "./MaskOptions";
import { VIEWING_ONLY, type Snapping } from "./PolygonTools";
import { precisionMessage, type PrecisionContext } from "./precisionMessages";
import { VertexRegion } from "./VertexRegion";

const NUDGES = [
  { name: "Left", dx: -1, dy: 0, Icon: ArrowLeft },
  { name: "Up", dx: 0, dy: -1, Icon: ArrowUp },
  { name: "Down", dx: 0, dy: 1, Icon: ArrowDown },
  { name: "Right", dx: 1, dy: 0, Icon: ArrowRight },
] as const;

const ALIGNS = [
  { edge: "left", label: "Align left edges", Icon: AlignHorizontalJustifyStart },
  { edge: "centre-x", label: "Align horizontal centres", Icon: AlignHorizontalJustifyCenter },
  { edge: "right", label: "Align right edges", Icon: AlignHorizontalJustifyEnd },
  { edge: "top", label: "Align top edges", Icon: AlignVerticalJustifyStart },
  { edge: "centre-y", label: "Align vertical centres", Icon: AlignVerticalJustifyCenter },
  { edge: "bottom", label: "Align bottom edges", Icon: AlignVerticalJustifyEnd },
] as const satisfies readonly { readonly edge: AlignEdge; readonly label: string; readonly Icon: unknown }[];

const DISTRIBUTES = [
  { axis: "horizontal", label: "Distribute horizontally", Icon: AlignHorizontalDistributeCenter },
  { axis: "vertical", label: "Distribute vertically", Icon: AlignVerticalDistributeCenter },
] as const satisfies readonly { readonly axis: DistributeAxis; readonly label: string; readonly Icon: unknown }[];

/** Whether the selection holds anything a precision edit could apply to. */
function offersAny(document: AnnotationDocument, selection: Selection): boolean {
  if (selection.size === 0) return false;
  for (const id of selection) {
    const annotation = annotationById(document, id);
    if (annotation !== undefined && PRECISION_EDITS[annotation.geometry.type].length > 0) return true;
  }
  return false;
}

export function PrecisionTools({
  store,
  document,
  selection,
  readOnly,
  snapping,
}: {
  readonly store: AnnotatorStore;
  readonly document: AnnotationDocument;
  readonly selection: Selection;
  readonly readOnly: boolean;
  readonly snapping?: Snapping;
}): JSX.Element | null {
  const [refusal, setRefusal] = useState<string | null>(null);
  if (!offersAny(document, selection)) return null;

  const transforms = selectionTransforms(document, selection);
  const ids = [...selection];
  const selected = ids.map((id) => annotationById(document, id)).filter((one): one is Annotation => one !== undefined);
  const single = selected.length === 1 ? selected[0] : null;

  function explain(code: PrecisionRefusal | null, context: PrecisionContext): void {
    setRefusal(code === null || code === "unchanged" ? null : precisionMessage(code, context));
  }

  return (
    <div className="flex max-h-[45vh] min-h-0 shrink flex-col gap-2 overflow-y-auto border-t border-border pt-2" data-testid="precision-tools">
      <div className="flex items-center justify-between px-1">
        <span className="text-sm font-medium">Precision</span>
        <span className="text-xs text-muted-foreground tabular-nums" data-testid="precision-count">
          {selected.length} selected
        </span>
      </div>

      {single !== null && <NumericForm key={`numeric-${single.id}`} store={store} annotation={single} readOnly={readOnly} />}

      <TransformRows
        store={store}
        document={document}
        selected={selected}
        ids={ids}
        transforms={transforms}
        readOnly={readOnly}
        onRefusal={explain}
      />

      {refusal !== null && (
        <p className="px-1 text-xs text-destructive" role="alert" data-testid="precision-refusal">
          {refusal}
        </p>
      )}

      {single?.geometry.type === "polygon" && (
        <VertexRegion
          key={`vertices-${single.id}`}
          store={store}
          annotationId={single.id}
          geometry={single.geometry}
          readOnly={readOnly}
          {...(snapping === undefined ? {} : { snapping })}
        />
      )}
    </div>
  );
}

function TransformRows({
  store,
  document,
  selected,
  ids,
  transforms,
  readOnly,
  onRefusal,
}: {
  readonly store: AnnotatorStore;
  readonly document: AnnotationDocument;
  readonly selected: readonly Annotation[];
  readonly ids: readonly string[];
  readonly transforms: ReturnType<typeof selectionTransforms>;
  readonly readOnly: boolean;
  readonly onRefusal: Explain;
}): JSX.Element {
  const locked = readOnly ? VIEWING_ONLY : null;
  const moveBlocked = locked ?? (transforms.refusal === null ? null : precisionMessage(transforms.refusal, "nudge"));
  return (
    <>
      <NudgeRow store={store} blocked={moveBlocked} onRefusal={onRefusal} />
      {selected.length >= 2 && (
        <ArrangeRow store={store} blocked={moveBlocked} distributable={selected.length >= 3} onRefusal={onRefusal} />
      )}
      {selected.some((one) => one.geometry.type === "obb") && (
        <RotateRow
          store={store}
          blocked={locked ?? rotateRefusal(transforms.rotateStep, selected.length)}
          onRefusal={onRefusal}
        />
      )}
      {transforms.merge && <MergeRow store={store} document={document} first={ids[0]} second={ids[1]} readOnly={readOnly} />}
    </>
  );
}

function rotateRefusal(allowed: boolean, count: number): string | null {
  return allowed ? null : precisionMessage(count > 1 ? "mixed-selection" : "wrong-geometry", "rotate");
}

function NumericForm({
  store,
  annotation,
  readOnly,
}: {
  readonly store: AnnotatorStore;
  readonly annotation: Annotation;
  readonly readOnly: boolean;
}): JSX.Element | null {
  const { geometry } = annotation;
  if (geometry.type === "bbox") return <BboxForm store={store} annotation={annotation} geometry={geometry} readOnly={readOnly} />;
  if (geometry.type === "obb") return <ObbForm store={store} annotation={annotation} geometry={geometry} readOnly={readOnly} />;
  return null;
}

type Explain = (code: PrecisionRefusal | null, context: PrecisionContext) => void;

function NudgeRow({ store, blocked, onRefusal }: { readonly store: AnnotatorStore; readonly blocked: string | null; readonly onRefusal: Explain }): JSX.Element {
  function nudge(dx: number, dy: number): void {
    const command = nudgeCommand(store.document, store.selection, dx, dy);
    if (command !== null) store.execute(command);
    onRefusal(command === null ? nudgeRefusal(store.document, store.selection, dx, dy) : null, "nudge");
  }
  return (
    <div className="flex flex-wrap items-center gap-1 px-1" role="group" aria-label="Move the selection">
      <span className="w-12 text-xs text-muted-foreground">Move</span>
      {NUDGES.map(({ name, dx, dy, Icon }) => (
        <OptionButton
          key={name}
          label={`Move ${name.toLowerCase()} ${NUDGE_STEP} px`}
          shortcut={arrowGlyph(name)}
          disabled={blocked}
          testId={`precision-nudge-${name.toLowerCase()}`}
          onPress={() => nudge(dx * NUDGE_STEP, dy * NUDGE_STEP)}
        >
          <Icon className="size-4" aria-hidden="true" />
        </OptionButton>
      ))}
      <span className="text-xs text-muted-foreground">Shift+arrows: {NUDGE_STEP_FAR} px</span>
    </div>
  );
}

function ArrangeRow({
  store,
  blocked,
  distributable,
  onRefusal,
}: {
  readonly store: AnnotatorStore;
  readonly blocked: string | null;
  readonly distributable: boolean;
  readonly onRefusal: Explain;
}): JSX.Element {
  function align(edge: AlignEdge): void {
    const command = alignCommand(store.document, store.selection, edge);
    if (command !== null) store.execute(command);
    onRefusal(command === null ? alignRefusal(store.document, store.selection, edge) : null, "arrange");
  }
  function distribute(axis: DistributeAxis): void {
    const command = distributeCommand(store.document, store.selection, axis);
    if (command !== null) store.execute(command);
    onRefusal(command === null ? distributeRefusal(store.document, store.selection, axis) : null, "arrange");
  }
  return (
    <div className="flex flex-col gap-2" role="group" aria-label="Align and distribute the selection">
      <div className="flex flex-wrap items-center gap-1 px-1">
        <span className="w-12 text-xs text-muted-foreground">Align</span>
        {ALIGNS.map(({ edge, label, Icon }) => (
          <OptionButton key={edge} label={label} disabled={blocked} testId={`precision-align-${edge}`} onPress={() => align(edge)}>
            <Icon className="size-4" aria-hidden="true" />
          </OptionButton>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-1 px-1">
        <span className="w-12 text-xs text-muted-foreground">Space</span>
        {DISTRIBUTES.map(({ axis, label, Icon }) => (
          <OptionButton
            key={axis}
            label={label}
            disabled={blocked ?? (distributable ? null : precisionMessage("too-few-selected", "arrange"))}
            testId={`precision-distribute-${axis}`}
            onPress={() => distribute(axis)}
          >
            <Icon className="size-4" aria-hidden="true" />
          </OptionButton>
        ))}
      </div>
    </div>
  );
}

function RotateRow({ store, blocked, onRefusal }: { readonly store: AnnotatorStore; readonly blocked: string | null; readonly onRefusal: Explain }): JSX.Element {
  const [step, setStep] = useState<number>(ROTATE_STEPS[1]);
  function rotate(direction: -1 | 1): void {
    const command = rotateByStepCommand(store.document, store.selection, direction, step);
    if (command !== null) store.execute(command);
    onRefusal(command === null ? rotateByStepRefusal(store.document, store.selection, direction, step) : null, "rotate");
  }
  return (
    <div className="flex flex-wrap items-center gap-1 px-1" role="group" aria-label="Rotate the selection">
      <span className="w-12 text-xs text-muted-foreground">Rotate</span>
      <OptionButton label={`Rotate ${step}° counter-clockwise`} disabled={blocked} testId="precision-rotate-ccw" onPress={() => rotate(-1)}>
        <RotateCcw className="size-4" aria-hidden="true" />
      </OptionButton>
      <OptionButton label={`Rotate ${step}° clockwise`} disabled={blocked} testId="precision-rotate-cw" onPress={() => rotate(1)}>
        <RotateCw className="size-4" aria-hidden="true" />
      </OptionButton>
      <ToggleGroup
        type="single"
        variant="outline"
        size="sm"
        value={String(step)}
        onValueChange={(value) => {
          if (value !== "") setStep(Number(value));
        }}
        aria-label="Rotate step"
        data-testid="precision-rotate-step"
      >
        {ROTATE_STEPS.map((degrees) => (
          <ToggleGroupItem key={degrees} value={String(degrees)} className="h-8 min-w-9 px-2 text-xs" aria-label={`${degrees}° step`}>
            {degrees}°
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
    </div>
  );
}

function MergeRow({
  store,
  document,
  first,
  second,
  readOnly,
}: {
  readonly store: AnnotatorStore;
  readonly document: AnnotationDocument;
  readonly first: string;
  readonly second: string;
  readonly readOnly: boolean;
}): JSX.Element {
  const refused = mergePolygonsRefusal(document, first, second);
  return (
    <div className="flex flex-col gap-1 px-1" role="group" aria-label="Merge the two polygons">
      <OptionButton
        label="Merge the two polygons along their shared edge"
        disabled={readOnly ? VIEWING_ONLY : refused === null ? null : precisionMessage(refused, "merge")}
        testId="precision-merge"
        onPress={() => {
          const command = mergePolygonsCommand(store.document, first, second);
          if (command === null) return;
          store.execute(command);
          store.select(selectOnly(first));
        }}
      >
        <Merge className="size-4" aria-hidden="true" />
        <span className="text-xs">Merge</span>
      </OptionButton>
      {refused !== null && !readOnly && (
        <p className="text-xs text-muted-foreground" data-testid="precision-merge-reason" data-refusal={refused}>
          {precisionMessage(refused, "merge")}
        </p>
      )}
    </div>
  );
}

function arrowGlyph(name: "Left" | "Right" | "Up" | "Down"): string {
  return { Left: "←", Right: "→", Up: "↑", Down: "↓" }[name];
}

/** Shown to two decimals; the field commits what is typed, never the rounding. */
function shown(value: number): string {
  return String(Math.round(value * 100) / 100);
}

function parsed(text: string): number {
  return text.trim() === "" ? Number.NaN : Number(text.trim());
}

interface FieldSpec<K extends string> {
  readonly key: K;
  readonly label: string;
  readonly unit: string;
}

/**
 * One row of typed fields over a geometry. A field holds a draft while it is
 * being typed; Enter or leaving the field commits it, Escape puts it back. A
 * refused value stays in the field with the reason under the row.
 */
function NumericFields<K extends string>({
  legend,
  specs,
  values,
  readOnly,
  testPrefix,
  refusalOf,
  commandOf,
  store,
  context,
}: {
  readonly legend: string;
  readonly specs: readonly FieldSpec<K>[];
  readonly values: Readonly<Record<K, number>>;
  readonly readOnly: boolean;
  readonly testPrefix: string;
  readonly refusalOf: (values: Readonly<Record<K, number>>) => PrecisionRefusal | null;
  readonly commandOf: (values: Readonly<Record<K, number>>) => ReturnType<typeof setBboxCommand>;
  readonly store: AnnotatorStore;
  readonly context: PrecisionContext;
}): JSX.Element {
  const [drafts, setDrafts] = useState<Partial<Record<K, string>>>({});
  const [error, setError] = useState<{ readonly key: K; readonly code: PrecisionRefusal } | null>(null);
  const errorId = useId();
  // In the w-64 panel a long label beside two columns leaves too little room for the value.
  const longLabels = specs.some((spec) => spec.label.length > 1);

  function revert(key: K): void {
    setDrafts((now) => {
      const next = { ...now };
      delete next[key];
      return next;
    });
    if (error?.key === key) setError(null);
  }

  function commit(key: K): void {
    const draft = drafts[key];
    if (draft === undefined || readOnly) return;
    const next = { ...values, [key]: parsed(draft) };
    const refused = refusalOf(next);
    if (refused === null) {
      const command = commandOf(next);
      if (command !== null) store.execute(command);
      revert(key);
      return;
    }
    if (refused === "unchanged") {
      revert(key);
      return;
    }
    setError({ key, code: refused });
  }

  function onKeyDown(key: K, event: KeyboardEvent<HTMLInputElement>): void {
    if (event.key === "Enter") {
      event.preventDefault();
      commit(key);
    } else if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      revert(key);
    }
  }

  return (
    <fieldset className="flex flex-col gap-1 px-1" data-testid={`${testPrefix}-fields`}>
      <legend className="mb-1 text-xs text-muted-foreground">{legend}</legend>
      <div className={cn("grid gap-x-2 gap-y-1", longLabels ? "grid-cols-1" : "grid-cols-2")}>
        {specs.map(({ key, label, unit }) => {
          const invalid = error?.key === key;
          return (
            <label key={key} className="flex items-center gap-1 text-xs">
              <span className={cn("shrink-0 text-muted-foreground", longLabels ? "w-14" : "w-3")}>{label}</span>
              <Input
                type="text"
                inputMode="decimal"
                className="h-8 min-w-0 flex-1 px-1.5 text-xs tabular-nums"
                value={drafts[key] ?? shown(values[key])}
                readOnly={readOnly}
                aria-invalid={invalid || undefined}
                aria-describedby={invalid ? errorId : undefined}
                data-testid={`${testPrefix}-${key}`}
                onChange={(event) => {
                  const text = event.target.value;
                  setDrafts((now) => ({ ...now, [key]: text }));
                  if (error?.key === key) setError(null);
                }}
                onKeyDown={(event) => onKeyDown(key, event)}
                onBlur={() => commit(key)}
              />
              <span className="w-4 shrink-0 text-muted-foreground">{unit}</span>
            </label>
          );
        })}
      </div>
      {error !== null && (
        <p id={errorId} className="text-xs text-destructive" role="alert" data-testid={`${testPrefix}-error`} data-refusal={error.code}>
          {precisionMessage(error.code, context)}
        </p>
      )}
    </fieldset>
  );
}

type BboxKey = "x" | "y" | "width" | "height";

const BBOX_SPECS: readonly FieldSpec<BboxKey>[] = [
  { key: "x", label: "X", unit: "px" },
  { key: "y", label: "Y", unit: "px" },
  { key: "width", label: "W", unit: "px" },
  { key: "height", label: "H", unit: "px" },
];

function BboxForm({
  store,
  annotation,
  geometry,
  readOnly,
}: {
  readonly store: AnnotatorStore;
  readonly annotation: Annotation;
  readonly geometry: BboxGeometry;
  readonly readOnly: boolean;
}): JSX.Element {
  const { width: imageWidth, height: imageHeight } = store.document.asset;
  const check = bboxFromFields(geometry, store.document.asset);
  const outside = !check.ok && check.reason === "out-of-frame";
  return (
    <>
      <NumericFields<BboxKey>
        legend={`Box, image pixels (image ${imageWidth} × ${imageHeight})`}
        specs={BBOX_SPECS}
        values={{ x: geometry.x, y: geometry.y, width: geometry.width, height: geometry.height }}
        readOnly={readOnly}
        testPrefix="precision-bbox"
        refusalOf={(fields) => setBboxRefusal(store.document, annotation.id, fields)}
        commandOf={(fields) => setBboxCommand(store.document, annotation.id, fields)}
        store={store}
        context="bbox"
      />
      {outside && <p className="px-1 text-xs text-muted-foreground">This box already reaches past the image edge.</p>}
    </>
  );
}

type ObbKey = "cx" | "cy" | "width" | "height" | "angleDegrees";

const OBB_SPECS: readonly FieldSpec<ObbKey>[] = [
  { key: "cx", label: "Centre X", unit: "px" },
  { key: "cy", label: "Centre Y", unit: "px" },
  { key: "width", label: "W", unit: "px" },
  { key: "height", label: "H", unit: "px" },
  { key: "angleDegrees", label: "Angle", unit: "°" },
];

function ObbForm({
  store,
  annotation,
  geometry,
  readOnly,
}: {
  readonly store: AnnotatorStore;
  readonly annotation: Annotation;
  readonly geometry: ObbGeometry;
  readonly readOnly: boolean;
}): JSX.Element {
  return (
    <>
      <NumericFields<ObbKey>
        legend="Rotated box, image pixels and degrees"
        specs={OBB_SPECS}
        values={obbFields(geometry)}
        readOnly={readOnly}
        testPrefix="precision-obb"
        refusalOf={(fields) => setObbRefusal(store.document, annotation.id, fields)}
        commandOf={(fields) => setObbCommand(store.document, annotation.id, fields)}
        store={store}
        context="obb"
      />
      <p className="px-1 text-xs text-muted-foreground" data-testid="precision-obb-canonical">
        Stored canonical: width is the longer side, angle from −90° to 90°. A height above the width swaps them and turns
        the angle 90°.
      </p>
    </>
  );
}

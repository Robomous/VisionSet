/**
 * The panel's poses: one row per person in draw order, the selected one opened
 * into what it is — class, joints placed, who made it and how, and the model's
 * confidence for the whole person — and its joints by name, each with its
 * visibility. Where a model or an import made any, a review keeps the ones
 * ticked and discards the rest.
 *
 * Confidence and visibility are different facts and never share a control: a
 * model's score is the annotation's, read-only; a joint's visibility is the
 * joint's, and a person corrects it here. A discard is an ordinary edit of the
 * pose document: one undo step, saved with the frame like any delete.
 */

import { useState, type JSX } from "react";
import { CircleDashed, Crosshair, Eye, EyeClosed, EyeOff, Lock, Trash2 } from "lucide-react";
import { Button, Checkbox, ToggleGroup, ToggleGroupItem, cn } from "@robomous/ui-core";
import { VERTEX_VISIBILITY, type AnnotationSchema, type VertexVisibility } from "@visionset/annotator";
import { classColor } from "../palette";

import { keepCanvasFocus } from "./keepCanvasFocus";
import type { JointRow, PoseRow, PoseWorkspace } from "./poseWorkspace";
import { NOT_RECORDED, recordLines } from "./objectRowModel";
import { RowLine } from "./ObjectRows";

const STATE_WORDS: Readonly<Record<VertexVisibility, string>> = {
  [VERTEX_VISIBILITY.VISIBLE]: "Visible",
  [VERTEX_VISIBILITY.OCCLUDED]: "Occluded",
  [VERTEX_VISIBILITY.UNLABELED]: "Unlabeled",
};

const STATE_VALUES: Readonly<Record<string, VertexVisibility>> = {
  visible: VERTEX_VISIBILITY.VISIBLE,
  occluded: VERTEX_VISIBILITY.OCCLUDED,
  unlabeled: VERTEX_VISIBILITY.UNLABELED,
};

function stateValue(state: VertexVisibility): string {
  if (state === VERTEX_VISIBILITY.OCCLUDED) return "occluded";
  if (state === VERTEX_VISIBILITY.UNLABELED) return "unlabeled";
  return "visible";
}

function madeBy(row: PoseRow): string {
  const { provenance } = row.annotation;
  if (provenance === "model") return "A model (proposal)";
  if (provenance === "import") return "Imported";
  return "Placed by a person";
}

function jointsWords(row: PoseRow): string {
  return `${row.placed}/${row.annotation.geometry.points.length} joints`;
}

export function PoseSection({
  poses,
  schema,
  readOnly,
  hiddenIds,
  onHiddenChange,
  onPlaceJoint,
}: {
  readonly poses: PoseWorkspace;
  readonly schema: AnnotationSchema;
  readonly readOnly: boolean;
  readonly hiddenIds: ReadonlySet<string>;
  readonly onHiddenChange: (hidden: ReadonlySet<string>) => void;
  /** Arm the keypoints tool for this pose's class, so the next press places this joint. */
  readonly onPlaceJoint: (row: PoseRow, slot: number) => void;
}): JSX.Element | null {
  const [discarding, setDiscarding] = useState<ReadonlySet<string>>(() => new Set());
  if (poses.rows.length === 0) return null;
  const reviewable = poses.rows.filter((row) => row.reviewable);
  const toDiscard = reviewable.filter((row) => discarding.has(row.annotation.id));
  const colorOf = (labelClass: string): string =>
    classColor(
      schema.classes.find((one) => one.name === labelClass),
      labelClass,
    );

  return (
    // Scrolls inside itself, and gives way before the regions above it: a person's
    // seventeen joints must not push the panel past the window.
    <section
      className="flex max-h-[45%] min-h-24 shrink flex-col gap-1 overflow-y-auto px-2 py-2 [scrollbar-width:thin]"
      aria-label="Poses"
      data-testid="pose-section"
    >
      <h3 className="flex items-baseline gap-1.5 px-1 text-xs font-medium text-muted-foreground">
        Poses <span className="tabular-nums">{poses.rows.length}</span>
      </h3>
      <ul className="flex flex-col">
        {poses.rows.map((row) => {
          const { id } = row.annotation;
          const selected = poses.selected?.annotation.id === id;
          const hidden = hiddenIds.has(id);
          return (
            <li
              key={id}
              data-testid={`pose-row-${row.number}`}
              data-selected={selected || undefined}
              className={cn("rounded-md", selected && "bg-accent/60")}
            >
              <div className="flex items-center gap-1">
                {row.reviewable && !readOnly && (
                  <Checkbox
                    aria-label={`Keep person ${row.number}`}
                    data-testid={`pose-keep-${row.number}`}
                    className="ml-1"
                    checked={!discarding.has(id)}
                    onCheckedChange={(checked) =>
                      setDiscarding((now) => {
                        const next = new Set(now);
                        if (checked === true) next.delete(id);
                        else next.add(id);
                        return next;
                      })
                    }
                  />
                )}
                <button
                  type="button"
                  className="min-w-0 flex-1 rounded-md text-left outline-none focus-visible:ring-2 focus-visible:ring-ring/40"
                  aria-pressed={selected}
                  aria-label={`Person ${row.number}, ${row.annotation.label_class}${row.locked === null ? "" : `, locked: ${row.locked}`}`}
                  onMouseDown={keepCanvasFocus}
                  onClick={() => poses.select(selected ? null : { id, slot: null })}
                >
                  <RowLine
                    number={row.number}
                    color={colorOf(row.annotation.label_class)}
                    labelClass={row.annotation.label_class}
                    words={`${jointsWords(row)}${row.reviewable ? ` · ${row.annotation.provenance === "model" ? "model" : "imported"}` : ""}`}
                    wordsTestId={`pose-words-${row.number}`}
                    selected={selected}
                    hidden={hidden}
                    status={
                      row.locked === null ? null : <Lock className="size-3.5 shrink-0 text-muted-foreground" aria-label={row.locked} />
                    }
                  />
                </button>
                <Button
                  variant="ghost"
                  size="icon"
                  className="size-6 shrink-0"
                  aria-label={hidden ? `Show person ${row.number}` : `Hide person ${row.number}`}
                  data-testid={`pose-visibility-${row.number}`}
                  onMouseDown={keepCanvasFocus}
                  onClick={() => {
                    const next = new Set(hiddenIds);
                    if (hidden) next.delete(id);
                    else next.add(id);
                    onHiddenChange(next);
                  }}
                >
                  {hidden ? <EyeOff className="size-3.5" aria-hidden="true" /> : <Eye className="size-3.5" aria-hidden="true" />}
                </Button>
              </div>
              {selected && (
                <PoseInspector poses={poses} row={row} readOnly={readOnly} onPlaceJoint={onPlaceJoint} />
              )}
            </li>
          );
        })}
      </ul>
      {reviewable.length > 0 && !readOnly && (
        <div className="flex flex-col gap-1.5 rounded-md px-1 pt-1 text-xs text-muted-foreground" data-testid="pose-review">
          <p>
            {reviewable.length === 1 ? "1 person" : `${reviewable.length} people`} came from a model or an import. Correct the joints you keep;
            untick the ones to throw away.
          </p>
          <Button
            variant="outline"
            size="sm"
            className="h-7 w-fit"
            data-testid="pose-review-apply"
            aria-disabled={toDiscard.length === 0 || undefined}
            onMouseDown={keepCanvasFocus}
            onClick={() => {
              if (toDiscard.length === 0) return;
              poses.keepOnly(new Set(reviewable.filter((row) => !discarding.has(row.annotation.id)).map((row) => row.annotation.id)));
              setDiscarding(new Set());
            }}
          >
            {toDiscard.length === 0 ? "Discard unticked" : `Keep ${reviewable.length - toDiscard.length}, discard ${toDiscard.length}`}
          </Button>
        </div>
      )}
    </section>
  );
}

function PoseInspector({
  poses,
  row,
  readOnly,
  onPlaceJoint,
}: {
  readonly poses: PoseWorkspace;
  readonly row: PoseRow;
  readonly readOnly: boolean;
  readonly onPlaceJoint: (row: PoseRow, slot: number) => void;
}): JSX.Element {
  const { annotation } = row;
  const record = recordLines(annotation);
  const editable = !readOnly && row.locked === null;
  return (
    <div className="flex flex-col gap-1.5 pr-2 pb-2 pl-[50px] text-[11px]" data-testid="pose-inspector">
      <dl className="grid grid-cols-[4.75rem_minmax(0,1fr)] gap-x-2 gap-y-0.5">
        <dt className="text-muted-foreground">Class</dt>
        <dd className="min-w-0 truncate text-foreground/90">{annotation.label_class}</dd>
        <dt className="text-muted-foreground">Joints</dt>
        <dd className="min-w-0 truncate text-foreground/90" data-testid="pose-inspector-joints">
          {row.placed} of {annotation.geometry.points.length} placed
        </dd>
        {poses.selectedSlot !== null && row.joints?.[poses.selectedSlot] !== undefined && (
          <>
            <dt className="text-muted-foreground">Joint</dt>
            <dd className="min-w-0 truncate text-foreground/90" data-testid="pose-inspector-joint">
              {row.joints[poses.selectedSlot]!.name} · {STATE_WORDS[row.joints[poses.selectedSlot]!.state]}
            </dd>
          </>
        )}
        <dt className="text-muted-foreground">Made by</dt>
        <dd className="min-w-0 text-foreground/90" data-testid="pose-inspector-provenance">
          {madeBy(row)}
        </dd>
        {annotation.provenance === "model" && (
          <>
            <dt className="text-muted-foreground">Confidence</dt>
            <dd className="min-w-0 text-foreground/90" data-testid="pose-inspector-confidence">
              {annotation.confidence === null ? NOT_RECORDED : `${annotation.confidence.toFixed(2)} for the person`}
            </dd>
          </>
        )}
        {record?.map((line) => (
          <div key={line.term} className="contents">
            <dt className="text-muted-foreground">{line.term}</dt>
            <dd className={cn("min-w-0 truncate", line.value === NOT_RECORDED ? "text-muted-foreground" : "text-foreground/90")}>{line.value}</dd>
          </div>
        ))}
      </dl>
      {row.locked !== null && (
        <p className="flex items-start gap-1.5 text-muted-foreground" data-testid="pose-inspector-locked">
          <Lock className="mt-px size-3 shrink-0" aria-hidden="true" />
          {row.locked}
        </p>
      )}
      {row.joints !== null && (
        <ol className="-ml-8 flex flex-col gap-0.5" aria-label="Joints" data-testid="pose-joints">
          {row.joints.map((joint) => (
            <JointLine
              key={joint.slot}
              joint={joint}
              selected={poses.selectedSlot === joint.slot}
              placingNext={poses.placing?.id === annotation.id && poses.placing.slot === joint.slot}
              editable={editable}
              onSelect={() => poses.select({ id: annotation.id, slot: joint.slot })}
              onState={(state) => poses.setVisibility(annotation.id, joint.slot, state)}
              onPlace={() => onPlaceJoint(row, joint.slot)}
            />
          ))}
        </ol>
      )}
      {!readOnly && (
        <Button
          variant="ghost"
          size="sm"
          className="h-7 w-fit gap-1.5 px-1.5 text-xs text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
          data-testid="pose-delete"
          onMouseDown={keepCanvasFocus}
          onClick={() => poses.remove([annotation.id])}
        >
          <Trash2 className="size-3.5" aria-hidden="true" />
          {row.reviewable ? "Reject this person" : "Delete person"}
        </Button>
      )}
    </div>
  );
}

function JointLine({
  joint,
  selected,
  placingNext,
  editable,
  onSelect,
  onState,
  onPlace,
}: {
  readonly joint: JointRow;
  readonly selected: boolean;
  readonly placingNext: boolean;
  readonly editable: boolean;
  readonly onSelect: () => void;
  readonly onState: (state: VertexVisibility) => void;
  readonly onPlace: () => void;
}): JSX.Element {
  const unlabeled = joint.state === VERTEX_VISIBILITY.UNLABELED;
  return (
    <li
      className={cn("flex min-w-0 items-center gap-1.5 rounded-[5px] px-1 py-0.5", selected && "bg-background ring-1 ring-foreground/10")}
      data-testid={`pose-joint-${joint.slot}`}
      data-state={stateValue(joint.state)}
      data-selected={selected || undefined}
    >
      <button
        type="button"
        className="flex min-w-0 flex-1 items-baseline gap-1.5 rounded-sm text-left outline-none focus-visible:ring-2 focus-visible:ring-ring/40"
        aria-pressed={selected}
        aria-label={`${joint.name}, ${STATE_WORDS[joint.state].toLowerCase()}`}
        onMouseDown={keepCanvasFocus}
        onClick={onSelect}
      >
        <span className="w-4 shrink-0 text-right font-mono tabular-nums text-muted-foreground">{joint.slot + 1}</span>
        <span className={cn("min-w-0 truncate", unlabeled ? "text-muted-foreground" : "text-foreground/90", selected && "font-medium")}>
          {joint.name}
        </span>
      </button>
      {unlabeled ? (
        <Button
          variant="ghost"
          size="icon"
          className={cn("size-6 shrink-0 text-muted-foreground", placingNext && "bg-accent text-accent-foreground")}
          data-testid={`pose-joint-place-${joint.slot}`}
          aria-disabled={!editable || undefined}
          aria-pressed={placingNext}
          aria-label={placingNext ? `${joint.name} is placed by the next press` : `Place ${joint.name}`}
          title={placingNext ? "The next press places this joint" : `Place ${joint.name} on the image`}
          onMouseDown={keepCanvasFocus}
          onClick={() => {
            if (editable) onPlace();
          }}
        >
          <Crosshair className="size-3.5" aria-hidden="true" />
        </Button>
      ) : null}
      <ToggleGroup
        type="single"
        value={stateValue(joint.state)}
        onValueChange={(next) => {
          const state = STATE_VALUES[next];
          if (state !== undefined) onState(state);
        }}
        disabled={!editable}
        aria-label={`${joint.name} visibility`}
        data-testid={`pose-joint-state-${joint.slot}`}
        spacing={0.5}
        className="h-6 shrink-0 rounded-md bg-muted p-0.5"
      >
        {(["visible", "occluded", "unlabeled"] as const).map((value) => {
          const refusesPosition = unlabeled && value !== "unlabeled";
          return (
            <ToggleGroupItem
              key={value}
              value={value}
              disabled={!editable || refusesPosition}
              data-testid={`pose-joint-${joint.slot}-${value}`}
              title={refusesPosition ? `Place ${joint.name} on the image first` : STATE_WORDS[STATE_VALUES[value]!]}
              aria-label={`${joint.name}: ${value}`}
              className="h-5 w-6 min-w-0 rounded-[4px] px-0 text-muted-foreground hover:bg-transparent hover:text-foreground data-[state=on]:bg-background data-[state=on]:text-foreground data-[state=on]:shadow-xs data-[state=on]:ring-1 data-[state=on]:ring-foreground/10"
            >
              {value === "visible" ? (
                <Eye className="size-3" aria-hidden="true" />
              ) : value === "occluded" ? (
                <EyeClosed className="size-3" aria-hidden="true" />
              ) : (
                <CircleDashed className="size-3" aria-hidden="true" />
              )}
            </ToggleGroupItem>
          );
        })}
      </ToggleGroup>
    </li>
  );
}

/**
 * The panel's masks: one row per mask in draw order, the selected one opened
 * into what it is — class, state, who made it and how — and, where a model or
 * an import made any, a review that keeps the ones ticked and discards the rest.
 *
 * A discard is an ordinary edit of the mask document: one undo step, saved
 * with the frame like any delete. Keeping a mask changes nothing about it; a
 * model's mask stays the model's, corrected or not.
 */

import { useState, type JSX } from "react";
import { Eye, EyeOff, Lock, Trash2 } from "lucide-react";
import { Button, Checkbox, cn } from "@robomous/ui-core";
import type { AnnotationSchema } from "@visionset/annotator";
import { classColor } from "../palette";

import { keepCanvasFocus } from "./keepCanvasFocus";
import type { MaskRow, MaskWorkspace } from "./maskWorkspace";
import { NOT_RECORDED, recordLines } from "./objectRowModel";
import { RowLine } from "./ObjectRows";

function stateWords(row: MaskRow): string {
  if (row.area === null) return "Unreadable";
  if (row.empty) return "Empty";
  return `${row.area.toLocaleString()} px`;
}

function madeBy(row: MaskRow): string {
  const { provenance } = row.annotation;
  // The model's own lines follow from `recordLines`.
  if (provenance === "model") return "A model";
  if (provenance === "import") return "Imported";
  return "Painted by a person";
}

export function MaskSection({
  masks,
  schema,
  readOnly,
  hiddenIds,
  onHiddenChange,
}: {
  readonly masks: MaskWorkspace;
  readonly schema: AnnotationSchema;
  readonly readOnly: boolean;
  readonly hiddenIds: ReadonlySet<string>;
  readonly onHiddenChange: (hidden: ReadonlySet<string>) => void;
}): JSX.Element | null {
  const [discarding, setDiscarding] = useState<ReadonlySet<string>>(() => new Set());
  if (masks.rows.length === 0) return null;
  const reviewable = masks.rows.filter((row) => row.reviewable);
  const toDiscard = reviewable.filter((row) => discarding.has(row.annotation.id));
  const colorOf = (labelClass: string): string =>
    classColor(
      schema.classes.find((one) => one.name === labelClass),
      labelClass,
    );

  return (
    <section className="flex shrink-0 flex-col gap-1 px-2 py-2" aria-label="Masks" data-testid="mask-section">
      <h3 className="flex items-baseline gap-1.5 px-1 text-xs font-medium text-muted-foreground">
        Masks <span className="tabular-nums">{masks.rows.length}</span>
      </h3>
      <ul className="flex flex-col">
        {masks.rows.map((row) => {
          const { id } = row.annotation;
          const selected = masks.selected?.annotation.id === id;
          const hidden = hiddenIds.has(id);
          const record = recordLines(row.annotation);
          return (
            <li
              key={id}
              data-testid={`mask-row-${row.number}`}
              data-selected={selected || undefined}
              className={cn("rounded-md", selected && "bg-accent/60")}
            >
              <div className="flex items-center gap-1">
                {row.reviewable && !readOnly && (
                  <Checkbox
                    aria-label={`Keep mask ${row.number}`}
                    data-testid={`mask-keep-${row.number}`}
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
                  aria-label={`Mask ${row.number}, ${row.annotation.label_class}`}
                  onMouseDown={keepCanvasFocus}
                  onClick={() => masks.select(selected ? null : id)}
                >
                  <RowLine
                    number={row.number}
                    color={colorOf(row.annotation.label_class)}
                    labelClass={row.annotation.label_class}
                    words={`${stateWords(row)}${row.reviewable ? ` · ${row.annotation.provenance === "model" ? "model" : "imported"}` : ""}`}
                    wordsTestId={`mask-words-${row.number}`}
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
                  aria-label={hidden ? `Show mask ${row.number}` : `Hide mask ${row.number}`}
                  data-testid={`mask-visibility-${row.number}`}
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
                <div className="flex flex-col gap-1.5 pr-2 pb-2 pl-[50px] text-[11px]" data-testid="mask-inspector">
                  <dl className="grid grid-cols-[4.75rem_minmax(0,1fr)] gap-x-2 gap-y-0.5">
                    <dt className="text-muted-foreground">Class</dt>
                    <dd className="min-w-0 truncate text-foreground/90">{row.annotation.label_class}</dd>
                    <dt className="text-muted-foreground">State</dt>
                    <dd className="min-w-0 truncate text-foreground/90" data-testid="mask-inspector-state">
                      {stateWords(row)}
                      {row.empty && " — kept until you delete it"}
                    </dd>
                    <dt className="text-muted-foreground">Made by</dt>
                    <dd className="min-w-0 text-foreground/90" data-testid="mask-inspector-provenance">
                      {madeBy(row)}
                    </dd>
                    {record?.map((line) => (
                      <div key={line.term} className="contents">
                        <dt className="text-muted-foreground">{line.term}</dt>
                        <dd
                          className={cn("min-w-0 truncate", line.value === NOT_RECORDED ? "text-muted-foreground" : "text-foreground/90")}
                        >
                          {line.value}
                        </dd>
                      </div>
                    ))}
                  </dl>
                  {row.locked !== null && (
                    <p className="flex items-start gap-1.5 text-muted-foreground" data-testid="mask-inspector-locked">
                      <Lock className="mt-px size-3 shrink-0" aria-hidden="true" />
                      {row.locked}
                    </p>
                  )}
                  {!readOnly && (
                    <Button
                      variant="ghost"
                      size="sm"
                      className="h-7 w-fit gap-1.5 px-1.5 text-xs text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
                      data-testid="mask-delete"
                      onMouseDown={keepCanvasFocus}
                      onClick={() => masks.remove([id])}
                    >
                      <Trash2 className="size-3.5" aria-hidden="true" />
                      Delete mask
                    </Button>
                  )}
                </div>
              )}
            </li>
          );
        })}
      </ul>
      {reviewable.length > 0 && !readOnly && (
        <div className="flex flex-col gap-1.5 rounded-md px-1 pt-1 text-xs text-muted-foreground" data-testid="mask-review">
          <p>
            {reviewable.length === 1 ? "1 mask" : `${reviewable.length} masks`} came from a model or an import. Untick the ones to throw
            away.
          </p>
          <Button
            variant="outline"
            size="sm"
            className="h-7 w-fit"
            data-testid="mask-review-apply"
            aria-disabled={toDiscard.length === 0 || undefined}
            onMouseDown={keepCanvasFocus}
            onClick={() => {
              if (toDiscard.length === 0) return;
              masks.keepOnly(new Set(reviewable.filter((row) => !discarding.has(row.annotation.id)).map((row) => row.annotation.id)));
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

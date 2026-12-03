/**
 * The classes a new project starts with, as rows: its colour, its name, what
 * it is drawn as and — folded under the row — its attributes. The colour,
 * *Drawn as* and the attributes are the Classes page's own fields
 * (`ClassFields.tsx`), so a class set up here is the class that page edits.
 *
 * Everything is on screen from the start: the step opens on one empty row —
 * its colour already chosen, *Box* already drawn — under headed columns, and
 * what each column means is in its header's info card rather than in lines
 * under the fields. Nothing appears only once something is typed.
 *
 * Fast entry:
 * - Enter in a name goes to the next row, adding one at the end that takes the
 *   shapes of the row before it and the next colour no class uses.
 * - Pasting a list (lines or commas) into a name makes one class per entry.
 * - Alt+↑ / Alt+↓ move the row; Backspace in an empty name removes it.
 *
 * A row with no name is left out. A clashing name is said under it at once.
 * The last row is never removed, only emptied, so the columns never go away.
 */

import { ListPlus, Plus, Trash2 } from "lucide-react";
import { useState, type ClipboardEvent, type JSX, type KeyboardEvent } from "react";

import { Button, Input, Tooltip, TooltipContent, TooltipTrigger, cn } from "@robomous/ui-core";
import { AttributeGroups, ColourField, DrawnAsField } from "../../patterns/ClassFields";
import { InfoTip } from "../../patterns/InfoTip";
import { swatchOf } from "../../patterns/classFieldsRules";
import { PRESS } from "../addImages/motion";
import type { LabelClassBody, OfferedGeometries } from "../queries";
import { blankClass, insertNames, moved, pastedNames, type DraftClass } from "./newProjectRules";

const ROW = "grid grid-cols-[2rem_minmax(0,1fr)_minmax(0,1.15fr)_2rem_2rem] items-start gap-x-1.5";

function nameFieldId(id: string): string {
  return `new-project-class-${id}`;
}

function focusSoon(id: string): void {
  requestAnimationFrame(() => document.getElementById(id)?.focus());
}

export function ClassRows({
  classes,
  onChange,
  offered,
  clashes,
}: {
  readonly classes: readonly DraftClass[];
  readonly onChange: (next: DraftClass[]) => void;
  readonly offered: OfferedGeometries;
  readonly clashes: ReadonlyMap<string, string>;
}): JSX.Element {
  const [unfolded, setUnfolded] = useState<string | null>(null);
  const named = classes.filter((one) => one.name.trim() !== "").length;

  const add = (after: DraftClass | undefined): void => {
    const row = blankClass(classes, after?.geometries);
    const at = after === undefined ? classes.length : classes.indexOf(after) + 1;
    onChange([...classes.slice(0, at), row, ...classes.slice(at)]);
    focusSoon(nameFieldId(row.id));
  };
  const remove = (one: DraftClass): void => {
    // The last row is emptied rather than removed, so the columns stay on screen.
    if (classes.length === 1) {
      const fresh = blankClass([]);
      onChange([fresh]);
      focusSoon(nameFieldId(fresh.id));
      return;
    }
    const at = classes.indexOf(one);
    const rest = classes.filter((row) => row.id !== one.id);
    onChange(rest);
    const neighbour = rest[Math.max(0, at - 1)];
    if (neighbour !== undefined) focusSoon(nameFieldId(neighbour.id));
  };

  return (
    <div className="flex flex-col">
      {/* Above the rows: how many classes there are, and the way to add one — where the eye starts, not under a list that grows. */}
      <div className="flex items-center justify-between gap-3 pb-2">
        <span className="text-xs text-muted-foreground tabular-nums" aria-live="polite">
          {named === 0 ? "No classes yet" : `${named} ${named === 1 ? "class" : "classes"}`}
        </span>
        <Button type="button" variant="outline" size="sm" className={PRESS} data-testid="new-project-add-class" onClick={() => add(classes.at(-1))}>
          <Plus data-icon="inline-start" aria-hidden="true" />
          Add class
        </Button>
      </div>
      {/* The columns' names, each with what it means in its info card. Over the swatch and the name together: a class is both. */}
      <div className={cn(ROW, "items-center pb-0.5 text-xs font-medium text-muted-foreground")}>
        <ColumnHead className="col-span-2" label="Class" about="About classes">
          Something you&apos;ll label, like “car”, and the colour its labels are drawn in — press the swatch to change it. Names are unique, ignoring case. Paste a list (car, bus, bicycle) to add several at once.
        </ColumnHead>
        <ColumnHead label="Drawn as" about="About shapes">
          The shapes a label of this class can be drawn with — a box, a polygon, a tag on the whole image. Choose one or more.
        </ColumnHead>
      </div>
      <ul className="flex flex-col" aria-label="Classes" data-testid="new-project-classes">
        {classes.map((one, at) => (
          <ClassRow
            key={one.id}
            one={one}
            at={at}
            classes={classes}
            offered={offered}
            clash={clashes.get(one.id) ?? null}
            unfolded={unfolded === one.id}
            onToggle={() => setUnfolded((was) => (was === one.id ? null : one.id))}
            onChange={(next) => onChange(classes.map((row) => (row.id === one.id ? { ...next, id: one.id } : row)))}
            onReplace={onChange}
            onAdd={() => add(one)}
            onRemove={() => remove(one)}
          />
        ))}
      </ul>
    </div>
  );
}

/** A column's name on the fields' own text edge, and its info card. */
function ColumnHead({ label, about, className, children }: { readonly label: string; readonly about: string; readonly className?: string; readonly children: string | JSX.Element | readonly (string | JSX.Element)[] }): JSX.Element {
  return (
    <span className={cn("flex min-w-0 items-center gap-0.5 pl-2.25", className)}>
      <span className="truncate">{label}</span>
      <InfoTip label={about}>{children}</InfoTip>
    </span>
  );
}

interface ClassRowProps {
  readonly one: DraftClass;
  readonly at: number;
  readonly classes: readonly DraftClass[];
  readonly offered: OfferedGeometries;
  readonly clash: string | null;
  readonly unfolded: boolean;
  readonly onToggle: () => void;
  readonly onChange: (next: LabelClassBody) => void;
  readonly onReplace: (next: DraftClass[]) => void;
  readonly onAdd: () => void;
  readonly onRemove: () => void;
}

function ClassRow({ one, at, classes, offered, clash, unfolded, onToggle, onChange, onReplace, onAdd, onRemove }: ClassRowProps): JSX.Element {
  const field = nameFieldId(one.id);
  const label = one.name.trim() === "" ? `class ${at + 1}` : one.name.trim();
  const slot = `new-${at}`;
  const attributes = one.attributes ?? [];

  function onKey(event: KeyboardEvent<HTMLInputElement>): void {
    if (event.nativeEvent.isComposing) return;
    if (event.key === "Enter" && !event.metaKey && !event.ctrlKey) {
      event.preventDefault();
      const next = classes[at + 1];
      if (next === undefined) onAdd();
      else document.getElementById(nameFieldId(next.id))?.focus();
    } else if (event.altKey && (event.key === "ArrowUp" || event.key === "ArrowDown")) {
      event.preventDefault();
      onReplace(moved(classes, one.id, event.key === "ArrowUp" ? -1 : 1));
      focusSoon(field);
    } else if (event.key === "Backspace" && one.name === "" && attributes.length === 0) {
      event.preventDefault();
      onRemove();
    }
  }

  function onPaste(event: ClipboardEvent<HTMLInputElement>): void {
    const names = pastedNames(event.clipboardData.getData("text"));
    if (names.length < 2) return;
    event.preventDefault();
    const next = insertNames(classes, at, names);
    onReplace(next);
    const last = next[at + names.length - 1];
    if (last !== undefined) focusSoon(nameFieldId(last.id));
  }

  return (
    <li className="flex flex-col py-1" data-testid="new-project-class">
      <div className={ROW}>
        <ColourField declared={one} slot={slot} swatch={swatchOf(one, at)} disabled={false} label={`Colour of ${label}`} onChange={onChange} />
        <div className="flex min-w-0 flex-col gap-1">
          <Input
            id={field}
            data-testid={`class-name-${slot}`}
            value={one.name}
            placeholder={at === 0 ? "car" : "Class name"}
            autoComplete="off"
            spellCheck={false}
            aria-label={`Name of class ${at + 1}`}
            aria-invalid={clash !== null || undefined}
            aria-describedby={clash === null ? undefined : `${field}-clash`}
            onChange={(event) => onChange({ ...one, name: event.target.value })}
            onKeyDown={onKey}
            onPaste={onPaste}
          />
          {clash !== null && (
            <p id={`${field}-clash`} className="text-xs text-pretty text-destructive">
              {clash}
            </p>
          )}
        </div>
        <DrawnAsField declared={one} offered={offered} slot={slot} disabled={false} onChange={onChange} />
        <Tooltip>
          <TooltipTrigger asChild>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              className={cn("relative text-muted-foreground hover:text-foreground", PRESS, unfolded && "bg-muted text-foreground")}
              aria-label={attributes.length === 0 ? `Attributes of ${label}: none` : `Attributes of ${label}: ${attributes.length}`}
              aria-expanded={unfolded}
              data-testid={`class-attributes-${slot}`}
              onClick={onToggle}
            >
              <ListPlus aria-hidden="true" />
              {attributes.length > 0 && (
                <span aria-hidden="true" className="absolute -top-0.5 -right-0.5 grid size-4 place-items-center rounded-full bg-foreground text-[10px] font-medium text-background tabular-nums">
                  {attributes.length}
                </span>
              )}
            </Button>
          </TooltipTrigger>
          {/* What the button opens, said where it is: optional fields every label of the class carries. */}
          <TooltipContent side="top" className="max-w-64 flex-col items-start gap-1 px-3 py-2.5 text-left">
            <span className="font-medium">{attributes.length === 0 ? "Attributes · none yet" : `Attributes · ${attributes.length}`}</span>
            <span className="text-pretty text-background/70">Optional fields every label of {label} carries, like “occluded” or “parked”. Add them now or later on the Classes page.</span>
          </TooltipContent>
        </Tooltip>
        <Button type="button" variant="ghost" size="icon" className={cn("text-muted-foreground hover:text-foreground", PRESS)} aria-label={`Remove ${label}`} onClick={onRemove}>
          <Trash2 aria-hidden="true" />
        </Button>
      </div>
      {unfolded && (
        // The Classes page's own attributes section, as its class sheet draws it — plain surface,
        // the sheet's side inset — framed by a hairline so it stays with its row.
        <div className="mt-1.5 mb-1 ml-[2.375rem] overflow-hidden rounded-lg border border-border md:px-2 [&>section]:border-t-0">
          <AttributeGroups attributes={attributes} previous={null} slot={slot} disabled={false} onChange={(next) => onChange({ ...one, attributes: next })} />
        </div>
      )}
    </li>
  );
}

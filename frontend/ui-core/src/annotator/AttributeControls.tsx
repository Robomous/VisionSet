/**
 * The attributes a class declares, as controls for one annotation — the body of the
 * attributes form (`AttributesForm`).
 *
 * ## What it decides, and what it does not
 *
 * It renders the four kinds the core knows (`ATTRIBUTE_KINDS`) and reports a change as
 * *one attribute, one value* — or `null`, which removes the key. It never writes: the
 * panel turns each change into `replaceAnnotationCommand`, so an edit is one history
 * entry and undo takes it back exactly as it takes back a class reassignment.
 *
 * ## One field per line, a label column and a control
 *
 * The form is wide enough for a 6.5rem label column and a control that shows the longest
 * option whole, so no field is squeezed beside its label. A select is a dropdown — or
 * segments, when there are at most three options each of at most eight characters
 * (`segmentable`) and so each reads whole; a boolean is a switch that says *Yes*, *No* or
 * *Not set*; a number is an input; a string is a textarea that grows to show all of itself.
 * Once a select, a number or a string has a value, a clear button beside it removes it.
 *
 * **Required is information, not a gate.** A required attribute with no value carries a
 * small warning dot beside its name, and nothing is disabled or refused because of it —
 * the kernel answers `MissingRequiredAttribute` on write, and a client that pre-validated
 * would be a second spelling of the rule (`ui-capabilities`). A required value can be
 * cleared like any other.
 *
 * ## Absent and false
 *
 * The kernel's required rule is key *presence*, and `draft.ts` seeds a declared
 * default — `false` included — as a key. So `false` is a value here too: a switch turned
 * off writes `false`, never removes the key, and a required boolean somebody
 * switched off has been answered. *Not set* is only what an absent key says. Only a select,
 * a number or a string can be cleared, and clearing removes the key, because the wire's
 * `AttributeValue` has no null and an empty string is not "no answer".
 *
 * ## A text region
 *
 * When the class designates text, the transcription leads the form, then the *Unreadable*
 * switch (a boolean legibility attribute, inverted: on writes `false`), then the rest as
 * declared. The transcription field is the one string whose empty commit is a value: typing
 * and then emptying the field writes `""`, a reading that says nothing, while the clear button
 * removes the key, which says the region is not read yet. A line under the field names which
 * of the two, or *Unreadable*, the region is in. Unreadable never writes or clears the
 * transcription. A select legibility is not interpreted and stays an ordinary select.
 *
 * ## The keyboard
 *
 * The canvas reads its shortcuts off its own focus root, which this form is outside of,
 * and `isTextEntry` would claim an input's keystrokes even inside it. So typing `1` here
 * types a 1. Escape in a field with a draft reverts the field and stops there; otherwise it
 * closes the form (`AttributesForm`).
 */

import {
  isUnreadable,
  legibilityValue,
  readTextRegion,
  unreadableAttribute,
  type Annotation,
  type Attribute,
  type AttributeValue,
  type LabelClass,
} from "@visionset/annotator";
import { X } from "lucide-react";
import { useEffect, useId, useRef, useState, type ChangeEvent, type JSX, type KeyboardEvent } from "react";

import {
  Input,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Switch,
  Textarea,
  ToggleGroup,
  ToggleGroupItem,
  Tooltip,
  TooltipContent,
  TooltipTrigger,
  cn,
} from "@robomous/ui-core";

import { booleanWord, segmentable, type AttributeChange } from "./attributes";

export interface AttributeControlsProps {
  readonly annotation: Annotation;
  /** The annotation's class, whose `attributes` are what is rendered, in declared order. */
  readonly declared: LabelClass;
  /**
   * Apply one change. **Absent means read-only**: every control renders disabled and
   * nothing can reach a handler, because there is none.
   */
  readonly onChange?: AttributeChange;
  /** Each control's `data-testid` is `${idPrefix}-${attribute.name}`. */
  readonly idPrefix: string;
  readonly className?: string;
}

/**
 * The 6px warning dot a required-but-empty attribute carries. A tooltip for the
 * pointer, an accessible name for everyone else; never colour alone, since it has both.
 * On a row it names what is missing.
 */
export function NeedsValueDot({
  testId,
  className,
  names,
}: {
  readonly testId?: string;
  readonly className?: string;
  /** The attributes that need a value, said in the tooltip. */
  readonly names?: readonly string[];
}): JSX.Element {
  const label = names !== undefined && names.length > 0 ? `Needs a value: ${names.join(", ")}` : "Needs a value";
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span
          role="img"
          aria-label={label}
          data-testid={testId}
          className={cn("size-1.5 shrink-0 rounded-full bg-warning", className)}
        />
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  );
}

export function AttributeControls({
  annotation,
  declared,
  onChange,
  idPrefix,
  className,
}: AttributeControlsProps): JSX.Element | null {
  if (declared.attributes.length === 0) return null;
  const reading = readTextRegion(annotation, declared);
  const transcription = declared.text?.transcription;
  const unreadable = unreadableAttribute(declared);
  const attributes =
    reading === null
      ? declared.attributes
      : [...declared.attributes].sort((a, b) => textRank(a, transcription, unreadable) - textRank(b, transcription, unreadable));
  return (
    <div className={cn("flex flex-col gap-2.5", className)}>
      {attributes.map((attribute) => (
        <Field
          key={attribute.name}
          attribute={attribute}
          value={annotation.attributes[attribute.name]}
          onChange={onChange}
          testId={`${idPrefix}-${attribute.name}`}
          role={attribute.name === transcription ? "transcription" : attribute.name === unreadable ? "unreadable" : undefined}
          unreadable={reading !== null && isUnreadable(reading)}
        />
      ))}
    </div>
  );
}

/** The transcription first, the unreadable switch second, the rest in declared order (the sort is stable). */
function textRank(attribute: Attribute, transcription: string | undefined, unreadable: string | null): number {
  return attribute.name === transcription ? 0 : attribute.name === unreadable ? 1 : 2;
}

interface ControlProps {
  readonly attribute: Attribute;
  readonly value: AttributeValue | undefined;
  readonly onChange: AttributeChange | undefined;
  readonly testId: string;
  readonly describedBy?: string;
  /** A transcription: an emptied field is the value `""`, not a cleared attribute. */
  readonly emptyIsValue?: boolean;
}

/** What a disabled control keeps: full contrast. A read-only value is still a value somebody reads. */
const READ_ONLY = "disabled:cursor-default disabled:opacity-100";

/** The label column and what sits beside it. A span named by `aria-labelledby`, since a radiogroup has no `<label for>`. */
function Field({
  attribute,
  value,
  onChange,
  testId,
  role,
  unreadable,
}: Omit<ControlProps, "describedBy" | "emptyIsValue"> & {
  readonly role?: "transcription" | "unreadable" | undefined;
  /** The region's legibility says it cannot be read. */
  readonly unreadable: boolean;
}): JSX.Element {
  const labelId = useId();
  const hintId = useId();
  const missing = attribute.required && value === undefined;
  const label = (
    <span className="flex h-7 min-w-0 items-center gap-1.5 text-xs text-muted-foreground">
      <span id={labelId} className="truncate" title={attribute.name}>
        {role === "unreadable" ? "unreadable" : attribute.name}
      </span>
      {missing && <NeedsValueDot testId={`${testId}-missing`} />}
    </span>
  );
  if (role === "unreadable") {
    return (
      <div className="grid grid-cols-[6.5rem_minmax(0,1fr)] items-start gap-x-3">
        {label}
        <UnreadableControl attribute={attribute} value={value} onChange={onChange} testId={testId} labelId={labelId} />
      </div>
    );
  }
  if (attribute.kind === "boolean") {
    return (
      <div className="grid grid-cols-[6.5rem_minmax(0,1fr)] items-start gap-x-3">
        {label}
        <SwitchControl attribute={attribute} value={value} onChange={onChange} testId={testId} labelId={labelId} />
      </div>
    );
  }
  const control =
    attribute.kind === "select" ? (
      <ChoiceControl attribute={attribute} value={value} onChange={onChange} testId={testId} labelId={labelId} />
    ) : (
      <TextControl
        attribute={attribute}
        value={value}
        onChange={onChange}
        testId={testId}
        labelId={labelId}
        {...(role === "transcription" ? { emptyIsValue: true, describedBy: hintId } : {})}
      />
    );
  const hint = role === "transcription" ? readingHint(value, unreadable) : null;
  return (
    <div className="grid grid-cols-[6.5rem_minmax(0,1fr)] items-start gap-x-3">
      {label}
      <div className="min-w-0">
        <div className="flex min-w-0 items-start gap-1">
          <div className="min-w-0 flex-1">{control}</div>
          {/* A slot of its own, so a control never changes width as a value arrives. */}
          <span className="grid size-7 shrink-0 place-items-center">
            {onChange !== undefined && value !== undefined && (
              <Tooltip>
                <TooltipTrigger asChild>
                  <button
                    type="button"
                    aria-label={`Clear ${attribute.name}`}
                    data-testid={`${testId}-clear`}
                    onClick={() => onChange(attribute.name, null)}
                    className="grid size-6 place-items-center rounded-sm text-muted-foreground outline-none transition-[color,background-color,scale] duration-100 ease-out hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/40 active:scale-[0.97] motion-reduce:transition-none"
                  >
                    <X className="size-3" aria-hidden="true" />
                  </button>
                </TooltipTrigger>
                <TooltipContent>Clear</TooltipContent>
              </Tooltip>
            )}
          </span>
        </div>
        {hint !== null && (
          <p id={hintId} data-testid={`${testId}-state`} className="mt-1 text-xs text-muted-foreground">
            {hint}
          </p>
        )}
      </div>
    </div>
  );
}

/**
 * What a transcription field's value says, in words: not read yet, read as empty, or — an
 * unread region marked unreadable — why no reading is wanted. Three states a blank field
 * cannot tell apart.
 */
function readingHint(value: AttributeValue | undefined, unreadable: boolean): string | null {
  if (value === "") return "Read as empty";
  if (value === undefined) return unreadable ? "Unreadable: no reading needed" : "Not read yet";
  return null;
}

/**
 * The unreadable switch over a boolean legibility attribute, which is the inverse: on writes
 * `false`, off writes `true` (judged legible). An absent key is *Not judged*, and a region the
 * switch has never touched is neither. It never touches the transcription.
 */
function UnreadableControl({ attribute, value, onChange, testId, labelId }: ControlProps & { readonly labelId: string }): JSX.Element {
  const words = value === false ? "Unreadable" : value === true ? "Legible" : "Not judged";
  return (
    <span className="flex h-7 items-center gap-2">
      <Switch
        checked={value === false}
        onCheckedChange={(next) => onChange?.(attribute.name, legibilityValue(next))}
        disabled={onChange === undefined}
        aria-labelledby={labelId}
        data-testid={testId}
        className="data-disabled:cursor-default data-disabled:opacity-100"
      />
      <span
        data-testid={`${testId}-state`}
        className={cn("text-xs", value === undefined ? "text-muted-foreground" : "text-foreground")}
      >
        {words}
      </span>
    </span>
  );
}

/**
 * A boolean: the switch and its state in words. Off is a value (*No*); an absent key is not
 * one (*Not set*) — see the module docstring.
 */
function SwitchControl({ attribute, value, onChange, testId, labelId }: ControlProps & { readonly labelId: string }): JSX.Element {
  return (
    <span className="flex h-7 items-center gap-2">
      <Switch
        checked={value === true}
        onCheckedChange={(next) => onChange?.(attribute.name, next)}
        disabled={onChange === undefined}
        aria-labelledby={labelId}
        data-testid={testId}
        className="data-disabled:cursor-default data-disabled:opacity-100"
      />
      <span className={cn("text-xs tabular-nums", value === undefined ? "text-muted-foreground" : "text-foreground")}>
        {booleanWord(value)}
      </span>
    </span>
  );
}

/**
 * A select attribute. Segments — a radiogroup, every choice on screen, one press — only
 * when each option fits whole (`segmentable`), and pressing the chosen one again clears it
 * (Radix's single toggle group). Anything else is a full-width dropdown.
 *
 * Each segment starts from its own word's width (`flex-auto`) and shares out what is left, so
 * three options of up to eight characters read whole beside the 6.5rem label column — equal
 * thirds cut the longest ("standing" beside "sitting") while the shortest had room to spare.
 */
function ChoiceControl({
  attribute,
  value,
  onChange,
  testId,
  labelId,
}: ControlProps & { readonly labelId: string }): JSX.Element {
  const options = attribute.options ?? [];
  const chosen = typeof value === "string" ? value : "";
  const disabled = onChange === undefined;

  if (segmentable(options)) {
    return (
      <ToggleGroup
        type="single"
        value={chosen}
        onValueChange={(next) => onChange?.(attribute.name, next === "" ? null : next)}
        disabled={disabled}
        aria-labelledby={labelId}
        data-testid={testId}
        spacing={0.5}
        className="h-7 w-full min-w-0 rounded-md bg-muted p-0.5"
      >
        {options.map((option) => (
          <ToggleGroupItem
            key={option}
            value={option}
            data-testid={`${testId}-${option}`}
            title={option}
            className={cn(
              "h-6 min-w-0 flex-auto rounded-[5px] px-1 text-xs text-muted-foreground hover:bg-transparent hover:text-foreground data-[state=on]:bg-background data-[state=on]:text-foreground data-[state=on]:shadow-xs data-[state=on]:ring-1 data-[state=on]:ring-foreground/10",
              READ_ONLY,
              disabled && "data-[state=off]:opacity-60",
            )}
          >
            <span className="truncate">{option}</span>
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
    );
  }

  return (
    <Select
      value={chosen}
      onValueChange={(next) => onChange?.(attribute.name, next === "" ? null : next)}
      disabled={disabled}
    >
      <SelectTrigger
        size="sm"
        aria-labelledby={labelId}
        data-testid={testId}
        className={cn("h-7 w-full text-xs", READ_ONLY, chosen === "" && "text-muted-foreground")}
      >
        <SelectValue placeholder="Choose" />
      </SelectTrigger>
      <SelectContent>
        {options.map((option) => (
          <SelectItem key={option} value={option} className="text-xs" data-testid={`${testId}-${option}`}>
            {option}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

/**
 * A number or a string: a draft while typing, committed on blur or Enter, reverted on
 * Escape. Emptying the field and committing clears the attribute.
 *
 * A number that does not parse is **not written** — the field shows itself invalid while
 * the draft is not a number and a commit puts the stored value back. That is a parse,
 * not a legality rule: the wire's number is a number, and the kernel still judges it.
 *
 * A draft also commits when the field unmounts mid-edit. The canvas selects on
 * pointer-down, which can move this form to another object before the field ever sees its
 * blur; a value typed and then lost to a click on the next shape would be a silent discard.
 *
 * A string is a textarea that grows to show all of itself, so a long value is read whole
 * rather than scrolled inside one line; Enter still commits it, it never adds a line.
 */
function TextControl({
  attribute,
  value,
  onChange,
  testId,
  labelId,
  describedBy,
  emptyIsValue = false,
}: ControlProps & { readonly labelId: string }): JSX.Element {
  const numeric = attribute.kind === "number";
  const stored = value === undefined ? "" : String(value);
  const [draft, setDraft] = useState<string | null>(null);
  const shown = draft ?? stored;
  const invalid = numeric && draft !== null && draft.trim() !== "" && !Number.isFinite(Number(draft));

  // What an unmount would commit: the latest draft and the latest handler, read
  // from refs because the cleanup runs once, after the last render.
  const pending = useRef<{ readonly draft: string; readonly onChange: AttributeChange } | null>(null);
  useEffect(() => {
    pending.current = draft !== null && onChange !== undefined ? { draft, onChange } : null;
  }, [draft, onChange]);
  useEffect(
    () => () => {
      const last = pending.current;
      if (last !== null) commitValue(attribute, last.draft, last.onChange, emptyIsValue);
    },
    [attribute, emptyIsValue],
  );

  function commit(): void {
    if (draft === null) return;
    setDraft(null);
    pending.current = null;
    if (onChange !== undefined) commitValue(attribute, draft, onChange, emptyIsValue);
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement | HTMLTextAreaElement>): void {
    if (event.key === "Enter") {
      event.preventDefault();
      commit();
    } else if (event.key === "Escape" && draft !== null) {
      // Claimed: an Escape that reverts a field has done its job, and must not go on
      // to close the form this field sits in.
      event.preventDefault();
      event.stopPropagation();
      setDraft(null);
      pending.current = null;
    }
  }

  const common = {
    "aria-labelledby": labelId,
    "aria-describedby": describedBy,
    "data-testid": testId,
    // The form's Escape reads this: a field mid-edit reverts, it does not close the form.
    "data-draft": draft !== null ? "true" : undefined,
    value: shown,
    placeholder: numeric ? "0" : "Value",
    autoComplete: "off",
    spellCheck: false,
    disabled: onChange === undefined,
    "aria-invalid": invalid || undefined,
    onChange: (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setDraft(event.target.value),
    onBlur: commit,
    onKeyDown,
  } as const;

  return numeric ? (
    <Input {...common} inputMode="decimal" className={cn("h-7 w-full text-xs tabular-nums", READ_ONLY)} />
  ) : (
    <Textarea {...common} rows={1} className={cn("min-h-7 py-1.5 text-xs leading-4", READ_ONLY)} />
  );
}

/**
 * Turn a committed draft into a change — or into nothing, when it is no change or no number.
 * An emptied draft clears the attribute, except where `emptyIsValue`: a transcription's `""`.
 */
function commitValue(attribute: Attribute, draft: string, onChange: AttributeChange, emptyIsValue: boolean): void {
  const text = attribute.kind === "number" ? draft.trim() : draft;
  if (text === "") {
    onChange(attribute.name, emptyIsValue ? "" : null);
    return;
  }
  if (attribute.kind === "number") {
    const parsed = Number(text);
    if (!Number.isFinite(parsed)) return;
    onChange(attribute.name, parsed);
    return;
  }
  onChange(attribute.name, text);
}

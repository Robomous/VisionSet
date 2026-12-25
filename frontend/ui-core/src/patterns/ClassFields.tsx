/**
 * The fields that describe one label class, wherever a class is being written.
 *
 * Shared by `SchemaEditor.tsx` and the add-a-class dialog on the annotation page,
 * which needs the same form to add a label without leaving the job. A second
 * spelling would have been two forms drifting apart on which geometries are
 * offered, how a derived colour is shown, and how an attribute's options are
 * typed; that last one alone is three rules (`select` only, blank-trimmed,
 * trailing comma legal).
 *
 * It is **fields, not a form**: no submit, no validation, no card. The caller owns
 * where the class goes — a draft array in the editor, a single new class in the
 * dialog — and each carries its own chrome. What is shared is the part that has to
 * agree.
 *
 * `slot` is the identifier the `data-testid`s are built from. The editor passes the
 * class's index, so its testids are the `class-name-2` ones its tests already use;
 * the dialog passes a name of its own, so the two cannot collide when both are
 * mounted.
 */

import { Asterisk, ChevronRight, Hash, ListChecks, Plus, ToggleRight, Trash2, Type, X, type LucideIcon } from "lucide-react";
import { useEffect, useRef, useState, type CSSProperties, type JSX, type ReactNode } from "react";

import { geometryLabel, groupGeometries, orderGeometries } from "../data/geometryCategory";
import { refusalProse } from "../data/refusals";
import { Badge, Button, Collapsible, Combobox, ComboboxChip, ComboboxChips, ComboboxChipsInput, ComboboxContent, ComboboxEmpty, ComboboxItem, ComboboxList, CollapsibleContent, CollapsibleTrigger, FieldDescription, Input, Kbd, Label, Popover, PopoverContent, PopoverTrigger, Select, SelectContent, SelectItem, SelectTrigger, SelectValue, Switch, ToggleGroup, ToggleGroupItem, Tooltip, TooltipContent, TooltipTrigger, cn, useComboboxAnchor } from "@robomous/ui-core";
import type { AttributeBody, GeometryType, LabelClassBody, OfferedGeometries } from "../screens/queries";
import { ErrorState } from "./AsyncStates";
import { ColourSwatches } from "./ColourPicker";
import { describeGeometries, hexOf, swatchOf, withGeometries } from "./classFieldsRules";
import { GeometryChips } from "./GeometryChips";
import { InfoTip } from "./InfoTip";
import { KeypointSpecFields } from "./KeypointSpec";
import { PropertyRow } from "./PropertyRow";
import { ShapeGlyph } from "./ShapeGlyph";

/** `Attribute.kind`, from the wire enum. */
const KINDS = ["string", "number", "boolean", "select"] as const;
type Kind = (typeof KINDS)[number];

export interface ClassFieldsProps {
  readonly declared: LabelClassBody;
  /**
   * The geometries a class may offer, as the server publishes them
   * (`useOfferedGeometries`). There is no list here to fall back on: until the
   * set is `ready` the picker shows what the class declares, disabled, and a
   * failed read is said with a retry.
   */
  readonly offered: OfferedGeometries;
  /** What this instance's `data-testid`s are built from. See the module docstring. */
  readonly slot: string;
  /** The colour the class is actually drawn in — declared, or derived from its name. */
  readonly swatch: string;
  /** The digit the annotator would bind, or `null` past the ninth class. */
  readonly hotkey: number | null;
  /** Lock every field while the caller is persisting this exact value. */
  readonly disabled?: boolean;
  readonly onChange: (next: LabelClassBody) => void;
  /**
   * `stacked` — labelled fields one above another, for the annotator's narrow
   * add-a-class dialog. `inspector` — the Classes page's class sheet: a
   * property grid, a label column and a value column, with the attributes as
   * groups that open onto the same grid. Both are this one component, so the
   * rules below cannot drift between them.
   */
  readonly layout?: "stacked" | "inspector";
  /** `inspector` only: the caller's shortcut control, shown as its own row. */
  readonly shortcut?: ReactNode;
  /** `inspector` only: what an edit to this class costs, as the "In use" row. */
  readonly note?: ReactNode;
  /**
   * `inspector` only: the class as the active version declares it, so an
   * attribute or a choice that would be new is marked so. `null` for a class
   * that is new itself, where marking everything would mark nothing.
   */
  readonly previous?: LabelClassBody | null;
  /** `inspector` only: the name cannot be used; the caller says why, elsewhere. */
  readonly nameInvalid?: boolean;
  /** `inspector` only: the id of whatever says why. */
  readonly nameDescribedBy?: string;
}

/** An attribute's kind, in the words a person picks it by. */
const KIND_LABEL: Record<Kind, string> = { string: "Text", number: "Number", boolean: "Boolean", select: "Choice" };

export function ClassFields(props: ClassFieldsProps): JSX.Element {
  return props.layout === "inspector" ? <InspectorFields {...props} /> : <StackedFields {...props} />;
}

function StackedFields({
  declared,
  offered,
  slot,
  swatch,
  hotkey,
  disabled = false,
  onChange,
}: ClassFieldsProps): JSX.Element {
  return (
    // Two columns when the form's own box is wide enough, not the viewport: it
    // renders in a narrow sheet and a dialog as well as on a full page.
    <div className="@container flex flex-col gap-4">
      <div className="grid gap-4 @md:grid-cols-2">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`class-name-${slot}`}>Name</Label>
          <Input
            id={`class-name-${slot}`}
            data-testid={`class-name-${slot}`}
            disabled={disabled}
            value={declared.name}
            onChange={(event) => onChange({ ...declared, name: event.target.value })}
          />
        </div>
        <fieldset className="flex flex-col gap-1.5">
          {/* A `fieldset`/`legend` rather than a `Label`, because the thing being
              labelled is now a group of controls rather than one control: a
              `<label for>` can only point at a single input, and pointing it at
              the first checkbox would say that box is "Geometry". */}
          <legend className="text-label pb-1.5">Geometry</legend>
          <div
            className="flex flex-col gap-2"
            data-testid={`class-geometry-${slot}`}
            role="group"
            aria-label="Geometry"
            aria-busy={offered.state === "loading" || undefined}
          >
            {/* Grouped, not flat, for the reason the dropdown was: a flat list of
                every name the product can address says nothing about which ones
                belong to the work somebody is actually doing, and the list only
                grows. A toggle per shape, every answer on screen — a
                multi-select dropdown would hide the answer behind a click on a
                control whose whole job is to show it. */}
            {groupGeometries(pickable(offered, declared)).map((group) => (
              <div key={group.category} className="flex flex-col gap-1">
                <span className="text-xs" data-testid={`geometry-category-${group.category}`}>
                  {group.category}
                </span>
                <GeometryGroup category={group.category} geometries={group.geometries} declared={declared} slot={slot} swatch={swatch} disabled={disabled || offered.state !== "ready"} onChange={onChange} />
              </div>
            ))}
          </div>
          <FieldDescription>
            {describeGeometries(declared.geometries)}
          </FieldDescription>
          <OfferFailure offered={offered} slot={slot} />
        </fieldset>
      </div>

      <KeypointSpecFields declared={declared} slot={slot} layout="stacked" />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Label htmlFor={`class-color-${slot}`}>Colour</Label>
          <input
            id={`class-color-${slot}`}
            data-testid={`class-color-${slot}`}
            type="color"
            className="h-9 w-12 rounded-md border border-input bg-card p-1"
            disabled={disabled}
            value={hexOf(swatch)}
            onChange={(event) => onChange({ ...declared, color: event.target.value })}
          />
          <span className="text-xs text-muted-foreground">
            {declared.color === null ? "Derived from name" : "Set on the class"}
          </span>
          <Button
            variant="ghost"
            size="sm"
            data-testid={`clear-color-${slot}`}
            disabled={disabled}
            onClick={() => onChange({ ...declared, color: null })}
          >
            Derive
          </Button>
        </div>
        {/* Informational here: the digit is what the *annotator* binds,
            which caps at nine and maps to palette order. Showing it in the
            editor is how somebody authoring an ontology knows what they are
            about to give their annotators. */}
        {hotkey !== null && (
          <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
            Hotkey
            <Kbd>{hotkey}</Kbd>
          </span>
        )}
      </div>

      <Attributes
        attributes={declared.attributes ?? []}
        classIndex={slot}
        disabled={disabled}
        onChange={(attributes) => onChange({ ...declared, attributes })}
      />
    </div>
  );
}

/**
 * A React key per row of a list whose rows have no identity of their own — an
 * attribute's name is the field being typed into, and a blank or duplicate name is
 * legal mid-edit — so keying by position would hand a removed row's open or focus
 * state to the one that slid into its place. The keys travel with the rows:
 * appended on `add`, dropped on `remove`, untouched by an edit. `next` only ever
 * grows, so a key is never reused; positions this list never saw (the caller
 * replaced the whole list: discard, reset) are derived from `next`, so they are
 * stable across renders and cannot collide with a key handed out.
 */
function useRowKeys(length: number): { readonly keys: readonly number[]; readonly add: () => void; readonly remove: (index: number) => void } {
  const [ids, setIds] = useState<{ readonly keys: readonly number[]; readonly next: number }>(() => ({
    keys: Array.from({ length }, (_, at) => at),
    next: length,
  }));
  const keys = Array.from({ length }, (_, at) => ids.keys[at] ?? ids.next + at);
  return {
    keys,
    add: () => setIds({ keys: [...keys, ids.next + keys.length], next: ids.next + keys.length + 1 }),
    remove: (index) => setIds({ keys: keys.filter((_, i) => i !== index), next: ids.next + keys.length }),
  };
}

function Attributes({
  attributes,
  classIndex,
  disabled,
  onChange,
}: {
  readonly attributes: readonly AttributeBody[];
  readonly classIndex: string;
  readonly disabled: boolean;
  readonly onChange: (next: AttributeBody[]) => void;
}): JSX.Element {
  const rows = useRowKeys(attributes.length);
  return (
    <div className="flex flex-col gap-2 rounded-lg border border-border bg-muted p-3">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-muted-foreground">Attributes</span>
        <Button
          variant="ghost"
          size="sm"
          data-testid={`add-attribute-${classIndex}`}
          disabled={disabled}
          onClick={() => {
            onChange([...attributes, { name: "", kind: "string", required: false, default: null }]);
            rows.add();
          }}
        >
          <Plus className="size-4" aria-hidden="true" />
          Add
        </Button>
      </div>
      {attributes.length === 0 ? (
        <p className="text-xs text-muted-foreground">
          None. An annotation carries only its class.
        </p>
      ) : (
        attributes.map((attribute, index) => (
          <div key={rows.keys[index]} className="grid items-end gap-2 @sm:grid-cols-2 @2xl:grid-cols-4">
            <div className="flex flex-col gap-1">
              <Label htmlFor={`attr-name-${classIndex}-${index}`} className="text-xs">
                Name
              </Label>
              <Input
                id={`attr-name-${classIndex}-${index}`}
                data-testid={`attr-name-${classIndex}-${index}`}
                disabled={disabled}
                value={attribute.name}
                onChange={(event) =>
                  onChange(replace(attributes, index, { ...attribute, name: event.target.value }))
                }
              />
            </div>
            <div className="flex flex-col gap-1">
              <Label htmlFor={`attr-kind-${classIndex}-${index}`} className="text-xs">
                Kind
              </Label>
              <Select
                disabled={disabled}
                value={attribute.kind}
                onValueChange={(kind) =>
                  // The default is dropped on a kind change rather than coerced: a
                  // `2` left behind on a boolean is a value the domain's own
                  // validator refuses, and it would refuse it at *save* time with a
                  // message about a field the user is no longer looking at.
                  onChange(
                    replace(attributes, index, {
                      ...attribute,
                      kind: kind as Kind,
                      default: null,
                      ...(kind === "select"
                        ? { options: attribute.options ?? [] }
                        : { options: null }),
                    }),
                  )
                }
              >
                <SelectTrigger
                  id={`attr-kind-${classIndex}-${index}`}
                  data-testid={`attr-kind-${classIndex}-${index}`}
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {KINDS.map((kind) => (
                    <SelectItem key={kind} value={kind}>
                      {KIND_LABEL[kind]}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="flex flex-col gap-1">
              <Label htmlFor={`attr-options-${classIndex}-${index}`} className="text-xs">
                {attribute.kind === "select" ? "Options (comma separated)" : "Default"}
              </Label>
              <Input
                id={`attr-options-${classIndex}-${index}`}
                data-testid={`attr-options-${classIndex}-${index}`}
                disabled={disabled}
                value={
                  attribute.kind === "select"
                    ? (attribute.options ?? []).join(", ")
                    : String(attribute.default ?? "")
                }
                onChange={(event) =>
                  onChange(
                    replace(
                      attributes,
                      index,
                      attribute.kind === "select"
                        ? { ...attribute, options: splitOptions(event.target.value) }
                        : {
                            ...attribute,
                            default: event.target.value === "" ? null : event.target.value,
                          },
                    ),
                  )
                }
              />
            </div>
            <div className="flex items-center justify-between gap-2 pb-1">
              <label className="flex items-center gap-2 text-xs">
                <input
                  type="checkbox"
                  className="accent-primary"
                  data-testid={`attr-required-${classIndex}-${index}`}
                  disabled={disabled}
                  checked={attribute.required ?? false}
                  onChange={(event) =>
                    onChange(
                      replace(attributes, index, { ...attribute, required: event.target.checked }),
                    )
                  }
                />
                required
              </label>
              <Button
                variant="ghost"
                size="icon"
                aria-label={`Remove attribute ${index + 1}`}
                data-testid={`remove-attribute-${classIndex}-${index}`}
                disabled={disabled}
                onClick={() => {
                  onChange(attributes.filter((_, i) => i !== index));
                  rows.remove(index);
                }}
              >
                <Trash2 aria-hidden="true" />
              </Button>
            </div>
          </div>
        ))
      )}
    </div>
  );
}

function replace<T>(items: readonly T[], index: number, next: T): T[] {
  return items.map((item, i) => (i === index ? next : item));
}

/** Trailing blanks dropped, because a trailing comma is how a list is typed. */
function splitOptions(value: string): string[] {
  return value
    .split(",")
    .map((option) => option.trim())
    .filter((option) => option !== "");
}

/**
 * One category's shapes, as the design system's toggle group: each toggle is
 * the shape as the canvas draws it — in the class's colour when on, in the
 * text's when off — and its name. Toggling is instant.
 *
 * The last shape standing does not come off. A class accepting nothing is
 * refused by the kernel and by the wire, so the honest control is one that says
 * why rather than one that lets you build a version the API will reject: the
 * press is ignored where the value is computed — cancelling a click would not
 * cancel the change — and the toggle carries `aria-disabled` and a title rather
 * than the real attribute, which would make the explanation unreachable by the
 * keyboard. A bare disabled toggle would be principle 9's forbidden shape.
 */
function GeometryGroup({
  category,
  geometries,
  declared,
  slot,
  swatch,
  disabled,
  onChange,
}: {
  readonly category: string;
  readonly geometries: readonly GeometryType[];
  readonly declared: LabelClassBody;
  readonly slot: string;
  readonly swatch: string;
  readonly disabled: boolean;
  readonly onChange: (next: LabelClassBody) => void;
}): JSX.Element {
  const group = new Set(geometries);
  const declaredSet = new Set(declared.geometries);
  const inGroup = declared.geometries.filter((geometry) => group.has(geometry));
  const elsewhere = declared.geometries.filter((geometry) => !group.has(geometry));
  return (
    <ToggleGroup
      type="multiple"
      variant="outline"
      className="max-w-full flex-wrap"
      aria-label={category}
      disabled={disabled}
      value={inGroup}
      onValueChange={(picked) => {
        // Kept in the order they were first ticked, as the stored set always was.
        const next = [...elsewhere, ...(picked as GeometryType[])];
        if (next.length === 0) return;
        onChange(withGeometries(declared, next));
      }}
    >
      {geometries.map((geometry) => {
        const checked = declaredSet.has(geometry);
        const last = checked && declared.geometries.length === 1;
        return (
          <ToggleGroupItem
            key={geometry}
            value={geometry}
            data-testid={`class-geometry-${slot}-${geometry}`}
            aria-disabled={last || undefined}
            title={last ? "A class needs at least one geometry" : undefined}
          >
            {/* `size-auto` opts out of the toggle's 16px icon box: a glyph is 28×20, drawn at its own size. */}
            <ShapeGlyph geometry={geometry} color={checked ? swatch : "currentColor"} className="size-auto h-5 w-7" />
            {/* The word, never the wire value: the `data-testid` keeps the enum. */}
            {geometryLabel(geometry)}
          </ToggleGroupItem>
        );
      })}
    </ToggleGroup>
  );
}

/** Why the last shape stays, said where it is pressed and where it is read. */
const LAST_SHAPE_REASON = "A class needs at least one shape";

/**
 * The inspector's **Drawn as**: the design system's multi-select combobox, the
 * shapes the class is drawn with as chips and the shapes the server offers as
 * a searchable list under them. A class may be drawn as several; picking one
 * adds it, and a chip's × (or Backspace in the field) takes it off.
 *
 * Every rule of the toggle row it replaced holds, here, where the value is
 * computed:
 *
 * - **Only what is offered.** The list is `pickable` — the server's set once it
 *   is `ready`, what the class already declares until then, locked, with a retry
 *   when the read failed. A shape the class declares and the server no longer
 *   offers still shows as a chip, so the class says what it is.
 * - **The last shape stands.** A change that would leave nothing is ignored in
 *   `onValueChange`; cancelling a click would not cancel the change. The last
 *   chip has no ×, and says why in its title. Its row in the list carries the
 *   reason as a line of text and `aria-disabled` rather than the real attribute,
 *   which would drop the row out of the keyboard's reach and the explanation
 *   with it. A bare disabled control would be principle 9's forbidden shape.
 * - **Added and removed**, as before: the shapes it keeps keep their order, the
 *   ones just picked follow in the order they were picked.
 * - **Read-only is the caller's `disabled`**: no field to type in, no × on a
 *   chip, nothing picked.
 *
 * The root carries `class-geometry-${slot}`; a chip `…-chip-${geometry}`, a row
 * of the list `…-${geometry}`, and the field `…-input`. The popup is portalled,
 * so it is not inside the root. No illustrations: the names are the content.
 */
export function DrawnAsField({
  declared,
  offered,
  slot,
  disabled,
  onChange,
}: {
  readonly declared: LabelClassBody;
  readonly offered: OfferedGeometries;
  readonly slot: string;
  readonly disabled: boolean;
  readonly onChange: (next: LabelClassBody) => void;
}): JSX.Element {
  const anchor = useComboboxAnchor();
  const shapes = pickable(offered, declared);
  const inert = disabled || offered.state !== "ready";
  const only = declared.geometries.length === 1;
  return (
    <span className="flex min-w-0 flex-col items-start gap-1">
      <Combobox
        multiple
        autoHighlight
        items={shapes}
        value={[...declared.geometries]}
        disabled={inert}
        itemToStringLabel={(geometry: GeometryType) => capitalised(geometryLabel(geometry))}
        onValueChange={(picked: GeometryType[]) => {
          // The last shape standing does not come off.
          if (picked.length === 0) return;
          const chosen = new Set<string>(picked);
          const kept = declared.geometries.filter((one) => chosen.has(one));
          const held = new Set(kept);
          const added = picked.filter((one) => !held.has(one));
          onChange(withGeometries(declared, [...kept, ...added]));
        }}
      >
        <ComboboxChips
          ref={anchor}
          data-testid={`class-geometry-${slot}`}
          aria-busy={offered.state === "loading" || undefined}
          className={cn("w-full", inert && "opacity-60")}
        >
          {declared.geometries.map((geometry) => (
            <ComboboxChip
              key={geometry}
              data-testid={`class-geometry-${slot}-chip-${geometry}`}
              showRemove={!only}
              title={only ? LAST_SHAPE_REASON : undefined}
              className="has-disabled:opacity-100"
            >
              {capitalised(geometryLabel(geometry))}
            </ComboboxChip>
          ))}
          <ComboboxChipsInput
            id={`class-geometry-${slot}-input`}
            data-testid={`class-geometry-${slot}-input`}
            placeholder="Add shape"
            autoComplete="off"
            spellCheck={false}
            className="min-w-20 bg-transparent placeholder:text-muted-foreground disabled:cursor-not-allowed"
          />
        </ComboboxChips>
        <ComboboxContent
          anchor={anchor}
          // The list is portalled to the body. Inside a modal dialog (New project, Add a
          // label class) the body is `pointer-events: none`, which the list would inherit
          // and every pick would land on the dialog beneath it instead.
          style={{ pointerEvents: "auto" }}
        >
          <ComboboxEmpty>No shape by that name</ComboboxEmpty>
          <ComboboxList>
            {(geometry: GeometryType) => {
              const last = only && declared.geometries.includes(geometry);
              return (
                <ComboboxItem
                  key={geometry}
                  value={geometry}
                  data-testid={`class-geometry-${slot}-${geometry}`}
                  aria-disabled={last || undefined}
                  className="items-start pr-7 aria-disabled:cursor-not-allowed"
                >
                  <span className="flex min-w-0 flex-col">
                    <span>{capitalised(geometryLabel(geometry))}</span>
                    <span className="text-muted-foreground">{last ? LAST_SHAPE_REASON : GEOMETRY_HINT[geometry]}</span>
                  </span>
                </ComboboxItem>
              );
            }}
          </ComboboxList>
        </ComboboxContent>
      </Combobox>
      <OfferFailure offered={offered} slot={slot} />
    </span>
  );
}

/** What each shape asks of the person drawing it, said under its name. */
const GEOMETRY_HINT: Record<GeometryType, string> = {
  bbox: "Two corners",
  obb: "A box that turns",
  polygon: "Closed outline",
  mask: "Painted pixels",
  keypoints: "Named points",
  polyline: "Open path",
  classification_tag: "The whole image",
  cuboid_3d: "A box in 3D, on scans",
  polyline_3d: "A path in 3D, on scans",
};

function capitalised(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** The server's set once it is read; until then, only what the class already declares. */
function pickable(offered: OfferedGeometries, declared: LabelClassBody): GeometryType[] {
  return orderGeometries(offered.state === "ready" ? offered.geometries : declared.geometries);
}

function OfferFailure({ offered, slot }: { readonly offered: OfferedGeometries; readonly slot: string }): JSX.Element | null {
  if (offered.state !== "failed") return null;
  return (
    <div data-testid={`class-geometry-${slot}-error`}>
      <ErrorState message={`${refusalProse(offered.error)} Try again to choose its shapes.`} onRetry={offered.retry} />
    </div>
  );
}


/**
 * The class sheet's body, as an inspector: Name, Colour, Shortcut (the
 * caller's), Drawn as, and what an edit costs, a row each; then the
 * attributes, each a group that opens to its own rows on the same grid.
 *
 * **Nothing moves when an attribute is added.** **Add attribute** is in the
 * section's heading, above every group, so it stays where the pointer is; the
 * new group arrives last, open, with its name in focus, and scrolls itself
 * into view. A name that cannot be used is said on the sheet's status line,
 * not under the field, so the rows below it hold still too.
 */
function InspectorFields({
  declared,
  offered,
  slot,
  swatch,
  disabled = false,
  onChange,
  note,
  previous = null,
  shortcut,
  nameInvalid = false,
  nameDescribedBy,
}: ClassFieldsProps): JSX.Element {
  return (
    <div className="flex flex-col">
      <div className="flex flex-col py-2">
        <PropertyRow label="Name" htmlFor={`class-name-${slot}`}>
          <Input
            id={`class-name-${slot}`}
            data-testid={`class-name-${slot}`}
            placeholder="Name this class"
            autoComplete="off"
            spellCheck={false}
            disabled={disabled}
            value={declared.name}
            aria-invalid={nameInvalid || undefined}
            aria-describedby={nameDescribedBy}
            onChange={(event) => onChange({ ...declared, name: event.target.value })}
          />
        </PropertyRow>
        <PropertyRow label="Colour" labelId={`class-colour-${slot}`} align="start">
          <ColourField declared={declared} slot={slot} swatch={swatch} disabled={disabled} onChange={onChange} />
        </PropertyRow>
        {shortcut !== undefined && <PropertyRow label="Shortcut" htmlFor={`class-position-${slot}`}>{shortcut}</PropertyRow>}
        <PropertyRow label="Drawn as" htmlFor={`class-geometry-${slot}-input`} labelId={`draw-as-${slot}`} align="start">
          <DrawnAsField declared={declared} offered={offered} slot={slot} disabled={disabled} onChange={onChange} />
        </PropertyRow>
        <KeypointSpecFields declared={declared} slot={slot} layout="rows" />
        {note !== undefined && (
          <PropertyRow label="In use" align="start">
            <span className="block pt-1.5 text-pretty text-muted-foreground">{note}</span>
          </PropertyRow>
        )}
      </div>

      <AttributeGroups
        attributes={declared.attributes ?? []}
        previous={previous}
        slot={slot}
        disabled={disabled}
        onChange={(attributes) => onChange({ ...declared, attributes })}
      />
    </div>
  );
}

/**
 * The colour. On the class sheet the swatches are the field (`ColourSwatches`):
 * the name's colour, the palette with the chosen one checked, and a "+" that
 * opens the picker. Where the row already says which class it is and has no
 * room (the new-project dialog's class rows, `label` given), the colour is a
 * swatch alone, named by `label`, whose popover holds the same swatches — its
 * "+" opens the picker under them, in place.
 */
export function ColourField({
  declared,
  slot,
  swatch,
  disabled,
  onChange,
  label,
}: {
  readonly declared: LabelClassBody;
  readonly slot: string;
  readonly swatch: string;
  readonly disabled: boolean;
  readonly onChange: (next: LabelClassBody) => void;
  /** Draw the colour as the swatch alone, named by this label, with the swatches in its popover. */
  readonly label?: string;
}): JSX.Element {
  const declaredColor = declared.color ?? null;
  // The name's colour: the swatch itself while nothing is declared, else derived again from the name.
  const nameColour = declaredColor === null ? swatch : swatchOf({ ...declared, color: null }, 0);
  const setColour = (color: string | null): void => onChange({ ...declared, color });
  if (label === undefined) {
    return <ColourSwatches declared={declaredColor} nameColour={nameColour} swatch={swatch} slot={slot} disabled={disabled} labelledBy={`class-colour-${slot}`} onChange={setColour} />;
  }
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          disabled={disabled}
          aria-label={label}
          aria-description={declaredColor === null ? "From the name" : declaredColor}
          data-testid={`class-color-trigger-${slot}`}
          className="grid size-8 shrink-0 place-items-center rounded-md outline-none transition-[background-color,scale] duration-100 ease-out hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring/50 active:scale-[0.96] disabled:opacity-50 data-[state=open]:bg-muted motion-reduce:transition-none"
        >
          <span aria-hidden="true" className="vs-swatch size-4" style={{ background: swatch }} />
        </button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-auto p-3">
        <ColourSwatches declared={declaredColor} nameColour={nameColour} swatch={swatch} slot={slot} disabled={disabled} mode="compact" onChange={setColour} />
      </PopoverContent>
    </Popover>
  );
}

/**
 * The required asterisk, and the card that keys it — opened by the pointer
 * resting on the asterisk itself, nowhere else, so the key sits on the mark it
 * explains rather than on a glyph by the heading. It lives inside the row's
 * toggle, so it is not a Tab stop of its own (a button holds no control): a
 * keyboard or screen-reader user already hears "required" in the row's name.
 * Its hover target reaches 6px past the 12px star, as `TipGlyph`'s does.
 */
function RequiredMark({ testId }: { readonly testId: string }): JSX.Element {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span aria-hidden="true" data-testid={testId} className="relative grid size-3 place-items-center after:absolute after:-inset-1.5 after:content-['']">
          <Asterisk strokeWidth={2.5} className="size-3 text-foreground" />
        </span>
      </TooltipTrigger>
      <TooltipContent side="top" className="max-w-64 flex-col items-start gap-1 px-3 py-2.5 text-left" data-testid={`${testId}-card`}>
        <span className="font-medium">Required</span>
        <span className="text-pretty text-background/70">An annotation of this class needs a value for this attribute.</span>
      </TooltipContent>
    </Tooltip>
  );
}

/**
 * The attributes: a dense list, one 32px row per attribute — its kind as an
 * icon, its name, how many choices it offers, and an asterisk in a column of
 * its own when it is required — with its removal at the row's end. A row
 * opens, one at a time, onto the attribute's own fields, hung from its chevron
 * by the tree's lines (`.vs-tree`), so what belongs to which reads from the
 * lines rather than from an indent or a tinted band. A group the active
 * version does not have, or a choice it does not, is marked *new*.
 *
 * The asterisk is a shape, never a colour, and it keys itself: the pointer
 * resting on it opens a card that says what it means (`RequiredMark`). It is
 * hidden from assistive technology: the row's name already says "required"
 * or "optional".
 */
export function AttributeGroups({
  attributes,
  previous,
  slot,
  disabled,
  onChange,
}: {
  readonly attributes: readonly AttributeBody[];
  readonly previous: LabelClassBody | null;
  readonly slot: string;
  readonly disabled: boolean;
  readonly onChange: (next: AttributeBody[]) => void;
}): JSX.Element {
  const [open, setOpen] = useState<number | null>(null);
  // The group just added: it opens, takes focus and scrolls itself into view.
  const [added, setAdded] = useState<number | null>(null);
  const rows = useRowKeys(attributes.length);
  const { keys } = rows;
  const before = previous?.attributes ?? [];
  // After a removal, focus lands on the row that took its place, or on Add attribute: never on nothing.
  const list = useRef<HTMLUListElement>(null);
  const add = useRef<HTMLButtonElement>(null);
  const refocus = useRef<number | null>(null);
  useEffect(() => {
    const at = refocus.current;
    if (at === null) return;
    refocus.current = null;
    const toggles = list.current?.querySelectorAll<HTMLElement>("[data-attr-toggle]");
    (toggles?.[Math.min(at, toggles.length - 1)] ?? add.current)?.focus();
  }, [attributes.length]);
  return (
    // 32px rows throughout, the fields' too: the list is scanned, and a class with a dozen attributes still fits the sheet.
    <section className="flex flex-col border-t [--vs-row-height:2rem] [--vs-row-pad:0.125rem]" aria-labelledby={`attributes-${slot}`}>
      <div className="flex min-h-11 items-center gap-0.5 px-4 pt-1">
        <h3 id={`attributes-${slot}`} className="font-medium">
          Attributes
          {attributes.length > 0 && <span className="ml-1.5 font-normal text-muted-foreground tabular-nums">{attributes.length}</span>}
        </h3>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          ref={add}
          className="-mr-2 ml-auto text-muted-foreground"
          data-testid={`add-attribute-${slot}`}
          disabled={disabled}
          onClick={() => {
            onChange([...attributes, BLANK_ATTRIBUTE]);
            rows.add();
            setOpen(attributes.length);
            setAdded(attributes.length);
          }}
        >
          <Plus data-icon="inline-start" />
          Add attribute
        </Button>
      </div>
      {attributes.length === 0 ? (
        <p className="px-4 pt-1 pb-3 text-muted-foreground">None — an annotation carries only its class.</p>
      ) : (
        <ul ref={list} className="flex flex-col pb-2">
          {attributes.map((attribute, index) => {
            const was = previous === null ? undefined : before.find((one) => one.name === attribute.name);
            const offered = was === undefined ? null : new Set(was.options ?? []);
            return (
              <AttributeGroup
                key={keys[index]}
                attribute={attribute}
                index={index}
                slot={slot}
                disabled={disabled}
                open={open === index}
                fresh={added === index}
                isNew={previous !== null && attribute.name !== "" && was === undefined}
                newChoice={(choice) => offered !== null && !offered.has(choice)}
                onOpenChange={(next) => {
                  setOpen(next ? index : null);
                  setAdded(null);
                }}
                onChange={(next) => onChange(replace(attributes, index, next))}
                onRemove={() => {
                  refocus.current = index;
                  onChange(attributes.filter((_, i) => i !== index));
                  rows.remove(index);
                  setOpen(null);
                  setAdded(null);
                }}
              />
            );
          })}
        </ul>
      )}
    </section>
  );
}

/** What an attribute asks, in a few words: the closed row's accessible name. */
function summariseAttribute(attribute: AttributeBody): string {
  const options = attribute.options ?? [];
  const kind = attribute.kind === "select" && options.length > 0 ? `${KIND_LABEL.select} of ${options.length}` : KIND_LABEL[attribute.kind as Kind];
  return `${kind} · ${attribute.required ? "required" : "optional"}`;
}

/**
 * Removing an attribute: a quiet trash at the row's end that asks before it
 * acts. The icon keeps its colour — red at rest or under the pointer would
 * shout about a press nobody has made — and a press opens a small card from
 * the trash: what goes, and the two ways out. Cancel comes first and takes the
 * focus, so a stray Enter keeps the attribute; *Remove attribute* is the only
 * red on the sheet, the one place the consequence is chosen. Escape, or a
 * press outside, shuts it and hands focus back to the trash.
 */
function RemoveAttribute({ name, testId, disabled, onRemove }: { readonly name: string; readonly testId: string; readonly disabled: boolean; readonly onRemove: () => void }): JSX.Element {
  const [open, setOpen] = useState(false);
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          aria-label={`Remove ${name}`}
          title={`Remove ${name}`}
          data-testid={testId}
          disabled={disabled}
          // `icon-sm` draws 24px; the target is held at the row's 32px, 12px clear of the asterisk.
          // The icon keeps its colour under the pointer: the ground alone says it can be pressed.
          className="size-8 shrink-0 text-muted-foreground hover:text-muted-foreground data-[state=open]:bg-muted"
        >
          <Trash2 aria-hidden="true" />
        </Button>
      </PopoverTrigger>
      <PopoverContent side="bottom" align="end" className="w-64 gap-3 p-3" data-testid={`${testId}-confirm`}>
        <div className="flex flex-col gap-1">
          <p className="text-sm font-medium">Remove {name}?</p>
          <p className="text-xs text-pretty text-muted-foreground">Its kind, choices and default go with it.</p>
        </div>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" size="sm" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button
            type="button"
            variant="destructive"
            size="sm"
            data-testid={`${testId}-confirm-button`}
            onClick={() => {
              setOpen(false);
              onRemove();
            }}
          >
            Remove attribute
          </Button>
        </div>
      </PopoverContent>
    </Popover>
  );
}

/** An attribute's kind, as the glyph its row leads with. */
const KIND_ICON: Record<Kind, LucideIcon> = { string: Type, number: Hash, boolean: ToggleRight, select: ListChecks };

/**
 * The open group's lines: the trunk under the chevron's centre (16px gutter +
 * 7px), an 8px elbow, the first row's line reaching up to the chevron.
 */
const FIELD_TREE = { "--vs-tree-x": "1.4375rem", "--vs-tree-mid": "1rem", "--vs-tree-w": "0.5rem", "--vs-tree-lead": "0.375rem" } as CSSProperties;

function AttributeGroup({
  attribute,
  index,
  slot,
  disabled,
  open,
  fresh,
  isNew,
  newChoice,
  onOpenChange,
  onChange,
  onRemove,
}: {
  readonly attribute: AttributeBody;
  readonly index: number;
  readonly slot: string;
  readonly disabled: boolean;
  readonly open: boolean;
  readonly fresh: boolean;
  readonly isNew: boolean;
  readonly newChoice: (choice: string) => boolean;
  readonly onOpenChange: (open: boolean) => void;
  readonly onChange: (next: AttributeBody) => void;
  readonly onRemove: () => void;
}): JSX.Element {
  const name = attribute.name === "" ? `attribute ${index + 1}` : attribute.name;
  const id = `attr-${slot}-${index}`;
  const choices = (attribute.options ?? []).length;
  const KindIcon = KIND_ICON[attribute.kind as Kind];
  return (
    <li
      ref={(element) => {
        // Once, as it arrives: brought into view under the fade, not past it.
        if (element !== null && fresh && element.dataset.arrived === undefined) {
          element.dataset.arrived = "";
          element.scrollIntoView?.({ block: "nearest" });
        }
      }}
      data-testid={`attr-row-${slot}-${index}`}
    >
      <Collapsible open={open} onOpenChange={onOpenChange}>
        <div className={cn("flex h-8 items-center gap-3 pr-2 hover:bg-muted/40 has-focus-visible:bg-muted/40", open && "bg-muted/40")}>
          <CollapsibleTrigger
            data-attr-toggle=""
            data-testid={`attr-toggle-${slot}-${index}`}
            aria-label={`${name}, ${summariseAttribute(attribute)}`}
            className="group flex h-full min-w-0 flex-1 items-center gap-1.5 pl-4 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:ring-inset"
          >
            <ChevronRight aria-hidden="true" className="size-3.5 shrink-0 text-muted-foreground transition-transform duration-150 ease-out group-data-[state=open]:rotate-90 motion-reduce:transition-none" />
            <KindIcon aria-hidden="true" className="size-3.5 shrink-0 text-muted-foreground" />
            <span className={cn("min-w-0 truncate font-mono text-[12px]", attribute.name === "" && "font-sans text-muted-foreground italic")}>{name}</span>
            {isNew && <Badge variant="info">new</Badge>}
            <span className="ml-auto flex shrink-0 items-center gap-2 pl-2 text-[11px] text-muted-foreground tabular-nums">
              {attribute.kind === "select" && choices > 0 && <span>{choices === 1 ? "1 choice" : `${choices} choices`}</span>}
              {/* A fixed column, so the asterisks line up down the list. */}
              <span className="grid w-4 place-items-center">{attribute.required && <RequiredMark testId={`attr-required-mark-${slot}-${index}`} />}</span>
            </span>
          </CollapsibleTrigger>
          <RemoveAttribute name={name} testId={`remove-attribute-${slot}-${index}`} disabled={disabled} onRemove={onRemove} />
        </div>
        <CollapsibleContent className="pb-1.5">
          {/* The region stays mounted while closed; its fields do not, so a closed group holds no control and a new one takes the focus as it opens. */}
          {open && (
            <ul className="vs-tree" style={FIELD_TREE}>
              <li>
                <PropertyRow label="Name" htmlFor={`attr-name-${slot}-${index}`} nested>
                  <Input
                    id={`attr-name-${slot}-${index}`}
                    data-testid={`attr-name-${slot}-${index}`}
                    placeholder="e.g. occluded"
                    autoComplete="off"
                    spellCheck={false}
                    autoFocus={fresh}
                    disabled={disabled}
                    value={attribute.name}
                    onChange={(event) => onChange({ ...attribute, name: event.target.value })}
                    className="font-mono"
                  />
                </PropertyRow>
              </li>
              <li>
                <PropertyRow label="Kind" htmlFor={`${id}-kind`} nested>
                  <Select
                    disabled={disabled}
                    value={attribute.kind}
                    onValueChange={(kind) =>
                      // The default is dropped on a kind change rather than coerced, for
                      // the reason the stacked form gives.
                      onChange({ ...attribute, kind: kind as Kind, default: null, ...(kind === "select" ? { options: attribute.options ?? [] } : { options: null }) })
                    }
                  >
                    <SelectTrigger id={`${id}-kind`} size="sm" data-testid={`attr-kind-${slot}-${index}`} className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {KINDS.map((kind) => (
                        <SelectItem key={kind} value={kind}>
                          {KIND_LABEL[kind]}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </PropertyRow>
              </li>
              <li>
                {attribute.kind === "select" ? (
                  <PropertyRow
                    label="Choices"
                    // The label names the field the next choice is typed into, and meets the chips' first line.
                    htmlFor={`${id}-choice`}
                    align="start"
                    nested
                    labelAction={
                      <InfoTip label={`About the choices of ${name}`} title="Choices">
                        Type a choice and press Enter, or paste several separated by commas; Backspace in the empty field takes the last one back. Press a choice to raise it as the default an annotation starts with, and press it again to clear it.
                      </InfoTip>
                    }
                  >
                    <ChoiceChips attribute={attribute} name={name} inputId={`${id}-choice`} testId={`attr-options-${slot}-${index}`} disabled={disabled} newChoice={newChoice} onChange={onChange} />
                  </PropertyRow>
                ) : (
                  <PropertyRow label="Default" htmlFor={`${id}-default`} nested>
                    <DefaultValue
                      id={`${id}-default`}
                      attribute={attribute}
                      testId={`attr-default-${slot}-${index}`}
                      disabled={disabled}
                      onChange={(value) => onChange({ ...attribute, default: value })}
                    />
                  </PropertyRow>
                )}
              </li>
              <li>
                <PropertyRow label="Required" htmlFor={`${id}-required`} nested>
                  <Switch
                    id={`${id}-required`}
                    data-testid={`attr-required-${slot}-${index}`}
                    disabled={disabled}
                    checked={attribute.required ?? false}
                    onCheckedChange={(required) => onChange({ ...attribute, required })}
                  />
                </PropertyRow>
              </li>
            </ul>
          )}
        </CollapsibleContent>
      </Collapsible>
    </li>
  );
}

/**
 * A published class, read, on the inspector's grid: its colour, key and
 * shapes as rows, and its attributes as groups already open — with nothing to
 * change. Not a disabled form: there is no now to edit in.
 */
export function ClassReadout({ declared, index }: { readonly declared: LabelClassBody; readonly index: number }): JSX.Element {
  const swatch = swatchOf(declared, index);
  const attributes = declared.attributes ?? [];
  return (
    <div className="flex flex-col" data-testid={`past-class-detail-${index}`}>
      <div className="flex flex-col py-2">
        <PropertyRow label="Colour">
          <span className="flex items-center gap-2">
            <span aria-hidden="true" className="vs-swatch size-3.5" style={{ background: swatch }} />
            <span className="font-mono tabular-nums uppercase">{hexOf(swatch)}</span>
            {declared.color == null && <span className="text-muted-foreground">from the name</span>}
          </span>
        </PropertyRow>
        <PropertyRow label="Shortcut">{index < 9 ? <Kbd>{index + 1}</Kbd> : <span className="text-muted-foreground">No key</span>}</PropertyRow>
        <PropertyRow label="Drawn as" align="start">
          <GeometryChips geometries={declared.geometries} label="Drawn as" className="pt-1" />
        </PropertyRow>
        <KeypointSpecFields declared={declared} slot={`past-${index}`} layout="rows" />
      </div>
      <section className="flex flex-col border-t">
        <h3 className="flex min-h-11 items-center px-4 pt-1 font-medium">
          Attributes
          {attributes.length > 0 && <span className="ml-1.5 font-normal text-muted-foreground tabular-nums">{attributes.length}</span>}
        </h3>
        {attributes.length === 0 ? (
          <p className="px-4 pt-1 pb-3 text-muted-foreground">None — an annotation carries only its class.</p>
        ) : (
          <ul className="flex flex-col pb-2">
            {attributes.map((attribute) => (
              <li key={attribute.name} className="flex flex-col">
                <div className="grid min-h-10 grid-cols-[7rem_minmax(0,1fr)] items-center gap-3 px-4">
                  <span className="truncate pl-5 font-mono text-[11px]">{attribute.name}</span>
                  <span className="truncate text-muted-foreground">{summariseAttribute(attribute)}</span>
                </div>
                <PropertyRow label={attribute.kind === "select" ? "Choices" : "Default"} nested align={attribute.kind === "select" ? "start" : "center"}>
                  {attribute.kind === "select" ? (
                    <span className="ml-[3px] flex min-h-7 flex-wrap items-center gap-1">
                      {(attribute.options ?? []).map((choice) => (
                        <span key={choice} className={cn("flex h-6 items-center rounded-md px-1.5", attribute.default === choice ? "bg-foreground text-background" : "bg-muted")}>
                          {choice}
                          {attribute.default === choice && <span className="sr-only"> (default)</span>}
                        </span>
                      ))}
                    </span>
                  ) : (
                    <span className="text-muted-foreground">{describeAnswer(attribute)}</span>
                  )}
                </PropertyRow>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

/** ui-core's chip geometry (`ComboboxChip`, as the *Drawn as* field draws it): 19px, its small radius, xs medium text. */
const CHIP = "flex h-[calc(--spacing(4.75))] w-fit items-center gap-1.5 rounded-md px-1.5 text-xs/relaxed font-medium whitespace-nowrap";

/** The default's surface: raised out of its tray — white, a hairline ring, a soft shadow. */
const RAISED = "bg-background text-foreground shadow-xs ring-1 ring-foreground/10 dark:bg-muted dark:ring-foreground/15";

/**
 * A choice's options as trays, then "Add". Each choice sits in its own grey
 * tray: its dot and its word are the inner segment — the toggle — and its ×
 * lives on the tray beside it, so choosing and removing are two surfaces. The
 * default's segment is raised out of the tray with its dot filled; the others
 * lead with a hollow dot. Pressing a segment makes it the default, pressing the
 * default clears it (`aria-pressed`; the raise and the dot, never colour
 * alone). A choice the active version does not offer sits in an info-tinted
 * tray. "Add" is a field in a white button's dress: Enter or a comma adds
 * what is typed, leaving it adds it too, and Backspace in the empty field
 * takes the last one back — the rules `splitOptions` holds the stacked form to.
 */
function ChoiceChips({
  attribute,
  name,
  inputId,
  testId,
  disabled,
  newChoice,
  onChange,
}: {
  readonly attribute: AttributeBody;
  readonly name: string;
  readonly inputId: string;
  readonly testId: string;
  readonly disabled: boolean;
  readonly newChoice: (choice: string) => boolean;
  readonly onChange: (next: AttributeBody) => void;
}): JSX.Element {
  const [text, setText] = useState("");
  const options = attribute.options ?? [];
  function commit(value: string): void {
    const known = new Set(options);
    const added = splitOptions(value).filter((option) => !known.has(option));
    if (added.length > 0) onChange({ ...attribute, options: [...options, ...added] });
    setText("");
  }
  function without(option: string): AttributeBody {
    return { ...attribute, options: options.filter((one) => one !== option), ...(attribute.default === option ? { default: null } : {}) };
  }
  return (
    <div className="flex min-h-7 flex-wrap items-center gap-x-1 gap-y-1.5 py-1">
      {options.length > 0 && (
        <ul aria-label={`Choices of ${name}`} className="contents">
          {options.map((option) => {
            const isDefault = attribute.default === option;
            const fresh = newChoice(option);
            return (
              <li key={option} className={cn("flex items-center gap-0.5 rounded-lg p-0.5", fresh ? "bg-info-surface" : "bg-muted-foreground/[0.14]")}>
                <button
                  type="button"
                  disabled={disabled}
                  aria-pressed={isDefault}
                  title={isDefault ? `${option} is the default. Press to clear it.` : `Make ${option} the default`}
                  onClick={() => onChange({ ...attribute, default: isDefault ? null : option })}
                  className={cn(
                    CHIP,
                    // The raise changes in place; a press scales it a touch.
                    "outline-none transition-[background-color,box-shadow,color,scale] duration-150 ease-out focus-visible:ring-2 focus-visible:ring-ring/50 active:scale-[0.97] motion-reduce:transition-none",
                    isDefault ? RAISED : fresh ? "text-info hover:bg-background/50" : "text-foreground/80 hover:bg-background/50",
                  )}
                >
                  <span aria-hidden="true" className={cn("size-1.5 shrink-0 rounded-full transition-colors duration-150", isDefault ? "bg-foreground" : "border border-current opacity-70")} />
                  {option}
                  {fresh && <span className="sr-only"> (new)</span>}
                </button>
                <button
                  type="button"
                  disabled={disabled}
                  aria-label={`Remove choice ${option}`}
                  onClick={() => onChange(without(option))}
                  className="grid size-[18px] shrink-0 place-items-center rounded-[5px] text-muted-foreground outline-none hover:bg-foreground/5 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50"
                >
                  <X aria-hidden="true" className="size-2.5" />
                </button>
              </li>
            );
          })}
        </ul>
      )}
      {/* "Add", apart from the trays: a field dressed as a white button with an edge. */}
      <label className="flex h-6 items-center gap-1 rounded-md border border-border bg-background px-2 text-xs font-medium text-foreground/80 shadow-xs transition-colors duration-100 hover:text-foreground focus-within:border-ring focus-within:text-foreground focus-within:ring-2 focus-within:ring-ring/30">
        <Plus aria-hidden="true" className="size-3 shrink-0" />
        <input
          id={inputId}
          data-testid={testId}
          aria-label={`Add a choice to ${name}`}
          placeholder="Add"
          autoComplete="off"
          disabled={disabled}
          value={text}
          size={Math.max(4, text.length + 1)}
          onChange={(event) => {
            const value = event.target.value;
            if (value.includes(",")) commit(value);
            else setText(value);
          }}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              commit(text);
            } else if (event.key === "Backspace" && text === "" && options.length > 0) {
              onChange(without(options[options.length - 1]!));
            }
          }}
          onBlur={() => commit(text)}
          className="h-full min-w-0 bg-transparent outline-none placeholder:text-foreground/80 focus:placeholder:text-muted-foreground disabled:cursor-not-allowed"
        />
      </label>
    </div>
  );
}

const BLANK_ATTRIBUTE: AttributeBody = { name: "", kind: "string", required: false, default: null };

/** An attribute's answer, said in words, for a kind with no choices. */
function describeAnswer(attribute: AttributeBody): string {
  const kind = attribute.kind === "boolean" ? "Yes or no" : attribute.kind === "number" ? "A number" : "Any text";
  if (attribute.default == null) return kind;
  const value = attribute.default === true ? "yes" : attribute.default === false ? "no" : String(attribute.default);
  return `${kind} · defaults to ${value}`;
}

/**
 * The default, in the control its kind asks for: a switch for a boolean, a pick
 * between the options for a choice, a number field for a number. A default the
 * kind cannot hold is impossible to type rather than refused at save.
 */
function DefaultValue({
  id,
  attribute,
  testId,
  disabled,
  onChange,
}: {
  /** The control's id, so the row's "Default" label is its own. */
  readonly id: string;
  readonly attribute: AttributeBody;
  readonly testId: string;
  readonly disabled: boolean;
  readonly onChange: (next: AttributeBody["default"]) => void;
}): JSX.Element {
  if (attribute.kind === "boolean") {
    return <BooleanDefault id={id} value={typeof attribute.default === "boolean" ? attribute.default : null} testId={testId} disabled={disabled} onChange={onChange} />;
  }
  if (attribute.kind === "select") {
    const values = attribute.options ?? [];
    const current = attribute.default == null ? "none" : String(attribute.default);
    return (
      <Select
        disabled={disabled}
        value={values.includes(current) ? current : "none"}
        onValueChange={(value) => onChange(value === "none" ? null : value)}
      >
        <SelectTrigger id={id} size="sm" aria-label="Default" data-testid={testId} className="w-32">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="none">No default</SelectItem>
          {values.map((value) => (
            <SelectItem key={value} value={value}>
              {value}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    );
  }
  return (
    <Input
      id={id}
      aria-label="Default"
      data-testid={testId}
      placeholder="No default"
      disabled={disabled}
      type={attribute.kind === "number" ? "number" : "text"}
      value={attribute.default == null ? "" : String(attribute.default)}
      onChange={(event) => {
        const value = event.target.value;
        onChange(value === "" ? null : attribute.kind === "number" ? Number(value) : value);
      }}
      className="h-7 w-32"
    />
  );
}

/**
 * A boolean's default, which has three states, not two: none, on (`true`) or
 * off (`false`). With none, a "Set default" button; pressed, it sets off and
 * hands focus to the switch that takes its place. The switch says On or Off
 * beside it, and its × takes the default away again, handing focus back.
 */
function BooleanDefault({
  id,
  value,
  testId,
  disabled,
  onChange,
}: {
  readonly id: string;
  readonly value: boolean | null;
  readonly testId: string;
  readonly disabled: boolean;
  readonly onChange: (next: boolean | null) => void;
}): JSX.Element {
  const control = useRef<HTMLButtonElement>(null);
  // Set or cleared by a press, focus moves to the control that replaced the one pressed.
  const handOff = useRef(false);
  const unset = value === null;
  useEffect(() => {
    if (!handOff.current) return;
    handOff.current = false;
    control.current?.focus();
  }, [unset]);
  if (unset) {
    return (
      <Button
        ref={control}
        id={id}
        type="button"
        variant="outline"
        size="sm"
        aria-label="Set default"
        data-testid={testId}
        disabled={disabled}
        onClick={() => {
          handOff.current = true;
          onChange(false);
        }}
        className="h-7 text-muted-foreground"
      >
        Set default
      </Button>
    );
  }
  return (
    <span className="flex items-center gap-2">
      <Switch ref={control} id={id} aria-label="Default" data-testid={testId} disabled={disabled} checked={value} onCheckedChange={(on) => onChange(on)} />
      <span aria-hidden="true" className="w-6 text-xs text-muted-foreground">
        {value ? "On" : "Off"}
      </span>
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        aria-label="Clear default"
        title="Clear default"
        data-testid={`${testId}-clear`}
        disabled={disabled}
        onClick={() => {
          handOff.current = true;
          onChange(null);
        }}
        className="text-muted-foreground"
      >
        <X aria-hidden="true" />
      </Button>
    </span>
  );
}

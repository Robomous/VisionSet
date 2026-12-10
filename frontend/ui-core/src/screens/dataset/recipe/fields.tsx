/**
 * The recipe's fields, on one page: the name and the model in a strip under
 * the header, then the resize and the augmentation in the controls' column.
 *
 * Each section is labelled once and its controls sit under it: the fit as
 * cards that draw what they do, the size as two fields and the common sizes,
 * then one row per augmentation the catalog lists — its icon, its name, its
 * info button and its switch at the row's end, so what is on reads down one
 * edge. An operation the resolver refuses for this release and model stays,
 * dimmed, with the resolver's sentence under it. A step's parameters, drawn
 * from what the catalog declares, open inside its row while the switch is on;
 * a parameter the operation never reads (`inert`) is not drawn. The variants are a
 * choice of one to eight, held at none and disabled where they stand while
 * nothing is switched on.
 *
 * What a choice means beyond its label is behind an info button beside it
 * (`InfoTip`, or `ArtTip` where the effect is easier seen than read). A
 * problem is said once, beside the save, and the field it is about points at
 * it, so no row is held empty waiting for one.
 */

import { Aperture, Blend, Box, CloudFog, Contrast, Crop, ZoomIn, Eclipse, Focus, FlipHorizontal2, FlipVertical2, Grid2x2, Grip, ImageDown, Move, MoveDiagonal, Palette, Proportions, Rainbow, RotateCcw, RotateCw, Scaling, ScanEye, ScanSearch, Shrink, SquareDashed, SunDim, SunMedium, Waves, Wind, type LucideIcon } from "lucide-react";
import { useState, type JSX, type ReactNode } from "react";

import {
  cn,
  Collapsible,
  CollapsibleContent,
  InputGroup,
  InputGroupAddon,
  InputGroupInput,
  InputGroupText,
  Label,
  Slider,
  Switch,
  ToggleGroup,
  ToggleGroupItem,
} from "@robomous/ui-core";
import { ArtTip } from "../../../patterns/ArtTip";
import { ExportTargetSelect } from "../../../patterns/ExportTargetSelect";
import { InfoTip } from "../../../patterns/InfoTip";
import { WarnTip } from "../../../patterns/WarnTip";
import type { AugmentOperation, AugmentParameter } from "../../queries";
import { AMOUNT, latestOperations, operationOf, paramLabel, paramValue, VARIANTS_MAX, type AugmentOp, type DraftAugment, type ResizeChoice } from "../../recipeDraft";
import { FitArt, OpArt, VariantsArt } from "./art";
import type { OpVerdict } from "./assessment";
import type { RecipeFlow } from "./flow";
import { FITS, hintLine, opFacts, opWords, reasonLines, type OpWords, PRESS, SIZES, sizeProblem, SPLIT_NOTE, targetLine, wholePx } from "./words";

/** The line beside the save, which says the problem a field is pointed at. */
export const STATUS_ID = "recipe-status";

const DIM = "transition-opacity duration-150 ease-out";

export const ICONS: Partial<Record<AugmentOp, LucideIcon>> = {
  hflip: FlipHorizontal2,
  brightness_contrast: Contrast,
  rot90: RotateCw,
  vflip: FlipVertical2,
  rotate: RotateCcw,
  hue_saturation: Palette,
  gamma: SunDim,
  grayscale: Eclipse,
  channel_shift: Blend,
  autocontrast: Aperture,
  gaussian_blur: ScanEye,
  motion_blur: Wind,
  noise: Grip,
  jpeg: ImageDown,
  downscale: Shrink,
  coarse_dropout: SquareDashed,
  shadow: Waves,
  vignette: Focus,
  translate: MoveDiagonal,
  zoom: ZoomIn,
  shear: Proportions,
  random_crop: Crop,
  random_resized_crop: Scaling,
  object_safe_crop: ScanSearch,
  mosaic: Grid2x2,
  fog: CloudFog,
  perspective: Box,
  chromatic_aberration: Rainbow,
};

const VARIANT_CHOICES = Array.from({ length: VARIANTS_MAX }, (_, index) => String(index + 1));

/** A field's label over its control, with an info button beside the label when it has one. */
function Stacked({ label, htmlFor, labelId, action, children }: { readonly label: ReactNode; readonly htmlFor?: string; readonly labelId?: string; readonly action?: ReactNode; readonly children: ReactNode }): JSX.Element {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <div className="flex h-6 min-w-0 items-center gap-0.5">
        {htmlFor === undefined ? (
          <span id={labelId} className="truncate text-muted-foreground">
            {label}
          </span>
        ) : (
          <Label htmlFor={htmlFor} id={labelId} className="truncate text-xs font-normal text-muted-foreground">
            {label}
          </Label>
        )}
        {action}
      </div>
      {children}
    </div>
  );
}

/** A section of the controls: its name, what it applies to, and its fields. */
function Section({ title, scope, children, testId }: { readonly title: string; readonly scope: string; readonly children: ReactNode; readonly testId: string }): JSX.Element {
  return (
    <section className="flex flex-col gap-2" aria-label={title} data-testid={testId}>
      <header className="flex items-baseline justify-between gap-3">
        <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">{title}</h3>
        <span className="truncate text-muted-foreground">{scope}</span>
      </header>
      {children}
    </section>
  );
}

// ---------------------------------------------------------------------------

/** The strip under the header: the name and the model, and — for a recipe that exists — what has used it. */
export function Basics({ flow, notice, usage }: { readonly flow: RecipeFlow; readonly notice: ReactNode; readonly usage?: string | undefined }): JSX.Element {
  return (
    <div className="grid shrink-0 gap-3 border-b border-border/70 bg-muted/40 px-5 py-3 @min-[36rem]:grid-cols-2" data-testid="recipe-basics">
      <NameField flow={flow} />
      <ModelField flow={flow} notice={notice} />
      {usage !== undefined && (
        <p className="flex min-w-0 gap-1.5 @min-[36rem]:col-span-2">
          <span className="shrink-0 text-muted-foreground">Used by</span>
          <span className="truncate" title={usage} data-testid="recipe-used-by">
            {usage}
          </span>
        </p>
      )}
    </div>
  );
}

function NameField({ flow }: { readonly flow: RecipeFlow }): JSX.Element {
  const problem = flow.problems.name !== null;
  return (
    <Stacked label="Name" htmlFor="recipe-name">
      <InputGroup className="bg-background">
        <InputGroupInput
          id="recipe-name"
          data-testid="recipe-name"
          value={flow.name}
          autoComplete="off"
          spellCheck={false}
          aria-invalid={problem || undefined}
          aria-describedby={problem ? STATUS_ID : flow.suggested ? "recipe-name-suggested" : undefined}
          onChange={(event) => flow.setName(event.target.value)}
          className="font-mono"
        />
        {/* Inside the field, so its arrival takes room from the text, not from the strip. */}
        {flow.suggested && (
          <InputGroupAddon align="inline-end">
            <InputGroupText id="recipe-name-suggested" className="vs-recipe-label text-muted-foreground" data-testid="recipe-name-suggested">
              Suggested
            </InputGroupText>
          </InputGroupAddon>
        )}
      </InputGroup>
    </Stacked>
  );
}

function ModelField({ flow, notice }: { readonly flow: RecipeFlow; readonly notice: ReactNode }): JSX.Element {
  if (notice != null) {
    return <Stacked label="Model">{notice}</Stacked>;
  }
  const target = flow.target;
  const hint = target === undefined ? undefined : hintLine(target);
  return (
    <Stacked
      label="Model"
      htmlFor="recipe-target"
      action={
        // The select already names the model, so the card starts with what it takes.
        <InfoTip label="About this model" title={targetLine(target)} testId="recipe-target-info" contentTestId="recipe-target-meta">
          <span data-testid={hint === undefined ? undefined : "recipe-fit-suggested"}>
            {target === undefined ? "A model fills in the fit and size it trains at." : (hint ?? `Writes ${target.format}.`)}
          </span>
        </InfoTip>
      }
    >
      <ExportTargetSelect id="recipe-target" data-testid="recipe-target" compact noneLabel="Any model" targets={flow.targets} value={flow.draft.target} onValueChange={flow.setTarget} />
    </Stacked>
  );
}

// ---------------------------------------------------------------------------

export type PeekHandlers = Record<"onPointerEnter" | "onPointerLeave" | "onFocus" | "onBlur", () => void>;

/**
 * The fit an option would apply while the pointer or focus is on it: the
 * preview's drawing shows it in place of the chosen one, so a fit is seen
 * before it is chosen. Leaving the option hands the drawing back to the choice.
 */
export function usePeek(): { readonly peek: ResizeChoice | null; readonly on: (fit: ResizeChoice) => PeekHandlers } {
  const [peek, setPeek] = useState<ResizeChoice | null>(null);
  const leave = (fit: ResizeChoice) => () => setPeek((current) => (current === fit ? null : current));
  return {
    peek,
    on: (fit) => ({ onPointerEnter: () => setPeek(fit), onPointerLeave: leave(fit), onFocus: () => setPeek(fit), onBlur: leave(fit) }),
  };
}

export function SizeFields({ flow, peekOn }: { readonly flow: RecipeFlow; readonly peekOn: (fit: ResizeChoice) => PeekHandlers }): JSX.Element {
  const sized = flow.draft.strategy !== "none";
  const problem = sizeProblem(flow);
  const preset = SIZES.find((size) => flow.draft.width === String(size) && flow.draft.height === String(size));
  const width = wholePx(flow.draft.width);
  const height = wholePx(flow.draft.height);
  const chosen = FITS.find((one) => one.value === flow.draft.strategy);
  return (
    <Section title="Resize" scope="Every image, every fold" testId="recipe-resize">
      <Stacked
        label="Fit"
        labelId="recipe-fit-label"
        action={
          <InfoTip label="About the fit" title={chosen?.label} testId="recipe-fit-info">
            {chosen?.detail}
          </InfoTip>
        }
      >
        <ToggleGroup
          type="single"
          variant="outline"
          spacing={1.5}
          value={flow.draft.strategy}
          // A choice of one: pressing the chosen one again keeps it.
          onValueChange={(next) => next !== "" && flow.setStrategy(next as ResizeChoice)}
          aria-labelledby="recipe-fit-label"
          aria-describedby="recipe-fit-detail"
          className="grid w-full grid-cols-3 @min-[25rem]:grid-cols-5"
          data-testid="resize-fit"
        >
          {FITS.map((fit) => (
            <ToggleGroupItem
              key={fit.value}
              value={fit.value}
              className={cn("h-auto min-w-0 flex-col gap-1 px-1.5 pt-2 pb-1.5 data-[state=on]:border-primary", PRESS)}
              data-testid={`resize-${fit.value}`}
              {...peekOn(fit.value)}
            >
              {/* `size-auto` opts out of the toggle's 16px icon rule, so the drawing takes the card's width. */}
              <FitArt fit={fit.value} width={width} height={height} className="size-auto h-10 w-full" />
              <span className="truncate">{fit.label}</span>
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
        <p id="recipe-fit-detail" className="sr-only">
          {chosen?.detail}
        </p>
      </Stacked>

      <Stacked label={<span className={cn(DIM, !sized && "opacity-50")}>Size</span>} labelId="recipe-size-label">
        <fieldset disabled={!sized} aria-labelledby="recipe-size-label" className="flex min-w-0 flex-col gap-3">
          <div className="flex items-end gap-2">
            <Px id="recipe-width" label="Width" testId="resize-width" value={flow.draft.width} onChange={flow.setWidth} invalid={problem?.startsWith("Width") === true} disabled={!sized} />
            <span aria-hidden="true" className="pb-1.5 text-muted-foreground">
              ×
            </span>
            <Px id="recipe-height" label="Height" testId="resize-height" value={flow.draft.height} onChange={flow.setHeight} invalid={problem?.startsWith("Height") === true} disabled={!sized} />
          </div>
          <div className="flex min-w-0 flex-col gap-1.5">
            <span className={cn("text-xs text-muted-foreground", DIM, !sized && "opacity-50")}>Square sizes</span>
            <ToggleGroup
              type="single"
              spacing={1.5}
              disabled={!sized}
              value={preset === undefined ? "" : String(preset)}
              onValueChange={(next) => next !== "" && flow.setSize(next, next)}
              aria-label="Common sizes"
              className="grid w-full grid-cols-3 @min-[25rem]:grid-cols-5"
              data-testid="resize-presets"
            >
              {SIZES.map((size) => (
                <ToggleGroupItem
                  key={size}
                  value={String(size)}
                  aria-label={`${size} × ${size}`}
                  className="min-w-0 rounded-full bg-muted px-1 text-xs tabular-nums text-foreground hover:bg-muted/70 data-[state=on]:bg-primary data-[state=on]:text-primary-foreground"
                >
                  {size} × {size}
                </ToggleGroupItem>
              ))}
            </ToggleGroup>
          </div>
        </fieldset>
      </Stacked>
    </Section>
  );
}

function Px({
  id,
  label,
  testId,
  value,
  onChange,
  invalid,
  disabled,
}: {
  readonly id: string;
  readonly label: string;
  readonly testId: string;
  readonly value: string;
  readonly onChange: (next: string) => void;
  readonly invalid: boolean;
  readonly disabled: boolean;
}): JSX.Element {
  return (
    // Disabled on the input itself, not only through the fieldset: no browser takes a keystroke into it.
    // The addon's own `cursor-text` is overridden too, so no part of a disabled field shows the text cursor.
    <div className="flex flex-col gap-1">
    <span className={cn("text-xs text-muted-foreground", DIM, disabled && "opacity-50")}>{label}</span>
    <InputGroup className={cn("w-28", disabled && "cursor-not-allowed **:cursor-not-allowed")} data-disabled={disabled || undefined}>
      <InputGroupInput
        id={id}
        disabled={disabled}
        data-testid={testId}
        aria-label={label}
        inputMode="numeric"
        autoComplete="off"
        value={value}
        aria-invalid={invalid || undefined}
        aria-describedby={invalid ? STATUS_ID : undefined}
        onChange={(event) => onChange(event.target.value)}
        className="tabular-nums"
      />
      <InputGroupAddon align="inline-end">
        <InputGroupText>px</InputGroupText>
      </InputGroupAddon>
    </InputGroup>
    </div>
  );
}

// ---------------------------------------------------------------------------

export function AugmentFields({ flow, verdicts, failure }: { readonly flow: RecipeFlow; readonly verdicts: ReadonlyMap<string, OpVerdict>; readonly failure?: ReactNode }): JSX.Element {
  return (
    <Section title="Augment" scope="Training images only" testId="recipe-augment">
      {failure}
      <div className="flex flex-col divide-y divide-border/70">
        {augmentRows(flow).map((row) => (
          <OpRow key={row.op} row={row} flow={flow} verdict={verdicts.get(row.op)} />
        ))}
      </div>
      <Variants flow={flow} />
    </Section>
  );
}

interface AugmentRow {
  readonly op: AugmentOp;
  /** The registered version the row shows: the step's own while on, the newest while off. */
  readonly operation: AugmentOperation | undefined;
  readonly step: DraftAugment | undefined;
}

/** One row per op the catalog lists, in its order, then any op the draft holds that it does not. */
function augmentRows(flow: RecipeFlow): readonly AugmentRow[] {
  const listed = latestOperations(flow.operations).map((latest): AugmentRow => {
    const step = flow.draft.augments.find((one) => one.op === latest.op);
    return { op: latest.op, step, operation: step === undefined ? latest : operationOf(flow.operations, step.op, step.version) };
  });
  const unlisted = flow.draft.augments.filter((step) => !listed.some((row) => row.op === step.op)).map((step): AugmentRow => ({ op: step.op, step, operation: undefined }));
  return [...listed, ...unlisted];
}

/** What a row shows of the resolver's verdict: refused with its reasons, or the conditions it holds. */
function rowVerdict(verdict: OpVerdict | undefined): { readonly refused: boolean; readonly reasons: readonly string[]; readonly notes: readonly string[] } {
  if (verdict === undefined) return { refused: false, reasons: [], notes: [] };
  return { refused: verdict.refused, reasons: verdict.refused ? reasonLines(verdict.reasons) : [], notes: reasonLines(verdict.notes) };
}

function opIcon(op: AugmentOp, operation: AugmentOperation | undefined): LucideIcon {
  return ICONS[op] ?? (operation?.family === "photometric" ? SunMedium : Move);
}

function OpRow({ row, flow, verdict }: { readonly row: AugmentRow; readonly flow: RecipeFlow; readonly verdict: OpVerdict | undefined }): JSX.Element {
  const { op, operation, step } = row;
  const on = step !== undefined;
  const { refused, reasons, notes } = rowVerdict(verdict);
  const words = opWords(op, operation);
  const Icon = opIcon(op, operation);
  return (
    <div className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-3 py-2" data-testid={`augment-row-${op}`} data-refused={refused || undefined}>
      <span
        aria-hidden="true"
        className={cn("grid size-7 place-items-center rounded-md transition-[color,background-color,opacity] duration-150", on ? "bg-primary/10 text-foreground" : "bg-muted text-muted-foreground", refused && "opacity-50")}
      >
        <Icon className="size-4" />
      </span>
      <div className="flex min-w-0 items-center gap-0.5">
        <Label htmlFor={`augment-${op}`} className={cn("truncate text-xs font-medium", DIM, refused && "opacity-50")}>
          {words.label}
        </Label>
        <OpInfo op={op} operation={operation} words={words} amount={Number(step?.amount ?? 0) || 0} />
        {!refused && notes.length > 0 && (
          <WarnTip title={`${words.label} holds conditions here`} size="sm" testId={`augment-${op}-note`}>
            {notes.join(" ")}
          </WarnTip>
        )}
      </div>
      {/* Refused here: it cannot be switched on, and one that is on can still be switched off. */}
      <Switch
        id={`augment-${op}`}
        data-testid={`augment-${op}`}
        aria-describedby={`augment-${op}-detail`}
        checked={on}
        disabled={(refused || operation === undefined) && !on}
        onCheckedChange={(next) => flow.toggleOp(op, next)}
      />
      {/* Said once on screen, in the info card; a screen reader hears it with the switch, and the reason with it. */}
      <span id={`augment-${op}-detail`} className="sr-only">
        {words.title}. {words.body} {(refused ? reasons : notes).join(" ")}
      </span>
      {refused && (
        <ul className="col-span-2 col-start-2 flex flex-col gap-0.5 pt-1 text-pretty text-muted-foreground" data-testid={`augment-${op}-reason`}>
          {reasons.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      )}
      <OpParams op={op} operation={operation} step={step} flow={flow} />
    </div>
  );
}

/** What the op does, behind the button beside its name: drawn where this build can draw it. */
function OpInfo({ op, operation, words, amount }: { readonly op: AugmentOp; readonly operation: AugmentOperation | undefined; readonly words: OpWords; readonly amount: number }): JSX.Element {
  const facts = opFacts(operation);
  const body = (
    <>
      {words.body}
      {facts !== undefined && <span className="mt-1 block text-muted-foreground">{facts}</span>}
    </>
  );
  if (!words.known) {
    return (
      <InfoTip label={`About ${words.label}`} title={words.title} testId={`augment-${op}-info`}>
        {body}
      </InfoTip>
    );
  }
  return (
    <ArtTip label={`About ${words.label.toLowerCase()}`} title={words.title} art={<OpArt op={op} amount={amount} className="w-full" />} testId={`augment-${op}-info`}>
      {body}
    </ArtTip>
  );
}

/** The step's drawn parameters, only there while it is on: they open inside the row and shut back into it. */
function OpParams({ op, operation, step, flow }: { readonly op: AugmentOp; readonly operation: AugmentOperation | undefined; readonly step: DraftAugment | undefined; readonly flow: RecipeFlow }): JSX.Element | null {
  const shown = (operation?.parameters ?? []).filter((one) => !one.inert);
  if (shown.length === 0) return null;
  return (
    <Collapsible open={step !== undefined} className="col-span-2 col-start-2">
      <CollapsibleContent className="vs-recipe-reveal overflow-hidden" data-testid={`recipe-${op}-params`}>
        {step !== undefined && shown.map((parameter) => <ParamField key={parameter.name} op={op} step={step} parameter={parameter} flow={flow} />)}
      </CollapsibleContent>
    </Collapsible>
  );
}

/** A slider's step: the largest 1, 2 or 5 of a power of ten within a tenth of the range that lands on both bounds. */
function sliderStep(parameter: AugmentParameter): number {
  if (parameter.kind === "int") return 1;
  const low = parameter.minimum ?? 0;
  const range = (parameter.maximum ?? 1) - low;
  const lands = (step: number, value: number): boolean => Math.abs(value / step - Math.round(value / step)) < 1e-9;
  for (let power = 10 ** Math.floor(Math.log10(range / 10)); power > range * 1e-6; power /= 10) {
    const step = [5, 2, 1].map((one) => one * power).find((one) => one <= range / 10 && lands(one, range) && lands(one, low));
    if (step !== undefined) return step;
  }
  return range / 10;
}

/** `±20%` for brightness's amount; the number itself for the rest. */
function paramText(op: AugmentOp, parameter: AugmentParameter, value: number): string {
  if (op === "brightness_contrast" && parameter.name === AMOUNT) return `±${Math.round(value * 100)}%`;
  return parameter.kind === "int" ? String(Math.round(value)) : String(Number(value.toFixed(3)));
}

/**
 * One parameter, drawn from what the catalog declares: a switch for a flag, a
 * slider for a number bounded on both sides — its open lower bound one step in
 * — and a field for a number that is not.
 */
function ParamField({ op, step, parameter, flow }: { readonly op: AugmentOp; readonly step: DraftAugment; readonly parameter: AugmentParameter; readonly flow: RecipeFlow }): JSX.Element {
  const id = `augment-${op}-${parameter.name}`;
  const label = paramLabel(parameter.name);
  const value = paramValue(step, parameter);
  const described = `${id}-description`;
  const description = (
    <span id={described} className="sr-only">
      {parameter.description}
    </span>
  );
  if (parameter.kind === "bool") {
    return (
      <div className="flex h-8 items-center justify-between gap-3 pt-1">
        <Label htmlFor={id} className="text-xs font-normal text-muted-foreground" title={parameter.description}>
          {label}
        </Label>
        <Switch id={id} data-testid={id} aria-describedby={described} checked={value === true} onCheckedChange={(next) => flow.setParam(op, parameter.name, next)} />
        {description}
      </div>
    );
  }
  const number = Number(value) || 0;
  if (parameter.minimum !== null && parameter.maximum !== null) {
    const unit = sliderStep(parameter);
    const lowest = parameter.exclusive_minimum ? parameter.minimum + unit : parameter.minimum;
    const decimals = Math.max(0, -Math.floor(Math.log10(unit)));
    return (
      <div className="flex h-8 items-center gap-3 pt-1">
        <span id={`${id}-label`} className="shrink-0 text-muted-foreground" title={parameter.description}>
          {label}
        </span>
        <Slider
          aria-labelledby={`${id}-label`}
          aria-describedby={described}
          data-testid={id}
          value={[Math.min(parameter.maximum, Math.max(lowest, number))]}
          min={lowest}
          max={parameter.maximum}
          step={unit}
          onValueChange={(next) => flow.setParam(op, parameter.name, (next[0] ?? number).toFixed(decimals))}
          className="flex-1"
        />
        <span className="min-w-12 shrink-0 rounded-md bg-muted px-1.5 py-0.5 text-center tabular-nums" data-testid={`${id}-value`}>
          {paramText(op, parameter, number)}
        </span>
        {description}
      </div>
    );
  }
  const invalid = flow.problems.augment.some((one) => one.startsWith(`${label} is`));
  return (
    <div className="flex h-8 items-center justify-between gap-3 pt-1">
      <Label htmlFor={id} className="text-xs font-normal text-muted-foreground" title={parameter.description}>
        {label}
      </Label>
      <InputGroup className="w-24">
        <InputGroupInput
          id={id}
          data-testid={id}
          inputMode={parameter.kind === "int" ? "numeric" : "decimal"}
          autoComplete="off"
          value={String(value)}
          aria-invalid={invalid || undefined}
          aria-describedby={invalid ? STATUS_ID : described}
          onChange={(event) => flow.setParam(op, parameter.name, event.target.value)}
          className="tabular-nums"
        />
      </InputGroup>
      {description}
    </div>
  );
}

/** The variants per training image, one to eight, with what they are for one press away beside the label. */
function Variants({ flow }: { readonly flow: RecipeFlow }): JSX.Element {
  const any = flow.draft.augments.length > 0;
  const problem = flow.problems.augment[0];
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5 pt-1">
      <div className="flex min-w-0 items-center gap-0.5">
        <span id="recipe-variants-label" className={cn("text-xs font-medium", DIM, !any && "opacity-50")}>
          Variants
        </span>
        <VariantsInfo flow={flow} />
        <span className={cn("ms-1 truncate text-muted-foreground", DIM, !any && "opacity-50")}>per training image</span>
      </div>
      <ToggleGroup
        type="single"
        variant="outline"
        spacing={0}
        size="sm"
        disabled={!any}
        value={any ? flow.draft.variants : ""}
        onValueChange={(next) => next !== "" && flow.setVariants(next)}
        aria-labelledby="recipe-variants-label"
        aria-invalid={problem !== undefined || undefined}
        aria-describedby={problem === undefined ? undefined : STATUS_ID}
        data-testid="augment-variants"
      >
        {VARIANT_CHOICES.map((count) => (
          <ToggleGroupItem key={count} value={count} className="w-7 text-xs tabular-nums" data-testid={`augment-variants-${count}`}>
            {count}
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
    </div>
  );
}

function VariantsInfo({ flow }: { readonly flow: RecipeFlow }): JSX.Element {
  const usual = flow.target?.hints.augmentation_common === true ? `Usual when training ${flow.target.label}. ` : "";
  const count = flow.draft.augments.length > 0 ? Number(flow.draft.variants) || 0 : 0;
  return (
    <ArtTip label="About variants" title="Training split only" art={<VariantsArt count={Math.max(1, count)} />} testId="augment-variants-info" contentTestId="augment-split-note">
      {usual}
      {SPLIT_NOTE}
    </ArtTip>
  );
}

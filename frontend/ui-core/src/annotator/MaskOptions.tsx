/**
 * The brush's options, in the tool's own bar: add or erase, the size, a new
 * mask, and the overlay's settings. A brush that cannot paint with the class
 * in hand says why here and offers nothing to press.
 */

import type { JSX, ReactNode } from "react";
import { Eraser, Paintbrush, Plus, Settings2, TriangleAlert, X } from "lucide-react";
import {
  Button,
  Input,
  Kbd,
  Popover,
  PopoverContent,
  PopoverTrigger,
  Slider,
  Switch,
  Tooltip,
  TooltipContent,
  TooltipTrigger,
  cn,
} from "@robomous/ui-core";
import { MAX_BRUSH_DIAMETER, MIN_BRUSH_DIAMETER } from "@visionset/annotator";

import { EditorNotice } from "./EditorNotice";
import { keepCanvasFocus } from "./keepCanvasFocus";
import type { MaskWorkspace } from "./maskWorkspace";

/** The slider's travel is the square root of the size, so small brushes get room and 1024 is still reachable. */
const toSlider = (diameter: number): number => Math.round(Math.sqrt(diameter) * 10);
const fromSlider = (value: number): number => Math.round((value / 10) ** 2);

export function OptionButton({
  label,
  shortcut,
  pressed,
  disabled,
  testId,
  onPress,
  children,
}: {
  readonly label: string;
  readonly shortcut?: string;
  readonly pressed?: boolean;
  readonly disabled?: string | null;
  readonly testId: string;
  readonly onPress: () => void;
  readonly children: ReactNode;
}): JSX.Element {
  const refused = disabled !== undefined && disabled !== null;
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          data-testid={testId}
          aria-pressed={pressed}
          aria-label={refused ? `${label} — ${disabled}` : label}
          aria-disabled={refused || undefined}
          onMouseDown={keepCanvasFocus}
          onClick={() => {
            if (!refused) onPress();
          }}
          className={cn(
            "h-8 min-w-8 gap-1.5 px-2 text-sm",
            pressed === true && "bg-accent text-accent-foreground",
            refused && "cursor-not-allowed opacity-40",
          )}
        >
          {children}
        </Button>
      </TooltipTrigger>
      <TooltipContent side="bottom">
        {refused ? disabled : label}
        {shortcut !== undefined && !refused && <Kbd>{shortcut}</Kbd>}
      </TooltipContent>
    </Tooltip>
  );
}

export function MaskOptions({ masks, classSlot }: { readonly masks: MaskWorkspace; readonly classSlot: ReactNode }): JSX.Element {
  const blocked = masks.brushBlocked;
  const target = masks.selected;
  return (
    <div className="flex min-w-0 items-center gap-3" data-testid="mask-options">
      {classSlot}
      {blocked !== null ? (
        <span role="status" className="flex items-center gap-1.5 text-sm text-foreground" data-testid="mask-refusal">
          <TriangleAlert className="size-4 shrink-0 text-warning" aria-hidden="true" />
          {blocked}
        </span>
      ) : (
        <>
          <span className="flex shrink-0 items-center gap-0.5" role="group" aria-label="Brush mode">
            <OptionButton
              label="Paint — add pixels"
              shortcut="E"
              pressed={masks.mode === "add"}
              testId="mask-mode-add"
              onPress={() => masks.setMode("add")}
            >
              <Paintbrush className="size-4" aria-hidden="true" />
              <span className="@max-[48rem]:sr-only">Paint</span>
            </OptionButton>
            <OptionButton
              label="Erase — remove pixels"
              shortcut="E"
              pressed={masks.mode === "erase"}
              testId="mask-mode-erase"
              onPress={() => masks.setMode("erase")}
            >
              <Eraser className="size-4" aria-hidden="true" />
              <span className="@max-[48rem]:sr-only">Erase</span>
            </OptionButton>
          </span>
          <label className="flex shrink-0 items-center gap-2 text-sm" data-testid="mask-size">
            <span className="text-muted-foreground @max-[48rem]:sr-only">Size</span>
            <Slider
              aria-label={`Brush size: ${masks.diameter} pixels`}
              data-testid="mask-size-slider"
              className="w-28 @max-[48rem]:hidden"
              showValue={false}
              min={toSlider(MIN_BRUSH_DIAMETER)}
              max={toSlider(MAX_BRUSH_DIAMETER)}
              step={1}
              value={[toSlider(masks.diameter)]}
              onValueChange={([next]) => {
                if (next !== undefined) masks.setDiameter(fromSlider(next));
              }}
            />
            <Input
              type="number"
              inputMode="numeric"
              aria-label="Brush size in pixels"
              data-testid="mask-size-input"
              className="h-8 w-16 px-2 text-sm tabular-nums"
              min={MIN_BRUSH_DIAMETER}
              max={MAX_BRUSH_DIAMETER}
              value={masks.diameter}
              onChange={(event) => {
                const next = Number(event.currentTarget.value);
                if (Number.isFinite(next) && next >= 1) masks.setDiameter(next);
              }}
            />
            <span className="text-xs text-muted-foreground" aria-hidden="true">
              px<span className="@max-[48rem]:hidden"> <Kbd>[</Kbd> <Kbd>]</Kbd></span>
            </span>
          </label>
          <span className="flex shrink-0 items-center gap-1.5 text-sm text-muted-foreground @max-[48rem]:sr-only" data-testid="mask-target">
            {target === null ? "A stroke starts a new mask" : `Painting mask ${target.number}`}
          </span>
          <OptionButton
            label="New mask — the next stroke starts one"
            shortcut="N"
            disabled={target === null ? "The next stroke already starts a new mask" : null}
            testId="mask-new"
            onPress={() => masks.select(null)}
          >
            <Plus className="size-4" aria-hidden="true" />
            <span className="@max-[48rem]:sr-only">New mask</span>
          </OptionButton>
        </>
      )}
      <MaskSettings masks={masks} />
    </div>
  );
}

/** The overlay's opacity and the ownership rule, behind one button. */
export function MaskSettings({ masks }: { readonly masks: MaskWorkspace }): JSX.Element {
  const percent = Math.round(masks.opacity * 100);
  return (
    <Popover>
      <Tooltip>
        <TooltipTrigger asChild>
          <PopoverTrigger asChild>
            <Button variant="ghost" size="icon" className="size-8 shrink-0" aria-label="Mask display" data-testid="mask-settings">
              <Settings2 className="size-4" aria-hidden="true" />
            </Button>
          </PopoverTrigger>
        </TooltipTrigger>
        <TooltipContent side="bottom">Mask display</TooltipContent>
      </Tooltip>
      <PopoverContent align="end" className="w-64 gap-3 rounded-xl p-3" data-testid="mask-settings-card">
        <div className="flex flex-col gap-1.5">
          <div className="flex items-baseline justify-between gap-2 text-sm">
            <span className="font-medium text-foreground">Opacity</span>
            <span className="text-xs tabular-nums text-muted-foreground">{percent}%</span>
          </div>
          <Slider
            aria-label={`Mask opacity: ${percent} percent`}
            data-testid="mask-opacity"
            showValue={false}
            min={5}
            max={100}
            step={5}
            value={[percent]}
            onValueChange={([next]) => {
              if (next !== undefined) masks.setOpacity(next / 100);
            }}
          />
        </div>
        <label className="flex items-start justify-between gap-3 text-sm">
          <span className="flex flex-col gap-0.5">
            <span className="font-medium text-foreground">One mask per pixel</span>
            <span className="text-xs leading-snug text-muted-foreground">
              Painting takes the pixels from every other mask, as a semantic map needs. Off, masks may overlap.
            </span>
          </span>
          <Switch
            aria-label="One mask per pixel"
            data-testid="mask-exclusive"
            checked={masks.exclusive}
            onCheckedChange={masks.setExclusive}
          />
        </label>
      </PopoverContent>
    </Popover>
  );
}

/** Why the last press or stroke painted nothing, on the stage beside the frame's other refusals. */
export function MaskStrokeRefusal({ masks }: { readonly masks: MaskWorkspace }): JSX.Element | null {
  if (masks.refusal === null) return null;
  return (
    <EditorNotice testId="mask-stroke-refusal" tone="warn" icon={<TriangleAlert className="size-4" />}>
      <p className="text-foreground">{masks.refusal}</p>
      <Button
        variant="ghost"
        size="sm"
        className="-ml-1.5 h-7 w-fit gap-1.5 px-1.5 text-xs text-muted-foreground"
        onMouseDown={keepCanvasFocus}
        onClick={masks.dismissRefusal}
      >
        <X className="size-3.5" aria-hidden="true" />
        Dismiss
      </Button>
    </EditorNotice>
  );
}

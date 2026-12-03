/**
 * A scan's own end of the frame pill: the zoom, and the display menu that rises
 * from it — the view preset, what the points are coloured by, their size, a
 * reset of the view, and the two regions the stage can add: the box close-ups
 * and the camera band, either switched on or off at any time.
 *
 * The menu is the pill's frames panel's sibling: the same floating surface, the
 * same rise from its button (0.96 → 1, 200ms, strong ease-out), closing on Escape
 * or a press outside it.
 */

import { SCAN_VIEW_PRESETS, colorModeAvailable, type ColorMode, type PointSample, type ScanViewPreset } from "@visionset/annotator";
import { Minus, Plus, RotateCcw, SlidersHorizontal } from "lucide-react";
import { useId, useState, type JSX, type ReactNode } from "react";

import {
  Button,
  Kbd,
  Popover,
  PopoverContent,
  PopoverTrigger,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Switch,
  cn,
} from "@robomous/ui-core";
import { DockButton } from "./FrameDock";
import { keepCanvasFocus } from "./keepCanvasFocus";
import type { PointSize, ScanDisplay } from "./scanDisplay";

const PRESET_WORD: Readonly<Record<ScanViewPreset, string>> = { perspective: "Perspective", top: "Top", front: "Front", side: "Side" };

const COLOR_MODES: readonly { readonly mode: ColorMode; readonly label: string; readonly absent: string }[] = [
  { mode: "height", label: "Height", absent: "" },
  { mode: "intensity", label: "Intensity", absent: "This scan records no intensity" },
  { mode: "rgb", label: "RGB", absent: "This scan records no colour" },
];

const SIZES: readonly { readonly size: PointSize; readonly label: string; readonly name: string }[] = [
  { size: "small", label: "S", name: "Small points" },
  { size: "medium", label: "M", name: "Medium points" },
  { size: "large", label: "L", name: "Large points" },
];

export interface ScanDisplayMenuProps {
  readonly sample: PointSample;
  readonly colorMode: ColorMode;
  readonly onColorMode: (mode: ColorMode) => void;
  readonly display: ScanDisplay;
  readonly onPreset: (preset: ScanViewPreset) => void;
  readonly onReset: () => void;
  readonly onZoom: (factor: number) => void;
  readonly onReturnFocus?: () => void;
}

export function ScanDisplayMenu({ sample, colorMode, onColorMode, display, onPreset, onReset, onZoom, onReturnFocus }: ScanDisplayMenuProps): JSX.Element {
  const [open, setOpen] = useState(false);
  return (
    <span className="flex shrink-0 items-center gap-0.5" role="group" aria-label="Zoom and display" data-testid="scan-view-controls">
      <DockButton label="Zoom out" keys={["−"]} data-testid="scan-zoom-out" onClick={() => onZoom(1.2)}>
        <Minus aria-hidden="true" />
      </DockButton>
      <DockButton label="Zoom in" keys={["+"]} data-testid="scan-zoom-in" onClick={() => onZoom(1 / 1.2)}>
        <Plus aria-hidden="true" />
      </DockButton>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <DockButton label={open ? "Hide display options" : "Display options"} tip="Display" data-state={open ? "on" : "off"} data-testid="scan-display">
            <SlidersHorizontal aria-hidden="true" />
          </DockButton>
        </PopoverTrigger>
        <PopoverContent
          side="top"
          align="end"
          sideOffset={10}
          className="vs-float vs-dock-panel w-auto gap-0 rounded-[12px] p-3 text-popover-foreground shadow-none ring-0 [--vs-dock-origin:100%_100%] data-open:animate-none"
          data-testid="scan-display-menu"
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            onReturnFocus?.();
          }}
        >
          <div className="grid grid-cols-[5.25rem_auto] items-center justify-items-start gap-x-3 gap-y-2.5">
            <Row label="View">
              <Segments
                label="View"
                testId="scan-view-preset"
                value={display.preset}
                options={SCAN_VIEW_PRESETS.map((preset) => ({ value: preset, label: PRESET_WORD[preset] }))}
                onChange={onPreset}
              />
            </Row>
            <Row label="Colour by" htmlFor="scan-color-by">
              <ColorSelect sample={sample} value={colorMode} onChange={onColorMode} />
            </Row>
            <Row label="Points">
              <Segments
                label="Point size"
                testId="scan-point-size"
                value={display.pointSize}
                options={SIZES.map((one) => ({ value: one.size, label: one.label, name: one.name }))}
                onChange={display.setPointSize}
              />
            </Row>
            <Row label="Box close-ups">
              <Switch aria-label="Box close-ups" data-testid="scan-close-ups-toggle" checked={display.closeUps} onCheckedChange={display.setCloseUps} />
            </Row>
            <Row label="Cameras">
              <Switch aria-label="Cameras" data-testid="scan-cameras-toggle" checked={display.cameras} onCheckedChange={display.setCameras} />
            </Row>
          </div>
          <div className="-mx-3 mt-3 border-t border-border px-1.5 pt-1.5 -mb-1.5">
            <Button variant="ghost" size="sm" className="h-7 w-full justify-start gap-2 px-1.5 text-xs" data-testid="reset-scan-view" onMouseDown={keepCanvasFocus} onClick={onReset}>
              <RotateCcw className="size-3.5" aria-hidden="true" />
              Reset view
              <Kbd className="ml-auto">0</Kbd>
            </Button>
          </div>
        </PopoverContent>
      </Popover>
    </span>
  );
}

function Row({ label, htmlFor, children }: { readonly label: string; readonly htmlFor?: string; readonly children: ReactNode }): JSX.Element {
  return (
    <>
      <label htmlFor={htmlFor} className="text-xs text-muted-foreground">
        {label}
      </label>
      {children}
    </>
  );
}

/** A segmented choice: the chosen segment a raised surface, never an inverted fill — the frames panel's filter. */
function Segments<T extends string>({
  label,
  testId,
  value,
  options,
  onChange,
}: {
  readonly label: string;
  readonly testId: string;
  readonly value: T | null;
  readonly options: readonly { readonly value: T; readonly label: string; readonly name?: string }[];
  readonly onChange: (value: T) => void;
}): JSX.Element {
  const group = useId();
  return (
    <div role="radiogroup" aria-label={label} id={group} data-testid={testId} className="flex w-fit gap-0.5 rounded-[8px] bg-muted p-0.5">
      {options.map((option) => {
        const on = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            role="radio"
            aria-checked={on}
            aria-label={option.name}
            data-testid={`${testId}-${option.value}`}
            onMouseDown={keepCanvasFocus}
            onClick={() => onChange(option.value)}
            className={cn(
              "flex h-6 items-center rounded-[6px] px-2 text-xs whitespace-nowrap outline-none transition-[background-color,color,box-shadow,scale] duration-100 ease-out focus-visible:ring-2 focus-visible:ring-ring active:scale-[0.96] motion-reduce:transition-none",
              on ? "bg-popover font-medium text-foreground shadow-xs ring-1 ring-foreground/8" : "text-muted-foreground hover:text-foreground",
            )}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}

/** What the points are coloured by. */
function ColorSelect({ sample, value, onChange }: { readonly sample: PointSample; readonly value: ColorMode; readonly onChange: (mode: ColorMode) => void }): JSX.Element {
  return (
    <Select
      value={value}
      onValueChange={(next) => {
        const mode = COLOR_MODES.find((one) => one.mode === next)?.mode;
        if (mode !== undefined && colorModeAvailable(sample, mode)) onChange(mode);
      }}
    >
      <SelectTrigger size="sm" id="scan-color-by" className="h-7 min-w-32 text-xs" data-testid="color-by">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {COLOR_MODES.map(({ mode, label, absent }) => {
          // A mode this scan does not record stays in the list, disabled, its reason under it.
          const available = colorModeAvailable(sample, mode);
          return (
            <SelectItem key={mode} value={mode} disabled={!available} data-testid={`color-by-${mode}`}>
              {available ? (
                label
              ) : (
                <span className="flex flex-col">
                  {label}
                  <span className="text-[11px] text-muted-foreground">{absent}</span>
                </span>
              )}
            </SelectItem>
          );
        })}
      </SelectContent>
    </Select>
  );
}

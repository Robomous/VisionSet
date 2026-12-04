/**
 * A class's colour, chosen — on the Classes page and in the new-project dialog
 * alike.
 *
 * ## The swatches are the field
 *
 * There is no field to open: the Colour row holds the swatches themselves.
 * First the colour the class's name derives (a dashed ring: not a pick of its
 * own; pressing it goes back to it), then the twelve class colours, the chosen
 * one with a check on it, and last the way to any other colour, round like the
 * rest: a "+" in a ring while the class has no colour of its own, and — once it
 * has one — that colour, checked, with a small "+" at its corner, since it still
 * opens the picker. A custom colour fills this one swatch in place rather than
 * joining the row as a new one, so nothing in the row moves — not the swatch,
 * and not the picker hanging from it — while a colour is being made. On the
 * class sheet it opens the picker from it; where the row has no room (a
 * new-project class row), the swatches sit in the colour swatch's own popover
 * and it opens the picker under them, in place.
 *
 * The check is white or near-black, whichever reads on that colour at 3:1 or
 * better — never the theme's `white`, which is not #fff and flips with the
 * theme while the swatch does not. It arrives in 150ms (a fade from half its
 * size); under reduced motion it only fades. In the compact popover the picker
 * comes out of the swatch, 4px down and in. Nothing else moves: picking,
 * dragging and typing answer at once.
 *
 * ## The picker
 *
 * A square of saturation and brightness under the hue; under it the
 * eyedropper (where the browser has one; left out, not disabled, elsewhere),
 * the hue strip and copy; then the colour written as Hex, RGB or HSL — typed or
 * pasted in any of the three. Both sliders take the arrow keys, Shift for tens.
 *
 * No opacity: the schema takes alpha, but the canvas sets its own
 * transparency on every shape and chip, so a translucent class colour would
 * only draw them fainter.
 */

import { Check, Copy, Pipette, Plus } from "lucide-react";
import { useEffect, useRef, useState, type JSX, type KeyboardEvent as ReactKeyboardEvent, type PointerEvent as ReactPointerEvent } from "react";

import { Button, Input, Popover, PopoverContent, PopoverTrigger, Select, SelectContent, SelectItem, SelectTrigger, SelectValue, ToggleGroup, ToggleGroupItem, cn } from "@robomous/ui-core";
import { CLASS_PALETTE, hexOf } from "./classFieldsRules";
import { clamp, COLOUR_FORMATS, FORMAT_LABEL, formatColour, hexToHsv, hsvToHex, inkOn, parseColour, type ColourFormat, type Hsv } from "./colourModel";

type EyeDropperCtor = new () => { open: () => Promise<{ sRGBHex: string }> };

/** The browser's eyedropper, where there is one (Chromium); `null` elsewhere. */
function eyeDropper(): EyeDropperCtor | null {
  if (typeof window === "undefined") return null;
  return (window as unknown as { EyeDropper?: EyeDropperCtor }).EyeDropper ?? null;
}

/** A round swatch's drawing: the colour, a hairline inside so a light colour keeps its edge. */
const DOT = "grid size-5 place-items-center rounded-full shadow-[inset_0_0_0_1px_oklch(0_0_0/0.1)] dark:shadow-[inset_0_0_0_1px_oklch(1_0_0/0.12)]";

/** A swatch's target: 24px round, the dot inside, press feedback. */
const CELL =
  "grid size-6 min-w-0 shrink-0 place-items-center rounded-full p-0 outline-none transition-transform duration-100 ease-out hover:bg-transparent focus-visible:ring-2 focus-visible:ring-ring/60 focus-visible:ring-offset-1 focus-visible:ring-offset-background active:scale-[0.92] data-[state=on]:bg-transparent motion-reduce:transition-none";

/** The way to another colour: a swatch's own cell, with the open state ringed. */
const CUSTOM = cn(CELL, "group relative aria-expanded:ring-2 aria-expanded:ring-ring/40 data-[state=open]:ring-2 data-[state=open]:ring-ring/40 disabled:pointer-events-none disabled:opacity-50");

/** The check on a chosen swatch, in the ink that reads on it. */
function SwatchCheck({ color, on }: { readonly color: string; readonly on: boolean }): JSX.Element {
  return (
    <Check
      aria-hidden="true"
      strokeWidth={3}
      className={cn(
        "size-3 transition-[opacity,scale] duration-150 ease-[cubic-bezier(0.23,1,0.32,1)] motion-reduce:transition-opacity",
        on ? "scale-100 opacity-100" : "scale-50 opacity-0 motion-reduce:scale-100",
      )}
      style={{ color: inkOn(color) }}
    />
  );
}

export interface ColourSwatchesProps {
  /** The declared colour, or `null` for the one the name derives. */
  readonly declared: string | null;
  /** The colour the class's name derives. */
  readonly nameColour: string;
  /** The colour the class is drawn in: the declared one, else the name's. */
  readonly swatch: string;
  readonly slot: string;
  readonly disabled?: boolean;
  /** A colour to declare, or `null` to go back to the name's. */
  readonly onChange: (color: string | null) => void;
  /** `inline` on the class sheet (the "+" opens a popover); `compact` inside a popover already (it opens in place). */
  readonly mode?: "inline" | "compact";
  /** The id of what names the row ("Colour"). */
  readonly labelledBy?: string;
}

/**
 * The face of the way to another colour: a "+" in a ring, or the custom colour
 * itself, checked, with a small "+" at its corner. The same 20px round either
 * way, so the swatch never changes size.
 */
function CustomFace({ custom }: { readonly custom: string | null }): JSX.Element {
  if (custom === null) {
    return (
      <span aria-hidden="true" className="grid size-5 place-items-center rounded-full border border-border bg-background text-muted-foreground shadow-xs transition-colors duration-100 group-hover:text-foreground">
        <Plus className="size-3" />
      </span>
    );
  }
  return (
    <>
      <span aria-hidden="true" className={DOT} style={{ background: custom }}>
        <SwatchCheck color={custom} on />
      </span>
      {/* Still the way to another colour. */}
      <span aria-hidden="true" className="absolute -right-0.5 -bottom-0.5 grid size-3 place-items-center rounded-full border border-border bg-background text-foreground shadow-xs">
        <Plus className="size-2" strokeWidth={3} />
      </span>
    </>
  );
}

/** The swatches: the name's colour, the palette, and the way to another colour (the custom one, once there is one). */
export function ColourSwatches({ declared, nameColour, swatch, slot, disabled = false, onChange, mode = "inline", labelledBy }: ColourSwatchesProps): JSX.Element {
  const declaredHex = declared === null ? null : hexOf(declared).toUpperCase();
  const picked = CLASS_PALETTE.find((color) => color === declaredHex) ?? "";
  const custom = declaredHex !== null && picked === "" ? declaredHex : null;
  const [picking, setPicking] = useState(false);
  const another = custom === null ? "Another colour" : `Another colour: ${custom}`;

  const row = (
    <div
      role="group"
      aria-labelledby={labelledBy}
      aria-label={labelledBy === undefined ? "Colour" : undefined}
      aria-description={declared === null ? "From the name" : declaredHex ?? undefined}
      data-testid={`class-colour-${slot}`}
      className="flex flex-wrap items-center gap-1"
    >
      {/* The name's colour, dashed: not a pick of its own, and the way back to it. */}
      <button
        type="button"
        disabled={disabled}
        aria-pressed={declared === null}
        aria-label="From the name"
        title={`From the name (${hexOf(nameColour)})`}
        data-testid={`class-color-name-${slot}`}
        onClick={() => onChange(null)}
        className={cn(CELL, "outline-dashed outline-1 outline-offset-0 outline-muted-foreground/50")}
      >
        <span aria-hidden="true" className={DOT} style={{ background: nameColour }}>
          <SwatchCheck color={nameColour} on={declared === null} />
        </span>
      </button>
      <ToggleGroup
        type="single"
        aria-label="Class palette"
        value={picked}
        disabled={disabled}
        onValueChange={(color) => {
          if (color !== "") onChange(color);
        }}
        className="contents"
        data-testid={`class-palette-${slot}`}
      >
        {CLASS_PALETTE.map((color) => (
          <ToggleGroupItem key={color} value={color} aria-label={color} title={color} data-testid={`class-palette-${slot}-${color.slice(1)}`} className={CELL}>
            <span aria-hidden="true" className={DOT} style={{ background: color }}>
              <SwatchCheck color={color} on={picked === color} />
            </span>
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
      {mode === "compact" ? (
        <button type="button" disabled={disabled} aria-label={another} title={another} aria-expanded={picking} data-testid={`class-color-custom-${slot}`} onClick={() => setPicking((now) => !now)} className={CUSTOM}>
          <CustomFace custom={custom} />
        </button>
      ) : (
        <Popover>
          <PopoverTrigger asChild>
            <button type="button" disabled={disabled} aria-label={another} title={another} data-testid={`class-color-custom-${slot}`} className={CUSTOM}>
              <CustomFace custom={custom} />
            </button>
          </PopoverTrigger>
          <PopoverContent side="bottom" align="end" className="w-64 p-3">
            <ColourPicker slot={slot} swatch={swatch} onPick={onChange} />
          </PopoverContent>
        </Popover>
      )}
    </div>
  );

  if (mode === "inline") return row;
  return (
    <div className="flex w-60 flex-col gap-3">
      {row}
      {picking && (
        // The picker comes out of the "+": 4px down and in, 150ms. The popover's height steps; animating it would cost layout.
        <div className="transition-[opacity,translate] duration-150 ease-[cubic-bezier(0.23,1,0.32,1)] starting:-translate-y-1 starting:opacity-0 motion-reduce:transition-opacity motion-reduce:starting:translate-y-0">
          <ColourPicker slot={slot} swatch={swatch} onPick={onChange} />
        </div>
      )}
    </div>
  );
}

/**
 * Pointer drag over a box, as fractions of it: captured on press so the drag
 * survives leaving the box, and the first frame lands where the press did.
 */
function dragHandlers(onFraction: (x: number, y: number) => void): {
  onPointerDown: (event: ReactPointerEvent<HTMLElement>) => void;
  onPointerMove: (event: ReactPointerEvent<HTMLElement>) => void;
} {
  const report = (event: ReactPointerEvent<HTMLElement>): void => {
    const box = event.currentTarget.getBoundingClientRect();
    onFraction(clamp((event.clientX - box.left) / box.width, 0, 1), clamp((event.clientY - box.top) / box.height, 0, 1));
  };
  return {
    onPointerDown: (event) => {
      if (event.button !== 0) return;
      event.currentTarget.setPointerCapture(event.pointerId);
      event.currentTarget.focus();
      report(event);
    },
    onPointerMove: (event) => {
      if (event.currentTarget.hasPointerCapture(event.pointerId)) report(event);
    },
  };
}

const THUMB = "pointer-events-none absolute size-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full";
// A white ring with a dark hairline outside it: legible on every colour under it.
const THUMB_RING = { boxShadow: "0 0 0 2.5px #fff, 0 0 0 3.5px oklch(0 0 0 / 0.22), 0 1px 3px 2px oklch(0 0 0 / 0.14)" };

/**
 * The picker: the square; the eyedropper, the hue strip and copy; the colour
 * as written. The hue is held here rather than read back off the hex: a grey
 * has no hue, and reading one back would snap the strip to red whenever the
 * square is dragged to its edge.
 */
export function ColourPicker({ slot, swatch, onPick }: { readonly slot: string; readonly swatch: string; readonly onPick: (color: string) => void }): JSX.Element {
  const [hsv, setHsv] = useState<Hsv>(() => hexToHsv(hexOf(swatch)));
  const [format, setFormat] = useState<ColourFormat>("hex");
  const [typed, setTyped] = useState<string | null>(null);
  // A colour that arrives from outside — a swatch pressed, the name's colour put back — moves the picker to it.
  const [seen, setSeen] = useState(swatch);
  if (swatch !== seen) {
    setSeen(swatch);
    if (hexOf(swatch) !== hsvToHex(hsv)) setHsv(hexToHsv(hexOf(swatch)));
  }
  const hex = hsvToHex(hsv);
  const dropper = eyeDropper();

  function pick(next: Hsv): void {
    setHsv(next);
    setTyped(null);
    onPick(hsvToHex(next));
  }
  function take(color: string): void {
    setHsv(hexToHsv(color));
    onPick(color);
  }
  function nudge(event: ReactKeyboardEvent, axis: "sv" | "h"): void {
    const step = event.shiftKey ? 10 : 1;
    const dx = event.key === "ArrowRight" ? step : event.key === "ArrowLeft" ? -step : 0;
    const dy = event.key === "ArrowUp" ? step : event.key === "ArrowDown" ? -step : 0;
    if (dx === 0 && dy === 0) return;
    event.preventDefault();
    if (axis === "h") pick({ ...hsv, h: clamp(hsv.h + dx + dy, 0, 359) });
    else pick({ ...hsv, s: clamp(hsv.s + dx, 0, 100), v: clamp(hsv.v + dy, 0, 100) });
  }
  const square = dragHandlers((x, y) => pick({ ...hsv, s: x * 100, v: (1 - y) * 100 }));
  const strip = dragHandlers((x) => pick({ ...hsv, h: Math.min(359, x * 360) }));

  return (
    <div className="flex flex-col gap-3">
      <div
        role="slider"
        tabIndex={0}
        aria-label="Saturation and brightness"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(hsv.s)}
        aria-valuetext={`Saturation ${Math.round(hsv.s)}%, brightness ${Math.round(hsv.v)}%`}
        data-testid={`class-color-field-${slot}`}
        className="relative aspect-[4/3] w-full cursor-crosshair touch-none rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
        style={{ background: `linear-gradient(to top, #000, transparent), linear-gradient(to right, #fff, hsl(${hsv.h} 100% 50%))` }}
        onKeyDown={(event) => nudge(event, "sv")}
        {...square}
      >
        <span className="pointer-events-none absolute inset-0 rounded-lg shadow-[inset_0_0_0_1px_oklch(0_0_0/0.1)]" />
        <span className={THUMB} style={{ left: `${hsv.s}%`, top: `${100 - hsv.v}%`, background: hex, ...THUMB_RING }} />
      </div>
      <div className="flex items-center gap-2">
        {dropper !== null && (
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            className="shrink-0 text-muted-foreground"
            aria-label="Pick a colour from the screen"
            data-testid={`class-color-eyedropper-${slot}`}
            onClick={() => {
              // A dismissed eyedropper rejects; that is a choice, not a failure.
              new dropper()
                .open()
                .then((result) => {
                  const color = parseColour(result.sRGBHex, "hex");
                  if (color !== null) take(color);
                })
                .catch(() => undefined);
            }}
          >
            <Pipette aria-hidden="true" />
          </Button>
        )}
        <div
          role="slider"
          tabIndex={0}
          aria-label="Hue"
          aria-valuemin={0}
          aria-valuemax={359}
          aria-valuenow={Math.round(hsv.h)}
          data-testid={`class-color-hue-${slot}`}
          className="relative mx-1.5 h-2.5 flex-1 cursor-pointer touch-none rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
          style={{ background: "linear-gradient(to right, #f00, #ff0, #0f0, #0ff, #00f, #f0f, #f00)" }}
          onKeyDown={(event) => nudge(event, "h")}
          {...strip}
        >
          <span className={cn(THUMB, "top-1/2")} style={{ left: `${(hsv.h / 360) * 100}%`, background: `hsl(${hsv.h} 100% 50%)`, ...THUMB_RING }} />
        </div>
        <CopyColour hex={hex} slot={slot} />
      </div>
      {/* The format and the value as one field, reference #27's foot. */}
      <div className="flex items-center rounded-md border border-input bg-input/20 focus-within:border-ring focus-within:ring-2 focus-within:ring-ring/30 dark:bg-input/30">
        <Select
          value={format}
          onValueChange={(next) => {
            setFormat(next as ColourFormat);
            setTyped(null);
          }}
        >
          <SelectTrigger
            size="sm"
            className="h-7 w-[4.5rem] shrink-0 rounded-r-none border-0 border-r bg-transparent text-xs text-muted-foreground shadow-none focus-visible:ring-0 dark:bg-transparent"
            aria-label="Colour format"
            data-testid={`class-color-format-${slot}`}
          >
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {COLOUR_FORMATS.map((one) => (
              <SelectItem key={one} value={one}>
                {FORMAT_LABEL[one]}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Input
          id={`class-color-hex-${slot}`}
          data-testid={`class-color-hex-${slot}`}
          aria-label={`${FORMAT_LABEL[format]} colour`}
          inputMode="text"
          autoComplete="off"
          spellCheck={false}
          value={typed ?? formatColour(hex, format)}
          onChange={(event) => {
            // Live once it is a whole colour, so a half-typed `2C6` never reaches the class.
            const text = format === "hex" ? event.target.value.replace(/[^0-9a-f#]/gi, "").slice(0, 7).toUpperCase().replace(/^#/, "") : event.target.value;
            setTyped(text);
            const color = format === "hex" ? (text.length === 6 ? parseColour(text, "hex") : null) : parseColour(text, format);
            if (color !== null) take(color);
          }}
          onPaste={(event) => {
            // A written-out colour of any format is welcome, whichever format the field is in.
            const color = parseColour(event.clipboardData.getData("text"), format);
            if (color === null) return;
            event.preventDefault();
            setTyped(null);
            take(color);
          }}
          onBlur={() => setTyped(null)}
          onKeyDown={(event) => {
            if (event.key === "Enter") event.currentTarget.blur();
          }}
          className="h-7 flex-1 rounded-l-none border-0 bg-transparent font-mono text-xs tabular-nums uppercase shadow-none focus-visible:ring-0 dark:bg-transparent"
        />
      </div>
    </div>
  );
}

/** Copy, answered with a check for a moment. */
function CopyColour({ hex, slot }: { readonly hex: string; readonly slot: string }): JSX.Element {
  const [copied, setCopied] = useState(false);
  const timer = useRef(0);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  return (
    <Button
      type="button"
      variant="ghost"
      size="icon-sm"
      className="shrink-0 text-muted-foreground"
      aria-label={copied ? "Copied" : `Copy ${hex}`}
      title={copied ? "Copied" : "Copy"}
      data-testid={`class-color-copy-${slot}`}
      onClick={() => {
        void navigator.clipboard?.writeText(hex).catch(() => undefined);
        setCopied(true);
        window.clearTimeout(timer.current);
        timer.current = window.setTimeout(() => setCopied(false), 1200);
      }}
    >
      {copied ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}
    </Button>
  );
}

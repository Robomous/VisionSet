/**
 * A class's colour, chosen: what the colour field's popover holds, on the
 * Classes page and in the new-project dialog alike.
 *
 * ## Two views, one popover
 *
 * It opens on the palette — the twelve class colours as round swatches, the
 * chosen one ringed in its own colour over a gap of the popover's surface —
 * and, last in the row, a rainbow swatch: the way to any other colour. Pressing
 * it turns the popover into the picker; ← turns it back. The popover's height
 * follows the view (`MorphHeight`, 200 ms), and the view comes in with a fade
 * and a 4px lift; under reduced motion it is simply there. A colour off the
 * palette rings the rainbow, with the colour in its middle.
 *
 * ## The picker
 *
 * A square of saturation and brightness under the hue, a hue strip, an
 * eyedropper where the browser has one (it is left out, not disabled,
 * elsewhere), and the colour written as Hex, RGB or HSL — typed or pasted in
 * any of the three. Both sliders take the arrow keys, Shift for tens.
 *
 * No opacity: the schema takes alpha, but the canvas sets its own
 * transparency on every shape and chip, so a translucent class colour would
 * only draw them fainter.
 */

import { ArrowLeft, Pipette } from "lucide-react";
import { useState, type JSX, type KeyboardEvent as ReactKeyboardEvent, type PointerEvent as ReactPointerEvent } from "react";

import { Button, Input, Select, SelectContent, SelectItem, SelectTrigger, SelectValue, ToggleGroup, ToggleGroupItem, cn } from "@robomous/ui-core";
import type { LabelClassBody } from "../screens/queries";
import { CLASS_PALETTE, hexOf } from "./classFieldsRules";
import { clamp, COLOUR_FORMATS, FORMAT_LABEL, formatColour, hexToHsv, hsvToHex, parseColour, type ColourFormat, type Hsv } from "./colourModel";
import { MorphHeight } from "./MorphHeight";

/** Every hue, round, softening to white at the middle — the way to a colour off the palette. */
const RAINBOW = "radial-gradient(circle, oklch(1 0 0 / 0.85), oklch(1 0 0 / 0) 70%), conic-gradient(from 90deg, #f00, #ff0, #0f0, #0ff, #00f, #f0f, #f00)";

const SWATCH_CELL = "grid size-8 min-w-0 place-items-center rounded-full p-0 outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring/50 data-[state=on]:bg-transparent";

type EyeDropperCtor = new () => { open: () => Promise<{ sRGBHex: string }> };

/** The browser's eyedropper, where there is one (Chromium); `null` elsewhere. */
function eyeDropper(): EyeDropperCtor | null {
  if (typeof window === "undefined") return null;
  return (window as unknown as { EyeDropper?: EyeDropperCtor }).EyeDropper ?? null;
}

export function ColourChooser({
  declared,
  slot,
  swatch,
  onChange,
}: {
  readonly declared: LabelClassBody;
  readonly slot: string;
  readonly swatch: string;
  readonly onChange: (next: LabelClassBody) => void;
}): JSX.Element {
  const declaredColor = declared.color ?? null;
  const picked = CLASS_PALETTE.find((color) => color === declaredColor?.toUpperCase()) ?? "";
  const [view, setView] = useState<"palette" | "picker">("palette");
  const setColour = (color: string | null): void => onChange({ ...declared, color });

  return (
    <MorphHeight view={view} duration={200}>
      <div
        key={view}
        className="flex flex-col gap-3 p-3 transition-[opacity,translate] duration-200 ease-out starting:translate-y-1 starting:opacity-0 motion-reduce:transition-none motion-reduce:starting:translate-y-0"
      >
        {view === "palette" ? (
          <Palette slot={slot} picked={picked} custom={declaredColor !== null && picked === "" ? declaredColor : null} onPick={setColour} onCustom={() => setView("picker")} />
        ) : (
          <Picker slot={slot} swatch={swatch} onPick={setColour} onBack={() => setView("palette")} />
        )}
        <div className="flex min-h-7 items-center justify-between gap-2 border-t pt-2">
          <span className="text-xs text-muted-foreground">{declaredColor === null ? "Derived from the name" : "Set on the class"}</span>
          {declaredColor !== null && (
            <Button variant="ghost" size="xs" data-testid={`clear-color-${slot}`} onClick={() => setColour(null)}>
              Use the name’s colour
            </Button>
          )}
        </div>
      </div>
    </MorphHeight>
  );
}

/** The twelve palette colours, then the rainbow that opens the picker. */
function Palette({
  slot,
  picked,
  custom,
  onPick,
  onCustom,
}: {
  readonly slot: string;
  readonly picked: string;
  readonly custom: string | null;
  readonly onPick: (color: string) => void;
  readonly onCustom: () => void;
}): JSX.Element {
  return (
    <div className="grid grid-cols-7 gap-1">
      <ToggleGroup
        type="single"
        aria-label="Class palette"
        value={picked}
        onValueChange={(color) => {
          if (color !== "") onPick(color);
        }}
        className="contents"
        data-testid={`class-palette-${slot}`}
      >
        {CLASS_PALETTE.map((color) => (
          <ToggleGroupItem key={color} value={color} aria-label={color} data-testid={`class-palette-${slot}-${color.slice(1)}`} className={SWATCH_CELL}>
            <span aria-hidden="true" className="vs-swatch size-5" data-ringed={picked === color ? "" : undefined} style={{ background: color, ["--vs-swatch-color" as string]: color }} />
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
      <button
        type="button"
        aria-label={custom === null ? "Another colour" : `Another colour: ${custom}`}
        data-testid={`class-color-custom-${slot}`}
        onClick={onCustom}
        className={SWATCH_CELL}
      >
        <span
          aria-hidden="true"
          className="vs-swatch grid size-5 place-items-center"
          data-ringed={custom === null ? undefined : ""}
          style={{ background: RAINBOW, ["--vs-swatch-color" as string]: custom ?? "transparent" }}
        >
          {custom !== null && <span className="size-2 rounded-full ring-1 ring-white/80" style={{ background: custom }} />}
        </span>
      </button>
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

const THUMB = "pointer-events-none absolute size-4 -translate-x-1/2 -translate-y-1/2 rounded-full";
// A white ring with a dark hairline outside it: legible on every colour under it.
const THUMB_RING = { boxShadow: "0 0 0 3px #fff, 0 0 0 4px oklch(0 0 0 / 0.2), 0 1px 3px 3px oklch(0 0 0 / 0.12)" };

/**
 * The picker: the square, the hue strip with the eyedropper beside it, and the
 * colour as written. The hue is held here rather than read back off the hex: a
 * grey has no hue, and reading one back would snap the strip to red whenever
 * the square is dragged to its edge.
 */
function Picker({ slot, swatch, onPick, onBack }: { readonly slot: string; readonly swatch: string; readonly onPick: (color: string) => void; readonly onBack: () => void }): JSX.Element {
  const [hsv, setHsv] = useState<Hsv>(() => hexToHsv(hexOf(swatch)));
  const [format, setFormat] = useState<ColourFormat>("hex");
  const [typed, setTyped] = useState<string | null>(null);
  // A colour that arrives from outside — the name's colour put back — moves the picker to it.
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
      <div className="flex items-center gap-1">
        <Button type="button" variant="ghost" size="icon-sm" className="-ml-1.5 text-muted-foreground" aria-label="Back to the palette" data-testid={`class-color-back-${slot}`} onClick={onBack}>
          <ArrowLeft aria-hidden="true" />
        </Button>
        <span className="text-xs font-medium text-muted-foreground">Another colour</span>
      </div>
      <div
        role="slider"
        tabIndex={0}
        aria-label="Saturation and brightness"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(hsv.s)}
        aria-valuetext={`Saturation ${Math.round(hsv.s)}%, brightness ${Math.round(hsv.v)}%`}
        data-testid={`class-color-field-${slot}`}
        className="relative aspect-[4/3] w-full cursor-crosshair touch-none rounded-lg outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        style={{ background: `linear-gradient(to top, #000, transparent), linear-gradient(to right, #fff, hsl(${hsv.h} 100% 50%))` }}
        onKeyDown={(event) => nudge(event, "sv")}
        {...square}
      >
        <span className="pointer-events-none absolute inset-0 rounded-lg shadow-[inset_0_0_0_1px_oklch(0_0_0/0.1)]" />
        <span className={THUMB} style={{ left: `${hsv.s}%`, top: `${100 - hsv.v}%`, background: hex, ...THUMB_RING }} />
      </div>
      <div className="flex items-center gap-2.5">
        {dropper !== null && (
          <Button
            type="button"
            variant="outline"
            size="icon-sm"
            className="shrink-0 transition-[scale] duration-100 ease-out active:scale-[0.96] motion-reduce:transition-none"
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
          className="relative mx-2 h-3 flex-1 cursor-pointer touch-none rounded-full outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
          style={{ background: "linear-gradient(to right, #f00, #ff0, #0f0, #0ff, #00f, #f0f, #f00)" }}
          onKeyDown={(event) => nudge(event, "h")}
          {...strip}
        >
          <span className={cn(THUMB, "top-1/2")} style={{ left: `${(hsv.h / 360) * 100}%`, background: `hsl(${hsv.h} 100% 50%)`, ...THUMB_RING }} />
        </div>
      </div>
      <div className="flex items-center gap-2">
        <Select
          value={format}
          onValueChange={(next) => {
            setFormat(next as ColourFormat);
            setTyped(null);
          }}
        >
          <SelectTrigger size="sm" className="w-20 shrink-0" aria-label="Colour format" data-testid={`class-color-format-${slot}`}>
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
          className="h-7 flex-1 font-mono tabular-nums uppercase"
        />
      </div>
    </div>
  );
}

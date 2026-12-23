/**
 * A small choice on the suggest bar — where the click runs, the shape it
 * returns — as a list that opens under its trigger.
 *
 * ## Why not the foundation's Select
 *
 * The foundation's `SelectContent` always opens dark (it carries the `dark`
 * class), which put two dark menus on a bar whose model list follows the page's
 * theme. So the bar's choices are built on the same primitive as the model list
 * — a `Popover` on the page's own surface, light in light and dark in dark, with
 * the same entrance — and one component draws both, so they cannot drift.
 *
 * ## A listbox, operated like one
 *
 * The panel is a `listbox` of `option`s with `aria-selected` on the chosen one.
 * It opens with focus on the chosen option; ↑/↓ (and Home/End) move it, Enter or
 * Space chooses and closes, Escape closes without choosing. A withheld option is
 * reached like the others and says why in place; choosing it does nothing. Arrow keys stop at
 * the panel (`keepArrows`), so the editor's frame shortcuts never hear them.
 * Closing hands the canvas its keyboard back when a pointer opened the panel,
 * and returns focus to the trigger when the keyboard did
 * (`useReturnFocusOnClose`).
 */

import { Check, ChevronDown } from "lucide-react";
import { useRef, useState, type JSX, type KeyboardEvent, type ReactNode } from "react";

import { Popover, PopoverContent, PopoverTrigger, cn } from "@robomous/ui-core";
import { keepArrows } from "./keepArrows";
import { useReturnFocusOnClose } from "./useReturnFocusOnClose";

export interface BarSelectOption<T extends string> {
  readonly value: T;
  readonly label: string;
  /** A line under the label saying what the choice means. */
  readonly description?: string;
  readonly icon: ReactNode;
  readonly testId: string;
  /** Why it cannot be chosen, said in the description's place. It keeps its focus, so the reason can be reached. */
  readonly withheld?: string | null;
}

export interface BarSelectProps<T extends string> {
  /** The chosen value, or `null` where none of the options is in force. */
  readonly value: T | null;
  readonly options: readonly BarSelectOption<T>[];
  readonly onChange: (value: T) => void;
  /** The trigger's accessible name, and the list's. */
  readonly label: string;
  /** What the trigger shows: an icon alone, or an icon and a word. */
  readonly display: ReactNode;
  readonly testId: string;
  /** `ghost` is borderless, for an icon-only trigger; `outline` reads as a field. */
  readonly variant?: "ghost" | "outline";
  /** Extra attributes for the trigger, for a test to read state off. */
  readonly data?: Readonly<Record<`data-${string}`, string>>;
  /** The panel's width class. */
  readonly width?: string;
  readonly onReturnFocus: (() => void) | undefined;
}

export function BarSelect<T extends string>({
  value,
  options,
  onChange,
  label,
  display,
  testId,
  variant = "outline",
  data,
  width = "w-44",
  onReturnFocus,
}: BarSelectProps<T>): JSX.Element {
  const [open, setOpen] = useState(false);
  const list = useRef<HTMLDivElement | null>(null);
  const focus = useReturnFocusOnClose(onReturnFocus);

  function optionsIn(): HTMLElement[] {
    return [...(list.current?.querySelectorAll<HTMLElement>("[role='option']") ?? [])];
  }

  function choose(option: BarSelectOption<T>): void {
    if (option.withheld != null) return;
    setOpen(false);
    if (option.value !== value) onChange(option.value);
  }

  function walk(event: KeyboardEvent<HTMLDivElement>): void {
    keepArrows(event);
    const all = optionsIn();
    const at = all.indexOf(document.activeElement as HTMLElement);
    const to =
      event.key === "ArrowDown"
        ? Math.min(all.length - 1, at + 1)
        : event.key === "ArrowUp"
          ? Math.max(0, at - 1)
          : event.key === "Home"
            ? 0
            : event.key === "End"
              ? all.length - 1
              : null;
    if (to === null) return;
    event.preventDefault();
    all[to]?.focus();
  }

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label={label}
          aria-haspopup="listbox"
          title={label}
          data-testid={testId}
          {...data}
          className={cn(
            "inline-flex h-8 shrink-0 items-center gap-1 rounded-md text-xs font-medium whitespace-nowrap outline-none select-none focus-visible:ring-2 focus-visible:ring-ring/40 data-[state=open]:bg-muted [&_svg]:size-3.5 [&_svg]:shrink-0",
            variant === "ghost" ? "px-1.5 hover:bg-muted" : "gap-1.5 border border-border bg-background px-2 hover:bg-muted",
            "transition-[background-color,transform] duration-150 ease-out active:scale-[0.96] motion-reduce:active:scale-100",
          )}
          {...focus.trigger}
        >
          {display}
          <ChevronDown aria-hidden="true" className="size-3! text-muted-foreground" />
        </button>
      </PopoverTrigger>
      <PopoverContent
        align="start"
        sideOffset={6}
        onOpenAutoFocus={(event) => {
          // Onto the chosen option, as a native select opens, rather than the first.
          event.preventDefault();
          const all = optionsIn();
          (all.find((one) => one.getAttribute("aria-selected") === "true") ?? all[0])?.focus();
        }}
        onCloseAutoFocus={focus.onCloseAutoFocus}
        className={cn("gap-0 rounded-xl p-1 [--tw-ease:cubic-bezier(0.23,1,0.32,1)]", width)}
      >
        <div ref={list} role="listbox" aria-label={label} onKeyDown={walk} className="flex flex-col gap-0.5">
          {options.map((option) => {
            const chosen = option.value === value;
            const withheld = option.withheld ?? null;
            const line = withheld ?? option.description;
            return (
              <div
                key={option.value}
                role="option"
                aria-selected={chosen}
                aria-disabled={withheld !== null || undefined}
                tabIndex={-1}
                data-testid={option.testId}
                onClick={() => choose(option)}
                onKeyDown={(event) => {
                  if (event.key !== "Enter" && event.key !== " ") return;
                  event.preventDefault();
                  choose(option);
                }}
                className={cn(
                  "relative flex cursor-default items-start gap-2 rounded-md py-1.5 pr-7 pl-2 text-xs outline-none select-none hover:bg-muted focus-visible:bg-muted focus:bg-muted [&_svg]:size-3.5 [&_svg]:shrink-0",
                  line !== undefined && "py-2",
                  withheld !== null && "cursor-not-allowed",
                )}
              >
                <span className={cn("text-muted-foreground", line !== undefined && "mt-0.5", withheld !== null && "opacity-50")}>{option.icon}</span>
                <span className="flex flex-col items-start gap-0.5">
                  <span className={cn("font-medium", withheld === null ? "text-foreground" : "text-muted-foreground")}>{option.label}</span>
                  {line !== undefined && <span className={withheld === null ? "text-muted-foreground" : "text-foreground"}>{line}</span>}
                </span>
                {chosen && <Check aria-hidden="true" className="absolute top-2 right-2 text-foreground" />}
              </div>
            );
          })}
        </div>
      </PopoverContent>
    </Popover>
  );
}

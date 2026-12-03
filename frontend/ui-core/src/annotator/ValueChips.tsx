/**
 * A row's values as small whole chips — the selected row's second line.
 *
 * A select's value or a true boolean's name stands alone; a number or a string carries its name
 * muted before it (a bare "12.5" says nothing). Chips wrap between values, never inside one, and
 * past `max` the rest fold into a "+n" chip whose tooltip says them all.
 *
 * Quiet on purpose: a muted surface and muted ink, never the class's colour — the row's dot is
 * the only colour a row carries, and a list of saturated chips reads louder than the picture.
 */

import { Tooltip, TooltipContent, TooltipTrigger, cn } from "@robomous/ui-core";
import type { JSX, ReactNode } from "react";

import type { ValueChip } from "./attributes";

/** What a chip says in words — the "+n" tooltip's line for it. */
function chipWords(chip: ValueChip): string {
  return chip.name === undefined ? chip.text : `${chip.name} ${chip.full ?? chip.text}`;
}

function Chip({ chip }: { readonly chip: ValueChip }): JSX.Element {
  return (
    <span
      className="flex h-[18px] max-w-full min-w-0 items-center gap-1 rounded-[4px] bg-muted-foreground/[0.08] px-1.5 text-[11px] whitespace-nowrap text-foreground/80"
      data-testid={`value-chip-${chip.key}`}
      title={chip.full}
    >
      {chip.name !== undefined && <span className="shrink-0 text-muted-foreground">{chip.name}</span>}
      <span className="truncate tabular-nums">{chip.text}</span>
    </span>
  );
}

export function ValueChips({
  chips,
  max = 4,
  className,
  children,
}: {
  readonly chips: readonly ValueChip[];
  readonly max?: number;
  readonly className?: string;
  /** Chips of the caller's own after the values — the row's missing ones. */
  readonly children?: ReactNode;
}): JSX.Element | null {
  if (chips.length === 0 && children === undefined) return null;
  const shown = chips.slice(0, max);
  const rest = chips.slice(max);
  return (
    <div className={cn("flex flex-wrap gap-1", className)}>
      {shown.map((chip) => (
        <Chip key={chip.key} chip={chip} />
      ))}
      {rest.length > 0 && (
        <Tooltip>
          <TooltipTrigger asChild>
            {/* Above the row's select button, which this chip's own tooltip has to be hoverable through. */}
            <span
              data-testid="value-chips-more"
              className="pointer-events-auto relative flex h-[18px] items-center rounded-[4px] px-1.5 text-[11px] text-muted-foreground tabular-nums"
            >
              +{rest.length}
            </span>
          </TooltipTrigger>
          <TooltipContent side="left">{rest.map(chipWords).join(" · ")}</TooltipContent>
        </Tooltip>
      )}
      {children}
    </div>
  );
}

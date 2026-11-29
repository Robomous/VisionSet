/**
 * What one item's menu holds, as data — drawn by `ItemMenu.tsx` behind a
 * right-click and behind the row's ⋯, so the two anchors cannot drift.
 *
 * A menu is a second door to actions the surface already has. It never decides
 * what is legal: an entry withheld by the wire arrives with its `reason`, and
 * the menu only draws it disabled, saying why (`ui-capabilities`).
 */

import type { LucideIcon } from "lucide-react";
import type { KeyboardEvent } from "react";

export interface MenuAction {
  readonly kind: "action";
  /** Stable within the menu: the React key, and the `data-testid` suffix. */
  readonly id: string;
  readonly label: string;
  readonly icon?: LucideIcon;
  /** A class colour, drawn where an icon would be. */
  readonly swatch?: string;
  /** The key that does the same thing where the surface binds one. */
  readonly shortcut?: string;
  /** Present means withheld: the entry stays, disabled, with this said under its name. */
  readonly reason?: string | null;
  readonly destructive?: boolean;
  /** The current choice among siblings — the class a shape already has. */
  readonly checked?: boolean;
  /** What the check mark is called to a screen reader; "Current" unless the surface says better. */
  readonly checkedLabel?: string;
  readonly testId?: string;
  readonly onSelect: () => void;
}

export interface MenuSub {
  readonly kind: "sub";
  readonly id: string;
  readonly label: string;
  readonly icon?: LucideIcon;
  readonly entries: readonly MenuAction[];
  readonly testId?: string;
  /** Keys the submenu answers itself — the class picker's digits. */
  readonly onKeyDown?: (event: KeyboardEvent<HTMLDivElement>) => void;
}

export type MenuEntry = MenuAction | MenuSub;

/** Groups in order, a separator between each; an empty group is dropped. */
export type MenuGroups = readonly (readonly (MenuEntry | null | false | undefined)[])[];

/** The groups as drawn: absent entries gone, then empty groups gone. */
export function presentGroups(groups: MenuGroups): readonly (readonly MenuEntry[])[] {
  return groups
    .map((group) => group.filter((entry): entry is MenuEntry => entry !== null && entry !== false && entry !== undefined))
    .filter((group) => group.length > 0);
}

export function isWithheld(action: MenuAction): boolean {
  return action.reason !== undefined && action.reason !== null;
}

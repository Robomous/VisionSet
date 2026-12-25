/**
 * One item's actions, behind two anchors: a right-click on the item
 * (`ItemContextMenu`) and its ⋯ button (`ItemMenuButton`). Both draw the same
 * `MenuGroups` with the same body, the way the canvas class picker already
 * serves its tag button and its right-click from one component.
 *
 * The foundation's menus as they are — the page's own popover surface, their enter-only
 * motion (no exit, so the next right-click is never swallowed by a closing
 * layer). Groups are split by a separator; the destructive group goes last.
 * A withheld action stays in its place, disabled, its reason on a second line
 * at full contrast: a disabled Radix item takes no pointer, so a tooltip could
 * never say it.
 *
 * Non-modal, so a right-click on the next row while one menu is open opens
 * that row's menu at once instead of only closing this one.
 */

import { Check, MoreHorizontal } from "lucide-react";
import { Fragment, type ComponentProps, type JSX, type ReactElement } from "react";

import {
  Button,
  ContextMenu,
  ContextMenuContent,
  ContextMenuItem,
  ContextMenuSeparator,
  ContextMenuShortcut,
  ContextMenuSub,
  ContextMenuSubContent,
  ContextMenuSubTrigger,
  ContextMenuTrigger,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuShortcut,
  DropdownMenuSub,
  DropdownMenuSubContent,
  DropdownMenuSubTrigger,
  DropdownMenuTrigger,
} from "@robomous/ui-core";

import { isWithheld, presentGroups, type MenuAction, type MenuEntry, type MenuGroups } from "./itemMenuModel";

/** The two foundation menus have one shape; the body is written once against it. */
interface Kit {
  readonly Item: typeof ContextMenuItem;
  readonly Separator: typeof ContextMenuSeparator;
  readonly Shortcut: typeof ContextMenuShortcut;
  readonly Sub: typeof ContextMenuSub;
  readonly SubTrigger: typeof ContextMenuSubTrigger;
  readonly SubContent: typeof ContextMenuSubContent;
}

const CONTEXT: Kit = {
  Item: ContextMenuItem,
  Separator: ContextMenuSeparator,
  Shortcut: ContextMenuShortcut,
  Sub: ContextMenuSub,
  SubTrigger: ContextMenuSubTrigger,
  SubContent: ContextMenuSubContent,
};

// The dropdown parts take the same props as the context-menu parts; only their
// Radix primitive differs.
const DROPDOWN: Kit = {
  Item: DropdownMenuItem as unknown as Kit["Item"],
  Separator: DropdownMenuSeparator as unknown as Kit["Separator"],
  Shortcut: DropdownMenuShortcut as unknown as Kit["Shortcut"],
  Sub: DropdownMenuSub as unknown as Kit["Sub"],
  SubTrigger: DropdownMenuSubTrigger as unknown as Kit["SubTrigger"],
  SubContent: DropdownMenuSubContent as unknown as Kit["SubContent"],
};

/** Icons beside 12px text: a stroke that matches its weight, not the library's heavier default. */
const STROKE = 1.75;

/** Wide enough for a reason on its second line; never wider than a short sentence. */
const SURFACE = "min-w-52 max-w-72";

/**
 * A withheld entry at full opacity, its name muted: the reason under it must
 * stay readable. Two lines put the icon on the first line, not the middle.
 */
const WITHHELD =
  "data-disabled:opacity-100 data-disabled:text-muted-foreground data-disabled:**:[svg]:text-muted-foreground/70 " +
  "data-disabled:items-start data-disabled:[&>svg]:mt-[3px] data-disabled:[&>[data-swatch]]:mt-[5px]";

function Lead({ action }: { readonly action: MenuAction }): JSX.Element | null {
  if (action.swatch !== undefined) {
    // The schema's colour, which no utility can name.
    return <span data-swatch="" aria-hidden="true" className="size-2.5 shrink-0 rounded-sm" style={{ background: action.swatch }} />;
  }
  const Icon = action.icon;
  return Icon === undefined ? null : <Icon aria-hidden="true" strokeWidth={STROKE} />;
}

function Action({ kit, action }: { readonly kit: Kit; readonly action: MenuAction }): JSX.Element {
  const withheld = isWithheld(action);
  return (
    <kit.Item
      disabled={withheld}
      variant={action.destructive === true && !withheld ? "destructive" : "default"}
      data-testid={action.testId}
      // Radix fires nothing for a disabled item: pressing a withheld entry
      // changes nothing, structurally.
      onSelect={action.onSelect}
      className={WITHHELD}
    >
      <Lead action={action} />
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="truncate">{action.label}</span>
        {withheld && <span className="text-[0.6875rem] leading-4 text-pretty text-muted-foreground">{action.reason}</span>}
      </span>
      {action.checked === true && <Check className="size-3.5" aria-label={action.checkedLabel ?? "Current"} />}
      {action.shortcut !== undefined && !withheld && <kit.Shortcut>{action.shortcut}</kit.Shortcut>}
    </kit.Item>
  );
}

function Entry({ kit, entry }: { readonly kit: Kit; readonly entry: MenuEntry }): JSX.Element {
  if (entry.kind === "action") return <Action kit={kit} action={entry} />;
  const Icon = entry.icon;
  return (
    <kit.Sub>
      <kit.SubTrigger data-testid={entry.testId}>
        {Icon !== undefined && <Icon aria-hidden="true" strokeWidth={STROKE} />}
        {entry.label}
      </kit.SubTrigger>
      <kit.SubContent className={SURFACE} onKeyDown={entry.onKeyDown}>
        {entry.entries.map((action) => (
          <Action key={action.id} kit={kit} action={action} />
        ))}
      </kit.SubContent>
    </kit.Sub>
  );
}

function Body({ kit, groups }: { readonly kit: Kit; readonly groups: MenuGroups }): JSX.Element {
  return (
    <>
      {presentGroups(groups).map((group, index) => (
        <Fragment key={group.map((entry) => entry.id).join("|")}>
          {index > 0 && <kit.Separator />}
          {group.map((entry) => (
            <Entry key={entry.id} kit={kit} entry={entry} />
          ))}
        </Fragment>
      ))}
    </>
  );
}

export interface ItemContextMenuProps {
  readonly groups: MenuGroups;
  /** The item: one element, which receives the right-click and `data-state="open"` while its menu is. */
  readonly children: ReactElement;
  /** Fires as the menu opens or closes — a surface selects what was pressed on the way. */
  readonly onOpenChange?: (open: boolean) => void;
  /** No menu at all: the browser's own comes back. */
  readonly disabled?: boolean;
  readonly testId?: string;
}

/** The right-click anchor. Opens at the pointer; Shift+F10 and the menu key open it on the focused item. */
export function ItemContextMenu({ groups, children, onOpenChange, disabled, testId }: ItemContextMenuProps): JSX.Element {
  return (
    <ContextMenu modal={false} onOpenChange={onOpenChange}>
      <ContextMenuTrigger asChild disabled={disabled}>
        {children}
      </ContextMenuTrigger>
      <ContextMenuContent className={SURFACE} data-testid={testId}>
        <Body kit={CONTEXT} groups={groups} />
      </ContextMenuContent>
    </ContextMenu>
  );
}

export interface ItemMenuButtonProps extends Omit<ComponentProps<typeof Button>, "children" | "aria-label"> {
  readonly groups: MenuGroups;
  /** The button's accessible name, the product's spelling: "Actions for Road signs". */
  readonly label: string;
  readonly menuTestId?: string;
}

/** The ⋯ anchor: the same menu, opened under the button. */
export function ItemMenuButton({ groups, label, menuTestId, className, ...props }: ItemMenuButtonProps): JSX.Element {
  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label={label} className={className} {...props}>
          <MoreHorizontal aria-hidden="true" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className={SURFACE} data-testid={menuTestId}>
        <Body kit={DROPDOWN} groups={groups} />
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/** The body alone, for a surface that owns its menu root and anchor (the annotator canvas). */
export function ItemMenuBody({ groups, as }: { readonly groups: MenuGroups; readonly as: "context" | "dropdown" }): JSX.Element {
  return <Body kit={as === "context" ? CONTEXT : DROPDOWN} groups={groups} />;
}


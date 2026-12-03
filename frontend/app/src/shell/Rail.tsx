/**
 * The application rail: the workspace's destinations.
 *
 * ## What is on it
 *
 * The mark (its row holds the collapse toggle), Projects and Models, and
 * Settings at the foot. A project's sections are not here: they are the
 * project bar's tabs (`ProjectNav`), with what each holds, so the rail stays the
 * same few global destinations on every page.
 *
 * ## Where the eye lands
 *
 * Every row is 36px on a 40px pitch inside an 8px side inset, its icon in a 40px
 * slot whose centre is x = 28 in both widths, so expanding only adds labels
 * beside icons that stay put. The first row is centred on y = 60 — the 36px tab
 * strip plus half of the 48px header every page opens with — so the current
 * destination sits on its page's title line. Settings ends 6px above a 28px foot
 * that carries the status bar's hairline across the rail, as the mark's row
 * carries the tab strip's: the frame is one line at the top and one at the
 * bottom, and nothing sits across either. The rail's edge is drawn just outside
 * its 56px, so the inset is 8px on both sides of a 40px control.
 *
 * ## Lit, inside, hovered
 *
 * Three states that never look alike. *Current* (`aria-current="page"`): the
 * `sidebar-accent` surface, an inset ring, the medium weight and full ink — the
 * ring and the weight are what tell it apart without colour. *Inside*: Projects
 * while one of its projects is open keeps full ink and the medium weight and
 * drops the surface, because the "here" is the section lit in the project bar's tabs.
 * *Hovered*: the surface at 60%, no ring, no weight.
 *
 * Collapsed there are no labels anywhere: every entry is its icon, named by its
 * accessible name and its tooltip.
 */

import { Bot, Folders, PanelLeftClose, PanelLeftOpen, Settings, type LucideIcon } from "lucide-react";
import { cn, isProjectSection, Kbd, Tooltip, TooltipContent, TooltipTrigger } from "@visionset/ui-core";
import { type JSX, type ReactNode } from "react";
import { Link, useMatch } from "react-router";

import { BrandIcon, BrandLogo } from "./Brand";

/** Where the tooltips open: 8px past the rail's edge, from a control that ends 8px inside it. */
const SIDE_OFFSET = 16;

export function Rail({ collapsed, onToggle }: { readonly collapsed: boolean; readonly onToggle: () => void }): JSX.Element {
  const onProjects = useMatch("/projects") !== null;
  const onModels = useMatch("/models") !== null;
  const onSettings = useMatch("/settings/*") !== null;
  // Inside one of its projects, Projects keeps its weight: the section is lit in the project bar.
  const inProject = isProjectSection(useMatch("/projects/:projectId/:section")?.params.section);

  return (
    <nav
      id="app-rail"
      aria-label="Main"
      data-testid="app-rail"
      data-collapsed={collapsed ? "true" : "false"}
      className={cn(
        "sticky top-0 z-30 flex h-screen shrink-0 flex-col bg-sidebar text-sidebar-foreground",
        // The edge sits just outside the box, so the 8px inset is 8px on both sides.
        "after:pointer-events-none after:absolute after:inset-y-0 after:-right-px after:w-px after:bg-sidebar-border",
        collapsed ? "w-rail" : "w-rail-expanded",
      )}
    >
      <Mark collapsed={collapsed} onToggle={onToggle} />
      {/* 6px under the mark's hairline: the first row's centre is the page header's, y = 60. */}
      <ul className="flex flex-col gap-1 px-2 pt-1.5">
        <Destination to="/projects" testId="rail-projects" label="Projects" icon={Folders} collapsed={collapsed} state={onProjects ? "current" : inProject ? "inside" : null} />
        <Destination to="/models" testId="rail-models" label="Models" icon={Bot} collapsed={collapsed} state={onModels ? "current" : null} />
      </ul>
      <ul className="mt-auto flex flex-col gap-1 px-2 pb-1.5">
        <Destination to="/settings" testId="rail-settings" label="Settings" icon={Settings} collapsed={collapsed} state={onSettings ? "current" : null} />
      </ul>
      {/* The status bar's row, continued: its hairline runs the frame's whole width. */}
      <div aria-hidden="true" className="h-7 shrink-0 border-t border-border" />
    </nav>
  );
}

/**
 * One row's geometry: 36px tall, its hit area grown to the 40px pitch by a
 * `::before` reaching into the 4px gap. Collapsed it is a 40px square-ish button
 * that shrinks a touch on press; expanded a full-width row, which does not — at
 * the same scale a 224px row's ends would travel 4px. No colour transition: the
 * rail is crossed constantly, and hover feedback that lags a pointer reads as lag.
 */
function row(collapsed: boolean): string {
  return cn(
    "relative flex h-9 shrink-0 items-center rounded-md text-[13px] outline-none",
    "before:absolute before:inset-x-0 before:-inset-y-0.5",
    "focus-visible:ring-2 focus-visible:ring-sidebar-ring",
    collapsed ? "w-10 transition-transform duration-100 ease-out active:scale-[0.96] motion-reduce:transition-none" : "w-full pr-2",
  );
}

type RowState = "current" | "inside" | null;

function tone(state: RowState): string {
  switch (state) {
    case "current":
      return "bg-sidebar-accent font-medium text-sidebar-accent-foreground ring-1 ring-sidebar-foreground/10 ring-inset";
    case "inside":
      return "font-medium text-sidebar-foreground hover:bg-sidebar-accent/60";
    default:
      return "text-sidebar-foreground/65 hover:bg-sidebar-accent/60 hover:text-sidebar-foreground";
  }
}

/** The icon's 40px slot and, expanded, the label beside it. */
function RowFace({ icon: Icon, label, collapsed, lit }: { readonly icon: LucideIcon; readonly label: string; readonly collapsed: boolean; readonly lit: boolean }): JSX.Element {
  return (
    <>
      <span className="grid h-9 w-10 shrink-0 place-items-center">
        <Icon className="size-4" strokeWidth={lit ? 1.75 : 1.5} aria-hidden="true" />
      </span>
      {!collapsed && <span className="min-w-0 flex-1 truncate text-left">{label}</span>}
    </>
  );
}

/** The label a collapsed icon carries beside it. Expanded, the label is on screen and a tooltip repeating it is noise. */
function RailTip({ label, collapsed, children }: { readonly label: ReactNode; readonly collapsed: boolean; readonly children: ReactNode }): JSX.Element {
  if (!collapsed) return <>{children}</>;
  return (
    <Tooltip>
      <TooltipTrigger asChild>{children}</TooltipTrigger>
      <TooltipContent side="right" sideOffset={SIDE_OFFSET}>
        {label}
      </TooltipContent>
    </Tooltip>
  );
}

/**
 * A workspace destination. A real link — middle-click and "open in new tab" work
 * — with `aria-current` set from the route match rather than by `NavLink`, because
 * Projects has a state `NavLink` does not: *inside*, while a project is open.
 */
function Destination({
  to,
  testId,
  label,
  icon,
  collapsed,
  state,
}: {
  readonly to: string;
  readonly testId: string;
  readonly label: string;
  readonly icon: LucideIcon;
  readonly collapsed: boolean;
  readonly state: "current" | "inside" | null;
}): JSX.Element {
  return (
    <li className="flex">
      <RailTip label={label} collapsed={collapsed}>
        <Link
          to={to}
          data-testid={testId}
          data-state={state ?? undefined}
          aria-label={label}
          aria-current={state === "current" ? "page" : undefined}
          className={cn(row(collapsed), tone(state))}
        >
          <RowFace icon={icon} label={label} collapsed={collapsed} lit={state !== null} />
        </Link>
      </RailTip>
    </li>
  );
}

/**
 * The rail's top row: identity and the collapse toggle. 36px — the tab strip's
 * height — carrying its hairline across the rail. Collapsed, the mark *is* the
 * toggle and cross-fades into the panel icon under the pointer or focus;
 * expanded, the full logo leads, its block mark on the icons' axis (x = 28), and
 * the toggle — the same 32px square in both states — ends where the rows end.
 */
function Mark({ collapsed, onToggle }: { readonly collapsed: boolean; readonly onToggle: () => void }): JSX.Element {
  const label = collapsed ? "Expand sidebar" : "Collapse sidebar";
  const toggle = {
    type: "button" as const,
    "data-testid": "rail-collapse",
    "aria-label": label,
    "aria-expanded": !collapsed,
    "aria-controls": "app-rail",
    "aria-keyshortcuts": "Meta+B Control+B",
    onClick: onToggle,
  };
  return (
    // Collapsed: 12px + 32 / 2 = 28. Expanded: the logo's mark is ~15px wide, so it starts 7.5px before the axis.
    <div className={cn("flex h-9 shrink-0 items-center border-b border-sidebar-border", collapsed ? "pl-3" : "pr-2 pl-[20.5px]")}>
      {collapsed ? (
        <ToggleTip label={label}>
          <button {...toggle} className={cn(TOGGLE, "group")}>
            {/* Both glyphs stay mounted on one grid cell and cross-fade, so the
                swap can reverse mid-way when the pointer leaves early. */}
            <BrandIcon
              testId="rail-mark"
              className={cn(
                SWAP,
                "h-5 w-auto group-hover:scale-25 group-hover:opacity-0 group-hover:blur-[4px]",
                "group-focus-visible:scale-25 group-focus-visible:opacity-0 group-focus-visible:blur-[4px]",
              )}
            />
            <PanelLeftOpen
              aria-hidden="true"
              strokeWidth={1.5}
              className={cn(
                SWAP,
                "size-4 scale-25 opacity-0 blur-[4px] group-hover:scale-100 group-hover:opacity-100 group-hover:blur-[0px]",
                "group-focus-visible:scale-100 group-focus-visible:opacity-100 group-focus-visible:blur-[0px]",
              )}
            />
          </button>
        </ToggleTip>
      ) : (
        <>
          <BrandLogo testId="rail-mark" className="h-5 w-auto shrink-0 text-sidebar-foreground" />
          <ToggleTip label={label}>
            <button {...toggle} className={cn(TOGGLE, "ml-auto")}>
              <PanelLeftClose aria-hidden="true" strokeWidth={1.5} className="size-4" />
            </button>
          </ToggleTip>
        </>
      )}
    </div>
  );
}

/** The toggle in both states: a 32px square, the rail's hover, a 40×36 hit area that stops at the row's hairline. */
const TOGGLE = cn(
  "relative grid size-8 shrink-0 place-items-center rounded-md text-sidebar-foreground/60 outline-none",
  "before:absolute before:top-1/2 before:left-1/2 before:h-9 before:w-10 before:-translate-x-1/2 before:-translate-y-1/2",
  "hover:bg-sidebar-accent hover:text-sidebar-accent-foreground focus-visible:ring-2 focus-visible:ring-sidebar-ring",
);

/** One glyph of the collapsed mark's swap: the three properties that change, on the house curve; reduced motion keeps the swap and drops the movement. */
const SWAP = cn(
  "[grid-area:1/1] shrink-0 blur-[0px]",
  "transition-[opacity,scale,filter] duration-200 ease-[cubic-bezier(0.2,0,0,1)] motion-reduce:transition-none",
);

/** The toggle's tooltip: its name and the chord, in both states — it is an icon either way. */
function ToggleTip({ label, children }: { readonly label: string; readonly children: ReactNode }): JSX.Element {
  return (
    <Tooltip>
      <TooltipTrigger asChild>{children}</TooltipTrigger>
      <TooltipContent side="right" sideOffset={SIDE_OFFSET}>
        <span className="flex items-center gap-2">
          {label}
          <Kbd>{shortcutLabel()}</Kbd>
        </span>
      </TooltipContent>
    </Tooltip>
  );
}

/** "⌘B" on Apple platforms, "Ctrl+B" elsewhere — the chord as the keyboard spells it. */
function shortcutLabel(): string {
  const platform = typeof navigator === "undefined" ? "" : navigator.userAgent;
  return /Mac|iPhone|iPad/.test(platform) ? "⌘B" : "Ctrl+B";
}

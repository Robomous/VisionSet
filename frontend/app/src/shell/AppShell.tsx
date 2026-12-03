/**
 * The application shell — the workbench: a fixed icon rail on the left, the
 * open-project tabs across the top, the status bar along the bottom, and
 * everything else belongs to the routed page.
 *
 * The rail is **not** inverted. The preset's `menuColor: inverted` reaches
 * dropdown menus, tooltips and the dialog surfaces the popover tokens serve —
 * `ui-core`'s `Menu.tsx`/`Dialog.tsx` wrap those in `dark` — but the sidebar
 * has its own eight-variable family (`sidebar`/`sidebar-foreground`/
 * `sidebar-accent`/`sidebar-border`/…) precisely so a rail can follow the
 * page's theme instead of borrowing the menu treatment. In the light theme
 * that means a **light** rail: `--sidebar` resolves to `oklch(0.985 0 0)`
 * there, a hair off `background`, distinguished by `border-sidebar-border`
 * rather than by inverting. The tabs and the status bar sit on the same tokens,
 * so the chrome reads as one frame around the page.
 *
 * What is on the rail: the mark, Projects, Models, the open project's sections
 * while one is open, and Settings at the foot — and nothing else. There is no
 * account control: VisionSet has no accounts, and which credential this browser
 * uses is Settings → Access. `Models` is one of them by a settled decision: model
 * connections are workspace infrastructure that every project uses, so they
 * cannot live inside any one project, and the rail is the only workspace-level
 * surface there is. Settings is there for the same reason: what it holds belongs
 * to the workspace or to this browser, never to a project, and the theme choice
 * lives there rather than here. The project block is the one entry that belongs
 * to a project, by a later decision (`docs/content/ui/navigation.md`, *The
 * rail*): it says where you are inside the project down to the section. The rail
 * itself — its rows, states and geometry — is `Rail.tsx`; this file owns only
 * whether it is collapsed. Anything richer growing here is exactly what the
 * **thin-app audit** exists to catch: this file is composition and identity, and
 * a capability that lands in it is one the future enterprise UI cannot reuse.
 *
 * ## The rail collapses, and the change is instant
 *
 * Collapsed (56px, the default) every entry is an icon with its label as the
 * accessible name and the tooltip, and the project block is one glyph that opens
 * a flyout; expanded (240px) the full logo, the labels and the project's name and
 * sections show. The choice persists per browser (`railState.ts`, read once in a
 * lazy initializer so the first paint is already the right width) and toggles
 * with ⌘B / Ctrl+B or from the rail's top row: collapsed, the mark itself is the
 * expand button — it turns into the panel icon under the pointer or focus — and
 * expanded, a collapse button sits at the right end of the logo's row.
 *
 * The icons are drawn light — 16px at a 1.5px stroke, the weight of the 13px
 * regular labels beside them — and in the rail's muted ink until hovered or
 * current, so two glyphs on a quiet column do not out-shout the page.
 *
 * The width does **not** animate, and neither do the labels. A panel somebody
 * flips many times a day — by a chord, as often as not — is the case where
 * motion is a cost rather than a cue, and animating `width` would re-lay out the
 * Images grid and re-fit the annotator on every frame. What keeps the change
 * legible instead is that nothing the eye is holding moves: every icon sits in
 * the same 40px-wide slot centred at x = 28 in both states, the logo's mark on
 * that same axis, and the project's glyph at the same place, so expanding only
 * *adds* labels beside things that stay put.
 *
 * ## The rail is a `<nav>` with real links
 *
 * Not a row of `div onClick`s. A router link is also the thing that makes
 * middle-click and "open in new tab" work — which on a tool people keep two
 * workspaces open in is not a detail.
 *
 * ## The shell renders a bare `<Outlet/>`; a nested layout route decides the pane
 *
 * Most of the product is a list or a form, and a padded, capped column is right
 * for those. A project is that column under its own section toolbar. Both get the
 * workbench frame — tabs above, status bar below. The annotator is neither: it is
 * the one screen somebody sits in front of for an hour, and boxing it costs real
 * pixels — `fitToViewport` derives the zoom from the pane's rect — so it stands
 * outside this shell altogether: the whole viewport, with no rail, no tabs and no
 * status bar. It is left by its own back control.
 *
 * So the choice is a **route**, not a prop and not a `useMatch` here.
 * `PaddedPane`, `ListPane` and `ProjectPane` are the `<main>`s inside the shell
 * and `routes.tsx` puts each screen under the one it wants — which keeps this file
 * composition-only and keeps `ui-core` from fighting the container with negative
 * margins. One `AppShell` sits above all of them in the route tree, so the rail is
 * continuous across panes rather than copies that must be kept identical.
 * `FullBleedPane` is the annotator's own layout route and a *sibling* of
 * `AppShell`, not a child: the rail is the shell's, so a screen without it is a
 * screen outside the shell.
 *
 * ## The document scrolls, and the chrome sticks
 *
 * The page is not boxed into an inner scroller: the document scrolls, the rail
 * and the tabs stick to the top and the status bar to the bottom. A sideways
 * overflow therefore stays a fact about the document — the thing a user drags —
 * which is what the responsive-floor checks measure. The status bar's height is
 * published as `--page-inset-bottom` so a page's own sticky bar (the Classes commit
 * bar) floats above it rather than under it, and the tab strip's as
 * `--page-inset-top`, so a page that fits itself to the window (the Images
 * section) can take exactly the height between them.
 */

import { PaddedContent, PageStatusProvider, TooltipProvider } from "@visionset/ui-core";
import { useCallback, useEffect, useState, type JSX, type ReactNode } from "react";
import { Outlet } from "react-router";

import { OpenProjectsProvider, ProjectTabs } from "./ProjectTabs";
import { Rail } from "./Rail";
import { readRailCollapsed, writeRailCollapsed } from "./railState";
import { StatusBar } from "./StatusBar";

export function AppShell(): JSX.Element {
  // A **lazy initializer**, never an effect: an effect that corrects the width
  // on mount paints the wrong one first, and a rail that visibly snaps on every
  // page load is worse than one that never collapsed.
  const [collapsed, setCollapsed] = useState(readRailCollapsed);

  const toggle = useCallback((): void => {
    setCollapsed((was) => {
      const next = !was;
      writeRailCollapsed(next);
      return next;
    });
  }, []);

  // ⌘B / Ctrl+B, the editor convention. Not while typing: in a field the chord
  // belongs to the field (and nothing in this product binds B).
  useEffect(() => {
    function onKey(event: KeyboardEvent): void {
      if (
        event.key.toLowerCase() !== "b" ||
        !(event.metaKey || event.ctrlKey) ||
        event.altKey ||
        event.shiftKey
      )
        return;
      const target = event.target as HTMLElement | null;
      if (
        target !== null &&
        (/^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName) ||
          target.isContentEditable)
      )
        return;
      event.preventDefault();
      toggle();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [toggle]);

  return (
    // The rail's labels are tooltips while it is collapsed. One provider: the
    // first label waits long enough not to fire on a pass across the rail, and
    // its neighbours then open at once rather than re-waiting the delay.
    <TooltipProvider delayDuration={500}>
      <div className="flex min-h-screen bg-background">
        <Rail collapsed={collapsed} onToggle={toggle} />

        <OpenProjectsProvider>
          <Outlet />
        </OpenProjectsProvider>
      </div>
    </TooltipProvider>
  );
}

/**
 * The workbench frame every pane but the annotator's sits in: the open-project
 * tabs, the page, the status bar — and the slot through which the page writes
 * its own facts into that bar (`PageStatus`). `min-w-0` so a wide table scrolls inside the
 * page instead of pushing the rail off the screen.
 */
function Workbench({
  children,
}: {
  readonly children: ReactNode;
}): JSX.Element {
  return (
    // 1.75rem is the status bar's `h-7` and 2.25rem the tab strip's `h-9`: the
    // chrome pinned above and below the page, which a page that fits itself to
    // the window (the Images section) reads; see "The document scrolls" above.
    <div className="flex min-w-0 flex-1 flex-col [--page-inset-bottom:1.75rem] [--page-inset-top:2.25rem]">
      {/* The page under the tabs can say its own facts in the status bar. */}
      <PageStatusProvider>
        <ProjectTabs />
        {children}
        <StatusBar />
      </PageStatusProvider>
    </div>
  );
}

/**
 * The pane every list and form gets: padded, and centred in a capped column.
 *
 * The column itself is `ui-core`'s `PaddedContent`, because the project shell
 * draws the same column under its toolbar and the two must not disagree on how
 * wide a page is.
 */
export function PaddedPane(): JSX.Element {
  return (
    <Workbench>
      <main className="min-w-0 flex-1">
        <PaddedContent>
          <Outlet />
        </PaddedContent>
      </main>
    </Workbench>
  );
}

/**
 * The pane a project gets: the whole width under the tabs, with no padding of its
 * own, because the project screen lays out its section toolbar and its content
 * itself (`ProjectShell`) — the toolbar spans the pane, and a padded pane would
 * hold it off by a gutter.
 */
export function ProjectPane(): JSX.Element {
  return (
    <Workbench>
      <main className="flex min-w-0 flex-1 flex-col">
        <Outlet />
      </main>
    </Workbench>
  );
}

/**
 * The pane a workspace list gets — Projects, Models: the whole width under the
 * tabs, unpadded and uncapped, because a list is a full-bleed table
 * (`ui-core`'s `ListPage`) whose header, toolbar and grid run edge to edge and
 * set their own inset. A capped, padded column would put a gutter and a frame
 * around a grid that is meant to be the page.
 */
export function ListPane(): JSX.Element {
  return (
    <Workbench>
      <main className="flex min-w-0 flex-1 flex-col">
        <Outlet />
      </main>
    </Workbench>
  );
}

/**
 * The layout the editing surface gets: the whole viewport, and nothing else.
 *
 * It is a sibling of `AppShell` in the route tree, so there is no rail, no tabs
 * and no status bar — and no `⌘B` chord, since that belongs to the rail. Nothing
 * the annotator renders reads a context only the shell provides (the tooltip
 * provider is the app root's), so there is nothing to re-provide here.
 *
 * `h-screen` rather than `min-h-screen` or `flex-1`: pinning the height is what
 * makes "nothing scrolls the document" structural — the only thing with
 * `overflow` is the canvas pane inside.
 */
export function FullBleedPane(): JSX.Element {
  return (
    <main className="h-screen w-full min-w-0 overflow-hidden bg-background">
      <Outlet />
    </main>
  );
}

/**
 * A client route nobody defined.
 *
 * Reached two ways, and the second is the one that needed server work: a bad
 * in-app link, and a **reload on a URL that is a client route** — which arrives at
 * the server as a request for a path no file backs. `_install_ui`'s SPA fallback
 * serves the index for it so the router gets to
 * answer, and this is the answer.
 *
 * One way on, the project list — the front door `/` itself redirects to — as a
 * link, so it opens in a new tab like any other. The address that missed is in
 * the line, and its last segment is what the drawing's box asks for.
 */

import { Button, ErrorPage } from "@visionset/ui-core";
import type { JSX } from "react";
import { Link, useLocation } from "react-router";

/** The segment the box asks for: the address's last, or the root's slash. */
function lastSegment(pathname: string): string {
  const parts = pathname.split("/").filter((part) => part !== "");
  const last = parts.at(-1) ?? "/";
  return last.length > 18 ? `${last.slice(0, 17)}…` : last;
}

export function NotFound(): JSX.Element {
  const { pathname } = useLocation();
  return (
    <ErrorPage
      data-testid="not-found"
      kind="route"
      subject={lastSegment(decodeURIComponent(pathname))}
      title="No such page"
      description={
        <>
          Nothing in VisionSet lives at
          <span className="mt-0.5 block font-mono text-xs/5 [overflow-wrap:anywhere] text-foreground">{pathname}</span>
        </>
      }
      // The padded column's height is its content's, so the page takes the
      // visible pane's: the screen less the shell's tabs and status bar (its
      // own insets) and the column's padding. The tabs stand 8px taller than
      // the status bar, and the bottom padding gives that back, so the block
      // is on the screen's centre.
      className="min-h-[calc(100svh-var(--page-inset-top,0px)-var(--page-inset-bottom,0px)-3rem)] pt-0 pb-2"
      action={
        <Button asChild className="transition-[scale] duration-100 ease-out active:scale-[0.97] motion-reduce:transition-none">
          <Link to="/projects">Back to projects</Link>
        </Button>
      }
    />
  );
}

/**
 * A page that cannot be what was asked for: an address nothing lives at, a
 * record that is gone, or a screen that stopped working. The drawing is the
 * product's own canvas with a box looking for the page (`error/ViewfinderArt`);
 * under it a headline, one line, and **one** way on.
 *
 * ## One way on
 *
 * Each of these pages has a single best next step, and it is the only control:
 * for an address or a record, the project list — a link drawn as a link
 * (`ErrorLink`), so it opens in a new tab like any other and never poses as
 * the page's action; for a screen that failed, Try again, a button because it
 * does something rather than going somewhere. A second control
 * would ask somebody who just hit a wall to choose. The browser's own Back is
 * already there, and a 404 is an answer, so "try again" would only ask the same
 * question twice. Where the host has nowhere to send anybody, there is no
 * button — never a dead one.
 *
 * ## Where it stands
 *
 * In the middle of whatever pane holds it — the shell's, or the whole window
 * for the annotator and the crash net — grown to its full height, so the block
 * sits on the screen's centre rather than at the top of a padded column.
 *
 * It arrives as the empty states do (`empty/steps.ts`): the canvas, then the
 * headline, its line and the action in reading order.
 */

import type { JSX, ReactNode } from "react";

import { Button, cn } from "@robomous/ui-core";

import { STEP, step } from "./empty/steps.js";
import { ViewfinderArt, type ErrorKind } from "./error/ViewfinderArt.js";
import type { RoutedLink } from "./routed.js";
import { WayLink } from "./WayLink.js";

export type { ErrorKind } from "./error/ViewfinderArt.js";

/** The press every pressable here shares: 97%, 100ms. */
const PRESS = "transition-[scale] duration-100 ease-out active:scale-[0.97] motion-reduce:transition-none";

const WORDS = {
  title: step({ at: 300, from: 6, for: 300 }),
  line: step({ at: 350, from: 4, for: 300 }),
  action: step({ at: 400, from: 4, for: 280 }),
} as const;

export interface ErrorPageProps {
  readonly kind: ErrorKind;
  readonly title: string;
  readonly description?: ReactNode;
  /**
   * What the drawing's box asks for or names: the address's last segment for
   * a page that does not exist ("overvew?"), the record's noun for one that is
   * gone ("project · gone"). A failed screen's box says "error".
   */
  readonly subject?: string;
  /** The one way on (`ErrorLink`, or a host's own link), or nothing. */
  readonly action?: ReactNode;
  /** The headline's level: the page's own `h1`, or lower where the page is shown inside another (the styleguide). */
  readonly heading?: "h1" | "h2" | "h3";
  readonly className?: string;
  readonly "data-testid"?: string;
}

export function ErrorPage({ kind, title, description, subject = "page", action, heading: Heading = "h1", className, "data-testid": testId }: ErrorPageProps): JSX.Element {
  return (
    <div
      className={cn("flex min-h-full min-w-0 flex-1 flex-col items-center justify-center px-4 py-10 text-center sm:px-6", className)}
      data-testid={testId}
      data-error-page={kind}
    >
      <div className="flex max-w-full flex-col items-center">
        <ViewfinderArt kind={kind} subject={subject} />
        <Heading className={cn("mt-7 font-heading text-base font-semibold tracking-tight text-balance", STEP)} style={WORDS.title}>
          {title}
        </Heading>
        {description !== undefined && description !== null && (
          <p className={cn("mt-1.5 max-w-sm text-sm/6 text-pretty break-words text-muted-foreground", STEP)} style={WORDS.line}>
            {description}
          </p>
        )}
        {action !== undefined && action !== null && (
          <div className={cn("mt-5", STEP)} style={WORDS.action}>
            {action}
          </div>
        )}
      </div>
    </div>
  );
}

/**
 * The page's one way on, back to somewhere that is on record: a link, drawn as
 * one (`WayLink`) — a real `href`, routed by the host on a plain click, its
 * arrow pointing back. Not a filled button: going somewhere is not an action.
 */
export function ErrorLink({ to, children, "data-testid": testId }: { readonly to: RoutedLink; readonly children: ReactNode; readonly "data-testid"?: string }): JSX.Element | null {
  return (
    <WayLink href={to.href} onNavigate={to.onNavigate} direction="back" data-testid={testId}>
      {children}
    </WayLink>
  );
}

/** The press class, for a host's own action beside the page (`ErrorBoundary`'s buttons). */
export function ErrorAction({ children, onClick, "data-testid": testId }: { readonly children: ReactNode; readonly onClick: () => void; readonly "data-testid"?: string }): JSX.Element {
  return (
    <Button className={PRESS} data-testid={testId} onClick={onClick}>
      {children}
    </Button>
  );
}

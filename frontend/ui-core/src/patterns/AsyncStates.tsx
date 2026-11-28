/**
 * Loading, empty and error — the three states `DESIGN.md` says every async surface
 * must cover, as three components so that "covered" is a thing a reviewer can see
 * rather than a thing a screen claims.
 *
 * They are conventions, not policy: none of them fetches, retries or knows what an
 * API is. The data shell wires them to the query layer; the shapes are decided
 * here so that eight screens do not each invent one.
 *
 * ## Why the error state takes a `code`
 *
 * The API's error body is `{code, message, detail?, incident_id?}` and its whole
 * argument is that **clients branch on `code`, never on the status** — two 409s
 * exist and only one is retryable with a flag. A component that rendered only the
 * message would throw away the field that decides whether a retry is even
 * offered, so `ErrorState` takes the code, shows the message, and puts the
 * incident id where a person can quote it. What a retry *does* is the caller's.
 */

import { TriangleAlert } from "lucide-react";
import type { JSX, ReactNode } from "react";

import { cn, Alert, AlertDescription, AlertTitle, Button, Skeleton } from "@robomous/ui-core";

import { EmptyArt, type EmptyArtName } from "./EmptyArt.js";
import { STEP, STEPS } from "./empty/steps.js";

export interface LoadingStateProps {
  /** How many placeholder rows. Match the shape being waited for. */
  readonly rows?: number;
  readonly className?: string;
  readonly label?: string;
}

/**
 * Skeleton rows that occupy the space the data will.
 *
 * `aria-busy` with a visually hidden label, because the skeletons themselves are
 * `aria-hidden` — a screen reader announcing eight grey rectangles is worse than
 * silence, and silence with no explanation is worse than "Loading".
 */
export function LoadingState({
  rows = 3,
  className,
  label = "Loading",
}: LoadingStateProps): JSX.Element {
  return (
    <div aria-busy="true" className={cn("flex flex-col gap-2", className)}>
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }, (_, index) => (
        <Skeleton key={index} className="h-10 w-full" />
      ))}
    </div>
  );
}

export interface EmptyStateProps {
  readonly title: ReactNode;
  readonly description?: ReactNode;
  /** One primary action, per `DESIGN.md`. Two is a decision, not an empty state. */
  readonly action?: ReactNode;
  /** The space's own drawing. Without one, the front card holds `icon`. */
  readonly art?: EmptyArtName;
  readonly icon?: ReactNode;
  /**
   * `compact` inside a pane, a sheet or a form: a smaller drawing and smaller
   * type. `inline` where a table or a list has no rows: the drawing's front
   * card alone, and the headline and its line read as one sentence.
   */
  readonly size?: "default" | "compact" | "inline";
  /**
   * `top` for a view's own empty state: one spot on the screen for every view
   * (`.vs-empty-top` in styles.css) rather than centred in whatever height is
   * left, so every empty state — none yet, none matching, the next step, on
   * any section — lands on the same pixels, which do not move with the
   * window's height. Always the default size.
   */
  readonly place?: "middle" | "top";
  readonly className?: string;
  readonly "data-testid"?: string;
}

function present(node: ReactNode): boolean {
  return node !== undefined && node !== null && node !== false;
}

/**
 * An invitation: a drawing, a headline naming the space, one line of body and
 * one verb-first action.
 *
 * It is not a card. The drawing is the only thing here with a surface — a
 * border around the whole state would put a box around something whose point
 * is that nothing is here yet. In a flex column it takes the room it is given
 * and centres in it; anywhere else it is as tall as its content.
 *
 * The pointer lifts the drawing's front card while it is over the invitation
 * itself (`group/empty`), never the empty page around it. It arrives as one
 * gesture: the drawing's window, its front card and mark, then the headline,
 * its line and the action in reading order (`empty/steps.ts`); in a table row
 * all of it at once.
 */
export function EmptyState({
  title,
  description,
  action,
  art,
  icon,
  size = "default",
  place = "middle",
  className,
  "data-testid": testId,
}: EmptyStateProps): JSX.Element {
  const drawing = <EmptyArt {...(art === undefined ? {} : { name: art })} icon={icon} size={size} />;
  if (size === "inline") {
    return (
      <div className={cn("flex min-w-0 flex-1 flex-col items-center justify-center px-6 py-8 text-center", className)} data-testid={testId}>
        <div className={cn("group/empty flex max-w-full flex-col items-center gap-3", STEP)} style={STEPS.inline}>
          {drawing}
          <p className="max-w-md text-sm text-pretty text-muted-foreground">
            <span className="text-foreground">{title}</span>
            {present(description) && <> {description}</>}
          </p>
          {present(action) && action}
        </div>
      </div>
    );
  }
  const compact = size === "compact";
  return (
    <div
      className={cn("flex min-w-0 flex-1 flex-col items-center text-center", place === "top" ? "justify-start" : "justify-center", compact ? "px-4 py-6" : place === "top" ? "vs-empty-top px-6" : "px-6 py-10", className)}
      data-testid={testId}
    >
      <div className="group/empty flex max-w-full flex-col items-center">
        {drawing}
        <p className={cn("font-heading font-semibold tracking-tight text-balance", compact ? "mt-3 text-sm" : "mt-6 text-base", STEP)} style={STEPS.title}>
          {title}
        </p>
        {present(description) && (
          <p className={cn("mt-1.5 text-pretty text-muted-foreground", compact ? "max-w-xs text-xs/5" : "max-w-sm text-sm/6", STEP)} style={STEPS.line}>
            {description}
          </p>
        )}
        {present(action) && (
          <div className={cn("mt-4", STEP)} style={STEPS.action}>
            {action}
          </div>
        )}
      </div>
    </div>
  );
}

export interface ErrorStateProps {
  /**
   * The API error body's `code`. The field a client is supposed to branch on,
   * and the one a bug report should quote — so it is rendered on the meta line
   * below rather than as the heading. A kernel identifier is not a title.
   */
  readonly code?: string;
  /** What went wrong, in a sentence. `refusalProse` is where callers get one. */
  readonly message: ReactNode;
  readonly incidentId?: string;
  readonly onRetry?: () => void;
  readonly retryLabel?: string;
  readonly className?: string;
}

export function ErrorState({
  code,
  message,
  incidentId,
  onRetry,
  retryLabel = "Try again",
  className,
}: ErrorStateProps): JSX.Element {
  // `refusalProse` writes the code into its own last-resort sentence, for the
  // sites that show no code of their own. Here that sentence is the heading and
  // the code would land twice, so the meta line yields to it.
  const codeIsInTheSentence = typeof message === "string" && code !== undefined && message.includes(code);
  const meta = [
    ...(code === undefined || codeIsInTheSentence ? [] : [code]),
    ...(incidentId === undefined ? [] : [`Incident ${incidentId}`]),
  ];

  return (
    <Alert variant="destructive" className={className}>
      <AlertTitle>
        <span className="flex items-center gap-2">
          <TriangleAlert className="size-4 shrink-0" aria-hidden="true" />
          {message}
        </span>
      </AlertTitle>
      <AlertDescription>
      {meta.length > 0 && (
        <p className="font-mono text-xs" data-testid="error-code">
          {meta.join(" · ")}
        </p>
      )}
      {onRetry !== undefined && (
        <Button type="button" variant="outline" size="sm" className="mt-3" onClick={onRetry}>
          {retryLabel}
        </Button>
      )}
      </AlertDescription>
    </Alert>
  );
}

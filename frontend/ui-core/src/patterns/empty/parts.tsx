/**
 * What the empty states' drawings are made of: skeleton lines, marks, a row,
 * and the accent-washed square that holds a space's subject.
 */

import type { JSX, ReactNode } from "react";

import { cn } from "@robomous/ui-core";

import { ACCENT, ACCENT_LINE, ACCENT_TINT, MARK } from "./accent.js";

/** A skeleton line: a word or a sentence that is not there yet. */
export function Bar({ w, className }: { readonly w: string; readonly className?: string }): JSX.Element {
  return <span className={cn("block h-1.5 shrink-0 rounded-full bg-muted-foreground/15", className)} style={{ width: w }} />;
}

export function Ring({ className }: { readonly className?: string }): JSX.Element {
  return <span className={cn("block size-2.5 shrink-0 rounded-full border border-muted-foreground/25", className)} />;
}

export function Box({ className }: { readonly className?: string }): JSX.Element {
  return <span className={cn("block size-2.5 shrink-0 rounded-[3px] bg-muted-foreground/12", className)} />;
}

/** A row of the window behind: a mark, a line, and a short figure at its end. */
export function Line({ lead, w, end = true, fade = 1 }: { readonly lead?: ReactNode; readonly w: string; readonly end?: boolean; readonly fade?: number }): JSX.Element {
  return (
    <div className="flex items-center gap-2" style={{ opacity: fade }}>
      {lead}
      <Bar w={w} />
      {end && <Bar w="14%" className="ml-auto" />}
    </div>
  );
}

/** The front card's own icon in an accent-washed square: the space's subject. */
export function Subject({ children, className }: { readonly children: ReactNode; readonly className?: string }): JSX.Element {
  return <span className={cn("flex size-6 shrink-0 items-center justify-center rounded-md border", ACCENT_LINE, ACCENT_TINT, ACCENT, MARK, className)}>{children}</span>;
}

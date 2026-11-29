/**
 * The Settings page's parts, in the sheet language Models, Projects and the
 * Dataset already speak (DESIGN.md, *Settings*): a 48px band per section, and
 * fields as the icon that names them,
 * their label on one column, the value, and the field's action as a quiet
 * button at the row's end.
 */

import { Check, Copy, type LucideIcon } from "lucide-react";
import { useEffect, useRef, useState, type JSX, type ReactNode } from "react";

import { cn } from "@robomous/ui-core";
import { PAGE_INSET } from "../../patterns/ListPage";
import { SWAP, SWAP_OUT } from "../images/ImageParts";

/** A section's band: the icon that names it and its title — the app's 48px band. */
export function SectionBand({ icon: Icon, title, id }: { readonly icon: LucideIcon; readonly title: string; readonly id: string }): JSX.Element {
  return (
    <div className={cn("flex h-12 items-center gap-2.5", PAGE_INSET)}>
      <Icon aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" strokeWidth={1.75} />
      <h2 id={id} className="text-sm font-semibold tracking-tight">
        {title}
      </h2>
    </div>
  );
}

/** The fields under a band: on the page's inset, and never wider than a line can be read. */
export function SectionBody({ children }: { readonly children: ReactNode }): JSX.Element {
  return (
    <div className={cn("pb-3", PAGE_INSET)}>
      <div className="flex max-w-4xl flex-col">{children}</div>
    </div>
  );
}

/**
 * A field: the icon that names it and its label, the value — with what it
 * means quieter after it — and its action at the row's end. Labels share one
 * column, so the values start on one edge and the column is scanned by shape.
 */
export function FieldRow({
  icon: Icon,
  label,
  hint,
  action,
  testId,
  children,
}: {
  readonly icon: LucideIcon;
  readonly label: string;
  readonly hint?: ReactNode;
  readonly action?: ReactNode;
  readonly testId?: string;
  readonly children: ReactNode;
}): JSX.Element {
  return (
    <div
      data-testid={testId}
      className="grid min-h-11 grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 border-b border-border/60 py-2 last:border-b-0 sm:grid-cols-[11rem_minmax(0,1fr)_auto]"
    >
      <span className="col-span-full flex min-w-0 items-center gap-1.5 text-sm text-muted-foreground sm:col-span-1">
        <Icon aria-hidden="true" className="size-3.5 shrink-0" strokeWidth={1.5} />
        <span className="truncate">{label}</span>
      </span>
      <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-0.5 text-sm">
        {children}
        {hint !== undefined && hint !== null && <span className="text-xs text-pretty text-muted-foreground">{hint}</span>}
      </div>
      <div className="flex items-center justify-end gap-1">{action}</div>
    </div>
  );
}

/**
 * A row action's press: down to 97% in 100 ms on the ease-out, and nothing on
 * hover — these sit in a list the pointer sweeps (craft: *Button Press*,
 * *Hover Restraint*). The same press the batch panel's controls carry.
 */
export const ROW_PRESS = "transition-[background-color,scale] duration-100 ease-out active:scale-[0.97] motion-reduce:transition-none";

export function Code({ children, className }: { readonly children: ReactNode; readonly className?: string }): JSX.Element {
  return <code className={cn("font-mono text-[0.6875rem] break-all text-muted-foreground", className)}>{children}</code>;
}

/** On or off, as the product's small chip: a dot and the word. */
export function StateChip({ on, testId }: { readonly on: boolean; readonly testId?: string }): JSX.Element {
  return (
    <span
      data-testid={testId}
      className={cn(
        "inline-flex h-5 items-center gap-1.5 rounded-full px-2 text-[0.6875rem] font-medium",
        on ? "bg-success/15 text-success" : "bg-muted text-muted-foreground",
      )}
    >
      <span className="size-1.5 rounded-full bg-current" aria-hidden="true" />
      {on ? "Enabled" : "Off"}
    </span>
  );
}

/**
 * Copies an environment variable's name: the Images facts' copy button, its
 * icon cross-fading to a check once the clipboard took it. A refused clipboard
 * leaves the copy icon — the name stays selectable beside it.
 */
export function CopyName({ name, testId }: { readonly name: string; readonly testId?: string }): JSX.Element {
  const [copied, setCopied] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const copy = async (): Promise<void> => {
    try {
      await navigator.clipboard.writeText(name);
    } catch {
      // Refused (or no clipboard): the copy icon stays, and the name beside it is still selectable.
      setCopied(false);
      return;
    }
    setCopied(true);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setCopied(false), 1400);
  };
  return (
    <button
      type="button"
      data-testid={testId}
      aria-label={copied ? `Copied ${name}` : `Copy ${name}`}
      title="Copy the variable’s name"
      onClick={() => {
        void copy();
      }}
      // 28px to see, 40px to hit: the field action's size (DESIGN.md, *Fact sections*).
      className={cn(
        "relative grid size-7 place-items-center rounded-md text-muted-foreground outline-none after:absolute after:-inset-1.5 hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring",
        ROW_PRESS,
      )}
    >
      <Copy aria-hidden="true" strokeWidth={1.5} className={cn(SWAP, "size-3.5", copied && SWAP_OUT)} />
      <Check aria-hidden="true" strokeWidth={2} className={cn(SWAP, "size-3.5 text-success", !copied && SWAP_OUT)} />
    </button>
  );
}

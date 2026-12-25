/**
 * A native `<table>` in the design system's table card, for the few tables
 * `DataTable` does not carry: a row named by a header cell of its own
 * (`th scope="row"`), or columns that set their own width.
 *
 * Everything else — rows of data under shared columns — is a `DataTable`
 * (`@robomous/ui-core`). The card, bands, padding and hover here are its look,
 * so the two read as one table side by side.
 *
 * The card draws the border and the focus ring; the scroller inside it is a tab
 * stop only while the table is wider than the card, so the arrow keys can reach
 * what is past the edge.
 */

import { useEffect, useState, type ComponentProps, type JSX } from "react";

import { cn } from "@robomous/ui-core";

/** The header band, over a `thead`. */
export const TABLE_BAND = "border-b bg-muted/40";
/** A body row. */
export const TABLE_ROW = "border-b last:border-b-0 hover:bg-muted/40";
/** A header cell, of a column or of a row. */
export const TABLE_HEAD = "h-10 px-3 text-start align-middle font-normal whitespace-nowrap text-muted-foreground first:ps-4 last:pe-4";
/** A data cell. */
export const TABLE_CELL = "px-3 py-3 align-middle whitespace-nowrap first:ps-4 last:pe-4";

export function NativeTable({ className, "aria-label": label, ...props }: ComponentProps<"table"> & { readonly "aria-label": string }): JSX.Element {
  const [scroller, setScroller] = useState<HTMLDivElement | null>(null);
  const [overflows, setOverflows] = useState(false);
  useEffect(() => {
    if (scroller === null || typeof ResizeObserver === "undefined") return;
    const measure = (): void => setOverflows(scroller.scrollWidth > scroller.clientWidth);
    const observer = new ResizeObserver(measure);
    observer.observe(scroller);
    if (scroller.firstElementChild !== null) observer.observe(scroller.firstElementChild);
    return () => observer.disconnect();
  }, [scroller]);
  return (
    <div className="w-full overflow-hidden rounded-surface border bg-card has-[>:focus-visible]:focus-ring">
      <div ref={setScroller} className="w-full overflow-x-auto outline-none" {...(overflows ? { tabIndex: 0, role: "region", "aria-label": label } : {})}>
        <table className={cn("w-full text-[13px]/5", className)} aria-label={label} {...props} />
      </div>
    </div>
  );
}

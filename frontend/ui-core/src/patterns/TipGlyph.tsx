/**
 * What opens an info, warning or drawing card: a glyph, not a button.
 *
 * The card explains; nothing happens when the glyph is pressed, so it is not
 * drawn as something to press — no hover ground, no press scale, the arrow
 * cursor, and a press neither opens nor shuts the card. It opens on hover and
 * on focus, as before: the glyph stays one Tab stop, so the keyboard reaches
 * the same words the pointer does, and Escape shuts it. To assistive technology
 * it is an image named for what it explains (`role="img"`), its card's words
 * its description.
 *
 * **Aligned to the text, not to a box.** It is the size of the text it sits
 * in (1em), set 4px after the word it belongs to, and nudged half a pixel down: a circle centred
 * on the line box sits above the lowercase letters' middle, where the eye
 * expects it. Its hover target reaches 6px past the glyph on every side
 * (`after:`), so it is as easy to find as the button it replaces.
 */

import type { ComponentProps, JSX, PointerEvent, ReactNode } from "react";

import { cn } from "@robomous/ui-core";

export function TipGlyph({
  label,
  tone = "info",
  size = "auto",
  className,
  children,
  onPointerDown,
  ...rest
}: Omit<ComponentProps<"span">, "children"> & {
  /** The glyph's name: *About <the field>*, or the warning's title. */
  readonly label: string;
  readonly tone?: "info" | "warning";
  /**
   * `auto` (the default) is the size of the text it sits in, so it matches its
   * word wherever it goes — 12px beside a form label, 14px beside a heading;
   * `sm` and `md` fix it at 12 or 14px.
   */
  readonly size?: "auto" | "sm" | "md";
  /** The lucide glyph, sized by this component. */
  readonly children: ReactNode;
}): JSX.Element {
  return (
    <span
      // One Tab stop, so the card opens on focus; not a control, so an image.
      tabIndex={0}
      role="img"
      aria-label={label}
      {...rest}
      onPointerDown={(event: PointerEvent<HTMLSpanElement>) => {
        onPointerDown?.(event);
        // A press is not an action here: it neither shuts the card nor moves focus.
        event.preventDefault();
      }}
      className={cn(
        "relative ml-1 inline-grid shrink-0 translate-y-[0.5px] cursor-default place-items-center rounded-full outline-none",
        "after:absolute after:-inset-1.5 after:content-['']",
        "focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:ring-offset-1 focus-visible:ring-offset-background",
        size === "sm" ? "size-3 [&>svg]:size-3" : size === "md" ? "size-3.5 [&>svg]:size-3.5" : "size-[1em] [&>svg]:size-[1em]",
        tone === "warning" ? "text-warning" : "text-muted-foreground",
        className,
      )}
    >
      {children}
    </span>
  );
}

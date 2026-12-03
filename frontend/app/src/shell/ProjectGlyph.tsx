/**
 * A project's initial on the hue hashed from its name with `classColor`, so a
 * project keeps its colour wherever it is drawn: on its open tab, in the `+`
 * menu, and as the rail's project block (and, collapsed, the tile that opens it).
 *
 * The initial's ink is chosen per hue (`glyphInk.ts`): the palette closes bare
 * `white`, so the `text-white` this glyph once asked for produced no CSS and the
 * initial fell back to the surrounding text colour — dark on every hue.
 */

import { classColor, cn } from "@visionset/ui-core";
import type { JSX } from "react";

import { glyphInk } from "./glyphInk";

/** `tab`: 14px with an 8px initial, beside a 13px name. `rail`: 20px with a 10px initial, in the rail's 40px icon slot. */
export function ProjectGlyph({ name, size = "tab", className }: { readonly name: string; readonly size?: "tab" | "rail"; readonly className?: string }): JSX.Element {
  const ground = classColor(undefined, name);
  return (
    <span
      aria-hidden="true"
      className={cn(
        "grid shrink-0 place-items-center leading-none font-semibold",
        size === "tab" ? "size-3.5 rounded-[3px] text-[8px]" : "size-5 rounded-[5px] text-[10px]",
        glyphInk(ground),
        className,
      )}
      style={{ background: ground }}
    >
      {name.slice(0, 1).toUpperCase()}
    </span>
  );
}

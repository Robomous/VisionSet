/**
 * The shapes a class is drawn with, as chips named for them.
 *
 * One chip per geometry, in the order the class declares them, in the word
 * every surface uses (`geometryLabel`, capitalised — never the wire value).
 * Chips rather than the shapes' illustrations: a name is read at a glance where
 * a drawing has to be learned, and it is the same word as the *Drawn as*
 * field's own chips. The classes table and the read-only class view share it,
 * so the two cannot spell a class's shapes apart.
 *
 * They wrap, and are never clipped: a narrow column makes a second line, not a
 * truncated name.
 */

import type { JSX } from "react";

import { Badge, cn } from "@robomous/ui-core";

import { geometryLabel } from "../data/geometryCategory";
import type { GeometryType } from "../screens/queries";

/** A shape's name as a chip reads it: the word, with its first letter up. */
function shapeName(geometry: GeometryType): string {
  const word = geometryLabel(geometry);
  return word.charAt(0).toUpperCase() + word.slice(1);
}

export function GeometryChips({
  geometries,
  label = "Shapes",
  className,
}: {
  readonly geometries: readonly GeometryType[];
  /** What the list is called to a screen reader. */
  readonly label?: string;
  readonly className?: string;
}): JSX.Element {
  return (
    <ul aria-label={label} className={cn("m-0 flex list-none flex-wrap items-center gap-1 p-0", className)}>
      {geometries.map((geometry) => (
        <li key={geometry} className="flex" data-testid={`shape-chip-${geometry}`}>
          <Badge variant="outline">{shapeName(geometry)}</Badge>
        </li>
      ))}
    </ul>
  );
}

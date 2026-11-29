/**
 * The empty states' drawings: a quiet window of skeleton lines behind, and one
 * card in front — the thing the space is for — with one element picked out in
 * the accent (green only for success, red only for an error). Every motif is
 * written once as its two layers; `EmptyArt` composes them, and a table row's
 * empty state draws the front card alone.
 */

import { AlertCircle, CircleCheck, Clock3, Folders, ImagePlus, Search, Tags, Upload, X } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "@robomous/ui-core";

import { ACCENT, ACCENT_FILL, ACCENT_HALO, ACCENT_LINE, ACCENT_SOFT, ACCENT_TINT, MARK } from "./accent.js";
import { Bar, Box, Line, Ring, Subject } from "./parts.js";

export interface Motif {
  /** What sits in the window behind the front card. */
  readonly back: ReactNode;
  /** The front card: the one thing the empty space is for. */
  readonly hero: ReactNode;
}

const ICON = "size-3.5";
const STROKE = 1.75;

const list = (lead: () => ReactNode): ReactNode => (
  <div className="flex flex-col gap-2.5">
    {["62%", "48%", "56%", "36%"].map((w, i) => (
      <Line key={w} lead={lead()} w={w} fade={1 - i * 0.22} />
    ))}
  </div>
);

/** A row: the subject's mark, a name and a figure. */
function row(mark: ReactNode): ReactNode {
  return (
    <div className="flex items-center gap-2.5">
      {mark}
      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
        <Bar w="70%" className="bg-muted-foreground/30" />
        <Bar w="42%" />
      </div>
      <Bar w="16%" />
    </div>
  );
}

/** A space with no drawing of its own: a row whose subject is the icon given. */
export function plainMotif(icon: ReactNode): Motif {
  return { back: list(() => <Box />), hero: row(<Subject className="[&>svg]:size-3.5 [&>svg]:stroke-[1.75]">{icon}</Subject>) };
}

export const MOTIFS = {
  /** Projects: a list row, the project's own icon picked out. */
  projects: { back: list(() => <Box />), hero: row(<Subject><Folders className={ICON} strokeWidth={STROKE} /></Subject>) },
  /** Assets: three tiles, the middle one the place for the first image. */
  images: {
    back: (
      <div className="flex flex-col gap-2.5">
        <Bar w="40%" />
        {list(() => <Ring />)}
      </div>
    ),
    hero: (
      <div className="grid grid-cols-3 gap-2">
        {[0, 1, 2].map((i) =>
          i === 1 ? (
            <span key={i} className={cn("flex aspect-[4/3] items-center justify-center rounded-md border", ACCENT_LINE, ACCENT_TINT, ACCENT, MARK)}>
              <ImagePlus className="size-4" strokeWidth={STROKE} />
            </span>
          ) : (
            <span key={i} className="flex aspect-[4/3] flex-col justify-end gap-1 rounded-md border border-muted-foreground/10 bg-muted/60 p-1.5">
              <Bar w="70%" />
              <Bar w="45%" />
            </span>
          ),
        )}
      </div>
    ),
  },
  /** Classes: chips, one of them the class about to be made. */
  classes: {
    back: list(() => <Ring />),
    hero: (
      <div className="flex items-center gap-1.5">
        {["w-7", "w-9", "w-6", "w-8"].map((w) => (
          <span key={w} className={cn("h-3.5 rounded-full bg-muted-foreground/15", w)} />
        ))}
        <span className={cn("flex h-3.5 items-center gap-1 rounded-full px-1.5", ACCENT_FILL, MARK)}>
          <Tags className="size-2.5 text-background" strokeWidth={2} />
          <span className="block h-1 w-4 rounded-full bg-background/80" />
        </span>
      </div>
    ),
  },
  /** Models: a model and the workspace, the connection between them picked out. */
  models: {
    back: list(() => <Box />),
    hero: (
      <div className="flex items-center">
        <span className="flex h-7 flex-1 items-center gap-1.5 rounded-full border border-muted-foreground/12 bg-muted/60 px-1.5">
          <span className="size-4 rounded-full bg-muted-foreground/20" />
          <Bar w="50%" />
        </span>
        <span className="flex h-3 w-6 flex-col justify-between">
          <span className={cn("block h-0.5 rounded-full", ACCENT_FILL)} />
          <span className={cn("block h-0.5 rounded-full", ACCENT_FILL)} />
        </span>
        <span className={cn("flex h-7 flex-1 items-center justify-end gap-1.5 rounded-full border px-1.5", ACCENT_LINE, ACCENT_TINT, MARK)}>
          <Bar w="44%" className={ACCENT_SOFT} />
          <span className={cn("size-4 rounded-full", ACCENT_FILL)} />
        </span>
      </div>
    ),
  },
  /** Dataset: columns not there yet, dashed, and the first one in picked out. */
  dataset: {
    back: list(() => <Ring />),
    hero: (
      <div className="flex h-12 items-end gap-2 border-b border-muted-foreground/15 px-1">
        {[40, 72, 52, 88, 60].map((h) => (
          <span key={h} className="flex-1 rounded-t-[3px] border border-b-0 border-dashed border-muted-foreground/30" style={{ height: `${h}%` }} />
        ))}
        <span className={cn("flex-1 origin-bottom rounded-t-[3px] border border-b-0", ACCENT_LINE, ACCENT_TINT, MARK)} style={{ height: "96%" }} />
      </div>
    ),
  },
  /** Versions: a timeline, the first version's mark picked out. */
  versions: {
    back: (
      <div className="relative flex flex-col gap-3 pl-1">
        <span className="absolute top-1 bottom-1 left-[8.5px] w-px bg-muted-foreground/20" />
        {["58%", "44%", "52%", "34%"].map((w, i) => (
          <Line key={w} lead={<Ring className="relative bg-background" />} w={w} fade={1 - i * 0.22} end={false} />
        ))}
      </div>
    ),
    hero: (
      <div className="flex items-center gap-2.5">
        <Bar w="12%" />
        <span className={cn("size-3 shrink-0 rounded-full ring-4", ACCENT_FILL, ACCENT_HALO, MARK)} />
        <Bar w="52%" className="bg-muted-foreground/30" />
        <Clock3 className="ml-auto size-3.5 text-muted-foreground/60" strokeWidth={STROKE} />
      </div>
    ),
  },
  /** No match: a search field, its caret in the accent, a clear button. */
  search: {
    back: list(() => null),
    hero: (
      <div className="flex items-center gap-2">
        <Search className="size-3.5 text-muted-foreground/70" strokeWidth={STROKE} />
        <Bar w="38%" className="bg-muted-foreground/30" />
        <span className={cn("block h-3 w-0.5 rounded-full", ACCENT_FILL, MARK)} />
        <span className="ml-auto flex size-3.5 items-center justify-center rounded-full bg-muted-foreground/15 text-muted-foreground">
          <X className="size-2.5" strokeWidth={2.25} />
        </span>
      </div>
    ),
  },
  /** Done, nothing left: a row whose mark is success's green. */
  success: {
    back: list(() => <Ring />),
    hero: (
      <div className="flex items-center gap-2.5">
        <CircleCheck className={cn("size-5 shrink-0 fill-success text-background", MARK)} strokeWidth={2} />
        <Bar w="44%" className="bg-muted-foreground/30" />
        <Bar w="14%" className="ml-auto" />
      </div>
    ),
  },
  /** Not found, or broken: a row whose mark is the error's red. */
  error: {
    back: list(() => null),
    hero: (
      <div className="flex items-center gap-2.5">
        <AlertCircle className={cn("size-5 shrink-0 fill-destructive text-background", MARK)} strokeWidth={2} />
        <Bar w="28%" className="bg-muted-foreground/30" />
        <Bar w="18%" className="rotate-6" />
        <Bar w="14%" className="ml-auto" />
      </div>
    ),
  },
  /** A table of batches with none: the upload that makes the first, picked out. */
  batches: { back: list(() => <Box />), hero: row(<Subject><Upload className="size-3" strokeWidth={STROKE} /></Subject>) },
} as const satisfies Record<string, Motif>;

/** The spaces that have a drawing of their own. */
export type EmptyArtName = keyof typeof MOTIFS;

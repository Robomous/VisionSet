/**
 * The frame's tags, where the eye already is: a row of chips on the stage, to the right of
 * the ⓘ. Nothing to open to know the state — the tags the frame has, or *No tags*.
 *
 * A tag is a whole-picture label, not a shape: it has no row in the objects list, and it used
 * to be visible only by opening the rail's tags popover. The row says them in place — the
 * class colour and the value word, as many as four and then *+n* — and one press on it opens
 * that same popover (`TagsPanel`, which is where tags are edited) under the row. The rail's
 * button and the `T` key open the same one.
 *
 * ## Nothing moves for it
 *
 * The row is absolutely positioned at the stage's top, beside the ⓘ's 32px corner, so no
 * notice, picture or control shifts when a tag is added or removed. While the ⓘ card is open
 * the card grows over it, so the row fades out and leaves the tab order (`hidden`).
 *
 * **Nothing at all** when the schema declares no tag class: a row saying *No tags* on a
 * project that cannot have any would claim something is missing.
 */

import { isTaggableClass, tagsFor, taggedClassNames, type AnnotatorStore, type LabelClass } from "@visionset/annotator";
import { useAnnotatorSnapshot } from "@visionset/annotator/react";
import { Tag } from "lucide-react";
import type { JSX } from "react";

import { Kbd, Tooltip, TooltipContent, TooltipTrigger, cn } from "@robomous/ui-core";
import { classColor } from "../palette";
import { keepCanvasFocus } from "./keepCanvasFocus";
import { RAW_SCORE_NOTE, formatScore } from "./reviewQueue";

/** How many tags are named before the rest fold into *+n*. */
const SHOWN = 4;

export interface FrameTagsProps {
  readonly store: AnnotatorStore;
  /** Whether the tags popover is open — the row is lit while it is. */
  readonly open: boolean;
  /** Whether the ⓘ card is open over this corner. */
  readonly hidden: boolean;
  /** Open the tags popover under the row, or close it. */
  readonly onPress: (row: HTMLElement) => void;
}

export function FrameTags({ store, open, hidden, onPress }: FrameTagsProps): JSX.Element | null {
  const snapshot = useAnnotatorSnapshot(store);
  const tagClasses = snapshot.document.schema.classes.filter(isTaggableClass);
  if (tagClasses.length === 0) return null;
  const tagged = taggedClassNames(snapshot.document);
  // The schema's order, so a chip does not jump about as tags are toggled.
  const active = tagClasses.filter((declared) => tagged.has(declared.name));
  const shown = active.slice(0, SHOWN);
  const more = active.length - shown.length;
  const modelTag = (name: string): { readonly score: number | null } | null => {
    const tag = tagsFor(snapshot.document, name).find((one) => one.provenance === "model");
    return tag === undefined ? null : { score: tag.confidence };
  };
  const summary =
    active.length === 0
      ? "none"
      : active
          .map((declared) => {
            const model = modelTag(declared.name);
            if (model === null) return declared.name;
            return `${declared.name} (model${model.score === null ? ", no score" : `, score ${formatScore(model.score)}`})`;
          })
          .join(", ");

  return (
    <div
      inert={hidden}
      data-stage-ui
      data-hidden={hidden}
      className={cn(
        "pointer-events-auto absolute top-0 left-10 max-w-[calc(100%-2.5rem)] transition-opacity duration-100 ease-out",
        "data-[hidden=true]:pointer-events-none data-[hidden=true]:opacity-0 motion-reduce:transition-none",
      )}
    >
      <Tooltip>
        <TooltipTrigger asChild>
          <button
            type="button"
            data-testid="frame-tags"
            aria-label={`Frame tags: ${summary}`}
            aria-haspopup="dialog"
            aria-expanded={open}
            aria-keyshortcuts="T"
            onMouseDown={keepCanvasFocus}
            onClick={(event) => onPress(event.currentTarget)}
            className={cn(
              "vs-stage-chip flex h-8 max-w-full items-center overflow-hidden gap-1.5 rounded-[10px] bg-background pr-2 pl-2.5 text-xs outline-none",
              "transition-[background-color,scale] duration-100 ease-out hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring/40 active:scale-[0.97] motion-reduce:transition-none",
              open && "bg-muted",
            )}
          >
            <Tag className="size-3.5 shrink-0 text-muted-foreground" strokeWidth={1.75} aria-hidden="true" />
            {active.length === 0 ? (
              <span className="text-muted-foreground" data-testid="frame-tags-empty">
                No tags
              </span>
            ) : (
              <>
                {shown.map((declared) => (
                  <TagChip key={declared.name} declared={declared} model={modelTag(declared.name)} />
                ))}
                {more > 0 && (
                  <span className="shrink-0 text-muted-foreground tabular-nums" data-testid="frame-tags-more">
                    +{more}
                  </span>
                )}
              </>
            )}
          </button>
        </TooltipTrigger>
        {!open && (
          <TooltipContent side="bottom">
            Frame tags <Kbd className="ml-1">T</Kbd>
          </TooltipContent>
        )}
      </Tooltip>
    </div>
  );
}

/** A tag as a quiet chip: its colour and its word. A state is never colour alone, so the word is always there. */
function TagChip({
  declared,
  model,
}: {
  readonly declared: LabelClass;
  readonly model: { readonly score: number | null } | null;
}): JSX.Element {
  return (
    // 4px: the button's 10px corner less the 6px between the chip and its edge.
    <span
      className="flex h-5 min-w-0 shrink-0 items-center gap-1.5 rounded-[4px] bg-muted-foreground/10 px-1.5 font-medium whitespace-nowrap text-foreground"
      data-testid={`frame-tag-chip-${declared.name}`}
      data-provenance={model === null ? "other" : "model"}
      title={model === null ? undefined : RAW_SCORE_NOTE}
    >
      <span aria-hidden="true" className="size-1.5 shrink-0 rounded-full" style={{ background: classColor(declared, declared.name) }} />
      {declared.name}
      {model !== null && (
        <span className="font-normal text-muted-foreground tabular-nums">
          {model.score === null ? "model" : formatScore(model.score)}
        </span>
      )}
    </span>
  );
}

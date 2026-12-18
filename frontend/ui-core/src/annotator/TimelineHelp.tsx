/**
 * What every sign of the sequence timeline means, behind a help button at the
 * end of its legend. Each sign is drawn with the cell's own icon or classes,
 * beside the words the legend uses.
 */

import { Button, Popover, PopoverContent, PopoverTrigger } from "@robomous/ui-core";
import { CircleHelp } from "lucide-react";
import { useId, type JSX } from "react";

import { PROGRESS_LABEL } from "../screens/batchState";
import type { AssetProgress } from "../screens/queries";
import { SequenceMarkIcon, TimelineSign } from "./TrackTimeline";
import { SCORE_RULES, TIMELINE_HELP, type HelpSign } from "./trackTimelineModel";

export const TIMELINE_HELP_LABEL = "What the marks mean";

// The strip draws annotated and accepted in one tint, so they share a swatch.
const PROGRESS_TINTS: readonly (readonly AssetProgress[])[] = [["unannotated"], ["pre_labeled"], ["annotated", "accepted"], ["review_pending"], ["skipped"]];

function SignIcon({ sign }: { readonly sign: HelpSign }): JSX.Element {
  return sign.kind === "mark" ? <SequenceMarkIcon mark={sign.mark} className="size-3" /> : <TimelineSign sign={sign.sign} />;
}

export function TimelineHelp(): JSX.Element {
  const heading = useId();
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button
          variant="ghost"
          size="icon-xs"
          className="shrink-0 text-muted-foreground focus-visible:ring-2 focus-visible:ring-foreground pointer-coarse:size-10"
          aria-label={TIMELINE_HELP_LABEL}
          data-testid="timeline-help"
        >
          <CircleHelp aria-hidden="true" />
        </Button>
      </PopoverTrigger>
      <PopoverContent
        side="bottom"
        align="end"
        collisionPadding={8}
        aria-labelledby={heading}
        data-testid="timeline-help-panel"
        className="w-80 max-w-[calc(100vw-1rem)] gap-0 p-0"
        onKeyDown={(event) => {
          // React bubbles the portalled press to the Tracks panel, whose own Escape would close it too.
          if (event.key === "Escape") event.stopPropagation();
        }}
      >
        <div
          tabIndex={0}
          className="flex max-h-[min(28rem,calc(var(--radix-popover-content-available-height)-1rem))] flex-col gap-3 overflow-x-hidden overflow-y-auto rounded-lg p-3 outline-none focus-visible:ring-2 focus-visible:ring-foreground"
        >
          <h3 id={heading} className="text-sm font-medium text-foreground">
            {TIMELINE_HELP_LABEL}
          </h3>
          {TIMELINE_HELP.map((group) => (
            <div key={group.heading} role="group" className="flex flex-col gap-1.5" aria-label={group.heading}>
              <h4 className="text-xs font-medium text-muted-foreground">{group.heading}</h4>
              <ul className="flex flex-col gap-1.5">
                {group.entries.map((entry) => (
                  <li key={entry.words} className="grid grid-cols-[1rem_minmax(0,1fr)] gap-x-2" data-testid="timeline-help-entry">
                    <span className="flex h-4 items-center justify-center">
                      <SignIcon sign={entry.sign} />
                    </span>
                    <div className="min-w-0">
                      <p className="font-medium text-foreground">{entry.words}</p>
                      <p className="text-pretty text-muted-foreground">{entry.meaning}</p>
                      {entry.sign.kind === "sign" && entry.sign.sign === "progress" && (
                        <ul className="mt-1 flex flex-wrap gap-x-2.5 gap-y-0.5 text-muted-foreground" aria-label="Progress tints">
                          {PROGRESS_TINTS.map((tint) => (
                            <li key={tint[0]} className="flex items-center gap-1" data-testid="timeline-help-tint">
                              <TimelineSign sign="progress" progress={tint[0]} /> {tint.map((one) => PROGRESS_LABEL[one]).join(" or ")}
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          <ul className="flex list-disc flex-col gap-1 border-t border-border pt-2 pl-4 text-pretty text-muted-foreground" aria-label="About the scores">
            {SCORE_RULES.map((rule) => (
              <li key={rule}>{rule}</li>
            ))}
          </ul>
        </div>
      </PopoverContent>
    </Popover>
  );
}

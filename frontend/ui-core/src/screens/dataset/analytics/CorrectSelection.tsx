/** The gallery's action on everything it shows: send that selection to correction. */

import { GitBranchPlus } from "lucide-react";
import { useId, useRef, useState, type ComponentProps, type JSX } from "react";

import { Button } from "@robomous/ui-core";

import { CorrectSelectionDialog, type CorrectedSelection } from "./CorrectSelectionDialog";

/** The button, with the reason beside it while there is no selection to send. */
export function CorrectSelectionButton({ withheld, ...props }: ComponentProps<typeof Button> & { readonly withheld: string | null }): JSX.Element {
  const why = useId();
  return (
    <>
      {withheld !== null && (
        <span id={why} className="text-xs text-muted-foreground" data-testid="correct-selection-withheld">
          {withheld}
        </span>
      )}
      <Button variant="outline" size="sm" data-testid="correct-selection" disabled={withheld !== null} aria-describedby={withheld === null ? undefined : why} {...props}>
        <GitBranchPlus data-icon="inline-start" aria-hidden="true" className="size-3.5" />
        Correct selection
      </Button>
    </>
  );
}

export interface CorrectSelectionProps {
  readonly projectId: string;
  readonly datasetId: string | undefined;
  /** What the gallery shows, or why there is no selection to send. */
  readonly selection: CorrectedSelection | { readonly withheld: string };
  readonly onMeasureAgain: () => void;
  readonly onOpenBatch: ((batchId: string) => void) | undefined;
}

export function CorrectSelection({ projectId, datasetId, selection, onMeasureAgain, onOpenBatch }: CorrectSelectionProps): JSX.Element {
  // Held from the press: a re-read behind the dialog must not swap in another selection.
  const [opened, setOpened] = useState<CorrectedSelection | null>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  return (
    <>
      <CorrectSelectionButton
        ref={trigger}
        withheld={"withheld" in selection ? selection.withheld : null}
        onClick={() => {
          if ("token" in selection) setOpened(selection);
        }}
      />
      {opened !== null && (
        <CorrectSelectionDialog
          projectId={projectId}
          datasetId={datasetId}
          selection={opened}
          returnFocus={() => trigger.current}
          onClose={() => setOpened(null)}
          onMeasureAgain={onMeasureAgain}
          onOpenBatch={onOpenBatch}
        />
      )}
    </>
  );
}

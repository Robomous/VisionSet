/** Names what Analytics is measuring and saves it as a view, saying first what exactly will be kept. */

import { useState, type FormEvent, type JSX } from "react";

import { Alert, AlertDescription, AlertTitle, Button, Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle, FieldDescription, FieldError, Input, Label } from "@robomous/ui-core";

import { asApiError } from "../../../data/errors";
import { refusalProse } from "../../../data/refusals";
import { focusQuietly } from "../../../patterns/iconFocus";
import type { AnalyticsResult, AnalyticsScope } from "../../analyticsQueries";
import { useCreateCurationView } from "../../curationViewQueries";
import type { AnalyticsViewState } from "./analyticsState";
import { reasonProse } from "./analyticsWords";
import { savedBucket, specOf } from "./savedViewSpec";
import { stateWords } from "./savedViewWords";
import { useOnePress } from "./useOnePress";

export interface SaveViewDialogProps {
  readonly projectId: string;
  readonly scope: AnalyticsScope;
  /** The version's name on screen: "Working copy", "v1". */
  readonly title: string;
  readonly state: AnalyticsViewState;
  readonly result: AnalyticsResult | undefined;
  /** The control that opened it. */
  readonly returnFocus: () => HTMLElement | null;
  readonly onClose: () => void;
  readonly onSaved: (name: string) => void;
}

const WHY = {
  shared: "Another bar in this answer has the same key, and a saved view keeps only the key.",
  partial: "Not every bar of this answer has been read, so another one may have the same key, and a saved view keeps only the key.",
} as const;

const NAME_REFUSED: readonly string[] = ["CURATION_VIEW_NAME_TAKEN", "INVALID_NAME"];

export function SaveViewDialog({ projectId, scope, title, state, result, returnFocus, onClose, onSaved }: SaveViewDialogProps): JSX.Element {
  const create = useCreateCurationView(projectId);
  const press = useOnePress();
  const [name, setName] = useState("");
  const [widened, setWidened] = useState(false);
  const bucket = savedBucket(state, result);
  const label = state.bucket?.label ?? "";
  const kept = bucket.kind === "one" ? `only ${label}` : "everything counted";

  function submit(event: FormEvent): void {
    event.preventDefault();
    press((settled) =>
      create.mutate(
        { name: name.trim(), spec: specOf(scope, state, bucket.kind === "one" ? bucket.key : null) },
        {
          onSuccess: ({ view }) => {
            onSaved(view.name);
            onClose();
          },
          onSettled: settled,
        },
      ),
    );
  }

  return (
    <Dialog open onOpenChange={(next) => !next && onClose()}>
      <DialogContent
        data-testid="save-view-dialog"
        // Radix gives the focus back to a DialogTrigger only, and this dialog has none.
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          const back = returnFocus();
          if (back !== null) focusQuietly(back);
        }}
      >
        <DialogTitle>Save this view</DialogTitle>
        <DialogDescription>Saves the question, not its answer. Run or freeze it from Saved views to keep a list of items to review.</DialogDescription>
        <form className="flex flex-col gap-3" onSubmit={submit}>
          <dl className="flex flex-col gap-1 text-sm" data-testid="save-view-summary">
            <div className="flex gap-2">
              <dt className="w-20 shrink-0 text-muted-foreground">Version</dt>
              <dd className="min-w-0 break-words">{title}</dd>
            </div>
            <div className="flex gap-2">
              <dt className="w-20 shrink-0 text-muted-foreground">Measures</dt>
              <dd className="min-w-0 break-words">{stateWords(state)}</dd>
            </div>
            <div className="flex gap-2">
              <dt className="w-20 shrink-0 text-muted-foreground">Selection</dt>
              <dd className="min-w-0 break-words">{kept}</dd>
            </div>
          </dl>
          {bucket.kind === "unclear" && (
            <Alert data-testid="save-view-unclear">
              <AlertTitle>{label} cannot be saved on its own</AlertTitle>
              <AlertDescription>
                <p>{WHY[bucket.why]}</p>
                <label className="mt-2 flex items-center gap-2 text-sm">
                  <input type="checkbox" className="accent-primary" data-testid="save-view-widen" checked={widened} onChange={(event) => setWidened(event.target.checked)} />
                  Save everything counted instead of {label}.
                </label>
              </AlertDescription>
            </Alert>
          )}
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="save-view-name">Name</Label>
            <Input
              id="save-view-name"
              data-testid="save-view-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="small-signs"
              autoComplete="off"
              autoFocus
              aria-describedby={create.isError ? "save-view-rules save-view-error" : "save-view-rules"}
              aria-invalid={(create.isError && NAME_REFUSED.includes(asApiError(create.error).code)) || undefined}
            />
            <FieldDescription id="save-view-rules">Lowercase letters, digits, dots, hyphens and underscores. Unique in this project.</FieldDescription>
          </div>
          {create.isError && <FieldError id="save-view-error" data-testid="save-view-error">{reasonProse(refusalProse(create.error))}</FieldError>}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" data-testid="save-view-submit" disabled={name.trim() === "" || create.isPending || (bucket.kind === "unclear" && !widened)}>
              {create.isPending ? "Saving…" : "Save view"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

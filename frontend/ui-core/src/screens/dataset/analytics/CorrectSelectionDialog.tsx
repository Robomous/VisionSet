/**
 * Names the corrections of a selection, says what the server would create and
 * leave out under that name, and then what it did. Confirming waits for the plan
 * of the name as typed: an earlier one stays in place, dimmed, until then.
 */

import { useId, useRef, useState, type FormEvent, type JSX } from "react";

import { Button, Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle, FieldError, Input, Label, cn } from "@robomous/ui-core";

import { asApiError } from "../../../data/errors";
import { refusalProse } from "../../../data/refusals";
import { LoadingState } from "../../../patterns/AsyncStates";
import { focusQuietly } from "../../../patterns/iconFocus";
import { useCorrectionPlan, useCreateSelectionCorrections, type CorrectionLeftOut } from "../../selectionCorrectionQueries";
import { SETTLE_MS, useSettled } from "../recipe/assessment";
import { reasonProse } from "./analyticsWords";
import { assetsWords, createdWords, leftOutWords, planWords, suggestedName } from "./correctionWords";
import { FOCUS_OUTLINE } from "./focusOutline";
import { useOnePress } from "./useOnePress";

export interface CorrectedSelection {
  readonly token: string;
  /** What the gallery calls it: a bar's label, or everything counted. */
  readonly title: string;
  /** What the suggested name is made from. */
  readonly about: string;
}

export interface CorrectSelectionDialogProps {
  readonly projectId: string;
  readonly datasetId: string | undefined;
  readonly selection: CorrectedSelection;
  /** The control that opened it. */
  readonly returnFocus: () => HTMLElement | null;
  readonly onClose: () => void;
  readonly onMeasureAgain: () => void;
  readonly onOpenBatch: ((batchId: string) => void) | undefined;
}

const MEASURE_AGAIN: ReadonlySet<string> = new Set(["ANALYTICS_SELECTION_STALE", "ANALYTICS_TOKEN_INVALID"]);

/** The server's plan for the name as typed, and whether it is that name's and just read. */
function useCurrentPlan(token: string, name: string, enabled: boolean) {
  const settled = useSettled(name, SETTLE_MS);
  const query = useCorrectionPlan(token, settled, enabled);
  const plan = query.isError ? undefined : query.data;
  const asked = name !== "" && settled === name && !query.isFetching;
  return { query, plan, current: plan !== undefined && asked && !query.isPlaceholderData, unread: query.isError && asked };
}

function summaryWords(name: string, { plan, current, unread }: ReturnType<typeof useCurrentPlan>): string {
  if (name === "") return "Type a name to see what will be created.";
  if (plan !== undefined && current) return planWords(plan);
  return unread ? "What can be corrected could not be read." : "Checking what can be corrected…";
}

export function CorrectSelectionDialog({ projectId, datasetId, selection, returnFocus, onClose, onMeasureAgain, onOpenBatch }: CorrectSelectionDialogProps): JSX.Element {
  const create = useCreateSelectionCorrections(projectId, datasetId, selection.token);
  const press = useOnePress();
  const summary = useId();
  const nameField = useRef<HTMLInputElement>(null);
  const [typed, setTyped] = useState(() => suggestedName(selection.about));
  const name = typed.trim();
  const created = create.data;
  const planned = useCurrentPlan(selection.token, name, created === undefined);
  const ready = planned.current && planned.plan?.can_create === true && !create.isPending;

  function submit(event: FormEvent): void {
    event.preventDefault();
    if (!ready) return;
    press((done) => create.mutate(name, { onSettled: done }));
  }

  async function readAgain(pressed: HTMLElement): Promise<void> {
    create.reset();
    const { isSuccess } = await planned.query.refetch();
    // Success removes the pressed button, which would drop its focus on the dialog. Focus moved meanwhile stays.
    const at = document.activeElement;
    if (isSuccess && (at === pressed || at === document.body || at?.getAttribute("role") === "dialog")) nameField.current?.focus();
  }

  function close(): void {
    // Closing mid-request would leave its outcome unsaid.
    if (!create.isPending) onClose();
  }

  return (
    <Dialog open onOpenChange={(next) => !next && close()}>
      <DialogContent
        className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-lg"
        data-testid="correct-selection-dialog"
        // Radix gives the focus back to a DialogTrigger only, and this dialog has none.
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          const back = returnFocus();
          if (back !== null) focusQuietly(back);
        }}
      >
        <DialogTitle>{created === undefined ? "Correct this selection" : "Corrections created"}</DialogTitle>
        <DialogDescription className="min-w-0 break-words">
          {created === undefined
            ? `${selection.title}: each batch these assets came from gets a new draft batch that corrects it. Completed batches and releases stay as they are.`
            : "Each one is a draft: approve it to start correcting its labels."}
        </DialogDescription>
        <form className="flex min-w-0 flex-col gap-3" onSubmit={submit}>
          {created === undefined && (
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="correct-selection-name">Name</Label>
              <Input
                ref={nameField}
                id="correct-selection-name"
                data-testid="correct-selection-name"
                value={typed}
                readOnly={create.isPending}
                autoComplete="off"
                autoFocus
                onChange={(event) => {
                  setTyped(event.target.value);
                  create.reset();
                }}
              />
            </div>
          )}
          <p id={summary} role="status" aria-live="polite" className="text-sm text-pretty tabular-nums" data-testid="correct-selection-summary">
            {created === undefined ? summaryWords(name, planned) : createdWords(created)}
          </p>
          {created === undefined ? (
            <>
              <Planned planned={planned} />
              <CorrectionFailure
                created={create.error}
                planned={planned.query.error}
                onRetry={(pressed) => void readAgain(pressed)}
                onMeasureAgain={() => {
                  onClose();
                  onMeasureAgain();
                }}
              />
              <DialogFooter>
                <Button type="button" variant="outline" disabled={create.isPending} onClick={close}>
                  Cancel
                </Button>
                {/* aria-disabled, not disabled: a refusal or a re-read would otherwise drop the focus of the person who pressed it. */}
                <Button type="submit" className="aria-disabled:opacity-50" aria-disabled={!ready || undefined} aria-describedby={summary} data-testid="correct-selection-submit">
                  {create.isPending ? "Creating…" : (planned.plan?.batches.length ?? 0) > 1 ? "Create corrections" : "Create correction"}
                </Button>
              </DialogFooter>
            </>
          ) : (
            <>
              <CorrectionRows
                label="What was created"
                rows={created.batches.map((one) => ({ id: one.id, name: one.name, count: one.asset_count, detail: null }))}
                leftOut={created.left_out}
                onOpen={onOpenBatch}
              />
              <DialogFooter>
                <Button type="button" autoFocus data-testid="correct-selection-done" onClick={onClose}>
                  Done
                </Button>
              </DialogFooter>
            </>
          )}
        </form>
      </DialogContent>
    </Dialog>
  );
}

function Planned({ planned: { query, plan, current } }: { readonly planned: ReturnType<typeof useCurrentPlan> }): JSX.Element | null {
  if (plan === undefined) return query.isError ? null : <LoadingState rows={2} label="Reading what can be corrected" />;
  return (
    <CorrectionRows
      label="What will be created"
      rows={plan.batches.map((one) => ({ id: one.parent_batch_id, name: one.name, count: one.asset_count, detail: `Corrects ${one.parent_name}` }))}
      leftOut={plan.left_out}
      outdated={!current}
    />
  );
}

interface Row {
  readonly id: string;
  readonly name: string;
  readonly count: number;
  readonly detail: string | null;
}

function CorrectionRows({
  label,
  rows,
  leftOut,
  outdated = false,
  onOpen,
}: {
  readonly label: string;
  readonly rows: readonly Row[];
  readonly leftOut: readonly CorrectionLeftOut[];
  readonly outdated?: boolean;
  readonly onOpen?: ((batchId: string) => void) | undefined;
}): JSX.Element | null {
  if (rows.length === 0 && leftOut.length === 0) return null;
  return (
    <section
      aria-label={label}
      aria-busy={outdated}
      // A long list scrolls here, so the name and the actions stay in reach; the tab stop lets the keyboard scroll it.
      tabIndex={0}
      data-testid="correct-selection-batches"
      className={cn(
        "flex max-h-[min(18rem,40dvh)] flex-col gap-3 overflow-y-auto rounded-md border border-border/70 p-3 text-sm transition-opacity motion-reduce:transition-none",
        FOCUS_OUTLINE,
        outdated && "opacity-60",
      )}
    >
      {rows.length > 0 && (
        <ul className="flex flex-col gap-2">
          {rows.map((row) => (
            <li key={row.id} className="flex items-start gap-3" data-testid="correct-selection-batch">
              <span className="min-w-0 flex-1 break-words">
                <span className="font-medium">{row.name}</span>
                {row.detail !== null && <span className="block text-xs text-muted-foreground">{row.detail}</span>}
              </span>
              <span className="shrink-0 text-xs leading-5 text-muted-foreground tabular-nums">{assetsWords(row.count)}</span>
              {onOpen !== undefined && (
                <Button type="button" variant="link" className="h-5 shrink-0 p-0 text-xs" aria-label={`Open ${row.name}`} onClick={() => onOpen(row.id)}>
                  Open batch
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {leftOut.length > 0 && (
        <div className="flex flex-col gap-1 text-xs" data-testid="correct-selection-left-out">
          <p className="font-medium">Left out</p>
          <ul className="flex flex-col gap-1 text-pretty text-muted-foreground">
            {leftOut.map((one) => (
              <li key={one.reason}>{leftOutWords(one)}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

function CorrectionFailure({
  created,
  planned,
  onRetry,
  onMeasureAgain,
}: {
  readonly created: Error | null;
  readonly planned: Error | null;
  readonly onRetry: (pressed: HTMLElement) => void;
  readonly onMeasureAgain: () => void;
}): JSX.Element | null {
  const failure = created ?? planned;
  if (failure === null) return null;
  const { code } = asApiError(failure);
  return (
    <div className="flex flex-col items-start gap-2">
      <FieldError data-testid="correct-selection-error">{reasonProse(refusalProse(failure))}</FieldError>
      {MEASURE_AGAIN.has(code) ? (
        <Button type="button" variant="outline" size="sm" data-testid="correct-selection-measure-again" onClick={onMeasureAgain}>
          Measure again
        </Button>
      ) : (
        planned !== null &&
        code !== "INVALID_NAME" && (
          <Button type="button" variant="outline" size="sm" data-testid="correct-selection-retry" onClick={(event) => onRetry(event.currentTarget)}>
            Try again
          </Button>
        )
      )}
    </div>
  );
}

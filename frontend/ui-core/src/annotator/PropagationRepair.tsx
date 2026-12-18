/**
 * After a correction: the suggestions it invalidated and why, the explicit
 * *Repropagate affected frames* and its progress, the sequence's propagation
 * jobs, and *Undo accept* / *Redo accept*.
 */

import { Button, Kbd } from "@robomous/ui-core";
import { Redo2, RefreshCw, TriangleAlert, Undo2 } from "lucide-react";
import { useEffect, useRef, type JSX } from "react";

import { modKey } from "./modKey";
import { acceptStepWords, invalidationWords, type Invalidation, type SequenceJobRow } from "./propagationCorrection";
import type { PropagationHistoryHandle } from "./propagationHistory";
import { Withheld } from "./Withheld";

const BUTTON = "h-8 text-xs pointer-coarse:h-10";

const capitalised = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);

export function InvalidatedSuggestions({
  invalidation,
  refreshing,
  standing,
  cancelAsked,
  withheld,
  keyframes,
  onRepropagate,
  onCancel,
}: {
  readonly invalidation: Invalidation | null;
  readonly refreshing: boolean;
  /** Where the repropagation stands, while it works. */
  readonly standing: string;
  readonly cancelAsked: boolean;
  /** Why *Repropagate* is withheld, or null. */
  readonly withheld: string | null;
  /** Positions of the keyframes a repropagation would send. */
  readonly keyframes: readonly number[];
  readonly onRepropagate: () => void;
  readonly onCancel: () => void;
}): JSX.Element | null {
  const cancelButton = useRef<HTMLButtonElement>(null);
  const pressed = useRef(false);
  useEffect(() => {
    if (refreshing && pressed.current) {
      pressed.current = false;
      cancelButton.current?.focus();
    }
  }, [refreshing]);
  if (invalidation === null && !refreshing) return null;
  return (
    <div className="flex flex-col gap-1 rounded-md border border-border px-2 py-1.5 text-xs" role="group" aria-label="Invalidated suggestions" data-testid="propagation-invalidated">
      {invalidation !== null && (
        <>
          <p className="flex items-start gap-1 font-medium">
            <TriangleAlert className="mt-px size-3 shrink-0 text-warning" aria-hidden="true" />
            <span className="min-w-0 break-words" data-testid="propagation-invalidated-count">
              {invalidationWords(invalidation)}
            </span>
          </p>
          {invalidation.reasons.length > 0 && (
            <ul className="flex flex-col gap-0.5 pl-4 text-muted-foreground" aria-label="Why" data-testid="propagation-invalidated-reasons">
              {invalidation.reasons.map((reason) => (
                <li key={reason} className="list-disc break-words">
                  {capitalised(reason)}.
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      {refreshing ? (
        <div className="flex flex-wrap items-center gap-2">
          <p role="status" className="min-w-0 flex-1 break-words text-muted-foreground" data-testid="propagation-refresh-status">
            {standing}
          </p>
          <Button
            variant="outline"
            size="sm"
            className={BUTTON}
            ref={cancelButton}
            data-testid="propagation-refresh-cancel"
            disabled={cancelAsked}
            onClick={onCancel}
          >
            {cancelAsked ? "Stopping…" : "Cancel repropagation"}
          </Button>
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          <Withheld reason={withheld}>
            <Button
              variant="outline"
              size="sm"
              className={BUTTON}
              data-testid="propagation-repropagate"
              onClick={() => {
                if (withheld !== null) return;
                pressed.current = true;
                onRepropagate();
              }}
            >
              <RefreshCw className="size-3.5" aria-hidden="true" />
              Repropagate affected frames
            </Button>
          </Withheld>
        </div>
      )}
      <p className="break-words text-muted-foreground" data-testid="propagation-refresh-note">
        {keyframes.length === 0 ? "" : `From ${keyframes.length === 1 ? "keyframe" : "keyframes"} ${keyframes.join(", ")} as they are now. `}
        Only the frames a correction changed are asked again, and only when you press it; nothing is stored until you accept, and
        accepted labels are never touched.
      </p>
    </div>
  );
}

export function SequenceJobs({
  rows,
  failed,
  onCancel,
}: {
  readonly rows: readonly SequenceJobRow[];
  /** The list could not be read, in words, or null. */
  readonly failed: string | null;
  readonly onCancel: (row: SequenceJobRow) => void;
}): JSX.Element | null {
  if (failed !== null) {
    return (
      <p className="text-xs text-muted-foreground" role="status" data-testid="propagation-jobs-failed">
        The sequence's propagation jobs cannot be read right now. {failed}
      </p>
    );
  }
  if (rows.length === 0) return null;
  return (
    <section className="flex flex-col gap-1 text-xs" aria-label="Propagation jobs" data-testid="propagation-jobs">
      <h4 className="font-medium text-muted-foreground">Propagation jobs</h4>
      <ul className="flex flex-col gap-0.5">
        {rows.map((row) => (
          <li key={row.id} className="flex flex-wrap items-center gap-2" data-testid={`propagation-job-${row.id}`} data-state={row.state}>
            <span className="min-w-0 flex-1 break-words">{row.words}</span>
            {row.active && (
              <Button
                variant="ghost"
                size="sm"
                className={BUTTON}
                aria-label={`Cancel the ${row.kind}`}
                data-testid={`propagation-job-cancel-${row.id}`}
                disabled={row.cancelAsked}
                onClick={() => onCancel(row)}
              >
                {row.cancelAsked ? "Stopping…" : "Cancel"}
              </Button>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

/** *Undo accept* and *Redo accept*, beside the acceptance's outcome. Focus moves to the counterpart a press brings in. */
export function AcceptHistoryControls({ handle }: { readonly handle: PropagationHistoryHandle | null }): JSX.Element | null {
  const undoButton = useRef<HTMLButtonElement>(null);
  const redoButton = useRef<HTMLButtonElement>(null);
  const focusNext = useRef<{ readonly to: "undo" | "redo"; readonly from: string } | null>(null);
  const undoKey = handle?.undoStep?.key;
  const redoKey = handle?.redoStep?.key;
  const pending = handle?.pending ?? null;
  const keys = `${undoKey ?? ""}|${redoKey ?? ""}`;
  useEffect(() => {
    const next = focusNext.current;
    if (next === null || pending !== null) return;
    focusNext.current = null;
    if (next.from === keys) return;
    (next.to === "redo" ? redoButton.current : undoButton.current)?.focus();
  }, [keys, pending]);
  if (handle === null || (handle.undoStep === null && handle.redoStep === null)) return null;
  const { undoStep, redoStep, withheld } = handle;
  return (
    <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Accept history" data-testid="propagation-history">
      {undoStep !== null && (
        <Withheld reason={withheld}>
          <Button
            variant="outline"
            size="sm"
            className={BUTTON}
            ref={undoButton}
            aria-describedby="propagation-undo-what"
            data-testid="propagation-undo-accept"
            onClick={() => {
              if (withheld !== null) return;
              focusNext.current = { to: "redo", from: keys };
              handle.undo("review");
            }}
          >
            <Undo2 className="size-3.5" aria-hidden="true" />
            Undo accept
            {handle.keyUndo && <Kbd className="ml-1">{`${modKey()}Z`}</Kbd>}
          </Button>
        </Withheld>
      )}
      {redoStep !== null && (
        <Withheld reason={withheld}>
          <Button
            variant="ghost"
            size="sm"
            className={BUTTON}
            ref={redoButton}
            aria-describedby="propagation-redo-what"
            data-testid="propagation-redo-accept"
            onClick={() => {
              if (withheld !== null) return;
              focusNext.current = { to: "undo", from: keys };
              handle.redo("review");
            }}
          >
            <Redo2 className="size-3.5" aria-hidden="true" />
            Redo accept
          </Button>
        </Withheld>
      )}
      {undoStep !== null && (
        <span id="propagation-undo-what" className="text-xs text-muted-foreground" data-testid="propagation-undo-what">
          Removes the {acceptStepWords(undoStep)} the last accept stored.
        </span>
      )}
      {redoStep !== null && (
        <span id="propagation-redo-what" className="sr-only">
          Stores the {acceptStepWords(redoStep)} again, if they still stand.
        </span>
      )}
    </div>
  );
}

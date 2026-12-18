/** The tool strip's undo and redo buttons: an accepted propagation's step first, then the frame's own history. */

import { ACCEPT_REDO_BINDINGS, ACCEPT_UNDO_BINDINGS, type Binding } from "@visionset/annotator";
import { Button, Kbd, Tooltip, TooltipContent, TooltipTrigger, cn } from "@robomous/ui-core";
import { Redo2, Undo2 } from "lucide-react";

import { keepCanvasFocus } from "./keepCanvasFocus";
import { modKey } from "./modKey";
import { acceptStepWords } from "./propagationCorrection";
import { PENDING_BINDINGS, type PropagationHistoryHandle } from "./propagationHistory";

interface Stepped {
  readonly canUndo: boolean;
  readonly canRedo: boolean;
  readonly undoLabel: string | null;
  readonly redoLabel: string | null;
  readonly undo: () => void;
  readonly redo: () => void;
}

export interface HistoryIslandProps {
  readonly acceptKeys: readonly Binding[] | undefined;
  readonly accept: PropagationHistoryHandle;
  readonly poseHistory: Stepped | null;
  readonly maskHistory: Stepped | null;
  readonly scan: Stepped | null;
  readonly snapshot: { readonly canUndo: boolean; readonly canRedo: boolean; readonly undoRefusal: string | null; readonly redoRefusal: string | null };
  readonly store: { undo(): unknown; redo(): unknown };
  readonly readOnly: boolean;
}

function nothing(): void {}

function acceptEntry(keys: readonly Binding[] | undefined, history: PropagationHistoryHandle, step: "undo" | "redo") {
  const undo = step === "undo";
  const base = undo
    ? { testId: "tool-undo", keys: `${modKey()}Z`, Icon: Undo2, empty: "Nothing to undo" }
    : { testId: "tool-redo", keys: `⇧${modKey()}Z`, Icon: Redo2, empty: "Nothing to redo" };
  if (keys === PENDING_BINDINGS) return { ...base, can: false, label: "", empty: history.withheld ?? "", run: nothing };
  const taken = undo ? history.undoStep : history.redoStep;
  if (keys !== (undo ? ACCEPT_UNDO_BINDINGS : ACCEPT_REDO_BINDINGS) || taken === null) return null;
  return {
    ...base,
    can: true,
    label: `${undo ? "Undo" : "Redo"} accept — ${acceptStepWords(taken)}`,
    run: () => (undo ? history.undo("keys") : history.redo("keys")),
  };
}

export function HistoryIsland({ acceptKeys, accept, poseHistory, maskHistory, scan, snapshot, store, readOnly }: HistoryIslandProps) {
  return (
    [
      // While poses or masks have the keyboard the island steps their history, as the keys do;
      // an accepted propagation that is the last step comes first, as it does for the keys.
      acceptEntry(acceptKeys, accept, "undo") ??
      (poseHistory !== null
        ? { testId: "tool-undo", can: poseHistory.canUndo, label: poseHistory.undoLabel === null ? "Undo pose edit" : `Undo ${poseHistory.undoLabel}`, empty: "No pose edit to undo", keys: `${modKey()}Z`, run: poseHistory.undo, Icon: Undo2 }
        : maskHistory !== null
        ? { testId: "tool-undo", can: maskHistory.canUndo, label: maskHistory.undoLabel === null ? "Undo mask edit" : `Undo ${maskHistory.undoLabel}`, empty: "No mask edit to undo", keys: `${modKey()}Z`, run: maskHistory.undo, Icon: Undo2 }
        : { testId: "tool-undo", can: !readOnly && (scan === null ? snapshot.canUndo : scan.canUndo), label: scan === null || scan.undoLabel === null ? "Undo" : `Undo ${scan.undoLabel}`, empty: readOnly ? "Viewing only — nothing here can be undone" : scan === null && snapshot.undoRefusal !== null ? `Undo ${snapshot.undoRefusal}` : "Nothing to undo", keys: `${modKey()}Z`, run: () => (scan === null ? store.undo() : scan.undo()), Icon: Undo2 }),
      acceptEntry(acceptKeys, accept, "redo") ??
      (poseHistory !== null
        ? { testId: "tool-redo", can: poseHistory.canRedo, label: poseHistory.redoLabel === null ? "Redo pose edit" : `Redo ${poseHistory.redoLabel}`, empty: "No pose edit to redo", keys: `⇧${modKey()}Z`, run: poseHistory.redo, Icon: Redo2 }
        : maskHistory !== null
        ? { testId: "tool-redo", can: maskHistory.canRedo, label: maskHistory.redoLabel === null ? "Redo mask edit" : `Redo ${maskHistory.redoLabel}`, empty: "No mask edit to redo", keys: `⇧${modKey()}Z`, run: maskHistory.redo, Icon: Redo2 }
        : { testId: "tool-redo", can: !readOnly && (scan === null ? snapshot.canRedo : scan.canRedo), label: scan === null || scan.redoLabel === null ? "Redo" : `Redo ${scan.redoLabel}`, empty: readOnly ? "Viewing only — nothing here can be redone" : scan === null && snapshot.redoRefusal !== null ? `Redo ${snapshot.redoRefusal}` : "Nothing to redo", keys: `⇧${modKey()}Z`, run: () => (scan === null ? store.redo() : scan.redo()), Icon: Redo2 }),
    ]
  ).map(({ testId, can, label, empty, keys, run, Icon }) => (
    <Tooltip key={testId}>
      <TooltipTrigger asChild>
        {/* `aria-disabled`, not `disabled`, so the reason stays readable on hover and focus. */}
        <Button
          variant="ghost"
          size="icon"
          data-testid={testId}
          aria-label={can ? label : empty}
          aria-disabled={!can || undefined}
          className={cn("size-8 rounded-md", !can && "cursor-not-allowed opacity-40")}
          onMouseDown={keepCanvasFocus}
          onClick={() => {
            if (can) run();
          }}
        >
          <Icon className="size-4" />
        </Button>
      </TooltipTrigger>
      <TooltipContent side="bottom">
        {can ? (
          <>
            {label} <Kbd>{keys}</Kbd>
          </>
        ) : (
          empty
        )}
      </TooltipContent>
    </Tooltip>
  ));
}

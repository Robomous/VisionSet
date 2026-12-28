/**
 * Renaming a batch: one dialog, and the panel's icon button that opens it. The
 * batch row's menu opens the same dialog, so a rename reads and refuses
 * identically wherever it starts.
 */

import { Pencil } from "lucide-react";
import { useId, useRef, useState, type FormEvent, type JSX } from "react";

import { Button, Dialog, DialogContent, DialogFooter, DialogTitle, FieldError, Input, Label } from "@robomous/ui-core";
import { BATCH_ACTION, declares } from "../data/capabilities";
import { refusalProse } from "../data/refusals";
import { IconAction } from "../patterns/IconAction";
import { focusQuietly } from "../patterns/iconFocus";
import { useRenameBatch, type Batch } from "./queries";

/** The panel's control, drawn only where the batch declares `rename`. */
export function RenameBatchButton({ batch }: { readonly batch: Batch }): JSX.Element | null {
  const [renaming, setRenaming] = useState(false);
  if (!declares(batch, BATCH_ACTION.rename)) return null;
  return (
    <>
      <IconAction icon={Pencil} label="Rename batch" data-testid="rename-batch" onClick={() => setRenaming(true)} />
      {renaming && <RenameBatchDialog batch={batch} onClose={() => setRenaming(false)} />}
    </>
  );
}

/** Hosts mount it only while it is open: the draft is seeded, and the refusal forgotten, by mounting. */
export function RenameBatchDialog({
  batch,
  onClose,
  returnFocus,
}: {
  readonly batch: Batch;
  readonly onClose: () => void;
  /** For an opener that does not outlive the press, such as a menu item. */
  readonly returnFocus?: () => HTMLElement | null;
}): JSX.Element {
  const rename = useRenameBatch(batch.id);
  const [name, setName] = useState(batch.name);
  const field = useId();
  const input = useRef<HTMLInputElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  const typed = name.trim();
  const blank = typed === "";

  function submit(event: FormEvent): void {
    event.preventDefault();
    rename.mutate(typed, { onSuccess: onClose });
  }

  return (
    <Dialog open onOpenChange={(next) => !next && onClose()}>
      <DialogContent
        data-testid="rename-batch-dialog"
        aria-describedby={undefined}
        onOpenAutoFocus={(event) => {
          opener.current = returnFocus?.() ?? (document.activeElement instanceof HTMLElement ? document.activeElement : null);
          event.preventDefault();
          input.current?.focus();
          input.current?.select();
        }}
        onCloseAutoFocus={(event) => {
          const back = opener.current;
          if (back === null || !back.isConnected) return;
          event.preventDefault();
          focusQuietly(back);
        }}
      >
        <DialogTitle>Rename batch</DialogTitle>
        <form className="flex flex-col gap-4" onSubmit={submit}>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor={field}>Name</Label>
            <Input
              ref={input}
              id={field}
              data-testid="rename-batch-input"
              value={name}
              onChange={(event) => setName(event.target.value)}
              aria-invalid={blank || rename.isError ? true : undefined}
              aria-describedby={rename.isError ? `${field}-error` : undefined}
            />
          </div>
          {rename.isError && (
            <FieldError id={`${field}-error`} data-testid="rename-batch-error">
              {refusalProse(rename.error)}
            </FieldError>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" data-testid="rename-batch-submit" disabled={blank || typed === batch.name || rename.isPending}>
              {rename.isPending ? "Renaming…" : "Rename"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

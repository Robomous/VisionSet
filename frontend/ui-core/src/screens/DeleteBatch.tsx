/**
 * Deleting a batch: one dialog, and the panel's icon button that opens it.
 *
 * ## Why it is one module
 *
 * The batch panel's top bar and the batch row's menu both offer this, and a
 * second spelling of "which states may be deleted", of the blast radius, or of
 * the confirmation would be the hand-mirror one layer up from the one
 * `capabilities.ts` exists to remove. The shared pieces hold everything the
 * control *decides*, and each mount supplies only its anchor and what to do
 * afterwards.
 *
 * ## An icon button first among the batch's actions
 *
 * Deleting a batch is not a step of the workflow — every other control in the
 * panel moves the batch along, and this one ends it. It is also the only action
 * the panel offers that cannot be undone. So it sits first among the batch's
 * actions, parted by a hairline from the forward step at their end. It is quiet
 * at rest like every control beside it, turns the destructive colour under the
 * pointer or the focus, and opens a confirmation rather than acting on a press.
 *
 * ## What the dialog is allowed to say
 *
 * **Only what the server counted.** An image goes with its batch, and its
 * annotations with it, unless another batch, the dataset or a release uses it.
 * Which ones that spares is the kernel's rule, so the numbers come from
 * `GET /batches/{id}/deletion`, read each time the dialog opens, and Delete waits
 * for them. The count of *jobs* is absent: the batch does not carry it.
 */

import { Trash2 } from "lucide-react";
import { useRef, useState, type JSX } from "react";

import { refusalProse } from "../data/refusals";
import { Button, Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle, FieldError } from "@robomous/ui-core";
import { IconAction } from "../patterns/IconAction";
import { focusQuietly } from "../patterns/iconFocus";
import { batchNoun } from "../lib/assetNoun";
import { deleteWithheldReason } from "./batchWords";
import { useBatchDeletion, useDeleteBatch, type Batch, type BatchDeletion } from "./queries";

export interface DeleteBatchButtonProps {
  readonly batch: Batch;
  /** Whose listing to refetch. The batch is what stops existing, so it cannot say. */
  readonly projectId: string;
  /**
   * Where to go once the batch is gone. The batch panel closes itself here,
   * because its subject no longer exists.
   */
  readonly onDeleted?: () => void;
}

/**
 * An icon button, and its confirmation. Disabled with its reason rather than
 * hidden: there *is* an operation behind it and a state that would enable it,
 * which is the whole distinction between this and removing the control. The
 * reason is the tooltip's second line, reachable by focus as well as pointer.
 */
export function DeleteBatchButton({ batch, projectId, onDeleted }: DeleteBatchButtonProps): JSX.Element {
  const [confirming, setConfirming] = useState(false);
  const reason = deleteWithheldReason(batch);

  return (
    <>
      <IconAction
        icon={Trash2}
        label="Delete batch"
        reason={reason}
        // Quiet at rest like the rest of the bar; the destructive colour arrives as the pointer or the focus does.
        className="text-muted-foreground transition-[color,background-color,scale] duration-150 [@media(hover:hover)_and_(pointer:fine)]:hover:bg-destructive/10 [@media(hover:hover)_and_(pointer:fine)]:hover:text-destructive focus-visible:text-destructive aria-disabled:hover:bg-transparent aria-disabled:hover:text-muted-foreground"
        data-testid={`delete-batch-${batch.name}`}
        onClick={() => setConfirming(true)}
      />
      <DeleteBatchDialog
        batch={confirming ? batch : null}
        projectId={projectId}
        onClose={() => setConfirming(false)}
        {...(onDeleted === undefined ? {} : { onDeleted })}
      />
    </>
  );
}

/** The confirmation, stating what the deletion takes and what it leaves. */
export function DeleteBatchDialog({
  batch,
  projectId,
  onClose,
  onDeleted,
  returnFocus,
}: {
  readonly batch: Batch | null;
  readonly projectId: string;
  readonly onClose: () => void;
  readonly onDeleted?: () => void;
  /** For an opener that does not outlive the press, such as a menu item. */
  readonly returnFocus?: () => HTMLElement | null;
}): JSX.Element {
  const remove = useDeleteBatch(projectId);
  const modalities = batch?.modalities ?? [];
  // Once this batch is deleted there is nothing left to count, and asking would answer 404.
  const deleted = remove.isSuccess && remove.variables === batch?.id;
  const deletion = useBatchDeletion(batch === null || deleted ? null : batch.id);
  // Opened from a plain button rather than a `DialogTrigger`, so Radix has no
  // trigger to return to, and the focus would fall to the page on closing.
  const opener = useRef<HTMLElement | null>(null);

  return (
    <Dialog open={batch !== null} onOpenChange={(next) => !next && onClose()}>
      <DialogContent
        data-testid="delete-batch-dialog"
        onOpenAutoFocus={() => {
          opener.current = returnFocus?.() ?? (document.activeElement instanceof HTMLElement ? document.activeElement : null);
        }}
        // Back where it was opened from, without opening that button's tooltip.
        onCloseAutoFocus={(event) => {
          const back = opener.current;
          opener.current = null;
          if (back === null || !back.isConnected) return;
          event.preventDefault();
          focusQuietly(back);
        }}
      >
        <DialogTitle>Delete {batch?.name}?</DialogTitle>
        <DialogDescription>
          {/* Mounted before the count arrives, so the change is what gets announced. */}
          <span role="status">
            {deletion.isError
              ? `This permanently deletes the batch, its jobs, and any ${batchNoun(modalities, 2, "image")} nothing else uses, with their annotations.`
              : deletion.data === undefined
                ? "Counting what this deletes…"
                : deletionProse(deletion.data, modalities)}
          </span>
        </DialogDescription>
        {deletion.isError && (
          <div className="flex items-center gap-2" data-testid="delete-batch-count-error">
            <FieldError>Couldn’t count what this deletes. {refusalProse(deletion.error)}</FieldError>
            <Button
              variant="outline"
              size="sm"
              disabled={deletion.isFetching}
              onClick={() => void deletion.refetch()}
            >
              Try again
            </Button>
          </div>
        )}
        {remove.isError && remove.variables === batch?.id && (
          <FieldError data-testid="delete-batch-error">{refusalProse(remove.error)}</FieldError>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            data-testid="delete-batch-submit"
            disabled={remove.isPending || deletion.isError || deletion.data === undefined}
            onClick={() =>
              batch !== null &&
              remove.mutate(batch.id, {
                onSuccess: () => {
                  onClose();
                  onDeleted?.();
                },
              })
            }
          >
            {remove.isPending ? "Deleting…" : "Delete batch"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function deletionProse(
  { assets_deleted: going, assets_kept: kept, annotations_deleted: labels }: BatchDeletion,
  modalities: Batch["modalities"],
): JSX.Element {
  const images = (count: number): string => `${count} ${batchNoun(modalities, count, "image")}`;
  const one = going === 1;
  return (
    <>
      {going > 0 && (
        <>
          This permanently deletes{" "}
          <strong>
            {images(going)}
            {labels > 0
              ? ` and ${one ? "its" : "their"} ${labels} ${labels === 1 ? "annotation" : "annotations"}`
              : `, which ${one ? "has" : "have"} no annotations`}
          </strong>
          .{" "}
        </>
      )}
      {kept > 0 && (
        <>
          {images(kept)} {kept === 1 ? "stays" : "stay"}, with {kept === 1 ? "its" : "their"} annotations,
          because another batch, the dataset or a release uses {kept === 1 ? "it" : "them"}.{" "}
        </>
      )}
      The batch, its jobs and their progress are removed. This can’t be undone.
    </>
  );
}

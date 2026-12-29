/** Asks what becomes of labels edited here that another client deleted. */

import { Button } from "@robomous/ui-core";
import { RotateCcw, Trash2, TriangleAlert } from "lucide-react";
import type { JSX } from "react";

import { EditorNotice } from "./EditorNotice";
import { keepCanvasFocus } from "./keepCanvasFocus";

export interface DeletedElsewhereNoticeProps {
  /** The class of each label, one entry per label. */
  readonly classes: readonly string[];
  /** What the frame is called: "image", "scan". */
  readonly noun: string;
  /** Why nothing can be stored here now, or `null`. */
  readonly restoreWithheld: string | null;
  readonly onDrop: () => void;
  readonly onRestore: () => void;
}

/** `crate ×2, bus`: every class once, with how many when there are several. */
function counted(classes: readonly string[]): string {
  const counts = new Map<string, number>();
  for (const one of classes) counts.set(one, (counts.get(one) ?? 0) + 1);
  return [...counts].map(([name, count]) => (count === 1 ? name : `${name} ×${count}`)).join(", ");
}

export function DeletedElsewhereNotice({
  classes,
  noun,
  restoreWithheld,
  onDrop,
  onRestore,
}: DeletedElsewhereNoticeProps): JSX.Element {
  const one = classes.length === 1;
  const them = one ? "it" : "them";
  return (
    <EditorNotice testId="deleted-elsewhere" tone="warn" icon={<TriangleAlert className="size-4" />}>
      <p className="font-medium text-foreground">
        {one ? "A label you edited was deleted elsewhere" : `${classes.length} labels you edited were deleted elsewhere`}
      </p>
      <p className="text-foreground">{counted(classes)}</p>
      <p className="text-muted-foreground">
        {`Drop ${them}, or store ${them} again as ${one ? "a new label" : "new labels"}. This ${noun} stays open until you choose.`}
      </p>
      <div className="mt-1 flex flex-wrap items-center gap-2">
        <Button
          variant="outline"
          size="sm"
          className="h-7 gap-1.5"
          data-testid="deleted-elsewhere-drop"
          onMouseDown={keepCanvasFocus}
          onClick={onDrop}
        >
          <Trash2 className="size-3.5" aria-hidden="true" />
          {`Drop ${them}`}
        </Button>
        <Button
          variant="outline"
          size="sm"
          className="h-7 gap-1.5"
          data-testid="deleted-elsewhere-restore"
          disabled={restoreWithheld !== null}
          onMouseDown={keepCanvasFocus}
          onClick={onRestore}
        >
          <RotateCcw className="size-3.5" aria-hidden="true" />
          {`Store ${them} again`}
        </Button>
      </div>
      {restoreWithheld !== null && <p className="text-muted-foreground">{`Storing is unavailable: ${restoreWithheld}`}</p>}
    </EditorNotice>
  );
}

/** Asks what becomes of labels edited here that another client deleted. */

import { Button } from "@robomous/ui-core";
import { RotateCcw, Trash2, TriangleAlert } from "lucide-react";
import type { JSX } from "react";

import { EditorNotice } from "./EditorNotice";
import { keepCanvasFocus } from "./keepCanvasFocus";

export interface DeletedElsewhereNoticeProps {
  /** Each label as the panel lists it: its class and its number. */
  readonly names: readonly string[];
  /** What the frame is called: "image", "scan". */
  readonly noun: string;
  /** Why nothing can be stored here now, or `null`. */
  readonly restoreWithheld: string | null;
  readonly onDrop: () => void;
  readonly onRestore: () => void;
}

const MOST_NAMED = 6;

function listed(names: readonly string[]): string {
  const more = names.length - MOST_NAMED;
  return names.slice(0, MOST_NAMED).join(", ") + (more > 0 ? ` and ${more} more` : "");
}

export function DeletedElsewhereNotice({
  names,
  noun,
  restoreWithheld,
  onDrop,
  onRestore,
}: DeletedElsewhereNoticeProps): JSX.Element {
  const one = names.length === 1;
  const them = one ? "it" : "them";
  return (
    <EditorNotice testId="deleted-elsewhere" tone="warn" icon={<TriangleAlert className="size-4" />}>
      <p className="font-medium text-foreground">
        {one ? "A label you edited was deleted elsewhere" : `${names.length} labels you edited were deleted elsewhere`}
      </p>
      <p className="text-foreground">{listed(names)}</p>
      <p className="text-muted-foreground">
        {`Drop ${them}, or store ${them} again as ${one ? "a new label" : "new labels"}. This ${noun} stays open until you choose.`}
      </p>
      <div className="mt-1 flex flex-wrap items-center gap-2">
        <Button
          variant="outline"
          size="sm"
          className="h-7 gap-1.5 bg-background"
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
          className="h-7 gap-1.5 bg-background"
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

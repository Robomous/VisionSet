/**
 * The keypoints tool's options, in the tool's own bar: which joint the next
 * press places, skip it, finish the person, start another. A tool that cannot
 * place with the class in hand says why here and offers nothing to press.
 */

import type { JSX, ReactNode } from "react";
import { Check, SkipForward, TriangleAlert, UserPlus, X } from "lucide-react";
import { Button } from "@robomous/ui-core";
import { NEW_POSE } from "@visionset/annotator";

import { EditorNotice } from "./EditorNotice";
import { keepCanvasFocus } from "./keepCanvasFocus";
import { OptionButton } from "./MaskOptions";
import type { PoseWorkspace } from "./poseWorkspace";

export function PoseOptions({ poses, classSlot }: { readonly poses: PoseWorkspace; readonly classSlot: ReactNode }): JSX.Element {
  const blocked = poses.toolBlocked;
  const placing = poses.placing;
  const placingRow = placing === null ? null : (poses.rows.find((row) => row.annotation.id === placing.id) ?? null);
  return (
    <div className="flex min-w-0 items-center gap-3" data-testid="pose-options">
      {classSlot}
      {blocked !== null ? (
        <span role="status" className="flex items-center gap-1.5 text-sm text-foreground" data-testid="pose-tool-refusal">
          <TriangleAlert className="size-4 shrink-0 text-warning" aria-hidden="true" />
          {blocked}
        </span>
      ) : (
        <>
          <span className="flex min-w-0 items-baseline gap-1.5 text-sm" role="status" data-testid="pose-next-joint">
            {placing === null || placingRow === null ? (
              <span className="text-muted-foreground">A press starts a new person</span>
            ) : (
              <>
                <span className="text-muted-foreground @max-[48rem]:sr-only">Person {placingRow.number} · next</span>
                <span className="truncate font-medium text-foreground">{placingRow.joints?.[placing.slot]?.name ?? `joint ${placing.slot + 1}`}</span>
                <span className="text-xs tabular-nums text-muted-foreground">
                  {placing.slot + 1}/{placingRow.annotation.geometry.points.length}
                </span>
              </>
            )}
          </span>
          <OptionButton
            label="Skip joint — leave it unlabeled"
            shortcut="U"
            disabled={placing === null ? "No joint is being placed" : null}
            testId="pose-skip"
            onPress={poses.skipJoint}
          >
            <SkipForward className="size-4" aria-hidden="true" />
            <span className="@max-[48rem]:sr-only">Skip</span>
          </OptionButton>
          <OptionButton
            label="Finish this person"
            shortcut="Enter"
            disabled={placing === null ? "No person is being placed" : null}
            testId="pose-finish"
            onPress={poses.finishPlacing}
          >
            <Check className="size-4" aria-hidden="true" />
            <span className="@max-[48rem]:sr-only">Finish</span>
          </OptionButton>
          <OptionButton
            label="New person — the next press starts one"
            shortcut="N"
            disabled={placing === null && poses.selected === null ? "The next press already starts a new person" : null}
            testId="pose-new"
            onPress={() => poses.hostAction(NEW_POSE)}
          >
            <UserPlus className="size-4" aria-hidden="true" />
            <span className="@max-[48rem]:sr-only">New person</span>
          </OptionButton>
        </>
      )}
    </div>
  );
}

/** Why the last pose edit changed nothing, on the stage beside the frame's other refusals. */
export function PoseEditRefusal({ poses }: { readonly poses: PoseWorkspace }): JSX.Element | null {
  if (poses.refusal === null) return null;
  return (
    <EditorNotice testId="pose-edit-refusal" tone="warn" icon={<TriangleAlert className="size-4" />}>
      <p className="text-foreground">{poses.refusal}</p>
      <Button
        variant="ghost"
        size="sm"
        className="-ml-1.5 h-7 w-fit gap-1.5 px-1.5 text-xs text-muted-foreground"
        onMouseDown={keepCanvasFocus}
        onClick={poses.dismissRefusal}
      >
        <X className="size-3.5" aria-hidden="true" />
        Dismiss
      </Button>
    </EditorNotice>
  );
}

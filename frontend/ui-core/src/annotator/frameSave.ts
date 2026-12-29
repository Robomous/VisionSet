/**
 * Saving an open frame: its plan sent, and its session's record of the server
 * kept in step with every request, whichever of them fails.
 */

import { useMutation } from "@tanstack/react-query";
import type { SuggestionClaim } from "@visionset/annotator";

import { ApiError, unwrap } from "../data/errors";
import { useApiClient } from "../data/VisionSetDataProvider";
import { checkListAssetAnnotations } from "../generated/checks";
import type { FrameSession } from "./frameSession";
import { sendPlan, useRefreshSaved, type PlannedAnnotation, type WireAnnotation } from "./jobQueries";

export interface FrameSaveInput {
  readonly jobId: string;
  readonly assetId: string;
  readonly session: FrameSession;
  readonly suggestedByOf: (annotationId: string) => SuggestionClaim | null;
  /** Shapes created here that the server now holds, and the row of each. */
  readonly onCreated: (created: readonly PlannedAnnotation[], stored: readonly WireAnnotation[]) => void;
}

/** The kernel refused, so nothing was written. Anything else may have been applied. */
function isRefusal(error: unknown): boolean {
  return error instanceof ApiError && error.status >= 400 && error.status < 500;
}

/**
 * A deletion refused whole because one of its labels is already gone. The record
 * is what is wrong, so the request stays unanswered until the frame is read.
 */
function namesDeletedLabel(error: unknown, session: FrameSession): boolean {
  return (
    error instanceof ApiError &&
    error.code === "ANNOTATION_NOT_FOUND" &&
    (session.getSnapshot().unanswered?.deleted.length ?? 0) > 0
  );
}

export function useFrameSave({ jobId, assetId, session, suggestedByOf, onCreated }: FrameSaveInput) {
  const client = useApiClient();
  const refresh = useRefreshSaved(jobId, assetId);

  return useMutation({
    mutationFn: async (): Promise<void> => {
      let changed = false;

      const confirm = async (): Promise<void> => {
        if (session.getSnapshot().unanswered === null) return;
        const rows = unwrap(
          await client.GET("/jobs/{job_id}/assets/{asset_id}/annotations", {
            params: { path: { job_id: jobId, asset_id: assetId } },
          }),
          checkListAssetAnnotations,
        ).items;
        const { created, stored } = session.confirm(rows);
        changed = true;
        onCreated(created, stored);
      };

      const send = async (): Promise<void> => {
        try {
          await sendPlan(client, jobId, session.plan(), suggestedByOf, {
            sending: (step) => session.sending(step),
            landed: (step, result) => {
              session.saved(step, result);
              changed = true;
              onCreated(step.created, result.created);
            },
          });
        } catch (error) {
          if (isRefusal(error) && !namesDeletedLabel(error, session)) session.refused();
          throw error;
        }
      };

      try {
        await confirm();
        try {
          await send();
        } catch (error) {
          if (!namesDeletedLabel(error, session)) throw error;
          await confirm();
          await send();
        }
      } catch (error) {
        if (changed) refresh();
        throw error;
      }
    },
    onSuccess: refresh,
  });
}

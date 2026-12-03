/**
 * Step 2, Frames & settings: what goes into the batch, and which batch.
 *
 * The batch the files land in leads, for every kind. A clip is then cut here —
 * the timeline editor over its own frames, a typed rate, a size — and the count
 * it comes to is exact (the mirrored `ceil` arithmetic over the merged
 * selection, ported from the kernel): it is said once, on the step's action,
 * *Import N frames*, and not again in a line under the fields. Images and scans
 * are already a registered source by now, so all that is left to decide is
 * where they land.
 */

import { Box, Image } from "lucide-react";
import type { JSX } from "react";

import { Badge, FieldError } from "@robomous/ui-core";
import { refusalProse } from "../../data/refusals";
import { formatCount } from "../../lib/format";
import { ClipRangeTimeline } from "../ClipRangeTimeline";
import { ScaleField } from "../ingestScale";
import { RateField } from "./clipImport";
import { flowNoun, sourceLabel } from "./ingestWords";
import { IntoField } from "./IntoField";
import type { AddImagesFlow } from "./useAddImagesFlow";

/**
 * `newOnly` is the new-project dialog's use: nothing is registered yet, the
 * project has no batches, and the files land in a new draft batch on Create.
 */
export function SettingsStep({ flow, newOnly = false }: { readonly flow: AddImagesFlow; readonly newOnly?: boolean }): JSX.Element {
  if (flow.kind === "video") return <ClipSettings flow={flow} newOnly={newOnly} />;
  const source = flow.source;
  const scans = flow.kind === "scans";
  return (
    <div className="flex flex-col gap-5">
      {/* Where they go leads; what was uploaded follows. */}
      <IntoField
        projectId={flow.projectId}
        target={flow.target}
        onTarget={flow.setTarget}
        suggestion={source === null ? flow.suggestedName : sourceLabel(source.name)}
        noun={flowNoun(flow, 2)}
        newOnly={newOnly}
      />
      {source !== null && (
        <div className="flex items-center gap-3 rounded-xl border border-border p-3" data-testid="source-card">
          <span className="grid size-9 shrink-0 place-items-center rounded-md bg-muted">
            {source.kind === "point_cloud_directory" ? (
              <Box className="size-4 text-muted-foreground" aria-hidden="true" />
            ) : (
              <Image className="size-4 text-muted-foreground" aria-hidden="true" />
            )}
          </span>
          <span className="flex min-w-0 flex-1 flex-col">
            <span className="truncate text-sm font-medium" title={source.name}>
              {sourceLabel(source.name)}
            </span>
            <span className="text-xs text-muted-foreground tabular-nums">
              {formatCount(flow.files.length)} {scans ? flowNoun(flow, flow.files.length) : flow.files.length === 1 ? "file" : "files"} uploaded
            </span>
          </span>
          {source.frame != null && (
            <Badge variant="secondary" data-testid="source-frame">
              {source.frame}
            </Badge>
          )}
        </div>
      )}
      {flow.run.start.isError && <FieldError data-testid="start-error">{refusalProse(flow.run.start.error)}</FieldError>}
    </div>
  );
}

function ClipSettings({ flow, newOnly }: { readonly flow: AddImagesFlow; readonly newOnly: boolean }): JSX.Element {
  const { clip } = flow;
  const inspection = clip.inspection;
  if (inspection === null) return <p className="text-sm text-muted-foreground">Reading the clip…</p>;
  return (
    <div className="flex flex-col gap-5">
      {/* Where the frames go leads, as it does for images and scans; the cut follows. */}
      <IntoField projectId={flow.projectId} target={flow.target} onTarget={flow.setTarget} suggestion={flow.files[0]?.name ?? ""} noun="frames" newOnly={newOnly} />
      <ClipRangeTimeline
        src={clip.clipUrl}
        durationSeconds={inspection.durationSeconds}
        ranges={clip.ranges}
        onRangesChange={clip.setRanges}
        playerClassName="max-h-56"
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <RateField fps={clip.fps} onFps={clip.setFps} usable={clip.usableRate} />
        <ScaleField
          percent={clip.scalePercent}
          onPercent={clip.setScalePercent}
          native={{ width: inspection.displayWidth, height: inspection.displayHeight }}
        />
      </div>
    </div>
  );
}

/**
 * An image's depth map, under its own facts in the Assets detail: how much of the
 * picture it measures, the range in metres, its origin, where it came from, and
 * its removal.
 *
 * The live layer is not gated by batch, job or progress state — a depth map is
 * measured, not judged in a batch — so removing it is offered whenever there is
 * one, and a refusal is still said. A release that froze the map keeps its copy.
 */

import { validShare } from "@visionset/annotator";
import { Trash2 } from "lucide-react";
import { useState, type JSX } from "react";
import { toast } from "sonner";

import { Button, Popover, PopoverContent, PopoverTrigger } from "@robomous/ui-core";
import { useAssetDepth, useClearDepth } from "../../data/depthQueries";
import { refusalProse } from "../../data/refusals";
import { formatCount, formatMetres, formatShare } from "../../lib/format";
import type { components } from "../../generated/api";
import { DescriptionList, DescriptionRow } from "../../patterns/DataDisplay";

const ORIGIN: Record<components["schemas"]["DepthOrigin"], string> = {
  measured: "Measured",
  imported: "Imported, not declared measured",
  estimated: "Estimated by a model",
};

export function DepthFacts({
  projectId,
  assetId,
  hasDepth,
}: {
  readonly projectId: string;
  readonly assetId: string;
  /** The asset's `has_depth`: without a map nothing is asked for and nothing is shown. */
  readonly hasDepth: boolean;
}): JSX.Element | null {
  const descriptor = useAssetDepth(projectId, assetId, hasDepth);
  const clear = useClearDepth(projectId, assetId);

  if (!hasDepth && descriptor.data == null) return null;

  if (descriptor.isPending) {
    return (
      <p className="mt-4 text-xs text-muted-foreground" data-testid="depth-facts-loading">
        Reading the depth map…
      </p>
    );
  }
  if (descriptor.isError) {
    return (
      <p className="mt-4 text-xs text-pretty text-destructive" data-testid="depth-facts-error">
        {refusalProse(descriptor.error)}
      </p>
    );
  }
  const depth = descriptor.data;
  if (depth === null) return null;

  const total = depth.width * depth.height;
  const share = validShare(depth.valid_pixel_count, depth.width, depth.height);
  const remove = (): void => {
    clear.mutate(undefined, {
      onSuccess: () => void toast.success("Depth map removed", { description: "A release that holds it keeps its own copy." }),
      onError: (error) => void toast.error("Couldn’t remove the depth map", { description: refusalProse(error) }),
    });
  };

  return (
    <div className="mt-4 flex flex-col gap-1" data-testid="depth-facts">
      <DescriptionList title="Depth map" aside="metres, along the camera's z axis">
        <DescriptionRow term="Valid pixels" data-testid="depth-facts-valid">
          {formatShare(share)} <span className="text-muted-foreground">· {formatCount(depth.valid_pixel_count)} of {formatCount(total)}</span>
        </DescriptionRow>
        <DescriptionRow term="Range" data-testid="depth-facts-range">
          {depth.min_depth_m === null || depth.max_depth_m === null
            ? "No pixel carries a measurement"
            : `${formatMetres(depth.min_depth_m)} – ${formatMetres(depth.max_depth_m)}`}
        </DescriptionRow>
        <DescriptionRow term="Origin" data-testid="depth-facts-origin">
          {ORIGIN[depth.origin]}
        </DescriptionRow>
        <DescriptionRow term="Source" data-testid="depth-facts-source">
          {depth.source ?? <span className="text-muted-foreground">Not recorded</span>}
        </DescriptionRow>
        <DescriptionRow term="Size">
          {formatCount(depth.width)} × {formatCount(depth.height)}
        </DescriptionRow>
      </DescriptionList>
      <div className="-ml-2">
        <RemoveDepth pending={clear.isPending} onRemove={remove} />
      </div>
    </div>
  );
}

/** `Removing a row`'s card: a quiet button that asks before it acts, Cancel first and focused. */
function RemoveDepth({ pending, onRemove }: { readonly pending: boolean; readonly onRemove: () => void }): JSX.Element {
  const [open, setOpen] = useState(false);
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          disabled={pending}
          data-testid="depth-remove"
          className="text-muted-foreground hover:text-muted-foreground data-[state=open]:bg-muted"
        >
          <Trash2 aria-hidden="true" />
          {pending ? "Removing…" : "Remove depth map"}
        </Button>
      </PopoverTrigger>
      <PopoverContent side="bottom" align="start" className="w-64 gap-3 p-3" data-testid="depth-remove-confirm">
        <div className="flex flex-col gap-1">
          <p className="text-sm font-medium">Remove the depth map?</p>
          <p className="text-xs text-pretty text-muted-foreground">The image and its labels stay. A release that holds the map keeps its own copy.</p>
        </div>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" size="sm" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button
            type="button"
            variant="destructive"
            size="sm"
            data-testid="depth-remove-confirm-button"
            onClick={() => {
              setOpen(false);
              onRemove();
            }}
          >
            Remove depth map
          </Button>
        </div>
      </PopoverContent>
    </Popover>
  );
}

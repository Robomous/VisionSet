/**
 * The selected cuboid's bar on the scan view — the picture's object bar, for a
 * box: its class (the classes that hold a cuboid, as one undo step), framing it,
 * and deleting it. Placed by the picture's own rule (`placeObjectBar`): above the
 * box's extent, clear of every chip the scan's tags placed, else under it or
 * beside it — and keyed on the box, so a camera move
 * re-places it without replaying its entrance. A viewer's bar carries the lock
 * where the writes would be.
 */

import { cuboidCorners3D, screenOf, type CuboidScanAnnotation, type LabelClass, type Scene3D } from "@visionset/annotator";
import type { PlacedTag } from "@visionset/annotator/react";
import { ChevronDown, Focus, Lock, Trash2 } from "lucide-react";
import type { JSX } from "react";

import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger, Tooltip, TooltipContent, TooltipTrigger } from "@robomous/ui-core";
import { BarButton, BarDivider, BarShell } from "./CanvasBar";
import { BUTTON_PX, DIVIDER_PX, barCeiling, barWidth, placeObjectBar, type StageRect } from "./canvasBarLayout";

const CLASS_BUTTON_PX = 40;

export interface ScanObjectBarProps {
  readonly scene: Pick<Scene3D, "camera" | "frame" | "viewport">;
  readonly subject: CuboidScanAnnotation;
  readonly classes: readonly LabelClass[];
  readonly colorOf: (labelClass: string) => string;
  /** Absent for a viewer: the bar then shows the lock and no writes. */
  readonly onReassign?: (labelClass: string) => void;
  readonly onDelete?: () => void;
  readonly onFrame: () => void;
  readonly onReturnFocus?: () => void;
  /** Every chip and leader the scan's tag layer last placed, in the view's pixels: the bar keeps clear of them. */
  readonly tags?: readonly PlacedTag[];
}

/** The box's extent on screen, or `null` while any corner is behind the eye. */
function extentOf(scene: ScanObjectBarProps["scene"], subject: CuboidScanAnnotation) {
  const corners = cuboidCorners3D(subject.geometry, scene.frame).map((corner) => screenOf(scene.camera, scene.frame, scene.viewport, corner));
  if (corners.some((corner) => corner === null)) return null;
  const xs = corners.map((corner) => corner![0]);
  const ys = corners.map((corner) => corner![1]);
  const x = Math.min(...xs);
  const y = Math.min(...ys);
  const extent = { x, y, width: Math.max(...xs) - x, height: Math.max(...ys) - y };
  const { width, height } = scene.viewport;
  return extent.x > width || extent.y > height || extent.x + extent.width < 0 || extent.y + extent.height < 0 ? null : extent;
}

export function ScanObjectBar({ scene, subject, classes, colorOf, onReassign, onDelete, onFrame, onReturnFocus, tags = [] }: ScanObjectBarProps): JSX.Element | null {
  const extent = extentOf(scene, subject);
  if (extent === null) return null;
  const writable = onReassign !== undefined && onDelete !== undefined;
  const width = barWidth(writable ? [CLASS_BUTTON_PX, BUTTON_PX, DIVIDER_PX, BUTTON_PX] : [BUTTON_PX, BUTTON_PX]);
  const own: StageRect[] = [];
  const others: StageRect[] = [];
  for (const tag of tags) {
    const rects = [tag.chip, tag.leader].map((rect) => ({ x: rect.x, y: rect.y, width: rect.w, height: rect.h }));
    (tag.id === subject.id ? own : others).push(...rects);
  }
  // The view is the stage here: its size is the viewport the scene was projected through.
  const place = placeObjectBar({ extent, width, ceiling: barCeiling(false), stage: scene.viewport, own, others });
  return (
    <BarShell
      key={subject.id}
      label={`Object: ${subject.label_class}`}
      testId="scan-object-bar"
      left={`${place.left}px`}
      top={`${place.top}px`}
      side={place.side}
      width={width}
      pop
    >
      {writable ? (
        <DropdownMenu modal={false}>
          <DropdownMenuTrigger asChild>
            <BarButton label={`Change class: ${subject.label_class}`} data-testid="scan-reclass" className="w-10 gap-1 px-1.5">
              <span aria-hidden="true" className="size-3 shrink-0 rounded-[3px]" style={{ background: colorOf(subject.label_class) }} />
              <ChevronDown aria-hidden="true" className="size-3 text-muted-foreground" />
            </BarButton>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            align="start"
            side={place.side === "above" ? "top" : "bottom"}
            className="min-w-44"
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              onReturnFocus?.();
            }}
          >
            {classes.map((declared) => (
              <DropdownMenuItem key={declared.name} data-testid={`scan-reclass-${declared.name}`} onSelect={() => onReassign(declared.name)}>
                <span aria-hidden="true" className="size-2 shrink-0 rounded-full" style={{ background: colorOf(declared.name) }} />
                <span className="flex-1 truncate">{declared.name}</span>
                {declared.name === subject.label_class && <span className="text-xs text-muted-foreground">Current</span>}
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
      ) : (
        <Tooltip>
          <TooltipTrigger asChild>
            <span role="img" aria-label="Read-only" tabIndex={0} data-testid="scan-read-only" className="grid size-7 shrink-0 place-items-center rounded-[6px] text-muted-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring/30">
              <Lock className="size-4" aria-hidden="true" />
            </span>
          </TooltipTrigger>
          <TooltipContent side="bottom">Read-only — this box can be looked at here, not changed</TooltipContent>
        </Tooltip>
      )}
      <BarButton label="Frame it" shortcut="F" data-testid="scan-frame-selection" onClick={onFrame}>
        <Focus aria-hidden="true" />
      </BarButton>
      {writable && (
        <>
          <BarDivider />
          <BarButton label="Delete" shortcut="Del" tone="danger" data-testid="scan-delete" onClick={onDelete}>
            <Trash2 aria-hidden="true" />
          </BarButton>
        </>
      )}
    </BarShell>
  );
}


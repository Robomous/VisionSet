/**
 * The tool bar's left part on a scan — the picture's `ToolOptions`, for the
 * scan's tools: the tool in hand and its word, the class a drawing tool draws as,
 * and one muted line saying what the next press does. Where the editing tools
 * cannot be used, that line is the reason.
 */

import type { ScanViewPreset } from "@visionset/annotator";
import { Cuboid, Rotate3d } from "lucide-react";
import type { JSX } from "react";

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@robomous/ui-core";
import { classColor } from "../palette";
import { GeometryIcon } from "./GeometryIcon";
import { keepCanvasFocus } from "./keepCanvasFocus";
import { scanHint, SCAN_TOOL_WORD } from "./scanHints";
import type { ScanWorkspace } from "./scanWorkspace";

export function ScanToolOptions({ scan, preset }: { readonly scan: ScanWorkspace; readonly preset: ScanViewPreset | null }): JSX.Element {
  const kind = scan.toolKind;
  const pick =
    kind === "cuboid"
      ? { value: scan.cuboidClass, classes: scan.cuboidClasses, set: scan.setCuboidClass, label: "Cuboid class" }
      : kind === "polyline"
        ? { value: scan.polylineClass, classes: scan.polylineClasses, set: scan.setPolylineClass, label: "Polyline class" }
        : null;
  const hint = scanHint(scan, preset);
  return (
    <>
      <span className="flex shrink-0 items-center gap-2 text-sm font-medium" data-testid="active-tool" data-tool={kind}>
        {kind === "orbit" ? (
          <Rotate3d className="size-4" strokeWidth={1.5} absoluteStrokeWidth aria-hidden="true" />
        ) : kind === "cuboid" ? (
          <Cuboid className="size-4" strokeWidth={1.5} absoluteStrokeWidth aria-hidden="true" />
        ) : (
          <GeometryIcon tool={kind === "polyline" ? "polyline_3d" : "select"} />
        )}
        <span>{SCAN_TOOL_WORD[kind]}</span>
      </span>
      {pick !== null && pick.value !== null && (
        <Select key={kind} value={pick.value} onValueChange={pick.set}>
          <SelectTrigger
            size="sm"
            className="h-7 shrink-0 gap-1.5 border-0 bg-transparent px-1.5 text-sm shadow-none hover:bg-muted dark:bg-transparent dark:hover:bg-muted"
            aria-label={pick.label}
            data-testid={`scan-${kind}-class`}
            onMouseDown={keepCanvasFocus}
          >
            <span className="text-muted-foreground @max-[48rem]:sr-only">Class</span>
            <span aria-hidden="true" className="size-2.5 shrink-0 rounded-[3px]" style={{ background: classColor(pick.classes.find((one) => one.name === pick.value), pick.value) }} />
            <SelectValue />
          </SelectTrigger>
          <SelectContent onCloseAutoFocus={(event) => event.preventDefault()}>
            {pick.classes.map((declared) => (
              <SelectItem key={declared.name} value={declared.name} data-testid={`scan-${kind}-class-${declared.name}`}>
                {declared.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}
      {hint !== null && (
        <span
          data-testid={hint.testId}
          title={hint.text}
          className="min-w-0 truncate text-xs text-muted-foreground"
        >
          {hint.text}
        </span>
      )}
    </>
  );
}

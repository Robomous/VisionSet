import { WireFormatError, drawableGeometries, parseSchema, type Tool } from "@visionset/annotator";
import { ASSET_ACTION, declares } from "../data/capabilities";
import type { BatchAsset } from "../screens/queries";

/**
 * What of the held drawing tool a destination frame can keep, or `null` for Select.
 *
 * Only the manual class and shape: the class must be declared, draw something,
 * and the frame must declare `annotate`. A held shape the class cannot draw is
 * dropped rather than left for `toolFor` to reinterpret.
 */
export function carriedAcross(
  schema: unknown,
  destination: BatchAsset,
  activeClass: string | null,
  activeTool: Tool | null,
): { readonly labelClass: string; readonly tool: Tool | null } | null {
  if (activeClass === null || schema === undefined || !declares(destination, ASSET_ACTION.annotate)) return null;
  let declared;
  try {
    declared = parseSchema(schema).classes.find((one) => one.name === activeClass);
  } catch (error) {
    if (!(error instanceof WireFormatError)) throw error;
    return null;
  }
  if (declared === undefined) return null;
  const drawable: readonly Tool[] = drawableGeometries(declared);
  if (drawable.length === 0) return null;
  return { labelClass: activeClass, tool: activeTool !== null && drawable.includes(activeTool) ? activeTool : null };
}

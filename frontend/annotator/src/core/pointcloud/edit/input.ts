/**
 * How the scan view reads raw input, as pure functions the adapter calls.
 *
 * View mode keeps the viewer's own mapping: a primary drag orbits, a middle or
 * right drag (or any shift-drag) pans. Edit mode hands the primary button to the
 * editor, so orbit moves to the right button and pan to the middle one, with
 * shift + right as the pan for a trackpad that has no middle button. A pinned
 * view, such as the top-down one, never orbits: the drag that would pans.
 */

export type ScanPointerRole = "edit" | "orbit" | "pan";

/** `button` is `PointerEvent.button`: 0 primary, 1 middle, 2 right. */
export function scanPointerRole(button: number, shift: boolean, editing: boolean, pinned = false): ScanPointerRole {
  const role = freeRole(button, shift, editing);
  return pinned && role === "orbit" ? "pan" : role;
}

function freeRole(button: number, shift: boolean, editing: boolean): ScanPointerRole {
  if (button === 1) return "pan";
  if (!editing) return button === 2 || shift ? "pan" : "orbit";
  if (button === 0) return "edit";
  return shift ? "pan" : "orbit";
}

/**
 * What a key asks of the scan editor. `select-tool` and `orbit-tool` are the
 * rail's two ways of moving about — Orbit is the view mode, where a left drag
 * orbits; `frame-selection` brings the selected label into view.
 */
export type ScanKeyIntent =
  | "undo"
  | "redo"
  | "delete"
  | "cancel"
  | "commit"
  | "save"
  | "help"
  | "info"
  | "toggle-gallery"
  | "select-tool"
  | "orbit-tool"
  | "frame-selection"
  | "next-unsettled"
  | "next-low-score";

export interface ScanKeyPress {
  readonly key: string;
  readonly shift: boolean;
  readonly ctrl: boolean;
  readonly meta: boolean;
  readonly alt: boolean;
}

export interface ScanKeyBinding {
  /** `mod` folds Control and Command; Shift counts only beside `mod`. */
  readonly chord: string;
  readonly intent: ScanKeyIntent;
}

/** The editor's chords: what `scanKeyIntent` answers and what a shortcut list shows. */
export const SCAN_KEY_BINDINGS: readonly ScanKeyBinding[] = [
  { chord: "mod+z", intent: "undo" },
  { chord: "mod+shift+z", intent: "redo" },
  { chord: "mod+y", intent: "redo" },
  { chord: "mod+s", intent: "save" },
  { chord: "Delete", intent: "delete" },
  { chord: "Backspace", intent: "delete" },
  { chord: "Escape", intent: "cancel" },
  { chord: "Enter", intent: "commit" },
  { chord: "?", intent: "help" },
  { chord: "i", intent: "info" },
  { chord: "g", intent: "toggle-gallery" },
  { chord: "v", intent: "select-tool" },
  { chord: "h", intent: "orbit-tool" },
  { chord: "f", intent: "frame-selection" },
  { chord: "u", intent: "next-unsettled" },
  { chord: "l", intent: "next-low-score" },
];

const BY_CHORD: ReadonlyMap<string, ScanKeyIntent> = new Map(
  SCAN_KEY_BINDINGS.map((binding) => [binding.chord, binding.intent]),
);

/** The editor's chords; `null` for a key it leaves to the view or the page. */
export function scanKeyIntent(press: ScanKeyPress): ScanKeyIntent | null {
  if (press.alt) return null;
  const key = press.key.length === 1 ? press.key.toLowerCase() : press.key;
  const chord = press.ctrl || press.meta ? `mod+${press.shift ? "shift+" : ""}${key}` : key;
  return BY_CHORD.get(chord) ?? null;
}

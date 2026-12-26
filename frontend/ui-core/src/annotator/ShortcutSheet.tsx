/**
 * The shortcuts, read off the live registry, and the gestures, which cannot be.
 *
 * ## Half of this sheet is derived and half is written, and the split is not a
 * compromise
 *
 * The keyboard half is the registry and nothing else — see below. The
 * **Navigate** half is hand-written, and it has to be: a two-finger scroll, a
 * pinch and a middle-drag have no chord, so there is no row anywhere to read
 * them off. `bindings.ts` holds keystrokes; `AnnotatorCanvas`'s wheel listener
 * and pointer handlers hold these, as branches rather than as data.
 *
 * That makes the written half the thing that can drift, so it is kept small and
 * kept about *gestures only*. Anything with a chord — `h`, `mod+0` — appears in
 * the derived rows above and is not repeated here, however tempting: a gesture
 * list that also listed keys would be the hand-written table this file's whole
 * argument is against, reintroduced one row at a time.
 *
 * ## The list is derived, never retyped
 *
 * `core/input/bindings.ts` is the single source of truth for what a chord does,
 * and a hand-written table beside it drifts the first time a binding moves — which
 * is exactly what v1's `HelpModal.tsx` did, and what `actions.ts` predicted when
 * it wrote *"the help sheet **is** the registry"*. So this component takes a
 * `Registry` — the same `defaultRegistry(schema, overrides)` the canvas resolves
 * keystrokes against, class hotkeys and host overrides included — and renders
 * whatever is in it. Delete a binding and a row disappears; add a class to the
 * schema and a digit appears. Both are mutation-tested.
 *
 * What is *not* derived is the English. An action's `kind` is a discriminant, not
 * a sentence, so `PHRASES` turns one into the other — declared as a
 * `Record<ActionKind, …>` so that adding an eleventh action kind to the engine fails
 * to compile here rather than rendering a blank row. That is the `ProgressCounts`
 * bargain, one layer up.
 *
 * ## Host actions are open, so their phrasing degrades rather than throws
 *
 * `actions.ts` keeps `{kind: "host", name}` an *open* variant on purpose — core
 * enumerates no capability, the `DatasetChange.operation` precedent. A sheet that
 * demanded a phrase for every name would put core's own extension point behind a
 * lookup table here, so an unknown name renders as itself. The two names the
 * default table writes get real sentences.
 *
 * ## Where the browser still gets a chord is stated, not omitted
 *
 * `mod+c` / `mod+v` used to be *unclaimed*, and this sheet said so — a user who
 * cannot find a familiar chord in a list has no way to tell "not implemented"
 * from "not listed", and the second reading is the one that makes somebody file a
 * bug. They are claimed, so they are ordinary rows above. What is worth a note
 * instead is the surprising fact: inside a text field the chords are
 * still the browser's, because `AnnotatorCanvas` checks `isTextEntry` before it
 * runs anything. Same reasoning, different sentence.
 */

import {
  CLASS_HOTKEY_DIGITS,
  FOCUS_CLASS_FIELD,
  RESET_ZOOM,
  SAVE,
  SCAN_KEY_BINDINGS,
  NEXT_FRAME,
  OPEN_REVIEW,
  PREV_FRAME,
  FIRST_FRAME,
  LAST_FRAME,
  LEAP_BACK,
  LEAP_FORWARD,
  TOGGLE_FRAMES,
  NEXT_UNSETTLED,
  NEXT_LOW_SCORE,
  ZOOM_IN,
  ZOOM_OUT,
  TOGGLE_HAND,
  TOGGLE_ERASER,
  NEW_MASK,
  MASK_UNDO,
  ACCEPT_UNDO,
  ACCEPT_REDO,
  MASK_REDO,
  DELETE_MASK,
  POSE_UNDO,
  POSE_REDO,
  DELETE_POSE,
  NEXT_JOINT,
  PREV_JOINT,
  SKIP_JOINT,
  TOGGLE_OCCLUDED,
  NEW_POSE,
  FINISH_POSE,
  POSE_ESCAPE,
  NUDGE_JOINT_LEFT,
  NUDGE_JOINT_RIGHT,
  NUDGE_JOINT_UP,
  NUDGE_JOINT_DOWN,
  NUDGE_JOINT_LEFT_FAR,
  NUDGE_JOINT_RIGHT_FAR,
  NUDGE_JOINT_UP_FAR,
  NUDGE_JOINT_DOWN_FAR,
  NUDGE_SELECTION_LEFT,
  NUDGE_SELECTION_RIGHT,
  NUDGE_SELECTION_UP,
  NUDGE_SELECTION_DOWN,
  NUDGE_SELECTION_LEFT_FAR,
  NUDGE_SELECTION_RIGHT_FAR,
  NUDGE_SELECTION_UP_FAR,
  NUDGE_SELECTION_DOWN_FAR,
  COARSER_SUGGESTION,
  FINER_SUGGESTION,
  TOGGLE_HELP,
  TOGGLE_TAGS,
  TOGGLE_INFO,
  NEXT_PROPOSAL,
  PREV_PROPOSAL,
  REJECT_PROPOSAL,
  ACCEPT_SELECTED_PROPOSALS,
  ACCEPT_SHOWN_PROPOSALS,
  PREV_TRACK_OBSERVATION,
  NEXT_TRACK_OBSERVATION,
  PREV_TRACK_GAP,
  NEXT_TRACK_GAP,
  PREV_TRACK,
  NEXT_TRACK,
  type Action,
  type ActionKind,
  type Registry,
  type ScanKeyIntent,
} from "@visionset/annotator";
import { Fragment, type JSX, type ReactNode } from "react";

import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@robomous/ui-core";

import { modKey } from "./modKey";

/**
 * What each action kind means, in words.
 *
 * A function per kind rather than a string, because three of the ten carry a
 * payload a user needs to see — which class, which host capability.
 */
const PHRASES: Readonly<Record<ActionKind, (action: Action) => string>> = {
  send: (action) =>
    action.kind !== "send"
      ? ""
      : action.event.type === "cancel"
        ? "Cancel the gesture in progress"
        : action.event.type === "commit"
          ? // The ring close, and nothing else: with nothing in progress the
            // adapter's substitution reaches a host that no longer answers it —
            // the way on is the arrows, not `enter`.
            "Finish the shape being drawn"
          : "Take back the last polygon point",
  undo: () => "Undo",
  redo: () => "Redo",
  "delete-selection": () => "Delete the selected annotations",
  "select-all": () => "Select every annotation",
  "copy-selection": () => "Copy the selected annotations",
  // Named for what it does rather than for where it lands, because "here" is the
  // part that is not obvious: the clipboard survives moving to another frame.
  paste: () => "Paste them onto this frame, slightly offset",
  "activate-class": (action) =>
    action.kind === "activate-class" && action.labelClass !== null
      ? `Draw with “${action.labelClass}”`
      : "Select mode — draw nothing",
  "toggle-tag": (action) =>
    action.kind === "toggle-tag" ? `Tag this asset “${action.labelClass}”` : "",
  host: (action) => (action.kind === "host" ? hostPhrase(action.name) : ""),
};

/** The names the default table writes; anything else speaks for itself. */
function hostPhrase(name: string): string {
  if (name === RESET_ZOOM) return "Fit the asset to the window";
  if (name === TOGGLE_HELP) return "Show or hide this sheet";
  if (name === FOCUS_CLASS_FIELD) return "Jump to the class picker";
  if (name === SAVE) return "Save now, and stay on this frame";
  if (name === PREV_FRAME) return "Save and go to the previous frame";
  if (name === NEXT_FRAME) return "Save and go to the following frame";
  if (name === LEAP_BACK) return "Save and go ten frames back";
  if (name === LEAP_FORWARD) return "Save and go ten frames on";
  if (name === FIRST_FRAME) return "Save and go to the job's first frame";
  if (name === LAST_FRAME) return "Save and go to the job's last frame";
  if (name === TOGGLE_FRAMES) return "Show or hide the job's frames";
  if (name === NEXT_UNSETTLED) return "Save and go to the next frame still needing review, within the gallery's filters";
  if (name === NEXT_LOW_SCORE) return "Save and go to the next frame whose model score is below the review threshold";
  if (name === ZOOM_IN) return "Zoom in";
  if (name === ZOOM_OUT) return "Zoom out";
  if (name === OPEN_REVIEW) return "Review the job — settle what is left and finish it";
  if (name === TOGGLE_TAGS) return "Open or close the frame's tags";
  if (name === TOGGLE_INFO) return "Open or close the frame's information";
  if (name === TOGGLE_HAND) return "Turn the hand on or off — with it on, any drag pans";
  if (name === TOGGLE_ERASER) return "Brush: switch between painting and erasing";
  if (name === NEW_MASK) return "Brush: let go of the mask, so the next stroke starts a new one";
  if (name === MASK_UNDO) return "Undo the last mask edit — masks keep their own history";
  if (name === ACCEPT_UNDO) return "Undo the last accepted propagation — removes the labels it stored, unless one was edited since";
  if (name === ACCEPT_REDO) return "Store the undone propagation's labels again";
  if (name === MASK_REDO) return "Redo the last mask edit";
  if (name === DELETE_MASK) return "Delete the selected mask";
  if (name === POSE_UNDO) return "Undo the last pose edit — poses keep their own history";
  if (name === POSE_REDO) return "Redo the last pose edit";
  if (name === DELETE_POSE) return "Delete the selected person";
  if (name === NEXT_JOINT) return "Select the next joint, in the skeleton's order";
  if (name === PREV_JOINT) return "Select the previous joint";
  if (name === SKIP_JOINT) return "Skip the joint being placed, or mark the selected joint unlabeled";
  if (name === TOGGLE_OCCLUDED) return "Switch the selected joint between visible and occluded";
  if (name === NEW_POSE) return "Keypoints: stop placing, so the next press starts a new person";
  if (name === FINISH_POSE) return "Finish the person being placed";
  if (name === POSE_ESCAPE) return "Stop placing, or let go of the selected person";
  if (name === NUDGE_JOINT_LEFT || name === NUDGE_JOINT_RIGHT || name === NUDGE_JOINT_UP || name === NUDGE_JOINT_DOWN) {
    return "Nudge the selected joint one pixel";
  }
  if (name === NUDGE_JOINT_LEFT_FAR || name === NUDGE_JOINT_RIGHT_FAR || name === NUDGE_JOINT_UP_FAR || name === NUDGE_JOINT_DOWN_FAR) {
    return "Nudge the selected joint ten pixels";
  }
  if (name === NUDGE_SELECTION_LEFT || name === NUDGE_SELECTION_RIGHT || name === NUDGE_SELECTION_UP || name === NUDGE_SELECTION_DOWN) {
    return "Move the selected shapes one pixel";
  }
  if (
    name === NUDGE_SELECTION_LEFT_FAR ||
    name === NUDGE_SELECTION_RIGHT_FAR ||
    name === NUDGE_SELECTION_UP_FAR ||
    name === NUDGE_SELECTION_DOWN_FAR
  ) {
    return "Move the selected shapes ten pixels";
  }
  if (name === NEXT_PROPOSAL) return "Proposals: focus the next one";
  if (name === PREV_PROPOSAL) return "Proposals: focus the previous one";
  if (name === REJECT_PROPOSAL) return "Proposals: reject the focused one — it is never written";
  if (name === ACCEPT_SELECTED_PROPOSALS) return "Proposals: accept the selected ones";
  if (name === ACCEPT_SHOWN_PROPOSALS) return "Proposals: accept every one shown";
  if (name === PREV_TRACK_OBSERVATION) return "Tracks: save and go to the followed track's previous frame";
  if (name === NEXT_TRACK_OBSERVATION) return "Tracks: save and go to the followed track's next frame";
  if (name === PREV_TRACK_GAP) return "Tracks: save and go to the previous frame the followed track misses";
  if (name === NEXT_TRACK_GAP) return "Tracks: save and go to the next frame the followed track misses";
  if (name === PREV_TRACK) return "Tracks: follow the previous track of this sequence";
  if (name === NEXT_TRACK) return "Tracks: follow the next track of this sequence";
  if (name === COARSER_SUGGESTION) return "A smaller brush, or a coarser suggested outline";
  if (name === FINER_SUGGESTION) return "A larger brush, or a finer suggested outline";
  return name;
}

const NAMED_KEYS: Readonly<Record<string, { readonly symbol: string; readonly name: string }>> = {
  arrowleft: { symbol: "←", name: "Left arrow" },
  arrowright: { symbol: "→", name: "Right arrow" },
  arrowup: { symbol: "↑", name: "Up arrow" },
  arrowdown: { symbol: "↓", name: "Down arrow" },
  pageup: { symbol: "Page Up", name: "Page Up" },
  pagedown: { symbol: "Page Down", name: "Page Down" },
  " ": { symbol: "Space", name: "Space" },
};

function keyLabel(part: string, apple: boolean): ReactNode {
  if (part === "mod") return apple ? "⌘" : "Ctrl";
  const named = NAMED_KEYS[part];
  if (named === undefined) return part.charAt(0).toUpperCase() + part.slice(1);
  if (named.symbol === named.name) return named.name;
  return (
    <>
      <span aria-hidden="true">{named.symbol}</span>
      <span className="sr-only">{named.name}</span>
    </>
  );
}

/** `+` joins the keys and is also a key itself, always the last one. */
function keysOf(chord: string): readonly string[] {
  return chord.match(/[^+]+|\+$/g) ?? [];
}

/**
 * A chord in the spelling a person reads, one box per key.
 *
 * `mod` is the one part that is not literal: it folds Control and Command, so it
 * renders as whichever the reader's platform actually presses.
 */
function Chord({ chord, apple }: { readonly chord: string; readonly apple: boolean }): JSX.Element {
  return (
    <span className="inline-flex items-center gap-1 whitespace-nowrap">
      {keysOf(chord).map((part, at) => (
        <Fragment key={part}>
          {at > 0 && <span className="text-xs text-muted-foreground">+</span>}
          <kbd className="rounded-sm border border-border bg-muted px-1.5 py-0.5 font-mono text-xs whitespace-nowrap">
            {keyLabel(part, apple)}
          </kbd>
        </Fragment>
      ))}
    </span>
  );
}

/** Scrolls inside the dialog, so the scrollbar does not cut its round corners. */
function SheetScroll({ children }: { readonly children: ReactNode }): JSX.Element {
  return (
    <div
      data-testid="shortcut-scroll"
      tabIndex={0}
      className="-mx-2 grid min-h-0 gap-4 overflow-y-auto rounded-md px-2 py-1 outline-none focus-visible:ring-2 focus-visible:ring-ring/30 focus-visible:ring-inset"
    >
      {children}
    </div>
  );
}

/** One gesture, and what it does. The left half is prose, not a chord. */
interface GestureRow {
  readonly gesture: string;
  readonly means: string;
}

/**
 * How to move the picture, organised by what a person wants rather than by what
 * they are holding.
 *
 * The length of the list is the point of it: a trackpad has no second mouse
 * button and a pen has none either, so until this each of them had no pan at
 * all. The middle-and-right drag is the row that always worked, and it is last
 * rather than first because it is the one fewest readers can use.
 *
 * The scroll wheel is **not** here: a wheel notch and a two-finger scroll are
 * told apart, so the wheel is a zoom and lives under that heading.
 */
function panning(mod: string): readonly GestureRow[] {
  return [
    { gesture: "Two-finger scroll", means: "Trackpad. Moves in both directions" },
    // `Space` has no row above and cannot have one — a keystroke is a press, and
    // this is a hold. The hand's *other* spelling, `h`, is in the derived rows
    // and is deliberately not repeated here.
    { gesture: "Hold Space and drag", means: "The hand, for as long as the key is down" },
    { gesture: "Middle-drag or right-drag", means: "Works whatever tool is active" },
    // The one thing about this model somebody has to be told outright, rather
    // than being left to discover that a modifier changes what a scroll means.
    { gesture: `${mod} is what changes it`, means: "Held, a trackpad scroll zooms instead" },
  ];
}

function zooming(mod: string): readonly GestureRow[] {
  return [
    { gesture: "Pinch", means: "Trackpad. Zooms about the pointer" },
    // The wheel is here rather than under panning because the two devices are
    // told apart: a notch zooms, a two-finger scroll pans.
    { gesture: "Scroll wheel", means: "Mouse. Zooms about the pointer" },
    { gesture: `${mod} and scroll`, means: "The same, on any device" },
    // The buttons and the readout, which no chord reaches. Fitting does have one
    // — `mod+0` — so the fit button is left to the derived row that names it.
    { gesture: "The − and + buttons", means: "Bottom right of the picture. 5% to 800%" },
  ];
}

function pressing(): readonly GestureRow[] {
  return [
    { gesture: "Click an annotation", means: "With a drawing tool or Suggest, selects it and switches to Select" },
    { gesture: "Drag from inside one", means: "With a box tool, draws a new box over it" },
    { gesture: "Shift + click or drag", means: "Draws or asks over it instead. The rail's Draw over button does the same" },
  ];
}

function touching(): readonly GestureRow[] {
  return [
    { gesture: "One finger", means: "Draws, or pans while the hand is on" },
    { gesture: "Two fingers", means: "Pinch and drag together, about the point between them" },
  ];
}

/** The keys the panel's vertex list answers while it has the focus, for a lane and a polygon alike. */
function proposalKeys(): readonly GestureRow[] {
  return [
    { gesture: "J, K or the arrows", means: "Move between proposals" },
    { gesture: "Space", means: "Select or let go of the focused proposal" },
    { gesture: "X", means: "Reject the focused proposal — it is never written" },
    { gesture: "A", means: "Accept the selected proposals" },
    { gesture: "Shift + A", means: "Accept every proposal shown" },
    { gesture: "Escape", means: "Discard the proposals; nothing is written" },
  ];
}

function vertexKeys(): readonly GestureRow[] {
  return [
    { gesture: "Arrows, Home, End, Page keys", means: "Move between vertices" },
    { gesture: "Alt + arrows", means: "Nudge the vertex one pixel, ten with Shift" },
    { gesture: "Insert", means: "Add a vertex halfway to the next one" },
    { gesture: "Delete", means: "Remove the vertex" },
  ];
}

export interface ShortcutSheetProps {
  readonly open: boolean;
  readonly onOpenChange: (open: boolean) => void;
  /** The map the canvas resolves against — `defaultRegistry(schema, overrides)`. */
  readonly registry: Registry;
  /** Hand the keyboard back to the view. */
  readonly onReturnFocus?: () => void;
}

export function ShortcutSheet({ open, onOpenChange, registry, onReturnFocus }: ShortcutSheetProps): JSX.Element {
  // Read once, here, so the rows and the ordering come from the same walk. Class
  // hotkeys sort to the end because they are the schema's rather than the
  // engine's, and a reader looking for `mod+z` should not scroll past nine first.
  const rows = [...registry.entries()].map(([chord, action]) => ({ chord, action }));
  const digits: ReadonlySet<string> = new Set(CLASS_HOTKEY_DIGITS);
  const engine = rows.filter((row) => !digits.has(row.chord));
  const classes = rows.filter((row) => digits.has(row.chord));

  const apple = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform);
  const mod = modKey();

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        data-testid="shortcut-sheet"
        className="flex max-h-[80vh] flex-col overflow-visible sm:max-w-xl"
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          onReturnFocus?.();
        }}
        // `?` closes it again, which is what "toggle" means. Escape is Radix's
        // own and needs nothing here; `?` does, because while the sheet is open
        // the annotator no longer holds focus and never sees the key.
        onKeyDown={(event) => {
          if (event.key === "?") {
            event.preventDefault();
            onOpenChange(false);
          }
        }}
      >
        <DialogTitle>Shortcuts and gestures</DialogTitle>
        <DialogDescription>
          Every chord the annotator claims, read from the live binding table, and the
          gestures that move the picture.
        </DialogDescription>

        <SheetScroll>
          <Rows testId="shortcut-rows" rows={engine} apple={apple} />

          {classes.length > 0 && (
            <>
              <h3 className="mt-2 text-base font-semibold">Classes</h3>
              <p className="text-xs text-muted-foreground">
                Digit N is row N of this batch&rsquo;s pinned schema, in the order it was
                authored. Classes past the ninth have no chord.
              </p>
              <Rows testId="shortcut-class-rows" rows={classes} apple={apple} />
            </>
          )}

          <h3 className="mt-2 text-base font-semibold">Draw or select</h3>
          <Gestures testId="shortcut-press-rows" caption="A press that starts on an annotation" rows={pressing()} />

          <h3 className="mt-2 text-base font-semibold">Navigate</h3>
          <p className="text-xs text-muted-foreground">
            Nothing here is a chord, so none of it can come from the table above — a pointer
            gesture has no row to be read off. Both modifiers work on every platform; the label
            shows the one this machine presses.
          </p>
          <Gestures testId="shortcut-pan-rows" caption="Move the picture" rows={panning(mod)} />
          <Gestures testId="shortcut-zoom-rows" caption="Change the zoom" rows={zooming(mod)} />
          <Gestures testId="shortcut-touch-rows" caption="On a touchscreen" rows={touching()} />

          <h3 className="mt-2 text-base font-semibold">In the proposal list</h3>
          <Gestures testId="shortcut-proposal-rows" caption="With the model proposals list focused" rows={proposalKeys()} />

          <h3 className="mt-2 text-base font-semibold">In the vertex list</h3>
          <Gestures testId="shortcut-vertex-rows" caption="With a vertex in the panel focused" rows={vertexKeys()} />

          <h3 className="mt-2 text-base font-semibold">Inside a text field</h3>
          <p className="text-xs text-muted-foreground" data-testid="shortcut-text-fields">
            <kbd className="rounded-sm border border-border bg-muted px-1 whitespace-nowrap">{mod} + C</kbd> and{" "}
            <kbd className="rounded-sm border border-border bg-muted px-1 whitespace-nowrap">{mod} + V</kbd> copy and
            paste annotations on the canvas — and the clipboard survives moving to another frame, so
            a shape can be carried forward. While you are typing in a field they are the
            browser&rsquo;s, and copy text as usual.
          </p>
        </SheetScroll>
      </DialogContent>
    </Dialog>
  );
}

/** What each scan-editor intent does; a `Record` so a new intent fails to compile here. */
const SCAN_PHRASES: Readonly<Record<ScanKeyIntent, string>> = {
  undo: "Undo",
  redo: "Redo",
  save: "Save now, and stay on this scan",
  delete: "Delete the selected label",
  cancel: "Cancel the label being drawn — or, with nothing in progress, clear the selection",
  commit: "Finish a polyline, or a cuboid's width or height",
  help: "Show or hide this sheet",
  info: "Open or close the scan's information",
  "toggle-gallery": "Show or hide the job's scans",
  "select-tool": "Select: adjust a label, a left drag editing",
  "orbit-tool": "Orbit: look round the scan, a left drag orbiting",
  "frame-selection": "Bring the selected label into view",
  "next-unsettled": "Save and go to the next scan still needing review, within the gallery's filters",
  "next-low-score": "Save and go to the next scan whose model score is below the review threshold",
};

const SCAN_GESTURES: readonly GestureRow[] = [
  { gesture: "Drag", means: "With Orbit, orbits the view. With any other tool, draws or adjusts a label" },
  { gesture: "Right-drag", means: "With Orbit, pans the view. With any other tool, orbits it" },
  { gesture: "Middle-drag", means: "Pans the view, with any tool" },
  { gesture: "Shift-drag", means: "With Orbit, pans the view. With any other tool, Shift and right-drag pans" },
  { gesture: "Scroll", means: "Zooms the view" },
];

export interface ScanShortcutSheetProps {
  readonly open: boolean;
  readonly onOpenChange: (open: boolean) => void;
  readonly onReturnFocus?: () => void;
}

/** A scan's shortcuts, read off the scan editor's own binding table (`SCAN_KEY_BINDINGS`). */
export function ScanShortcutSheet({ open, onOpenChange, onReturnFocus }: ScanShortcutSheetProps): JSX.Element {
  const apple = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform);
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        data-testid="shortcut-sheet"
        data-sheet="scan"
        className="flex max-h-[80vh] flex-col overflow-visible sm:max-w-xl"
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          onReturnFocus?.();
        }}
        onKeyDown={(event) => {
          if (event.key === "?") {
            event.preventDefault();
            onOpenChange(false);
          }
        }}
      >
        <DialogTitle>Shortcuts and gestures</DialogTitle>
        <DialogDescription>
          Every chord the scan editor claims, read from its binding table. They answer while the
          scan view has focus.
        </DialogDescription>

        <SheetScroll>
          <table className="w-full border-separate border-spacing-y-1" data-testid="shortcut-rows">
            <tbody>
              {SCAN_KEY_BINDINGS.map((binding) => (
                <tr key={binding.chord} data-chord={binding.chord}>
                  <td className="w-32 pr-4 align-top">
                    <Chord chord={binding.chord} apple={apple} />
                  </td>
                  <td className="text-sm text-muted-foreground">{SCAN_PHRASES[binding.intent]}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <h3 className="mt-2 text-base font-semibold">Move the view</h3>
          <p className="text-xs text-muted-foreground" data-testid="shortcut-scan-view-keys">
            With the view focused, the arrow keys orbit, plus and minus zoom, and 0 resets the view. The
            digit row arms the scan&rsquo;s classes, as in the Classes list: digit N draws the Nth.
          </p>
          <Gestures testId="shortcut-scan-gesture-rows" caption="With the pointer" rows={SCAN_GESTURES} />
        </SheetScroll>
      </DialogContent>
    </Dialog>
  );
}

/**
 * A gesture list, shaped like `Rows` so the two read as one sheet.
 *
 * Deliberately a second component rather than a widened `Rows`: those rows come
 * from the registry and carry an `Action`, these are written by hand and carry a
 * sentence, and folding them together would make the derived half look
 * hand-written — which is the exact confusion this file's docstring exists to
 * prevent.
 */
function Gestures({
  testId,
  caption,
  rows,
}: {
  readonly testId: string;
  readonly caption: string;
  readonly rows: readonly GestureRow[];
}): JSX.Element {
  return (
    <table className="w-full border-separate border-spacing-y-1" data-testid={testId}>
      <caption className="text-left text-xs font-medium text-muted-foreground">
        {caption}
      </caption>
      <tbody>
        {rows.map((row) => (
          <tr key={row.gesture}>
            <td className="w-48 align-top text-sm">{row.gesture}</td>
            <td className="text-sm text-muted-foreground">{row.means}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Rows({
  testId,
  rows,
  apple,
}: {
  readonly testId: string;
  readonly rows: readonly { readonly chord: string; readonly action: Action }[];
  readonly apple: boolean;
}): JSX.Element {
  return (
    <table className="w-full border-separate border-spacing-y-1" data-testid={testId}>
      <tbody>
        {rows.map((row) => (
          <tr key={row.chord} data-chord={row.chord}>
            <td className="w-32 pr-4 align-top">
              <Chord chord={row.chord} apple={apple} />
            </td>
            <td className="text-sm text-muted-foreground">
              {PHRASES[row.action.kind](row.action)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

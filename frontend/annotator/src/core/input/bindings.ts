/**
 * The map: v1's keyboard half ported, the bindings v1 never had, and the class
 * hotkeys derived from the schema.
 *
 * v1's whole delivery mechanism was one line —
 * `document.addEventListener("keydown", onKey)` — over a 210-line `if`/`else`
 * chain with the tool keys, the lane-attribute keys and the zoom reset
 * interleaved. This file is that chain as a table, and `runAction.ts` is what
 * carries a row out.
 *
 * ## The table
 *
 * | chord | action | lineage |
 * | --- | --- | --- |
 * | `escape` | `send cancel` | **v1** `Escape`. `machine.ts` has one cancel rule per state, so v1's Escape-precedence bug is unrepresentable. |
 * | `enter` | `send commit` | **v1** `Enter`. `closeSession` keeps the `MIN_POLYGON_POINTS` gate. |
 * | `delete` | `delete-selection` | **v1** `Delete`, annotation arm only. |
 * | `backspace` | take back the last polygon point | **NEW**, and see below. |
 * | `mod+z` | `undo` | **NEW.** v1 has no undo at all. |
 * | `mod+shift+z` | `redo` | **NEW.** The only redo chord; see `keys.ts` on the `mod` fold. |
 * | `mod+a` | `select-all` | **NEW.** The other half of `delete-selection`. |
 * | `mod+c` | `copy-selection` | **v1** `Ctrl/⌘+C`, and see below. |
 * | `mod+v` | `paste` | **v1** `Ctrl/⌘+V`. |
 * | `mod+0` | `host reset-zoom` | **v1** `Ctrl/⌘+0` → 100%. |
 * | `?` | `host toggle-help` | **v1** `?` → the help modal. |
 * | `v` | `activate-class null` | **v1** `v` → the select tool. |
 * | `x` | `host skip-frame` | **NEW.** The other frame-resolution verb; see below. |
 * | `shift+←` `shift+→` `home` `end` | `host leap-back` … `last-frame` | **NEW.** The frame dock's longer moves, on the stepper's save-first path. |
 * | `g` | `host toggle-frames` | **NEW.** The frame dock's panel of every frame. |
 * | `u` `l` | `host next-unsettled` / `next-low-score` | **NEW.** The review queue's moves, save-first. |
 * | `=` `+` `-` | `host zoom-in` / `zoom-out` | **NEW.** The dock's zoom steps; the adapter answers them, as it answers `mod+0`. |
 *
 * `enter` is the one chord with **two** meanings, and only one of them is in this
 * table. The host's `save-and-next` uses `enter` too — which is already the ring
 * close. They never overlap: a commit means something only while
 * a shape is being drawn. So the substitution happens in the adapter, which is
 * the only layer holding the interaction state, and this row stays the commit.
 * A second `enter` row here would shadow it, because the fold is last-wins.
 *
 * Digits `1`–`9` are deliberately **not** here: they come from
 * `classHotkeys(schema)`, and the separation is what lets a test assert this
 * table holds no bare digit — which is the collision proof.
 *
 * ## What v1 had and this does not, each with its reason
 *
 * **`b`, `p`** (bbox, polygon). The tool is *derived from the class*
 * (`tool.ts`), so a tool key would have to pick *some* bbox class, and "some" is
 * a choice the schema authors. Here a tool key **is** a class key: `1`–`9`.
 * `v` survives only because select mode is the *absence* of a class — `tool.ts`
 * cause 1 — so it names none.
 *
 * **`k`, `l`** (keypoint, polyline). v1's tool keys; a tool is a class choice
 * here, so the keypoints and polyline tools are reached through their classes'
 * keys like every other drawing tool.
 *
 * **`1`–`6`, `q`/`w`/`e`/`r`, `o`/`e`** — v1's lane-attribute hotkeys. Attributes
 * are schema-declared and an attribute editor is a panel, not a canvas binding.
 * Worth naming rather than omitting, because `1`–`6` is exactly the range the
 * class hotkeys now claim.
 *
 * **`mod+c` / `mod+v`** — copy and paste. These were once deferred, with the
 * chords left unclaimed so the browser kept them rather than being shadowed by a
 * no-op. They are claimed now, and the four questions that had to be answered
 * first are answered in
 * `interaction/clipboard.ts` — who owns a clipboard (a session object, not the
 * per-asset store), how a paste mints identity (freshly, and not through
 * `draftAnnotation`, whose attribute defaults are the wrong thing for a copy),
 * which frame the 20 px offset is in (screen, converted by `tolerance.ts`, the
 * one module allowed to name a zoom), and what pasting a `classification_tag`
 * does (nothing, the way `tags.ts` makes a second tag unrepresentable rather
 * than refusing one).
 *
 * The rule they inherit from the deferral is the *adapter's*: a chord in a text
 * field is the browser's. `AnnotatorCanvas` checks `isTextEntry` before it runs
 * anything, so `mod+c` in the notes field copies text and not boxes.
 *
 * **`Delete`'s vertex arm.** v1 deleted the selected *vertex* first and the
 * annotation second. There is no vertex selection here — `Selection` is
 * annotation ids — and vertex removal is a secondary-click or ctrl-click on a
 * vertex, in `machine.ts`'s idle row, whose docstring already names this key:
 * *"the remedy for deleting a polygon … is explicit: select it and press
 * Delete."* Inventing a vertex selection to port the arm would invent a concept
 * nothing else here has.
 *
 * **The `inInput` guard** is not dropped, it is *relocated*:
 * `event.target instanceof HTMLInputElement` is a DOM question and belongs in the
 * adapter. `index.ts` lists it with everything else the adapter owes, including
 * the part that is easy to lose — v1 ran `Escape` *before* that guard, so
 * Escape blurs a field.
 *
 * ## Class hotkeys bind by name, never by index
 *
 * `tags.ts` already wrote the case: the registry is remappable, so a binding can
 * outlive the class it names — and it answers `null` for exactly that.
 * `types.ts` says *"identity is NEVER an array index"*, and a `LabelClass` has no
 * id, so its name is the only identity it has. And index-addressing **silently
 * retargets**: a remap saved against a twelve-class schema and reloaded after a
 * class was inserted at position 2 would point at a different class and do the
 * wrong thing, where a name refuses.
 *
 * **Digit N is palette row N** — all of `schema.classes`, in the authored order
 * `types.ts` preserves, first nine, with **no filtering**. Filtering to the
 * drawable-plus-taggable would make the digits skip rows (press `3`, get the
 * fourth), and a `polyline` class has to stay reachable so a palette can say
 * *this class cannot be drawn here*, which is `drawableGeometry`'s stated
 * purpose. Classes past the ninth get no hotkey: not `0` as a tenth, which is an
 * off-by-one dressed as a round number, and not two-digit chords. A forty-class
 * schema is normal, no keyboard scheme covers it, and the palette is the complete
 * surface — `hotkeyForClass` is exported so that palette shows the same numbering
 * instead of recomputing one free to disagree.
 *
 * These take the **schema**, not the document, and it is not only the narrower
 * precondition: a registry is a function of the schema, so a host memoizing on
 * the argument rebuilds it when the contract changes rather than on every
 * annotation edit. The cost is one inlined `find` where `classNamed` is the
 * document-level spelling of the same lookup.
 *
 * ## Fold semantics: last wins, `null` unbinds, and nothing throws
 *
 * `registryOf([...DEFAULT_BINDINGS, ...classHotkeys(schema), ...overrides])` is
 * the whole remapping story. The fold **is** the remap, which is why a duplicate
 * chord is last-wins rather than an error: throwing would make a legitimate
 * override crash a session, and core has no loud channel anyway — `console` is
 * not nameable inside `src/core/`. That this table has no duplicate of its own is
 * a *test*, where the assertion belongs.
 */

import { isTaggableClass } from "../interaction/tags";
import { drawableGeometries } from "../interaction/tool";
import type { AnnotationSchema } from "../types";
import {
  FOCUS_CLASS_FIELD,
  RESET_ZOOM,
  SAVE,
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
  TOGGLE_HELP,
  TOGGLE_TAGS,
  TOGGLE_INFO,
  COARSER_SUGGESTION,
  FINER_SUGGESTION,
  TOGGLE_HAND,
  TOGGLE_SUGGEST,
  TOGGLE_ERASER,
  NEW_MASK,
  MASK_UNDO,
  ACCEPT_UNDO,
  ACCEPT_REDO,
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
} from "./actions";
import type { Action } from "./actions";
import { chordOf } from "./keys";
import type { Keystroke } from "./keys";

/** One row of the map. `action: null` unbinds the chord — see `registryOf`. */
export interface Binding {
  readonly chord: string;
  readonly action: Action | null;
}

/** Chord to action. Built once per schema, read once per keystroke. */
export type Registry = ReadonlyMap<string, Action>;

/** The digits class hotkeys are drawn from, in order. Nine, and no tenth. */
export const CLASS_HOTKEY_DIGITS = ["1", "2", "3", "4", "5", "6", "7", "8", "9"] as const;

/** v1's keyboard half, plus undo, redo and select-all. The table is above. */
export const DEFAULT_BINDINGS: readonly Binding[] = [
  { chord: "escape", action: { kind: "send", event: { type: "cancel" } } },
  { chord: "enter", action: { kind: "send", event: { type: "commit" } } },
  { chord: "delete", action: { kind: "delete-selection" } },
  // `Backspace` is not a synonym for `Delete`, and that is deliberate rather than
  // an oversight.
  //
  // The two chords used to mean one thing, so one of them was free — and the split
  // is the conventional one: `Delete` removes a *thing*, `Backspace` takes back the
  // *last thing you did*, which is what it means in every text field and every
  // drawing tool. What it buys is a capability that had **no spelling at all**:
  // v1 took a polygon point back with a right-click, and that gesture
  // has no path through the React adapter, which answers every non-primary press
  // with a pan. `mod+z` cannot serve, because a pending polygon is not in the
  // command log.
  //
  // Outside `drawing-polygon` the intent is silent — `machine.ts`'s rows are
  // partial — so this costs a synonym and takes away no capability.
  { chord: "backspace", action: { kind: "send", event: { type: "take-back-point" } } },
  { chord: "mod+z", action: { kind: "undo" } },
  { chord: "mod+shift+z", action: { kind: "redo" } },
  { chord: "mod+a", action: { kind: "select-all" } },
  { chord: "mod+c", action: { kind: "copy-selection" } },
  { chord: "mod+v", action: { kind: "paste" } },
  { chord: "mod+0", action: { kind: "host", name: RESET_ZOOM } },
  { chord: "?", action: { kind: "host", name: TOGGLE_HELP } },
  // `c` and not `mod+c`, which is copy. A bare letter is safe here for the
  // reason `v` is: the canvas is not a text field, and the one field this chord
  // opens takes the focus with it — so the next `c` is typed into the filter
  // rather than reaching this table at all.
  { chord: "c", action: { kind: "host", name: FOCUS_CLASS_FIELD } },
  { chord: "mod+s", action: { kind: "host", name: SAVE } },
  // The arrows step between frames — the host saves first and answers `false`
  // where there is nowhere to go. `r` opens the job's review and `t` the frame's
  // tags, bare letters on `c`'s terms.
  { chord: "arrowleft", action: { kind: "host", name: PREV_FRAME } },
  { chord: "arrowright", action: { kind: "host", name: NEXT_FRAME } },
  // The frame dock's longer moves, on the same save-first step: ten at a time
  // with Shift held, and the two ends. None of the four had a meaning here.
  { chord: "shift+arrowleft", action: { kind: "host", name: LEAP_BACK } },
  { chord: "shift+arrowright", action: { kind: "host", name: LEAP_FORWARD } },
  { chord: "home", action: { kind: "host", name: FIRST_FRAME } },
  { chord: "end", action: { kind: "host", name: LAST_FRAME } },
  // `g`, the dock's panel of every frame — a bare letter on `c`'s terms.
  { chord: "g", action: { kind: "host", name: TOGGLE_FRAMES } },
  // The review queue's two moves. `u` is shadowed by `POSE_BINDINGS` only while
  // poses own the keyboard; `l` was v1's polyline tool, unbound here since.
  { chord: "u", action: { kind: "host", name: NEXT_UNSETTLED } },
  { chord: "l", action: { kind: "host", name: NEXT_LOW_SCORE } },
  // The zoom steps beside `mod+0`'s fit. Bare: the canvas is not a text field,
  // and `+` is `=` with Shift on most layouts, so both spell zoom in.
  { chord: "=", action: { kind: "host", name: ZOOM_IN } },
  { chord: "+", action: { kind: "host", name: ZOOM_IN } },
  { chord: "-", action: { kind: "host", name: ZOOM_OUT } },
  { chord: "r", action: { kind: "host", name: OPEN_REVIEW } },
  { chord: "t", action: { kind: "host", name: TOGGLE_TAGS } },
  { chord: "i", action: { kind: "host", name: TOGGLE_INFO } },
  // `s`, one more bare letter. Not `mod+s`, which is `SAVE` — the two are
  // different chords and the fold never sees them collide. A host with no model
  // connection answers `false` and the chord falls through, which is what makes
  // claiming it safe on a build that cannot serve it.
  { chord: "s", action: { kind: "host", name: TOGGLE_SUGGEST } },
  // The brackets, beside the tool they adjust. Bare, like `s`: no modifier is
  // free to mean something else here, and a host that has no suggestion showing
  // answers `false` so the chord falls through to the browser untouched.
  { chord: "[", action: { kind: "host", name: COARSER_SUGGESTION } },
  { chord: "]", action: { kind: "host", name: FINER_SUGGESTION } },
  // `h`, the hand. Bare on `s`'s terms, and the last letter this table claims.
  // Not `activate-class`, because navigation derives from no class — see
  // `TOGGLE_HAND`, which also says why holding `Space` cannot be a row beside it.
  { chord: "h", action: { kind: "host", name: TOGGLE_HAND } },
  { chord: "v", action: { kind: "activate-class", labelClass: null } },
  // The mask brush's two letters, bare on `s`'s terms. A host without the brush
  // in hand answers `false`, so neither is swallowed elsewhere.
  { chord: "e", action: { kind: "host", name: TOGGLE_ERASER } },
  { chord: "n", action: { kind: "host", name: NEW_MASK } },
];

/**
 * The overrides a host passes while masks have the keyboard — the brush is in
 * hand or a mask is selected — so undo, redo and delete reach the mask
 * document's own history instead of the scene's. Passed to `defaultRegistry`
 * like any override, so the help sheet lists what the keys do right now.
 */
export const MASK_BINDINGS: readonly Binding[] = [
  { chord: "mod+z", action: { kind: "host", name: MASK_UNDO } },
  { chord: "mod+shift+z", action: { kind: "host", name: MASK_REDO } },
  { chord: "delete", action: { kind: "host", name: DELETE_MASK } },
];

/**
 * The overrides a host passes while an automatic proposal review has candidates
 * shown. `Space` and `Escape` stay the canvas's hand and cancel; the review
 * list answers both while it has the focus.
 */
export const PROPOSAL_REVIEW_BINDINGS: readonly Binding[] = [
  { chord: "j", action: { kind: "host", name: NEXT_PROPOSAL } },
  { chord: "k", action: { kind: "host", name: PREV_PROPOSAL } },
  { chord: "x", action: { kind: "host", name: REJECT_PROPOSAL } },
  { chord: "a", action: { kind: "host", name: ACCEPT_SELECTED_PROPOSALS } },
  { chord: "shift+a", action: { kind: "host", name: ACCEPT_SHOWN_PROPOSALS } },
];

/**
 * The overrides a host passes while the frame sits in a sequence with tracks.
 * Bare letters no default row claims, on `c`'s terms.
 */
export const TRACK_BINDINGS: readonly Binding[] = [
  { chord: "b", action: { kind: "host", name: PREV_TRACK_OBSERVATION } },
  { chord: "f", action: { kind: "host", name: NEXT_TRACK_OBSERVATION } },
  { chord: "shift+b", action: { kind: "host", name: PREV_TRACK_GAP } },
  { chord: "shift+f", action: { kind: "host", name: NEXT_TRACK_GAP } },
  { chord: "shift+m", action: { kind: "host", name: PREV_TRACK } },
  { chord: "m", action: { kind: "host", name: NEXT_TRACK } },
];

/** Passed last while an accepted propagation is the last step, so `mod+z` takes it back. */
export const ACCEPT_UNDO_BINDINGS: readonly Binding[] = [{ chord: "mod+z", action: { kind: "host", name: ACCEPT_UNDO } }];

/** Passed last while an undone acceptance can be stored again. */
export const ACCEPT_REDO_BINDINGS: readonly Binding[] = [{ chord: "mod+shift+z", action: { kind: "host", name: ACCEPT_REDO } }];

/**
 * The overrides a host passes while poses have the keyboard — the keypoints
 * tool in hand, or a pose selected under the select tool — on `MASK_BINDINGS`'
 * terms: undo, redo and delete reach the pose document's history, and the joint
 * keys are live. A host passes `enter` and `escape` only while the pose has
 * something to finish or let go of, so a polygon's close and a suggestion's
 * discard keep them otherwise.
 */
export const POSE_BINDINGS: readonly Binding[] = [
  { chord: "mod+z", action: { kind: "host", name: POSE_UNDO } },
  { chord: "mod+shift+z", action: { kind: "host", name: POSE_REDO } },
  { chord: "delete", action: { kind: "host", name: DELETE_POSE } },
  { chord: ".", action: { kind: "host", name: NEXT_JOINT } },
  { chord: ",", action: { kind: "host", name: PREV_JOINT } },
  { chord: "u", action: { kind: "host", name: SKIP_JOINT } },
  { chord: "o", action: { kind: "host", name: TOGGLE_OCCLUDED } },
  { chord: "n", action: { kind: "host", name: NEW_POSE } },
  { chord: "enter", action: { kind: "host", name: FINISH_POSE } },
  { chord: "escape", action: { kind: "host", name: POSE_ESCAPE } },
];

/**
 * The arrows, while a joint is selected: they nudge it one image pixel, ten
 * with Shift, instead of stepping frames. Passed after `POSE_BINDINGS`.
 */
export const POSE_NUDGE_BINDINGS: readonly Binding[] = [
  { chord: "arrowleft", action: { kind: "host", name: NUDGE_JOINT_LEFT } },
  { chord: "arrowright", action: { kind: "host", name: NUDGE_JOINT_RIGHT } },
  { chord: "arrowup", action: { kind: "host", name: NUDGE_JOINT_UP } },
  { chord: "arrowdown", action: { kind: "host", name: NUDGE_JOINT_DOWN } },
  { chord: "shift+arrowleft", action: { kind: "host", name: NUDGE_JOINT_LEFT_FAR } },
  { chord: "shift+arrowright", action: { kind: "host", name: NUDGE_JOINT_RIGHT_FAR } },
  { chord: "shift+arrowup", action: { kind: "host", name: NUDGE_JOINT_UP_FAR } },
  { chord: "shift+arrowdown", action: { kind: "host", name: NUDGE_JOINT_DOWN_FAR } },
];

/**
 * The arrows, while the scene selection can be translated and no joint is
 * selected: they nudge the selection one image pixel, ten with Shift, instead
 * of stepping frames. Passed before the mask and pose overrides, so a selected
 * joint keeps them.
 */
export const SELECTION_NUDGE_BINDINGS: readonly Binding[] = [
  { chord: "arrowleft", action: { kind: "host", name: NUDGE_SELECTION_LEFT } },
  { chord: "arrowright", action: { kind: "host", name: NUDGE_SELECTION_RIGHT } },
  { chord: "arrowup", action: { kind: "host", name: NUDGE_SELECTION_UP } },
  { chord: "arrowdown", action: { kind: "host", name: NUDGE_SELECTION_DOWN } },
  { chord: "shift+arrowleft", action: { kind: "host", name: NUDGE_SELECTION_LEFT_FAR } },
  { chord: "shift+arrowright", action: { kind: "host", name: NUDGE_SELECTION_RIGHT_FAR } },
  { chord: "shift+arrowup", action: { kind: "host", name: NUDGE_SELECTION_UP_FAR } },
  { chord: "shift+arrowdown", action: { kind: "host", name: NUDGE_SELECTION_DOWN_FAR } },
];

/**
 * What pressing this class's key should do, or `null` if the schema forgot it.
 *
 * A class that can only be tagged toggles; every other declared class becomes
 * active, including one declaring a geometry no annotation can carry —
 * `runAction.ts` and the palette handle that between them, and silently skipping
 * it here would renumber the digits. Exported so a hand-written override names a
 * class the same way `classHotkeys` does, rather than guessing which kind to
 * write.
 *
 * **A class accepting a tag *and* a shape arms rather than toggles**, and the
 * order of the two tests is the whole rule. Since #584 the two are no longer
 * exclusive, and folding a drawable class into `toggle-tag` would be the exact
 * bug the split kinds exist to prevent: a toggle changes no tool, so a digit
 * pressed mid-draw would silently tag the asset instead of arming the class —
 * and arming is what somebody pressing a class digit on a canvas means.
 */
export function classAction(schema: AnnotationSchema, labelClass: string): Action | null {
  // `classNamed` is this lookup at the document level; a schema is all that is
  // needed here, and taking one is what keeps a registry memoizable.
  const declared = schema.classes.find((candidate) => candidate.name === labelClass);
  if (declared === undefined) return null;
  return isTaggableClass(declared) && drawableGeometries(declared).length === 0
    ? { kind: "toggle-tag", labelClass }
    : { kind: "activate-class", labelClass };
}

/** Digit N bound to schema class N, in authored order. At most nine rows. */
export function classHotkeys(schema: AnnotationSchema): readonly Binding[] {
  return schema.classes
    .slice(0, CLASS_HOTKEY_DIGITS.length)
    .map((declared, index) => ({
      chord: CLASS_HOTKEY_DIGITS[index],
      // Never `null`: the name came out of this very schema.
      action: classAction(schema, declared.name),
    }));
}

/** The digit this class answers to, or `null` past the ninth and for a stranger. */
export function hotkeyForClass(
  schema: AnnotationSchema,
  labelClass: string,
): string | null {
  const index = schema.classes.findIndex((candidate) => candidate.name === labelClass);
  if (index < 0 || index >= CLASS_HOTKEY_DIGITS.length) return null;
  return CLASS_HOTKEY_DIGITS[index];
}

/**
 * The registry an annotator actually runs on: defaults, then the schema's class
 * hotkeys, then the host's overrides.
 *
 * One exported spelling of that fold, because there are now **two** callers who
 * must agree exactly: the adapter that resolves a keystroke, and the help sheet
 * that lists what is bound. A sheet built from its own `registryOf(...)`
 * call is a second spelling free to drift, and drifting is precisely what v1's
 * hand-written `HelpModal.tsx` did — the failure this file's docstring already
 * names when it says *the help sheet **is** the registry*.
 *
 * Order is the fold's order and is load-bearing: a host override wins over a
 * class hotkey, which wins over a default.
 */
export function defaultRegistry(
  schema: AnnotationSchema,
  overrides: readonly Binding[] = [],
): Registry {
  return registryOf([...DEFAULT_BINDINGS, ...classHotkeys(schema), ...overrides]);
}

/** Fold bindings left to right: last wins, `null` unbinds, nothing throws. */
export function registryOf(bindings: Iterable<Binding>): Registry {
  const registry = new Map<string, Action>();
  for (const binding of bindings) {
    if (binding.action === null) {
      registry.delete(binding.chord);
    } else {
      registry.set(binding.chord, binding.action);
    }
  }
  return registry;
}

/**
 * The action this keystroke means, or `null` when the annotator does not want it.
 *
 * `null` is also what an adapter branches on: it forwards the key to the browser
 * untouched, and calls `preventDefault` only for a chord this map claims.
 */
export function resolve(registry: Registry, keystroke: Keystroke): Action | null {
  return registry.get(chordOf(keystroke)) ?? null;
}

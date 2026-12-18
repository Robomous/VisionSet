/**
 * What a chord means: ten kinds, as data — the `Effect`-shaped sibling.
 *
 * `effects.ts` made the argument and it transfers intact: *"With a closure, the
 * only assertion a table row can make … is worth nothing … With data the row
 * **is** the table."* Here it is the acceptance criterion verbatim — "shortcut
 * table documented and covered by dispatch tests" — and a fused
 * `handleKey(keystroke, store, host, …)` would make the smallest possible test of
 * "`mod+z` means undo" drag in a store, a schema and a fake host.
 *
 * Two arguments are stronger here than they were for effects. **Remappability
 * needs an action to be an inspectable value**: `registryOf` folding overrides,
 * and `null` unbinding a chord, are only expressible because an action is data.
 * And **the help sheet is the registry** — `?` opens a panel that has to render
 * the live map, overrides included, which is the drift v1's hand-written
 * `HelpModal.tsx` had by construction.
 *
 * ## `send` carries a narrowed union, not `InteractionEvent`
 *
 * `KeyIntent` is `Extract`ed rather than re-spelled, so a rename in `events.ts`
 * fails *here* rather than silently. Narrowed rather than carrying the whole
 * union, because a binding able to name `pointer-down` would have to invent a
 * `Point` — reopening the exact door this layer exists to close. `cancel` and
 * `commit` are **intents, not keys**: the machine decides what a cancel means in
 * each state, and this layer decides that Escape is a cancel and Enter is a
 * commit. Nothing in `interaction/` has ever heard the string `"Escape"`, and
 * nothing here has ever heard of a transition table.
 *
 * ## The `host` kind is open on purpose
 *
 * `mod+0` (zoom to 100%) and `?` (the help sheet) are v1 rows nothing in this
 * package can execute — `tolerance.ts` is the only module in `src/core/` allowed
 * to name a zoom, and the help panel is a host's.
 * They still belong in the default table, because **the registry is also the
 * list of keystrokes the annotator takes away from the browser**: an adapter
 * calls `preventDefault()` iff `resolve` answered non-null, so an unclaimed
 * `mod+0` resets the *browser's* zoom under the user.
 *
 * So the capability travels as a string and core enumerates none of them. The
 * precedent is the kernel's, exactly: `DatasetChange.operation` is a plain `str`
 * while `DatasetOperation` is the enum a *writer* picks from — a log outlives its
 * build, and narrowing the field would make an entry naming an unknown operation
 * unreadable. `RESET_ZOOM` and `TOGGLE_HELP` are that enum: the two names the
 * default table writes, and a host adding a third edits nothing here.
 *
 * ## Two kinds for one key: `activate-class` and `toggle-tag`
 *
 * A class hotkey on a `classification_tag` class toggles the tag; on any other
 * class it makes the class active. They are separate kinds, decided when the
 * bindings are built from the schema rather than when a key is pressed, and the
 * reason is not legibility. `toolFor` answers `select` for a tag class, so an
 * `activate-class` on one would emit `tool-changed` — which **every** drag row in
 * `machine.ts` answers with a cancel, `drawing-polygon` dropping every pending
 * vertex. Folding the two would mean tagging an asset mid-draw silently destroys
 * a half-finished polygon. `runAction.ts` carries the rest of that argument.
 *
 * ## A naming hazard, since this directory is about keys
 *
 * The package-wide `tsconfig.json` compiles with `lib: ["ES2022", "DOM"]`, so
 * `KeyboardEvent`, `InputEvent` and `Keyboard` are live global *type* names in
 * the test pass. Nothing here may take one — the trap `state/document.ts` avoided
 * by never naming a type `Document`, and the one `tsconfig.core.json` exists to
 * catch in shipping code.
 */

import type { InteractionEvent } from "../interaction/events";

/**
 * The two machine intents a key may raise.
 *
 * `Extract` rather than a hand-written pair: the vocabulary is `events.ts`'s and
 * this is a view of it, not a copy.
 */
export type KeyIntent = Extract<
  InteractionEvent,
  { type: "cancel" | "commit" | "take-back-point" }
>;

/**
 * Everything an action can hand back for the machine.
 *
 * The two intents above plus `tool-changed`, which no binding names — it is
 * *derived*, by `activate-class`, from whether the tool actually moved.
 */
export type SentEvent = KeyIntent | Extract<InteractionEvent, { type: "tool-changed" }>;

/** What a chord means. Ten kinds, discriminated on `kind`. */
export type Action =
  /** Raise a machine intent. Escape is a cancel; Enter is a commit. */
  | { readonly kind: "send"; readonly event: KeyIntent }
  /** Step the command log back. M4's headline feature; v1 had no undo at all. */
  | { readonly kind: "undo" }
  /** Step the command log forward. */
  | { readonly kind: "redo" }
  /** Remove the selected annotations as one history entry. */
  | { readonly kind: "delete-selection" }
  /** Pick everything the document holds. Never in the history. */
  | { readonly kind: "select-all" }
  /** Put the selection on the annotator's clipboard. A read — see `READ_ONLY_KINDS`. */
  | { readonly kind: "copy-selection" }
  /** Re-mint the clipboard onto this asset, offset and selected. One history entry. */
  | { readonly kind: "paste" }
  /** Make this the active class. `null` is select mode — v1's `v`. */
  | { readonly kind: "activate-class"; readonly labelClass: string | null }
  /** Toggle this asset's tag for a `classification_tag` class. */
  | { readonly kind: "toggle-tag"; readonly labelClass: string }
  /** Ask the host for something core cannot do. See the note above. */
  | { readonly kind: "host"; readonly name: string };

/** Every action's discriminant, read off the union. */
export type ActionKind = Action["kind"];

/**
 * The kinds that change no document, and may therefore run over one that cannot
 * be edited.
 *
 * A set rather than a chain of `!==` in the adapter, because the question is
 * *about the action* and the answer belongs beside the union it is read off.
 * `host` was always here in spirit — those are the rows core declares and does
 * not implement, help and zoom and next-asset. `copy-selection` joins them as the
 * one action that touches the store and still writes nothing:
 * copying a box out of a completed batch is how somebody carries it into a
 * correction, and refusing it would be refusing a read.
 *
 * `select-all` is deliberately **not** here. It changes no document either, and
 * whether the other non-mutating rows should run in a read-only view is a
 * question about what read-only means rather than about copy and paste — so it
 * keeps today's behaviour and is not decided in passing.
 */
export const READ_ONLY_KINDS: ReadonlySet<ActionKind> = new Set<ActionKind>([
  "host",
  "copy-selection",
]);

/** Zoom the view back to 100%. v1's `Ctrl/⌘+0`. */
export const RESET_ZOOM = "reset-zoom";

/** Show or hide the shortcut sheet. v1's `?`. */
export const TOGGLE_HELP = "toggle-help";

/**
 * Put the cursor in the host's class picker, if it has one.
 *
 * The third name core writes and the third it cannot execute — there is no field
 * in this package, and there must not be: a chrome-free engine is the whole of
 * this package's claim. It is here for the reason the other two are, which is that
 * **the registry is also the list of keystrokes the annotator takes away from
 * the browser**. An unclaimed `c` would reach whatever the page around the canvas
 * does with a bare letter.
 *
 * Not `activate-class` under another name: that kind carries a class and picks
 * one immediately, while this asks the host to *offer* the choice. A host with no
 * picker answers `false` and the chord falls through, which is what that return
 * value is for.
 */
export const FOCUS_CLASS_FIELD = "focus-class-field";

/**
 * Ask the host to store the work. v1 had no such chord.
 *
 * It is what replaces a Save *button*: the page saves on navigate and on every
 * settle already, so what a button offered was "store it now, without going
 * anywhere" — a real thing to want, and a chord is a better place for it.
 *
 * A host action rather than anything core can do, obviously: this package has no
 * HTTP and never will. But it must be *claimed* here whatever the host does with
 * it, because an unclaimed `mod+s` opens the browser's Save Page dialog over a
 * canvas somebody is drawing on — the sharpest instance of the rule that the
 * registry is the list of keystrokes taken away from the browser.
 */
export const SAVE = "save";

/**
 * Store the work and move to the next frame — the flow verb.
 *
 * The fifth name core writes and cannot execute: this package has no HTTP and no
 * idea what "the next frame" is, both of which are the host's. It is claimed here
 * for `SAVE`'s reason, that the registry is the list of keystrokes taken away
 * from the browser.
 *
 * **It has no row in `DEFAULT_BINDINGS`, and that is deliberate.** The chord is
 * `enter`, which is already `send commit` — v1's ring close, and the one close a
 * keyboard can always reach. The two never overlap, because a commit means
 * something only while a shape is being drawn, so the adapter reads `enter` as
 * *finish*: finish the shape when one is in progress, finish the frame otherwise.
 * That substitution needs the interaction state, which is the adapter's and not
 * this table's — see `AnnotatorCanvas.handleKeyDown`. Binding the chord here
 * instead would shadow the commit, because the fold is last-wins.
 */
export const SAVE_AND_NEXT = "save-and-next";

/**
 * Step to the previous or the following frame of the job — `←` and `→`.
 *
 * Host rows for `SAVE`'s reason: a frame is a host concept, and so is the save
 * that has to land before the step. A host with nowhere to step answers `false`
 * and the chord falls through. They replaced the `x` that skipped a frame: the
 * editor has no Skip any more — excluding a frame is a decision taken in the
 * job's review, where every frame is in view — and navigation became the way on.
 */
export const PREV_FRAME = "prev-frame";
export const NEXT_FRAME = "next-frame";

/**
 * The frame dock's longer moves, host rows on `PREV_FRAME`'s terms — the same
 * save-first step, answered `false` where there is nowhere to go, so the chord
 * falls through: `shift+←` / `shift+→` leap ten frames, `Home` / `End`
 * go to the first and the last.
 */
export const LEAP_BACK = "leap-back";
export const LEAP_FORWARD = "leap-forward";
export const FIRST_FRAME = "first-frame";
export const LAST_FRAME = "last-frame";

/** Open or close the frame dock's panel of the job's frames — `g`, a bare letter on `c`'s terms. */
export const TOGGLE_FRAMES = "toggle-frames";

/**
 * Go to the next frame still waiting on a person (`u`), or the next whose model
 * score is under the review threshold (`l`), on the stepper's save-first path.
 * The host decides which frames qualify; with none it says so and stays put.
 */
export const NEXT_UNSETTLED = "next-unsettled";
export const NEXT_LOW_SCORE = "next-low-score";

/**
 * Zoom about the stage's centre — `=` (and `+`, its shifted twin) in, `-` out.
 * The adapter answers them, as it answers `RESET_ZOOM`: the zoom is its own.
 */
export const ZOOM_IN = "zoom-in";
export const ZOOM_OUT = "zoom-out";

/**
 * Open the job's review — `r`, a bare letter on `c`'s and `v`'s terms. Where the
 * frames still waiting on a decision are settled and the job is finished.
 */
export const OPEN_REVIEW = "open-review";

/**
 * Open or close the frame's tags — `t`. A tag has no canvas gesture, so its
 * control is a host surface; this is the key that reaches it.
 */
export const TOGGLE_TAGS = "toggle-tags";

/**
 * Open or close the frame's information card — `i`: which frame this is, its
 * hash, its labels and its picture's facts, and the contract it is judged by.
 */
export const TOGGLE_INFO = "toggle-info";

/**
 * Arm or disarm the suggest tool — `s`, a bare letter on `c`'s, `v`'s and `x`'s
 * terms.
 *
 * A host row, and it could be nothing else: a suggestion comes from a model
 * behind an HTTP route, and this package has no HTTP and never will. What core
 * owns is the *shape* of the session — `interaction/suggestion.ts` — the same
 * split `SAVE` has, where the meaning is here and the request is the host's.
 *
 * It takes an ordinary row in `DEFAULT_BINDINGS` because `s` is unclaimed;
 * `mod+s` is `SAVE` and the two are different chords. Claimed even on a host that
 * offers no suggestions, for the reason every host row is: the registry is the
 * list of keystrokes the annotator takes away from the browser, and a host that
 * cannot serve it answers `false` and the chord falls through.
 */
export const TOGGLE_SUGGEST = "toggle-suggest";

/**
 * Turn the pending suggestion into an annotation — `enter`.
 *
 * `SAVE_AND_NEXT`'s sibling and its neighbour in the same substitution.
 * `enter` already means *finish*, and this is the third thing it can finish:
 * a shape being drawn (the commit row), a suggestion being previewed (this),
 * or the frame (`SAVE_AND_NEXT`). All three are decided from state the adapter
 * holds and this table does not, so all three are read off `enter` in
 * `AnnotatorCanvas.handleKeyDown` rather than bound here — a second `enter` row
 * would shadow the commit, because the fold is last-wins.
 *
 * A host row rather than an `add` effect, because the annotation an accepted
 * suggestion becomes carries a `model_ref` and a `confidence` that arrived over
 * a wire. `acceptedAnnotation` builds it; the host is what holds the answer.
 */
export const ACCEPT_SUGGESTION = "accept-suggestion";

/**
 * Throw the pending suggestion away — `escape`, the preview's undo.
 *
 * The same substitution as `ACCEPT_SUGGESTION`, on the other chord, and it is
 * **first**: a preview is the most recent thing a person put on screen, so an
 * Escape while one is showing is about that and not about the selection. With
 * nothing pending the chord falls through to `send cancel` untouched, so every
 * cancel rule in `machine.ts` still reads exactly as it did.
 *
 * It is the preview's undo rather than the command log's for the structural
 * reason `suggestion.ts` gives: nothing about a pending suggestion is in the
 * document, so there is nothing for `mod+z` to step back to.
 */
export const DISCARD_SUGGESTION = "discard-suggestion";

/**
 * Move the suggestion's tolerance one stop — `[` coarser (doubles it), `]` finer (halves it).
 *
 * Ordinary rows rather than a substitution, because unlike `enter` and `escape`
 * these two chords mean nothing else: there is no drawing gesture and no
 * selection rule they would shadow, so the table can carry them and the registry
 * can list them as chips.
 *
 * Host rows for `TOGGLE_SUGGEST`'s reason with one addition of its own. The
 * *arithmetic* is core's — `geometry/simplify.ts`, held to the kernel's answers
 * by a golden fixture — but which tolerance the session holds is part of a
 * session the host holds, and the host is also what decides whether the control
 * is offered at all: the server declares whether the tolerance applies to the
 * kind of shape this class holds, and a bracket pressed on a box class answers
 * `false` and falls through.
 *
 * Two rows and not one signed row, because a chord is bound to an action name
 * and `[` and `]` are two chords. It is also what lets a host offer one and
 * refuse the other at either end of the vocabulary.
 */
export const COARSER_SUGGESTION = "coarser-suggestion";

/** The other bracket. See {@link COARSER_SUGGESTION}. */
export const FINER_SUGGESTION = "finer-suggestion";

/**
 * Turn the hand on or off — `h`, the persistent pan tool.
 *
 * A host row, and for `TOGGLE_SUGGEST`'s reason: it is a *mode over the top* of
 * whatever tool the active class derives, not a fifth `Tool`. `tool.ts` derives
 * and stores nothing, so a hand there would be a stored mode wearing a derived
 * one's name with nowhere to be derived from.
 *
 * The mode exists because a pan had exactly one spelling — a middle- or
 * secondary-button drag — and a trackpad, a tablet and a pen have no second
 * button to offer. It reaches every pointer a device has.
 *
 * Its *transient* twin, holding `Space`, is deliberately **not** a row here.
 * A registry entry is resolved from a keystroke and a keystroke is a press;
 * a held key is a press and a release, and `keys.ts` has no shape for the
 * second. So `Space` is an adapter substitution, the class `ACCEPT_SUGGESTION`
 * and `DISCARD_SUGGESTION` already belong to — and the same rule applies for
 * the same reason: the layer that can see the extra state is the one that
 * decides.
 */
export const TOGGLE_HAND = "toggle-hand";

/**
 * The mask brush's host rows. The brush's mode, size and selected mask are the
 * host's, like the suggest session, so the host answers these and answers
 * `false` (the chord falls through) where the brush is not in hand.
 *
 * - `TOGGLE_ERASER`, `e`: switch the brush between adding and erasing.
 * - `NEW_MASK`, `n`: let go of the selected mask, so the next stroke starts a new one.
 * - `MASK_UNDO`, `MASK_REDO`, `DELETE_MASK`: the mask document keeps a history
 *   of its own, so while masks have the keyboard a host binds `mod+z`,
 *   `mod+shift+z` and `delete` to these (`MASK_BINDINGS`) rather than to the
 *   scene's undo, redo and delete.
 *
 * The brackets keep their rows (`COARSER_SUGGESTION`, `FINER_SUGGESTION`): a
 * host with the brush in hand and no suggestion showing steps the brush size on them.
 */
export const TOGGLE_ERASER = "toggle-eraser";
export const NEW_MASK = "new-mask";
export const MASK_UNDO = "mask-undo";
export const MASK_REDO = "mask-redo";
export const DELETE_MASK = "delete-mask";

/**
 * The pose tool's host rows. The joint being placed, the selected joint and the
 * pose document's history are the host's, so a host binds these
 * (`POSE_BINDINGS`) only while poses have the keyboard — the keypoints tool in
 * hand or a pose selected — and answers `false` where they do not apply.
 *
 * - `POSE_UNDO`, `POSE_REDO`, `DELETE_POSE`: the pose document's own history.
 * - `NEXT_JOINT`, `PREV_JOINT`, `.` and `,`: the named next or previous joint, in the skeleton's order.
 * - `SKIP_JOINT`, `u`: while placing, leave the joint unlabeled and go on; otherwise mark the selected joint unlabeled.
 * - `TOGGLE_OCCLUDED`, `o`: switch the selected joint between visible and occluded.
 * - `NEW_POSE`, `n`: stop placing, so the next press starts another person.
 * - `FINISH_POSE`, `enter`, and `POSE_ESCAPE`, `escape`: stop placing; Escape also lets go of the selection.
 * - `NUDGE_JOINT_*`, the arrows (ten pixels with Shift): move the selected joint (`POSE_NUDGE_BINDINGS`).
 */
export const POSE_UNDO = "pose-undo";
export const POSE_REDO = "pose-redo";
export const DELETE_POSE = "delete-pose";
export const NEXT_JOINT = "next-joint";
export const PREV_JOINT = "prev-joint";
export const SKIP_JOINT = "skip-joint";
export const TOGGLE_OCCLUDED = "toggle-occluded";
export const NEW_POSE = "new-pose";
export const FINISH_POSE = "finish-pose";
export const POSE_ESCAPE = "pose-escape";
export const NUDGE_JOINT_LEFT = "nudge-joint-left";
export const NUDGE_JOINT_RIGHT = "nudge-joint-right";
export const NUDGE_JOINT_UP = "nudge-joint-up";
export const NUDGE_JOINT_DOWN = "nudge-joint-down";
export const NUDGE_JOINT_LEFT_FAR = "nudge-joint-left-far";
export const NUDGE_JOINT_RIGHT_FAR = "nudge-joint-right-far";
export const NUDGE_JOINT_UP_FAR = "nudge-joint-up-far";
export const NUDGE_JOINT_DOWN_FAR = "nudge-joint-down-far";

/**
 * The arrows, while the scene selection can be translated: move every selected
 * shape one image pixel, ten with Shift, as one undo step per press
 * (`SELECTION_NUDGE_BINDINGS`). A host binds them only while that holds, so the
 * arrows step frames otherwise.
 */
export const NUDGE_SELECTION_LEFT = "nudge-selection-left";
export const NUDGE_SELECTION_RIGHT = "nudge-selection-right";
export const NUDGE_SELECTION_UP = "nudge-selection-up";
export const NUDGE_SELECTION_DOWN = "nudge-selection-down";
export const NUDGE_SELECTION_LEFT_FAR = "nudge-selection-left-far";
export const NUDGE_SELECTION_RIGHT_FAR = "nudge-selection-right-far";
export const NUDGE_SELECTION_UP_FAR = "nudge-selection-up-far";
export const NUDGE_SELECTION_DOWN_FAR = "nudge-selection-down-far";

/**
 * An automatic proposal review's keys (`PROPOSAL_REVIEW_BINDINGS`), bound by a
 * host only while proposals are shown: move the focus, reject the focused one,
 * accept the selected ones or every one shown.
 */
export const NEXT_PROPOSAL = "next-proposal";
export const PREV_PROPOSAL = "prev-proposal";
export const REJECT_PROPOSAL = "reject-proposal";
export const ACCEPT_SELECTED_PROPOSALS = "accept-selected-proposals";
export const ACCEPT_SHOWN_PROPOSALS = "accept-shown-proposals";

/**
 * Moves along the tracks of the frame's sequence (`TRACK_BINDINGS`), bound by a
 * host only while the frame sits in one: the followed track's previous or next
 * observation (`b` / `f`), its previous or next gap (`shift+b` / `shift+f`), and
 * the previous or next track (`shift+m` / `m`). Each leaves the frame on the
 * host's save-first path, and answers `false` where there is nowhere to go.
 */
export const PREV_TRACK_OBSERVATION = "prev-track-observation";
export const NEXT_TRACK_OBSERVATION = "next-track-observation";
export const PREV_TRACK_GAP = "prev-track-gap";
export const NEXT_TRACK_GAP = "next-track-gap";
export const PREV_TRACK = "prev-track";
export const NEXT_TRACK = "next-track";

/**
 * Accepting a propagation stores labels on several frames at once, outside the
 * frame's own history, so the host keeps it as a step of its own. A host binds
 * `mod+z` to `ACCEPT_UNDO` (`ACCEPT_UNDO_BINDINGS`) only while that acceptance
 * is the last step taken, and `mod+shift+z` to `ACCEPT_REDO`
 * (`ACCEPT_REDO_BINDINGS`) only while an undone one can be stored again; any
 * other time the keys keep the frame's undo and redo.
 */
export const ACCEPT_UNDO = "accept-undo";
export const ACCEPT_REDO = "accept-redo";

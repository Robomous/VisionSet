/**
 * The React adapter: the first renderer over the headless engine, and the file
 * that discharges the seven obligations `core/input/index.ts` wrote down.
 *
 * Everything decidable lives elsewhere — the transform in `adapters/viewport.ts`,
 * the keyboard predicates in `keyboard.ts`, the draw list in `paint.ts`, the
 * behaviour itself in `src/core/`. What is left here is wiring: refs, handlers,
 * and the three effects a browser makes necessary. That thinness is what a
 * headless engine buys; v1's equivalent was 1413 lines.
 *
 * ## The stage, and where the frame conversion happens
 *
 * ```
 * root      tabIndex=0, onKeyDown           the focus root — never a global listener
 *   pane    overflow hidden, THE INPUT      what getBoundingClientRect is read from
 *     content   translate(pan) scale(zoom)  the only transform
 *       img     asset.width × asset.height  the pixels
 *       svg     viewBox 0 0 w h             SVG user units ARE asset pixels
 *       tags    HTML, inert, aria-hidden    each shape's chip (`ShapeTags`), hit-tested by the pane
 * ```
 *
 * A pointer position is made relative to **`pane`**, not to `content` and not to
 * the `<svg>`: the pane's rect does not move when the content is zoomed or
 * panned, so the inverse has one moving part. It then goes through
 * `screenToImage` and `pointerPoint`, in that order, which is the single door a
 * coordinate enters the engine by.
 *
 * ## The pane is the input surface, and the `<svg>` is only the picture
 *
 * The pointer handlers used to sit on the `<svg>`, which is laid out at
 * `asset.width × asset.height` — so the `<svg>` *was* the image rectangle and the
 * hit-testable region was exactly the asset. Everything around the picture was
 * dead: a grip on the boundary could not be grabbed, a shape could not be selected
 * by the part of it that overhangs, and a press on the surround did not clear the
 * selection the way a press on empty canvas does.
 *
 * That was never a geometry problem — `screenToImage` has no clamp and
 * `resolveTarget` works at negative coordinates — and the conversion above already
 * read the **pane's** rect, so moving the handlers up one element changed no
 * arithmetic at all.
 *
 * **The focus rule survives, and is strengthened rather than traded away.** The
 * bug it guards is an SVG shape being a press's hit target and then being detached
 * by that same press, leaving the browser's focus fixup with nothing to resolve.
 * The invariant is *one input surface, and shapes are never it*. The pane is a
 * `<div>` that no commit detaches, so it is a strictly safer host for that rule
 * than the `<svg>` was. Everything between the pane and the pixels is
 * `pointer-events: none`, which makes "the pane is the only hit target" a fact
 * `elementFromPoint` can be asked rather than a claim in a comment.
 *
 * **Which of those declarations is load-bearing was measured, not reasoned about,
 * and the answer is not the obvious one.** `pointer-events` is an *inherited* CSS
 * property, so the topmost inert element under the pane decides for everything
 * below it — and that is the **transform wrapper**, not the `<svg>` and not the
 * layers. Against `e2e/surround.spec.ts`:
 *
 * - remove the wrapper's `none` → the scenario fails, whatever the `<svg>` says;
 * - remove the `<svg>`'s `none` alone → **nothing changes**, it inherits;
 * - remove `AnnotationLayer`'s `pointerEvents="none"` → nothing changes either,
 *   although that same removal reproduced the focus bug back when the `<svg>`
 *   was the input surface. That finding has not been falsified; its precondition
 *   is gone.
 *
 * The redundant declarations stay: they cost nothing, and each is what would still
 * hold if the one above it were removed. What they are *not* is the thing standing
 * between a shape and a press today, and saying otherwise would be a comment that
 * outlives the code it describes.
 *
 * The `<svg>`'s geometry is deliberately unchanged: `e2e/_frame.ts` reads its
 * `boundingBox()` as *the asset rect on screen*, which folds in the zoom, the pan,
 * the pane rect and the body margin in one measurement. Every scenario in the
 * annotator suite converts coordinates through it.
 *
 * ## The seven obligations, and where each one is
 *
 * 1. `onKeyDown` on the root, no `document.addEventListener` — `handleKeyDown`.
 * 2. `tabIndex={0}` + `aria-keyshortcuts`, and the focus-on-press that closes the
 *    nothing-is-focused-on-load gap — `handlePointerDown`'s first act.
 * 3. The text-entry guard with **Escape surviving it** — `handleKeyDown`.
 * 4. `preventDefault()` iff `resolve` answered non-null — `handleKeyDown`.
 * 5. IME filtering — `isComposing`, first line of `handleKeyDown`.
 * 6. `code`-for-digits — `digitFromCode`, in `handleKeyDown`.
 * 7. `pointerButton` with a `null` early return everywhere, `pointerPoint` after
 *    the transform, `setPointerCapture`, and the browser's own `dblclick`
 *    forwarded — the four pointer handlers.
 *
 * ## One input model, and where each half of it lives
 *
 * A pan had exactly one spelling — a middle- or secondary-button drag — and a
 * trackpad, a pen and a finger have no second button, so on a laptop there was no
 * gesture that moved the picture. Four things fixed that, and only the first is a
 * change to something that already worked:
 *
 * 1. **The wheel branches on `ctrlKey || metaKey`, then on the device**: held, it
 *    zooms about the cursor, because that flag is how a browser reports a
 *    trackpad pinch *and* how a mouse asks to zoom. Bare, a trackpad scroll pans
 *    both axes and a mouse notch zooms — `isMouseWheel` is the test, and it
 *    answers "trackpad" whenever it is unsure.
 * 2. **`Space` held** is the hand while it is down — a substitution rather than a
 *    registry row, because a keystroke is a press and this needs a release.
 * 3. **`panTool`** is the persistent hand, the host's to own for `suggestion`'s
 *    reason.
 * 4. **Two touch pointers** are a gesture whatever tool is armed, tracked in
 *    `touchesNow` because both fingers report `button: 0` and nothing else tells
 *    the second press from a fresh first one.
 *
 * All four are wiring. The arithmetic — `normalizedWheel`, `wheelZoomFactor`,
 * `isMouseWheel`, `pinchBetween`, and the `zoomAbout`/`panBy` that were already
 * there — is in `adapters/viewport.ts`, where it is unit-tested without a
 * browser.
 *
 * ## Capture is taken after the dispatch, never before
 *
 * `state.ts` records that v1 carried a `captured` boolean because acquiring
 * pointer capture on pointer-down suppresses the native `dblclick`, and that it
 * paid for the workaround with a 350 ms `Date.now()` window. Both notes hold only
 * if capture is *conditional*, so this dispatches first, reads the state the
 * machine returned, and captures only when that state is a drag — never in
 * `drawing-polygon`, where a press is a discrete click and the next one may be
 * half of a double-click. v1's deferral, ported as a rule rather than as a flag.
 *
 * ## Two refs, and each earns itself
 *
 * `interactionNow` and `viewNow` shadow state that handlers read. React batches,
 * so two pointer events arriving in one frame would both read the same stale
 * value out of a render closure — the second `pointer-move` of a drag would
 * compute from the state the first one replaced. The `useState` copies exist only
 * to re-render; the refs are the truth, and every write goes through
 * `applyViewport`/`dispatch` so the two cannot drift.
 *
 * ## Manual memoization is required here
 *
 * React Compiler is installed nowhere in this repository, and the annotator ships
 * as `tsc` output that a compiler pass in the consuming app could never reach.
 * `AnnotationLayer`'s `memo` is what makes acceptance criterion 2 true; it is not
 * decoration and must not be "modernised" away.
 */

import {
  useCallback,
  useEffect,
  useImperativeHandle,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import type {
  JSX,
  RefObject,
  KeyboardEvent as ReactKeyboardEvent,
  MouseEvent as ReactMouseEvent,
  PointerEvent as ReactPointerEvent,
} from "react";

import { topmostAnnotationAt } from "../../core/geometry/hitTest";
import { withinBounds } from "../../core/geometry/primitives";
import { assetTolerances } from "../../core/geometry/tolerance";
import type { Projected3DLabel } from "../../core/geometry/projection";
import type { KeypointLabel } from "../../core/geometry/keypoints";
import { affordanceAt, viewerAffordanceAt } from "../../core/interaction/affordance";
import { transition } from "../../core/interaction/machine";
import { runEffects } from "../../core/interaction/runEffects";
import { IDLE } from "../../core/interaction/state";
import { isToggleModifier } from "../../core/interaction/events";
import type { InteractionEvent, Modifiers } from "../../core/interaction/events";
import type { InteractionState, InteractionStateType } from "../../core/interaction/state";
import { NO_TARGET, resolveTarget } from "../../core/interaction/target";
import { toolFor } from "../../core/interaction/tool";
import type { Tool } from "../../core/interaction/tool";
import {
  ACCEPT_SUGGESTION,
  DISCARD_SUGGESTION,
  READ_ONLY_KINDS,
  RESET_ZOOM,
  SAVE_AND_NEXT,
  ZOOM_IN,
  ZOOM_OUT,
  defaultRegistry,
  keystrokeOf,
  modifiersOf,
  pointerButton,
  pointerPoint,
  resolve,
  runAction,
} from "../../core/input";
import type { Action, Binding, InputHost } from "../../core/input";
import { choiceAt, hasPending, isDetection, isProposed } from "../../core/interaction/suggestion";
import { smartPick, type RoutedPress } from "./smartPick";
import type { Polarity, SuggestionState } from "../../core/interaction/suggestion";
import { candidateAt, type ProposalReviewState } from "../../core/interaction/proposalReview";
import { createClipboard } from "../../core/interaction/clipboard";
import type { Clipboard } from "../../core/interaction/clipboard";
import type { IdFactory } from "../../core/ids";
import { annotationsInDrawOrder } from "../../core/state/document";
import type { AnnotationDocument } from "../../core/state/document";
import { clearSelection, selectAlso, selectOnly, toggleSelection } from "../../core/state/selection";
import type { Selection } from "../../core/state/selection";
import type { AnnotatorStore } from "../../core/state/store";
import type { Point } from "../../core/types";
import { beginMaskBrush, type MaskBrushStroke } from "../../core/mask/maskBrush";
import type { MaskDocument } from "../../core/mask/maskDocument";
import type { MaskEditRefused } from "../../core/mask/maskEdit";
import { MaskCache, topmostMaskAt } from "../../core/mask/maskHit";
import type { MaskEditingMode } from "../../core/mask/maskPolicy";
import type { PaintMode } from "../../core/mask/paint";
import type { PoseDocument } from "../../core/pose/poseDocument";
import { moveJointCommand } from "../../core/pose/poseEdit";
import { topmostJointAt } from "../../core/pose/poseHit";
import { randomUuid } from "../ids";
import {
  IDENTITY_VIEWPORT,
  bareWheelZooms,
  detentZoomFactor,
  fitToViewport,
  imageRenderingAt,
  isPreciseDevice,
  normalizedWheel,
  panBy,
  pinchBetween,
  screenToImage,
  wheelZoomFactor,
  zoomAbout,
  ZOOM_STEP,
} from "../viewport";
import type { Viewport } from "../viewport";
import { AnnotationLayer } from "./AnnotationLayer";
import { Overlay3DLayer } from "./Overlay3DLayer";
import { DepthLayer, type DepthLayerInput } from "./DepthLayer";
import { KeypointLayer } from "./KeypointLayer";
import { createDecodedAssetImage, type DecodedAssetImage } from "./decodedAssetImage";
import { useAnnotatorSnapshot } from "./hooks";
import { digitFromCode, isComposing, isTextEntry } from "./keyboard";
import { classColor, editedId, paintAnnotation, paintHighlightedVertex, paintPreviews, paintProposals, paintSuggestions } from "./paint";
import type { PaintedProposal, PaintedSuggestion, PreviewShape } from "./paint";
import { stageScreenSizes } from "./Shapes";
import { ShapeTags } from "./ShapeTags";
import { chipAt, tagPlan, type TagFacts } from "./tagFacts";
import { layoutZoom } from "./tagLayout";
import { keypointsWithoutHidden, withoutHidden } from "./visibility";
import { TransientLayer } from "./TransientLayer";
import { MaskBrushCursor, MaskLayer, type MaskLayerHandle } from "./MaskLayer";
import { PoseLayer } from "./PoseLayer";

/** The states a press must hold the pointer for. `drawing-polygon` is not one. */
const DRAG_STATES: ReadonlySet<InteractionStateType> = new Set([
  "pressing-empty",
  "drawing-bbox",
  "drawing-obb",
  "moving",
  "resizing",
  "rotating",
  "moving-vertex",
]);

/** Breathing room around a fitted asset, in screen pixels. */
const FIT_PADDING_PX = 16;

/**
 * The pointer types that can put a second contact on the glass.
 *
 * A pen reports pressure and tilt and is still one pointer; a mouse is one
 * pointer with buttons. Only touch can be two at once, which is what makes a
 * pinch a touch-only shape here.
 */
const MULTI_TOUCH = "touch";

/** Where a context-menu request was made, in client (viewport) pixels. */
export interface MenuPoint {
  readonly clientX: number;
  readonly clientY: number;
}

/** The brush the host has in hand. */
export interface MaskBrushSettings {
  readonly mode: PaintMode;
  /** In image pixels. */
  readonly diameter: number;
  readonly ownership: MaskEditingMode;
}

/**
 * The image's raster masks: a document of their own, beside the scene's.
 *
 * The host holds the document, the selection, the brush and the opacity; the
 * canvas draws the masks, picks one under a press in select mode (after the
 * scene's shapes, which are on top), and routes the presses of the `mask` tool
 * to `beginMaskBrush`. A stroke reports through `onGestureChange` like any
 * drag, and lands as one command on `store`.
 */
export interface MaskCanvasLayer {
  readonly store: AnnotatorStore<MaskDocument>;
  readonly selectedId: string | null;
  readonly onSelect: (id: string | null) => void;
  readonly hiddenIds?: ReadonlySet<string>;
  /** The fill opacity of an unselected mask, in `[0, 1]`. */
  readonly opacity: number;
  /** The brush, or `null` where it cannot paint here — the host says why. */
  readonly brush: MaskBrushSettings | null;
  /** A press or a commit the mask rules refused; nothing was changed. */
  readonly onRefused?: (refusal: Pick<MaskEditRefused, "reason" | "message">) => void;
  /** A stroke landed and changed these masks; `created` when it made the first of them. */
  readonly onPainted?: (changed: readonly string[], created: boolean) => void;
}

/** A pose, or one joint of it, as the host selects it. */
export interface PoseSelection {
  readonly id: string;
  /** The joint's slot in the class's skeleton, or `null` for the person as a whole. */
  readonly slot: number | null;
}

/**
 * The image's poses: a document of their own, beside the scene's.
 *
 * The host holds the document, the selection and what the keypoints tool
 * places next; the canvas draws the poses above the scene, picks the joint
 * under a press (before the scene's shapes, except a selected shape's handles),
 * drags it as one undo step on `store`, and hands a press of the keypoints tool
 * that lands on no joint to `onPlace`.
 */
export interface PoseCanvasLayer {
  readonly store: AnnotatorStore<PoseDocument>;
  readonly selected: PoseSelection | null;
  readonly onSelect: (selected: PoseSelection | null) => void;
  readonly hiddenIds?: ReadonlySet<string>;
  /** The keypoints tool's press on no joint, inside the image; `null` where it cannot place — the host says why. */
  readonly onPlace: ((at: Point) => void) | null;
  /** What the next press of the keypoints tool places, shown beside the pointer, or `null`. */
  readonly placingName?: string | null;
  /**
   * A pose has joints placed and the keypoints tool's next press continues it.
   * Absent or `false` is a fresh start, where a press on a visible scene
   * annotation picks it instead of starting a pose.
   */
  readonly placing?: boolean;
  /** A drag the pose rules refused; nothing was changed. */
  readonly onRefused?: (message: string) => void;
}

export interface AnnotatorCanvasProps {
  /**
   * The engine. Built by the host — `useAnnotatorStore` is the one-liner — so
   * that a palette, an undo button and a tag panel can read the same state the
   * canvas draws without being rendered inside it.
   *
   * The asset descriptor and the schema are **not** props: an `AnnotationDocument`
   * already carries both, and a second copy is a second spelling free to drift.
   */
  readonly store: AnnotatorStore;
  /**
   * Where the picture is. A URL, a blob URL or a `data:` URI — the adapter never
   * fetches anything, which is the "no HTTP" half of the embeddable contract.
   *
   * The image is laid out at the **descriptor's** width and height, never at its
   * own `naturalWidth`. That is `get_asset_image`'s finding one layer out: the
   * descriptor is the frame the coordinates live in, and a picture whose natural
   * size disagrees is a preview. Handing one in produces annotations that are
   * individually plausible and uniformly wrong.
   */
  readonly imageSrc: string;
  /**
   * The existing rendered image once its exact source has decoded.
   *
   * The source is generation-scoped: after `imageSrc` changes on a live
   * instance, or after this component unmounts, a previously delivered source
   * refuses pixel reads rather than reading the replacement through React's
   * reused image node or a detached one.
   *
   * Every host today switches assets by unmounting this component rather than
   * changing `imageSrc` in place — see the comment beside the `onLoad` handler
   * for the one race that leaves open on a live-instance switch this contract
   * has never had to close.
   */
  readonly onImageReady?: (source: DecodedAssetImage) => void;
  /** The class a drawing gesture will carry. `null` is select mode. */
  readonly activeClass: string | null;
  /**
   * Which of the active class's geometries to draw, when it accepts several.
   *
   * Optional, unlike `InputHost.activeTool` which it feeds, and the asymmetry is
   * deliberate: omitting it is a host saying *no preference*, which resolves to
   * the class's first geometry and is exactly the behaviour before a class could
   * accept more than one. A host with no tool strip has nothing to say here, and
   * making it write `activeTool={null}` would be ceremony rather than a decision.
   */
  readonly activeTool?: Tool | null;
  /** Core reads the active class back and never stores it — `InputHost`'s rule. */
  readonly onActivateClass: (labelClass: string | null) => void;
  /** The committed document, after every change. Not called on mount. */
  readonly onAnnotationsChange?: (document: AnnotationDocument) => void;
  readonly onSelectionChange?: (selection: Selection) => void;
  /**
   * The stage's transform, whenever it moves — and **on mount**, unlike the two
   * above.
   *
   * The mount call is the difference that matters. A viewport is not the host's
   * state to seed: the fit is computed in a `useLayoutEffect` against a pane rect
   * only this component can measure, so a host rendering a zoom readout has no
   * honest initial value to show and would have to invent `1` — which is the one
   * number the fit is guaranteed *not* to be. A document, by contrast, is handed
   * in, so `onAnnotationsChange` staying quiet on mount is right for the same
   * reason this one must not be.
   *
   * Read-only. Zoom **controls** — a `−`/`+` pair driving the stage from outside —
   * need an imperative handle, and they belong to a host with a top bar to put
   * them in. Until then the host reports the zoom and the user changes it with the wheel,
   * a pinch, or `mod+0`.
   *
   * A mount announces `IDENTITY_VIEWPORT` and then the fit, in that order and
   * inside the same commit — the fit runs in a layout effect, so no paint happens
   * between them and a readout never shows the 100% that was never true.
   */
  readonly onViewChange?: (view: Viewport) => void;
  /**
   * Annotations to leave out — of the drawing **and** of the hit test.
   *
   * A view decision, never a document one: the core document has no `hidden` flag
   * and must not grow one, because hiding is per viewer and per session and a field
   * would travel to the API and change a release hash. `visibility.ts` argues it in
   * full, including why a shape you cannot see must not swallow a press.
   *
   * **Hold this in state; never build it inline.** A freshly allocated `Set` on
   * every render defeats `AnnotationLayer`'s `memo` before it is consulted — the
   * same trap `skipId` avoids by being a string, and the difference is a drag that
   * costs the committed layer three DOM writes instead of six hundred.
   */
  readonly hiddenIds?: ReadonlySet<string>;
  /**
   * 3D labels already projected into this asset's pixels (`projectLabels3D`),
   * drawn read-only beneath the annotations and outside the document — never hit
   * tested, selected, undone or saved. Memoize it; an inline array defeats the
   * layer's `memo`.
   */
  readonly overlay3d?: readonly Projected3DLabel[];
  /**
   * The asset's depth map, drawn read-only over the picture and under every
   * label, outside the document. Memoize it; a new object repaints the layer.
   */
  readonly depth?: DepthLayerInput | null;
  /**
   * The pointer's place in asset pixels while it is over the stage, `null` once
   * it leaves or a pan takes it. A report for a host readout; keep it stable.
   */
  readonly onHoverChange?: (point: Point | null) => void;
  /**
   * Keypoints annotations (`keypointLabels`), drawn read-only beneath the
   * annotations and outside the document, like `overlay3d`. One whose id is in
   * `hiddenIds` is not drawn. Memoize it.
   */
  readonly keypoints?: readonly KeypointLabel[];
  /**
   * Anything core cannot do and this adapter does not own — a help sheet, a
   * "next asset". `reset-zoom` never arrives: the zoom is the adapter's.
   */
  readonly onHostAction?: (name: string) => boolean;
  /**
   * Whether a class hotkey may turn a tag on — `InputHost.admitTag`. Omitted,
   * every tag is admitted. A refusal changes nothing; saying why is the host's.
   */
  readonly admitTag?: (labelClass: string) => boolean;
  /**
   * A context-menu request that landed on a shape: which shape, and where the
   * pointer was, in client pixels, so the host can open its menu there.
   *
   * A **report, not an action.** What a right-click on an annotation should open
   * is entirely the host's business — this component owns no menus and no chrome
   * — but *which* annotation is under a client position is not something a host
   * can answer without re-deriving the transform and the hit test that already
   * live here. So the adapter answers the question it is uniquely able to answer
   * and hands over an id — with the press's client point, which only this
   * component's event still carries.
   *
   * It rides the browser's own `contextmenu` rather than a secondary
   * `pointer-down`, and that is deliberate on both sides. A secondary press is a
   * pan, and consuming it here would take the gesture away from the two
   * interaction-table rows that still have no browser spelling;
   * `contextmenu` arrives after the press has already started its pan, so a
   * click-with-no-travel pans by zero and nothing about the existing grammar
   * moves.
   *
   * Hidden annotations do not answer, for `visibility.ts`'s reason: a shape you
   * cannot see must not swallow a press, and a menu is a press.
   *
   * **`readOnly` does not gate this.** The rule this component enforces is that
   * input may not change the document, and reporting a hit changes nothing; a
   * host that offers writes on the back of it enforces its own mode, once, where
   * the person can see it.
   */
  readonly onAnnotationMenu?: (annotationId: string, at: MenuPoint) => void;
  /** Folded after the defaults and the class hotkeys, so a row here wins. */
  readonly bindings?: readonly Binding[];
  /**
   * Where `mod+c` puts things and where `mod+v` takes them from.
   *
   * Optional, and the default is the interesting half: with none supplied this
   * component makes its own, so duplicating a shape inside one asset works with
   * no host wiring at all. What a host buys by passing one is **survival** — a
   * store is per asset (`ui-core` remounts the workspace with `key={asset.id}`,
   * so `mod+z` cannot walk into the previous frame), and so is a clipboard held
   * in here. Copy on frame 12 and paste on frame 13 needs an object that outlives
   * both, which only a host can own.
   *
   * `useState`'s lazy initializer, never `useMemo`: React may drop a memo and
   * rebuild it, and that would quietly empty the clipboard — the same reasoning
   * `useAnnotatorStore` gives for the undo history.
   */
  readonly clipboard?: Clipboard;
  readonly mint?: IdFactory;
  readonly className?: string;
  /**
   * Zoom controls and the keyboard, for a host that has somewhere to put them.
   *
   * Driving the stage from outside needs an imperative handle, and this is it —
   * deliberately **methods and no state**:
   * `onViewChange` already reports where the stage is, and a controlled `zoom`
   * prop would make the wheel a round trip through the host on every notch.
   *
   * `fit` is exactly what `mod+0` does, which is why the chord stays intercepted
   * rather than forwarded: there is one implementation and the button and the key
   * both reach it.
   */
  readonly viewRef?: RefObject<AnnotatorView | null>;
  /**
   * A band along the stage's bottom edge, in screen pixels, that a fit keeps
   * clear: a host floating chrome there (the annotator's frame dock) has the
   * fitted picture end above it rather than under it. Panning and zooming may
   * still carry the picture beneath it. `0`, the default, fits the whole pane.
   */
  readonly fitReserveBottom?: number;
  /**
   * Look, do not touch: the document is displayed and cannot be changed.
   *
   * **Why the engine owns this and not the host.** A host can hide a toolbar and
   * grey out a Save, and the canvas will still draw a box on the first drag —
   * the whole point of the adapter is that pointer input goes straight into the
   * machine. So "read-only" spelled anywhere but here is a suggestion, and the
   * one thing it must be is a guarantee: an editor opened over work that cannot
   * be written is how a person loses an afternoon's boxes to a 409.
   *
   * Two entry points, and exactly two, because there are exactly two ways a
   * document changes from inside this component:
   *
   * - a **primary** press does nothing at all. Not "selects but does not drag":
   *   a press on a shape body *is* the start of a move, and a rule with a
   *   carve-out is a rule with a hole in it. Selection is still reachable from a
   *   host's object list, which cannot start a drag.
   * - a keystroke runs only if it resolves to one of `READ_ONLY_KINDS`. Those
   *   are the **host** rows core declares and does not implement — help, zoom,
   *   next asset — plus `copy-selection`, which reads the document and writes
   *   nothing: carrying a box out of a closed batch and into a correction is the
   *   one thing a viewer legitimately does with a selection. Everything else,
   *   including undo and paste, is refused.
   *
   * What is deliberately still live: **panning, the wheel zoom, `mod+0`, hover
   * and the cursor**. None of them touch the document, and a read-only mode you
   * cannot navigate is a screenshot.
   *
   * The store is not frozen — a host may still drive `store.execute` for its own
   * reasons, and a `readOnly` that silently broke that would be an engine
   * deciding a host's policy. This governs *input*.
   */
  readonly readOnly?: boolean;
  /** Pull a dragged polygon vertex onto another shape's vertex or edge. Absent is off. */
  readonly snapping?: boolean;
  /**
   * Draw over existing annotations. Off (the default), a drawing tool's or the
   * suggest tool's press on a visible annotation picks it and asks for the select
   * tool; on, it draws or asks as a held Shift does. The persistent spelling of
   * that override, for a pen or a finger with no Shift to hold.
   */
  readonly drawOver?: boolean;
  /**
   * A press picked an annotation instead of drawing: switch to the select tool
   * (and disarm the suggest tool). Absent, the canvas calls `onActivateClass(null)`.
   * Called after the selection has been set.
   */
  readonly onEnterSelect?: () => void;
  /**
   * The suggest session, or `null`/absent when the tool is not armed.
   *
   * **The host holds it**, for the reason `core/interaction/suggestion.ts` gives
   * at length: every transition but the first is driven by a server's answer, and
   * this adapter deliberately fetches nothing. What arrives here is the state to
   * draw and to route presses into — not a channel to change it.
   *
   * Its presence is a **mode**, and it is exactly the mode `state.ts`'s pan
   * contract already describes from the other side: *"while panning or pinching,
   * the adapter does not forward pointer events to the machine; if a gesture was
   * in flight when the pan began, it sends `pointer-cancel` first."* An armed
   * suggest tool is the second occupant of that rule, and it is honoured in the
   * same two places — the effect below arms it, `handlePointerDown` diverts.
   *
   * That is also why the suggest tool is not a `Tool`. `tool.ts` derives the tool
   * from the active class and stores nothing, and it is emphatic about why; a
   * fifth variant there would be a stored mode wearing a derived one's name, and
   * `toolFor` would have nowhere to derive it from. The class stays what it was —
   * a suggestion is labelled with it — and this is a mode over the top.
   */
  readonly suggestion?: SuggestionState | null;
  /**
   * A press while the suggest tool is armed, in asset pixels.
   *
   * Alt-click is the negative point. The design allows alt or right-click; only
   * the alt half is taken, because a secondary press is a pan on this canvas and
   * the `contextmenu` note above explains why taking it back is not free. Alt is
   * the spelling that costs no existing gesture.
   *
   * Absent, with a session armed, means a host that armed a tool it cannot serve
   * — so the press is swallowed rather than falling through to a drawing gesture,
   * which would draw a shape somebody was trying to point at.
   */
  readonly onSuggestPoint?: (point: Point, polarity: Polarity) => void;
  /**
   * A plain press on a detection candidate: choose it or let it go.
   *
   * Which press that is, is `choiceAt`'s rule — a detection session only, so a
   * click on a point answer still refines it. In a detection session a press on
   * no candidate places no point either: a detection is not refined by clicking.
   */
  readonly onToggleSuggestion?: (index: number) => void;
  /**
   * Which proposal the host's review bar is on, when it is reviewing several.
   *
   * A view of the session the host keeps, never part of it — `SuggestionState`
   * has no focus and must not grow one, since accepting writes the chosen set
   * whichever candidate anybody was looking at. The canvas draws that candidate
   * stronger and lets its tag claim its corner first. `null` or absent: none.
   */
  readonly focusedSuggestion?: number | null;
  /**
   * An automatic proposal review the host holds. Its visible candidates are drawn
   * as candidates, never as annotations. Under the select tool, a plain press on
   * one is reported through `onToggleProposal` and goes nowhere else.
   */
  readonly proposals?: ProposalReviewState | null;
  readonly onToggleProposal?: (id: string) => void;
  /**
   * Shapes the host shows over the picture without storing them — a propagated
   * proposal under review. Boxes and masks only; never pressed, never in the document.
   */
  readonly previews?: readonly PreviewShape[] | null;
  /**
   * The hand: while it is on, a **primary** drag pans instead of drawing.
   *
   * The host holds it for the reason it holds `suggestion` — the palette lights
   * a button for it, and a mode the canvas kept to itself could not be drawn.
   * `h` reaches it as `TOGGLE_HAND` through `onHostAction`, and the two doors
   * are one state.
   *
   * The pan contract's **third** occupant, honoured in the same place as the
   * other two: `handlePointerDown` diverts, having first cancelled anything the
   * pointer had in flight. It does not need the arming effect the suggest tool
   * has, because the divert is unconditional and there is a second, transient
   * spelling — holding `Space` — which arms mid-gesture routinely.
   *
   * It exists because a pan had exactly one spelling, a middle- or
   * secondary-button drag, and a trackpad, a tablet and a pen have no second
   * button to offer. The wheel and the pinch cover a trackpad; this covers the
   * devices that have neither.
   */
  readonly panTool?: boolean;
  readonly onPreciseDevice?: () => void;
  /**
   * A trackpad has already proved itself on this browser, so assume nothing.
   *
   * The host's memory of `onPreciseDevice`, handed back. Without it a trackpad
   * would spend its first gesture zooming after every reload rather than once
   * ever, which is the difference between a quirk and a defect.
   */
  readonly preciseDeviceSeen?: boolean;
  /**
   * Whether a gesture is in flight: a press that has not been released, a box
   * being dragged out, a polygon or a polyline whose points are still being
   * placed, a shape or a vertex being moved.
   *
   * A **report**, for a host that must not act on the document while somebody is
   * in the middle of changing it — `ui-core` holds its autosave on it. The
   * interaction state is this component's own and stays so: a polygon's open
   * points live in the machine, not in the store, so nothing a host can read off
   * `store` says that one is half placed.
   *
   * Called on each change of *whether* one is in flight, never on mount — idle is
   * the state a host starts from — and with `false` on unmount if one was, so a
   * canvas torn down mid-gesture cannot leave its host waiting for an end that
   * will never be reported.
   */
  readonly onGestureChange?: (active: boolean) => void;
  /** The image's raster masks, when the host edits them. See {@link MaskCanvasLayer}. */
  readonly masks?: MaskCanvasLayer | null;
  /** The image's poses, when the host edits them. See {@link PoseCanvasLayer}. */
  readonly poses?: PoseCanvasLayer | null;
}

/** What a host can do to the stage. Read the position through `onViewChange`. */
export interface AnnotatorView {
  /** Multiply the zoom about the pane's centre. `1.2` in, `1 / 1.2` out. */
  zoomBy(factor: number): void;
  /** The whole asset, centred — `mod+0`'s own implementation. */
  fit(): void;
  /** Hand the keyboard to the stage, unless focus is already somewhere inside it. */
  focus(): void;
}

/** See `TransientLayer`'s `NO_SUGGESTIONS`: one reference, so `memo` can bail. */
const EMPTY_SUGGESTIONS: readonly PaintedSuggestion[] = [];
const EMPTY_PROPOSALS: readonly PaintedProposal[] = [];

export function AnnotatorCanvas({
  store,
  imageSrc,
  onImageReady,
  activeClass,
  activeTool = null,
  onActivateClass,
  onAnnotationsChange,
  onSelectionChange,
  onViewChange,
  hiddenIds,
  overlay3d,
  depth,
  onHoverChange,
  keypoints,
  onHostAction,
  admitTag,
  onAnnotationMenu,
  bindings,
  clipboard: hostClipboard,
  mint = randomUuid,
  className,
  viewRef,
  fitReserveBottom = 0,
  readOnly = false,
  snapping = false,
  drawOver = false,
  onEnterSelect,
  suggestion = null,
  onSuggestPoint,
  onToggleSuggestion,
  focusedSuggestion = null,
  proposals = null,
  onToggleProposal,
  previews = null,
  panTool = false,
  preciseDeviceSeen = false,
  onPreciseDevice,
  onGestureChange,
  masks = null,
  poses = null,
}: AnnotatorCanvasProps): JSX.Element {
  const snapshot = useAnnotatorSnapshot(store);
  const { asset, schema } = snapshot.document;

  const rootRef = useRef<HTMLDivElement | null>(null);
  const paneRef = useRef<HTMLDivElement | null>(null);
  const imageSrcNow = useRef(imageSrc);
  const imageGeneration = useRef(0);
  if (imageSrcNow.current !== imageSrc) {
    imageSrcNow.current = imageSrc;
    imageGeneration.current += 1;
  }

  // A host switches assets by unmounting this component and mounting a fresh
  // one for the next asset, not by changing `imageSrc` on a live instance —
  // so the ordinary generation bump above never runs. Without this, a lease
  // handed out before teardown still finds its captured generation equal to
  // `imageGeneration.current` and its detached `<img>` still `complete` with
  // its old `src` attribute intact, and `readRgb` would hand back the wrong
  // asset's pixels from a component nothing renders any more.
  useEffect(() => {
    return () => {
      imageGeneration.current += 1;
    };
  }, []);

  const maskStrokeNow = useRef<{
    readonly stroke: MaskBrushStroke;
    readonly store: AnnotatorStore<MaskDocument>;
    readonly document: MaskDocument;
  } | null>(null);
  const masksNow = useRef(masks);
  // Layout, not passive: the brush-withdrawal effect below and the pointer
  // handlers must read this render's layer.
  useLayoutEffect(() => {
    masksNow.current = masks;
  }, [masks]);
  const maskLayerRef = useRef<MaskLayerHandle | null>(null);
  const finishBrushNow = useRef<(how: "commit" | "cancel") => void>(() => undefined);
  const [maskCache] = useState(() => new MaskCache());
  const posesNow = useRef(poses);
  useLayoutEffect(() => {
    posesNow.current = poses;
  }, [poses]);
  const poseDragNow = useRef<{
    readonly store: AnnotatorStore<PoseDocument>;
    readonly id: string;
    readonly slot: number;
    readonly pressedAt: Point;
    /** Joint minus press: the joint keeps its place under the pointer instead of jumping to it. */
    readonly grab: Point;
    readonly from: Point;
    moved: boolean;
    label: string | null;
  } | null>(null);

  // A canvas torn down mid-gesture says the gesture is over — see
  // `onGestureChange`. The ref objects are taken here and read at teardown on
  // purpose: what matters is the state the component dies in, not the one it
  // mounted with.
  useEffect(() => {
    const interactionAtTeardown = interactionNow;
    const reportAtTeardown = gestureReportNow;
    const strokeAtTeardown = maskStrokeNow;
    const poseDragAtTeardown = poseDragNow;
    return () => {
      const stroke = strokeAtTeardown.current;
      strokeAtTeardown.current = null;
      // A frame torn down mid-stroke records nothing: its document is going away.
      stroke?.stroke.cancel();
      const drag = poseDragAtTeardown.current;
      poseDragAtTeardown.current = null;
      drag?.store.discard();
      if (interactionAtTeardown.current.type !== "idle" || stroke !== null || drag !== null) reportAtTeardown.current?.(false);
    };
  }, []);

  // The fallback, built once — see the prop's docstring for why `useState`.
  const [ownClipboard] = useState(createClipboard);
  const clipboard = hostClipboard ?? ownClipboard;

  const [view, setView] = useState<Viewport>(IDENTITY_VIEWPORT);
  const [interaction, setInteraction] = useState<InteractionState>(IDLE);
  const [hover, setHover] = useState<Point | null>(null);
  const hoverReportNow = useRef(onHoverChange);
  useLayoutEffect(() => {
    hoverReportNow.current = onHoverChange;
  });
  const hoverIsSet = useRef(false);
  const reportHover = useCallback((point: Point | null) => {
    if (point === null && !hoverIsSet.current) return;
    hoverIsSet.current = point !== null;
    setHover(point);
    hoverReportNow.current?.(point);
  }, []);
  /**
   * The object whose chip is under the pointer, if any: hovering a chip is
   * hovering its shape. Set from the pointer-move only when it changes, so a move
   * across the picture costs no render it did not already cost.
   */
  const [chipHotId, setChipHotId] = useState<string | null>(null);

  const viewNow = useRef(view);
  const interactionNow = useRef(interaction);
  // Read at dispatch time, like `viewNow`: `dispatch` carries `[]`-ish deps on
  // purpose, and taking a prop into them would rebuild it on every render.
  const hiddenNow = useRef(hiddenIds);
  hiddenNow.current = hiddenIds;
  // The same event-time read, so `dispatch` reports a gesture without taking a
  // host callback into its dependencies.
  // Synced after commit rather than assigned during render.
  const gestureReportNow = useRef(onGestureChange);
  useLayoutEffect(() => {
    gestureReportNow.current = onGestureChange;
  });
  const enterSelectNow = useRef<() => void>(() => undefined);
  useLayoutEffect(() => {
    enterSelectNow.current = onEnterSelect ?? (() => onActivateClass(null));
  });
  const panNow = useRef<{ readonly x: number; readonly y: number } | null>(null);

  /**
   * The hand's transient spelling: `Space`, while it is held.
   *
   * A ref and a piece of state, because both readers need it and they need it
   * at different times — `handlePointerDown` reads the ref inside an event, the
   * cursor reads the state at render. It is set from a keydown and cleared from
   * a keyup *and* from the blur handler, which is what stops a window switch
   * mid-hold from leaving the hand on with no way to notice.
   */
  const [spaceHeld, setSpaceHeld] = useState(false);
  const spaceHeldNow = useRef(spaceHeld);
  const setSpaceHold = useCallback((held: boolean) => {
    if (spaceHeldNow.current === held) return;
    spaceHeldNow.current = held;
    setSpaceHeld(held);
  }, []);

  const panToolNow = useRef(panTool);
  panToolNow.current = panTool;
  /** Either spelling of the hand. `handNow` is the event-time read of the same pair. */
  const hand = panTool || spaceHeld;
  const handNow = (): boolean => panToolNow.current || spaceHeldNow.current;

  /**
   * Whether a drag pan is under way, for the cursor and for nothing else.
   *
   * State rather than the `panNow` ref because only a render can change a
   * cursor, and it is set **only while the hand is on** — that is the one mode
   * where `grab` and `grabbing` differ, so a middle-button drag pays no
   * re-render for a cursor nobody is looking at. Clearing is unconditional and
   * free: `useState` bails on an unchanged value.
   */
  const [panning, setPanning] = useState(false);

  /**
   * Every touch pointer currently down, by id, at its last known position.
   *
   * Touch is the one input where the adapter has to count. A mouse press is one
   * pointer and its `button` says which; two fingers are two `pointerdown`s that
   * both report `button: 0`, and nothing in the event distinguishes the second
   * from a fresh press of the first. So the map is what makes a pinch nameable
   * at all — and it is scoped to `pointerType === "touch"`, because a pen and a
   * mouse cannot produce a second contact and counting them would only add a way
   * to be wrong.
   */
  const touchesNow = useRef(new Map<number, { readonly x: number; readonly y: number }>());
  /** The two ids a gesture is between, and where they were on the last move. */
  const gestureNow = useRef<{
    readonly ids: readonly [number, number];
    readonly at: readonly [readonly [number, number], readonly [number, number]];
  } | null>(null);

  const applyViewport = useCallback((next: Viewport) => {
    viewNow.current = next;
    setView(next);
  }, []);

  const tool: Tool = toolFor(snapshot.document, activeClass, activeTool);
  const brushInHand = tool === "mask" && masks !== null && masks.brush !== null;
  // The brush put down mid-stroke — another tool, or the host withdrawing it —
  // ends the stroke with what it painted.
  useEffect(() => {
    if (!brushInHand) finishBrushNow.current("commit");
  }, [brushInHand]);
  const tolerances = assetTolerances(view.zoom);

  // `defaultRegistry` rather than the fold spelled out here: the help sheet lists
  // what is bound and must read the *same* map, overrides included.
  const registry = useMemo(() => defaultRegistry(schema, bindings ?? []), [schema, bindings]);

  /** One turn of the machine — the only place `transition` is called. */
  const dispatch = useCallback(
    (event: InteractionEvent): void => {
      const turn = transition(interactionNow.current, event, {
        // The **committed** document, never `snapshot.rendered`: handing the
        // machine the preview would make each move compute from the last one.
        //
        // Hidden annotations are filtered out here, which is what makes "a shape
        // you cannot see does not swallow a press" true: `resolveTarget` reads this
        // document, so hiding only the render layer would leave an invisible shape
        // catching every click over it.
        document: withoutHidden(store.document, hiddenNow.current),
        selection: store.selection,
        tool: toolFor(store.document, activeClass, activeTool),
        tolerances: assetTolerances(viewNow.current.zoom),
        labelClass: activeClass,
        mint,
        snapping,
        drawOver,
      });
      const wasActive = interactionNow.current.type !== "idle";
      interactionNow.current = turn.state;
      setInteraction(turn.state);
      runEffects(store, turn.effects);
      const active = turn.state.type !== "idle";
      if (active !== wasActive) gestureReportNow.current?.(active);
      // After `runEffects`, so the `select` listed beside it has already landed.
      if (turn.effects.some((effect) => effect.kind === "enter-select")) enterSelectNow.current();
    },
    [store, activeClass, activeTool, mint, snapping, drawOver],
  );

  /**
   * The whole asset, centred. What `mod+0` answers and what a mount starts at.
   *
   * **Its dependencies are the asset's three numbers, never the descriptor
   * object**, and that distinction is the whole of a defect that cost people
   * their place in the picture on every save.
   *
   * A fit is a function of the frame: an id and a size. The *object* carrying
   * them is minted afresh by `documentFromWire` on every rebuild, and a host
   * rebuilds its document for reasons that have nothing to do with the frame —
   * `ui-core` refetches after a save so the kernel's own annotation ids replace
   * its client-minted ones, which is a materially different payload and so a new
   * document, a new descriptor, and — while this closed over `asset` — a new
   * `fit` and a layout effect that ran again. Zoom into a detail, store your
   * work, and the stage jumped back to the fitted view.
   *
   * Depending on the numbers makes the effect below fire when the *picture*
   * changes and at no other time, which is what it always meant. It is not a
   * throttle on an effect that was otherwise right: a document rebuild is not a
   * reason to move a camera, and an equality check on the object could never
   * have told the two apart.
   *
   * The primitives live in **this** list rather than in the effect's, because
   * `react-hooks/exhaustive-deps` is an error in this package and reports an
   * unnecessary dependency as loudly as a missing one — so the honest spelling
   * is a callback whose identity already tracks the right thing.
   */
  const { id: assetId, width: assetWidth, height: assetHeight } = asset;
  const lastFit = useRef<{ readonly view: Viewport; readonly width: number; readonly height: number } | null>(null);
  const fit = useCallback(() => {
    const pane = paneRef.current;
    if (pane === null) return;
    const rect = pane.getBoundingClientRect();
    const next = fitToViewport(
      { id: assetId, width: assetWidth, height: assetHeight },
      rect.width,
      rect.height,
      FIT_PADDING_PX,
      fitReserveBottom,
    );
    lastFit.current = { view: next, width: rect.width, height: rect.height };
    applyViewport(next);
  }, [assetId, assetWidth, assetHeight, fitReserveBottom, applyViewport]);

  // Before the first paint, so the asset does not flash at native scale first.
  useLayoutEffect(fit, [fit]);

  // A fitted picture follows its pane; a view the person zoomed or panned is no
  // longer the fitted object, and is left where they put it.
  useEffect(() => {
    const pane = paneRef.current;
    if (pane === null || typeof ResizeObserver === "undefined") return undefined;
    const observer = new ResizeObserver(() => {
      const last = lastFit.current;
      if (last === null || viewNow.current !== last.view) return;
      const rect = pane.getBoundingClientRect();
      if (rect.width !== last.width || rect.height !== last.height) fit();
    });
    observer.observe(pane);
    return () => observer.disconnect();
  }, [fit]);

  /**
   * Multiply the zoom about the pane's centre, which is what a button — or `=`
   * and `-` — means by "zoom in". The wheel zooms about the pointer because that
   * is what a wheel means.
   */
  const zoomByCentre = useCallback(
    (factor: number) => {
      const pane = paneRef.current;
      if (pane === null) return;
      const rect = pane.getBoundingClientRect();
      applyViewport(zoomAbout(viewNow.current, factor, rect.width / 2, rect.height / 2));
    },
    [applyViewport],
  );

  useImperativeHandle(
    viewRef,
    () => ({
      zoomBy: zoomByCentre,
      fit,
      focus: () => {
        const root = rootRef.current;
        if (root === null || root.contains(document.activeElement)) return;
        root.focus();
      },
    }),
    [zoomByCentre, fit],
  );

  /**
   * Whether a trackpad has shown itself here.
   *
   * A ref, not state: nothing renders differently for it, and the wheel listener
   * — attached once, on `[applyViewport]` — needs it synchronously, in the same
   * event that sets it. It starts from what the host already knows, because a
   * trackpad proved once stays proved and re-proving it would cost a gesture on
   * every reload.
   */
  const sawPrecise = useRef(preciseDeviceSeen);

  // The host's own callback is a fresh function every render, so naming it in
  // the listener's dependencies would tear down and re-attach the `wheel`
  // handler on each one. Through a ref it stays current without doing that.
  const onPreciseDeviceNow = useRef(onPreciseDevice);
  onPreciseDeviceNow.current = onPreciseDevice;

  // React attaches `wheel` **passively** at its root container, so `onWheel` plus
  // `preventDefault()` silently does nothing and the page scrolls instead of the
  // image zooming. An imperative non-passive listener is the only way, and it is
  // the reason this one handler is not a JSX prop like every other.
  useEffect(() => {
    const pane = paneRef.current;
    if (pane === null) return;
    const onWheel = (event: WheelEvent): void => {
      event.preventDefault();
      const [dx, dy] = normalizedWheel(event.deltaX, event.deltaY, event.deltaMode);
      /**
       * **Two questions, and between them they serve four devices.**
       *
       * First, is a modifier held? `ctrlKey` on a wheel event is how a browser
       * reports a trackpad pinch — on macOS and on a Windows precision touchpad
       * alike, with no gesture API involved — and `ctrl`/`cmd` + wheel is the
       * convention for zooming with a mouse. Those are the same flag, so they
       * are the same branch.
       *
       * Second, for a bare event: which device sent it? A two-finger scroll is
       * the ordinary way anybody moves around a canvas, and a wheel notch is the
       * ordinary way anybody zooms — #576 gave the whole event to the first and
       * so took the second away, which is what this restores. `bareWheelZooms`
       * decides: the host's answer where it has one, and otherwise the device
       * test, which is a heuristic and answers "trackpad" whenever it is unsure.
       * A mouse it declines still zooms with the modifier, and a trackpad never
       * zooms when it was asked to scroll.
       *
       * A pan reads both axes; a zoom reads `dy` alone, since a notch has no
       * sideways component to spend. The pan's sign is inverted because a scroll
       * reports how far the *content* should travel against the gesture, and
       * `panBy` moves the content with it: scrolling down looks at what is
       * below, so the picture goes up.
       *
       * `wheelDeltaY` is legacy and TypeScript's DOM library no longer declares
       * it, hence the widening — it is read, never required, and a browser
       * without it lands on the pan.
       */
      const { wheelDeltaY = 0 } = event as WheelEvent & { readonly wheelDeltaY?: number };
      const shape = {
        deltaMode: event.deltaMode,
        deltaX: event.deltaX,
        deltaY: event.deltaY,
        wheelDeltaY,
      };

      /**
       * A trackpad announcing itself, which a wheel cannot do.
       *
       * Told to the host as well as remembered here, so the correction outlives
       * the page: a trackpad that has proved itself once should never again
       * spend a gesture zooming, and a ref alone would forget at every reload.
       * Reported once — `sawPrecise` guards the call, not just the answer —
       * because the host writes storage on it.
       */
      if (!sawPrecise.current && isPreciseDevice(shape)) {
        sawPrecise.current = true;
        onPreciseDeviceNow.current?.();
      }

      const modifierHeld = event.ctrlKey || event.metaKey;
      const zooming = modifierHeld || bareWheelZooms(shape, sawPrecise.current);
      if (zooming) {
        const rect = pane.getBoundingClientRect();
        applyViewport(
          zoomAbout(
            viewNow.current,
            /**
             * A bare event is a wheel — that is what `bareWheelZooms` just
             * decided — so it is counted in detents, the one unit that means
             * the same on every device and makes one detent one press of the
             * host's `+`. The pixel path stays for the modifier, where a pinch
             * lives and has no detents to count, and for a browser that reports
             * no `wheelDelta` for the detents to be in.
             */
            modifierHeld
              ? wheelZoomFactor(dy, true)
              : (detentZoomFactor(wheelDeltaY) ?? wheelZoomFactor(dy, false)),
            event.clientX - rect.left,
            event.clientY - rect.top,
          ),
        );
        return;
      }
      applyViewport(panBy(viewNow.current, -dx, -dy));
    };
    pane.addEventListener("wheel", onWheel, { passive: false });
    return () => pane.removeEventListener("wheel", onWheel);
  }, [applyViewport]);

  // `tool.ts`'s reciprocal obligation for the half `runAction` cannot see: a class
  // changed by clicking a palette rather than by a hotkey. Only when the *derived
  // tool* moved — swapping one bbox class for another must not abandon a
  // half-drawn box, which is the half a host gets wrong.
  const toolNow = useRef(tool);
  useEffect(() => {
    if (tool === toolNow.current) return;
    toolNow.current = tool;
    dispatch({ type: "tool-changed" });
  }, [tool, dispatch]);

  /**
   * Arming the suggest tool interrupts whatever the pointer was doing.
   *
   * The pan contract's second occupant, discharged the way the first one is: a
   * gesture in flight when the mode begins is cancelled, and after that the
   * presses simply do not arrive. Without this, arming mid-drag would leave the
   * machine in `moving` with a staged preview nothing will ever commit — and the
   * next `pointer-up`, which this component no longer forwards, would never come
   * to clear it.
   *
   * Keyed on **armed-ness** rather than on the session object, which changes on
   * every click and every answer: re-cancelling an already-idle machine on each
   * refine is harmless and re-running this effect that often is not what it is
   * for. Disarming needs nothing — there is no gesture to interrupt on the way
   * out, and the machine has been idle throughout.
   */
  const armedSuggest = suggestion !== null;
  const armedNow = useRef(armedSuggest);
  useEffect(() => {
    if (armedSuggest === armedNow.current) return;
    armedNow.current = armedSuggest;
    if (armedSuggest && interactionNow.current.type !== "idle") {
      dispatch({ type: "pointer-cancel" });
    }
  }, [armedSuggest, dispatch]);

  const announced = useRef({ document: snapshot.document, selection: snapshot.selection });
  useEffect(() => {
    const seen = announced.current;
    if (snapshot.document !== seen.document || snapshot.selection !== seen.selection) {
      announced.current = { document: snapshot.document, selection: snapshot.selection };
      if (snapshot.document !== seen.document) onAnnotationsChange?.(snapshot.document);
      if (snapshot.selection !== seen.selection) onSelectionChange?.(snapshot.selection);
    }
  }, [snapshot.document, snapshot.selection, onAnnotationsChange, onSelectionChange]);

  // Deliberately *not* folded into `applyViewport`. That callback carries `[]`
  // deps, and it is a dependency of both `fit` and the imperative wheel listener —
  // so naming a host prop inside it would re-run the fit and re-register the
  // listener on every render that passes an inline function. An effect keyed on
  // the state instead costs one extra call when the host's identity churns, and a
  // repeat notification of an unchanged viewport is a no-op for any host that
  // stores it (`setState` bails on the same object).
  useEffect(() => {
    onViewChange?.(view);
  }, [view, onViewChange]);

  const host: InputHost = {
    activeClass,
    activeTool,
    activateClass: onActivateClass,
    admitTag: (labelClass) => admitTag?.(labelClass) ?? true,
    run: (name) => {
      if (name === RESET_ZOOM) {
        fit();
        return true;
      }
      // `=` / `-`: the same steps the host's zoom buttons take, answered here
      // because the zoom is this component's.
      if (name === ZOOM_IN || name === ZOOM_OUT) {
        zoomByCentre(name === ZOOM_IN ? ZOOM_STEP : 1 / ZOOM_STEP);
        return true;
      }
      return onHostAction?.(name) ?? false;
    },
  };

  /** A client position as an asset pixel, or `null` if it is not a position. */
  function imagePoint(event: { readonly clientX: number; readonly clientY: number }): Point | null {
    const pane = paneRef.current;
    if (pane === null) return null;
    const rect = pane.getBoundingClientRect();
    const [x, y] = screenToImage(
      viewNow.current,
      event.clientX - rect.left,
      event.clientY - rect.top,
    );
    return pointerPoint(x, y);
  }

  function handleKeyDown(event: ReactKeyboardEvent<HTMLDivElement>): void {
    // (5) The browser is still deciding what was typed.
    if (isComposing({ isComposing: event.nativeEvent.isComposing, keyCode: event.keyCode })) return;

    /**
     * `Space` held is the hand, for as long as it is held.
     *
     * Read before `resolve`, and it is the only chord that is. It cannot be a
     * registry row for the reason `TOGGLE_HAND` states — a keystroke is a press
     * and this needs a release — so it is a substitution, the class `enter` and
     * `escape` already belong to, and it is placed *first* because it is a hold
     * rather than a decision: nothing about the document depends on it.
     *
     * `repeat` is dropped rather than ignored. A held key autorepeats, and every
     * repeat would re-enter the mode that is already on; the press that turns it
     * on is the first one.
     *
     * `preventDefault` unconditionally, so the page underneath does not scroll
     * — which is the one thing `Space` means to a browser by default.
     */
    if (event.key === " " && !isTextEntry(event.target instanceof HTMLElement ? event.target : null)) {
      event.preventDefault();
      if (!event.repeat) setSpaceHold(true);
      return;
    }

    // Mid-stroke the keyboard waits, except Escape, which takes the stroke back:
    // an undo or a tool change landing under a running stroke would edit a
    // document the stroke no longer matches.
    if (maskStrokeNow.current !== null) {
      if (event.key === "Escape") finishBrush("cancel");
      event.preventDefault();
      return;
    }
    if (poseDragNow.current !== null) {
      if (event.key === "Escape") finishJointDrag("cancel");
      event.preventDefault();
      return;
    }

    const keystroke = keystrokeOf({
      // (6) The digit row is a row of positions, not of characters.
      key: digitFromCode(event.code) ?? event.key,
      repeat: event.repeat,
      shiftKey: event.shiftKey,
      ctrlKey: event.ctrlKey,
      metaKey: event.metaKey,
      altKey: event.altKey,
    });
    if (keystroke === null) return;
    const resolved = resolve(registry, keystroke);
    // (4) A chord this table does not claim belongs to the browser — and this has
    // to be asked before anything runs, or `mod+z` with an empty history would
    // fall through to the browser's own undo inside a text field.
    if (resolved === null) return;

    /**
     * `enter` means **finish**, and what it finishes depends on whether anything
     * is in progress.
     *
     * The chord is `send commit` in `DEFAULT_BINDINGS` — v1's ring close, and the
     * one close a keyboard can always reach. The top bar's flow verb wants the same
     * key for the frame, and the two never collide: outside `drawing-polygon` the
     * machine has no row for a commit, so today the press is silently swallowed.
     * This is that dead press given the meaning the bar already shows on its
     * primary button.
     *
     * A substitution here rather than a second row in the table, because the fold
     * is last-wins — a `host` row for `enter` would shadow the commit and take the
     * ring close with it — and because the deciding fact is the interaction state,
     * which is the adapter's. It is a substitution rather than a fall-through
     * *after* the dispatch so that the read-only branch and `runAction` both see
     * one action: `host` is in `READ_ONLY_KINDS`, so ↵ still advances a frame
     * nobody may edit, which is exactly what the button beside it does.
     *
     * `interactionNow`, not the render's `interaction`: a press landing in the
     * same frame as a pointer event must read the state that event left behind.
     */
    const finishing = resolved.kind === "send" && resolved.event.type === "commit";
    /**
     * `escape` means **take back**, and a pending suggestion is the most recent
     * thing there is to take back — Escape is the preview's undo.
     *
     * The same substitution `enter` has, on the other chord and for the same
     * reason: the deciding fact is state the adapter holds. It
     * outranks the machine's cancel while something is pending and disappears
     * the moment nothing is — so every cancel row in `machine.ts` still reads
     * exactly as written, and a second Escape clears the selection as it always
     * did.
     */
    const escaping = resolved.kind === "send" && resolved.event.type === "cancel";
    const action: Action =
      suggestion !== null && escaping && hasPending(suggestion)
        ? { kind: "host", name: DISCARD_SUGGESTION }
        : // A proposal with nothing chosen, or an answer still in flight, owns ↵:
          // the host's accept writes nothing, where falling through would advance
          // the frame and lose it.
          suggestion !== null && finishing && (isProposed(suggestion) || suggestion.status === "asking")
          ? { kind: "host", name: ACCEPT_SUGGESTION }
          : finishing && interactionNow.current.type === "idle"
            ? { kind: "host", name: SAVE_AND_NEXT }
            : resolved;

    // (3) The guard, with Escape surviving it. v1 ran Escape *before* its `inInput`
    // check, deliberately, so Escape blurs a field; that ordering is easy to lose
    // and is ported verbatim.
    //
    // It runs **before** the read-only branch below, which matters because
    // `mod+v` is claimed: a text field is the browser's whatever
    // mode the canvas is in, so swallowing the chord there would leave somebody
    // on a read-only page unable to paste into an ordinary input. Nothing else
    // changes hands — the branch below still swallows a claimed chord that
    // reached the canvas.
    // Read off `resolved`, never off `action`: Escape blurs a field because it is
    // Escape, and the substitution above must not be able to take that away by
    // turning the chord into a host row.
    const target = event.target instanceof HTMLElement ? event.target : null;
    if (isTextEntry(target)) {
      if (!escaping) return;
      target?.blur();
    }

    // Read-only: only the kinds that change no document. Those are the host rows
    // core declares and does not implement — help, zoom, next asset — plus
    // `copy-selection`, which is a read and is how a box leaves a batch that can
    // no longer be edited. Placed after `resolve` so a claimed chord is still
    // swallowed rather than falling through to the browser's own undo, which is
    // what `mod+z` would otherwise reach inside a page that has just told the
    // user it cannot be edited.
    if (readOnly && !READ_ONLY_KINDS.has(action.kind)) {
      event.preventDefault();
      return;
    }

    event.preventDefault();
    const outcome = runAction(action, {
      store,
      host,
      mint,
      clipboard,
      // Read off the ref rather than the render's `tolerances`, for the reason
      // `dispatch` reads `viewNow`: two events in one frame would otherwise both
      // compute from the zoom the first of them replaced.
      pasteOffset: assetTolerances(viewNow.current.zoom).pasteOffset,
    });
    for (const sent of outcome.events) dispatch(sent);
    // Keep the palette effect above from firing a second, redundant `tool-changed`
    // once the host's state catches up: this path already told the machine.
    if (action.kind === "activate-class") {
      toolNow.current = toolFor(store.document, action.labelClass, activeTool);
    }
  }

  /**
   * The other half of the hold. Only `Space`, and only ever a release.
   *
   * A drag in progress when the key comes up finishes as a pan: `panNow` is
   * already set and `handlePointerMove` reads it rather than the mode, so
   * letting go of the key mid-gesture does not strand the picture halfway.
   */
  function handleKeyUp(event: ReactKeyboardEvent<HTMLDivElement>): void {
    if (event.key !== " ") return;
    setSpaceHold(false);
  }

  /**
   * Start a drag pan. `state.ts`'s written contract, in one place for the three
   * gestures that reach it: a non-primary press, the hand, and either of them
   * over a shape mid-draw. While panning the adapter forwards nothing, and if a
   * gesture was in flight when the pan began it cancels it first.
   */
  function beginPan(event: ReactPointerEvent<HTMLDivElement>): void {
    finishBrush("commit");
    finishJointDrag("commit");
    if (interactionNow.current.type !== "idle") dispatch({ type: "pointer-cancel" });
    panNow.current = { x: event.clientX, y: event.clientY };
    if (handNow()) setPanning(true);
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  /**
   * Whether a press on a chip selects its object right now.
   *
   * Whenever the machine is idle, whatever tool is armed and in read-only too:
   * a chip names one object, and pressing a name means that object. Not while
   * the hand is up (the press pans), not mid-draw (a polygon's next vertex may
   * land where a chip floats, and the vertex wins), and not while a suggest
   * session is open (a press there is a prompt point).
   */
  function chipsLive(): boolean {
    return !handNow() && interactionNow.current.type === "idle" && suggestion === null;
  }

  /**
   * The object chip under a client position, from the plan the tag layer draws —
   * so what is hit is exactly what is shown, with no element ever being the
   * press's target (the focus rule at the top of this file).
   */
  function chipUnder(event: { readonly clientX: number; readonly clientY: number }): TagFacts | null {
    const pane = paneRef.current;
    if (pane === null) return null;
    const rect = pane.getBoundingClientRect();
    const view = viewNow.current;
    const chip = chipAt(plan, view.zoom, event.clientX - rect.left - view.panX, event.clientY - rect.top - view.panY);
    if (chip === null || readOnly) return chip;
    // A selected shape's grip, vertex or edge wins over any chip: the layout keeps
    // chips off them, and where it could not, the press still edits the shape.
    const point = imagePoint(event);
    if (point === null) return chip;
    const target = resolveTarget(
      {
        document: withoutHidden(store.document, hiddenNow.current),
        selection: store.selection,
        tolerances: assetTolerances(view.zoom),
      },
      point,
    );
    return target.kind === "body" || target.kind === "empty" ? chip : null;
  }

  /** A press on a chip: its object, picked with the modifiers a press on its body honours. */
  function selectByChip(id: string, modifiers: Modifiers): void {
    const current = store.selection;
    if (isToggleModifier(modifiers)) store.select(toggleSelection(current, id));
    else if (modifiers.shift) store.select(selectAlso(current, id));
    else store.select(selectOnly(id));
  }

  /** The masks a press can land on: the hidden ones are not there. */
  function visibleMasks(layer: MaskCanvasLayer): MaskDocument {
    const { document } = layer.store;
    const hidden = layer.hiddenIds;
    if (hidden === undefined || hidden.size === 0) return document;
    return { ...document, annotations: new Map([...document.annotations].filter(([id]) => !hidden.has(id))) };
  }

  /**
   * `smartPick` for a press the machine never hears. Answers whether it picked,
   * in which case the press ends here: the scene annotation is selected, any
   * mask or pose selection let go, and the host asked for the select tool.
   */
  function routedPick(press: RoutedPress, event: ReactPointerEvent<HTMLDivElement>, point: Point): boolean {
    const scene = {
      document: withoutHidden(store.document, hiddenNow.current),
      selection: store.selection,
      tolerances: assetTolerances(viewNow.current.zoom),
    };
    const next = smartPick(press, scene, point, modifiersOf(event), drawOver);
    if (next === null) return false;
    store.select(next);
    if (masksNow.current?.selectedId != null) masksNow.current.onSelect(null);
    if (posesNow.current?.selected != null) posesNow.current.onSelect(null);
    enterSelectNow.current();
    return true;
  }

  /**
   * Select mode: a press the scene's shapes do not answer picks the mask on top
   * under it. Answers whether it did, so the machine hears nothing of it.
   */
  function pickMask(point: Point, sceneHit: boolean): boolean {
    const layer = masksNow.current;
    if (layer === null) return false;
    const hit = sceneHit ? null : topmostMaskAt(visibleMasks(layer), point, maskCache);
    if (hit === null) {
      if (layer.selectedId !== null) layer.onSelect(null);
      return false;
    }
    if (store.selection.size > 0) store.select(clearSelection());
    layer.onSelect(hit.id);
    return true;
  }

  /**
   * The joint under a press, if any, is selected — and, where editing, starts a
   * drag. Answers whether the press landed on a joint, so nothing else hears
   * it. A press on no joint lets go of the selected pose.
   */
  function pickJoint(event: ReactPointerEvent<HTMLDivElement>, point: Point, drag: boolean): boolean {
    const layer = posesNow.current;
    if (layer === null) return false;
    const hit = topmostJointAt(layer.store.document, point, assetTolerances(viewNow.current.zoom).vertex, {
      ...(layer.hiddenIds === undefined ? {} : { hiddenIds: layer.hiddenIds }),
      preferId: layer.selected?.id ?? null,
    });
    if (hit === null) return false;
    if (store.selection.size > 0) store.select(clearSelection());
    if (masksNow.current?.selectedId != null) masksNow.current.onSelect(null);
    layer.onSelect(hit);
    if (drag) {
      const from = layer.store.document.annotations.get(hit.id)?.geometry.points[hit.slot] ?? point;
      poseDragNow.current = {
        store: layer.store,
        id: hit.id,
        slot: hit.slot,
        pressedAt: point,
        grab: [from[0] - point[0], from[1] - point[1]],
        from,
        moved: false,
        label: null,
      };
      event.currentTarget.setPointerCapture(event.pointerId);
      gestureReportNow.current?.(true);
    }
    return true;
  }

  function dragJoint(point: Point): void {
    const held = poseDragNow.current;
    if (held === null) return;
    // A press that stays within the click slop is a click: it selects, and moves nothing.
    const slop = assetTolerances(viewNow.current.zoom).click;
    if (!held.moved && Math.hypot(point[0] - held.pressedAt[0], point[1] - held.pressedAt[1]) <= slop) return;
    held.moved = true;
    const to: Point = [point[0] + held.grab[0], point[1] + held.grab[1]];
    const result = moveJointCommand(held.store.document, held.id, held.slot, to);
    if (result.kind !== "command") {
      if (result.kind === "refused") posesNow.current?.onRefused?.(result.message);
      return;
    }
    held.label = result.command.label;
    held.store.stage((document) => result.command.apply(document));
  }

  /** End the joint drag in flight: `commit` lands it as one undo step, `cancel` drops it. */
  function finishJointDrag(how: "commit" | "cancel"): void {
    const held = poseDragNow.current;
    if (held === null) return;
    poseDragNow.current = null;
    const landed = held.store.rendered.annotations.get(held.id)?.geometry.points[held.slot];
    const unchanged = landed !== undefined && landed[0] === held.from[0] && landed[1] === held.from[1];
    if (how === "commit" && held.label !== null && !unchanged) held.store.commit(held.label);
    else held.store.discard();
    gestureReportNow.current?.(false);
  }

  /** The `mask` tool's press: a stroke starts, or the press is refused, or (erasing nothing) ignored. */
  function beginBrush(event: ReactPointerEvent<HTMLDivElement>, point: Point): void {
    const layer = masksNow.current;
    if (layer === null || layer.brush === null || activeClass === null) return;
    const document = layer.store.document;
    const started = beginMaskBrush(document, point, {
      ...layer.brush,
      selectedId: layer.selectedId,
      labelClass: activeClass,
      mint,
      cache: maskCache,
      hiddenIds: layer.hiddenIds,
    });
    if (started === null) return;
    if ("kind" in started) {
      layer.onRefused?.(started);
      return;
    }
    const existing = document.annotations.get(started.annotationId);
    let bounds = null;
    if (existing !== undefined) bounds = maskCache.index(existing.geometry).bounds;
    maskStrokeNow.current = { stroke: started, store: layer.store, document };
    const labelClass = existing?.label_class ?? activeClass;
    maskLayerRef.current?.begin(
      { annotationId: started.annotationId, labelClass, raster: started.raster, dirty: started.dirty },
      bounds,
    );
    event.currentTarget.setPointerCapture(event.pointerId);
    gestureReportNow.current?.(true);
  }

  function extendBrush(event: ReactPointerEvent<HTMLDivElement>): void {
    const held = maskStrokeNow.current;
    if (held === null) return;
    // A pen or a finger reports several samples per frame; each is a segment.
    const samples = event.nativeEvent.getCoalescedEvents?.() ?? [];
    for (const sample of samples.length > 0 ? samples : [event]) {
      const point = imagePoint(sample);
      if (point === null) continue;
      const region = held.stroke.extend(point);
      if (region !== null) maskLayerRef.current?.repaint(region);
    }
  }

  /**
   * End the stroke in flight. `commit` lands it as one command — unless the
   * mask document moved under it (a rebuilt frame), when nothing is written
   * rather than a stale edit; `cancel` records nothing.
   */
  function finishBrush(how: "commit" | "cancel"): void {
    const held = maskStrokeNow.current;
    if (held === null) return;
    maskStrokeNow.current = null;
    const layer = masksNow.current;
    if (how === "cancel") {
      held.stroke.cancel();
    } else if (layer === null || layer.store !== held.store || held.store.document !== held.document) {
      held.stroke.cancel();
      layer?.onRefused?.({
        reason: "unknown-annotation",
        message: "The masks changed while you were painting, so that stroke was not applied.",
      });
    } else {
      const result = held.stroke.commit();
      if (result.kind === "command") {
        held.store.execute(result.command);
        layer.onPainted?.(result.changed, held.stroke.creating);
      } else if (result.kind === "refused") {
        layer.onRefused?.(result);
      }
    }
    maskLayerRef.current?.end();
    gestureReportNow.current?.(false);
  }

  useLayoutEffect(() => {
    finishBrushNow.current = finishBrush;
  });

  function handlePointerDown(event: ReactPointerEvent<HTMLDivElement>): void {
    // (7) Named or nothing: a side button forwards no event at all.
    const button = pointerButton(event.button);
    if (button === null) return;
    // (2) Nothing is focused on load, so `mod+z` would do nothing until the canvas
    // was clicked. Pressing on it is the click.
    rootRef.current?.focus({ preventScroll: true });

    /**
     * Two fingers are a gesture, whatever tool is armed.
     *
     * The count is the whole rule: one finger is the pointer for whatever the
     * class derives, two are a pinch and a pan together, and a third joins
     * nothing — it lands while a gesture is running and is swallowed with it.
     * Both fingers report `button: 0`, so nothing but the map distinguishes the
     * second press from a fresh first one.
     *
     * A gesture lasts exactly as long as two fingers are down, and re-forms
     * when two are down again — so lifting one and putting another back
     * continues the pinch instead of leaving it dead until the hand comes off
     * the glass. It re-forms from the contacts' *current* positions, which is
     * what makes that free of a jump.
     *
     * The survivor of a lift needs no swallowing, and that was measured rather
     * than assumed: `IDLE_ROW` has a `pointer-down` handler and nothing else,
     * so the stray moves and the stray lift reach an idle machine and are
     * silence. Its press happened before the gesture and cannot happen again.
     */
    if (event.pointerType === MULTI_TOUCH) {
      touchesNow.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
      if (gestureNow.current !== null) return;
      if (touchesNow.current.size >= 2) {
        beginGesture();
        return;
      }
    }

    /**
     * Pan, in both its spellings, and they differ only in the first line.
     *
     * A non-primary press has always panned and still does — unconditionally,
     * because a conditional pan is unpredictable (`docs/content/annotations.md` argues
     * it at length: right-drag would pan on empty canvas and not over a vertex).
     * What joins it is the hand, which is what gives a trackpad, a pen and a
     * finger the gesture a second mouse button used to be required for.
     *
     * **Before the read-only branch**, and that is the point of its position: a
     * viewer navigating a batch they may not edit is exactly who most needs to
     * pan, and a hand that only worked in edit mode would be a control that
     * disappears when the page goes quiet.
     */
    if (button !== "primary" || handNow()) {
      beginPan(event);
      return;
    }

    // A chip: its object is selected and the press ends here. The machine never
    // hears it, so no draw, move or resize can start from a chip, and nothing is
    // captured; the pane stays the target, so no commit can take the focus away.
    // `preventDefault` keeps the browser's own mousedown focus fixup out of it.
    if (chipsLive()) {
      const chip = chipUnder(event);
      if (chip !== null) {
        event.preventDefault();
        selectByChip(chip.request.id, modifiersOf(event));
        return;
      }
    }

    // Read-only: a primary press *selects* and does nothing else. It
    // never reaches the machine, so no drag state — a draw, a move, a resize, a
    // vertex drag — is reachable at all, which is a stronger guarantee than
    // gating each one. Selection is a read: it is what lets the panel name the
    // shape somebody is looking at, and it is the first half of the copy that
    // carries a box into a correction batch. The hit rule below is
    // `topmostAnnotationAt` with the body tolerance over the hidden-filtered
    // document — the same rule `viewerAffordanceAt` highlights with and the
    // same one the right-click menu resolves, so the highlight, the press and
    // the menu cannot disagree about what is "under" a point.
    if (readOnly) {
      const point = imagePoint(event);
      if (point === null) return;
      const hit = topmostAnnotationAt(
        annotationsInDrawOrder(withoutHidden(store.document, hiddenNow.current)),
        point,
        assetTolerances(viewNow.current.zoom).shape,
      );
      if (pickJoint(event, point, false)) return;
      if (posesNow.current?.selected != null) posesNow.current.onSelect(null);
      if (pickMask(point, hit !== null)) return;
      store.select(hit === null ? clearSelection() : selectOnly(hit.id));
      return;
    }

    const point = imagePoint(event);
    if (point === null) return;

    // Only under the select tool with nothing in progress, so a candidate never
    // takes a press meant for a drawing tool, the brush, a joint or a prompt point.
    if (
      proposals !== null &&
      onToggleProposal !== undefined &&
      !event.altKey &&
      suggestion === null &&
      tool === "select" &&
      interactionNow.current.type === "idle"
    ) {
      const hit = candidateAt(proposals, point, assetTolerances(viewNow.current.zoom).shape, maskCache);
      if (hit !== null) {
        onToggleProposal(hit);
        return;
      }
    }

    // The suggest mode: this press is a prompt point, and the machine hears
    // nothing at all. Placed after the pan branch so a secondary press still
    // pans — a person refining a suggestion needs to move around the picture —
    // and before the dispatch, because a press that reached the machine would
    // start drawing the very box the model is being asked for.
    //
    // A session with no handler swallows the press rather than falling through,
    // for the reason the prop's docstring gives.
    if (suggestion !== null) {
      // The stage surround is not the asset. The pane spans the whole viewport
      // on purpose (see the input surface's note below), so `point` here can be
      // negative or past the edge — which a *drag* wants, because "make the box
      // this big" survives leaving the picture, and which a prompt point cannot
      // use: there is nothing under the margin for a segmenter to segment. So
      // an out-of-frame press is dropped whole rather than clamped onto the
      // edge, and dropped **here**, before the host is told: a point the host
      // never hears about records no click, sends no request and moves no
      // preview, which is one guarantee instead of three.
      //
      // Asked in asset pixels rather than in screen ones, so zoom and pan are
      // already accounted for by `imagePoint` and there is no second transform
      // to keep in step with the first.
      if (!withinBounds(point, asset)) return;
      if (routedPick({ kind: "suggest", suggestion }, event, point)) return;
      // After an empty or refused detection a click is a point again.
      if (isDetection(suggestion) && suggestion.status !== "none" && suggestion.status !== "refused") {
        const choice = event.altKey ? null : choiceAt(suggestion, point, assetTolerances(viewNow.current.zoom).shape);
        if (choice !== null) onToggleSuggestion?.(choice);
        return;
      }
      onSuggestPoint?.(point, event.altKey ? "negative" : "positive");
      return;
    }

    if (poses !== null && poseDragNow.current === null && interactionNow.current.type === "idle") {
      if (tool === "keypoints") {
        if (pickJoint(event, point, true)) return;
        if (routedPick({ kind: "keypoints", placing: poses.placing === true }, event, point)) return;
        // The surround is not the image: a joint is placed only on it.
        if (poses.onPlace !== null && withinBounds(point, asset)) poses.onPlace(point);
        return;
      }
      if (tool === "select") {
        const target = resolveTarget(
          {
            document: withoutHidden(store.document, hiddenNow.current),
            selection: store.selection,
            tolerances: assetTolerances(viewNow.current.zoom),
          },
          point,
        );
        // A selected shape's own grips stay the shape's; a joint wins everywhere else.
        const grip = target.kind === "handle" || target.kind === "vertex" || target.kind === "rotate";
        if (!grip && pickJoint(event, point, true)) return;
        if (poses.selected !== null) poses.onSelect(null);
      }
    }

    if (masks !== null && maskStrokeNow.current === null) {
      if (tool === "mask") {
        if (routedPick({ kind: "mask" }, event, point)) return;
        beginBrush(event, point);
        return;
      }
      if (tool === "select" && interactionNow.current.type === "idle") {
        const target = resolveTarget(
          {
            document: withoutHidden(store.document, hiddenNow.current),
            selection: store.selection,
            tolerances: assetTolerances(viewNow.current.zoom),
          },
          point,
        );
        if (pickMask(point, target.kind !== "empty")) return;
      }
    }

    dispatch({ type: "pointer-down", point, button, modifiers: modifiersOf(event) });
    // After the dispatch, and only for a drag — see the note above.
    if (DRAG_STATES.has(interactionNow.current.type)) {
      event.currentTarget.setPointerCapture(event.pointerId);
    }
  }

  /** The first two fingers down become the gesture, and a drag pan yields to it. */
  function beginGesture(): void {
    const down = [...touchesNow.current.entries()];
    const first = down[0];
    const second = down[1];
    if (first === undefined || second === undefined) return;
    // A second finger means a pinch: the first finger's dab is not a stroke.
    finishBrush("cancel");
    finishJointDrag("cancel");
    if (interactionNow.current.type !== "idle") dispatch({ type: "pointer-cancel" });
    panNow.current = null;
    gestureNow.current = {
      ids: [first[0], second[0]],
      at: [
        [first[1].x, first[1].y],
        [second[1].x, second[1].y],
      ],
    };
  }

  /**
   * One frame of a two-finger gesture: the scale and the drift, applied together.
   *
   * The order is the one `pinchBetween` documents — translate by the centroid's
   * travel, then scale about where the centroid ended — and it is what keeps
   * whatever was between the fingers between the fingers. The other way round
   * scales about a point that has not moved yet, and the picture slides out from
   * under the gesture.
   *
   * A gesture whose two fingers are not both still down does nothing, and still
   * swallows the event — `handlePointerDown` says why it outlives them.
   */
  function moveGesture(): void {
    const gesture = gestureNow.current;
    const pane = paneRef.current;
    if (gesture === null || pane === null) return;
    const a = touchesNow.current.get(gesture.ids[0]);
    const b = touchesNow.current.get(gesture.ids[1]);
    if (a === undefined || b === undefined) return;
    const at = [
      [a.x, a.y],
      [b.x, b.y],
    ] as const;
    const pinch = pinchBetween(gesture.at, at);
    gestureNow.current = { ids: gesture.ids, at };
    const rect = pane.getBoundingClientRect();
    applyViewport(
      zoomAbout(
        panBy(viewNow.current, pinch.dx, pinch.dy),
        pinch.factor,
        pinch.centroidX - rect.left,
        pinch.centroidY - rect.top,
      ),
    );
  }

  function handlePointerMove(event: ReactPointerEvent<HTMLDivElement>): void {
    if (event.pointerType === MULTI_TOUCH && touchesNow.current.has(event.pointerId)) {
      touchesNow.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
    }
    if (gestureNow.current !== null) {
      moveGesture();
      return;
    }
    const panning = panNow.current;
    if (panning !== null) {
      applyViewport(panBy(viewNow.current, event.clientX - panning.x, event.clientY - panning.y));
      panNow.current = { x: event.clientX, y: event.clientY };
      return;
    }
    const point = imagePoint(event);
    if (point === null) return;
    reportHover(point);
    if (maskStrokeNow.current !== null) {
      extendBrush(event);
      return;
    }
    if (poseDragNow.current !== null) {
      dragJoint(point);
      return;
    }
    setChipHotId(chipsLive() ? (chipUnder(event)?.request.id ?? null) : null);
    dispatch({ type: "pointer-move", point });
  }

  /**
   * A finger left the glass. Below two contacts there is no gesture.
   *
   * Answers whether this lift belonged to one and should therefore reach
   * nothing else — the lift that ends it included, because the alternative is
   * dispatching a `pointer-up` for a press the machine was told to cancel.
   */
  function releaseTouch(event: ReactPointerEvent<HTMLDivElement>): boolean {
    if (event.pointerType !== MULTI_TOUCH) return false;
    touchesNow.current.delete(event.pointerId);
    if (gestureNow.current === null) return false;
    if (touchesNow.current.size < 2) gestureNow.current = null;
    return true;
  }

  function handlePointerUp(event: ReactPointerEvent<HTMLDivElement>): void {
    if (releaseTouch(event)) return;
    if (panNow.current !== null) {
      panNow.current = null;
      setPanning(false);
      return;
    }
    if (maskStrokeNow.current !== null) {
      extendBrush(event);
      finishBrush("commit");
      return;
    }
    if (poseDragNow.current !== null) {
      const point = imagePoint(event);
      if (point !== null) dragJoint(point);
      finishJointDrag("commit");
      return;
    }
    const button = pointerButton(event.button);
    if (button === null) return;
    const point = imagePoint(event);
    if (point === null) return;
    dispatch({ type: "pointer-up", point, button, modifiers: modifiersOf(event) });
  }

  function handlePointerCancel(event?: ReactPointerEvent<HTMLDivElement>): void {
    if (event !== undefined) releaseTouch(event);
    panNow.current = null;
    setPanning(false);
    // An interrupted stroke keeps what was painted, as a lifted one does.
    finishBrush("commit");
    finishJointDrag("commit");
    dispatch({ type: "pointer-cancel" });
  }

  /**
   * Capture taken away without a `pointercancel`. A normal release loses capture
   * too, after `pointerup` has already returned the machine to idle, so only a
   * drag still in flight hears it.
   */
  function handleLostPointerCapture(): void {
    if (DRAG_STATES.has(interactionNow.current.type)) dispatch({ type: "pointer-cancel" });
  }

  /**
   * The root lost the focus: everything the pointer and the keyboard were
   * holding is let go of.
   *
   * A held `Space` most of all. Its keyup lands in whatever took the focus and
   * never here, so without this the hand survives a window switch with nothing
   * on screen to say why the canvas has stopped drawing.
   */
  function handleBlur(): void {
    touchesNow.current.clear();
    gestureNow.current = null;
    setSpaceHold(false);
    handlePointerCancel();
  }

  function handleContextMenu(event: ReactMouseEvent<HTMLDivElement>): void {
    // A secondary-button drag pans; without this it also opens the browser's menu.
    event.preventDefault();
    if (onAnnotationMenu === undefined) return;
    // A chip names its object: its menu is that object's.
    const chip = chipUnder(event);
    if (chip !== null) {
      onAnnotationMenu(chip.request.id, { clientX: event.clientX, clientY: event.clientY });
      return;
    }
    const point = imagePoint(event);
    if (point === null) return;
    // The same document the machine is given — hidden shapes filtered out — and
    // the same body tolerance `resolveTarget` answers a press with, so what a
    // right-click hits and what a left-click would have selected are one rule.
    const hit = topmostAnnotationAt(
      annotationsInDrawOrder(withoutHidden(store.document, hiddenNow.current)),
      point,
      assetTolerances(viewNow.current.zoom).shape,
    );
    if (hit !== null) onAnnotationMenu(hit.id, { clientX: event.clientX, clientY: event.clientY });
  }

  function handleDoubleClick(event: ReactMouseEvent<HTMLDivElement>): void {
    // A double-click inserts a vertex; read-only input never reaches the machine.
    if (readOnly) return;
    // Both presses were a chip's, so the double-click is too: it inserts no
    // vertex into an edge that happens to run under the chip.
    if (chipsLive() && chipUnder(event) !== null) return;
    const point = imagePoint(event);
    if (point === null) return;
    // The browser's own double-click window. `events.ts`: core owns no timer, and
    // v1's 350 ms `Date.now()` window was a workaround for capture killing this
    // event — which conditional capture above is what removes.
    dispatch({ type: "double-click", point, modifiers: modifiersOf(event) });
  }

  // Memoized so the empty case stays identity and `AnnotationLayer` keeps bailing
  // out — see `visibility.ts`. Two projections, because the machine reads the
  // committed document and the canvas draws the rendered one.
  const visibleCommitted = useMemo(
    () => withoutHidden(snapshot.document, hiddenIds),
    [snapshot.document, hiddenIds],
  );
  const visibleRendered = useMemo(
    () => withoutHidden(snapshot.rendered, hiddenIds),
    [snapshot.rendered, hiddenIds],
  );
  const visibleKeypoints = useMemo(
    () => (keypoints === undefined ? undefined : keypointsWithoutHidden(keypoints, hiddenIds)),
    [keypoints, hiddenIds],
  );

  /**
   * Where the pointer is **for the tools**, which is nowhere while the hand is on.
   *
   * `hover` is one piece of state with two readers — the affordance below and the
   * crosshair further down — and the hand used to reach neither. It was applied to
   * the *cursor* alone, which made it a cursor rather than a mode: a raised hand
   * still lit the grip under the pointer and still drew the drawing guides across
   * the picture, both of them offers the very next press cannot keep, because
   * `handlePointerDown` answers that press with a pan before the machine or the
   * suggest branch hears it.
   *
   * So the mode is spent once, here, on the state both readers derive from. A hand
   * that had to be remembered at each render site is a hand that would be
   * forgotten at the next one — this is the third such site to be found and there
   * is no reason to think it is the last.
   *
   * `hover` itself keeps tracking, deliberately: putting the hand down restores
   * the crosshair and the highlight where the pointer already is, with no move
   * needed to wake them.
   */
  const pointing = hand ? null : hover;
  // A chip under the pointer is its shape's body, and says it can be pressed.
  const chipHot = pointing !== null && interaction.type === "idle" && suggestion === null ? chipHotId : null;

  const affordance =
    pointing === null
      ? { cursor: "default" as const, hot: NO_TARGET }
      : chipHot !== null
        ? { cursor: "pointer" as const, hot: { kind: "body" as const, id: chipHot } }
      : readOnly
        ? // The viewer's answer: `default` everywhere — no cursor may
          // promise a move that cannot happen — with the hot body kept, because
          // a highlight aids the one gesture a viewer has, which is selecting.
          viewerAffordanceAt(
            { document: visibleRendered, selection: snapshot.selection, tolerances },
            pointing,
          )
        : affordanceAt(
            interaction,
            // Built from what is **rendered**, where the machine's context is the
            // committed document — `affordance.ts` states that asymmetry.
            { document: visibleRendered, selection: snapshot.selection, tolerances },
            tool,
            pointing,
          );
  const hotBodyId = affordance.hot.kind === "body" ? affordance.hot.id : null;

  const skipId = editedId(interaction);
  // A preview no single edited shape carries — a host's staged preview while idle, or
  // a multi-selection drag — is drawn by the committed layer from what is rendered.
  const drawsStaged =
    snapshot.preview !== null && (interaction.type === "idle" || (interaction.type === "moving" && interaction.group !== undefined));
  const edited =
    skipId === null
      ? null
      : paintAnnotation(visibleRendered, snapshot.selection, skipId, hotBodyId);
  const highlightedVertex = paintHighlightedVertex(visibleRendered, snapshot.highlightedVertex);

  const declared =
    activeClass === null ? undefined : schema.classes.find((row) => row.name === activeClass);
  const drawColor = activeClass === null ? "#8a8a93" : classColor(declared, activeClass);

  // The session's own class rather than `activeClass`: they agree today, because
  // arming the tool activates a class that can hold a suggestion — but the
  // session captured its class at arming time, the way `drawing-bbox` captures
  // its `labelClass` at the press, and the preview must be labelled with what it
  // will actually be written as.
  //
  // Memoized, unlike the rest of this render's projections, because the tag
  // layer takes it and is `memo`'d: a fresh list on every pointer-move would
  // re-run the tags' layout on every pointer-move. The session moves only when
  // the host's state does, so this holds still through a hover and a drag.
  const painted = useMemo(
    () =>
      suggestion === null
        ? EMPTY_SUGGESTIONS
        : paintSuggestions(
            suggestion,
            schema.classes.find((row) => row.name === suggestion.labelClass),
            focusedSuggestion,
          ),
    [suggestion, schema, focusedSuggestion],
  );
  const paintedProposals = useMemo(
    () => (proposals === null ? EMPTY_PROPOSALS : paintProposals(proposals, schema.classes)),
    [proposals, schema],
  );
  const paintedPreviews = useMemo(
    () => (previews === null || previews.length === 0 ? EMPTY_PROPOSALS : paintPreviews(previews, schema.classes)),
    [previews, schema],
  );
  // Where every chip goes, decided once at the stepped zoom: the tag layer draws
  // it and the pane hit-tests it, so a chip is pressed exactly where it is shown.
  // Memoized over what the tag layer's `memo` was over, so a pointer-move — and a
  // wheel notch inside a step — makes no new plan.
  const steppedZoom = layoutZoom(view.zoom);
  const plan = useMemo(
    () =>
      tagPlan(
        {
          document: snapshot.document,
          selection: snapshot.selection,
          hiddenIds,
          skipId,
          suggestions: painted,
          overlay: overlay3d,
        },
        steppedZoom,
      ),
    [snapshot.document, snapshot.selection, hiddenIds, skipId, painted, overlay3d, steppedZoom],
  );
  // The hot grip's or vertex's own shape, so the promise is ringed in its
  // class colour. Only for a target that is a part of a shape.
  const hotShapeId = affordance.hot.kind === "empty" || affordance.hot.kind === "body" ? null : affordance.hot.id;
  const hotColor =
    hotShapeId === null ? undefined : paintAnnotation(visibleRendered, snapshot.selection, hotShapeId, null)?.color;

  return (
    <div
      ref={rootRef}
      className={className}
      data-testid="annotator-root"
      role="application"
      aria-label="Annotation canvas"
      // (2) A div receives a keydown only when it can hold focus.
      tabIndex={0}
      aria-keyshortcuts={ariaKeyshortcuts(registry.keys())}
      onKeyDown={handleKeyDown}
      onKeyUp={handleKeyUp}
      // A window blur or a click on host chrome interrupts a *drag*; a
      // click-by-click polygon session survives it, which is `machine.ts`'s
      // deliberate `pointer-cancel` asymmetry doing real work here.
      onBlur={handleBlur}
      style={{ position: "relative", width: "100%", height: "100%", outline: "none" }}
    >
      <div
        ref={paneRef}
        data-testid="annotator-pane"
        style={{
          position: "absolute",
          inset: 0,
          overflow: "hidden",
          touchAction: "none",
          // A double-click is a gesture here — it inserts a vertex — and it is
          // also the browser's select-a-word gesture. Without this, inserting
          // leaves a live text range over the label chips, and the very next
          // press drags *that selection* instead: Chromium raises `dragstart`
          // on this div and swallows the pointer stream, so the vertex somebody
          // just created will not move until a click elsewhere collapses the
          // range. `draggable={false}` on the image does not reach this — a
          // selection drag is not an image drag — and preventing the default on
          // `dblclick` is too late, because the range is made on mousedown.
          userSelect: "none",
          // Never a busy cursor while a suggest is out: the panel is the one
          // place a wait is reported, and a spinner riding the pointer over the
          // picture read as the machine having hung (#557).
          //
          // The hand overrides it outright rather than being folded into
          // `affordance.ts`. `Cursor` is a closed union of eight, all of them
          // answers to "what is under the pointer" — and the hand is not about
          // what is under the pointer at all, so a ninth member would be a
          // different question wearing the same type. Grab and grabbing are also
          // the one pair a browser has a convention for, and honouring it costs
          // one ternary here against a widened union and a widened hit test
          // there.
          cursor: hand ? (panning ? "grabbing" : "grab") : affordance.cursor,
        }}
        // (7) The input surface, and the only one. It spans the whole viewport,
        // so a press in the margin around the picture reaches the machine with the
        // negative or past-the-edge coordinate it deserves; and it is a <div> no
        // commit detaches, which is what keeps the focus rule true by construction
        // rather than by luck.
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerCancel}
        onLostPointerCapture={handleLostPointerCapture}
        // The pane's edge, not the picture's: leaving the image is still hovering
        // the stage, and the crosshair should follow the pointer out into the
        // margin rather than vanish at the boundary.
        onPointerLeave={() => {
          reportHover(null);
          setChipHotId(null);
        }}
        onDoubleClick={handleDoubleClick}
        onContextMenu={handleContextMenu}
      >
        <div
          style={{
            position: "absolute",
            width: asset.width,
            height: asset.height,
            transformOrigin: "0 0",
            transform: `translate(${view.panX}px, ${view.panY}px) scale(${view.zoom})`,
            // Inert too, so the pane really is the *only* hit target rather than
            // merely the only element carrying handlers. Everything below still
            // bubbles to it, but "one input surface" is then a fact a test can
            // read off `elementFromPoint` instead of a claim in a comment.
            pointerEvents: "none",
            // Every screen-pixel size the committed document draws with, published
            // once here for the whole subtree to inherit. This is the only
            // place a zoom change has to be written: without it, `zoom` is an input
            // to every shape and one wheel notch rewrites four attributes on each
            // of them. The stage was already the element a zoom writes to, so this
            // rides along on a style update that was happening anyway.
            ...stageScreenSizes(view.zoom),
          }}
        >
          <img
            src={imageSrc}
            onLoad={(event) => {
              // React always calls the handler from the most recently committed
              // render, never the one attached when this particular `load` was
              // queued — so both checks below compare the latest `imageSrc`
              // against itself on a live instance whose source changed twice in
              // a row before the first `load` fired, and cannot by themselves
              // refuse a stale event delivered after such a change. No caller
              // does this today: every host switches assets by unmounting this
              // component (the effect below covers that), and a delayed load
              // for an abandoned request is a case browsers do not dispatch —
              // they fire `load`/`error` only for an image element's current
              // request. A future host that mutates `imageSrc` on a live
              // instance without remounting should re-examine this before
              // relying on it.
              const image = event.currentTarget;
              if (imageSrcNow.current !== imageSrc || image.getAttribute("src") !== imageSrc) return;
              onImageReady?.(
                createDecodedAssetImage(
                  image,
                  imageSrc,
                  imageGeneration.current,
                  () => imageGeneration.current,
                ),
              );
            }}
            alt=""
            aria-hidden="true"
            // Named so the pixelated-at-depth rule is asserted against the
            // image layer itself rather than against whichever element a
            // positional selector happens to reach.
            data-testid="annotator-image"
            draggable={false}
            width={asset.width}
            height={asset.height}
            style={{
              display: "block",
              pointerEvents: "none",
              userSelect: "none",
              // Honest pixels past `PIXELATED_ABOVE_ZOOM`: deep zoom shows
              // the asset's real sampling grid instead of gradients the browser
              // invented between the pixels somebody zoomed in to look at. The
              // image layer only — the `<svg>` below is untouched by this.
              imageRendering: imageRenderingAt(view.zoom),
            }}
          />
          {depth != null && <DepthLayer depth={depth} />}
          {masks !== null && (
            <MaskLayer
              store={masks.store}
              selectedId={masks.selectedId}
              hiddenIds={masks.hiddenIds}
              opacity={masks.opacity}
              cache={maskCache}
              zoom={view.zoom}
              handle={maskLayerRef}
            />
          )}
          <svg
            data-testid="annotator-canvas"
            width={asset.width}
            height={asset.height}
            viewBox={`0 0 ${asset.width} ${asset.height}`}
            // Inert, like the two layers inside it: the pane is the
            // input surface, and an element that cannot be a hit target cannot
            // take the focus with it when a press removes what is drawn on it.
            // Its *geometry* is unchanged and load-bearing — `e2e/_frame.ts`
            // measures the asset rect on screen by reading this box.
            style={{ position: "absolute", inset: 0, pointerEvents: "none" }}
          >
            {overlay3d !== undefined && (
              <Overlay3DLayer labels={overlay3d} schema={snapshot.document.schema} />
            )}
            {visibleKeypoints !== undefined && (
              <KeypointLayer labels={visibleKeypoints} classes={snapshot.document.schema.classes} zoom={view.zoom} />
            )}
            <AnnotationLayer
              committed={drawsStaged ? visibleRendered : visibleCommitted}
              selection={snapshot.selection}
              skipId={skipId}
              hotId={hotBodyId}
              zoom={view.zoom}
              handles={!readOnly}
            />
            {poses !== null && (
              <PoseLayer
                store={poses.store}
                selected={poses.selected}
                hiddenIds={poses.hiddenIds}
                zoom={view.zoom}
                hint={
                  tool === "keypoints" && hover !== null && poses.onPlace !== null && poses.placingName != null
                    ? { at: hover, text: poses.placingName }
                    : null
                }
              />
            )}
            <TransientLayer
              edited={edited}
              state={interaction}
              hot={affordance.hot}
              {...(hotColor === undefined ? {} : { hotColor })}
              drawColor={drawColor}
              zoom={view.zoom}
              closeRing={tolerances.closePolygon}
              crosshair={tool === "select" ? null : pointing}
              asset={asset}
              suggestions={painted}
              proposals={paintedProposals}
              previews={paintedPreviews}
              highlightedVertex={highlightedVertex}
              {...(suggestion === null ? {} : { promptPoints: suggestion.points })}
            />
            {brushInHand && hover !== null && activeClass !== null && masks.brush !== null && (
              <MaskBrushCursor
                at={hover}
                diameter={masks.brush.diameter}
                color={classColor(schema.classes.find((one) => one.name === activeClass), activeClass)}
                erasing={masks.brush.mode === "erase"}
              />
            )}
          </svg>
          {/* The tags — HTML beside the picture, inert and screen-sized through
              `--vs-tag-scale`. Fed the committed document like the layer that
              must sit still through a drag, and for the same reason, and the
              plan the pane hit-tests, so the two cannot disagree. */}
          <ShapeTags
            document={snapshot.document}
            selection={snapshot.selection}
            hiddenIds={hiddenIds}
            skipId={skipId}
            // Stepped, so a notch inside a step leaves the layer's props — and
            // its `memo` — alone. `layoutZoom` says what that was measured at.
            zoom={steppedZoom}
            suggestions={painted}
            overlay={overlay3d}
            hotId={hotBodyId}
            plan={plan}
          />
        </div>
      </div>
    </div>
  );
}

/**
 * The bound chords, in the spelling ARIA asks for.
 *
 * Read off the live registry rather than restated, so a host's overrides are
 * announced and an unbound chord is not. `mod` is spelled `Control` because ARIA
 * has no platform-relative modifier and `Control` is the more common half.
 */
function ariaKeyshortcuts(chords: Iterable<string>): string {
  return [...chords]
    .map((chord) =>
      chord
        .split("+")
        .map((part) => (part === "mod" ? "Control" : part))
        .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
        .join("+"),
    )
    .join(" ");
}

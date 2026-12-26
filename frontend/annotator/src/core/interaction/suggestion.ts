/**
 * The suggest gesture's state: points placed, an answer pending, a preview
 * showing — and none of it in the document or in the command log.
 *
 * ## Why this is beside `machine.ts` and not inside it
 *
 * `InteractionState` is what the *pointer* is in the middle of, and `machine.ts`
 * types its table as total over that union: every state owes a row, and every row
 * answers a pointer event synchronously. A suggestion is neither. It outlives the
 * press that asked for it, it is resolved by a server rather than by a
 * pointer-up, and it survives pointer-cancel, blur and a hundred pointer-moves.
 * A variant there would have to answer eight events it has no opinion about, and
 * the one event it *does* care about — an answer arriving — is not a pointer
 * event at all.
 *
 * So it is a second, small state machine living beside the first, in the same
 * directory for the same reason: interaction state that is not document state.
 * `AnnotatorCanvas` holds `InteractionState` in a `useState` and this is held the
 * same way, one layer further out — see "who holds it" below.
 *
 * ## Nothing here is in the undo stack, and that is structural rather than a rule
 *
 * The only way into `AnnotatorStore` is an `Effect`, and this module produces
 * none. It cannot add, stage, replace or commit; it has no store, no
 * `IdFactory` and no `Annotation`. Accepting is a separate, ordinary
 * `draftAnnotation` + `add`, which is one history entry like any other drawn
 * shape — `acceptedAnnotation` below is that one function, and it is the only
 * thing here that has ever heard of the document.
 *
 * Escape is the preview's undo, and it is `cleared()`: a pure transition back to
 * armed-with-nothing. `canUndo` never moves for a suggestion nobody accepted.
 *
 * ## Two producers, and only detection is plural
 *
 * A point prompt is about one object and answers at most one shape. Several
 * independent objects are asked for deliberately, with {@link detecting}: the
 * session's `source` becomes `"detection"`, its points are dropped, and the
 * answer is every instance a text-detection model found for the class. In a
 * detection session a click chooses a candidate rather than placing a point.
 *
 * Which candidates are kept is `chosen`, one flag per shape: every shape of a
 * fresh answer starts chosen but a detected one already labeled, {@link withChoice} flips one, and
 * {@link acceptedAnnotations} writes only the chosen ones. The rest are discarded
 * with the session — nothing unchosen is ever written, and accepting with nothing
 * chosen is not acceptance at all ({@link isAcceptable}).
 *
 * ## Who holds it, and why not the adapter
 *
 * The **host** holds it. `AnnotatorCanvas` deliberately never fetches anything
 * ("the adapter never fetches anything, which is the 'no HTTP' half of the
 * embeddable contract"), and every transition here except `withPoint` is driven
 * by a response. A canvas holding this state would need a channel to ask for the
 * answer and a second to receive it, which is a host prop in both directions and
 * an extra copy of the state in between.
 *
 * What the adapter does own is the two things it is uniquely able to do: turning
 * a client position into an asset pixel, and drawing the preview. Both take the
 * state as a prop.
 *
 * ## `serial`, and the answer that arrives too late
 *
 * Clicks refine, so a second click leaves while the first answer is still in
 * flight — and a slow first answer landing after a fast second one would replace
 * a three-point preview with a one-point one. Every ask stamps a serial, and
 * `answered`/`refused` drop anything that does not name the current one.
 *
 * It is a plain counter rather than a timestamp because `Date.now` is a host
 * global this package cannot name, and because a counter is what makes a test
 * assert staleness by construction instead of by sleeping.
 *
 * ## What the server is asked, and what it is not
 *
 * The **accumulated** points go every time, never a diff: the route is stateless
 * by design, so "the model already knows about my first click" is not a thing
 * that can be true. `promptOf` is the projection, and it is here rather than in
 * the host so that the ordering rule — positives and negatives in the order they
 * were placed, each list on its own — has one owner.
 *
 * ## The class can move under a session, and the session survives it
 *
 * Discarding the mode whenever the active class moves reads as consistent —
 * moving the active class is how this build spells switching tools — and in use it
 * is wrong: arming the tool is a decision about how to work, and picking the class
 * to work on is the next thing somebody does. A session ends when the user puts
 * the tool away or the asset changes, and a class switch is neither.
 *
 * {@link withClass} is that whole rule, and it is one function because the three
 * readings are one transition:
 *
 * - **Nothing pending.** The class is swapped in; the next click asks under it.
 * - **A preview showing.** It is discarded with the clicks that produced it. It
 *   was answered under the old class's `allowed_geometries`, so accepting it
 *   under the new one could write a shape that class does not admit — the same
 *   argument that decides which classes may be asked in the first place.
 * - **A class that can hold nothing** — a tag, a path. The session **parks**:
 *   `labelClass` is `null`, no click is diverted, and the armed intent is kept so
 *   that returning to a class which can hold an answer picks up where it left
 *   off. Parking rather than disarming is what stops a capability disappearing
 *   without a sentence (principle 9); the sentence itself is the host's.
 *
 * The serial keeps counting across all three, for `cleared`'s reason: an answer
 * to the ask that was in flight when the class moved must not repaint a preview
 * that belongs to a class nobody is on any more.
 */

import { geometryContains } from "../geometry/hitTest";
import { DEFAULT_TOLERANCE, polygonAt } from "../geometry/simplify";
import { classNamed } from "../state/document";
import type { AnnotationDocument } from "../state/document";
import type { IdFactory } from "../ids";
import type { Annotation, AnnotationSchema, Geometry, GeometryType, LabelClass, Point, SuggestionClaim } from "../types";
import { sameGeometry } from "./clipboard";
import { draftAnnotation } from "./draft";
import { toolForClass } from "./tool";
import type { Tool } from "./tool";

/**
 * The kinds a segmenter's answer can be narrowed into, and therefore the classes
 * the tool is offered for (D3).
 *
 * A mask becomes an outline or its extent, and nothing else: a `polyline` is an
 * open path, and answering one from a closed region would be inventing a lane
 * out of a silhouette. A `classification_tag` has no coordinates at all.
 *
 * The server holds the same list from the other end — a region it cannot express
 * in the kinds it was given comes back as `region: null` — so this is what stops
 * the product asking a question whose only honest answer is "nothing".
 */
export const SUGGESTIBLE_GEOMETRY_TYPES = ["bbox", "polygon"] as const satisfies readonly GeometryType[];

/** One of the two kinds a suggestion can be answered in. */
export type SuggestibleGeometryType = (typeof SUGGESTIBLE_GEOMETRY_TYPES)[number];

/** Whether a class can hold anything a segmenter is able to propose. */
export function isSuggestibleClass(labelClass: LabelClass): boolean {
  return allowedGeometriesFor(labelClass).length > 0;
}

/**
 * The kinds the answer may come back in, for the class a suggestion will carry.
 *
 * The intersection of what the class accepts and what a segmenter can propose,
 * so a class taking boxes and polygons asks for both and lets the provider pick.
 * Ordered by `SUGGESTIBLE_GEOMETRY_TYPES` rather than by the class, so two
 * classes offering the same pair ask the route the same question.
 *
 * Empty for a class that can hold neither, which is the same fact
 * `isSuggestibleClass` reports and the reason the tool is not offered there.
 */
export function allowedGeometriesFor(
  labelClass: LabelClass,
): readonly SuggestibleGeometryType[] {
  return SUGGESTIBLE_GEOMETRY_TYPES.filter((kind) => labelClass.geometries.includes(kind));
}

/**
 * The kinds to ask for, narrowed to the shape the host is holding.
 *
 * {@link allowedGeometriesFor} answers what the class *can* hold. The server
 * prefers polygon whenever both are named, so a `{bbox, polygon}` class asked for
 * both comes back a polygon however the tool strip is set — somebody drawing
 * boxes gets outlines, with nothing on screen to say the tool was ignored.
 *
 * The resolution is {@link toolForClass}', which the strip and the row's lit chip
 * already read. Still within the field's contract: the kind asked for is one the
 * class admits.
 *
 * Falls back to the full intersection when the held tool is not a kind a
 * segmenter proposes — a box-and-lane class on the lane tool — since narrowing to
 * nothing would turn a working capability into an empty answer.
 */
export function suggestGeometriesFor(
  labelClass: LabelClass,
  preferred: Tool | null = null,
): readonly SuggestibleGeometryType[] {
  const allowed = allowedGeometriesFor(labelClass);
  const resolved = toolForClass(labelClass, preferred);
  const asked = allowed.find((kind) => kind === resolved);
  return asked === undefined ? allowed : [asked];
}

/**
 * The class a press on the suggest tool should arm, or `null` when this schema
 * has none.
 *
 * The tool strip's own rule, applied: a press activates the class that derives
 * the tool asked for, and a press whose tool is already reachable moves nothing.
 * So an active class that can already hold a suggestion is kept — swapping it for
 * the schema's first suggestible class would silently change what the next shape
 * is labelled, which is `ToolPalette`'s consequence (1) exactly.
 */
export function suggestClassFor(
  schema: AnnotationSchema,
  activeClass: string | null,
): string | null {
  const held = schema.classes.find((declared) => declared.name === activeClass);
  if (held !== undefined && isSuggestibleClass(held)) return held.name;
  return schema.classes.find(isSuggestibleClass)?.name ?? null;
}

/** Whether this schema can reach the tool at all — what the strip button asks. */
export function schemaCanSuggest(schema: AnnotationSchema): boolean {
  return schema.classes.some(isSuggestibleClass);
}

/**
 * The active class if a suggestion could be labelled with it, and `null` if not.
 *
 * What {@link withClass} is fed when the active class moves, so `null` is the
 * parked reading rather than an error: a schema that can suggest can still be
 * sitting on a class that cannot, and that is a state to describe rather than one
 * to prevent.
 *
 * Deliberately **not** {@link suggestClassFor}, which falls back to the schema's
 * first suggestible class. That fallback is right when somebody presses the tool
 * — they asked for it, so take them somewhere it works — and wrong here, where
 * they asked for a *class*: moving the active class out from under a person who
 * just picked one is the consequence `ToolPalette` refuses to have.
 */
export function suggestibleClassIn(
  schema: AnnotationSchema,
  activeClass: string | null,
): string | null {
  const held = schema.classes.find((declared) => declared.name === activeClass);
  return held !== undefined && isSuggestibleClass(held) ? held.name : null;
}

/** What a click told the model: this is the thing, or this is not the thing. */
export type Polarity = "positive" | "negative";

/** One click, in asset pixels, and what it meant. */
export interface PromptPoint {
  readonly point: Point;
  readonly polarity: Polarity;
}

/** What the model proposed, already narrowed to a kind the class can hold. */
export interface Suggestion {
  readonly geometry: Geometry;
  /** `null` when the model reported none — a real answer, not a missing field. */
  readonly confidence: number | null;
  /** The model that proposed it, carried onto the annotation if it is accepted. */
  readonly modelRef: string;
  /**
   * The outline this shape was reduced from, empty for a box and for a detection.
   *
   * What makes {@link withTolerance} arithmetic rather than a round trip. It is the
   * *same* points the server reduced, which matters because Douglas-Peucker is
   * not nested: a client starting from anything else could not be held to the
   * server's answer, and the server is what finally writes.
   */
  readonly contour: readonly Point[];
  /** The class a detection candidate was mapped to. Absent for a point answer. */
  readonly labelClass?: string;
  /** A detection candidate's id within its answer, stable for the session. Absent for a point answer. */
  readonly id?: string;
  /** The stored connection or the browser that answered, and how it was asked; absent where neither can be named. */
  readonly suggestedBy?: SuggestionClaim;
  /** An outline's own score from the segmenter, when a detector found it first. Never merged into `confidence`. */
  readonly maskConfidence?: number;
  /**
   * It restates a label the asset already holds. A detected one starts let go, and only
   * a choice by hand accepts it; a point answer stays chosen, because a person pointed at it.
   */
  readonly alreadyLabeled?: boolean;
}

/**
 * A setting the server says has some effect here. The wire's `parameters`.
 *
 * Open, because the wire's is: the contract declares this vocabulary one a
 * compatible release may add a member to, and a mirror that stayed closed would
 * refuse an answer the server is entitled to send. Nothing here switches on the
 * value — it is carried to whoever asks whether a given setting applies — so a
 * member this build cannot name costs a control nobody can render, and no more.
 */
export type SuggestParameter = "tolerance" | (string & {});

/** What an answer carries back, beside the shapes themselves. */
export interface Answer {
  readonly modelRef: string;
  readonly confidence: number | null;
  readonly suggestions: readonly Suggestion[];
  /**
   * Which settings the server says apply to the kind of shape this class holds.
   *
   * Read from the answer and never computed here. A client that worked out for
   * itself that a box has no use for the tolerance would be the second copy of a rule
   * the kernel already owns, free to drift the first time the rule changes.
   */
  readonly parameters: readonly SuggestParameter[];
  /** The labels on screen when it was asked for: what its `alreadyLabeled` marks are about. */
  readonly comparedWith?: AnnotationDocument;
}

/**
 * Where the session is.
 *
 * Five, and each is a different thing on screen: `idle` is an armed tool nobody
 * has clicked with, `asking` is a request in flight, `shown` has a preview,
 * `none` is a successful answer with nothing to propose, and `refused` is a
 * server refusal with prose to render.
 *
 * `none` is deliberately not folded into `idle`. They differ in exactly the way a
 * user cares about: one has been asked and answered, the other has not been
 * asked. Folding them would make a click on a patch of sky look like a click that
 * never happened.
 */
export type SuggestionStatus = "idle" | "asking" | "shown" | "none" | "refused";

/** The one setting, as it stands right now. Sent on every ask. */
export interface Adjustments {
  /** How far, in asset pixels, the outline may stray from the mask. */
  readonly tolerance: number;
}

/**
 * What a session starts with, and what the server means by "nothing was sent".
 *
 * The value is the kernel's own default, restated here because this package has
 * no HTTP and cannot read it from an answer that has not arrived; the fixture
 * holds the two to each other.
 */
export const DEFAULT_ADJUSTMENTS: Adjustments = {
  tolerance: DEFAULT_TOLERANCE,
};

/** What produced the shapes on screen: points placed by a person, or a detection. */
export type SuggestionSource = "points" | "detection";

/** The whole of a suggest session. `null`, in a host, is a tool that is not armed. */
export interface SuggestionState {
  /**
   * The class the accepted annotation will carry.
   *
   * `null` is a **parked** session: armed, but sitting on a class that can hold
   * nothing a segmenter proposes, so there is nothing to ask about. It is not an
   * absent value to be defaulted — see {@link withClass} and {@link isParked}.
   */
  readonly labelClass: string | null;
  /** Every click so far, in the order they were placed. */
  readonly points: readonly PromptPoint[];
  readonly status: SuggestionStatus;
  /**
   * The previews, when there are any. Kept across `asking` so they do not flicker.
   *
   * At most one for a point answer, any number for a detection. Accepting writes
   * the chosen ones in one history entry — see {@link acceptedAnnotations}.
   */
  readonly suggestions: readonly Suggestion[];
  /** Which producer the session is on. Back to `points` whenever it is cleared. */
  readonly source: SuggestionSource;
  /**
   * Whether each of `suggestions` will be written on accept, index for index.
   * Every shape of a fresh answer starts chosen, but a detected one already labeled.
   */
  readonly chosen: readonly boolean[];
  /** Where the setting stands. Sent on every ask, echoed by every answer. */
  readonly adjustments: Adjustments;
  /** Which settings the server says apply here. Empty until an answer arrives. */
  readonly parameters: readonly SuggestParameter[];
  /** What the server refused with, in prose. Non-null only while `refused`. */
  readonly refusal: string | null;
  /** The answer's {@link Answer.comparedWith}; see {@link withStandingMarks}. */
  readonly comparedWith?: AnnotationDocument | undefined;
  /** Which ask the state is waiting on — see the module note on staleness. */
  readonly serial: number;
}

/** What the route is sent: the accumulated points, split by what they meant. */
export interface Prompt {
  readonly positive: readonly Point[];
  readonly negative: readonly Point[];
}

/** A freshly armed session: this class, no points, nothing asked. */
export function armed(
  labelClass: string,
  adjustments: Adjustments = DEFAULT_ADJUSTMENTS,
): SuggestionState {
  return {
    labelClass,
    points: [],
    status: "idle",
    suggestions: [],
    source: "points",
    chosen: [],
    adjustments,
    parameters: [],
    refusal: null,
    serial: 0,
  };
}

/**
 * A click: one more point, and a new ask.
 *
 * The previous `suggestion` is **kept** while the next answer is in flight. A
 * refine click that blanked the canvas and then repainted it would flicker on
 * every press, and the shape on screen is still the best answer anyone has until
 * a better one arrives.
 *
 * A previous refusal is dropped, because it was about the ask that is now
 * superseded. A person who clicks again is retrying, and leaving the old sentence
 * up would make the retry look like it had failed too.
 */
export function withPoint(
  state: SuggestionState,
  point: Point,
  polarity: Polarity,
): SuggestionState {
  return {
    ...state,
    source: "points",
    points: [...state.points, { point, polarity }],
    status: "asking",
    refusal: null,
    serial: state.serial + 1,
  };
}

/** The points as the route wants them: two lists, each in placement order. */
export function promptOf(state: SuggestionState): Prompt {
  const positive: Point[] = [];
  const negative: Point[] = [];
  for (const placed of state.points) {
    (placed.polarity === "positive" ? positive : negative).push(placed.point);
  }
  return { positive, negative };
}

/**
 * An answer arrived. `null` is a successful answer with nothing to propose.
 *
 * A `serial` that is not the one being waited on is **dropped whole**, state
 * returned by identity — so a caller can compare with `toBe` and a slow first
 * answer cannot overwrite a fast second one.
 */
export function answered(state: SuggestionState, serial: number, answer: Answer): SuggestionState {
  if (serial !== state.serial) return state;
  const parameters = answer.parameters;
  if (answer.suggestions.length === 0) {
    // The controls survive an empty answer, which is the whole of how somebody
    // adjusts their way back out of one.
    return { ...state, status: "none", suggestions: [], chosen: [], parameters, refusal: null };
  }
  return {
    ...state,
    status: "shown",
    suggestions: answer.suggestions,
    chosen: answer.suggestions.map((one) => !isDetection(state) || one.alreadyLabeled !== true),
    parameters,
    comparedWith: answer.comparedWith,
    refusal: null,
  };
}

/**
 * The ask refused. The prose is the server's; this module invents no sentences.
 *
 * The stale preview goes with it. A refusal beside a shape from two clicks ago
 * would invite somebody to accept a suggestion the points on screen no longer
 * describe.
 */
export function refused(
  state: SuggestionState,
  serial: number,
  prose: string,
): SuggestionState {
  if (serial !== state.serial) return state;
  return { ...state, status: "refused", suggestions: [], chosen: [], refusal: prose };
}

/**
 * Escape: the preview's undo.
 *
 * Back to armed-with-nothing rather than off, and the serial **keeps counting**.
 * A cleared session is still a session, and an answer to the ask that was in
 * flight when Escape was pressed must not be able to repaint the preview that was
 * just discarded — which is exactly what resetting the serial to zero would
 * allow the next click to do.
 */
export function cleared(state: SuggestionState): SuggestionState {
  return {
    ...state,
    points: [],
    status: "idle",
    suggestions: [],
    chosen: [],
    source: "points",
    refusal: null,
    // Moved, so an answer still in flight lands on a serial nobody is waiting on.
    serial: state.serial + 1,
  };
}

/**
 * Detect every instance of the session's class: a new ask, with no points.
 *
 * Whatever was on screen goes — clicks, a point preview, an earlier detection
 * and its choices — because the answer coming is about none of them. The serial
 * moves, so an answer to anything asked before cannot land on it. A parked
 * session has no class to detect and is returned **by identity**.
 */
export function detecting(state: SuggestionState): SuggestionState {
  if (isParked(state)) return state;
  return {
    ...state,
    source: "detection",
    points: [],
    status: "asking",
    suggestions: [],
    chosen: [],
    parameters: [],
    refusal: null,
    serial: state.serial + 1,
  };
}

/** Whether the session is a detection, where a click chooses rather than prompts. */
export function isDetection(state: SuggestionState): boolean {
  return state.source === "detection";
}

/**
 * The active class moved. The tool stays armed; what was pending does not.
 *
 * One function for the three readings the module note sets out — swap, discard,
 * park — because they are one transition over a different argument. A class that
 * did not actually move returns the state **by identity**, so a host can fold
 * this through unconditionally without a render or a discarded preview for a
 * re-selection of the class already held.
 *
 * `null` parks. Re-arming is this same call with a class that can hold an answer,
 * which is why nothing here remembers *which* class was parked from: the class a
 * parked session resumes on is the one the user has just picked, not the one they
 * left.
 */
export function withClass(state: SuggestionState, labelClass: string | null): SuggestionState {
  if (labelClass === state.labelClass) return state;
  return { ...cleared(state), labelClass };
}

/**
 * Whether the session is armed over a class that can hold nothing.
 *
 * The one thing a host must not do with a parked session is divert a press into
 * it: the class the user is on may still be drawable — a lane is a `polyline` —
 * and a tool that swallowed those presses would have stopped being parked and
 * started being broken.
 */
export function isParked(state: SuggestionState): boolean {
  return state.labelClass === null;
}

/** Whether there is anything for Escape to take back. */
export function hasPending(state: SuggestionState): boolean {
  return state.points.length > 0 || state.status !== "idle";
}

/** Whether a proposal is on screen to decide about, chosen or not. */
export function isProposed(state: SuggestionState): boolean {
  return state.status === "shown" && state.suggestions.length > 0;
}

/** How many of the shapes on screen accepting would write. */
export function chosenCount(state: SuggestionState): number {
  if (!isProposed(state)) return 0;
  return state.chosen.filter(Boolean).length;
}

/**
 * Whether Enter would commit something: a shown proposal with at least one shape
 * chosen. Accepting nothing is not an acceptance, so it is not offered.
 */
export function isAcceptable(state: SuggestionState): boolean {
  return chosenCount(state) > 0;
}

/**
 * One shape of a shown proposal chosen or let go — the canvas's click and the
 * bar's list both end here. Anything else returns the state **by identity**.
 */
export function withChoice(state: SuggestionState, index: number, chosen: boolean): SuggestionState {
  if (!isProposed(state) || index < 0 || index >= state.suggestions.length) return state;
  if (state.chosen[index] === chosen) return state;
  return { ...state, chosen: state.chosen.map((one, at) => (at === index ? chosen : one)) };
}

/**
 * The candidate a plain click lands on in a detection session, or `null`.
 *
 * Only a detection's candidates are chosen by clicking — however many there are,
 * so a lone candidate that was let go can be taken back. Over a point answer a
 * click refines. Walked backwards for `topmostAnnotationAt`'s reason: the last
 * drawn is on top. `tolerance` is in asset pixels, as every hit test's is.
 */
export function choiceAt(state: SuggestionState, point: Point, tolerance: number): number | null {
  if (!isDetection(state) || !isProposed(state)) return null;
  for (let index = state.suggestions.length - 1; index >= 0; index -= 1) {
    if (geometryContains(state.suggestions[index]!.geometry, point, tolerance)) return index;
  }
  return null;
}

/**
 * A different tolerance, applied here and now.
 *
 * **No request.** Each shape carries the contour it was reduced from, so this is
 * arithmetic — which is what lets `[` and `]` be held down. The server stays
 * authoritative: accepting asks again with these settings and writes what comes
 * back, and `tests/fixtures/simplification.json` holds the two to the same answer.
 *
 * A shape with no contour is left exactly as it is. That is a box, and the
 * tolerance has nothing to do to one — the same fact the server states by
 * leaving it out of `parameters` for a box class.
 *
 * **A coarse tolerance can leave a small shape with nothing, and that is
 * reversible.** The suggestions are kept when none of them survives, so a finer
 * tolerance re-derives the shape from the same contour; what the readers see is
 * gated on the status instead — {@link vertexCount} counts nothing and the
 * painter draws nothing while `none`.
 *
 * A tolerance that is already set returns the state **by identity**, so a host
 * can fold this through unconditionally without a render.
 */
export function withTolerance(state: SuggestionState, tolerance: number): SuggestionState {
  if (tolerance === state.adjustments.tolerance) return state;
  const adjustments = { ...state.adjustments, tolerance };
  if (state.status !== "shown" && state.status !== "none") return { ...state, adjustments };
  const kept = state.suggestions.flatMap((one, index) => {
    const reduced = resimplified(one, tolerance);
    return reduced === null ? [] : [{ one: reduced, chosen: state.chosen[index] === true }];
  });
  if (kept.length === 0) return { ...state, adjustments, status: "none" };
  // Each choice travels with its own shape, never with a position.
  return {
    ...state,
    adjustments,
    suggestions: kept.map((entry) => entry.one),
    chosen: kept.map((entry) => entry.chosen),
    status: "shown",
  };
}

function resimplified(one: Suggestion, tolerance: number): Suggestion | null {
  if (one.contour.length === 0) return one;
  const points = polygonAt(one.contour, tolerance);
  if (points === null) return null;
  const geometry = { ...one.geometry, type: "polygon", points } as Geometry;
  if (sameGeometry(geometry, one.geometry)) return one;
  return one.alreadyLabeled === true ? { ...one, geometry, alreadyLabeled: false } : { ...one, geometry };
}

/**
 * The session without the `alreadyLabeled` marks that `document` has moved under: a label
 * of the class was added, changed or removed since the ask. Only the mark goes; what is
 * chosen stays. Returned **by identity** while every mark stands.
 */
export function withStandingMarks(state: SuggestionState, document: AnnotationDocument): SuggestionState {
  if (!state.suggestions.some((one) => one.alreadyLabeled === true)) return state;
  if (state.comparedWith === undefined || sameLabels(state.comparedWith, document, state.labelClass)) return state;
  return {
    ...state,
    suggestions: state.suggestions.map((one) => (one.alreadyLabeled === true ? { ...one, alreadyLabeled: false } : one)),
  };
}

function sameLabels(before: AnnotationDocument, now: AnnotationDocument, labelClass: string | null): boolean {
  if (before.annotations === now.annotations) return true;
  const labelsIn = (document: AnnotationDocument): Annotation[] =>
    [...document.annotations.values()].filter((one) => one.label_class === labelClass);
  const held = labelsIn(before);
  return (
    held.length === labelsIn(now).length &&
    held.every((one) => {
      const kept = now.annotations.get(one.id);
      return kept !== undefined && kept.label_class === labelClass && sameGeometry(kept.geometry, one.geometry);
    })
  );
}

/**
 * How many vertices accepting would write, over the shapes still chosen. What
 * the counter reads.
 */
export function vertexCount(state: SuggestionState): number {
  if (state.status === "none") return 0;
  return state.suggestions.reduce(
    (total, one, index) =>
      total +
      (state.chosen[index] !== false && one.geometry.type === "polygon" ? one.geometry.points.length : 0),
    0,
  );
}

/**
 * The annotation an accepted suggestion becomes: an ordinary drawn shape,
 * carrying where it came from.
 *
 * Built on `draftAnnotation` rather than beside it, so a suggestion inherits the
 * class's attribute defaults, the document's asset and the provisional
 * `schema_version` exactly as a hand-drawn shape does — and so the two cannot
 * come to disagree about what a new annotation is. What it overrides is the three
 * fields that make it a model's proposal a human accepted (D4): `provenance`,
 * `model_ref` and `confidence`.
 *
 * `draftAnnotation` keeps its own `provenance: "human"` and its docstring's claim
 * that *"every caller is a gesture or a keystroke"* stays true: this is a
 * keystroke, and the acceptance is the human act the provenance records.
 *
 * Only the **chosen** shapes, in the answer's order; the others are never
 * written. Empty when there is nothing to accept, so a caller cannot commit a
 * preview that is not showing or one with nothing chosen. The class is looked up
 * only to fail honestly: a schema that lost the class mid-session has nothing to
 * write.
 */
/** The chosen suggestions, in the answer's order: what {@link acceptedAnnotations} writes, one for one. */
export function chosenSuggestions(state: SuggestionState): readonly Suggestion[] {
  return state.suggestions.filter((_, index) => state.chosen[index] === true);
}

export function acceptedAnnotations(
  document: AnnotationDocument,
  state: SuggestionState,
  mint: IdFactory,
): readonly Annotation[] {
  if (!isAcceptable(state)) return [];
  // A parked session cannot reach `shown`, so this is unreachable by the state
  // machine — and it is the guarantee, not a formality: nothing may be written
  // without a class, whatever a caller believes about how it got here.
  if (state.labelClass === null) return [];
  const labelClass = state.labelClass;
  if (classNamed(document, labelClass) === undefined) return [];
  const chosen = chosenSuggestions(state);
  // A candidate mapped to a class other than the session's was answered for a
  // question nobody on screen asked, so nothing is written rather than part of it.
  if (chosen.some((one) => one.labelClass !== undefined && one.labelClass !== labelClass)) return [];
  return chosen.map((one) => ({
    ...draftAnnotation(document, labelClass, one.geometry, mint),
    provenance: "model" as const,
    model_ref: one.modelRef,
    confidence: one.confidence,
  }));
}

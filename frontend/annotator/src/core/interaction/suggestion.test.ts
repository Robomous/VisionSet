/**
 * The suggest session, driven directly — no store, no adapter, no DOM.
 *
 * The lifecycle claims D4 makes are the subject: a preview replaced by a refine,
 * discarded by Escape, and accepted into exactly one annotation carrying where it
 * came from. The two that are structural rather than behavioural — nothing enters
 * the command log, nothing enters the document — are asserted here against a real
 * `AnnotatorStore`, because "it is ephemeral" is a claim about `canUndo` and about
 * `document.annotations`, and only a store can answer either.
 */

import { describe, expect, it } from "vitest";

import { AnnotatorStore } from "../state/store";
import { annotationsInDrawOrder, createDocument } from "../state/document";
import type { AnnotationDocument } from "../state/document";
import { addAnnotationCommand, removeAnnotationsCommand, replaceAnnotationCommand } from "../state/commands";
import type { AnnotationSchema, AssetDescriptor, Geometry, LabelClass, Point } from "../types";
import type { Answer } from "./suggestion";
import {
  choiceAt,
  chosenCount,
  isProposed,
  vertexCount,
  withChoice,
  withTolerance,
  detecting,
  isDetection,
  SUGGESTIBLE_GEOMETRY_TYPES,
  acceptedAnnotations,
  allowedGeometriesFor,
  answered,
  armed,
  cleared,
  hasPending,
  isAcceptable,
  isParked,
  isSuggestibleClass,
  promptOf,
  refused,
  schemaCanSuggest,
  suggestClassFor,
  suggestGeometriesFor,
  suggestibleClassIn,
  withClass,
  withPoint,
  withStandingMarks,
} from "./suggestion";
import type { Suggestion, SuggestionState } from "./suggestion";

const ASSET: AssetDescriptor = { id: "asset-424", width: 800, height: 600 };

function classOf(name: string, ...geometries: LabelClass["geometries"]): LabelClass {
  return { name, geometries, color: null, attributes: [] };
}

const CAR = classOf("car", "bbox");
const ROAD = classOf("road", "polygon");
const LANE = classOf("lane", "polyline");
const WEATHER = classOf("weather", "classification_tag");
/** Both suggestible kinds at once — the case `suggestGeometriesFor` exists for. */
const SIGN = classOf("sign", "bbox", "polygon");
/** One suggestible kind and one that is not, so the fallback has a subject. */
const KERB = classOf("kerb", "bbox", "polyline");

function schemaOf(...classes: readonly LabelClass[]): AnnotationSchema {
  return {
    project_id: "project-424",
    version: 4,
    classes,
    description: null,
    created_at: null,
    provenance: null,
  };
}

function documentOf(schema: AnnotationSchema = schemaOf(CAR, ROAD)): AnnotationDocument {
  return createDocument(ASSET, schema, []);
}

const A_BOX: Geometry = { type: "bbox", x: 10, y: 20, width: 30, height: 40 };
const A_POLYGON: Geometry = {
  type: "polygon",
  points: [
    [0, 0],
    [10, 0],
    [10, 10],
  ],
};

function proposal(
  geometry: Geometry = A_BOX,
  confidence: number | null = 0.87,
  contour: readonly Point[] = [],
): Suggestion {
  return { geometry, confidence, modelRef: MODEL_REF, contour };
}

const MODEL_REF = "facebook/sam2-hiera-base-plus@main";

/** A mint that hands out a fresh id per call, so a plural acceptance can be counted. */
function byCount(): () => string {
  let at = 0;
  return () => `id-${(at += 1)}`;
}

/** An answer carrying those shapes, with every parameter declared as applying. */
function answerOf(...suggestions: readonly Suggestion[]): Answer {
  return {
    modelRef: MODEL_REF,
    confidence: suggestions[0]?.confidence ?? null,
    suggestions,
    parameters: ["tolerance"],
  };
}

/** An answer with nothing in it — a click on a patch of sky. */
const NOTHING: Answer = answerOf();

/** A session that has asked once and been answered. The commonest starting point. */
function showing(...suggestions: readonly Suggestion[]): SuggestionState {
  const asked = withPoint(armed("car"), [100, 120], "positive");
  return answered(asked, asked.serial, answerOf(...(suggestions.length ? suggestions : [proposal()])));
}

describe("which classes the tool is offered for", () => {
  it("names exactly the two kinds a mask can be narrowed into", () => {
    expect(SUGGESTIBLE_GEOMETRY_TYPES).toEqual(["bbox", "polygon"]);
  });

  it("accepts a box class and a polygon class", () => {
    expect(isSuggestibleClass(CAR)).toBe(true);
    expect(isSuggestibleClass(ROAD)).toBe(true);
  });

  it("refuses a lane and a tag — an open path and no coordinates at all", () => {
    expect(isSuggestibleClass(LANE)).toBe(false);
    expect(isSuggestibleClass(WEATHER)).toBe(false);
  });

  it("answers the allowed kinds as the class's own, and nothing else", () => {
    expect(allowedGeometriesFor(CAR)).toEqual(["bbox"]);
    expect(allowedGeometriesFor(ROAD)).toEqual(["polygon"]);
  });

  it("answers no allowed kinds for a class that can hold neither", () => {
    expect(allowedGeometriesFor(LANE)).toEqual([]);
    expect(allowedGeometriesFor(WEATHER)).toEqual([]);
  });

  it("asks a multi-shape class for the one shape the held tool resolves to", () => {
    // The whole point: `allowedGeometriesFor` still answers both, because both is
    // what the class *can* hold. What leaves in the request is one, because the
    // server prefers polygon whenever both are named and would otherwise ignore
    // the tool the person is holding.
    expect(allowedGeometriesFor(SIGN)).toEqual(["bbox", "polygon"]);
    expect(suggestGeometriesFor(SIGN, "bbox")).toEqual(["bbox"]);
    expect(suggestGeometriesFor(SIGN, "polygon")).toEqual(["polygon"]);
  });

  it("resolves no preference the way the strip does — the first drawable shape", () => {
    expect(suggestGeometriesFor(SIGN, null)).toEqual(["bbox"]);
  });

  it("narrows nothing for a single-shape class, however the tool is set", () => {
    // The behaviour every class had before a class could be a set, and the reason
    // no existing expectation moved.
    expect(suggestGeometriesFor(CAR, "bbox")).toEqual(["bbox"]);
    expect(suggestGeometriesFor(CAR, "polygon")).toEqual(["bbox"]);
    expect(suggestGeometriesFor(ROAD, "bbox")).toEqual(["polygon"]);
  });

  it("keeps the whole set when the held tool is not a shape a segmenter proposes", () => {
    // `kerb` accepts a box and a lane, and the lane tool is held: narrowing to the
    // resolved tool would ask for `polyline`, which is not suggestible, and
    // narrowing to nothing would turn a working capability into an empty answer.
    expect(suggestGeometriesFor(KERB, "polyline")).toEqual(["bbox"]);
    expect(suggestGeometriesFor(LANE, "polyline")).toEqual([]);
  });

  it("says a lane-and-tag schema cannot reach the tool at all — D3's third case", () => {
    expect(schemaCanSuggest(schemaOf(LANE, WEATHER))).toBe(false);
    expect(suggestClassFor(schemaOf(LANE, WEATHER), "lane")).toBe(null);
  });

  it("keeps a held class that can already hold a suggestion", () => {
    expect(suggestClassFor(schemaOf(CAR, ROAD), "road")).toBe("road");
  });

  it("falls back to the first suggestible class when the held one is not", () => {
    expect(suggestClassFor(schemaOf(LANE, ROAD, CAR), "lane")).toBe("road");
    expect(suggestClassFor(schemaOf(LANE, ROAD, CAR), null)).toBe("road");
  });

  it("reads the held class without the fallback, which is the parked question (#472)", () => {
    const schema = schemaOf(LANE, ROAD, CAR);
    expect(suggestibleClassIn(schema, "car")).toBe("car");
    // The very case `suggestClassFor` answers `road` for. Moving somebody off the
    // class they just picked is not this function's business.
    expect(suggestibleClassIn(schema, "lane")).toBe(null);
    expect(suggestibleClassIn(schema, null)).toBe(null);
    expect(suggestibleClassIn(schema, "not-a-class")).toBe(null);
  });
});

/**
 * The class moving under an armed session: the session survives it.
 */
describe("the active class moves and the session goes with it", () => {
  it("returns the state by identity when the class did not really move", () => {
    const state = showing();
    // Not merely equal: the host folds this through on every render of the class
    // it is already on, so a fresh object here would be a re-render per keystroke
    // and, worse, a discarded preview.
    expect(withClass(state, "car")).toBe(state);
  });

  it("stays armed on the new class, with nothing pending carried over", () => {
    const state = withClass(armed("car"), "road");
    expect(state.labelClass).toBe("road");
    expect(state.status).toBe("idle");
    expect(isParked(state)).toBe(false);
    expect(hasPending(state)).toBe(false);
  });

  it("discards a preview the new class may not be able to hold", () => {
    const shown = showing();
    expect(shown.suggestions).not.toEqual([]);

    const moved = withClass(shown, "road");

    // The shape was answered under `car`'s `allowed_geometries`; accepting it
    // under `road` could write a kind that class does not admit.
    expect(moved.suggestions).toEqual([]);
    expect(moved.points).toEqual([]);
    expect(moved.status).toBe("idle");
    expect(isAcceptable(moved)).toBe(false);
    // And the tool is still armed, which is the whole of the change.
    expect(moved.labelClass).toBe("road");
  });

  it("keeps the serial counting, so the answer in flight cannot repaint", () => {
    const asked = withPoint(armed("car"), [10, 10], "positive");
    const moved = withClass(asked, "road");

    expect(moved.serial).toBe(asked.serial + 1);
    // The ask that was in flight lands under its own serial and is dropped whole.
    expect(answered(moved, asked.serial, answerOf(proposal()))).toBe(moved);
    expect(refused(moved, asked.serial, "late")).toBe(moved);

    // And the next click on the new class cannot be answered by it either: the
    // serial moves on rather than being handed back out.
    const again = withPoint(moved, [20, 20], "positive");
    expect(again.serial).toBe(asked.serial + 2);
    expect(answered(again, asked.serial, answerOf(proposal()))).toBe(again);
  });

  it("parks on a class that can hold nothing, rather than ending", () => {
    const state = withClass(showing(), null);
    expect(isParked(state)).toBe(true);
    expect(state.labelClass).toBe(null);
    expect(state.suggestions).toEqual([]);
    expect(state.points).toEqual([]);
  });

  it("re-arms from parked on the class that unparked it, with no second press", () => {
    const parked = withClass(armed("car"), null);
    const back = withClass(parked, "road");

    expect(isParked(back)).toBe(false);
    // `road`, not `car`: a parked session resumes on the class the person has just
    // picked, and nothing here remembers the one they left.
    expect(back.labelClass).toBe("road");
    expect(back.status).toBe("idle");
  });

  it("stays parked while the active class moves between classes that hold nothing", () => {
    const parked = withClass(armed("car"), null);
    expect(withClass(parked, null)).toBe(parked);
  });

  it("writes nothing while parked, whatever a caller believes about the status", () => {
    const document = documentOf();
    // Constructed, not reachable: a parked session cannot be `shown`. The guard is
    // the guarantee — no class, no annotation — and not a formality.
    const impossible: SuggestionState = { ...showing(), labelClass: null };
    expect(acceptedAnnotations(document, impossible, () => "id-1")).toEqual([]);
  });
});

describe("the preview lifecycle", () => {
  it("arms with no points, nothing asked and nothing to take back", () => {
    const state = armed("car");
    expect(state.points).toEqual([]);
    expect(state.status).toBe("idle");
    expect(state.suggestions).toEqual([]);
    expect(hasPending(state)).toBe(false);
  });

  it("turns a click into an ask", () => {
    const state = withPoint(armed("car"), [40, 50], "positive");
    expect(state.status).toBe("asking");
    expect(state.points).toEqual([{ point: [40, 50], polarity: "positive" }]);
    expect(hasPending(state)).toBe(true);
  });

  it("shows the answer to that ask", () => {
    const state = showing();
    expect(state.status).toBe("shown");
    expect(state.suggestions[0]?.geometry).toEqual(A_BOX);
    expect(isAcceptable(state)).toBe(true);
  });

  it("replaces the preview when a refine click is answered", () => {
    const refined = withPoint(showing(), [200, 210], "negative");
    // The old shape stays up while the next answer is in flight — a refine that
    // blanked the canvas would flicker on every press.
    expect(refined.status).toBe("asking");
    expect(refined.suggestions[0]?.geometry).toEqual(A_BOX);

    const next = answered(refined, refined.serial, answerOf(proposal(A_POLYGON, 0.42)));
    expect(next.status).toBe("shown");
    expect(next.suggestions[0]?.geometry).toEqual(A_POLYGON);
    expect(next.points).toHaveLength(2);
  });

  it("sends the accumulated points, split by what each one meant", () => {
    const one = withPoint(armed("car"), [10, 10], "positive");
    const two = withPoint(one, [20, 20], "negative");
    const three = withPoint(two, [30, 30], "positive");
    expect(promptOf(three)).toEqual({
      positive: [
        [10, 10],
        [30, 30],
      ],
      negative: [[20, 20]],
    });
  });

  it("treats an answer with nothing in it as an answer, not as an idle tool", () => {
    const asked = withPoint(armed("car"), [1, 1], "positive");
    const none = answered(asked, asked.serial, NOTHING);
    expect(none.status).toBe("none");
    expect(none.suggestions).toEqual([]);
    expect(isAcceptable(none)).toBe(false);
    // Still pending, so Escape has something to take back — which is what tells
    // "asked and got nothing" apart from "not asked".
    expect(hasPending(none)).toBe(true);
  });

  it("holds the server's prose on a refusal and drops the stale preview", () => {
    const asked = withPoint(showing(), [2, 2], "positive");
    const stopped = refused(asked, asked.serial, "The weights are not here yet.");
    expect(stopped.status).toBe("refused");
    expect(stopped.refusal).toBe("The weights are not here yet.");
    expect(stopped.suggestions).toEqual([]);
    expect(isAcceptable(stopped)).toBe(false);
  });

  it("clears a refusal when the next click retries", () => {
    const asked = withPoint(armed("car"), [1, 1], "positive");
    const stopped = refused(asked, asked.serial, "Not here yet.");
    expect(withPoint(stopped, [2, 2], "positive").refusal).toBe(null);
  });
});

describe("a late answer never wins", () => {
  it("drops an answer that names a superseded ask, by identity", () => {
    const first = withPoint(armed("car"), [10, 10], "positive");
    const second = withPoint(first, [20, 20], "positive");
    const late = answered(second, first.serial, answerOf(proposal(A_POLYGON)));
    expect(late).toBe(second);
  });

  it("drops a late refusal too", () => {
    const first = withPoint(armed("car"), [10, 10], "positive");
    const second = withPoint(first, [20, 20], "positive");
    expect(refused(second, first.serial, "too late")).toBe(second);
  });

  it("keeps counting across a clear, so an in-flight answer cannot repaint", () => {
    const asked = withPoint(armed("car"), [10, 10], "positive");
    const wiped = cleared(asked);
    const next = withPoint(wiped, [20, 20], "positive");
    // The ask Escape interrupted still names serial 1; the fresh one names 2.
    expect(answered(next, asked.serial, answerOf(proposal()))).toBe(next);
  });
});

describe("Escape is the preview's undo", () => {
  it("takes the points and the preview back to an armed tool", () => {
    const wiped = cleared(showing());
    expect(wiped.points).toEqual([]);
    expect(wiped.status).toBe("idle");
    expect(wiped.suggestions).toEqual([]);
    expect(hasPending(wiped)).toBe(false);
    // Armed, not off: the class survives so the next click starts a fresh
    // session with the same label rather than disarming the tool.
    expect(wiped.labelClass).toBe("car");
  });
});

describe("acceptance", () => {
  it("carries provenance, the model and the confidence", () => {
    const [accepted] = acceptedAnnotations(documentOf(), showing(), () => "id-1");
    expect(accepted).toBeDefined();
    expect(accepted?.provenance).toBe("model");
    expect(accepted?.model_ref).toBe(MODEL_REF);
    expect(accepted?.confidence).toBe(0.87);
    expect(accepted?.label_class).toBe("car");
    expect(accepted?.geometry).toEqual(A_BOX);
  });

  it("builds one annotation per chosen proposal, and every shape starts chosen", () => {
    // The caller gets a list and puts it into one command, so one undo takes back
    // exactly what one acceptance created.
    const accepted = acceptedAnnotations(
      documentOf(),
      showing(proposal(A_BOX), proposal(A_POLYGON)),
      byCount(),
    );
    expect(accepted).toHaveLength(2);
    expect(accepted.map((one) => one.geometry)).toEqual([A_BOX, A_POLYGON]);
    expect(new Set(accepted.map((one) => one.id)).size).toBe(2);
  });

  it("carries a null confidence through rather than inventing one", () => {
    const [accepted] = acceptedAnnotations(
      documentOf(),
      showing(proposal(A_BOX, null)),
      () => "id-1",
    );
    expect(accepted?.confidence).toBe(null);
    expect(accepted?.provenance).toBe("model");
  });

  it("seeds the class's attribute defaults, exactly as a drawn shape does", () => {
    const withDefault: LabelClass = {
      ...CAR,
      attributes: [
        { name: "occluded", kind: "boolean", required: false, options: null, default: false },
      ],
    };
    const [accepted] = acceptedAnnotations(
      documentOf(schemaOf(withDefault)),
      showing(),
      () => "id-1",
    );
    expect(accepted?.attributes).toEqual({ occluded: false });
  });

  it("refuses to build anything from a session with no preview showing", () => {
    const mint = (): string => "id-1";
    expect(acceptedAnnotations(documentOf(), armed("car"), mint)).toEqual([]);
    const asked = withPoint(armed("car"), [1, 1], "positive");
    expect(acceptedAnnotations(documentOf(), asked, mint)).toEqual([]);
    expect(acceptedAnnotations(documentOf(), answered(asked, asked.serial, NOTHING), mint)).toEqual(
      [],
    );
  });

  it("refuses when the schema no longer declares the session's class", () => {
    expect(acceptedAnnotations(documentOf(schemaOf(ROAD)), showing(), () => "id-1")).toEqual([]);
  });
});

describe("nothing about a pending suggestion is in the document or the history", () => {
  it("leaves the store untouched through a whole click-refine-discard session", () => {
    const store = new AnnotatorStore(documentOf());
    const before = store.document;

    let session = armed("car");
    session = withPoint(session, [10, 10], "positive");
    session = answered(session, session.serial, answerOf(proposal()));
    session = withPoint(session, [20, 20], "negative");
    session = answered(session, session.serial, answerOf(proposal(A_POLYGON)));
    expect(cleared(session).points).toEqual([]);

    expect(store.document).toBe(before);
    expect(store.canUndo).toBe(false);
    expect(store.canRedo).toBe(false);
    expect(annotationsInDrawOrder(store.document)).toHaveLength(0);
  });

  /**
   * **The mutation test for D4.** Turn `acceptedAnnotation`'s output into a
   * command and the log moves by exactly one; the preview that produced it never
   * did. A design that staged the preview into the store would make `canUndo`
   * true before this line, and this is the assertion that would turn red.
   */
  it("adds exactly one history entry when — and only when — it is accepted", () => {
    const store = new AnnotatorStore(documentOf());
    const session = showing();
    expect(store.canUndo).toBe(false);

    const [accepted] = acceptedAnnotations(store.document, session, () => "id-1");
    expect(accepted).toBeDefined();
    store.execute(addAnnotationCommand(accepted!));

    expect(store.canUndo).toBe(true);
    expect(annotationsInDrawOrder(store.document)).toHaveLength(1);

    store.undo();
    expect(annotationsInDrawOrder(store.document)).toHaveLength(0);
    expect(store.canUndo).toBe(false);
  });
});


describe("adjusting the tolerance", () => {
  /**
   * A circle's traced ring, at integer pixels.
   *
   * A curve rather than a rectangle deliberately: a rectangle comes back as four
   * corners at every step, which is correct and would report a working control
   * and a dead one identically.
   */
  const RING: readonly Point[] = Array.from({ length: 64 }, (_, index) => {
    const angle = (index / 64) * 2 * Math.PI;
    return [Math.round(200 + 120 * Math.cos(angle)), Math.round(200 + 120 * Math.sin(angle))] as Point;
  });

  function withContour(): SuggestionState {
    return showing(proposal({ type: "polygon", points: [...RING] }, 0.9, RING));
  }

  /** The eight corners of a four-pixel disc: a shape the coarse end cannot keep. */
  const SMALL: readonly Point[] = [[2, 0], [4, 0], [6, 2], [6, 4], [4, 6], [2, 6], [0, 4], [0, 2]];

  function smallShown(): SuggestionState {
    return showing(proposal({ type: "polygon", points: [...SMALL] }, 0.9, SMALL));
  }

  it("re-simplifies here, with no ask and no new serial", () => {
    const before = withContour();
    const after = withTolerance(before, 4);
    expect(after.serial).toBe(before.serial);
    expect(after.status).toBe("shown");
    expect(after.adjustments.tolerance).toBe(4);
  });

  it("keeps fewer vertices the coarser it is asked to be", () => {
    const fine = withTolerance(withContour(), 0.5);
    const coarse = withTolerance(withContour(), 8);
    expect(vertexCount(coarse)).toBeLessThan(vertexCount(fine));
  });

  it("returns the state by identity for the tolerance already set", () => {
    const state = withContour();
    expect(withTolerance(state, state.adjustments.tolerance)).toBe(state);
  });

  it("leaves a box exactly as it is, because it was reduced from nothing", () => {
    const boxed = showing(proposal(A_BOX, 0.9, []));
    expect(withTolerance(boxed, 8).suggestions[0]?.geometry).toEqual(A_BOX);
  });

  it("records the tolerance even with nothing showing, so the next ask carries it", () => {
    const armedOnly = armed("car");
    expect(withTolerance(armedOnly, 0.5).adjustments.tolerance).toBe(0.5);
    expect(withTolerance(armedOnly, 0.5).status).toBe("idle");
  });

  it("counts only the vertices of the polygons it is drawing", () => {
    expect(vertexCount(armed("car"))).toBe(0);
    expect(vertexCount(showing(proposal(A_BOX)))).toBe(0);
    expect(vertexCount(withContour())).toBe(vertexCount(withContour()));
  });

  it("a coarse tolerance can leave a small shape with nothing", () => {
    // A shape survives while three of its contour points are still more than the
    // tolerance apart.
    expect(withTolerance(smallShown(), 16).status).toBe("none");
  });

  it("brings the small shape back when the tolerance goes fine again", () => {
    const lost = withTolerance(smallShown(), 16);
    const found = withTolerance(lost, 1);
    expect(found.status).toBe("shown");
    expect(found.suggestions[0]?.geometry.type).toBe("polygon");
    expect(vertexCount(found)).toBeGreaterThanOrEqual(3);
  });

  it("counts no vertices while there is nothing to show", () => {
    expect(vertexCount(withTolerance(smallShown(), 16))).toBe(0);
  });

  it("leaves an empty answer empty at every tolerance, because it has no contour to reduce", () => {
    const asked = withPoint(armed("car"), [1, 1], "positive");
    const empty = answered(asked, asked.serial, NOTHING);
    for (const tolerance of [0.25, 4, 16]) {
      const moved = withTolerance(empty, tolerance);
      expect(moved.status).toBe("none");
      expect(moved.suggestions).toEqual([]);
    }
  });
});

describe("what the answer declares", () => {
  it("takes the applicable parameters from the server and computes none of them", () => {
    const asked = withPoint(armed("car"), [1, 1], "positive");
    const boxy = answered(asked, asked.serial, {
      modelRef: MODEL_REF,
      confidence: 0.5,
      suggestions: [proposal()],
      parameters: [],
    });
    // A box class declares nothing, and the panel renders no section for it —
    // which this file is not allowed to work out for itself (#557).
    expect(boxy.parameters).toEqual([]);
  });

  it("keeps the controls on an answer with nothing in it", () => {
    // The way back out of an empty result: losing the controls that produced it
    // would leave somebody with a blank canvas and nothing to press.
    const asked = withPoint(armed("car"), [1, 1], "positive");
    const empty = answered(asked, asked.serial, {
      modelRef: MODEL_REF,
      confidence: null,
      suggestions: [],
      parameters: ["tolerance"],
    });
    expect(empty.status).toBe("none");
    expect(empty.parameters).toEqual(["tolerance"]);
  });
});

/** A detection answered with those candidates, each with its own score. */
function detected(...candidates: readonly Suggestion[]): SuggestionState {
  const asked = detecting(armed("car"));
  return answered(asked, asked.serial, {
    modelRef: "acme/detector@abc",
    confidence: null,
    suggestions: candidates,
    parameters: [],
  });
}

function candidate(geometry: Geometry, confidence: number): Suggestion {
  return { geometry, confidence, modelRef: "acme/detector@abc", contour: [], labelClass: "car" };
}

const BOXES: readonly Geometry[] = [0, 1, 2, 3, 4].map((at) => ({
  type: "bbox",
  x: 10 + at * 100,
  y: 20,
  width: 50,
  height: 50,
}));

function five(): SuggestionState {
  return detected(...BOXES.map((geometry, at) => candidate(geometry, 0.9 - at * 0.1)));
}

describe("an answer that lands after Escape", () => {
  it("is dropped, so a discarded preview is never repainted", () => {
    const asked = detecting(armed("car"));
    const discarded = cleared(asked);
    expect(answered(discarded, asked.serial, answerOf(proposal()))).toBe(discarded);
  });
});

describe("detecting every instance", () => {
  it("drops the clicks and the point preview, and asks under a new serial", () => {
    const state = showing(proposal(A_BOX));
    const next = detecting(state);
    expect(next.source).toBe("detection");
    expect(next.points).toEqual([]);
    expect(next.suggestions).toEqual([]);
    expect(next.status).toBe("asking");
    expect(next.serial).toBe(state.serial + 1);
  });

  it("drops a point answer that arrives after Detect all was pressed", () => {
    const pointed = withPoint(armed("car"), [1, 1], "positive");
    const next = detecting(pointed);
    expect(answered(next, pointed.serial, answerOf(proposal()))).toBe(next);
  });

  it("does nothing for a parked session", () => {
    const parked = withClass(armed("car"), null);
    expect(detecting(parked)).toBe(parked);
  });

  it("goes back to points when cleared or when the class moves", () => {
    expect(isDetection(cleared(five()))).toBe(false);
    expect(isDetection(withClass(five(), "road"))).toBe(false);
    expect(withClass(five(), "road").suggestions).toEqual([]);
  });

  it("starts with every candidate chosen, each keeping its own score", () => {
    const state = five();
    expect(state.chosen).toEqual([true, true, true, true, true]);
    expect(state.suggestions.map((one) => one.confidence)).toEqual([0.9, 0.8, 0.7, 0.6, 0.5]);
  });

  it("starts with a candidate already labeled let go, and still takes it by hand", () => {
    const fresh = five();
    const state = answered(fresh, fresh.serial, {
      modelRef: "acme/detector@abc",
      confidence: null,
      parameters: [],
      suggestions: fresh.suggestions.map((one, at) => (at === 1 ? { ...one, alreadyLabeled: true } : one)),
    });
    expect(state.chosen).toEqual([true, false, true, true, true]);
    expect(chosenCount(withChoice(state, 1, true))).toBe(5);
  });
});

describe("a mark that says already labeled", () => {
  const label = (id: string, geometry: Geometry, label_class = "car") => ({
    id,
    asset_id: ASSET.id,
    label_class,
    schema_version: 4,
    geometry,
    attributes: {},
    provenance: "human" as const,
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
  });
  const MATCHED = label("a1", A_BOX);
  const labels = (): AnnotatorStore =>
    new AnnotatorStore(createDocument(ASSET, schemaOf(CAR, ROAD), [MATCHED, label("a2", A_POLYGON, "road")]));
  const marked = (state: SuggestionState): boolean => state.suggestions.some((one) => one.alreadyLabeled === true);

  function pointed(store: AnnotatorStore, one: Suggestion = proposal()): SuggestionState {
    const asked = withPoint(armed("car"), [100, 120], "positive");
    return answered(asked, asked.serial, { ...answerOf({ ...one, alreadyLabeled: true }), comparedWith: store.document });
  }

  it("keeps a point answer chosen, so accepting it writes it", () => {
    const store = labels();
    const state = pointed(store);
    expect(state.chosen).toEqual([true]);
    expect(acceptedAnnotations(store.document, state, byCount())).toHaveLength(1);
  });

  it("stands while the class's labels do, and falls when one is changed, removed or added", () => {
    const store = labels();
    const state = pointed(store);
    expect(withStandingMarks(state, store.document)).toBe(state);
    store.execute(removeAnnotationsCommand(["a2"]));
    expect(withStandingMarks(state, store.document)).toBe(state);
    store.undo();

    for (const edit of [
      replaceAnnotationCommand({ ...MATCHED, geometry: { ...A_BOX, x: 200 } as Geometry }),
      replaceAnnotationCommand({ ...MATCHED, label_class: "road" }),
      removeAnnotationsCommand(["a1"]),
      addAnnotationCommand(label("a3", BOXES[4]!)),
    ]) {
      store.execute(edit);
      const after = withStandingMarks(state, store.document);
      expect(marked(after)).toBe(false);
      expect(after.chosen).toEqual(state.chosen);
      store.undo();
      expect(marked(withStandingMarks(state, store.document))).toBe(true);
    }
  });

  it("falls when the tolerance changes the shape, and not when it leaves it as it was", () => {
    const ring: readonly Point[] = Array.from({ length: 48 }, (_, at) => [
      200 + 80 * Math.cos((at / 48) * 2 * Math.PI),
      200 + 80 * Math.sin((at / 48) * 2 * Math.PI),
    ]);
    const state = pointed(labels(), proposal({ type: "polygon", points: ring }, 0.9, ring));
    expect(marked(withTolerance(state, 8))).toBe(false);
    expect(marked(withTolerance(pointed(labels()), 8))).toBe(true);
  });
});

describe("choosing some of a detection", () => {
  it("writes only the two chosen of five, each with its own score and the model", () => {
    let state = five();
    for (const index of [1, 3, 4]) state = withChoice(state, index, false);
    const accepted = acceptedAnnotations(documentOf(), state, byCount());
    expect(accepted.map((one) => one.geometry)).toEqual([BOXES[0], BOXES[2]]);
    expect(accepted.map((one) => one.confidence)).toEqual([0.9, 0.7]);
    expect(accepted.every((one) => one.model_ref === "acme/detector@abc" && one.provenance === "model")).toBe(true);
    expect(accepted.every((one) => one.label_class === "car")).toBe(true);
  });

  it("is not acceptable with nothing chosen, though the candidates are still on screen", () => {
    let state = five();
    for (const index of [0, 1, 2, 3, 4]) state = withChoice(state, index, false);
    expect(isProposed(state)).toBe(true);
    expect(isAcceptable(state)).toBe(false);
    expect(acceptedAnnotations(documentOf(), state, byCount())).toEqual([]);
  });

  it("lets a candidate go and takes it back", () => {
    const off = withChoice(five(), 2, false);
    expect(chosenCount(off)).toBe(4);
    expect(withChoice(off, 2, true).chosen).toEqual([true, true, true, true, true]);
  });

  it("returns the state by identity for a choice that changes nothing", () => {
    const state = five();
    expect(withChoice(state, 0, true)).toBe(state);
    expect(withChoice(state, 7, false)).toBe(state);
    const idle = armed("car");
    expect(withChoice(idle, 0, false)).toBe(idle);
  });

  it("resets the choice to every candidate on a new detection", () => {
    const state = withChoice(withChoice(five(), 0, false), 1, false);
    const again = detecting(state);
    expect(again.chosen).toEqual([]);
    const fresh = answered(again, again.serial, {
      modelRef: "acme/detector@abc",
      confidence: null,
      suggestions: [candidate(BOXES[0]!, 0.9), candidate(BOXES[1]!, 0.8)],
      parameters: [],
    });
    expect(fresh.chosen).toEqual([true, true]);
  });

  it("forgets the choice with the candidates", () => {
    const state = withChoice(five(), 0, false);
    expect(cleared(state).chosen).toEqual([]);
    expect(refused(state, state.serial, "no").chosen).toEqual([]);
  });

  it("writes nothing for a candidate mapped to another class", () => {
    const stray = detected({ ...candidate(A_BOX, 0.9), labelClass: "road" });
    expect(acceptedAnnotations(documentOf(), stray, byCount())).toEqual([]);
  });
});

describe("a tolerance over several outlined shapes", () => {
  it("keeps each choice with its own shape when another shape drops out", () => {
    const square: readonly Point[] = [
      [0, 0],
      [40, 0],
      [40, 40],
      [0, 40],
    ];
    const sliver: readonly Point[] = [
      [100, 100],
      [101, 100],
      [101, 100.5],
      [100, 100.5],
    ];
    const big = proposal({ type: "polygon", points: [...square] }, 0.9, square);
    const thin = proposal({ type: "polygon", points: [...sliver] }, 0.9, sliver);
    const state = withChoice(showing(thin, big, big), 2, false);

    const coarse = withTolerance(state, 16);
    expect(coarse.suggestions).toHaveLength(2);
    expect(coarse.chosen).toEqual([true, false]);
  });
});

describe("clicking a detection chooses rather than refines", () => {
  it("names the topmost candidate under the point", () => {
    expect(choiceAt(five(), [215, 30], 0)).toBe(2);
    expect(choiceAt(five(), [15, 30], 0)).toBe(0);
  });

  it("answers null off every candidate", () => {
    expect(choiceAt(five(), [5, 500], 0)).toBeNull();
  });

  it("chooses a lone candidate too, so one let go can be taken back", () => {
    const lone = withChoice(detected(candidate(A_BOX, 0.7)), 0, false);
    expect(choiceAt(lone, [20, 30], 0)).toBe(0);
  });

  it("never chooses over a point answer, where a click refines", () => {
    expect(choiceAt(showing(proposal(A_BOX)), [20, 30], 0)).toBeNull();
  });

  it("answers null while a detection is still out", () => {
    expect(choiceAt(detecting(armed("car")), [20, 30], 0)).toBeNull();
  });
});

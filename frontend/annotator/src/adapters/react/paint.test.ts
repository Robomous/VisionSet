/**
 * The draw list: what is drawn, in what order, in what colour — and the two
 * rules that make the committed layer able to sit still through a drag.
 */

import { describe, expect, it } from "vitest";

import { BOX_ID, OBB_ID, PATH_ID, POLY_ID, box, polygon, sceneDocument } from "../../core/interaction/_scene";
import { everyStateType, worldIn } from "../../core/interaction/_scene";
import { ASSET, SCHEMA, annotation } from "../../core/state/_sample";
import { createDocument } from "../../core/state/document";
import { EMPTY_SELECTION, selectionOf } from "../../core/state/selection";
import type { Annotation } from "../../core/types";
import {
  DARK_INK,
  SUGGESTION_DASH_PX,
  SUGGESTION_FILL_OPACITY,
  UNCHOSEN_SUGGESTION_DASH_PX,
  UNCHOSEN_SUGGESTION_MARK,
  UNCHOSEN_SUGGESTION_OPACITY,
  WEAK_SUGGESTION_DASH_PX,
  WHITE_INK,
  classColor,
  confidenceLabel,
  confidencePercent,
  confidenceTier,
  dashAt,
  editedId,
  inkOn,
  objectNumbers,
  paintAnnotation,
  paintDocument,
  paintHighlightedVertex,
  paintSuggestions,
  pendingPolygon,
  polylineRuns,
  rubberBand,
  screenPx,
  type PaintedAnnotation,
  type PaintedSuggestion,
} from "./paint";
import {
  answered,
  armed,
  cleared,
  refused,
  withChoice,
  withPoint,
} from "../../core/interaction/suggestion";
import type { Answer, Suggestion, SuggestionState } from "../../core/interaction/suggestion";
import type { LabelClass } from "../../core/types";

const MODEL_REF = "facebook/sam2-hiera-base-plus@main";
const A_BOX = { type: "bbox", x: 10, y: 20, width: 30, height: 40 } as const;

function proposal(confidence: number | null = 0.871): Suggestion {
  return { geometry: A_BOX, confidence, modelRef: MODEL_REF, contour: [] };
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

function shown(...suggestions: readonly Suggestion[]): SuggestionState {
  const asked = withPoint(armed("sign"), [100, 120], "positive");
  return answered(
    asked,
    asked.serial,
    answerOf(...(suggestions.length ? suggestions : [proposal()])),
  );
}

/** The first painted proposal, or `null` where nothing is drawn at all. */
function first(state: SuggestionState, declared: LabelClass | undefined): PaintedSuggestion | null {
  return paintSuggestions(state, declared === undefined ? [] : [declared])[0] ?? null;
}

function tag(id: string): Annotation {
  return { ...annotation(id), geometry: { type: "classification_tag" } };
}

describe("a screen measurement is an asset measurement divided by the zoom", () => {
  it("is the identity at native scale", () => {
    expect(screenPx(2, 1)).toBe(2);
  });

  it("halves as the image is zoomed in, so the line stays 2 pixels on screen", () => {
    expect(screenPx(2, 2)).toBe(1);
  });

  it("grows as it is zoomed out", () => {
    // v1's bug, pointed at drawing instead of at hit-testing: a stroke asked for
    // as `2` and drawn without this is 2 *asset* pixels, which is a slab at 10%.
    expect(screenPx(2, 0.25)).toBe(8);
  });

  it("falls back to the screen value rather than throwing out of a render", () => {
    expect(screenPx(2, 0)).toBe(2);
    expect(screenPx(2, Number.NaN)).toBe(2);
  });
});

describe("a class draws in the schema's colour, or in one derived from its name", () => {
  it("uses the colour the kernel stored", () => {
    expect(classColor(SCHEMA.classes[0], "sign")).toBe("#ff0000");
  });

  it("derives one when the schema left it null", () => {
    expect(classColor(SCHEMA.classes[1], "lane")).toMatch(/^hsl\(\d+ 72% 58%\)$/);
  });

  it("derives one for a class the schema does not declare at all", () => {
    expect(classColor(undefined, "stranger")).toMatch(/^hsl\(/);
  });

  it("gives the same class the same colour every time, with no palette to thread", () => {
    expect(classColor(undefined, "lane")).toBe(classColor(undefined, "lane"));
  });

  it("gives different classes different colours", () => {
    expect(classColor(undefined, "lane")).not.toBe(classColor(undefined, "sign"));
  });

  it("treats an empty stored colour as no colour rather than as a colour", () => {
    expect(classColor({ ...SCHEMA.classes[0], color: "" }, "sign")).toMatch(/^hsl\(/);
  });
});

describe("the committed draw list", () => {
  it("keeps the document's own draw order, which is what a click resolves against", () => {
    const painted = paintDocument(sceneDocument(), EMPTY_SELECTION, null, null);
    expect(painted.map((shape) => shape.id)).toEqual([BOX_ID, POLY_ID, PATH_ID, OBB_ID]);
  });

  it("marks the selected shapes and nothing else", () => {
    const painted = paintDocument(sceneDocument(), selectionOf([POLY_ID]), null, null);
    expect(painted.map((shape) => shape.selected)).toEqual([false, true, false, false]);
  });

  it("marks exactly the hot one", () => {
    const painted = paintDocument(sceneDocument(), EMPTY_SELECTION, null, BOX_ID);
    expect(painted.map((shape) => shape.hot)).toEqual([true, false, false, false]);
  });

  it("omits what a drag is holding, so the shape is not drawn twice", () => {
    const painted = paintDocument(sceneDocument(), EMPTY_SELECTION, BOX_ID, null);
    expect(painted.map((shape) => shape.id)).toEqual([POLY_ID, PATH_ID, OBB_ID]);
  });

  it("omits classification tags, which have no coordinates to draw", () => {
    const document = createDocument(ASSET, SCHEMA, [box(), tag("t1"), polygon()]);
    const painted = paintDocument(document, EMPTY_SELECTION, null, null);
    expect(painted.map((shape) => shape.id)).toEqual([BOX_ID, POLY_ID]);
  });

  it("carries each shape's own class colour", () => {
    const painted = paintDocument(sceneDocument(), EMPTY_SELECTION, null, null);
    expect(painted[0].color).toBe("#ff0000");
    expect(painted[1].color).toMatch(/^hsl\(/);
  });

  it("is empty for an empty document rather than undefined", () => {
    const document = createDocument(ASSET, SCHEMA, []);
    expect(paintDocument(document, EMPTY_SELECTION, null, null)).toEqual([]);
  });
});

describe("one annotation, which is what the transient layer draws", () => {
  it("agrees with what the whole-document walk would have produced", () => {
    const document = sceneDocument();
    const one = paintAnnotation(document, selectionOf([BOX_ID]), BOX_ID, BOX_ID);
    const all = paintDocument(document, selectionOf([BOX_ID]), null, BOX_ID);
    expect(one).toEqual(all[0]);
  });

  it("answers null for an id the document no longer holds", () => {
    // An undo landing between a machine turn and the next paint. `null` rather
    // than a throw, for `runEffects.ts`'s reason one layer out.
    expect(paintAnnotation(sceneDocument(), EMPTY_SELECTION, "gone", null)).toBeNull();
  });

  it("answers null for a tag, which has nothing to draw", () => {
    const document = createDocument(ASSET, SCHEMA, [tag("t1")]);
    expect(paintAnnotation(document, EMPTY_SELECTION, "t1", null)).toBeNull();
  });
});

describe("what the preview is speaking for", () => {
  it("names the box being dragged, resized, and the polygon's vertex", () => {
    expect(editedId(worldIn("moving").state)).toBe(BOX_ID);
    expect(editedId(worldIn("resizing").state)).toBe(BOX_ID);
    expect(editedId(worldIn("moving-vertex").state)).toBe(POLY_ID);
    expect(editedId(worldIn("rotating").state)).toBe(OBB_ID);
  });

  it("names nothing in every state that is not a drag", () => {
    // Swept off the union rather than listed, so a state added without an answer
    // here shows up as a failure rather than as a shape drawn twice.
    const dragging: ReadonlySet<string> = new Set(["moving", "resizing", "rotating", "moving-vertex"]);
    for (const type of everyStateType()) {
      if (dragging.has(type)) continue;
      expect(editedId(worldIn(type).state)).toBeNull();
    }
  });

  it("is the same value across a whole drag, which is what lets a memo bail out", () => {
    // A fresh `new Set([id])` per pointer-move would be a new prop every time and
    // would defeat the bail-out entirely; a string is the same string.
    const world = worldIn("moving");
    const first = editedId(world.state);
    world.dispatch({ type: "pointer-move", point: [160, 150] });
    world.dispatch({ type: "pointer-move", point: [180, 170] });
    expect(editedId(world.state)).toBe(first);
  });
});

describe("the rubber band", () => {
  it("is the normalized box while one is being dragged out", () => {
    const world = worldIn("drawing-bbox");
    expect(rubberBand(world.state)).toEqual({
      type: "bbox",
      x: 200,
      y: 200,
      width: 0,
      height: 0,
    });
  });

  it("normalizes a drag that went up and to the left", () => {
    const world = worldIn("drawing-bbox");
    world.dispatch({ type: "pointer-move", point: [150, 120] });
    expect(rubberBand(world.state)).toEqual({
      type: "bbox",
      x: 150,
      y: 120,
      width: 50,
      height: 80,
    });
  });

  it("is null in every other state", () => {
    for (const type of everyStateType()) {
      if (type === "drawing-bbox" || type === "drawing-obb") continue;
      expect(rubberBand(worldIn(type).state)).toBeNull();
    }
  });
});

describe("the shape under construction", () => {
  it("carries the vertices placed so far and the class they will land under", () => {
    const world = worldIn("drawing-polygon");
    // The cursor starts *on* the opening vertex rather than null: the machine
    // seeds it at the press, so the rubber band has somewhere to end before the
    // pointer has moved at all and a renderer needs no null branch on the first
    // frame of a session.
    expect(pendingPolygon(world.state)).toEqual({
      points: [[200, 200]],
      cursor: [200, 200],
      labelClass: "lane",
      closable: true,
    });
  });

  it("carries a path the same way, and says it does not close (#342)", () => {
    // One projection for both sessions: the painter's job is identical — a chain
    // of placed vertices plus a band to the cursor — and `closable` is the single
    // bit that differs. Carried rather than re-derived from the state type, so the
    // renderer never learns which states exist.
    const world = worldIn("drawing-polyline");
    expect(pendingPolygon(world.state)).toEqual({
      points: [[200, 200]],
      cursor: [200, 200],
      labelClass: "path",
      closable: false,
    });
  });

  it("carries the rubber-band endpoint once the pointer has moved", () => {
    const world = worldIn("drawing-polygon");
    world.dispatch({ type: "pointer-move", point: [260, 240] });
    expect(pendingPolygon(world.state)?.cursor).toEqual([260, 240]);
  });

  it("is null in every other state", () => {
    for (const type of everyStateType()) {
      if (type === "drawing-polygon" || type === "drawing-polyline") continue;
      expect(pendingPolygon(worldIn(type).state)).toBeNull();
    }
  });
});

describe("a pending suggestion, drawn as a proposal (#424)", () => {
  const SIGN = SCHEMA.classes.find((declared) => declared.name === "sign");


  it("carries each shape's choice, so a let-go shape is drawn excluded", () => {
    const state = withChoice(shown(proposal(), proposal()), 1, false);
    expect(paintSuggestions(state, SCHEMA.classes).map((one) => one.chosen)).toEqual([true, false]);
    expect(UNCHOSEN_SUGGESTION_OPACITY).toBeLessThan(1);
    // Dots, not a fainter dash: a different line, which is the signal that
    // survived where opacity alone did not.
    expect(UNCHOSEN_SUGGESTION_DASH_PX).not.toEqual(SUGGESTION_DASH_PX);
    expect(UNCHOSEN_SUGGESTION_DASH_PX[0]).toBeLessThan(1);
  });

  it("marks the candidate the host is reviewing, and only that one", () => {
    const state = shown(proposal(), proposal(), proposal());
    expect(paintSuggestions(state, SCHEMA.classes, 1).map((one) => one.focused)).toEqual([false, true, false]);
    expect(paintSuggestions(state, SCHEMA.classes).map((one) => one.focused)).toEqual([false, false, false]);
  });

  it("carries the class and the bare confidence for the tag to set apart", () => {
    const painted = first(shown(proposal(0.42)), SIGN);
    expect(painted?.labelClass).toBe("sign");
    expect(painted?.confidence).toBe(0.42);
  });

  it("draws a candidate as the class it would be stored under, not the class in hand", () => {
    const other = SCHEMA.classes.find((declared) => declared.name !== "sign")!;
    const [own, held] = paintSuggestions(shown({ ...proposal(), labelClass: other.name }, proposal()), SCHEMA.classes);
    expect([own?.labelClass, own?.color]).toEqual([other.name, classColor(other, other.name)]);
    expect([held?.labelClass, held?.color]).toEqual(["sign", classColor(SIGN, "sign")]);
  });

  it("says in the label that a let-go shape is left out, and only that one", () => {
    const state = withChoice(shown(proposal(), proposal()), 1, false);
    const [kept, dropped] = paintSuggestions(state, SCHEMA.classes);
    expect(kept?.label).not.toContain(UNCHOSEN_SUGGESTION_MARK);
    expect(dropped?.label).toBe(`${kept?.label ?? ""} · ${UNCHOSEN_SUGGESTION_MARK}`);
  });

  it("is told apart by more than colour", () => {
    // The shape draws in its class's own colour — that is the point of it — so
    // hue cannot be what distinguishes it from a stored annotation. A dash and a
    // fainter interior are both visible to somebody who cannot tell two hues
    // apart; the tag's ✦ is the third.
    expect(SUGGESTION_FILL_OPACITY).toBeLessThan(0.1);
    expect(SUGGESTION_DASH_PX.length).toBe(2);
    expect(WEAK_SUGGESTION_DASH_PX[0]).toBeLessThan(SUGGESTION_DASH_PX[0]);
    expect(first(shown(), SIGN)?.color).toBe(classColor(SIGN, "sign"));
  });

  it("draws its dash in screen pixels, at any zoom", () => {
    expect(dashAt([5, 3], 2)).toBe("2.5 1.5");
    expect(dashAt([5, 3], 0.5)).toBe("10 6");
  });

  it("carries the geometry, the class and the confidence", () => {
    const painted = first(shown(), SIGN);
    expect(painted?.geometry).toEqual(A_BOX);
    expect(painted?.label).toBe("sign 87%");
  });

  it("carries the clicks that produced it, so a refine is legible", () => {
    const refined = withPoint(shown(), [200, 210], "negative");
    const settled = answered(refined, refined.serial, answerOf(proposal()));
    expect(first(settled, SIGN)?.points).toEqual([
      { point: [100, 120], polarity: "positive" },
      { point: [200, 210], polarity: "negative" },
    ]);
  });

  it("names the class alone when the model reported no confidence", () => {
    expect(confidenceLabel("sign", null)).toBe("sign");
    expect(first(shown(proposal(null)), SIGN)?.label).toBe("sign");
  });

  it("rounds the confidence to whole percent at both ends", () => {
    expect(confidenceLabel("sign", 0)).toBe("sign 0%");
    expect(confidenceLabel("sign", 1)).toBe("sign 100%");
    expect(confidenceLabel("sign", 0.005)).toBe("sign 1%");
  });

  it("draws nothing where the session holds no shape — each of those is a sentence", () => {
    // Named for the shape rather than for the status, and the difference is not
    // cosmetic: this case used to claim it covered "every status but `shown`"
    // while every state in it happened to carry a null suggestion, so the status
    // half of the guard was never exercised at all. The refine case below is the
    // one that tells them apart.
    const asked = withPoint(armed("sign"), [100, 120], "positive");
    expect(first(armed("sign"), SIGN)).toBeNull();
    expect(first(asked, SIGN)).toBeNull();
    expect(first(answered(asked, asked.serial, NOTHING), SIGN)).toBeNull();
    expect(first(refused(asked, asked.serial, "not here yet"), SIGN)).toBeNull();
    expect(first(cleared(shown()), SIGN)).toBeNull();
  });

  it("keeps drawing the held shape while a refine click is still unanswered", () => {
    // `withPoint` keeps the suggestion across the ask precisely so the canvas
    // does not blank and repaint on every press. This used to test `status`, so
    // the renderer discarded what the engine had deliberately kept and the
    // flicker that docstring argues against happened on every refine.
    const refining = withPoint(shown(), [200, 210], "negative");
    expect(refining.status).toBe("asking");

    const painted = first(refining, SIGN);
    expect(painted?.geometry).toEqual(A_BOX);
    // And the newest click is carried with it, so the dots and the shape agree
    // about what is being asked.
    expect(painted?.points).toEqual([
      { point: [100, 120], polarity: "positive" },
      { point: [200, 210], polarity: "negative" },
    ]);
  });

  it("draws nothing for a parked session, which has no class to draw it in (#472)", () => {
    // Constructed, because a parked session cannot reach `shown` — the same
    // belt-and-braces as the kind check below, for a function exported from the
    // package root that a caller could hand anything the type permits.
    const parked: SuggestionState = { ...shown(), labelClass: null };
    expect(first(parked, SIGN)).toBeNull();
  });

  it("draws nothing for a kind that is not one of the two suggestible ones", () => {
    // Unreachable through the route, which narrows to `allowed_geometries` — and
    // still refused here, because this function is exported from the package root
    // and a caller could hand it anything the type permits.
    const path = shown({
      geometry: { type: "polyline", points: [[0, 0], [1, 1]], visibility: undefined },
      confidence: 0.5,
      modelRef: "m@1",
      contour: [],
    });
    expect(first(path, SIGN)).toBeNull();
  });
});

/**
 * Where a model's confidence lives, and where the draw list refuses to carry it.
 *
 * The preview shows the number because it is what an accept-or-reject decision
 * is made on; a committed annotation does not, because by then the decision has
 * been made. The projection is what enforces the second half: a renderer cannot
 * write a score it was never given.
 */
describe("a committed annotation's confidence is not the canvas's business", () => {
  function predicted(overrides: Partial<Annotation> = {}): Annotation {
    return {
      ...annotation("m1"),
      provenance: "model",
      model_ref: "IDEA-Research/grounding-dino-tiny@abc123",
      confidence: 0.62,
      ...overrides,
    };
  }

  function paintOne(one: Annotation): PaintedAnnotation {
    const painted = paintAnnotation(
      createDocument(ASSET, SCHEMA, [one]),
      EMPTY_SELECTION,
      one.id,
      null,
    );
    if (painted === null) throw new Error("the fixture must paint; a null here is a broken test");
    return painted;
  }

  it("hands the renderer neither the score nor who produced it", () => {
    // Absence in the projection, not a rule in the component: a `<text>` that
    // has never been given a confidence cannot start writing one.
    const shape: Record<string, unknown> = { ...paintOne(predicted()) };
    expect("confidence" in shape).toBe(false);
    expect("provenance" in shape).toBe(false);
  });

  it("paints a model's shape exactly as it paints a person's", () => {
    // Every field the two share, and there is now nothing else: the canvas
    // cannot tell them apart, which is the point.
    const mine = paintOne(annotation("m1"));
    const theirs = paintOne(predicted());
    expect(theirs).toEqual({ ...mine, id: theirs.id });
  });

  it("keeps the number on the live preview, which is where the decision is", () => {
    // The one surface in the editor that shows it, and `paintSuggestion` is
    // what puts it there — see the `#424` block above for the full range.
    const asked = withPoint(armed("sign"), [100, 120], "positive");
    const preview = answered(
      asked,
      asked.serial,
      answerOf({
        geometry: { type: "bbox", x: 10, y: 20, width: 30, height: 40 },
        confidence: 0.62,
        modelRef: MODEL_REF,
        contour: [],
      }),
    );
    const declared = SCHEMA.classes.find((one) => one.name === "sign");
    expect(first(preview, declared)?.label).toBe("sign 62%");
  });

  it("spells it one way, so no second surface can disagree with the first", () => {
    // `confidencePercent` is exported for this: whoever shows the number
    // imports it. Two `Math.round`s would be the same quantity in two
    // notations, which is the defect the shared helper exists to prevent.
    expect(confidenceLabel("sign", 0.87)).toBe(`sign ${confidencePercent(0.87)}`);
  });
});

describe("an occluded stretch of a polyline is its own run", () => {
  const POINTS: readonly [number, number][] = [
    [0, 0],
    [10, 0],
    [20, 0],
    [30, 0],
    [40, 0],
  ];

  it("is one solid run when nothing is recorded, or nothing is occluded", () => {
    expect(polylineRuns({ type: "polyline", points: POINTS, visibility: undefined })).toEqual([
      { points: POINTS, occluded: false },
    ]);
    expect(
      polylineRuns({ type: "polyline", points: POINTS, visibility: [2, 0, 2, 0, 2] }),
    ).toEqual([{ points: POINTS, occluded: false }]);
  });

  it("dashes every segment touching an occluded vertex, sharing the joining vertices", () => {
    expect(
      polylineRuns({ type: "polyline", points: POINTS, visibility: [2, 2, 1, 2, 2] }),
    ).toEqual([
      { points: [POINTS[0], POINTS[1]], occluded: false },
      { points: [POINTS[1], POINTS[2], POINTS[3]], occluded: true },
      { points: [POINTS[3], POINTS[4]], occluded: false },
    ]);
  });

  it("keeps a run of occluded vertices in one piece, to the end of the line", () => {
    expect(
      polylineRuns({ type: "polyline", points: POINTS, visibility: [0, 2, 2, 1, 1] }),
    ).toEqual([
      { points: [POINTS[0], POINTS[1], POINTS[2]], occluded: false },
      { points: [POINTS[2], POINTS[3], POINTS[4]], occluded: true },
    ]);
  });
});

describe("the vertex the panel points at", () => {
  it("resolves to where the vertex is drawn, in its class colour", () => {
    const document = sceneDocument();
    const painted = paintHighlightedVertex(document, { id: PATH_ID, index: 1 });
    expect(painted).toEqual({
      index: 1,
      point: [620, 300],
      color: paintAnnotation(document, EMPTY_SELECTION, PATH_ID, null)?.color,
    });
  });

  it("draws nothing for no highlight, a box, a missing shape or an index past the end", () => {
    const document = sceneDocument();
    expect(paintHighlightedVertex(document, null)).toBeNull();
    expect(paintHighlightedVertex(document, { id: BOX_ID, index: 0 })).toBeNull();
    expect(paintHighlightedVertex(document, { id: "gone", index: 0 })).toBeNull();
    expect(paintHighlightedVertex(document, { id: PATH_ID, index: 3 })).toBeNull();
  });
});

describe("how sure a model was, in three words", () => {
  it("splits at 80% and 50%, and says nothing for a model that reported nothing", () => {
    expect(confidenceTier(0.8)).toBe("high");
    expect(confidenceTier(0.79)).toBe("medium");
    expect(confidenceTier(0.5)).toBe("medium");
    expect(confidenceTier(0.49)).toBe("low");
    expect(confidenceTier(null)).toBeNull();
  });
});

describe("a tag's ink reads on its class colour", () => {
  it("is dark on a light or saturated-warm colour and white on a deep one", () => {
    expect(inkOn("#f97316")).toBe(DARK_INK);
    expect(inkOn("#facc15")).toBe(DARK_INK);
    expect(inkOn("#8b5cf6")).toBe(WHITE_INK);
    expect(inkOn("#1d4ed8")).toBe(WHITE_INK);
  });

  it("reads every spelling the schema may store, and the hue classColor derives", () => {
    expect(inkOn("#fff")).toBe(DARK_INK);
    expect(inkOn("rgb(0 0 0)")).toBe(WHITE_INK);
    expect(inkOn("rgb(250, 204, 21)")).toBe(DARK_INK);
    expect(inkOn("hsl(60 72% 58%)")).toBe(DARK_INK);
    expect(inkOn("hsl(240 72% 58%)")).toBe(WHITE_INK);
  });

  it("falls back to white for a colour it cannot read", () => {
    expect(inkOn("rebeccapurple")).toBe(WHITE_INK);
  });
});

describe("an object's number is the panel's", () => {
  it("counts the drawn objects in draw order from one, and skips the tags", () => {
    const document = createDocument(ASSET, SCHEMA, [annotation("a"), tag("t"), annotation("b")]);
    expect([...objectNumbers(document)]).toEqual([
      ["a", 1],
      ["b", 2],
    ]);
  });
});

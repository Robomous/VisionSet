/**
 * The press routing `AnnotatorCanvas` applies before the suggest prompt, the
 * brush and the pose tool. `null` is "do the press's own job" (ask, paint,
 * place); a selection is "pick, and ask for the select tool" — so a `null` here
 * is what leaves `onSuggestPoint` called, and a selection is what leaves it
 * uncalled.
 */

import { describe, expect, it } from "vitest";

import { assetTolerances } from "../../core/geometry/tolerance";
import { NO_MODIFIERS } from "../../core/interaction/events";
import type { Modifiers } from "../../core/interaction/events";
import { transition } from "../../core/interaction/machine";
import { IDLE } from "../../core/interaction/state";
import { armed, detecting, withPoint } from "../../core/interaction/suggestion";
import type { Scene } from "../../core/interaction/target";
import {
  BOX_BODY,
  BOX_ID,
  EMPTY_POINT,
  POLY_ID,
  sceneDocument,
} from "../../core/interaction/_scene";
import { selectionOf } from "../../core/state/selection";
import type { AnnotationDocument } from "../../core/state/document";
import { smartPick } from "./smartPick";
import type { RoutedPress } from "./smartPick";
import { withoutHidden } from "./visibility";

function sceneOf(document: AnnotationDocument = sceneDocument(), selection = selectionOf([])): Scene {
  return { document, selection, tolerances: assetTolerances(1) };
}

const held = (key: keyof Modifiers): Modifiers => ({ ...NO_MODIFIERS, [key]: true });

const FRESH_PRESSES: readonly RoutedPress[] = [
  { kind: "suggest", suggestion: armed("sign") },
  { kind: "mask" },
  { kind: "keypoints", placing: false },
];

describe("a fresh adapter-routed press on a visible annotation picks it", () => {
  for (const press of FRESH_PRESSES) {
    it(`${press.kind}: selects the annotation alone`, () => {
      expect(smartPick(press, sceneOf(), BOX_BODY, NO_MODIFIERS, false)).toEqual(selectionOf([BOX_ID]));
    });

    it(`${press.kind}: ctrl and meta toggle it into the selection`, () => {
      const scene = sceneOf(sceneDocument(), selectionOf([POLY_ID]));
      for (const key of ["ctrl", "meta"] as const) {
        expect(smartPick(press, scene, BOX_BODY, held(key), false), key).toEqual(selectionOf([POLY_ID, BOX_ID]));
      }
    });

    it(`${press.kind}: empty canvas does the press's own job`, () => {
      expect(smartPick(press, sceneOf(), EMPTY_POINT, NO_MODIFIERS, false)).toBeNull();
    });

    it(`${press.kind}: Shift and the draw-over toggle do the press's own job over it`, () => {
      expect(smartPick(press, sceneOf(), BOX_BODY, held("shift"), false)).toBeNull();
      expect(smartPick(press, sceneOf(), BOX_BODY, NO_MODIFIERS, true)).toBeNull();
    });

    it(`${press.kind}: a hidden annotation is not there to pick`, () => {
      const scene = sceneOf(withoutHidden(sceneDocument(), new Set([BOX_ID])));
      expect(smartPick(press, scene, BOX_BODY, NO_MODIFIERS, false)).toBeNull();
    });
  }
});

describe("a press inside a gesture already begun continues it", () => {
  const session = armed("sign");
  const refining = [
    ["a point placed and asking", withPoint(session, [10, 10], "positive")],
    ["a proposal on screen", { ...withPoint(session, [10, 10], "positive"), status: "shown" as const }],
    ["an answer of nothing", { ...withPoint(session, [10, 10], "positive"), status: "none" as const }],
    ["a detection in flight", detecting(session)],
  ] as const;

  for (const [what, suggestion] of refining) {
    it(`suggest with ${what} asks rather than picks`, () => {
      expect(smartPick({ kind: "suggest", suggestion }, sceneOf(), BOX_BODY, NO_MODIFIERS, false)).toBeNull();
    });
  }

  it("suggest: an alt press is a negative point, even on a fresh session", () => {
    expect(smartPick({ kind: "suggest", suggestion: session }, sceneOf(), BOX_BODY, held("alt"), false)).toBeNull();
  });

  it("keypoints: a pose with joints placed takes the next joint", () => {
    expect(smartPick({ kind: "keypoints", placing: true }, sceneOf(), BOX_BODY, NO_MODIFIERS, false)).toBeNull();
  });
});

describe("the machine reads the same visible document", () => {
  it("a bbox press over a hidden annotation draws rather than picks", () => {
    const document = withoutHidden(sceneDocument(), new Set([BOX_ID]));
    const turn = transition(
      IDLE,
      { type: "pointer-down", point: BOX_BODY, button: "primary", modifiers: NO_MODIFIERS },
      {
        document,
        selection: selectionOf([]),
        tool: "bbox",
        tolerances: assetTolerances(1),
        labelClass: "sign",
        mint: () => "n1",
      },
    );
    expect(turn.state).toMatchObject({ type: "drawing-bbox" });
    expect(turn.state).not.toHaveProperty("pressedOn");
  });
});

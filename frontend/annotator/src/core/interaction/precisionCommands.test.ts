import { describe, expect, it } from "vitest";

import { polygonArea } from "../geometry/topology";
import type { Command } from "../state/commandLog";
import { annotationById, annotationsInDrawOrder, createDocument, type AnnotationDocument } from "../state/document";
import { AnnotatorStore } from "../state/store";
import { ASSET, SCHEMA } from "../state/_sample";
import type { Annotation, Geometry, Point } from "../types";
import { BOX_ID, OBB_ID, PATH_ID, POLY_ID, box, path, polygon, rotatedBox } from "./_scene";
import {
  alignCommand,
  alignRefusal,
  applySimplifiedPolygonCommand,
  deletePolygonVertexCommand,
  deletePolygonVertexRefusal,
  distributeCommand,
  distributeRefusal,
  insertPolygonVertexAfterCommand,
  mergePolygonsCommand,
  mergePolygonsRefusal,
  nudgeCommand,
  nudgePolygonVertexCommand,
  nudgeRefusal,
  rotateByStepCommand,
  rotateByStepRefusal,
  selectionTransforms,
  setBboxCommand,
  setBboxRefusal,
  setObbCommand,
  setObbRefusal,
  simplifyPolygonPreview,
  snapPolygonVertexCommand,
  splitPolygonCommand,
  splitPolygonRefusal,
} from "./precisionCommands";

const TAG_ID = "tag";

/** A model proposal: every field a correction must carry through untouched. */
function proposed(annotation: Annotation): Annotation {
  return {
    ...annotation,
    attributes: { occluded: true },
    provenance: "model",
    model_ref: "detector@3",
    confidence: 0.82,
    job_id: "job-7",
    inference: { model_id: "m", model_revision: "r", task: null, prompt: null, runtime: null },
  };
}

function tag(): Annotation {
  return { ...box(), id: TAG_ID, geometry: { type: "classification_tag" } };
}

function documentWith(...annotations: Annotation[]): AnnotationDocument {
  return createDocument(ASSET, SCHEMA, annotations);
}

function scene(): AnnotationDocument {
  return documentWith(proposed(box()), proposed(polygon()), path(), proposed(rotatedBox()), tag());
}

function pointsOf(geometry: Geometry | undefined): readonly Point[] {
  if (geometry?.type !== "polygon" && geometry?.type !== "polyline") throw new Error("no points");
  return geometry.points;
}

function geometryOf(store: AnnotatorStore, id: string): Geometry | undefined {
  return annotationById(store.document, id)?.geometry;
}

/** Executes `command` as one step, then undoes it, asserting the document is back exactly. */
function oneStep(document: AnnotationDocument, command: Command | null): AnnotatorStore {
  expect(command).not.toBeNull();
  const store = new AnnotatorStore(document);
  store.execute(command!);
  expect(store.canUndo).toBe(true);
  const after = store.document;
  store.undo();
  expect(store.canUndo).toBe(false);
  expect(annotationsInDrawOrder(store.document)).toEqual(annotationsInDrawOrder(document));
  store.redo();
  expect(store.document).toBe(after);
  return store;
}

function withoutGeometry(annotation: Annotation | undefined): Omit<Annotation, "geometry"> | undefined {
  if (annotation === undefined) return undefined;
  return Object.fromEntries(Object.entries(annotation).filter(([key]) => key !== "geometry")) as Omit<Annotation, "geometry">;
}

describe("selection transforms", () => {
  it("offers what every selected geometry supports", () => {
    const document = scene();
    expect(selectionTransforms(document, [BOX_ID])).toMatchObject({ translate: true, numeric: "bbox", rotateStep: false, vertices: false });
    expect(selectionTransforms(document, [OBB_ID])).toMatchObject({ translate: true, numeric: "obb", rotateStep: true });
    expect(selectionTransforms(document, [POLY_ID])).toMatchObject({ vertices: true, simplify: true, split: true, merge: false, numeric: null });
    expect(selectionTransforms(document, [BOX_ID, POLY_ID, PATH_ID, OBB_ID])).toMatchObject({
      translate: true,
      rotateStep: false,
      numeric: null,
      vertices: false,
      refusal: null,
    });
  });

  it("turns translation off for a selection holding a tag, an unknown id, or nothing", () => {
    const document = scene();
    expect(selectionTransforms(document, [BOX_ID, TAG_ID])).toMatchObject({ translate: false, refusal: "not-editable" });
    expect(selectionTransforms(document, [BOX_ID, "gone"])).toMatchObject({ translate: false, refusal: "missing" });
    expect(selectionTransforms(document, [])).toMatchObject({ translate: false, refusal: "empty-selection" });
  });

  it("offers merge for exactly two polygons", () => {
    const other = { ...polygon(), id: "poly-2" };
    expect(selectionTransforms(documentWith(polygon(), other), [POLY_ID, "poly-2"]).merge).toBe(true);
  });
});

describe("nudge", () => {
  it("moves the whole selection as one undo step and keeps every other field", () => {
    const document = scene();
    const ids = [BOX_ID, POLY_ID, PATH_ID, OBB_ID];
    const store = oneStep(document, nudgeCommand(document, ids, 10, -1));
    expect(geometryOf(store, BOX_ID)).toEqual({ type: "bbox", x: 110, y: 99, width: 80, height: 60 });
    expect(geometryOf(store, OBB_ID)).toMatchObject({ cx: 190, cy: 379 });
    expect(withoutGeometry(annotationById(store.document, BOX_ID))).toEqual(withoutGeometry(annotationById(document, BOX_ID)));
  });

  it("leaves provenance, model reference, confidence, job and inference on a nudged proposal", () => {
    const document = scene();
    const store = oneStep(document, nudgeCommand(document, [BOX_ID, OBB_ID], 5, 5));
    for (const id of [BOX_ID, OBB_ID]) {
      expect(annotationById(store.document, id)).toMatchObject({
        provenance: "model",
        model_ref: "detector@3",
        confidence: 0.82,
        job_id: "job-7",
        inference: { model_id: "m", model_revision: "r" },
        attributes: { occluded: true },
      });
    }
  });

  it("cuts the delta for the whole group at the frame edge", () => {
    const document = scene();
    const store = new AnnotatorStore(document);
    store.execute(nudgeCommand(document, [BOX_ID, PATH_ID], 50, 0)!);
    expect(geometryOf(store, BOX_ID)).toMatchObject({ x: 120 });
    expect(pointsOf(geometryOf(store, PATH_ID))[1]).toEqual([640, 300]);
  });

  it("refuses a tag, a non-finite step, nothing selected, and a step that moves nothing", () => {
    const document = scene();
    expect(nudgeRefusal(document, [BOX_ID, TAG_ID], 1, 0)).toBe("not-editable");
    expect(nudgeRefusal(document, [BOX_ID], NaN, 0)).toBe("non-finite");
    expect(nudgeRefusal(document, [], 1, 0)).toBe("empty-selection");
    expect(nudgeRefusal(document, ["gone"], 1, 0)).toBe("missing");
    const corner = documentWith({ ...box(), geometry: { type: "bbox", x: 0, y: 0, width: 10, height: 10 } });
    expect(nudgeRefusal(corner, [BOX_ID], -1, 0)).toBe("unchanged");
    expect(nudgeCommand(corner, [BOX_ID], -1, 0)).toBeNull();
  });
});

function boxAt(id: string, x: number, y: number, width: number, height: number): Annotation {
  return proposed({ ...box(), id, geometry: { type: "bbox", x, y, width, height } });
}

function arranged(): AnnotationDocument {
  return documentWith(boxAt("a", 100, 50, 40, 40), boxAt("b", 200, 120, 60, 40), boxAt("c", 500, 300, 20, 20), tag());
}

describe("align", () => {
  const ids = ["a", "b", "c"];

  it("lines every shape up on the selection's edge or middle as one undo step", () => {
    const document = arranged();
    const left = oneStep(document, alignCommand(document, ids, "left"));
    expect(ids.map((id) => geometryOf(left, id))).toEqual([
      { type: "bbox", x: 100, y: 50, width: 40, height: 40 },
      { type: "bbox", x: 100, y: 120, width: 60, height: 40 },
      { type: "bbox", x: 100, y: 300, width: 20, height: 20 },
    ]);
    const right = oneStep(document, alignCommand(document, ids, "right"));
    expect(ids.map((id) => (geometryOf(right, id) as { x: number }).x)).toEqual([480, 460, 500]);
    const top = oneStep(document, alignCommand(document, ids, "top"));
    expect(ids.map((id) => (geometryOf(top, id) as { y: number }).y)).toEqual([50, 50, 50]);
    const bottom = oneStep(document, alignCommand(document, ids, "bottom"));
    expect(ids.map((id) => (geometryOf(bottom, id) as { y: number }).y)).toEqual([280, 280, 300]);
    const middle = oneStep(document, alignCommand(document, ids, "centre-x"));
    expect(ids.map((id) => (geometryOf(middle, id) as { x: number; width: number }).x + 0.5 * (geometryOf(middle, id) as { width: number }).width)).toEqual([310, 310, 310]);
    oneStep(document, alignCommand(document, ids, "centre-y"));
  });

  it("aligns a polygon, a polyline and a rotated box by their extents", () => {
    const document = scene();
    const store = oneStep(document, alignCommand(document, [POLY_ID, PATH_ID, OBB_ID], "left"));
    expect(pointsOf(geometryOf(store, POLY_ID))[0][0]).toBeCloseTo(180 - 44.641, 2);
    expect(pointsOf(geometryOf(store, PATH_ID))[0][0]).toBeCloseTo(180 - 44.641, 2);
    expect(geometryOf(store, OBB_ID)).toEqual(geometryOf(new AnnotatorStore(document), OBB_ID));
  });

  it("keeps every field but geometry, and leaves a shape already in place untouched", () => {
    const document = arranged();
    const store = oneStep(document, alignCommand(document, ids, "right"));
    for (const id of ids) {
      expect(withoutGeometry(annotationById(store.document, id))).toEqual(withoutGeometry(annotationById(document, id)));
    }
    expect(annotationById(store.document, "c")).toBe(annotationById(document, "c"));
  });

  it("refuses fewer than two shapes, a tag, nothing moving, and a shape that would leave the frame", () => {
    const document = arranged();
    expect(alignRefusal(document, ["a"], "left")).toBe("too-few-selected");
    expect(alignRefusal(document, [], "left")).toBe("empty-selection");
    expect(alignRefusal(document, ["a", TAG_ID], "left")).toBe("not-editable");
    expect(alignRefusal(document, ["a", "gone"], "left")).toBe("missing");
    expect(alignRefusal(documentWith(boxAt("a", 10, 10, 20, 20), boxAt("b", 10, 60, 20, 20)), ["a", "b"], "left")).toBe("unchanged");
    const overhang = documentWith(boxAt("a", 100, 50, 40, 40), proposed({ ...rotatedBox(), geometry: { type: "obb", cx: 5, cy: 100, width: 80, height: 40, angle: 0 } }));
    expect(alignRefusal(overhang, ["a", OBB_ID], "left")).toBe("out-of-frame");
    expect(alignCommand(overhang, ["a", OBB_ID], "left")).toBeNull();
  });
});

describe("distribute", () => {
  const ids = ["a", "b", "c"];

  it("spaces the gaps equally, outermost two fixed, as one undo step", () => {
    const document = arranged();
    const store = oneStep(document, distributeCommand(document, ids, "horizontal"));
    expect(ids.map((id) => (geometryOf(store, id) as { x: number }).x)).toEqual([100, 290, 500]);
    expect(withoutGeometry(annotationById(store.document, "b"))).toEqual(withoutGeometry(annotationById(document, "b")));
    const vertical = oneStep(document, distributeCommand(document, ids, "vertical"));
    expect(ids.map((id) => (geometryOf(vertical, id) as { y: number }).y)).toEqual([50, 175, 300]);
  });

  it("orders by position, not by selection order", () => {
    const document = arranged();
    const store = oneStep(document, distributeCommand(document, ["c", "a", "b"], "horizontal"));
    expect(ids.map((id) => (geometryOf(store, id) as { x: number }).x)).toEqual([100, 290, 500]);
  });

  it("refuses fewer than three shapes, a tag, and shapes already evenly spaced", () => {
    const document = arranged();
    expect(distributeRefusal(document, ["a", "b"], "horizontal")).toBe("too-few-selected");
    expect(distributeRefusal(document, ["a", "b", TAG_ID], "horizontal")).toBe("not-editable");
    const even = documentWith(boxAt("a", 100, 50, 20, 20), boxAt("b", 200, 50, 20, 20), boxAt("c", 300, 50, 20, 20));
    expect(distributeRefusal(even, ids, "horizontal")).toBe("unchanged");
  });

  it("is offered by the selection only from three shapes", () => {
    const document = arranged();
    expect(selectionTransforms(document, ["a"])).toMatchObject({ align: false, distribute: false });
    expect(selectionTransforms(document, ["a", "b"])).toMatchObject({ align: true, distribute: false });
    expect(selectionTransforms(document, ids)).toMatchObject({ align: true, distribute: true });
    expect(selectionTransforms(document, ["a", "b", TAG_ID])).toMatchObject({ align: false, distribute: false });
  });
});

describe("stepped rotation", () => {
  it("turns every selected rotated box as one undo step and keeps provenance", () => {
    const second = { ...rotatedBox(), id: "crate-2", geometry: { ...rotatedBox().geometry, cx: 400 } } as Annotation;
    const document = documentWith(proposed(rotatedBox()), second);
    const store = oneStep(document, rotateByStepCommand(document, [OBB_ID, "crate-2"], 1, 15));
    for (const id of [OBB_ID, "crate-2"]) {
      const geometry = geometryOf(store, id);
      expect(geometry?.type).toBe("obb");
      expect(geometry?.type === "obb" && geometry.angle).toBeCloseTo((45 * Math.PI) / 180, 12);
    }
    expect(annotationById(store.document, OBB_ID)?.provenance).toBe("model");
  });

  it("is unavailable unless every selected annotation is a rotated box", () => {
    const document = scene();
    expect(rotateByStepRefusal(document, [OBB_ID, BOX_ID], 1, 15)).toBe("mixed-selection");
    expect(rotateByStepRefusal(document, [BOX_ID], 1, 15)).toBe("wrong-geometry");
    expect(rotateByStepRefusal(document, [OBB_ID], 1, 0)).toBe("invalid-step");
    expect(rotateByStepCommand(document, [OBB_ID, BOX_ID], 1, 15)).toBeNull();
  });
});

describe("typed values", () => {
  it("sets a box and a rotated box as one undo step each", () => {
    const document = scene();
    const boxed = oneStep(document, setBboxCommand(document, BOX_ID, { x: 1, y: 2, width: 30, height: 40 }));
    expect(geometryOf(boxed, BOX_ID)).toEqual({ type: "bbox", x: 1, y: 2, width: 30, height: 40 });
    const turned = oneStep(document, setObbCommand(document, OBB_ID, { cx: 50, cy: 60, width: 10, height: 30, angleDegrees: 30 }));
    const geometry = geometryOf(turned, OBB_ID);
    expect(geometry?.type).toBe("obb");
    expect(geometry).toMatchObject({ cx: 50, cy: 60, width: 30, height: 10 });
    expect(geometry?.type === "obb" && geometry.angle).toBeCloseTo((-60 * Math.PI) / 180, 12);
    expect(withoutGeometry(annotationById(turned.document, OBB_ID))).toEqual(withoutGeometry(annotationById(document, OBB_ID)));
  });

  it("refuses the wrong geometry, bad values, and values equal to what is there", () => {
    const document = scene();
    expect(setBboxRefusal(document, OBB_ID, { x: 1, y: 2, width: 30, height: 40 })).toBe("wrong-geometry");
    expect(setObbRefusal(document, BOX_ID, { cx: 1, cy: 2, width: 30, height: 40, angleDegrees: 0 })).toBe("wrong-geometry");
    expect(setBboxRefusal(document, TAG_ID, { x: 1, y: 2, width: 30, height: 40 })).toBe("wrong-geometry");
    expect(setBboxRefusal(document, BOX_ID, { x: Infinity, y: 2, width: 30, height: 40 })).toBe("non-finite");
    expect(setBboxRefusal(document, BOX_ID, { x: 1, y: 2, width: 1, height: 40 })).toBe("too-small");
    expect(setBboxRefusal(document, BOX_ID, { x: 630, y: 2, width: 30, height: 40 })).toBe("out-of-frame");
    expect(setBboxRefusal(document, BOX_ID, { x: 100, y: 100, width: 80, height: 60 })).toBe("unchanged");
    expect(setBboxRefusal(document, "gone", { x: 1, y: 2, width: 30, height: 40 })).toBe("missing");
    expect(setBboxRefusal(document, BOX_ID, { x: 1, y: 2, width: 30, height: 40 })).toBeNull();
  });
});

describe("polygon vertices", () => {
  it("inserts at the closing edge's midpoint, nudges and deletes, each one undo step", () => {
    const document = scene();
    const inserted = oneStep(document, insertPolygonVertexAfterCommand(document, POLY_ID, 3));
    expect(pointsOf(geometryOf(inserted, POLY_ID))).toEqual([[300, 300], [400, 300], [400, 380], [300, 380], [300, 340]]);
    const nudged = oneStep(document, nudgePolygonVertexCommand(document, POLY_ID, 1, 10, 1));
    expect(pointsOf(geometryOf(nudged, POLY_ID))[1]).toEqual([410, 301]);
    const deleted = oneStep(document, deletePolygonVertexCommand(document, POLY_ID, 0));
    expect(pointsOf(geometryOf(deleted, POLY_ID))).toHaveLength(3);
  });

  it("refuses deleting below three vertices, a bad index and a non-polygon", () => {
    const triangle = documentWith({ ...polygon(), geometry: { type: "polygon", points: [[0, 0], [10, 0], [0, 10]] } });
    expect(deletePolygonVertexRefusal(triangle, POLY_ID, 0)).toBe("too-few-vertices");
    expect(deletePolygonVertexCommand(triangle, POLY_ID, 0)).toBeNull();
    expect(deletePolygonVertexRefusal(scene(), POLY_ID, 9)).toBe("invalid-vertex");
    expect(deletePolygonVertexRefusal(scene(), PATH_ID, 0)).toBe("wrong-geometry");
    expect(nudgePolygonVertexCommand(scene(), POLY_ID, 0, NaN, 0)).toBeNull();
  });

  it("snaps a vertex onto another shape's vertex within the tolerance", () => {
    const document = scene();
    const near = { ...polygon(), geometry: { type: "polygon", points: [[178, 158], [250, 160], [250, 200]] } } as Annotation;
    const store = oneStep(documentWith(box(), near), snapPolygonVertexCommand(documentWith(box(), near), POLY_ID, 0, 5));
    expect(pointsOf(geometryOf(store, POLY_ID))[0]).toEqual([180, 160]);
    expect(snapPolygonVertexCommand(document, POLY_ID, 0, 5)).toBeNull();
  });
});

describe("simplify", () => {
  const noisy: Annotation = {
    ...proposed(polygon()),
    geometry: { type: "polygon", points: [[300, 300], [350, 300.4], [400, 300], [400, 380], [350, 379.6], [300, 380]] },
  };

  it("previews then applies as one undo step, keeping provenance", () => {
    const document = documentWith(noisy);
    const preview = simplifyPolygonPreview(document, POLY_ID, 1);
    expect(preview.ok && [preview.value.before, preview.value.after]).toEqual([6, 4]);
    if (!preview.ok) return;
    const store = oneStep(document, applySimplifiedPolygonCommand(document, POLY_ID, preview.value.geometry));
    expect(annotationById(store.document, POLY_ID)?.model_ref).toBe("detector@3");
  });

  it("refuses a preview for a non-polygon and an apply that adds vertices or crosses itself", () => {
    const document = documentWith(noisy, box());
    expect(simplifyPolygonPreview(document, BOX_ID, 1)).toEqual({ ok: false, reason: "wrong-geometry" });
    expect(applySimplifiedPolygonCommand(document, POLY_ID, noisy.geometry as never)).toBeNull();
    expect(
      applySimplifiedPolygonCommand(document, POLY_ID, { type: "polygon", points: [[0, 0], [10, 10], [10, 0], [0, 10]] }),
    ).toBeNull();
  });
});

describe("split", () => {
  it("replaces one polygon with two in one undo step; the new half copies every field", () => {
    const document = scene();
    let minted = 0;
    const command = splitPolygonCommand(document, POLY_ID, 0, 2, () => `half-${(minted += 1)}`);
    expect(minted).toBe(1);
    const store = oneStep(document, command);
    const kept = annotationById(store.document, POLY_ID)!;
    const half = annotationById(store.document, "half-1")!;
    expect(withoutGeometry(half)).toEqual({ ...withoutGeometry(kept), id: "half-1" });
    const area = (annotation: Annotation) => polygonArea(pointsOf(annotation.geometry));
    expect(area(kept) + area(half)).toBe(area(polygon()));
  });

  it("explains a refusal", () => {
    expect(splitPolygonRefusal(scene(), POLY_ID, 0, 1)).toBe("adjacent-vertices");
    expect(splitPolygonRefusal(scene(), BOX_ID, 0, 2)).toBe("wrong-geometry");
    expect(splitPolygonRefusal(scene(), POLY_ID, 0, 2)).toBeNull();
  });
});

describe("merge", () => {
  const left: Annotation = proposed(polygon());
  const right: Annotation = {
    ...polygon(),
    id: "poly-2",
    geometry: { type: "polygon", points: [[400, 300], [450, 300], [450, 380], [400, 380]] },
  };

  it("joins into the first in one undo step, removes the second, and keeps the first's fields", () => {
    const document = documentWith(left, right);
    const store = oneStep(document, mergePolygonsCommand(document, POLY_ID, "poly-2"));
    expect(annotationById(store.document, "poly-2")).toBeUndefined();
    const merged = annotationById(store.document, POLY_ID)!;
    expect(withoutGeometry(merged)).toEqual(withoutGeometry(left));
    expect(polygonArea(pointsOf(merged.geometry))).toBe(8000 + 4000);
  });

  it("refuses a different class, a non-polygon, the same id twice, and geometry that cannot join", () => {
    const document = documentWith(left, right, box());
    expect(mergePolygonsRefusal(document, POLY_ID, POLY_ID)).toBe("not-two-polygons");
    expect(mergePolygonsRefusal(document, POLY_ID, BOX_ID)).toBe("not-two-polygons");
    expect(mergePolygonsRefusal(document, POLY_ID, "gone")).toBe("missing");
    const other = documentWith(left, { ...right, label_class: "sign" });
    expect(mergePolygonsRefusal(other, POLY_ID, "poly-2")).toBe("class-differs");
    const apart = documentWith(left, { ...right, geometry: { type: "polygon", points: [[500, 300], [550, 300], [550, 380]] } });
    expect(mergePolygonsRefusal(apart, POLY_ID, "poly-2")).toBe("disjoint");
    expect(mergePolygonsCommand(apart, POLY_ID, "poly-2")).toBeNull();
  });
});

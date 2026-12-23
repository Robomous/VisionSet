/**
 * The TypeScript half of the wire gate.
 *
 * `tests/fixtures/wire_annotations.json` is written by
 * `scripts/export_wire_fixtures.py` from the same pydantic models `openapi.json`
 * is generated from, and kept current by `tests/server/test_wire_fixtures.py`.
 * This file proves the mirror in `types.ts` parses it — which is the only way a
 * package that must not depend on `@visionset/ui-core` can show its hand-written
 * types still agree with the kernel's union.
 *
 * The fixture is loaded by `_fixture.ts`, through `import.meta.url` rather than a
 * relative path, so it does not matter what vitest's working directory is.
 */

import { describe, expect, it } from "vitest";

import { fixture, sampleAnnotation as sample } from "./_fixture";
import {
  ATTRIBUTE_KINDS,
  GEOMETRY_TYPES,
  IMPLEMENTED_GEOMETRY_TYPES,
  isDrawnAnnotation,
  isCuboidScanAnnotation,
  type Annotation,
} from "./types";
import {
  ANNOTATION_CREATE_KEYS,
  ANNOTATION_KEYS,
  ANNOTATION_UPDATE_KEYS,
  WireFormatError,
  parseAnnotation,
  parseAnnotations,
  parseAssetDescriptor,
  parseAttribute,
  parseCalibration,
  parseGeometry,
  parseLabelClass,
  parseSchema,
  parseStoredGeometry,
  toAnnotationCreate,
  toAnnotationUpdate,
} from "./wire";

function drawn(raw: unknown): Annotation {
  const annotation = parseAnnotation(raw);
  if (!isDrawnAnnotation(annotation)) throw new Error("not an annotation the scene holds");
  return annotation;
}

describe("the geometry vocabulary", () => {
  it("names every geometry the kernel can address", () => {
    expect([...GEOMETRY_TYPES].sort()).toEqual([...fixture.geometry_types]);
  });

  it("names exactly the geometries an annotation can carry", () => {
    expect([...IMPLEMENTED_GEOMETRY_TYPES].sort()).toEqual([
      ...fixture.implemented_geometry_types,
    ]);
  });

  it("implements every name in the vocabulary, as the kernel does today", () => {
    expect([...IMPLEMENTED_GEOMETRY_TYPES].sort()).toEqual([...GEOMETRY_TYPES].sort());
  });
});

describe("parsing what the kernel produced", () => {
  it("parses every annotation in the fixture", () => {
    expect(fixture.annotations.length).toBeGreaterThan(0);
    for (const annotation of fixture.annotations) {
      expect(() => parseAnnotation(annotation)).not.toThrow();
    }
  });

  it("round-trips each one without dropping or renaming a field", () => {
    // The parser rebuilds field by field, so re-serializing and comparing to the
    // input is what proves nothing was lost on the way through. A parser that
    // cast instead of rebuilding would pass this while ignoring the payload.
    for (const annotation of fixture.annotations) {
      const parsed = parseAnnotation(annotation);
      expect(JSON.parse(JSON.stringify(parsed))).toEqual(annotation);
    }
  });

  it("finds exactly the keys the Annotation interface declares", () => {
    for (const annotation of fixture.annotations) {
      expect(Object.keys(annotation as object).sort()).toEqual([...ANNOTATION_KEYS].sort());
    }
  });

  it("covers every carryable geometry", () => {
    const seen = new Set(
      fixture.annotations.map((a) => parseAnnotation(a).geometry.type),
    );
    expect([...seen].sort()).toEqual([...IMPLEMENTED_GEOMETRY_TYPES].sort());
  });

  it("reads a polygon point as an [x, y] pair", () => {
    const polygon = fixture.annotations
      .map((a) => parseAnnotation(a).geometry)
      .find((g) => g.type === "polygon");
    expect(polygon).toBeDefined();
    expect(polygon?.type === "polygon" && polygon.points[0]).toEqual([0, 0]);
  });
});

describe("the divergences this file exists to keep closed", () => {
  it('refuses "classification", the value the mirror used to carry', () => {
    // The kernel has always said `classification_tag`. A mismatched spelling must
    // fail loudly rather than parse into a variant that does not exist.
    expect(() => parseGeometry({ type: "classification" })).toThrow(WireFormatError);
    expect(() => parseGeometry({ type: "classification" })).toThrow(/not a GeometryType/);
  });

  it("refuses {x, y} points, the shape the mirror used to carry", () => {
    expect(() =>
      parseGeometry({
        type: "polygon",
        points: [
          { x: 0, y: 0 },
          { x: 10, y: 0 },
          { x: 10, y: 10 },
        ],
      }),
    ).toThrow(/\[x, y\] pair/);
  });

  it("refuses a flattened geometry, the shape the mirror used to carry", () => {
    // `type` used to sit on the annotation itself. It sits on `geometry`.
    const flattened = { ...sample(), type: "bbox" };
    expect(() => parseAnnotation(flattened)).toThrow(/does not declare/);
  });

});

describe("a 3D polyline, carried outside the image scene", () => {
  const PATH = { type: "polyline_3d", points: [[-1.5, 1.2, 8], [-1.4, 1.2, 20]] };

  it("parses as a stored geometry and goes back out byte for byte", () => {
    const withVisibility = { ...PATH, visibility: [2, 1] };
    for (const raw of [PATH, withVisibility]) {
      expect(JSON.parse(JSON.stringify(parseStoredGeometry(raw)))).toStrictEqual(raw);
    }
  });

  it("is refused by the scene's own parser, which draws pixels", () => {
    expect(() => parseGeometry(PATH)).toThrow(/no pixel coordinates of its own/);
  });

  it("refuses a 2D point, a wrong visibility length and an undeclared key", () => {
    expect(() => parseStoredGeometry({ ...PATH, points: [[1, 2], [3, 4]] })).toThrow(
      /\[x, y, z\] triple/,
    );
    expect(() => parseStoredGeometry({ ...PATH, visibility: [2] })).toThrow(
      /names 1 states for 2 points/,
    );
    expect(() => parseStoredGeometry({ ...PATH, z: 1 })).toThrow(/does not declare/);
  });

  it("is told apart from the drawn variants", () => {
    const parsed = parseAnnotations(fixture.annotations);
    const carried = parsed.filter((one) => !isDrawnAnnotation(one));
    expect(carried.map((one) => one.geometry.type)).toEqual(["polyline_3d", "cuboid_3d", "mask", "keypoints"]);
  });
});

describe("keypoints, carried outside the image scene", () => {
  const POSE = { type: "keypoints", points: [[40, 30], [40, 30], [52.5, 61.25]] };

  it("parses the fixture's keypoints and goes back out byte for byte", () => {
    const parsed = parseAnnotations(fixture.annotations).find((one) => one.geometry.type === "keypoints");
    if (parsed === undefined) throw new Error("the fixture carries no keypoints");
    expect(isDrawnAnnotation(parsed)).toBe(false);
    const stored = fixture.annotations.find((one) => (one as { id: string }).id === parsed.id) as {
      geometry: unknown;
    };
    expect(parsed.geometry).toStrictEqual(stored.geometry);
  });

  it("keeps an absent visibility absent, and a present one as given", () => {
    for (const raw of [POSE, { ...POSE, visibility: [2, 1, 0] }]) {
      // What a save sends: an absent visibility stays an absent key.
      expect(JSON.stringify(parseStoredGeometry(raw))).toBe(JSON.stringify(raw));
    }
  });

  it("is refused by the scene's own parser, which draws and edits", () => {
    expect(() => parseGeometry(POSE)).toThrow(/"keypoints" is carried untouched/);
  });

  it("refuses a coordinate that is not a finite number", () => {
    for (const bad of [Number.NaN, Number.POSITIVE_INFINITY, "40", null]) {
      expect(() => parseStoredGeometry({ ...POSE, points: [[bad, 30]] })).toThrow(
        /geometry\.points\[0\]\[0\] must be a finite number/,
      );
    }
    expect(() => parseStoredGeometry({ ...POSE, points: [[40, 30, 1]] })).toThrow(/\[x, y\] pair/);
  });

  it("refuses a visibility state other than 0, 1 or 2", () => {
    for (const bad of [3, -1, 1.5, "2", true, null]) {
      expect(() => parseStoredGeometry({ ...POSE, visibility: [2, bad, 2] })).toThrow(
        /geometry\.visibility\[1\] .* is not one of 0, 1, 2/,
      );
    }
    expect(() => parseStoredGeometry({ ...POSE, visibility: null })).toThrow(/must be an array/);
  });

  it("refuses a visibility not aligned one state per point", () => {
    expect(() => parseStoredGeometry({ ...POSE, visibility: [2, 2] })).toThrow(/names 2 states for 3 points/);
    expect(() => parseStoredGeometry({ ...POSE, visibility: [2, 2, 2, 2] })).toThrow(/names 4 states for 3 points/);
  });

  it("refuses an empty set of points, as the kernel does", () => {
    expect(() => parseStoredGeometry({ ...POSE, points: [] })).toThrow(/geometry\.points must be a non-empty array/);
    expect(parseStoredGeometry({ ...POSE, points: [[40, 30]] })).toStrictEqual({ ...POSE, points: [[40, 30]], visibility: undefined });
  });

  it("refuses a missing points key and an undeclared one", () => {
    expect(() => parseStoredGeometry({ type: "keypoints" })).toThrow(/missing points/);
    expect(() => parseStoredGeometry({ ...POSE, names: ["a"] })).toThrow(/does not declare/);
  });
});

describe("a 3D cuboid, carried outside the image scene", () => {
  const BOX = { type: "cuboid_3d", center: [-2.5, 0.75, 12], size: [4.5, 1.9, 1.6], yaw: 1.2 };

  it("parses as a stored geometry and goes back out byte for byte", () => {
    expect(JSON.parse(JSON.stringify(parseStoredGeometry(BOX)))).toStrictEqual(BOX);
  });

  it("is refused by the scene's own parser, which draws pixels", () => {
    expect(() => parseGeometry(BOX)).toThrow(/"cuboid_3d" has no pixel coordinates of its own/);
  });

  it("refuses a 2D centre, a missing yaw and an undeclared visibility", () => {
    expect(() => parseStoredGeometry({ ...BOX, center: [1, 2] })).toThrow(/\[x, y, z\] triple/);
    expect(() => parseStoredGeometry({ ...BOX, size: [1, 2] })).toThrow(/geometry\.size/);
    const noYaw = { type: BOX.type, center: BOX.center, size: BOX.size };
    expect(() => parseStoredGeometry(noYaw)).toThrow(/missing yaw/);
    expect(() => parseStoredGeometry({ ...BOX, yaw: "1.2" })).toThrow(/geometry\.yaw/);
    expect(() => parseStoredGeometry({ ...BOX, visibility: [2] })).toThrow(/does not declare/);
  });
});

describe("a raster mask, carried outside the image scene", () => {
  const MASK = { type: "mask", size: [4, 6], counts: "0>`0" };

  it("parses the fixture's mask and goes back out byte for byte", () => {
    const parsed = parseAnnotations(fixture.annotations).find((one) => one.geometry.type === "mask");
    if (parsed === undefined) throw new Error("the fixture carries no mask");
    expect(isDrawnAnnotation(parsed)).toBe(false);
    const stored = fixture.annotations.find((one) => (one as { id: string }).id === parsed.id) as {
      geometry: unknown;
    };
    expect(parsed.geometry).toStrictEqual(stored.geometry);
  });

  it("is refused by the scene's own parser, which draws pixels", () => {
    expect(() => parseGeometry(MASK)).toThrow(/"mask" is carried untouched/);
  });

  it("refuses a malformed size, a missing counts and an undeclared key", () => {
    expect(() => parseStoredGeometry({ ...MASK, size: [4] })).toThrow(/\[height, width\] pair/);
    expect(() => parseStoredGeometry({ ...MASK, size: [0, 6] })).toThrow(/geometry\.size\[0\]/);
    expect(() => parseStoredGeometry({ type: "mask", size: [4, 6] })).toThrow(/missing counts/);
    expect(() => parseStoredGeometry({ ...MASK, counts: 1 })).toThrow(/geometry\.counts/);
    expect(() => parseStoredGeometry({ ...MASK, area: 1 })).toThrow(/does not declare/);
  });
});

describe("a rotated box, drawn in pixels", () => {
  const OBB = { type: "obb", cx: 40, cy: 30, width: 24, height: 10, angle: 0.5 };

  it("parses as a drawn geometry and goes back out byte for byte", () => {
    expect(parseGeometry(OBB)).toStrictEqual(OBB);
  });

  it("refuses a missing angle, an undeclared key and a nonfinite value", () => {
    const noAngle = { type: OBB.type, cx: OBB.cx, cy: OBB.cy, width: OBB.width, height: OBB.height };
    expect(() => parseGeometry(noAngle)).toThrow(/missing angle/);
    expect(() => parseGeometry({ ...OBB, x: 0 })).toThrow(/does not declare/);
    expect(() => parseGeometry({ ...OBB, angle: "0.5" })).toThrow(/geometry\.angle/);
  });
});

describe("strictness, so the editor cannot silently erase a field", () => {
  it("refuses an annotation carrying a key the contract does not declare", () => {
    expect(() => parseAnnotation({ ...sample(), reviewed: true })).toThrow(
      /carries reviewed/,
    );
  });

  it("refuses an annotation missing a key the contract declares", () => {
    const missing = sample();
    delete missing["confidence"];
    expect(() => parseAnnotation(missing)).toThrow(/missing confidence/);
  });

  it("refuses a geometry carrying an extra key", () => {
    expect(() =>
      parseGeometry({ type: "bbox", x: 0, y: 0, width: 1, height: 1, rotation: 0 }),
    ).toThrow(/carries rotation/);
  });

  it("refuses a provenance outside the three the domain names", () => {
    expect(() => parseAnnotation({ ...sample(), provenance: "robot" })).toThrow(
      /provenance/,
    );
  });

  it("accepts null for both nullable fields and rejects a wrong type", () => {
    expect(() =>
      parseAnnotation({ ...sample(), model_ref: null, confidence: null }),
    ).not.toThrow();
    expect(() => parseAnnotation({ ...sample(), model_ref: 7 })).toThrow(/model_ref/);
  });
});

describe("rule 4: an input-only mirror survives a server that grew a field", () => {
  // This block exists because two fields added to `SchemaVersionOut` once made
  // `parseSchema` refuse every schema the server sent: it was as exact about keys
  // as the annotation path is. The annotation path *has* to be
  // — it round-trips, so an ignored key is a field the editor erases on save —
  // and none of these four do.

  it("parses a schema carrying a field this build has never heard of", () => {
    const schema = parseSchema({
      project_id: "p",
      version: 3,
      classes: [{ name: "sign", geometries: ["bbox"] }],
      description: "why",
      created_at: "2026-08-02T12:00:00Z",
      published_by: "someone in a later release",
    });
    expect(schema.version).toBe(3);
    expect(schema.classes).toHaveLength(1);
  });

  it("parses a label class and an attribute carrying one too", () => {
    const labelClass = parseLabelClass({
      name: "sign",
      geometries: ["bbox"],
      shortcut_key: "s",
    });
    expect(labelClass.name).toBe("sign");
    const attribute = parseAttribute({ name: "lit", kind: "boolean", helptext: "later" });
    expect(attribute.kind).toBe("boolean");
  });

  it("parses an asset carrying one too, which it always did", () => {
    // The asset parser has always ignored undeclared keys — it names three fields
    // of the eleven an asset carries. Rule 4 is that behaviour named and extended
    // to its three siblings, not a new idea.
    const asset = parseAssetDescriptor({
      id: "a",
      width: 640,
      height: 480,
      ingested_at: "2026-08-02T12:00:00Z",
    });
    expect(asset).toEqual({ id: "a", width: 640, height: 480 });
  });

  it("still refuses one that is missing a key it needs", () => {
    // Tolerating additions is not tolerating absences: a missing key is the
    // server failing to send something the parser reads, which no amount of
    // version skew excuses.
    expect(() => parseSchema({ version: 3, classes: [] })).toThrow(/missing project_id/);
    expect(() => parseLabelClass({ name: "sign" })).toThrow(/missing geometries/);
  });

  it("does not extend that tolerance to the annotation path", () => {
    // The other half of the rule, and the one that would cost data if it moved.
    expect(() => parseAnnotation({ ...sample(), reviewed: true })).toThrow(
      /carries reviewed/,
    );
  });
});

describe("bounds, which belong to the kernel and are not restated here", () => {
  it("accepts a zero-area box", () => {
    // `BboxGeometry` refuses this with a 422. Re-checking it here would be a
    // second copy of a rule that already has an owner — and a half-drawn shape
    // is the document model's question, not the parser's.
    expect(() =>
      parseGeometry({ type: "bbox", x: 0, y: 0, width: 0, height: 0 }),
    ).not.toThrow();
  });

  it("accepts a two-point polygon", () => {
    expect(() =>
      parseGeometry({
        type: "polygon",
        points: [
          [0, 0],
          [1, 1],
        ],
      }),
    ).not.toThrow();
  });
});

describe("the attribute vocabulary", () => {
  it("names every kind the kernel's Attribute accepts", () => {
    // `Attribute.kind` is a Literal spelled inline in the wire model, so nothing
    // structural ties this union to that one. This is the tie.
    expect([...ATTRIBUTE_KINDS].sort()).toEqual([...fixture.attribute_kinds]);
  });
});

describe("parsing the schema the kernel produced", () => {
  it("parses it, and finds a class per carryable geometry", () => {
    const schema = parseSchema(fixture.schema);
    expect([...new Set(schema.classes.flatMap((c) => c.geometries))].sort()).toEqual([
      ...fixture.implemented_geometry_types,
    ]);
  });

  it("round-trips without dropping or renaming a field", () => {
    expect(JSON.parse(JSON.stringify(parseSchema(fixture.schema)))).toEqual(
      fixture.schema,
    );
  });

  it("reads both states of every optional field", () => {
    // The fixture carries a populated class and a bare one precisely so this can
    // be asserted; a mirror only ever handed values leaves the null branch dead.
    const classes = parseSchema(fixture.schema).classes;
    expect(new Set(classes.map((c) => c.color === null))).toEqual(new Set([true, false]));
    expect(new Set(classes.map((c) => c.attributes.length === 0))).toEqual(
      new Set([true, false]),
    );
    const attributes = classes.flatMap((c) => c.attributes);
    expect(new Set(attributes.map((a) => a.options === null))).toEqual(
      new Set([true, false]),
    );
    expect(new Set(attributes.map((a) => a.default === null))).toEqual(
      new Set([true, false]),
    );
  });

  it("carries the version's commit message and the moment it was published", () => {
    // Non-null on purpose: the round-trip above proves the *values* survive, and
    // this proves the fixture is exercising the populated branch rather than
    // agreeing with itself about two nulls.
    const schema = parseSchema(fixture.schema);
    expect(typeof schema.description).toBe("string");
    expect(schema.description).toBeTruthy();
    expect(schema.created_at).toMatch(/^\d{4}-\d{2}-\d{2}T/);
    expect(schema.provenance).toBe("curated");
  });

  it("reads a version that carries none of them, which is every version before #230", () => {
    // All three branches by hand, because the committed fixture can only be in one
    // state at a time and it is populated so the round-trip above means something.
    const bare = { project_id: "p", version: 1, classes: [] };
    const empty = { description: null, created_at: null, provenance: null };
    expect(parseSchema(bare)).toEqual({ ...bare, ...empty });
    expect(parseSchema({ ...bare, ...empty })).toEqual({ ...bare, ...empty });
  });

  it("carries a provenance spelling this build has never heard of", () => {
    // Typed as a bare `string` rather than as a union of the two spellings the
    // server declares today, so a newer server's third value travels through
    // instead of failing the parse — rule 4, and the engine never branches on it.
    const bare = { project_id: "p", version: 1, classes: [] };
    expect(parseSchema({ ...bare, provenance: "imported" }).provenance).toBe("imported");
  });

  it("ignores a key the schema contract does not declare", () => {
    // Rule 4. A schema is input-only, so a key this build does not know is a
    // newer server's field and dropping it loses nothing — where refusing it
    // loses the whole schema.
    const parsed = parseSchema({ project_id: "p", version: 1, classes: [], notes: "hi" });
    expect(parsed.version).toBe(1);
    expect(parsed).not.toHaveProperty("notes");
  });

  it("applies the wire's own defaults when an optional key is absent", () => {
    // Rule 4: the schema is input-only, so absence is legal here where it is not
    // for an annotation. A host assembling a class by hand writes two fields.
    const parsed = parseLabelClass({ name: "sign", geometries: ["bbox"] });
    expect(parsed).toEqual({
      name: "sign",
      geometries: ["bbox"],
      color: null,
      attributes: [],
      keypoints: null,
      text: null,
    });
  });

  it("reads a class's keypoint spec, names in order and edges as given", () => {
    const face = parseSchema(fixture.schema).classes.find((one) => one.name === "face");
    expect(face?.keypoints).toEqual({
      names: ["left_eye", "right_eye", "nose"],
      skeleton: [[2, 0], [0, 1], [1, 2]],
    });
    const bare = parseLabelClass({ name: "pose", geometries: ["keypoints"], keypoints: { names: ["a"] } });
    expect(bare.keypoints).toEqual({ names: ["a"], skeleton: [] });
  });

  it("reads a class's text designation and refuses one that is not its shape", () => {
    const word = parseSchema(fixture.schema).classes.find((one) => one.name === "word");
    expect(word?.text).toEqual({ transcription: "text", legibility: "legible", reading_order: "order" });
    const bare = parseLabelClass({ name: "word", geometries: ["obb"], text: { transcription: "t" } });
    expect(bare.text).toEqual({ transcription: "t", legibility: null, reading_order: null });
    const spec = (text: unknown) => () => parseLabelClass({ name: "word", geometries: ["obb"], text });
    expect(spec([])).toThrow(/class word text must be an object or null/);
    expect(spec({ legibility: "a" })).toThrow(/class word text is missing transcription/);
    expect(spec({ transcription: 3 })).toThrow(/transcription/);
  });

  it("refuses a keypoint spec that is not its shape", () => {
    const spec = (keypoints: unknown) => () =>
      parseLabelClass({ name: "pose", geometries: ["keypoints"], keypoints });
    expect(spec([])).toThrow(/class pose keypoints must be an object or null/);
    expect(spec({ skeleton: [] })).toThrow(/class pose keypoints is missing names/);
    expect(spec({ names: ["a", 1] })).toThrow(/names\[1\] must be a string/);
    expect(spec({ names: ["a", "b"], skeleton: [[0]] })).toThrow(/skeleton\[0\] must be a pair of point indices/);
    expect(spec({ names: ["a", "b"], skeleton: [[0, 1.5]] })).toThrow(/skeleton\[0\]\[1\] must be a point index/);
    expect(spec({ names: ["a", "b"], skeleton: [[-1, 0]] })).toThrow(/skeleton\[0\]\[0\] must be a point index/);
  });

  it("ignores a key the contract does not declare", () => {
    // Reversed with its schema sibling above, for rule 4's reason. Note what is
    // given up: a genuine caller typo — `colour` for `color` — now parses, and
    // the class comes back with the default colour instead of an error. That is
    // the price of surviving a server one version ahead, and `types.ts` is what
    // catches the typo for anyone compiling against this package.
    const parsed = parseLabelClass({ name: "sign", geometries: ["bbox"], colour: "#fff" });
    expect(parsed.name).toBe("sign");
    expect(parsed).not.toHaveProperty("colour");
  });

  it("accepts a class declaring a geometry no annotation can carry", () => {
    // Eight names, three models. A schema may legally say `polyline`; refusing it
    // here would make one such class cost the whole class list.
    const parsed = parseLabelClass({ name: "lane", geometries: ["polyline"] });
    expect(parsed.geometries).toEqual(["polyline"]);
  });

  it("refuses a geometry that is not in the vocabulary at all", () => {
    expect(() => parseLabelClass({ name: "lane", geometries: ["squiggle"] })).toThrow(
      /not a GeometryType/,
    );
    // Every member is checked, not just the first — a loop that returned after
    // one would let the bad half of a mixed class through.
    expect(() => parseLabelClass({ name: "lane", geometries: ["bbox", "squiggle"] })).toThrow(
      /not a GeometryType/,
    );
  });

  it("refuses a class that accepts nothing", () => {
    // The kernel cannot write one, and every reader downstream — `toolFor`
    // included — assumes a class has at least one shape.
    expect(() => parseLabelClass({ name: "lane", geometries: [] })).toThrow(
      /declares no geometries/,
    );
  });

  it("refuses an attribute kind the domain does not have", () => {
    expect(() =>
      parseLabelClass({
        name: "sign",
        geometries: ["bbox"],
        attributes: [{ name: "note", kind: "text" }],
      }),
    ).toThrow(/kind "text" is not one of/);
  });
});

describe("parsing the asset the kernel produced", () => {
  it("takes the three fields an engine can use and ignores the rest", () => {
    const asset = parseAssetDescriptor(fixture.asset);
    expect(Object.keys(asset).sort()).toEqual(["height", "id", "width"]);
    expect(asset.width).toBeGreaterThan(0);
    expect(asset.height).toBeGreaterThan(0);
  });

  it.each([0, -3, 640.5])("refuses an asset whose width is %s", (width) => {
    expect(() => parseAssetDescriptor({ id: "a", width, height: 480 })).toThrow(/positive whole number/);
    expect(() => parseAssetDescriptor({ id: "a", width: 640, height: width })).toThrow(/positive whole number/);
  });

  it("refuses an asset whose dimensions were never measured", () => {
    // `AssetOut.width`/`height` are `int | None` because a pre-pipeline row has
    // never been probed. There is no honest default: geometry here is native
    // pixels, so no frame means nothing to be native to.
    const unmeasured = { ...(fixture.asset as object), width: null, height: null };
    expect(() => parseAssetDescriptor(unmeasured)).toThrow(/no measured width and height/);
  });

  it("takes a point-cloud scan, which has no pixel frame, as 0 x 0", () => {
    const scan = { ...(fixture.asset as object), modality: "point_cloud", width: null, height: null };
    expect(parseAssetDescriptor(scan)).toEqual({
      id: (fixture.asset as { id: string }).id,
      width: 0,
      height: 0,
      modality: "point_cloud",
    });
  });

  it("refuses an asset missing a dimension key entirely", () => {
    // Absent is told apart from null: one is a payload that is not an AssetOut,
    // the other is an AssetOut for an asset nobody has measured.
    const truncated = structuredClone(fixture.asset) as Record<string, unknown>;
    delete truncated["width"];
    expect(() => parseAssetDescriptor(truncated)).toThrow(/missing width/);
  });
});

/**
 * The guard at the head of every parser, which nothing reached until now.
 *
 * Each `parse*` opens by asking whether it was handed the *kind* of thing it
 * parses at all, and every one of those throws was uncovered: the suite above
 * feeds each parser a well-formed payload and then corrupts a **field**, so the
 * shape check itself was never the thing that fired. That is the branch a real
 * caller hits first — a 404 body, an envelope handed over instead of its
 * `items`, `undefined` from a key that moved — and until it is exercised, "the
 * mirror refuses what the kernel would not have produced" is a claim about the
 * field checks only.
 *
 * `null` is in the table on purpose: `typeof null === "object"`, so a guard
 * written as `typeof value === "object"` alone accepts it and fails later with a
 * `TypeError` a caller cannot act on. An array is there for the same reason in
 * the other direction — it *is* an object, and the record parsers must decline
 * it while `parseAnnotations` requires exactly one.
 */
describe("what a parser does with something that is not its shape", () => {
  const NOT_A_RECORD: readonly [string, unknown][] = [
    ["null", null],
    ["undefined", undefined],
    ["an array", []],
    ["a string", "sign"],
    ["a number", 7],
  ];

  // Every exported parser that takes an object, with the noun it calls itself.
  const RECORD_PARSERS: readonly [string, (value: unknown) => unknown, RegExp][] = [
    ["parseGeometry", parseGeometry, /^geometry must be an object$/],
    ["parseAnnotation", parseAnnotation, /^annotation must be an object$/],
    ["parseAttribute", parseAttribute, /^attribute must be an object$/],
    ["parseLabelClass", parseLabelClass, /^label class must be an object$/],
    ["parseSchema", parseSchema, /^schema must be an object$/],
    ["parseAssetDescriptor", parseAssetDescriptor, /^asset must be an object$/],
  ];

  for (const [name, parse, message] of RECORD_PARSERS) {
    for (const [label, value] of NOT_A_RECORD) {
      it(`${name} refuses ${label} as a WireFormatError naming what it wanted`, () => {
        // The type, not merely "it threw": a TypeError escaping here would mean the
        // guard was skipped and something downstream dereferenced the payload.
        expect(() => parse(value)).toThrow(WireFormatError);
        expect(() => parse(value)).toThrow(message);
      });
    }
  }

  it("parseAnnotations requires an array and says so", () => {
    // The one parser whose shape is a list. A single annotation is the mistake
    // worth naming: it is a record, so a record-shaped guard would let it past.
    for (const [, value] of NOT_A_RECORD.filter(([label]) => label !== "an array")) {
      expect(() => parseAnnotations(value)).toThrow(/^annotations must be an array$/);
    }
    expect(() => parseAnnotations(fixture.annotations[0])).toThrow(
      /^annotations must be an array$/,
    );
    expect(parseAnnotations([])).toEqual([]);
  });

  it("refuses a schema whose classes are not a list", () => {
    const wrong = { ...(fixture.schema as object), classes: {} };
    expect(() => parseSchema(wrong)).toThrow(/^schema\.classes must be an array$/);
  });

  it("refuses a polygon whose points are not a list", () => {
    expect(() => parseGeometry({ type: "polygon", points: "0,0" })).toThrow(
      /^geometry\.points must be an array$/,
    );
  });
});

describe("what leaves for the API", () => {
  it("drops id and schema_version from a create", () => {
    // Both are provisional locally and the service owns both, so a field here
    // would be one a client could set and never observe.
    const annotation = drawn(fixture.annotations[0]);
    const create = toAnnotationCreate(annotation);
    expect(Object.keys(create).sort()).toEqual([...ANNOTATION_CREATE_KEYS].sort());
    expect(create).not.toHaveProperty("id");
    expect(create).not.toHaveProperty("schema_version");
  });

  it("carries a pipeline's claim, stages in order, on a model's create and on no other", () => {
    const claim = {
      connection_id: "seg",
      prompt: "box_suggest",
      task: "segment",
      components: [
        { connection_id: "det", component: { role: "detector", model_id: "org/det", model_revision: "main" } },
        { connection_id: "seg", component: { role: "segmenter", model_id: "org/sam", model_revision: "r2" } },
      ],
    };
    const annotation = drawn(fixture.annotations[0]);
    const model = { ...annotation, provenance: "model" as const, model_ref: "org/sam@r2" };
    expect(toAnnotationCreate(model, claim).suggested_by).toEqual(claim);
    expect(toAnnotationCreate({ ...annotation, provenance: "human" }, claim).suggested_by).toBeNull();
  });

  it("carries a browser's claim in its own field, never beside a connection's, and on a model's create only", () => {
    const claim = { prompt: "point_suggest", task: "segment" };
    const annotation = drawn(fixture.annotations[0]);
    const model = { ...annotation, provenance: "model" as const, model_ref: "sam@r1" };
    expect(toAnnotationCreate(model, claim)).toMatchObject({ suggested_by: null, suggested_in_browser: claim });
    const connection = { connection_id: "c", prompt: "point_suggest", task: null };
    expect(toAnnotationCreate(model, connection)).toMatchObject({ suggested_by: connection, suggested_in_browser: null });
    expect(toAnnotationCreate({ ...annotation, provenance: "human" }, claim).suggested_in_browser).toBeNull();
  });

  it("keeps the id on an update and drops asset_id", () => {
    // An update is addressed by id and by nothing else; the stored asset wins, so
    // moving a label to another asset is a delete and an add.
    const annotation = drawn(fixture.annotations[0]);
    const update = toAnnotationUpdate(annotation);
    expect(Object.keys(update).sort()).toEqual([...ANNOTATION_UPDATE_KEYS].sort());
    expect(update.id).toBe(annotation.id);
    expect(update).not.toHaveProperty("asset_id");
    expect(update).not.toHaveProperty("schema_version");
  });

  it("carries the geometry through untouched", () => {
    for (const annotation of parseAnnotations(fixture.annotations).filter(isDrawnAnnotation)) {
      expect(toAnnotationCreate(annotation).geometry).toEqual(annotation.geometry);
      expect(toAnnotationUpdate(annotation).geometry).toEqual(annotation.geometry);
    }
  });

  it("sends a scan's cuboid with its stored provenance, as the scan editor holds it", () => {
    const [cuboid] = parseAnnotations(fixture.annotations).filter(isCuboidScanAnnotation);
    expect(cuboid.geometry.type).toBe("cuboid_3d");
    const update = toAnnotationUpdate(cuboid);
    expect(Object.keys(update).sort()).toEqual([...ANNOTATION_UPDATE_KEYS].sort());
    expect(update.geometry).toEqual(cuboid.geometry);
    expect(update.provenance).toBe(cuboid.provenance);
    expect(Object.keys(toAnnotationCreate(cuboid)).sort()).toEqual([...ANNOTATION_CREATE_KEYS].sort());
  });
});

describe("polyline vertex visibility", () => {
  const POINTS = [
    [0, 0],
    [10, 0],
    [10, 10],
  ];

  it("reads an absent key as unknown, and an unknown polyline goes back out without it", () => {
    const parsed = parseGeometry({ type: "polyline", points: POINTS });
    if (parsed.type !== "polyline") throw new Error("not a polyline");
    expect(parsed.visibility).toBeUndefined();

    // Selected on the raw payload, so a parser that invented a list for an absent
    // key cannot make the case disappear.
    const raw = (fixture.annotations as { geometry: Record<string, unknown> }[]).find(
      (one) => one.geometry["type"] === "polyline" && !("visibility" in one.geometry),
    );
    expect(raw).toBeDefined();
    const annotation = drawn(raw);
    const create = JSON.parse(JSON.stringify(toAnnotationCreate(annotation)));
    const update = JSON.parse(JSON.stringify(toAnnotationUpdate(annotation)));
    expect(create.geometry).toStrictEqual(raw?.geometry);
    expect(update.geometry).toStrictEqual(raw?.geometry);
  });

  it("reads a recorded list and sends it back", () => {
    const parsed = parseGeometry({ type: "polyline", points: POINTS, visibility: [2, 1, 0] });
    expect(parsed).toMatchObject({ visibility: [2, 1, 0] });
    expect(JSON.parse(JSON.stringify(parsed))).toEqual({
      type: "polyline",
      points: POINTS,
      visibility: [2, 1, 0],
    });
  });

  it("refuses a list whose length is not the point count", () => {
    expect(() =>
      parseGeometry({ type: "polyline", points: POINTS, visibility: [2, 1] }),
    ).toThrow(/2 states for 3 points/);
  });

  it("refuses a state outside 0, 1, 2, and a list that is not one", () => {
    expect(() =>
      parseGeometry({ type: "polyline", points: POINTS, visibility: [2, 3, 0] }),
    ).toThrow(/visibility\[1\]/);
    expect(() =>
      parseGeometry({ type: "polyline", points: POINTS, visibility: [2, "1", 0] }),
    ).toThrow(WireFormatError);
    expect(() =>
      parseGeometry({ type: "polyline", points: POINTS, visibility: null }),
    ).toThrow(/must be an array/);
  });

  it("is a polyline key, not a polygon one", () => {
    expect(() =>
      parseGeometry({ type: "polygon", points: POINTS, visibility: [2, 2, 2] }),
    ).toThrow(/does not declare/);
  });
});

describe("parseCalibration", () => {
  const wire = {
    intrinsics: { fx: 1000, fy: 950, cx: 640, cy: 360, skew: 0, width: 1280, height: 720 },
    extrinsics: {
      rotation: [
        [1, 0, 0],
        [0, 1, 0],
        [0, 0, 1],
      ],
      translation: [0, 0, 1.6],
    },
    distortion: { model: "plumb_bob", k1: -0.1, k2: 0.01, p1: 0, p2: 0, k3: 0 },
  };

  it("parses the calibration the kernel serialized", () => {
    const parsed = parseCalibration(fixture.calibration);
    expect(parsed.intrinsics).toEqual({
      fx: 1000,
      fy: 950,
      cx: 640,
      cy: 360,
      skew: 0,
      width: 1280,
      height: 720,
    });
    expect(parsed.distortion).toEqual({
      model: "plumb_bob",
      k1: -0.28,
      k2: 0.09,
      p1: 0.001,
      p2: -0.0015,
      k3: -0.012,
    });
  });

  it("reads CalibrationOut and ignores keys it does not declare", () => {
    const parsed = parseCalibration({ ...wire, measured_on: "2026-01-01" });
    expect(parsed.intrinsics.width).toBe(1280);
    expect(parsed.extrinsics.translation).toEqual([0, 0, 1.6]);
    expect(parsed.distortion?.k1).toBe(-0.1);
    expect(parseCalibration({ ...wire, distortion: null }).distortion).toBeNull();
  });

  it("refuses a distortion model it cannot project through", () => {
    expect(() =>
      parseCalibration({ ...wire, distortion: { ...wire.distortion, model: "fisheye" } }),
    ).toThrow(/fisheye/);
  });

  it("refuses a missing or malformed field", () => {
    const noSkew: Record<string, unknown> = { ...wire.intrinsics };
    delete noSkew["skew"];
    expect(() => parseCalibration({ ...wire, intrinsics: noSkew })).toThrow(/skew/);
    expect(() =>
      parseCalibration({ ...wire, intrinsics: { ...wire.intrinsics, width: 0 } }),
    ).toThrow(WireFormatError);
    expect(() =>
      parseCalibration({ ...wire, extrinsics: { ...wire.extrinsics, rotation: [[1, 0, 0]] } }),
    ).toThrow(/rotation/);
  });
});

describe("a composite inference record", () => {
  const stage = (role: string, model_id: string) => ({
    role,
    model_id,
    model_revision: "r1",
    task: null,
    prompt: null,
    runtime: null,
    parameters: {},
  });
  const withInference = (inference: unknown) => ({ ...sample(), inference });

  it("keeps its stages in order through a parse", () => {
    const record = {
      model_id: "acme/sam",
      model_revision: "r1",
      task: null,
      prompt: null,
      runtime: null,
      minimum_confidence: 0.25,
      components: [stage("detector", "acme/dino"), stage("segmenter", "acme/sam")],
    };
    const parsed = parseAnnotation(withInference(record));
    expect(parsed.inference).toEqual(record);
  });

  it("refuses a floor that is not a number", () => {
    const record = {
      model_id: "acme/sam",
      model_revision: "r1",
      task: null,
      prompt: null,
      runtime: null,
      minimum_confidence: "0.25",
      components: [],
    };
    expect(() => parseAnnotation(withInference(record))).toThrow(/minimum_confidence/);
  });

  it("refuses a stage with a key the contract does not declare", () => {
    const record = {
      model_id: "acme/sam",
      model_revision: "r1",
      task: null,
      prompt: null,
      runtime: null,
      minimum_confidence: 0.25,
      components: [{ ...stage("detector", "acme/dino"), phrase: "a car" }],
    };
    expect(() => parseAnnotation(withInference(record))).toThrow(WireFormatError);
  });
});

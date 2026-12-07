import { describe, expect, it } from "vitest";

import { DRAWING_TOOLS } from "../interaction/tool";
import { DRAWN_GEOMETRY_TYPES, GEOMETRY_TYPES, type GeometryType, type LabelClass } from "../types";
import {
  ANNOTATION_TASKS,
  ANNOTATION_TASK_NAMES,
  GEOMETRY_CAPABILITIES,
  PRECISION_EDITS,
  PRECISION_EDIT_NAMES,
  capabilitiesForClass,
} from "./geometry";

const classOf = (...geometries: GeometryType[]): LabelClass => ({
  name: "thing",
  geometries,
  color: null,
  attributes: [],
});

describe("the capability table", () => {
  it("has a row for every geometry the kernel names, and no other", () => {
    expect(Object.keys(GEOMETRY_CAPABILITIES).sort()).toEqual([...GEOMETRY_TYPES].sort());
  });

  it("puts a geometry in the scene exactly when the scene can hold it", () => {
    const inScene = GEOMETRY_TYPES.filter((type) => GEOMETRY_CAPABILITIES[type].residence === "scene");
    expect([...inScene].sort()).toEqual([...DRAWN_GEOMETRY_TYPES].sort());
  });

  it("offers a creation tool for exactly the geometries the drawing tools draw", () => {
    const withTool = GEOMETRY_TYPES.filter((type) => GEOMETRY_CAPABILITIES[type].create === "tool");
    expect([...withTool].sort()).toEqual([...DRAWING_TOOLS].sort());
  });

  it("lets nothing be edited without being authored in a document the editor holds", () => {
    for (const type of GEOMETRY_TYPES) {
      const row = GEOMETRY_CAPABILITIES[type];
      const held = row.residence === "scene" || row.residence === "layer";
      if (row.edit === "full") {
        expect(held).toBe(true);
        expect(row.persist).toBe("authored");
      }
      if (!held) {
        expect(row.create).toBe("none");
        expect(row.persist).toBe("roundtrip");
      }
    }
  });

  it("paints masks and places poses in layers of their own, and leaves 3D unedited", () => {
    for (const type of ["mask", "keypoints"] as const) {
      expect(GEOMETRY_CAPABILITIES[type]).toMatchObject({ residence: "layer", create: "tool", edit: "full", display: true, select: true });
    }
    for (const type of ["polyline_3d", "cuboid_3d"] as const) {
      expect(GEOMETRY_CAPABILITIES[type].edit).toBe("none");
      expect(GEOMETRY_CAPABILITIES[type].create).toBe("none");
    }
  });
});

describe("the precision-edit table", () => {
  it("has a row for every geometry, naming only known edits", () => {
    expect(Object.keys(PRECISION_EDITS).sort()).toEqual([...GEOMETRY_TYPES].sort());
    for (const type of GEOMETRY_TYPES) {
      for (const edit of PRECISION_EDITS[type]) expect(PRECISION_EDIT_NAMES).toContain(edit);
    }
  });

  it("offers precision edits only on scene geometries the editor fully edits", () => {
    for (const type of GEOMETRY_TYPES) {
      const row = GEOMETRY_CAPABILITIES[type];
      if (PRECISION_EDITS[type].length > 0) {
        expect(row.residence).toBe("scene");
        expect(row.edit).toBe("full");
      }
    }
    expect(PRECISION_EDITS.classification_tag).toEqual([]);
  });

  it("turns only rotated boxes by a step and works vertices only on polygons", () => {
    const having = (edit: string) => GEOMETRY_TYPES.filter((type) => (PRECISION_EDITS[type] as readonly string[]).includes(edit));
    expect(having("rotate-step")).toEqual(["obb"]);
    expect(having("vertices")).toEqual(["polygon"]);
    expect(having("numeric").sort()).toEqual(["bbox", "obb"]);
  });
});

describe("the task table", () => {
  it("names only valid geometries, and each at least once", () => {
    for (const task of ANNOTATION_TASK_NAMES) {
      expect(ANNOTATION_TASKS[task].length).toBeGreaterThan(0);
      for (const type of ANNOTATION_TASKS[task]) {
        expect(GEOMETRY_TYPES).toContain(type);
      }
    }
    expect(Object.keys(ANNOTATION_TASKS).sort()).toEqual([...ANNOTATION_TASK_NAMES].sort());
  });
});

describe("capabilitiesForClass", () => {
  it("reports a mask beside a box as authorable, and 3D beside them as carried only", () => {
    const resolved = capabilitiesForClass(classOf("bbox", "mask", "cuboid_3d"));
    expect(resolved.authorable).toEqual(["bbox", "mask"]);
    expect(resolved.carriedOnly).toEqual(["cuboid_3d"]);
    expect(resolved.geometries.map((g) => g.type)).toEqual(["bbox", "mask", "cuboid_3d"]);
  });

  it("treats a tag and keypoints as authorable and a 3D polyline as not", () => {
    const resolved = capabilitiesForClass(classOf("classification_tag", "keypoints", "polyline_3d"));
    expect(resolved.authorable).toEqual(["classification_tag", "keypoints"]);
    expect(resolved.carriedOnly).toEqual(["polyline_3d"]);
  });

  it("agrees with the drawing tools about what a class can be drawn with", () => {
    for (const type of GEOMETRY_TYPES) {
      const drawable = (DRAWING_TOOLS as readonly string[]).includes(type);
      const authorable = capabilitiesForClass(classOf(type)).authorable.includes(type);
      expect(authorable).toBe(drawable || type === "classification_tag");
    }
  });

  it("takes the class and nothing about which model is connected", () => {
    expect(capabilitiesForClass.length).toBe(1);
  });
});

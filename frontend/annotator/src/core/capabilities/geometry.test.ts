import { describe, expect, it } from "vitest";

import { DRAWING_TOOLS } from "../interaction/tool";
import { DRAWN_GEOMETRY_TYPES, GEOMETRY_TYPES, type GeometryType, type LabelClass } from "../types";
import {
  ANNOTATION_TASKS,
  ANNOTATION_TASK_NAMES,
  GEOMETRY_CAPABILITIES,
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

  it("lets nothing be edited without being authored in the scene", () => {
    for (const type of GEOMETRY_TYPES) {
      const row = GEOMETRY_CAPABILITIES[type];
      if (row.edit === "full") {
        expect(row.residence).toBe("scene");
        expect(row.persist).toBe("authored");
      }
      if (row.residence !== "scene") {
        expect(row.create).toBe("none");
        expect(row.persist).toBe("roundtrip");
      }
    }
  });

  it("says plainly that mask, keypoints and 3D are not edited here", () => {
    for (const type of ["mask", "keypoints", "polyline_3d", "cuboid_3d"] as const) {
      expect(GEOMETRY_CAPABILITIES[type].edit).toBe("none");
      expect(GEOMETRY_CAPABILITIES[type].create).toBe("none");
    }
    expect(GEOMETRY_CAPABILITIES.keypoints.display).toBe(true);
    expect(GEOMETRY_CAPABILITIES.mask.display).toBe(false);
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
  it("reports a mask beside a box as carried only, and the box as authorable", () => {
    const resolved = capabilitiesForClass(classOf("bbox", "mask"));
    expect(resolved.authorable).toEqual(["bbox"]);
    expect(resolved.carriedOnly).toEqual(["mask"]);
    expect(resolved.geometries.map((g) => g.type)).toEqual(["bbox", "mask"]);
  });

  it("treats a tag as authorable and keypoints as not", () => {
    const resolved = capabilitiesForClass(classOf("classification_tag", "keypoints"));
    expect(resolved.authorable).toEqual(["classification_tag"]);
    expect(resolved.carriedOnly).toEqual(["keypoints"]);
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

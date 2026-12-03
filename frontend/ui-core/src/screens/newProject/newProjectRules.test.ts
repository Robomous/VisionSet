import { describe, expect, it } from "vitest";

import { CLASS_PALETTE } from "../../patterns/classFieldsRules";
import {
  assetsBlocker,
  batchBlocker,
  blankClass,
  clashes,
  insertNames,
  lossOf,
  moved,
  nameProblem,
  nextColour,
  pastedNames,
  phaseState,
  phasesFor,
  schemaClasses,
  spentWords,
  type AssetFacts,
  type DraftClass,
} from "./newProjectRules";

const READ = { read: true, decodable: true, importable: true };

function facts(overrides: Partial<AssetFacts>): AssetFacts {
  return { kind: "images", canDecode: true, frame: false, clip: READ, ...overrides };
}

function named(...names: string[]): DraftClass[] {
  const rows: DraftClass[] = [];
  for (const name of names) rows.push({ ...blankClass(rows), name });
  return rows;
}

describe("classes", () => {
  it("reads a pasted list by line, comma, semicolon or tab, dropping blanks and repeats", () => {
    expect(pastedNames("car, bus\nperson;\tCar\n\n bicycle ")).toEqual(["car", "bus", "person", "bicycle"]);
  });

  it("gives each new row a colour no other row uses, and the shapes of the row before it", () => {
    const first = blankClass([]);
    expect(first.color).toBe(CLASS_PALETTE[0]);
    expect(first.geometries).toEqual(["bbox"]);
    const second = blankClass([first], ["polygon"]);
    expect(second.color).toBe(CLASS_PALETTE[1]);
    expect(second.geometries).toEqual(["polygon"]);
    expect(nextColour(CLASS_PALETTE.map((color) => ({ color })))).toBe(CLASS_PALETTE[0]);
  });

  it("puts a pasted list in at the row it was pasted into, the rest following with its shapes", () => {
    const rows = named("car", "");
    const polygon = rows.map((one, at) => (at === 1 ? { ...one, geometries: ["polygon" as const] } : one));
    const next = insertNames(polygon, 1, ["bus", "person"]);
    expect(next.map((one) => one.name)).toEqual(["car", "bus", "person"]);
    expect(next[2]?.geometries).toEqual(["polygon"]);
    expect(new Set(next.map((one) => one.color)).size).toBe(3);
  });

  it("moves a row, and leaves one at an end where it is", () => {
    const rows = named("a", "b", "c");
    expect(moved(rows, rows[2]?.id ?? "", -1).map((one) => one.name)).toEqual(["a", "c", "b"]);
    expect(moved(rows, rows[0]?.id ?? "", -1).map((one) => one.name)).toEqual(["a", "b", "c"]);
  });

  it("says a clash on the second of two names that differ only in case", () => {
    const rows = named("Car", "bus", "car ");
    const found = clashes(rows);
    expect([...found.keys()]).toEqual([rows[2]?.id]);
    expect(found.get(rows[2]?.id ?? "")).toContain("“Car”");
  });

  it("sends the schema the named rows only, trimmed, without their row keys", () => {
    const rows = named(" car ", "");
    expect(schemaClasses(rows)).toEqual([{ name: "car", geometries: ["bbox"], color: CLASS_PALETTE[0], attributes: [] }]);
  });
});

describe("the steps", () => {
  it("asks for a name, and says a taken one ignoring case", () => {
    expect(nameProblem("  ", [])).toBe("Name the project to continue.");
    expect(nameProblem("North-Gate", ["north-gate"])).toContain("“north-gate” is taken");
    expect(nameProblem("east", ["north-gate"])).toBeNull();
  });

  it("does not go on without assets, and says what each kind still needs", () => {
    expect(assetsBlocker(facts({ kind: "none" }))).toBe("Add images, a video or scans to continue.");
    expect(assetsBlocker(facts({ kind: "none", canDecode: false }))).toBe("Add images or scans to continue.");
    expect(assetsBlocker(facts({ kind: "mixed" }))).not.toBeNull();
    expect(assetsBlocker(facts({ kind: "scans" }))).toBe("Choose the scans' frame to continue.");
    expect(assetsBlocker(facts({ kind: "scans", frame: true }))).toBeNull();
    expect(assetsBlocker(facts({ kind: "video", clip: { ...READ, read: false } }))).toBe("Reading the video…");
    expect(assetsBlocker(facts({ kind: "video", clip: { ...READ, decodable: false } }))).not.toBeNull();
    expect(assetsBlocker(facts({ kind: "images" }))).toBeNull();
  });

  it("does not go on from a clip with nothing to cut", () => {
    expect(batchBlocker(facts({ kind: "video", clip: { ...READ, importable: false } }))).toBe("Choose the frames to keep to continue.");
    expect(batchBlocker(facts({ kind: "images" }))).toBeNull();
  });

  it("says what closing would lose, and nothing when nothing was entered", () => {
    expect(lossOf({ name: "", classes: 0, files: 0 })).toBeNull();
    expect(lossOf({ name: "north-gate", classes: 2, files: 1 })).toBe("The name “north-gate”, 2 classes and 1 file will be lost. None of it is saved yet.");
  });
});

describe("creating", () => {
  it("says a write's time in tenths under a minute, and in minutes and seconds past it", () => {
    expect(spentWords(1234)).toBe("1.2s");
    expect(spentWords(74_000)).toBe("1m 14s");
    expect(spentWords(-5)).toBe("0.0s");
  });

  it("uploads images and scans, and cuts a clip here instead", () => {
    expect(phasesFor("images")).toEqual(["project", "schema", "upload", "fill"]);
    expect(phasesFor("video")).toEqual(["project", "schema", "fill"]);
  });

  it("marks the writes before the one under way done, and that one stopped when it failed", () => {
    const order = phasesFor("images");
    expect(phaseState("project", "upload", order, false)).toBe("done");
    expect(phaseState("upload", "upload", order, false)).toBe("running");
    expect(phaseState("upload", "upload", order, true)).toBe("failed");
    expect(phaseState("fill", "upload", order, false)).toBe("waiting");
    expect(phaseState("project", null, order, false)).toBe("waiting");
  });
});

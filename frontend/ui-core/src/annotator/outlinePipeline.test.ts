import { describe, expect, it } from "vitest";

import type { Connection } from "../data/inferenceQueries";
import type { Offer } from "../data/modelOffers";
import { outlinePipeline } from "./suggestModels";

function row(id: string, offers: readonly Offer[], overrides: Partial<Connection> = {}): Connection {
  return { id, name: id, setup_state: "ready", weights_cache: null, offers, ...overrides } as unknown as Connection;
}

const offer = (task: string, prompt: string, produces: string[]): Offer =>
  ({ task, prompt, produces, modality: "image" }) as Offer;

const DETECTS = [offer("detect", "text_detect", ["bbox"])];
const OUTLINES = [offer("segment", "box_suggest", ["polygon"])];
const POLYGON = ["polygon"] as const;

describe("outlinePipeline", () => {
  it("pairs a ready detector with a ready outline model", () => {
    const found = outlinePipeline([row("dino", DETECTS), row("sam", OUTLINES)], POLYGON);
    expect(found?.detector.id).toBe("dino");
    expect(found?.outliner?.id).toBe("sam");
  });

  it("offers nothing for a class that holds no polygon", () => {
    expect(outlinePipeline([row("dino", DETECTS), row("sam", OUTLINES)], ["bbox"])).toBeNull();
  });

  it("never advertises a detector as the outline model, nor the reverse", () => {
    expect(outlinePipeline([row("dino", DETECTS)], POLYGON)).toBeNull();
    expect(outlinePipeline([row("sam", OUTLINES)], POLYGON)).toBeNull();
    expect(outlinePipeline([row("dino", DETECTS), row("pts", [offer("segment", "point_suggest", ["polygon"])])], POLYGON)).toBeNull();
  });

  it("matches each stage against one offer, not against the union of a model's offers", () => {
    const mixed = row("mixed", [offer("detect", "point_suggest", ["bbox"]), offer("segment", "text_detect", ["polygon"])]);
    expect(outlinePipeline([mixed, row("sam", OUTLINES)], POLYGON)).toBeNull();
  });

  it("never uses one connection for both stages", () => {
    const both = row("both", [...DETECTS, ...OUTLINES]);
    expect(outlinePipeline([both], POLYGON)).toBeNull();
    const found = outlinePipeline([both, row("sam", OUTLINES)], POLYGON);
    expect(found?.detector.id).toBe("both");
    expect(found?.outliners.map((one) => one.id)).toEqual(["sam"]);
  });

  it("skips connections that are not ready", () => {
    const pending = row("sam", OUTLINES, { setup_state: "not_set_up" } as Partial<Connection>);
    expect(outlinePipeline([row("dino", DETECTS), pending], POLYGON)).toBeNull();
  });

  it("honours a remembered pick that still fits and never substitutes one that does not", () => {
    const rows = [row("dino", DETECTS), row("a", OUTLINES), row("b", OUTLINES)];
    expect(outlinePipeline(rows, POLYGON, null, "b")?.outliner?.id).toBe("b");
    expect(outlinePipeline(rows, POLYGON)?.outliner?.id).toBe("a");
    const gone = outlinePipeline(rows, POLYGON, null, "gone");
    expect(gone?.outliner).toBeNull();
    expect(gone?.outliners.map((one) => one.id)).toEqual(["a", "b"]);
    expect(outlinePipeline(rows, POLYGON, "dino", "dino")?.outliner).toBeNull();
    expect(outlinePipeline(rows, POLYGON, "gone", "a")).toBeNull();
  });

  it("is unknown while the list is loading", () => {
    expect(outlinePipeline(undefined, POLYGON)).toBeNull();
  });
});

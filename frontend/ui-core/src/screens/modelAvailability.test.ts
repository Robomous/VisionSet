import { describe, expect, it } from "vitest";

import type { Connection, CuratedEntry } from "../data/inferenceQueries";
import { withOffers } from "../testing/offers";
import { unavailableFor, unavailableProse } from "./modelAvailability";
import { preLabelModels, schemaGeometries } from "./preLabelModels";

function row(overrides: Record<string, unknown> = {}): Connection {
  return withOffers({
    id: "c1",
    name: "dino",
    model_id: "acme/dino",
    model_revision: "r1",
    setup_state: "ready",
    allowed_actions: [],
    capabilities: ["text_detect"],
    produces: ["bbox"],
    weights_cache: null,
    ...overrides,
  }) as unknown as Connection;
}

const ASK = { prompt: "text_detect", geometries: ["bbox"] };

describe("unavailableFor", () => {
  it("is null for a ready model with an offer that answers", () => {
    expect(unavailableFor(row(), [ASK], [])).toBeNull();
  });

  it("names what a model serves when none of its offers answers, even before it is set up", () => {
    const sam = row({ capabilities: ["point_suggest"], produces: ["polygon"], setup_state: "not_set_up" });
    const reason = unavailableFor(sam, [ASK], []);
    expect(reason).toEqual({ why: "wrong-offer", serves: sam.offers });
    expect(unavailableProse(reason!)).toBe("Not for this. It answers: Segment from a click.");
  });

  it("points a model that is not set up at its action, only when the wire allows it", () => {
    const unset = row({ setup_state: "not_set_up", allowed_actions: ["download_weights"] });
    expect(unavailableProse(unavailableFor(unset, [ASK], [])!)).toBe("Not set up yet. Download its weights from Models.");
    expect(unavailableProse(unavailableFor(row({ setup_state: "not_set_up" }), [ASK], [])!)).toBe(
      "Not set up yet. Finish setting it up in Models.",
    );
  });

  it("reports this machine's runtime refusal as the catalog states it", () => {
    const entry = {
      model_id: "acme/dino",
      model_revision: "r1",
      runtime: { supported: false, code: "RUNTIME_UNSUPPORTED", reason: "This machine has no usable local runtime." },
    } as unknown as CuratedEntry;
    const reason = unavailableFor(row({ setup_state: "not_set_up" }), [ASK], [entry]);
    expect(unavailableProse(reason!)).toBe("This machine has no usable local runtime.");
  });
});

describe("preLabelModels", () => {
  const detector = row();
  const polygonOnly = row({ id: "c2", name: "polys", produces: ["polygon"] });

  it("filters by the shapes the schema's classes hold and keeps the rest disabled with why", () => {
    const schema = { classes: [{ name: "car", geometries: ["bbox"] }] } as never;
    const listing = preLabelModels([detector, polygonOnly], schemaGeometries(schema), []);
    expect(listing.candidates).toEqual([detector]);
    expect(listing.unavailable.map((one) => [one.connection.id, one.reason.why])).toEqual([["c2", "wrong-offer"]]);
  });

  it("writes only the shapes of the offer that answers, never another offer's", () => {
    const duo = row({
      id: "c3",
      offers: [
        { task: "detect", prompt: "text_detect", produces: ["bbox"], modality: "image" },
        { task: "segment", prompt: "point_suggest", produces: ["mask"], modality: "image" },
      ],
    });
    expect(preLabelModels([duo], undefined, []).writes(duo)).toEqual(["bbox"]);
  });

  it("asks nothing of the shapes while the schema is unread", () => {
    expect(preLabelModels([detector, polygonOnly], undefined, []).candidates).toHaveLength(2);
  });
});

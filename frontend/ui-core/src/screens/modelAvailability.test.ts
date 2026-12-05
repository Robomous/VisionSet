import { describe, expect, it } from "vitest";

import type { Connection, CuratedEntry } from "../data/inferenceQueries";
import { modelsFor } from "../data/modelOffers";
import { entriesOf } from "./inferenceCatalog";
import fixture from "../testing/serverOffers.fixture.json";
import { CLASSIFY_OFFERS, withOffers } from "../testing/offers";
import {
  admissionProse,
  admissionSentence,
  connectionAdmission,
  entryUnavailable,
  localRuntimeRefusal,
  unavailableFor,
  unavailableProse,
} from "./modelAvailability";
import { preLabelModels, schemaGeometries } from "./preLabelModels";

function row(overrides: Record<string, unknown> = {}): Connection {
  return withOffers({
    connection_type: "local",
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
    const sam = row({ capabilities: ["point_suggest"], produces: ["polygon"] });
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

  it("lists a closed-set or no-prompt model and refuses one that is only asked by a click", () => {
    const closed = row({ id: "c4", name: "closed", capabilities: ["class_list"] });
    const bare = row({ id: "c5", name: "bare", capabilities: ["unprompted"] });
    const click = row({ id: "c6", name: "click", capabilities: ["point_suggest"], produces: ["mask"] });
    const listing = preLabelModels([closed, bare, click], ["bbox", "mask"], []);
    expect(listing.candidates).toEqual([closed, bare]);
    expect(listing.unavailable.map((one) => [one.connection.id, one.reason.why])).toEqual([["c6", "wrong-offer"]]);
  });

  describe("a whole-image model", () => {
    const tagger = row({ id: "c7", name: "siglip", produces: ["classification_tag"], offers: CLASSIFY_OFFERS });

    it("is a classify run, and a detector's is not", () => {
      const listing = preLabelModels([detector, tagger], ["bbox", "classification_tag"], []);
      expect(listing.candidates).toEqual([detector, tagger]);
      expect(listing.classifies(tagger)).toBe(true);
      expect(listing.classifies(detector)).toBe(false);
      expect(listing.writes(tagger)).toEqual(["classification_tag"]);
    });

    it("is not offered for a schema with no image-level class, and says what it answers", () => {
      const listing = preLabelModels([detector, tagger], ["bbox"], []);
      expect(listing.candidates).toEqual([detector]);
      expect(listing.unavailable.map((one) => [one.connection.id, one.reason.why])).toEqual([["c7", "wrong-offer"]]);
      expect(unavailableProse(listing.unavailable[0]!.reason)).toBe("Not for this. It answers: Classify from words.");
    });

    it("is the only candidate for a schema of image-level classes alone", () => {
      const listing = preLabelModels([detector, tagger], ["classification_tag"], []);
      expect(listing.candidates).toEqual([tagger]);
      expect(listing.unavailable.map((one) => one.connection.id)).toEqual(["c1"]);
    });

    it("is a classify run only when every offer that answers the schema classifies", () => {
      const both = row({
        id: "c8",
        offers: [
          ...CLASSIFY_OFFERS,
          { task: "detect", prompt: "text_detect", produces: ["bbox"], modality: "image" },
        ],
      });
      expect(preLabelModels([both], ["classification_tag"], []).classifies(both)).toBe(true);
      expect(preLabelModels([both], ["bbox", "classification_tag"], []).classifies(both)).toBe(false);
    });
  });

  it("asks nothing of the shapes while the schema is unread", () => {
    expect(preLabelModels([detector, polygonOnly], undefined, []).candidates).toHaveLength(2);
  });
});

describe("a payload serialized by the real server (stub and sam drivers, python script over visionset.server ConnectionOut and ProviderOut)", () => {
  const entries = entriesOf(fixture.providers as never);
  const [stub, unset] = fixture.connections as unknown as Connection[];

  it("lists a ready stub under both tasks of a point prompt, once each", () => {
    expect(modelsFor([stub!], { task: "detect", prompt: "point_suggest" })).toHaveLength(1);
    expect(modelsFor([stub!], { task: "segment" })).toHaveLength(1);
    expect(modelsFor([stub!], { prompt: "text_detect" })).toHaveLength(0);
  });

  it("says what a not-set-up sam serves, from its catalog entry, under a words ask", () => {
    expect(unset!.offers).toEqual([]);
    const reason = unavailableFor(unset!, [{ prompt: "text_detect", geometries: ["bbox"] }], entries);
    expect(reason?.why).toBe("wrong-offer");
    expect(unavailableProse(reason!)).toContain("Segment from a click");
  });

  it("points a not-set-up sam at its download under a point ask", () => {
    const reason = unavailableFor(unset!, [{ prompt: "point_suggest" }], entries);
    expect(reason).toEqual({ why: "not-set-up", canDownload: true });
  });

  it("reads an RF-DETR-Seg catalog entry as masks from a class list, never boxes", () => {
    const seg = row({
      model_id: "Roboflow/rf-detr-seg-nano",
      model_revision: "472badbc863609789ce1f69311244c670bdfd2b9",
      setup_state: "not_set_up",
      capabilities: [],
      produces: [],
      allowed_actions: ["download_weights"],
    });
    const masks = unavailableFor(seg, [{ task: "segment", prompt: "class_list", geometries: ["mask"] }], entries);
    expect(masks).toEqual({ why: "not-set-up", canDownload: true });
    const boxes = unavailableFor(seg, [{ task: "detect", prompt: "class_list" }], entries);
    expect(boxes?.why).toBe("wrong-offer");
    const polygons = unavailableFor(seg, [{ prompt: "class_list", geometries: ["polygon"] }], entries);
    expect(polygons?.why).toBe("wrong-offer");
  });
});

describe("weights and connection kind", () => {
  it("reads a ready row with damaged weights as damaged, pointing at the check only when the wire allows it", () => {
    const damaged = row({ weights_cache: { status: "damaged" }, allowed_actions: ["check_integrity"] });
    expect(unavailableProse(unavailableFor(damaged, [ASK], [])!)).toBe(
      "Its weights are damaged in the shared cache. Check them from Models, which can repair them.",
    );
    expect(unavailableProse(unavailableFor(row({ weights_cache: { status: "missing" } }), [ASK], [])!)).toBe(
      "Its weights are not in the shared cache.",
    );
  });

  it("reads the runtime refusal of the curated model at any revision, for local connections only", () => {
    const entries = [{ model_id: "acme/dino", model_revision: "r1", runtime: { supported: false, code: "X", reason: "No torch." } }];
    expect(localRuntimeRefusal(row({ model_revision: "r2" }), entries)).toBe("No torch.");
    expect(localRuntimeRefusal(row({ connection_type: "http" }), entries)).toBeNull();
    expect(localRuntimeRefusal(row({ model_id: "acme/other" }), entries)).toBeNull();
  });

  it("names the weights when it points at the download", () => {
    const missing = row({ weights_cache: { status: "missing" }, allowed_actions: ["download_weights"] });
    expect(unavailableProse(unavailableFor(missing, [ASK], [])!)).toBe(
      "Its weights are not in the shared cache. Download them again from Models.",
    );
  });

  it("applies the local runtime refusal to local connections only", () => {
    const entry = { model_id: "acme/dino", model_revision: "r1", offers: [], runtime: { supported: false, code: "X", reason: "No torch." } } as never;
    const remote = row({ connection_type: "http", setup_state: "not_set_up" });
    expect(unavailableFor(remote, [ASK], [entry])?.why).toBe("not-set-up");
  });
});

describe("admission", () => {
  it("says the kernel's two verdict reasons in words, and any other reason as itself", () => {
    expect(admissionProse("denied", "restricted: weights_license")).toBe("Not offered: restricted by its weights licence.");
    expect(admissionProse("pending", "no permissive evidence for: weights_license, training_data, provenance")).toBe(
      "Nothing on record yet permits its weights licence, training data and provenance.",
    );
    expect(admissionProse("denied", "restricted: new_axis")).toBe("Not offered: restricted by its new axis.");
    expect(admissionProse("pending", "Weight licence not reviewed.")).toBe("Weight licence not reviewed.");
    expect(admissionProse("denied", null)).toBe("Not admitted to be offered.");
  });

  it("is its own reason: a denied entry says why, a pending or admitted one is not unavailable", () => {
    const entry = (state: string) => ({ admission: { state, reason: "Weight licence not reviewed." } });
    expect(unavailableProse(entryUnavailable(entry("denied"))!)).toBe("Weight licence not reviewed.");
    expect(entryUnavailable(entry("pending"))).toBeNull();
    expect(entryUnavailable(entry("admitted"))).toBeNull();
  });
});

describe("connectionAdmission", () => {
  const entry = (state: string, reason: string | null) =>
    ({ model_id: "acme/dino", model_revision: "r1", admission: { state, reason } }) as unknown as CuratedEntry;

  it("says nothing until the catalog has been read", () => {
    expect(connectionAdmission(row(), undefined)).toBeUndefined();
  });

  it("reads the catalog entry's verdict for these exact weights, in the New model list's words", () => {
    expect(admissionSentence(connectionAdmission(row(), [entry("admitted", null)])!)).toBe("Admitted.");
    expect(admissionSentence(connectionAdmission(row(), [entry("pending", "no permissive evidence for: weights_license")])!)).toBe(
      "Pending review. Nothing on record yet permits its weights licence.",
    );
    expect(admissionSentence(connectionAdmission(row(), [entry("denied", "restricted: weights_license")])!)).toBe(
      "Not admitted. Not offered: restricted by its weights licence.",
    );
  });

  it("calls weights the catalog does not offer at that revision unreviewed, never admitted", () => {
    const admission = connectionAdmission(row({ model_revision: "r2" }), [entry("admitted", null)]);
    expect(admission?.state).toBe("unreviewed");
    expect(admissionSentence(admission!)).toMatch(/^Unreviewed\. The catalog does not offer these weights/);
  });
});

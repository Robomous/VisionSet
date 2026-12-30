import { describe, expect, it } from "vitest";
import { ApiError } from "./errors.js";
import { consentTitle, describeLossSummary, describeLostDetails, describeTargetDrops, lostAssets, refusalProse, type ClassCompatibility, type ModalityCompatibility } from "./refusals.js";

describe("refusalProse — browser target refusals", () => {
  it("explains that this device is positive-point only, without inventing a server-error sentence", () => {
    const error = new ApiError({
      code: "BROWSER_NEGATIVE_POINTS_UNSUPPORTED",
      message: "unused — REFUSAL_PROSE wins",
    });
    expect(refusalProse(error)).toMatch(/positive-point/i);
    expect(refusalProse(error)).not.toMatch(/could not be reached/i);
  });

  // Every one of these is raised inside the tab by `BrowserSuggestionExecutor`, with no
  // request made. A bare `Error` from there reaches `asApiError`, which stamps it
  // `NETWORK_ERROR` — whose prose blames the server. Each code needs both an entry and
  // this assertion, or that regression reopens silently.
  it.each([
    ["BROWSER_ASSET_CHANGED", /asset changed/i],
    ["BROWSER_ASSET_FRAME_INVALID", /no usable pixel size/i],
    ["BROWSER_INFERENCE_UNAVAILABLE", /could not start the model/i],
    ["BROWSER_INFERENCE_FAILED", /could not answer/i],
  ])("says what happened on this device for %s, never that a server was unreachable", (code, expected) => {
    const error = new ApiError({ code, message: "unused — REFUSAL_PROSE wins" });
    expect(refusalProse(error)).toMatch(expected);
    expect(refusalProse(error)).not.toMatch(/could not be reached/i);
  });
});

describe("refusalProse — RELEASE_HAS_UNREVIEWED_WORK", () => {
  it("names the finish-the-batch remedy and the in-browser consent, not the server message", () => {
    const prose = refusalProse(new ApiError({ code: "RELEASE_HAS_UNREVIEWED_WORK", message: "server wording" }));
    expect(prose).toMatch(/finish the batch/i);
    expect(prose).toMatch(/settle the emptied assets in a correction/i);
    expect(prose).toMatch(/publish anyway/i);
    expect(prose).not.toMatch(/CLI|API/);
    expect(prose).not.toContain("server wording");
  });
});

describe("refusalProse — RELEASE_HAS_DELETED_LABELS", () => {
  it("names the remedies and never offers publishing anyway, which the server would refuse", () => {
    const prose = refusalProse(new ApiError({ code: "RELEASE_HAS_DELETED_LABELS", message: "server wording" }));
    expect(prose).toMatch(/finish the batch/i);
    expect(prose).toMatch(/label them again/i);
    expect(prose).not.toMatch(/publish anyway/i);
    expect(prose).not.toContain("server wording");
  });
});

describe("refusalProse — ANALYTICS_COMPARISON_REFUSED", () => {
  it("says why the sides do not compare and what to choose, not the server message", () => {
    const prose = refusalProse(new ApiError({ code: "ANALYTICS_COMPARISON_REFUSED", message: "server wording" }));
    expect(prose).toMatch(/different projects/);
    expect(prose).toMatch(/choose two/i);
    expect(prose).not.toContain("server wording");
  });
});

describe("refusalProse — CALIBRATION_IN_USE", () => {
  it("returns the fixed sentence, not the server message", () => {
    const prose = refusalProse(new ApiError({ code: "CALIBRATION_IN_USE", message: "server wording" }));
    expect(prose).toMatch(/already carry 3D labels drawn in their declared frame/);
    expect(prose).not.toContain("server wording");
  });
});

describe("describeTargetDrops — a cropping resize", () => {
  const yolo = { label: "YOLO11", geometries: ["bbox", "polygon"] };
  const row = (status: string, annotations: number, cropped_by: string | null, geometry = "bbox"): ClassCompatibility =>
    ({ label_class: "sign", geometry, status, annotations, assets: annotations, reason: null, cropped_by }) as ClassCompatibility;

  it("blames the recipe, not the target, for what the crop cut", () => {
    const sentence = describeTargetDrops(yolo, [row("dropped", 5, "fill"), row("degraded", 2, "fill")]);
    expect(sentence).toBe("The recipe's fill resize would leave 5 boxes cut away and 2 boxes cut down.");
  });

  it("keeps the target's own losses and the crop's apart, each with its own count", () => {
    const sentence = describeTargetDrops(yolo, [row("dropped", 3, null, "polyline"), row("dropped", 5, "fill")]);
    expect(sentence).toBe(
      "YOLO11 accepts boxes and polygons — 3 polylines would be dropped. The recipe's fill resize would leave 5 boxes cut away.",
    );
  });
});

describe("describeTargetDrops — a lossy augmentation", () => {
  const yolo = { label: "YOLO11", geometries: ["bbox", "polygon"] };
  const row = (status: string, annotations: number, augmented_by: string | null, geometry = "bbox"): ClassCompatibility =>
    ({ label_class: "sign", geometry, status, annotations, assets: 1, reason: null, cropped_by: null, augmented_by }) as ClassCompatibility;

  it("blames the recipe's augmentation for the variant copies it cut, never the target", () => {
    const sentence = describeTargetDrops(yolo, [row("dropped", 4, "rotate"), row("degraded", 2, "rotate", "polygon")]);
    expect(sentence).toBe("The recipe's Tilt would leave 4 boxes cut away and 2 polygons cut down in its variants.");
  });

  it("says hidden, not cut, for the labels a dropout's rectangles cover", () => {
    const sentence = describeTargetDrops(yolo, [row("dropped", 4, "coarse_dropout"), row("degraded", 2, "coarse_dropout")]);
    expect(sentence).toBe("The recipe's Cutout would leave 4 boxes hidden past keeping and 2 boxes partly hidden in its variants.");
  });

  it("says hazed, not cut, for the tags fog keeps whole", () => {
    const sentence = describeTargetDrops(yolo, [row("degraded", 6, "fog", "classification_tag")]);
    expect(sentence).toBe("The recipe's fog would leave 6 tags under a haze a weather or visibility class may not survive in its variants.");
  });

  it("titles a consent about fog's hazed tags as tags, not shapes, and keeps the shapes title otherwise", () => {
    const none = { untagged: 0, modalities: [] };
    expect(consentTitle([row("degraded", 6, "fog", "classification_tag")], none, [], false)).toBe("Some tags may not survive the recipe's fog");
    expect(consentTitle([row("degraded", 6, "fog", "classification_tag"), row("dropped", 1, "rotate")], none, [], false)).toBe("Some shapes cannot be exported");
    expect(consentTitle([row("degraded", 6, "fog", "classification_tag")], { untagged: 1, modalities: [] }, [], false)).toBe("Some shapes cannot be exported");
    expect(consentTitle([], none, ["x"], true)).toBe("Some label details cannot be exported");
    expect(consentTitle([], none, ["depth_precision"], true)).toBe("Some details cannot be exported");
    expect(consentTitle([], none, ["depth", "depth_precision"], true)).toBe("Some details cannot be exported");
    expect(consentTitle([], none, ["attributes", "depth_precision"], true)).toBe("Some label details cannot be exported");
  });

  it("keeps the target's losses, the crop's and the augmentation's apart", () => {
    const cropped = { ...row("dropped", 5, null), cropped_by: "fill" } as ClassCompatibility;
    const sentence = describeTargetDrops(yolo, [row("dropped", 3, null, "polyline"), cropped, row("dropped", 1, "rotate")]);
    expect(sentence).toBe(
      "YOLO11 accepts boxes and polygons — 3 polylines would be dropped. " +
        "The recipe's fill resize would leave 5 boxes cut away. The recipe's Tilt would leave 1 box cut away in its variants.",
    );
  });
});

describe("describeTargetDrops — assets left out whole", () => {
  const tags = { label: "Image folders", geometries: ["classification_tag"] };
  const scans = (assets: number, annotations: number): ModalityCompatibility => ({
    modality: "point_cloud",
    assets,
    annotations,
    reason: "unused",
  });
  const report = (fields: Record<string, unknown>) => ({ compatibility: { classes: [], ...fields } });

  it("says nothing more when nothing is left out whole", () => {
    expect(describeTargetDrops(tags, [], lostAssets(report({ untagged_assets: 0, dropped_modalities: [] })))).toBe(
      "Image folders accepts tags only.",
    );
  });

  it("counts one untagged asset in the singular", () => {
    expect(describeTargetDrops(tags, [], lostAssets(report({ untagged_assets: 1, dropped_modalities: [] })))).toBe(
      "Image folders accepts tags only. 1 asset carries no tag and would be left out.",
    );
  });

  it("counts many untagged assets in the plural", () => {
    expect(describeTargetDrops(tags, [], lostAssets(report({ untagged_assets: 1204, dropped_modalities: [] })))).toBe(
      "Image folders accepts tags only. 1,204 assets carry no tag and would be left out.",
    );
  });

  it("names the modality and counts it, singular and plural", () => {
    expect(describeTargetDrops(tags, [], { untagged: 0, modalities: [scans(1, 1)] })).toBe(
      "Image folders accepts tags only. 1 point cloud would be left out, with its 1 annotation.",
    );
    expect(describeTargetDrops(tags, [], { untagged: 0, modalities: [scans(3, 0)] })).toBe(
      "Image folders accepts tags only. 3 point clouds would be left out.",
    );
  });

  it("says both counts together, after the class drops", () => {
    const polylines = { label_class: "lane", geometry: "polyline", status: "dropped", annotations: 2, assets: 1, reason: null, cropped_by: null } as ClassCompatibility;
    const detail = report({ untagged_assets: 7, dropped_modalities: [scans(4, 40)] });
    expect(describeTargetDrops(tags, [polylines], lostAssets(detail))).toBe(
      "Image folders accepts tags only — 2 polylines would be dropped. " +
        "4 point clouds would be left out, with their 40 annotations. 7 assets carry no tag and would be left out.",
    );
  });

  it("reads a report without the fields, or no report, as nothing left out", () => {
    expect(lostAssets(report({}))).toEqual({ untagged: 0, modalities: [] });
    expect(lostAssets(null)).toEqual({ untagged: 0, modalities: [] });
    expect(describeTargetDrops(tags, [], lostAssets(report({})))).toBe("Image folders accepts tags only.");
    expect(describeTargetDrops(tags, [])).toBe("Image folders accepts tags only.");
  });
});

describe("refusalProse — the shared weights cache", () => {
  it.each([
    ["WEIGHTS_DAMAGED", /Repair re-fetches exactly those files/],
    ["WEIGHTS_INCOMPLETE", /Set it up again/],
    ["WEIGHTS_UNVERIFIABLE", /Nothing was changed/],
  ])("words %s with the on-screen remedy rather than the CLI's", (code, expected) => {
    const prose = refusalProse(new ApiError({ code, message: "run its download_weights action" }));
    expect(prose).toMatch(expected);
    expect(prose).not.toMatch(/download_weights/);
  });
});

describe("describeLostDetails", () => {
  it("keeps the label sentence for label facets", () => {
    expect(describeLostDetails("YOLO11", ["attributes", "confidence"])).toBe("YOLO11 does not write the attributes and confidence these labels hold.");
  });

  it("does not call a depth map a label", () => {
    expect(describeLostDetails("KITTI depth", ["depth_precision"])).toBe("KITTI depth rounds depth maps to a 256th of a metre.");
    expect(describeLostDetails("COCO", ["depth"])).toBe("COCO does not write depth maps.");
    expect(describeLostDetails("COCO", ["attributes", "depth"])).toBe("COCO does not write the attributes these labels hold. COCO does not write depth maps.");
  });
});

describe("describeLossSummary", () => {
  const yolo = { label: "YOLO11", geometries: ["bbox"] };
  const row = (augmented_by: string | null, geometry = "bbox"): ClassCompatibility =>
    ({ label_class: "sign", geometry, status: "dropped", annotations: 2, assets: 2, reason: null, augmented_by }) as ClassCompatibility;

  it("counts the augmentations once each, however many rows they split off", () => {
    const rows = ["rotate", "rotate", "shear", "zoom", "translate", "coarse_dropout"].map((op) => row(op));
    expect(describeLossSummary(yolo, rows)).toBe("5 augmentations hide or crop some objects.");
    expect(describeLossSummary(yolo, [row("rotate")])).toBe("1 augmentation hides or crops some objects.");
  });

  it("keeps what the target refuses and what fog hazes apart from the augmentations", () => {
    expect(describeLossSummary(yolo, [row(null, "polygon"), row("rotate"), row("fog", "classification_tag")])).toBe(
      "YOLO11 accepts boxes only — 2 polygons would be dropped. 1 augmentation hides or crops some objects. Fog may leave some tags unrecognizable.",
    );
  });

  it("is the full sentence when no augmentation is involved", () => {
    const rows = [row(null, "polygon")];
    expect(describeLossSummary(yolo, rows)).toBe(describeTargetDrops(yolo, rows));
  });
});

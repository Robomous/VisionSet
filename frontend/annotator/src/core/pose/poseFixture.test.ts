/**
 * The kernel's own pose labels (`tests/fixtures/wire_pose.json`, written by
 * `scripts/export_wire_fixtures.py`) read by this engine: the same slots, the
 * same refusals, and an untouched label that goes back byte for byte.
 */

import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

import { toAnnotationUpdate } from "../wire";
import { poseDocumentFromWire, posesInOrder } from "./poseDocument";
import { classOfPose } from "./poseEdit";
import { poseEditability } from "./posePolicy";

const fixture = JSON.parse(
  readFileSync(new URL("../../../../../tests/fixtures/wire_pose.json", import.meta.url), "utf8"),
) as { asset: unknown; schema: unknown; annotations: { geometry: unknown }[]; proposal_set: { proposals: { geometry: unknown }[] } };

describe("the kernel's pose fixture", () => {
  const document = poseDocumentFromWire(fixture);
  const poses = posesInOrder(document);

  it("loads every keypoints label, a slot per point, in the stored order", () => {
    expect(poses).toHaveLength(fixture.annotations.length);
    poses.forEach((pose, index) => expect(pose.geometry.points).toEqual((fixture.annotations[index]!.geometry as { points: unknown }).points));
  });

  it("lets the named skeleton's pose be corrected and keeps the unnamed one as it is", () => {
    const verdicts = poses.map((pose) => poseEditability(classOfPose(document, pose.label_class), document.asset, pose.geometry));
    expect(verdicts.map((one) => (one.editable ? "editable" : one.reason))).toEqual(["editable", "class-has-no-skeleton"]);
  });

  it("sends an untouched label back as the kernel wrote it", () => {
    poses.forEach((pose, index) => {
      const sent = JSON.parse(JSON.stringify(toAnnotationUpdate(pose).geometry)) as Record<string, unknown>;
      expect(sent).toEqual(fixture.annotations[index]!.geometry);
    });
  });

  it("reads every proposal as a full skeleton", () => {
    const names = classOfPose(document, "person").keypoints?.names ?? [];
    for (const proposal of fixture.proposal_set.proposals) {
      expect((proposal.geometry as { points: unknown[] }).points).toHaveLength(names.length);
    }
  });
});

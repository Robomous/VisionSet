/**
 * `tests/fixtures/wire_pose.json`, written by `scripts/export_wire_fixtures.py`:
 * the kernel's own wire shapes for a COCO-17 `person` class with a named
 * skeleton, a `landmarks` class with none, a person's pose, an imported
 * landmarks pose, and simulated model proposals. Read here so the browser
 * suite and the kernel describe the same labels.
 */

import { readFileSync } from "node:fs";

import type { Wire } from "./_wire";

interface PoseFixture {
  readonly schema: Wire["SchemaVersionOut"];
  readonly annotations: readonly Wire["AnnotationOut"][];
  readonly proposal_set: {
    readonly proposals: readonly {
      readonly confidence: number;
      readonly geometry: Wire["AnnotationOut"]["geometry"];
      readonly label_class: string;
    }[];
    readonly origin: { readonly model_ref: string };
  };
}

const FIXTURE = JSON.parse(
  readFileSync(new URL("../../../tests/fixtures/wire_pose.json", import.meta.url), "utf8"),
) as PoseFixture;

const classNamed = (name: string): Wire["SchemaVersionOut"]["classes"][number] => {
  const found = FIXTURE.schema.classes.find((one) => one.name === name);
  if (found === undefined) throw new Error(`wire_pose.json declares no ${name} class`);
  return found;
};

/** COCO's seventeen joints, with their skeleton. */
export const PERSON = classNamed("person");
/** A keypoints class that names no joints. */
export const LANDMARKS = classNamed("landmarks");
export const JOINTS: readonly string[] = PERSON.keypoints?.names ?? [];

/** The fixture's stored labels and model proposals, moved onto the stub's `asset-1` and its schema version. */
export function seededPoses(): Wire["AnnotationOut"][] {
  const stored = FIXTURE.annotations.map(
    (one, index): Wire["AnnotationOut"] => ({ ...one, id: `stored-${index + 1}`, asset_id: "asset-1", schema_version: 3, job_id: null }),
  );
  const proposed = FIXTURE.proposal_set.proposals.map(
    (one, index): Wire["AnnotationOut"] => ({
      id: `model-${index + 1}`,
      asset_id: "asset-1",
      label_class: one.label_class,
      schema_version: 3,
      geometry: one.geometry,
      attributes: {},
      provenance: "model",
      model_ref: FIXTURE.proposal_set.origin.model_ref,
      confidence: one.confidence,
      job_id: null,
      inference: null,
    }),
  );
  return [...stored, ...proposed];
}

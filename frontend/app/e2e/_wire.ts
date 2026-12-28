/**
 * What the server answers for `allowed_actions`, transcribed for stub routes.
 *
 * The specs here fulfil `**\/api/**` with hand-written bodies, and those bodies
 * are checked at runtime by `@visionset/ui-core`'s generated shape checks — a
 * payload missing a required field is rejected before any screen renders, which
 * is exactly what that gate is for. So a stub has to say what the API says.
 *
 * **Not a rule the app may consult.** Production code never computes which
 * actions are legal; it renders what the wire declared. This is a stand-in for
 * the server, kept in one file rather than copied into four specs for the reason
 * the client-side copy is banned in the first place — copies drift, and a stub
 * that lies about what the server would send is worse than no stub at all.
 *
 * The kernel's own answer lives in `kernel/domain/capabilities.py`, and
 * `tests/kernel/test_capabilities.py` is what holds these values true.
 *
 * ## {@link Wire}, and why a stub body names its shape
 *
 * The runtime checks reject an incomplete body, but they reject it twenty minutes
 * into a browser run and they name the symptom: the screen never rendered, so the
 * spec reports a missing element and a timeout. It never names the field. A stub
 * annotated with the shape it is standing in for fails in the editor instead, and
 * says which field and which file.
 *
 * So a stub body carries `satisfies Wire["ThingOut"]`, and a helper that builds
 * one declares that as its return type. Both check completeness while leaving the
 * literal's own narrow inference intact, which the specs need — they read exact
 * values back out of these objects.
 *
 * Untyped is legitimate in two places and nowhere else: a route outside
 * `openapi.json` that no generated check gates, and a body deliberately malformed
 * to exercise the malformed-response path.
 */

import { readFileSync } from "node:fs";
import path from "node:path";
import type { components } from "@visionset/ui-core";

/** The generated response shapes, under the name a stub spells them with. */
export type Wire = components["schemas"];

/**
 * What `GET /geometries` answers. Read off the kernel-written wire fixture,
 * which `tests/server/test_wire_fixtures.py` holds to `IMPLEMENTED_GEOMETRIES`,
 * so a geometry implemented server-side reaches the stubs with no edit here.
 */
export function geometryPage(): Wire["GeometryPage"] {
  const fixture = JSON.parse(
    readFileSync(path.resolve(import.meta.dirname, "..", "..", "..", "tests", "fixtures", "wire_annotations.json"), "utf8"),
  ) as { readonly implemented_geometry_types: readonly Wire["GeometryType"][] };
  const names = fixture.implemented_geometry_types;
  return { items: names.map((name) => ({ name })), total: names.length };
}

/**
 * A project-list digest with nothing in it — what the kernel says about a
 * project made a moment ago — with whatever a fixture needs to say overridden.
 * The list's rows carry one each since the projects page became a ledger.
 */
export function projectDigest(overrides: Partial<Wire["ProjectDigestOut"]> = {}): Wire["ProjectDigestOut"] {
  return {
    asset_count: 0,
    annotated_asset_count: 0,
    annotated_fraction: 0,
    class_count: 0,
    batch_count: 0,
    frames_left: 0,
    frames_in_review: 0,
    dataset_asset_count: 0,
    latest_release: null,
    last_activity_at: null,
    stage: "empty",
    ...overrides,
  };
}

// `delete` in every row but `completed`, which is `DELETABLE_STATES`.
//
// Keyed and valued by the generated vocabularies rather than by `string`, so a
// member the kernel drops fails here in the editor. It used to be `string[]` on
// the grounds that this file stubs the wire rather than consuming it, and the
// cost was that a drifted member surfaced only as every batch spec timing out,
// because `checks.ts` rejects the payload inside a hook. It is also what lets a
// stub embedding one of these rosters name its own shape at all.
//
// `tests/scripts/wire_rosters.test.mjs` still holds this table and `ui-core`'s
// against each other; typing catches a member that left the vocabulary, and that
// comparison catches the two drifting apart while both remain spellable.
const BATCH_ACTIONS: Record<Wire["BatchState"], readonly Wire["BatchAction"][]> = {
  draft: ["approve", "edit_membership", "rename", "delete"],
  approved: ["start", "repin", "rename", "delete"],
  in_annotation: ["complete", "repin", "pre_label", "rename", "delete"],
  completed: ["promote", "create_correction", "rename"],
};

const JOB_ACTIONS: Record<Wire["AnnotationJobState"], readonly Wire["JobAction"][]> = {
  pending: ["start", "pre_label"],
  in_progress: ["pre_label", "complete"],
  completed: [],
};

const ASSET_ACTIONS: Record<Wire["AssetProgress"], readonly Wire["AssetAction"][]> = {
  unannotated: ["annotate", "observe", "skip"],
  pre_labeled: ["annotate", "skip", "confirm"],
  annotated: ["annotate", "observe", "skip", "submit_for_review"],
  skipped: ["restore"],
  review_pending: ["accept", "return_to_annotator"],
  accepted: [],
};

/**
 * A batch's actions; `complete` needs every asset settled, as a job's does. An open
 * batch must say whether its stubbed progress is settled: the kernel has no default
 * either, because one would declare for a batch nobody tallied.
 */
export function batchActions(state: "in_annotation", options: { settled: boolean }): Wire["BatchAction"][];
export function batchActions(state: Exclude<Wire["BatchState"], "in_annotation">, options?: { settled?: boolean }): Wire["BatchAction"][];
export function batchActions(state: string, options: { settled: boolean }): Wire["BatchAction"][];
export function batchActions(state: string, options: { settled?: boolean } = {}): Wire["BatchAction"][] {
  const { settled } = options;
  if (state === "in_annotation" && settled === undefined) {
    throw new Error("batchActions: an in_annotation batch needs { settled }, derived from its stubbed progress");
  }
  return [...(BATCH_ACTIONS[state as Wire["BatchState"]] ?? [])].filter(
    (action) => settled || action !== "complete",
  );
}

/**
 * A job's actions. Both need the batch open, and `complete` additionally needs
 * every asset settled — the refinement the kernel makes because a job carries
 * its own per-asset map. The stubs here run inside an open batch unless they say
 * otherwise, and none of them asserts on a job's declarations, so `settled`
 * defaults to true.
 */
export function jobActions(
  state: string,
  options: { batchState?: string; settled?: boolean } = {},
): Wire["JobAction"][] {
  const { batchState = "in_annotation", settled = true } = options;
  if (batchState !== "in_annotation") return [];
  return [...(JOB_ACTIONS[state as Wire["AnnotationJobState"]] ?? [])].filter(
    (action) => settled || action !== "complete",
  );
}

/**
 * An asset's actions. `progress` is null exactly while the batch is a draft.
 *
 * `jobState` is the third dimension and defaults to `in_progress`, the
 * state a job is in while somebody is working it — which is what every caller
 * here means. A `completed` job declares nothing on any of its frames, in an
 * open batch as much as in a closed one: completing a job does not complete its
 * batch, so the batch dimension cannot cover this.
 */
export function assetActions(
  progress: string | null,
  options: { batchState?: string; jobState?: string } = {},
): Wire["AssetAction"][] {
  const { batchState = "in_annotation", jobState = "in_progress" } = options;
  if (batchState !== "in_annotation" || progress === null) return [];
  if (jobState === "completed") return [];
  return [...(ASSET_ACTIONS[progress as Wire["AssetProgress"]] ?? [])];
}

/**
 * `asset_withheld` in an open job, keyed `progress/CODE`: what a writable frame
 * still withholds, and the refusal it names. A progress with no key withholds nothing.
 */
const ASSET_WITHHELD: Record<string, readonly Wire["AssetAction"][]> = {
  "pre_labeled/ASSET_NOT_JUDGED": ["observe"],
};

/** A frame's `withheld_actions`, from `ASSET_WITHHELD`; empty wherever `annotate` is not declared. */
export function assetWithheld(
  progress: string | null,
  options: { batchState?: string; jobState?: string } = {},
): Wire["WithheldActionsOut"][] {
  if (progress === null || !assetActions(progress, options).includes("annotate")) return [];
  return Object.entries(ASSET_WITHHELD)
    .filter(([key]) => key.startsWith(`${progress}/`))
    .map(([key, actions]) => ({ code: key.slice(progress.length + 1), actions: [...actions] }));
}


/** The offers a legacy stub's prompt and shapes mean, partitioned by task as the server's adapter does. */
export function offersFor(
  capabilities: readonly string[],
  produces: readonly string[],
): NonNullable<Wire["ConnectionOut"]["offers"]> {
  const taskOf: Record<string, string> = { bbox: "detect", polygon: "segment", mask: "segment" };
  return capabilities.flatMap((prompt) => {
    const byTask = new Map<string, string[]>();
    for (const shape of produces) {
      const task = taskOf[shape];
      if (task !== undefined) byTask.set(task, [...(byTask.get(task) ?? []), shape]);
    }
    return [...byTask].map(([task, shapes]) => ({ task, prompt, produces: shapes, modality: "image" }) as never);
  });
}

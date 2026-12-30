/**
 * One vocabulary for every refusal the kernel can hand a person.
 *
 * ## Why one map and not one per screen
 *
 * A refusal reached the user in three different shapes depending on which screen
 * they were on: the full `{code}: {message}` in six places, a bare
 * `BATCH_NOT_IN_ANNOTATION` badge in three, and a humanized sentence in two —
 * each map written where it was needed and none of them aware of the others.
 * The bare-code sites are the ones worth naming: a kernel identifier in front of
 * a user is not an error message, and removing that class of rendering one screen
 * at a time leaves the rule with nowhere to live.
 *
 * This is that place. A code has one sentence, product-wide, and a screen that
 * wants a remedy adds it *beside* the sentence rather than instead of it.
 *
 * ## The fall-through is deliberate
 *
 * A code with no entry keeps the server's own `message`, which is written for a
 * person and is usually good. Falling through to "Something went wrong" would
 * discard the one description the kernel actually wrote. The code is appended
 * only when there is no message at all — at that point the identifier is the
 * only fact there is, and it is what a bug report should quote.
 *
 * Entries are for codes whose server message is *correct but unhelpful in
 * context*: the kernel says what rule was broken, and the product says what the
 * person can do about it.
 *
 * ## Ten codes are withheld on purpose
 *
 * Seven carry their remedy in the message itself, and each message says
 * something a static sentence here would have to drop:
 *
 * - `LOCAL_INFERENCE_UNAVAILABLE` ends in the install command for the
 *   missing extra;
 * - `INFERENCE_CONNECTION_NOT_RUNNABLE` names what this build does run —
 *   the adapter list to point the connection at, "use a local connection"
 *   for an http one, or which of two providers claiming the same model
 *   type to uninstall;
 * - `INFERENCE_OUT_OF_MEMORY` says which memory ran out on which device,
 *   and the remedy changes with that answer;
 * - `UNSUPPORTED_PROMPT` says what the model does answer — words or
 *   places — and which capability to ask for instead;
 * - `INFERENCE_CONNECTION_NOT_CHECKABLE` says which of two states the
 *   connection is in and names the download that fixes one of them;
 * - `INFERENCE_ENDPOINT_UNAVAILABLE` names the endpoint and what it did —
 *   unreachable, a status, a body outside the contract — and no shorter
 *   sentence keeps the URL;
 * - `KEYPOINT_SKELETON_MISMATCH` lists the pose model's joints in their
 *   order, which is exactly what a keypoints class must name to be asked;
 *
 * A sentence written here would be shorter and would say less, so these
 * fall through by decision rather than by omission.
 *
 * `PROJECT_NAME_TAKEN` and `INFERENCE_CONNECTION_NAME_TAKEN` name the thing
 * in the way in its *stored* casing — `Highway` collides with `highway`, and
 * a person reading "a name like that exists" beside a list that shows no such
 * name needs the one that does. Both messages once also named the workspace,
 * a leak the entries here were written to remove; the kernel dropped it, so
 * the message is now all fact and falls through.
 *
 * `DUPLICATE_CLASSIFICATION_TAG` is withheld for a different reason: its
 * message mixes a leak (an asset id) with a fact (the class name), and a
 * static sentence cannot keep the fact. The real fix is kernel-side.
 *
 * ## Where the code may appear
 *
 * The prose is always the visible notice. The identifier survives only where a
 * bug report can reach it, and which place that is depends on the surface:
 *
 * - an inline notice (`EditorNotice`) puts it in the DOM `title` tooltip —
 *   quotable, never rendered;
 * - a full error state (`ErrorState`) puts it in a secondary mono meta line,
 *   de-duplicated against the sentence;
 * - a bare `Alert` does not carry it at all;
 * - a `FieldError` is a bare `<p role="alert">` with no code slot at all —
 *   the shape most of this file's consumers render.
 *
 * A `Badge` is not on that list because it is not a refusal surface: a
 * code in a badge beside the sentence is the code rendered, not kept, and a
 * `FieldError` that once carried one now carries the prose alone. A settled
 * background job's failure arrives as its sentence and, where the failure was
 * a declared error, the same `error_code` the request path answers — so
 * `jobFailureProse` serves it from this map too, and a job with no code shows
 * its sentence as it is. A code is never invented client-side: that is a
 * fiction a bug report would quote.
 *
 * A code as an `Alert` heading is the shape this map exists to end.
 */

import { asApiError } from "./errors.js";
import { GEOMETRY_LABELS, GEOMETRY_PLURALS } from "./geometryCategory.js";
import type { components } from "../generated/api.js";
import { opWords } from "../screens/dataset/recipe/words";
import { formatCount } from "../lib/format.js";

/**
 * The codes worth restating, and what they say instead.
 *
 * Keyed on the kernel's `code`, which is a stable public contract by
 * construction — `server/errors.py` holds them as literals precisely so a Python
 * rename cannot silently break a client.
 */
export const REFUSAL_PROSE: Record<string, string> = {
  // Projects.
  PROJECT_NOT_FOUND: "That project is no longer on record.",

  // The batch-state family. These three are the ones a capability declaration
  // now pre-empts, so reaching one means the batch moved under the press —
  // another tab, another person — rather than a control that should not have
  // been offered.
  BATCH_NOT_IN_ANNOTATION: "This batch is not open for annotation any more.",
  BATCH_NOT_EDITABLE: "This batch can no longer be edited — only a draft can be.",
  BATCH_NOT_COMPLETE: "Some of this batch's jobs are still unfinished.",
  BATCH_IMMUTABLE: "This batch is completed, and completed batches are kept.",
  BATCH_NOT_FOUND: "That batch is no longer on record.",
  EMPTY_BATCH: "This batch has no assets — add some before approving it.",
  INVALID_TRANSITION: "This has already moved on — reload to see where it is now.",
  // Not the same sentence as INVALID_TRANSITION, though they are neighbours.
  // That one means the move was never allowed from here; this one means it was
  // allowed a moment ago and somebody else got there first — so the remedy names
  // the other person rather than the rule.
  STALE_WRITE: "Someone else changed this while you were working on it — reload to see it.",

  // The annotation-work family — a job, and the assets inside one.
  ASSET_NOT_WRITABLE: "This asset's labeling is settled — its labels cannot be changed here.",
  PROPOSAL_STALE: "The picture, the schema or a model changed since these were proposed — detect again.",
  PROPOSAL_MISMATCH: "These candidates no longer match what was proposed — detect again.",
  PIPELINE_CONNECTION_REUSED: "Detect and outline needs two different models — pick another one to outline.",
  // A 500, so the kernel's sentence never reaches the client.
  POSE_ANSWER_MISALIGNED:
    "The pose model answered in a shape that cannot be matched to the people the detector found, so nothing was proposed — try another pose model.",
  JOB_NOT_COMPLETE: "Some assets still need annotating or skipping.",
  ASSET_NOT_IN_JOB: "This asset is not part of this job.",

  // Tracks. A track follows one object through one sequence source, and every
  // write follows the annotation it observes (docs/content/annotations.md).
  TRACK_NOT_FOUND: "That track is no longer on record.",
  FRAME_OCCURRENCE_NOT_FOUND: "That frame is no longer a position of its source.",
  OBSERVATION_NOT_FOUND: "The track no longer follows the object at that frame.",
  SOURCE_NOT_SEQUENCE: "Only a video or an image sequence can hold a track.",
  TRACK_SOURCE_MISMATCH: "That track belongs to another source — a track never spans two.",
  TRACK_EXTERNAL_ID_TAKEN: "Another track of this source already carries that id.",
  ANNOTATION_NOT_AT_OCCURRENCE: "That object is not drawn on the frame at that position.",
  TRACK_CLASS_MISMATCH: "The object's class is not the track's — every object a track follows carries the track's class.",
  TRACK_GEOMETRY_MISMATCH: "The object's shape is not the track's — a track follows one kind of shape, and a rotated box counts as a box.",
  OCCURRENCE_ALREADY_OBSERVED: "The track already follows an object at that frame — remove it from the track first.",
  ANNOTATION_ALREADY_OBSERVED: "That object is already on a track. A repeated frame needs one object per position it is tracked at.",
  ASSET_NOT_JUDGED: "A model's labels on this frame have not been judged yet — confirm or edit them first, then add the object to the track.",
  TRACK_SPLIT_EMPTY: "A split there would leave one of the two tracks empty.",
  TRACK_MERGE_WITH_ITSELF: "A track cannot be merged with itself.",
  ASSET_NOT_IN_DATASET: "That asset is no longer in the dataset.",
  ASSET_NOT_IN_BATCH: "That asset is not in the batch this one corrects.",
  ASSET_NOT_FOUND: "Some of those assets are not in this project.",
  ANNOTATION_NOT_FOUND: "That annotation is no longer on record.",
  ANNOTATION_GEOMETRY_OUT_OF_BOUNDS: "That shape falls outside the asset it is drawn on.",
  JOB_NOT_FOUND: "That job is no longer on record.",
  JOB_FINISHED: "This job is finished — correct its labels in a new batch instead.",

  // The schema family. `SCHEMA_NOT_FOUND` is the one with a remedy the screen
  // supplies (a link to the schema tab), so the sentence sets that up.
  SCHEMA_NOT_FOUND: "This project has no labels yet — define them first.",
  DESTRUCTIVE_SCHEMA_CHANGE: "This change removes part of the contract already in use.",
  SCHEMA_CHANGE_WOULD_ORPHAN: "Annotations already exist that this change would orphan.",
  SCHEMA_DRAFT_NOT_FOUND: "There is no saved draft to publish.",
  SCHEMA_VERSION_CONFLICT: "Someone else published a version first — try again to take the next one.",

  // Ingest.
  INGEST_JOB_NOT_FOUND: "That run is no longer on record.",
  SOURCE_NOT_FOUND: "That source is no longer on record.",
  DEPTH_NOT_FOUND: "This image has no depth map.",
  DEPTH_MAP_INVALID:
    "This file is not a depth map that can be stored. Pixels without a measurement must be NaN and every other pixel a distance in metres above zero. An integer image needs its scale, and the count that means no measurement.",
  DEPTH_RESOLUTION_MISMATCH:
    "This depth map is not the same size as the image. Export it at the image's pixel size, or resample it, then attach it again.",
  DEPTH_NOT_APPLICABLE: "A depth map belongs to an image. Attach it to the image it was measured for, not to a point-cloud scan.",
  CALIBRATION_IN_USE:
    "Some of these scans already carry 3D labels drawn in their declared frame, so they cannot be registered again with another one. Register them with the frame they were declared in, or remove their 3D labels first.",

  // Browser video import. **No sentence here offers to decode on the server**:
  // there is no server-side decoder, and a remedy pointing at one would send
  // somebody looking for a path that was deliberately removed. The remedy for
  // every one of these is the same — import the clip again — and each says so in
  // the terms of what actually went wrong.
  VIDEO_IMPORT_NOT_FOUND: "That import is no longer on record.",
  VIDEO_IMPORT_INCOMPLETE:
    "Some frames of this clip never arrived, so it was not imported — a batch missing part of its clip is worse than no batch. Import the clip again.",
  VIDEO_IMPORT_NOT_OPEN:
    "This import has already finished — committed or thrown away. Start a new one to import more frames.",
  FRAME_CONTENT_CONFLICT:
    "The same position in this clip was sent twice with different pictures, so this import cannot be trusted and was stopped. Import the clip again.",
  FRAME_ORDINAL_OUT_OF_RANGE:
    "A frame arrived from outside the stretch of clip this import covers. Import the clip again, and keep the rate and the selection as they were when it started.",
  FRAME_TIMESTAMP_OFF_GRID:
    "A frame arrived describing a different moment of the clip than the position it claims, so this import cannot be trusted. Import the clip again.",

  // Background runs.
  BACKGROUND_JOB_NOT_FOUND: "That background job is no longer on record.",

  // Releases and export.
  DATASET_NOT_FOUND: "That dataset is no longer on record.",
  RELEASE_NOT_FOUND: "That release is no longer on record.",
  RELEASE_TAG_TAKEN: "A release with that tag already exists — tags are never reused.",
  NO_SPLIT_RECIPE: "This release was published without a split, so there are no folds to show.",
  LOSSY_EXPORT_NOT_CONSENTED: "This target cannot take every shape in the dataset.",
  EXPORT_FORMAT_NOT_FOUND: "No exporter for that format is installed on this server.",
  EXPORT_TARGET_NOT_FOUND: "No installed exporter writes for that model.",
  EXPORT_TARGET_CONFLICT:
    "Two installed export plugins claim that model's name — remove one of them before exporting.",
  INVALID_EXPORT_TARGET:
    "An installed export plugin declares a model it cannot write for — check the installed export plugins.",
  UNSERIALIZABLE_MANIFEST: "This release's manifest cannot be read back — the workspace may be damaged.",
  EMPTY_RELEASE: "This dataset has no assets yet — add a completed batch to it first.",
  // The dialog lists the classes beside this, from the refusal's own `blockers`.
  RELEASE_CONTENT_WOULD_VIOLATE_SCHEMA:
    "The active schema no longer describes some annotations in this dataset.",
  RELEASE_HAS_UNREVIEWED_WORK:
    "Some assets in this dataset have work nobody has reviewed, so a release now would freeze it: saved in an open batch, or all their labels deleted in a batch that then skipped them or was deleted. Finish the batch, settle the emptied assets in a correction, or publish anyway to freeze that work as it stands.",
  SEQUENCE_SPLIT_REFUSED: "This dataset cannot be split by sequence this way, so nothing was published.",
  RELEASE_HAS_DELETED_LABELS:
    "Some assets in this dataset lost all their labels in an open batch, so a release now would ship them as reviewed negatives. Mark them annotated and finish the batch to confirm the deletion, label them again, or remove them from the dataset.",

  // Analytics. A selection names the evidence it was measured over; the remedy for
  // the first is always to measure again.
  ANALYTICS_SELECTION_STALE: "The dataset changed since this was measured — measure again to see what it holds now.",
  ANALYTICS_TOKEN_INVALID: "This selection can no longer be read — measure again.",
  ANALYTICS_COMPARISON_REFUSED: "These two sides belong to different projects, so they cannot be compared. Choose two of this project's.",
  ANALYTICS_SCOPE_UNSUPPORTED: "Analytics cannot measure this kind of view yet.",
  // The dialog lists the reasons beside this, from the plan it reads again.
  NOTHING_TO_CORRECT: "Nothing in this selection can be corrected any more, so nothing was created.",

  // Saved curation views. The kernel's sentences for these carry a project id or
  // an item key. CURATION_VIEW_SPEC_INVALID falls through: its message says what
  // the measure could not answer, which no fixed sentence keeps.
  CURATION_VIEW_NOT_FOUND: "That saved view is no longer on record.",
  CURATION_VIEW_NAME_TAKEN: "This project already has a saved view with that name — choose another.",
  CURATION_VIEW_FROZEN: "This view's result is frozen, so it is not run again — freeze it again to replace it.",
  CURATION_ITEM_NOT_FOUND: "That item is no longer in this view.",

  // Pre-processing recipes. The two 409s arrive on an export, where the
  // remedy is a different release or a different recipe; the kernel's own
  // sentences for the name pair carry a project id, which a person cannot use.
  PREPROCESSING_RECIPE_NOT_FOUND: "That recipe is no longer on record.",
  PREPROCESSING_RECIPE_NAME_TAKEN: "A recipe with that name already exists in this project.",
  AUGMENTATION_REQUIRES_SPLIT:
    "This recipe augments, and the release was published without a split — publish one with folds, or export with a recipe that only resizes.",
  PREPROCESSING_STEP_UNSUPPORTED_GEOMETRY:
    "A step in this recipe cannot move a shape this release holds — turns, quarter or tilt, cannot follow a polyline, and only letterbox keeps a rotated box. Take the step out, or export without the recipe.",

  // Inference connections.
  INFERENCE_CONNECTION_NOT_FOUND: "That model connection is no longer on record.",
  INFERENCE_CONNECTION_NOT_DOWNLOADABLE:
    "This connection's model runs elsewhere, so there are no weights to fetch.",
  INFERENCE_CONNECTION_NOT_SET_UP:
    "This connection is not set up yet — download its weights, or test its endpoint, first.",
  INFERENCE_CONNECTION_NOT_TESTABLE: "Only an HTTP connection has an endpoint to test.",
  // The server's sentences name the files and the CLI spelling of the remedy;
  // on screen the remedy is a button beside the sentence.
  WEIGHTS_DAMAGED:
    "Some of this model's files in the shared Hugging Face cache do not match what was published. Nothing was removed — Repair re-fetches exactly those files.",
  WEIGHTS_INCOMPLETE:
    "Some of this model's files are missing from the shared Hugging Face cache. Set it up again where the model's source is reachable to fetch only what is missing.",
  WEIGHTS_UNVERIFIABLE:
    "These files could not be confirmed: nothing on the server lists every file of this revision, and the model's source could not be reached. Nothing was changed — try again where the source is reachable.",

  // Infrastructure the user can act on.
  WORKSPACE_BUSY: "The workspace is busy — try again in a moment.",
  NOT_A_WORKSPACE: "This server is not pointed at a workspace.",
  MEDIA_TOOL_UNAVAILABLE: "This server is missing a tool it needs to read that media.",

  // The client's own two, from `data/errors.ts`. A person hitting either of
  // these is not looking at a domain refusal, and saying "the server refused
  // this" would be wrong about where the problem is.
  NETWORK_ERROR: "The server could not be reached — check the connection and try again.",
  MALFORMED_RESPONSE: "The server answered with something this app does not recognise.",

  // Browser-local suggestion. EfficientSAM-Ti has no true negative point; this is the
  // executor's own pre-flight refusal, never the model's internal throw, so the message
  // a person sees is contract-tested at this boundary rather than assumed to propagate.
  BROWSER_NEGATIVE_POINTS_UNSUPPORTED:
    "This device supports positive-point refinement only. Choose Server to add a negative point.",
  // The other three are the same rule as the entries above and one more: **none of
  // these sentences may mention the server**, because nothing about them is a request.
  // A browser-target refusal that fell through to `asApiError` would be stamped
  // `NETWORK_ERROR` and read "the server could not be reached", which is false about a
  // failure that never left the tab. `refusals.test.ts` holds that.
  BROWSER_ASSET_CHANGED:
    "The displayed asset changed before this device could answer — try again.",
  BROWSER_ASSET_FRAME_INVALID:
    "This asset has no usable pixel size, so this device cannot suggest on it. Choose Server, or re-ingest the asset.",
  BROWSER_INFERENCE_UNAVAILABLE:
    "This device could not start the model. Choose Server, or reload and try again.",
  BROWSER_INFERENCE_FAILED: "This device could not answer — try again, or choose Server.",
};

/**
 * What to show a person for one failed request.
 *
 * Takes the raw `unknown` a mutation's `error` carries rather than an `ApiError`,
 * because every call site has the former and converting at each of them is how a
 * site ends up rendering `[object Object]`.
 */
export function refusalProse(cause: unknown): string {
  const error = asApiError(cause);
  const known = REFUSAL_PROSE[error.code];
  if (known !== undefined) return known;
  if (error.message.length > 0) return error.message;
  return `The server refused this (${error.code}).`;
}

/**
 * What to show a person for a background job that failed.
 *
 * A failed job carries its `error_code` where the failure was a declared error
 * — the same code a request refused for that reason answers — so the map is
 * consulted exactly as for a refusal. With no code, or none the map names, the
 * handler's own sentence stands; `fallback` is for a row that failed without
 * even that.
 */
export function jobFailureProse(
  job: { readonly error: string | null; readonly error_code: string | null },
  fallback: string,
): string {
  const known = job.error_code === null ? undefined : REFUSAL_PROSE[job.error_code];
  return known ?? job.error ?? fallback;
}

/** One refusal, kept with the thing it happened to. */
export interface Refusal {
  readonly code: string;
  readonly message: string;
}

/**
 * N refusals, said once each, with how many times each happened.
 *
 * A bulk move over forty frames that hits one rule hits it forty times, and
 * forty identical sentences is not more information than one. Grouping by code
 * is what turns "0 moved, 40 refused" into a sentence somebody can act on.
 *
 * Insertion-ordered: the first refusal's code leads, which for a bulk move over
 * a homogeneous selection is the only one there is.
 */
export function groupRefusals(
  refusals: readonly Refusal[],
): readonly { readonly code: string; readonly prose: string; readonly count: number }[] {
  const byCode = new Map<string, { prose: string; count: number }>();
  for (const refusal of refusals) {
    const seen = byCode.get(refusal.code);
    if (seen !== undefined) {
      seen.count += 1;
      continue;
    }
    byCode.set(refusal.code, {
      prose: REFUSAL_PROSE[refusal.code] ?? (refusal.message.length > 0 ? refusal.message : refusal.code),
      count: 1,
    });
  }
  return [...byCode].map(([code, { prose, count }]) => ({ code, prose, count }));
}

/** How much of one label class is in the way. The shape two 409s carry as `detail.blockers`. */
export type ClassCount = components["schemas"]["ClassCountOut"];

function isClassCount(value: unknown): value is ClassCount {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as Record<string, unknown>;
  return (
    typeof candidate["label_class"] === "string" &&
    typeof candidate["annotations"] === "number" &&
    typeof candidate["assets"] === "number"
  );
}

/**
 * The per-class blockers a refusal carries, or null when it carries none.
 *
 * `SCHEMA_CHANGE_WOULD_ORPHAN` and `RELEASE_CONTENT_WOULD_VIOLATE_SCHEMA` both
 * put a `ClassCount` list in `detail.blockers`; one reader serves both, so a
 * screen rendering either names the classes rather than only the rule.
 */
export function classBlockers(detail: Record<string, unknown> | null): readonly ClassCount[] | null {
  const blockers = detail?.["blockers"];
  if (!Array.isArray(blockers) || !blockers.every(isClassCount)) return null;
  return blockers;
}

/** One batch a release would freeze unreviewed work from; it may since be completed or deleted. */
export interface UnreviewedBatch {
  readonly batch_id: string;
  readonly batch_name: string;
  readonly asset_count: number;
}

export interface UnreviewedWork {
  readonly batches: readonly UnreviewedBatch[];
  readonly batchTotal: number;
  readonly assetTotal: number;
}

function isUnreviewedBatch(value: unknown): value is UnreviewedBatch {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as Record<string, unknown>;
  return typeof candidate["batch_id"] === "string" && typeof candidate["batch_name"] === "string" && typeof candidate["asset_count"] === "number";
}

/**
 * The batches a `RELEASE_HAS_UNREVIEWED_WORK` refusal names, with the
 * uncapped totals, or null when the detail does not carry them. `batches` is
 * capped by the kernel, so the totals — not its length — are the count.
 */
export function unreviewedWork(detail: Record<string, unknown> | null): UnreviewedWork | null {
  const batches = detail?.["batches"];
  const batchTotal = detail?.["batch_total"];
  const assetTotal = detail?.["asset_total"];
  if (!Array.isArray(batches) || !batches.every(isUnreviewedBatch)) return null;
  if (typeof batchTotal !== "number" || typeof assetTotal !== "number") return null;
  return { batches, batchTotal, assetTotal };
}

/** Why a split by sequence was refused, as `SEQUENCE_SPLIT_REFUSED` counts it. */
export interface SequenceSplitRefusal {
  readonly reason: "no_sequence" | "empty_folds";
  readonly emptyFolds: readonly string[];
  readonly blockSize: number;
  readonly sequences: number;
  readonly blocks: number;
  readonly joinedBlocks: number;
  readonly units: number;
}

/** The counts a `SEQUENCE_SPLIT_REFUSED` refusal carries, or null when its detail does not. */
export function sequenceSplitRefusal(detail: Record<string, unknown> | null): SequenceSplitRefusal | null {
  if (detail === null) return null;
  const { reason, empty_folds: folds, block_size: blockSize, sequences, blocks, joined_blocks: joinedBlocks, units } = detail;
  if (reason !== "no_sequence" && reason !== "empty_folds") return null;
  if (!Array.isArray(folds) || !folds.every((one): one is string => typeof one === "string")) return null;
  if (typeof blockSize !== "number" || typeof sequences !== "number" || typeof blocks !== "number") return null;
  if (typeof joinedBlocks !== "number" || typeof units !== "number") return null;
  return { reason, emptyFolds: folds, blockSize, sequences, blocks, joinedBlocks, units };
}

function counted(count: number, noun: string): string {
  return `${formatCount(count)} ${noun}${count === 1 ? "" : "s"}`;
}

/** What stood in the way of a split by sequence, and what to change. */
export function describeSequenceSplit(refusal: SequenceSplitRefusal): string {
  if (refusal.reason === "no_sequence") {
    return "No image in the dataset comes from a video or an imported sequence. Choose Group label or Nothing instead.";
  }
  const { emptyFolds, blockSize, sequences, blocks, joinedBlocks, units } = refusal;
  const empty = `The ${listed(emptyFolds)} ${emptyFolds.length === 1 ? "fold" : "folds"} would be empty`;
  if (joinedBlocks > 0) {
    return (
      `${empty}: identical frames join ${formatCount(joinedBlocks)} of the ${counted(blocks, "block")}, leaving ${counted(units, "piece")} to share out. ` +
      "A smaller block cannot separate repeated frames — remove the repeats, or set the fraction of an empty fold to 0."
    );
  }
  return (
    `${empty}: ${counted(sequences, "sequence")} in blocks of ${counted(blockSize, "frame")} ${sequences === 1 ? "leaves" : "leave"} ${counted(units, "piece")} to share out. ` +
    "Use a smaller block, add frames, or set the fraction of an empty fold to 0."
  );
}

/** One blocker as a sentence: `lane: 12 annotations across 3 assets.` */
export function describeClassCount(blocker: ClassCount): string {
  return (
    `${blocker.label_class}: ${formatCount(blocker.annotations)} ` +
    `${blocker.annotations === 1 ? "annotation" : "annotations"} across ` +
    `${formatCount(blocker.assets)} ${blocker.assets === 1 ? "asset" : "assets"}.`
  );
}

/** One class judged against one format. A `ClassCount` with a verdict and its reason. */
export type ClassCompatibility = components["schemas"]["ClassCompatibilityOut"];

/**
 * The classes a format would drop or degrade, read off a
 * `LOSSY_EXPORT_NOT_CONSENTED` refusal's `detail.compatibility`, or null when
 * the refusal carries no report.
 *
 * Supported classes are left out: the consent is about what is lost, and a
 * list that also names what survives makes a person read it to find out.
 */
export function lostClasses(detail: Record<string, unknown> | null): readonly ClassCompatibility[] | null {
  const compatibility = detail?.["compatibility"];
  if (typeof compatibility !== "object" || compatibility === null) return null;
  const classes = (compatibility as Record<string, unknown>)["classes"];
  if (!Array.isArray(classes) || !classes.every(isClassCompatibility)) return null;
  return classes.filter((one) => one.status !== "supported");
}

function isClassCompatibility(value: unknown): value is ClassCompatibility {
  return isClassCount(value) && typeof (value as Record<string, unknown>)["status"] === "string";
}

/** The assets of one modality a format cannot write, left out whole. */
export type ModalityCompatibility = components["schemas"]["ModalityCompatibilityOut"];

/** What a format leaves out whole rather than per class: assets with no tag, and modalities it cannot write. */
export interface LostAssets {
  readonly untagged: number;
  readonly modalities: readonly ModalityCompatibility[];
}

/**
 * The whole assets a `LOSSY_EXPORT_NOT_CONSENTED` refusal's report leaves out,
 * which no row of `classes` counts. A report without the fields leaves out none.
 */
export function lostAssets(detail: Record<string, unknown> | null): LostAssets {
  const compatibility = detail?.["compatibility"];
  if (typeof compatibility !== "object" || compatibility === null) return { untagged: 0, modalities: [] };
  const report = compatibility as Record<string, unknown>;
  const untagged = report["untagged_assets"];
  const modalities = report["dropped_modalities"];
  return {
    untagged: typeof untagged === "number" && untagged > 0 ? untagged : 0,
    modalities: Array.isArray(modalities) ? modalities.filter(isModalityCompatibility) : [],
  };
}

/** What a `LOSSY_EXPORT_NOT_CONSENTED` report says the labels hold and the format does not write. */
export function lostDetails(detail: Record<string, unknown> | null): readonly string[] {
  const compatibility = detail?.["compatibility"];
  if (typeof compatibility !== "object" || compatibility === null) return [];
  const uncarried = (compatibility as Record<string, unknown>)["uncarried"];
  return Array.isArray(uncarried) ? uncarried.filter((one): one is string => typeof one === "string") : [];
}

function isDepthFacet(facet: string): boolean {
  return facet === "depth" || facet === "depth_precision";
}

/**
 * `"YOLO11 does not write the attributes and confidence these labels hold."` A depth map is not a
 * label, so its two facets read on their own: `depth` is not written at all, `depth_precision` is
 * written rounded to a 256th of a metre.
 */
export function describeLostDetails(label: string, details: readonly string[]): string {
  const sentences: string[] = [];
  const labelFacets = details.filter((one) => !isDepthFacet(one));
  if (labelFacets.length > 0) {
    sentences.push(`${label} does not write the ${listed(labelFacets.map((one) => one.replaceAll("_", " ")))} these labels hold.`);
  }
  if (details.includes("depth")) sentences.push(`${label} does not write depth maps.`);
  else if (details.includes("depth_precision")) sentences.push(`${label} rounds depth maps to a 256th of a metre.`);
  return sentences.join(" ");
}

function isModalityCompatibility(value: unknown): value is ModalityCompatibility {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as Record<string, unknown>;
  return typeof candidate["modality"] === "string" && typeof candidate["assets"] === "number" && candidate["assets"] > 0;
}

const MODALITY_NOUNS: Record<string, readonly [string, string]> = {
  image: ["image", "images"],
  point_cloud: ["point cloud", "point clouds"],
};

/** `["12 assets carry no tag and would be left out.", "3 point clouds would be left out, with their 40 annotations."]` */
function describeLostAssets(lost: LostAssets): string[] {
  const sentences = lost.modalities.map((one) => {
    const [singular, plural] = MODALITY_NOUNS[one.modality] ?? [one.modality, one.modality];
    const noun = one.assets === 1 ? singular : plural;
    const labels =
      one.annotations > 0
        ? `, with ${one.assets === 1 ? "its" : "their"} ${formatCount(one.annotations)} ${one.annotations === 1 ? "annotation" : "annotations"}`
        : "";
    return `${formatCount(one.assets)} ${noun} would be left out${labels}.`;
  });
  if (lost.untagged > 0) {
    sentences.push(
      lost.untagged === 1
        ? "1 asset carries no tag and would be left out."
        : `${formatCount(lost.untagged)} assets carry no tag and would be left out.`,
    );
  }
  return sentences;
}

/** The lossy consent's title: what kind of loss it asks about. Fog keeps every shape and only hazes tags. */
export function consentTitle(lost: readonly ClassCompatibility[] | null, assets: LostAssets, details: readonly string[], detailsOnly: boolean): string {
  if (detailsOnly) return details.length > 0 && details.every(isDepthFacet) ? "Some details cannot be exported" : "Some label details cannot be exported";
  const hazedOnly =
    lost !== null && lost.length > 0 && lost.every((one) => one.augmented_by === "fog") && assets.untagged === 0 && assets.modalities.length === 0 && details.length === 0;
  return hazedOnly ? "Some tags may not survive the recipe's fog" : "Some shapes cannot be exported";
}

/** `"boxes"`, or `"box"` for exactly one; a geometry the build has no word for stays raw. */
function geometryNoun(geometry: string, count: number): string {
  const table: Record<string, string> = count === 1 ? GEOMETRY_LABELS : GEOMETRY_PLURALS;
  return table[geometry] ?? geometry;
}

/**
 * Why one row is lost, for the screen: an augmentation's row in the recipe editor's name for the op,
 * any other in the report's own words.
 */
export function lossReason(row: ClassCompatibility): string | null {
  const op = row.augmented_by;
  if (op == null) return row.reason ?? null;
  const name = opWords(op, undefined).label;
  if (op === "fog") return `${name} hazes their variant copies, which a weather or visibility class may not survive`;
  if (op === "coarse_dropout") return `${name} hides ${row.status === "dropped" ? "too much of" : "part of"} their variant copies`;
  return `${name} cuts their variant copies ${row.status === "dropped" ? "off the picture" : "down to the part on the picture"}`;
}

function listed(words: readonly string[]): string {
  if (words.length <= 1) return words.join("");
  return `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}`;
}

/**
 * The lossy consent as one sentence about the target: what it accepts, and how
 * much of this release it would drop or degrade.
 *
 * `"YOLOv10 accepts boxes only — 1,204 polygons would be dropped."` The counts
 * are the report's, summed per geometry across classes, so the sentence answers
 * the question the per-class list beneath it then itemises. A target that
 * accepts nothing the release holds still names what it does accept, so the
 * remedy — pick another target — is readable off the sentence.
 *
 * Rows a cropping resize split off (`cropped_by`) are the recipe's loss, not
 * the target's, and get a sentence of their own: `"The recipe's fill resize
 * would leave 5 boxes cut away."` — alone when the target refuses nothing.
 * Rows a lossy augmentation split off (`augmented_by`) count variant copies
 * and get one too: `"The recipe's Tilt would leave 3 boxes cut down in its
 * variants."`
 *
 * Assets left out whole (`lostAssets`) follow, one sentence per modality and
 * one for the untagged.
 */
export function describeTargetDrops(
  target: { readonly label: string; readonly geometries: readonly string[] },
  lost: readonly ClassCompatibility[],
  whole: LostAssets = { untagged: 0, modalities: [] },
): string {
  return [classDrops(target, lost), ...describeLostAssets(whole)].join(" ");
}

function classDrops(
  target: { readonly label: string; readonly geometries: readonly string[] },
  lost: readonly ClassCompatibility[],
): string {
  const accepted = target.geometries.map((one) => geometryNoun(one, 2));
  const accepts =
    accepted.length === 0
      ? `${target.label} accepts none of the shapes here`
      : accepted.length === 1
        ? `${target.label} accepts ${accepted[0]} only`
        : `${target.label} accepts ${listed(accepted)}`;

  const refused = lost.filter((one) => one.cropped_by == null && one.augmented_by == null);
  const cropped = lost.filter((one) => one.cropped_by != null);
  const augmented = lost.filter((one) => one.augmented_by != null);
  const clauses = summed(refused, (status) => (status === "degraded" ? "would be degraded" : "would be dropped"));
  const sentence = clauses.length === 0 ? `${accepts}.` : `${accepts} — ${listed(clauses)}.`;
  const recipe: string[] = [];
  if (cropped.length > 0) {
    const crops = listed([...new Set(cropped.map((one) => one.cropped_by))].map((one) => `${one}`));
    const cut = listed(summed(cropped, (status) => (status === "degraded" ? "cut down" : "cut away")));
    recipe.push(`The recipe's ${crops} resize would leave ${cut}.`);
  }
  const hidden = augmented.filter((one) => one.augmented_by === "coarse_dropout");
  const hazed = augmented.filter((one) => one.augmented_by === "fog");
  const trimmed = augmented.filter((one) => one.augmented_by !== "coarse_dropout" && one.augmented_by !== "fog");
  if (trimmed.length > 0) {
    const ops = listed([...new Set(trimmed.map((one) => one.augmented_by))].map((one) => opWords(`${one}`, undefined).label));
    const cut = listed(summed(trimmed, (status) => (status === "degraded" ? "cut down" : "cut away")));
    recipe.push(`The recipe's ${ops} would leave ${cut} in its variants.`);
  }
  if (hidden.length > 0) {
    const covered = listed(summed(hidden, (status) => (status === "degraded" ? "partly hidden" : "hidden past keeping")));
    recipe.push(`The recipe's ${opWords("coarse_dropout", undefined).label} would leave ${covered} in its variants.`);
  }
  if (hazed.length > 0) {
    const veiled = listed(summed(hazed, () => "under a haze a weather or visibility class may not survive"));
    recipe.push(`The recipe's fog would leave ${veiled} in its variants.`);
  }
  if (recipe.length === 0) return sentence;
  return refused.length === 0 ? recipe.join(" ") : `${sentence} ${recipe.join(" ")}`;
}

/**
 * `describeTargetDrops`, with the augmentations counted rather than each named with its counts:
 * `"5 augmentations hide or crop some objects."` A recipe can stack many, and the question has to
 * stay short enough to read beside its checkbox.
 */
export function describeLossSummary(
  target: { readonly label: string; readonly geometries: readonly string[] },
  lost: readonly ClassCompatibility[],
  whole: LostAssets = { untagged: 0, modalities: [] },
): string {
  const augmented = lost.filter((one) => one.augmented_by != null);
  if (augmented.length === 0) return describeTargetDrops(target, lost, whole);
  const others = lost.filter((one) => one.augmented_by == null);
  const operations = new Set(augmented.map((one) => one.augmented_by));
  const hazed = operations.delete("fog");
  const sentences = others.length > 0 ? [describeTargetDrops(target, others, whole)] : describeLostAssets(whole);
  if (operations.size === 1) sentences.push("1 augmentation hides or crops some objects.");
  if (operations.size > 1) sentences.push(`${operations.size} augmentations hide or crop some objects.`);
  if (hazed) sentences.push("Fog may leave some tags unrecognizable.");
  return sentences.join(" ");
}

/** `["5 boxes would be dropped"]`: the rows' counts summed per status and geometry. */
function summed(rows: readonly ClassCompatibility[], verb: (status: string) => string): string[] {
  const totals = new Map<string, number>();
  for (const one of rows) {
    const key = `${one.status}:${one.geometry}`;
    totals.set(key, (totals.get(key) ?? 0) + one.annotations);
  }
  return [...totals].map(([key, count]) => {
    const [status, geometry] = key.split(":") as [string, string];
    return `${formatCount(count)} ${geometryNoun(geometry, count)} ${verb(status)}`;
  });
}

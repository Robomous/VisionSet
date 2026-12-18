/**
 * The annotation page: the headless engine meeting the REST API.
 *
 * ## Autosave, and what it may never do
 *
 * The page saves on its own: once the document has been still for
 * `AUTOSAVE_MS`, whatever differs from the server is sent. Navigating still
 * saves first and at once — the arrows, the gallery, the back arrow, Next and the
 * review moves all wait for the save — and `mod+s` is "save now". There is no
 * Save button: the save state on the bar says where the work is (Edited, Saving,
 * Saved, or Not saved), and a refusal is a sentence in the notice column.
 *
 * It used to be the documented policy that there was no autosave, for three
 * reasons. Each is answered rather than waved away:
 *
 * 1. **A save was followed by a rebuild.** The page refetched after every save to
 *    learn the kernel's ids and rebuilt the document from the answer, so a timed
 *    save would have rebuilt it under the cursor and dropped a drag — and taken
 *    back anything drawn while the save was out. Now nothing a save answers
 *    rewrites the document: the kernel's answer updates this page's record of
 *    the server and the local-to-server id map (`frameSession.ts`), the store and
 *    its undo history stay as they are, and work done while a save was out is
 *    simply the next save's. A read is taken in only when there is nothing it
 *    could take back.
 * 2. **Every call is all-or-nothing, and a refusal names an index.** So an
 *    autosave never fires mid-gesture — not during a drag, not while a polygon's
 *    points are being placed (the canvas reports it, `onGestureChange`), not
 *    while a suggestion waits to be accepted — and a refused autosave is not
 *    retried on a timer: it waits for the document to change, so the refusal on
 *    screen is about the work the person just did, once, and not a loop.
 * 3. **"I forgot" and "I closed the tab"** are still covered the way they were:
 *    navigating saves first, and the unsaved-changes guard holds the tab while
 *    anything is unsaved or a save is still out.
 *
 * A read-only frame never saves: no dirty state is possible there.
 *
 * ## The schema is the batch's pinned version, never the project's active one
 *
 * `docs/content/batches.md`: approval pins the active version and it never moves. An
 * annotator judged against a newer schema would offer classes the API then
 * refuses, and the refusal would be correct while the screen looked broken.
 * `jobQueries.ts` walks job → batch → *that version*.
 *
 * ## What the top bar has and what it does not
 *
 * `DESIGN.md` draws a version dropdown, create-branch and Merge. The branch-and-merge
 * model they operate was settled as superseded by the batch, review and release model
 * the product already has, so there is nothing behind them to render. They used to
 * render **disabled**, to hold the design's shape — but a disabled control with no
 * model behind it cannot be explained in the terms principle 9 asks for, because
 * the honest explanation is "this feature does not exist". So the slots are gone.
 * Every control on the bar now corresponds to a capability that exists.
 *
 * ## There is a minimum viewport, and the decision is made before anything mounts
 *
 * Below `ANNOTATOR_MIN_VIEWPORT_PX` this page renders an explanation
 * instead of the editor. The check is in the exported component and the whole of
 * the old one moved into `JobScreen`, so a narrow viewport mounts **no store, no
 * canvas and no engine** — not a hidden one. That is not tidiness:
 * `AnnotatorCanvas` measures its pane to derive the fit zoom, and a canvas laid
 * out inside a `display: none` ancestor measures **zero**, so a CSS-only
 * treatment would leave the editor holding a zoom nobody chose the moment
 * somebody widened the window.
 *
 * ## Reversing a skip is an action, never a side effect of drawing
 *
 * `progress_after_annotating` moves an asset only `unannotated ↔ annotated`, and
 * its docstring says why: `skipped` is a person's decision, and drawing a box does
 * not contradict a decision. That rule is right and is not what was broken — what
 * was broken is that the browser never offered the one exit
 * `ASSET_PROGRESS_TRANSITIONS` allows (`skipped → unannotated`), so a user could
 * label a skipped asset, watch the save succeed, and lose the work at promotion
 * (`PROMOTABLE_PROGRESS` excludes `skipped`).
 *
 * Of the three ways to close that hole, this page takes the **explicit** one: the
 * asset's progress is always on the picture's status tag, and on a skipped asset `Skip` is replaced
 * by `Un-skip`. Not automatic-on-save, which is friendlier and was rejected —
 * un-skipping silently would overwrite a recorded decision without asking, and
 * this repository's standing rule is that a decision is somebody's action
 * (`confirm=`, `allow_destructive=`, `allow_lossy` are all the same rule one layer
 * down). Not a prompt either: a modal in the middle of the annotation loop
 * interrupts the one gesture the page exists for, and it would still leave a user
 * who simply wants to un-skip with nothing to press.
 *
 * What the automatic reading was right about is that a save must never look inert.
 * It does not: the save happens, and the skipped notice says why the counter
 * stayed where it is and what to press.
 */

import {
  ACCEPT_SUGGESTION,
  type MaskDocument,
  type PoseDocument,
  DISCARD_SUGGESTION,
  MAX_ZOOM,
  MIN_ZOOM,
  ZOOM_STEP,
  COARSER_SUGGESTION,
  DEFAULT_ADJUSTMENTS,
  FINER_SUGGESTION,
  FOCUS_CLASS_FIELD,
  SAVE,
  NEXT_FRAME,
  OPEN_REVIEW,
  PREV_FRAME,
  FIRST_FRAME,
  LAST_FRAME,
  LEAP_BACK,
  LEAP_FORWARD,
  TOGGLE_FRAMES,
  NEXT_UNSETTLED,
  NEXT_LOW_SCORE,
  SKIP_JOINT,
  SAVE_AND_NEXT,
  TOGGLE_HELP,
  TOGGLE_TAGS,
  TOGGLE_INFO,
  TOGGLE_HAND,
  TOGGLE_SUGGEST,
  TRACK_BINDINGS,
  PREV_TRACK,
  NEXT_TRACK,
  ACCEPT_UNDO,
  ACCEPT_REDO,
  ACCEPT_UNDO_BINDINGS,
  ACCEPT_REDO_BINDINGS,
  acceptedAnnotations,
  chosenSuggestions,
  addAnnotationsCommand,
  answered,
  armed,
  atZoomCeiling,
  atZoomFloor,
  cleared,
  createClipboard,
  defaultRegistry,
  annotationsInDrawOrder,
  classNamed,
  hasPending,
  isParked,
  isTagAnnotation,
  isTaggableClass,
  isDrawnAnnotation,
  parseAnnotations,
  parseGeometry,
  promptOf,
  randomUuid,
  refused,
  selectOnly,
  selectionOf,
  steppedTolerance,
  suggestClassFor,
  suggestGeometriesFor,
  allowedGeometriesFor,
  suggestibleClassIn,
  withChoice,
  detecting,
  toolFor,
  withClass,
  withPoint,
  withTolerance,
  type Answer,
  type AnnotationDocument,
  type AnnotatorStore,
  type Clipboard,
  type Point,
  type Polarity,
  type ScanDocument,
  type Suggestion,
  type SuggestionState,
  type SuggestedBy,
  type InferenceProvenance,
  type Tool,
  type Viewport,
} from "@visionset/annotator";
import {
  AnnotatorCanvas,
  useAnnotatorSnapshot,
  usePendingIndicator,
  type AnnotatorView,
  type PointCloudView,
} from "@visionset/annotator/react";
import { WireFormatError, parseAssetDescriptor } from "@visionset/annotator";
import { carriedAcross } from "./carriedTool";
import { ArrowLeft, ArrowUpRight, Box, CheckCheck, ChevronRight, CloudAlert, CloudCheck, CloudUpload, Eye, Hand, ListChecks, Loader2, MonitorSmartphone, Redo2, SkipForward, Sparkles, TriangleAlert, Undo2 } from "lucide-react";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type Dispatch,
  type JSX,
  type ReactNode,
  type SetStateAction,
} from "react";
import { useQueryClient } from "@tanstack/react-query";

import {
  ASSET_ACTION,
  BATCH_ACTION,
  JOB_ACTION,
  declares,
  withheldBecause,
  withheldCode,
  type AssetAction,
  type BatchAction,
  type JobAction,
  type Withholding,
} from "../data/capabilities";
import type { OpenMember } from "../generated/api.js";
import { asApiError } from "../data/errors";
import { REFUSAL_PROSE, refusalProse } from "../data/refusals";
import { Button, Kbd, Tooltip, TooltipContent, TooltipTrigger, cn } from "@robomous/ui-core";
import { EmptyState, ErrorState, LoadingState } from "../patterns/AsyncStates";
import { ErrorLink, ErrorPage } from "../patterns/ErrorPage";
import { WayLink } from "../patterns/WayLink";
import { isNotOnRecord, recordNoun } from "../patterns/error/recordNoun";
import type { RoutedLink } from "../patterns/routed";
import { AnnotatorPanel, TagsPanel, type TrackMark } from "./AnnotatorPanel";
import type { AttributesHandle } from "./AttributesForm";
import { FrameDock } from "./FrameDock";
import { DepthLegend, DepthMenu, useDepthDisplay } from "./DepthDisplay";
import { DEFAULT_DEPTH_VIEW, type DepthView } from "./depthView";
import { DOCK_RESERVE_PX } from "./frameDockLayout";
import { FrameInfo } from "./FrameInfo";
import { FrameTags } from "./FrameTags";
import { JobReview } from "./JobReview";
import { SCAN_UNTRACKABLE_REASON, TrackRegion, type TrackCandidate, type TrackFocus, type TrackOutcome } from "./TrackRegion";
import {
  observationOf,
  observedLocalId,
  sequenceTrackLabel,
  sequencesOf,
  trackAnchor,
  useAssetOccurrences,
  usePrefetchAssetOccurrences,
  useSourceNames,
  useSourcesTracks,
  type TrackSequence,
} from "./trackQueries";
import { IDLE_TRACK_RUN, type TrackRunSession } from "./trackRunModel";
import { acceptStepWords } from "./propagationCorrection";
import { acceptHistoryBindings, historyHold, PENDING_BINDINGS, PropagationHistoryContext, useFrameEdits, usePropagationHistory } from "./propagationHistory";
import type { PropagationSession } from "./propagationModel";
import { adjacentTrack, timelineAssetsOf, trackMove, trackMoveOfAction } from "./trackTimelineModel";
import { useSourceOccurrences } from "./trackProposalQueries";
import { GeometryIcon } from "./GeometryIcon";
import { keepCanvasFocus } from "./keepCanvasFocus";
import { classColor } from "../palette";
import { CanvasObjectBar } from "./CanvasObjectBar";
import { CanvasSuggestionBars } from "./CanvasSuggestionBars";
import { queueShown } from "./suggestReview";
import { CanvasShapeMenu, type ShapeMenuRequest } from "./CanvasShapeMenu";
import type { ClassLock } from "./ReassignMenu";
import { EditorNotice, EditorNotices } from "./EditorNotice";
import { modKey } from "./modKey";
import { ScanShortcutSheet, ShortcutSheet } from "./ShortcutSheet";
import { runSelectionNudge, selectionNudgeBindings } from "./selectionNudge";
import { ScanToolPalette, ToolPalette } from "./ToolPalette";
import { ScanToolOptions } from "./ScanBar";
import { useScanDisplay } from "./scanDisplay";
import { ANNOTATOR_MIN_VIEWPORT_PX, useViewportAtLeast } from "./viewportFloor";
import { AssetImage } from "./AssetImage";
import { PointCloudStage } from "./PointCloudStage";
import { scanSchemaOf, useScanWorkspace } from "./scanWorkspace";
import { carries3DLabels, labels3D, overlay3DFor, overlay3DNotice, type Overlay3DWithheld } from "./overlay3d";
import type { WireAnnotation } from "./jobQueries";
import type { BatchAsset } from "../screens/queries";
import { FrameSession } from "./frameSession";
import { useMaskWorkspace } from "./maskWorkspace";
import { MaskOptions, MaskStrokeRefusal } from "./MaskOptions";
import { MaskSection } from "./MaskSection";
import { usePoseWorkspace } from "./poseWorkspace";
import { ProposalReviewSection } from "./ProposalReviewSection";
import { useProposalReview } from "./useProposalReview";
import { PoseEditRefusal, PoseOptions } from "./PoseOptions";
import { PoseSection } from "./PoseSection";
import {
  jobKeys,
  assetPositionOf,
  isEmptyPlan,
  mergePlans,
  planMaskSave,
  planPoseSave,
  planSave,
  acceptedClaims,
  warnUnclaimed,
  useAcceptProposals,
  useAssetAnnotations,
  useAssetCalibration,
  useBatchOf,
  useJob,
  useJobAssets,
  useJobProgress,
  usePinnedSchema,
  useJobTransition,
  useSaveAnnotations,
  useSetAssetProgress,
} from "./jobQueries";
import { AddClassDialog } from "./AddClassDialog";
import { runAddClass } from "./addClassRules";
import { SuggestBar, type SuggestShapeChoice } from "./SuggestBar";
import { CanvasSuggestionWait } from "./CanvasSuggestionWait";
import { outlinePipeline, suggestModels } from "./suggestModels";
import {
  defaultModel,
  useConnections,
  useProposeOutlines,
  useProviders,
  usableConnection,
  usableDetectConnection,
} from "../data/inferenceQueries";
import { entriesOf } from "../screens/inferenceCatalog";
import type { Connection, DetectionOut, ProposalSet, SuggestionOut } from "../data/inferenceQueries";
import { useServerDetectionExecutor, useServerSuggestionExecutor } from "../inference/suggestionExecutor";
import type { DetectionExecutor, SuggestionExecutor } from "../inference/suggestionExecutor";
import { useBrowserInferenceRuntime } from "../inference/VisionSetBrowserInferenceProvider.js";
import type {
  ActiveSuggestionTarget,
  BrowserSuggestionAssetSource,
  BrowserSuggestionTarget,
} from "../inference/browserPort.js";
import { computeSuggestBlocker } from "../inference/targetBlocker.js";
import { REVIEW_ACTIONS } from "./reviewActions";
import {
  DEFAULT_THRESHOLD,
  NO_FILTER,
  acceptKey,
  eligible,
  formatScore,
  isFiltered,
  nextEligible,
  confirmBlockedBy,
  tagOnBlockedBy,
  tagReviewRows,
  type LabelPolicy,
  type ReviewFilter,
  type ReviewSession,
  type ReviewTarget,
} from "./reviewQueue";
import { DEFAULT_LABEL_POLICY } from "../screens/preLabelModels";
import { readyBrowserTargets, staleStoredBrowserTarget, type StoredSuggestTarget } from "./suggestTargets";
import { KEEP_DRAWING_TOOL_PREF, PRECISE_DEVICE_HINT_PREF, readFlagPref, readPref, writePref } from "../data/prefs";
import { assetNoun } from "../lib/assetNoun";
import { JobProgress } from "./jobProgress";

/**
 * Where a project's suggest-through choice is remembered.
 *
 * Keyed by project rather than globally: two projects can hold different
 * schemas and different work, and the model that suits one is not the model that
 * suits the other. Keyed by project rather than by *job* for the opposite
 * reason — nobody wants to re-pick a model per batch.
 */
function preferredConnectionKey(projectId: string): string {
  return `suggest.connection.${projectId}`;
}

/** Where a project's Detect all model is remembered — the detector's own pick, beside the click's. */
function preferredDetectorKey(projectId: string): string {
  return `suggest.detector.${projectId}`;
}

/** Where a project's Detect and outline model is remembered — the segmenter's own pick. */
function preferredOutlinerKey(projectId: string): string {
  return `suggest.outliner.${projectId}`;
}

/** Where a project's browser-vs-server suggest target is remembered — separate from,
 * and never overwriting, `preferredConnectionKey`'s server-model preference. */
function suggestTargetKey(projectId: string): string {
  return `suggest.target.${projectId}`;
}


function readStoredSuggestTarget(projectId: string): StoredSuggestTarget {
  const raw = readPref(suggestTargetKey(projectId));
  if (raw !== null && raw.startsWith("browser:")) {
    return { kind: "browser", targetId: raw.slice("browser:".length) };
  }
  return { kind: "server" };
}

function writeStoredSuggestTarget(projectId: string, target: ActiveSuggestionTarget): void {
  writePref(suggestTargetKey(projectId), target.kind === "browser" ? `browser:${target.targetId}` : "server");
}


const EMPTY_BROWSER_MODELS = Object.freeze([]);
const emptyBrowserModels = () => EMPTY_BROWSER_MODELS;
const subscribeToNothing = () => () => {};

/**
 * Where "a trackpad has been seen on this browser" is remembered.
 *
 * Deliberately not per project, which the connection above is: it describes the
 * hardware on this desk, and that is the same hardware whichever project is
 * open. One key, one fact, and anything other than the stored spelling reads as
 * "not seen" — a preference is not a contract, and the cost of misreading it is
 * one gesture, not an error.
 */
const PRECISE_DEVICE_PREF = PRECISE_DEVICE_HINT_PREF;

/**
 * How long the document has to be still before it saves on its own.
 *
 * Long enough that a run of nudges or a few boxes drawn in a row is one save
 * rather than one per shape, short enough that "did it save?" is answered by the
 * bar before anybody thinks to ask.
 */
export const AUTOSAVE_MS = 1200;

/** A step or a badge press that should select the followed track's cuboid on the scan it lands on, once. */
interface TrackArrival {
  readonly assetId: string;
}

/** What an autosave is keyed on: the frame's image document, and its scan document on a scan. */
interface EditedDocuments {
  readonly image: AnnotationDocument;
  readonly scan: ScanDocument | null;
  readonly masks: MaskDocument | null;
  readonly poses: PoseDocument | null;
}

/** A settled promise's outcome, when it belongs to somebody else. */
function nothing(): void {}

/** The save queue's start: no save out. One value, so a render allocates nothing. */
const NOTHING_OUT: Promise<void> = Promise.resolve();
import { PROGRESS_LABEL, outstandingWork } from "../screens/batchState";
import type { DraftLabelClassBody, LabelClassBody } from "../screens/queries";
import {
  batchKeys,
  useActiveSchema,
  useBatchTransition,
  useDiscardSchemaDraft,
  usePublishSchemaDraft,
  useSaveSchemaDraft,
  useOfferedGeometries,
  useSchemaDraft,
} from "../screens/queries";
import { toast } from "sonner";



/**
 * The wire's suggestion as the engine's, or `null` for an answer with nothing in
 * it.
 *
 * `parseGeometry` rather than a cast: it is the annotator's own *"unknown in,
 * typed out"* door, and a suggestion arrives on the same wire an annotation does.
 * A shape this build cannot read is treated as no suggestion rather than crashing
 * a render — the same call `paintAnnotation` makes when the document moves under
 * it — because the alternative is a `WireFormatError` thrown out of a mutation
 * callback, where nothing is listening.
 *
 * A region whose geometry will not parse is **dropped rather than fatal**: the
 * others are still perfectly good proposals, and an answer that lost one shape
 * is a better outcome than an answer that lost all of them.
 */
function readAnswer(answer: SuggestionOut, by: AskedConnection | null = null): Answer {
  const suggestedBy = suggestedByOf(by, answer.model_ref, "point_suggest");
  const suggestions: Suggestion[] = [];
  for (const region of answer.regions) {
    try {
      suggestions.push({
        geometry: parseGeometry(region.geometry),
        confidence: answer.confidence,
        modelRef: answer.model_ref,
        contour: region.contour.map(
          (point: readonly number[]) => [point[0] ?? 0, point[1] ?? 0] as Point,
        ),
        ...(suggestedBy === undefined ? {} : { suggestedBy }),
      });
    } catch {
      continue;
    }
  }
  return {
    modelRef: answer.model_ref,
    confidence: answer.confidence,
    suggestions,
    parameters: answer.parameters,
  };
}

/**
 * A detect-and-outline answer as the engine's: each proposal keeps the detector's
 * score as its confidence and the segmenter's beside it, and its id, which accepting sends back.
 */
function readProposals(set: ProposalSet): Answer {
  const suggestions: Suggestion[] = [];
  for (const proposal of set.proposals) {
    try {
      suggestions.push({
        geometry: parseGeometry(proposal.geometry),
        confidence: proposal.confidence,
        modelRef: set.origin.model_ref,
        contour: [],
        labelClass: proposal.label_class,
        id: proposal.id,
        ...(proposal.mask_confidence == null ? {} : { maskConfidence: proposal.mask_confidence }),
      });
    } catch {
      continue;
    }
  }
  return { modelRef: set.origin.model_ref, confidence: null, suggestions, parameters: [] };
}

type AskedConnection = Pick<Connection, "id" | "model_id" | "model_revision">;

/**
 * The claim an accepted label sends about the stored connection that answered,
 * made only when the answer names that connection's own model: the server
 * records the connection's model, and refuses a label naming another.
 */
function suggestedByOf(by: AskedConnection | null, modelRef: string, prompt: string): SuggestedBy | undefined {
  if (by === null || modelRef !== `${by.model_id}@${by.model_revision}`) return undefined;
  return { connection_id: by.id, prompt, task: null };
}

/**
 * A detection as the engine's answer: each candidate keeps its own score, class
 * and model, and none carries a contour, so no Detail applies to it.
 */
function readDetection(answer: DetectionOut, by: AskedConnection | null = null): Answer {
  const suggestedBy = suggestedByOf(by, answer.model_ref, "text_detect");
  const suggestions: Suggestion[] = [];
  for (const candidate of answer.candidates) {
    try {
      suggestions.push({
        geometry: parseGeometry(candidate.geometry),
        confidence: candidate.confidence,
        modelRef: answer.model_ref,
        contour: [],
        labelClass: candidate.label_class,
        id: candidate.id,
        ...(suggestedBy === undefined ? {} : { suggestedBy }),
      });
    } catch {
      continue;
    }
  }
  return { modelRef: answer.model_ref, confidence: null, suggestions, parameters: [] };
}

/**
 * A class the dialog is holding, in the looser shape the draft accepts.
 *
 * `DraftLabelClassBody` has no minimum on `geometries` and `LabelClassBody`
 * does — the difference that lets a draft hold a class still being typed — so
 * every value this dialog writes already satisfies it. A named conversion
 * anyway, rather than passing the array straight through, because the two
 * types are meant to read as different things: one is a class, the other is a
 * class being written.
 */
function toDraft(classes: readonly LabelClassBody[]): DraftLabelClassBody[] {
  return classes.map((declared) => ({ ...declared }));
}

/**
 * A hotkey on a button, in the spelling the shortcut sheet uses.
 *
 * Visual only — every chord it names is bound in `core/input/bindings.ts`, which
 * is the one place a keystroke means anything. A chip is a reminder that the
 * chord exists, and it is honest exactly because it names something that layer
 * already claims: `x` and `mod+s` are both rows in the default table.
 *
 * **It belongs on the bar's ghost and outline controls and on nothing else.**
 * The colours are a muted box on a bordered ground, which is a
 * *lighter-than-the-surface* treatment — on the one filled control it inverts
 * into a dark box inside a dark button and reads as a smudge rather than as a
 * key. A filled-surface variant was considered and declined: two skins for one
 * reminder is more design than a hint is worth, and the shortcut sheet already
 * carries every chord, derived from the live registry.
 */
export interface AnnotationPageProps {
  readonly jobId: string;
  /**
   * Which asset of the job to open on. Defaults to the first.
   *
   * A frame-gallery tile (or a link that names one) that opened the job at its
   * *first* asset would read as the click being ignored — press the fifth
   * picture, get the first. An id rather
   * than a position, because the caller is holding an asset and the position is
   * this page's own idea; an id nobody in this job carries falls back to the
   * first rather than showing nothing, since a stale link is not an error state.
   */
  readonly initialAssetId?: string;
  /**
   * The batch this job's assets belong to, and this page's **parent** — which
   * the host opens as the batch's panel on the project's Overview. The back arrow
   * and *Correct this batch* go there. (The name is older than the page it once
   * meant: batches have no gallery page of their own any more.)
   *
   * Not a `navigate(-1)`-style `onBack`: that is history rather than structure, so
   * it means a
   * different thing depending on how the page was reached — the previous frame
   * after walking a job, nothing at all on a fresh tab, and one asset at a time after walking
   * forward through the job. The argument against it is the one this file already
   * makes two paragraphs down about the grid button, applied to going up.
   *
   * The arrow means *up*; the top bar's grid button is a different intention —
   * *show me this job's frames* — and opens the frame gallery overlay in place
   * rather than going anywhere, so the two no longer share a destination.
   *
   * Handed the project and batch it belongs to, because only this page knows
   * them: a job records its task group, and `job → batch → project` is the walk
   * `jobQueries.ts` already does. An app that had to work them out again would be
   * making a second request for something the screen is already holding.
   */
  readonly onOpenGallery?: (projectId: string, batchId: string) => void;
  /**
   * The batch's address, so a way back to it can be a link that opens in a new
   * tab. Absent, the narrow screen's way back is a button driving
   * `onOpenGallery`.
   */
  readonly batchHref?: (projectId: string, batchId: string) => string;
  /**
   * The frame on screen, reported whenever it changes — and once on arrival.
   *
   * `initialAssetId` says where the annotator was *entered*, and the
   * next/previous buttons move through the job without it — so without this the
   * caller holding the URL has no way to keep it true, and a link pasted from
   * frame 7 takes the reader to frame 1, silently. This is the page's half: it
   * reports which frame it is showing, and the caller spells the address
   * (`assetParamFor`).
   *
   * Reported on arrival as well as on a change, deliberately. That is what
   * corrects a `?asset=` naming an id this job does not carry: such a link
   * already falls back to the first asset, and until now it fell back
   * *invisibly*, leaving the address bar naming a frame nobody was looking at.
   */
  readonly onAssetChange?: (assetId: string) => void;
  /**
   * Where somebody goes to set up a model connection, if the app has such a
   * screen.
   *
   * Optional because `ui-core` imports no router and cannot know whether its
   * host has such a screen — the app does, and wires this to the Models
   * page. Absent, the suggest tool's panel still says what is missing and
   * simply renders no control: a host that cannot honour one renders none
   * rather than a dead one.
   */
  readonly onConfigureInference?: () => void;
  /**
   * The project list, as a link: the one way on when the job (or its batch) is
   * not on record. Absent, that page offers no button rather than a dead one.
   */
  readonly toProjects?: RoutedLink;
}

/** How far `shift+←` / `shift+→` move along the job. */
const FRAME_LEAP = 10;

export function AnnotationPage(props: AnnotationPageProps): JSX.Element {
  const roomy = useViewportAtLeast(ANNOTATOR_MIN_VIEWPORT_PX);
  if (!roomy) {
    return (
      <TooNarrow
        jobId={props.jobId}
        {...(props.onOpenGallery === undefined ? {} : { onOpenGallery: props.onOpenGallery })}
        {...(props.batchHref === undefined ? {} : { batchHref: props.batchHref })}
      />
    );
  }
  return <JobScreen {...props} />;
}

/**
 * Under the floor: what the minimum is, why there is one, and a way out.
 *
 * A way out matters more here than the explanation does. Somebody who followed a
 * link from a phone has no rail beside them and, on a fresh tab, no history to
 * fall back on — so a screen that only said "too small" would be a dead end.
 *
 * It runs the two reads that resolve the destination — job → batch, the walk
 * `AnnotationPage` does for its own reasons — and **nothing else**. No schema, no
 * asset listing, no annotations, no store, no canvas. The way back appears when the
 * walk lands and the explanation never waits for it, because the sentence is
 * useful on its own and a spinner in front of it would not be.
 */
function TooNarrow({
  jobId,
  onOpenGallery,
  batchHref,
}: {
  readonly jobId: string;
  readonly onOpenGallery?: (projectId: string, batchId: string) => void;
  readonly batchHref?: (projectId: string, batchId: string) => string;
}): JSX.Element {
  const job = useJob(jobId);
  const batch = useBatchOf(job.data?.batch_id);
  const destination = batch.data;
  const wired = onOpenGallery !== undefined || batchHref !== undefined;
  // The way back waits on two reads, the job and then its batch. The notice is
  // centred, so an action arriving late grew it and moved every line of it: its
  // place is held, unseen and unreachable, until the batch is known.
  const awaiting = wired && destination === undefined && !job.isError && !batch.isError;

  return (
    <div className="flex h-full items-center justify-center p-6" data-testid="viewport-too-narrow">
      <EmptyState
        icon={<MonitorSmartphone className="size-8" />}
        title="This screen is too narrow to annotate on"
        description={`Annotating is precision work on a large surface: the editor needs at least ${ANNOTATOR_MIN_VIEWPORT_PX}px of width for the canvas, the tools and the object list to coexist. Rotate to landscape, widen the window, or open this job on a larger screen.`}
        {...(awaiting
          ? {
              action: (
                <span aria-hidden="true" inert className="invisible">
                  <WayLink onNavigate={() => undefined} direction="back">
                    Back to the batch
                  </WayLink>
                </span>
              ),
            }
          : !wired || destination === undefined
          ? {}
          : {
              // A way back to the batch, so a link: it opens in a new tab on a wide screen.
              action: (
                <WayLink
                  href={batchHref?.(destination.project_id, destination.id)}
                  onNavigate={onOpenGallery === undefined ? undefined : () => onOpenGallery(destination.project_id, destination.id)}
                  direction="back"
                  data-testid="too-narrow-gallery"
                >
                  Back to the batch
                </WayLink>
              ),
            })}
      />
    </div>
  );
}

function JobScreen({
  jobId,
  initialAssetId,
  onOpenGallery,
  onAssetChange,
  onConfigureInference,
  toProjects,
}: AnnotationPageProps): JSX.Element {
  const job = useJob(jobId);
  const batch = useBatchOf(job.data?.batch_id);
  const schema = usePinnedSchema(batch.data?.project_id, batch.data?.schema_version);
  const assets = useJobAssets(job.data?.batch_id, jobId);
  const progress = useJobProgress(jobId);

  // Where the caller asked to start, derived rather than seeded into state.
  //
  // The obvious spelling — `useState(0)` plus an effect that jumps once the assets
  // arrive — is an effect whose one chance to run happens while the thing it needs
  // is still absent. Here `chosen` is null until
  // the *user* navigates, and `index` falls through to the requested position, so
  // there is no moment to miss and a background refetch cannot pull somebody back
  // to where they started. An id the job does not carry lands on the first asset:
  // a stale link is not an error state.
  const [chosen, setChosen] = useState<number | null>(null);

  /**
   * The annotator's clipboard, held **here** rather than inside the workspace.
   *
   * This is the whole of cross-frame paste. `Workspace` is remounted per asset —
   * `key={asset.id}`, so an `AnnotatorStore`'s undo history cannot walk into the
   * previous picture — and anything it holds dies with it. Copying the car on
   * frame 12 and pasting it on frame 13 therefore needs an object that outlives
   * the remount, and this component is the nearest thing that does: it survives
   * navigation between assets and is rebuilt when the *job* changes, which is
   * exactly the scope a paste should reach. Nothing carries a geometry into
   * another job, where the asset frame and the pinned schema are somebody else's.
   *
   * It is never the system clipboard, and `core/interaction/clipboard.ts` says
   * why: what is copied is a geometry in this asset's own pixels.
   */
  const [clipboard] = useState<Clipboard>(createClipboard);
  // Whether the depth layer is shown and how strongly, for the clipboard's reason: it outlives a frame.
  const [depthView, setDepthView] = useState<DepthView>(DEFAULT_DEPTH_VIEW);

  /**
   * The drawing class, held **here** rather than in `Workspace`.
   *
   * The clipboard's argument, applied to the other thing that must outlive a
   * remount — and the reason is sharper than convenience. `Workspace` unmounts
   * whenever any of the four queries below goes pending, and **a re-pin makes
   * `usePinnedSchema`'s query key move**: `["projects", p, "schema", "versions",
   * version]` names the version, so pointing the batch at a new one is a
   * different query with no data, this component falls through to
   * `LoadingState`, and everything `Workspace` was holding is gone.
   *
   * Held in `Workspace`, `activateClass(declared.name)` after adding a class
   * would be armed and then discarded by the very refetch the re-pin causes, so
   * "you are drawing with it now" would be false, with the field silently
   * reading `Select` again.
   *
   * A real change of frame (`armedFor` below) returns to Select unless the
   * viewer opted into keeping the tool and the destination can draw with it
   * (`carriedAcross`). AI is disarmed either way: its session is per frame.
   */
  const [activeClass, setActiveClass] = useState<string | null>(null);

  /**
   * Which of the held class's shapes to draw, when it accepts more than one.
   *
   * Beside `activeClass` and at the same scope: they are one decision read two
   * ways, and a scope the query keys could move would lose it silently — the
   * `ui-capabilities` rule the drawing class already lives under.
   *
   * A *preference*, never the answer: `toolFor` resolves it against what the
   * class accepts, so a stale value is harmless and a tool the class forbids is
   * unrepresentable. `null` means no preference.
   */
  const [activeTool, setActiveTool] = useState<Tool | null>(null);

  /**
   * The suggest tool's tolerance, held here for `activeClass`'s reason.
   *
   * A choice about how to work rather than a fact about the workspace, so it is
   * client memory and never a write: two people annotating the same batch may
   * reasonably want different tolerances, and a shared setting would make one of
   * them keep changing the other's. It is also not `prefs.ts` — that tier is a
   * preference remembered across visits, and this is a session, in the same
   * scope the clipboard and the drawing class have. Leaving the job forgets it,
   * moving to the next frame does not.
   */
  const [tolerance, setTolerance] = useState<number>(DEFAULT_ADJUSTMENTS.tolerance);
  /**
   * The track the Tracks region is following, held here for `activeClass`'s
   * reason: stepping along a track moves to another frame, and the region
   * that asked for the step is remounted with the workspace.
   */
  const [trackFocus, setTrackFocus] = useState<TrackFocus | null>(null);
  // The rail's open popover and the frame's information card, here and not in the
  // workspace for the reason the track focus is: a step to another frame remounts
  // the workspace, and walking a track from its own popover must not close it.
  const [popover, setPopover] = useState<RailPopover | null>(null);
  const [infoOpen, setInfoOpen] = useState(false);
  const [trackOutcome, setTrackOutcome] = useState<TrackOutcome | null>(null);
  // A tracking run, its answer and the reviewer's choices outlive a step for the track focus's reason.
  const [trackRun, setTrackRun] = useState<TrackRunSession>(IDLE_TRACK_RUN);
  const [trackArrival, setTrackArrival] = useState<TrackArrival | null>(null);
  // The review queue's session, here for the clipboard's reason: the gallery's
  // filter, the next-frame keys and the accept marks must outlive the remount.
  const [reviewFilter, setReviewFilter] = useState<ReviewFilter>(NO_FILTER);
  const [reviewThreshold, setReviewThreshold] = useState(DEFAULT_THRESHOLD);
  const [labelPolicy, setLabelPolicy] = useState<LabelPolicy>(DEFAULT_LABEL_POLICY);
  const [acceptedTags, setAcceptedTags] = useState<ReadonlySet<string>>(() => new Set());
  const preLabelRan = job.data?.pre_label_run?.state === "succeeded";
  const review = useMemo<ReviewSession>(
    () => ({
      filter: reviewFilter,
      onFilter: setReviewFilter,
      threshold: reviewThreshold,
      onThreshold: setReviewThreshold,
      policy: labelPolicy,
      onPolicy: setLabelPolicy,
      preLabelRan,
      isAccepted: (assetId, annotationId) => acceptedTags.has(acceptKey(assetId, annotationId)),
      accept: (assetId, annotationId) => setAcceptedTags((was) => new Set(was).add(acceptKey(assetId, annotationId))),
    }),
    [reviewFilter, reviewThreshold, labelPolicy, preLabelRan, acceptedTags],
  );
  /**
   * Every route to a drawing class goes through here — the panel's list, the tool
   * strip, a digit hotkey and the canvas's own `activate-class`.
   *
   * There is no recency list. It would only order a combobox's rows, and the
   * panel's list is in **schema
   * order** and stays there: a persistent list that reordered itself by what was
   * last used would move rows under the cursor, and the digits are schema
   * positions, so a recency-ordered list would show `3` against the row sitting
   * first.
   */
  const activateClass = useCallback((labelClass: string | null): void => {
    setActiveClass(labelClass);
  }, []);

  const index = chosen ?? assetPositionOf(assets.data, initialAssetId);
  const asset = assets.data?.[index];

  // Keyed on the asset id, not on `chosen` or the remount, so autosave, refetch,
  // re-pin and a refused save keep the tool. Adjusted in render so the new
  // frame's first paint is already settled.
  const [armedFor, setArmedFor] = useState<string | null>(null);
  if (asset !== undefined && asset.id !== armedFor) {
    setArmedFor(asset.id);
    if (armedFor !== null) {
      const carried = readFlagPref(KEEP_DRAWING_TOOL_PREF)
        ? carriedAcross(schema.data, asset, activeClass, activeTool)
        : null;
      setActiveClass(carried?.labelClass ?? null);
      setActiveTool(carried?.tool ?? null);
    }
  }

  const annotations = useAssetAnnotations(jobId, asset?.id);

  // Say which frame is on screen, so whoever holds the router can keep the URL
  // true. An effect rather than a line inside `onNavigate`, because the
  // first frame is a change too — from *no answer* to one — and that is the case
  // where the address is most often wrong: a stale `?asset=` that resolved to the
  // first asset, or no parameter at all.
  //
  // Firing again when the callback's identity moves is harmless and not worth
  // a ref to prevent: `assetParamFor` answers null once the URL agrees, so the
  // second call writes nothing.
  const showing = asset?.id;
  useEffect(() => {
    if (showing !== undefined) onAssetChange?.(showing);
  }, [showing, onAssetChange]);

  const failure = [job, batch, schema, assets].find((query) => query.isError)?.error ?? null;
  if (failure !== null) {
    const error = asApiError(failure);
    // A record that is not there is an answer, not a failure to retry: the
    // whole window says so, with the way back to the projects.
    if (isNotOnRecord(error.code)) {
      const noun = recordNoun(error.code);
      return (
        <ErrorPage
          kind="record"
          subject={noun}
          title={`No such ${noun}`}
          description={refusalProse(failure)}
          action={toProjects === undefined ? undefined : <ErrorLink to={toProjects}>Back to projects</ErrorLink>}
          data-testid="job-not-found"
        />
      );
    }
    return (
      <ErrorState code={error.code} message={refusalProse(failure)} onRetry={() => void job.refetch()} />
    );
  }
  // Each `.data` checked on its own rather than through `isPending`: four queries
  // chained by their answers means TypeScript cannot narrow the later ones from the
  // earlier ones' state, and a composite guard leaves every read optional.
  if (
    batch.data === undefined ||
    schema.data === undefined ||
    assets.data === undefined ||
    asset === undefined ||
    annotations.data === undefined
  ) {
    return <LoadingState rows={6} label="Loading the job" />;
  }

  try {
    parseAssetDescriptor({ id: asset.id, width: asset.width, height: asset.height, modality: asset.modality });
  } catch (error) {
    if (!(error instanceof WireFormatError)) throw error;
    return <ErrorState code="ASSET_FRAME_INVALID" message={error.message} onRetry={() => void assets.refetch()} />;
  }

  return (
    <Workspace
      key={asset.id}
      jobId={jobId}
      batchName={batch.data.name}
      jobState={job.data?.state ?? "pending"}
      jobActions={job.data?.allowed_actions ?? []}
      batchState={batch.data.state}
      batchActions={batch.data.allowed_actions}
      projectId={batch.data.project_id}
      assetIndex={index}
      assetCount={assets.data.length}
      // The whole list, for the frame gallery. It is data the page is
      // already holding for the navigator and the `n/m` counter — the overlay
      // costs no request.
      assets={assets.data}
      asset={asset}
      schema={schema.data}
      schemaVersion={batch.data.schema_version ?? null}
      batchId={batch.data.id}
      loaded={annotations.data}
      counts={progress.data ?? null}
      clipboard={clipboard}
      depthView={depthView}
      onDepthView={setDepthView}
      activeClass={activeClass}
      activeTool={activeTool}
      tolerance={tolerance}
      onTolerance={setTolerance}
      onActivateClass={activateClass}
      onActivateTool={setActiveTool}
      onNavigate={setChosen}
      trackFocus={trackFocus}
      onTrackFocus={setTrackFocus}
      popover={popover}
      onPopover={setPopover}
      infoOpen={infoOpen}
      onInfoOpen={setInfoOpen}
      trackOutcome={trackOutcome}
      onTrackOutcome={setTrackOutcome}
      trackRun={trackRun}
      onTrackRun={setTrackRun}
      trackArrival={trackArrival}
      onTrackArrival={setTrackArrival}
      review={review}
      {...(onConfigureInference === undefined ? {} : { onConfigureInference })}
      {...(onOpenGallery === undefined
        ? {}
        : {
            // Bound here, where the batch is resolved, so the button below stays a
            // plain `() => void` and the app never has to ask for what this page
            // already knows.
            onOpenGallery: () => onOpenGallery(batch.data.project_id, batch.data.id),
          })}
    />
  );
}

interface WorkspaceProps {
  readonly jobId: string;
  /** The batch's name, for the bar's breadcrumb. */
  readonly batchName: string;
  readonly jobState: string;
  /** What the wire says this job can be asked to do. Never re-derived here. */
  readonly jobActions: readonly OpenMember<JobAction>[];
  /** The batch's own state — `approved` means nobody has opened it for annotation yet. */
  readonly batchState: string;
  /** What the wire says the batch can be asked to do — `repin` is the one this page needs. */
  readonly batchActions: readonly OpenMember<BatchAction>[];
  readonly projectId: string;
  readonly assetIndex: number;
  readonly assetCount: number;
  /**
   * Every frame in the job, in the job's own order — what the gallery overlay
   * draws.
   *
   * Beside `assetCount` rather than replacing it: the count is what the bar reads
   * and it must not start depending on the list's length, which is a different
   * fact the day a job pages.
   */
  readonly assets: readonly BatchAsset[];
  readonly asset: {
    readonly id: string;
    readonly width: number | null;
    readonly height: number | null;
    readonly modality: "image" | "point_cloud";
    readonly source_id: string | null;
    readonly thumbnail_hash: string | null;
    readonly point_cloud: BatchAsset["point_cloud"];
    readonly content_hash: string;
    /** Whether a depth map is attached; the descriptor is asked for only when it is. */
    readonly has_depth: boolean;
    readonly progress?: string | null;
    /** Settled by a batch-wide confirmation, not judged on its own. */
    readonly bulk_confirmed: boolean;
    /**
     * What this frame can be asked to do, from the wire.
     *
     * The whole of read-only mode hangs off `annotate` being absent from this
     * list, and the kernel derives it from **both** dimensions the browser used
     * to get wrong: the batch must be `in_annotation` *and* the frame's progress
     * must be one the labels can still move with.
     */
    readonly allowed_actions: readonly OpenMember<AssetAction>[];
    /** Why the wire withholds an action this frame would otherwise allow — `observe` on unjudged model output. */
    readonly withheld_actions: Withholding<AssetAction>["withheld_actions"];
    /** Every annotation of this frame a track observes, from any source, and the class it keeps. */
    readonly observed: BatchAsset["observed"];
  };
  readonly schema: unknown;
  /** The version the batch pinned at approval — what every write here is judged against. */
  readonly schemaVersion: number | null;
  /** The batch this job belongs to. An additive version moves its pin (#381). */
  readonly batchId: string;
  readonly loaded: readonly WireAnnotation[];
  readonly counts: {
    readonly annotated: number;
    readonly total: number;
    readonly unannotated: number;
    /**
     * With `unannotated` and `review_pending`, the third state that blocks the
     * job's `complete` — a model's guess nobody has judged. `outstandingWork`
     * sums exactly the three, and the Finish-job tooltip reads that sum. The
     * full six-field model arrives from the wire; this type names only what
     * the page consumes.
     */
    readonly pre_labeled: number;
    readonly review_pending: number;
    /** With the five above, what the bar's progress breakdown counts. */
    readonly skipped: number;
    readonly accepted: number;
  } | null;
  /** Held by `JobScreen`, so `mod+c` here and `mod+v` on the next frame is one clipboard. */
  readonly clipboard: Clipboard;
  /** Held by `JobScreen`, so the depth layer stays as it was set from one frame to the next. */
  readonly depthView: DepthView;
  readonly onDepthView: (view: DepthView) => void;
  /** The suggest tool's tolerance, held one level up so it outlives a frame. */
  readonly tolerance: number;
  readonly onTolerance: (tolerance: number) => void;
  /** Also `JobScreen`'s, and for a sharper reason — see the note where it is declared. */
  readonly activeClass: string | null;
  /** `JobScreen`'s too, and at that scope for the same reason the class is. */
  readonly activeTool: Tool | null;
  readonly onActivateClass: (labelClass: string | null) => void;
  readonly onActivateTool: (tool: Tool | null) => void;
  readonly onNavigate: (index: number) => void;
  /** `JobScreen`'s, so a step along a track survives the remount it causes. */
  readonly trackFocus: TrackFocus | null;
  /** `JobScreen`'s, for the same reason: the open popover and the info card outlive a step. */
  readonly popover: RailPopover | null;
  readonly onPopover: Dispatch<SetStateAction<RailPopover | null>>;
  readonly infoOpen: boolean;
  readonly onInfoOpen: Dispatch<SetStateAction<boolean>>;
  readonly onTrackFocus: (focus: TrackFocus | null) => void;
  readonly trackOutcome: TrackOutcome | null;
  readonly onTrackOutcome: (outcome: TrackOutcome | null) => void;
  readonly trackRun: TrackRunSession;
  readonly onTrackRun: Dispatch<SetStateAction<TrackRunSession>>;
  readonly trackArrival: TrackArrival | null;
  readonly onTrackArrival: (arrival: TrackArrival | null) => void;
  /** `JobScreen`'s review session — the gallery filter, threshold, label policy and accept marks. */
  readonly review: ReviewSession;
  readonly onOpenGallery?: () => void;
  /** Where to set up a model connection, if the host has such a screen. */
  readonly onConfigureInference?: () => void;
}

/**
 * One asset, open.
 *
 * Remounted per asset by the `key` above, which is what makes "the store belongs to
 * this asset" structural: an `AnnotatorStore` carries its own undo history, and
 * carrying that across a navigation would let `mod+z` walk into the previous
 * picture's edits.
 *
 * **The key is the asset id and nothing else.** It briefly also carried
 * `annotations.dataUpdatedAt`, to rebuild the store after a save — and that was a
 * real bug: `dataUpdatedAt` moves on *every* refetch, including the background ones
 * `staleTime` and window focus produce, so the whole workspace remounted every few
 * seconds and took any unsaved work with it — observed as a panel button that
 * could never be clicked, because the element kept detaching.
 *
 * **Nothing rebuilds the store after a save.** It used to be a `useMemo` keyed
 * on `loaded`, so every save's refetch rebuilt the document — and with autosave
 * that would take back whatever was drawn while the save was out, and empty the
 * undo history every second or two. The frame is a `FrameSession` now
 * (`frameSession.ts`): built once from the first read, it keeps the kernel's
 * answer to each save as its record of the server, and takes a later read in
 * only when there is nothing unsaved, nothing in flight and nothing in progress.
 */
function Workspace({
  jobId,
  batchName,
  jobState,
  jobActions,
  batchState,
  batchActions,
  projectId,
  assetIndex,
  assetCount,
  assets,
  asset,
  schema,
  schemaVersion,
  batchId,
  loaded,
  counts,
  clipboard,
  depthView,
  onDepthView,
  tolerance,
  onTolerance: setTolerance,
  activeClass,
  activeTool,
  onActivateClass: armClass,
  onActivateTool,
  onNavigate,
  trackFocus,
  onTrackFocus,
  popover,
  onPopover: setPopover,
  infoOpen,
  onInfoOpen: setInfoOpen,
  trackOutcome,
  onTrackOutcome,
  trackRun,
  onTrackRun,
  trackArrival,
  onTrackArrival,
  review,
  onOpenGallery,
  onConfigureInference,
}: WorkspaceProps): JSX.Element {
  // One per mounted frame — `key={asset.id}` is what makes it per asset.
  const [frameSession] = useState(
    () =>
      new FrameSession(
        { id: asset.id, width: asset.width, height: asset.height, modality: asset.modality },
        schema,
        loaded,
      ),
  );
  const frame = useSyncExternalStore(frameSession.subscribe, frameSession.getSnapshot, frameSession.getSnapshot);
  const store: AnnotatorStore = frame.store;

  const isScan = asset.modality === "point_cloud";
  const depth = useDepthDisplay(projectId, asset, !isScan, depthView, onDepthView);
  const depthOffered = !isScan && (depth.depth !== null || depth.descriptor.isError);
  // While an accept is undone or redone the frame takes no edits, so nothing is
  // written between the undo's read-back and its delete (`historyHold`).
  const acceptHold = historyHold(trackRun.propagation.history);
  const annotatable = declares(asset, ASSET_ACTION.annotate) && acceptHold === null;
  // The scan's cuboids live in their own store beside the image one, held by the
  // same frame session so an autosave keeps them as it keeps a box. Read-only is
  // the same wire declaration `readOnly` below reads.
  const scan = useScanWorkspace({
    asset,
    schema,
    loaded,
    readOnly: !annotatable,
    session:
      frame.scanStore === null
        ? null
        : { store: frame.scanStore, server: frame.server, minted: frame.minted },
  });
  // A scan's labels are read in its source's frame, never through a calibration.
  const carries3d = useMemo(() => !isScan && carries3DLabels(loaded), [isScan, loaded]);
  const calibration = useAssetCalibration(projectId, asset.id, carries3d);
  const overlay3d = useMemo(
    () => overlay3DFor(loaded, calibration.data, store.document.asset),
    [loaded, calibration.data, store],
  );
  const overlay3dNotice = overlay3DNotice(carries3d, calibration, overlay3d);

  const snapshot = useAnnotatorSnapshot(store);
  const [hiddenIds, setHiddenIds] = useState<ReadonlySet<string>>(() => new Set());
  const [view, setView] = useState<Viewport | null>(null);
  const [helpOpen, setHelpOpen] = useState(false);
  /**
   * The hand, held here rather than in the canvas so the palette can light it.
   *
   * The suggest tool's arrangement exactly: a mode the engine honours and the
   * host owns, with `h` reaching it through `hostAction` and the strip's button
   * reaching the same state. It survives `readOnly` — see `hostAction` — and it
   * is deliberately **not** reset between frames: somebody navigating a batch
   * with the hand on is navigating the batch, not this asset.
   */
  const [handTool, setHandTool] = useState(false);
  const [drawOver, setDrawOver] = useState(false);
  /**
   * The image's raster masks: their own document in the frame session, their
   * own history, and the brush's state (`maskWorkspace.ts`). `null` on a scan.
   */
  const masks = useMaskWorkspace({
    store: frame.maskStore,
    tool: toolFor(store.document, activeClass, activeTool),
    activeClass,
    readOnly: !annotatable,
    hiddenIds,
    sceneSelected: snapshot.selection.size > 0,
  });
  /**
   * Reaching for a drawing class puts the hand away.
   *
   * The two are modes over the same canvas and only one of them can be true of a
   * primary press: `AnnotatorCanvas` answers one with a pan *before* the suggest
   * branch and before the machine, so a class armed under a raised hand is a tool
   * that cannot draw — and the strip would light both, which is what somebody
   * looking at it reported. The hand is the mode, so picking anything else is
   * what ends it.
   *
   * Wrapped **here**, around the one funnel `onActivateClass`'s own docstring
   * already names — the panel's list, the tool strip, a digit hotkey and the
   * canvas's `activate-class` all arrive through it — rather than at the four
   * call sites, which is the same reason it is a funnel at all. `toggleSuggest`
   * arms through it too, so the sparkle puts the hand away without knowing it
   * has to.
   *
   * Only this direction is automatic. Raising the hand leaves the class where it
   * was: it is a way of *looking* at the picture, and a person who pans and puts
   * the hand down wants the class they were drawing with, not `select`.
   */
  const activateClass = useCallback(
    (labelClass: string | null): void => {
      setHandTool(false);
      armClass(labelClass);
    },
    [armClass],
  );
  /** Whether the frame dock's panel of the job's frames is open. Choosing a frame closes it. */
  const [galleryOpen, setGalleryOpen] = useState(false);
  /** The job's review — every frame, the undecided first, and Finish job. */
  const [reviewOpen, setReviewOpen] = useState(false);
  /** The frame's tags, opened from the rail (or `t`): where on screen the panel sits, or `null`. */

  /**
   * Which shape's class picker is open, if any.
   *
   * An id rather than a boolean, so the state cannot outlive its subject — see
   * `CanvasObjectBar`. Held here rather than inside that component because the
   * *canvas* opens it too: a right-click is reported by the adapter, and the
   * component that draws the trigger is not the one the report arrives at.
   */
  const [reclassing, setReclassing] = useState<string | null>(null);
  /** The shape a right-click opened a menu on, and where — see `CanvasShapeMenu`. */
  const [shapeMenu, setShapeMenu] = useState<ShapeMenuRequest | null>(null);
  const [addingClass, setAddingClass] = useState(false);
  /**
   * What the create row was typed with, carried into the dialog's name field.
   *
   * Held here rather than passed at the call, because the dialog is mounted once
   * at the bottom of this component and the row that opens it is elsewhere on the
   * bar. Empty for every other door into the dialog — the tool strip's `+` and
   * the empty-schema button both mean "I want a class", not a particular one.
   */
  const [newClassName, setNewClassName] = useState("");
  /**
   * The panel's class filter, for `c`.
   *
   * A ref rather than a piece of state, because the keystroke arrives at the
   * annotator's own keyboard root and what it wants is *focus* — and focus is
   * not a value React re-renders towards. It replaces the `classFieldOpen`
   * boolean the top-bar combobox needed, which had to exist only because a popup
   * has an open state and a list does not.
   */
  const classFilterRef = useRef<HTMLInputElement | null>(null);
  /** Whether the pin badge's popover is open — and therefore whether it fetches. */
  const viewRef = useRef<AnnotatorView | null>(null);
  const scanViewRef = useRef<PointCloudView | null>(null);
  const returnFocus = (): void => (isScan ? scanViewRef : viewRef).current?.focus();
  /**
   * Arriving on a frame hands the keyboard to its view, once it can take it — the
   * workspace is keyed by the frame, so the previous view (and its focus) is gone,
   * and without this the second `→` of a walk reaches nothing. Only when nothing
   * else holds the focus: a field or a dialog somebody is in keeps it.
   */
  const viewReady = isScan ? true : view !== null;
  useEffect(() => {
    if (!viewReady) return;
    const holder = document.activeElement;
    if (holder === null || holder === document.body) (isScan ? scanViewRef : viewRef).current?.focus();
  }, [viewReady, isScan]);
  /**
   * The stage, for fullscreen. The *stage*, never the document: taking the whole
   * page fullscreen would take the browser chrome with it and leave the tool
   * strip and the zoom widget floating over an otherwise unreachable app.
   */
  const [stage, setStage] = useState<HTMLDivElement | null>(null);
  /** The frame pill's end, where a scan's zoom and display menu sit. */
  const [scanControls, setScanControls] = useState<HTMLSpanElement | null>(null);
  /** How a scan is shown — its point size, preset, close-ups and camera band — kept across scans. */
  const scanDisplay = useScanDisplay();

  /**
   * The suggest session — **here, and outside the store on purpose.**
   *
   * The whole of ephemerality is where this lives. `AnnotatorStore` is the
   * document and its history; a pending suggestion is neither, so it is held as
   * ordinary component state beside `activeClass` and `hiddenIds`. Nothing stages
   * it, nothing commits it, and `canUndo` cannot move for it — accepting is a
   * separate `addAnnotationCommand` like any drawn shape, and Escape is the
   * preview's undo.
   *
   * In `Workspace` rather than in `JobScreen`, which is the opposite call from
   * `activeClass` and `clipboard` — and the difference is exactly what those two
   * are for. They live one level up so they *survive* the per-asset remount; a
   * suggestion must not. Switching assets discards it, and the `key={asset.id}`
   * remount is that rule enforced by construction rather than by an effect
   * somebody has to remember to write.
   *
   * It does survive a **class** switch — see the effect below.
   */
  const [session, setSession] = useState<SuggestionState | null>(null);
  /**
   * The image's poses (keypoints annotations): their own document in the frame
   * session, their own history, and the keypoints tool's state
   * (`poseWorkspace.ts`). `null` on a scan.
   */
  const poses = usePoseWorkspace({
    store: frame.poseStore,
    tool: toolFor(store.document, activeClass, activeTool),
    activeClass,
    readOnly: !annotatable,
    hiddenIds,
    sceneSelected: snapshot.selection.size > 0,
    suggesting: session !== null,
  });
  const suggestedBy = useRef(new Map<string, SuggestedBy>());
  const claimed = (c: ReturnType<typeof acceptedClaims>) =>
    c.forEach(([id, by]) => suggestedBy.current.set(id, by));
  const [savedRecords, setSavedRecords] = useState<ReadonlyMap<string, InferenceProvenance>>(() => new Map());
  const commitLatest = useRef<(() => Promise<void>) | null>(null);
  const proposalReview = useProposalReview({
    jobId,
    assetId: asset.id,
    schema: store.document.schema,
    schemaVersion: schemaVersion ?? 0,
    readOnly: !annotatable,
    frameSession,
    commit: commitLatest,
    onRecorded: (recorded) => setSavedRecords((known) => new Map([...known, ...recorded])),
    onClaimed: claimed,
  });
  const maskKeys = masks?.bindings;
  const poseKeys = poses?.bindings;
  const reviewKeys = proposalReview.bindings;
  const nudgeKeys = selectionNudgeBindings(snapshot.document, snapshot.selection, !annotatable);
  // Read here, ahead of the Tracks region's own read of the same query, so the track keys can join the overrides.
  const frameOccurrences = useAssetOccurrences(projectId, asset.id).data;
  const inSequence = (frameOccurrences?.length ?? 0) > 0;
  // An accepted propagation is undone or redone only from a frame of its own job and sequence.
  const historyScope = useMemo(
    () => ({ jobId, sourceIds: [...new Set((frameOccurrences ?? []).map((one) => one.source_id))] }),
    [jobId, frameOccurrences],
  );
  const trackKeys = inSequence ? TRACK_BINDINGS : undefined;
  // No action declares propagation. `pre_label` is the job's declaration for an unattended
  // model run into it — open batch, unfinished job — the two job-wide gates propagation
  // has; whether each frame takes a proposal is the server's to judge.
  const propagationWithheld = declares({ allowed_actions: jobActions }, JOB_ACTION.preLabel)
    ? null
    : "This job is finished or its batch is not open for annotation.";
  const setPropagation: Dispatch<SetStateAction<PropagationSession>> = useCallback(
    (update) => onTrackRun((now) => ({ ...now, propagation: typeof update === "function" ? update(now.propagation) : update })),
    [onTrackRun],
  );
  useFrameEdits({ store, masks: frame.maskStore, poses: frame.poseStore, scan: frame.scanStore }, trackRun.propagation, setPropagation);
  // An accepted propagation is a step of its own: the keys take it back only while it is the last one.
  const acceptKeys = acceptHistoryBindings(trackRun.propagation.history, propagationWithheld, historyScope);
  // What the last undo or redo of an accept said belongs to the frame it was said on, as every editor notice does.
  useEffect(() => {
    setPropagation((now) => (now.historyNotice === null || now.history.pending !== null ? now : { ...now, historyNotice: null }));
  }, [setPropagation]);
  // The layer that has the keyboard overrides the scene's undo, redo and delete; poses after masks.
  // The selection's arrow nudge goes first, so a selected joint's nudge wins over it.
  const maskBindings = useMemo(
    () =>
      maskKeys === undefined && poseKeys === undefined && reviewKeys === undefined && trackKeys === undefined && acceptKeys === undefined && nudgeKeys.length === 0
        ? undefined
        : [...nudgeKeys, ...(maskKeys ?? []), ...(poseKeys ?? []), ...(reviewKeys ?? []), ...(trackKeys ?? []), ...(acceptKeys ?? [])],
    [nudgeKeys, maskKeys, poseKeys, reviewKeys, trackKeys, acceptKeys],
  );
  /** Whether a dragged polygon vertex snaps to other shapes: the panel's switch, the canvas's rule. */
  const [snapping, setSnapping] = useState(false);
  /**
   * Which of a proposal's candidates the canvas's review bar is on.
   *
   * A view of the session and never part of it: accepting writes the chosen set
   * whichever candidate anybody was looking at, so `SuggestionState` has no focus
   * and does not grow one. Held against the answer it was set on — a new answer
   * is a new list, and the focus starts again at its first candidate rather than
   * pointing into a list it was never about.
   */
  const [reviewFocus, setReviewFocus] = useState<{
    readonly answer: SuggestionState["suggestions"] | null;
    readonly index: number;
  }>({ answer: null, index: 0 });
  /** The object bar's other door into the panel's attributes form. */
  const attributesHandle = useRef<AttributesHandle | null>(null);

  const browserRuntime = useBrowserInferenceRuntime();
  const browserCatalog = browserRuntime?.modelCatalog;
  const browserModels = useSyncExternalStore(
    browserCatalog?.subscribe ?? subscribeToNothing,
    browserCatalog?.snapshot ?? emptyBrowserModels,
    browserCatalog?.snapshot ?? emptyBrowserModels,
  );

  useEffect(() => {
    return () => browserRuntime?.setActiveAsset?.(null);
  }, [browserRuntime]);

  /**
   * The connection list, fetched **only once the tool is armed**.
   *
   * A job nobody suggests on makes no inference request at all, which is the same
   * discipline `useActiveSchema` follows two blocks down: a read that only one
   * surface needs is enabled by that surface. The cost is a moment where the
   * answer is not known yet, and `usableConnection` names it (`checking`) rather
   * than leaving a click to vanish into it.
   */
  const connections = useConnections(session !== null);
  /**
   * Which model this project suggests through, when there is more than one.
   *
   * **Remembered per project, never substituted.** Used again only while it is
   * still a candidate for the held class; otherwise no model is in use and the
   * bar asks for a pick (`pick-model`). With nothing remembered, the first
   * candidate is used.
   *
   * `readPref`/`writePref` rather than server state: it is a view preference in
   * `prefs.ts`'s own sense — a choice about this browser, not a fact about the
   * workspace, and one that must not turn into a write every annotator on a
   * shared workspace fights over.
   */
  const [preferredConnection, setPreferredConnection] = useState<string | null>(() =>
    readPref(preferredConnectionKey(projectId)),
  );
  const { blocker: usableBlocker } = usableConnection(connections.data?.items);
  /**
   * The installation's catalog, read for the model list's card — only once
   * somebody has opened that list, so arming the tool costs no extra request.
   */
  const [catalogWanted, setCatalogWanted] = useState(false);
  const providers = useProviders(catalogWanted);
  const catalog = useMemo(() => (providers.data === undefined ? undefined : entriesOf(providers.data.items)), [providers.data]);
  const detectClass = store.document.schema.classes.find((declared) => declared.name === session?.labelClass);
  const sessionKinds = detectClass === undefined ? [] : allowedGeometriesFor(detectClass);
  /*
    The bar's list: only what is ready, answers the ask, and draws a shape this
    class holds (`suggestModels`). A click goes through the remembered model, or
    the first when none is remembered; otherwise the bar asks for a pick. An empty
    list means no model draws a shape this class holds, and the tool says so
    rather than send a click that would be refused.
  */
  const listing = suggestModels(connections.data?.items, sessionKinds, catalog);
  const candidates = listing.outline;
  const connection = defaultModel(candidates, preferredConnection);
  const serverBlocker =
    usableBlocker ?? (candidates.length === 0 ? "not-capable" : connection === undefined ? "pick-model" : null);
  const serverExecutor = useServerSuggestionExecutor(connection?.id ?? null);
  /**
   * Which detector Detect all asks, when more than one fits — picked in the same
   * list as the click's model, one pick per ask, and remembered per project on
   * the same terms: never substituted (`usableDetectConnection`).
   */
  const [preferredDetector, setPreferredDetector] = useState<string | null>(() =>
    readPref(preferredDetectorKey(projectId)),
  );
  const { connection: detectConnection, blocker: detectBlocker } = usableDetectConnection(
    connections.data?.items,
    sessionKinds,
    preferredDetector,
  );
  const serverDetectExecutor = useServerDetectionExecutor(detectConnection?.id ?? null);
  const [preferredOutliner, setPreferredOutliner] = useState<string | null>(() =>
    readPref(preferredOutlinerKey(projectId)),
  );
  const pipeline = outlinePipeline(connections.data?.items, sessionKinds, preferredDetector, preferredOutliner);
  const proposeOutlines = useProposeOutlines();
  const acceptProposals = useAcceptProposals(jobId, asset.id);
  /** The session ask that Detect and outline made, and its answer once it lands. */
  const [outlineAsk, setOutlineAsk] = useState<{
    readonly serial: number;
    readonly set: ProposalSet | null;
  } | null>(null);
  const acceptingOutlines = useRef(false);

  const [browserTargetsRefreshKey, setBrowserTargetsRefreshKey] = useState(0);
  const [browserTargets, setBrowserTargets] = useState<readonly BrowserSuggestionTarget[] | undefined>(undefined);
  useEffect(() => {
    if (browserRuntime === null) {
      setBrowserTargets([]);
      return;
    }
    let cancelled = false;
    setBrowserTargets(undefined);
    void browserRuntime.listTargets().then((targets) => {
      if (!cancelled) setBrowserTargets(targets);
    });
    return () => {
      cancelled = true;
    };
  }, [browserRuntime, browserTargetsRefreshKey, browserModels]);
  const answerableBrowserTargets =
    browserCatalog === undefined ? browserTargets : readyBrowserTargets(browserTargets, browserModels);

  const [storedTarget, setStoredTarget] = useState<StoredSuggestTarget>(() => readStoredSuggestTarget(projectId));
  // Whether this session picked a browser target through `chooseTarget`, as opposed to one
  // merely read back from a preference. The catalog distinguishes a known uninstalled model
  // from a genuinely unknown stale ID; this ref still prevents an explicit in-session failure
  // from silently switching to Server.
  const explicitlyChosenBrowser = useRef(false);

  // A stale/unavailable *stored* preference falls back to Server silently, once the browser
  // target list has actually resolved enough to say the stored id isn't in it — not the
  // in-memory `storedTarget` state read at mount, so it does not fire on a spurious first
  // render before `listTargets()` has answered. It never rewrites the persisted
  // `suggest.target.<projectId>` key, so a later reload re-checks the same id once that
  // model has actually been re-acquired.
  useEffect(() => {
    const knownByCatalog =
      storedTarget.kind === "browser" && browserCatalog?.isKnown(storedTarget.targetId) === true;
    if (
      staleStoredBrowserTarget(
        storedTarget,
        browserTargets,
        explicitlyChosenBrowser.current,
        knownByCatalog,
      )
    ) {
      setStoredTarget({ kind: "server" });
    }
  }, [browserCatalog, browserTargets, browserModels, storedTarget]);

  const activeTarget: ActiveSuggestionTarget =
    browserRuntime !== null && storedTarget.kind === "browser"
      ? { kind: "browser", targetId: storedTarget.targetId }
      : { kind: "server", connectionId: connection?.id ?? "" };
  const activeBrowserTargetId = activeTarget.kind === "browser" ? activeTarget.targetId : null;
  const suggestArmed = session !== null;

  useEffect(() => {
    if (!suggestArmed || activeBrowserTargetId === null || browserCatalog === undefined) return;
    const selected = browserModels.find((entry) => entry.id === activeBrowserTargetId);
    if (selected?.state !== "installed") return;
    // This reads verified local bytes only. `acquire()` remains the sole operation allowed to
    // fetch a missing artifact, and the catalog publishes any activation failure for the panel.
    void browserCatalog
      .activate(activeBrowserTargetId)
      .catch(() => setBrowserTargetsRefreshKey((key) => key + 1));
  }, [activeBrowserTargetId, browserCatalog, browserModels, suggestArmed]);

  const blocker = computeSuggestBlocker(activeTarget, serverBlocker, answerableBrowserTargets);
  // `executorFor` throws for a target that isn't actually ready yet — which is exactly the
  // state selecting "This device" starts in, before a download ever completes — so this must
  // check readiness itself rather than trust `browserRuntime !== null` alone. Derived from
  // `blocker` rather than re-deriving "is this target in `browserTargets`" a second time:
  // `computeSuggestBlocker`'s browser case is exactly that check, and re-spelling it here
  // would let this guard and that one silently drift apart. `null` here is this file's
  // existing "nothing to send through" convention, already handled by `suggestAt`'s guard.
  const executor: SuggestionExecutor | null =
    activeTarget.kind === "browser"
      ? browserRuntime !== null && blocker === null
        ? browserRuntime.executorFor(activeTarget.targetId)
        : null
      : serverExecutor;
  // Server only: Local has no detector, and a detection is never sent to the
  // server in its place.
  const detectExecutor: DetectionExecutor | null = activeTarget.kind === "server" ? serverDetectExecutor : null;

  function chooseTarget(target: ActiveSuggestionTarget): void {
    if (target.kind === "browser") explicitlyChosenBrowser.current = true;
    setStoredTarget(target.kind === "browser" ? { kind: "browser", targetId: target.targetId } : { kind: "server" });
    writeStoredSuggestTarget(projectId, target);
  }

  /**
   * One clock over the wait, read by the canvas and by the panel alike.
   *
   * Called **here**, in the component that owns the session, rather than in each
   * surface that reports the wait: two calls would be two clocks, and the halo and
   * the card would cross their thresholds at whatever moment their own renders
   * happened to run. It takes a single boolean, so a refine click — which never
   * lowers `asking` — reads as one continuous period and the halo stays put
   * instead of blinking off and on.
   */
  const pending = usePendingIndicator(session?.status === "asking");

  function chooseConnection(connectionId: string): void {
    setPreferredConnection(connectionId);
    writePref(preferredConnectionKey(projectId), connectionId);
  }

  function chooseOutliner(connectionId: string): void {
    setPreferredOutliner(connectionId);
    writePref(preferredOutlinerKey(projectId), connectionId);
  }

  function chooseDetector(connectionId: string): void {
    setPreferredDetector(connectionId);
    writePref(preferredDetectorKey(projectId), connectionId);
  }

  /**
   * What a bare wheel does, remembered per browser and not per project.
   *
   * `prefs.ts`'s sense exactly, and more so than the connection above: this is a
   * fact about the *mouse on this desk*, so it must not follow somebody to
   * another machine, and it has nothing to do with which project is open.
   *
   * It exists because the annotator's device test cannot answer for a
   * high-resolution wheel — a Logitech MX Master and the rest of that class
   * report a fraction of a detent per event, which is the shape a trackpad
   * reports, and the kernel specification declines to bound the fraction. The
   * default is `auto`, which is that test unchanged.
   */
  const [preciseDeviceSeen, setPreciseDeviceSeen] = useState(
    () => readPref(PRECISE_DEVICE_PREF) === "seen",
  );

  /**
   * The canvas saw a trackpad prove itself, so the sighting is written down.
   *
   * State as well as storage: the canvas is handed it back on the next render,
   * which is what makes the fact survive a remount within the session as well as
   * a reload. Idempotent, because the canvas reports once per mount and a
   * remount would report again.
   */
  function noteTrackpadSeen(): void {
    if (preciseDeviceSeen) return;
    setPreciseDeviceSeen(true);
    writePref(PRECISE_DEVICE_PREF, "seen");
  }

  /**
   * Arming and disarming — and arming activates a class, exactly as every other
   * button on the strip does.
   *
   * `suggestClassFor` keeps a held class that can already hold a suggestion and
   * otherwise moves to the schema's first one, which is `ToolPalette`'s own rule:
   * a press moves the active class to one that derives the tool asked for, and a
   * press that would change *which* class without changing the tool changes
   * nothing.
   */
  function toggleSuggest(): void {
    if (readOnly) return;
    if (session !== null) {
      setSession(null);
      return;
    }
    const labelClass = suggestClassFor(store.document.schema, activeClass);
    if (labelClass === null) return;
    activateClass(labelClass);
    // The tolerance the job is already working at, so arming the tool on the
    // next frame does not quietly go back to the default.
    setSession(armed(labelClass, { ...DEFAULT_ADJUSTMENTS, tolerance }));
  }

  /**
   * A click on the canvas while the tool is armed: one more point, one more ask.
   *
   * The **accumulated** points go every time — the route is stateless and says
   * so — and the serial the transition stamped is captured here so a slow first
   * answer cannot overwrite a fast second one. Both callbacks fold through
   * `setSession`'s updater rather than through the closed-over `session`, because
   * by the time an answer lands the session has usually moved.
   */
  function suggestAt(point: Point, polarity: Polarity): void {
    if (session === null) return;
    ask(withPoint(session, point, polarity));
  }

  /**
   * Send the ask `withPoint` has just stamped: the accumulated points, the held
   * tool's kinds and the current setting.
   */
  function ask(next: SuggestionState): void {
    if (executor === null) return;
    const declared = store.document.schema.classes.find(
      (candidate) => candidate.name === next.labelClass,
    );
    if (declared === undefined) return;

    setSession(next);
    const asked = next.serial;
    const prompt = promptOf(next);
    const by = activeTarget.kind === "server" ? (connection ?? null) : null;
    void executor
      .suggest({
        projectId,
        assetId: asset.id,
        positive: prompt.positive,
        negative: prompt.negative,
        // The shape the strip is showing, not every shape the class admits —
        // sending the set would ignore the held tool. See `suggestGeometriesFor`.
        allowedGeometries: suggestGeometriesFor(declared, activeTool),
        adjustments: next.adjustments,
      })
      // Two handlers on one promise, never `.then(...).catch(...)`: a `.catch` chained
      // after would also swallow a failure in the fold above and report our own bug as
      // the model's refusal. `onSuccess`/`onError` never did that.
      .then(
        (answer) => {
          setSession((live) => (live === null ? live : answered(live, asked, readAnswer(answer, by))));
        },
        (error: unknown) => {
          setSession((live) => (live === null ? live : refused(live, asked, refusalProse(error))));
        },
      );
  }

  /**
   * Detect all: every instance of the session's class, through the server.
   *
   * A new ask with no points, stamped by `detecting` so an answer to anything
   * asked before is dropped. Offered only where `detectExecutor` exists — a
   * ready text-detection connection on Server — and never on Local, which has no
   * detector and is never routed to the server in its place.
   */
  function detectAll(): void {
    if (session === null || readOnly || detectExecutor === null) return;
    const declared = store.document.schema.classes.find((candidate) => candidate.name === session.labelClass);
    if (declared === undefined) return;
    const next = detecting(session);
    if (next === session) return;
    setSession(next);
    const asked = next.serial;
    const by = detectConnection ?? null;
    void detectExecutor
      .detect({
        projectId,
        assetId: asset.id,
        labelClass: declared.name,
        allowedGeometries: allowedGeometriesFor(declared),
      })
      .then(
        (answer) => {
          setSession((live) => (live === null ? live : answered(live, asked, readDetection(answer, by))));
        },
        (error: unknown) => {
          setSession((live) => (live === null ? live : refused(live, asked, refusalProse(error))));
        },
      );
  }

  /**
   * Detect and outline: a detector finds the session's class and a segmenter
   * outlines each find, through the server. A new ask like Detect all, so an
   * answer to anything asked before is dropped; nothing is written until Accept.
   */
  function detectAndOutline(): void {
    if (session === null || readOnly || pipeline?.outliner == null || activeTarget.kind !== "server") return;
    const declared = store.document.schema.classes.find((candidate) => candidate.name === session.labelClass);
    if (declared === undefined) return;
    const next = detecting(session);
    if (next === session) return;
    setSession(next);
    const asked = next.serial;
    setOutlineAsk({ serial: asked, set: null });
    void proposeOutlines
      .mutateAsync({
        jobId,
        assetId: asset.id,
        detectorId: pipeline.detector.id,
        segmenterId: pipeline.outliner.id,
        labelClass: declared.name,
      })
      .then(
        (set) => {
          setOutlineAsk((live) => (live?.serial === asked ? { serial: asked, set } : live));
          setSession((live) => (live === null ? live : answered(live, asked, readProposals(set))));
        },
        (error: unknown) => {
          setSession((live) => (live === null ? live : refused(live, asked, refusalProse(error))));
        },
      );
  }

  /**
   * Accepting a detect-and-outline answer: the server stores it, so provenance
   * keeps both stages, and the page takes the stored rows in rather than writing them again.
   *
   * Local edits are saved first, on the save queue's own turn, so the server holds what
   * the page does and the write cannot be refused as stale. The stored rows then join
   * the document as one command — one undo entry — under the server's own ids and the
   * session's record, so the next save finds nothing to create; undoing it deletes them
   * through the ordinary save.
   */
  function acceptOutlines(set: ProposalSet): void {
    if (session === null || readOnly || acceptingOutlines.current) return;
    const asked = session.serial;
    const kept = new Set(chosenSuggestions(session).map((one) => one.id));
    const proposals = set.proposals.filter((one) => kept.has(one.id));
    if (proposals.length === 0) return;
    acceptingOutlines.current = true;
    commit()
      .then(() => acceptProposals.mutateAsync({ set, proposals }))
      .then(
        (stored) => {
          const live = frameSession.getSnapshot().store;
          const drawn = parseAnnotations(stored.written)
            .filter(isDrawnAnnotation)
            .filter((one) => !live.document.annotations.has(one.id));
          frameSession.adopt(stored.written);
          if (drawn.length > 0) {
            live.execute(addAnnotationsCommand(drawn));
            live.select(selectionOf(drawn.map((one) => one.id)));
          }
          const recorded = stored.written.flatMap((one) => (one.inference == null ? [] : [[one.id, one.inference] as const]));
          if (recorded.length > 0) setSavedRecords((known) => new Map([...known, ...recorded]));
          claimed(acceptedClaims(set, stored.written));
          setSession((now) => (now === null || now.serial !== asked ? now : cleared(now)));
          toast.success(
            stored.written.length === 1 ? "Added 1 outline" : `Added ${stored.written.length} outlines`,
          );
        },
        (error: unknown) => {
          setSession((now) => (now === null ? now : refused(now, asked, refusalProse(error))));
        },
      )
      .finally(() => {
        acceptingOutlines.current = false;
      });
  }

  /**
   * Accept: the chosen shapes as ordinary annotations, one history entry,
   * `provenance: model`.
   *
   * Through `addAnnotationsCommand` — the plural of the command a finished draw
   * produces — so the write path, the undo step and the save diff are all the
   * ones that already exist. The frame enters at `annotated` through the normal settle,
   * which is the decision that matters here: an interactively accepted suggestion
   * is not a *silent* write. A person chose this shape, so they own it, and
   * `pre_labeled` — where unattended batch prediction lands, unowned — is not
   * where an accepted suggestion belongs.
   *
   * The session is cleared rather than disarmed: somebody who accepted one shape
   * is usually about to click the next thing.
   */
  function acceptSuggestion(): void {
    if (session === null || readOnly) return;
    if (outlineAsk?.set != null && outlineAsk.serial === session.serial) {
      acceptOutlines(outlineAsk.set);
      return;
    }
    const drawn = acceptedAnnotations(store.document, session, randomUuid);
    if (drawn.length === 0) return;
    const chosen = chosenSuggestions(session);
    drawn.forEach((annotation, index) => {
      const by = chosen[index]?.suggestedBy;
      if (by !== undefined) suggestedBy.current.set(annotation.id, by);
    });
    // One command for however many shapes were chosen, so one undo takes back
    // exactly what one acceptance created. The shapes let go of go with the
    // session and are never written.
    store.execute(addAnnotationsCommand(drawn));
    store.select(selectionOf(drawn.map((one) => one.id)));
    setSession(cleared(session));
  }

  /** The review bar moves to a candidate: Next, or a click on one. */
  function focusCandidate(index: number): void {
    if (session === null) return;
    setReviewFocus({ answer: session.suggestions, index });
  }

  /** One detection candidate chosen or let go, from the canvas or the bar. */
  function toggleSuggestion(index: number): void {
    if (session === null) return;
    setSession((live) => (live === null ? live : withChoice(live, index, live.chosen[index] !== true)));
  }

  /** A tolerance applied here: no request, so a held key is free. */
  function applyTolerance(next: number): void {
    if (session === null) return;
    setSession(withTolerance(session, next));
    setTolerance(next);
  }

  /**
   * `[` and `]`, answering `false` where there is nothing for them to move.
   *
   * The declaration decides, not this file: a box class never has the tolerance
   * in `parameters`, so the bracket falls through to the browser rather than
   * being swallowed by a control that is not on screen.
   */
  function stepTolerance(direction: -1 | 1): boolean {
    if (session === null || !session.parameters.includes("tolerance")) return false;
    const next = steppedTolerance(session.adjustments.tolerance, direction);
    if (next === session.adjustments.tolerance) return false;
    applyTolerance(next);
    return true;
  }

  /**
   * Escape, in two layers: clear what is pending, then put the tool away.
   *
   * Most-recent-first: the points are nearer to hand than the tool. Each press
   * undoes one thing, and nothing is ever undone that the person cannot see. The
   * Detail setting is inline in the bar, not behind a disclosure, so there is no
   * section for a first press to close.
   */
  function discardSuggestion(): void {
    if (session === null) return;
    // Ahead of the state change and not merely as a consequence of it. Dropping
    // `asking` would hide the halo through the ordinary path, which honours the
    // visibility floor — so a take-back would leave its own indicator on screen
    // for another quarter second, which is not a take-back.
    pending.cancel();
    setSession(hasPending(session) ? cleared(session) : null);
  }

  /**
   * The class the session would run under: the active one, or `null` where it can
   * hold nothing a segmenter proposes.
   */
  const suggestibleClass = suggestibleClassIn(store.document.schema, activeClass);

  /**
   * The active class moved, and the tool goes with it.
   *
   * Discarding the session whenever the active class leaves the one it captured
   * reads as consistent — moving the active class is how this build spells
   * switching tools — and it is wrong: arming is a decision about how to work and
   * picking a class is the next thing somebody does, so a class switch
   * ends what is *pending* and not the session. `withClass` is the whole rule —
   * swap, discard the preview, or park — and it returns the state by identity when
   * the class did not really move, so this can fold unconditionally.
   *
   * Keyed on the derived class rather than on `activeClass`, so a schema that
   * changed under the session is answered too, and so the effect is a no-op for
   * two different classes that both park.
   *
   * The strip's other buttons, the panel's list and every digit hotkey all end at
   * `activateClass`, so this one effect covers all of them — where a handler on
   * each would be four places to add the fifth door to. Arming is unaffected: it
   * activates the class first and opens the session with the same name, so the
   * two agree by the time this runs.
   */
  useEffect(() => {
    setSession((live) => (live === null ? live : withClass(live, suggestibleClass)));
  }, [suggestibleClass]);

  /**
   * The one capability the canvas hands out rather than owning.
   *
   * It used to be `(name) => name === TOGGLE_HELP` — which returns **true**, the
   * value that means *the host handled this*, while rendering nothing. So `?`
   * was consumed and then discarded: the user got no help, and the engine had
   * been told the request was served, so nothing else could pick it up.
   *
   * `false` for anything else, which is what that return value is for.
   */
  function hostAction(name: string): boolean {
    if (name === ACCEPT_UNDO) {
      propagationHistory.undo("keys");
      return true;
    }
    if (name === ACCEPT_REDO) {
      propagationHistory.redo("keys");
      return true;
    }
    if (name === TOGGLE_HELP) {
      setHelpOpen((open) => !open);
      return true;
    }
    // `c`. Still claimed while read-only, where it does nothing: the
    // classes region is absent there, so the ref holds null and the
    // focus call is a no-op — which is exactly what "C does nothing" means,
    // with no second spelling of the mode to keep in step.
    if (name === FOCUS_CLASS_FIELD) {
      classFilterRef.current?.focus();
      return true;
    }
    // `mod+s`. Claimed even where it does nothing — a read-only view still has to
    // stop the browser's Save Page dialog opening over the canvas.
    if (name === SAVE) {
      if (!readOnly) attempt();
      return true;
    }
    // `↵` with nothing being drawn used to be Next. There is no Next any more —
    // the way on is the stepper and the arrows — so the chord is not claimed and
    // falls through: an Enter meant to finish a shape still does, through the
    // adapter's commit, and an idle one does nothing rather than leave the frame.
    if (name === SAVE_AND_NEXT) return false;
    // `←` / `→`, the dock stepper's chords and its same save-first `go`. Answered
    // `false` at either end, so the key falls through where there is nowhere to go.
    if (name === PREV_FRAME || name === NEXT_FRAME) {
      const delta = name === PREV_FRAME ? -1 : 1;
      const next = assetIndex + delta;
      if (next < 0 || next >= assetCount) return false;
      go(delta);
      return true;
    }
    // The dock's longer moves — `shift+←` / `shift+→` ten frames, `Home` / `End`
    // the ends — on the same save-first path, answered `false` where they would
    // not move, so the key falls through.
    if (name === LEAP_BACK || name === LEAP_FORWARD || name === FIRST_FRAME || name === LAST_FRAME) {
      const target =
        name === FIRST_FRAME
          ? 0
          : name === LAST_FRAME
            ? assetCount - 1
            : Math.min(Math.max(assetIndex + (name === LEAP_BACK ? -FRAME_LEAP : FRAME_LEAP), 0), assetCount - 1);
      if (target === assetIndex) return false;
      goTo(target);
      return true;
    }
    // `g`, the dock's panel of the job's frames. A key opened it, so the frame
    // on screen takes the focus with its ring.
    if (name === TOGGLE_FRAMES) {
      setGalleryOpen((open) => !open);
      return true;
    }
    if (name === NEXT_UNSETTLED || name === NEXT_LOW_SCORE) {
      goToReview(name === NEXT_UNSETTLED ? "unsettled" : "low-score");
      return true;
    }
    // `r`, the job's review — where the frames still waiting on a decision are
    // settled and the job is finished. A viewer may look at it too.
    if (name === OPEN_REVIEW) {
      setReviewOpen(true);
      return true;
    }
    // `t`, the frame's tags. Only on a schema that declares a tag class: a key
    // that opened an empty panel would be a control about nothing.
    // `i`, the frame's information card on the stage's corner.
    if (name === TOGGLE_INFO) {
      setInfoOpen((open) => !open);
      return true;
    }
    if (name === TOGGLE_TAGS) {
      if (!hasTagClasses) return false;
      toggleTags();
      return true;
    }
    // `s`. Claimed even where it does nothing — a read-only frame still
    // has to swallow the chord rather than let a bare letter reach the page
    // around the canvas, which is why the registry claims it at all.
    if (name === TOGGLE_SUGGEST) {
      toggleSuggest();
      return true;
    }
    // `h`. Claimed in every mode, unlike every other chord in this function:
    // navigating a frame is the one thing a viewer does most of, and a hand that
    // worked only while a batch was open would be a control that disappears
    // exactly when it is most of what is left.
    if (name === TOGGLE_HAND) {
      setHandTool((on) => !on);
      return true;
    }
    // `↵` and `Esc`, substituted by the adapter only while a session is live, so
    // neither reaches here unless there is something to accept or take back.
    if (name === ACCEPT_SUGGESTION) {
      acceptSuggestion();
      return true;
    }
    if (name === DISCARD_SUGGESTION) {
      discardSuggestion();
      return true;
    }
    if (proposalReview.hostAction(name)) return true;
    if (trackHostAction(name)) return true;
    // The brackets answer `false` when there is no session, or when the server
    // has not declared the tolerance as applying here — a box class — so the
    // chord falls through to the browser rather than being swallowed by a
    // control that is not on screen.
    // The brush's rows first: the mask history's undo, redo and delete, `e`,
    // `n`, and the brackets when no suggestion is showing to step instead.
    // The arrows, while the selection can be moved: one undo step per press, held while a gesture is.
    if (runSelectionNudge(store, name, readOnly || busy)) return true;
    if (masks?.hostAction(name, suggesting !== null) === true) return true;
    // The pose rows: the pose history's undo, redo and delete, and the joint keys.
    if (poses?.hostAction(name) === true) return true;
    // `u` is the pose's joint skip while poses hold the keyboard; with no joint
    // to skip it is still the review queue's step, rather than a swallowed key.
    if (name === SKIP_JOINT) {
      goToReview("unsettled");
      return true;
    }
    if (name === COARSER_SUGGESTION) return stepTolerance(-1);
    if (name === FINER_SUGGESTION) return stepTolerance(1);
    return false;
  }

  // The map the canvas itself resolves against, so the sheet cannot list a chord
  // the engine does not answer to. `AnnotatorCanvas` builds its own from the same
  // function and no overrides are passed here, so the two agree by construction.
  const registry = useMemo(() => defaultRegistry(store.document.schema, maskBindings ?? []), [store, maskBindings]);

  const save = useSaveAnnotations(jobId, asset.id, (id) => suggestedBy.current.get(id) ?? null);
  // The add-a-class chain. The *active* schema, not this batch's pin: the next version is
  // composed on what the project declares now, and the pin is what moves onto it.
  //
  // **Only while a surface that needs it is open**, and that is a rule rather
  // than a saving. This page is judged against the pinned version, and
  // `e2e/annotate.spec.ts` asserts that opening a job makes no request to
  // `/schema` at all — a page that read the active version would offer classes
  // the API then refuses. Two surfaces are entitled to ask: the dialog composes
  // the next version on the active classes, and the pin badge's popover exists to
  // say how far behind the pin is. One hook, enabled by either, because two
  // observers of one query key is one request and two spellings of "when may we
  // ask" that could drift.
  const activeSchema = useActiveSchema(projectId, addingClass);
  /**
   * The dialog's own accumulation — a row on the server, not only this
   * component's state — `annotation`, never `curated`, so a half-finished
   * editor composition on the Schema tab can never be swept into what this
   * dialog publishes.
   *
   * Gated on `addingClass`, `activeSchema`'s own reason: a mount that read this
   * on every job open would make a request the annotator has no business
   * making until somebody actually opens the dialog.
   *
   * The draft is what publishes. `save` write-throughs a bank as it happens;
   * `publish` below is preceded by one more `save` — composed on the *current*
   * active classes, since a press days apart from the last bank must not
   * publish against whichever version was active then — so the draft holds
   * exactly the contract that gets published, and nothing this dialog sends can
   * diverge from what the draft contains. `discard` covers Cancel's confirm and
   * the resumed-draft banner; a successful publish needs no discard of its own,
   * since `SchemaDraftService.publish` deletes the draft server-side once it
   * has read it.
   */
  const schemaDraft = useSchemaDraft(projectId, "annotation", addingClass);
  const offeredGeometries = useOfferedGeometries(addingClass);
  const saveDraft = useSaveSchemaDraft(projectId, "annotation");
  const discardDraft = useDiscardSchemaDraft(projectId, "annotation");
  const publishDraft = usePublishSchemaDraft(projectId, "annotation");
  const setProgress = useSetAssetProgress(jobId);
  const startBatch = useBatchTransition(batchId, "start");
  const startJob = useJobTransition(jobId, "start");
  const finishJob = useJobTransition(jobId, "complete");

  /**
   * Looking never starts a batch; starting the job inside an open one is part of opening it.
   *
   * An `approved` batch opens read-only — its frames declare no `annotate` — and the
   * banner's `Start annotating` is the only thing on this page that sends
   * `POST /batches/{id}/start`. Once the refetched job declares `start` (its batch is
   * then `in_annotation`), the job is started on its own: without that move nothing in
   * the browser takes it `pending → in_progress`, and `JobService.complete` refuses
   * forever. Both gates are `declares(...)`, never this page's reading of the states.
   *
   * The job start is sent at most once per mounted workspace, guarded by a ref rather
   * than by the mutation's flags: those are false again after a refusal (a silent 409
   * loop), and under StrictMode's double-invoked effects they have not updated between
   * the two runs. Its refusal lands in `openingRefusal` through `mutateAsync`'s own
   * promise for the same reason — the throwaway first invocation's observer is not the
   * one the committed render reads.
   *
   * `INVALID_TRANSITION` on either start means the move was already made (a cached
   * declaration still offering it), so it re-reads and says nothing; every other
   * refusal is surfaced. A batch started elsewhere re-reads the job too: its cached
   * declaration was answered against the approved batch and would never offer `start`.
   */
  const [openingRefusal, setOpeningRefusal] = useState<unknown>(null);
  const sentJobStart = useRef(false);
  const queries = useQueryClient();

  const openingFailed = useCallback(
    (error: unknown, stale: readonly (readonly unknown[])[]): void => {
      if (asApiError(error).code === "INVALID_TRANSITION") {
        for (const queryKey of stale) void queries.invalidateQueries({ queryKey });
        return;
      }
      setOpeningRefusal(error);
    },
    [queries],
  );

  const mayStartBatch = declares({ allowed_actions: batchActions }, BATCH_ACTION.start);
  const mayStartJob = declares({ allowed_actions: jobActions }, JOB_ACTION.start);

  const startAnnotating = useCallback(() => {
    setOpeningRefusal(null);
    startBatch.mutateAsync().catch((error: unknown) => {
      openingFailed(error, [batchKeys.batch(batchId), jobKeys.job(jobId)]);
    });
  }, [batchId, jobId, openingFailed, startBatch]);

  useEffect(() => {
    if (!mayStartJob || sentJobStart.current) return;
    sentJobStart.current = true;
    startJob.mutateAsync().catch((error: unknown) => {
      openingFailed(error, [jobKeys.job(jobId)]);
    });
  }, [jobId, mayStartJob, openingFailed, startJob]);

  /**
   * What a save would carry, for what the bar says about the work. A save
   * itself plans afresh at the moment it is sent (`commit`), against the record
   * the save before it left — never against this render's copy. A scan's
   * cuboids are planned by the scan workspace against the same record.
   */
  const scanPlan = scan?.plan ?? null;
  const maskDocument = masks?.snapshotDocument ?? null;
  const poseDocument = poses?.snapshotDocument ?? null;
  const plan = useMemo(() => {
    const image = planSave(snapshot.document, frame.server, frame.minted);
    return mergePlans(
      image,
      ...(scanPlan === null ? [] : [scanPlan]),
      ...(maskDocument === null ? [] : [planMaskSave(maskDocument, frame.server, frame.minted)]),
      ...(poseDocument === null ? [] : [planPoseSave(poseDocument, frame.server, frame.minted)]),
    );
  }, [snapshot.document, frame.server, frame.minted, scanPlan, maskDocument, poseDocument]);
  const dirty = !isEmptyPlan(plan);

  /**
   * The saves, one at a time.
   *
   * A second save planned while the first was out would plan against a record
   * that does not know the first one's ids yet, and create its shapes twice. So
   * every save — the timer's, `mod+s`, the one a navigation makes first — joins
   * the end of this chain and plans when its turn comes, against what the one
   * before it left. A ref rather than state: it is read at the moment of sending,
   * and nothing renders from it (`save.isPending` is what the bar reads).
   */
  const saveQueue = useRef<Promise<void>>(NOTHING_OUT);
  const { mutateAsync: sendSave } = save;

  /**
   * Save whatever differs from the server, now — or nothing, when nothing does.
   *
   * Rejects with the kernel's refusal, which renders off `save.error`; see
   * `attempt` for the callers that must not move on when it does.
   */
  const commit = useCallback((): Promise<void> => {
    const turn = saveQueue.current.then(async () => {
      const next = frameSession.plan();
      if (isEmptyPlan(next)) return;
      const answer = await sendSave(next);
      frameSession.saved(next, answer);
      warnUnclaimed(next.created, answer.created, toast.warning);
      const recorded = next.created.flatMap((one, position) => {
        const inference = answer.created[position]?.inference;
        return inference == null ? [] : [[one.id, inference] as const];
      });
      if (recorded.length > 0) setSavedRecords((known) => new Map([...known, ...recorded]));
    });
    // The chain carries on whatever this turn's outcome; the outcome is the
    // caller's, who holds `turn`.
    saveQueue.current = turn.then(nothing, nothing);
    return turn;
  }, [sendSave, frameSession]);
  useEffect(() => {
    commitLatest.current = commit;
  }, [commit]);

  /**
   * Adding a class, and the reason this is one callback rather than three buttons.
   *
   * The order is the design — see `AddClassDialog`'s docstring. Sequential
   * `mutateAsync` rather than chained `onSuccess`, because each step must *not*
   * run if the one before it refused, and because the failure has to reach the
   * dialog as one error rather than three that could each be showing.
   *
   * `activeClass` is set last and survives what follows: it lives here, outside
   * the store, so the rebuild the schema refetch triggers does not clear it — the
   * user is drawing with the class they just made before the canvas has finished
   * settling.
   */
  /**
   * Whether this batch will take a new schema version's pin.
   *
   * `REPINNABLE_STATES` is `{approved, in_annotation}` — a completed batch's pin
   * is frozen history — and the wire declares it, so this page asks rather than
   * restating the set. Read *before* the publish, not discovered after it.
   */
  const canRepin = declares({ allowed_actions: batchActions }, BATCH_ACTION.repin);

  const addClass = useCallback(
    async (added: readonly LabelClassBody[], note: string): Promise<void> => {
      const active = activeSchema.data;
      if (active === undefined || added.length === 0) return;
      saveDraft.reset();
      publishDraft.reset();
      try {
        await runAddClass({
          save: commit,
          publish: async (classes, description) => {
            /**
             * Publish through the draft, so what is published can never diverge
             * from what the draft holds — `usePublishSchemaDraft` sends only a
             * revision, and the server publishes whatever the draft contains at
             * that revision.
             *
             * A save immediately before the publish, addressed at the *composed*
             * contract, because every bank up to now wrote only what this
             * sitting added — the compose has to happen against whichever
             * version is active *at publish time*, and doing it earlier would
             * risk publishing against a version that has since moved. This is
             * also the one write that folds in the currently-typed-but-not-yet-
             * banked form entry, since a bank only fires on `Create and add
             * another`, never on the primary press.
             *
             * `annotation`, because this door is only reachable part-way through
             * labeling an asset: somebody needed a class that was not there and
             * the version is a side effect of that, not a decision about the
             * contract. It is what lets a version history collapse a run of
             * these and still show every version authored in the schema editor.
             */
            const written = await saveDraft.mutateAsync({
              classes: toDraft(classes),
              note: description,
              basedOn: active.version,
              revision: schemaDraft.data?.revision ?? null,
            });
            return publishDraft.mutateAsync({ revision: written.revision });
          },
          // Asked before anything is published, which is the whole of F23: the
          // chain used to publish and *then* discover the pin would not move.
          activeClasses: active.classes,
          added,
          note,
        });
        /**
         * The **last** class written becomes the drawing class.
         *
         * Last rather than first, because a session is written in the order
         * somebody thought of them and the one they are about to draw is the one
         * they just described. It survives what follows: `activeClass` lives
         * outside the store, so the rebuild the schema refetch triggers does not
         * clear it — the user is drawing with the class they just made before the
         * canvas has finished settling.
         *
         * And it is *said*, because on a busy canvas an armed class is a swatch
         * in the top bar and nothing else moved. A session of three publishes one
         * version and arms one class, which is two facts nobody watched happen.
         */
        const armed = added[added.length - 1]?.name;
        if (armed !== undefined) activateClass(armed);
        toast.success(
          added.length === 1
            ? `Added “${armed}” — drawing with it now`
            : `Added ${added.length} classes — drawing with “${armed}”`,
        );
        setAddingClass(false);
      } catch {
        // Held on the mutations themselves; the dialog reads whichever refused.
        // Rethrowing would reach no handler and surface as an unhandled rejection.
      }
    },
    [activateClass, activeSchema.data, commit, publishDraft, saveDraft, schemaDraft.data],
  );

  /**
   * The unsaved-changes guard.
   *
   * `beforeunload` covers the tab and the reload; the navigator's own buttons save
   * first, which is the save-on-navigate half. There is no in-app router event to
   * hook, because this component does not know it is on a route — the app owns
   * that, and a screen that reached for a router would only work inside one.
   */
  const unsettled = dirty || save.isPending;
  useEffect(() => {
    if (!unsettled) return;
    const warn = (event: BeforeUnloadEvent): void => {
      event.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [unsettled]);

  /**
   * Save, then — only if the save stored everything — do `then`.
   *
   * `commit` goes through `mutateAsync`, which rejects on a refusal. Four call
   * sites used to spell that `void commit(...)`, which is not a handler: with no
   * error boundary and no `unhandledrejection` listener anywhere in the product,
   * each rejection was invisible in production and a console warning nowhere
   * anybody was looking (audit F7).
   *
   * The rejection handler is empty *because* the refusal is rendered off
   * `save.error` — the `save-refusal` notice, and `Not saved` on the bar. This is
   * not "ignore the failure", it is "the failure has a home and it is not this
   * promise". `then` is the part that must not run on a refusal: a save that
   * refused must not navigate away from the work it failed to store. Two
   * handlers on one promise, so a failure *inside* `then` is not mistaken for
   * the save's and stays loud.
   */
  const attempt = useCallback(
    (then?: () => void, failed?: () => void): void => {
      commit().then(
        () => then?.(),
        () => {
          // Rendered off `save.error`; `failed` only lets a caller release what it held.
          failed?.();
        },
      );
    },
    [commit],
  );
  const quietRef = useRef(false);
  const propagationHistory = usePropagationHistory({
    jobId,
    batchId,
    session: trackRun.propagation,
    onSession: setPropagation,
    withheld: propagationWithheld,
    saveThen: attempt,
    forget: (ids) => frameSession.forget(ids, quietRef.current),
    scope: historyScope,
  });

  /**
   * Open a frame by its position, saving first.
   *
   * Extracted from `go` so the gallery's tiles and the navigator's `‹` / `›` are
   * literally the same path rather than two spellings of it — principle 10 is
   * enforced in one place, and a refused save keeps you on the frame with the
   * refusal on screen whichever control you pressed.
   */
  function goTo(next: number): void {
    if (next === assetIndex || next < 0 || next >= assetCount) return;
    attempt(() => onNavigate(next));
  }

  function go(delta: number): void {
    goTo(Math.min(Math.max(assetIndex + delta, 0), assetCount - 1));
  }

  const { filter: reviewFilter, threshold: reviewThreshold } = review;
  const [noneFound, setNoneFound] = useState<{ text: string; filter: typeof reviewFilter; threshold: number } | null>(null);
  const reviewNone =
    noneFound !== null && noneFound.filter === reviewFilter && noneFound.threshold === reviewThreshold ? noneFound.text : null;

  // The class hotkeys reach tags without the tag panel, so the review's label
  // policy is asked here too: a refusal is a sentence on the stage, never a removal.
  const [refusedTag, setRefusedTag] = useState<string | null>(null);
  function tagBlockedBy(document: AnnotationDocument, labelClass: string): string | null {
    const tags = annotationsInDrawOrder(document).filter(isTagAnnotation);
    return tagOnBlockedBy(review.policy, tagReviewRows(tags, (id) => review.isAccepted(asset.id, id)), labelClass);
  }
  function admitTag(labelClass: string): boolean {
    const blocked = tagBlockedBy(store.document, labelClass);
    setRefusedTag(blocked === null ? null : labelClass);
    return blocked === null;
  }
  const tagRefusal = refusedTag === null ? null : tagBlockedBy(snapshot.document, refusedTag);

  const [confirmTriedUnder, setConfirmTriedUnder] = useState<typeof review.policy | null>(null);
  const confirmTried = confirmTriedUnder === review.policy;
  function confirmBlocked(document: AnnotationDocument): string | null {
    const tags = annotationsInDrawOrder(document).filter(isTagAnnotation);
    return confirmBlockedBy(review.policy, tagReviewRows(tags, (id) => review.isAccepted(asset.id, id)));
  }
  const confirmRefusal = confirmTried ? confirmBlocked(snapshot.document) : null;

  /** The review queue's next frame, through `goTo`'s save-first path; with none, a sentence and no move. */
  function goToReview(target: ReviewTarget): void {
    const next = nextEligible(assets, assetIndex, 1, (one) => eligible(one, target, reviewFilter, reviewThreshold));
    if (next === null) {
      const narrowed = isFiltered(reviewFilter);
      const what =
        target === "unsettled"
          ? `No other ${noun} needs review`
          : target === "low-score"
            ? `No other ${noun} has a model score below ${formatScore(reviewThreshold)}`
            : `No other ${noun} was bulk-confirmed`;
      setNoneFound({ text: `${what}${narrowed ? " within the gallery's filters" : " in this job"}.`, filter: reviewFilter, threshold: reviewThreshold });
      return;
    }
    setNoneFound(null);
    setGalleryOpen(false);
    goTo(next);
  }

  /** `goTo` for a step along a track, which can land on this very frame when its bytes repeat. */
  function openTrackStep(next: number, then: () => void): void {
    if (next < 0 || next >= assetCount) return;
    const arriving = assets[next];
    attempt(() => {
      then();
      if (arriving !== undefined) onTrackArrival({ assetId: arriving.id });
      if (next !== assetIndex) onNavigate(next);
    });
  }


  /**
   * `skipped → unannotated`, the only edge out.
   *
   * It never moves off the frame: reversing a skip is coming back to this asset
   * to work on it, so moving them off it would undo the point of the click.
   * Work in progress is still committed first, for the same reason navigating is.
   */
  const skipped = asset.progress === "skipped";

  function unskip(): void {
    attempt(() => setProgress.mutate({ assetId: asset.id, progress: "unannotated" }));
  }

  // A tag renders in neither canvas layer, so counting it here made the badge
  // disagree with the picture. Same filter as the panel's own counter.
  const objects = annotationsInDrawOrder(snapshot.document).filter(
    (annotation) => !isTagAnnotation(annotation),
  );
  /** What the rail's hide-all hides: the drawn objects, a scan's 3D labels and the poses, never a tag. */
  const hideable = [
    ...objects.map((one) => one.id),
    ...[...(scan?.snapshot.document.annotations.keys() ?? [])],
    ...[...(poseDocument?.annotations.keys() ?? [])],
  ];
  const allObjectsHidden = hideable.length > 0 && hideable.every((id) => hiddenIds.has(id));
  /** Whether the pinned schema declares a tag class — the rail's tag button and `t` exist only then. */
  const hasTagClasses = store.document.schema.classes.some(isTaggableClass);
  /**
   * Open the tags beside the rail's button, or close them.
   *
   * Placed at the button's own height, read when it opens: the rail's order is
   * the schema's, so a fixed offset would point at a different tool on another
   * project.
   */
  // Escape closes the tags wherever the focus is — the canvas keeps the keyboard
  // while they are open, so the panel's own `onKeyDown` would not hear it.
  const popoverOpen = popover !== null;
  useEffect(() => {
    if (!popoverOpen) return;
    const close = (event: KeyboardEvent): void => {
      if (event.key !== "Escape") return;
      // A popover inside the panel closes on its own Escape and gives the focus back to its button.
      if (event.target instanceof Element && event.target.closest('[data-slot="popover-content"]') !== null) return;
      event.preventDefault();
      event.stopPropagation();
      setPopover(null);
    };
    window.addEventListener("keydown", close, true);
    return () => window.removeEventListener("keydown", close, true);
  }, [popoverOpen, setPopover]);
  /** From the rail's button and the `T` key beside the rail; from the stage's chip row, under that row. */
  function toggleTags(row?: HTMLElement): void {
    setPopover((was) => (was?.kind === "tags" ? null : railPopoverAt("tags", row)));
  }
  function toggleTracks(): void {
    setPopover((was) => (was?.kind === "tracks" ? null : railPopoverAt("tracks")));
  }
  /** How many of the frame's labels a model wrote — what the status tag says beside a pre-label. */
  const fromModel = [...snapshot.document.annotations.values()].filter(
    (annotation) => annotation.provenance === "model",
  ).length;
  // The scan editor holds every cuboid and polyline; without it they are listed read-only.
  const scanEditor = scan !== null;
  const scanLabels = useMemo(
    () => (isScan && !scanEditor ? labels3D(loaded) : []),
    [isScan, loaded, scanEditor],
  );


  /**
   * Whether this is an editor or a viewer — the one derivation the whole page
   * turns on.
   *
   * `annotate` is the wire's name for *the right to write labels here at all*,
   * and the kernel derives it from all three dimensions: the batch must be
   * `in_annotation`, the job must still be open (`OPEN_JOB_STATES`), **and**
   * the frame's progress must be one the labels can still move with
   * (`WRITABLE_PROGRESS`).
   * So one question answers "is this batch closed", "is this job finished" and
   * "is this frame settled" alike, and none of the three is re-derived here.
   *
   * What it replaces: nothing. There was no read-only mode. `batchState` reached
   * this component and was consumed **only** by the two auto-start effects, so on
   * a completed batch the canvas, the palette and the panel were fully live, every
   * save answered 409 rendered as a raw kernel code, and — because navigation
   * commits first — the user could not even move to the next frame without
   * undoing their own work. An afternoon's boxes, stranded in a tab.
   */
  const canAnnotate = declares(asset, ASSET_ACTION.annotate);
  const readOnly = !canAnnotate || acceptHold !== null;
  const viewingOnly = acceptHold ?? "Viewing only";
  const observeWithheld = readOnly
    ? viewingOnly
    : declares(asset, ASSET_ACTION.observe)
      ? null
      : (REFUSAL_PROSE[withheldCode(asset, ASSET_ACTION.observe) ?? ""] ?? "Adding to a track is not available on this frame.");

  // One asset can sit in several sequences, and each keeps its own tracks.
  const jobAssetIds = useMemo(() => assets.map((one) => one.id), [assets]);
  const occurrences = useAssetOccurrences(projectId, asset.id);
  const sequences = useMemo(() => sequencesOf(occurrences.data ?? []), [occurrences.data]);
  const prefetchOccurrences = usePrefetchAssetOccurrences(projectId);
  const previousAsset = assets[assetIndex - 1];
  const nextAsset = assets[assetIndex + 1];
  useEffect(() => {
    if (sequences.length === 0) return;
    prefetchOccurrences(
      [previousAsset, nextAsset].flatMap((one) => (one === undefined ? [] : [one.id])),
    );
  }, [sequences.length, previousAsset, nextAsset, prefetchOccurrences]);
  const sourceIds = useMemo(() => sequences.map((one) => one.sourceId), [sequences]);
  const trackReads = useSourcesTracks(sourceIds);
  const sourceNames = useSourceNames(sourceIds);
  const { refetch: refetchTracksOf } = trackReads;
  /**
   * The sequences to show, once every source's tracks read has answered or
   * failed. A source that failed is shown failed beside the ones that answered.
   */
  const trackSequences: readonly TrackSequence[] | undefined = useMemo(() => {
    if (trackReads.bySource.some((one) => one.tracks === undefined && one.error === null)) return undefined;
    const named = sequences.length > 1;
    return sequences.map((sequence, index) => {
      const read = trackReads.bySource[index];
      const name = named ? (sourceNames.names[index] ?? null) : null;
      return {
        ...sequence,
        name,
        heading: named ? (name ?? (sourceNames.error === null ? "Reading the name…" : "Name not read")) : null,
        tracks: read?.tracks ?? null,
        failure: read?.error == null ? null : { error: read.error, retry: () => refetchTracksOf(index) },
      };
    });
  }, [sequences, sourceNames.names, sourceNames.error, trackReads.bySource, refetchTracksOf]);
  /** Every track read so far, of whichever sources have answered. */
  const readTracks = useMemo(() => trackReads.bySource.flatMap((one) => one.tracks ?? []), [trackReads.bySource]);
  const { refetch: refetchOccurrences } = occurrences;
  const { refetchFailed: refetchNames } = sourceNames;
  /** Nothing to show yet: the occurrences cannot be read, or no source's tracks could. */
  const trackReadFailed =
    occurrences.data === undefined
      ? occurrences.error
      : trackSequences !== undefined && trackSequences.length > 0 && trackSequences.every((one) => one.tracks === null)
        ? (trackReads.bySource[0]?.error ?? null)
        : null;
  const retryTrackReads = useCallback(() => {
    void refetchOccurrences();
    trackReads.bySource.forEach((one, index) => {
      if (one.error !== null) refetchTracksOf(index);
    });
  }, [refetchOccurrences, refetchTracksOf, trackReads.bySource]);
  const regionFailure = occurrences.error ?? sourceNames.error;
  /** The job's frames for the track timeline: where each sits, and why it cannot be written, from its own declaration. */
  const timelineAssets = useMemo(
    () =>
      timelineAssetsOf(assets, (index) => {
        const one = assets[index]!;
        return declares(one, ASSET_ACTION.annotate)
          ? null
          : (REFUSAL_PROSE[withheldCode(one, ASSET_ACTION.annotate) ?? ""] ??
              `${PROGRESS_LABEL[one.progress ?? "unannotated"] ?? one.progress ?? "unannotated"}, not writable here`);
      }),
    [assets],
  );
  const followed = trackFocus === null ? undefined : readTracks.find((one) => one.id === trackFocus.trackId);
  const followedOccurrences = useSourceOccurrences(followed?.source_id ?? null);

  /**
   * The track keys: along the followed track, to its gaps, or to another track of
   * the frame's sequences. `false` where there is nowhere to go, so the key falls through.
   */
  function trackHostAction(name: string): boolean {
    if (name === PREV_TRACK || name === NEXT_TRACK) {
      const listed = (trackSequences ?? []).flatMap((one) => one.tracks ?? []);
      const to = adjacentTrack(listed, trackFocus?.trackId ?? null, name === NEXT_TRACK ? 1 : -1);
      if (to === null) return false;
      onTrackOutcome(null);
      onTrackFocus({ trackId: to.id, position: null, passed: 0 });
      if (popover?.kind !== "tracks") setPopover(railPopoverAt("tracks"));
      return true;
    }
    const kind = trackMoveOfAction(name);
    if (kind === undefined || followed === undefined) return false;
    const here = sequences.find((one) => one.sourceId === followed.source_id)?.here ?? [];
    const last = trackFocus?.trackId === followed.id ? trackFocus.position : null;
    const move = trackMove(kind, followed, followedOccurrences.data ?? [], trackAnchor(followed, here, last), new Set(jobAssetIds));
    const target = move.target;
    if (target === null) return false;
    openTrackStep(jobAssetIds.indexOf(target.assetId), () =>
      onTrackFocus({ trackId: followed.id, position: target.position, passed: move.skipped }),
    );
    return true;
  }
  const retryRegionReads = useCallback(() => {
    void refetchOccurrences();
    refetchNames();
  }, [refetchOccurrences, refetchNames]);
  const serverIdOf = useCallback(
    (localId: string): string | null => {
      const { server, minted } = frameSession.getSnapshot();
      const id = minted.get(localId) ?? localId;
      return server.some((one) => one.id === id) ? id : null;
    },
    [frameSession],
  );
  const scanDocument = scan?.snapshot.document ?? null;
  /** A row's track mark opens the tracks, on the track it names. */
  const openTracks = useCallback((): void => {
    setPopover((was) => (was?.kind === "tracks" ? was : railPopoverAt("tracks")));
  }, [setPopover]);
  const trackMarks = useMemo(() => {
    const marks = new Map<string, TrackMark>();
    if (trackSequences === undefined) return marks;
    for (const annotation of [...snapshot.document.annotations.values(), ...(scanDocument?.annotations.values() ?? [])]) {
      const on = observationOf(readTracks, frame.minted.get(annotation.id) ?? annotation.id);
      if (on === null) continue;
      marks.set(annotation.id, {
        label: `${sequenceTrackLabel(on.track, trackSequences)} at frame ${on.observation.position}`,
        onShow: () => {
          onTrackFocus({ trackId: on.track.id, position: on.observation.position, passed: 0 });
          onTrackArrival({ assetId: asset.id });
          openTracks();
        },
      });
    }
    return marks;
  }, [trackSequences, readTracks, snapshot.document, scanDocument, frame.minted, onTrackFocus, onTrackArrival, asset.id, openTracks]);
  /**
   * The class a track keeps each drawn object to. The tracks read of each
   * source the frame sits in are the fresher word on their own tracks — a
   * Remove from track here unlocks at once — and the frame's declaration
   * (`observed`) covers what they cannot: a source whose read is pending or has
   * failed, so neither ever unlocks an object.
   */
  const classLocks = useMemo(() => {
    const locks = new Map<string, ClassLock>();
    const declared = new Map(asset.observed.map((one) => [one.annotation_id, one]));
    for (const annotation of snapshot.document.annotations.values()) {
      const serverId = frame.minted.get(annotation.id) ?? annotation.id;
      const on = observationOf(readTracks, serverId);
      if (on !== null) {
        locks.set(annotation.id, {
          labelClass: on.track.label_class,
          track: trackSequences === undefined ? null : sequenceTrackLabel(on.track, trackSequences),
        });
        continue;
      }
      const one = declared.get(serverId);
      if (one === undefined || readTracks.some((track) => track.id === one.track_id)) continue;
      locks.set(annotation.id, { labelClass: one.label_class, track: null });
    }
    return locks;
  }, [asset.observed, readTracks, trackSequences, snapshot.document, frame.minted]);
  // Undo and redo are the other road to a class change: a step that would move a
  // locked object to any class but its lock, from the one it holds, is refused.
  // One guard per store, reading the locks through a ref; a change of locks asks
  // it again rather than installing another.
  const locksRef = useRef(classLocks);
  useEffect(() => {
    store.guardHistory((from, to) => {
      for (const [id, lock] of locksRef.current) {
        const after = to.annotations.get(id)?.label_class;
        if (after !== undefined && after !== lock.labelClass && after !== from.annotations.get(id)?.label_class) {
          return "would move an object off its track's class";
        }
      }
      return null;
    });
    return () => store.guardHistory(null);
  }, [store]);
  const lockKeyRef = useRef("");
  useEffect(() => {
    locksRef.current = classLocks;
    const key = [...classLocks].map(([id, lock]) => `${id}:${lock.labelClass}`).sort().join("|");
    if (key === lockKeyRef.current) return;
    lockKeyRef.current = key;
    store.recheckHistory();
  }, [store, classLocks]);
  const scanSelection = scan?.snapshot.selection ?? null;
  const trackSelectionCount = scanSelection?.size ?? snapshot.selection.size;
  const trackCandidate: TrackCandidate | null = useMemo(() => {
    if (scanSelection !== null) {
      if (scanSelection.size !== 1 || scanDocument === null) return null;
      const [id] = scanSelection;
      const one = id === undefined ? undefined : scanDocument.annotations.get(id);
      if (one === undefined) return null;
      return {
        localId: one.id,
        labelClass: one.label_class,
        geometry: one.geometry.type,
        untrackable: one.geometry.type === "cuboid_3d" ? null : SCAN_UNTRACKABLE_REASON,
      };
    }
    if (snapshot.selection.size !== 1) return null;
    const [id] = snapshot.selection;
    const one = id === undefined ? undefined : snapshot.document.annotations.get(id);
    return one === undefined || isTagAnnotation(one)
      ? null
      : { localId: one.id, labelClass: one.label_class, geometry: one.geometry.type, untrackable: null };
  }, [scanSelection, scanDocument, snapshot.selection, snapshot.document]);
  /**
   * The followed track's cuboid on this scan, at the position a step or a badge
   * landed on: selected once on arrival, so stepping along a track lands on the
   * same object. The arrival is spent by that selection, by a selection made
   * first, or by landing anywhere else; plain navigation makes none.
   */
  const scanStore = scan?.store ?? null;
  const followedCuboid = useMemo(
    () =>
      scanDocument === null || trackFocus === null || trackFocus.position === null
        ? null
        : observedLocalId(
            readTracks,
            { trackId: trackFocus.trackId, position: trackFocus.position, assetId: asset.id },
            (id) => scanDocument.annotations.has(id),
            frame.minted,
          ),
    [scanDocument, trackFocus, readTracks, asset.id, frame.minted],
  );
  const selectionKey = scanSelection === null ? "" : [...scanSelection].sort().join("|");
  const arrivalSeen = useRef<{ readonly arrival: TrackArrival; readonly selection: string } | null>(null);
  useEffect(() => {
    if (trackArrival === null) return;
    if (trackArrival.assetId !== asset.id || scanStore === null) {
      onTrackArrival(null);
      return;
    }
    if (arrivalSeen.current?.arrival !== trackArrival) {
      arrivalSeen.current = { arrival: trackArrival, selection: selectionKey };
    } else if (arrivalSeen.current.selection !== selectionKey) {
      onTrackArrival(null);
      return;
    }
    if (followedCuboid === null) return;
    onTrackArrival(null);
    scanStore.select(selectOnly(followedCuboid));
  }, [trackArrival, asset.id, scanStore, selectionKey, followedCuboid, onTrackArrival]);
  const detect =
    activeTarget.kind === "server" && !readOnly ? { blocker: detectBlocker, onDetect: detectAll } : undefined;
  const outline =
    activeTarget.kind === "server" && !readOnly && pipeline !== null
      ? {
          ...pipeline,
          active: outlineAsk !== null && outlineAsk.serial === session?.serial,
          onRun: detectAndOutline,
          onChooseOutliner: chooseOutliner,
        }
      : undefined;

  /**
   * The session, gated on the mode rather than torn down by an effect.
   *
   * A frame that becomes a viewer under somebody — `ui-capabilities`: *"read-only
   * is a transition, not only an entry state"* — must not keep a preview offering
   * a write that is now refused. Deriving it here rather than clearing the state
   * means the mode arrives in place, on the same render, with no `setState`
   * mirror of the rule to keep in step.
   */
  const suggesting = readOnly ? null : session;

  /**
   * The session as the **canvas** sees it — which is `null` while parked.
   *
   * `AnnotatorCanvas`'s prop is the instruction to divert every primary press
   * into a prompt point, and a parked session has nothing to prompt. The class
   * that parked it may still be drawable — a lane is a `polyline` — so a canvas
   * that swallowed those presses would have stopped being parked and started
   * being broken. The panel and the strip get the whole session, because being
   * parked is the thing they are there to say.
   */
  const diverting = suggesting !== null && !isParked(suggesting) ? suggesting : null;
  /** The candidate in focus: the one set on this answer, else its first. */
  const focusIndex = suggesting !== null && reviewFocus.answer === suggesting.suggestions ? reviewFocus.index : 0;
  const reviewing = queueShown(suggesting);

  /**
   * A gesture in flight on the canvas — a press, a box being dragged out, a
   * polygon's points still being placed — as the canvas reports it
   * (`onGestureChange`). The machine's own state, which nothing on the store
   * shows: an open polygon is not in the document until it closes.
   */
  const [gesturing, setGesturing] = useState(false);
  /**
   * Whether somebody is in the middle of changing the document: that gesture, a
   * drag the store is previewing, a suggestion on screen waiting to be accepted
   * or thrown away, or on a scan a draft or drag in its own editor. Autosave
   * waits for all of them to end, and a read is never taken in during any.
   */
  const busy =
    gesturing ||
    snapshot.preview !== null ||
    masks?.snapshotPreview === true ||
    poses?.snapshotPreview === true ||
    (suggesting !== null && hasPending(suggesting)) ||
    scan?.busy === true;

  /**
   * The documents an autosave was last sent for: the image one and, on a scan,
   * the scan one, since an edit to either is the work to keep.
   *
   * What keeps a refusal from becoming a loop: the timer is armed only for a
   * pair it has not already tried, so once one refused, nothing is sent again
   * until the person changes something — and the refusal on screen stays about
   * the work they just did. Explicit saves (`mod+s`, a navigation) do not read
   * it: a person asking again is asking again.
   */
  const autosavedFor = useRef<EditedDocuments | null>(null);
  const image = snapshot.document;
  const scanned = scan?.snapshot.document ?? null;
  const isCurrent = (edited: EditedDocuments | null): boolean =>
    edited !== null && edited.image === image && edited.scan === scanned && edited.masks === maskDocument && edited.poses === poseDocument;
  /**
   * The document whose wait ran out while somebody was mid-gesture. It is held,
   * not dropped: the save goes the moment the gesture ends, unless the gesture
   * changed the document — then the wait starts again for the new one. State
   * rather than a ref because it is also *said*: the save state carries
   * `data-autosave="held"` while it is true, which is the settled state a
   * browser test waits on instead of on a clock.
   */
  const [heldFor, setHeldFor] = useState<EditedDocuments | null>(null);
  const held = isCurrent(heldFor);
  const autosaveHeld = held && busy && dirty && !readOnly;
  useEffect(() => {
    if (readOnly || !dirty || save.isPending) return;
    const tried = autosavedFor.current;
    if (tried !== null && tried.image === image && tried.scan === scanned && tried.masks === maskDocument && tried.poses === poseDocument) return;
    const current: EditedDocuments = { image, scan: scanned, masks: maskDocument, poses: poseDocument };
    const send = (): void => {
      autosavedFor.current = current;
      // The refusal renders off `save.error`, as every save's does.
      commit().then(nothing, nothing);
    };
    if (held) {
      if (!busy) send();
      return;
    }
    // Every change to either document re-runs this and so restarts the wait —
    // which is the debounce: the save goes once the documents have been still.
    const timer = window.setTimeout(() => {
      if (busy) setHeldFor(current);
      else send();
    }, AUTOSAVE_MS);
    return () => window.clearTimeout(timer);
  }, [image, scanned, maskDocument, poseDocument, dirty, readOnly, save.isPending, busy, held, commit]);

  /**
   * Every read of the frame's annotations goes to the session, which takes it
   * in only when there is nothing it could take back (`FrameSession.receive`).
   */
  const quiet = !dirty && !save.isPending && !busy;
  useEffect(() => {
    frameSession.receive(loaded, quiet);
    quietRef.current = quiet;
  }, [frameSession, loaded, quiet]);
  useEffect(() => {
    frameSession.repin(schema);
  }, [frameSession, schema]);

  const noun = assetNoun(asset.modality, 1);
  const nouns = assetNoun(asset.modality, 2);
  const Noun = noun.charAt(0).toUpperCase() + noun.slice(1);
  const thisAsset = `This ${noun}`;

  /**
   * Why it is read-only, in the words a person can act on.
   *
   * Three different causes, and running them together is what would make this
   * banner useless: a **closed batch** is about the workflow and its remedy is a
   * correction batch; a **finished job** is about this sitting of work and has no
   * remedy at all, because nothing re-opens a job; a **settled frame** in an open
   * batch is about this one picture and its remedy is on this very toolbar.
   * `withheldBecause` answering null is how the first is told from the rest — it
   * speaks only for the states that close a batch.
   */
  const closedBecause = withheldBecause(batchState);
  /**
   * The middle cause, and it is copy rather than legality: whether the
   * frame is a viewer is `allowed_actions`' answer and is already decided above.
   * This only picks the sentence, the way `withheldBecause` picks one from the
   * batch's state.
   *
   * It names no route onward on purpose. `JOB_TRANSITIONS` has no way back from
   * `completed`, and the batch is still open, so there is no correction to offer
   * either — the honest sentence stops at the cause. When the batch does close,
   * `closedBecause` outranks this and brings `Correct this batch` with it.
   */
  const finishedBecause =
    jobState === "completed"
      ? `This job is finished, so its ${nouns} can no longer be edited.`
      : null;
  /**
   * The two causes that are about the *workflow* rather than about this picture,
   * held as one value because three places have to agree on them: the banner
   * renders for either, the skipped notice yields to either, and the sentence is
   * whichever spoke. Kept as one derivation so a fourth cause cannot be added to
   * two of the three.
   */
  const workflowBecause = closedBecause ?? finishedBecause;
  /** The tooltip a withheld control carries. Null when the batch is not the cause. */
  const withheld = closedBecause;
  /**
   * Whichever of the toolbar's own moves refused, if one did.
   *
   * The order is the order a person would have pressed them in, and it only
   * matters when two are somehow in error at once — which react-query makes
   * nearly impossible, since a fresh `mutate` clears the previous error before
   * the next answer arrives.
   */
  const actionRefusal: unknown =
    (setProgress.isError ? setProgress.error : null) ??
    (finishJob.isError ? finishJob.error : null);

  /** The status tag's one move, and it is there only while the wire offers it. */
  const confirmMove = REVIEW_ACTIONS.find(
    (candidate) => candidate.action === ASSET_ACTION.confirm && declares(asset, candidate.action),
  );

  /**
   * Whether this is the end of the job — the one predicate the right zone's
   * occupancy turns on.
   *
   * Not a wire declaration and it could not be: which frame of a job somebody is
   * looking at is this page's own state, and no resource has an opinion about it.
   * That is also why it cannot collide with one — the island's filled slot is
   * `Next` while a next frame exists and `Finish job` when none does, so the two
   * are exclusive by arithmetic rather than by a priority anybody has to
   * maintain. Every other control on the page is outline or ghost.
   */
  const lastFrame = assetIndex >= assetCount - 1;

  /**
   * Why **Finish job** cannot be pressed, when it is on screen and cannot be
   * (principle 9).
   *
   * The control renders only on the last frame now, and there it is the filled
   * slot — so it is the one control on the bar a person arrives at *expecting* to
   * press. Arriving at a greyed one with nothing attached was the shape of the
   * defect this replaces, one frame further along.
   *
   * Null on a job that is already `completed`: the label reads `Finished`, and a
   * tooltip repeating the word in the button is a tooltip nobody needs. Null too
   * once `complete` is declared, because then it is simply live.
   *
   * The sentence names the blocker **with its count**: `outstandingWork`
   * is `batchState.ts`'s spelling of "how many frames still block completion" —
   * `unannotated` plus `pre_labeled` plus `review_pending`, the same three
   * states whose settling is what makes the kernel declare `complete` — so the
   * number and the disable come from one progress read rather than a second
   * derivation here. The
   * count-less sentence survives only for the moments the counts query has not
   * answered yet (or disagrees with a declaration mid-invalidation).
   */
  const unresolved = counts === null ? 0 : outstandingWork(counts);
  const finishWithheld =
    jobState === "completed" || declares({ allowed_actions: jobActions }, JOB_ACTION.complete)
      ? null
      : (withheld ??
        (unresolved === 0
          ? `Every ${noun} has to be labelled, confirmed or excluded before this job can finish.`
          : unresolved === 1
            ? `1 ${noun} still needs a decision — label, confirm or exclude it to finish the job.`
            : `${unresolved} ${nouns} still need a decision — label, confirm or exclude them to finish the job.`));

  /**
   * A viewer has nothing to finish from, so the withheld control is natively
   * disabled there; the reason moves to a focusable wrapper so it is still read.
   */
  const finishReadOnly = readOnly && finishWithheld !== null && jobState !== "completed";

  /**
   * Whether the frame's own verbs render at all.
   *
   * **A job-level question, deliberately, and not `readOnly`.** Two invariants
   * meet here and only this reading keeps both. The island should not change
   * shape as a job is walked, so that the arrows stay under the cursor — which is
   * why `Skip` is disabled with its reason rather than absent on a frame that
   * cannot take it. And `Un-skip` is the one way back out of a skipped frame,
   * which is a *read-only* frame in an open batch.
   *
   * Gating on the mode would break both: the slot would empty and refill frame
   * by frame as somebody walked a mixed job, and a skipped frame would lose the
   * control its own notice promises. Gating on whether **the whole job is
   * closed** breaks neither — a closed batch and a finished job withhold every
   * move on every frame alike, so the cluster is uniformly narrower and nothing
   * jitters, and that is exactly the state where a greyed-out pair was repeating
   * the banner's sentence with no move behind it.
   */
  const frameVerbs = workflowBecause === null;

  const progressWord = PROGRESS_LABEL[asset.progress ?? "unannotated"] ?? asset.progress ?? "";
  /**
   * Why a frame in an open batch cannot be drawn on, when the batch is not the
   * reason.
   *
   * Three states are not in `WRITABLE_PROGRESS`, and each is a different
   * sentence because each has a different way out — the whole difference between
   * a refusal and a next step:
   *
   * - `skipped` returns null, because the notice below says it better and carries
   *   the Un-skip that reverses it;
   * - `review_pending` names the control sitting on this very toolbar, so a
   *   reviewer who wants to fix a box knows the frame has to go back first;
   * - `accepted` has no exit at all, which is why correcting accepted work needs
   *   a new batch rather than a progress move.
   */
  const settledBecause =
    asset.progress === "skipped"
      ? null
      : asset.progress === "review_pending"
        ? `${thisAsset} is waiting on a review — return it to the annotator to change its labels.`
        : asset.progress === "accepted"
          ? `${thisAsset} has been accepted, and accepted work is not edited in place — a correction batch is how it changes.`
          : `${thisAsset} is ${progressWord} — its labels are settled and cannot be changed here.`;

  // The tool the canvas will act with, resolved — never stored (`tool.ts`).
  const tool = toolFor(store.document, activeClass, activeTool);
  const heldDeclared =
    activeClass === null ? undefined : store.document.schema.classes.find((one) => one.name === activeClass);
  const heldClass =
    readOnly || activeClass === null ? null : { name: activeClass, color: classColor(heldDeclared, activeClass) };
  /*
    Box or polygon, for a class the schema declares both for — the same
    preference the strip's tools and the class row's shape chips write, and the
    one `suggestAt` reads through `suggestGeometriesFor`. A one-shape class is
    offered no choice; nothing here invents a shape the class does not admit.
  */
  const suggestDeclared =
    suggesting === null || suggesting.labelClass === null
      ? undefined
      : store.document.schema.classes.find((one) => one.name === suggesting.labelClass);
  const suggestKinds = suggestDeclared === undefined ? [] : allowedGeometriesFor(suggestDeclared);
  const suggestAsks = suggestDeclared === undefined ? [] : suggestGeometriesFor(suggestDeclared, activeTool);
  const suggestShape: SuggestShapeChoice | undefined =
    suggestKinds.length < 2
      ? undefined
      : {
          kinds: suggestKinds,
          value: suggestAsks.length === 1 ? (suggestAsks[0] ?? null) : null,
          onChoose: (kind) => onActivateTool(kind),
        };



  /**
   * The context bar's far end: what is done to the frame as a whole, then the
   * command log's two steps.
   *
   * **Confirm labels** came here from the status tag — the frame's pre-labels are
   * kept in one press, where the tool's options are, and only while the wire
   * declares `confirm`. It does not move off the frame: confirming is keeping what
   * is on screen, and the way on is the stepper.
   *
   * **Review job** on the last frame, where the walk through the job ends and the
   * frames still waiting on a decision are what is left (`r` opens it anywhere).
   *
   * Undo and redo keep the frame verbs' lifetime: withheld with the reason on a
   * settled frame inside an open job, absent once the whole job is closed. On a
   * scan they are the scan workspace's undo and redo, the ones its keys send.
   */
  const poseHistory = poses !== null && poses.bindings.length > 0 ? poses : null;
  const maskHistory = poseHistory === null && masks !== null && masks.bindings.length > 0 ? masks : null;
  const contextEnd = (
    <div className="ml-auto flex shrink-0 items-center gap-1 pl-2" data-testid="context-end" data-history={poseHistory !== null ? "poses" : maskHistory === null ? "shapes" : "masks"}>
      {confirmMove !== undefined && !readOnly && (
        <Tooltip>
          <TooltipTrigger asChild>
            <Button
              variant="outline"
              size="sm"
              className="h-7 gap-1.5"
              data-testid={confirmMove.testId}
              disabled={setProgress.isPending}
              onMouseDown={keepCanvasFocus}
              onClick={() => {
                if (confirmBlocked(store.document) !== null) {
                  setConfirmTriedUnder(review.policy);
                  return;
                }
                setConfirmTriedUnder(null);
                attempt(() => setProgress.mutate({ assetId: asset.id, progress: confirmMove.progress }));
              }}
            >
              <CheckCheck className="size-3.5" aria-hidden="true" />
              {confirmMove.label}
              {fromModel > 0 && <span className="tabular-nums text-muted-foreground">{fromModel}</span>}
            </Button>
          </TooltipTrigger>
          <TooltipContent side="bottom">{confirmMove.tooltip}</TooltipContent>
        </Tooltip>
      )}
      {lastFrame && (
        <Tooltip>
          <TooltipTrigger asChild>
            <Button
              variant={unresolved === 0 ? "default" : "outline"}
              size="sm"
              className="h-7 gap-1.5"
              data-testid="open-review"
              onMouseDown={keepCanvasFocus}
              onClick={() => attempt(() => setReviewOpen(true))}
            >
              Review job
              {unresolved > 0 && <span className="tabular-nums opacity-70">{unresolved}</span>}
            </Button>
          </TooltipTrigger>
          <TooltipContent side="bottom">
            The last {noun}: settle what is left and finish the job <Kbd>R</Kbd>
          </TooltipContent>
        </Tooltip>
      )}
      {frameVerbs && (
        <>
          {(confirmMove !== undefined && !readOnly) || lastFrame ? (
            <span aria-hidden="true" className="mx-1 h-4 w-px shrink-0 bg-border" />
          ) : null}
          {(
            [
              // While poses or masks have the keyboard the island steps their history, as the keys do;
              // an accepted propagation that is the last step comes first, as it does for the keys.
              acceptKeys === PENDING_BINDINGS
                ? { testId: "tool-undo", can: false, label: "", empty: propagationHistory.withheld ?? "", keys: `${modKey()}Z`, run: nothing, Icon: Undo2 }
                : acceptKeys === ACCEPT_UNDO_BINDINGS && propagationHistory.undoStep !== null
                ? { testId: "tool-undo", can: true, label: `Undo accept — ${acceptStepWords(propagationHistory.undoStep)}`, empty: "Nothing to undo", keys: `${modKey()}Z`, run: () => propagationHistory.undo("keys"), Icon: Undo2 }
                : poseHistory !== null
                ? { testId: "tool-undo", can: poseHistory.canUndo, label: poseHistory.undoLabel === null ? "Undo pose edit" : `Undo ${poseHistory.undoLabel}`, empty: "No pose edit to undo", keys: `${modKey()}Z`, run: poseHistory.undo, Icon: Undo2 }
                : maskHistory !== null
                ? { testId: "tool-undo", can: maskHistory.canUndo, label: maskHistory.undoLabel === null ? "Undo mask edit" : `Undo ${maskHistory.undoLabel}`, empty: "No mask edit to undo", keys: `${modKey()}Z`, run: maskHistory.undo, Icon: Undo2 }
                : { testId: "tool-undo", can: !readOnly && (scan === null ? snapshot.canUndo : scan.canUndo), label: scan === null || scan.undoLabel === null ? "Undo" : `Undo ${scan.undoLabel}`, empty: readOnly ? "Viewing only — nothing here can be undone" : scan === null && snapshot.undoRefusal !== null ? `Undo ${snapshot.undoRefusal}` : "Nothing to undo", keys: `${modKey()}Z`, run: () => (scan === null ? store.undo() : scan.undo()), Icon: Undo2 },
              acceptKeys === PENDING_BINDINGS
                ? { testId: "tool-redo", can: false, label: "", empty: propagationHistory.withheld ?? "", keys: `⇧${modKey()}Z`, run: nothing, Icon: Redo2 }
                : acceptKeys === ACCEPT_REDO_BINDINGS && propagationHistory.redoStep !== null
                ? { testId: "tool-redo", can: true, label: `Redo accept — ${acceptStepWords(propagationHistory.redoStep)}`, empty: "Nothing to redo", keys: `⇧${modKey()}Z`, run: () => propagationHistory.redo("keys"), Icon: Redo2 }
                : poseHistory !== null
                ? { testId: "tool-redo", can: poseHistory.canRedo, label: poseHistory.redoLabel === null ? "Redo pose edit" : `Redo ${poseHistory.redoLabel}`, empty: "No pose edit to redo", keys: `⇧${modKey()}Z`, run: poseHistory.redo, Icon: Redo2 }
                : maskHistory !== null
                ? { testId: "tool-redo", can: maskHistory.canRedo, label: maskHistory.redoLabel === null ? "Redo mask edit" : `Redo ${maskHistory.redoLabel}`, empty: "No mask edit to redo", keys: `⇧${modKey()}Z`, run: maskHistory.redo, Icon: Redo2 }
                : { testId: "tool-redo", can: !readOnly && (scan === null ? snapshot.canRedo : scan.canRedo), label: scan === null || scan.redoLabel === null ? "Redo" : `Redo ${scan.redoLabel}`, empty: readOnly ? "Viewing only — nothing here can be redone" : scan === null && snapshot.redoRefusal !== null ? `Redo ${snapshot.redoRefusal}` : "Nothing to redo", keys: `⇧${modKey()}Z`, run: () => (scan === null ? store.redo() : scan.redo()), Icon: Redo2 },
            ]
          ).map(({ testId, can, label, empty, keys, run, Icon }) => (
            <Tooltip key={testId}>
              <TooltipTrigger asChild>
                {/* `aria-disabled`, not `disabled`, so the reason stays readable on hover and focus. */}
                <Button
                  variant="ghost"
                  size="icon"
                  data-testid={testId}
                  aria-label={can ? label : empty}
                  aria-disabled={!can || undefined}
                  className={cn("size-8 rounded-md", !can && "cursor-not-allowed opacity-40")}
                  onMouseDown={keepCanvasFocus}
                  onClick={() => {
                    if (can) run();
                  }}
                >
                  <Icon className="size-4" />
                </Button>
              </TooltipTrigger>
              <TooltipContent side="bottom">
                {can ? (
                  <>
                    {label} <Kbd>{keys}</Kbd>
                  </>
                ) : (
                  empty
                )}
              </TooltipContent>
            </Tooltip>
          ))}
        </>
      )}
    </div>
  );

  /** The tracks of the sequences this frame sits in, for the tracks popover — null where it is in none. */
  const tracksBody: ReactNode =
    trackReadFailed !== null ? (
      <p className="px-2 text-xs text-destructive" role="alert" data-testid="track-read-failed">
        {refusalProse(trackReadFailed)}{" "}
        <button type="button" className="underline underline-offset-2" onClick={retryTrackReads}>
          Try again
        </button>
      </p>
    ) : trackSequences === undefined || trackSequences.length === 0 ? null : (
      <PropagationHistoryContext.Provider value={propagationHistory}>
      <TrackRegion
        jobId={jobId}
        batchId={batchId}
        projectId={projectId}
        assetId={asset.id}
        sequences={trackSequences}
        jobAssetIds={jobAssetIds}
        timelineAssets={timelineAssets}
        schemaVersion={schemaVersion}
        run={trackRun}
        onRun={onTrackRun}
        withheld={readOnly ? viewingOnly : null}
        propagationWithheld={propagationWithheld}
        observeWithheld={observeWithheld}
        selectionCount={trackSelectionCount}
        candidate={trackCandidate}
        serverIdOf={serverIdOf}
        saveThen={attempt}
        openAsset={openTrackStep}
        focus={trackFocus}
        onFocus={onTrackFocus}
        colorOf={(labelClass) => classColor(classNamed(store.document, labelClass), labelClass)}
        outcome={trackOutcome}
        onOutcome={onTrackOutcome}
        readFailure={regionFailure === null ? null : { error: regionFailure, retry: retryRegionReads }}
      />
      </PropagationHistoryContext.Provider>
    );

  return (
    // `data-asset` names the frame on screen, the way a rendered shape carries
    // `data-annotation-id`. The asset travels as a *query parameter* and the
    // navigator moves `assetIndex` in component state without rewriting it, so
    // the URL names where the page was entered rather than where it is — and a
    // harness reading the URL addresses the wrong frame while every assertion it
    // makes still passes.
    //
    // **Three fixed zones under one bar.** The bar says where you are and where
    // the work stands — the job's progress, the save state, the frame's review
    // move; the tools run down a rail on the left; the picture takes the middle,
    // and the moves made on every frame float over it in one island under the
    // hand; the right column is the panel — what can be drawn and what is drawn.
    <div
      className={cn(
        "relative grid h-screen grid-cols-[3rem_minmax(0,1fr)_16rem] grid-rows-[3rem_minmax(0,1fr)] bg-background",
      )}
      data-testid="annotation-page"
      data-asset={asset.id}
    >
      <header className="@container col-span-full flex min-w-0 items-center border-b border-border bg-card">
        {/* The back arrow heads the tool rail's column, so the rail reads as one strip. */}
        <div className="flex w-12 shrink-0 items-center justify-center self-stretch border-r border-border">
          {/*
            Principle 10: no exit may lose work. Both routes out of the editor go
            through `attempt`, which is the same save-first path `go()` gives the
            navigator — a refused save keeps you here with the refusal on screen
            rather than silently discarding an afternoon of boxes.

            No confirmation dialog, deliberately: asking "you have unsaved
            changes, continue?" on every exit trains a person to click through
            it, and the answer is always "save them" — so it saves them.
          */}
          <Button
            variant="ghost"
            size="icon"
            className="shrink-0"
            aria-label="Back to the batch"
            data-testid="back"
            onClick={() => attempt(onOpenGallery)}
            disabled={onOpenGallery === undefined}
          >
            <ArrowLeft className="size-4" />
          </Button>
        </div>

        {/* --- where you are ------------------------------------------- */}
        <nav aria-label="Breadcrumb" className="flex min-w-0 flex-1 items-center gap-1.5 overflow-hidden px-3 text-sm">
          <span className="truncate text-muted-foreground" data-testid="batch-name">
            {batchName}
          </span>
          <ChevronRight className="size-3.5 shrink-0 text-muted-foreground/60" aria-hidden="true" />
          <span className="shrink-0 font-medium tabular-nums" aria-current="page">
            {`Job · ${assetCount} ${assetNoun(asset.modality, assetCount)}`}
          </span>
        </nav>

        {/* --- where the work stands ----------------------------------- */}
        {/* The save state before the progress, so the room it keeps while it has
            nothing to say sits inside the bar rather than between two controls. */}
        <div className="flex shrink-0 items-center gap-2 pr-3">
          {/* Absent until this visit has something to say: `Saved` claims a save,
              and a frame only looked at has had none. `Workspace` is keyed by the
              asset, so a save's success never carries to another frame. */}
          <SaveStatus
            state={save.isPending ? "saving" : !dirty ? "saved" : save.isError ? "failed" : "edited"}
            held={autosaveHeld}
            quiet={!(dirty || save.isPending || save.isSuccess || save.isError)}
          />
          {/* The one place the job's progress is shown. */}
          <JobProgress counts={counts} modality={asset.modality} />
        </div>
      </header>

      {/*
        The tool rail. A viewer gets the hand, the objects' visibility and the
        shortcut sheet and nothing else: those are about looking, not drawing,
        and the drawing half is hidden rather than disabled, with the banner
        carrying that reason once. `toolFor` is read here rather than held: the
        tool is *resolved* from the active class and the preference beside it
        (`core/interaction/tool.ts`). Adding a class is the panel's — its class
        region's `+` — and not the rail's: the rail picks how to draw.
      */}
      {/* A scan's rail: the same column, with the scan's tools in its runs. */}
      {isScan && (
        <nav aria-label="Tools" className="row-start-2 min-h-0 overflow-y-auto border-r border-border bg-card">
          {scan !== null && (
            <ScanToolPalette
              scan={scan}
              readOnly={readOnly}
              onToggleHelp={() => setHelpOpen((open) => !open)}
              visibility={{
                allHidden: allObjectsHidden,
                empty: hideable.length === 0,
                onToggle: () => setHiddenIds(allObjectsHidden ? new Set() : new Set(hideable)),
              }}
              {...(hasTagClasses ? { tags: { open: popover?.kind === "tags", onToggle: () => toggleTags() } } : {})}
              {...(tracksBody === null ? {} : { tracks: { open: popover?.kind === "tracks", onToggle: toggleTracks } })}
            />
          )}
        </nav>
      )}
      {!isScan && (
      <nav aria-label="Tools" className="row-start-2 min-h-0 overflow-y-auto border-r border-border bg-card">
        <ToolPalette
          layout="rail"
          readOnly={readOnly}
          hand={{ active: handTool, onToggle: () => setHandTool((on) => !on) }}
          drawOver={{ active: drawOver, onToggle: () => setDrawOver((on) => !on) }}
          visibility={{
            allHidden: allObjectsHidden,
            empty: hideable.length === 0,
            onToggle: () => setHiddenIds(allObjectsHidden ? new Set() : new Set(hideable)),
          }}
          schema={store.document.schema}
          tool={toolFor(store.document, activeClass, activeTool)}
          activeClass={activeClass}
          onActivateClass={activateClass}
          onActivateTool={onActivateTool}
          onToggleHelp={() => setHelpOpen((open) => !open)}
          {...(hasTagClasses ? { tags: { open: popover?.kind === "tags", onToggle: () => toggleTags() } } : {})}
          {...(tracksBody === null ? {} : { tracks: { open: popover?.kind === "tracks", onToggle: toggleTracks } })}
          // The strip hides it on a schema no class of which could
          // hold the answer; this page offers it because it has an API
          // behind it, which the showcase does not.
          //
          // `unavailable` is the parked reading: the schema can
          // suggest, so the button is present, but the class the workspace is
          // sitting on cannot hold one — which is a fact to state rather than
          // a control that quietly stops working. Lit *and* dimmed, because
          // both halves are true: the tool is still armed, and it cannot act.
          suggest={{
            active: suggesting !== null,
            onToggle: toggleSuggest,
            unavailable:
              suggesting !== null && isParked(suggesting)
                ? `Suggest is on, but “${activeClass ?? ""}” cannot hold a suggested shape`
                : null,
          }}
        />
      </nav>
      )}

      <main className="row-start-2 flex min-h-0 min-w-0 flex-col">
        {!isScan && (
        <ToolOptions
          tool={tool}
          hand={handTool}
          suggesting={suggesting !== null}
          heldClass={heldClass}
          end={contextEnd}
          mask={(classSlot) =>
            suggesting !== null
              ? null
              : masks !== null && masks.brushing
                ? <MaskOptions masks={masks} classSlot={classSlot} />
                : poses !== null && poses.placingTool
                  ? <PoseOptions poses={poses} classSlot={classSlot} />
                  : null
          }
          suggest={(classSlot) =>
            suggesting === null ? null : (
              /*
                The suggest tool's own voice, in the tool's own bar.

                Rendered for the whole session rather than only for its refusals:
                the asking state, the found-nothing state and the accept
                affordance are the same question answered differently, and
                scattering them would leave a person assembling one answer from
                three places. The notice column keeps the messages that are not
                this tool's.
              */
              <SuggestBar
                session={suggesting}
                onReturnFocus={returnFocus}
                // The class the workspace is on, which the session's own only stops
                // matching while parked — the one reading that has to name it.
                heldClass={activeClass}
                blocker={blocker}
                browserTargets={browserRuntime === null ? undefined : answerableBrowserTargets}
                browserAcquisitions={browserRuntime?.listAcquisitions?.()}
                {...(browserCatalog === undefined
                  ? {}
                  : {
                      browserModels,
                      onAcquireBrowserModel: (id: string) => browserCatalog.acquire(id),
                      onRemoveBrowserModel: (id: string) => browserCatalog.remove(id),
                    })}
                activeTarget={activeTarget}
                onChooseTarget={chooseTarget}
                onAcquired={() => setBrowserTargetsRefreshKey((key) => key + 1)}
                refusal={suggesting.refusal}
                candidates={candidates}
                connectionId={connection?.id ?? null}
                onChooseConnection={chooseConnection}
                // Detect all's own pick, in the same list — only where Detect all is offered at all.
                {...(detect === undefined
                  ? {}
                  : { detectors: listing.detect, detectorId: detectConnection?.id ?? null, onChooseDetector: chooseDetector })}
                unavailableModels={listing.unavailable}
                {...(catalog === undefined ? {} : { catalog })}
                onModelsOpen={() => setCatalogWanted(true)}
                {...(heldClass === null ? {} : { classColor: heldClass.color })}
                onDiscard={discardSuggestion}
                onTolerance={applyTolerance}
                {...(detect === undefined ? {} : { detect })}
                {...(outline === undefined ? {} : { outline })}
                onToggleSuggestion={toggleSuggestion}
                // Off the same clock the canvas reads, so the bar and the canvas are
                // one report of one wait. The phrase follows the session's status
                // directly; only the cold-start sentence needs a threshold.
                pendingEscalated={pending.escalated}
                {...(suggestShape === undefined ? {} : { shape: suggestShape })}
                {...(classSlot === null ? {} : { classSlot })}
                {...(onConfigureInference === undefined
                  ? {}
                  : { onConfigure: onConfigureInference })}
              />
            )
          }
        />
        )}
        {/* A scan's bar: the tool in hand, its class and what the next press does, and the same far end. */}
        {isScan && (
          <div
            className="@container flex h-12 shrink-0 items-center gap-3 overflow-x-auto border-b border-border bg-card px-3 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
            role="toolbar"
            aria-label="Tool"
            data-testid="tool-options"
          >
            {scan !== null && <ScanToolOptions scan={scan} preset={scanDisplay.preset} />}
            {contextEnd}
          </div>
        )}

        {/*
          Read-only, said out loud (F2). The `ui-capabilities` rule is that
          read-only is a *mode*, not an accident: "open it and let the saves
          fail" is what shipped, and what it looked like from the other side was
          a working editor that lost your work.

          Not rendered for a skipped frame **in an open batch** — the notice
          below is the same fact with the remedy attached. In a closed batch the
          yield runs the other way: the notice's Un-skip is a move the wire
          withholds there, so this banner — and the correction route it carries —
          is the one surface that can still say something actionable.
        */}
        {canAnnotate && acceptHold !== null && (
          <p
            role="status"
            className="flex shrink-0 items-center gap-2 border-b border-border bg-muted px-3 py-1.5 text-xs text-muted-foreground"
            data-testid="accept-hold-banner"
          >
            <Loader2 className="size-3.5 shrink-0 animate-spin motion-reduce:animate-none" aria-hidden="true" />
            {acceptHold}
          </p>
        )}
        {!canAnnotate && (!skipped || workflowBecause !== null) && (
          <p
            className="flex shrink-0 items-center gap-2 border-b border-border bg-muted px-3 py-1.5 text-xs text-muted-foreground"
            data-testid="readonly-banner"
          >
            <Eye className="size-3.5 shrink-0" aria-hidden="true" />
            <span className="font-medium">Viewing only.</span>
            {workflowBecause ?? settledBecause}
            {/* Looking never starts a batch: this is the one control on the page
                that sends the batch start, and only while the batch declares it. */}
            {mayStartBatch && (
              <Button
                variant="outline"
                size="xs"
                className="ml-auto"
                data-testid="banner-start-batch"
                disabled={startBatch.isPending}
                onClick={startAnnotating}
              >
                {startBatch.isPending ? "Starting…" : "Start annotating"}
              </Button>
            )}
            {/*
              The sentence names a correction batch, and now it can reach one — the
              last link in the forward-only story. The sentence was written
              pointing at something that did not exist yet, on the grounds that
              naming the route onward beats a friendlier lie.
              This is what it was waiting for.

              It goes to the **batch's panel** rather than opening a dialog here, and
              that is a product call rather than a shortcut: creating a batch is a
              curation act, curation lives in that panel, and a second place
              batches are made is a second place the rules can drift. The annotator
              says which way is forward and hands the person to the screen that
              owns it, with the batch already in view.

              Only for a batch the wire says can be corrected, so it is absent on a
              frame that is merely settled inside an open batch — there the remedy
              is on this toolbar and the banner already names the control.
            */}
            {onOpenGallery !== undefined &&
              declares({ allowed_actions: batchActions }, BATCH_ACTION.createCorrection) && (
                <Button
                  variant="link"
                  className="h-auto p-0 text-xs"
                  data-testid="banner-create-correction"
                  onClick={onOpenGallery}
                >
                  Correct this batch
                  <ArrowUpRight className="size-3.5" strokeWidth={1.75} aria-hidden="true" />
                </Button>
              )}
          </p>
        )}

        {/* Only while the batch is open: "Un-skip it" is this notice's whole
            remedy, and in a closed batch the wire withholds that move — the
            read-only banner above speaks for that frame instead. */}
        {skipped && workflowBecause === null && (
          <p
            className="flex shrink-0 items-center gap-2 border-b border-destructive/30 bg-destructive/5 px-3 py-1.5 text-xs text-destructive"
            data-testid="skipped-notice"
          >
            <SkipForward className="size-3.5 shrink-0" aria-hidden="true" />
            <span className="min-w-0 flex-1">
              {thisAsset} is excluded, so it will not reach the dataset and its annotations will not
              count towards the job.
            </span>
            {declares(asset, ASSET_ACTION.restore) && (
              <Button
                variant="outline"
                size="xs"
                className="shrink-0"
                data-testid="unskip"
                disabled={setProgress.isPending}
                onClick={unskip}
              >
                <Undo2 className="size-3.5" aria-hidden="true" />
                Include again
              </Button>
            )}
          </p>
        )}

        {/* A size container, so the stage's own chrome can make room for itself
            on a narrow picture rather than on a narrow window. */}
        <div
          ref={setStage}
          className="@container relative min-h-0 flex-1 overflow-hidden bg-stage"
          data-testid="canvas-stage"
        >
          {isScan ? (
            <PointCloudStage
              projectId={projectId}
              asset={asset}
              loaded={loaded}
              schema={store.document.schema}
              scan={scan}
              controlsSlot={scanControls}
              display={scanDisplay}
              hiddenIds={hiddenIds}
              onReturnFocus={returnFocus}
              onSave={() => {
                if (!readOnly) attempt();
              }}
              onToggleHelp={() => setHelpOpen((open) => !open)}
              onToggleInfo={() => setInfoOpen((open) => !open)}
              onReviewNext={goToReview}
              viewRef={scanViewRef}
            />
          ) : (
            <AssetImage projectId={projectId} assetId={asset.id}>
              {(src) => (
                <AnnotatorCanvas
                  store={store}
                  imageSrc={src}
                  // The engine's own guarantee, not a suggestion from up here: a
                  // greyed-out toolbar does not stop a drag from drawing a box.
                  readOnly={readOnly}
                  snapping={snapping}
                  activeClass={readOnly ? null : activeClass}
                  activeTool={activeTool}
                  onActivateClass={activateClass}
                  onViewChange={setView}
                  hiddenIds={hiddenIds}
                  overlay3d={overlay3d.labels}
                  depth={depth.layer}
                  onHoverChange={depth.onHoverChange}
                  viewRef={viewRef}
                  // The frame dock stands on the stage's bottom edge; a fit ends above it.
                  fitReserveBottom={DOCK_RESERVE_PX}
                  // One per job, from `JobScreen` — the canvas would otherwise make
                  // its own and lose it on every navigation.
                  clipboard={clipboard}
                  onHostAction={hostAction}
                  admitTag={admitTag}
                  masks={masks?.canvas ?? null}
                  poses={poses?.canvas ?? null}
                  {...(maskBindings === undefined ? {} : { bindings: maskBindings })}
                  onImageReady={(image) => {
                    /*
                      The **descriptor's** frame, never the decoded image's
                      `naturalWidth`/`naturalHeight` — the same rule
                      `AnnotatorCanvas` lays the picture out under, one layer on.

                      Everything this source meets is already in the descriptor's
                      pixels: the click points `suggestAt` sends, the geometry
                      `shapesFromMask` hands back, and the annotations already on
                      the frame. A decode that disagrees — EXIF orientation
                      swapping the axes, a preview served in place of the
                      original — would have the executor bound-check clicks and
                      extract pixels against a second, private frame, and produce
                      suggestions that are individually plausible and uniformly
                      wrong. `readRgb` scales the decode into the frame asked for,
                      so naming the descriptor here is also what makes a
                      disagreeing decode harmless rather than silent.
                    */
                    const { width, height } = store.document.asset;
                    const source: BrowserSuggestionAssetSource = {
                      assetId: asset.id,
                      width,
                      height,
                      readRgb: () => image.readRgb(width, height),
                    };
                    browserRuntime?.setActiveAsset?.(source);
                  }}
                  // A right-click on a shape: select it, then open its menu at
                  // the pointer. Selecting is what makes the menu's subject the
                  // selected object — a menu about a shape nobody had selected
                  // would be a third rule about what "the selected object" means.
                  //
                  // Handed over in read-only too, deliberately: Copy and Hide
                  // still apply there, and `CanvasShapeMenu` leaves out the writes
                  // itself, so a guard here would be a second copy of that rule.
                  onAnnotationMenu={(annotationId, at) => {
                    store.select(selectOnly(annotationId));
                    setReclassing(null);
                    setShapeMenu({ annotationId, clientX: at.clientX, clientY: at.clientY });
                  }}
                  // The suggest mode. Its presence diverts every primary
                  // press away from the interaction machine, which is what stops a
                  // click meant for the model from drawing a box instead — so it is
                  // `diverting`, which drops a parked session, and not the
                  // whole of `suggesting`.
                  panTool={handTool}
                  drawOver={drawOver}
                  onEnterSelect={() => {
                    activateClass(null);
                    discardSuggestion();
                  }}
                  preciseDeviceSeen={preciseDeviceSeen}
                  onPreciseDevice={noteTrackpadSeen}
                  suggestion={diverting}
                  onSuggestPoint={suggestAt}
                  // A click on a candidate lets it go or takes it back, and the
                  // review bar follows it there.
                  onToggleSuggestion={(index) => {
                    toggleSuggestion(index);
                    focusCandidate(index);
                  }}
                  focusedSuggestion={reviewing ? focusIndex : null}
                  proposals={proposalReview.state}
                  onToggleProposal={proposalReview.toggle}
                  // Autosave waits for a gesture to end — see `busy`.
                  onGestureChange={setGesturing}
                  // The halo and the busy cursor. Keyed to `diverting` for the same
                  // reason the session is: a parked tool has nothing in flight, so a
                  // halo over one would be reporting a wait nobody started.
                />
              )}
            </AssetImage>
          )}

          {/*
            The canvas's toolbars — siblings of the canvas for `ToolPalette`'s
            reason, since the stage is `relative` and the annotator ships no
            chrome: the selected object's bar, and a proposal's review and queue
            bars, which hold the decisions the suggest bar no longer repeats.
          */}
          {!isScan && (
            <CanvasObjectBar
              store={store}
              view={view}
              readOnly={readOnly}
              openFor={reclassing}
              onOpenChange={setReclassing}
              classLocks={classLocks}
              hiddenIds={hiddenIds}
              onToggleHidden={(id) =>
                setHiddenIds((hidden) => {
                  const next = new Set(hidden);
                  if (next.has(id)) next.delete(id);
                  else next.add(id);
                  return next;
                })
              }
              onEditAttributes={(annotation) => attributesHandle.current?.edit(annotation.id)}
              gesturing={gesturing}
              queue={reviewing}
              onReturnFocus={returnFocus}
            />
          )}
          {/* The wait, on the picture: a sweep over what the model is reading, and the words beside it. */}
          {!isScan && (
            <CanvasSuggestionWait
              session={diverting}
              view={view}
              asset={store.document.asset}
              color={classColor(detectClass, diverting?.labelClass ?? "")}
              escalated={pending.escalated}
              store={store}
              hiddenIds={hiddenIds}
              readOnly={readOnly}
            />
          )}
          {!isScan && (
            <CanvasSuggestionBars
              session={diverting}
              view={view}
              focus={focusIndex}
              onFocus={focusCandidate}
              onAccept={acceptSuggestion}
              onDiscard={discardSuggestion}
              onToggle={toggleSuggestion}
            />
          )}
          {!isScan && (
            <CanvasShapeMenu
              store={store}
              request={shapeMenu}
              onClose={() => setShapeMenu(null)}
              readOnly={readOnly}
              clipboard={clipboard}
              onHide={(id) => setHiddenIds((hidden) => new Set(hidden).add(id))}
              onReturnFocus={returnFocus}
              classLocks={classLocks}
            />
          )}


          {/* Top-left, what this frame is and what the canvas expects next, then a
              scan's own status row. The column itself takes no pointer; the tag's
              one button does. */}
          <div
            className={cn(
              "pointer-events-none absolute inset-x-3 top-3 z-10 flex flex-col gap-2",
              // A scan's camera band takes the stage's top row, and its close-ups the right column.
              isScan && scanDisplay.cameras && "top-13",
              isScan && scanDisplay.closeUps && "right-[16.25rem]",
            )}
          >
            <div className="flex max-w-full flex-col items-start gap-2 self-start">
              <FrameTags store={store} open={popover?.kind === "tags"} hidden={infoOpen} onPress={toggleTags} />
              <FrameInfo
                projectId={projectId}
                asset={asset}
                position={assetIndex + 1}
                count={assetCount}
                Noun={Noun}
                labels={(scan?.snapshot.document ?? snapshot.document).annotations.size}
                fromModel={fromModel}
                pinned={schemaVersion}
                open={infoOpen}
                onOpenChange={setInfoOpen}
              />
            </div>
          </div>

          {!isScan && <DepthLegend display={depth} />}

          <EditorNotices>
            {masks !== null && <MaskStrokeRefusal masks={masks} />}
            {poses !== null && <PoseEditRefusal poses={poses} />}
            {openingRefusal !== null && openingRefusal !== undefined && (
              <EditorNotice
                testId="opening-refusal"
                tone="warn"
                icon={<TriangleAlert className="size-4" />}
                title={asApiError(openingRefusal).code}
              >
                {refusalProse(openingRefusal)}
              </EditorNotice>
            )}

            {/*
              Why the save did not happen. It left the top bar's `● annotated ·
              Saved` microtext with the rest of the refusals — that readout says
              *where the work is*, and after a failed save the honest answer there
              is `unsaved`, which is what it now shows. The reason is a sentence
              and a sentence needs room; a destructive badge in a 44px row had
              neither.
            */}
            {save.isError && (
              <EditorNotice
                testId="save-refusal"
                tone="warn"
                icon={<TriangleAlert className="size-4" />}
                title={asApiError(save.error).code}
              >
                <p className="font-medium text-foreground">{thisAsset} could not be saved</p>
                <p className="text-muted-foreground">{refusalProse(save.error)}</p>
                <p className="text-muted-foreground">
                  Your work is still here — nothing has been discarded.
                </p>
              </EditorNotice>
            )}

            {/*
              The refusals that had nowhere to go (audit F3 and F4).

              `setProgress.isError` and `finishJob.isError` were read **nowhere in
              this file**: pressing Skip, Un-skip, Accept or Finish job against a
              refusal did nothing at all and said nothing about it — the button
              came back enabled, the badge did not move, and the page looked like
              it had ignored the click. Three of those four are one-press actions
              with no other feedback surface, which is what made this the quietest
              failure in the product.

              One notice rather than four, because they are mutually exclusive in
              practice: each is a single press, and react-query clears the error
              on the next attempt.
            */}
            {trackRun.propagation.historyNotice !== null && (
              <EditorNotice
                testId="accept-history-notice"
                tone={trackRun.propagation.historyNotice.tone === "error" ? "warn" : "calm"}
                icon={trackRun.propagation.historyNotice.tone === "error" ? <TriangleAlert className="size-4" /> : <Undo2 className="size-4" />}
              >
                {trackRun.propagation.historyNotice.text}
              </EditorNotice>
            )}

            {actionRefusal !== null && (
              <EditorNotice
                testId="action-refusal"
                tone="warn"
                icon={<TriangleAlert className="size-4" />}
                title={asApiError(actionRefusal).code}
              >
                {refusalProse(actionRefusal)}
              </EditorNotice>
            )}

            {overlay3dNotice !== null && (
              <EditorNotice
                testId="overlay-3d-withheld"
                tone="calm"
                icon={<Box className="size-4" />}
                {...(overlay3dNotice.kind === "refused"
                  ? { title: asApiError(overlay3dNotice.error).code }
                  : {})}
              >
                <p className="font-medium text-foreground">3D labels are not drawn on this image</p>
                <p className="text-muted-foreground">
                  {overlay3dNotice.kind === "refused"
                    ? refusalProse(overlay3dNotice.error)
                    : withheldProse(overlay3dNotice.withheld)}
                </p>
              </EditorNotice>
            )}

            {reviewNone !== null && (
              <EditorNotice testId="review-nav-none" tone="calm" icon={<ListChecks className="size-4" />}>
                {reviewNone}
              </EditorNotice>
            )}

            {confirmRefusal !== null && !readOnly && (
              <EditorNotice testId="confirm-policy-refusal" tone="calm" icon={<ListChecks className="size-4" />}>
                {confirmRefusal}. Nothing is removed for you.
              </EditorNotice>
            )}

            {tagRefusal !== null && !readOnly && (
              <EditorNotice testId="tag-hotkey-refusal" tone="calm" icon={<ListChecks className="size-4" />}>
                {tagRefusal} — single-label review keeps one label per image, and nothing is removed for you.
              </EditorNotice>
            )}
          </EditorNotices>

          {/*
            The frame dock, bottom centre: the stepper, the job's frames and the
            zoom in one pill on the picture they are about (`FrameDock.tsx`). The
            canvas fits the picture above the band it stands in. A scan's view
            zooms itself (`PointCloudStage`), so its pill carries no zoom.
          */}
          <FrameDock
            projectId={projectId}
            assets={assets}
            index={assetIndex}
            Noun={Noun}
            noun={noun}
            nouns={nouns}
            onStep={go}
            onGoTo={goTo}
            framesOpen={galleryOpen}
            onFramesOpenChange={setGalleryOpen}
            onReturnFocus={returnFocus}
            onReview={() => setReviewOpen(true)}
            review={{
              filter: review.filter,
              onFilter: review.onFilter,
              threshold: review.threshold,
              onThreshold: review.onThreshold,
              preLabelRan: review.preLabelRan,
              classNames: store.document.schema.classes.map((one) => one.name),
              onNext: goToReview,
            }}
            zoom={
              isScan
                ? null
                : {
                    zoom: view?.zoom ?? null,
                    atFloor: view !== null && atZoomFloor(view.zoom),
                    atCeiling: view !== null && atZoomCeiling(view.zoom),
                    floorReason: `Minimum zoom — ${Math.round(MIN_ZOOM * 100)}% of the asset`,
                    ceilingReason: `Maximum zoom — ${MAX_ZOOM}× image pixels`,
                    onZoomIn: () => viewRef.current?.zoomBy(ZOOM_STEP),
                    onZoomOut: () => viewRef.current?.zoomBy(1 / ZOOM_STEP),
                    onFit: () => viewRef.current?.fit(),
                    fullscreenTarget: stage,
                  }
            }
            // A scan zooms its own camera: its zoom and display menu are the stage's, put here.
            {...(isScan ? { extra: <span ref={setScanControls} data-testid="stage-controls-slot" className="flex items-center" /> } : {})}
            {...(depthOffered ? { extra: <DepthMenu display={depth} onReturnFocus={returnFocus} /> } : {})}
            // Centred on the scan's view, clear of the close-ups' column.
            {...(isScan && scanDisplay.closeUps ? { className: "left-[calc((100%-15.5rem)/2)]" } : {})}
          />
        </div>
      </main>

      {/*
        The panel, full height, right of the picture: what can be drawn and what
        is drawn — and nothing else, at 256px, so the picture keeps the width.
        Which frame and the way to the others are the frame dock's, on the
        picture; the tools are the rail's, the tags and tracks open from it,
        settling a frame is the review's.
      */}
      <aside className="row-start-2 flex min-h-0 w-64 flex-col border-l border-border bg-card" aria-label={Noun}>
        {/*
          The panel arms the drawing class; `activeClass` is still the page's, so
          the canvas, the tool rail, a digit and this list all land on the one
          `activateClass`. In the read-only mode it renders no classes region —
          the banner is the one surface that says why the frame is a viewer.
        */}
        <AnnotatorPanel
          layout="flush"
          tagsInPanel={false}
          onReturnFocus={returnFocus}
          store={store}
          readOnly={readOnly}
          labels3D={scanLabels}
          scan={
            scan === null
              ? null
              : {
                  store: scan.store,
                  onRemove: scan.editBlocked === null ? (id: string) => scan.remove([id]) : null,
                  classes: scan.editBlocked === null ? { schema: scanSchemaOf(scan.store.document.schema), active: scan.drawClass, onArm: scan.armClass } : null,
                }
          }
          hiddenIds={hiddenIds}
          onHiddenChange={setHiddenIds}
          activeClass={activeClass}
          onActivateClass={activateClass}
          classFilterRef={classFilterRef}
          // The name comes from whoever asked: the no-match row hands over what
          // was typed (the WS4 prefill), and the header's `+` hands over "" —
          // it means *I want a class*, not a particular one.
          onAddClass={(name) => {
            setNewClassName(name);
            setAddingClass(true);
          }}
          trackMarks={trackMarks}
          classLocks={classLocks}
          savedRecords={savedRecords}
          attributesHandle={attributesHandle}
          snapping={{ on: snapping, onChange: setSnapping }}
          {...(readOnly || isScan ? {} : { proposals: <ProposalReviewSection review={proposalReview} /> })}
          {...(masks === null || masks.rows.length === 0
            ? {}
            : {
                masks: (
                  <MaskSection
                    masks={masks}
                    schema={store.document.schema}
                    readOnly={readOnly}
                    hiddenIds={hiddenIds}
                    onHiddenChange={setHiddenIds}
                  />
                ),
              })}
          {...(poses === null || poses.rows.length === 0
            ? {}
            : {
                poses: (
                  <PoseSection
                    poses={poses}
                    schema={store.document.schema}
                    readOnly={readOnly}
                    hiddenIds={hiddenIds}
                    onHiddenChange={setHiddenIds}
                    onPlaceJoint={(row, slot) => {
                      if (!poses.placeJointNext(row.annotation.id, slot)) return;
                      // A class that also takes a box would otherwise arm its first shape.
                      onActivateTool("keypoints");
                      activateClass(row.annotation.label_class);
                    }}
                  />
                ),
              })}
        />

      </aside>


      <AddClassDialog
        open={addingClass}
        onOpenChange={setAddingClass}
        active={activeSchema.data ?? null}
        pinnedVersion={schemaVersion}
        canRepin={canRepin}
        offered={offeredGeometries}
        // `discardDraft` is in here too, for the reason it is in `error` below:
        // while a discard is out, both discard buttons and every bank must be
        // unusable, or a bank fired in that window races the DELETE.
        pending={
          save.isPending || saveDraft.isPending || publishDraft.isPending || discardDraft.isPending
        }
        // Whichever step refused, in the order they run — so the message is about
        // the call that actually stopped, not about the last mutation touched.
        // `DESTRUCTIVE_SCHEMA_CHANGE` and a stale schema version now surface off
        // `publishDraft`, which is what raises `create_version`'s refusals once
        // the flush before it has landed; an ordinary bank's own `STALE_WRITE`
        // surfaces off `saveDraft` — the draft is shared, and a refused write is
        // exactly the "somebody else is here" this dialog must not swallow.
        // `discardDraft` closes the set: a refused `DELETE` is the one this
        // dialog used to drop silently, believing the shared draft gone when it
        // was not.
        error={save.error ?? saveDraft.error ?? publishDraft.error ?? discardDraft.error ?? null}
        // `addClass` already catches everything and holds the refusal on the
        // mutations the dialog reads, so there is nothing left to reject — but
        // `void` on a promise is the pattern F7 is about, and a `catch` that can
        // never fire is cheaper than a reader having to prove that.
        initialName={newClassName}
        serverDraft={schemaDraft.data ?? null}
        draftPending={schemaDraft.isPending}
        // A save per bank, addressed at whatever revision is currently known.
        // `classes` is the session added-only, not composed onto `active` — the
        // compose only happens at publish, inside `runAddClass`, against
        // whichever version is active *then*.
        onBank={(classes) =>
          saveDraft.mutate({
            classes: toDraft(classes),
            note: "",
            basedOn: activeSchema.data?.version ?? null,
            revision: schemaDraft.data?.revision ?? null,
          })
        }
        // `mutateAsync`, not `mutate` — the dialog holds the local "it is
        // gone" state (clearing the session, closing on Cancel's confirm)
        // until this settles, which needs the promise to await.
        onDiscardDraft={() => discardDraft.mutateAsync()}
        onSubmit={(added, note) => {
          void addClass(added, note).catch(() => {});
        }}
      />

      {isScan ? (
        <ScanShortcutSheet open={helpOpen} onOpenChange={setHelpOpen} />
      ) : (
        <ShortcutSheet open={helpOpen} onOpenChange={setHelpOpen} registry={registry} />
      )}
      <JobReview
        open={reviewOpen}
        onOpenChange={setReviewOpen}
        jobId={jobId}
        projectId={projectId}
        assets={assets}
        currentIndex={assetIndex}
        noun={noun}
        nouns={nouns}
        Noun={Noun}
        onPick={(index) => {
          setReviewOpen(false);
          goTo(index);
        }}
        saveThen={attempt}
        finish={{
          withheld: finishReadOnly ? (finishWithheld ?? "Viewing only") : finishWithheld,
          finished: jobState === "completed",
          pending: finishJob.isPending,
          onFinish: () =>
            // Said out loud, because the rest of what this press does is a
            // subtraction: the rail's drawing half, the classes region and the
            // frame's verbs all leave. The banner arrives in the same paint.
            finishJob.mutate(undefined, {
              onSuccess: () => {
                setReviewOpen(false);
                toast.success(`Job finished — its ${nouns} are read-only now`);
              },
            }),
        }}
        onReturnFocus={returnFocus}
      />
      {/* The frame's tags or the sequence's tracks, beside the button that opened
          them. A scrim takes the outside press, so the panel closes the way a
          popover does without Radix taking the canvas's keyboard. */}
      {popover !== null && (
        <>
          <div className="fixed inset-0 z-30" aria-hidden="true" onPointerDown={() => setPopover(null)} />
          <dialog
            open
            aria-label={popover.kind === "tags" ? "Frame tags" : "Tracks"}
            data-testid={`${popover.kind}-popover`}
            className={cn(
              "fixed z-40 m-0 max-w-none overflow-y-auto rounded-xl border border-border bg-popover px-0 py-3 text-popover-foreground shadow-[0_4px_12px_-2px_rgb(0_0_0/0.05),0_16px_32px_-8px_rgb(0_0_0/0.1)] motion-safe:animate-in motion-safe:fade-in-0 motion-safe:zoom-in-95 motion-safe:duration-150 motion-safe:ease-out",
              popover.origin === "bar" ? "origin-top-right" : "origin-top-left",
            )}
            style={{ top: popover.top, left: popover.left, width: RAIL_POPOVER_WIDTH[popover.kind], maxHeight: `calc(100vh - ${popover.top + 16}px)` }}
            onKeyDown={(event) => {
              if (event.key !== "Escape") return;
              event.stopPropagation();
              setPopover(null);
              returnFocus();
            }}
          >
            {popover.kind === "tags" ? (
              <TagsPanel
                store={store}
                readOnly={readOnly}
                review={{
                  policy: review.policy,
                  onPolicy: review.onPolicy,
                  isAccepted: (id) => review.isAccepted(asset.id, id),
                  onAccept: (id) => review.accept(asset.id, id),
                  bulkConfirmed: asset.bulk_confirmed,
                  predictedNothing: review.preLabelRan && (asset.progress ?? "unannotated") === "unannotated",
                  modelLabeled: asset.progress === "pre_labeled",
                  confirmDeclared: declares(asset, ASSET_ACTION.confirm),
                }}
              />
            ) :<div className="px-2">{tracksBody}</div>}
          </dialog>
        </>
      )}
    </div>
  );
}

/**
 * One of the rail's popovers, open, and where: beside a rail button, under a scan's bar
 * button, or under the stage's row of tag chips.
 */
interface RailPopover {
  readonly kind: "tags" | "tracks";
  readonly origin: "rail" | "bar" | "stage";
  readonly top: number;
  readonly left: number;
}

// Tracks carries the timeline and the propagation form, which read better with the room; the editor targets tablets and larger.
const RAIL_POPOVER_WIDTH: Readonly<Record<RailPopover["kind"], number>> = { tags: 288, tracks: 560 };

/**
 * Where a popover opens: beside its rail button, at the button's height (the
 * rail's order is the schema's, so a fixed offset would point at another tool),
 * or — on a scan, which has no rail — under its button in the bar, its right
 * edge on the button's. From the stage's tag chips it opens under that row instead.
 */
function railPopoverAt(kind: RailPopover["kind"], under?: HTMLElement): RailPopover {
  if (under !== undefined) {
    // Under the stage's chip row, its left edge on the row's — kept inside the window.
    const rect = under.getBoundingClientRect();
    return { kind, origin: "stage", top: rect.bottom + 6, left: Math.max(8, Math.min(rect.left, window.innerWidth - RAIL_POPOVER_WIDTH[kind] - 8)) };
  }
  const rect = document.querySelector<HTMLElement>(`[data-testid="tool-${kind}"]`)?.getBoundingClientRect();
  if (rect === undefined) return { kind, origin: "rail", top: 56, left: 56 };
  return rect.left < 64
    ? { kind, origin: "rail", top: Math.max(56, rect.top), left: rect.right + 8 }
    : { kind, origin: "bar", top: rect.bottom + 6, left: Math.max(8, rect.right - RAIL_POPOVER_WIDTH[kind]) };
}

const TOOL_WORD: Readonly<Record<Tool, string>> = {
  select: "Select",
  bbox: "Box",
  obb: "Rotated box",
  polygon: "Polygon",
  polyline: "Polyline",
  mask: "Brush",
  keypoints: "Keypoints",
};


/**
 * The tool's own bar over the picture: which tool the next press uses and the
 * class it draws. Undo and redo moved to the island, with the other moves made
 * on every frame.
 *
 * While Suggest is armed the bar carries the tool's options and its state
 * (`SuggestBar`), with the class chip placed among them. It is a size container:
 * below 48rem of bar the words drop and icons stay, and where even that does not
 * fit the row scrolls inside itself, scrollbar hidden — it never wraps and never
 * widens the page.
 */
function ToolOptions({
  tool,
  hand,
  suggesting,
  heldClass,
  suggest,
  mask,
  end,
}: {
  readonly tool: Tool;
  readonly hand: boolean;
  readonly suggesting: boolean;
  readonly heldClass: { readonly name: string; readonly color: string } | null;
  /** The armed suggest tool's options, handed the class chip to place among them. */
  readonly suggest: (classSlot: ReactNode) => ReactNode;
  /** The brush's options, the same way, while the brush is in hand. */
  readonly mask?: (classSlot: ReactNode) => ReactNode;
  /** The bar's far end: frame-wide moves, then undo and redo. */
  readonly end?: ReactNode;
}): JSX.Element {
  const word = hand ? "Hand" : suggesting ? "Suggest" : TOOL_WORD[tool];
  const held =
    heldClass !== null && !hand ? (
      <span className="flex min-w-0 shrink-0 items-center gap-1.5 text-sm" data-testid="held-class">
        <span className="text-muted-foreground @max-[48rem]:sr-only">Class</span>
        <span className="size-2.5 shrink-0 rounded-[3px]" style={{ background: heldClass.color }} aria-hidden="true" />
        <span className="max-w-40 truncate">{heldClass.name}</span>
      </span>
    ) : null;
  const options = suggest(held) ?? (hand ? null : mask?.(held));
  return (
    <div
      className="@container flex h-12 shrink-0 items-center gap-3 overflow-x-auto border-b border-border bg-card px-3 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
      role="toolbar"
      aria-label="Tool"
      data-testid="tool-options"
    >
      <span className="flex shrink-0 items-center gap-2 text-sm font-medium" data-testid="active-tool">
        {hand ? (
          <Hand className="size-4" aria-hidden="true" />
        ) : suggesting ? (
          <Sparkles className="size-4" aria-hidden="true" />
        ) : (
          <GeometryIcon tool={tool} />
        )}
        <span className={suggesting ? "@max-[48rem]:sr-only" : undefined}>{word}</span>
      </span>
      {options ?? held}
      {end}
    </div>
  );
}





const SAVE_STATES = {
  edited: { word: "Edited", icon: <CloudUpload aria-hidden="true" /> },
  saving: { word: "Saving", icon: <Loader2 className="motion-safe:animate-spin" aria-hidden="true" /> },
  saved: { word: "All saved", icon: <CloudCheck aria-hidden="true" /> },
  failed: { word: "Not saved", icon: <CloudAlert aria-hidden="true" /> },
} as const;

type SaveStatusState = keyof typeof SAVE_STATES;

/**
 * Where the work is, read without a tooltip: a cloud that fills in as the change
 * lands.
 *
 * Every state is in the DOM at once and crossfades — opacity, scale and blur on
 * the icons, opacity on the words — and the words share one grid cell, so the
 * width is the widest word's and nothing beside it moves when they swap. The
 * words are drawn from an attribute (`before:content-[attr(data-word)]`), so
 * the element's text — and what `role="status"` announces — is the current word
 * alone, in the visually hidden span.
 *
 * `Not saved` is the fourth reading, in the warning tone: a save refused. *Why*
 * is a sentence, and it is in the stage's notice column (`save-refusal`); this
 * says only where the work is, which after a refusal is still here and unsaved.
 */
function SaveStatus({
  state,
  held,
  quiet = false,
}: {
  readonly state: SaveStatusState;
  /** The autosave's wait is up, and a gesture in progress is holding it. */
  readonly held: boolean;
  /** Nothing to say yet on this visit: the pill keeps its room and shows nothing. */
  readonly quiet?: boolean;
}): JSX.Element {
  const keys = Object.keys(SAVE_STATES) as SaveStatusState[];
  return (
    <span
      role="status"
      aria-live="polite"
      className={cn(
        "flex h-5.5 items-center gap-1.5 rounded-full border px-2 text-xs font-medium transition-opacity duration-150",
        state === "failed" ? "border-warning/40 text-warning" : "border-border text-foreground",
        quiet && "pointer-events-none opacity-0",
      )}
      data-testid="save-state"
      data-state={quiet ? "idle" : state}
      data-autosave={held ? "held" : undefined}
      aria-hidden={quiet || undefined}
    >
      {/* The dot is the state: muted while edited, pulsing while saving, success once saved. */}
      <span
        aria-hidden="true"
        className={cn(
          "size-1.5 shrink-0 rounded-full transition-colors duration-200",
          state === "saved" ? "bg-success" : state === "saving" ? "bg-info motion-safe:animate-pulse" : state === "failed" ? "bg-warning" : "bg-muted-foreground/50",
        )}
      />
      {/* One grid cell for every word, so the width is the widest word's and
          nothing beside it moves when they swap. A narrow header keeps the dot
          alone; a refusal keeps its word. */}
      <span className={cn("grid", state !== "failed" && "@max-[56rem]:hidden")} aria-hidden="true">
        {keys.map((key) => (
          <span
            key={key}
            data-word={SAVE_STATES[key].word}
            className={cn(
              "col-start-1 row-start-1 whitespace-nowrap transition-opacity duration-200 before:content-[attr(data-word)]",
              key === state ? "opacity-100" : "opacity-0",
            )}
          />
        ))}
      </span>
      <span className="sr-only">{quiet ? "" : SAVE_STATES[state].word}</span>
    </span>
  );
}


function withheldProse(withheld: Overlay3DWithheld): string {
  switch (withheld.kind) {
    case "missing":
      return "Neither this image nor its source has a camera calibration, and a 3D label has no place in the picture without one. The labels are kept unchanged.";
    case "mismatch":
      return `The calibration was measured at ${withheld.calibrated.join("×")} and this image is ${withheld.asset.join("×")}, so it does not describe these pixels. The labels are kept unchanged.`;
    case "unreadable":
      return `The calibration cannot be projected by this version: ${withheld.message}`;
  }
}

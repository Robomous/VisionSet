/**
 * The automatic proposal review, as the annotation page holds it: the session
 * state from `@visionset/annotator`, the ask, and the acceptance.
 *
 * Nothing is written until an Accept: the ask is a POST that stores nothing, and
 * rejected or discarded proposals are never sent anywhere. An ask and an
 * acceptance each save local edits first: the server marks the proposals that
 * restate a stored label, so it has to hold what the page shows. An acceptance
 * sends the kept proposals unchanged with their origin, and takes the stored
 * rows into the document as one undo step per editing layer.
 *
 * The page is remounted per asset, so a new asset is a new session; within one
 * asset the context key (job, asset, pinned schema, model and revision, task)
 * clears what is shown when it moves, and the in-flight request is aborted.
 */

import { useEffect, useLayoutEffect, useMemo, useRef, useState, type JSX, type RefObject } from "react";
import { toast } from "sonner";
import {
  ACCEPT_SELECTED_PROPOSALS,
  ACCEPT_SHOWN_PROPOSALS,
  IDLE_REVIEW,
  NEXT_PROPOSAL,
  PREV_PROPOSAL,
  PROPOSAL_REVIEW_BINDINGS,
  REJECT_PROPOSAL,
  acceptRefused,
  acceptableIds,
  acceptedReview,
  addAnnotationsCommand,
  addMaskAnnotation,
  addPoseAnnotation,
  answeredReview,
  askingReview,
  clearProposalSelection,
  documentCommand,
  invertProposalSelection,
  isDrawnAnnotation,
  isMaskAnnotation,
  isPoseAnnotation,
  parseAnnotations,
  proposalContextKey,
  proposalFocusMoved,
  proposalFocusedOn,
  proposalRejected,
  proposalToggled,
  refusedReview,
  reviewDiscarded,
  reviewInvalidated,
  selectVisibleProposals,
  selectionOf,
  withReviewFilters,
  type AcceptScope,
  type Binding,
  type InferenceProvenance,
  type MaskDocument,
  type PoseDocument,
  type ProposalReviewState,
  type ReviewFilters,
  type SuggestedBy,
} from "@visionset/annotator";

import { useConnections, useProposeAnnotations, useProviders, type Connection, type ProposalSet } from "../data/inferenceQueries";
import { refusalProse } from "../data/refusals";
import { useRemoteConsent } from "../inference/useRemoteConsent";
import type { ClearedConnectionId } from "../data/remoteSend";
import type { PreLabelExclusion } from "../screens/queries";
import { entriesOf } from "../screens/inferenceCatalog";
import type { GeometryType } from "../screens/queries";
import type { FrameSession } from "./frameSession";
import { acceptedClaims, useAcceptProposals, type WireAnnotation } from "./jobQueries";
import {
  classGeometriesFor,
  outlinersFor,
  posersFor,
  proposalModels,
  proposalShapes,
  proposalTasks,
  reviewAnswerOf,
  type PinnedClasses,
  type ProposalModels,
} from "./proposalModels";

export interface ProposalReviewOptions {
  readonly jobId: string;
  readonly assetId: string;
  readonly schema: PinnedClasses;
  readonly schemaVersion: number;
  readonly readOnly: boolean;
  readonly frameSession: FrameSession;
  /** The page's save-first step, read when an ask or an acceptance starts. */
  readonly commit: RefObject<(() => Promise<void>) | null>;
  readonly onRecorded: (records: Records) => void;
  /** What each accepted row claims if an undone delete creates it again; see `acceptedClaims`. */
  readonly onClaimed: (claims: readonly (readonly [string, SuggestedBy])[]) => void;
}

export interface ProposalReviewConfig {
  readonly loading: boolean;
  /** The model, task, outline or pose step chosen is no longer offered; nothing is asked until another is chosen. */
  readonly withdrawn: boolean;
  readonly models: ProposalModels;
  readonly connection: Connection | undefined;
  readonly onConnection: (id: string) => void;
  readonly tasks: readonly string[];
  readonly task: string | null;
  readonly onTask: (task: string) => void;
  readonly outliners: readonly Connection[];
  readonly outliner: Connection | undefined;
  readonly onOutliner: (id: string | null) => void;
  readonly posers: readonly Connection[];
  readonly poser: Connection | undefined;
  readonly onPoser: (id: string | null) => void;
  readonly minimum: string;
  readonly onMinimum: (text: string) => void;
  /** `undefined` when the text is not a number from 0 to 1. */
  readonly minimumValue: number | null | undefined;
  readonly classGeometries: Readonly<Record<string, readonly GeometryType[]>>;
}

export interface ProposalReview {
  readonly state: ProposalReviewState;
  readonly open: boolean;
  readonly onOpen: (open: boolean) => void;
  readonly config: ProposalReviewConfig;
  /** Classes the shown answer left out, with why, when the pose model names other joints than they do. */
  readonly skeletonExcluded: readonly PreLabelExclusion[];
  readonly accepting: boolean;
  readonly propose: () => void;
  readonly cancel: () => void;
  readonly discard: () => void;
  /** Drops an ask still waiting on its save: leaving the frame waits on that same save, so nothing else would stop it. */
  readonly dropUnsent: () => void;
  readonly toggle: (id: string) => void;
  readonly reject: (id: string) => void;
  readonly focus: (id: string) => void;
  readonly move: (delta: number) => void;
  readonly filter: (filters: Partial<ReviewFilters>) => void;
  readonly selectShown: () => void;
  readonly clearSelected: () => void;
  readonly invert: () => void;
  readonly accept: (scope: AcceptScope, edit?: boolean) => void;
  /** The canvas overrides while candidates are shown, else `undefined`. */
  readonly bindings: readonly Binding[] | undefined;
  readonly hostAction: (name: string) => boolean;
  /** The question before a first send through an `http` connection. The page renders it. */
  readonly consent: JSX.Element;
}

const NO_CONNECTIONS: readonly Connection[] = [];
const NO_EXCLUSIONS: readonly PreLabelExclusion[] = [];

type Records = readonly (readonly [string, InferenceProvenance])[];

function minimumOf(text: string): number | null | undefined {
  if (text.trim() === "") return null;
  const value = Number(text);
  return Number.isFinite(value) && value >= 0 && value <= 1 ? value : undefined;
}

/** The model, task, outline or pose step and floor chosen, and what they can propose. */
function useProposalChoice(schema: PinnedClasses, enabled: boolean): ProposalReviewConfig {
  const [connectionId, setConnectionId] = useState<string | null>(null);
  const [chosenTask, setChosenTask] = useState<string | null>(null);
  const [outlinerId, setOutlinerId] = useState<string | null>(null);
  const [poserId, setPoserId] = useState<string | null>(null);
  const [minimum, setMinimum] = useState("");

  const connections = useConnections(enabled);
  const providers = useProviders(enabled);
  const items = connections.data?.items ?? NO_CONNECTIONS;
  const catalog = useMemo(() => (providers.data === undefined ? [] : entriesOf(providers.data.items)), [providers.data]);
  const models = useMemo(() => proposalModels(items, schema, catalog), [items, schema, catalog]);
  // A choice that is no longer offered is never swapped for another: the ask waits for a new one.
  const connection =
    connectionId === null ? models.candidates[0] : models.candidates.find((one) => one.id === connectionId);
  const tasks = useMemo(() => (connection === undefined ? [] : proposalTasks(connection, schema)), [connection, schema]);
  const task = chosenTask === null ? (tasks[0] ?? null) : tasks.includes(chosenTask) ? chosenTask : null;
  const outliners = useMemo(() => outlinersFor(items, connection), [items, connection]);
  const outliner = outliners.find((one) => one.id === outlinerId);
  const posers = useMemo(() => posersFor(items, schema, connection), [items, schema, connection]);
  const poser = posers.find((one) => one.id === poserId);
  const withdrawn =
    (connectionId !== null && connection === undefined) ||
    (chosenTask !== null && task === null) ||
    (outlinerId !== null && outliner === undefined) ||
    (poserId !== null && poser === undefined);
  const shapes = useMemo((): readonly GeometryType[] => {
    if (connection === undefined) return [];
    if (poser !== undefined) return ["keypoints"];
    return outliner === undefined ? proposalShapes(connection, task) : ["polygon"];
  }, [connection, task, outliner, poser]);
  const classGeometries = useMemo(() => classGeometriesFor(schema, shapes), [schema, shapes]);

  return {
    loading: connections.isPending,
    withdrawn,
    models,
    connection,
    onConnection: (id) => {
      setConnectionId(id);
      setChosenTask(null);
      setOutlinerId(null);
      setPoserId(null);
    },
    tasks,
    task,
    onTask: setChosenTask,
    outliners,
    outliner,
    onOutliner: (id) => {
      setOutlinerId(id);
      setPoserId(null);
    },
    posers,
    poser,
    onPoser: (id) => {
      setPoserId(id);
      setOutlinerId(null);
    },
    minimum,
    onMinimum: setMinimum,
    minimumValue: minimumOf(minimum),
    classGeometries,
  };
}

function contextKeyOf(
  { jobId, assetId, schemaVersion }: Pick<ProposalReviewOptions, "jobId" | "assetId" | "schemaVersion">,
  config: ProposalReviewConfig,
): string | null {
  const { connection } = config;
  if (connection === undefined) return null;
  // The key names the second stage in the segmenter's slot; the task tells a pose stage from an outline one.
  const second = config.outliner ?? config.poser;
  return proposalContextKey({
    jobId,
    assetId,
    schemaVersion,
    connectionId: connection.id,
    modelRevision: connection.model_revision,
    task: askedTask(config),
    segmenterConnectionId: second?.id ?? null,
    segmenterRevision: second?.model_revision ?? null,
  });
}

/** The task a run is asked under: pose behind a pose model, the server's own behind an outliner. */
function askedTask({ outliner, poser, task }: ProposalReviewConfig): string | null {
  if (poser !== undefined) return POSE_TASK;
  return outliner === undefined ? task : null;
}

const POSE_TASK = "pose";

/**
 * The review state under `key`. A moved key clears what is shown in the same
 * render and aborts the ask in flight; `live` is the committed state, for
 * handlers and late answers that outlive the render they were made in.
 */
function useReviewSession(key: string | null) {
  const [state, setState] = useState<ProposalReviewState>(IDLE_REVIEW);
  const live = useRef(state);
  const inFlight = useRef<AbortController | null>(null);

  if (state.key !== key) setState((now) => reviewInvalidated(now, key));

  useLayoutEffect(() => {
    live.current = state;
  }, [state]);

  useEffect(() => {
    inFlight.current?.abort();
    inFlight.current = null;
  }, [key]);

  useEffect(
    () => () => {
      inFlight.current?.abort();
    },
    [],
  );

  return { state, setState, live, inFlight };
}

/** Takes the stored rows into the document, one undo step per editing layer. */
function adoptAccepted(frameSession: FrameSession, written: readonly WireAnnotation[]): void {
  const before = frameSession.getSnapshot();
  const parsed = parseAnnotations(written);
  const drawn = parsed.filter(isDrawnAnnotation).filter((one) => !before.store.document.annotations.has(one.id));
  const masks = parsed.filter(isMaskAnnotation).filter((one) => before.maskStore?.document.annotations.has(one.id) !== true);
  const poses = parsed.filter(isPoseAnnotation).filter((one) => before.poseStore?.document.annotations.has(one.id) !== true);
  frameSession.adopt(written);
  const after = frameSession.getSnapshot();
  if (drawn.length > 0) {
    after.store.execute(addAnnotationsCommand(drawn));
    after.store.select(selectionOf(drawn.map((one) => one.id)));
  }
  if (masks.length > 0 && after.maskStore !== null) {
    after.maskStore.execute(
      documentCommand<MaskDocument>(`accept ${masks.length} proposed masks`, (document) => masks.reduce(addMaskAnnotation, document)),
    );
  }
  if (poses.length > 0 && after.poseStore !== null) {
    after.poseStore.execute(
      documentCommand<PoseDocument>(`accept ${poses.length} proposed poses`, (document) => poses.reduce(addPoseAnnotation, document)),
    );
  }
}

function recordsOf(written: readonly WireAnnotation[]): Records {
  return written.flatMap((one) => (one.inference == null ? [] : [[one.id, one.inference] as const]));
}

export function useProposalReview({
  jobId,
  assetId,
  schema,
  schemaVersion,
  readOnly,
  frameSession,
  commit,
  onRecorded,
  onClaimed,
}: ProposalReviewOptions): ProposalReview {
  const [open, setOpen] = useState(false);
  const [accepting, setAccepting] = useState(false);
  const acceptingNow = useRef(false);
  const unsent = useRef<AbortController | null>(null);
  const answer = useRef<{ readonly serial: number; readonly set: ProposalSet } | null>(null);
  const [excluded, setExcluded] = useState<{ readonly serial: number; readonly classes: readonly PreLabelExclusion[] }>({
    serial: -1,
    classes: NO_EXCLUSIONS,
  });
  const config = useProposalChoice(schema, open && !readOnly);
  const key = contextKeyOf({ jobId, assetId, schemaVersion }, config);
  const { state, setState, live, inFlight } = useReviewSession(key);

  const proposeAnnotations = useProposeAnnotations();
  const acceptProposals = useAcceptProposals(jobId, assetId);
  const consent = useRemoteConsent({
    connections: [config.connection, config.outliner, config.poser].filter((one) => one !== undefined),
    subject: [assetId, key, readOnly, config.withdrawn, config.minimum, config.classGeometries],
  });

  function propose(): void {
    const { connection, outliner, poser, classGeometries } = config;
    if (readOnly || config.withdrawn || acceptingNow.current || connection === undefined || key === null) return;
    const floor = minimumOf(config.minimum);
    if (floor === undefined || Object.keys(classGeometries).length === 0) return;
    // At most one second stage: choosing an outliner lets go of a pose model, and the reverse.
    const second = outliner ?? poser;
    consent.through(second === undefined ? [connection] : [connection, second], "image", ([first, next]) =>
      send(first, outliner === undefined ? null : (next ?? null), outliner === undefined ? (next ?? null) : null, floor, key),
    );
  }

  function send(
    connectionId: ClearedConnectionId,
    segmenterConnectionId: ClearedConnectionId | null,
    poseConnectionId: ClearedConnectionId | null,
    floor: number | null,
    key: string,
  ): void {
    inFlight.current?.abort();
    const controller = new AbortController();
    inFlight.current = controller;
    unsent.current = controller;
    const next = askingReview(live.current, key);
    const asked = next.serial;
    answer.current = null;
    setState(next);
    const saveFirst = commit.current ?? (() => Promise.resolve());
    saveFirst()
      .then(() => {
        // Cancelled, or moved to another context, while the save was out: the model is not asked.
        if (controller.signal.aborted || live.current.serial > asked) return null;
        unsent.current = null;
        return proposeAnnotations.mutateAsync({
          jobId,
          assetId,
          connectionId,
          segmenterConnectionId,
          poseConnectionId,
          task: askedTask(config),
          classGeometries: config.classGeometries,
          minimumConfidence: floor,
          signal: controller.signal,
        });
      })
      .then(
        (set) => {
          if (set === null || controller.signal.aborted) return;
          answer.current = { serial: asked, set };
          setExcluded({ serial: asked, classes: set.plan.excluded_classes.filter((one) => one.reasons.includes("incompatible_skeleton")) });
          setState((now) => answeredReview(now, asked, key, reviewAnswerOf(set)));
        },
        (error: unknown) => {
          if (controller.signal.aborted) return;
          setState((now) => refusedReview(now, asked, key, refusalProse(error)));
        },
      )
      .finally(() => {
        if (inFlight.current === controller) inFlight.current = null;
        if (unsent.current === controller) unsent.current = null;
      });
  }

  function cancel(): void {
    inFlight.current?.abort();
    inFlight.current = null;
    unsent.current = null;
    answer.current = null;
    setState((now) => reviewDiscarded(now));
  }

  function dropUnsent(): void {
    if (unsent.current !== null) cancel();
  }

  function accept(scope: AcceptScope, edit = false): void {
    const now = live.current;
    if (readOnly || acceptingNow.current) return;
    const ids = acceptableIds(now, scope);
    const held = answer.current;
    if (ids.length === 0 || held === null || held.serial !== now.serial) return;
    const wanted = new Set(ids);
    const proposals = held.set.proposals.filter((one) => wanted.has(one.id));
    acceptingNow.current = true;
    setAccepting(true);
    const saveFirst = commit.current ?? (() => Promise.resolve());
    saveFirst()
      .then(() => acceptProposals.mutateAsync({ set: held.set, proposals }))
      .then(
        (stored) => {
          adoptAccepted(frameSession, stored.written);
          const recorded = recordsOf(stored.written);
          if (recorded.length > 0) onRecorded(recorded);
          onClaimed(acceptedClaims(held.set, stored.written));
          setState((current) => {
            const accepted = acceptedReview(current, now.serial, ids);
            return edit ? reviewDiscarded(accepted) : accepted;
          });
          const count = stored.written.length;
          toast.success(count === 1 ? "Accepted 1 proposal" : `Accepted ${count} proposals`);
        },
        (error: unknown) => {
          const prose = refusalProse(error);
          // The session moved on while the acceptance was out; the refusal still has to be seen.
          if (live.current.serial !== now.serial || live.current.status !== "shown") toast.error(prose);
          setState((current) => acceptRefused(current, now.serial, prose));
        },
      )
      .finally(() => {
        acceptingNow.current = false;
        setAccepting(false);
      });
  }

  function hostAction(name: string): boolean {
    if (live.current.status !== "shown") return false;
    if (name === NEXT_PROPOSAL || name === PREV_PROPOSAL) {
      setState((now) => proposalFocusMoved(now, name === NEXT_PROPOSAL ? 1 : -1));
      return true;
    }
    if (name === REJECT_PROPOSAL) {
      const focused = live.current.focused;
      if (focused === null) return false;
      setState((now) => proposalRejected(now, focused));
      return true;
    }
    const scope = ACCEPT_SCOPES.get(name);
    if (scope === undefined) return false;
    accept(scope);
    return true;
  }

  const skeletonExcluded = state.status === "shown" && excluded.serial === state.serial ? excluded.classes : NO_EXCLUSIONS;

  return {
    state,
    open,
    onOpen: setOpen,
    config,
    skeletonExcluded,
    accepting,
    propose,
    cancel,
    discard: cancel,
    dropUnsent,
    toggle: (id) => setState((now) => proposalToggled(now, id)),
    reject: (id) => setState((now) => proposalRejected(now, id)),
    focus: (id) => setState((now) => proposalFocusedOn(now, id)),
    move: (delta) => setState((now) => proposalFocusMoved(now, delta)),
    filter: (filters) => setState((now) => withReviewFilters(now, filters)),
    selectShown: () => setState(selectVisibleProposals),
    clearSelected: () => setState(clearProposalSelection),
    invert: () => setState(invertProposalSelection),
    accept,
    bindings: state.status === "shown" && !readOnly ? PROPOSAL_REVIEW_BINDINGS : undefined,
    hostAction,
    consent: consent.dialog,
  };
}

const ACCEPT_SCOPES: ReadonlyMap<string, AcceptScope> = new Map([
  [ACCEPT_SELECTED_PROPOSALS, "selected"],
  [ACCEPT_SHOWN_PROPOSALS, "shown"],
]);

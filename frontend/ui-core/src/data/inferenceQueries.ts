/**
 * Everything the product asks about inference: which connections exist, how to
 * configure one, what a model would cost to fetch, and what it proposes for a
 * click.
 *
 * **In `data/` rather than in `annotator/`, because two surfaces read it.** The
 * suggest tool asks which connections exist so it can explain itself; the
 * Models page is where they are made and set up. The list, its
 * key and its invalidation are one fact, and a second copy under the screen that
 * happens to have been written second is how two callers come to disagree about
 * what "ready" means.
 *
 * ## Why the connection list is a *read* the editor does
 *
 * The model sits behind a connection, and the editor must explain
 * itself when there is no usable one — "usable" being three different states
 * (`setup_state`, and whether any row exists at all) that only the list can
 * answer. So the panel's copy is derived from the same read the request uses to
 * pick a connection, rather than from a refusal discovered after the click.
 *
 * The list is **workspace-scoped**, not project-scoped: `/inference/connections`
 * takes no project, because a model is a machine's capability and not a
 * project's property. That is why the key below sits at the root.
 *
 * ## Which connection, and the limit that is stated rather than hidden
 *
 * The remembered choice if it is still offered, else the first `ready` one
 * whose weights are really there (`defaultModel`), in the list's own order.
 *
 * It is not a hand-mirrored capability table. `setup_state` is the wire's own
 * field and this reads it; the *legality* of the call is the server's answer, and
 * a connection this picks that the server then refuses renders its refusal like
 * any other. `ui-capabilities`' rule is that the client may not compute what is
 * legal, and picking which of several offered rows to send is not that.
 *
 * ## The suggestion is a mutation, and it writes nothing
 *
 * `useMutation` over `useQuery` for a POST that has no cache to hold: the same
 * points sent twice answer the same way, but the ask is an *event* — somebody
 * clicked — and caching it would make a refine click on the same pixel silently
 * skip the request. Nothing here invalidates anything, because nothing is
 * written: acceptance is a separate, ordinary annotation create.
 */

import type {
  Adjustments,
  GeometryType,
  SuggestParameter,
} from "@visionset/annotator";
import {
  useMutation,
  useQuery,
  useQueryClient,
  type UseQueryResult,
} from "@tanstack/react-query";

import { modelsFor } from "./modelOffers";
import type { ClearedConnectionId } from "./remoteSend";
import { useApiClient } from "./VisionSetDataProvider";
import { unwrap } from "./errors";
import {
  checkCheckConnectionIntegrity,
  checkCreateInferenceConnection,
  checkDetectInstances,
  checkDeleteInferenceConnection,
  checkDownloadConnectionWeights,
  checkInferenceDownloadSize,
  checkListInferenceConnections,
  checkListProviders,
  checkProposeAnnotations,
  checkSuggestRegion,
  checkTestConnectionEndpoint,
  checkUpdateInferenceConnection,
} from "../generated/checks";
import type { components } from "../generated/api";

export type Connection = components["schemas"]["ConnectionOut"];
export type ConnectionPage = components["schemas"]["ConnectionPage"];

/**
 * One installed driver, as the wire calls it, under a name that cannot be read
 * as a React context. `ProviderOut` is the schema; this is what the app holds.
 */
export type InstalledProvider = components["schemas"]["ProviderOut"];
export type ProviderPage = components["schemas"]["ProviderPage"];
/** One checkpoint a driver offers by name. Carries no size — that is read live. */
export type CuratedEntry = components["schemas"]["CuratedModelOut"];

/**
 * The suggest route's answer, declared structurally rather than imported.
 *
 * `WireAnnotation`'s precedent, one route along and for the identical reason: the
 * spec spells a polygon's points with `prefixItems`, `openapi-typescript` honours
 * it as a **tuple**, and the value that comes back through the client widens to
 * `number[][]`. The two are the same JSON and TypeScript will not unify them, so
 * naming the shape this module actually reads is the honest answer.
 *
 * `geometry` stays `unknown` on top of that, because it is about to go through
 * `parseGeometry` — the annotator's *"unknown in, typed out"* door — and a type
 * the caller then re-narrows anyway would be a second mirror of a kernel shape,
 * which the headless annotator boundary forbids in so many words.
 */
export interface SuggestedRegion {
  readonly geometry: unknown;
  /**
   * The unsimplified outline, in the asset's own pixels. Empty for a box.
   *
   * Typed here rather than left `unknown` because, unlike `geometry`, nothing
   * downstream re-narrows it: it goes straight into the annotator's simplifier
   * as a list of points.
   */
  readonly contour: readonly (readonly number[])[];
  /** Whether it restates a stored label of the class asked under; absent or `null` where nothing compared it. */
  readonly already_labeled?: boolean | null;
}

export interface SuggestionOut {
  readonly model_ref: string;
  readonly confidence: number;
  readonly regions: readonly SuggestedRegion[];
  readonly applied: {
    readonly tolerance: number;
  };
  /**
   * Which settings have any effect on the kind of shape this class holds.
   *
   * Read and rendered as given. The editor works none of it out for itself —
   * that a box has no use for the tolerance is the kernel's rule, and a second
   * copy of it here would be the hand-mirrored table the capabilities contract
   * exists to forbid.
   */
  readonly parameters: readonly SuggestParameter[];
}

/** One detected instance. `geometry` is `unknown` for `SuggestedRegion`'s reason. */
export interface DetectedCandidate {
  readonly id: string;
  readonly label_class: string;
  readonly label: string;
  readonly geometry: unknown;
  readonly confidence: number;
}

/** The detect route's answer, declared structurally for `SuggestionOut`'s reason. */
export interface DetectionOut {
  readonly model_ref: string;
  readonly phrase: string;
  readonly candidates: readonly DetectedCandidate[];
  readonly discarded: components["schemas"]["DetectionDiscardsOut"];
  readonly limit: number;
  /** The ids of the candidates that restate a label already stored on the asset. */
  readonly already_labeled: readonly string[];
}

export type ConnectionType = components["schemas"]["ConnectionType"];
export type ModelOrigin = components["schemas"]["ModelOrigin"];
export type ConnectionSetupState = components["schemas"]["ConnectionSetupState"];
export type Precision = components["schemas"]["Precision"];
export type DownloadSizeOut = components["schemas"]["DownloadSizeOut"];
export type WeightDownload = components["schemas"]["WeightDownloadOut"];
export type IntegrityCheck = components["schemas"]["IntegrityCheckOut"];
export type WeightsCache = components["schemas"]["WeightsCacheOut"];
export type WeightsAvailability = components["schemas"]["WeightsAvailability"];

/**
 * Whether this connection's weights are usable from the shared cache now.
 *
 * `setup_state` records that a workspace set the connection up; `weights_cache`
 * is what the cache on the server holds of it at this read. A `ready` row whose
 * cache was evicted or damaged is not usable until it is set up again. `null`
 * means the server could not look (an HTTP connection, or no local runtime), and
 * the setup state stands alone.
 */
export function isUsable(connection: Connection): boolean {
  if (connection.setup_state !== "ready") return false;
  const cache = connection.weights_cache ?? null;
  return cache === null || cache.status === "available";
}

/**
 * The model a tool opens on. A remembered choice is honoured only while it is
 * still offered; one that is not yields `undefined`, never another model, so the
 * person picks again (#1657). With nothing remembered: the first, in the list's
 * own order, whose weights are actually on this machine or that is reached over
 * the network; a connection whose cache holds no bytes (a placeholder runtime)
 * only when nothing else is offered.
 */
export function defaultModel(models: readonly Connection[], preferredId?: string | null): Connection | undefined {
  if (preferredId != null) return models.find((row) => row.id === preferredId);
  return models.find((row) => (row.weights_cache?.bytes_cached ?? 1) > 0) ?? models[0];
}

/** A download request: plain, or the explicit repair of files a check found damaged. */
export interface DownloadRequest {
  readonly connectionId: string;
  readonly repair?: boolean;
}

/**
 * Whether a run has not finished yet.
 *
 * Named for the *live* states rather than for the settled ones, which is the
 * opposite of `usePollingQuery`'s rule and is deliberate: there, the terminal
 * states are the enumerated ones and a predicate written the other way round
 * would silently keep polling something added later. Here the live pair is what
 * the domain enumerates — a job is `queued` then `running` and everything else is
 * an ending — so this is the set that cannot grow without a kernel change.
 */
export function isLive(run: { readonly state: string } | null | undefined): boolean {
  return run?.state === "queued" || run?.state === "running";
}

/** Whether anything the server owns is working on this connection right now. */
export function isBusy(connection: Connection): boolean {
  return isLive(connection.download) || isLive(connection.integrity_check);
}

/**
 * How often the connection list is re-read while a run is in flight.
 *
 * The same two seconds `DEFAULT_POLL_MS` uses, and for its stated reason: under
 * the threshold where a person decides nothing is happening, and slow enough not
 * to compete with the work being measured. The worker writes progress at most
 * twice this often, so a faster poll would read the same number twice.
 */
export const CONNECTION_POLL_MS = 2_000;

export const inferenceKeys = {
  connections: () => ["inference", "connections"] as const,
  /**
   * A published revision's size, keyed on the pair that identifies it.
   *
   * Under the same root as the connections so that one prefix clears everything
   * inference-shaped, and keyed on both halves because a size is a fact about a
   * revision — a key naming only the model would serve one revision's number
   * under another's name.
   */
  size: (modelId: string, revision: string) => ["inference", "size", modelId, revision] as const,
  /**
   * What this build can run, which is a property of the installation.
   *
   * Under the same root as the connections so one prefix clears everything
   * inference-shaped, and unkeyed because there is one answer per server.
   */
  providers: () => ["inference", "providers"] as const,
};

/**
 * Every connection this workspace has, `ready` or not.
 *
 * Unfiltered on purpose: "none configured" and "one configured but its weights
 * are not here" are different sentences with different remedies, and a filtered
 * list would make them look identical.
 *
 * ## Why this polls, and only sometimes
 *
 * A weight download and an integrity check are both background jobs the server
 * owns, and the wire says how far each has got — so a screen showing one has to
 * re-read something. It re-reads *this*, because the connection is where both
 * live: nothing has to remember a job id, and a page that arrives mid-run sees it
 * on its first fetch. Recovery after a navigation, a reload or a fresh tab — or
 * arriving beside a terminal that started the run — is then a property of the
 * shape rather than a feature anybody wrote.
 *
 * The interval is a function of the answer, which is what stops it: `false` the
 * moment no row reports a live run of either kind, and `false` before the first
 * one lands.
 * That last part is where this departs from `usePollingQuery`, which keeps asking
 * when it has no data — the right rule for a job somebody is waiting on, and the
 * wrong one here, because this list is also the annotator's read and a broken
 * endpoint would be polled forever behind a screen that never asked for one.
 */
export function useConnections(enabled = true): UseQueryResult<ConnectionPage, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: inferenceKeys.connections(),
    enabled,
    queryFn: async () =>
      unwrap(await client.GET("/inference/connections", {}), checkListInferenceConnections),
    refetchInterval: (query) => {
      const page = query.state.data;
      if (page === undefined) return false;
      return page.items.some(isBusy) ? CONNECTION_POLL_MS : false;
    },
    // A download started and left to run is the ordinary way this is used, so a
    // backgrounded tab must not come back to a bar frozen where it was hidden.
    refetchIntervalInBackground: true,
  });
}

/** What configuring a connection needs. The kind decides which half is filled. */
export interface ConnectionInput {
  readonly name: string;
  readonly connectionType: ConnectionType;
  readonly modelId: string;
  readonly modelRevision: string;
  readonly device?: string | null;
  readonly precision?: Precision | null;
  readonly endpointUrl?: string | null;
  /**
   * `http` only: the name of the environment variable holding the endpoint's
   * credential — never the credential. On an edit the empty string clears it.
   */
  readonly credentialEnv?: string | null;
  /**
   * Which installed driver serves this connection.
   *
   * Read off the catalog entry the form picked, never worked out here: which
   * driver offers a checkpoint is the server's answer, and a client deriving it
   * from a model id would be guessing about an installation it cannot see.
   * `null` for a model typed by hand, which records none and resolves by the
   * model type its config declares.
   */
  readonly providerId?: string | null;
}

/** Configure a connection. Nothing is downloaded and nothing is contacted. */
export function useCreateConnection() {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: ConnectionInput): Promise<Connection> =>
      unwrap(
        await client.POST("/inference/connections", { body: createBodyOf(input) }),
        checkCreateInferenceConnection,
      ),
    onSuccess: () => queries.invalidateQueries({ queryKey: inferenceKeys.connections() }),
  });
}

/** Edit one. Omitted fields are left alone; the kind cannot change. */
export function useUpdateConnection() {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: ConnectionInput & { readonly id: string }): Promise<Connection> =>
      unwrap(
        await client.PATCH("/inference/connections/{connection_id}", {
          params: { path: { connection_id: input.id } },
          body: bodyOf(input),
        }),
        checkUpdateInferenceConnection,
      ),
    onSuccess: () => queries.invalidateQueries({ queryKey: inferenceKeys.connections() }),
  });
}

/** Remove one. Annotations keep the model provenance they recorded. */
export function useDeleteConnection() {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (connectionId: string) =>
      unwrap(
        await client.DELETE("/inference/connections/{connection_id}", {
          params: { path: { connection_id: connectionId } },
        }),
        checkDeleteInferenceConnection,
      ),
    onSuccess: () => queries.invalidateQueries({ queryKey: inferenceKeys.connections() }),
  });
}

/**
 * Fetch a local connection's weights, and answer at once with the job to poll.
 *
 * The list is invalidated on success even though nothing has finished yet: what
 * the 202 changes immediately is the connection's *declaration* — the download
 * is now running — and a stale `allowed_actions` is the cache-side twin of the
 * hand-mirror `ui-capabilities` bans. The row reaches `ready` when the job does,
 * which the screen observes by polling the job.
 */
export function useDownloadWeights() {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (request: string | DownloadRequest) => {
      const { connectionId, repair = false } =
        typeof request === "string" ? { connectionId: request } : request;
      return unwrap(
        await client.POST("/inference/connections/{connection_id}/download", {
          params: { path: { connection_id: connectionId }, query: repair ? { repair: true } : {} },
        }),
        checkDownloadConnectionWeights,
      );
    },
    onSuccess: () => queries.invalidateQueries({ queryKey: inferenceKeys.connections() }),
  });
}

/**
 * Re-read every cached file and prove it is undamaged, in a background job.
 *
 * A different question from `useDownloadWeights` over the same files, and the
 * one the row must not conflate: a download against a set-up connection proves
 * nothing is *missing* and answers from an index, while this proves nothing is
 * *damaged* and can only do so by reading every byte.
 *
 * The list is invalidated on the `202` for the download hook's reason — the
 * declaration changed the moment the check started — and again when the job
 * settles, which matters more here than it does there: a failed check has moved
 * the connection to `not_set_up` and swapped which actions it offers.
 */
export function useCheckIntegrity() {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (connectionId: string) =>
      unwrap(
        await client.POST("/inference/connections/{connection_id}/check-integrity", {
          params: { path: { connection_id: connectionId } },
        }),
        checkCheckConnectionIntegrity,
      ),
    onSuccess: () => queries.invalidateQueries({ queryKey: inferenceKeys.connections() }),
  });
}

/**
 * Ask an http connection's endpoint what it answers, and record the answer.
 *
 * Synchronous where the two above are jobs: one small request, answered with
 * the connection itself. The list is invalidated on success because the answer
 * changes `capabilities` — and with it which section of the screen the row
 * belongs under and which tools will offer it.
 */
export function useTestEndpoint() {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (connectionId: string) =>
      unwrap(
        await client.POST("/inference/connections/{connection_id}/test-endpoint", {
          params: { path: { connection_id: connectionId } },
        }),
        checkTestConnectionEndpoint,
      ),
    onSuccess: () => queries.invalidateQueries({ queryKey: inferenceKeys.connections() }),
  });
}

/**
 * Re-read every connection, because something that changes one has finished.
 *
 * The mutations above invalidate the list themselves; this is for the change
 * that does not arrive as a mutation's response. A weights download answers
 * `202` and finishes later, in a background job — and when it finishes it has
 * moved `setup_state` and, with it, what the row may be asked to do. Nothing
 * re-reads the list at that moment unless somebody says so, which is why the row
 * used to sit at `Not set up` until the page was reloaded.
 *
 * Lives here rather than beside the screen for this module's stated reason: the
 * list, its key and its invalidation are one fact, and a second spelling of the
 * key under a screen is how two callers come to disagree about what is stale.
 */
export function useRefreshConnections(): () => void {
  const queries = useQueryClient();
  return () => {
    void queries.invalidateQueries({ queryKey: inferenceKeys.connections() });
  };
}

/**
 * What fetching that revision would cost, read before anybody agrees to it.
 *
 * The number has to be on screen *before* the confirm, which is why
 * this is a query the form makes rather than something the create response
 * carries: by the time a connection exists the decision has been taken.
 *
 * `staleTime: Infinity` because a pinned revision is a fixed set of files, so
 * there is no event that could change the answer and nothing to invalidate it
 * against. `retry: false` because the two ways this fails — the extra is not
 * installed, the revision does not resolve — are both answered by *reading the
 * refusal*, and retrying a missing install three times only delays the sentence
 * that says what to do about it.
 */
export function useDownloadSize(
  modelId: string,
  revision: string,
  enabled = true,
): UseQueryResult<DownloadSizeOut, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: inferenceKeys.size(modelId, revision),
    enabled: enabled && modelId.trim() !== "" && revision.trim() !== "",
    staleTime: Infinity,
    retry: false,
    queryFn: async () =>
      unwrap(
        await client.GET("/inference/download-size", {
          params: { query: { model_id: modelId, model_revision: revision } },
        }),
        checkInferenceDownloadSize,
      ),
  });
}

/**
 * Which models the installation can run, and which it offers by name.
 *
 * `staleTime: Infinity` because the answer cannot change under a running server:
 * the registry keeps one scan for the life of the process, so a driver installed
 * while it runs is not seen until it restarts — and re-asking would produce the
 * same list at the cost of a request per dialog.
 *
 * `retry: false` for `useDownloadSize`'s reason, one route along. The ways this
 * fails are answered by *reading* the refusal, and retrying three times only
 * delays the sentence that says what to do. The field renders a retry control, so
 * a person who does want another attempt has one.
 *
 * The connection form reads it by *existing* only while its dialog is open. The
 * Models page asks once, and only while a local connection is listed, for the
 * machine's runtime decision per model; its poll of the connections never
 * re-asks.
 */
export function useProviders(enabled = true): UseQueryResult<ProviderPage, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: inferenceKeys.providers(),
    enabled,
    staleTime: Infinity,
    retry: false,
    queryFn: async () =>
      unwrap(await client.GET("/inference/providers", {}), checkListProviders),
  });
}

/**
 * One form's shape into the wire's, with the kind deciding which fields travel.
 *
 * The domain refuses a `local` connection carrying an `endpoint_url` and an
 * `http` one carrying a device — both halves, not just the required one — so
 * sending everything the form holds would turn a filled-in field somebody
 * switched away from into a 422 they cannot see the cause of.
 *
 * This is the edit body exactly; a create adds the kind on top.
 */
function bodyOf(input: ConnectionInput) {
  const local = input.connectionType === "local";
  return {
    name: input.name,
    model_id: input.modelId,
    model_revision: input.modelRevision,
    device: local ? (input.device ?? null) : null,
    precision: local ? (input.precision ?? null) : null,
    endpoint_url: local ? null : (input.endpointUrl ?? null),
    credential_env: local ? null : (input.credentialEnv ?? null),
    // Travels on both bodies. On a create it records the driver; on an edit
    // `null` means *leave this alone*, and the server clears a recorded driver
    // by itself when the model reference moves — so switching a connection to a
    // hand-typed model forgets its provider without the form asking.
    provider_id: input.providerId ?? null,
  };
}

/**
 * The create body: everything the edit sends, plus the kind.
 *
 * `ConnectionUpdate` does not declare `connection_type` — the kind is not
 * editable — and both request models refuse a field they do not declare, so the
 * two bodies cannot be one. Sending the kind on a PATCH is a 422 the form has
 * nothing useful to say about, since nobody asked to change it.
 */
function createBodyOf(input: ConnectionInput) {
  return { ...bodyOf(input), connection_type: input.connectionType };
}

/** What a suggest call needs beyond the points: whose asset, and through what. */
export interface SuggestInput {
  readonly projectId: string;
  readonly assetId: string;
  readonly connectionId: ClearedConnectionId;
  /** Every positive click so far, in placement order. */
  readonly positive: readonly (readonly [number, number])[];
  readonly negative: readonly (readonly [number, number])[];
  /**
   * The kinds this ask will accept, every one of them a kind the class admits.
   *
   * An answer in a kind the schema would refuse is a suggestion that cannot be
   * accepted, so the server narrows or answers nothing rather than proposing
   * something unusable. That bound is the class's; **which** of the class's kinds
   * to ask for is the caller's, because the server prefers a polygon whenever
   * both are named and would otherwise answer past the tool somebody is holding.
   * `suggestGeometriesFor` is where that choice is made once.
   */
  readonly allowedGeometries: readonly GeometryType[];
  /** Where the setting stands. Sent on every ask, echoed by every answer. */
  readonly adjustments: Adjustments;
  /** The class an accepted shape would carry, so the answer says whether it is already labeled. */
  readonly labelClass?: string;
}

/** Ask the model. Nothing is written and nothing is remembered. */
export function useSuggestRegion() {
  const client = useApiClient();
  return useMutation({
    mutationFn: async (input: SuggestInput): Promise<SuggestionOut> =>
      unwrap(
        await client.POST("/inference/suggest", {
          body: {
            project_id: input.projectId,
            asset_id: input.assetId,
            connection_id: input.connectionId,
            positive: input.positive.map(([x, y]) => ({ x, y })),
            negative: input.negative.map(([x, y]) => ({ x, y })),
            allowed_geometries: [...input.allowedGeometries],
            tolerance: input.adjustments.tolerance,
            ...(input.labelClass === undefined ? {} : { label_class: input.labelClass }),
          } as never,
        }),
        checkSuggestRegion,
      ),
  });
}

/** What a detect call needs: whose asset, which class, and through what. */
export interface DetectInput {
  readonly projectId: string;
  readonly assetId: string;
  readonly connectionId: ClearedConnectionId;
  readonly labelClass: string;
  /** The class's own kinds; candidates come back only in those the model draws. */
  readonly allowedGeometries: readonly GeometryType[];
  readonly minimumConfidence: number;
  /** Omitted asks for the class by its own name. */
  readonly phrase?: string;
}

/** Ask a text-detection model for every instance of one class. Nothing is written. */
export function useDetectInstances() {
  const client = useApiClient();
  return useMutation({
    mutationFn: async (input: DetectInput): Promise<DetectionOut> =>
      unwrap(
        await client.POST("/inference/detect", {
          body: {
            project_id: input.projectId,
            asset_id: input.assetId,
            connection_id: input.connectionId,
            label_class: input.labelClass,
            allowed_geometries: [...input.allowedGeometries],
            minimum_confidence: input.minimumConfidence,
            ...(input.phrase === undefined ? {} : { phrase: input.phrase }),
          } as never,
        }),
        checkDetectInstances,
      ),
  });
}

export type ProposalSet = components["schemas"]["ProposalSetOut"];
export type Proposal = components["schemas"]["ProposalOut"];
export type ProposalAcceptance = components["schemas"]["ProposalAcceptanceOut"];

/** What the detect-and-outline ask needs: the class, and the two stages' connections. */
export interface ProposeInput {
  readonly jobId: string;
  readonly assetId: string;
  readonly detectorId: ClearedConnectionId;
  readonly segmenterId: ClearedConnectionId;
  readonly labelClass: string;
  /** The detector's floor; the segmenter keeps its own. */
  readonly minimumConfidence: number;
}

/** What an automatic proposal ask needs: one model, or a detector and the segmenter outlining its finds. */
export interface ProposeAnnotationsInput {
  readonly jobId: string;
  readonly assetId: string;
  readonly connectionId: ClearedConnectionId;
  readonly segmenterConnectionId: ClearedConnectionId | null;
  /** A pose model prompted with each box `connectionId` finds; never sent with a segmenter. */
  readonly poseConnectionId?: ClearedConnectionId | null;
  readonly task: string | null;
  readonly classGeometries: Readonly<Record<string, readonly GeometryType[]>>;
  readonly minimumConfidence: number | null;
  /** Aborting it cancels the request; the mutation then rejects and its answer never arrives. */
  readonly signal?: AbortSignal;
}

/** Ask what a model would label on one asset of a job, under the pinned schema. Nothing is written. */
export function useProposeAnnotations() {
  const client = useApiClient();
  return useMutation({
    mutationFn: async (input: ProposeAnnotationsInput): Promise<ProposalSet> =>
      unwrap(
        await client.POST("/jobs/{job_id}/assets/{asset_id}/proposals", {
          params: { path: { job_id: input.jobId, asset_id: input.assetId } },
          body: {
            connection_id: input.connectionId,
            class_geometries: Object.fromEntries(
              Object.entries(input.classGeometries).map(([name, shapes]) => [name, [...shapes]]),
            ),
            ...(input.segmenterConnectionId === null ? {} : { segmenter_connection_id: input.segmenterConnectionId }),
            ...(input.poseConnectionId == null ? {} : { pose_connection_id: input.poseConnectionId }),
            ...(input.task === null ? {} : { task: input.task }),
            ...(input.minimumConfidence === null ? {} : { minimum_confidence: input.minimumConfidence }),
          },
          ...(input.signal === undefined ? {} : { signal: input.signal }),
        }),
        checkProposeAnnotations,
      ),
  });
}

/** Ask a detector to find a class and a segmenter to outline each find. Nothing is written. */
export function useProposeOutlines() {
  const client = useApiClient();
  return useMutation({
    mutationFn: async (input: ProposeInput): Promise<ProposalSet> =>
      unwrap(
        await client.POST("/jobs/{job_id}/assets/{asset_id}/proposals", {
          params: { path: { job_id: input.jobId, asset_id: input.assetId } },
          body: {
            connection_id: input.detectorId,
            segmenter_connection_id: input.segmenterId,
            classes: [input.labelClass],
            class_geometries: { [input.labelClass]: ["polygon"] },
            minimum_confidence: input.minimumConfidence,
          },
        }),
        checkProposeAnnotations,
      ),
  });
}

/**
 * Why the suggest tool cannot run *yet*, when it cannot. `null` when it can.
 *
 * `checking` is one of them deliberately. The list is only fetched once the tool
 * is armed — a job that never suggests makes no inference request at all — so
 * there is a real moment where the answer is not known, and a click landing in it
 * must be told something rather than vanishing. Four states, one union, so the
 * panel's copy is total over them. `pick-model` is the one that is not about the
 * workspace: models are ready, but the one remembered for this project is not
 * among them, and another is never put in its place.
 */
export type SuggestBlocker = "checking" | "no-connections" | "not-ready" | "not-capable" | "pick-model";

/**
 * The prompt a click needs, which is the whole of what this tool is.
 *
 * Read off the connection's `offers` rather than guessed from a model id or
 * inferred from a setup state: the server declares what each model answers, and a
 * client that re-derived it would be guessing about weights it has never seen.
 */
export const SUGGEST_CAPABILITY = "point_suggest" as const;

/** The connection a click goes through, the alternatives, and why there is none. */
export interface UsableConnection {
  /** Where to send a click, or `null` when there is nowhere to send one. */
  readonly connection: Connection | null;
  /**
   * Every connection this tool *could* go through, in the list's own order.
   *
   * What a chooser renders. One candidate is the common case and needs no
   * control at all; the array is still returned so the caller decides that,
   * rather than this function deciding it by returning `null`.
   */
  readonly candidates: readonly Connection[];
  readonly blocker: SuggestBlocker | null;
}

/**
 * The connection a click should go through, and why there is none.
 *
 * One function rather than two, because the answers are exclusive and the panel
 * needs whichever it is: a `connection` to send to, or a `blocker` to explain.
 *
 * ## Ready is not enough, and that was a shipped bug
 *
 * This used to be `find(row => row.setup_state === "ready")`. A workspace whose
 * one ready connection answers text prompts therefore sent every point-prompt
 * click to it, and the server refused each one truthfully — a tool offered where
 * it could never work, one refusal at a time. Being ready says the files are
 * here; it says nothing about what kind of model they are.
 *
 * ## The order of the two refusals
 *
 * `not-ready` outranks `not-capable`, because an undownloaded connection has no
 * capability *yet* — nothing has read its config. Asking about capability first
 * would tell somebody their SAM connection is the wrong kind of model when the
 * truth is that its weights have not arrived.
 *
 * `preferredId` is a remembered choice: while it is a candidate it is used, and
 * once it is not the answer is `pick-model` rather than another candidate.
 */
export function usableConnection(
  connections: readonly Connection[] | undefined,
  preferredId?: string | null,
  capability: Connection["capabilities"][number] = SUGGEST_CAPABILITY,
): UsableConnection {
  if (connections === undefined) return { connection: null, candidates: [], blocker: "checking" };
  if (connections.length === 0)
    return { connection: null, candidates: [], blocker: "no-connections" };
  const ready = connections.filter(isUsable);
  if (ready.length === 0) return { connection: null, candidates: [], blocker: "not-ready" };
  const candidates = modelsFor(ready, { prompt: capability });
  if (candidates.length === 0) return { connection: null, candidates: [], blocker: "not-capable" };
  const connection = defaultModel(candidates, preferredId);
  return connection === undefined
    ? { connection: null, candidates, blocker: "pick-model" }
    : { connection, candidates, blocker: null };
}

/** The capability the outline stage of Detect and outline needs: a model asked with a box. */
export const BOX_CAPABILITY = "box_suggest" as const;

/** The capability Detect all needs: a model asked in words that answers every instance. */
export const DETECT_CAPABILITY = "text_detect" as const;

/**
 * Why Detect all cannot run for this class. `usableConnection`'s four, plus
 * `no-shape`: a detection model is ready, but none of them draws a shape the
 * class admits — a box-only model and a polygon-only class.
 */
export type DetectBlocker = SuggestBlocker | "no-shape";

/** The connection Detect all goes through, or why there is none. */
export interface UsableDetectConnection {
  readonly connection: Connection | null;
  readonly blocker: DetectBlocker | null;
}

/**
 * The ready text-detection connection Detect all goes through for this class,
 * with `usableConnection`'s order of refusals ahead of the shape one.
 *
 * `preferredId` is the detector somebody picked in the suggest bar's model list.
 * Like the outline model's, one that is gone, not ready, or draws nothing this
 * class holds is never replaced by another: Detect all waits for a new pick.
 */
export function usableDetectConnection(
  connections: readonly Connection[] | undefined,
  kinds: readonly GeometryType[],
  preferredId?: string | null,
): UsableDetectConnection {
  const usable = usableConnection(connections, null, DETECT_CAPABILITY);
  if (usable.blocker !== null) return { connection: null, blocker: usable.blocker };
  const fitting = modelsFor(usable.candidates, { prompt: DETECT_CAPABILITY, geometries: kinds });
  if (fitting.length === 0) return { connection: null, blocker: "no-shape" };
  const fits = defaultModel(fitting, preferredId);
  return fits === undefined ? { connection: null, blocker: "pick-model" } : { connection: fits, blocker: null };
}



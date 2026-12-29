/**
 * One open frame: the document somebody is editing, and what the server holds
 * of it.
 *
 * ## Why this exists: a save must never take back work made while it ran
 *
 * The page used to rebuild its store from the annotation query every time that
 * query answered something new — and every save answers something new, because
 * the kernel mints its own ids and the page refetched to learn them. That was
 * harmless while a save only happened when somebody pressed a button and then
 * left the frame. With autosave it is not: a save sent at 10.0s and answered at
 * 10.4s would rebuild the document from the server's copy of the 10.0s state, and
 * the box drawn at 10.2s would vanish. It also threw the undo history away on
 * every save, which an autosave every second or two would have made useless.
 *
 * So the store is built **once** per frame, from the first read, and nothing a
 * read answers later rebuilds it while it holds work. What changes after a save
 * is this object's record of the server (`server`) and which local id the server
 * knows by which of its own (`minted`) — both taken from the kernel's own answer
 * to the save (`settledSave`), never from a refetch that might have been issued
 * before the save landed. The next plan is the document against that record, so
 * a shape drawn while a save was out is simply the next save's work.
 *
 * A save is up to three requests, and the record follows each one: the request
 * about to leave is noted (`sending`), and its answer folded in (`saved`) before
 * the next is sent. One that failed stays noted in `unanswered`, whether it was
 * refused or its reply was lost, because only a read tells the two apart for
 * certain: until the frame is read again (`confirm`), the record may be wrong
 * about it and the frame does not count as saved.
 *
 * ## A label edited here and deleted elsewhere is the person's to settle
 *
 * When that read shows an edited label is gone, storing it again would undo
 * somebody else's deletion and dropping it would lose the edit, so neither is
 * done here. Its local id joins `deletedElsewhere`, the plan leaves it out while
 * the rest of the frame saves, and it stays undecided until the person drops it
 * (`dropDeleted`) or has it stored again (`restoreDeleted`).
 *
 * ## When a read is taken in
 *
 * `receive` is told every answer the annotation query gives, and takes one in —
 * rebuilding the store from it — only when three things are all true at the
 * moment it arrives: the page holds no unsaved work, no save is out, and no
 * gesture or suggestion is in progress. That is the one state in which there is
 * nothing a rebuild could take back. It is also exactly the state a stale cached
 * read is corrected in: returning to a frame shows the cache at once, and the
 * fresh read a moment later replaces it. A read that arrives while somebody is
 * working is left until they stop, and taken in then only if this page's record
 * has not moved since: what this page writes is a diff against what it knows the
 * server holds, so a row somebody else added is never deleted from here and a row
 * they changed is overwritten only if it is edited here too.
 *
 * ## A scan holds two documents
 *
 * A point-cloud asset is edited in two stores: the image document (a scan's
 * whole-scan tags and 2D-shaped labels, when it has any) and the scan document,
 * which holds its cuboids. Both are built here, from the same read, and both
 * are rebuilt by the same rules — so a save of a cuboid is kept exactly like a
 * save of a box. The two plans are disjoint by geometry and travel as one;
 * `minted` maps local ids from either, since a local id is unique across both.
 *
 * An image's raster masks are a third document of the same kind: built and
 * rebuilt with the others, planned by `planMaskSave`, sent in the same save.
 * Its poses (keypoints annotations) are a fourth, planned by `planPoseSave`.
 *
 * ## Plain TypeScript with a subscription
 *
 * The rules are a handful of moves on three values, and they have to be
 * readable at the moment a save is sent, not at the last render — a save queued
 * behind another must plan against the record the first one left. So the state
 * lives here, behind `subscribe` / `getSnapshot` (`useSyncExternalStore`'s
 * contract, the same shape `AnnotatorStore` has), and the page renders from it.
 */

import {
  AnnotatorStore,
  documentCommand,
  documentFromWire,
  maskDocumentFromWire,
  parseAssetDescriptor,
  poseDocumentFromWire,
  removeAnnotationsCommand,
  removeMaskAnnotationsCommand,
  removePoseAnnotationsCommand,
  removeScanAnnotations,
  scanDocumentFromWire,
  type AssetDescriptor,
  type MaskDocument,
  type PoseDocument,
  type ScanDocument,
} from "@visionset/annotator";

import {
  confirmedSave,
  mergePlans,
  planMaskSave,
  planPoseSave,
  planSave,
  planScanSave,
  sameAnnotations,
  settledSave,
  type PlannedAnnotation,
  type SavePlan,
  type SaveResult,
  type WireAnnotation,
} from "./jobQueries";

/** What the page renders from. One identity per change. */
export interface FrameState {
  /** The document and its history. Replaced only by `receive` and `repin`. */
  readonly store: AnnotatorStore;
  /** A scan's cuboids, in their own store; `null` on an image. Replaced with `store`. */
  readonly scanStore: AnnotatorStore<ScanDocument> | null;
  /** An image's raster masks, in their own store and history; `null` on a scan. Replaced with `store`. */
  readonly maskStore: AnnotatorStore<MaskDocument> | null;
  /** An image's poses, in their own store and history; `null` on a scan. Replaced with `store`. */
  readonly poseStore: AnnotatorStore<PoseDocument> | null;
  /** The frame's rows as the server holds them, as far as this page knows. */
  readonly server: readonly WireAnnotation[];
  /** Local id → the server's id, for each shape created here and stored. */
  readonly minted: ReadonlyMap<string, string>;
  /** The request sent that has no good answer: still out, or failed. `null` when there is none. */
  readonly unanswered: SavePlan<PlannedAnnotation> | null;
  /** Local ids of labels edited here that the server no longer has: neither saved nor dropped until the person says. */
  readonly deletedElsewhere: ReadonlySet<string>;
}

const NONE_DELETED: ReadonlySet<string> = new Set();

/** The labels still drawn here whose fate the person has to choose. */
export function undecidedLabels(
  deletedElsewhere: ReadonlySet<string>,
  ...documents: readonly ({ readonly annotations: ReadonlyMap<string, PlannedAnnotation> } | null)[]
): readonly PlannedAnnotation[] {
  if (deletedElsewhere.size === 0) return [];
  return documents.flatMap((one) =>
    [...(one?.annotations.values() ?? [])].filter((annotation) => deletedElsewhere.has(annotation.id)),
  );
}

/** The plan without the labels still to be decided: the record lacks them, so they would read as new. */
export function withoutUndecided(
  plan: SavePlan<PlannedAnnotation>,
  deletedElsewhere: ReadonlySet<string>,
): SavePlan<PlannedAnnotation> {
  if (deletedElsewhere.size === 0) return plan;
  return { ...plan, created: plan.created.filter((one) => !deletedElsewhere.has(one.id)) };
}

function storeOf(asset: AssetDescriptor, schema: unknown, annotations: readonly unknown[]): AnnotatorStore {
  return new AnnotatorStore(documentFromWire({ asset, schema, annotations }));
}

function scanStoreOf(
  asset: AssetDescriptor,
  schema: unknown,
  annotations: readonly unknown[],
): AnnotatorStore<ScanDocument> | null {
  return asset.modality === "point_cloud"
    ? new AnnotatorStore<ScanDocument>(scanDocumentFromWire({ asset, schema, annotations }))
    : null;
}

/**
 * What one mask history may keep, in counts characters: each step holds the
 * counts it wrote, so this bounds raster history rather than a number of
 * strokes. A JavaScript string keeps a character in two bytes, so this is
 * 64 MiB of strings.
 */
export const MASK_HISTORY_CHARACTERS = 32 * 1024 * 1024;

function maskStoreOf(
  asset: AssetDescriptor,
  schema: unknown,
  annotations: readonly unknown[],
): AnnotatorStore<MaskDocument> | null {
  return asset.modality === "point_cloud"
    ? null
    : new AnnotatorStore<MaskDocument>(maskDocumentFromWire({ asset, schema, annotations }), undefined, {
        maxCost: MASK_HISTORY_CHARACTERS,
      });
}

function poseStoreOf(
  asset: AssetDescriptor,
  schema: unknown,
  annotations: readonly unknown[],
): AnnotatorStore<PoseDocument> | null {
  return asset.modality === "point_cloud"
    ? null
    : new AnnotatorStore<PoseDocument>(poseDocumentFromWire({ asset, schema, annotations }));
}

/** Every store, from one read or one document's worth of annotations. */
function storesOf(
  asset: AssetDescriptor,
  schema: unknown,
  annotations: readonly unknown[],
): Pick<FrameState, "store" | "scanStore" | "maskStore" | "poseStore"> {
  return {
    store: storeOf(asset, schema, annotations),
    scanStore: scanStoreOf(asset, schema, annotations),
    maskStore: maskStoreOf(asset, schema, annotations),
    poseStore: poseStoreOf(asset, schema, annotations),
  };
}

export class FrameSession {
  private state: FrameState;
  /** The last read `receive` was told about, taken in or not. */
  private seen: readonly WireAnnotation[];
  /** `seen` arrived while somebody was working, and the record has not moved since. */
  private waiting = false;
  private schema: unknown;
  private readonly listeners = new Set<() => void>();

  constructor(asset: unknown, schema: unknown, loaded: readonly WireAnnotation[]) {
    this.schema = schema;
    this.seen = loaded;
    this.state = {
      ...storesOf(parseAssetDescriptor(asset), schema, loaded),
      server: loaded,
      minted: new Map(),
      unanswered: null,
      deletedElsewhere: NONE_DELETED,
    };
  }

  readonly subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };

  readonly getSnapshot = (): FrameState => this.state;

  /** What a save sent now would carry — read live, never from a render. */
  plan(): SavePlan<PlannedAnnotation> {
    const { store, scanStore, maskStore, poseStore, server, minted, deletedElsewhere } = this.state;
    return withoutUndecided(
      mergePlans(
        planSave(store.document, server, minted),
        ...(scanStore === null ? [] : [planScanSave(scanStore.document, server, minted)]),
        ...(maskStore === null ? [] : [planMaskSave(maskStore.document, server, minted)]),
        ...(poseStore === null ? [] : [planPoseSave(poseStore.document, server, minted)]),
      ),
      deletedElsewhere,
    );
  }

  /** The labels the person has yet to drop or store again — read live, like `plan`. */
  undecided(): readonly PlannedAnnotation[] {
    const { store, scanStore, maskStore, poseStore, deletedElsewhere } = this.state;
    return undecidedLabels(
      deletedElsewhere,
      store.document,
      scanStore?.document ?? null,
      maskStore?.document ?? null,
      poseStore?.document ?? null,
    );
  }

  /** Accept the deletion: the labels leave the frame as one undoable step in each history, and an undo asks again. */
  dropDeleted(): void {
    const ids = this.undecided().map((one) => one.id);
    const { store, scanStore, maskStore, poseStore } = this.state;
    const held = (annotations: ReadonlyMap<string, unknown>): string[] => ids.filter((id) => annotations.has(id));
    store.execute(removeAnnotationsCommand(held(store.document.annotations)));
    scanStore?.execute(
      documentCommand<ScanDocument>("delete", (document) =>
        removeScanAnnotations(document, held(document.annotations)),
      ),
    );
    maskStore?.execute(removeMaskAnnotationsCommand(held(maskStore.document.annotations)));
    poseStore?.execute(removePoseAnnotationsCommand(held(poseStore.document.annotations)));
  }

  /** Keep the edits: the next save stores the labels as new ones. */
  restoreDeleted(): void {
    const restored = new Set(this.undecided().map((one) => one.id));
    this.set({
      ...this.state,
      deletedElsewhere: new Set([...this.state.deletedElsewhere].filter((id) => !restored.has(id))),
    });
  }

  /** One request of a save is about to leave. */
  sending(step: SavePlan<PlannedAnnotation>): void {
    this.waiting = false;
    this.set({ ...this.state, unanswered: step });
  }

  /** It landed: the server holds what it answered. The document is untouched. */
  saved(step: SavePlan<PlannedAnnotation>, result: SaveResult): void {
    this.waiting = false;
    const { server, minted } = settledSave(this.state.server, this.state.minted, step, result);
    this.set({ ...this.state, server, minted, unanswered: null });
  }

  /**
   * The frame's rows, read after the unanswered request: what it stored joins the
   * record as if it had been answered, and is returned. A label it edited that is
   * no longer there is left to the person. The document is untouched.
   */
  confirm(rows: readonly WireAnnotation[]): {
    readonly created: readonly PlannedAnnotation[];
    readonly stored: readonly WireAnnotation[];
  } {
    const { server, minted, unanswered } = this.state;
    if (unanswered === null) return { created: [], stored: [] };
    const { plan, result, gone } = confirmedSave(server, minted, unanswered, rows);
    this.saved(plan, result);
    if (gone.length > 0) {
      const lost = new Set(gone);
      const local = [...minted].flatMap(([id, serverId]) => (lost.delete(serverId) ? [id] : []));
      this.set({ ...this.state, deletedElsewhere: new Set([...this.state.deletedElsewhere, ...local, ...lost]) });
    }
    return { created: plan.created, stored: result.created };
  }

  /**
   * Rows the server stored on a path other than this page's save — a proposal
   * accepted through its own endpoint. Added to the record, so the next plan
   * reads them as stored rather than as something to create or delete.
   */
  adopt(rows: readonly WireAnnotation[]): void {
    const known = new Set(this.state.server.map((one) => one.id));
    const fresh = rows.filter((one) => !known.has(one.id));
    if (fresh.length === 0) return;
    this.waiting = false;
    this.set({ ...this.state, server: [...this.state.server, ...fresh] });
  }

  /**
   * Rows deleted on a path other than this page's save — an acceptance undone.
   * Dropped from the record and from the frame on screen. When `quiet` the frame
   * is rebuilt from the record, as `receive` would; otherwise it is rebuilt from
   * its own documents without those rows, as `repin` does, so other unsaved work
   * stays and the next plan neither patches a row that is gone nor creates it
   * again. Either way the history goes, since its entries may name those rows.
   */
  forget(ids: readonly string[], quiet: boolean): void {
    const gone = new Set(ids);
    if (!this.state.server.some((one) => gone.has(one.id))) return;
    this.waiting = false;
    const server = this.state.server.filter((one) => !gone.has(one.id));
    const { asset } = this.state.store.document;
    if (quiet) {
      this.set({
        ...storesOf(asset, this.schema, server),
        server,
        minted: new Map(),
        unanswered: null,
        deletedElsewhere: NONE_DELETED,
      });
      return;
    }
    const kept = (annotations: ReadonlyMap<string, unknown> | undefined): unknown[] =>
      [...(annotations?.entries() ?? [])].flatMap(([id, one]) => (gone.has(id) ? [] : [one]));
    this.set({
      ...this.state,
      store: storeOf(asset, this.schema, kept(this.state.store.document.annotations)),
      scanStore: scanStoreOf(asset, this.schema, kept(this.state.scanStore?.document.annotations)),
      maskStore: maskStoreOf(asset, this.schema, kept(this.state.maskStore?.document.annotations)),
      poseStore: poseStoreOf(asset, this.schema, kept(this.state.poseStore?.document.annotations)),
      server,
    });
  }

  /**
   * The annotation query answered.
   *
   * Taken in only when `quiet` — no unsaved work, no save out, nothing in
   * progress on the canvas — and only when it says something this page does not
   * already know. One that arrives at any other moment is judged again when the
   * frame falls quiet, unless a request has moved the record since: then it may
   * describe the server before that request, and is never taken in.
   */
  receive(loaded: readonly WireAnnotation[], quiet: boolean): void {
    if (loaded === this.seen && !(quiet && this.waiting)) return;
    this.seen = loaded;
    this.waiting = !quiet;
    if (!quiet || sameAnnotations(loaded, this.state.server)) return;
    this.set({
      ...storesOf(this.state.store.document.asset, this.schema, loaded),
      server: loaded,
      minted: new Map(),
      unanswered: null,
      deletedElsewhere: NONE_DELETED,
    });
  }

  /**
   * The batch's pin moved under an open frame. The document is rebuilt against
   * the new schema from its own current annotations — never from a read — so
   * nothing unsaved is lost; only the history goes, since its entries were judged
   * against the old contract.
   */
  repin(schema: unknown): void {
    if (schema === this.schema) return;
    this.schema = schema;
    const { document } = this.state.store;
    const scanAnnotations = [...(this.state.scanStore?.document.annotations.values() ?? [])];
    const masks = [...(this.state.maskStore?.document.annotations.values() ?? [])];
    const poses = [...(this.state.poseStore?.document.annotations.values() ?? [])];
    this.set({
      ...this.state,
      store: storeOf(document.asset, schema, [...document.annotations.values()]),
      scanStore: scanStoreOf(document.asset, schema, scanAnnotations),
      maskStore: maskStoreOf(document.asset, schema, masks),
      poseStore: poseStoreOf(document.asset, schema, poses),
    });
  }

  private set(next: FrameState): void {
    this.state = next;
    for (const listener of [...this.listeners]) listener();
  }
}

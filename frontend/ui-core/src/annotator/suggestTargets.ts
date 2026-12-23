/** Which suggestion target the editor may ask: the stored preference, and what this browser can run. */

import { useCallback, useEffect, useState, useSyncExternalStore } from "react";

import { readPref, writePref } from "../data/prefs";
import type {
  ActiveSuggestionTarget,
  BrowserModelAcquisition,
  BrowserModelCatalogEntry,
  BrowserSuggestionTarget,
  VisionSetBrowserInferenceRuntime,
} from "../inference/browserPort.js";

export type StoredSuggestTarget = { readonly kind: "server" } | { readonly kind: "browser"; readonly targetId: string };

/** Where a project's browser-or-server choice is remembered, apart from its server model. */
function suggestTargetKey(projectId: string): string {
  return `suggest.target.${projectId}`;
}

export function readStoredSuggestTarget(projectId: string): StoredSuggestTarget {
  const raw = readPref(suggestTargetKey(projectId));
  if (raw !== null && raw.startsWith("browser:")) {
    return { kind: "browser", targetId: raw.slice("browser:".length) };
  }
  return { kind: "server" };
}

export function writeStoredSuggestTarget(projectId: string, target: ActiveSuggestionTarget): void {
  writePref(suggestTargetKey(projectId), target.kind === "browser" ? `browser:${target.targetId}` : "server");
}

/**
 * Reconciles the asynchronously resolved target list with the catalog's synchronous
 * lifecycle snapshot. Removal and corruption invalidate an executor before the next
 * `listTargets()` promise settles, so a target is answerable only while both views say ready.
 */
export function readyBrowserTargets(
  browserTargets: readonly BrowserSuggestionTarget[] | undefined,
  browserModels: readonly BrowserModelCatalogEntry[],
): readonly BrowserSuggestionTarget[] | undefined {
  if (browserTargets === undefined) return browserTargets;
  const readyIds = new Set(browserModels.filter((entry) => entry.state === "ready").map((entry) => entry.id));
  return browserTargets.filter((target) => readyIds.has(target.id));
}

/** While a refresh is out the last list still answers, unless a model became ready since. */
function catalogAnswerable(
  targets: readonly BrowserSuggestionTarget[] | undefined,
  last: readonly BrowserSuggestionTarget[] | undefined,
  models: readonly BrowserModelCatalogEntry[],
): readonly BrowserSuggestionTarget[] | undefined {
  if (targets !== undefined) return readyBrowserTargets(targets, models);
  const newlyReady = models.some((entry) => entry.state === "ready" && last?.some((one) => one.id === entry.id) !== true);
  return newlyReady ? undefined : readyBrowserTargets(last, models);
}

/** The last settled `listTargets()`. A refresh keeps it, so nothing decided from it flickers while one is out. */
interface Listing {
  readonly runtime: VisionSetBrowserInferenceRuntime;
  readonly targets: readonly BrowserSuggestionTarget[];
  readonly failed: boolean;
}

export interface BrowserTargets {
  /** The targets a click can ask now; `undefined` while that is being read. */
  readonly answerable: readonly BrowserSuggestionTarget[] | undefined;
  readonly models: readonly BrowserModelCatalogEntry[];
  readonly acquisitions: readonly BrowserModelAcquisition[] | undefined;
  /** Why Browser cannot be chosen, or `null`. */
  readonly unavailable: string | null;
  /** Whether a remembered target cannot be asked here, so a person has to choose again. */
  readonly isGone: (targetId: string) => boolean;
  readonly refresh: () => void;
}

export const NO_BROWSER_MODEL = "No model can run in this browser yet.";
export const BROWSER_READING = "Checking this browser…";
export const BROWSER_UNREAD = "What this browser can run could not be read. Reload the page to try again.";

const NO_MODELS: readonly BrowserModelCatalogEntry[] = Object.freeze([]);
const noModels = (): readonly BrowserModelCatalogEntry[] => NO_MODELS;
const subscribeToNothing = () => () => {};

export function useBrowserTargets(runtime: VisionSetBrowserInferenceRuntime | null): BrowserTargets {
  const catalog = runtime?.modelCatalog;
  const models = useSyncExternalStore(
    catalog?.subscribe ?? subscribeToNothing,
    catalog?.snapshot ?? noModels,
    catalog?.snapshot ?? noModels,
  );
  const [refreshes, setRefreshes] = useState(0);
  const [targets, setTargets] = useState<readonly BrowserSuggestionTarget[] | undefined>(undefined);
  const [settled, setSettled] = useState<Listing | null>(null);
  const listing = settled?.runtime === runtime ? settled : null;

  useEffect(() => {
    if (runtime === null) return;
    let cancelled = false;
    setTargets(undefined);
    runtime.listTargets().then(
      (listed) => {
        if (cancelled) return;
        setTargets(listed);
        setSettled({ runtime, targets: listed, failed: false });
      },
      () => {
        if (cancelled) return;
        setTargets([]);
        setSettled({ runtime, targets: [], failed: true });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [runtime, refreshes, models]);

  const acquisitions = runtime?.listAcquisitions?.();
  const reason = runtime?.unavailableReason?.() ?? null;
  const offered = new Set([...(listing?.targets ?? []), ...models, ...(acquisitions ?? [])].map((one) => one.id));
  const nothing = listing === null ? BROWSER_READING : listing.failed ? BROWSER_UNREAD : NO_BROWSER_MODEL;

  return {
    answerable: catalog === undefined ? targets : catalogAnswerable(targets, listing?.targets, models),
    models,
    acquisitions,
    unavailable: reason ?? (runtime !== null && offered.size === 0 ? nothing : null),
    isGone: (targetId) => {
      if (runtime === null) return false;
      if (reason !== null) return true;
      if (listing === null) return false;
      return listing.failed || (!offered.has(targetId) && catalog?.isKnown(targetId) !== true);
    },
    refresh: useCallback(() => setRefreshes((count) => count + 1), []),
  };
}

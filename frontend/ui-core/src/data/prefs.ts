/**
 * View preferences — the ones a person sets on a screen and expects to find again.
 *
 * ## Why this is `localStorage`
 *
 * A preference is not a credential: losing it costs a viewer one re-adjustment —
 * they widen the thumbnails again — not a re-authentication. So per-viewer storage
 * is the right place for it on its own terms, and no host needs to be involved in
 * keeping it.
 *
 * ## The guard is a probe write, not a presence check
 *
 * **Web storage throws rather than returning null when a browser refuses it** —
 * Safari in private browsing, and any embedding with storage partitioned off. An
 * uncaught throw here happens during the first render of a screen, before an error
 * boundary exists, and shows a blank page. Presence is not availability, so the
 * check is a probe write.
 *
 * The fallback is an in-memory map: the preference degrades to "until you
 * reload" instead of to "the screen is white".
 */

/** Namespaced, so a page sharing an origin cannot collide with us. */
const PREFIX = "visionset.prefs.";

/** The fallback when the browser refuses storage. Module-scoped, per load. */
const inMemory = new Map<string, string>();

function storage(): Storage | null {
  try {
    const probe = globalThis.localStorage;
    probe.setItem(`${PREFIX}probe`, "1");
    probe.removeItem(`${PREFIX}probe`);
    return probe;
  } catch {
    return null;
  }
}

export function readPref(key: string): string | null {
  const store = storage();
  if (store === null) return inMemory.get(key) ?? null;
  try {
    return store.getItem(PREFIX + key);
  } catch {
    return inMemory.get(key) ?? null;
  }
}

export function writePref(key: string, value: string): void {
  inMemory.set(key, value);
  const store = storage();
  if (store === null) return;
  try {
    store.setItem(PREFIX + key, value);
  } catch {
    // Quota, or storage revoked between the probe and here. The in-memory copy
    // above is already the answer.
  }
}

/**
 * A preference that is one of a fixed set of numbers.
 *
 * Reading is **validated, never trusted**: the value is whatever was in storage,
 * which may be from an older build that had different steps, may have been edited
 * by hand, and may be `"NaN"`. An out-of-range step would index past the end of
 * the density ladder and render a grid with `undefined` columns — so anything not
 * in `allowed` falls back to `fallback` rather than being coerced.
 */
/**
 * Forget every preference, for a test that must not inherit the last one's.
 *
 * The in-memory mirror is why this exists: `writePref` keeps one beside storage
 * so a browser refusing `sessionStorage` still remembers within a session, and
 * clearing the store alone leaves that mirror holding the old answer. A test
 * that cleared only the store would pass alone and fail in a suite.
 */
export function clearPrefs(): void {
  inMemory.clear();
  const store = storage();
  if (store === null) return;
  try {
    for (const key of Object.keys({ ...store })) {
      if (key.startsWith(PREFIX)) store.removeItem(key);
    }
  } catch {
    // A store that refuses to enumerate has nothing to clear that the mirror
    // above does not already cover.
  }
}

/** Every resizable panel's and sheet's width, one key per panel. */
export const PANEL_WIDTH_PREF_PREFIX = "detail-width:";

/** The count an auto-label offer was dismissed at, one key per project. */
export const AUTO_LABEL_DISMISSAL_PREF_PREFIX = "autolabel.dismissed.";

/** The annotator's one-time hint that a precise pointing device was noticed. */
export const PRECISE_DEVICE_HINT_PREF = "annotator.precise-device";

/** The mask brush's diameter in image pixels, the masks' fill opacity, and whether painting takes pixels from other masks. */
export const MASK_BRUSH_PREF = "annotator.mask.brush";
export const MASK_OPACITY_PREF = "annotator.mask.opacity";
export const MASK_EXCLUSIVE_PREF = "annotator.mask.exclusive";

/** Whether the drawing class and shape stay armed when the editor moves to another frame. Off unless someone turned it on. */
export const KEEP_DRAWING_TOOL_PREF = "annotator.keep-drawing-tool";

/** A stored boolean: only the exact string `"true"` is on, so absent or corrupt data reads as off. */
export function readFlagPref(key: string): boolean {
  return readPref(key) === "true";
}

export function writeFlagPref(key: string, value: boolean): void {
  writePref(key, value ? "true" : "false");
}

function clearPrefsWhere(matches: (key: string) => boolean): number {
  const cleared = new Set<string>();
  for (const key of [...inMemory.keys()]) {
    if (!matches(key)) continue;
    inMemory.delete(key);
    cleared.add(key);
  }
  const store = storage();
  if (store === null) return cleared.size;
  try {
    for (const full of Object.keys({ ...store })) {
      if (!full.startsWith(PREFIX)) continue;
      const key = full.slice(PREFIX.length);
      if (!matches(key)) continue;
      store.removeItem(full);
      cleared.add(key);
    }
  } catch {
    // A store that refuses to enumerate keeps its copy; the mirror is already clear.
  }
  return cleared.size;
}

/** Return every panel to its default width. Answers how many widths were stored. */
export function resetPanelWidths(): number {
  return clearPrefsWhere((key) => key.startsWith(PANEL_WIDTH_PREF_PREFIX));
}

/** Bring back every dismissed offer and seen-once hint. Answers how many were stored. */
export function resetDismissedTips(): number {
  return clearPrefsWhere((key) => key.startsWith(AUTO_LABEL_DISMISSAL_PREF_PREFIX) || key === PRECISE_DEVICE_HINT_PREF);
}

export function readStep(key: string, allowed: readonly number[], fallback: number): number {
  const stored = readPref(key);
  if (stored === null) return fallback;
  const parsed = Number(stored);
  return allowed.includes(parsed) ? parsed : fallback;
}

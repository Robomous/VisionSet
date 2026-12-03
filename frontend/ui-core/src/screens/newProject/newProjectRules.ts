/**
 * New project, as plain data: the five steps, what each still needs before
 * Continue (said beside it — DESIGN.md: a disabled control says why next to
 * it), the line a finished step shows in the stepper, the classes being
 * typed, and what closing would lose. Pure, so every rule reads and tests
 * without a render.
 *
 * Every step is required. A project made here has classes (schema version 1)
 * and its first assets in a **draft** batch, so its Overview is never empty;
 * the batch waits for a person to review and approve it, and nothing here
 * approves it.
 */

import { CLASS_PALETTE } from "../../patterns/classFieldsRules";
import { plural } from "../addImages/uploadWords";
import type { AddKind } from "../addImages/flowRules";
import type { GeometryType, LabelClassBody } from "../queries";

export const STEPS = ["details", "classes", "assets", "batch", "review"] as const;
export type StepId = (typeof STEPS)[number];

export const STEP_TITLE: Record<StepId, string> = { details: "Details", classes: "Classes", assets: "Assets", batch: "Batch", review: "Review" };

/** What each step asks, in a few words — the stepper's line under a step not done yet. */
export const STEP_ASK: Record<StepId, string> = {
  details: "Name and description",
  classes: "What you'll label",
  assets: "The files to label",
  batch: "Where they go",
  review: "Check and create",
};

// ── Classes ─────────────────────────────────────────────────────────────────

/** A class as the schema takes it, plus a key that stays put while its name is typed. */
export type DraftClass = LabelClassBody & { readonly id: string };

let made = 0;
function newId(): string {
  made += 1;
  return `class-${made}`;
}

/** The first palette colour no class uses yet; past twelve classes, the palette again in order. */
export function nextColour(classes: readonly Pick<LabelClassBody, "color">[]): string {
  const used = new Set(classes.map((one) => one.color?.toUpperCase()));
  return CLASS_PALETTE.find((color) => !used.has(color)) ?? CLASS_PALETTE[classes.length % CLASS_PALETTE.length] ?? CLASS_PALETTE[0];
}

/**
 * A new row: the next colour no other class uses, and the shapes of the row
 * before it (a box for the first) — typing a list of boxes is one Enter per
 * class. A class always has a shape: the field keeps the last one on.
 */
export function blankClass(taken: readonly DraftClass[], geometries: readonly GeometryType[] = ["bbox"]): DraftClass {
  return { id: newId(), name: "", geometries: [...geometries], color: nextColour(taken), attributes: [] };
}

/** Names from a pasted list: one per line, comma, semicolon or tab; trimmed, blanks and repeats dropped. */
export function pastedNames(text: string): string[] {
  const seen = new Set<string>();
  return text
    .split(/[\n,;\t]+/)
    .map((one) => one.trim())
    .filter((one) => {
      const key = one.toLocaleLowerCase();
      if (one === "" || seen.has(key)) return false;
      seen.add(key);
      return true;
    });
}

/** The classes with `names` put in at row `at`: the first fills it, the rest follow with its shapes and the next free colours. */
export function insertNames(classes: readonly DraftClass[], at: number, names: readonly string[]): DraftClass[] {
  const row = classes[at];
  if (row === undefined || names.length === 0) return [...classes];
  const next: DraftClass[] = [...classes];
  next[at] = { ...row, name: names[0] ?? row.name };
  const added: DraftClass[] = [];
  for (const name of names.slice(1)) added.push({ ...blankClass([...next, ...added], row.geometries), name });
  next.splice(at + 1, 0, ...added);
  return next;
}

/** One row moved up (-1) or down (+1); at an end it stays. */
export function moved(classes: readonly DraftClass[], id: string, by: -1 | 1): DraftClass[] {
  const at = classes.findIndex((one) => one.id === id);
  const to = at + by;
  if (at < 0 || to < 0 || to >= classes.length) return [...classes];
  const next = [...classes];
  const [row] = next.splice(at, 1);
  if (row !== undefined) next.splice(to, 0, row);
  return next;
}

/** A row with no name is left out, not refused: a new row exists before anybody types in it. */
export function keptClasses(classes: readonly DraftClass[]): DraftClass[] {
  return classes.filter((one) => one.name.trim() !== "").map((one) => ({ ...one, name: one.name.trim() }));
}

/** The classes as the schema's `POST …/schema/versions` takes them: no row keys, no blank rows. */
export function schemaClasses(classes: readonly DraftClass[]): LabelClassBody[] {
  return keptClasses(classes).map((one) => ({
    name: one.name,
    geometries: [...one.geometries],
    color: one.color ?? null,
    attributes: [...(one.attributes ?? [])],
    ...(one.keypoints == null ? {} : { keypoints: one.keypoints }),
  }));
}

/**
 * Names are unique ignoring case (`docs/content/schemas.md`), said on the
 * second of the two, where it would be refused.
 */
export function clashes(classes: readonly DraftClass[]): ReadonlyMap<string, string> {
  const found = new Map<string, string>();
  const seen = new Map<string, string>();
  for (const one of classes) {
    const name = one.name.trim();
    if (name === "") continue;
    const key = name.toLocaleLowerCase();
    const first = seen.get(key);
    if (first === undefined) seen.set(key, name);
    else found.set(one.id, `Another class is named “${first}”. Use a different name.`);
  }
  return found;
}

// ── The project ─────────────────────────────────────────────────────────────

/** Names are unique per workspace, case-insensitively. */
export function nameProblem(name: string, taken: readonly string[]): string | null {
  const trimmed = name.trim();
  if (trimmed === "") return "Name the project to continue.";
  const clash = taken.find((one) => one.toLocaleLowerCase() === trimmed.toLocaleLowerCase());
  return clash === undefined ? null : `“${clash}” is taken. Choose another name.`;
}

// ── Assets and batch ────────────────────────────────────────────────────────

/** What the Assets and Batch steps read off Add images' flow. */
export interface AssetFacts {
  readonly kind: AddKind;
  /** The browser can cut a clip, so the dropzone offers video. */
  readonly canDecode: boolean;
  /** Scans only: their frame is chosen. */
  readonly frame: boolean;
  /** Video only: the decoder answered, and whether it can read the clip and cut what was chosen. */
  readonly clip: { readonly read: boolean; readonly decodable: boolean; readonly importable: boolean };
}

export function assetsBlocker(facts: AssetFacts): string | null {
  switch (facts.kind) {
    case "none":
      return facts.canDecode ? "Add images, a video or scans to continue." : "Add images or scans to continue.";
    case "mixed":
      return "Add the point clouds apart from the other files to continue.";
    case "scans":
      return facts.frame ? null : "Choose the scans' frame to continue.";
    case "video":
      if (!facts.clip.read) return "Reading the video…";
      return facts.clip.decodable ? null : "This browser can't cut this video. Choose another file.";
    default:
      return null;
  }
}

export function batchBlocker(facts: AssetFacts): string | null {
  return facts.kind === "video" && !facts.clip.importable ? "Choose the frames to keep to continue." : null;
}

/** The batch's name as it will be made: the typed one, else the suggestion the field shows. */
export function batchNamed(typed: string, suggestion: string): string {
  return typed.trim() === "" ? suggestion : typed.trim();
}

// ── Closing ─────────────────────────────────────────────────────────────────

export interface Entered {
  readonly name: string;
  readonly classes: number;
  readonly files: number;
}

/** What closing would lose, in one sentence — or `null` when nothing would be. */
export function lossOf({ name, classes, files }: Entered): string | null {
  const parts = [
    ...(name.trim() === "" ? [] : [`the name “${name.trim()}”`]),
    ...(classes === 0 ? [] : [plural(classes, "class", "classes")]),
    ...(files === 0 ? [] : [plural(files, "file")]),
  ];
  if (parts.length === 0) return null;
  const listed = parts.length === 1 ? (parts[0] ?? "") : `${parts.slice(0, -1).join(", ")} and ${parts.at(-1) ?? ""}`;
  return `${listed.charAt(0).toUpperCase()}${listed.slice(1)} will be lost. None of it is saved yet.`;
}

// ── Creating ────────────────────────────────────────────────────────────────

/**
 * The writes Create makes, in the lifecycle's order: the project, its classes
 * as schema version 1, the files (images and scans upload; a clip is cut in
 * this browser instead), and the draft batch they fill.
 */
export type Phase = "project" | "schema" | "upload" | "fill";

export function phasesFor(kind: AddKind): readonly Phase[] {
  return kind === "video" ? ["project", "schema", "fill"] : ["project", "schema", "upload", "fill"];
}

/** Each write as the run list says it. */
export function phaseLabel(phase: Phase, facts: { readonly name: string; readonly classes: number; readonly files: number; readonly kind: AddKind; readonly batch: string }): string {
  switch (phase) {
    case "project":
      return `Create “${facts.name.trim()}”`;
    case "schema":
      return `Save ${plural(facts.classes, "class", "classes")} as version 1`;
    case "upload":
      return `Upload ${plural(facts.files, facts.kind === "scans" ? "scan" : "image")}`;
    case "fill":
      return facts.kind === "video" ? `Cut the frames into the draft batch “${facts.batch}”` : `Fill the draft batch “${facts.batch}”`;
  }
}

/** Where a run row stands: done, under way, failed, or not started. */
export function phaseState(phase: Phase, at: Phase | null, order: readonly Phase[], failed: boolean): "done" | "running" | "failed" | "waiting" {
  if (at === null) return "waiting";
  const mine = order.indexOf(phase);
  const now = order.indexOf(at);
  if (mine < now) return "done";
  if (mine > now) return "waiting";
  return failed ? "failed" : "running";
}

/** A write's time: `1.2s` under a minute, `1m 14s` past it. */
export function spentWords(ms: number): string {
  if (ms < 60_000) return `${(Math.max(0, ms) / 1000).toFixed(1)}s`;
  const seconds = Math.round(ms / 1000);
  return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
}

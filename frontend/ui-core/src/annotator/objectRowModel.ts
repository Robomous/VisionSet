/**
 * The plain half of the Annotations region's calm rows (`ObjectRows.tsx`): what a
 * row's status says, its values in one line of words, and its menu as data — kept
 * apart so the components file exports components only.
 */

import type { Annotation, AnnotationSchema } from "@visionset/annotator";
import { Eye, EyeOff, Route, SlidersHorizontal, Sparkles, Tags, Trash2 } from "lucide-react";

import type { MenuAction, MenuGroups, MenuSub } from "../patterns/itemMenuModel";
import { promptLabel, taskLabel } from "../screens/modelCopy";
import type { ValueChip } from "./attributes";
import { reassignChoices, type ClassLock } from "./reassignChoices";
import { BROWSER_RUNTIME } from "./suggestClaim";

/** That a track follows an object — the track's name and where, and the way to open it in the Tracks region. */
export interface TrackMark {
  readonly label: string;
  readonly onShow: () => void;
}

/** One thing a row's status can say, most urgent first. */
export interface Mark {
  readonly kind: "missing" | "transcribe" | "hidden" | "model" | "track";
  readonly words: string;
}

/** Everything worth saying about a row's state, in priority order: missing, transcribe, hidden, model, track. */
export function marksOf({
  missing,
  awaitsTranscription = false,
  hidden,
  model,
  track,
}: {
  readonly missing: readonly string[];
  /** A text region nobody has read yet and nobody has marked unreadable. */
  readonly awaitsTranscription?: boolean;
  readonly hidden: boolean;
  /** The model's reference — `null` for a model that recorded none — or `undefined` for a person's work. */
  readonly model?: string | null | undefined;
  readonly track?: TrackMark | undefined;
}): readonly Mark[] {
  const marks: Mark[] = [];
  if (missing.length > 0) marks.push({ kind: "missing", words: `Needs a value: ${missing.join(", ")}` });
  if (awaitsTranscription) marks.push({ kind: "transcribe", words: "Needs a transcription" });
  if (hidden) marks.push({ kind: "hidden", words: "Hidden" });
  // The claim in words, never a confidence: once accepted, the score is decoration.
  if (model !== undefined) marks.push({ kind: "model", words: `Model-produced by ${model ?? "an unnamed model"}` });
  if (track !== undefined) marks.push({ kind: "track", words: `On track ${track.label}` });
  return marks;
}

/** One line of how a model made a label: a term and what was recorded for it. */
export interface RecordLine {
  readonly term: string;
  readonly value: string;
}

export const NOT_RECORDED = "Not recorded";

/**
 * How a model made this label, line by line, as the stored record says — or `null`
 * for a person's label. A label without a record says so once rather than five times;
 * a field the record left empty says so on its own line. Nothing is filled in from
 * `model_ref`: a task or prompt read off a model's name would be invented.
 */
export function recordLines(annotation: Pick<Annotation, "provenance" | "model_ref" | "inference">): readonly RecordLine[] | null {
  if (annotation.provenance !== "model") return null;
  const record = annotation.inference;
  if (record === null) {
    return [
      { term: "Model", value: annotation.model_ref ?? NOT_RECORDED },
      { term: "How it ran", value: NOT_RECORDED },
    ];
  }
  return [
    { term: "Model", value: record.model_id },
    { term: "Revision", value: record.model_revision },
    { term: "Task", value: record.task === null ? NOT_RECORDED : taskLabel(record.task) },
    { term: "Prompt", value: record.prompt === null ? NOT_RECORDED : promptLabel(record.prompt) },
    { term: "Runtime", value: record.runtime === BROWSER_RUNTIME ? "In a browser" : (record.runtime ?? NOT_RECORDED) },
  ];
}

/** A row's values in one line of words — what the muted summary says. */
export function valueWords(chips: readonly ValueChip[]): string {
  return chips.map((chip) => (chip.name === undefined ? (chip.full ?? chip.text) : `${chip.name} ${chip.full ?? chip.text}`)).join(" · ");
}

/**
 * One drawn object's menu groups: its attributes, its class and its track, then hide,
 * then delete — the destructive group last. A write the frame does not permit is
 * absent, not disabled: read-only is stated once, where it is seen.
 */
export function objectMenuGroups({
  index,
  annotation,
  schema,
  hidden,
  lock,
  trackMark,
  onEditAttributes,
  onModelDetails,
  onToggleVisible,
  onReassign,
  onRemove,
  onClose,
  readOnly,
}: {
  readonly index: number;
  readonly annotation: Annotation;
  readonly schema: AnnotationSchema;
  readonly hidden: boolean;
  readonly lock: ClassLock | undefined;
  readonly trackMark: TrackMark | undefined;
  readonly onEditAttributes: (() => void) | undefined;
  /** Absent for a label no model made. */
  readonly onModelDetails: (() => void) | undefined;
  readonly onToggleVisible: () => void;
  readonly onReassign: ((labelClass: string) => void) | undefined;
  readonly onRemove: (() => void) | undefined;
  readonly onClose: () => void;
  readonly readOnly: boolean;
}): MenuGroups {
  const reassign = onReassign === undefined ? null : reassignChoices({ annotation, schema, idPrefix: `reclass-${index}`, lock, onReassign, onClose });
  const classSub: MenuSub | null =
    reassign === null ? null : { kind: "sub", id: "class", label: "Class", icon: Tags, entries: reassign.choices, onKeyDown: reassign.onKeyDown, testId: `object-reclass-${index}` };
  const edit: MenuAction | null =
    onEditAttributes === undefined ? null : { kind: "action", id: "attributes", label: readOnly ? "View attributes" : "Edit attributes", icon: SlidersHorizontal, shortcut: "↵", testId: `object-menu-attributes-${index}`, onSelect: onEditAttributes };
  const track: MenuAction | null =
    trackMark === undefined ? null : { kind: "action", id: "track", label: `Show track ${trackMark.label}`, icon: Route, testId: `object-show-track-${index}`, onSelect: trackMark.onShow };
  const details: MenuAction | null =
    onModelDetails === undefined ? null : { kind: "action", id: "model-details", label: "Model details", icon: Sparkles, testId: `object-menu-model-details-${index}`, onSelect: onModelDetails };
  return [
    [edit, classSub, track, details],
    [{ kind: "action", id: "visibility", label: hidden ? "Show" : "Hide", icon: hidden ? Eye : EyeOff, testId: `object-menu-visibility-${index}`, onSelect: onToggleVisible }],
    [onRemove !== undefined && { kind: "action", id: "delete", label: "Delete", icon: Trash2, destructive: true, shortcut: "Del", testId: `object-delete-${index}`, onSelect: onRemove }],
  ];
}

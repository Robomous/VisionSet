/**
 * The annotation page's right-hand panel: **Classes, Tags, Annotations** — three
 * stacked regions — and, on a frame of a sequence source, the page's Tracks
 * region under them.
 *
 * ## Why it is here and not in `@visionset/annotator`
 *
 * It lands in `ui-core` because the annotator's whole
 * claim is that it *"owns no UI a product would want to restyle"* — it ships
 * headless, with no Tailwind and no design tokens, and a styled panel inside
 * `adapters/react` would be the first thing an embedder had to fight. `ui-core`
 * already depends on the annotator (for `classColor`), so the dependency runs the
 * right way.
 *
 * The *capability* the panel needs went the other way, and had to: hiding an
 * object must remove it from the **hit test** as well as the drawing, and only the
 * canvas owns the document the machine tests against. So `AnnotatorCanvas` grew a
 * `hiddenIds` prop and this panel drives it. The split is: the annotator gained an
 * ability, `ui-core` gained the UI.
 *
 * ## Three regions, no tabs, and no splitter
 *
 * There are no **Objects | Labels** tabs. A tab claims two things are
 * alternatives; these are three answers about one frame, read in order — *what
 * may I draw*, *what is true of the whole picture*, *what have I drawn*.
 *
 * Tags used to be a chip strip *inside* the objects region, under a heading that
 * named the rows below them and not the chips. Worse, the list was every
 * annotation in the document, so each tag was *also* a row — counted as an
 * object, with a hide button that hides nothing and a reassignment menu onto
 * classes that cannot hold it.
 *
 * The splits are a rule, not a handle. `ClassRegion` sizes itself in rows,
 * `TagRegion` is capped, and the Annotations region takes what is left; each scrolls
 * inside itself. **A region with nothing to show is not rendered**, and its
 * divider goes with it — a heading over an empty box claims something is missing.
 * Annotations is the exception: an empty frame is the normal state of a fresh
 * one, and it says so in words. Its filter renders even with nothing drawn,
 * because a control that appears once a list is long enough is one nobody finds.
 *
 * ## Every write goes through a command
 *
 * Delete uses `removeAnnotationsCommand`, the same path the keyboard takes, so
 * the keyboard's guards cannot diverge — including the one that reads oddly until you know
 * why: an identity command still goes through `store.execute`, which drops a staged
 * preview, so a delete of nothing must not be executed at all.
 *
 * Class reassignment uses `replaceAnnotationCommand`, so it lands in the history and
 * undo takes it back like anything else. It is offered per row rather than for the
 * selection: **Class ▸** in the row's ⋯ menu (and the same menu on a right-click),
 * whose rows are `reassignChoices` — the canvas's right-click and object bar draw the
 * same list, so a rule with two spellings cannot drift.
 *
 * An attribute edit is the same command with new `attributes` — one change, one
 * history entry — built by `withAttribute` (`attributes.ts`). A row says its values as one
 * muted line, and the selected row as quiet chips (`ObjectRows.tsx`); its edit action, Enter
 * on the selected row, and the canvas bar open `AttributesForm` beside the panel. Required
 * is shown, never enforced: the kernel's `MissingRequiredAttribute` is the rule, and a dot
 * on a row is not a second one.
 *
 * Applied on selection rather than behind an **Apply**, which the card this replaces
 * needed and a menu does not: a Radix menu highlights on arrow and commits only on
 * Enter or a click, so there is no per-keystroke state to keep out of the history.
 *
 * ## No new core state and no new events
 *
 * Everything below is a command or a projection that already existed. Visibility is
 * the one piece of new state and it lives *beside* the store, exactly where the
 * adapter's own `skipId` and `hotId` live; the filter is view state of the same
 * kind, held here and travelling nowhere.
 */

import {
  annotationsInDrawOrder,
  classNamed,
  hotkeyForClass,
  isTagAnnotation,
  isTaggableClass,
  randomUuid,
  reassignedAnnotation,
  removeAnnotationsCommand,
  replaceAnnotationCommand,
  selectOnly,
  taggedClassNames,
  toggleTagCommand,
  type Annotation,
  type AnnotationDocument,
  type AnnotationSchema,
  type AnnotatorStore,
  type AttributeValue,
  type InferenceProvenance,
  type LabelClass,
  type ScanDocument,
  type Selection,
} from "@visionset/annotator";
import { useAnnotatorSnapshot } from "@visionset/annotator/react";
import { Check, Search } from "lucide-react";
import { useRef, useState, type JSX, type KeyboardEvent, type ReactNode, type RefObject } from "react";

import { geometryLabel } from "../data/geometryCategory";
import { classColor } from "../palette";
import { Badge, Button, Kbd, cn } from "@robomous/ui-core";
import { Segmented } from "../patterns/Segmented";
import {
  LABEL_POLICY_WORD,
  RAW_SCORE_NOTE,
  acceptBlockedBy,
  formatScore,
  tagOnBlockedBy,
  tagReviewRows,
  undecidedModelTags,
  type LabelPolicy,
  type TagReviewRow,
} from "./reviewQueue";
import { AttributesForm, useAttributesForm, type AttributesHandle } from "./AttributesForm";
import { withAttribute } from "./attributes";
import { ClassRegion } from "./ClassRegion";
import type { TrackMark } from "./objectRowModel";
import { CuboidRow, Label3DRow, ObjectRow } from "./ObjectRows";
import type { ClassLock } from "./reassignChoices";
import { listedInPanel } from "./toolChoices";
import type { Snapping } from "./PolygonTools";
import { PrecisionTools } from "./PrecisionTools";
import { VertexRegion } from "./VertexRegion";
import type { WireAnnotation } from "./jobQueries";

function geometryLabel3D(geometry: unknown): string {
  return (geometry as { readonly type?: unknown } | null)?.type === "polyline_3d"
    ? geometryLabel("polyline_3d")
    : geometryLabel("cuboid_3d");
}

export interface AnnotatorPanelProps {
  /**
   * `card` is the bordered column the showcase floats beside its stage;
   * `flush` is the editor's inspector, where the column itself is the surface.
   */
  readonly layout?: "card" | "flush";
  /**
   * Whether the tags render in the panel. The editor opens them from its rail
   * instead (`TagsPanel`), so the panel keeps to what is on the picture.
   */
  readonly tagsInPanel?: boolean;
  readonly store: AnnotatorStore;
  /** Held by the page, because the canvas needs the same set. */
  readonly hiddenIds: ReadonlySet<string>;
  readonly onHiddenChange: (hidden: ReadonlySet<string>) => void;
  /**
   * The document is displayed and cannot be changed.
   *
   * The panel is the *other* road into the document — delete a row, reassign a
   * class, toggle a tag — so a read-only canvas with a live panel is a read-only
   * mode with a hole in it. Visibility toggles stay live either way: hiding is a
   * **view** decision the core document has no field for, which is the same
   * argument `visibility.ts` makes for why it must never travel to the API.
   */
  readonly readOnly?: boolean;
  /**
   * The drawing class, and the one way to change it.
   *
   * Held by the page, so the canvas, the tool strip, a digit hotkey and this
   * list all land on one callback. A panel that owned the value would be a
   * second road to a setting with one owner; a panel that renders somebody
   * else's value is a view of it.
   */
  readonly activeClass: string | null;
  readonly onActivateClass: (labelClass: string) => void;
  /** Focus target for `c`. See `ClassRegion`. */
  readonly classFilterRef?: RefObject<HTMLInputElement | null>;
  /** Open the add-a-class dialog, or absent where there is nowhere to add one. */
  readonly onAddClass?: (name: string) => void;
  /**
   * A scan's 3D labels when no scan editor holds them, listed and counted
   * read-only.
   */
  readonly labels3D?: readonly WireAnnotation[];
  /**
   * A scan's cuboids and polylines, from the scan editor's store: a row selects its label, and
   * deletes it through the same command log as the keyboard, unless `readOnly`
   * or the scan cannot be edited.
   */
  readonly scan?: {
    readonly store: AnnotatorStore<ScanDocument>;
    readonly onRemove: ((id: string) => void) | null;
    /**
     * The scan's classes region: the classes a scan can draw, the one the armed
     * drawing tool draws, and arming one. Absent where nothing can be drawn.
     */
    readonly classes?: {
      readonly schema: AnnotationSchema;
      readonly active: string | null;
      readonly onArm: (labelClass: string) => void;
    } | null;
  } | null;
  /**
   * Hand the keyboard back to the view after a row selects, so its keys act on
   * the selection. The page owns the view, so it owns the way to focus it.
   */
  readonly onReturnFocus?: () => void;
  /**
   * The Tracks region, composed by the page: it reads tracks off the wire,
   * which this panel never does. Absent for a frame that is not part of a
   * sequence source.
   */
  readonly tracks?: ReactNode;
  /** The automatic proposal review (`ProposalReviewSection`), composed by the page, above the classes. */
  readonly proposals?: ReactNode;
  /** The class of each mask and pose on the image, for the classes' counts: their rows are the two sections below. */
  readonly layerClasses?: readonly string[];
  /** The image's masks (`MaskSection`), composed by the page, under the annotations. */
  readonly masks?: ReactNode;
  /** The image's poses (`PoseSection`), composed by the page, under the masks. */
  readonly poses?: ReactNode;
  /** For each drawn object a track observes, by its id in the document: what to call the track, and how to show it. */
  readonly trackMarks?: ReadonlyMap<string, TrackMark>;
  /** For each drawn object a track observes, by its id in the document: the class it keeps. */
  readonly classLocks?: ReadonlyMap<string, ClassLock>;
  /**
   * For each drawn object saved since the frame was read, by its id in the document:
   * the inference record the server stored. A save never rewrites the document, so
   * the record it answered with is read from here until the next read.
   */
  readonly savedRecords?: ReadonlyMap<string, InferenceProvenance>;
  /**
   * The attributes form's other door: the canvas's object bar opens the same
   * form, beside the panel at its row, through this — so there is one form, one
   * state and one set of rules about when it follows the selection.
   */
  readonly attributesHandle?: RefObject<AttributesHandle | null>;
  /** The page's snapping switch for dragged polygon vertices, which the canvas reads too. Absent hides the switch. */
  readonly snapping?: Snapping;
}

export type { TrackMark } from "./objectRowModel";

const NO_TRACK_MARKS: ReadonlyMap<string, TrackMark> = new Map();
const NO_LAYER_CLASSES: readonly string[] = [];
const NO_CLASS_LOCKS: ReadonlyMap<string, ClassLock> = new Map();
const NO_SAVED_RECORDS: ReadonlyMap<string, InferenceProvenance> = new Map();
/** A scan's classes region lists every class it is handed: the scan's own, already chosen. */
const listsEveryClass = (): boolean => true;

export function AnnotatorPanel({
  store,
  hiddenIds,
  onHiddenChange,
  readOnly = false,
  activeClass,
  onActivateClass,
  classFilterRef,
  onAddClass,
  labels3D = [],
  scan = null,
  layout = "card",
  tagsInPanel = true,
  onReturnFocus,
  tracks,
  proposals,
  layerClasses = NO_LAYER_CLASSES,
  masks,
  poses,
  trackMarks = NO_TRACK_MARKS,
  classLocks = NO_CLASS_LOCKS,
  savedRecords = NO_SAVED_RECORDS,
  attributesHandle,
  snapping,
}: AnnotatorPanelProps): JSX.Element {
  const snapshot = useAnnotatorSnapshot(store);
  const scanSnapshot = useAnnotatorSnapshot(scan?.store ?? null);
  const [filter, setFilter] = useState("");
  const column = useRef<HTMLElement | null>(null);
  /**
   * What is on the picture — and tags are not.
   *
   * The row numbers come from this list, so they are the drawn shapes' own 1..N.
   */
  const drawn = annotationsInDrawOrder(snapshot.document).filter(
    (annotation) => !isTagAnnotation(annotation),
  );
  const schema = snapshot.document.schema;
  const tagClasses = schema.classes.filter(isTaggableClass);
  // The composer asks, rather than `ClassRegion` hiding itself, because the split
  // rule below goes with the region.
  // A scan draws only through the scan editor's own class picker; these tools draw on pixels.
  const drawableClasses =
    snapshot.document.asset.modality === "point_cloud"
      ? []
      : schema.classes.filter(listedInPanel);

  const { rows, cuboidRows, rows3D, total, shownCount, perClass } = panelRows(drawn, scanSnapshot?.document ?? null, labels3D, layerClasses, filter);

  const lane =
    snapshot.selection.size === 1
      ? drawn.find((one) => snapshot.selection.has(one.id) && one.geometry.type === "polyline")
      : undefined;

  const { toggleHidden, remove, reassign } = panelWrites(store, hiddenIds, onHiddenChange);

  const attributesForm = useAttributesForm(store, snapshot, rows, column, attributesHandle);
  const { formRow, formDeclared } = attributesForm;

  return (
    <section
      ref={column}
      // 288px, and 320px only from `2xl`. The extra 32px is headroom for a class
      // naming three shapes, not a fix — and it is withheld below 1536px on
      // purpose: `ANNOTATOR_MIN_VIEWPORT_PX` is 768, where a collapsed rail
      // already leaves a 384px stage, and a width chosen on a large monitor must
      // not be charged to the smallest screen the editor opens on at all.
      // `EditorNotice`'s clearance arithmetic is stated at 1280px and stays true.
      className={
        layout === "flush"
          ? "flex min-h-0 flex-1 flex-col gap-2 px-2 py-3"
          : "flex w-72 min-h-0 flex-col gap-2 rounded-lg border border-border bg-muted p-2 2xl:w-80"
      }
      data-testid="annotator-panel"
      aria-label="Classes, tags and annotations"
    >
      {/* Upper region: the ontology — absent, not disabled, in the read-only
          mode: what may I draw is not a question a viewer can ask, so
          rendering the list there would be information about nothing. The objects region
          below takes the whole panel by the same rule that always sized it —
          it is `flex-1` and there is nothing else left.

          `shrink-0`, and it sizes itself in rows — see `ClassRegion` for the
          rule and for why it is computed from the schema's count rather than
          from the filtered one. */}
      {proposals !== undefined && proposals !== null && (
        <>
          {proposals}
          <div className={cn("h-px shrink-0 bg-border", layout === "flush" && "-mx-2")} aria-hidden="true" />
        </>
      )}
      {!readOnly && scan?.classes != null && scan.classes.schema.classes.length > 0 && (
        <>
          <ClassRegion schema={scan.classes.schema} counts={perClass} activeClass={scan.classes.active} onActivateClass={scan.classes.onArm} listed={listsEveryClass} {...(onReturnFocus === undefined ? {} : { onReturnFocus })} />
          <div className={cn("h-px shrink-0 bg-border", layout === "flush" && "-mx-2")} aria-hidden="true" data-testid="panel-split" />
        </>
      )}
      {!readOnly && drawableClasses.length > 0 && (
        <>
          <ClassRegion
            schema={schema}
            counts={perClass}
            activeClass={activeClass}
            onActivateClass={onActivateClass}
            {...(classFilterRef === undefined ? {} : { filterRef: classFilterRef })}
            {...(onAddClass === undefined ? {} : { onAddClass })}
            {...(onReturnFocus === undefined ? {} : { onReturnFocus })}
          />

          {/* The split. A rule, not a handle — `ClassRegion` decides its own
              height and everything below takes the rest. */}
          {/* Edge to edge, like the column's other rules — never inset by its padding. */}
          <div className={cn("h-px shrink-0 bg-border", layout === "flush" && "-mx-2")} aria-hidden="true" data-testid="panel-split" />
        </>
      )}

      {/* Only when the pinned schema declares a tag class — a section with no
          chips is a heading over nothing, and most schemas declare none. */}
      {tagsInPanel && tagClasses.length > 0 && (
        <>
          <TagRegion
            store={store}
            readOnly={readOnly}
            schema={schema}
            tagClasses={tagClasses}
            tagged={taggedClassNames(snapshot.document)}
          />
          <div
            className={cn("h-px shrink-0 bg-border", layout === "flush" && "-mx-2")}
            aria-hidden="true"
            data-testid="panel-split-tags"
          />
        </>
      )}

      {/* Lower region: what is on this asset. `min-h-0` is what lets it be
          shorter than its content so the list inside can scroll — without it a
          flex child refuses to go below its content and the panel grows past the
          viewport instead. */}
      <div className="flex min-h-0 flex-1 flex-col" data-testid="objects-region">
      <AnnotationsHead total={total} shown={shownCount} filter={filter} onFilter={setFilter} />

      <div className="vs-scroll-fade-y min-h-32 flex-1 overflow-y-auto px-2 pt-0.5 pb-2" data-testid="objects-scroller" onKeyDown={moveBetweenRows}>
        {shownCount === 0 ? (
          <p
            className="px-1 py-4 text-center text-xs text-muted-foreground"
            data-testid="objects-empty"
          >
            {total === 0 ? "Nothing drawn yet." : "No annotation matches that filter."}
          </p>
        ) : (
          <AnnotationsList
            store={store}
            snapshot={snapshot}
            scan={scan}
            scanSelection={scanSnapshot?.selection ?? null}
            rows={rows}
            cuboidRows={cuboidRows}
            rows3D={rows3D}
            hiddenIds={hiddenIds}
            trackMarks={trackMarks}
            classLocks={classLocks}
            savedRecords={savedRecords}
            readOnly={readOnly}
            formId={attributesForm.formId}
            onEdit={attributesForm.edit}
            onReturnFocus={onReturnFocus}
            writes={{ toggleHidden, remove, reassign }}
          />
        )}
      </div>

      {lane !== undefined && lane.geometry.type === "polyline" && (
        <VertexRegion
          key={lane.id}
          store={store}
          annotationId={lane.id}
          geometry={lane.geometry}
          readOnly={readOnly}
        />
      )}

      {snapshot.document.asset.modality !== "point_cloud" && (
        <PrecisionTools
          store={store}
          document={snapshot.document}
          selection={snapshot.selection}
          readOnly={readOnly}
          {...(snapping === undefined ? {} : { snapping })}
        />
      )}
      </div>

      {masks !== undefined && masks !== null && (
        <>
          <div className={cn("h-px shrink-0 bg-border", layout === "flush" && "-mx-2")} aria-hidden="true" />
          {masks}
        </>
      )}

      {poses !== undefined && poses !== null && (
        <>
          <div className={cn("h-px shrink-0 bg-border", layout === "flush" && "-mx-2")} aria-hidden="true" />
          {poses}
        </>
      )}

      {tracks !== undefined && (
        <>
          <div className={cn("h-px shrink-0 bg-border", layout === "flush" && "-mx-2")} aria-hidden="true" data-testid="panel-split-tracks" />
          {tracks}
        </>
      )}

      {formRow !== undefined && formDeclared !== undefined && attributesForm.form !== null && (
        <AttributesForm
          // A form per object: the one it leaves commits its drafts as it unmounts.
          key={formRow.annotation.id}
          annotation={formRow.annotation}
          declared={formDeclared}
          number={formRow.index + 1}
          swatch={classColor(formDeclared, formRow.annotation.label_class)}
          panel={column}
          takeFocus={attributesForm.form.focus}
          onClose={attributesForm.close}
          {...(readOnly ? {} : { onChange: (name: string, value: AttributeValue | null) => setAttribute(store, formRow.annotation.id, name, value) })}
        />
      )}
    </section>
  );
}

/**
 * The asset's classification tags: a section of its own, between the classes and
 * the objects.
 *
 * This is the Labels tab's one capability that had nowhere else to go: a tag is not
 * a shape and cannot be drawn, so no tool and no canvas gesture reaches it. The
 * digit is shown because the keyboard binding is still the fastest way to set one
 * and this is the only surface left that can name it — `hotkeyForClass`, so the chip
 * and the input layer cannot disagree about which number a class answers to.
 *
 * Assigning is multi-select and unbounded: an image carries one tag per
 * tag-capable class and as many classes as it likes, which is the kernel's own
 * rule (`DuplicateClassificationTag` is keyed `(asset, class)`). Nothing here
 * enforces a limit the chips could disagree with.
 *
 * `shrink-0` with a capped scroller, so thirty tag classes cannot push the
 * objects region off the panel. The heading and the line under it sit outside
 * that scroller.
 */
function TagRegion({
  store,
  readOnly,
  schema,
  tagClasses,
  tagged,
  review,
}: {
  readonly store: AnnotatorStore;
  readonly readOnly: boolean;
  readonly schema: AnnotationSchema;
  readonly tagClasses: readonly LabelClass[];
  readonly tagged: ReadonlySet<string>;
  readonly review?: TagReview | undefined;
}): JSX.Element {
  const tags = annotationsInDrawOrder(store.document).filter(isTagAnnotation);
  const rows = tagReviewRows(tags, (id) => review?.isAccepted(id) ?? false);
  const policy = review?.policy ?? "multi_label";
  // No `readOnly` early return: the chips carry `disabled`, so a press cannot
  // arrive here in the first place, and a second guard behind it would keep the
  // behaviour correct with the first one deleted — which is a test that cannot
  // fail. One enforcement, and it is the one the person can see.
  function press(declared: LabelClass): void {
    const command = toggleTagCommand(store.document, declared.name, randomUuid);
    // `null` is a refusal — an undeclared or non-taggable class — and it is
    // asymmetric by design: untag never refuses. Neither arm can fire here, since
    // the strip is built by filtering the schema's own tag classes.
    if (command !== null) store.execute(command);
  }

  // Counted over the chips, not the document: a tag whose class a later schema
  // version removed has no chip, and a count the section cannot show is a lie.
  const assigned = tagClasses.filter((declared) => tagged.has(declared.name)).length;
  // Said only after a withheld chip was pressed: a frame that already holds its
  // one label is complying, and a standing sentence about it would be noise.
  const [triedTag, setTriedTag] = useState<string | null>(null);
  const policyRefusal = review === undefined || triedTag === null ? null : tagOnBlockedBy(policy, rows, triedTag);

  return (
    <div className="flex shrink-0 flex-col gap-2" data-testid="tag-region">
      <div className="flex items-center justify-between px-2">
        <span className="text-sm font-medium">Tags</span>
        <span className="text-xs text-muted-foreground" data-testid="tag-count">
          {assigned} assigned
        </span>
      </div>

      {/* Everything else in this panel is about a thing on the picture. This is
          the one line saying these are not. */}
      <p className="px-2 text-xs text-muted-foreground" data-testid="tag-note">
        Tags apply to the whole image.
      </p>

      {review !== undefined && (
        <div className="flex flex-wrap items-center gap-2 px-2">
          <span className="text-xs text-muted-foreground">Labels per image</span>
          <Segmented
            value={policy}
            onChange={review.onPolicy}
            label="Labels per image"
            testId="tag-policy"
            options={[
              { value: "multi_label", label: LABEL_POLICY_WORD.multi_label, testId: "tag-policy-multi_label" },
              { value: "single_label", label: LABEL_POLICY_WORD.single_label, testId: "tag-policy-single_label" },
            ]}
          />
        </div>
      )}

      <div
        className="max-h-24 overflow-y-auto"
        data-testid="tag-scroller"
      >
        <div className="flex flex-wrap gap-1 px-2" data-testid="tag-strip">
          {tagClasses.map((declared) => {
            const on = tagged.has(declared.name);
            const blocked = review === undefined ? null : tagOnBlockedBy(policy, rows, declared.name);
            return (
              <Badge
                key={declared.name}
                asChild
                variant="outline"
                className={cn(
                  on
                    ? "border-primary bg-primary/10 text-foreground"
                    : "border-border bg-card text-muted-foreground",
                  blocked !== null && "cursor-not-allowed opacity-50",
                )}
              >
                <button
                  type="button"
                  data-testid={`tag-chip-${declared.name}`}
                  data-active={on ? "true" : "false"}
                  aria-pressed={on}
                  aria-disabled={blocked !== null || undefined}
                  title={blocked ?? undefined}
                  disabled={readOnly}
                  onClick={() => {
                    if (blocked !== null) {
                      setTriedTag(declared.name);
                      return;
                    }
                    setTriedTag(null);
                    press(declared);
                  }}
                >
                  <span
                    aria-hidden="true"
                    className="size-2 shrink-0 rounded-full"
                    style={{ background: classColor(declared, declared.name) }}
                  />
                  <span className="truncate">{declared.name}</span>
                  {on ? (
                    <Check className="size-3 text-primary" aria-hidden="true" />
                  ) : (
                    <Kbd>{hotkeyForClass(schema, declared.name) ?? "—"}</Kbd>
                  )}
                </button>
              </Badge>
            );
          })}
        </div>
      </div>
      {policyRefusal !== null && !readOnly && (
        <p className="px-2 text-xs text-muted-foreground" data-testid="tag-policy-refusal">
          {policyRefusal} — single-label review keeps one label per image, and nothing is removed for you.
        </p>
      )}

      {review !== undefined && <TagReviewList store={store} rows={rows} review={review} readOnly={readOnly} />}
    </div>
  );
}

/** What the editor hands the tags for review — the session's policy and accept marks, and the frame's wire facts. */
export interface TagReview {
  readonly policy: LabelPolicy;
  readonly onPolicy: (policy: LabelPolicy) => void;
  readonly isAccepted: (annotationId: string) => boolean;
  readonly onAccept: (annotationId: string) => void;
  readonly bulkConfirmed: boolean;
  /** A pre-label run finished over the job and this frame is still `unannotated`. */
  readonly predictedNothing: boolean;
  /** The frame is `pre_labeled` — the model's labels are waiting on a person. */
  readonly modelLabeled: boolean;
  /** Whether the wire declares `confirm` on this frame. Never derived here. */
  readonly confirmDeclared: boolean;
}

const PROVENANCE_LABEL: Record<string, string> = { model: "Model", human: "Person", import: "Imported" };

/**
 * Each tag on the frame with where it came from, and for a model's tag its raw
 * score and an Accept or Reject. Accept is a mark this session keeps — it
 * changes no provenance and moves no progress; Reject is the ordinary untag.
 */
function TagReviewList({
  store,
  rows,
  review,
  readOnly,
}: {
  readonly store: AnnotatorStore;
  readonly rows: readonly TagReviewRow[];
  readonly review: TagReview;
  readonly readOnly: boolean;
}): JSX.Element {
  const undecided = undecidedModelTags(rows);
  const fromModel = rows.some((row) => row.fromModel);
  const provenanceOf = (row: TagReviewRow): string =>
    PROVENANCE_LABEL[store.document.annotations.get(row.id)?.provenance ?? ""] ?? "Person";

  return (
    <div className="flex flex-col gap-1.5 px-2" data-testid="tag-review">
      {review.bulkConfirmed && (
        <p className="text-xs text-muted-foreground" data-testid="tag-bulk-confirmed">
          Bulk-confirmed: these labels were kept with the rest of the job, and nobody judged this frame on its own.
        </p>
      )}
      {rows.length === 0 && review.predictedNothing && (
        <p className="rounded-md bg-muted px-2 py-1.5 text-xs text-muted-foreground" data-testid="tag-predicted-nothing">
          <span className="font-medium text-foreground">Model predicted nothing.</span> That is not a review — tag the frame, or skip it if no class applies.
        </p>
      )}
      {rows.length > 0 && (
        <ul className="flex flex-col gap-1" aria-label="Tags on this frame">
          {rows.map((row) => {
            const blocked = acceptBlockedBy(review.policy, rows, row.id);
            const reject = (): void => store.execute(removeAnnotationsCommand([row.id]));
            return (
              <li
                key={row.id}
                className="flex flex-col gap-1 rounded-md border border-border px-2 py-1.5 text-xs"
                data-testid={`tag-review-${row.labelClass}`}
                data-provenance={row.fromModel ? "model" : "other"}
              >
                <span className="flex min-w-0 items-center gap-1.5">
                  <span className="truncate font-medium text-foreground">{row.labelClass}</span>
                  <span className="shrink-0 text-muted-foreground">{provenanceOf(row)}</span>
                  {row.fromModel && (
                    <span className="ml-auto shrink-0 text-muted-foreground tabular-nums" title={RAW_SCORE_NOTE} data-testid={`tag-score-${row.labelClass}`}>
                      {row.confidence === null ? "no score" : `score ${formatScore(row.confidence)}`}
                    </span>
                  )}
                </span>
                {row.fromModel && (
                  <span className="flex flex-wrap items-center gap-1">
                    <span className="mr-auto text-muted-foreground" data-testid={`tag-state-${row.labelClass}`}>
                      {row.accepted ? "Accepted" : "Not reviewed"}
                    </span>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      className={cn("h-7 text-xs pointer-coarse:h-10", (readOnly || row.accepted || blocked !== null) && "cursor-not-allowed opacity-50")}
                      data-testid={`tag-accept-${row.labelClass}`}
                      aria-disabled={readOnly || row.accepted || blocked !== null || undefined}
                      title={readOnly ? "Viewing only" : (blocked ?? undefined)}
                      onClick={() => {
                        if (!readOnly && !row.accepted && blocked === null) review.onAccept(row.id);
                      }}
                    >
                      Accept
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      className="h-7 text-xs pointer-coarse:h-10"
                      data-testid={`tag-reject-${row.labelClass}`}
                      disabled={readOnly}
                      onClick={reject}
                    >
                      Reject
                    </Button>
                  </span>
                )}
                {row.fromModel && blocked !== null && !row.accepted && !readOnly && (
                  <span className="text-muted-foreground" data-testid={`tag-accept-refusal-${row.labelClass}`}>
                    {blocked}
                  </span>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {fromModel && (
        <p className="text-xs text-muted-foreground" data-testid="tag-review-summary">
          {undecided > 0
            ? `${undecided} model ${undecided === 1 ? "label" : "labels"} not reviewed. Scores are raw similarity, not probabilities.`
            : review.modelLabeled && review.confirmDeclared
              ? "Every model label is reviewed — Confirm labels keeps them as this frame's own."
              : "Every model label is reviewed."}
        </p>
      )}
    </div>
  );
}

/**
 * The Annotations region's head — the word, the count (as "k of N" while a filter
 * narrows the list), and its filter. No hide-all here: the rail's `tool-visibility`
 * writes the same `hiddenIds`, and two buttons for one set is two places to read it.
 */
function AnnotationsHead({
  total,
  shown,
  filter,
  onFilter,
}: {
  readonly total: number;
  readonly shown: number;
  readonly filter: string;
  readonly onFilter: (value: string) => void;
}): JSX.Element {
  return (
    <>
      <div className="flex h-9 shrink-0 items-center gap-1.5 pr-2 pl-4">
        <h2 className="text-xs font-medium text-muted-foreground">Annotations</h2>
        <span className="text-xs tabular-nums text-muted-foreground opacity-70">
          {filter.trim() !== "" && <span data-testid="object-shown">{shown} of </span>}
          <span data-testid="object-count">{total}</span>
        </span>
      </div>
      <div className="shrink-0 px-2 pb-1">
        <label className="flex h-7 items-center gap-1.5 rounded-md border border-input bg-input/20 px-2 focus-within:ring-2 focus-within:ring-ring/40">
          <Search className="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
          <input
            value={filter}
            onChange={(event) => onFilter(event.target.value)}
            placeholder="Filter annotations"
            aria-label="Filter annotations"
            data-testid="object-filter"
            className="min-w-0 flex-1 bg-transparent text-xs outline-none placeholder:text-muted-foreground"
          />
        </label>
      </div>
    </>
  );
}

/** ↑/↓ between the rows' select surfaces, for a keyboard already in the list. */
function moveBetweenRows(event: KeyboardEvent<HTMLElement>): void {
  if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
  const surfaces = [...event.currentTarget.querySelectorAll<HTMLElement>("[data-row-select]")];
  const at = surfaces.findIndex((one) => one === document.activeElement);
  if (at < 0) return;
  event.preventDefault();
  surfaces[Math.min(Math.max(at + (event.key === "ArrowDown" ? 1 : -1), 0), surfaces.length - 1)]?.focus();
}

/**
 * The frame's tags on their own, for a host that opens them outside the panel —
 * the editor's rail. The same region, the same store and the same chips, so the
 * two surfaces cannot come to mean different things.
 */
export function TagsPanel({
  store,
  readOnly = false,
  review,
}: {
  readonly store: AnnotatorStore;
  readonly readOnly?: boolean;
  readonly review?: TagReview;
}): JSX.Element | null {
  const snapshot = useAnnotatorSnapshot(store);
  const schema = snapshot.document.schema;
  const tagClasses = schema.classes.filter(isTaggableClass);
  if (tagClasses.length === 0) return null;
  return <TagRegion store={store} readOnly={readOnly} schema={schema} tagClasses={tagClasses} tagged={taggedClassNames(snapshot.document)} review={review} />;
}

type Snapshot = { readonly document: AnnotationDocument; readonly selection: Selection };

/**
 * The region's rows, after the filter, each keeping its number. Numbered by **draw
 * order**, never by position in the filtered list: the number is the object's identity
 * on the canvas, and renumbering it as somebody types would make the panel and the
 * picture disagree about which one is "3". Also how many of each class are on the
 * frame, for the classes region's rows.
 */
function panelRows(
  drawn: readonly Annotation[],
  scanDocument: ScanDocument | null,
  labels3D: readonly WireAnnotation[],
  layerClasses: readonly string[],
  filter: string,
) {
  const query = filter.trim().toLowerCase();
  const matches = (labelClass: string): boolean => labelClass.toLowerCase().includes(query);
  const cuboids = scanDocument === null ? [] : [...scanDocument.annotations.values()];
  const rows = drawn.map((annotation, index) => ({ annotation, index })).filter((row) => matches(row.annotation.label_class));
  const cuboidRows = cuboids.map((annotation, index) => ({ annotation, index: drawn.length + index })).filter((row) => matches(row.annotation.label_class));
  const rows3D = labels3D.map((label, index) => ({ label, index: drawn.length + cuboids.length + index })).filter((row) => matches(row.label.label_class));
  const perClass = new Map<string, number>();
  for (const name of [
    ...drawn.map((one) => one.label_class),
    ...cuboids.map((one) => one.label_class),
    ...labels3D.map((one) => one.label_class),
    ...layerClasses,
  ]) {
    perClass.set(name, (perClass.get(name) ?? 0) + 1);
  }
  return {
    rows,
    cuboidRows,
    rows3D,
    total: drawn.length + cuboids.length + labels3D.length,
    shownCount: rows.length + cuboidRows.length + rows3D.length,
    perClass,
  };
}

/** The panel's writes — each a command, each guarded against the identity a command would still execute. */
function panelWrites(store: AnnotatorStore, hiddenIds: ReadonlySet<string>, onHiddenChange: (hidden: ReadonlySet<string>) => void) {
  function toggleHidden(id: string): void {
    const next = new Set(hiddenIds);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    onHiddenChange(next);
  }

  function remove(id: string): void {
    // The same path the keyboard takes, so the command's label and the history
    // entry read identically however the delete was asked for.
    //
    // Guarded on the annotation still being there rather than on the command being
    // non-null — `removeAnnotationsCommand` always returns one, and executing an
    // identity command still drops a staged preview — the same trap
    // `delete-selection` has, seen from the panel.
    if (!store.document.annotations.has(id)) return;
    store.execute(removeAnnotationsCommand([id]));
  }

  function reassign(annotation: Annotation, labelClass: string): void {
    // Same class is the identity, and an identity command still drops a staged
    // preview — the `remove` guard's reason, one row over.
    //
    // Deliberately **no** `readOnly` check here: this function is only handed to a
    // row when the document can be written, so one would be unreachable — and an
    // unreachable guard is worse than none, because it makes the reachable one
    // untestable. Removing the real enforcement would then turn no test red, since
    // the second copy silently keeps the behaviour correct.
    if (labelClass === annotation.label_class) return;
    store.execute(
      replaceAnnotationCommand(reassignedAnnotation(store.document, annotation, labelClass)),
    );
  }

  return { toggleHidden, remove, reassign };
}

/** One attribute change, as one command — or none, when it is no change. */
function setAttribute(store: AnnotatorStore, id: string, name: string, value: AttributeValue | null): void {
  // Read from the store, not from the render that drew the row: a field commits on
  // blur and on unmount, which can land after the document moved on.
  const current = store.document.annotations.get(id);
  if (current === undefined) return;
  const next = withAttribute(current, name, value);
  // No change is no command — the identity trap `remove` and `reassign` guard too.
  if (next === current) return;
  store.execute(replaceAnnotationCommand(next));
}

/** The Annotations region's rows: the drawn objects, a scan's cuboids, then its read-only 3D labels. */
function AnnotationsList({
  store,
  snapshot,
  scan,
  scanSelection,
  rows,
  cuboidRows,
  rows3D,
  hiddenIds,
  trackMarks,
  classLocks,
  savedRecords,
  readOnly,
  formId,
  onEdit,
  onReturnFocus,
  writes: { toggleHidden, remove, reassign },
}: {
  readonly store: AnnotatorStore;
  readonly snapshot: Snapshot;
  readonly scan: AnnotatorPanelProps["scan"];
  readonly scanSelection: ReadonlySet<string> | null;
  readonly rows: ReturnType<typeof panelRows>["rows"];
  readonly cuboidRows: ReturnType<typeof panelRows>["cuboidRows"];
  readonly rows3D: ReturnType<typeof panelRows>["rows3D"];
  readonly hiddenIds: ReadonlySet<string>;
  readonly trackMarks: ReadonlyMap<string, TrackMark>;
  readonly classLocks: ReadonlyMap<string, ClassLock>;
  readonly savedRecords: ReadonlyMap<string, InferenceProvenance>;
  readonly readOnly: boolean;
  readonly formId: string | null;
  readonly onEdit: (annotation: Annotation) => void;
  readonly onReturnFocus: (() => void) | undefined;
  readonly writes: ReturnType<typeof panelWrites>;
}): JSX.Element {
  const schema = snapshot.document.schema;
  const colorOf = (labelClass: string): string => classColor(classNamed(snapshot.document, labelClass), labelClass);
  return (
    <ul className="flex flex-col gap-px" aria-label="Annotations">
      {rows.map(({ annotation, index }) => (
        <ObjectRow
          key={annotation.id}
          annotation={annotation}
          index={index}
          declared={classNamed(snapshot.document, annotation.label_class)}
          schema={schema}
          selected={snapshot.selection.has(annotation.id)}
          attributesOpen={formId === annotation.id}
          onEditAttributes={() => onEdit(annotation)}
          hidden={hiddenIds.has(annotation.id)}
          trackMark={trackMarks.get(annotation.id)}
          classLock={classLocks.get(annotation.id)}
          savedRecord={savedRecords.get(annotation.id)}
          onSelect={() => {
            store.select(selectOnly(annotation.id));
            onReturnFocus?.();
          }}
          onToggleVisible={() => toggleHidden(annotation.id)}
          {...(readOnly
            ? {}
            : {
                onRemove: () => remove(annotation.id),
                onReassign: (labelClass: string) => reassign(annotation, labelClass),
              })}
        />
      ))}
      {cuboidRows.map(({ annotation, index }) => (
        <CuboidRow
          key={annotation.id}
          annotation={annotation}
          index={index}
          kind={geometryLabel3D(annotation.geometry)}
          color={colorOf(annotation.label_class)}
          selected={scanSelection?.has(annotation.id) === true}
          hidden={hiddenIds.has(annotation.id)}
          trackMark={trackMarks.get(annotation.id)}
          onSelect={() => {
            scan?.store.select(selectOnly(annotation.id));
            onReturnFocus?.();
          }}
          onToggleVisible={() => toggleHidden(annotation.id)}
          onRemove={readOnly || scan?.onRemove == null ? null : () => scan.onRemove?.(annotation.id)}
        />
      ))}
      {rows3D.map(({ label, index }) => (
        <Label3DRow
          key={label.id}
          index={index}
          labelClass={label.label_class}
          kind={geometryLabel3D(label.geometry)}
          color={colorOf(label.label_class)}
        />
      ))}
    </ul>
  );
}

/**
 * A recipe, written or edited in a modal over the Dataset page, on one page.
 *
 * ## One page, two panes
 *
 * The header names what is being done (*New recipe*, *Edit recipe*), a strip
 * under it holds the name and the model, and the body is two panes: the
 * controls on the left (resize, then augmentation) and, on the right, what
 * they make — a picture of one training image through the recipe and the
 * images it writes for the release the dialog was opened from. Narrower than
 * 40rem the right pane drops under the controls. The bottom bar is Cancel and
 * the save. The controls scroll inside the frame, so the bar is always there.
 *
 * ## What holds the save
 *
 * The first problem down the page holds the save. It is said once, beside the
 * buttons, and the field it is about points at it. A save that was refused
 * says why in the same place, until the draft changes.
 *
 * ## Nothing is lost by closing
 *
 * Escape, the close button, Cancel or a press outside asks the host to close,
 * and the host asks the dialog (`RecipeEditorHandle`) whether its draft holds
 * unsaved work before it closes; when it does, the host asks the person
 * (`DiscardRecipeDialog`). The draft is never mirrored into the host.
 *
 * ## Saving
 *
 * Save is a create for a new recipe and a whole-replace `PUT` at the stored
 * name for one that exists. Success is a view of its own — the recipe's name
 * and what it does — because it is the thing the person came to do.
 *
 * Recipes belong to the project; the release is context only, for the
 * picture, the counts and which operations it can take, and the dialog works
 * without one.
 *
 * ## The catalog
 *
 * The presets (`GET /recipe-presets`) are the same kind of read; the picker is
 * absent while they have not loaded, and a failed read costs nothing else. The
 * classes a balance targets are the release's schema version's, else the
 * project's newest.
 *
 * The augmentations are the server's catalog (`GET /augmentation-operations`),
 * read once: a row per operation, its parameters drawn from what it declares.
 * With a release and a model, each row also carries the resolver's verdict for
 * them (`assessment.ts`); the dialog judges nothing itself.
 */

import { useImperativeHandle, useRef, useState, type JSX, type ReactNode, type Ref } from "react";

import { Button, cn, Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle, FieldError } from "@robomous/ui-core";
import { refusalProse } from "../../../data/refusals";
import { formatCount } from "../../../lib/format";
import { ErrorState, LoadingState } from "../../../patterns/AsyncStates";
import {
  useAugmentationOperations,
  useCreatePreprocessingRecipe,
  useDeletePreprocessingRecipe,
  useExportTargets,
  useRecipePresets,
  useSchemaVersions,
  usePreprocessingRecipes,
  useUpdatePreprocessingRecipe,
  type AugmentOperation,
  type ExportTarget,
  type PreprocessingRecipe,
  type Release,
  type SchemaVersion,
} from "../../queries";
import { useAssessments } from "./assessment";
import { BalanceFields } from "./balance";
import { ConsequencePane } from "./consequence";
import { AugmentFields, Basics, SizeFields, usePeek } from "./fields";
import { PresetPicker } from "./presets";
import { useRecipeFlow, type RecipeFlow, type Stored } from "./flow";
import { RecipeHeader, SaveBar, Saved } from "./frame";
import { EASE_OUT, pageProblem } from "./words";

/** The recipe the dialog shows: a name, or `null` for one being written. */
export interface OpenRecipe {
  readonly name: string | null;
  /** Counts openings, so reopening a recipe starts its draft afresh. */
  readonly session: number;
}

/** What a host may ask the open dialog — whether closing it now would lose work. */
export interface RecipeEditorHandle {
  readonly hasUnsavedChanges: () => boolean;
}

export interface RecipeDialogProps {
  readonly projectId: string;
  /** The release the recipe is being written for, when there is one: its picture and counts come from it. */
  readonly release?: Release | undefined;
  /** The model the release's export has chosen, if any: what the release is judged for while the recipe names none. */
  readonly exportTarget?: string | undefined;
  /** `null` while the dialog is closed. */
  readonly recipe: OpenRecipe | null;
  readonly editor: Ref<RecipeEditorHandle>;
  /** Escape, the close button, a press outside, or *Done*. */
  readonly onRequestClose: () => void;
  /** Saved under this name: the shelf's selection should follow it. */
  readonly onSaved: (name: string) => void;
}

/** The recipe last shown, kept while the dialog plays its exit. */
function useLastShown(recipe: OpenRecipe | null): OpenRecipe | null {
  const [last, setLast] = useState(recipe);
  // By value: the host builds the object afresh on every render.
  if (recipe !== null && (recipe.session !== last?.session || recipe.name !== last.name)) setLast(recipe);
  return recipe ?? last;
}

export function RecipeDialog({ projectId, release, exportTarget, recipe, editor, onRequestClose, onSaved }: RecipeDialogProps): JSX.Element {
  const shown = useLastShown(recipe);
  return (
    <Dialog open={recipe !== null} onOpenChange={(next) => !next && onRequestClose()}>
      <DialogContent
        data-testid="recipe-dialog"
        // The dialog itself takes focus, not its first control: a ring on the
        // close button the moment it opens reads as "press me to leave".
        onOpenAutoFocus={(event) => {
          event.preventDefault();
          (event.currentTarget as HTMLElement | null)?.focus();
        }}
        // A workspace for a desktop: the editor takes the window up to 96rem wide and tall,
        // so the controls and the preview have room; the saved view's sentence reads best at
        // 24rem. The width follows the view (250ms). A container, so the panes stack by the
        // dialog's own width rather than the window's.
        className={cn(
          "@container flex max-h-[calc(100dvh-2rem)] w-[min(96rem,calc(100vw-2rem))] max-w-[calc(100vw-2rem)] flex-col gap-0 overflow-hidden overscroll-contain p-0 text-xs/relaxed outline-none sm:max-w-[calc(100vw-2rem)]",
          "has-[[data-testid=recipe-body]]:h-[min(64rem,calc(100dvh-2rem))]",
          "has-[[data-testid=recipe-saved]]:w-[24rem]",
          "transition-[width] duration-250 motion-reduce:transition-none",
          EASE_OUT,
        )}
      >
        {shown !== null && (
          <Session
            // Keyed on the opening: a rename the host follows (`onSaved`)
            // changes the name and must not start a new draft.
            key={shown.session}
            projectId={projectId}
            release={release}
            exportTarget={exportTarget === "" ? undefined : exportTarget}
            name={shown.name}
            editor={editor}
            onRequestClose={onRequestClose}
            onSaved={onSaved}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}

interface SessionProps {
  readonly projectId: string;
  readonly release: Release | undefined;
  readonly exportTarget: string | undefined;
  readonly name: string | null;
  readonly editor: Ref<RecipeEditorHandle>;
  readonly onRequestClose: () => void;
  readonly onSaved: (name: string) => void;
}

/** Waits for what the draft starts from — the stored recipe and the catalogs — then opens it. */
function Session({ projectId, release, exportTarget, name, editor, onRequestClose, onSaved }: SessionProps): JSX.Element {
  const recipes = usePreprocessingRecipes(projectId);
  const targets = useExportTargets();
  const operations = useAugmentationOperations();
  // Only the opening name decides what loads: a save that renames the recipe is
  // the session's own news, not a reason to start again.
  const opening = useRef(name).current;

  if (recipes.isError) {
    return (
      <Before context={opening}>
        <div className="grid place-items-center p-8" data-testid="recipe-dialog-error">
          <ErrorState message={refusalProse(recipes.error)} onRetry={() => void recipes.refetch()} />
        </div>
      </Before>
    );
  }
  if (recipes.data === undefined || !settled(targets) || !settled(operations)) {
    return (
      <Before context={opening}>
        <div className="px-4 py-3">
          <LoadingState rows={3} />
        </div>
      </Before>
    );
  }
  const opened = openedRecipe(opening, recipes.data.items);
  if (opened === "missing") {
    return (
      <Before context={opening}>
        <div className="grid place-items-center p-8 text-center" data-testid="recipe-dialog-missing">
          <p className="max-w-sm text-sm text-pretty text-muted-foreground">
            This project has no recipe called {opening} any more. It may have been renamed or deleted elsewhere.
          </p>
        </div>
      </Before>
    );
  }
  const catalog = targets.data?.items ?? [];
  return (
    <Editor
      projectId={projectId}
      release={release}
      exportTarget={exportTarget}
      opened={opened}
      seed={opening === null ? lastExportedTarget(recipes.data.items, catalog) : undefined}
      catalog={catalog}
      operations={operations.data ?? []}
      operationsFailure={operationsNotice(operations.isError ? operations.error : null, () => void operations.refetch())}
      notice={targetsNotice(targets.isError ? targets.error : null, catalog.length, () => void targets.refetch())}
      usage={usedBy(opening, recipes.data.items, catalog)}
      editor={editor}
      onRequestClose={onRequestClose}
      onSaved={onSaved}
    />
  );
}

/** A read that has answered, with data or with a failure the editor says in place. */
function settled(query: { readonly data: unknown; readonly isError: boolean }): boolean {
  return query.data !== undefined || query.isError;
}

/** The stored recipe the dialog opens, `null` for a new one, or `"missing"` when the name is gone. */
function openedRecipe(opening: string | null, recipes: readonly PreprocessingRecipe[]): Stored | null | "missing" {
  if (opening === null) return null;
  const stored = recipes.find((one) => one.name === opening);
  return stored === undefined ? "missing" : { name: stored.name, spec: stored.spec };
}

/** The model the project last exported a recipe with: the likeliest one for a new recipe. */
function lastExportedTarget(recipes: readonly PreprocessingRecipe[], catalog: readonly ExportTarget[]): ExportTarget | undefined {
  const last = recipes.map((one) => one.used_by?.target).find((one) => one != null);
  return catalog.find((one) => one.name === last);
}

function operationsNotice(failed: unknown, onRetry: () => void): ReactNode {
  if (failed === null) return undefined;
  return (
    <div data-testid="recipe-operations-error">
      <ErrorState message={`${refusalProse(failed)} The augmentations cannot be listed; the recipe keeps the ones it has.`} onRetry={onRetry} />
    </div>
  );
}

/** The header over what stands before the draft opens. */
function Before({ context, children }: { readonly context: string | null; readonly children: JSX.Element }): JSX.Element {
  return (
    <>
      <RecipeHeader editing={context} />
      {children}
    </>
  );
}

/** The save: a create or a whole-replace, and what became of the last one. */
function useRecipeSave(projectId: string, flow: RecipeFlow, onSaved: (name: string) => void) {
  const create = useCreatePreprocessingRecipe(projectId);
  const update = useUpdatePreprocessingRecipe(projectId);
  const [done, setDone] = useState<"created" | "updated" | null>(null);
  // The draft the last save sent: once the person changes it, a refusal of it is old news.
  const [sent, setSent] = useState<RecipeFlow["draft"] | null>(null);
  const failure = sent === flow.draft ? (create.error ?? update.error ?? null) : null;

  function save(): void {
    const spec = flow.spec;
    if (spec === null) return;
    const name = flow.name.trim();
    const settled = {
      onSuccess: (saved: PreprocessingRecipe) => {
        setDone(flow.stored === null ? "created" : "updated");
        flow.settle({ name: saved.name, spec: saved.spec });
        onSaved(saved.name);
      },
    };
    create.reset();
    update.reset();
    setSent(flow.draft);
    if (flow.stored === null) create.mutate({ name, spec }, settled);
    else update.mutate({ current: flow.stored.name, name, spec }, settled);
  }

  function again(): void {
    create.reset();
    update.reset();
    setDone(null);
  }

  return { saving: create.isPending || update.isPending, refusal: failure === null ? undefined : refusalProse(failure), done, save, again };
}

interface EditorProps {
  readonly projectId: string;
  readonly release: Release | undefined;
  readonly exportTarget: string | undefined;
  readonly opened: Stored | null;
  readonly seed: ExportTarget | undefined;
  readonly catalog: readonly ExportTarget[];
  readonly operations: readonly AugmentOperation[];
  readonly operationsFailure: ReactNode;
  readonly notice: ReactNode;
  readonly usage: string | undefined;
  readonly editor: Ref<RecipeEditorHandle>;
  readonly onRequestClose: () => void;
  readonly onSaved: (name: string) => void;
}

function Editor({ projectId, release, exportTarget, opened, seed, catalog, operations, operationsFailure, notice, usage, editor, onRequestClose, onSaved }: EditorProps): JSX.Element {
  const flow = useRecipeFlow(catalog, operations, opened, seed);
  // The recipe's own model first, as the person chose it here; else the export's.
  const assessments = useAssessments(release, flow.draft.target === "" ? exportTarget : flow.draft.target, operations, flow.spec);
  const { saving, refusal, done, save, again } = useRecipeSave(projectId, flow, onSaved);
  const { peek, on } = usePeek();
  const presets = useRecipePresets();
  const schemas = useSchemaVersions(projectId);
  const classes = classNamesOf(schemas.data?.items ?? [], release);
  const problem = pageProblem(flow);
  // The save needs the whole recipe sound and, for a stored one, a change to save.
  const blocked = problem !== undefined || flow.spec === null || (flow.stored !== null && !flow.dirty);

  useImperativeHandle(editor, () => ({ hasUnsavedChanges: () => done === null && flow.dirty }), [done, flow.dirty]);

  if (done !== null) return <Saved flow={flow} done={done} onAgain={again} onClose={onRequestClose} />;

  return (
    <form
      className="flex min-h-0 flex-1 flex-col"
      data-testid="recipe-editor"
      data-mode={flow.stored === null ? "create" : "edit"}
      onSubmit={(event) => {
        event.preventDefault();
        if (blocked || saving) return;
        save();
      }}
    >
      <RecipeHeader editing={flow.stored?.name ?? null} />
      <Basics flow={flow} notice={notice} usage={usage} />
      {/* One scroll for both panes while they stack; side by side, the controls scroll on their own. */}
      <div className="grid min-h-0 flex-1 overflow-y-auto @min-[40rem]:grid-cols-[minmax(0,1fr)_20rem] @min-[68rem]:grid-cols-[minmax(0,1fr)_24rem] @min-[88rem]:grid-cols-[minmax(0,1fr)_30rem] @min-[40rem]:overflow-hidden" data-testid="recipe-body">
        <div className="@container flex min-w-0 flex-col gap-5 px-5 py-4 @min-[40rem]:overflow-y-auto @min-[68rem]:grid @min-[68rem]:grid-cols-2 @min-[68rem]:grid-rows-[auto_auto_1fr] @min-[68rem]:content-start @min-[68rem]:gap-x-8 @min-[68rem]:px-6" data-testid="recipe-controls">
          <PresetPicker flow={flow} presets={presets.data ?? []} />
          <SizeFields flow={flow} peekOn={on} />
          <div className="min-w-0 @min-[44rem]:col-start-2 @min-[44rem]:row-span-3 @min-[44rem]:row-start-1">
            <AugmentFields flow={flow} verdicts={assessments.verdicts} failure={operationsFailure} />
          </div>
          <BalanceFields flow={flow} classes={classes} />
        </div>
        <ConsequencePane projectId={projectId} release={release} flow={flow} peek={peek} assessments={assessments} />
      </div>
      <SaveBar
        editing={flow.stored !== null}
        message={problem ?? refusal}
        messageKind={problem !== undefined ? "problem" : refusal !== undefined ? "refusal" : undefined}
        blocked={blocked}
        saving={saving}
        onCancel={onRequestClose}
      />
    </form>
  );
}

/** The class names of the release's schema version, else of the newest one. */
function classNamesOf(versions: readonly SchemaVersion[], release: Release | undefined): readonly string[] {
  const newest = [...versions].sort((a, b) => b.version - a.version)[0];
  const schema = release === undefined ? newest : (versions.find((one) => one.version === release.schema_version) ?? newest);
  return schema?.classes.map((one) => one.name) ?? [];
}

function targetsNotice(failed: unknown, count: number, onRetry: () => void): ReactNode {
  if (failed !== null) {
    return (
      <div data-testid="recipe-targets-error">
        <ErrorState message={`${refusalProse(failed)} Try again to choose a model.`} onRetry={onRetry} />
      </div>
    );
  }
  if (count > 0) return undefined;
  return (
    <p className="text-pretty text-muted-foreground" data-testid="recipe-targets-empty">
      No exporters are installed on this server, so there is no model to choose. The recipe still applies to every export.
    </p>
  );
}

function usedBy(name: string | null, recipes: readonly PreprocessingRecipe[], catalog: readonly ExportTarget[]): string | undefined {
  const usage = recipes.find((one) => one.name === name)?.used_by;
  if (usage == null) return undefined;
  const exporter = usage.target === null ? usage.format : (catalog.find((one) => one.name === usage.target)?.label ?? usage.target);
  const earlier = usage.export_count - 1;
  return `The ${usage.release_tag} ${exporter} export${earlier > 0 ? ` and ${formatCount(earlier)} earlier` : ""}`;
}

/** Asked before a close would throw a draft's unsaved work away. */
export function DiscardRecipeDialog({
  name,
  open,
  onKeep,
  onDiscard,
}: {
  readonly name: string | null;
  readonly open: boolean;
  readonly onKeep: () => void;
  readonly onDiscard: () => void;
}): JSX.Element {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onKeep()}>
      <DialogContent data-testid="recipe-discard-dialog" showCloseButton={false}>
        <DialogTitle>{name === null ? "Discard the new recipe?" : `Discard changes to ${name}?`}</DialogTitle>
        <DialogDescription>{name === null ? "Nothing has been saved yet." : "The recipe keeps what was last saved."} Nothing else on the page changes.</DialogDescription>
        <DialogFooter>
          <Button variant="outline" data-testid="recipe-keep-editing" onClick={onKeep}>
            Keep editing
          </Button>
          <Button variant="destructive" data-testid="recipe-discard-changes" onClick={onDiscard}>
            {name === null ? "Discard recipe" : "Discard changes"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/**
 * The delete confirmation. What a delete reaches is small and fully known —
 * the recipe alone. An export that already ran carries its own copy, so the
 * sentence says that and nothing it cannot source.
 */
export function DeleteRecipeDialog({
  name,
  projectId,
  onClose,
  onDeleted,
}: {
  readonly name: string | null;
  readonly projectId: string;
  readonly onClose: () => void;
  readonly onDeleted: (name: string) => void;
}): JSX.Element {
  const remove = useDeletePreprocessingRecipe(projectId);
  return (
    <Dialog
      open={name !== null}
      onOpenChange={(next) => {
        if (next) return;
        remove.reset();
        onClose();
      }}
    >
      <DialogContent data-testid="delete-recipe-dialog">
        <DialogTitle>Delete {name}?</DialogTitle>
        <DialogDescription>
          The recipe is removed from this project and can no longer be chosen at export. Releases already exported through it keep their files: an export carries its own copy
          of the recipe it ran.
        </DialogDescription>
        {remove.isError && <FieldError data-testid="delete-recipe-error">{refusalProse(remove.error)}</FieldError>}
        <DialogFooter>
          <Button variant="outline" data-testid="delete-recipe-cancel" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            data-testid="delete-recipe-submit"
            disabled={remove.isPending}
            onClick={() =>
              name !== null &&
              remove.mutate(name, {
                onSuccess: () => {
                  onClose();
                  onDeleted(name);
                },
              })
            }
          >
            {remove.isPending ? "Deleting…" : "Delete recipe"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

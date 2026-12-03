/**
 * New project's state, apart from how it is drawn: the five steps, what each
 * still needs, and Create — the writes it makes, one after another, against
 * the real server.
 *
 * ## Add images, before the project exists
 *
 * The Assets and Batch steps are Add images' own: its flow (`useAddImagesFlow`)
 * holds the files, what they turned out to be, a clip's cut and the new
 * batch's name. It is mounted here with no project — nothing it does before a
 * launch needs one — and Create hands it the new project's id. Its mutations
 * are bound to the id of the render they run in, so each write after the
 * project's own is started from an effect, once that render has the id.
 *
 * ## Nothing is saved until Create
 *
 * Closing before it loses what was entered (asked first, `lossOf`). From Create
 * on, the project exists: a write that fails is said with Try again from where
 * it stopped (never a second project), and the project can be opened as it
 * stands.
 */

import { useEffect, useRef, useState } from "react";

import { refusalProse } from "../../data/refusals";
import { decodeProse } from "../addImages/clipDerived";
import { NEW_BATCH } from "../addImages/intoTarget";
import { chosenLabel } from "../addImages/uploadWords";
import { useAddImagesFlow, type AddImagesFlow } from "../addImages/useAddImagesFlow";
import { useCreateProject, useCreateSchemaVersion, useOfferedGeometries, type OfferedGeometries } from "../queries";
import {
  assetsBlocker,
  batchBlocker,
  batchNamed,
  blankClass,
  clashes,
  keptClasses,
  lossOf,
  nameProblem,
  phasesFor,
  schemaClasses,
  STEPS,
  type AssetFacts,
  type DraftClass,
  type Phase,
  type StepId,
} from "./newProjectRules";

interface Form {
  /** The step shown, as an index into `STEPS`. */
  readonly at: number;
  /** The furthest step reached; the stepper goes back to any step up to it. */
  readonly reached: number;
  readonly direction: 1 | -1;
  readonly name: string;
  readonly description: string;
  readonly classes: readonly DraftClass[];
}

/** A fresh walk: the Classes step opens on one empty row, so its columns are on screen from the start. */
function blankForm(): Form {
  return { at: 0, reached: 0, direction: 1, name: "", description: "", classes: [blankClass([])] };
}

export interface NewProject {
  readonly form: Form;
  readonly step: StepId;
  readonly patch: (next: Partial<Pick<Form, "name" | "description" | "classes">>) => void;
  readonly offered: OfferedGeometries;
  readonly flow: AddImagesFlow;
  /** Per step, why Continue is off — `null` once the step is complete. */
  readonly blockers: Record<StepId, string | null>;
  /** Per step, what was entered, in a few words — `null` until there is something. */
  readonly answers: Record<StepId, string | null>;
  readonly nameError: string | null;
  readonly clashes: ReadonlyMap<string, string>;
  readonly kept: readonly DraftClass[];
  /** What the new batch's field suggests, and the name it will be made with. */
  readonly suggestion: string;
  readonly batchName: string;
  readonly canGo: (to: number) => boolean;
  readonly go: (to: number) => void;
  readonly next: () => void;
  readonly back: () => void;
  readonly loss: string | null;
  /** Forget everything entered. */
  readonly reset: () => void;
  /** Create has been pressed: the writes below are under way, done, or stopped. */
  readonly creating: boolean;
  /** Every write landed: the project has its classes and its draft batch. */
  readonly done: boolean;
  readonly phases: readonly Phase[];
  /** The write under way (or stopped), once Create is pressed. */
  readonly phase: Phase | null;
  /** Why the write under way stopped, in a sentence — `null` while it runs. */
  readonly failure: string | null;
  readonly retry: () => void;
  /** Back to editing, while no project exists yet — the project's own write was refused. */
  readonly stop: () => void;
  readonly projectId: string | null;
}

/** What the Assets and Batch steps read off the flow. */
function factsOf(flow: AddImagesFlow): AssetFacts {
  const clip = flow.clip;
  return {
    kind: flow.kind,
    canDecode: flow.canDecode,
    frame: flow.frame !== null,
    clip: { read: clip.inspection !== null || clip.unreadable !== null, decodable: clip.decodable, importable: clip.importable },
  };
}

/** The clip's own failure, or its commit's, or its start's — whichever stopped it. */
function clipFailure(flow: AddImagesFlow): string | null {
  const clip = flow.clip;
  if (clip.failure !== null) return decodeProse(clip.failure);
  if (clip.commit.isError) return refusalProse(clip.commit.error);
  if (clip.start.isError) return refusalProse(clip.start.error);
  return null;
}

/** Why filling the batch stopped: the launch refused, the run failed, or it settled with nothing added. */
function fillFailure(flow: AddImagesFlow): string | null {
  if (flow.kind === "video") return clipFailure(flow);
  if (flow.run.start.isError) return refusalProse(flow.run.start.error);
  if (!flow.run.settled) return null;
  if (flow.run.job?.state === "failed") return "Filling the batch stopped. Try again, or open the project and add the files from its Overview.";
  return flow.batchId === null ? "None of the files could be added, so no batch was made." : null;
}

/** Why each step's Continue is off — `null` once it is complete. */
function blockersOf(nameError: string | null, kept: readonly DraftClass[], clashing: ReadonlyMap<string, string>, facts: AssetFacts): Record<StepId, string | null> {
  const classes = kept.length === 0 ? "Add a class to continue." : clashing.size > 0 ? "Rename the class marked in red to continue." : null;
  return { details: nameError, classes, assets: assetsBlocker(facts), batch: batchBlocker(facts), review: null };
}

/** What each step shows in the stepper once done, in a few words. */
function answersOf(name: string, kept: readonly DraftClass[], flow: AddImagesFlow, batchName: string): Record<StepId, string | null> {
  return {
    details: name.trim() === "" ? null : name.trim(),
    classes: kept.length === 0 ? null : `${kept.length} ${kept.length === 1 ? "class" : "classes"}`,
    assets: flow.files.length === 0 ? null : chosenLabel(flow.files, flow.kind),
    batch: batchName === "" ? null : `“${batchName}”`,
    review: null,
  };
}

/** Why the write under way stopped, or `null` while it runs. */
function failureOf(phase: Phase | null, refusals: { readonly project: unknown; readonly schema: unknown }, flow: AddImagesFlow): string | null {
  if (phase === "project") return refusals.project === null ? null : refusalProse(refusals.project);
  if (phase === "schema") return refusals.schema === null ? null : refusalProse(refusals.schema);
  if (phase === "upload") return flow.register.isError ? refusalProse(flow.register.error) : null;
  return phase === "fill" ? fillFailure(flow) : null;
}

export function useNewProject({ open, taken }: { readonly open: boolean; readonly taken: readonly string[] }): NewProject {
  const [form, setForm] = useState<Form>(blankForm);
  const [projectId, setProjectId] = useState<string | null>(null);
  const [stage, setStage] = useState<Phase | null>(null);
  // Bumped by Try again, so the write that stopped is started once more.
  const [attempt, setAttempt] = useState(0);
  const flow = useAddImagesFlow(projectId ?? "");
  const create = useCreateProject();
  const schema = useCreateSchemaVersion(projectId ?? "");
  const offered = useOfferedGeometries(open);
  const started = useRef<string | null>(null);

  const step = STEPS[form.at] ?? "details";
  const facts = factsOf(flow);
  const kept = keptClasses(form.classes);
  const clashing = clashes(form.classes);
  const nameError = nameProblem(form.name, taken);
  const suggestion = flow.kind === "video" ? (flow.files[0]?.name ?? "") : flow.suggestedName;
  const batchName = batchNamed(flow.target.name, suggestion);
  const phases = phasesFor(flow.kind);
  // Uploading is over once the source is registered; the batch is filled from it.
  const phase: Phase | null = stage === "upload" && flow.source !== null ? "fill" : stage;

  const blockers = blockersOf(nameError, kept, clashing, facts);
  const answers = answersOf(form.name, kept, flow, batchName);
  const failure = failureOf(phase, { project: create.error, schema: schema.error }, flow);

  function reset(): void {
    setForm(blankForm());
    setProjectId(null);
    setStage(null);
    started.current = null;
    create.reset();
    schema.reset();
    flow.restart();
  }

  function startProject(): void {
    started.current = "project";
    create.mutate(
      // An empty description is `null`, not `""`: the field is nullable on the wire.
      { name: form.name.trim(), description: form.description.trim() === "" ? null : form.description.trim() },
      {
        onSuccess: (made) => {
          setProjectId(made.id);
          setStage("schema");
        },
      },
    );
  }

  // Every write after the project's own runs from the render that has its id.
  // `started` keeps each to one start per attempt.
  useEffect(() => {
    if (projectId === null || phase === null || phase === "project") return;
    const key = `${phase}-${attempt}`;
    if (started.current === key) return;
    started.current = key;
    if (phase === "schema") {
      schema.mutate(
        { classes: schemaClasses(form.classes), provenance: "curated" },
        { onSuccess: () => setStage(flow.kind === "video" ? "fill" : "upload") },
      );
    } else if (phase === "upload") {
      flow.upload();
    } else {
      flow.launch();
    }
  }, [projectId, phase, attempt, schema, form.classes, flow]);

  // The batch is filled: the dialog says so, and opening the project is one press.
  const done = phase === "fill" && flow.settled && flow.batchId !== null && failure === null;

  const canGo = (to: number): boolean => stage === null && to !== form.at && to <= form.reached && STEPS.slice(0, to).every((one) => blockers[one] === null);
  const moveTo = (to: number): void => setForm((was) => ({ ...was, at: to, reached: Math.max(was.reached, to), direction: to >= was.at ? 1 : -1 }));

  return {
    form,
    step,
    patch: (next) => setForm((was) => ({ ...was, ...next })),
    offered,
    flow,
    blockers,
    answers,
    nameError,
    clashes: clashing,
    kept,
    suggestion,
    batchName,
    canGo,
    go: (to) => {
      if (canGo(to)) moveTo(to);
    },
    next: () => {
      if (blockers[step] !== null || stage !== null) return;
      if (step !== "review") {
        moveTo(form.at + 1);
        return;
      }
      // The batch's name is said once, on the Batch step; a blank field takes the suggestion.
      flow.setTarget({ choice: NEW_BATCH, name: batchName });
      setStage("project");
      startProject();
    },
    back: () => {
      if (form.at > 0 && stage === null) moveTo(form.at - 1);
    },
    loss: lossOf({ name: form.name, classes: kept.length, files: flow.files.length }),
    reset,
    creating: stage !== null,
    done,
    phases,
    phase,
    failure,
    retry: () => {
      if (phase === "project") {
        create.reset();
        startProject();
        return;
      }
      if (phase === "schema") schema.reset();
      else if (phase === "upload") flow.register.reset();
      else if (flow.kind === "video") flow.clip.reset();
      else flow.run.reset();
      setAttempt((was) => was + 1);
    },
    stop: () => {
      if (projectId !== null) return;
      setStage(null);
      create.reset();
    },
    projectId,
  };
}

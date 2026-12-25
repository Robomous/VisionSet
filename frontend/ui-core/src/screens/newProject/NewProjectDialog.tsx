/**
 * New project: one dialog, five required steps — Details, Classes, Assets,
 * Batch, Review — listed down its side, so a project is never made empty. It
 * opens on its Overview with its classes as version 1 and its first assets in
 * a draft batch waiting for review.
 *
 * ## The stepper
 *
 * The steps hang off a hairline down the side: a 24px marker each on the
 * muted surface — a check once done, a dashed ring on the current step, the
 * number on a step ahead — then the step's name and, under it, what it asks
 * (or, once done, what was entered). A step ahead is muted; nothing else marks
 * the current one, so there is no bar and no count. Any reached step is one
 * press away; a step after an unfinished one is not, and the footer says why
 * Continue is off beside it.
 *
 * ## Sized to the step
 *
 * The dialog takes the width its step needs (a name is narrow, the class rows
 * are wide) and its height follows the content, both as a transition on the
 * dialog itself (300 ms on the strong ease-out; none under reduced motion).
 * Each step's content comes in from the side the walk is heading.
 *
 * ## Reused, not redrawn
 *
 * The class rows use the Classes page's colour, shapes and attributes; Assets
 * and Batch are Add images' own upload step and settings (`SettingsStep`), on
 * a flow that has no project until Create (`useNewProject`). Create's writes
 * are an activity card (`CreationRun`).
 */

import { Check, CircleDashed, X } from "lucide-react";
import { useEffect, useId, useRef, useState, type JSX, type ReactNode } from "react";

import { Badge, Button, Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle, Input, Label, Textarea, cn } from "@robomous/ui-core";
import { formatBytes, formatCount } from "../../lib/format";
import { swatchOf } from "../../patterns/classFieldsRules";
import { EASE } from "../addImages/motion";
import { SettingsStep } from "../addImages/SettingsStep";
import { UploadStep } from "../addImages/UploadStep";
import { MorphHeight } from "../../patterns/MorphHeight";
import { useProjects } from "../queries";
import { ClassRows } from "./ClassRows";
import { CreationRun } from "./CreationRun";
import { STEP_ASK, STEP_TITLE, STEPS, type StepId } from "./newProjectRules";
import { useNewProject, type NewProject } from "./useNewProject";

const NAME_ID = "new-project-name";
const HEADING_ID = "new-project-step";

/** What each step is for, in a line over its work. */
const ABOUT: Record<StepId, string> = {
  details: "Only the name is required. Nothing is saved until you create the project.",
  classes: "Name each thing you'll label and choose how it's drawn.",
  assets: "They upload when you create the project.",
  batch: "Your assets go into a new draft batch, so you can review them before anyone labels them.",
  review: "Creating saves the classes as version 1 and puts the assets in the draft batch. The project then opens on its Overview.",
};

/** The width each step needs, stepper included — no more. */
function widthOf(project: NewProject): string {
  if (project.creating) return "46rem";
  switch (project.step) {
    case "details":
      return "40rem";
    case "classes":
      return "54rem";
    case "assets":
      return "48rem";
    case "batch":
      return project.flow.kind === "video" ? "52rem" : "40rem";
    case "review":
      return "46rem";
  }
}

/** A press: 0.96 in 100 ms, and only the scale and the fill move. */
const PRESS = "transition-[background-color,scale] duration-100 ease-out active:scale-[0.96] motion-reduce:transition-none";

/** The step's one action: the design system's primary button. */
const GO = cn("shrink-0", PRESS);

/** A press inside something the dialog opened — a list, a popover, a menu — is not a press outside it. */
const OPENED_FROM_IT = "[role=menu], [role=listbox], [role=dialog], [role=tooltip], [data-radix-popper-content-wrapper], [data-slot^='combobox']";

export function NewProjectDialog({
  open,
  onClose,
  onCreated,
}: {
  readonly open: boolean;
  readonly onClose: () => void;
  /**
   * Where a created project lands — its Overview. A callback rather than a
   * route, because `ui-core` may not import a router.
   */
  readonly onCreated: (projectId: string) => void;
}): JSX.Element {
  const projects = useProjects();
  const taken = (projects.data?.items ?? []).map((one) => one.name);
  const [asking, setAsking] = useState(false);
  const finish = (projectId: string): void => {
    onClose();
    onCreated(projectId);
  };
  const project = useNewProject({ open, taken });
  useStepFocus(open, project);

  const close = (): void => {
    project.reset();
    onClose();
  };
  /**
   * Every way out asks before losing what was entered. While a write runs there
   * is none; once the project exists — done, or stopped partway — closing loses
   * nothing, since it is on the list as it stands.
   */
  const running = project.creating && !project.done && project.failure === null;
  const request = (): void => {
    if (running) return;
    if (project.projectId !== null || project.loss === null) close();
    else setAsking(true);
  };

  return (
    <>
      <Dialog open={open} onOpenChange={(next) => !next && request()}>
        <DialogContent
          showCloseButton={false}
          data-testid="create-project-dialog"
          className="flex max-h-[90dvh] max-w-[calc(100vw-2rem)] flex-col gap-0 overflow-hidden p-0 transition-[width] duration-300 sm:max-w-[calc(100vw-2rem)] motion-reduce:transition-none"
          style={{ width: widthOf(project), transitionTimingFunction: EASE }}
          onOpenAutoFocus={(event) => event.preventDefault()}
          onInteractOutside={(event) => {
            event.preventDefault();
            const target = event.target instanceof Element ? event.target : null;
            if (target?.closest(OPENED_FROM_IT) == null) request();
          }}
          onEscapeKeyDown={(event) => {
            event.preventDefault();
            // An Esc meant for an open list closes the list, not the dialog.
            const active = document.activeElement;
            if (active instanceof HTMLElement && active.getAttribute("aria-expanded") === "true") return;
            request();
          }}
        >
          <header className="flex shrink-0 items-center gap-3 py-3 pr-3 pl-5">
            <DialogTitle className="min-w-0 flex-1">New project</DialogTitle>
            <DialogDescription className="sr-only">Set up its classes and first assets in five steps. Nothing is saved until you create it.</DialogDescription>
            <Button variant="ghost" size="icon" className={PRESS} aria-label="Close" data-testid="create-project-close" disabled={running} onClick={request}>
              <X aria-hidden="true" />
            </Button>
          </header>
          <div className="flex min-h-0 flex-1 flex-col border-t border-border/70 sm:flex-row">
            <StepList project={project} />
            <MorphHeight view={`${project.step}-${project.creating ? "run" : "edit"}`} className="max-h-[calc(90dvh-7.5rem)] min-w-0 flex-1">
              <div className="px-5 pt-4 pb-5">
                <div
                  key={`${project.step}-${project.creating ? "run" : "edit"}`}
                  className={cn(
                    "transition-[translate,opacity] duration-[220ms] starting:opacity-0 motion-reduce:transition-none motion-reduce:starting:translate-x-0",
                    project.form.direction === 1 ? "starting:translate-x-4" : "starting:-translate-x-4",
                  )}
                  style={{ transitionTimingFunction: EASE }}
                >
                  <StepBody project={project} />
                </div>
              </div>
            </MorphHeight>
          </div>
          <Footer
            project={project}
            onOpenProject={(projectId) => {
              project.reset();
              finish(projectId);
            }}
          />
        </DialogContent>
      </Dialog>
      <DiscardGuard
        open={asking}
        loss={project.loss}
        onKeep={() => setAsking(false)}
        onDiscard={() => {
          setAsking(false);
          close();
        }}
      />
    </>
  );
}

/** Focus where a step's work starts — the name, the first class — else the step's line, once on arriving. */
function useStepFocus(open: boolean, project: NewProject): void {
  const { step, creating } = project;
  // Only on arriving at a step: typing in it must not move focus again.
  const video = project.flow.kind === "video";
  useEffect(() => {
    if (!open) return;
    const frame = requestAnimationFrame(() => {
      const target = focusTarget(step, creating, video);
      document.querySelector<HTMLElement>(target)?.focus({ preventScroll: true });
    });
    return () => cancelAnimationFrame(frame);
  }, [open, step, creating, video]);
}

/** Where focus goes on arriving at a step: the field its work starts in, else the step's line. */
function focusTarget(step: StepId, creating: boolean, video: boolean): string {
  if (creating) return `#${HEADING_ID}`;
  if (step === "details") return `#${NAME_ID}`;
  if (step === "classes") return `[data-testid="new-project-class"] input`;
  // A clip's step starts at its timeline, so only images and scans start at the name.
  if (step === "batch") return video ? `#${HEADING_ID}` : `[data-testid="batch-name"]`;
  return `#${HEADING_ID}`;
}

type StepState = "done" | "current" | "ahead";

/**
 * The steps down the side: a marker, the step's name, and the line under it.
 * The hairline between markers is drawn by each step but the last, from under
 * its marker to just above the next one. Below `sm` it is a row of markers with
 * only the current step named, the lines left out.
 */
function StepList({ project }: { readonly project: NewProject }): JSX.Element {
  const { form, blockers, answers } = project;
  return (
    <nav aria-label="Steps" className="shrink-0 border-b border-border/70 px-4 py-3 sm:w-48 sm:border-r sm:border-b-0 sm:py-5">
      <ol className="flex gap-4 overflow-x-auto sm:flex-col sm:gap-0 sm:overflow-visible">
        {STEPS.map((step, at) => {
          const current = at === form.at && !project.done;
          const done = project.done || (!current && (at < form.at || (at <= form.reached && blockers[step] === null && step !== "review")));
          const state: StepState = done ? "done" : current ? "current" : "ahead";
          const answer = answers[step];
          return (
            <li key={step} className="relative shrink-0 sm:pb-3 sm:last:pb-0" data-testid={`new-project-step-${step}`} data-state={state}>
              {at < STEPS.length - 1 && <span aria-hidden="true" className="absolute top-[2.125rem] -bottom-0.5 left-[11.5px] hidden w-px bg-border sm:block" />}
              <button
                type="button"
                disabled={!project.canGo(at)}
                aria-current={current ? "step" : undefined}
                onClick={() => project.go(at)}
                className={cn(
                  // The marker sits on the column's edge; the hover surface reaches 6px past it.
                  "-mx-1.5 flex w-[calc(100%+0.75rem)] items-start gap-3 rounded-lg px-1.5 py-1.5 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring/50 enabled:hover:bg-muted/60 disabled:cursor-default",
                  PRESS,
                )}
              >
                <StepMarker state={state} number={at + 1} />
                {/* Below `sm` only the current step is named on screen: the row holds five markers, not five names. */}
                <span className={cn("flex min-w-0 flex-1 flex-col gap-0.5 pt-0.5", !current && "max-sm:sr-only")}>
                                    <span className={cn("text-sm font-medium", state === "ahead" ? "text-muted-foreground" : "text-foreground")}>{STEP_TITLE[step]}</span>
                  {done && answer !== null ? (
                    <span className="hidden truncate text-xs text-muted-foreground sm:block" title={answer}>{answer}</span>
                  ) : (
                    <span className="hidden text-xs text-muted-foreground sm:block">{STEP_ASK[step]}</span>
                  )}
                </span>
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

/**
 * A step's marker: 24px on the muted surface. The check arrives the way a
 * contextual icon does — scale from 0.25, opacity, a 4px blur — in 300 ms;
 * under reduced motion it is simply there.
 */
function StepMarker({ state, number }: { readonly state: StepState; readonly number: number }): JSX.Element {
  return (
    <span className="grid size-6 shrink-0 place-items-center rounded-full bg-muted">
      {state === "done" ? (
        <Check
          className="size-3.5 text-foreground transition-[scale,opacity,filter] duration-300 ease-[cubic-bezier(0.2,0,0,1)] starting:scale-25 starting:opacity-0 starting:blur-[4px] motion-reduce:transition-none"
          strokeWidth={2.5}
          aria-label="Done"
        />
      ) : state === "current" ? (
        <CircleDashed className="size-3.5 text-foreground" strokeWidth={2} aria-label="Current" />
      ) : (
        <span className="text-[11px] font-medium text-muted-foreground tabular-nums">{number}</span>
      )}
    </span>
  );
}

/** The step's line — or, once Create is pressed, what is happening. */
function lineOf(project: NewProject): string {
  const name = project.form.name.trim();
  if (project.done) return `${name} is ready. Its batch “${project.batchName}” waits for your review on the Overview.`;
  if (project.creating) return `Creating ${name}. Keep this open until it's done.`;
  return ABOUT[project.step];
}

/** The step's line, then its work — or, once Create is pressed, the writes it makes. */
function StepBody({ project }: { readonly project: NewProject }): JSX.Element {
  const { form, step, flow } = project;
  return (
    <div className="flex flex-col gap-4">
      <p id={HEADING_ID} tabIndex={-1} className="max-w-prose text-xs text-pretty text-muted-foreground outline-none">
        {lineOf(project)}
      </p>
      {project.creating ? (
        <CreationRun project={project} />
      ) : (
        <>
          {step === "details" && <DetailsFields project={project} />}
          {step === "classes" && <ClassRows classes={form.classes} onChange={(classes) => project.patch({ classes })} offered={project.offered} clashes={project.clashes} />}
          {step === "assets" && <UploadStep flow={flow} naming={false} />}
          {step === "batch" && <SettingsStep flow={flow} newOnly />}
          {step === "review" && <Review project={project} />}
        </>
      )}
    </div>
  );
}

function DetailsFields({ project }: { readonly project: NewProject }): JSX.Element {
  const { form } = project;
  // "Name it" is the footer's to say; a clash is said here, under the field.
  const error = form.name.trim() === "" ? null : project.nameError;
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={NAME_ID}>Name</Label>
        <Input
          id={NAME_ID}
          data-testid="project-name"
          value={form.name}
          autoComplete="off"
          spellCheck={false}
          placeholder="north-gate"
          aria-invalid={error !== null || undefined}
          aria-describedby={`${NAME_ID}-hint`}
          onChange={(event) => project.patch({ name: event.target.value })}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.nativeEvent.isComposing) {
              event.preventDefault();
              project.next();
            }
          }}
        />
        <p id={`${NAME_ID}-hint`} className={cn("text-xs text-pretty", error === null ? "text-muted-foreground" : "text-destructive")}>
          {error ?? "Unique in this workspace. Case doesn't count."}
        </p>
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="new-project-description">
          Description <span className="font-normal text-muted-foreground">(optional)</span>
        </Label>
        <Textarea id="new-project-description" data-testid="project-description" rows={3} value={form.description} onChange={(event) => project.patch({ description: event.target.value })} />
      </div>
    </div>
  );
}

/** Everything that will be made, once, each part one press from where it was entered. */
function Review({ project }: { readonly project: NewProject }): JSX.Element {
  const { form, flow } = project;
  const bytes = flow.files.reduce((sum, file) => sum + file.size, 0);
  return (
    <dl className="flex flex-col divide-y divide-border/70 rounded-xl border border-border" data-testid="new-project-review">
      <ReviewRow label="Project" onEdit={() => project.go(0)}>
        <span className="font-medium">{form.name.trim()}</span>
        {form.description.trim() !== "" && <span className="block text-xs text-pretty text-muted-foreground">{form.description.trim()}</span>}
      </ReviewRow>
      <ReviewRow label="Classes" onEdit={() => project.go(1)}>
        <ul className="flex flex-wrap gap-x-3 gap-y-1">
          {project.kept.map((one, at) => (
            <li key={one.id} className="flex items-center gap-1.5">
              <span aria-hidden="true" className="vs-swatch size-2.5" style={{ background: swatchOf(one, at) }} />
              {one.name}
            </li>
          ))}
        </ul>
      </ReviewRow>
      <ReviewRow label="Assets" onEdit={() => project.go(2)}>
        <span className="tabular-nums">
          {project.answers.assets} · {formatBytes(bytes)}
        </span>
      </ReviewRow>
      <ReviewRow label="Batch" onEdit={() => project.go(3)}>
        <span className="flex flex-wrap items-center gap-1.5">
          <span className="font-medium">{project.batchName}</span>
          <Badge variant="outline">Draft</Badge>
          {flow.kind === "video" && <span className="text-xs text-muted-foreground tabular-nums">{formatCount(flow.clip.expected)} frames</span>}
        </span>
      </ReviewRow>
    </dl>
  );
}

function ReviewRow({ label, onEdit, children }: { readonly label: string; readonly onEdit: () => void; readonly children: ReactNode }): JSX.Element {
  return (
    <div className="grid grid-cols-[4.5rem_minmax(0,1fr)_auto] items-start gap-3 py-2.5 pr-2.5 pl-4 text-sm">
      <dt className="pt-px text-xs text-muted-foreground">{label}</dt>
      <dd className="min-w-0">{children}</dd>
      <Button type="button" variant="ghost" size="xs" className={cn("-my-0.5", PRESS)} aria-label={`Edit ${label.toLowerCase()}`} onClick={onEdit}>
        Edit
      </Button>
    </div>
  );
}

/**
 * The footer band: Back, why the action is off (beside it — DESIGN.md), and
 * the step's one action.
 */
function Footer({ project, onOpenProject }: { readonly project: NewProject; readonly onOpenProject: (projectId: string) => void }): JSX.Element {
  return (
    <footer className="flex shrink-0 flex-wrap items-center justify-end gap-x-3 gap-y-2 rounded-b-2xl border-t border-border/70 bg-muted/50 px-4 py-2.5">
      {project.creating ? <RunActions project={project} onOpenProject={onOpenProject} /> : <StepActions project={project} />}
    </footer>
  );
}

function BackButton({ onClick }: { readonly onClick: () => void }): JSX.Element {
  return (
    <Button type="button" variant="ghost" className={cn("mr-auto", PRESS)} data-testid="create-back" onClick={onClick}>
      Back
    </Button>
  );
}

/** Editing: why the action is off, Back, and Continue — Create project on the last step. */
function StepActions({ project }: { readonly project: NewProject }): JSX.Element {
  const reasonId = useId();
  const { step } = project;
  const reason = project.blockers[step];
  const last = step === "review";
  return (
    <>
      {project.form.at > 0 && <BackButton onClick={project.back} />}
      <p id={reasonId} className="min-w-0 flex-1 text-right text-xs text-pretty text-muted-foreground" aria-live="polite" data-testid="create-reason">
        {reason}
      </p>
      <Button
        type="button"
        className={GO}
        data-testid={last ? "create-submit" : "create-continue"}
        disabled={reason !== null}
        aria-describedby={reason === null ? undefined : reasonId}
        onClick={project.next}
      >
        {last ? "Create project" : "Continue"}
      </Button>
    </>
  );
}

/**
 * Creating: nothing to press while it runs; done, the project is one press
 * away; stopped, Try again — with Back while no project exists yet, and the
 * project as it stands once one does.
 */
function RunActions({ project, onOpenProject }: { readonly project: NewProject; readonly onOpenProject: (projectId: string) => void }): JSX.Element {
  const { failure, projectId } = project;
  if (project.done && projectId !== null) {
    return (
      <Button type="button" autoFocus className={cn(GO, "max-w-full")} data-testid="create-open-project" onClick={() => onOpenProject(projectId)}>
        <span className="truncate">Open {project.form.name.trim()}</span>
      </Button>
    );
  }
  if (failure === null) {
    return (
      <Button type="button" disabled className={GO} data-testid="create-submit">
        Creating…
      </Button>
    );
  }
  return (
    <>
      {projectId === null ? (
        <BackButton onClick={project.stop} />
      ) : (
        <Button type="button" variant="outline" className={cn("mr-auto", PRESS)} data-testid="create-open-project" onClick={() => onOpenProject(projectId)}>
          Open the project
        </Button>
      )}
      <Button type="button" className={GO} data-testid="create-retry" onClick={project.retry}>
        Try again
      </Button>
    </>
  );
}

/** Leaving a half-made project asks first; "Keep editing" is focused, since the press that got here was most likely a slip. */
function DiscardGuard({ open, loss, onKeep, onDiscard }: { readonly open: boolean; readonly loss: string | null; readonly onKeep: () => void; readonly onDiscard: () => void }): JSX.Element {
  const keep = useRef<HTMLButtonElement>(null);
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onKeep()}>
      <DialogContent
        role="alertdialog"
        showCloseButton={false}
        className="sm:max-w-sm"
        data-testid="create-discard"
        onOpenAutoFocus={(event) => {
          event.preventDefault();
          keep.current?.focus();
        }}
      >
        <DialogTitle>Discard this project?</DialogTitle>
        <DialogDescription>{loss}</DialogDescription>
        <DialogFooter>
          <Button ref={keep} variant="outline" className={PRESS} onClick={onKeep}>
            Keep editing
          </Button>
          <Button variant="destructive" className={PRESS} data-testid="create-discard-confirm" onClick={onDiscard}>
            Discard project
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

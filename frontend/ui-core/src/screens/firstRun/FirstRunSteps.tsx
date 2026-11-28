/**
 * An empty project's Overview: the way in, as three steps down a rail, with
 * the way drawn beside them as a diagram you can touch (`FlowDiagram`).
 *
 * The steps are the invitation itself, not a checklist beside one: the step
 * you are on — Add images — is open, with its sentence and the page's one
 * filled button; the others are a line each. Defining classes can be done any
 * time, so its step carries an outline button and says both orders work; once
 * the project has classes, it is done and offers to edit them. Labelling
 * opens with the first approved batch, and its step says so rather than
 * offering anything. It guides and never gates (`firstRunInvitation.ts`).
 *
 * A row and its card light each other: the pointer on a step shows that step
 * working in the diagram, and the pointer on a card marks its step. Each
 * action is absent, never disabled, when the host has nowhere to send anybody.
 *
 * The block stands on the empty states' spot (`.vs-empty-top`) — the steps'
 * first line and the diagram's first card on the line every empty view draws
 * its drawing on. On a narrow pane the steps are the page and the diagram
 * steps aside.
 */

import { Check, Lock, Tags, Upload } from "lucide-react";
import { useState, type JSX, type ReactNode } from "react";

import { Button, cn } from "@robomous/ui-core";

import type { LabelClassBody } from "../queries";
import { swatchOf } from "../../patterns/classFieldsRules";
import { STEP, step as stepStyle } from "../../patterns/empty/steps.js";
import type { FirstRunInvitation } from "../firstRunInvitation";
import { FlowDiagram, type FlowClass, type FlowStage } from "./FlowDiagram";

type Standing = "current" | "open" | "done" | "later";

interface Step {
  readonly stage: FlowStage;
  readonly standing: Standing;
  readonly title: string;
  readonly line: string;
  readonly action: ReactNode;
}

/** What the classes card shows before a project has any of its own. */
const EXAMPLES: readonly FlowClass[] = [
  { name: "car", color: "#2563EB" },
  { name: "person", color: "#DB2777" },
  { name: "bike", color: "#D97706" },
];

/** The press every pressable here shares, as `IconAction`'s: 97%, 100ms. */
const PRESS = "transition-[scale] duration-100 ease-out active:scale-[0.97] motion-reduce:transition-none";

/** The list arrives as one surface; its rows are already in it. */
const ARRIVE = stepStyle({ at: 0, from: 6, for: 300 });

function namesOf(classes: readonly LabelClassBody[]): string {
  const names = classes.map((c) => c.name).filter((n) => n !== "");
  if (names.length === 0) return "Saved in the project's schema.";
  const shown = names.slice(0, 3).join(", ");
  return names.length > 3 ? `${shown} and ${names.length - 3} more.` : `${shown}.`;
}

function Marker({ standing, index }: { readonly standing: Standing; readonly index: number }): JSX.Element {
  const base = "relative z-10 flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-medium tabular-nums [&_svg]:size-3.5";
  if (standing === "done") {
    return (
      <span className={cn(base, "bg-success text-background")}>
        <Check strokeWidth={2.25} aria-hidden="true" />
      </span>
    );
  }
  if (standing === "later") {
    return (
      <span className={cn(base, "bg-background text-muted-foreground ring-1 ring-border")}>
        <Lock strokeWidth={2} aria-hidden="true" />
      </span>
    );
  }
  return <span className={cn(base, standing === "current" ? "bg-foreground text-background" : "bg-background text-foreground ring-1 ring-foreground/25")}>{index + 1}</span>;
}

export interface FirstRunStepsProps {
  readonly invitation: Exclude<FirstRunInvitation, "classes-after-ingest">;
  /** The project's declared classes, where it has any. */
  readonly classes?: readonly LabelClassBody[] | undefined;
  readonly onIngest?: (() => void) | undefined;
  readonly onOpenSchema?: (() => void) | undefined;
}

/** What each card's name does: the step's own action, where the host has one. */
function flowActions(onIngest: (() => void) | undefined, onOpenSchema: (() => void) | undefined): Partial<Record<FlowStage, () => void>> {
  return { ...(onIngest === undefined ? {} : { images: onIngest }), ...(onOpenSchema === undefined ? {} : { classes: onOpenSchema }) };
}

function imagesStep(onIngest: (() => void) | undefined): Step {
  return {
    stage: "images",
    standing: "current",
    title: "Add images",
    line: "Images or a video are what you will label. Add a few to see counts, batches and classes here.",
    action:
      onIngest === undefined ? null : (
        // Filled: an empty Overview has no batches band, and the project bar defers to this step.
        <Button data-testid="overview-ingest" className={PRESS} onClick={onIngest}>
          <Upload aria-hidden="true" />
          Add images
        </Button>
      ),
  };
}

function classesAction(defined: boolean, onOpenSchema: (() => void) | undefined): ReactNode {
  if (onOpenSchema === undefined) return null;
  return defined ? (
    <Button size="sm" variant="ghost" data-testid="first-run-edit-classes" className={PRESS} onClick={onOpenSchema}>
      Edit classes
    </Button>
  ) : (
    <Button size="sm" variant="outline" data-testid="first-run-alt" className={PRESS} onClick={onOpenSchema}>
      <Tags aria-hidden="true" />
      Define classes
    </Button>
  );
}

function classesStep(defined: boolean, classes: readonly LabelClassBody[], onOpenSchema: (() => void) | undefined): Step {
  const count = classes.length;
  const named = count === 0 ? "Classes defined" : `${count} ${count === 1 ? "class" : "classes"} defined`;
  return {
    stage: "classes",
    standing: defined ? "done" : "open",
    title: defined ? named : "Define classes",
    line: defined ? namesOf(classes) : "Name what you will draw. Before the images or after — both orders work.",
    action: classesAction(defined, onOpenSchema),
  };
}

const LABEL_STEP: Step = { stage: "label", standing: "later", title: "Label the first batch", line: "Opens once a batch of images is approved.", action: null };

/** The classes the diagram shows: the project's own first three, or examples. */
function flowClassesOf(defined: boolean, classes: readonly LabelClassBody[]): readonly FlowClass[] {
  if (!defined || classes.length === 0) return EXAMPLES;
  return classes.slice(0, 3).map((c, i) => ({ name: c.name || `class ${i + 1}`, color: swatchOf(c, i) }));
}

/** One step on the rail: its marker, its title — the action beside it, or under it for the step you are on. */
function StepRow({ step: s, index, last, active, onActive }: { readonly step: Step; readonly index: number; readonly last: boolean; readonly active: boolean; readonly onActive: (stage: FlowStage | null) => void }): JSX.Element {
  const current = s.standing === "current";
  return (
    <li
      data-step={s.stage}
      data-standing={s.standing}
      aria-current={current ? "step" : undefined}
      className="relative flex gap-3 pb-5 last:pb-0"
      onPointerEnter={() => onActive(s.stage)}
      onPointerLeave={() => onActive(null)}
    >
      {/* The rail: from this marker to the next one, never past the last. */}
      {!last && <span aria-hidden="true" className="absolute top-6 bottom-0 left-[11.5px] w-px bg-border" />}
      <Marker standing={s.standing} index={index} />
      <div className={cn("flex min-w-0 flex-1 flex-col gap-1 pt-0.5", s.standing === "later" && "text-muted-foreground")}>
        <div className="flex items-center justify-between gap-3">
          <p className={cn("text-sm", current ? "font-semibold" : "font-medium", active && "underline decoration-foreground/30 underline-offset-4")}>{s.title}</p>
          {!current && s.action}
        </div>
        <p className="max-w-sm text-xs/5 text-pretty text-muted-foreground">{s.line}</p>
        {current && s.action !== null && <div className="pt-2">{s.action}</div>}
      </div>
    </li>
  );
}

export function FirstRunSteps({ invitation, classes = [], onIngest, onOpenSchema }: FirstRunStepsProps): JSX.Element {
  // The step the pointer is on — a row or a card — lights the other half too.
  const [active, setActive] = useState<FlowStage | null>(null);
  const defined = invitation === "ingest";
  const steps: readonly Step[] = [imagesStep(onIngest), classesStep(defined, classes, onOpenSchema), LABEL_STEP];
  const done = steps.filter((s) => s.standing === "done").length;

  return (
    <div className="vs-empty-top flex justify-center px-6" data-testid="first-run-steps">
      <div className="flex w-full max-w-3xl items-start gap-12">
        <div className={cn("flex min-w-0 flex-1 flex-col gap-5", STEP)} style={ARRIVE} data-testid="first-run-way">
          <div className="flex items-baseline justify-between gap-4">
            <h2 className="font-heading text-base font-semibold tracking-tight">Get this project ready</h2>
            <span className="shrink-0 text-xs text-muted-foreground tabular-nums">{done} of 3 done</span>
          </div>
          <ol className="flex flex-col">
            {steps.map((s, i) => (
              <StepRow key={s.stage} step={s} index={i} last={i === steps.length - 1} active={active === s.stage} onActive={setActive} />
            ))}
          </ol>
        </div>
        <div className="hidden shrink-0 md:block">
          <FlowDiagram
            classes={flowClassesOf(defined, classes)}
            examples={!defined || classes.length === 0}
            focus={active ?? "images"}
            onFocus={setActive}
            actions={flowActions(onIngest, onOpenSchema)}
          />
        </div>
      </div>
    </div>
  );
}

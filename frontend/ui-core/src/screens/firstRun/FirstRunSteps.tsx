/**
 * An empty project's Overview: the way in, as three steps down a rail.
 *
 * The steps are the invitation itself, not a checklist beside one, in the
 * order the work takes: the classes first — the step you are on until the
 * project has some, then done, naming them and offering to edit them; the
 * images second — open from the start, and its step says both orders work,
 * then the step you are on once the classes are in; labelling last, opening
 * with the first approved batch, and its step says so rather than offering
 * anything. It guides and never gates (`firstRunInvitation.ts`).
 *
 * ## Each step's way on is a link, under its sentence
 *
 * Every action here goes somewhere — the Add images dialog's address, the
 * Classes section — so each is a link: a real `href` that opens in a new tab
 * like any other, routed by the host on a plain click (`WayLink`). It sits
 * under the step's sentence, always, so the eye reads what a step is before
 * what to do about it, and the three steps keep one shape. Where the host
 * gives an action but no address, the same link is drawn as a button; where
 * it gives neither, there is none — never a dead one.
 *
 * The block stands on the empty states' spot (`.vs-empty-top`), its heading
 * on the line every empty view draws its drawing on.
 */

import { Check, Lock } from "lucide-react";
import type { JSX } from "react";

import { cn } from "@robomous/ui-core";

import type { LabelClassBody } from "../queries";
import { STEP, step as stepStyle } from "../../patterns/empty/steps.js";
import { WayLink } from "../../patterns/WayLink.js";
import type { FirstRunInvitation } from "../firstRunInvitation";

type Standing = "current" | "open" | "done" | "later";

/** Where a step's link goes: an address, the host's own way there, or both. */
interface StepAction {
  readonly label: string;
  readonly testId: string;
  readonly href?: string | undefined;
  readonly onNavigate?: (() => void) | undefined;
}

interface Step {
  readonly stage: "images" | "classes" | "label";
  readonly standing: Standing;
  readonly title: string;
  readonly line: string;
  readonly action: StepAction | null;
}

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
  /** The Add images dialog's address, so its step is a link. */
  readonly ingestHref?: string | undefined;
  readonly onOpenSchema?: (() => void) | undefined;
  /** The Classes section's address, so its step is a link. */
  readonly schemaHref?: string | undefined;
}

function classesStep(defined: boolean, classes: readonly LabelClassBody[], href: string | undefined, onOpenSchema: (() => void) | undefined): Step {
  const count = classes.length;
  const named = count === 0 ? "Classes defined" : `${count} ${count === 1 ? "class" : "classes"} defined`;
  return {
    stage: "classes",
    standing: defined ? "done" : "current",
    title: defined ? named : "Define classes",
    line: defined ? namesOf(classes) : "Name what you will draw. Every image is labeled with these classes.",
    action: defined
      ? { label: "Edit classes", testId: "first-run-edit-classes", href, onNavigate: onOpenSchema }
      : { label: "Define classes", testId: "first-run-classes", href, onNavigate: onOpenSchema },
  };
}

function imagesStep(classesDefined: boolean, href: string | undefined, onIngest: (() => void) | undefined): Step {
  return {
    stage: "images",
    standing: classesDefined ? "current" : "open",
    title: "Add images",
    line: classesDefined
      ? "Images or a video are what you will label. Add a few to see counts, batches and classes here."
      : "Images or a video are what you will label. Before the classes or after — both orders work.",
    action: { label: "Add images", testId: "overview-ingest", href, onNavigate: onIngest },
  };
}

const LABEL_STEP: Step = { stage: "label", standing: "later", title: "Label the first batch", line: "Opens once a batch of images is approved.", action: null };

/** One step on the rail: its marker, its title, its sentence — and under it, its link. */
function StepRow({ step: s, index, last }: { readonly step: Step; readonly index: number; readonly last: boolean }): JSX.Element {
  const current = s.standing === "current";
  return (
    <li data-step={s.stage} data-standing={s.standing} aria-current={current ? "step" : undefined} className="relative flex gap-4 pb-10 last:pb-0">
      {/* The rail: from under this marker to just above the next, never past the last. */}
      {!last && <span aria-hidden="true" className="absolute top-8 bottom-2 left-[11.5px] w-px rounded-full bg-border" />}
      <Marker standing={s.standing} index={index} />
      <div className={cn("flex min-w-0 flex-1 flex-col pt-0.5", s.standing === "later" && "text-muted-foreground")}>
        <p className={cn("text-sm text-balance", current ? "font-semibold" : "font-medium")}>{s.title}</p>
        <p className="mt-1 max-w-sm text-sm/6 text-pretty text-muted-foreground">{s.line}</p>
        {s.action !== null && (
          <div className="mt-3 flex">
            <WayLink href={s.action.href} onNavigate={s.action.onNavigate} tone={current ? "strong" : "quiet"} data-testid={s.action.testId}>
              {s.action.label}
            </WayLink>
          </div>
        )}
      </div>
    </li>
  );
}

export function FirstRunSteps({ invitation, classes = [], onIngest, ingestHref, onOpenSchema, schemaHref }: FirstRunStepsProps): JSX.Element {
  const defined = invitation === "ingest";
  const steps: readonly Step[] = [classesStep(defined, classes, schemaHref, onOpenSchema), imagesStep(defined, ingestHref, onIngest), LABEL_STEP];
  const done = steps.filter((s) => s.standing === "done").length;

  return (
    <div className="vs-empty-top flex justify-center px-6" data-testid="first-run-steps">
      <div className={cn("flex w-full max-w-md flex-col gap-10", STEP)} style={ARRIVE} data-testid="first-run-way">
        <div className="flex items-baseline justify-between gap-4">
          <h2 className="font-heading text-base font-semibold tracking-tight text-balance">Get this project ready</h2>
          <span className="shrink-0 text-xs text-muted-foreground tabular-nums">{done} of 3 done</span>
        </div>
        <ol className="flex flex-col">
          {steps.map((s, i) => (
            <StepRow key={s.stage} step={s} index={i} last={i === steps.length - 1} />
          ))}
        </ol>
      </div>
    </div>
  );
}

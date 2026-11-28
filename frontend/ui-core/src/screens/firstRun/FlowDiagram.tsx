/**
 * The way into a project as a diagram you can touch: images, then classes,
 * then a labelled image — three cards joined by a line, beside the steps of an
 * empty project's Overview (`FirstRunSteps`).
 *
 * Each card shows its step working while it is lit — by the pointer, by focus,
 * or from outside (the step row the pointer is on): the images drop into their
 * slots, the classes can be picked, and the labelled image draws its box in
 * the class picked. Picking a class re-colours the box, so the diagram says
 * how the two halves meet. A card's name, where its step can be done now,
 * does it.
 *
 * Built from elements and tokens like `EmptyArt`, so it reads as the same
 * family, and decorative to assistive technology except for what it lets you
 * do: the names that act and the classes that can be picked. Every change is
 * a transition — it turns around wherever it is when the pointer moves on —
 * and a lit card's parts arrive staggered while leaving all at once. Under
 * reduced motion only opacity and colour change.
 */

import { Image as ImageIcon, Lock, Plus } from "lucide-react";
import { useState, type CSSProperties, type JSX, type ReactNode } from "react";

import { cn } from "@robomous/ui-core";

import { STEP, step } from "../../patterns/empty/steps.js";

export type FlowStage = "images" | "classes" | "label";

export interface FlowClass {
  readonly name: string;
  readonly color: string;
}

export interface FlowDiagramProps {
  /** Up to three classes to show: the project's own, or examples. */
  readonly classes: readonly FlowClass[];
  /** The classes are examples, not the project's: drawn dashed, with a `+`. */
  readonly examples: boolean;
  /** The stage lit from outside — the step row the pointer is on. */
  readonly focus: FlowStage | null;
  /** The stage the pointer or focus is on inside the diagram, or none. */
  readonly onFocus: (stage: FlowStage | null) => void;
  /** What each card's name does, where its step can be done now. */
  readonly actions: Partial<Record<FlowStage, () => void>>;
}

const EASE = "ease-[cubic-bezier(0.23,1,0.32,1)]";
const CARD = "rounded-xl bg-background shadow-sm ring-1 ring-foreground/5";

/** A part's own delay while its card is lit; none while it goes, so leaving is one move. */
const enterDelay = (lit: boolean, i: number): CSSProperties => ({ transitionDelay: lit ? `${i * 35}ms` : "0ms" });

function ImagesStage({ lit }: { readonly lit: boolean }): JSX.Element {
  return (
    <div className="grid grid-cols-3 gap-1.5" aria-hidden="true">
      {Array.from({ length: 6 }, (_, i) => (
        <span key={i} className="relative aspect-[4/3] rounded-[5px] border border-dashed border-muted-foreground/25">
          <span
            className={cn(
              "absolute -inset-px flex items-center justify-center rounded-[5px] bg-muted text-muted-foreground/60 transition-[opacity,scale] duration-200 motion-reduce:transition-opacity",
              EASE,
              lit ? "scale-100 opacity-100" : "scale-90 opacity-0",
            )}
            style={enterDelay(lit, i)}
          >
            <ImageIcon className="size-3" strokeWidth={1.75} />
          </span>
        </span>
      ))}
    </div>
  );
}

function ClassesStage({
  classes,
  examples,
  picked,
  onPick,
  lit,
}: {
  readonly classes: readonly FlowClass[];
  readonly examples: boolean;
  readonly picked: number;
  readonly onPick: (i: number) => void;
  readonly lit: boolean;
}): JSX.Element {
  return (
    <div className="flex flex-wrap gap-1.5">
      {classes.map((c, i) => (
        <button
          key={c.name}
          type="button"
          aria-pressed={i === picked}
          aria-label={examples ? `Show an example label, ${c.name}` : `Show a ${c.name} label`}
          onClick={() => onPick(i)}
          className={cn(
            "flex h-5 max-w-full items-center gap-1 rounded-full px-1.5 text-[10px] leading-none font-medium transition-[box-shadow,opacity,translate,scale] duration-150 outline-none focus-visible:ring-2 focus-visible:ring-ring active:scale-[0.97] motion-reduce:transition-[box-shadow,opacity]",
            EASE,
            examples ? "border border-dashed border-muted-foreground/30 text-muted-foreground" : "bg-muted text-foreground",
            lit ? "translate-y-0 opacity-100" : "translate-y-0.5 opacity-70",
          )}
          style={{ ...enterDelay(lit, i), ...(i === picked ? { boxShadow: `0 0 0 1.5px ${c.color}` } : {}) }}
        >
          <span className="size-1.5 shrink-0 rounded-full" style={{ backgroundColor: c.color }} />
          <span className="truncate">{c.name}</span>
        </button>
      ))}
      {examples && (
        <span className="flex h-5 items-center rounded-full border border-dashed border-muted-foreground/30 px-1 text-muted-foreground" aria-hidden="true">
          <Plus className="size-2.5" strokeWidth={2} />
        </span>
      )}
    </div>
  );
}

function LabelStage({ lit, shown }: { readonly lit: boolean; readonly shown: FlowClass | undefined }): JSX.Element {
  return (
    <div className="relative aspect-[16/9] overflow-hidden rounded-md bg-muted" aria-hidden="true">
      {/* A scene, in grey: the ground and the thing on it. */}
      <span className="absolute inset-x-0 bottom-0 h-1/4 bg-muted-foreground/10" />
      <span className="absolute bottom-[18%] left-[34%] h-[38%] w-[34%] rounded-[4px] bg-muted-foreground/25" />
      {shown !== undefined && (
        // The box: drawn from its corner while lit, in the class picked.
        <span
          className={cn("absolute bottom-[14%] left-[30%] h-[46%] w-[42%] rounded-[3px] border-[1.5px] transition-[clip-path,border-color] duration-200 motion-reduce:transition-[border-color]", EASE)}
          style={{ borderColor: shown.color, clipPath: lit ? "inset(-12px -2px -2px -2px)" : "inset(0 100% 100% 0)", transitionDelay: lit ? "60ms" : "0ms" }}
        >
          <span className="vs-flow-tag absolute -top-3.5 -left-[1.5px] max-w-24 truncate rounded-[3px] px-1 text-[9px] leading-[13px] font-medium" style={{ backgroundColor: shown.color }}>
            {shown.name}
          </span>
        </span>
      )}
      <span className={cn("absolute top-1 right-1 flex size-4 items-center justify-center rounded-full bg-background/80 text-muted-foreground transition-opacity duration-150 ease-out", lit && "opacity-0")}>
        <Lock className="size-2.5" strokeWidth={2} />
      </span>
    </div>
  );
}

function Join({ lit }: { readonly lit: boolean }): JSX.Element {
  return (
    <span aria-hidden="true" className="flex h-4 shrink-0 justify-center">
      <span className={cn("h-full w-px rounded-full transition-colors duration-150 ease-out", lit ? "bg-foreground/45" : "bg-border")} />
    </span>
  );
}

const STAGES: readonly { stage: FlowStage; name: string }[] = [
  { stage: "images", name: "Images" },
  { stage: "classes", name: "Classes" },
  { stage: "label", name: "Labelled" },
];

/** The cards arrive in reading order, each gap shorter than the last; the steps beside them are already there. */
const ARRIVE = [step({ at: 60, from: 6, for: 300 }), step({ at: 120, from: 6, for: 300 }), step({ at: 160, from: 6, for: 300 })] as const;

export function FlowDiagram({ classes, examples, focus, onFocus, actions }: FlowDiagramProps): JSX.Element {
  const [hovered, setHovered] = useState<FlowStage | null>(null);
  const [picked, setPicked] = useState(0);
  const lit = hovered ?? focus;
  const enter = (stage: FlowStage | null): void => {
    setHovered(stage);
    onFocus(stage);
  };
  const body: Record<FlowStage, ReactNode> = {
    images: <ImagesStage lit={lit === "images"} />,
    classes: <ClassesStage classes={classes} examples={examples} picked={picked} onPick={setPicked} lit={lit === "classes"} />,
    label: <LabelStage lit={lit === "label"} shown={classes[picked] ?? classes[0]} />,
  };
  return (
    <div
      className="flex flex-col items-center"
      data-testid="first-run-flow"
      onPointerLeave={() => enter(null)}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) enter(null);
      }}
    >
      {STAGES.map(({ stage, name }, i) => {
        const on = lit === stage;
        const act = actions[stage];
        const label = (
          <>
            <span className="tabular-nums">{i + 1}</span>
            <span className={cn(on && "text-foreground")}>{name}</span>
          </>
        );
        return (
          // The entrance on a wrapper of its own, so it never holds the card's dimming.
          <div key={stage} className={cn("flex flex-col items-center", STEP)} style={ARRIVE[i]}>
            {i > 0 && <Join lit={on || lit === STAGES[i - 1]?.stage} />}
            <div
              role="group"
              aria-label={name}
              data-stage={stage}
              data-lit={on ? "" : undefined}
              className={cn("flex w-40 flex-col gap-2 p-2.5 transition-[opacity,box-shadow] duration-150 ease-out", CARD, lit !== null && !on && "opacity-55", on && "shadow-md")}
              onPointerEnter={() => enter(stage)}
              onFocus={() => enter(stage)}
            >
              {act === undefined ? (
                <span className="flex items-center gap-1.5 self-start text-[11px] font-medium text-muted-foreground">{label}</span>
              ) : (
                <button
                  type="button"
                  onClick={act}
                  className="flex items-center gap-1.5 self-start rounded-sm text-[11px] font-medium text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {label}
                </button>
              )}
              {body[stage]}
            </div>
          </div>
        );
      })}
    </div>
  );
}

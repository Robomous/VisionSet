/**
 * The automatic proposal review, in the side panel: choose a model that can
 * answer the pinned schema, ask it about this asset, then filter, select, reject
 * and accept what it proposed. Nothing is written until an Accept.
 */

import { useId, type JSX, type KeyboardEvent } from "react";
import { Check, Sparkles, Tag, X } from "lucide-react";
import {
  acceptableIds,
  authorOf,
  proposalClasses,
  proposalKind,
  proposalTasks,
  visibleProposals,
  type ProposalKind,
  type ReviewCandidate,
  type ReviewProvenance,
} from "@visionset/annotator";
import { confidencePercent } from "@visionset/annotator/react";
import {
  Alert,
  AlertDescription,
  Badge,
  Button,
  Checkbox,
  Input,
  Label,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Slider,
  cn,
} from "@robomous/ui-core";

import { unavailableProse } from "../screens/modelAvailability";
import { excludedProse } from "../screens/exclusionProse";
import { GeometryIcon } from "./GeometryIcon";
import { keepCanvasFocus } from "./keepCanvasFocus";
import type { ProposalReview, ProposalReviewConfig } from "./useProposalReview";

const KIND_WORDS: Readonly<Record<ProposalKind, string>> = {
  automatic: "Automatic",
  composite: "Composite pipeline",
  interactive: "Interactive prompt",
};

const NO_OUTLINE = "none";
const NO_POSE = "none";

export function ProposalReviewSection({ review }: { readonly review: ProposalReview }): JSX.Element {
  const { state, open } = review;
  return (
    <section className="flex shrink-0 flex-col gap-2 px-1 py-2" aria-label="Model proposals" data-testid="proposal-review">
      <div className="flex items-center justify-between gap-2 px-1">
        <h3 className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
          <Sparkles className="size-3.5" aria-hidden="true" />
          Model proposals
        </h3>
        {open ? (
          <Button
            variant="ghost"
            size="icon"
            className="size-7 pointer-coarse:size-10"
            aria-label="Close proposals and discard them"
            data-testid="proposal-close"
            disabled={review.accepting}
            onClick={() => {
              review.discard();
              review.onOpen(false);
            }}
          >
            <X className="size-3.5" aria-hidden="true" />
          </Button>
        ) : (
          <Button
            variant="outline"
            size="sm"
            className="h-7 text-xs pointer-coarse:h-10"
            data-testid="proposal-open"
            onClick={() => review.onOpen(true)}
          >
            Propose…
          </Button>
        )}
      </div>
      {open && (state.status === "shown" ? <Results review={review} /> : <Ask review={review} />)}
    </section>
  );
}

function Ask({ review }: { readonly review: ProposalReview }): JSX.Element {
  const { config, state } = review;
  const ids = useId();
  const asking = state.status === "asking";
  const noClass = config.connection !== undefined && Object.keys(config.classGeometries).length === 0;
  const badFloor = config.minimumValue === undefined;

  if (config.loading) {
    return <p className="px-1 text-xs text-muted-foreground">Reading the models set up here…</p>;
  }
  if (config.models.candidates.length === 0) return <NoModel models={config.models} />;

  return (
    <div className="flex flex-col gap-2 px-1">
      <AskFields ids={ids} config={config} asking={asking} badFloor={badFloor} />
      <AskNotices review={review} noClass={noClass} />
      {asking ? <Asking review={review} /> : <RunButton review={review} disabled={noClass || badFloor} />}
    </div>
  );
}

function AskFields({
  ids,
  config,
  asking,
  badFloor,
}: {
  readonly ids: string;
  readonly config: ProposalReviewConfig;
  readonly asking: boolean;
  readonly badFloor: boolean;
}): JSX.Element {
  const plain = config.outliner === undefined && config.poser === undefined;
  return (
    <>
      <ModelField id={`${ids}-model`} config={config} disabled={asking} />
      {config.tasks.length > 1 && plain && <TaskField id={`${ids}-task`} config={config} disabled={asking} />}
      {config.outliners.length > 0 && config.poser === undefined && <OutlinerField id={`${ids}-outline`} config={config} disabled={asking} />}
      {config.posers.length > 0 && config.outliner === undefined && <PoserField id={`${ids}-pose`} config={config} disabled={asking} />}
      <FloorField id={`${ids}-floor`} config={config} invalid={badFloor} disabled={asking} />
    </>
  );
}

function Asking({ review }: { readonly review: ProposalReview }): JSX.Element {
  const { config } = review;
  return (
    <div className="flex items-center justify-between gap-2" data-testid="proposal-asking" aria-live="polite">
      <span className="text-xs text-muted-foreground">
        Asking {config.connection?.name}
        {config.poser === undefined ? "" : ` and ${config.poser.name}`}…
      </span>
      <Button variant="ghost" size="sm" className="h-7 text-xs pointer-coarse:h-10" data-testid="proposal-cancel" onClick={review.cancel}>
        Cancel
      </Button>
    </div>
  );
}

function RunButton({ review, disabled }: { readonly review: ProposalReview; readonly disabled: boolean }): JSX.Element {
  const { config } = review;
  return (
    <Button
      size="sm"
      className="h-8 text-xs pointer-coarse:h-10"
      data-testid="proposal-run"
      disabled={config.connection === undefined || config.withdrawn || disabled}
      onClick={review.propose}
    >
      Propose on this asset
    </Button>
  );
}

function NoModel({ models }: { readonly models: ProposalReviewConfig["models"] }): JSX.Element {
  return (
    <div className="flex flex-col gap-1 px-1 text-xs" data-testid="proposal-no-model">
      <p className="text-foreground">No model here can propose labels for this schema yet — add or finish one from Models first.</p>
      {models.poseNeedsDetector && (
        <p className="text-muted-foreground" data-testid="proposal-pose-needs-detector">
          A pose model needs a detector to find each person first — add one that finds boxes from words or its own classes.
        </p>
      )}
      {models.unavailable.map(({ connection, reason }) => (
        <p key={connection.id} className="text-muted-foreground">
          {connection.name}: {unavailableProse(reason)}
        </p>
      ))}
    </div>
  );
}

interface FieldProps {
  readonly id: string;
  readonly config: ProposalReviewConfig;
  readonly disabled: boolean;
}

function ModelField({ id, config, disabled }: FieldProps): JSX.Element {
  return (
    <div className="flex flex-col gap-1">
      <Label htmlFor={id} className="text-xs">Model</Label>
      <Select value={config.connection?.id ?? ""} onValueChange={config.onConnection} disabled={disabled}>
        <SelectTrigger id={id} data-testid="proposal-model" className="h-8 w-full text-xs pointer-coarse:h-10">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {config.models.candidates.map((one) => (
            <SelectItem key={one.id} value={one.id}>
              {one.name}
            </SelectItem>
          ))}
          {config.models.unavailable.map(({ connection, reason }) => (
            <SelectItem key={connection.id} value={connection.id} disabled data-testid={`proposal-unavailable-${connection.id}`}>
              <span className="flex flex-col items-start">
                <span>{connection.name}</span>
                <span className="text-xs text-muted-foreground">{unavailableProse(reason)}</span>
              </span>
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

function TaskField({ id, config, disabled }: FieldProps): JSX.Element {
  return (
    <div className="flex flex-col gap-1">
      <Label htmlFor={id} className="text-xs">Task</Label>
      <Select value={config.task ?? ""} onValueChange={config.onTask} disabled={disabled}>
        <SelectTrigger id={id} data-testid="proposal-task" className="h-8 w-full text-xs pointer-coarse:h-10">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {config.tasks.map((task) => (
            <SelectItem key={task} value={task}>
              {task}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

function OutlinerField({ id, config, disabled }: FieldProps): JSX.Element {
  return (
    <div className="flex flex-col gap-1">
      <Label htmlFor={id} className="text-xs">Outline each find with</Label>
      <Select
        value={config.outliner?.id ?? NO_OUTLINE}
        onValueChange={(chosen) => config.onOutliner(chosen === NO_OUTLINE ? null : chosen)}
        disabled={disabled}
      >
        <SelectTrigger id={id} data-testid="proposal-outliner" className="h-8 w-full text-xs pointer-coarse:h-10">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={NO_OUTLINE}>No outline — keep the boxes</SelectItem>
          {config.outliners.map((one) => (
            <SelectItem key={one.id} value={one.id}>
              {one.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

function PoserField({ id, config, disabled }: FieldProps): JSX.Element {
  return (
    <div className="flex flex-col gap-1">
      <Label htmlFor={id} className="text-xs">Find each person's joints with</Label>
      <Select
        value={config.poser?.id ?? NO_POSE}
        onValueChange={(chosen) => config.onPoser(chosen === NO_POSE ? null : chosen)}
        disabled={disabled}
      >
        <SelectTrigger id={id} data-testid="proposal-poser" className="h-8 w-full text-xs pointer-coarse:h-10">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={NO_POSE}>No pose — keep the detector's answer</SelectItem>
          {config.posers.map((one) => (
            <SelectItem key={one.id} value={one.id}>
              {one.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      {config.poser !== undefined && (
        <p className="text-xs text-muted-foreground" data-testid="proposal-pose-note">
          {config.connection?.name} finds each person; {config.poser.name} places their joints. Runs on the server.
        </p>
      )}
    </div>
  );
}

function FloorField({ id, config, invalid, disabled }: FieldProps & { readonly invalid: boolean }): JSX.Element {
  return (
    <div className="flex flex-col gap-1">
      <Label htmlFor={id} className="text-xs">Minimum confidence</Label>
      <Input
        id={id}
        data-testid="proposal-floor"
        inputMode="decimal"
        placeholder="Model default"
        className="h-8 text-xs pointer-coarse:h-10"
        value={config.minimum}
        aria-invalid={invalid}
        onChange={(event) => config.onMinimum(event.target.value)}
        disabled={disabled}
      />
      {invalid && <p className="text-xs text-destructive">A number from 0 to 1, or empty.</p>}
    </div>
  );
}

function AskNotices({ review, noClass }: { readonly review: ProposalReview; readonly noClass: boolean }): JSX.Element {
  const { config, state } = review;
  return (
    <>
      {config.withdrawn && (
        <p className="text-xs text-destructive" data-testid="proposal-withdrawn">
          The model, task, outline or pose step chosen is no longer offered here — choose again.
        </p>
      )}

      {noClass && (
        <p className="text-xs text-muted-foreground" data-testid="proposal-no-class">
          No class in the pinned schema holds what this model draws
          {config.posers.length > 0 && config.poser === undefined ? " — choose a pose model to find each person's joints." : "."}
        </p>
      )}

      {state.status === "refused" && state.refusal !== null && (
        <Alert variant="destructive" data-testid="proposal-refusal">
          <AlertDescription>{state.refusal}</AlertDescription>
        </Alert>
      )}
      {state.status === "none" && (
        <p className="text-xs text-muted-foreground" data-testid="proposal-none">
          {state.rejectedCount > 0 ? "Nothing left to review." : "The model proposed nothing on this asset."}
        </p>
      )}
    </>
  );
}

function Provenance({ provenance }: { readonly provenance: ReviewProvenance }): JSX.Element {
  const kind = proposalKind(provenance);
  const author = authorOf(provenance);
  return (
    <div className="flex flex-col gap-0.5 rounded-md border border-border px-2 py-1.5 text-xs" data-testid="proposal-provenance">
      <div className="flex items-center justify-between gap-2">
        <Badge variant="outline" data-testid="proposal-kind">
          {KIND_WORDS[kind]}
        </Badge>
        <span className="truncate text-muted-foreground" title={provenance.modelRef} data-testid="proposal-model-ref">
          {provenance.modelRef}
        </span>
      </div>
      {provenance.stages.length === 0 ? (
        <span className="break-words text-muted-foreground" data-testid="proposal-model-exact">
          {provenance.modelId} @ {provenance.modelRevision}
          {provenance.runtime === null ? "" : ` · ${provenance.runtime}`}
          {provenance.task === null ? "" : ` · ${provenance.task}`}
        </span>
      ) : (
        <ol className="flex flex-col gap-0.5" data-testid="proposal-stages">
          {provenance.stages.map((stage, index) => (
            <li key={`${stage.role}:${stage.modelId}@${stage.modelRevision}`} className="break-words text-muted-foreground">
              {index + 1}. {stage.role}: {stage.modelId} @ {stage.modelRevision}
              {stage.runtime === null ? "" : ` · ${stage.runtime}`}
              {stage.task === null ? "" : ` · ${stage.task}`}
              {index === provenance.stages.length - 1 && author.modelId === stage.modelId ? " · author" : ""}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function Chip({
  on,
  label,
  testId,
  onPress,
}: {
  readonly on: boolean;
  readonly label: string;
  readonly testId: string;
  readonly onPress: () => void;
}): JSX.Element {
  return (
    <Badge asChild variant={on ? "secondary" : "outline"}>
      <button type="button" aria-pressed={on} data-testid={testId} className="h-6 cursor-pointer pointer-coarse:h-10" onMouseDown={keepCanvasFocus} onClick={onPress}>
        {label}
      </button>
    </Badge>
  );
}

function toggledSet(current: ReadonlySet<string> | null, all: readonly string[], one: string): ReadonlySet<string> | null {
  const next = new Set(current ?? all);
  if (next.has(one)) next.delete(one);
  else next.add(one);
  return next.size === all.length ? null : next;
}

function alreadyLabeledProse(count: number, rest: number): string {
  if (rest === 0) return "Every proposal shown matches a label already on this frame. Select one to add it anyway.";
  return count === 1
    ? "1 proposal matches a label already on this frame and is left out of Accept all shown."
    : `${count} proposals match labels already on this frame and are left out of Accept all shown.`;
}

function Results({ review }: { readonly review: ProposalReview }): JSX.Element {
  const { state } = review;
  const listId = useId();
  const shown = visibleProposals(state);
  const classes = proposalClasses(state);
  const tasks = proposalTasks(state);
  const selectedCount = acceptableIds(state, "selected").length;
  const acceptableCount = acceptableIds(state, "shown").length;
  const busy = review.accepting;

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>): void {
    if (event.target !== event.currentTarget || event.ctrlKey || event.metaKey || event.altKey) return;
    const focused = state.focused;
    const key = event.key;
    let handled = true;
    if (key === "j" || key === "ArrowDown") review.move(1);
    else if (key === "k" || key === "ArrowUp") review.move(-1);
    else if (key === " " && focused !== null) review.toggle(focused);
    else if (key === "x" && focused !== null) review.reject(focused);
    else if (key === "A" && event.shiftKey) review.accept("shown");
    else if (key === "a") review.accept("selected");
    else if (key === "Escape") review.discard();
    else handled = false;
    if (handled) {
      event.preventDefault();
      event.stopPropagation();
    }
  }

  return (
    <div className="flex min-h-0 flex-col gap-2 px-1">
      {state.provenance !== null && <Provenance provenance={state.provenance} />}
      {review.skeletonExcluded.length > 0 && (
        <p className="text-xs text-muted-foreground" data-testid="proposal-skeleton-excluded">
          Left out: {review.skeletonExcluded.map(excludedProse).join("; ")}.
        </p>
      )}

      {classes.length > 1 && (
        <div className="flex flex-wrap gap-1" role="group" aria-label="Classes shown">
          {classes.map((name) => (
            <Chip
              key={name}
              on={state.filters.classes === null || state.filters.classes.has(name)}
              label={name}
              testId={`proposal-class-${name}`}
              onPress={() => review.filter({ classes: toggledSet(state.filters.classes, classes, name) })}
            />
          ))}
        </div>
      )}
      {tasks.length > 1 && (
        <div className="flex flex-wrap gap-1" role="group" aria-label="Tasks shown">
          {tasks.map((name) => (
            <Chip
              key={name}
              on={state.filters.tasks === null || state.filters.tasks.has(name)}
              label={name}
              testId={`proposal-task-${name}`}
              onPress={() => review.filter({ tasks: toggledSet(state.filters.tasks, tasks, name) })}
            />
          ))}
        </div>
      )}
      <div className="flex flex-col gap-1">
        <span className="flex justify-between text-xs text-muted-foreground">
          <span>Minimum confidence</span>
          <span className="tabular-nums" data-testid="proposal-confidence-value">
            {confidencePercent(state.filters.minimumConfidence)}
          </span>
        </span>
        <Slider
          aria-label={`Minimum confidence: ${confidencePercent(state.filters.minimumConfidence)}`}
          data-testid="proposal-confidence"
          min={0}
          max={100}
          step={5}
          value={[Math.round(state.filters.minimumConfidence * 100)]}
          onValueChange={([next]) => {
            if (next !== undefined) review.filter({ minimumConfidence: next / 100 });
          }}
        />
      </div>

      <div className="flex flex-wrap items-center gap-1 text-xs">
        <span className="text-muted-foreground" data-testid="proposal-counts">
          {shown.length} shown · {selectedCount} selected{state.rejectedCount > 0 ? ` · ${state.rejectedCount} rejected` : ""}
        </span>
        <span className="ml-auto flex gap-1">
          <Button variant="ghost" size="sm" className="h-6 px-1.5 text-xs pointer-coarse:h-10" data-testid="proposal-select-shown" onClick={review.selectShown}>
            All
          </Button>
          <Button variant="ghost" size="sm" className="h-6 px-1.5 text-xs pointer-coarse:h-10" data-testid="proposal-select-none" onClick={review.clearSelected}>
            None
          </Button>
          <Button variant="ghost" size="sm" className="h-6 px-1.5 text-xs pointer-coarse:h-10" data-testid="proposal-select-invert" onClick={review.invert}>
            Invert
          </Button>
        </span>
      </div>

      {shown.length > acceptableCount && (
        <p className="text-xs text-muted-foreground" data-testid="proposal-already-labeled">
          {alreadyLabeledProse(shown.length - acceptableCount, acceptableCount)}
        </p>
      )}

      <div
        role="listbox"
        aria-multiselectable="true"
        aria-label="Proposals"
        tabIndex={0}
        aria-activedescendant={state.focused === null ? undefined : `${listId}-${state.focused}`}
        className="vs-scroll-fade-y flex max-h-64 flex-col overflow-y-auto rounded-md outline-none focus-visible:ring-2 focus-visible:ring-ring/40"
        data-testid="proposal-list"
        onKeyDown={onKeyDown}
      >
        {shown.length === 0 ? (
          <p className="px-1 py-3 text-center text-xs text-muted-foreground">No proposal passes these filters.</p>
        ) : (
          shown.map((candidate) => (
            <Row
              key={candidate.id}
              id={`${listId}-${candidate.id}`}
              candidate={candidate}
              selected={state.selected.has(candidate.id)}
              focused={state.focused === candidate.id}
              review={review}
            />
          ))
        )}
      </div>

      {state.refusal !== null && (
        <Alert variant="destructive" data-testid="proposal-accept-refusal">
          <AlertDescription className="flex flex-col items-start gap-1">
            <span>{state.refusal}</span>
            <Button variant="outline" size="sm" className="h-7 text-xs pointer-coarse:h-10" data-testid="proposal-again" disabled={busy} onClick={review.propose}>
              Propose again
            </Button>
          </AlertDescription>
        </Alert>
      )}

      <p className="text-xs text-muted-foreground" data-testid="proposal-note">
        Accepted proposals become reviewed labels. Correct them with the usual tools after accepting; Undo takes an acceptance back.
      </p>
      <div className="flex flex-col gap-1">
        <Button
          size="sm"
          className="h-8 w-full text-xs pointer-coarse:h-11"
          data-testid="proposal-accept-selected"
          disabled={busy || selectedCount === 0}
          onClick={() => review.accept("selected")}
        >
          <Check className="size-3.5" aria-hidden="true" />
          Accept selected ({selectedCount})
        </Button>
        <Button
          variant="secondary"
          size="sm"
          className="h-8 w-full text-xs pointer-coarse:h-11"
          data-testid="proposal-accept-shown"
          disabled={busy || acceptableCount === 0}
          onClick={() => review.accept("shown")}
        >
          Accept all shown ({acceptableCount})
        </Button>
        <div className="grid grid-cols-2 gap-1">
          <Button
            variant="outline"
            size="sm"
            className="h-8 text-xs pointer-coarse:h-11"
            data-testid="proposal-accept-edit"
            disabled={busy || selectedCount === 0}
            onClick={() => review.accept("selected", true)}
          >
            Accept and edit
          </Button>
          <Button variant="ghost" size="sm" className="h-8 text-xs pointer-coarse:h-11" data-testid="proposal-discard" disabled={busy} onClick={review.discard}>
            Discard
          </Button>
        </div>
      </div>
    </div>
  );
}

function Row({
  id,
  candidate,
  selected,
  focused,
  review,
}: {
  readonly id: string;
  readonly candidate: ReviewCandidate;
  readonly selected: boolean;
  readonly focused: boolean;
  readonly review: ProposalReview;
}): JSX.Element {
  const kind = candidate.geometry.type;
  return (
    <div
      id={id}
      role="option"
      aria-selected={selected}
      data-testid="proposal-row"
      data-proposal-id={candidate.id}
      data-focused={focused ? "true" : undefined}
      className={cn(
        "flex min-h-8 items-center gap-1.5 rounded-md px-1 text-xs pointer-coarse:min-h-11",
        focused && "bg-accent/60",
      )}
      onMouseDown={keepCanvasFocus}
      onClick={() => review.focus(candidate.id)}
    >
      <Checkbox
        aria-label={`Select ${candidate.labelClass} ${confidencePercent(candidate.confidence)}${candidate.alreadyLabeled ? ", already labeled" : ""}`}
        data-testid={`proposal-check-${candidate.id}`}
        tabIndex={-1}
        checked={selected}
        onCheckedChange={() => review.toggle(candidate.id)}
      />
      {kind === "classification_tag" ? (
        <Tag className="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
      ) : (
        <GeometryIcon tool={kind} size={14} className="text-muted-foreground" />
      )}
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="truncate">
          {kind === "classification_tag" ? (
            <Badge variant="outline" className="h-5">
              {candidate.labelClass}
            </Badge>
          ) : (
            candidate.labelClass
          )}
          {candidate.task === null ? null : <span className="text-muted-foreground"> · {candidate.task}</span>}
        </span>
        {candidate.alreadyLabeled && <span className="truncate text-muted-foreground">Already labeled</span>}
      </span>
      <span className="tabular-nums text-muted-foreground">{confidencePercent(candidate.confidence)}</span>
      <Button
        variant="ghost"
        size="icon"
        className="size-6 shrink-0 pointer-coarse:size-10"
        aria-label={`Reject ${candidate.labelClass} ${confidencePercent(candidate.confidence)}`}
        data-testid={`proposal-reject-${candidate.id}`}
        tabIndex={-1}
        onMouseDown={keepCanvasFocus}
        onClick={(event) => {
          event.stopPropagation();
          review.reject(candidate.id);
        }}
      >
        <X className="size-3.5" aria-hidden="true" />
      </Button>
    </div>
  );
}

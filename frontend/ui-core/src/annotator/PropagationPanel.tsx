/**
 * Ask a model to carry one object from its reviewed keyframes through a range of
 * the sequence: the keyframes, the direction, the frames and the model. The
 * launch writes nothing; what the run proposes is reviewed in `PropagationReview`.
 */

import {
  Alert,
  AlertDescription,
  Button,
  Checkbox,
  Input,
  Label,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  ToggleGroup,
  ToggleGroupItem,
  cn,
} from "@robomous/ui-core";
import { ArrowLeft, ArrowLeftRight, ArrowRight } from "lucide-react";
import { useId, type Dispatch, type JSX, type SetStateAction } from "react";

import type { Connection } from "../data/inferenceQueries";
import { ProgressBar } from "../patterns/ProgressBar";
import { SequenceMarkIcon } from "./TrackTimeline";
import { TrackingTarget } from "./TrackingTarget";
import { Withheld } from "./Withheld";
import {
  DIRECTIONS,
  OTHER_MODEL_NOTE,
  checkWords,
  fitRange,
  opensSequence,
  propagationStanding,
  runInFlight,
  toggledSeed,
  type PropagationCheck,
  type PropagationDirection,
  type PropagationForm,
  type PropagationModels,
  type PropagationSession,
  type SeedCandidate,
  type SequenceRun,
} from "./propagationModel";
import type { FrameOccurrence } from "./trackQueries";
import { frameName, type TimelineAsset } from "./trackTimelineModel";

export interface PropagationPanelProps {
  readonly occurrences: readonly FrameOccurrence[];
  readonly currentPosition: number | null;
  /** The job's frames, so a keyframe is named as the editor counts it too. */
  readonly jobAssets: ReadonlyMap<string, TimelineAsset>;
  /** Every seed to list: those offered now and the chosen ones no longer offered (`seedList`). */
  readonly candidates: readonly SeedCandidate[];
  /** The form with its defaults filled in (`resolvedForm`). */
  readonly form: PropagationForm;
  readonly check: PropagationCheck;
  readonly session: PropagationSession;
  readonly onSession: Dispatch<SetStateAction<PropagationSession>>;
  readonly models: PropagationModels;
  readonly modelsLoading: boolean;
  /** Why no run may be launched from here, or null. */
  readonly withheld: string | null;
  readonly run: SequenceRun | undefined;
  readonly runError: Error | null;
  readonly launching: boolean;
  /** Proposals are being accepted, so no run may start. */
  readonly accepting: boolean;
  readonly cancelling: boolean;
  readonly onLaunch: (connection: Connection) => void;
  readonly onCancel: () => void;
}

const DIRECTION_ICON = { backward: ArrowLeft, bidirectional: ArrowLeftRight, forward: ArrowRight } as const;

export function PropagationPanel(props: PropagationPanelProps): JSX.Element {
  const { session, onSession, models, check, form } = props;
  const ids = useId();
  const setForm = (patch: Partial<PropagationForm>): void => onSession((now) => ({ ...now, form: { ...now.form, ...patch } }));
  const connection = form.connectionId === null ? models.candidates[0] : models.candidates.find((one) => one.id === form.connectionId);
  const busy = props.launching || runInFlight(session, props.run, props.runError);
  const launchReason =
    props.withheld ?? (busy ? "A run is in progress" : props.accepting ? "Accepting…" : connection === undefined ? "Choose a model" : check.ok ? null : check.reason);

  // Quiet only while nothing is filled in: a form with a keyframe says at once why it cannot run.
  const speak = form.seeds.size > 0 || form.touched || session.attempted;
  const saidBelow = !check.ok && launchReason === check.reason && speak;

  const action = (
    <div className="ml-auto">
      {busy ? (
        <Button
          variant="outline"
          size="sm"
          className="h-8 text-xs pointer-coarse:h-10"
          data-testid="propagation-cancel"
          disabled={props.run === undefined || session.cancelAsked || props.cancelling}
          onClick={props.onCancel}
        >
          {session.cancelAsked ? "Stopping…" : "Cancel the run"}
        </Button>
      ) : (
        <Withheld reason={launchReason}>
          <Button
            size="sm"
            className="h-8 text-xs pointer-coarse:h-10"
            data-testid="propagation-launch"
            {...(saidBelow ? { "aria-describedby": `${ids}-check` } : {})}
            onClick={() => {
              if (launchReason === null && connection !== undefined) props.onLaunch(connection);
              else onSession((now) => ({ ...now, attempted: true }));
            }}
          >
            Propagate
          </Button>
        </Withheld>
      )}
    </div>
  );

  return (
    <div className="flex flex-col gap-2" data-testid="propagation-panel">
      <TrackingTarget />
      <div className="grid grid-cols-2 gap-3">
        <SeedFields
          candidates={props.candidates}
          jobAssets={props.jobAssets}
          form={form}
          busy={busy}
          onToggle={(seed) => onSession((now) => toggledSeed(now, seed))}
        />
        <ModelField ids={ids} form={form} models={models} loading={props.modelsLoading} connection={connection} busy={busy} setForm={setForm} />
      </div>
      <RangeFields
        ids={ids}
        form={form}
        check={check}
        busy={busy}
        occurrences={props.occurrences}
        currentPosition={props.currentPosition}
        speak={speak}
        setForm={setForm}
        direction={<DirectionField ids={ids} form={form} busy={busy} setForm={setForm} />}
        action={action}
      />

      {session.launchRefusal !== null && (
        <Alert variant="destructive" data-testid="propagation-refusal">
          <AlertDescription>{session.launchRefusal}</AlertDescription>
        </Alert>
      )}

      {session.launch !== null && <RunStanding run={props.run} runError={props.runError} cancelAsked={session.cancelAsked} />}

      <p className="text-xs text-muted-foreground">
        Nothing is written until you accept a proposal, and the keyframes are never changed. A cancelled run keeps what the
        frames already answered.
      </p>
    </div>
  );
}

type SetForm = (patch: Partial<PropagationForm>) => void;

const GEOMETRY_WORD: Readonly<Record<string, string>> = { bbox: "box", mask: "mask" };

function seedWords(seed: SeedCandidate, jobAssets: ReadonlyMap<string, TimelineAsset>): string {
  const shape = seed.geometry === null ? "" : ` · ${GEOMETRY_WORD[seed.geometry] ?? seed.geometry}`;
  const from = seed.from === "selection" ? " · the selected object" : "";
  return `${frameName(seed.position, jobAssets.get(seed.assetId)?.index)} · ${seed.labelClass}${shape}${from}`;
}

function SeedFields({
  candidates,
  jobAssets,
  form,
  busy,
  onToggle,
}: {
  readonly candidates: readonly SeedCandidate[];
  readonly jobAssets: ReadonlyMap<string, TimelineAsset>;
  readonly form: PropagationForm;
  readonly busy: boolean;
  readonly onToggle: (seed: SeedCandidate) => void;
}): JSX.Element {
  return (
    <fieldset className="flex min-w-0 flex-col gap-1" disabled={busy} data-testid="propagation-seeds">
      <legend className="mb-1 text-xs font-medium text-muted-foreground">Start from these keyframes</legend>
      {candidates.length === 0 ? (
        <p className="text-xs text-muted-foreground" data-testid="propagation-no-seed">
          No keyframe to start from. Follow a track, or select a saved box or mask on a frame whose labels you reviewed.
        </p>
      ) : (
        <ul className="flex flex-col gap-0.5">
          {candidates.map((seed) => {
            const id = `propagation-seed-${seed.key}`;
            const usable = seed.unusable === null;
            return (
              <li key={seed.key} className="flex items-start gap-1.5 text-xs" data-testid={`propagation-seed-${seed.occurrenceId}`}>
                <Checkbox
                  id={id}
                  checked={form.seeds.has(seed.key)}
                  disabled={busy || (!usable && !form.seeds.has(seed.key))}
                  onCheckedChange={() => onToggle(seed)}
                  aria-describedby={usable ? undefined : `${id}-why`}
                  className="focus-visible:*:data-[slot=checkbox-box]:border-foreground focus-visible:*:data-[slot=checkbox-box]:ring-2 focus-visible:*:data-[slot=checkbox-box]:ring-foreground focus-visible:*:data-[slot=checkbox-box]:ring-offset-1 focus-visible:*:data-[slot=checkbox-box]:ring-offset-background"
                />
                <label htmlFor={id} className={cn("flex min-w-0 flex-col", !usable && "text-muted-foreground")}>
                  <span className="flex items-start gap-1">
                    {usable && <SequenceMarkIcon mark="keyframe" className="mt-0.5 size-3 shrink-0" />}
                    <span className="min-w-0 break-words">{seedWords(seed, jobAssets)}</span>
                  </span>
                  {!usable && <span id={`${id}-why`}>{seed.unusable}</span>}
                </label>
              </li>
            );
          })}
        </ul>
      )}
    </fieldset>
  );
}

function DirectionField({
  ids,
  form,
  busy,
  setForm,
}: {
  readonly ids: string;
  readonly form: PropagationForm;
  readonly busy: boolean;
  readonly setForm: SetForm;
}): JSX.Element {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <span className="text-xs font-medium text-muted-foreground" id={`${ids}-direction`}>
        Direction
      </span>
      <ToggleGroup
        type="single"
        variant="outline"
        size="sm"
        value={form.direction ?? ""}
        disabled={busy}
        onValueChange={(value) => {
          if (value !== "") setForm({ direction: value as PropagationDirection });
        }}
        aria-labelledby={`${ids}-direction`}
        data-testid="propagation-direction"
      >
        {DIRECTIONS.map(({ value, label }) => {
          const Icon = DIRECTION_ICON[value];
          return (
            <ToggleGroupItem key={value} value={value} className="h-8 gap-1 px-2 text-xs pointer-coarse:h-10" data-testid={`propagation-direction-${value}`}>
              <Icon className="size-3.5" aria-hidden="true" />
              {label}
            </ToggleGroupItem>
          );
        })}
      </ToggleGroup>
    </div>
  );
}

function RangeFields({
  ids,
  form,
  check,
  busy,
  occurrences,
  currentPosition,
  speak,
  setForm,
  direction,
  action,
}: {
  readonly ids: string;
  readonly form: PropagationForm;
  readonly check: PropagationCheck;
  readonly busy: boolean;
  readonly occurrences: readonly FrameOccurrence[];
  readonly currentPosition: number | null;
  /** What is wrong with the form may be said. */
  readonly speak: boolean;
  readonly setForm: SetForm;
  /** The direction, at the start of the frames' row. */
  readonly direction: JSX.Element;
  /** The launch, at the end of the frames' row. */
  readonly action: JSX.Element;
}): JSX.Element {
  const chosen = [...form.seeds.values()].map((one) => one.position);
  const edit = (patch: Partial<PropagationForm>): void => setForm({ start: form.start, end: form.end, ...patch, touched: true });
  const fitted = form.direction === null ? null : fitRange(occurrences, chosen, form.direction);
  return (
    <div className="flex flex-col gap-1">
      <div className="flex flex-wrap items-end gap-2">
        {direction}
        <fieldset className="grid w-44 shrink-0 grid-cols-2 gap-2" disabled={busy}>
          <legend className="sr-only">Source frames</legend>
          <NumberField id={`${ids}-start`} label="First source" value={form.start} testId="propagation-start" onChange={(start) => edit({ start })} />
          <NumberField id={`${ids}-end`} label="Last source" value={form.end} testId="propagation-end" onChange={(end) => edit({ end })} />
        </fieldset>
        {action}
      </div>
      <div className="flex flex-wrap items-center gap-1">
        <Withheld reason={fitted === null ? "Choose a keyframe first" : null}>
          <Button
            variant="outline"
            size="xs"
            className="pointer-coarse:h-10"
            data-testid="propagation-fit"
            onClick={() => fitted !== null && edit({ start: String(fitted.start), end: String(fitted.end) })}
          >
            Fit to the keyframes
          </Button>
        </Withheld>
        <Button
          variant="ghost"
          size="xs"
          className="pointer-coarse:h-10"
          data-testid="propagation-from-here"
          disabled={currentPosition === null || busy}
          onClick={() => currentPosition !== null && edit({ start: String(currentPosition) })}
        >
          From this frame
        </Button>
        <Button
          variant="ghost"
          size="xs"
          className="pointer-coarse:h-10"
          data-testid="propagation-to-here"
          disabled={currentPosition === null || busy}
          onClick={() => currentPosition !== null && edit({ end: String(currentPosition) })}
        >
          To this frame
        </Button>
      </div>
      <p className={cn("text-xs", check.ok ? "text-muted-foreground" : "text-destructive")} id={`${ids}-check`} data-testid="propagation-check" role="status">
        {check.ok ? checkWords(check) : speak ? check.reason : ""}
      </p>
    </div>
  );
}

function ModelField({
  ids,
  form,
  models,
  loading,
  connection,
  busy,
  setForm,
}: {
  readonly ids: string;
  readonly form: PropagationForm;
  readonly models: PropagationModels;
  readonly loading: boolean;
  readonly connection: Connection | undefined;
  readonly busy: boolean;
  readonly setForm: SetForm;
}): JSX.Element {
  if (loading) return <p className="text-xs text-muted-foreground">Reading the models set up here…</p>;
  if (models.candidates.length === 0) {
    return (
      <div className="flex flex-col gap-1 text-xs" data-testid="propagation-no-model">
        <p>No model here can propagate yet — add a SAM 2.1 checkpoint from Models first.</p>
        {models.unavailable.map((one) => (
          <p key={one.id} className="text-muted-foreground">
            {one.name}: not ready here — finish setting it up from Models.
          </p>
        ))}
      </div>
    );
  }
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <Label htmlFor={`${ids}-model`} className="text-xs">
        Model
      </Label>
      <Select value={connection?.id ?? ""} onValueChange={(connectionId) => setForm({ connectionId })} disabled={busy}>
        <SelectTrigger id={`${ids}-model`} data-testid="propagation-model" className="h-8 w-full text-xs pointer-coarse:h-10">
          <SelectValue placeholder="Choose a model" />
        </SelectTrigger>
        <SelectContent>
          {models.candidates.map((one) => (
            <SelectItem key={one.id} value={one.id}>
              <span className="flex flex-col items-start">
                <span>{one.name}</span>
                {!opensSequence(one) && <span className="text-xs text-muted-foreground">Not a SAM 2.1 checkpoint — likely refused</span>}
              </span>
            </SelectItem>
          ))}
          {models.unavailable.map((one) => (
            <SelectItem key={one.id} value={one.id} disabled data-testid={`propagation-unavailable-${one.id}`}>
              <span className="flex flex-col items-start">
                <span>{one.name}</span>
                <span className="text-xs text-muted-foreground">Not ready here — finish setting it up from Models</span>
              </span>
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      {form.connectionId !== null && connection === undefined && (
        <p className="text-xs text-destructive" data-testid="propagation-withdrawn">
          The model chosen is no longer offered here — choose again.
        </p>
      )}
      {connection !== undefined && !opensSequence(connection) && (
        <p className="text-xs text-muted-foreground" data-testid="propagation-other-model">
          {OTHER_MODEL_NOTE}
        </p>
      )}
    </div>
  );
}

function NumberField({
  id,
  label,
  value,
  testId,
  onChange,
}: {
  readonly id: string;
  readonly label: string;
  readonly value: string;
  readonly testId: string;
  readonly onChange: (value: string) => void;
}): JSX.Element {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <Label htmlFor={id} className="text-xs font-medium text-muted-foreground">
        {label}
      </Label>
      <Input
        id={id}
        data-testid={testId}
        inputMode="numeric"
        className="h-8 text-xs tabular-nums pointer-coarse:h-10"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </div>
  );
}

function RunStanding({
  run,
  runError,
  cancelAsked,
}: {
  readonly run: SequenceRun | undefined;
  readonly runError: Error | null;
  readonly cancelAsked: boolean;
}): JSX.Element {
  const standing = run === undefined ? null : propagationStanding(run, cancelAsked);
  const measured = run !== undefined && run.state === "running" && run.total !== null && run.total > 0 && run.done !== null;
  return (
    <div className="flex flex-col gap-1">
      {measured && (
        <ProgressBar value={(run.done! / run.total!) * 100} aria-label="Frames answered" data-testid="propagation-progress" className="h-1.5" />
      )}
      <p
        data-testid="propagation-status"
        data-tone={standing?.tone}
        role={standing?.tone === "error" ? "alert" : "status"}
        className={cn("text-xs", standing?.tone === "error" ? "text-destructive" : "text-muted-foreground")}
      >
        {standing?.text ?? (runError === null ? "Starting…" : "The run's progress cannot be read right now.")}
      </p>
    </div>
  );
}

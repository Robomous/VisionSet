/**
 * Ask a detector to track through a range of the sequence: the range, the
 * detector, how it is prompted and how its boxes are linked. The launch writes
 * nothing; the run's answer is reviewed in `TrackProposalReview`.
 */

import {
  Alert,
  AlertDescription,
  Button,
  Input,
  Label,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  cn,
} from "@robomous/ui-core";
import { useId, type Dispatch, type JSX, type SetStateAction } from "react";

import type { Connection } from "../data/inferenceQueries";
import { unavailableProse } from "../screens/modelAvailability";
import type { BackgroundJob } from "../screens/queries";
import { TrackingTarget } from "./TrackingTarget";
import { Withheld } from "./Withheld";
import {
  MASK_PROPAGATION_UNAVAILABLE,
  PROMPT_WORDS,
  checkParameters,
  checkRange,
  runInFlight,
  runStanding,
  trackingPrompts,
  type ParameterField,
  type TrackRunForm,
  type TrackRunSession,
  type TrackingModels,
} from "./trackRunModel";
import type { FrameOccurrence } from "./trackQueries";

export interface TrackRunPanelProps {
  readonly occurrences: readonly FrameOccurrence[];
  readonly currentPosition: number | null;
  readonly session: TrackRunSession;
  readonly onSession: Dispatch<SetStateAction<TrackRunSession>>;
  readonly models: TrackingModels;
  readonly modelsLoading: boolean;
  /** Why no run may be launched from here, or null. */
  readonly withheld: string | null;
  readonly job: BackgroundJob | undefined;
  readonly jobError: Error | null;
  readonly launching: boolean;
  readonly cancelling: boolean;
  /** Launch with the detector and the prompt the panel shows. */
  readonly onLaunch: (connection: Connection, prompt: string | null) => void;
  readonly onCancel: () => void;
}

const FIELDS: readonly { readonly key: ParameterField; readonly label: string; readonly placeholder?: string; readonly mode: "decimal" | "numeric" }[] = [
  { key: "iou", label: "Least overlap to link", mode: "decimal" },
  { key: "maxGap", label: "Largest gap, in frames", mode: "numeric" },
  { key: "minLength", label: "Shortest track, in frames", mode: "numeric" },
  { key: "minConfidence", label: "Minimum confidence", placeholder: "Model default", mode: "decimal" },
];

export function TrackRunPanel(props: TrackRunPanelProps): JSX.Element {
  const { session, onSession, models, occurrences, job } = props;
  const ids = useId();
  const form = session.form;
  const setForm = (patch: Partial<TrackRunForm>): void => onSession((now) => ({ ...now, form: { ...now.form, ...patch } }));
  const range = checkRange(occurrences, form.start, form.end);
  const parameters = checkParameters(form);
  const { connection, prompts, prompt } = chosenDetector(form, models);
  const busy = props.launching || runInFlight(session.launch, job, props.jobError);
  const launchReason = launchWithheld({ withheld: props.withheld, busy, connection, range, parameters });

  return (
    <div className="flex flex-col gap-2" data-testid="track-run-panel">
      <ModeChoice />
      <TrackingTarget />
      <FramesFields ids={ids} form={form} range={range} currentPosition={props.currentPosition} busy={busy} setForm={setForm} />
      <DetectorFields
        ids={ids}
        form={form}
        models={models}
        modelsLoading={props.modelsLoading}
        connection={connection}
        prompts={prompts}
        prompt={prompt}
        busy={busy}
        setForm={setForm}
      />
      <LinkFields ids={ids} form={form} parameters={parameters} busy={busy} setForm={setForm} />

      {session.launchRefusal !== null && (
        <Alert variant="destructive" data-testid="track-run-refusal">
          <AlertDescription>{session.launchRefusal}</AlertDescription>
        </Alert>
      )}

      {session.launch !== null && (
        <RunStanding job={job} jobError={props.jobError} />
      )}

      {busy ? (
        <CancelRun job={job} cancelling={props.cancelling} onCancel={props.onCancel} />
      ) : (
        <Withheld reason={launchReason}>
          <Button
            size="sm"
            className="h-8 text-xs pointer-coarse:h-10"
            data-testid="track-run-launch"
            onClick={() => {
              if (launchReason === null && connection !== undefined) props.onLaunch(connection, prompt);
            }}
          >
            Track these frames
          </Button>
        </Withheld>
      )}
      <p className="text-xs text-muted-foreground">
        Nothing is written until you accept a proposed track. A run stops at the first frame that already carries labels.
      </p>
    </div>
  );
}

type SetForm = (patch: Partial<TrackRunForm>) => void;

/** The detector the form names, else the first on offer, and the prompt it is asked with. */
function chosenDetector(form: TrackRunForm, models: TrackingModels) {
  const connection =
    form.connectionId === null ? models.candidates[0] : models.candidates.find((one) => one.id === form.connectionId);
  const prompts = connection === undefined ? [] : trackingPrompts(connection);
  const prompt = form.prompt !== null && prompts.includes(form.prompt) ? form.prompt : (prompts[0] ?? null);
  return { connection, prompts, prompt };
}

function launchWithheld({
  withheld,
  busy,
  connection,
  range,
  parameters,
}: {
  readonly withheld: string | null;
  readonly busy: boolean;
  readonly connection: Connection | undefined;
  readonly range: ReturnType<typeof checkRange>;
  readonly parameters: ReturnType<typeof checkParameters>;
}): string | null {
  if (withheld !== null) return withheld;
  if (busy) return "A run is in progress";
  if (connection === undefined) return "Choose a detector";
  if (!range.ok) return range.reason;
  if (!parameters.ok) return "Fix the link settings first";
  return null;
}

function ModeChoice(): JSX.Element {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-xs font-medium text-muted-foreground">How</span>
      <div className="flex flex-wrap gap-1" role="group" aria-label="Tracking mode">
        <Button variant="secondary" size="xs" aria-pressed="true" data-testid="track-mode-detection" className="pointer-coarse:h-10">
          Detect and link boxes
        </Button>
        <Withheld reason={MASK_PROPAGATION_UNAVAILABLE}>
          <Button variant="outline" size="xs" aria-pressed="false" data-testid="track-mode-mask" className="pointer-coarse:h-10">
            Propagate a mask
          </Button>
        </Withheld>
      </div>
      <p className="text-xs text-muted-foreground" data-testid="track-mode-mask-reason">
        {MASK_PROPAGATION_UNAVAILABLE}.
      </p>
    </div>
  );
}

function FramesFields({
  ids,
  form,
  range,
  currentPosition,
  busy,
  setForm,
}: {
  readonly ids: string;
  readonly form: TrackRunForm;
  readonly range: ReturnType<typeof checkRange>;
  readonly currentPosition: number | null;
  readonly busy: boolean;
  readonly setForm: SetForm;
}): JSX.Element {
  return (
    <fieldset className="flex flex-col gap-1" disabled={busy}>
      <legend className="mb-1 text-xs font-medium text-muted-foreground">Source frames</legend>
      <div className="grid grid-cols-2 gap-2">
        <RangeField id={`${ids}-start`} label="First" value={form.start} testId="track-run-start" onChange={(start) => setForm({ start })} />
        <RangeField id={`${ids}-end`} label="Last" value={form.end} testId="track-run-end" onChange={(end) => setForm({ end })} />
      </div>
      <div className="flex flex-wrap gap-1">
        <Button
          variant="ghost"
          size="xs"
          className="pointer-coarse:h-10"
          data-testid="track-run-from-here"
          disabled={currentPosition === null || busy}
          onClick={() => currentPosition !== null && setForm({ start: String(currentPosition) })}
        >
          From this frame
        </Button>
        <Button
          variant="ghost"
          size="xs"
          className="pointer-coarse:h-10"
          data-testid="track-run-to-here"
          disabled={currentPosition === null || busy}
          onClick={() => currentPosition !== null && setForm({ end: String(currentPosition) })}
        >
          To this frame
        </Button>
      </div>
      <p
        className={cn("text-xs", range.ok ? "text-muted-foreground" : "text-destructive")}
        data-testid="track-run-range"
        role={range.ok ? undefined : "alert"}
      >
        {range.ok ? `${range.count} ${range.count === 1 ? "frame" : "frames"}, at most 300 a run` : range.reason}
      </p>
    </fieldset>
  );
}

function DetectorFields({
  ids,
  form,
  models,
  modelsLoading,
  connection,
  prompts,
  prompt,
  busy,
  setForm,
}: {
  readonly ids: string;
  readonly form: TrackRunForm;
  readonly models: TrackingModels;
  readonly modelsLoading: boolean;
  readonly connection: Connection | undefined;
  readonly prompts: readonly string[];
  readonly prompt: string | null;
  readonly busy: boolean;
  readonly setForm: SetForm;
}): JSX.Element {
  if (modelsLoading) return <p className="text-xs text-muted-foreground">Reading the models set up here…</p>;
  if (models.candidates.length === 0) {
    return (
      <div className="flex flex-col gap-1 text-xs" data-testid="track-run-no-model">
        <p>No detector here answers in boxes yet — add or finish one from Models first.</p>
        {models.unavailable.map(({ connection: one, reason }) => (
          <p key={one.id} className="text-muted-foreground">
            {one.name}: {unavailableProse(reason)}
          </p>
        ))}
      </div>
    );
  }
  return (
    <>
      <div className="flex flex-col gap-1">
        <Label htmlFor={`${ids}-model`} className="text-xs">
          Detector
        </Label>
        <Select
          value={connection?.id ?? ""}
          onValueChange={(connectionId) => setForm({ connectionId, prompt: null })}
          disabled={busy}
        >
          <SelectTrigger id={`${ids}-model`} data-testid="track-run-model" className="h-8 w-full text-xs pointer-coarse:h-10">
            <SelectValue placeholder="Choose a detector" />
          </SelectTrigger>
          <SelectContent>
            {models.candidates.map((one) => (
              <SelectItem key={one.id} value={one.id}>
                {one.name}
              </SelectItem>
            ))}
            {models.unavailable.map(({ connection: one, reason }) => (
              <SelectItem key={one.id} value={one.id} disabled data-testid={`track-run-unavailable-${one.id}`}>
                <span className="flex flex-col items-start">
                  <span>{one.name}</span>
                  <span className="text-xs text-muted-foreground">{unavailableProse(reason)}</span>
                </span>
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        {form.connectionId !== null && connection === undefined && (
          <p className="text-xs text-destructive" data-testid="track-run-withdrawn">
            The detector chosen is no longer offered here — choose again.
          </p>
        )}
      </div>
      {prompts.length > 1 && <PromptField ids={ids} prompts={prompts} prompt={prompt} busy={busy} setForm={setForm} />}
    </>
  );
}

function PromptField({
  ids,
  prompts,
  prompt,
  busy,
  setForm,
}: {
  readonly ids: string;
  readonly prompts: readonly string[];
  readonly prompt: string | null;
  readonly busy: boolean;
  readonly setForm: SetForm;
}): JSX.Element {
  return (
    <div className="flex flex-col gap-1">
      <Label htmlFor={`${ids}-prompt`} className="text-xs">
        Ask it with
      </Label>
      <Select value={prompt ?? ""} onValueChange={(chosen) => setForm({ prompt: chosen })} disabled={busy}>
        <SelectTrigger id={`${ids}-prompt`} data-testid="track-run-prompt" className="h-8 w-full text-xs pointer-coarse:h-10">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {prompts.map((one) => (
            <SelectItem key={one} value={one}>
              {PROMPT_WORDS[one] ?? one}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

function LinkFields({
  ids,
  form,
  parameters,
  busy,
  setForm,
}: {
  readonly ids: string;
  readonly form: TrackRunForm;
  readonly parameters: ReturnType<typeof checkParameters>;
  readonly busy: boolean;
  readonly setForm: SetForm;
}): JSX.Element {
  return (
    <fieldset className="grid grid-cols-2 gap-2" disabled={busy}>
      <legend className="mb-1 text-xs font-medium text-muted-foreground">Linking boxes into tracks</legend>
      {FIELDS.map((field) => {
        const error = parameters.ok ? undefined : parameters.errors[field.key];
        return (
          <div key={field.key} className="flex min-w-0 flex-col gap-1">
            <Label htmlFor={`${ids}-${field.key}`} className="text-xs">
              {field.label}
            </Label>
            <Input
              id={`${ids}-${field.key}`}
              data-testid={`track-run-${field.key}`}
              inputMode={field.mode}
              placeholder={field.placeholder}
              className="h-8 text-xs pointer-coarse:h-10"
              value={form[field.key]}
              aria-invalid={error !== undefined}
              onChange={(event) => setForm({ [field.key]: event.target.value })}
            />
            {error !== undefined && <p className="text-xs text-destructive">{error}</p>}
          </div>
        );
      })}
    </fieldset>
  );
}

function CancelRun({
  job,
  cancelling,
  onCancel,
}: {
  readonly job: BackgroundJob | undefined;
  readonly cancelling: boolean;
  readonly onCancel: () => void;
}): JSX.Element {
  return (
    <Button
      variant="outline"
      size="sm"
      className="h-8 text-xs pointer-coarse:h-10"
      data-testid="track-run-cancel"
      disabled={job === undefined || job.cancel_requested || cancelling}
      onClick={onCancel}
    >
      {job?.cancel_requested === true ? "Stopping…" : "Cancel the run"}
    </Button>
  );
}

function RangeField({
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
      <Label htmlFor={id} className="text-xs">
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

function RunStanding({ job, jobError }: { readonly job: BackgroundJob | undefined; readonly jobError: Error | null }): JSX.Element {
  const standing = job === undefined ? null : runStanding(job);
  return (
    <p
        data-testid="track-run-status"
        data-tone={standing?.tone}
        role={standing?.tone === "error" ? "alert" : "status"}
        className={cn("text-xs", standing?.tone === "error" ? "text-destructive" : "text-muted-foreground")}
      >
        {standing?.text ?? (jobError === null ? "Starting…" : "The run's progress cannot be read right now.")}
    </p>
  );
}

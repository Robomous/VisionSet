/**
 * The server's judgement of the draft, for the release the dialog was opened
 * from and the model it is judged for (`POST /releases/{id}/recipe-assessment`).
 *
 * Two asks. The draft itself, for the files an export of it writes and the
 * verdicts on the steps it holds. And a probe — every operation in the catalog
 * switched on, at its defaults — for the verdicts on the operations that are
 * off, so a row can say why it cannot be switched on before anybody tries. The
 * probe depends only on the release, the model and the catalog, so it is asked
 * once per model. Every verdict is the resolver's: nothing here judges one.
 */

import { useEffect, useState } from "react";

import { useRecipeAssessment, type AugmentOperation, type RecipeAssessment, type Release, type StepCompatibility } from "../../queries";
import { inRecipeOrder, latestOperations, newAugment, type RecipeSpec } from "../../recipeDraft";

/** How long the draft must be still before it is sent. */
export const SETTLE_MS = 300;

/** `value` once it has stopped changing for `ms`. */
export function useSettled(value: string, ms: number): string {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(value), ms);
    return () => window.clearTimeout(timer);
  }, [value, ms]);
  return settled;
}

/** What the resolver said about one operation: refused, with the entries that refuse it, and any conditions. */
export interface OpVerdict {
  readonly refused: boolean;
  readonly reasons: readonly StepCompatibility[];
  readonly notes: readonly StepCompatibility[];
}

/** The resolution's entries, gathered per step. */
export function verdictsByStep(entries: readonly StepCompatibility[]): ReadonlyMap<string, OpVerdict> {
  const gathered = new Map<string, { reasons: StepCompatibility[]; notes: StepCompatibility[] }>();
  for (const entry of entries) {
    const one = gathered.get(entry.step) ?? { reasons: [], notes: [] };
    if (entry.verdict === "refused") one.reasons.push(entry);
    else if (entry.verdict === "conditional") one.notes.push(entry);
    gathered.set(entry.step, one);
  }
  return new Map([...gathered].map(([step, one]) => [step, { refused: one.reasons.length > 0, ...one }]));
}

/** Every operation on at its newest version and defaults, with the one variant that asks for them. */
export function probeSpec(operations: readonly AugmentOperation[]): RecipeSpec {
  return probing(operations, (operation) => operation.reads_donors !== true);
}

/** The operations that compose other images, alone: the recipe rules refuse them beside a step that moves a label. */
export function composingProbeSpec(operations: readonly AugmentOperation[]): RecipeSpec {
  return probing(operations, (operation) => operation.reads_donors === true);
}

function probing(operations: readonly AugmentOperation[], keep: (operation: AugmentOperation) => boolean): RecipeSpec {
  return {
    target: null,
    steps: inRecipeOrder(
      latestOperations(operations).filter(keep).map((operation) => {
        const step = newAugment(operation);
        return { kind: "augment" as const, op: step.op, amount: Number(step.amount), version: step.version, params: {} };
      }),
      operations,
    ),
    variants_per_asset: 1,
    balance: null,
  };
}

export interface Assessments {
  /** The model the release is judged for; `undefined` when neither the draft nor the export names one. */
  readonly target: string | undefined;
  /** The draft's own assessment: counts or refusal. */
  readonly draft: ReturnType<typeof useRecipeAssessment>;
  /** Whether the draft's answer is for a spec the person has since changed. */
  readonly stale: boolean;
  /** Per op: the draft's verdict for an op it holds, the probe's for the rest. */
  readonly verdicts: ReadonlyMap<string, OpVerdict>;
}

export function useAssessments(release: Release | undefined, target: string | undefined, operations: readonly AugmentOperation[], spec: RecipeSpec | null): Assessments {
  const live = JSON.stringify(spec);
  const specKey = useSettled(live, SETTLE_MS);
  const settled = JSON.parse(specKey) as RecipeSpec | null;
  const draft = useRecipeAssessment(release?.id, target, settled, specKey);
  const probe = probeSpec(operations);
  const probed = useRecipeAssessment(release?.id, target, probe.steps.length === 0 ? null : probe, JSON.stringify(probe));
  const composing = composingProbeSpec(operations);
  const composed = useRecipeAssessment(release?.id, target, composing.steps.length === 0 ? null : composing, JSON.stringify(composing));
  const verdicts = new Map(target === undefined ? [] : [...verdictsByStep(probed.data?.resolution ?? []), ...verdictsByStep(composed.data?.resolution ?? [])]);
  const held = new Set<string>(settled?.steps.flatMap((step) => (step.kind === "augment" ? [step.op] : [])) ?? []);
  for (const [step, verdict] of target === undefined ? [] : verdictsByStep(draft.data?.resolution ?? [])) {
    if (held.has(step)) verdicts.set(step, verdict);
  }
  return { target, draft, stale: draft.isPlaceholderData || specKey !== live, verdicts };
}

export type { RecipeAssessment };

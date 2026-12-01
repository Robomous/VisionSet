/**
 * Class balancing: off until the person turns it on. With a balance, the
 * variants-per-image choice is the most any one training image gets and the
 * server plans each image's count toward the targets; what it plans is read
 * back in the consequence pane.
 */

import type { JSX } from "react";

import { InputGroup, InputGroupInput, ToggleGroup, ToggleGroupItem } from "@robomous/ui-core";
import type { BalanceChoice } from "../../recipeDraft";
import type { RecipeFlow } from "./flow";

const CHOICES: readonly { readonly value: BalanceChoice; readonly label: string }[] = [
  { value: "off", label: "Off" },
  { value: "uniform", label: "Uniform" },
  { value: "class_target", label: "Class targets" },
];

const POLICY_NOTE: Record<BalanceChoice, string> = {
  off: "Every training image gets the same number of variants.",
  uniform: "Raises every class toward the largest one in the training split.",
  class_target: "Raises the classes you name toward a label count each; leave a class empty to keep it as it is.",
};

export function BalanceFields({ flow, classes }: { readonly flow: RecipeFlow; readonly classes: readonly string[] }): JSX.Element {
  const { balance, balanceTargets, maxVariants } = flow.draft;
  const problem = flow.problems.balance[0];
  const named = [...new Set([...classes, ...Object.keys(balanceTargets)])];
  return (
    <section className="flex flex-col gap-2" aria-label="Balance" data-testid="recipe-balance">
      <header className="flex items-baseline justify-between gap-3">
        <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">Balance</h3>
        <span className="truncate text-muted-foreground">Training images only</span>
      </header>
      <ToggleGroup
        type="single"
        variant="outline"
        spacing={0}
        size="sm"
        value={balance}
        onValueChange={(next) => next !== "" && flow.setBalance(next as BalanceChoice)}
        aria-label="Class balance"
        aria-invalid={problem !== undefined || undefined}
        data-testid="recipe-balance-policy"
      >
        {CHOICES.map((choice) => (
          <ToggleGroupItem key={choice.value} value={choice.value} className="text-xs" data-testid={`recipe-balance-${choice.value}`}>
            {choice.label}
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
      <p className="text-pretty text-muted-foreground">{POLICY_NOTE[balance]}</p>
      {balance === "class_target" && (
        <div className="flex flex-col gap-1.5" data-testid="recipe-balance-targets">
          {named.length === 0 && <p className="text-pretty text-muted-foreground">This project's schema names no classes yet.</p>}
          {named.map((name) => (
            <label key={name} className="flex items-center justify-between gap-3">
              <span className="min-w-0 truncate" title={name}>
                {name}
              </span>
              <InputGroup className="w-28">
                <InputGroupInput
                  inputMode="numeric"
                  autoComplete="off"
                  placeholder="no target"
                  aria-label={`Target for ${name}`}
                  data-testid={`recipe-balance-target-${name}`}
                  value={balanceTargets[name] ?? ""}
                  aria-invalid={problem !== undefined || undefined}
                  onChange={(event) => flow.setBalanceTarget(name, event.target.value)}
                  className="tabular-nums"
                />
              </InputGroup>
            </label>
          ))}
        </div>
      )}
      {balance !== "off" && (
        <label className="flex items-center justify-between gap-3">
          <span>Max variants</span>
          <InputGroup className="w-28">
            <InputGroupInput
              inputMode="numeric"
              autoComplete="off"
              placeholder="no cap"
              aria-label="Max variants"
              data-testid="recipe-balance-max"
              value={maxVariants}
              aria-invalid={problem !== undefined || undefined}
              onChange={(event) => flow.setMaxVariants(event.target.value)}
              className="tabular-nums"
            />
          </InputGroup>
        </label>
      )}
    </section>
  );
}

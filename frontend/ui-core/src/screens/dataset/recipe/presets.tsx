/**
 * Start a draft from a ready-made recipe. A preset is an ordinary spec: choosing
 * one copies its augmentations and variants into the draft, which stays the
 * person's to edit and save under their own name. Nothing applies until chosen.
 */

import { useState, type JSX } from "react";

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@robomous/ui-core";
import type { RecipePreset } from "../../queries";
import type { RecipeFlow } from "./flow";

export function PresetPicker({ flow, presets }: { readonly flow: RecipeFlow; readonly presets: readonly RecipePreset[] }): JSX.Element | null {
  const [started, setStarted] = useState<RecipePreset | null>(null);
  if (presets.length === 0) return null;
  return (
    <div className="flex flex-col gap-1.5" data-testid="recipe-presets">
      <span id="recipe-preset-label" className="text-muted-foreground">
        Start from a preset
      </span>
      <Select
        value=""
        onValueChange={(name) => {
          const preset = presets.find((one) => one.name === name);
          if (preset === undefined) return;
          flow.applyPreset(preset.spec);
          setStarted(preset);
        }}
      >
        <SelectTrigger className="w-full" aria-labelledby="recipe-preset-label" data-testid="recipe-preset">
          <SelectValue placeholder="Choose a preset" />
        </SelectTrigger>
        <SelectContent position="popper" side="bottom" sideOffset={4} className="max-h-[min(20rem,var(--radix-select-content-available-height))] w-(--radix-select-trigger-width)">
          {presets.map((preset) => (
            <SelectItem key={preset.name} value={preset.name} data-testid={`recipe-preset-${preset.name}`}>
              <span className="flex flex-col items-start">
                <span>{preset.title}</span>
                <span className="text-xs text-pretty text-muted-foreground">{preset.description}</span>
                {preset.tasks.length > 0 && <span className="text-xs text-muted-foreground">{preset.tasks.join(", ")}</span>}
              </span>
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <p className="text-pretty text-muted-foreground" data-testid="recipe-preset-note">
        {started === null
          ? "Copies the preset's augmentations and variants into this draft. Edit anything before saving."
          : `Started from ${started.title}. It is a draft now: change anything, then save it under your own name.`}
      </p>
    </div>
  );
}

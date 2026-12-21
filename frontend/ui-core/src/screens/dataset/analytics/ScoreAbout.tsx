/**
 * What the measure on screen means, folded under one line until asked for: its
 * definition (UI copy, the wire carries none) and the thresholds, version and
 * model the answer's own provenance names.
 */

import { ChevronRight } from "lucide-react";
import type { JSX } from "react";

import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@robomous/ui-core";

import { DescriptionRow } from "../../../patterns/DataDisplay";
import type { AnalyticsResult } from "../../analyticsQueries";
import { groupLabel, metricLabel, scoreDefinition, scoreThresholds, valueText } from "./analyticsWords";

export function ScoreAbout({ result }: { readonly result: AnalyticsResult }): JSX.Element | null {
  const definition = scoreDefinition(result.metric, result.group_by);
  const thresholds = scoreThresholds(result);
  const provenance = result.provenance;
  if (definition === null && thresholds.length === 0) return null;
  const scored = result.histogram !== null;
  const subject = result.group_by === null || !scored ? metricLabel(result.metric) : groupLabel(result.group_by);
  return (
    <Collapsible data-testid="analytics-about" className="text-xs">
      <CollapsibleTrigger
        className="group flex max-w-full items-center gap-1 rounded-sm text-left outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1 focus-visible:ring-offset-background"
        data-testid="analytics-about-toggle"
      >
        <ChevronRight aria-hidden="true" className="size-3 shrink-0 transition-transform group-data-[state=open]:rotate-90 motion-reduce:transition-none" />
        <span className="font-medium">{scored ? "About this score" : "About this measure"}</span>
        <span className="min-w-0 truncate text-muted-foreground">· {subject}</span>
      </CollapsibleTrigger>
      <CollapsibleContent>
        <div className="mt-2 flex flex-col gap-2 pl-4" data-testid="analytics-about-details">
          {definition !== null && (
            <p className="text-pretty" data-testid="analytics-definition">
              {definition}
            </p>
          )}
          {provenance !== null && (
            <dl className="grid grid-cols-[9rem_minmax(0,1fr)] gap-x-3 gap-y-1">
              {thresholds.map((one) => (
                <DescriptionRow key={one.name} term={one.label} data-testid={`analytics-threshold-${one.name}`}>
                  {valueText(one.value)} <span className="font-mono text-muted-foreground">{one.name}</span>
                </DescriptionRow>
              ))}
              <DescriptionRow term="Algorithm">
                <span className="font-mono">{provenance.algorithm}</span> v{provenance.version}
              </DescriptionRow>
              {provenance.embedding_model !== null && (
                <DescriptionRow term="Vectors of" data-testid="analytics-about-model">
                  {provenance.embedding_model.model_id} <span className="font-mono text-muted-foreground">{provenance.embedding_model.revision.slice(0, 12)}</span>
                </DescriptionRow>
              )}
            </dl>
          )}
        </div>
      </CollapsibleContent>
    </Collapsible>
  );
}

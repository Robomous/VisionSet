/**
 * The quality report, as a panel of the open version's facts
 * (`docs/content/quality.md`): its counts, then each finding with what to do
 * about it.
 *
 * ## A reading, never a gate
 *
 * The report is the kernel's, and it never changes data. This panel adds no
 * rule, refuses nothing and grants no consent: publishing and exporting keep
 * their own guards and the consent they ask for, in their own dialogs. A
 * finding says whether a guard refuses on it, as the report does.
 *
 * ## The working copy's is read, a release's is asked for
 *
 * A draft report is metadata only, so it is read with the rest of the working
 * copy. A release's re-reads every blob its manifest names, as verify does, so
 * it waits for *Check*. Release scope only: what one model's format loses is
 * the Export panel's own preflight, from the same compatibility rows.
 *
 * ## Where a finding is acted on
 *
 * A remedy is made where the work lives, and only a draft's can be: a release is
 * frozen, so its findings link nowhere. A finding about batch work or labels
 * goes to the Overview, where batches are listed; one about classes, to
 * Classes. The vocabulary is open, so a code this build does not know gets its
 * message and remedy and no way out. An asset has no address of its own in the
 * app, so no finding links to one.
 */

import { ArrowUpRight, ListChecks } from "lucide-react";
import type { JSX } from "react";

import { Button, FieldError } from "@robomous/ui-core";
import { refusalProse } from "../../data/refusals";
import { formatCount } from "../../lib/format";
import { EmptyState, ErrorState, LoadingState } from "../../patterns/AsyncStates";
import { StateChip } from "../../patterns/StateChip";
import { useDatasetQuality, useReleaseQuality, type QualityIssue, type QualityReport, type Release } from "../queries";
import { Field, Fold } from "./Fold";
import { qualityState } from "./states";

/** The sections a finding can be acted on in. */
export type QualitySection = "overview" | "schema";

const WHERE: Readonly<Record<string, QualitySection>> = {
  DATASET_EMPTY: "overview",
  UNREVIEWED_WORK: "overview",
  MEMBER_EMPTIED_UNDER_OPEN_WORK: "overview",
  UNLABELED_ASSET: "overview",
  NO_ANNOTATIONS: "overview",
  SCHEMA_MISSING: "schema",
  ANNOTATION_SCHEMA_VIOLATION: "schema",
  CLASS_WITHOUT_EXAMPLES: "schema",
};

const SECTION_NAME: Readonly<Record<QualitySection, string>> = { overview: "Overview", schema: "Classes" };

const GROUPS = [
  { severity: "blocking", title: "Blocking" },
  { severity: "warning", title: "Warnings" },
  { severity: "info", title: "Info" },
] as const;

type OpenSection = ((section: QualitySection) => void) | undefined;

/** The working copy's report: what a publish would freeze, as it stands. */
export function DraftQuality({ datasetId, onOpenSection }: { readonly datasetId: string | undefined; readonly onOpenSection: OpenSection }): JSX.Element {
  const quality = useDatasetQuality(datasetId);
  return (
    <Fold id="quality" icon={ListChecks} title="Quality" answer={<StateChip state={qualityState(quality, "draft")} />} defaultOpen={false}>
      {quality.isError ? (
        <ErrorState message={refusalProse(quality.error)} onRetry={() => void quality.refetch()} />
      ) : quality.data === undefined ? (
        <LoadingState rows={2} label="Reading the quality report" />
      ) : (
        <Findings report={quality.data} onOpenSection={onOpenSection} />
      )}
    </Fold>
  );
}

/** A release's report, on demand. */
export function ReleaseQuality({ release, onOpenSection }: { readonly release: Release; readonly onOpenSection: OpenSection }): JSX.Element {
  const quality = useReleaseQuality(release.id);
  const state = qualityState(quality);
  return (
    <Fold id="quality" icon={ListChecks} title="Quality" answer={<StateChip state={state} />} defaultOpen={false}>
      <Field icon={ListChecks} label="Report">
        <span className="flex w-full min-w-0 items-center justify-between gap-2">
          <StateChip state={state} testId="state-quality" />
          <Button variant="ghost" size="sm" className="-mr-2 shrink-0 text-xs" data-testid={`check-quality-${release.tag}`} disabled={quality.isFetching} onClick={() => void quality.refetch()}>
            Check
          </Button>
        </span>
      </Field>
      {quality.isError ? (
        <FieldError data-testid={`quality-error-${release.tag}`}>{refusalProse(quality.error)}</FieldError>
      ) : quality.data !== undefined ? (
        <Findings report={quality.data} onOpenSection={onOpenSection} />
      ) : null}
    </Fold>
  );
}

function Findings({ report, onOpenSection }: { readonly report: QualityReport; readonly onOpenSection: OpenSection }): JSX.Element {
  if (report.issues.length === 0) {
    return <EmptyState size="inline" art="success" title="No problems found." description="A clean report does not mean the labels are right." data-testid="quality-clean" />;
  }
  return (
    <div className="flex flex-col gap-3 pt-1" data-testid="quality-findings">
      {GROUPS.map(({ severity, title }) => {
        const issues = report.issues.filter((issue) => issue.severity === severity);
        if (issues.length === 0) return null;
        return (
          <section key={severity} aria-label={title} className="flex flex-col gap-2" data-testid={`quality-${severity}`}>
            <h3 className="text-xs font-semibold">
              {title} <span className="font-normal text-muted-foreground tabular-nums">{formatCount(issues.length)}</span>
            </h3>
            <ul className="flex flex-col gap-2.5">
              {issues.map((issue) => (
                <Finding key={`${issue.scope}:${issue.code}`} issue={issue} onOpenSection={onOpenSection} />
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

/** Whether a guard refuses on the finding, in the report's own terms. */
function enforcement(issue: QualityIssue): string {
  if (issue.guard === null) return "Reported only; nothing refuses on it";
  if (issue.consent !== null) return "Refused unless someone consents";
  return "Refused until it is dealt with";
}

function Finding({ issue, onOpenSection }: { readonly issue: QualityIssue; readonly onOpenSection: OpenSection }): JSX.Element {
  const where = issue.scope === "draft" ? WHERE[issue.code] : undefined;
  return (
    <li className="flex flex-col gap-0.5 text-xs" data-testid={`quality-issue-${issue.code}`}>
      <p className="font-medium">{issue.message}</p>
      {issue.remedy !== "" && <p className="text-muted-foreground" data-testid="quality-remedy">{issue.remedy}</p>}
      <p className="flex flex-wrap items-center gap-x-1.5 text-muted-foreground">
        <span className="tabular-nums">{formatCount(issue.count)} found</span>
        <span aria-hidden="true">·</span>
        <span>{enforcement(issue)}</span>
        {where !== undefined && onOpenSection !== undefined && (
          <>
            <span aria-hidden="true">·</span>
            <Button variant="link" className="h-auto p-0 text-xs" data-testid={`quality-open-${issue.code}`} onClick={() => onOpenSection(where)}>
              {SECTION_NAME[where]}
              <ArrowUpRight className="size-3" strokeWidth={1.75} aria-hidden="true" />
            </Button>
          </>
        )}
      </p>
    </li>
  );
}

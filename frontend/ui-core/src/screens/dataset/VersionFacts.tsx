/**
 * The open version's panels, at the top of the left rail. Its numbers are the
 * KPI row over the page (`VersionKpis.tsx`); the rail holds what the numbers
 * cannot say.
 *
 * The working copy's is its classes — the Overview's own panel
 * (`patterns/project/ClassRail.tsx`), read off the trunk — because what a
 * release would teach a model is the question before publishing — and, folded,
 * the membership log of how the trunk got there (`Changes.tsx`). A release's
 * are its proof and its export, each a panel that folds (`Fold.tsx`). Both
 * carry the quality report as a folded panel of its own (`Quality.tsx`).
 *
 * ## A release's export is a panel too
 *
 * The model, the recipe and the button — in the rail with the rest, open by
 * default, because it is what a release is opened for. The job's state is the
 * panel's answer, open or folded. The form behind it wraps these facts alone
 * (`DatasetScreen`), so folding keeps it — and its job — mounted.
 *
 * ## A release is the only truly immutable artifact
 *
 * `docs/content/releases.md`: the manifest is a pure function of content. So a
 * release offers no edit and no delete here; its actions are the ones that
 * read it — verify it, take its manifest, export it.
 *
 * ## Verification is on demand, because it re-reads every blob
 *
 * `ReleaseService.verify` re-reads and re-hashes the lot, which is not
 * something to do because a column rendered: the query is `enabled: false` and
 * Verify runs it. A verify or a download that could not be asked is said in a
 * sentence under its row, and a stale report never stays under a failed one.
 */

import { ChevronRight, Cpu, Fingerprint, History, Info, ListChecks, PackageCheck, ShieldCheck, Tags } from "lucide-react";
import type { JSX } from "react";

import { Button, FieldError, Skeleton } from "@robomous/ui-core";
import { refusalProse } from "../../data/refusals";
import { formatCount } from "../../lib/format";
import { WarnTip } from "../../patterns/WarnTip";
import { CLASS_RAIL_ROWS, ClassRail } from "../../patterns/project/ClassRail";
import { saveBlob } from "../download";
import { imbalanceNote } from "../imbalance";
import { classRows } from "../overviewRows";
import { useActiveSchema, useDatasetChanges, useDownloadManifest, useProjectDataset, useVerifyRelease, type DatasetStats, type Release } from "../queries";
import { Changes } from "./Changes";
import { DraftQuality, ReleaseQuality, type QualitySection } from "./Quality";
import type { ExportParts } from "./ExportForm";
import { Field, Fold } from "./Fold";
import { Manifest } from "./Manifest";
import { RecipeChoice } from "./RecipeChoice";
import { integrityState, jobState } from "./states";
import { StateChip } from "../../patterns/StateChip";
import { Verification } from "./Verification";
import type { DatasetVersion } from "./versions";

export interface VersionFactsProps {
  readonly projectId: string;
  readonly version: DatasetVersion;
  readonly stats: DatasetStats | undefined;
  readonly parts: ExportParts | null;
  /** Where a quality finding is acted on; without it, findings offer no way there. */
  readonly onOpenSection?: ((section: QualitySection) => void) | undefined;
  /** Opens another version — a release's pill in the change log; without it, the pills are tags only. */
  readonly onOpenVersion?: ((id: string) => void) | undefined;
}

export function VersionFacts({ projectId, version, stats, parts, onOpenSection, onOpenVersion }: VersionFactsProps): JSX.Element {
  if (version.release !== null) return <ReleaseFacts projectId={projectId} release={version.release} parts={parts} onOpenSection={onOpenSection} />;
  if (stats === undefined) return <WorkingFactsSkeleton projectId={projectId} />;
  return <WorkingFacts projectId={projectId} stats={stats} onOpenSection={onOpenSection} onOpenVersion={onOpenVersion} />;
}

/**
 * The working copy's facts while the trunk's counts are being read: the same
 * three bands in the same boxes, so the numbers arriving move nothing. The
 * classes band keeps the rail's own padding and row height, and as many legend
 * rows as the active schema declares (the legend never draws more than
 * `CLASS_RAIL_ROWS`, then Others); the Quality and Changes bands are the folded
 * bands `Fold` draws, at their one height.
 */
export function WorkingFactsSkeleton({ projectId }: { readonly projectId: string }): JSX.Element {
  const schema = useActiveSchema(projectId);
  // Before the schema is read either, four is the usual project's.
  const declared = schema.data?.classes.length ?? 4;
  const rows = declared <= CLASS_RAIL_ROWS ? declared : CLASS_RAIL_ROWS + 1;
  return (
    <div aria-busy="true" className="flex flex-col divide-y divide-border/70" data-testid="dataset-stats-loading">
      <span className="sr-only">Reading the dataset</span>
      <div aria-hidden="true" className="@container">
        <div className="flex min-h-12 items-center gap-2.5 border-b border-border/70 px-4 py-2 md:px-6">
          <Tags className="size-4 shrink-0 text-muted-foreground" strokeWidth={1.75} />
          <span className="text-sm font-semibold tracking-tight">Classes</span>
        </div>
        <div className="flex flex-col gap-3 px-4 pt-4 pb-3 md:px-6">
          {/* The share bar and its readout, as `ClassShareBar` stacks them. */}
          <div className="flex flex-col gap-2">
            <Skeleton className="h-2 w-full rounded-[3px]" />
            <div className="flex h-6 items-center">
              <Skeleton className="h-4 w-2/3" />
            </div>
          </div>
          {/* The legend's own grid, so the rows fall in the columns the real ones do. */}
          <ol className="-mx-2 grid grid-cols-1 @min-[36rem]:grid-flow-col @min-[36rem]:grid-cols-2 @min-[36rem]:gap-x-6" style={{ gridTemplateRows: `repeat(${Math.ceil(rows / 2)}, auto)` }}>
            {Array.from({ length: rows }, (_, index) => (
              <li key={index} className="flex h-7 items-center px-2">
                <Skeleton className="h-3.5 w-full" />
              </li>
            ))}
          </ol>
        </div>
      </div>
      <SkeletonBand icon={ListChecks} title="Quality" />
      <SkeletonBand icon={History} title="Changes" />
    </div>
  );
}

/** A folded `Fold` band with nothing to say yet. */
function SkeletonBand({ icon: Glyph, title }: { readonly icon: typeof History; readonly title: string }): JSX.Element {
  return (
    <div aria-hidden="true" className="flex min-h-12 w-full items-center gap-2.5 px-4 py-2 md:px-6">
      <Glyph className="size-4 shrink-0 text-muted-foreground" strokeWidth={1.75} />
      <span className="shrink-0 text-sm font-semibold tracking-tight">{title}</span>
      <ChevronRight className="ml-auto size-4 shrink-0 text-muted-foreground" strokeWidth={1.75} />
    </div>
  );
}

/** What the working copy would teach a model: its classes, as the Overview draws them. */
function WorkingFacts({
  projectId,
  stats,
  onOpenSection,
  onOpenVersion,
}: {
  readonly projectId: string;
  readonly stats: DatasetStats;
  readonly onOpenSection: VersionFactsProps["onOpenSection"];
  readonly onOpenVersion: VersionFactsProps["onOpenVersion"];
}): JSX.Element {
  const schema = useActiveSchema(projectId);
  const dataset = useProjectDataset(projectId);
  const changes = useDatasetChanges(dataset.data?.id);
  return (
    <div className="flex flex-col divide-y divide-border/70" data-testid="dataset-stats">
      <ClassRail rows={classRows(stats, schema.data?.classes)} totalAnnotations={stats.annotation_count} note={imbalanceNote(stats.classes)} />
      <DraftQuality datasetId={dataset.data?.id} onOpenSection={onOpenSection} />
      <Fold id="changes" icon={History} title="Changes" answer={changes.data === undefined ? undefined : `${formatCount(changes.data.total)} ${changes.data.total === 1 ? "entry" : "entries"}`} defaultOpen={false}>
        <Changes projectId={projectId} datasetId={dataset.data?.id} onOpenVersion={onOpenVersion} />
      </Fold>
    </div>
  );
}

function ReleaseFacts({ projectId, release, parts, onOpenSection }: { readonly projectId: string; readonly release: Release; readonly parts: ExportParts | null; readonly onOpenSection: VersionFactsProps["onOpenSection"] }): JSX.Element {
  const verify = useVerifyRelease(release.id);
  const manifest = useDownloadManifest(release.id);
  const integrity = integrityState(release, verify);
  const job = parts === null ? null : jobState(parts);
  return (
    // A hairline between panels, as between every cell on the page.
    <div className="flex flex-col divide-y divide-border/70" data-testid={`release-${release.tag}`}>
      <Fold id="proof" icon={ShieldCheck} title="Proof" answer={<StateChip state={integrity} />}>
        <Field icon={ShieldCheck} label="Integrity">
          <span className="flex w-full min-w-0 items-center justify-between gap-2">
            <StateChip state={integrity} testId="state-integrity" />
            <Button variant="ghost" size="sm" className="-mr-2 shrink-0 text-xs" data-testid={`verify-${release.tag}`} disabled={verify.isFetching} onClick={() => void verify.refetch()}>
              Verify
            </Button>
          </span>
        </Field>
        {verify.isError ? (
          <FieldError data-testid={`verify-error-${release.tag}`}>{refusalProse(verify.error)}</FieldError>
        ) : verify.data !== undefined && !verify.data.ok ? (
          <Verification report={verify.data} tag={release.tag} />
        ) : null}
        <Field icon={Fingerprint} label="Manifest">
          <Manifest
            hash={release.manifest_hash}
            downloadTestId={`manifest-${release.tag}`}
            downloading={manifest.isPending}
            onDownload={() => manifest.mutate(undefined, { onSuccess: (blob) => saveBlob(blob, `${release.tag}-manifest.json`) })}
          />
        </Field>
        {/* A download that said nothing when it failed is indistinguishable from a browser that swallowed the save dialog. */}
        {manifest.isError && <FieldError data-testid={`manifest-error-${release.tag}`}>{refusalProse(manifest.error)}</FieldError>}
      </Fold>
      <ReleaseQuality release={release} onOpenSection={onOpenSection} />
      {parts !== null && (
        <Fold
          id="export"
          icon={PackageCheck}
          title="Export"
          answer={job === null ? "Not exported this session" : <StateChip state={job} testId="export-job-state" />}
          answerAlways
        >
          <ExportFields projectId={projectId} release={release} parts={parts} />
        </Fold>
      )}
    </div>
  );
}

/**
 * The export's fields: the model — with what its format cannot carry as a
 * warning beside it — the recipe, what the server notes about the export, the
 * consent a lossy export asks for, what went wrong, and the button.
 */
function ExportFields({ projectId, release, parts }: { readonly projectId: string; readonly release: Release; readonly parts: ExportParts }): JSX.Element {
  const warning = parts.warning;
  return (
    <div className="flex flex-col gap-1" data-testid="export-form">
      <Field
        icon={Cpu}
        label="Model"
        htmlFor="export-target"
        action={
          warning === null ? undefined : (
            <WarnTip title={warning.title} size="sm" testId={warning.testId}>
              {warning.body}
            </WarnTip>
          )
        }
      >
        <div className="w-full min-w-0">{parts.target}</div>
      </Field>
      <RecipeChoice projectId={projectId} release={release} target={parts.targetName} value={parts.recipe} onChange={parts.onRecipe} />
      {parts.notes.length > 0 && (
        <div data-testid="export-notes">
          <Field icon={Info} label="Notes">
            {null}
          </Field>
          <ul className="list-disc pl-5 text-xs/relaxed text-muted-foreground" aria-label="Export notes">
            {parts.notes.map((note) => (
              <li key={note} className="break-words">
                {note}
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="flex flex-col gap-1" data-export-action>
        {parts.consent}
        {parts.failures}
        <Button className="mt-2 w-full" data-testid="export-submit" disabled={parts.disabled} onClick={parts.submit}>
          {parts.label}
        </Button>
      </div>
      {parts.consentDetails}
    </div>
  );
}

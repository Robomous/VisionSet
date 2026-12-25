/**
 * The curation-and-publication tail, as a line of versions: the trunk as it
 * stands, and every release frozen out of it.
 *
 * ## Two columns
 *
 * The left column holds the open version's facts on top (`VersionFacts`), each
 * a section that folds and says its answer while folded, and the releases docked
 * at its foot (`VersionNav`), so opening one never moves the list. The wall takes
 * the rest; the selected image opens beside it in the Images section's own
 * detail (`dataset/Member.tsx`), so a picture reads the same wherever it is
 * opened.
 *
 * ## Publish in the project bar, Export in the column
 *
 * The working copy's forward action is *Publish release*, in the project bar.
 * A release's is its export, a section of its facts with the rest — the model,
 * the recipe, the button and the job's state — so the bar draws nothing for a
 * release. The export's form wraps the release's facts alone, so opening
 * another version never re-mounts the column, and folding Export keeps the form
 * — and its job — mounted.
 *
 * ## Recipes are chosen where they are used
 *
 * A recipe exists for an export, so it is chosen, written, edited and deleted
 * in a release's Export section (`dataset/RecipeChoice.tsx`), each write in its
 * own dialog — never shelved beside the versions.
 *
 * ## Images or Analytics
 *
 * The wall shows the open version's images, or the same version measured
 * (`dataset/analytics/AnalyticsView.tsx`). Which one is component state — the
 * host's `tab`, `analytics` or any other name — never a path segment or a query
 * parameter. A version with no assets has nothing to measure, so Analytics is
 * withheld with its reason beside the switch, not hidden.
 */

import { ChartColumn, ImageIcon, PackagePlus } from "lucide-react";
import { useCallback, useState, type JSX } from "react";

import { Async } from "../data/Async";
import { refusalProse } from "../data/refusals";
import { Button, cn } from "@robomous/ui-core";
import { ErrorState, LoadingState } from "../patterns/AsyncStates";
import { PageStatus } from "../patterns/PageStatus";
import { Segmented } from "../patterns/Segmented";
import { SectionActions } from "../patterns/SectionActions";
import { PublishDialog } from "./dataset/dialogs";
import { ExportForm } from "./dataset/ExportForm";
import { FoldsProvider } from "./dataset/Fold";
import { VersionFacts } from "./dataset/VersionFacts";
import { VersionKpis } from "./dataset/VersionKpis";
import { VersionNav } from "./dataset/VersionNav";
import { VersionView } from "./dataset/VersionView";
import { AnalyticsView } from "./dataset/analytics/AnalyticsView";
import { SavedViewsSheet } from "./dataset/analytics/SavedViewsSheet";
import { reachOf } from "./dataset/analytics/savedViewWords";
import { OpenedVersionContext, useOpenedVersion } from "./dataset/analytics/useOpenedVersion";
import type { QualitySection } from "./dataset/Quality";
import type { DatasetTab } from "./dataset/tabs";
import { Count } from "./dataset/Count";
import { datasetVersions, type DatasetVersion } from "./dataset/versions";
import { useDatasetStats, useProjectDataset, useReleases } from "./queries";

export type { DatasetTab };

export interface DatasetScreenProps {
  readonly projectId: string;
  /** `analytics` opens the Analytics view; any other name, the images. */
  readonly tab?: string;
  readonly onTabChange?: (tab: DatasetTab) => void;
  /** Opens another section of the project, where a quality finding is acted on. */
  readonly onOpenSection?: (section: QualitySection) => void;
  /** Opens a batch where the project shows batches. */
  readonly onOpenBatch?: ((batchId: string) => void) | undefined;
}

/**
 * Fitted to the window at `lg` and up, less the host's chrome and the 48px
 * project bar, as the Overview is: the rail and the wall scroll inside their
 * own cells and the page never does.
 */
const FIT = "lg:h-[calc(100dvh-var(--page-inset-top,0px)-var(--page-inset-bottom,0px)-3rem)] lg:min-h-[30rem]";

/** Below `lg` the project bar becomes a strip over a padded column, so the sheet is framed instead of running edge to edge. */
// The frame's top rule is 1px of the empty state's distance to its spot (`.vs-empty-top`).
const FRAMED_BELOW_LG = "max-lg:overflow-hidden max-lg:rounded-lg max-lg:border max-lg:border-border/70 max-lg:[--vs-empty-frame:1px]";

/**
 * The work row on the KPI row's four columns from `xl`, a 1px gap over the
 * border colour between its cells, so every vertical hairline on the page
 * continues one from the KPIs: the rail takes one, the wall three.
 */
const WORK_ROW = "grid min-h-0 flex-1 gap-px bg-border/70 lg:grid-cols-[20rem_minmax(0,1fr)] xl:grid-cols-4";

type WallView = "images" | "analytics";

/** Why a version cannot be measured, or `null` while it can — or while its count is still loading. */
function analyticsWithheld(version: DatasetVersion): string | null {
  if (version.release !== null) return version.release.asset_count === 0 ? "This release holds no assets to measure." : null;
  return version.images === 0 ? "Nothing to measure yet — add a batch to the dataset first." : null;
}

export function DatasetScreen({ projectId, tab, onTabChange, onOpenSection, onOpenBatch }: DatasetScreenProps): JSX.Element {
  const dataset = useProjectDataset(projectId);
  const stats = useDatasetStats(dataset.data?.id);
  const releases = useReleases(dataset.data?.id);
  const [publishing, setPublishing] = useState(false);
  const opened = useOpenedVersion();
  const [browsing, setBrowsing] = useState(false);
  const browse = useCallback(() => setBrowsing(true), []);

  const versions = datasetVersions(stats.data, releases.data?.items ?? []);
  const version = versions.find((one) => one.id === opened.version) ?? versions[0];
  const releaseCount = releases.data === undefined ? undefined : versions.length - 1;
  const release = version.release;
  const wall = useWallView(tab, onTabChange, analyticsWithheld(version));
  const switcher = <WallSwitcher withheld={wall.withheld} view={wall.view} onChange={wall.show} />;

  return (
    <FoldsProvider>
      <div className="flex min-h-0 min-w-0 flex-1 flex-col" data-testid="dataset-screen">
        {/* The project bar is the section's header; this names it to the outline. */}
        <h1 className="sr-only">Dataset</h1>
        {release === null && (
          <SectionActions>
            <Button size="lg" data-testid="publish-release" aria-label="Publish release" disabled={dataset.data === undefined} onClick={() => setPublishing(true)}>
              <PackagePlus data-icon="inline-start" className="size-3.5" strokeWidth={1.75} aria-hidden="true" />
              Publish
            </Button>
          </SectionActions>
        )}

        {/* One sheet of cells, as every project screen is: hairlines between them, no cards. */}
        <div className={cn("flex min-w-0 flex-col gap-px bg-border/70", FIT, FRAMED_BELOW_LG)}>
          <VersionKpis projectId={projectId} version={version} versions={versions} releaseCount={releaseCount} stats={stats.data} />
          <div className={WORK_ROW}>
            <VersionNav
              versions={versions}
              open={version.id}
              onOpen={opened.open}
              head={<VersionFactsHead projectId={projectId} version={version} stats={stats} onOpenSection={onOpenSection} onOpenVersion={opened.open} />}
              loading={releases.isPending}
            >
              <ReleasesError releases={releases} />
            </VersionNav>
            <div className="flex min-h-0 min-w-0 flex-col bg-background lg:flex-row xl:col-span-3">
              <OpenedVersionContext value={opened}>
                <Wall view={wall.view} projectId={projectId} datasetId={dataset.data?.id} version={version} versions={versions} stats={stats.data} switcher={switcher} turn={opened.turn} onSavedViews={browse} onOpenBatch={onOpenBatch} />
              </OpenedVersionContext>
            </div>
          </div>
        </div>

        <PublishDialog datasetId={dataset.data?.id ?? ""} stats={stats.data} open={publishing} onClose={() => setPublishing(false)} />
        <SavedViewsSheet
          open={browsing}
          projectId={projectId}
          reach={(scope) => reachOf(scope, { versions, datasetId: dataset.data?.id, counted: stats.data !== undefined, releases: releases.data !== undefined ? "read" : releases.isError ? "unread" : "reading" })}
          onOpenView={(id, state) => {
            opened.openSaved(id, state);
            setBrowsing(false);
          }}
          onClose={() => setBrowsing(false)}
        />
        <PageStatus>
          <DatasetStatus version={version} releaseCount={releaseCount} />
        </PageStatus>
      </div>
    </FoldsProvider>
  );
}

function useWallView(tab: string | undefined, onTabChange: ((tab: DatasetTab) => void) | undefined, withheld: string | null) {
  const [heldView, setHeldView] = useState<WallView>(tab === "analytics" ? "analytics" : "images");
  const asked: WallView = onTabChange === undefined ? heldView : tab === "analytics" ? "analytics" : "images";
  const view: WallView = withheld === null ? asked : "images";
  function show(next: WallView): void {
    if (onTabChange === undefined) setHeldView(next);
    else onTabChange(next === "analytics" ? "analytics" : "overview");
  }
  return { view, withheld, show };
}

function WallSwitcher({ withheld, view, onChange }: { readonly withheld: string | null; readonly view: WallView; readonly onChange: (next: WallView) => void }): JSX.Element {
  return (
    <div className="flex shrink-0 items-center gap-2">
      {withheld !== null && (
        <span className="text-xs text-muted-foreground" data-testid="analytics-withheld">
          {withheld}
        </span>
      )}
      <Segmented<WallView>
        label="Show"
        value={view}
        onChange={onChange}
        testId="dataset-view"
        options={[
          { value: "images", label: "Images", icon: ImageIcon, testId: "dataset-view-images" },
          { value: "analytics", label: "Analytics", icon: ChartColumn, disabled: withheld !== null, testId: "dataset-view-analytics" },
        ]}
      />
    </div>
  );
}

// One tree for every version: the release's export form wraps its facts
// alone, so opening another version never re-mounts the rail or the wall and
// the rail keeps its scroll. Folding Export keeps the form mounted (`Fold`
// folds an inert body), so a job keeps running while it is folded.
function VersionFactsHead({
  projectId,
  version,
  stats,
  onOpenSection,
  onOpenVersion,
}: {
  readonly projectId: string;
  readonly version: DatasetVersion;
  readonly stats: ReturnType<typeof useDatasetStats>;
  readonly onOpenSection: ((section: QualitySection) => void) | undefined;
  readonly onOpenVersion: (id: string) => void;
}): JSX.Element {
  const release = version.release;
  return (
    <section aria-label={`About ${version.title}`} data-testid="version-facts" className="shrink-0">
      {release === null ? (
        stats.isError && stats.data === undefined ? (
          // A failed read stands on the rail's inset, as a message.
          <div className="px-4 py-3 md:px-6">
            <Async query={stats}>{(counts) => <VersionFacts projectId={projectId} version={version} stats={counts} parts={null} onOpenSection={onOpenSection} onOpenVersion={onOpenVersion} />}</Async>
          </div>
        ) : (
          // Loading draws the bands the facts will, so they arrive without moving anything.
          <VersionFacts projectId={projectId} version={version} stats={stats.data} parts={null} onOpenSection={onOpenSection} onOpenVersion={onOpenVersion} />
        )
      ) : (
        <ExportForm key={release.id} projectId={projectId} releaseId={release.id} tag={release.tag} render={(parts) => <VersionFacts projectId={projectId} version={version} stats={stats.data} parts={parts} onOpenSection={onOpenSection} />} />
      )}
    </section>
  );
}

/** A list that could not be read is said, never shown as a dataset with no releases. */
function ReleasesError({ releases }: { readonly releases: ReturnType<typeof useReleases> }): JSX.Element | null {
  if (!releases.isError) return null;
  return (
    <div className="border-t border-border/70 px-4 py-3 md:px-6" data-testid="releases-error">
      <ErrorState message={refusalProse(releases.error)} onRetry={() => void releases.refetch()} />
    </div>
  );
}

function Wall({
  view,
  projectId,
  datasetId,
  version,
  versions,
  stats,
  switcher,
  turn,
  onSavedViews,
  onOpenBatch,
}: {
  readonly view: WallView;
  readonly projectId: string;
  readonly datasetId: string | undefined;
  readonly version: DatasetVersion;
  readonly versions: readonly DatasetVersion[];
  readonly stats: ReturnType<typeof useDatasetStats>["data"];
  readonly switcher: JSX.Element;
  /** Moves when a saved view is opened, which starts Analytics over from it. */
  readonly turn: number;
  readonly onSavedViews: () => void;
  readonly onOpenBatch: ((batchId: string) => void) | undefined;
}): JSX.Element {
  if (view === "images") {
    const latestTag = versions[1]?.release?.tag ?? null;
    return <VersionView key={version.id} projectId={projectId} datasetId={datasetId} version={version} latestTag={latestTag} switcher={switcher} />;
  }
  if (version.release === null && stats === undefined) return <LoadingState rows={6} label="Loading the dataset" className="flex-1 p-4 md:p-6" />;
  return (
    <AnalyticsView
      key={`${version.id}:${turn}`}
      projectId={projectId}
      datasetId={datasetId}
      version={version}
      versions={versions}
      classes={stats?.classes.map((one) => one.label_class) ?? []}
      switcher={switcher}
      onSavedViews={onSavedViews}
      onOpenBatch={onOpenBatch}
    />
  );
}

function DatasetStatus({ version, releaseCount }: { readonly version: DatasetVersion; readonly releaseCount: number | undefined }): JSX.Element {
  return (
    <span className="tabular-nums" data-testid="dataset-status">
      {version.title} · <Count value={version.images} /> {version.images === 1 ? "asset" : "assets"} · <Count value={releaseCount} /> {releaseCount === 1 ? "release" : "releases"}
    </span>
  );
}

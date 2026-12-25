/**
 * `@visionset/ui-core` — VisionSet's domain components, screens, and design
 * tokens, over the Robomous design system, plus the generated typed API
 * contract and the data port a host implements against it.
 *
 * The design system itself lives in `@robomous/ui-core`; this package
 * re-exports its whole surface so a consumer keeps one import, and adds
 * what is VisionSet's own.
 *
 * ## What a consumer imports
 *
 * ```ts
 * import "@visionset/ui-core/styles.css";           // once, in the app's entry
 * import { Button, Card, EmptyState } from "@visionset/ui-core";
 * ```
 *
 * The stylesheet is the contract: Tailwind v4 reads its `@theme` block, so
 * `bg-primary` in a component here and `bg-primary` in a screen in `@visionset/app`
 * are the same colour by construction. There is no `tailwind.config.js` in this
 * repository and there must not be one — the tokens would acquire a second home.
 *
 * ## The rule this package exists to make enforceable
 *
 * `DESIGN.md`'s first principle: **never a hex or a `var()` colour in a class
 * string.** `tests/scripts/design_tokens.test.mjs` scans every tracked frontend
 * file for one and fails the build. v1 spent its life migrating away from hardcoded
 * colours; VisionSet starts clean, so the legacy escape hatch does not come along.
 *
 * ## Layering
 *
 * `app/` is navigation, layout and composition — the enterprise rule. A
 * capability that lands there instead of here is an architecture bug by
 * definition, because the future enterprise UI cannot reuse it. Screens are
 * components in this package; routes are in the app.
 *
 * The public surface is listed explicitly rather than `export *`, so what this
 * package promises stays auditable — the rule `generated/api.ts` already follows.
 */

// The design system, whole: primitives, lib helpers, foundation tokens.
// Everything it exports is re-exported here.
export * from "@robomous/ui-core";

// VisionSet's own token extensions, over the foundation's.
export { EXTENSIONS } from "./tokens.js";

// The class palette. Re-exported from the annotator, never respelled — see the
// argument in `palette.ts`.
export { CLASS_FILL_OPACITY, classColor } from "./palette.js";
export type { LabelClass } from "./palette.js";

// The three states every async surface owes.
export {
  EmptyState,
  ErrorState,
  LoadingState,
  type EmptyStateProps,
  type ErrorStateProps,
  type LoadingStateProps,
} from "./patterns/AsyncStates.js";
// The drawing an empty state carries, for a surface that composes its own.
export { EmptyArt, type EmptyArtName, type EmptyArtProps, type EmptyArtSize } from "./patterns/EmptyArt.js";
// The pages that cannot be what was asked for: no such page, a record that is
// gone, a screen that stopped working — with their one way on.
export { ErrorLink, ErrorPage, type ErrorKind, type ErrorPageProps } from "./patterns/ErrorPage.js";
export type { RoutedLink } from "./patterns/routed.js";

// The data-surface parts. Four rather than six: `EmptyState` is already
// above and Chip is `Badge`, so neither is respelled here.
export {
  CLASS_ROW_PX,
  ClassListRow,
  DescriptionList,
  DescriptionRow,
  DistributionBar,
  StatCard,
  ThumbnailGrid,
  type ClassListRowProps,
  type DescriptionListProps,
  type DescriptionRowProps,
  type DistributionBarProps,
  type StatCardProps,
  type ThumbnailGridProps,
} from "./patterns/DataDisplay.js";

// How a number and a moment are written, so eight screens do not each decide.
export { formatCount, formatPercent, formatShare, formatWhen } from "./lib/format.js";

// The page's theme: screens follow `.dark` on `<html>` (`useTheme`); a host sets
// it from the viewer's preference.
export {
  THEME_PREFERENCES,
  THEME_PREF_STORAGE_KEY,
  readThemePreference,
  resolveTheme,
  setThemePreference,
  startTheme,
  useTheme,
  useThemePreference,
  type Theme,
  type ThemePreference,
} from "./lib/theme.js";

// The project components the Overview is composed from. Data-only, like the
// data-surface parts above: view models in, callbacks out, nothing fetched.
export { ItemContextMenu, ItemMenuButton, type ItemContextMenuProps, type ItemMenuButtonProps } from "./patterns/ItemMenu.js";
export { presentGroups, type MenuAction, type MenuEntry, type MenuGroups, type MenuSub } from "./patterns/itemMenuModel.js";
export { ProjectCard, type ProjectCardProps } from "./patterns/project/ProjectCard.js";
export { ProjectKpi, type ProjectKpiProps } from "./patterns/project/ProjectKpi.js";
export { ViewSwitch, type ViewSwitchOption, type ViewSwitchProps } from "./patterns/project/ViewSwitch.js";
export {
  ClassDistribution,
  type ClassDistributionProps,
  type ClassShareRow,
  type DistributionLens,
} from "./patterns/project/ClassDistribution.js";
export {
  AssetMosaic,
  MOSAIC_TILES,
  type AssetLens,
  type AssetMosaicProps,
  type ClassFilter,
  type ClassFilterOption,
  type MosaicCaption,
  type MosaicTile,
} from "./patterns/project/AssetMosaic.js";
// The Overview's console: the same contract — view models in, callbacks out.
export { CONSOLE_COLUMNS, CONSOLE_SURFACE, ConsoleEmpty, ConsolePanel, Meter, type ConsolePanelProps } from "./patterns/project/ConsolePanel.js";
export { ProgressReadout, ProgressRing, type ProgressReadoutProps, type ProgressRingProps, type ProgressTone } from "./patterns/ProgressRing.js";
export { ProgressBar } from "./patterns/ProgressBar.js";
export { SEGMENT_FILL, SEGMENT_STROKE, labelSegments, type ProgressDetail, type ProgressSegment, type SegmentTone } from "./patterns/progressDetail.js";
export { ProgressHoverCard, type ProgressHoverCardProps } from "./patterns/ProgressHoverCard.js";
export { KPI_CARD_HEIGHT, KPI_GRID, KpiCards, type KpiAttention, type KpiCard, type KpiStep } from "./patterns/project/KpiCards.js";
export { BatchTable, PhaseBadge, useBatchTableView, type BatchRowView, type BatchTableProps, type BatchTableView } from "./patterns/project/BatchTable.js";
export { PHASE_LABEL, phaseState, type BatchPhase } from "./patterns/project/batchRowModel.js";
export { BatchSheet, type BatchDetails, type BatchSheetProps, type SheetJob } from "./patterns/project/BatchSheet.js";
export { CLASS_RAIL_ROWS, ClassRail, type ClassRailProps, type ClassRow } from "./patterns/project/ClassRail.js";

// The generated contract under the names every openapi-typescript consumer expects.
export type { components, operations, paths } from "./generated/api.js";

// The data contract a host satisfies. The reusable UI reaches the product through
// this and nothing else; how a request is actually made is the host's business.
export type {
  DataFailure,
  DataResult,
  PathsFor,
  VisionSetDataClient,
  VisionSetRequestIntent,
} from "./data/port.js";

// The data shell: one cache, VisionSet's cache policy, one answer to a refused
// credential. The client itself — and the credential it carries — is the host's.
export {
  useApiClient,
  VisionSetDataProvider,
  type VisionSetDataScope,
  type VisionSetDataProviderProps,
} from "./data/VisionSetDataProvider.js";
export { Async, type AsyncProps, type AsyncQuery } from "./data/Async.js";

// The media shell: a second host-injected runtime beside the data client, for
// browser video import. No runtime supplied → no video control, the same rule
// navigation's callbacks already follow.
export {
  useMediaRuntime,
  VisionSetMediaProvider,
  type VisionSetMediaProviderProps,
} from "./media/VisionSetMediaProvider.js";
export type { VisionSetMediaRuntime } from "./media/port.js";

// The browser inference shell: a third host-injected runtime, for answering a suggestion on
// this device. No runtime supplied → no local target, and every ask goes to the server.
export {
  useBrowserInferenceRuntime,
  VisionSetBrowserInferenceProvider,
  type VisionSetBrowserInferenceProviderProps,
} from "./inference/VisionSetBrowserInferenceProvider.js";
export type {
  ActiveSuggestionTarget,
  BrowserModelCatalog,
  BrowserModelCatalogEntry,
  BrowserModelCatalogState,
  BrowserModelAcquisition,
  BrowserSuggestionAssetSource,
  BrowserSuggestionTarget,
  VisionSetBrowserInferenceRuntime,
} from "./inference/browserPort.js";
export {
  useServerDetectionExecutor,
  useServerSuggestionExecutor,
  type DetectionExecutor,
  type DetectionRequest,
  type SuggestionExecutor,
  type SuggestionRequest,
} from "./inference/suggestionExecutor.js";
export { useRemoteConsent, type RemoteConsent, type RemotePayload } from "./inference/useRemoteConsent.js";
export { clearanceOf, type ClearedConnectionId, type SendingConnection } from "./data/remoteSend.js";
export {
  ApiError,
  MALFORMED_ERROR,
  NETWORK_ERROR,
  asApiError,
  unwrap,
  type ErrorBody,
} from "./data/errors.js";
// `unwrap` takes a check, so a consumer calling it needs the type and the checks for
// the operations it calls. The combinators themselves stay unexported: they are the
// generator's vocabulary, and a hand-written check would be a second spelling of the
// contract — exactly what `generated/checks.ts` exists to prevent.
export { type Check } from "./data/check.js";
export * as checks from "./generated/checks.js";
export { DEFAULT_POLL_MS, usePollingQuery, type PollingQueryOptions } from "./data/polling.js";

// Screens. Domain UI, so they live here and not in `@visionset/app`:
// a capability in the app is one the enterprise UI cannot reuse. A screen reaches
// data through `useApiClient` and navigation through a callback — a screen that
// imported a router would only work inside one particular router's tree — which is
// what makes it mountable by another host.
export { ProjectsScreen, type ProjectsScreenProps } from "./screens/ProjectsScreen.js";
export {
  ProjectScreen,
  type ProjectScreenProps,
  type ProjectTab,
} from "./screens/ProjectScreen.js";
export { resolveProjectTab } from "./screens/projectTab.js";
export {
  SchemaEditor,
  type SchemaDraft,
  type SchemaEditorProps,
} from "./screens/SchemaEditor.js";
export { AddImagesDialog, type AddImagesDialogProps } from "./screens/addImages/AddImagesDialog.js";
export { HomeScreen, type HomeScreenProps } from "./screens/HomeScreen";
export { SettingsScreen, type SettingsScreenProps } from "./screens/SettingsScreen.js";
export { type SettingsAccess } from "./screens/settings/AccessSection.js";
export {
  DEFAULT_SETTINGS_SECTION,
  isSettingsSection,
  SETTINGS_NAV_GROUPS,
  SETTINGS_SECTION_LABELS,
  SETTINGS_SECTIONS,
  type SettingsNavGroup,
  type SettingsScope,
  type SettingsSection,
} from "./screens/settingsSections.js";
export { ApproveDialog, BatchProgressBar } from "./screens/BatchLifecycle.js";
export { PromoteButton, type PromoteButtonProps } from "./screens/PromoteButton.js";
export { defaultCorrectionName, promotionSummary } from "./screens/batchWords.js";
export {
  CorrectionButton,
  CorrectionOf,
  type CorrectionButtonProps,
  type CorrectionScope,
} from "./screens/CorrectionBatch.js";
export {
  batchStateLabel,
  segmentCounts,
  segmentOf,
  relativeAge,
  type Segment,
} from "./screens/batchState.js";

// What the wire declares a resource can be asked to do — the client's only
// source of legality, and the replacement for the `canX(state)` helpers that
// hand-mirrored the kernel's tables and drifted. See `data/capabilities.ts`.
export {
  ASSET_ACTION,
  BATCH_ACTION,
  JOB_ACTION,
  declares,
  declaring,
  withheldBecause,
  type AssetAction,
  type BatchAction,
  type Capable,
  type JobAction,
} from "./data/capabilities.js";

// Which family of work a geometry belongs to — presentation only, total over the
// generated union by `satisfies`. The kernel takes no category concept.
export {
  GEOMETRY_CATEGORIES,
  GEOMETRY_CATEGORY,
  GEOMETRY_LABELS,
  GEOMETRY_PLURALS,
  formatGeometries,
  geometryLabel,
  groupGeometries,
  producesProse,
  type GeometryCategory,
  type GeometryGroup,
} from "./data/geometryCategory.js";
export {
  groupRefusals,
  refusalProse,
  REFUSAL_PROSE,
  type Refusal,
} from "./data/refusals.js";

// The net under everything, and the one class component in the product. React
// routes only render-time throws to a boundary, so the rejection handler beside
// it is not optional — see the module.
export { ErrorBoundary, type ErrorBoundaryProps } from "./patterns/ErrorBoundary.js";
export { installRejectionHandler } from "./patterns/rejections.js";
export { DatasetScreen, type DatasetScreenProps } from "./screens/DatasetScreen.js";
export { ModelsScreen } from "./screens/ModelsScreen.js";
export { saveBlob } from "./screens/download.js";
export { AssetThumbnail, type AssetThumbnailProps } from "./screens/AssetThumbnail.js";

// The Overview panel and the heuristic it shows, exported separately so
// the rule can be replaced without touching the screen that renders it.
export { OverviewPanel, type OverviewPanelProps } from "./screens/OverviewPanel.js";
export { IMAGES_PAGE_SIZE, ImagesScreen, type ImagesScreenProps } from "./screens/ImagesScreen.js";
export {
  imbalanceNote,
  IMBALANCE_MIN_CLASSES,
  IMBALANCE_SHARE,
  type ClassShare,
} from "./screens/imbalance.js";

// The annotation page's side panel. Driven entirely by the `AnnotatorStore`
// the page already holds — no second door to the document.
export { AnnotatorPanel, type AnnotatorPanelProps } from "./annotator/AnnotatorPanel.js";
export { keepCanvasFocus } from "./annotator/keepCanvasFocus.js";
export { ClassRegion, type ClassRegionProps } from "./annotator/ClassRegion.js";
export { classListHeight, MAX_CLASS_ROWS, MIN_CLASS_ROWS } from "./annotator/classRegionLayout.js";
export { ShortcutSheet, type ShortcutSheetProps } from "./annotator/ShortcutSheet.js";

// The one way out of a sub-view inside a project. Structural, never `navigate(-1)`.
export { BackLink, type BackLinkProps } from "./patterns/BackLink.js";
export { parentLabel } from "./patterns/parentLabel.js";

// Inside a project: the section toolbar, its strip form below `lg`, and the
// section header every section opens with. Data-only; the host spells the URLs.
export { ProjectNav, type ProjectNavProps } from "./patterns/ProjectNav.js";
export {
  DEFAULT_PROJECT_SECTION,
  isProjectSection,
  PROJECT_SECTION_LABELS,
  PROJECT_SECTIONS,
  withheldSections,
  type AnnotateTarget,
  type ProjectSection,
} from "./patterns/projectSections.js";
export {
  PROJECT_NAV_MIN_VIEWPORT_PX,
  ProjectShell,
  type ProjectNavData,
  type ProjectShellProps,
} from "./patterns/ProjectShell.js";
export { SectionHeader, type SectionHeaderProps } from "./patterns/SectionHeader.js";
export { ProjectEyebrow, type ProjectEyebrowProps } from "./patterns/ProjectEyebrow.js";
export { ProjectFrame, type ProjectFrameProps } from "./screens/ProjectFrame.js";
// What each section holds, for whichever navigation lists the sections (the bar's tabs, or a host's own).
export { PROJECT_COUNTED_SECTIONS, useProjectSectionCounts } from "./screens/sectionCounts.js";
export { PaddedContent } from "./patterns/PaddedContent.js";

// The floating tool palette. Reports the derived tool; never stores one.
export { ToolPalette, type ToolPaletteProps } from "./annotator/ToolPalette.js";
export { toolChoices } from "./annotator/toolChoices.js";
export { ZoomWidget, type ZoomWidgetProps } from "./annotator/ZoomWidget.js";
export { AddClassDialog, type AddClassDialogProps } from "./annotator/AddClassDialog.js";
export { runAddClass } from "./annotator/addClassRules.js";
export { ClassFields, type ClassFieldsProps } from "./patterns/ClassFields.js";
export { BODY_ROW, ColumnHeader, ListGrid, ListPage, PAGE_INSET, type ListColumn } from "./patterns/ListPage.js";
export { columnLines } from "./patterns/listColumns.js";
export { PageStatus, PageStatusOutlet, PageStatusProvider } from "./patterns/PageStatus.js";
export { SectionActions, SectionActionsOutlet, SectionActionsProvider } from "./patterns/SectionActions.js";

// The annotator's minimum viewport. Followed live, never sniffed.
export {
  ANNOTATOR_MIN_VIEWPORT_PX,
  atLeastQuery,
  useViewportAtLeast,
} from "./annotator/viewportFloor.js";

// The annotation page — where the headless engine meets the REST API.
export { AnnotationPage, type AnnotationPageProps } from "./annotator/AnnotationPage.js";
export { AssetImage, type AssetImageProps } from "./annotator/AssetImage.js";
export {
  assetParamFor,
  isEmptyPlan,
  mergePlans,
  jobKeys,
  planSave,
  planScanSave,
  useAssetAnnotations,
  useJob,
  useJobAssets,
  useJobProgress,
  usePinnedSchema,
  useSaveAnnotations,
  useSetAssetProgress,
  type AssetProgress,
  type SavePlan,
} from "./annotator/jobQueries.js";
export {
  DepthBufferError,
  decodeDepth,
  depthKeys,
  depthLossProse,
  useAssetDepth,
  useAssetDepthData,
  useAttachDepth,
  useClearDepth,
  type AssetDepth,
  type DepthAttachInput,
  type DepthAttachment,
  type DepthConvention,
  type DepthSamples,
} from "./data/depthQueries.js";
export { SuggestBar, type SuggestBarProps, type SuggestShapeChoice } from "./annotator/SuggestBar.js";
export {
  inferenceKeys,
  isLive,
  usableConnection,
  usableDetectConnection,
  DETECT_CAPABILITY,
  useConnections,
  useCreateConnection,
  useDeleteConnection,
  useDownloadSize,
  useDownloadWeights,
  isUsable,
  useSuggestRegion,
  useUpdateConnection,
  type Connection,
  type ConnectionInput,
  type ConnectionPage,
  type ConnectionSetupState,
  type ConnectionType,
  type DownloadSizeOut,
  type SuggestBlocker,
  type DetectBlocker,
  type DetectionOut,
  type SuggestInput,
  type SuggestionOut,
  type SuggestedRegion,
} from "./data/inferenceQueries.js";
export {
  modelsFor,
  offerAnswers,
  offersOf,
  tasksOf,
  type ModelQuestion,
  type Offer,
  type Offering,
} from "./data/modelOffers.js";
export {
  queryKeys,
  useActiveSchema,
  useCreateProject,
  useCreateSchemaVersion,
  useDeleteProject,
  useOfferedGeometries,
  useProject,
  useProjects,
  useProjectStats,
  useSchemaVersions,
  useUpdateProject,
  type AttributeBody,
  type GeometryType,
  type LabelClassBody,
  type OfferedGeometries,
  type Project,
  type ProjectChanges,
  type ProjectPage,
  type SchemaVersion,
  type SchemaVersionPage,
  ingestKeys,
  useBatches,
  useIngestJob,
  useRegisterSource,
  useResumeIngest,
  useSources,
  useStartIngest,
  type Batch,
  type BatchPage,
  type IngestFailure,
  type IngestJob,
  type Source,
  type SourcePage,
  GALLERY_PAGE_SIZE,
  batchKeys,
  useApproveBatch,
  useAssignJob,
  useBatch,
  useBatchAssets,
  useBatchJobs,
  useBatchTransition,
  type BatchAsset,
  type BatchAssetPage,
  type Job,
  type Partition,
  type ProgressCounts,
  useProjectReadiness,
  type ProjectReadiness,
  datasetKeys,
  useDatasetStats,
  useDownloadManifest,
  useExportRelease,
  useFormats,
  useProjectDataset,
  usePromoteBatch,
  usePublishRelease,
  useReleases,
  useVerifyRelease,
  type Dataset,
  type DatasetStats,
  type Format,
  type Release,
  type ReleaseVerification,
  type SplitRecipe,
} from "./screens/queries.js";
export { useExportTargets, type ExportTarget } from "./screens/queries.js";
export { ExportTargetSelect, type ExportTargetSelectProps } from "./patterns/ExportTargetSelect.js";
export {
  exportTargetMeta,
  EXPORT_TARGET_FAMILIES,
  exportTargetFamily,
  groupExportTargets,
  type ExportTargetFamily,
  type ExportTargetGroup,
} from "./patterns/exportTargets.js";
export { describeTargetDrops } from "./data/refusals.js";
export { AnnotationLayer, StaticAnnotationOverlay, type AnnotationLayerProps, type StaticAnnotationOverlayProps } from "./patterns/StaticAnnotationOverlay.js";
export { StateChip, StateGlyph, type GlyphKind, type State, type Tone } from "./patterns/StateChip.js";
export { DATASET_TABS, resolveDatasetTab, type DatasetTab } from "./screens/dataset/tabs.js";
export {
  DeleteRecipeDialog,
  DiscardRecipeDialog,
  RecipeDialog,
  type OpenRecipe,
  type RecipeDialogProps,
  type RecipeEditorHandle,
} from "./screens/dataset/recipe/RecipeDialog.js";
export {
  applyTargetHints,
  canonicalSpec,
  describeRecipeSpec,
  draftFromSpec,
  draftToSpec,
  EMPTY_DRAFT,
  sameSpec,
  touch,
  type AugmentOp,
  type RecipeDraft,
  type RecipeSpec,
  type ResizeChoice,
  type SpecOutcome,
  type SpecProblem,
} from "./screens/recipeDraft.js";
export {
  recipeKeys,
  useCreatePreprocessingRecipe,
  useDeletePreprocessingRecipe,
  useAugmentationOperations,
  usePreprocessingPreview,
  usePreprocessingRecipes,
  useRecipeAssessment,
  useReleaseAssignment,
  useUpdatePreprocessingRecipe,
  type AugmentOperation,
  type AugmentParameter,
  type RecipeAssessment,
  type StepCompatibility,
  type PreprocessingPreview,
  type PreprocessingRecipe,
  type PreprocessingRecipePage,
  type PreviewAnnotation,
  type SplitAssignment,
} from "./screens/queries.js";
export { targetCarries, targetSubtitle, trainerResizesLine } from "./patterns/recipeTarget.js";
export { StepMarker, type StepMarkerProps, type StepState } from "./patterns/StepMarker.js";

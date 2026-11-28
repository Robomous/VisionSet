/**
 * The workspace's Settings page: a header, the section navigation, and the open
 * section's groups as cards.
 *
 * Like the project screen, the open section is the host's: `ui-core` imports no
 * router, so the host spells each section's URL through `hrefFor` and turns a
 * click into a route change through `onSectionChange`. Each group names the
 * scope it belongs to, so a workspace fact is never mistaken for a preference
 * kept in this browser.
 *
 * The theme is the host's as well: a screen never sets `.dark`, so the
 * Appearance group shows the choice it is given and reports a new one through
 * `onThemeChange`. The browser resets clear only their own preferences.
 *
 * Integrations and Server are read-only facts from `GET /settings`, which
 * carries booleans and enumerations, never a secret: nothing here accepts a
 * value, and the page says where each one is set instead.
 */

import {
  Alert,
  AlertDescription,
  AlertTitle,
  Badge,
  Button,
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
  cn,
  RadioGroup,
  RadioGroupItem,
} from "@robomous/ui-core";
import { ArrowUpRight, Check, Lock, Monitor, Moon, Sun, TriangleAlert, type LucideIcon } from "lucide-react";
import { useState, type JSX, type MouseEvent, type ReactNode } from "react";

import { Async } from "../data/Async";
import { useConnections } from "../data/inferenceQueries";
import { resetDismissedTips, resetPanelWidths } from "../data/prefs";
import { formatCount } from "../lib/format";
import { THEME_PREFERENCES, type ThemePreference } from "../lib/theme";
import { DescriptionList, DescriptionRow } from "../patterns/DataDisplay";
import { SectionHeader } from "../patterns/SectionHeader";
import {
  useHealth,
  useWorkspaceSettings,
  type ExecutorVariable,
  type TrackingStatus,
} from "./settingsQueries";
import { SETTINGS_NAV_GROUPS, type SettingsSection } from "./settingsSections";

/** The tracking guide, in the repository, since the documentation site has no fixed address yet. */
export const TRACKING_DOCS_URL = "https://github.com/Robomous/VisionSet/blob/main/docs/content/tracking.md";

export interface SettingsScreenProps {
  readonly section: SettingsSection;
  /** The URL of a section, spelled by the host. Absent renders the items as buttons. */
  readonly hrefFor?: (section: SettingsSection) => string;
  readonly onSectionChange: (section: SettingsSection) => void;
  /** The viewer's theme choice, as the host keeps it. */
  readonly theme: ThemePreference;
  readonly onThemeChange: (theme: ThemePreference) => void;
  /** The Models page's URL, spelled by the host. Absent renders the link as a button. */
  readonly modelsHref?: string;
  readonly onOpenModels: () => void;
}

const SECTION_LABEL: Record<SettingsSection, string> = {
  appearance: "Appearance",
  browser: "This browser",
  integrations: "Integrations",
  server: "Server",
  about: "About",
};

const WORKSPACE = "Workspace";

const THIS_BROWSER = "This browser";

const THEME_LABEL: Record<ThemePreference, string> = {
  system: "System",
  light: "Light",
  dark: "Dark",
};

const THEME_ICON: Record<ThemePreference, LucideIcon> = {
  system: Monitor,
  light: Sun,
  dark: Moon,
};

const NAV_ITEM = cn(
  "rounded-md px-2.5 py-1.5 text-left text-sm whitespace-nowrap text-muted-foreground outline-none",
  "hover:bg-muted hover:text-foreground",
  "focus-visible:ring-3 focus-visible:ring-ring/50",
  "aria-[current=page]:bg-muted aria-[current=page]:font-medium aria-[current=page]:text-foreground",
);

export function SettingsScreen({
  section,
  hrefFor,
  onSectionChange,
  theme,
  onThemeChange,
  modelsHref,
  onOpenModels,
}: SettingsScreenProps): JSX.Element {
  return (
    <div data-testid="settings-screen" className="flex flex-col gap-6">
      <SectionHeader title="Settings" description="Options and facts for this workspace." />
      <div className="flex flex-col gap-6 md:flex-row md:gap-10">
        <nav
          aria-label="Settings sections"
          data-testid="settings-nav"
          className="flex shrink-0 flex-col gap-3 md:w-44 md:gap-4"
        >
          {SETTINGS_NAV_GROUPS.map((group) => (
            <div
              key={group.sections[0]}
              role={group.label === null ? undefined : "group"}
              aria-label={group.label ?? undefined}
              className="flex flex-row flex-wrap gap-0.5 md:flex-col md:flex-nowrap"
            >
              {group.label !== null && (
                <span
                  aria-hidden="true"
                  className="basis-full px-2.5 pb-1 text-xs font-medium tracking-wide text-muted-foreground uppercase md:basis-auto"
                >
                  {group.label}
                </span>
              )}
              {group.sections.map((one) => {
                const shared = {
                  "data-testid": `settings-nav-${one}`,
                  "aria-current": one === section ? ("page" as const) : undefined,
                  className: NAV_ITEM,
                };
                return hrefFor === undefined ? (
                  <button key={one} type="button" {...shared} onClick={() => onSectionChange(one)}>
                    {SECTION_LABEL[one]}
                  </button>
                ) : (
                  <a key={one} {...shared} href={hrefFor(one)} onClick={(event) => routed(event, () => onSectionChange(one))}>
                    {SECTION_LABEL[one]}
                  </a>
                );
              })}
            </div>
          ))}
        </nav>
        <div className="flex max-w-2xl min-w-0 flex-1 flex-col gap-5" data-testid={`settings-section-${section}`}>
          {section === "appearance" && <Appearance theme={theme} onThemeChange={onThemeChange} />}
          {section === "browser" && <ThisBrowser />}
          {section === "integrations" && <Integrations modelsHref={modelsHref} onOpenModels={onOpenModels} />}
          {section === "server" && <Server />}
          {section === "about" && <About />}
        </div>
      </div>
    </div>
  );
}

function Appearance({
  theme,
  onThemeChange,
}: {
  readonly theme: ThemePreference;
  readonly onThemeChange: (theme: ThemePreference) => void;
}): JSX.Element {
  return (
    <SettingsGroup
      id="settings-theme"
      title="Theme"
      description="Choose how VisionSet looks. System follows your operating system."
      scope={THIS_BROWSER}
    >
      <RadioGroup
        value={theme}
        onValueChange={(next) => onThemeChange(next as ThemePreference)}
        aria-label="Theme"
        className="grid-cols-1 sm:grid-cols-3"
      >
        {THEME_PREFERENCES.map((option) => {
          const Icon = THEME_ICON[option];
          return (
            <label
              key={option}
              data-testid={`settings-theme-${option}`}
              className={cn(
                "flex cursor-pointer flex-col gap-2.5 rounded-lg border border-border p-2.5 hover:bg-muted/50",
                "has-data-checked:border-primary has-data-checked:ring-1 has-data-checked:ring-primary",
              )}
            >
              <ThemePreview theme={option} />
              <span className="flex items-center gap-2 text-sm font-medium">
                <RadioGroupItem value={option} />
                <Icon aria-hidden="true" strokeWidth={1.5} className="size-4 text-muted-foreground" />
                {THEME_LABEL[option]}
              </span>
            </label>
          );
        })}
      </RadioGroup>
      <p className="mt-3.5 text-xs text-muted-foreground">
        Stored in this browser only. It never reaches the server, and other people on the workspace keep their own
        choice.
      </p>
    </SettingsGroup>
  );
}

function ThemePreview({ theme }: { readonly theme: ThemePreference }): JSX.Element {
  return (
    <span aria-hidden="true" className="relative block h-19 overflow-hidden rounded-md">
      {theme === "system" ? (
        <>
          <PreviewSkeleton look="light" />
          <PreviewSkeleton look="dark" className="vs-theme-preview-half" />
        </>
      ) : (
        <PreviewSkeleton look={theme} />
      )}
    </span>
  );
}

function PreviewSkeleton({ look, className }: { readonly look: "light" | "dark"; readonly className?: string }): JSX.Element {
  return (
    <span data-look={look} className={cn("vs-theme-preview absolute inset-0 flex", className)}>
      <span className="vs-theme-preview-side w-1/4" />
      <span className="flex flex-1 flex-col gap-1.5 p-2">
        <span className="vs-theme-preview-line h-1.5 w-3/5 rounded-full" />
        <span className="vs-theme-preview-line h-1.5 w-5/6 rounded-full" />
        <span className="vs-theme-preview-line h-1.5 w-2/5 rounded-full" />
      </span>
    </span>
  );
}

function ThisBrowser(): JSX.Element {
  return (
    <SettingsGroup
      id="settings-browser"
      title="This browser"
      description="Reset what this browser remembers. Nothing on the server changes."
      scope={THIS_BROWSER}
    >
      <div className="flex flex-col divide-y divide-border">
        <ResetRow
          id="settings-reset-layout"
          title="Reset layout"
          description="Panel widths return to their defaults."
          action="Reset layout"
          reset={resetPanelWidths}
          done="Panel widths are back to their defaults."
          nothing="Nothing to reset: every panel is already at its default width."
        />
        <ResetRow
          id="settings-reset-tips"
          title="Show dismissed tips again"
          description="Bring back auto-label offers and hints you closed."
          action="Show again"
          reset={resetDismissedTips}
          done="Dismissed tips will show again."
          nothing="Nothing to bring back: no tip has been dismissed in this browser."
        />
      </div>
    </SettingsGroup>
  );
}

function ResetRow({
  id,
  title,
  description,
  action,
  reset,
  done,
  nothing,
}: {
  readonly id: string;
  readonly title: string;
  readonly description: string;
  readonly action: string;
  /** Clears the preferences and answers how many there were. */
  readonly reset: () => number;
  readonly done: string;
  readonly nothing: string;
}): JSX.Element {
  const [cleared, setCleared] = useState<number | null>(null);
  const descriptionId = `${id}-description`;
  return (
    <div data-testid={id} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 py-3.5 first:pt-0 last:pb-0">
      <div className="flex min-w-0 flex-col gap-0.5">
        <span className="text-sm font-medium">{title}</span>
        <span id={descriptionId} className="text-xs text-muted-foreground">
          {description}
        </span>
        <p role="status" data-testid={`${id}-status`} className="text-xs text-muted-foreground">
          {cleared === null ? null : cleared > 0 ? (
            <span className="inline-flex items-center gap-1 text-foreground">
              <Check aria-hidden="true" strokeWidth={1.5} className="size-3.5 text-success" />
              {done}
            </span>
          ) : (
            nothing
          )}
        </p>
      </div>
      <Button
        variant="outline"
        size="sm"
        data-testid={`${id}-button`}
        aria-describedby={descriptionId}
        onClick={() => setCleared(reset())}
      >
        {action}
      </Button>
    </div>
  );
}

const AUTH_LABEL: Record<NonNullable<TrackingStatus["auth"]>, string> = {
  none: "None",
  basic: "Username and password",
  token: "Token",
  client_certificate: "Client certificate",
};

function Integrations({
  modelsHref,
  onOpenModels,
}: {
  readonly modelsHref: string | undefined;
  readonly onOpenModels: () => void;
}): JSX.Element {
  const settings = useWorkspaceSettings();
  const tracking = settings.data?.tracking;
  return (
    <>
      <SettingsGroup
        id="settings-tracking"
        title="MLflow tracking"
        description="Where training runs and exports are logged. Configured by the server's environment."
        scope={WORKSPACE}
        status={tracking === undefined ? undefined : <TrackingBadge enabled={tracking.enabled} />}
        footer={
          <>
            <Lock aria-hidden="true" strokeWidth={1.5} className="mt-px size-3.5 shrink-0" />
            <span>
              Read-only. Values come from environment variables on the machine running VisionSet, read when the server
              starts, so a change takes a restart. A secret is never shown or accepted here.{" "}
              <a
                href={TRACKING_DOCS_URL}
                target="_blank"
                rel="noreferrer"
                data-testid="settings-tracking-docs"
                className="font-medium text-foreground underline-offset-4 hover:underline focus-visible:underline"
              >
                How to set up tracking
              </a>
            </span>
          </>
        }
      >
        <Async query={settings} loadingRows={3}>
          {(answer) => <TrackingFacts tracking={answer.tracking} />}
        </Async>
      </SettingsGroup>
      <ModelsLink modelsHref={modelsHref} onOpenModels={onOpenModels} />
    </>
  );
}

function TrackingBadge({ enabled }: { readonly enabled: boolean }): JSX.Element {
  return (
    <Badge variant={enabled ? "success" : "outline"} data-testid="settings-tracking-state">
      {enabled ? "Enabled" : "Off"}
    </Badge>
  );
}

function TrackingFacts({ tracking }: { readonly tracking: TrackingStatus }): JSX.Element {
  return (
    <div className="flex flex-col gap-4">
      {tracking.problem !== null && (
        <Alert variant="warning" data-testid="settings-tracking-problem">
          <TriangleAlert aria-hidden="true" strokeWidth={1.5} />
          <AlertTitle>A run would be refused</AlertTitle>
          <AlertDescription>{tracking.problem}</AlertDescription>
        </Alert>
      )}
      {!tracking.enabled && (
        <p className="text-sm text-muted-foreground" data-testid="settings-tracking-off">
          Runs and exports are not logged. Tracking turns on with <Code>VISIONSET_MLFLOW_ENABLED</Code>.
        </p>
      )}
      <DescriptionList title="Configuration" data-testid="settings-tracking-facts">
        {tracking.enabled && (
          <>
            <DescriptionRow term="Tracking server" data-testid="settings-tracking-server">
              {tracking.server === null ? "Not set" : <Code>{serverAddress(tracking.server)}</Code>}
            </DescriptionRow>
            <DescriptionRow term="Experiment" data-testid="settings-tracking-experiment">
              {tracking.experiment === null ? "Not set" : <Code>{tracking.experiment}</Code>}
            </DescriptionRow>
            <DescriptionRow term="Authentication" data-testid="settings-tracking-auth">
              {tracking.auth === null || tracking.auth === "none"
                ? "None"
                : `${AUTH_LABEL[tracking.auth]}, configured`}
            </DescriptionRow>
            <DescriptionRow term="Certificates" data-testid="settings-tracking-certificates">
              <span className="flex flex-col">
                <span>CA bundle {tracking.ca_bundle_configured ? "configured" : "not configured"}</span>
                <span>Client certificate {tracking.client_certificate_configured ? "configured" : "not configured"}</span>
              </span>
            </DescriptionRow>
          </>
        )}
        <DescriptionRow term="MLflow client" data-testid="settings-tracking-client">
          {tracking.client_installed ? "Installed" : "Not installed"}
        </DescriptionRow>
      </DescriptionList>
    </div>
  );
}

/** Scheme, host and port: all the wire carries, which is all a person needs to recognize the server. */
function serverAddress(server: NonNullable<TrackingStatus["server"]>): string {
  if (server.host === null) return `${server.scheme} (local store)`;
  const host = server.host.includes(":") ? `[${server.host}]` : server.host;
  return `${server.scheme}://${host}${server.port === null ? "" : `:${server.port}`}`;
}

function ModelsLink({
  modelsHref,
  onOpenModels,
}: {
  readonly modelsHref: string | undefined;
  readonly onOpenModels: () => void;
}): JSX.Element {
  const connections = useConnections();
  const page = connections.data;
  const notReady = page?.items.filter((one) => one.setup_state !== "ready").length ?? 0;
  const label = (
    <>
      Open Models
      <ArrowUpRight aria-hidden="true" strokeWidth={1.5} />
    </>
  );
  return (
    <SettingsGroup
      id="settings-models"
      title="Models and connections"
      description="Each connection stores the name of an environment variable, never the key itself."
      scope={WORKSPACE}
    >
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="text-sm font-medium" data-testid="settings-models-count">
            {page === undefined
              ? "Model connections"
              : `${formatCount(page.total)} ${page.total === 1 ? "connection" : "connections"}${
                  notReady > 0 ? ` · ${formatCount(notReady)} ${notReady === 1 ? "needs" : "need"} setup` : ""
                }`}
          </span>
          <span className="text-xs text-muted-foreground">Add, edit or remove them on the Models page.</span>
        </div>
        {modelsHref === undefined ? (
          <Button variant="outline" size="sm" data-testid="settings-open-models" onClick={onOpenModels}>
            {label}
          </Button>
        ) : (
          <Button variant="outline" size="sm" data-testid="settings-open-models" asChild>
            <a href={modelsHref} onClick={(event) => routed(event, onOpenModels)}>
              {label}
            </a>
          </Button>
        )}
      </div>
    </SettingsGroup>
  );
}

/** What each executor variable tunes, in a person's words; an unknown one is shown by its name alone. */
const EXECUTOR_LABEL: Readonly<Record<string, string>> = {
  VISIONSET_JOB_WORKERS: "Workers",
  VISIONSET_JOB_POLL_INTERVAL_S: "Idle poll",
  VISIONSET_JOB_PROGRESS_MIN_INTERVAL_S: "Progress writes",
};

function Server(): JSX.Element {
  const settings = useWorkspaceSettings();
  return (
    <SettingsGroup
      id="settings-executor"
      title="Job executor"
      description="How this server runs imports, exports, downloads and other jobs in the background."
      scope={WORKSPACE}
      footer={
        <>
          <Lock aria-hidden="true" strokeWidth={1.5} className="mt-px size-3.5 shrink-0" />
          <span>
            Read-only. Set these where the server starts; a change takes a restart. One worker is the default because
            the workspace store has a single writer.
          </span>
        </>
      }
    >
      <Async query={settings} loadingRows={3}>
        {({ executor }) => (
          <div className="flex flex-col gap-4">
            {executor.problem !== null && (
              <Alert variant="warning" data-testid="settings-executor-problem">
                <TriangleAlert aria-hidden="true" strokeWidth={1.5} />
                <AlertTitle>A value is refused</AlertTitle>
                <AlertDescription>{executor.problem}</AlertDescription>
              </Alert>
            )}
            <DescriptionList title="Variables" data-testid="settings-executor-variables">
              {executor.variables.map((variable) => (
                <DescriptionRow
                  key={variable.name}
                  term={EXECUTOR_LABEL[variable.name] ?? variable.name}
                  data-testid={`settings-executor-${variable.name}`}
                >
                  <ExecutorValue variable={variable} />
                </DescriptionRow>
              ))}
            </DescriptionList>
          </div>
        )}
      </Async>
    </SettingsGroup>
  );
}

function ExecutorValue({ variable }: { readonly variable: ExecutorVariable }): JSX.Element {
  const unit = variable.name.endsWith("_S") ? " s" : "";
  const isDefault = variable.value === variable.default;
  return (
    <span className="flex flex-col gap-0.5">
      <span>
        {variable.value === null ? "Not read" : `${variable.value}${unit}`}
        <span className="text-muted-foreground">
          {isDefault ? " · default" : ` · default ${variable.default}${unit}`}
        </span>
      </span>
      <Code className="text-muted-foreground">{variable.name}</Code>
    </span>
  );
}

function Code({ children, className }: { readonly children: ReactNode; readonly className?: string }): JSX.Element {
  return <code className={cn("font-mono text-[11px] break-all", className)}>{children}</code>;
}

function About(): JSX.Element {
  const health = useHealth();
  return (
    <SettingsGroup
      id="settings-about"
      title="About"
      description="The VisionSet server this browser is connected to."
      scope={WORKSPACE}
    >
      <Async query={health} loadingRows={1}>
        {(answer) => (
          <DescriptionList title="Server">
            <DescriptionRow term="Version" data-testid="settings-version">
              {answer["version"] ?? "Not reported"}
            </DescriptionRow>
          </DescriptionList>
        )}
      </Async>
    </SettingsGroup>
  );
}

function SettingsGroup({
  id,
  title,
  description,
  scope,
  status,
  footer,
  children,
}: {
  readonly id: string;
  readonly title: string;
  readonly description: string;
  readonly scope: string;
  /** A state drawn beside the scope, such as whether an integration is on. */
  readonly status?: ReactNode;
  readonly footer?: ReactNode;
  readonly children: ReactNode;
}): JSX.Element {
  const headingId = `${id}-title`;
  return (
    <Card data-testid={id} role="region" aria-labelledby={headingId}>
      <CardHeader className="border-b">
        <CardTitle id={headingId} role="heading" aria-level={2} className="text-sm font-semibold">
          {title}
        </CardTitle>
        <CardDescription>{description}</CardDescription>
        <CardAction className="flex items-center gap-1.5">
          {status}
          <Badge variant="quiet">{scope}</Badge>
        </CardAction>
      </CardHeader>
      <CardContent>{children}</CardContent>
      {footer !== undefined && (
        <CardFooter className="items-start gap-2.5 border-t text-xs text-muted-foreground">{footer}</CardFooter>
      )}
    </Card>
  );
}

function routed(event: MouseEvent<HTMLAnchorElement>, onNavigate: () => void): void {
  if (event.defaultPrevented || event.button !== 0) return;
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  onNavigate();
}

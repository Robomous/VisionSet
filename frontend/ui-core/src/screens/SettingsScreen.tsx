/**
 * The workspace's Settings: one page, read top to bottom, with its index in a
 * column at the left (DESIGN.md, *Settings*).
 *
 * The page speaks the sheet language of Models, Projects and the Dataset: the
 * 48px header band, then one 48px band per section with its fields — the icon
 * that names a field, its label on one column, the value, and the field's
 * action at the row's end. No cards. The sections are grouped by scope —
 * *This browser*, kept here only; *Workspace*, read-only — and what a scope
 * means is said once, behind the info button beside its name in the index.
 *
 * Every section has an address (`/settings/<section>`), as before; it is now a
 * place on the page rather than a page of its own. `ui-core` imports no
 * router, so the host spells each address (`hrefFor`) and hears the section
 * being read (`onSectionChange`, which it writes with `replace`) — the index
 * follows the scroll, a press scrolls there, and an address opens the page on
 * its section (`useReadingSection`).
 *
 * The theme is the host's: a screen never sets `.dark`, so Appearance shows
 * the choice it is given and reports a new one through `onThemeChange`. The
 * resets clear only their own preferences. Integrations and Server are
 * read-only facts from `GET /settings`, which carries booleans and
 * enumerations, never a secret: nothing here accepts a value, and each fact
 * names the variable that sets it.
 */

import { Alert, AlertDescription, AlertTitle, Button, cn, ToggleGroup, ToggleGroupItem } from "@robomous/ui-core";
import {
  Activity,
  ArrowUpRight,
  Check,
  Cog,
  FlaskConical,
  Gauge,
  Info,
  KeyRound,
  Lightbulb,
  Monitor,
  Moon,
  Package,
  Palette,
  PanelsTopLeft,
  Plug,
  Server as ServerIcon,
  Settings,
  ShieldCheck,
  Sun,
  Tag,
  Timer,
  TriangleAlert,
  Users,
  type LucideIcon,
} from "lucide-react";
import { useState, type JSX, type MouseEvent } from "react";

import { Async } from "../data/Async";
import { useConnections } from "../data/inferenceQueries";
import { resetDismissedTips, resetPanelWidths } from "../data/prefs";
import { formatCount } from "../lib/format";
import { THEME_PREFERENCES, type ThemePreference } from "../lib/theme";
import { PAGE_INSET } from "../patterns/ListPage";
import { InfoTip } from "../patterns/InfoTip";
import { Code, CopyName, FieldRow, ROW_PRESS, SectionBand, SectionBody, StateChip } from "./settings/SettingsSheet";
import { useReadingSection } from "./settings/useReadingSection";
import { useHealth, useWorkspaceSettings, type ExecutorVariable, type TrackingStatus } from "./settingsQueries";
import { SETTINGS_NAV_GROUPS, SETTINGS_SECTIONS, type SettingsScope, type SettingsSection } from "./settingsSections";

/** The tracking guide, in the repository, since the documentation site has no fixed address yet. */
export const TRACKING_DOCS_URL = "https://github.com/Robomous/VisionSet/blob/main/docs/content/tracking.md";

export interface SettingsScreenProps {
  /** The section the address names: the page opens there. */
  readonly section: SettingsSection;
  /** The URL of a section, spelled by the host. Absent renders the index as buttons. */
  readonly hrefFor?: (section: SettingsSection) => string;
  /** The section being read, as the person scrolls or presses the index. */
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
  browser: "Layout and tips",
  integrations: "Integrations",
  server: "Server",
  about: "About",
};

const SECTION_ICON: Record<SettingsSection, LucideIcon> = {
  appearance: Palette,
  browser: PanelsTopLeft,
  integrations: Plug,
  server: Cog,
  about: Info,
};

/** What each scope means, said once, behind the info button beside its name in the index. */
const SCOPE_INFO: Record<SettingsScope, { readonly title: string; readonly body: string }> = {
  browser: { title: "Kept in this browser only", body: "Nothing here reaches the server, and other people keep their own." },
  workspace: { title: "Read-only", body: "Set where the server starts; a change takes a restart. A secret is never shown here." },
};

export function SettingsScreen({ section, hrefFor, onSectionChange, theme, onThemeChange, modelsHref, onOpenModels }: SettingsScreenProps): JSX.Element {
  const read = useReadingSection(SETTINGS_SECTIONS, section, onSectionChange);
  return (
    <div data-testid="settings-screen" className="flex min-h-full min-w-0 flex-1 flex-col">
      <header className={cn("flex h-12 shrink-0 items-center gap-2.5 border-b", PAGE_INSET)}>
        <Settings aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" strokeWidth={1.75} />
        <h1 className="text-sm font-semibold tracking-tight">Settings</h1>
      </header>
      <div className="flex flex-1">
        <aside className="hidden w-60 shrink-0 border-r md:block">
          <nav aria-label="Settings sections" data-testid="settings-nav" className="sticky top-(--page-inset-top,0px) flex flex-col py-2">
            {SETTINGS_NAV_GROUPS.map((group) => (
              <div key={group.scope} role="group" aria-label={group.label} className="flex flex-col pb-2">
                <div className="flex items-center gap-0.5 pt-1 pr-4 pl-6">
                  <span aria-hidden="true" className="text-xs font-medium text-muted-foreground">
                    {group.label}
                  </span>
                  <InfoTip
                    label={`About ${group.label}`}
                    title={SCOPE_INFO[group.scope].title}
                    describe
                    testId={`settings-scope-info-${group.scope}`}
                    contentTestId={`settings-scope-card-${group.scope}`}
                    descriptionTestId={`settings-scope-description-${group.scope}`}
                  >
                    {SCOPE_INFO[group.scope].body}
                  </InfoTip>
                </div>
                {group.sections.map((one) => (
                  <IndexItem
                    key={one}
                    section={one}
                    current={read.reading === one}
                    href={hrefFor?.(one)}
                    onGo={() => read.go(one)}
                  />
                ))}
              </div>
            ))}
          </nav>
        </aside>
        <div className="min-w-0 flex-1 pb-16">
          {SETTINGS_NAV_GROUPS.map((group) => (
            <div key={group.scope} role="group" aria-label={group.label}>
              {group.sections.map((one) => (
                <section
                  key={one}
                  ref={read.register(one)}
                  data-testid={`settings-section-${one}`}
                  aria-labelledby={`settings-${one}-title`}
                  className="scroll-mt-(--page-inset-top,0px) border-b"
                >
                  <SectionBand icon={SECTION_ICON[one]} title={SECTION_LABEL[one]} id={`settings-${one}-title`} />
                  <SectionBody>
                    {one === "appearance" && <Appearance theme={theme} onThemeChange={onThemeChange} />}
                    {one === "browser" && <ThisBrowser />}
                    {one === "integrations" && <Integrations modelsHref={modelsHref} onOpenModels={onOpenModels} />}
                    {one === "server" && <Server />}
                    {one === "about" && <About />}
                  </SectionBody>
                </section>
              ))}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

/** One entry of the index: the section's address, and the place being read marked with the open release's ink edge. */
function IndexItem({
  section,
  current,
  href,
  onGo,
}: {
  readonly section: SettingsSection;
  readonly current: boolean;
  readonly href: string | undefined;
  readonly onGo: () => void;
}): JSX.Element {
  const Icon = SECTION_ICON[section];
  const shared = {
    "data-testid": `settings-nav-${section}`,
    "aria-current": current ? ("location" as const) : undefined,
    // No transition on the fill: the pointer sweeps this list.
    className: cn(
      "relative flex h-9 items-center gap-2.5 px-6 text-left text-sm outline-none",
      "hover:bg-muted/50 focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:ring-inset",
      current ? "bg-muted/60 font-medium text-foreground" : "text-muted-foreground hover:text-foreground",
    ),
  };
  const body = (
    <>
      {current && <span aria-hidden="true" className="absolute inset-y-0 left-0 w-0.5 bg-foreground" />}
      <Icon aria-hidden="true" className="size-4 shrink-0" strokeWidth={1.75} />
      {SECTION_LABEL[section]}
    </>
  );
  return href === undefined ? (
    <button type="button" {...shared} onClick={onGo}>
      {body}
    </button>
  ) : (
    <a {...shared} href={href} onClick={(event) => routed(event, onGo)}>
      {body}
    </a>
  );
}

const THEME_LABEL: Record<ThemePreference, string> = { system: "System", light: "Light", dark: "Dark" };
const THEME_ICON: Record<ThemePreference, LucideIcon> = { system: Monitor, light: Sun, dark: Moon };

function Appearance({ theme, onThemeChange }: { readonly theme: ThemePreference; readonly onThemeChange: (theme: ThemePreference) => void }): JSX.Element {
  return (
    <FieldRow icon={Palette} label="Theme" hint={theme === "system" ? "Follows your operating system." : undefined} testId="settings-theme">
      <ToggleGroup
        type="single"
        variant="outline"
        size="sm"
        aria-label="Theme"
        value={theme}
        // A press on the chosen one would empty a single group; the choice stays.
        onValueChange={(next) => next !== "" && onThemeChange(next as ThemePreference)}
      >
        {THEME_PREFERENCES.map((option) => {
          const Icon = THEME_ICON[option];
          return (
            <ToggleGroupItem key={option} value={option} data-testid={`settings-theme-${option}`} className="gap-1.5 px-2.5">
              <Icon aria-hidden="true" strokeWidth={1.5} className="size-3.5" />
              {THEME_LABEL[option]}
            </ToggleGroupItem>
          );
        })}
      </ToggleGroup>
    </FieldRow>
  );
}

function ThisBrowser(): JSX.Element {
  return (
    <>
      <ResetRow
        id="settings-reset-layout"
        icon={PanelsTopLeft}
        label="Layout"
        description="Panel widths return to their defaults."
        action="Reset layout"
        reset={resetPanelWidths}
        done="Panel widths are back to their defaults."
        nothing="Nothing to reset: every panel is already at its default width."
      />
      <ResetRow
        id="settings-reset-tips"
        icon={Lightbulb}
        label="Dismissed tips"
        description="Bring back auto-label offers and hints you closed."
        action="Show again"
        reset={resetDismissedTips}
        done="Dismissed tips will show again."
        nothing="Nothing to bring back: no tip has been dismissed in this browser."
      />
    </>
  );
}

function ResetRow({
  id,
  icon,
  label,
  description,
  action,
  reset,
  done,
  nothing,
}: {
  readonly id: string;
  readonly icon: LucideIcon;
  readonly label: string;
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
    <FieldRow
      icon={icon}
      label={label}
      testId={id}
      action={
        <Button variant="outline" size="sm" className={ROW_PRESS} data-testid={`${id}-button`} aria-describedby={descriptionId} onClick={() => setCleared(reset())}>
          {action}
        </Button>
      }
    >
      <span className="flex min-w-0 flex-col gap-0.5">
        <span id={descriptionId} className="text-muted-foreground">
          {description}
        </span>
        {/* Always in the tree, so what a press answers is announced. */}
        <span role="status" data-testid={`${id}-status`} className="text-xs text-muted-foreground empty:hidden">
          {cleared === null ? null : cleared > 0 ? (
            <span className="inline-flex items-center gap-1 text-foreground">
              <Check aria-hidden="true" strokeWidth={1.5} className="size-3.5 text-success" />
              {done}
            </span>
          ) : (
            nothing
          )}
        </span>
      </span>
    </FieldRow>
  );
}

const AUTH_LABEL: Record<NonNullable<TrackingStatus["auth"]>, string> = {
  none: "None",
  basic: "Username and password",
  token: "Token",
  client_certificate: "Client certificate",
};

const TRACKING_VARIABLE = "VISIONSET_MLFLOW_ENABLED";

function Integrations({ modelsHref, onOpenModels }: { readonly modelsHref: string | undefined; readonly onOpenModels: () => void }): JSX.Element {
  const settings = useWorkspaceSettings();
  return (
    <>
      <div data-testid="settings-tracking" className="flex flex-col">
        <Async query={settings} loadingRows={2}>
          {(answer) => <TrackingFacts tracking={answer.tracking} />}
        </Async>
      </div>
      <ModelsRow modelsHref={modelsHref} onOpenModels={onOpenModels} />
    </>
  );
}

function TrackingFacts({ tracking }: { readonly tracking: TrackingStatus }): JSX.Element {
  return (
    <>
      {tracking.problem !== null && (
        <Alert variant="warning" data-testid="settings-tracking-problem" className="my-2">
          <TriangleAlert aria-hidden="true" strokeWidth={1.5} />
          <AlertTitle>A run would be refused</AlertTitle>
          <AlertDescription>{tracking.problem}</AlertDescription>
        </Alert>
      )}
      <FieldRow
        icon={Activity}
        label="MLflow tracking"
        testId="settings-tracking-row"
        hint={
          tracking.enabled ? undefined : (
            <span data-testid="settings-tracking-off">
              Runs and exports are not logged. Tracking turns on with <Code>{TRACKING_VARIABLE}</Code>.
            </span>
          )
        }
        action={
          <Button variant="ghost" size="sm" className={ROW_PRESS} asChild>
            <a href={TRACKING_DOCS_URL} target="_blank" rel="noreferrer" data-testid="settings-tracking-docs">
              Setup guide
              <ArrowUpRight aria-hidden="true" strokeWidth={1.5} />
            </a>
          </Button>
        }
      >
        <StateChip on={tracking.enabled} testId="settings-tracking-state" />
      </FieldRow>
      {tracking.enabled && (
        <>
          <FieldRow icon={ServerIcon} label="Tracking server">
            <span data-testid="settings-tracking-server">{tracking.server === null ? "Not set" : <Code className="text-sm text-foreground">{serverAddress(tracking.server)}</Code>}</span>
          </FieldRow>
          <FieldRow icon={FlaskConical} label="Experiment">
            <span data-testid="settings-tracking-experiment">{tracking.experiment === null ? "Not set" : <Code className="text-sm text-foreground">{tracking.experiment}</Code>}</span>
          </FieldRow>
          <FieldRow icon={KeyRound} label="Authentication">
            <span data-testid="settings-tracking-auth">
              {tracking.auth === null || tracking.auth === "none" ? "None" : `${AUTH_LABEL[tracking.auth]}, configured`}
            </span>
          </FieldRow>
          <FieldRow icon={ShieldCheck} label="Certificates">
            <span data-testid="settings-tracking-certificates" className="flex flex-col">
              <span>CA bundle {tracking.ca_bundle_configured ? "configured" : "not configured"}</span>
              <span>Client certificate {tracking.client_certificate_configured ? "configured" : "not configured"}</span>
            </span>
          </FieldRow>
        </>
      )}
      <FieldRow icon={Package} label="MLflow client">
        <span data-testid="settings-tracking-client" className={cn(!tracking.client_installed && "text-muted-foreground")}>
          {tracking.client_installed ? "Installed" : "Not installed"}
        </span>
      </FieldRow>
    </>
  );
}

/** Scheme, host and port: all the wire carries, which is all a person needs to recognize the server. */
function serverAddress(server: NonNullable<TrackingStatus["server"]>): string {
  if (server.host === null) return `${server.scheme} (local store)`;
  const host = server.host.includes(":") ? `[${server.host}]` : server.host;
  return `${server.scheme}://${host}${server.port === null ? "" : `:${server.port}`}`;
}

function ModelsRow({ modelsHref, onOpenModels }: { readonly modelsHref: string | undefined; readonly onOpenModels: () => void }): JSX.Element {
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
    <FieldRow
      icon={Plug}
      label="Model connections"
      testId="settings-models"
      hint="Each stores the name of an environment variable, never the key."
      action={
        modelsHref === undefined ? (
          <Button variant="ghost" size="sm" className={ROW_PRESS} data-testid="settings-open-models" onClick={onOpenModels}>
            {label}
          </Button>
        ) : (
          <Button variant="ghost" size="sm" className={ROW_PRESS} data-testid="settings-open-models" asChild>
            <a href={modelsHref} onClick={(event) => routed(event, onOpenModels)}>
              {label}
            </a>
          </Button>
        )
      }
    >
      <span data-testid="settings-models-count" className="tabular-nums">
        {page === undefined ? (
          "Model connections"
        ) : (
          <>
            {formatCount(page.total)} {page.total === 1 ? "connection" : "connections"}
            {notReady > 0 && (
              <span className="text-warning">
                {" "}
                · {formatCount(notReady)} {notReady === 1 ? "needs" : "need"} setup
              </span>
            )}
          </>
        )}
      </span>
    </FieldRow>
  );
}

/** What each executor variable tunes, in a person's words and with its icon; an unknown one is shown by its name alone. */
const EXECUTOR: Readonly<Record<string, { readonly label: string; readonly icon: LucideIcon }>> = {
  VISIONSET_JOB_WORKERS: { label: "Workers", icon: Users },
  VISIONSET_JOB_POLL_INTERVAL_S: { label: "Idle poll", icon: Timer },
  VISIONSET_JOB_PROGRESS_MIN_INTERVAL_S: { label: "Progress writes", icon: Gauge },
};

function Server(): JSX.Element {
  const settings = useWorkspaceSettings();
  return (
    <Async query={settings} loadingRows={3}>
      {({ executor }) => (
        <div data-testid="settings-executor-variables" className="flex flex-col">
          {executor.problem !== null && (
            <Alert variant="warning" data-testid="settings-executor-problem" className="my-2">
              <TriangleAlert aria-hidden="true" strokeWidth={1.5} />
              <AlertTitle>A value is refused</AlertTitle>
              <AlertDescription>{executor.problem}</AlertDescription>
            </Alert>
          )}
          {executor.variables.map((variable) => {
            const known = EXECUTOR[variable.name];
            return (
              <FieldRow
                key={variable.name}
                icon={known?.icon ?? Cog}
                label={known?.label ?? variable.name}
                testId={`settings-executor-${variable.name}`}
                action={<CopyName name={variable.name} testId={`settings-copy-${variable.name}`} />}
              >
                <ExecutorValue variable={variable} />
                <Code>{variable.name}</Code>
              </FieldRow>
            );
          })}
          <p className="pt-2 text-xs text-muted-foreground">One worker is the default because the workspace store has a single writer.</p>
        </div>
      )}
    </Async>
  );
}

function ExecutorValue({ variable }: { readonly variable: ExecutorVariable }): JSX.Element {
  const unit = variable.name.endsWith("_S") ? " s" : "";
  const isDefault = variable.value === variable.default;
  return (
    <span className="tabular-nums">
      {variable.value === null ? "Not read" : `${variable.value}${unit}`}
      <span className="text-muted-foreground">{isDefault ? " · default" : ` · default ${variable.default}${unit}`}</span>
    </span>
  );
}

function About(): JSX.Element {
  const health = useHealth();
  return (
    <Async query={health} loadingRows={1}>
      {(answer) => (
        <FieldRow icon={Tag} label="Version" hint="The VisionSet server this browser is connected to.">
          <span data-testid="settings-version" className="font-mono tabular-nums">
            {answer["version"] ?? "Not reported"}
          </span>
        </FieldRow>
      )}
    </Async>
  );
}

function routed(event: MouseEvent<HTMLAnchorElement>, onNavigate: () => void): void {
  if (event.defaultPrevented || event.button !== 0) return;
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  onNavigate();
}


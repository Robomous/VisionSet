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
 */

import {
  Badge,
  Button,
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  cn,
  RadioGroup,
  RadioGroupItem,
} from "@robomous/ui-core";
import { Check, Monitor, Moon, Sun, type LucideIcon } from "lucide-react";
import { useState, type JSX, type MouseEvent, type ReactNode } from "react";

import { Async } from "../data/Async";
import { resetDismissedTips, resetPanelWidths } from "../data/prefs";
import { THEME_PREFERENCES, type ThemePreference } from "../lib/theme";
import { DescriptionList, DescriptionRow } from "../patterns/DataDisplay";
import { SectionHeader } from "../patterns/SectionHeader";
import { useHealth } from "./settingsQueries";
import { SETTINGS_SECTIONS, type SettingsSection } from "./settingsSections";

export interface SettingsScreenProps {
  readonly section: SettingsSection;
  /** The URL of a section, spelled by the host. Absent renders the items as buttons. */
  readonly hrefFor?: (section: SettingsSection) => string;
  readonly onSectionChange: (section: SettingsSection) => void;
  /** The viewer's theme choice, as the host keeps it. */
  readonly theme: ThemePreference;
  readonly onThemeChange: (theme: ThemePreference) => void;
}

const SECTION_LABEL: Record<SettingsSection, string> = {
  appearance: "Appearance",
  browser: "This browser",
  about: "About",
};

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
}: SettingsScreenProps): JSX.Element {
  return (
    <div data-testid="settings-screen" className="flex flex-col gap-6">
      <SectionHeader title="Settings" description="Options and facts for this workspace." />
      <div className="flex flex-col gap-6 md:flex-row md:gap-10">
        <nav
          aria-label="Settings sections"
          data-testid="settings-nav"
          className="flex shrink-0 flex-row flex-wrap gap-0.5 md:w-44 md:flex-col"
        >
          {SETTINGS_SECTIONS.map((one) => {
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
        </nav>
        <div className="flex max-w-2xl min-w-0 flex-1 flex-col gap-5" data-testid={`settings-section-${section}`}>
          {section === "appearance" && <Appearance theme={theme} onThemeChange={onThemeChange} />}
          {section === "browser" && <ThisBrowser />}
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

function About(): JSX.Element {
  const health = useHealth();
  return (
    <SettingsGroup
      id="settings-about"
      title="About"
      description="The VisionSet server this browser is connected to."
      scope="Workspace"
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
  children,
}: {
  readonly id: string;
  readonly title: string;
  readonly description: string;
  readonly scope: string;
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
        <CardAction>
          <Badge variant="quiet">{scope}</Badge>
        </CardAction>
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}

function routed(event: MouseEvent<HTMLAnchorElement>, onNavigate: () => void): void {
  if (event.defaultPrevented || event.button !== 0) return;
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  onNavigate();
}

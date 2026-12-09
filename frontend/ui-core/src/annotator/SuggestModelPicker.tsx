/**
 * Which model answers, as a searchable list with a card beside it — the
 * suggest bar's model picker.
 *
 * ## Names in the list, the detail beside it
 *
 * `DESIGN.md`'s *Detail cards in a list*: the options are slim — where the
 * weights come from (`OriginLogo`), the name people gave the connection, the
 * device it runs on, and what it is asked as a glyph — and the highlighted
 * option's facts are a card beside the list. Here the card is part of the panel
 * rather than a tooltip, because comparing models *is* the reason the panel is
 * open: it follows the highlight from the first frame, for ↑/↓ and the pointer
 * alike, and a screen reader hears the same facts inside each option.
 *
 * ## One pick per ask
 *
 * A click and Detect all ask different models — a segmenter outlines the thing
 * clicked, a detector finds every one of a class — so the list is grouped by
 * ask, and a pick in a group is that ask's: choosing a detector does not change
 * what a click goes through, and the other way round. Each chosen row carries
 * the check. The detector group is drawn only where the host can honour a
 * choice there (`onChooseDetector`).
 *
 * ## Only what can answer, and the rest with why not
 *
 * The enabled rows are `suggestModels`' — ready, and with an offer that answers
 * the ask in a shape the held class holds. The rest stay in the list, disabled,
 * each with the reason the wire gives (not set up, refused by this machine's
 * runtime, or answering something else), and *Manage models* goes where they
 * are set up, when the host has somewhere to send somebody (`onManageModels`).
 *
 * ## The keyboard
 *
 * The list is the foundation's `Command`: typing filters, ↑/↓ move, Enter
 * chooses, Escape closes and hands focus back. Arrow keys stop at the panel, so
 * they never reach the editor's frame shortcuts. Opened with the pointer, the
 * panel gives the canvas its keyboard back when it closes; opened from the
 * keyboard, focus returns to the trigger, where it came from.
 */

import { ChevronsUpDown, MousePointerClick, ScanSearch } from "lucide-react";
import { useState, type JSX } from "react";

import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  Popover,
  PopoverContent,
  PopoverTrigger,
  cn,
} from "@robomous/ui-core";
import type { Connection, CuratedEntry } from "../data/inferenceQueries";
import { offersOf, shapesOf } from "../data/modelOffers";
import { entryFor } from "../screens/inferenceCatalog";
import { admissionSentence, connectionAdmission, unavailableProse } from "../screens/modelAvailability";
import { familyLabel, offerLabel, originLabel, sentence } from "../screens/modelCopy";
import { OriginLogo } from "../screens/OriginLogo";
import { GeometryIcon } from "./GeometryIcon";
import { keepArrows } from "./keepArrows";
import { useReturnFocusOnClose } from "./useReturnFocusOnClose";
import {
  runsLine,
  shortRevision,
  whereItRuns,
  type UnavailableModel,
} from "./suggestModels";

export interface SuggestModelPickerProps {
  /** Models a click can go through. */
  readonly outline: readonly Connection[];
  readonly outlineId: string | null;
  readonly onChooseOutline: (connectionId: string) => void;
  /** Models Detect all can go through. Listed only when a pick there can be honoured. */
  readonly detect: readonly Connection[];
  readonly detectId: string | null;
  readonly onChooseDetector?: (connectionId: string) => void;
  /** Models that cannot answer, listed disabled with their reason. */
  readonly unavailable: readonly UnavailableModel[];
  readonly className: string | null;
  readonly onManageModels?: () => void;
  readonly onReturnFocus?: () => void;
  /**
   * What the installation's catalog says of the models it offers — a family and a
   * line — which the card shows for a connection onto one of them. The host
   * reads it, and only once the list has been opened (`onOpen`): a job nobody
   * chooses a model on makes no catalog request.
   */
  readonly catalog?: readonly CuratedEntry[];
  readonly onOpen?: () => void;
}

type Ask = "outline" | "detect";

const NO_CATALOG: readonly CuratedEntry[] = [];

const ASK_HEADING: Readonly<Record<Ask, string>> = { outline: "Click to outline", detect: "Detect all" };

export function SuggestModelPicker(props: SuggestModelPickerProps): JSX.Element | null {
  const { outline, outlineId } = props;
  const active = outline.find((one) => one.id === outlineId);
  const [open, setOpen] = useState(false);
  const [highlight, setHighlight] = useState("");
  const focus = useReturnFocusOnClose(props.onReturnFocus);
  if (outline.length === 0) return null;

  function toggle(next: boolean): void {
    if (next) {
      setHighlight(active?.id ?? outline[0]?.id ?? "");
      props.onOpen?.();
    }
    setOpen(next);
  }

  return (
    <Popover open={open} onOpenChange={toggle}>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label={active === undefined ? "Model: none chosen" : `Model: ${active.name}`}
          title={active?.model_id}
          data-testid="suggest-connection-select"
          className={cn(
            "inline-flex h-8 max-w-52 shrink-0 items-center @max-[48rem]:max-w-32 gap-1.5 rounded-md px-1.5 text-xs font-medium whitespace-nowrap outline-none select-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring/40 data-[state=open]:bg-muted",
            "transition-[background-color,transform] duration-150 ease-out active:scale-[0.96] motion-reduce:active:scale-100",
          )}
          {...focus.trigger}
        >
          {active !== undefined && <OriginLogo origin={active.origin} className="size-3.5" decorative />}
          <span className="truncate">{active?.name ?? "Choose a model"}</span>
          <ChevronsUpDown aria-hidden="true" className="size-3 shrink-0 text-muted-foreground" />
        </button>
      </PopoverTrigger>
      <PopoverContent
        align="start"
        sideOffset={6}
        aria-label="Choose a model"
        data-testid="suggest-model-list"
        onKeyDown={keepArrows}
        onCloseAutoFocus={focus.onCloseAutoFocus}
        className="w-[34rem] max-w-[calc(100vw-2rem)] flex-row gap-1.5 rounded-xl p-1.5 [--tw-ease:cubic-bezier(0.23,1,0.32,1)]"
      >
        {open && <PickerBody {...props} highlight={highlight} onHighlight={setHighlight} onClose={() => setOpen(false)} />}
      </PopoverContent>
    </Popover>
  );
}

/**
 * The list and its card, mounted only while the panel is open.
 */
function PickerBody({
  outline,
  outlineId,
  onChooseOutline,
  detect,
  detectId,
  onChooseDetector,
  unavailable,
  onManageModels,
  catalog = NO_CATALOG,
  highlight,
  onHighlight,
  onClose,
}: SuggestModelPickerProps & {
  readonly highlight: string;
  readonly onHighlight: (value: string) => void;
  readonly onClose: () => void;
}): JSX.Element {
  const entries = catalog;
  const detectors = onChooseDetector === undefined ? [] : detect;
  const chosen = new Set([outlineId, detectId]);
  const all = [...outline, ...detectors];
  const [peek, setPeek] = useState<string | null>(null);
  const peeked = peek === null ? undefined : unavailable.find((one) => one.connection.id === peek);
  const shown = peeked?.connection ?? all.find((one) => one.id === highlight) ?? all[0];

  function choose(ask: Ask, connection: Connection): void {
    if (ask === "outline") onChooseOutline(connection.id);
    else onChooseDetector?.(connection.id);
    onClose();
  }

  const groups: readonly (readonly [Ask, readonly Connection[]])[] = [
    ["outline", outline],
    ["detect", detectors],
  ];

  return (
    <>
      <Command
        value={highlight}
        onValueChange={(value) => {
          setPeek(null);
          onHighlight(value);
        }}
        loop className="w-56 shrink-0 rounded-md bg-transparent p-0"
      >
        <CommandInput
          placeholder="Search models"
          aria-label="Search models"
          {...(unavailable.length > 0 ? { "aria-describedby": "suggest-unavailable-summary" } : {})}
        />
        {unavailable.length > 0 && (
          <p id="suggest-unavailable-summary" className="sr-only">
            {unavailable.map(({ connection, reason }) => `${connection.name} is not available. ${unavailableProse(reason)}`).join(" ")}
          </p>
        )}
        <CommandList className="max-h-[min(30rem,calc(100dvh-12rem))]">
          <CommandEmpty>No ready model matches.</CommandEmpty>
          {groups.map(([ask, models]) =>
            models.length === 0 ? null : (
              <CommandGroup key={ask} heading={ASK_HEADING[ask]}>
                {models.map((connection) => {
                  const about = describe(connection, entries);
                  return (
                    <CommandItem
                      key={connection.id}
                      value={connection.id}
                      keywords={[connection.name, connection.model_id, about.family ?? ""]}
                      data-checked={chosen.has(connection.id)}
                      data-testid={`suggest-model-${connection.id}`}
                      onSelect={() => choose(ask, connection)}
                      className="h-8 gap-2"
                    >
                      <OriginLogo origin={connection.origin} className="size-3.5" decorative />
                      <span className="flex min-w-0 flex-1 items-baseline gap-1.5">
                        <span className="truncate">{connection.name}</span>
                        <span className="shrink-0 text-[11px] text-muted-foreground">{whereItRuns(connection)}</span>
                      </span>
                      {/* The card is visual; a screen reader hears the same facts in the option. */}
                      <span className="sr-only">
                        {` ${about.lead}. ${about.more ?? ""} ${runsLine(connection)}. ${connection.model_id}.`}
                      </span>
                      <AskGlyph ask={ask} />
                    </CommandItem>
                  );
                })}
              </CommandGroup>
            ),
          )}
          {unavailable.length > 0 && (
            <CommandGroup heading="Not available">
              {unavailable.map(({ connection, reason }) => (
                <CommandItem
                  key={connection.id}
                  value={connection.id}
                  disabled
                  keywords={[connection.name, connection.model_id]}
                  data-testid={`suggest-model-${connection.id}`}
                  onMouseEnter={() => setPeek(connection.id)}
                  className="h-auto min-h-8 flex-col items-start gap-0 py-1 data-[disabled=true]:pointer-events-auto"
                >
                  <span className="flex w-full items-center gap-2">
                    <OriginLogo origin={connection.origin} className="size-3.5" decorative />
                    <span className="truncate">{connection.name}</span>
                  </span>
                  <span className="pl-5.5 text-[11px] leading-snug text-pretty text-muted-foreground" data-testid={`suggest-model-reason-${connection.id}`}>
                    {unavailableProse(reason)}
                  </span>
                </CommandItem>
              ))}
            </CommandGroup>
          )}
        </CommandList>
        {onManageModels !== undefined && (
          <div className="flex items-center gap-0.5 border-t border-border pt-1">
            <button
              type="button"
              className={cn(
                "ml-auto inline-flex h-7 items-center rounded-md px-2 text-xs font-medium text-muted-foreground outline-none hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/40",
                "transition-[background-color,color,transform] duration-150 ease-out active:scale-[0.96] motion-reduce:active:scale-100",
              )}
              data-testid="suggest-manage-models"
              onClick={onManageModels}
            >
              Manage models
            </button>
          </div>
        )}
      </Command>
      {shown !== undefined && (
        <ModelCard
          connection={shown}
          entries={entries}
          chosen={chosen.has(shown.id)}
          {...(peeked === undefined ? {} : { reason: unavailableProse(peeked.reason) })}
        />
      )}
    </>
  );
}

/** What a model is, for its card and its option: the catalog's words where it offers this one. */
interface About {
  /** The ask it answers, as product prose: `Suggests from clicks`. */
  readonly lead: string;
  /** The catalog's family, where this connection is one of its offers. */
  readonly family: string | null;
  /** The catalog's line about it, as a sentence. */
  readonly more: string | null;
}

function describe(connection: Connection, entries: readonly CuratedEntry[]): About {
  const entry = entryFor(entries, connection.model_id, connection.model_revision);
  return {
    lead: offersOf(connection).map(offerLabel).join(" · "),
    family: entry === undefined ? null : familyLabel(entry.family),
    more: entry === undefined || entry.hint === "" ? null : sentence(entry.hint.charAt(0).toUpperCase() + entry.hint.slice(1)),
  };
}

/** The highlighted model's facts: who made the weights and what they do, then what it draws, where it runs, which weights. */
function ModelCard({
  connection,
  entries,
  chosen,
  reason,
}: {
  readonly connection: Connection;
  readonly entries: readonly CuratedEntry[];
  readonly chosen: boolean;
  /** Set for a model that cannot answer: why, in place of the "In use" mark. */
  readonly reason?: string;
}): JSX.Element {
  const about = describe(connection, entries);
  const runs = runsLine(connection);
  const admission = connectionAdmission(connection, entries.length === 0 ? undefined : entries);
  return (
    <div className="flex min-w-0 flex-1 flex-col gap-2.5 rounded-md bg-muted/60 p-3" aria-hidden="true" data-testid="suggest-model-card">
      <div className="flex items-center gap-2">
        <OriginLogo origin={connection.origin} className="size-4" decorative />
        <span className="min-w-0 truncate text-sm font-medium text-foreground">{connection.name}</span>
        {chosen && <span className="ml-auto shrink-0 text-[11px] font-medium text-muted-foreground">In use</span>}
      </div>
      {reason !== undefined && (
        <p className="text-xs leading-relaxed text-pretty text-foreground" data-testid="suggest-model-card-reason">
          {reason}
        </p>
      )}
      {(about.lead !== "" || about.more !== null) && (
        <p className="text-xs leading-relaxed text-pretty text-muted-foreground">
          {about.lead !== "" && <span className="text-foreground">{about.lead}.</span>}
          {about.more !== null && ` ${about.more}`}
        </p>
      )}
      <dl className="grid grid-cols-[4rem_minmax(0,1fr)] items-center gap-x-2 gap-y-1.5 border-t border-border pt-2.5 text-xs tabular-nums">
        {about.family !== null && (
          <>
            <dt className="text-muted-foreground">Family</dt>
            <dd className="truncate text-foreground">{about.family}</dd>
          </>
        )}
        {shapesOf(connection).length > 0 && (
          <>
            <dt className="text-muted-foreground">Draws</dt>
            <dd className="flex flex-wrap items-center gap-1">
              {shapesOf(connection).map((kind) => (
                <span
                  key={kind}
                  className="inline-flex h-5 items-center gap-1 rounded-[5px] px-1 text-[11px] text-muted-foreground ring-1 ring-border ring-inset"
                >
                  <GeometryIcon tool={kind} size={12} />
                  {SHAPE_WORD[kind] ?? kind}
                </span>
              ))}
            </dd>
          </>
        )}
        {runs !== "" && (
          <>
            <dt className="text-muted-foreground">Runs</dt>
            <dd className="truncate text-foreground">{runs}</dd>
          </>
        )}
        <dt className="text-muted-foreground">Weights</dt>
        <dd className="font-mono text-[11px] leading-snug break-all text-foreground" title={`${connection.model_id}@${connection.model_revision}`}>
          {connection.model_id}
          <span className="text-muted-foreground">@{shortRevision(connection.model_revision)}</span>
        </dd>
        <dt className="text-muted-foreground">From</dt>
        <dd className="truncate text-foreground">{originLabel(connection.origin)}</dd>
        {admission !== undefined && (
          <>
            <dt className="self-start text-muted-foreground">Admission</dt>
            <dd className="text-pretty text-foreground" data-testid="suggest-model-admission" data-state={admission.state}>
              {admissionSentence(admission)}
            </dd>
          </>
        )}
      </dl>
    </div>
  );
}

const SHAPE_WORD: Readonly<Record<string, string>> = {
  bbox: "Box",
  obb: "Rotated box",
  polygon: "Polygon",
  polyline: "Polyline",
};

function AskGlyph({ ask }: { readonly ask: Ask }): JSX.Element {
  const Icon = ask === "outline" ? MousePointerClick : ScanSearch;
  return <Icon aria-hidden="true" className="size-3.5 shrink-0 text-muted-foreground" />;
}

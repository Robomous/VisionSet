/**
 * The Dataset section's left column, in two regions: the open version's facts
 * (`VersionFacts.tsx`) scroll in the top one, and the releases are docked to
 * the column's foot in one of their own. Every one is a section that folds
 * (`Fold.tsx`); the screen holds which are folded (`FoldsProvider`), so
 * opening another version keeps them as the person left them.
 *
 * ## Docked, so opening a release never moves the list's place
 *
 * The facts differ in height from one version to the next — a release has its
 * proof and its export, the working copy its classes — so a list under them
 * would move under the pointer every time an entry was opened. Docked, the
 * list's place is set by its own height and the column's foot, never by the
 * facts. The dock is capped and scrolls inside itself; folding it hands its
 * height to the facts. It is one height read or not: skeleton entries fill it
 * while the releases are read, so nothing around it moves on load.
 *
 * ## A rail of versions, one line each
 *
 * Every version is its tag, as a pill, on one rail, newest at the top — the
 * rail runs behind the pills; the working copy's is *Now*, dashed, and so is
 * the rail out of it, because nothing above the newest release is frozen. The
 * pill says the version, so the line does not repeat it: a line is a state only
 * where one is pertinent — the working
 * copy's (is there anything to publish?) and a release that failed its check —
 * the change that matters most with how many more (the version's size while it
 * is open), the release's split as a small bar, and its day. A schema or split move outranks a count, because it
 * changes what a model trains on.
 *
 * ## The open version unfolds in place
 *
 * Under its line the open version says everything that moved, its check, and
 * its split fold by fold — each with an info glyph that explains it in a line.
 * The details sit outside the line's button, so their glyphs are stops of their
 * own (a button holds no focusable content), and a folded entry's are `inert`.
 *
 * ## The open entry is a surface behind its words, never over the rail
 *
 * An entry is two columns: the rail's, which nothing paints, and its words.
 * The open entry's surface fills only the words' column, the same 10px in
 * from every side, so the line and its details share one edge and the
 * rail runs unbroken from pill to pill; the open version's pill fills with
 * the ink, to match its surface.
 *
 * ## Colour is the status mapping, and nothing else
 *
 * The rail, the pills and every change are neutral: a count that went up is not
 * a success and one that went down is not an error (`product-principles.md`,
 * *Status semantics*). A state is a chip. A split's folds are one neutral at
 * three strengths — a fold is a kind, not a state — set apart by gaps and named
 * by the words beside them. The working copy's pill takes `info` only while it
 * holds changes, the `review` family its chip is in.
 */

import { History } from "lucide-react";
import { Fragment, type JSX, type ReactNode } from "react";

import { cn, Skeleton } from "@robomous/ui-core";
import { formatCount } from "../../lib/format";
import { InfoTip } from "../../patterns/InfoTip";
import { StateChip, type State } from "../../patterns/StateChip";
import { useReleaseSplitReport, useVerifyRelease, type Release, type SplitReport } from "../queries";
import { Fold } from "./Fold";
import { changesState } from "./states";
import { actualShares, publishedShort, signed, splitShares, splitWord, versionNotes, type DatasetVersion, type VersionNote } from "./versions";

export interface VersionNavProps {
  readonly versions: readonly DatasetVersion[];
  /** The open version's id. */
  readonly open: string | null;
  readonly onOpen: (id: string) => void;
  /** What sits under the releases, in the dock: a list that could not be read, said. */
  readonly children?: ReactNode;
  /** The top region: the open version's facts. */
  readonly head?: ReactNode;
  /** The releases are still being read: the list is placeholders, at the dock's capped height. */
  readonly loading?: boolean;
}

/** The column's strong ease-out, for the unfolding entry. */
const EASE = "ease-[cubic-bezier(0.23,1,0.32,1)]";

const FOLDS = ["train", "val", "test"] as const;
type FoldName = (typeof FOLDS)[number];
const FOLD_LABEL: Record<FoldName, string> = { train: "Train", val: "Validation", test: "Test" };
/** One neutral at three strengths: a fold is a kind, never a state. */
const FOLD_SHADE: Record<FoldName, string> = { train: "bg-foreground/70", val: "bg-foreground/40", test: "bg-foreground/20" };

export function VersionNav({ versions, open, onOpen, children, head, loading = false }: VersionNavProps): JSX.Element {
  const opened = versions.find((one) => one.id === open);
  return (
    <nav aria-label="Releases" data-testid="version-nav" className="flex min-h-0 min-w-0 flex-col bg-background text-xs">
      <div className="vs-scroll-fade-y flex min-h-0 flex-1 flex-col lg:overflow-y-auto">{head}</div>
      {/* The dock: its own height, capped, scrolling inside itself — never pushed by the facts. */}
      <div className="shrink-0 border-t border-border/70" data-testid="releases-dock">
        <Fold id="releases" icon={History} title="Releases" answer={opened?.title} flush>
          {loading ? (
            <EntriesSkeleton />
          ) : (
            // The rail's 56px column puts a pill's left edge on the band icon's (16px in, 24px from md), and the line's end on the chevron's.
            <div className="vs-scroll-fade-y h-[min(38dvh,18rem)] overflow-y-auto overscroll-contain pt-2 pr-2.5 pb-3 pl-2 md:pr-3.5 md:pl-4">
              <ol>
                {versions.map((version, index) => (
                  <Entry key={version.id} version={version} first={index === 0} last={index === versions.length - 1} open={version.id === open} onOpen={onOpen} />
                ))}
              </ol>
            </div>
          )}
        </Fold>
        {children}
      </div>
    </nav>
  );
}

/** Entries not yet known: a line each, filling the list's cap. */
function EntriesSkeleton(): JSX.Element {
  return (
    <div aria-busy="true" className="h-[min(38dvh,18rem)] overflow-hidden pt-2 pr-2.5 pl-2 md:pr-3.5 md:pl-4" data-testid="releases-loading">
      <span className="sr-only">Reading the releases</span>
      <div aria-hidden="true">
        {Array.from({ length: 6 }, (_, index) => (
          <div key={index} className="mb-1 grid h-10 grid-cols-[3.5rem_minmax(0,1fr)] items-center gap-x-1.5">
            <Skeleton className="h-6 w-9 justify-self-center rounded-full" />
            <span className="flex items-center gap-2 px-2.5">
              <Skeleton className="h-4 w-1/4" />
              <Skeleton className="ml-auto h-4 w-12" />
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

type Integrity = "ok" | "failed" | null;

interface EntryProps {
  readonly version: DatasetVersion;
  readonly first: boolean;
  readonly last: boolean;
  readonly open: boolean;
  readonly onOpen: (id: string) => void;
}

function Entry(props: EntryProps): JSX.Element {
  return props.version.release === null ? <EntryShell {...props} integrity={null} /> : <ReleaseEntry {...props} release={props.version.release} />;
}

/**
 * What this session's verification of the release found, if one was asked for.
 * The query is on demand and never runs from here: this only reads the report
 * the release's own pane fetched, so verifying it there writes it here.
 */
function ReleaseEntry({ release, ...props }: EntryProps & { readonly release: Release }): JSX.Element {
  const verify = useVerifyRelease(release.id);
  const integrity: Integrity = verify.data === undefined || verify.isError ? null : verify.data.ok ? "ok" : "failed";
  return <EntryShell {...props} integrity={integrity} />;
}

function EntryShell({ version, first, last, open, onOpen, integrity }: EntryProps & { readonly integrity: Integrity }): JSX.Element {
  const release = version.release;
  const working = release === null;
  const slug = working ? "working" : version.title;
  const state = working && version.images !== undefined ? changesState(version) : null;
  return (
    // Two columns: the rail's, which nothing ever paints, and the entry's words.
    <li className="group/entry relative grid grid-cols-[3.5rem_minmax(0,1fr)] gap-x-1.5 pb-1">
      <Rail first={first} last={last} dashed={working} />
      <Pill version={version} open={open} changed={state?.tone === "review"} />
      {/* The open entry's surface sits behind its words alone, the same 10px in from every side. */}
      <div className={cn("min-w-0 rounded-lg", open ? "bg-muted" : "hover:bg-muted/50")}>
        <button
          type="button"
          aria-current={open ? "true" : undefined}
          aria-expanded={open}
          data-testid={`version-${slug}`}
          onClick={() => onOpen(version.id)}
          // Hover answers at once; a press gives a little; the open entry carries the surface.
          className="flex h-10 w-full cursor-pointer items-center rounded-lg px-2.5 text-left outline-none transition-transform duration-100 ease-out focus-visible:ring-2 focus-visible:ring-ring/50 active:scale-[0.985] motion-reduce:transition-none"
        >
          <Line version={version} slug={slug} open={open} integrity={integrity} state={state} />
        </button>
        <div className={cn("grid transition-[grid-template-rows,opacity] duration-200 motion-reduce:transition-none", EASE, open ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0")} inert={!open}>
          <div className="min-h-0 overflow-hidden">
            <div className="flex flex-col gap-3 px-2.5 pb-2.5" data-testid={`version-details-${slug}`}>
              <Details version={version} slug={slug} integrity={integrity} />
              {release !== null && <SplitDetail release={release} previous={version.previous} open={open} slug={slug} />}
            </div>
          </div>
        </div>
      </div>
    </li>
  );
}

/**
 * The rail through one entry: its full height, except that the first starts at
 * its pill's centre and the last ends at its own — so the line runs unbroken
 * from pill to pill, behind them, however tall an open entry grows. Dashed out
 * of the working copy, which nothing has frozen yet.
 */
function Rail({ first, last, dashed }: { readonly first: boolean; readonly last: boolean; readonly dashed: boolean }): JSX.Element | null {
  if (first && last) return null;
  return (
    <span
      aria-hidden="true"
      className={cn("pointer-events-none absolute left-[calc(1.75rem-0.5px)] border-l", first ? "top-5" : "top-0", last ? "h-5" : "bottom-0", dashed ? "border-dashed border-foreground/25" : "border-foreground/15")}
    />
  );
}

/**
 * The version's tag on the rail, opaque so the rail runs behind it: a quiet
 * grey pill, filled with the ink while it is the open one; the working copy's
 * is dashed — *Now* — and `info` only while it holds changes. The button beside
 * it says the version's name; the pill is its picture.
 */
function Pill({ version, open, changed }: { readonly version: DatasetVersion; readonly open: boolean; readonly changed: boolean }): JSX.Element {
  const working = version.release === null;
  return (
    <span aria-hidden="true" className="flex h-10 items-center justify-center">
      <span
        title={working ? undefined : version.title}
        className={cn(
          "relative inline-flex h-6 max-w-full min-w-9 items-center justify-center rounded-full px-1.5 text-[11px] font-medium tabular-nums transition-[background-color,color,border-color] duration-150 ease-out motion-reduce:transition-none",
          working
            ? cn("border border-dashed bg-background", changed ? "border-info text-info" : "border-muted-foreground/60 text-muted-foreground")
            : open
              ? "bg-foreground text-background"
              : "bg-muted text-muted-foreground group-hover/entry:text-foreground",
        )}
      >
        <span className="truncate">{working ? "Now" : version.title}</span>
      </span>
    </span>
  );
}

/** The entry's one line: a pertinent state, the change that matters most (or, open, the version's size), its split and its day. */
function Line({ version, slug, open, integrity, state }: { readonly version: DatasetVersion; readonly slug: string; readonly open: boolean; readonly integrity: Integrity; readonly state: State | null }): JSX.Element {
  const release = version.release;
  return (
    <span className="flex min-w-0 flex-1 items-center gap-2">
      {/* The pill draws the tag; the name is said here, for whoever does not see it. */}
      <span className="sr-only">{version.title}</span>
      {/* Inside a row that opens on a press, a chip carries no card (DESIGN.md, States). */}
      {state !== null && <StateChip state={{ tone: state.tone, label: state.label }} className="h-5 text-[11px]" testId={`version-state-${slug}`} />}
      {integrity === "failed" && <StateChip state={{ tone: "failed", label: "Failed check" }} className="h-5 text-[11px]" />}
      {release !== null &&
        (open ? (
          <span className="min-w-0 truncate text-[13px] text-muted-foreground tabular-nums">
            {formatCount(release.asset_count)} {release.asset_count === 1 ? "asset" : "assets"}
          </span>
        ) : (
          <Summary version={version} slug={slug} />
        ))}
      {release !== null && (
        <span className="ml-auto flex shrink-0 items-center gap-2.5">
          <SplitMini release={release} open={open} slug={slug} />
          <span className="min-w-11 text-right text-xs text-muted-foreground tabular-nums">{publishedShort(release)}</span>
        </span>
      )}
    </span>
  );
}

// ── The words of a change ─────────────────────────────────────────────────────

/** How much a note outranks another: what a model learns from first, then counts. */
const RANK: Record<VersionNote["kind"], number> = { schema: 0, split: 1, images: 2, annotations: 3, first: 4, quiet: 5, unpublished: 6 };

/** The notes that are changes, most consequential first; the first release's own split is its bar's to say. */
function changes(version: DatasetVersion): readonly VersionNote[] {
  const moved = versionNotes(version).filter((note) => note.kind === "schema" || note.kind === "images" || note.kind === "annotations" || (note.kind === "split" && version.previous !== null));
  return [...moved].sort((a, b) => RANK[a.kind] - RANK[b.kind]);
}

/** A change in words: its value in the ink, its noun quieter. Never coloured. */
function NoteWords({ note }: { readonly note: VersionNote }): JSX.Element | null {
  const value = (text: string): JSX.Element => <span className="text-foreground tabular-nums">{text}</span>;
  const noun = (text: string): JSX.Element => <span className="text-muted-foreground">{text}</span>;
  switch (note.kind) {
    case "images":
      return (
        <span>
          {value(signed(note.delta))} {noun(Math.abs(note.delta) === 1 ? "asset" : "assets")}
        </span>
      );
    case "annotations":
      return (
        <span>
          {value(signed(note.delta))} {noun(Math.abs(note.delta) === 1 ? "annotation" : "annotations")}
        </span>
      );
    case "schema":
      return (
        <span>
          {noun("Schema")} {value(`v${note.from} → v${note.to}`)}
        </span>
      );
    case "split":
      return (
        <span>
          {noun("Split")} {value(`${note.from ?? "none"} → ${note.to ?? "none"}`)}
        </span>
      );
    default:
      return null;
  }
}

/** The closed line's one change: the most consequential, then how many more. */
function Summary({ version, slug }: { readonly version: DatasetVersion; readonly slug: string }): JSX.Element {
  const moved = changes(version);
  const first = moved[0];
  return (
    <span className="min-w-0 truncate text-[13px]" data-testid={`version-notes-${slug}`}>
      {version.previous === null ? (
        <span className="text-muted-foreground">First release</span>
      ) : first === undefined ? (
        <span className="text-muted-foreground">No changes</span>
      ) : (
        <>
          <NoteWords note={first} />
          {moved.length > 1 && <span className="text-muted-foreground"> +{moved.length - 1} more</span>}
        </>
      )}
    </span>
  );
}

// ── The open entry ────────────────────────────────────────────────────────────

/** What the open entry says above its split: what moved, and the check — each with a glyph that explains it. */
function Details({ version, slug, integrity }: { readonly version: DatasetVersion; readonly slug: string; readonly integrity: Integrity }): JSX.Element {
  const since = version.previous?.tag;
  const moved = changes(version);
  const counts = moved.filter((note) => note.kind === "images" || note.kind === "annotations");
  const schema = moved.find((note) => note.kind === "schema");
  return (
    <ul className="flex flex-col gap-1.5 text-[13px]">
      {version.release === null ? (
        <li className="flex items-center text-muted-foreground">
          {since === undefined ? "Nothing published yet" : "Not published yet"}
          <InfoTip label="About the working copy">A release freezes what is here now. You choose its split when you publish.</InfoTip>
        </li>
      ) : since === undefined ? (
        <li className="text-muted-foreground">
          First release · <span className="text-foreground tabular-nums">{formatCount(version.release.asset_count)}</span> {version.release.asset_count === 1 ? "asset" : "assets"}
        </li>
      ) : (
        moved.length === 0 && <li className="text-muted-foreground">No changes since {since}</li>
      )}
      {counts.length > 0 && since !== undefined && (
        <li className="flex items-center" data-testid={`version-counts-${slug}`}>
          <span>
            {counts.map((note, index) => (
              // The comma rides with its change; the space after it is outside, so a narrow column breaks there.
              <Fragment key={note.kind}>
                <span className="whitespace-nowrap">
                  <NoteWords note={note} />
                  {index < counts.length - 1 && <span className="text-muted-foreground">,</span>}
                </span>{" "}
              </Fragment>
            ))}
          </span>
          <InfoTip label="About these counts" title={`Net change since ${since}`}>
            Added minus removed.
          </InfoTip>
        </li>
      )}
      {schema !== undefined && (
        <li className="flex items-center">
          <NoteWords note={schema} />
          <InfoTip label="About the schema" title={`Schema v${version.release?.schema_version ?? ""}`}>
            The classes and attributes these labels follow.
          </InfoTip>
        </li>
      )}
      {integrity === "ok" && (
        <li className="flex items-center" data-testid={`version-verified-${slug}`}>
          <StateChip state={{ tone: "done", label: "Intact" }} className="h-5 text-[11px]" />
          <InfoTip label="About the check">Every file matched its recorded hash when checked this session.</InfoTip>
        </li>
      )}
      {integrity === "failed" && (
        <li className="flex items-center text-muted-foreground" data-testid={`version-verified-${slug}`}>
          Some files no longer match
          <InfoTip label="About the failed check">Open Proof to see which files, then verify again.</InfoTip>
        </li>
      )}
    </ul>
  );
}

// ── The split ─────────────────────────────────────────────────────────────────

/** The split as one bar: a segment per fold, as wide as its share. */
function Segments({ shares, className }: { readonly shares: Readonly<Record<FoldName, number>>; readonly className?: string }): JSX.Element {
  return (
    <span aria-hidden="true" className={cn("flex gap-0.5", className)}>
      {FOLDS.map((fold) => (
        <span key={fold} className={cn("h-full rounded-[2px] first:rounded-l-full last:rounded-r-full", FOLD_SHADE[fold])} style={{ width: `${shares[fold]}%` }} />
      ))}
    </span>
  );
}

/** Beside the day on every release's line: its split at a glance, or a dashed track for none. */
function SplitMini({ release, open, slug }: { readonly release: Release; readonly open: boolean; readonly slug: string }): JSX.Element {
  const asked = splitShares(release.split);
  // Only the open release's report is read; every other line draws what was asked for.
  const measured = actualShares(useReleaseSplitReport(open && asked !== null ? release.id : undefined).data);
  const shares = measured ?? asked;
  return (
    <span className="flex w-10 items-center" data-testid={`version-split-${slug}`}>
      {shares === null ? <span aria-hidden="true" className="h-1.5 w-full rounded-full border border-dashed border-foreground/25" /> : <Segments shares={shares} className="h-1.5 w-full" />}
      <span className="sr-only">{shares === null ? "No split" : `${measured === null ? "Requested split" : "Split"} ${shares.train}/${shares.val}/${shares.test}`}</span>
    </span>
  );
}

/** The open release's split, fold by fold: its share and, once read, how many assets it holds; and what it was, when it moved. */
function SplitDetail({ release, previous, open, slug }: { readonly release: Release; readonly previous: Release | null; readonly open: boolean; readonly slug: string }): JSX.Element {
  const shares = splitShares(release.split);
  const report = useReleaseSplitReport(open && shares !== null ? release.id : undefined);
  const was = previous === null ? undefined : (splitWord(previous.split) ?? "none");
  const moved = was !== undefined && was !== (splitWord(release.split) ?? "none") ? { was, since: previous?.tag ?? "" } : null;
  return (
    <div className="flex flex-col gap-2" data-testid={`version-folds-${slug}`}>
      <SplitHeading seed={release.split?.seed ?? null} moved={moved} slug={slug} />
      {shares === null ? <span className="text-[13px] text-muted-foreground">None</span> : <FoldColumns shares={shares} report={report} />}
    </div>
  );
}

/** The split's heading: its name and glyph, then what it was when it moved and its seed, on the right. */
function SplitHeading({ seed, moved, slug }: { readonly seed: number | null; readonly moved: { readonly was: string; readonly since: string } | null; readonly slug: string }): JSX.Element {
  const title = moved === null ? undefined : `${seed === null ? "Removed" : "Changed"} since ${moved.since}`;
  return (
    <span className="flex items-center text-xs">
      <span className="font-medium">Split</span>
      <InfoTip label="About the split" title={title}>
        {seed === null ? "Published without one: no training, validation or test folds." : `How the assets divide for training, validation and testing. Seed ${seed} repeats the same cut.`}
      </InfoTip>
      <span className="ml-auto text-muted-foreground tabular-nums">
        {moved !== null && <span data-testid={`version-split-was-${slug}`}>Was {moved.was}</span>}
        {moved !== null && seed !== null && <span aria-hidden="true"> · </span>}
        {seed !== null && `Seed ${seed}`}
      </span>
    </span>
  );
}

/** Three even columns, so the folds line up rather than wrap unevenly; a fold's share and count once the report is read. */
function FoldColumns({ shares, report }: { readonly shares: Readonly<Record<FoldName, number>>; readonly report: { readonly data: SplitReport | undefined; readonly isError: boolean } }): JSX.Element {
  const measured = actualShares(report.data);
  return (
    <dl className="grid grid-cols-3 gap-x-3 tabular-nums">
      {FOLDS.map((fold) => (
        <div key={fold} className="flex min-w-0 flex-col gap-0.5">
          <dt className="text-[11px] text-muted-foreground">{FOLD_LABEL[fold]}</dt>
          <dd className="flex items-center gap-1 text-[13px] whitespace-nowrap">
            {(measured ?? shares)[fold]}%<span className="text-muted-foreground">·</span>
            {report.data !== undefined ? <span className="text-muted-foreground">{formatCount(report.data[fold].assets)}</span> : report.isError ? <span className="text-muted-foreground">—</span> : <Skeleton className="h-3.5 w-7" />}
          </dd>
          {(measured === null || measured[fold] !== shares[fold]) && (
            <dd className="text-[11px] whitespace-nowrap text-muted-foreground">{measured === null ? "asked" : `${shares[fold]}% asked`}</dd>
          )}
        </div>
      ))}
    </dl>
  );
}

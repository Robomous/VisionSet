/**
 * One measure over two sides, aligned: which sides, what each answered, the
 * assets they share, and one row per bucket (`docs/content/analytics.md`,
 * *Comparing two sides*).
 *
 * Whether the sides compare, every change and every shared asset are the
 * server's. A side without a bucket and a change it gives no number for are
 * drawn as a dash, never as zero: neither was measured to be nothing.
 */

import { ArrowLeftRight, ChartColumn, TriangleAlert, X } from "lucide-react";
import { useEffect, useId, useRef, useState, type JSX, type ReactNode } from "react";

import {
  Alert,
  AlertDescription,
  AlertTitle,
  Button,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  cn,
} from "@robomous/ui-core";

import { asApiError } from "../../../data/errors";
import { refusalProse } from "../../../data/refusals";
import { formatCount } from "../../../lib/format";
import { EmptyState, ErrorState, LoadingState } from "../../../patterns/AsyncStates";
import { NativeTable, TABLE_BAND, TABLE_CELL, TABLE_HEAD, TABLE_ROW } from "../../../patterns/NativeTable";
import { StateChip } from "../../../patterns/StateChip";
import type { AnalyticsComparison, AnalyticsResult } from "../../analyticsQueries";
import type { DatasetVersion } from "../versions";
import { appliedFilters, sameSide, type AnalyticsAction, type AnalyticsViewState, type CompareSide, type Comparison, type SelectedBucket, type SideRole } from "./analyticsState";
import { groupLabel, metricLabel, reasonProse, reviewNote, statusState, valueText } from "./analyticsWords";
import { COMPARE_TRIGGER } from "./CompareTool";
import { sideName, versionSides } from "./compareSides";
import {
  OVERLAP_LABELS,
  OVERLAP_PARTS,
  ROLE_LABELS,
  assetsText,
  changeText,
  coverageText,
  denominatorText,
  overlapSelection,
  provenanceText,
  reasonOf,
  rowsOf,
  sideSelection,
  type CompareRow,
} from "./compareWords";
import { FOCUS_OUTLINE, PAST_THE_RING } from "./focusOutline";
import { LeavingButton } from "./LeavingButton";
import { metricTrigger } from "./metricTrigger";
import { ScoreAbout } from "./ScoreAbout";
import type { ComparisonRead } from "./useComparison";

const ROLES = ["baseline", "proposed"] as const satisfies readonly SideRole[];

/** Rows drawn at a time: an answer over labels can hold thousands. */
export const ROWS_SHOWN = 200;

interface PaneProps {
  readonly state: AnalyticsViewState;
  readonly dispatch: (action: AnalyticsAction) => void;
  readonly versions: readonly DatasetVersion[];
}

/* The sides ------------------------------------------------------------------------- */

const encoded = (side: CompareSide): string => `${side.kind}:${side.id}`;

export function CompareSides({ state, dispatch, versions, sides }: PaneProps & { readonly sides: Comparison }): JSX.Element {
  const first = useRef<HTMLButtonElement>(null);
  // Opening a comparison lands on its first choice, and ending one returns to its tool.
  useEffect(() => {
    // Held now: once another version is open, its own tool answers to the same id.
    const tool = document.getElementById(COMPARE_TRIGGER);
    first.current?.focus();
    return () => tool?.focus();
  }, []);

  return (
    <div role="group" aria-label="The two sides compared" className="flex flex-wrap items-end gap-3" data-testid="compare-sides">
      <SidePicker role="baseline" trigger={first} state={state} dispatch={dispatch} versions={versions} sides={sides} />
      <Button variant="ghost" size="icon-sm" className="mb-0.5" aria-label="Swap the sides" data-testid="compare-swap" onClick={() => dispatch({ type: "swapSides" })}>
        <ArrowLeftRight aria-hidden="true" strokeWidth={1.75} />
      </Button>
      <SidePicker role="proposed" state={state} dispatch={dispatch} versions={versions} sides={sides} />
      <Button variant="ghost" size="sm" className="ml-auto" data-testid="compare-end" onClick={() => dispatch({ type: "endCompare" })}>
        <X data-icon="inline-start" aria-hidden="true" className="size-3.5" />
        Stop comparing
      </Button>
    </div>
  );
}

function SidePicker({
  role,
  trigger,
  state,
  dispatch,
  versions,
  sides,
}: PaneProps & { readonly role: SideRole; readonly sides: Comparison; readonly trigger?: React.RefObject<HTMLButtonElement | null> }): JSX.Element {
  const other = sides[role === "baseline" ? "proposed" : "baseline"];
  const choices: readonly CompareSide[] = [
    ...versions.map((one): CompareSide => ({ kind: "version", id: one.id })),
    ...state.kept.map((one): CompareSide => ({ kind: "kept", id: one.token })),
  ];
  const id = `compare-${role}`;
  const name = (side: CompareSide): string => sideName(side, versions, state.kept) ?? "No longer here";
  return (
    <div className="flex min-w-40 flex-col gap-1.5">
      <label htmlFor={id} className="text-xs font-medium text-muted-foreground">
        {ROLE_LABELS[role]}
      </label>
      <Select
        value={encoded(sides[role])}
        onValueChange={(next) => {
          const side = choices.find((one) => encoded(one) === next);
          if (side !== undefined) dispatch({ type: "side", role, side });
        }}
      >
        <SelectTrigger ref={trigger} id={id} size="sm" className="w-52" data-testid={id}>
          <SelectValue>
            <span className="truncate" title={name(sides[role])}>
              {name(sides[role])}
            </span>
          </SelectValue>
        </SelectTrigger>
        <SelectContent>
          {choices.map((side, index) => (
            <SelectItem key={encoded(side)} value={encoded(side)} disabled={sameSide(side, other)} data-testid={`${id}-${side.kind}-${side.kind === "version" ? side.id : index - versions.length}`}>
              {name(side)}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

/* The answer ------------------------------------------------------------------------ */

export function CompareResult({ state, dispatch, versions, version, read }: PaneProps & { readonly version: DatasetVersion; readonly read: ComparisonRead }): JSX.Element {
  const { query, data, asked } = read;
  if (!asked) {
    return <EmptyState size="compact" className="flex-none" data-testid="compare-gone" icon={<ChartColumn aria-hidden="true" className="size-5" />} title="A side is no longer here." description="Choose another side above to go on comparing." />;
  }
  if (query.isError) return <Refused state={state} dispatch={dispatch} versions={versions} version={version} error={query.error} onRetry={() => void query.refetch()} />;
  if (data === undefined) return <LoadingState rows={6} label="Measuring both sides" />;
  const busy = query.isPlaceholderData;
  const measured = [data.proposed, data.baseline].find((one) => one.status === "available");
  const note = measured === undefined ? null : reviewNote(measured);
  return (
    <div className={cn("flex flex-col gap-4 transition-opacity", busy && "opacity-60")} aria-busy={busy} data-testid="compare-result">
      <Reasons data={data} />
      <SidesSummary data={data} onRetry={() => void query.refetch()} />
      <Overlap data={data} busy={busy} state={state} dispatch={dispatch} />
      <Rows key={JSON.stringify([data.metric, data.proposed.group_by, state.filters])} data={data} busy={busy} state={state} dispatch={dispatch} />
      {note !== null && <p className="text-xs text-pretty text-muted-foreground">{note}</p>}
      {measured !== undefined && <ScoreAbout result={measured} />}
    </div>
  );
}

/** A kept bar's token dies with the evidence it was read from; asking again cannot bring it back. */
function Refused({ state, dispatch, versions, version, error, onRetry }: PaneProps & { readonly version: DatasetVersion; readonly error: Error; readonly onRetry: () => void }): JSX.Element {
  const { code } = asApiError(error);
  const onKept = state.compare !== null && ROLES.some((role) => state.compare?.[role].kind === "kept");
  if (!onKept || (code !== "ANALYTICS_SELECTION_STALE" && code !== "ANALYTICS_TOKEN_INVALID")) {
    return <ErrorState message={refusalProse(error)} onRetry={onRetry} />;
  }
  const whole = versionSides(version, versions);
  return (
    <div className="flex flex-col items-start gap-2 rounded-md border border-border/70 p-3 text-sm" data-testid="compare-stale">
      <p className="text-pretty">A selection being compared was read from the dataset as it was before, so it can no longer be used. Choose another side above, or select its bar again and compare that.</p>
      <Button
        variant="outline"
        size="sm"
        data-testid="compare-forget"
        onClick={() => {
          document.getElementById("compare-baseline")?.focus();
          dispatch({ type: "forgetKept", sides: whole });
        }}
      >
        {whole === null ? "Drop the selection and stop comparing" : "Drop the selection and compare whole versions"}
      </Button>
    </div>
  );
}

function Reasons({ data }: { readonly data: AnalyticsComparison }): JSX.Element | null {
  if (data.compatible) return null;
  return (
    <Alert data-testid="compare-incompatible">
      <AlertTitle>
        <span className="flex items-center gap-2">
          <TriangleAlert aria-hidden="true" className="size-4 shrink-0" />
          These sides do not compare, so no change is given.
        </span>
      </AlertTitle>
      <AlertDescription>
        <ul className="flex flex-col gap-1.5">
          {data.incompatibilities.map(reasonOf).map((one) => (
            <li key={`${one.field}:${one.values ?? ""}`} data-testid={`compare-reason-${one.field}`}>
              <span className="text-foreground">{one.prose}</span>
              {one.values !== null && <span className="block text-xs break-words">{one.values}</span>}
            </li>
          ))}
        </ul>
      </AlertDescription>
    </Alert>
  );
}

function SideHeads(): JSX.Element {
  return (
    <>
      {ROLES.map((role) => (
        <th key={role} scope="col" className={cn(TABLE_HEAD, "text-end")}>
          {ROLE_LABELS[role]}
        </th>
      ))}
    </>
  );
}

const SUMMARY: readonly { readonly name: string; readonly term: string; readonly text: (result: AnalyticsResult) => string | null }[] = [
  { name: "counted", term: "Counted", text: ({ selection }) => (selection === null ? null : assetsText(selection.assets)) },
  { name: "coverage", term: "Coverage", text: coverageText },
  { name: "denominators", term: "Out of", text: denominatorText },
  { name: "provenance", term: "Measured by", text: provenanceText },
];

function SidesSummary({ data, onRetry }: { readonly data: AnalyticsComparison; readonly onRetry: () => void }): JSX.Element {
  return (
    <div className="flex flex-col items-start gap-2">
      <NativeTable aria-label="What each side answered" className="table-fixed text-xs" data-testid="compare-summary">
        <thead className={TABLE_BAND}>
          <tr>
            <th scope="col" className={cn(TABLE_HEAD, "w-28")}>
              <span className="sr-only">Fact</span>
            </th>
            <SideHeads />
          </tr>
        </thead>
        <tbody>
          <tr className={TABLE_ROW}>
            <th scope="row" className={TABLE_HEAD}>Status</th>
            {ROLES.map((role) => (
              <td key={role} className={cn(TABLE_CELL, "text-end whitespace-normal")} data-testid={`compare-status-${role}`}>
                <StateChip state={statusState(data[role])} />
                {data[role].reason !== null && <span className="block text-pretty text-muted-foreground">{reasonProse(data[role].reason)}</span>}
              </td>
            ))}
          </tr>
          {SUMMARY.map(({ name, term, text }) => (
            <tr key={name} className={TABLE_ROW}>
              <th scope="row" className={TABLE_HEAD}>{term}</th>
              {ROLES.map((role) => (
                <td key={role} className={cn(TABLE_CELL, "text-end break-words whitespace-normal tabular-nums")} data-testid={`compare-${name}-${role}`}>
                  {text(data[role]) ?? <Dash means="not given" />}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </NativeTable>
      {ROLES.some((role) => data[role].status === "stale") && (
        <LeavingButton variant="outline" size="sm" fallback={metricTrigger} onClick={onRetry} data-testid="compare-measure-again">
          Measure again
        </LeavingButton>
      )}
    </div>
  );
}

function Overlap({ data, busy, ...pick }: Omit<PaneProps, "versions"> & { readonly data: AnalyticsComparison; readonly busy: boolean }): JSX.Element {
  return (
    <div className="flex flex-col gap-1.5">
      <h3 className="text-xs font-medium text-muted-foreground">Assets on each side, whatever the filters</h3>
      <ul className="grid grid-cols-1 gap-2 sm:grid-cols-3" data-testid="compare-overlap">
        {OVERLAP_PARTS.map((part) => (
          <li key={part}>
            <SelectionButton {...pick} busy={busy} selection={overlapSelection(data, part)} name={`${OVERLAP_LABELS[part]}: ${assetsText(data.overlap[part].assets)}`} testId={`compare-overlap-${part}`} className="flex-col items-start ring-1 ring-border">
              <span className="font-medium tabular-nums">{formatCount(data.overlap[part].assets)}</span>
              <span className="text-xs text-muted-foreground group-aria-pressed/pick:text-foreground">{OVERLAP_LABELS[part]}</span>
            </SelectionButton>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Rows({ data, busy, state, dispatch }: Omit<PaneProps, "versions"> & { readonly data: AnalyticsComparison; readonly busy: boolean }): JSX.Element | null {
  const [shown, setShown] = useState(ROWS_SHOWN);
  const body = useRef<HTMLTableSectionElement>(null);
  const added = useRef<number | null>(null);
  const captionId = useId();
  // The button leaves with the last rows, so the focus goes to the first of those it brought.
  useEffect(() => {
    if (added.current === null) return;
    body.current?.rows[added.current]?.querySelector("button")?.focus();
    added.current = null;
  }, [shown]);

  const rows = rowsOf(data);
  if (rows.every(({ delta }) => !delta.baseline && !delta.proposed)) return <Nothing data={data} state={state} dispatch={dispatch} />;
  const grouping = data.proposed.group_by ?? data.baseline.group_by;
  const unit = data.proposed.unit ?? data.baseline.unit;
  const title = `${metricLabel(data.metric)}${unit === null ? "" : ` · in ${unit}`}`;
  const drawn = rows.slice(0, shown);
  return (
    <div className="flex flex-col items-start gap-2">
      <p id={captionId} className="text-xs text-muted-foreground">
        {title}. Change is proposed less baseline; a dash is not a zero. Select a value to see the assets behind it.
      </p>
      <NativeTable aria-label={title} aria-describedby={captionId} data-testid="compare-table">
        <thead className={TABLE_BAND}>
          <tr>
            <th scope="col" className={TABLE_HEAD}>{grouping === null ? "Counted" : groupLabel(grouping)}</th>
            <SideHeads />
            <th scope="col" className={cn(TABLE_HEAD, "text-end")}>
              Change
            </th>
          </tr>
        </thead>
        <tbody ref={body}>
          {drawn.map((row, index) => (
            <tr key={row.id} className={TABLE_ROW} data-testid={`compare-row-${index}`}>
              <th scope="row" className={cn(TABLE_HEAD, "h-auto whitespace-normal text-foreground")}>
                {row.label}
              </th>
              {ROLES.map((role) => (
                <td key={role} className={cn(TABLE_CELL, "text-end")} data-testid={`compare-${role}-${index}`}>
                  <SideValue result={data[role]} role={role} row={row} busy={busy} state={state} dispatch={dispatch} />
                </td>
              ))}
              <td className={cn(TABLE_CELL, "text-end font-medium tabular-nums")} data-testid={`compare-change-${index}`}>
                {row.delta.delta === null ? <Dash means="no change given" /> : changeText(row.delta.delta)}
              </td>
            </tr>
          ))}
        </tbody>
      </NativeTable>
      {rows.length > shown && (
        <div className="flex items-center gap-3 text-xs text-muted-foreground tabular-nums">
          <span>
            {formatCount(shown)} of {formatCount(rows.length)} rows
          </span>
          <Button
            variant="outline"
            size="sm"
            data-testid="compare-more"
            onClick={() => {
              added.current = shown;
              setShown(shown + ROWS_SHOWN);
            }}
          >
            Show more
          </Button>
        </div>
      )}
    </div>
  );
}

function Nothing({ data, state, dispatch }: Omit<PaneProps, "versions"> & { readonly data: AnalyticsComparison }): JSX.Element | null {
  // A side without an answer says so in the summary: nothing there was counted to be nothing.
  const answered = ROLES.filter((role) => data[role].status === "available");
  if (answered.length === 0) return null;
  const where = answered.length === 2 ? "either side" : "the side that was measured";
  const filtered = appliedFilters(state.filters) > 0;
  return (
    <EmptyState
      size="compact"
      art="dataset"
      className="flex-none"
      data-testid="compare-empty"
      title={`Nothing counted on ${where}.`}
      description={filtered ? `Nothing on ${where} matches these filters.` : `Nothing on ${where} carries what this measures.`}
      {...(filtered
        ? {
            action: (
              <LeavingButton variant="outline" size="sm" fallback={metricTrigger} onClick={() => dispatch({ type: "clearFilters" })} data-testid="compare-empty-clear">
                Clear filters
              </LeavingButton>
            ),
          }
        : {})}
    />
  );
}

function SideValue({ result, role, row, ...pick }: Omit<PaneProps, "versions"> & { readonly result: AnalyticsResult; readonly role: SideRole; readonly row: CompareRow; readonly busy: boolean }): JSX.Element {
  const value = row.delta[role];
  const bucket = row.buckets[role];
  if (value === null) return <Dash means="not counted on this side" />;
  if (bucket === undefined) return <span className="tabular-nums">{valueText(value)}</span>;
  const selection = sideSelection(result, role, bucket);
  return (
    <SelectionButton {...pick} selection={selection} name={`${selection.label}: ${valueText(value)}, ${assetsText(bucket.assets)}`} testId={`compare-press-${role}`} className="ml-auto w-auto justify-end">
      <span className="font-medium tabular-nums">{valueText(value)}</span>
    </SelectionButton>
  );
}

/** A count that shows its assets in the gallery: pressed again, or Escape, puts them away. */
function SelectionButton({
  selection,
  name,
  testId,
  busy,
  className,
  state,
  dispatch,
  children,
}: Omit<PaneProps, "versions"> & {
  readonly selection: SelectedBucket;
  readonly name: string;
  readonly testId: string;
  /** The answer on screen is another question's, so its tokens are not to be followed. */
  readonly busy: boolean;
  readonly className?: string;
  readonly children: ReactNode;
}): JSX.Element {
  const selected = state.bucket?.id === selection.id;
  return (
    <button
      type="button"
      aria-pressed={selected}
      aria-label={name}
      disabled={busy}
      data-testid={testId}
      onClick={() => dispatch({ type: "bucket", bucket: selection })}
      onKeyDown={(event) => {
        if (event.key !== "Escape" || state.bucket === null) return;
        event.preventDefault();
        dispatch({ type: "bucket", bucket: null });
      }}
      className={cn(
        "group/pick flex w-full cursor-pointer gap-0.5 rounded-md px-2 py-1 text-left text-sm hover:bg-muted/50 disabled:cursor-default",
        FOCUS_OUTLINE,
        className,
        selected && ["bg-muted ring-2 ring-foreground", PAST_THE_RING],
      )}
    >
      {children}
    </button>
  );
}

function Dash({ means }: { readonly means: string }): JSX.Element {
  return (
    <>
      <span aria-hidden="true" className="text-muted-foreground">
        —
      </span>
      <span className="sr-only">{means}</span>
    </>
  );
}

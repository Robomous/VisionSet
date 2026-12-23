/**
 * One saved view: what it measures, for which version, how current its result
 * is, and what it holds. Reading it computes nothing; Run and Freeze do, on a
 * press, and each keeps the earlier revisions.
 */

import { useRef, useState, type JSX, type ReactNode } from "react";

import { Button, Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle, FieldError } from "@robomous/ui-core";

import { asApiError } from "../../../data/errors";
import { refusalProse } from "../../../data/refusals";
import { formatWhen } from "../../../lib/format";
import { ErrorState, LoadingState } from "../../../patterns/AsyncStates";
import { focusQuietly } from "../../../patterns/iconFocus";
import { StateChip } from "../../../patterns/StateChip";
import { VIEW_ITEMS_PAGE, useComputeCurationView, useCurationView, useDeleteCurationView, type CurationItemStatus, type CurationSpec, type CurationViewDetail } from "../../curationViewQueries";
import type { AnalyticsViewState } from "./analyticsState";
import { reasonProse } from "./analyticsWords";
import { SavedViewItems } from "./SavedViewItems";
import { computedWords, coverageWords, evidenceWords, freshnessState, freshnessWords, openingOf, specWords, type Reach } from "./savedViewWords";
import { useOnePress } from "./useOnePress";

export interface SavedViewHost {
  readonly projectId: string;
  readonly reach: (scope: CurationSpec["scope"]) => Reach;
  readonly onOpenView: (version: string, state: AnalyticsViewState) => void;
  readonly onSaid: (words: string) => void;
}

export function SavedViewDetail({ name, onDeleted, ...host }: SavedViewHost & { readonly name: string; readonly onDeleted: () => void }): JSX.Element {
  const [filter, setFilter] = useState<CurationItemStatus | null>(null);
  const [offset, setOffset] = useState(0);
  const query = useCurationView(host.projectId, name, filter, offset);
  const detail = query.data;
  // The last item of the last page was marked out of the filter: step back to a page that holds some.
  if (detail !== undefined && !query.isPlaceholderData && offset > 0 && offset >= detail.total) setOffset(Math.max(0, Math.ceil(detail.total / VIEW_ITEMS_PAGE) - 1) * VIEW_ITEMS_PAGE);

  if (detail === undefined) {
    return query.isError ? <ErrorState message={refusalProse(query.error)} onRetry={() => void query.refetch()} /> : <LoadingState rows={6} label="Loading the saved view" />;
  }
  return (
    <div className="flex flex-col gap-6" data-testid="saved-view-detail">
      {query.isError && <ErrorState message={refusalProse(query.error)} onRetry={() => void query.refetch()} />}
      <Facts detail={detail} reach={host.reach} />
      <Actions detail={detail} {...host} onDeleted={onDeleted} />
      {detail.revision.evidence !== null && (
        <SavedViewItems
          projectId={host.projectId}
          detail={detail}
          busy={query.isPlaceholderData}
          filter={filter}
          offset={offset}
          onFilter={(next) => {
            setFilter(next);
            setOffset(0);
          }}
          onPage={setOffset}
          onSaid={host.onSaid}
        />
      )}
    </div>
  );
}

function Fact({ label, testId, children }: { readonly label: string; readonly testId?: string; readonly children: ReactNode }): JSX.Element {
  return (
    <div className="flex gap-3">
      <dt className="w-24 shrink-0 text-muted-foreground">{label}</dt>
      <dd className="min-w-0 flex-1 break-words" data-testid={testId}>
        {children}
      </dd>
    </div>
  );
}

function Facts({ detail, reach }: { readonly detail: CurationViewDetail; readonly reach: SavedViewHost["reach"] }): JSX.Element {
  const { revision } = detail;
  const coverage = coverageWords(detail);
  const evidence = evidenceWords(detail);
  const at = reach(revision.spec.scope);
  return (
    <dl className="flex flex-col gap-2 text-sm">
      <Fact label="Measures" testId="saved-view-measures">
        {specWords(revision.spec)}
      </Fact>
      <Fact label="Version" testId="saved-view-version">
        {at.title}
      </Fact>
      <Fact label="Result" testId="saved-view-result">
        {revision.mode === "frozen" ? "Frozen" : "Runs on request"} · revision {revision.number}, {formatWhen(revision.created_at)}
      </Fact>
      <Fact label="Evidence" testId="saved-view-evidence">
        <StateChip state={freshnessState(detail)} testId="saved-view-freshness" />
        <p className="mt-1 text-xs text-pretty text-muted-foreground">{freshnessWords(detail)}</p>
        {evidence.length > 0 && (
          <ul className="mt-1 text-xs text-muted-foreground">
            {evidence.map((one) => (
              <li key={one.component}>{one.words}</li>
            ))}
          </ul>
        )}
      </Fact>
      {coverage !== null && (
        <Fact label="Coverage" testId="saved-view-coverage">
          {coverage}
        </Fact>
      )}
    </dl>
  );
}

function Actions({ projectId, detail, reach, onOpenView, onSaid, onDeleted }: SavedViewHost & { readonly detail: CurationViewDetail; readonly onDeleted: () => void }): JSX.Element {
  const { view, revision } = detail;
  const compute = useComputeCurationView(projectId, view.name);
  const once = useOnePress();
  const [deleting, setDeleting] = useState(false);
  const remove = useRef<HTMLButtonElement>(null);
  const opening = openingOf(detail, reach(revision.spec.scope));

  function press(how: Compute): void {
    once((settled) => compute.mutate(how, { onSuccess: (state) => onSaid(computedWords(how, state)), onSettled: settled }));
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          data-testid="saved-view-open"
          disabled={opening.blocked !== null}
          aria-describedby={opening.blocked === null ? undefined : "saved-view-withheld"}
          onClick={() => {
            if (opening.blocked === null) onOpenView(opening.version, opening.state);
          }}
        >
          Open in Analytics
        </Button>
        <ComputeButtons detail={detail} pending={compute.isPending ? compute.variables : null} onPress={press} />
        <Button ref={remove} variant="ghost" size="sm" className="ml-auto text-destructive" data-testid="saved-view-delete" onClick={() => setDeleting(true)}>
          Delete
        </Button>
      </div>
      {opening.blocked !== null && (
        <p id="saved-view-withheld" className="text-xs text-pretty text-muted-foreground" data-testid="saved-view-withheld">
          Open: {opening.blocked}
        </p>
      )}
      {revision.mode === "frozen" && (
        <p id="saved-view-frozen" className="text-xs text-pretty text-muted-foreground" data-testid="saved-view-frozen">
          Run: a frozen result is not run again. Freeze it again to replace it; this revision is kept.
        </p>
      )}
      {compute.isError && (
        <FieldError data-testid="saved-view-compute-error">
          {reasonProse(refusalProse(compute.error))}
          {asApiError(compute.error).code === "STALE_WRITE" && " Nothing was stored."}
        </FieldError>
      )}
      {deleting && <DeleteViewDialog projectId={projectId} name={view.name} returnFocus={() => remove.current} onClose={() => setDeleting(false)} onDeleted={onDeleted} />}
    </div>
  );
}

type Compute = "run" | "freeze";

function ComputeButtons({ detail: { revision }, pending, onPress }: { readonly detail: CurationViewDetail; readonly pending: Compute | null; readonly onPress: (how: Compute) => void }): JSX.Element {
  const frozen = revision.mode === "frozen";
  const run = revision.evidence === null ? "Run" : "Run again";
  // Busy, never disabled: a disabled button would drop the focus of the person who pressed it.
  const busy = { variant: "outline", size: "sm", className: "aria-disabled:opacity-50", "aria-disabled": pending !== null || undefined } as const;
  return (
    <>
      <Button {...busy} data-testid="saved-view-run" disabled={frozen} aria-describedby={frozen ? "saved-view-frozen" : undefined} onClick={() => onPress("run")}>
        {pending === "run" ? "Running…" : run}
      </Button>
      <Button {...busy} data-testid="saved-view-freeze" onClick={() => onPress("freeze")}>
        {pending === "freeze" ? "Freezing…" : frozen ? "Freeze again" : "Freeze"}
      </Button>
    </>
  );
}

function DeleteViewDialog({ projectId, name, returnFocus, onClose, onDeleted }: { readonly projectId: string; readonly name: string; readonly returnFocus: () => HTMLElement | null; readonly onClose: () => void; readonly onDeleted: () => void }): JSX.Element {
  const remove = useDeleteCurationView(projectId);
  const once = useOnePress();
  return (
    <Dialog open onOpenChange={(next) => !next && onClose()}>
      <DialogContent
        data-testid="delete-view-dialog"
        // Radix gives the focus back to a DialogTrigger only, and this dialog has none.
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          const back = returnFocus();
          if (back !== null) focusQuietly(back);
        }}
      >
        <DialogTitle>Delete {name}?</DialogTitle>
        <DialogDescription>
          This deletes the saved view, every revision of it and the review statuses kept on it. Nothing it names is deleted: the assets, their labels, the dataset and its releases stay as they are.
        </DialogDescription>
        {remove.isError && <FieldError data-testid="delete-view-error">{refusalProse(remove.error)}</FieldError>}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="destructive" data-testid="delete-view-submit" disabled={remove.isPending} onClick={() => once((settled) => remove.mutate(name, { onSuccess: onDeleted, onSettled: settled }))}>
            {remove.isPending ? "Deleting…" : "Delete view"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

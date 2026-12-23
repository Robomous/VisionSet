/**
 * What a saved view holds, a page at a time, and where each item stands in a
 * person's review. The status is the view's own: setting it writes nothing else.
 */

import { useEffect, useRef, useState, type JSX, type RefObject } from "react";

import { Button, FieldError } from "@robomous/ui-core";

import { refusalProse } from "../../../data/refusals";
import { formatCount } from "../../../lib/format";
import { Segmented } from "../../../patterns/Segmented";
import { AssetThumbnail } from "../../AssetThumbnail";
import { useProjectAsset } from "../../analyticsQueries";
import { VIEW_ITEMS_PAGE, useSetCurationItemStatus, type CurationItem, type CurationItemStatus, type CurationViewDetail } from "../../curationViewQueries";
import { trunkAssetLabel } from "../../datasetAsset";
import { ITEM_STATUSES, ITEM_STATUS_LABELS, groupWords } from "./savedViewWords";
import { useOnePress } from "./useOnePress";

export interface SavedViewItemsProps {
  readonly projectId: string;
  readonly detail: CurationViewDetail;
  readonly busy: boolean;
  readonly filter: CurationItemStatus | null;
  readonly offset: number;
  readonly onFilter: (next: CurationItemStatus | null) => void;
  readonly onPage: (offset: number) => void;
  readonly onSaid: (words: string) => void;
}

const statusOptions = ITEM_STATUSES.map((value) => ({ value, label: ITEM_STATUS_LABELS[value], testId: `item-status-${value}` }));

export function SavedViewItems({ projectId, detail, busy, filter, offset, onFilter, onPage, onSaid }: SavedViewItemsProps): JSX.Element {
  const list = useRef<HTMLUListElement>(null);
  const marked = useFocusAfterMark(list, detail.items);
  const all = Object.values(detail.counts).reduce((sum, one) => sum + one, 0);
  const shownTo = Math.min(offset + detail.items.length, detail.total);
  return (
    <section aria-label="Items" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-sm font-semibold tracking-tight">Items</h3>
        <Segmented<CurationItemStatus | "all">
          label="Show items"
          value={filter ?? "all"}
          onChange={(next) => onFilter(next === "all" ? null : next)}
          testId="saved-view-filter"
          options={[
            { value: "all", label: `All ${formatCount(all)}`, testId: "saved-view-filter-all" },
            ...ITEM_STATUSES.map((value) => ({ value, label: `${ITEM_STATUS_LABELS[value]} ${formatCount(detail.counts[value] ?? 0)}`, testId: `saved-view-filter-${value}` })),
          ]}
        />
      </div>
      <p className="text-xs text-pretty text-muted-foreground">A status is kept on this view only. It changes no label, asset, job or release.</p>
      {detail.items.length === 0 ? (
        <p className="text-sm text-muted-foreground" data-testid="saved-view-no-items">
          {all === 0 ? "It found nothing." : `No item is ${filter === null ? "here" : ITEM_STATUS_LABELS[filter].toLowerCase()}.`}
        </p>
      ) : (
        <ul ref={list} aria-label="Items" aria-busy={busy} className="flex flex-col divide-y divide-border/70 border-y border-border/70" data-testid="saved-view-items">
          {detail.items.map((item, at) => (
            <ItemRow key={item.key} projectId={projectId} view={detail.view.name} revision={detail.revision.number} item={item} onMark={() => marked(item.key, at)} onSaid={onSaid} />
          ))}
        </ul>
      )}
      {(offset > 0 || detail.total > shownTo) && (
        <div className="flex items-center gap-2">
          <span className="mr-auto text-xs text-muted-foreground tabular-nums">
            {formatCount(offset + 1)}&ndash;{formatCount(shownTo)} of {formatCount(detail.total)}
          </span>
          <Button variant="outline" size="sm" data-testid="saved-view-previous" className="aria-disabled:opacity-50" aria-disabled={offset === 0 || undefined} onClick={() => offset > 0 && onPage(Math.max(0, offset - VIEW_ITEMS_PAGE))}>
            Previous
          </Button>
          <Button variant="outline" size="sm" data-testid="saved-view-next" className="aria-disabled:opacity-50" aria-disabled={shownTo >= detail.total || undefined} onClick={() => shownTo < detail.total && onPage(offset + VIEW_ITEMS_PAGE)}>
            Next
          </Button>
        </div>
      )}
    </section>
  );
}

/** An item marked out of the filter shown leaves the list; the focus goes to the one that took its place. */
function useFocusAfterMark(list: RefObject<HTMLUListElement | null>, items: readonly CurationItem[]): (key: string, at: number) => void {
  const last = useRef<{ readonly key: string; readonly at: number } | null>(null);
  useEffect(() => {
    const mark = last.current;
    if (mark === null || items.some((one) => one.key === mark.key)) return;
    last.current = null;
    // Paged or run away instead: the focus is already on what the person pressed.
    if (document.activeElement !== document.body) return;
    const rows = list.current?.children;
    const row = rows?.[Math.min(mark.at, rows.length - 1)];
    row?.querySelector<HTMLElement>('[role="radio"][data-state="on"]')?.focus();
  }, [items, list]);
  return (key, at) => {
    last.current = { key, at };
  };
}

function ItemRow({
  projectId,
  view,
  revision,
  item,
  onMark,
  onSaid,
}: {
  readonly projectId: string;
  readonly view: string;
  readonly revision: number;
  readonly item: CurationItem;
  readonly onMark: () => void;
  readonly onSaid: (words: string) => void;
}): JSX.Element {
  const asset = useProjectAsset(projectId, item.asset_id);
  const mark = useSetCurationItemStatus(projectId, view);
  const once = useOnePress();
  const [failed, setFailed] = useState<Error | null>(null);
  const label = asset.data === undefined ? `asset ${item.asset_id.slice(0, 8)}` : trunkAssetLabel(asset.data);
  const about = [item.group === null ? null : groupWords(item.group), item.score === null ? null : `score ${item.score.toLocaleString(undefined, { maximumFractionDigits: 3 })}`].filter((one) => one !== null);

  function set(status: CurationItemStatus): void {
    once((settled) => {
      onMark();
      setFailed(null);
      mark.mutate(
        { key: item.key, status, revision },
        { onSuccess: () => onSaid(`Marked ${label} ${ITEM_STATUS_LABELS[status].toLowerCase()}.`), onError: setFailed, onSettled: settled },
      );
    });
  }

  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-1.5 py-2" data-testid={`saved-item-${item.key}`}>
      <span className="vs-image-outline relative block aspect-[4/3] w-16 shrink-0 overflow-hidden rounded-md bg-stage">
        {asset.data !== undefined && <AssetThumbnail projectId={projectId} assetId={item.asset_id} thumbnailHash={asset.data.thumbnail_hash} alt="" className="size-full object-cover" />}
      </span>
      <span className="flex min-w-24 flex-1 flex-col">
        <span className="truncate font-mono text-xs">{label}</span>
        {about.length > 0 && <span className="truncate text-xs text-muted-foreground">{about.join(" · ")}</span>}
      </span>
      <Segmented<CurationItemStatus> label={`Review status of ${label}`} value={mark.isPending ? mark.variables.status : item.status} onChange={set} options={statusOptions} />
      {failed !== null && (
        <FieldError className="basis-full" data-testid="item-status-error">
          {refusalProse(failed)}
        </FieldError>
      )}
    </li>
  );
}

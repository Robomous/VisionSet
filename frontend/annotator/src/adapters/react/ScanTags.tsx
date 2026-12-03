/**
 * The tags on a scan view: every visible cuboid and 3D polyline wears the
 * picture's tag — the neutral chip with the class's dot, its name and the panel's
 * number, tied to the label by a leader (`tagStyle.ts`) — laid out by the
 * picture's own `layoutTags`, so chips give way to each other, compact to their
 * number and climb their leader when crowded the same way.
 *
 * ## Following the camera without a render a frame
 *
 * On a picture a pan or zoom is one transform on the stage; on a scan an orbit
 * moves every tag differently, and the layout changes with it. So positions are
 * written, not rendered: the host calls `update(view)` from the camera's own
 * change (the same frame the view draws in), which projects every label, runs
 * the layout and writes each chip's and each leader's `transform` straight onto
 * its element. React hears about a camera frame only when a **decision** changed
 * — a chip that compacted, climbed, went under or left the view — compared as one
 * string, so an orbit that moves tags without changing what they say commits
 * nothing. The layer is `memo`'d over props that hold still during an orbit (the
 * labels, the selection), so the host re-rendering for its own reasons costs it
 * nothing.
 *
 * Drawn inert and `aria-hidden`, as the picture's tags are: the panel's rows say
 * the same things, with their controls. A chip still selects its label: the
 * stage asks `chipAt` — the rectangles this placement wrote, never the DOM —
 * before the view hears a press, so the view's canvas stays the press's target.
 */

import { memo, useCallback, useImperativeHandle, useLayoutEffect, useRef, useState, type JSX, type RefObject } from "react";

import type { ScanFrame } from "../../core/pointcloud/frame";
import type { ScanDocument } from "../../core/pointcloud/edit/scanDocument";
import { scanGripRects, scanTagRequests, type ScanTagLabel, type ScanTagView } from "./scanTagFacts";
import { LeaderParts, ObjectChipParts } from "./TagChip";
import { TAG_PX } from "./tagFacts";
import type { PlacedTag } from "./tagFacts";
import { layoutTags, leaderPx, leaderRect, tagRect, type ScreenRect, type TagPlacement, type TagRequest } from "./tagLayout";
import { chipStyle } from "./tagStyle";

export type { ScanTagLabel } from "./scanTagFacts";

export interface ScanTagsHandle {
  /** Place every tag for this camera; called from the view's camera change. */
  update(view: ScanTagView): void;
  /**
   * The label whose chip is drawn under a point of the view, in the view's CSS
   * pixels, or `null` — read off the rectangles the last placement wrote, never
   * the DOM. The last drawn wins, as on screen.
   */
  chipAt(point: readonly [number, number]): string | null;
}

export interface ScanTagsProps {
  /** The labels to tag, already without the hidden ones and the one being dragged. */
  readonly labels: readonly ScanTagLabel[];
  readonly frame: ScanFrame;
  readonly selection: ReadonlySet<string>;
  readonly handle: RefObject<ScanTagsHandle | null>;
  /** The label whose chip (or body) is under the pointer: its chip is drawn whole. */
  readonly hotId?: string | null;
  /** The document the selected label's grips are read from, so no chip covers one. Absent, none is kept clear. */
  readonly document?: ScanDocument | null;
  /**
   * Every chip and leader the placement just wrote, after each placement — what
   * the selected label's bar keeps clear of. Called every camera frame, so a host
   * keeps it only when it changed. Keep the callback stable.
   */
  readonly onPlaced?: (tags: readonly PlacedTag[]) => void;
}

/** What each tag says and where it hangs from, by id: React's half of a placement. */
type Decisions = ReadonlyMap<string, TagPlacement>;

const NONE: Decisions = new Map();

function signature(decisions: Decisions): string {
  let out = "";
  for (const [id, one] of decisions) out += `${id}:${one.side}${one.compact ? "c" : ""}${one.step};`;
  return out;
}

/** The corner a placement's leader meets, in the view's pixels. */
function cornerOf(request: TagRequest, placement: TagPlacement): readonly [number, number] {
  if (placement.side !== "below") return request.anchor;
  return request.under ?? [request.box.x, request.box.y + request.box.h];
}

interface Nodes {
  chip?: HTMLSpanElement;
  leader?: HTMLSpanElement;
}

export const ScanTags = memo(function ScanTags({ labels, frame, selection, handle, hotId = null, document = null, onPlaced }: ScanTagsProps): JSX.Element {
  const [decisions, setDecisions] = useState<Decisions>(NONE);
  // The signature of no decisions at all: the empty string.
  const decided = useRef("");
  const nodes = useRef(new Map<string, Nodes>());
  const lastView = useRef<ScanTagView | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const counts = useRef({ updates: 0, commits: 0 });
  // Every chip's rectangle as the last placement wrote it, in drawing order.
  const placedChips = useRef<readonly { readonly id: string; readonly rect: ScreenRect }[]>([]);

  const place = useCallback(
    (view: ScanTagView): void => {
      const requests = scanTagRequests(labels, frame, view, selection);
      const keepClear = document === null ? [] : scanGripRects(document, selection, frame, view);
      const placements = layoutTags(requests, view.viewport.width, view.viewport.height, keepClear);
      const chips: { readonly id: string; readonly rect: ScreenRect }[] = [];
      const placed: PlacedTag[] = [];
      for (const request of requests) {
        const element = nodes.current.get(request.id);
        const placement = placements.get(request.id);
        if (element === undefined || placement === undefined) continue;
        const rect = tagRect(request, placement, view.viewport.width);
        chips.push({ id: request.id, rect });
        placed.push({ id: request.id, chip: rect, leader: leaderRect(request, placement) });
        const [cx, cy] = cornerOf(request, placement);
        if (element.chip !== undefined) element.chip.style.transform = `translate(${Math.round(rect.x)}px, ${Math.round(rect.y)}px)`;
        if (element.leader !== undefined) element.leader.style.transform = `translate(${Math.round(cx)}px, ${Math.round(cy)}px)`;
      }
      placedChips.current = chips;
      onPlaced?.(placed);
      counts.current.updates += 1;
      if (root.current !== null) root.current.dataset["updates"] = String(counts.current.updates);
      const next = signature(placements);
      if (next !== decided.current) {
        decided.current = next;
        setDecisions(placements);
      }
    },
    [labels, frame, selection, document, onPlaced],
  );

  useImperativeHandle(
    handle,
    () => ({
      update: (view) => {
        lastView.current = view;
        place(view);
      },
      chipAt: ([x, y]) => {
        const chips = placedChips.current;
        for (let index = chips.length - 1; index >= 0; index -= 1) {
          const { id, rect } = chips[index]!;
          if (x >= rect.x && x <= rect.x + rect.w && y >= rect.y && y <= rect.y + rect.h) return id;
        }
        return null;
      },
    }),
    [place],
  );

  // After a commit — new labels, new decisions — the elements are new or changed: place them again.
  useLayoutEffect(() => {
    counts.current.commits += 1;
    if (root.current !== null) root.current.dataset["commits"] = String(counts.current.commits);
    if (lastView.current !== null) place(lastView.current);
  });

  const byId = new Map(labels.map((label) => [label.id, label]));
  const nodeFor = (id: string, part: keyof Nodes) => (element: HTMLSpanElement | null) => {
    const held = nodes.current.get(id) ?? {};
    if (element === null) delete held[part];
    else held[part] = element;
    if (held.chip === undefined && held.leader === undefined) nodes.current.delete(id);
    else nodes.current.set(id, held);
  };
  return (
    <div ref={root} data-testid="scan-tag-layer" aria-hidden="true" style={{ position: "absolute", inset: 0, pointerEvents: "none", overflow: "hidden" }}>
      {/* Every leader, then every chip: a leader that climbs past a neighbour's chip runs behind it. */}
      {[...decisions].map(([id, placement]) => {
        const label = byId.get(id);
        if (label === undefined) return null;
        return (
          <ScanLeader key={id} color={label.color} placement={placement} strong={selection.has(id) || hotId === id} nodeRef={nodeFor(id, "leader")} />
        );
      })}
      {[...decisions].map(([id, placement]) => {
        const label = byId.get(id);
        if (label === undefined) return null;
        return <ScanChip key={id} label={label} placement={placement} strong={selection.has(id) || hotId === id} nodeRef={nodeFor(id, "chip")} />;
      })}
    </div>
  );
});

/** One tag's leader and dot, its position written by the layer. */
function ScanLeader({
  color,
  placement,
  strong,
  nodeRef,
}: {
  readonly color: string;
  readonly placement: TagPlacement;
  readonly strong: boolean;
  readonly nodeRef: (element: HTMLSpanElement | null) => void;
}): JSX.Element {
  return (
    <span ref={nodeRef} data-testid="scan-tag-leader" style={{ position: "absolute", left: 0, top: 0, width: 0, height: 0 }}>
      <LeaderParts color={color} run={leaderPx(placement, TAG_PX)} below={placement.side === "below"} strong={strong} />
    </span>
  );
}

/** One tag's chip — the picture's — its position written by the layer. */
function ScanChip({
  label,
  placement,
  strong,
  nodeRef,
}: {
  readonly label: ScanTagLabel;
  readonly placement: TagPlacement;
  readonly strong: boolean;
  readonly nodeRef: (element: HTMLSpanElement | null) => void;
}): JSX.Element {
  return (
    <span
      ref={nodeRef}
      data-testid="scan-tag"
      data-tag-for={label.id}
      data-side={placement.side}
      data-step={placement.step === 0 ? undefined : String(placement.step)}
      data-compact={placement.compact ? "true" : undefined}
      data-strong={strong ? "true" : undefined}
      style={{ ...chipStyle(label.color, strong), position: "absolute", left: 0, top: 0 }}
    >
      <ObjectChipParts color={label.color} labelClass={label.labelClass} number={label.number} compact={placement.compact} />
    </span>
  );
}

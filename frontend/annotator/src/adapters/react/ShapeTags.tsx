/**
 * The tags: every drawn object wears its class as a neutral chip that floats
 * above it — the class as a dot, its name, its number — tied to its top-left
 * corner by a short leader. The look is `tagStyle.ts`; where each chip goes is
 * `tagLayout.ts`.
 *
 * ## Drawn inert, pressed through the pane
 *
 * A chip selects its object, exactly as a press on the shape does — and still
 * nothing here takes a pointer. The layer sits inside the stage's transform
 * wrapper, which is `pointer-events: none`, and says so again on itself for the
 * reason `AnnotationLayer` does: the pane is the one input surface, and an
 * element a press could hit is an element whose removal could take the focus
 * with it (`Shapes.tsx` has the measured chain). So the *canvas* answers which
 * chip is under a press, from the same pure plan this layer draws from
 * (`tagPlan`, `chipAt`), and selects through the store. The chips are pictures of
 * a target the pane hit-tests, the way the shapes are. The layer is also
 * `aria-hidden`: the panel's rows say the same things to a screen reader, with
 * the controls beside them.
 *
 * ## HTML over the picture, sized in screen pixels without mentioning the zoom
 *
 * A chip is a box sized by its text, which SVG cannot do without measuring, so
 * the tags are HTML beside the `<svg>`. Each tag is two elements placed at
 * **asset** coordinates — `left`/`top` in the wrapper's own pixels, which a zoom
 * does not change — and drawn at screen size by `scale(var(--vs-tag-scale))`,
 * the inverse of the zoom that the stage publishes with its other sizes
 * (`stageScreenSizes`): the leader with its dot, at the corner, and the chip,
 * lifted up the leader by screen pixels that ride the same transform. So a tag's
 * props never carry the zoom: a wheel notch is one style write on the stage,
 * inherited here, as it is for every stroke. The chip is kept inside the frame's
 * right edge by a `calc` against that variable; the leader is not, so it always
 * meets its corner.
 *
 * ## What a zoom does cost, measured rather than assumed
 *
 * The *layout* does depend on the zoom — two chips that collide at 50% do not at
 * 200% — so the layer runs `layoutTags` over every tag and hands each tag the
 * decision it came to: a side, a compact flag, a step. Two things keep that off
 * the per-notch path:
 *
 * - the canvas hands this layer `layoutZoom(zoom)`, the zoom rounded down to a
 *   step of √2, so a wheel notch inside a step changes none of its props and its
 *   `memo` holds: zero records, no layout (`layoutZoom` has the measurement);
 * - when a step *is* crossed, its leader and its chip are each `memo`'d over primitives, so a tag
 *   whose decision held bails out and writes nothing; only a tag that moved is
 *   rewritten.
 *
 * Hover is one more primitive (`strong`) on the two tags it touches, never a
 * re-layout: the plan does not depend on it.
 *
 * A dragged shape's tag is left out for the length of the drag — `skipId`, the
 * same string the committed layer skips by — rather than following the
 * pointer: following would make this layer an input to every pointer-move, and
 * a name riding a shape somebody is busy placing is the one tag nobody needs.
 * It comes back where the shape lands.
 */

import { memo, useMemo } from "react";
import type { CSSProperties, JSX } from "react";

import type { Projected3DLabel } from "../../core/geometry/projection";
import type { AnnotationDocument } from "../../core/state/document";
import type { Selection } from "../../core/state/selection";
import { UNCHOSEN_SUGGESTION_MARK, confidencePercent, confidenceTier } from "./paint";
import type { ConfidenceTier, PaintedSuggestion } from "./paint";
import { LeaderParts, ObjectChipParts, OverlayChipParts, SuggestionChipParts } from "./TagChip";
import { TAG_PX, tagPlan, type TagFacts, type TagPlan } from "./tagFacts";
import { DOT_X_PX, LEADER_PX, leaderPx } from "./tagLayout";
import type { TagSide } from "./tagLayout";
import { chipStyle } from "./tagStyle";

export interface ShapeTagsProps {
  /** The committed document, all of it: numbers are counted over every object. */
  readonly document: AnnotationDocument;
  readonly selection: Selection;
  /** Objects not drawn, so not tagged. Held in state by the host — see `AnnotatorCanvas`. */
  readonly hiddenIds: ReadonlySet<string> | undefined;
  /** The shape a drag is holding: its tag waits for the drop. */
  readonly skipId: string | null;
  /** The zoom the layout is decided at — the canvas passes it stepped (`layoutZoom`). */
  readonly zoom: number;
  /** Memoized by the canvas, so a pointer-move hands this layer the same list. */
  readonly suggestions: readonly PaintedSuggestion[];
  /** Projected 3D labels: tagged read-only, with no number — the panel lists none for them. */
  readonly overlay: readonly Projected3DLabel[] | undefined;
  /** The object under the pointer — its shape or its chip — whose chip is drawn whole. */
  readonly hotId?: string | null;
  /**
   * The plan already made from the props above, when the host made one — the
   * canvas does, because it hit-tests the same chips. Absent, the layer makes it.
   */
  readonly plan?: TagPlan;
}

export const ShapeTags = memo(function ShapeTags({
  document,
  selection,
  hiddenIds,
  skipId,
  zoom,
  suggestions,
  overlay,
  hotId = null,
  plan,
}: ShapeTagsProps): JSX.Element {
  const own = useMemo(
    () => plan ?? tagPlan({ document, selection, hiddenIds, skipId, suggestions, overlay }, zoom),
    [plan, document, selection, hiddenIds, skipId, suggestions, overlay, zoom],
  );
  return (
    <div
      data-testid="tag-layer"
      aria-hidden="true"
      style={{ position: "absolute", inset: 0, pointerEvents: "none" }}
    >
      {/* Two passes: every leader, then every chip, so a leader that climbs past
          a neighbour's chip runs behind it. */}
      {own.facts.map((one) => {
        const props = tagProps(one, own, selection, hotId);
        return props === null ? null : <TagLeader key={one.request.id} {...props} />;
      })}
      {own.facts.map((one) => {
        const props = tagProps(one, own, selection, hotId);
        return props === null ? null : <TagChip key={one.request.id} {...props} />;
      })}
    </div>
  );
});

/** One tag's props, all primitives, or `null` for a tag the layout did not place. */
function tagProps(one: TagFacts, plan: TagPlan, selection: Selection, hotId: string | null): TagProps | null {
  const placement = plan.placements.get(one.request.id);
  if (placement === undefined) return null;
  const anchor = placement.side === "below" ? one.under : one.at;
  return {
    id: one.request.id,
    kind: one.kind,
    color: one.color,
    labelClass: one.labelClass,
    number: one.number,
    x: anchor[0],
    y: anchor[1],
    frameWidth: plan.frameWidth,
    width: placement.compact ? one.request.compact : one.request.full,
    side: placement.side,
    compact: placement.compact,
    step: placement.step,
    strong: one.kind === "object" && (selection.has(one.request.id) || hotId === one.request.id),
    confidence: one.suggestion?.confidence ?? null,
    chosen: one.suggestion?.chosen ?? true,
    focused: one.suggestion?.focused ?? false,
  };
}

interface TagProps {
  readonly id: string;
  readonly kind: TagFacts["kind"];
  readonly color: string;
  readonly labelClass: string;
  readonly number: number | null;
  /** The corner the leader meets, in asset pixels. */
  readonly x: number;
  readonly y: number;
  readonly frameWidth: number;
  /** Screen pixels: the estimate the layout placed it by, which keeps it inside the frame's right edge. */
  readonly width: number;
  readonly side: TagSide;
  readonly compact: boolean;
  readonly step: number;
  /** Hovered or selected: the border and the leader whole. */
  readonly strong: boolean;
  readonly confidence: number | null;
  readonly chosen: boolean;
  readonly focused: boolean;
}

/** A suggestion's strength and opacity, and whether a tag is drawn whole. */
function emphasis(props: TagProps): { readonly strong: boolean; readonly opacity: number; readonly dashed: boolean; readonly tier: ConfidenceTier | null } {
  const tier = confidenceTier(props.confidence);
  if (props.kind !== "suggestion") return { strong: props.strong, opacity: 1, dashed: false, tier };
  return { strong: props.focused, opacity: suggestionTagOpacity(props.chosen, props.focused, tier), dashed: !props.focused, tier };
}

/**
 * One tag's leader, from the corner to the chip, with its dot. Every prop is a
 * primitive and none is the zoom, so across a wheel notch that did not move its
 * decision this bails out and writes nothing.
 */
const TagLeader = memo(function TagLeader(props: TagProps): JSX.Element {
  const { strong, opacity, dashed } = emphasis(props);
  return (
    <span
      data-testid="tag-leader"
      data-leader-for={props.id}
      style={{
        position: "absolute",
        left: `${props.x}px`,
        top: `${props.y}px`,
        width: 0,
        height: 0,
        transform: "scale(var(--vs-tag-scale, 1))",
        transformOrigin: "0 0",
        opacity,
      }}
    >
      <LeaderParts
        color={props.color}
        run={leaderPx({ side: props.side, compact: props.compact, step: props.step }, TAG_PX)}
        below={props.side === "below"}
        strong={strong}
        dashed={dashed}
      />
    </span>
  );
});

/** The data attributes a chip carries for tests and for the e2e suite. */
function chipData(props: TagProps, strong: boolean): Readonly<Record<string, string | undefined>> {
  const data: Record<string, string | undefined> = {
    "data-testid": "shape-tag",
    "data-tag-for": props.id,
    "data-tag-kind": props.kind,
    "data-side": props.side,
    "data-step": props.step === 0 ? undefined : String(props.step),
    "data-compact": props.compact ? "true" : undefined,
    "data-strong": strong ? "true" : undefined,
  };
  if (props.kind === "suggestion") {
    data["data-chosen"] = props.chosen ? "true" : "false";
    data["data-focused"] = props.focused ? "true" : undefined;
  }
  return data;
}

/** Where a chip sits: at its corner, lifted up (or down) its leader in screen pixels. */
function chipPlace(props: TagProps): CSSProperties {
  const run = leaderPx({ side: props.side, compact: props.compact, step: props.step }, TAG_PX);
  // Up the leader by its run and the chip's height, or down it by the run.
  const lift = props.side === "below" ? LEADER_PX : -(run + TAG_PX);
  return {
    position: "absolute",
    // The corner in asset pixels, less the dot's offset in screen pixels, and
    // kept inside the frame's right edge by the chip's screen width over the
    // zoom — `calc` against the stage's variable, so neither needs the zoom.
    left: `clamp(0px, calc(${props.x}px - ${DOT_X_PX}px * var(--vs-tag-scale, 1)), calc(${props.frameWidth}px - ${props.width}px * var(--vs-tag-scale, 1)))`,
    top: `${props.y}px`,
    width: props.width,
    transform: `scale(var(--vs-tag-scale, 1)) translateY(${lift}px)`,
    transformOrigin: "0 0",
  };
}

/** What a chip says, by what it tags. */
function ChipParts({ props, tier }: { readonly props: TagProps; readonly tier: ConfidenceTier | null }): JSX.Element {
  const { kind, color, labelClass, compact } = props;
  if (kind === "suggestion") {
    return (
      <SuggestionChipParts
        color={color}
        labelClass={labelClass}
        compact={compact}
        percent={props.confidence === null ? null : confidencePercent(props.confidence)}
        tier={tier}
        unchosenMark={props.chosen ? null : UNCHOSEN_SUGGESTION_MARK}
      />
    );
  }
  if (kind === "overlay") return <OverlayChipParts color={color} labelClass={labelClass} compact={compact} />;
  return <ObjectChipParts color={color} labelClass={labelClass} number={props.number} compact={compact} />;
}

/** One tag's chip. `memo`'d as the leader is. */
const TagChip = memo(function TagChip(props: TagProps): JSX.Element {
  const { strong, opacity, dashed, tier } = emphasis(props);
  return (
    <span {...chipData(props, strong)} style={{ ...chipStyle(props.color, strong, dashed), ...chipPlace(props), opacity }}>
      <ChipParts props={props} tier={tier} />
    </span>
  );
});

/** A let-go proposal's tag recedes, and so does a weak one nobody is looking at. */
function suggestionTagOpacity(chosen: boolean, focused: boolean, tier: ConfidenceTier | null): number {
  if (!chosen) return 0.75;
  return tier === "low" && !focused ? 0.8 : 1;
}

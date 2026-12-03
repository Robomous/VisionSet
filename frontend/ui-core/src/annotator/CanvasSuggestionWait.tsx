/**
 * The wait, where the person is looking: while a model is asked, a band of light
 * sweeps the region it is reading, and a chip on the picture says so.
 *
 * ## Why a stage overlay in ui-core, and not the annotator's `TransientLayer`
 *
 * The sweep is driven by suggestion state, which the canvas holds too, but it is
 * mostly *chrome*: a floating chip on the popover's surface with the floating
 * elevation (`vs-float`), the product's theme tokens, and keyframes with a
 * reduced-motion fallback — a stylesheet the annotator package does not have and
 * must not grow (its adapter draws geometry in the class colour and nothing
 * else). So it sits here, a sibling of `CanvasSuggestionBars` over the stage,
 * placed by the same arithmetic (`imageToScreen` on the reported view), inert to
 * the pointer (`pointer-events: none` on the whole layer), and rendering nothing
 * at all unless a request is out — its hooks live in an inner component mounted
 * only during a wait — so a pan or a zoom notch re-renders it only then, exactly
 * as it already re-renders the bars.
 *
 * ## The chip covers no name
 *
 * The chip goes to the first spot around the region that covers no shape's tag
 * and no canvas bar (`placeChip`, `waitObstacles`). The tags' rectangles come from
 * the tag layer's own pure layout (`shapeTagRects`) rather than from the DOM, and
 * are worked out only while a request is out.
 *
 * ## The region
 *
 * - **A click**: production knows only where the click landed, so the sweep
 *   reads a bounded neighbourhood around it — a fixed screen-sized square, so it
 *   is the same size at every zoom, clipped to the picture.
 * - **A refine**: the proposal already on the canvas is the object being worked
 *   on, so the sweep reads its box, with a little air.
 * - **Detect all**: the whole frame.
 *
 * ## Drawn in class colour and white
 *
 * `DESIGN.md`'s *The image canvas*: the region is a class-colour edge over a
 * tenth of the class colour, the band is white light with a class-colour line at
 * its front, and nothing is black. Only the chip — a floating surface, like the
 * bars — carries elevation, which is what keeps its words readable over a bright
 * floor and a dark one alike. Transform and opacity only; under reduced motion
 * the band holds still as a white wash and the words stay.
 *
 * ## One voice
 *
 * The chip is hidden from assistive technology: the bar's live `status` is the
 * one announcement of the wait, and two would say it twice.
 */

import { isDetection, type AnnotatorStore, type SuggestionState, type Viewport } from "@visionset/annotator";
import { useAnnotatorSnapshot } from "@visionset/annotator/react";
import type { JSX } from "react";

import { cn } from "@robomous/ui-core";
import { chipSize, placeChip, searchRegion, waitObstacles, waitWords, type ChipSide } from "./suggestWait";
import { useStageSize } from "./useStageSize";

/** Which way the chip grows in from: the side that faces the region. */
const CHIP_ORIGIN: Readonly<Record<ChipSide, string>> = {
  below: "center top",
  above: "center bottom",
  right: "left center",
  left: "right center",
  top: "center top",
  bottom: "center bottom",
};

export interface CanvasSuggestionWaitProps {
  readonly session: SuggestionState | null;
  readonly view: Viewport | null;
  /** The picture's own size, in asset pixels. */
  readonly asset: { readonly width: number; readonly height: number };
  /** The class colour of what is being asked for. */
  readonly color: string;
  /** The host's `pendingEscalated`: the wait has lasted long enough to explain. */
  readonly escalated: boolean;
  /** The document, its selection and what is hidden: whose tags and bars the chip keeps clear of. */
  readonly store: AnnotatorStore;
  readonly hiddenIds: ReadonlySet<string>;
  readonly readOnly?: boolean;
}

export function CanvasSuggestionWait(props: CanvasSuggestionWaitProps): JSX.Element | null {
  const { session, view } = props;
  if (session === null || view === null || session.status !== "asking") return null;
  return <Waiting {...props} session={session} view={view} />;
}

/** The wait itself, mounted only while a request is out — so nothing here runs otherwise. */
function Waiting({
  session,
  view,
  asset,
  color,
  escalated,
  store,
  hiddenIds,
  readOnly = false,
}: CanvasSuggestionWaitProps & { readonly session: SuggestionState; readonly view: Viewport }): JSX.Element | null {
  const snapshot = useAnnotatorSnapshot(store);
  const stage = useStageSize();
  const region = searchRegion(session, view, asset);
  if (region === null) return <div ref={stage.ref} className="pointer-events-none absolute inset-0" aria-hidden="true" />;
  const detection = isDetection(session);
  const words = waitWords(session, escalated);
  const size = chipSize(words.phrase, words.reason);
  const avoid = waitObstacles({
    session,
    view,
    document: snapshot.document,
    selection: snapshot.selection,
    hiddenIds,
    readOnly,
    stage: stage.size,
  });
  const place = placeChip(region, detection ? "frame" : "click", size, stage.size, avoid);
  return (
    <div
      ref={stage.ref}
      className="pointer-events-none absolute inset-0 z-[5] overflow-hidden"
      aria-hidden="true"
      data-testid="suggest-wait"
    >
      <div
        className={cn("vs-search absolute overflow-hidden", detection ? "rounded-none" : "rounded-[12px]")}
        data-testid="suggest-wait-region"
        data-kind={detection ? "frame" : "click"}
        style={{
          left: region.x,
          top: region.y,
          width: region.width,
          height: region.height,
          ["--vs-search-color" as string]: color,
        }}
      >
        <div className="vs-sweep" />
      </div>
      {/* Keyed on the reading, so the chip arrives once per change of words and never on a pan. */}
      <div
        key={words.phrase}
        className="vs-float vs-pop absolute flex max-w-64 flex-col gap-0.5 rounded-lg bg-popover px-2.5 py-1.5 text-xs text-popover-foreground"
        data-testid="suggest-wait-chip"
        data-side={place.side}
        style={{ left: place.x, top: place.y, width: size.width, transformOrigin: CHIP_ORIGIN[place.side] }}
      >
        <span className="flex items-center gap-1.5 font-medium whitespace-nowrap">
          <span className="size-2 shrink-0 rounded-[3px]" style={{ background: color }} />
          {words.phrase}
        </span>
        {words.reason !== null && <span className="text-pretty text-muted-foreground">{words.reason}</span>}
      </div>
    </div>
  );
}

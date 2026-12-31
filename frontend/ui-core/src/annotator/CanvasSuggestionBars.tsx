/**
 * The decisions about a proposal, on the proposal: a review bar riding the
 * candidate in focus, and — while a detection's several candidates wait — a
 * queue bar at the stage's top for the whole set.
 *
 * ## Mapped onto what the session can do, and nothing more
 *
 * `SuggestionState` has exactly three decisions in it: choose or let go one
 * candidate (`withChoice`), accept the chosen set (`acceptedAnnotations`, one
 * command and one undo step), and discard the whole session. There is no
 * per-candidate commit, and these bars do not invent one:
 *
 * | bar | holds | does |
 * | --- | --- | --- |
 * | review, one candidate | its confidence · Accept · Discard | the host's own `↵` and `Esc` paths |
 * | review, of several | its confidence · include / leave out · Next | `withChoice` on that one; the focus moves on |
 * | queue, several | ✦ chosen/total · Accept the chosen · Discard all | `↵` and `Esc` again |
 *
 * So Accept and Discard live in exactly one place at a time, and a candidate's
 * own bar never offers to write the whole set. Which candidate is "in focus" is a
 * view the page keeps, not part of the session — accepting writes the chosen set
 * whichever one anybody was looking at — and it moves with Next or with a click
 * on a candidate. The keyboard is unchanged: `↵` accepts, `Esc` discards, and no
 * chord is added for Next.
 *
 * ## No entrance
 *
 * The review bar is the highest-frequency surface in the editor — Enter, a
 * click, Enter — so it simply is where the proposal is, with no animation that
 * would replay on every answer. The confidence, coloured by tier, and
 * *Already labeled* are the only text it carries, and both are states.
 *
 * ## While the model is thinking
 *
 * A refine click keeps the held proposal on the canvas while the next answer is
 * out (`withPoint`), so the bars stay too, rather than flickering away on every
 * click; Accept says it is waiting and refuses its press, exactly as `↵` writes
 * nothing then.
 */

import { chosenCount, isDetection, type SuggestionState, type Viewport } from "@visionset/annotator";
import { confidencePercent, confidenceTier } from "@visionset/annotator/react";
import { ArrowRight, Check, CheckCheck, Sparkles, Square, SquareCheck, X } from "lucide-react";
import type { JSX } from "react";

import { Tooltip, TooltipContent, TooltipTrigger, cn } from "@robomous/ui-core";
import { BarButton, BarDivider, BarShell } from "./CanvasBar";
import {
  BAR_PX,
  BUTTON_PX,
  DIVIDER_PX,
  QUEUE_TOP_PX,
  barCeiling,
  barWidth,
  placeBar,
  screenExtent,
} from "./canvasBarLayout";
import { ALREADY_LABELED, nothingChosenReason } from "./alreadyLabeled";
import { proposalOnCanvas } from "./suggestReview";

/** A confidence's ink, by tier. */
const TIER_TEXT = { high: "text-success", medium: "text-warning", low: "text-destructive" } as const;

/** The confidence's slot: `100%` at 12px tabular, and its padding. */
const SCORE_PX = 40;

/** *Already labeled* at 12px, and its padding. */
const LABELED_PX = 96;

/** The queue's count: ✦ and `12/12`. */
const COUNT_PX = 60;

export interface CanvasSuggestionBarsProps {
  readonly session: SuggestionState | null;
  readonly view: Viewport | null;
  /** The candidate in focus, of several. Clamped here, so a shorter answer cannot point past its end. */
  readonly focus: number;
  readonly onFocus: (index: number) => void;
  readonly onAccept: () => void;
  readonly onDiscard: () => void;
  readonly onToggle: (index: number) => void;
}

export function CanvasSuggestionBars({
  session,
  view,
  focus,
  onFocus,
  onAccept,
  onDiscard,
  onToggle,
}: CanvasSuggestionBarsProps): JSX.Element | null {
  if (session === null || !proposalOnCanvas(session)) return null;
  const total = session.suggestions.length;
  const several = total > 1;
  const index = Math.min(Math.max(0, focus), total - 1);
  const asking = session.status === "asking";
  const chosen = chosenCount(session);
  const acceptReason = asking ? "Waiting for the model…" : nothingChosenReason(session);
  return (
    <>
      {several && (
        <QueueBar
          chosen={chosen}
          total={total}
          acceptReason={acceptReason}
          onAccept={onAccept}
          onDiscard={onDiscard}
        />
      )}
      {view !== null && (
        <ReviewBar
          session={session}
          view={view}
          index={index}
          several={several}
          acceptReason={acceptReason}
          onAccept={onAccept}
          onDiscard={onDiscard}
          onToggle={onToggle}
          onNext={() => onFocus((index + 1) % total)}
        />
      )}
    </>
  );
}

function ReviewBar({
  session,
  view,
  index,
  several,
  acceptReason,
  onAccept,
  onDiscard,
  onToggle,
  onNext,
}: {
  readonly session: SuggestionState;
  readonly view: Viewport;
  readonly index: number;
  readonly several: boolean;
  readonly acceptReason: string | undefined;
  readonly onAccept: () => void;
  readonly onDiscard: () => void;
  readonly onToggle: (index: number) => void;
  readonly onNext: () => void;
}): JSX.Element | null {
  const candidate = session.suggestions[index];
  const extent = candidate === undefined ? null : screenExtent(candidate.geometry, view);
  if (candidate === undefined || extent === null) return null;
  const choosable = isDetection(session);
  const included = session.chosen[index] === true;
  const confidence = candidate.confidence;
  const parts = [
    ...(confidence === null ? [] : [SCORE_PX]),
    ...(candidate.alreadyLabeled === true ? [LABELED_PX] : []),
    ...(choosable ? [BUTTON_PX] : []),
    ...(several ? [BUTTON_PX] : [DIVIDER_PX, BUTTON_PX, BUTTON_PX]),
  ];
  const width = barWidth(parts);
  const place = placeBar(extent, width, barCeiling(several));
  const name = `${candidate.labelClass ?? session.labelClass ?? "Candidate"} ${index + 1}`;
  return (
    <BarShell
      label={`Review suggestion: ${name}`}
      testId="suggest-review-bar"
      left={place.left}
      top={place.top}
      side={place.side}
      width={width}
    >
      {confidence !== null && <Score confidence={confidence} />}
      {candidate.alreadyLabeled === true && (
        <span
          data-testid="suggest-review-labeled"
          className="shrink-0 truncate text-center text-xs text-muted-foreground"
          style={{ width: LABELED_PX }}
        >
          {ALREADY_LABELED}
        </span>
      )}
      {choosable && (
        <BarButton
          label={included ? `Leave out ${name}` : `Include ${name}`}
          aria-pressed={included}
          data-testid="suggest-review-toggle"
          onClick={() => onToggle(index)}
        >
          {included ? <SquareCheck aria-hidden="true" /> : <Square aria-hidden="true" />}
        </BarButton>
      )}
      {several ? (
        <BarButton label="Next candidate" data-testid="suggest-review-next" onClick={onNext}>
          <ArrowRight aria-hidden="true" />
        </BarButton>
      ) : (
        <>
          <BarDivider />
          <BarButton
            label="Accept"
            shortcut="↵"
            tone="primary"
            reason={acceptReason}
            data-testid="suggest-accept"
            onClick={onAccept}
          >
            <Check aria-hidden="true" />
          </BarButton>
          <BarButton label="Discard" shortcut="Esc" data-testid="suggest-discard" onClick={onDiscard}>
            <X aria-hidden="true" />
          </BarButton>
        </>
      )}
    </BarShell>
  );
}

/** The model's confidence in this one, coloured by tier. */
function Score({ confidence }: { readonly confidence: number }): JSX.Element {
  const tier = confidenceTier(confidence) ?? "high";
  return (
    <span
      data-testid="suggest-review-score"
      data-tier={tier}
      className={cn("w-10 shrink-0 text-center text-xs font-medium tabular-nums", TIER_TEXT[tier])}
      aria-label={`Confidence ${confidencePercent(confidence)}`}
    >
      {confidencePercent(confidence)}
    </span>
  );
}

function QueueBar({
  chosen,
  total,
  acceptReason,
  onAccept,
  onDiscard,
}: {
  readonly chosen: number;
  readonly total: number;
  readonly acceptReason: string | undefined;
  readonly onAccept: () => void;
  readonly onDiscard: () => void;
}): JSX.Element {
  const width = barWidth([COUNT_PX, DIVIDER_PX, BUTTON_PX, BUTTON_PX]);
  const said = `${chosen} of ${total} candidates chosen`;
  return (
    <BarShell
      label="Detected candidates"
      testId="suggest-queue-bar"
      left={`calc(50% - ${width / 2}px)`}
      top={`${QUEUE_TOP_PX}px`}
      width={width}
      side="below"
    >
      <Tooltip>
        <TooltipTrigger asChild>
          <span
            role="img"
            aria-label={said}
            tabIndex={0}
            data-testid="suggest-queue-count"
            className="flex shrink-0 items-center justify-center gap-1.5 rounded-[6px] text-xs font-medium tabular-nums outline-none focus-visible:ring-2 focus-visible:ring-ring/30"
            style={{ width: COUNT_PX, height: BAR_PX - 4 }}
          >
            <Sparkles className="size-4 text-muted-foreground" aria-hidden="true" />
            <span aria-hidden="true">
              {chosen}/{total}
            </span>
          </span>
        </TooltipTrigger>
        <TooltipContent side="bottom">{said}</TooltipContent>
      </Tooltip>
      <BarDivider />
      <BarButton
        label={chosen === 1 ? "Accept the chosen candidate" : `Accept ${chosen} chosen`}
        shortcut="↵"
        tone="primary"
        reason={acceptReason}
        data-testid="suggest-accept"
        onClick={onAccept}
      >
        <CheckCheck aria-hidden="true" />
      </BarButton>
      <BarButton label="Discard all" shortcut="Esc" data-testid="suggest-discard" onClick={onDiscard}>
        <X aria-hidden="true" />
      </BarButton>
    </BarShell>
  );
}

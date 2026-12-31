/**
 * The suggest tool's one voice: what it is doing, or why it cannot — said in the
 * tool's own bar over the picture.
 *
 * ## In the bar, and never a navigation
 *
 * `DESIGN.md` principle 10 — *the annotation workspace is self-sufficient*,
 * marked immovable — is the whole shape of this component. Somebody who arms a
 * tool over an unconfigured workspace must be told, in the editor, without
 * leaving work behind. So this is the armed tool's row in `ToolOptions`, the bar
 * every tool already has over the canvas: not a toast (which disappears while
 * somebody is reading it), not a redirect (which loses the frame), not a modal
 * (which stops the gesture the page exists for), and no longer a card floating
 * over the picture — a card sat on the thing being outlined, and the options it
 * carried are options of the *tool*, which is what the bar is for.
 *
 * Read left to right it is: where the click runs (an icon select, Backend or
 * Browser), the model answering (a list with a card beside it,
 * `SuggestModelPicker`), the state in a few words with an ⓘ holding the rest,
 * Detect all, Detail (a chip opening a card, `SuggestDetail`), the class it
 * becomes, and then the shape it returns. Once something is outlined, the
 * decisions about it — Accept, Discard, and for a detection each candidate's
 * include or leave out — are on the canvas, on the proposal itself
 * (`CanvasSuggestionBars`), and not here a second time; what stays here at the
 * far end is *Clear*, for a session with something pending and nothing on the
 * canvas to decide about (still asking, found nothing, refused). Messages that are not the tool's — a
 * refused save, a refused progress move, a refused opening — stay in the notice
 * column (`EditorNotice`); this file has no say over that column any more.
 *
 * ## One phrase for six states, because they are one question
 *
 * "What is the suggest tool doing" has six honest answers — waiting for a click,
 * asking, showing something to accept, having found nothing, refusing, or parked
 * over a class that can hold nothing — and each is one short phrase in the same
 * slot of this bar, inside one live `status`. The alternative — a spinner in one
 * corner, an error surface in another, an empty state somewhere else — scatters
 * one answer across three places and leaves the person to assemble it.
 *
 * **The phrase is short; the sentence is one hover away, verbatim.** Every
 * explanation this tool used to print in full — why it is blocked, what parked
 * means, what to try when nothing was found, the cold-start note — is the ⓘ's
 * card, word for word, and also the ⓘ button's permanent description, so a
 * screen reader reaches it without opening anything. A server refusal is quoted
 * there **as the server wrote it**, because those messages carry the exact
 * install command (`_extra.py`: *"the message is the remedy"*); the bar says
 * *Suggestion refused* and the card says the rest.
 *
 * The parked reading is the one that answers a control the strip has dimmed, so
 * it is the phrase principle 9 requires beside a disabled state. It names the
 * class to change, its card says the tool is still armed — because it is, and a
 * person told a capability does not apply will otherwise assume they have to turn
 * it back on — and the way out, *Put the tool away*, is a button in the bar.
 *
 * ## And the choices, only in the states where they are safe to make
 *
 * Where the click runs, which model answers it, and which shape it returns are
 * drawn only while nothing is in flight and nothing is waiting to be accepted:
 * changing any of them while an answer is on screen would leave a proposal that
 * nothing in the bar explains. Gated on `hasPending` rather than on which branch
 * renders, so the rule is stated where it is enforced.
 *
 * With a single model there is no picker, only its name; with two or more —
 * counting the detectors Detect all can be pointed at — a picker, grouped by
 * what each is asked, one pick per ask. While a request is out the choice gives
 * way to the answering model's name, beside a small spinner: the wait itself is
 * drawn on the picture (`CanvasSuggestionWait`), and the phrase stays here for a
 * screen reader, in the one live region. `Browser` is offered only once a
 * browser runtime is wired at all; a server-side blocker is then a fact about
 * `Backend` alone and never hides the browser model's own Download. Box or
 * polygon is a select, after the class it is for, and offered only for a class
 * the schema declares both for — the same preference the strip's tools and the
 * class row's shape chips write (`suggestGeometriesFor`), never one this file
 * invents.
 *
 * Detail appears only where the server's answer declared the tolerance
 * (`session.parameters`); nothing here knows that a box has none.
 *
 * ## Detect all, and a detection is a choice
 *
 * *Detect all* asks a text-detection model, on Backend, for every instance of the
 * held class. It is drawn only where `detect` is passed — a host on Browser passes
 * none, because no browser detector exists and the ask is never sent to the
 * server in Browser's place — and disabled while no ready detection model draws
 * a shape the class holds, with that reason in a few words beside it (principle
 * 9) and in full as its description.
 *
 * Each candidate starts chosen, but one already labeled — a clicked shape stays chosen; the bar's phrase becomes the count, `N of M
 * chosen`, and opens the list that — like a click on the candidate itself, or
 * its review bar's toggle — lets one go or takes it back. With none chosen
 * there is nothing to accept, so the canvas's Accept refuses its press and the
 * phrase in the count's place is its reason.
 *
 * ## The action is a callback, and its absence renders nothing
 *
 * `ui-core` imports no router — `docs/content/ui/navigation.md` states it — so
 * where "set one up" goes is the host's. A host that has nowhere to send somebody
 * passes no callback and gets the explanation with **no control at all**, which
 * is `onOpenGallery`'s established rule: a host that cannot honour a control
 * renders no control rather than a dead one. The same holds for the model picker
 * (`onChooseConnection`) and Remove (`onRemoveBrowserModel`).
 *
 * ## The keyboard stays on the canvas
 *
 * Every chord the editor answers is a `keydown` on the annotator's own root, so
 * a press here that took focus would switch `[`, `]`, `Esc` and `↵` off with
 * nothing on screen to say why. The bar's buttons cancel the press's default
 * focus move; the panels it opens (the environment, the model list, the shape,
 * Detail) hand the canvas its keyboard back when they close after a pointer
 * opened them, and return focus to their trigger when the keyboard did
 * (`useReturnFocusOnClose`).
 */

import {
  chosenCount,
  hasPending,
  isDetection,
  isParked,
  isProposed,
  type SuggestibleGeometryType,
  type SuggestionState,
} from "@visionset/annotator";
import { Check, ChevronDown, Laptop, Loader2, ScanSearch, Server, Shapes, TriangleAlert, X } from "lucide-react";
import { useState, type JSX, type ReactNode } from "react";

import {
  Badge,
  Button,
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
  Kbd,
  cn,
} from "@robomous/ui-core";
import type { Connection, CuratedEntry, DetectBlocker } from "../data/inferenceQueries";
import type {
  ActiveSuggestionTarget,
  BrowserModelAcquisition,
  BrowserModelCatalogEntry,
  BrowserSuggestionTarget,
} from "../inference/browserPort.js";
import type { TargetBlocker } from "../inference/targetBlocker.js";
import { InfoTip } from "../patterns/InfoTip";
import { admissionProse } from "../screens/modelAvailability";
import { OriginLogo } from "../screens/OriginLogo";
import { ALREADY_LABELED, alreadyLabeledCount, sessionLabeledProse } from "./alreadyLabeled";
import { proposalOnCanvas } from "./suggestReview";
import { GeometryIcon } from "./GeometryIcon";
import { keepCanvasFocus } from "./keepCanvasFocus";
import { BarSelect } from "./BarSelect";
import { DEFAULT_DETECT_FLOOR, DETECT_FLOORS, floorLabel, isLowestFloor, type DetectFloor } from "./detectFloor";
import { SuggestDetail } from "./SuggestDetail";
import { SuggestModelPicker } from "./SuggestModelPicker";
import { runsLine, type UnavailableModel } from "./suggestModels";

/** The shapes a class admits that a segmenter can return, and which one a click asks for. */
export interface SuggestShapeChoice {
  /** Only offered as a choice when there are two. */
  readonly kinds: readonly SuggestibleGeometryType[];
  /** What a click asks for now, or `null` when the held tool narrows to neither. */
  readonly value: SuggestibleGeometryType | null;
  readonly onChoose: (kind: SuggestibleGeometryType) => void;
}

export interface SuggestBarProps {
  /** The session, whose status decides which phrase this bar carries. */
  readonly session: SuggestionState;
  /**
   * The class the workspace is on.
   *
   * The same thing as `session.labelClass` for every reading but one: a **parked**
   * session has no class of its own, and the phrase it needs is about the class
   * the person just picked. Naming it is the difference between "that will not
   * work" and knowing which choice to change.
   */
  readonly heldClass: string | null;
  /**
   * Why the tool cannot run at all, from the connection list — or `null` when it
   * can, and `undefined` while the list is still loading. `choose-target` is about
   * Browser instead: what this project ran there cannot be asked, and nothing is
   * asked in its place.
   */
  readonly blocker: TargetBlocker | null | undefined;
  /**
   * The server's own words for a refusal, when one happened.
   *
   * Quoted rather than restated: `LOCAL_INFERENCE_UNAVAILABLE`,
   * `INFERENCE_CONNECTION_NOT_RUNNABLE` and `INFERENCE_OUT_OF_MEMORY` are all
   * `expose_message=True`, each because the message carries the remedy - an
   * install command for the first two, freeing the device or picking a smaller
   * model for the third - and a sentence written here would throw that away.
   * `refusalProse` is what turns the rest into prose.
   */
  readonly refusal: string | null;
  /**
   * Every connection a click *could* go through, in the list's own order.
   *
   * One is the common case and renders as its name rather than as a control: a
   * picker over a single option is a decision nobody has. Two or more render a
   * picker, because at that point which model answers is a choice, and one made
   * per project rather than per click.
   */
  readonly candidates?: readonly Connection[];
  /** Which of them a click goes through now. */
  readonly connectionId?: string | null;
  /** Absent leaves the choice unrendered, on `onConfigure`'s rule. */
  readonly onChooseConnection?: (connectionId: string) => void;
  /**
   * The detectors Detect all could ask for this class, listed beside the
   * outline models — one pick per ask. Listed only with `onChooseDetector`.
   */
  readonly detectors?: readonly Connection[];
  /** Which of them Detect all goes through now. */
  readonly detectorId?: string | null;
  readonly onChooseDetector?: (connectionId: string) => void;
  /** The connections that cannot answer, each with why — shown disabled in the list. */
  readonly unavailableModels?: readonly UnavailableModel[];
  /** The held class's colour, which Detail's preview draws the outline in. */
  readonly classColor?: string;
  /** The installation's catalog, for the model card's family and line. See `SuggestModelPicker`. */
  readonly catalog?: readonly CuratedEntry[];
  /** The model list was opened — the host's cue to read the catalog. */
  readonly onModelsOpen?: () => void;
  /** Where a person goes to make or finish a connection, if the host has one. */
  readonly onConfigure?: () => void;
  /** Whether a browser runtime is wired. Absent, the browser lists below say so. */
  readonly runtimeWired?: boolean;
  /** Why Browser cannot be chosen, or `null`. It then stays in the list, disabled, with this reason. */
  readonly browserUnavailable?: string | null;
  /** Browser targets ready right now. `undefined` when no browser runtime is wired at all. */
  readonly browserTargets?: readonly BrowserSuggestionTarget[];
  /** Models not yet acquired. `undefined` when no browser runtime is wired at all. */
  readonly browserAcquisitions?: readonly BrowserModelAcquisition[];
  /** Reactive install/activation state. Absent keeps the Phase F acquisition UI. */
  readonly browserModels?: readonly BrowserModelCatalogEntry[];
  readonly onAcquireBrowserModel?: (id: string) => Promise<void>;
  readonly onRemoveBrowserModel?: (id: string) => Promise<void>;
  readonly activeTarget?: ActiveSuggestionTarget;
  readonly onChooseTarget?: (target: ActiveSuggestionTarget) => void;
  /** Called once an `acquire()` this bar started resolves, so the host can re-read `listTargets()`. */
  readonly onAcquired?: () => void;
  /** Clear what is pending, or put a parked tool away. Accept is the canvas's (`CanvasSuggestionBars`). */
  readonly onDiscard: () => void;
  /** A tolerance, applied without a request. */
  readonly onTolerance?: (tolerance: number) => void;
  /** One detection candidate chosen or let go. Absent renders no list. */
  readonly onToggleSuggestion?: (index: number) => void;
  /**
   * Detect all, and why it cannot run when it cannot. Absent renders no control:
   * the host passes none on Browser or on a read-only page.
   */
  readonly detect?: { readonly blocker: DetectBlocker | null; readonly onDetect: () => void };
  /**
   * Detect and outline: a detector finds the held class, a segmenter outlines each find.
   * Absent renders no control — no ready pair, a class that holds no polygon, Browser, or a read-only page.
   */
  readonly outline?: {
    readonly detector: Connection;
    /** `null` while a remembered outliner that no longer fits awaits a new pick. */
    readonly outliner: Connection | null;
    /** Every model that could outline for this detector; more than one renders a choice. */
    readonly outliners: readonly Connection[];
    /** Whether the ask on screen came from this pipeline, so the bar names both stages. */
    readonly active: boolean;
    readonly onRun: () => void;
    readonly onChooseOutliner: (connectionId: string) => void;
  };
  /** The confidence floor both detections ask with. Absent renders no control. */
  readonly detectFloor?: DetectFloor;
  /**
   * Whether the wait has lasted long enough to be worth explaining.
   *
   * The cold-start sentence is true of the first click on a frame, so it waits
   * for a wait that is plausibly that one. Decided by the host's
   * `usePendingIndicator` — the *only* thing that clock is for, since the canvas
   * stopped reporting the wait at all (#557).
   */
  readonly pendingEscalated?: boolean;
  /** Box or polygon, for a class that admits both. Absent offers no choice. */
  readonly shape?: SuggestShapeChoice;
  /** The class chip the bar draws for every tool, placed where these options put it. */
  readonly classSlot?: ReactNode;
  /**
   * Give the canvas its keyboard back once a pointer gesture on a control is over.
   *
   * The other half of {@link keepCanvasFocus}'s rule, for a slider, whose drag is
   * its `mousedown` default and so cannot be cancelled. On release rather than on
   * change: a drag emits a change per step, and pulling focus mid-drag would end
   * the gesture under the pointer.
   */
  readonly onReturnFocus?: () => void;
}

/**
 * What each blocker says: a phrase for the bar, the explanation for its card, and
 * what its action is called.
 *
 * A record rather than a ternary chain so the set is readable as a table and a
 * further blocker cannot be added to the union without an entry — the same reason
 * `ToolPalette`'s `TOOL_LABELS` is total over what `drawableGeometry` answers.
 */
const BLOCKER_COPY: Readonly<
  Record<
    TargetBlocker,
    {
      readonly phrase: string;
      /** The phrase where the bar is below 48rem. */
      readonly short?: string;
      readonly body: string;
      /** What the way out is called, or `null` where there is nothing to press. */
      readonly action: string | null;
      readonly tone: Tone;
    }
  >
> = {
  // Not a warning: nothing is wrong, the answer is simply not back. A red phrase
  // for a request in flight would teach somebody to distrust a working tool.
  checking: {
    phrase: "Getting the model ready…",
    body: "Checking which model connection this workspace can suggest through.",
    action: null,
    tone: "busy",
  },
  "no-connections": {
    phrase: "No model connection",
    body: "Suggesting a shape runs a segmentation model through a connection, and this workspace has none configured. Set one up once and every job can use it.",
    action: "Set up",
    tone: "warn",
  },
  "not-ready": {
    phrase: "Model not downloaded",
    body: "This workspace has a connection, but its weights are not on this machine. Downloading them is a one-time step and runs in the background.",
    action: "Finish setup",
    tone: "warn",
  },
  // Ranked *below* `not-ready` by `usableConnection`, and the copy relies on it:
  // this sentence is only ever read where something is downloaded and running,
  // so "the model you have" is a model that is genuinely here.
  // The sentence names what the model has to *do* rather than which family does
  // it. More than one architecture answers a point now, so a copy naming one of
  // them was a second place the supported list lived — and the one that goes
  // stale silently, because no build fails when prose falls behind a register.
  "not-capable": {
    phrase: "Model answers a different question",
    body: "Suggesting a shape needs a model that takes points and answers with a region. The connections that are ready here answer something else, so a click would come back refused.",
    action: "Set up",
    tone: "warn",
  },
  // Nothing to set up: the list beside the phrase is the way out.
  "pick-model": {
    phrase: "Choose a model",
    body: "The model this project last used cannot suggest for this class now, and another is never used in its place. Pick one from the model list.",
    action: null,
    tone: "warn",
  },
  // Where it runs is the select beside the phrase, and either side of it is the way out.
  "choose-target": {
    phrase: "This project’s browser model is not available here. Choose where to run.",
    short: "Choose where to run",
    body: "The browser model this project last used is not available in this browser, so a click sends nothing. Choose Backend or Browser in the list on this bar.",
    action: null,
    tone: "warn",
  },
};

/** Why Detect all is disabled, one sentence per blocker. */
const DETECT_BLOCKER_COPY: Readonly<Record<DetectBlocker, string>> = {
  checking: "Checking which model connection can detect here.",
  "no-connections": "Detect all needs a text-detection model connection, and this workspace has none.",
  "not-ready": "Detect all needs a text-detection model whose weights are on this machine, and none is ready yet.",
  "not-capable": "Detect all needs a model asked in words that answers every instance. No ready connection here does.",
  "no-shape": "No ready detection model draws a shape this class can hold.",
  "pick-model": "The detector this project last used cannot detect this class now. Pick one in the model list.",
};

/** The same reasons in a few words, said beside the disabled button. */
const DETECT_BLOCKER_SHORT: Readonly<Record<DetectBlocker, string>> = {
  checking: "Checking…",
  "no-connections": "No detector set up",
  "not-ready": "Detector not downloaded",
  "not-capable": "No detector here",
  "no-shape": "No detector for this shape",
  "pick-model": "Choose a detector",
};

const DETECT_REASON_ID = "suggest-detect-reason";

const REFINEMENT_GUIDANCE = "Click again to refine it — alt-click to take a part away.";

type Tone = "calm" | "warn" | "busy";

/** The state in a few words — the phrase the bar's live `status` carries. */
interface Status {
  readonly testId: string;
  readonly tone: Tone;
  readonly phrase: string;
  /** Set when the phrase is a blocker's, whose card and action come from `BLOCKER_COPY`. */
  readonly blocker?: TargetBlocker;
  /** The phrase's gist, said instead where the bar is below 48rem. */
  readonly short?: string;
  /**
   * An invitation the ⓘ's card repeats, which leaves the eye below 48rem — and stays
   * for a screen reader — so the bar's controls keep its room.
   */
  readonly invitation?: true;
  /** Set when the phrase is why Accept is disabled, which then points at it. */
  readonly reasonId?: string;
}

/** One line of the ⓘ's card, keyed by what it says rather than where it falls. */
type TipLine = readonly [key: string, line: ReactNode];

/** A failure the bar names in a word or two, with its sentence in the card. */
interface Failure {
  readonly short: string;
  readonly long: string;
}

export function SuggestBar(props: SuggestBarProps): JSX.Element {
  const local = useLocalOperations(props);
  const facts = readFacts(props);
  const status = readStatus(facts);
  const tip = readTip(facts, status, local.failure);

  return (
    <div className="flex min-w-max flex-1 items-center gap-2" data-testid="suggest-bar">
      {facts.choosing && <Choices facts={facts} local={local} />}
      {facts.pending && !facts.parked && <Answering facts={facts} />}
      <StatusPhrase status={status} chooser={chooserFor(facts)} />
      {tip.length > 0 && (
        <InfoTip label="About Suggest" describe testId="suggest-info" contentTestId="suggest-tip-card" descriptionTestId="suggest-tip">
          {tip.map(([key, line]) => (
            <span key={key} className="block">
              {line}
            </span>
          ))}
        </InfoTip>
      )}
      <StatusAction facts={facts} status={status} />
      <DetectAll facts={facts} />
      <DetectOutline facts={facts} />
      <ConfidenceFloor facts={facts} />
      <Detail facts={facts} />
      {props.classSlot !== undefined && (
        <>
          <Divider />
          {props.classSlot}
        </>
      )}
      <ShapeChoice facts={facts} afterClass={props.classSlot !== undefined} />
      <Decisions facts={facts} status={status} />
    </div>
  );
}

/** Everything the bar reads off its props, decided once. */
interface Facts {
  readonly props: SuggestBarProps;
  readonly session: SuggestionState;
  /** A browser runtime is wired at all — the one place this fact is decided. */
  readonly runtimeWired: boolean;
  readonly parked: boolean;
  readonly pending: boolean;
  readonly blocker: TargetBlocker | null;
  readonly target: "server" | "browser";
  /** Where it runs, which model, which shape: only once nothing is pending. */
  readonly choosing: boolean;
  /** Browser is chosen and has no model to answer with yet. */
  readonly localUnacquired: boolean;
  /** …and is getting one ready: downloading, installed, or loading. */
  readonly localBusy: boolean;
  readonly catalogModel: BrowserModelCatalogEntry | undefined;
  readonly readyTarget: BrowserSuggestionTarget | undefined;
  readonly acquisition: BrowserModelAcquisition | undefined;
}

function readFacts(props: SuggestBarProps): Facts {
  const { session, activeTarget, browserModels } = props;
  // The one place this fact is decided. Repeating it at both the blocker's
  // precedence and the target switch risked them drifting apart — the guard
  // once fired on a wired runtime's own "not-ready" and blanked out the Browser
  // control it should have deferred to.
  const runtimeWired =
    props.runtimeWired === true ||
    props.browserTargets !== undefined || props.browserAcquisitions !== undefined || browserModels !== undefined;
  const parked = isParked(session);
  const pending = hasPending(session);
  const blocker = props.blocker ?? null;
  const target = activeTarget?.kind ?? "server";
  const activeModel =
    activeTarget?.kind === "browser" ? browserModels?.find((model) => model.id === activeTarget.targetId) : undefined;
  return {
    props,
    session,
    runtimeWired,
    parked,
    pending,
    blocker,
    target,
    // Parked has nothing to choose for, and a blocker with no runtime wired
    // leaves nothing to choose between.
    choosing: !parked && !pending && !(!runtimeWired && blocker !== null && blocker !== "pick-model"),
    // The click this bar would otherwise invite is a silent no-op — the host holds
    // no executor for an unready browser target — so the invitation is replaced by
    // the Download beside it.
    localUnacquired: runtimeWired && target === "browser" && blocker === "not-ready",
    localBusy: activeModel !== undefined && BUSY_STATES.has(activeModel.state),
    catalogModel: browserModels?.[0],
    readyTarget: props.browserTargets?.[0],
    acquisition: props.browserAcquisitions?.[0],
  };
}

const BUSY_STATES: ReadonlySet<BrowserModelCatalogEntry["state"]> = new Set(["downloading", "installed", "activating"]);

/** The reading's phrase, most-blocking first. */
function readStatus(facts: Facts): Status | null {
  const { session, blocker } = facts;
  /*
    Parked outranks even the blocker. A connection this tool will not use is not
    the thing standing in the way, and "getting the model ready" over a class
    that could never hold the answer would be the wrong phrase twice: it reports
    progress towards something that is not going to happen, and it hides the one
    choice the person can change.
  */
  if (facts.parked) return parkedStatus(facts.props.heldClass);
  // The blocker outranks everything else: a session over a workspace with no
  // usable connection has nothing to report about a request it never made.
  // Only with no runtime wired — once one is, the blocker is `Backend`'s alone.
  const detection = isDetection(session);
  if (!detection && !facts.runtimeWired && blocker !== null) return blockerStatus(blocker);
  if (detection && session.status === "none" && canLowerFloor(facts)) return NONE_ABOVE_FLOOR;
  const answer = (detection ? DETECTION_STATUS[session.status] : undefined) ?? SESSION_STATUS[session.status];
  if (answer !== undefined) return answer;
  if (isProposed(session)) {
    const total = session.suggestions.length;
    const labeled = alreadyLabeledCount(session);
    if (!detection) {
      return labeled === 0
        ? { testId: "suggest-shown", tone: "calm", phrase: "Proposed shape" }
        : { testId: "suggest-shown", tone: "calm", phrase: `${ALREADY_LABELED} · accept to add it anyway`, short: ALREADY_LABELED };
    }
    const count = chosenCount(session);
    if (count === 0 && labeled === total) {
      return {
        testId: "suggest-shown",
        tone: "calm",
        phrase: `${ALREADY_LABELED} · choose one to add it anyway`,
        short: ALREADY_LABELED,
        reasonId: ACCEPT_REASON_ID,
      };
    }
    return count === 0
      ? { testId: "suggest-shown", tone: "calm", phrase: "Choose a candidate to accept", short: "None chosen", reasonId: ACCEPT_REASON_ID }
      : { testId: "suggest-shown", tone: "calm", phrase: `${count} of ${total} chosen${labeled === 0 ? "" : ` · ${labeled} already labeled`}` };
  }
  return idleStatus(facts);
}

function parkedStatus(heldClass: string | null): Status {
  return {
    testId: "suggest-parked",
    tone: "calm",
    phrase: heldClass === null ? "Nothing selected to suggest for" : `“${heldClass}” cannot hold a suggestion`,
  };
}

/**
 * The readings the session's status alone decides. `asking` is said from the
 * frame the request leaves; the floor that stops it leaving too *soon* lives in
 * `usePendingIndicator`, not here.
 */
const SESSION_STATUS: Partial<Record<SuggestionState["status"], Status>> = {
  refused: { testId: "suggest-refused", tone: "warn", phrase: "Suggestion refused" },
  asking: { testId: "suggest-asking", tone: "busy", phrase: "Looking at that…" },
  none: { testId: "suggest-none", tone: "calm", phrase: "Nothing to suggest there" },
};

/** Where a detection reads differently from a point answer. */
const DETECTION_STATUS: Partial<Record<SuggestionState["status"], Status>> = {
  refused: { testId: "suggest-refused", tone: "warn", phrase: "Detection refused" },
  asking: { testId: "suggest-asking", tone: "busy", phrase: "Detecting…" },
  none: { testId: "suggest-none", tone: "calm", phrase: "Nothing detected" },
};

/** Nothing detected, where a lower floor is left to try. */
const NONE_ABOVE_FLOOR: Status = {
  testId: "suggest-none",
  tone: "calm",
  phrase: "Nothing detected · try a lower confidence",
  short: "Nothing detected",
};

/** The first read of what this browser can run: a click then sends nothing, so none is invited. */
const BROWSER_CHECKING: Status = { testId: "suggest-checking", tone: "busy", phrase: "Checking this browser…" };

function idleStatus(facts: Facts): Status | null {
  // Whether `Backend` is the side a person is looking at and `blocker` is about
  // it. Of the Browser side only `choose-target` and the first read are said here.
  if (facts.runtimeWired && facts.target === "server" && facts.blocker !== null) return blockerStatus(facts.blocker);
  if (facts.target === "browser" && facts.blocker === "choose-target") return blockerStatus("choose-target");
  if (facts.target === "browser" && facts.blocker === "checking") return BROWSER_CHECKING;
  if (!facts.localUnacquired) {
    return { testId: "suggest-idle", tone: "calm", phrase: "Click the thing you want", invitation: true };
  }
  // While it is downloading or loading the Browser control already says so, in
  // the same words; a second copy beside it would be the same fact twice.
  return facts.localBusy ? null : { testId: "suggest-idle-unacquired", tone: "calm", phrase: "Model not downloaded" };
}

/** The card behind the ⓘ: every sentence the current reading needs, verbatim. */
function readTip(facts: Facts, status: Status | null, failure: Failure | null): readonly TipLine[] {
  const { session } = facts;
  if (facts.parked) {
    return [
      [
        "parked",
        "A suggestion comes back as a box or a polygon. Pick a class that holds one and the tool carries on from here — it is still armed.",
      ],
    ];
  }
  if (status?.blocker !== undefined) return [["blocker", BLOCKER_COPY[status.blocker].body]];
  if (session.status === "refused") {
    return [
      // The server's sentence, verbatim. It is the one that carries the install
      // command when the cause is a missing extra.
      ["refusal", facts.props.refusal ?? session.refusal ?? ""],
      isDetection(session)
        ? ["clicks", "Press Esc to clear it, Detect all to retry, or click the thing you want."]
        : ["clicks", "Your clicks are still here — press Esc to clear them, or click again to retry."],
    ];
  }
  if (isDetection(session)) return detectionTip(facts);
  if (session.status === "asking") return askingTip(facts.props.pendingEscalated === true);
  if (session.status === "none") return [["none", noneTip(session, facts.props.onTolerance !== undefined)]];
  if (isProposed(session)) return [...labeledTip(session), ["shown", REFINEMENT_GUIDANCE]];
  return [
    ...idleTip(facts, status),
    ...(facts.choosing && facts.target === "browser" && facts.blocker !== "choose-target" ? localTip(facts, failure) : []),
    ...detectTip(facts),
  ];
}

function labeledTip(session: SuggestionState): readonly TipLine[] {
  const labeled = sessionLabeledProse(session);
  return labeled === null ? [] : [["labeled", labeled]];
}

function canLowerFloor(facts: Facts): boolean {
  const chosen = facts.props.detectFloor;
  return chosen !== undefined && !isLowestFloor(chosen.floor);
}

function detectionTip(facts: Facts): readonly TipLine[] {
  const { session } = facts;
  const name = session.labelClass ?? "";
  if (session.status === "none") {
    const next = canLowerFloor(facts)
      ? "Choose a lower Confidence on this bar and detect again, or click the thing you want."
      : "Click the thing you want.";
    return [["none", `The model found no “${name}” here above the confidence floor. Nothing was written. ${next}`]];
  }
  if (isProposed(session)) {
    return [
      ...labeledTip(session),
      ["choose", "Click a candidate, or use the list, to leave it out — only the chosen ones are accepted."],
      ["discard", "Esc discards every candidate. Nothing is written until you accept."],
    ];
  }
  return [];
}

/** An empty or refused detection, where Detect all is offered again. */
function retryable(session: SuggestionState): boolean {
  return isDetection(session) && (session.status === "none" || session.status === "refused");
}

function detectTip(facts: Facts): readonly TipLine[] {
  const detect = facts.props.detect;
  if (detect === undefined || facts.parked || facts.pending) return [];
  if (detect.blocker !== null) return [["detect", DETECT_BLOCKER_COPY[detect.blocker]]];
  const detector = activeDetector(facts.props);
  const who = detector === undefined ? "the server's detection model" : detector.name;
  return [["detect", `Detect all asks ${who} for every “${facts.session.labelClass ?? ""}” on this image.`]];
}

/**
 * The route's own note, said where it matters: the first click on a frame pays
 * for reading the whole image and every later one is nearly free. Held back
 * until the wait is long enough to plausibly *be* that first click — printed on
 * a fast one it explains a delay nobody experienced.
 */
function askingTip(escalated: boolean): readonly TipLine[] {
  return escalated ? [["cold-start", "The first click on a frame is the slow one — refining after it is quick."]] : [];
}

function noneTip(session: SuggestionState, canAdjust: boolean): ReactNode {
  return (
    <>
      Click nearer the middle of the object, or add another point. Alt-click marks something that is{" "}
      <em>not</em> part of it.
      {hasAdjustments(session) && canAdjust && " The Detail setting still applies — step one back."}
    </>
  );
}

function idleTip(facts: Facts, status: Status | null): readonly TipLine[] {
  const lines: TipLine[] = [];
  if (status?.testId === "suggest-idle") {
    lines.push([
      "idle",
      `One click proposes a shape for “${facts.session.labelClass ?? ""}”. Alt-click marks something that is not part of it.`,
    ]);
  }
  if (facts.localUnacquired) {
    lines.push([
      "unacquired",
      facts.localBusy
        ? "Browser is getting the selected model ready. A click will work once loading finishes."
        : "Browser has nothing to answer with yet, so a click does nothing. Download it, or switch back to Backend.",
    ]);
  }
  return lines;
}

/** What Browser has to add: what the model is, and anything true of its storage. */
function localTip(facts: Facts, failure: Failure | null): readonly TipLine[] {
  const { catalogModel: model, acquisition } = facts;
  const lines: TipLine[] = [];
  if (model !== undefined) {
    lines.push([
      "model",
      `${model.label} · ~${megabytes(model.bytes)} MB · ${model.license} · from ${model.source.label}. Runs in this browser, so the picture and the clicks stay on this machine.`,
    ]);
    const verdict = unadmitted(model);
    if (verdict !== null) {
      lines.push([
        "admission",
        `${ADMISSION_WORD[verdict.state]}: ${admissionProse(verdict.state, verdict.reason)} It stays offered here, downloaded only when you ask.`,
      ]);
    }
    lines.push(...storageNotes(model));
  } else if (acquisition !== undefined && facts.readyTarget === undefined) {
    lines.push(["model", `${acquisition.label} · ~${megabytes(acquisition.approxBytes)} MB. Runs in this browser.`]);
  }
  const said = failure ?? catalogFailure(model?.error);
  if (said !== null) lines.push(["failure", said.long]);
  return lines;
}

type Admission = NonNullable<BrowserModelCatalogEntry["admission"]>;

/** The server catalog's words for a verdict short of admitted. */
const ADMISSION_WORD: Readonly<Record<Exclude<Admission["state"], "admitted">, string>> = {
  pending: "Pending review",
  denied: "Not admitted",
};

function unadmitted(model: BrowserModelCatalogEntry): (Admission & { readonly state: "pending" | "denied" }) | null {
  const verdict = model.admission;
  return verdict === undefined || verdict.state === "admitted" ? null : (verdict as Admission & { readonly state: "pending" | "denied" });
}

function storageNotes(model: BrowserModelCatalogEntry): readonly TipLine[] {
  const lines: TipLine[] = [];
  if (model.state === "ready" && model.storage === "session") {
    lines.push(["session-only", "Ready for this session, but it was not saved in this browser."]);
  }
  if (model.storage === "unknown") {
    lines.push(["storage-unknown", "Browser storage could not be checked. Remove this model to clear any saved files."]);
  }
  if (model.warning !== undefined && model.warning !== model.error) {
    lines.push(["catalog-warning", "The model registry could not be checked. A saved model can still run on this device."]);
  }
  return lines;
}

/** The story of one browser-model operation in flight, and how it failed. */
interface LocalOperations {
  readonly acquiring: boolean;
  readonly removing: boolean;
  readonly failure: Failure | null;
  readonly acquireModel?: (id: string) => void;
  readonly acquire?: () => void;
  readonly remove?: (id: string) => void;
}

/**
 * `acquire()` and `remove()` are not reactive, so the UI owns the story of one
 * attempt. Held at the bar rather than in the Browser control because the ⓘ's card
 * has to be able to say how it failed too.
 */
function useLocalOperations({
  browserAcquisitions,
  onAcquireBrowserModel,
  onRemoveBrowserModel,
  onAcquired,
}: SuggestBarProps): LocalOperations {
  const [acquiring, setAcquiring] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const acquisition = browserAcquisitions?.[0];

  function run(work: () => Promise<void>, failed: Failure, onDone?: () => void): void {
    setAcquiring(true);
    setFailure(null);
    work().then(
      () => {
        setAcquiring(false);
        onDone?.();
      },
      () => {
        setAcquiring(false);
        setFailure(failed);
      },
    );
  }

  function remove(id: string): void {
    if (onRemoveBrowserModel === undefined) return;
    setRemoving(true);
    setFailure(null);
    onRemoveBrowserModel(id).then(
      () => setRemoving(false),
      () => {
        setRemoving(false);
        setFailure({ short: "Couldn't remove", long: "That model could not be removed. Try again." });
      },
    );
  }

  return {
    acquiring,
    removing,
    failure,
    ...(onAcquireBrowserModel === undefined
      ? {}
      : {
          acquireModel: (id: string) =>
            run(() => onAcquireBrowserModel(id), { short: "Download failed", long: "That download failed. Try again." }),
        }),
    ...(acquisition === undefined
      ? {}
      : {
          acquire: () =>
            run(() => acquisition.acquire(), { short: "Download failed", long: "Download failed. Try again." }, onAcquired),
        }),
    ...(onRemoveBrowserModel === undefined ? {} : { remove }),
  };
}

/** Where the click runs, and the model answering it — drawn only while choosing. */
function Choices({ facts, local }: { readonly facts: Facts; readonly local: LocalOperations }): JSX.Element {
  const { props, target, runtimeWired } = facts;

  function chooseTarget(next: "server" | "browser"): void {
    if (next === "server") {
      props.onChooseTarget?.({ kind: "server", connectionId: props.connectionId ?? "" });
      return;
    }
    const targetId = facts.readyTarget?.id ?? facts.catalogModel?.id ?? facts.acquisition?.id;
    if (targetId !== undefined) props.onChooseTarget?.({ kind: "browser", targetId });
  }

  return (
    <>
      {runtimeWired && (
        <EnvironmentSelect
          target={facts.blocker === "choose-target" ? null : target}
          browserUnavailable={props.browserUnavailable ?? null}
          onChange={chooseTarget}
          onReturnFocus={props.onReturnFocus}
        />
      )}
      {target === "server" && (facts.blocker === null || facts.blocker === "pick-model") && <Through props={props} />}
      {/*
        Never gated on `blocker` — a server-side "not-ready"/"no-connections" is a
        fact about `Backend` and says nothing about whether this browser can run
        something. It reads only the runtime's own lists.
      */}
      {runtimeWired && target === "browser" && facts.blocker !== "choose-target" && (
        <LocalModel
          model={facts.catalogModel}
          target={facts.readyTarget}
          acquisition={facts.acquisition}
          local={local}
          failure={local.failure ?? catalogFailure(facts.catalogModel?.error)}
        />
      )}
    </>
  );
}

/**
 * One live region for every phrase, mounted for the whole session so a change is announced.
 *
 * Over a plural proposal the phrase is the count, and the count opens the list
 * that changes it — one line, not a total beside a tally.
 */
function StatusPhrase({
  status,
  chooser,
}: {
  readonly status: Status | null;
  readonly chooser: ((phrase: ReactNode) => ReactNode) | null;
}): JSX.Element {
  const onCanvas = status?.testId === "suggest-asking";
  return (
    <span
      role="status"
      className={cn(
        "flex shrink-0 items-center gap-1.5 whitespace-nowrap text-sm",
        status?.tone === "warn" ? "text-foreground" : "text-muted-foreground",
      )}
      data-testid="suggest-status"
      data-tone={status?.tone ?? "calm"}
    >
      {status !== null && (
        <span className="flex items-center gap-1.5" data-testid={status.testId}>
          {status.tone === "warn" && <TriangleAlert className="size-4 shrink-0 text-warning" aria-hidden="true" />}
          {status.tone === "busy" && (
            <Loader2
              className={cn("shrink-0 animate-spin motion-reduce:animate-none", onCanvas ? "size-3.5" : "size-4")}
              aria-hidden="true"
            />
          )}
          {/*
            While a model is asked the picture carries the wait (`CanvasSuggestionWait`),
            so the words leave the eye here and stay for a screen reader: one live
            region, one announcement.
          */}
          {chooser === null ? (
            <span className={onCanvas ? "sr-only" : undefined}>
              <PhraseText status={status} />
            </span>
          ) : (
            chooser(<PhraseText status={status} />)
          )}
        </span>
      )}
    </span>
  );
}

function PhraseText({ status }: { readonly status: Status }): JSX.Element {
  if (status.invitation === true) return <span className="@max-[48rem]:sr-only">{status.phrase}</span>;
  if (status.short === undefined) return <span id={status.reasonId}>{status.phrase}</span>;
  return (
    <span id={status.reasonId}>
      <span className="@max-[48rem]:hidden">{status.phrase}</span>
      <span className="hidden @max-[48rem]:inline">{status.short}</span>
    </span>
  );
}

/** The way out the phrase names, beside it: put the tool away, or set one up. */
function StatusAction({ facts, status }: { readonly facts: Facts; readonly status: Status | null }): JSX.Element | null {
  const { onDiscard, onConfigure } = facts.props;
  if (facts.parked) {
    /*
      No `Esc` chip beside it, unlike the other take-backs here. The chord is a
      substitution the canvas makes while something is pending, and a parked
      session has nothing pending — so printing the key would be printing one
      that does nothing. This button is the way out, and it is why the dimmed
      strip button is not a trap.
    */
    return (
      <Button
        variant="ghost"
        size="sm"
        className="h-8 shrink-0"
        data-testid="suggest-discard"
        onMouseDown={keepCanvasFocus}
        onClick={onDiscard}
      >
        <X aria-hidden="true" />
        Put the tool away
      </Button>
    );
  }
  // The action's *destination* is the host's, so its absence removes the
  // control and leaves the explanation — never a dead button.
  const action = status?.blocker === undefined ? null : BLOCKER_COPY[status.blocker].action;
  if (action === null || onConfigure === undefined) return null;
  return (
    <Button
      variant="outline"
      size="sm"
      className="h-8 shrink-0"
      data-testid="suggest-configure"
      onMouseDown={keepCanvasFocus}
      onClick={onConfigure}
    >
      {action}
    </Button>
  );
}

/** Detail, once an answer on screen declared it and the host can apply it. */
function Detail({ facts }: { readonly facts: Facts }): JSX.Element | null {
  const { session, props } = facts;
  const onTolerance =
    (session.status === "shown" || session.status === "none") && hasAdjustments(session) ? props.onTolerance : undefined;
  if (onTolerance === undefined) return null;
  return (
    <>
      <Divider />
      <SuggestDetail
        session={session}
        color={props.classColor ?? "currentColor"}
        onTolerance={onTolerance}
        onReturnFocus={props.onReturnFocus}
      />
    </>
  );
}

const SHAPE_LABEL: Readonly<Record<SuggestibleGeometryType, string>> = { bbox: "Box", polygon: "Polygon" };

/**
 * Box or polygon, after the class it is for: a select, offered only while
 * choosing and only for a class the schema declares both for.
 */
function ShapeChoice({ facts, afterClass }: { readonly facts: Facts; readonly afterClass: boolean }): JSX.Element | null {
  const { props } = facts;
  const shape = facts.choosing && props.shape !== undefined && props.shape.kinds.length >= 2 ? props.shape : null;
  if (shape === null) return null;
  return (
    <>
      {!afterClass && <Divider />}
      <BarSelect
        value={shape.value}
        options={shape.kinds.map((kind) => ({
          value: kind,
          label: SHAPE_LABEL[kind],
          icon: <GeometryIcon tool={kind} size={14} />,
          testId: `suggest-shape-${kind}`,
        }))}
        onChange={shape.onChoose}
        label="Shape"
        display={
          shape.value === null ? (
            <span className="text-muted-foreground">Shape</span>
          ) : (
            <>
              <GeometryIcon tool={shape.value} size={14} />
              <span className="@max-[48rem]:sr-only">{SHAPE_LABEL[shape.value]}</span>
            </>
          )
        }
        testId="suggest-shape"
        width="w-36"
        onReturnFocus={props.onReturnFocus}
      />
    </>
  );
}

/** On a narrow bar the class in hand comes first, so the detection controls are what scrolls away. */
const AFTER_CLASS_WHEN_NARROW = "@max-[48rem]:order-1";

/**
 * Detect all, beside the phrase, only while nothing is pending: pressing it over
 * a proposal would discard that proposal for a question nobody on screen asked.
 * Disabled with its reason where no ready detection model fits the class.
 */
function DetectAll({ facts }: { readonly facts: Facts }): JSX.Element | null {
  const detect = facts.props.detect;
  if (detect === undefined || facts.parked || (facts.pending && !retryable(facts.session))) return null;
  const blocked = detect.blocker !== null;
  const prompt = facts.props.heldClass;
  return (
    <>
      <Button
        variant="outline"
        size="sm"
        className={cn("h-8 shrink-0", AFTER_CLASS_WHEN_NARROW)}
        data-testid="suggest-detect"
        title={prompt === null || blocked ? undefined : `Detect all asks for “${prompt}”`}
        disabled={blocked}
        aria-describedby={blocked ? DETECT_REASON_ID : undefined}
        onMouseDown={keepCanvasFocus}
        onClick={detect.onDetect}
      >
        <ScanSearch aria-hidden="true" />
        <span className="@max-[48rem]:sr-only">Detect all</span>
        {prompt !== null && !blocked && (
          <span
            className="max-w-[10rem] truncate font-normal text-muted-foreground @max-[48rem]:sr-only"
            data-testid="suggest-detect-prompt"
          >
            “{prompt}”
          </span>
        )}
      </Button>
      {/*
        Principle 9: a disabled control says why beside it. A few words on the
        bar, and the whole sentence as the button's description.
      */}
      {detect.blocker !== null && (
        <span
          id={DETECT_REASON_ID}
          className={cn("shrink-0 text-xs whitespace-nowrap text-muted-foreground", AFTER_CLASS_WHEN_NARROW)}
          data-testid="suggest-detect-reason"
        >
          <span aria-hidden="true">{DETECT_BLOCKER_SHORT[detect.blocker]}</span>
          <span className="sr-only">{DETECT_BLOCKER_COPY[detect.blocker]}</span>
        </span>
      )}
    </>
  );
}

/**
 * Detect and outline, beside Detect all and on the same terms: only while nothing is
 * pending. It exists only where a ready pair does, so it has no disabled state to explain.
 */
function DetectOutline({ facts }: { readonly facts: Facts }): JSX.Element | null {
  const outline = facts.props.outline;
  if (outline === undefined || facts.parked || (facts.pending && !retryable(facts.session))) return null;
  const prompt = facts.props.heldClass;
  const { outliner } = outline;
  return (
    <>
      <Button
        variant="outline"
        size="sm"
        className={cn("h-8 shrink-0", AFTER_CLASS_WHEN_NARROW)}
        data-testid="suggest-detect-outline"
        title={
          outliner === null
            ? undefined
            : `${prompt === null ? "Finds the class" : `Finds “${prompt}”`} with ${outline.detector.name}, then outlines each with ${outliner.name}`
        }
        disabled={outliner === null}
        aria-describedby={outliner === null ? OUTLINER_REASON_ID : undefined}
        onMouseDown={keepCanvasFocus}
        onClick={outline.onRun}
      >
        <Shapes aria-hidden="true" />
        <span className="@max-[48rem]:sr-only">Detect and outline</span>
      </Button>
      {outliner === null && (
        <span id={OUTLINER_REASON_ID} className="sr-only" data-testid="suggest-outliner-reason">
          The outliner this project last used cannot outline here now. Pick one in Outline with.
        </span>
      )}
      {(outline.outliners.length > 1 || outliner === null) && (
        <span className={cn("flex shrink-0", AFTER_CLASS_WHEN_NARROW)}>
          <BarSelect
            value={outliner?.id ?? null}
            options={outline.outliners.map((one) => ({
              value: one.id,
              label: one.name,
              description: runsLine(one),
              icon: <OriginLogo origin={one.origin} className="size-3.5" decorative />,
              testId: `suggest-outliner-${one.id}`,
            }))}
            onChange={outline.onChooseOutliner}
            label={`Outline with: ${outliner?.name ?? "choose one"}`}
            display={
              <>
                <span className="text-muted-foreground @max-[48rem]:sr-only">Outline with</span>
                <span className="max-w-32 truncate">{outliner?.name ?? "Choose"}</span>
              </>
            }
            testId="suggest-outliner"
            width="w-64"
            onReturnFocus={facts.props.onReturnFocus}
          />
        </span>
      )}
    </>
  );
}

/** The floor both detections ask with, wherever one of them can be pressed. */
function ConfidenceFloor({ facts }: { readonly facts: Facts }): JSX.Element | null {
  const { detect, outline, detectFloor } = facts.props;
  const offered = (detect !== undefined && detect.blocker === null) || outline !== undefined;
  if (detectFloor === undefined || !offered || facts.parked || (facts.pending && !retryable(facts.session))) return null;
  return (
    // Last on a narrow bar, where the class in hand must not be the part that scrolls away.
    <span className="flex shrink-0 @max-[48rem]:order-1">
      <BarSelect
        value={String(detectFloor.floor)}
        options={DETECT_FLOORS.map((floor) => ({
          value: String(floor),
          label: floorLabel(floor),
          ...(floor === DEFAULT_DETECT_FLOOR ? { description: "Default" } : {}),
          icon: null,
          testId: `suggest-floor-${floorLabel(floor)}`,
        }))}
        onChange={(value) => detectFloor.onChoose(Number(value))}
        label={`Confidence: ${floorLabel(detectFloor.floor)}. Lower finds more, with more mistakes`}
        display={
          <>
            <span className="text-muted-foreground @max-[48rem]:sr-only">Confidence</span>
            <span className="tabular-nums">{floorLabel(detectFloor.floor)}</span>
          </>
        }
        testId="suggest-floor"
        onReturnFocus={facts.props.onReturnFocus}
      />
    </span>
  );
}

const ACCEPT_REASON_ID = "suggest-accept-reason";
const OUTLINER_REASON_ID = "suggest-outliner-reason";

/**
 * The count's list, for a detection on screen. Gated on the session being a
 * detection rather than on how many candidates it has, so a lone candidate that
 * was let go can still be taken back.
 */
function chooserFor(facts: Facts): ((phrase: ReactNode) => ReactNode) | null {
  const { session, props } = facts;
  const onToggle = props.onToggleSuggestion;
  if (onToggle === undefined || !isDetection(session) || !isProposed(session)) return null;
  return (phrase) => <Chosen session={session} phrase={phrase} onToggle={onToggle} onReturnFocus={props.onReturnFocus} />;
}

/**
 * Which candidates Accept will write, as a list to tick.
 *
 * A menu rather than a row of chips: an answer can carry many candidates, and the
 * bar is one line. It stays open across ticks, and hands the keyboard back to
 * the canvas when it closes so Enter accepts rather than reopening it.
 */
function Chosen({
  session,
  phrase,
  onToggle,
  onReturnFocus,
}: {
  readonly session: SuggestionState;
  readonly phrase: ReactNode;
  readonly onToggle: (index: number) => void;
  readonly onReturnFocus: (() => void) | undefined;
}): JSX.Element {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          className="h-8 shrink-0 gap-1 px-2 text-sm font-normal tabular-nums"
          data-testid="suggest-chosen"
          aria-label={chooserName(session)}
          onMouseDown={keepCanvasFocus}
        >
          {phrase}
          <ChevronDown aria-hidden="true" className="size-3 text-muted-foreground" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent
        align="start"
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          onReturnFocus?.();
        }}
      >
        <DropdownMenuLabel className="text-xs font-normal text-muted-foreground">Accept these candidates</DropdownMenuLabel>
        {session.suggestions.map((one, index) =>
          one.id === undefined ? null : (
            <DropdownMenuCheckboxItem
              key={one.id}
              checked={session.chosen[index] === true}
              data-testid={`suggest-chosen-${index}`}
              onSelect={(event) => event.preventDefault()}
              onCheckedChange={() => onToggle(index)}
            >
              <span className="flex flex-col">
                <span>{candidateLabel(one, index)}</span>
                {one.alreadyLabeled === true && <span className="text-xs text-muted-foreground">{ALREADY_LABELED}</span>}
              </span>
            </DropdownMenuCheckboxItem>
          ),
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/** The trigger's accessible name: what pressing it does, then the count it shows. */
function chooserName(session: SuggestionState): string {
  const count = chosenCount(session);
  const total = session.suggestions.length;
  return count === 0
    ? `Choose candidates to accept — none of ${total} chosen`
    : `Choose candidates to accept — ${count} of ${total} chosen`;
}

/** `car 2 · 83%` — its own score, so two candidates can be told apart; `· outline 91%` where a segmenter scored it too. */
function candidateLabel(one: SuggestionState["suggestions"][number], index: number): string {
  const name = `${one.labelClass ?? "Candidate"} ${index + 1}`;
  const scored = one.confidence === null ? name : `${name} · ${Math.round(one.confidence * 100)}%`;
  return one.maskConfidence === undefined ? scored : `${scored} · outline ${Math.round(one.maskConfidence * 100)}%`;
}

/**
 * The bar's far end: *Clear*, where something is pending and nothing is on the
 * canvas to decide about — still asking, found nothing, refused. Where a
 * proposal is on the canvas its own bars carry Accept and Discard, so this
 * renders nothing rather than a second copy of them.
 */
function Decisions({ facts, status }: { readonly facts: Facts; readonly status: Status | null }): JSX.Element {
  const clearable =
    !facts.parked && facts.pending && !proposalOnCanvas(facts.session) && status?.blocker === undefined;
  return (
    <span className="ml-auto flex shrink-0 items-center gap-1.5 pl-2 @max-[48rem]:order-2">
      {clearable && (
        <Button variant="ghost" size="sm" className="h-8" data-testid="suggest-discard" onMouseDown={keepCanvasFocus} onClick={facts.props.onDiscard}>
          <X aria-hidden="true" />
          <span className="@max-[48rem]:sr-only">Clear</span>
          <Kbd className="@max-[48rem]:hidden">Esc</Kbd>
        </Button>
      )}
    </span>
  );
}

function Divider(): JSX.Element {
  return <span aria-hidden="true" className="mx-0.5 h-5 w-px shrink-0 bg-border" />;
}

const ENVIRONMENT: Readonly<
  Record<"server" | "browser", { readonly label: string; readonly description: string; readonly Icon: typeof Server }>
> = {
  server: { label: "Backend", description: "Runs on the VisionSet server, on its CPU or GPU.", Icon: Server },
  browser: { label: "Browser", description: "Runs in this tab. The picture and the clicks stay here.", Icon: Laptop },
};

/**
 * Where the click runs, as a list under an icon on the bar (`BarSelect`, on the
 * page's own surface like the model list), each option saying in a line what it
 * means. Drawn only once a browser runtime is wired — with
 * nothing else to run on, Backend is not a choice.
 */
function EnvironmentSelect({
  target,
  browserUnavailable,
  onChange,
  onReturnFocus,
}: {
  /** `null` while the remembered choice cannot be asked and a new one is awaited. */
  readonly target: "server" | "browser" | null;
  readonly browserUnavailable: string | null;
  readonly onChange: (target: "server" | "browser") => void;
  readonly onReturnFocus: (() => void) | undefined;
}): JSX.Element {
  const chosen = target === null ? null : ENVIRONMENT[target];
  return (
    <BarSelect
      value={target}
      options={(["server", "browser"] as const).map((one) => {
        const Option = ENVIRONMENT[one].Icon;
        return {
          value: one,
          label: ENVIRONMENT[one].label,
          description: ENVIRONMENT[one].description,
          icon: <Option aria-hidden="true" />,
          testId: `suggest-target-${one}`,
          withheld: one === "browser" ? browserUnavailable : null,
        };
      })}
      onChange={onChange}
      label={`Runs on: ${chosen?.label ?? "choose one"}`}
      display={chosen === null ? <span>Runs on</span> : <chosen.Icon aria-hidden="true" />}
      testId="suggest-target"
      variant="ghost"
      data={{ "data-target": target ?? "none" }}
      width="w-64"
      onReturnFocus={onReturnFocus}
    />
  );
}

/** The detector Detect all goes through: the chosen one, else the first. */
function activeDetector(props: SuggestBarProps): Connection | undefined {
  const detectors = props.detectors ?? [];
  return detectors.find((one) => one.id === props.detectorId) ?? detectors[0];
}

/**
 * Which connection a click goes through: its name, or the model list where there is a choice.
 *
 * **One model, and nothing else to explain, renders no control**, which is the common case and the whole of
 * the friction argument: a picker over a single option is a decision nobody
 * has, and it would sit in the editor asking to be read on every job. What
 * stays is the name, because a person who is about to spend clicks on a
 * suggestion should be able to see what is answering them. The detectors Detect
 * all could be pointed at count towards the choice, since they are picked in
 * the same list. So does any model that cannot answer: the list is where it is
 * shown disabled with its reason, and hiding the list would hide the reason.
 *
 * A host with no `onChooseConnection` gets the name too, on the bar's standing
 * rule: an explanation with no control beats a control that does nothing.
 */
function Through({ props }: { readonly props: SuggestBarProps }): JSX.Element | null {
  const candidates = props.candidates ?? [];
  const active = activeConnection(props);
  const detectors = props.onChooseDetector === undefined ? [] : (props.detectors ?? []);
  const unavailable = props.unavailableModels ?? [];
  const hasChoice = active === undefined || candidates.length + detectors.length >= 2 || unavailable.length > 0;
  if (!hasChoice || props.onChooseConnection === undefined) return active === undefined ? null : <ThroughName active={active} />;
  return (
    <SuggestModelPicker
      outline={candidates}
      outlineId={active?.id ?? null}
      onChooseOutline={props.onChooseConnection}
      detect={detectors}
      detectId={props.detect?.blocker === "pick-model" ? null : (activeDetector(props)?.id ?? null)}
      unavailable={unavailable}
      className={props.heldClass}
      {...pickerHooks(props)}
    />
  );
}

/** The model a click goes through; none while a remembered one awaits a new pick. */
function activeConnection(props: SuggestBarProps): Connection | undefined {
  if (props.blocker === "pick-model") return undefined;
  const candidates = props.candidates ?? [];
  return candidates.find((one) => one.id === props.connectionId) ?? candidates[0];
}

function ThroughName({ active }: { readonly active: Connection }): JSX.Element {
  return (
    <span
      className="flex max-w-48 shrink-0 items-center gap-1.5 truncate text-sm text-muted-foreground"
      title={active.model_id}
      data-testid="suggest-connection"
    >
      <OriginLogo origin={active.origin} className="size-3.5" decorative />
      <span className="truncate">{active.name}</span>
    </span>
  );
}

function pickerHooks(props: SuggestBarProps) {
  return {
    ...(props.onChooseDetector === undefined ? {} : { onChooseDetector: props.onChooseDetector }),
    ...(props.onConfigure === undefined ? {} : { onManageModels: props.onConfigure }),
    ...(props.onReturnFocus === undefined ? {} : { onReturnFocus: props.onReturnFocus }),
    ...(props.catalog === undefined ? {} : { catalog: props.catalog }),
    ...(props.onModelsOpen === undefined ? {} : { onOpen: props.onModelsOpen }),
  };
}

type Pipeline = NonNullable<SuggestBarProps["outline"]>;

function answeringServer(facts: Facts, pipeline: Pipeline | undefined) {
  const { props } = facts;
  if (pipeline !== undefined) return pipeline.detector;
  if (isDetection(facts.session)) return activeDetector(props);
  if (facts.target !== "server") return undefined;
  return activeConnection(props);
}

function answeringName(
  facts: Facts,
  pipeline: Pipeline | undefined,
  server: { readonly name: string } | undefined,
): string | undefined {
  if (pipeline !== undefined) return `${pipeline.detector.name} → ${pipeline.outliner?.name ?? ""}`;
  if (server !== undefined) return server.name;
  if (facts.target !== "browser") return undefined;
  return facts.catalogModel?.label ?? facts.readyTarget?.label;
}

/**
 * Who is answering, while a request is out or its answer is on screen: the
 * model's name as plain text, since the choice is not safe to make then.
 */
function Answering({ facts }: { readonly facts: Facts }): JSX.Element | null {
  const { props } = facts;
  const pipeline = isDetection(facts.session) && props.outline?.active === true ? props.outline : undefined;
  const server = answeringServer(facts, pipeline);
  const name = answeringName(facts, pipeline, server);
  if (name === undefined) return null;
  return (
    <span
      className={`flex shrink-0 items-center gap-1.5 text-sm font-medium ${pipeline === undefined ? "max-w-48" : "max-w-80"}`}
      title={server?.model_id}
      data-testid="suggest-answering"
    >
      {server !== undefined && <OriginLogo origin={server.origin} className="size-3.5" decorative />}
      <span className="truncate">{name}</span>
    </span>
  );
}

function catalogFailure(error: string | undefined): Failure | null {
  if (error === undefined) return null;
  if (/sha-256|size mismatch|verification/i.test(error)) {
    return {
      short: "Failed verification",
      long: "This model failed verification. Download it again to use it on this device.",
    };
  }
  return { short: "Failed", long: "That browser model operation failed. Try again." };
}

function blockerStatus(blocker: TargetBlocker): Status {
  const copy = BLOCKER_COPY[blocker];
  return { testId: `suggest-${blocker}`, tone: copy.tone, phrase: copy.phrase, blocker, ...(copy.short === undefined ? {} : { short: copy.short }) };
}

function megabytes(bytes: number): number {
  return Math.round(bytes / 1_000_000);
}

/**
 * The browser model, compactly: its name, where it stands, and the one move it
 * needs — Download (with its size), or nothing while it downloads and loads.
 * Remove and the model's source sit in the small menu on its name, because they
 * are the rare moves.
 *
 * Phase F ships exactly one browser-suggestible model, so this never chooses
 * between several: it reads the catalog's entry where there is a catalog, and the
 * runtime's ready target or acquisition where there is not.
 */
function LocalModel({
  model,
  target,
  acquisition,
  local,
  failure,
}: {
  readonly model: BrowserModelCatalogEntry | undefined;
  readonly target: BrowserSuggestionTarget | undefined;
  readonly acquisition: BrowserModelAcquisition | undefined;
  readonly local: LocalOperations;
  readonly failure: Failure | null;
}): JSX.Element | null {
  if (model !== undefined) return <CatalogModel model={model} local={local} failure={failure} />;
  if (target !== undefined) {
    return (
      <div className="flex shrink-0 items-center gap-1.5" data-testid="suggest-device-section">
        <span className="shrink-0 text-xs font-medium">{target.label}</span>
        <Ready>Ready</Ready>
      </div>
    );
  }
  if (acquisition === undefined) return null;
  return (
    <div className="flex shrink-0 items-center gap-1.5" data-testid="suggest-device-section">
      <span className="shrink-0 text-xs font-medium">{acquisition.label}</span>
      {local.acquire !== undefined && (
        <DownloadButton id={acquisition.id} bytes={acquisition.approxBytes} busy={local.acquiring} onPress={local.acquire} />
      )}
      <FailureAlert failure={failure} />
    </div>
  );
}

/** A catalog model: its name and small menu, where it stands, and Download where it needs one. */
function CatalogModel({
  model,
  local,
  failure,
}: {
  readonly model: BrowserModelCatalogEntry;
  readonly local: LocalOperations;
  readonly failure: Failure | null;
}): JSX.Element {
  const { acquireModel } = local;
  return (
    <div className="flex shrink-0 items-center gap-1.5" data-testid="suggest-device-section">
      <ModelMenu model={model} removing={local.removing} {...(local.remove === undefined ? {} : { onRemove: local.remove })} />
      <AdmissionBadge model={model} />
      <ModelState model={model} removing={local.removing} />
      {(model.state === "available" || model.state === "failed") && acquireModel !== undefined && (
        <DownloadButton id={model.id} bytes={model.bytes} busy={local.acquiring} onPress={() => acquireModel(model.id)} />
      )}
      <FailureAlert failure={failure} />
    </div>
  );
}

/** The model's name, opening the rare moves: where it comes from, and Remove. */
function ModelMenu({
  model,
  removing,
  onRemove,
}: {
  readonly model: BrowserModelCatalogEntry;
  readonly removing: boolean;
  readonly onRemove?: (id: string) => void;
}): JSX.Element {
  const canRemove = model.storage !== "none" || model.state === "installed" || model.state === "ready";
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          className="h-8 max-w-48 gap-1 px-2 text-xs"
          aria-label={`${model.label}, model options`}
          data-testid="suggest-device-menu"
        >
          <span className="truncate font-medium">{model.label}</span>
          <ChevronDown aria-hidden="true" className="size-3 text-muted-foreground" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-64">
        <DropdownMenuLabel className="text-xs font-normal text-muted-foreground">
          ~{megabytes(model.bytes)} MB · {model.license}
        </DropdownMenuLabel>
        <DropdownMenuItem asChild>
          <a href={model.source.href} target="_blank" rel="noreferrer">
            Source: {model.source.label}
          </a>
        </DropdownMenuItem>
        {canRemove && onRemove !== undefined && (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuItem
              variant="destructive"
              disabled={removing}
              data-testid={`suggest-device-remove-${model.id}`}
              onSelect={() => onRemove(model.id)}
            >
              Remove from this browser
            </DropdownMenuItem>
          </>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/** The admission verdict, as the New model list badges a server entry; the ⓘ's card says why. */
function AdmissionBadge({ model }: { readonly model: BrowserModelCatalogEntry }): JSX.Element | null {
  const verdict = unadmitted(model);
  if (verdict === null) return null;
  return (
    <Badge variant="quiet" className="shrink-0" data-testid="suggest-device-admission" data-state={verdict.state}>
      {ADMISSION_WORD[verdict.state]}
    </Badge>
  );
}

/** Where the model stands, in a word — the catalog's state, or a remove in flight. */
function ModelState({ model, removing }: { readonly model: BrowserModelCatalogEntry; readonly removing: boolean }): JSX.Element | null {
  if (removing) return <Working>Removing…</Working>;
  if (model.state === "downloading") return <Working>Downloading…</Working>;
  if (model.state === "activating") return <Working>Loading…</Working>;
  if (model.state === "installed") return <span className="shrink-0 text-xs text-muted-foreground">Installed</span>;
  if (model.state !== "ready") return null;
  // Usable now, but not kept: said without claiming the model is installed.
  return model.storage === "session" ? <Ready testId="suggest-device-session-only">Ready, not saved</Ready> : <Ready>Ready</Ready>;
}

/** A failure in a word or two; its sentence is in the ⓘ's card. Never swallowed. */
function FailureAlert({ failure }: { readonly failure: Failure | null }): JSX.Element | null {
  if (failure === null) return null;
  return (
    <span role="alert" className="shrink-0 whitespace-nowrap text-xs text-destructive" data-testid="suggest-device-failure">
      {failure.short}
    </span>
  );
}

function DownloadButton({
  id,
  bytes,
  busy,
  onPress,
}: {
  readonly id: string;
  readonly bytes: number;
  readonly busy: boolean;
  readonly onPress: () => void;
}): JSX.Element {
  return (
    <Button
      type="button"
      variant="outline"
      size="sm"
      className="h-8 shrink-0 gap-1.5 text-xs"
      data-testid={`suggest-device-acquire-${id}`}
      aria-label={busy ? "Downloading to this browser" : `Download to this browser, ${megabytes(bytes)} MB`}
      disabled={busy}
      onMouseDown={keepCanvasFocus}
      onClick={onPress}
    >
      {busy ? (
        <>
          <Loader2 aria-hidden="true" className="animate-spin" />
          Downloading…
        </>
      ) : (
        <>
          Download
          <span className="tabular-nums text-muted-foreground">{megabytes(bytes)} MB</span>
        </>
      )}
    </Button>
  );
}

function Working({ children }: { readonly children: ReactNode }): JSX.Element {
  return (
    <span className="flex shrink-0 items-center gap-1 whitespace-nowrap text-xs text-muted-foreground">
      <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
      {children}
    </span>
  );
}

function Ready({ children, testId }: { readonly children: ReactNode; readonly testId?: string }): JSX.Element {
  return (
    <span className="flex shrink-0 items-center gap-1 whitespace-nowrap text-xs text-muted-foreground" data-testid={testId}>
      <Check className="size-3.5 text-success" aria-hidden="true" />
      {children}
    </span>
  );
}

/**
 * Whether this build has a control for anything the answer declared.
 *
 * `parameters` is an open vocabulary — a compatible release may add a member — so a
 * setting can be declared that this version has no way to draw. Two places need the
 * same answer and must not be able to disagree: the slider, and the card's line
 * saying the setting still applies.
 */
function hasAdjustments(session: SuggestionState): boolean {
  return session.parameters.includes("tolerance");
}

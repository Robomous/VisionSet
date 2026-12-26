/**
 * The tool rail — `DESIGN.md`'s **Tool strip**, on the product page.
 *
 * ## What it fixes, and why the absence was invisible
 *
 * The page opens with `activeClass = null`, so `toolFor` answers `select` and a
 * drag on the canvas draws nothing. The capability was reachable — the Labels tab
 * and the digit hotkeys both move the active class — but neither is a *tool*, and
 * neither is discoverable from the canvas somebody is looking at. So a first-time
 * user gets a page whose primary gesture is inert.
 *
 * ## A tool strip over a derived tool
 *
 * `core/interaction/tool.ts` is emphatic that the tool is **derived from the active
 * class and never stored**, and it is right: v1 held both and spent two mechanisms
 * keeping them from disagreeing. So this strip does not select a tool. It *reports*
 * the derived one and, when pressed, moves the active class to one that derives the
 * tool asked for — the only honest way to spell a tool button over a store that has
 * no tool.
 *
 * Two consequences, both deliberate:
 *
 * 1. A press whose tool is **already active is a no-op**. A schema may declare two
 *    bbox classes; with `pedestrian` held, the box button is lit, and re-pointing
 *    the class at `vehicle` would silently change what the next shape is labelled.
 *    The tool did not move, so nothing moves. Changing *which* class is the job of
 *    the Labels tab, which lists all of them.
 * 2. The strip shows only the tools **this schema can reach** — `select`, plus one
 *    button per distinct drawable geometry among the declared classes, built from
 *    `drawableGeometry`. A `classification_tag` answers `null` and gets no canvas
 *    tool, because there is nothing to draw: the label is about the whole image
 *    and the Labels tab is where it is toggled.
 *
 * ## The rail's order
 *
 * Four runs, told apart by space, with a hairline only between runs:
 *
 * 1. **Moving about** — Select and the Hand, the two modes that draw nothing.
 * 2. **Drawing** — the schema's shapes, then Suggest (a way of drawing that asks
 *    a model), then the shapes this build cannot draw yet, dimmed with their
 *    reason. Spaced apart inside the run, never interleaved.
 * 3. **The whole frame** — Frame tags and Tracks, which open beside the rail.
 * 4. **Looking**, at the foot — hide every object, and the shortcut sheet.
 *
 * The tool in hand is lit twice: a surface step, and a 3px ink bar on the rail's
 * leading edge, so "which one is on" is a shape and not only a tint. The tooltip
 * names the control and its key and, for a shape, the class a press draws with;
 * a disabled control's tooltip is its reason instead.
 *
 * ## `polyline` is a tool
 *
 * It spent one release as the strip's worked example of not-yet-drawable — a
 * disabled button carrying its own reason, because a missing control would have
 * said "this schema has no lanes", which was false. It has a tool now, so the
 * button is live and the sentence is gone.
 *
 * `mask` followed it: the brush paints one, so its button is live too, and
 * `keypoints` after it, placed joint by joint. `PENDING_TOOLS` is empty now; the
 * rule it encodes — *declared but not drawable is disabled-with-reason, never
 * absent* — still holds for the next geometry declared before its tool.
 *
 * ## The suggest button is the one control here that is a mode
 *
 * Every other button on this strip *reports* a derived tool and moves the active
 * class to derive it. Suggest cannot: it is not a `Tool`, because `tool.ts`
 * derives the tool from the class and there is no class that means "ask a model".
 * So it is a mode held beside the class — the host arms it, the host lights it —
 * and it arrives as its own prop rather than as a row in `toolChoices`, so that
 * the list stays exactly what its type says it is.
 *
 * It is **absent** rather than disabled on a schema whose classes can hold
 * neither a box nor a polygon, which is the same rule that keeps a
 * `classification_tag` off the strip: a disabled control has to be explicable in
 * principle 9's terms, and "no class in this project could accept the answer" is
 * a fact about the schema rather than a capability that is coming.
 *
 * The *class* is a different question from the schema, and gets the other
 * treatment. An armed tool over a class that can hold nothing is **dimmed
 * with its reason**, not hidden: the capability is real in this project and comes
 * back the moment the active class moves, so a button that vanished and returned
 * as somebody worked down the class list would be describing a project that keeps
 * changing. `unavailable` carries the sentence.
 *
 * ## Why this is a second component rather than the showcase's, moved
 *
 * `@visionset/app`'s `demo/ToolStrip.tsx` is the same rule with inline styles from
 * `demo/theme.ts`, and it stays there. The showcase exists to demonstrate that the
 * annotator ships headless — no Tailwind, no design tokens, no chrome — and a
 * showcase importing product UI would be demonstrating the opposite. What the two
 * share is the rule stated in `tool.ts`, not a file. The third option, putting a
 * strip in `@visionset/annotator`'s adapters, is out on `AnnotatorPanel`'s
 * argument: a styled control there is the first thing an embedder has to fight.
 *
 * ## The shortcut in the tooltip is the digit, not v1's letter
 *
 * `DESIGN.md` writes "Box (B)", "Polygon (P)" from v1. This build binds classes to
 * the **digit row** — digit N is palette row N, capped at nine — so the chord
 * that reaches a tool is the one `hotkeyForClass` answers. Printing v1's letter
 * would be printing a key that does nothing. `select` has no class and therefore no
 * digit; `V` is its chord in `DEFAULT_BINDINGS` and in the Labels tab, so it is `V`
 * here too.
 */

import { hotkeyForClass, schemaCanSuggest, type AnnotationSchema, type Tool } from "@visionset/annotator";

import { Cuboid, Eye, EyeOff, Hand, Keyboard, Layers, Redo2, Rotate3d, Sparkles, Tag, Undo2 } from "lucide-react";

import { BAND_PRESS } from "../patterns/BandTools";
import { classColor } from "../palette";
import { GeometryIcon, TracksIcon } from "./GeometryIcon";
import { keepCanvasFocus } from "./keepCanvasFocus";
import { accepts, toolChoices, type ToolChoice } from "./toolChoices";
import { READ_ONLY_REASON, scanSchemaOf, type ScanToolKind, type ScanWorkspace } from "./scanWorkspace";
import type { JSX, MouseEvent, ReactNode } from "react";

import { Button, Kbd, Tooltip, TooltipContent, TooltipProvider, TooltipTrigger, cn } from "@robomous/ui-core";

export interface ToolPaletteProps {
  /**
   * `floating` is the card over the picture the showcase uses; `rail` is the
   * editor's fixed tool column, flush with the page, with the help at its foot.
   */
  readonly layout?: "floating" | "rail";
  readonly schema: AnnotationSchema;
  /** What `toolFor` currently answers. Reported, never stored here. */
  readonly tool: Tool;
  /**
   * The class the strip is narrowed to, or `null` for the schema's whole union.
   *
   * The strip answers *what can I draw here*, and once a class accepts a set of
   * geometries the honest answer depends on which class is held.
   */
  readonly activeClass: string | null;
  readonly onActivateClass: (labelClass: string | null) => void;
  /**
   * Prefer this shape, among the ones the held class accepts.
   *
   * Separate from `onActivateClass` because pressing a tool now means two
   * different things depending on the class: within a class that accepts the
   * shape it is only a change of shape, and the class must **not** move — a strip
   * that re-armed the geometry's first declaring class would silently retarget
   * somebody's labels to a different class than the one they had selected.
   */
  readonly onActivateTool: (tool: Tool | null) => void;
  readonly onToggleHelp: () => void;
  /**
   * The suggest tool, or absent where the host cannot serve one.
   *
   * A prop rather than a row in `toolChoices`, because it is not a `Tool` and
   * must not be made to look like one: `tool.ts` derives the tool from the active
   * class and stores nothing, while suggest is a *mode* held beside the class it
   * borrows. Folding it into the list would put a stored mode in a derived one's
   * row and force `toolFor` to answer for something it cannot see.
   *
   * **Hidden, not disabled, when this schema declares no class that can hold a
   * suggestion** — the strip's own rule for a tool the schema
   * cannot reach, and the same mechanism that keeps a `classification_tag` off it.
   * A disabled sparkle over a tag-only schema would be promising a capability
   * that does not apply to this project rather than one that is coming.
   *
   * Absent as a whole for the `onOpenGallery` reason: a host with no API behind
   * it — the showcase — renders no control rather than a dead one.
   */
  readonly suggest?: {
    /** Whether the tool is armed. Held by the host, like the active class. */
    readonly active: boolean;
    readonly onToggle: () => void;
    /**
     * Why the armed tool cannot act right now, or `null` when it can.
     *
     * The *class* half of what the schema check above is the project half of: a
     * schema with no suggestible class hides the button, and a suggestible schema
     * sitting on a class that can hold nothing dims it and says so. Disabled-with-
     * reason rather than hidden, because unlike the schema case this is a
     * capability that comes back the moment the active class moves — a control
     * that vanished and reappeared as somebody worked down the class list would
     * be describing a project that keeps changing.
     */
    readonly unavailable?: string | null;
  };
  /**
   * The frame's tags — a classification of the whole picture, opened beside the
   * rail. Absent on a schema that declares no tag class, and on a host that has
   * no surface for them (the showcase).
   */
  readonly tags?: {
    readonly open: boolean;
    readonly onToggle: () => void;
  };
  /**
   * The tracks of the sequence the frame sits in, opened beside the rail like the
   * tags. Absent where the frame is in no sequence.
   */
  readonly tracks?: {
    readonly open: boolean;
    readonly onToggle: () => void;
  };
  /**
   * Hide or show every object on the picture at once — the same view state the
   * panel's per-row eyes write, all hidden ↔ none hidden.
   *
   * A way of *looking*, not of drawing, so it stays in the read-only mode with
   * the hand and the shortcut sheet. Optional: a host with no object list to
   * hide from (the showcase) renders none rather than a dead one. `empty` is a
   * frame with nothing on it, where the button is disabled with that reason.
   */
  readonly visibility?: {
    readonly allHidden: boolean;
    readonly empty: boolean;
    readonly onToggle: () => void;
  };
  /**
   * The command log's two steps, made visible.
   *
   * `mod+z` and `mod+shift+z` work whether or not anything draws them; what these
   * add is a way to *find out* that they do. Undo is the annotator's headline
   * capability over v1, and a person who did not already know the chord would
   * otherwise have no route to it.
   *
   * Optional as a pair: a host with no store to step (the showcase) renders
   * neither, rather than two dead buttons.
   */
  readonly history?: {
    readonly canUndo: boolean;
    readonly canRedo: boolean;
    readonly onUndo: () => void;
    readonly onRedo: () => void;
  };
  /**
   * The hand, and it is the one button here that is **not schema-gated**.
   *
   * Every other control on this strip is a question about the schema: which
   * geometries the declared classes can hold, whether any of them can hold a
   * suggestion. The hand is a question about the *device* — it exists because a
   * pan had exactly one spelling, a middle- or secondary-button drag, and a
   * trackpad, a tablet and a pen have no second button to offer. No schema makes
   * that more or less true, so `toolChoices` never sees it and it is never
   * absent.
   *
   * Required rather than optional, unlike `suggest` and `history`: those are
   * capabilities a host may not have behind it, and this is one every host
   * already has — the canvas implements it, not the page.
   *
   * **It and the derived tool are one lit button, not two.** While the hand is
   * on no tool row reads as active, and pressing any of them puts the hand down:
   * the canvas answers a primary press with a pan before the machine hears it,
   * so a tool lit beside a raised hand is one that cannot draw. The class half of
   * that is the host's — every route to a drawing class puts the hand away, one
   * funnel there rather than a rule repeated at each button here.
   *
   * The suggest button is deliberately **not** in this: it is a mode over the
   * class it borrows, it is legitimately on together with a tool, and dimming it
   * would make a press that turns it *off* look like one that turns it on.
   */
  readonly hand: {
    readonly active: boolean;
    readonly onToggle: () => void;
  };
  /**
   * Draw over existing annotations: a press on one draws or asks instead of
   * picking it. The persistent spelling of a held Shift, so a pen or a finger
   * can reach it. Shown only while a drawing tool or Suggest is armed, the only
   * times it changes what a press does; absent on a host without it.
   */
  readonly drawOver?: {
    readonly active: boolean;
    readonly onToggle: () => void;
  };
  /**
   * A viewer, who may navigate and may not draw.
   *
   * The strip used to be absent entirely in this mode, and the reason it gave
   * was sound while it held: *"every control on the palette picks a drawing
   * tool, and a tool palette over a canvas that cannot be drawn on is not an
   * explanation of anything."* The hand is what retires it. Navigating a batch
   * somebody may not edit is most of what a viewer does, so the one control that
   * is not about drawing stays, with the shortcut sheet beside it, and every
   * control that *is* about drawing goes.
   */
  readonly readOnly?: boolean;
}

export function ToolPalette(props: ToolPaletteProps): JSX.Element {
  const layout = props.layout ?? "floating";
  const rail = layout === "rail";
  const runs = railRuns(props);
  return (
    // The rail's own delay group: the first tooltip waits, so a pointer crossing
    // the rail to reach the picture opens none; once one is open the next opens
    // at once, so reading down the rail is not a wait per button.
    <TooltipProvider delayDuration={400} skipDelayDuration={300}>
      <div
        data-testid="tool-palette"
        data-layout={layout}
        className={
          rail
            ? // The column's width, not a fixed 48px: the column also draws a 1px rule,
              // and a fixed width overflowed it by that pixel into a scrollbar.
              "flex h-full w-full flex-col items-center py-1.5"
            : "absolute left-3 top-3 flex w-12 flex-col items-center rounded-xl border border-border bg-muted p-1.5 shadow-lg"
        }
      >
        {/*
          Four runs, said with space and a hairline only between runs: how to
          move about, how to draw, what belongs to the whole frame, and — at the
          foot — how to look. See "The rail's order" above.
        */}
        <MoveRun select={runs.select} rail={rail} palette={props} />
        {runs.drawing && <Rule />}
        {runs.drawing && <DrawRuns shapes={runs.shapes} pending={runs.pending} suggest={runs.suggest} drawOver={runs.drawOver} rail={rail} palette={props} />}
        {/* What belongs to the whole frame: a tag is no shape, it is what the
            whole picture is. A viewer still opens them, to read them. */}
        {runs.frame && <Rule />}
        {runs.frame && <FrameRun tags={props.tags} tracks={props.tracks} rail={rail} />}
        {runs.history !== undefined && <HistoryButtons history={runs.history} rail={rail} />}
        <FootRun visibility={props.visibility} onToggleHelp={props.onToggleHelp} rail={rail} />
      </div>
    </TooltipProvider>
  );
}

/** What each run holds for this schema and host — plain data, so the component only lays it out. */
function railRuns({ schema, tool, readOnly = false, suggest, drawOver, tags, tracks, history }: ToolPaletteProps) {
  const choices = readOnly ? [] : toolChoices(schema);
  const shapes = choices.filter((choice) => choice.tool !== "select" && choice.unavailable === null);
  const pending = choices.filter((choice) => choice.unavailable !== null);
  const offered = !readOnly && suggest !== undefined && schemaCanSuggest(schema) ? suggest : undefined;
  return {
    select: choices.filter((choice) => choice.tool === "select"),
    shapes,
    pending,
    suggest: offered,
    drawOver: !readOnly && (tool !== "select" || offered?.active === true) ? drawOver : undefined,
    drawing: shapes.length > 0 || pending.length > 0 || offered !== undefined,
    frame: tags !== undefined || tracks !== undefined,
    history: readOnly ? undefined : history,
  };
}

/** Moving about: Select and the Hand. */
function MoveRun({
  select,
  rail,
  palette,
}: {
  readonly select: readonly ToolChoice[];
  readonly rail: boolean;
  readonly palette: ToolPaletteProps;
}): JSX.Element {
  return (
    <Run>
      {select.map((choice) => (
        <ChoiceButton key={choice.tool} choice={choice} rail={rail} palette={palette} />
      ))}
      {/* The hand beside Select: the two ways of moving about the picture. It
          is a mode like the tools, and takes the lit state with it — while it
          is on, nothing else here is. */}
      <PaletteButton
        rail={rail}
        testId="tool-hand"
        label="Hand (H)"
        name="Hand"
        keys="H"
        active={palette.hand.active}
        onMouseDown={keepCanvasFocus}
        onClick={palette.hand.onToggle}
      >
        <Hand size={ICON} strokeWidth={STROKE_PX} absoluteStrokeWidth aria-hidden="true" />
      </PaletteButton>
    </Run>
  );
}

/** At the foot, out of the tools' run: the two ways of looking — the objects' visibility, then the shortcut sheet. */
function FootRun({
  visibility,
  onToggleHelp,
  rail,
}: Pick<ToolPaletteProps, "visibility" | "onToggleHelp"> & { readonly rail: boolean }): JSX.Element {
  return (
    <div className={rail ? "mt-auto pt-2" : "pt-1"}>
      {!rail && <Rule />}
      <Run>
        {visibility !== undefined && <VisibilityButton visibility={visibility} rail={rail} />}
        <PaletteButton
          rail={rail}
          testId="tool-help"
          label="Shortcuts (?)"
          name="Shortcuts"
          keys="?"
          active={false}
          onMouseDown={keepCanvasFocus}
          onClick={onToggleHelp}
        >
          {/* A keyboard, not a question mark: what it opens is the shortcut sheet. */}
          <Keyboard size={ICON} strokeWidth={STROKE_PX} absoluteStrokeWidth aria-hidden="true" />
        </PaletteButton>
      </Run>
    </div>
  );
}

/** One of the schema's tools: Select, a shape, or a shape not drawable yet. */
function ChoiceButton({
  choice,
  rail,
  palette,
}: {
  readonly choice: ToolChoice;
  readonly rail: boolean;
  readonly palette: ToolPaletteProps;
}): JSX.Element {
  const { schema, tool, activeClass, hand, onActivateClass, onActivateTool } = palette;
  return (
    <PaletteButton
      rail={rail}
      testId={`tool-${choice.tool}`}
      label={choice.unavailable ?? `${choice.label} (${choice.hotkey})`}
      name={choice.label}
      keys={choice.hotkey === "—" ? null : choice.hotkey}
      draws={choice.labelClass === null ? null : { name: choice.labelClass, color: colorOfClass(schema, choice.labelClass) }}
      reason={choice.unavailable}
      active={!hand.active && tool === choice.tool}
      edgeless={palette.suggest?.active === true && !(palette.readOnly ?? false)}
      disabled={choice.unavailable !== null}
      onMouseDown={keepCanvasFocus}
      // (1) above: the tool did not move, so nothing moves — except that
      // putting the hand down *is* a move. Without the second line, Select
      // is unreachable from the hand on a page whose derived tool is
      // already `select`: the press is a no-op, so nothing clears the mode
      // and the only way back is to arm some other tool first.
      onClick={() => {
        if (choice.unavailable !== null) return;
        if (tool === choice.tool) {
          if (hand.active) hand.onToggle();
          return;
        }
        // The shape always. The class only when the one being held cannot
        // produce that shape — otherwise this is a change of tool inside
        // one class, and moving the class would be the retarget the
        // `onActivateTool` docstring warns about.
        onActivateTool(choice.tool === "select" ? null : (choice.tool as Tool));
        if (!accepts(schema, activeClass, choice.tool)) {
          onActivateClass(choice.labelClass);
        }
      }}
    >
      <GeometryIcon tool={choice.tool} size={ICON} />
    </PaletteButton>
  );
}

/** The drawing run: the shapes, then Suggest, then the shapes not drawable yet, spaced apart. */
function DrawRuns({
  shapes,
  pending,
  suggest,
  drawOver,
  rail,
  palette,
}: {
  readonly shapes: readonly ToolChoice[];
  readonly pending: readonly ToolChoice[];
  readonly suggest: ToolPaletteProps["suggest"];
  readonly drawOver: ToolPaletteProps["drawOver"];
  readonly rail: boolean;
  readonly palette: ToolPaletteProps;
}): JSX.Element {
  const reason = suggest?.unavailable ?? null;
  return (
    <div className="flex flex-col items-center gap-2">
      {shapes.length > 0 && (
        <Run>
          {shapes.map((choice) => (
            <ChoiceButton key={choice.tool} choice={choice} rail={rail} palette={palette} />
          ))}
        </Run>
      )}
      {/* After the shapes, because it is a way of drawing — and a mode, so it
          is the one control here whose `active` is not `tool === choice.tool`. */}
      {suggest !== undefined && (
        <Run>
          <PaletteButton
            rail={rail}
            testId="tool-suggest"
            // The reason replaces the name, as it does for every other disabled
            // control on this strip: the tooltip is where a refusal is readable, so
            // a dimmed button still labelled "Suggest (S)" would be the bare
            // disabled state principle 9 names.
            label={reason ?? "Suggest (S)"}
            name="Suggest"
            keys="S"
            reason={reason}
            active={suggest.active}
            disabled={reason !== null}
            onMouseDown={keepCanvasFocus}
            onClick={suggest.onToggle}
          >
            <Sparkles size={ICON} strokeWidth={STROKE_PX} absoluteStrokeWidth aria-hidden="true" />
          </PaletteButton>
        </Run>
      )}
      {drawOver !== undefined && (
        <Run>
          <PaletteButton
            rail={rail}
            testId="tool-draw-over"
            label="Draw over annotations (hold Shift)"
            name="Draw over"
            keys="Shift"
            hint="Draw or ask over annotations instead of selecting them"
            active={drawOver.active}
            // A modifier on the armed tool, not the tool: pressed, never the lit edge.
            edgeless
            onMouseDown={keepCanvasFocus}
            onClick={drawOver.onToggle}
          >
            <Layers size={ICON} strokeWidth={STROKE_PX} absoluteStrokeWidth aria-hidden="true" />
          </PaletteButton>
        </Run>
      )}
      {/* After every usable control, never interleaved: a disabled button in
          the middle of the run reads as a broken one rather than a coming one. */}
      {pending.length > 0 && (
        <Run>
          {pending.map((choice) => (
            <ChoiceButton key={choice.tool} choice={choice} rail={rail} palette={palette} />
          ))}
        </Run>
      )}
    </div>
  );
}

/** The frame's run: its tags and the tracks of its sequence, each opened beside the rail. */
function FrameRun({
  tags,
  tracks,
  rail,
}: Pick<ToolPaletteProps, "tags" | "tracks"> & { readonly rail: boolean }): JSX.Element {
  return (
    <Run>
      {tags !== undefined && (
        <PaletteButton
          rail={rail}
          testId="tool-tags"
          label="Frame tags (T)"
          name="Frame tags"
          keys="T"
          active={tags.open}
          edgeless
          onMouseDown={keepCanvasFocus}
          onClick={tags.onToggle}
        >
          <Tag size={ICON} strokeWidth={STROKE_PX} absoluteStrokeWidth aria-hidden="true" />
        </PaletteButton>
      )}
      {tracks !== undefined && (
        <PaletteButton
          rail={rail}
          testId="tool-tracks"
          label="Tracks"
          name="Tracks"
          keys={null}
          active={tracks.open}
          edgeless
          onMouseDown={keepCanvasFocus}
          onClick={tracks.onToggle}
        >
          <TracksIcon size={ICON} />
        </PaletteButton>
      )}
    </Run>
  );
}

/** The rail's glyph size, and the one line weight every glyph renders at. */
const ICON = 18;
const STROKE_PX = 1.5;

function colorOfClass(schema: AnnotationSchema, name: string): string {
  return classColor(
    schema.classes.find((one) => one.name === name),
    name,
  );
}

/** One run of the rail: its buttons 2px apart. */
function Run({ children }: { readonly children: ReactNode }): JSX.Element {
  return <div className="flex flex-col items-center gap-0.5">{children}</div>;
}

/** The hairline between runs — the only line on the rail. */
function Rule(): JSX.Element {
  return <span aria-hidden="true" className="my-1.5 h-px w-5 shrink-0 bg-border" />;
}

/** The command log's two steps — disabled *with the reason*, see `history`. */
function HistoryButtons({
  history,
  rail,
}: {
  readonly history: NonNullable<ToolPaletteProps["history"]>;
  readonly rail: boolean;
}): JSX.Element {
  return (
    <>
      <Rule />
      {/*
        Disabled *with the reason*, which is principle 9's treatment and the
        right one here: an empty history is a real state a person reaches
        constantly — every freshly opened frame is in it — and a control that
        simply vanished when there was nothing to undo would make the button
        appear and disappear as they worked.
      */}
      <Run>
        <PaletteButton
          rail={rail}
          testId="tool-undo"
          label={history.canUndo ? "Undo (⌘Z)" : "Nothing to undo"}
          name="Undo"
          keys={"⌘Z"}
          reason={history.canUndo ? null : "Nothing to undo"}
          active={false}
          disabled={!history.canUndo}
          onMouseDown={keepCanvasFocus}
          onClick={history.onUndo}
        >
          <Undo2 size={ICON} strokeWidth={STROKE_PX} absoluteStrokeWidth aria-hidden="true" />
        </PaletteButton>
        <PaletteButton
          rail={rail}
          testId="tool-redo"
          label={history.canRedo ? "Redo (⇧⌘Z)" : "Nothing to redo"}
          name="Redo"
          keys={"⇧⌘Z"}
          reason={history.canRedo ? null : "Nothing to redo"}
          active={false}
          disabled={!history.canRedo}
          onMouseDown={keepCanvasFocus}
          onClick={history.onRedo}
        >
          <Redo2 size={ICON} strokeWidth={STROKE_PX} absoluteStrokeWidth aria-hidden="true" />
        </PaletteButton>
      </Run>
    </>
  );
}

/** Hide or show every object — see `visibility`. Pressed while all are hidden. */
function VisibilityButton({
  visibility,
  rail,
}: {
  readonly visibility: NonNullable<ToolPaletteProps["visibility"]>;
  readonly rail: boolean;
}): JSX.Element {
  const label = visibility.empty
    ? "No objects to hide"
    : visibility.allHidden
      ? "Show all objects"
      : "Hide all objects";
  const Icon = visibility.allHidden ? EyeOff : Eye;
  return (
    <PaletteButton
      rail={rail}
      testId="tool-visibility"
      label={label}
      name={label}
      keys={null}
      reason={visibility.empty ? label : null}
      active={visibility.allHidden}
      disabled={visibility.empty}
      // A way of looking, not a tool: pressed, but never the rail's lit tool.
      edgeless
      onMouseDown={keepCanvasFocus}
      onClick={visibility.onToggle}
    >
      <Icon size={ICON} strokeWidth={STROKE_PX} absoluteStrokeWidth aria-hidden="true" />
    </PaletteButton>
  );
}

/**
 * One rail button: 36px inside a 40px hit area, an 18px glyph.
 *
 * Lit, it is a surface step — the frame's verb is the screen's one filled
 * control — *and*, for the tool in hand, a 3px ink bar on the rail's leading
 * edge, so which tool is on is a shape and not only a tint. The bar marks what
 * the next press on the picture does, so exactly one button carries it: a
 * button that opens something (the tags, the tracks) or is a way of looking (the
 * eye) is lit without it, and while Suggest is armed the bar is Suggest's and the
 * shape it asks for keeps the tint alone.
 *
 * Hover is instant; a press scales to 0.96 in 100ms (`BAND_PRESS`, the
 * product's one answer to a press), none under reduced motion.
 */
function PaletteButton({
  rail,
  testId,
  label,
  name,
  keys,
  draws = null,
  reason = null,
  hint,
  active,
  edgeless = false,
  disabled = false,
  onClick,
  onMouseDown,
  children,
}: {
  readonly rail: boolean;
  readonly testId: string;
  /** The accessible name: the tooltip's words, or the reason that replaces them. */
  readonly label: string;
  readonly name: string;
  readonly keys: string | null;
  /** The class a shape arms, for the tooltip's second line. */
  readonly draws?: { readonly name: string; readonly color: string } | null;
  /** Why it cannot act; replaces the name in the tooltip. */
  readonly reason?: string | null;
  /** How it is used, in a muted line under the name. */
  readonly hint?: string;
  readonly active: boolean;
  /** Lit with the surface step alone, without the edge: see the docstring. */
  readonly edgeless?: boolean;
  readonly disabled?: boolean;
  readonly onClick: () => void;
  readonly onMouseDown: (event: MouseEvent) => void;
  readonly children: ReactNode;
}): JSX.Element {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          aria-label={label}
          aria-pressed={active}
          // `aria-disabled`, never the native `disabled` attribute. A disabled
          // <button> receives no pointer events, so Radix's trigger never opens —
          // and a disabled-with-reason control whose reason cannot be read is a
          // bare disabled control. This keeps the hover and refuses the press.
          aria-disabled={disabled || undefined}
          data-testid={testId}
          data-active={active ? "true" : "false"}
          className={cn(
            "relative size-9 rounded-lg text-muted-foreground",
            // A 40px hit area around the 36px button.
            "before:absolute before:-inset-0.5 before:content-['']",
            BAND_PRESS,
            active && "bg-muted text-foreground ring-1 ring-inset ring-foreground/10 dark:bg-muted",
            // The icon carries the dimming; the Button's own would multiply with it.
            disabled && "cursor-not-allowed aria-disabled:opacity-100 hover:bg-transparent hover:text-muted-foreground",
            disabled && active && "hover:bg-muted",
          )}
          onMouseDown={onMouseDown}
          onClick={() => {
            // The press is refused here rather than by the native attribute, which
            // `aria-disabled` deliberately does not do — see the comment above.
            if (disabled) return;
            onClick();
          }}
        >
          <span className={cn("grid place-items-center", disabled && "opacity-40")}>{children}</span>
          {rail && active && !edgeless && (
            // Flush with the rail's leading edge: (47px − 36px) / 2 before the button.
            <span
              aria-hidden="true"
              data-part="lit-edge"
              className="absolute top-1/2 left-[-5.5px] h-4 w-[3px] -translate-y-1/2 rounded-r-full bg-foreground"
            />
          )}
        </Button>
      </TooltipTrigger>
      {/* Right, because the strip is against the canvas's left edge and a tooltip
          opening over the picture would cover the thing being annotated. */}
      <TooltipContent side="right" sideOffset={8}>
        {reason !== null ? (
          <span className="max-w-56 text-pretty">{reason}</span>
        ) : (
          <span className="flex flex-col gap-0.5">
            <span className="flex items-center gap-2">
              <span className="font-medium">{name}</span>
              {keys !== null && <Kbd>{keys}</Kbd>}
            </span>
            {draws !== null && (
              <span className="flex items-center gap-1.5 text-background/70">
                <span className="size-2 rounded-[2px]" style={{ background: draws.color }} aria-hidden="true" />
                Draws {draws.name}
              </span>
            )}
            {hint !== undefined && <span className="text-background/70">{hint}</span>}
          </span>
        )}
      </TooltipContent>
    </Tooltip>
  );
}

export interface ScanToolPaletteProps {
  readonly scan: ScanWorkspace;
  /** A viewer: Orbit and the ways of looking, nothing that edits. */
  readonly readOnly: boolean;
  readonly onToggleHelp: () => void;
  readonly tags?: ToolPaletteProps["tags"];
  readonly tracks?: ToolPaletteProps["tracks"];
  readonly visibility?: ToolPaletteProps["visibility"];
}

/**
 * The rail on a scan — the picture's rail, with the scan's tools in its runs:
 * moving about is Select and Orbit (the view mode, a left drag orbiting, which is
 * what the Edit switch's off was); drawing is Cuboid and 3D polyline, each armed
 * with its class's digit; then the scan's tags and tracks, and at the foot the
 * labels' visibility and the shortcut sheet.
 *
 * A viewer gets Orbit and the foot alone, as a picture's viewer gets the hand. A
 * scan that cannot be edited for another reason — its source declares no frame,
 * or is still being read — keeps every tool, dimmed with that reason.
 */
export function ScanToolPalette({ scan, readOnly, onToggleHelp, tags, tracks, visibility }: ScanToolPaletteProps): JSX.Element {
  const editable = !readOnly && scan.editBlocked !== READ_ONLY_REASON;
  const blocked = scan.editBlocked;
  const schema = scanSchemaOf(scan.store.document.schema);
  const pick = (tool: ScanToolKind) => () => {
    if (tool === "orbit" || blocked === null) scan.setToolKind(tool);
  };
  const draw = (kind: "cuboid" | "polyline") => {
    const labelClass = kind === "cuboid" ? scan.cuboidClass : scan.polylineClass;
    const reason = blocked ?? scan.toolBlocked[kind];
    return {
      reason,
      keys: labelClass === null ? null : hotkeyForClass(schema, labelClass),
      draws: labelClass === null ? null : { name: labelClass, color: colorOfClass(schema, labelClass) },
    };
  };
  const cuboid = draw("cuboid");
  const polyline = draw("polyline");
  return (
    <TooltipProvider delayDuration={400} skipDelayDuration={300}>
      <div data-testid="tool-palette" data-layout="rail" data-scan="" className="flex h-full w-full flex-col items-center py-1.5">
        <Run>
          {editable && (
            <PaletteButton
              rail
              testId="tool-select"
              label={blocked ?? "Select (V)"}
              name="Select"
              keys="V"
              reason={blocked}
              active={scan.toolKind === "select"}
              disabled={blocked !== null}
              onMouseDown={keepCanvasFocus}
              onClick={pick("select")}
            >
              <GeometryIcon tool="select" size={ICON} />
            </PaletteButton>
          )}
          <PaletteButton
            rail
            testId="tool-orbit"
            label="Orbit (H)"
            name="Orbit"
            keys="H"
            hint="Drag to orbit, right-drag to pan"
            active={scan.toolKind === "orbit"}
            onMouseDown={keepCanvasFocus}
            onClick={pick("orbit")}
          >
            <Rotate3d size={ICON} strokeWidth={STROKE_PX} absoluteStrokeWidth aria-hidden="true" />
          </PaletteButton>
        </Run>
        {editable && (
          <>
            <Rule />
            <Run>
              <PaletteButton
                rail
                testId="tool-cuboid"
                label={cuboid.reason ?? `Cuboid (${cuboid.keys ?? "—"})`}
                name="Cuboid"
                keys={cuboid.keys}
                draws={cuboid.draws}
                reason={cuboid.reason}
                active={scan.toolKind === "cuboid"}
                disabled={cuboid.reason !== null}
                onMouseDown={keepCanvasFocus}
                onClick={pick("cuboid")}
              >
                <Cuboid size={ICON} strokeWidth={STROKE_PX} absoluteStrokeWidth aria-hidden="true" />
              </PaletteButton>
              <PaletteButton
                rail
                testId="tool-polyline"
                label={polyline.reason ?? `3D polyline (${polyline.keys ?? "—"})`}
                name="3D polyline"
                keys={polyline.keys}
                draws={polyline.draws}
                reason={polyline.reason}
                active={scan.toolKind === "polyline"}
                disabled={polyline.reason !== null}
                onMouseDown={keepCanvasFocus}
                onClick={pick("polyline")}
              >
                <GeometryIcon tool="polyline_3d" size={ICON} />
              </PaletteButton>
            </Run>
          </>
        )}
        {(tags !== undefined || tracks !== undefined) && <Rule />}
        {(tags !== undefined || tracks !== undefined) && <FrameRun tags={tags} tracks={tracks} rail />}
        <FootRun visibility={visibility} onToggleHelp={onToggleHelp} rail />
      </div>
    </TooltipProvider>
  );
}

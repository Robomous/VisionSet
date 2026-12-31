# The annotation workspace

Open an annotation job to label and review images or point-cloud scans. This page describes the
layout, controls, and behavior of the editor.

See [The browser client](../ui.md) for its API and save flow,
[Annotations](../annotations.md) for label and tracking rules, and
[DESIGN.md](../../../DESIGN.md) for the visual foundation.

## The workspace is self-sufficient

The editor saves before navigating back or moving between assets. Create missing classes from
the class list. Use the frame dock's grid button to open the job's frames over the editor and
return to the same frame or open another one.

## The layout

**A bar, then three fixed columns: the rail, the picture and the panel.** A 48px bar runs the
full width; under it, the tool rail at the left edge, the stage taking the room between, and the
panel at the right edge, all full height. While they are open, a sequence's tracks take a fourth
column between the rail and the stage. The reading order is the work's: the tools that draw,
the picture drawn on — with which frame, the way to the others and the zoom floating on it in one
pill — then the panel that holds what can be drawn and what is drawn. Nothing changes position
from frame to frame.

| Zone | Contents |
| --- | --- |
| Bar | back (heading the rail's column) · the batch's name `›` `Job · n frames` (`Job · n scans` for a job of scans) — then, at the far end, the save state and the job's progress |
| Rail | four runs: Select and the hand; the shapes, then Suggest, then the shapes not drawable yet; the frame's tags (on a schema with a tag class) and the sequence's Tracks (on a frame of a sequence); at the foot, hide/show all objects, then the shortcut sheet. On a scan the same runs hold the scan's tools: Select and Orbit; Cuboid and 3D polyline; the scan's tags and tracks; the same foot |
| Tracks | 360px, only while open on a frame of a sequence: its tracks and, under them, the followed track and the sequence's tools |
| Stage | the tool's bar over the picture (the active tool and the class it draws; while Suggest is armed, its options and its state; at its far end, *Confirm labels*, *Review job* on the last frame, then undo and redo). On a scan the same bar names the scan's tool, the class it draws and what the next press does, with the same far end. On the picture: the frame's information ⓘ top-left, with the frame's tag chips beside it on a schema with a tag class, notices top-right, and the frame dock bottom centre — `‹ Frame n of m ›`, the job's frames, the zoom, and on an image with a depth map its depth menu, whose legend then sits bottom-left; on a scan, the scan's zoom and its display menu |
| Panel | 256px, or wider if the person drags it, after the stage: Classes and Annotations, from its top |

**There is no Next and no Skip.** Walking a job is navigation: the dock's `‹` / `›` and the
arrow keys `←` / `→` save first and move — the same save-first path the frames panel, going to
a number, `shift+←` / `shift+→` (ten frames), `Home` / `End` and back take,
so there is one pipeline and one place the no-lost-work rule is enforced. A frame with labels
is settled by the kernel as the labels are written (`progress_after_annotating`), so nothing has
to be pressed to finish it. What is left at the end is decided in **the job's review**, where
every frame that still needs a decision is in view at once — below.

**Moving to another frame lands in Select.** Whatever was armed — a drawing shape and its class,
or Suggest — is put down on arrival, so nothing is drawn on a frame by a tool chosen for the
previous one. The rail and the cursor show Select, and no class is armed. A newly added class
still arms itself on the frame it was added on.

**Continuous annotation is opt-in.** *Settings > Layout and tips > Keep drawing tool between
frames* (off by default, kept in this browser only) carries the drawing class and shape to the
next frame when that frame can take them; a read-only or incompatible frame lands in Select. The
armed tool is the one the rail and the tool's bar show. Suggest is never carried, with the
preference on or off: AI assistance is switched off between frames, pending proposals are dropped
and nothing is requested on the new frame by itself. The model and options last chosen in the
project are remembered, so arming Suggest again offers them, checked against the new frame and
class; a remembered model that no longer fits is said (`Choose a model`), never swapped for
another model, and nothing is asked until one is picked from the list.

**The bar says where you are and where the work stands, and nothing on it moves between
frames.** The breadcrumb truncates before anything on the right gives way. Below a 56rem bar
(the 768 px viewport floor) the progress drops its word and keeps `settled / total`, and the
save state keeps its dot and drops its word, except `Not saved`; both stay full in the
accessible name.

- **The job's progress is shown here and nowhere else**: a muted pill with a ring — the settled
  share, closing in `success` — beside `settled / total settled` in tabular figures. It is an
  image-role label (`n of m frames settled`), not a control: it opens nothing. *Settled* is
  the product's own word, `SETTLED_PROGRESS` (annotated, skipped, accepted): the total less
  `outstandingWork`, so it never goes backwards when a frame is accepted. The settled number
  rolls in from below when it changes (220ms; a fade under reduced motion), and the ring's arc
  eases to its new length. What is still waiting, state by state, is the job's review's — below.
- **The save state says where the work is, without a tooltip** — `Edited`, `Saving`,
  `All saved`, or, after a refusal or while a label deleted elsewhere waits for an answer,
  `Not saved` in the `warning` tone. A pill with a hairline: a
  dot that is the state (muted while edited, pulsing while saving, `success` once saved,
  `warning` after a refusal) and the word, the four words sharing one grid cell so its width
  never changes. It is a live `status`, and it comes first, before the progress. **It claims a
  save only after one**: on a frame that has only been looked at it is mounted but empty and
  hidden (`data-state="idle"`), so its room is kept and nothing beside it moves when the first
  edit arrives. *Why* a save was refused is a sentence in the notice column, never here. The page
  saves on its own — see [`ui.md`](../ui.md#saving) — so there is no Save button; `⌘S` saves at once.
- **There is no review move on the bar and no overflow menu.** Submit for review, Accept and
  Return to annotator are moves on a frame's tile in the job's review, offered by the same rule
  as every other move there. The keyboard shortcuts are the rail's help button, or `?`.

**The frame dock is which frame, the way to the others, and the zoom — one pill on the
picture.** At the stage's bottom centre: `‹`, `Frame n of m` in tabular figures, `›`; the grid
button (`⊞`, or `g`) that opens the job's frames; then `− 86% +`, fit (`mod+0`) and fullscreen.
It is built as the canvas bars are, one size up — 32px buttons in a 36px pill on `popover`,
lifted with `vs-float`, each naming its action and its key in a tooltip. The position is as wide
as the job's widest number, so walking a job does not shuffle the arrows under a cursor that has
not moved, and a press on it turns it into a field: type a number, Enter goes there (through the
same save-first path), Escape puts it back. At either end an arrow stays, withheld with its reason
(`This is the last frame`), so the pill keeps its shape. None of its buttons takes the focus on
press, so the canvas keeps the keyboard; arriving on a frame hands the keyboard to its view, so a
walk of `→` presses reaches every frame. The picture is fitted above the band the pill stands
in, so at fit the pill covers none of it; zoomed or panned, the picture may pass under it. An image
that carries a depth map adds the depth button (`Layers`) at the pill's end, after the zoom
([The depth layer](#the-depth-layer)); an image without one does not show it.

**The tool bar's far end is what is done to the frame as a whole, then the command log.** It stays
in sight at every width: only the tool's options, before it, scroll.

- **`Confirm labels`**, while the wire declares `confirm` — the frame's model-written labels
  kept in one press, with their count. It does not move off the frame: confirming is keeping
  what is on screen, and the way on is the stepper.
- **`Review job`** on the last frame, where the walk through the job ends — with the count of
  frames still needing a decision, filled once that count is zero. It is gone once the job
  declares no action (a finished job) and there is no batch to start. `r` opens the review from
  any frame, and so does the frames panel's *Review job*.
- **Undo and redo**, disabled with the reason (`Nothing to undo`) rather than hidden, because an
  empty history is a state a person is in constantly. They keep the frame verbs' lifetime: on a
  settled frame inside an open job they stay, withheld (`Viewing only`), so the bar keeps its
  shape as the job is walked; once the whole job is closed they leave.
- **Autosave says when a gesture is holding it**: once the wait is up while a drag, an open
  polygon or a pending suggestion is in progress, the save state carries
  `data-autosave="held"`, and the save goes the moment the gesture ends. A scan's labels are
  autosaved the same way: the frame keeps both documents, the wait restarts on a change to
  either, one plan carries both, and a box or polyline being drawn or a drag in the scan's
  editor holds the save as a drag on the picture does.
- **On a scan** the bar holds the scan's tool, the class a drawing tool draws as (a select of
  the classes that hold that shape) and one muted line on what the next press does — or why the
  editing tools cannot be used — where a picture's tool options are, with the same far end. A
  scan's view zooms its own camera, so the frame dock's end holds the scan's zoom (− and +) and
  its display menu instead of a picture's zoom. How many of the scan's points the view holds,
  and its frame, is a muted line at the view's bottom left, gone on a view too narrow for it and
  the dock both.

**The job's review settles what is left and finishes the job** — a dialog over the editor with
every frame of the job as a tile, the ones still needing a decision first (`Needs a decision`,
then `In review`, `Pre-labeled`, `Not labeled`, `Excluded`, `All`). A tile shows the whole
picture with its labels drawn over it in the pinned schema's colours, and says in words what
the picture cannot: the number of labels, the lowest model score (`lowest 34%`), how many model
labels are unscored, and how many labels are not drawn — whole-image tags, masks, 3D labels, or
every label of a frame with no recorded size. Labels that could not be loaded say so, and are
never shown as a frame without labels. A tile asks for its labels only while it is near the
visible part of the list, and never when it has none. Each tile offers the moves the frame's
own `allowed_actions` declare: **Confirm labels** (`confirm`), **Exclude** (`skip`),
**Include again** (`restore`) and the review pass's own three — **Submit for review**
(`submit_for_review`, to `review_pending`), **Accept** (`accept`) and **Return to annotator**
(`return_to_annotator`, back to `annotated`, keeping the labels and making the frame editable
again) — and **Open**, which saves and opens the frame. Submitting is marking a frame for a review
pass, not routing it to a person: this product has no annotator identity. Where the kernel names
a refusal for a move (`withheld_actions`), the move is drawn disabled with that sentence;
otherwise it is absent — nothing here reads a progress and decides a move is legal. There is no
*No objects*: recording a reviewed empty frame has no declared action, so an empty frame is
excluded or labelled (see [Annotations](../annotations.md)). Every move saves the open frame
first and stays in the review — none of them navigates; a refused one says so above the tiles. **`Finish job`** is at the
review's head: the job's own action, `complete`, withheld with its reason and its count — `3
frames still need a decision — label, confirm or exclude them to finish the job` — until every
frame is settled.

**An excluded frame says so, with its remedy**: the notice over the picture (`… is excluded,
so it will not reach the dataset …`) carries **Include again** while the wire declares
`restore`.

**The frame's information is an ⓘ, top-left on the picture.** Shut, it is only the icon (32px).
Pressed, or on `i`, it grows in place into a card — over the picture, moving nothing — whose
first line is `Frame n of m ·` and the progress word beside its dot (**status is never colour
alone**). Under it: the content-hash head, there being no filename on the wire, with a button
that copies the full hash; the labels, and, when a model wrote any of them, `N from the model`;
the picture's facts, or the scan's (size and format, point count, the source's name, the position
in a video, when it was added) — only those the wire has; and a footer naming the schema version
the batch is pinned to (`v1 pinned`), with `· v2 is active` when the project's active version is
newer. The pin is the contract the batch is judged against and it is movable, so it is said
here; the source's name and the active version are read only while the card is open. Opening it
does not take the keyboard from the canvas; Escape or a press outside closes it. Its words stay
in the page while it is shut but are inert and hidden.

**The frame's tags are chips beside the ⓘ**, on a schema that declares a tag class. A tag is a
label of the whole picture, so it has no row in the objects list; the row of chips says which
ones the frame has, in place, without opening anything: each chip is the class's swatch and its
name (the word is always there — a state is never colour alone), in the schema's order, as many
as four and then `+n`. A frame with none says `No tags`, quietly; a schema with no tag class
shows nothing at all, since a row saying *No tags* where none can exist would claim something
is missing. One press on the row opens the frame's tags popover under it — the same popover the
rail's tag button and `t` open, and where the tags are edited (below) — and the chips follow a
tag as it is toggled there. The row is laid over the stage beside the ⓘ's 32px corner, so
nothing moves when a tag arrives or goes; while the ⓘ card is open the card grows over it and
the row fades out and leaves the tab order. On a frame that cannot be written the chips are
shown and the popover's own are disabled. A tag class has no group and no required tag: the
chips are flat, and the row never warns.

**A key is drawn one way, as a `Kbd` keycap** — on the tag chips, the class rows and in
tooltips; the hotkey goes on ghost and outline controls, from `core/input/bindings.ts`. `enter`
closes a polygon ring, finishes a line and accepts a suggestion, and does nothing with nothing in
progress; `←` / `→` step between frames, `shift+←` / `shift+→` ten at a time and `Home` / `End`
to the ends (while a movable selection exists the arrows nudge it instead; see *Precision*), `g` opens the job's frames, `u` and `l` go to the next frame
needing review and the next with a low model score (see *The frames panel*), `-` / `=` zoom, `r` opens the review, `t` the frame's
tags and `i` the frame's information. All are in
the shortcut sheet, which derives its rows from the live binding registry.

## In-editor messages, and waits

**In-editor messages have one surface, top-right of the stage** (`EditorNotice`). Every
sentence the editor floats over the picture goes into one column inset 16px from the
stage's top and right edges: a refused save, the question about a label another client deleted, a refused progress move, and a batch or job
that could not be opened. **The suggest tool is not in that column**: what it is doing,
why it cannot, and its options are the tool's own, so they are said in the tool's bar
above the picture (*The tool strip*, below) and never over the thing being outlined. Top-right is the corner nothing else occupies:
the information ⓘ is top-left and the frame dock bottom centre. The ⓘ is Paper's chip — a
`background` surface with a hairline border, `rounded-[10px]` — and the frame dock is lifted
as the canvas bars are, with `vs-float`.
The column is a stack, most-blocking first, because more than one of those can be true at
once. Its body wraps mid-token — a model reference is one unbroken string and no fixed
width guarantees the next one fits, so wrapping is the invariant and the width is comfort.

**A wait is reported as soon as it starts, and once reported it stays for at least 250ms.**
Work that has begun and shows nothing is the state in which *working* and *broken* look
alike, so the trigger is the request leaving. The floor is the asymmetry: appearing is
free, and disappearing after two frames is the glitch. Where a wait has a second threshold
worth crossing, what appears is **prose**, never a second indicator. The worked example is
the suggest tool: from the moment the request is dispatched a sweep crosses the region the
model is reading and a chip beside it says `Looking at that…`; past 1.5s the chip says
`Still looking…` with a second line saying that the first click on a frame is the slow one,
and an ⓘ appears in the bar whose card says the same.

**A wait is shown over what is being read, and never at the cursor.** A ring or a spinner
beside the pointer reads as the machine having *seized* rather than as work in progress — it
moves with the hand and sits on the thing being looked at. The suggest tool's wait is a
*region*, not a mark at the click: a band of white light with a class-colour front sweeping a
screen-sized neighbourhood of the click (clipped to the picture), the held proposal's box on a
refine, or the whole frame for Detect all, over a tenth of the class colour with a class-colour
edge (`CanvasSuggestionWait`, a stage overlay beside the canvas bars, inert to the pointer).
Its words are a floating chip beside the region on the popover's surface with `vs-float`, so
they read over a bright floor and a dark one alike — below it, else above, right or left (for
Detect all, inside the frame along its top, then its bottom), at the first spot that covers no
shape's tag and no canvas bar. The tags' places come from the tag layer's own pure layout
(`shapeTagRects`), never from the DOM, and are worked out only while a request is out. The
bar keeps a small spinner and the answering model's name; the phrase is still its live
`status`, read by a screen reader and hidden from the eye, and the chip is hidden from
assistive technology, so the wait is announced once. Transform and opacity only; under reduced
motion the band holds still as a white wash and the words stay. There is no busy cursor.
**An indicator is never brand-coloured**: class colour and white on the picture, quiet
neutrals in the bar.

## The classes region

Class selection is a **list** in the panel's upper region — what is being chosen
between is the ontology, and a list keeps all of it one click away, so *what can I draw
here* is always on screen. Rows are calm, 28px: the hotkey digit as muted text · an 8px dot in
the class's colour · the name · how many of the class are on this frame (a zero faint, since it
is the common case and not news), nothing else, in the
**schema's authored order and only that**: a persistent list that reordered itself by
recency would move rows under the cursor, and the digits are schema positions. `c` focuses
its filter, Enter takes the first match, digits 1–9 activate directly, and the derived tool
follows the class. When nothing matches what was typed the last row is
`Create class "<text>"`, which opens the add-a-class dialog on that name; an empty schema
renders an invitation instead of an empty list. **It shows the drawing class and never
follows the selection** — re-classing an existing annotation is an object row's menu, a
different question about a different object. On a frame nothing can be drawn on, the list
still renders — which classes exist stays true there — with every row disabled *and
carrying why*.

**The drawing class's lifetime is the job**, not the frame: it survives moving to the next
asset, because somebody labelling one class across a clip picks it once, and it survives a
re-pin. It stops at the job's edge, the same scope the clipboard has and for the same
reason — a paste and a drawing class both belong to one pinned schema.

**A row picks the class, and the rail picks the shape.** A class accepts a *set* of
geometries; pressing a row arms the class with its first drawable shape, and which of its
shapes is drawn is the rail's — the rail lists the project's whole set of shapes whatever class
is armed, lighting the armed class's own, and pressing a shape the armed class cannot produce arms
the class that can. The rows used to carry a chip per shape; the rail is the one control for
that decision, so the chips went. Each row is one button. A row carrying a
**refusal** is that button `aria-disabled`, with the reason as its tooltip — *explained and
inert*.

Geometry words are **display labels, never wire values** — `box`, not `bbox`; `tag`, not
`classification_tag`. One map, `GEOMETRY_LABELS`, shared with the tool strip.

**A class that declares only `classification_tag` is not in this list at all.** It has no
canvas gesture; the frame's tags — opened from the rail — are where it is assigned. It is also excluded from the count
the region's height rule reads.

## The side panel

The panel, after the picture at the right edge, full height and 256px unless widened, with a hairline on its
left. Flush with the column on `card`; its head moves between frames (above), and settling a
frame is the job review's, not this column's. **Two stacked regions, no tabs and no splitter** — Classes, Annotations. A tab
is a claim that things are alternatives, and these are two answers about one frame, read top to
bottom: *what may I draw*, *what have I drawn*. Both are on screen at once. The frame's tags —
*what is true of the whole picture* — are said on the stage by a row of chips and open from the
rail's tag button (or `t`) beside it, or from that row, because they are set once per frame rather
than read on every press; the panel still renders them as a region for a host that has no rail. On a frame of a sequence source, Tracks answers a question
about the sequence rather than the frame, *what follows this object from frame to frame*; it is
not in the panel either, but in a popover opened from the rail (below).

**The person sets its width.** Its left edge is the splitter the detail panels use: drag it, or
focus it and press the arrows; Enter or a double press puts 256px back. It goes from 256px to 640px,
and less in a small window, so the picture is never narrower than at the editor's minimum viewport.
The width is remembered in this browser and returns when a narrowed window widens again. A fitted
picture is fitted again as the panel moves; one that was zoomed or panned stays put.

Toasts stand off the panel at whatever width it has, and above the frame dock.

**A region with nothing to show is not rendered**, and its divider goes with it: no class
anything can be drawn with, or no class declaring a tag. A heading over an empty box is a
claim that something is missing. Annotations is the exception and always renders — an empty
frame is the normal state of a fresh one, and it says so in words.

**Classes (upper).** Header — the word `Classes`, the class count in muted meta, and a `+`
opening the add-a-class dialog; then a `Filter classes…` input; then the rows described
above. Its height is **content-driven and stated in rows**: a floor of one 28px row, one
row per class after that, a ceiling of 6 (168px), after which the region is fixed and the list
scrolls inside it — eight 32px rows left a 700px window about three objects below. The count it is computed from is the **schema's listed classes** — the
drawable ones — never the filtered ones — a height that tracked the filter would reflow the region below it
on every keystroke. The header and the filter are not rows and do not scroll away. A
keypoints class is a drawable class like any other and has its digit; one with no named keypoints
is armed all the same, and the tool's bar says why it cannot place (below).

**Tags (from the rail or the stage).** In the editor they open beside the rail's tag button (`t`) — on a
scan too — or under the stage's row of tag chips — as a popover that Escape or an outside press closes; a host with no rail renders them as the panel's
middle region. Offered only when the pinned schema declares a `classification_tag`
class. Header — the word `Tags` and the assigned count — then one line of meta prose,
`Tags apply to the whole image.`, which is the whole difference between this region and the
two around it. Then the chips: rounded-full, swatch, name, and either the hotkey digit or a
check; tinted with an accent border when assigned and outlined muted when not.
**Multi-select and unbounded**: an image carries one tag per tag-capable class and as many
classes as the schema declares, which is the kernel's own rule, so the chips enforce
nothing the kernel would contradict. The one narrowing is the review's own *Labels per image*
choice (see *Reviewing model labels*), which only withholds; it never removes a tag. The region has its own capped scroller, so thirty tag
classes cannot push the objects region off the panel. **No filter** — the lists rule is
about rows, and these are chips in a wrapping cloud, read at a glance; a third filter input
inside a panel that already has two would cost more attention than it saves. Revisit
if a real schema arrives with enough tag classes to disprove it.

**Annotations (lower).** Takes all remaining height and scrolls independently, and holds
**drawn shapes only** — a tag has no coordinates, renders in neither canvas layer, and is
assigned in the region above; counting it here would give a tagged-but-undrawn frame
`1 object` and a hide button that hides nothing. Top to bottom: header (the word
`Annotations` and the count, `k of N` while a filter narrows the list — hiding every object is the rail's hide/show-all button at
its foot, which writes the same hidden set the rows' eyes do, so there is one such control
and nothing to keep in step); the filter — *always*
rendered, because a control that appears once a list is long enough is a control nobody
finds; then the rows — **calm rows**, one quiet 28px line each, the detail on demand.

| | A row shows |
| --- | --- |
| At rest | `#N` · an 8px dot in the class's colour · the class · its values as **one muted line** (truncated; the row's title says all of it) · **one status glyph** |
| Hover, keyboard focus in the row | the same, with edit attributes, hide and `⋯` faded in (150ms) over the line's end on a ground that fades in from the left — laid over the line, never laid out in it, so nothing moves |
| Selected | a tint (`foreground` at 5%), the actions kept, and a second line opening (≤200ms, interruptible) with the values as quiet chips and each missing required value as an outlined chip with the warning dot — display only |

The status glyph is the most urgent of: a required value with none (the warning dot), hidden,
a model's work (the sparkle), a track — and its tooltip and accessible name say every one of
them, with a small corner dot when there is more than the glyph shows. A person's complete,
visible, untracked shape carries none: absence is the human case. The values line says, in
declared order, a select's value, a true boolean's name, a number's or a string's name then its
value — the shape's name first where the class accepts more than one geometry — and a boolean
that is false, or absent, says nothing. **Colour is the class's dot and nothing else**: no
class-coloured text, chips on a muted surface (`muted-foreground` at 8%) in muted ink, the
warning colour on the missing dot alone.

The `⋯` — and a right-click on the row, which selects it — opens the row's menu: *Edit
attributes*, **Class ▸** (the same `reassignChoices` rows the canvas's right-click and object bar
draw, digits included, a refused class disabled with its reason), *Show track* when a track
follows the object, *Model details* on a model's label, *Hide*, and *Delete* last. A write the frame does not permit is absent from
it. A pose is not a row here: the panel lists it in its own Poses region (below), and the eye
hides it from the canvas like any other object. A scan's cuboid
or 3D polyline reads `3D box` or `3D polyline` and its true attributes on the values line
(`3D box · parked`), and, selected, its extents and heading on a second line (`4.60 × 1.90 ×
1.55 m · yaw 0°`; a polyline's vertex count); it selects from its row, its eye hides it from
the scan view, and its track and its delete are in its menu. Hidden = the row's words at 45%. The whole row is the select target —
an invisible button filling it — and the row's own controls sit above it as siblings, never
inside it. Selecting from a row does not take keyboard focus: the press leaves focus where it
was, and if it was outside the canvas it moves to the canvas, which reads its chords off its
own root, so Delete and the other keys act on the selection. ↑/↓ move between rows for a
keyboard already in the list, and Enter on the selected row opens its attributes. The actions
always show where there is no hover. Every row, heading and dot in the panel starts on one
inset.

**An object's attributes open in a form beside the panel.** A row whose class declares
attributes carries an edit button (`Edit attributes of object N`) — on hover, on keyboard focus
inside the row and on the selected row, like hide and `⋯` — and Enter on the selected row and the
canvas bar's *Attributes* open the same form. It opens a non-modal dialog
anchored to that row, to the **left** of the panel and over the stage: 344px wide, with a 6.5rem
label column and a control per attribute in the class's declared order, and a head naming the
class and the number, how many values are needed, and a `×`. It never covers the panel, and
nothing in the list moves when it opens. It follows the selection — selecting another object
moves it to that row (to one whose class has nothing to edit, or to no object, closes it) — and
it is not dismissed by a press elsewhere, since choosing a value and drawing are one working
session. Escape or the `×` closes it. Focus follows the WAI-ARIA pattern for a non-modal
dialog: the edit button moves focus to the first control, and closing from inside returns it to
the button; a form that only followed the selection does not take the keyboard. Escape in a
field with a draft reverts the field first.

A select is a full-width dropdown reading *Choose*, or segments when it has at most three options
that are each at most eight characters, so every option reads whole; pressing the chosen
segment again clears it, and a clear `×` sits beside any select, number or string that has a
value. A boolean is a switch that says **Yes**, **No** or **Not set**: off writes `false` — the
kernel reads *required* as a key being present, so a boolean somebody switched off has been
answered — and *Not set* is only what an absent key says. A number is an input that commits on
blur or Enter and reverts on Escape; one that does not parse is shown invalid and never
written. A string is a textarea that grows to show all of itself and commits the same way;
Enter commits it and never adds a line. An emptied field clears the attribute, and clearing
removes the key. Every change is `replaceAnnotationCommand` with the new attributes — one
change, one undo step, exactly like a reassignment — and a field's draft is committed even
when a press on the canvas moves the form before the field could blur. Read-only renders the
same controls, disabled, with a line saying why and no clear buttons.

**A text region's transcription (#1713).** When the class designates text
([Text regions](../schemas.md#text-regions)), the form leads with the designated
transcription, then an **unreadable** switch, then the other attributes as declared; the reading
order, when designated, is the ordinary number input. The transcription is a string field where
three states are told apart by a line beneath it: *Not read yet* (no key), *Read as empty* (the
value `""`) and, for an unreadable region, *Unreadable: no reading needed*. Typing and then
emptying the field writes `""`, an empty reading, while the clear `×` removes the key, which is
the one place an emptied string is not a cleared attribute. The switch sits over a **boolean**
legibility attribute and is its inverse: on writes `false`, off writes `true` (*Legible*), and an
absent key reads *Not judged*. It never writes or clears the transcription. A row says `empty` or `unreadable` on its values line, and a region that is
unread and not unreadable carries a *Needs a transcription* mark in its status and *Not read
yet* in the form's head, which is how a region proposed by a model without a reading waits for a
person: correcting it is the same field, with the same undo step. The mark is information only,
like a required value. The browser enters and corrects the designated attribute; it cannot designate one or remove
a designation, which a schema file does through REST, the CLI, MCP or the SDK.

**Required is information.** The dot in a row's status and beside an attribute's name (*Needs a
value* on hover — on the row it names the attributes — and as its accessible name) says a required attribute is empty. Nothing is
disabled or refused because of it, and a required value can be cleared like any other — the
rule is the kernel's (`MissingRequiredAttribute`, on save), and a client that enforced it would
be a second spelling of it.

**Vertices, under the object rows, while exactly one polyline is selected.** A vertex has no
selection of its own and every canvas gesture on one is already taken, so this is where a
vertex is marked occluded. Header — the word `Vertices` and the occluded count, with
`, N unlabeled` appended only when a vertex is recorded `unlabeled`, or `Not recorded` while
the lane carries no visibility — then one toggle per vertex, numbered in point order, on a
five-column grid of equal cells so three-digit numbers line up, inside a scroller capped at
about eight rows. A toggle is pressed (`aria-pressed`) when occluded and stays binary; an
`unlabeled` vertex is unpressed like a visible one but carries a question-mark glyph, muted
ink, and `(unlabeled)` in its accessible name, so the two never read the same. Each press is
one undoable edit, and the one-line hint above the grid says so.

The toggles are **one `toolbar` with a roving tab stop**: Tab enters on the last toggle used
and leaves in one press however long the lane is; Left and Right step one vertex, Up and
Down one row, Home and End jump to the ends; Space or Enter toggles. Hovering or focusing a
toggle **rings that vertex on the canvas and writes its number beside it** — the store's
`highlightedVertex`, beside the selection and outside the history — which is how "vertex 23"
is found on a lane. Only the pointed-at vertex is numbered: forty numbers over the picture
would hide the lane they label. Ctrl/⌘+Z and Shift+Ctrl/⌘+Z on a focused toggle undo and
redo; see the keyboard note under the pinned version.

**Lane corrections, under the toggles while a lane is selected and the page is writable.** The
vertex in hand is the toolbar's tab stop, numbered as `3 / 6` between previous and next
buttons; Page Up and Page Down skip ten vertices on a long lane. Each control is one undoable
edit, and a control that cannot act stays in place, `aria-disabled`, with the reason in its
name.

| Control | Effect |
| --- | --- |
| Add (Insert) | A vertex at the middle of the segment after the vertex in hand; it takes that vertex's visibility |
| Delete (Delete) | Removes the vertex in hand and its visibility; refused at two vertices |
| Nudge (Alt+arrows, Shift for ten) | Moves the vertex one image pixel, clamped to the image; fractional coordinates are kept |
| Extend start / end | One vertex continuing the last segment's direction and length, recorded `visible` when the lane records visibility; refused when the image edge would clamp it onto the end |
| Reverse | Walks the lane from its other end, visibility turned with its points. Never done implicitly; `tusimple` refuses a lane whose Y does not ascend, and this is the explicit way to fix its direction |
| Split | Cuts at an interior vertex into two lanes of the same class, attributes and provenance; both keep the cut vertex, so nothing is lost |
| Join | Merges a chosen lane into this one at their nearest ends. Refused unless class, provenance, model and attributes match. A coinciding vertex is kept once; a lane that recorded no visibility joins as `unlabeled`, never as a guess |
| Smooth (Preview, Apply, Cancel) | Pulls each interior vertex toward its neighbours' midpoint. Ends, vertex count, order and visibility stay; the preview is drawn but not in the history until Apply |

A lane is never closed and vertex order is never changed by any of them. Correcting a model's
lane edits geometry only: its provenance, model, confidence and class stay, so it is still
reviewed as a proposal.

**The same corrections on the canvas, under the select tool.** A line under the extend
buttons names the two canvas gestures.

| Gesture | Effect | Without the gesture |
| --- | --- | --- |
| Drag a vertex of the selected lane | Moves that vertex alone, clamped to the image; its visibility stays | Nudge (Alt+arrows) |
| Double-click a segment (a double tap on a touchscreen) | A vertex at the point of the segment nearest the click, after the segment's first vertex; it takes that vertex's visibility, and a lane that records none still records none. Refused on a vertex and more than 15 screen pixels from the line | Add (Insert), at the middle of the segment |
| Alt+click past an end, one lane selected | A vertex at the pointer, clamped to the image, added to the nearer end; recorded `visible` when the lane records visibility | Extend start / end |

Each is one undoable edit. Alt+click on the selected lane's own line, short of an end, does
nothing; on one of its vertices it is an ordinary drag; with no lane or several shapes
selected Alt changes nothing. A touchscreen has no Alt, so extension there is the panel's
buttons. Double-click is the plain gesture because a single press under the select tool is
already a selection or a drag, and Alt because it is the one modifier the select tool did not
use: Ctrl/⌘ and Shift change the selection. A read-only page does neither: a press there only
selects.

In the read-only mode the toggles stay, **disabled rather than hidden** — `aria-disabled`,
so they keep the tab stop, the arrows and the canvas highlight — and the hint goes, because
nothing can be pressed: what is recorded is still worth reading there.

**Unknown stays unknown until somebody says.** A polyline loaded without `visibility` holds it
as unknown, and saving it untouched sends no `visibility` key — so nothing is written that
nobody judged. The first toggle is a judgement of the whole lane, and records the whole list:
the pressed vertex `occluded`, every other vertex `visible`. The person pressing it is looking
at the lane drawn over the image, and leaving a vertex unpressed is saying it is seen — the
same reading a newly drawn polyline gets. Clearing a mark records `visible` too. The annotator
therefore never writes `unlabeled`; a state that arrived from elsewhere (an import, an agent)
is kept as it is until somebody presses that vertex.
A newly drawn polyline records every vertex `visible`. Edits keep the list aligned with the
points: a moved lane or vertex keeps it, an inserted vertex takes the state of the vertex
before it — so a vertex added inside an occluded run stays occluded — and a deleted vertex
takes its own state with it.

**Precision, under the object rows while the selection holds a box, a rotated box, a polygon or a
line.** A `Precision` header names how many shapes are selected. What applies is read off
`selectionTransforms`; a control that does not apply to this selection stays in place,
`aria-disabled`, with the reason in its name and tooltip. Every edit is one undoable step and
changes geometry only, so a model's proposal keeps its provenance, model and confidence.

| Control | Shown for | Effect |
| --- | --- | --- |
| X, Y, W, H | One box | Typed in image pixels. Enter or leaving the field commits, Escape puts the value back. A value that is not a number, under 3 px, or past the image edge is refused, not clamped, with the reason under the fields |
| Centre X, Centre Y, W, H, Angle | One rotated box | The same, the angle in degrees. The box is stored canonical — the width is the longer side, the angle from −90° to 90° — so typing a height above the width swaps the two and turns the angle 90°. Only the centre must lie on the image |
| Move (arrows) | Any selection | Moves every selected shape one image pixel, ten with Shift, by the same amount, cut short so each stays in frame. On the canvas the arrows do this while such a selection exists, instead of stepping frames; Escape lets the selection go and the arrows step again. A selected joint keeps the arrows. Refused while a tag is selected |
| Rotate − / + with a 1°, 15° or 90° step | A selection with a rotated box | Turns each rotated box about its own centre onto the next multiple of the step. Refused unless every selected shape is a rotated box |
| Align left / centre / right / top / middle / bottom | Two or more shapes | Moves each shape on one axis so its extent lines up on the selection's edge or middle; a rotated box counts by its corners. Refused, not clamped, when a shape would leave the image |
| Space horizontally / vertically | Three or more shapes | Keeps the two outermost shapes and moves the rest so the gaps between neighbours are equal. Refused while a tag is selected or when the shapes are already evenly spaced |
| Merge | Two polygons | Joins two polygons of one class that share a run of edges into the first; the second is removed. Overlapping polygons are refused, and a pair that would be disjoint or enclose a hole is refused with a pointer to the mask brush, which holds both |

**One polygon selected** adds its vertex list and tools below. The vertex list is the lane's
toolbar (arrows, Home, End and Page keys move; Alt+arrows nudge, Shift for ten; Insert adds;
Delete removes), with a press picking the vertex in hand instead of marking it occluded; the
vertex in hand is ringed on the canvas. Previous and next wrap round the ring. Delete is refused
at three vertices. *Cut from vertex n to…* lists only the vertices a cut can reach — not a
neighbour, and not one whose chord leaves the polygon or runs along its edge — and *Split* makes
two polygons that share the chord, the new one copying every other field. *Snap dragged vertices
to other shapes* makes a dragged polygon vertex land on another shape's vertex, else its edge,
within the grab tolerance. *Simplify* takes a tolerance in pixels (slider or number) and states
`7 → 4 vertices`; *Preview* draws the result on the canvas without entering the history or
letting the autosave fire, *Apply* keeps it as one step, *Cancel* drops it and leaves the history
as it was. A tolerance that would remove nothing, leave fewer than three vertices or make the
polygon cross itself is refused with that reason.

In the read-only mode the values stay readable, the fields are read-only, and every edit is
disabled with *Viewing only*. The arrows step frames there.

**Tracks (a column beside the rail), on a frame of a sequence source.** A [track](../annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks)
follows one object through the frame occurrences of one video, image-sequence or point-cloud-sequence source. The
rail's Tracks button (`tool-tracks`, the tracks glyph) opens and closes a full-height column between the
rail and the picture, holding the region, on a scan as on a picture. **It never covers the picture**: a
fitted picture is fitted again in the room left, and a view someone zoomed or panned keeps its zoom, as
does a shape being drawn. The rest of the page keeps working beside it, so an object can be selected,
drawn or corrected with the tracks in view. An object row's track
glyph (when the track is what its status shows) and its menu's *Show track* open it too, on that track.
The rail's button closes it, and so does Escape pressed inside it, which gives the canvas the keyboard back;
Escape on the canvas stays the canvas's own. Opened with a press, the canvas keeps the
keyboard; opened from the keyboard, the column takes the focus. Only one of Tags and Tracks is open at a
time, and stepping to another frame keeps it open. The column is 360px wide and never scrolls sideways.
The side panel stays beside it from a 1128px window; in a narrower one the tracks stand in the side
panel's place until they are closed, down to 256px wide at the 768px floor, and a control that needs the side
panel (`C`, *Edit attributes*) closes them first. The
list has its own scroller, as tall as the tools under it leave it and never shorter than a dozen
rows, less a source's heading; the column scrolls where both do not fit, and a row focused under the
propagation review's sticky action bar scrolls clear of it. The button is there when the frame sits in a
sequence whose tracks were read, and also when that read failed, so the failure has somewhere to be said. The
region reads the frame's occurrences in every source (`GET
/projects/{id}/assets/{id}/occurrences`) and renders only when it has some; a folder's frame and an
upload in no sequence have none. A scan of a point-cloud sequence has the same region, the same
writes and the same refusals as an image, with its cuboids where an image has its shapes. Identical bytes imported into two
sequences are one asset in both, and each source keeps its own tracks, so the region reads and
lists the tracks of every source the frame sits in; with more than one, each source's tracks sit
under its name (each read from `GET /sources/{id}`, only when there is more than one), and a
track's name, a badge and a write's outcome name the source too (`car 7 in drive-b`). Sources of the
same name also say when each was imported (`drive.mp4 (imported Dec 1, 2026, 9:30 AM)`), with their
place among those of the same minute (`…, no. 2`). The heading stays in view while its rows scroll. A name not
read yet heads its tracks `Reading the name…`, one that cannot be read `Name not read` with the
failure said under the region, and an outcome then names no source rather than a stand-in. A read
that fails says so in the region's place, with *Try again*, when nothing else can be shown; one
source whose tracks cannot be read says so under its own heading, beside the sources that
answered; a later reread that fails says so under the tracks it still shows. Header — the word `Tracks`, the count across every
source, and a `+` that starts a track from the selected object; then one row per track of the
source in creation order: swatch, the track's name (its class and its
imported id, else `#n` in creation order — a track has no name of its own), `here` when it observes
this frame, and how many frames it observes. Pressing a row follows that track: a left accent rule
and a tint, as a class row, because both are a choice of what to work with rather than a thing on
the picture. Following is held above the frame, so it survives moving between frames, and the followed
row is brought into view.

The followed track opens beneath the list: its standing in this batch in a line
(`3 of 4 settled in this batch · 2 outside it`, from `GET /tracks/{id}/status`, derived on every
read), `‹` and `›` either side of where it is on this frame (`On this frame at source 12`), then the writes.
**A frame has two numbers, and the panel says both.** The editor counts a job's frames from 1
(`Frame 2 of 40`); a source numbers its positions, and a clip need not start at 0. Wherever the
panel names a frame — a proposal row, a seed, a keyframe chip, a timeline cell, a write's outcome, a
repair, a repropagation's keyframes, a refused undo — it says both, in one form (`Frame 2 · source 41`, `frameName` in `trackTimelineModel.ts`),
and `Source frame 41` for a frame the job does not hold. A range or a list of frames — the frame fields, a run's span, an acceptance preview, the frames a
correction invalidated, what an undo removes — is in source positions and says so (`source frames 41–48`), except
that a list of one names its frame both ways.

**A step opens the asset of the track's previous or next observation, through the same save-first
path as the stepper**, and only an asset this job carries: observations on assets another job holds — the
rest of a sequence a correction batch did not take — are passed over, and the frame it lands on says
`Passed over 2 frames outside this job.` Where nothing in the job lies that way the arrow stays,
disabled with its reason (`No later frame on this track`, or `Every later frame of this track is
outside this job (3)`). Gaps need nothing: a track ends where its observations end and reappears at
the next one. A frame whose bytes repeat at two positions is one asset at two occurrences, so the
position last stepped to is what tells the two apart. On a scan a step, or a press of a cuboid's
track badge, also selects the cuboid the track follows there, once, in the stage's own selected
highlight, so stepping keeps you on the same object. A selection made on that scan first is kept,
and reaching a scan by plain navigation selects nothing; on an image the selection is left alone.

**Two writes, both a job's, both the kernel's to judge.** *Add selected object* observes the one
selected drawn object at this frame, and *Remove from track* takes the track's observation here away
— the object stays, as the kernel keeps it. The `+` starts a track of the object's class
observing the object, in one write: a refusal leaves no track behind, and says why.
Adding and starting save first, so an object drawn a moment ago is stored before a track names it,
and a refused save stops there with its own notice; removing names only the occurrence and needs no
save. What a write came to is held above the frame, so one that lands after a step is still said. Where this frame is several positions of its source, a write
asks which (`At frame 1 · source 4`); starting a track on a frame in several sources asks which position of
which source (`At frame 1 · source 0 in drive-b`), and adding names a position of the followed track's own
source only, since a track never spans two. Removing is gated on the frame declaring `annotate`; adding and starting
on its declaring `observe`, which a frame of a model's labels nobody has judged yet does not. Each
is otherwise withheld with its reason: `Viewing only`, the frame's own `withheld_actions` code as
prose from the one vocabulary (`ASSET_NOT_JUDGED`: confirm or edit the model's labels first),
`Select one drawn object to add it`, `That object is already on car 7`, `The track already follows
an object on this frame`. An object of another class is listed-and-refused, as the reassignment
menu refuses a geometry: `This track follows “car”`. A shape of another kind than the one the
track reads as `geometry_kind` (a rotated box counting as a box) is refused the same way, with the
kernel's own `TRACK_GEOMETRY_MISMATCH` wording. On a scan a track follows cuboids only, so a
selected polyline is withheld from both writes with `A track follows a scan's cuboids only — a
polyline cannot be on one.`, and a track write the kernel refuses `INVALID_ANNOTATION` is said as
that rule, for an image or a scan. What only the kernel can know — an asset
another job carries, a declaration gone stale — is its refusal, rendered under the region as prose;
what landed is said there too (`Added at frame 1 · source 4`). Why the `+` is withheld is also said
in words under the Tracks head (`New track: Select an object to start a track from it`) and is the
button's description, so it is found without hovering; a track write in flight is not said there, so
the line does not flicker. Changing a track's class and deleting a track
are not offered in the editor; splitting and merging are, below.

**The sequence's timeline** sits under the tracks: one cell per occurrence of the source (`GET
/sources/{id}/occurrences`), never per asset, so a frame whose bytes repeat is two cells. The
followed track's observations fill the cell, a frame not on it is a muted cell, and a frame another
job holds is a dashed outline that cannot be opened (`Another job holds this frame`). A thin strip
above each cell carries the frame's progress in the progress dot's tints, without its shape, and a
frame that does not declare `annotate` says why in its name. The cell of the occurrence on screen is ringed. A row of
marks under the cells says, by a lucide icon and in the cell's name, never by colour alone: a
**reviewed keyframe** (`Diamond`: a frame carrying labels at a progress a person judged —
`annotated`, `review_pending` or `accepted`, the kernel's keyframe rule; no new concept), and, once a
propagation answered, each occurrence's proposal as **pending** (`CircleDashed`), **accepted**
(`Check`), **stale** (`TriangleAlert`) or **rejected** (`X`), and a **gap** (`Minus`) where the run
reached a frame and proposed nothing; the legend names each mark shown. A cell shares the row's width
at no less than 20px and carries a 16px mark; a long sequence wraps onto more rows, scrolls
inside itself past about five of them with the frame on screen in view, and never scrolls sideways. A repeated frame's two
occurrences carry their own marks. The strip is one tab stop: the arrow keys, Home and End move
between cells, and a press, or Enter, opens that occurrence through the same save-first path as a
step. Beside it, `‹ gap ›` steps to the followed track's previous or next frame it misses (only
between its first and last observation, passing over frames outside the job), and the up and down
chevrons follow the previous or next track. The keys are `b` / `f` along the followed track, `shift+b` / `shift+f` to
its gaps, and `m` / `shift+m` to the next or previous track, listed on the shortcut sheet while the
frame sits in a sequence; each answers nothing where there is nowhere to go. A score is said only
where the wire carries it: a stored observation has none, a proposed box has its detector's, named in
the cell as a model score of 1 and not a probability. A cell whose propagated proposals all score low
for their run carries a `ChevronsDown` beside its mark and *score low for this run* in its name, with its own
legend entry; a previewed track's frames are never marked low.

A help button (`CircleHelp`, *What the marks mean*) ends the legend row and opens a popover that
explains every sign a cell can draw, each beside the same icon or swatch and the words the legend
uses; a cell's name says the same words, naming the frame's progress, the proposal's score or the
lock reason where the legend has a general word. It lists the progress strip with one swatch per
tint (*annotated* and *accepted* share one, and the strip drops the progress dot's shape); on the
cell, *on the track*, *not on the track*, *outside this job*, *on the track, outside this job*,
*dimmed* (not writable here; the cell's name says why), *this frame* (ringed), *frames missing* (a
hairline before a cell where the source holds no frames in between) and *run stopped: frame already
has work* (a warning notch); the previewed proposal's dashed bar; each mark; *score low for this
run*; and the *run range* line under the cells, which is the tracking form's range, drawn once the
form holds a valid one, before any run as well. Under the list it says the score rules: a raw model
score from 0 to 1, never a percent or a probability; low is relative to its run, needs at least four
proposals whose scores are at least 0.05 apart, and never splits a tie at the cut-off (0.1, 0.1,
0.5 and 0.9 mark nothing); low and stale are separate signs. Enter or Space opens it, focus moves
into it, and Escape closes only the popover — the tracks around it stay open — and returns
focus to the button.

**Correcting the followed track from this frame**: *Split here* cuts it at this occurrence (`POST
/jobs/{id}/tracks/{id}/split`), *Merge…* takes another track of the same source into it (`…/merge`),
and *Reset from here* takes its observations at this frame and after off the track in one request
(`…/unobserve`), leaving the objects; a frame that does not declare `annotate`, or another job holds, stays
and is named. Each asks first, inline, and says that the change is stored at once and outside the
undo history. *Track again from here* fills the tracking run's range from this frame, and is withheld
while a run is still working. A refusal is
the kernel's, in the one vocabulary (`TRACK_SPLIT_EMPTY`, `TRACK_CLASS_MISMATCH`, …); a refused
reset says that nothing was removed.

**Tracking with a detector** (*Track with a detector*) runs [detection and
association](../inference.md#tracking-through-a-sequence) over a range of the sequence: a first and
last frame (filled from the frame on screen with *From this frame* / *To this frame*, at most 300
occurrences, and positions the source holds), a detector whose `detect` offer answers in boxes, how
it is asked when it answers both words and its own class list, and the link settings with the
kernel's bounds. *Propagate a mask* is shown and withheld: `Prompted temporal mask propagation is not
supported`. The run's progress, a cancel asked for, a cancelled or failed run and a refusal are said in
words; nothing is written until an Accept. What it proposed is listed with the model, revision,
runtime, prompt, `greedy_iou_v1` and the parameters, each track with its span and mean confidence; the
eye previews one on the timeline as a dashed row under the cells, apart from anything stored; a run
that stopped at a frame already carrying work marks that cell and says why. Rejecting or discarding
sends nothing; *Accept selected* saves first, then sends the chosen tracks unchanged with their origin,
all or none, and rereads every frame it can touch; while it is in flight the selection and the
rejects are held. A change of job, pinned schema, the detector's revision or the range, or a
`PROPOSAL_STALE` / `PROPOSAL_MISMATCH` refusal, drops the proposals with the reason; nothing is asked
again on its own. A run still working is never dropped — its answer is judged once it has one — and
another sequence on screen only hides the review until the run's sequence is back. The run and the
review are held above the frame, so stepping keeps them.

**Propagating from keyframes** (*Propagate from keyframes*) carries one object from its reviewed
keyframes through a range of the sequence with a model's [sequence
session](../annotations.md#propagating-from-keyframes), over the [REST
routes](../surfaces.md#sequence-auto-labeling-over-rest). The seeds are offered from the followed
track's observations and the object selected on this frame once it is saved; one on a frame nobody
judged here, on another job's frame, or that is not a box or a mask is listed disabled with why. The
seeds are listed by position, so choosing one or selecting an object never moves a row.
The form opens filled in. The keyframe is the open frame's when it can seed a run (the selected object's
first), else the only one that can; with several to choose from, none is ticked. The direction —
*Backward*, *Both ways*, *Forward* — starts at *Forward*, or at *Backward* where no frame follows the
keyframe. The range runs up to the object's next listed keyframe, which it leaves out, or as far as one
run covers. These defaults are the panel's: a request still names each one. A keyframe ticked or
unticked, a direction or a range set by hand is never replaced, and a range nobody edited follows the
keyframes and the direction. The range is a first and last frame (*Fit to the keyframes* fills at most 300 occurrences on the side
the direction names, or *From this frame* / *To this frame*), and the panel counts the frames the
seeds reach — a walk stops before another keyframe or a seed's own picture — those the server will
skip, and, since each keyframe answers for itself, how many proposals at most when a frame between
two keyframes gets one from each. The keyframes and the model share the panel's first row, and the
direction, the range and *Propagate* its second, so the launch stays in reach on a short screen. A chosen selected object stays chosen after stepping to another
frame; a chosen track keyframe that is no longer offered stays listed and blocks the launch until it
is unchecked. *Propagate* is withheld, with the first thing to fix, for no keyframe, keyframes of two
classes, a range that does not hold every keyframe, runs off the sequence or spans more
than 300 frames, a range in which the seeds reach nothing, and one in which no frame reached takes a
proposal, counting those frames by what blocks each: unreviewed model labels, in review, accepted,
skipped or outside this job. Where the job counts more frames than the page loaded, a frame missing
from the list is not judged: the launch stays open, the range says how many the server is to check, and
the default range still stops before a keyframe on one. What is wrong is said politely under the range as soon as a keyframe is
ticked, the range was edited or a launch pressed. Propagation does not write the frame on screen, so it is
gated on the job, not the frame: it is withheld while the job does not declare `pre_label` — the
job's declaration for an unattended model run into it, an open batch and an unfinished job, as no
action declares propagation itself — and the server judges again whether each frame takes a proposal.
*Propagate* saves first, so a seed drawn or edited on this frame is read as stored. The model list puts the SAM 2.1
checkpoints first; no model capability declares a sequence session, so another model stays offered
with a note and its run fails as `SEQUENCE_SESSION_UNSUPPORTED`, said in words. The built-in
stand-in at revision `sequence` runs, so it carries no note. The run's progress
is a bar and `done` of `total` frames; *Cancel the run* asks the queue to stop it, and a cancelled
run keeps the proposals of the frames it answered for review and says how many were never asked.
A run that proposed nothing says so and offers only *Dismiss*, with nothing to accept or reject.
The review counts `N proposals on M frames` — where the two differ it says that a frame between two
keyframes gets one proposal from each — and its status counts are of proposals. It lists every proposal with its frame, its keyframe, its score and the kernel's status
(`POST .../sequence-proposals/review`, reread after every write to the job); a rejection is sent
only with the review, never stored, and can be taken back; the list shows a rejection or its undo at
once, while only the kernel's accepted and stale stand over it. A stale proposal's row says every
cause the review names in `reasons`, each in words from one table (`STALE_REASON_WORDS` in
`propagationModel.ts`): a keyframe edited, deleted or no longer judged, another schema version, the
connection's model, the range, the frame's picture or progress, a label confirmed since, or one
already propagated onto the frame; a cause this build does not know reads *something the run relied
on changed*, and a review that names none falls back to the client's own reading.

**After a correction** — a keyframe edited, deleted or added, or anything else that makes proposals
stale — the review heads its list with *N suggestions invalidated — source frames …* (a single one by name, *frame 2 · source 41*) and the distinct
causes. *Repropagate affected frames* is the one way to recompute, and never runs on its own: it
saves first, then sends the run's origin and proposals unchanged with the run's own keyframes — by
the label each named, which the server reads as it is now — plus any keyframe checked in the form
that is an observation of the run's own track (the followed track, when it holds one of the run's
keyframes), to `POST .../sequence-proposals/refresh`, which writes nothing. Unchecking a keyframe in
the form never drops one of the run's, and a keyframe of another object of the same class is never
sent; the group's note names what is sent (*From the run's keyframe on frame 2 · source 41 and
keyframe on frame 5 · source 44 added from its track as they are now, plus any label accepted from
it that you edited since*). The server
adds each such edited label as a keyframe of the same object, so the refreshed run's own keyframes
include it. It is withheld, with the reason, on the same job declaration as
*Propagate*, while a run or an acceptance is in progress, while an accept is being undone or redone,
and while another repropagation works; when a stale cause is another schema version or the run's
model, which a repropagation cannot answer, it is withheld and says to propose again. While it works the group says
how far it got and offers *Cancel repropagation* (the queue's cancel), which takes the focus, and
*Accept selected* is withheld. When it succeeds its proposals replace the list: the selection, the
rejections and the last bulk rejection follow each carried proposal to its new id, and a superseded
or rerun proposal leaves them and the picture; the outcome says which source frames were rerun, how many suggestions are
new, kept or replaced, and the focus moves to it. Accepted labels and every frame it did not affect
are untouched. A cancelled run, a failed one, one something it relied on changed under while it ran
(`PROPOSAL_STALE`, which the run reports for a keyframe, the schema pin and the model alike, so the
words do not guess which), or one that cannot be read keeps the list shown and says so. Discarding
the run, or launching another, forgets a repropagation still working, and one whose answer arrives
for a run no longer shown says so and replaces nothing.

**Propagation jobs** lists, under the review, the sequence's `annotation.sequence_proposal` and
`annotation.sequence_refresh` background jobs (`GET /background-jobs`) — those this page started for
the source, and settled ones whose answer names this job and source — newest first, each with its
state (*queued*, *running* with frames answered, *done*, *failed*, *cancelled*) and a *Cancel* for
one still queued or running; cancelling one moves the focus to its row. It is read once while the
form is open or the page has started a run for the source, and polled only while a run this page
started for the source is queued or running — another person's or another sequence's run never
keeps it polling. Each answer is cut to the sequence runs and their results, which carry every
proposal, are not kept. It is absent when there is none; a list that cannot be read says so.

**A proposal is drawn on its frame while it is weighed.** A ticked pending proposal on the frame on
screen, and the row pointed at or focused, are drawn over the picture in the dashed
outline every shape not stored yet wears, in the class colour over a light fill, the pointed-at one
haloed, so none is taken for a stored label; never stored and never pressed.
Only a box or a mask is drawn, and only the frame on screen's. A proposal leaves the picture when it
is unticked, accepted, rejected or discarded; the row under the
pointer is drawn over the focused one, which is drawn again once the pointer leaves; both are let go
when the popover closes, so the ticked ones stay to be judged with the popover shut. A row's frame
link keeps both: the frame it opens draws the ticked proposals and the row followed there, which takes
the focus back in the list, so it is let go as any focused row is. With the
popover shut the drawing comes from what was last read: a save rereads no status and a run is not
polled until the popover opens again.

**A proposal's score is not a probability.** The wire carries one `confidence` per proposal, a raw
model score in [0, 1] that nothing declares calibrated, so the row says *Score 0.87* beside a short
meter whose length is the score — never a percent — and its name, its tooltip and the row
checkbox's description say *Model score 0.87 of 1 — a raw model score, not a probability; it is not
calibrated.* The timeline cell says the same in short. **Low for this run** (`ChevronsDown`, in
words) marks the proposals in the lowest quarter of the run's own scores; it is relative to that run
and is no threshold. A run of fewer than four proposals, or one whose scores lie within 0.05 of each
other, marks none, and tied scores are treated alike: a tie that would overfill the quarter is not
marked. Low and stale are separate signals with their own icon and words, so a stale proposal with
a low score shows both. The wording lives in one place (`scoreWords`, `LOW_FOR_RUN_NOTE` in
`trackTimelineModel.ts`; the rule is `lowForRun` in `propagationModel.ts`).

**Where these came from** is a disclosure at the top of the review — a button, opened and closed
with Enter or Space — naming the model id, its revision, the model reference, the runtime (or *not
recorded*), the algorithm, the direction, the frame range and the keyframes. Each row keeps its
keyframe and whether a nearer keyframe also answered (its rank) beside the frame, in the checkbox's
description too. The wire carries no kind of score, no calibration, no occlusion and no
association-uncertainty signal for a proposal, so the review shows none of these; only the score,
the rank, the keyframe and the run's origin are shown.

**Reviewing in bulk** chooses proposals one at a time by their checkboxes, or several at once:
*All pending* takes every pending proposal, one per picture — the nearest keyframe's where a picture
has two; *Invert selection* (its tooltip: it swaps which pending proposals are selected and rejects
nothing; withheld with the reason said under the row when nothing is pending) works picture by picture — a picture holding a selected pending proposal is left
with none, and every other picture takes its nearest-keyframe pending proposal — so it never chooses
two on one picture; *Clear* empties the selection; *Source frames from … to …* with *Add these frames* adds
that range's pending proposals, and the range empties once an acceptance lands; and, when a run has more than one keyframe, *Add from keyframe* adds
the pending proposals one keyframe answered, each button counting them. Adding keeps one proposal per
picture: a picture already holding a selected pending proposal keeps it, while a selected proposal
that has since gone stale or been accepted holds no picture. Only a pending proposal's checkbox can be
ticked; a selected proposal whose status the review later reads as accepted or stale stays in the
selection, unticked, so the preview can say what became of it, and is never sent. One run carries one
object, so selecting by object is selecting the whole run; the review offers no grouping across runs.

*If you accept* previews the acceptance; its first line, a short summary — what it stores, on which
frames, all or none — is the only part announced as it changes. What each line rests on: the statuses — what is sent, what is already accepted and not
sent again, what reads stale and is not sent — are the server's review answer; until that answer is
read for the current request (an earlier answer shown while the next is asked does not count), the
preview says the statuses are not read yet and the server judges each proposal again. Which of the
sent frames already hold labels comes from the job's asset listing (its label count), and each
proposal is added beside them; nothing stored is changed. Two proposals on one picture is computed by
the client from the one-per-picture rule the server enforces — it would refuse them as
`PROPOSAL_MISMATCH` — so *Accept selected* is withheld with that reason rather than sent, and the
preview then reads *Accept is withheld:* and the reason, with a warning icon, and says nothing of
what storing would do. Only a pending row carries a reject button; an accepted or stale row has none.
*Reject selected* rejects every selected pending proposal at once and *Undo reject* takes exactly
that rejection back, making those proposals pending and selecting them again one per picture. Both
are said on screen and announced in a short polite message that says the truth of it — how many were selected again,
and how many were left pending because their picture already had a chosen proposal — and the next
action clears that message and the last acceptance's outcome. *Undo reject* is shown only while
there is a rejection to undo; pressing it moves focus to *Reject selected*. *Clear* stays in place,
withheld with a reason, when nothing is selected. A withheld control here — *Accept selected* included — is drawn
dimmed, with the not-allowed cursor and no hover ground or press, yet stays focusable with its reason
as its tooltip. *Accept selected*, *Reject selected* and *Discard all* sit in a bar that stays at the
bottom of the popover while the list scrolls. A rejection — one row's or the
selection's — is the reviewer's: it lives on this screen, travels only with the review request
(`rejected`), is never stored, and is forgotten when the run is discarded or another is launched.

*Accept selected* saves first, then sends only the selected pending proposals, unchanged with their
origin (`POST .../sequence-proposals/accept`); the server stores them all or none. A partial
acceptance leaves every proposal it did not send as it was: unselected proposals stay pending and
unselected, and rejections stay rejected. From the press until the request settles, or until the
page's save is refused, *Accept selected* is withheld as *Accepting…*, and *Propagate*, *Reject
selected*, *Discard all* and the checkboxes are held too, so a second press is not possible. When the
save finishes, the acceptance is sent only if the same run is still shown and every chosen proposal
is still selected and not rejected; otherwise nothing is sent and the panel says so. The acceptance is
idempotent on the server: a proposal already stored is counted, not written again, and the answer says
so — *Nothing new was stored — all N were already accepted* — while a selection that is all accepted
withholds *Accept* as nothing to do. A refused acceptance stores nothing and says why in words
(`PROPOSAL_STALE`: a keyframe, the schema or the model changed; `STALE_WRITE`: a frame changed while
storing); the selection is kept, the review rereads, and the preview then names the selected frames
that went stale, so accepting again sends the rest. The keyframes and every other stored label are
never changed.

**An acceptance is one editor step.** *Undo accept*, beside the acceptance's outcome, removes
exactly the labels that acceptance stored (named in its description: *Removes the 3 labels on
source frames 42–44 the last accept stored*): it saves first, reads each label back (at most four frames at
a time), and deletes them in one request through the page's own delete path (`DELETE
/jobs/{id}/annotations`) only when every one is still as stored. One edited or removed since refuses
the whole undo, naming the frame (*The label on frame 3 · source 42 was edited since the accept*),
with nothing removed, so a correction is never deleted. From the press
until the undo or redo lands the frame on screen — and any frame stepped to meanwhile — takes no
edits: the canvas, the tools, the track actions and the frame's own undo are read-only, and a banner
says why (*Undoing the accept — this frame takes no edits until it is done.*), so nothing can be
written between the read-back and the delete. A frame left before the delete is sent refuses the
undo with nothing removed; once the delete is sent it completes. A refusal from the server — a
batch no longer open, a finished job — is said in words. The labels leave the frame on screen once
the delete lands, any other unsaved work kept. The check and the delete are two requests, so an edit
made through another client between them is not seen. *Redo accept* sends the same proposals through the same atomic
acceptance, which may refuse them as stale and says so. A redo's proposals leave the selection, so none stays drawn over its stored label. Each is withheld while the job does not
declare `pre_label` and while the other is in flight; the focus moves to the counterpart a press
brings in. `mod+z` and `mod+shift+z` — and the tool strip's undo and redo, which then read *Undo
accept — …* — reach it only while it is the last step taken: the first edit of a frame's document
after it (a command, or the frame's own undo or redo) hands the keys back to the frame's history and
forgets an undone acceptance, while the accepted labels arriving on the frame on screen do not count
as an edit. Actions outside the frame's documents — observing, splitting or deleting a track,
setting the frame's progress — do not count either: they leave the acceptance the last step, and an
undo after one still reads every accepted label back, so one such action that changed or removed a
label refuses it. While an undo or redo is out both keys stay with it and do nothing more, the tool
strip says so, and *Accept selected* waits. Each step belongs to the job and sequence its run was
made on: the keys, the tool strip and the buttons offer it only on a frame of that sequence, and
never quote another sequence's frames. The keys answer in the editor's notices, which a step to
another frame clears as it clears every editor notice; the buttons answer in the review, *Redo
accept* showing its key as *Undo accept* does.

**An observed object's row carries a track badge** (`Route`), after the model mark — a scan's
cuboid row too, before its delete: its name and
position on hover (`On track car 7 at frame 3 · source 12`), and a press opens the tracks on that track. The badge is keyed
by the annotation the kernel stored, so **a pasted copy is on no track** — paste mints a fresh id,
which no observation names — and copy and paste are otherwise untouched by tracking. **The
reassignment menu offers an observed object only its track's class**: from the row and from the
canvas it lists every other class disabled with the track named (`on track car 7`), and their
hotkeys do nothing. The tracks read of each source the frame sits in are the word on themselves,
so an object a Remove from track here has just freed is free at once, whichever source's track it
was. The frame's own declaration — `observed` on the batch asset, naming every annotation a track
observes from **any** source — covers what they cannot: any track while its source's read is
pending or has failed (named `on a track of “car”`, as the page cannot name it).
**Undo and redo keep the lock too**: a step that would move a locked object from the class it holds
to any but its track's is refused, and the control reads disabled with the reason (`Undo would move
an object off its track's class`). The history is one line, so a refused step also holds back every
step behind it until the object's track changes. The kernel still refuses such a change at save
(`TRACK_CLASS_MISMATCH`), as prose in the save notice, for a declaration that has gone stale.
Changing a whole track's class is a track operation. Deleting an observed object deletes its
observation, and the region rereads.

The split between the regions is a **hairline, not a handle** — a draggable splitter would
add per-user state to a surface whose whole value is being the same on every frame. The two
regions' selected treatments are deliberately different — a class row is a left accent rule
plus a tint, an object row is a full border — because they are selections of different
kinds of thing and a person reads both at once. **The object number is draw order and
filtering does not renumber it** — it is the object's identity on the canvas, and a panel
that renumbered as somebody typed would disagree with the picture about which shape is "3".

The row's **class name** is the reassignment control — the name and a small chevron, never an
icon beside it, because what the menu changes is what the name says. Pressing it opens the
menu without selecting the row. The menu lists every class the schema declares, with
the ones whose geometry does not match this annotation disabled and **carrying the reason**
(`needs a polygon`), and, for an object a track observes, every class but the track's
(`on track car 7`). Listed-and-refused rather than filtered out: a short list with no
explanation reads as a schema missing its classes, and the rule — the kernel judges
geometry per class — is invisible exactly when somebody is hunting for the class that is
not there. Applied on selection, not behind an Apply, so there is no per-keystroke state to
keep out of the undo history. Each item that *can* be picked shows its class hotkey, and
pressing that digit while the menu is open reassigns; a disabled item spends the same slot
on the reason instead, because a key chip on a row that refuses the key is a lie.

A reassignment also reconciles the object's attributes, at both anchors, in the same undo
step (`reassignedAnnotation` in the annotator core, next to the seeding a drawn object gets):
a value for an attribute the new class also declares is kept when it still fits — its kind,
and for a select one of the new options — every other declared attribute takes the new
class's default, and keys the new class does not declare are dropped, because the kernel
refuses them on save (`UnknownAttribute`).

**The object bar: the selected shape's actions, on the shape.** With exactly one shape
selected a small toolbar (`role="toolbar"`, `CanvasObjectBar`) rides above it, centred and clear
of the chip floating over its corner (34px above the shape: the leader, the chip and 6px of
air; higher when its chip had to climb) — and clear of **every other drawn chip and leader**
(`placeObjectBar`, from the tag layer's own placement): where a chip is in the way above, it
goes under the shape, then to its right, then to its left, and only with nowhere free does it
take the spot covering the fewest names. It is kept inside the stage on every side and never
goes up into the row a detection's queue bar holds. Icon buttons only, 28px in a 32px bar,
each named and with a tooltip naming its key: **Class** (the class swatch and a chevron, opening
the class picker's rows again — `reassignChoices`, so the class list, the disabled-with-reason
rendering, the hotkeys and the apply are one spelling across the three anchors), **Attributes**
(the same form the row's edit button opens, beside the panel; absent for a class that declares
none), then **Hide/Show** (the row's eye) and **Delete** (`Delete`, the row's ✕). Each lands
through the path its other door takes. On a read-only frame Class and Delete are **absent**,
not disabled, and a lock says so; Attributes (read-only there) and Hide stay. The bar is absent
when nothing or more than one thing is selected, for a classification tag (drawn nowhere),
and while a gesture is in flight. It pops in once per selected shape (140ms, 0.97 → 1 and a
fade from the side it hangs on; a fade only under reduced motion) and never replays on a pan,
a zoom or a move; a press scales its button to 0.96. None of its buttons takes the focus on
press, so the canvas keeps the keyboard. It carries the stage chrome's elevation (`vs-float`)
— the only shadow over the picture; nothing drawn on it has one.

**A right-click on a shape** selects it and opens its menu at the pointer
([`DESIGN.md`](../../../DESIGN.md#context-menus)): **Class ▸** (the class picker's rows again,
digits included), **Copy** (`⌘C`, the annotator's clipboard), **Hide** (the panel row's eye) and
**Delete**. Nothing on it is new — each entry lands through the path its other door uses, so
undo takes it back. On a read-only frame Class and Delete are absent and Copy and Hide stay,
since neither writes. There is no Show: a hidden shape is out of the hit test, so it cannot be
right-clicked, and the panel's eye brings it back. A right-click on the empty picture opens
nothing; the browser's menu stays suppressed there, because a secondary press is a pan
([`annotations.md`](../annotations.md)). The menu closes back onto the stage, so the keys keep
working.

### Reviewing model proposals

**Model proposals** sits above the classes. **Propose…** opens it; connections are fetched only
then. The model select lists the usable models that answer when asked with the pinned schema (a
text, class-list or unprompted question, producing a shape some pinned class holds). A model that
would answer but cannot run now (not set up, weights missing, a runtime refusal) is listed
disabled with its reason; a model that never answers without a click, such as the point
suggester, is not listed. **No silent fallback**: a refused ask is shown as prose and nothing
else is tried. A **Task** select appears when the model answers more than one task the schema
holds; **Outline each find with** names an optional box-prompted polygon segmenter when the model
detects boxes from words (a composite pipeline); **Find each person's joints with** names an
optional pose model (`pose` from `box_suggest`, such as RTMPose) when the schema holds keypoints and
the model finds boxes from a schema, and the ask then sends the detector beside the pose model and
asks each keypoints class for keypoints. The two second steps exclude each other, a model is never
paired with itself, and only set-up models are listed; a detector appears for a keypoints-only
schema only while such a pose model is set up, and with a pose model but no detector the panel
says one is needed. The pair runs on the server. **Minimum confidence** (0 to 1) is empty for the
model's default. Each class is asked only for the shapes it holds and the model writes.

**Propose on this asset** writes nothing. The answer opens with its provenance: a badge
(*Automatic*, *Composite pipeline* or *Interactive prompt*), the model, its exact revision, the
runtime and the task, and for a pipeline each stage in run order with the last marked as the
author. A pose answer also names each keypoints class it left out because the class names other
joints than the pose model's; a schema with none that matches is refused, and the refusal lists
the model's joints. Below it, chips filter by class and by task, a slider sets a minimum confidence, and
**All / None / Invert** select (All and Invert never select a proposal already labeled); rows are sorted by confidence and each carries a checkbox, the
shape's icon (whole-image tags show as chips), class, task, confidence and a reject (✕). A line
counts *shown · selected · rejected*. A proposal that
[restates a label already on the frame](../batches.md#proposing-before-writing) reads *Already
labeled*, and the panel says how many do. **Propose on this asset** saves local edits first, so
the comparison is with what is on screen; a refused save is shown and the model is not asked.

Candidates are drawn on the picture as dashed, non-writing shapes: boxes, rotated boxes,
polygons, masks (their traced boundary), polylines and keypoints joined by the class skeleton. A
selected candidate has a solid edge and a stronger fill, the focused one a white halo, and a low
confidence recedes like a suggestion. Under the select tool, a click on a candidate toggles its
selection; every other tool keeps its own presses.

- **Accept selected (n)** and **Accept all shown (n)** (every candidate the filters leave
  visible, except those already labeled, which only a selection by hand accepts) save local edits first, then send the kept proposals unchanged, with their origin, for
  acceptance as reviewed, all or none. The stored labels join the frame as **one undo step**
  (masks and poses each in their own history), and keep the model, revision and stages that made
  them.
- **Accept and edit** accepts the selection, ends the review and leaves the accepted shapes
  selected for the usual tools: brush, pose editor, lane tools and the box, rotated box and
  polygon precision edits.
- **Discard** drops everything shown. Rejected and discarded proposals are never sent and never
  persist.

**Undone deletes keep their record.** A model label this page accepted - a suggestion, a
detection, a reviewed proposal or a detect-and-outline pipeline - remembers the connection that
answered and, for a pipeline, every stage as the proposal's origin named them. When an undo or
redo brings such a label back after its delete was saved, the save creates it again with that
claim in `suggested_by`, and the server records the same model, revision, driver and stages, or
refuses the save if a stage's connection is gone or now runs another model
([annotations.md](../annotations.md#provenance-is-the-models-own-rule-not-the-services)). A model
label loaded from the server has a record but no connection id - the record is a value, never a
reference - so after a reload this page cannot claim it: brought back by an undo, it is saved
without a record, and the page says so in a warning rather than dropping it quietly. Suggest or
propose it again to record it.

A candidate cannot be edited before it is accepted: accept it, then correct it, and Undo takes
the acceptance back. On a frame that was pre-labeled, undoing it to the labels it had, once saved,
also [returns the frame to review](../annotations.md#undoing-an-acceptance-returns-the-frame-to-review),
and Redo settles it again. A refused acceptance (the proposal went stale or no longer matches, the
batch is not in annotation, the job is finished, the frame is not writable, a stale write) keeps
the candidates, says why in the product's own words and offers **Propose again**. A label a person
already reviewed is still protected by the server. Changing the job, frame, pinned version,
model, task, segmenter or pose model clears what is shown and cancels the request in flight; an answer that
arrives late is dropped, and leaving the frame with candidates pending writes nothing.

| Where | Key | Does |
| --- | --- | --- |
| Canvas | `J` / `K` | Focus the next / previous candidate |
| Canvas | `X` | Reject the focused candidate |
| Canvas | `A` / `Shift+A` | Accept selected / accept all shown |
| Proposal list | `J` `K` or arrows | Move the focus |
| Proposal list | `Space` | Toggle the focused candidate |
| Proposal list | `X`, `A`, `Shift+A` | Reject, accept selected, accept all shown |
| Proposal list | `Escape` | Discard |

While candidates are shown, `Space` on the canvas stays the hand and `Escape` the canvas cancel.
The shortcut sheet lists the canvas chords and an *In the proposal list* section. Point
suggestion and its **Detect** buttons are separate and unchanged, as is the classification review
queue below. Candidate review works for any contract-valid proposal of these kinds. The editor
is desktop-first; the section works at tablet widths, with controls growing to touch size on
coarse pointers.

## The pinned version, and adding a class

**The pinned version is in the frame's information card.** Its footer, `v{n} pinned`, names the
version *this batch is judged against* — not the project's active one, since the pin is movable —
and says when the project has moved on (`· v{m} is active`). Nothing about the active version
is read until the card is opened: the editor is judged against the pin, and a page that read
the active version on arrival would be one refactor from offering classes the API then
refuses. A hand-built disclosure rather than a popover, because the annotator reads the
keyboard off its own root and focus has to come back to the canvas. The one forwarding
exception is the Vertices toolbar: a person marking vertices from the keyboard is working
the document from there, so its toggles answer the undo and redo chords themselves, with the
same bindings and the same read-only refusal. Nothing else in the panel does — a chord in
the filter field stays the field's.

**Add-a-class dialog: one sitting is one published schema version.** `Create and add
another` (⌘↵) banks the class and clears the form; the primary publishes everything banked
plus whatever is still in the form. The banked classes show as chips that can be taken back
out, the auto-written description names them all, and the primary says how many it will
publish (`Add 3 classes`). Opened from the class list's create row it starts on the name
that was typed; opened from a `+` it starts empty, because that press means "I want a
class", not a particular one. **A name the published version already declares is an offer,
not an error**: the dialog says what that class accepts today and what publishing would
add, and the primary reads `Add polygon to "sign"`; it carries the existing class's colour
and attributes, so a form opened to make a new class cannot quietly overwrite what the old
one declared. A name typed twice in one sitting stays a refusal, because both are being
written now and merging them would be guessing. When it lands, the **last** class written
becomes the drawing class and a toast says so — a session publishes one version and arms
one class, neither of which anybody watched happen. Cancelling with classes banked
**asks**, on Escape and the overlay too: everything a session holds lives in the browser,
so closing loses exactly what was typed and nothing else. The save-then-publish-then-repin
order, the `canRepin` preflight that says *before* the press when a completed batch will
keep its version, and the refusal that names the Classes section are all described in
[`docs/content/ui.md`](../ui.md).

**Version history grouping.** The History sheet of the project's Classes section lists every
version, newest first, and the annotator publishes versions too, so consecutive versions whose
`provenance` is `annotation` are drawn on a lane of their own that branches off the main one and
rejoins it — one detour per sitting, in its own colour — while `curated` versions (and those from
before the field existed) stay on the main lane. A run of one is not a run. Every version keeps
its own line, so nothing is hidden behind a disclosure; a version opened from a run names the
sitting it came from.

## The tool strip

The rail — a fixed 48px column on `card` beside the stage, under the back arrow. **Four runs,
told apart by space, with a hairline only between runs**:

1. **Moving about** — Select (`V`) and the hand (`H`).
2. **Drawing** — the schema's shapes, then Suggest (`S`), then *Draw over* while a shape or
   Suggest is armed (below), then the shapes this build cannot draw yet, dimmed. Spaced apart
   within the run, never interleaved.
3. **The whole frame** — Frame tags (`T`) and Tracks, each opening beside the rail: the tags in a popover, the tracks in a column.
4. **Looking**, at the foot — hide/show all objects, then the shortcut sheet (`?`).

Buttons are 36px inside a 40px hit area with an 18px glyph. **The tool in hand is lit twice**: a
surface step (`muted` with a hairline ring) — never a fill, because a filled control on the page
is a decision and drawing is not one — and a 3px ink bar on the rail's leading edge, so which tool
is on is a shape and not only a tint. The bar marks what the next press on the picture does, so
exactly one button carries it: a popover's button and the eye light with the surface step alone,
and while Suggest is armed the bar is Suggest's and the shape it asks for keeps the tint. Hover is instant; a press scales to
0.96 in 100ms, none under reduced motion. The showcase still floats the same strip over its canvas
(`layout="floating"`).

Tooltips open to the right — never over the picture — after 400ms for the first one, then at
once while the pointer reads down the rail. Each names the control and its key: `V` for Select and,
for a shape, the digit of the class that reaches it, since the tool is derived from the class and
the letters `B` and `P` are not bound; a shape's tooltip adds the class a press draws with
(*Draws person*). A disabled control's tooltip is its reason instead of its name.

**The glyphs are the shapes the canvas hands you** (`GeometryIcon`): a box with its corner grips,
the same box turned for a rotated box, a closed path and an open path with their vertices, a
figure's skeleton for keypoints, a painted region for a mask; Tracks is one box with its earlier
frames stacked behind it, and the shortcut sheet is a keyboard. They are drawn on lucide's 24-unit
grid at one 1.5px line at every size, and every surface that names a shape by an icon — the rail,
the tool bar, the suggest bar's shape choice, the model picker and a scan's rail and tool bar — draws
it from there.

The rail lists the project's whole set of tools whatever class is held: arming a box never hides
the polygon another class draws, and pressing a shape the held class cannot produce arms the first
class that can. A `mask` class gets the **brush** (below), reached by its digit like any shape. A
`keypoints` class gets the **Keypoints tool** (below), reached by its digit like any shape. A
visible keypoint is
a filled dot in the class colour, an occluded one a hollow dot whose outline is six even dashes,
and an unlabeled one is not drawn; the class's skeleton edges join drawn points at full opacity,
dashed where an end is occluded, and no edge reaches an unlabeled point. A visible dot is ringed
in white, so it reads on a dark or a busy picture with no dark edge anywhere. The selected
person's edges are heavier, and the selected joint wears a wider ring and its name. Poses are
listed in the panel and hidden there or by the rail like any object. Switching to a class that forbids the active tool never
strands it — the derived tool resolves to the class's first allowed shape — and choosing
*which* class among several that draw the same shape is the class list's.
**The rail picks how to draw; it does not add classes** — a class is added from the panel's
class region (its `+`, or the create row a filter with no match offers).

**Beside Select, the hand** (`H`) — the one button the schema does not gate, because it
answers a question about the *device* rather than the project: a trackpad, a tablet and a
pen have no second button to offer for panning. Cursor `grab`, `grabbing` while a drag is
under way. **The hand and the derived tool are one lit button, not two**: while the hand is
on, no tool row reads as active, because the canvas answers a primary press with a pan — and
pressing any tool, or reaching for a class, puts the hand down. **Suggest is not in that
group**: it is a mode over the class it borrows, so it is legitimately lit beside a tool and
keeps its own state. While the hand is on there is no crosshair and no highlighted grip,
because both would be offers the canvas cannot keep.

**A click on an annotation selects it, whatever is armed.** With a shape tool or Suggest in
hand, a press that starts on a visible annotation and ends without becoming a drag selects that
annotation (Ctrl/⌘ toggles it into the selection), puts the class down and disarms Suggest:
the rail lights Select and stays there — editing the shape and letting it go do not bring the
class back. Nothing is drawn, no model is asked, and switching mode adds no undo step. A drag
is still drawing: with the box or rotated-box tool a drag that starts inside an annotation draws
a new shape over it and leaves the one underneath alone. A press on empty picture behaves as
before. A hidden annotation is never picked, and the topmost one under the press is.

- **Polygon and path** — the first click picks when it lands on an annotation; once the shape
  is started, every click adds a vertex wherever it lands, so a polygon can be traced across
  other shapes.
- **Suggest** — the first click picks; a click once the session has points or a proposal on
  screen refines it as before, and an Alt click is still a negative point. Picking discards the
  fresh session, and a late answer to an ask taken back with `Esc` is ignored.
- **Brush and Keypoints** — a stroke's start, or a new person's first joint, picks a box,
  polygon or path under it; a stroke in flight and a person with joints placed always continue.
  A press over a *mask* or a *pose* is not picked: masks and poses live in their own documents
  and keep their authoring-first behaviour (painting on, or starting a person over, one).

**To draw or ask over an annotation, hold Shift**, or turn on ***Draw over*** in the rail (a
layers glyph, pressed while on; its tooltip names `Shift`), the persistent spelling for a pen or
a finger with no key to hold. Either way a press does exactly what it did before this rule: it
draws or asks over whatever is under it. *Draw over* is shown only while a shape or Suggest is
armed, absent on a read-only frame, and kept across frames like the hand.

**While Suggest is armed, the tool's bar carries its options and its state**, in one row:

- **Where the click runs** — an icon that opens a short list (Backend or Browser, each
  option saying in a line what it means), shown only once a browser runtime is wired. Browser is
  disabled, with the reason in its line, when this browser can run no model. When the browser model
  the project last used is not available here, the bar says so and clicks ask nothing until one of
  the two is chosen; the server never takes over by itself. It and
  the shape's list (`BarSelect`) open on the page's own surface, light or dark, like the model
  list — a listbox opened on the chosen option, ↑/↓ and Enter to choose, Escape to close.
- **The model answering.** The model last picked in the project while it is still usable here,
  else — with nothing picked — the first ready one. A remembered model that is gone, not
  downloaded or draws nothing the held class holds is never replaced: the bar reads
  `Choose a model`, the model list opens with nothing checked (even over one usable model), and
  clicks ask nothing until one is chosen. A remembered detector or outline model reads the same
  way on its own control (`Choose a detector`, *Outline with* `Choose`). One usable model is its
  name as plain text. Two or more — counting
  the detectors *Detect all* can be pointed at — is the **model list** (`SuggestModelPicker`):
  a searchable list on the page's own surface, light or dark, grouped by what each model is
  asked (*Click to outline*, *Detect all*), each option its origin's mark, its name, the device
  it runs on and the ask as a glyph, the chosen one in each group checked — **one pick per
  ask**, so choosing a detector never changes what a click goes through. The highlighted
  option's card sits beside the list and follows ↑/↓ and the pointer alike: name, what it is
  asked for and the catalog's line about it, family, what it draws, where it runs (precision ·
  device · size where the last download knows it, or HTTP and the host), the weights and their
  revision, and where they come from. A model is an enabled option only when it is ready and one
  of its declared **offers** answers the ask (a point prompt for a click, a text prompt for Detect
  all) in a shape the held class holds - matched whole, so a checkpoint serving boxes for words and
  masks for a point is not offered a point prompt for boxes. Every other model stays in the list
  under *Not available*, disabled, each with the reason the wire gives (not set up and what to do
  about it, refused by this machine's runtime in the server's words, or what it does answer
  instead); the footer's *Manage models* goes to the Models page. Manual annotation never depends
  on any of this: the editor is the same with no model at all. A model's family is named as people
  write it (`SAM 2`, `Grounding DINO`; `familyLabel`, beside the Models page's other copy),
  never as the catalog's raw id. Typing filters, Enter chooses,
  Escape closes, and arrow keys never reach the frame shortcuts. The browser model is its name
  with Download and its size, `Downloading…`, `Loading…` or `Ready`, and Remove in a small menu
  on its name.
- **The state in a few words** — `Click the thing you want`, `Proposed shape`, `Nothing to
  suggest there`, `Suggestion refused`, `No model connection`, `“lane” cannot hold a
  suggestion`, `Already labeled · accept to add it anyway`, and for a detection `Nothing detected`
  (`· try a lower confidence` while a lower one is left)
  or `N of M chosen` (a button that opens the list of candidates). While a model is asked the bar shows only a small spinner beside the
  answering model's name, and the phrase (`Looking at that…`, `Detecting…`) stays in the live
  `status` for a screen reader; the picture carries the wait (above). An ⓘ whose card holds the
  full explanation word for word (a server refusal quoted exactly, because it carries the
  remedy) is also the button's description; the way out follows where there is one (`Set up`,
  `Put the tool away`).
- **Before images first leave through an HTTP connection**, a dialog names the connection and the
  host that receives them. *Send* sends the held ask and is remembered in this browser for that
  address; *Don't send* or Escape sends nothing. It covers clicks, *Detect all*, *Detect and
  outline*, automatic proposals, tracking and propagation.
- ***Detect all*** on Backend while nothing is pending, asking the detector picked in the model
  list. Disabled where no ready text-detection connection draws a shape the class holds, with
  the reason in a few words beside it (`No detector for this shape`) and in full as its
  description; absent in the browser. A candidate that restates a label already on the frame reads
  *Already labeled* and starts left out, as below.
- ***Detect and outline*** beside it, only where a ready pair exists: a connection offering
  (`detect`, `text_detect`, `bbox`) and a different one offering (`segment`, `box_suggest`,
  `polygon`), and the held class admits a polygon. More than one outline model adds an
  *Outline with* list, remembered per project. It asks `POST /jobs/{job_id}/assets/{asset_id}/proposals`
  with `segmenter_connection_id` and the held class alone in `classes`; each outline is a candidate shown at the detector's
  confidence, with the segmenter's score in the candidate list. Local edits are saved before the
  ask, and an outline that [restates a label already on the frame](../batches.md#proposing-before-writing)
  reads *Already labeled* and starts left out; only choosing it stores it. Accepting sends the chosen
  proposals and the returned origin to `.../proposals/accept` as `reviewed`, so the stored label
  keeps both stages. The page saves local edits first, then adopts the stored rows into the
  document as one command: one undo step, and undoing it deletes them through the ordinary save.
  Redoing it creates them again through the ordinary save, claiming the origin's connection and
  both stages in `suggested_by`, so the record keeps the pipeline; see *Undone deletes keep their
  record* under [Reviewing model proposals](#reviewing-model-proposals).
  A stale or refused acceptance renders as the bar's refusal and stores nothing.
- ***Confidence*** after them, wherever one of the two can be pressed: the lowest detector score a
  candidate may have, from 0.50 to 0.10, `0.35` until changed and remembered per project. Lower
  finds more, with more mistakes. Below 48rem of bar it comes last, after the class and the shape. *Detect and outline* applies it to the detector's score, not to
  the outline's.
- **Detail**, once the answer declares it: a chip, `Detail · N pts`, opening a card — see
  *Detail* in [`ui.md`](../ui.md).
- **The class**, then **the shape** — a Box / Polygon list after it, for a class that admits
  both. Below 48rem of bar both come before the detection controls, so the class stays in sight.

While something is pending with nothing on the canvas to decide about (still asking, found
nothing, refused), *Clear* `Esc` sits at the bar's far end (below 48rem it keeps only its
`X`).

**A result that restates a label already on the frame says so.** The server decides it, by
[one rule](../batches.md#proposing-before-writing); the editor compares nothing. A detected
candidate starts left out. A clicked shape is marked too but stays chosen, and `↵` adds it: a
person pointed at that object. Before a click, *Detect all* or *Detect and outline* reaches the
server, unsaved edits are saved so the comparison sees them; with none, no save is sent. A refused
save shows as the bar's refusal and the model is not asked. Escape, another click, a class change
or leaving the frame drops an ask still waiting on its save.

The mark is about one shape, one class and the labels at the time of the ask, so it goes when any
of them moves: a Detail step that changes the shape, or an edit, deletion or new label of that
class. Undoing that edit brings it back; a Detail step needs a new click. What was left out stays
left out. Changing the class discards the proposal with its mark. **A model running in the browser
never reaches the server, so its suggestions are never marked**: check for an existing label
before accepting one.

**The decisions about a proposal ride the proposal** (`CanvasSuggestionBars`), and are not
repeated in the bar. They map onto what the session can do and nothing more — choose or let
go one candidate, accept the chosen set (one command, one undo step), discard the session:

| bar | holds |
| --- | --- |
| **Review bar**, on a lone proposal | its confidence, *Already labeled* where it is, then Accept (`↵`) and Discard (`Esc`) |
| **Review bar**, on the candidate in focus of several | its confidence, *Already labeled* where it is, Include / Leave out (a detection's candidates only), and Next |
| **Queue bar**, at the stage's top while several wait | ✦ and `chosen/total` (the sentence `N of M candidates chosen` is its name and tooltip), Accept the chosen (`↵`), Discard all (`Esc`) |

Icon buttons only, as on the object bar; the confidence — whole percent, coloured by tier
(80% and over `success`, 50% and over `warning`, below `destructive`) — and *Already labeled*
are the only text, and both are states. Which candidate is in focus is the page's view, not part of the session: it
starts on the first, Next moves it, and a click on a candidate lets it go or takes it back
and moves the focus there; accepting writes the chosen set whichever one is in focus. The
review bar has no entrance animation (it moves with every `↵` and every click). While a
refine is out the held proposal and its bars stay, and Accept refuses its press with
*Waiting for the model…*, as `↵` writes nothing then; with none chosen it says *Nothing chosen
to accept*, or that every proposal matches a label already on the frame. The keyboard is unchanged: `↵` accepts and `Esc` discards from anywhere on the
canvas, and Next has no chord.
Where the click runs, the model and the shape are drawn only while nothing is pending. The
bar is a size container: below 48rem of bar its words drop and its icons stay (each control
keeps its name), and what still does not fit scrolls inside the row with no scrollbar,
fading at the edge that hides more — it
never wraps and never widens the page. None of its buttons takes the focus on press, so the
canvas keeps the keyboard; a panel it opens (where it runs, the model list, the shape,
Detail) gives the canvas the keyboard back when it closes after a pointer opened it, and
returns focus to its trigger when the keyboard did.

**While the brush is in hand, the tool's bar carries the brush** (`MaskOptions`), in one row:
Paint and Erase (`E` toggles them), the size as a slider and a number in image pixels (`[` and
`]` step it, unless a suggestion is open and owns the brackets), which mask the next stroke paints
(*A stroke starts a new mask* or *Painting mask N*), *New mask* (`N`), and a settings button for
the overlay's opacity and *One mask per pixel*. Below 48rem of bar the words, the slider and the
bracket hint drop; the number stays. A class that takes no mask, or a frame that is not an image,
replaces the controls with the reason; so does a class with a required attribute that has no
default, while the next stroke would start a new mask, because the brush cannot set attributes and
the kernel would refuse the new mask. Its stored masks can still be selected and painted, and
erased. The cursor is a circle the brush's size.

A stroke paints the selected mask when its class is the class in hand; otherwise an add stroke
starts a new mask, and an erase stroke clears the topmost visible mask under the press (a mask hidden with its eye is never painted or erased). Masks may overlap
by default; with *One mask per pixel* on, painting a pixel takes it from every other mask in the
same undo step. That setting is per browser and is the only thing that decides ownership: the
project's annotation task does not. Masks draw under the vector shapes in their class colour,
the selected one brighter. With Select, a click picks the topmost mask under it once no shape
answers there.

A stroke that cannot land (a stored mask whose size is not the image's, a mask whose counts do not
decode, a mask the kernel's length limit would refuse) changes nothing and says why in a notice at
the stage's top right. Such a mask is shown with a lock and kept exactly as stored. Erasing every
pixel keeps an empty mask; only *Delete mask* (or `Delete` while it is selected) removes it.

**Masks have their own undo history.** While the brush is in hand or a mask is selected, `Mod+Z`,
`Mod+Shift+Z` and `Delete` act on masks, and the bar's undo and redo do too. A stroke is one step,
and a stroke that starts a mask undoes the mask with it. A save, by `Mod+S` or the autosave, sends
the frame's masks with its shapes, and the autosave waits for a stroke to finish. Switching tool,
a pan, or the window losing focus mid-stroke lands what was painted; switching frame mid-stroke
discards the stroke, as `Escape` or a second finger does.

**The panel lists the frame's masks** (`MaskSection`), below the annotations, in draw order: class,
area and an eye each. Selecting one opens its class, state and who made it, with a button
for how a model made it. Masks a model or an import made carry a tick box: untick the ones to throw away
and press *Keep N, discard M*. That deletes the unticked ones as one undo step and keeps the rest
exactly as they were, provenance included; nothing is written until the frame saves. A model's mask
the brush corrects stays the model's.

**While the Keypoints tool is in hand, the tool's bar carries it** (`PoseOptions`): which joint the
next press places (*Person 2 · next · left knee · 14/17*, or *A press starts a new person*), *Skip*
(`U`), *Finish* (`Enter`) and *New person* (`N`). A press places the joint in hand and moves on to
the next unlabeled one, in the order the class's schema names them; a skipped joint stays
unlabeled. A class with no named keypoints, a frame that is not an image, or a class with a
required attribute that has no default (a new person only) replaces the controls with the reason
and places nothing. With the tool in hand or a person selected, a joint is picked by pressing it
and dragged; `.` and `,` select the next and previous joint, `O` switches it between visible and
occluded, `U` marks it unlabeled, and the arrows nudge it one pixel, ten with `Shift`. `Delete`
removes the selected person, `Escape` stops placing or lets go of the person, and a joint that
cannot land says why in a notice at the stage's top right.

**Poses have their own undo history.** While the tool is in hand or a person is selected, `Mod+Z`,
`Mod+Shift+Z` and `Delete` act on poses, and the bar's undo and redo do too. Each placement,
drag, nudge and visibility change is one step. A save, by `Mod+S` or the autosave, sends the
frame's poses with its shapes, slot for slot.

**The panel lists the frame's poses** (`PoseSection`), below the annotations: one row per person,
with the class, the joints placed (*14/17 joints*) and an eye. Selecting one opens its joints by
name, each with a *Place* control that makes the next press place that joint and a Visible,
Occluded or Unlabeled choice, and who made it, with the model's confidence for the whole person
read-only; confidence and a joint's visibility are different facts and never share a control.
People a model or an import made carry a tick box: untick the ones to throw away and press *Keep
N, discard M*, one undo step; the kept ones stay as they were, provenance included, and a model's
person the editor corrects stays the model's. A person whose point count is not the class's
skeleton is shown with a lock and kept exactly as stored, because which point is which joint is
unknown. Left and right are the schema's names; the editor never swaps or mirrors them.

**At the rail's foot, the two controls about looking rather than drawing**: hide/show all
objects (`Eye` / `EyeOff`, pressed while everything is hidden), which writes the same hidden
set as the panel's per-row eyes — all hidden ↔ none hidden, keypoints included — and is
disabled with its reason on a frame with no objects; then the shortcut sheet (a keyboard
glyph, `?`). Hide/show all has no key.

**Undo and redo** are at the tool bar's far end, after the frame-wide moves — see *The
layout*.

The geometries with no tool behind them, `aria-disabled` rather than `disabled`, and the
suggest tool's whole flow are in [`docs/content/ui.md`](../ui.md).

## The frames panel

The frame dock's grid button (`⊞`, or `g`) raises the job's frames from the button itself, over
the picture (0.96 → 1 in 200ms on the strong ease-out; a fade alone under reduced motion), and
it leaves at once. Each frame is its picture with the image outline, and under it — not on it —
its number and its state as a **soft dot and the word** (*A frame's progress is a soft dot* in
[DESIGN.md](../../../DESIGN.md)). The frame on screen is a soft ring and a tinted tile, and takes
the focus on open, which is also what scrolls a long job to it; the arrow keys move between
tiles and never reach the frame keys. Above the grid, the job's settled count and a muted
segmented filter — `All / To do / Model-labeled / In review / Done`, counted over *this job's*
frames; the chosen segment is a raised surface and a heavier weight, never an inverted fill.
**One press opens a frame** — no select-then-open — through the same save-first path `‹` and
`›` use, so a refused save keeps the work and the frame. Escape or a press outside returns to
exactly the frame, zoom, pan and armed class that were there. Its head carries **Review job**,
which closes the panel and opens the job's review. **No batch actions of any kind**: no
approve, no promote, no selection, no bulk bar. It is a switcher; the batch's panel on the
Overview is the home of batch operations. It is mounted only while open, so stepping through a
job never fetches its thumbnails.

### Reviewing model labels

The panel is also the classification review queue. Beside the segments it filters by
**class**, by **where the labels came from** (model-written, person or imported, mixed, none, or
*bulk-confirmed — not individually reviewed*, with its count) and by **model score** — below a
threshold (0.50 by default, in steps of 0.05) or *unscored*. A score is a raw similarity, not a
calibrated probability, and the panel says so. A frame holding any model label with no score is
*unscored* (`unscored_model_count`), however high its other labels scored, so a frame can be both
low and unscored; a missing score is never read as low or high. The head counts what
needs review, what scores low, what is unscored, what was bulk-confirmed and how many frames are
shown; each narrowing is a chip that clears on its own. A tile that still wants a look says why
under its state — *Model-labeled, not yet reviewed*, *Score 0.31 below 0.50*, *No score* (or
*Some model labels have no score*), *Bulk-confirmed — not individually reviewed*, *Model predicted
nothing — not reviewed*.

**Next to review** (`u`) and **Next low score** (`l`) open the next such frame in job order,
wrapping at the end, within the active filters and through the same save-first path; with none
left the stage says so and nothing moves or saves. A frame is waiting on a person while its
progress is not settled; a frame where a finished pre-label run left nothing stays unsettled — an
empty prediction is not a review. Bulk confirmation settles frames for the job, so `u` never
reaches them — it is unsettled-only. They stay visible as bulk-confirmed, still count for a low
score, and are reached by the bulk-confirmed filter and **Next bulk-confirmed**, a button with no
key that appears while there are any. `u` and `l` answer on a scan too, and with a pose selected
`u` is the joint skip only while there is a joint to skip; otherwise it steps the queue.

The filters, the threshold, the label policy and the accept marks below belong to the job's
session: they survive moving between frames and are forgotten on leaving the job. Nothing is
persisted.

**Per-tag review.** The frame's tags popover lists every tag with where it came from and, for a
model's tag, its raw score and **Accept** / **Reject**. Reject deletes that model annotation and
nothing else — undoable and autosaved — so a person's tag, of the same class or another, stays.
Accept is a mark
the session keeps: it changes no provenance and moves no progress; once every model tag is
decided, the frame's wire-declared *Confirm labels* is the next step, never pressed for you. The
pre-label policy is not stored with the labels, so the review has its own **Labels per image**
control, and it always starts at *Several* (multi-label): the run's choice cannot be recovered.
Under *One*, Accept and turning a tag on are withheld while another person's or accepted tag is on
the frame, and *Confirm labels* is refused while the frame holds more than one tag, naming them —
*Single-label: this frame has 2 tags (cat, indoor) — reject all but one before confirming* — with
no request sent. Nothing is removed for you. The rule holds for every way a tag goes on: the
popover's chips and a class's digit alike. The sentence appears when a withheld press is tried,
not on a frame that already complies; a withheld chip carries the reason as its tooltip. Turning
a tag off is never refused. This policy is the review's, chosen while reviewing — it is not the pre-label run's
`label_policy`, which is a run argument and is not recorded.

## Zoom, pan, and the device model

**Zoom** is the frame dock's end — `− / readout / + / fit / fullscreen`, with `-` and `=` (or
`+`) for the steps and `mod+0` to fit. Zoom changes how the work is looked at, not the work,
which is why it is not on the bar but on the picture with the stepper. Fullscreen is requested
on the **stage** element rather than the document, so the picture and the dock go with it,
and it is **absent rather than disabled** where the browser has no Fullscreen API — there
is no state a person could change to get it. **5%–800%**: an 8K frame does not fit a laptop
pane above about 18%, so a higher floor makes "zoom out until you can see the whole thing"
unreachable; the ceiling is where one asset pixel is an eight-pixel block and the picture
has nothing further to show — above 4x the image renders `image-rendering: pixelated`, so
depth shows real pixel blocks rather than interpolated blur. Both bounds are **disabled
with the reason** — `aria-disabled` and a tooltip naming the limit, never a press that
silently does nothing.

**Navigating the picture is one model across every device.** Pan: a two-finger trackpad
scroll, a middle- or right-button drag, `Space` held with any drag, or the hand tool. Zoom:
a mouse wheel, a trackpad pinch, `Ctrl`/`Cmd` with a scroll, the widget's `−`/`+`, and
`mod+0` to fit. On a touchscreen one finger draws — or pans while the hand is on — and two
fingers pinch and drag together. **A bare wheel event is answered by device**: a two-finger
scroll pans, a wheel notch zooms.

**Where one event cannot name the device, assume the mouse and make the trackpad prove
itself.** A high-resolution wheel reports a fraction of a detent, which is the shape a
trackpad reports on the same axis in the same units, so no arithmetic on a single event
separates them. The evidence that does is **travel on both axes at once**, which drifting
fingers produce constantly and no wheel can produce at all — reading the horizontal axis
*alone* would condemn a mouse for a nudge of its own thumb wheel. The burden of proof sits
this way round because the mistakes are different sizes: a wrongly-assumed mouse costs a
trackpad one gesture before it corrects itself, while a wrongly-assumed trackpad costs a
mouse its zoom **permanently**, since a wheel emits nothing that could overturn the guess.
The sighting is persisted per browser, so a trackpad pays that gesture once. **There is no
setting for this** — an inference that is right without being asked does not need a
control. The shortcut sheet's Navigate section is the one place this is written for a user,
hand-written rather than derived, because a gesture has no chord to be read off.

## The read-only mode

The workspace opens as a **viewer** whenever the wire withholds `annotate` on the frame — an
`approved` batch nobody has started, a completed batch, a finished job, or a settled frame
inside an open one. Opening never starts the batch: while it declares `start`, the banner
carries `Start annotating`, and pressing it is what turns the page into the editor, in place. The mode is the
frame's own declaration (`allowed_actions`), never this page's arithmetic.

**It is also a transition, not only an entry state.** Pressing `Finish job` turns the
workspace into a viewer **in place** — same window, no navigation, no reload — across every
frame of the job: the mutation invalidates the frames' declarations and the page
re-derives. The press says so out loud with a toast, because everything else it does is a
subtraction, and a screen with less on it is not an explanation.

What a viewer is:

- **One explanation surface.** The banner over the stage says `Viewing only.` with the
  cause, and — when the wire declares `create_correction` — the route onward:
  `Correct this batch`. It renders on every frame of a closed batch or a finished job,
  including excluded ones, where the excluded notice would otherwise promise an Include again the
  wire withholds. Three causes, three sentences, ranked: a closed batch carries the
  correction route; a finished job names itself and offers nothing, because the job model
  has no way back and the batch is still open; a settled frame in an open batch points at
  the review's tile, where it can be returned.
- **No classes region.** The panel is the Annotations region alone, at full height — the
  region, its filter, its quick-create and its hotkey badges are absent, not disabled, and
  `C` and the digits do nothing. *What may I draw* is not a question a viewer can ask.
- **Selection highlights; it does not advertise.** A selected shape renders the selected
  treatment — stroke 2.5 on its white under-stroke — with no grips and no vertex dots, and the cursor is the
  default arrow everywhere: no resize keywords, because no such gesture exists. A polyline
  is the exception for dots: its vertices carry recorded visibility, so a selected lane
  draws them, the hollow occluded marker included, as something to read rather than drag.
- **The rail renders, carrying navigation and nothing else.** The hand is not a
  drawing tool — it is what a person reaches for when the picture is in the wrong place —
  and navigating a batch nobody may edit is most of what a viewer does, so the rail keeps
  the hand, hide/show all objects, the frame's tags (to read them) and the shortcut sheet and
  loses every other button. The tool bar withholds undo and redo on a settled frame and drops
  them once the job is closed.
- **Selection is one state, reflected everywhere.** A press on a shape selects it, and the
  objects panel's row highlights and scrolls into view. DOM focus stays with the canvas,
  which reads its chords off its own root.
- **Once the job is closed, the frame's own verbs go with it — and the job's does not.**
  Undo and redo, *Confirm labels* and the excluded notice's *Include again* stop rendering on
  every frame of a completed batch or a finished job. **The gate is the job, never the frame**:
  a merely *settled* frame inside a working job keeps undo and redo, greyed, while a closed job
  withholds every move on every frame alike, so walking it changes nothing in the bar. The
  review stays reachable: `complete` is the *job's* declaration, and once finished its button
  reads `Finished`, the standing statement that the work is over.
- **Navigation stays whole.** `‹`, `›`, the arrows, the frame gallery and a track's steps all
  work, and no save-first guard engages — there is nothing to save, and nothing ever autosaves.
  The tracks stay, with every write withheld as `Viewing only`.
- **Reads stay live.** Zoom, pan, fullscreen, visibility toggles, the object filter, and
  copy — the road a box takes into a correction batch — all work; paste and every other
  write is refused at the engine (`readOnly` on the canvas, `READ_ONLY_KINDS` for the
  keyboard).

## Editing cuboids and polylines on a scan

A scan's cuboids and polylines are edited with the rail's tools, so orbiting never competes with
drawing. **Orbit** (`h`) is the view mode a scan opens in: a left drag orbits, a right or shift drag pans.
**Select** (`v`), **Cuboid** and **3D polyline** edit: a left drag edits, a right drag orbits, and a
middle drag - or shift + right drag, for a trackpad - pans; the wheel still zooms. A drawing tool is
armed by its rail button or by its class: the Classes list, or the digit row — digit N arms the
Nth class the scan can draw (those that declare `cuboid_3d` or `polyline_3d`), with or without
shift, as on a picture.

- **Draw.** With the cuboid tool and a class picked, drag one edge of the footprint on the
  ground (the scan's low robust height along the declared up): the drag is the box's length,
  and its direction is the box's heading, so a new box starts at the yaw of the drag, read in
  the declared frame's forward and left axes like every other yaw. A drag shorter than the
  smallest extent (5 cm) has no direction and draws nothing. Then move the pointer to either
  side of that edge to set the width, across the heading, and click or press Enter; then move
  the pointer to raise the height, and click or press Enter to finish. While the width or the
  height is being set the tool bar's hint says so, and how to go on, and when the footprint drag
  ends with focus outside the view, focus moves to it, so Enter goes on from the keyboard. The
  class pick lists only classes that declare `cuboid_3d`; with none, the tool is disabled with
  that reason. A front or side view looks along the ground, where no footprint can be drawn:
  there a drawing tool's press does nothing and the hint says to switch the view.
- **Draw a polyline.** With the polyline tool and a class picked, click along the line; each
  click places a vertex under the pointer, and the last segment follows the pointer. A vertex
  takes the height of the scan point under the pointer: the point nearest the pointer on
  screen within 10 px, and among points about as near (within 3 px of the nearest), the one
  nearest the eye, so the vertex lands on the surface in view rather than one hidden behind
  it; in the top-down view that is the topmost point. Only the height is taken: the vertex
  stays exactly under the pointer and never jumps sideways to the point. Where no point is
  within 10 px, the vertex falls back to the ground plane, at the same height a cuboid's
  footprint uses. A cuboid's footprint never snaps. Enter or a double-click finishes the line, and Escape
  cancels it. A line needs at least two vertices that are not all in one place; finishing one
  that has fewer is refused and the drawing carries on. The class pick lists only classes that
  declare `polyline_3d`; with none, the tool is disabled with that reason. While the tool is
  armed the hint says how to finish.
- **Adjust.** With the select tool, a press on a box selects it and drags it along the ground;
  the selected box shows a handle on each face turned towards the camera, which pushes that
  face, and a dashed ring at its base, which turns its yaw about the declared up. A face on the
  far side of the box shows no handle and cannot be grabbed through the box; orbit round to
  reach it. The bottom face is turned towards the camera only from below the box. The
  test is the box's own faces against the eye: a handle in front of the box but behind other
  points or another box is still drawn and grabbed, as nothing tests depth against the cloud or
  other labels. Handles and ring are an overlay placed by the same projection the editor picks
  with, and the overlay and the hit test share one test for which faces are offered. The
  selected box carries the picture's floating object bar: its class (the classes that hold a
  cuboid, one undo step), *Frame it* (`f`, the camera brought onto it), and *Delete*.
- **Adjust a polyline.** A click on a polyline's segment selects it, and the selected polyline
  shows a handle on each vertex. Dragging a handle moves that vertex under the pointer, at the
  height of the scan point there by the same rule as drawing, and at the vertex's own height
  where no point is near. A press on a segment of the selected polyline inserts a vertex there,
  at the scan's height under the pointer or else on the segment, and drags it, as one undo
  step. Alt-click on a vertex removes it, never below two vertices; alt-click
  anywhere else does nothing. A removal or drag that would leave every vertex in one place is
  refused. Delete removes the whole label. Per-vertex visibility is not editable on a scan: a
  new polyline leaves it out, so it stays unknown, and an imported polyline keeps its declared
  visibility, with an inserted vertex recorded as unlabeled (`0`).
- **The view.** The display menu, off the frame dock's end, holds the view preset —
  Perspective, Top (orthographic, straight down, forward up the screen), Front and Side
  (orthographic, along the ground) — each centred on the selected box and turned with its heading
  when one is selected; what the points are coloured by, a select where a mode the scan does not
  record is disabled with its reason; the point size; *Reset view* (`0`); and two regions the
  stage adds, each switched on or off at any time and remembered for the viewer: the box
  close-ups and the camera band. A view in the Top preset reads presses as the top-down view
  does — only the four side faces are offered and no height is read.
- **Box close-ups.** A column at the stage's right of three orthographic views on the selected
  box — from above, from behind it and from its left — each near enough to fit it and keeping
  only the points round it, under its extents and heading as four typed fields (Enter or leaving
  a field commits it as one undo step, Escape puts it back; the height grows from the ground).
  With no box selected the column says *Select a box to see it up close*. The view from above is
  the editor's own top-down view: with Select armed it moves the box, pushes its side faces and
  turns its yaw handle on the same machine and store. Seen from behind or from the side the
  side faces are edge-on, where the machine offers no handle, so those two views push a face or
  slide the box with their own drag, staged on the same store and committed on release as one
  undo step. Each close-up follows the box as committed, never a drag under way.
- **Cameras.** The camera band, when on, takes the stage's top row. No scan has linked cameras
  in this release — synchronized multisensor data is outside it (*Scope freezes and
  deferrals* in [the support matrix](../support-matrix.md)) — so the band says *No cameras
  linked to this scan*, with the reason behind its ⓘ.
- **Keys.** With the view focused: Delete removes the selection, Escape cancels a gesture or
  lets go of the selection, Enter finishes a height or a polyline, `mod+z` / `mod+shift+z` undo and redo,
  `mod+s` saves, `v` arms Select, `h` Orbit, `f` frames the selection, `i` opens the
  scan's information, `g` shows or hides the job's scans, and `?` opens or closes the scan's shortcut list. The keys are one table,
  `SCAN_KEY_BINDINGS`: the handler resolves a press against it and the list (Keyboard shortcuts in the
  rail's help button where there is one, or `?`) renders its rows, so the two cannot drift; the 2D sheet is never shown on a scan.
  Enter does not advance on a scan, and neither do the arrows: Enter is the editor's commit, and a
  key that moved to the next scan mid-edit would be a lost gesture, so stepping between scans is
  the frame dock's alone, and its `‹` and `›` name no key on a scan. Undo and redo are the tool bar's: one pair, which the keys send too.
  While a label is being drawn, undo steps the draft back — the last vertex of a polyline,
  a box's height back to its width, its width to nothing — and leaves the history alone, and
  redo does nothing; during a drag both drop the drag first and then undo or redo. A box's
  width and height are read from where the click that sets them lands, so a tap with no
  hover before it draws what it points at. As in the 2D editor, a click on the
  rail, the tool bar, the view's controls or a panel row leaves focus on the view: a row's press
  does not take focus, and if focus was not in the view it goes there, so Delete acts on
  the row just selected.

The selected label and the one being drawn are drawn in their class colour on a white
under-stroke, over the points and the other labels, which the points draw thinner in theirs; the
edges a box's own body hides are dashed. Nothing on the scan is drawn black. Every visible
cuboid and 3D polyline wears the picture's tag — the neutral chip with the class's dot, its name
and the panel's number, on a leader — laid out by the picture's own rule, so crowded chips
compact to their number, climb their leader or go under the label. A box's leader meets the
top-left corner of its extent on screen, which moves smoothly as the view orbits (one of its own corners would jump), and a
polyline's on its vertex nearest the top-left. A label behind the eye or off the view, a hidden
one, one being dragged (its tag waits for the drop) and the one being drawn have none; the
selected box keeps its tag, and its bar keeps clear of every chip and leader on the view by the
picture's rule (above, below, right, left; the least-covering spot when none is free). The close-ups carry no tags: each pane's chip
names what it shows. Tags follow the camera in the frame it draws in, their positions written
straight to them; the page re-renders a tag only when what it says, which side it hangs on or
how far up its leader it sits changes. **A chip selects its label**, as on a picture: a primary
press on it selects the label whenever the editor is idle — with any tool, Orbit included (the
press selects rather than orbits), and on a read-only scan — Shift adding it and the toggle chord
toggling it. The press ends there: no orbit, pan, draw, move or face push starts from a chip, the
tool in hand stays armed, and the view keeps the keyboard. Hovering a chip draws it whole and
turns the cursor to the pointer (a scan's labels have no hover state of their own); a double-click
on a chip finishes nothing; a right-click pans, as anywhere on the view, since a scan's labels have
no menu. The selected label's grips — face handles, the heading grip, a polyline's vertices — are
kept clear of every chip by the layout, and a press on a grip edits whatever floats near it. Mid-draw
or mid-drag every press is the view's. The chips are still drawn inert: the stage asks the tag
layer which chip its last placement put under the press (`ScanTagsHandle.chipAt`, the rectangles
it wrote that frame, never the DOM) before the view hears it, so the view's canvas stays the
press's target. The close-ups have no chips. The Annotations panel
lists each cuboid and polyline; its row selects the label, hides it from the view and deletes it
through the same history as the keyboard. The panel's Classes region on a scan lists the classes a
scan can draw, digit by digit, and a press arms the class's drawing tool; the rail's hide-all hides
every 3D label at once.

A scan's edits share the page's one save plan and dirty state with the image document: the
autosave, every step between scans, `mod+s` and the unsaved-changes guard all cover them, a cuboid created on the
page and already stored is saved again under the server's id, and an edited import keeps
its provenance. On a scan the tool bar's undo and redo walk the scan labels' history, by the
rule under *Keys*. Every sentence on a scan's page names a scan —
the panel head, the job's progress, the review and its moves and Finish job, the banners and
the excluded notice — and the only "frame" left is the coordinate frame. Select and the drawing
tools are disabled, with the reason on each and in the tool bar's hint, while the scan's source is being read, when its source declares no
frame (the server refuses every 3D write there), when the request for the source fails, or
when the scan is open for viewing only. A failed source request is said as one: the stage
shows the refusal with a retry and the summary reads `frame unknown`, never that the source
declares none; a scan that turns read-only mid-edit falls back to Orbit on the same render. A
viewer's rail holds Orbit and the ways of looking only.

## The stage

The area around the asset is the **`stage`** token, never `muted`, and **the stage follows
the page theme**: a light grey on the light page, a dark grey on the dark one. It never
switches on its own. It is a role of its own for two reasons: the surround shifts the
perceived contrast and colour of the photograph inside it, which is a real cost on a tool
whose whole job is looking closely at pixels, so it is a quiet neutral rather than any
surface that happens to be near — and a stage darker or lighter than the page around it
would make the one screen somebody sits in front of for an hour read as a different
application. A scan sits on the same stage, and its points and legend follow the same
theme (*The scan view* in [`DESIGN.md`](../../../DESIGN.md)).

It must stay distinguishable from the page background as well as from the image: an asset
with white borders has to show where it ends. The e2e suite asserts the contrast gap on the
light page rather than the hex; the dark page is held by the visual baselines. `stage` is a
VisionSet-specific semantic token and is recorded as such in [`DESIGN.md`](../../../DESIGN.md).

## The depth layer

**A depth map is a layer to look at the picture through, never a tool.** It is measured, not drawn
by hand ([the decision](../architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md)),
so the editor has no depth tool and nothing on the layer is a target: the pane stays the one input
surface.

- **The dock's depth button opens its menu**: a *Depth* switch (*Show the depth map*) and an
  *Opacity* slider, 10–100% in steps of 5, 70% to begin with. Both are the job's, so they hold
  from one frame to the next. The samples are read only once the layer is switched on.
- **The layer sits on the asset's pixel grid**: a canvas at the map's own size inside the stage's
  transform, over the picture and under every label, nearest-neighbour at every zoom so a
  measured pixel is never blended with an unmeasured one. It adds no stage CSS variable, and
  the opacity is a style that repaints nothing. A map whose size is not the asset's is not drawn,
  and says so.
- **Valid depth is viridis**, perceptually uniform and readable with the common colour-vision
  deficiencies, near dark to far light, linear between the descriptor's minimum and maximum over
  valid pixels — the range is the server's, never recomputed here, and nothing is clipped.
- **No measurement is a grey hatch**, a colour viridis never takes, clear between its lines; a
  non-finite pixel never enters the ramp.
- **The legend, at the stage's bottom-left while the layer is shown**, is the ramp drawn from the
  same table as the layer with its two ends in metres (*1.50 m*, *12.3 m*), the mapping
  (*Linear · full range of valid pixels*), the hatch swatch named *No measurement*, the source
  when the map names one, *Estimated by a model, not measured.* when the map's origin is
  `estimated`, and an info glyph that says the unit and the axis: metres along the
  camera's forward (z) axis, not along each pixel's ray; not relative, not
  inverse, not a colour image. A map with no valid pixel says *No pixel in this map carries a
  measurement.* in the ramp's place and draws only the hatch.
- **The readout** is the legend's last line: the asset pixel under the pointer and its depth —
  *x 64, y 200 · 2.00 m*, or *· no measurement* — read from the decoded samples at the pixel that
  contains the pointer, at any zoom. Off the picture it asks to be pointed at it. While the
  samples load it says so, and a refused read is a sentence in its place.

## The rotated box

A class declaring `obb` gets the **rotated box** tool (the box glyph, turned), derived from the
class like every other tool. A drag draws an axis-aligned rectangle, stored at angle 0 in its
canonical spelling - a tall drag is stored as the wide box turned a quarter, `width >= height` at
`-pi/2` (see [annotations](../annotations.md#a-rotated-box-is-a-centre-a-size-and-an-angle)); a
click too short to be a drag draws nothing. Selected, it offers:

- **eight grips in its own turned frame**, the four corners and the four side midpoints. A grip
  holds the opposite corner or side still, flips the box when dragged past it, and never lets a
  side fall below the box tool's minimum; the resize cursors turn with the box;
- **a round rotation grip** on a stem 24 screen pixels beyond whichever side faces most upward on
  screen, so it stays above the box however it is spelled; it turns the box about its centre by
  the angle the pointer sweeps (`grab`, `grabbing` while turning);
- **its body**, which moves it; the centre is kept on the asset, so the box always meets it.

While a drag is under way the box keeps its raw values, so a grip never jumps sides mid-gesture;
the release commits the canonical spelling, Escape restores the box as it was, each gesture is one
undo step, and copy and paste carry it like a box. It renders as its four edges, a closed outline
in the class colour.

## Shape rendering

One class-colour rule shared by the canvas, the side panel swatches, and the class
badges elsewhere in the app: `classColor` in `frontend/annotator/src/adapters/react/paint.ts`. `ui-core`
**imports it**; nothing respells it.

- A class **with a schema colour** uses it. Fill is the same colour at an opacity the shape
  applies — alpha is never baked in, because the kernel accepts any CSS colour spelling.
- A class **without one** falls back to a deterministic FNV-1a hash of the name →
  `hsl(hash % 360 72% 58%)` — stable per class, per session, per machine, with no palette
  prop to thread down.
- A control that can only take `#rrggbb` — `<input type="color">` in the schema editor —
  shows the same answer **converted**, never a substitute. `hexColor` in
  `frontend/ui-core/src/palette.ts` changes the notation and nothing else; it returns
  `null` for a CSS spelling it cannot convert, and the caller shows a neutral for that case
  alone.
- Shape metrics, all in screen pixels: stroke 1.5, 2 under the pointer (its shape or its
  chip), 3 selected — selection is a weight, never a second hue — round joins; the interior is
  the class colour at 14%, 20% under the pointer, 22% selected; a path's line is the class
  colour at 85%, whole when hot or selected. A selected shape stands on a thin white under-stroke
  (1.5 either side, 90%). **Nothing drawn on the picture is black** — no dark under-stroke,
  halo, outline or shadow on a shape, a grip, a tag or a prompt point. Grips are round: white
  dots of 9 ringed 1.75 in the class colour, at exactly the eight positions the hit test
  measures, plus the rotation grip on its stem for a rotated box; vertices render while
  selected or while the shape is a suggestion preview, radius 3.5, the same white dot and
  ring. The grip or vertex under the pointer grows, ringed in the shape's own colour.
- **Every drawn object wears a name tag** (`ShapeTags` — a label on the canvas, not a frame's
  classification tags): a neutral chip that floats above the shape, tied to its top-left
  corner (the vertex nearest it, for anything with vertices) by a leader. The chip is the
  popover's surface and ink, so it reads the same on a dark photograph and a bright one in
  either theme: 20px high, fully round, 11px / 500, a class-colour dot (8px), the class, and
  the object's number in muted tabular figures — the panel's own number, draw order over the
  whole frame, so hiding a shape renumbers nothing. Its 1px border is the class colour at
  55%, whole while the object is hovered or selected. The leader is 1px of the class colour
  at 80% (whole when hovered or selected), at least 8px long, rising straight into the dot,
  and ends at the corner in a 7px class-colour dot ringed in white. No shadow, no dark edge,
  and nothing on it moves: hover and selection change a colour at once. Where chips would
  collide the later one collapses to its number on the same spot, then climbs its leader one
  chip-row at a time (up to three rows; a leader runs behind any chip it passes, since every
  leader is drawn under every chip), and only then hangs under the shape from its
  bottom-left corner — and only where that spot covers **no other shape**: a chip on a
  neighbour's box reads as the neighbour's name. With nowhere free it takes its corner
  collapsed, over another chip, rather than leave a shape unnamed. Near the frame's top edge
  it goes under the shape; it is kept inside the frame's right edge while its leader still
  meets the corner. The selected shape and the focused proposal claim their spots first. A
  projected 3D label's chip says `3D` and carries a lock, with no number (the panel lists
  none for it).
- **A chip selects its object** (`chipAt`). A press on it is a press on its shape's name: it
  selects the object — shift adds it, the toggle chord toggles it, as on the body — and goes
  no further, so no draw, move or resize ever starts from a chip, whatever tool is armed, and
  a read-only frame selects too. Hovering a chip is hovering its shape (the shape lights, the
  chip draws whole, the cursor is the pointer), a right-click opens the shape's menu, and a
  double-click on a chip inserts no vertex into an edge under it. Chips are see-through while
  the hand is up, mid-draw (a polygon's next vertex may land where a chip floats, and the
  vertex wins) and while a suggest session is open (a press is a prompt point); a proposal's
  and a projected 3D label's chips select nothing. **The chip is still drawn inert** —
  `pointer-events: none`, `aria-hidden`, no control: the pane hit-tests the chips from the same
  pure plan the tag layer draws (`tagPlan`), so the press's target is the pane, which no commit
  removes, and the focus rule the inert layers exist for holds unchanged. The keyboard never
  lands on a chip; the panel's rows say the same things with their controls.
- **What a tag costs.** Tags are HTML placed at asset coordinates inside the stage's
  transform and drawn at screen size by `--vs-tag-scale` (the inverse zoom the stage
  publishes with its strokes), so a tag's props never mention the zoom; the layout is run at
  the zoom rounded down to a step of √2 (`layoutZoom`), so a wheel notch inside a step costs
  the tags nothing and a step crossed re-lays them out once, rewriting only the tags whose
  decision changed. The canvas makes that plan once and both draws and hit-tests from it, so
  a pointer-move makes no layout; hover rewrites only the two chips it moves between. A
  dragged shape's tag waits for the drop.
- **A projected 3D box** draws the edges its own body hides from the camera dashed, the
  occluded-run pattern, and the rest solid.

**The suggestion preview is a third visual state, not a shape marked selected.** Selection
carries the panel row, the delete key and the keyboard rules a proposal must not have. Its
vertices are up the whole time it is on screen, undecimated at every tolerance change, because
where precision was gained or lost *is* what the tolerance control is about. Its outline is
dashed (5 on, 3 off) over a faint fill (6%, 14% for the candidate in focus) and an accepted
annotation's is solid, which is what tells proposed from committed at a glance; its chip is
an object's chip with ✦ for the dot, the class and the confidence coloured by tier, its
border and leader dashed — solid for the candidate in focus. A weak proposal (below 50%) reads weaker before its number is read: a shorter dash
at a lighter stroke, and a fainter tag. A detection candidate left out of the accept is drawn
as excluded rather than merely fainter — four signals, because opacity alone read nearly as
solid over a photograph: a dotted outline, a hatch of white and class-colour stripes in
place of its fill (so it reads over a dark or a bright photograph, with no black), the whole
shape at half strength with its vertices muted further, and `left out` on its tag.

**An occluded stretch of a polyline is dashed, with a pattern of its own.** A segment is
occluded when either of its vertices is recorded occluded, so the line reads hidden from the
hidden vertex onward; consecutive occluded segments draw as one run, and the solid and dashed
runs share their joining vertex. The dash is short and widely spaced — one stroke on, three
off (1.5 and 4.5, in screen pixels) — so it is told apart from the drawing preview's `6 4` and a suggestion's `5 3`. An
`unlabeled` vertex draws like a visible one. While the lane is selected an occluded vertex is
hollow, its outline dashed. A polyline with nothing occluded is one solid line, exactly as
before.

**The cursor promises the common outcome, not the rare one.** In Select mode, hovering a
shape — its body, its edge band, or a vertex — is the plain arrow: a press there *selects*,
and only becomes a move if the pointer then travels. What reports which shape a press would
take is the hover **highlight**, not the cursor. The four-arrow `move` appears only while a
drag is actually in flight, and the directional resize keywords only on a selected box's
grips, where they name an axis the arrow cannot.

**The tag names; it does not hide the picture.** Every object wears one so a frame can be
read without the panel, and the layout is what keeps forty of them from hiding the asset:
a crowded chip gives way to its number, then climbs its leader, and goes under its shape
only where that covers no other shape, rather than covering a neighbour's subject.

**A model's work is marked; a person's is not.** `provenance: "model"` earns the sparkles
glyph in the side-panel row's status — shown there unless a more urgent mark (a missing value,
hidden) takes the one slot — and the status's accessible name and tooltip always carry the claim
in words with the full `model_ref`. That glyph is the *only* provenance mark on the row, and it is a
button: it opens a 300px popover (`ModelDetails`) beside the panel, over the stage, that says how
the model made the label, as the stored record has it - model, revision, task, prompt kind and
runtime, each field the record left empty reading **Not recorded** - or, for a label with no
record at all, the `model_ref` and **Not recorded**; nothing is inferred from the model's name.
The model's name wraps, a 40-character revision reads as its first seven, and both copy in full.
The row's `⋯` menu opens the same popover (*Model details*), which is the way in when a more
urgent mark has the slot; a mask's and a pose's *Made by* line has the same button. Selecting a
label never opens it. Opening moves the keyboard into the popover; Escape or a press outside
closes only it, and the keyboard goes back to what had it. A suggestion accepted from a stored connection is saved with
that connection and the prompt kind (`point_suggest` for a click, `text_detect` for Detect all),
so the server records it; a browser model has no stored connection and its labels record none. Never colour alone — class colour is already user data and cannot also mean
provenance. **Absence is the human case**: no "manual" badge, no mark on the common path,
because the row a reviewer sees a thousand times is the one that must stay quiet. `import`
provenance is unmarked until there is an importer whose mark would mean something.

**Confidence renders on the live suggestion preview — its tag and its review bar — and nowhere else in the editor.** The
number tells somebody whether to accept a proposal; once accepted, the shape is a label
like any other and the score is decoration on every subsequent reading of it. It is not
discarded — `confidence` and `model_ref` are stored unchanged — and its home is the review of model
labels, where a surface showing it must also name *what it measures*: a point-prompted
mask score and a detection's prompt affinity are different quantities on different scales
and cannot be pooled, thresholded or sorted together. **Where it is shown, it has one
spelling, and that is whole percent**: `confidencePercent` in
`frontend/annotator/src/adapters/react/paint.ts` — whoever shows the number imports it,
because two notations for one quantity is a number that disagrees with itself. A `null`
confidence reads as absent — never as `0`, never as a low score.

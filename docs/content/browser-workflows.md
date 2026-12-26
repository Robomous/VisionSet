# Browser workflows and settings

Continued from the [main guide](ui.md).

## Project workflows

### The Add images dialog, and the order the domain forces

Add images is **a dialog over the project, not a page**: centred, three steps on a track -
**1. Upload**, **2. Frames & settings**, **3. Batch** - opened from the project bar's *Add
images* (a button on Overview and Images, the overflow's first entry elsewhere) and from an empty
section's invitation. `ProjectScreen` owns it (`AddImagesDialog`, `screens/addImages/`), so every
door opens the same one, and the host holds whether it is open in the URL as `?add=images` on the
section it was opened over. `/projects/:id/ingest`, the page it used to be, redirects to
`/projects/:id/overview?add=images` with `replace`.

**The flow outlives the dialog.** Its state lives in the component above the `Dialog`, which
`ProjectScreen` keeps mounted while it is closed, so closing hides the flow rather than discarding
it: a run keeps polling and still refreshes the batch table when it lands, a clip keeps decoding,
and *Add images* reopens on it. Once the flow has settled - a batch made, an import cancelled or
failed - closing starts the next one over. Leaving the project unmounts it, which is a clip
import's cancel by the same path the Cancel button takes.

**The track.** Three segments fill as the flow moves - a `scaleX` transform, 300ms on the strong
ease-out (`cubic-bezier(0.23, 1, 0.32, 1)`) - and a reached segment before the one shown can be
pressed to walk back to it, until a run exists: a run is a row on the server and cannot be
un-launched, so from step 3 there is no walking back. Each step's page enters from the side the
walk is heading (24px and opacity, 220ms); under reduced motion nothing moves. The footer carries
a way back, a secondary, and the step's one filled action. Which step the flow has *reached* is
derived from the data - a run or an import is step 3, a registered source or a read clip somebody
chose to cut is step 2 - never stored beside it.

The dialog runs **three mechanisms, picked by what the files turn out to be rather than by a mode
switch**: images, `.pcd`/`.ply` scans, and a clip. Scans are routed by extension first and a drop
mixing them with anything else is refused in words; a single file the browser calls video is a
clip, *where the host has a media runtime*; everything else is images, including a directory that
happens to hold a clip. With no media runtime (`useMediaRuntime()` is `null`) the dialog never
mentions video; the dialog does not offer the server-side ingest, which is a CLI, MCP and REST path. The two directory kinds
share their run (`useIngestRun`); the clip shares no lifecycle with them, because the things
behind them do not - a directory is one `IngestJob`, a clip is a `VideoImportService` session
with an arbitrary stretch of time in the middle (`useClipImport`). See
[ingest.md](ingest.md#a-video-import-is-a-session-not-a-run).

#### Step 1, Upload: the selection read back, then sent

A dropzone takes files or a folder (*Choose files*, *Choose a folder*, or a drop anywhere on the
step, which replaces the selection). What was chosen is read back before anything is sent,
**preview first and with no card around it**: the media leads at the column's full width - the
clip itself, playable; the pictures as a mosaic, the first at twice the size and four beside it,
the last saying how many more; the scans by name - with the ✕ that clears it over its corner, then
one caption: what was chosen, its size and facts on one line (for a clip, the decoder's own
reading: duration · size on screen · bytes · container · codec · source rate), and *Choose again*.
Whether *this browser* can decode a clip is a dot and words under it, and why that matters - it is
decoded here and never uploaded - is in its info card. The new-project dialog's Assets step is this
same view. Images and scans are named here
(*Source name*, suggesting the first file's stem, because without one the server names the source -
and the batch after it - by the upload's content digest), and scans state their **coordinate
frame** here too, with no default: it rides on the registration itself, and the server cannot read
it from the bytes. The primary is *Upload N images* / *Upload N scans*, which registers the source -
one multipart request, so there is a pending state and no percentage - or, for a clip, *Choose
frames*, offered once the decoder has read it. Nothing about a clip is uploaded at all.

A refused registration renders in the shared prose under the selection; walking back to step 1
after a registration reads the choice back with the way on forward, and its ✕ is a full restart
(the registered source stays on the server; registration is idempotent).

#### A clip is inspected before anything is registered

Nothing about a clip reaches the server until a person has already seen what it is:
`@visionset/media` opens the file in this browser and answers container, codec, display size,
duration and source rate, and only then is a rate chosen, a session opened and the first frame
sent. The facts come off the container, never off the extension, and each can be missing without
the card falling apart: an unparsed container reads `unreadable`, and the rate reads `variable`
where the inspection's `sourceFps` is null. That field is **optional on purpose** - it is the rate
the clip was *shot* at, and a variable-frame-rate clip has no single one. It rides to the server as
`VideoMetadata.fps`, still null, and the rate the import is being *cut* at is never written there
to fill the gap: that one is `extraction_fps`.

A clip the browser's decoder will not take never reaches step 2. It gets one of `VideoRefusal`'s
closed set of reasons, each written as its own title and remedy: no video track, a container that
would not parse, a codec this browser's `VideoDecoder` does not handle (another browser may;
re-encoding to H.264 will), or a browser with no WebCodecs, `OffscreenCanvas` or module worker to
offer - which is also what a page served outside a secure context looks like. No session is opened
in any of those cases, so a refusal costs the project nothing.

**Every import is a new source, and none of them collide.** A `VIDEO` source's locator is the
opaque `video-import:<uuid4>` the session mints, so importing the same clip twice produces two
sources and re-does the work. Only content addressing saves the storage: identical frames collapse
to one asset, which is why the outcome says the batch can hold fewer frames than the estimate.

#### Step 2, Frames & settings, and Into

A clip is cut here: a compact preview player and the hand-rolled multi-range **timeline editor**
under it, its empty track inviting the drag from inside itself. Selection is whole seconds: a drag
paints second cells, a range starts on an exact second and ends just before its last one closes
(the clip's partial final second is the one shorter cell), and only the marker seconds are
labelled under the track. The handles drag and nudge by one second (shift for ten), Delete removes
a range, and a click scrubs the player - inside a selected range it previews, playing from that
moment and stopping where the range ends. Beside it, **Frames per second** is a typed number (any
positive one; a blank or a zero withholds the import, with the reason under the field), and
**Size** is a select of percentages per side, 10% to 100% in fives, each option saying the
resolution it stores. The count they come to is exact - the mirrored `ceil` arithmetic over the
merged selection, ported from the kernel - and it is said once, on the action, *Import N frames*,
the number the server will expect; no line under the fields repeats it.

**Into** leads the step and is the same for all three kinds (in the new-project dialog, where the
project has no batches yet, it is the batch name alone): a select of **New batch** (then its name, defaulting to
the source's or the clip's) or one of the project's **draft** batches. Which drafts may take more is
read off the wire, never off `state`: a draft not declaring `edit_membership` is listed and
withheld with its reason, and a batch that declares it is offered whatever its state reads. A bad
target is 404 or 409 *before a job row exists*, so that refusal renders on this step, beside the
choice that caused it. For images and scans the primary is *Create batch* (or *Add to batch* for a
draft); the source card above it names what was uploaded.

#### Step 3, Batch: the run, then two ways on

The directory run shows `processed of total` against a bar and its state - a directory states how
many files it holds before the first is read - and says the run keeps going if the dialog is
closed. Everything after the launch is on the job: `error` is the one fatal cause, and `failures`
the per-file report, **grouped by kind** (`unsupported` is operator noise, `corrupt` is data loss),
names as basenames with the full string in `title` because for a directory ingest
`IngestFailure.name` is the full server path. A `failed` run offers **Resume**, which is a redo,
not a skip, and a refused resume is titled apart from the run's own error.

A clip shows `materialized of expected` frames: `expected_frame_count` was computed server-side at
`start`, so there is a denominator before the first frame exists, and the count is the main
thread's own tally of what the sink took (see [`media`](architecture/frontend/media.md)). **Cancel
import** is the footer's while the import is in flight: it stops decoding and throws the staged
frames away, and no assets and no batch exist yet, so there is nothing to undo. It goes disabled,
with the reason beside it, once the commit is in flight - one transaction that cannot be taken
back. A refused commit renders as prose apart from a decode failure, because the two have
different remedies. There is no Resume for a clip: a stalled session is aborted and restarted.

A settled flow names the batch it filled - **“name” is ready, as a draft**, with the batch's own
count, because `processed` is not the size of the batch once content addressing collapses
identical items - and offers two ways on:

- **Approve batch** swaps the step's content for the approval, in place: the same form the
  batch's own approve dialog draws (`ApproveFields`, `useApproveForm` in `BatchLifecycle.tsx`) -
  *Start annotating now*, the folded Jobs with *One job* / *Split* and its stepper - with its
  buttons in the footer, because a dialog over a dialog is the one thing a modal flow must not
  open. Approved, the step says what landed (*Approved against v3, cut into 2 jobs, and open for
  annotation.*) and offers **Open the batch** - its panel on the Overview, through `onOpenBatch`,
  which also closes the dialog because the destination's address does not hold it. Approval is
  offered on the batch's `approve` declaration and an active schema; without a schema the step says
  what approving needs and where to define it, and offers the batch instead.
- **Add another source** starts the walk over. The batches this session made are kept and listed.

For images and scans the footer's way back is **Into another batch** - the same source, back to
step 2: re-ingesting a registered source is free. **It is offered, never taken**: no redirect on
completion, because the same step carries the per-file report, and a `failed` run gets the
outcome too - a partial run has a batch. `batch_id` is not on the job row until it completes, so a
run in flight has nothing to open, and one that never reached a batch says so in words rather than
offering a button that cannot work.

Nothing is filtered in the browser and there is no `react-dropzone`. Every filter the library
would apply - MIME type, size, per-file rejection - is a rule the server already owns and refuses
better, with the kernel's own reason; duplicating it here would be a second spelling of the
accepted-format list. There is no `partial` failure kind any more: it went with the server-side
decoder (#452), and a half-decoded clip is now a session holding frames and zero assets.

### The schema editor, and the three 409s

The editor is where `docs/content/api.md`'s "branch on the code, never on the status" earns
its keep, because all three refusals it can meet are **409**, and each has its own
remedy - branching on the status would tell none of them apart:

| code | what it means | what the editor offers |
| --- | --- | --- |
| `DESTRUCTIVE_SCHEMA_CHANGE` | the new version narrows the contract | **Save anyway**, which retries with `?allow_destructive=true` |
| `SCHEMA_CHANGE_WOULD_ORPHAN` | annotations already exist under an affected class | **Close**, and nothing else |
| `STALE_WRITE` | the draft moved since it was last read - a second writer's save, or a publish, landed first | **Reload the draft**, which discards the local copy and re-seeds from the server |

A client branching on the status would offer the override for both of the first two and
loop forever on the second - the failure `SchemaChangeWouldOrphan`'s kernel docstring
warns about, and the reason it is deliberately *not* a subclass of
`DestructiveSchemaChange`. The third has a remedy of its own, and it is neither of the
other two's: "Save anyway" would silently overwrite whatever the other writer put there,
which is the lost update `STALE_WRITE` exists to prevent, and "Close" would leave the
editor showing a draft the server no longer recognises. Reloading is the only remedy that
does not either lose work or leave the screen lying.

`SchemaService.preview` is routed at `POST .../schema/preview` - it answers both gates the
publish itself would, `is_destructive` and `is_refused`, without writing anything - and
**the editor calls it**: once before a class leaves the draft, once before a publish, and
once the draft has held still for 400ms, so the commit bar can list what saving would publish.
The first two are therefore answered before any publish is sent. A class that already
carries labels never reaches a publish request at all: it gets one terminal dialog naming
the annotations and assets that block it, counted, and no button that starts a save the
dialog knows will be refused. A class that carries none gets one confirmation, which names
how many classes narrow and states that nothing already labeled is invalidated.
It also names what the narrowing defers: a batch still open on the outgoing version keeps
writing the class that was dropped, and those labels block a release rather than this save.

**The Classes section is a table, and a class is edited in a panel beside it.** The section runs edge to
edge under the project bar, as the Overview and Images do (below `lg`, inside the strip's
column, it is framed instead), and from `lg` it is fitted to the window: the table scrolls
inside it under a sticky header, its column hairlines carried on below the last row. It is
composed top to bottom as:

1. **A band**, 48px: the tag icon, **Classes** and how many (*12*, or *3 of 12* while a lens or
   filter narrows it), and at the right how the table is looked at - a lens, **All** / **Changed
   in draft** / **Not used**; a **Filter** by name, which `/` focuses from anywhere on the page and
   Escape clears; the **History** icon button (named *History, version N active*, its tooltip
   *History · vN*), which opens the history panel (below); and beside it **New**, the section's
   forward action and, until the draft holds a change, its one filled control.
2. **Notices**, only when there is something to say, each a line across the section: a version
   published underneath a dirty draft, a stale draft, an autosave or publish refusal - always in
   prose, never as a code.
3. **The table** (`ListGrid`), one row per class in hotkey order, 44px rows, each column headed by
   an icon and a word: **Class** - its colour, its name (*New class* while it has none) and how
   many attributes, inline and muted; **Shapes** - one small chip for each shape it may be
   drawn with, named for it (*Box*, *Rotated box*, *Polygon*, *Tag*, *3D box*), wrapping onto a
   second line in a narrow column rather than clipping; a published version's class reads the same
   under **Drawn as**. (The version history's marks still draw each shape as the annotator does.)
   **Attributes** - by name, with *\** on the required ones, truncated, the whole list with each
   one's kind in a tooltip, or a dash;
   **Annotations** - the count, right-aligned, beside a thin bar in the class's colour measured
   against the project's most-used class, or *Not used yet*; **Images** - how many carry it;
   **Key** - its hotkey, 1 to 9 for the first nine classes, none after; and a **⋯** menu. Hover
   fills a row at once.
4. **The commit bar**, floating over the table's foot once the draft holds something (below) -
   it takes no row of the layout.

Pressing a row's name opens its class in the **class panel**, at the right edge of the page;
**New** opens the same sheet on a class that does not exist yet. ↑ and ↓ (or J and K) move
between the rows, and Enter opens the focused one. A row's **⋯** menu offers **Edit class**,
**Undo its changes** for a class the draft has edited, and **Remove class** - asked of the server
first, like every removal, so a class frames already carry is refused in the dialog that says
which frames; the item is never greyed out ahead of the answer. The panel's
header names the class - *Edit* and its name as the panel opened, beside its colour, or **Add
class** - over one status line: how much is drawn with the class, the version that introduced it and
whether the draft has touched it (*427 annotations · since v1 · edited in draft*), or, when adding,
that it joins the draft and ships with the next version. The same line says what stops the class
saving - a name that is empty or belongs to another class, ignoring case, as the API requires, or an
attribute without a name - so an error never moves the rows below it.

The body is an **inspector**: one row per property, its label in a left column and its value in the
right, so the labels share one edge and the values another. **Name**. **Colour**, the swatches themselves on
the row: first the colour the name derives (a dashed ring, checked while none is declared, and the
way back to it), then the twelve colours of the class palette, the chosen one with a check on it in
whichever of white or near-black reads on it, and last the way to any other colour, round like the
rest - a **+** in a ring, or, once the class has a colour off the palette, that colour checked with a
small **+** at its corner, filled in place so nothing in the row moves. It opens the picker from it -
saturation and brightness on a square; an eyedropper
where the browser has one (left out elsewhere), hue on a strip and copy; and the colour written as
Hex, RGB or HSL, typed or pasted in any of the three and only taken once it is a whole colour. Both
sliders also move with the arrow keys. There is no opacity: the canvas sets its own transparency on
every shape and chip. In the new-project dialog's class rows the colour is a swatch alone whose
popover holds the same swatches, the last one opening the picker under them.
**Shortcut**, the class's place in the list, picked as a number, each naming the class whose place it
takes; the first nine places are the annotator's hotkeys 1 to 9, and the row says which key picks
the class or whose place it would take. A class's position is part of the published version, so
moving it is an unsaved change like any other. **Drawn as**, the shapes the class is drawn with as chips in one field, each with its own remove
(Backspace in the field takes the last one back); pressing the field opens a list of the shapes the
server offers - box, rotated box, polygon, mask, keypoints, polyline and tag for images, 3D box and
3D polyline for point-cloud scans - each with a line on what it asks of the person drawing it, and
typing narrows it by name. Picking one adds it and picking a chosen one takes it off. A class may
accept several, image and scan shapes together (each label is checked against its own asset when it
is written), and the last one standing cannot be taken off: its chip has no remove and its row in
the list says why, in words (*A class needs at least one shape*). The field is locked, with its
chips still readable, while the offered set loads or fails to read (a failed read says so, with a
retry) and while a save is in flight; the keyboard reaches all of it, and Escape puts the list away
without closing the panel. A class with a
keypoint spec shows it read-only under **Drawn as**: **Keypoints**, its point names in order, and
**Skeleton**, each edge as a pair of names; a keypoints class without one says so. The spec is
written over the API, and every edit here carries it through unchanged. When editing, **In use** says what an edit costs on one line: the fact - a class's labels and the
frames they are on (*4,372 labels on 5 frames*), or *Not used yet* - and at its end a glyph
whose card says what follows. A class that is not used yet changes freely (an info glyph: *Any
change here is free.*). A class in use cannot be removed, and cannot lose a shape its labels are
drawn as, until those labels are cleared (a warning glyph, *Removal waits for these labels*:
*Removing the class, or a shape its labels use, waits until they are cleared.*). Neither is an error: nothing has
failed, and a refusal, when the server makes one, is said on the panel's status line.

**Attributes** follow, with their count, as a dense
list: a 32px row per attribute with its kind as an icon, its name, how many choices it offers, an
asterisk in a column of its own when it is required (resting the pointer on it opens *Required*:
*An annotation of this class needs a value for this attribute.*), and a quiet trash at the row's end that asks before it removes (*Remove occluded?* — Cancel, or
**Remove attribute**). A row is
marked *new* when the active version does not have the attribute. It opens - one at a time - onto
its own rows, hung from its chevron by thin tree lines: **Name**; **Kind** - **Text**, **Number**,
**Boolean** or **Choice**; for a choice, **Choices**, each in a small grey tray - a dot and the
word, and its own remove beside them - followed by an **Add** field to type the next into, where
Enter or a comma adds what is typed, leaving the field adds it, and Backspace in the empty field
takes the last one back; pressing a choice makes it the default, raised out of its tray with its dot
filled (pressing the default clears it), and a choice the active version does not have sits in an
info-tinted tray, marked *new*; for any other kind, **Default**, in the control its kind asks for - for a boolean, **Set default** until one
is set, then a switch (On or Off) with a clear button that takes it back to none;
and **Required**. Changing the kind clears the default, and removing the option that was the default
clears it. **Add attribute** sits in the section's heading, above the list, so it stays where it was
pressed; the new attribute arrives last, open, with its name in focus, and scrolls itself into view.
The API refuses an attribute without a
name, so none reaches the draft: Save quietly drops one nobody touched, and refuses one that was
filled in but not named, saying so on the status line (*Name every attribute, or remove the one
without a name.*) and putting focus in its name.

The panel edits a copy. Nothing reaches the draft until **Save** - or, when adding, **Add … to
draft** - or ⌘↵ (Ctrl+Enter), and then the class, its fields and its place arrive as one change.
**Cancel**, Escape and the close button leave the draft as it was. While the panel holds changes,
pressing another row, **New** or **History** does not replace it — a toast says *Finish this
class first* and the name field takes the focus back — so a stray click cannot throw them away. When editing, **Remove**
sits at the left of the footer and is checked with the server before the class leaves the draft; a
refusal opens over the panel, and closing it comes back to the class. Closing the panel returns
focus to the class's row, where it now sits. The body is the same `ClassFields` component the
annotator's add-a-class dialog uses, in its stacked layout.

While the draft holds unsaved changes, a row carries a mark - a dot in the inset beside its
swatch, its slot reserved so nothing shifts, whose tooltip says what changed in the kernel's own
words: green for a name the active version does not declare (also said as *New* beside the name),
blue for a class the preview's diff mentions, amber for a class the preview says frames still
carry. A class the draft removed stays in the table where it stood, struck through, marked red,
with **Restore**, which puts it back as the version in force declares it - a removal is a change
saving would publish, and it is seen as one. The filter never changes which class an edit
addresses; when nothing matches, the table says so in its place. A schema with no classes shows
an empty state under the band, *No classes yet. A class is a name for what you draw, and the
shapes it may be drawn with.*, with its own **New class**; otherwise **New** sits in the section's
band beside the History button, and the project bar draws no Classes action. Which class the panel is open on is component state, not the URL: it is
a lens on the section the person is already in, the same test the version being read passes. The
status bar says what the section holds: *12 classes · 14,971 annotations*.

**A class that has no name yet takes neither path.** The draft may hold one - naming a
class is typed work, and the draft exists so typed work survives - but the published
contract refuses a blank name, so the preview refuses it too. The editor therefore keeps
an unnamed class out of every preview body: removing one is a local edit with no request,
and removing a *named* class while one waits for a name previews the named classes only.
The panel keeps new ones from arriving: **New** writes nothing until it is submitted, and
it refuses a blank name in place (*Name this class.*). An unnamed class can still come from a
draft saved before that; Save refuses the blank with its own message and opens that class's
sheet - an answer rather than a greyed button.

That does not demote the 409. Nothing is locked between a preview and the publish, so
somebody can label a class in the gap and turn a preview that looked safe into a refusal -
which is why the publish's own refusal stays authoritative, and why it renders through the
same blocker view the preview feeds rather than through a second presentation that could
drift from it. The preview removes a doomed round trip; it does not decide.

`compare` **is** routed since #231, and it answers the neighbouring question - what
two *published* versions did to each other. The History panel uses it for every version against
the one before, and the table for the marks on a version being read, and the section
never computes a diff here, any more than it does for the draft's own list: `domain/schema_diff.py` is the one spelling of that rule, and a
TypeScript copy would drift until the screen called a change safe that the API then
refused.

**The draft autosaves, on the server, on a debounce.** There is no "save draft" button to
remember to press: every edit reschedules a 400ms timer, and when it fires the whole draft -
classes, note and the version it was based on - is written through `PUT
.../schema/drafts/curated`, naming the revision it was last read at. The response's
`revision` is folded back into the locally-held draft so the next keystroke's write names
it in turn; nothing about that write ever invalidates the query that seeds the editor,
because doing so would refetch on every keystroke and hand the derivation a fresh object to
re-seed from mid-sentence - overwriting what is being typed, with no unmount to blame it on.
Switching to another project while a write is still pending does not lose it either: the
timer lives above the tabs, on `ProjectScreen`, and a route change flushes the pending write
to the project it belongs to rather than simply cancelling it.

**Save flushes the pending autosave first.** Publishing goes through the draft - sending
only `{revision, allow_destructive}`, never the classes themselves, so there is
structurally no way to publish something other than what is on screen - which means the
revision it names has to be current. Awaiting the flush before publishing is what stops a
fast typist from publishing the version that predates their last keystroke.

### The commit bar and the History panel

**Versioning appears when there is something to version.** While the draft matches the version
in force, nothing at the foot of the section says so. The first edit raises the **commit bar**:
an island floating over the table's foot, centred - a pill with a hairline edge and a soft,
layered shadow that lifts it off the table in either theme. It rises from its own foot with a
short fade, scale and lift (200ms on a strong ease-out, not at all under reduced motion) and
takes no row of the layout: the table keeps its full height, nothing above it moves, and the
table keeps room below its last row so every row scrolls clear of the island. While it is down
it is inert, and a status line that is always present (*Version N active · unsaved changes
create vN+1*) says to a screen reader what the island says to the eye. Below `lg`, where the page
scrolls, it sticks above the status bar and the room for the last row is held at the page's end;
on a phone its words fold to the count, the warning's number and *Save*, still spoken whole. It
holds:

- **N changes in draft** - counted from what `POST .../schema/preview` says, in the kernel's own
  wording and never computed in the client, asked once the draft has held still for 400ms
  (`ClassFields` emits an edit per character typed, and every intermediate name is a walk over
  every annotation in the project that nobody asked for). A draft whose only changes the kernel's
  diff does not list - a colour, a class's place - reads *Unsaved changes*; a project's first
  version counts the classes it would declare.
- **Review**, a popover above the island listing those changes, each line opening the class it is
  about, and a removed class's line offering **Restore**.
- A *N frames in the way* badge when the preview is refused (see *Frames in the way* below).
- **Discard**, which makes the draft the version in force again. Nothing is asked first: the
  toast that says so offers **Undo**.
- **Save version N+1**, the page's filled control while the bar is up - the project bar's
  **New** steps back to `outline` meanwhile.

The bar has no field for a version's message: a version is published without one, except a
restored version, whose draft carries *Restore version N* and publishes it as its description.

The band's **History** icon button opens the **History panel** at the page's right edge: every
version, newest first, one line each - its message (*No message* when it has none), and at the
line's end when it was published, or *Active* on the one in force - on a graph of lanes. The main
lane is the curated contract; versions published while annotating, grouped by `provenance` (see
[the annotator](ui/annotator.md#the-pinned-version-and-adding-a-class)), branch off it on a lane
of their own and rejoin it. Pointing at or focusing a line puts **Restore** where its time was -
not offered for the active one, which the draft already starts from. Pressing a line opens that
version and puts the panel away; pressing the version already open goes back to the draft. The
sheet says nothing about what changed: that is read in the table, where there is room for it.

**Viewing a published version** shows its classes in the same table, read-only, under a head of
one fixed height. On its left, the version's message as its title and one line under it: where it
came from (*Published from Classes*, *From the annotator*, or its annotating session), when, the
version it is compared with, and what it changed - *2 new · 1 removed · 1 narrows*. On its right,
**Back to draft**; the version navigator - steps to the older and newer version (`[` and `]` from
anywhere on the page), a window of at most nine dots in their lanes' colours that tapers at an
edge with more beyond it, and *vN of M*, which opens every version as a list searchable by number
or message; and **Restore vN**, or *Active version* in the same room. Nothing in the head changes
size from one version to the next, so the steps stay under the pointer and the table never moves.

The table is marked against the version before (`GET .../schema/compare`): a touched row carries
a bar at its edge in its status colour and *New*, *Changed* or *Removed* after its name, with the
kernel's sentences about it on hover. A class the version dropped keeps the row it held, struck
through. In a changed row the cell that changed is lifted, and in it only what moved is a chip -
**+** added, **−** removed and struck, *optional → required* - while what stayed reads plain. A
class the comparison calls destructive carries *Narrows*; whether a change narrows is the
kernel's alone, and a class it speaks about is marked changed even when no cell shows what. A
hotkey that moved shows its old digit struck beside the new one. Pressing a row opens the class
in full, in a panel laid out like the class panel - the same inspector rows - with nothing to
change: its colour, key and shapes, and its attributes with their kind, whether each is required,
and their choices or default, closed by **Close**. The section has no edit affordance at all - no
commit bar, no New, no row menu, no restore of a class and no field - and those controls
are absent rather than disabled, because a published version is immutable and a disabled control
says "not now" when there is no now. A version that declares no classes says so in place of the
table.

**Restore does not rewrite history.** It makes the draft that version's classes, with the note
*Restore version N*; nothing is published until Save, which publishes them as the next version.
Restoring over unsaved work replaces it, so the toast that announces the restore offers **Undo**.

**Which version is being read is component state, not the URL.** The section is a
destination; a version somebody is glancing at is a lens on the section they are already in.
The navigation rules ([`docs/content/ui/navigation.md`](ui/navigation.md)) state the test.

The page writes no description of its own: the commit bar has no field for one, so a version
is published without a message unless it is a restore, whose draft carries *Restore version N*.
There is nowhere to edit a description afterwards - no route, because no service method,
because a version is immutable.
It now travels as the draft's `note` - a required string the autosave always sends, blank
or not, rather than a field the client omits when there is nothing typed. The point it
protected is not lost, only moved: a blank note still becomes a `null` description, because
`SchemaDraftService.publish` sends `draft.note or None` to `create_version` - the empty
string never reaches the version as itself.

### Frames in the way

A refused publish states how many frames block it, and those frames are still there
afterwards. They have no section of their own: they live in one dialog, reached three ways -
the *N frames in the way* badge in the commit bar, a Save the preview refuses (*This
draft can't be saved yet*), and a class removal the preview refuses (*"<class>" can't be removed
yet*, closed with **Keep <class>**). It reads the listing behind the preview's own counts
(`POST .../schema/blocking-assets`, [api.md](api.md#reaching-what-is-in-the-way)) - the same walk
over the project, from the same proposal - so the number the dialog quotes and the rows in it
cannot come to disagree. The refusal is still terminal: there is no override, only **Close** or
**Keep <class>**.

**It asks about the draft the editor is showing**, not a copy of it: the class list comes from
the editor's own derivation, because a second spelling of which classes are on screen is a
panel answering about a proposal nobody is looking at. The read is deferred until that list
has held still for the same 400ms the autosave settles on.

The dialog lists the narrowing changes and the per-class counts and, for a host that can open a
batch, the first twelve blocking frames and the total, because each row fetches a thumbnail on
mount and a narrowing that orphans five thousand frames would otherwise open five thousand
requests at once. The remainder is stated as text rather than offered as a "see all", since
there is no view narrowed to those frames to send anybody to; the Assets section lists every
image of the project, and can be narrowed to a source but not to those frames. **A row
links to every batch holding its frame, never to one** - an annotation carries an
`asset_id` and no batch, so a frame in three batches has three honest destinations and
no preferred one, and a frame in none gets no link rather than a guess. That makes the
list pointless without a batch route, so a host that wires none gets the counts and no frames.

### Adding a class from the annotation page

A class that does not exist used to cost a round trip through the Classes section **and a
new batch**, because the old one pins the old version. The `+` in the tool palette
opens a dialog carrying the same fields (`patterns/ClassFields.tsx`, shared with the
Classes section so the two cannot drift on geometries, derived colours or how an
attribute's options are typed), and the flow is two calls in one order:

1. **save** the pending annotations,
2. **publish** the next version - the *active* version's classes plus the new one,
   never the batch's pin, because versions are linear and composing on a stale pin
   would silently delete everything published since.

Re-pinning the batch used to be a third step here; publishing an additive version
now moves every open batch's pin in the same kernel transaction, so there is no
second request left to order, refuse or skip.

**Step 1 is first because the schema refetch rebuilds the annotator store.** The
store is a `useMemo` keyed on the schema, so publishing before saving discards the
user's last few boxes with a success toast on screen - no error, nothing to see.
`addClass.test.ts` asserts the sequence and fails if any pair flips.

On success the new class becomes the active one. That state lives on the page rather
than in the store, so it survives the rebuild, and its digit hotkey arrives free
because the palette order *is* the hotkey order (#46).

**`Create and add another` accumulates on the server, not only in this component.**
The classes a sitting has written are the project's `annotation` schema draft - a
row of its own, held apart from the Classes section's `curated` draft so a half-finished
editor composition can never leak into what this dialog publishes. Every bank
writes through, so a closed tab loses nothing, and Cancel's confirm discards the
shared row along with the local form. Because the draft has no author, opening the
dialog onto one that already holds classes does not fold them into a fresh sitting
silently: it says what is pending and offers a discard, since those classes may be
somebody else's and confirming without asking would publish classes this person
never typed.

Confirming publishes *through the draft*: one more write, composed on the
project's active classes plus this sitting's - folding in whatever is typed but
not yet banked - and then a publish naming only the revision that write
returned. The server publishes exactly what the draft holds and nothing a
client could send instead, which is what makes it structurally impossible to
publish a version other than the one on screen. The read itself is gated on the
dialog being open, the same discipline `activeSchema` above already keeps: an
annotator page that asked for it on every mount would be a request nothing on
that page needed yet.

Three other decisions the editor inherits rather than invents:

- **A version is immutable**, so the editor drafts and *publishes N+1*. Past
  versions are read-only because they are read-only - there are no controls, not
  disabled ones.
- **`?confirm=true` and `?allow_destructive=true` are different words** and are
  never merged. `confirm=` guards destroying data (deleting a project);
  `allow_destructive=` guards narrowing a contract. Each has its own dialog.
- **A 404 from `GET /schema` is an answer**, not a failure: a project starts
  schema-less on purpose, so that code becomes an empty draft rather than an error
  surface.

The geometry picker offers what `GET /geometries` publishes - the kernel's
`IMPLEMENTED_GEOMETRIES`, the geometries an `Annotation` can carry. `GeometryType` declares
more; the kernel refuses the rest at write time with `UnsupportedGeometry`, and offering a
choice the API will refuse is worse than not offering it. The client keeps no list of its
own, only the order the shapes are shown in (`GEOMETRY_ORDER` in `data/geometryCategory.ts`).
While the set loads, or if the read fails, the picker shows the class's own shapes disabled,
and a failure is said with a retry (#1128).

`polyline` was offered here for a release before anything drew one (#223), and #342 closed
that gap: a lane class now gets a real tool on the annotator's strip. The picker did not
change, which is the point - the schema editor offers what an `Annotation` can carry, and
whether a tool exists for it is the annotator's business to state, not this screen's.

The shapes are offered as a set of **toggle buttons, one per shape**, each showing the shape as the
annotator draws it and its name, and the toggles are **grouped by category** rather than listed flat
(#375): `bbox`, `obb`, `polygon` and `classification_tag` under *Basic Computer Vision*, `polyline` under
*Robotics and AD*. Each category is a labelled group, and a category with nothing offered under it
renders no heading at all. The same grouping and toggles appear in the annotator's add-a-class
dialog without a second call site, because both render `patterns/ClassFields.tsx`. A class keeps at
least one shape: the last one standing cannot be turned off, and says why.

A class **description** is not editable, because `LabelClassBody` does not carry
one. Left out rather than stored where it would not survive a round trip.

## No screen calls `fetch`

Nothing in `@visionset/ui-core` calls `fetch`, constructs a transport, or knows a base
URL or a credential - `tests/scripts/ui_core_boundary.test.mjs` holds that line. A
screen reaches data through `VisionSetDataClient`, the port the package declares and a
host satisfies; the OSS app's own implementation is `createOssDataClient`. Everything
about *what* can be requested - paths, parameters, bodies, response shapes - comes
from `src/generated/api.ts`, generated from the committed `openapi.json` and gated
against it on every pull request. A screen that mistypes a route fails to compile.

A screen reaches the client through a hook:

```tsx
const client = useApiClient();
const projects = useQuery({
  queryKey: ["projects"],
  queryFn: async () => unwrap(await client.GET("/projects", {}), checks.checkListProjects),
});
```

`unwrap` is the single adapter between the two models in play. The port's `DataResult`
never throws - it answers `{ok, data, error, failure, status}` and leaves the branch to
the caller - while TanStack Query's entire model is resolve-or-reject, and "rejected" is
what drives `isError`, retries and the error surface. Because every call goes through
`unwrap`, no screen in this repository writes `if (error)` by hand.

## Reading a refusal

The API emits [one error body](api.md) at every status: `{code, message, detail?}`.
`unwrap` turns it into an `ApiError` whose **first** field is the code, because
`docs/content/api.md`'s rule is that clients branch on the code and never on the status -
`DESTRUCTIVE_SCHEMA_CHANGE` and `SCHEMA_CHANGE_WOULD_ORPHAN` are both 409 and only
the first is retryable with a flag.

Two codes are the client's own, for answers the contract cannot describe:

| code | when |
| --- | --- |
| `NETWORK_ERROR` | the request never reached a server - the most likely failure on a tool whose server you start by hand |
| `MALFORMED_RESPONSE` | something answered, but not with the contract's shape: a proxy, a gateway, an HTML error page |

`ApiError.incidentId` reads `detail.incident_id`, which is where a 5xx puts the one
thing a person can quote when the message itself is deliberately withheld.

## The credential

There are no accounts, and since #179 there is usually nothing to type either.

**On this machine, the server signs the browser in.** The app asks once, with
`GET /session`; the server answers by setting an `HttpOnly` cookie when the request
came from loopback *and* addressed the server as loopback. The whole argument - the
modes, the DNS-rebinding case, why a cookie is safer here than what it replaced -
is in [auth.md](auth.md#the-browser-session). What matters on this side is that the
credential is one **no script here can read**, so "am I signed in?" is a question
the app has to ask rather than answer by looking.

That is why the app's own session state exists and the gate does not test
`token !== null`. Four states: `checking` (the one round trip, during which the
app's `TokenGate` renders **nothing** - a login form that flashes in front of
somebody who never has to see one is worse than a blank frame), `session`, `token`,
`none`. The probe runs once per mount, which is what keeps `signOut` meaningful: one
that could run again would sign a machine-local user straight back in, and a 401 on
a session would oscillate through the gate forever. This whole state machine - the
probe, the four states, the gate - is the standalone application's; the reusable
package underneath takes a client already carrying a credential and never asks how
one was obtained.

**A token is the other credential**, minted out of band with
`visionset token create --name ui`, presented as `Authorization: Bearer`, and the
only way in for a browser the server will not sign in - a LAN client, a deployment
running `never`. The form **verifies before it adopts**: it spends one
`GET /projects` with a throwaway client and only calls `signIn` on a 200. Storing
whatever was pasted and letting the first screen fail would put the error on a
project list, which then reports a problem about projects when the real problem is
the credential.

The form is the **first entry** only: it is what a browser holding no credential sees,
and on your own machine it is never seen. Once a credential is held, managing it is
**Settings > Access** (under *This browser*), not a control on the rail. Access says which
credential this browser is using - *Browser session* or *Token*, never the secret - and
offers **Use a different token**, an inline form that verifies exactly as the gate's does
(both ask the app's `useTokenCheck`), and, on a token, **Sign out**, which forgets it and
returns the browser to the form. On a browser session *Sign out* is not offered, because a
page cannot delete a cookie it cannot read. `SettingsScreen` takes this as an optional
`access` prop (`credential`, `adoptToken`, `onSignOut`) from its host and leaves the section
out when none is given; it never holds or checks a credential itself.

Refusals are told apart by what to do next, not by status: a 401 says the token was
refused (mistyped, revoked, or minted for a different workspace - the API answers
one identical 401 for all four cases and a client must not pretend otherwise), and a
`NETWORK_ERROR` says the server is not answering and names `visionset server`.

### Where it is kept, and why

**`sessionStorage`.** The credential survives a reload - which matters, because the
annotation page is the one screen somebody sits on for an hour and losing the token
on an accidental refresh, with unsaved geometry on the canvas, is the worst moment
this product has - and it is per tab, so two workspaces in two tabs do not overwrite
each other.

`localStorage` was rejected: it writes a long-lived bearer credential to disk with no
expiry, and VisionSet tokens are valid until somebody runs `visionset token revoke`.
In-memory-only was rejected for the reload. A cookie would need a login endpoint the
API does not have.

Against XSS, `sessionStorage` is not meaningfully safer than a variable - an injected
script can read a React context just as easily, and does not need the token at all
when it is already running on an authenticated page. The defence is a
Content-Security-Policy, not a storage choice.

Every access is guarded: `sessionStorage` **throws** rather than returning null when
a browser refuses it, during the first render, before any error boundary exists. The
fallback is an in-memory store, so the session degrades to "until you reload" instead
of to a blank page.

## The theme, and where the choice is kept

Light and dark are one stylesheet: every token has a counterpart under `.dark` on
`<html>`, and a screen follows that class through `useTheme` and never sets it. The
standalone app sets it from the **System / Light / Dark** choice in Settings >
Appearance (`/settings/appearance`; [navigation.md](ui/navigation.md#the-rail)), which
replaced the rail's theme menu in #1285 — one segmented control on the Theme row, the
choice's icon beside each name. System follows
`prefers-color-scheme`, light when the system says nothing, and keeps following it
live; Light and Dark pin it.

**The choice is the viewer's, kept in this browser and never on the server.** It is a
view preference like a thumbnail size, so it goes through `ui-core`'s `data/prefs.ts`
into `localStorage` under `visionset.prefs.theme`, with the same probe-write guard and
in-memory fallback as every preference there. Nothing about a theme is sent to the API,
two browsers on one workspace each keep their own, and losing it costs one click.

The app's `index.html` reads the same key in an inline script and sets `.dark` before
the first paint, because the module entry is deferred and a dark page would otherwise
flash light; `startTheme` in `ui-core`'s `lib/theme.ts` takes over from it, and the
app's `src/prePaint.test.ts` holds the two to the same answers. `SettingsScreen` sets
nothing itself: it takes the current choice as `theme` and reports a new one through
`onThemeChange`. The app passes `useThemePreference()` and `setThemePreference`; a host
that mounts the screens passes its own state and calls `startTheme` and
`setThemePreference`, or sets the class itself.

### What this browser remembers, and the resets

Settings > Layout and tips, under *This browser*, holds two resets. Each clears only its own `visionset.prefs.*`
keys, through `data/prefs.ts`, and says whether there was anything to clear:

| Button | Clears | Written by |
| --- | --- | --- |
| **Reset layout** | `detail-width:*`, every resizable panel's and sheet's width | `DetailPane`, `SideSheet` (the model sheet), the Overview's batch sheet, the annotation side panel |
| **Show again** | `autolabel.dismissed.*` and `annotator.precise-device` | the auto-label offer's "Not now", the annotator's precise-device hint |

The key families are named once in `data/prefs.ts` (`PANEL_WIDTH_PREF_PREFIX`,
`AUTO_LABEL_DISMISSAL_PREF_PREFIX`, `PRECISE_DEVICE_HINT_PREF`) and the writers use
those names, so a reset cannot drift from what it resets. Neither touches the theme, the
rail's state, the open-project tabs, or the annotator's per-project preferred connection
and suggest target: those are choices made where they take effect, not leftovers.

### What the workspace runs with: Integrations and Server

Integrations, Server and About sit under **Workspace** in the index, apart from the two
sections kept in this browser; the info card beside that name says once that they are
read-only, set where the server starts, and that a change takes a restart (*This
browser*'s says that nothing there is saved on the server). Integrations and Server read
`GET /settings` (`useWorkspaceSettings`), the object `visionset settings --json` and the
MCP tool publish too, and show it as fields: nothing on either section is an input. A
loading read draws skeleton rows and a failed one the error state, as every other read
does.

- **MLflow tracking** (Integrations) says *Enabled* or *Off* on its row, with a *Setup
  guide* link to the tracking guide at the row's end; with tracking off, the row says
  that runs are not logged and names `VISIONSET_MLFLOW_ENABLED`. Enabled, rows follow for
  the tracking server as `scheme://host:port` (or the scheme and "local store" when the
  URI names no host), the experiment, the authentication mode ("Token, configured"), and
  whether a CA bundle and a client certificate are configured; whether the client is
  installed is always drawn. A `problem` is a warning above the rows, worded as the
  server words it. What the status may carry, and why it never carries a secret, is
  [tracking.md](tracking.md#reading-the-status).
- **Model connections** (Integrations) holds no copy of the connection form. It counts
  the connections the Models page's own read returns, with how many are not set up
  (`setup_state`), and links to `/models`; the host spells that URL as `modelsHref` and
  navigates through `onOpenModels`.
- **Server** lists each `VISIONSET_JOB_*` variable under a short label, with its value
  here, its default, the variable's name, and a button that copies the name. When the
  server refuses a value, the values are withheld and the refusal is shown instead.

### A project's details

Projects are not in Settings. A project's name and description are edited in one dialog,
*Edit details…*, from the project's own menu and from its row's menu on the project list
(`ProjectDetailsDialog`). It saves with `PATCH /projects/{id}` (`useUpdateProject`),
sending only the fields that changed — a trimmed name, a description as typed, an emptied
one being how it is cleared. Save is disabled until something changed and while the name
is blank; a refusal, such as a name another project holds, renders as prose under the
fields and keeps what was typed. Deleting a project is the menu's *Delete…*.
`/settings/projects/:id`, the address a project's settings had, redirects to the project.

The overflow's Rename and Delete stay where they are; both surfaces use the same mutation
and the same refusal text.

## The 401 is handled once

`VisionSetDataProvider` observes every normalized `unauthorized` answer from the
port, including a direct asset or thumbnail request, and calls the host's
`onUnauthorized` once per active authorization/data-scope activation - in this app, that clears the
token. Cache subscriptions remain a backstop rather than the sole mechanism: the
client is a prop, so a caller may supply their own, and a handler configured at
construction is then simply absent for the whole application.

Handling it per screen fails in a specific way. A token revoked while an annotator
has a job open produces a 401 from whichever request fires next - usually a
background refetch nobody is looking at. A per-screen check would leave that screen
showing an error and every other screen showing stale data that will never refresh.

Retries follow: a 401 is not transient, and retrying one is three more requests with
a credential already known to be bad.

## Loading, empty, error

```tsx
<Async query={projects} empty={{ title: "No projects yet", action: <Button>New project</Button> }}>
  {(page) => <ProjectTable rows={page.items} />}
</Async>
```

The three branches a hurried screen skips are the ones `Async` writes. Emptiness is
**opt-in and asked for**: the default predicate is the API's own list envelope
(`total === 0`) and nothing else, because a component that guessed would be wrong for
`dataset_stats`, whose zeroes are a real answer about a real dataset.

## Polling

`usePollingQuery` for the operations that finish on their own schedule - ingest, and
anything else launched with a 202. The predicate is named for the **settled** state
rather than for "keep going", because the terminal states are enumerated in the domain
and the running ones are not; a predicate written the other way round silently keeps
polling a state somebody adds later.

## Where the API is

The reusable package never reads `import.meta.env` - a library that did could only
be built one way. The app decides `baseUrl` and hands it to `createOssDataClient`
when it builds the client the reusable package will use.

- **Production**: `""`. `visionset server` serves the API at the root and the bundle at
  `/app`, so a relative request already lands on it.
- **Development**: `"/api"`, proxied by vite to `http://127.0.0.1:8000` (override with
  `VISIONSET_API`).

The compose stack adds a third case that changes nothing here: nginx on :8080 answers
`/api/` itself and forwards it to the API, so the app's request never reaches vite's
proxy. The app is unchanged either way - it asks its own origin for `/api`, and
something in front of it knows where the API is. Which is the point of the prefix.

The proxy rather than CORS on the server, and the prefix rather than proxying the
API's own paths. CORS would put a middleware in front of every response *in
production too*, and the catch-all `Exception` handler lives in
`ServerErrorMiddleware`, outside the user middleware stack - so a CORS layer would
not run on a 500 anyway. The prefix exists because the API owns the root: `/projects`
is both a real endpoint and a client route the SPA will want.


## Selectors

Every control a test drives carries a **`data-testid`**, and that is the policy
rather than a habit. Three suites depend on it - the annotator's 76 scenarios,
`ui-core`'s component tests, and #59's browser cycle - and the alternatives each
fail in their own way: a CSS class is the design system's to change, and a visible
string is the copy's.

The rules:

- **Name the thing, not the widget.** `save`, `approve-${batch.name}`,
  `object-row-0` - never `primary-button-2`.
- **Interpolate the domain's own identifier** when a control repeats:
  `class-${name}`, `release-${tag}`, `version-${n}`. A test then reads the way the
  product does.
- **State goes on `data-*`, not on a class.** `data-active`, `data-selected`,
  `data-hidden`, `data-collapsed`. #50 moved an assertion off a literal
  `rgb(143, 211, 244)` for exactly this reason: it pinned the design system rather
  than the behaviour, and it got *stronger* in the move, because a `data-` attribute
  can be asserted on every row at once.
- **Roles where a role is the claim.** `getByRole("dialog")`,
  `toHaveAccessibleName`, `aria-current` - if the assertion is about accessibility,
  a `data-testid` would be testing the wrong thing.

## The browser cycle

`pnpm --filter @visionset/app cycle` runs the whole product against a real server:
`visionset server` serving the built bundle out of `_static/`, the real API, the real
kernel, and no mocks anywhere. Token → project → schema → ingest → approve →
annotate → finish → complete → promote → publish → verify → export → download.

It is one test, deliberately: every step needs the last one's output, and splitting
it would mean either ten sign-ins or shared state that makes the order load-bearing
and invisible. `test.step` gives the reporting a multi-test file would have bought.

**It found three gaps that every other suite was structurally blind to**, because
each is about one screen's effect on another:

1. Nothing invalidated the batch list when an ingest **completed** - only when it
   launched, before the batch exists - so a user who ingested and then walked to the
   batch list saw "No batches yet" about a batch that was right there.
2. Nothing started or completed a **job**. `BatchService.complete` refuses while a
   job is outstanding and `JobService.complete` refuses while an asset is unsettled,
   so a batch annotated entirely in the browser could never leave `in_annotation`.
3. Nothing **promoted** a completed batch into the trunk, so a release could only
   ever be published over an empty dataset.

Each is now owned by the screen the domain says owns it, and the cycle asserts all
three.

It is also the only place a route's callback wiring is exercised at all. The cycle
used to reach the batch by walking back through the project after an ingest -
`jobIdOf`'s shape, the helper #160 deleted for the same reason - so since #181 it
clicks the settled run's own **Open** instead, in the Add images dialog. Deleting the `onOpenBatch` prop in
`routes.tsx` leaves every unit test green and fails this step.

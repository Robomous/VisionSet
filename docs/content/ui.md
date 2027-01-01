# The browser client

The browser app uses `@visionset/ui-core` for screens, API access, and shared controls.
`@visionset/app` supplies routing, layout, and browser-specific configuration. This page explains
how they apply to the workspace, from signing in through downloading a release.

See [Navigation](ui/navigation.md) for the sitemap and [DESIGN.md](../../DESIGN.md) for the
visual contract.

## What M5 shipped
The browser's end-to-end test builds the bundle and runs it against a VisionSet server. Run
`pnpm --filter @visionset/app cycle` to exercise sign-in, project and schema setup, ingestion,
annotation, promotion, publication, verification, and export.

## Routes

`@visionset/app` is shell only, and `src/routes.tsx` is the whole of it.

| route | what | behind the token gate |
| --- | --- | --- |
| `/` | redirects to `/projects`; there is no Home page | yes |
| `/projects`, `/projects/:id/overview\|images\|schema\|dataset` | Projects, Overview, Assets, Classes, and Dataset | yes |
| `/projects/:id/batches`, `/projects/:id/batches/:batchId`, `/projects/:id/ingest` | Redirects to Overview, opening the batch panel or Add images dialog where applicable | yes |
| `/models` | model connections, workspace-scoped; `/inference` redirects here | yes |
| `/settings/appearance\|browser\|integrations\|server\|about`; `/settings` redirects to the first section | the workspace's Settings page, one page with each section a place on it; an unknown section is a 404 | yes |
| `/settings/projects/:id` | redirects to the project's Overview: a project's name and description are edited from its own menu (*Edit details…*) | yes |
| `/jobs/:jobId` (`?asset=<id>`) | the annotation page, outside the shell: the whole viewport, no main rail | yes |
| `/demo` | the annotator showcase (`?scene=bench` for #49's benchmark) | **no** |
| `/styleguide` | the rendered design system | **no** |

The last two need no server and no credential - the showcase's picture is a `data:`
URI and the styleguide is pure CSS - so putting them behind the gate would ask for a
token to look at a page that cannot use one. They are also what lets the browser
suite run with no backend.

Two addresses in that region are redirects kept as promises. `/projects/:id` lands on
the project's default section, Overview; and `/projects/:id?tab=X` - the form the
sections had before they were path segments - lands on `/projects/:id/X` with every other
query parameter kept, `versions` going to Schema because the history lives inside it and
an unknown value going to Overview, because a URL somebody bookmarked is a promise. An
unknown *segment* is a 404: nothing ever linked to one.
[`docs/content/ui/navigation.md`](ui/navigation.md) is the canonical sitemap.

The section segment and the annotator's `?asset=` (#353) are both kept true rather than
only read, and it is the same rule twice: each is **rewritten** as the page moves, with
`replace` rather than `push`. A URL that no longer describes what is on screen is not a
place you can send somebody, and `replace` is what stops Back from walking back through
sections - or, in the annotator, one picture at a time through an annotation session.
`ui-core` imports no router, so in both cases the screen reports and `routes.tsx`
spells: `resolveProjectTab` (what a stale `?tab=` became) and `assetParamFor` are those
two decisions, pure and testable without a browser; `projectRedirectTarget` in
`routes.tsx` turns the first into an address and `src/routes.test.tsx` holds every row.

The router's basename is `import.meta.env.BASE_URL`, which is what vite substitutes
for its `base` option - so the router and the bundle cannot disagree about the `/app`
prefix the wheel serves under. A **reload** on a client route is a real request for a
path no file backs; [`api.md`](api.md#where-the-ui-lives) describes the server-side
fallback that answers it.

The shell is the workbench: a collapsible rail (the logo, Projects, Models, the collapse
toggle, Settings — 56px collapsed by default, 240px expanded), the open-project tabs across the top, the status bar along the bottom — the rules
are in [`ui/navigation.md`](ui/navigation.md#the-workbench-frame). Anything richer growing on the rail is what the thin-app audit exists to catch - a
capability in `app/` is one the future enterprise UI cannot reuse. `Models` joined by
the decision recorded on #421 (2026-08-08), as *Inference* until the page was renamed for
the noun it lists: what earns an entry is a workspace-level destination that has nowhere
else to live, never frequency of use. Settings joined on #1287 under the same rule, amended
to say so: it is not an object, but nothing on it belongs to a project.

### Panes, and which one a route gets

`AppShell` renders the rail and a bare `<Outlet/>`; the pane beside it is a **nested
layout route**, so choosing one is a routing decision and the shell stays
composition-only. `ListPane`, `PaddedPane` and `ProjectPane` sit inside the shell and its
workbench frame — the open-project tabs above, the status bar below. `FullBleedPane` is a
**sibling** of `AppShell` under the same token gate, not a child: the annotator stands
outside the shell, so it has no rail either. It is left by its own back control.

| pane | routes | treatment |
| --- | --- | --- |
| `ListPane` | `/projects`, `/models` | tabs and status bar; the whole width beside the rail, unpadded and uncapped: the page is a full-bleed table (`ui-core`'s `ListPage`) that sets its own inset |
| `PaddedPane` | everything else | tabs and status bar; `ui-core`'s `PaddedContent`: `px-4 py-6 md:px-6`, content capped at `max-w-page` (`--container-page: 96rem`) |
| `ProjectPane` | `/projects/:id/<section>`, and the two old addresses that redirect into one: `/projects/:id/ingest`, `/projects/:id/batches/:id` | tabs and status bar; the whole width beside the rail, no padding of its own: `ProjectFrame` lays out the project's section toolbar across the pane and the same padded, capped content column under it |
| `FullBleedPane` (outside `AppShell`) | `/jobs/:jobId` | the whole viewport, `h-screen`, `overflow-hidden` — no main rail, no tabs, no status bar |

A padded, capped column is right for a form and wrong for the one screen
somebody sits in front of for an hour. Boxing the annotator cost more than looks
(#183): `fitToViewport` derives the zoom from `getBoundingClientRect` on the pane, so
a shrunken pane opened every asset smaller than it needed to and applied the
tolerance constants - all in *screen* pixels, divided by zoom - at a zoom nobody
chose. `h-screen` *plus* `py-6` also made the document 948px tall in a 900px window,
so the canvas's own badge was cut off and the whole page scrolled.

`FullBleedPane` is `h-screen` rather than `min-h-screen` or `flex-1`: pinning the height
is what makes "the canvas pane is the only thing with `overflow`" structural rather than
incidental. The rail's ⌘B chord belongs to the shell, so it does nothing on the
annotator.

The shell's panes are nested under **one** `AppShell` rather than under two sibling shells,
so there is a single copy to keep correct. The open-project tabs' state lives in that
shell (`OpenProjectsProvider`) rather than in the strip, because the strip is drawn
inside each pane and the panes are siblings: crossing from a project to the list
remounts the strip, and state held there forgot where each tab was. That the annotator
has no rail and no workbench chrome, and that its back control returns to a shell that
has both, is asserted in `e2e/annotate.spec.ts`.

The document scrolls rather than an inner pane, so a sideways overflow stays a fact
about the document — what the responsive-floor checks measure. The status bar's height
is published as `--page-inset-bottom`, which the sections that fit the window subtract
from their height, and the Classes commit bar adds to its own offset, so each stops above
the bar rather than running under it.

## Screens

A screen is a component in `@visionset/ui-core` and a route in `@visionset/app`. It
takes **navigation as a callback**, never a router: a screen that called
`useNavigate` would only work inside a `react-router` tree, which is a dependency
the future enterprise UI has no reason to share.

Query keys are hierarchical - `["projects"]` → `["projects", id]` →
`["projects", id, "schema"]` - because TanStack Query matches a **prefix**. So
invalidating `["projects", id]` after a rename refreshes the project, its schema and
its version list, and the mutation never has to enumerate what it affected.

### Home, and the one screen the server composes

**Not mounted by the standalone app.** The Home route was removed: `/` redirects to the project list, and the rail carries no Home entry. `HomeScreen` and `GET /home` still exist (a reusable `ui-core` screen and its API read), and what follows describes them for a host that mounts it.

`/` was the workspace dashboard. It was a redirect to the project list until there
were numbers worth showing, and what makes it a page rather than a second list is
that it answers a different question: a list says what exists, this says what is
waiting and where to carry on - which spans every project, so no project-scoped
screen can answer it.

**One query, `useHome`, over one endpoint.** `GET /home` returns the whole page in
one response: totals, the batch to resume, what needs attention, a short list of
recent projects and a derived activity feed. Composed on the server because the
alternative is a request per project per question with the browser doing the
joining, which is slower and renders in pieces as they land.

The summary is a **read-only projection**. It declares no `allowed_actions` and no
mutation takes it as input; every row deep-links to a resource whose own wire shape
says what may be done to it. A second copy of those declarations here would be the
hand-mirrored table the capabilities contract forbids, one layer up.

**The resume target declares its own kind, and the screen renders it rather than
working it out.** `annotate` means `next_asset_id` is a frame nobody has judged -
unlabeled or carrying only a model's unreviewed guess, either way a frame the
annotator can write to - `review` means it is one awaiting a reviewer, and `open`
means the batch is settled throughout and there is no frame at all. The card's
label follows - *Continue annotating*, *Review annotations*, *Open batch* - and so
does its destination: the first two open the editor, the third the batch's panel on the
Overview. The two
editor cases are the same route because a `review_pending` frame opens read-only
with the review actions on it, which is the position
[the annotator section below](#review-is-a-flow-not-an-api-only-edge) already
takes.

The order between the three is resolved on the server. It is a judgment about what
somebody should do next rather than a fact the rest of the response restates, so a
client deriving it again would be keeping a second copy of a rule that can drift -
the shape of defect the capabilities contract exists to prevent. Batches are ranked
by when somebody last worked them, with ones nobody has worked since that became
recordable ranked last and ordered among themselves by progress. That second group
is every batch in a workspace created before the stamp existed, since it was added
without a backfill.

**The attention list names who is being waited on.** A batch holding frames awaiting
review is waiting on a reviewer; a batch holding frames a model labeled and nobody has
read is waiting on an annotator, and its row says so rather than reading like the first -
*48 model-labeled frames waiting on an annotator*. Both rows open the batch's panel
on the Overview, where its jobs are and each opens in the editor
([below](#reviewing-a-pre-labeled-batch)); a batch holding both kinds gets both rows.

One thing about the page is still a consequence of the storage format rather than a
choice, and it is stated on the endpoint as well as here: the activity feed's
`ingest` entry is the newest `Asset.ingested_at` in a project rather than a run
finishing, because an ingest job records no times at all.

A workspace with no projects reads zeros, nulls and empty lists. That is the
first-run state, and `totals.projects` is how the screen recognises it - not a flag,
which would be a second spelling of a fact the response already carries.

### The workspace lists: full-bleed tables

The project list and the Models page share one composition (`patterns/ListPage.tsx`), laid out
in a pane with no padding and no width cap (`ListPane`), so the table is the page:

1. **A header band**, 48px: the page's icon and name, nothing else.
2. **A toolbar band** under a hairline: how the list is being looked at - search, filters, the
   order it is in, as quiet icons at its right (`DESIGN.md`, *Band tools*) - and, at its end past a
   hairline, the page's one filled action, **New** with a plus (named
   *New project*, *New model*). It is there even before there is anything to filter, since it is
   how the first one is made.
3. **The grid**, edge to edge, with no card around it: hairlines between columns as well as rows,
   every column named in its header with an icon and a word, 36px header cells on a faint fill
   and 44px rows.

A list is **paged**, 25 rows to a page (`DESIGN.md`, *Paging a table*): under the grid a footer
says which rows are on screen - *26-50 of 312 projects*, *1-2 of 2 models · filtered from 4* while
a search or filter narrows them - and carries rows per page and the steps. The grid's area scrolls;
the footer stays under it. A search, a filter or a new order starts over at the first page.

Nothing is said twice. How many rows there are, and of how many, is the footer's. What the rows add
up to - their images, how many are ready, how many wait on a review, over every row the search
leaves and not only the page on screen - is said in the status bar's left half (`PageStatus`). No
count beside the heading, no totals line at the foot. The header's button is the page's one way to
create: no second "New ..." row under the last one, and an empty list's message names that button
rather than repeating it.

The header's text, the toolbar's first control and the first column all start on the pane's
inset, the status bar's, so the page has one left edge.

### The project list, a ledger

`/projects` is that table, one 44px row per project: the project (cover thumbnail, its name
with a link's hairline under it and an arrow that appears when the row is pointed at, and one
truncated line of description beside it), **Assets**, **Annotated**, **Classes**, **Status**,
**Release** (the latest release's tag, its asset count and date in the tooltip; a dash without one -
the Status column already says *Not released*) and **Activity**.

**Annotated says the work left, not the work done** - *248 to annotate* beside a 14px ring for the
glance, *All annotated* with a check once nothing is, and a dash for a project with no images (its
Status already says so). Left means left for a person: the larger of the images with no annotation
and the frames in active batches an annotator still has to do, so a project of model pre-labels
nobody has read never reads *All annotated* beside a Status of *Annotating*. The ring is the
images' share, held open while anything is left and visible once anything is done; the count is in
tabular figures and the ring a fixed size, so nothing in the row moves when a number changes. The
Status column says no "left" of its own: the column beside it does.

**The columns come in two widths.** A column holding a short figure - Images, Classes, Release,
Activity - is 112px; one holding a few words - Annotated, Status - is 176px; the project's column
takes the rest. Equal columns read as a rhythm, and one a few pixels off its neighbour reads as a
mistake. Images, Annotated, Classes, Activity and the
name sort, from their headers or from the toolbar's **Sort** icon, whose tooltip says the order
the list is in and whose menu changes it - a key, then ascending or descending; Activity, newest
first, is the default, the icon carries a dot while the order is another, and a project the
workspace never dated goes last in both directions. The toolbar's search - an icon that unfolds
into a field on a press or ⌘K / Ctrl K - filters by name or description as you type; when it matches nothing the grid gives way to an
empty state that says so and offers **Clear search**, on the spot where *No projects yet* stands -
a view's empty states share one place, 4rem under its toolbar. The footer counts the projects (*1 of 2 projects* while a
search narrows them). The status bar counts their images and how much of them is left to annotate - the same count the
rows say, summed - and how many are in review -
the one stage waiting on a person. The whole
row opens the project; the name is the row's one real control for a keyboard; Rename and Delete
sit behind the row's `⋯`, so neither can be an accidental open. A right-click anywhere on the row
opens the same menu (*Open*, *Rename…*, *Delete…*; [`DESIGN.md`](../../DESIGN.md#context-menus)).

Every number is in the **same request** as the list: each item of `GET /projects` carries a
`digest` the kernel computes for the whole workspace in one pass
(`ProjectService.digests`). The **Status** column says the digest's `stage` in words with
the product-wide status families — `In review` (warning, with the frames waiting),
`Annotating` (info; what is left is the Annotated column's), `Ready to add` and `Up to date` (success),
`Not released`, `Not started` and `No assets` (neutral). The stage is the kernel's
description of where a project is, never a capability: nothing on the page is gated on it,
and the screen derives none of it from batch states.

### New project, and why the browser never makes an empty one

*New project* (the list's header, and Home's first-run invitation) opens one dialog that asks
five required steps listed down its side, each a 24px marker on the muted surface — a check once
done, a dashed ring on the current step, the number on a step ahead — joined by a hairline,
with the step's name and what it asks (its answer, once done) beside it: **Details** (the name, unique ignoring case, and an
optional description), **Classes** (at least one; the colour, *Drawn as* and attributes are the
Classes page's own fields, the step opens on one empty row so every column is on screen from
the start, and what each column means is in its header's info card), **Assets** (Add images' upload step: images, a folder, scans with
their frame, or a clip this browser can cut), **Batch** (the new batch's name, and for a clip
the frames to keep — Add images' settings step), and **Review**. Continue stays off until the
step has what it needs, with the reason beside it, so nobody reaches an Overview with nothing
on it. A reached step is one press away from its marker.

Nothing is written until **Create project**. Then the writes run in the lifecycle's order:
`POST /projects`, the classes as schema version 1 (`provenance: curated`), the upload (or the
clip's import, cut in this browser), and the ingest that fills a **draft** batch — which waits
for a person to review and approve it; nothing here approves it. A write that fails is said on
its row with Try again from that write, never a second project; once the project exists it can
be opened as it stands. The writes are drawn as an activity card: the write under way, *Step n
of m* and the time so far, then a folding *Activity* list — a filled check and its time per
write done, a spinner on the one running, a dashed circle on those to come, each with a line of
what it holds. When the batch lands, the dialog says so and *Open* is the one press left. The API, CLI and MCP still create an empty project; only the browser asks for all five.

### The project view, and the one screen whose section is in the URL

A project has four sections - Overview, Assets, Classes, Dataset - and they are
**navigation**, not five things stacked in one column (#171): at `lg` and above a
toolbar across the pane, below `lg` a tab strip above the content, one
component (`ProjectNav`) drawing whichever layout `ProjectShell`'s `matchMedia`
answer hands it. The bar is the section's header: the tabs with their counts, one line about
the open section, and the actions that section is about — Publish on Dataset (Classes draws its
**New** in its own band; the Overview's Add images and Annotate end its batches band, and the
Assets section's Add images ends its band) — then the overflow, where Add images sits on Classes
and Dataset. The project's identity is the
open-project tab above the bar, so no eyebrow line sits over the content, and the content
opens straight on the section. Overview is the default, because a schema
editor is configuration and renders the same for an empty project and a full one;
the rules are in [navigation.md](ui/navigation.md), *Inside a project*.

The section travels as the URL's **last path segment**, so it survives a reload and can
be linked to. That does not put a router inside `ui-core`: `ProjectScreen` takes `tab`
as a raw string and hands a normalised one back through `onTabChange`, and takes
`hrefFor` so its items are real links, exactly as every other screen takes navigation.
Normalising is the screen's job, so an unknown value opens on the default rather than
on nothing. With `onTabChange` absent the screen holds the section itself and the
navigation still works, which is what lets a component test - or a host with no router -
render the screen unchanged.

**The labels are not the segments.** Classes is `/projects/:id/schema`: the segments stay the
product's nouns, because a bookmarked URL is a promise, and only the words a person reads were
changed. Images, `/projects/:id/images`, is the one new segment. **Batches have no section.** They
are listed on the Overview, and `/projects/:id/batches`, which was a section, redirects to
`/projects/:id/overview`, replacing the history entry. A batch's own address,
`/projects/:id/batches/:batchId`, was a page of its own (the batch gallery) and now redirects,
replacing the history entry, to `/projects/:id/overview?batch=:batchId`: a batch opens in the
Overview's panel, and the open batch is that query parameter, written with `replace` and removed
when the panel closes, so a reload or a pasted link opens the same one. `PARENT.batch` in
`routes.tsx` spells it, which is why Add images' *Open the batch*, the annotator's back arrow and
*Correct this batch*, the pre-label dialog's links and a correction's lineage all land there.
**Add images is a dialog, not a page**, and whether it is open is the URL's too: `?add=images` on
whichever section it was opened over, written and removed with `replace` like `?batch=`, so a reload
or a pasted link opens it and Back leaves the page rather than reopening it. `/projects/:id/ingest`,
its old page, redirects to `/projects/:id/overview?add=images`, replacing the history entry
(see [The Add images dialog](browser-workflows.md#the-add-images-dialog-and-the-order-the-domain-forces)).

**Each section owns its query.** Only the open section is mounted, so a query living in
the section that renders it follows the section: the version list is read when Schema
is opened rather than on every visit to a project, and the Overview's batch table stops polling
while another section is showing. What runs at the top is what the project bar always draws - the project, its active schema,
its stats, its dataset's counts and its batches - shared by key with the sections that also
want them.

A section has no header of its own: its tab names it, and the bar's line says what the
counts cannot - the project's description on Overview (or how far labelling has come, without
one), *Version 3 in force* on Classes, *Latest release v1 · Sep 29* on Dataset, nothing on
Images, whose band describes its sources. Each section keeps an `sr-only` `h1` with the tab's
word.

**Images is every image the project holds, grouped by where it came from, and changes none.**
The section is laid out as a pane rather than a page: at `lg` and above it takes the project pane
edge to edge (`ProjectShell`'s `bleed`) and exactly the height between the host's pinned chrome
(`--page-inset-top`, `--page-inset-bottom`) and the project bar, so only its grid scrolls; below
`lg` the same pane sits in the padded column as a framed panel. The project bar names it; its
`h1` is for whoever navigates by headings, and nothing above the grid says the same thing twice.
Removing an image or changing its labels belongs to the batch that holds it. A project with none
is an invitation to *Add images*, which replaces the pane rather than repeating the band's
control, and opens the same dialog.

*Sources, a page at a time.* Every source with images is a section, newest source first, read
from `GET /projects/{id}/assets?source_id=…` sixty at a time (`useAssetPages`); the rest of a
source is asked for as the end of what has arrived comes within reach, with placeholder tiles
holding its place. A project with no registered source reads the unfiltered listing as one run.
Every count is a `total` from the wire, never a tally of tiles — the status bar says the
project's (*61 images · 3 sources*, or *13 of 61 images* while narrowed) — and an image the
listing holds but no source claims (only data from before sources were recorded) is counted in a
line under the grid rather than hidden.

*One batch's images.* `/projects/:id/images?batch=:batchId` narrows the section to the images that
batch holds, which the Overview's batch panel links to from the count on its Images property. They are read from
`GET /batches/{id}/assets` (a hundred at a time, in the batch's own order, the next page as the end
comes within reach) — the project's listing has no batch filter, so nothing narrows it by hand. The
band's source line and filter give way to a chip, *Batch: drive-01 ×*, whose × lifts the narrowing (written
with `replace`) and returns the whole project with the tile size kept. The batch's images are one
run rather than a section per source: the batch listing carries no per-source count, and a heading
claiming a source's whole over a partial read would be wrong. No source filter or headings, then; the
image's source is still named in its detail. The status bar says *4 of 61 images* once the batch's
read has answered, and nothing before; the unsourced
note is the whole project's and is not shown; density, the selection, the keys and Focus work as
on the whole project. A batch with no images says so, and one that cannot be read shows the
refusal, with the chip still there to remove. Only a batch the project's own batches hold is read:
an id they do not hold - deleted, or another project's - is *Unknown batch*, says it is not on
record, and fetches nothing.

*The band.* One row over the grid says what it holds - *All sources* and how many images from
how many sources, or the chosen source's name and one-line description - and at its right carries
its tools as quiet icons (`DESIGN.md`, *Band tools*). With several sources the first is **Filter by
source**: Source is its one property, so it opens straight on the sources, each with its first
image as a cover, its name, a short line of what it is and its count, grouped under *Videos*,
*Sequences* and *Folders* when a project has more than one kind, and searchable once there are
more than six. A *sequence* is an `image_sequence` source an import wrote, such as one OpenLane
segment: it carries its own icon and reads *Sequence · 40 images · …*, and its tiles are captioned
*Image N* like a folder's, because an asset does not carry its position in a sequence. With one source
the band is that source's name and description and there is nothing to filter. **View options**
holds the tile size (three densities) and carries a dot while it is not the default. After a
hairline, **Add images**, a `ghost` icon button named by its tooltip — the same quiet control that
ends the Overview's batches band.

*Source headings.* With more than one source on the page each section is headed by its icon and
name, then what the source is, said once — *Video · 48 frames · 854 × 480 · JPEG · one every
second · added Sep 29*. The icon and name are one control that narrows the page to the source,
the same as choosing it in the menu. A heading pins while its images scroll: pinned, it lifts —
a hairline and a soft shadow — and trades its description for where you are in the source
(*Showing 21–48 of 4,812*), the two cross-fading in one cell; the next source's heading pushes it
off. The position is not a live region, because it changes on every scroll.

*Tiles.* A tile is the thumbnail and nothing over it until the pointer arrives: then, or while
it is selected, a caption on a dark scrim names it (*Frame 12* for a video frame, *Image 3* — its
place in its source — otherwise) with its time in the video, or its size when a folder's images
differ in size. A folder of mixed shapes shows its thumbnails whole rather than cropped. Each
source's tiles are a `listbox` whose options are the images; the selected image is the only one
in the Tab order, so the grid is one Tab stop and Tab moves on to the next source's heading. The
selection is a 2px ink ring with a gap of page colour; keyboard focus adds a 3px band in the ring
colour outside it. A right-click on a tile selects it and opens its menu: *Focus on image* (not
while already focused), *Show only* its source (where the page shows several), and *Copy content
hash*, which says so in a toast because the menu that asked has closed. Nothing on it writes:
the section is read-only, but for the removal of a depth map below.

*The selected image* sits beside the grid: the image fitted on the stage colour, its facts under
it — Source, Frame (index and time, for a frame), Size, Format, Added and a short, copyable
Content hash — and a header with its position (*n of total*), previous and next, and the focus
toggle at its right end. *Focus* (Enter, the well, a second press on the selected tile, or the
toggle) widens the image to the pane and folds the grid into a two-column rail beside it, where
every image but the selected one steps back; the same toggle, Enter or `Esc` folds it back. The
two columns never swap places, so the toggle that expanded is under the pointer to collapse.

*An image with a depth map* carries a **Depth map** list under its facts
(`screens/images/DepthFacts.tsx`, a `DescriptionList`): the share of valid pixels with its count
(*83.3% · 5 of 6*), the range in metres over valid pixels (*No pixel carries a measurement* when
none is valid), the origin (*Measured*, *Imported, not declared measured* or *Estimated by a
model*), the source (*Not recorded* when unnamed) and the size, headed *metres, along the
camera's z axis*. The figures are the server's descriptor (`GET
/projects/{id}/assets/{asset_id}/depth`), asked only when the asset's `has_depth` is true; an
image without a map shows nothing and asks for nothing, and a refused read is a sentence in its
place. **Remove depth map** under the list asks first, in a card from the
button — *Remove the depth map?*, that the image and its labels stay and that a release holding the
map keeps its own copy, then Cancel (focused) and the destructive *Remove depth map*. It is
offered whenever there is a map, because the live layer is not gated by batch, job or progress
state ([the decision](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md));
success is a toast and the list leaves without asking for the descriptor again, the asset
listings refetch so their `has_depth` follows, and a refusal is a toast carrying its prose.

*A point-cloud scan* takes the picture's place as its cached top-down thumbnail (`ScanPreview`),
and fetches no points until **Open in 3D** asks for them; the live view then fades in over it, in
place, and **Back to picture** returns. Open stays open across focus and closes with the next
image. Its facts read Points and the scan's format where an image reads Size and Format. Every
control sits on the view, and each is the readout of what it controls: the angle — 3D, Top, or
Both side by side (stacked in the narrow detail) — at its top; at its foot a legend pill, the
colour ramp with the values at its ends (the 2nd–98th percentiles the canvas stretches it over,
in metres for height), which chooses Height, Intensity or RGB; and a points pill, *27,400 pts*,
which lists the densities the scan can be read at — 1/16, 1/8, 1/4, 1/2 and all of it, at two
significant figures inside the route's 1,000–2,000,000 — each with its share of the scan and
what it costs to load. A new density keeps the current points and camera until its own arrive.
The well holds these controls, so a scan's well is not itself the focus button. A dataset
member's 3D labels are drawn in the view and follow the member's label switch. Without WebGL2
the view is the thumbnail.

*Keys.* The grid acts on a key only while one of its images holds focus — a heading, a button or
the menu keeps its own — and, with nothing focused, the arrows still walk and bring focus in.
Arrows move selection and focus together across sources (up and down keep the column); walking
off the last image that has arrived for a source asks for its next page and lands there. The
section reads and changes nothing; an image does not know its batch, so it offers no way into one.

**Overview is the project's console, composed from project components**
(`patterns/project/`), and it changes nothing but for the batches' controls, described below. It is drawn
the way the Projects and Models lists are: full width under the project bar, no cards, one sheet
of cells with a hairline between them, and every text starting on the pane's one inset. From
`xl` the page is exactly the window between the project bar and the status bar - the document
never scrolls; the batch table and the images scroll inside their own cells - with a floor below
which the page scrolls rather than crushing the table.

**A project with nothing in it has no console yet: its Overview is the way in, as three steps**
(`screens/firstRun/FirstRunSteps.tsx`), in the order the work takes. Down a rail, *Define
classes* comes first and is the step you are on, or, once the project has classes, is done, names
them and offers to edit them; *Add images* comes second, open from the start and saying both orders
work, and becomes the step you are on once the classes are in; *Label the first batch* comes last,
says it opens once a batch of images is approved and offers nothing. Every step's way on is a **link** under its
sentence - *Add images* to the Add images dialog's address (`?add=images`), *Define classes* and
*Edit classes* to the Classes section - so it opens in a new tab like any link, and a plain click
is routed in place; the view fills no button. The steps stand alone in one column, with room
between them (40px, against 4 and 12px inside a step), and the block stands on the empty states'
spot, its first line on the line every empty view draws its drawing on. Once images are in and classes are not, the console renders with one invitation above
it, *Define your classes*.

**Four cells** across the top - Assets, Done, In dataset, Classes - each with its icon and
name, its figure, and one context line, with a short meter ahead of it where the figure is a
share of something; the Classes cell, last, opens a donut of its classes on hover (below). Three are a door into the section that owns them: the whole cell is the
target (Assets to Images, Classes to Classes, In dataset to Dataset), with an arrow on hover.
*Done* is a plain figure, because the batches that answer it are the table right below.
**Done counts the images a person has decided**, read from batch progress: across every batch
that has been cut into jobs (a draft has none), the images that are neither unannotated nor
merely pre-labeled by a model (a skipped image and one awaiting review count as done). Its context line says
how many are left and in how many open batches, so the two always add up; neither uses the
project statistics' `annotated_pct`, which counts model drafts nobody has reviewed. The In
dataset cell's context line says how many images have arrived since the latest release (*120 since
v2*), or *all in v2*. **What needs somebody is a badge in a cell's label row**, never a row of its
own, so the cells stay compact and level: *N drafts to review* on Assets when batches declare `approve`,
*N batches to start* on Done when they declare `start`, *N batches to add* on In dataset when finished
batches declare `promote` (or *Unreleased* when the trunk holds images no release has). The badge
opens its steps in a popover - on hover after a short delay, on click, and on Enter - one per
batch, each a pointer labelled from what the batch declares (*Review and approve*, *Review and
start*, *Review and add to dataset*) into that batch's panel, plus *Publish a release* into the
Dataset's releases where it applies.

Under the cells, on the same four columns so each vertical hairline continues one above, the
**Batches table** takes three and a rail takes the fourth. Batches have no section of their own,
so this table is where they are listed and opened. Its band carries the name and count, then
its tools as quiet icons (`DESIGN.md`, *Band tools*) - a search by name, which `/` opens from
anywhere on the page; the **Show** filter, which opens straight on *All / Open / In dataset*; and
the *Auto-label* icon when it applies ([below](#auto-labeling-from-the-overview)); between the band and the table sits the auto-label line while
images are waiting for labels. The table has the list pages' icon-and-word column headers, which
stay on top while it scrolls. Each row is the batch's name
with its size and schema pin - the size counted in what the batch holds, read off
`BatchOut.modalities` with the batch itself (*12 images*, *12 scans*, or *12 assets* for a batch
holding both) - its state, one plain meter of how much is done (or *Drafting
n/m* while a model pre-labels it, or *Not started* for a draft), and the initials of whoever holds
its jobs (a dashed circle for an unassigned one). Below the last row the column hairlines run on
to the cell's foot, so a short list leaves table rather than blank page. The table is driven from
the keyboard: J/K or the arrow keys move between rows, Enter opens one, and `/` focuses the
filter. **Opening a row opens the batch's detail panel** - except a draft's row, which opens its
approval directly, and the panel once it is approved (a draft's panel is still reached from the
row's menu, *Jobs and details*, or its `?batch=` address) - as a **sheet over the page**, the
batch panel's own exception to [`DESIGN.md`](../../DESIGN.md#detail-panels): it comes from the
right over the page's scrim, as a dialog does, a press anywhere outside it puts it away, and its
left edge resizes it (the width is the person's, remembered). The panel is the batch's only home:
a batch has no page, and the old `/projects/:id/batches/:batchId` address redirects here. **One
bar across the top** holds, at its start, the close (`≫`), previous and next (J/K walk the batches
without closing it) and *n of N*; at its end, every action on the batch. Under it the batch reads
as a page: its name as a large title, and its **properties** one per row, an icon and a label beside the value (read, not
edited, so they do not light on hover, except State's next step and Images, which are also controls), and *Empty* where a property has no value yet. The state is one of them - a state chip whose glyph says the phase
(the dashed ring, the ring, the labeling pie, the arrow to the dataset, the check) and whose
card says what it means, not a badge beside the name. Pointing at the State row or focusing it brings in, beside the chip,
the batch's next step: the bar's own forward control by its own name (*Approve*, *Start annotating*, *Annotate*,
*Complete batch*, *Add to dataset*), which it presses, and nothing while the bar withholds it; *Open the dataset ↗* once
the batch is in it (`patterns/project/useForwardStep.ts`). Done is the batch table's own readout (`LabeledReadout`): *18 of 48 · 38%*, the
way every surface says done progress - the table's Done column and the job rows too - with its ring, and,
pointed at, the same card that splits the images by annotation state. Images (Scans or Assets, by the row's rule) says *48 images* and is the way to them: *Open in
Images ↗* arrives beside it on hover or focus and opens the Assets section narrowed to the batch, `?batch=`. What
arrives on hover waits 4px to the left, comes in in 200ms and leaves in 120ms, and is simply there without a pointer
(`patterns/project/SheetFacts.tsx`).
Assigned says who holds the jobs, and how many nobody does. The rest - Review (accepted, waiting, skipped), the schema
version, Kind (a correction or not) and how many of its images are In dataset - are always the
same four, and wait behind *4 more properties* (*Hide 4 properties* once open), which opens in
place, cannot be tabbed into while folded, and stays open as J/K walks the batches. A hairline,
then its **jobs**, one 44px row each with no frame and no rules between them: the job's
number, its state as a glyph (a ring not started, a pie filling by the quarter, the check once
done), who holds it, how far it has come (`done/images`, read per job; pointed at, it opens the
job's split by annotation state), any drafts *to review*, and where the row leads - *Open* into the editor on that job,
or *View* once it is done, read-only. The whole row is the way in, and ↑/↓ walk the rows; a host
with no editor to send a job to says its state in words instead. The panel opens with focus on
the batch's forward step, and Escape closes it. There is no footer.

**The top bar's end carries every action on the batch, each a ghost icon button named by its
tooltip** (`patterns/IconAction.tsx`) - except *Annotate*, which says its name because it is
where most visits to a labeling batch are going, and *Correct* (below). *Auto-label* comes first, when the batch declares
`pre_label`; then the lifecycle controls, each offered from the batch's `allowed_actions` - never
from its state read here - and each with its own gating, refusals and outcome. A withheld control
stays, disabled, and its tooltip says why. **The panel has no footer: what a control says is a
toast** (`SheetLine`, the house `Toaster` at the bottom right). The outcome of a press and a
refusal are raised once per batch - keyed by its id and named for it, since the panel may have
moved on by the time it is read - with their words and the way on (*Open the dataset ↗*), and their words
follow the control's report if it settles after the press; a refusal stays up twice as long. A
lasting state (*All 48 images in the dataset*) says nothing in the panel, because State, its *Open
the dataset ↗* and the In dataset property already say it. So words never squeeze under a 32px
square, the top bar stays one 48px row whichever batch is open, and the page never moves for a
message (a label flip is not feedback). Outside a panel a line stays in place, as a row. At the first or last batch, the arrow that goes disabled hands its
focus to the other, so a keyboard walking the batches keeps its place. The interface says *add to dataset* for the
kernel's `promote`.

**First, what ends or branches the batch:** *Delete batch*, quiet like the rest and in the
destructive colour only under the pointer or the focus, and disabled with its reason wherever the
batch does not declare `delete`, its confirmation handing the focus back to it when dismissed
with Escape or *Cancel*; *Rename batch* beside it ([below](#renaming-a-batch)), wherever the batch
declares `rename`; and on a completed batch *Correct*, a ghost button that says its name (its tooltip: *Create correction
batch*), whose new correction then opens in the panel. A hairline parts them from what follows,
and is drawn only where it parts something. **Then
one forward step per state**, as
the batch declares them: *Approve* (it opens the approve dialog, because approval pins the
schema, cuts the jobs and has no route back - and, switch on, starts the batch too), *Start annotating*, *Annotate* (only when
the batch has exactly one job, straight into it), *Complete* and, on a completed batch with
images still outside the dataset, *Add to dataset*. All are quiet - no control in the bar is
filled - and the forward step is the one the panel opens on: *Annotate* while there is work left,
*Complete* once nothing is outstanding. The batch declares `complete` only once every frame is
settled, so while frames are still to do *Complete* is withheld and its tooltip counts them.

**Complete asks first, and the answer holds the choice.** A press opens a small confirmation -
*Complete this batch?*, that any open job closes with it and that a completed batch cannot be
reopened - with one switch, *Add the labeled images to the dataset*, on by default and keeping
the person's last answer; its button says *Complete* whatever the switch says. On, it completes
and adds in one go; off, it completes and says *Nothing is in the dataset yet*, and *Add to
dataset* appears beside it. A completed batch whose finished images are all in the
dataset (a skipped image is never added) has no forward step: its
State says *In dataset*, with *Open the dataset ↗* beside it, instead of offering a press that
could only report that nothing moved - a curator taking one of its images out puts *Add to
dataset* back, and that press is how it is restored. What the panel does not do is draw frames:
there is no frame grid, no bulk moving of frames between states, no removing frames from a draft
and no thumbnail density here or anywhere in the app - per-frame work happens in the annotator.

Nothing on a row appears on hover. A menu - the only column of controls - carries everything
the row can do: *Jobs and details*, the forward step, *Auto-label*, *Rename…* and, in a group of
its own, *Delete batch…*. The table is paged from
the footer every full table carries (`DESIGN.md`, *Paging a table*): *1–8 of 8 batches*, rows per
page from 10, and the four steps, always there because it is also the table's count. The forward step is a pointer labelled from the batch's `allowed_actions` -
*Review and approve*, *Review and start*, *Review and add to dataset*, *Annotate* - and opens the batch's
panel (or, for *Annotate* on a batch of one job, that job), because Approve, Start and Promote
stay in the panel with their gating and refusals.

The page's exception to changing nothing is batches, which have no section to act in.
**Auto-label** - a model drafting labels on images nobody has labeled yet - is offered for the
project as a whole over the table, as the line or the band's icon described
[below](#auto-labeling-from-the-overview), and only where some batch declares `pre_label`. A batch
that declares it also offers **Auto-label** in its row menu and its panel, which opens the same
dialog over that one batch, titled for it. **Add images** and **Annotate** end the batches band,
after the band's tools and a hairline (`patterns/project/BatchesActions.tsx`), at their 28px:
Add images is a `ghost` icon button named by its tooltip, always on offer and never the urgent thing; Annotate
is the page's one filled control, drawn only while a batch is open for annotation. A project with
no images has no band, so its invitation's *Add images* is the filled one.

**The Classes card is the last of the four, a figure like the others, and its distribution is
its hover card**: the class count, and on the line under it the largest class's share and the
annotations they add up to (*98% car · 436 annotations*, or *No annotations yet*). No chart sits
in the cell. Pointing at its figures — after a short intent delay — or reaching its door from the
keyboard opens a hover card with the whole distribution (`patterns/project/ClassDonut.tsx`): a
donut of the five largest classes in their own colours and every class past them folded into one
grey arc (*+35 more*), so it stays readable from three classes to forty; a legend naming every
part with its share; the class count in the hole, or the share and name of the part pointed at;
and under it how concentrated the work is — *4 classes of 10 make 80% of annotations* — or the
pointed part's figures. The arcs draw from where each starts, 260 ms on the strong ease-out; opened
from the keyboard the card arrives at once, and under reduced motion it only fades. A click on the
figures still goes through the door. Shares are of
annotations only: an asset can show several classes, so per-asset shares overlap and would not
sum to a whole. When a class falls under the imbalance threshold, the card carries a warning
glyph whose card is the project's imbalance note ([`DESIGN.md`](../../DESIGN.md#warnings)); the
card's door opens the Classes section, where the full legend lives. The rail under it holds the
**Images** panel alone. It previews the
project's first images in a grid that fills what the classes leave and scrolls past it, the
cut edge fading; each image's frame and size are on hover, and each, like the band's *Browse*,
opens the Assets section. There is no releases panel: the In dataset cell's badge points at the
Dataset's releases. The
components are data-only - view models in, callbacks out - and `screens/overviewView.ts` is where
the wire becomes those view models.
There is no activity card: no per-project feed exists on the wire.

### The dataset, its releases, and getting the data out

A release is the only truly immutable artifact, and the screen reflects that: a
release offers no edit and no delete, because there is no `ReleaseService.delete`:
only a project's own cascade removes one, and the manifest blob survives even
that.

**The section is a line of versions, in two columns.** The left column holds the open
version's facts in its top region and, docked at its foot, *Releases*: the *working copy* — the
trunk as it stands — and under it every release, newest first. The wall of pictures takes the
rest, and the selected image opens beside it. There is no third pane: a version's facts sit above
the list that picks it, so the wall keeps the width. **The releases are docked so that opening one
never moves the list:** the facts differ in height from one version to the next, so the facts
scroll in their own region and the releases keep a region of their own — capped, scrolling inside
itself, its place set by its own height — and the entry just pressed stays under the pointer
(`screens/dataset/VersionNav.tsx`). Folding the dock hands its height to the facts. The section is full-bleed and fitted to the window at `lg` and up, each column
scrolling inside it; below that they stack.

**A version reads as four numbers over the page and a rail of panels under them** — the
Overview's sheet, so the Dataset reads like every other project screen: cells on hairlines, no
cards, one inset (`screens/dataset/VersionKpis.tsx`, `VersionFacts.tsx`; the pattern is
[`DESIGN.md`](../../DESIGN.md#fact-sections-and-the-action-a-thing-is-opened-for)). The working
copy's numbers are what the next release would freeze: its *Assets* against the newest release
(*Same as v0.4*, *+12 since v0.4*), how much is *Labeled* with a meter, its *Classes* with the
annotations and how many per asset, and the *Releases* so far. Its rail is its classes — the
Overview's own panel, read off the trunk: one bar of every class's share and a legend in which a
declared class nobody labelled is drawn too, because that is the gap a person training on this
needs to see. Under the classes a folded *Quality* panel and then a folded *Changes* panel; *Changes* holds the trunk's membership log, read-only,
newest first, on the releases' rail: each change is a small dot with two lines — the batch it
promoted, or how many assets came out (*3 assets removed*) — and, quieter, how many assets (*+39
assets*) or which, the surface that wrote it and when. Each release published in between is its
tag as a pill on the same rail (*v1.5 · Published · 2d ago*), so the log reads which changes went
into which release, and the pill opens it. Removals one after another by the same surface on the
same day fold into one entry, a date is said once per run of rows that share it (the exact time
on hover), and nothing is coloured: an asset taken out is a decision, not an error. The band says how many entries there are. The log is the kernel's own and never edited;
the actor is the surface that wrote it (`rest`, `cli`, `mcp`), not a person, and an operation
this build does not know is shown as written. Only the newest ten rows show until *Show all*. A release's numbers are what it froze: *Assets* against the release before,
*Annotations*, its *Split* (the shares and the seed) and its *Schema* with the VisionSet that
built it. Its rail holds *Proof* — this session's integrity check, *Not verified*, *Verifying*,
*Intact*, *Problems found*, with **Verify** beside it, and the manifest hash with two icon
buttons, copy and download — then *Quality*, and *Export*, open by default since it is what a release is opened
for, holding the model, the recipe and the button with the job's state as its answer open or
folded. Every panel folds, and folded, its band says its answer; a panel that opens low in a
short column is scrolled into view once it has grown.

**Both rails carry a folded *Quality* panel: the [quality report](quality.md), read-only**
(`screens/dataset/Quality.tsx`). Folded, its band says the report's answer as a chip — *2
blocking*, *3 warnings*, *No problems found*. Open, it lists the findings under *Blocking*,
*Warnings* and *Info*: each finding's message, its remedy, how many things it is about, and whether
a guard refuses on it — *Refused until it is dealt with*, *Refused unless someone consents*, or
*Reported only*. A finding about batch work or labels links to the Overview, where batches are
listed; one about the schema or its classes links to Classes — a draft's only, since a
release is frozen and nothing there can be fixed. An asset has no address of its own in
the app, so no finding links to one. The working copy's report is read with the rest of the
working copy, because it is metadata only; a release's re-reads every blob, as verify does, so it
waits for **Check** and says *Not checked* until then. Release scope only: what one model's format
would lose is the Export panel's own warning and consent. The panel grants no consent and changes
nothing; publishing and exporting keep their own guards and dialogs. A working copy's report that could
not be read is said with *Try again*; a release's, in red beside **Check**, which asks again.

**What is worth knowing and holds nothing back is a warning glyph beside what it is about**
([`DESIGN.md`](../../DESIGN.md#warnings)): assets without labels and a class nobody labelled on
their numbers, a schema a publish would move to on *Releases*, a format that cannot carry every
shape beside *Model*, recipes that could not be read beside *Recipe*, assets that have left the
dataset since a release beside its wall's title. What blocks — a refusal, a consent, a failed
download — stays a sentence under its row.

**Publishing asks for consent when work has not been reviewed.** *Publish* in the project
bar opens a dialog for the tag and an optional split. If an open batch holds saved work nobody has
finished on assets the dataset holds, or a batch
[emptied one and never settled it](datasets.md#a-member-emptied-and-never-settled), the refusal
(`RELEASE_HAS_UNREVIEWED_WORK`) is answered in the same dialog: it says how many assets in how many batches, lists the batches the refusal
names, and offers one tick, *Publish anyway, freezing that work as it stands*. The button reads
*Publish anyway* and stays disabled until the tick is made; only then is the request sent again
with `allow_unreviewed: true`. The consent is spent by that request and never remembered, and no
other refusal offers one. `RELEASE_HAS_DELETED_LABELS`, a member whose labels an open batch
deleted, offers no tick: it reads as an ordinary refusal sentence in the dialog.

**States are chips** (`patterns/StateChip.tsx`, [`DESIGN.md`](../../DESIGN.md#states)): a
tinted ground, a glyph that fills as the thing nears done — lucide's dashed ring, a pie in
quarters, a check, a mark — and the word; what it means beyond the word is a card on hover or focus.

The history is a rail of versions, newest at the top: each version's tag sits on the rail as a
pill (*v1.2*; the working copy's is a dashed *Now*), the rail running behind it, and the open
version's pill fills with the ink. Beside it, one line each: a state chip
only where one is pertinent — the working copy's (*Changed since v0.4*, *Same as v0.4*, *Never
published*) and a release that failed its check (*Failed check*) — the change that matters most
with how many more (*Schema v3 → v4 +2 more*), the release's split as a small bar of its three
shares (a dashed track for none), and its day; while it is open, the line says the version's size
instead. A schema or split move outranks a count, because
it changes what a model trains on; a release that changed nothing says *No changes*. The segment
into the working copy is dashed: nothing above the newest release is frozen.

The open version is a soft surface behind its words alone — never over the rail, which keeps its
own column so the connector runs unbroken — and unfolds in place under its line: the counts it gained or lost, the schema it
moved, its check when one ran this session (*Intact*, or *Some files no longer match*), and its
split in three even columns (*Train 60% · 35*) with
what it was when it moved (*Was 80/10/10*) and its seed. The open release's split report gives shares and counts; a requested share is added where it differs (*70% asked*), and stands alone, marked *asked*, without one. Each
carries an info glyph whose card says it in a line (*Net change since v1.2*: *Added minus
removed.*). The details sit outside the line's button, so their glyphs are stops of their own,
and a folded entry's are inert. The history never starts a verification: it reads the same
on-demand check the release's facts run.

Colour is the status mapping and nothing else. The rail, the nodes and every change are neutral
— a count that went up is not a success and one that went down is not an error — and a split's
folds are one neutral at three strengths, because a fold is a kind, not a state. The differences
are **net** — a release carries counts, not a membership a client can compare — so *+28 assets*
is how much larger the version is than the one before, never a list of which assets or the
batches they came from. The working copy notes no schema or split, because it has pinned neither
yet; its split is chosen when it is published.

A release's wall is its images **that are still in the dataset** — the listing is the
trunk's, narrowed by `release_id` — and the head says how many have left since when the
counts differ. In the working copy a dot marks an image the newest release does not have.

**Publish is in the project bar; Export is in the column.** The working copy's forward action is
**Publish** (with its icon, named *Publish release* for assistive technology), the bar's one filled control. A release's is its *Export* section, with the
rest of its facts, so the bar draws nothing for a release. The export's form (`ExportForm`, a
render prop) wraps the release's facts alone: a folded Export keeps its body — and its job —
mounted, and opening another version never re-mounts the column or the wall. `DatasetScreen` still takes
`tab`/`onTabChange` like every other screen, so no host has to change; every name opens the
working copy, and `analytics` turns its wall to the Analytics view.

**Analytics measures the open version beside the occurrences behind each number**
(`screens/dataset/analytics/`). The switch is [navigation.md](ui/navigation.md#inside-a-project)'s;
the view is described in [Dataset analytics](analytics.md#the-browser-view).

**A recipe is chosen, written and edited where it is used: in a release's export.** A recipe
is a named project resource — no state, no `allowed_actions`, every write unconditional
(`docs/content/preprocessing.md`) — and it exists for an export, so it is not shelved beside
the versions. The Export section's *Recipe* is a select: *No recipe* first, then the project's
recipes by name — what one does, the model its hints came from and the export that last ran it
are its card beside the highlighted option. The "+" beside the field's label writes a new one.
Once a recipe is chosen, what it does is a line under the select, with *Edit recipe* and
*Delete* behind the "⋯" at its end (`screens/dataset/RecipeChoice.tsx`).
Writing and editing open the recipe in a modal over the page
(`screens/dataset/recipe/RecipeDialog.tsx`); a recipe saved there is the one the export runs,
and a deleted one falls back to *No recipe*. Escape, the close button or a press outside closes
it, and closing asks the modal whether its draft holds unsaved
work (`RecipeEditorHandle`, asked at that moment, never mirrored into the page) and, when it
does, asks *Discard changes to yolo-640?* first — *Keep editing* leaves everything as it was.

**The recipe editor uses one page.** The header reads *New recipe* or *Edit recipe*, with
*Name* and *Model* below it. The editable settings and preview sit side by side. Below a modal
width of 40 rem, the preview moves under the settings and both scroll together. In the wider
layout the settings pane scrolls independently, keeping the bottom bar visible. The modal is
never wider than the window less 2 rem; nothing in it ends past its right edge, no option of a
toggle group is narrower than its label, and the augmentation switches end on one edge. jsdom
cannot measure that, so `frontend/app/e2e/dataset.spec.ts` does, in Chromium at 1440 and 390 px.

The bottom bar offers *Cancel* and either *Create recipe* or *Save changes*. The save action
becomes available when the draft changes and meets validation. Enter in a field submits the
draft. Escape, the close button, *Cancel*, and a press outside the modal use the same close
flow and ask before discarding unsaved edits.

**The first problem down the page holds the save.** It is said once, beside the buttons — two
lines at most, at the buttons' height, so a problem never moves the bar — in the destructive
colour (*Width is a whole number from 32 to 8192.*); the field it is about is `aria-invalid`
and points at it (`aria-describedby`). The name comes first, then the size, then the
augmentation's bounds. What the last save was refused for is said in the same place, until the
draft changes. For a recipe an export ran, the strip has a *Used by* line — *The v0.5 YOLO11
export and 2 earlier* — read from its `used_by`, with the target's catalog label or, for an
export that named a format, the format. The export form reads the recipes again when an export
through one succeeds, so the line is current by the time the recipe is reopened. The match is
by name, so the line follows the caveats
[preprocessing.md](preprocessing.md#which-exports-ran-a-recipe) states.

**Every control that does not apply stays where it is**, dimmed and disabled on the control
itself — the size under *Original*, the variants with nothing switched on — so no browser takes
a keystroke into it.

*Name* is a mono field that says *Suggested* inside it while the name is suggested from the
choices (`yolo11-640-aug2`), until somebody types. *Model* is the Export section's grouped picker
(`patterns/ExportTargetSelect.tsx`) in its `compact` form — one line, the model's name alone —
optional, with *Any model* as the list's first option, which clears it. In that form the list's
options are the names alone too: what a model takes, and the format it writes, is a card beside
the option the pointer or the keyboard highlights. The first card waits 400 ms and the next
ones follow the highlight at once and without motion, the way tooltips do, so scanning the list
is not a flicker of cards; a screen reader hears the tasks with the option, and one Escape
closes the list, card and all. What the chosen model takes and how it trains — *classify ·
detect · segment*, then *Letterboxes to 640 on its own.* when `trainer_resizes` is set, else
*Trains with letterbox at 640.*, or the format it writes — is behind an info glyph beside the
*Model* label; the card's title is the tasks, not the name, because the select already shows
the name. A new recipe starts from the model the project last exported a recipe with, when there
is one. Choosing a model preselects the size from its hints — `recommended_strategy` as the fit
and `recommended_size` in the width and height. The hints are read off the wire; nothing in the
browser computes a size. **Changing the model rewrites the suggestion only for fields nobody has
typed in**, so a size chosen on purpose survives a change of model (`recipeDraft.ts`,
`touched`).

**The controls.** *Resize* (every image, every fold) is the fit as five cards that draw what
they do (`FitArt`, `art.tsx`) — a wide photograph meeting the frame of the size below, shrunk
with the rest hatched as padding for Letterbox, bent to fill it for Stretch, grown past the frame
for Fill, drawn well past it on every side at its own size for Crop, unframed for Original. They
are one toggle group — radios, arrow keys between them — five to a row, or three where the
column is narrow. What the chosen fit does is behind the info glyph beside *Fit* and is the
group's description for a screen reader; the two cropping fits' lines say that labels cut
mostly away are dropped. Under it, the width and height as numeric fields in pixels and the
common sizes (320 to 1280) as a second toggle group. The pad is not asked: a letterbox or a crop
keeps the grey the recipe has (114 for a new one). *Augment* (training images only) is **one row
per operation the server's catalog lists** (`GET /augmentation-operations`, read once a session),
in its order — today *Flip*, *Brightness* (brightness and contrast) and *Rotate* (quarter turns) —
each its lucide icon, its name, an info glyph and **its switch at the row's end**, so what is on
reads down one edge. The client keeps only words per op (`recipe/words.ts`); what the op does to
labels and its family are the catalog's, and an op the client has no words for still gets a
row, under its own id, with an icon by its family and an info card without a drawing. What a step
does is said once, in its info card (`ArtTip`): it draws it — original → result, brightness as
one darker and one lighter result as far apart as its amount — titles it with the answer
(*Mirrors left to right*), says the rest in a line and, under it, the family and the registered
version; a screen reader hears the same words as the switch's description. A step's parameters
are drawn from what its registered version declares and open inside its row while the switch is
on (by height, 220 ms, strong ease-out, and shut back): a slider for a number bounded on both
sides, its open lower bound one step in, with its value in a chip at the row's end (Brightness's
amount reads ±5 to ±50 %); a numeric field for a number that is not; a switch for a flag. A
parameter the operation never reads (`inert`, as Flip's and Rotate's amount are) is not drawn.
A step keeps the version and params it was stored with, so a recipe opened and saved without an
edit sends back what it was. **With a release and a model, an operation the resolver refuses
there stays on the page, dimmed, with the resolver's reason under it** — one plain sentence per
reason code, naming the geometry and the classes it is about (three, then *+N more*), and the
resolver's own sentence for a code the client has no words for — and its switch disabled
while off (one already on can still be switched off); a condition the resolver attaches is a
warning glyph beside the name. The state is never colour alone: the reason is text in the row,
and the switch's description carries it (or the condition), so a screen reader hears why with
the switch. A disabled switch leaves the tab order, so the keyboard passes over it. The verdicts are the server's
(`POST /releases/{id}/recipe-assessment`, one ask with every operation on for the rows that are off,
and the draft's own for the rows that are on), asked again when the model changes; the client
judges none. The model is the recipe's own, else the one the export has chosen. Last, the variants per training
image, a choice of one to eight, with an info glyph whose card draws the three splits, the
training one's stack growing by a card per variant, and says variants are written for the
training split only. Switching the first augmentation on sets one variant and switching the
last off clears it, which are the spec's own two cross-field rules; every other bound of the
request body is said beside the save and holds it. Those are the body's shape, not a kernel rule
the client is mirroring: the server still answers 422 to a body the form did not build.

**A preset and a balance.** Above the fit, *Start from a preset* is a select over the server's
preset catalog (`GET /recipe-presets`, read once a session; absent until it loads, and a failed
read costs nothing else): each option is the preset's title, what it does and the tasks it suits.
Nothing applies until one is chosen; choosing one replaces the draft's augmentations and variants
with the preset's and keeps the name, the model, the resize and the balance, and the line under
the select then says the draft started from it and is the person's to edit and save. Below the
augmentations, *Balance* (training images only) is a toggle group, *Off* by default - balancing is
never automatic - then *Uniform* and *Class targets*. *Class targets* lists the classes of the
release's schema version (else the project's newest), each with a numeric target where a blank
field names no target, and either policy takes an optional *Max variants*. A rule the request
body would break - balancing without an augmentation, no class target, a number below 1 - is said
beside the save and holds it (`recipeDraft.ts`), and a recipe stored with a balance reads back
into the same fields.

**What they make.** The right pane is a preview and, when the dialog was opened from a release's
export, the counts for that release. The preview is the server's own render
(`POST /projects/{id}/preprocessing-preview`) of the release's first training image through the
draft, asked for once the draft has been still for 300 ms, with *Original* and *Variant 1…n* to
choose between while variants are on, and *Image 1…4* when the release has more than one training
image. Each image and variant is one of the export's own seeds: *As exported* shows variant `k` of
that image exactly as the export draws it, with its sampled values per step, the labels a step cut
away, cut down or hid, and a muted key (`recipe … · image … · variant k`) that matches the plan
the export report records. *Full strength* shows every step at its declared strength and says it
is an illustration no export writes. A picture shrunk to the 512-pixel cap says the size it is
shown at and the size the export writes, and a draft the chosen model's export would refuse says
so beside the picture. It is optional: with no release, a release without a
split, a draft that cannot be sent yet, or a render the server refused, the pane draws the fit
instead — the option under the pointer or focus before it is chosen — on a stage whose caption
is what the drawn fit does, says a refusal quietly in muted prose, and the save is never held by
it. The picture is one asset of the project through the recipe alone; the counts are the export,
after its format narrows what it carries. The counts — *For v1.0 · YOLO11* — are the server's
recipe assessment of the settled draft for that model (`POST /releases/{id}/recipe-assessment`):
training images, the variants added, validation and test said to be unchanged, the images
written, and the labels a cropping resize drops or clips when it does. A release without a split
gives one count, said as such; a draft an export would refuse says that refusal in prose instead
of counts. With no model, here or in the export, the pane asks for one rather than guess what a
format writes. For a balancing draft the counts are followed by what the balance plans - *N variants
for M train images* and a table of each class's training labels before and after, with its
target - whether or not the export would refuse; a class with a target and no training label says
*no train label to copy*, and one the plan leaves short says *below target*. A class can rise
without a target, because a variant copies every label on its image. Opened without a release, the pane shows only the drawing. The recipe stays the
project's either way.

Saving is a create for a new recipe and a whole-replace `PUT` at the stored name for one that
exists; `PREPROCESSING_RECIPE_NAME_TAKEN` and every other refusal render through the
vocabulary beside the save. Success is a view of its own — *yolo-640 is ready*, or *Changes to yolo-640 are saved*,
with what the recipe does — with *Done* and *Keep editing*. Delete asks first — the recipe
alone goes, and an export already run keeps its own copy; a refusal such as
`PREPROCESSING_RECIPE_NOT_FOUND` is prose in the dialog. The export sends the chosen name as
`recipe=`, and nothing for *No recipe*; a recipes read that failed is said, and the export
runs without one. The two 409s an export can answer —
`AUGMENTATION_REQUIRES_SPLIT`, `PREPROCESSING_STEP_UNSUPPORTED_GEOMETRY` — are refusals, never
consents: prose with the remedy, and no checkbox.

**The trunk is a grid of pictures, looked at one at a time.** Every promoted asset is a
tile — the picture, with how many labels it carries and its frame number over its foot, both
read off the listing itself — forty-eight to a page, in promotion order. The grid is a listbox,
as the Images sheet is: a press selects a tile, the arrows move the selection by tile and by
row (turning the page at its edge), Enter puts the image in focus and Escape steps back. On a
button in the detail, Enter presses that button. The
selected image opens beside the wall **in the Assets section's own detail**
(`screens/images/ImageDetail.tsx`) — the same well, header, arrows and focus mode, so a
picture reads the same wherever it is opened — with what only a member has coming in through
its two openings (`screens/dataset/Member.tsx`): its labels drawn over the picture in the
annotator's own shapes and colours, exactly in the picture's frame, with *Hide* and *Show*;
and under the picture's own facts, what is on it counted by class, its provenance — who made
the labels and which models — and the releases that hold it. The labels are read through the
dataset (`GET /datasets/{id}/assets/{asset_id}/annotations`) and not through a job, because a
trunk member carries no job id and a label outlives the work that produced it. It is a viewer:
the one write it offers is the removal — in the working copy only, since a release holds what
it froze — through a confirmation, because correcting a label is a correction batch's job.

**Verification is on demand.** `verify` re-reads and re-hashes every blob the
manifest names - `BlobStore.exists` is `is_file()` on a path *named by* the hash and
proves nothing - so it is not something to run because a list rendered. A broken
manifest is reported on its own: the service stops with `checked: 0`, so every other
number would be about a document that is not the one its hash names.

**A release the active schema no longer describes is refused with its classes.** Publishing
revalidates every trunk annotation against the active schema, and the 409
`RELEASE_CONTENT_WOULD_VIOLATE_SCHEMA` carries the per-class counts in `detail.blockers` — the
same `ClassCount` shape the schema editor's orphan dialog reads. The publish dialog renders
them under the sentence, one line per class, and says what to do: correct those labels in a
new batch, remove the frames, or publish a version that describes the classes again.

**The split's fractions are compared the kernel's way.** `0.7 + 0.15 + 0.15` is not
`1.0` in binary floating point, and the kernel uses `math.isclose(abs_tol=1e-9)`; a
stricter check in the browser would refuse a recipe the API accepts.

**`allow_lossy` is the third gate word**, and this is where it lives. `confirm=`
guards destroying data, `allow_destructive=` guards narrowing a contract, and this
one guards emitting an **incomplete copy of something that stays intact**. The
kernel never catches the three together and neither does the UI: three dialogs,
three questions.

**An export is addressed to a target model, never to a format.** The section's first control
is *Model*: the catalog `GET /export-targets` answers, grouped under *Ultralytics YOLO*,
*Community YOLO* and *Other formats*, the options names alone at the app's control size, and
what each model takes — the tasks it accepts or, for a format with no task vocabulary, the
geometries it carries — a card beside the one highlighted. The choice is sent as `target=`; the format it resolves to is the server's to
work out. A family the build has no heading
for lands under *Other formats* rather than out of the list.

Once a model is chosen, the section reads `GET /releases/{id}/export-compatibility` for the
model and recipe the export would send, and lists its `format_notes` under *Notes*, in the
server's own sentences. They ask for nothing and block nothing: with no notes, while the check
runs, or when it fails, the section is absent and the export works the same.

The check decides nothing about consent, which is attempt-shaped: attempt → read
`LOSSY_EXPORT_NOT_CONSENTED` off the 409 → ask → retry with the flag. The 409 carries the
compatibility report as `detail.compatibility`, judged for the chosen target, and the
consent banner reads it twice over: one sentence naming the target, what it accepts and
how much of this release it would drop or degrade — *YOLOv10 accepts boxes only — 1,204
polygons would be dropped.* — followed by the assets left out whole, which no class row
counts: one sentence per modality the format cannot write (`dropped_modalities`) and one
for the untagged (`untagged_assets`) — *12 assets carry no tag and would be left out.*
The question takes focus and scrolls into view. The classes lost follow the
button, folded past three rows or with augmentations. `FormatOut.lossy`, read through the target's format, makes
the question predictable in advance, because lossiness is declared by the **format** — a
bbox-only format loses a polygon whether or not today's dataset holds one.

### Downloads, and the fourth instance of one finding

`<a href download>` sends no `Authorization` header, exactly as `<img src>` does not.
So an export archive and a manifest are fetched through the typed client and saved
with `saveBlob`: an object URL, an anchor, `a.click()`, and a revoke on the next
tick. `a.click()` rather than a synthesised event - a `MouseEvent` built in script is
not user activation, and a browser may refuse the download outright.

### The annotation page

Where M4's engine meets M3's API. Three findings shaped it.

**`next_pending_assets` is a work queue, not a navigator.** The obvious way to
build `‹ filename n/m ›` is `GET /jobs/{id}/next?n=<count>`; it is wrong, because
that route hands out **pending** assets, so the list shrinks as the user works,
`n/m` counts down under them, and an asset already annotated cannot be navigated
back to. The stable list is the batch's asset listing narrowed to this job with
`job=` and paged until `total` is reached, so every frame can be opened whatever the
size of the batch; `BatchAssetOut` carries the `progress` a navigator needs. A listing
that ends before `total`, or that holds no frame to open, is an error with **Retry**,
never a loading state that does not end.

**The schema is the batch's pinned version, never the project's active one.**
Approval pins the active version, and it moves only through an explicit `repin`. An
annotator judged against a newer schema would offer classes the API then refuses, and
the refusal would be correct while the screen looked broken. The page walks job → batch
→ *that version*.

**Saving is a diff against what the server holds, and the answer is kept.** The
annotator mints client-side ids and the kernel mints its own (#40 declined a
`rebaseAnnotationId` for this reason). A save computes created / updated / deleted
against the page's record of the server and sends up to three calls - deletes, then
updates, then creates - each all-or-nothing on its own.
The kernel answers each with the rows it stored, in the order they were sent, and that
answer becomes the page's record (`settledSave`): the stored rows, and which local id the
server knows by which of its own. **The document itself is never rewritten by a save** -
the next plan reads a shape created here through that map, so it addresses the server's
id while the shape, its undo history and its selection keep their own.

#### Saving

**The page saves on its own.** Once the document has been still for 1.2s, whatever
differs from the server is sent. Navigating saves first and at once - `‹`, Next, the
gallery, back and the review's moves all wait for it - and `⌘S` saves now. There is no
Save button: the bar's save state says where the work is (`Edited`, `Saving`, `All saved`, or
`Not saved` after a refusal), and the refusal itself is a sentence in the stage's notice
column. A read-only frame never saves; no dirty state is possible there.

This replaces a documented *no autosave* policy, whose three reasons each have an answer
now rather than being waved away:

1. **A save used to be followed by a rebuild.** The page refetched after every save to
   learn the kernel's ids and rebuilt the document from the answer - so a timed save would
   have rebuilt it under the cursor, dropped a drag, taken back anything drawn while the
   save was out, and emptied the undo history every few seconds. Now one `FrameSession`
   per open frame (`frameSession.ts`) builds the document **once**, from the first read,
   and keeps the kernel's own answer to each save as its record of the server. A later
   read is taken in only when it arrives while there is nothing to take back - no unsaved
   work, no save out, nothing in progress on the canvas - which is also how a stale cached
   read is corrected when a frame is reopened. A read that arrives while somebody is
   working is left: what the page writes is a diff against what it knows the server holds,
   so a row somebody else added is never deleted from here.
2. **Every call is all-or-nothing, and a refusal names an index.** So an autosave never
   fires mid-gesture - not during a drag, not while a polygon's points are being placed
   (the canvas reports a gesture in flight, `onGestureChange`), not while a suggestion
   waits to be accepted - and saves go one at a time, each planned against what the one
   before it left. A refused autosave is **not retried on a timer**: it waits for the
   document to change, so the refusal on screen is about the work just done, once.
3. **"I forgot" and "I closed the tab"** are still covered as they were: navigating saves
   first, and the `beforeunload` guard holds the tab while anything is unsaved *or a save
   is still out*.

**The record follows each call, not the save** (`useFrameSave`). When a later call fails,
the earlier ones are already recorded, so the next save sends only what is still missing,
and undoing a deletion that landed stores the label again. A call that failed may still
have been applied, if only its reply was lost: until the page has read the frame's
annotations again the frame counts as unsaved, and the next save starts with that read. A deletion or an
update refused with `ANNOTATION_NOT_FOUND`, because another client already deleted a label in it, is
settled by the same read, and the save goes on with the rest. A background reload that fails
never replaces the open editor, since it may hold that unsaved work.

**A label edited here and deleted elsewhere is a question, never a guess.** Storing it again
unasked would undo somebody else's deletion, and dropping it would lose the edit. So the rest of
the frame saves, the label stays drawn and out of every save, and a notice names it as the
panel does (`crate 1`) and offers two answers: *Drop it*, which removes it as one undoable step (undo asks again), and *Store it
again*, which saves the edited label as a new one. Until then the bar reads `Not saved`, and
nothing that saves first moves on: not another frame, the gallery, back, or a review move.
*Finish job* saves first and waits too. One answer covers every such label on the frame.

#### Review is a flow, not an API-only edge

`annotated → review_pending → accepted | annotated` are three legal edges of
`ASSET_PROGRESS_TRANSITIONS`, and until now the browser offered **none** of them.
The "In review" state could only be populated through the API or MCP,
and `accepted` - the one state that records that a human checked the work - was
unreachable by any sequence of clicks.

The annotator's job review carries all three, as moves on a frame's tile, each drawn from the
frame's own `allowed_actions` (the editor's bar and header carry none):

- **Submit for review** on an `annotated` frame (`submit_for_review`);
- **Return to annotator** on one in review (`return_to_annotator`) - named for the
  act rather than for the edge it rides, the same call `capabilities.py` makes:
  "back to annotated" describes the table, "return to annotator" describes what is
  being done;
- **Accept** on one in review (`accept`), which is the only origin that edge has.
  Offering Accept on an `annotated` frame - which the editor's bar used to do - was
  offering a refusal, and a silent one.

**There is one screen, not two.** Which controls appear is the frame's state, so
the annotator and the reviewer are the same page wearing what it is looking at.
That is deliberate: the product has no annotator identity to assign work to, so
"reviewer" is something somebody is *doing* rather than somebody they *are*.

A frame out for review is **not writable** - `review_pending` is outside
`WRITABLE_PROGRESS` - so the page is read-only and its banner names the control
that undoes that, which is on the same toolbar. `accepted` has no exit at all,
which is why correcting accepted work needs a correction batch rather than a
progress move, and the banner says that instead.

**The job's progress reads *settled* frames, not the `annotated` count** - the total
less `outstandingWork`, which is `SETTLED_PROGRESS`'s complement. A readout that counted
only `annotated` goes *backwards* when a frame is accepted, which is the one thing a
progress readout must never do. It had that
bug, and it never bit because nothing could produce `accepted`; the real-server
cycle run caught it the moment the review moves landed, at 3 of 3 becoming 2 of 3.
A model's unreviewed guess is excluded from the count the same way `unannotated`
is, for the same reason: nobody has made a decision about the frame yet - and so is a
frame waiting on a review, which is still work somebody owes it.

#### Read-only is a mode, not an accident

The annotator opens as a **viewer** whenever the frame it is showing does not
declare `annotate` - which the kernel derives from all three dimensions at once:
the batch must be `in_annotation`, the job must be in `OPEN_JOB_STATES`, *and*
the frame's progress must be in `WRITABLE_PROGRESS`. One question, three causes.

**And it is a transition, not only a way to open** (#439). Pressing `Finish job`
closes the job under a window that is already open, so the workspace flips to the
viewer *in place* - same page, no navigation, no reload, on every frame of the
job rather than the last one. Nothing on the page computes that: the mutation
invalidates the frames' declarations and the wire's answer has moved, because
`asset_actions` reads the job's state. Before #439 it did not move, and the page
stayed a live editor over work it had just been told was over.

Before this it had no such notion. `batchState` reached the page and was consumed
only by the two auto-start effects, so a `completed` batch opened a fully live
editor: the canvas drew, the palette armed tools, the panel deleted objects, and
the first Save rendered `BATCH_NOT_IN_ANNOTATION` as a raw badge - with navigation
blocked while dirty, because moving between frames commits first. The only way out
was to undo your own work.

What a viewer looks like:

- a banner at the top saying it is viewing only, and **why**. A closed batch and a
  settled frame are different causes with different remedies, so they get different
  sentences; the closed-batch one names the correction batch, because forward-only
  correction is the answer to "then how do I fix this".
- `readOnly` on `AnnotatorCanvas` itself, which is where the guarantee has to live:
  pointer input goes straight into the interaction machine, so a greyed-out toolbar
  would still let a drag draw a box. A **primary press does nothing at all** and a
  keystroke runs only if it resolves to a *host* action. Panning, the wheel zoom,
  `mod+0`, hover and the cursor all stay live - a read-only mode you cannot move
  around in is a screenshot.
- the tool palette hidden outright (every control on it picks a drawing tool), and
  the side panel's writes gone: no delete, no class reassignment, no tag toggle.
  **Visibility toggles stay**, because hiding is a view decision the document has no
  field for.
- Save, Skip and Accept disabled, each from its own declaration rather than from the
  mode.

The batch's panel says the same thing one screen earlier: a job that is finished reads
*Done* rather than offering *Open* into the editor.

**Viewing never starts a batch.** A tile of an `approved` batch opens the frame or scan
read-only - nothing in that batch declares `annotate` - and the page sends no transition on
mount. The banner carries **Start annotating** while the batch declares `start`: it sends
`POST /batches/{id}/start`, and once the re-read job declares `start` the page takes the job
(`POST /jobs/{id}/start`) and becomes the editor in place, with no reload. A refused start is
said in the editor's notice column and the page stays a viewer. If the batch was started
elsewhere first, the `INVALID_TRANSITION` is not said: the page re-reads both the batch and the
job, so the job is taken just as it would have been. Inside a batch that is
already `in_annotation`, opening a `pending` job still takes it, as before.

#### Adding a class where the pin cannot move

The add-class chain used to be save → publish → re-pin, running the third step
unconditionally. `REPINNABLE_STATES` excludes `completed`, so on a settled batch the
version published and the pin then refused: a new version in the project, a batch
still judged against the old one, and an error about a step nobody asked for.

Publishing an additive version now moves every open batch's pin inside the kernel's
own transaction, so a completed batch simply is not one of them - there is no
second request left to refuse. What remains is **saying so before the press**: the
page reads the batch's `repin` declaration before anything is published; when it is
absent the dialog says the batch will keep its current version - and that the
version is still published, and that a correction batch approved from now on will
pin to it - and the button reads **Publish without re-pinning**. Two acts, two
words, and the user reads which one they are about to perform instead of learning
it from a refusal.

#### Reversing a skip is an action, never a side effect of drawing

`progress_after_annotating` never moves an asset to or from `skipped`, because
that is a person's decision and drawing a box does not contradict a decision.
That rule is right, and until #187 the browser simply never offered the one exit
`ASSET_PROGRESS_TRANSITIONS` allows - so a user could label a skipped asset, watch
the save succeed, and lose the work at promotion, since `PROMOTABLE_PROGRESS`
excludes `skipped`.

**The kernel now refuses that write outright**, so the silent loss is unreachable
rather than merely un-offered: `WRITABLE_PROGRESS` gates all three annotation
writes and a skipped asset answers `AssetNotWritable` (409 `ASSET_NOT_WRITABLE`);
see [jobs.md](jobs.md). Everything below still stands and is now the *good*
path rather than the only guard: Include again first, then label. The batch asset's
`allowed_actions` declares `annotate` exactly when the write will be accepted, so
the page reads that rather than deriving it.

The page closes that with the **explicit** move rather than an implicit one. The
asset's own progress is the first line of its information card, and an excluded (skipped) asset's notice
carries **Include again**, which sends `unannotated` and stays on the asset - reversing does
not advance, because you have just come back to it. Excluding happens in the job's review,
where it does not advance either: a frame is excluded while its neighbours are in view. Automatic-on-save was rejected: it would overwrite a recorded decision without
asking, and a decision is somebody's action here the same way `confirm=`,
`allow_destructive=` and `allow_lossy` are one layer down. A prompt was rejected too:
a modal in the middle of the annotation loop interrupts the one gesture the page
exists for, and it leaves a user who only wants to include the frame again with nothing to press.
What the automatic reading was right about is that `Save` must never look inert; it
does not, because a notice beside the canvas says why the counter stayed put.

#### `?` opens a sheet built from the binding table, not from a copy of it

The page used to pass `onHostAction={(name) => name === TOGGLE_HELP}`. Returning `true`
means *the host handled this action*, so pressing `?` - a real binding in
`core/input/bindings.ts` - was consumed and then discarded: the user got nothing, and
the engine had been told the request was served, so nothing else could pick it up
(#189). An unhandled host action now returns `false`, which is what that value is for.

`ShortcutSheet` takes a `Registry` and renders whatever is in it. It is the same map
the canvas resolves keystrokes against, because both call **`defaultRegistry(schema,
overrides)`** - one exported spelling of the fold, added so the two callers cannot
drift. Delete a binding and a row disappears; add a class to the schema and a digit
appears. Both are mutation-tested, which is the check v1's hand-written
`HelpModal.tsx` never had.

The English is not derived: an action's `kind` is a discriminant, so a
`Record<ActionKind, …>` turns one into a sentence, and an eleventh action kind fails to
compile rather than rendering a blank row. Host actions stay open - core enumerates no
capability - so an unknown name renders as itself. `mod+c` / `mod+v` were listed as
**deliberately unbound** until #123 claimed them; they are ordinary rows now, and the
slot that held the note carries the fact that became the surprising one - inside a text
field the two chords are still the browser's.

**Accept** calls the existing progress endpoint with `accepted`, and is enabled only
where `ASSET_PROGRESS_TRANSITIONS` allows the move - offering it on an untouched
asset would be offering a refusal. It is **not** loosened to cover a skipped asset:
the way to reach `annotated` from `skipped` is to include the frame again and annotate, which is
what the machine says. The zoom `−`/`%`/`+` and fit drive
`AnnotatorCanvas`'s new `viewRef` handle, whose `fit` is the same implementation
`mod+0` reaches, which is why that chord stays intercepted rather than forwarded.
The version dropdown and Merge that the original reference design draws are **not on the bar**. The
branch-and-merge model behind them was settled on 2026-08-10 as superseded by the
batch, review and release model the product already has (cf. #127), and until
2026-08-05 they rendered disabled to keep the bar the shape the design shows. That
is the one case disabled-with-reason cannot serve - the reason would be "this
feature does not exist", which says nothing about what would enable the control -
so they were removed.

#### The tool strip, and the geometries with no tool behind them

The strip lists `select` plus one button per distinct **drawable** geometry the
schema declares, built from `drawableGeometry`. A `classification_tag` gets no
button and never will: there is nothing to draw, because the label is about the
whole image, and the Labels tab is where it is toggled.

**Six tools**: box, rotated box (#1160), polygon, polyline, the mask brush and the keypoints tool. `polyline` spent one release
as this section's worked example of declared-but-not-drawable - #223 shipped the
geometry end to end and stopped short of the tool - and it is a live button now.

The rule that example demonstrated is kept as a mechanism, and `PENDING_TOOLS` holds it
(empty now, since `mask` and `keypoints` both have a tool): **a geometry listed there that a schema
declares gets a disabled button carrying the reason**, placed after every usable tool, never a gap. A missing
control would say "this schema has no lanes", which is false, and it is exactly the
ambiguity `ui-capabilities` forbids: absent and not-yet-available look identical and
only one of them is true. A class declaring `polyline_3d` or `cuboid_3d` gets **no** button on
an image - those two are drawn on a scan, in its own
[editor](ui/annotator.md#editing-cuboids-and-polylines-on-a-scan), and drawn read-only
on an image (see [below](#3d-labels-are-drawn-not-edited)).

When a button is disabled it uses **`aria-disabled`, never the native `disabled`
attribute**. A disabled `<button>` receives no pointer events, so the tooltip would
never open - and a disabled-with-reason control whose reason cannot be read is a
bare disabled control. The press is refused in the handler instead, because
activating a class whose tool does not exist would leave `toolFor` answering
`select` with that class held: a canvas whose primary gesture is inert, which is the
bug #198 fixed.

Two things follow that are worth stating so they are not "fixed": a lane is **not
selectable from the canvas** (`geometryContains` refuses an open path - hitting one
is distance-to-segment with a zoom-independent tolerance, and it is only worth
solving beside the tool that edits the result), and it is **not draggable**. The
object list is how a lane is selected, which is a real affordance rather than a gap.

#### Suggesting a shape from a click

The sparkles button - hotkey `S` - arms the **suggest tool**: click the thing you
want and a segmentation model proposes its shape, which you can then adjust
before accepting. It answers from one of two places - a model connection on the
server, or a model running in this browser - and the tool's bar, the row above the
picture, carries that choice along with everything else the tool says.
Through a connection it is `POST /inference/suggest`
(`docs/content/inference.md`).

**It runs through a connection that can answer a click**, which is a narrower set
than "the ones that are ready": only those declaring `point_suggest`. A workspace
whose only downloaded model answers text prompts gets a bar saying so, and no
request is sent - the server would refuse each one truthfully, which is a correct
answer to a question the editor should not have asked. The bar tells that case
apart from having nothing configured and from having nothing downloaded, because
each is a different thing to go and do.

Where more than one model can answer, the bar carries the **model list**: a
searchable list grouped by what each model is asked - *Click to outline* for the
connections a click can go through, *Detect all* for the detectors - with the
highlighted model's card beside it (what it is, what it draws, where it runs, which
weights, where they come from), following ↑/↓. A pick is that ask's alone: choosing
a detector changes what *Detect all* asks, never what a click goes through. Only
models that are ready, answer one of the two asks and draw a shape the held class
holds are listed; the rest are counted - *N not listed* - with an ⓘ saying why and
*Manage models* beside it. Both choices are remembered **per project** - a
preference about this browser, so it survives leaving the editor and does not
become a workspace setting that everybody annotating shares; one that is gone or no
longer fits falls back to the first that does. With one model there is no control
at all, only the name of what is answering. The list - like where it runs and the
shape - is drawn only while nothing is pending: changing which model answers while
a proposal is on screen would leave a shape nothing in the bar explains. While a
request is out, the model's name stays in the bar as plain text.

**Backend, or Browser.** The bar's first control, an icon opening a short list, is where a
click goes. **Backend** is the connection described above. **Browser** runs a smaller segmentation model
in this browser, which answers without the picture or the click leaving the machine
and without a connection being configured at all - useful where the workspace has no
model that can answer a click, or where the server is slow to reach.

It has to be downloaded first, and the bar says so: `Download` with its size, about
41 MB, on an explicit press, never on its own. Before that press the bar names the
model's download size on the button, and its license and upstream source behind the ⓘ
and in the small menu on the model's name. Verified weights are stored in this browser and normally
survive a reload; the browser can still evict its storage, and a removed or evicted
model can be downloaded again. If storage is unavailable, a verified download may be
ready for the current session without being described as installed.

Opening the app, arming Suggest, or choosing **Browser** never downloads missing
weights. A stored choice for a known model remains selected and shows the Download
action when that model is not installed. An installed model is loaded only when the
suggestion surface needs it, and loading from browser storage does not fetch the model
again. **Remove from this browser**, in the model's menu, releases the running model and removes its stored
weights. The model source receives artifact requests during an explicit download, but
the image and points being annotated remain local during browser inference. Self-hosted
deployments can replace the public model source with `VITE_MODEL_CDN_BASE_URL`.

**Alt-click needs Backend.** The model running here takes only points that are *on*
the object; a point marking something that is not part of it is refused rather than
answered with something that is not an exclusion. Switch to Backend to refine that
way. Everything else - the first click, refining with more points, the tolerance,
`↵` and `Esc` - works the same on both.

The gesture:

| Press | What it does |
| --- | --- |
| left-click | adds a point on the object, and asks again |
| alt-click | adds a point that is **not** on the object, and asks again |
| `↵` | accepts the proposal as an annotation |
| `[` / `]` | coarser or finer - doubles or halves the tolerance, without opening anything |
| `Esc` | clears the points; then puts the tool away |

Every click sends **all** the points placed so far - the route is stateless - and
the answer replaces the preview. The first click on a frame is the slow one,
because the model reads the whole image once; refining after it is quick.

**A wait is shown over what the model is reading.** On the same frame the request
leaves, a band of light sweeps a region of the picture - a neighbourhood of the
click, the shape already proposed when refining, the whole frame for *Detect all* -
and a chip beside it - placed where it covers no shape's name tag and no bar on the
picture - says `Looking at that…` (`Detecting every “car”…` for a
detection). Past a second and a half - long enough that this is plausibly the first
click on the frame - the chip says `Still looking…` and why that one is slow, and an
ⓘ in the bar says the same. The bar keeps a small spinner and the answering model's
name; the phrase is still its live status, so a screen reader hears it once. Under
reduced motion the region holds still and the words stay.

Nothing appears at the cursor. A ring at the click point and a busy cursor used to,
and both were taken away: sitting beside the pointer, they read as the machine
having seized rather than as work in progress. The sweep covers the region being
read rather than marking the hand, and it takes no clicks.

Refining while an answer is still out is fine and is the ordinary way to work: the
shape already on screen stays drawn, so you keep the best answer so far while the
next one is fetched. The sweep reads that shape's box for the duration,
and the proposal's own Accept refuses its press (*Waiting for the model…*) until
the newer shape arrives. `Esc` takes the
whole thing back at once. A refusal replaces it with `Suggestion refused`, and the
server's own words - which carry the remedy - are the ⓘ's card, verbatim, and the
button's description for a screen reader; so nothing is ever left saying a request is
out when it is over.

**The proposal is not an annotation until it is accepted.** It is drawn faintly
with a dashed outline - solid is what an accepted annotation gets - carries a tag
with ✦, its class and the model's confidence on its corner, and is in neither the
document nor the undo history. Its decisions ride it: a small bar over it holds the
confidence, **Accept** (`↵`) and **Discard** (`Esc`), as icon buttons. `Esc` is its undo. Switching class, switching frames or leaving the
page discards it, and nothing is written.

**Its vertices are drawn the whole time it is up**, which is what makes the tolerance
setting something you can see rather than a number that changes. A committed shape
shows its vertices only while it is selected; a proposal is not selected and shows
them anyway, because choosing how far the polygon may drift from the mask is
exactly a question about where the points are.

**The shape can be adjusted before it is accepted**, from **Detail** in the same
bar - a chip, `Detail · 23 pts`, saying what the outline costs, that opens a small
card under it rather than a panel over the picture.

One setting, and whether it appears is the server's answer rather than the
editor's guess (`docs/content/inference.md`). The card names the count and the
tolerance (`23 points · 2.0 px`), previews the outline's points, and holds a
stepped slider from *Coarse* to *Fine* with a tick at each stop. The stops are the
editor's own doubling ladder over the tolerance - `16` px down to `0.25` px,
defaulting to `1.0` - the same stops `[` (doubles it) and `]` (halves it) walk
from the keyboard without opening anything, so the chip and the thumb follow every
bracket press. Either way it costs no request at all: the answer carried the
outline it was reduced from, and the editor re-simplifies it here, so the shape,
its vertices, the chip's count and the preview move together. On a small object a
coarse tolerance can leave nothing to show; step finer and the shape comes back.

Closing the card gives the canvas its keyboard back when the pointer opened it, and
none of the bar's buttons takes the focus on press, so `[`, `]`, `Esc` and `↵` keep
working. Opened from the keyboard, the card returns focus to the chip.

On a class that stores a box Detail does not appear at all, because the
tolerance changes an outline and a box has none. The editor does not know that;
the answer says so, by naming no settings.

**Two settings were here and are not.** Closing the gaps in the mask and proposing
every separate piece are still done, at fixed defaults. As controls they did
nothing to an ordinary clean mask - every position gave the same shape - and each
touch of one re-ran the model to produce it.

**Adjusting into nothing says so and leaves the controls up.** A setting can
empty the proposal - every piece too small, or an outline reduced past being a
shape - and when it does, the bar says what happened and every control stays
where it was, so the way back is the way you came. The preview never simply
vanishes.

**A click proposes one shape.** A mask that comes back in several pieces is one
object seen around an occlusion, not several objects, so a point answer never
splits into several proposals. For a polygon, one click outlines the piece under
it; click the other pieces too, and one outline covers them all, unless they are
far apart or a piece you did not click is in the way.

**Detect all proposes every instance, and you choose which to keep.** Beside the
state, *Detect all* asks a text-detection model connection - one declaring
`text_detect` - for every instance of the held class on this image, by the
class's name (`POST /inference/detect`, `docs/content/inference.md`). It runs on
Backend only: there is no detector in the browser, so in the browser the button is
not there, and nothing asked there is ever sent to the server instead. Where
several detectors fit, it asks the one picked in the model list. Without a ready
detection connection that draws a shape the class holds, the button is disabled,
says why in a few words beside it, and its description says which is missing. A
box-only model answers boxes, even for a class that also takes polygons.
*Confidence* beside it is the lowest score a candidate may have.

Every candidate not already labeled starts chosen, each with its own confidence, and the bar's state
reads as one count, `N of M chosen`, a button that opens the list of candidates.
While several are up, a small queue bar at the top of the picture shows ✦ and the
count chosen of found, with **Accept the chosen** (`↵`) and **Discard all** (`Esc`);
a review bar rides the candidate in focus with its confidence, **Include / Leave
out** and **Next**. Click a candidate on the picture, use its review bar, or untick
it in the list, to leave it out; it stays on screen so it can be taken back, drawn
as excluded - a dotted outline, a white and class-colour hatch instead of its fill,
the whole shape at half strength with muted vertices, and `left out` on its tag. In
a detection a click only chooses (and moves the review bar there): a click on no
candidate places no point. The queue's Accept names how many it will write; with
none chosen it refuses its press and says why, the count's place in the bar says
it too (`Choose a candidate to accept`, or `None chosen` where the bar is narrow),
and `↵` writes nothing and does not move to the next frame - nor does `↵` while an
answer is still out. `Esc` discards every candidate. A
detection carries no outline to reduce, so Detail does not appear for it.

**Accepting is one action and one undo.** `Accept` writes the chosen shapes and a
single `mod+z` takes all of them back; `mod+shift+z` brings all of them back. The
ones left out go with the proposal and are never written. Changing class or frame
while candidates are up, or while the answer is out, discards them and writes
nothing.

**The tool stays armed while you change class.** Arming it is a decision about how
to work, and picking the class to work on is the next thing you do - so a class
switch ends the proposal on screen and not the tool. The next click asks under the
new class, in its geometry and its colour. Only pressing the button again, or
moving to another frame, puts the tool away.

Land on a class that can hold no proposal - a tag, a lane - and the tool **parks**
rather than switching itself off: the button dims and says why, the bar says what
to pick, and the canvas goes back to drawing that class normally. Choose a box or a
polygon class again and the tool carries on, with nothing to press.

Accepting creates ordinary annotations, in one undo step, carrying
`provenance: model`, the `model_ref` the answer named and its `confidence` - the
same write path a hand-drawn shape takes, so the same schema rules apply and the
frame settles the same way.

**The tool is offered only for a class that can hold the answer.** The proposal
comes back as a polygon for a polygon class and as the shape's bounding box for a
box class; for a class that holds both, a Box / Polygon list after the class in
the bar says which a click asks for - the same preference the tool strip and the
class row's shape chips write. A schema whose classes are tag-only or lane-only gets no button at all,
because there is no kind the answer could be expressed in. That is the *project*
answered; the parked state above is the same question asked of the class you are
holding, and it dims the button rather than removing it because the answer changes
again the moment you pick another class.

Arming it with no usable connection shows, in the tool's bar, what is missing -
none configured, or configured with its weights not yet downloaded - with the full
explanation behind its ⓘ and one action to fix it. Nothing navigates away, and no
exit loses work. A refusal from the server is said in the same bar, with the
server's own words behind the ⓘ, which is what carries the reinstall command when
the runtime is absent, or the reason when the platform has none.

#### 3D labels are drawn, not edited

A frame carrying a `polyline_3d` or a `cuboid_3d` asks for its calibration
(`GET /projects/{id}/assets/{asset_id}/calibration`); a 2D-only frame never does. Each 3D label
is projected through the **effective** calibration by the annotator's headless
`projectLabels3D` and drawn beneath the 2D annotations exactly as an unselected 2D polyline is,
occluded runs dashed. Only the intrinsics and the plumb-bob distortion take part: the points
are already in the camera's sensor frame, and the extrinsics map that frame to the rig. A
segment is clipped at a near plane 1 cm in front of the camera, and, under distortion, at the
radius where the lens model starts to fold back, radially or tangentially; a label wholly behind
the camera draws nothing.
Under distortion a straight segment is sampled so it bends as the lens bends it.

A raster `mask` annotation is not part of this overlay: on an image the brush paints, erases and
reviews it in a layer of its own (see the tool strip in [the annotator](ui/annotator.md#the-tool-strip)),
and a mask the editor did not change is sent back byte for byte.

A `cuboid_3d` is drawn as its twelve edges, each projected and clipped exactly as a two-point
segment of a path is: an edge that crosses the near plane is cut at it rather than dropped, an
edge wholly behind the camera is dropped, and the edges in front still draw. Its corners are the
centre plus half the size along the heading `(cos yaw, 0, -sin yaw)`, the width axis
`(sin yaw, 0, cos yaw)` and the sensor's y axis (`cuboidCorners`). A box records no visibility,
so every edge is drawn solid.

The overlay is not in the document: it is not counted, listed, hit-tested, selected, undone or
saved. It draws **nothing** when the frame has no calibration, or when the calibration was
measured at another size than the asset (it is never rescaled). Each of those says so in a calm
editor notice, *3D labels are not drawn on this image*, with the reason. A calibration that
cannot be read at all draws nothing under the same notice, carrying the refusal: a lens model
this build does not know is refused by the response check before any projection, so it shows
the generic *The server answered with something this app does not recognise.* under
`MALFORMED_RESPONSE`. A refetch that fails while a calibration is already drawn keeps drawing it
and raises no notice.

#### A depth map is a layer to look through, not a tool

An image whose listing says `has_depth` has its descriptor read
(`GET /projects/{id}/assets/{asset_id}/depth`; one without is never asked, and a
`DEPTH_NOT_FOUND` from a flag gone stale is no map, not an error) and offers its depth map as a
read-only layer from the frame dock; there is no depth tool, because a depth map is measured, never drawn by hand. The
samples (`…/depth/data`, `VSDEPTH1`) are read only once the layer is switched on, and drawn on a
canvas at the asset's own size inside the stage's one transform, so it moves with the zoom and
pan, nearest-neighbour at every zoom. The ramp's ends are the descriptor's minimum and maximum over
valid pixels, never recomputed in the browser; a pixel with no measurement is a grey hatch and
never a ramp colour. The layer is not in the document: it is not counted, hit-tested, undone or
saved. How it reads is in [the annotator](ui/annotator.md#the-depth-layer).

#### Point-cloud scans are viewed in 3D, and their labels edited there

A `point_cloud` asset appears in galleries and lists with its top-down thumbnail, and its tile,
timeline cell and frame-gallery entry name it as a scan rather than as a frame (the timeline cell
reads `Scan 2, annotated`; a scan has no frame number). On the
annotation page its stage is a WebGL2 view instead of the image canvas: the page fetches
`GET /projects/{id}/assets/{asset_id}/points` (at most 500,000 points, thinned by the server;
the corner of the view says how many of the scan's points are shown) and draws them with the
annotator's `PointCloudCanvas`. Nothing is re-expressed: the view orbits about the **up axis of
the frame the scan's source declares** (`+z` for `lidar_flu` and `lidar_rfu`, `-y` for `camera_rdf`), and a
source that declares no frame is shown with `z` up and has no labels to draw.

The open job's `cuboid_3d` labels on the scan are drawn as their twelve edges, and a
`polyline_3d` as its segments, in the class colour, in the scan's own frame - no calibration is
asked for or used. A cuboid's corners are its centre plus half its size along the heading
`cos(yaw)·forward + sin(yaw)·left`, across it, and along up (`cuboidCorners3D`). Edges are drawn
over the points rather than hidden inside them. Both kinds live in the page's scan document, so
in **Edit** mode, which adds an orthographic top-down view beside the perspective one, cuboids
can be selected, drawn, moved, resized, turned, deleted and saved, and polylines drawn on the
ground plane (Enter or a double-click finishes, Escape cancels), their vertices dragged, inserted
by a click on the selected polyline's segment and removed by alt-click (never below two), and the
whole label deleted with Delete (see
[the scan editor](ui/annotator.md#editing-cuboids-and-polylines-on-a-scan)). A scan polyline's
vertex visibility is not editable: a new polyline leaves it out, so it stays unknown, and an
imported polyline keeps its declared visibility, with an inserted vertex recorded as unlabeled.
The Annotations panel and the object badge count both kinds.

Outside Edit, drag orbits, a right or middle drag (or shift-drag) pans, and the wheel zooms; with the view
focused, the arrow keys orbit, `+`/`-` zoom and `0` resets. The orbit's pitch is held between
level with the target and just short of straight down from above, measured about the declared
up, so the scan is never seen from underneath. The controls in the corner colour
the points by height along up, by intensity, or by the scan's own colour - a mode the scan
does not record is disabled with the reason - turn the labels off and on, and reset the view.
The opening view frames the body of the scan, ignoring the farthest 2% of returns on each axis.
The image stage's tool strip, zoom cluster and canvas shortcuts are not shown on a scan.

A browser with no WebGL2 gets a notice instead, with the scan's point count, format, frame and
bounds and its top-down thumbnail. A points request that fails, or a buffer this build cannot
read, says the scan's points could not be loaded. A lost graphics context says so and the view
comes back when the browser restores it.

### The annotation side panel

`AnnotatorPanel` - Classes, Tags and Annotations, three stacked regions with no
tabs - lives in **`ui-core`**, not in the annotator's adapters. The annotator's whole claim is that it *"owns no UI a product
would want to restyle"*: it ships headless, with no Tailwind and no design tokens,
so a styled panel inside `adapters/react` would be the first thing an embedder had
to fight. `ui-core` already depends on the annotator, so the dependency runs the
right way.

The *capability* went the other way and had to. Hiding an object must remove it
from the **hit test** as well as the drawing - `resolveTarget` reads the document
the machine is given, so filtering only the render layer leaves an invisible shape
catching every click over it, which is worse than not hiding it at all. Only the
canvas owns that document, so `AnnotatorCanvas` grew a `hiddenIds` prop and the
panel drives it. **The annotator gained an ability; `ui-core` gained the UI.**

Four rules the panel inherits:

- **One `Selection`, two views of it.** The panel reads and writes the same store
  the canvas does, so the round trip is a property rather than a synchronisation.
- **Every write is a command.** Delete goes through `removeAnnotationsCommand`, the
  path the keyboard takes, so one history entry reads the same however it was
  asked for.
- **Class reassignment offers only geometry-compatible classes**, because the
  kernel judges geometry per class (`DisallowedGeometry`) - offering the rest would
  be offering a refusal. It applies behind a button, so a keyboard-driven picker
  does not fill the undo history with states nobody chose.
- **The object list is drawn shapes only.** A classification tag has no coordinates
  and renders in neither layer, so it is assigned in the Tags region and counted
  there; listing it here gave it a hide button that hides nothing and made a
  tagged-but-undrawn frame read `1 object` over an empty canvas.

Visibility is view state and returns the **same document object** when nothing is
hidden, which is what keeps `AnnotationLayer`'s `memo` bailing out - #49's finding
about `skipId`, from the other side.

### Thumbnails, and the `<img>` that cannot work

**Every route but `/health` and `/openapi.json` needs a credential, and an
`<img src>` sends no header.** The browser issues that request itself, with cookies
and nothing else, so pointing an `<img>` at
`GET /projects/{p}/assets/{a}/thumbnail` produces a 401 and a broken-image icon on
every tile whenever the credential is a token - and the API takes no token in the
query string. A browser *session* would in fact carry, since a cookie is exactly
what an `<img>` does send; the mechanism stays because it must work for both, and a
grid of previews that rendered only for locally-signed-in users would be the kind of bug
nobody reproduces. So `AssetThumbnail` fetches the bytes with the credentialed
client and
hands the result over as an object URL - which it then **revokes**, because a
grid scrolling a thousand assets would otherwise hold a thousand JPEGs alive
with nothing referencing them.

The cost is smaller than it looks: for an image the route carries
`Cache-Control: public, max-age=31536000, immutable` with the thumbnail hash as its
`ETag`, and a `fetch` gets the browser's HTTP cache as much as an `<img>` does. A scan's
preview is `private, no-cache` and revalidated against its `ETag` (a 304 when unchanged),
because declaring another frame for its source redraws it.

A **NULL `thumbnail_hash` is a state, not a failure** - a preview that would not
render is deliberately not an `IngestFailure`, because the asset exists and nothing
was lost. It draws a placeholder, and offers no button: the remedy,
`backfill_thumbnails`, is reachable only from the CLI and MCP.

**Paging bounds the response, and a count that does not move is how "have I seen
everything" is answered.** `limit`/`offset` bound the *response*, and a client reading a
batch's frames pages it with `useInfiniteQuery` (`useBatchAssets`, exported for hosts):
"have I seen everything" is `seen < total`, because `total` is the size of what the request
matched - the whole batch, or one job's frames where `job=` narrows it - and does not move
while you page it. The standalone app's Overview and Assets sections read the project's own
listing instead (`useProjectAssets`), a window at a time; no screen of it draws a batch's
frames, which is the annotator's to show.

#### A batch's jobs, in its panel

**Once a batch has jobs, the panel lists them, and nothing draws their frames.** A batch is
partitioned, and a person works one part of it, so the job is the unit the panel shows: who
holds it (or *Unassigned*), `done/images` read from that job's own progress
(`GET /jobs/{id}/progress`, never the batch's), a meter, and *Open* into the editor on that job
or, when it is finished, *Done*. There is no accordion and no per-job frame grid: a batch-wide
grid beneath a per-job control would put two scopes for the same frames on one screen, and the
frames are the annotator's to show, in its frame gallery overlay. The assignee is shown, not
edited - the browser does not reassign a job; `PUT /jobs/{id}/assignee` does. Jobs are listed
only once they exist, the same `hasJobs` gate the progress reads use, so a draft reads *No jobs
yet. Approving the batch cuts it into jobs.* A failed read shows its refusal, with *Try again*,
instead of the jobs silently vanishing - an empty list and a failed one look identical to the
naive `undefined`-or-zero-items check, and only one of them means there is nothing to open.

**Frames are not curated in bulk in the browser.** A batch has no frame grid, no bulk progress
moves and no draft-membership editing; per-frame work - labeling, excluding, including again,
submitting for review, accepting, confirming a model's labels - happens in the annotator, one
frame at a time, and a draft's membership is edited through the API and MCP only
([batches.md](batches.md#membership-is-editable-in-draft-and-nowhere-else)).

#### The way in

**`Start annotating` is in the panel's top bar only for an `approved` batch, and there it is the
transition rather than a door.** That press is `POST /batches/{id}/start`, the batch's own next
step declared as `start` in its `allowed_actions` - and it navigates nowhere: the panel re-reads
the batch as `in_annotation`, and the job's own door is then what opens it. There is no icon on
it; it is a state change, not a link.

**Once the batch is open, the way into the annotator is the job's own door, because only a job
answers which frames.** A batch is partitioned, so a bar control would have to pick a job
silently; the panel lists the jobs, and each unfinished one carries *Open*, straight into the
editor on that job. The one exception hides no choice: a batch with exactly one job has *Annotate*
in its top bar, which opens that job, and the panel opens on it while there is work left. Neither takes the job: opening one only navigates, and the editor itself takes a
`pending` job to `in_progress` when it opens it.

**The batches band's `Annotate` follows the same rule one level up.** It says its name, with the
pen before it, and its tooltip says where it goes. It opens the batch that is open
for annotation - straight into that batch's one job where it has exactly one, and onto the
batch's panel to pick a job otherwise. With two or more batches open it is a **split button**: the
label opens the newest open batch that still has work (its tooltip names it and what is left), and
the chevron welded to it lists every open batch, because the batch decides which schema version
the work is judged against; picking one then applies the same rule, its single job or its panel.
The label's batch is read off the list's order, never a remembered choice.

### Batches, and a machine that only goes forwards

`draft → approved → in_annotation → completed`, with **no route back to `draft`** -
jobs are already cut against the pinned schema. So the panel offers one
forward action per state and never a revert: an action that would be refused is an action
that should not be drawn.

Approval is when the project's active schema version **pins to the batch and stops
moving**, which is why a batch's row and panel on the Overview show no schema pin until then. `complete` is
*derived* rather than automatic - the service reads the jobs and refuses while any
is outstanding - so that button is offered and its refusal is real.

**The approve dialog** asks *Approve {name}?* and says what it costs in one sentence: its images
freeze, the project's schema version pins (named when known - never read to pre-empt the
server's refusal, whose *Define your labels* remedy stays), and a draft cannot come back. Its one
switch, **Start annotating now**, is on by default: approving then sends `start`, the same two
requests *Approve and start* sends, and a refused start leaves the batch approved and says so in
the dialog. Off, the batch stops at `approved`, the window for assigning its jobs, and starting
stays the explicit act it is. The button always reads *Approve*. **Jobs** are folded behind their
answer (*One job*, *3 jobs of up to 25*), because the common batch is one job; open, it is *One job*
or *Split*, and a split is images per job on a stepper (by fives on a batch over 20 images, by ones below, or typed; it starts at 25, or at half a smaller batch) with the jobs it makes beside
it - **single job** and **by size N** on the wire. Each opening starts from those defaults. `BySegments` is
deliberately absent, the same call the CLI made: the only caller holding an exact
partition is a program, it is the one strategy that can be *wrong*, and expressing
it means typing tuples of UUIDs. Its `kind` is always sent explicitly - a
discriminated union's tag emitted by default reads as optional in the schema while
pydantic needs it in the dict to pick a variant.

#### Two steps as one

Two pairs of lifecycle steps are offered as one control, on the screens where a person
takes them together. **Approve** with its *Start annotating now* switch on, its default, takes a
draft through `approved` to `in_annotation` - in the batch's approve dialog, and in place as the
Add images dialog's last step, which draws the same form. **Complete**, with its *Add the labeled images to the dataset* switch on, closes
the batch and moves its work into the trunk; it is the panel's one way to finish a batch,
withheld until the batch declares it, and says what the press moved in the same sentence *Add to
dataset* uses. Its press is one request, `POST /batches/{id}/finish`, which closes the open
jobs and the batch in one kernel transaction; a refusal is said in words and closes no job, even
when an asset was reopened after the panel last read the batch.

Neither is a new transition. Each control sends the two requests a person could send one
at a time, in order, and stops where the kernel stops it: a refusal on the second step
leaves the batch where the first step put it, and the control says so - the first step's
outcome as a line (*Approved against v3*, *Completed, closing 1 open job*), the second
step's refusal beneath it in the shared vocabulary, never in its place. The line stays
once the batch's own declaration has moved on, because it is the only thing on the
screen that explains the state the batch is now in.

*Approve and start* is offered only while the project has an active schema. Approval pins
one, and `allowed_actions` cannot say whether there is one to pin: that is a fact about
the project rather than a state of the batch, so the surface reads the schema itself.
Without one, the batch keeps its existing controls and the run card says in words
what approving needs, with the way to the schema section beside it, and keeps *Open
batch* filled. Only a schema that does not exist counts as none - any other failure of
that read says nothing about the project, and the card offers what it always did.

#### Renaming a batch

*Rename…* in the row's menu and the pencil in the panel's bar open one dialog
(`screens/RenameBatch.tsx`), drawn wherever the batch declares `rename`, which is every state,
`completed` included. It opens on the current name, selected; Enter sends the new one, and a blank
or unchanged name cannot be sent. A refusal is said in the dialog, with what was typed kept. The new
name then shows in the row and, when the panel is open, in its title, with the panel still on the
batch; the focus returns to the button or the row's `⋯`. A correction whose name does not
say so is still listed with *— correction* after it. While a field has the focus, or a dialog is
open over the panel, J and K do not walk the batches.

#### Deleting a batch

The one action that ends a batch rather than moving it along, and the only irreversible one:
first among the panel's actions, quiet until pointed at or focused, and last in the row's menu.
Both ask before acting, through one module (`screens/DeleteBatch.tsx`), so that which batches may
be deleted, the blast radius and the confirmation are each spelled once.

Availability is `delete` in the batch's own `allowed_actions`. Where it is not declared, button
and entry are **disabled with the reason**. A `completed` batch's says it is kept as the record
of finished work. The declaration decides, never the state word: a completed
batch that does declare `delete` (a newer server) gets them live.

The dialog reads what the deletion would do from `GET /batches/{id}/deletion`: how many images go
and how many annotations go with them, permanently, and how many images stay because another batch,
the dataset or a release uses them. *Delete batch* is disabled until those numbers arrive, and a
failed read says so with a retry. A panel showing the deleted batch closes, dropping
`?batch=` from the address, and the project's images and counts are read again. Dismissed, the
dialog returns the focus to its button or the row's `⋯`.

#### Pre-labeling: the surface `text_detect` was declared for

**The control is in the batch's panel, gated on `pre_label` in the batch's own `allowed_actions`** -
never on the batch's state read locally, the same rule every control on these screens follows.
A batch's frames are partitioned into jobs and a run reaches each open job's assets, so the
launch is one run per open job, and the dialog opened from the panel is over the batch
([below](#auto-labeling-from-the-overview)). The dialog first built for this - over
one job, titled for both, *Pre-label BATCH · job N*, gated on `pre_label` in that job's own
`allowed_actions` - is still in `ui-core` as `PreLabelDialog`, and it holds the pieces the batch
dialog reuses (the settings, the prompt listing, the replace tick), so everything below about
those is true of both; no screen of the standalone app mounts the per-job launch. It is the reason the capability stopped being an orphan: a connection could
declare `text_detect` from the day the Models page (then named Inference) described the ability,
and nothing in the app ever asked one until this control existed to.

The model select is narrowed to connections whose `capabilities` include `text_detect`, read
off the wire rather than guessed from a name or a model id, on `inferenceQueries.ts`'s standing
rule. The confidence field defaults to `0.35` and is labelled **prompt affinity**, deliberately
never "confidence" or "accuracy": a text-prompt model scores how well a region matches the words
it was asked for, a point-prompt model's suggest tool scores mask quality against a click, and
the two run on different scales - 37-78% observed for the first, 68-98% for the second - so a
bare percentage next to a shape would not say which one it was on. The per-job dialog states how many
of **the job's** assets are untouched, read from `GET /jobs/{id}/progress` and never from the
batch's counts, because that is what the run will actually consider and a batch-wide number here
would offer to label frames somebody else is holding - an
asset already pre-labeled, annotated, skipped, awaiting review or accepted is passed over, and a
label that lands enters at `pre_labeled`, never `annotated`, so an annotator corrects a machine's
guess rather than inheriting it silently as their own work.

**The prompt is named, and so is everything left out of it.** A count of assets says nothing about
which classes a run will look for, so a schema whose `vehicle` requires an attribute completes a
run, labels no vehicles, and reads exactly like a run that should have labeled something. The
dialog reads `GET /batches/{id}/pre-label?connection_id=` for the chosen model - and again when
the model changes, because a schema of polygon classes is a prompt for a segmenter and a refusal
for a detector - and shows three things: the classes it asks for; beside them each class it does
not, with the reason - no shape this model produces, or an attribute a prediction cannot supply;
and what the run writes (*Writes boxes.*). The lists come off the wire rather than being derived
from the pinned schema in the browser, because the same narrowing decides what the run really
prompts with. They
are shown again under a settled run's summary, which is where a run that labeled nothing is
actually read. A schema with no askable class at all refuses this read, and the dialog renders
that refusal and leaves `Start` dead rather than waiting for the press to produce it.

**A model that tags whole images runs a different kind of run.** The dialog reads the model's
`offers`: when every offer that answers the pinned schema is `classify` (SigLIP 2's only one), the
run is a classify run, and the dialog says so by what it asks. The prompt-affinity field gives way
to **Labels per image**, a segmented choice of *Several* (`multi_label`, the default, the server's
own) or *One* (`single_label`: the top label only, and nothing on an image that already has a tag),
and **Minimum score**, empty by default. Empty omits `minimum_confidence`, so the server applies
its classify floor of `0.001` rather than the detector `0.35`; a typed value from 0 to 1 is sent.
The copy says that scores are raw similarity, not probabilities, that a higher floor returns fewer
labels, and that a class an image already has and any image someone has reviewed are never
overwritten. The launch sends `task: "classify"` and `label_policy`, and the plan read carries
`task=classify`. A detection or segmentation model sends neither key and keeps `0.35`. Which run a
model takes is decided by the model chosen, never guessed: a schema mixing boxes and image-level
classes offers both kinds of model, a classify model's plan lists the box classes as *no shape this
model produces*, and choosing a model switches the controls. A classify model is not a candidate for
a schema with no image-level class, nor a detector for a schema of image-level classes alone; each
stays in the select, disabled, naming what it answers. Classes whose names read as the same word
are listed as *reads as the same word as ...*. A model that offers both kinds over one schema is
treated as a region run.

**Replacing an earlier pass is a tick, off by default.** The live configuration - the model,
the minimum prompt affinity, the prompt classes, and the count of what a run would consider -
sits below whichever summary the mode wrote, in every mode with something left to reach:
during a run too, with its fields and the tick disabled, and under a `done`, `stopped` or
`failed` summary whenever the job has an untouched asset left, whether or not anything in it
is pre-labeled. Where the job holds
pre-labeled frames, under it sits **Replace the model labels on N pre-labeled frame(s)**,
unticked, saying that frames anyone has edited, confirmed or skipped in this job, or that
another batch confirmed, are never touched and that this cannot be undone. N is the job's
`pre_labeled` count, so it includes frames another batch confirmed: it is an upper bound,
because no cheaper declared count exists. Ticked, the count line adds that the run also replaces
the model labels on those N frames, and the launch -
`Start`, `Run again`, `Continue` or `Try again` - goes live. A job with nothing untouched left
and the box unticked has no run to launch at all, so the press is disabled and the notice names
the tick as what would give the run something to do. A settled run's summary reports how many
earlier model regions it replaced, and how many frames it left alone because another batch
confirmed them (`assets_protected`): pre-labeled frames on a replacing run, and frames with no
labels on any run.

`POST /jobs/{id}/pre-label` answers `202` with a background job, on the export and
weight-download routes' contract, and the dialog polls it exactly as `ExportDialog` polls an
export: nothing here waits for the run to finish, but nothing closes over an outcome unseen
either. A dialog reopened after a reload, in a second tab, or over a run launched from a
terminal reads `JobOut.pre_label_run` - the run the job itself remembers - rather
than an id a component happened to keep. Every refusal the route can produce reaches the dialog
as prose - a job whose batch stopped being `in_annotation` under the press, a job somebody
completed under it, a connection whose model answers places rather than words, a pinned schema
with no class a detection can be written as, and a local runtime that is not installed, whose
message carries the exact `pip install` to run.

#### Auto-labeling from the Overview

The product's word for a pre-label run is **auto-label**: the person reads *Auto-label*, the wire
and the CLI keep `pre_label`, and what a run writes is still *pre-labeled*. It is offered over the
Batches table whenever some batch of the project declares `pre_label` in its own
`allowed_actions` - read off the listing, never derived from state here - and is absent otherwise.

**While images are waiting, it is a line between the band and the table**: a boxed robot, *233
assets have no labels yet. A model can draft them for you to check.*, then **Auto-label them** and
a ✕ (*Not now*). The count is the `progress.unannotated` of every batch that declares the run,
leaving out a batch a model is drafting now (its `pre_label_run` queued or running), so starting a
run is what makes the line go. **Not now** puts it away into the band as a quiet icon button
(*Auto-label*, its tooltip *Auto-label 233 assets*) and is remembered per project in this
browser, against the count it was said to: the line comes back only when more images are waiting
than that - new images arrived. With batches that declare the run and nothing waiting, there is no
line and the band's icon still offers it, since a re-run over pre-labeled work is legal where
declared. Both open the project's dialog over every batch that declares the run; a batch's row
menu and panel open it over that batch alone, titled *Auto-label* and the batch's name.

The line arrives during a session - a batch approved, images ingested - by opening its row and
rising into place, and leaves by closing it, the table following; a page that loads with work
waiting simply shows it. Put away, its button travels into the band and becomes the icon
([`DESIGN.md`](../../DESIGN.md#a-line-that-offers-work)).

The dialog takes the same model and prompt-affinity controls as the per-job dialog
(one component, one copy of the prose, including the classify controls above), then a checklist of the batches that declare the action,
each with its untouched count and checked by default when that count is above zero. Its start
button says what it will reach - *Auto-label · 233 images*, the untouched images of the checked
batches - and posts `POST /projects/{id}/batches/pre-label` with exactly the checked ids, so what
runs is what was seen. **The pick is per batch and the launch is per job**: the answer holds one row for every
open job of every checked batch, and the dialog lists each under its batch's name, linking into
that batch's panel and saying so when it joined a run already in flight; a batch cut into three
jobs reads as three rows, `BATCH · job N`. Each row follows its own run through
`GET /background-jobs/{id}`: *Queued*, *Labeling* with its count, then *Done*, *Cancelled* or
*Failed* with the reason in prose. When a run ends the Overview re-reads the project once, with the
dialog open or closed. The batch's row in the Overview table shows a **Drafting n/m** meter while the
batch's `pre_label_run` - the newest run across its jobs - is live, and each job's own dialog
reads that job's run afterwards. A refusal - a pin with no class the model's shapes can be
written as, naming the batch to leave out - renders as prose in the dialog, and no job is
launched.

#### Reviewing a pre-labeled batch

A model's labels are reviewed in the annotator, a frame at a time. The batch's panel carries the
run's progress (the row's **Drafting n/m** meter and the panel's *A model is drafting labels* line,
while it is live) and the done share afterwards, and nothing more of them: confirming or discarding a model's labels is not available in bulk
anywhere in the browser.
In the editor a frame holding only a model's labels is `pre_labeled`, and an unedited one offers
**Confirm labels** (`pre_labeled → annotated`, the `confirm` action) from its own
`allowed_actions`. Removing a model's labels is the editor's ordinary delete, and a replacing
re-run from the Pre-label dialog is the way to redo the machine's pass over frames still
`pre_labeled`. Per-class thresholds and a threshold filter are deliberately not here yet.

Continue with [Browser workflows and settings](browser-workflows.md).
